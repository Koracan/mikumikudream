#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 07 的反证：把预滚退回"全部骨"。

这一条判什么：

一、产品级注入 $MMDM_PHYSICS_ALL_BONES=1（产品自己打一行 TEST INJECTION）让预滚对每个模型的每根骨插值：
   333 那两条判词在注入臂上必红并点名"判什么（preroll_bone_reads）/ 期望什么 / 实际拿到什么"。同一份判词
   在干净臂上是绿的（333），所以红的不是判据本身。
二、注入臂这一格正是"全部骨"的价：注入读数 × 宿主骨数 = 干净读数 × 总骨数（这条等式与预滚摆几次无关，
   所以换一种同样正确的实现（少做一次摆正）它仍然绿）。骨数翻倍时注入臂也跟着翻倍，而干净臂不动。
三、注入只动这一格：两臂的帧字节（每一帧的刚体世界变换、每一根骨的姿态行）与 --ground-truth 的骨世界矩阵
   流逐位相同。预滚走几根骨不许改掉世界。
四、注入自己说得清：那行 [WARN] 里有开关名与 TEST INJECTION，干净臂里没有。

不判什么：不判注入臂的时长；不判"别的注入不在这里"；不读 src/，不取钟。"""
import unittest

import preroll_host_bones_support as support

support.use("334")

INJECTED = {support.ALL_BONES_ENV: "1"}


class TheWholeBonePrerollIsRed(unittest.TestCase):
    """一至四：注入之后第 1 条必红，这一格退回"全部骨"的价，而世界一格不动。"""

    @classmethod
    def setUpClass(cls):
        cls.clean = {}
        cls.injected = {}
        for tag, second in (("base", None), ("wide", None), ("two", "free")):
            clean = support.probe("clean-" + tag, tag if tag != "two" else "base", second=second,
                                  ground_truth=True)
            injected = support.probe("injected-" + tag, tag if tag != "two" else "base", second=second,
                                     env=INJECTED, ground_truth=True)
            for where, (proc, data, _) in (("the arm without the injection", clean),
                                           ("the injected arm", injected)):
                support.premise(proc, data, "%s (%s)" % (tag, where))
            cls.clean[tag] = clean
            cls.injected[tag] = injected

    def test_the_injected_run_turns_the_first_item_red(self):
        problems = []
        for tag in ("base", "wide"):
            problems += support.cost_problems(self.injected[tag][1], "the injected %s model" % tag)[0]
        problems += support.invariance_problems(self.injected["wide"][1], self.injected["base"][1],
                                                "the injected eight-bone model")
        self.assertTrue(problems, "the injected run rolled the pre-roll back to every bone and the criterion"
                                  " stayed green:\n%s" % (self.injected["base"][0].stdout,))
        joined = "\n".join(problems)
        for needle in ("preroll_bone_reads", "expected", "got"):
            self.assertIn(needle, joined, "the red does not name %r:\n%s" % (needle, joined))
        ratio = []
        for tag in ("base", "wide"):
            clean_reads = support.reads_of(self.clean[tag][1], "the clean %s model" % tag)[0]
            injected_reads = support.reads_of(self.injected[tag][1], "the injected %s model" % tag)[0]
            hosts = len(support.host_bones_of(self.clean[tag][1]))
            bones = len(support.bone_rows(self.clean[tag][1], "the clean %s model" % tag))
            if clean_reads <= 0:
                raise AssertionError("the arm without the injection reads preroll_bone_reads=%r: the two arms"
                                     " cannot be compared" % (clean_reads,))
            if injected_reads * hosts != clean_reads * bones:
                ratio.append("the injected %s model reads preroll_bone_reads=%r and the clean arm %r, over %d"
                             " bone(s) of which %d carry a rigid body: expected the injected arm to pay every bone,"
                             " i.e. %r (clean x %d / %d): got %r"
                             % (tag, injected_reads, clean_reads, bones, hosts, clean_reads * bones // hosts, bones,
                                hosts, injected_reads))
        self.assertEqual(ratio, [], "\n".join(ratio))
        print("[T334] A: injected base reads=%r and wide=%r (clean: %r and %r); the red names: %s"
              % (support.reads_of(self.injected["base"][1], "A")[0],
                 support.reads_of(self.injected["wide"][1], "A")[0],
                 support.reads_of(self.clean["base"][1], "A")[0],
                 support.reads_of(self.clean["wide"][1], "A")[0], problems[0][:240]))

    def test_the_injected_preroll_visits_the_model_without_bodies(self):
        problems = support.invariance_problems(self.injected["two"][1], self.clean["two"][1],
                                               "the injected two-model project")
        problems += support.skipped_problems(self.injected["two"][1], 1, "the injected two-model project")
        self.assertTrue(problems, "the injection rolled the pre-roll back to every bone and the project with a"
                                  " model that holds no rigid body still read the clean arm's number:\n%s"
                                  % (self.injected["two"][0].stdout,))
        joined = "\n".join(problems)
        self.assertIn("preroll_bone_reads", joined, "the red does not name the cell it is about:\n%s" % joined)
        self.assertIn("expected", joined, "the red does not name what was expected:\n%s" % joined)
        print("[T334] B: injected two-model reads=%r and models_skipped=%r (clean: %r and 1)"
              % (support.reads_of(self.injected["two"][1], "B")[0],
                 support.frames_of(self.injected["two"][1], "B")[0].get("models_skipped"),
                 support.reads_of(self.clean["two"][1], "B")[0]))

    def test_the_injection_moves_no_frame_byte(self):
        for tag in ("base", "wide", "two"):
            mine = support.frame_bytes(self.clean[tag][1], "clean " + tag)
            other = support.frame_bytes(self.injected[tag][1], "injected " + tag)
            self.assertEqual(mine, other, "the injected %s run's frames carry other rigid body / bone bytes than the"
                                          " clean arm's: which bones the pre-roll walks must not change the world"
                             % tag)
            truth = self.clean[tag][2]
            self.assertIsNotNone(truth, "the clean %s arm wrote no --ground-truth document" % tag)
            self.assertEqual(truth, self.injected[tag][2],
                             "the injected %s run hands over other bone world matrices than the clean arm" % tag)
        frames = support.frames_of(self.clean["two"][1], "C")
        print("[T334] C: %d frame(s) of %d rigid body row(s), %d bone row(s) and %d ground-truth byte(s): byte for"
              " byte the same in the two arms"
              % (len(frames), len(frames[0].get("bodies") or []), len(frames[0].get("bones") or []),
                 len(self.clean["two"][2] or b"")))

    def test_the_injection_says_out_loud_that_it_is_one(self):
        text = self.injected["base"][0].stdout or ""
        self.assertIn(support.ALL_BONES_ENV, text, "the injected run does not name the switch it was given:\n%s"
                      % text)
        self.assertIn("[WARN]", text, "the injected run prints no warning line at all:\n%s" % text)
        self.assertIn("TEST INJECTION", text, "the warning does not say it is a test injection (a reading that cannot"
                                              " tell an injected run from a real one is not a reading):\n%s" % text)
        self.assertNotIn("TEST INJECTION", self.clean["base"][0].stdout or "",
                         "the arm without the injection claims a test injection")
        print("[T334] D: the injected arm names %s and says TEST INJECTION; the clean arm says neither"
              % support.ALL_BONES_ENV)


if __name__ == "__main__":
    unittest.main(verbosity=2)
