#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块只起一扇窗口（离屏平台），因为 IK 开关是那扇窗口属性面板上的一格。
"""IK 开关是属性面板上的一格，不是一行。

选中骨的那一格里，链在这根骨上记的开关是面板上的一个复选框：选中一根"某条链记在这根骨上"的骨，它才出现，勾着的
就是这一帧由那条链驱动。一次点击写这一帧的那条记录（ik_switch_set，走 ik_key 同一个写门），读数把盒子放回去，所以
拒绝之后盒子仍然显示这一帧的样子。没有链记在这根骨上的骨没有这一格。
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
FRAME = 0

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


def box_is_checked():
    scene = QGuiApplication.topLevelWindows()[0]
    item = scene.findChild(QObject, "mmdm_prop_ik_switch")
    if item is None:
        return None
    return {"checked": bool(item.property("checked")), "visible": bool(item.property("visible"))}


def click(component):
    cell = cell_box(component)
    at = "%d,%d" % (cell.get("x", 0) + cell.get("width", 0) // 2, cell.get("y", 0) + cell.get("height", 0) // 2)
    call("window_pointer", at=at, phase="press", button="left")
    call("window_pointer", at=at, phase="release", button="left")
    return cell


def switch_cell():
    return ((call("properties")["data"] or {}).get("ik") or {})


out = {}
call("add_model", path=__ARMS__)
call("set_frame", frame=__FRAME__)
out["wrist_row"] = row_identity("bone", __WRIST__)
out["spine_row"] = row_identity("bone", __SPINE__)
call("select_row", row=out["wrist_row"])
cell = cell_box("ik_switch")
out["wrist_box"] = cell
out["wrist_live"] = widgets()["properties"].get("ik_switch")
out["wrist_checked"] = box_is_checked()
out["wrist_reading"] = switch_cell()

# 一次点击：这一帧写成"不驱动"，读数与盒子都跟着走。
out["click_off"] = click("ik_switch")
out["off_live"] = widgets()["properties"].get("ik_switch")
out["off_checked"] = box_is_checked()
out["off_reading"] = switch_cell()
out["off_chain"] = next((chain for chain in (call("ik_chains")["data"] or {}).get("chains") or []
                         if chain.get("name") == __CHAIN__), {})

# 再点一次：这一帧回到驱动。
out["click_on"] = click("ik_switch")
out["on_live"] = widgets()["properties"].get("ik_switch")
out["on_checked"] = box_is_checked()
out["on_reading"] = switch_cell()

# 选中的是那条链的目标控制器：同一个格也站在这儿（控制器没有别的格），说的是同一条链的开关。
call("select_row", row="controller:0")
out["controller_box"] = cell_box("ik_switch")
out["controller_live"] = widgets()["properties"].get("ik_switch")
out["controller_checked"] = box_is_checked()
out["controller_reading"] = switch_cell()
out["controller_click"] = click("ik_switch")
out["controller_after"] = switch_cell()
out["controller_chain"] = next((chain for chain in (call("ik_chains")["data"] or {}).get("chains") or []
                                if chain.get("name") == __CHAIN__), {})

# 没有链记在这根骨上的骨：这一格根本不在面板上。
call("select_row", row=out["spine_row"])
out["spine_box"] = cell_box("ik_switch")
out["spine_live"] = widgets()["properties"].get("ik_switch")
out["spine_reading"] = switch_cell()
out["spine_write"] = call("ik_switch_set", driven=False, frame=__FRAME__)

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
                  .replace("__SPINE__", repr(SPINE)).replace("__FRAME__", str(FRAME)))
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

    def test_the_cell_stands_on_the_bone_that_switches_a_chain(self):
        reading = self.read()
        self.assertTrue(reading["wrist_row"], "腕是能找到的那一根骨: %s" % fold(reading["wrist_row"]))
        box = reading["wrist_box"]
        self.assertIs(box.get("visible"), True, "选中这根骨，这一格就在面板上: %s" % fold(box))
        live = reading["wrist_live"]
        self.assertIs(live.get("shown"), True, fold(live))
        self.assertEqual(live.get("chain"), CHAIN, "这一格说的是这条链: %s" % fold(live))
        self.assertEqual(live.get("bone"), WRIST, fold(live))
        self.assertIs(live.get("driven"), True, "一条没有记录可读的链算驱动: %s" % fold(live))
        self.assertEqual(reading["wrist_reading"].get("chain"), CHAIN, fold(reading["wrist_reading"]))
        self.assertEqual(reading["wrist_checked"], {"checked": True, "visible": True},
                         "盒子勾着，就是这个读数: %s" % fold(reading["wrist_checked"]))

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

    def test_a_controller_of_a_chain_carries_the_same_cell(self):
        reading = self.read()
        self.assertIs(reading["controller_box"].get("visible"), True,
                      "选中那条链的目标控制器，这一格也在面板上: %s" % fold(reading["controller_box"]))
        live = reading["controller_live"]
        self.assertIs(live.get("shown"), True, fold(live))
        self.assertEqual(live.get("chain"), CHAIN, fold(live))
        self.assertEqual(live.get("bone"), WRIST, "说的是这条链记在腕上的那条开关: %s" % fold(live))
        self.assertIs(reading["controller_reading"].get("driven"), True, fold(reading["controller_reading"]))
        self.assertEqual(reading["controller_checked"].get("visible"), True, fold(reading["controller_checked"]))
        self.assertIs(reading["controller_after"].get("driven"), False, "点一下，这一帧就是不驱动: %s"
                      % fold(reading["controller_after"]))
        self.assertEqual(reading["controller_chain"].get("switch_keys"), [FRAME],
                         "动作里多了一条这一帧的开关记录: %s" % fold(reading["controller_chain"]))

    def test_a_bone_no_chain_switches_has_no_cell(self):
        reading = self.read()
        self.assertIs(reading["spine_box"].get("visible"), False,
                      "没有链记在这根骨上，就没有这一格: %s" % fold(reading["spine_box"]))
        self.assertIs(reading["spine_live"].get("shown"), False, fold(reading["spine_live"]))
        self.assertIs(reading["spine_reading"].get("selected"), False, fold(reading["spine_reading"]))
        answer = reading["spine_write"]
        self.assertIs(answer.get("ok"), False, "写也按名字拒绝: %s" % fold(answer))
        self.assertIn("switches no chain", (answer.get("error") or "") + (answer.get("text") or ""), fold(answer))


if __name__ == "__main__":
    unittest.main(verbosity=2)
