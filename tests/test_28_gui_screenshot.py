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
BUILD_QT = 'set MMDM_QT_ROOT=<Qt install root> && mise run build'
TEST_QT = 'set MMDM_QT_ROOT=<Qt install root> && mise run test'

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
        candidates.append((explicit, "$%s (given explicitly)" % EXE_ENV, True))
    candidates.append((os.path.join(ROOT, "build", "mmdm_gui.exe"),
                       "<tree root>/build/mmdm_gui.exe (the product of mise run build)", False))
    return candidates


def qt_candidates():
    explicit = os.environ.get(QT_ENV)
    candidates = []
    for label, path in dsh_root.candidates(qt_sub(), anchor=ROOT):
        candidates.append((path, label, bool(explicit) and os.path.abspath(explicit) == path))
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
        "     how to fix it:\n%s"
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
        raise TypeError("run_gui got surplus keyword arguments: %r" % (kwargs,))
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
        raise TypeError("run_task got surplus keyword arguments: %r" % (kwargs,))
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
    raise AssertionError("stdout has no checkable [OK] gui screenshot: ... line:\n%s" % text_of(proc))


def png_ihdr(path):
    with open(path, "rb") as handle:
        head = handle.read(33)
    if head[:8] != PNG_MAGIC:
        raise AssertionError("%s is not a PNG (first 8 bytes = %r)" % (path, head[:8]))
    length, chunk = struct.unpack(">I4s", head[8:16])
    if chunk != b"IHDR":
        raise AssertionError("the first chunk of %s is not IHDR (%r)" % (path, chunk))
    if length != 13:
        raise AssertionError("the IHDR length of %s is not 13 (%d)" % (path, length))
    width, height, depth, color_type = struct.unpack(">IIBB", head[16:26])
    if color_type not in LEGAL_COLOR_TYPES:
        raise AssertionError("the IHDR color_type=%d of %s is not a legal PNG value" % (path, color_type))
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
        self.assertEqual(proc.returncode, 0, "the screenshot has to be rc=0:\n%s" % blob)
        self.assertNotIn("[FAIL]", blob)
        self.assertTrue(os.path.isfile(out), "the PNG did not land on disk:\n%s" % blob)
        self.assertGreater(os.path.getsize(out), 8 + 25, "the file is not even long enough for a PNG header")
        width, height, _depth, _color = png_ihdr(out)
        self.assertEqual((width, height), (320, 240),
                         "the width/height in the IHDR has to equal the requested size (--screenshot-size 320x240):\n%s" % blob)
        fields = shot_line_of(proc)
        self.assertEqual((int(fields["width"]), int(fields["height"])),
                         (int(fields["req_w"]), int(fields["req_h"])),
                         "the PNG size in the report does not match the requested size: %r\n%s" % (fields, blob))
        self.assertEqual((int(fields["req_w"]), int(fields["req_h"])), (320, 240))
        self.assertEqual(fields["platform"], "offscreen",
                         "the test forces offscreen (reproducible); a real window is another route (the same implementation):\n%s" % blob)
        self.assertIn(fields["scaled"], ("0", "1"))

    def test_the_report_line_matches_the_file_on_disk(self):
        out = _p("report-matches-480x320.png")
        _rm(out)
        proc = run_gui("--screenshot", out, "--screenshot-size", "480x320")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        fields = shot_line_of(proc)
        reported = fields["path"]
        self.assertTrue(os.path.isabs(reported), "the report has to carry an **absolute** path: %r" % reported)
        self.assertEqual(os.path.normcase(os.path.normpath(reported)),
                         os.path.normcase(os.path.normpath(out)),
                         "the path in the report is not the one that landed on disk: %r vs %r" % (reported, out))
        self.assertEqual(int(fields["bytes"]), os.path.getsize(out),
                         "the byte count in the report != the real file size:\n%s" % blob)
        self.assertEqual(fields["sha256"], sha256_of(out),
                         "the sha256 in the report != the real sha256 of the file:\n%s" % blob)

    def test_colors_and_nonblank_are_self_consistent_but_weak(self):
        out = _p("weak-criteria-320x240.png")
        _rm(out)
        proc = run_gui("--screenshot", out, "--screenshot-size", "320x240")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        fields = shot_line_of(proc)
        colors = int(fields["colors"])
        self.assertGreaterEqual(colors, 1, "one picture must have at least one colour")
        self.assertEqual(fields["nonblank"], "true" if colors > 1 else "false",
                         "nonblank is defined as colors > 1: %r" % fields)

    def test_default_size_is_the_documented_one_and_the_default_platform_is_offscreen(self):
        out = _p("default-size-1280x800.png")
        _rm(out)
        proc = run_gui("--screenshot", out, env={"QT_QPA_PLATFORM": None})
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertEqual(png_ihdr(out)[:2], (DEFAULT_WIDTH, DEFAULT_HEIGHT),
                         "the default size has to be the %dx%d of --help / the docs:\n%s"
                         % (DEFAULT_WIDTH, DEFAULT_HEIGHT, blob))
        self.assertEqual(shot_line_of(proc)["platform"], "offscreen",
                         "without QT_QPA_PLATFORM set it has to pick offscreen on its own (headless):\n%s" % blob)

    def test_it_builds_the_same_tree_as_the_smoke_test(self):
        smoke = run_gui("--smoke-test")
        self.assertEqual(smoke.returncode, 0, text_of(smoke))
        smoke_match = KEY_WIDGETS.search(smoke.stdout or "")
        self.assertIsNotNone(smoke_match, "the --smoke-test line has no key-widget count:\n%s" % text_of(smoke))

        out = _p("same-tree-320x240.png")
        _rm(out)
        proc = run_gui("--screenshot", out, "--screenshot-size", "320x240")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        shot_match = KEY_WIDGETS.search(proc.stdout or "")
        self.assertIsNotNone(shot_match, "the screenshot route did not print the shell smoke line:\n%s" % blob)
        self.assertEqual(shot_match.groups(), smoke_match.groups(),
                         "the tree built for the screenshot is not the same one as for --smoke-test (different key-widget counts):\n%s" % blob)
        self.assertIn("gui smoke", proc.stdout,
                      "the shell smoke test has to run once before the screenshot (a screenshot of a tree that was not built means nothing):\n%s" % blob)

    def test_the_report_line_keeps_the_deviation_fields_verbatim(self):
        out = _p("schema-320x240.png")
        _rm(out)
        proc = run_gui("--screenshot", out, "--screenshot-size", "320x240")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        line = next((candidate.strip() for candidate in (proc.stdout or "").splitlines()
                     if candidate.strip().startswith("[OK] gui screenshot:")), None)
        self.assertIsNotNone(line, "there is no [OK] gui screenshot: ... line:\n%s" % blob)
        for key in ("path=", "size=", "requested=", "bytes=", "sha256=", "colors=", "nonblank=",
                    "scaled=", "platform=", "fontdir="):
            self.assertIn(key, line,
                          "the report line is missing the field %r (the schema is fixed; dropping it = silently hiding the deviation):\n%s"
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
                         "without a font-directory hint it has to write none (it must not pretend it found one):\n%s" % text_of(proc))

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
                         "when a font directory is given it has to be written out verbatim:\n%s" % blob2)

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
                        "a relative path has to resolve against the cwd: expected %s, nothing is there:\n%s" % (product, blob))
        fields = shot_line_of(proc)
        self.assertTrue(os.path.isabs(fields["path"]),
                        "the report has to carry an absolute path: %r" % fields["path"])
        self.assertEqual(os.path.normcase(os.path.normpath(fields["path"])),
                         os.path.normcase(os.path.normpath(product)),
                         "the absolute path in the report is not the copy under the cwd: %r vs %r" % (fields["path"], product))
        self.assertEqual(fields["sha256"], sha256_of(product), blob)


class ScreenshotFailurePathsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)

    def test_an_unwritable_output_path_is_red_and_named(self):
        out = _p("no-such-dir", "must-not-exist.png")
        proc = run_gui("--screenshot", out, "--screenshot-size", "320x240")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 1, "an unwritable output has to be rc=1:\n%s" % blob)
        self.assertIn("cannot write", blob, "it has to name which kind of failure it is:\n%s" % blob)
        self.assertIn("must-not-exist.png", blob, "it has to name that path:\n%s" % blob)
        self.assertFalse(os.path.exists(out), "a failure must not leave half a product behind: %s" % out)

    def test_a_directory_as_the_output_path_is_red_and_named(self):
        target = _p("i-am-a-directory.png")
        os.makedirs(target, exist_ok=True)
        before = sorted(os.listdir(target))
        proc = run_gui("--screenshot", target, "--screenshot-size", "320x240")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 1, blob)
        self.assertIn("cannot write", blob, blob)
        self.assertEqual(sorted(os.listdir(target)), before,
                         "it failed yet left something in the target directory: %s" % blob)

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
            self.assertEqual(proc.returncode, 2, "the size %r is illegal, it has to be refused by name (rc=2):\n%s" % (text, blob))
            self.assertIn("--size", blob, "the refusal has to name that argument:\n%s" % blob)
            self.assertIn(text, blob, "the refusal has to name that size:\n%s" % blob)
            self.assertEqual(proc.stdout, "", "a refusal is doing nothing at all: stdout must not hold half a screen of stuff\n%s" % proc.stdout)
            self.assertFalse(os.path.exists(out), "the size was illegal and it still wrote a file: %s" % out)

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
                self.assertIn("--output", blob, "when the size has nowhere to go it has to name --output:\n%s" % blob)
                self.assertEqual(proc.stdout, "", proc.stdout)

    def test_mixing_screenshot_with_another_mode_is_named(self):
        #   互斥不再需要一份手抄的名单：截图那条入口没声明 --smoke-test，于是它被点名拒绝
        #   （rc=2，什么都没做）—— 这就是 ADR-0025 的"未声明即拒绝"。
        out = _p("mixed-mode.png")
        _rm(out)
        proc = run_gui("--screenshot", out, "--smoke-test")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("--smoke-test", blob, "it has to name the mode that was mixed in:\n%s" % blob)
        self.assertEqual(proc.stdout, "", "a refusal is doing nothing at all:\n%s" % proc.stdout)
        self.assertFalse(os.path.exists(out), "when the mix-up is refused it must not write a file: %s" % out)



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
                             "the first stage of the help still carries that old-shape sentence %r (nothing parses it any more)" % legacy)
        for entry in ("screenshot", "timeline_window", "viewport_render", "gizmo_window"):
            self.assertIn(entry, proc.stdout, "the list in the first stage of the help is missing the entry %r" % entry)

    def test_the_screenshot_entry_help_names_its_declared_parameters(self):
        proc = run_gui("--help", "screenshot")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        for param in ("--output", "--size"):
            self.assertIn(param, proc.stdout,
                          "the help of the screenshot entry does not name its argument %r:\n%s" % (param, blob))
        self.assertIn("required", proc.stdout, "the required one has to be marked:\n%s" % blob)



