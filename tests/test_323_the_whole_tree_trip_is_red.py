#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 12 的反证：把"走整棵树那一趟"的读数交给 test_319 那一条判据，它必红；而帧的字节一格不动。

判什么
------
一、干净那一臂上，test_319 的"没有刚体的模型在写回之后那一趟写 0 个世界矩阵"这一条是绿的（红的不是判据本身）。
二、把它那一格改成整棵树那一趟的形状（每帧每根骨都写）：同一条判据必红，红里点名判什么
   （after_physics_world_matrix_updates）、期望什么（0）、实际拿到什么（骨数 × 求值次数），并且那个数正好是
   "每帧每根骨"——本模块拿产品自己印的骨数与这一跑的求值帧数把它算出来。
三、改坏的只有那一格：这份读数的其余每一格（含每一帧那六格内容摘要与逐帧身份）与真读数逐位相同。

期望值从哪来：绿的那一臂与红的那一臂是同一条判据（test_319 里那一条，本模块直接调它）；"每帧每根骨"那个量
由产品自己在身份行里印出的骨数乘这一跑的求值次数得到。判据不读 src/，不取任何钟，不睡。

为什么它仍然绿（产品换一种同样正确的写法）：它判的是"读数若说每帧每根骨都写了世界矩阵，那条判据必须叫"，
不判脏子树怎么挑、按什么次序写；换一份同样正确的脏根写法，那格读数仍是 0，它就还是绿。

判不了什么
----------
- 不判没有注��时的次数对不对（test_321 判那一格）。
- 不判"产品真的把整棵树那一趟走了一遍"：产品里只剩脏子树一条路，从外面伪造不出那一趟；这一条判的是判据
  对那一格敏感（一条读数若那样报，它必红）。
- 不判别的模型族在这一格上的读数。
"""
import copy
import json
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

import tmp_root  # noqa: E402
from test_319_the_evaluation_readings_land import a_model_without_rigid_bodies_problems  # noqa: E402

TMP = tmp_root.tmp_dir("t323-whole-tree-red")
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")

INJECTIONS = ("MMDM_TIMELINE_TIME_BASE",)

#   这一条验收的样机：物理世界每拍往前走，而没有一根骨由物理写回（刚体数为 0）。
STILL = "single-leg-ik"
FRAMES = (0, 1)
CELL = "after_physics_world_matrix_updates"


def work(name):
    path = os.path.join(TMP, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.isfile(path):
        os.remove(path)
    return path


def clean_environment(**overrides):
    env = dict(os.environ)
    for name in INJECTIONS:
        env.pop(name, None)
    env.update(overrides)
    return env


def run_cli(*argv):
    if not os.path.isfile(CLI):
        raise AssertionError("%s was not built (mise run build builds it)" % CLI)
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=clean_environment())


def an_arm(arm):
    report = work("dump-%s.json" % arm)
    proc = run_cli("timeline_dump",
                   "--model", os.path.join(FIXTURES, STILL + ".pmx"),
                   "--motion", os.path.join(FIXTURES, STILL + ".vmd"),
                   "--profile", "stable",
                   "--no-frame-cache",
                   "--scrub", ",".join(str(frame) for frame in FRAMES),
                   "--digest", "%d,%d" % (FRAMES[0], FRAMES[-1]),
                   "--output", report)
    if proc.returncode != 0:
        raise AssertionError("the %r arm ended rc=%d, so the readings this criterion judges were never written:\n%s\n%s"
                             % (arm, proc.returncode, proc.stdout, proc.stderr))
    with open(report, encoding="utf-8") as handle:
        document = json.load(handle)
    frames = [(request.get("frame"), request.get("pose_sha256"), request.get("frames"))
              for request in document.get("requests") or []]
    rows = document.get("model_usage") or []
    return {"document": document, "frames": frames,
            CELL: [row.get(CELL) for row in rows]}


def bones_of(document, where):
    for request in document.get("requests") or []:
        match = re.search(r"bones:(?P<bones>\d+)", request.get("frame_identity") or "")
        if match:
            return int(match.group("bones"))
    raise AssertionError("%s: no request carries a frame identity with a bone count (it reads %r)"
                         % (where, document.get("requests")))


def a_whole_tree_reading(clean, bones):
    """同一份真读数，只把那一格改成"每帧每根骨都写"（整棵树那一趟的形状）。"""
    doctored = copy.deepcopy(clean["document"])
    rows = doctored.get("model_usage") or []
    if not rows:
        raise AssertionError("this reading carries no model_usage row (%r): there is no cell to change"
                             % (doctored.get("model_usage"),))
    for row in rows:
        row[CELL] = bones * len(FRAMES)
    return doctored


_ARMS = {}


def the_clean_arm():
    if "clean" not in _ARMS:
        _ARMS["clean"] = an_arm("clean")
    return _ARMS["clean"]


class TheWholeTreeReadingIsRedTest(unittest.TestCase):

    def test_the_clean_reading_is_green_on_the_same_criterion(self):
        clean = the_clean_arm()
        self.assertTrue(clean["frames"] and all(frame[2] for frame in clean["frames"]),
                        "the clean arm carries no named frame digest (%r): 'the bytes did not move' would be a"
                        " comparison of nothing" % (clean["frames"],))
        self.assertEqual(a_model_without_rigid_bodies_problems(clean["document"], "the clean reading"), [],
                         "this criterion is not green on the reading the product wrote")

    def test_a_reading_that_walks_the_whole_tree_is_red(self):
        clean = the_clean_arm()
        where = "the model without rigid bodies"
        bones = bones_of(clean["document"], where)
        doctored = a_whole_tree_reading(clean, bones)
        red = a_model_without_rigid_bodies_problems(doctored, where)
        self.assertTrue(red, "the reading says the trip after the physics write-back wrote %r world matrix(es) for a"
                             " model no bone of which was written back, and this criterion cannot see it (%r)"
                             % (doctored["model_usage"][0].get(CELL), clean[CELL]))
        text = " ".join(red)
        for wanted in (CELL, "expected 0", "bone(s)"):
            self.assertIn(wanted, text, "the red does not say %r, so it does not name what it judges (it reads %r)"
                                        % (wanted, red[0]))
        self.assertIn("%s=%d" % (CELL, bones * len(FRAMES)), text,
                      "the red does not name the count the doctored reading carries (the whole tree over %d"
                      " evaluation(s) is %d): it reads %r" % (len(FRAMES), bones * len(FRAMES), red[0]))
        print("[T323] A: %s" % red[0][:240])

    def test_the_doctored_reading_moves_one_cell(self):
        clean = the_clean_arm()
        bones = bones_of(clean["document"], "the clean reading")
        doctored = a_whole_tree_reading(clean, bones)
        self.assertEqual(doctored.get("requests"), clean["document"].get("requests"),
                         "the doctored reading moved a frame's own cells: only %r is changed" % CELL)
        for one, other in zip(doctored.get("model_usage") or [], clean["document"].get("model_usage") or []):
            moved = sorted(cell for cell in one if one.get(cell) != other.get(cell))
            self.assertEqual(moved, [CELL], "the doctored reading moved %r, not just %r" % (moved, CELL))
        print("[T323] B: clean=%r doctored=%r, the frame cells are the same"
              % (clean[CELL], [row.get(CELL) for row in doctored["model_usage"]]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
