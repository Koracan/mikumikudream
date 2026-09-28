#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 13（.scratch/gui-motion-editing/issues/13-gui-shell-and-headless-smoke.md）：
GUI 外壳的**无头冒烟** + 嵌入 CPython 的算子调用。

缝（plan §7 / spec「GUI 的每一块逻辑都必须能被无头调用」）：**子进程**跑 build/mmdm_gui.exe，
只断言退出码与 stdout/stderr —— 不显示窗口、不看像素、不比对截图。没有第二条缝。

本文件钉四件事：
  ① --smoke-test：offscreen 下把**整个控件树**建起来、跑一次布局，按 **objectName** 断言关键控件
     （菜单栏 + File/Edit/View/Help、dock 面板、时间轴占位、视口占位…）都在、可见、**尺寸非零**；
     缺谁就**点名**谁并以非零码退出。
  ② 报告里每个关键控件一行（名字 + 尺寸），本文件**独立**钉住「哪些名字算关键」——
     名单来自票面（菜单 / 面板 / 时间轴占位 / 视口占位 / 帮助菜单），不是从实现的表里抄的。
  ③ --python <script>：无头建起外壳后跑一段嵌入 CPython 脚本，脚本里 mmdm.execute_operator(...)
     真的调到算子（version / dump_bones），产物落盘。
  ④ 环境纪律：**必须自己把 <Qt>/bin 前置到子进程 PATH**（本机 PATH 上还有另一份 Qt 会遮蔽钉死的
     6.11.2 ⇒ --version 会以「build 6.11.2 / runtime 6.x」红，那是**假红**）。

跳过与红的分界（docs/agents/test-disciplines.md §2）：
  * build/mmdm_gui.exe 不在（干净克隆 / 没装 Qt）⇒ **skip**。理由里给出：缺哪个具体文件、
    **按顺序的全部候选路径**（$MMDM_GUI_EXE → <树根>/build/mmdm_gui.exe；$MMDM_QT_ROOT →
    <树根>/.dsh/qt/6.11.2/msvc2022_64 → <主检出>/.dsh/qt/... ）、以及取回/重建命令；
  * **显式指定**了 $MMDM_GUI_EXE / $MMDM_QT_ROOT 却不在 ⇒ **红**（路径写错必须当场看得见）；
  * 本机默认位置在 ⇒ **真的跑**（基线：skip 0 条）。

反证（手工做一次、原始输出记在票面 Comments；本文件不藏临时开关 —— 开关会让正控失去意义）：
  A 注掉 shell.cpp 里把时间轴加进布局的那一行 ⇒ 重新 build ⇒ ① 红且点名 mmdm_timeline；
  B 把视口从布局里摘掉（尺寸 0x0）⇒ ① 红且点名 mmdm_viewport（尺寸 0x0）；
  C 脚本调不存在的算子 / 越界 flag ⇒ ③ 对应子用例红且点名（unknown operator / --substeps）。
