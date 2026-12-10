#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: every reading here is one window's own key entry - the Actions its combinations land on and the
# session those presses move.
"""The keyboard reaches the very Action a click reaches: every menu-row combination found by object name, a greyed row
doing nothing on either road, the four rows that work on the key clipboard moving the session on either road, and the
one pass after the scene loads naming a target the scene never wrote."""
import json
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import operator_call_support  # noqa: E402
import tmp_root  # noqa: E402
from control_port_support import Port, run_code  # noqa: E402
from window_face_support import prelude as face_prelude  # noqa: E402
from gui_shell_support import gui_environment  # noqa: E402

TMP = tmp_root.tmp_dir("t114-the-keys-reach-the-rows")
MARK = "[T114] "
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
MOTION = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.vmd")
BONES_ROW = "mmdm_action_view_bones"
UNDO_ROW = "mmdm_action_undo"
REDO_ROW = "mmdm_action_redo"
STEP_ROW = "mmdm_action_step_forward_one"
SAVE_ROW = "mmdm_action_save_project"
COPY_ROW = "mmdm_action_copy_keys"
CUT_ROW = "mmdm_action_cut_keys"
PASTE_ROW = "mmdm_action_paste_keys"
PASTE_ROW_RELATIVELY = "mmdm_action_paste_keys_relatively"
HISTORY_ROWS = (UNDO_ROW, REDO_ROW)
#   These four work on the key clipboard: a copy moves no session value at all, and the two pastes have nothing to write
#   on a scene whose keys stand where they were copied from. They are driven by an arm of their own, which prepares the
#   scene each one needs, and the loop below keeps to the rows a bare reset already gives work to.
KEY_ROWS = (COPY_ROW, CUT_ROW, PASTE_ROW, PASTE_ROW_RELATIVELY)
PASTE_ROWS = (PASTE_ROW, PASTE_ROW_RELATIVELY)
LANDS_APART = {PASTE_ROW_RELATIVELY: 20}
#   The history rows move a stack nothing has filled yet and the save row moves a file rather than the session, so each
#   is driven by an arm of its own: this loop keeps the rows whose effect is the session itself.
OTHER_ROADS = (SAVE_ROW,)
#   The select-all row moves the time view's own key selection, which is no cell of the session this loop compares the
#   two roads on: the subject stands in the module that judges that selection.
SELECTION_ROWS = ("mmdm_action_select_all_keys",)


