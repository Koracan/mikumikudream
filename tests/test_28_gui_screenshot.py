#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
#   冷启的数是 worker 里真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。
import os
import re
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)


import hashing  # noqa: E402

import dsh_root  # noqa: E402

EXE_ENV = "MMDM_GUI_EXE"
QT_ENV = "MMDM_QT_ROOT"
QT_VERSION = "6.11.2"
QT_ARCH = "msvc2022_64"

TASK = os.path.join(ROOT, "mise-tasks", "gui_screenshot.py")
TMP = os.path.join(ROOT, "build", "test-tmp", "t28-gui-screenshot")

def default_screenshot_size():
    """默认截图尺寸的唯一来源：src/gui/screenshot.h 里的那两个常量。"""
    with open(os.path.join(ROOT, "src", "gui", "screenshot.h"), encoding="utf-8") as handle:
        text = handle.read()
    found = []
    for name in ("kDefaultScreenshotWidth", "kDefaultScreenshotHeight"):
        at = text.find(name)
        cursor = text.find("=", at) + 1
        while text[cursor] in " \t":
            cursor += 1
        stop = cursor
        while text[stop].isdigit():
            stop += 1
        found.append(int(text[cursor:stop]))
    return found[0], found[1]


DEFAULT_WIDTH, DEFAULT_HEIGHT = default_screenshot_size()

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
LEGAL_COLOR_TYPES = (0, 2, 3, 4, 6)

FETCH_QT = 'mise run fetch_qt'
BUILD_QT = 'set MMDM_QT_ROOT=<Qt 安装根> && mise run build'
TEST_QT = 'set MMDM_QT_ROOT=<Qt 安装根> && mise run test'

SHOT_LINE = re.compile(
    r"^\[OK\] gui screenshot: path=(?P<path>.+?) size=(?P<width>\d+)x(?P<height>\d+) "
    r"requested=(?P<req_w>\d+)x(?P<req_h>\d+) bytes=(?P<bytes>\d+) sha256=(?P<sha256>[0-9a-f]{64}) "
    r"colors=(?P<colors>\d+) nonblank=(?P<nonblank>true|false) scaled=(?P<scaled>[01]) "
    r"platform=(?P<platform>\S+) fontdir=(?P<fontdir>.+)$")
KEY_WIDGETS = re.compile(r"key widgets=(\d+)/(\d+)")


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
        candidates.append((path, label, bool(explicit) and os.path.abspath(explicit) == path))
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
        "     怎么补：\n%s"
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


def _subprocess_env(**overrides):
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


def run_task(*argv, **kwargs):
    overrides = dict(kwargs.pop("env", {}))
    overrides.setdefault("QT_QPA_PLATFORM", None)
    timeout = kwargs.pop("timeout", 300)
    if kwargs:
        raise TypeError("run_task 收到多余的关键字参数：%r" % (kwargs,))
    env = _subprocess_env(**overrides)
    return subprocess.run([sys.executable, TASK, *argv],

                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=timeout, env=env, cwd=ROOT)


def text_of(proc):
    return (proc.stdout or "") + (proc.stderr or "")


def shot_line_of(proc):
    for line in (proc.stdout or "").splitlines():
        match = SHOT_LINE.match(line.strip())
        if match:
            return match.groupdict()
    raise AssertionError("stdout 里没有可核对的那行 [OK] gui screenshot: ...：\n%s" % text_of(proc))


def png_ihdr(path):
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
        return hashing.sha256_bytes(handle.read())


def _rm(path):
    try:
        os.remove(path)
    except OSError:
        pass


def _p(*parts):
    return os.path.join(TMP, *parts)


class ScreenshotInterfaceTest(unittest.TestCase):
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
        self.assertGreater(os.path.getsize(out), 8 + 25, "the file is not even long enough for a PNG header")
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
        out = _p("weak-criteria-320x240.png")
        _rm(out)
        proc = run_gui("--screenshot", out, "--screenshot-size", "320x240")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        fields = shot_line_of(proc)
        colors = int(fields["colors"])
        self.assertGreaterEqual(colors, 1, "one picture must have at least one colour")
        self.assertEqual(fields["nonblank"], "true" if colors > 1 else "false",
                         "nonblank 的定义是 colors > 1：%r" % fields)

    def test_default_size_is_the_documented_one_and_the_default_platform_is_offscreen(self):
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
        fields = shot_line_of(proc)
        self.assertIn(fields["scaled"], ("0", "1"))
        self.assertEqual((int(fields["width"]), int(fields["height"])),
                         (int(fields["req_w"]), int(fields["req_h"])))
        self.assertTrue(fields["fontdir"])

    def test_the_report_says_which_font_directory_it_was_given(self):
        out = _p("fontdir-none-320x240.png")
        _rm(out)
        proc = run_gui("--screenshot", out, "--screenshot-size", "320x240",
                       env={"QT_QPA_FONTDIR": None})
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(shot_line_of(proc)["fontdir"], "none",
                         "没有字体目录提示时必须写 none（不许装作找到了）：\n%s" % text_of(proc))

        given = _p("fonts-dir")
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


class ScreenshotFailurePathsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)

    def test_an_unwritable_output_path_is_red_and_named(self):
        out = _p("no-such-dir", "must-not-exist.png")
        proc = run_gui("--screenshot", out, "--screenshot-size", "320x240")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 1, "输出不可写必须 rc=1：\n%s" % blob)
        self.assertIn("cannot write", blob, "必须点名是哪一种失败：\n%s" % blob)
        self.assertIn("must-not-exist.png", blob, "必须点名那个路径：\n%s" % blob)
        self.assertFalse(os.path.exists(out), "失败不许留半成品：%s" % out)

    def test_a_directory_as_the_output_path_is_red_and_named(self):
        target = _p("i-am-a-directory.png")
        os.makedirs(target, exist_ok=True)
        before = sorted(os.listdir(target))
        proc = run_gui("--screenshot", target, "--screenshot-size", "320x240")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 1, blob)
        self.assertIn("cannot write", blob, blob)
        self.assertEqual(sorted(os.listdir(target)), before,
                         "失败却在目标目录里留下了东西：%s" % blob)

    def test_illegal_sizes_are_red_and_named(self):
        #   旧拼写（--screenshot / --screenshot-size）现在由**入口声明**翻译过去，所以走的是截图那条入口
        #   自己的点名拒绝：拒绝 = 什么都没做 ⇒ rc=2（ADR-0024），文本要点名那个参数与那个尺寸，
        #   stdout 空、磁盘上没有半个文件。原来判的是 rc=1 + 那句中文"尺寸非法"，那是尺寸校验自己
        #   （parse_screenshot_size）那一半的措辞；现在由截图入口那句英文拒绝出面，所以判**行为**。
        for text in ("0x0", "320x0", "0x240", "-320x240", "abc", "320", "320x", "x240",
                     "16777216x10"):
            out = _p("size-%s.png" % re.sub(r"[^0-9a-zA-Z]", "_", text))
            _rm(out)
            proc = run_gui("--screenshot", out, "--screenshot-size", text)
            blob = text_of(proc)
            self.assertEqual(proc.returncode, 2, "尺寸 %r 非法，必须点名拒绝（rc=2）：\n%s" % (text, blob))
            self.assertIn("--size", blob, "拒绝要点名那个参数：\n%s" % blob)
            self.assertIn(text, blob, "拒绝要点名那个尺寸：\n%s" % blob)
            self.assertEqual(proc.stdout, "", "拒绝就是什么都没做：stdout 不许有半屏东西\n%s" % proc.stdout)
            self.assertFalse(os.path.exists(out), "尺寸非法却还是写了文件：%s" % out)

    def test_a_size_without_a_path_is_named(self):
        #   "给了尺寸却没给去处"有两种拼法，两种都必须点名那条欠着的参数（新的那条是入口声明的
        #   必填项，旧的那条同样走入口）：
        #     · mmdm_gui screenshot --size 320x240   → 点名 --output
        #     · mmdm_gui --screenshot-size 320x240   → 点名 --output（旧拼写翻译过去之后一样）
        for argv in (["screenshot", "--size", "320x240"], ["--screenshot-size", "320x240"]):
            with self.subTest(argv=argv):
                proc = run_gui(*argv)
                blob = text_of(proc)
                self.assertEqual(proc.returncode, 2, blob)
                self.assertIn("--output", blob, "尺寸无处可用时必须点名 --output：\n%s" % blob)
                self.assertEqual(proc.stdout, "", proc.stdout)

    def test_mixing_screenshot_with_another_mode_is_named(self):
        #   互斥不再需要一份手抄的名单：截图那条入口没声明 --smoke-test，于是它被点名拒绝
        #   （rc=2，什么都没做）—— 这就是 ADR-0025 的"未声明即拒绝"。
        out = _p("mixed-mode.png")
        _rm(out)
        proc = run_gui("--screenshot", out, "--smoke-test")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("--smoke-test", blob, "必须点名那个被混进来的模式：\n%s" % blob)
        self.assertEqual(proc.stdout, "", "拒绝就是什么都没做：\n%s" % proc.stdout)
        self.assertFalse(os.path.exists(out), "混用被拒时不许写文件：%s" % out)



