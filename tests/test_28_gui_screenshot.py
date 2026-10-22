#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import ast
import os
import re
import shutil
import struct
import subprocess
import sys
import unittest
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)


import hashing  # noqa: E402

import dsh_root  # noqa: E402
from api_json_support import entry_listing_text, entry_page_text  # noqa: E402

import tmp_root

EXE_ENV = "MMDM_GUI_EXE"
QT_ENV = "MMDM_QT_ROOT"
QT_VERSION = "6.11.2"
QT_ARCH = "msvc2022_64"

TASK = os.path.join(ROOT, "mise-tasks", "gui_screenshot.py")
TMP = tmp_root.tmp_dir("t28-gui-screenshot")

#  那一对默认像素是这条判据的期望值，手写在这里：以前它是从实现的常量里读回来的，那样判据与产品
#  读的是同一份文本，产品把默认值改掉这边只会跟着改（判据不读源码，ADR-0045）。产品的 --help 自己把
#  这个默认值写出来，所以"没有 --size 时写出来的画是 1280x800"是一件产品行为，反证就是把那个默认值改坏。
DEFAULT_WIDTH, DEFAULT_HEIGHT = 1280, 800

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
    cwd = kwargs.pop("cwd", ROOT)
    if kwargs:
        raise TypeError("run_gui got surplus keyword arguments: %r" % (kwargs,))
    merged = {"QT_QPA_PLATFORM": "offscreen"}
    merged.update(overrides)
    env = _subprocess_env(**merged)
    return subprocess.run([gui_environment().exe, *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env, cwd=cwd)


def run_task(*argv, **kwargs):
    overrides = dict(kwargs.pop("env", {}))
    overrides.setdefault("QT_QPA_PLATFORM", None)
    if kwargs:
        raise TypeError("run_task got surplus keyword arguments: %r" % (kwargs,))
    env = _subprocess_env(**overrides)
    return subprocess.run([sys.executable, TASK, *argv],

                          capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=ROOT)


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
        raise AssertionError("%s: the IHDR color_type=%d is not a legal PNG value" % (path, color_type))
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



FIXTURES = os.path.join(ROOT, "assets", "fixtures")
SESSION_MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
SESSION_MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
SESSION_BONES = "4"

SHOT_ANSWER = re.compile(r"^SHOT_ANSWER (?P<answer>\{.*\})$")
PROBE_STEP = re.compile(
    r"^\[STEP\] window op (?P<index>\d+) (?P<op>.*?) ok=(?P<ok>[01]) status=(?P<status>\S+) "
    r"action=(?P<action>\S+) command=(?P<command>\S+) account_delta=(?P<account_delta>-?\d+) "
    r"account_lines=(?P<account_lines>\d+) record_delta=(?P<record_delta>-?\d+) "
    r"record_lines=(?P<record_lines>\d+) .*? state=(?P<state>.*?) upload_error=.*? message=(?P<message>.*)$")
PROBE_INFO = re.compile(
    r"^\[INFO\] gui window probe: platform=(?P<platform>\S+) window=(?P<width>\d+)x(?P<height>\d+) ")
STATE_FIELD = re.compile(r"(?P<key>[a-z_]+)=(?P<value>'[^']*'|\S+)")
MISSING_WINDOW_MARK = "needs a window to run in"


def run_window(source, **kwargs):
    """这一跑要做的几件事写成一份脚本，探针收的是那份脚本（一次启动、一条一条算子调用）。"""
    platform = kwargs.pop("platform", "offscreen")
    cwd = kwargs.pop("cwd", ROOT)
    if kwargs:
        raise TypeError("run_window got unexpected keyword arguments: %r" % (kwargs,))
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "the-window-run-%s.py" % hashing.sha256_bytes(source.encode("utf-8"))[:16])
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(source)
    return run_gui("window_probe", "--profile", "none", "--script", path,
                   env={"QT_QPA_PLATFORM": platform}, cwd=cwd)


def the_session_run(*lines):
    return "import mmdm\n" + "".join(line + "\n" for line in lines)


