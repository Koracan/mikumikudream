#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程（七次：三臂读网格与坐标轴，三臂读手柄，一臂读"窗口与一条命令
#   落在同一块地方"），所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""窗口里的网格、坐标轴与手柄跟着会话那三个开关走，并且落在该落的地方。

判的是真窗口整窗成图（python --shot）里的像素：探针的 [VIEWPORT] 行把视口那一片在整窗图里的
大小与位置报出来，判据只读视口那一片（面板与状态栏的像素不进任何一条读数）。每一条都是同一次跑内
两臂之差——同一个开关一开一关，或者窗口那一份对同一次跑里一条命令那一份——不与任何存盘基线比。

一、网格：全开那一臂视口里"比背景亮的中性灰"远多于 grid=off 那一臂；而 axes=off 那一臂灰格还在
    （只有被测的那一个开关动了）。对照臂的事实在同一个判定函数里：红绿蓝三色在 grid=off 那一臂仍在。
二、坐标轴：全开那一臂红绿蓝三色都有像样的条数，axes=off 那一臂三色一起没有；grid=off 那一臂三色
    仍在。这一份样机的材质是灰的，所以带彩的像素只可能来自坐标轴。
三、手柄：选中骨头那一臂里，三色像素全部落在【PIXEL-OF】那颗骨骼像素周围（起点在容差之内、最远不
    超过手柄自己的定长加容差）；gizmo=off 那一臂那一片一个三色像素都没有。
四、同一块地方：同一帧、三个叠加层开关都关掉时，窗口那一份与一条命令那一份把模型画在同一处——
    模型自己那一片（不是背景的像素）的上缘、左缘、下缘与高（都相对各自画面的中心、除以各自的
    画面高）相差在 2% 以内。逐点相等在这儿不能判（两臂的点阵规则不同），判的是位置；cpu 那一份
    画的是灰模，所以尺子是剪影，不是材质色。
五、反证：把坏读数（灰格没掉、三色没掉、手柄跑到别处、两臂落在两个半张）喂进同一个判定函数，
    它们必须红并点名。

