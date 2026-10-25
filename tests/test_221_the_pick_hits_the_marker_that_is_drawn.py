#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""视口拾取点的是画出来的那些标记：点在标记的圆里就选中那根骨，点在所有标记之外就一根都不选。

判的是两件产品面之间的一致性，不是源码里的某个数：一条命令（render_frame --bones on）画出叠加层，
那一张 PNG 里关节那一族像素围出来的范围就是"画出来的标记"；另一条命令（gizmo_dump 的 pick）读的是
同一个模型、同一个相机、同一对像素。于是

* 点在一个标记的圆心，gizmo_dump 选中的就是那根骨（名字、来源 "marker"、像素距离不超出那个标记的伸手
  范围）；
* 点在离每个标记都超过它的伸手范围（这里留 8 像素）的空白处，读数说什么都没选中——旧产品在同一条像素上
  会经由"影响顶点的包围盒"选中大腿/头颅那一根，红的时候那句点名就是它；
* 两个标记落在同一个像素上时，选中离相机近的那一个：一份自造的两根骨模型（同一 x/y、不同 z）让两个
  标记完全重合，期望值来自资产里的关节位置与产品自报的相机。

两臂都带产品级反证：把答案里那个骨名换成另一根画出来的骨，判据必须红（改盘上答案的字节，不改产品）。

