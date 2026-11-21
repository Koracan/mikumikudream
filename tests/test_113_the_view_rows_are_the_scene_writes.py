#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: every reading here is one window's own View menu - the rows, the cells their ticks follow and the
# session those clicks move.
"""The View menu is the scene's own rows: every row found by object name, the checkable ones ticking the cell they
hold and handing the new state to the window's method, the steps moving the cursor and the pass filling their words."""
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

TMP = tmp_root.tmp_dir("t113-the-view-rows")
MARK = "[T113] "
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
MOTION = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.vmd")
MENU = "mmdm_menu_view"
ROWS = ("mmdm_action_view_viewport", "mmdm_action_view_timeline", "mmdm_action_view_structure",
        "mmdm_action_view_properties", "mmdm_action_view_attach", "mmdm_action_view_physics",
        "mmdm_action_view_preview_export", "mmdm_action_view_preview_real_time", "mmdm_action_view_gizmo",
        "mmdm_action_view_grid", "mmdm_action_view_axes", "mmdm_action_view_reset_physics",
        "mmdm_action_play_pause", "mmdm_action_view_bones", "mmdm_action_step_back_one",
        "mmdm_action_step_forward_one", "mmdm_action_step_back_ten", "mmdm_action_step_forward_ten",
        "mmdm_action_view_console")
PANELS = {"mmdm_action_view_viewport": ("viewport", "mmdm_viewport"),
          "mmdm_action_view_timeline": ("timeline", "mmdm_time_view"),
          "mmdm_action_view_structure": ("structure", "mmdm_dock_structure"),
          "mmdm_action_view_properties": ("properties", "mmdm_dock_properties"),
          "mmdm_action_view_console": ("console", "mmdm_dock_console")}
STEPS = {"mmdm_action_step_back_one": -1, "mmdm_action_step_forward_one": 1,
         "mmdm_action_step_back_ten": -10, "mmdm_action_step_forward_ten": 10}
TICKS = tuple(PANELS) + ("mmdm_action_view_attach", "mmdm_action_view_physics", "mmdm_action_view_preview_export",
                         "mmdm_action_view_preview_real_time", "mmdm_action_view_gizmo", "mmdm_action_view_grid",
                         "mmdm_action_view_axes", "mmdm_action_view_bones", "mmdm_action_play_pause")

PRELUDE = r'''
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
MENU = __MENU__
PANELS = __PANELS__
TICKS = __TICKS__
MODEL = __MODEL__
MOTION = __MOTION__

scene = [window for window in QGuiApplication.topLevelWindows() if isinstance(window, QQuickWindow)][0]
backend = QQmlEngine.contextForObject(scene).contextProperty("backend")


def row(name):
    return scene.findChild(QObject, name)


def say(**cells):
    print(MARK + json.dumps(cells, sort_keys=True, ensure_ascii=False))


def tick(name):
    return row(name).property("checked")


def ticks():
    return dict((name, tick(name)) for name in TICKS)


def state():
    return mmdm.invoke_operator("state")["data"]


def playing():
    return mmdm.invoke_operator("playback")["data"]["playing"]


def roster():
    return dict((one["name"], one["visible"]) for one in mmdm.invoke_operator("widgets")["data"]["roster"])


def panel_cells():
    visible = roster()
    return dict((panel, visible.get(item)) for panel, item in PANELS.values())


def display(gizmo):
    #   The four display cells as they stand after a call that names one of them: naming the value that switch already
    #   carries is the call that changes nothing.
    answer = mmdm.invoke_operator("render_display", gizmo=gizmo)["data"]
    return dict((name, answer[name]) for name in ("gizmo", "grid", "axes", "overlay"))


def the_rows():
    out = {}
    for name in ROWS:
        found = row(name)
        out[name] = None if found is None else {
            "text": found.property("text"), "tip": found.property("toolTip"),
            "shortcut": found.property("shortcutText"), "checkable": found.property("checkable"),
            "checked": found.property("checked")}
    return out


def the_keymap():
    out = {}
    for one in mmdm.invoke_operator("keymap")["data"]["rows"]:
        if one["landing"] == "menu_row" and one["lands_on"] not in out:
            out[one["lands_on"]] = one["combination"]
    return out


def words(language):
    mmdm.invoke_operator("set_language", language=language)
    os.reload_environ()
    say(arm="words", language=language,
        title=scene.findChild(QObject, MENU).property("title"),
        expect_title=mmdm_i18n.tr("menu.view"),
        rows=the_rows(),
        expect_texts=dict((name, mmdm_i18n.tr("action." + name[len("mmdm_action_"):])) for name in ROWS),
        expect_tips=dict((name, mmdm_i18n.tr("action_tip." + name[len("mmdm_action_"):])) for name in ROWS),
        keymap=the_keymap(),
        listing=[(one["name"], one["menu"], one["landing"], one["command"], one["label"])
                 for one in mmdm.invoke_operator("capability_table")["data"]["menu"] if one["menu"] == MENU])
'''

