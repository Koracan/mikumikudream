#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: every arm starts the window program and closes that window, because its close is the program's own.
"""The title bar's close asks the quit row's question, and only an answer closes the window."""
import json
import os
import subprocess
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import operator_call_support  # noqa: E402
import tmp_root  # noqa: E402
from control_port_support import window_environment  # noqa: E402
from gui_shell_support import gui_environment  # noqa: E402

TMP = tmp_root.tmp_dir("t116-the-close-button")
MARK = "[T116] "
LEFT_OPEN = "the window was left open"
GUARD_SENTENCE = "nobody could answer it"
QUESTION = ["dialog.quit.title", "dialog.quit.question",
            [["save", "dialog.quit.save"], ["discard", "dialog.quit.discard"], ["cancel", "dialog.quit.cancel"]]]

DRIVER = operator_call_support.prelude() + '''import json
import os

import mmdm
from mmdm import window
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickWindow

MARK = __MARK__
ANSWER = __ANSWER__
SAVE_TO = __SAVE_TO__

called = []
_invoke = operator_call_support.observe(lambda one: called.append(one["name"]))

asked = []


def answered(*args, **kwargs):
    asked.append({'args': json.loads(json.dumps(args)), 'kwargs': json.loads(json.dumps(kwargs))})
    return ANSWER


def unexpected(*args, **kwargs):
    asked.append({'asked_instead': 'a dialog this arm does not answer'})
    raise RuntimeError('the close road asked for a dialog this arm does not answer')


def save_path(caption, filters):
    asked.append({'save_path': caption})
    return SAVE_TO


if ANSWER is not None:
    for name in ('open_path', 'save_path', 'integer', 'choice'):
        setattr(window, name, unexpected)
    setattr(window, 'choice', answered)
    if SAVE_TO:
        setattr(window, 'save_path', save_path)

scene = [window for window in QGuiApplication.topLevelWindows() if isinstance(window, QQuickWindow)][0]
out = {'visible_before': scene.isVisible()}
__PREPARE__
out['dirty_before'] = _invoke('state')['data']['dirty']
called_before = len(called)
asked_before = len(asked)
out['close_returned'] = scene.close()
out['visible_after'] = scene.isVisible()
out['asked'] = asked[asked_before:]
out['called'] = called[called_before:]
out['dirty_after'] = _invoke('state')['data']['dirty']
out['project_path_after'] = _invoke('state')['data']['project_path']
out['saved_bytes'] = os.path.getsize(SAVE_TO) if SAVE_TO and os.path.isfile(SAVE_TO) else None
print(MARK + json.dumps(out, sort_keys=True, ensure_ascii=False))
'''

UNSAVED = """
_invoke('set_start_frame', frame=5)
"""


def a_fresh_directory(name):
    path = os.path.join(TMP, name)
    if os.path.isdir(path):
        import shutil
        shutil.rmtree(path, ignore_errors=True)
    os.makedirs(path)
    return path


class CloseRun(object):
    __slots__ = ("arm", "exit_code", "stdout", "stderr", "reading", "command")

    def __init__(self, arm, exit_code, stdout, stderr, reading, command):
        self.arm = arm
        self.exit_code = exit_code
        self.stdout = stdout
        self.stderr = stderr
        self.reading = reading
        self.command = command

    @property
    def text(self):
        return (self.stdout or "") + (self.stderr or "")

    def the_reading(self):
        if self.reading is None:
            raise AssertionError("the window printed no %s line (exit %r): %r"
                                 % (MARK.strip(), self.exit_code, _fold(self.text)))
        return self.reading

    def sentence_lines(self):
        return [line.strip() for line in (self.stdout or "").splitlines() if line.strip()]


def _fold(text, limit=1600):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def _driver_source(answer, save_to, prepare):
    source = DRIVER
    source = source.replace("__MARK__", repr(MARK))
    source = source.replace("__ANSWER__", repr(answer))
    source = source.replace("__SAVE_TO__", repr(save_to))
    source = source.replace("__PREPARE__", prepare or "")
    return source


def _reading_of(stdout):
    for line in (stdout or "").splitlines():
        if line.startswith(MARK):
            return json.loads(line[len(MARK):])
    return None


_COUNT = [0]


