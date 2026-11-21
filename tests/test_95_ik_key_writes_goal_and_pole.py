#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 11：ik_key 的第二半，目标与极向量。

世界坐标写进去以后落在链自己的家里：模型自带的链落在 IK 骨自己的键上，合成的链落在它自己的控制器轨道上（第一次
写就把轨道长出来）。省略的格保留这一帧现在显示的值；同一个世界点写两次是 no_op，换一个点是替换；一次调用是一步
撤销，因这次调用才长出来的轨道随撤销一起消失；写进去的点能由 ik_chains 原样读回来。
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

TMP = tmp_root.tmp_dir("t495-ik-key-goal-pole")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
#: 自带一条腿 IK：骨型链（目标住在那根 IK 骨自己的键里）。
LEG = os.path.join(FIXTURES, "single-leg-ik.pmx")
OFF = os.path.join(FIXTURES, "ik-toggle-off.vmd")
#: 手臂上没有 PMX IK：目标与极向量都住在各自的控制器轨道里。
ARMS = os.path.join(FIXTURES, "arms-without-ik.pmx")
ARMS_MOTION = os.path.join(FIXTURES, "arms-without-ik.vmd")
SAVED_FIRST = os.path.join(TMP, "first.mmdm.json")
SAVED_REPLACED = os.path.join(TMP, "replaced.mmdm.json")
MARK = "[T495] "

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


def chain_at(frame, name=None):
    call("set_frame", frame=frame)
    for chain in (call("ik_chains")["data"] or {}).get("chains") or []:
        if name is None or chain.get("name") == name:
            return chain
    return {}


def a_session(model, motion):
    call("new_project")
    call("open_session", start=0)
    call("set_frame", frame=0)
    call("add_model", path=model)
    call("select_row", row="model:0")
    call("open_motion", path=motion)
    call("set_frame", frame=0)


def saved(where):
    with open(where, encoding="utf-8") as handle:
        return json.load(handle)


def bone_row(name):
    found = []

    def walk(node):
        if isinstance(node, dict):
            identity = node.get("identity") or ""
            if identity.startswith("bone:") and node.get("name") == name:
                found.append(identity)
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(call("row_model")["data"])
    return found[0] if found else ""


def controller_tracks(where):
    return saved(where)["scene"]["models"][0]["motion"]["controller_tracks"]


out = {}

# A：骨型链（自带 PMX IK），目标写进那根骨在这一帧的键。
a_session(__LEG__, __OFF__)
out["a_before"] = chain_at(0)
out["a_row"] = bone_row(out["a_before"].get("goal") or "")
call("select_row", row=out["a_row"])
out["a_key_before"] = call("properties")["data"]["pose"]
call("push_checkpoint", label="setup")
out["a_state_setup"] = state()
go = out["a_before"].get("goal_world") or [0.0, 0.0, 0.0]
out["a_target"] = [go[0] + 1.0, go[1] + 2.0, go[2] + 3.0]
out["a_goal"] = call("ik_key", chain=out["a_before"].get("name"), frame=0, goal=out["a_target"])
call("push_checkpoint", label="goal")
out["a_state_written"] = state()
out["a_key_after"] = call("properties")["data"]["pose"]
out["a_chain_after"] = chain_at(0)
out["a_goal_again"] = call("ik_key", chain=out["a_before"].get("name"), frame=0, goal=out["a_target"])
out["a_step_again"] = call("push_checkpoint", label="again")
out["a_state_noop"] = state()
out["a_undo"] = call("undo")
out["a_chain_undone"] = chain_at(0)
out["a_state_undone"] = state()
out["a_key_undone"] = call("properties")["data"]["pose"]

