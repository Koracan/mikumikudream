#!/usr/bin/env python3
"""预滚两段只属于导出那一份的世界种子：实时那份没有播种暂态，而且它真的没跑过那两段。

拆自 tests/test_115_switching_and_resetting.py（1501 行）：共用的起跑口与臂在
tests/switch_reset_support.py。

读数是**一条算术**：世界的步数账 = 可见帧的 N × 帧数 + 这一次建世界带的那两段（实时那份
0+0）。两条臂各自点名：timeline_dump 那两跑（同一个夹具、同一串请求、只差 `--preview`）读
「这一次建世界带的那两段」，以及「重置落在游标那一帧」那一条（世界落后游标时重置不重放中间
那些帧）。
"""
# WINDOW-MODULE: 本模块起窗口进程（两次 timeline_dump（同一个夹具、同一串请求、只差 --preview）），所以它在 tests/run_all_collect.py 的
#   WINDOW_COLD_START_BUDGETS 里有一笔预算；那个数由 worker 真的数出来（数在 subprocess.Popen
#   那条缝上），不是按耗时估的。
import json
import os
import re
import subprocess
import sys
import unittest


HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _extra in (HERE, TOOLS):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

import hashing  # noqa: E402
from test_13_gui_shell import gui_environment   # noqa: E402
from test_92_control_port import Port           # noqa: E402 —— 既有那个起窗口的 harness

import tmp_root                                 # noqa: E402

from switch_reset_support import (EXPORT,
                               REAL_TIME,
                               SEED_BLEND,
                               SEED_HOLD,
                               WORLD_STEPS,
                               fold,
                               number_of,
                               problems_named,
                               reset_at_the_cursor_arm,
                               reset_lands_on_that_frame_problems,
                               the_real_time_world_seeded_at_start_arm,
                               timeline_dump_arm)

# ------------------------------------------------------------------ 种子暂态那一族（预滚只属于导出那份）

def preroll_only_belongs_to_export_problems(rt_arm, ex_arm):
    """**预滚两段只属于导出那一份的世界种子**：两条臂各自的步数账 = 可见帧的 N × 帧数 + 那两段。空 = 一致。

    两条臂读的是 timeline_dump 交出来的同一份报告（同一个夹具、同一串请求、只差 --preview），比的是
    **这四个数**：世界一共走了多少步、这一次建世界带的那两段（种子的暂态）、求值了几次、每帧几个子步。
    实时那一份的两段必须是 0+0（没有播种暂态），导出那一份必须不是；而两条臂的步数差必须**恰好**等于
    那两段之差 —— 这一条把"预滚只属于导出"钉成一条算术，不是一句靠散文推的话。

    边界（判据自己钉住它）：这条算术读的是**一次请求**、而且那一次**只建一次世界**（rewinds=0）的臂 ——
    那样"世界的步数账"才等于"求值次数 × N + 那两段"（多次请求里有重建、有缓存命中：那几个数是累计的，
    与"当前这个世界走了多少步"不是一回事）。
    """
    problems = []
    readings = {}
    for label, arm, want_transient in (("the real-time arm", rt_arm, False),
                                       ("the export arm", ex_arm, True)):
        requests = arm.get("requests")
        rewinds = number_of(arm, "rewinds", None)
        if not isinstance(requests, list) or len(requests) != 1 or rewinds != 0:
            problems.append("%s: this arm is not the single-request arm this arithmetic needs (requests=%r"
                            " rewinds=%r): the step ledger belongs to the CURRENT world, so a run with"
                            " rebuilds or cache hits reads cumulative numbers"
                            % (label, None if not isinstance(requests, list) else len(requests), rewinds))
            continue
        blend = number_of(arm, SEED_BLEND, None)
        hold = number_of(arm, SEED_HOLD, None)
        steps = number_of(arm, WORLD_STEPS, None)
        evaluations = number_of(arm, "evaluations", None)
        substeps = number_of(arm, "substeps", None)
        if None in (blend, hold, steps, evaluations, substeps):
            problems.append("%s: the run does not report the four numbers this criterion reads (%s=%r %s=%r %s=%r"
                            " evaluations=%r substeps=%r)"
                            % (label, WORLD_STEPS, arm.get(WORLD_STEPS), SEED_BLEND, arm.get(SEED_BLEND),
                               SEED_HOLD, arm.get(SEED_HOLD), arm.get("evaluations"), arm.get("substeps")))
            continue
        readings[label] = (blend, hold, steps, evaluations, substeps)
        expected = evaluations * substeps + blend + hold
        if steps != expected:
            problems.append("%s: the world took %d steps while %d evaluation(s) x %d substep(s) + a %d+%d step"
                            " transient = %d (this criterion compares those two numbers)"
                            % (label, steps, evaluations, substeps, blend, hold, expected))
        if want_transient and blend + hold <= 0:
            problems.append("%s: this run's world was seeded with NO transient (%s=%d %s=%d) while the export copy"
                            " is defined as running the profile's pre-roll from the start frame: the export bytes"
                            " would not be the export world"
                            % (label, SEED_BLEND, blend, SEED_HOLD, hold))
        if not want_transient and (blend, hold) != (0, 0):
            problems.append("%s: this run's world was seeded with a %d+%d step transient (%s=%d %s=%d) while the"
                            " real-time copy carries NO seed transient (its rigid bodies sit on the pose of the"
                            " frame it was built on, at zero velocity): the real-time copy would then be the"
                            " export world" % (label, blend, hold, SEED_BLEND, blend, SEED_HOLD, hold))
    if len(readings) == 2:
        rt = readings["the real-time arm"]
        ex = readings["the export arm"]
        got = ex[2] - rt[2]
        want = (ex[0] + ex[1]) - (rt[0] + rt[1])
        if got != want:
            problems.append("the two arms' step counts differ by %d while the two seed transients differ by %d"
                            " (real-time %d+%d, export %d+%d): the difference between the two copies must be"
                            " exactly the export copy's transient"
                            % (got, want, rt[0], rt[1], ex[0], ex[1]))
    return problems



