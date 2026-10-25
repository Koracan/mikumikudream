#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""视口里整组选中的骨换成"选中"那一族颜色，没选中的仍是"没选中"那一族；主选中画得与同组完全一样。

一台后台宿主（mmdm.exe，不链 Qt，不占窗口冷启动预算）上开一份判据自己写的四根骨模型，打开骨骼叠加层，
三次行点击凑出一组（一次 replace、两次 add，于是最后一次点的那一根是主选中），再让产品写一张离屏帧。
读的是产品自己的两样东西：

* 那一句账：bones / drawn / filtered / circles / squares / line vertices / budget / selected / main bone /
  逻辑与设备像素上的半径 / device pixel ratio / 描边 / 实心半径 / 三族颜色 / 实心几个 / 骨线几条 / IK 几个。
  前三格与"这份资产的字节说了算"的那几个数对齐；"标成选中几根"与"主选中哪一根"是这一票的那两格。
* 那一张图的像素：每根骨的标记中心与伸手范围来自拾取那一条答案（`gizmo_dump` 的 candidates），于是"哪
  几个像素是那个标记"不靠判据自己算投影。选中那几根的标记穿着"选中"那一族颜色，没选中的那一根穿着另一
  族；四根标记一样大——主选中不比同组任何一根大，也不另加圈。它之所以是主选中只因为手柄画在它身上。