def open_the_fixtures():
    return ("mmdm.invoke_operator('open_model', path=%r)" % SESSION_MODEL,
            "mmdm.invoke_operator('open_motion', path=%r)" % SESSION_MOTION)


def session_shot(name):
    return ("print('SHOT_ANSWER ' + repr(mmdm.invoke_operator('screenshot', path=%r)['data']))" % name)


def probe_window(proc):
    for line in (proc.stdout or "").splitlines():
        match = PROBE_INFO.match(line.strip())
        if match:
            return match.groupdict()
    return None


def step_rows(proc):
    rows = []
    for line in (proc.stdout or "").splitlines():
        match = PROBE_STEP.match(line.strip())
        if match:
            fields = match.groupdict()
            fields["state_fields"] = {m.group("key"): m.group("value").strip("'")
                                      for m in STATE_FIELD.finditer(fields["state"])}
            rows.append(fields)
    return rows


def session_rows(proc):
    return [row for row in step_rows(proc) if row["op"].startswith("screenshot path=")]


def session_responses(proc):
    out = []
    for line in (proc.stdout or "").splitlines():
        match = SHOT_ANSWER.match(line.strip())
        if match is not None:
            out.append(ast.literal_eval(match.group("answer")))
    return out


def png_pixels(path):
    with open(path, "rb") as handle:
        data = handle.read()
    if data[:8] != PNG_MAGIC:
        raise AssertionError("%s is not a PNG (first 8 bytes = %r)" % (path, data[:8]))
    cursor = 8
    idat = bytearray()
    width = height = depth = color = -1
    while cursor + 8 <= len(data):
        length, kind = struct.unpack(">I4s", data[cursor:cursor + 8])
        body = data[cursor + 8:cursor + 8 + length]
        if kind == b"IHDR":
            width, height, depth, color = struct.unpack(">IIBB", body[:10])
        elif kind == b"IDAT":
            idat += body
        elif kind == b"IEND":
            break
        cursor += 12 + length
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(color)
    if channels is None:
        raise AssertionError("%s: the IHDR color_type=%d is not one this reader knows" % (path, color))
    if depth != 8:
        raise AssertionError("%s: the IHDR bit depth=%d is not 8" % (path, depth))
    raw = zlib.decompress(bytes(idat))
    stride = width * channels
    pixels = bytearray()
    previous = bytearray(stride)
    at = 0
    for _row in range(height):
        kind = raw[at]
        at += 1
        line = bytearray(raw[at:at + stride])
        at += stride
        if kind == 1:
            for i in range(channels, stride):
                line[i] = (line[i] + line[i - channels]) & 0xFF
        elif kind == 2:
            for i in range(stride):
                line[i] = (line[i] + previous[i]) & 0xFF
        elif kind == 3:
            for i in range(stride):
                left = line[i - channels] if i >= channels else 0
                line[i] = (line[i] + ((left + previous[i]) >> 1)) & 0xFF
        elif kind == 4:
            for i in range(stride):
                left = line[i - channels] if i >= channels else 0
                above = previous[i]
                corner = previous[i - channels] if i >= channels else 0
                guess = left + above - corner
                pa, pb, pc = abs(guess - left), abs(guess - above), abs(guess - corner)
                pick = left if (pa <= pb and pa <= pc) else (above if pb <= pc else corner)
                line[i] = (line[i] + pick) & 0xFF
        elif kind != 0:
            raise AssertionError("%s: the scanline filter %d is not a legal PNG value" % (path, kind))
        pixels += line
        previous = line
    return (width, height, channels, bytes(pixels))


def picture_diff(first, second, step=3):
    width, height, channels, left = first
    width2, height2, channels2, right = second
    if (width, height, channels) != (width2, height2, channels2):
        raise AssertionError("the two pictures are not even the same size: %dx%d vs %dx%d"
                             % (width, height, width2, height2))
    colors = set()
    sampled = 0
    changed = 0
    for y in range(0, height, step):
        row = y * width * channels
        for x in range(0, width, step):
            at = row + x * channels
            colors.add(left[at:at + 3])
            sampled += 1
            if left[at:at + channels] != right[at:at + channels]:
                changed += 1
    return (float(changed) / float(sampled) if sampled else 0.0, len(colors))


