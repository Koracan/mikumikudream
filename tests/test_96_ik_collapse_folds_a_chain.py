#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 10：折链读派生、写一步。

一条由控制器驱动的链折成 FK：解出来的旋转写进骨键，那几帧的开关写成关，控制器上的目标键丢掉，三样在同一步里。
链读的是模型自己的骨架算出来的计划，所以冷启动（不跑任何"建图"）一样能折。折两次与折一次逐字节相同；一次撤销
把三样一起放回；画面不动。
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

TMP = tmp_root.tmp_dir("t496-ik-collapse")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
ARMS = os.path.join(FIXTURES, "arms-without-ik.pmx")
ARMS_MOTION = os.path.join(FIXTURES, "arms-without-ik.vmd")
LEG = os.path.join(FIXTURES, "single-leg-ik.pmx")
LEG_OFF = os.path.join(FIXTURES, "ik-toggle-off.vmd")
PROJECT = os.path.join(TMP, "folded.mmdm.json")
DUMP_BEFORE = os.path.join(TMP, "before")
DUMP_AFTER = os.path.join(TMP, "after")
DUMP_UNDONE = os.path.join(TMP, "undone")
MARK = "[T496] "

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


def chain_at(frame, name=None):
    call("set_frame", frame=frame)
    for chain in (call("ik_chains")["data"] or {}).get("chains") or []:
        if name is None or chain.get("name") == name:
            return chain
    return {}


def chain_cells(frame, name):
    chain = chain_at(frame, name)
    return {key: chain.get(key) for key in ("name", "driven", "goal_keys", "goal_world", "switch_bone")}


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


def anim_rotation(bone, frame):
    call("set_frame", frame=frame)
    call("select_row", row=bone_row(bone))
    return (call("properties")["data"] or {}).get("pose") or {}


def dump_worlds(where, frames):
    out = {}
    for frame in frames:
        call("set_frame", frame=frame)
        answer = call("dump_bones", output=where + "-" + str(frame) + ".jsonl")
        if not answer.get("ok"):
            return {"ok": False, "problem": answer.get("text") or answer.get("error")}
        with open(answer["data"]["path"], encoding="utf-8") as handle:
            for line in handle:
                row = json.loads(line)
                out[str(frame) + ":" + row["bone"]] = row["m"]
    return {"ok": True, "worlds": out}


def saved_project():
    answer = call("save_project", path=__PROJECT__)
    if not answer.get("ok"):
        return {"ok": False, "problem": answer.get("text") or answer.get("error")}
    with open(__PROJECT__, "rb") as handle:
        raw = handle.read()
    return {"ok": True, "bytes": raw.hex(), "document": json.loads(raw.decode("utf-8"))}


def bone_key(document, bone, frame):
    for track in document["scene"]["models"][0]["motion"]["bone_tracks"]:
        if track.get("name") != bone:
            continue
        for key in track.get("keys") or []:
            if key.get("frame") == frame:
                return key
    return None


out = {}

# 旧名字与一个从来没有过的名字：这两条答复不可分辨。
out["old_name"] = call("collapse_controllers")
out["ghost_name"] = call("no_such_operator_0x5f")

# A：冷启动（没有任何建图调用），合成链在帧 10 与 20 上被控制器驱动。
session(__ARMS__, __ARMS_MOTION__)
call("set_frame", frame=10)
first = chain_at(10, "left_arm_ik")
out["a_chain_before_10"] = chain_cells(10, "left_arm_ik")
goal_10 = first.get("goal_world") or [0.0, 0.0, 0.0]
out["a_target_10"] = [goal_10[0] + 1.0, goal_10[1], goal_10[2]]
out["a_key_10"] = call("ik_key", chain="left_arm_ik", frame=10, goal=out["a_target_10"])
second = chain_at(20, "left_arm_ik")
goal_20 = second.get("goal_world") or [0.0, 0.0, 0.0]
out["a_target_20"] = [goal_20[0] + 2.0, goal_20[1], goal_20[2]]
out["a_key_20"] = call("ik_key", chain="left_arm_ik", frame=20, goal=out["a_target_20"])
out["a_elbow"] = (first.get("bones") or [None, None])[1]
out["a_wrist"] = first.get("end_bone")
out["a_chain_driving_10"] = chain_cells(10, "left_arm_ik")
out["a_chain_driving_20"] = chain_cells(20, "left_arm_ik")
out["a_value_before"] = call("controller_value", name="left_arm_ik", frame=10)
out["a_rotation_before"] = anim_rotation(out["a_elbow"], 10)
out["a_world_before"] = dump_worlds(__DUMP_BEFORE__, [10, 20])
out["a_saved_before"] = saved_project()
call("push_checkpoint", label="setup")
out["a_state_setup"] = state()

