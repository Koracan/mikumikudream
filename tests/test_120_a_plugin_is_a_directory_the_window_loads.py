#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: it starts the window program on a data root whose plugins are real directories, and judges that window.
"""Plugins are directories the window loads by name: one adds a File row and runs its function, one raises while it
registers and leaves nothing, one raises when its row is clicked and the window goes on, illegal directories are named
and skipped, a plugin's sibling module imports, a second start reads the edited file, and the exe-directory copy loses to
the data root's same name while a broken host still leaves a window with no plugin rows."""
import glob
import json
import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root  # noqa: E402
from control_port_support import Port, window_environment  # noqa: E402
from gui_shell_support import gui_environment  # noqa: E402

TMP = tmp_root.tmp_dir("t120-plugins")
DATA = os.path.join(TMP, "data")
COPY = os.path.join(TMP, "exe-copy")
COPY_DATA = os.path.join(TMP, "copy-data")
FIRST_LABEL = "Probe Row"
SECOND_LABEL = "Probe Row After Restart"
RAN = "ran.txt"

HELPER = 'SAID = "the sibling was imported"\n'

PROBE = '''import os

import helper


def wrote():
    with open(os.path.join(os.path.dirname(__file__), %r), "w", encoding="utf-8") as handle:
        handle.write(helper.SAID)


def register(host):
    host.add_menu_row(menu="file", after="import_pmx", name="probe", label=%r, run=wrote)
''' % (RAN, FIRST_LABEL)

BOOM = '''def explode():
    raise RuntimeError("the run exploded")


def register(host):
    host.add_menu_row(menu="file", before="quit", name="boom", label="Boom Row", run=explode)
'''

APPENDED = '''def register(host):
    host.add_menu_row(menu="file", name=%r, label=%r, run=lambda: None)
'''

BROKEN_REGISTER = '''def register(host):
    raise RuntimeError("the register exploded")
'''

BROKEN_IMPORT = 'import a_module_this_build_does_not_carry\n'

SIMPLE = '''def register(host):
    host.add_menu_row(menu="file", name=%r, label=%r, run=lambda: None)
'''

PRELUDE = r'''
import json
import os

import mmdm
import mmdm_ui
from PySide6.QtCore import QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlContext, QQmlEngine, QQmlExpression
from PySide6.QtQuick import QQuickWindow

DATA = __DATA__
FIRST_LABEL = __FIRST_LABEL__
SECOND_LABEL = __SECOND_LABEL__
RAN = __RAN__

scene = [window for window in QGuiApplication.topLevelWindows() if isinstance(window, QQuickWindow)][0]
backend = QQmlEngine.contextForObject(scene).contextProperty("backend")
menu = scene.findChild(QObject, "mmdm_menu_file")
frame = QQmlContext(QQmlEngine.contextForObject(scene))
frame.setContextProperty("m", menu)


def name_at(index):
    expression = QQmlExpression(
        frame, menu, "m.itemAt(%d).action ? m.itemAt(%d).action.objectName : m.itemAt(%d).objectName"
        % (index, index, index))
    value, failed = expression.evaluate()
    return "" if failed or value is None else str(value)


def order():
    return [name_at(index) for index in range(menu.property("count"))]


def row(plugin, name):
    return scene.findChild(QObject, "mmdm_plugin_row_" + plugin + "_" + name)


def text_of(plugin, name):
    found = row(plugin, name)
    return None if found is None else found.property("text")


def said():
    #   Every sentence this window has said, in the order it said it: a plugin reporting how it stands is one row.
    return [[one["kind"], one["text"]] for one in mmdm_ui.toasts()]


def ran_path():
    return os.path.join(DATA, "plugins", "probe", RAN)


def ran():
    return os.path.isfile(ran_path())


def ran_text():
    if not ran():
        return None
    with open(ran_path(), encoding="utf-8") as handle:
        return handle.read()
'''

