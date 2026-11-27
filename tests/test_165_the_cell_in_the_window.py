#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 这一整个模块只判属性面板上外部親那一格：三态、两格下拉的候选、绑与解各一格撤销，都是那一扇窗口
# 自己的面板、自己的下拉与自己的历史；没有窗口的宿主没有这一格。
"""属性面板上的外部親那一格：绑到另一份模型的一根骨、没有绑、目标已不存在这三态。

绑的是选中节点在那一帧的那条记录：一格下拉说模型、一格说骨，两格合起来列出别的模型与它们的骨（本模型的骨不在里面），
点一下「绑」是一次算子调用、一格撤销；点一下「解」写的是「从这一帧起什么都不挂」的那条记录，同样是一格撤销。目标模型
被删掉之后这一段仍然读得出来，读作第三态而不是「没绑过」。绑完再挪一点这个节点，这一格仍然读作绑着同一个目标。
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root                                     # noqa: E402
from control_port_support import Port, run_code     # noqa: E402

TMP = tmp_root.tmp_dir("t165-the-cell-in-the-window")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
PROP = os.path.join(FIXTURES, "single-leg-ik.pmx")
FIGURE = os.path.join(FIXTURES, "arms-without-ik.pmx")
MARK = "[T165] "
#   绑定点是道具那一侧的根骨：目标模型是另一份模型，绑到它的左手上。
NODE = "\u5168\u3066\u306e\u89aa"
HAND = "\u5de6\u624b\u9996"
CENTER = "\u30bb\u30f3\u30bf\u30fc"
FRAME = 0
HANGING_MODEL = "#1"
TARGET_MODEL = "#2"
#   只在被绑那一份模型里有的骨：它们绝不该出现在候选里。
OWN_ONLY_BONES = ("\u5168\u3066\u306e\u89aa", "\u5de6\u3064\u307e\u5148")
BIND = "external_parent_bind"
UNBIND = "external_parent_unbind"
STATE = "external_parent_state"
BONE_BOX = "external_parent_bone"

#   几条请求共用同一批读法：调一次算子、逼一次发布、读属性面板那一格、读那一格的盒子、按盒子中间点一下。
HELPERS = r"""
import json

import mmdm
from PySide6.QtCore import QCoreApplication, QObject
from PySide6.QtGui import QGuiApplication


def backend():
    return QCoreApplication.instance().property("mmdm_backend")


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": True, "data": answer.get("data"), "error": answer.get("error") or ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None, "text": str(exc)[:800],
                "error": (held or {}).get("error") if isinstance(held, dict) else None}


def widgets():
    call("refresh_widgets")
    return call("widgets")["data"] or {}


def panel_cell():
    return (widgets().get("properties") or {}).get("external_parent") or {}


def cell_reading():
    return (call("properties").get("data") or {}).get("external_parent") or {}


def node_reading():
    for row in (call("external_parents", model=__HANGING__).get("data") or {}).get("nodes") or []:
        if row.get("node") == __NODE__:
            return row
    return {}


def row_identity(kind, name):
    for row in (call("row_model").get("data") or {}).get("rows") or []:
        if row.get("kind") == kind and row.get("name") == name:
            return row.get("identity")
    return ""


def named(name):
    scene = QGuiApplication.topLevelWindows()[0]
    return scene.findChild(QObject, name)


def cell_box(component):
    for cell in (widgets().get("properties_scroll") or {}).get("cells") or []:
        if cell.get("component") == component:
            return cell
    return {}


