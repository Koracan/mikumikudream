#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: three arms, each one start of the packaged window program (one unpacked copy outside the repository).
"""The package carries the plugins next to the exe, the unpacked window loads their row, user mode still reads the copy
beside the exe, and a plugin of the same name under the data root wins and is named on stderr."""
import json
import os
import shutil
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from tools.portable import check_portable                # noqa: E402
from tools.portable import check_portable_window         # noqa: E402
from tools.portable import portable_common as common     # noqa: E402
import portable_support as support   # noqa: E402
import tmp_root                      # noqa: E402

PLUGIN = "mmd_pmm"
ENTRY = "plugin.py"
ROW_NAME = "mmdm_plugin_row_%s_import_pmm" % PLUGIN
LABEL_KEY = "plugin.mmd_pmm.import"
SHADOW_LABEL = "Data Root Row"
MARK = "[T130] "
TMP = tmp_root.tmp_dir("t130-plugins-package")
EXTRA_DATA_PLUGINS = os.path.join("plugins", PLUGIN)

ROW_PROBE = '''
import json

from PySide6.QtCore import QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickWindow

scene = [window for window in QGuiApplication.topLevelWindows() if isinstance(window, QQuickWindow)][0]
row = scene.findChild(QObject, %(row)r)
print(%(mark)r + json.dumps({
    "text": None if row is None else row.property("text"),
    "rows": sorted(item.objectName() for item in scene.findChildren(QObject)
                   if item.objectName().startswith("mmdm_plugin_row_")),
}, sort_keys=True))
''' % {"row": ROW_NAME, "mark": MARK}

SHADOW_PLUGIN = '''def register(host):
    host.add_menu_row(menu="file", name="import_pmm", label=%r, run=lambda: None)
''' % SHADOW_LABEL

_ARMS = {}


def the_reading(blob):
    for line in str(blob or "").splitlines():
        if line.startswith(MARK):
            return json.loads(line[len(MARK):])
    return None


class ThePackagedPluginsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.zip, cls.stage, _blob = support.package_once(cls)
        cls.work, tried = common.work_dir_outside(common.REPO_ROOT, os.path.abspath(cls.stage))
        if cls.work is None:
            raise AssertionError("a criterion that runs the package cannot have its working directory outside it: %s"
                                 % "; ".join(tried))
        cls.copy = check_portable.copy_package_outside(cls.stage, cls.work)
        cls.label = common.catalog_text(LABEL_KEY, "en",
                                        os.path.join(cls.copy, common.PLUGIN_DIR.replace("/", os.sep), PLUGIN,
                                                     "catalog.tsv"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.work, ignore_errors=True)

    def the_window(self, name, extra_env):
        if name not in _ARMS:
            env = common.purified_env(dict({"MMDM_UI_LANG": "en"}, **extra_env))
            rc, blob = check_portable_window.run_window_script(self.copy, ROW_PROBE.splitlines(),
                                                               cwd=self.work, env=env)
            _ARMS[name] = {"rc": rc, "blob": blob, "reading": the_reading(blob)}
        return _ARMS[name]

    def assert_the_row_is_there(self, arm):
        self.assertEqual(arm["rc"], 0, "the packaged window did not run: %s" % arm["blob"][-600:])
        reading = arm["reading"]
        self.assertIsNotNone(reading, "the packaged window printed no reading: %s" % arm["blob"][-600:])
        return reading

    def test_the_package_carries_the_plugins_beside_the_exe(self):
        source = {}
        base = os.path.join(ROOT, common.PLUGIN_DIR)
        for name in common.shipped_plugin_files(ROOT):
            source[name] = os.path.join(base, name.replace("/", os.sep))
        self.assertTrue(source, "the repository ships no plugin at all (%s)" % base)
        packaged = os.path.join(self.stage, common.PLUGIN_DIR)
        for rel, full in sorted(source.items()):
            target = os.path.join(packaged, rel.replace("/", os.sep))
            self.assertTrue(os.path.isfile(target), "the package does not carry %s/%s" % (common.PLUGIN_DIR, rel))
            self.assertEqual(common.sha256_file(target), common.sha256_file(full),
                             "%s/%s in the package is not the repository's bytes" % (common.PLUGIN_DIR, rel))
        manifest = common.read_json(os.path.join(self.stage, common.MANIFEST_NAME))
        files = {entry["path"]: entry for entry in manifest["files"]}
        texts = {entry["path"]: entry for entry in manifest.get("text_files") or []}
        for rel in sorted(source):
            path = "%s/%s" % (common.PLUGIN_DIR, rel)
            self.assertIn(path, files, "the package carries %s and the manifest does not list it" % path)
            self.assertEqual(files[path].get("component"), "app",
                             "%s in the manifest belongs to %r, not to the application"
                             % (path, files[path].get("component")))
            self.assertIn(path, texts, "%s is in the package and the manifest's text_files does not give it a reason"
                          % path)
            self.assertTrue(str(texts[path].get("why") or "").strip(),
                            "the manifest lists %s with no reason: every shipped plugin file says what it is for" % path)
        self.assertTrue(os.path.isfile(os.path.join(packaged, PLUGIN, ENTRY)),
                        "the package's plugins/ has no %s/%s: the window would load no plugin at all"
                        % (PLUGIN, ENTRY))

    def test_the_unpacked_window_loads_the_plugin_row(self):
        arm = self.the_window("packaged", {})
        reading = self.assert_the_row_is_there(arm)
        shipped = tuple(sorted({name.split("/")[0] for name in common.shipped_plugin_files(ROOT)}))
        self.assertIn(ROW_NAME, reading["rows"],
                      "the window that runs on the package loaded %r, not the plugin the package ships"
                      % (reading["rows"],))
        for row in reading["rows"]:
            self.assertTrue(any(row.startswith("mmdm_plugin_row_%s_" % name) for name in shipped),
                            "the window loaded the row %r, which belongs to no plugin the repository ships (%s)"
                            % (row, ", ".join(shipped)))
        self.assertIsNotNone(self.label, "the plugin's own catalog in the package has no %s row in English" % LABEL_KEY)
        self.assertEqual(reading["text"], self.label,
                         "the row's text is %r; the package's own catalog says %r"
                         % (reading["text"], self.label))

    def test_user_mode_still_finds_the_plugin_beside_the_exe(self):
        user_base = os.path.join(self.work, "user-data")
        shutil.rmtree(user_base, ignore_errors=True)
        os.makedirs(user_base)
        env = common.purified_env({"MMDM_DATA_MODE": "user", "LOCALAPPDATA": user_base,
                                   "XDG_DATA_HOME": user_base})
        cli = os.path.join(self.copy, common.CLI_PACKAGE_NAME)
        rc, out, err = check_portable.run_the_packaged_cli(cli, ["--data-dir"], self.work, env=env)
        self.assertEqual(rc, 0, "the packaged command line program did not run in user mode: %s"
                         % (out + err)[-600:])
        root = check_portable.reported_data_root(out + err)
        self.assertIsNotNone(root, "--data-dir did not say where the data root is: %s" % (out + err)[-600:])
        self.assertTrue(os.path.normcase(os.path.abspath(root)).startswith(
            os.path.normcase(os.path.abspath(user_base))),
            "the user mode data root is %r and not under %r, so this arm judged the wrong root"
            % (root, user_base))
        self.assertNotEqual(os.path.normcase(os.path.abspath(root)),
                            os.path.normcase(os.path.abspath(self.copy)),
                            "in user mode the data root is the exe directory again: the plugin could come from there")
        self.assertFalse(os.path.isdir(os.path.join(root, common.PLUGIN_DIR)),
                         "%s/%s exists, so the plugin this arm reads could come out of the data root"
                         % (root, common.PLUGIN_DIR))
        arm = self.the_window("user", {"MMDM_DATA_MODE": "user", "LOCALAPPDATA": user_base,
                                       "XDG_DATA_HOME": user_base})
        reading = self.assert_the_row_is_there(arm)
        self.assertEqual(reading["text"], self.label,
                         "in user mode the row's text is %r, so the plugin beside the exe was not the one loaded"
                         % (reading["text"],))

    def test_a_data_root_plugin_of_the_same_name_shadows_the_exe_copy_and_says_so(self):
        data_root = os.path.join(self.work, "data-root")
        shadow = os.path.join(data_root, EXTRA_DATA_PLUGINS.replace("/", os.sep))
        shutil.rmtree(data_root, ignore_errors=True)
        os.makedirs(shadow)
        with open(os.path.join(shadow, ENTRY), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(SHADOW_PLUGIN)
        arm = self.the_window("shadow", {"MMDM_DATA_DIR": data_root})
        reading = self.assert_the_row_is_there(arm)
        self.assertEqual(reading["text"], SHADOW_LABEL,
                         "the row's text is %r: the plugin under the data root (%s) did not win over the one beside"
                         " the exe" % (reading["text"], shadow))
        shipped = os.path.join(self.copy, common.PLUGIN_DIR.replace("/", os.sep), PLUGIN)
        self.assertIn("not loaded", arm["blob"],
                      "the window did not say that it skipped the copy beside the exe: %s" % arm["blob"][-600:])
        self.assertIn(shipped, arm["blob"],
                      "the skipped copy is not named by its path (%s): %s" % (shipped, arm["blob"][-600:]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
