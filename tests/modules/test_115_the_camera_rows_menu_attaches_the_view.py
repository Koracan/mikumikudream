#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: every reading here is one window's own structure view and the menu its camera row opens.
"""The camera row's context menu holds the attach row the scene writes: its label comes from the catalog in either
language, choosing it turns the view's own cell, the View menu's row ticks the same cell, and no other row carries it."""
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

TMP = tmp_root.tmp_dir("t115-the-camera-rows-menu")
MARK = "[T115] "
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
CAMERA = "camera:0"
ATTACH = "mmdm_action_view_attach"
DELETE_MODEL = "delete_model"

PRELUDE = face_prelude() + operator_call_support.prelude() + r'''
import json
import os
import sys

_scripts = os.path.join(os.path.dirname(sys.executable), "python_scripts")
if _scripts not in sys.path:
    sys.path.insert(0, _scripts)
import mmdm
from mmdm import window
from mmdm import i18n
from PySide6.QtCore import QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlEngine
from PySide6.QtQuick import QQuickWindow

MARK = __MARK__
MODEL = __MODEL__
CAMERA = __CAMERA__
ATTACH = __ATTACH__

scene = [window for window in QGuiApplication.topLevelWindows() if isinstance(window, QQuickWindow)][0]
backend = QQmlEngine.contextForObject(scene).contextProperty("backend")


def say(**cells):
    print(MARK + json.dumps(cells, sort_keys=True, ensure_ascii=False))


def invoke(operator, **params):
    return call(operator, **params)


def state():
    return invoke("state")["data"]


def row(name):
    return scene.findChild(QObject, name)


def the_menu(row_identity, item=None):
    if item is None:
        return face.data("structure_menu", row=row_identity)
    return face.data("structure_menu", row=row_identity, item=item)


def a_bone_row():
    for one in invoke("row_model")["data"]["rows"]:
        if one["kind"] == "bone":
            return one["identity"]
    return None


def words(language):
    face.data("set_language", language=language)
    os.reload_environ()
    return {"language": language,
            "expect_label": i18n.tr("action.view_attach"),
            "expect_tip": "action_tip.view_attach"}
'''

REQUESTS = (
    ("setup", 'invoke("new_project")\n'
              'invoke("add_model", path=MODEL)\n'
              'window.refresh_widgets()\n'
              'say(arm="setup", attached=state()["view_attached"], depth=state()["undo_depth"],\n'
              '    tick=row(ATTACH).property("checked"))\n'),
    ("the camera row's menu in zh", 'zh = words("zh")\n'
                                    'say(arm="menu", language="zh", expect=zh["expect_label"], menu=the_menu(CAMERA))\n'),
    ("choosing it", 'before = {"attached": state()["view_attached"], "depth": state()["undo_depth"]}\n'
                    'menu = the_menu(CAMERA, 0)\n'
                    'say(arm="chosen", language="zh", menu=menu, before=before,\n'
                    '    after={"attached": state()["view_attached"], "depth": state()["undo_depth"]})\n'),
    ("the row after it", 'say(arm="after", attached=state()["view_attached"], depth=state()["undo_depth"],\n'
                         '    tick=row(ATTACH).property("checked"))\n'),
    ("choosing it again", 'before = {"attached": state()["view_attached"], "depth": state()["undo_depth"]}\n'
                          'menu = the_menu(CAMERA, 0)\n'
                          'say(arm="again", menu=menu, before=before,\n'
                          '    after={"attached": state()["view_attached"], "depth": state()["undo_depth"]})\n'),
    ("the camera row's menu in en", 'en = words("en")\n'
                                    'say(arm="menu", language="en", expect=en["expect_label"], menu=the_menu(CAMERA))\n'),
    ("the other rows", 'bone = a_bone_row()\n'
                       'window.refresh_widgets()\n'
                       'say(arm="others", bone=bone, bone_menu=the_menu(bone), model_menu=the_menu("model:0"))\n'),
)

_READING = []


def the_reading():
    if _READING:
        return _READING[0]
    environment = gui_environment()
    exe_dir = os.path.dirname(os.path.abspath(environment.exe))
    prelude = (PRELUDE.replace("__MARK__", repr(MARK)).replace("__MODEL__", repr(MODEL))
               .replace("__CAMERA__", repr(CAMERA)).replace("__ATTACH__", repr(ATTACH)))
    seen = {"menus": {}}
    with Port(label="t115-the-camera-rows-menu", env={"MMDM_DATA_DIR": exe_dir}) as port:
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
                if arm == "menu":
                    seen["menus"][block["language"]] = block
                else:
                    seen[arm] = block
    _READING.append(seen)
    return seen


