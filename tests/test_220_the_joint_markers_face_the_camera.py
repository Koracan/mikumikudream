#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""关节标记是三层，形状与尺寸都不跟着相机走：从正面、侧面与俯视各画一张图，两种形状都还是形状，不是一根线。

判的是产品自己的产物：一台后台宿主（mmdm.exe，不链 Qt，不占窗口冷启动预算）上开一份几根骨的模型，打开
骨骼叠加层，让相机绕到侧面、绕到俯视、再推近，每次写一张 PNG。读的是产品自己的两样东西：

* 那一句账（[INFO] viewport: bone overlay ...）：外半径、描边宽、中间那块实心的半径都是逻辑像素，另报
  一份设备像素与 device pixel ratio；三种颜色也照原样报出来。
* 那几张图的像素：按产品自报的骨像素（pixel_of）为中心，沿几个方向往外量这一族像素落在哪些距离上——
  中间那块实心、留出来的空隙、描边的两条边，三层都在它们该在的地方。

尺寸不跟相机走：同一个模型、两个不同距离的相机，标记在屏幕上的像素尺寸相同（账上那个半径相同，图上那个
外框也相同）。颜色与"哪一根在选中组里"由 test_189 与 test_231 判；这一票判形状、三层与尺寸。

射程：不判圆有几个边（那是读数里那个弦高比值说的）、不判两张图之间别的像素、不判蓝与红是什么色号
（test_189 判色族）。不取时间，也不打开 src/ 下的任何文件。
"""
import json
import math
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _extra in (HERE, os.path.join(ROOT, "tools")):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

from test_152_one_command_one_png import png_pixels  # noqa: E402
from test_189_the_bone_overlay_of_the_selected_model import (  # noqa: E402
    AXES, BACKGROUND, DIAGONALS, MEASURED_TOLERANCE, PMX_BONE_FLAG_IK, account_of, a_model_out_of,
    distances_along, family_box, layer_problems, overlay_pixels, repainted)
from test_13_gui_shell import gui_environment, text_of  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

CLI = os.path.join(ROOT, "build", "mmdm.exe")
#   拾取那一条答案与画出来那张图用同一对像素：两边都按这个视口尺寸走。
VIEWPORT = (1280, 800)


def run_cli(*argv):
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("%s is missing; build it: mise run build" % CLI)
    env = dict(os.environ)
    env["PATH"] = gui_environment().qt_bin + os.pathsep + env.get("PATH", "")
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=ROOT, env=env)


def the_marker_centres(model):
    """产品自己报的"每根骨的标记中心在哪、伸手范围多大"：拾取那一条答案里的 candidates。"""
    path = os.path.join(TMP, "markers.json")
    if os.path.isfile(path):
        os.remove(path)
    proc = run_cli("gizmo_dump", "--output", path, "--model", model, "--frame", "0",
                   "--viewport-size", "%dx%d" % VIEWPORT,
                   "--op", "pick:%d,%d" % (VIEWPORT[0] // 2, VIEWPORT[1] - 4))
    if proc.returncode != 0 or not os.path.isfile(path):
        raise AssertionError("the marker-centre reading was refused: %s" % text_of(proc))
    with open(path, encoding="utf-8") as handle:
        document = json.load(handle)
    out = {}
    for result in document["results"]:
        for candidate in result.get("candidates") or []:
            out[int(candidate["bone"])] = (float(candidate["marker"][0]), float(candidate["marker"][1]),
                                           float(candidate["marker_reach"]))
    return out

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t220-joint-markers")

#   一根骨站在相机绕行的枢轴上（没有相机键时那台相机看的是 (0,10,0)），于是它落在画面正中。
PIVOT = (0.0, 10.0, 0.0)
#   两种关节：不能平移的骨（圆圈）与能平移的（方框）。flags 与 PMX 那张表同一位。
ROTATES_ONLY = ("a-bone-that-only-rotates", 0x0002 | 0x0008 | 0x0010)
MOVES = ("a-bone-that-moves", 0x0002 | 0x0004 | 0x0008 | 0x0010)
SHAPES = (("circle", ROTATES_ONLY), ("square", MOVES))
#   绕行：一点是 0.01 弧度，四分之一圈就是 157；俯仰到顶是 1.5 弧度（约 86 度）。推近四格。
A_QUARTER_TURN = "157"
TO_THE_TOP = "150"
ZOOM_STEPS = "4"
#   一次绕行那一条答案自己报的两个角（前后）。
ORBIT_ANGLES = re.compile(r"yaw (-?[0-9.]+) -> (-?[0-9.]+), pitch (-?[0-9.]+) -> (-?[0-9.]+)")
#   侧面：绕过了四分之一圈才算侧看。俯视：俯仰离正上方不超过 15 度。
SIDE_YAW_MIN = 1.5
TOP_PITCH_MIN = 1.31
#   一个标记在这几张图里是十几个像素的半径：两条边都远大于一根线，也远小于整张图。
MIN_EXTENT = 6
MAX_ASPECT = 2.0
#   标记把关节围在中间：外框中心与画面中心差几个像素以内。
CENTRE_TOLERANCE = 4.0
#   同一个标记在两张图里的大小差一个像素以内就是"一样大"（像素量化）。
SAME_SIZE_PIXELS = 1
#   中间那块实心的半径与"外半径"之比（参考图里是 7:15），以及空隙对描边宽（参考图里是 2:2）。
INNER_TO_RADIUS = 0.5
INNER_TO_RADIUS_SLACK = 0.1
GAP_TO_STROKE_SLACK = 1.0
#   一个圆在这几个方向上量：整圈都该有它的三层。
MEASURED_DIRECTIONS = 24
#   产品自己那句"某根骨投射到哪个像素"。
PIXEL_OF = re.compile(r"projected to pixel \((-?[0-9.]+), (-?[0-9.]+)\)")


def picture_path(name):
    os.makedirs(TMP, exist_ok=True)
    return os.path.join(TMP, name + ".png")


def a_model(name, bone):
    """一份只有一根骨的模型，它站在那个枢轴上。"""
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name + ".pmx")
    a_model_out_of([bone], [], path, joints=[PIVOT])
    return path


def three_bones_model():
    """三根彼此离得远的骨：一根只有圆、一根是方、一根是带 IK 的方（IK 那一根由资产自己的字节说）。"""
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "three-bones.pmx")
    a_model_out_of([("round", ROTATES_ONLY[1]), ("sliding", MOVES[1]),
                    ("ik-bone", MOVES[1] | PMX_BONE_FLAG_IK)],
                   [], path, joints=[(-12.0, 10.0, 0.0), (0.0, 10.0, 0.0), (12.0, 10.0, 0.0)],
                   ik={2: {"target": 1, "loop": 1, "links": [1]}})
    return path


def run_operator(port, name, params):
    return port.ask_json({"op": "run_operator", "operator": name, "context": "invoke", "params": dict(params)})


def run_script(port, code):
    return port.ask_json({"op": "run_script", "script": "import mmdm\n" + code})


def fold(text, limit=900):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def answered(label, answer):
    if answer.get("exit_code") != 0:
        raise AssertionError("%s was refused: %s" % (label, fold(json.dumps(answer))))
    return answer


def shown(text, name):
    """render_display 自己那句话里点名的那个开关：on / off（没有这一格时是 None）。"""
    found = re.search(r"\b%s=(on|off)\b" % name, text or "")
    return found.group(1) if found else None


def angles_of(answer):
    """一次绕行那一条答案里的 (yaw 前, yaw 后, pitch 前, pitch 后)；没报就是 None。"""
    found = ORBIT_ANGLES.search(str((answer or {}).get("text") or ""))
    return tuple(float(value) for value in found.groups()) if found else None


def pixel_of(answer):
    """那根骨投射到哪个像素：答案里的 (x, y)；没报就是 None。"""
    found = PIXEL_OF.search(str((answer or {}).get("text") or ""))
    return (float(found.group(1)), float(found.group(2))) if found else None


def joint_box(picture, centre=None, radius=None):
    """关节那一族像素的外框：(宽, 高, 中心 x, 中心 y)；一个像素都没有时是 None。

    centre 与 radius 给了就只量那个标记自己的那一片（外半径 + 一格）：那条骨线也是这一族的颜色，它伸到
    标记外面去，于是"标记有多大"不能把它的端点算进来。
    """
    found = overlay_pixels(picture, (picture[0], picture[1], 0, 0))["joint"]
    if centre is not None and radius is not None:
        found = [(x, y) for x, y in found
                 if math.hypot(x - centre[0], y - centre[1]) <= radius + 1.0]
    if not found:
        return None
    xs = [x for x, _y in found]
    ys = [y for _x, y in found]
    return (max(xs) - min(xs) + 1, max(ys) - min(ys) + 1, (min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0)


def marker_centre(picture, family, near, radius):
    """那一族像素围出来的那个标记的中心（只量 near 附近 radius + 1 之内那一片）。"""
    found = overlay_pixels(picture, (picture[0], picture[1], 0, 0))[family]
    here = [(x, y) for x, y in found if math.hypot(x - near[0], y - near[1]) <= radius + 1.0]
    if not here:
        return near
    xs = [x for x, _y in here]
    ys = [y for _x, y in here]
    return ((min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0)


def marker_problems(label, picture, shape, radius=None):
    """那一根骨的标记：落在画面上那根骨的位置，两条边都是读数说的那个外半径的两倍（一个形状，不是一根线）。"""
    centre = (picture[0] / 2.0, picture[1] / 2.0)
    box = joint_box(picture, centre, radius)
    if box is None:
        return ["%s: the joint family holds not one pixel around (%.1f, %.1f), so where the marker was drawn"
                " cannot be read" % (label, centre[0], centre[1])]
    width, height, centre_x, centre_y = box
    problems = []
    if radius is not None:
        wanted = 2.0 * radius
        for side, value in (("width", width), ("height", height)):
            if abs(value - wanted) > 2.0:
                problems.append("%s: the %s marker's %s is %d pixel(s) and the reading says its outer radius is"
                                " %.1f (a marker of that radius spans %.0f): one side is not the shape the"
                                " reading says" % (label, shape, side, value, radius, wanted))
    if max(width, height) > MAX_ASPECT * min(width, height):
        problems.append("%s: the %s marker's box is %d x %d pixel(s), %.1f times longer than it is wide"
                        " (allowed: at most %.1f): that is a line and not a %s"
                        % (label, shape, width, height, float(max(width, height)) / min(width, height),
                           MAX_ASPECT, shape))
    distance = ((centre_x - centre[0]) ** 2 + (centre_y - centre[1]) ** 2) ** 0.5
    if distance > CENTRE_TOLERANCE:
        problems.append("%s: the %s marker is centred on (%.1f, %.1f) while the bone it belongs to stands on"
                        " (%.1f, %.1f) - %.1f pixels away (allowed: within %.0f) in this picture"
                        % (label, shape, centre_x, centre_y, centre[0], centre[1], distance, CENTRE_TOLERANCE))
    return problems


def turned_problems(label, answer, what, more_than):
    """那一次绕行真的把相机转到了那儿 -> [问题]。"""
    angles = angles_of(answer)
    if angles is None:
        return ["%s: the orbit answered no yaw / pitch at all, so 'the camera really turned' cannot be read: %s"
                % (label, fold(json.dumps(answer)))]
    yaw_before, yaw_after, pitch_before, pitch_after = angles
    after = yaw_after if what == "yaw" else pitch_after
    before = yaw_before if what == "yaw" else pitch_before
    if abs(after) < more_than:
        return ["%s: the orbit left the camera at %s %s (%s before) and this view needs it past %s: the"
                " picture below would be the front view again"
                % (label, what, after, before, more_than)]
    return []


def size_problems(label, left, right, what_left, what_right):
    """两张图里同一个标记一样大（像素量化之内）。"""
    if left is None or right is None:
        return ["%s: %s is %r while %s is %r (this comparison needs both of them)"
                % (label, what_left, left, what_right, right)]
    problems = []
    for index, side in ((0, "width"), (1, "height")):
        if abs(left[index] - right[index]) > SAME_SIZE_PIXELS:
            problems.append("%s: %s is %d pixel(s) %s and %s is %d (allowed: %d apart)"
                            % (label, what_left, left[index], side, what_right, right[index], SAME_SIZE_PIXELS))
    return problems


def a_picture(points, size=(200, 200), colour=(100, 100, 230)):
    """一张只有背景色与这几个像素的图（与 png_pixels 同一个形状）。"""
    width, height = size
    data = bytearray()
    for _ in range(width * height):
        data += bytes(BACKGROUND)
    for x, y in points:
        at = (y * width + x) * 3
        data[at] = colour[0]
        data[at + 1] = colour[1]
        data[at + 2] = colour[2]
    return (width, height, 3, data)


def a_ring(centre, radius):
    """一圈像素：一个朝相机的形状。"""
    points = []
    for step in range(180):
        turn = 2.0 * math.pi * step / 180.0
        points.append((int(round(centre[0] + radius * math.cos(turn))),
                       int(round(centre[1] + radius * math.sin(turn)))))
    return sorted(set(points))


def open_the_shape(label, bone):
    """一台后台宿主上打开那一份一根骨的模型、打开骨骼叠加层，把正面 / 侧面 / 俯视各画一张。"""
    port = PortOnAHostWithNoWindow(label=label)
    if port.port is None:
        raise AssertionError("the background host opened no control port at all")
    arm = {"port": port, "pictures": {}, "text": {}, "angles": {}, "display": None}
    opened = run_script(port, "mmdm.invoke_operator('open_model', path=%r)" % a_model(label, bone))
    if opened.get("ok") is not True:
        raise AssertionError("the %s model never got opened, so every picture below is a picture of nothing: %s"
                             % (label, fold(json.dumps(opened))))
    arm["display"] = answered("render_display", run_operator(port, "render_display",
                                                             {"grid": "off", "axes": "off", "gizmo": "off",
                                                              "bones": "on"}))
    for view in ("front", "side", "top"):
        if view == "side":
            arm["angles"][view] = answered("move_camera (side)", run_operator(
                port, "move_camera", {"gesture": "orbit", "dx": A_QUARTER_TURN, "dy": "0"}))
        if view == "top":
            arm["angles"][view] = answered("move_camera (top)", run_operator(
                port, "move_camera", {"gesture": "orbit", "dx": "0", "dy": TO_THE_TOP}))
        target = picture_path("%s-%s" % (label, view))
        if os.path.isfile(target):
            os.remove(target)
        frame = answered("render_frame (%s)" % view, run_operator(port, "render_frame", {"output": target}))
        arm["text"][view] = str(frame.get("text") or "")
        arm["pictures"][view] = target
    return arm


def render(port, name):
    """再写一张图，连同它那一句账。"""
    target = picture_path(name)
    if os.path.isfile(target):
        os.remove(target)
    frame = answered("render_frame (%s)" % name, run_operator(port, "render_frame", {"output": target}))
    return target, str(frame.get("text") or "")


class TheMarkerIsAShapeFromEveryViewTest(unittest.TestCase):
    """一、二：两种形状各一台宿主，正面 / 侧面 / 俯视三张图。"""

    @classmethod
    def setUpClass(cls):
        cls.arms = {}
        for shape, bone in SHAPES:
            cls.arms[shape] = open_the_shape("t220-" + shape, bone)

    @classmethod
    def tearDownClass(cls):
        for arm in cls.arms.values():
            arm["port"].close()

    def arm(self, shape):
        arm = self.arms[shape]
        if shown((arm["display"] or {}).get("text"), "bones") != "on":
            raise AssertionError("the overlay was never switched on for the %s arm: %s"
                                 % (shape, fold(json.dumps(arm["display"]))))
        return arm

    def picture_of(self, shape, view):
        arm = self.arm(shape)
        target = arm["pictures"][view]
        if not os.path.isfile(target):
            raise AssertionError("the %s arm wrote no picture for the %s view (the file is not there), so the"
                                 " shape cannot be read" % (shape, view))
        return png_pixels(target)

    def test_the_marker_stands_on_the_bone_in_the_front_view(self):
        problems = []
        for shape, _bone in SHAPES:
            picture = self.picture_of(shape, "front")
            cells = account_of(self.arm(shape)["text"]["front"])
            radius = cells["radius"] if cells else None
            box = joint_box(picture, (picture[0] / 2.0, picture[1] / 2.0), radius)
            print("[T220-front] %s: box %s in a %dx%d picture, radius %s"
                  % (shape, box, picture[0], picture[1], radius))
            problems += marker_problems("the %s marker in the front view" % shape, picture, shape, radius)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_camera_really_turned_to_the_side_and_to_the_top(self):
        problems = []
        for shape, _bone in SHAPES:
            arm = self.arm(shape)
            problems += turned_problems("the %s arm, the side view" % shape, arm["angles"].get("side"),
                                        "yaw", more_than=SIDE_YAW_MIN)
            problems += turned_problems("the %s arm, the top view" % shape, arm["angles"].get("top"),
                                        "pitch", more_than=TOP_PITCH_MIN)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_marker_keeps_its_shape_from_the_side_and_from_the_top(self):
        problems = []
        for shape, _bone in SHAPES:
            for view in ("side", "top"):
                picture = self.picture_of(shape, view)
                cells = account_of(self.arm(shape)["text"][view])
                radius = cells["radius"] if cells else None
                box = joint_box(picture, (picture[0] / 2.0, picture[1] / 2.0), radius)
                print("[T220-turn] %s from the %s: box %s in a %dx%d picture, radius %s"
                      % (shape, view, box, picture[0], picture[1], radius))
                problems += marker_problems("the %s marker from the %s view" % (shape, view), picture, shape,
                                            radius)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_selecting_the_bone_changes_its_colour_and_not_its_size(self):
        arm = self.arm("circle")
        before = self.picture_of("circle", "top")
        before_cells = account_of(arm["text"]["top"])
        self.assertIsNotNone(before_cells, "the plain frame printed no account line")
        centre = (before[0] / 2.0, before[1] / 2.0)
        radius = before_cells["radius"]
        plain = family_box(before, "joint", centre, radius)
        answered("select_bone", run_operator(arm["port"], "select_bone", {"index": "0"}))
        target, text = render(arm["port"], "t220-circle-selected")
        self.assertTrue(os.path.isfile(target), "the selected arm wrote no picture")
        picture = png_pixels(target)
        selected = family_box(picture, "selected", centre, radius)
        cells = account_of(text)
        print("[T220-selected] plain %s, selected %s, cells %s"
              % (plain, selected, {name: cells[name] for name in ("selected", "main")} if cells else None))
        problems = size_problems("the selected marker", plain, selected, "the plain marker", "the selected one")
        #   被选中的那个标记的描边不能再是没选中那一族的颜色（那条骨线一直是蓝的，它画在描边外面，于是这条
        #   只量描边那一圈）。
        found = overlay_pixels(picture, (picture[0], picture[1], 0, 0))
        band = (radius - before_cells["stroke"] - 1.0, radius + 1.0)
        plain_band = [(x, y) for x, y in found["joint"]
                      if band[0] <= math.hypot(x - centre[0], y - centre[1]) <= band[1]]
        selected_band = [(x, y) for x, y in found["selected"]
                         if band[0] <= math.hypot(x - centre[0], y - centre[1]) <= band[1]]
        if plain_band:
            problems.append("the selected bone's own frame still carries %d pixel(s) of the plain marker colour:"
                            " the selected marker REPLACES that colour, it is not drawn on top of it"
                            % (len(plain_band),))
        if len(selected_band) < 8:
            problems.append("the selected bone's frame carries only %d pixel(s) of the selected colour: the whole"
                            " marker wears that colour" % (len(selected_band),))
        if cells is None:
            problems.append("the frame printed no account line, so which bone is the main one cannot be read")
        elif (cells["selected"], cells["main"]) != (1, 0):
            problems.append("the reading says %d bone(s) are marked and the main one is %d, and this arm selected"
                            " exactly bone #0" % (cells["selected"], cells["main"]))
        self.assertEqual(problems, [], "\n".join(problems))


class TheMarkerSizeDoesNotFollowTheCameraTest(unittest.TestCase):
    """三：同一个模型、两个不同距离的相机，标记在屏幕上一样大（账上那个半径相同，图上那个外框也相同）。"""

    @classmethod
    def setUpClass(cls):
        cls.arm = open_the_shape("t220-distance", ROTATES_ONLY)
        cls.before = cls.arm["pictures"]["front"]
        cls.before_text = cls.arm["text"]["front"]
        answered("move_camera (zoom)", run_operator(cls.arm["port"], "move_camera",
                                                    {"gesture": "zoom", "steps": ZOOM_STEPS}))
        cls.after, cls.after_text = render(cls.arm["port"], "t220-zoomed")

    @classmethod
    def tearDownClass(cls):
        cls.arm["port"].close()

    def test_the_marker_is_the_same_size_after_dollying_in(self):
        before_picture = png_pixels(self.before)
        self.assertTrue(os.path.isfile(self.after), "the zoomed-in arm wrote no picture")
        after_picture = png_pixels(self.after)
        before_cells = account_of(self.before_text)
        after_cells = account_of(self.after_text)
        before_box = joint_box(before_picture, (before_picture[0] / 2.0, before_picture[1] / 2.0),
                               before_cells["radius"] if before_cells else None)
        after_box = joint_box(after_picture, (after_picture[0] / 2.0, after_picture[1] / 2.0),
                              after_cells["radius"] if after_cells else None)
        print("[T220-distance] before box %s; after box %s; radii %s / %s"
              % (before_box, after_box, before_cells["radius"] if before_cells else None,
                 after_cells["radius"] if after_cells else None))
        problems = size_problems("the marker before and after dollying in", before_box, after_box,
                                 "the marker at the first distance", "the marker at the nearer one")
        if before_cells is None or after_cells is None:
            problems.append("one of the two frames printed no account line, so the pixel radius it reports"
                            " cannot be compared")
        elif abs(before_cells["radius"] - after_cells["radius"]) > 0.01:
            problems.append("the reading says the marker radius is %.2f px at one distance and %.2f px at the"
                            " other: the size follows the camera"
                            % (before_cells["radius"], after_cells["radius"]))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_reading_states_its_logical_and_device_size(self):
        cells = account_of(self.before_text)
        self.assertIsNotNone(cells, "the frame printed no account line at all:\n%s" % fold(self.before_text))
        problems = []
        if abs(cells["device_radius"] - cells["radius"] * cells["dpr"]) > 0.01:
            problems.append("the reading says %.2f logical px and %.2f device px at a ratio of %.2f: the two"
                            " have to be the same number" % (cells["radius"], cells["device_radius"], cells["dpr"]))
        if not (cells["inner"] > 1.0 and cells["inner"] < cells["radius"]):
            problems.append("the reading says the solid in the middle has a radius of %.2f while the marker's is"
                            " %.2f: that is not a solid inside a marker" % (cells["inner"], cells["radius"]))
        self.assertEqual(problems, [], "\n".join(problems))


class TheThreeLayersOfAMarkerTest(unittest.TestCase):
    """四、五、六：三根骨各站一处（圆、方、带 IK 的方），标记的三层与 IK 那条空隙都在画面上认得出。"""

    @classmethod
    def setUpClass(cls):
        cls.port = PortOnAHostWithNoWindow(label="t220-layers")
        if cls.port.port is None:
            raise AssertionError("the background host opened no control port at all")
        opened = run_script(cls.port, "mmdm.invoke_operator('open_model', path=%r)" % three_bones_model())
        if opened.get("ok") is not True:
            raise AssertionError("the three-bone model never got opened: %s" % fold(json.dumps(opened)))
        cls.display = run_operator(cls.port, "render_display",
                                   {"grid": "off", "axes": "off", "gizmo": "off", "bones": "on"})
        cls.markers = the_marker_centres(three_bones_model())
        if sorted(cls.markers) != [0, 1, 2]:
            raise AssertionError("the pick named %r markers for a model of three bones: the centres this criterion"
                                 " measures are the ones the pick reports" % (sorted(cls.markers),))
        cls.pixels = {bone: (cls.markers[bone][0], cls.markers[bone][1]) for bone in cls.markers}
        cls.picture_path, cls.text = render(cls.port, "t220-layers")
        cls.cells = account_of(cls.text)
        cls.found = png_pixels(cls.picture_path) if os.path.isfile(cls.picture_path) else None

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def picture(self):
        self.assertIsNotNone(self.found, "the arm wrote no readable picture at %r: %s"
                             % (self.picture_path, fold(self.text)))
        return self.found

    def families(self):
        picture = self.picture()
        return overlay_pixels(picture, (picture[0], picture[1], 0, 0))

    def test_the_reading_states_the_three_layers_of_one_marker(self):
        cells = self.cells
        self.assertIsNotNone(cells, "the frame printed no account line at all:\n%s" % fold(self.text))
        print("[T220-layers] %s" % {name: cells[name] for name in ("drawn", "circles", "squares", "radius",
                                                                  "stroke", "inner", "solids", "directions",
                                                                  "ik_fills", "chord")})
        problems = []
        for bone, (_x, _y, reach) in sorted(self.markers.items()):
            if abs(reach - cells["radius"]) > 0.01:
                problems.append("the pick says bone #%d's marker reaches %.2f px and the reading says the marker's"
                                " radius is %.2f: the one that is drawn and the one that is picked are the same"
                                " marker" % (bone, reach, cells["radius"]))
        ratio = cells["inner"] / cells["radius"]
        if abs(ratio - INNER_TO_RADIUS) > INNER_TO_RADIUS_SLACK:
            problems.append("the solid in the middle is %.2f of the marker's radius and the reference marker has"
                            " it at %.2f (allowed: %.1f)" % (ratio, INNER_TO_RADIUS, INNER_TO_RADIUS_SLACK))
        gap = cells["radius"] - cells["stroke"] - cells["inner"]
        if abs(gap - cells["stroke"]) > GAP_TO_STROKE_SLACK:
            problems.append("the gap between the stroke and the solid is %.2f px and the stroke is %.2f px: the"
                            " reference marker leaves the same as the stroke (allowed: %.1f apart)"
                            % (gap, cells["stroke"], GAP_TO_STROKE_SLACK))
        if cells["solids"] != cells["drawn"]:
            problems.append("the reading says %d marker(s) carry a solid in the middle of %d drawn: every marker"
                            " has one" % (cells["solids"], cells["drawn"]))
        if cells["directions"] != cells["drawn"]:
            problems.append("the reading says %d direction line(s) of %d drawn bones: every bone's marker points"
                            " at its child (or at its own tail)" % (cells["directions"], cells["drawn"]))
        if cells["ik_fills"] != 1:
            problems.append("this model carries exactly one IK bone and the reading says %d gap(s) were filled"
                            % (cells["ik_fills"],))
        if not (0.0 <= cells["chord"] < 0.01):
            problems.append("the reading says the circle's chord sagitta is %.5f of its radius: a polygon that"
                            " far from a circle is not a circle" % (cells["chord"],))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_circle_is_a_frame_a_gap_and_a_solid(self):
        cells = self.cells
        self.assertIsNotNone(cells, "no account line, so the three distances are unknown")
        found = self.families()
        directions = [(math.cos(2.0 * math.pi * at / MEASURED_DIRECTIONS),
                       math.sin(2.0 * math.pi * at / MEASURED_DIRECTIONS)) for at in range(MEASURED_DIRECTIONS)]
        problems = layer_problems("the circle", set(found["joint"]), self.pixels[0], cells["radius"],
                                  cells["stroke"], cells["inner"], directions=directions)
        print("[T220-circle] rays %r" % {direction: distances_along(set(found["joint"]), self.pixels[0], direction,
                                                                   int(cells["radius"] + 3))
                                         for direction in AXES})
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_square_is_a_frame_a_gap_and_a_solid(self):
        cells = self.cells
        self.assertIsNotNone(cells, "no account line, so the three distances are unknown")
        found = self.families()
        problems = layer_problems("the square", set(found["joint"]), self.pixels[1], cells["radius"],
                                  cells["stroke"], cells["inner"], directions=AXES)
        print("[T220-square] rays %r" % {direction: distances_along(set(found["joint"]), self.pixels[1], direction,
                                                                   int(cells["radius"] + 3))
                                         for direction in AXES})
        for direction in AXES + DIAGONALS:
            inside = distances_along(set(found["ik"]), self.pixels[1], direction, int(cells["radius"] + 3))
            if inside:
                problems.append("the square at (%.1f, %.1f) wears IK fill pixels at distances %r (direction %r)"
                                " while this bone carries no IK: only an IK bone's gap is filled"
                                % (self.pixels[1][0], self.pixels[1][1], inside, direction))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_ik_bone_fills_its_gap_and_keeps_its_frames(self):
        cells = self.cells
        self.assertIsNotNone(cells, "no account line, so the three distances are unknown")
        found = self.families()
        problems = layer_problems("the IK square", set(found["joint"]), self.pixels[2], cells["radius"],
                                  cells["stroke"], cells["inner"], directions=AXES)
        gap_at = (cells["inner"] + cells["radius"] - cells["stroke"]) / 2.0
        hits = 0
        for direction in AXES + DIAGONALS:
            if any(abs(step - gap_at) <= 2.0 + MEASURED_TOLERANCE
                   for step in distances_along(set(found["ik"]), self.pixels[2], direction,
                                               int(cells["radius"] + 3))):
                hits += 1
        print("[T220-ik] gap at %.1f px, %d of %d rays filled, rays %r"
              % (gap_at, hits, len(AXES + DIAGONALS),
                 {direction: distances_along(set(found["ik"]), self.pixels[2], direction, int(cells["radius"] + 3))
                  for direction in AXES}))
        if hits < len(AXES + DIAGONALS) - 1:
            problems.append("only %d of %d rays through the IK bone meet the yellow fill in its gap (around %.1f"
                            " px): the gap of an IK bone is filled, and that is the only thing that tells it"
                            " apart from a plain square" % (hits, len(AXES + DIAGONALS), gap_at))
        for direction in AXES:
            yellow = distances_along(set(found["ik"]), self.pixels[2], direction, int(cells["radius"] + 3))
            if yellow and max(yellow) > cells["radius"] - cells["stroke"] + MEASURED_TOLERANCE:
                problems.append("the yellow fill reaches %d px along %r while the stroke starts at %.1f: the"
                                " frame of an IK bone is the marker colour, only the gap is yellow"
                                % (max(yellow), direction, cells["radius"] - cells["stroke"]))
        self.assertEqual(problems, [], "\n".join(problems))


class ThePictureCriteriaCanGoRedTest(unittest.TestCase):
    """成对：把产品自己写出的那张图的字节改掉，同一份判据必须红；原图必须绿。"""

    @classmethod
    def setUpClass(cls):
        cls.arm = open_the_shape("t220-pairing", ROTATES_ONLY)

    @classmethod
    def tearDownClass(cls):
        cls.arm["port"].close()

    def test_a_marker_that_collapsed_into_a_line_is_caught(self):
        good = a_picture(a_ring((100, 100), 20))
        line = a_picture([(x, 100) for x in range(80, 121)])
        self.assertEqual(marker_problems("a ring", good, "circle"), [],
                         "the criterion calls a ring drawn on the bone a problem: it is judging the wrong thing")
        self.assertTrue(marker_problems("a line", line, "circle"),
                        "a marker that is one pixel tall stayed green: the criterion is not judging the shape")

    def test_a_marker_drawn_away_from_its_bone_is_caught(self):
        beside = a_picture(a_ring((40, 40), 20))
        self.assertTrue(marker_problems("beside the bone", beside, "circle"),
                        "a marker drawn in a corner stayed green: the criterion is not judging where it was drawn")

    def test_a_picture_with_no_marker_is_caught(self):
        empty = a_picture([])
        self.assertTrue(marker_problems("nothing", empty, "circle"),
                        "a picture with no marker at all stayed green")

    def test_a_marker_stretched_into_a_slab_is_caught(self):
        slab = a_picture([(x, y) for x in range(70, 131) for y in (96, 97, 98, 99, 100, 101, 102, 103)])
        self.assertTrue(marker_problems("a slab", slab, "square"),
                        "a marker eight pixels tall and sixty wide stayed green: a shape whose box is that"
                        " stretched is not a square seen from anywhere")

    def test_a_picture_whose_solid_in_the_middle_is_erased_is_caught(self):
        """正控：真实那张图上三层都在；反证：把中间那块实心擦掉，判据必须红。"""
        cells = account_of(self.arm["text"]["front"])
        self.assertIsNotNone(cells, "the arm printed no account line:\n%s" % fold(self.arm["text"]["front"]))
        picture = png_pixels(self.arm["pictures"]["front"])
        centre = marker_centre(picture, "joint", (picture[0] / 2.0, picture[1] / 2.0), cells["radius"])
        directions = [(math.cos(2.0 * math.pi * at / MEASURED_DIRECTIONS),
                       math.sin(2.0 * math.pi * at / MEASURED_DIRECTIONS)) for at in range(MEASURED_DIRECTIONS)]
        found = overlay_pixels(picture, (picture[0], picture[1], 0, 0))
        problems = layer_problems("the real circle", set(found["joint"]), centre, cells["radius"], cells["stroke"],
                                  cells["inner"], directions=directions)
        self.assertEqual(problems, [], "the real picture is already red, so a doctored copy proves nothing:\n%s"
                         % "\n".join(problems))
        solid = [(x, y) for x, y in found["joint"]
                 if math.hypot(x - centre[0], y - centre[1]) <= cells["inner"] - 0.5]
        self.assertTrue(solid, "the real picture holds no pixel in the solid, so the counter-proof has nothing"
                               " to erase")
        doctored = repainted(picture, solid, BACKGROUND)
        problems = layer_problems("the picture with its solid erased",
                                  set(overlay_pixels(doctored, (picture[0], picture[1], 0, 0))["joint"]), centre,
                                  cells["radius"], cells["stroke"], cells["inner"], directions=directions)
        self.assertTrue(problems, "a picture whose solid in the middle was erased stayed green: the criterion is"
                                  " not judging that the middle layer is there")


if __name__ == "__main__":
    unittest.main(verbosity=2)
