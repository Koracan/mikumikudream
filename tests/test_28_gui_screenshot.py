#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 28（.scratch/gui-motion-editing/issues/28-window-screenshot-for-eyeballing.md）：
`mmdm_gui --screenshot <path.png>` 的**接口** —— 给眼睛用的，**不是验收**。

★ 本文件**不在验收画面** ★ 像素字节依赖 Qt 版本 / 字体 / DPI / 平台插件 ⇒ 拿 PNG 做金值比对
**必然跨机假红**；按测试准则第 1 条，一条会假红的检查比没有检查更糟（它训练人忽略红）。所以这里：

  * **不比对像素**、**不存基线 PNG**、**不把截图接进任何判定**（tools\test.bat 的判定不受它影响）；
  * 只钉**接口成立**：rc=0 / 文件在 / **PNG 魔数 + IHDR 里的宽高 == 请求的尺寸**（stdlib struct
    读，不引第三方库）/ 报告里的 sha256 与字节数和**盘上那份**逐字节一致；
  * 颜色数与 nonblank 只钉"定义自洽"（nonblank == (colors > 1)）—— 它是**弱**判据。
    「看起来对不对」由**人看图**判断；GUI 的**验收**是票 13 的 --smoke-test。
  * 报告那一行的**字段 schema**（钉字段，不钉值）也钉住：`requested=` 与 `scaled=` 必须永远都在 ——
    谁删掉「偏离被说出来」的那半句（= 变成**默默缩放**），那条断言就红（原始输出见票面 Comments）；
  * `fontdir=` 是**如实回显**（没给就是 `none`）—— 人看到豆腐块时的第一个问题；
  * 相对 `--screenshot` 按**进程 cwd** 解析（文档承诺）也钉住。

跳过与红的分界（docs/agents/test-disciplines.md §2）：
  * build/mmdm_gui.exe 不在（干净克隆 / 没装 Qt）⇒ **skip**：理由里给出缺哪个具体文件、
    **按顺序的全部候选路径**（$MMDM_GUI_EXE → <树根>/build/mmdm_gui.exe；$MMDM_QT_ROOT →
    <树根>/.dsh/qt/<版本>/<arch> → <主检出>/.dsh/qt/...）、以及取回/重建命令；
  * **显式指定**了 $MMDM_GUI_EXE / $MMDM_QT_ROOT 却指空 ⇒ **红**（路径写错必须当场看得见）；
  * 本机默认位置在 ⇒ **真的跑**（基线：skip 0 条）。

反证（会失败的路；原始输出记在票面 Comments；本文件不藏临时开关 —— 开关会让正控失去意义）：
  A 输出不可写（父目录不存在 / 目标是目录）⇒ rc=1 且点名"写不进去"，**不留**半成品；
  B 尺寸非法（0x0 / 负数 / 不是 WxH / 太大）⇒ rc=1 且点名"尺寸非法"，**不留**文件；
  C（源码级）让实现存一张**固定尺寸**的图 ⇒ 本文件那条"IHDR 宽高 == 请求尺寸"**必须红**
    （先红 → 还原 → 绿）；
  D bat：rc **原样透传**（exe 的 1 不许变成别的码）；$MMDM_QT_ROOT 指错 ⇒ 红且点名（不许静默退化）。