out["a_fold"] = call("ik_collapse")
call("push_checkpoint", label="fold")
out["a_state_fold"] = state()
out["a_chain_after_10"] = chain_cells(10, "left_arm_ik")
out["a_chain_after_20"] = chain_cells(20, "left_arm_ik")
out["a_value_after"] = call("controller_value", name="left_arm_ik", frame=10)
out["a_rotation_after"] = anim_rotation(out["a_elbow"], 10)
out["a_world_after"] = dump_worlds(__DUMP_AFTER__, [10, 20])
out["a_saved_after"] = saved_project()
out["a_key_after_in_project"] = bone_key(out["a_saved_after"]["document"], out["a_elbow"], 10)

# 折第二次：no_op，编辑数据逐字节不变。
out["a_state_before_noop"] = state()
out["a_fold_again"] = call("ik_collapse")
out["a_state_after_noop"] = state()
out["a_saved_again"] = saved_project()

# 一次撤销把那三样一起放回。
out["a_undo"] = call("undo")
out["a_chain_undone_10"] = chain_cells(10, "left_arm_ik")
out["a_value_undone"] = call("controller_value", name="left_arm_ik", frame=10)
out["a_rotation_undone"] = anim_rotation(out["a_elbow"], 10)
out["a_world_undone"] = dump_worlds(__DUMP_UNDONE__, [10])
out["a_state_undone"] = state()

# B：模型自带的骨型链，目标住在骨键里，没有可折的东西：答复 no_op，那根骨的键不动。
session(__LEG__, __LEG_OFF__)
call("set_frame", frame=0)
leg = chain_at(0)
out["b_chain_before"] = {key: leg.get(key) for key in ("name", "goal", "goal_home", "driven", "goal_keys")}
out["b_rotation_before"] = anim_rotation(leg.get("goal"), 0)
call("push_checkpoint", label="setup")
out["b_state_setup"] = state()
out["b_fold"] = call("ik_collapse")
out["b_chain_after"] = {key: chain_at(0).get(key) for key in ("name", "goal", "driven", "goal_keys")}
out["b_rotation_after"] = anim_rotation(leg.get("goal"), 0)
out["b_state_after"] = state()

print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""


def fold(value, limit=900):
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)
    return " / ".join(line.strip() for line in text.splitlines() if line.strip())[:limit]


class IkCollapseFoldsAChainTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.host = PortOnAHostWithNoWindow(label="t496-ik-collapse")
        script = (SCRIPT.replace("__ARMS__", repr(ARMS)).replace("__ARMS_MOTION__", repr(ARMS_MOTION))
                  .replace("__LEG__", repr(LEG)).replace("__LEG_OFF__", repr(LEG_OFF))
                  .replace("__PROJECT__", repr(PROJECT))
                  .replace("__DUMP_BEFORE__", repr(DUMP_BEFORE))
                  .replace("__DUMP_AFTER__", repr(DUMP_AFTER))
                  .replace("__DUMP_UNDONE__", repr(DUMP_UNDONE))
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

    def near(self, got, want, what, eps=1e-4):
        self.assertLessEqual(abs(float(got) - float(want)), eps, "%s 是 %r，要的是 %r" % (what, got, want))

    def near_point(self, got, want, what, eps=1e-4):
        self.assertEqual(len(got or []), len(want or []), "%s 不是同一个点: %r vs %r" % (what, got, want))
        for at, (a, b) in enumerate(zip(got, want)):
            self.near(a, b, "%s 的第 %d 个坐标" % (what, at), eps)

    def near_matrix(self, got, want, what, eps=1e-4):
        self.assertEqual(len(got or []), 16, what)
        self.assertEqual(len(want or []), 16, what)
        for at, (a, b) in enumerate(zip(got, want)):
            self.near(a, b, "%s 的第 %d 格" % (what, at), eps)

    def worlds(self, key, frames):
        reading = self.read()
        dumped = reading[key]
        self.assertIs(dumped.get("ok"), True, "骨骼转储失败: %s" % fold(dumped))
        return {frame: dumped["worlds"] for frame in frames}

    def test_collapse_controllers_is_gone_and_ik_collapse_is_here(self):
        reading = self.read()
        old = reading["old_name"]
        ghost = reading["ghost_name"]
        self.assertIs(old.get("ok"), False, fold(old))
        self.assertIs(ghost.get("ok"), False, fold(ghost))
        self.assertEqual(old.get("exit_code"), ghost.get("exit_code"),
                         "旧名字与从来没有过的名字是同一类失败: %s vs %s" % (fold(old), fold(ghost)))
        self.assertEqual(old.get("text"), "unknown operator: collapse_controllers", fold(old))
        self.assertEqual(ghost.get("text"), "unknown operator: no_such_operator_0x5f", fold(ghost))
        old_command = run_mmdm("collapse_controllers")
        ghost_command = run_mmdm("no_such_operator_0x5f")
        self.assertNotEqual(old_command.returncode, 0, "旧名字作为命令也不存在了")
        self.assertEqual(old_command.returncode, ghost_command.returncode,
                         "旧命令与从来没有过的命令不可分辨")

        table = run_mmdm("--api-json")
        self.assertEqual(table.returncode, 0, fold(table.stderr))
        document = json.loads(table.stdout)
        names = [entry["name"] for entry in document["operators"]]
        self.assertIn("ik_collapse", names)
        self.assertNotIn("collapse_controllers", names, "旧名字不在表里")
        entry = [one for one in document["operators"] if one["name"] == "ik_collapse"][0]
        self.assertIs(entry["visible"], True)
        self.assertEqual(entry["writes"], ["document"])
        self.assertEqual([param["name"] for param in entry["params"]], ["model"])
        fields = [field["name"] for field in entry["data"]["fields"]]
        for name in ("chains", "driven_frames", "folded_frames", "frames_left_alone", "solves", "link_keys",
                     "bones", "worst_residual", "requested_goal", "requested_distance",
                     "controller_keys_dropped", "controllers", "skipped", "switch_records", "switch_bones",
                     "replay_samples", "worst_replay", "written", "no_op"):
            self.assertIn(name, fields, "答复里声明了 %s" % name)

    def test_the_folded_frames_carry_the_keys_an_off_switch_and_no_goal_keys(self):
        reading = self.read()
        self.assertTrue(reading["a_key_10"].get("ok"), fold(reading["a_key_10"]))
        self.assertTrue(reading["a_key_20"].get("ok"), fold(reading["a_key_20"]))
        self.assertIs(reading["a_chain_driving_10"].get("driven"), True)
        self.assertEqual(sorted(reading["a_chain_driving_10"].get("goal_keys") or []), [10, 20])
        folded = reading["a_fold"]
        self.assertTrue(folded.get("ok"), fold(folded))
        data = folded.get("data") or {}
        self.assertIs(data.get("written"), True, fold(data))
        self.assertEqual(data.get("folded_frames"), 2, fold(data))
        self.assertEqual(data.get("driven_frames"), 2, fold(data))
        self.assertEqual(data.get("controller_keys_dropped"), 2, fold(data))
        self.assertGreaterEqual(data.get("link_keys") or 0, 4, fold(data))
        self.assertEqual((data.get("switch_bones") or []), [reading["a_wrist"]], fold(data))
        self.assertGreaterEqual(data.get("switch_records") or 0, 1, fold(data))
        for frame in ("10", "20"):
            cells = reading["a_chain_after_" + frame]
            self.assertIs(cells.get("driven"), False, "那几帧的开关是关: %s" % fold(cells))
            self.assertEqual(cells.get("goal_keys"), [], "目标键被丢掉: %s" % fold(cells))
        value = reading["a_value_after"].get("data") or {}
        self.assertEqual(value.get("kind"), "controller", fold(value))
        self.assertIs(value.get("key"), False, "控制器上的目标键被丢掉: %s" % fold(value))
        before = reading["a_saved_before"]
        after = reading["a_saved_after"]
        self.assertIs(before.get("ok"), True, fold(before))
        self.assertIs(after.get("ok"), True, fold(after))
        written_key = reading["a_key_after_in_project"]
        self.assertIsNotNone(written_key, "折过之后那条骨在帧 10 上带着键")
        rotation = reading["a_rotation_after"].get("rotation")
        self.assertIsNotNone(rotation, fold(reading["a_rotation_after"]))
        for at, (a, b) in enumerate(zip(written_key.get("rotation") or [], rotation or [])):
            self.near(a, b, "落盘的键与这一帧的动画旋转的第 %d 个分量" % at)
        self.assertNotEqual(reading["a_rotation_before"].get("rotation"), rotation,
                            "键上的旋转换成了解出来的那一个")

    def test_the_folded_keys_are_the_solved_pose(self):
        reading = self.read()
        data = reading["a_fold"].get("data") or {}
        self.near_point(data.get("requested_goal"), reading["a_target_20"],
                        "折链读到的目标就是写进去的那个世界点", eps=1e-3)
        self.assertLessEqual(float(data.get("worst_replay") or 1.0), 1.0e-3,
                             "写下的键重放出来就是解算的姿势: %s" % fold(data))
        self.assertLessEqual(float(data.get("worst_residual") or 1.0), 1.0e-3, fold(data))
        before = self.worlds("a_world_before", [10])[10]
        after = self.worlds("a_world_after", [10])[10]
        heading = "10:%s" % reading["a_wrist"]
        self.assertIn(heading, before, "折之前的骨骼转储里没有腕")
        moved = sum((float(a) - float(b)) ** 2 for a, b in
                    zip([after[heading][3], after[heading][7], after[heading][11]],
                        [before[heading][3], before[heading][7], before[heading][11]])) ** 0.5
        self.assertGreater(moved, 1.0,
                           "折过之后腕站在解算的姿势上，而不是作者那一帧的 FK: 只挪了 %r" % moved)

    def test_the_collapse_is_idempotent_and_one_undo_step(self):
        reading = self.read()
        again = reading["a_fold_again"]
        self.assertTrue(again.get("ok"), fold(again))
        self.assertIs((again.get("data") or {}).get("no_op"), True, "折第二次是 no_op: %s" % fold(again))
        self.assertIsNone((again.get("data") or {}).get("written"))
        self.assertEqual(reading["a_state_after_noop"].get("edit_identity"),
                         reading["a_state_before_noop"].get("edit_identity"), "折第二次没有动编辑数据")
        self.assertEqual(reading["a_saved_again"].get("bytes"), reading["a_saved_after"].get("bytes"),
                         "折第二次与折一次逐字节相同")

        fold_data = reading["a_fold"].get("data") or {}
        self.assertIs(fold_data.get("written"), True)
        self.assertEqual(reading["a_state_fold"].get("undo_depth"),
                         reading["a_state_setup"].get("undo_depth") + 1,
                         "折链压成一步: %s" % fold(reading["a_state_fold"]))
        self.assertTrue(reading["a_undo"].get("ok"), fold(reading["a_undo"]))
        self.assertEqual(reading["a_state_undone"].get("edit_identity"),
                         reading["a_state_setup"].get("edit_identity"), "撤销把编辑数据放回折之前那一格")
        self.assertEqual(sorted(reading["a_chain_undone_10"].get("goal_keys") or []), [10, 20],
                         "撤销把丢掉的目标键放回")
        self.assertIs(reading["a_chain_undone_10"].get("driven"), True, "撤销把开关放回")
        value = reading["a_value_undone"].get("data") or {}
        self.assertIs(value.get("key"), True, "撤销把控制器上的目标键放回: %s" % fold(value))
        self.assertEqual(reading["a_rotation_undone"].get("rotation"), reading["a_rotation_before"].get("rotation"),
                         "撤销把骨键放回")
        before = self.worlds("a_world_before", [10])[10]
        undone = self.worlds("a_world_undone", [10])[10]
        heading = "10:%s" % reading["a_wrist"]
        self.near_matrix(undone[heading], before[heading], "撤销之后腕的世界矩阵")

    def test_a_chain_the_model_derives_has_nothing_to_fold(self):
        reading = self.read()
        self.assertEqual(reading["b_chain_before"].get("goal_home"), "bone", fold(reading["b_chain_before"]))
        self.assertIs(reading["b_chain_before"].get("driven"), False,
                      "这条链在这一帧的开关是关（样板动作如此）: %s" % fold(reading["b_chain_before"]))
        answer = reading["b_fold"]
        self.assertTrue(answer.get("ok"), fold(answer))
        self.assertIs((answer.get("data") or {}).get("no_op"), True, fold(answer))
        self.assertEqual(reading["b_rotation_after"], reading["b_rotation_before"],
                         "没有可折的东西时，目标的骨键不动")
        self.assertEqual(reading["b_state_after"].get("edit_identity"),
                         reading["b_state_setup"].get("edit_identity"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
