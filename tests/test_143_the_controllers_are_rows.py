#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""行模型里没有链行：链的目标与极向量各是控制器那一组里的一行。

一条链不再出两行（目标、开关）。骨仍然只有它自己那一行，一根骨一行；链的非骨控制器 —— 目标是控制器的那种链，
以及每一档极向量 —— 在控制器那一组里各有一行，身份是计划里的名字。落在控制器行上的 Return 写的就是那条链的
那一格（目标或极向量），走 ik_key 同一个写门；开关不是行，是属性面板上的一格（另一个模块量那一格）。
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

import tmp_root                                              # noqa: E402
from control_port_support import run_code                      # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow    # noqa: E402

TMP = tmp_root.tmp_dir("t4143-controllers-are-rows")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
ARMS = os.path.join(FIXTURES, "arms-without-ik.pmx")
MARK = "[T143] "

GOAL = "left_arm_ik"
POLE = "left_elbow_pole"
WRIST = "\u5de6\u624b\u9996"
SPINE = "\u30bb\u30f3\u30bf\u30fc"
GOAL_FRAME = 0
POLE_FRAME = 3
MORPH = "\u307e\u3070\u305f\u304d"
MULTI_FRAME = 2

SCRIPT = """
import json

import mmdm


def call(op, **params):
    try:
        answer = mmdm.invoke_operator(op, **params)
        return {"ok": True, "data": answer.get("data"), "error": answer.get("error") or ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None, "exit_code": getattr(exc, "exit_code", None), "text": str(exc)[:1200],
                "error": (held or {}).get("error") if isinstance(held, dict) else None}


def rows():
    return (call("row_model")["data"] or {}).get("rows") or []


def row_of(kind, name):
    for row in rows():
        if row.get("kind") == kind and row.get("name") == name:
            return {key: row.get(key) for key in ("identity", "kind", "name", "level", "parent", "key_frames")}
    return {}


def chain_named(name):
    for chain in (call("ik_chains")["data"] or {}).get("chains") or []:
        if chain.get("name") == name:
            return chain
    return {}


out = {}
call("new_project")
call("add_model", path=__ARMS__)
counts = call("row_model")["data"] or {}
out["kinds"] = sorted({row.get("kind") for row in rows()})
out["counts"] = {key: counts.get(key) for key in ("rows_total", "groups", "bone_rows", "morph_rows", "camera_rows",
                                                  "controller_rows", "ungrouped_bones", "duplicate_bone_items")}
out["ik_rows_field"] = "ik_rows" in counts
out["bones"] = (call("state")["data"] or {}).get("bones")
out["controller_rows"] = [{key: row.get(key) for key in ("identity", "kind", "name", "level", "parent")}
                          for row in rows() if row.get("kind") == "controller"]
out["goal_row_identity"] = row_of("controller", __GOAL__).get("identity")
out["pole_row_identity"] = row_of("controller", __POLE__).get("identity")

# 落键：控制器行上的 Return 写这条链的那一格。
out["select_goal"] = call("select_row", row=out["goal_row_identity"])
out["keypose_goal"] = call("keypose", frame=__GOAL_FRAME__)
out["goal_row_after"] = row_of("controller", __GOAL__)
out["goal_chain_after"] = chain_named(__GOAL__)
out["select_pole"] = call("select_row", row=out["pole_row_identity"])
out["keypose_pole"] = call("keypose", frame=__POLE_FRAME__)
out["pole_row_after"] = row_of("controller", __POLE__)
out["goal_row_after_pole"] = row_of("controller", __GOAL__)
out["chain_after_pole"] = chain_named(__GOAL__)

# 一次 delete_key 跨骨与 morph 两行仍是一步撤销：删键那一侧随链行一起去掉了两档写门，骨与 morph 两档还在。
call("motion_set_key", name=__SPINE__, frame=__MULTI_FRAME__, translation=[0.0, 0.0, 0.0])
call("motion_set_morph_key", morph=__MORPH__, frame=__MULTI_FRAME__, weight=0.5)
out["multi_bone_before"] = row_of("bone", __SPINE__)
out["multi_morph_before"] = row_of("morph", __MORPH__)
call("select_key", row=out["multi_bone_before"].get("identity") or "", frame=__MULTI_FRAME__)
call("select_key", row=out["multi_morph_before"].get("identity") or "", frame=__MULTI_FRAME__, mode="add")
call("push_checkpoint", label="before the delete")
out["multi_state_before"] = (call("state")["data"] or {})
out["multi_delete"] = call("delete_key")
call("push_checkpoint", label="after the delete")
out["multi_state_after"] = (call("state")["data"] or {})
out["multi_bone_after"] = row_of("bone", __SPINE__)
out["multi_morph_after"] = row_of("morph", __MORPH__)
out["multi_undo"] = call("undo")
out["multi_state_undone"] = (call("state")["data"] or {})
out["multi_bone_undone"] = row_of("bone", __SPINE__)
out["multi_morph_undone"] = row_of("morph", __MORPH__)

# 一根骨只是一行：骨行数与骨架的骨头数一样，链行的两个身份不再是行。
out["wrist_rows"] = [row.get("identity") for row in rows() if row.get("kind") == "bone" and row.get("name") == __WRIST__]
out["goal_identity_is_a_row"] = call("select_row", row="ik_goal:0")
out["switch_identity_is_a_row"] = call("select_row", row="ik_switch:0")
out["chain_key_is_a_row"] = call("select_key", row="ik_goal:0", frame=0)

print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""


def fold(value, limit=900):
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)
    return " / ".join(line.strip() for line in text.splitlines() if line.strip())[:limit]


class TheControllersAreRowsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.host = PortOnAHostWithNoWindow(label="t4143-controllers")
        script = (SCRIPT.replace("__ARMS__", repr(ARMS)).replace("__MARK__", repr(MARK))
                  .replace("__GOAL__", repr(GOAL)).replace("__POLE__", repr(POLE)).replace("__WRIST__", repr(WRIST))
                  .replace("__GOAL_FRAME__", str(GOAL_FRAME)).replace("__POLE_FRAME__", str(POLE_FRAME))
                  .replace("__SPINE__", repr(SPINE)).replace("__MORPH__", repr(MORPH))
                  .replace("__MULTI_FRAME__", str(MULTI_FRAME)))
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

    def test_no_row_is_a_chain_row(self):
        reading = self.read()
        self.assertEqual(reading["kinds"], ["bone", "camera", "controller", "group", "model", "morph"],
                         "六档行，没有链行: %s" % fold(reading["kinds"]))
        self.assertIs(reading["ik_rows_field"], False, "链行数那一格跟着链行一起消失")

    def test_one_row_per_bone_and_no_second_row_for_a_chain(self):
        reading = self.read()
        counts = reading["counts"]
        self.assertEqual(int(counts["bone_rows"]), int(reading["bones"]),
                         "一根骨一行：骨行数与骨架一样多: %s / bones %s" % (fold(counts), reading["bones"]))
        self.assertEqual(int(counts["duplicate_bone_items"]), 0, fold(counts))
        self.assertEqual(reading["wrist_rows"], ["bone:8"], "腕只有它自己那一行: %s" % fold(reading["wrist_rows"]))

    def test_the_controllers_group_holds_the_goal_and_the_pole(self):
        reading = self.read()
        rows = {row["name"]: row for row in reading["controller_rows"]}
        self.assertEqual(sorted(rows), sorted([GOAL, POLE, "right_arm_ik", "right_elbow_pole"]),
                         "计划里的每个控制器一行: %s" % fold(reading["controller_rows"]))
        for name, row in rows.items():
            self.assertEqual(row["kind"], "controller", fold(row))
            self.assertEqual(row["level"], 2, fold(row))
            self.assertEqual(row["parent"], "group:controller", "它站在控制器那一组里: %s" % fold(row))
        self.assertEqual(int(reading["counts"]["controller_rows"]), 4, fold(reading["counts"]))

    def test_a_pole_row_writes_the_pole_of_its_chain(self):
        reading = self.read()
        self.assertTrue(reading["select_pole"].get("ok"), fold(reading["select_pole"]))
        self.assertTrue(reading["keypose_pole"].get("ok"), fold(reading["keypose_pole"]))
        written = (reading["keypose_pole"].get("data") or {}).get("rows") or []
        self.assertEqual([(row.get("kind"), row.get("name"), row.get("frame")) for row in written],
                         [("controller", POLE, POLE_FRAME)], "Return 落在那一行上: %s" % fold(written))
        self.assertEqual(reading["pole_row_after"].get("key_frames"), [POLE_FRAME],
                         "写下的极向量键在它自己那一行上: %s" % fold(reading["pole_row_after"]))

    def test_a_goal_row_writes_the_goal_of_its_chain(self):
        reading = self.read()
        self.assertTrue(reading["select_goal"].get("ok"), fold(reading["select_goal"]))
        self.assertTrue(reading["keypose_goal"].get("ok"), fold(reading["keypose_goal"]))
        written = (reading["keypose_goal"].get("data") or {}).get("rows") or []
        self.assertEqual([(row.get("kind"), row.get("name"), row.get("frame")) for row in written],
                         [("controller", GOAL, GOAL_FRAME)], "Return 落在那一行上: %s" % fold(written))
        self.assertEqual(reading["goal_row_after"].get("key_frames"), [GOAL_FRAME],
                         "写下的目标键在它自己那一行上: %s" % fold(reading["goal_row_after"]))
        chain = reading["goal_chain_after"]
        self.assertEqual(chain.get("goal_keys"), [GOAL_FRAME], "ik_chains 读的是同一个键: %s" % fold(chain))
        self.assertIs(chain.get("driven"), True, fold(chain))

    def test_only_the_rows_that_were_written_carry_a_key(self):
        reading = self.read()
        self.assertEqual(reading["goal_row_after_pole"].get("key_frames"), [GOAL_FRAME],
                         "写极向量的那一次没有动目标那一行: %s" % fold(reading["goal_row_after_pole"]))
        chain = reading["chain_after_pole"]
        self.assertEqual(chain.get("goal_keys"), [GOAL_FRAME], fold(chain))
        self.assertEqual(chain.get("switch_keys"), [], "没有谁写过开关: %s" % fold(chain))

    def test_one_delete_key_across_a_bone_and_a_morph_is_one_undo_step(self):
        reading = self.read()
        answer = reading["multi_delete"]
        self.assertTrue(answer.get("ok"), fold(answer))
        kinds = sorted(row.get("kind") for row in (answer.get("data") or {}).get("rows") or [])
        self.assertEqual(kinds, ["bone", "morph"], "一次调用删掉两行: %s" % fold(answer))
        self.assertEqual(reading["multi_state_after"].get("undo_cursor"),
                         reading["multi_state_before"].get("undo_cursor") + 1,
                         "两行仍是一步: %s" % fold({"before": reading["multi_state_before"],
                                                   "after": reading["multi_state_after"]}))
        self.assertNotIn(MULTI_FRAME, reading["multi_bone_after"].get("key_frames") or [], fold(reading["multi_bone_after"]))
        self.assertNotIn(MULTI_FRAME, reading["multi_morph_after"].get("key_frames") or [],
                         fold(reading["multi_morph_after"]))
        self.assertTrue(reading["multi_undo"].get("ok"), fold(reading["multi_undo"]))
        self.assertEqual(reading["multi_state_undone"].get("edit_identity"),
                         reading["multi_state_before"].get("edit_identity"), "一次撤销把两样一起放回")
        self.assertIn(MULTI_FRAME, reading["multi_bone_undone"].get("key_frames") or [], fold(reading["multi_bone_undone"]))
        self.assertIn(MULTI_FRAME, reading["multi_morph_undone"].get("key_frames") or [],
                      fold(reading["multi_morph_undone"]))

    def test_a_chain_row_identity_is_not_a_row_any_more(self):
        reading = self.read()
        for key in ("goal_identity_is_a_row", "switch_identity_is_a_row"):
            answer = reading[key]
            self.assertIs(answer.get("ok"), False, "%s 不再是可寻址的行: %s" % (key, fold(answer)))
            self.assertIn("is not a row identity", (answer.get("error") or "") + (answer.get("text") or ""),
                          fold(answer))
        self.assertIs(reading["chain_key_is_a_row"].get("ok"), False, fold(reading["chain_key_is_a_row"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
