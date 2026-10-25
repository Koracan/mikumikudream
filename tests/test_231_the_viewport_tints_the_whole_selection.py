#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""视口里整组选中的骨都换成"选中"那一档，主选中那一根在同一档上画得更大。

一台后台宿主（mmdm.exe，不链 Qt，不占窗口冷启预算）上开一份判据自己写的四根骨模型，打开骨骼叠加层，
三次行点击凑出一组（一次 replace、两次 add，于是最后一次点的那一根是主选中），再让产品写一张离屏帧。
读的是产品自己的两样东西：

* 装配自己那一句账：bones / drawn / filtered / circles / squares / line vertices / budget /
  selected / main bone。前五格与"这份资产的字节说了算"的那几个数对齐（可见、可操作、不是物理骨骼、
  能不能平移），后两格是这一票新加的：标成"选中"那一档的骨头数，与其中哪一根是主选中。
* 那一张图的视口像素：关节那一族、选中那一族各在哪儿、各有几个标记、主选中那个标记比同组的另外两个
  大多少。账上那两格与图里数出来的两格互相钉住（"标成选中的"与"没标的"加起来是画出来的骨数）。

四根骨各站在自己的高度上：两根同高（10），一根高 16、一根高 6。图里那一排骨与哪一根骨的对应不靠
左右，靠"哪一排骨站了两根"（资产说只有那两根同高）与"另外两个单根离它多远"（6 比 4 远）：于是
"没被选中的那一根"与"主选中那一根"都从产品自己的读数里点得出来，判据不自己算一次投影。