射程：判不了"选中那一根画得更大"的拾取范围（离屏那条路没有选中态，整窗那条路不在这条判据的窗口预算
里）；那条事实的两半分别由 test_220（选中的标记画得更大）与 test_189（画出来的集合）守着。空白按一下
之后会话的选择被清空，由 test_201 / test_202 判；这里只判拾取读数"没有选中任何骨"。
"""
import json
import math
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_13_gui_shell import gui_environment, text_of  # noqa: E402
from test_28_gui_screenshot import png_pixels  # noqa: E402
from test_189_the_bone_overlay_of_the_selected_model import a_model_out_of, overlay_pixels  # noqa: E402
from ground_truth import require_miku  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t221-pick-marker")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
VIEWPORT = (1280, 800)
FRAME = 0

INJECTIONS = ("MMDM_PICK_IGNORE_MARKER", "MMDM_PICK_NEAREST_BONE")

#   用户报的那条像素：离开它最近的标记还有三十多像素。判据先量一遍它的空白，再判它上面什么都没被选中。
SYMPTOM_PIXEL = (600, 150)
#   一个标记至少要在四面上越过圆心，才算"画在它身上"：这个比例是"整圈都有像素"的下界。
RING_COVERAGE = 0.75
#   一个标记的伸手范围在视口里是十几像素；过小的是半径那一条线，过大的是旁边那个标记的弧。
RING_MIN = 10
RING_MAX = 20
#   搜索标记的那一圈方向与半径上限（像素）。
RING_DIRECTIONS = 120
RING_LIMIT = 40
#   这个像素离开每个标记还要留出的余量：小于它就是"贴着标记"，判不了空白。
EMPTY_MARGIN = 8.0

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


def one_pick(name, px, py, model=None):
    proc, dump = gizmo_dump(name, ["pick:%r,%r" % (float(px), float(py))], model=model)
    if dump is None:
        raise AssertionError("the pick did not write its report: %s" % text_of(proc))
    return dump["results"][0]


def the_bones():
    """产品自己的 dump_bones：每根骨的名字、号与第 0 帧的世界位置。"""
    path = os.path.join(TMP, "bones.jsonl")
    proc = run_cli("dump_bones", "--model", MODEL, "--start", "0", "--end", "0", "--output", path)
    if proc.returncode != 0:
        raise AssertionError("dump_bones went red: %s" % text_of(proc))
    out = {}
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            record = json.loads(line)
            m = record["m"]
            out[record["bone"]] = {"idx": int(record["idx"]), "world": (m[3], m[7], m[11])}
    return out


def the_camera():
    """拾取自己报出来的相机（与视口同源）：期望值用自己那套投影算，不读产品的投影实现。"""
    _proc, dump = gizmo_dump("camera.json", ["pick:0,0"])
    return dump["camera"]


def project(camera, point):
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


def first_hit(joint_pixels, centre, direction):
    dx, dy = math.cos(direction), math.sin(direction)
    for step in range(1, RING_LIMIT + 1):
        x = int(round(centre["px"] + dx * step))
        y = int(round(centre["py"] + dy * step))
        if (x, y) in joint_pixels:
            return step
    return None


def ring_of(joint_pixels, centre):
    """这一根骨的标记把它围在中间吗：量四面上第一个像素的距离，取中位数当伸手范围；
    半数的方向都落在中位数两像素之内才算一整圈（旁边那根骨的弧只盖住少数方向）。"""
    hits = []
    for at in range(RING_DIRECTIONS):
        hit = first_hit(joint_pixels, centre, 2.0 * math.pi * at / RING_DIRECTIONS)
        if hit is not None:
            hits.append(hit)
    if not hits:
        return None
    hits.sort()
    reach = hits[len(hits) // 2]
    covered = sum(1 for hit in hits if abs(hit - reach) <= 2) / float(len(hits))
    if not (RING_MIN <= reach <= RING_MAX) or covered < RING_COVERAGE:
        return None
    return {"reach": float(reach), "pixel": (centre["px"], centre["py"])}


def the_drawn_markers():
    """PNG 里关节那一族像素围出来的那些标记：每根骨一个圆心、一个伸手范围。"""
    picture_path = os.path.join(TMP, "overlay.png")
    proc = run_cli("render_frame", "--model", MODEL, "--frame", str(FRAME), "--output", picture_path,
                   "--bones", "on", "--grid", "off", "--axes", "off", "--gizmo", "off")
    if proc.returncode != 0 or not os.path.isfile(picture_path):
        raise AssertionError("the overlay picture was refused: %s" % text_of(proc))
    picture = png_pixels(picture_path)
    joint_pixels = set(overlay_pixels(picture, (picture[0], picture[1], 0, 0))["joint"])
    camera = the_camera()
    drawn = []
    for name, bone in the_bones().items():
        centre = project(camera, bone["world"])
        if centre is None or not (0 <= centre["px"] < VIEWPORT[0] and 0 <= centre["py"] < VIEWPORT[1]):
            continue
        ring = ring_of(joint_pixels, centre)
        if ring is None:
            continue
        drawn.append({"name": name, "idx": bone["idx"], "pixel": ring["pixel"],
                      "reach": ring["reach"], "depth": centre["depth"]})
    if not drawn:
        raise AssertionError("the overlay picture holds not one marker: the picture and the bone positions"
                             " do not line up at all")
    return drawn


def distance_to(bone, pixel):
    return math.hypot(pixel[0] - bone["pixel"][0], pixel[1] - bone["pixel"][1])


def nearest_marker(drawn, pixel):
    return min(drawn, key=lambda bone: distance_to(bone, pixel))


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


class ThePickHitsTheMarkerThatIsDrawn(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        global MODEL
        MODEL = require_miku()
        os.makedirs(TMP, exist_ok=True)
        cls.drawn = the_drawn_markers()
        isolated = []
        for bone in cls.drawn:
            nearest = min((distance_to(other, bone["pixel"]) for other in cls.drawn if other is not bone),
                          default=1e9)
            if nearest > 2.5 * bone["reach"]:
                isolated.append((nearest, bone))
        if not isolated:
            raise AssertionError("not one drawn marker stands alone in this picture: the positive arm of this"
                                 " criterion cannot be read (the nearest other marker is closer than 2.5 reaches"
                                 " for all %d of them)" % len(cls.drawn))
        isolated.sort(key=lambda pair: pair[0])
        cls.isolated = isolated[0][1]

    def test_a_click_inside_a_drawn_marker_picks_that_bone(self):
        px, py = int(round(self.isolated["pixel"][0])), int(round(self.isolated["pixel"][1]))
        pick = one_pick("inside-marker.json", px, py)
        problems = marker_pick_problems(pick, self.isolated["name"])
        self.assertEqual(problems, [], "\n".join(problems))
        print("[t221-inside] pixel (%d, %d) -> bone #%d %r via %s, distance %.2f of reach %.2f px"
              % (px, py, pick["bone"], pick["bone_name"], pick["source"],
                 pick["pixel_distance"], pick["marker_reach"]))
        twin = dict(pick)
        twin["bone_name"] = self.drawn[0]["name"] if self.drawn[0]["name"] != self.isolated["name"] \
            else self.drawn[1]["name"]
        self.assertNotEqual(twin["bone_name"], pick["bone_name"],
                            "the counter-proof could not even name another drawn bone")
        self.assertNotEqual(marker_pick_problems(twin, self.isolated["name"]), [],
                            "the criterion stayed green on an answer that named another bone: %r" % (twin,))

    def test_a_click_off_every_drawn_marker_selects_no_bone(self):
        nearest = nearest_marker(self.drawn, SYMPTOM_PIXEL)
        margin = distance_to(nearest, SYMPTOM_PIXEL) - nearest["reach"]
        self.assertGreater(margin, EMPTY_MARGIN,
                           "this criterion's pixel %r is only %.2f px outside the marker of %r: it is no longer"
                           " an empty pixel, so the case says nothing about clicking empty space"
                           % (SYMPTOM_PIXEL, margin, nearest["name"]))
        pick = one_pick("off-marker.json", *SYMPTOM_PIXEL)
        self.assertFalse(pick["picked"],
                         "a pixel %.1f px outside every drawn marker selected bone #%d %r (nearest marker is"
                         " %r %.1f px away with a reach of %.1f px) - the pick still reads something that is"
                         " not a marker"
                         % (margin, pick["bone"], pick["bone_name"], nearest["name"],
                            distance_to(nearest, SYMPTOM_PIXEL), nearest["reach"]))
        self.assertEqual(pick["bone"], -1, "a miss still names a bone: %r" % (pick,))
        self.assertEqual(pick["bone_name"], "", "a miss still names a bone: %r" % (pick,))
        print("[t221-off] pixel %r: nearest marker %r is %.1f px away (reach %.1f); verdict picked=%r bone=%r"
              % (SYMPTOM_PIXEL, nearest["name"], distance_to(nearest, SYMPTOM_PIXEL), nearest["reach"],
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
