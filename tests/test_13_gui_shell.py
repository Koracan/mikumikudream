#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
#   冷启的数是 worker 里真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)
import dsh_root  # noqa: E402

EXE_ENV = "MMDM_GUI_EXE"
QT_ENV = "MMDM_QT_ROOT"
QT_VERSION = "6.11.2"
QT_ARCH = "msvc2022_64"

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
CHAIN_MODEL = os.path.join(FIXTURES, "chain-hang.pmx")
CHAIN_MOTION = os.path.join(FIXTURES, "chain-hang.vmd")
TMP = os.path.join(ROOT, "build", "test-tmp", "t13-gui-shell")

FETCH_QT = 'mise run fetch_qt'
BUILD_QT = 'set MMDM_QT_ROOT=<Qt 安装根> && mise run build'
TEST_QT = 'set MMDM_QT_ROOT=<Qt 安装根> && mise run test'

KEY_WIDGET_NAMES = ("mmdm_menubar", "mmdm_menu_help", "mmdm_central", "mmdm_viewport",
                    "mmdm_timeline", "mmdm_dock_outliner", "mmdm_dock_properties")
SIZED_WIDGET_NAMES = ("mmdm_central", "mmdm_viewport", "mmdm_timeline", "mmdm_dock_outliner",
                      "mmdm_outliner_tree", "mmdm_dock_properties", "mmdm_properties_body",
                      "mmdm_statusbar")

SIZE_LINE = re.compile(r"^\[OK\]\s+(?P<name>[A-Za-z_][A-Za-z0-9_]*)\s+\[[^\]]*\]: visible=1 "
                       r"size=(?P<width>\d+)x(?P<height>\d+)$")


def qt_sub():
    return ("qt", QT_VERSION, QT_ARCH)


def exe_candidates():
    candidates = []
    explicit = os.environ.get(EXE_ENV)
    if explicit:
        candidates.append((explicit, "$%s（显式指定）" % EXE_ENV, True))
    candidates.append((os.path.join(ROOT, "build", "mmdm_gui.exe"),
                       "<树根>/build/mmdm_gui.exe（mise run build 的产物）", False))
    return candidates


def qt_candidates():
    explicit = os.environ.get(QT_ENV)
    candidates = []
    for label, path in dsh_root.candidates(qt_sub(), anchor=ROOT):
        is_explicit = bool(explicit) and os.path.abspath(explicit) == path
        candidates.append((path, label, is_explicit))
    if dsh_root.main_checkout(ROOT)[0] is None:
        candidates.append((None, "<主检出>/.dsh/qt/%s/%s（拿不到：%s）"
                           % (QT_VERSION, QT_ARCH, dsh_root.main_checkout(ROOT)[1]), False))
    return candidates


def _render_candidates(label, candidates, ok):
    lines = ["     %s 的候选路径（按顺序找）：" % label]
    for index, (path, note, _explicit) in enumerate(candidates):
        if path is None:
            lines.append("       %d) %s -> 不可用" % (index + 1, note))
        else:
            lines.append("       %d) %s -> %s（%s）"
                         % (index + 1, path, "存在" if ok(path) else "不存在", note))
    return "\n".join(lines)


def skip_reason(exes, qts):
    qt_bin_ok = lambda path: os.path.isdir(os.path.join(path, "bin"))  # noqa: E731
    return (
        "缺 %s（或它运行所需的 <Qt>/bin）：GUI 目标只在 MMDM_QT_ROOT 通过 tools/verify_qt.py 的"
        "钉死校验并被构建过之后才存在 —— 干净克隆 / 没装 Qt 的机器上它本来就不该在。\n"
        "%s\n"
        "%s\n"
        "     怎么补：\n"
        "       1) %s        （装钉死的 Qt %s / win64_%s；<repo>\\.dsh 已 gitignore，不进 git）\n"
        "       2) %s\n"
        "       3) %s\n"
        % (os.path.join(ROOT, "build", "mmdm_gui.exe"),
           _render_candidates("<树根>/build/mmdm_gui.exe", exes, os.path.isfile),
           _render_candidates("<Qt 安装根>", qts, qt_bin_ok),
           FETCH_QT, QT_VERSION, QT_ARCH, BUILD_QT, TEST_QT))


class GuiEnvironment(object):
    __slots__ = ("exe", "qt_root", "qt_bin", "exe_note", "qt_note")

    def __init__(self, exe, qt_root, qt_bin, exe_note, qt_note):
        self.exe = exe
        self.qt_root = qt_root
        self.qt_bin = qt_bin
        self.exe_note = exe_note
        self.qt_note = qt_note


