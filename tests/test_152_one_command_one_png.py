#!/usr/bin/env python3
"""一条命令出一张 PNG：退出码、答案里那几格读数、以及盘上那张图的像素。

判的是 render_frame 的无头那一路（模型、动作、帧号、输出路径进，一张图出）：尺寸是宿主那一对画布像素
的缺省值、四个角是中灰、同一份命令两趟逐字节相同、没有输出路径是一次拒绝且一个文件都不留、网格与
坐标轴开在缺省上（三根轴的颜色各自在图上出现）。不判措辞，不与存盘基线比像素，也不判 gpu 那一侧
（这一版的二进制里没有它）。
"""
import collections
import hashlib
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_28_gui_screenshot import png_ihdr, png_pixels  # noqa: E402

import tmp_root  # noqa: E402

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
TMP = tmp_root.tmp_dir("t150-one-command-one-png")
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

# 两块材质各是一个填满的方块，坐标轴是一像素宽的线：这个下界把两者分得开。
MIN_MATERIAL_PIXELS = 5000
# 一根轴在这个尺寸的画面里是几十个像素；一个偶然的像素不是一条线。
MIN_AXIS_PIXELS = 16
# 网格铺在画面下方那片地上（那一带没有模型），那里的灰色像素是网格真的画了的读数。
FLOOR_BAND = 200
MIN_GRID_PIXELS = 1000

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
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def render(name, model, motion, frame=FRAME):
    target = os.path.join(fresh_dir(name), "frame.png")
    argv = ["render_frame", "--model", fixture(model), "--motion", fixture(motion, ".vmd"),
            "--frame", str(frame), "--output", target]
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


class AnImageOnDiskTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.target, cls.proc = render("one-command", MODEL, MOTION)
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
        red, green, blue = hue_counts(colours)
        self.assertGreaterEqual(red, MIN_MATERIAL_PIXELS,
                                "the warm material of %s covers %d pixel(s): the model's own colour is"
                                " not in the picture" % (MODEL, red))
        self.assertGreaterEqual(blue, MIN_MATERIAL_PIXELS,
                                "the cool material of %s covers %d pixel(s): the model's own colour is"
                                " not in the picture" % (MODEL, blue))
        print("[T152-picture] %dx%d, %d colour(s), %d pixel(s) not background, warm=%d cool=%d"
              % (width, height, len(colours), drawn, red, blue))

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

    def test_the_two_files_are_the_same_complete_picture(self):
        left = png_pixels(self.first)
        right = png_pixels(self.second)
        self.assertEqual(left[:2], CANVAS, "the first file decodes to %dx%d" % left[:2])
        self.assertEqual(left, right,
                         "the two runs decoded to different pixels, so byte equality would be buying"
                         " determinism of nothing")
        self.assertGreater(len(left[3]), 0, "the two files carry no pixel at all")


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

    def test_an_empty_output_path_is_refused_too(self):
        directory = fresh_dir("empty-output")
        proc = run_cli("render_frame", "--model", fixture(MODEL), "--frame", str(FRAME), "--output", "")
        self.assertEqual(proc.returncode, 2,
                         "an empty --output writes nothing, so it is a refusal:\n%s%s"
                         % (proc.stdout or "", proc.stderr or ""))
        self.assertEqual(sorted(os.listdir(directory)), [],
                         "a refusal leaves no file at all, and this run left %s"
                         % sorted(os.listdir(directory)))


class TheGridAndTheAxesAreDrawnTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.target, cls.proc = render("overlays", OVERLAY_MODEL, OVERLAY_MOTION)
        cls.picture = None
        if cls.proc.returncode == 0 and os.path.isfile(cls.target):
            cls.picture = png_pixels(cls.target)

    def test_the_three_axes_carry_red_green_and_blue_into_the_picture(self):
        self.assertEqual(self.proc.returncode, 0,
                         "the run has to be green:\n%s%s" % (self.proc.stdout or "",
                                                              self.proc.stderr or ""))
        self.assertIsNotNone(self.picture, "%s did not land on disk" % self.target)
        red, green, blue = hue_counts(colours_of(self.picture))
        print("[T152-overlays] red-dominant=%d green-dominant=%d blue-dominant=%d"
              % (red, green, blue))
        for label, count in (("red (x)", red), ("green (y)", green), ("blue (z)", blue)):
            self.assertGreaterEqual(count, MIN_AXIS_PIXELS,
                                    "the %s axis reaches the picture with %d pixel(s): the three world"
                                    " axes are the display's own default, so all three have to be"
                                    " there (the model of %s has a grey material, so no material"
                                    " colour can stand in for an axis)"
                                    % (label, count, OVERLAY_MODEL))

    def test_the_grid_paints_the_floor_below_the_model(self):
        self.assertEqual(self.proc.returncode, 0,
                         "the run has to be green:\n%s%s" % (self.proc.stdout or "",
                                                              self.proc.stderr or ""))
        self.assertIsNotNone(self.picture, "%s did not land on disk" % self.target)
        grey = floor_grey(self.picture)
        print("[T152-overlays] grey pixel(s) in the bottom %d rows: %d" % (FLOOR_BAND, grey))
        self.assertGreaterEqual(grey, MIN_GRID_PIXELS,
                                "the bottom %d rows hold %d grey pixel(s): the grid is the only thing"
                                " that paints grey there, and it is on by default"
                                % (FLOOR_BAND, grey))


if __name__ == "__main__":
    unittest.main(verbosity=2)