REQUESTS = (
    ("setup", 'mmdm.invoke_operator("new_project")\n'
              'mmdm.invoke_operator("add_model", path=MODEL)\n'
              'mmdm.invoke_operator("open_motion", path=MOTION)\n'
              'mmdm.invoke_operator("set_frame", frame=20)\n'
              'say(arm="step")\n'),
    ("words", "words('zh')\nwords('en')\n"),
    ("panel clicks", 'before = ticks()\n'
                     'for name in PANELS:\n'
                     '    row(name).trigger(None)\n'
                     'say(arm="clicks", label="the panel rows", before=before, after=ticks())\n'),
    ("after the panel clicks", 'say(arm="panels", label="the panel clicks", cells=panel_cells(), ticks=ticks())\n'),
    ("panels through the operator", 'mmdm.invoke_operator("switch_panel", panel="timeline", on=True)\n'
                                    'mmdm.invoke_operator("switch_panel", panel="structure", on=True)\n'
                                    'say(arm="step")\n'),
    ("after the operator", 'say(arm="panels", label="the panels moved", cells=panel_cells(), ticks=ticks())\n'),
    ("display clicks", 'before = ticks()\n'
                       'for name in ("mmdm_action_view_gizmo", "mmdm_action_view_grid", "mmdm_action_view_axes",\n'
                       '             "mmdm_action_view_bones"):\n'
                       '    row(name).trigger(None)\n'
                       'say(arm="clicks", label="the display rows", before=before, after=ticks())\n'),
    ("after the display clicks", 'say(arm="display", label="the display clicks", cells=display(False), ticks=ticks())\n'),
    ("display through the operator", 'mmdm.invoke_operator("render_display", grid=True, axes=True)\nsay(arm="step")\n'),
    ("after that operator", 'say(arm="display", label="the display moved", cells=display(False), ticks=ticks())\n'),
    ("physics click", 'before = ticks()\n'
                      'row("mmdm_action_view_physics").trigger(None)\n'
                      'say(arm="clicks", label="the physics row", before=before, after=ticks())\n'),
    ("after the physics click", 'say(arm="physics", label="after the physics row", on=state()["physics"],\n'
                                '    tick=tick("mmdm_action_view_physics"))\n'),
    ("physics through the operator", 'mmdm.invoke_operator("switch_physics", on=True)\nsay(arm="step")\n'),
    ("after the physics operator", 'say(arm="physics", label="the physics moved", on=state()["physics"],\n'
                                   '    tick=tick("mmdm_action_view_physics"))\n'),
    ("attach click", 'before = ticks()\n'
                     'row("mmdm_action_view_attach").trigger(None)\n'
                     'say(arm="clicks", label="the attach row", before=before, after=ticks())\n'),
    ("after the attach click", 'say(arm="attach", label="after the attach row", attached=state()["view_attached"],\n'
                               '    tick=tick("mmdm_action_view_attach"))\n'),
    ("attach through the operator", 'mmdm.invoke_operator("attach_view", attached=False)\nsay(arm="step")\n'),
    ("after the attach operator", 'say(arm="attach", label="the attach moved", attached=state()["view_attached"],\n'
                                  '    tick=tick("mmdm_action_view_attach"))\n'),
    ("playing click", 'before = ticks()\n'
                      'row("mmdm_action_play_pause").trigger(None)\n'
                      'say(arm="clicks", label="the play row", before=before,\n'
                      '    after={"tick": tick("mmdm_action_play_pause")}, playing=playing())\n'),
    ("after the play row", 'say(arm="playing", label="after the play row", playing=playing(),\n'
                           '    tick=tick("mmdm_action_play_pause"))\n'),
    ("the play row stops it", 'mmdm.invoke_operator("play_pause", playing=False)\nsay(arm="step")\n'),
    ("the play stopped", 'say(arm="playing", label="the play stopped", playing=playing(),\n'
                         '    tick=tick("mmdm_action_play_pause"))\n'),
    ("playing through the operator", 'mmdm.invoke_operator("play_pause", playing=True)\n'
                                     'say(arm="playing", label="the operator alone", playing=playing(),\n'
                                     '    tick=tick("mmdm_action_play_pause"))\n'),
    ("the play moved", 'say(arm="playing", label="the play moved", playing=playing(),\n'
                       '    tick=tick("mmdm_action_play_pause"))\n'
                       'mmdm.invoke_operator("play_pause", playing=False)\n'),
    ("preview: the chosen row again", 'before = ticks()\n'
                                      'row("mmdm_action_view_preview_export").trigger(None)\n'
                                      'say(arm="preview", label="the export row when it was already chosen",\n'
                                      '    preview=state()["preview"], before=before, ticks=ticks())\n'),
    ("preview: the other row", 'row("mmdm_action_view_preview_real_time").trigger(None)\n'
                               'say(arm="preview", label="the real-time row", preview=state()["preview"], ticks=ticks())\n'),
    ("preview after the other row", 'say(arm="preview", label="after the real-time row", preview=state()["preview"],\n'
                                    '    ticks=ticks())\n'),
    ("preview: the chosen row again once more", 'row("mmdm_action_view_preview_real_time").trigger(None)\n'
                                                'say(arm="preview", label="the real-time row when it was already chosen",\n'
                                                '    preview=state()["preview"], ticks=ticks())\n'),
    ("preview through the operator", 'mmdm.invoke_operator("set_preview", name="export")\nsay(arm="step")\n'),
    ("preview after the operator", 'say(arm="preview", label="the preview moved", preview=state()["preview"],\n'
                                   '    ticks=ticks())\n'),
    ("steps", 'mmdm.invoke_operator("set_frame", frame=20)\n'
              'out = {}\n'
              'for name in %r:\n'
              '    before = state()["frame"]\n'
              '    row(name).trigger(None)\n'
              '    out[name] = [before, state()["frame"]]\n'
              'mmdm.invoke_operator("set_frame", frame=0)\n'
              'before = state()["frame"]\n'
              'row("mmdm_action_step_back_one").trigger(None)\n'
              'out["the first frame"] = [before, state()["frame"]]\n'
              'say(arm="steps", frames=out, start=state()["start_frame"], max=state()["max_key_frame"])\n' % (
                  tuple(STEPS),)),
    ("reset physics", 'row("mmdm_action_view_reset_physics").trigger(None)\n'
                      'mmdm.invoke_operator("refresh_widgets")\n'
                      'say(arm="reset", status=backend.property("statusText"), preview=state()["preview"])\n'),
    ("keys", 'mmdm.invoke_operator("set_frame", frame=20)\n'
             'out = {}\n'
             'for name, key in (("mmdm_action_step_back_one", "left"), ("mmdm_action_step_forward_one", "right"),\n'
             '                  ("mmdm_action_step_back_ten", "pageup"), ("mmdm_action_step_forward_ten", "pagedown")):\n'
             '    mmdm.invoke_operator("set_frame", frame=20)\n'
             '    before = state()["frame"]\n'
             '    answer = mmdm.invoke_operator("window_key", key=key)["data"]\n'
             '    out[name] = {"lands_on": answer["lands_on"], "before": before, "after": state()["frame"]}\n'
             'answer = mmdm.invoke_operator("window_key", key="p", ctrl=True)["data"]\n'
             'out["mmdm_action_play_pause"] = {"lands_on": answer["lands_on"], "playing": playing()}\n'
             'mmdm.invoke_operator("play_pause", playing=False)\n'
             'before = display(False)\n'
             'answer = mmdm.invoke_operator("window_key", key="c")["data"]\n'
             'out["mmdm_action_view_bones"] = {"lands_on": answer["lands_on"],\n'
             '                                 "before": before, "after": display(False)}\n'
             'say(arm="keys", keys=out)\n'),
)