def normalization_problems(answer, window):
    problems = []
    for field in ("window_width", "window_height", "grab_width", "grab_height", "normalized"):
        if field not in answer:
            problems.append("the response carries no %s: %r" % (field, answer))
    if problems:
        return problems
    reported_window = (answer["window_width"], answer["window_height"])
    if reported_window != window:
        problems.append("the response reports the window as %r while this run's window is %r"
                        % (reported_window, window))
    product = (answer["width"], answer["height"])
    if product != window:
        problems.append("the product is %r while the window is %r (the picture is not the window's own size)"
                        % (product, window))
    grab = (answer["grab_width"], answer["grab_height"])
    normalized = answer["normalized"]
    if not isinstance(normalized, bool):
        problems.append("the normalisation reading is not a yes/no: %r" % (normalized,))
    elif normalized != (grab != window):
        problems.append("normalized=%r while grab() handed over %r and the window is %r"
                        % (normalized, grab, window))
    elif normalized and grab == product:
        problems.append("normalized=true yet the pixels grab() handed over are already the product's size %r"
                        % (grab,))
    elif not normalized and grab != product:
        problems.append("normalized=false yet grab() handed over %r while the product is %r" % (grab, product))
    return problems


class SessionScreenshotTest(unittest.TestCase):

    PANELS_ON = "session-shot-panels-on.png"
    PANELS_OFF = "session-shot-panels-off.png"

    @classmethod
    def setUpClass(cls):
        cls.workdir = _p("caller-path")
        shutil.rmtree(cls.workdir, ignore_errors=True)
        os.makedirs(cls.workdir)
        cls.proc = run_window(the_session_run(
            *open_the_fixtures(),
            session_shot(cls.PANELS_ON),
            "mmdm.invoke_operator('trigger_action', action='mmdm_action_view_panels')",
            session_shot(cls.PANELS_OFF)), platform="windows", cwd=cls.workdir)
        cls.blob = text_of(cls.proc)
        cls.info = probe_window(cls.proc)
        cls.responses = session_responses(cls.proc)
        cls.pictures = {name: png_pixels(os.path.join(cls.workdir, name))
                        for name in (cls.PANELS_ON, cls.PANELS_OFF)}

    def answers(self):
        self.assertEqual(len(self.responses), 2,
                         "the two screenshot calls did not both answer (each one is a session action):\n%s"
                         % self.blob)
        return list(zip((self.PANELS_ON, self.PANELS_OFF), self.responses))

    def test_the_real_window_run_is_green_and_both_products_landed(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)
        self.assertIsNotNone(self.info, "the probe reported no window geometry:\n%s" % self.blob)
        self.assertEqual(self.info["platform"], "windows",
                         "this arm has to be a real window (offscreen is an empty shell): %s" % self.blob)
        for name in (self.PANELS_ON, self.PANELS_OFF):
            self.assertTrue(os.path.isfile(os.path.join(self.workdir, name)),
                            "%s is not on disk:\n%s" % (name, self.blob))

    def test_the_response_names_path_bytes_sha256_and_dimensions(self):
        for name, answer in self.answers():
            path = os.path.join(self.workdir, name)
            with self.subTest(shot=name):
                for field in ("path", "bytes", "sha256", "width", "height"):
                    self.assertIn(field, answer,
                                  "the response of %s carries no %s: %r" % (name, field, answer))
                self.assertEqual(answer["bytes"], os.path.getsize(path),
                                 "the byte count in the response is not the file's: %r" % (answer,))
                self.assertEqual(answer["sha256"], sha256_of(path),
                                 "the sha256 in the response is not the file's: %r" % (answer,))
                width, height, _depth, _color = png_ihdr(path)
                self.assertEqual((answer["width"], answer["height"]), (width, height),
                                 "the dimensions in the response are not the PNG's: %r" % (answer,))

    def test_the_png_is_the_window_of_the_same_run(self):
        window = (int(self.info["width"]), int(self.info["height"]))
        for name, answer in self.answers():
            with self.subTest(shot=name):
                self.assertEqual(png_ihdr(os.path.join(self.workdir, name))[:2], window,
                                 "the picture is not the window this run reports (%r): %s" % (window, name))
                self.assertEqual((answer["width"], answer["height"]), window, answer)
                self.assertEqual((self.pictures[name][0], self.pictures[name][1]), window)

    def test_the_response_carries_no_camera_parameters(self):
        forbidden = ("camera", "yaw", "pitch", "distance", "pivot", "fov", "aspect", "near", "far")
        for name, answer in self.answers():
            with self.subTest(shot=name):
                for field in answer:
                    self.assertFalse(any(word in str(field).lower() for word in forbidden),
                                     "%s: the response carries a camera reading (%r): %r"
                                     % (name, field, answer))

    def test_the_response_says_whether_the_pixels_were_normalised(self):
        window = (int(self.info["width"]), int(self.info["height"]))
        problems = []
        for name, answer in self.answers():
            problems += ["%s: %s" % (name, piece) for piece in normalization_problems(answer, window)]
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_normalisation_reading_names_the_arm_and_tells_the_two_apart(self):
        window = (int(self.info["width"]), int(self.info["height"]))
        answer = self.answers()[0][1]
        self.assertEqual(normalization_problems(answer, window), [])
        arm = "the resampled arm" if answer["normalized"] else "the native arm (no resampling)"
        print("  [ARMS] the screenshot operator on this display: grab() handed over %dx%d, the window"
              " is %dx%d => %s" % (answer["grab_width"], answer["grab_height"], window[0], window[1], arm))

        larger = (window[0] * 2, window[1] * 2)
        for where, grab, flag in (("a 100-percent display (grab == window)", window, False),
                                  ("a scaled display (grab > window)", larger, True)):
            reading = dict(answer)
            reading["grab_width"], reading["grab_height"] = grab
            reading["normalized"] = flag
            self.assertEqual(normalization_problems(reading, window), [],
                             "%s is a self-consistent reading and the criterion is red => it pins one machine,"
                             " not the fact" % where)
        for where, grab, flag in (("grab == window", window, True),
                                  ("grab > window", larger, False)):
            reading = dict(answer)
            reading["grab_width"], reading["grab_height"] = grab
            reading["normalized"] = flag
            self.assertTrue(normalization_problems(reading, window),
                            "%s with normalized=%r is a contradiction and the criterion is green => it spins"
                            " on nothing" % (where, flag))

    def test_the_picture_follows_the_window_at_that_moment(self):
        ratio, colors = picture_diff(self.pictures[self.PANELS_ON], self.pictures[self.PANELS_OFF])
        self.assertGreaterEqual(colors, 2,
                                "the picture has exactly one colour => it is a fill, not a window")
        self.assertGreater(ratio, 0.05,
                           "the panels were toggled off and only %.1f%% of the picture changed => the pixels"
                           " are not the window that is really in front of the user" % (ratio * 100.0))

    def test_the_path_is_the_callers_own(self):
        for name, answer in self.answers():
            with self.subTest(shot=name):
                self.assertEqual(answer["path"], name,
                                 "the response did not echo the caller's path verbatim: %r" % (answer,))
                self.assertFalse(os.path.exists(os.path.join(ROOT, name)),
                                 "a relative path was resolved somewhere else than the caller's"
                                 " working directory (%s)" % name)
        self.assertEqual(sorted(os.listdir(self.workdir)), sorted([self.PANELS_ON, self.PANELS_OFF]),
                         "the command wrote something next to the product it was asked for")


