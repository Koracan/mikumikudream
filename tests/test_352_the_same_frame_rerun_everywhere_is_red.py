#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 21 的反证：把"同帧重跑只在导出预览成立"这条判断退回去，351 的第一条必红。

注入是产品级的：$MMDM_TIMELINE_RERUN_THE_SAME_FRAME_EVERYWHERE=1 让同帧重跑在实时预览里也成立（就是这个
改动之前的样子），产品自己在第一次问世界时往会话自己的 log 里打一行 [WARN] ... TEST INJECTION ...；器械把
那一行照原样交给 stderr。读数与第一条判据同一支器械、同一份样机、同一段脚本（见 test_351）。

判什么
------
一、产品自己说出这是注入：注入那一臂的 stderr 里有那一行，点名开关、带 [WARN] 与 TEST INJECTION；不注入的
   那一臂一个字也没有。
二、不注入的那一臂在第一条判据上是绿的：红的不是判据本身。
三、注入那一臂上第一条判据必红，且红里点名判什么（哪一条预览的那一段）/ 期望什么（none、0）/ 实际拿到什么
   （same-frame-rerun、1）。
四、注入只改那一段的 reason 与 rewinds 两格：其余每一格、每一段逐位相同，包含导出那一臂的 no-snapshot / 1
   —— 这条注入退的是"实时预览要不要重跑世界"，不是导出预览的读数。

为什么它仍然绿（产品换一种同样正确的写法）
------------------------------------------
一到三读的是产品自报的读数与它自己那一行警告，不读源码文本；四判的是两臂逐格相等，与那条判断写在哪儿、
用什么开关退回去无关。换一种同样正确的注入写法（例如让策略自己读一个"预览"以外的标记）只要读数差与警告
名还在，它就绿。

判不了什么
----------
- 这条注入改变的是实时那一臂的世界状态（它就是要退回那次重跑），所以两臂的*字节*不同：这一族注入不是
  "只改账"那一族（$MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT 也一样）。这一条判据一格字节也不判。
- 不判导出预览在同帧重跑下的字节：那一半由 test_111 的 TheSameFrameRerunJudgmentTest 判。
- 不判时长：两臂一格墙钟也没有。
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import test_351_the_same_frame_rerun_belongs_to_export as base  # noqa: E402

INJECTION = "MMDM_TIMELINE_RERUN_THE_SAME_FRAME_EVERYWHERE"

#: 注入只许动这一段：同帧编辑在实时预览上是不是重跑世界。
MOVED = ("real-time/same-frame-edit",)
MOVED_CELLS = ("reason", "rewinds")


def a_run(injected):
    reading, rows = base.read_the_arms({INJECTION: "1"} if injected else {})
    return {"rows": rows, "stderr": reading.stderr}


_RUNS = {}


def run(injected):
    if injected not in _RUNS:
        _RUNS[injected] = a_run(injected)
    return _RUNS[injected]


class TheSameFrameRerunEverywhereIsRedTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.good = run(False)
        cls.injected = run(True)

    def test_the_product_says_the_injection_is_on(self):
        text = self.injected["stderr"]
        self.assertIn(INJECTION, text, "the injected arm's stderr does not name %s at all: %r"
                      % (INJECTION, text[-800:]))
        self.assertIn("[WARN]", text)
        self.assertIn("TEST INJECTION", text)
        line = [row for row in text.splitlines() if "TEST INJECTION" in row][0]
        self.assertNotIn("TEST INJECTION", self.good["stderr"],
                         "the arm that injects nothing printed a TEST INJECTION line against itself: %r"
                         % self.good["stderr"][-800:])
        print("[T352] A: %s" % line[:220])

    def test_the_control_arm_passes_the_criterion(self):
        problems = base.judge(self.good["rows"])
        self.assertEqual(problems, [], "the control arm is not green, so the counter-proof would spin on"
                                       " nothing:\n%s" % "\n".join(problems))
        print("[T352] B: the control arm holds: the real-time edit keeps the world, the export edit rebuilds it")

    def test_the_injected_arm_is_red_and_names_what_it_reads(self):
        red = base.judge(self.injected["rows"])
        self.assertTrue(red, "an arm that reruns the same frame in the real-time preview still passes as \"the"
                             " same-frame rerun belongs to the export preview\": the criterion spins on nothing")
        joined = " ".join(red)
        self.assertIn(base.REALTIME_EDIT, joined, "the red does not say what it judged: %s" % joined[:400])
        self.assertIn("same-frame-rerun", joined, "the red does not say what it read: %s" % joined[:400])
        self.assertIn("'none'", joined, "the red does not say what it expected: %s" % joined[:400])
        row = base.by_name(self.injected["rows"])[base.REALTIME_EDIT]
        print("[T352] C: injected %r rewinds=%d -> %s" % (row["reason"], row["rewinds"], red[0][:220]))

    def test_the_injection_moves_only_the_realtime_reason_and_rewinds(self):
        good = base.by_name(self.good["rows"])
        injected = base.by_name(self.injected["rows"])
        self.assertEqual(sorted(good), sorted(injected), "the two arms do not even report the same arms")
        cells = [name for name in good[base.REALTIME_EDIT] if name not in ("tag", "line", "name")]
        self.assertEqual(sorted(cells), sorted(("reason", "rewinds", "beats", "world_frame", "host_bodies")),
                         "this counter-proof reads the cells %s and the instrument prints %s: the two are not the"
                         " same row shape" % (sorted(cells), sorted(good[base.REALTIME_EDIT])))
        for name in sorted(good):
            for cell in cells:
                if name in MOVED and cell in MOVED_CELLS:
                    continue
                self.assertEqual(good[name][cell], injected[name][cell],
                                 "the injection moved %r at %r (%r -> %r): what it undoes is the real-time"
                                 " preview's same-frame rerun, not another cell of this reading"
                                 % (cell, name, good[name][cell], injected[name][cell]))
        self.assertNotEqual(good[base.REALTIME_EDIT]["reason"], injected[base.REALTIME_EDIT]["reason"],
                            "the two arms report the same reason on the real-time edit: this arm never took the"
                            " rerun back")
        print("[T352] D: %d arm(s) x %d cell(s) identical; only %s.%s differ"
              % (len(good), len(cells), MOVED[0], "/".join(MOVED_CELLS)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
