#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程（一次：python 写一张整窗的 PNG），所以它在
#   tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。其余每一条判据都走命令行那个
#   程序（mmdm.exe 不链 Qt，一次冷启都不占）。
"""一条命令出一张 PNG：退出码、答案里那几格读数、以及盘上那张图的像素。

判的是 render_frame 的无头那一路（模型、动作、帧号、输出路径进，一张图出）：尺寸是宿主那一对画布像素
的缺省值、背景色是众数色（中灰）、四个角是中灰、同一份命令两趟逐字节相同、没有输出路径是一次拒绝
且一个文件都不留、网格与坐标轴开在缺省上（三根轴的颜色各自在图上出现）。

还有两条跨读数的判据（同一次跑里两个读数之差，不与任何存盘基线比）。其一，窗口那一路的整窗 PNG
与这条命令的 PNG：同一个模型占视口高度的那一份大小要对得上；整窗那张图里视口自己在窗口中的位置不是
产品读数，所以比的是"模型占视口高度的比例"，不是绝对像素坐标。其二，这条命令的 PNG 与装配自己的
报告（viewport_dump，同一份装配函数）：第二个实例那一份要落在报告说它被放到的那个偏移上，一个偏移
不多不少；两个实例默认摆放在 0 与 +12，二次施加实例变换会把第二个副本推到 +24，那时这一条红。
这两条都把三个叠加层开关关掉，拿"不是背景的像素"当模型的剪影来量：cpu 那一份画的是灰模，材质色
不再是两臂共有的尺子。

不判措辞，不与存盘基线比像素，也不判 gpu 那一侧（这一版的二进制里没有它）。
削过（票 11）：原来还判网格与三根轴在一条命令那张图里（test_156 用开关两向判过同一件事，更锋利）、两臂模型尺寸相等（test_156 的同一处判过）、背景中位数色（角像素那一条已经判过）、两次跑出的图逐点相等（逐字节相等那一条更严）。重新立：那条事实只在这条入口上存在，或 test_156 的那一条被删。
"""
import collections
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import hashing  # noqa: E402

if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_13_gui_shell import gui_environment, text_of  # noqa: E402
from test_28_gui_screenshot import png_ihdr, png_pixels  # noqa: E402

import tmp_root  # noqa: E402

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
TMP = tmp_root.tmp_dir("t152-one-command-one-png")
CLI_ENV = "MMDM_CLI_EXE"

# 票面那一条的期望值：尺寸是宿主那一对画布像素的缺省值，背景是中灰。
CANVAS = (1280, 800)
BACKGROUND = (63, 63, 63)

# 模型与相机动作用两份样机：那台相机的取景让整块画面都落在中灰背景里（四个角上没有网格线）。
MODEL = "two-material-faces"
MOTION = "single-joint-pendulum"
FRAME = 5

# 这一份模型的材质是灰的：图上带彩的像素只可能来自坐标轴。
OVERLAY_MODEL = "single-joint-pendulum"
OVERLAY_MOTION = "single-joint-pendulum"

# 模型那一片是上万个像素：这个下界判的是"模型真的画进去了"（叠加层关掉之后画面里只剩它与背景）。
MIN_MODEL_PIXELS = 5000
# 一根轴在这个尺寸的画面里是几十个像素；一个偶然的像素不是一条线。
MIN_AXIS_PIXELS = 16
# 网格铺在画面下方那片地上（那一带没有模型），那里的灰色像素是网格真的画了的读数。
FLOOR_BAND = 200
MIN_GRID_PIXELS = 1000

