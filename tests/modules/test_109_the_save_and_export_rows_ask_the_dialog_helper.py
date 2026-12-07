#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: every arm starts the window program, because the menu rows it triggers are that window's own.
"""The save and export rows ask the shared dialog helper, and only an answer writes a file."""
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

TMP = tmp_root.tmp_dir("the-save-and-export-rows")
SAVED = os.path.join(TMP, "the-save-row.project.json")
BARE = os.path.join(TMP, "the-save-row")
SAVED_BARE = BARE + ".mmdm"
BAKED = os.path.join(TMP, "the-export-row.vmd")
SECOND_BAKED = os.path.join(TMP, "the-export-row-second.vmd")
MANIFESTS = [os.path.splitext(one)[0] + ".manifest.json" for one in (BAKED, SECOND_BAKED)]
MODELS = [os.path.join(ROOT, "assets", "fixtures", stem + ".pmx") for stem in ("collision-pair", "collision-pair.b")]
MOTION = os.path.join(ROOT, "assets", "fixtures", "collision-pair.vmd")

SAVE_ROW = "mmdm_action_save_project"
EXPORT_ROW = "mmdm_action_export_baked_vmd"
SAVE_ASKS = ["dialog.save-project.caption", [["dialog.filter.project-binary", "*.mmdm"],
                                              ["dialog.filter.project-text", "*.json"]]]
SAVE_SENTENCE = "nothing was saved"
EXPORT_SENTENCE = "nothing was exported"
GUARD_SENTENCE = "nobody could answer it"
MARK = "[T6109] "

UNCHANGED_PROBE = """
import os
out['state_unchanged'] = before == after
out['project_path_after'] = after['project_path']
out['product_there'] = os.path.isfile(%s)
"""

SAVE_ANSWERED_PROBE = """
import os
BINARY_HEADER = b'MMDMPRJ'


def the_encoding(path):
    with open(path, 'rb') as handle:
        return 'binary' if handle.read(len(BINARY_HEADER)) == BINARY_HEADER else 'text'


out['project_path_before'] = before['project_path']
out['project_path_after'] = after['project_path']
out['asked_by_the_first_save'] = asked[:]
out['product_there'] = os.path.isfile(%(bare)s)
out['encoding_of_the_bare_save'] = the_encoding(%(bare)s)
asked_before = len(asked)
called_before = len(called)
trigger_the_row()
out['asked_by_the_second_save'] = asked[asked_before:]
out['called_by_the_second_save'] = called[called_before:]
out['reopened_bare'] = _invoke('open_project', path=%(bare)s)
out['reopened_bare_project_path'] = _invoke('state')['data']['project_path']


def a_named_answer(*args, **kwargs):
    asked.append({'args': json.loads(json.dumps(args)), 'kwargs': json.loads(json.dumps(kwargs))})
    return %(named)s


dialogs.save_path = a_named_answer
_invoke('new_project')
asked_named = len(asked)
called_named = len(called)
trigger_the_row()
out['asked_by_the_named_save'] = asked[asked_named:]
out['called_by_the_named_save'] = called[called_named:]
out['project_path_after_the_named_save'] = _invoke('state')['data']['project_path']
out['named_product_there'] = os.path.isfile(%(named)s)
out['encoding_of_the_named_save'] = the_encoding(%(named)s)
out['reopened_named'] = _invoke('open_project', path=%(named)s)
out['reopened_named_project_path'] = _invoke('state')['data']['project_path']
"""

EXPORT_ANSWERED_PROBE = """
import os
out['products_there_before_the_scene_held_a_model'] = [os.path.isfile(one) for one in %(products)s]
landed = []
for path in %(models)s:
    landed.append(_invoke('add_model', path=path)['data']['identity'])
    _invoke('select_row', row='model:' + str(len(landed) - 1))
    _invoke('open_motion', path=%(motion)s)
out['identities'] = landed
asked_before = len(asked)
out['asked_by_the_first_export'] = asked[:asked_before]
called_before = len(called)
trigger_the_row()
out['asked_by_the_second_export'] = asked[asked_before:]
out['called_by_the_second_export'] = called[called_before:]
progress = {}
for _ in range(200000):
    progress = _invoke('export_progress')['data']
    if progress.get('finished'):
        break
out['progress'] = progress
out['products_there'] = [os.path.isfile(one) for one in %(products)s]
out['manifests_there'] = [os.path.isfile(one) for one in %(manifests)s]
"""


