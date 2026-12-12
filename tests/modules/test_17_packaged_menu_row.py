#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: every arm starts a window program of its own -- the packaged one, the dev one it is compared with, and the offscreen one.
"""The packaged menu row asks through the dialog helper, and what it leaves behind is the dev build's own result."""
import json
import os
import shutil
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from tools.portable import check_portable                # noqa: E402
from tools.portable import check_portable_window         # noqa: E402
from tools.common import hashing                       # noqa: E402
import menu_row_support              # noqa: E402
from tools.portable import portable_common as common     # noqa: E402
import portable_support as support   # noqa: E402

MODEL = "single-joint-pendulum.pmx"
SAVE_ROW = "mmdm_action_save_project"
SAVE_ASKS = ["dialog.save-project.caption", [["dialog.filter.project-binary", "*.mmdm"],
                                              ["dialog.filter.project-text", "*.json"]]]
GUARD_SENTENCE = "nobody could answer it"
NOTHING_SENTENCE = "nothing was saved"
CELLS = ("has_model", "instances", "frame", "start_frame", "project_path", "model_identity", "model_name",
         "model_path", "edit_identity", "history_checkpoint_identity")

PROBE = """
import json
out['added'] = _invoke('add_model', path=%(model)s)['ok']
out['project_path_before_the_second_save'] = _invoke('state')['data']['project_path']
out['second_save_row_found'] = out['row_found']
out['second_save_row_enabled'] = out['row_enabled']
asked_before = len(asked)
called_before = len(called)
trigger_the_row()
out['asked_by_the_second_save'] = asked[asked_before:]
out['called_by_the_second_save'] = called[called_before:]
after = _invoke('state')['data']
out['cells'] = {key: after[key] for key in %(cells)r}
out['reopened'] = _invoke('open_project', path=%(saved)s)['ok']
out['reopened_project_path'] = _invoke('state')['data']['project_path']
"""

UNCHANGED_PROBE = """
import os
out['state_unchanged'] = before == after
out['project_path_after'] = after['project_path']
out['project_there'] = os.path.isfile(%(saved)s)
"""

_ARMS = {}


def the_probe(model, saved):
    return PROBE % {"model": repr(model), "saved": repr(saved), "cells": list(CELLS)}


def run_the_row(source, copy, work):
    rc, blob = check_portable_window.run_window_script(
        copy, source.splitlines(), cwd=work,
        env=common.purified_env({"MMDM_DATA_DIR": os.path.abspath(copy)}))
    return {"rc": rc, "blob": blob, "reading": menu_row_support._reading_of(blob)}


class ThePackagedMenuRowTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _zip, stage, _blob = support.package_once(cls)
        cls.work, tried = common.work_dir_outside(common.REPO_ROOT, os.path.abspath(stage))
        if cls.work is None:
            raise AssertionError("a criterion that runs the package cannot have its working directory outside it: %s"
                                 % "; ".join(tried))
        cls.copy = check_portable.copy_package_outside(stage, cls.work)
        cls.model = os.path.join(cls.work, MODEL)
        shutil.copyfile(os.path.join(ROOT, "assets", "fixtures", MODEL), cls.model)
        cls.saved = os.path.join(cls.work, "the-packaged-row.project.json")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.work, ignore_errors=True)

    def the_file(self):
        if not os.path.isfile(self.saved):
            return {"there": False}
        with open(self.saved, "rb") as handle:
            document = json.loads(handle.read().decode("utf-8"))
        return {"there": True, "sha256": hashing.sha256_file(self.saved),
                "size": os.path.getsize(self.saved), "document": document}

    def packaged(self):
        if "packaged" not in _ARMS:
            source = menu_row_support._driver_source(SAVE_ROW, "save_path", self.saved,
                                                     the_probe(self.model, self.saved))
            arm = run_the_row(source, self.copy, self.work)
            arm["file"] = self.the_file()
            _ARMS["packaged"] = arm
        return _ARMS["packaged"]

    def dev(self):
        if "dev" not in _ARMS:
            run = menu_row_support.run_row(SAVE_ROW, "save_path", self.saved,
                                           the_probe(self.model, self.saved))
            arm = {"rc": run.exit_code, "blob": run.text, "reading": run.the_reading()}
            arm["file"] = self.the_file()
            _ARMS["dev"] = arm
        return _ARMS["dev"]

    def offscreen(self):
        if "offscreen" not in _ARMS:
            source = menu_row_support._driver_source(SAVE_ROW, None, None,
                                                     UNCHANGED_PROBE % {"saved": repr(self.saved)})
            _ARMS["offscreen"] = run_the_row(source, self.copy, self.work)
        return _ARMS["offscreen"]

    def test_the_packaged_row_asks_once_and_saves_where_the_answer_pointed(self):
        arm = self.packaged()
        self.assertEqual(arm["rc"], 0, "the packaged window did not run the row: %s" % arm["blob"][-600:])
        reading = arm["reading"]
        self.assertIsNotNone(reading, "the packaged row printed no reading: %s" % arm["blob"][-600:])
        self.assertEqual(reading["asked"], [{"args": SAVE_ASKS, "kwargs": {}}],
                         "the packaged row asked for %r, not one save dialog with the project's filter"
                         % (reading["asked"],))
        self.assertTrue(reading["row_found"], "the package carries no row named %r" % (SAVE_ROW,))
        self.assertTrue(reading["row_enabled"], "the package's row %r is switched off" % (SAVE_ROW,))
        self.assertIn("save_project", reading["called"],
                      "the answered path never reached save_project in the package: %r" % (reading["called"],))
        self.assertEqual(reading["project_path_before_the_second_save"], self.saved,
                         "the packaged session carries %r after the row"
                         % (reading["project_path_before_the_second_save"],))
        self.assertTrue(reading["reopened"], "the project the packaged row wrote did not read back: %r"
                        % (reading["reopened"],))
        self.assertEqual(reading["reopened_project_path"], self.saved,
                         "the project read back from %r left the package's session on %r"
                         % (self.saved, reading["reopened_project_path"]))
        self.assertTrue(arm["file"]["there"], "the packaged row left no file at %r" % (self.saved,))

    def test_the_packaged_result_is_the_dev_result_for_the_same_row(self):
        packed = self.packaged()
        dev = self.dev()
        self.assertEqual(dev["rc"], 0, "the dev build did not run the row: %s" % dev["blob"][-600:])
        for cell in ("asked", "called", "second_save_row_found", "second_save_row_enabled",
                     "asked_by_the_second_save", "called_by_the_second_save", "cells", "reopened",
                     "reopened_project_path"):
            self.assertEqual(packed["reading"].get(cell), dev["reading"].get(cell),
                             "the packaged row's %r is not the dev build's: %r vs %r"
                             % (cell, packed["reading"].get(cell), dev["reading"].get(cell)))
        self.assertEqual(packed["file"], dev["file"],
                         "the project the packaged row wrote is not the dev build's project: %r vs %r"
                         % (packed["file"].get("sha256"), dev["file"].get("sha256")))
        self.assertEqual(packed["reading"]["called_by_the_second_save"], ["state", "save_project"],
                         "the second save in the package ran %r"
                         % (packed["reading"]["called_by_the_second_save"],))

    def test_the_packaged_offscreen_row_says_nobody_can_answer(self):
        arm = self.offscreen()
        self.assertEqual(arm["rc"], 0, "a row nobody could answer is not a failure: %s" % arm["blob"][-600:])
        reading = arm["reading"]
        self.assertIsNotNone(reading, "the packaged offscreen row printed no reading: %s" % arm["blob"][-600:])
        self.assertEqual(reading["asked"], [], "a dialog was asked for on the offscreen platform: %r"
                         % (reading["asked"],))
        self.assertTrue(reading["state_unchanged"], "the packaged session moved although nobody was asked")
        self.assertEqual(reading["called"], ["state"],
                         "the packaged offscreen row still called %r" % (reading["called"],))
        self.assertFalse(reading["project_there"], "the packaged offscreen row wrote %r" % (self.saved,))
        self.assertIn(GUARD_SENTENCE, arm["blob"], "the packaged row did not say that nobody could answer it: %s"
                      % arm["blob"][-600:])
        self.assertIn(NOTHING_SENTENCE, arm["blob"], "the packaged row did not say what it left alone: %s"
                      % arm["blob"][-600:])


if __name__ == "__main__":
    unittest.main(verbosity=2)
