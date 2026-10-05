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
BUILD_QT = 'set MMDM_QT_ROOT=<Qt install root> && mise run build'
TEST_QT = 'set MMDM_QT_ROOT=<Qt install root> && mise run test'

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
        candidates.append((explicit, "$%s (given explicitly)" % EXE_ENV, True))
    candidates.append((os.path.join(ROOT, "build", "mmdm_gui.exe"),
                       "<tree root>/build/mmdm_gui.exe (the product of mise run build)", False))
    return candidates


def qt_candidates():
    explicit = os.environ.get(QT_ENV)
    candidates = []
    for label, path in dsh_root.candidates(qt_sub(), anchor=ROOT):
        is_explicit = bool(explicit) and os.path.abspath(explicit) == path
        candidates.append((path, label, is_explicit))
    if dsh_root.main_checkout(ROOT)[0] is None:
        candidates.append((None, "<main checkout>/.dsh/qt/%s/%s (cannot be reached: %s)"
                           % (QT_VERSION, QT_ARCH, dsh_root.main_checkout(ROOT)[1]), False))
    return candidates


def _render_candidates(label, candidates, ok):
    lines = ["     candidate paths for %s (looked up in this order):" % label]
    for index, (path, note, _explicit) in enumerate(candidates):
        if path is None:
            lines.append("       %d) %s -> unavailable" % (index + 1, note))
        else:
            lines.append("       %d) %s -> %s (%s)"
                         % (index + 1, path, "present" if ok(path) else "absent", note))
    return "\n".join(lines)


def skip_reason(exes, qts):
    qt_bin_ok = lambda path: os.path.isdir(os.path.join(path, "bin"))  # noqa: E731
    return (
        "%s is missing (or the <Qt>/bin it needs to run): the GUI target only exists once MMDM_QT_ROOT has\n"
        "passed the pinned verification of tools/verify_qt.py and has been built -- on a clean clone / a\n"
        "machine without Qt it is not supposed to be there.\n"
        "%s\n"
        "%s\n"
        "     how to fix it:\n"
        "       1) %s        (installs the pinned Qt %s / win64_%s; <repo>\\.dsh is gitignored and does not go into git)\n"
        "       2) %s\n"
        "       3) %s\n"
        % (os.path.join(ROOT, "build", "mmdm_gui.exe"),
           _render_candidates("<tree root>/build/mmdm_gui.exe", exes, os.path.isfile),
           _render_candidates("<Qt install root>", qts, qt_bin_ok),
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
                "$%s was given explicitly but it is not a file: %s\n"
                "**explicitly given yet pointing nowhere = red** (not a skip): either change it to a real path\n"
                "or unset it.\n%s"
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
                "$%s was given explicitly but there is no bin/ under it: %s\n"
                "**explicitly given yet pointing nowhere = red** (not a skip): a wrong path after a machine\n"
                "change has to be visible right there.\n%s"
                % (QT_ENV, path, _render_candidates("<Qt install root>", qts, qt_bin_ok)))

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
        raise TypeError("run_gui got surplus keyword arguments: %r" % (kwargs,))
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
        self.assertEqual(proc.returncode, 0, "the headless smoke test has to be green (rc=0):\n%s" % blob)
        self.assertNotIn("[FAIL]", blob)
        self.assertIn("platform=offscreen", blob, "the smoke test has to really run on offscreen:\n%s" % blob)
        for name in KEY_WIDGET_NAMES:
            self.assertIn(name, proc.stdout, "the smoke report has to name this key widget: %s\n%s" % (name, blob))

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
                          "the report has no line for %s (= it did not pass the smoke visibility/size assertions):\n%s" % (name, blob))
            width, height = sizes[name]
            self.assertGreater(width, 0, "the width of %s is 0 (the layout did not put it in?)" % name)
            self.assertGreater(height, 0, "the height of %s is 0 (the layout did not put it in?)" % name)

    def test_the_four_menus_are_there_by_object_name(self):
        proc = run_gui("--smoke-test")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertTrue(all(n in proc.stdout for n in
                              ("mmdm_menu_file", "mmdm_menu_edit", "mmdm_menu_view", "mmdm_menu_help")),
                        "all four menus are there by objectName (the interface copy comes from the language catalog, the criterion does not judge the wording):\n%s" % proc.stdout)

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
        self.assertEqual(proc.returncode, 0, "running the script headless has to be rc=0:\n%s" % blob)
        self.assertIn("gui shell came up headless", proc.stdout,
                      "the script has to run in the very same process **after the shell has been built**:\n%s" % proc.stdout)
        self.assertIn("GUI_PY_OK version dump_bones", proc.stdout)
        self.assertTrue(os.path.isfile(out), "the dump_bones product did not land on disk:\n%s" % blob)
        self.assertGreater(os.path.getsize(out), 0, "the product is an empty file")

    def test_script_arguments_after_the_separator_reach_the_script(self):
        script = self.write_script("argv.py", """import sys

print("ARGV", sys.argv[1:])
""")
        proc = run_gui("--python", script, "--", "alpha", "beta")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, "running it with the script argument has to be rc=0 too:\n%s" % blob)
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
        self.assertNotEqual(proc.returncode, 0, "invoking a non-existent operator has to exit non-zero:\n%s" % blob)
        self.assertIn("unknown operator", blob)
        self.assertIn("no_such_operator_at_all", blob, "the error has to name that operator:\n%s" % blob)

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
                         "an out-of-range flag is a **refusal**: the rc has to be the same code as the CLI = 2:\n%s" % blob)
        self.assertIn("--substeps", blob, "the error has to name that flag:\n%s" % blob)
        self.assertIn("--profile", blob, "the error has to say what it needs in order to take effect:\n%s" % blob)
        self.assertFalse(os.path.exists(out), "a refusal = nothing was done (it must not leave half a product behind)")


if __name__ == "__main__":
    unittest.main(verbosity=2)