PRELUDE = face_prelude() + operator_call_support.prelude() + r'''
import json
import os
import sys

_scripts = os.path.join(os.path.dirname(sys.executable), "python_scripts")
if _scripts not in sys.path:
    sys.path.insert(0, _scripts)
import mmdm
from mmdm import window
from PySide6.QtCore import QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlEngine
from PySide6.QtQuick import QQuickWindow

MARK = __MARK__
MODEL = __MODEL__
MOTION = __MOTION__
PROJECT = __PROJECT__

scene = [window for window in QGuiApplication.topLevelWindows() if isinstance(window, QQuickWindow)][0]
backend = QQmlEngine.contextForObject(scene).contextProperty("backend")


def row(name):
    return scene.findChild(QObject, name)


def say(**cells):
    print(MARK + json.dumps(cells, sort_keys=True, ensure_ascii=False))


def invoke(name, **params):
    answer = call(name, **params)
    if not answer["ok"]:
        raise RuntimeError("%s answered %r" % (name, answer["error"]))
    return answer["data"]


def cells():
    return {"state": invoke("state"), "display": invoke("_display_switches"), "playback": invoke("playback")}


def select_a_bone():
    #   The keypose row writes the pose of the bone this scene has selected, so one has to be selected for it to write.
    for one in invoke("row_model")["rows"]:
        if one["kind"] == "bone":
            invoke("select_row", row=one["identity"])
            return one["identity"]
    return None


def settle():
    #   A checkable row hands the window the tick it carries, and inside one request the publish of a scope close has not
    #   run yet: this asks for that publish, then stops the playback the arm may have started.
    window.refresh_widgets()
    invoke("play_pause", playing=False)


def reset():
    window.refresh_widgets()
    #   The motion lands as far as the cursor stands, so the cursor goes to the first frame before it is read in.
    invoke("new_project")
    invoke("add_model", path=MODEL)
    invoke("set_frame", frame=0)
    invoke("open_motion", path=MOTION)
    select_a_bone()
    invoke("render_display", gizmo=True, grid=True, axes=True, overlay=False)
    invoke("set_frame", frame=20)
    #   A checkable row hands the window the tick it carries, so the cells the ticks hang on have to be published
    #   before the row is pressed or clicked: inside one request the publish of a scope close has not run yet.
    window.refresh_widgets()


def press(one):
    return window.press_key(key=one["key"], ctrl=one["ctrl"], shift=one["shift"], alt=one["alt"])


def the_menu_rows():
    return [one for one in face.data("keymap")["rows"] if one["landing"] == "menu_row"]


def a_selected_key():
    #   The four clipboard rows work on the keys the time view has selected, so one key has to stand selected before
    #   either road is driven.
    reset()
    for one in invoke("row_model")["rows"]:
        if one["kind"] == "bone" and one["key_frames"]:
            frame = one["key_frames"][0]
            invoke("_select_key", row=one["identity"], frame=frame, mode="replace")
            invoke("set_frame", frame=frame)
            return {"row": one["identity"], "frame": frame}
    return None


def a_landing_ready(apart):
    #   A paste is a no-op where the keys already stand, so the key is taken out of the motion first and the cursor is
    #   put where the paste should land: the anchor is the frame the clipboard was copied at, which is the first key's.
    chosen = a_selected_key()
    invoke("_delete_key")
    invoke("set_frame", frame=chosen["frame"] + apart)
    return chosen


def the_project_file():
    #   A row that writes a file leaves the session alone, so the file it names is what the two roads are told apart by.
    if not os.path.isfile(PROJECT):
        return None, {"there": False}
    with open(PROJECT, "rb") as handle:
        written = handle.read()
    return written, {"there": True, "bytes": len(written),
                     "cursor": 41 if b'"frame": 41' in written else None}


HISTORY_ROWS = __HISTORY__
SAVE_ROW = __SAVE__
OTHER_ROADS = __OTHER__
SELECTION_ROWS = __SELECTION__
KEY_ROWS = __KEY_ROWS__
PASTE_ROWS = __PASTE_ROWS__
LANDS_APART = __LANDS_APART__
CTRL_Z = {"key": "z", "ctrl": True, "shift": False, "alt": False}
CTRL_Y = {"key": "y", "ctrl": True, "shift": False, "alt": False}
CTRL_S = {"key": "s", "ctrl": True, "shift": False, "alt": False}
C_KEY = {"key": "c", "ctrl": False, "shift": False, "alt": False}
RIGHT = {"key": "right", "ctrl": False, "shift": False, "alt": False}
'''

