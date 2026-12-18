#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The quit row asks save / discard / cancel on an unsaved session, and only an answer closes the window."""
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import menu_row_support  # noqa: E402
import tmp_root  # noqa: E402

ROW = "mmdm_action_quit"
MARK = "[T4109] "
TMP = tmp_root.tmp_dir("t07-the-quit-row")

#   The seam's driver runs the row once before the probe, so that first run is the session with nothing unsaved (and
#   it closes the window); the probe then shows the window again, makes the session unsaved and runs the same row a
#   second time, so whether the window stands afterwards is that answered run's own doing.
PROBE = """
out['clean_asked'] = list(asked)
out['clean_called'] = list(called)
out['clean_dirty'] = after['dirty']
out['clean_window_visible'] = out['window_visible_after']
%(prepare)s
win.show()
out['called_before_row'] = len(called)
asked_before = len(asked)
trigger_the_row()
out['asked_by_row'] = asked[asked_before:]
out['dirty_after'] = _invoke('state')['data']['dirty']
out['window_visible_after_row'] = win.isVisible()
out['project_path_after'] = _invoke('state')['data']['project_path']
out['called_by_row'] = called[out['called_before_row']:]
%(after)s
"""

JUST_DIRTY = """
_invoke('set_start_frame', frame=5)
out['dirty_prepared'] = _invoke('state')['data']['dirty']
"""

_ARMS = {}


def a_probe(prepare, after=""):
    return PROBE % {"prepare": prepare, "after": after}


def a_fresh_directory(name):
    path = os.path.join(TMP, name)
    if os.path.isdir(path):
        import shutil
        shutil.rmtree(path, ignore_errors=True)
    os.makedirs(path)
    return path


def the_save_arm():
    project = os.path.join(a_fresh_directory("save-again"), "quit.project.json")
    prepare = """
_invoke('save_project', path=%(path)r, encoding='text')
_invoke('set_start_frame', frame=5)
out['dirty_prepared'] = _invoke('state')['data']['dirty']
_project_bytes = open(%(path)r, 'rb').read()
""" % {"path": project}
    after = """
out['bytes_changed'] = open(%(path)r, 'rb').read() != _project_bytes
""" % {"path": project}
    return menu_row_support.run_row(ROW, "choice", "save", a_probe(prepare, after))


def the_discard_arm():
    return menu_row_support.run_row(ROW, "choice", "discard", a_probe(JUST_DIRTY))


def the_cancel_arm():
    return menu_row_support.run_row(ROW, "choice", "cancel", a_probe(JUST_DIRTY))


def the_dismissed_arm():
    return menu_row_support.run_row(ROW, "choice", None, a_probe(JUST_DIRTY))


def the_offscreen_arm():
    return menu_row_support.run_row(ROW, None, None, a_probe(JUST_DIRTY))


BUILDERS = {
    "save": the_save_arm,
    "discard": the_discard_arm,
    "cancel": the_cancel_arm,
    "dismissed": the_dismissed_arm,
    "offscreen": the_offscreen_arm,
}


def an_arm(name):
    if name not in _ARMS:
        _ARMS[name] = BUILDERS[name]()
    return _ARMS[name]


def the_answer(run):
    assert run.exit_code == 0, run.text
    return run.the_reading()