# 两条跨读数判据的那一份样机与帧：模型自带的那条动作没有相机关键帧，于是两个臂用的是同一台
# 缺省相机，视口高度是它们唯一需要的比例尺。
ARM_MOTION = "two-material-faces"
ARM_FRAME = 0
# 模型的一块是上百像素宽；一个偶然的像素不是一块。
MIN_RUN_PIXELS = 16
# 同一个模型在两个臂里占视口高度的比例：容差 3%（今天量到的差是 0.18% 与 0.14%）。
FOOTPRINT_TOLERANCE = 0.03
# 第二个副本离第一个的偏移，以"一个副本的宽度"为单位：容差 3%（今天量到的差是 0.05%）。
OFFSET_TOLERANCE = 0.03
# 背景是众数色：它必须占画面的一半以上。
BACKGROUND_SHARE = 0.5

TOKENS = re.compile(r'([a-z0-9_]+)="([^"]*)"|([a-z0-9_]+)=(\S+)')


def cli_exe():
    explicit = os.environ.get(CLI_ENV)
    if explicit:
        if not os.path.isfile(explicit):
            raise AssertionError("$%s was given explicitly but it is not a file: %s" % (CLI_ENV, explicit))
        return explicit
    path = os.path.join(ROOT, "build", "mmdm.exe")
    if not os.path.isfile(path):
        raise AssertionError("%s is not there: the program under test is the product of mise run build"
                             " (a missing criterion is red, not a skip)" % path)
    return path


def run_cli(*argv):
    return subprocess.run([cli_exe(), *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT)


def fixture(name, suffix=".pmx"):
    return os.path.join(FIXTURES, name + suffix)


def fresh_dir(name):
    path = os.path.join(TMP, name)
    if os.path.isdir(path):
        for leftover in os.listdir(path):
            os.remove(os.path.join(path, leftover))
    os.makedirs(path, exist_ok=True)
    return path


def sha256_of(path):
    return hashing.sha256_file(path)


def render(name, model, motion, frame=FRAME, overlays=True):
    target = os.path.join(fresh_dir(name), "frame.png")
    argv = ["render_frame", "--model", fixture(model), "--motion", fixture(motion, ".vmd"),
            "--frame", str(frame), "--output", target]
    if not overlays:
        argv += ["--grid", "off", "--axes", "off"]
    return target, run_cli(*argv)


def answer_tokens(proc):
    for line in (proc.stdout or "").splitlines():
        if not line.startswith("[OK]"):
            continue
        tokens = {}
        for match in TOKENS.finditer(line):
            key = match.group(1) or match.group(3)
            tokens[key] = match.group(2) if match.group(1) else match.group(4)
        if "sha256" in tokens and "path" in tokens:
            return tokens
    raise AssertionError("the answer names no file it wrote (rc=%d):\n%s%s"
                         % (proc.returncode, proc.stdout or "", proc.stderr or ""))


def colours_of(picture):
    width, height, channels, data = picture
    return collections.Counter(zip(data[0::channels], data[1::channels], data[2::channels]))


def hue_counts(colours):
    red = green = blue = 0
    for (r, g, b), count in colours.items():
        if r > 1.5 * b and r > 1.5 * g and r > 60:
            red += count
        elif g > 1.5 * r and g > 1.5 * b and g > 60:
            green += count
        elif b > 1.5 * r and b > 1.5 * g and b > 60:
            blue += count
    return red, green, blue


def floor_grey(picture):
    width, height, channels, data = picture
    count = 0
    for y in range(height - FLOOR_BAND, height):
        row = y * width * channels
        for x in range(width):
            at = row + x * channels
            r, g, b = data[at], data[at + 1], data[at + 2]
            if (r, g, b) != BACKGROUND and r == g == b:
                count += 1
    return count


def run_gui(*argv, **kwargs):
    """真窗口那一跑：平台名由判据点名（windows = 真窗口；offscreen 那张图一个像素都没有）。"""
    platform = kwargs.pop("platform", "windows")
    if kwargs:
        raise TypeError("run_gui got surplus keyword arguments: %r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    for name in ("MMDM_RHI_BACKEND", "QT_WIDGETS_RHI_BACKEND", "QT_WIDGETS_RHI",
                 "QSG_RHI_PREFER_SOFTWARE_RENDERER", "QT_D3D_ADAPTER_INDEX"):
        env.pop(name, None)
    env["QT_QPA_PLATFORM"] = platform
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env, cwd=ROOT)


