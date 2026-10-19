#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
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
from test_92_control_port import Port           # noqa: E402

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


def preroll_only_belongs_to_export_problems(rt_arm, ex_arm):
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




class TheSeedTransientTest(unittest.TestCase):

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