def _clear(*paths):
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    for path in paths:
        if os.path.isfile(path):
            os.remove(path)


def _asked(arm):
    return [{"args": list(SAVE_ASKS), "kwargs": {}}] if arm == "save" else [{"args": [], "kwargs": {}}]


_ARMS = {}


def an_arm(name, *arguments):
    if name not in _ARMS:
        _ARMS[name] = menu_row_support.run_row(*arguments)
    return _ARMS[name]


def the_save_answer():
    if "save-answer" not in _ARMS:
        _clear(SAVED, SAVED_BARE)
    return an_arm("save-answer", SAVE_ROW, "save_path", BARE,
                  SAVE_ANSWERED_PROBE % {"bare": repr(SAVED_BARE), "named": repr(SAVED)})


def the_save_dismissal():
    _clear(SAVED, SAVED_BARE)
    return an_arm("save-dismissal", SAVE_ROW, "save_path", None, UNCHANGED_PROBE % repr(SAVED))


def the_save_offscreen():
    _clear(SAVED, SAVED_BARE)
    return an_arm("save-offscreen", SAVE_ROW, None, None, UNCHANGED_PROBE % repr(SAVED))


def the_export_answer():
    _clear(*(BAKED, SECOND_BAKED) + tuple(MANIFESTS))
    return an_arm("export-answer", EXPORT_ROW, "ask", {"models": ["#1", "#2"], "paths": [BAKED, SECOND_BAKED]},
                  EXPORT_ANSWERED_PROBE % {"products": repr([BAKED, SECOND_BAKED]), "models": repr(MODELS),
                                           "motion": repr(MOTION), "manifests": repr(MANIFESTS)})


def the_export_dismissal():
    _clear(*(BAKED, SECOND_BAKED) + tuple(MANIFESTS))
    return an_arm("export-dismissal", EXPORT_ROW, "ask", None, UNCHANGED_PROBE % repr(BAKED))


def the_export_offscreen():
    _clear(*(BAKED, SECOND_BAKED) + tuple(MANIFESTS))
    return an_arm("export-offscreen", EXPORT_ROW, None, None, UNCHANGED_PROBE % repr(BAKED))