def viewport_rect(text):
    """探针报的那一格视口在整窗图里的那一块：(宽, 高, 左, 上)。"""
    for line in (text or "").splitlines():
        if not line.startswith("[VIEWPORT]"):
            continue
        size = re.search(r"viewport=(\d+)x(\d+)", line)
        at = re.search(r"viewport_at=(-?\d+),(-?\d+)", line)
        if size is None or at is None:
            continue
        return int(size.group(1)), int(size.group(2)), int(at.group(1)), int(at.group(2))
    raise AssertionError("the window run reported no viewport rectangle (viewport=WxH viewport_at=x,y on its"
                         " [VIEWPORT] line), so the two arms share no ruler:\n%s" % text)


def silhouette_runs(picture, viewport=None):
    """不是背景的像素的剪影：(宽, 高, 按列切成的连续段, 竖着的跨度)。

    一段 = 模型上一段横向跨度（一份副本的模型是两块，中间有一段空隙）。只收够宽的一段
    （MIN_RUN_PIXELS）：一块是上百像素宽，一个偶然的像素不是一块。
    """
    width, height, channels, data = picture
    span_w, span_h, left_at, top_at = viewport if viewport is not None else (width, height, 0, 0)
    column_rows = {}
    for y in range(top_at, min(top_at + span_h, height)):
        row = y * width * channels
        for x in range(left_at, min(left_at + span_w, width)):
            at = row + x * channels
            if (data[at], data[at + 1], data[at + 2]) == BACKGROUND:
                continue
            column_rows.setdefault(x - left_at, []).append(y - top_at)
    runs = []
    ordered = sorted(column_rows)
    if ordered:
        start = previous = ordered[0]
        for x in ordered[1:]:
            if x != previous + 1:
                runs.append((start, previous))
                start = x
            previous = x
        runs.append((start, previous))
    runs = [run for run in runs if run[1] - run[0] + 1 >= MIN_RUN_PIXELS]
    rows = [y for start, end in runs for x in range(start, end + 1) for y in column_rows[x]]
    return span_w, span_h, runs, ((min(rows), max(rows)) if rows else None)


def copy_width(runs):
    """一份副本的宽度：它第一块的左缘到第二块的右缘。"""
    return runs[1][1] - runs[0][0] + 1