REQUESTS = (
    ("the greyed rows",
     'greyed = {"undo_enabled": row(__UNDO__).property("enabled"), "before": cells()}\n'
     'answer = press(CTRL_Z)\n'
     'greyed["after_key"] = cells()\n'
     'greyed["key"] = {"lands_on": answer["lands_on"], "landed": answer["landed"]}\n'
     'row(__UNDO__).trigger(None)\n'
     'greyed["after_click"] = cells()\n'
     'say(arm="greyed", greyed=greyed)\n'),
    ("the targets",
     'k = face.data("keymap")\n'
     'actions = {}\n'
     'for target in k["menu_targets"]:\n'
     '    one = row(target["target"])\n'
     '    actions[target["target"]] = None if one is None else {\n'
     '        "text": one.property("text"), "shortcut_set": bool(one.property("shortcut")),\n'
     '        "shortcut_text": one.property("shortcutText"), "enabled": one.property("enabled")}\n'
     'say(arm="targets", targets=k["menu_targets"], rows=the_menu_rows(), actions=actions,\n'
     '    status_at_start=backend.property("statusText"))\n'),
    ("the two roads",
     'pairs = []\n'
     'skipped = []\n'
     'other_roads = []\n'
     'key_rows = []\n'
     'selection_rows = []\n'
     'for one in the_menu_rows():\n'
     '    if one["lands_on"] in HISTORY_ROWS:\n'
     '        skipped.append(one["lands_on"])\n'
     '        continue\n'
     '    if one["lands_on"] in OTHER_ROADS:\n'
     '        other_roads.append(one["lands_on"])\n'
     '        continue\n'
     '    if one["lands_on"] in SELECTION_ROWS:\n'
     '        selection_rows.append(one["lands_on"])\n'
     '        continue\n'
     '    if one["lands_on"] in KEY_ROWS:\n'
     '        key_rows.append(one["lands_on"])\n'
     '        continue\n'
     '    reset()\n'
     '    before = cells()\n'
     '    tick_before_click = row(one["lands_on"]).property("checked")\n'
     '    row(one["lands_on"]).trigger(None)\n'
     '    by_click = cells()\n'
     '    settle()\n'
     '    reset()\n'
     '    again = cells()\n'
     '    tick_before_key = row(one["lands_on"]).property("checked")\n'
     '    answer = press(one)\n'
     '    by_key = cells()\n'
     '    tick_after_key = row(one["lands_on"]).property("checked")\n'
     '    settle()\n'
     '    pairs.append({"key": one["key"], "ctrl": one["ctrl"], "shift": one["shift"],\n'
     '                  "alt": one["alt"], "lands_on": one["lands_on"],\n'
     '                  "before": before, "again": again, "by_click": by_click, "by_key": by_key,\n'
     '                  "ticks": {"before_click": tick_before_click, "before_key": tick_before_key,\n'
     '                            "after_key": tick_after_key},\n'
     '                  "answer": {"lands_on": answer["lands_on"], "landed": answer["landed"]}})\n'
     'say(arm="pairs", pairs=pairs, history_rows=skipped, other_roads=other_roads, key_rows=key_rows,\n'
     '    selection_rows=selection_rows)\n'),
    ("a row that moved",
     'mine = row(__BONES__)\n'
     'mine.setObjectName(__BONES__ + "_moved")\n'
     'target = [one for one in face.data("keymap")["menu_targets"] if one["target"] == __BONES__][0]\n'
     'before = cells()\n'
     'answer = press(C_KEY)\n'
     'after = cells()\n'
     'window.refresh_widgets()\n'
     'status = backend.property("statusText")\n'
     'said = [one["text"] for one in window.toasts() if one["kind"] == "failure"]\n'
     'invoke("set_frame", frame=20)\n'
     'other = press(RIGHT)\n'
     'moved = invoke("state")["frame"]\n'
     'mine.setObjectName(__BONES__)\n'
     'back = press(C_KEY)\n'
     'say(arm="renamed", target=target, before=before, after=after, status=status, said=said,\n'
     '    landed=answer["landed"], other_key={"lands_on": other["lands_on"], "frame": moved},\n'
     '    back={"lands_on": back["lands_on"], "display": invoke("_display_switches")})\n'),
    ("the key rows",
     'arms = []\n'
     'for name in KEY_ROWS:\n'
     '    one = [entry for entry in the_menu_rows() if entry["lands_on"] == name][0]\n'
     '    apart = LANDS_APART.get(name, 0)\n'
     '    chosen = a_landing_ready(apart) if name in PASTE_ROWS else a_selected_key()\n'
     '    before = cells()\n'
     '    row(name).trigger(None)\n'
     '    by_click = cells()\n'
     '    chosen = a_landing_ready(apart) if name in PASTE_ROWS else a_selected_key()\n'
     '    again = cells()\n'
     '    answer = press(one)\n'
     '    by_key = cells()\n'
     '    arms.append({"lands_on": name, "combination": one["combination"], "chosen": chosen, "before": before,\n'
     '                 "again": again, "by_click": by_click, "by_key": by_key,\n'
     '                 "answer": {"lands_on": answer["lands_on"], "landed": answer["landed"]}})\n'
     'say(arm="key_rows", arms=arms)\n'),
    #   The save row moves a file where every row above moves the session: a project path is set, the cursor moves past
    #   the state the file holds, and the file is taken away - so both roads are read by what stands at that path again.
    ("the save row's file",
     'def the_two_save_roads():\n'
     '    os.makedirs(os.path.dirname(PROJECT), exist_ok=True)\n'
     '    roads = {}\n'
     '    written = {}\n'
     '    for road in ("click", "key"):\n'
     '        reset()\n'
     '        invoke("save_project", path=PROJECT, encoding="text")\n'
     '        invoke("set_frame", frame=41)\n'
     '        os.remove(PROJECT)\n'
     '        if road == "click":\n'
     '            row(SAVE_ROW).trigger(None)\n'
     '        else:\n'
     '            press(CTRL_S)\n'
     '        written[road], roads[road] = the_project_file()\n'
     '    return {"roads": roads, "same": written["click"] == written["key"]}\n'
     'say(arm="save", **the_two_save_roads())\n'),
)

