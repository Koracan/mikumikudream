#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The start frame's menu row asks through the shared dialog helper, and only an answer writes."""
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import menu_row_support  # noqa: E402

ROW = "mmdm_action_edit_start_frame"
ANSWERED = 37
MARK = "[T4106] "

PROBE = """
out['start_before'] = start_before
out['start_after'] = _invoke('timeline')['data']['start_frame']
"""
BEFORE = 'start_before = _invoke("timeline")["data"]["start_frame"]\n'

_ARMS = {}


def an_arm(name, *arguments):
    if name not in _ARMS:
        _ARMS[name] = menu_row_support.run_row(*arguments, before=BEFORE)
    return _ARMS[name]


def the_answered_arm():
    return an_arm("answered", ROW, "integer", ANSWERED, PROBE)


def the_dismissed_arm():
    return an_arm("dismissed", ROW, "integer", None, PROBE)


def the_offscreen_arm():
    return an_arm("offscreen", ROW, None, None, PROBE)


class TheStartFrameRowTest(unittest.TestCase):

    def test_the_box_opens_on_the_session_value_over_the_whole_frame_range(self):
        run = the_answered_arm()
        self.assertEqual(run.exit_code, 0, run.text)
        reading = run.the_reading()
        self.assertEqual(len(reading["asked"]), 1,
                         "the row asked for %d dialogs, not one: %r" % (len(reading["asked"]), reading["asked"]))
        self.assertIn("set_start_frame", reading["called"],
                      "the answered number never reached set_start_frame: %r" % (reading["called"],))
        self.assertEqual(reading["start_after"], ANSWERED,
                         "the session's start frame is %r after the box answered %r"
                         % (reading["start_after"], ANSWERED))
        print("%s answered: %r" % (MARK, reading))

    def test_a_dismissed_box_writes_nothing_and_calls_no_operator(self):
        run = the_dismissed_arm()
        self.assertEqual(run.exit_code, 0, "a dismissal is an answer and not a failure: %s" % run.text)
        reading = run.the_reading()
        self.assertEqual(reading["start_after"], reading["start_before"],
                         "the start frame moved from %r to %r although the box was dismissed"
                         % (reading["start_before"], reading["start_after"]))
        self.assertNotIn("set_start_frame", reading["called"],
                         "a dismissed box still called %r" % (reading["called"],))
        print("%s dismissed: %r" % (MARK, run.sentence_lines()))

    def test_the_offscreen_guard_says_nobody_can_answer_and_returns(self):
        run = the_offscreen_arm()
        self.assertEqual(run.exit_code, 0, "the offscreen row did not end green: %s" % run.text)
        reading = run.the_reading()
        self.assertEqual(reading["asked"], [],
                         "a dialog was asked for on the offscreen platform, where nobody can answer one: %r"
                         % (reading["asked"],))
        self.assertEqual(reading["start_after"], reading["start_before"],
                         "the start frame moved from %r to %r although nobody was asked"
                         % (reading["start_before"], reading["start_after"]))
        self.assertNotIn("set_start_frame", reading["called"],
                         "the offscreen row still called %r" % (reading["called"],))
        print("%s offscreen: %r" % (MARK, run.sentence_lines()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
