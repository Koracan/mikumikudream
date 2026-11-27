#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 这一整个模块只判属性面板上外部親那一行与它的弹窗：那一行只列绑着的帧、没绑着时整段不出现，菜单行把
# 弹窗的命令发出去；绑定、解绑、删键各是一次算子调用、各一格撤销。
"""属性面板上的外部親只剩一行：这个节点绑着的帧。

绑、解、删都在「编辑 -> 外部親」的弹窗里：弹窗把「选中的节点在这一帧、拿哪个模型哪根当父、做哪一次写」算成一条纯函数
（plan），判据直接 import 它；作用的仍是外部的 external_parent 算子，所以每一次都是一格撤销。解绑写的是「从这一帧起什么
都不挂」的记录，删键把这一帧的记录整条拿掉、上一条记录继续持有——这两件事在面板那一行上都读作「这一帧不是绑着的帧」。
"""
import json
import os
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root                                     # noqa: E402
from control_port_support import Port, run_cli, run_code  # noqa: E402
from gui_shell_support import gui_environment       # noqa: E402

TMP = tmp_root.tmp_dir("t165-the-cell-in-the-window")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
PROP = os.path.join(FIXTURES, "single-leg-ik.pmx")
FIGURE = os.path.join(FIXTURES, "arms-without-ik.pmx")
MARK = "[T165] "
#   绑定点是道具那一侧的根骨：目标模型是另一份模型，绑到它的手上。
NODE = "\u5168\u3066\u306e\u89aa"
HAND = "\u5de6\u624b\u9996"
CENTER = "\u30bb\u30f3\u30bf\u30fc"
FIRST_FRAME = 0
NINE = 9
NINETEEN = 19
TWENTY_FIVE = 25
THIRTY = 30
HANGING_MODEL = "#1"
TARGET_MODEL = "#2"
#   只在被绑那一份模型里有的骨：它们绝不该出现在候选里。
OWN_ONLY_BONES = ("\u5168\u3066\u306e\u89aa", "\u5de6\u3064\u307e\u5148")
MENU_ROW = "mmdm_action_external_parent"
GUARD_SENTENCE = "nobody could answer it"
NO_WINDOW_SENTENCE = "has no window, so no external parent dialog can stand on one"
DISMISSED_SENTENCE = "the external parent dialog was not answered"

#   几条请求共用同一批读法：调一次算子、逼一次发布、读面板那一行、读弹窗的纯函数、按骨名选一行。一格撤销要跨请求才看得
#   出来（一段脚本自己是一层，层在脚本收尾时才进历史），所以每一段都把开头那一眼的深度写下来，判据拿相邻两段比。
HELPERS = r"""
import json
import os
import sys

_scripts = os.path.join(os.path.dirname(sys.executable), "python_scripts")
if _scripts not in sys.path:
    sys.path.insert(0, _scripts)
import mmdm
import mmdm_external_parent_dialog
from PySide6.QtCore import QObject
from PySide6.QtGui import QGuiApplication

MARK = __MARK__
NODE = __NODE__
HAND = __HAND__
CENTER = __CENTER__
HANGING = __HANGING_MODEL__
TARGET = __TARGET_MODEL__
MENU = __MENU_ROW__


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": True, "data": answer.get("data"), "error": answer.get("error") or ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None, "text": str(exc)[:800],
                "error": (held or {}).get("error") if isinstance(held, dict) else None}


_real_invoke = mmdm.invoke_operator


def recording():
    #   One call list for the row's own command, so a criterion can say that a row which reached the dialog called
    #   nothing when nobody could answer it.
    seen = []

    def watched(name, **params):
        seen.append(name)
        return _real_invoke(name, **params)

    mmdm.invoke_operator = watched
    return seen


def stop_recording():
    mmdm.invoke_operator = _real_invoke


def widgets():
    call("refresh_widgets")
    return call("widgets")["data"] or {}


def panel_line():
    return (widgets().get("properties") or {}).get("external_parent") or {}


def cell_reading():
    return (call("properties").get("data") or {}).get("external_parent") or {}


def node_reading():
    for row in (call("external_parents", model=HANGING).get("data") or {}).get("nodes") or []:
        if row.get("node") == NODE:
            return row
    return {}


def state():
    return call("state")["data"] or {}


def depth():
    #   One layer per write is the depth; undo and redo move the cursor over the layers already there.
    return {"identity": state().get("edit_identity"), "undo": state().get("undo_depth"),
            "cursor": state().get("undo_cursor")}


def row_identity(kind, name):
    for row in (call("row_model").get("data") or {}).get("rows") or []:
        if row.get("kind") == kind and row.get("name") == name:
            return row.get("identity")
    return ""


def named(name):
    scene = QGuiApplication.topLevelWindows()[0]
    return scene.findChild(QObject, name)


def the_menu_row():
    row = named(MENU)
    if row is None:
        return None
    return {"text": str(row.property("text")), "tip": str(row.property("toolTip")),
            "reason": str(row.property("reason")), "enabled": bool(row.property("enabled"))}


def the_line_box():
    for cell in (widgets().get("properties_scroll") or {}).get("cells") or []:
        if cell.get("component") == "external_parent_records":
            return cell
    return {}


def line():
    return {"panel": panel_line(), "box": the_line_box(), "cell": cell_reading(), "node": node_reading()}


def select_the_node():
    call("set_frame", frame=__FRAME__)
    return call("select_row", row=row_identity("bone", NODE))


def a_write(node, frame, **target):
    params = {"node": node, "frame": frame, "model": HANGING}
    params.update(target)
    return call("external_parent", **params)


def plans(cell):
    out = {}
    for name, model, bone in (("bind", TARGET, HAND), ("unbind", None, None), ("delete", None, None)):
        params, problem = mmdm_external_parent_dialog.plan(cell, model, bone, name)
        out[name] = {"params": params, "problem": problem}
    params, problem = mmdm_external_parent_dialog.plan(cell, TARGET, None, "bind")
    out["no_bone"] = {"params": params, "problem": problem}
    out["state"] = mmdm_external_parent_dialog.state_of(cell)
    return out
"""

