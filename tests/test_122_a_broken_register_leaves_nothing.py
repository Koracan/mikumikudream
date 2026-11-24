#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: it starts the window program on a data root whose first plugin adds a catalog and then raises, and
# judges what that window kept.
"""A register that raises leaves nothing behind: the rows it added are absent, the catalog it added answers nothing,
the plugin after it loads and runs, the failure line names the plugin directory and the last exception line, and the
window's own commands rows stay enabled."""
import json
import os
import shutil
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root  # noqa: E402
from control_port_support import Port  # noqa: E402
from gui_shell_support import gui_environment  # noqa: E402

TMP = tmp_root.tmp_dir("t122-atomic-register")
DATA = os.path.join(TMP, "data")
MARK = "[T122] "
ATOMIC_KEY = "plugin.atomic.only"
LATER_LABEL = "plugin.later.row"
LATER_TEXT = "Later Row"
EXPLODED = "the atomic register exploded"
DATA_ROWS = ("mmdm_action_import_pmx", "mmdm_action_import_vmd", "mmdm_action_open_project",
             "mmdm_action_save_project", "mmdm_action_export_baked_vmd", "mmdm_action_copy_keys",
             "mmdm_action_cut_keys", "mmdm_action_paste_keys", "mmdm_action_paste_keys_relatively",
             "mmdm_action_edit_start_frame", "mmdm_action_quit")

ATOMIC_CATALOG = ("plugin.atomic.row\ten\tAtomic Row\n"
                  "plugin.atomic.only\ten\tAtomic Only\n")

LATER_CATALOG = "plugin.later.row\ten\t%s\n" % LATER_TEXT

ATOMIC = '''import os

HERE = os.path.dirname(os.path.abspath(__file__))


def register(host):
    host.add_catalog(os.path.join(HERE, "atomic.tsv"))
    host.add_menu_row(menu="file", after="import_pmx", name="atomic", label="plugin.atomic.row",
                      run=lambda: None)
    raise RuntimeError(%r)
''' % EXPLODED

LATER = '''import os

HERE = os.path.dirname(os.path.abspath(__file__))


def wrote():
    with open(os.path.join(HERE, "ran.txt"), "w", encoding="utf-8") as handle:
        handle.write("ran")


def register(host):
    host.add_catalog(os.path.join(HERE, "later.tsv"))
    host.add_menu_row(menu="file", after="import_pmx", name="later", label=%r, run=wrote)
''' % LATER_LABEL

SOURCE = r'''
import json
import os
import sys

_scripts = os.path.join(os.path.dirname(sys.executable), "python_scripts")
if _scripts not in sys.path:
    sys.path.insert(0, _scripts)
import mmdm
import mmdm_i18n
import mmdm_ui
from PySide6.QtCore import QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlEngine
from PySide6.QtQuick import QQuickWindow

MARK = __MARK__
DATA = __DATA__
DATA_ROWS = __DATA_ROWS__

scene = [window for window in QGuiApplication.topLevelWindows() if isinstance(window, QQuickWindow)][0]
backend = QQmlEngine.contextForObject(scene).contextProperty("backend")
later = scene.findChild(QObject, "mmdm_plugin_row_later_later")
reading = {
    "ready": backend.property("commandsReady"),
    "status": backend.property("statusText"),
    "said": [one["text"] for one in mmdm_ui.toasts() if one["kind"] == "failure"],
    "atomic_row": scene.findChild(QObject, "mmdm_plugin_row_atomic_atomic") is not None,
    "later_row": later is not None,
    "later_text": None if later is None else later.property("text"),
    "later_enabled": None if later is None else later.property("enabled"),
    "atomic_key": mmdm_i18n.tr("plugin.atomic.only"),
    "later_key": mmdm_i18n.tr(__LATER_LABEL__),
    "commands_rows": {name: scene.findChild(QObject, name).property("enabled") for name in DATA_ROWS},
}
if later is not None:
    later.click()
reading["ran"] = os.path.isfile(os.path.join(DATA, "plugins", "later", "ran.txt"))
reading["status_after"] = backend.property("statusText")
reading["said_after"] = [one["text"] for one in mmdm_ui.toasts() if one["kind"] == "failure"]
print(MARK + json.dumps(reading, sort_keys=True, ensure_ascii=False))
'''

READING = []


