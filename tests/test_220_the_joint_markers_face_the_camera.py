#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""关节标记是朝相机的圆与方：从正面、侧面与俯视各画一张图，两种形状都还是形状，不是一根线。

判的是产品自己的产物：一台后台宿主（mmdm.exe，不链 Qt，不占窗口冷启预算）上开一份一根骨的模型，打开
骨骼叠加层，再让相机绕到侧面、绕到俯视，每次写一张 PNG。读的是那三张图里关节那一族像素的外框：

* 那一根骨站在相机绕行的枢轴上，所以它投射到画面正中：外框中心落在画面中心附近（标记画在这个关节上）；
* 三条臂里外框的宽和高都还在，侧面与俯视那两条也一样（一个朝相机的形状），而不是退化成一根线；
* 产品自己报的那两次绕行（yaw / pitch）真的转过了四分之一圈，否则"侧看"只是正面再看一遍。

两种形状各一臂：不能平移的骨画圆圈，能平移的画方框（它们的根数各等于对应骨的根数由 test_189 判）。
第三臂在同一份圆圈骨上选中它：选中那个标记比同一个关节的普通标记大（颜色不同由 test_189 判）。

射程：不判颜色（test_189 判）、不判圆有几个边、不判两张图之间别的像素；不取时间，也不打开 src/ 下的
任何文件。这一条读的是"绕行答案说相机转到了哪"加"那一张图画出来是什么形状"；"render_frame 真的用了
转过之后的相机"是 tests/test_153 判的，这里不重判。
"""
import json
import math
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _extra in (HERE, os.path.join(ROOT, "tools")):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

from test_152_one_command_one_png import png_pixels  # noqa: E402
from test_189_the_bone_overlay_of_the_selected_model import (  # noqa: E402
    BACKGROUND, a_model_out_of, overlay_pixels)
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t220-joint-markers")

#   一根骨站在相机绕行的枢轴上（没有相机键时那台相机看的是 (0,10,0)），于是它落在画面正中。
PIVOT = (0.0, 10.0, 0.0)
#   两种关节：不能平移的骨（圆圈）与能平移的（方框）。flags 与 PMX 那张表同一位。
ROTATES_ONLY = ("a-bone-that-only-rotates", 0x0002 | 0x0008 | 0x0010)
MOVES = ("a-bone-that-moves", 0x0002 | 0x0004 | 0x0008 | 0x0010)
SHAPES = (("circle", ROTATES_ONLY), ("square", MOVES))
#   绕行：一点是 0.01 弧度，四分之一圈就是 157；俯仰到顶是 1.5 弧度（约 86 度）。
A_QUARTER_TURN = "157"
TO_THE_TOP = "150"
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
#   选中那个标记比同一个关节的普通标记大多少才算"更大"。
SELECTED_GROWTH = 1.25


def picture_path(name):
    os.makedirs(TMP, exist_ok=True)
    return os.path.join(TMP, name + ".png")


def a_model(name, bone):
    """一份只有一根骨的模型，它站在那个枢轴上。"""
    path = picture_path(name + ".pmx")
    a_model_out_of([bone], [], path, joints=[PIVOT])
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
    """render_display 自己那句话里点名的那个开关：\"on\" / \"off\"（没有这一格时是 None）。"""
    found = re.search(r"\b%s=(on|off)\b" % name, text or "")
    return found.group(1) if found else None


def angles_of(answer):
    """一次绕行那一条答案里的 (yaw 前, yaw 后, pitch 前, pitch 后)；没报就是 None。"""
    found = ORBIT_ANGLES.search(str((answer or {}).get("text") or ""))
    return tuple(float(value) for value in found.groups()) if found else None


