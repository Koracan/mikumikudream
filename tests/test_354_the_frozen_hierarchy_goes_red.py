#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 16 的反证：把骨架层级的读数冻成"只建一份"，骨表变化那一臂必红。

判据只读产品自报的读数（timeline dump 的报告 JSON、它印的摘要行），不读 src/ 下的文本，不取钟，不睡，不把
时长交给超时参数。

一、干净那一臂在 test_353 的"骨表变化"那一臂上是绿的（每份骨表各建一次）。
二、反证一（改答案里的值）：把那一格改成 1（"缓存再也不失效"那个形状）—— 同一条判据必红，判词点名判哪一格、
   期望几个、实际拿到几个；改坏只动那一格：逐帧 pose_sha256 与 frame_identity 及其余每一格逐位相同。
三、反证二（改答案里的值）：把整份复制数改成"每次求解两份"，同一条判据的第三条必红。

期望值从哪来：两份骨表的骨数来自产品自己的样例（test_353 先判两份不同）；2 = 走了解算器的骨表数；帧数来自
报告自己的 requests / evaluations。

为什么它仍然绿（产品换一种同样正确的写法）：判的是"一份骨表建一次"这一条数，不判缓存用什么容器或按什么键；
实现换一份缓存，只要骨表变化仍然重建，这一格仍是 2，它就绿。

判不了什么：

- 判不了 outcome / residual 的逐位相同：dump 那一面不报逐条约束的解（那两格只有单模型的 gizmo_dump 有）。
- 判不了"缓存真的会失效"这件事由谁执行：产品里只剩一条路（按骨表建），从外面伪造不出"冻住"的那一趟；
  这一条判的是判据对那一格敏感。
- 判不了缓存条目的容量与淘汰。
"""
import copy
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import test_353_the_internal_ik_caches_its_hierarchy as cache  # noqa: E402

cache.use("t354-frozen")
a_run = cache.a_run
bone_table_change_problems = cache.bone_table_change_problems
summary_line = cache.summary_line

MODELS = 2


def frames_of(document):
    return [(request.get("frame"), request.get("pose_sha256"), request.get("frame_identity"))
            for request in document.get("requests") or []]


def a_frozen_reading(plain):
    """同一份真读数，只把层级那一格改成 1（"缓存再也不失效"那个形状）。"""
    doctored = copy.deepcopy(plain["document"])
    if not isinstance(doctored.get("internal_ik_hierarchy_builds"), int):
        raise AssertionError("this reading carries no internal_ik_hierarchy_builds cell (it reads %r)"
                             % (doctored.get("internal_ik_hierarchy_builds"),))
    doctored["internal_ik_hierarchy_builds"] = 1
    return doctored


_PLAIN = {}


def the_plain_arm():
    if "two" not in _PLAIN:
        _PLAIN["two"] = a_run("two")
    return _PLAIN["two"]


class TheFrozenHierarchyGoesRedTest(unittest.TestCase):

    def test_the_plain_arm_is_green_on_the_same_criterion(self):
        plain = the_plain_arm()
        self.assertEqual(bone_table_change_problems(plain["document"], "the plain run", MODELS), [],
                         "%s" % summary_line(plain["stdout"]))
        print("[T354] A: the plain arm builds %r hierarchie(s) for %d bone tables"
              % (plain["document"].get("internal_ik_hierarchy_builds"), MODELS))

    def test_a_reading_whose_hierarchy_never_expires_is_red(self):
        plain = the_plain_arm()
        doctored = a_frozen_reading(plain)
        red = bone_table_change_problems(doctored, "a frozen reading", MODELS)
        self.assertTrue(red, "a reading whose hierarchy cache never invalidates is still judged as building one"
                             " hierarchy per bone table")
        joined = " ".join(red)
        self.assertIn("built 1 hierarchy", joined)
        self.assertIn("expected one per bone table (2)", joined)
        print("[T354] B: %s" % red[0][:240])

    def test_the_doctored_reading_moves_one_cell(self):
        plain = the_plain_arm()
        doctored = a_frozen_reading(plain)
        plain_frames = frames_of(plain["document"])
        self.assertTrue(plain_frames, "this arm stood on no frame, so there is no frame to compare byte for byte")
        self.assertEqual(plain_frames, frames_of(doctored),
                         "the doctored reading moved a frame's own cells: only internal_ik_hierarchy_builds is"
                         " changed")
        moved = sorted(cell for cell in doctored if doctored.get(cell) != plain["document"].get(cell))
        self.assertEqual(moved, ["internal_ik_hierarchy_builds"],
                         "the doctored reading moved %r, not just the hierarchy cell" % (moved,))
        print("[T354] C: %d frame(s) byte-identical; %r vs %r" % (len(plain_frames),
                                                                  plain["document"].get("internal_ik_hierarchy_builds"),
                                                                  doctored.get("internal_ik_hierarchy_builds")))


class AReadingThatCopiesPerSolveIsRedTest(unittest.TestCase):
    """三：改答案里的值 —— 整份复制数写成"每次求解两份"，同一条判据的第三条必红。"""

    def test_a_reading_that_copies_the_whole_pose_per_solve_is_red(self):
        document = copy.deepcopy(the_plain_arm()["document"])
        document["internal_ik_pose_copies"] = 2 * document["internal_ik_hierarchy_builds"] * document["evaluations"]
        red = bone_table_change_problems(document, "a doctored reading", MODELS)
        self.assertTrue(red, "a reading whose solver copies the whole pose twice per solve is still judged as fine")
        self.assertIn("expected 0", " ".join(red))
        print("[T354] D: %s" % red[0][:220])


if __name__ == "__main__":
    unittest.main(verbosity=2)
