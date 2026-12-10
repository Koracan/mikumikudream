#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: every arm starts the window program, because the menu rows it triggers are that window's own.
"""The import and open rows ask for one path through the shared dialog helper and hand it to their own
operator; the VMD row sends it to open_camera while the scene camera is the selection."""
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import operator_call_support  # noqa: E402
import menu_row_support  # noqa: E402
import tmp_root  # noqa: E402
from control_port_support import run_code  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
CAMERA = os.path.join(FIXTURES, "camera-only.vmd")
TMP = tmp_root.tmp_dir("t05-the-import-and-open-rows")
PROJECT = os.path.join(TMP, "one-model.project.mmdm")
GUARD_SENTENCE = "nobody could answer it"
MARK = "[T4107] "

CELLS = ("model_path", "project_path")
PROBE = """
out['unchanged'] = before == after
out['before'] = dict((cell, before.get(cell)) for cell in __CELLS__)
out['after'] = dict((cell, after.get(cell)) for cell in __CELLS__)
""".replace("__CELLS__", repr(CELLS))

ROWS = (
    {"action": "mmdm_action_import_pmx", "calls": ("add_model",),
     "dialog": ["dialog.open-model.caption", [["dialog.filter.model", "*.pmx"]]],
     "answer": "model", "sentence": "no model was imported", "cell": "model_path"},
    {"action": "mmdm_action_import_vmd", "calls": ("state", "open_camera"),
     "dialog": ["dialog.open-vmd.caption", [["dialog.filter.vmd", "*.vmd"]]],
     # the selected scene camera takes the camera half, and no model cell changes
     "answer": "camera", "sentence": "no VMD was imported", "cell": None,
     "before": "_invoke('select_row', row='camera:0')"},
    {"action": "mmdm_action_open_project", "calls": ("open_project",),
     "dialog": ["dialog.open-project.caption", [["dialog.filter.project-binary", "*.mmdm"],
                                                ["dialog.filter.project-text", "*.json"]]],
     "answer": "project", "sentence": "no project was opened", "cell": "project_path"},
)


def the_project_file():
    # 每次都重写：上一次运行留下的文件可能是另一个格式号写的，拿它当答案就是把两个构建混在一起。
    os.makedirs(TMP, exist_ok=True)
    port = PortOnAHostWithNoWindow(label="t05-a-project-to-open")
    try:
        answer = run_code(port.port, operator_call_support.prelude() +
                          "call('add_model', path=%r)\n"
                          "call('save_project', path=%r, encoding='text')\n" % (MODEL, PROJECT))
    finally:
        port.close()
    if answer.get("status") != "ok":
        raise AssertionError("the project file this module opens could not be written: %r" % (answer,))
    return PROJECT


ANSWERS = {"model": lambda: MODEL, "camera": lambda: CAMERA, "project": the_project_file}

_ARMS = {}


def an_arm(row, kind):
    if (row["action"], kind) not in _ARMS:
        if kind == "offscreen":
            _ARMS[(row["action"], kind)] = menu_row_support.run_row(row["action"], None, None, PROBE)
        elif kind == "dismissed":
            _ARMS[(row["action"], kind)] = menu_row_support.run_row(row["action"], "open_path", None, PROBE)
        else:
            _ARMS[(row["action"], kind)] = menu_row_support.run_row(row["action"], "open_path",
                                                                    ANSWERS[row["answer"]](), PROBE,
                                                                    row.get("before", ""))
    return _ARMS[(row["action"], kind)]