#   一、场景立起来、选中道具那一侧的根骨：面板上没有外部親这一行（没绑着），菜单行是可用的，弹窗的模型下拉只有别的那份模型。
SESSION = HELPERS + r"""
call("new_project")
call("switch_physics", on=False)
call("add_model", path=__PROP__)
call("add_model", path=__FIGURE__)
out = {"before": depth(), "selected": select_the_node()}
out["line"] = line()
out["models"] = [one.get("model") for one in out["line"]["cell"].get("models") or []]
out["bones"] = call("external_parent_targets", model=TARGET)["data"]["bones"]
out["plans"] = plans(out["line"]["cell"])
out["menu"] = the_menu_row()
out["gone_controls"] = {name: named("mmdm_prop_external_parent_" + name)
                        for name in ("state", "model", "bone", "bind", "unbind", "label")}
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

#   二、没选中节点（这一份模型只被选中自己）：面板那一行不出现，菜单行置灰，并说得出为什么。
NOTHING_SELECTED = HELPERS + r"""
call("select_model")
out = {"before": depth(), "line": line(), "menu": the_menu_row()}
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

#   三、选中一根 IK 链解着的骨：它不能被这一格索引，菜单行置灰，理由说的是 IK。
IK_BONE = HELPERS + r"""
out = {"before": depth(), "found": []}
for bone in call("external_parent_targets", model=HANGING)["data"]["bones"]:
    identity = row_identity("bone", bone)
    if not identity:
        continue
    call("select_row", row=identity)
    cell = cell_reading()
    if cell.get("selected"):
        continue
    out["found"].append({"bone": bone, "problem": cell.get("problem") or "", "line": line(),
                         "menu": the_menu_row()})
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

#   四、第 0 帧绑到左手、第 9 帧绑到センター：面板那一行列出它绑着的帧，弹窗的 plan 把两次都算成带目标的一次调用。
BIND_FIRST = HELPERS + r"""
out = {"before": depth(), "selected": select_the_node()}
out["write"] = a_write(NODE, __FRAME__, target_model=TARGET, target_bone=HAND)
out["line"] = line()
out["plans"] = plans(cell_reading())
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

BIND_NINE = HELPERS + r"""
call("set_frame", frame=__NINE__)
out = {"before": depth(), "cell": cell_reading()}
out["write"] = a_write(NODE, __NINE__, target_model=TARGET, target_bone=CENTER)
out["line"] = line()
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

UNDO_NINE = HELPERS + r"""
out = {"before": depth()}
out["undone"] = call("undo")
out["line"] = line()
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

REDO_NINE = HELPERS + r"""
out = {"before": depth()}
out["redone"] = call("redo")
out["line"] = line()
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

#   五、第 19 帧解绑：这一帧的记录还在（external_parents 说得出来），但它不是绑着的帧，面板那一行整段不出现。
UNBIND_NINETEEN = HELPERS + r"""
call("set_frame", frame=__NINETEEN__)
out = {"before": depth(), "cell": cell_reading()}
out["write"] = a_write(NODE, __NINETEEN__)
out["line"] = line()
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

