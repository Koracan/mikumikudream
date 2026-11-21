#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: the File rows are that window's own scene, so every reading here is one window's tree.
"""The File menu is the scene's own: every row is found by its object name, and the one translation pass gives the
rows and the menu their words in either language without a restart."""
import json
import os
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

TMP = tmp_root.tmp_dir("t110-the-file-rows")
MARK = "[T110] "
ROWS = ("mmdm_action_new_project", "mmdm_action_import_pmx", "mmdm_action_import_vmd",
        "mmdm_action_open_project", "mmdm_action_save_project", "mmdm_action_export_baked_vmd",
        "mmdm_action_quit")

CODE = r'''
import json
import os
import sys

_scripts = os.path.join(os.path.dirname(sys.executable), "python_scripts")
if _scripts not in sys.path:
    sys.path.insert(0, _scripts)
import mmdm
import mmdm_i18n
from PySide6.QtCore import QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlEngine
from PySide6.QtQuick import QQuickWindow

MARK = __MARK__
ROWS = __ROWS__

scene = [window for window in QGuiApplication.topLevelWindows() if isinstance(window, QQuickWindow)][0]
context = QQmlEngine.contextForObject(scene)
backend = context.contextProperty("backend")
menu = scene.findChild(QObject, "mmdm_menu_file")
keymap = mmdm.invoke_operator("keymap")["data"]["rows"]


def words():
    out = {"title": menu.property("title"), "texts": {}, "tips": {}, "shortcuts": {}, "found": {}, "enabled": {}}
    for name in ROWS:
        row = scene.findChild(QObject, name)
        out["found"][name] = row is not None
        if row is None:
            continue
        out["texts"][name] = row.property("text")
        out["tips"][name] = row.property("toolTip")
        out["shortcuts"][name] = row.property("shortcutText")
        out["enabled"][name] = row.property("enabled")
    return out


def read(language):
    os.reload_environ()
    mmdm.invoke_operator("set_language", language=language)
    os.reload_environ()
    out = words()
    out["expected_title"] = mmdm_i18n.tr("menu.file")
    out["expected_texts"] = dict((name, mmdm_i18n.tr("action." + name[len("mmdm_action_"):])) for name in ROWS)
    out["expected_tips"] = dict((name, mmdm_i18n.tr("action_tip." + name[len("mmdm_action_"):])) for name in ROWS)
    out["listing"] = [(row["name"], row["menu"], row["landing"], row["command"], row["label"])
                      for row in mmdm.invoke_operator("capability_table")["data"]["menu"]]
    return out


reading = {"ready": backend.property("commandsReady"), "zh": read("zh"), "en": read("en"), "keymap": keymap}

mmdm.invoke_operator("set_start_frame", frame=5)
reading["dirty_before_the_new_row"] = mmdm.invoke_operator("state")["data"]["dirty"]
scene.findChild(QObject, "mmdm_action_new_project").trigger(None)
reading["dirty_after_the_new_row"] = mmdm.invoke_operator("state")["data"]["dirty"]

print(MARK + json.dumps(reading, sort_keys=True, ensure_ascii=False))
'''

_READING = []


def the_reading():
    if _READING:
        return _READING[0]
    environment = gui_environment()
    with Port(argv=["--port", "0"], label="t110-the-file-rows", env={"MMDM_DATA_DIR": os.path.dirname(
            os.path.abspath(environment.exe))}) as port:
        answer = port.ask_json({"type": "run_script",
                                "code": CODE.replace("__MARK__", repr(MARK)).replace("__ROWS__", repr(ROWS))})
    if answer.get("status") != "ok":
        raise AssertionError("the reading did not run: %s" % (json.dumps(answer)[-1400:],))
    reading = None
    for line in (answer.get("stdout") or "").splitlines():
        if line.startswith(MARK):
            reading = json.loads(line[len(MARK):])
    if reading is None:
        raise AssertionError("the window printed no %s line: %s"
                             % (MARK.strip(), (answer.get("stderr") or answer.get("stdout") or "")[-1400:]))
    _READING.append(reading)
    return reading


def the_keymap_combination(reading, name):
    for row in reading["keymap"]:
        if row["landing"] == "menu_row" and row["lands_on"] == name:
            return row["combination"]
    return ""