射程：这条绿说的是"窗口那一份按会话那三个开关画网格、坐标轴与手柄，手柄落在选中骨头的像素上，
窗口与无头那一份把同一帧放在同一块地方"。它不判逐点相等、不判窗口里网格被模型挡住的那几条线
（深度缓冲没有一条只靠窗口像素就稳定取到的读数）、不判渲染耗时，也不判无头那一份画不画手柄
（无头那一帧没有鼠标，手柄只在窗口里存在，这是明写下来的不对称）。
削过（票 11）：原来还有一整类反证（把假读数喂进 grid_problems / axes_problems / handle_problems，并钉住它们的问题句子）与一条把窗口几何钉死成 1280x800 的判据（布局假设，不是产品行为；绝对像素由产品自报的 [VIEWPORT] 那几格给出）。反证由票面的注入表承担。重新立：某件事实答不出「什么改动是对的而它仍然绿」。
"""
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_port_support import window_environment  # noqa: E402
from test_13_gui_shell import text_of  # noqa: E402
from test_152_one_command_one_png import fixture, gui_environment, png_pixels, run_cli  # noqa: E402

from test_70_atomic_bake_products import one_call, script_path, script_source  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t156-window-overlays")

# 材质是灰的那一份：图上带彩的像素只可能来自坐标轴与手柄。
GREY_MODEL = "single-joint-pendulum"
# 两块材质各是一个填满的方块的那一份：模型自己那一片像素读得出来（同一份样机，test_152 也读它）。
BLOCK_MODEL = "two-material-faces"

BACKGROUND = (63, 63, 63)

# 网格：那张画面里是十几万个像素，关掉之后剩下的只有模型自己那几十个灰像素。
MIN_GRID_PIXELS = 5000
MAX_GREY_WITHOUT_THE_GRID = 1000
# 一根轴是几十到几百个像素；一个偶然的像素不是一条线。
MIN_AXIS_PIXELS = 100
MAX_STRAY_HUES = 8
# 手柄：三个轴向手柄各是一段定长的线加一个端点方块，落在骨骼像素周围百来个像素上。
MIN_HANDLE_PIXELS = 100
HANDLE_LENGTH = 90.0  # 定长，会话那一份候选的 kGizmoHandlePixels
HANDLE_TOLERANCE = 8.0  # 命中容差，同一处的 kGizmoHitTolerancePixels
HANDLE_REACH = HANDLE_LENGTH + HANDLE_TOLERANCE
HANDLE_NEAR = HANDLE_TOLERANCE  # 手柄的起点就在骨骼像素上：这么近才算它
MIN_HANDLE_REACH = 0.8 * HANDLE_LENGTH
# 两臂的位置：相对各自画面的中心、除以各自画面的高，容差 2%（今天量到的差是 0.14%）。
SAME_PLACE_TOLERANCE = 0.02


def shot_path(name):
    os.makedirs(TMP, exist_ok=True)
    return os.path.join(TMP, name)


def run_python_entry(name, calls):
    """一次真窗口的那一跑：一条脚本跑完之后写一张整窗 PNG，返回 (那一跑, 图路径)。"""
    environment = gui_environment()
    #  这扇窗的几何跟着界面语言走（中文 1280x800、英文 1345x800），而这一族判的是绝对像素：语言由调用者的
    #  shell 决定时，结论就取决于你从哪个终端跑的。用同一张写下来的表把语言与 locale 钉住。
    env = window_environment()
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    for variable in ("MMDM_RHI_BACKEND", "QT_WIDGETS_RHI_BACKEND", "QT_WIDGETS_RHI",
                     "QSG_RHI_PREFER_SOFTWARE_RENDERER", "QT_D3D_ADAPTER_INDEX"):
        env.pop(variable, None)
    env["QT_QPA_PLATFORM"] = "windows"
    target = shot_path(name + ".png")
    if os.path.isfile(target):
        os.remove(target)
    argv = [environment.exe, "python", "--script", script_path(script_source(calls)),
            "--shot", target]
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=env, cwd=ROOT)
    return proc, target


def opened(model, motion, frame, tail=()):
    """打开模型与动作、站到那一帧，后面接这一臂自己的那几条调用。"""
    calls = [one_call("open_model", path=fixture(model)),
             one_call("open_motion", path=fixture(motion, ".vmd")),
             one_call("set_frame", frame=frame)]
    return tuple(calls) + tuple(tail)


def viewport_of(text):
    """探针 [VIEWPORT] 那一行：视口在整窗图里的那一块 (宽, 高, 左, 上)。"""
    for line in reversed((text or "").splitlines()):
        if not line.startswith("[VIEWPORT]"):
            continue
        size = re.search(r"viewport=(\d+)x(\d+)", line)
        at = re.search(r"viewport_at=(-?\d+),(-?\d+)", line)
        if size is None or at is None:
            continue
        return (int(size.group(1)), int(size.group(2)), int(at.group(1)), int(at.group(2)))
    raise AssertionError("the window run reported no viewport rectangle (viewport=WxH viewport_at=x,y on"
                         " its [VIEWPORT] line), so the picture cannot be read where the viewport is:\n%s"
                         % (text or ""))


def bone_pixel_of(text):
    """探针 [PIXEL-OF] 那一格的骨骼像素：(x, y)，视口自己那套坐标。"""
    for line in reversed((text or "").splitlines()):
        if not line.startswith("[PIXEL-OF]"):
            continue
        match = re.search(r"pixel=\(([-0-9.eE+]+),([-0-9.eE+]+)\)", line)
        if match is not None and " ok=1 " in line:
            return (float(match.group(1)), float(match.group(2)))
    raise AssertionError("the window run printed no [PIXEL-OF] line with ok=1, so the pixel the handle"
                         " has to sit on is unknown:\n%s" % (text or ""))


def pixels_in(picture, viewport):
    """视口那一片的像素，坐标是视口自己的 (x, y)。"""
    width, height, channels, data = picture
    span_w, span_h, left, top = viewport
    for y in range(top, top + span_h):
        if y < 0 or y >= height:
            continue
        row = y * width * channels
        for x in range(left, left + span_w):
            if x < 0 or x >= width:
                continue
            at = row + x * channels
            yield x - left, y - top, (data[at], data[at + 1], data[at + 2])


def hues_of(picture, viewport):
    """视口那一片：比背景亮的中性灰、红、绿、蓝各有多少像素。"""
    counts = {"grey": 0, "red": 0, "green": 0, "blue": 0}
    for _x, _y, colour in pixels_in(picture, viewport):
        if colour == BACKGROUND:
            continue
        red, green, blue = colour
        if red == green == blue:
            counts["grey"] += 1
        elif red > 1.5 * blue and red > 1.5 * green and red > 60:
            counts["red"] += 1
        elif green > 1.5 * red and green > 1.5 * blue and green > 60:
            counts["green"] += 1
        elif blue > 1.5 * red and blue > 1.5 * green and blue > 60:
            counts["blue"] += 1
    return counts


def hue_pixels(picture, viewport):
    """视口那一片里带彩（红绿蓝任一占优）的像素的位置。"""
    for x, y, colour in pixels_in(picture, viewport):
        red, green, blue = colour
        if max(colour) <= 60:
            continue
        if red > 1.5 * blue and red > 1.5 * green:
            yield x, y
        elif green > 1.5 * red and green > 1.5 * blue:
            yield x, y
        elif blue > 1.5 * red and blue > 1.5 * green:
            yield x, y


def handles_near(picture, viewport, pixel, reach=HANDLE_REACH):
    """只看那颗骨骼像素周围一段定长之内的三色像素：(最近, 最远, 条数)。

    手柄画在那儿，别的带彩像素（材质、坐标轴）都在那一段之外：这一段就是"手柄在不在、在得对不对"。
    """
    near = None
    far = None
    count = 0
    for x, y in hue_pixels(picture, viewport):
        distance = ((x - pixel[0]) ** 2 + (y - pixel[1]) ** 2) ** 0.5
        if distance > reach:
            continue
        count += 1
        near = distance if near is None else min(near, distance)
        far = distance if far is None else max(far, distance)
    return near, far, count


def drawing_box(picture, viewport):
    """模型那一片（不是背景的像素）的外框；一片都没有时是 None。"""
    span_w, span_h, _left, _top = viewport
    left = right = top = bottom = None
    for x, y, colour in pixels_in(picture, viewport):
        if colour == BACKGROUND:
            continue
        left = x if left is None else min(left, x)
        right = x if right is None else max(right, x)
        top = y if top is None else min(top, y)
        bottom = y if bottom is None else max(bottom, y)
    if left is None:
        return None
    return {"left": (left - span_w / 2.0) / span_h,
            "top": (top - span_h / 2.0) / span_h,
            "bottom": (bottom - span_h / 2.0) / span_h,
            "tall": (bottom - top + 1) / span_h}


def grid_problems(label, with_grid, without_grid):
    """网格：开的那一臂有灰格，关的那一臂没有。"""
    if with_grid["grey"] < MIN_GRID_PIXELS:
        return ["%s: the arm with the grid on has %d grey pixel(s) in the viewport and a grid lays down"
                " thousands of them (the floor is %d)" % (label, with_grid["grey"], MIN_GRID_PIXELS)]
    if without_grid["grey"] > MAX_GREY_WITHOUT_THE_GRID:
        return ["%s: turning the grid off left %d grey pixel(s) in the viewport (the ceiling is %d): the"
                " grey grid is still in the picture, so that switch did not reach the window"
                % (label, without_grid["grey"], MAX_GREY_WITHOUT_THE_GRID)]
    return []


def axes_problems(label, with_axes, without_axes):
    """坐标轴：开的那一臂三色都在，关的那一臂三色一起没有。"""
    problems = []
    for colour in ("red", "green", "blue"):
        if with_axes[colour] < MIN_AXIS_PIXELS:
            problems.append("%s: the %s axis has %d pixel(s) with the axes on and an axis is at least %d"
                            % (label, colour, with_axes[colour], MIN_AXIS_PIXELS))
        if without_axes[colour] > MAX_STRAY_HUES:
            problems.append("%s: turning the axes off left %d %s pixel(s) (a stray pixel is at most %d):"
                            " that axis is still in the picture" % (label, without_axes[colour], colour,
                                                                   MAX_STRAY_HUES))
    return problems


def untouched_problems(label, counts, what):
    """对照臂：另一个开关没动的那一件事还在（只有被测的那一个开关动了）。"""
    if what == "grid":
        if counts["grey"] < MIN_GRID_PIXELS:
            return ["%s: this arm flipped another switch and the grid has %d grey pixel(s) left (expected at"
                    " least %d): the two switches are not independent readings"
                    % (label, counts["grey"], MIN_GRID_PIXELS)]
        return []
    problems = []
    for colour in ("red", "green", "blue"):
        if counts[colour] < MIN_AXIS_PIXELS:
            problems.append("%s: this arm flipped another switch and the %s axis has %d pixel(s) left"
                            " (expected at least %d)" % (label, colour, counts[colour], MIN_AXIS_PIXELS))
    return problems


def handle_problems(label, with_handle, without_handle):
    """手柄：开的那一臂从骨骼像素起、到自己那一段定长为止都在；关的那一臂那一段里一个都没有。"""
    problems = []
    near_distance, far_distance, count = with_handle
    if count < MIN_HANDLE_PIXELS:
        problems.append("%s: the arm with the handles on has %d coloured pixel(s) within %.0f pixels of the"
                        " selected bone's pixel and a translate handle is at least %d"
                        % (label, count, HANDLE_REACH, MIN_HANDLE_PIXELS))
    elif near_distance is None or near_distance > HANDLE_NEAR:
        problems.append("%s: the nearest coloured pixel is %s away from the selected bone's pixel and the"
                        " handle starts there (allowed: within %.0f pixels)"
                        % (label, "nowhere" if near_distance is None else "%.1f pixels" % near_distance,
                           HANDLE_NEAR))
    elif far_distance < MIN_HANDLE_REACH:
        problems.append("%s: the handles reach only %.1f pixels from the selected bone's pixel while one"
                        " handle's own length is %.0f pixels: what was drawn is not that handle"
                        % (label, far_distance, HANDLE_LENGTH))
    off_near, off_far, off_count = without_handle
    if off_count > MAX_STRAY_HUES:
        problems.append("%s: turning the handles off left %d coloured pixel(s) within %.0f pixels of that"
                        " pixel (a stray pixel is at most %d; the farthest is %s): the handle is still in the"
                        " picture"
                        % (label, off_count, HANDLE_REACH, MAX_STRAY_HUES,
                           "nowhere" if off_far is None else "%.1f pixels" % off_far))
    return problems


def same_place_problems(label, window, headless, tolerance=SAME_PLACE_TOLERANCE):
    """窗口那一份与无头那一份把同一帧画在同一块地方（位置，不判逐点相等）。"""
    if window is None or headless is None:
        return ["%s: one of the two arms drew nothing but the background (%s / %s), so where they drew"
                " cannot be compared" % (label, "window: empty" if window is None else "window: drawn",
                                         "headless: empty" if headless is None else "headless: drawn")]
    problems = []
    for edge in ("left", "top", "bottom", "tall"):
        apart = abs(window[edge] - headless[edge])
        if apart > tolerance:
            problems.append("%s: the %s of what was drawn, in units of the frame height, is %.4f in the"
                            " window and %.4f in the headless arm (%.4f apart, allowed %.2f): the same frame"
                            " lands in a different place on the two paths"
                            % (label, edge, window[edge], headless[edge], apart, tolerance))
    return problems


class TheGridAndTheAxesFollowTheSwitchesTest(unittest.TestCase):
    """一、二、全开的窗口、grid=off 的窗口、axes=off 的窗口：三臂互为对照。"""

    @classmethod
    def setUpClass(cls):
        cls.arms = {}
        for name, tail in (("all-on", ()),
                           ("grid-off", (one_call("render_display", grid="off"),)),
                           ("axes-off", (one_call("render_display", axes="off"),))):
            proc, target = run_python_entry(name, opened(GREY_MODEL, GREY_MODEL, 5, tail))
            cls.arms[name] = {"proc": proc, "target": target, "counts": None, "viewport": None}
            if proc.returncode == 0 and os.path.isfile(target):
                viewport = viewport_of(text_of(proc))
                cls.arms[name]["viewport"] = viewport
                cls.arms[name]["counts"] = hues_of(png_pixels(target), viewport)

    def counts(self, name):
        arm = self.arms[name]
        self.assertEqual(arm["proc"].returncode, 0,
                         "the %s arm of the window run has to be green before its picture is read:\n%s"
                         % (name, text_of(arm["proc"])))
        self.assertTrue(os.path.isfile(arm["target"]), "the %s arm wrote no picture:\n%s"
                        % (name, text_of(arm["proc"])))
        self.assertIsNotNone(arm["counts"], "the %s arm's picture could not be read" % name)
        return arm["counts"]

    def test_the_grid_is_drawn_and_the_grid_switch_takes_it_out(self):
        with_grid = self.counts("all-on")
        without_grid = self.counts("grid-off")
        print("[T156-grid] grey pixels in the viewport: all on %d, grid=off %d"
              % (with_grid["grey"], without_grid["grey"]))
        problems = grid_problems("the window run", with_grid, without_grid)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_axes_are_drawn_and_the_axes_switch_takes_them_out(self):
        with_axes = self.counts("all-on")
        without_axes = self.counts("axes-off")
        print("[T156-axes] red / green / blue pixels: all on %d / %d / %d, axes=off %d / %d / %d"
              % (with_axes["red"], with_axes["green"], with_axes["blue"],
                 without_axes["red"], without_axes["green"], without_axes["blue"]))
        problems = axes_problems("the window run", with_axes, without_axes)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_each_switch_moved_only_what_it_names(self):
        grid_off = self.counts("grid-off")
        axes_off = self.counts("axes-off")
        print("[T156-cross] the axis colours with the grid off: red %d / green %d / blue %d; the grey grid"
              " with the axes off: %d"
              % (grid_off["red"], grid_off["green"], grid_off["blue"], axes_off["grey"]))
        problems = untouched_problems("the grid=off arm", grid_off, "axes")
        problems += untouched_problems("the axes=off arm", axes_off, "grid")
        self.assertEqual(problems, [], "\n".join(problems))


class TheHandleSitsOnTheSelectedBonesPixelTest(unittest.TestCase):
    """三、选中骨头那几臂有手柄，同一串调用的另一臂没有（gizmo=off）。"""

    #: 旋转那一臂只在一处与前两臂不同：窗口的 G / R 键起的是**旋转**那一把模态拖拽（画出来的手柄跟着那一次
    #: 拖拽走），接着**一拍真指针事件**把这次拖拽按住不放——与其余两臂一样，那一次拖拽在成图时仍在进行中。
    ROTATE_TURNS_THE_HANDLE = (one_call("viewport_key", key="r"),
                               one_call("gizmo_mouse", phase="move", x=352, y=588))

    @classmethod
    def setUpClass(cls):
        translate = [one_call("select_bone", index=0), one_call("pixel_of", bone=0),
                     one_call("render_display", grid="off", axes="off")]
        rotate = [translate[0], *cls.ROTATE_TURNS_THE_HANDLE, translate[1], translate[2]]
        cls.arms = {}
        for name, calls in (("handles-on", opened(BLOCK_MODEL, BLOCK_MODEL, 0, translate)),
                            ("handles-rotate", opened(BLOCK_MODEL, BLOCK_MODEL, 0, rotate)),
                            ("handles-off",
                             opened(BLOCK_MODEL, BLOCK_MODEL, 0,
                                    translate + [one_call("render_display", grid="off", axes="off", gizmo="off")]))):
            proc, target = run_python_entry(name, calls)
            cls.arms[name] = {"proc": proc, "target": target}
        cls.readings = {}
        for name, arm in cls.arms.items():
            if arm["proc"].returncode != 0 or not os.path.isfile(arm["target"]):
                continue
            viewport = viewport_of(text_of(arm["proc"]))
            pixel = bone_pixel_of(text_of(arm["proc"]))
            arm["pixel"] = pixel
            cls.readings[name] = handles_near(png_pixels(arm["target"]), viewport, pixel)

    def test_the_handle_lands_on_the_selected_bones_pixel(self):
        for name in ("handles-on", "handles-rotate", "handles-off"):
            arm = self.arms[name]
            self.assertEqual(arm["proc"].returncode, 0,
                             "the %s arm of the window run has to be green before its picture is read:\n%s"
                             % (name, text_of(arm["proc"])))
            self.assertIn(name, self.readings, "the %s arm wrote no readable picture:\n%s"
                          % (name, text_of(arm["proc"])))
        print("[T156-handles] near / far / count: translate %s, rotate %s, handles off %s"
              % (self.readings["handles-on"], self.readings["handles-rotate"],
                 self.readings["handles-off"]))
        print("[T156-handles] the selected bone's pixel: %s" % (self.arms["handles-on"].get("pixel"),))
        problems = handle_problems("the window run, translate", self.readings["handles-on"],
                                   self.readings["handles-off"])
        problems += handle_problems("the window run, rotate", self.readings["handles-rotate"],
                                    self.readings["handles-off"])
        self.assertEqual(problems, [], "\n".join(problems))


class TheWindowAndTheHeadlessArmDrawItInTheSamePlaceTest(unittest.TestCase):
    """四、同一帧、三个叠加层开关都关掉：窗口那一份与一条命令那一份把模型画在同一处。"""

    @classmethod
    def setUpClass(cls):
        proc, target = run_python_entry("same-place",
                                        opened(BLOCK_MODEL, BLOCK_MODEL, 0,
                                               (one_call("render_display", gizmo="off", grid="off", axes="off"),)))
        cls.window = {"proc": proc, "target": target}
        cls.headless_picture = os.path.join(TMP, "same-place-headless.png")
        cls.headless_proc = run_cli("render_frame", "--model", fixture(BLOCK_MODEL), "--motion",
                                    fixture(BLOCK_MODEL, ".vmd"), "--frame", "0", "--gizmo", "off",
                                    "--grid", "off", "--axes", "off", "--output",
                                    cls.headless_picture)

    def read_arms(self):
        window = self.window
        self.assertEqual(window["proc"].returncode, 0,
                         "the window arm has to be green before its picture is read:\n%s"
                         % text_of(window["proc"]))
        self.assertEqual(self.headless_proc.returncode, 0,
                         "the one command has to be green before its picture is read:%s%s"
                         % (self.headless_proc.stdout or "", self.headless_proc.stderr or ""))
        viewport = viewport_of(text_of(window["proc"]))
        window_box = drawing_box(png_pixels(window["target"]), viewport)
        picture = png_pixels(self.headless_picture)
        headless_box = drawing_box(picture, (picture[0], picture[1], 0, 0))
        return window_box, headless_box

    def test_the_same_frame_lands_in_the_same_place_on_both_paths(self):
        window_box, headless_box = self.read_arms()
        print("[T156-same-place] window %s" % (window_box,))
        print("[T156-same-place] headless %s" % (headless_box,))
        problems = same_place_problems("the window and the one command", window_box, headless_box)
        self.assertEqual(problems, [], "\n".join(problems))


class TheCriteriaCanGoRedTest(unittest.TestCase):
    """五、反证：坏读数喂进同一个判定函数，它们必须红并点名。"""

    GREY = {"grey": 90000, "red": 700, "green": 640, "blue": 510}
    NO_GREY = {"grey": 80, "red": 720, "green": 645, "blue": 600}
    NO_AXES = {"grey": 91000, "red": 0, "green": 0, "blue": 0}

    def test_a_grid_that_ignores_its_switch_turns_it_red_and_names_the_grey(self):
        self.assertEqual(grid_problems("the control arm", self.GREY, self.NO_GREY), [],
                         "the control arm is red to begin with")
        ignored = grid_problems("a window that always draws the grid",
                                self.GREY, dict(self.GREY))
        joined = "\n".join(ignored)
        self.assertTrue(ignored, "a window that ignores the grid switch went green: this is the"
                                 " counter-proof the ticket asks for")
        self.assertIn("grey grid is still in the picture", joined)
        self.assertIn(str(self.GREY["grey"]), joined)

    def test_axes_that_ignore_their_switch_turn_it_red_and_name_the_colour(self):
        self.assertEqual(axes_problems("the control arm", self.GREY, self.NO_AXES), [],
                         "the control arm is red to begin with")
        ignored = axes_problems("a window that always draws the axes", self.GREY, dict(self.GREY))
        joined = "\n".join(ignored)
        self.assertTrue(ignored, "a window that ignores the axes switch went green")
        for colour in ("red", "green", "blue"):
            self.assertIn(colour, joined)

    def test_a_missing_axis_turns_it_red(self):
        short = dict(self.GREY)
        short["blue"] = 0
        problems = axes_problems("a window with no blue axis", short, self.NO_AXES)
        self.assertTrue(problems, "a frame with no blue axis went green")
        self.assertIn("blue", "\n".join(problems))

    def test_a_handle_somewhere_else_turns_it_red_and_names_the_distance(self):
        self.assertEqual(handle_problems("the control arm", (1.3, 92.0, 300), (None, None, 0)), [],
                         "the control arm is red to begin with")
        problems = handle_problems("a handle 40 pixels off the bone", (40.0, 130.0, 300), (None, None, 0))
        joined = "\n".join(problems)
        self.assertTrue(problems, "a handle that starts 40 pixels away from the bone went green")
        self.assertIn("40.0", joined)
        problems = handle_problems("a handle that never goes away", (1.0, 90.0, 300), (1.0, 90.0, 300))
        self.assertIn("still in the picture", "\n".join(problems))
        problems = handle_problems("an arm with no handle at all", (None, None, 0), (None, None, 0))
        self.assertIn("0 coloured pixel(s)", "\n".join(problems))

    def test_two_arms_in_different_places_turn_it_red(self):
        window = {"left": -0.20, "top": -0.08, "bottom": 0.08, "tall": 0.16}
        self.assertEqual(same_place_problems("the control arm", window, window), [],
                         "the control arm is red to begin with")
        flipped = {"left": -0.20, "top": 0.08, "bottom": -0.08, "tall": 0.16}
        problems = same_place_problems("a flipped arm", window, flipped)
        joined = "\n".join(problems)
        self.assertTrue(problems, "two arms drawn in opposite halves of the frame went green")
        self.assertIn("top", joined)
        self.assertIn("bottom", joined)

    def test_an_arm_that_drew_nothing_turns_it_red(self):
        window = {"left": -0.20, "top": -0.08, "bottom": 0.08, "tall": 0.16}
        problems = same_place_problems("an empty arm", window, None)
        self.assertTrue(problems, "an arm with nothing in it went green")
        self.assertIn("drew nothing but the background", "\n".join(problems))

    def test_axes_that_ignore_their_switch_turn_it_red_and_name_the_colour(self):
        self.assertEqual(axes_problems("the control arm", self.GREY, self.NO_AXES), [],
                         "the control arm is red to begin with")
        ignored = axes_problems("a window that always draws the axes", self.GREY, dict(self.GREY))
        joined = "\n".join(ignored)
        self.assertTrue(ignored, "a window that ignores the axes switch went green")
        for colour in ("red", "green", "blue"):
            self.assertIn(colour, joined)

    def test_a_handle_somewhere_else_turns_it_red_and_names_the_distance(self):
        self.assertEqual(handle_problems("the control arm", (1.3, 92.0, 300), (None, None, 0)), [],
                         "the control arm is red to begin with")
        problems = handle_problems("a handle 40 pixels off the bone", (40.0, 130.0, 300), (None, None, 0))
        joined = "\n".join(problems)
        self.assertTrue(problems, "a handle that starts 40 pixels away from the bone went green")
        self.assertIn("40.0", joined)
        problems = handle_problems("a handle that never goes away", (1.0, 90.0, 300), (1.0, 90.0, 300))
        self.assertIn("still in the picture", "\n".join(problems))
        problems = handle_problems("an arm with no handle at all", (None, None, 0), (None, None, 0))
        self.assertIn("0 coloured pixel(s)", "\n".join(problems))

    def test_two_arms_in_different_places_turn_it_red(self):
        window = {"left": -0.20, "top": -0.08, "bottom": 0.08, "tall": 0.16}
        self.assertEqual(same_place_problems("the control arm", window, window), [],
                         "the control arm is red to begin with")
        flipped = {"left": -0.20, "top": 0.08, "bottom": -0.08, "tall": 0.16}
        problems = same_place_problems("a flipped arm", window, flipped)
        joined = "\n".join(problems)
        self.assertTrue(problems, "two arms drawn in opposite halves of the frame went green")
        self.assertIn("top", joined)
        self.assertIn("bottom", joined)

    def test_an_arm_that_drew_nothing_turns_it_red(self):
        window = {"left": -0.20, "top": -0.08, "bottom": 0.08, "tall": 0.16}
        problems = same_place_problems("an empty arm", window, None)
        self.assertTrue(problems, "an arm with nothing in it went green")
        self.assertIn("drew nothing but the background", "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