#   The two history rows are the only ones whose effect depends on steps that landed before the request: a step is
#   recorded when a request ends, so their arm sets the step up in one request and reads the row in the next.
SETUP = ('invoke("new_project")\n'
         'invoke("add_model", path=MODEL)\n'
         'invoke("set_frame", frame=0)\n'
         'invoke("open_motion", path=MOTION)\n'
         'invoke("set_start_frame", frame=7)\n'
         'say(arm="step")\n')

HISTORY_REQUESTS = (
    ("one step to undo", SETUP),
    ("the undo row", 'before = cells()\n'
                     'row(__UNDO__).trigger(None)\n'
                     'after = cells()\n'
                     'say(arm="history", label="undo by click", before=before, after=after)\n'),
    ("the redo row", 'before = cells()\n'
                     'row(__REDO__).trigger(None)\n'
                     'after = cells()\n'
                     'say(arm="history", label="redo by click", before=before, after=after)\n'),
    ("one step to undo again", SETUP),
    ("the ctrl+z key", 'before = cells()\n'
                       'answer = press(CTRL_Z)\n'
                       'after = cells()\n'
                       'say(arm="history", label="undo by key", before=before, after=after,\n'
                       '    answer={"lands_on": answer["lands_on"], "landed": answer["landed"]})\n'),
    ("the ctrl+y key", 'before = cells()\n'
                       'answer = press(CTRL_Y)\n'
                       'after = cells()\n'
                       'say(arm="history", label="redo by key", before=before, after=after,\n'
                       '    answer={"lands_on": answer["lands_on"], "landed": answer["landed"]})\n'),
)

_READING = []


def _readings_of(answer, label):
    if answer.get("status") != "ok":
        raise AssertionError("%s did not run: %s" % (label, json.dumps(answer)[-1400:]))
    blocks = [json.loads(line[len(MARK):]) for line in (answer.get("stdout") or "").splitlines()
              if line.startswith(MARK)]
    if not blocks:
        raise AssertionError("%s printed no reading: %s" % (label, (answer.get("stderr") or "")[-1400:]))
    return blocks