class TheImportAndOpenRowsTest(unittest.TestCase):

    def test_each_row_asks_with_its_own_caption_filter_and_globs(self):
        for row in ROWS:
            with self.subTest(action=row["action"]):
                run = an_arm(row, "answered")
                self.assertEqual(run.exit_code, 0, run.text)
                reading = run.the_reading()
                self.assertEqual(len(reading["asked"]), 1,
                                 "the row asked for %d dialogs, not one: %r" % (len(reading["asked"]),
                                                                               reading["asked"]))
                asked = reading["asked"][0]["args"]
                self.assertEqual(asked, row["dialog"],
                                 "the row opened its box as %r, while its own words are %r"
                                 % (asked, row["dialog"]))
                print("%s asked %r" % (MARK, asked))

    def test_an_answer_reaches_the_rows_own_operator(self):
        for row in ROWS:
            with self.subTest(action=row["action"]):
                run = an_arm(row, "answered")
                self.assertEqual(run.exit_code, 0, run.text)
                reading = run.the_reading()
                self.assertTrue(reading["row_found"],
                                "the window has no row named %r" % (row["action"],))
                self.assertTrue(reading["row_enabled"],
                                "the row named %r is switched off" % (row["action"],))
                self.assertEqual(reading["called"], list(row["calls"]),
                                 "the answered row called %r, not %r" % (reading["called"], row["calls"]))
                self.assertNotIn(row["sentence"], run.stdout,
                                 "the row said it left something alone although its box was answered: %r"
                                 % (run.sentence_lines(),))
                if row["cell"] is not None:
                    self.assertEqual(reading["after"][row["cell"]], ANSWERS[row["answer"]](),
                                     "the session's %s is %r after the row was answered %r"
                                     % (row["cell"], reading["after"][row["cell"]], ANSWERS[row["answer"]]()))
                print("%s answered %r: called %r, read %r" % (MARK, row["action"], reading["called"],
                                                             reading["after"]))

    def test_the_open_row_took_a_text_project_under_a_binary_name(self):
        path = ANSWERS["project"]()
        with open(path, "rb") as handle:
            self.assertEqual(handle.read(1), b"{",
                             "%r is not a text project under a name that says binary" % (path,))
        row = [one for one in ROWS if one["action"] == "mmdm_action_open_project"][0]
        reading = an_arm(row, "answered").the_reading()
        self.assertEqual(reading["after"]["project_path"], path,
                         "the project whose name and content disagree did not open: the row read %r"
                         % (reading["after"]["project_path"],))
        print("%s opened %r, a text project under a binary name" % (MARK, path))

    def test_a_dismissed_row_leaves_the_session_alone_and_calls_no_operator(self):
        for row in ROWS:
            with self.subTest(action=row["action"]):
                run = an_arm(row, "dismissed")
                self.assertEqual(run.exit_code, 0, "a dismissal is an answer and not a failure: %s" % run.text)
                reading = run.the_reading()
                self.assertTrue(reading["unchanged"],
                                "the session changed although the row's box was dismissed: %r -> %r"
                                % (reading["before"], reading["after"]))
                self.assertEqual(reading["called"], [],
                                 "a dismissed box still called %r" % (reading["called"],))
                self.assertIn(row["sentence"], run.stdout,
                              "the row said nothing about the dismissed box: %r" % (run.sentence_lines(),))
                print("%s dismissed %r: %r" % (MARK, row["action"], run.sentence_lines()))

    def test_the_offscreen_guard_says_nobody_can_answer_and_the_row_says_what_it_left_alone(self):
        row = ROWS[0]
        run = an_arm(row, "offscreen")
        self.assertEqual(run.exit_code, 0, "the offscreen row did not end green: %s" % run.text)
        reading = run.the_reading()
        self.assertEqual(reading["asked"], [],
                         "a dialog was asked for on the offscreen platform, where nobody can answer one: %r"
                         % (reading["asked"],))
        self.assertEqual(reading["called"], [],
                         "the offscreen row still called %r" % (reading["called"],))
        self.assertTrue(reading["unchanged"],
                        "the session changed although nobody was asked: %r" % (reading["after"],))
        self.assertIn(GUARD_SENTENCE, run.stdout,
                      "the helper did not say that nobody could answer: %r" % (run.sentence_lines(),))
        self.assertIn(row["sentence"], run.stdout,
                      "the row did not say what it left alone: %r" % (run.sentence_lines(),))
        print("%s offscreen %r: %r" % (MARK, row["action"], run.sentence_lines()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
