#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 16 的反证：把骨架层级的缓存冻住，骨表变化那一臂必红。

产品级注入 $MMDM_INTERNAL_IK_HIERARCHY_FROZEN=1：解算器建过的第一份骨架层级发给之后每一份骨表，也就是
"缓存再也不失效"。判据只读产品自报的读数（timeline dump 的报告 JSON、它印的摘要行）与它自己的 stderr，不读
src/ 下的文本，不取钟，不睡，不把时长交给超时参数。

一、注入自己说出来：stderr 上有那一行 [WARN] ... TEST INJECTION ... 并点名那个变量。
二、骨表变化那一臂在注入下红：两份骨数不同的模型都走到解算器、这一趟站 4 帧，报告说层级只建了 1 次，而每一份
   骨表都得建自己那一份（2 次）—— 判词点名判哪一格、期望几个、实际拿到几个。
三、注入只改那一格：两臂的逐帧 pose_sha256 与 frame_identity 逐位相同（4 帧），报告的其余每一格与 model_usage
   也逐位相同，只差 internal_ik_hierarchy_builds 这一格与日志里那一行墙钟（"这份模型装载用了多少毫秒"）。
   于是"冻住的缓存"省下的是那一次重建，不是答案。
四、改答案里的值：把干净那一臂的整份复制数改成"每次求解两份"，第一条判据必红。

期望值从哪来：两份骨表的骨数来自产品自己的 inspect（本模块先判两份不同）；2 = 走了解算器的骨表数；帧数来自
报告自己的 requests / evaluations。

为什么它仍然绿（产品换一种同样正确的写法）：判的是"一份骨表建一次"与"注入只动这一格"，不判缓存用什么容器或
按什么键；实现换一份缓存，只要骨表变化仍然重建，两臂的字节仍然相同，它就绿。

判不了什么：

- 判不了 outcome / residual 的逐位相同：dump 那一面不报逐条约束的解（那两格只有单模型的 gizmo_dump 有），
  这一族用逐帧 pose_sha256 逐位相同来说答案没变——同一个姿态不可能来自两次不同的解算。
- 判不了冻结注入在多线程下的行为：这一趟是单线程的一串帧。
- 判不了缓存条目的容量与淘汰：注入只证明"不失效会红"，不证明淘汰策略。
"""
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

FROZEN_ENV = "MMDM_INTERNAL_IK_HIERARCHY_FROZEN"


def reading_face(document):
    """报告里"读数"那一面：只把那一次重建与那一行墙钟排除在外，其余一格都不许动。"""
    copy = json.loads(json.dumps(document))
    copy.pop("internal_ik_hierarchy_builds", None)
    copy.pop("log", None)
    return copy


def frames_of(document):
    return [(request.get("frame"), request.get("pose_sha256"), request.get("frame_identity"))
            for request in document.get("requests") or []]


class TheFrozenHierarchyGoesRedTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.plain = a_run("two")
        cls.frozen = a_run("frozen")

    def test_the_injection_says_what_it_is(self):
        self.assertIn("TEST INJECTION", self.frozen["stderr"],
                      "the injected run printed no '[WARN] ... TEST INJECTION ...' line, so a run whose hierarchy"
                      " cache never invalidates cannot be told from a normal one:\n%s" % self.frozen["stderr"])
        self.assertIn(FROZEN_ENV, self.frozen["stderr"])
        print("[T354] A: %s" % self.frozen["stderr"].strip().splitlines()[0][:220])

    def test_the_bone_table_change_is_red_under_the_freeze(self):
        red = bone_table_change_problems(self.frozen["document"], "the frozen run", 2)
        self.assertTrue(red, "a run whose hierarchy cache never invalidates is still judged as building one"
                             " hierarchy per bone table")
        joined = " ".join(red)
        self.assertIn("built 1 hierarchy", joined)
        self.assertIn("expected one per bone table (2)", joined)
        print("[T354] B: %s" % red[0][:240])

    def test_the_freeze_changes_nothing_but_the_build_count(self):
        plain = reading_face(self.plain["document"])
        frozen = reading_face(self.frozen["document"])
        self.assertEqual(plain, frozen,
                         "the two arms of the injection differ in a cell other than internal_ik_hierarchy_builds:"
                         " the frozen cache is supposed to save that one rebuild and nothing else")
        plain_frames = frames_of(self.plain["document"])
        self.assertTrue(plain_frames, "this arm stood on no frame, so there is no frame to compare byte for byte")
        self.assertEqual(plain_frames, frames_of(self.frozen["document"]),
                         "the frames of the two arms are not the same bytes: the frozen cache changed the answer")
        print("[T354] C: %d frame(s) byte-identical; %d cell(s) identical but internal_ik_hierarchy_builds (%r vs %r)"
              % (len(plain_frames), len(plain), self.plain["document"].get("internal_ik_hierarchy_builds"),
                 self.frozen["document"].get("internal_ik_hierarchy_builds")))

    def test_the_plain_arm_is_green_on_the_same_criterion(self):
        """同一条判据在不注入的那一臂上是绿的：红的不是判据本身。"""
        self.assertEqual(bone_table_change_problems(self.plain["document"], "the plain run", 2), [],
                         "%s" % summary_line(self.plain["stdout"]))
        print("[T354] D: the plain arm builds %r hierarchie(s) for 2 bone tables"
              % (self.plain["document"].get("internal_ik_hierarchy_builds"),))


class AReadingThatCopiesPerSolveIsRedTest(unittest.TestCase):
    """四：改答案里的值 —— 整份复制数写成"每次求解两份"，第一条判据必红。"""

    def test_a_reading_that_copies_the_whole_pose_per_solve_is_red(self):
        document = json.loads(json.dumps(a_run("two")["document"]))
        document["internal_ik_pose_copies"] = 2 * document["internal_ik_hierarchy_builds"] * document["evaluations"]
        red = bone_table_change_problems(document, "a doctored reading", 2)
        self.assertTrue(red, "a reading whose solver copies the whole pose twice per solve is still judged as fine")
        self.assertIn("expected 0", " ".join(red))
        print("[T354] E: %s" % red[0][:220])


if __name__ == "__main__":
    unittest.main(verbosity=2)
