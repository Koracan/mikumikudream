#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""能力清单（票 09）：用户在窗口里能做的**改动**，逐条对到一条算子名。

这一条只判一件事，但判得很硬：**清单里每一条点名的算子，都必须真的在产品的机读出口里**
（`--api-json` 的 `operators`；取数口只有一处，tests/api_json_support）。出口读**两份**：没有窗口
那一版的（会话那一侧的名字）与有窗口那一版的（界面层那一侧的名字只住在链接了那一层的程序里），
对账按两份的并集走 —— 算子面这一块不分层，而"这一版有哪些算子"由链接期拼出来的注册表说话。
缺一条 ⇒ 红，并点名是清单里的哪一行（稳定名 + 算子名 + 那一句说明）。于是「窗口里能做出来的每一件
改动，都有一条算子名能做出来」这句话不再是可宣布的，而是逐条可读的。

清单的形状 —— 一行三格：

    (用户看得见的那件事的稳定名, 算子名, 一句凭什么这两者是一件事的说明)

* **算子名只有一个来源：产品自己的机读出口。** 这一份不抄注册表、不解析 C++ 源码，于是「注册表里
  到底有没有这个名字」只由产品回答（注册表里那条声明与出口那一行是同一件事，见 ADR-0026）。
* **稳定名是这一份清单自己的名字**（`file.import_pmx` 这种点分写法）：产品那一侧被这一条读的
  事实只有算子名。清单里有几行没有对应的菜单项（时间轴的滑块、大纲的行、视口的那一下、属性面板那一格、
  手柄那两次拖拽、状态栏那一格语言开关、视口里那三条鼠标导航）—— 它们没有别处可借的稳定名，所以整张
  清单用同一套写法，不混两套词汇。
* **那句说明是给人读的。** 判据只判它在不在（一行没有说明的清单不是这一票要的形状），不判它怎么写
  —— 判措辞的判据会随改写变红，那不是产品的事。

判的还有三件事，都是清单自己的形状：稳定名不重复（同一件"事"写两行，读的人不知道说的是哪一件）、
每一格都非空、清单非空（空清单什么都没判）。

射程 —— 这条绿覆盖什么：

* 覆盖 **"用户在窗口里能做的改动"这一档**：装 / 存 / 导出、擦洗、选择、改姿态、打键、拖拽的产物
  （IK 接管 / 打键那一族）、撤销与重做、View 菜单上真的改会话的那几行（预览模式两项、物理 profile、
  重置物理），以及**看的方式**那一族（编辑器相机四条手势、面板与 dock 的显隐、界面语言 —— 票 08 起
  它们也是算子）。每一条都是"人点一下 / 拖一下 / 滚一下 / 敲一个数"能改出来的东西。
* 这条绿说的是：**清单里每一条，在（两份出口的并集里）都有一条同名的算子**。它不说：

  - 窗口里那条路真的走了那条算子 —— 那是 tests/test_146 的白名单与窗口路径那一族判的；
  - 出口里不在这张清单上的算子不该存在 —— 反向那一条不在本票射程（读数的 `state` / `log` /
    `digest`、探针才有的 `dump_bones`、评测算子那一族 `collapse` / `fk_to_ik` /
    `motion_delete_key` 都不在清单里，这条判据对它们一个字都不说；见 tests/test_124 与
    tests/test_146）；
  - 清单覆盖了**所有**算子 —— 它覆盖的是"改动"这一档，不是算子面。

**不覆盖的东西，逐样点名**（它们不是"用户在窗口里能做的改动"，所以不在这张清单上）：

* （票 08 之前这里有"视图状态"那一句：相机 / 面板 / 语言曾经不在清单上。它们现在**在** —— 它们改的
  仍然是"看的方式"（不进撤销栈、不进工程文件），而"不是编辑数据"不等于"不该有算子名"。）
* **帮助**（用法 / 关于）与**退出**（关窗那条流程，包括它问的那一次"存不存"）；
* **记账**：账行、上传账本与装配读数、播放那一拍、拒绝文案 —— 它们不改会话的任何一格。