UNDO_UNBIND = HELPERS + r"""
out = {"before": depth()}
out["undone"] = call("undo")
out["line"] = line()
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

REDO_UNBIND = HELPERS + r"""
out = {"before": depth()}
out["redone"] = call("redo")
out["line"] = line()
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

#   六、第 19 帧的记录整条删掉：这一帧回落到第 9 帧那条记录（センター），面板那一行又出现，而 19 这个数字不出现。
DELETE_NINETEEN = HELPERS + r"""
out = {"before": depth(), "cell": cell_reading()}
out["write"] = a_write(NODE, __NINETEEN__, delete=True)
out["line"] = line()
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

UNDO_DELETE = HELPERS + r"""
out = {"before": depth()}
out["undone"] = call("undo")
out["line"] = line()
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

REDO_DELETE = HELPERS + r"""
out = {"before": depth()}
out["redone"] = call("redo")
out["line"] = line()
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

#   七、删键与目标参数同时给：具名拒绝，一个字节都不写（编辑身份不动）。
DELETE_WITH_A_TARGET = HELPERS + r"""
out = {"before": depth(), "before_cell": cell_reading()}
out["answer"] = a_write(NODE, __NINE__, target_model=TARGET, target_bone=HAND, delete=True)
out["after"] = depth()
out["line"] = line()
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

#   八、第 25 帧解绑、第 30 帧重新绑到左手：那条解除记录留在轨上，但它不是绑着的帧，记录行里 25 不出现。
UNBIND_TWENTY_FIVE = HELPERS + r"""
call("set_frame", frame=__TWENTY_FIVE__)
out = {"before": depth(), "cell": cell_reading()}
out["write"] = a_write(NODE, __TWENTY_FIVE__)
out["after"] = cell_reading()
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

BIND_THIRTY = HELPERS + r"""
call("set_frame", frame=__THIRTY__)
out = {"before": depth(), "cell": cell_reading()}
out["write"] = a_write(NODE, __THIRTY__, target_model=TARGET, target_bone=HAND)
out["line"] = line()
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

#   九、目标模型被删掉：弹窗读作第三态（目标已不存在），面板那一行仍然在（它绑着的是一个不在了的目标）。
DELETE_TARGET = HELPERS + r"""
out = {"before": depth()}
out["delete"] = call("delete_model", model=TARGET)
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

READ_TARGET_GONE = HELPERS + r"""
call("set_frame", frame=__NINE__)
out = {"before": depth(), "cell": cell_reading(), "line": line(),
       "state": mmdm_external_parent_dialog.state_of(cell_reading())}
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

UNDO_TARGET_GONE = HELPERS + r"""
out = {"before": depth()}
out["undone"] = call("undo")
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

READ_TARGET_BACK = HELPERS + r"""
call("set_frame", frame=__NINE__)
out = {"cell": cell_reading(), "state": mmdm_external_parent_dialog.state_of(cell_reading())}
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

#   十、菜单行把命令发出去：离屏平台上没人能回答，于是具名拒绝、一次算子都没调。
MENU_SENDS_THE_COMMAND = HELPERS + r"""
out = {"before": depth(), "selected": select_the_node(), "menu": the_menu_row()}
seen = recording()
row = named(MENU)
row.trigger(None)
stop_recording()
out["called"] = seen
out["menu_after"] = the_menu_row()
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

#   十一、没有窗口的宿主：这一段脚本不站在任何窗口上，弹窗按名字拒绝，也不调任何算子。
WINDOWLESS_DRIVER = r"""
import json
import os
import sys

_scripts = os.path.join(os.path.dirname(sys.executable), "python_scripts")
if _scripts not in sys.path:
    sys.path.insert(0, _scripts)
import mmdm
import mmdm_external_parent_dialog

MARK = __MARK__
NODE = __NODE__

mmdm.invoke_operator("new_project")
mmdm.invoke_operator("add_model", path=__PROP__)
for row in mmdm.invoke_operator("row_model")["data"]["rows"]:
    if row.get("kind") == "bone" and row.get("name") == NODE:
        mmdm.invoke_operator("select_row", row=row["identity"])
        break
called = []
_real = mmdm.invoke_operator


def watched(name, **params):
    called.append(name)
    return _real(name, **params)


