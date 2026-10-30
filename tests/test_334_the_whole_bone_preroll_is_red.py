#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 07 的反证：把预滚的读数改回"全部骨"。

这一条判什么：

一、判据这一侧把干净读数里那一格在内存里改回"每一个模型的每根骨都插值"：333 用的那同一个判词
   （support.cost_problems / support.invariance_problems）必红，并点名"判什么（preroll_bone_reads）/
   期望什么 / 实际拿到什么"。同一份判词在干净读数上是绿的（那在 333），所以红的不是判据本身。
二、改出来的那个数正是"全部骨"的价：骨访问次数 = 总骨数 × 这一趟预滚最多摆几次，与预滚的摆法无关。
三、改的只有那一格：改坏前后的帧字节（每一帧的刚体世界变换、每一根骨的姿态行）逐位相同。

判不了什么：产品里已经没有一条开关能让预滚退回"全部骨"（票 01 删掉了那条注入），所以这一条判不了"用产品的
另一条实现跑出来的全部骨价"，只判判词对那一格敏感；也判不了"预滚走几根骨不改世界的字节"——那句话需要两臂
各跑一趟，现在只剩一趟。不读 src/，不取钟。"""
import json
import unittest

import preroll_host_bones_support as support

support.use("334")

TAGS = ("base", "wide")


def every_bone(data, where):
    """这一份读数改回"每根骨都读一次"的价：骨访问次数 × 总骨数 / 宿主骨数，其余字节原样带过来。"""
    copy = json.loads(json.dumps(data))
    bones = len(support.bone_rows(copy, where))
    hosts = len(support.host_bones_of(copy))
    if not hosts or not bones:
        raise AssertionError("%s: the reading names %d host bone(s) of %d bone(s), so a doctored 'every bone' price"
                             " would be a number this module made up" % (where, hosts, bones))
    for frame in copy["frames"]:
        frame["preroll_bone_reads"] = int(frame["preroll_bone_reads"]) * bones // hosts
    return copy


def every_bone_over_two_models(data, where):
    """两模型那一趟：那一格退回"两个模型的每根骨"，并且没有模型被跳过。"""
    copy = every_bone(data, where)
    for frame in copy["frames"]:
        frame["models_skipped"] = 0
    return copy


class TheEveryBonePrerollIsRed(unittest.TestCase):
    """一至三：把那一格改坏之后第 1 条必红，那个数是全部骨的价，而帧字节一格不动。"""

    @classmethod
    def setUpClass(cls):
        cls.clean = {}
        for tag, second in (("base", None), ("wide", None), ("two", "free")):
            cls.clean[tag] = support.probe("clean-" + tag, tag if tag != "two" else "base", second=second,
                                           ground_truth=True)
            support.premise(cls.clean[tag][0], cls.clean[tag][1], "the clean %s arm" % tag)
        cls.doctored = {tag: every_bone(cls.clean[tag][1], "the doctored %s model" % tag) for tag in TAGS}
        cls.doctored["two"] = every_bone_over_two_models(cls.clean["two"][1], "the doctored two-model project")

    def test_the_doctored_run_turns_the_first_item_red(self):
        problems = []
        for tag in TAGS:
            problems += support.cost_problems(self.doctored[tag], "the doctored %s model" % tag)[0]
        problems += support.invariance_problems(self.doctored["wide"], self.doctored["base"],
                                                "the doctored eight-bone model")
        self.assertTrue(problems, "the cell was doctored back to every bone and the criterion stayed green:\n%s"
                        % (self.clean["base"][0].stdout,))
        joined = "\n".join(problems)
        for needle in ("preroll_bone_reads", "expected", "got"):
            self.assertIn(needle, joined, "the red does not name %r:\n%s" % (needle, joined))
        for tag in TAGS:
            bones = len(support.bone_rows(self.clean[tag][1], "the clean %s model" % tag))
            reads = support.reads_of(self.doctored[tag], "the doctored %s model" % tag)[0]
            self.assertEqual(reads, bones * support.BLENDS_AT_MOST,
                             "the doctored %s model reads preroll_bone_reads=%r, expected %r (the model's %d bone(s)"
                             " x the %d time(s) this pre-roll can put a pose in place): the doctored number is not"
                             " the price of every bone" % (tag, reads, bones * support.BLENDS_AT_MOST, bones,
                                                           support.BLENDS_AT_MOST))
        print("[T334] A: doctored base reads=%r and wide=%r (clean: %r and %r); the red names: %s"
              % (support.reads_of(self.doctored["base"], "A")[0],
                 support.reads_of(self.doctored["wide"], "A")[0],
                 support.reads_of(self.clean["base"][1], "A")[0],
                 support.reads_of(self.clean["wide"][1], "A")[0], problems[0][:240]))

    def test_the_doctored_two_model_project_is_red(self):
        problems = support.invariance_problems(self.doctored["two"], self.clean["two"][1],
                                               "the doctored two-model project")
        problems += support.skipped_problems(self.doctored["two"], 1, "the doctored two-model project")
        self.assertTrue(problems, "the two cells were doctored back to every bone and the project with a model that"
                                  " holds no rigid body still read the clean arm's number:\n%s"
                        % (self.clean["two"][0].stdout,))
        joined = "\n".join(problems)
        self.assertIn("preroll_bone_reads", joined, "the red does not name the cell it is about:\n%s" % joined)
        self.assertIn("expected", joined, "the red does not name what was expected:\n%s" % joined)
        print("[T334] B: doctored two-model reads=%r and models_skipped=%r (clean: %r and 1)"
              % (support.reads_of(self.doctored["two"], "B")[0],
                 support.frames_of(self.doctored["two"], "B")[0].get("models_skipped"),
                 support.reads_of(self.clean["two"][1], "B")[0]))

    def test_the_doctoring_moves_no_frame_byte(self):
        for tag in TAGS + ("two",):
            mine = support.frame_bytes(self.clean[tag][1], "clean " + tag)
            other = support.frame_bytes(self.doctored[tag], "doctored " + tag)
            self.assertEqual(mine, other, "the doctored %s reading carries other rigid body / bone bytes than the"
                                          " clean one: the counter-proof must not change anything but the cells it"
                                          " changes" % tag)
        frames = support.frames_of(self.clean["two"][1], "C")
        print("[T334] C: %d frame(s) of %d rigid body row(s) and %d bone row(s) each, byte for byte the same in the"
              " clean reading and the doctored one"
              % (len(frames), len(frames[0].get("bodies") or []), len(frames[0].get("bones") or [])))


if __name__ == "__main__":
    unittest.main(verbosity=2)
