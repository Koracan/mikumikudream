#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 13：约束图搬出编辑数据。

模型值里不再有约束图那段文本，工程文件里也没有对应成员；读一份还带着这个字段的工程被点名拒绝。建图的两条门
（build_ik_graph / build_controllers）与图的两条读数（ik_graph / controller_value）连同 set_controller_value
一起消失：它们的职责已经在 ik_chains / ik_key / ik_collapse 里。求值那一半读的是同一份链计划，所以冷启动的
画面与折出来的键是同一个答案。
"""
import json
import os
import subprocess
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

TMP = tmp_root.tmp_dir("t4101-graph-leaves")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
ARMS = os.path.join(FIXTURES, "arms-without-ik.pmx")
ARMS_MOTION = os.path.join(FIXTURES, "arms-without-ik.vmd")
PROJECT = os.path.join(TMP, "a-chain-stands-on-its-own.mmmproject")
DRIVING = os.path.join(TMP, "a-chain-still-driven.mmmproject")
OLD_PROJECT = os.path.join(TMP, "a-project-with-a-graph.mmmproject")
MARK = "[T101] "
COLD_MARK = "[T101-COLD] "

GONE = ("build_controllers", "build_ik_graph", "ik_graph", "controller_value", "set_controller_value")

SCRIPT = """
import json

import mmdm


def call(op, **params):
    try:
        answer = mmdm.invoke_operator(op, **params)
        return {"ok": True, "data": answer.get("data"), "error": answer.get("error") or ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None, "exit_code": getattr(exc, "exit_code", None), "text": str(exc)[:1600],
                "error": (held or {}).get("error") if isinstance(held, dict) else None}


def state():
    return call("state")["data"] or {}


def rows():
    return (call("row_model")["data"] or {}).get("rows") or []


def row_of(kind, name):
    for row in rows():
        if row.get("kind") == kind and row.get("name") == name:
            return {key: row.get(key) for key in ("identity", "kind", "name", "level", "parent", "key_frames")}
    return {}


def chain_at(frame, name):
    call("set_frame", frame=frame)
    for chain in (call("ik_chains")["data"] or {}).get("chains") or []:
        if chain.get("name") == name:
            return chain
    return {}


def controller_names():
    group = [row for row in rows() if row.get("kind") == "group" and row.get("name") == "controllers"]
    if not group:
        return []
    parent = group[0]["identity"]
    return [row["name"] for row in rows() if row.get("kind") == "controller" and row.get("parent") == parent]


out = {}

# E：极向量在刚打开的模型上就已经在那儿：一个键都没写，也没有建图这个动作。
call("new_project")
call("add_model", path=__ARMS__)
out["e_controllers"] = controller_names()
out["e_pole_row"] = row_of("controller", "left_elbow_pole")
out["e_select_pole"] = call("select_row", row=out["e_pole_row"].get("identity") or "controller:1")

# A：从零开始的一条链：看 -> 写 -> 折，全程没有建图这个动作。
call("new_project")
call("open_session", start=0)
call("add_model", path=__ARMS__)
call("select_row", row="model:0")
call("open_motion", path=__ARMS_MOTION__)
call("set_frame", frame=10)
out["a_chains"] = call("ik_chains")
out["a_chain_before"] = chain_at(10, "left_arm_ik")
goal = out["a_chain_before"].get("goal_world") or [0.0, 0.0, 0.0]
out["a_target"] = [goal[0] + 1.0, goal[1] + 0.5, goal[2]]
out["a_key"] = call("ik_key", chain="left_arm_ik", frame=10, goal=out["a_target"])
out["a_save_driving"] = call("save_project", path=__DRIVING__, encoding="text")
out["a_state_before_fold"] = state()
out["a_fold"] = call("ik_collapse")
call("push_checkpoint", label="fold")
out["a_state_fold"] = state()
out["a_chain_folded"] = chain_at(10, "left_arm_ik")
out["a_save"] = call("save_project", path=__PROJECT__, encoding="text")

# B：链的目标与极向量各是控制器那一组里的一行。
out["b_rows_before"] = [{key: row.get(key) for key in ("identity", "kind", "name")} for row in rows()
                        if row.get("kind") in ("controller", "group")]
