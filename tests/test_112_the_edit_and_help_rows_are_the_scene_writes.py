#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: every reading here is one window's own tree - its Edit and Help rows, the history they move and the
# one translation pass that writes their words.
"""The Edit and Help menus are the scene's own rows: found by object name, greyed by the history, and moved by a click,
a key and the pass that fills their words in either language."""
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
from control_port_support import Port, run_code  # noqa: E402
from gui_shell_support import gui_environment  # noqa: E402

TMP = tmp_root.tmp_dir("t112-the-edit-and-help-rows")
MARK = "[T112] "
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
ROWS = ("mmdm_action_undo", "mmdm_action_redo", "mmdm_action_keypose", "mmdm_action_edit_start_frame",
        "mmdm_action_help_usage", "mmdm_action_help_about")
MENUS = ("mmdm_menu_edit", "mmdm_menu_help")
CANCEL_SENTENCE = "the start frame was not changed"

PRELUDE = r'''
import json
import os
import sys

_scripts = os.path.join(os.path.dirname(sys.executable), "python_scripts")
if _scripts not in sys.path:
    sys.path.insert(0, _scripts)
import mmdm
import mmdm_dialogs
import mmdm_i18n
from PySide6.QtCore import QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlEngine
from PySide6.QtQuick import QQuickWindow

MARK = __MARK__
ROWS = __ROWS__
MENUS = __MENUS__
MODEL = __MODEL__

scene = [window for window in QGuiApplication.topLevelWindows() if isinstance(window, QQuickWindow)][0]
backend = QQmlEngine.contextForObject(scene).contextProperty("backend")


def row(name):
    return scene.findChild(QObject, name)


def say(**cells):
    print(MARK + json.dumps(cells, sort_keys=True, ensure_ascii=False))


def history():
    state = mmdm.invoke_operator("state")["data"]
    return {"depth": state["undo_depth"], "cursor": state["undo_cursor"], "start": state["start_frame"]}


def the_rows():
    out = {}
    for name in ROWS:
        found = row(name)
        out[name] = None if found is None else {
            "text": found.property("text"), "tip": found.property("toolTip"),
            "shortcut": found.property("shortcutText"), "enabled": found.property("enabled")}
    return out


def history_arm(label):
    say(arm="history", label=label, history=history(),
        undo=row("mmdm_action_undo").property("enabled"),
        redo=row("mmdm_action_redo").property("enabled"))


def select_a_bone():
    for one in mmdm.invoke_operator("row_model")["data"]["rows"]:
        if one["kind"] == "bone":
            mmdm.invoke_operator("select_row", row=one["identity"])
            return one["identity"]
    return None


def keys_arm(label):
    keys = {}
    for one in mmdm.invoke_operator("row_model")["data"]["rows"]:
        keys[one["identity"]] = one["key_frames"]
    say(arm="keys", label=label, frame=mmdm.invoke_operator("state")["data"]["frame"], keys=keys)


def the_keymap():
    #   The combination a row shows is the one the keymap's first row for it gives, so a second combination for the
    #   same row does not stand in for the first.
    out = {}
    for one in mmdm.invoke_operator("keymap")["data"]["rows"]:
        if one["landing"] == "menu_row" and one["lands_on"] not in out:
            out[one["lands_on"]] = one["combination"]
    return out


def words(language):
    mmdm.invoke_operator("set_language", language=language)
    os.reload_environ()
    say(arm="words", language=language,
        titles=dict((name, scene.findChild(QObject, name).property("title")) for name in MENUS),
        rows=the_rows(),
        expect_texts=dict((name, mmdm_i18n.tr("action." + name[len("mmdm_action_"):])) for name in ROWS),
        expect_tips=dict((name, mmdm_i18n.tr("action_tip." + name[len("mmdm_action_"):])) for name in ROWS),
        expect_titles=dict((name, mmdm_i18n.tr("menu." + name[len("mmdm_menu_"):])) for name in MENUS),
        keymap=the_keymap(),
        listing=[(one["name"], one["menu"], one["landing"], one["command"], one["label"])
                 for one in mmdm.invoke_operator("capability_table")["data"]["menu"] if one["menu"] in MENUS])
'''

