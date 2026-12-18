#!/usr/bin/env python3
# SELF-TEST-MODULE: tests/run_all.py -- the stall detector, the one anti-hang bound left
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if TESTS not in sys.path:
    sys.path.insert(0, TESTS)

import run_all            # noqa: E402
import run_all_harness as harness  # noqa: E402


class FakeClock(object):

    def __init__(self, now=0.0):
        self.now = float(now)

    def __call__(self):
        return self.now


class FakeProcess(object):

    def __init__(self):
        self.killed = 0

    def kill(self):
        self.killed += 1


class TheBoundIsOneTimerTest(unittest.TestCase):

    def test_the_timer_resets_only_when_a_new_module_starts(self):
        clock = FakeClock()
        watch = run_all.StallWatch(360.0, clock=clock, poll=0.01)
        handed_back = FakeProcess()
        watch.module_started(0, handed_back)
        watch.module_finished(0)
        live = []
        for index in range(1, 11):
            clock.now += 300.0
            self.assertIsNone(watch.overdue(),
                              "a new module started 300s ago (the limit is 360s): nothing may be killed")
            live.append(FakeProcess())
            watch.module_started(index, live[-1])
        clock.now = 3359.0
        self.assertIsNone(watch.overdue(), "just under the limit: nothing may be killed yet")
        clock.now = 3360.0
        note = watch.overdue()
        self.assertIsNotNone(note, "no new module has started for 360.0s: the one bound has to fire")
        self.assertIn("no new module has started for 360.0s", note)
        self.assertIn("the limit is 360s", note)
        self.assertIn(run_all.STALL_TIMEOUT_ENV, note)
        self.assertEqual(handed_back.killed, 0,
                         "the module that already handed its account back was not running any more")
        self.assertEqual([process.killed for process in live], [1] * len(live),
                         "every module that was still running is killed exactly once")
        self.assertEqual(watch.take_note(7), note, "each killed module is handed that note")
        self.assertIsNone(watch.take_note(7), "and it is handed back only once")
        clock.now = 5000.0
        self.assertIsNone(watch.overdue(), "no live module left: there is nothing to judge")
        watch.module_started(99, FakeProcess())
        self.assertIsNone(watch.overdue(), "a new module just started: the timer is reset")


class AnOrdinaryRunIsGreenTest(unittest.TestCase):

    def test_a_normal_run_never_trips_it(self):
        repo = harness.make_repo("stall-quiet", {
            "test_aaa_many.py": harness.trivial_module(cases=16)})
        proc = harness.run(repo, "-j", "4", env={run_all.STALL_TIMEOUT_ENV: "8"})
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        body = harness.result_body(proc)
        self.assertEqual(len(harness.case_records(proc)), 16,
                         "the fixture really is a 16-case run: %s" % body)
        self.assertNotIn("no new module has started", blob)
        self.assertNotIn("[UNKNOWN]", blob)
        self.assertEqual(harness.account(body)["problems"], [])
        self.assertIn("passed 16", harness.result_line(proc), harness.result_line(proc))


if __name__ == "__main__":
    unittest.main(verbosity=2)
