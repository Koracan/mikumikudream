#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""视口拾取点的是画出来的那些标记：点在那个标记的圆里就选中那根骨，点在所有标记之外就一根都不选。

判的是两件产品面之间的一致性，不是源码里的某个数：一条命令（render_frame --bones on）画出叠加层，
另一条命令（gizmo_dump 的 pick）读同一个模型、同一个相机、同一批像素。拾取自己报出每根骨的标记中心与
伸手范围（候选里那两个数），判定就是"投影后的圆心 + 那个像素半径"。于是

* 画出来那一圈就在拾取说的那个半径上：按拾取报的中心往外走，多数方向上都在它报的那个伸手范围上有这一族
  的像素（画出来的就是点得到的，半径只有一处来源）；
* 点在一个标记的圆心，gizmo_dump 选中的就是那根骨（名字、来源 "marker"、像素距离不超出那个伸手范围）；
* 点在离每个标记都超过它的伸手范围（这里留 8 像素）的空白处，读数说什么都没选中——旧产品在同一条像素上
  会经由"影响顶点的包围盒"选中大腿/头颅那一根，红的时候那句点名就是它；
* 两个标记落在同一个像素上时，选中离相机近的那一个：一份自造的两根骨模型（同一 x/y、不同 z）让两个标记
  完全重合，期望值来自资产里的关节位置与产品自报的相机；
* 选中一根骨不改变任何一个标记的伸手范围：同一对像素上再拾取一次，候选里每根骨的 marker_reach 一模一样
  （"选中那一根画得更大"那一套退掉了，这一条就是它的反证）。

每一条都带产品级反证：把答案里那个骨名换成另一根画出来的骨、把候选里的伸手范围改掉，判据必须红。