def the_reading():
    if _READING:
        return _READING[0]
    environment = gui_environment()
    exe_dir = os.path.dirname(os.path.abspath(environment.exe))
    prelude = (PRELUDE.replace("__MARK__", repr(MARK)).replace("__MODEL__", repr(MODEL))
               .replace("__MOTION__", repr(MOTION)).replace("__HISTORY__", repr(HISTORY_ROWS))
               .replace("__PROJECT__", repr(os.path.join(TMP, "the-save-row.json")))
               .replace("__SAVE__", repr(SAVE_ROW)).replace("__OTHER__", repr(OTHER_ROADS))
               .replace("__KEY_ROWS__", repr(KEY_ROWS)).replace("__PASTE_ROWS__", repr(PASTE_ROWS))
               .replace("__SELECTION__", repr(SELECTION_ROWS))
               .replace("__LANDS_APART__", repr(LANDS_APART)))
    seen = {}
    with Port(label="t114-the-keys-reach-the-rows", env={"MMDM_DATA_DIR": exe_dir}) as port:
        if port.port is None:
            raise AssertionError("the window opened no control port at all: %s" % " / ".join(port.lines[-20:]))
        for label, code in REQUESTS:
            code = code.replace("__BONES__", repr(BONES_ROW)).replace("__UNDO__", repr(UNDO_ROW))
            for block in _readings_of(run_code(port.port, prelude + code), label):
                arm = block.pop("arm")
                seen[arm] = block["greyed"] if arm == "greyed" else block
        seen["pairs_other_roads"] = seen["pairs"]["other_roads"]
        seen["pairs_key_rows"] = seen["pairs"]["key_rows"]
        seen["pairs_selection_rows"] = seen["pairs"]["selection_rows"]
        seen["pairs"] = seen["pairs"]["pairs"]
        seen["history"] = {}
        for label, code in HISTORY_REQUESTS:
            code = code.replace("__UNDO__", repr(UNDO_ROW)).replace("__REDO__", repr(REDO_ROW))
            for block in _readings_of(run_code(port.port, prelude + code), label):
                arm = block.pop("arm")
                if arm == "step":
                    continue
                seen["history"][block.pop("label")] = block
        seen["said_on_stderr"] = [line for line in port.lines
                                  if line.startswith("[FAIL]") and BONES_ROW in line]
        seen["stderr_arrived"] = port.wait_for_lines(
            lambda lines: any(line.startswith("[FAIL]") and BONES_ROW in line for line in lines))
    _READING.append(seen)
    return seen


def the_edit(reading):
    """The edit a history row moves, without the counters that say where in a longer stack it stands."""
    state = reading["state"]
    return dict((name, state[name]) for name in ("edit_identity", "max_key_frame", "start_frame", "frame"))


def comparable(reading):
    #   A running playback walks the cursor by itself, so the frame it stands on is the clock's and not the row's.
    out = json.loads(json.dumps(reading))
    if out["playback"]["playing"]:
        out["state"]["frame"] = None
        out["playback"]["frame"] = None
    return out


