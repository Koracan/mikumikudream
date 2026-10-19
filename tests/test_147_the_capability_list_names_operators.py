#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程（一次 mmdm_gui.exe --api-json），所以它在
#   tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。理由：清单里那几条只住在界面层
#   的名字（set_language）只出现在链接了那一层的那个程序的算子表里 —— 那个 exe 的一张表只在它自己
#   的进程里读得到。冷启的数是 worker 里真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from api_json_support import operator_face  # noqa: E402
#   窗口那个前端的起跑环境（Qt 的 bin 与那个 exe）：干净窗口冷启那一份账与它同一份来源。
from test_13_gui_shell import gui_environment  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t147-capability-list")

class Capability(tuple):

    __slots__ = ()

    def __new__(cls, visible, operator, why):
        return tuple.__new__(cls, (visible, operator, why))

    visible = property(lambda self: self[0])
    operator = property(lambda self: self[1])
    why = property(lambda self: self[2])

    def renamed(self, operator):
        return Capability(self.visible, operator, self.why)


CAPABILITY_LIST = (
    Capability("file.new_project", "new_project",
               "the File menu's new-project row clears the session, the undo stack and the selection:"
               " new_project is that whole step and nothing else"),
    Capability("file.import_pmx", "open_model",
               "the File menu's import-PMX row asks for one .pmx and takes that model into the session:"
               " open_model takes exactly that path and installs exactly that model"),
    Capability("file.import_vmd", "open_motion",
               "the File menu's import-VMD row asks for one .vmd and puts that motion into the session:"
               " open_motion takes exactly that path and installs exactly that motion"),
    Capability("file.open_project", "open_project",
               "the File menu's open-project row reads one project file into the session: open_project"
               " takes that path and reads that project"),
    Capability("file.save_project", "save_project",
               "the File menu's save row (and the save branch of the close-the-window flow) writes the"
               " session into its project file: save_project is that write, including the path it asks"
               " for only when the session has no landing place yet"),
    Capability("file.export_baked_vmd", "export_baked_vmd",
               "the File menu's export row bakes this session's motion into a VMD: export_baked_vmd is"
               " that bake, and the file it writes is the one the command line writes byte for byte"),
    Capability("timeline.scrub", "set_frame",
               "the timeline's slider and its frame / time fields move the session's cursor to a frame:"
               " set_frame moves that same cursor (the panel additionally runs the world so it can draw,"
               " which is the panel's own business)"),
    Capability("outliner.bone_row", "select_bone",
               "clicking a bone row in the outliner selects that bone: select_bone takes the bone index"
               " and selects it"),
    Capability("outliner.model_row", "select_model",
               "clicking the outliner's first row selects the model itself instead of a bone:"
               " select_model is that selection with no bone in it"),
    Capability("viewport.click", "pick",
               "clicking a pixel of the viewport selects the bone under it, and a click that hits no bone"
               " clears the selection: pick takes that pixel pair and does exactly that"),
    Capability("properties.pose_field", "edit_pose",
               "typing a new number into a pose field of the properties panel changes that one pose"
               " component of the selected bone: edit_pose takes the component and the value and sets it"),
    Capability("edit.keypose", "keypose",
               "the Edit menu's key row writes the pose the window is showing into a key at the frame it"
               " is showing: keypose takes the bone and the frame and writes that pose as a key"),
    Capability("viewport.drag_handle", "motion_set_key",
               "dragging a translate or rotate handle onto a bone writes that bone's transform at that"
               " frame: the drag is input, the write it produces is motion_set_key"),
    Capability("viewport.grab_handle", "ik_takeover",
               "dragging a grab handle on an IK chain takes that frame over through the solver - the"
               " takeover marker is what makes a grab different from a plain drag: ik_takeover is the"
               " writer of that marker"),
    Capability("edit.undo", "undo",
               "the Edit menu's undo row steps the session's undo stack back one step: undo steps that"
               " same stack back one step"),
    Capability("edit.redo", "redo",
               "the Edit menu's redo row steps the session's undo stack forward one step: redo steps that"
               " same stack forward one step"),
    # ---- 看的方式：编辑器相机的四条手势、面板与 dock 的显隐、界面语言（票 08）----
    #   它们改的是"看的方式"，不进撤销栈、不进工程文件 —— 而它们仍然是改动：窗口里点得出来，
    #   所以脚本也得叫得到。四条手势共享一条算子（move_camera），面板那几格共享一条（toggle_panel），
    #   语言一条（set_language，它只住在有窗口的那一版里）。
    Capability("view.orbit_camera", "move_camera",
               "dragging with the middle button over the viewport turns the editor camera around its"
               " pivot: move_camera takes the orbit gesture and the pixel delta that drag produced"),
    Capability("view.pan_camera", "move_camera",
               "shift-dragging with the middle button over the viewport slides the pivot: the same"
               " move_camera row, with the pan gesture"),
    Capability("view.zoom_camera", "move_camera",
               "scrolling the wheel over the viewport dollies the editor camera: the same move_camera"
               " row, with the zoom gesture and the notch count"),
    Capability("view.align_camera", "move_camera",
               "the View menu's align-camera row hands the view back to the session camera: the same"
               " move_camera row, with the align gesture (which takes no numbers)"),
    Capability("view.toggle_viewport", "toggle_panel",
               "the View menu's viewport row shows or hides the viewport: toggle_panel takes the cell's"
               " name as its panel parameter, and 'viewport' is that one"),
    Capability("view.toggle_timeline", "toggle_panel",
               "the View menu's timeline row shows or hides the timeline panel: the same toggle_panel"
               " row, with panel='timeline'"),
    Capability("view.toggle_panels", "toggle_panel",
               "the View menu's panels row shows or hides the outliner and the properties docks: the"
               " same toggle_panel row, with panel='panels'"),
    Capability("view.toggle_console", "toggle_panel",
               "the View menu's console row shows or hides the Python console dock: the same toggle_panel"
               " row, with panel='console'"),
    Capability("ui.switch_language", "set_language",
               "clicking the language cell in the status bar puts the window into the other language and"
               " redraws its titles, menus and panels in place: set_language takes the language's code"),
    # ---- View 菜单上那三行真的改会话的 ----
    Capability("view.export_preview", "set_preview",
               "the View menu's export-preview row puts the session in the export preview: set_preview"
               " takes the preview's name, and 'export' is that one"),
    Capability("view.real_time_preview", "set_preview",
               "the View menu's real-time-preview row puts the session in the real-time preview: the same"
               " set_preview row, with the other name"),
    Capability("view.physics_toggle", "toggle_physics",
               "the View menu's physics row switches the session's physics profile and rebuilds the"
               " session with it: toggle_physics switches that profile"),
    Capability("view.reset_physics", "reset_physics",
               "the View menu's reset-physics row discards the physics world's history and reseeds it on"
               " the frame the session stands on: reset_physics is that reset"),
)