# ------------------------------------------------------------------ 种子暂态那一族（预滚只属于导出那份）

class TheSeedTransientTest(unittest.TestCase):
    """**预滚两段只属于导出那一份的世界种子**：实时那份没有播种暂态，而且它真的没跑过那两段。

    两条臂各自点名：timeline_dump 那两跑（同一个夹具、同一串请求、只差 --preview）读"这一次建世界带的那两段"
    与世界的步数账；再加一条脚本臂（世界落后游标时的重置）读"重置之后那一帧的字节 = 一个在那一帧被种下的
    实时世界的字节"。
    """

    @classmethod
    def setUpClass(cls):
        cls.rt_dump = timeline_dump_arm(REAL_TIME)
        cls.ex_dump = timeline_dump_arm(EXPORT)
        cls.lag = reset_at_the_cursor_arm()
        cls.seeded_at_start = the_real_time_world_seeded_at_start_arm()
        print("[T115] the seed transient: real-time steps=%s preroll=(%s,%s) evaluations=%s substeps=%s |"
              " export steps=%s preroll=(%s,%s) evaluations=%s substeps=%s"
              % (cls.rt_dump.get(WORLD_STEPS), cls.rt_dump.get(SEED_BLEND), cls.rt_dump.get(SEED_HOLD),
                 cls.rt_dump.get("evaluations"), cls.rt_dump.get("substeps"),
                 cls.ex_dump.get(WORLD_STEPS), cls.ex_dump.get(SEED_BLEND), cls.ex_dump.get(SEED_HOLD),
                 cls.ex_dump.get("evaluations"), cls.ex_dump.get("substeps")))
        print("[T115] the reset at the cursor frame: %s" % fold(cls.lag["log"], 700))
        print("[T115] the reset frame's bytes: reset-at-the-cursor %s | a real-time world seeded on that frame %s"
              " | the world's own frame %s"
              % (cls.lag["reset_sha256"][:16], cls.seeded_at_start["sha256"][:16],
                 cls.lag["world_sha256"][:16]))

    def test_the_pre_roll_belongs_to_the_export_copy_only(self):
        problems = preroll_only_belongs_to_export_problems(self.rt_dump, self.ex_dump)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_real_time_run_that_carried_the_export_transient_turns_that_criterion_red(self):
        control = preroll_only_belongs_to_export_problems(self.rt_dump, self.ex_dump)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        problems = preroll_only_belongs_to_export_problems(self.ex_dump, self.ex_dump)
        self.assertTrue(problems, "a real-time run that ran the export pre-roll is still judged as fine")
        self.assertTrue(problems_named(problems, SEED_BLEND) or problems_named(problems, WORLD_STEPS),
                        "the red does not name the numbers it compared: %r" % (problems,))
        stripped = dict(self.ex_dump)
        stripped[SEED_BLEND] = 0
        stripped[SEED_HOLD] = 0
        stripped[WORLD_STEPS] = stripped["evaluations"] * stripped["substeps"]
        problems = preroll_only_belongs_to_export_problems(stripped, stripped)
        self.assertTrue(problems, "an export run seeded without its transient is still judged as fine")
        self.assertTrue(problems_named(problems, SEED_BLEND),
                        "the red does not name the seed transient: %r" % (problems,))

    def test_the_reset_lands_on_that_frame_bit_for_bit(self):
        problems = reset_lands_on_that_frame_problems("the reset with the world lagging the cursor",
                                                      self.lag["reset_sha256"], self.seeded_at_start["sha256"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_reset_that_landed_on_another_frame_turns_that_criterion_red(self):
        control = reset_lands_on_that_frame_problems("the reset with the world lagging the cursor",
                                                     self.lag["reset_sha256"], self.seeded_at_start["sha256"])
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        problems = reset_lands_on_that_frame_problems("the reset with the world lagging the cursor",
                                                      self.lag["world_sha256"], self.seeded_at_start["sha256"])
        self.assertTrue(problems, "the world's own frame bytes pass as the reset's frame bytes")
        joined = "\n".join(problems)
        self.assertIn(self.lag["world_sha256"][:12], joined)
        self.assertIn(self.seeded_at_start["sha256"][:12], joined)




if __name__ == "__main__":
    unittest.main(verbosity=2)

if __name__ == "__main__":
    unittest.main(verbosity=2)
