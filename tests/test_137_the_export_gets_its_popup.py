#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: it starts the window program and judges one export through the control port.
"""One export's progress has a popup of its own: it stands in the middle of the window, it is modal while it is up,
its numbers are the export's own progress reading, a cancel stops the bake and leaves the frame it stopped on, a
finished export keeps the popup until it is closed, and a rejected export never shows one. The reading a script gets
is the same one the scene draws."""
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

import control_port_support                                                 # noqa: E402
import tmp_root                                                            # noqa: E402
from control_port_support import Port, run_cli, run_code, wait_for_a_reading  # noqa: E402

TMP = tmp_root.tmp_dir("t137-the-export-gets-its-popup")
MARK = "[T137] "
LABEL = "t137-the-export-gets-its-popup"
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
MOTION = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.vmd")
SECOND_MODEL = os.path.join(ROOT, "assets", "fixtures", "collision-pair.b.pmx")
PRODUCT = os.path.join(TMP, "the-export.vmd")
SECOND_PRODUCT = os.path.join(TMP, "the-batch-export-second.vmd")
BATCH_PRODUCTS = [PRODUCT, SECOND_PRODUCT]
FAIL_DIR = os.path.join(TMP, "the-directory-that-goes-away")
FAIL_PRODUCT = os.path.join(FAIL_DIR, "the-export.vmd")
CATALOG = os.path.join(ROOT, "i18n", "catalog.tsv")
POPUP = "mmdm_export_popup"
POPUP_BUTTON = "mmdm_export_popup_button"

POLL = r'''
import json, mmdm
from mmdm import ui
result = {"popup": ui.export_popup(), "progress": mmdm.invoke_operator("export_progress")["data"]}
'''

GEOMETRY = r'''
import json, mmdm
from mmdm import ui
from PySide6.QtCore import QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickWindow
win = [one for one in QGuiApplication.topLevelWindows() if isinstance(one, QQuickWindow)][0]
popup = win.findChild(QObject, "mmdm_export_popup")
result = {"window": [win.width(), win.height()],
          "popup": None if popup is None else [popup.property("x"), popup.property("y"),
                                               popup.property("width"), popup.property("height")]}
'''

SETUP = r'''
import json, mmdm
from mmdm import ui
before = ui.export_popup()
toasts_before = ui.toasts()


@mmdm.command
def a_refused_export():
    mmdm.invoke_operator("export_baked_vmd", paths=[__PRODUCT__])


a_refused_export()
result = {"before": before, "after": ui.export_popup(),
          "toasts_before": toasts_before, "toasts_after": ui.toasts()}
'''

START = r'''
import json, mmdm
from mmdm import ui
mmdm.invoke_operator("add_model", path=__MODEL__)
mmdm.invoke_operator("select_row", row="model:0")
mmdm.invoke_operator("open_motion", path=__MOTION__)
mmdm.invoke_operator("export_baked_vmd", paths=[__PRODUCT__], last_frame=600001)
result = {"popup": ui.export_popup(), "progress": mmdm.invoke_operator("export_progress")["data"]}
'''

BLOCK = r'''
import json, mmdm
from mmdm import ui
from PySide6.QtCore import QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickWindow
win = [one for one in QGuiApplication.topLevelWindows() if isinstance(one, QQuickWindow)][0]
menu = win.findChild(QObject, "mmdm_menu_file")
mmdm.invoke_operator("set_frame", frame=3)
before = mmdm.invoke_operator("state")["data"]
pointer = mmdm.invoke_operator("window_pointer", at="20,10", phase="press", button="left")
release = mmdm.invoke_operator("window_pointer", at="20,10", phase="release", button="left")
key = mmdm.invoke_operator("window_key", key="right")
escape = mmdm.invoke_operator("window_key", key="escape")
after = mmdm.invoke_operator("state")["data"]
result = {"before": before, "after": after, "pointer": pointer["data"], "release": release["data"],
          "key": key["data"], "escape": escape["data"],
          "menu_visible": None if menu is None else menu.property("visible"),
          "popup": ui.export_popup()}
'''

SECOND = r'''
import json, mmdm
from mmdm import ui
before = ui.toasts()


@mmdm.command
def a_second_export():
    mmdm.invoke_operator("export_baked_vmd", paths=[__PRODUCT__], last_frame=600001)


a_second_export()
result = {"popup": ui.export_popup(), "toasts_before": before, "toasts_after": ui.toasts()}
'''

