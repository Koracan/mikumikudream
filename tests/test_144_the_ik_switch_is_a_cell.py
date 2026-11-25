#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块只起一扇窗口（离屏平台），因为 IK 开关是那扇窗口属性面板上的一格。
"""IK 开关是属性面板上的一格，站在链的目标上。

链的目标收到那一格：派生链是那根 IK 骨，生成链是那个控制器。生成链的记录住在末端手腕上，但格不在那儿——一处事实一处
来源。格上写的是这一帧的开关状态，一次点击写这一帧的那条记录（ik_switch_set，走 ik_key 同一个写门），读数把盒子放回去，
所以拒绝之后盒子仍然显示这一帧的样子。没有记录就是开：清掉一条记录之后链从那一帧起重开，面板的帧表里也不再列出那一帧。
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

SCRIPT = """
import json

import mmdm
from PySide6.QtCore import QObject
from PySide6.QtGui import QGuiApplication


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": True, "data": answer.get("data"), "error": answer.get("error") or ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None, "text": str(exc)[:800],
                "error": (held or {}).get("error") if isinstance(held, dict) else None}


def rows():
    return (call("row_model")["data"] or {}).get("rows") or []


def row_identity(kind, name):
    for row in rows():
        if row.get("kind") == kind and row.get("name") == name:
            return row.get("identity")
    return ""


def widgets():
    call("refresh_widgets")
    return call("widgets")["data"] or {}


def cell_box(component):
    for cell in (widgets().get("properties_scroll") or {}).get("cells") or []:
        if cell.get("component") == component:
            return cell
    return {}


def named(name):
    scene = QGuiApplication.topLevelWindows()[0]
    return scene.findChild(QObject, name)


def box_is_checked():
    item = named("mmdm_prop_ik_switch")
    if item is None:
        return None
    return {"checked": bool(item.property("checked")), "visible": bool(item.property("visible"))}


def records_line():
    item = named("mmdm_prop_ik_records")
    if item is None:
        return None
    return {"text": str(item.property("text")), "visible": bool(item.property("visible"))}


def click(component):
    cell = cell_box(component)
    at = "%d,%d" % (cell.get("x", 0) + cell.get("width", 0) // 2, cell.get("y", 0) + cell.get("height", 0) // 2)
    call("window_pointer", at=at, phase="press", button="left")
    call("window_pointer", at=at, phase="release", button="left")
    return cell


def switch_cell():
    return ((call("properties")["data"] or {}).get("ik") or {})


def chain():
    for one in (call("ik_chains")["data"] or {}).get("chains") or []:
        if one.get("name") == __CHAIN__:
            return one
    return {}


out = {}
call("add_model", path=__ARMS__)
call("set_frame", frame=__FRAME__)
out["wrist_row"] = row_identity("bone", __WRIST__)
out["spine_row"] = row_identity("bone", __SPINE__)

# 生成链的记录住在末端手腕上，格不在那儿：选中手腕，面板上没有这一格。
call("select_row", row=out["wrist_row"])
out["wrist_box"] = cell_box("ik_switch")
out["wrist_live"] = widgets()["properties"].get("ik_switch")
out["wrist_checked"] = box_is_checked()
out["wrist_reading"] = switch_cell()

# 链的目标是那个控制器：格站在那儿，说的是同一条链，记录的骨仍是腕。
call("select_row", row=__GOAL__)
out["goal_box"] = cell_box("ik_switch")
out["goal_live"] = widgets()["properties"].get("ik_switch")
out["goal_checked"] = box_is_checked()
out["goal_reading"] = switch_cell()
out["goal_line"] = records_line()

# 一次点击：这一帧写成"不驱动"，读数、盒子与面板的帧表都跟着走。
out["click_off"] = click("ik_switch")
out["off_live"] = widgets()["properties"].get("ik_switch")
out["off_checked"] = box_is_checked()
out["off_reading"] = switch_cell()
out["off_chain"] = chain()

# 再点一次：这一帧回到驱动。
out["click_on"] = click("ik_switch")
out["on_live"] = widgets()["properties"].get("ik_switch")
out["on_checked"] = box_is_checked()
out["on_reading"] = switch_cell()

# 第二条记录落在远处的帧上：0 读开、远处的帧起读关，面板把两条都列出来。
out["far_write"] = call("ik_key", chain=__CHAIN__, frame=__FAR__, driven=False)
call("set_frame", frame=__FAR__ + 5)
out["far_panel"] = widgets()["properties"].get("ik_switch")
out["far_checked"] = box_is_checked()
out["far_line"] = records_line()
out["far_reading"] = switch_cell()
out["far_chain"] = chain()

# 清掉远处那一条：从那一帧起重开，面板的帧表里不再有它。
out["clear"] = call("ik_key", chain=__CHAIN__, frame=__FAR__)
out["cleared_panel"] = widgets()["properties"].get("ik_switch")
out["cleared_checked"] = box_is_checked()
out["cleared_line"] = records_line()
out["cleared_reading"] = switch_cell()
out["cleared_chain"] = chain()

# 没有链以它为目标的行：这一格根本不在面板上。
call("select_row", row=out["spine_row"])
out["spine_box"] = cell_box("ik_switch")
out["spine_live"] = widgets()["properties"].get("ik_switch")
out["spine_reading"] = switch_cell()
out["spine_write"] = call("ik_switch_set", driven=False, frame=__FRAME__)

# 一次被拒绝的开关写：这一帧在时间轴能表示的界外，写门按名字拒绝，读数把盒子放回这一帧的样子。
call("select_row", row=__GOAL__)
call("switch_physics", on=False)
call("set_frame", frame=__BEYOND__)
call("refresh_widgets")
out["refused_before"] = widgets()["properties"].get("ik_switch")
out["refused_box_before"] = box_is_checked()
out["refused_click"] = click("ik_switch")
refused = widgets()["properties"]
out["refused_problem"] = refused.get("problem")
out["refused_panel"] = refused.get("ik_switch")
out["refused_box"] = box_is_checked()

print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""


def fold(value, limit=900):
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)
    return " / ".join(line.strip() for line in text.splitlines() if line.strip())[:limit]


class TheIkSwitchIsACellTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.host = Port(label="t4144-ik-switch", env={})
        script = (SCRIPT.replace("__ARMS__", repr(ARMS)).replace("__MARK__", repr(MARK))
                  .replace("__CHAIN__", repr(CHAIN)).replace("__WRIST__", repr(WRIST))
                  .replace("__SPINE__", repr(SPINE)).replace("__GOAL__", repr(GOAL_ROW))
                  .replace("__FRAME__", str(FRAME)).replace("__FAR__", str(FAR_FRAME))
                  .replace("__BEYOND__", str(BEYOND)))
        cls.answer = run_code(cls.host.port, script)
        cls.reading = None
        if cls.answer.get("status") == "ok":
            for line in (cls.answer.get("stdout") or "").splitlines():
                if line.startswith(MARK):
                    cls.reading = json.loads(line[len(MARK):])

    @classmethod
    def tearDownClass(cls):
        cls.host.close()

    def read(self):
        self.assertEqual(self.answer.get("status"), "ok", fold(self.answer))
        self.assertIsNotNone(self.reading, "脚本没有打出读数那一行: %s" % fold(self.answer))
        return self.reading

    def test_the_cell_stands_on_the_goal_and_not_on_the_wrist(self):
        reading = self.read()
        self.assertTrue(reading["wrist_row"], "腕是能找到的那一根骨: %s" % fold(reading["wrist_row"]))
        self.assertIs(reading["wrist_box"].get("visible"), False,
                      "记录住在这根骨上，格不在它这儿: %s" % fold(reading["wrist_box"]))
        self.assertIs(reading["wrist_live"].get("shown"), False, fold(reading["wrist_live"]))
        self.assertIs(reading["wrist_reading"].get("selected"), False, fold(reading["wrist_reading"]))
        self.assertNotEqual(reading["wrist_checked"], {"checked": True, "visible": True},
                            "盒子不在这根骨上: %s" % fold(reading["wrist_checked"]))

    def test_the_cell_stands_on_the_chains_goal_controller(self):
        reading = self.read()
        self.assertIs(reading["goal_box"].get("visible"), True,
                      "选中那条链的目标控制器，这一格就在面板上: %s" % fold(reading["goal_box"]))
        live = reading["goal_live"]
        self.assertIs(live.get("shown"), True, fold(live))
        self.assertEqual(live.get("chain"), CHAIN, "这一格说的是这条链: %s" % fold(live))
        self.assertEqual(live.get("bone"), WRIST, "记录仍住在腕上: %s" % fold(live))
        self.assertIs(live.get("driven"), True, "一条没有记录可读的链算驱动: %s" % fold(live))
        self.assertEqual(reading["goal_reading"].get("chain"), CHAIN, fold(reading["goal_reading"]))
        self.assertEqual(reading["goal_checked"], {"checked": True, "visible": True},
                         "盒子勾着，就是这个读数: %s" % fold(reading["goal_checked"]))

    def test_one_click_writes_the_frames_record(self):
        reading = self.read()
        self.assertIs(reading["click_off"].get("visible"), True, fold(reading["click_off"]))
        off = reading["off_reading"]
        self.assertIs(off.get("driven"), False, "点一下，这一帧就是不驱动: %s" % fold(off))
        self.assertIs(reading["off_live"].get("driven"), False, fold(reading["off_live"]))
        self.assertEqual(reading["off_checked"], {"checked": False, "visible": True},
                         "盒子跟着读数走: %s" % fold(reading["off_checked"]))
        chain = reading["off_chain"]
        self.assertEqual(chain.get("switch_keys"), [FRAME], "动作里多了一条这一帧的开关记录: %s" % fold(chain))
        self.assertIs(chain.get("driven"), False, fold(chain))

    def test_the_second_click_puts_the_frame_back(self):
        reading = self.read()
        on = reading["on_reading"]
        self.assertIs(on.get("driven"), True, "再点一次回到驱动: %s" % fold(on))
        self.assertEqual(reading["on_checked"], {"checked": True, "visible": True}, fold(reading["on_checked"]))
        self.assertIs(reading["on_live"].get("driven"), True, fold(reading["on_live"]))

    def test_the_panel_lists_the_frames_that_carry_a_record(self):
        reading = self.read()
        self.assertTrue((reading["far_write"].get("data") or {}).get("written"), fold(reading["far_write"]))
        panel = reading["far_panel"]
        self.assertEqual(panel.get("frames"), [FRAME, FAR_FRAME], "面板列出带记录的两帧: %s" % fold(panel))
        line = reading["far_line"]
        self.assertIs(line.get("visible"), True, fold(line))
        for frame in (FRAME, FAR_FRAME):
            self.assertIn(str(frame), line.get("text") or "", "面板把这一帧说出来: %s" % fold(line))
        self.assertEqual(reading["far_chain"].get("switch_keys"), [FRAME, FAR_FRAME], fold(reading["far_chain"]))
        self.assertIs(reading["far_reading"].get("driven"), False,
                      "远处的记录把这之后的帧关掉: %s" % fold(reading["far_reading"]))
        self.assertEqual(reading["far_checked"], {"checked": False, "visible": True}, fold(reading["far_checked"]))

    def test_clearing_a_record_reopens_the_chain_from_that_frame(self):
        reading = self.read()
        cleared = reading["clear"].get("data") or {}
        self.assertIs(cleared.get("cleared"), True, "这一票清掉了那一帧的记录: %s" % fold(reading["clear"]))
        self.assertIs(cleared.get("driven"), True, "清掉之后这一帧读的是记录不在的样子: %s" % fold(cleared))
        panel = reading["cleared_panel"]
        self.assertEqual(panel.get("frames"), [FRAME], "面板的帧表里没有那一帧: %s" % fold(panel))
        self.assertIs(panel.get("driven"), True, fold(panel))
        self.assertEqual(reading["cleared_reading"].get("driven"), True, fold(reading["cleared_reading"]))
        self.assertEqual(reading["cleared_checked"], {"checked": True, "visible": True},
                         fold(reading["cleared_checked"]))
        self.assertEqual(reading["cleared_chain"].get("switch_keys"), [FRAME], fold(reading["cleared_chain"]))
        self.assertNotIn(str(FAR_FRAME), reading["cleared_line"].get("text") or "", fold(reading["cleared_line"]))

    def test_a_bone_no_chain_has_as_its_goal_has_no_cell(self):
        reading = self.read()
        self.assertIs(reading["spine_box"].get("visible"), False,
                      "没有链以它为目标，就没有这一格: %s" % fold(reading["spine_box"]))
        self.assertIs(reading["spine_live"].get("shown"), False, fold(reading["spine_live"]))
        self.assertIs(reading["spine_reading"].get("selected"), False, fold(reading["spine_reading"]))
        answer = reading["spine_write"]
        self.assertIs(answer.get("ok"), False, "写也按名字拒绝: %s" % fold(answer))
        self.assertIn("goal", (answer.get("error") or "") + (answer.get("text") or ""), fold(answer))

    def test_a_refused_write_leaves_the_box_on_what_the_frame_holds(self):
        reading = self.read()
        self.assertIs(reading["refused_box_before"].get("checked"), True, fold(reading["refused_box_before"]))
        self.assertIs(reading["refused_click"].get("visible"), True,
                      "这一格在面板上: %s" % fold(reading["refused_click"]))
        problem = reading["refused_problem"] or ""
        self.assertIn("nothing was written", problem, "写门按名字拒绝: %s" % fold(problem))
        self.assertIs(reading["refused_panel"].get("driven"), True,
                      "读数还是这一帧的样子: %s" % fold(reading["refused_panel"]))
        self.assertEqual(reading["refused_box"], {"checked": True, "visible": True},
                         "盒子回到这一帧持有的状态: %s" % fold(reading["refused_box"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
