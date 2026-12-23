#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 09：当前姿势成为链的目标。

先用 FK 把手臂摆好，再在那一帧快照：末端的世界位置与朝向变成目标那一格在这一帧的原生值（派生链落在 IK 骨自己的键上，
生成链落在控制器轨道上，并带上末端此刻的朝向），链随即接管而末端一个字节也不动。一次调用是这一帧的一条键、一格撤销；
撤销之后链回到快照前。目标本来就够不到时这一笔照样落地，链读数里的目标世界点与残余说明还差多远。
"""
import json
import math
import os
import subprocess
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import operator_call_support  # noqa: E402
import product_exe  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t546-the-pose-becomes-the-goal")
MMDM = product_exe.cli()
#: 手臂上没有 PMX IK（目标住在一条控制器轨道里），两条腿各带一条模型自己的 IK（目标住在那根 IK 骨自己的键里）。
MODEL = os.path.join(ROOT, "assets", "fixtures", "arms-without-ik.pmx")
MARK = "[T546] "
#: 30 度绕 z 轴的四元数：上臂在画面里摆开这么远。
A_POSED_ARM = [0.0, 0.0, 0.25881904510252074, 0.9659258262890683]
#: 位置与朝向的容差：目标那一格走的是浮点来回，量级在 1e-6。
POSITION_TOLERANCE = 1e-5
DEGREES_TOLERANCE = 1e-3
#: 派生链的目标骨键本来就带着的朝向：快照只写平移，不许把它换掉。
DERIVED_ROTATION = [0.0, 0.0, 0.2, 0.979795897]

SCRIPT = operator_call_support.prelude() + """
import json
import sys


MODEL, WHERE, MARK = sys.argv[1], sys.argv[2], sys.argv[3]


def opened():
    call("new_project")
    call("new_project")
    call("set_frame", frame=0)
    call("add_model", path=MODEL)
    call("select_row", row="model:0")
    call("set_frame", frame=0)


def chain_of(frame, kind):
    call("set_frame", frame=frame)
    for one in call("ik_chains")["data"] or []:
        if one.get("kind") == kind:
            return one
    return {}


def world(tag, frame, name):
    call("set_frame", frame=frame)
    path = WHERE + "/" + tag + ".jsonl"
    call("dump_bones", output=path)
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if row["bone"] == name:
                return row["m"]
    return []


out = {}

# A：合成的链，先用 FK 把上臂摆开，再把这一帧的姿势取成目标。
opened()
arm_chain = chain_of(0, "generated")
upper_arm, end_bone = (arm_chain.get("bones") or [""])[0], arm_chain.get("end_bone")
call("set_frame", frame=10)
call("motion_set_key", name=upper_arm, frame=10, rotation=__A_POSED_ARM__)
out["a_end_bone"] = end_bone
out["a_before_chain"] = chain_of(10, "generated")
out["a_before"] = world("a-before", 10, end_bone)
call("push_checkpoint", label="posed")
out["a_state_setup"] = call("history")["data"]
out["a_snapshot"] = call("ik_snapshot", chain=arm_chain.get("name"), frame=10)
out["a_after"] = world("a-after", 10, end_bone)
out["a_after_chain"] = chain_of(10, "generated")
out["a_goal_key"] = call("motion_key", name=arm_chain.get("goal"), frame=10)
out["a_appearance_after_snapshot"] = call("_appearance")["data"]
out["a_again"] = call("ik_snapshot", chain=arm_chain.get("name"), frame=10)
out["a_appearance_after_again"] = call("_appearance")["data"]
out["a_goal_key_again"] = call("motion_key", name=arm_chain.get("goal"), frame=10)
out["a_history_after_again"] = call("history")["data"]
call("push_checkpoint", label="snapshot")
out["a_state_written"] = call("history")["data"]
out["a_undo"] = call("undo")
out["a_undone_chain"] = chain_of(10, "generated")
out["a_undone"] = world("a-undone", 10, end_bone)
out["a_redo"] = call("redo")
out["a_redone_chain"] = chain_of(10, "generated")

# B：肘离开极向量那一侧（手腕先平移 0.3）：位置解算会翻肘，末端仍然停在画面那一份朝向上。
opened()
arm_chain = chain_of(0, "generated")
end_bone = arm_chain.get("end_bone")
call("set_frame", frame=10)
call("motion_set_key", name=end_bone, frame=10, translation=[0.3, 0.0, 0.0])
out["b_before"] = world("b-before", 10, end_bone)
out["b_snapshot"] = call("ik_snapshot", chain=arm_chain.get("name"), frame=10)
out["b_after"] = world("b-after", 10, end_bone)