class TheCameraRowsMenuTest(unittest.TestCase):

    def test_the_camera_rows_menu_is_the_attach_row_the_scene_writes(self):
        reading = the_reading()
        labels = {}
        for language in ("zh", "en"):
            arm = reading["menus"][language]
            menu = arm["menu"]
            self.assertEqual(menu["row"], CAMERA, "the menu answered for %r" % (menu["row"],))
            self.assertTrue(menu["opened"], "the camera row opened no menu in %s: %r" % (language, menu))
            self.assertEqual([one["name"] for one in menu["items"]], [ATTACH],
                             "the camera row's menu holds %r in %s"
                             % ([one["name"] for one in menu["items"]], language))
            item = menu["items"][0]
            self.assertTrue(item["checkable"], "the attach item is not a row that holds a tick: %r" % (item,))
            self.assertTrue(item["enabled"], "the attach item is off: %r" % (item,))
            self.assertEqual(item["label"], arm["expect"],
                             "the attach item reads %r in %s where the catalog says %r"
                             % (item["label"], language, arm["expect"]))
            self.assertEqual(menu["chosen"], -1, "opening the menu already chose %r" % (menu["chosen"],))
            self.assertEqual(menu["landed"], "", "opening the menu already landed %r" % (menu["landed"],))
            labels[language] = item["label"]
        self.assertNotEqual(labels["zh"], labels["en"], "the two languages name the item the same: %r" % (labels,))
        print("%s menus %r" % (MARK, labels))

    def test_choosing_it_turns_the_views_own_cell_and_then_lets_it_go(self):
        reading = the_reading()
        chosen = reading["chosen"]
        self.assertEqual(chosen["menu"]["chosen"], 0, "the item was not chosen: %r" % (chosen["menu"],))
        self.assertEqual(chosen["menu"]["landed"], "attach_view",
                         "choosing the attach item landed %r" % (chosen["menu"]["landed"],))
        self.assertFalse(chosen["before"]["attached"], "the view was attached before the row ran")
        self.assertTrue(chosen["after"]["attached"], "the attach item did not attach the view")
        self.assertEqual(chosen["after"]["depth"], chosen["before"]["depth"],
                         "the attach item added an undo entry: %r -> %r"
                         % (chosen["before"]["depth"], chosen["after"]["depth"]))
        after = reading["after"]
        self.assertEqual(after["tick"], after["attached"],
                         "the View menu's attach row shows %r while the session is %r"
                         % (after["tick"], after["attached"]))
        self.assertEqual(after["depth"], chosen["before"]["depth"],
                         "the attach item's step showed up one request later: %r" % (after["depth"],))
        again = reading["again"]
        self.assertTrue(again["before"]["attached"], "the view was not attached before the second choice")
        self.assertFalse(again["after"]["attached"], "the same item did not let the view go again")
        self.assertEqual(again["after"]["depth"], again["before"]["depth"],
                         "the second choice added an undo entry: %r" % (again["after"]["depth"],))
        print("%s chosen %r -> attached %r -> %r" % (MARK, chosen["menu"]["landed"], chosen["after"]["attached"],
                                                     again["after"]["attached"]))

    def test_no_other_row_carries_the_attach_row(self):
        reading = the_reading()
        others = reading["others"]
        self.assertIsNotNone(others["bone"], "the structure view has no bone row to right-click")
        self.assertFalse(others["bone_menu"]["opened"],
                         "the bone row opened a menu: %r" % (others["bone_menu"],))
        self.assertEqual(others["bone_menu"]["items"], [], "the bone row carries %r" % (others["bone_menu"]["items"],))
        model = others["model_menu"]
        self.assertTrue(model["opened"], "the model row opened no menu: %r" % (model,))
        self.assertEqual([one["name"] for one in model["items"]], [DELETE_MODEL],
                         "the model row's menu holds %r" % ([one["name"] for one in model["items"]],))
        print("%s others bone %r model %r" % (MARK, others["bone_menu"]["items"],
                                              [one["name"] for one in model["items"]]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