PHASE_ONE = PRELUDE + r'''
reading = {
    "status_start": backend.property("statusText"),
    "said_start": said(),
    "found": {key: row(*key.split("/")) is not None
              for key in ("probe/probe", "boom/boom", "alpha/alpha", "beta/beta",
                        "zz_a_import_broken/broken", "zz_broken/broken")},
    "texts": {key: text_of(*key.split("/"))
              for key in ("probe/probe", "boom/boom", "alpha/alpha", "beta/beta")},
    "plugin_rows": sorted(item.objectName() for item in scene.findChildren(QObject)
                          if item.objectName().startswith("mmdm_plugin_row_")),
    "plugins_context": QQmlEngine.contextForObject(scene).contextProperty("plugins") is not None,
    "plugins_retranslate": QQmlEngine.contextForObject(scene).contextProperty(
        "plugins").metaObject().indexOfMethod("retranslate()") >= 0,
    "menu": order(),
    "row_is_an_action": row("probe", "probe").inherits("QQuickAction"),
    "row_has_shortcut_text": row("probe", "probe").metaObject().indexOfProperty("shortcutText") >= 0,
    "keymap": [entry.get("lands_on") for entry in mmdm.invoke_operator("keymap")["data"]["rows"]],
}
reading["ran_before"] = ran()
row("probe", "probe").click()
reading["ran_after"] = ran()
reading["ran_text"] = ran_text()
reading["status_after_probe"] = backend.property("statusText")
reading["said_after_probe"] = said()
row("boom", "boom").click()
result = reading
'''

PHASE_TWO = PRELUDE + r'''
reading = {"status_after_boom": backend.property("statusText"), "said_after_boom": said()}
if ran():
    os.remove(ran_path())
row("probe", "probe").click()
reading["ran_again"] = ran()
reading["status_after_probe_again"] = backend.property("statusText")
reading["said_after_probe_again"] = said()
path = os.path.join(DATA, "plugins", "probe", "plugin.py")
with open(path, encoding="utf-8") as handle:
    source = handle.read()
with open(path, "w", encoding="utf-8", newline="\n") as handle:
    handle.write(source.replace("label=%r" % FIRST_LABEL, "label=%r" % SECOND_LABEL))
mmdm.invoke_operator("set_language", language="en")
result = reading
'''

PHASE_THREE = PRELUDE + r'''
result = {"text_after_language": text_of("probe", "probe"), "found": row("probe", "probe") is not None}
'''

PHASE_RESTART = PRELUDE + r'''
result = {"text": text_of("probe", "probe"), "found": row("probe", "probe") is not None}
'''

COPY_DRIVER = r'''
import json

import mmdm_ui
from PySide6.QtCore import QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlEngine
from PySide6.QtQuick import QQuickWindow

MARK = __MARK__

scene = [window for window in QGuiApplication.topLevelWindows() if isinstance(window, QQuickWindow)][0]
backend = QQmlEngine.contextForObject(scene).contextProperty("backend")


def text_of(name):
    row = scene.findChild(QObject, name)
    return None if row is None else row.property("text")


print(MARK + json.dumps({
    "status": backend.property("statusText"),
    "said": [[one["kind"], one["text"]] for one in mmdm_ui.toasts()],
    "probe": text_of("mmdm_plugin_row_probe_probe"),
    "shipped": text_of("mmdm_plugin_row_shipped_shipped"),
    "desk": text_of("mmdm_plugin_row_desk_desk"),
    "any_plugin_row": [item.objectName() for item in scene.findChildren(QObject)
                       if item.objectName().startswith("mmdm_plugin_row_")],
}, sort_keys=True))
'''

_ARMS = {}
_COPY_ARMS = {}