# C：派生链（模型自己的腿 IK）：目标写进那根 IK 骨自己的键，腿一个字节也不动。
opened()
leg_chain = chain_of(0, "derived")
goal_bone, end_bone = leg_chain.get("goal"), leg_chain.get("end_bone")
call("set_frame", frame=30)
call("motion_set_key", name=goal_bone, frame=30, translation=[0.0, 2.0, 0.0],
     rotation=__DERIVED_ROTATION__)
out["c_before_chain"] = chain_of(30, "derived")
out["c_before"] = world("c-before", 30, end_bone)
out["c_snapshot"] = call("ik_snapshot", chain=leg_chain.get("name"), frame=30)
out["c_after"] = world("c-after", 30, end_bone)
out["c_after_chain"] = chain_of(30, "derived")
out["c_goal_key"] = call("motion_key", name=goal_bone, frame=30)

# D：目标本来就够不到：这一笔照样落地，读数里那个"还差多远"归零，而末端不动。
opened()
arm_chain = chain_of(0, "generated")
end_bone = arm_chain.get("end_bone")
call("set_frame", frame=20)
call("motion_set_key", name=arm_chain.get("goal"), frame=20, translation=[5.0, 0.0, 5.0])
out["d_before_chain"] = chain_of(20, "generated")
out["d_before"] = world("d-before", 20, end_bone)
out["d_snapshot"] = call("ik_snapshot", chain=arm_chain.get("name"), frame=20)
out["d_after"] = world("d-after", 20, end_bone)
out["d_after_chain"] = chain_of(20, "generated")