判不了：手柄画在谁身上（那一层是手势的，由 test_221 的 TheHandleStandsOnTheMainSelectionTest 判）；标记的
三层与形状（test_220 判）；IK 那条空隙
（test_220 判）。这里判的是"选中换颜色、主选中不换形状"。
"""
import json
import math
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _extra in (HERE, os.path.join(ROOT, "tools")):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

from test_152_one_command_one_png import png_pixels  # noqa: E402
from test_189_the_bone_overlay_of_the_selected_model import (  # noqa: E402
    AXES, PMX_BONE_FLAG_MOVABLE, a_model_out_of, account_of, distances_along, family_box, layer_problems,
    overlay_pixels, repainted, split_of, the_bones_of)
from test_220_the_joint_markers_face_the_camera import the_marker_centres  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t231-whole-selection")

#   四根骨各站一处，彼此离得远：判据不自己算投影，标记中心读拾取那一条答案。
BONES = (("plain", 0x0002 | 0x0008 | 0x0010),
         ("first", 0x0002 | 0x0008 | 0x0010),
         ("second", 0x0002 | 0x0008 | 0x0010),
         ("main", 0x0002 | 0x0008 | 0x0010))
JOINTS = ((-15.0, 10.0, 0.0), (-5.0, 10.0, 0.0), (5.0, 10.0, 0.0), (15.0, 10.0, 0.0))
PLAIN_BONE = 0
CLICKED = (1, 2, 3)
MAIN_BONE = 3
#   参考图给的那三组数（0-255）：未选中、选中、IK 那条空隙。读数照原样报出来，这里对的就是它们。
SPEC_COLOURS = {"marker_colour": (100, 100, 230), "selected_colour": (237, 20, 91)}
#   同一个模型里每根骨的标记一样大：像素量化之内。
SAME_SIZE_PIXELS = 2
#   反证用的一圈：比产品自己报的外半径大这么多像素，画成"选中"那一族的颜色。
BIGGER_BY = 3.0


def fold(text, limit=900):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def answered(label, answer):
    if answer.get("ok") is not True:
        raise AssertionError("%s was refused: %s" % (label, fold(json.dumps(answer))))
    return answer


def state_of(answer):
    """那一条答案自己带着的会话状态：dict（端口把它当 JSON 送）。"""
    cells = (answer or {}).get("data")
    return cells if isinstance(cells, dict) else {}


def the_model():
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "whole-selection.pmx")
    a_model_out_of(list(BONES), [], path, joints=list(JOINTS))
    return path


def run_operator(port, name, params=None):
    return port.ask_json({"op": "run_operator", "operator": name, "context": "invoke",
                          "params": dict(params or {})})


def run_script(port, code):
    return port.ask_json({"op": "run_script", "script": "import mmdm\n" + code})


def expected_of(model):
    """这一次的期望值：资产自己的字节（三条过滤规则与两种形状）+ 这一次点了哪三根。"""
    pmx = the_bones_of(model)
    drawn, left_out = split_of(pmx)
    movable = {bone["name"]: bool(bone["flags"] & PMX_BONE_FLAG_MOVABLE) for bone in pmx["bones"]}
    clicked = [BONES[bone][0] for bone in CLICKED]
    drawn_names = [bone["name"] for bone in pmx["bones"] if bone["name"] in drawn]
    return {"bones": len(pmx["bones"]), "drawn": len(drawn), "filtered": len(left_out),
            "circles": len([name for name in drawn_names if not movable[name]]),
            "squares": len([name for name in drawn_names if movable[name]]),
            "selected": len([name for name in clicked if name in drawn]),
            "main": MAIN_BONE if BONES[MAIN_BONE][0] in drawn else -1}


def expected_problems(label, cells, expected):
    """账上那几格与资产 + 这一次的点击自洽。"""
    if cells is None:
        return ["%s: the run printed no bone-overlay account line at all" % label]
    problems = []
    for name in sorted(expected):
        if cells.get(name) != expected[name]:
            problems.append("%s: the line says %s=%r and this asset with this click order says %r"
                            % (label, name, cells.get(name), expected[name]))
    if not 0 <= cells["selected"] <= cells["drawn"]:
        problems.append("%s: %d bone(s) are marked as selected of the %d this layer draws: a mark outside the"
                        " layer is not a mark" % (label, cells["selected"], cells["drawn"]))
    if (cells["main"] >= 0) != (cells["selected"] >= 1):
        problems.append("%s: %d bone(s) are marked and the main one is %d - the two cells name a main selection"
                        " exactly when the group is not empty" % (label, cells["selected"], cells["main"]))
    if cells["main"] >= cells["bones"]:
        problems.append("%s: the main selection is bone #%d and this skeleton carries %d bone(s)"
                        % (label, cells["main"], cells["bones"]))
    for name, wanted in sorted(SPEC_COLOURS.items()):
        if cells[name] != wanted:
            problems.append("%s: the reading says %s is %r and the reference marker wears %r"
                            % (label, name, cells[name], wanted))
    return problems


def the_family_of(selected):
    """哪一根骨该穿哪一族颜色。"""
    return "selected" if selected else "joint"


def colour_problems(label, picture, centres, cells, selected_bones):
    """每根骨的标记穿着它该穿的那一族，且四根一样大（主选中不比同组任何一根大）。"""
    found = overlay_pixels(picture, (picture[0], picture[1], 0, 0))
    problems = []
    sizes = {}
    for bone, selected in sorted(selected_bones.items()):
        centre = centres[bone][:2]
        family = the_family_of(selected)
        other = "joint" if family == "selected" else "selected"
        #   选中那一族只属于那个标记本身（骨线一直是另一族的颜色），于是它可以量得宽一点：一个画得更大的
        #   标记（主选中被额外加的一圈）也就落在这片里、被下面那条大小的判据抓住。
        window = cells["radius"] + 5.0 if family == "selected" else cells["radius"] + 2.5
        mine = family_box(picture, family, centre, window)
        if mine is None:
            problems.append("%s: bone #%d wears no %r marker around (%.1f, %.1f) at all"
                            % (label, bone, family, centre[0], centre[1]))
            continue
        sizes[bone] = mine
        if abs(mine[0] - 2.0 * cells["radius"]) > SAME_SIZE_PIXELS or \
                abs(mine[1] - 2.0 * cells["radius"]) > SAME_SIZE_PIXELS:
            problems.append("%s: bone #%d's marker is %d x %d pixel(s) and the reading says its outer radius is"
                            " %.1f (a marker of that radius is %.0f across)"
                            % (label, bone, mine[0], mine[1], cells["radius"], 2.0 * cells["radius"]))
        if family == "joint":
            problems += layer_problems("%s: the plain bone #%d" % (label, bone), set(found["joint"]), centre,
                                       cells["radius"], cells["stroke"], cells["inner"], directions=AXES)
        else:
            for direction in AXES:
                steps = distances_along(set(found[family]), centre, direction, int(cells["radius"] + 3))
                #   描边落在 [外半径 − 描边 − 1, 外半径 + 1] 这一段里（一格是像素量化）。
                if not any(cells["radius"] - cells["stroke"] - 1.0 <= step <= cells["radius"] + 1.0
                           for step in steps):
                    problems.append("%s: bone #%d wears the selected colour but nothing of it is out at the"
                                    " marker's edge (%.1f px) along %r: the pixels are at %r"
                                    % (label, bone, cells["radius"], direction, steps))
        near_other = family_box(picture, other, centre, cells["radius"] - 1.0)
        if near_other is not None:
            problems.append("%s: bone #%d also wears the %r colour inside its own marker (%r): a bone wears one"
                            " family, and the selected marker replaces that colour"
                            % (label, bone, other, near_other))
    if len(sizes) == len(selected_bones):
        widest = max(size[0] for size in sizes.values())
        smallest = min(size[0] for size in sizes.values())
        if widest - smallest > SAME_SIZE_PIXELS:
            problems.append("%s: the widest marker is %d pixel(s) across and the narrowest %d: every marker in"
                            " this layer is the same size, the main selection included"
                            % (label, widest, smallest))
    return problems


class TheGroupWearsTheSelectedColourTest(unittest.TestCase):
    """一、二、三、五：一台后台宿主上的一次跑，读同一句账、同一张图与同一份会话状态。"""

    @classmethod
    def setUpClass(cls):
        cls.model = the_model()
        cls.picture_path = os.path.join(TMP, "whole-selection.png")
        if os.path.isfile(cls.picture_path):
            os.remove(cls.picture_path)
        cls.port = PortOnAHostWithNoWindow(label="t231-whole-selection")
        if cls.port.port is None:
            raise AssertionError("the background host opened no control port at all")
        cls.opened = run_script(cls.port, "mmdm.invoke_operator('open_model', path=%r)" % cls.model)
        if cls.opened.get("ok") is not True:
            raise AssertionError("the model never got opened, so there is nothing to draw: %s"
                                 % fold(json.dumps(cls.opened)))
        cls.display = run_operator(cls.port, "render_display",
                                   {"grid": "off", "axes": "off", "gizmo": "off", "bones": "on"})
        cls.clicks = []
        for count, bone in enumerate(CLICKED):
            params = {"row": "bone:%d" % bone}
            if count:
                params["mode"] = "add"
            cls.clicks.append(answered("select_row bone:%d" % bone, run_operator(cls.port, "select_row", params)))
        cls.frame = answered("render_frame", run_operator(cls.port, "render_frame", {"output": cls.picture_path}))
        cls.blob = str(cls.frame.get("text") or "")
        cls.cells = account_of(cls.blob)
        cls.state = state_of(cls.frame)
        cls.found = png_pixels(cls.picture_path) if os.path.isfile(cls.picture_path) else None
        cls.centres = the_marker_centres(cls.model)

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def picture(self):
        self.assertIsNotNone(self.found, "the run wrote no readable picture at %r: %s"
                             % (self.picture_path, fold(self.blob)))
        return self.found

    def selected_bones(self, expected):
        return {bone: bone != PLAIN_BONE for bone in range(len(BONES))}

    def test_the_layer_is_switched_on_for_this_run(self):
        text = str((self.display or {}).get("text") or "")
        self.assertIn("bones=on", text, "the overlay was never switched on for this run, so the picture below"
                      " is a picture of the model without it: %s" % fold(text))
        self.picture()

    def test_the_account_counts_the_marked_group_and_names_the_main_selection(self):
        expected = expected_of(self.model)
        print("[T231-account] %r; expected %r" % (
            {name: self.cells[name] for name in ("drawn", "selected", "main", "radius", "stroke", "inner",
                                                 "device_radius", "dpr", "marker_colour", "selected_colour")}
            if self.cells else None, expected))
        problems = expected_problems("the run with three bones selected", self.cells, expected)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_session_state_agrees_with_the_click_order(self):
        selected = self.state.get("selected_bones")
        main = self.state.get("selected_bone")
        print("[T231-state] selected_bones=%r selected_bone=%r" % (selected, main))
        self.assertEqual(main, MAIN_BONE, "the session's own main selection is %r and the last bone clicked was"
                         " %d: the two readings of this run have to agree" % (main, MAIN_BONE))
        wanted = [BONES[bone][0] for bone in CLICKED]
        self.assertEqual(selected, wanted, "the session's identity array is %r and the click order was %r"
                         % (selected, wanted))

    def test_the_group_wears_the_selected_colour_and_the_plain_bone_does_not(self):
        expected = expected_of(self.model)
        picture = self.picture()
        found = overlay_pixels(picture, (picture[0], picture[1], 0, 0))
        print("[T231-picture] families %r; boxes %r"
              % ({name: len(found[name]) for name in sorted(found)},
                 {bone: family_box(picture, the_family_of(bone != PLAIN_BONE), self.centres[bone][:2],
                                   self.cells["radius"] + 2.5) for bone in sorted(self.centres)}))
        problems = colour_problems("the picture of three selected bones", picture, self.centres, self.cells,
                                   {bone: bone != PLAIN_BONE for bone in range(len(BONES))})
        if self.cells is not None and self.cells["selected"] != expected["selected"]:
            problems.append("the line marks %d bone(s) and %d were clicked"
                            % (self.cells["selected"], expected["selected"]))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_one_selected_bone_is_both_the_group_and_the_main_one(self):
        """五：把组缩回一根，那一根既是"选中"又是"主选中"，画得与刚才同组里任何一根一样。"""
        if self.cells is None:
            self.fail("the first frame printed no account line:\n%s" % fold(self.blob))
        answered("select_row bone:%d" % MAIN_BONE, run_operator(self.port, "select_row",
                                                               {"row": "bone:%d" % MAIN_BONE}))
        target = os.path.join(TMP, "one-selected.png")
        if os.path.isfile(target):
            os.remove(target)
        frame = answered("render_frame (one bone)", run_operator(self.port, "render_frame", {"output": target}))
        cells = account_of(str(frame.get("text") or ""))
        expected = expected_of(self.model)
        expected["selected"] = 1
        expected["main"] = MAIN_BONE
        print("[T231-one] %r; expected %r" % (cells and {name: cells[name] for name in ("selected", "main")},
                                             expected))
        problems = expected_problems("the run with one bone selected", cells, expected)
        self.assertTrue(os.path.isfile(target), "the one-bone arm wrote no picture")
        picture = png_pixels(target)
        problems += colour_problems("the picture of one selected bone", picture, self.centres, cells,
                                    {bone: bone == MAIN_BONE for bone in range(len(BONES))})
        self.assertEqual(problems, [], "\n".join(problems))


def a_ring(centre, radius):
    """半径这一圈上的像素。"""
    points = set()
    for step in range(360):
        turn = 2.0 * math.pi * step / 360.0
        points.add((int(round(centre[0] + radius * math.cos(turn))), int(round(centre[1] + radius * math.sin(turn)))))
    return sorted(points)


class TheCriterionCanGoRedTest(unittest.TestCase):
    """成对：把产品自己写出的那张图的字节或它那一句账改掉，同一份判据必须红。"""

    @classmethod
    def setUpClass(cls):
        cls.model = the_model()
        cls.picture_path = os.path.join(TMP, "pairing.png")
        if os.path.isfile(cls.picture_path):
            os.remove(cls.picture_path)
        cls.port = PortOnAHostWithNoWindow(label="t231-pairing")
        run_script(cls.port, "mmdm.invoke_operator('open_model', path=%r)" % cls.model)
        run_operator(cls.port, "render_display", {"grid": "off", "axes": "off", "gizmo": "off", "bones": "on"})
        for count, bone in enumerate(CLICKED):
            params = {"row": "bone:%d" % bone}
            if count:
                params["mode"] = "add"
            run_operator(cls.port, "select_row", params)
        cls.frame = run_operator(cls.port, "render_frame", {"output": cls.picture_path})
        cls.blob = str(cls.frame.get("text") or "")
        cls.cells = account_of(cls.blob)
        cls.found = png_pixels(cls.picture_path) if os.path.isfile(cls.picture_path) else None
        cls.centres = the_marker_centres(cls.model)

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def green_control(self):
        """正控：这一跑本身是绿的，否则下面那几条红的什么也证明不了。"""
        self.assertIsNotNone(self.cells, "this run printed no account line at all: %s" % fold(self.blob))
        self.assertIsNotNone(self.found, "this run wrote no readable picture at %r" % self.picture_path)
        self.assertEqual(expected_problems("the real run", self.cells, expected_of(self.model)), [],
                         "the real run is already red, so a doctored copy proves nothing")
        self.assertEqual(colour_problems("the real picture", self.found, self.centres, self.cells,
                                         {bone: bone != PLAIN_BONE for bone in range(len(BONES))}), [],
                         "the real picture is already red, so a doctored copy proves nothing")

    def test_a_reading_that_names_the_wrong_numbers_is_caught(self):
        self.green_control()
        broken = (("the group one bone smaller", self.blob.replace(", selected %d," % self.cells["selected"],
                                                                 ", selected %d," % (self.cells["selected"] - 1), 1)),
                  ("the main selection moved to a bone nobody clicked",
                   self.blob.replace(", main bone %d" % self.cells["main"], ", main bone %d" % PLAIN_BONE, 1)),
                  ("more bones marked than drawn", self.blob.replace(", selected %d," % self.cells["selected"],
                                                                    ", selected %d," % (self.cells["drawn"] + 1), 1)),
                  ("the selected colour swapped for another", self.blob.replace(
                      "selected colour (%d, %d, %d)" % SPEC_COLOURS["selected_colour"],
                      "selected colour (20, 200, 20)", 1)))
        for label, doctored in broken:
            with self.subTest(doctored=label):
                self.assertNotEqual(doctored, self.blob, "the criterion could not even build the counter-proof"
                                    " (%s)" % label)
                self.assertTrue(expected_problems("the doctored line (%s)" % label, account_of(doctored),
                                                  expected_of(self.model)),
                                "the criterion stayed green on a line whose %s was changed: it is not judging"
                                " the cells it names" % label)

    def test_a_picture_that_tints_the_plain_bone_is_caught(self):
        self.green_control()
        centre = self.centres[PLAIN_BONE][:2]
        ring = a_ring(centre, self.cells["radius"] - 1.0)
        doctored = repainted(self.found, ring, (237, 20, 91))
        problems = colour_problems("the picture with the plain bone tinted", doctored, self.centres, self.cells,
                                   {bone: bone != PLAIN_BONE for bone in range(len(BONES))})
        self.assertTrue(problems, "a picture with the bone nobody selected painted in the selected colour stayed"
                                  " green: the criterion is not judging which bones wear which colour")

    def test_a_picture_whose_main_marker_is_bigger_is_caught(self):
        self.green_control()
        centre = self.centres[MAIN_BONE][:2]
        bigger = a_ring(centre, self.cells["radius"] + BIGGER_BY)
        doctored = repainted(self.found, bigger, (237, 20, 91))
        problems = colour_problems("the picture whose main marker is bigger", doctored, self.centres, self.cells,
                                   {bone: bone != PLAIN_BONE for bone in range(len(BONES))})
        self.assertTrue(problems, "a picture whose main selection wears a bigger ring stayed green: the"
                                  " criterion is not judging that the main selection is drawn like the rest")

    def test_a_picture_that_leaves_one_selected_bone_plain_is_caught(self):
        self.green_control()
        one = CLICKED[0]
        centre = self.centres[one][:2]
        ring = a_ring(centre, self.cells["radius"] - 1.0)
        doctored = repainted(self.found, ring, (100, 100, 230))
        problems = colour_problems("the picture with one selected bone left plain", doctored, self.centres,
                                   self.cells, {bone: bone != PLAIN_BONE for bone in range(len(BONES))})
        self.assertTrue(problems, "a picture that leaves one of the selected bones in the plain colour stayed"
                                  " green: the criterion is not judging that every selected bone changes colour")


if __name__ == "__main__":
    unittest.main(verbosity=2)