"""
import hashlib
import os
import re
import struct
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

EXE_ENV = "MMDM_GUI_EXE"
QT_ENV = "MMDM_QT_ROOT"
QT_VERSION = "6.11.2"
QT_ARCH = "msvc2022_64"

BAT = os.path.join(ROOT, "tools", "gui_screenshot.bat")
DOC = os.path.join(ROOT, "docs", "build", "qt-gui.md")
TMP = os.path.join(ROOT, "build", "test-tmp", "t28-gui-screenshot")

# 默认尺寸：--help 与 docs/build/qt-gui.md §12 里写的是同一个（两处都钉，谁跑了单边就红）。
DEFAULT_WIDTH = 1280
DEFAULT_HEIGHT = 800

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
LEGAL_COLOR_TYPES = (0, 2, 3, 4, 6)   # PNG 规范里的五种；不钉死是哪种（那是 Qt 的选择）

FETCH_QT = 'cmd //c "tools\\fetch_qt.bat"'
BUILD_QT = 'set MMDM_QT_ROOT=<Qt 安装根> && cmd //c "tools\\build.bat"'
TEST_QT = 'set MMDM_QT_ROOT=<Qt 安装根> && cmd //c "tools\\test.bat"'

# 成功那行的**字段 schema**（src/gui/screenshot.h 的契约；键名与顺序都固定）：
#   [OK] gui screenshot: path=<绝对路径> size=WxH requested=WxH bytes=N sha256=<64hex> colors=C
#       nonblank=true|false scaled=0|1 platform=<name> fontdir=<字体目录|none>
# `requested=` 与 `scaled=` 是「**偏离永远被说出来**」的那两个字段：谁删掉它，这里就 red。
# `fontdir=` 必须放最后：字体目录路径里可以有空格（`C:\Program Files\...`），所以它吃到行尾。
SHOT_LINE = re.compile(
    r"^\[OK\] gui screenshot: path=(?P<path>.+?) size=(?P<width>\d+)x(?P<height>\d+) "
    r"requested=(?P<req_w>\d+)x(?P<req_h>\d+) bytes=(?P<bytes>\d+) sha256=(?P<sha256>[0-9a-f]{64}) "
    r"colors=(?P<colors>\d+) nonblank=(?P<nonblank>true|false) scaled=(?P<scaled>[01]) "
    r"platform=(?P<platform>\S+) fontdir=(?P<fontdir>.+)$")
KEY_WIDGETS = re.compile(r"key widgets=(\d+)/(\d+)")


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
    """钉死的 Qt 安装根的候选（按查找顺序）。"""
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
    """能跑截图的 (mmdm_gui.exe, <Qt>/bin)；找不到 ⇒ SkipTest（带原因 + 全部候选 + 取回命令）。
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


def _subprocess_env(**overrides):
    """子进程环境：**自己把 <Qt>/bin 前置到 PATH**（本机 PATH 上还有另一份 Qt 会遮蔽钉死的那份
    ⇒ 那是假红），并按需覆盖/删除变量（None = 删掉这个变量）。"""
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    for name, value in overrides.items():
        if value is None:
            env.pop(name, None)
        else:
            env[name] = value
    return env