STEPS = (
    ("setup", 'mmdm.invoke_operator("new_project")\nsay(arm="step")\n'),
    ("empty history", "history_arm('empty history')\n"),
    ("one edit", 'mmdm.invoke_operator("set_start_frame", frame=7)\nsay(arm="step")\n'),
    ("after one edit", "history_arm('after one edit')\n"),
    ("undo row", 'mmdm_action_undo = row("mmdm_action_undo")\nmmdm_action_undo.trigger(None)\nsay(arm="step")\n'),
    ("after the undo row", "history_arm('after the undo row')\n"),
    ("redo row", 'row("mmdm_action_redo").trigger(None)\nsay(arm="step")\n'),
    ("after the redo row", "history_arm('after the redo row')\n"),
    ("keys before", 'mmdm.invoke_operator("set_start_frame", frame=9)\nsay(arm="step")\n'),
    ("key ctrl+z", 'before = history()\n'
                   'answer = mmdm.invoke_operator("window_key", key="z", ctrl=True)["data"]\n'
                   'say(arm="key", which="ctrl+z", answer=answer, before=before, after=history())\n'),
    ("key the undo row", 'before = history()\n'
                         'row("mmdm_action_undo").trigger(None)\n'
                         'say(arm="key", which="the undo row", answer={"landed": "", "lands_on": "", "bound": False},\n'
                         '    before=before, after=history())\n'),
    ("key ctrl+y", 'before = history()\n'
                   'answer = mmdm.invoke_operator("window_key", key="y", ctrl=True)["data"]\n'
                   'say(arm="key", which="ctrl+y", answer=answer, before=before, after=history())\n'),
    ("keypose row", 'mmdm.invoke_operator("new_project")\n'
                    'mmdm.invoke_operator("add_model", path=MODEL)\n'
                    'say(arm="bone", bone=select_a_bone())\n'
                    'mmdm.invoke_operator("set_frame", frame=11)\n'
                    'keys_arm("before the keypose row")\n'
                    'row("mmdm_action_keypose").trigger(None)\n'
                    'keys_arm("after the keypose row")\n'),
    ("keypose call", 'mmdm.invoke_operator("new_project")\n'
                     'mmdm.invoke_operator("add_model", path=MODEL)\n'
                     'say(arm="bone", bone=select_a_bone())\n'
                     'mmdm.invoke_operator("set_frame", frame=11)\n'
                     'mmdm.invoke_operator("keypose", frame=11)\n'
                     'keys_arm("after the keypose call")\n'),
    ("the return key", 'mmdm.invoke_operator("new_project")\n'
                       'mmdm.invoke_operator("add_model", path=MODEL)\n'
                       'say(arm="bone", bone=select_a_bone())\n'
                       'mmdm.invoke_operator("set_frame", frame=11)\n'
                       'say(arm="key", which="return", answer=mmdm.invoke_operator("window_key", key="return")["data"])\n'
                       'keys_arm("after the return key")\n'),
    ("words", "words('zh')\nwords('en')\n"),
    ("help", 'page = {}\n'
             'for name in ("usage", "about"):\n'
             '    answer = mmdm.invoke_operator("help_" + name)["data"]\n'
             '    row("mmdm_action_help_" + name).trigger(None)\n'
             '    mmdm.invoke_operator("refresh_widgets")\n'
             '    page[name] = {"payload": answer["payload"], "shown": backend.property("helpText"),\n'
             '                  "panel": backend.property("helpVisible")}\n'
             'say(arm="help", page=page)\n'),
    ("start frame", 'asked = []\n'
                    '\n'
                    'def answered(*args, **kwargs):\n'
                    '    asked.append([json.loads(json.dumps(one)) for one in args])\n'
                    '    return 37\n'
                    '\n'
                    'mmdm_dialogs.integer = answered\n'
                    'before = mmdm.invoke_operator("state")["data"]["start_frame"]\n'
                    'row("mmdm_action_edit_start_frame").trigger(None)\n'
                    'say(arm="start_frame", asked=asked, before=before,\n'
                    '    after=mmdm.invoke_operator("state")["data"]["start_frame"], status=backend.property("statusText"))\n'),
    ("start frame dismissed", 'asked = []\n'
                              '\n'
                              'def dismissed(*args, **kwargs):\n'
                              '    asked.append([json.loads(json.dumps(one)) for one in args])\n'
                              '    return None\n'
                              '\n'
                              'mmdm_dialogs.integer = dismissed\n'
                              'before = mmdm.invoke_operator("state")["data"]["start_frame"]\n'
                              'row("mmdm_action_edit_start_frame").trigger(None)\n'
                              'say(arm="start_frame_dismissed", asked=asked, before=before,\n'
                              '    after=mmdm.invoke_operator("state")["data"]["start_frame"])\n'),
)