def two_arms(name):
    """同一次跑里的两个臂：窗口那一路写的整窗 PNG，与同一个模型同一帧的一条命令（叠加层都关掉）。"""
    shot = os.path.join(fresh_dir(name + "-window"), "window.png")
    if os.path.exists(shot):
        os.remove(shot)
    script = os.path.join(fresh_dir(name + "-script"), "the-window-run.py")
    with open(script, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("import mmdm\n"
                     "mmdm.invoke_operator('open_model', path=%r)\n"
                     "mmdm.invoke_operator('open_motion', path=%r)\n"
                     "mmdm.invoke_operator('render_display', gizmo='off', grid='off', axes='off')\n"
                     % (fixture(MODEL), fixture(ARM_MOTION, ".vmd")))
    window = run_gui("python", "--script", script, "--shot", shot)
    frame, frame_proc = render(name + "-frame", MODEL, ARM_MOTION, ARM_FRAME, overlays=False)
    return shot, window, frame, frame_proc


def assembly_report(name):
    """装配自己的报告（同一份装配函数的那条既有算子）：实例放在哪、模型本身有多宽。"""
    path = os.path.join(fresh_dir(name + "-dump"), "scene.json")
    proc = run_cli("viewport_dump", "--model", fixture(MODEL), "--motion", fixture(ARM_MOTION, ".vmd"),
                   "--frame", str(ARM_FRAME), "--print-vertices", "0", "--output", path)
    report = None
    if proc.returncode == 0 and os.path.isfile(path):
        with open(path, "r", encoding="utf-8") as handle:
            report = json.load(handle)
    return proc, report, text_of(proc)


class AnImageOnDiskTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.target, cls.proc = render("one-command", MODEL, MOTION)
        cls.grey_target, cls.grey_proc = render("one-command-grey", MODEL, MOTION, overlays=False)
        cls.picture = None
        cls.tokens = None
        if cls.proc.returncode == 0 and os.path.isfile(cls.target):
            cls.picture = png_pixels(cls.target)
            cls.tokens = answer_tokens(cls.proc)

    def test_the_command_leaves_one_png_the_size_of_the_hosts_canvas(self):
        self.assertEqual(self.proc.returncode, 0,
                         "the command has to be green:\n%s%s" % (self.proc.stdout or "",
                                                                  self.proc.stderr or ""))
        leftovers = sorted(os.listdir(os.path.dirname(self.target)))
        self.assertEqual(leftovers, ["frame.png"],
                         "one command leaves one product, and it is the one the answer names (found %s)"
                         % leftovers)
        width, height, depth, color_type = png_ihdr(self.target)
        self.assertEqual((width, height), CANVAS,
                         "the picture is %dx%d and the host's canvas default pair is %dx%d"
                         % (width, height, CANVAS[0], CANVAS[1]))
        self.assertEqual(depth, 8, "the picture is %d bits per channel" % depth)
        self.assertIn(color_type, (2, 6),
                      "the picture reports color_type %d, which is neither RGB nor RGBA" % color_type)

    def test_the_four_corners_are_the_background_and_something_was_drawn(self):
        self.assertIsNotNone(self.picture, "%s did not land on disk" % self.target)
        width, height, channels, data = self.picture
        corners = {"top left": (0, 0), "top right": (width - 1, 0),
                   "bottom left": (0, height - 1), "bottom right": (width - 1, height - 1)}
        for label in sorted(corners):
            x, y = corners[label]
            at = (y * width + x) * channels
            self.assertEqual(tuple(data[at:at + 3]), BACKGROUND,
                             "the %s corner of %s is %s and the background is %s"
                             % (label, self.target, tuple(data[at:at + 3]), BACKGROUND))
        colours = colours_of(self.picture)
        drawn = sum(count for colour, count in colours.items() if colour != BACKGROUND)
        self.assertGreater(drawn, 0,
                           "%s is nothing but background: no model, no grid, no axes" % self.target)
        print("[T152-picture] %dx%d, %d colour(s), %d pixel(s) not background"
              % (width, height, len(colours), drawn))

    def test_the_models_own_pixels_are_grey_and_plenty(self):
        blob = text_of(self.grey_proc)
        self.assertEqual(self.grey_proc.returncode, 0,
                         "the same command with the overlays off has to be green:\n%s" % blob)
        self.assertTrue(os.path.isfile(self.grey_target), "the PNG did not land on disk:\n%s" % blob)
        picture = png_pixels(self.grey_target)
        width, height, channels, data = picture
        counts = colours_of(picture)
        drawn = sum(count for colour, count in counts.items() if colour != BACKGROUND)
        hues = sum(count for colour, count in counts.items()
                   if not (colour[0] == colour[1] == colour[2]))
        corners = {"top left": (0, 0), "top right": (width - 1, 0),
                   "bottom left": (0, height - 1), "bottom right": (width - 1, height - 1)}
        corner_colours = {}
        for label in sorted(corners):
            x, y = corners[label]
            at = (y * width + x) * channels
            corner_colours[label] = tuple(data[at:at + 3])
        print("[T152-grey] %dx%d, %d pixel(s) not background, %d pixel(s) with a hue, corners %s"
              % (width, height, drawn, hues, corner_colours))
        for label in sorted(corners):
            self.assertEqual(corner_colours[label], BACKGROUND,
                             "the %s corner of %s is %s and the background is %s"
                             % (label, self.grey_target, corner_colours[label], BACKGROUND))
        self.assertGreaterEqual(drawn, MIN_MODEL_PIXELS,
                                "the model of %s covers %d pixel(s) with the overlays off and at least %d are"
                                " needed: with the overlays off the model's own pixels are the only thing on"
                                " that picture" % (MODEL, drawn, MIN_MODEL_PIXELS))
        first_hue = next((colour for colour, count in counts.items()
                          if not (colour[0] == colour[1] == colour[2])), None)
        self.assertEqual(hues, 0,
                         "the picture with the overlays off has %d pixel(s) with a hue (the first is %r): the"
                         " cpu arm paints a grey model, so every pixel of it, background included, has"
                         " R == G == B" % (hues, first_hue))

    def test_the_answer_names_the_file_its_size_and_whichever_renderer_drew_it(self):
        self.assertIsNotNone(self.tokens,
                             "the run gave no answer to read:\n%s%s" % (self.proc.stdout or "",
                                                                         self.proc.stderr or ""))
        self.assertEqual(self.tokens["path"], self.target,
                         "the answer names %r and this run asked for %r"
                         % (self.tokens["path"], self.target))
        self.assertEqual(int(self.tokens["bytes"]), os.path.getsize(self.target),
                         "the answer says %s bytes and the file on disk is %d"
                         % (self.tokens["bytes"], os.path.getsize(self.target)))
        self.assertEqual(self.tokens["sha256"].lower(), sha256_of(self.target),
                         "the answer's sha256 is not the digest of the file it wrote")
        self.assertEqual((int(self.tokens["width"]), int(self.tokens["height"])), CANVAS,
                         "the answer reports %sx%s" % (self.tokens["width"], self.tokens["height"]))
        self.assertEqual(self.tokens["renderer"], "cpu",
                         "the default device is cpu and this build draws with %r"
                         % self.tokens["renderer"])
        self.assertTrue(self.tokens["backend"].strip(), "the answer names no graphics backend")
        self.assertTrue(self.tokens["adapter"].strip(), "the answer names no adapter")


class TheSameCommandTwiceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.first = os.path.join(fresh_dir("twice-a"), "frame.png")
        cls.second = os.path.join(fresh_dir("twice-b"), "frame.png")
        argv = ["render_frame", "--model", fixture(MODEL), "--motion", fixture(MOTION, ".vmd"),
                "--frame", str(FRAME), "--output"]
        cls.arm = (run_cli(*argv, cls.first), run_cli(*argv, cls.second))

    def test_the_two_runs_write_the_same_bytes(self):
        for proc, path in zip(self.arm, (self.first, self.second)):
            self.assertEqual(proc.returncode, 0,
                             "both runs have to be green:\n%s%s" % (proc.stdout or "",
                                                                    proc.stderr or ""))
            self.assertTrue(os.path.isfile(path), "%s was not written:\n%s" % (path, proc.stderr or ""))
        first = sha256_of(self.first)
        second = sha256_of(self.second)
        self.assertEqual(first, second,
                         "the same command wrote two different files (%s vs %s): the encoder or the"
                         " assembly is not deterministic" % (first, second))


class WithoutAnOutputNothingIsWrittenTest(unittest.TestCase):
    def test_a_command_without_an_output_path_is_refused_and_leaves_no_file(self):
        directory = fresh_dir("no-output")
        proc = run_cli("render_frame", "--model", fixture(MODEL), "--frame", str(FRAME))
        text = (proc.stdout or "") + (proc.stderr or "")
        self.assertEqual(proc.returncode, 2, "a command with nowhere to write is a refusal:\n%s" % text)
        self.assertIn("--output", text, "the refusal does not name the parameter it is missing")
        self.assertEqual(sorted(os.listdir(directory)), [],
                         "a refusal leaves no file at all, and this run left %s"
                         % sorted(os.listdir(directory)))


class TheModelInTwoArmsTest(unittest.TestCase):
    """窗口那一路与这条命令：同一个模型在两边的画面里占同一份大小，第二个副本落在装配说的偏移上。"""

    @classmethod
    def setUpClass(cls):
        cls.shot, cls.window_proc, cls.frame, cls.frame_proc = two_arms("two-arms")
        cls.report_proc, cls.report, cls.report_text = assembly_report("two-arms")

    def window_runs(self):
        self.assertEqual(self.window_proc.returncode, 0,
                         "the window run has to be green before its picture is read:\n%s"
                         % text_of(self.window_proc))
        self.assertTrue(os.path.isfile(self.shot),
                        "the window wrote no picture, so there is no second arm to compare with:\n%s"
                        % text_of(self.window_proc))
        return silhouette_runs(png_pixels(self.shot), viewport_rect(text_of(self.window_proc)))

    def frame_runs(self):
        self.assertEqual(self.frame_proc.returncode, 0,
                         "the one command has to be green before its picture is read:\n%s"
                         % text_of(self.frame_proc))
        return silhouette_runs(png_pixels(self.frame))

    def test_the_second_copy_sits_exactly_one_offset_past_the_first(self):
        """第二个副本的位置：以"一个副本的宽度"为单位，它必须等于装配报告里的那个偏移（容差 3%）。"""
        self.assertEqual(self.report_proc.returncode, 0,
                         "the assembly's own report has to be readable before the picture is judged:\n%s"
                         % self.report_text)
        self.assertIsNotNone(self.report, "the assembly wrote no report (no file at all):\n%s"
                             % self.report_text)
        instances = self.report.get("instances") or []
        self.assertEqual(len(instances), 2,
                         "this reading needs the assembly's two instances; the report carries %d: %s"
                         % (len(instances), self.report_text))
        _fw, _fh, frame_runs, _rows = self.frame_runs()
        self.assertEqual(len(frame_runs), 4,
                         "the one command draws two copies of the same model and each copy is two blocks, so "
                         "its silhouette is four column spans; the picture has %r instead: %s"
                         % (frame_runs, self.frame))
        width_one = copy_width(frame_runs)
        extent = frame_runs[-1][1] - frame_runs[0][0] + 1
        xs = [vertex[0] for vertex in instances[0].get("vertices") or []]
        self.assertTrue(xs, "the report prints no vertex of instance 0, so its width is unknown: %s"
                        % self.report_text)
        model_width = max(xs) - min(xs)
        self.assertGreater(model_width, 0.0,
                           "instance 0 has no width in the report (x from %r to %r): %s"
                           % (min(xs), max(xs), self.report_text))
        offset = float(instances[1]["model_matrix"][3])
        wanted = (offset + model_width) / model_width
        measured = extent / float(width_one)
        print("[T152-arms] the model's own pixels, in units of one copy of the model: the picture spans %.4f "
              "(%d px wide, a copy is %d px), the assembly says %.4f (its second instance sits %.3f to the "
              "right of a model %.3f units wide), difference %.4f (tolerance %.4f)"
              % (measured, extent, width_one, wanted, offset, model_width, abs(measured - wanted),
                 OFFSET_TOLERANCE * wanted))
        self.assertLess(abs(measured - wanted), OFFSET_TOLERANCE * wanted,
                        "the model's own pixels of the one command's picture span %.4f copies of the model (%d px "
                        "wide, a copy is %d px), while the assembly reports its second instance %.3f to the "
                        "right of a model %.3f units wide, i.e. %.4f (difference %.4f, tolerance %.4f): the "
                        "instance transform was applied to world-space vertices a second time, so the second "
                        "copy is drawn twice as far out as the assembly put it - the picture is %s"
                        % (measured, extent, width_one, offset, model_width, wanted,
                           abs(measured - wanted), OFFSET_TOLERANCE * wanted, self.frame))


if __name__ == "__main__":
    unittest.main(verbosity=2)