def run_gui(*argv, **kwargs):
    """跑一次 mmdm_gui（默认强制 offscreen：无头、可复现；cwd 默认树根 —— 相对路径那条用例要换 cwd）。"""
    overrides = kwargs.pop("env", {})
    timeout = kwargs.pop("timeout", 300)
    cwd = kwargs.pop("cwd", ROOT)
    if kwargs:
        raise TypeError("run_gui 收到多余的关键字参数：%r" % (kwargs,))
    merged = {"QT_QPA_PLATFORM": "offscreen"}
    merged.update(overrides)
    env = _subprocess_env(**merged)
    return subprocess.run([gui_environment().exe, *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout, env=env, cwd=cwd)


def run_bat(*argv, **kwargs):
    """跑 tools\\gui_screenshot.bat（**不**预设 QT_QPA_PLATFORM：要证 bat 自己的默认 offscreen）。"""
    overrides = dict(kwargs.pop("env", {}))
    overrides.setdefault("QT_QPA_PLATFORM", None)
    timeout = kwargs.pop("timeout", 300)
    if kwargs:
        raise TypeError("run_bat 收到多余的关键字参数：%r" % (kwargs,))
    env = _subprocess_env(**overrides)
    return subprocess.run([env.get("COMSPEC", "cmd.exe"), "/c", BAT, *argv],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=timeout, env=env, cwd=ROOT)


def text_of(proc):
    return (proc.stdout or "") + (proc.stderr or "")


def shot_line_of(proc):
    """成功那行的字段（dict）；没有就当断言失败（把整份输出贴出来）。"""
    for line in (proc.stdout or "").splitlines():
        match = SHOT_LINE.match(line.strip())
        if match:
            return match.groupdict()
    raise AssertionError("stdout 里没有可核对的那行 [OK] gui screenshot: ...：\n%s" % text_of(proc))


def png_ihdr(path):
    """(width, height, bit_depth, color_type)；只读**头**，stdlib struct，不引第三方库。"""
    with open(path, "rb") as handle:
        head = handle.read(33)
    if head[:8] != PNG_MAGIC:
        raise AssertionError("%s 不是 PNG（头 8 字节 = %r）" % (path, head[:8]))
    length, chunk = struct.unpack(">I4s", head[8:16])
    if chunk != b"IHDR":
        raise AssertionError("%s 的第一个 chunk 不是 IHDR（%r）" % (path, chunk))
    if length != 13:
        raise AssertionError("%s 的 IHDR 长度不是 13（%d）" % (path, length))
    width, height, depth, color_type = struct.unpack(">IIBB", head[16:26])
    if color_type not in LEGAL_COLOR_TYPES:
        raise AssertionError("%s 的 IHDR color_type=%d 不是合法 PNG 取值" % (path, color_type))
    return width, height, depth, color_type


def sha256_of(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def _rm(path):
    try:
        os.remove(path)
    except OSError:
        pass


def _p(*parts):
    return os.path.join(TMP, *parts)


# ---------------------------------------------------------------- ① 接口：写出来了、尺寸对、可核对
class ScreenshotInterfaceTest(unittest.TestCase):
    """--screenshot：rc=0、PNG 魔数 + IHDR 宽高 == 请求尺寸、报告的值与盘上那份一致。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)

    def test_png_is_written_with_the_requested_size_in_its_ihdr(self):
        out = _p("requested-320x240.png")
        _rm(out)
        proc = run_gui("--screenshot", out, "--screenshot-size", "320x240")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, "截图必须 rc=0：\n%s" % blob)
        self.assertNotIn("[FAIL]", blob)
        self.assertTrue(os.path.isfile(out), "PNG 没有落盘：\n%s" % blob)
        self.assertGreater(os.path.getsize(out), 8 + 25, "文件连 PNG 头都不够长")
        width, height, _depth, _color = png_ihdr(out)
        self.assertEqual((width, height), (320, 240),
                         "IHDR 里的宽高必须等于请求的尺寸（--screenshot-size 320x240）：\n%s" % blob)
        fields = shot_line_of(proc)
        self.assertEqual((int(fields["width"]), int(fields["height"])),
                         (int(fields["req_w"]), int(fields["req_h"])),
                         "报告里的 PNG 尺寸与请求尺寸不一致：%r\n%s" % (fields, blob))
        self.assertEqual((int(fields["req_w"]), int(fields["req_h"])), (320, 240))
        self.assertEqual(fields["platform"], "offscreen",
                         "测试强制 offscreen（可复现）；真窗口是另一条路（同一份实现）：\n%s" % blob)
        self.assertIn(fields["scaled"], ("0", "1"))

    def test_the_report_line_matches_the_file_on_disk(self):
        """★ 主钉 ★ 报告里的路径 / 字节数 / sha256 说的必须是**盘上那份文件**的事。"""
        out = _p("report-matches-480x320.png")
        _rm(out)
        proc = run_gui("--screenshot", out, "--screenshot-size", "480x320")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        fields = shot_line_of(proc)
        reported = fields["path"]
        self.assertTrue(os.path.isabs(reported), "报告里必须是**绝对**路径：%r" % reported)
        self.assertEqual(os.path.normcase(os.path.normpath(reported)),
                         os.path.normcase(os.path.normpath(out)),
                         "报告里的路径不是落盘的那个：%r vs %r" % (reported, out))
        self.assertEqual(int(fields["bytes"]), os.path.getsize(out),
                         "报告的字节数 != 实际文件大小：\n%s" % blob)
        self.assertEqual(fields["sha256"], sha256_of(out),
                         "报告的 sha256 != 文件实际 sha256：\n%s" % blob)

    def test_colors_and_nonblank_are_self_consistent_but_weak(self):
        """颜色数 / nonblank 是**弱**判据：这里只钉它们的**定义**（nonblank == colors > 1），
        **不**钉具体数字（换字体 / Qt 版本 / DPI 都会改它 —— 钉了就是跨机假红）。"""
        out = _p("weak-criteria-320x240.png")
        _rm(out)
        proc = run_gui("--screenshot", out, "--screenshot-size", "320x240")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        fields = shot_line_of(proc)
        colors = int(fields["colors"])
        self.assertGreaterEqual(colors, 1, "一张图至少有一种颜色")
        self.assertEqual(fields["nonblank"], "true" if colors > 1 else "false",
                         "nonblank 的定义是 colors > 1：%r" % fields)

    def test_default_size_is_the_documented_one_and_the_default_platform_is_offscreen(self):
        """--screenshot-size 不给时用**默认值**（--help 里写的 1280x800）；
        不设 QT_QPA_PLATFORM 时 main.cpp 自己用 offscreen（bat 依赖这条）。"""
        out = _p("default-size-1280x800.png")
        _rm(out)
        proc = run_gui("--screenshot", out, env={"QT_QPA_PLATFORM": None})
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertEqual(png_ihdr(out)[:2], (DEFAULT_WIDTH, DEFAULT_HEIGHT),
                         "默认尺寸必须是 --help / 文档里的 %dx%d：\n%s"
                         % (DEFAULT_WIDTH, DEFAULT_HEIGHT, blob))
        self.assertEqual(shot_line_of(proc)["platform"], "offscreen",
                         "没设 QT_QPA_PLATFORM 时必须自己走 offscreen（无头）：\n%s" % blob)

    def test_it_builds_the_same_tree_as_the_smoke_test(self):
        """与 --smoke-test **同一棵树**：截图那条路上先跑的就是同一个冒烟（同一份 key_widgets()），
        报告里的关键控件数必须与 --smoke-test 那行一致。"""
        smoke = run_gui("--smoke-test")
        self.assertEqual(smoke.returncode, 0, text_of(smoke))
        smoke_match = KEY_WIDGETS.search(smoke.stdout or "")
        self.assertIsNotNone(smoke_match, "--smoke-test 那行没有关键控件数：\n%s" % text_of(smoke))

        out = _p("same-tree-320x240.png")
        _rm(out)
        proc = run_gui("--screenshot", out, "--screenshot-size", "320x240")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        shot_match = KEY_WIDGETS.search(proc.stdout or "")
        self.assertIsNotNone(shot_match, "截图那条路没打印外壳冒烟那行：\n%s" % blob)
        self.assertEqual(shot_match.groups(), smoke_match.groups(),
                         "截图建的树与 --smoke-test 的不是同一棵（关键控件数不同）：\n%s" % blob)
        self.assertIn("gui smoke", proc.stdout,
                      "截图前必须先跑一遍外壳冒烟（树都没建好时截图没有意义）：\n%s" % blob)

    def test_the_report_line_keeps_the_deviation_fields_verbatim(self):
        """★ schema 钉（钉**字段**，不钉值）★ 报告那一行必须**永远**同时带 `requested=` 与 `scaled=`：
        「被缩过」这件事不许只留在实现里。谁删掉那半句（= 变成**默默缩放**），这条**必须红**
        （源码级反证的原始输出见票面 Comments）。**值**不钉：窗口最小尺寸依赖字体度量
        （本机实测 517，换个字体就变），钉值就是跨机假红。"""
        out = _p("schema-320x240.png")
        _rm(out)
        proc = run_gui("--screenshot", out, "--screenshot-size", "320x240")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        line = next((candidate.strip() for candidate in (proc.stdout or "").splitlines()
                     if candidate.strip().startswith("[OK] gui screenshot:")), None)
        self.assertIsNotNone(line, "没有那行 [OK] gui screenshot: …：\n%s" % blob)
        for key in ("path=", "size=", "requested=", "bytes=", "sha256=", "colors=", "nonblank=",
                    "scaled=", "platform=", "fontdir="):
            self.assertIn(key, line,
                          "报告那一行缺字段 %r（schema 固定；删掉它 = 默默把偏离藏起来）：\n%s"
                          % (key, line))
        fields = shot_line_of(proc)          # 顺序也钉住：解析得出来才算 schema 没漂
        self.assertIn(fields["scaled"], ("0", "1"))
        self.assertEqual((int(fields["width"]), int(fields["height"])),
                         (int(fields["req_w"]), int(fields["req_h"])))
        self.assertTrue(fields["fontdir"])

    def test_the_report_says_which_font_directory_it_was_given(self):
        """`fontdir=` 是**如实回显**（不是猜）：没给就写 `none`，给了就原样写出那个路径 ——
        offscreen 插件没有自己的字体库（Qt 6.11 不带字体），人看到豆腐块时第一个问题就是它
        （见 docs/build/qt-gui.md §12.2）。"""
        out = _p("fontdir-none-320x240.png")
        _rm(out)
        proc = run_gui("--screenshot", out, "--screenshot-size", "320x240",
                       env={"QT_QPA_FONTDIR": None})
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(shot_line_of(proc)["fontdir"], "none",
                         "没有字体目录提示时必须写 none（不许装作找到了）：\n%s" % text_of(proc))

        given = _p("fonts-dir")              # 这一格是回显，不与"Qt 是否真的用它"绑定
        os.makedirs(given, exist_ok=True)
        out2 = _p("fontdir-given-320x240.png")
        _rm(out2)
        proc2 = run_gui("--screenshot", out2, "--screenshot-size", "320x240",
                        env={"QT_QPA_FONTDIR": given})
        blob2 = text_of(proc2)
        self.assertEqual(proc2.returncode, 0, blob2)
        self.assertEqual(os.path.normcase(os.path.normpath(shot_line_of(proc2)["fontdir"])),
                         os.path.normcase(os.path.normpath(given)),
                         "给了字体目录就要原样写出来：\n%s" % blob2)

    def test_a_relative_path_resolves_against_the_working_directory(self):
        """文档承诺：相对 `--screenshot` 按**进程 cwd** 解析。三条断言：产物落在 cwd 下、
        报告里的 `path=` 是绝对路径且就是它、`sha256` 与那份文件一致。"""
        workdir = _p("relative-cwd")
        os.makedirs(workdir, exist_ok=True)
        relative = "relative-product.png"
        product = os.path.join(workdir, relative)
        _rm(product)
        proc = run_gui("--screenshot", relative, "--screenshot-size", "320x240", cwd=workdir)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertTrue(os.path.isfile(product),
                        "相对路径必须按 cwd 解析：期望 %s，那里什么都没有：\n%s" % (product, blob))
        fields = shot_line_of(proc)
        self.assertTrue(os.path.isabs(fields["path"]),
                        "报告里必须是绝对路径：%r" % fields["path"])
        self.assertEqual(os.path.normcase(os.path.normpath(fields["path"])),
                         os.path.normcase(os.path.normpath(product)),
                         "报告里的绝对路径不是 cwd 下那份：%r vs %r" % (fields["path"], product))
        self.assertEqual(fields["sha256"], sha256_of(product), blob)


# ---------------------------------------------------------------- ② 反证 A/B：失败要响亮
class ScreenshotFailurePathsTest(unittest.TestCase):
    """票面要求的会失败的路：输出不可写 / 尺寸非法 ⇒ rc=1 且**点名**，并且**不留半成品**。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)

    def test_an_unwritable_output_path_is_red_and_named(self):
        """★ 反证 A ★ 父目录不存在 ⇒ rc=1，点名"写不进去"，且目标文件不存在。"""
        out = _p("no-such-dir", "must-not-exist.png")
        proc = run_gui("--screenshot", out, "--screenshot-size", "320x240")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 1, "输出不可写必须 rc=1：\n%s" % blob)
        self.assertIn("写不进去", blob, "必须点名是哪一种失败：\n%s" % blob)
        self.assertIn("must-not-exist.png", blob, "必须点名那个路径：\n%s" % blob)
        self.assertFalse(os.path.exists(out), "失败不许留半成品：%s" % out)

    def test_a_directory_as_the_output_path_is_red_and_named(self):
        """路径指向一个**目录**也不行（点名 + 不留任何东西在那目录里）。"""
        target = _p("i-am-a-directory.png")
        os.makedirs(target, exist_ok=True)
        before = sorted(os.listdir(target))
        proc = run_gui("--screenshot", target, "--screenshot-size", "320x240")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 1, blob)
        self.assertIn("写不进去", blob, blob)
        self.assertEqual(sorted(os.listdir(target)), before,
                         "失败却在目标目录里留下了东西：%s" % blob)

    def test_illegal_sizes_are_red_and_named(self):
        """★ 反证 B ★ 0x0（票面点名的那条）以及其它非法形态 ⇒ rc=1 且点名"尺寸非法"，不留文件。"""
        for text in ("0x0", "320x0", "0x240", "-320x240", "abc", "320", "320x", "x240",
                     "16777216x10"):
            out = _p("size-%s.png" % re.sub(r"[^0-9a-zA-Z]", "_", text))
            _rm(out)
            proc = run_gui("--screenshot", out, "--screenshot-size", text)
            blob = text_of(proc)
            self.assertEqual(proc.returncode, 1, "尺寸 %r 非法，必须 rc=1：\n%s" % (text, blob))
            self.assertIn("尺寸非法", blob, "尺寸 %r 必须点名「尺寸非法」：\n%s" % (text, blob))
            self.assertFalse(os.path.exists(out), "尺寸非法却还是写了文件：%s" % out)

    def test_a_size_without_a_path_is_named(self):
        """--screenshot-size 单独出现 = 它无处可用：点名，别装作没事（也不许往仓库里写东西）。"""
        proc = run_gui("--screenshot-size", "320x240")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 1, blob)
        self.assertIn("--screenshot-size 只在 --screenshot 下有意义", blob, blob)

    def test_mixing_screenshot_with_another_mode_is_named(self):
        """被悄悄忽略的 flag 最坏（票 23/29 的教训）：与别的模式混用要 rc=1 且点名。"""
        out = _p("mixed-mode.png")
        _rm(out)
        proc = run_gui("--screenshot", out, "--smoke-test")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 1, blob)
        self.assertIn("--smoke-test", blob, "必须点名那个被混进来的模式：\n%s" % blob)
        self.assertFalse(os.path.exists(out), "混用被拒时不许写文件：%s" % out)