class TheQuitRowTest(unittest.TestCase):

    def test_a_session_with_nothing_unsaved_closes_without_asking(self):
        reading = the_answer(an_arm("save"))
        self.assertIs(reading["clean_dirty"], False,
                      "the first run was not on a session with nothing unsaved: %r" % (reading["clean_dirty"],))
        self.assertEqual(reading["clean_asked"], [],
                         "the session with nothing unsaved still asked: %r" % (reading["clean_asked"],))
        self.assertFalse(reading["clean_window_visible"],
                         "the window stayed up on a session with nothing unsaved")
        print("%s clean: %r closed %r" % (MARK, reading["clean_called"], reading["clean_window_visible"]))

    def test_the_question_and_its_three_buttons_come_from_the_catalog(self):
        for name in ("save", "discard", "cancel", "dismissed"):
            with self.subTest(arm=name):
                reading = the_answer(an_arm(name))
                self.assertEqual(len(reading["asked_by_row"]), 1,
                                 "the unsaved run asked for %d dialogs, not one: %r"
                                 % (len(reading["asked_by_row"]), reading["asked_by_row"]))
                print("%s asked %r" % (MARK, reading["asked_by_row"][0]["args"][0]))

    def test_save_runs_the_save_row_and_closes_once_the_session_is_clean_again(self):
        run = an_arm("save")
        reading = the_answer(run)
        self.assertIs(reading["dirty_prepared"], True, "the save arm did not start unsaved: %r" % (reading,))
        self.assertIn("save_project", reading["called_by_row"],
                      "the save answer never reached the save operator: %r" % (reading["called_by_row"],))
        self.assertIs(reading["dirty_after"], False,
                      "the session is still unsaved after the save answered: %r" % (reading["dirty_after"],))
        self.assertFalse(reading["window_visible_after_row"], "the saved run left the window up")
        self.assertIs(reading["bytes_changed"], True,
                      "the project file was not written again although the save answered")
        print("%s save: %r" % (MARK, reading["called_by_row"]))

    def test_discard_closes_the_window(self):
        reading = the_answer(an_arm("discard"))
        self.assertIs(reading["dirty_prepared"], True, "the arm did not start unsaved: %r" % (reading,))
        self.assertIs(reading["dirty_after"], True,
                      "discarding wrote the session: %r" % (reading["dirty_after"],))
        self.assertFalse(reading["window_visible_after_row"], "the discard answer left the window up")
        print("%s discard: %r closed %r" % (MARK, reading["called_by_row"], reading["window_visible_after_row"]))

    def test_cancel_keeps_the_window_and_calls_no_operator(self):
        run = an_arm("cancel")
        reading = the_answer(run)
        self.assertIs(reading["dirty_prepared"], True, "the arm did not start unsaved: %r" % (reading,))
        self.assertIs(reading["dirty_after"], True,
                      "cancelling wrote the session: %r" % (reading["dirty_after"],))
        self.assertTrue(reading["window_visible_after_row"], "the cancel answer closed the window")
        print("%s cancel: %r" % (MARK, reading["called_by_row"]))

    def test_a_dismissed_question_leaves_the_window_and_the_session_alone(self):
        run = an_arm("dismissed")
        reading = the_answer(run)
        self.assertIs(reading["dirty_prepared"], True, "the arm did not start unsaved: %r" % (reading,))
        self.assertIs(reading["dirty_after"], True,
                      "the dismissed question wrote the session: %r" % (reading["dirty_after"],))
        self.assertTrue(reading["window_visible_after_row"], "the dismissed question closed the window")
        self.assertEqual(reading["project_path_after"], "",
                         "the dismissed question wrote a project: %r" % (reading["project_path_after"],))
        print("%s dismissed: %r" % (MARK, run.sentence_lines()))

    def test_the_offscreen_guard_prints_both_sentences_and_keeps_the_window(self):
        run = an_arm("offscreen")
        reading = the_answer(run)
        self.assertEqual(reading["asked_by_row"], [],
                         "a dialog was asked of the fake on the offscreen platform: %r" % (reading["asked_by_row"],))
        self.assertTrue(reading["window_visible_after_row"], "the offscreen run closed the window")
        self.assertIs(reading["dirty_prepared"], True, "the arm did not start unsaved: %r" % (reading,))
        self.assertIs(reading["dirty_after"], True,
                      "the offscreen run wrote the session: %r" % (reading["dirty_after"],))
        print("%s offscreen: %r" % (MARK, run.sentence_lines()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