_READING = []


def the_reading():
    if _READING:
        return _READING[0]
    environment = gui_environment()
    exe_dir = os.path.dirname(os.path.abspath(environment.exe))
    prelude = (PRELUDE.replace("__MARK__", repr(MARK)).replace("__ROWS__", repr(ROWS))
               .replace("__MENUS__", repr(MENUS)).replace("__MODEL__", repr(MODEL)))
    seen = {}
    with Port(label="t112-the-edit-and-help-rows", env={"MMDM_DATA_DIR": exe_dir}) as port:
        if port.port is None:
            raise AssertionError("the window opened no control port at all: %s" % " / ".join(port.lines[-20:]))
        for label, code in STEPS:
            request = prelude + code
            answer = run_code(port.port, request)
            if answer.get("status") != "ok":
                raise AssertionError("%s did not run: %s" % (label, json.dumps(answer)[-1400:]))
            blocks = [json.loads(line[len(MARK):]) for line in (answer.get("stdout") or "").splitlines()
                      if line.startswith(MARK)]
            if not blocks:
                raise AssertionError("%s printed no reading: %s" % (label, (answer.get("stderr") or "")[-1400:]))
            for block in blocks:
                arm = block.pop("arm")
                if arm == "words":
                    seen["words_" + block["language"]] = block
                elif arm == "history":
                    seen[block["label"]] = block
                elif arm == "keys":
                    seen[block["label"]] = block
                elif arm == "key":
                    seen["key " + block["which"]] = block
                elif arm == "step" or arm == "bone":
                    continue
                else:
                    seen[arm] = block
    _READING.append(seen)
    return seen