class TheSaveRowTest(unittest.TestCase):

    def test_a_name_with_no_extension_lands_a_binary_mmdm(self):
        run = the_save_answer()
        self.assertEqual(run.exit_code, 0, run.text)
        reading = run.the_reading()
        self.assertEqual(reading["asked_by_the_first_save"], _asked("save"),
                         "the row asked for %r, not one save dialog with the project's two filters"
                         % (reading["asked_by_the_first_save"],))
        self.assertEqual(reading["project_path_before"], "",
                         "the session already carried a project path (%r): this arm is about the empty one"
                         % (reading["project_path_before"],))
        self.assertEqual(reading["project_path_after"], SAVED_BARE,
                         "the session carries %r after the dialog answered the extensionless %r"
                         % (reading["project_path_after"], BARE))
        self.assertTrue(reading["product_there"], "the row left no file at %r" % (SAVED_BARE,))
        self.assertEqual(reading["encoding_of_the_bare_save"], "binary",
                         "%r is not the binary encoding its name picked" % (SAVED_BARE,))
        self.assertTrue(reading["reopened_bare"].get("ok"),
                        "the binary project the row wrote did not read back: %r" % (reading["reopened_bare"],))
        self.assertEqual(reading["reopened_bare_project_path"], SAVED_BARE,
                         "the project opened from %r left the session on %r"
                         % (SAVED_BARE, reading["reopened_bare_project_path"]))
        print("%s saved an extensionless answer as %r (%s)"
              % (MARK, SAVED_BARE, reading["encoding_of_the_bare_save"]))

    def test_a_name_ending_in_json_lands_text(self):
        run = the_save_answer()
        reading = run.the_reading()
        self.assertEqual(reading["asked_by_the_named_save"], _asked("save"),
                         "the named save asked for %r, not one save dialog"
                         % (reading["asked_by_the_named_save"],))
        self.assertEqual(reading["called_by_the_named_save"], ["state", "save_project"],
                         "the named save ran %r" % (reading["called_by_the_named_save"],))
        self.assertEqual(reading["project_path_after_the_named_save"], SAVED,
                         "the session carries %r after the dialog answered %r"
                         % (reading["project_path_after_the_named_save"], SAVED))
        self.assertTrue(reading["named_product_there"], "the row left no file at %r" % (SAVED,))
        self.assertEqual(reading["encoding_of_the_named_save"], "text",
                         "%r is not the text encoding its name picked" % (SAVED,))
        self.assertTrue(reading["reopened_named"].get("ok"),
                        "the text project the row wrote did not read back: %r" % (reading["reopened_named"],))
        self.assertEqual(reading["reopened_named_project_path"], SAVED,
                         "the project opened from %r left the session on %r"
                         % (SAVED, reading["reopened_named_project_path"]))
        print("%s saved the named answer as %r (%s)"
              % (MARK, SAVED, reading["encoding_of_the_named_save"]))

    def test_a_session_that_already_has_a_path_saves_without_a_dialog(self):
        run = the_save_answer()
        reading = run.the_reading()
        self.assertEqual(reading["asked_by_the_second_save"], [],
                         "the second save asked again: %r" % (reading["asked_by_the_second_save"],))
        self.assertEqual(reading["called_by_the_second_save"], ["state", "save_project"],
                         "the second save ran %r" % (reading["called_by_the_second_save"],))
        print("%s saved again: %r" % (MARK, reading["called_by_the_second_save"]))

    def test_a_dismissed_save_box_writes_nothing_and_calls_no_operator(self):
        run = the_save_dismissal()
        self.assertEqual(run.exit_code, 0, "a dismissal is an answer and not a failure: %s" % run.text)
        reading = run.the_reading()
        self.assertEqual(reading["asked"], _asked("save"), "the row asked for %r" % (reading["asked"],))
        self.assertTrue(reading["state_unchanged"], "the session moved although the box was dismissed")
        self.assertEqual(reading["project_path_after"], "",
                         "the session carries the project path %r after a dismissed box"
                         % (reading["project_path_after"],))
        self.assertNotIn("save_project", reading["called"],
                         "a dismissed box still called %r" % (reading["called"],))
        self.assertFalse(reading["product_there"], "a dismissed box wrote %r" % (SAVED,))
        self.assertIn(SAVE_SENTENCE, run.stdout,
                      "the row said nothing about the dismissed box: %r" % (run.sentence_lines(),))
        print("%s dismissed: %r" % (MARK, run.sentence_lines()))

    def test_the_offscreen_save_row_says_nobody_can_answer(self):
        run = the_save_offscreen()
        self.assertEqual(run.exit_code, 0, "the offscreen row did not end green: %s" % run.text)
        reading = run.the_reading()
        self.assertEqual(reading["asked"], [],
                         "a dialog was asked for on the offscreen platform, where nobody can answer one: %r"
                         % (reading["asked"],))
        self.assertTrue(reading["state_unchanged"], "the session moved although nobody was asked")
        self.assertNotIn("save_project", reading["called"],
                         "the offscreen row still called %r" % (reading["called"],))
        self.assertFalse(reading["product_there"], "the offscreen row wrote %r" % (SAVED,))
        self.assertIn(GUARD_SENTENCE, run.stdout,
                      "the helper did not say that nobody could answer: %r" % (run.sentence_lines(),))
        self.assertIn(SAVE_SENTENCE, run.stdout,
                      "the row did not say what it left alone: %r" % (run.sentence_lines(),))
        print("%s offscreen: %r" % (MARK, run.sentence_lines()))


