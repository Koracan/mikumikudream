#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块只起一扇窗口（离屏平台），因为 IK 开关是那扇窗口属性面板上的一行。
"""IK 开关是属性面板上的三格：开、关、无，写它们的是内置脚本。

链的目标收到这一行：派生链是那根 IK 骨，生成链是那个控制器。三格说的是这一帧带着哪一条记录——开与关是这一帧的那条记录，
无是没有记录（没有记录就是开，但那和一条写着"开"的记录不是同一件事）。生成链的记录住在末端手腕上，但三格不在那儿。
一次点击跑内置脚本（mmdm_ik.ik_switch_on / ik_switch_off / ik_switch_clear），脚本读 properties 的 ik 一格拿链与帧，再走 ik_key
那个唯一的写门；亮起来的那一格是读数算出来的，所以拒绝之后还是原来那一格，拒绝那句话落在同一面板的句子上。正常编辑不弹
提示。没有链以它为目标的行，这一行根本不在面板上。
"""
import json
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root                                     # noqa: E402
from control_port_support import Port, run_code     # noqa: E402
from window_face_support import prelude as face_prelude  # noqa: E402

TMP = tmp_root.tmp_dir("t4144-the-ik-switch-is-a-cell")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
ARMS = os.path.join(FIXTURES, "arms-without-ik.pmx")
MARK = "[T144] "
CHAIN = "left_arm_ik"
WRIST = "\u5de6\u624b\u9996"
SPINE = "\u30bb\u30f3\u30bf\u30fc"
GOAL_ROW = "controller:0"
FRAME = 0
FAR_FRAME = 10
BEYOND = 1000001
ON, OFF, NONE = "ik_on", "ik_off", "ik_none"

#   一行的读数、三格的盒子、一次鼠标点击与一个内置脚本的跑法，几条请求共用同一份。
HELPERS = face_prelude() + """
import io
import json
import os
import runpy
import sys

import mmdm
from mmdm import ui
from PySide6.QtCore import QObject
from PySide6.QtGui import QGuiApplication

_scripts = os.path.join(os.path.dirname(sys.executable), "python_scripts")
if _scripts not in sys.path:
    sys.path.insert(0, _scripts)


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": True, "data": answer.get("data"), "error": answer.get("error") or ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None, "text": str(exc)[:800],
                "error": (held or {}).get("error") if isinstance(held, dict) else None}


def a_script(name):
    kept = sys.stdout
    written = io.StringIO()
    sys.stdout = written
    try:
        runpy.run_module(name, run_name="__main__")
    finally:
        sys.stdout = kept
    return [line for line in written.getvalue().splitlines() if line.strip()]


def a_script_ran(name):
    try:
        return {"refused": False, "lines": a_script(name)}
    except BaseException as exc:
        return {"refused": True, "error": str(exc)[:800]}


def rows():
    return (call("row_model")["data"] or {}).get("rows") or []


def row_identity(kind, name):
    for row in rows():
        if row.get("kind") == kind and row.get("name") == name:
            return row.get("identity")
    return ""


def widgets():
    ui.refresh_widgets()
    return face.data("widgets")


def cell_box(component):
    for cell in (widgets().get("properties_scroll") or {}).get("cells") or []:
        if cell.get("component") == component:
            return cell
    return {}


def named(name):
    scene = QGuiApplication.topLevelWindows()[0]
    return scene.findChild(QObject, name)


def press(at):
    ui.pointer(at=at, phase="press", button="left")
    return ui.pointer(at=at, phase="release", button="left")


def click(component):
    cell = cell_box(component)
    at = "%d,%d" % (cell.get("x", 0) + cell.get("width", 0) // 2, cell.get("y", 0) + cell.get("height", 0) // 2)
    press(at)
    return cell


def cell_text(name):
    item = named(name)
    return None if item is None else str(item.property("text"))


def records_line():
    item = named("mmdm_prop_ik_records")
    if item is None:
        return None
    return {"text": str(item.property("text")), "visible": bool(item.property("visible"))}


def switch_cell():
    return ((call("properties")["data"] or {}).get("ik") or {})


def panel_cell():
    return widgets()["properties"].get("ik_switch")


def chain():
    for one in (call("ik_chains")["data"] or {}).get("chains") or []:
        if one.get("name") == __CHAIN__:
            return one
    return {}


def newest_toast():
    ids = [int(one.get("id") or 0) for one in ui.toasts()]
    return max(ids) if ids else 0


def toasts_since(mark):
    return [one.get("text") or "" for one in ui.toasts() if int(one.get("id") or 0) > mark]
"""