反证（同一份判定函数喂坏输入必须红，每一条都真跑一遍）：
* 把某一条的算子名改掉 ⇒ 红，并点名那一行（清单那一侧）；
* 把出口里某一条算子的名字删掉 ⇒ 同一行红（产品那一侧看同一件事）；
* 清单清空 / 出口空 / 一行缺它的算子名或那一句说明 / 两行共用一个稳定名 ⇒ 红。
"""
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

#   算子名那一格的唯一取数口：产品自己的机读出口（读法只有一处：tests/api_json_support）。
from api_json_support import operator_face  # noqa: E402
#   窗口那个前端的起跑环境（Qt 的 bin 与那个 exe）：干净窗口冷启那一份账与它同一份来源。
from test_13_gui_shell import gui_environment  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t147-capability-list")

#   一行清单的样板：三格就是这一票要的形状（见模块 docstring）。三格按位置读，所以它对"一行坏行"
#   （格数不对 / 格不是字符串）也读得动 —— 那种行由判定函数点名，不在这里抛出去。
class Capability(tuple):
    """(用户看得见的那件事的稳定名, 算子名, 一句凭什么这两者是一件事的说明)。"""

    __slots__ = ()

    def __new__(cls, visible, operator, why):
        return tuple.__new__(cls, (visible, operator, why))

    visible = property(lambda self: self[0])
    operator = property(lambda self: self[1])
    why = property(lambda self: self[2])

    def renamed(self, operator):
        """同一行、换一个算子名（反证那一侧用的就是它）。"""
        return Capability(self.visible, operator, self.why)


#: 用户在窗口里能做的改动 -> 那一条算子。期望值是这一票的口径（"改动"这一档里人真能做的那些
#: 事），不是被测实现自己报出来的：所以它是手写的，逐条对出口的算子名。
#:
#: 归类与 spec A 的三条线一致：手势本身（按下 / 拖动 / 抬起）是输入，不在清单上；它的产物
#: （打键 / IK 接管）在。视图状态、帮助、退出、记账都不在（模块 docstring 里逐样点名了）。
CAPABILITY_LIST = (
    # ---- 装 / 存 / 导出：File 菜单那一列，每一行都是"一个文件进 / 出一个会话" ----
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
    # ---- 擦洗：游标那一格 ----
    Capability("timeline.scrub", "set_frame",
               "the timeline's slider and its frame / time fields move the session's cursor to a frame:"
               " set_frame moves that same cursor (the panel additionally runs the world so it can draw,"
               " which is the panel's own business)"),
    # ---- 选择：大纲、视口 ----
    Capability("outliner.bone_row", "select_bone",
               "clicking a bone row in the outliner selects that bone: select_bone takes the bone index"
               " and selects it"),
    Capability("outliner.model_row", "select_model",
               "clicking the outliner's first row selects the model itself instead of a bone:"
               " select_model is that selection with no bone in it"),
    Capability("viewport.click", "pick",
               "clicking a pixel of the viewport selects the bone under it, and a click that hits no bone"
               " clears the selection: pick takes that pixel pair and does exactly that"),
    # ---- 改姿态：属性面板那一格 ----
    Capability("properties.pose_field", "edit_pose",
               "typing a new number into a pose field of the properties panel changes that one pose"
               " component of the selected bone: edit_pose takes the component and the value and sets it"),
    # ---- 打键：菜单那一行，以及拖拽的产物 ----
    Capability("edit.keypose", "keypose",
               "the Edit menu's key row writes the pose the window is showing into a key at the frame it"
               " is showing: keypose takes the bone and the frame and writes that pose as a key"),
    Capability("viewport.drag_handle", "motion_set_key",
               "dragging a translate or rotate handle onto a bone writes that bone's transform at that"
               " frame: the drag is input, the write it produces is motion_set_key"),
    # ---- 拖拽的产物：IK 接管 ----
    Capability("viewport.grab_handle", "ik_takeover",
               "dragging a grab handle on an IK chain takes that frame over through the solver - the"
               " takeover marker is what makes a grab different from a plain drag: ik_takeover is the"
               " writer of that marker"),
    # ---- 撤销与重做 ----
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
    """一行清单的三格 -> (稳定名, 算子名, 说明)，各去掉两头空白。

    认不出形状的行（不是三个字符串那种元组）原样交回三个空串：那时它**就是**一行坏行，判据要红并
    点名它，而不是在解析里抛出去（抛出去会把"清单坏了"读成"这一次判不了"）。
    """
    try:
        visible, operator, why = row
    except (TypeError, ValueError):
        return "", "", ""
    return tuple(str(cell or "").strip() for cell in (visible, operator, why))


def capability_problems(capabilities, operator_names):
    """清单与出口的算子名逐条对账 -> [问题]（空 = 一致）。

    * **空清单** / **空出口**：红。那时这条判据什么都没判 —— 不是"窗口改不了什么"；
    * 每一行三格都要在（稳定名 / 算子名 / 那一句说明）：缺一格就点名那一行；
    * 稳定名不重复：同一件"事"写两行，读的人不知道说的是哪一件；
    * **算子名必须在出口里**：缺就点名那一行（这是这条判据的唯一一件产品事实）。
    """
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
    """清单里点名某条算子的那些行（反证要点名的那一行；一行都不多时就返回那一行）。"""
    capabilities = CAPABILITY_LIST if capabilities is None else capabilities
    return [row for row in capabilities if cells_of(row)[1] == operator]


class TheCapabilityListTest(unittest.TestCase):
    """窗口里的每一件改动，对到出口里的一条算子名。"""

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
        #   先证明这一趟真的读到了一张算子表：不然下面那句"都在"是空转的。
        self.assertGreaterEqual(len(self.names), 20,
                                "the exit reports only %d operator(s): the reading or the exit moved"
                                % len(self.names))
        self.assertIn("pick", self.names)

    def test_the_list_covers_the_change_tier(self):
        #   清单自己被掏空了也是红（那是"没人看"，不是"窗口改不了什么"）。
        self.assertGreaterEqual(len(CAPABILITY_LIST), MINIMUM_ROWS,
                                "the capability list has only %d row(s): a whole family of the change"
                                " tier is gone (view state / help / quit / bookkeeping are the only ones"
                                " that belong out of it)" % len(CAPABILITY_LIST))

    def test_every_row_names_an_operator_the_exit_reports(self):
        problems = capability_problems(CAPABILITY_LIST, self.names)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_an_empty_list_or_an_empty_exit_is_red(self):
        #   空集什么都没判（正控在上面那一条，这里判两个"空"的出口）。
        self.assertTrue(capability_problems((), self.names), "an empty capability list went green")
        self.assertTrue(capability_problems(CAPABILITY_LIST, ()), "an empty exit went green")

    def test_a_renamed_operator_is_red_and_names_that_line(self):
        """反证（清单那一侧）：把某一条的算子名改掉 ⇒ 红，并点名那一行。"""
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
        """反证（产品那一侧）：出口里没有那条算子的名字 ⇒ 同一行红（同一件事的另一面）。"""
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
        """反证（第三条）：一行缺它的算子名 / 缺那一句说明 / 与别人共用一个稳定名 ⇒ 红并点名。"""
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