def joint_box(picture):
    """关节那一族像素的外框：(宽, 高, 中心 x, 中心 y)；一个像素都没有时是 None。"""
    found = overlay_pixels(picture, (picture[0], picture[1], 0, 0))["joint"]
    if not found:
        return None
    xs = [x for x, _y in found]
    ys = [y for _x, y in found]
    return (max(xs) - min(xs) + 1, max(ys) - min(ys) + 1, (min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0)


def family_box(picture, family):
    """那一族像素的外框：(宽, 高)；一个像素都没有时是 None。"""
    found = overlay_pixels(picture, (picture[0], picture[1], 0, 0))[family]
    if not found:
        return None
    xs = [x for x, _y in found]
    ys = [y for _x, y in found]
    return (max(xs) - min(xs) + 1, max(ys) - min(ys) + 1)


def marker_problems(label, picture, shape):
    """那一根骨的标记：落在画面正中，两条边都在（一个形状，不是一根线）。"""
    box = joint_box(picture)
    if box is None:
        return ["%s: the joint family holds not one pixel, so where the marker was drawn cannot be read" % label]
    width, height, centre_x, centre_y = box
    problems = []
    if width < MIN_EXTENT or height < MIN_EXTENT:
        problems.append("%s: the %s marker's box is %d x %d pixel(s) and both of its sides have to be at least"
                        " %d: one of them collapsed into a line" % (label, shape, width, height, MIN_EXTENT))
    elif max(width, height) > MAX_ASPECT * min(width, height):
        problems.append("%s: the %s marker's box is %d x %d pixel(s), %.1f times longer than it is wide"
                        " (allowed: at most %.1f): that is a line and not a %s"
                        % (label, shape, width, height, float(max(width, height)) / min(width, height),
                           MAX_ASPECT, shape))
    wanted = (picture[0] / 2.0, picture[1] / 2.0)
    distance = ((centre_x - wanted[0]) ** 2 + (centre_y - wanted[1]) ** 2) ** 0.5
    if distance > CENTRE_TOLERANCE:
        problems.append("%s: the %s marker is centred on (%.1f, %.1f) while the bone it belongs to stands on"
                        " (%.1f, %.1f) - %.1f pixels away (allowed: within %.0f) in this picture"
                        % (label, shape, centre_x, centre_y, wanted[0], wanted[1], distance, CENTRE_TOLERANCE))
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


def a_picture(points, size=(200, 200), colour=(51, 242, 242)):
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
    arm = {"port": port, "pictures": {}, "angles": {}, "display": None, "path": None}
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
        answered("render_frame (%s)" % view, run_operator(port, "render_frame", {"output": target}))
        arm["pictures"][view] = target
    return arm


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
            box = joint_box(picture)
            print("[T220-front] %s: box %s in a %dx%d picture" % (shape, box, picture[0], picture[1]))
            problems += marker_problems("the %s marker in the front view" % shape, picture, shape)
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
                box = joint_box(picture)
                print("[T220-turn] %s from the %s: box %s in a %dx%d picture"
                      % (shape, view, box, picture[0], picture[1]))
                problems += marker_problems("the %s marker from the %s view" % (shape, view), picture, shape)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_selected_marker_is_bigger_than_the_plain_one(self):
        arm = self.arm("circle")
        answered("select_bone", run_operator(arm["port"], "select_bone", {"index": "0"}))
        target = picture_path("t220-circle-selected")
        if os.path.isfile(target):
            os.remove(target)
        answered("render_frame (selected)", run_operator(arm["port"], "render_frame", {"output": target}))
        self.assertTrue(os.path.isfile(target), "the selected arm wrote no picture")
        picture = png_pixels(target)
        plain = family_box(picture, "joint")
        selected = family_box(picture, "selected")
        print("[T220-selected] plain %s, selected %s" % (plain, selected))
        problems = []
        if plain is None:
            problems.append("the picture holds not one pixel of the plain joint family, so nothing can be"
                            " compared with the selected marker")
        if selected is None:
            problems.append("the picture holds not one pixel of the selected family: selecting a bone has to"
                            " draw a marker of its own")
        if problems:
            self.assertEqual(problems, [], "\n".join(problems))
        plain_size = max(plain)
        selected_size = max(selected)
        if selected_size < SELECTED_GROWTH * plain_size:
            problems.append("the selected marker is %d pixel(s) across and the plain one at the same joint is"
                            " %d: the selected one has to be at least %.2f times bigger to stand out"
                            % (selected_size, plain_size, SELECTED_GROWTH))
        self.assertEqual(problems, [], "\n".join(problems))


class TheCriterionCanGoRedTest(unittest.TestCase):
    """反证：把同一份判据喂给画坏了的图（线、偏了、空的），它必须红；喂给画对的图必须绿。"""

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


if __name__ == "__main__":
    unittest.main(verbosity=2)