class SessionScreenshotWithoutAWindowTest(unittest.TestCase):

    NAME = "must-not-exist-headless.png"

    @classmethod
    def setUpClass(cls):
        cls.workdir = _p("no-window")
        shutil.rmtree(cls.workdir, ignore_errors=True)
        os.makedirs(cls.workdir)
        cls.proc = run_window(the_session_run(*open_the_fixtures(), session_shot(cls.NAME)),
                              platform="offscreen", cwd=cls.workdir)
        cls.blob = text_of(cls.proc)
        cls.rows = session_rows(cls.proc)
        cls.row = cls.rows[-1] if cls.rows else None

    def test_this_arm_really_is_the_headless_shell(self):
        info = probe_window(self.proc)
        self.assertIsNotNone(info, "the probe reported no window geometry:\n%s" % self.blob)
        self.assertEqual(info["platform"], "offscreen", self.blob)

    def test_the_missing_window_is_refused_by_name(self):
        self.assertIsNotNone(self.row, "the console op left no reading:\n%s" % self.blob)
        self.assertEqual(self.row["status"], "refused",
                         "asking for the window headless is not a refusal:\n%s" % self.blob)
        self.assertIn(MISSING_WINDOW_MARK, self.row["message"],
                      "the refusal does not name what is missing: %s" % self.row["message"])

    def test_nothing_was_done_and_no_half_file_is_left(self):
        self.assertIsNotNone(self.row, self.blob)
        self.assertEqual(self.row["account_delta"], "0",
                         "the refusal touched the session account: %s" % self.blob)
        self.assertEqual(self.row["record_delta"], "1", self.blob)
        self.assertEqual(self.row["state_fields"].get("has_session"), "1", self.blob)
        for field, value in (("frame", "0"), ("undo_depth", "0"), ("undo_cursor", "0"),
                             ("selected_bone", "-1"), ("bones", SESSION_BONES)):
            self.assertEqual(self.row["state_fields"].get(field), value,
                             "the refusal changed the session's %s: %s" % (field, self.blob))
        self.assertEqual(os.listdir(self.workdir), [],
                         "the refusal left something on disk: %r" % (os.listdir(self.workdir),))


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
        for argv in (["screenshot", "--size", "320x240"], ["--screenshot-size", "320x240"]):
            with self.subTest(argv=argv):
                proc = run_gui(*argv)
                blob = text_of(proc)
                self.assertEqual(proc.returncode, 2, blob)
                self.assertIn("--output", blob, "when the size has nowhere to go it has to name --output:\n%s" % blob)
                self.assertEqual(proc.stdout, "", proc.stdout)

    def test_mixing_screenshot_with_another_mode_is_named(self):
        out = _p("mixed-mode.png")
        _rm(out)
        proc = run_gui("--screenshot", out, "--smoke-test")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("--smoke-test", blob, "it has to name the mode that was mixed in:\n%s" % blob)
        self.assertEqual(proc.stdout, "", "a refusal is doing nothing at all:\n%s" % proc.stdout)
        self.assertFalse(os.path.exists(out), "when the mix-up is refused it must not write a file: %s" % out)



class HelpPinsTest(unittest.TestCase):

    def test_the_first_stage_lists_entries_and_no_legacy_flag(self):
        proc = run_gui("--help")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        first_stage = entry_listing_text(proc)
        for legacy in ("--screenshot ", "--screenshot-size WxH", "--rhi-probe", "--viewport-dump"):
            self.assertNotIn(legacy, first_stage,
                             "the first stage of the help still carries that old-shape sentence %r (nothing parses it any more)" % legacy)
        for entry in ("screenshot", "timeline_window", "viewport_render", "gizmo_window"):
            self.assertIn(entry, first_stage, "the list in the first stage of the help is missing the entry %r" % entry)

    def test_the_screenshot_entry_help_names_its_declared_parameters(self):
        proc = run_gui("--help", "screenshot")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        page = entry_page_text(proc, "screenshot")
        for param in ("--output", "--size"):
            self.assertIn(param, page,
                          "the help of the screenshot entry does not name its argument %r:\n%s" % (param, blob))
        self.assertIn("required", page, "the required one has to be marked:\n%s" % blob)



if __name__ == "__main__":
    unittest.main(verbosity=2)