_READING = []


def the_reading():
    if _READING:
        return _READING[0]
    environment = gui_environment()
    exe_dir = os.path.dirname(os.path.abspath(environment.exe))
    prelude = (PRELUDE.replace("__MARK__", repr(MARK)).replace("__ROWS__", repr(ROWS))
               .replace("__MENU__", repr(MENU)).replace("__PANELS__", repr(PANELS))
               .replace("__TICKS__", repr(TICKS)).replace("__MODEL__", repr(MODEL))
               .replace("__MOTION__", repr(MOTION)))
    seen = {"clicks": {}}
    with Port(label="t113-the-view-rows", env={"MMDM_DATA_DIR": exe_dir}) as port:
        if port.port is None:
            raise AssertionError("the window opened no control port at all: %s" % " / ".join(port.lines[-20:]))
        for label, code in REQUESTS:
            answer = run_code(port.port, prelude + code)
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
                elif arm == "clicks":
                    seen["clicks"][block["label"]] = block
                elif arm == "step":
                    continue
                elif arm in ("panels", "display", "physics", "attach", "playing", "preview"):
                    seen[block["label"]] = block
                else:
                    seen[arm] = block
    _READING.append(seen)
    return seen


class TheViewRowsTest(unittest.TestCase):

    def test_every_row_and_the_menu_are_found_by_their_object_names_in_either_language(self):
        reading = the_reading()
        for language in ("zh", "en"):
            arm = reading["words_" + language]
            self.assertEqual(arm["title"], arm["expect_title"],
                             "the View title reads %r in %s where the catalog says %r"
                             % (arm["title"], language, arm["expect_title"]))
            for name in ROWS:
                cells = arm["rows"][name]
                self.assertIsNotNone(cells, "the window has no row named %r" % (name,))
                self.assertEqual(cells["text"], arm["expect_texts"][name],
                                 "%s reads %r in %s where the catalog says %r"
                                 % (name, cells["text"], language, arm["expect_texts"][name]))
                self.assertEqual(cells["tip"], arm["expect_tips"][name],
                                 "%s is told about with %r in %s where the catalog says %r"
                                 % (name, cells["tip"], language, arm["expect_tips"][name]))
                self.assertEqual(cells["shortcut"], arm["keymap"].get(name, ""),
                                 "%s shows the combination %r where the keymap gave it %r"
                                 % (name, cells["shortcut"], arm["keymap"].get(name, "")))
            self.assertNotEqual(reading["words_zh"]["rows"], reading["words_en"]["rows"],
                                "the rows read the same words in both languages")
        print("%s zh %r / en %r" % (MARK, {name: reading["words_zh"]["rows"][name]["text"] for name in ROWS},
                                    {name: reading["words_en"]["rows"][name]["text"] for name in ROWS}))

    def test_the_listing_carries_every_row_once_and_the_scene_lands_on_nothing(self):
        reading = the_reading()
        for language in ("zh", "en"):
            arm = reading["words_" + language]
            names = [one[0] for one in arm["listing"]]
            self.assertEqual(sorted(names), sorted(set(names)), "the listing names a row twice: %r" % (names,))
            self.assertEqual(sorted(names), sorted(ROWS),
                             "the listing names %r, the View menu holds %r" % (sorted(names), sorted(ROWS)))
            for name, menu, landing, command, label in arm["listing"]:
                self.assertEqual(menu, MENU, "the listing puts %r in the menu %r" % (name, menu))
                self.assertEqual((landing, command), ("", ""),
                                 "the listing says %r lands on %r, and the scene lands on nothing" % (name, command))
                self.assertEqual(label, arm["rows"][name]["text"],
                                 "the listing's words for %r are %r, the scene shows %r"
                                 % (name, label, arm["rows"][name]["text"]))
        print("%s listing %r" % (MARK, [(one[0], one[4]) for one in reading["words_en"]["listing"]]))

    def test_the_checkable_rows_hold_a_tick_and_the_others_do_not(self):
        reading = the_reading()
        for language in ("zh", "en"):
            arm = reading["words_" + language]
            for name in ROWS:
                self.assertEqual(arm["rows"][name]["checkable"], name in TICKS,
                                 "%s is checkable=%r while the rows that hold a cell are the other set"
                                 % (name, arm["rows"][name]["checkable"]))

    def test_each_panel_row_ticks_what_the_session_shows_both_ways(self):
        reading = the_reading()
        clicked = reading["clicks"]["the panel rows"]
        for name in PANELS:
            self.assertNotEqual(clicked["after"][name], clicked["before"][name],
                                "clicking %r did not move its tick" % (name,))
        after = reading["the panel clicks"]
        for name, (panel, _item) in PANELS.items():
            self.assertEqual(after["ticks"][name], after["cells"][panel],
                             "%s shows %r while the %s panel is %r"
                             % (name, after["ticks"][name], panel, after["cells"][panel]))
        later = reading["the panels moved"]
        self.assertTrue(later["cells"]["timeline"] and later["cells"]["structure"],
                        "the operator did not put the two panels back: %r" % (later["cells"],))
        for name, (panel, _item) in PANELS.items():
            self.assertEqual(later["ticks"][name], later["cells"][panel],
                             "%s shows %r while the %s panel is %r after the session moved"
                             % (name, later["ticks"][name], panel, later["cells"][panel]))
        print("%s panels %r" % (MARK, later))

    def test_each_display_row_ticks_the_picture_both_ways(self):
        reading = the_reading()
        clicked = reading["clicks"]["the display rows"]
        for name in ("mmdm_action_view_gizmo", "mmdm_action_view_grid", "mmdm_action_view_axes",
                     "mmdm_action_view_bones"):
            self.assertNotEqual(clicked["after"][name], clicked["before"][name],
                                "clicking %r did not move its tick" % (name,))
        after = reading["the display clicks"]
        self.assertEqual(after["ticks"]["mmdm_action_view_gizmo"], after["cells"]["gizmo"])
        self.assertEqual(after["ticks"]["mmdm_action_view_grid"], after["cells"]["grid"])
        self.assertEqual(after["ticks"]["mmdm_action_view_axes"], after["cells"]["axes"])
        self.assertEqual(after["ticks"]["mmdm_action_view_bones"], after["cells"]["overlay"],
                         "the overlay row shows %r while the overlay switch is %r"
                         % (after["ticks"]["mmdm_action_view_bones"], after["cells"]["overlay"]))
        later = reading["the display moved"]
        self.assertEqual((later["cells"]["grid"], later["cells"]["axes"]), (True, True),
                         "the operator did not switch the two back on: %r" % (later["cells"],))
        self.assertEqual(later["ticks"]["mmdm_action_view_grid"], True)
        self.assertEqual(later["ticks"]["mmdm_action_view_axes"], True)
        print("%s display %r" % (MARK, later))

    def test_the_physics_attach_and_playback_rows_follow_their_cells(self):
        reading = the_reading()
        self.assertNotEqual(reading["clicks"]["the physics row"]["after"]["mmdm_action_view_physics"],
                            reading["clicks"]["the physics row"]["before"]["mmdm_action_view_physics"])
        click = reading["after the physics row"]
        self.assertEqual(click["on"], click["tick"],
                         "the physics row shows %r while the session is %r" % (click["tick"], click["on"]))
        later = reading["the physics moved"]
        self.assertEqual(later["on"], later["tick"],
                         "the physics row shows %r while the session is %r after the operator"
                         % (later["tick"], later["on"]))
        self.assertTrue(reading["clicks"]["the attach row"]["after"]["mmdm_action_view_attach"])
        attach = reading["after the attach row"]
        self.assertEqual(attach["attached"], attach["tick"])
        later = reading["the attach moved"]
        self.assertEqual(later["attached"], later["tick"])
        played = reading["clicks"]["the play row"]
        self.assertTrue(played["playing"], "the play row did not start the playback")
        self.assertTrue(played["after"]["tick"], "the play row did not tick itself")
        running = reading["after the play row"]
        self.assertTrue(running["playing"], "the playback stopped by itself")
        self.assertEqual(running["tick"], running["playing"],
                         "the play row shows %r while the playback is %r"
                         % (running["tick"], running["playing"]))
        stopped = reading["the play stopped"]
        self.assertFalse(stopped["playing"])
        self.assertEqual(stopped["tick"], stopped["playing"],
                         "the play row shows %r while the playback is %r after the operator stopped it"
                         % (stopped["tick"], stopped["playing"]))
        alone = reading["the operator alone"]
        self.assertTrue(alone["playing"])
        self.assertFalse(alone["tick"], "the tick moved before the window published the cell")
        after = reading["the play moved"]
        self.assertEqual(after["playing"], after["tick"],
                         "the play row shows %r while the playback is %r after the operator"
                         % (after["tick"], after["playing"]))
        print("%s physics %r attach %r playing %r" % (MARK, click, attach, after))

    def test_the_two_preview_rows_are_one_choice(self):
        reading = the_reading()
        chosen = reading["the export row when it was already chosen"]
        self.assertEqual(chosen["preview"], "export")
        self.assertTrue(chosen["ticks"]["mmdm_action_view_preview_export"],
                        "clicking the export row while it was chosen unticked it: %r" % (chosen["ticks"],))
        switched = reading["the real-time row"]
        self.assertEqual(switched["preview"], "real-time", "the real-time row did not switch the preview")
        self.assertTrue(switched["ticks"]["mmdm_action_view_preview_real_time"])
        self.assertFalse(switched["ticks"]["mmdm_action_view_preview_export"],
                         "both preview rows are ticked at once: %r" % (switched["ticks"],))
        settled = reading["after the real-time row"]
        self.assertTrue(settled["ticks"]["mmdm_action_view_preview_real_time"])
        self.assertFalse(settled["ticks"]["mmdm_action_view_preview_export"])
        again = reading["the real-time row when it was already chosen"]
        self.assertEqual(again["preview"], "real-time")
        self.assertTrue(again["ticks"]["mmdm_action_view_preview_real_time"],
                        "clicking the chosen real-time row unticked it: %r" % (again["ticks"],))
        later = reading["the preview moved"]
        self.assertEqual(later["preview"], "export")
        self.assertTrue(later["ticks"]["mmdm_action_view_preview_export"])
        self.assertFalse(later["ticks"]["mmdm_action_view_preview_real_time"],
                         "the export row's tick did not follow the session: %r" % (later["ticks"],))
        print("%s preview %r -> %r -> %r" % (MARK, chosen["preview"], switched["preview"], later["preview"]))

    def test_the_four_step_rows_move_the_cursor_by_their_own_number(self):
        reading = the_reading()
        frames = reading["steps"]["frames"]
        self.assertGreater(reading["steps"]["max"], 20,
                           "the motion this criterion loads is too short to step in: %r" % (reading["steps"],))
        for name, step in STEPS.items():
            before, after = frames[name]
            self.assertEqual(after, before + step,
                             "%s moved the cursor from %r to %r, not by %d" % (name, before, after, step))
        first = frames["the first frame"]
        self.assertEqual(first, [0, 0], "a step back from the first frame left it at %r" % (first,))
        print("%s steps %r" % (MARK, {name: frames[name] for name in STEPS}))

    def test_the_reset_row_lands_on_the_operator_it_names(self):
        reading = the_reading()
        self.assertEqual(reading["reset"]["preview"], "export",
                         "this reading expected the export preview, where reset_physics refuses: %r" % (reading["reset"],))
        self.assertIn("reset_physics", reading["reset"]["status"],
                      "the reset row said %r, so it did not reach reset_physics" % (reading["reset"]["status"],))
        print("%s reset: %r" % (MARK, reading["reset"]["status"][:120]))

    def test_every_combination_reaches_the_very_row_a_click_reaches(self):
        reading = the_reading()
        keys = reading["keys"]["keys"]
        clicked = reading["steps"]["frames"]
        for name, step in STEPS.items():
            arm = keys[name]
            self.assertEqual(arm["lands_on"], name, "the key for %r lands on %r" % (name, arm["lands_on"]))
            self.assertEqual(arm["after"], arm["before"] + step,
                             "the key for %r moved the cursor from %r to %r, not by %d"
                             % (name, arm["before"], arm["after"], step))
            before, after = clicked[name]
            self.assertEqual(after - before, arm["after"] - arm["before"],
                             "the key for %r moves the cursor by %r where a click on it moves it by %r"
                             % (name, arm["after"] - arm["before"], after - before))
        play = keys["mmdm_action_play_pause"]
        self.assertEqual(play["lands_on"], "mmdm_action_play_pause")
        self.assertTrue(play["playing"], "ctrl+P did not start the playback")
        bones = keys["mmdm_action_view_bones"]
        self.assertEqual(bones["lands_on"], "mmdm_action_view_bones")
        self.assertNotEqual(bones["after"]["overlay"], bones["before"]["overlay"],
                            "the c key did not move the overlay switch")
        print("%s keys %r" % (MARK, keys))


if __name__ == "__main__":
    unittest.main(verbosity=2)
