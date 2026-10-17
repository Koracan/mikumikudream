#!/usr/bin/env python3
"""Two processes exporting the same repo-relative target: can they share anything on disk, and can a
reader of the final path ever see a "complete but not final" product?

The window that makes this judgeable comes from the real assets: the bake encodes and writes its
product exactly once - into a staging name (83 MB on the real asset), never into the final path - and
the final path is established by a single rename at the very end. The poller samples that final path,
so a product that showed up there before it was final (a write without the staging name, or a second
write to the same path) would be seen and judged; and a run that fails anywhere before that rename has
to leave neither a product nor half a product behind.

**判据"看几眼"这件事由产品说，不由判据自己睡（load 族票 13）**：以前那个探针每 10 ms 睡一眼，"我
看了多少眼"的数是判据自己睡出来的 —— 机器一忙它就变小，于是那条"我有没有够多的眼"的判据**会**因
负载变红（census A12 / E2）；"写完立刻读回来"那条读回靠重试磨机器（睡一觉再试 + 一个上界），忙的时候
一样把负载报成"产物长时间读不回来"。

所以产品自己报出它那一侧的事实（src/operators/export_report.h，$MMDM_EXPORT_PROGRESS=stdout）：

    [PROGRESS] export event=<n> frame=<done>/<total>        每一条进度事件一行，序号由产品自己编（1 起）
    [COMMIT] export event=rename path=… bytes=… sha256=… events=…
        提交那一刻（**那一次 rename**）：它正在写哪条路径、写出来多少字节、摘要是什么、这一趟报了几条事件

判据于是按「产品报一条事件，我就看那条最终路径一眼」说话 —— **一眼不落**：看几次由产品的条数决定，
与这台机器忙不忙无关。而"该读到什么"也有证人（产品自报的路径与摘要）：读回只有**一次**，读一次就下
结论，不再靠重试。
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
SHA256 = re.compile(r"^[0-9a-f]{64}$")
SYSTEM_CODE = re.compile(r"(system error code|Win32 error|win32 error|errno)[^0-9]{0,4}\d+")

#   产品那条**自报**出口（本模块的证人开关）。字面量的主人是产品那一侧
#   （src/operators/export_report.h 的 export_report_env / export_report_value）；判据不读产品源码，
#   只在这里写同一对值并注明出处。缺省不存在：不设它时产品逐字不变（那一条另有判据）。
REPORT_SEAM = "MMDM_EXPORT_PROGRESS"
REPORT_MODE = "stdout"
#   它印出来的那两行的形状（行格式的主人同样是那个头文件；判据只读产品写下的字面量）：
#     [PROGRESS] export event=<n> frame=<done>/<total>
#     [PROGRESS] export event=<n> stage=<名> step=<s>/<ss>
#     [COMMIT] export event=rename path=<绝对路径> bytes=<n> sha256=<64 位十六进制> events=<这一趟报了几条>
PROGRESS_EVENT = re.compile(r"^\[PROGRESS\] export event=(?P<index>\d+) (?P<detail>\S.*)$")
COMMIT_EVENT = re.compile(r"^\[COMMIT\] export event=(?P<event>\S+) path=(?P<path>.+?) bytes=(?P<bytes>\d+) "
                          r"sha256=(?P<sha256>[0-9a-f]{64}) events=(?P<events>\d+)$")

#: 判据那一侧的记号：开始那一眼与提交那一眼（别的记号就是产品自报的事件序号）。
START = "start"
COMMIT = "commit"
#: 采样那份临时根（"两个导出同时出现过几个 scratch 目录"）的眼距：每 N 条事件采一次就够（那两个目录在
#: 整个并行窗口里都在），每条事件都去 listdir 一次只是白花时间。
SCRATCH_SAMPLE_EVERY = 50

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
#   票 13 之后这个数**更**是产品的事实：判据看的几眼由产品自报的事件决定，于是「连续几次读不到」
#   量的是"那条路径在产品的第几条到第几条事件之间一直读不回来"，与这台机器忙不忙无关。
UNREADABLE_LIMIT = 20           # 一次导出里允许出现的「读不到」次数
UNREADABLE_RUN_LIMIT = 5        # 连续「读不到」次数的上界（按产品自报的事件条数数）

INJECTIONS = ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_TIMELINE_SHRINK_LAST_FRAME",
              "MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE",
              "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS", "MMDM_PROFILES_DIR")


def absolute(relative):
    return os.path.join(ROOT, relative.replace("/", os.sep))


def tail(text, limit=4000):
    return (text or "")[-limit:]


def one_line(text, limit=200):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def same_path(path):
    """两条路径是不是同一条（产品报的是绝对路径，判据手里也是绝对的：只比大小写与分隔符的差别）。"""
    return os.path.normcase(os.path.normpath(os.path.abspath(path)))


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
    """只数「读不到」：次数与最长连续次数。跑动期间那几眼与读一次那条路用**同一个**数法。"""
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
    """「读不到」超过上界就不是噪声了：返回判词（空串 = 没超）。"""
    if unreadable <= UNREADABLE_LIMIT and longest_unreadable_run <= UNREADABLE_RUN_LIMIT:
        return ""
    return ("产物长时间读不回来：%d 次读不到（上界 %d）、最长连续 %d 次（上界 %d）"
            % (unreadable, UNREADABLE_LIMIT, longest_unreadable_run, UNREADABLE_RUN_LIMIT))


def tally_observations(observations, final_sha):
    """一串观测的账：「非最终现场」只收**读到过**的字节（同一种只记第一次见到），
    「读不到」由 unreadable_account 单独数，不进那一栏。记号是产品自报的事件序号（或起点/提交）。"""
    account = dict(unreadable_account(observations))
    account.update({"states": [], "not_final": [], "read": 0, "absent": 0})
    seen = set()
    for marker, observation in observations:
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
        account["states"].append((marker, size, digest))
        if verdict == VERDICT_NOT_FINAL:
            account["not_final"].append((marker, size, digest))
    return account


def read_once(path, with_blob=False):
    """把刚写下的产物读**一次** —— 本模块所有这类读盘（含 CLI 那份 83 MB 产物）都走这一条。

    一次就是一次：没有重试、没有睡眠、不看钟（票 13：判据里一律不取时间，也不靠重试磨机器 —— 一条
    "睡一会儿再试"的读回把它的结论交给了这台机器当时有多忙）。产品那一侧自报的路径与摘要
    （[COMMIT] 那一行）才是"该读到什么"的证人，判据读一次就能下结论。

    「读不到」因此不是噪声、也不再是重试的借口：它是这一次**给出的事实**，当场点名（哪条路径、系统
    那一层说什么）——而不是把它算成产物坏了。读的时候那一趟已经结束（不再有"正好撞上改名那一刻"
    的窗口），所以这一次读到的就是产品最后留在盘上的那份。
    """
    observation = observe_product(path, with_blob)
    kind, payload = observation
    if kind == OBSERVED_BYTES:
        return observation
    if kind == OBSERVED_ABSENT:
        raise AssertionError("reading the product back once: %s is NOT on disk at all" % path)
    raise AssertionError("reading the product back once: %s could not be read (%s) -- this criterion reads"
                         " once and names what it saw, it does not retry (a retry loop is what makes a"
                         " verdict depend on how busy this machine is)" % (path, payload))


def read_once_text(path):
    """读完一次之后的文本（同一套读法，只是要的是内容）。"""
    return read_once(path, with_blob=True)[1][2].decode("utf-8")


def digest_on_disk(path):
    """盘上那一份的摘要（读**一次**）。"""
    return read_once(path)[1][1]


def progress_event(line):
    """产品自报的一条进度事件 -> {"index": "3", "detail": "frame=3/41"}；不是那一行 -> None。"""
    match = PROGRESS_EVENT.match(line.strip())
    return match.groupdict() if match is not None else None


def commit_event(line):
    """产品自报的提交那一刻（那一次 rename）；不是那一行 -> None。"""
    match = COMMIT_EVENT.match(line.strip())
    return match.groupdict() if match is not None else None


def commit_of(commits, path):
    """那一组自报的提交里**这一条路径**上的那一个 —— 别的路径上的提交不算（一次导出里算子自己也装过
    一次盘：它装进自己的临时目录，那一条路径不是判据盯的这一条）。"""
    wanted = same_path(path)
    for row in commits:
        if same_path(row["path"]) == wanted:
            return row
    return None


def commit_line(text, path):
    """在**一段被打出来的输出**里找产品自报的那个提交（同一条路径）。"""
    rows = [row for row in (commit_event(line) for line in (text or "").splitlines()) if row is not None]
    return commit_of(rows, path)


def strip_own_report(text):
    """把产品自报的那几行拿掉：缝只开窗口 —— 拿掉之后，答案应当与不设缝那一跑逐行相同。"""
    return "".join(line for line in (text or "").splitlines(True)
                   if not line.startswith("[PROGRESS] export ") and not line.startswith("[COMMIT] export "))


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
    #   本模块的证人开关（缺省不存在的那条缝）：产品因此报出它自己的进度与提交。
    #   要"不设它"那一跑就把它覆盖成空串（空串 != stdout ⇒ 那一段一步都不走）。
    env[REPORT_SEAM] = REPORT_MODE
    for name, value in (extra or {}).items():
        env[name] = value
    return env


def gui_argv(ops, profile="none"):
    argv = ["window_probe", "--profile", profile]
    for op in ops:
        argv += ["--op", op]
    return argv


def start_gui_probe(cwd, ops, profile="none", extra_env=None):
    """起一次窗口探针。它的 stdout/stderr 走**管子**：产品自报的进度事件就是从那里一行一行读出来的
    （谁看谁收，见 Drain / ProductWatcher）。"""
    return subprocess.Popen([gui_environment().exe] + gui_argv(ops, profile), cwd=cwd,
                            env=probe_env(extra_env), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace")


def probe_text(proc):
    return "".join(proc.reader.lines)


def probe_steps(proc):
    return steps(types.SimpleNamespace(stdout=probe_text(proc)))


def run_cli(*argv, **kwargs):
    extra = kwargs.pop("env", None)
    if kwargs:
        raise TypeError("run_cli got surplus keyword arguments: %r" % (kwargs,))
    return subprocess.run([cli_exe(), *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=probe_env(extra), cwd=ROOT)


def cli_bake(model, motion, out_dir, env=None):
    shutil.rmtree(out_dir, ignore_errors=True)
    os.makedirs(out_dir, exist_ok=True)
    return run_cli("bake", "--model", model, "--motion", motion, "--output-dir", out_dir,
                   "--physics", "off", env=env)


def repo_relative(path):
    return os.path.relpath(path, ROOT).replace(os.sep, "/")


def scratch_names(root):
    try:
        entries = os.listdir(root)
    except OSError:
        return set()
    return set(name for name in entries if name.startswith(SCRATCH_PREFIX))


class Drain(threading.Thread):
    """把一条子进程的 stdout 收干：行就是**产品自己印的读数**（一次一行、阻塞读、本身不设界）。

    收下来的行同时留一份现场（log_path）：这一跑里产品说了什么，出问题时按原文贴出来。这是本模块
    **唯一**一条"等"的形状 —— 等下一行（对端写、我读）；它到不了就是 runner 那道停滞检测的事。
    """

    def __init__(self, stream, log_path=None):
        threading.Thread.__init__(self)
        self.daemon = True
        self.stream = stream
        self.handle = open(log_path, "w", encoding="utf-8") if log_path else None
        self.lines = []

    def take(self, line):
        self.lines.append(line)
        if self.handle is not None:
            self.handle.write(line)
            self.handle.flush()

    def run(self):
        for line in self.stream:
            self.take(line)

    @property
    def text(self):
        return "".join(self.lines)


class ProductWatcher(Drain):
    """一边导出、一边按**产品自报的进度事件**看那条最终路径：产品报一条事件，判据就看一眼。

    为什么不是"睡 10 ms 看一眼"：那个"我看了多少眼"的数是判据自己睡出来的 —— 机器一忙它就变小，
    于是判据会因为负载变红（census A12）。产品自报的条数是**产品的**事实：一条事件一眼，看几次与
    这台机器忙不忙无关，而"一眼不落"这句话因此是可判的（序号 1..N 无缺无重）。

    产品还在 [COMMIT] 那一行里说清它正在写哪条路径、提交是哪个事件（那一次 rename）、写出来的摘要
    是什么 —— 判据读一次就能下结论（不必重试，也不必赌那一瞬间读得到）。
    """

    def __init__(self, stream, product, scratch_root=None, log_path=None):
        Drain.__init__(self, stream, log_path)
        self.product = product
        self.scratch_root = scratch_root
        self.events = []            # 产品自报的进度事件（按到达顺序）
        self.looks = []             # (记号, 观测)：记号 = 事件序号 / START / COMMIT
        self.commits = []           # 产品自报的每一个提交（一次导出里算子自己也装过一次盘）
        self.scratch_seen = set()
        self.scratch_simultaneous_max = 0

    def look(self, marker):
        """看一眼那条最终路径（一次观测；「读不到」也在里面，不静默丢掉）。"""
        observation = observe_product(self.product)
        self.looks.append((marker, observation))
        return observation

    def sample_scratch(self):
        names = scratch_names(self.scratch_root)
        self.scratch_seen |= names
        self.scratch_simultaneous_max = max(self.scratch_simultaneous_max, len(names))

    def take(self, line):
        Drain.take(self, line)
        event = progress_event(line)
        if event is not None:
            self.events.append(event)
            self.look(int(event["index"]))
            if self.scratch_root is not None and len(self.events) % SCRATCH_SAMPLE_EVERY == 0:
                self.sample_scratch()
            return
        commit = commit_event(line)
        if commit is not None:
            self.commits.append(commit)
            if same_path(commit["path"]) == same_path(self.product):
                #   提交那一刻之后那一瞬也看一眼：之后那条路径上就该是这份字节了（"读不到"照样只是
                #   这一刻读不到，不在这里下判决）。
                self.look(COMMIT)
                if self.scratch_root is not None:
                    self.sample_scratch()

    def run(self):
        #   起点：产品还没报出任何事件。那一刻那条路径上什么都没有 —— 这是判据**按构造**开的局
        #   （路径是它自己清出来的一份新目录），也是"从空到产物只有一步"这句话的起点。
        self.look(START)
        if self.scratch_root is not None:
            self.sample_scratch()
        Drain.run(self)


def the_reading(watcher, path):
    """一份读数：**产品自报的事实** + 判据自己那几眼 + 读**一次**读回来的那一份。

    path   判据盯的那条最终路径
    events 产品自报的进度事件序号（按到达顺序；判据为每一条看了一眼睛，所以两者一一对应）
    looks  (记号, 观测)：记号 = 事件序号 / START / COMMIT
    commit 产品自报的、这一条路径上的那个提交（那一次 rename），没有就是 None
    disk   读一次读到的那一份 (字节数, 摘要)；读不回来 ⇒ None，理由在 disk_note 里
    """
    reading = {"path": path,
               "events": [int(event["index"]) for event in watcher.events],
               "looks": list(watcher.looks),
               "commit": commit_of(watcher.commits, path),
               "disk": None,
               "disk_note": "",
               "report_tail": ""}
    try:
        reading["disk"] = read_once(path)[1][:2]
    except AssertionError as error:
        reading["disk_note"] = str(error)
    return reading


#: 两条点名的红线（票 13 的验收）：缺了提交那一行是**前提**没到位；盘上那份不是产品自报的那一份是
#: **证据**不是这一趟的。两条都不是"产品坏了"。
COMMIT_MISSING = "the premise did not hold: that event was never reported"
DIGEST_NOT_THIS_RUN = "this digest is not this run's"


def watched_path_problems(reading, path):
    """判「那条最终路径从来没出现过半份文件」+「产品自报的提交与摘要就是那条路径上那一份」。

    -> [点名的行]（空 = 成立）。每一条红都说清它是什么：**前提/证据**没到位（那个事件从没报出来 /
    这份摘要不是这一趟的），或者真的看到了坏东西（读到过的字节不是最终那一份）。判的全部是产品自报
    的事实与判据自己那几眼，不判时间、不判"我看了多少眼"（那个数由产品自报的条数给）。
    """
    problems = []
    commit = reading["commit"]
    events = reading["events"]
    looks = reading["looks"]
    if commit is None:
        return ["%s -- the export reported no commit event (the one rename) for %s. Without it no criterion"
                " can tell 'the product was installed by one rename' from 'something is on that path'; the"
                " export's own report of its progress is in the run's stdout: %s"
                % (COMMIT_MISSING, path, one_line(reading.get("report_tail", "")))]
    #  ⓪ 至少得真看过：一眼都没有的读数判不出任何东西（空列表不是绿）。
    if not looks:
        problems.append("this criterion never looked at the product path at all: it consumed %d progress"
                        " event(s) of the export's own report and took not one look at %s -- a verdict from"
                        " no look judges nothing" % (len(events), path))
    #  ① 产品自报的序号必须恰好是 1..N：缺一条、重一条、乱一条，"我一眼不落地看着"就不是真的。
    if events != list(range(1, len(events) + 1)):
        problems.append("the export's own numbering of its progress events is not 1..N without a gap or a"
                        " repeat: %s -- an event the export never let out leaves this criterion without"
                        " its witness (it watched %d event(s))" % (short_list(events), len(events)))
    #  ② 一眼一条：产品报了几条事件，判据就看了几眼（看几次由产品的条数决定，不由判据自己睡了几觉决定）。
    per_event = [marker for marker, _ in looks if isinstance(marker, int)]
    if per_event != events:
        problems.append("this criterion looked at the product path %d time(s) while the export reported %d"
                        " progress event(s): one look per reported event is what makes 'I watched every one"
                        " of those events without missing one' true" % (len(per_event), len(events)))
    if int(commit["events"]) != len(events):
        problems.append("the export's commit line says it reported %s progress event(s), %d of them reached"
                        " this criterion: the product's own count and what it let out do not agree"
                        % (commit["events"], len(events)))
    #  ③ 起点：那条路径在导出报出任何事件之前是空的（判据按构造开的局 —— 它自己清出来的新目录）。
    if looks and looks[0][1][0] != OBSERVED_ABSENT:
        problems.append("the premise did not hold: %s was not empty before the export reported anything"
                        " (the first look saw %s)" % (path, describe_observation(looks[0][1])))
    #  ④ 读到过字节的那几眼必须是最终那一份（"半份文件被看见"就在这里红）。
    #     **不**判"提交之前那条路径上一定没有字节"：产品在最后一条进度事件之后才改名，而判据那一眼
    #     可能被调度到晚于改名那一刻 —— 那种说法会把负载写进判决（机器一忙就变红），而它本来也不在
    #     这条判据要证的事情里：要证的是"读到的东西要么没有、要么就是最终那一份"。
    account = tally_observations(looks, commit["sha256"])
    if account["not_final"]:
        problems.append("the poll saw a product that exists but is not the final bytes: %s (the export"
                        " reported sha256=%s for that path)"
                        % (short_list(account["not_final"]), commit["sha256"]))
    #  ⑤ 产品自报的那份摘要是不是那条路径上那一份：读**一次**就对账。
    disk = reading["disk"]
    if disk is None:
        problems.append("the path the export reported it installed could not be read back at all: %s"
                        % one_line(reading.get("disk_note", "")))
    elif (int(commit["bytes"]), commit["sha256"]) != (disk[0], disk[1]):
        problems.append("%s: the export reported %s byte(s) sha256=%s for %s, the bytes on that path are"
                        " %d byte(s) sha256=%s" % (DIGEST_NOT_THIS_RUN, commit["bytes"], commit["sha256"],
                                                   path, disk[0], disk[1]))
    #  ⑥ 「读不到」超过上界就不是噪声了（账单来自跑动期间那几眼，按产品自报的事件条数数）。
    excuse = unreadable_excuse(account["unreadable"], account["longest_unreadable_run"])
    if excuse:
        problems.append("%s: %s" % (path, excuse))
    return problems


def describe_observation(observation):
    kind, payload = observation
    if kind == OBSERVED_ABSENT:
        return "absent"
    if kind == OBSERVED_UNREADABLE:
        return "unreadable (%s)" % one_line(payload, 80)
    return "%d bytes sha256=%s" % (payload[0], payload[1][:16])


def short_list(items, limit=12):
    items = list(items)
    if len(items) <= limit:
        return str(items)
    return "%s ... (%d in all)" % (str(items[:limit]), len(items))


def reading_line(reading):
    """一行读数（红绿都在这一行里看得见）：产品报了几条事件、判据看了几眼、提交那一刻、盘上那一份。"""
    commit = reading["commit"] or {}
    account = tally_observations(reading["looks"], commit.get("sha256") or "")
    chain = " -> ".join(state[2][:8] for state in account["states"]) or "(never read at all)"
    disk = reading["disk"]
    return ("the export numbered %d progress event(s) and this criterion looked %d time(s) (one look per"
            " event, plus the start and the commit); the commit names %s %s with sha256=%s; absent %d times /"
            " present %d times (read %d / unreadable at this instant %d, longest run %d, limit %d / run"
            " limit %d); %d distinct scene(s), %d non-final scene(s); disk: %s; scene chain: %s"
            % (len(reading["events"]), len([m for m, _ in reading["looks"] if isinstance(m, int)]),
               commit.get("event"), commit.get("path"), commit.get("sha256", ""), account["absent"],
               account["read"] + account["unreadable"], account["read"], account["unreadable"],
               account["longest_unreadable_run"], UNREADABLE_LIMIT, UNREADABLE_RUN_LIMIT,
               len(account["states"]), len(account["not_final"]),
               ("(unreadable)" if disk is None else "%d bytes sha256=%s" % (disk[0], disk[1][:16])), chain))


class ObservationClassifierTest(unittest.TestCase):
    """分类函数自己的判据：喂构造出来的观测（读不到 / 中间态 / 最终态），不靠偶发。

    记号在真读数里是**产品自报的事件序号**（或起点/提交那两眼）—— 这里喂构造出来的号：本模块里
    没有一处取时间，所以观测的记号也从来不是时刻。
    """

    FINAL_SHA = "f" * 64
    OTHER_SHA = "0" * 64
    DENIED = "Permission denied（errno 13）"
    SIZE = 4096

    def constructed(self):
        return [
            (START, (OBSERVED_ABSENT, None)),
            (1, (OBSERVED_UNREADABLE, self.DENIED)),
            (2, (OBSERVED_UNREADABLE, self.DENIED)),
            (3, (OBSERVED_BYTES, (self.SIZE, self.OTHER_SHA))),
            (4, (OBSERVED_BYTES, (self.SIZE, self.FINAL_SHA))),
            (5, (OBSERVED_UNREADABLE, self.DENIED)),
            (6, (OBSERVED_BYTES, (self.SIZE, self.FINAL_SHA))),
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
        self.assertEqual(account["not_final"], [(3, self.SIZE, self.OTHER_SHA)],
                         "'unreadable' was counted into the 'read a half-written product' column: %s" % account["not_final"])
        self.assertEqual(account["states"], [(3, self.SIZE, self.OTHER_SHA),
                                             (4, self.SIZE, self.FINAL_SHA)])
        self.assertEqual(account["unreadable"], 3)
        self.assertEqual(account["longest_unreadable_run"], 2)
        self.assertEqual(account["read"], 3)
        self.assertEqual(account["absent"], 1)

    def test_a_product_that_never_comes_back_is_red_by_its_own_name(self):
        forever = [(index, (OBSERVED_UNREADABLE, self.DENIED))
                   for index in range(UNREADABLE_LIMIT + 1)]
        self.assertIn("产物长时间读不回来", unreadable_excuse(**unreadable_account(forever)))
        self.assertEqual(unreadable_excuse(1, 1), "", "one or two instants of unreadability must not turn this criterion red")

    def test_a_long_run_of_unreadable_is_red_even_below_the_total_limit(self):
        stuck = [(index, (OBSERVED_UNREADABLE, self.DENIED))
                 for index in range(UNREADABLE_RUN_LIMIT + 1)]
        account = unreadable_account(stuck)
        self.assertEqual(account["unreadable"], UNREADABLE_RUN_LIMIT + 1)
        self.assertIn("产物长时间读不回来", unreadable_excuse(**account))

    def test_the_read_back_is_one_read(self):
        """读回那条路是**一次**：注进去计数一次，看到的就是一次读 —— 重试没有了（票 13）。"""
        path = work("read-once/one-read.vmd")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        payload = b"read back once, no retry"
        with open(path, "wb") as handle:
            handle.write(payload)
        calls = []
        original = observe_product

        def counting(observed_path, with_blob=False):
            calls.append(observed_path)
            return original(observed_path, with_blob)

        globals()["observe_product"] = counting
        try:
            size, digest = read_once(path)[1][:2]
        finally:
            globals()["observe_product"] = original
        self.assertEqual(calls, [path],
                         "the read back looked %d time(s) at %s: it is a retry loop again" % (len(calls), path))
        self.assertEqual((size, digest), (len(payload), hashing.sha256_bytes(payload)),
                         "what came back is not that batch of bytes")


class TheExportsOwnReportTest(unittest.TestCase):
    """产品那条**自报**出口自己的判据（$MMDM_EXPORT_PROGRESS=stdout，见 src/operators/export_report.h）。

    缝的纪律是三条（spec §Implementation Decisions 8）：① 设了它那个局面一定开出来；② 只开窗口，
    不改答案与产物字节；③ 缺省不存在（不设它时产品逐字不变）。三条都在这里判。
    """

    @classmethod
    def setUpClass(cls):
        #   两跑写**同一个输出目录**（同一条命令逐字一样那一次）：这样"拿掉自报那几行之后答案逐行
        #   相同"这句话才是逐字可比的。产物被第二跑覆盖，而两份字节本来就必须相同。
        cls.out_dir = work_dir("report-same-target")
        cls.seamed = cli_bake(FIXTURE_MODEL, FIXTURE_MOTION, cls.out_dir, env={REPORT_SEAM: REPORT_MODE})
        cls.plain = cli_bake(FIXTURE_MODEL, FIXTURE_MOTION, cls.out_dir, env={REPORT_SEAM: ""})
        cls.product = os.path.join(cls.out_dir, FIXTURE_PRODUCT)

    @staticmethod
    def events_of(blob):
        return [int(match.group("index"))
                for match in (PROGRESS_EVENT.match(line.strip()) for line in blob.splitlines())
                if match is not None]

    def test_with_the_seam_the_export_reports_every_event_and_its_commit(self):
        blob = text_of(self.seamed)
        self.assertEqual(self.seamed.returncode, 0, blob)
        events = self.events_of(blob)
        commit = commit_line(blob, self.product)
        self.assertEqual(events, list(range(1, len(events) + 1)),
                         "the export numbered its progress events %s: not 1..N without a gap" % short_list(events))
        self.assertGreater(len(events), 2,
                           "the export reported %d progress event(s) for a 41-frame fixture bake: that is not"
                           " the whole run" % len(events))
        self.assertIsNotNone(commit, "%s -- the export reported no commit event (the one rename) for %s:\n%s"
                             % (COMMIT_MISSING, self.product, tail(blob)))
        self.assertEqual(commit["event"], "rename",
                         "the commit event is not named as the one rename: %s" % commit)
        self.assertEqual(int(commit["events"]), len(events),
                         "the commit line says %s progress event(s) were reported, %d lines are on stdout"
                         % (commit["events"], len(events)))
        disk = digest_on_disk(self.product)
        self.assertEqual(commit["sha256"], disk,
                         "%s: the export reported sha256=%s for %s, the bytes on that path are sha256=%s"
                         % (DIGEST_NOT_THIS_RUN, commit["sha256"], self.product, disk))
        print("[T70] with $%s=%s: %d progress event(s), the commit names %s with sha256=%s"
              % (REPORT_SEAM, REPORT_MODE, len(events), commit["path"], commit["sha256"][:16]))

    def test_without_the_seam_not_one_line_and_the_answer_is_byte_for_byte_the_same(self):
        plain = text_of(self.plain)
        self.assertEqual(self.plain.returncode, 0, plain)
        self.assertNotIn("[PROGRESS] export", plain,
                         "the seam was not set and the export wrote progress lines anyway:\n%s" % tail(plain))
        self.assertNotIn("[COMMIT] export", plain,
                         "the seam was not set and the export wrote its commit line anyway:\n%s" % tail(plain))
        #   只开窗口：同一条命令、同一个输出目录，把自报那几行拿掉之后答案逐行相同。
        self.assertEqual(self.plain.stdout, strip_own_report(self.seamed.stdout),
                         "the seam changed the answer (not only the window):\n  without: %r\n  cleared: %r"
                         % (tail(self.plain.stdout, 1200), tail(strip_own_report(self.seamed.stdout), 1200)))
        #   产物逐字节不变（第二跑覆盖了第一跑那份）：盘上那份就是产品自报的那一份。
        commit = commit_line(text_of(self.seamed), self.product)
        self.assertIsNotNone(commit, COMMIT_MISSING)
        self.assertEqual(digest_on_disk(self.product), commit["sha256"],
                         "%s: the product the seam-on run reported is not the bytes on disk" % DIGEST_NOT_THIS_RUN)


class TheExportsOwnAccountTest(unittest.TestCase):
    """那条判定函数自己的判据（喂**构造出来的**读数，不靠偶发）：正控是空的，反证各自点名。

    反证的形状与票面要求的一致：缺了提交那一行要点"那个事件从没报出来"；换掉那份摘要要点"这份摘要
    不是这一趟的" —— 两条都不是"产品坏了"。
    """

    PATH = "C:/somewhere-out/out.vmd"
    FINAL_SHA = "f" * 64

    def healthy(self):
        commit = {"event": "rename", "path": self.PATH, "bytes": "4096", "sha256": self.FINAL_SHA,
                  "events": "3"}
        looks = [(START, (OBSERVED_ABSENT, None)),
                 (1, (OBSERVED_ABSENT, None)),
                 (2, (OBSERVED_ABSENT, None)),
                 (3, (OBSERVED_BYTES, (4096, self.FINAL_SHA))),
                 (COMMIT, (OBSERVED_BYTES, (4096, self.FINAL_SHA)))]
        return {"path": self.PATH, "events": [1, 2, 3], "looks": looks, "commit": commit,
                "disk": (4096, self.FINAL_SHA), "disk_note": "", "report_tail": ""}

    def test_a_healthy_reading_is_empty(self):
        self.assertEqual(watched_path_problems(self.healthy(), self.PATH), [],
                         "the judgement is red on a reading where nothing is wrong (it is not a judgement at all)")

    def test_a_commit_that_was_never_reported_names_the_missing_event(self):
        reading = self.healthy()
        reading["commit"] = None
        problems = watched_path_problems(reading, self.PATH)
        self.assertTrue(problems, "no commit event was reported and the judgement is still green: it has no teeth")
        self.assertTrue(all(COMMIT_MISSING in line for line in problems),
                        "that red does not name the premise: %s" % "\n".join(problems))
        #   同一份读数里产品那一半没有坏（事件与那几眼都在）⇒ 这条红点的只能是前提。
        self.assertEqual(reading["events"], [1, 2, 3])

    def test_a_digest_that_is_not_this_runs_names_the_digest(self):
        reading = self.healthy()
        reading["disk"] = (4096, "0" * 64)
        problems = watched_path_problems(reading, self.PATH)
        self.assertTrue(problems, "the bytes on disk are not the reported ones and the judgement is green")
        self.assertTrue(any(DIGEST_NOT_THIS_RUN in line for line in problems),
                        "that red does not name the digest: %s" % "\n".join(problems))

    def test_an_event_that_never_came_out_is_named(self):
        reading = self.healthy()
        reading["events"] = [1, 3]
        reading["looks"] = [(START, (OBSERVED_ABSENT, None)), (1, (OBSERVED_ABSENT, None)),
                            (3, (OBSERVED_BYTES, (4096, self.FINAL_SHA))),
                            (COMMIT, (OBSERVED_BYTES, (4096, self.FINAL_SHA)))]
        problems = watched_path_problems(reading, self.PATH)
        self.assertTrue(any("numbering" in line for line in problems),
                        "an event the export never let out is not named: %s" % "\n".join(problems))

    def test_a_start_that_was_not_empty_names_the_premise(self):
        #   起点那一眼睛（产品还没报出任何事件）看到那条路径上已经有东西了 ⇒ 这一局不是按构造开出来的
        #   （"从空到产物只有一步"这句话无从判起）—— 那条红必须点名**前提**，不是"产品坏了"。
        reading = self.healthy()
        reading["looks"] = [(START, (OBSERVED_BYTES, (4096, "1" * 64)))] + reading["looks"][1:]
        problems = watched_path_problems(reading, self.PATH)
        self.assertTrue(any("was not empty before the export reported anything" in line for line in problems),
                        "a start that was not empty is not named as a premise: %s" % "\n".join(problems))

    def test_a_look_that_read_something_else_is_named(self):
        #   "半份文件被看见"：某一眼读到的字节既不是最终那一份、路径也不是空的 ⇒ 那一条必须点名。
        reading = self.healthy()
        reading["looks"] = [(START, (OBSERVED_ABSENT, None)),
                            (1, (OBSERVED_BYTES, (1234, "1" * 64))),
                            (2, (OBSERVED_ABSENT, None)),
                            (3, (OBSERVED_BYTES, (4096, self.FINAL_SHA))),
                            (COMMIT, (OBSERVED_BYTES, (4096, self.FINAL_SHA)))]
        problems = watched_path_problems(reading, self.PATH)
        self.assertTrue(any("is not the final bytes" in line for line in problems),
                        "a half-written product that was really seen is not named: %s" % "\n".join(problems))

    def test_a_reading_that_was_never_taken_is_named(self):
        #   一眼都没看：这份读数判不出任何东西 —— 那条"最少看几眼"的红必须点名，而不是把空列表当绿。
        reading = self.healthy()
        reading["events"] = []
        reading["looks"] = []
        problems = watched_path_problems(reading, self.PATH)
        self.assertTrue(problems, "a reading with no look at all is green: the judgement judges nothing")
        self.assertTrue(any("never looked at the product path at all" in line for line in problems),
                        "that red does not name that no look was ever taken: %s" % "\n".join(problems))


class ProductLandsAtomicallyTest(unittest.TestCase):
    """夹具够快：判的是「产物被占着时怎么点名」与「算子判失败时谁来说清为什么」。"""

    @classmethod
    def setUpClass(cls):
        cls.reference_dir = work_dir("fixture-reference")
        cls.cli = cli_bake(FIXTURE_MODEL, FIXTURE_MOTION, cls.reference_dir)
        cls.reference_product = os.path.join(cls.reference_dir, FIXTURE_PRODUCT)
        cls.reference_commit = commit_line(text_of(cls.cli), cls.reference_product)
        cls.reference_sha = cls.reference_commit["sha256"] if cls.reference_commit else ""

    def test_the_reference_bake_is_green(self):
        self.assertEqual(self.cli.returncode, 0, text_of(self.cli))
        self.assertIsNotNone(self.reference_commit,
                             "%s -- the fixture bake reported no commit event (the one rename) for %s:\n%s"
                             % (COMMIT_MISSING, self.reference_product, tail(text_of(self.cli))))
        self.assertRegex(self.reference_sha, SHA256, text_of(self.cli))

    def test_the_manifest_carries_the_digest_of_the_product_that_is_on_disk(self):
        document = read_once_text(os.path.join(self.reference_dir, "manifest.json"))
        self.assertIn(self.reference_sha, document,
                      "the manifest cell and the digest the export reported it wrote are not the same batch"
                      " of bytes:\n%s" % document[:4000])
        #   那份摘要是不是落在盘上那一份上：读**一次**就对账（产品自报的路径与摘要就是"该读到什么"）。
        disk = read_once(self.reference_product)[1][:2]
        self.assertEqual((disk[0], disk[1]),
                         (int(self.reference_commit["bytes"]), self.reference_commit["sha256"]),
                         "%s: the export reported %s byte(s) sha256=%s for %s, the bytes on that path are"
                         " %d byte(s) sha256=%s" % (DIGEST_NOT_THIS_RUN, self.reference_commit["bytes"],
                                                    self.reference_commit["sha256"], self.reference_product,
                                                    disk[0], disk[1]))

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
            [os.path.join(ROOT, "build", "mmdm.exe"), "timeline_dump", "--output", absolute(TMP + "/real/materialize.json"),
             "--model", cls.model, "--motion", cls.motion, "--profile", "none", "--scrub", "0",
             "--project-write-motion", cls.materialized],
            capture_output=True, text=True, encoding="utf-8", errors="replace", env=probe_env(),
            cwd=ROOT)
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
        cls.cli = subprocess.Popen(
            [cli_exe(), "bake", "--model", cls.model, "--motion", cls.materialized,
             "--output-dir", cls.cli_dir, "--physics", "off"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
            errors="replace", env=probe_env(), cwd=ROOT)
        #   判据"看哪几眼"由**产品自报的事件**决定：这一条收的就是那趟 CLI 命令的 stdout（一次一行）。
        #   那条临时根只由它采（"两个导出同时出现过几个 scratch 目录"判的就是它）。
        cls.watcher = ProductWatcher(cls.cli.stdout, cls.cli_product, cls.temp_root,
                                     os.path.join(TMP, "cli-report.log"))
        cls.cli.reader = cls.watcher
        cls.probes = []
        for index, root in enumerate(cls.roots):
            proc = start_gui_probe(root, ["open-model:" + cls.model_abs, "open-motion:" + cls.motion_abs,
                                          "export-baked-vmd:out.vmd"])
            cls.probes.append(proc)
            proc.reader = Drain(proc.stdout, os.path.join(TMP, "probe-%d.log" % index))
        # ① 盯的是**GUI 那条目标路径**：它的产品由会话那一次 rename 建立（.part + 改名）。
        cls.gui_watcher = ProductWatcher(cls.probes[0].stdout, cls.products[0], None,
                                         os.path.join(TMP, "probe-0.log"))
        cls.probes[0].reader = cls.gui_watcher
        for thread in (cls.watcher, cls.probes[1].reader, cls.gui_watcher):
            thread.start()
        cls.cli.wait()
        for proc in cls.probes:
            proc.wait()
        for thread in (cls.watcher, cls.probes[1].reader, cls.gui_watcher):
            thread.join()
        #   收干净：管子读到头、现场也写完了，句柄就不再留着（留着只会在退出时报一次没人要的警告）。
        for reader in (cls.watcher, cls.probes[1].reader, cls.gui_watcher):
            if reader.handle is not None:
                reader.handle.close()
        for proc in (cls.cli, *cls.probes):
            if proc.stdout is not None:
                proc.stdout.close()
        #   产品那一侧自报的摘要：本模块的参照值取自**产品自己**写下的那一行（它装盘时算在手里那批
        #   字节上），而"盘上那份就是这一份"由判据读**一次**对账（见下面那条判据）。
        cls.cli_report = commit_of(cls.watcher.commits, cls.cli_product)
        cls.cli_sha = cls.cli_report["sha256"] if cls.cli_report else ""
        cls.cli_size = int(cls.cli_report["bytes"]) if cls.cli_report else 0

    def test_the_cli_reference_is_green_and_pins_the_bytes(self):
        self.assertEqual(self.cli.returncode, 0,
                         "the CLI command did not run:\n%s" % tail(self.watcher.text))
        self.assertIsNotNone(self.cli_report,
                             "%s -- the CLI command reported no commit event (the one rename) for %s, so this"
                             " module has no product to pin the other two runs against:\n%s"
                             % (COMMIT_MISSING, self.cli_product, tail(self.watcher.text)))
        self.assertRegex(self.cli_sha, SHA256, tail(self.watcher.text))
        print("[T70] CLI reference product %s %d bytes sha256=%s (the export's own report of what it installed)"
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
        self.assertTrue(self.cli_sha,
                        "the CLI command reported no digest at all, so 'the same bytes' judges nothing")
        for index, proc in enumerate(self.probes):
            blob = probe_text(proc)
            self.assertEqual(proc.returncode, 0, "the %d-th process did not run:\n%s" % (index, blob))
            step = probe_steps(proc)[-1]
            self.assertEqual(step["ok"], "1", "the export of the %d-th process is not green: %s" % (index, step["raw"]))
            self.assertEqual(step["status"], "ok", step["raw"])
            self.assertTrue(os.path.isfile(self.products[index]),
                            "the product of the %d-th process is not on disk: %s" % (index, self.products[index]))
            reported = commit_line(blob, self.products[index])
            self.assertIsNotNone(reported,
                                 "%s -- the %d-th process reported no commit event (the one rename) for %s:\n%s"
                                 % (COMMIT_MISSING, index, self.products[index], tail(blob)))
            self.assertEqual(reported["sha256"], self.cli_sha,
                             "the %d-th process reports a different batch of bytes than the CLI command"
                             " (%s vs %s): each run reports the digest it installed"
                             % (index, reported["sha256"], self.cli_sha))
            self.assertEqual(digest_on_disk(self.products[index]), self.cli_sha,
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
        """那条最终路径从来没出现过半份文件 —— 而"我看了多少眼"由**产品自报的进度事件条数**决定。

        判据等的是产品自己报出来的事件（一条事件一行、序号 1..N），每一条看一眼；产品还在 [COMMIT]
        那一行里说清它写的是哪条路径、提交是哪个事件（那一次 rename）、写出来的摘要是什么。它把两种
        结局分开 —— **绿**：那条路径在导出报出任何事件之前是空的（起点按构造开出来），此后每一眼读到
        的东西要么"没有"、要么就是产品自报的那一份字节（读一次对账）；**红**：读到过不是最终那一份的
        字节，或者产品自报的那个事件/摘要根本没到位（后两种红点的是**前提/证据**，不是"产品坏了"）。
        """
        for watcher, path in ((self.watcher, self.cli_product), (self.gui_watcher, self.products[0])):
            reading = the_reading(watcher, path)
            reading["report_tail"] = watcher.text or ""
            print("[T70] %s: %s" % (path, reading_line(reading)))
            problems = watched_path_problems(reading, path)
            self.assertEqual(problems, [], "\n".join(problems))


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
            digest = digest_on_disk(product)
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
