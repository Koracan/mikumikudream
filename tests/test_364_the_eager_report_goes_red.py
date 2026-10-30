#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 11 的反证（判据这一侧把读数改坏，产品里没有为它留开关）。

四件事：

一、干净那一趟先要是绿的：test_363 那两条判词（预览不建刚体/关节两族、只读条数的路连骨那一族也不建）在产品的
   原文读数上返回空 —— 下面那些红不是判据本身红了。
二、把预览那一趟的 report_builds 改回"随世界一起建"：刚体那一格改成一个刚体一行（等于这一趟读到的
   physics_bodies）、关节那一格改成 1，第一条判词必红并点名 report_builds.bodies / report_builds.joints 与
   "expected 0"。
三、把同一份读数的骨那一格改成"每拍都建"（五帧 = 5），第二条判词必红并点名 report_builds.bones。
四、改的只有 report_builds 这一段：两份读数除它之外逐格相同。

判不了什么：票 01 删掉了"随世界一起建"那条注入之后，这一条判不了"两种构建时机读到的命名读数与烘焙产物字节
完全相同"——那句话需要两臂各跑一趟，现在只剩一趟；也判不了那些行随时间建出来时会不会变（判词只认构建次数）。
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import test_363_the_report_is_built_when_asked as asked  # noqa: E402

FRAMES = 5


def doctored(data, families):
    """同一份读数，只换掉 report_builds 那一段。"""
    copy = json.loads(json.dumps(data))
    copy["report_builds"] = dict(families)
    return copy


def reading_face(document):
    """读数那一面：把 report_builds 那一段排除在外，其余一格都不许动。"""
    copy = json.loads(json.dumps(document))
    copy.pop("report_builds", None)
    return copy


class TheEagerReportIsRed(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.preview_proc, cls.preview = asked.dump("doctored-preview", *asked.REBUILD)
        asked.premise(cls.preview_proc, cls.preview, "the preview the readings are doctored on")
        cls.bodies = asked.whole(cls.preview, "physics_bodies", "the preview the readings are doctored on")

    def test_the_clean_preview_is_green_first(self):
        problems = asked.the_preview_builds_no_row(
            {"name": "the clean preview", "data": self.preview, "world_builds": 2}, "the clean preview")
        problems += asked.the_count_path_builds_no_bone_row(
            {"name": "the clean count path", "data": self.preview}, "the clean count path")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T364] A: the clean reading carries %d rigid bod(y/ies) and report_builds=%r"
              % (self.bodies, asked.builds_of(self.preview, "the clean preview")))

    def test_a_preview_that_builds_the_two_families_is_red(self):
        problems = []
        quarterly = {"bodies": self.bodies, "joints": 1, "bones": 0}
        got = asked.the_preview_builds_no_row(
            {"name": "a doctored reading", "data": doctored(self.preview, quarterly), "world_builds": 2},
            "a doctored reading")
        self.assertTrue(got, "a reading that builds one rigid body row per body of the scene is still judged as"
                             " building nothing")
        joined = "\n".join(got)
        for wanted in ("report_builds.bodies", "report_builds.joints", "expected 0"):
            self.assertIn(wanted, joined, "the red does not name %r:\n%s" % (wanted, joined))
        self.assertIn("report_builds.bodies reads %d" % self.bodies, joined,
                      "the red does not name what the doctored reading carries:\n%s" % joined)
        problems += got
        self.assertEqual(reading_face(self.preview), reading_face(doctored(self.preview, quarterly)),
                         "the doctored preview differs from the clean one somewhere besides report_builds: the"
                         " counter-proof was meant to change that one section")
        print("[T364] B: doctored report_builds=%r -> %s" % (quarterly, problems[0][:240]))

    def test_a_count_path_that_builds_the_bone_family_is_red(self):
        every_beat = {"bodies": 0, "joints": 0, "bones": FRAMES}
        problems = asked.the_count_path_builds_no_bone_row(
            {"name": "a doctored count path", "data": doctored(self.preview, every_beat)}, "a doctored count path")
        self.assertTrue(problems, "a reading that rebuilds the bone family on every one of the %d frames is still"
                                  " judged as building nothing" % FRAMES)
        joined = "\n".join(problems)
        self.assertIn("report_builds.bones reads %d" % FRAMES, joined,
                      "the red does not name the family and the number the doctored reading carries:\n%s" % joined)
        self.assertIn("expected 0", joined, "the red does not name what was expected:\n%s" % joined)
        self.assertEqual(reading_face(self.preview), reading_face(doctored(self.preview, every_beat)),
                         "the doctored count path differs from the clean one somewhere besides report_builds")
        print("[T364] C: doctored report_builds=%r -> %s" % (every_beat, problems[0][:240]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