SCRIPT = HELPERS + """
out = {}
call("add_model", path=__ARMS__)
call("set_frame", frame=__FRAME__)
out["wrist_row"] = row_identity("bone", __WRIST__)
out["spine_row"] = row_identity("bone", __SPINE__)
out["labels"] = {"on": cell_text("mmdm_prop_ik_on"), "off": cell_text("mmdm_prop_ik_off"),
                 "none": cell_text("mmdm_prop_ik_none")}
toasts_at_start = newest_toast()

# 生成链的记录住在末端手腕上，这一行不在那儿：选中手腕，面板上没有这一行。
call("select_row", row=out["wrist_row"])
out["wrist_box"] = cell_box(__ON__)
out["wrist_live"] = panel_cell()
out["wrist_reading"] = switch_cell()

# 链的目标是那个控制器：三格站在这儿，说的是同一条链，记录的骨仍是腕。这一帧没有记录，所以亮的是"无"。
call("select_row", row=__GOAL__)
out["goal_box"] = cell_box(__ON__)
out["goal_boxes"] = {name: cell_box(name) for name in (__ON__, __OFF__, __NONE__)}
out["goal_live"] = panel_cell()
out["goal_reading"] = switch_cell()
out["goal_line"] = records_line()

# 点到"关"：这一帧写下一条关着的记录，亮起的那一格、读数的帧表与记录行都跟着走。
out["click_off"] = click(__OFF__)
out["off_live"] = panel_cell()
out["off_reading"] = switch_cell()
out["off_chain"] = chain()
out["off_line"] = records_line()

# 已亮着的那一格再点一次什么也不做：没有第二层历史，也没有别的记录。
depth_before_again = call("state")["data"]["undo_depth"]
out["click_off_again"] = click(__OFF__)
out["off_again_live"] = panel_cell()
out["off_again_chain"] = chain()
out["off_again_depth"] = call("state")["data"]["undo_depth"] - depth_before_again

# 点到"开"：还是这一帧的那一条记录，只是现在说开。
out["click_on"] = click(__ON__)
out["on_live"] = panel_cell()
out["on_reading"] = switch_cell()
out["on_line"] = records_line()

# 第二条记录落在远处的帧上：0 读开、远处的帧起读关，面板把两条都列出来，亮的是"无"（那一帧没有记录）。
out["far_write"] = call("ik_key", chain=__CHAIN__, frame=__FAR__, driven=False)
call("set_frame", frame=__FAR__ + 5)
out["far_panel"] = panel_cell()
out["far_line"] = records_line()
out["far_reading"] = switch_cell()
out["far_chain"] = chain()

# 点到"无"：0 那一帧的那条记录被拿掉，链从那一帧起重开，记录行里也没有它。
call("set_frame", frame=__FRAME__)
out["click_none"] = click(__NONE__)
out["none_live"] = panel_cell()
out["none_reading"] = switch_cell()
out["none_chain"] = chain()
out["none_line"] = records_line()

# 没有链以它为目标的行：这一行根本不在面板上，三个脚本都按名字拒绝，什么都不写。
call("select_row", row=out["spine_row"])
ui.refresh_widgets()
out["spine_box"] = cell_box(__ON__)
out["spine_live"] = panel_cell()
out["spine_reading"] = switch_cell()
for name in ("mmdm_ik.ik_switch_on", "mmdm_ik.ik_switch_off", "mmdm_ik.ik_switch_clear"):
    out["spine_" + name.split(".")[-1]] = a_script_ran(name)

# 一次被拒绝的写：这一帧在时间轴能表示的界外，写门按名字拒绝，面板上那句说清了，亮着的那一格仍是原来那一格。
call("select_row", row=__GOAL__)
call("switch_physics", on=False)
call("set_frame", frame=__BEYOND__)
ui.refresh_widgets()
out["refused_before"] = panel_cell()
out["refused_click"] = click(__OFF__)
out["refused_problem"] = face.data("widgets")["properties"].get("problem")
out["refused_panel"] = panel_cell()

# 正常编辑不弹提示：这些点击一句提示都没留下。
out["toasts_since_start"] = toasts_since(toasts_at_start)

print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

#   一次点击是一层：单独一条请求里点一下，它自己那层在请求收尾时落地；下一条请求读到的历史因此多了一步，撤销就把它拿掉。
CLICK_ONCE = HELPERS + """
call("select_row", row=__GOAL__)
call("set_frame", frame=__FRAME__)
ui.refresh_widgets()
out = {"depth_before": call("state")["data"]["undo_depth"]}
click(__ON__)
out.update({"reading": switch_cell(), "chain": chain()})
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

