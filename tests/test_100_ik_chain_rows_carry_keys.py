#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 12：链的目标与开关是行。

行模型为每条链出两行：目标（它的值住在骨键或控制器轨道里）与开关（它的值住在那一根骨的 ik 轨里）。于是
select_key / keypose / delete_key 按行工作：Return 把这一帧的键落到那一行，Delete 把那一帧的键拿走——开关回落到 on，
目标回落到相邻键的插值。IK 不再有自己的删除门。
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

import tmp_root                                                   # noqa: E402
from control_port_support import run_code                          # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow         # noqa: E402
from windowless_host_launcher import run_mmdm                       # noqa: E402

TMP = tmp_root.tmp_dir("t400-ik-chain-rows")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
ARMS = os.path.join(FIXTURES, "arms-without-ik.pmx")
ARMS_MOTION = os.path.join(FIXTURES, "arms-without-ik.vmd")
LEG = os.path.join(FIXTURES, "single-leg-ik.pmx")
LEG_OFF = os.path.join(FIXTURES, "ik-toggle-off.vmd")
MARK = "[T100] "

SCRIPT = """
import json

import mmdm


def call(op, **params):
    try:
        answer = mmdm.invoke_operator(op, **params)
        return {"ok": True, "data": answer.get("data"), "error": answer.get("error") or ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None, "exit_code": getattr(exc, "exit_code", None),
                "text": str(exc)[:400],
                "error": (held or {}).get("error") if isinstance(held, dict) else None}


def state():
    return call("state")["data"] or {}


def session(model, motion):
    call("new_project")
    call("open_session", start=0)
    call("set_frame", frame=0)
    call("add_model", path=model)
    call("select_row", row="model:0")
    call("open_motion", path=motion)
    call("set_frame", frame=0)


def rows():
    return (call("row_model")["data"] or {}).get("rows") or []


def totals():
    data = call("row_model")["data"] or {}
    return {key: data.get(key) for key in ("rows_total", "ik_rows", "bone_rows", "morph_rows", "controller_rows")}


def row_of(kind, name):
    for row in rows():
        if row.get("kind") == kind and row.get("name") == name:
            return {key: row.get(key) for key in ("identity", "kind", "name", "level", "parent", "key_frames")}
    return {}


def ik_rows():
    return [{key: row.get(key) for key in ("identity", "kind", "name", "level", "parent", "key_frames")}
            for row in rows() if row.get("kind") in ("ik_goal", "ik_switch")]


def chain_at(frame, name=None):
    call("set_frame", frame=frame)
    for chain in (call("ik_chains")["data"] or {}).get("chains") or []:
        if name is None or chain.get("name") == name:
            return chain
    return {}


def chain_cells(frame, name):
    chain = chain_at(frame, name)
    return {key: chain.get(key) for key in ("name", "driven", "goal_keys", "goal_world")}


out = {}

# A：合成的链（目标住在控制器轨道里），一帧上有骨键、morph 键与链目标的键。
session(__ARMS__, __ARMS_MOTION__)
call("set_frame", frame=10)
out["a_chain"] = chain_at(10, "left_arm_ik")
goal_point = out["a_chain"].get("goal_world") or [0.0, 0.0, 0.0]
out["a_key"] = call("ik_key", chain="left_arm_ik", frame=10,
                    goal=[goal_point[0] + 1.0, goal_point[1], goal_point[2]])
out["a_rows_after_a_key"] = ik_rows()
out["a_totals"] = totals()
bone = row_of("bone", "センター")
out["a_bone_row"] = bone
call("set_frame", frame=10)
call("select_row", row=bone.get("identity") or "")
out["a_bone_key"] = call("keypose", frame=10)
morph = next((row for row in rows() if row.get("kind") == "morph"), {})
out["a_morph_row"] = {key: morph.get(key) for key in ("identity", "name")}
out["a_morph_key"] = call("motion_set_morph_key", morph=morph.get("name"), frame=10, weight=0.25)
out["a_goal_row"] = row_of("ik_goal", "left_arm_ik")
out["a_switch_row"] = row_of("ik_switch", "左手首")
out["a_rows_final"] = ik_rows()

# select_key 认链行的键。
out["a_select"] = call("select_key", row=out["a_goal_row"].get("identity"), frame=10)
out["a_select_missing"] = call("select_key", row=out["a_goal_row"].get("identity"), frame=25)

# delete_key 拿走链目标那一帧的键：ik_chains 说这一帧不再带键。
call("push_checkpoint", label="setup")
out["a_state_setup"] = state()
out["a_delete"] = call("delete_key")
call("push_checkpoint", label="deleted")
out["a_state_deleted"] = state()
out["a_chain_after"] = chain_cells(10, "left_arm_ik")
out["a_value_after"] = call("controller_value", name="left_arm_ik", frame=10)
out["a_undo"] = call("undo")
out["a_chain_undone"] = chain_cells(10, "left_arm_ik")
out["a_value_undone"] = call("controller_value", name="left_arm_ik", frame=10)
out["a_state_undone"] = state()

# 一次 delete_key 涉及骨、morph、链三行：仍是一步撤销。
call("select_key", row=bone.get("identity") or "", frame=10)
call("select_key", row=morph.get("identity") or "", frame=10, mode="add")
call("select_key", row=out["a_goal_row"].get("identity"), frame=10, mode="add")
out["a_state_before_multi"] = state()
out["a_multi_delete"] = call("delete_key")
call("push_checkpoint", label="multi")
out["a_state_multi"] = state()
out["a_multi_chain"] = chain_cells(10, "left_arm_ik")
out["a_multi_morph"] = [row for row in rows() if row.get("identity") == morph.get("identity")]
out["a_multi_bone"] = row_of("bone", "センター")
out["a_multi_undo"] = call("undo")
out["a_multi_state_undone"] = state()
out["a_multi_chain_undone"] = chain_cells(10, "left_arm_ik")
out["a_multi_bone_undone"] = row_of("bone", "センター")
out["a_multi_morph_undone"] = [row for row in rows() if row.get("identity") == morph.get("identity")]

# B：模型自带的链（目标住在骨键里），候选把目标挪到这一帧的键上。
session(__LEG__, __LEG_OFF__)
call("set_frame", frame=0)
out["b_chain"] = chain_at(0)
out["b_goal_row"] = row_of("ik_goal", out["b_chain"].get("name") or "")
out["b_switch_row"] = row_of("ik_switch", out["b_chain"].get("switch_bone") or "")
bone_row = row_of("bone", out["b_chain"].get("goal") or "")
out["b_bone_row"] = bone_row
call("select_row", row=bone_row.get("identity") or "")
call("set_frame", frame=0)
out["b_pose_before"] = call("properties")["data"]["pose"]
px = (out["b_pose_before"].get("translation") or [0.0, 0.0, 0.0])[0]
out["b_candidate"] = px + 1.0
out["b_edit"] = call("edit_pose", phase="preview", component="px", value=out["b_candidate"])
out["b_chain_before"] = chain_cells(0, out["b_chain"].get("name"))
out["b_select"] = call("select_key", row=out["b_goal_row"].get("identity"), frame=0)
out["b_keypose"] = call("keypose", frame=0)
out["b_pose_after"] = call("properties")["data"]["pose"]
out["b_chain_after"] = chain_cells(0, out["b_chain"].get("name"))

# C：开关行。删掉那一帧的关记录，开关回落到 on；Return 把这一帧钉成 on。
session(__ARMS__, __ARMS_MOTION__)
call("set_frame", frame=0)
out["c_off"] = call("ik_key", chain="left_arm_ik", frame=0, driven=False)
out["c_switch_row"] = row_of("ik_switch", "左手首")
out["c_chain_off"] = chain_cells(0, "left_arm_ik")
out["c_select_off"] = call("select_key", row=out["c_switch_row"].get("identity"), frame=0)
out["c_delete_off"] = call("delete_key")
out["c_chain_falls_back"] = chain_cells(0, "left_arm_ik")
out["c_off_again"] = call("ik_key", chain="left_arm_ik", frame=0, driven=False)
out["c_select_off_again"] = call("select_key", row=out["c_switch_row"].get("identity"), frame=0)
out["c_keypose_on"] = call("keypose", frame=0)
out["c_chain_pinned"] = chain_cells(0, "left_arm_ik")

print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""


def fold(value, limit=900):
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)
    return " / ".join(line.strip() for line in text.splitlines() if line.strip())[:limit]


class IkChainRowsCarryKeysTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.host = PortOnAHostWithNoWindow(label="t400-ik-chain-rows")
        script = (SCRIPT.replace("__ARMS__", repr(ARMS)).replace("__ARMS_MOTION__", repr(ARMS_MOTION))
                  .replace("__LEG__", repr(LEG)).replace("__LEG_OFF__", repr(LEG_OFF))
                  .replace("__MARK__", repr(MARK)))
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

    def test_the_rows_carry_a_goal_and_a_switch_for_every_chain(self):
        reading = self.read()
        rows = reading["a_rows_final"]
        kinds = sorted({row.get("kind") for row in rows})
        self.assertEqual(kinds, ["ik_goal", "ik_switch"], fold(rows))
        goal = reading["a_goal_row"]
        self.assertEqual(goal.get("kind"), "ik_goal", fold(goal))
        self.assertEqual(goal.get("name"), "left_arm_ik", "目标行的名字就是链的名字")
        self.assertIn(10, goal.get("key_frames") or [], fold(goal))
        switch = reading["a_switch_row"]
        self.assertEqual(switch.get("kind"), "ik_switch", fold(switch))
        self.assertEqual(switch.get("name"), "左手首", "开关行的名字就是那条开关所在的骨")
        self.assertEqual(reading["a_totals"].get("ik_rows"), 8, "四条链八行: %s" % fold(reading["a_totals"]))
        for row in rows:
            self.assertEqual(row.get("level"), 1, fold(row))
            self.assertEqual(row.get("parent"), "model:0", fold(row))
        derived = reading["b_goal_row"]
        self.assertEqual(derived.get("name"), reading["b_chain"].get("name"))
        self.assertIn(0, derived.get("key_frames") or [], "骨型链的目标行带那根骨的键: %s" % fold(derived))
        derived_switch = reading["b_switch_row"]
        self.assertIn(0, derived_switch.get("key_frames") or [], fold(derived_switch))

        table = run_mmdm("--api-json")
        self.assertEqual(table.returncode, 0, fold(table.stderr))
        document = json.loads(table.stdout)
        names = [entry["name"] for entry in document["operators"]]
        self.assertIn("delete_key", names)
        ik_delete = [name for name in names if "ik" in name and "delete" in name]
        self.assertEqual(ik_delete, [], "IK 没有自己的删除门: %s" % fold(ik_delete))

    def test_select_key_names_a_chain_rows_key(self):
        reading = self.read()
        chosen = reading["a_select"]
        self.assertTrue(chosen.get("ok"), fold(chosen))
        data = chosen.get("data") or {}
        self.assertEqual(data.get("row"), reading["a_goal_row"].get("identity"), fold(data))
        self.assertEqual(data.get("frame"), 10)
        self.assertIs(data.get("written"), True, fold(data))
        missing = reading["a_select_missing"]
        self.assertIs(missing.get("ok"), False, fold(missing))
        self.assertIn("has no key at frame 25", missing.get("text") or "", fold(missing))

    def test_keypose_lands_a_candidates_goal_in_that_bones_key(self):
        reading = self.read()
        self.assertTrue(reading["b_edit"].get("ok"), fold(reading["b_edit"]))
        answer = reading["b_keypose"]
        self.assertTrue(answer.get("ok"), fold(answer))
        data = answer.get("data") or {}
        self.assertIs(data.get("written"), True, fold(data))
        written = [row.get("kind") for row in data.get("rows") or []]
        self.assertIn("ik_goal", written, "Return 落在链的目标那一行上: %s" % fold(data))
        self.assertIn("ik_goal", [row.get("kind") for row in reading["b_keypose"].get("data", {}).get("rows") or []])
        after = (reading["b_pose_after"].get("translation") or [0.0, 0.0, 0.0])[0]
        self.assertAlmostEqual(float(after), float(reading["b_candidate"]), places=4,
                               msg="候选的那个数落在了目标骨的键上: %s" % fold(reading["b_pose_after"]))
        before_point = reading["b_chain_before"].get("goal_world")
        after_point = reading["b_chain_after"].get("goal_world")
        self.assertNotEqual(before_point, after_point, "目标的世界点跟着候选挪了: %r vs %r" % (before_point, after_point))
        self.assertIn(0, reading["b_chain_after"].get("goal_keys") or [])

    def test_a_switch_row_falls_back_to_on_and_pins_on(self):
        reading = self.read()
        self.assertIs(reading["c_chain_off"].get("driven"), False, fold(reading["c_chain_off"]))
        self.assertIn(0, reading["c_switch_row"].get("key_frames") or [], fold(reading["c_switch_row"]))
        self.assertTrue(reading["c_delete_off"].get("ok"), fold(reading["c_delete_off"]))
        self.assertIs(reading["c_chain_falls_back"].get("driven"), True,
                      "删掉那一帧的关记录，开关回落到 on: %s" % fold(reading["c_chain_falls_back"]))
        answer = reading["c_keypose_on"]
        self.assertTrue(answer.get("ok"), fold(answer))
        self.assertIs((answer.get("data") or {}).get("written"), True, fold(answer))
        self.assertEqual([row.get("kind") for row in (answer.get("data") or {}).get("rows") or []], ["ik_switch"])
        self.assertIs(reading["c_chain_pinned"].get("driven"), True,
                      "Return 把这一帧钉成 on: %s" % fold(reading["c_chain_pinned"]))

    def test_delete_key_takes_a_chain_goal_key_and_undo_puts_it_back(self):
        reading = self.read()
        answer = reading["a_delete"]
        self.assertTrue(answer.get("ok"), fold(answer))
        self.assertEqual([row.get("kind") for row in (answer.get("data") or {}).get("rows") or []], ["ik_goal"])
        self.assertNotIn(10, reading["a_chain_after"].get("goal_keys") or [],
                         "ik_chains 说这一帧不再带键: %s" % fold(reading["a_chain_after"]))
        self.assertIs((reading["a_value_after"].get("data") or {}).get("key"), False, fold(reading["a_value_after"]))
        self.assertTrue(reading["a_undo"].get("ok"), fold(reading["a_undo"]))
        self.assertEqual(reading["a_state_undone"].get("edit_identity"),
                         reading["a_state_setup"].get("edit_identity"), "撤销把编辑数据放回删之前那一格")
        self.assertIn(10, reading["a_chain_undone"].get("goal_keys") or [])
        self.assertIs((reading["a_value_undone"].get("data") or {}).get("key"), True)

    def test_one_delete_key_across_rows_is_one_undo_step(self):
        reading = self.read()
        answer = reading["a_multi_delete"]
        self.assertTrue(answer.get("ok"), fold(answer))
        kinds = sorted(row.get("kind") for row in (answer.get("data") or {}).get("rows") or [])
        self.assertEqual(kinds, ["bone", "ik_goal", "morph"], "一次调用删掉三行: %s" % fold(answer))
        self.assertEqual(reading["a_state_multi"].get("undo_cursor"),
                         reading["a_state_before_multi"].get("undo_cursor") + 1,
                         "骨、morph、链三行仍是一步: %s" % fold({"before": reading["a_state_before_multi"],
                                                              "after": reading["a_state_multi"]}))
        self.assertNotIn(10, reading["a_multi_chain"].get("goal_keys") or [])
        self.assertNotIn(10, (reading["a_multi_morph"][0].get("key_frames") if reading["a_multi_morph"] else []),
                         "形态行的那一帧被删掉了")
        self.assertNotIn(10, reading["a_multi_bone"].get("key_frames") or [])
        self.assertTrue(reading["a_multi_undo"].get("ok"), fold(reading["a_multi_undo"]))
        self.assertEqual(reading["a_multi_state_undone"].get("edit_identity"),
                         reading["a_state_before_multi"].get("edit_identity"),
                         "一次撤销把三样一起放回")
        self.assertIn(10, reading["a_multi_chain_undone"].get("goal_keys") or [])
        self.assertIn(10, reading["a_multi_bone_undone"].get("key_frames") or [])
        self.assertTrue(reading["a_multi_morph_undone"], "形态行还在: %s" % fold(reading["a_multi_morph_undone"]))
        self.assertIn(10, reading["a_multi_morph_undone"][0].get("key_frames") or [],
                      "形态行的那一帧回来了: %s" % fold(reading["a_multi_morph_undone"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