CANCEL = r'''
import json, mmdm
from mmdm import ui
from PySide6.QtCore import QObject, QPointF
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickWindow
win = [one for one in QGuiApplication.topLevelWindows() if isinstance(one, QQuickWindow)][0]
button = win.findChild(QObject, "mmdm_export_popup_button")
point = button.mapToScene(QPointF(button.width() / 2.0, button.height() / 2.0))
at = "%d,%d" % (point.x(), point.y())
before = ui.export_popup()
for phase in ("press", "release"):
    mmdm.invoke_operator("window_pointer", at=at, phase=phase, button="left")
result = {"at": at, "popup_before": before, "popup_after": ui.export_popup()}
'''

CLOSE = r'''
import json, mmdm
from mmdm import ui
from PySide6.QtCore import QObject, QPointF
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickWindow
win = [one for one in QGuiApplication.topLevelWindows() if isinstance(one, QQuickWindow)][0]
button = win.findChild(QObject, "mmdm_export_popup_button")
point = button.mapToScene(QPointF(button.width() / 2.0, button.height() / 2.0))
at = "%d,%d" % (point.x(), point.y())
escape = mmdm.invoke_operator("window_key", key="escape")
visible_after_escape = ui.export_popup()["visible"]
for phase in ("press", "release"):
    mmdm.invoke_operator("window_pointer", at=at, phase=phase, button="left")
result = {"at": at, "escape": escape["data"], "visible_after_escape": visible_after_escape,
          "popup": ui.export_popup()}
'''

CONTROL = r'''
import json, mmdm
mmdm.invoke_operator("window_pointer", at="640,300", phase="press", button="left")
mmdm.invoke_operator("window_pointer", at="640,300", phase="release", button="left")
before = mmdm.invoke_operator("state")["data"]
key = mmdm.invoke_operator("window_key", key="right")
after = mmdm.invoke_operator("state")["data"]
result = {"before": before, "after": after, "key": key["data"],
          "focus": mmdm.invoke_operator("window")["data"]["focus"]}
'''

SUCCESS = r'''
import json, mmdm
from mmdm import ui
mmdm.invoke_operator("export_baked_vmd", paths=[__PRODUCT__], last_frame=6001)
result = {"popup": ui.export_popup(), "progress": mmdm.invoke_operator("export_progress")["data"]}
'''

BATCH = r'''
import json, mmdm
from mmdm import ui
mmdm.invoke_operator("add_model", path=__SECOND_MODEL__)
mmdm.invoke_operator("export_baked_vmd", models=["#1", "#2"], paths=__BATCH_PRODUCTS__, last_frame=6001)
result = {"popup": ui.export_popup(), "progress": mmdm.invoke_operator("export_progress")["data"]}
'''

BAD_WINDOW = r'''
import json, mmdm
from mmdm import ui
error = ""
try:
    mmdm.invoke_operator("export_baked_vmd", paths=[__FAIL_PRODUCT__], first_frame=-1, last_frame=10)
except Exception as caught:
    error = str(caught)[:200]
result = {"error": error, "popup": ui.export_popup(),
          "progress": mmdm.invoke_operator("export_progress")["data"]}
'''

FAIL_START = r'''
import json, mmdm
from mmdm import ui
start = mmdm.invoke_operator("export_baked_vmd", paths=[__FAIL_PRODUCT__], first_frame=0, last_frame=50001)
result = {"start": start["data"], "popup": ui.export_popup(),
          "progress": mmdm.invoke_operator("export_progress")["data"]}
'''

NO_WINDOW = r'''
from mmdm import ui
print("export_popup=%s" % (ui.export_popup(),))
'''

_ARM = {}


def _script(source):
    return source.replace("__PRODUCT__", repr(PRODUCT)).replace("__MODEL__", repr(MODEL)).replace(
        "__MOTION__", repr(MOTION)).replace("__FAIL_PRODUCT__", repr(FAIL_PRODUCT)).replace(
        "__SECOND_MODEL__", repr(SECOND_MODEL)).replace("__BATCH_PRODUCTS__", repr(BATCH_PRODUCTS))


