#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: every arm starts the window program, because the quit row and the window it closes are that program's own.
"""The quit row asks save / discard / cancel on an unsaved session, and only an answer closes the window."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import menu_row_support  # noqa: E402
import tmp_root  # noqa: E402

ROW = "mmdm_action_quit"
GUARD_SENTENCE = "nobody could answer it"
LEFT_OPEN = "the window was left open"
MARK = "[T4109] "
TMP = tmp_root.tmp_dir("t07-the-quit-row")
QUESTION = ["dialog.quit.title", "dialog.quit.question",
            [["save", "dialog.quit.save"], ["discard", "dialog.quit.discard"], ["cancel", "dialog.quit.cancel"]]]

#   The seam's driver runs the row once before the probe, so that first run is the session with nothing unsaved; the
#   probe then makes the session unsaved and runs the same row again with the dialog answered.
PROBE = """
import hashlib
out['clean_asked'] = list(asked)
out['clean_called'] = list(called)
out['clean_dirty'] = after['dirty']
%(prepare)s
out['called_before_row'] = len(called)
out['row'] = invoke('trigger_action', action=%(row)r)
out['dirty_after'] = _invoke('state')['data']['dirty']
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
    return PROBE % {"prepare": prepare, "after": after, "row": ROW}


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
_invoke('save_project', path=%(path)r)
_invoke('set_start_frame', frame=5)
out['sha_before'] = hashlib.sha256(open(%(path)r, 'rb').read()).hexdigest()
out['dirty_prepared'] = _invoke('state')['data']['dirty']
""" % {"path": project}
    after = """
out['sha_after'] = hashlib.sha256(open(%(path)r, 'rb').read()).hexdigest()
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
        self.assertEqual(reading["clean_called"], ["trigger_action", "state", "close_window"],
                         "the session with nothing unsaved did %r" % (reading["clean_called"],))
        print("%s clean: %r" % (MARK, reading["clean_called"]))

    def test_the_question_and_its_three_buttons_come_from_the_catalog(self):
        for name in ("save", "discard", "cancel", "dismissed"):
            with self.subTest(arm=name):
                reading = the_answer(an_arm(name))
                self.assertEqual(len(reading["asked"]), 1,
                                 "the unsaved run asked for %d dialogs, not one: %r"
                                 % (len(reading["asked"]), reading["asked"]))
                self.assertEqual(reading["asked"][0]["args"], QUESTION,
                                 "the unsaved run put %r to the person, not the catalog's question and three buttons"
                                 % (reading["asked"][0]["args"],))
                print("%s asked %r" % (MARK, reading["asked"][0]["args"][0]))

    def test_save_runs_the_save_row_and_closes_once_the_session_is_clean_again(self):
        run = an_arm("save")
        reading = the_answer(run)
        self.assertIs(reading["dirty_prepared"], True, "the save arm did not start unsaved: %r" % (reading,))
        self.assertEqual(reading["called_by_row"].count("trigger_action"), 2,
                         "the save answer did not go through the save row: %r" % (reading["called_by_row"],))
        self.assertIn("save_project", reading["called_by_row"],
                      "the save answer never reached the save operator: %r" % (reading["called_by_row"],))
        self.assertIs(reading["dirty_after"], False,
                      "the session is still unsaved after the save answered: %r" % (reading["dirty_after"],))
        self.assertEqual(reading["called_by_row"][-1], "close_window",
                         "the saved run ended on %r, not on a close" % (reading["called_by_row"][-1],))
        self.assertNotEqual(reading["sha_before"], reading["sha_after"],
                            "the project file was not written again although the save answered")
        self.assertNotIn(LEFT_OPEN, run.stdout,
                         "the saved run said it left the window open: %r" % (run.sentence_lines(),))
        print("%s save: %r" % (MARK, reading["called_by_row"]))

    def test_discard_closes_the_window(self):
        reading = the_answer(an_arm("discard"))
        self.assertIs(reading["dirty_prepared"], True, "the arm did not start unsaved: %r" % (reading,))
        self.assertEqual(reading["called_by_row"], ["trigger_action", "state", "close_window"],
                         "the discard answer did %r" % (reading["called_by_row"],))
        self.assertIs(reading["dirty_after"], True,
                      "discarding wrote the session: %r" % (reading["dirty_after"],))
        print("%s discard: %r" % (MARK, reading["called_by_row"]))

    def test_cancel_keeps_the_window_and_calls_no_operator(self):
        run = an_arm("cancel")
        reading = the_answer(run)
        self.assertIs(reading["dirty_prepared"], True, "the arm did not start unsaved: %r" % (reading,))
        self.assertEqual(reading["called_by_row"], ["trigger_action", "state"],
                         "the cancel answer called %r" % (reading["called_by_row"],))
        self.assertIs(reading["dirty_after"], True,
                      "cancelling wrote the session: %r" % (reading["dirty_after"],))
        self.assertNotIn(LEFT_OPEN, run.stdout,
                         "the cancel answer said the window was left open: %r" % (run.sentence_lines(),))
        print("%s cancel: %r" % (MARK, reading["called_by_row"]))

    def test_a_dismissed_question_leaves_the_window_and_the_session_alone(self):
        run = an_arm("dismissed")
        reading = the_answer(run)
        self.assertIs(reading["dirty_prepared"], True, "the arm did not start unsaved: %r" % (reading,))
        self.assertEqual(reading["called_by_row"], ["trigger_action", "state"],
                         "the dismissed question called %r after it was dismissed" % (reading["called_by_row"],))
        self.assertIs(reading["dirty_after"], True,
                      "the dismissed question wrote the session: %r" % (reading["dirty_after"],))
        self.assertEqual(reading["project_path_after"], "",
                         "the dismissed question wrote a project: %r" % (reading["project_path_after"],))
        self.assertIn(LEFT_OPEN, run.stdout,
                      "the row said nothing about the dismissed question: %r" % (run.sentence_lines(),))
        print("%s dismissed: %r" % (MARK, run.sentence_lines()))

    def test_the_offscreen_guard_prints_both_sentences_and_keeps_the_window(self):
        run = an_arm("offscreen")
        reading = the_answer(run)
        self.assertEqual(reading["asked"], [],
                         "a dialog was asked of the fake on the offscreen platform: %r" % (reading["asked"],))
        self.assertEqual(reading["called_by_row"], ["trigger_action", "state"],
                         "the offscreen run called %r" % (reading["called_by_row"],))
        self.assertIs(reading["dirty_prepared"], True, "the arm did not start unsaved: %r" % (reading,))
        self.assertIs(reading["dirty_after"], True,
                      "the offscreen run wrote the session: %r" % (reading["dirty_after"],))
        self.assertIn(GUARD_SENTENCE, run.stdout,
                      "the helper did not say that nobody could answer: %r" % (run.sentence_lines(),))
        self.assertIn(LEFT_OPEN, run.stdout,
                      "the row did not say what it left alone: %r" % (run.sentence_lines(),))
        print("%s offscreen: %r" % (MARK, run.sentence_lines()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