def resolve_gui_environment():
    exes = exe_candidates()
    chosen_exe = None
    for path, note, explicit in exes:
        if os.path.isfile(path):
            chosen_exe = (path, note, explicit)
            break
        if explicit:
            raise AssertionError(
                "$%s 显式指定了，但它不是一个文件：%s\n"
                "**显式指定却指空 = 红**（不是 skip）：要嘛改成真的路径，要嘛 unset 它。\n%s"
                % (EXE_ENV, path, _render_candidates("build/mmdm_gui.exe", exes, os.path.isfile)))

    qts = qt_candidates()
    qt_bin_ok = lambda path: os.path.isdir(os.path.join(path, "bin"))  # noqa: E731
    chosen_qt = None
    for path, note, explicit in qts:
        if path is not None and qt_bin_ok(path):
            chosen_qt = (path, note, explicit)
            break
        if explicit:
            raise AssertionError(
                "$%s 显式指定了，但它下面没有 bin/：%s\n"
                "**显式指定却指空 = 红**（不是 skip）：换机器时路径写错必须当场看得见。\n%s"
                % (QT_ENV, path, _render_candidates("<Qt 安装根>", qts, qt_bin_ok)))

    if chosen_exe is None or chosen_qt is None:
        raise unittest.SkipTest(skip_reason(exes, qts))
    return GuiEnvironment(chosen_exe[0], chosen_qt[0], os.path.join(chosen_qt[0], "bin"),
                          chosen_exe[1], chosen_qt[1])


_ENVIRONMENT = None


def gui_environment():
    global _ENVIRONMENT
    if _ENVIRONMENT is None:
        _ENVIRONMENT = resolve_gui_environment()
    return _ENVIRONMENT


# 命令行逐字一样的请求只起一次进程，这本账只在模块内共享（票 18 第 1 项）。
# 键里带上注入与平台：注入是判据的自变量，换了就是另一次实验。
# 落产物 / 截图 / 写文件 / **驱动 op** / **读真夹具** 的请求不进账：第二次调用要的是**新产物**
# 或**另一串 op**，不是上一次那一个。`--op` 也在名单里 —— 探针那一串 op 就是要真跑一遍的那件事；
# `--model` / `--motion` 在名单里 —— 带真夹具的会话每次都是另一次实验（帧号、缓存状态都不同）。
PRODUCT_MODES = ("--shot", "--screenshot", "--viewport-dump", "viewport_dump",
                 "timeline_dump", "gizmo_dump", "--project-save", "--project-write-motion",
                 "--project-write-graph", "--ik-graph-out", "--script", "--op",
                 "--model", "--motion", "--camera")
SAME_COMMAND = {}


def produces_product(argv):
    """这一次调用会不会落产物 / 改状态 / 驱动一串 op（那样就不能复用上一次的读数）。"""
    return any(arg in PRODUCT_MODES for arg in argv)


def launch_key(program, argv, env):
    knobs = tuple(sorted((name, value) for name, value in env.items()
                         if name.startswith("MMDM_")))
    return (program, tuple(argv), knobs, env.get("QT_QPA_PLATFORM"))