class TheFileRowsTest(unittest.TestCase):

    def test_every_row_and_its_menu_are_found_by_their_object_names(self):
        reading = the_reading()
        self.assertTrue(reading["ready"], "the window has no commands object: %r" % (reading["ready"],))
        for language in ("zh", "en"):
            arm = reading[language]
            names = [row[0] for row in arm["listing"]]
            self.assertGreater(len(names), len(ROWS),
                               "the listing names %d row(s) in %s, so it cannot hold the scene's own as well"
                               % (len(names), language))
            self.assertEqual(sorted(names), sorted(set(names)),
                             "the listing names a row twice in %s: %r" % (language, names))
            for name in ROWS:
                listed = [row for row in arm["listing"] if row[0] == name]
                self.assertEqual(len(listed), 1,
                                 "the listing carries %r %d time(s) in %s" % (name, len(listed), language))
                self.assertEqual(listed[0][1], "mmdm_menu_file",
                                 "the listing puts %r in the menu %r" % (name, listed[0][1]))
                self.assertEqual(listed[0][4], arm["texts"][name],
                                 "the listing's words for %r are %r, the scene shows %r"
                                 % (name, listed[0][4], arm["texts"][name]))
                self.assertEqual((listed[0][2], listed[0][3]), ("", ""),
                                 "the listing says %r lands on %r, and the scene lands on nothing"
                                 % (name, listed[0][3]))
                self.assertTrue(arm["found"][name], "the window has no row named %r" % (name,))
                self.assertTrue(arm["enabled"][name],
                                "the row %r is switched off although the commands module is there" % (name,))

    def test_the_rows_and_the_menu_speak_the_catalog_in_either_language_without_a_restart(self):
        reading = the_reading()
        for language in ("zh", "en"):
            arm = reading[language]
            self.assertEqual(arm["title"], arm["expected_title"],
                             "the File menu is titled %r in %s, not the catalog's %r"
                             % (arm["title"], language, arm["expected_title"]))
            for name in ROWS:
                key = "action." + name[len("mmdm_action_"):]
                self.assertEqual(arm["texts"][name], arm["expected_texts"][name],
                                 "%s reads %r in %s where the catalog says %r"
                                 % (name, arm["texts"][name], language, arm["expected_texts"][name]))
                self.assertEqual(arm["tips"][name], arm["expected_tips"][name],
                                 "%s is told about with %r in %s where the catalog says %r"
                                 % (name, arm["tips"][name], language, arm["expected_tips"][name]))
                self.assertNotEqual(arm["texts"][name], key,
                                    "%s came back as its own key in %s: no catalog was read" % (name, language))
        self.assertNotEqual(reading["zh"]["title"], reading["en"]["title"],
                            "the File menu's title did not move with the language")
        for name in ROWS:
            self.assertNotEqual(reading["zh"]["texts"][name], reading["en"]["texts"][name],
                                "%s reads the same words in both languages" % (name,))
        print("%s zh %r / en %r" % (MARK, reading["zh"]["texts"], reading["en"]["texts"]))

    def test_a_row_shows_the_combination_the_keymap_gave_it_and_nothing_it_was_not_given(self):
        reading = the_reading()
        known = [row for row in reading["keymap"] if row["landing"] == "menu_row"]
        self.assertTrue(known, "the keymap names no menu row at all, so this reading proves nothing")
        for language in ("zh", "en"):
            for name in ROWS:
                self.assertEqual(reading[language]["shortcuts"][name], the_keymap_combination(reading, name),
                                 "%s shows the combination %r where the keymap gave it %r"
                                 % (name, reading[language]["shortcuts"][name], the_keymap_combination(reading, name)))
        print("%s shortcuts %r" % (MARK, reading["en"]["shortcuts"]))

    def test_the_new_project_row_is_a_backend_method_and_lands_on_the_session(self):
        reading = the_reading()
        self.assertIs(reading["dirty_before_the_new_row"], True,
                      "the session was not unsaved before the row ran: %r" % (reading,))
        self.assertIs(reading["dirty_after_the_new_row"], False,
                      "the new-project row left the session unsaved: %r" % (reading,))
        print("%s new project: %r -> %r" % (MARK, reading["dirty_before_the_new_row"],
                                           reading["dirty_after_the_new_row"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