print(MARK + json.dumps(out, ensure_ascii=False, sort_keys=True))
""".replace("__A_POSED_ARM__", repr(A_POSED_ARM)).replace("__DERIVED_ROTATION__", repr(DERIVED_ROTATION))


def fold(value, limit=900):
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)
    return " / ".join(line.strip() for line in text.splitlines() if line.strip())[:limit]


def quat_of(matrix):
    """The rotation a world matrix carries, as (x, y, z, w)."""
    r = [[matrix[0], matrix[4], matrix[8]], [matrix[1], matrix[5], matrix[9]], [matrix[2], matrix[6], matrix[10]]]
    trace = r[0][0] + r[1][1] + r[2][2]
    if trace > 0.0:
        s = math.sqrt(trace + 1.0) * 2.0
        return ((r[2][1] - r[1][2]) / s, (r[0][2] - r[2][0]) / s, (r[1][0] - r[0][1]) / s, 0.25 * s)
    if r[0][0] > r[1][1] and r[0][0] > r[2][2]:
        s = math.sqrt(1.0 + r[0][0] - r[1][1] - r[2][2]) * 2.0
        return (0.25 * s, (r[0][1] + r[1][0]) / s, (r[0][2] + r[2][0]) / s, (r[2][1] - r[1][2]) / s)
    if r[1][1] > r[2][2]:
        s = math.sqrt(1.0 + r[1][1] - r[0][0] - r[2][2]) * 2.0
        return ((r[0][1] + r[1][0]) / s, 0.25 * s, (r[1][2] + r[2][1]) / s, (r[0][2] - r[2][0]) / s)
    s = math.sqrt(1.0 + r[2][2] - r[0][0] - r[1][1]) * 2.0
    return ((r[0][2] + r[2][0]) / s, (r[1][2] + r[2][1]) / s, 0.25 * s, (r[1][0] - r[0][1]) / s)


def angle_between(left, right):
    """The turn between two orientations, in degrees: 2 atan2(|a-b|, |a+b|) does not cancel out near zero."""
    if sum(a * b for a, b in zip(left, right)) < 0.0:
        right = tuple(-value for value in right)
    difference = math.sqrt(sum((a - b) ** 2 for a, b in zip(left, right)))
    total = math.sqrt(sum((a + b) ** 2 for a, b in zip(left, right)))
    return math.degrees(2.0 * math.atan2(difference, total))


def position_of(matrix):
    return [matrix[3], matrix[7], matrix[11]]


_RUN = {}


def the_run():
    if "run" in _RUN:
        return _RUN["run"]
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "the-pose-becomes-the-goal.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(SCRIPT)
    done = subprocess.run([MMDM, "python", path, "--", MODEL, TMP, MARK], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if done.returncode != 0:
        raise AssertionError("the script did not run (rc=%d): %s"
                             % (done.returncode, fold(done.stderr or done.stdout)))
    reading = None
    for line in (done.stdout or "").splitlines():
        if line.startswith(MARK):
            reading = json.loads(line[len(MARK):])
    if reading is None:
        raise AssertionError("the script printed no reading line: %s" % fold(done.stderr or done.stdout))
    _RUN["run"] = {"reading": reading}
    return _RUN["run"]


class ThePoseBecomesTheGoal(unittest.TestCase):
    def read(self):
        return the_run()["reading"]

    def written(self, answer, what):
        self.assertTrue(answer.get("ok"), "%s: %s" % (what, fold(answer)))

    def assertTheEndStayedPut(self, before, after, what):
        self.assertEqual(len(before), 16, "这一帧的姿态里要读得到末端: %s" % fold(before))
        self.assertEqual(len(after), 16, "快照之后这一帧的姿态里要读得到末端: %s" % fold(after))
        moved = [abs(a - b) for a, b in zip(position_of(before), position_of(after))]
        self.assertLessEqual(max(moved), POSITION_TOLERANCE,
                             "%s：末端的头点动了 %.9f（%r -> %r）" % (what, max(moved), position_of(before),
                                                                    position_of(after)))
        turn = angle_between(quat_of(before), quat_of(after))
        self.assertLessEqual(turn, DEGREES_TOLERANCE, "%s：末端的朝向转了 %.6f 度" % (what, turn))

    def test_the_end_bone_keeps_the_place_and_the_orientation_the_picture_showed_it_at(self):
        reading = self.read()
        self.assertFalse(reading["a_before_chain"].get("driven"),
                         "这一笔之前这条链在这一帧还不驱动: %s" % fold(reading["a_before_chain"]))
        self.written(reading["a_snapshot"], "合成的链")
        self.written(reading["b_snapshot"], "肘离开极向量那一侧时的链")
        self.assertTheEndStayedPut(reading["a_before"], reading["a_after"], "用 FK 摆好之后快照")
        self.assertTheEndStayedPut(reading["b_before"], reading["b_after"], "肘离开极向量那一侧时快照")

    def test_the_chain_takes_the_frame_over(self):
        reading = self.read()
        after = reading["a_after_chain"]
        self.assertIs(after.get("driven"), True, "快照之后链从这一帧接管: %s" % fold(after))
        self.assertEqual(after.get("outcome"), "converged", "快照之后这一帧真的解算: %s" % fold(after))
        self.assertEqual(after.get("goal_keys"), [10], "这一帧从那以后带键: %s" % fold(after))
        self.assertLessEqual(float(after.get("residual") or 0.0), POSITION_TOLERANCE,
                             "解算落在末端的头点上: %s" % fold(after))
        leg = reading["c_after_chain"]
        self.assertIs(leg.get("driven"), True, "派生链也从这一帧接管: %s" % fold(leg))
        self.assertIn(30, leg.get("goal_keys") or [], "派生的目标写在那根 IK 骨自己的键上: %s" % fold(leg))
        goal_world = leg.get("goal_world") or [0.0, 0.0, 0.0]
        end_world = position_of(reading["c_after"])
        for at, (a, b) in enumerate(zip(goal_world, end_world)):
            self.assertLessEqual(abs(a - b), POSITION_TOLERANCE,
                                 "派生链的目标落在末端站的地方（第 %d 个坐标 %r vs %r）" % (at, a, b))
        self.assertTheEndStayedPut(reading["c_before"], reading["c_after"], "派生链的腿")

    def test_the_answer_names_the_cell_it_wrote(self):
        reading = self.read()
        self.written(reading["a_snapshot"], "合成的链")
        generated = reading["a_after_chain"]
        self.assertEqual(generated.get("goal_home"), "controller", "合成的链目标住在控制器轨道里: %s" % fold(generated))
        self.assertEqual(generated.get("goal"), reading["a_before_chain"].get("goal"))
        self.assertEqual(generated.get("end_bone"), reading["a_end_bone"])
        controller_keys = reading["a_goal_key"].get("data") or []
        self.assertEqual(len(controller_keys), 1, "合成的链没有把目标写进控制器轨道: %s"
                         % fold(reading["a_goal_key"]))
        self.assertEqual(len(controller_keys[0].get("rotation") or []), 4,
                         "控制器键带着末端此刻的朝向: %s" % fold(controller_keys[0]))
        self.written(reading["c_snapshot"], "派生链")
        derived = reading["c_after_chain"]
        self.assertEqual(derived.get("goal_home"), "bone", "派生链的目标住在 IK 骨自己的键里: %s" % fold(derived))
        derived_keys = reading["c_goal_key"].get("data") or []
        self.assertEqual(len(derived_keys), 1,
                         "派生链没有把目标写进 IK 骨自己的键: %s" % fold(reading["c_goal_key"]))
        derived_rotation = derived_keys[0].get("rotation") or []
        for at, (got, wanted) in enumerate(zip(derived_rotation, DERIVED_ROTATION)):
            self.assertLessEqual(abs(got - wanted), POSITION_TOLERANCE,
                                 "派生链的快照改写了目标骨键的朝向第 %d 格：%r 而非 %r"
                                 % (at, derived_rotation, DERIVED_ROTATION))
        self.assertTrue(reading["a_again"].get("ok"), fold(reading["a_again"]))
        self.assertEqual(reading["a_appearance_after_again"], reading["a_appearance_after_snapshot"],
                         "已经由链回答的帧再快照一次写了东西: %s / %s"
                         % (fold(reading["a_appearance_after_snapshot"]),
                            fold(reading["a_appearance_after_again"])))
        self.assertEqual(reading["a_goal_key_again"], reading["a_goal_key"],
                         "那一帧的朝向格没有保留它已经说的那个转: %s / %s"
                         % (fold(reading["a_goal_key"]), fold(reading["a_goal_key_again"])))

    def test_one_call_is_one_step_and_undo_puts_the_chain_back(self):
        reading = self.read()
        setup = reading["a_state_setup"]
        written = reading["a_state_written"]
        self.assertEqual(written.get("depth"), setup.get("depth") + 1,
                         "这一笔正好压成一格: %s" % fold({"setup": setup, "written": written}))
        self.assertTrue(reading["a_undo"].get("ok"), fold(reading["a_undo"]))
        undone = reading["a_undone_chain"]
        self.assertEqual(undone.get("goal_keys"), [], "撤销把这一帧那条键带走: %s" % fold(undone))
        self.assertFalse(undone.get("driven"), "链回到快照前: %s" % fold(undone))
        self.assertTheEndStayedPut(reading["a_before"], reading["a_undone"], "撤销之后")
        self.assertTrue(reading["a_redo"].get("ok"), fold(reading["a_redo"]))
        self.assertEqual(reading["a_redone_chain"].get("goal_keys"), [10], "重做把这条键带回来")

    def test_a_goal_that_cannot_be_reached_is_still_written(self):
        reading = self.read()
        before = reading["d_before_chain"]
        before_goal = before.get("goal_world") or []
        self.assertEqual(len(before_goal), 3, "这一笔之前的目标不在世界里: %s" % fold(before))
        before_gap = math.sqrt(sum((a - b) ** 2 for a, b in zip(before_goal, position_of(reading["d_before"]))))
        self.assertGreater(before_gap, 1.0,
                           "这一笔之前的目标就在够不到的地方: %s" % fold(before))
        self.written(reading["d_snapshot"], "够不到的目标")
        self.assertTheEndStayedPut(reading["d_before"], reading["d_after"], "从够不到的目标快照回来")
        after = reading["d_after_chain"]
        after_goal = after.get("goal_world") or []
        self.assertEqual(len(after_goal), 3, "快照之后目标不在世界里: %s" % fold(after))
        for at, (one, two) in enumerate(zip(after_goal, position_of(reading["d_after"]))):
            self.assertLessEqual(abs(one - two), POSITION_TOLERANCE,
                                 "快照之后目标（第 %d 个坐标 %r）不是末端站的地方 %r: %s"
                                 % (at, one, two, fold(after)))
        self.assertLessEqual(float(after.get("residual") or 0.0), POSITION_TOLERANCE,
                             "快照之后目标就是末端站的地方: %s" % fold(after))

if __name__ == "__main__":
    unittest.main(verbosity=2)