class TheEditAndHelpRowsTest(unittest.TestCase):

    def test_every_row_and_its_menu_are_found_by_their_object_names_in_either_language(self):
        reading = the_reading()
        for language in ("zh", "en"):
            arm = reading["words_" + language]
            self.assertEqual(arm["titles"], arm["expect_titles"],
                             "the Edit/Help titles read %r in %s, the catalog says %r"
                             % (arm["titles"], language, arm["expect_titles"]))
            for name in ROWS:
                cells = arm["rows"][name]
                self.assertIsNotNone(cells, "the window has no row named %r" % (name,))
                self.assertEqual(cells["text"], arm["expect_texts"][name],
                                 "%s reads %r in %s where the catalog says %r"
                                 % (name, cells["text"], language, arm["expect_texts"][name]))
                self.assertEqual(cells["tip"], arm["expect_tips"][name],
                                 "%s is told about with %r in %s where the catalog says %r"
                                 % (name, cells["tip"], language, arm["expect_tips"][name]))
                self.assertNotEqual(cells["text"], "action." + name[len("mmdm_action_"):],
                                    "%s came back as its own key in %s: no catalog was read" % (name, language))
                self.assertEqual(cells["shortcut"], arm["keymap"].get(name, ""),
                                 "%s shows the combination %r where the keymap gave it %r"
                                 % (name, cells["shortcut"], arm["keymap"].get(name, "")))
            self.assertNotEqual(reading["words_zh"]["rows"], reading["words_en"]["rows"],
                                "the rows read the same words in both languages")
        print("%s zh %r / en %r" % (MARK, reading["words_zh"]["titles"], reading["words_en"]["titles"]))

    def test_the_listing_carries_each_row_once_and_the_scene_lands_on_nothing(self):
        reading = the_reading()
        for language in ("zh", "en"):
            arm = reading["words_" + language]
            names = [one[0] for one in arm["listing"]]
            self.assertEqual(sorted(names), sorted(set(names)), "the listing names a row twice: %r" % (names,))
            for name in ROWS:
                listed = [one for one in arm["listing"] if one[0] == name]
                self.assertEqual(len(listed), 1, "the listing carries %r %d time(s)" % (name, len(listed)))
                self.assertEqual(listed[0][1], "mmdm_menu_help" if name.startswith("mmdm_action_help") else
                                 "mmdm_menu_edit", "the listing puts %r in the menu %r" % (name, listed[0][1]))
                self.assertEqual((listed[0][2], listed[0][3]), ("", ""),
                                 "the listing says %r lands on %r, and the scene lands on nothing"
                                 % (name, listed[0][3]))
                self.assertEqual(listed[0][4], arm["rows"][name]["text"],
                                 "the listing's words for %r are %r, the scene shows %r"
                                 % (name, listed[0][4], arm["rows"][name]["text"]))
        print("%s listing %r" % (MARK, reading["words_en"]["listing"]))

    def test_undo_and_redo_are_greyed_by_the_history_and_the_rows_move_it(self):
        reading = the_reading()
        self.assertEqual((reading["empty history"]["undo"], reading["empty history"]["redo"]), (False, False),
                         "an empty history leaves both rows on: %r" % (reading["empty history"],))
        edited = reading["after one edit"]
        self.assertEqual((edited["undo"], edited["redo"]), (True, False),
                         "one edit leaves the rows at undo=%r redo=%r" % (edited["undo"], edited["redo"]))
        undone = reading["after the undo row"]
        self.assertEqual((undone["undo"], undone["redo"]), (False, True),
                         "the undo row left the rows at undo=%r redo=%r" % (undone["undo"], undone["redo"]))
        self.assertEqual(undone["history"]["cursor"], edited["history"]["cursor"] - 1,
                         "the undo row left the history at %r, it stood at %r"
                         % (undone["history"], edited["history"]))
        redone = reading["after the redo row"]
        self.assertEqual((redone["undo"], redone["redo"]), (True, False),
                         "the redo row left the rows at undo=%r redo=%r" % (redone["undo"], redone["redo"]))
        self.assertEqual(redone["history"]["cursor"], edited["history"]["cursor"],
                         "the redo row left the history at %r, it stood at %r"
                         % (redone["history"], edited["history"]))
        print("%s history %r" % (MARK, {label: reading[label]["history"] for label in
                                       ("empty history", "after one edit", "after the undo row", "after the redo row")}))

    def test_the_combination_reaches_the_very_row_a_click_reaches(self):
        reading = the_reading()
        for which, row_name in (("ctrl+z", "mmdm_action_undo"), ("ctrl+y", "mmdm_action_redo")):
            arm = reading["key " + which]
            self.assertEqual(arm["answer"]["lands_on"], row_name,
                             "%s lands on %r, not on the row %r" % (which, arm["answer"]["lands_on"], row_name))
            self.assertTrue(arm["answer"]["accepted"], "%s was not taken by this window" % (which,))
        for which in ("ctrl+z", "the undo row"):
            arm = reading["key " + which]
            self.assertEqual(arm["after"]["cursor"], arm["before"]["cursor"] - 1,
                             "%s left the history at %r, it stood at %r"
                             % (which, arm["after"], arm["before"]))
        ctrl_y = reading["key ctrl+y"]
        self.assertEqual(ctrl_y["after"]["cursor"], ctrl_y["before"]["cursor"] + 1,
                         "ctrl+y did not put one step back: %r -> %r" % (ctrl_y["before"], ctrl_y["after"]))
        print("%s keys %r" % (MARK, {which: reading["key " + which]["answer"]["landed"]
                                     for which in ("ctrl+z", "ctrl+y")}))

    def test_the_keypose_row_writes_the_keys_the_call_writes(self):
        reading = the_reading()
        self.assertEqual(reading["before the keypose row"]["keys"],
                         {identity: [] for identity in reading["before the keypose row"]["keys"]},
                         "keys stood on the session before the row ran: %r" % (reading["before the keypose row"],))
        row_keys = reading["after the keypose row"]["keys"]
        call_keys = reading["after the keypose call"]["keys"]
        self.assertTrue([one for one in row_keys.values() if one], "the keypose row wrote no key at all")
        self.assertEqual(row_keys, call_keys,
                         "the row wrote %r where the keypose call writes %r" % (row_keys, call_keys))
        self.assertEqual(reading["after the keypose row"]["frame"], 11,
                         "the row wrote on frame %r, not on the frame the cursor stood on"
                         % (reading["after the keypose row"]["frame"],))
        self.assertEqual(reading["key return"]["answer"]["lands_on"], "mmdm_action_keypose",
                         "the Return key lands on %r" % (reading["key return"]["answer"]["lands_on"],))
        self.assertEqual(reading["after the return key"]["keys"], row_keys,
                         "the Return key wrote %r where the row writes %r"
                         % (reading["after the return key"]["keys"], row_keys))
        print("%s keypose %r" % (MARK, row_keys))

    def test_both_help_rows_show_the_text_the_call_puts_there(self):
        reading = the_reading()
        for name, page in reading["help"]["page"].items():
            self.assertTrue(page["payload"], "the %s call answered no text at all" % (name,))
            self.assertEqual(page["shown"], page["payload"],
                             "the %s row shows %r where the call put %r"
                             % (name, page["shown"][:80], page["payload"][:80]))
            self.assertTrue(page["panel"], "the %s row left the help panel closed" % (name,))
        print("%s help %r" % (MARK, {name: page["shown"][:40] for name, page in reading["help"]["page"].items()}))

    def test_the_start_frame_row_asks_the_integer_box_and_only_an_answer_writes(self):
        reading = the_reading()
        answered = reading["start_frame"]
        self.assertEqual(len(answered["asked"]), 1,
                         "the row asked for %d dialog(s), not one: %r" % (len(answered["asked"]), answered["asked"]))
        self.assertEqual(answered["asked"][0][2], answered["before"],
                         "the box opened on %r while the session's start frame was %r"
                         % (answered["asked"][0][2], answered["before"]))
        self.assertEqual((answered["asked"][0][3], answered["asked"][0][4]), (0, 2 ** 31 - 1),
                         "the box's range is %r, not 0..2**31-1" % (answered["asked"][0][3:],))
        self.assertEqual(answered["after"], 37,
                         "the answered frame 37 left the session on %r" % (answered["after"],))
        dismissed = reading["start_frame_dismissed"]
        self.assertEqual(dismissed["after"], dismissed["before"],
                         "a dismissed box moved the start frame from %r to %r"
                         % (dismissed["before"], dismissed["after"]))
        print("%s start frame %r" % (MARK, {key: answered[key] for key in ("before", "after")}))


if __name__ == "__main__":
    unittest.main(verbosity=2)