def box_middle(cell):
    return "%d,%d" % (cell.get("x", 0) + cell.get("width", 0) // 2, cell.get("y", 0) + cell.get("height", 0) // 2)


def click(component):
    cell = cell_box(component)
    call("window_pointer", at=box_middle(cell), phase="press", button="left")
    call("window_pointer", at=box_middle(cell), phase="release", button="left")
    return cell


def choose_bone(name):
    # 把第二格下拉挪到那根骨上：列表里的那一条被选中时，窗口转给面板的正是这一句。
    bones = panel_cell().get("bones") or []
    if name not in bones:
        return {"offered": False, "bones": bones}
    scene = backend()
    if scene is None:
        return {"offered": True, "asked": False}
    scene.external_parent_bone_chosen(bones.index(name))
    return {"offered": True, "asked": True, "chosen": panel_cell().get("bone_chosen") or ""}


def depth():
    return (call("state").get("data") or {}).get("undo_depth")


def select_the_node():
    call("set_frame", frame=__FRAME__)
    return call("select_row", row=row_identity("bone", __NODE__))


def the_cell():
    return {"panel": panel_cell(), "reading": cell_reading(), "node": node_reading()}
"""

#   一、场景立起来、选中道具那一侧的根骨：这一格读作没有绑，两格下拉列出的是别的那一份模型与它的骨。
SESSION = HELPERS + r"""
call("new_project")
call("switch_physics", on=False)
call("add_model", path=__PROP__)
call("add_model", path=__FIGURE__)
out = {"selected": select_the_node()}
out["cell"] = the_cell()
out["boxes"] = {name: cell_box(name) for name in (__STATE__, __BIND__, __UNBIND__, __BONE_BOX__)}
out["state_label"] = {"visible": bool(named("mmdm_prop_external_parent_state").property("visible")),
                      "text": str(named("mmdm_prop_external_parent_state").property("text"))}
out["choose"] = choose_bone(__HAND__)
out["after_choose"] = the_cell()
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

#   二、点一下「绑」：这一格立刻读到目标，那条记录就在这一帧上。这一次点击自己就是一条请求的那一层，所以下一次撤销拿掉的
#   就是它。
BIND_ONCE = HELPERS + r"""
out = {"selected": select_the_node(), "depth_before": depth()}
out["box"] = click(__BIND__)
out["after"] = the_cell()
line = named("mmdm_prop_external_parent_records")
out["records_line"] = {"visible": bool(line.property("visible")), "text": str(line.property("text"))}
out["keys_on_the_row"] = [row.get("key_frames") for row in (call("row_model").get("data") or {}).get("rows") or []
                          if row.get("kind") == "bone" and row.get("name") == __NODE__]
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

#   三、撤销一次：回到绑之前。
UNDO_ONE = HELPERS + r"""
out = {"depth_before_undo": depth()}
out["undone"] = call("undo")
out["after"] = the_cell()
out["depth_after"] = depth()
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

#   四、再绑一次，然后点「解」：这一帧的这条记录改成「什么都不挂」，记录还在这一帧上，撤销一次又回到绑着。
BIND_AGAIN = HELPERS + r"""
out = {"selected": select_the_node()}
out["box"] = click(__BIND__)
out["after"] = the_cell()
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

UNBIND_ONCE = HELPERS + r"""
out = {"depth_before": depth()}
out["box"] = click(__UNBIND__)
out["after"] = the_cell()
out["depth_after"] = depth()
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

UNDO_THE_UNBIND = HELPERS + r"""
out = {"depth_before_undo": depth()}
out["undone"] = call("undo")
out["after"] = the_cell()
out["depth_after"] = depth()
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

#   五、绑着的时候挪一点这个节点：键落在它自己那一条轨上，这一格仍旧读作绑着同一个目标。
TWEAK = HELPERS + r"""
out = {"selected": select_the_node(), "before": the_cell()}
out["key"] = call("motion_set_key", model=__HANGING__, name=__NODE__, frame=__FRAME__,
                  translation=[0.5, 0.25, 0.0])
out["after"] = the_cell()
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

#   六、把目标模型删掉：这一段读作第三态——绑着，但那个目标不在了——而不是「没绑过」；撤销一次，它又站回来。
DELETE_TARGET = HELPERS + r"""
out = {"selected": select_the_node(), "before": the_cell()}
out["delete"] = call("delete_model", model=__TARGET__)
out["after"] = the_cell()
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

UNDO_THE_DELETE = HELPERS + r"""
out = {"undone": call("undo")}
out["after"] = the_cell()
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

REQUESTS = (
    ("session", SESSION),
    ("bind_once", BIND_ONCE),
    ("undo_one", UNDO_ONE),
    ("bind_again", BIND_AGAIN),
    ("unbind_once", UNBIND_ONCE),
    ("undo_the_unbind", UNDO_THE_UNBIND),
    ("tweak", TWEAK),
    ("delete_target", DELETE_TARGET),
    ("undo_the_delete", UNDO_THE_DELETE),
)


def a_line(answer):
    for line in (answer.get("stdout") or "").splitlines():
        if line.startswith(MARK):
            return json.loads(line[len(MARK):])
    return None


def fold(value, limit=900):
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)
    return " / ".join(line.strip() for line in text.splitlines() if line.strip())[:limit]


class TheCellInTheWindowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.host = Port(label="t165-the-cell-in-the-window", env={})
        cls.answers = {}
        for name, script in REQUESTS:
            text = (script.replace("__PROP__", repr(PROP)).replace("__FIGURE__", repr(FIGURE))
                    .replace("__MARK__", repr(MARK)).replace("__NODE__", repr(NODE))
                    .replace("__HAND__", repr(HAND)).replace("__FRAME__", str(FRAME))
                    .replace("__HANGING__", repr(HANGING_MODEL)).replace("__TARGET__", repr(TARGET_MODEL))
                    .replace("__STATE__", repr(STATE)).replace("__BIND__", repr(BIND))
                    .replace("__UNBIND__", repr(UNBIND)).replace("__BONE_BOX__", repr(BONE_BOX)))
            answer = run_code(cls.host.port, text)
            cls.answers[name] = (answer, a_line(answer))

    @classmethod
    def tearDownClass(cls):
        cls.host.close()

    def read(self, name):
        answer, reading = self.answers[name]
        self.assertEqual(answer.get("status"), "ok", fold(answer))
        self.assertIsNotNone(reading, "脚本没有打出读数那一行: %s" % fold(answer))
        return reading

    def the_target(self, cell, message):
        """这一格读到的是那个目标：模型号与骨名都说的是下拉停下的那一条。"""
        self.assertEqual(cell.get("state"), "bound", "%s: %s" % (message, fold(cell)))
        self.assertEqual((cell.get("model_chosen") or ""), TARGET_MODEL, "%s: %s" % (message, fold(cell)))
        self.assertEqual((cell.get("bone_chosen") or ""), HAND, "%s: %s" % (message, fold(cell)))

    def test_the_cell_stands_on_the_selected_node_and_reads_unbound(self):
        reading = self.read("session")
        self.assertTrue(reading["selected"].get("ok"), fold(reading["selected"]))
        panel = reading["cell"]["panel"]
        self.assertIs(panel.get("shown"), True, "选中一根能挂的骨，这一格就在面板上: %s" % fold(panel))
        self.assertEqual(panel.get("node"), NODE, fold(panel))
        self.assertEqual(panel.get("state"), "unbound", "还没有绑，读的是第一态: %s" % fold(panel))
        self.assertTrue(panel.get("text"), "这一格说的是没有绑: %s" % fold(panel))
        self.assertEqual(panel.get("frames"), [], fold(panel))
        for name, box in reading["boxes"].items():
            self.assertIs(box.get("visible"), True, "这一格的 %s 在面板上: %s" % (name, fold(box)))
            self.assertGreater(box.get("width", 0), 0, fold(box))
            self.assertGreater(box.get("height", 0), 0, fold(box))
        self.assertIs(reading["state_label"].get("visible"), True, fold(reading["state_label"]))
        self.assertEqual(reading["state_label"].get("text"), panel.get("text"), fold(reading["state_label"]))
        self.assertIs(reading["cell"]["reading"].get("selected"), True, fold(reading["cell"]["reading"]))

    def test_the_dropdowns_offer_the_other_model_and_its_bones(self):
        reading = self.read("session")
        panel = reading["cell"]["panel"]
        models = [one.get("model") for one in panel.get("models") or []]
        self.assertEqual(models, [TARGET_MODEL],
                         "候选只列别的那一份模型，本模型的骨不出现在里面: %s" % fold(panel.get("models")))
        self.assertEqual(panel.get("model_chosen"), TARGET_MODEL, fold(panel))
        bones = panel.get("bones") or []
        self.assertIn(HAND, bones, "它的骨表里就有可当父的那一根: %s" % fold(bones))
        self.assertIn(CENTER, bones, fold(bones))
        for bone in OWN_ONLY_BONES:
            self.assertNotIn(bone, bones, "本模型自己的骨不该出现在候选里: %s" % fold(bones))
        choose = reading["choose"]
        self.assertIs(choose.get("offered"), True, fold(choose))
        self.assertIs(choose.get("asked"), True, fold(choose))
        self.assertEqual(reading["after_choose"]["panel"].get("bone_chosen"), HAND,
                         "下拉挪到那一根骨上，这一格跟着它: %s" % fold(reading["after_choose"]["panel"]))

    def test_one_click_binds_this_frames_node_to_the_target_the_dropdowns_stand_on(self):
        reading = self.read("bind_once")
        self.assertIs(reading["box"].get("visible"), True, "这一格在面板上: %s" % fold(reading["box"]))
        panel = reading["after"]["panel"]
        self.the_target(panel, "点一下「绑」，这一格立刻读到目标")
        self.assertEqual(panel.get("state"), "bound", fold(panel))
        cell = reading["after"]["reading"]
        self.assertIs(cell.get("bound"), True, fold(cell))
        self.assertIs(cell.get("alive"), True, fold(cell))
        self.assertEqual(cell.get("target_model"), TARGET_MODEL, fold(cell))
        self.assertEqual(cell.get("target_bone"), HAND, fold(cell))
        self.assertEqual(panel.get("frames"), [FRAME], "记录就落在这一帧上: %s" % fold(panel))
        track = reading["after"]["node"]
        self.assertIs(track.get("bound"), True, fold(track))
        self.assertEqual(track.get("records"), [FRAME], fold(track))
        line = reading.get("records_line") or {}
        self.assertIs(line.get("visible"), True, "记录那一行在面板上: %s" % fold(line))
        self.assertIn(str(FRAME), line.get("text") or "",
                      "这一格说得出这条轨在哪些帧有记录: %s" % fold(line))
        # 绑定不改键：时间视图画的是行上的键，这一行仍然一根都没有。
        self.assertEqual(reading.get("keys_on_the_row"), [[]],
                         "绑定没写键，时间视图也就没有多出来的一格: %s" % fold(reading.get("keys_on_the_row")))

    def test_one_undo_takes_the_binding_back(self):
        clicked = self.read("bind_once")
        reading = self.read("undo_one")
        self.assertGreater(reading.get("depth_before_undo"), clicked.get("depth_before"),
                           "点一下「绑」进历史一格: %s" % fold(clicked))
        self.assertIs(reading.get("undone", {}).get("ok"), True, fold(reading["undone"]))
        panel = reading["after"]["panel"]
        self.assertEqual(panel.get("state"), "unbound", "撤销一次就回到绑之前: %s" % fold(panel))
        cell = reading["after"]["reading"]
        self.assertIs(cell.get("bound"), False, fold(cell))
        self.assertEqual(panel.get("frames"), [], fold(panel))
        track = reading["after"]["node"]
        self.assertFalse(track.get("bound"), fold(track))
        self.assertNotIn(FRAME, track.get("records") or [], "那一帧的记录跟着撤销一起没了: %s" % fold(track))
        self.assertEqual(reading.get("depth_after"), reading.get("depth_before_undo"), fold(reading))

    def test_the_bind_and_the_unbind_are_one_step_each(self):
        bound = self.read("bind_again")
        self.the_target(bound["after"]["panel"], "再绑一次")
        unbound = self.read("unbind_once")
        panel = unbound["after"]["panel"]
        self.assertEqual(panel.get("state"), "unbound", "解开之后读的是没有绑: %s" % fold(panel))
        self.assertEqual(panel.get("frames"), [FRAME],
                         "「解」写的是这一帧的那条记录，记录还在这一帧上: %s" % fold(panel))
        track = unbound["after"]["node"]
        self.assertIs(track.get("bound"), False, fold(track))
        self.assertEqual(track.get("records"), [FRAME], fold(track))
        undone = self.read("undo_the_unbind")
        self.assertGreater(undone.get("depth_before_undo"), unbound.get("depth_before"),
                           "点一下「解」进历史一格: %s / %s" % (fold(unbound), fold(undone)))
        self.assertIs(undone.get("undone", {}).get("ok"), True, fold(undone["undone"]))
        self.the_target(undone["after"]["panel"], "撤销一次就回到绑着")

    def test_a_tweak_after_the_bind_still_reads_as_hung_on_the_same_target(self):
        reading = self.read("tweak")
        self.assertIs(reading.get("key", {}).get("ok"), True, fold(reading["key"]))
        self.the_target(reading["before"]["panel"], "挪之前")
        panel = reading["after"]["panel"]
        self.the_target(panel, "挪一点之后这一格仍然读作绑着同一个目标")
        self.assertIs(reading["after"]["reading"].get("alive"), True, fold(reading["after"]["reading"]))
        self.assertEqual(panel.get("frames"), [FRAME], fold(panel))

    def test_a_target_that_is_gone_reads_as_the_third_state(self):
        reading = self.read("delete_target")
        self.assertTrue(reading["before"]["panel"].get("state") == "bound", fold(reading["before"]["panel"]))
        self.assertIs(reading.get("delete", {}).get("ok"), True, fold(reading["delete"]))
        panel = reading["after"]["panel"]
        self.assertEqual(panel.get("state"), "dead",
                         "目标模型没了，这一段读作第三态而不是没绑过: %s" % fold(panel))
        self.assertIs(reading["after"]["reading"].get("bound"), True, fold(reading["after"]["reading"]))
        self.assertIs(reading["after"]["reading"].get("alive"), False, fold(reading["after"]["reading"]))
        self.assertEqual(panel.get("models"), [], "没有别的模型可绑，候选空着: %s" % fold(panel))
        self.assertNotEqual(panel.get("text"), self.read("session")["cell"]["panel"].get("text"),
                            "第三态与没绑过不是同一句话: %s" % fold(panel))
        self.assertNotEqual(panel.get("text"), reading["before"]["panel"].get("text"),
                            "第三态与绑着也不是同一句话: %s" % fold(panel))
        undone = self.read("undo_the_delete")
        self.assertIs(undone.get("undone", {}).get("ok"), True, fold(undone["undone"]))
        self.assertEqual(undone["after"]["panel"].get("state"), "bound", fold(undone["after"]["panel"]))
        self.assertIs(undone["after"]["reading"].get("alive"), True, fold(undone["after"]["reading"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