# B：合成的链，第一次写值就把轨道长出来；同一帧再写是替换。
a_session(__ARMS__, __ARMS_MOTION__)
call("set_frame", frame=10)
out["b_before"] = chain_at(10, "left_arm_ik")
out["b_before_value"] = call("controller_value", name="left_arm_ik")
gb = out["b_before"].get("goal_world") or [0.0, 0.0, 0.0]
out["b_target"] = [gb[0] + 1.0, gb[1] + 0.5, gb[2] - 1.0]
out["b_goal"] = call("ik_key", chain="left_arm_ik", frame=10, goal=out["b_target"])
out["b_value_after"] = call("controller_value", name="left_arm_ik")
out["b_chain_after"] = chain_at(10, "left_arm_ik")
out["b_saved_first"] = call("save_project", path=__SAVED_FIRST__)
out["b_tracks_first"] = controller_tracks(__SAVED_FIRST__)
out["b_target_again"] = [out["b_target"][0] + 1.0, out["b_target"][1], out["b_target"][2]]
out["b_goal_again"] = call("ik_key", chain="left_arm_ik", frame=10, goal=out["b_target_again"])
out["b_value_replaced"] = call("controller_value", name="left_arm_ik")
out["b_chain_replaced"] = chain_at(10, "left_arm_ik")
out["b_saved_replaced"] = call("save_project", path=__SAVED_REPLACED__)
out["b_tracks_replaced"] = controller_tracks(__SAVED_REPLACED__)

# C：只给 goal 时 pole 不动，只给 pole 时目标不动。
a_session(__ARMS__, __ARMS_MOTION__)
call("set_frame", frame=10)
out["c_before"] = chain_at(10, "left_arm_ik")
pb = out["c_before"].get("pole_world") or [0.0, 0.0, 0.0]
out["c_pole_target"] = [pb[0] - 0.5, pb[1] + 1.0, pb[2] + 0.25]
out["c_pole"] = call("ik_key", chain="left_arm_ik", frame=10, pole=out["c_pole_target"])
out["c_after_pole"] = chain_at(10, "left_arm_ik")
gb = out["c_after_pole"].get("goal_world") or [0.0, 0.0, 0.0]
out["c_goal_target"] = [gb[0] + 0.25, gb[1], gb[2]]
out["c_goal"] = call("ik_key", chain="left_arm_ik", frame=10, goal=out["c_goal_target"])
out["c_after_goal"] = chain_at(10, "left_arm_ik")
out["c_pole_value_after_goal"] = call("controller_value", name="left_elbow_pole")

# D：一次调用是一步撤销；因这次调用才长出来的轨道随撤销一起消失。
a_session(__ARMS__, __ARMS_MOTION__)
call("set_frame", frame=10)
out["d_before"] = chain_at(10, "left_arm_ik")
out["d_before_value"] = call("controller_value", name="left_arm_ik")
call("push_checkpoint", label="setup")
out["d_state_setup"] = state()
gd = out["d_before"].get("goal_world") or [0.0, 0.0, 0.0]
out["d_target"] = [gd[0] + 1.0, gd[1], gd[2]]
out["d_goal"] = call("ik_key", chain="left_arm_ik", frame=10, goal=out["d_target"])
call("push_checkpoint", label="goal")
out["d_state_written"] = state()
out["d_value_after"] = call("controller_value", name="left_arm_ik")
out["d_undo"] = call("undo")
out["d_value_undone"] = call("controller_value", name="left_arm_ik")
out["d_chain_undone"] = chain_at(10, "left_arm_ik")
out["d_state_undone"] = state()

print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""


def fold(value, limit=900):
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)
    return " / ".join(line.strip() for line in text.splitlines() if line.strip())[:limit]


class IkKeyWritesGoalAndPoleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.host = PortOnAHostWithNoWindow(label="t495-ik-key-values")
        script = (SCRIPT.replace("__LEG__", repr(LEG)).replace("__OFF__", repr(OFF))
                  .replace("__ARMS__", repr(ARMS)).replace("__ARMS_MOTION__", repr(ARMS_MOTION))
                  .replace("__SAVED_FIRST__", repr(SAVED_FIRST))
                  .replace("__SAVED_REPLACED__", repr(SAVED_REPLACED))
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

    def written(self, answer):
        self.assertTrue(answer.get("ok"), fold(answer))
        data = answer.get("data") or {}
        self.assertIs(data.get("written"), True, "这一笔应当落成: %s" % fold(data))
        return data

    def near_point(self, got, want, what, eps=1e-4):
        self.assertEqual(len(got or []), len(want or []), "%s 不是同一个点: %r vs %r" % (what, got, want))
        for at, (a, b) in enumerate(zip(got, want)):
            self.assertLessEqual(abs(float(a) - float(b)), eps,
                                 "%s 的第 %d 个坐标是 %r，要的是 %r" % (what, at, a, b))

    def test_a_bone_goal_lands_in_that_bones_key(self):
        reading = self.read()
        before = reading["a_before"]
        self.assertEqual(before.get("goal_home"), "bone", fold(before))
        self.assertTrue(reading["a_row"], "目标骨的行走身份要在行模型里找得到")
        written = self.written(reading["a_goal"])
        self.assertEqual(written.get("goal_home"), "bone", "答复说值住在骨键: %s" % fold(written))
        self.assertEqual(written.get("goal"), before.get("goal"))
        key_before = reading["a_key_before"]
        key_after = reading["a_key_after"]
        self.assertNotEqual(key_after.get("translation"), key_before.get("translation"),
                            "写目标之后那根骨这一帧的键变了")
        self.near_point(key_after.get("translation"), written.get("goal_value"),
                        "答复声明的键值与 properties 读到的键")

    def test_a_generated_goal_grows_its_track_on_the_first_write(self):
        reading = self.read()
        self.assertEqual((reading["b_before_value"].get("data") or {}).get("kind"), "missing",
                         "这一笔之前这条链还没有控制器轨道")
        first = self.written(reading["b_goal"])
        self.assertEqual(first.get("goal_home"), "controller", "答复说值住在轨道: %s" % fold(first))
        value = reading["b_value_after"].get("data") or {}
        self.assertEqual(value.get("kind"), "controller", "第一次写值就该长出轨道: %s" % fold(value))
        self.assertIs(value.get("key"), True)
        self.near_point(value.get("value"), first.get("goal_value"), "答复声明的轨道值与 controller_value 读到的值")
        self.assertEqual(value.get("parent"), reading["b_before"].get("capture_bone"),
                         "长出来的轨道捕获在计划说的那根骨的空间里")
        self.near_point(value.get("rest"), reading["b_before"].get("goal_rest"), "长出来的轨道捕获在计划的捕获位置")
        self.assertEqual(reading["b_chain_after"].get("goal_keys"), [10], "这一帧从此带键")
        self.near_point(reading["b_chain_after"].get("goal_world"), reading["b_target"],
                        "ik_chains 读回写进去的世界点")
        track = [one for one in reading["b_tracks_first"] if one.get("name") == "left_arm_ik"]
        self.assertEqual(len(track), 1, "落盘的工程里这一条控制器轨道在")
        self.assertEqual([key.get("frame") for key in track[0]["keys"]], [10])
        self.near_point(track[0]["keys"][0].get("position"), first.get("goal_value"), "落盘轨道上的键值")

        second = self.written(reading["b_goal_again"])
        self.assertEqual(second.get("goal_home"), "controller")
        replaced = reading["b_value_replaced"].get("data") or {}
        self.near_point(replaced.get("value"), second.get("goal_value"), "替换之后轨道上的值")
        track = [one for one in reading["b_tracks_replaced"] if one.get("name") == "left_arm_ik"]
        self.assertEqual([key.get("frame") for key in track[0]["keys"]], [10],
                         "同一帧再写是替换，不是第二条记录")
        self.near_point(track[0]["keys"][0].get("position"), second.get("goal_value"), "替换之后落盘的键值")
        self.near_point(reading["b_chain_replaced"].get("goal_world"), reading["b_target_again"],
                        "ik_chains 读回替换后的世界点")

    def test_naming_one_value_keeps_the_other(self):
        reading = self.read()
        before = reading["c_before"]
        self.assertTrue(self.written(reading["c_pole"]))
        after_pole = reading["c_after_pole"]
        self.near_point(after_pole.get("goal_world"), before.get("goal_world"),
                        "只写极向量时目标不动")
        self.near_point(after_pole.get("pole_world"), reading["c_pole_target"],
                        "ik_chains 读回写进去的极向量")
        self.assertTrue(self.written(reading["c_goal"]))
        after_goal = reading["c_after_goal"]
        self.near_point(after_goal.get("pole_world"), after_pole.get("pole_world"),
                        "只写目标时极向量不动")
        self.near_point(after_goal.get("goal_world"), reading["c_goal_target"],
                        "ik_chains 读回写进去的目标")
        self.assertEqual((reading["c_pole"].get("data") or {}).get("pole_home"), "controller")
        self.assertEqual((reading["c_goal"].get("data") or {}).get("goal_home"), "controller")
        pole_value = reading["c_pole_value_after_goal"].get("data") or {}
        self.near_point(pole_value.get("value"), (reading["c_goal"].get("data") or {}).get("pole_value"),
                        "只写目标时极向量的值不动（答复与 controller_value 读的是同一份）")

    def test_the_world_point_comes_back_through_the_reading(self):
        reading = self.read()
        self.assertNotEqual(reading["a_before"].get("goal_world"), reading["a_target"],
                            "写之前与写之后的点不是同一个（判据才有意义）")
        self.near_point(reading["a_chain_after"].get("goal_world"), reading["a_target"],
                        "骨型链：写进去的世界点由 ik_chains 原样读回")
        self.near_point(reading["b_chain_after"].get("goal_world"), reading["b_target"],
                        "合成链：写进去的世界点由 ik_chains 原样读回")
        self.near_point(reading["c_after_goal"].get("pole_world"), reading["c_pole_target"],
                        "合成链的极向量来回一次是同一个点")

    def test_one_call_is_one_undo_step_and_a_new_track_leaves_with_it(self):
        reading = self.read()
        setup = reading["d_state_setup"]
        written = reading["d_state_written"]
        self.assertEqual(written.get("undo_depth"), setup.get("undo_depth") + 1,
                         "这一笔正好压成一格: %s" % fold({"setup": setup, "written": written}))
        self.assertTrue(reading["d_undo"].get("ok"), fold(reading["d_undo"]))
        self.assertEqual((reading["d_value_undone"].get("data") or {}).get("kind"), "missing",
                         "因这次调用才长出来的轨道随撤销一起消失")
        undone = reading["d_chain_undone"]
        self.assertEqual(undone.get("goal_keys"), [], "撤销之后这一帧不再带键")
        self.near_point(undone.get("goal_world"), reading["d_before"].get("goal_world"),
                        "撤销之后目标回到写之前那一帧显示的点")
        self.assertEqual(reading["d_state_undone"].get("edit_identity"), setup.get("edit_identity"),
                         "撤销把编辑数据放回写之前那一格")

    def test_the_table_declares_the_two_cells(self):
        table = run_mmdm("--api-json")
        self.assertEqual(table.returncode, 0, fold(table.stderr))
        document = json.loads(table.stdout)
        entries = [entry for entry in document["operators"] if entry["name"] == "ik_key"]
        self.assertEqual(len(entries), 1, "算子表里这条名字只有一条")
        entry = entries[0]
        self.assertIs(entry["visible"], True)
        self.assertEqual(entry["writes"], ["document"])
        params = {param["name"]: param for param in entry["params"]}
        for name in ("chain", "frame"):
            self.assertIs(params[name]["required"], True, name)
        for name in ("driven", "goal", "pole", "model"):
            self.assertIs(params[name]["required"], False, name)
        for name in ("goal", "pole"):
            self.assertEqual(params[name]["type"], "numbers", name)
        fields = [field["name"] for field in entry["data"]["fields"]]
        for name in ("driven", "switch_bone", "goal", "goal_home", "goal_value",
                     "pole", "pole_home", "pole_value", "written", "no_op"):
            self.assertIn(name, fields, "答复里声明了 %s" % name)


if __name__ == "__main__":
    unittest.main(verbosity=2)