def run_gui(*argv, **kwargs):
    timeout = kwargs.pop("timeout", 300)
    if kwargs:
        raise TypeError("run_gui 收到多余的关键字参数：%r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    key = launch_key(environment.exe, argv, env)
    if key in SAME_COMMAND:
        return SAME_COMMAND[key]
    proc = subprocess.run([environment.exe, *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout, env=env, cwd=ROOT)
    if not any(arg in PRODUCT_MODES for arg in argv):
        SAME_COMMAND[key] = proc
    return proc


def text_of(proc):
    return proc.stdout + proc.stderr


class GuiShellSmokeTest(unittest.TestCase):
    def test_smoke_is_green_and_names_every_key_widget(self):
        proc = run_gui("--smoke-test")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, "无头冒烟必须绿（rc=0）：\n%s" % blob)
        self.assertNotIn("[FAIL]", blob)
        self.assertIn("platform=offscreen", blob, "冒烟必须真的跑在 offscreen 上：\n%s" % blob)
        for name in KEY_WIDGET_NAMES:
            self.assertIn(name, proc.stdout, "冒烟报告里必须点名这个关键控件：%s\n%s" % (name, blob))

    def test_every_sized_key_widget_is_visible_and_has_a_non_zero_size(self):
        proc = run_gui("--smoke-test")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        sizes = {}
        for line in proc.stdout.splitlines():
            match = SIZE_LINE.match(line.strip())
            if match:
                sizes[match.group("name")] = (int(match.group("width")), int(match.group("height")))
        for name in SIZED_WIDGET_NAMES:
            self.assertIn(name, sizes,
                          "报告里缺 %s 的一行（= 它没通过冒烟的可见性/尺寸断言）：\n%s" % (name, blob))
            width, height = sizes[name]
            self.assertGreater(width, 0, "%s 的宽是 0（布局没把它放进去？）" % name)
            self.assertGreater(height, 0, "%s 的高是 0（布局没把它放进去？）" % name)

    def test_the_four_menus_are_there_by_object_name(self):
        proc = run_gui("--smoke-test")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertTrue(all(n in proc.stdout for n in
                              ("mmdm_menu_file", "mmdm_menu_edit", "mmdm_menu_view", "mmdm_menu_help")),
                        "四个菜单按 objectName 都在（界面文案走语言目录，判据不判措辞）：\n%s" % proc.stdout)

    def test_version_reports_the_pinned_qt_at_build_and_runtime(self):
        proc = run_gui("--version")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("Qt: build %s / runtime %s" % (QT_VERSION, QT_VERSION), blob)

    def test_ticket_12_self_test_numbers_are_unchanged_by_this_ticket(self):
        proc = run_gui("--self-test")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("window=320x200", blob)
        self.assertIn("label(visible=1)=302x182", blob)
        self.assertIn("top-level widgets=1", blob)


class EmbeddedPythonInTheGuiShellTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)

    def write_script(self, name, body):
        path = os.path.join(TMP, name)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(body)
        return path

    def test_script_runs_headless_and_calls_operators(self):
        out = os.path.join(TMP, "dump-bones.jsonl")
        if os.path.exists(out):
            os.remove(out)
        script = self.write_script("drive-operators.py", """import mmdm

version = mmdm.execute_operator("version")
assert version["ok"] is True, version
dump = mmdm.execute_operator("dump_bones", model=%(model)r, motion=%(motion)r,
                             start="0", end="10", output=%(out)r)
assert dump["ok"] is True, dump
assert any("[OK]" in line for line in dump["log"]), dump["log"]
print("GUI_PY_OK", version["operator"], dump["operator"], len(dump["log"]))
""" % {"model": CHAIN_MODEL, "motion": CHAIN_MOTION, "out": out})
        proc = run_gui("--python", script)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, "无头跑脚本必须 rc=0：\n%s" % blob)
        self.assertIn("gui shell came up headless", proc.stdout,
                      "脚本必须在**外壳已经建起来**的同一个进程里跑：\n%s" % proc.stdout)
        self.assertIn("GUI_PY_OK version dump_bones", proc.stdout)
        self.assertTrue(os.path.isfile(out), "dump_bones 的产物没有落盘：\n%s" % blob)
        self.assertGreater(os.path.getsize(out), 0, "the product is an empty file")

    def test_script_arguments_after_the_separator_reach_the_script(self):
        script = self.write_script("argv.py", """import sys

print("ARGV", sys.argv[1:])
""")
        proc = run_gui("--python", script, "--", "alpha", "beta")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, "带脚本参数跑也必须 rc=0：\n%s" % blob)
        self.assertIn("ARGV ['alpha', 'beta']", proc.stdout)


class GuiShellCounterProofsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)

    def write_script(self, name, body):
        path = os.path.join(TMP, name)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(body)
        return path

    def test_unknown_operator_is_red_and_named(self):
        script = self.write_script("missing-operator.py", """import mmdm

mmdm.execute_operator("no_such_operator_at_all")
""")
        proc = run_gui("--python", script)
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, "调不存在的算子必须非零退出：\n%s" % blob)
        self.assertIn("unknown operator", blob)
        self.assertIn("no_such_operator_at_all", blob, "报错必须点名那个算子：\n%s" % blob)

    def test_out_of_range_flag_is_refused_with_the_cli_exit_code_and_named(self):
        out = os.path.join(TMP, "must-not-exist.jsonl")
        if os.path.exists(out):
            os.remove(out)
        script = self.write_script("refused-flag.py", """import mmdm

mmdm.execute_operator("dump_bones", model=%(model)r, motion=%(motion)r,
                      start="0", end="10", output=%(out)r, substeps="4")
""" % {"model": CHAIN_MODEL, "motion": CHAIN_MOTION, "out": out})
        proc = run_gui("--python", script)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2,
                         "越界 flag 是**拒绝**：rc 必须与 CLI 同码 = 2：\n%s" % blob)
        self.assertIn("--substeps", blob, "报错必须点名那个 flag：\n%s" % blob)
        self.assertIn("--profile", blob, "报错必须说清它需要什么才能生效：\n%s" % blob)
        self.assertFalse(os.path.exists(out), "a refusal = nothing was done (it must not leave half a product behind)")


if __name__ == "__main__":
    unittest.main(verbosity=2)