#: 清单不能少于这么多行。它守的是"清单被掏空了"（一整族被删掉），不是"少了某一行" —— 少一行由上面
#: 那条逐条对账判（那一行还在，它的算子名照样得在出口里）。这一条只说这一份清单今天覆盖了"改动"
#: 这一档的哪几族，删掉一族就会被它点名。
MINIMUM_ROWS = 24


def window_operator_face():
    """窗口那个前端的算子表（`mmdm_gui.exe --api-json`）：**一次窗口冷启**，读的是它自己的注册表。

    为什么清单要用它：算子面这一块不分层，而"这一版有哪些算子"由**链接期**拼出来的注册表说话 ——
    界面层那几条（set_language，以及要真窗口的 window / screenshot）只住在链接了那一层的那个程序里。
    清单里既有会话那一侧的名字（move_camera / toggle_panel），也有只住在界面层那一侧的名字，所以对账
    读的是**两份出口的并集**：没有窗口的那一版答会话那一侧，有窗口的那一版答全部。
    """
    environment = gui_environment()
    variables = dict(os.environ)
    variables["PATH"] = environment.qt_bin + os.pathsep + variables.get("PATH", "")
    variables["QT_QPA_PLATFORM"] = "offscreen"
    variables["MMDM_DATA_DIR"] = os.path.join(TMP, "api-json-data")
    for name in ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_UI_LANG", "MMDM_UI_LANG_CLICKS"):
        variables.pop(name, None)
    os.makedirs(TMP, exist_ok=True)
    proc = subprocess.run([environment.exe, "--api-json"], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", cwd=ROOT, env=variables)
    if proc.returncode != 0:
        raise AssertionError("mmdm_gui --api-json answered rc=%s: %s"
                             % (proc.returncode, (proc.stderr or "")[:900]))
    payload = json.loads(proc.stdout)
    return dict((str(entry.get("name")), entry) for entry in payload.get("operators") or [])


def cells_of(row):
    try:
        visible, operator, why = row
    except (TypeError, ValueError):
        return "", "", ""
    return tuple(str(cell or "").strip() for cell in (visible, operator, why))


def capability_problems(capabilities, operator_names):
    problems = []
    rows = tuple(capabilities or ())
    names = set(operator_names or ())
    if not rows:
        problems.append("the capability list is EMPTY: this criterion judges nothing then (an empty list is"
                        " not 'the window can change nothing' but 'nobody looked')")
    if not names:
        problems.append("the exit reported not one operator name: every row below is judged against"
                        " nothing (the reading came up short, or the machine-readable exit moved)")
    seen = {}
    for position, row in enumerate(rows, 1):
        visible, operator, why = cells_of(row)
        label = ("row %d (%s -> %s)" % (position, visible or "(no stable name)",
                                        operator or "(no operator name)"))
        if not visible:
            problems.append("%s carries no stable name for the thing the user sees" % label)
        elif visible in seen:
            problems.append("%s repeats the stable name of row %d: one user-visible thing is one row"
                            " (two rows leave it open which one the user did)" % (label, seen[visible]))
        else:
            seen[visible] = position
        if not why:
            problems.append("%s carries no sentence saying why the two are one thing" % label)
        if not operator:
            problems.append("%s names no operator at all" % label)
        elif operator not in names:
            problems.append("%s names the operator %s, and the exit does not report that operator (the row:"
                            " %s -> %s: %s)" % (label, operator, visible, operator, why))
    return problems


def row_naming(operator, capabilities=None):
    capabilities = CAPABILITY_LIST if capabilities is None else capabilities
    return [row for row in capabilities if cells_of(row)[1] == operator]


class TheCapabilityListTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.face = operator_face()
        cls.windowed = window_operator_face()
        cls.names = set(cls.face) | set(cls.windowed)
        named = {cells_of(row)[1] for row in CAPABILITY_LIST}
        print("[T147] capability rows: %d, naming %d distinct operator(s) of the %d the two exits report"
              " (%d without a window layer + %d with one)"
              % (len(CAPABILITY_LIST), len(named), len(cls.names), len(cls.face), len(cls.windowed)))

    def test_the_exit_really_reports_operators(self):
        self.assertGreaterEqual(len(self.names), 20,
                                "the exit reports only %d operator(s): the reading or the exit moved"
                                % len(self.names))
        self.assertIn("pick", self.names)

    def test_the_list_covers_the_change_tier(self):
        self.assertGreaterEqual(len(CAPABILITY_LIST), MINIMUM_ROWS,
                                "the capability list has only %d row(s): a whole family of the change"
                                " tier is gone (view state / help / quit / bookkeeping are the only ones"
                                " that belong out of it)" % len(CAPABILITY_LIST))

    def test_every_row_names_an_operator_the_exit_reports(self):
        problems = capability_problems(CAPABILITY_LIST, self.names)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_an_empty_list_or_an_empty_exit_is_red(self):
        self.assertTrue(capability_problems((), self.names), "an empty capability list went green")
        self.assertTrue(capability_problems(CAPABILITY_LIST, ()), "an empty exit went green")

    def test_a_renamed_operator_is_red_and_names_that_line(self):
        self.assertEqual(capability_problems(CAPABILITY_LIST, self.names), [],
                         "the control group is red to begin with")
        victim = CAPABILITY_LIST[0]
        doctored = (victim.renamed(victim.operator + "_renamed"),) + tuple(CAPABILITY_LIST[1:])
        problems = capability_problems(doctored, self.names)
        named = "\n".join(problems)
        self.assertTrue(problems, "a row whose operator name was changed stayed green")
        self.assertIn(victim.visible, named, named)
        self.assertIn(victim.operator + "_renamed", named, named)

    def test_an_operator_the_exit_dropped_is_red_and_names_that_line(self):
        rows = row_naming("ik_takeover")
        self.assertEqual(len(rows), 1,
                         "the list names ik_takeover on %d row(s): the counter-proof needs exactly one"
                         % len(rows))
        victim = rows[0]
        dropped = self.names - {victim.operator}
        problems = capability_problems(CAPABILITY_LIST, dropped)
        named = "\n".join(problems)
        self.assertTrue(problems, "an operator the exit quietly dropped stayed green")
        self.assertIn(victim.visible, named, named)
        self.assertIn("does not report that operator", named, named)

    def test_an_incomplete_row_is_red_and_names_that_line(self):
        victim = CAPABILITY_LIST[1]
        arms = {
            "no operator name": (victim.renamed(""), "names no operator at all"),
            "no sentence": (Capability(victim.visible, victim.operator, ""),
                            "carries no sentence saying why the two are one thing"),
            "a stable name twice": (Capability(CAPABILITY_LIST[0].visible, "pick",
                                              "the same row again"),
                                    "repeats the stable name of row"),
            "not even three cells": (("only_a_name",), "carries no stable name"),
        }
        for arm, (broken, expected) in sorted(arms.items()):
            with self.subTest(arm=arm):
                problems = capability_problems((CAPABILITY_LIST[0], broken), self.names)
                named = "\n".join(problems)
                self.assertTrue(problems, "the arm %r went green" % arm)
                self.assertIn(expected, named, named)


if __name__ == "__main__":
    unittest.main(verbosity=2)