mmdm.invoke_operator = watched
print(MARK + json.dumps({"decision": mmdm_external_parent_dialog.ask(), "called": called}, ensure_ascii=False))
"""

REQUESTS = (
    ("session", SESSION),
    ("nothing_selected", NOTHING_SELECTED),
    ("ik_bone", IK_BONE),
    ("bind_first", BIND_FIRST),
    ("bind_nine", BIND_NINE),
    ("undo_nine", UNDO_NINE),
    ("redo_nine", REDO_NINE),
    ("unbind_nineteen", UNBIND_NINETEEN),
    ("undo_unbind", UNDO_UNBIND),
    ("redo_unbind", REDO_UNBIND),
    ("delete_nineteen", DELETE_NINETEEN),
    ("undo_delete", UNDO_DELETE),
    ("redo_delete", REDO_DELETE),
    ("delete_with_a_target", DELETE_WITH_A_TARGET),
    ("unbind_twenty_five", UNBIND_TWENTY_FIVE),
    ("bind_thirty", BIND_THIRTY),
    ("delete_target", DELETE_TARGET),
    ("read_target_gone", READ_TARGET_GONE),
    ("undo_target_gone", UNDO_TARGET_GONE),
    ("read_target_back", READ_TARGET_BACK),
    ("menu", MENU_SENDS_THE_COMMAND),
)


def fold(value, limit=900):
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)
    return " / ".join(line.strip() for line in text.splitlines() if line.strip())[:limit]


def the_script(script):
    return (script.replace("__PROP__", repr(PROP)).replace("__FIGURE__", repr(FIGURE))
            .replace("__MARK__", repr(MARK)).replace("__NODE__", repr(NODE))
            .replace("__HAND__", repr(HAND)).replace("__CENTER__", repr(CENTER))
            .replace("__FRAME__", str(FIRST_FRAME)).replace("__NINE__", str(NINE))
            .replace("__NINETEEN__", str(NINETEEN)).replace("__TWENTY_FIVE__", str(TWENTY_FIVE))
            .replace("__THIRTY__", str(THIRTY))
            .replace("__HANGING_MODEL__", repr(HANGING_MODEL)).replace("__TARGET_MODEL__", repr(TARGET_MODEL))
            .replace("__MENU_ROW__", repr(MENU_ROW)))


def a_reading(answer):
    for line in (answer.get("stdout") or "").splitlines():
        if line.startswith(MARK):
            return json.loads(line[len(MARK):])
    return None


class TheLineInTheWindowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        exe_dir = os.path.dirname(os.path.abspath(gui_environment().exe))
        cls.host = Port(label="t165-the-cell-in-the-window", env={"MMDM_DATA_DIR": exe_dir})
        cls.answers = {}
        for name, script in REQUESTS:
            answer = run_code(cls.host.port, the_script(script))
            cls.answers[name] = (answer, a_reading(answer))

    @classmethod
    def tearDownClass(cls):
        cls.host.close()

    def read(self, name):
        answer, reading = self.answers[name]
        self.assertEqual(answer.get("status"), "ok", fold(answer))
        self.assertIsNotNone(reading, "脚本没有打出读数那一行: %s" % fold(answer))
        return reading

    def assert_one_layer(self, written, after, message):
        """一次写进历史一格：这一层在它收尾后的下一段读到的深度里正好多一格。"""
        self.assertEqual(after["before"]["undo"], written["before"]["undo"] + 1,
                         "%s（一格撤销）: %s / %s" % (message, fold(written["before"]), fold(after["before"])))

    def assert_one_move_back(self, before_undo, after_undo, message):
        self.assertEqual(after_undo["before"]["undo"], before_undo["before"]["undo"],
                         "%s（撤销不加层）: %s / %s" % (message, fold(before_undo["before"]), fold(after_undo["before"])))
        self.assertEqual(after_undo["before"]["cursor"], before_undo["before"]["cursor"] - 1,
                         "%s（走回一格）: %s / %s" % (message, fold(before_undo["before"]), fold(after_undo["before"])))

    def assert_the_line_is_gone(self, line, message):
        panel = line["panel"]
        self.assertIs(panel.get("shown"), False, "%s: %s" % (message, fold(panel)))
        self.assertEqual(panel.get("records"), "", "%s: %s" % (message, fold(panel)))
        box = line["box"]
        self.assertIs(box.get("visible"), False, "%s: %s" % (message, fold(box)))
        self.assertEqual(box.get("height"), 0, "%s: %s" % (message, fold(box)))

    def assert_the_line_lists(self, line, frames, message):
        panel = line["panel"]
        self.assertIs(panel.get("shown"), True, "%s: %s" % (message, fold(panel)))
        self.assertEqual(panel.get("frames"), frames, "%s: %s" % (message, fold(panel)))
        self.assertTrue(panel.get("records"), "%s: %s" % (message, fold(panel)))
        for frame in frames:
            self.assertIn(str(frame), panel.get("records") or "", "%s: %s" % (message, fold(panel)))
        box = line["box"]
        self.assertIs(box.get("visible"), True, "%s: %s" % (message, fold(box)))
        self.assertGreater(box.get("height", 0), 0, "%s: %s" % (message, fold(box)))

    def test_the_line_is_not_on_the_panel_until_the_node_is_bound(self):
        reading = self.read("session")
        self.assertTrue(reading["selected"].get("ok"), fold(reading["selected"]))
        line = reading["line"]
        self.assertIs(line["cell"].get("selected"), True, fold(line["cell"]))
        self.assertIs(line["cell"].get("bound"), False, fold(line["cell"]))
        self.assertIs(line["cell"].get("has_record"), False, fold(line["cell"]))
        self.assertEqual(line["cell"].get("bindings"), [], fold(line["cell"]))
        self.assert_the_line_is_gone(line, "没绑着的时候面板上不该有外部親这一行")
        self.assertIs(line["panel"].get("selected"), True,
                      "选中的是一根能索引记录的骨，菜单行就该是可用的: %s" % fold(line["panel"]))
        menu = reading["menu"]
        self.assertIsNotNone(menu, "编辑菜单里没有 mmdm_action_external_parent 这一行")
        self.assertIs(menu.get("enabled"), True, "选中能绑的骨时这一行该是可用的: %s" % fold(menu))
        self.assertEqual(menu.get("reason"), "", "可用的时候没有理由: %s" % fold(menu))
        self.assertNotEqual(menu.get("text"), "action.external_parent",
                            "这一行的字没从文案表里来: %s" % fold(menu))
        for name, item in (reading["gone_controls"] or {}).items():
            self.assertIsNone(item, "面板上还留着 external_parent_%s 这个控件: %r" % (name, item))
        print("%s session: %r" % (MARK, reading["line"]["panel"]))

    def test_the_candidates_are_the_other_model_and_its_bones(self):
        reading = self.read("session")
        self.assertEqual(reading["models"], [TARGET_MODEL],
                         "候选只列别的那一份模型: %s" % fold(reading["models"]))
        bones = reading["bones"] or []
        self.assertIn(HAND, bones, "它的骨表里就有可当父的那一根: %s" % fold(bones))
        self.assertIn(CENTER, bones, fold(bones))
        for bone in OWN_ONLY_BONES:
            self.assertNotIn(bone, bones, "本模型自己的骨不该出现在候选里: %s" % fold(bones))

    def test_the_dialog_plans_one_write_per_click(self):
        idle = self.read("session")["plans"]
        self.assertIsNone(idle["unbind"]["params"],
                          "没绑着的时候「解」没有可解的: %s" % fold(idle["unbind"]))
        self.assertEqual(idle["unbind"]["problem"], "dialog.external-parent.problem.not-bound",
                         fold(idle["unbind"]))
        self.assertIsNone(idle["delete"]["params"],
                          "这一帧没有记录，删键就没有可删的: %s" % fold(idle["delete"]))
        self.assertEqual(idle["delete"]["problem"], "dialog.external-parent.problem.no-record",
                         fold(idle["delete"]))
        self.assertEqual(idle["no_bone"]["problem"], "dialog.external-parent.problem.no-target",
                         "没选骨就没有目标: %s" % fold(idle["no_bone"]))
        self.assertEqual(idle["state"], ["dialog.external-parent.state.unbound", []],
                         "没绑着的时候弹窗说的是「没有绑」: %s" % fold(idle["state"]))
        bound = self.read("bind_first")["plans"]
        self.assertEqual(bound["bind"]["params"],
                         {"node": NODE, "frame": FIRST_FRAME, "model": HANGING_MODEL,
                          "target_model": TARGET_MODEL, "target_bone": HAND},
                         "「绑」算出来的调用不是一次带目标的 external_parent: %s" % fold(bound["bind"]))
        self.assertIsNone(bound["bind"]["problem"], fold(bound["bind"]))
        self.assertEqual(bound["unbind"]["params"],
                         {"node": NODE, "frame": FIRST_FRAME, "model": HANGING_MODEL},
                         "「解」写的是不带目标的那条记录: %s" % fold(bound["unbind"]))
        self.assertIsNone(bound["unbind"]["problem"], fold(bound["unbind"]))
        self.assertEqual(bound["delete"]["params"],
                         {"node": NODE, "frame": FIRST_FRAME, "model": HANGING_MODEL, "delete": True},
                         "「删」把这一帧的记录整条拿掉、不写目标: %s" % fold(bound["delete"]))
        self.assertIsNone(bound["delete"]["problem"], fold(bound["delete"]))
        self.assertEqual(bound["state"], ["dialog.external-parent.state.bound", [TARGET_MODEL, HAND]],
                         "绑着的时候弹窗说的是绑到谁: %s" % fold(bound["state"]))

    def test_a_selection_that_cannot_carry_a_record_greys_the_row_and_says_why(self):
        idle = self.read("nothing_selected")
        self.assert_the_line_is_gone(idle["line"], "没选中节点时面板上没有这一行")
        self.assertIs(idle["line"]["cell"].get("selected"), False, fold(idle["line"]["cell"]))
        menu = idle["menu"]
        self.assertIs(menu.get("enabled"), False, "没选中节点时菜单行该置灰: %s" % fold(menu))
        self.assertIn("selected", menu.get("reason") or "",
                      "置灰时要说得出为什么（这里是一句「没有选中」）: %s" % fold(menu))
        self.assertEqual(menu.get("reason"), idle["line"]["cell"].get("problem"),
                         "菜单行的理由与这一格的读数该是同一句话: %s" % fold(idle))
        ik = self.read("ik_bone")
        self.assertTrue(ik["found"], "这份模型里没有一根 IK 链解着的骨，这一臂判不了什么")
        for one in ik["found"]:
            self.assertIs(one["line"]["cell"].get("selected"), False, fold(one))
            self.assertIs(one["menu"].get("enabled"), False,
                          "%s 是 IK 链解着的骨，菜单行该置灰: %s" % (one["bone"], fold(one["menu"])))
            self.assertEqual(one["menu"].get("reason"), one["line"]["cell"].get("problem"), fold(one))
            self.assertIn("IK chain", one["line"]["cell"].get("problem") or "",
                          "置灰的理由该说的是 IK 链: %s" % fold(one))
        print("%s ik: %r" % (MARK, [one["bone"] for one in ik["found"]]))

    def test_the_line_lists_the_frames_it_is_bound_on(self):
        first = self.read("bind_first")
        self.assertIs(first["write"].get("ok"), True, fold(first["write"]))
        self.assertIs(first["line"]["cell"].get("bound"), True, fold(first["line"]["cell"]))
        self.assert_the_line_lists(first["line"], [FIRST_FRAME], "绑了第 0 帧，面板那一行就列出它")
        nine = self.read("bind_nine")
        self.assert_one_layer(first, nine, "绑一次进历史一格")
        self.assertIs(nine["write"].get("ok"), True, fold(nine["write"]))
        cell = nine["line"]["cell"]
        self.assertIs(cell.get("bound"), True, fold(cell))
        self.assertEqual(cell.get("target_bone"), CENTER, "第 9 帧绑的是センター: %s" % fold(cell))
        self.assert_the_line_lists(nine["line"], [FIRST_FRAME, NINE], "两帧都绑着，那一行列出两帧")

    def test_one_undo_takes_one_binding_back(self):
        bound = self.read("bind_nine")
        undone = self.read("undo_nine")
        self.assertIs(undone["undone"].get("ok"), True, fold(undone["undone"]))
        self.assert_one_layer(bound, undone, "绑第 9 帧进历史一格")
        cell = undone["line"]["cell"]
        self.assertEqual(cell.get("target_bone"), HAND, "撤销第 9 帧的绑定，它就回落到第 0 帧那条记录: %s" % fold(cell))
        self.assert_the_line_lists(undone["line"], [FIRST_FRAME], fold(cell))
        redone = self.read("redo_nine")
        self.assertIs(redone["redone"].get("ok"), True, fold(redone["redone"]))
        self.assert_one_move_back(undone, redone, "撤销走回一格")
        self.assertEqual(redone["line"]["cell"].get("target_bone"), CENTER, fold(redone["line"]["cell"]))
        self.assert_the_line_lists(redone["line"], [FIRST_FRAME, NINE], fold(redone["line"]["cell"]))

    def test_an_unbind_hides_the_whole_line_and_is_one_step(self):
        redone = self.read("redo_nine")
        reading = self.read("unbind_nineteen")
        self.assert_one_layer(reading, self.read("undo_unbind"), "解一次进历史一格")
        self.assertIs(reading["write"].get("ok"), True, fold(reading["write"]))
        cell = reading["line"]["cell"]
        self.assertIs(cell.get("bound"), False, "解开之后这一帧读的是没有绑: %s" % fold(cell))
        self.assertIs(cell.get("has_record"), True, "「解」写的是这一帧的那条记录: %s" % fold(cell))
        self.assertEqual(cell.get("bindings"), [FIRST_FRAME, NINE], "解除记录不是绑着的帧: %s" % fold(cell))
        self.assert_the_line_is_gone(reading["line"], "解开之后面板上外部親这一整段都不出现")
        track = reading["line"]["node"]
        self.assertIn(NINETEEN, track.get("records") or [],
                      "轨上确实有第 19 帧那条记录（external_parents 说的是轨的事实）: %s" % fold(track))
        self.assertNotIn("19", reading["line"]["panel"].get("records") or "", fold(reading["line"]["panel"]))
        undone = self.read("undo_unbind")
        self.assertIs(undone["undone"].get("ok"), True, fold(undone["undone"]))
        self.assert_one_move_back(undone, self.read("redo_unbind"), "撤销解绑走回一格")
        self.assert_the_line_lists(undone["line"], [FIRST_FRAME, NINE], "撤销解绑，那一行又回来")
        self.assertEqual(undone["line"]["cell"].get("target_bone"), CENTER, fold(undone["line"]["cell"]))

    def test_the_unbind_lives_on_one_layer(self):
        reading = self.read("unbind_nineteen")
        undone = self.read("undo_unbind")
        redone = self.read("redo_unbind")
        self.assertIs(redone["redone"].get("ok"), True, fold(redone["redone"]))
        self.assert_one_move_back(undone, redone, "重做把游标放回那一格")
        self.assert_the_line_is_gone(redone["line"], "重做解绑，这一整段又不出现")
        self.assertIs(redone["line"]["cell"].get("has_record"), True, fold(redone["line"]["cell"]))

    def test_a_delete_hands_the_frame_back_and_never_counts_in_the_line(self):
        unbound = self.read("redo_unbind")
        reading = self.read("delete_nineteen")
        self.assertEqual(reading["before"]["undo"], unbound["before"]["undo"],
                         "重做不加层: %s / %s" % (fold(unbound["before"]), fold(reading["before"])))
        self.assertIs(reading["write"].get("ok"), True, fold(reading["write"]))
        self.assertIs((reading["write"].get("data") or {}).get("deleted"), True,
                      "这一次说的是「拿掉了」: %s" % fold(reading["write"]))
        cell = reading["line"]["cell"]
        self.assertIs(cell.get("bound"), True, "删掉第 19 帧的记录，这一帧回落到第 9 帧那条: %s" % fold(cell))
        self.assertEqual(cell.get("target_bone"), CENTER, fold(cell))
        self.assertIs(cell.get("has_record"), False, "这一帧的记录整条没了: %s" % fold(cell))
        self.assertEqual(cell.get("bindings"), [FIRST_FRAME, NINE], fold(cell))
        self.assert_the_line_lists(reading["line"], [FIRST_FRAME, NINE], "删掉之后那一行又出现")
        self.assertNotIn(NINETEEN, reading["line"]["node"].get("records") or [],
                         "删掉的那一帧不在轨上了: %s" % fold(reading["line"]["node"]))
        self.assertNotIn("19", reading["line"]["panel"].get("records") or "", fold(reading["line"]["panel"]))
        undone = self.read("undo_delete")
        self.assert_one_layer(reading, undone, "删一次进历史一格")
        self.assertIs(undone["undone"].get("ok"), True, fold(undone["undone"]))
        self.assertIs(undone["line"]["cell"].get("has_record"), True,
                      "撤销删键，那条空记录又回来: %s" % fold(undone["line"]["cell"]))
        self.assertIs(undone["line"]["cell"].get("bound"), False, fold(undone["line"]["cell"]))
        self.assert_the_line_is_gone(undone["line"], "撤销删键之后这一帧又没有绑，整段不出现")
        redone = self.read("redo_delete")
        self.assert_one_move_back(undone, redone, "重做删键把游标放回那一格")
        self.assert_the_line_lists(redone["line"], [FIRST_FRAME, NINE], fold(redone["line"]))

    def test_an_unbind_record_never_counts_as_a_bound_frame(self):
        reading = self.read("bind_thirty")
        self.assertIs(reading["write"].get("ok"), True, fold(reading["write"]))
        cell = reading["line"]["cell"]
        self.assertEqual(cell.get("bindings"), [FIRST_FRAME, NINE, THIRTY],
                         "轨上那条解除记录（第 25 帧）不是绑着的帧: %s" % fold(cell))
        self.assert_the_line_lists(reading["line"], [FIRST_FRAME, NINE, THIRTY],
                                   "记录行只列它绑着的帧")
        self.assertNotIn("25", reading["line"]["panel"].get("records") or "",
                         "解绑过的那一帧不该出现在绑定记录里: %s" % fold(reading["line"]["panel"]))
        self.assertEqual(reading["line"]["node"].get("records"),
                         [FIRST_FRAME, NINE, TWENTY_FIVE, THIRTY],
                         "external_parents 说的是这条轨在哪些帧有记录（含那条解除记录）: %s"
                         % fold(reading["line"]["node"]))

    def test_a_delete_that_names_a_target_is_refused_and_writes_nothing(self):
        reading = self.read("delete_with_a_target")
        answer = reading["answer"]
        self.assertIs(answer.get("ok"), False, "删键与目标参数同时给该被拒: %s" % fold(answer))
        said = (answer.get("error") or "") + (answer.get("text") or "")
        self.assertIn("delete", said, fold(said))
        self.assertIn("target", said, fold(said))
        self.assertEqual(reading["after"]["identity"], reading["before"]["identity"],
                         "被拒的删键一个字节都不该写（编辑身份不动）: %s / %s"
                         % (fold(reading["before"]), fold(reading["after"])))
        self.assertEqual(reading["line"]["cell"], reading["before_cell"], fold(reading["line"]["cell"]))
        self.assert_the_line_lists(reading["line"], [FIRST_FRAME, NINE],
                                   "被拒之后那一行还是它原来的样子")
        next_arm = self.read("unbind_twenty_five")
        self.assertEqual(next_arm["before"]["undo"], reading["before"]["undo"],
                         "被拒的删键不进历史: %s / %s" % (fold(reading["before"]), fold(next_arm["before"])))
        self.assertEqual(next_arm["before"]["cursor"], reading["before"]["cursor"], fold(next_arm["before"]))

    def test_a_target_that_is_gone_reads_as_the_third_state(self):
        reading = self.read("read_target_gone")
        cell = reading["cell"]
        self.assertIs(cell.get("bound"), True, "目标没了，节点仍然绑着那个目标: %s" % fold(cell))
        self.assertIs(cell.get("alive"), False, fold(cell))
        self.assertEqual(reading["state"], ["dialog.external-parent.state.dead", [TARGET_MODEL, CENTER]],
                         "弹窗读作第三态（目标已不存在）: %s" % fold(reading["state"]))
        self.assertIs(reading["line"]["panel"].get("shown"), True,
                      "绑着一个不在了的目标，那一行仍然在: %s" % fold(reading["line"]["panel"]))
        back = self.read("read_target_back")
        self.assertIs(back["cell"].get("alive"), True, fold(back["cell"]))
        self.assertEqual(back["state"][0], "dialog.external-parent.state.bound",
                         "撤销之后又读作绑着: %s" % fold(back["state"]))

    def test_the_dialog_refuses_by_name_where_no_window_stands(self):
        driver = os.path.join(TMP, "the-windowless-dialog.py")
        with open(driver, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(the_script(WINDOWLESS_DRIVER))
        proc = run_cli("python", driver, env=dict(os.environ))
        said = (proc.stdout or "") + (proc.stderr or "")
        self.assertEqual(proc.returncode, 0, "没有窗口的宿主上这一段该自己收尾: %s" % fold(said))
        reading = None
        for line in (proc.stdout or "").splitlines():
            if line.startswith(MARK):
                reading = json.loads(line[len(MARK):])
        self.assertIsNotNone(reading, "驱动脚本没有打出读数那一行: %s" % fold(said))
        self.assertIsNone(reading["decision"], "没有窗口时弹窗不该给出任何决定: %r" % (reading,))
        self.assertEqual(reading["called"], [],
                         "没有窗口时不该调任何算子: %s" % fold(reading["called"]))
        self.assertIn(NO_WINDOW_SENTENCE, said,
                      "没有窗口时弹窗该按名字拒绝: %s" % fold(said))

    def test_the_edit_row_sends_its_command_and_calls_nothing_when_nobody_can_answer(self):
        reading = self.read("menu")
        self.assertIs(reading["menu"].get("enabled"), True, fold(reading["menu"]))
        self.assertEqual(reading["called"], [],
                         "离屏平台上没人能回答，这一行不该调任何算子: %s" % fold(reading["called"]))
        time.sleep(0.3)
        lines = [line.strip() for line in (self.host.lines or []) if line.strip()]
        self.assertTrue(any(GUARD_SENTENCE in line for line in lines),
                        "菜单行没有走到弹窗的离屏拒绝: %s" % fold(lines[-40:]))
        self.assertTrue(any(DISMISSED_SENTENCE in line for line in lines),
                        "菜单行没有走到那段脚本: %s" % fold(lines[-40:]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