判不了：标记是用线画的圆与方（test_220 判）、别的颜色（三族色相由 test_189 判）、真窗口那一份读数
与像素（test_189 在窗口里读）；这里判的是同一批装配结果在一张离屏帧上的样子，而"这一批就是窗口上传的
那一批"由 test_152 / test_189 判。
"""
import json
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
    BACKGROUND, a_model_out_of, kinds_of, overlay_pixels, split_of, the_bones_of)
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t231-whole-selection")

#   四根骨各站的高度：两根同高（10），另外两根各高一格、各低一格，6 比 4 远 —— 于是"哪一排骨站了两根"
#   加上"另一个单根离它多远"就够把四根骨认出来，判据不必自己算一次投影。
BONES = (("plain", 0x0002 | 0x0008 | 0x0010),
         ("first", 0x0002 | 0x0008 | 0x0010),
         ("second", 0x0002 | 0x0008 | 0x0010),
         ("main", 0x0002 | 0x0008 | 0x0010))
JOINTS = ((-8.0, 16.0, 0.0), (-4.0, 10.0, 0.0), (0.0, 10.0, 0.0), (4.0, 6.0, 0.0))
PLAIN_BONE = 0
CLICKED = (1, 2, 3)
MAIN_BONE = 3
#   两个单根离"两根那一排"的距离：资产说 6 与 4（1.5 倍），画到图上还要看得出这个比例。
APART_RATIO = 1.2
#   一个标记在视口里是几十个像素；一个偶然的像素不是一个标记。
MARK_PIXELS_MIN = 12
#   两个标记画在同一根骨上：中心差几个像素以内。
PLACED_TOLERANCE = 6.0
#   主选中那个标记比同组另外两个至少大这么多才算"另一处可见差别"。
GROWTH = 1.25
#   切标记时行内 / 行间空出多少像素算两段。
RUN_GAP = 6
#   反证用的两种颜色：一像素属于"选中"那一族，或就是背景。
TINT_COLOUR = (255, 38, 217)

#   产品自己那句话里的那几格：前五格与资产对齐，最后两格是这一票新加的（标成选中的骨头数、主选中）。
ACCOUNT = (r"bone overlay[^\n]*?bones (?P<bones>\d+), drawn (?P<drawn>\d+), filtered (?P<filtered>\d+), "
           r"circles (?P<circles>\d+), squares (?P<squares>\d+), line vertices (?P<vertices>\d+), "
           r"budget (?P<budget>\d+), selected (?P<selected>\d+), main bone (?P<main>-?\d+)")


def fold(text, limit=900):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def answered(label, answer):
    if answer.get("ok") is not True:
        raise AssertionError("%s was refused: %s" % (label, fold(json.dumps(answer))))
    return answer


def state_of(answer):
    """那一条答案自己带着的会话状态：dict（端口把它当 JSON 送）或一串 JSON（两种写法都认）。"""
    cells = (answer or {}).get("data")
    if isinstance(cells, dict):
        return cells
    if isinstance(cells, str) and cells.strip():
        try:
            parsed = json.loads(cells)
        except ValueError:
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


def account_of(text):
    """产品那句账 -> {bones, drawn, filtered, circles, squares, vertices, budget, selected, main}（没有那句账时是 None）。"""
    import re
    match = re.search(ACCOUNT, text or "")
    if match is None:
        return None
    cells = match.groupdict()
    return {name: int(value) for name, value in cells.items()}


def runs(values, gap=RUN_GAP):
    """一串坐标切成的几段（段与段之间至少空 gap）：[(最小, 最大), ...]。"""
    out = []
    for value in sorted(set(values)):
        if out and value - out[-1][1] <= gap:
            out[-1][1] = value
        else:
            out.append([value, value])
    return [(low, high) for low, high in out]


def marks_of(points):
    """一族的像素切成一个个标记：先按行切，行内再按 x 切。

    -> [{"row": (上, 下), "x": (左, 右), "pixels": 几个像素, "x_centre": .., "y_centre": ..}]
    """
    found = []
    for top, bottom in runs([y for _x, y in points]):
        band = [(x, y) for x, y in points if top <= y <= bottom]
        for left, right in runs([x for x, _y in band]):
            here = [(x, y) for x, y in band if left <= x <= right]
            if not here:
                continue
            found.append({"row": (top, bottom), "x": (left, right), "pixels": len(here),
                          "x_centre": (left + right) / 2.0, "y_centre": (top + bottom) / 2.0,
                          "width": right - left + 1})
    return found


def families_of(picture):
    return overlay_pixels(picture, (picture[0], picture[1], 0, 0))


def apart(a, b):
    return ((a["x_centre"] - b["x_centre"]) ** 2 + (a["y_centre"] - b["y_centre"]) ** 2) ** 0.5


def the_rows(joints):
    """关节标记按行分组：{行: [标记, ...]}。"""
    by_row = {}
    for mark in joints:
        by_row.setdefault(mark["row"], []).append(mark)
    return by_row


def row_middle(row):
    return (row[0] + row[1]) / 2.0


def where_the_bones_are(joints):
    """四根骨的四个关节标记 -> (没被选中那一根, 主选中那一根, 问题)。

    两根同高那一排是唯一的"两个标记"那一排；另外两排各站一根。资产把没被选中那一根放在离那排 6 个
    单位、主选中那一根 4 个单位，于是离得远的那个单根是前者，近的是后者。
    """
    by_row = the_rows(joints)
    counts = sorted(len(marks) for marks in by_row.values())
    if counts != [1, 1, 2]:
        return None, None, ["the four joint marks do not stand as two on one row and one on each of the other"
                            " two rows (row sizes %r): which bone is which cannot be read off this picture"
                            % (counts,)]
    pair = [row for row, marks in by_row.items() if len(marks) == 2][0]
    singles = [(row, marks[0]) for row, marks in by_row.items() if len(marks) == 1]
    middle = row_middle(pair)
    far = max(singles, key=lambda item: abs(row_middle(item[0]) - middle))
    near = min(singles, key=lambda item: abs(row_middle(item[0]) - middle))
    far_apart = abs(row_middle(far[0]) - middle)
    near_apart = abs(row_middle(near[0]) - middle)
    problems = []
    if not far_apart > APART_RATIO * near_apart:
        problems.append("the two single rows stand %.0f and %.0f pixel(s) away from the row that carries two,"
                        " and this model puts them 6 and 4 units apart (%.2f times): which one is the plain bone"
                        " cannot be read off the picture" % (far_apart, near_apart,
                                                             float(max(far_apart, near_apart)) / max(1.0, min(far_apart, near_apart))))
    return far, near, problems


def picture_problems(label, picture, drawn, selected_count):
    """图上那两族：整组都换了颜色、没选中的一根都没换、主选中那个更大；标记数与账上那两格自洽。"""
    found = families_of(picture)
    joints = marks_of(found["joint"])
    tinted = marks_of(found["selected"])
    problems = []
    if len(joints) != drawn:
        problems.append("%s: the joint family is cut into %d mark(s) and this model draws %d bone(s) in this"
                        " layer: one marker per drawn bone is what the picture has to show"
                        % (label, len(joints), drawn))
        return problems
    for mark in joints:
        if mark["pixels"] < MARK_PIXELS_MIN:
            problems.append("%s: a joint mark holds %d pixel(s) and a marker of this layer is at least %d"
                            % (label, mark["pixels"], MARK_PIXELS_MIN))
    plain, primary, which = where_the_bones_are(joints)
    problems += which
    if problems:
        return problems
    plain_row = plain[0]
    # 一、没被选中那一根那一排：一个"选中"像素都没有。
    on_the_plain_row = [(x, y) for x, y in found["selected"] if plain_row[0] <= y <= plain_row[1]]
    if on_the_plain_row:
        problems.append("%s: the bone that is not selected carries %d pixel(s) of the selected family around it"
                        " (rows %d..%d): only the selected bones change colour"
                        % (label, len(on_the_plain_row), plain_row[0], plain_row[1]))
    # 二、整组都换了颜色：每一个"选中"标记都画在一根骨上，且一个不少。
    if len(tinted) != selected_count:
        problems.append("%s: the selected family is cut into %d mark(s) and %d bone(s) are selected: every"
                        " selected bone wears one, and no other bone wears one"
                        % (label, len(tinted), selected_count))
    for mark in tinted:
        if mark["pixels"] < MARK_PIXELS_MIN:
            problems.append("%s: a marker of the selected family holds %d pixel(s) (a marker of this layer is"
                            " at least %d)" % (label, mark["pixels"], MARK_PIXELS_MIN))
            continue
        nearest = min(joints, key=lambda joint: apart(joint, mark))
        if apart(nearest, mark) > PLACED_TOLERANCE:
            problems.append("%s: a marker of the selected family is centred on (%.1f, %.1f) and the nearest"
                            " joint stands (%.1f, %.1f) - %.1f pixel(s) away (allowed: within %.0f), so it is"
                            " drawn on no bone at all"
                            % (label, mark["x_centre"], mark["y_centre"], nearest["x_centre"],
                               nearest["y_centre"], apart(nearest, mark), PLACED_TOLERANCE))
    if problems:
        return problems
    # 三、主选中那一根另有一处可见差别：同一档颜色，画得比同组另外两个都大。
    main_mark = primary[1]
    nearest = min(tinted, key=lambda mark: apart(main_mark, mark))
    if apart(nearest, main_mark) > PLACED_TOLERANCE:
        problems.append("%s: the marker of the main selection stands (%.1f, %.1f) and no marker of the selected"
                        " family is drawn there (nearest is %.1f pixel(s) away): the main selection has to be in"
                        " the selected tier too"
                        % (label, main_mark["x_centre"], main_mark["y_centre"], apart(nearest, main_mark)))
        return problems
    others = [mark for mark in tinted if mark is not nearest]
    #   一组只有一根时没有"同组另外几个"可比：那一根既是"选中"又是主选中，这里只判它确实是那根。
    if not others:
        return problems
    widest_other = max(mark["width"] for mark in others)
    if nearest["width"] < GROWTH * widest_other:
        problems.append("%s: the main selection's marker is %d pixel(s) across and the widest other selected"
                        " one is %d: the main one has to be at least %.2f times bigger to stand out of the group"
                        % (label, nearest["width"], widest_other, GROWTH))
    return problems


def account_problems(label, cells, expected):
    """账上那两格（标成选中的骨头数、主选中）与资产 + 这一次的点击自洽，并且与画出来的骨数自洽。"""
    problems = []
    if cells is None:
        return ["%s: the run printed no line naming its bones / drawn / filtered / circles / squares / line"
                " vertices / budget / selected / main bone" % label]
    for name in sorted(expected):
        if name not in cells:
            problems.append("%s: the line names no %r cell (it says %r)" % (label, name, cells))
    if problems:
        return problems
    for name in sorted(expected):
        if cells[name] != expected[name]:
            problems.append("%s: the line says %s=%d and this asset with this click order says %d"
                            % (label, name, cells[name], expected[name]))
    if not 0 <= cells["selected"] <= cells["drawn"]:
        problems.append("%s: %d bone(s) are marked as selected of the %d this layer draws: a mark outside the"
                        " layer is not a mark" % (label, cells["selected"], cells["drawn"]))
    if (cells["main"] >= 0) != (cells["selected"] >= 1):
        problems.append("%s: %d bone(s) are marked and the main one is %d - the two cells have to name a main"
                        " selection exactly when the group is not empty" % (label, cells["selected"], cells["main"]))
    if cells["main"] >= cells["bones"]:
        problems.append("%s: the main selection is bone #%d and this skeleton carries %d bone(s)"
                        % (label, cells["main"], cells["bones"]))
    if cells["selected"] + (cells["drawn"] - cells["selected"]) != cells["drawn"]:
        problems.append("%s: the marked and the unmarked bones do not add up to the %d bone(s) this layer draws"
                        % (label, cells["drawn"]))
    return problems


def agreement_problems(label, cells, picture, drawn, selected_count):
    """账上那两格与图里数出来的两格：标成选中的几条、没标的几条，一起是画出来的那几条。"""
    found = families_of(picture)
    joints = marks_of(found["joint"])
    tinted = marks_of(found["selected"])
    problems = []
    if cells is None:
        return ["%s: there is no account line to reconcile the picture with" % label]
    if len(tinted) != cells["selected"]:
        problems.append("%s: the line says %d bone(s) are marked as selected and the picture shows %d selected"
                        " marker(s)" % (label, cells["selected"], len(tinted)))
    untinted = 0
    for joint in joints:
        if min(apart(joint, mark) for mark in tinted) > PLACED_TOLERANCE:
            untinted += 1
    if untinted != cells["drawn"] - cells["selected"]:
        problems.append("%s: the picture holds %d joint marker(s) wearing no selected marker, and the line says"
                        " %d of the %d it draws are not selected"
                        % (label, untinted, cells["drawn"] - cells["selected"], cells["drawn"]))
    if cells["selected"] != selected_count:
        problems.append("%s: the line marks %d bone(s) and %d were clicked" % (label, cells["selected"], selected_count))
    if drawn != len(joints):
        problems.append("%s: the picture holds %d joint marker(s) and the layer draws %d bone(s)"
                        % (label, len(joints), drawn))
    return problems


def picture_path(name):
    os.makedirs(TMP, exist_ok=True)
    return os.path.join(TMP, name)


def the_model():
    path = picture_path("whole-selection.pmx")
    a_model_out_of(list(BONES), [], path, joints=list(JOINTS))
    return path


def run_operator(port, name, params=None):
    return port.ask_json({"op": "run_operator", "operator": name, "context": "invoke",
                          "params": dict(params or {})})


def run_script(port, code):
    return port.ask_json({"op": "run_script", "script": "import mmdm\n" + code})


class TheGroupWearsTheSelectedTierAndTheMainOneStandsOut(unittest.TestCase):
    """一、二、三、五：一台后台宿主上的一次跑，读同一句账、同一张图与同一份会话状态。"""

    @classmethod
    def setUpClass(cls):
        cls.model = the_model()
        cls.picture = picture_path("whole-selection.png")
        if os.path.isfile(cls.picture):
            os.remove(cls.picture)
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
        cls.frame = answered("render_frame", run_operator(cls.port, "render_frame", {"output": cls.picture}))
        cls.blob = str(cls.frame.get("text") or "")
        cls.cells = account_of(cls.blob)
        cls.state = state_of(cls.frame)
        cls.found = png_pixels(cls.picture) if os.path.isfile(cls.picture) else None

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def expected(self):
        """这一次的期望值：资产自己的字节（三条过滤规则与两种形状）+ 这一次点了哪三根。"""
        pmx = the_bones_of(self.model)
        drawn, left_out = split_of(pmx)
        circles, squares = kinds_of(pmx)
        clicked = [BONES[bone][0] for bone in CLICKED]
        return {"bones": len(pmx["bones"]), "drawn": len(drawn), "filtered": len(left_out),
                "circles": len(circles), "squares": len(squares),
                "selected": len([name for name in clicked if name in drawn]),
                "main": MAIN_BONE if BONES[MAIN_BONE][0] in drawn else -1}

    def test_the_layer_is_switched_on_for_this_run(self):
        text = str((self.display or {}).get("text") or "")
        self.assertIn("bones=on", text, "the overlay was never switched on for this run, so the picture below"
                      " is a picture of the model without it: %s" % fold(text))
        self.assertIsNotNone(self.found, "the run wrote no readable picture at %r: %s"
                             % (self.picture, fold(self.blob)))

    def test_the_account_counts_the_marked_group_and_names_the_main_selection(self):
        expected = self.expected()
        print("[T231-account] %s; expected %s" % (self.cells, expected))
        problems = account_problems("the run with three bones selected", self.cells, expected)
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

    def test_the_whole_group_is_tinted_and_the_main_one_is_bigger(self):
        expected = self.expected()
        found = families_of(self.found)
        print("[T231-picture] joint marks %r; selected marks %r"
              % ([(mark["row"], mark["x"], mark["width"]) for mark in marks_of(found["joint"])],
                 [(mark["row"], mark["x"], mark["width"]) for mark in marks_of(found["selected"])]))
        problems = picture_problems("the picture of three selected bones", self.found,
                                    expected["drawn"], expected["selected"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_account_and_the_picture_count_the_same_bones(self):
        expected = self.expected()
        problems = agreement_problems("the account and the picture", self.cells, self.found,
                                      expected["drawn"], expected["selected"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_one_selected_bone_is_both_the_group_and_the_main_one(self):
        """五：把组缩回一根，那一根既是"选中"又是"主选中"。"""
        answered("select_row bone:%d" % MAIN_BONE, run_operator(self.port, "select_row",
                                                               {"row": "bone:%d" % MAIN_BONE}))
        target = picture_path("one-selected.png")
        if os.path.isfile(target):
            os.remove(target)
        frame = answered("render_frame (one bone)", run_operator(self.port, "render_frame", {"output": target}))
        cells = account_of(str(frame.get("text") or ""))
        expected = self.expected()
        expected["selected"] = 1
        expected["main"] = MAIN_BONE
        print("[T231-one] %s; expected %s" % (cells, expected))
        problems = account_problems("the run with one bone selected", cells, expected)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertTrue(os.path.isfile(target), "the one-bone arm wrote no picture")
        picture = png_pixels(target)
        problems = picture_problems("the picture of one selected bone", picture, expected["drawn"], 1)
        self.assertEqual(problems, [], "\n".join(problems))


def repainted(picture, points, colour):
    """把这一批像素里那几个点改写成另一个颜色（反证：改盘上那一张图的字节）。"""
    width, height, channels, data = picture
    out = bytearray(data)
    for x, y in points:
        if not (0 <= x < width and 0 <= y < height):
            continue
        at = (y * width + x) * channels
        out[at], out[at + 1], out[at + 2] = colour
    return (width, height, channels, out)


def a_ring(centre, radius):
    """半径这一圈上的像素（一个朝相机的标记就是这个形状）。"""
    import math
    points = set()
    for step in range(360):
        turn = 2.0 * math.pi * step / 360.0
        points.add((int(round(centre[0] + radius * math.cos(turn))),
                    int(round(centre[1] + radius * math.sin(turn)))))
    return sorted(points)


class TheCriteriaCanGoRedTest(unittest.TestCase):
    """成对：把产品自己的读数或它写出的那张图的字节改掉，同一份判据必须红。"""

    @classmethod
    def setUpClass(cls):
        cls.model = the_model()
        cls.picture = picture_path("pairing.png")
        if os.path.isfile(cls.picture):
            os.remove(cls.picture)
        cls.port = PortOnAHostWithNoWindow(label="t231-pairing")
        run_script(cls.port, "mmdm.invoke_operator('open_model', path=%r)" % cls.model)
        run_operator(cls.port, "render_display", {"grid": "off", "axes": "off", "gizmo": "off", "bones": "on"})
        for count, bone in enumerate(CLICKED):
            params = {"row": "bone:%d" % bone}
            if count:
                params["mode"] = "add"
            run_operator(cls.port, "select_row", params)
        cls.frame = run_operator(cls.port, "render_frame", {"output": cls.picture})
        cls.blob = str(cls.frame.get("text") or "")
        cls.cells = account_of(cls.blob)
        cls.found = png_pixels(cls.picture) if os.path.isfile(cls.picture) else None

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def expected(self):
        pmx = the_bones_of(self.model)
        drawn, left_out = split_of(pmx)
        circles, squares = kinds_of(pmx)
        clicked = [BONES[bone][0] for bone in CLICKED]
        return {"bones": len(pmx["bones"]), "drawn": len(drawn), "filtered": len(left_out),
                "circles": len(circles), "squares": len(squares),
                "selected": len([name for name in clicked if name in drawn]),
                "main": MAIN_BONE}

    def green_control(self):
        """正控：这一跑本身是绿的，否则下面那几条红的什么也证明不了。"""
        self.assertIsNotNone(self.cells, "this run printed no account line at all: %s" % fold(self.blob))
        self.assertIsNotNone(self.found, "this run wrote no readable picture at %r" % self.picture)
        self.assertEqual(account_problems("the real run", self.cells, self.expected()), [],
                         "the real run is already red, so a doctored copy proves nothing")
        self.assertEqual(picture_problems("the real picture", self.found, self.expected()["drawn"],
                                          self.expected()["selected"]), [],
                         "the real picture is already red, so a doctored copy proves nothing")

    def test_a_reading_that_names_the_wrong_numbers_is_caught(self):
        self.green_control()
        broken = (("the group one bone smaller", self.blob.replace(", selected %d," % self.cells["selected"],
                                                                 ", selected %d," % (self.cells["selected"] - 1), 1)),
                  ("the main selection moved to a bone nobody clicked", self.blob.replace(
                      ", main bone %d" % self.cells["main"], ", main bone %d" % PLAIN_BONE, 1)),
                  ("more bones marked than drawn", self.blob.replace(", selected %d," % self.cells["selected"],
                                                                    ", selected %d," % (self.cells["drawn"] + 1), 1)))
        for label, doctored in broken:
            with self.subTest(doctored=label):
                self.assertNotEqual(doctored, self.blob, "the criterion could not even build the counter-proof"
                                    " (%s)" % label)
                self.assertTrue(account_problems("the doctored line (%s)" % label, account_of(doctored),
                                                 self.expected()),
                                "the criterion stayed green on a line whose %s was changed: it is not judging"
                                " the two cells this ticket adds" % label)

    def test_a_picture_that_tints_the_plain_bone_is_caught(self):
        self.green_control()
        joints = marks_of(families_of(self.found)["joint"])
        plain, _primary, problems = where_the_bones_are(joints)
        self.assertEqual(problems, [], "the real picture cannot be read, so a doctored copy proves nothing")
        ring = a_ring((plain[1]["x_centre"], plain[1]["y_centre"]), plain[1]["width"] / 2.0)
        doctored = repainted(self.found, ring, TINT_COLOUR)
        problems = picture_problems("the picture with the plain bone tinted", doctored,
                                    self.expected()["drawn"], self.expected()["selected"])
        self.assertTrue(problems, "a picture with the bone nobody selected painted in the selected colour stayed"
                                  " green: the criterion is not judging which bones are marked")

    def test_a_picture_whose_main_marker_is_not_bigger_is_caught(self):
        self.green_control()
        known = self.expected()
        joints = marks_of(families_of(self.found)["joint"])
        _plain, primary, problems = where_the_bones_are(joints)
        self.assertEqual(problems, [], "the real picture cannot be read, so a doctored copy proves nothing")
        tinted = marks_of(families_of(self.found)["selected"])
        main = min(tinted, key=lambda mark: apart(primary[1], mark))
        #   主选中那个标记缩到同组另外两个那么大：把外圈那一段擦回背景色。
        others = [mark["width"] for mark in tinted if mark is not main]
        keep = max(others) / 2.0 if others else main["width"] / 2.0
        erase = [(x, y) for x, y in families_of(self.found)["selected"]
                 if ((x - main["x_centre"]) ** 2 + (y - main["y_centre"]) ** 2) ** 0.5 > keep]
        doctored = repainted(self.found, erase, BACKGROUND)
        problems = picture_problems("the picture whose main marker is no bigger", doctored,
                                    known["drawn"], known["selected"])
        self.assertTrue(problems, "a picture whose main selection is the same size as the rest of the group"
                                  " stayed green: the criterion is not judging that visible difference")

    def test_a_picture_that_leaves_one_selected_bone_untinted_is_caught(self):
        self.green_control()
        known = self.expected()
        found = families_of(self.found)
        tinted = marks_of(found["selected"])
        self.assertGreaterEqual(len(tinted), 2, "the real picture holds fewer than two selected markers")
        one = tinted[0]
        erase = [(x, y) for x, y in found["selected"]
                 if ((x - one["x_centre"]) ** 2 + (y - one["y_centre"]) ** 2) ** 0.5 <= one["width"]]
        doctored = repainted(self.found, erase, BACKGROUND)
        problems = picture_problems("the picture with one selected bone left plain", doctored,
                                    known["drawn"], known["selected"])
        self.assertTrue(problems, "a picture that leaves one of the selected bones in the joint colour stayed"
                                  " green: the criterion is not judging that every selected bone changes colour")


if __name__ == "__main__":
    unittest.main(verbosity=2)