# ---------------------------------------------------------------- ③ 帮助与文档（接口在哪儿、默认值是多少）
class HelpAndDocPinsTest(unittest.TestCase):

    def test_help_names_the_flags_and_the_default_size(self):
        proc = run_gui("--help")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("--screenshot ", proc.stdout)
        self.assertIn("--screenshot-size WxH", proc.stdout)
        self.assertIn("%dx%d" % (DEFAULT_WIDTH, DEFAULT_HEIGHT), proc.stdout,
                      "--help 里必须写出默认尺寸：\n%s" % proc.stdout)
        self.assertIn("不是验收", proc.stdout, "--help 里必须说清它不参与验收：\n%s" % proc.stdout)

    def test_the_build_doc_has_the_screenshot_section_and_says_it_is_not_acceptance(self):
        with open(DOC, "r", encoding="utf-8", errors="replace") as handle:
            doc = handle.read()
        for needle in ("--screenshot", "--screenshot-size", "gui_screenshot.bat",
                       "build\\screenshots", "1280x800", "这不是验收", "无头冒烟",
                       "QT_QPA_PLATFORM", "offscreen", "windows", "fontdir", "requested=",
                       "scaled="):
            self.assertIn(needle, doc, "docs/build/qt-gui.md 的截图那节缺 %r" % needle)
        self.assertIn("不做", doc, "要写清**不做**像素金值比对")
        self.assertIn("基线 PNG", doc, "要写清不往仓库放基线 PNG")