class TheKeysReachTheRowsTest(unittest.TestCase):

    def test_the_reading_names_every_row_the_keys_land_on_and_the_scene_holds_it(self):
        reading = the_reading()
        targets = reading["targets"]["targets"]
        landings = {one["lands_on"] for one in reading["targets"]["rows"]}
        self.assertTrue(targets, "the keymap reports no menu row at all: nothing would be judged")
        self.assertEqual({one["target"] for one in targets}, landings,
                         "the keymap's own rows land on %r while the pass looked for %r"
                         % (sorted(landings), sorted(one["target"] for one in targets)))
        self.assertEqual([one["target"] for one in targets if not one["found"]], [],
                         "these rows are pressed for and the scene writes none of them")
        combinations = {}
        for one in reading["targets"]["rows"]:
            combinations.setdefault(one["lands_on"], []).append(one["combination"])
        for one in targets:
            action = reading["targets"]["actions"][one["target"]]
            self.assertIsNotNone(action, "the window has no Action named %r" % (one["target"],))
            self.assertFalse(action["shortcut_set"],
                             "%s carries a shortcut of its own: the keymap is the one way in" % (one["target"],))
            self.assertIn(action["shortcut_text"], combinations[one["target"]],
                          "%s shows %r beside it where the keymap spells %r"
                          % (one["target"], action["shortcut_text"], combinations[one["target"]]))
        self.assertNotIn("keymap sends", reading["targets"]["status_at_start"],
                         "the pass after the scene loaded named a missing row on the status line: %r"
                         % (reading["targets"]["status_at_start"],))
        print("%s targets %r" % (MARK, [(one["combination"], one["target"]) for one in targets]))

    def test_a_greyed_row_is_the_same_nothing_on_both_roads(self):
        reading = the_reading()
        arm = reading["greyed"]
        self.assertFalse(arm["undo_enabled"], "the undo row is not greyed on a session with no history")
        self.assertEqual(arm["after_key"], arm["before"],
                         "the key of a greyed row moved the session: %r -> %r" % (arm["before"], arm["after_key"]))
        self.assertEqual(arm["after_click"], arm["before"],
                         "a click on a greyed row moved the session: %r -> %r" % (arm["before"], arm["after_click"]))
        self.assertEqual(arm["key"]["landed"], "", "the key of a greyed row ran %r" % (arm["key"]["landed"],))
        print("%s greyed %r" % (MARK, arm["key"]))

    def test_every_combination_reaches_the_very_row_a_click_reaches(self):
        reading = the_reading()
        self.assertTrue(reading["pairs"], "no combination was pressed")
        for arm in reading["pairs"]:
            self.assertEqual(arm["answer"]["lands_on"], arm["lands_on"],
                             "the key %r lands on %r where the keymap sends it to %r"
                             % (arm["key"], arm["answer"]["lands_on"], arm["lands_on"]))
            self.assertEqual(arm["again"], arm["before"],
                             "the session did not come back to the same start: %r -> %r"
                             % (arm["before"], arm["again"]))
            click, key = comparable(arm["by_click"]), comparable(arm["by_key"])
            self.assertNotEqual(click, comparable(arm["before"]),
                                "a click on %r moved nothing, so the two roads cannot be told apart"
                                % (arm["lands_on"],))
            self.assertEqual(key, click,
                             "the key %r left the session at %r where a click on %r left it at %r (ticks %r)"
                             % (arm["key"], key, arm["lands_on"], click, arm.get("ticks")))
        self.assertEqual(reading["pairs_other_roads"], [SAVE_ROW],
                         "the rows whose effect is not the session were %r: only the save row is one of them"
                         % (reading["pairs_other_roads"],))
        self.assertEqual(reading["pairs_selection_rows"], list(SELECTION_ROWS),
                         "the rows whose effect is the time view's selection were %r"
                         % (reading["pairs_selection_rows"],))
        print("%s pairs %r" % (MARK, [(one["key"], one["lands_on"]) for one in reading["pairs"]]))

    def test_the_four_clipboard_rows_move_the_session_on_both_roads(self):
        reading = the_reading()
        self.assertEqual(reading["pairs_key_rows"], list(KEY_ROWS),
                         "the keymap no longer sends the clipboard combinations to these four rows: %r"
                         % (reading["pairs_key_rows"],))
        arms = reading["key_rows"]["arms"]
        self.assertEqual([one["lands_on"] for one in arms], list(KEY_ROWS),
                         "the arm drove %r" % ([one["lands_on"] for one in arms],))
        for arm in arms:
            self.assertEqual(arm["answer"]["lands_on"], arm["lands_on"],
                             "the key %r lands on %r where the keymap sends it to %r"
                             % (arm["combination"], arm["answer"]["lands_on"], arm["lands_on"]))
            self.assertEqual(arm["again"], arm["before"],
                             "the session did not come back to the same start on %r: %r -> %r"
                             % (arm["lands_on"], arm["before"], arm["again"]))
            self.assertEqual(comparable(arm["by_key"]), comparable(arm["by_click"]),
                             "the key %r left the session at %r where a click on %r left it at %r"
                             % (arm["combination"], arm["by_key"], arm["lands_on"], arm["by_click"]))
            moved = comparable(arm["by_click"]) != comparable(arm["before"])
            if arm["lands_on"] == COPY_ROW:
                self.assertFalse(moved,
                                 "a click on %r wrote a session value: %r -> %r"
                                 % (COPY_ROW, arm["before"], arm["by_click"]))
            else:
                self.assertTrue(moved,
                                "a click on %r wrote nothing, so the two roads cannot be told apart: %r"
                                % (arm["lands_on"], arm["chosen"]))
        print("%s key rows %r" % (MARK, [(one["combination"], one["lands_on"]) for one in arms]))

    def test_the_save_row_writes_the_same_file_on_both_roads(self):
        reading = the_reading()
        roads = reading["save"]["roads"]
        click, key = roads["click"], roads["key"]
        self.assertTrue(click["there"],
                        "a click on %r left no file where the key's own row writes one" % (SAVE_ROW,))
        self.assertTrue(key["there"],
                        "the key Ctrl+S left no file where a click on %r writes one" % (SAVE_ROW,))
        self.assertTrue(reading["save"]["same"],
                        "the key Ctrl+S wrote %r where a click on %r wrote %r" % (key, SAVE_ROW, click))
        self.assertEqual(click["cursor"], 41,
                         "the file a click on %r wrote holds no cursor at the frame the session stands on: %r"
                         % (SAVE_ROW, click))
        print("%s save %r" % (MARK, roads))

    def test_the_two_history_rows_are_the_same_row_on_both_roads(self):
        reading = the_reading()
        history = reading["history"]
        self.assertEqual(sorted(history), ["redo by click", "redo by key", "undo by click", "undo by key"],
                         "the history rows were not driven on both roads: %r" % (sorted(history),))
        for row_name, action in ((UNDO_ROW, "undo"), (REDO_ROW, "redo")):
            click, key = history[action + " by click"], history[action + " by key"]
            self.assertEqual(key["answer"]["lands_on"], row_name,
                             "the %s key lands on %r" % (action, key["answer"]["lands_on"]))
            self.assertNotEqual(the_edit(click["after"]), the_edit(click["before"]),
                                "the %s row moved nothing, so the two roads cannot be told apart" % (action,))
            self.assertEqual(the_edit(key["after"]), the_edit(click["after"]),
                             "the %s key left the edit at %r where the row left it at %r"
                             % (action, the_edit(key["after"]), the_edit(click["after"])))
        print("%s history %r" % (MARK, history))

    def test_a_row_that_moved_is_named_and_every_other_key_still_works(self):
        reading = the_reading()
        arm = reading["renamed"]
        self.assertFalse(arm["target"]["found"],
                         "the reading still finds %r after the row was renamed" % (arm["target"]["target"],))
        self.assertEqual(arm["after"], arm["before"],
                         "the key of a row that moved moved the session: %r -> %r" % (arm["before"], arm["after"]))
        self.assertEqual(arm["landed"], "", "the key of a row that moved ran %r" % (arm["landed"],))
        self.assertTrue([one for one in arm["said"] if BONES_ROW in one],
                        "no failure row names the row that moved: %r" % (arm["said"],))
        self.assertNotIn(BONES_ROW, arm["status"],
                         "the status line names the row that moved: %r" % (arm["status"],))
        self.assertTrue(reading["stderr_arrived"],
                        "the row that moved was said in a row and nowhere on stderr: %r"
                        % (reading["said_on_stderr"],))
        self.assertEqual(arm["other_key"]["lands_on"], STEP_ROW,
                         "another key landed on %r" % (arm["other_key"]["lands_on"],))
        self.assertEqual(arm["other_key"]["frame"], 21,
                         "another key did not work beside the row that moved: the cursor is at %r"
                         % (arm["other_key"]["frame"],))
        self.assertEqual(arm["back"]["lands_on"], BONES_ROW,
                         "the row put back is not reached by its key: %r" % (arm["back"],))
        self.assertNotEqual(arm["back"]["display"]["overlay"], arm["after"]["display"]["overlay"],
                            "the key of the row put back moved nothing")
        print("%s renamed %r / %r" % (MARK, arm["said"], reading["said_on_stderr"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