"""
import os
import re
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

EXE_ENV = "MMDM_GUI_EXE"
QT_ENV = "MMDM_QT_ROOT"
QT_VERSION = "6.11.2"
QT_ARCH = "msvc2022_64"

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
CHAIN_MODEL = os.path.join(FIXTURES, "chain-hang.pmx")
CHAIN_MOTION = os.path.join(FIXTURES, "chain-hang.vmd")
TMP = os.path.join(ROOT, "build", "test-tmp", "t13-gui-shell")

FETCH_QT = 'cmd //c "tools\\fetch_qt.bat"'
BUILD_QT = 'set MMDM_QT_ROOT=<Qt 安装根> && cmd //c "tools\\build.bat"'
TEST_QT = 'set MMDM_QT_ROOT=<Qt 安装根> && cmd //c "tools\\test.bat"'

# 关键控件的名字（**独立**于 src/gui/shell.cpp 的那张表）：票面要求「菜单 / 面板 / 时间轴占位 /
# 视口占位」+「要有帮助菜单」。两边中只有一边被改动时，本文件与冒烟里有一个人会红。
KEY_WIDGET_NAMES = ("mmdm_menubar", "mmdm_menu_help", "mmdm_central", "mmdm_viewport",
                    "mmdm_timeline", "mmdm_dock_outliner", "mmdm_dock_properties")
SIZED_WIDGET_NAMES = ("mmdm_central", "mmdm_viewport", "mmdm_timeline", "mmdm_dock_outliner",
                      "mmdm_outliner_tree", "mmdm_dock_properties", "mmdm_properties_body",
                      "mmdm_statusbar")

# 「绿」那份报告里每个控件一行：[OK]   <objectName> [人话]: visible=1 size=<W>x<H>
SIZE_LINE = re.compile(r"^\[OK\]\s+(?P<name>[A-Za-z_][A-Za-z0-9_]*)\s+\[[^\]]*\]: visible=1 "
                       r"size=(?P<width>\d+)x(?P<height>\d+)$")


# ---------------------------------------------------------------- 环境定位（skip vs 红）
def _git_common_root():
    """git worktree 时「主检出」的根（.dsh 与各工作树共享）。返回 (root 或 None, 为什么拿不到)。"""
    try:
        proc = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
                              cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=60)
    except (OSError, subprocess.SubprocessError) as exc:
        return None, "跑不动 git（%s）" % exc
    if proc.returncode != 0:
        first = ((proc.stderr or proc.stdout or "").strip().splitlines() or [""])[0]
        return None, "git rev-parse --git-common-dir rc=%d（%s）" % (proc.returncode, first)
    common = os.path.normpath((proc.stdout or "").strip())
    if not common or os.path.basename(common).lower() != ".git":
        return None, "git 给的 --git-common-dir 不是 <主检出>/.git（%r）" % (proc.stdout or "")
    return os.path.dirname(common), None


def exe_candidates():
    """build/mmdm_gui.exe 的候选（按查找顺序）：(路径, 说明, 是不是显式指定)。"""
    candidates = []
    explicit = os.environ.get(EXE_ENV)
    if explicit:
        candidates.append((explicit, "$%s（显式指定）" % EXE_ENV, True))
    candidates.append((os.path.join(ROOT, "build", "mmdm_gui.exe"),
                       "<树根>/build/mmdm_gui.exe（tools\\build.bat 的产物）", False))
    return candidates


def qt_candidates():
    """钉死的 Qt 6.11.2 安装根的候选（按查找顺序）。"""
    candidates = []
    explicit = os.environ.get(QT_ENV)
    if explicit:
        candidates.append((explicit, "$%s（显式指定）" % QT_ENV, True))
    candidates.append((os.path.join(ROOT, ".dsh", "qt", QT_VERSION, QT_ARCH),
                       "<树根>/.dsh/qt/%s/%s（docs/build/qt-gui.md §1 的安装位置）"
                       % (QT_VERSION, QT_ARCH), False))
    main_root, why = _git_common_root()
    if main_root:
        candidates.append((os.path.join(main_root, ".dsh", "qt", QT_VERSION, QT_ARCH),
                           "<主检出>/.dsh/qt/%s/%s（git worktree 与主检出共享 .dsh）"
                           % (QT_VERSION, QT_ARCH), False))
    else:
        candidates.append((None, "<主检出>/.dsh/qt/%s/%s（拿不到：%s）"
                           % (QT_VERSION, QT_ARCH, why), False))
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
    """skip 的理由：缺的是哪个具体文件 + 按顺序的全部候选路径 + 取回/怎么补。"""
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
    """能跑冒烟的 (mmdm_gui.exe, <Qt>/bin)；找不到 ⇒ SkipTest（带原因 + 全部候选 + 取回命令）。
    显式指定却指空 ⇒ AssertionError（**红**：路径写错必须当场看得见）。"""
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
    """解析一次并记住（成功才记；SkipTest 每次都重新抛，理由一致）。"""
    global _ENVIRONMENT
    if _ENVIRONMENT is None:
        _ENVIRONMENT = resolve_gui_environment()
    return _ENVIRONMENT


def run_gui(*argv, **kwargs):
    """跑一次 mmdm_gui：**自己把 <Qt>/bin 前置到 PATH**（否则被系统那份 Qt 遮蔽 ⇒ 假红），
    并强制 QT_QPA_PLATFORM=offscreen（不显示窗口）。"""
    timeout = kwargs.pop("timeout", 300)
    if kwargs:
        raise TypeError("run_gui 收到多余的关键字参数：%r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout, env=env, cwd=ROOT)


def text_of(proc):
    return proc.stdout + proc.stderr


# ---------------------------------------------------------------- ① 无头冒烟
class GuiShellSmokeTest(unittest.TestCase):
    """不显示窗口地构建整个控件树、跑一次布局，断言关键控件存在且没有崩溃。"""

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

    def test_menu_titles_include_file_edit_view_and_help(self):
        proc = run_gui("--smoke-test")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("menus=File,Edit,View,Help", proc.stdout,
                      "票面要求菜单含 File / Edit / View 与**帮助菜单**：\n%s" % proc.stdout)

    def test_version_reports_the_pinned_qt_at_build_and_runtime(self):
        """这条同时是「<Qt>/bin 前置真的生效」的正控：被系统另一份 Qt 遮蔽时它会红（runtime≠build）。"""
        proc = run_gui("--version")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("Qt: build %s / runtime %s" % (QT_VERSION, QT_VERSION), blob)

    def test_ticket_12_self_test_numbers_are_unchanged_by_this_ticket(self):
        """票 12 的回归钉：--self-test 那行输出里 window=320x200 / label=302x182 是它的验收数字，
        票 13 把主窗口换成骨架之后**不许**把它们改掉（那是别人的验收）。"""
        proc = run_gui("--self-test")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("window=320x200", blob)
        self.assertIn("label(visible=1)=302x182", blob)
        self.assertIn("top-level widgets=1", blob)


# ---------------------------------------------------------------- ② 嵌入 CPython + 算子
class EmbeddedPythonInTheGuiShellTest(unittest.TestCase):
    """无头下执行一段脚本并**调用算子**（票面第 5 条）：GUI 侧与 CLI 是同一份嵌入实现。"""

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
        self.assertIn("gui shell 无头建起", proc.stdout,
                      "脚本必须在**外壳已经建起来**的同一个进程里跑：\n%s" % proc.stdout)
        self.assertIn("GUI_PY_OK version dump_bones", proc.stdout)
        self.assertTrue(os.path.isfile(out), "dump_bones 的产物没有落盘：\n%s" % blob)
        self.assertGreater(os.path.getsize(out), 0, "产物是空文件")

    def test_script_arguments_after_the_separator_reach_the_script(self):
        """文档里写的那条命令行形状：`--python script.py -- a b` ⇒ 脚本的 sys.argv[1:] 拿到 ['a', 'b']，rc=0。"""
        script = self.write_script("argv.py", """import sys

print("ARGV", sys.argv[1:])
""")
        proc = run_gui("--python", script, "--", "alpha", "beta")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, "带脚本参数跑也必须 rc=0：\n%s" % blob)
        self.assertIn("ARGV ['alpha', 'beta']", proc.stdout)


# ---------------------------------------------------------------- 反证（会失败的路）
class GuiShellCounterProofsTest(unittest.TestCase):
    """票面第 5 条的会失败的路：脚本调不存在的算子 / 越界 flag ⇒ 非零退出码 + **点名**。"""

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
        self.assertFalse(os.path.exists(out), "拒绝 = 什么都没做（不许留下半个产物）")


if __name__ == "__main__":
    unittest.main(verbosity=2)