@unittest.skipUnless(os.name == "nt", "the gui_screenshot task only makes sense on Windows")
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
        self.assertEqual(proc.returncode, 0, "the bat has to find Qt on its own (the PATH is scrubbed clean):\n%s" % blob)
        self.assertEqual(png_ihdr(out)[:2], (DEFAULT_WIDTH, DEFAULT_HEIGHT), blob)
        self.assertIn("platform=offscreen", blob,
                      "without QT_QPA_PLATFORM set the bat defaults to offscreen:\n%s" % blob)

    def test_bat_passes_the_exe_exit_code_through(self):
        #   尺寸不合法现在是**入口的拒绝**（rc=2），不是 1：bat 只负责把 exe 的码原样传出来，
        #   所以这里判的是"传出来的那个码与 exe 自己的一致"，以及失败不留产物。
        out = _p("bat-bad-size.png")
        _rm(out)
        proc = run_task("--screenshot-size", "0x0", env={"MMDM_SCREENSHOT_OUT": out})
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, "the bat has to pass the exe exit code through unchanged:\n%s" % blob)
        self.assertIn("rc=2", blob, "the bat has to report the code the exe handed back:\n%s" % blob)
        self.assertFalse(os.path.exists(out), "a failure must not leave a product behind: %s" % out)


    def test_bat_refuses_an_explicitly_wrong_qt_root(self):
        wrong = _p("no-such-qt-root")
        proc = run_task(env={"MMDM_QT_ROOT": wrong})
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 4, blob)
        self.assertIn("has no bin", blob, blob)
        self.assertIn(wrong, blob, "it has to name that wrong path:\n%s" % blob)

    def test_bat_names_a_missing_exe(self):
        proc = run_task(env={"MMDM_GUI_EXE": _p("no-such-mmdm_gui.exe")})
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 1, blob)
        self.assertIn("mmdm_gui.exe not found", blob, blob)
        self.assertIn("no-such-mmdm_gui.exe", blob, blob)


if __name__ == "__main__":
    unittest.main(verbosity=2)