UNDONE = HELPERS + """
out = {"depth_before_undo": call("state")["data"]["undo_depth"]}
undone = call("undo")
widgets()
out.update({"undone": undone["ok"], "reading": switch_cell(), "chain": chain(), "panel": panel_cell(),
            "depth_after_undo": call("state")["data"]["undo_depth"]})
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""


def fold(value, limit=900):
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)
    return " / ".join(line.strip() for line in text.splitlines() if line.strip())[:limit]


def a_line(answer):
    for line in (answer.get("stdout") or "").splitlines():
        if line.startswith(MARK):
            return json.loads(line[len(MARK):])
    return None


class TheIkSwitchIsACellTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.host = Port(label="t4144-ik-switch", env={})
        cls.answers = []
        for script in (SCRIPT, CLICK_ONCE, UNDONE):
            text = (script.replace("__ARMS__", repr(ARMS)).replace("__MARK__", repr(MARK))
                    .replace("__CHAIN__", repr(CHAIN)).replace("__WRIST__", repr(WRIST))
                    .replace("__SPINE__", repr(SPINE)).replace("__GOAL__", repr(GOAL_ROW))
                    .replace("__FRAME__", str(FRAME)).replace("__FAR__", str(FAR_FRAME))
                    .replace("__BEYOND__", str(BEYOND)).replace("__ON__", repr(ON))
                    .replace("__OFF__", repr(OFF)).replace("__NONE__", repr(NONE)))
            answer = run_code(cls.host.port, text)
            cls.answers.append((answer, a_line(answer)))

    @classmethod
    def tearDownClass(cls):
        cls.host.close()

    def read(self, which=0):
        answer, reading = self.answers[which]
        self.assertEqual(answer.get("status"), "ok", fold(answer))
        self.assertIsNotNone(reading, "脚本没有打出读数那一行: %s" % fold(answer))
        return reading

    def test_the_cells_stand_on_the_goal_and_not_on_the_wrist(self):
        reading = self.read()
        self.assertTrue(reading["wrist_row"], "腕是能找到的那一根骨: %s" % fold(reading["wrist_row"]))
        self.assertIs(reading["wrist_box"].get("visible"), False,
                      "记录住在这根骨上，三格不在它这儿: %s" % fold(reading["wrist_box"]))
        self.assertIs(reading["wrist_live"].get("shown"), False, fold(reading["wrist_live"]))
        self.assertIs(reading["wrist_reading"].get("selected"), False, fold(reading["wrist_reading"]))

    def test_the_cells_stand_on_the_chains_goal_controller(self):
        reading = self.read()
        self.assertIs(reading["goal_box"].get("visible"), True,
                      "选中那条链的目标控制器，这一行就在面板上: %s" % fold(reading["goal_box"]))
        #   三个键是一行里的一个选择：同一行、从左到右、一样宽。
        boxes = [reading["goal_boxes"][name] for name in (ON, OFF, NONE)]
        self.assertEqual({box.get("y") for box in boxes}, {boxes[0].get("y")}, "三格在同一行: %s" % fold(boxes))
        self.assertEqual([box.get("x") for box in boxes], sorted(box.get("x") for box in boxes),
                         "三格从左到右: %s" % fold(boxes))
        self.assertEqual({box.get("width") for box in boxes}, {boxes[0].get("width")}, fold(boxes))
        self.assertEqual(reading["labels"], {"on": "开", "off": "关", "none": "无"},
                         "三格说的是开、关、无: %s" % fold(reading["labels"]))
        live = reading["goal_live"]
        self.assertIs(live.get("shown"), True, fold(live))
        self.assertEqual(live.get("chain"), CHAIN, "这一行说的是这条链: %s" % fold(live))
        self.assertEqual(live.get("bone"), WRIST, "记录仍住在腕上: %s" % fold(live))
        self.assertIs(live.get("driven"), True, "一条没有记录可读的链算驱动: %s" % fold(live))
        self.assertEqual(live.get("state"), NONE, "这一帧没有记录，亮的是无: %s" % fold(live))
        self.assertEqual(reading["goal_reading"].get("chain"), CHAIN, fold(reading["goal_reading"]))

    def test_one_click_writes_the_frames_record(self):
        reading = self.read()
        self.assertIs(reading["click_off"].get("visible"), True, fold(reading["click_off"]))
        off = reading["off_reading"]
        self.assertIs(off.get("driven"), False, "点到关，这一帧就是不驱动: %s" % fold(off))
        self.assertEqual(reading["off_live"].get("state"), OFF, "亮的是关: %s" % fold(reading["off_live"]))
        chain = reading["off_chain"]
        self.assertEqual(chain.get("switch_keys"), [FRAME], "动作里多了一条这一帧的开关记录: %s" % fold(chain))
        self.assertIs(chain.get("driven"), False, fold(chain))
        self.assertIn(str(FRAME), reading["off_line"].get("text") or "", fold(reading["off_line"]))

    def test_the_cell_already_chosen_asks_for_nothing(self):
        reading = self.read()
        self.assertEqual(reading["off_again_live"].get("state"), OFF, fold(reading["off_again_live"]))
        self.assertEqual(reading["off_again_chain"].get("switch_keys"), [FRAME], fold(reading["off_again_chain"]))
        self.assertEqual(reading["off_again_depth"], 0, "再点一次不写, 也不进历史: 深度多了 %s"
                         % fold(reading["off_again_depth"]))

    def test_the_on_cell_leaves_the_same_record_saying_on(self):
        reading = self.read()
        on = reading["on_reading"]
        self.assertIs(on.get("driven"), True, "点到开, 这一帧就是驱动: %s" % fold(on))
        self.assertEqual(reading["on_live"].get("state"), ON, "亮的是开: %s" % fold(reading["on_live"]))
        self.assertIn(str(FRAME), reading["on_line"].get("text") or "", fold(reading["on_line"]))

    def test_the_none_cell_takes_this_frames_record_out(self):
        reading = self.read()
        self.assertEqual(reading["none_live"].get("state"), NONE, "没有记录, 亮的是无: %s" % fold(reading["none_live"]))
        self.assertNotIn(FRAME, reading["none_chain"].get("switch_keys") or [],
                         "这一帧的记录没了: %s" % fold(reading["none_chain"]))
        self.assertIs(reading["none_reading"].get("driven"), False,
                      "这一帧没有记录了，读的是剩下那条记录（第 10 帧，关）说的样子: %s" % fold(reading["none_reading"]))
        self.assertIs(reading["none_live"].get("driven"), False, fold(reading["none_live"]))

    def test_the_panel_lists_the_frames_that_carry_a_record(self):
        reading = self.read()
        self.assertTrue((reading["far_write"].get("data") or {}).get("written"), fold(reading["far_write"]))
        panel = reading["far_panel"]
        self.assertEqual(panel.get("frames"), [FRAME, FAR_FRAME], "面板列出带记录的两帧: %s" % fold(panel))
        self.assertEqual(panel.get("state"), NONE, "这一帧没有记录: %s" % fold(panel))
        line = reading["far_line"]
        self.assertIs(line.get("visible"), True, fold(line))
        for frame in (FRAME, FAR_FRAME):
            self.assertIn(str(frame), line.get("text") or "", "面板把这一帧说出来: %s" % fold(line))
        self.assertEqual(reading["far_chain"].get("switch_keys"), [FRAME, FAR_FRAME], fold(reading["far_chain"]))
        self.assertIs(reading["far_reading"].get("driven"), False,
                      "远处的记录把这之后的帧关掉: %s" % fold(reading["far_reading"]))

    def test_a_bone_no_chain_has_as_its_goal_has_no_cell(self):
        reading = self.read()
        self.assertIs(reading["spine_box"].get("visible"), False,
                      "没有链以它为目标，就没有这一行: %s" % fold(reading["spine_box"]))
        self.assertIs(reading["spine_live"].get("shown"), False, fold(reading["spine_live"]))
        self.assertIs(reading["spine_reading"].get("selected"), False, fold(reading["spine_reading"]))
        for name in ("spine_ik_switch_on", "spine_ik_switch_off", "spine_ik_switch_clear"):
            ran = reading[name]
            self.assertIs(ran.get("refused"), True, "内置脚本按名字拒绝: %s" % fold(ran))
            self.assertIn("IK chain's goal", ran.get("error") or "", fold(ran))
            self.assertIn("nothing was written", ran.get("error") or "", fold(ran))

    def test_a_refused_write_is_said_and_leaves_the_cells_on_what_the_frame_holds(self):
        reading = self.read()
        self.assertEqual(reading["refused_before"].get("state"), NONE, fold(reading["refused_before"]))
        self.assertIs(reading["refused_click"].get("visible"), True, "这一行在面板上: %s" % fold(reading["refused_click"]))
        said = reading.get("refused_problem") or ""
        self.assertIn("nothing was written", said, "写门按名字拒绝，面板上那句是它说的: %s" % fold(said))
        self.assertEqual(reading["refused_panel"].get("state"), NONE, "读数还是这一帧的样子: %s"
                         % fold(reading["refused_panel"]))

    def test_normal_editing_says_nothing_in_a_toast(self):
        reading = self.read()
        self.assertEqual(reading["toasts_since_start"], [],
                         "这些点击一句提示都没留下: %s" % fold(reading["toasts_since_start"]))

    #   点击发生在一条请求自己的那层里，所以它除了脚本自己那层还落在这条请求的那层上；要紧的是它进了历史，而且一次撤销
    #   就把这一帧的记录拿回去。
    def test_one_click_is_one_step_of_the_history(self):
        reading = self.read(1)
        self.assertIn(FRAME, reading["chain"].get("switch_keys") or [], fold(reading["chain"]))
        self.assertIs(reading["reading"].get("driven"), True,
                      "远处的记录把 0 说成关，点到开就写下一条开着的记录: %s" % fold(reading["reading"]))
        undone = self.read(2)
        self.assertGreater(undone.get("depth_before_undo"), reading["depth_before"],
                           "一次点击进历史: %s / %s" % (fold(reading), fold(undone)))
        self.assertIs(undone.get("undone"), True, "那一层撤销得掉: %s" % fold(undone))
        self.assertNotIn(FRAME, undone["chain"].get("switch_keys") or [], fold(undone["chain"]))
        self.assertIs(undone["reading"].get("driven"), False, fold(undone["reading"]))
        self.assertEqual(undone["panel"].get("state"), NONE, fold(undone["panel"]))
        self.assertEqual(undone.get("depth_after_undo"), undone.get("depth_before_undo"), fold(undone))


if __name__ == "__main__":
    unittest.main(verbosity=2)
