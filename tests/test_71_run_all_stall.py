#!/usr/bin/env python3
# SELF-TEST-MODULE: tests/run_all.py -- the stall detector, the one anti-hang bound left
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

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

    def test_the_timer_resets_only_when_a_new_block_starts(self):
        clock = FakeClock()
        watch = run_all.StallWatch(360.0, clock=clock, poll=0.01)
        handed_back = FakeProcess()
        watch.block_started(0, handed_back)
        watch.block_finished(0)
        live = []
        for index in range(1, 11):
            clock.now += 300.0
            self.assertIsNone(watch.overdue(),
                              "a new block started 300s ago (the limit is 360s): nothing may be killed")
            live.append(FakeProcess())
            watch.block_started(index, live[-1])
        clock.now = 3359.0
        self.assertIsNone(watch.overdue(), "just under the limit: nothing may be killed yet")
        clock.now = 3360.0
        note = watch.overdue()
        self.assertIsNotNone(note, "no new block has started for 360.0s: the one bound has to fire")
        self.assertIn("no new block has started for 360.0s", note)
        self.assertIn("the limit is 360s", note)
        self.assertIn(run_all.STALL_TIMEOUT_ENV, note)
        self.assertEqual(handed_back.killed, 0,
                         "the block that already handed its account back was not running any more")
        self.assertEqual([process.killed for process in live], [1] * len(live),
                         "every block that was still running is killed exactly once")
        self.assertEqual(watch.take_note(7), note, "each killed block is handed that note")
        self.assertIsNone(watch.take_note(7), "and it is handed back only once")
        clock.now = 5000.0
        self.assertIsNone(watch.overdue(), "no live block left: there is nothing to judge")
        watch.block_started(99, FakeProcess())
        self.assertIsNone(watch.overdue(), "a new block just started: the timer is reset")

    def test_the_bound_is_a_flat_constant_with_an_override_knob(self):
        self.assertEqual(run_all.stall_timeout(), 360.0, "the flat constant")
        self.assertEqual(run_all.stall_timeout_text(), "360s", "not overridden: the value as it is")
        os.environ[run_all.STALL_TIMEOUT_ENV] = "2.5"
        try:
            self.assertEqual(run_all.stall_timeout(), 2.5)
            self.assertIn("2.5s", run_all.stall_timeout_text())
            self.assertIn("overridden by $%s" % run_all.STALL_TIMEOUT_ENV, run_all.stall_timeout_text())
        finally:
            del os.environ[run_all.STALL_TIMEOUT_ENV]
        self.assertEqual(run_all.stall_timeout(), 360.0, "and it goes back to the constant")
        for rotten in ("", "0", "-3", "many"):
            os.environ[run_all.STALL_TIMEOUT_ENV] = rotten
            try:
                self.assertEqual(run_all.stall_timeout(), 360.0,
                                 "%r is not a usable bound: it has to fall back to the constant" % rotten)
            finally:
                del os.environ[run_all.STALL_TIMEOUT_ENV]


class AnOrdinarySplitRunIsGreenTest(unittest.TestCase):

    def test_a_normal_split_run_never_trips_it(self):
        blocks = tuple(("b%02d" % index, "product paths disjoint, no shared mutable state", index)
                       for index in range(16))
        repo = harness.make_repo("stall-quiet", {
            "test_aaa_many.py": harness.blocked_module(blocks=blocks, cases=16)})
        proc = harness.run(repo, "-j", "4", env={run_all.STALL_TIMEOUT_ENV: "8"})
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        body = harness.result_body(proc)
        self.assertEqual(len([line for line in body.splitlines() if line.startswith("[BLOCK] ")]), 16,
                         "the fixture really is a 16-block run: %s" % body)
        self.assertNotIn("no new block has started", blob)
        self.assertNotIn("[UNKNOWN]", body)
        self.assertEqual(harness.account(body)["problems"], [])
        self.assertIn("passed 16", harness.result_line(proc), harness.result_line(proc))
        self.assertIn("stall-timeout = 8s (overridden by $%s)" % run_all.STALL_TIMEOUT_ENV, body)


if __name__ == "__main__":
    unittest.main(verbosity=2)