def _ask(port, source):
    answer = run_code(port.port, source)
    if answer.get("status") != "ok":
        raise AssertionError("the window did not run the step: %s" % (json.dumps(answer)[-2200:],))
    return answer.get("result") or {}


def _reading(port):
    return _ask(port, _script(POLL))


def _wait(port, satisfied, what, attempts=800):
    return wait_for_a_reading(lambda: _reading(port), satisfied, attempts=attempts, what=what)


def _a_data_root_with_the_commands_module():
    root = os.path.join(control_port_support.TMP, LABEL)
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(root)
    shutil.copytree(os.path.join(ROOT, "src", "python_scripts"), os.path.join(root, "python_scripts"),
                    ignore=shutil.ignore_patterns("__pycache__"))
    return root


def _toasts_since(before, after):
    known = [one["id"] for one in before]
    return [one for one in after if one["id"] not in known]


def _run_the_arm():
    for path in (PRODUCT,):
        if os.path.isfile(path):
            os.remove(path)
    shutil.rmtree(FAIL_DIR, ignore_errors=True)
    os.makedirs(FAIL_DIR)
    _a_data_root_with_the_commands_module()
    arm = {}
    with Port(label=LABEL) as port:
        arm["setup"] = _ask(port, _script(SETUP))
        arm["start"] = _ask(port, _script(START))
        arm["geometry"] = wait_for_a_reading(
            lambda: _ask(port, GEOMETRY),
            lambda one: one["popup"] and one["popup"][2] > 0 and one["popup"][3] > 0,
            attempts=200, what="the popup taking its geometry")
        arm["first_running"] = _wait(port, lambda one: one["popup"]["running"] and one["popup"]["frames"] > 0 and
                                     one["progress"]["frames"] > 0, "the export moving past its first frame")
        arm["block"] = _ask(port, _script(BLOCK))
        arm["second"] = _ask(port, _script(SECOND))
        arm["cancel"] = _ask(port, _script(CANCEL))
        arm["cancel_end"] = _wait(port, lambda one: not one["popup"]["running"] and one["progress"]["finished"] and
                                  one["progress"]["cancelled"], "the cancel landing")
        arm["cancel_close"] = _ask(port, _script(CLOSE))
        arm["control"] = _ask(port, _script(CONTROL))
        arm["success_start"] = _ask(port, _script(SUCCESS))
        arm["success_end"] = _wait(port, lambda one: not one["popup"]["running"] and one["progress"]["finished"] and
                                   one["progress"]["ok"], "the successful bake")
        arm["success_close"] = _ask(port, _script(CLOSE))
        arm["batch_start"] = _ask(port, _script(BATCH))
        arm["batch_end"] = _wait(port, lambda one: not one["popup"]["running"] and one["progress"]["finished"] and
                                 one["progress"]["ok"], "the batch bake")
        arm["batch_close"] = _ask(port, _script(CLOSE))
        arm["bad_window"] = _ask(port, _script(BAD_WINDOW))
        arm["fail_start"] = _ask(port, _script(FAIL_START))
        shutil.rmtree(FAIL_DIR, ignore_errors=True)
        arm["fail_end"] = _wait(port, lambda one: not one["popup"]["running"] and one["progress"]["finished"] and
                                not one["progress"]["ok"], "the failed bake", attempts=1600)
        arm["fail_close"] = _ask(port, _script(CLOSE))
        arm["port_lines"] = list(port.lines)

    driver = os.path.join(TMP, "no-window-export-popup.py")
    with open(driver, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(NO_WINDOW)
    arm["no_window"] = run_cli("python", driver, env=dict(os.environ))
    return arm


def the_arm():
    if "error" in _ARM:
        raise _ARM["error"]
    if _ARM:
        return _ARM
    try:
        _ARM.update(_run_the_arm())
    except BaseException as error:      # noqa: BLE001
        _ARM.clear()
        _ARM["error"] = error
        raise
    return _ARM


def _the_finished_sentence(landed, wanted, total_bytes):
    template = _catalog_lines()[("export.progress.format_done", "zh")]
    return template.replace("%1", str(landed)).replace("%2", str(wanted)).replace("%3", str(total_bytes))


def _catalog_lines():
    lines = {}
    with open(CATALOG, encoding="utf-8") as handle:
        for line in handle:
            if line.startswith("#") or not line.strip():
                continue
            key, language, value = line.rstrip("\n").split("\t", 2)
            lines[(key, language)] = value
    return lines


class TheExportPopupTest(unittest.TestCase):

    def test_a_rejected_export_leaves_no_popup_and_says_why(self):
        arm = the_arm()["setup"]
        self.assertFalse(arm["before"]["visible"], "a popup was up before any export started: %r" % (arm["before"],))
        self.assertFalse(arm["after"]["visible"],
                         "an export the door refused still showed a popup: %r" % (arm["after"],))
        added = _toasts_since(arm["toasts_before"], arm["toasts_after"])
        self.assertEqual(len(added), 1, "a refused export said %r instead of one sentence" % (added,))
        self.assertEqual(added[0]["kind"], "failure", "the refusal was said as %r" % (added[0]["kind"],))
        self.assertIn("failed: ", added[0]["text"], "the refusal lost the failure prefix: %r" % (added[0]["text"],))
        print("%s no model: popup=%r toast=%r" % (MARK, arm["after"], added[0]["text"][:120]))

    def test_the_popup_stands_in_the_middle_and_the_frames_climb(self):
        arm = the_arm()
        start = arm["start"]
        self.assertTrue(start["popup"]["visible"], "the popup did not appear: %r" % (start["popup"],))
        self.assertTrue(start["popup"]["running"], "the popup did not report the bake running: %r" % (start["popup"],))
        self.assertEqual(start["popup"]["frames"], 0, "the first reading is already past frame 0: %r" % (start["popup"],))
        self.assertGreater(start["popup"]["total"], 0, "the popup names no total: %r" % (start["popup"],))
        later = arm["first_running"]
        self.assertGreater(later["popup"]["frames"], 0, "the popup never moved past 0: %r" % (later["popup"],))
        self.assertLess(later["popup"]["frames"], later["popup"]["total"],
                        "the popup reached the total before the cancel: %r" % (later["popup"],))
        self.assertEqual(later["popup"]["total"], later["progress"]["frame_total"],
                         "the popup's total is not the export's: %r / %r"
                         % (later["popup"]["total"], later["progress"]["frame_total"]))
        self.assertLessEqual(later["popup"]["frames"], later["progress"]["frames"],
                             "the popup is ahead of the export it reads: %r / %r"
                             % (later["popup"]["frames"], later["progress"]["frames"]))
        self.assertIn(str(later["popup"]["frames"]), later["popup"]["text"],
                      "the popup sentence does not carry its frames: %r" % (later["popup"],))
        self.assertIn(str(later["popup"]["total"]), later["popup"]["text"],
                      "the popup sentence does not carry its total: %r" % (later["popup"],))
        percent = later["popup"]["frames"] * 100 // later["popup"]["total"]
        self.assertIn("%d%%" % percent, later["popup"]["text"],
                      "the popup sentence does not carry the percentage: %r" % (later["popup"],))
        geometry = arm["geometry"]
        window = geometry["window"]
        popup = geometry["popup"]
        self.assertIsNotNone(popup, "the scene writes no popup item")
        x, y, width, height = popup
        self.assertGreater(width, 0, "the popup has no width: %r" % (popup,))
        self.assertGreater(height, 0, "the popup has no height: %r" % (popup,))
        self.assertLessEqual(abs((x + width / 2.0) - window[0] / 2.0), 1.0,
                             "the popup is not in the middle across: %r of %r" % (popup, window))
        self.assertLessEqual(abs((y + height / 2.0) - window[1] / 2.0), 1.0,
                             "the popup is not in the middle down: %r of %r" % (popup, window))
        print("%s popup %r at %r of %r; frames %r -> %r of %r" %
              (MARK, popup, [x + width / 2.0, y + height / 2.0], window, start["popup"]["frames"],
               later["popup"]["frames"], later["popup"]["total"]))

    def test_a_click_and_a_key_do_not_land_while_the_popup_is_up(self):
        arm = the_arm()["block"]
        self.assertEqual(arm["before"], arm["after"],
                         "the main window moved while the popup was up: %r -> %r" % (arm["before"], arm["after"]))
        self.assertEqual(arm["pointer"]["item"], "mmdm_export_popup_shield",
                         "the click did not land on the shield: %r" % (arm["pointer"],))
        self.assertEqual(arm["release"]["item"], "mmdm_export_popup_shield",
                         "the release did not land on the shield: %r" % (arm["release"],))
        self.assertFalse(arm["menu_visible"], "a click opened the File menu through the popup")
        self.assertEqual(arm["key"]["landed"], "", "the key landed on %r" % (arm["key"]["landed"],))
        self.assertFalse(arm["escape"]["landed"], "the escape landed on %r" % (arm["escape"]["landed"],))
        self.assertTrue(arm["popup"]["visible"], "the popup left on a click or a key: %r" % (arm["popup"],))
        print("%s blocked: pointer=%r key=%r state=%r" %
              (MARK, arm["pointer"]["item"], arm["key"], arm["after"]["frame"]))

    def test_the_second_export_says_it_is_already_running_and_opens_no_second_popup(self):
        arm = the_arm()["second"]
        first = the_arm()["first_running"]["popup"]
        self.assertTrue(arm["popup"]["visible"], "the running export's popup disappeared: %r" % (arm["popup"],))
        self.assertTrue(arm["popup"]["running"], "the running export's popup is no longer running: %r"
                        % (arm["popup"],))
        self.assertEqual(arm["popup"]["total"], first["total"],
                         "the second export started another popup with another total: %r / %r"
                         % (arm["popup"]["total"], first["total"]))
        self.assertGreaterEqual(arm["popup"]["frames"], first["frames"],
                                "the popup's frames went back to the start: %r / %r"
                                % (arm["popup"]["frames"], first["frames"]))
        added = _toasts_since(arm["toasts_before"], arm["toasts_after"])
        self.assertEqual(len(added), 1, "the second export said %r instead of one sentence" % (added,))
        self.assertEqual(added[0]["kind"], "failure", "the second export was said as %r" % (added[0]["kind"],))
        self.assertIn("failed: ", added[0]["text"], "the refusal lost the failure prefix: %r" % (added[0]["text"],))
        self.assertNotEqual(added[0]["text"], the_arm()["setup"]["toasts_after"][0]["text"],
                            "the second export repeated the first refusal's sentence: %r" % (added[0]["text"],))
        print("%s second export: popup frames=%r toast=%r" %
              (MARK, arm["popup"]["frames"], added[0]["text"][:120]))

    def test_cancel_stops_at_a_frame_and_the_key_becomes_close(self):
        arm = the_arm()
        before = arm["cancel"]["popup_before"]
        self.assertEqual(before["button"], "cancel", "the running popup's key is %r" % (before["button"],))
        self.assertTrue(before["running"], "the popup was not running when the key was pressed: %r" % (before,))
        end = arm["cancel_end"]
        self.assertFalse(end["popup"]["running"], "the cancel popup still runs: %r" % (end["popup"],))
        self.assertTrue(end["progress"]["cancelled"], "the export does not report itself cancelled: %r"
                        % (end["progress"],))
        self.assertEqual(end["popup"]["button"], "close", "the cancelled popup's key is %r" % (end["popup"]["button"],))
        self.assertTrue(end["popup"]["visible"], "the cancelled popup disappeared: %r" % (end["popup"],))
        self.assertEqual(end["popup"]["frames"], end["progress"]["frames"],
                         "the popup says %r frames and the export says %r"
                         % (end["popup"]["frames"], end["progress"]["frames"]))
        self.assertEqual(end["popup"]["text"], end["progress"]["problem"],
                         "the cancelled popup does not carry the export's own verdict")
        self.assertIn(str(end["progress"]["cancel_frame"]), end["popup"]["text"],
                      "the cancelled popup does not name the frame it stopped on: %r" % (end["popup"]["text"][:220],))
        close = arm["cancel_close"]
        self.assertTrue(close["visible_after_escape"], "escape closed the finished popup")
        self.assertFalse(close["popup"]["visible"], "the close key did not take the popup away: %r"
                         % (close["popup"],))
        print("%s cancelled at %r of %r; text names it; close=%r" %
              (MARK, end["progress"]["cancel_frame"], end["progress"]["frame_total"], close["popup"]["visible"]))

    def test_the_finished_popup_names_the_files_that_landed_and_their_bytes(self):
        arm = the_arm()
        start = arm["success_start"]
        self.assertTrue(start["popup"]["visible"], "the successful export showed no popup: %r" % (start["popup"],))
        self.assertTrue(start["popup"]["running"], "the successful export's popup is already done: %r" % (start["popup"],))
        end = arm["success_end"]
        progress = end["progress"]
        popup = end["popup"]
        self.assertTrue(progress["ok"], "the export did not land a product: %r" % (progress.get("problem"),))
        self.assertFalse(popup["running"], "the popup still runs after the bake: %r" % (popup,))
        self.assertEqual(popup["button"], "close", "the finished popup's key is %r" % (popup["button"],))
        self.assertTrue(popup["visible"], "the finished popup disappeared: %r" % (popup,))
        self.assertEqual(popup["frames"], progress["frames"], "the popup's frames are not the export's: %r / %r"
                         % (popup["frames"], progress["frames"]))
        self.assertEqual(popup["total"], progress["frame_total"], "the popup's total is not the export's: %r / %r"
                         % (popup["total"], progress["frame_total"]))
        self.assertEqual(len(progress["products"]), 1,
                         "the finished export landed %r products: %r" % (len(progress["products"]), progress))
        product = progress["products"][0]
        self.assertEqual(popup["text"], _the_finished_sentence(progress["products_landed"],
                                                              progress["products_wanted"], product["bytes"]),
                         "the finished sentence is not the catalog's, filled with this export's one product: %r"
                         % (popup["text"][:260],))
        close = arm["success_close"]
        self.assertFalse(close["popup"]["visible"], "the close key did not take the finished popup away: %r"
                         % (close["popup"],))
        print("%s finished: products=%r bytes=%r close=%r" %
              (MARK, progress["products_landed"], product["bytes"], close["popup"]["visible"]))

    def test_a_batch_popup_counts_the_files_it_was_asked_for(self):
        arm = the_arm()
        end = arm["batch_end"]
        progress = end["progress"]
        self.assertEqual((progress["products_wanted"], progress["products_landed"]), (2, 2),
                         "the batch was asked for %r product(s) and landed %r: %r"
                         % (progress["products_wanted"], progress["products_landed"], progress.get("problem")))
        total = sum(one["bytes"] for one in progress["products"])
        self.assertEqual(end["popup"]["text"], _the_finished_sentence(2, 2, total),
                         "the batch popup does not count its two files and their bytes (%r): %r"
                         % (total, end["popup"]["text"][:260]))
        self.assertFalse(arm["batch_close"]["popup"]["visible"], "the close key did not take the batch popup away")
        print("%s batch: %r" % (MARK, end["popup"]["text"][:160]))

    def test_a_write_window_the_bake_cannot_run_shows_no_popup(self):
        arm = the_arm()["bad_window"]
        self.assertTrue(arm["error"], "the bad write window was not refused: %r" % (arm,))
        self.assertFalse(arm["popup"]["visible"],
                         "a refused write window showed a popup: %r" % (arm["popup"],))
        self.assertFalse(arm["popup"]["running"],
                         "a refused write window left the popup running: %r" % (arm["popup"],))
        self.assertTrue(arm["progress"]["finished"],
                        "the refused call replaced the finished export's reading: %r" % (arm["progress"],))
        print("%s bad window: %r" % (MARK, arm["error"][:140]))

    def test_an_export_that_fails_after_it_started_says_why(self):
        arm = the_arm()
        start = arm["fail_start"]
        self.assertTrue(start["popup"]["visible"], "the failing export showed no popup: %r" % (start["popup"],))
        self.assertTrue(start["popup"]["running"], "the failing export's popup is already done: %r" % (start["popup"],))
        end = arm["fail_end"]
        progress = end["progress"]
        popup = end["popup"]
        self.assertTrue(progress["finished"], "the failing export never ended: %r" % (progress,))
        self.assertFalse(progress["ok"], "the failing export reports success: %r" % (progress,))
        self.assertTrue(progress["problem"], "the failing export names no reason: %r" % (progress,))
        self.assertFalse(popup["running"], "the failing export's popup still runs: %r" % (popup,))
        self.assertTrue(popup["visible"], "the failing export's popup disappeared: %r" % (popup,))
        self.assertEqual(popup["button"], "close", "the failing popup's key is %r" % (popup["button"],))
        self.assertEqual(popup["text"], progress["problem"],
                         "the failing popup does not carry the export's own reason")
        print("%s failed: %r" % (MARK, popup["text"][:180]))

    def test_the_closed_popup_gives_the_window_back(self):
        arm = the_arm()["control"]
        self.assertEqual(arm["focus"], "mmdm_viewport", "the click did not focus the viewport: %r" % (arm["focus"],))
        self.assertEqual(arm["after"]["frame"], arm["before"]["frame"] + 1,
                         "the key did not step the frame after the popup closed: %r -> %r"
                         % (arm["before"]["frame"], arm["after"]["frame"]))
        self.assertEqual(arm["key"]["landed"], "step_frame", "the key landed on %r" % (arm["key"]["landed"],))
        print("%s released: frame %r -> %r by %r" %
              (MARK, arm["before"]["frame"], arm["after"]["frame"], arm["key"]["landed"]))

    def test_the_catalog_carries_the_new_formats_and_no_unreferenced_export_key(self):
        lines = _catalog_lines()
        for key in ("export.progress.format", "export.progress.format_done"):
            for language in ("en", "zh"):
                value = lines.get((key, language))
                self.assertIsNotNone(value, "the catalog carries no %s in %s" % (key, language))
                for cell in ("%1", "%2", "%3"):
                    self.assertIn(cell, value, "%s (%s) does not carry %s: %r" % (key, language, cell, value))
                self.assertNotIn("%v", value, "%s (%s) still carries the old bar's %%v: %r" % (key, language, value))
                self.assertNotIn("%m", value, "%s (%s) still carries the old bar's %%m: %r" % (key, language, value))
        for key in ("export.progress.cancel", "export.progress.tooltip", "export.stage.finalize", "export.stage.round"):
            self.assertFalse(any((key, language) in lines for language in ("en", "zh")),
                             "the catalog still carries the unreferenced key %s" % (key,))
        self.assertEqual(lines.get(("export.cancel", "en")), "Cancel")
        self.assertEqual(lines.get(("export.cancel", "zh")), "取消")
        self.assertTrue(lines.get(("export.cancel_tooltip", "en"), "").startswith("Cancel this export"))
        self.assertTrue(lines.get(("export.cancel_tooltip", "zh"), "").startswith("取消这一次导出"))
        print("%s catalog: formats carry %%1/%%2/%%3, cancel keys are original, stray keys gone" % MARK)

    def test_the_reading_says_which_key_the_popup_carries(self):
        arm = the_arm()
        lines = _catalog_lines()
        running = arm["first_running"]["popup"]
        self.assertEqual(running["button"], "cancel")
        self.assertEqual(running["buttonText"], lines[("export.cancel", "zh")],
                         "the running key does not read the catalog's cancel: %r" % (running["buttonText"],))
        done = arm["success_end"]["popup"]
        self.assertEqual(done["button"], "close")
        self.assertEqual(done["buttonText"], lines[("export.close", "zh")],
                         "the finished key does not read the catalog's close: %r" % (done["buttonText"],))
        for one in (running, done, arm["fail_end"]["popup"], arm["cancel_end"]["popup"]):
            for key in ("visible", "running", "frames", "total", "text", "button"):
                self.assertIn(key, one, "the popup reading carries no %r: %r" % (key, one))
        print("%s keys: running=%r finished=%r" % (MARK, running["buttonText"], done["buttonText"]))

    def test_a_run_with_no_window_says_there_is_no_window(self):
        proc = the_arm()["no_window"]
        self.assertEqual(proc.returncode, 0, "the run without a window ended on %r: %s"
                         % (proc.returncode, (proc.stderr or proc.stdout or "")[-1400:]))
        self.assertIn("export_popup=no window", proc.stdout or "",
                      "the module did not answer that there is no window: %r" % ((proc.stdout or "")[-800:],))
        self.assertIn("no window", (proc.stderr or "").lower(), "stderr says nothing about a missing window: %r"
                      % ((proc.stderr or "")[-800:],))
        self.assertNotIn("Traceback", proc.stderr or "", "the run without a window raised: %r"
                         % ((proc.stderr or "")[-800:],))
        print("%s no window %r" % (MARK, (proc.stderr or "").strip().splitlines()[-1:]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