def _write_plugin(root, name, source, catalog_name, catalog_text):
    directory = os.path.join(root, "plugins", name)
    os.makedirs(directory)
    with open(os.path.join(directory, "plugin.py"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(source)
    with open(os.path.join(directory, catalog_name), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(catalog_text)
    return directory


def _prepare_data_root():
    shutil.rmtree(DATA, ignore_errors=True)
    shutil.copytree(os.path.join(os.path.dirname(os.path.abspath(gui_environment().exe)), "python_scripts"),
                    os.path.join(DATA, "python_scripts"))
    shutil.rmtree(os.path.join(DATA, "python_scripts", "__pycache__"), ignore_errors=True)
    _write_plugin(DATA, "atomic", ATOMIC, "atomic.tsv", ATOMIC_CATALOG)
    _write_plugin(DATA, "later", LATER, "later.tsv", LATER_CATALOG)


def _arm():
    if READING:
        return READING[0]
    _prepare_data_root()
    source = (SOURCE.replace("__MARK__", repr(MARK)).replace("__DATA__", repr(DATA))
              .replace("__DATA_ROWS__", repr(DATA_ROWS)).replace("__LATER_LABEL__", repr(LATER_LABEL)))
    with Port(argv=["--port", "0"], label="t122-atomic-register", env={"MMDM_DATA_DIR": DATA}) as port:
        answer = port.ask_json({"type": "run_script", "code": source})
        if answer.get("status") != "ok":
            raise AssertionError("a reading of the atomic-register window did not run: %s"
                                 % (json.dumps(answer)[-1600:],))
        reading = None
        for line in (answer.get("stdout") or "").splitlines():
            if line.startswith(MARK):
                reading = json.loads(line[len(MARK):])
        if reading is None:
            raise AssertionError("a reading of the atomic-register window printed nothing: %s"
                                 % (json.dumps(answer)[-1600:],))
        READING.append({"reading": reading, "lines": "\n".join(port.lines)})
    return READING[0]


class AtomicRegisterTest(unittest.TestCase):

    def test_a_plugin_that_raises_after_adding_a_catalog_leaves_no_key(self):
        arm = _arm()["reading"]
        self.assertFalse(arm["atomic_row"], "the plugin that raised still left its row behind")
        self.assertEqual(arm["atomic_key"], ATOMIC_KEY,
                         "the catalog of the plugin that raised is still registered: %r" % (arm["atomic_key"],))
        self.assertEqual(arm["later_key"], LATER_TEXT,
                         "the plugin loaded after the broken one did not get its own catalog: %r"
                         % (arm["later_key"],))
        print("%s keys %r / %r" % (MARK, arm["atomic_key"], arm["later_key"]))

    def test_two_plugins_where_the_first_raises_and_the_second_loads_and_runs(self):
        arm = _arm()["reading"]
        self.assertTrue(arm["later_row"], "the plugin loaded after the broken one left no row")
        self.assertEqual(arm["later_text"], LATER_TEXT,
                         "the row of the plugin after the broken one does not show its catalog text: %r"
                         % (arm["later_text"],))
        self.assertIs(arm["later_enabled"], True, "the row of the plugin after the broken one is disabled")
        self.assertTrue(arm["ran"], "clicking the row of the plugin after the broken one did not run its function")
        self.assertEqual(arm["said_after"], arm["said"],
                         "a successful plugin run said something: %r -> %r"
                         % (arm["said"], arm["said_after"]))
        print("%s later %r" % (MARK, arm["later_text"]))

    def test_the_failure_names_the_plugin_directory_and_the_last_line(self):
        arm = _arm()
        reading = arm["reading"]
        directory = os.path.join(DATA, "plugins", "atomic")
        failed = reading["said"][-1] if reading["said"] else ""
        normalized_status = failed.replace("\\", "/")
        self.assertTrue(failed, "the broken register left no failed row")
        self.assertFalse(failed.startswith("failed: "),
                         "the failed row still repeats the stderr prefix: %r" % (failed,))
        self.assertIn(directory.replace("\\", "/"), normalized_status,
                      "the failed row does not name the plugin directory: %r" % (failed,))
        self.assertIn(EXPLODED, failed,
                      "the failed row does not carry the last exception line: %r" % (failed,))
        normalized_stderr = arm["lines"].replace("\\", "/")
        self.assertIn("Traceback", arm["lines"], "the broken register left no traceback on stderr")
        self.assertIn(directory.replace("\\", "/"), normalized_stderr,
                      "stderr does not name the plugin directory")
        self.assertIn(EXPLODED, arm["lines"], "stderr does not carry the exception")
        print("%s failed %r" % (MARK, failed))

    def test_the_window_keeps_its_own_commands_rows(self):
        arm = _arm()["reading"]
        self.assertIs(arm["ready"], True, "the window did not load its own commands module")
        for name in DATA_ROWS:
            self.assertIs(arm["commands_rows"][name], True, "the broken plugin switched off %s" % name)
        print("%s commands rows %r" % (MARK, arm["commands_rows"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