射程：判不了标记的三层与颜色（test_220 与 test_189 判）；空白按一下之后会话的选择被清空由 test_201 /
test_202 判，这里只判拾取读数"没有选中任何骨"。
"""
import json
import math
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _extra in (HERE, os.path.join(ROOT, "tools")):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

from test_13_gui_shell import gui_environment, text_of  # noqa: E402
from test_28_gui_screenshot import png_pixels  # noqa: E402
from test_189_the_bone_overlay_of_the_selected_model import (  # noqa: E402
    account_of, a_model_out_of, distances_along, overlay_pixels)
from ground_truth import require_miku  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t221-pick-marker")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
VIEWPORT = (1280, 800)
FRAME = 0
TRAINING_PIXEL = (VIEWPORT[0] // 2, VIEWPORT[1] - 4)

INJECTIONS = ("MMDM_PICK_IGNORE_MARKER", "MMDM_PICK_NEAREST_BONE")

#   用户报的那条像素：离开它最近的标记还有三十多像素。判据先量一遍它的空白，再判它上面什么都没被选中。
SYMPTOM_PIXEL = (600, 150)
#   画出来的那一圈就在拾取说的半径上：二十四个方向上至少有这么多对得上（像素量化）。
RING_DIRECTIONS = 24
RING_COVERAGE = 0.85
#   一圈的像素离开它报的那个伸手范围几个像素以内算对得上。
RING_TOLERANCE = 1.5
#   这个像素离开每个标记还要留出的余量：小于它就是"贴着标记"，判不了空白。
EMPTY_MARGIN = 8.0
#   一个标记在图上量出来的半径上下界：小到不像一个标记、大到不是一根骨的东西。
RING_MIN = 4
RING_MAX = 40

MOVABLE = 0x0002 | 0x0004 | 0x0008 | 0x0010


def run_cli(*argv):
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("%s is missing; build it: mise run build" % CLI)
    env = dict(os.environ)
    env["PATH"] = gui_environment().qt_bin + os.pathsep + env.get("PATH", "")
    for injection in INJECTIONS:
        env.pop(injection, None)
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


def gizmo_dump(name, ops, model=None):
    path = os.path.join(TMP, name)
    if os.path.exists(path):
        os.remove(path)
    argv = ["gizmo_dump", "--output", path, "--model", model or MODEL,
            "--viewport-size", "%dx%d" % VIEWPORT, "--frame", str(FRAME)]
    for op in ops:
        argv += ["--op", op]
    proc = run_cli(*argv)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def one_pick(name, px, py, model=None, selection=None):
    """先按 selection 依次选中那几根骨，再在那对像素上拾取一次。"""
    ops = ["select:%d" % bone for bone in selection or ()]
    ops.append("pick:%r,%r" % (float(px), float(py)))
    proc, dump = gizmo_dump(name, ops, model=model)
    if dump is None:
        raise AssertionError("the pick did not write its report: %s" % text_of(proc))
    return dump["results"][-1]


def candidates_of(pick):
    """拾取那一条答案里的候选：{骨号: (标记中心 (x, y), 伸手范围)}。"""
    out = {}
    for candidate in pick.get("candidates") or []:
        out[int(candidate["bone"])] = ((float(candidate["marker"][0]), float(candidate["marker"][1])),
                                       float(candidate["marker_reach"]))
    return out


def the_picture():
    """产品自己写出的那一张叠加层图：一只每族像素的集合。"""
    picture_path = os.path.join(TMP, "overlay.png")
    proc = run_cli("render_frame", "--model", MODEL, "--frame", str(FRAME), "--output", picture_path,
                   "--bones", "on", "--grid", "off", "--axes", "off", "--gizmo", "off")
    if proc.returncode != 0 or not os.path.isfile(picture_path):
        raise AssertionError("the overlay picture was refused: %s" % text_of(proc))
    picture = png_pixels(picture_path)
    return picture, overlay_pixels(picture, (picture[0], picture[1], 0, 0))


def ring_problems(label, pixels, centre, reach, directions=RING_DIRECTIONS):
    """画出来的那一圈在拾取报的那个半径上：多数方向上这一段距离内有这一族的像素。"""
    hits = 0
    limit = int(reach + 4)
    for at in range(directions):
        turn = 2.0 * math.pi * at / directions
        direction = (math.cos(turn), math.sin(turn))
        steps = distances_along(pixels, centre, direction, limit)
        if any(abs(step - reach) <= RING_TOLERANCE for step in steps):
            hits += 1
    if hits < directions * RING_COVERAGE:
        return ["%s: only %d of %d directions out of (%.1f, %.1f) meet the %r family at the marker's reach of"
                " %.1f px: what is drawn there is not the marker the pick reports"
                % (label, hits, directions, centre[0], centre[1], "joint", reach)]
    return []


def distance_to(marker, pixel):
    return math.hypot(pixel[0] - marker[0][0], pixel[1] - marker[0][1])


def nearest_marker(drawn, pixel):
    return min(drawn, key=lambda bone: distance_to(drawn[bone], pixel))


def marker_pick_problems(pick, expected_name):
    problems = []
    if not pick.get("picked"):
        problems.append("the click picked no bone at all (expected %r)" % expected_name)
    if pick.get("bone_name") != expected_name:
        problems.append("the click selected %r instead of %r" % (pick.get("bone_name"), expected_name))
    if pick.get("source") != "marker":
        problems.append("the verdict's source is %r and not 'marker'" % (pick.get("source"),))
    reach = pick.get("marker_reach") or 0.0
    distance = pick.get("pixel_distance") or 0.0
    if not reach > 0.0:
        problems.append("the answer reports no marker reach for the bone it picked")
    if distance > reach:
        problems.append("the pixel is %.2f px from the marker centre and the marker reaches %.2f px"
                        " (the pick calls that a hit)" % (distance, reach))
    if pick.get("t") is None:
        problems.append("the hit reports no t along the ray")
    return problems


def overlap_problems(pick, expected_name):
    problems = []
    if not pick.get("picked"):
        problems.append("the click picked no bone at all (expected %r)" % expected_name)
    if pick.get("bone_name") != expected_name:
        problems.append("the click selected %r and the nearer camera sees %r"
                        % (pick.get("bone_name"), expected_name))
    return problems


def two_bones_model():
    path = os.path.join(TMP, "two-bones.pmx")
    #   同一 x/y、不同 z：两个标记完全重合，离相机近的那一根的 z 更小。
    a_model_out_of([("near", MOVABLE), ("far", MOVABLE)], [], path,
                   joints=[(0.0, 10.0, -0.3), (0.0, 10.0, 0.3)])
    return path


def reach_problems(label, left, right):
    """同一对像素上两次拾取：每一根骨的伸手范围一模一样（选中不改变任何一个标记的大小）。"""
    if left is None or right is None:
        return ["%s: one of the two picks wrote no candidates at all" % label]
    problems = []
    for bone in sorted(set(left) | set(right)):
        if bone not in left or bone not in right:
            problems.append("%s: bone #%d is a candidate in only one of the two picks (%r vs %r)"
                            % (label, bone, sorted(left), sorted(right)))
            continue
        if abs(left[bone][1] - right[bone][1]) > 0.01:
            problems.append("%s: bone #%d's marker reaches %.2f px before a bone is selected and %.2f px after:"
                            " the marker's size does not follow the selection"
                            % (label, bone, left[bone][1], right[bone][1]))
            continue
        if abs(left[bone][0][0] - right[bone][0][0]) > 0.5 or abs(left[bone][0][1] - right[bone][0][1]) > 0.5:
            problems.append("%s: bone #%d's marker centre moved from %r to %r when a bone got selected"
                            % (label, bone, left[bone][0], right[bone][0]))
    return problems


class ThePickHitsTheMarkerThatIsDrawn(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        global MODEL
        MODEL = require_miku()
        os.makedirs(TMP, exist_ok=True)
        cls.picture, cls.families = the_picture()
        cls.training = one_pick("training.json", *TRAINING_PIXEL)
        cls.drawn = candidates_of(cls.training)
        problem = None
        if len(cls.drawn) < 2:
            problem = ("the pick named %d marker(s) for this asset: this criterion cannot be read"
                       % (len(cls.drawn),))
        elif not all(RING_MIN <= entry[1] <= RING_MAX for entry in cls.drawn.values()):
            problem = ("the pick reports marker reaches %r px and a marker is between %d and %d px"
                       % (sorted(entry[1] for entry in cls.drawn.values()), RING_MIN, RING_MAX))
        if problem:
            raise AssertionError(problem)
        isolated = []
        for bone, entry in cls.drawn.items():
            nearest = min((distance_to(other, entry[0]) for key, other in cls.drawn.items() if key != bone),
                          default=1e9)
            if nearest > 2.5 * entry[1]:
                isolated.append((nearest, bone))
        if not isolated:
            raise AssertionError("not one drawn marker stands alone in this picture: the positive arm of this"
                                 " criterion cannot be read (the nearest other marker is closer than 2.5 reaches"
                                 " for all %d of them)" % len(cls.drawn))
        isolated.sort(key=lambda pair: pair[0])
        cls.isolated = isolated[0][1]

    def test_the_drawn_ring_is_where_the_pick_says_it_is(self):
        problems = []
        for bone in sorted(self.drawn):
            problems += ring_problems("the marker of bone #%d" % bone, set(self.families["joint"]),
                                     self.drawn[bone][0], self.drawn[bone][1])
        print("[t221-ring] %r" % {bone: self.drawn[bone] for bone in sorted(self.drawn)[:6]})
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_click_inside_a_drawn_marker_picks_that_bone(self):
        centre, reach = self.drawn[self.isolated]
        px, py = int(round(centre[0])), int(round(centre[1]))
        pick = one_pick("inside-marker.json", px, py)
        problems = marker_pick_problems(pick, pick.get("bone_name"))
        self.assertEqual(problems, [], "\n".join(problems))
        if pick.get("bone") != self.isolated:
            problems.append("the click at the centre of bone #%d's marker selected bone #%r"
                            % (self.isolated, pick.get("bone")))
        self.assertEqual(problems, [], "\n".join(problems))
        print("[t221-inside] pixel (%d, %d) -> bone #%r %r via %s, distance %.2f of reach %.2f px"
              % (px, py, pick["bone"], pick["bone_name"], pick["source"],
                 pick["pixel_distance"], pick["marker_reach"]))
        twin = dict(pick)
        other = [bone for bone in sorted(self.drawn) if bone != self.isolated][0]
        twin["bone_name"] = "not-the-bone-under-this-pixel"
        twin["bone"] = other
        self.assertNotEqual(marker_pick_problems(twin, pick.get("bone_name")), [],
                            "the criterion stayed green on an answer that named another bone: %r" % (twin,))

    def test_a_click_off_every_drawn_marker_selects_no_bone(self):
        bone = nearest_marker(self.drawn, SYMPTOM_PIXEL)
        margin = distance_to(self.drawn[bone], SYMPTOM_PIXEL) - self.drawn[bone][1]
        self.assertGreater(margin, EMPTY_MARGIN,
                           "this criterion's pixel %r is only %.2f px outside the marker of bone #%d: it is no"
                           " longer an empty pixel, so the case says nothing about clicking empty space"
                           % (SYMPTOM_PIXEL, margin, bone))
        pick = one_pick("off-marker.json", *SYMPTOM_PIXEL)
        self.assertFalse(pick["picked"],
                         "a pixel %.1f px outside every drawn marker selected bone #%r - the pick still reads"
                         " something that is not a marker" % (margin, pick["bone_name"]))
        self.assertEqual(pick["bone"], -1, "a miss still names a bone: %r" % (pick,))
        self.assertEqual(pick["bone_name"], "", "a miss still names a bone: %r" % (pick,))
        print("[t221-off] pixel %r: nearest marker #%d is %.1f px away (reach %.1f); verdict picked=%r bone=%r"
              % (SYMPTOM_PIXEL, bone, distance_to(self.drawn[bone], SYMPTOM_PIXEL), self.drawn[bone][1],
                 pick["picked"], pick["bone"]))

    def test_two_markers_on_one_pixel_take_the_nearer_camera(self):
        model = two_bones_model()
        _proc, dump = gizmo_dump("overlap.json", ["pick:640,400"], model=model)
        if dump is None:
            self.fail("the overlap pick wrote no report")
        pick = dump["results"][0]
        if pick.get("candidate_count") != 2:
            self.fail("the two-bone model produced %r candidates and the overlap case needs exactly 2"
                      % (pick.get("candidate_count"),))
        for candidate in pick["candidates"]:
            self.assertTrue(candidate["marker_hit"],
                            "candidate %r does not call the shared pixel a hit: %r" % (candidate, pick["candidates"]))
            self.assertAlmostEqual(candidate["marker"][0], 640.0, delta=1.0, msg=repr(candidate))
            self.assertAlmostEqual(candidate["marker"][1], 400.0, delta=1.0, msg=repr(candidate))
        camera = dump["camera"]
        depths = {}
        for name in ("near", "far"):
            world = (0.0, 10.0, -0.3 if name == "near" else 0.3)
            depths[name] = project(camera, world)["depth"]
        expected = min(depths, key=lambda name: depths[name])
        self.assertNotEqual(depths["near"], depths["far"], "the two joints are at the same depth")
        problems = overlap_problems(pick, expected)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[t221-overlap] pixel (640, 400): %r is nearer (depth %.2f vs %.2f) -> bone #%d %r"
              % (expected, depths[expected], depths["far" if expected == "near" else "near"],
                 pick["bone"], pick["bone_name"]))
        twin = dict(pick)
        twin["bone_name"] = "far" if expected == "near" else "near"
        self.assertNotEqual(overlap_problems(twin, expected), [],
                            "the overlap criterion stayed green on an answer that named the farther bone")

    def test_selecting_a_bone_leaves_every_marker_the_same_size(self):
        plain = candidates_of(one_pick("reach-plain.json", *TRAINING_PIXEL))
        selected_bone = [bone for bone in sorted(self.drawn) if bone != self.isolated][0]
        selected = candidates_of(one_pick("reach-selected.json", *TRAINING_PIXEL, selection=[selected_bone]))
        print("[t221-reach] bone #%d selected: reaches before %r, after %r"
              % (selected_bone, sorted(entry[1] for entry in plain.values()),
                 sorted(entry[1] for entry in selected.values())))
        problems = reach_problems("the same pixels before and after selecting bone #%d" % selected_bone,
                                  plain, selected)
        self.assertEqual(problems, [], "\n".join(problems))
        broken = {bone: (entry[0], entry[1] + 1.0) for bone, entry in selected.items()}
        self.assertTrue(reach_problems("a doctored answer one pixel bigger", plain, broken),
                        "a candidate whose marker reach grew by one pixel stayed green: the criterion is not"
                        " judging the marker's size")


def the_bones_world():
    """产品自己的 dump_bones：每根骨在第 0 帧的世界位置（骨的世界矩阵原点就是它的关节）。"""
    path = os.path.join(TMP, "bones.jsonl")
    if os.path.isfile(path):
        os.remove(path)
    proc = run_cli("dump_bones", "--model", MODEL, "--start", "0", "--end", "0", "--output", path)
    if proc.returncode != 0:
        raise AssertionError("dump_bones went red: %s" % text_of(proc))
    out = {}
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            record = json.loads(line)
            m = record["m"]
            out[int(record["idx"])] = (m[3], m[7], m[11])
    return out


def handle_pivot_problems(label, result, bone, world):
    """手柄的原点就在主选中那一根骨的关节上：两个读数（手势那一层报的 pivot 与骨架里的世界位置）对上。"""
    problems = []
    if result.get("ok") is not True:
        return ["%s: the handle reading was refused: %r" % (label, result.get("error"))]
    if result.get("bone") != bone:
        problems.append("%s: the reading says the handle stands on bone #%r and the session's main selection is"
                        " #%d" % (label, result.get("bone"), bone))
    pivot = (result.get("handle_hit") or {}).get("pivot")
    if pivot is None:
        return problems + ["%s: the reading carries no handle pivot at all" % label]
    if bone not in world:
        return problems + ["%s: dump_bones names no world position for bone #%d" % (label, bone)]
    if max(abs(pivot[axis] - world[bone][axis]) for axis in range(3)) > 1e-3:
        problems.append("%s: the handle's origin is %r and bone #%d's joint stands at %r: the handle is drawn on"
                        " the main selection and nowhere else" % (label, pivot, bone, world[bone]))
    return problems


def project(camera, point):
    """这一套投影是判据自己的（期望值来自产品自报的相机与资产里的关节位置）。"""
    view, projection = camera["view"], camera["projection"]
    p4 = [point[0], point[1], point[2], 1.0]
    view_p = [sum(view[row * 4 + col] * p4[col] for col in range(4)) for row in range(4)]
    clip = [sum(projection[row * 4 + col] * view_p[col] for col in range(4)) for row in range(4)]
    if clip[3] == 0.0:
        return None
    ndc_x = clip[0] / clip[3]
    ndc_y = clip[1] / clip[3]
    return {"px": (ndc_x + 1.0) * 0.5 * VIEWPORT[0], "py": (1.0 - ndc_y) * 0.5 * VIEWPORT[1],
            "depth": view_p[2]}


class TheHandleStandsOnTheMainSelectionTest(unittest.TestCase):
    """手柄只画在主选中那一根身上：它报的原点与那一根骨的关节是同一个点，换一根主选中它就跟着换。

    手柄那一层不是这一票改的（它在手势那一层，见 src/session/gizmo*），但"主选中只靠手柄区分"这句话要求
    有人看着这件事：这里读的是产品自报的两样东西——手势那一层报的 pivot 与骨架里那根骨的世界位置——不读像素。
    """

    @classmethod
    def setUpClass(cls):
        global MODEL
        MODEL = require_miku()
        os.makedirs(TMP, exist_ok=True)
        cls.world = the_bones_world()

    def hit_of(self, name, bone):
        ops = []
        if bone is not None:
            ops.append("select:%d" % bone)
        ops.append("hit:translate:%r,%r" % (float(TRAINING_PIXEL[0]), float(TRAINING_PIXEL[1])))
        proc, dump = gizmo_dump(name, ops)
        if dump is None:
            raise AssertionError("the handle reading was refused: %s" % text_of(proc))
        return dump["results"][-1]

    def test_the_handle_stands_on_the_main_selection(self):
        problems = []
        for bone in (1, 2, 35):
            result = self.hit_of("handle-%d.json" % bone, bone)
            print("[t221-handle] bone #%d: %r" % (bone, result.get("handle_hit", {}).get("pivot")))
            problems += handle_pivot_problems("the handle of bone #%d" % bone, result, bone, self.world)
        self.assertEqual(problems, [], " | ".join(problems))

    def test_a_different_main_selection_moves_the_handle(self):
        first = (self.hit_of("handle-first.json", 1).get("handle_hit") or {}).get("pivot")
        second = (self.hit_of("handle-second.json", 2).get("handle_hit") or {}).get("pivot")
        self.assertIsNotNone(first, "the first reading carries no handle pivot")
        self.assertIsNotNone(second, "the second reading carries no handle pivot")
        self.assertNotEqual(list(first), list(second),
                            "the handle stands at %r whether bone #1 or bone #2 is the main selection: it does not"
                            " follow the main selection" % (first,))
        doctored = {"ok": True, "bone": 2, "handle_hit": {"pivot": list(first)}}
        self.assertTrue(handle_pivot_problems("a reading that kept the old pivot", doctored, 2, self.world),
                        "a reading whose handle stayed on the previous bone stayed green")

    def test_without_a_main_selection_there_is_no_handle(self):
        result = self.hit_of("handle-none.json", None)
        self.assertNotEqual(result.get("ok"), True,
                           "a session with no bone selected reported a handle at %r: the handle is drawn on the"
                           " main selection, so without one there is none"
                           % ((result.get("handle_hit") or {}).get("pivot"),))
        self.assertIn("no bone is selected", str(result.get("error") or ""),
                      "the refusal does not name what is missing: %r" % (result.get("error"),))


if __name__ == "__main__":
    unittest.main(verbosity=2)