def _write_plugin(root, plugin, source):
    directory = os.path.join(root, "plugins", plugin)
    os.makedirs(directory)
    with open(os.path.join(directory, "plugin.py"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(source)
    return directory


def _copy_scripts(destination):
    scripts = os.path.join(os.path.dirname(os.path.abspath(gui_environment().exe)), "python_scripts")
    shutil.copytree(scripts, destination)
    shutil.rmtree(os.path.join(destination, "__pycache__"), ignore_errors=True)


def _prepare_data_root():
    shutil.rmtree(DATA, ignore_errors=True)
    _copy_scripts(os.path.join(DATA, "python_scripts"))
    probe = _write_plugin(DATA, "probe", PROBE)
    with open(os.path.join(probe, "helper.py"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(HELPER)
    _write_plugin(DATA, "boom", BOOM)
    _write_plugin(DATA, "alpha", APPENDED % ("alpha", "Alpha Row"))
    _write_plugin(DATA, "beta", APPENDED % ("beta", "Beta Row"))
    _write_plugin(DATA, "zz_a_import_broken", BROKEN_IMPORT)
    _write_plugin(DATA, "zz_broken", BROKEN_REGISTER)
    _write_plugin(DATA, "bad-name", SIMPLE % ("bad", "Bad Row"))
    _write_plugin(DATA, ".hidden", SIMPLE % ("hidden", "Hidden Row"))
    os.makedirs(os.path.join(DATA, "plugins", "noentry"))
    with open(os.path.join(DATA, "plugins", "noentry", "notes.txt"), "w", encoding="utf-8") as handle:
        handle.write("no plugin.py here\n")
    os.makedirs(os.path.join(DATA, "plugins", "__pycache__"))


def _ask(port, source):
    answer = port.ask_json({"type": "run_script", "code": source})
    if answer.get("status") != "ok":
        raise AssertionError("a reading of the plugin window did not run: %s"
                             % (json.dumps(answer)[-1600:],))
    return answer.get("result")


def _arm():
    if _ARMS:
        return _ARMS
    _prepare_data_root()
    first_source = PHASE_ONE.replace("__DATA__", repr(DATA)).replace("__FIRST_LABEL__", repr(FIRST_LABEL)) \
        .replace("__SECOND_LABEL__", repr(SECOND_LABEL)).replace("__RAN__", repr(RAN))
    other_sources = {name: source.replace("__DATA__", repr(DATA)).replace("__FIRST_LABEL__", repr(FIRST_LABEL))
                     .replace("__SECOND_LABEL__", repr(SECOND_LABEL)).replace("__RAN__", repr(RAN))
                     for name, source in (("two", PHASE_TWO), ("three", PHASE_THREE), ("restart", PHASE_RESTART))}
    with Port(argv=["--port", "0"], label="t120-plugins", env={"MMDM_DATA_DIR": DATA}) as port:
        _ARMS["first"] = _ask(port, first_source)
        port.wait_for_lines(lambda lines: any("the run exploded" in line for line in lines))
        _ARMS["second"] = _ask(port, other_sources["two"])
        _ARMS["third"] = _ask(port, other_sources["three"])
        _ARMS["stderr"] = "\n".join(port.lines)
    with Port(argv=["--port", "0"], label="t120-plugins-restart", env={"MMDM_DATA_DIR": DATA}) as port:
        _ARMS["restart"] = _ask(port, other_sources["restart"])
    return _ARMS


def _run_copy(exe, data_root, driver):
    environment = gui_environment()
    environ = window_environment()
    environ["PATH"] = environment.qt_bin + os.pathsep + environ.get("PATH", "")
    environ["MMDM_DATA_DIR"] = data_root
    proc = subprocess.run([exe, "python", driver], cwd=ROOT, env=environ, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    reading = None
    for line in (proc.stdout or "").splitlines():
        if line.startswith("[T120] "):
            reading = json.loads(line[len("[T120] "):])
    return proc, reading


def _prepare_copy():
    environment = gui_environment()
    exe_dir = os.path.dirname(os.path.abspath(environment.exe))
    shutil.rmtree(COPY, ignore_errors=True)
    os.makedirs(COPY)
    shutil.copy2(environment.exe, os.path.join(COPY, os.path.basename(environment.exe)))
    for name in glob.glob(os.path.join(exe_dir, "python*.dll")):
        shutil.copy2(name, os.path.join(COPY, os.path.basename(name)))
    _copy_scripts(os.path.join(COPY, "python_scripts"))
    if os.path.isdir(os.path.join(exe_dir, "i18n")):
        shutil.copytree(os.path.join(exe_dir, "i18n"), os.path.join(COPY, "i18n"))
    _write_plugin(COPY, "probe", SIMPLE % ("probe", "Exe Row"))
    _write_plugin(COPY, "shipped", SIMPLE % ("shipped", "Shipped Row"))
    shutil.rmtree(COPY_DATA, ignore_errors=True)
    _copy_scripts(os.path.join(COPY_DATA, "python_scripts"))
    _write_plugin(COPY_DATA, "probe", SIMPLE % ("probe", "Data Row"))
    _write_plugin(COPY_DATA, "desk", SIMPLE % ("desk", "Desk Row"))
    with open(os.path.join(TMP, "copy-driver.py"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(COPY_DRIVER.replace("__MARK__", repr("[T120] ")))


def _copy_arms():
    if _COPY_ARMS:
        return _COPY_ARMS
    _prepare_copy()
    exe = os.path.join(COPY, os.path.basename(gui_environment().exe))
    _COPY_ARMS["two_roots"] = _run_copy(exe, COPY_DATA, os.path.join(TMP, "copy-driver.py"))
    with open(os.path.join(COPY, "python_scripts", "mmdm_plugins.py"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write("raise RuntimeError('the plugin host is broken')\n")
    shutil.rmtree(os.path.join(COPY, "python_scripts", "__pycache__"), ignore_errors=True)
    _COPY_ARMS["broken_host"] = _run_copy(exe, COPY_DATA, os.path.join(TMP, "copy-driver.py"))
    return _COPY_ARMS


class PluginsTest(unittest.TestCase):

    def _copy_reading(self, name):
        proc, reading = _copy_arms()[name]
        self.assertEqual(proc.returncode, 0, "the copied window did not end green: %s"
                         % ((proc.stderr or proc.stdout or "")[-1600:],))
        self.assertIsNotNone(reading, "the copied window printed no reading: %s"
                             % ((proc.stderr or proc.stdout or "")[-1600:],))
        return reading, proc

    def test_one_plugin_adds_one_file_row_whose_text_is_the_label(self):
        arm = _arm()
        reading = arm["first"]
        self.assertTrue(reading["found"]["probe/probe"], "the File menu has no row for the plugin 'probe'")
        self.assertEqual(reading["texts"]["probe/probe"], FIRST_LABEL)
        self.assertFalse(reading["row_is_an_action"], "the plugin row is an Action, which the translation pass overwrites")
        self.assertFalse(reading["row_has_shortcut_text"], "the plugin row carries a shortcutText cell")
        self.assertFalse([name for name in reading["keymap"] if str(name).startswith("mmdm_plugin_row_")],
                         "a keymap row lands on a plugin row: %r" % (reading["keymap"],))
        self.assertTrue(reading["plugins_context"], "the scene has no 'plugins' object to read")
        self.assertTrue(reading["plugins_retranslate"], "the published plugins object has no retranslate slot")
        print("[T120] row %r" % (reading["texts"]["probe/probe"],))

    def test_the_rows_are_inserted_where_their_plugin_asked_and_sorted_by_directory(self):
        menu = _arm()["first"]["menu"]
        self.assertEqual(menu.index("mmdm_plugin_row_probe_probe"),
                         menu.index("mmdm_action_import_pmx") + 1,
                         "the 'after import_pmx' row did not land right after that row: %r" % (menu,))
        self.assertEqual(menu.index("mmdm_plugin_row_boom_boom") + 1, menu.index("mmdm_action_quit"),
                         "the 'before quit' row did not land right before that row: %r" % (menu,))
        self.assertLess(menu.index("mmdm_plugin_row_alpha_alpha"), menu.index("mmdm_plugin_row_beta_beta"),
                        "the plugins were not loaded by directory name: %r" % (menu,))
        print("[T120] menu %r" % (menu,))

    def test_a_click_runs_the_function_and_says_nothing(self):
        reading = _arm()["first"]
        self.assertFalse(reading["ran_before"], "the plugin function ran before its row was clicked")
        self.assertTrue(reading["ran_after"], "clicking the plugin row did not run its function")
        self.assertEqual(reading["ran_text"], "the sibling was imported",
                         "the plugin's sibling module was not the one its function read: %r" % (reading["ran_text"],))
        self.assertEqual(reading["said_after_probe"], reading["said_start"],
                         "a successful plugin run said something: %r -> %r"
                         % (reading["said_start"], reading["said_after_probe"]))
        self.assertEqual(reading["status_after_probe"], reading["status_start"],
                         "a successful plugin run moved the status line: %r -> %r"
                         % (reading["status_start"], reading["status_after_probe"]))
        print("[T120] ran %r" % (reading["ran_text"],))

    def test_a_failing_run_says_failed_and_the_window_goes_on(self):
        arm = _arm()
        reading = arm["second"]
        failures = [text for kind, text in reading["said_after_boom"] if kind == "failure"]
        self.assertTrue(failures, "a failing plugin run left no failed row: %r" % (reading["said_after_boom"],))
        self.assertTrue([one for one in failures if "boom" in one],
                        "the failed row does not name the plugin: %r" % (failures,))
        self.assertTrue([one for one in failures if "the run exploded" in one])
        self.assertFalse([one for one in failures if one.startswith("failed:")],
                         "a failed run landed as the bare command line: %r" % (failures,))
        self.assertNotIn("failed:", reading["status_after_boom"],
                         "the failed line landed on the status line: %r" % (reading["status_after_boom"],))
        self.assertIn("the run exploded", arm["stderr"], "the failing run left no traceback on stderr")
        self.assertIn("Traceback", arm["stderr"], "the failing run left no traceback on stderr")
        self.assertTrue(reading["ran_again"], "the window stopped running plugin rows after one failed run")
        self.assertEqual(reading["said_after_probe_again"], reading["said_after_boom"],
                         "a successful run after a failure said something new")
        print("[T120] failed %r" % (failures,))

    def test_an_import_or_register_that_raises_leaves_no_row_and_names_the_plugin(self):
        arm = _arm()
        reading = arm["first"]
        self.assertFalse(reading["found"]["zz_a_import_broken/broken"],
                         "a plugin whose module could not be imported left a row behind")
        self.assertFalse(reading["found"]["zz_broken/broken"], "a plugin whose register raised left a row behind")
        failures = [text for kind, text in reading["said_start"] if kind == "failure"]
        self.assertTrue(failures, "a plugin that could not be loaded left no failed row: %r"
                        % (reading["said_start"],))
        self.assertTrue([one for one in failures if "zz_broken" in one],
                        "the failed row does not name the plugin directory: %r" % (failures,))
        self.assertFalse([one for one in failures if one.startswith("plugin '")],
                         "a plugin sentence landed as English prose: %r" % (failures,))
        self.assertIn("zz_a_import_broken", arm["stderr"],
                      "stderr does not name the plugin whose module could not be imported")
        self.assertIn("zz_broken", arm["stderr"], "stderr does not name the plugin whose register raised")
        self.assertIn("the register exploded", arm["stderr"])
        print("[T120] broken %r" % (failures,))

    def test_skipped_directories_do_not_stop_the_window(self):
        arm = _arm()
        reading = arm["first"]
        self.assertEqual(reading["plugin_rows"], ["mmdm_plugin_row_alpha_alpha", "mmdm_plugin_row_beta_beta",
                                                 "mmdm_plugin_row_boom_boom",
                                                 "mmdm_plugin_row_mmd_keyedit_fold",
                                                 "mmdm_plugin_row_mmd_keyedit_mirror",
                                                 "mmdm_plugin_row_mmd_keyedit_move",
                                                 "mmdm_plugin_row_mmd_keyedit_reverse",
                                                 "mmdm_plugin_row_mmd_keyedit_sample",
                                                 "mmdm_plugin_row_mmd_keyedit_scale",
                                                 "mmdm_plugin_row_mmd_pmm_import_pmm",
                                                 "mmdm_plugin_row_probe_probe"],
                         "a directory without an entry, a dot directory, an illegal name or a failed register became a"
                         " plugin row: %r" % (reading["plugin_rows"],))
        normalized = arm["stderr"].replace("\\", "/")
        self.assertIn("bad-name", normalized, "the illegal plugin name was skipped without being named on stderr")
        self.assertIn("skipped", normalized)
        print("[T120] skipped %r" % ([line for line in arm["stderr"].splitlines() if "bad-name" in line],))

    def test_the_edited_plugin_file_waits_for_a_restart(self):
        arm = _arm()
        self.assertEqual(arm["third"]["text_after_language"], FIRST_LABEL,
                         "editing the plugin file or a language pass changed the live row without a restart")
        self.assertTrue(arm["restart"]["found"], "the restarted window has no row for the plugin")
        self.assertEqual(arm["restart"]["text"], SECOND_LABEL,
                         "a restart did not read the edited plugin file: %r" % (arm["restart"]["text"],))
        print("[T120] restart %r -> %r" % (arm["third"]["text_after_language"], arm["restart"]["text"]))

    def test_the_data_root_wins_over_the_exe_copy_and_says_so(self):
        reading, proc = self._copy_reading("two_roots")
        self.assertEqual(reading["probe"], "Data Row",
                         "the exe-directory copy won over the data root's same name: %r" % (reading["probe"],))
        self.assertEqual(reading["shipped"], "Shipped Row",
                         "a plugin under the exe directory alone did not load: %r" % (reading["shipped"],))
        self.assertEqual(reading["desk"], "Desk Row",
                         "a plugin under the data root did not load: %r" % (reading["desk"],))
        normalized = (proc.stderr or "").replace("\\", "/")
        self.assertIn("same name", normalized, "stderr does not say which copy won: %r" % (proc.stderr[-800:],))
        self.assertIn(COPY_DATA.replace("\\", "/"), normalized, "stderr does not name the data root's copy")
        print("[T120] two roots %r" % (reading,))

    def test_a_host_that_cannot_be_imported_leaves_a_window_with_no_plugin_rows(self):
        reading, proc = self._copy_reading("broken_host")
        self.assertFalse(reading["any_plugin_row"], "plugin rows were made by a host that could not be imported")
        failures = [text for kind, text in reading["said"] if kind == "failure"]
        self.assertTrue(failures, "the broken host left no failed row: %r" % (reading["said"],))
        self.assertTrue([one for one in failures if "mmdm_plugins.py" in one],
                        "the failed row does not name the host module")
        self.assertFalse([one for one in failures if one.startswith("the plugins module at")],
                         "the host's sentence landed as English prose: %r" % (failures,))
        self.assertIn("mmdm_plugins.py", proc.stderr, "stderr does not name the host module")
        print("[T120] no host %r" % (reading["status"],))


if __name__ == "__main__":
    unittest.main(verbosity=2)