pole_target = [goal[0], goal[1] + 1.0, goal[2]]
out["b_pole"] = call("ik_key", chain="left_arm_ik", frame=10, pole=pole_target)
out["b_goal_row"] = row_of("controller", "left_arm_ik")
out["b_controllers"] = controller_names()
out["b_pole_row"] = row_of("controller", "left_elbow_pole")
out["b_rows_after"] = [{key: row.get(key) for key in ("identity", "kind", "name")} for row in rows()
                       if row.get("kind") in ("controller", "group")]

# C：逐格账上不再有图的格子，链计划那一格在。
ledger = call("derived_store")["data"] or {}
out["c_version"] = ledger.get("version")
out["c_held"] = sorted((ledger.get("held") or {}).keys())
out["c_dropped"] = sorted((ledger.get("dropped") or {}).keys())

# D：一份带着本仓不写的成员的工程照常打开，那一格没人读。
with open(__PROJECT__, encoding="utf-8") as handle:
    document = json.load(handle)
out["d_model_members"] = sorted(document["project"]["scene"]["models"][0].keys())
document["project"]["scene"]["models"][0]["ik_graph"] = {"present": False}
with open(__OLD_PROJECT__, "w", encoding="utf-8") as handle:
    json.dump(document, handle, ensure_ascii=False, indent=1)
    handle.write("\\n")
call("new_project")
out["d_open"] = call("open_project", path=__OLD_PROJECT__)

print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

COLD_SCRIPT = """
import json

import mmdm

MARK = __COLD_MARK__
PROJECT = __PROJECT__
WHERE = __WHERE__


def call(op, **params):
    try:
        answer = mmdm.invoke_operator(op, **params)
        return {"ok": True, "data": answer.get("data"), "error": answer.get("error") or ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None, "text": str(exc)[:300],
                "error": (held or {}).get("error") if isinstance(held, dict) else None}


def worlds(path):
    out = {}
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            out[row["bone"]] = row["m"]
    return out


out = {}
out["open"] = call("open_project", path=PROJECT)
call("select_row", row="model:0")
for frame in (9, 10):
    call("set_frame", frame=frame)
    out["dump_%d" % frame] = call("dump_bones", output=WHERE + "/bones-%d.jsonl" % frame)
    out["half_%d" % frame] = ((call("derived_store")["data"] or {}).get("ik_half") or {})
out["chain"] = next((chain for chain in (call("ik_chains")["data"] or {}).get("chains") or []
                     if chain.get("name") == "left_arm_ik"), {})
call("set_frame", frame=10)
out["fold"] = call("ik_collapse")
out["dump_after"] = call("dump_bones", output=WHERE + "/bones-after.jsonl")
out["before"] = worlds(WHERE + "/bones-9.jsonl")
out["at_ten"] = worlds(WHERE + "/bones-10.jsonl")
out["after"] = worlds(WHERE + "/bones-after.jsonl")
out["state"] = call("state")["data"]
print(MARK + json.dumps(out, ensure_ascii=False))
"""


def fold(value, limit=900):
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)
    return " / ".join(line.strip() for line in text.splitlines() if line.strip())[:limit]


def translation(matrix):
    return [float(matrix[3]), float(matrix[7]), float(matrix[11])]


def distance(left, right):
    return sum((float(a) - float(b)) ** 2 for a, b in zip(left, right)) ** 0.5


def at_most(value, limit=1.0):
    return float(value) if value is not None else limit


class TheGraphLeavesTheEditDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.host = PortOnAHostWithNoWindow(label="t4101-graph")
        script = (SCRIPT.replace("__ARMS__", repr(ARMS)).replace("__ARMS_MOTION__", repr(ARMS_MOTION))
                  .replace("__PROJECT__", repr(PROJECT)).replace("__OLD_PROJECT__", repr(OLD_PROJECT))
                  .replace("__DRIVING__", repr(DRIVING)).replace("__MARK__", repr(MARK)))
        cls.answer = run_code(cls.host.port, script)
        cls.reading = None
        if cls.answer.get("status") == "ok":
            for line in (cls.answer.get("stdout") or "").splitlines():
                if line.startswith(MARK):
                    cls.reading = json.loads(line[len(MARK):])
        cls.cold = None
        cold_script = (COLD_SCRIPT.replace("__PROJECT__", repr(DRIVING)).replace("__WHERE__", repr(TMP))
                       .replace("__COLD_MARK__", repr(COLD_MARK)))
        cold_path = os.path.join(TMP, "cold-start.py")
        with open(cold_path, "w", encoding="utf-8") as handle:
            handle.write(cold_script)
        cls.cold_run = run_mmdm("python", cold_path)
        if cls.cold_run.returncode == 0:
            for line in (cls.cold_run.stdout or "").splitlines():
                if line.startswith(COLD_MARK):
                    cls.cold = json.loads(line[len(COLD_MARK):])

    @classmethod
    def tearDownClass(cls):
        cls.host.close()

    def read(self):
        self.assertEqual(self.answer.get("status"), "ok", fold(self.answer))
        self.assertIsNotNone(self.reading, "脚本没有打出读数那一行: %s" % fold(self.answer))
        return self.reading

    def cold_read(self):
        self.assertEqual(self.cold_run.returncode, 0, fold(self.cold_run.stderr or self.cold_run.stdout))
        self.assertIsNotNone(self.cold, "冷启动那一段没有打出读数: %s" % fold(self.cold_run.stdout))
        return self.cold

    def test_the_five_names_are_gone_from_the_table(self):
        table = run_mmdm("--api-json")
        self.assertEqual(table.returncode, 0, fold(table.stderr))
        document = json.loads(table.stdout)
        names = [entry["name"] for entry in document["operators"]]
        for gone in GONE:
            self.assertNotIn(gone, names, "%s 还在表里" % gone)
        for kept in ("ik_chains", "ik_key", "ik_collapse", "delete_key", "keypose"):
            self.assertIn(kept, names, kept)
        reading = self.read()
        self.assertEqual(reading["d_model_members"], ["identity", "motion", "reference", "transform"],
                         "工程文件里没有图那个成员: %s" % fold(reading["d_model_members"]))

    def test_a_project_that_still_carries_a_graph_still_opens(self):
        reading = self.read()
        answer = reading["d_open"]
        self.assertIs(answer.get("ok"), True, "带着本仓不写的成员也照常打开: %s" % fold(answer))
        self.assertEqual((answer.get("data") or {}).get("instances"), 1,
                         "打开的是那一份工程，不多不少: %s" % fold(answer))

    def test_a_chain_is_read_written_and_folded_with_no_build_call(self):
        reading = self.read()
        self.assertTrue(reading["a_chains"].get("ok"), fold(reading["a_chains"]))
        self.assertTrue(any(chain.get("name") == "left_arm_ik"
                            for chain in (reading["a_chains"].get("data") or {}).get("chains") or []))
        self.assertTrue(reading["a_key"].get("ok"), fold(reading["a_key"]))
        self.assertIs((reading["a_key"].get("data") or {}).get("written"), True, fold(reading["a_key"]))
        fold_data = (reading["a_fold"].get("data") or {})
        self.assertTrue(reading["a_fold"].get("ok"), fold(reading["a_fold"]))
        self.assertIs(fold_data.get("written"), True, fold(fold_data))
        self.assertGreaterEqual(int(fold_data.get("chains") or 0), 1, fold(fold_data))
        self.assertGreaterEqual(int(fold_data.get("solves") or 0), 1, fold(fold_data))
        self.assertEqual(reading["a_chain_folded"].get("goal_keys"), [], "折过的帧不再带目标键")
        self.assertIs(reading["a_chain_folded"].get("driven"), False, "折过的帧开关是关")
        self.assertGreater(reading["a_state_fold"].get("undo_depth") or 0,
                           reading["a_state_before_fold"].get("undo_depth") or 0, "折链是一步")

    def test_a_cold_start_solves_the_chain_and_the_fold_writes_that_pose(self):
        cold = self.cold_read()
        self.assertTrue(cold["open"].get("ok"), fold(cold["open"]))
        chain = cold["chain"]
        self.assertTrue(chain, "冷启动也要读到这条链")
        wrist = chain.get("end_bone")
        half_nine = cold["half_9"]
        half_ten = cold["half_10"]
        self.assertEqual(int(half_nine.get("solved") or 0), 0, "第 9 帧没有东西可解")
        self.assertGreaterEqual(int(half_ten.get("solved") or 0), 1,
                                "冷启动的第一次读就把这一帧解了: %s" % fold(half_ten))
        self.assertLessEqual(at_most(half_ten.get("max_residual")), 1.0e-3, fold(half_ten))
        moved = distance(translation(cold["at_ten"][wrist]), translation(cold["before"][wrist]))
        self.assertGreater(moved, 1.0, "画面上的腕站在解算的姿势上，不是作者那一帧的 FK: 只挪了 %r" % moved)
        fold_data = cold["fold"].get("data") or {}
        self.assertIs(fold_data.get("written"), True, fold(fold_data))
        self.assertLessEqual(at_most(fold_data.get("worst_replay")), 1.0e-3, fold(fold_data))
        self.assertLessEqual(at_most(fold_data.get("worst_residual")), 1.0e-3, fold(fold_data))
        after = distance(translation(cold["after"][wrist]), translation(cold["at_ten"][wrist]))
        self.assertLessEqual(after, 1.0e-3,
                             "折出来的键重放的就是冷启动画面上的那个姿势: 差 %r" % after)

    def test_the_ledger_keeps_the_chain_plan_and_no_graph_cell(self):
        reading = self.read()
        self.assertEqual(reading["c_version"], 11, "逐格账的版本号跟着格子走")
        self.assertIn("chain_plans", reading["c_held"])
        for gone in ("parsed_graphs", "derived_graphs", "controller_graph"):
            self.assertNotIn(gone, reading["c_held"], gone)
            self.assertNotIn(gone, reading["c_dropped"], gone)

    def test_the_poles_are_there_before_a_single_key_is_written(self):
        reading = self.read()
        self.assertIn("left_elbow_pole", reading["e_controllers"],
                      "一个键都没写，极向量也在控制器那一组里有自己的一行: %s" % fold(reading["e_controllers"]))
        self.assertIn("right_elbow_pole", reading["e_controllers"], fold(reading["e_controllers"]))
        self.assertIn("left_arm_ik", reading["e_controllers"],
                      "链的目标就是一个控制器，所以它也在那一组里有自己的一行: %s" % fold(reading["e_controllers"]))
        self.assertEqual(reading["e_pole_row"].get("key_frames"), [], fold(reading["e_pole_row"]))
        selected = reading["e_select_pole"]
        self.assertTrue(selected.get("ok"), fold(selected))
        self.assertEqual((selected.get("data") or {}).get("controller"), "left_elbow_pole",
                         "这一行点得中，选中的就是它: %s" % fold(selected))

    def test_the_controller_rows_carry_the_goal_and_the_pole(self):
        reading = self.read()
        self.assertTrue(reading["b_pole"].get("ok"), fold(reading["b_pole"]))
        self.assertIs((reading["b_pole"].get("data") or {}).get("written"), True, fold(reading["b_pole"]))
        goal_row = reading["b_goal_row"]
        self.assertEqual(goal_row.get("kind"), "controller", fold(goal_row))
        self.assertEqual(goal_row.get("name"), "left_arm_ik")
        self.assertEqual(goal_row.get("parent"), "group:controller", "目标那一行就在控制器组里: %s" % fold(goal_row))
        self.assertEqual(reading["b_pole_row"].get("key_frames"), [10],
                         "写过的极向量键落在极向量自己那一行上: %s" % fold(reading["b_pole_row"]))
        self.assertIn("left_elbow_pole", reading["b_controllers"], "极向量在控制器那一组里有自己的一行: %s"
                      % fold(reading["b_controllers"]))
        self.assertIn("left_arm_ik", reading["b_controllers"],
                      "链的目标也在那一组里，而且只有这一行: %s" % fold(reading["b_controllers"]))
        self.assertEqual(reading["b_pole_row"].get("kind"), "controller", fold(reading["b_pole_row"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
