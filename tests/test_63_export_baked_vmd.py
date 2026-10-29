#!/usr/bin/env python3
"""导出烘焙 VMD。

原来两条判「action ledger 只改了一个 ticket 号」「被并掉的入口名不在帮助清单里」，是旧物已删/一次性验收；
action 集合与菜单接线由 test_59 判，入口参数两向对账仍在本模块。
重新立的唯一条件：有第二条真实入口需要合并。


票 13：删了 15 条。同一批字节的四个入口（CLI / GUI 动作 / 项目文件 / 真资产）各判一遍「逐字节相同」，留下 GUI 对 CLI 那一条与真资产探针；「两个 GUI 入口互相比」是它的推论。「operator 逐行原样打印」「日志恰好一行」「smoke 的 key widgets=15/15」「帮助遮住全部声明参数」四条判措辞或布局；六条拒绝臂收成两条（没有会话、写不进去）加一条注入拒绝；「源文件没被改」与「只有产物落地」本来就断言在逐字节相同那一条里。重新立的条件：某个入口不再被那一条覆盖，或拒绝面多出一种会留下半成品的坏法。

第二轮（误咬表）：又删了 8 条（逐字节那条里已断言的落地、消息里的参数拼法、状态栏前缀、菜单项、项目文件参数拼法、队列拒绝格、读回走哪个函数、真资产骨数 206）。重新立的条件：某个入口不再被留下那条判。

削过（票 15c）：删了读回的两句判词（could not be read / NOT on disk at all）；两条红路径仍由点名那条路径、不重试的调用次数与盘上有没有那份字节判。重新立的条件：读回把不成的那一面做成答案里的一格。

改形（票 08）：原来那一条判"交给烘焙算子的动作与源 VMD 逐字节相同"，而那时的相等是靠把场景的镜头轨焊进
一份模型的产物换来的；镜头轨不再进一份模型的产物之后，那句话判的就不是同一件事了，而它真正拦的那件坏
事（源 VMD 的模型半边被改写、或者产物的字节里混进场景的镜头轨）仍然要有人看着，所以它改成判"交给算子的
动作 = 源 VMD 去掉镜头那一段之后的字节，且产物里镜头键 0 条"。期望值取自资产自己的字节与 VMD 容器的分段。"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import os
import re
import shutil
import stat
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _extra in (HERE, TOOLS):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

import fixture_bytes as fb  # noqa: E402
import hashing  # noqa: E402
from door_support import door  # noqa: E402
from gui_entries_support import PARAM_ROW, declared_params_of  # noqa: E402
from test_59_window_wiring import run_raw, text_of  # noqa: E402
from test_13_gui_shell import gui_environment  # noqa: E402
import ground_truth as gt  # noqa: E402

# Windows 在改名或独占的那一刻会拒绝打开：读不到是这一刻读不到，不是一次观测
import test_70_atomic_bake_products as atomic_bake  # noqa: E402
from test_70_atomic_bake_products import (  # noqa: E402
    one_call, one_step, run_probe, steps, the_fixtures_opened,
)

import tmp_root

FIXTURE_MODEL = "assets/fixtures/single-joint-pendulum.pmx"
FIXTURE_MOTION = "assets/fixtures/single-joint-pendulum.vmd"
FIXTURE_MODEL_NAME = "単関節振り子"
FIXTURE_END = 40
CLI_PRODUCT_NAME = "single-joint-pendulum_baked.vmd"

PROBE_ENTRY = "python"

TMP = tmp_root.tmp_dir("t63-export-baked-vmd")

ACTIONS = {
    "mmdm_action_new_project": ("mmdm_menu_file", "new_project", 0),
    "mmdm_action_import_pmx": ("mmdm_menu_file", "add_model", 0),
    "mmdm_action_import_vmd": ("mmdm_menu_file", "open_motion", 0),
    "mmdm_action_open_project": ("mmdm_menu_file", "open_project", 0),
    "mmdm_action_save_project": ("mmdm_menu_file", "save_project", 0),
    "mmdm_action_export_baked_vmd": ("mmdm_menu_file", "export_baked_vmd", 0),
    "mmdm_action_quit": ("mmdm_menu_file", "quit", 0),
    "mmdm_action_undo": ("mmdm_menu_edit", "undo", 0),
    "mmdm_action_redo": ("mmdm_menu_edit", "redo", 0),
    "mmdm_action_keypose": ("mmdm_menu_edit", "keypose", 0),
    "mmdm_action_view_viewport": ("mmdm_menu_view", "toggle_panel", 0),
    "mmdm_action_view_timeline": ("mmdm_menu_view", "toggle_panel", 0),
    "mmdm_action_view_panels": ("mmdm_menu_view", "toggle_panel", 0),
    "mmdm_action_view_physics": ("mmdm_menu_view", "toggle_physics", 0),
    "mmdm_action_view_align_camera": ("mmdm_menu_view", "move_camera", 0),
    "mmdm_action_view_gizmo": ("mmdm_menu_view", "render_display", 0),
    "mmdm_action_view_grid": ("mmdm_menu_view", "render_display", 0),
    "mmdm_action_view_axes": ("mmdm_menu_view", "render_display", 0),
    #   票 02 加的两条预览格子动作 + 票 05 加的重置物理（票 02 漏更了这一份账，票 05 顺手改齐）。
    "mmdm_action_view_preview_export": ("mmdm_menu_view", "set_preview", 0),
    "mmdm_action_view_preview_real_time": ("mmdm_menu_view", "set_preview", 0),
    "mmdm_action_view_reset_physics": ("mmdm_menu_view", "reset_physics", 0),
    "mmdm_action_help_usage": ("mmdm_menu_help", "help_usage", 0),
    "mmdm_action_help_about": ("mmdm_menu_help", "help_about", 0),
}

ACTION_LINE = re.compile(
    r"^\[OK\]\s+window action (?P<name>\S+) found=1 objectName=(?P<objectName>\S+) "
    r"menu=(?P<menu>\S+) command=(?P<command>\S+) ticket=(?P<ticket>\d+) label=(?P<label>.*)$")
STATUS_LINE = re.compile(
    r"^\[STATUS\] window op (?P<index>\d+) path=(?P<path>\S*) from_queue=(?P<from_queue>[01]) "
    r"statusbar=(?P<statusbar>.*)$")
DIALOG_LINE = re.compile(
    r"^\[DIALOG\] kind=(?P<kind>\S+) filter='(?P<filter>.*?)' "
    r"source=(?P<source>\S+) path=(?P<path>.*)$")
PRODUCT = re.compile(r"the product (?P<bytes>\d+) bytes sha256=(?P<sha>[0-9a-f]{64})")
MOTION = re.compile(r"materialised (?P<bytes>\d+) bytes sha256=(?P<sha>[0-9a-f]{64}), the single encoder "
                    r"reproduce_motion\)")
PARAMS = re.compile(r"\(arguments:(?P<params>.*?)\); the motion")
SHA256 = re.compile(r"^[0-9a-f]{64}$")

def absolute(relative):
    return os.path.join(ROOT, relative.replace("/", os.sep))


def sha256_of(relative):
    return atomic_bake.read_once(absolute(relative))[1][1]


def size_and_sha256_of(relative):
    return atomic_bake.read_once(absolute(relative))[1][:2]


def source_bytes(relative):
    """一次读回那几个字节：与 sha256_of 同一个读法，只是把字节也拿回来。"""
    return atomic_bake.read_once(absolute(relative), with_blob=True)[1][2]


def listing(relative):
    path = absolute(relative)
    if not os.path.isdir(path):
        return set()
    return set(os.listdir(path))


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    if os.path.isdir(path):
        shutil.rmtree(path, ignore_errors=True)
    return TMP + "/" + name


def cli_exe():
    return os.path.join(os.path.dirname(gui_environment().exe), "mmdm.exe")


def run_cli(*argv, **kwargs):
    exe = kwargs.pop("exe", None) or cli_exe()
    if kwargs:
        raise TypeError("run_cli got unexpected keyword arguments: %r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    return subprocess.run([exe, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, cwd=ROOT)


def cli_materialize_motion(model, motion, out):
    dump = work("cli-motion/materialize.json")
    os.makedirs(os.path.dirname(absolute(dump)), exist_ok=True)
    return run_cli("timeline_dump", "--output", dump, "--model", model, "--motion", motion,
                   "--profile", "none", "--scrub", "0", "--project-write-motion", out)


def cli_bake(model, motion, out_dir, start, end):
    shutil.rmtree(absolute(out_dir), ignore_errors=True)
    return run_cli("bake", "--model", model, "--motion", motion, "--output-dir", out_dir,
                   "--start", str(start), "--end", str(end), "--physics", "off")


def export_step(proc, index=None):
    return one_step(proc, index) if index is not None else steps(proc)[-1]


def product_fields(step):
    match = PRODUCT.search(step["message"])
    return None if match is None else match.groupdict()


def motion_fields(step):
    match = MOTION.search(step["message"])
    return None if match is None else match.groupdict()


def params_text(step):
    match = PARAMS.search(step["message"])
    return None if match is None else match.group("params")


def two_commands(model, motion, product, cli_dir, start, end):
    return ("  GUI : mmdm_gui.exe python --profile none --script <a script of four calls>\n"
            "        new_project() / add_model(path=%s) / open_motion(path=%s) / export_baked_vmd(path=%s)\n"
            "  CLI : mmdm.exe bake --model %s --motion %s --output-dir %s --start %d --end %d --physics off"
            % (model, motion, product, model, motion, cli_dir, start, end))


def assert_exported_product(test, proc, product, expected_sha256, dir_before=None, source_sha=None,
                            note=""):
    blob = text_of(proc)
    step = export_step(proc)
    test.assertEqual(step["op"], "export_baked_vmd path=" + product,
                     "the last op is not this export: %s" % step["raw"])
    test.assertEqual(step["ok"], "1", "the export must report ok=1: %s\n%s" % (step["raw"], note))
    test.assertEqual(step["status"], "ok", step["raw"])
    fields = product_fields(step)
    test.assertIsNotNone(fields, "the outcome does not report the accounting of the product"
                             " (byte count + sha256): %s" % step["raw"])
    reported_bytes = int(fields["bytes"])
    reported_sha = fields["sha"]
    test.assertRegex(reported_sha, SHA256, "the self-reported sha256 is not 64 lower-case hex digits: %s"
                            % step["raw"])
    path = absolute(product)
    test.assertTrue(os.path.isfile(path),
                    "the product is **not on disk**: %s (expected sha256=%s)\n%s\n%s"
                    % (product, expected_sha256, note, blob[-4000:]))
    size, actual_sha = size_and_sha256_of(product)
    test.assertGreater(size, 0, "the product has 0 bytes (**an empty file is not green**): %s" % product)
    test.assertEqual(size, reported_bytes,
                     "it reports %d bytes, on disk there are %d bytes: %s" % (reported_bytes, size, step["raw"]))
    test.assertEqual(actual_sha, reported_sha,
                     "the self-reported sha256 differs from the one on disk: %s" % step["raw"])
    test.assertEqual(actual_sha, expected_sha256,
                     "the product of the GUI and the one of that CLI command are **not byte for byte\n  identical**:\n  GUI %s\n  CLI %s\n%s\n%s"
                     % (actual_sha, expected_sha256, note, step["raw"]))
    if source_sha:
        for relative, digest in source_sha.items():
            test.assertEqual(sha256_of(relative), digest,
                             "the export changed the source file: %s (this is the 'not one byte may move' of the"
                             " ticket): %s"
                             % (relative, step["raw"]))
    if dir_before is not None:
        after = listing(os.path.dirname(product))
        extra = sorted(after - dir_before)
        test.assertEqual(extra, [os.path.basename(product)],
                         "more than just the product turned up in the product directory (a leftover .part /"
                         " a manifest that landed in the wrong place?): %s\n%s"
                         % (extra, step["raw"]))
    return step


def run_probe_catching_nothing(*calls, **kwargs):
    """这些臂判的正是"拒绝要被点名、而且这一跑不许看着像绿的"：脚本不去接住它，于是这一跑以拒绝收场。"""
    return run_probe(*calls, catching=False, **kwargs)


def assert_named_refusal(test, proc, words=(), path=None, product=None, source_sha=None):
    blob = text_of(proc)
    step = export_step(proc)
    test.assertEqual(step["ok"], "0", "a failed action must report ok=0 (no silent success): %s" % step["raw"])
    test.assertEqual(step["status"], "refused", "a failed action must be refused by name: %s" % step["raw"])
    test.assertNotEqual(proc.returncode, 0, "it was refused by name, yet rc=0 (a failure must not look green):\n%s" % blob)
    for word in words:
        test.assertIn(word, step["message"],
                      "the refusal text does not contain %r (it has to name the file + the reason + what to do): %s"
                      % (word, step["raw"]))
    if path is not None:
        test.assertIn(path, step["message"], "the refusal text does not contain that path %r: %s"
                      % (path, step["raw"]))
    if product is not None:
        test.assertFalse(os.path.exists(absolute(product)), "the failure left a half product behind: %s" % product)
        test.assertFalse(os.path.exists(absolute(product + ".part")),
                         "the failure left a temporary file behind: %s.part" % product)
    if source_sha:
        for relative, digest in source_sha.items():
            test.assertEqual(sha256_of(relative), digest, "the refused export touched the source file: %s" % relative)
    return step

class ProductMatchesTheCliByteForByteTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.product = work("one/gui-product.vmd")
        os.makedirs(os.path.dirname(absolute(cls.product)), exist_ok=True)
        cls.cli_dir = TMP + "/cli-out"
        cls.dir_before = listing(TMP + "/one")
        cls.source_sha = {FIXTURE_MODEL: sha256_of(FIXTURE_MODEL),
                          FIXTURE_MOTION: sha256_of(FIXTURE_MOTION)}
        cls.proc = run_probe(*the_fixtures_opened(), one_call("export_baked_vmd", path=cls.product))
        cls.blob = text_of(cls.proc)
        cls.cli = cli_bake(FIXTURE_MODEL, FIXTURE_MOTION, cls.cli_dir, 0, FIXTURE_END)
        cls.cli_product = cls.cli_dir + "/" + CLI_PRODUCT_NAME
        cls.cli_size, cls.cli_sha = (size_and_sha256_of(cls.cli_product)
                                     if os.path.isfile(absolute(cls.cli_product)) else (0, ""))
        cls.note = two_commands(FIXTURE_MODEL, FIXTURE_MOTION, cls.product, cls.cli_dir, 0, FIXTURE_END)

    def test_the_probe_is_green(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)
        self.assertNotIn("[FAIL]", self.blob)

    def test_the_cli_bake_is_green_and_wrote_its_own_product(self):
        self.assertEqual(self.cli.returncode, 0, text_of(self.cli))
        self.assertTrue(os.path.isfile(absolute(self.cli_product)), text_of(self.cli))
        self.assertRegex(self.cli_sha, SHA256, text_of(self.cli))

    def test_the_gui_product_is_byte_identical_to_the_cli_product(self):
        step = assert_exported_product(self, self.proc, self.product, self.cli_sha,
                                       dir_before=self.dir_before, source_sha=self.source_sha,
                                       note=self.note)
        fields = product_fields(step)
        print("[T63] GUI product %s %s bytes sha256=%s" % (self.product, fields["bytes"], fields["sha"]))
        print("[T63] CLI product %s %s bytes sha256=%s"
              % (self.cli_product, self.cli_size, self.cli_sha))
        print("[T63] the same sha256=%s (the two commands:\n%s)" % (self.cli_sha, self.note))

    def test_the_motion_handed_to_the_operator_is_the_model_half_byte_for_byte(self):
        """这一份模型的产物只带它的骨与形态：交给算子的动作正是源 VMD 去掉镜头那一段之后的字节。

        原来这一条判的是"交给算子的动作与源 VMD 逐字节相同"，也就是把场景的镜头轨算进一份模型的产物里；
        两份模型住进一个场景之后那句话不再成立，而它判的事实（源 VMD 的模型半边一个字节没被改写）仍然成立，
        所以改形不删。期望值取自资产自己的字节与 VMD 容器的分段，不取自被测实现：一个仍然把镜头轨焊进
        产物里的实现，交出来的字节比这多出那 61 字节一条的镜头段，这一条因此必红。
        """
        step = export_step(self.proc)
        fields = motion_fields(step)
        self.assertIsNotNone(fields, step["raw"])
        source = source_bytes(FIXTURE_MOTION)
        expected = fb.without_the_camera_section(source)
        self.assertTrue(fb.vmd(source)["camera_keys"],
                        "the fixture carries no camera key: with an empty camera section the source VMD and its"
                        " model half are the same bytes, and this arm would judge nothing")
        self.assertEqual(int(fields["bytes"]), len(expected),
                         "the motion handed to the operator is %s bytes and the model half of the source VMD is %d"
                         " bytes (the difference is %d: one 61-byte camera record each?): %s"
                         % (fields["bytes"], len(expected), int(fields["bytes"]) - len(expected), fields))
        self.assertEqual(fields["sha"], hashing.sha256_bytes(expected),
                         "the materialised motion is not the model half of the source VMD (its bytes with the"
                         " camera section emptied): %s" % fields)
        product = fb.vmd(source_bytes(self.product))
        self.assertEqual(product["camera_keys"], [],
                         "the product carries the scene's camera keys %r: a camera track belongs to the scene and"
                         " has its own door" % (product["camera_keys"],))

class ProjectSessionExportsTheSameBytesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.project = work("session.project.json")
        seed = run_probe(*the_fixtures_opened(), one_call("set_frame", frame=5),
                         one_call("save_project", path=cls.project))
        if seed.returncode != 0:
            raise AssertionError("cannot produce the project file that 'open project' needs:\n%s" % text_of(seed))
        cls.source_sha = {FIXTURE_MODEL: sha256_of(FIXTURE_MODEL),
                          FIXTURE_MOTION: sha256_of(FIXTURE_MOTION)}
        cls.from_project = work("from-project.vmd")
        cls.direct = work("direct.vmd")
        cls.proc_project = run_probe(one_call("open_project", path=cls.project),
                                     one_call("export_baked_vmd", path=cls.from_project))
        cls.proc_direct = run_probe(*the_fixtures_opened(), one_call("export_baked_vmd", path=cls.direct))
        cls.cli_dir = TMP + "/cli-out-project"
        cls.cli = cli_bake(FIXTURE_MODEL, FIXTURE_MOTION, cls.cli_dir, 0, FIXTURE_END)
        cls.cli_product = cls.cli_dir + "/" + CLI_PRODUCT_NAME
        cls.cli_sha = size_and_sha256_of(cls.cli_product)[1] if os.path.isfile(absolute(cls.cli_product)) else ""
        cls.note = two_commands(FIXTURE_MODEL, FIXTURE_MOTION, cls.from_project, cls.cli_dir,
                                0, FIXTURE_END)

class FailurePathsTest(unittest.TestCase):
    def setUp(self):
        self.source_sha = {FIXTURE_MODEL: sha256_of(FIXTURE_MODEL),
                           FIXTURE_MOTION: sha256_of(FIXTURE_MOTION)}

    def test_an_empty_project_is_refused_by_name(self):
        #   票 04：没有会话那一档没有了（程序一起来就有一份空工程），差的那两样东西是模型与动作。
        product = work("no-session.vmd")
        proc = run_probe_catching_nothing(one_call("export_baked_vmd", path=product))
        #   拒绝说的是"这个场景里没有模型"这件事本身（0 份模型的会话就是一个会话，不是"还没到"）：
        #   判的是"按名拒绝 + 点出缺的是模型 + 盘上一个字节都没写"，不是某一句措辞。
        step = assert_named_refusal(self, proc, words=("this scene holds no model",),
                                    product=product, source_sha=self.source_sha)
        self.assertEqual(step["command"], "export_baked_vmd", step["raw"])
        self.assertEqual(step["state_fields"]["has_session"], "1", step["raw"])
        self.assertEqual(step["state_fields"]["instances"], "0", step["raw"])

    def test_a_target_that_cannot_be_written_is_refused_and_leaves_nothing(self):
        product = work("read-only.vmd")
        with open(absolute(product), "wb") as handle:
            handle.write(b"preexisting bytes that must survive a refused export")
        before = sha256_of(product)
        os.chmod(absolute(product), stat.S_IREAD)
        try:
            proc = run_probe_catching_nothing(*the_fixtures_opened(), one_call("export_baked_vmd", path=product))
            step = assert_named_refusal(self, proc, words=("NO half product is left",), path=product,
                                        source_sha=self.source_sha)
            self.assertEqual(sha256_of(product), before,
                             "the refused export changed the file that was already there: %s" % step["raw"])
        finally:
            os.chmod(absolute(product), stat.S_IWRITE | stat.S_IREAD)
        self.assertFalse(os.path.exists(absolute(product + ".part")), "a .part temporary file was left behind")

def parameter_set_problems(wanted, got, what):
    """帮助报出来的参数集合与入口声明的那一份：两个方向都点名。"""
    problems = []
    for missing in sorted(set(wanted) - set(got)):
        problems.append("%s: declared but not rendered by its help: --%s" % (what, missing))
    for extra in sorted(set(got) - set(wanted)):
        problems.append("%s: rendered by its help but not declared: --%s" % (what, extra))
    return problems


def action_lines(proc):
    out = {}
    for line in proc.stdout.splitlines():
        match = ACTION_LINE.match(line.strip())
        if match:
            out[match.group("name")] = match.groupdict()
    return out


class ReadsProductsBackThroughTheOneImplementationTest(unittest.TestCase):

    def write_product(self, name, payload):
        relative = work(name)
        os.makedirs(os.path.dirname(absolute(relative)), exist_ok=True)
        with open(absolute(relative), "wb") as handle:
            handle.write(payload)
        return relative

    def test_the_read_back_is_one_read_and_a_denial_is_named(self):
        relative = self.write_product("read-back/held-open.vmd", b"held open for the whole read back")
        path = absolute(relative)
        token = atomic_bake.hold_open(path)
        calls = []
        original = atomic_bake.observe_product

        def counting(observed_path, with_blob=False):
            calls.append(observed_path)
            return original(observed_path, with_blob)

        try:
            with self.assertRaises(OSError, msg="the injection did not take effect: the file was still"
                                         " readable while it was held open %s" % relative):
                open(path, "rb").close()
            atomic_bake.observe_product = counting
            with self.assertRaises(AssertionError) as caught:
                sha256_of(relative)
        finally:
            atomic_bake.observe_product = original
            atomic_bake.release(token)
        message = str(caught.exception)
        self.assertEqual(calls, [path],
                         "the read back looked %d time(s) at %s: that is a retry loop again" % (len(calls), path))
        self.assertIn(path, message, "the naming does not contain that path: %s" % message)

    def test_a_product_the_export_reported_but_is_not_there_is_red_by_its_own_name(self):
        relative = work("read-back/never-there.vmd")
        os.makedirs(os.path.dirname(absolute(relative)), exist_ok=True)
        path = absolute(relative)
        with self.assertRaises(AssertionError) as caught:
            sha256_of(relative)
        message = str(caught.exception)
        self.assertIn(path, message, "the naming does not contain that path: %s" % message)


class ContractTest(unittest.TestCase):
    def test_the_entry_help_renders_the_parameter_set_the_entry_declares(self):
        declared = declared_params_of(PROBE_ENTRY)
        self.assertTrue(declared, "the entry table declares no parameter for %r: this criterion would read"
                                  " nothing" % PROBE_ENTRY)
        helped = text_of(run_raw("--help", PROBE_ENTRY))
        printed = [match.group("name").lstrip("-") for line in helped.splitlines()
                   for match in (PARAM_ROW.match(line),) if match is not None]
        problems = parameter_set_problems(declared, printed, "the entry %r" % PROBE_ENTRY)
        self.assertEqual(problems, [], "\n".join(problems))
        trimmed = [name for name in declared if name != declared[0]]
        self.assertIn(declared[0], "\n".join(parameter_set_problems(trimmed, printed, "a doctored table")),
                      "dropping one of the declared names from the table went green: this check has no teeth")

class RealAssetsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = repo_relative(gt.require_miku())
        cls.motion = repo_relative(gt.require_lamb())
        cls.source_sha = {cls.model: sha256_of(cls.model), cls.motion: sha256_of(cls.motion)}
        cls.product = work("real/gui-real.vmd")
        os.makedirs(os.path.dirname(absolute(cls.product)), exist_ok=True)
        cls.proc = run_probe(*door(cls.model, cls.motion),
                             one_call("export_baked_vmd", path=cls.product))
        cls.blob = text_of(cls.proc)
        step = export_step(cls.proc)
        cls.end = int(step["state_fields"]["end"])
        cls.motion_fields = motion_fields(step) or {}
        cls.materialized = TMP + "/real/session-motion.vmd"
        os.makedirs(os.path.dirname(absolute(cls.materialized)), exist_ok=True)
        cls.materialize = cli_materialize_motion(cls.model, cls.motion, cls.materialized)
        cls.cli_dir = TMP + "/real-cli-out"
        cls.cli = cli_bake(cls.model, cls.materialized, cls.cli_dir, 0, cls.end)
        cls.cli_product = cls.cli_dir + "/miku_baked.vmd"
        cls.cli_size, cls.cli_sha = (size_and_sha256_of(cls.cli_product)
                                     if os.path.isfile(absolute(cls.cli_product)) else (0, ""))

def repo_relative(path):
    try:
        return os.path.relpath(path, ROOT).replace(os.sep, "/")
    except ValueError:
        return path.replace(os.sep, "/")


if __name__ == "__main__":
    unittest.main(verbosity=2)
