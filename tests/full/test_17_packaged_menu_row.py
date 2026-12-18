#!/usr/bin/env python3
# -*- coding: utf-8 -*-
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

from tools.common import hashing                       # noqa: E402
import menu_row_support              # noqa: E402
from tools.portable import portable_common as common     # noqa: E402
import portable_host_support as host_support            # noqa: E402
import portable_support as support   # noqa: E402
import portable_window_support as window_support       # noqa: E402

MODEL = "single-joint-pendulum.pmx"
SAVE_ROW = "mmdm_action_save_project"

PROBE = """
import json
out['added'] = _invoke('add_model', path=%(model)s)['ok']
out['project_path_before_the_second_save'] = _invoke('state')['data']['project_path']
out['reopened'] = _invoke('open_project', path=%(saved)s)['ok']
out['reopened_project_path'] = _invoke('state')['data']['project_path']
"""

_ARMS = {}


def the_probe(model, saved):
    return PROBE % {"model": repr(model), "saved": repr(saved)}


def run_the_row(source, copy, work):
    rc, blob = window_support.run_window_script(
        copy, source.splitlines(), cwd=work,
        env=common.purified_env({"MMDM_DATA_DIR": os.path.abspath(copy)}))
    return {"rc": rc, "blob": blob, "reading": menu_row_support._reading_of(blob)}


class ThePackagedMenuRowTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _zip, package, _blob = support.package_once(cls)
        cls.work, tried = common.work_dir_outside(common.REPO_ROOT, os.path.abspath(package))
        if cls.work is None:
            raise AssertionError("a criterion that runs the package cannot have its working directory outside it: %s"
                                 % "; ".join(tried))
        cls.copy = host_support.copy_package_outside(package, cls.work)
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

    def test_the_packaged_row_asks_once_and_saves_where_the_answer_pointed(self):
        arm = self.packaged()
        self.assertEqual(arm["rc"], 0, "the packaged window did not run the row: %s" % arm["blob"][-600:])
        reading = arm["reading"]
        self.assertIsNotNone(reading, "the packaged row printed no reading: %s" % arm["blob"][-600:])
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

if __name__ == "__main__":
    unittest.main(verbosity=2)