class HelpPinsTest(unittest.TestCase):
    """帮助把截图那条入口的参数表指出来（旧拼写那一段已经整段删掉，票 09）。

    重新锚定的理由：原来这里钉的是"第一段帮助里印着 --screenshot / --screenshot-size WxH"，
    而那两行属于旧形态那段手工拼接的用法文字 —— 那四族都成了入口之后它不再有任何解析器会比，
    却还印在帮助里（帮助对用户说了谎）。所以这条判据改钉两段帮助真正给出的那份事实：
    第一段只列入口（不列任何旧 flag），截图那条入口的第二段参数表里点名它声明的那两个参数。
    """

    def test_the_first_stage_lists_entries_and_no_legacy_flag(self):
        proc = run_gui("--help")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        for legacy in ("--screenshot ", "--screenshot-size WxH", "--rhi-probe", "--viewport-dump"):
            self.assertNotIn(legacy, proc.stdout,
                             "第一段帮助里还有旧形态那一句 %r（它不再有任何解析器会比）" % legacy)
        for entry in ("screenshot", "timeline_window", "viewport_render", "gizmo_window"):
            self.assertIn(entry, proc.stdout, "第一段帮助的清单里少了入口 %r" % entry)

    def test_the_screenshot_entry_help_names_its_declared_parameters(self):
        proc = run_gui("--help", "screenshot")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        for param in ("--output", "--size"):
            self.assertIn(param, proc.stdout,
                          "截图那条入口自己的帮助里没有点名它的参数 %r：\n%s" % (param, blob))
        self.assertIn("required", proc.stdout, "必填的那一个必须标出来：\n%s" % blob)



@unittest.skipUnless(os.name == "nt", "gui_screenshot 这条任务只在 Windows 上有意义")
class GuiScreenshotTaskTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)

    def test_bat_writes_the_default_product_without_any_qt_on_path(self):
        out = _p("bat-default.png")
        _rm(out)
        proc = run_task(env={"MMDM_SCREENSHOT_OUT": out,
                            "PATH": os.pathsep.join([r"C:\Windows\system32", r"C:\Windows"]),
                            "QT_QPA_PLATFORM": None})
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, "bat 必须自己找到 Qt（PATH 里干干净净）：\n%s" % blob)
        self.assertEqual(png_ihdr(out)[:2], (DEFAULT_WIDTH, DEFAULT_HEIGHT), blob)
        self.assertIn("platform=offscreen", blob,
                      "没设 QT_QPA_PLATFORM 时 bat 默认 offscreen：\n%s" % blob)

    def test_bat_passes_the_exe_exit_code_through(self):
        #   尺寸不合法现在是**入口的拒绝**（rc=2），不是 1：bat 只负责把 exe 的码原样传出来，
        #   所以这里判的是"传出来的那个码与 exe 自己的一致"，以及失败不留产物。
        out = _p("bat-bad-size.png")
        _rm(out)
        proc = run_task("--screenshot-size", "0x0", env={"MMDM_SCREENSHOT_OUT": out})
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, "bat 必须把 exe 的码原样传出来：\n%s" % blob)
        self.assertIn("rc=2", blob, "bat 要报出 exe 交回来的那个码：\n%s" % blob)
        self.assertFalse(os.path.exists(out), "失败不许留产物：%s" % out)


    def test_bat_refuses_an_explicitly_wrong_qt_root(self):
        wrong = _p("no-such-qt-root")
        proc = run_task(env={"MMDM_QT_ROOT": wrong})
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 4, blob)
        self.assertIn("has no bin", blob, blob)
        self.assertIn(wrong, blob, "点名那个错的路径：\n%s" % blob)

    def test_bat_names_a_missing_exe(self):
        proc = run_task(env={"MMDM_GUI_EXE": _p("no-such-mmdm_gui.exe")})
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 1, blob)
        self.assertIn("mmdm_gui.exe not found", blob, blob)
        self.assertIn("no-such-mmdm_gui.exe", blob, blob)


if __name__ == "__main__":
    unittest.main(verbosity=2)
