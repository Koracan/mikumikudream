#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: every arm starts the window program, because the menu rows it triggers are that window's own.
"""The save and export rows ask the shared dialog helper, and only an answer writes a file."""
import os
import struct
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import menu_row_support  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("the-save-and-export-rows")
SAVED = os.path.join(TMP, "the-save-row.project.json")
BARE = os.path.join(TMP, "the-save-row")
SAVED_BARE = BARE + ".mmdm"
BAKED = os.path.join(TMP, "the-export-row.vmd")
MANIFEST = os.path.splitext(BAKED)[0] + ".manifest.json"
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
MOTION = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.vmd")

SAVE_ROW = "mmdm_action_save_project"
EXPORT_ROW = "mmdm_action_export_baked_vmd"
SAVE_ASKS = ["dialog.save-project.caption", [["dialog.filter.project-binary", "*.mmdm"],
                                              ["dialog.filter.project-text", "*.json"]]]
EXPORT_ASKS = ["dialog.export-baked-vmd.caption", [["dialog.filter.motion", "*.vmd"]]]
SAVE_SENTENCE = "nothing was saved"
EXPORT_SENTENCE = "nothing was exported"
GUARD_SENTENCE = "nobody could answer it"
VMD_HEADER = b"Vocaloid Motion Data"
BONE_RECORD = 111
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


mmdm_dialogs.save_path = a_named_answer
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
out['product_there_before_the_scene_held_a_model'] = os.path.isfile(%s)
out['model'] = _invoke('add_model', path=%s)
out['selection'] = _invoke('select_row', row='model:0')
out['motion'] = _invoke('open_motion', path=%s)
asked_before = len(asked)
out['asked_by_the_first_export'] = asked[:asked_before]
called_before = len(called)
trigger_the_row()
out['asked_by_the_second_export'] = asked[asked_before:]
out['called_by_the_second_export'] = called[called_before:]
progress = {}
for _ in range(400000):
    progress = _invoke('export_progress')['data']
    if progress.get('finished'):
        break
out['progress'] = progress
out['product_there'] = os.path.isfile(%s)
out['manifest_there'] = os.path.isfile(%s)
"""


def _clear(*paths):
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    for path in paths:
        if os.path.isfile(path):
            os.remove(path)


def _asked(arm):
    return [{"args": list(SAVE_ASKS if arm == "save" else EXPORT_ASKS), "kwargs": {}}]


def a_vmd(path):
    with open(path, "rb") as handle:
        data = handle.read()
    header = data[:len(VMD_HEADER)]
    if header != VMD_HEADER:
        return {"header": header, "keys": 0, "frames": []}
    keys = struct.unpack_from("<i", data, 50)[0]
    frames = [struct.unpack_from("<I", data, 54 + index * BONE_RECORD + 15)[0] for index in range(keys)]
    return {"header": header, "keys": keys, "frames": frames}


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
    _clear(BAKED, MANIFEST)
    return an_arm("export-answer", EXPORT_ROW, "save_path", BAKED,
                  EXPORT_ANSWERED_PROBE % (repr(BAKED), repr(MODEL), repr(MOTION), repr(BAKED), repr(MANIFEST)))


def the_export_dismissal():
    _clear(BAKED, MANIFEST)
    return an_arm("export-dismissal", EXPORT_ROW, "save_path", None, UNCHANGED_PROBE % repr(BAKED))


def the_export_offscreen():
    _clear(BAKED, MANIFEST)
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

    def test_the_row_always_asks_and_the_answered_path_lands_a_baked_vmd(self):
        run = the_export_answer()
        self.assertEqual(run.exit_code, 0, run.text)
        reading = run.the_reading()
        self.assertEqual(reading["asked_by_the_first_export"], _asked("export"),
                         "the row asked for %r, not one save dialog with the motion's filter"
                         % (reading["asked_by_the_first_export"],))
        self.assertEqual(reading["asked_by_the_second_export"], _asked("export"),
                         "the row asked %r on a scene that holds a model, not the same save dialog"
                         % (reading["asked_by_the_second_export"],))
        self.assertEqual(reading["called_by_the_second_export"], ["export_baked_vmd"],
                         "the answered path reached %r, not export_baked_vmd alone"
                         % (reading["called_by_the_second_export"],))
        self.assertFalse(reading["product_there_before_the_scene_held_a_model"],
                         "a scene that holds no model still left %r behind" % (BAKED,))
        progress = reading["progress"]
        self.assertTrue(progress.get("finished"), "the bake never finished: %r" % (progress,))
        self.assertTrue(progress.get("ok"), "the bake landed no product: %r" % (progress.get("problem"),))
        self.assertTrue(reading["product_there"], "the row left no file at %r" % (BAKED,))
        product = a_vmd(BAKED)
        self.assertEqual(product["header"], VMD_HEADER, "%r does not begin with a VMD's header" % (BAKED,))
        self.assertGreater(product["keys"], 0, "%r carries no bone key at all" % (BAKED,))
        print("%s exported: %r" % (MARK, {"keys": product["keys"], "first": min(product["frames"]),
                                          "last": max(product["frames"]), "manifest": reading["manifest_there"],
                                          "sha256": progress.get("sha256")}))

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