def close_the_window(arm, answer=None, save_to=None, prepare=""):
    """Close a real window (the offscreen platform) and read what that close did.

    arm: the name this run is filed under, for a failure that has to say which arm it was.
    answer: what the fake question answers; None lets the product's own dialogs answer (the offscreen guard).
    save_to: the path a faked save dialog hands over, for the arm whose save answer writes a project.
    prepare: Python source that runs before the close, in the driver's own namespace.
    """
    environment = gui_environment()
    _COUNT[0] += 1
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    path = os.path.join(TMP, "%s-%d-%d.py" % (arm, os.getpid(), _COUNT[0]))
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(_driver_source(answer, save_to, prepare))
    environ = window_environment()
    environ["PATH"] = environment.qt_bin + os.pathsep + environ.get("PATH", "")
    environ["MMDM_DATA_DIR"] = os.path.dirname(os.path.abspath(environment.exe))
    command = [environment.exe, "python", path]
    proc = subprocess.run(command, cwd=ROOT, env=environ, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    return CloseRun(arm, proc.returncode, proc.stdout, proc.stderr, _reading_of(proc.stdout), command)


_ARMS = {}


def the_clean_arm():
    return close_the_window("clean", "save")


def the_save_arm():
    project = os.path.join(a_fresh_directory("save"), "close.project.json")
    return close_the_window("save", "save", project, UNSAVED)


def the_discard_arm():
    return close_the_window("discard", "discard", None, UNSAVED)


def the_cancel_arm():
    return close_the_window("cancel", "cancel", None, UNSAVED)


def the_offscreen_arm():
    return close_the_window("offscreen", None, None, UNSAVED)


BUILDERS = {
    "clean": the_clean_arm,
    "save": the_save_arm,
    "discard": the_discard_arm,
    "cancel": the_cancel_arm,
    "offscreen": the_offscreen_arm,
}


def an_arm(name):
    if name not in _ARMS:
        _ARMS[name] = BUILDERS[name]()
    return _ARMS[name]


class TheCloseButtonTest(unittest.TestCase):

    def the_answer(self, name):
        run = an_arm(name)
        self.assertEqual(run.exit_code, 0, "the window did not end green on the %s arm: %s"
                         % (name, _fold(run.text)))
        reading = run.the_reading()
        self.assertIs(reading["visible_before"], True,
                      "the %s arm ran on a window that was not up: %r" % (name, reading))
        return reading, run

    def test_a_session_with_nothing_unsaved_closes_without_asking(self):
        reading, _run = self.the_answer("clean")
        self.assertIs(reading["dirty_before"], False,
                      "the clean arm did not start on a session with nothing unsaved: %r" % (reading,))
        self.assertEqual(reading["asked"], [], "the session with nothing unsaved asked: %r" % (reading["asked"],))
        self.assertEqual(reading["called"], ["state"],
                         "the session with nothing unsaved did %r" % (reading["called"],))
        self.assertIs(reading["visible_after"], False,
                      "the window stayed up on a session with nothing unsaved")
        print("%s clean: %r closed %r" % (MARK, reading["called"], reading["visible_after"]))

    def test_the_question_and_its_three_buttons_come_from_the_catalog(self):
        for name in ("save", "discard", "cancel"):
            with self.subTest(arm=name):
                reading, _run = self.the_answer(name)
                questions = [one for one in reading["asked"] if "args" in one]
                self.assertEqual(len(questions), 1,
                                 "the unsaved close asked for %d dialogs, not one: %r"
                                 % (len(questions), reading["asked"]))
                self.assertEqual(questions[0]["args"], QUESTION,
                                 "the unsaved close put %r to the person, not the catalog's question and three buttons"
                                 % (questions[0]["args"],))
                print("%s asked %r" % (MARK, questions[0]["args"][0]))

    def test_save_runs_the_save_row_and_closes_once_the_session_is_clean_again(self):
        reading, run = self.the_answer("save")
        self.assertIs(reading["dirty_before"], True, "the save arm did not start unsaved: %r" % (reading,))
        self.assertIn("save_project", reading["called"],
                      "the save answer never reached the save operator: %r" % (reading["called"],))
        self.assertIs(reading["dirty_after"], False,
                      "the session is still unsaved after the save answered: %r" % (reading["dirty_after"],))
        self.assertIs(reading["visible_after"], False, "the saved close left the window up")
        self.assertTrue(reading["saved_bytes"], "the save answer wrote no project file: %r" % (reading["saved_bytes"],))
        self.assertNotIn(LEFT_OPEN, run.stdout,
                         "the saved close said it left the window open: %r" % (run.sentence_lines(),))
        print("%s save: %r" % (MARK, reading["called"]))

    def test_discard_closes_the_window(self):
        reading, _run = self.the_answer("discard")
        self.assertIs(reading["dirty_before"], True, "the discard arm did not start unsaved: %r" % (reading,))
        self.assertEqual(reading["called"], ["state"], "the discard answer did %r" % (reading["called"],))
        self.assertIs(reading["dirty_after"], True, "discarding wrote the session: %r" % (reading["dirty_after"],))
        self.assertIs(reading["visible_after"], False, "the discard answer left the window up")
        print("%s discard: %r closed %r" % (MARK, reading["called"], reading["visible_after"]))

    def test_cancel_keeps_the_window_and_calls_no_operator(self):
        reading, run = self.the_answer("cancel")
        self.assertIs(reading["dirty_before"], True, "the cancel arm did not start unsaved: %r" % (reading,))
        self.assertEqual(reading["called"], ["state"], "the cancel answer called %r" % (reading["called"],))
        self.assertIs(reading["dirty_after"], True, "cancelling wrote the session: %r" % (reading["dirty_after"],))
        self.assertIs(reading["visible_after"], True, "the cancel answer closed the window")
        self.assertNotIn(LEFT_OPEN, run.stdout,
                         "the cancel answer said the window was left open: %r" % (run.sentence_lines(),))
        print("%s cancel: %r kept %r" % (MARK, reading["called"], reading["visible_after"]))

    def test_the_offscreen_guard_prints_both_sentences_and_keeps_the_window(self):
        reading, run = self.the_answer("offscreen")
        self.assertIs(reading["dirty_before"], True, "the offscreen arm did not start unsaved: %r" % (reading,))
        self.assertEqual(reading["asked"], [], "a dialog was asked of the fake on the offscreen platform")
        self.assertEqual(reading["called"], ["state"], "the offscreen close called %r" % (reading["called"],))
        self.assertIs(reading["dirty_after"], True, "the offscreen close wrote the session: %r" % (reading["dirty_after"],))
        self.assertIs(reading["visible_after"], True, "the offscreen close closed the window")
        self.assertIn(GUARD_SENTENCE, run.stdout,
                      "the helper did not say that nobody could answer: %r" % (run.sentence_lines(),))
        self.assertIn(LEFT_OPEN, run.stdout,
                      "the close did not say what it left alone: %r" % (run.sentence_lines(),))
        print("%s offscreen: %r" % (MARK, run.sentence_lines()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