# ---------------------------------------------------------------- ④ tools/gui_screenshot.bat
@unittest.skipUnless(os.name == "nt", "tools/gui_screenshot.bat 只在 Windows 上有意义")
class GuiScreenshotBatTest(unittest.TestCase):
    """bat 的三件事：默认 offscreen、把 <Qt>/bin 前置、**把 exe 的退出码原样传出来**。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)

    def test_bat_writes_the_default_product_without_any_qt_on_path(self):
        """★ 正控 ★ PATH 里**只有系统目录**（Qt 与别的工具都不在）⇒ bat 必须自己把 <Qt>/bin 放进去；
        默认平台 offscreen；默认尺寸 = 文档里的那个。"""
        out = _p("bat-default.png")
        _rm(out)
        proc = run_bat(env={"MMDM_SCREENSHOT_OUT": out,
                            "PATH": os.pathsep.join([r"C:\Windows\system32", r"C:\Windows"]),
                            "QT_QPA_PLATFORM": None})
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, "bat 必须自己找到 Qt（PATH 里干干净净）：\n%s" % blob)
        self.assertEqual(png_ihdr(out)[:2], (DEFAULT_WIDTH, DEFAULT_HEIGHT), blob)
        self.assertIn("platform=offscreen", blob,
                      "没设 QT_QPA_PLATFORM 时 bat 默认 offscreen：\n%s" % blob)

    def test_bat_passes_the_exe_exit_code_through(self):
        """★ 反证 D ★ 同一个 bat，尺寸非法 ⇒ bat 的 rc **必须**是 exe 的 1（不是它自己的 2/3/4），
        而且失败时不留产物。"""
        out = _p("bat-bad-size.png")
        _rm(out)
        proc = run_bat("--screenshot-size", "0x0", env={"MMDM_SCREENSHOT_OUT": out})
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 1, "bat 必须把 exe 的码原样传出来：\n%s" % blob)
        self.assertIn("尺寸非法", blob, blob)
        self.assertFalse(os.path.exists(out), "失败不许留产物：%s" % out)

    def test_bat_refuses_an_explicitly_wrong_qt_root(self):
        """★ 反证 D2 ★ $MMDM_QT_ROOT 指错 ⇒ 红且点名（**不许**静默退化到别的 Qt）。"""
        wrong = _p("no-such-qt-root")
        proc = run_bat(env={"MMDM_QT_ROOT": wrong})
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 4, blob)
        self.assertIn("has no bin", blob, blob)
        self.assertIn(wrong, blob, "点名那个错的路径：\n%s" % blob)

    def test_bat_names_a_missing_exe(self):
        """缺 exe ⇒ rc=1 且点名（bat 自己的码；它没有东西可截）。"""
        proc = run_bat(env={"MMDM_GUI_EXE": _p("no-such-mmdm_gui.exe")})
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 1, blob)
        self.assertIn("mmdm_gui.exe not found", blob, blob)
        self.assertIn("no-such-mmdm_gui.exe", blob, blob)


if __name__ == "__main__":
    unittest.main(verbosity=2)
