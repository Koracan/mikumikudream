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
OLD_PROJECT = os.path.join(TMP, "a-project-with-a-graph.mmmproject")
MARK = "[T101] "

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
out["a_state_before_fold"] = state()
out["a_fold"] = call("ik_collapse")
call("push_checkpoint", label="fold")
out["a_state_fold"] = state()
out["a_chain_folded"] = chain_at(10, "left_arm_ik")

# B：极向量的控制器行留着，链的目标不再出第二行。
out["b_rows_before"] = [{key: row.get(key) for key in ("identity", "kind", "name")} for row in rows()
                        if row.get("kind") in ("ik_goal", "ik_switch", "controller", "group")]
pole_target = [goal[0], goal[1] + 1.0, goal[2]]
out["b_pole"] = call("ik_key", chain="left_arm_ik", frame=10, pole=pole_target)
out["b_goal_row"] = row_of("ik_goal", "left_arm_ik")
out["b_controllers"] = controller_names()
out["b_pole_row"] = row_of("controller", "left_elbow_pole")
out["b_rows_after"] = [{key: row.get(key) for key in ("identity", "kind", "name")} for row in rows()
                       if row.get("kind") in ("ik_goal", "ik_switch", "controller", "group")]

# C：逐格账上不再有图的格子，链计划那一格在。
ledger = call("derived_store")["data"] or {}
out["c_version"] = ledger.get("version")
out["c_held"] = sorted((ledger.get("held") or {}).keys())
out["c_dropped"] = sorted((ledger.get("dropped") or {}).keys())

# D：一份带着图字段的旧工程被点名拒绝。这一臂不带键：含键的工程这一版还写不出文件。
call("new_project")
call("add_model", path=__ARMS__)
call("select_row", row="model:0")
out["d_save"] = call("save_project", path=__PROJECT__)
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
        self.assertEqual(reading["d_model_members"], ["identity", "reference", "transform"],
                         "工程文件里没有图那个成员: %s" % fold(reading["d_model_members"]))

    def test_a_project_that_still_carries_a_graph_is_refused_by_name(self):
        reading = self.read()
        answer = reading["d_open"]
        self.assertIs(answer.get("ok"), False, "带图字段的旧工程不被读: %s" % fold(answer))
        text = answer.get("text") or ""
        self.assertIn("ik_graph", text, fold(text))
        self.assertIn("derived", text, "拒绝语说的是图现在是派生的: %s" % fold(text))
        self.assertIn("project.scene.models[0].ik_graph", text, "拒绝语点名是哪一个模型的哪一个成员: %s"
                      % fold(text))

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

    def test_the_ledger_keeps_the_chain_plan_and_no_graph_cell(self):
        reading = self.read()
        self.assertEqual(reading["c_version"], 11, "逐格账的版本号跟着格子走")
        self.assertIn("chain_plans", reading["c_held"])
        for gone in ("parsed_graphs", "derived_graphs", "controller_graph"):
            self.assertNotIn(gone, reading["c_held"], gone)
            self.assertNotIn(gone, reading["c_dropped"], gone)

    def test_the_controller_rows_carry_only_what_no_chain_owns(self):
        reading = self.read()
        self.assertTrue(reading["b_pole"].get("ok"), fold(reading["b_pole"]))
        self.assertIs((reading["b_pole"].get("data") or {}).get("written"), True, fold(reading["b_pole"]))
        goal_row = reading["b_goal_row"]
        self.assertEqual(goal_row.get("kind"), "ik_goal", fold(goal_row))
        self.assertEqual(goal_row.get("name"), "left_arm_ik")
        self.assertIn("left_elbow_pole", reading["b_controllers"], "极向量在控制器那一组里有自己的一行: %s"
                      % fold(reading["b_controllers"]))
        self.assertNotIn("left_arm_ik", reading["b_controllers"],
                         "链的目标不再在控制器组里出第二行: %s" % fold(reading["b_controllers"]))
        self.assertEqual(reading["b_pole_row"].get("kind"), "controller", fold(reading["b_pole_row"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
