#!/usr/bin/env python3
"""Two processes exporting the same repo-relative target: can they share anything on disk, and can a
reader of the final path ever see a "complete but not final" product?

The window that makes this judgeable comes from the real assets: the bake encodes and writes its
product exactly once - into a staging name (83 MB on the real asset), never into the final path - and
the final path is established by a single rename at the very end. The poller samples that final path
for the whole run, so a product that showed up there before it was final (a write without the staging
name, or a second write to the same path) would be seen and judged; and a run that fails anywhere
before that rename has to leave neither a product nor half a product behind.
"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
#   冷启的数是 worker 里真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。
import ctypes
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from ctypes import wintypes

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _extra in (HERE, TOOLS):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

import hashing  # noqa: E402
from test_13_gui_shell import gui_environment  # noqa: E402
from test_59_window_wiring import run_probe, text_of, steps  # noqa: E402
import ground_truth as gt  # noqa: E402

import tmp_root

FIXTURE_MODEL = "assets/fixtures/single-joint-pendulum.pmx"
FIXTURE_MOTION = "assets/fixtures/single-joint-pendulum.vmd"
FIXTURE_PRODUCT = "single-joint-pendulum_baked.vmd"
REAL_PRODUCT = "miku_baked.vmd"

TMP = tmp_root.tmp_dir("t70-atomic-bake")

SCRATCH_PREFIX = "mmdm-export-baked-vmd-"
POLL_INTERVAL = 0.01            # 探针自己睡多久；文件真的在盘上时，一轮还要多花一次读 + sha256
SHA256 = re.compile(r"^[0-9a-f]{64}$")
SYSTEM_CODE = re.compile(r"(system error code|Win32 error|win32 error|errno)[^0-9]{0,4}\d+")

OBSERVED_ABSENT = "absent"
OBSERVED_UNREADABLE = "unreadable"
OBSERVED_BYTES = "bytes"

VERDICT_ABSENT = "absent"
VERDICT_UNREADABLE = "unreadable"
VERDICT_FINAL = "final"
VERDICT_NOT_FINAL = "not-final"

# 改名那一瞬间 Windows 会拒绝打开目标路径（读到的人正好撞上持有它的那一下），所以「这一刻读不到」
# 是环境给的，不是产物给的内容。它是噪声，但必须被数出来、并且有上界：产物要是一直读不回来，
# 这条判据必须自己红 —— 否则「把读不到当成噪声」就变成把真问题盖住的洞。
UNREADABLE_LIMIT = 20           # 一次导出里允许出现的「读不到」次数
UNREADABLE_RUN_LIMIT = 5        # 连续「读不到」次数的上界
READ_BACK_PAUSE = 0.05          # 写完立刻读回来时，两次重试之间等多久（秒）

INJECTIONS = ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_TIMELINE_SHRINK_LAST_FRAME",
              "MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE",
              "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS", "MMDM_PROFILES_DIR")



def absolute(relative):
    return os.path.join(ROOT, relative.replace("/", os.sep))


def observe_product(path, with_blob=False):
    """读一次产物，返回一次**观测**：(种类, 载荷)。

    读到 ⇒ ('bytes', (字节数, sha256))，with_blob=True 再多带一项字节本身（小文件那几处要内容）；
    读不到 ⇒ ('unreadable', 原因)；路径不在 ⇒ ('absent', None)。
    """
    try:
        with open(path, "rb") as handle:
            blob = handle.read()
    except FileNotFoundError:
        return (OBSERVED_ABSENT, None)
    except OSError as error:
        return (OBSERVED_UNREADABLE, str(error))
    payload = (len(blob), hashing.sha256_bytes(blob))
    if with_blob:
        return (OBSERVED_BYTES, payload + (blob,))
    return (OBSERVED_BYTES, payload)


def classify_observation(observation, final_sha):
    """一次观测相对**最终字节**的判决。三类：读到最终字节 / 读到了但不是最终（真缺陷形状）/
    这一刻读不到（**不是**观测）。把「读不到」算成「读到了坏东西」，判决就会随机器负载翻转。"""
    kind, payload = observation
    if kind == OBSERVED_ABSENT:
        return VERDICT_ABSENT
    if kind == OBSERVED_UNREADABLE:
        return VERDICT_UNREADABLE
    return VERDICT_FINAL if payload[1] == final_sha else VERDICT_NOT_FINAL


def unreadable_account(observations):
    """只数「读不到」：次数与最长连续次数。轮询与「写完立刻读回来」两条路用**同一个**数法。"""
    account = {"unreadable": 0, "longest_unreadable_run": 0}
    run = 0
    for _, observation in observations:
        if observation[0] == OBSERVED_UNREADABLE:
            run += 1
            account["unreadable"] += 1
            account["longest_unreadable_run"] = max(account["longest_unreadable_run"], run)
        else:
            run = 0
    return account


def unreadable_excuse(unreadable, longest_unreadable_run):
    """「读不到」超过上界就不是噪声了：返回判词（空串 = 没超）。两份账（轮询的、写完立刻读回来的）
    都带这两个键，所以两条路都用同一个判词函数。"""
    if unreadable <= UNREADABLE_LIMIT and longest_unreadable_run <= UNREADABLE_RUN_LIMIT:
        return ""
    return ("产物长时间读不回来：%d 次读不到（上界 %d）、最长连续 %d 次（上界 %d）"
            % (unreadable, UNREADABLE_LIMIT, longest_unreadable_run, UNREADABLE_RUN_LIMIT))


def tally_observations(observations, final_sha):
    """一串观测的账：「非最终现场」只收**读到过**的字节（同一种只记第一次见到），
    「读不到」由 unreadable_account 单独数，不进那一栏。"""
    account = dict(unreadable_account(observations))
    account.update({"states": [], "not_final": [], "read": 0, "absent": 0})
    seen = set()
    for stamp, observation in observations:
        verdict = classify_observation(observation, final_sha)
        if verdict == VERDICT_ABSENT:
            account["absent"] += 1
            continue
        if verdict == VERDICT_UNREADABLE:
            continue
        account["read"] += 1
        size, digest = observation[1][:2]
        if (size, digest) in seen:
            continue
        seen.add((size, digest))
        account["states"].append((stamp, size, digest))
        if verdict == VERDICT_NOT_FINAL:
            account["not_final"].append((stamp, size, digest))
    return account


def read_back(path, with_blob=False):
    """写完立刻把产物读回来 —— 本模块所有这类读盘（含 CLI 那份 83 MB 产物）都走这一条。

    「读不到」不是一次观测，但也不许静默吞掉：原地重试到上界，重试过就在输出里报出来，
    超界仍读不回来 ⇒ 红，并用自己那条名字（产物长时间读不回来）。返回读到的那一次观测。
    """
    observations = [(time.time(), observe_product(path, with_blob))]
    while (observations[-1][1][0] == OBSERVED_UNREADABLE
           and len(observations) <= UNREADABLE_LIMIT + 1):
        time.sleep(READ_BACK_PAUSE)
        observations.append((time.time(), observe_product(path, with_blob)))
    account = unreadable_account(observations)
    excuse = unreadable_excuse(**account)
    if excuse:
        raise AssertionError("%s: %s" % (path, excuse))
    if account["unreadable"]:
        print("[T70] reading it back right after the write: %s was unreadable %d times before it could be read"
              " (longest run %d; limit %d / run limit %d), it was read on the %d-th attempt"
              % (path, account["unreadable"], account["longest_unreadable_run"], UNREADABLE_LIMIT,
                 UNREADABLE_RUN_LIMIT, account["unreadable"] + 1))
    observation = observations[-1][1]
    if observation[0] != OBSERVED_BYTES:
        raise AssertionError("reading it back after the write: %s is not on disk" % path)
    return observation


def sha256_of(path):
    """写完立刻读回来算摘要。"""
    return read_back(path)[1][1]


def read_back_text(path):
    """写完立刻读回来的文本（同一套重试与上界，只是要的是内容）。"""
    return read_back(path, with_blob=True)[1][2].decode("utf-8")


def work(name):
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    if os.path.isdir(path):
        shutil.rmtree(path, ignore_errors=True)
    os.makedirs(os.path.dirname(path) or TMP, exist_ok=True)
    return path


def work_dir(name):
    path = work(name)
    os.makedirs(path, exist_ok=True)
    return path


def cli_exe():
    return os.path.join(os.path.dirname(gui_environment().exe), "mmdm.exe")


def probe_env(extra=None):
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name in INJECTIONS:
        env.pop(name, None)
    for name, value in (extra or {}).items():
        env[name] = value
    return env


def gui_argv(ops, profile="none"):
    argv = ["window_probe", "--profile", profile]
    for op in ops:
        argv += ["--op", op]
    return argv


def start_gui_probe(cwd, ops, log_path, profile="none", extra_env=None):
    handle = open(log_path, "w", encoding="utf-8")
    proc = subprocess.Popen([gui_environment().exe] + gui_argv(ops, profile), cwd=cwd,
                            env=probe_env(extra_env), stdout=handle, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace")
    proc.probe_log = handle
    proc.probe_path = log_path
    return proc


def probe_text(proc):
    proc.probe_log.flush()
    with open(proc.probe_path, "r", encoding="utf-8", errors="replace") as handle:
        return handle.read()


def probe_steps(proc):
    return steps(types.SimpleNamespace(stdout=probe_text(proc)))


def run_cli(*argv, **kwargs):
    timeout = kwargs.pop("timeout", 1800)
    if kwargs:
        raise TypeError("run_cli got surplus keyword arguments: %r" % (kwargs,))
    return subprocess.run([cli_exe(), *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, env=probe_env(), cwd=ROOT)


def cli_bake(model, motion, out_dir):
    shutil.rmtree(out_dir, ignore_errors=True)
    os.makedirs(out_dir, exist_ok=True)
    return run_cli("bake", "--model", model, "--motion", motion, "--output-dir", out_dir,
                   "--physics", "off")


def repo_relative(path):
    return os.path.relpath(path, ROOT).replace(os.sep, "/")


def scratch_names(root):
    try:
        entries = os.listdir(root)
    except OSError:
        return set()
    return set(name for name in entries if name.startswith(SCRATCH_PREFIX))


class ProductWatcher(threading.Thread):
    """一边导出、一边轮询最终路径：它记的是**观测**（读到了什么 / 这一刻读不到）。

    判决留到导完那一刻再做：轮询期间还不知道最终是哪一份字节，而「读不到」不是产物给的判决。
    """

    def __init__(self, product, scratch_root):
        threading.Thread.__init__(self)
        self.daemon = True
        self.product = product
        self.scratch_root = scratch_root
        self.observations = []    # (时刻, 观测)：读不到的那几次也在里面，不静默丢掉
        self.scratch_seen = set()
        self.scratch_simultaneous_max = 0
        self._stop = threading.Event()
        self.started_at = None
        self.stopped_at = None

    def run(self):
        self.started_at = time.time()
        while not self._stop.is_set():
            names = scratch_names(self.scratch_root)
            self.scratch_seen |= names
            self.scratch_simultaneous_max = max(self.scratch_simultaneous_max, len(names))
            self.observations.append((time.time(), observe_product(self.product)))
            time.sleep(POLL_INTERVAL)
        self.stopped_at = time.time()

    def stop(self):
        self._stop.set()

    @property
    def samples(self):
        return len(self.observations)

    def cadence(self):
        span = (self.stopped_at or time.time()) - self.started_at
        return span / max(self.samples, 1)

    def tally(self, final_sha):
        return tally_observations(self.observations, final_sha)


def window_seconds(states):
    return 0.0 if not states else states[-1][0] - states[0][0]


class ObservationClassifierTest(unittest.TestCase):
    """分类函数自己的判据：喂构造出来的观测（读不到 / 中间态 / 最终态），不靠偶发。"""

    FINAL_SHA = "f" * 64
    OTHER_SHA = "0" * 64
    DENIED = "Permission denied（errno 13）"
    SIZE = 4096

    def constructed(self):
        return [
            (0.0, (OBSERVED_ABSENT, None)),
            (0.1, (OBSERVED_UNREADABLE, self.DENIED)),
            (0.2, (OBSERVED_UNREADABLE, self.DENIED)),
            (0.3, (OBSERVED_BYTES, (self.SIZE, self.OTHER_SHA))),
            (0.4, (OBSERVED_BYTES, (self.SIZE, self.FINAL_SHA))),
            (0.5, (OBSERVED_UNREADABLE, self.DENIED)),
            (0.6, (OBSERVED_BYTES, (self.SIZE, self.FINAL_SHA))),
        ]

    def test_every_observation_gets_one_of_the_three_verdicts(self):
        verdicts = [classify_observation(observation, self.FINAL_SHA)
                    for _, observation in self.constructed()]
        self.assertEqual(verdicts, [VERDICT_ABSENT, VERDICT_UNREADABLE, VERDICT_UNREADABLE,
                                    VERDICT_NOT_FINAL, VERDICT_FINAL, VERDICT_UNREADABLE,
                                    VERDICT_FINAL],
                         "if it judges cannot-be-read-at-this-instant as a half-written-product-was-read (or the other way round), the verdict flips with the machine load")

    def test_the_tally_keeps_unreadable_out_of_the_not_final_states(self):
        account = tally_observations(self.constructed(), self.FINAL_SHA)
        self.assertEqual(account["not_final"], [(0.3, self.SIZE, self.OTHER_SHA)],
                         "'unreadable' was counted into the 'read a half-written product' column: %s" % account["not_final"])
        self.assertEqual(account["states"], [(0.3, self.SIZE, self.OTHER_SHA),
                                             (0.4, self.SIZE, self.FINAL_SHA)])
        self.assertEqual(account["unreadable"], 3)
        self.assertEqual(account["longest_unreadable_run"], 2)
        self.assertEqual(account["read"], 3)
        self.assertEqual(account["absent"], 1)

    def test_a_product_that_never_comes_back_is_red_by_its_own_name(self):
        forever = [(float(index), (OBSERVED_UNREADABLE, self.DENIED))
                   for index in range(UNREADABLE_LIMIT + 1)]
        self.assertIn("产物长时间读不回来", unreadable_excuse(**unreadable_account(forever)))
        self.assertEqual(unreadable_excuse(1, 1), "", "one or two instants of unreadability must not turn this criterion red")

    def test_a_long_run_of_unreadable_is_red_even_below_the_total_limit(self):
        stuck = [(float(index), (OBSERVED_UNREADABLE, self.DENIED))
                 for index in range(UNREADABLE_RUN_LIMIT + 1)]
        account = unreadable_account(stuck)
        self.assertEqual(account["unreadable"], UNREADABLE_RUN_LIMIT + 1)
        self.assertIn("产物长时间读不回来", unreadable_excuse(**account))


class ProductLandsAtomicallyTest(unittest.TestCase):
    """夹具够快：判的是「产物被占着时怎么点名」与「算子判失败时谁来说清为什么」。"""

    @classmethod
    def setUpClass(cls):
        cls.reference_dir = work_dir("fixture-reference")
        cls.cli = cli_bake(FIXTURE_MODEL, FIXTURE_MOTION, cls.reference_dir)
        cls.reference_product = os.path.join(cls.reference_dir, FIXTURE_PRODUCT)
        cls.reference_sha = sha256_of(cls.reference_product) if os.path.isfile(cls.reference_product) else ""

    def test_the_reference_bake_is_green(self):
        self.assertEqual(self.cli.returncode, 0, text_of(self.cli))
        self.assertRegex(self.reference_sha, SHA256, text_of(self.cli))

    def test_the_manifest_carries_the_digest_of_the_product_that_is_on_disk(self):
        document = read_back_text(os.path.join(self.reference_dir, "manifest.json"))
        self.assertIn(self.reference_sha, document,
                      "the manifest cell and the product on disk are not the same batch of bytes:\n%s" % document[:4000])

    def test_a_product_somebody_else_holds_open_is_never_read_back(self):
        """产物被另一个句柄占着时跑一次烘焙（Win32 共享模式注入）。

        正当的结局只有两种：要么仍然成功（字节与参考逐字节相同），要么失败，但失败必须点名
        「哪一步、哪个文件、为什么（系统那一层的原因）」，而且**不许**是「把自己的产物重新
        打开来读」那一步 —— 算子手里就有那些字节。
        """
        out_dir = work_dir("held-open-out")
        product = os.path.join(out_dir, FIXTURE_PRODUCT)
        token = hold_open(product)
        try:
            proc = run_cli("bake", "--model", FIXTURE_MODEL, "--motion", FIXTURE_MOTION,
                           "--output-dir", out_dir, "--physics", "off")
        finally:
            release(token)
        blob = text_of(proc)
        verdict = locked_product_verdict(proc, blob, product, self.reference_sha)
        self.assertTrue(verdict["ok"], "%s\n%s" % (verdict["why"], blob))
        print("[T70] with the product held open exclusively: rc=%s; verdict=%s" % (proc.returncode, verdict["why"]))

    def test_a_failing_operator_that_names_nothing_is_a_named_defect(self):
        """算子判失败却没给出 problem 时，GUI 不许把它渲染成一句没有名字的「内部错误」。

        重锚（T05）：原来这条的触发器是一个 **name 字段带路径分隔符** 的 profile（'no/such/profile'）：
        会话按名字解析到那一份文件，导出却按**名字**再解析一次 ⇒ 算子装不进来、problem 是空的。T05
        之后会话交给导出的是**解析到的路径**，那一份装得进来 ⇒ 那个构造不再让算子失败（它现在是一条
        合法的导出）。判的东西一个字没变（空 problem 的算子失败必须点名），触发器换成一个仍然可达的：
        **交给算子的模型文件在会话装载之后被改写**（save-project 写同一个路径）—— 算子重开模型时读不
        回来，它自己那一行 [FAIL] 里有点名的路径与原因，而 problem 仍然是空的。
        """
        os.makedirs(TMP, exist_ok=True)
        model = os.path.join(TMP, "clobbered-model.pmx")
        shutil.copy2(absolute(FIXTURE_MODEL), model)
        relative_model = os.path.relpath(model, ROOT).replace(os.sep, "/")
        product = work("clobbered.vmd")
        proc = run_probe("open-model:" + relative_model, "open-motion:" + FIXTURE_MOTION,
                         "save-project:" + relative_model,   # 把模型文件覆盖成一份工程文件
                         "export-baked-vmd:" + product)
        blob = text_of(proc)
        step = steps(proc)[-1]
        self.assertEqual(step["op"], "export-baked-vmd:" + product, step["raw"])
        self.assertEqual(step["ok"], "0", "the operator failed, the action has to be ok=0: %s" % step["raw"])
        self.assertEqual(step["status"], "refused", step["raw"])
        self.assertNotEqual(proc.returncode, 0, blob)
        message = step["message"]
        self.assertIn("problem is empty", message, "an empty problem was not stated as a defect: %s" % message)
        self.assertIn("the last failure line", message, "the operator's own [FAIL] line was not laid out: %s" % message)
        self.assertIn(relative_model, message.replace(os.sep, "/"),
                      "the naming text does not carry that model that cannot be read back: %s" % message)
        self.assertNotIn("（内部错误）", message,
                         "an unnamed failure got rendered as an internal error again: %s" % message)
        self.assertFalse(os.path.exists(absolute(product)), "the failure left half a product behind: %s" % product)


class TwoProcessesOneRelativeTargetTest(unittest.TestCase):
    """① + ②：真资产、两个进程、**同一个仓库相对目标**（工作目录不同 ⇒ 绝对目标是两个）。"""

    @classmethod
    def setUpClass(cls):
        cls.temp_root = tempfile.gettempdir()
        cls.scratch_before = scratch_names(cls.temp_root)
        cls.model = repo_relative(gt.require_miku())
        cls.motion = repo_relative(gt.require_lamb())
        cls.model_abs = absolute(cls.model)
        cls.motion_abs = absolute(cls.motion)

        cls.materialized = work("real/session-motion.vmd")
        os.makedirs(os.path.dirname(absolute(cls.materialized)), exist_ok=True)
        cls.materialize = subprocess.run(
            [gui_environment().exe, "timeline_dump", "--output", absolute(TMP + "/real/materialize.json"),
             "--model", cls.model, "--motion", cls.motion, "--profile", "none", "--scrub", "0",
             "--project-write-motion", cls.materialized],
            capture_output=True, text=True, encoding="utf-8", errors="replace", env=probe_env(),
            cwd=ROOT, timeout=3600)
        if cls.materialize.returncode != 0:
            raise AssertionError("could not materialize the motion bytes the CLI command needs:\n%s" % text_of(cls.materialize))

        cls.roots = [work_dir("root-a"), work_dir("root-b")]
        cls.products = [os.path.join(root, "out.vmd") for root in cls.roots]

        cls.cli_dir = absolute(TMP + "/real-cli-out")
        shutil.rmtree(cls.cli_dir, ignore_errors=True)
        os.makedirs(cls.cli_dir, exist_ok=True)
        cls.cli_product = os.path.join(cls.cli_dir, REAL_PRODUCT)
        # ② 盯的是**算子自己的产物路径**（它今天只有**一次**写：字节先落在暂存名上，正式名由收尾那
        # 一次改名建立）；GUI 的目标路径另开一个，两类现场分别判（GUI 那条路是 .part + 改名）。
        cls.watcher = ProductWatcher(cls.cli_product, cls.temp_root)
        cls.watcher.start()
        cls.gui_watcher = ProductWatcher(cls.products[0], cls.temp_root)
        cls.gui_watcher.start()
        cls.cli = subprocess.Popen(
            [cli_exe(), "bake", "--model", cls.model, "--motion", cls.materialized,
             "--output-dir", cls.cli_dir, "--physics", "off"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
            errors="replace", env=probe_env(), cwd=ROOT)
        cls.probes = []
        for index, root in enumerate(cls.roots):
            cls.probes.append(start_gui_probe(
                root, ["open-model:" + cls.model_abs, "open-motion:" + cls.motion_abs,
                       "export-baked-vmd:out.vmd"],
                os.path.join(TMP, "probe-%d.log" % index)))
        cls.cli_out, _ = cls.cli.communicate(timeout=7200)
        for proc in cls.probes:
            proc.wait(timeout=7200)
        for watcher in (cls.watcher, cls.gui_watcher):
            watcher.stop()
            watcher.join(timeout=60)
        if os.path.isfile(cls.cli_product):
            cls.cli_size, cls.cli_sha = read_back(cls.cli_product)[1][:2]
        else:
            cls.cli_size, cls.cli_sha = 0, ""

    def test_the_cli_reference_is_green_and_pins_the_bytes(self):
        self.assertEqual(self.cli.returncode, 0, "the CLI command did not run:\n%s" % (self.cli_out or ""))
        self.assertRegex(self.cli_sha, SHA256, "the CLI command produced no product:\n%s" % (self.cli_out or ""))
        print("[T70] CLI reference product %s %d bytes sha256=%s"
              % (self.cli_product, self.cli_size, self.cli_sha))

    def test_the_two_runs_ask_for_one_and_the_same_relative_target(self):
        """两跑用的是**同一个仓库相对目标**，各自落在自己的工作目录里 —— 这就是「两个 checkout」。"""
        targets = [probe_steps(proc)[-1]["op"] for proc in self.probes]
        self.assertEqual(targets, ["export-baked-vmd:out.vmd"] * 2, targets)
        self.assertEqual(len(set(os.path.abspath(root) for root in self.roots)), 2,
                         "the two working directories have to be two: %s" % self.roots)
        self.assertEqual(sorted(os.path.normcase(os.path.normpath(os.path.dirname(product)))
                                for product in self.products),
                         sorted(os.path.normcase(os.path.normpath(root)) for root in self.roots),
                         "the products did not land in their own working directories: %s" % self.products)

    def test_both_processes_succeed_on_the_same_relative_target(self):
        for index, proc in enumerate(self.probes):
            blob = probe_text(proc)
            self.assertEqual(proc.returncode, 0, "the %d-th process did not run:\n%s" % (index, blob))
            step = probe_steps(proc)[-1]
            self.assertEqual(step["ok"], "1", "the export of the %d-th process is not green: %s" % (index, step["raw"]))
            self.assertEqual(step["status"], "ok", step["raw"])
            self.assertTrue(os.path.isfile(self.products[index]),
                            "the product of the %d-th process is not on disk: %s" % (index, self.products[index]))
            self.assertEqual(sha256_of(self.products[index]), self.cli_sha,
                             "the product of the %d-th process is not byte-for-byte the one of the CLI command" % index)

    def test_the_two_runs_do_not_share_a_scratch_directory(self):
        fresh = self.watcher.scratch_seen - self.scratch_before
        self.assertGreaterEqual(
            len(fresh), 2,
            "the two exports (both with the repo-relative target 'out.vmd', two working directories) created only %d scratch"
            " directories in that window: %s -- the name carries no process identity, so the two processes delete each other's scene" % (len(fresh), sorted(fresh)))
        self.assertGreaterEqual(
            self.watcher.scratch_simultaneous_max, 2,
            "every single sample saw only one scratch directory (%s): the two exports are sharing one directory"
            % sorted(self.watcher.scratch_seen))
        print("[T70] %d scratch directories appeared in the window (this run created %d, at most %d at once in one sample): %s"
              % (len(self.watcher.scratch_seen), len(fresh), self.watcher.scratch_simultaneous_max,
                 sorted(fresh)))

    def test_the_poller_never_saw_a_complete_but_not_final_product(self):
        for label, watcher in (("the operator's own product path", self.watcher), ("the GUI target path", self.gui_watcher)):
            account = watcher.tally(self.cli_sha)
            bad = account["not_final"]
            chain = " → ".join(state[2][:8] for state in account["states"]) or "(never read at all)"
            print("[T70] %s: %d polls, mean period %.4f s (sleep %.3f s plus one read+sha256 when the file is there); "
                  "absent %d times / present %d times (read %d / unreadable at this instant %d, longest run %d,"
                  " limit %d / run limit %d); %d distinct scenes seen; %d non-final scenes, window %.1f s;"
                  " scene chain: %s"
                  % (label, watcher.samples, watcher.cadence(), POLL_INTERVAL, account["absent"],
                     account["read"] + account["unreadable"], account["read"], account["unreadable"],
                     account["longest_unreadable_run"], UNREADABLE_LIMIT, UNREADABLE_RUN_LIMIT,
                     len(account["states"]), len(bad), window_seconds(bad), chain))
            self.assertGreater(watcher.samples, 200,
                               "%s: too few polls (%d), this criterion has no power" % (label, watcher.samples))
            self.assertEqual(bad, [],
                             "%s: the poll saw a product that exists but is not the final bytes: %s\n  scene chain: %s\n"
                             "  final sha256=%s" % (label, bad, chain, self.cli_sha))
            excuse = unreadable_excuse(account["unreadable"], account["longest_unreadable_run"])
            self.assertTrue(excuse == "", "%s: %s" % (label, excuse))


def hold_open(path):
    """用 Win32 的共享模式占住那个路径：别的进程可以写它，但**读不回来**。"""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                     wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    handle = kernel32.CreateFileW(path, 0x40000000, 0x00000002 | 0x00000004, None, 4, 0, None)
    if handle is None or handle == (1 << 64) - 1:
        raise AssertionError("cannot hold %r: Win32 error code %d" % (path, ctypes.get_last_error()))
    return (kernel32, handle)


def release(token):
    kernel32, handle = token
    kernel32.CloseHandle(handle)


def locked_product_verdict(proc, blob, product, reference_sha):
    """同一个判据函数判正控与反证：成功要给字节，失败要给名字（哪一步 / 哪个文件 / 为什么）。"""
    normalized = blob.replace(os.sep, "/")
    if proc.returncode == 0:
        if not os.path.isfile(product):
            return {"ok": False, "why": "it reported green, but that product is not on disk: %r" % product}
        try:
            digest = sha256_of(product)
        except AssertionError as error:
            return {"ok": False, "why": str(error)}
        if digest == reference_sha:
            return {"ok": True, "why": "it still succeeded, and the bytes are identical to the reference"}
        return {"ok": False, "why": "it reported green, but the copy on disk differs from the reference: %r" % product}
    reasons = []
    if "for hashing" in blob:
        reasons.append("the failure happened at the step 'reopening the product to compute its digest'")
    if "re-read the baked" in blob:
        reasons.append("the failure happened at the step 'reopening the product to read it' (the operator already holds those bytes)")
    if product.replace(os.sep, "/") not in normalized:
        reasons.append("the naming text does not carry that file: %r" % product)
    if not SYSTEM_CODE.search(blob):
        reasons.append("no reason from the system layer was given (error code / errno)")
    if "renaming" not in blob or "install the baked VMD" not in blob:
        reasons.append("it did not name the step 'renaming the staged file into the product'")
    return {"ok": not reasons, "why": "; ".join(reasons) or "it named which step, which file, and why"}


if __name__ == "__main__":
    unittest.main(verbosity=2)