class TheExportRowTest(unittest.TestCase):

    def test_the_row_asks_the_export_dialog_and_its_decision_reaches_the_export(self):
        run = the_export_answer()
        self.assertEqual(run.exit_code, 0, run.text)
        reading = run.the_reading()
        self.assertEqual(reading["asked_by_the_first_export"], _asked("export"),
                         "the row asked %r on the scene that holds no model"
                         % (reading["asked_by_the_first_export"],))
        self.assertEqual(reading["identities"], ["#1", "#2"],
                         "the scene holds the models %r, not the two this arm baked" % (reading["identities"],))
        self.assertEqual(reading["asked_by_the_second_export"], _asked("export"),
                         "the row asked %r, not its own export dialog" % (reading["asked_by_the_second_export"],))
        self.assertEqual(reading["called_by_the_second_export"], ["export_baked_vmd"],
                         "the answered decision reached %r, not export_baked_vmd alone"
                         % (reading["called_by_the_second_export"],))
        self.assertFalse(any(reading["products_there_before_the_scene_held_a_model"]),
                         "a scene that holds no model still left %r behind" % (reading["products_there"],))

    def test_the_two_model_decision_lands_two_products(self):
        progress = the_export_answer().the_reading()["progress"]
        self.assertTrue(progress.get("ok"), "the export landed nothing: %r" % (progress.get("problem"),))
        self.assertEqual(progress.get("products_wanted"), 2,
                         "the row asked the export for %r product(s)" % (progress.get("products_wanted"),))
        self.assertEqual([one.get("path") for one in progress["products"]], [BAKED, SECOND_BAKED],
                         "the products landed at %r, not one per path the dialog answered"
                         % ([one.get("path") for one in progress["products"]],))
        self.assertEqual([one.get("model_identity") for one in progress["products"]], ["#1", "#2"],
                         "the products carry the models %r" % ([one.get("model_identity")
                                                                for one in progress["products"]],))
        print("%s exported two: %r" % (MARK, [one.get("path") for one in progress["products"]]))

    def test_a_dismissed_export_box_writes_nothing_and_calls_no_operator(self):
        run = the_export_dismissal()
        self.assertEqual(run.exit_code, 0, "a dismissal is an answer and not a failure: %s" % run.text)
        reading = run.the_reading()
        self.assertEqual(reading["asked"], _asked("export"), "the row asked for %r" % (reading["asked"],))
        self.assertTrue(reading["state_unchanged"], "the session moved although the box was dismissed")
        self.assertEqual(reading["called"], [],
                         "a dismissed box still ran %r" % (reading["called"],))
        self.assertFalse(reading["product_there"], "a dismissed box wrote %r" % (BAKED,))
        self.assertIn(EXPORT_SENTENCE, run.stdout,
                      "the row said nothing about the dismissed box: %r" % (run.sentence_lines(),))
        print("%s dismissed: %r" % (MARK, run.sentence_lines()))

    def test_the_offscreen_export_row_says_nobody_can_answer(self):
        run = the_export_offscreen()
        self.assertEqual(run.exit_code, 0, "the offscreen row did not end green: %s" % run.text)
        reading = run.the_reading()
        self.assertEqual(reading["asked"], [],
                         "a dialog was asked for on the offscreen platform, where nobody can answer one: %r"
                         % (reading["asked"],))
        self.assertTrue(reading["state_unchanged"], "the session moved although nobody was asked")
        self.assertEqual(reading["called"], [],
                         "the offscreen row still ran %r" % (reading["called"],))
        self.assertFalse(reading["product_there"], "the offscreen row wrote %r" % (BAKED,))
        self.assertIn(GUARD_SENTENCE, run.stdout,
                      "the helper did not say that nobody could answer: %r" % (run.sentence_lines(),))
        self.assertIn(EXPORT_SENTENCE, run.stdout,
                      "the row did not say what it left alone: %r" % (run.sentence_lines(),))
        print("%s offscreen: %r" % (MARK, run.sentence_lines()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
