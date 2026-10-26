#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 c03（控制器那一批）：两节链走闭式解、极向量定那个平面、静置时零位移。

判据只判产品面：internal_ik 算子的退出码、它自报的那几格读数（outcome / analytic / residual /
zero_displacement / 每根骨的 bit_identical、最终局部旋转与解出来的位置），以及 --api-json 报出的参数声明。
期望值来自资产本身（inspect 报出的静止原点就是链长与静止末端）与票面写下的结果名，不来自被测实现。

- 静置：目标落在静止的末端上时残差 <= 1e-4 m、zero_displacement 为真、每一根骨 bit_identical。
- 可达：目标挪到可达范围内的另一点，产品自报的残差 <= 1e-4 m，且它自报的末端位置就在目标上。
- 极向量：同一个目标、两侧各一次，中间那一节的局部旋转变了（读数报出那根骨的两个四元数），
  末端仍在目标上，并且解出来的中间那一节落在极向量那一侧。
- 具名失败：够不到报 unreachable，链共线或极向量落在链线上报 singular_collinear，两者都不叫 converged。
- 多节链：三节手臂链与 miku 那条 12 节尾巴链仍旧 analytic=false 并真的迭代到收敛。

判不了什么，先写清楚：
- 与真实 MikuMikuDance 的 IK 是否同答：本票只判我们自己的求解（那条挂在既有的真值议题下）。
- 三节以上链的闭式解：本票不做，多节链只判它仍旧走迭代解。
- 界面上的极向量控制器：名字到位置的解析与拖拽属于票 04/07，这里只有执行入口上的 --pole。
"""
import json
import math
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import api_json_support  # noqa: E402
import ground_truth as gt  # noqa: E402

import tmp_root  # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
ARMS = os.path.join(FIXTURES, "arms-without-ik.pmx")
WORK = tmp_root.tmp_dir("t240-two-bone-pole")

ARM, ELBOW, WRIST = "左腕", "左ひじ", "左手首"
SHOULDER = "左肩"
ARM_CHAIN = ARM + "," + ELBOW
THREE_LINK_CHAIN = SHOULDER + "," + ARM + "," + ELBOW
TOLERANCE_METRES = 1e-4
FACTOR_OF_THE_CHAIN = 0.7


def run_mmdm(*argv):
    return subprocess.run([MMDM, *argv], cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def inspect_model(path):
    """产品的读数：inspect --format json 的那一份答案（静止原点是资产自己的事实）。"""
    proc = run_mmdm("inspect", "--model", path, "--format", "json")
    if proc.returncode != 0:
        raise AssertionError("inspect refused %s (rc=%d): %s" % (path, proc.returncode, proc.stdout + proc.stderr))
    for line in proc.stdout.splitlines():
        if line.startswith("{"):
            return json.loads(line)
    raise AssertionError("inspect printed no json answer for %s: %s" % (path, proc.stdout[-2000:]))


_FACTS = {}


def arms_facts():
    """这份样机的骨表与两条节长：期望值全部来自资产自己。"""
    if not _FACTS:
        model = inspect_model(ARMS)["models"][0]
        bones = {one["name"]: one for one in model["bones"]}
        root, mid, end = (tuple(bones[name]["origin"]) for name in (ARM, ELBOW, WRIST))
        _FACTS.update({
            "bones": bones,
            "index": {name: bones[name]["index"] for name in (SHOULDER, ARM, ELBOW, WRIST)},
            "root": root,
            "mid": mid,
            "end": end,
            "upper": distance(root, mid),
            "lower": distance(mid, end),
        })
        _FACTS["length"] = _FACTS["upper"] + _FACTS["lower"]
    return _FACTS


def triple(point):
    return "%.9g,%.9g,%.9g" % (point[0], point[1], point[2])


def minus(a, b):
    return tuple(a[i] - b[i] for i in range(3))


def plus(a, b):
    return tuple(a[i] + b[i] for i in range(3))


def scale(a, factor):
    return tuple(value * factor for value in a)


def dot(a, b):
    return sum(a[i] * b[i] for i in range(3))


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def norm(a):
    return math.sqrt(sum(value * value for value in a))


def unit(a):
    length = norm(a)
    if length == 0.0:
        raise AssertionError("a zero vector has no direction: this criterion is asking for one")
    return tuple(value / length for value in a)


def distance(a, b):
    return norm(minus(a, b))


def perpendicular_to(point, axis):
    return minus(point, scale(axis, dot(point, axis)))


def quat_angle_degrees(a, b):
    """两个四元数之间的转角（同一个朝向的两个符号算同一个朝向）。"""
    dot_value = abs(sum(a[i] * b[i] for i in range(4)))
    return math.degrees(2.0 * math.acos(max(-1.0, min(1.0, dot_value))))


def solve(tag, chain, end, *argv, model=ARMS):
    os.makedirs(WORK, exist_ok=True)
    out = os.path.join(WORK, tag + ".json")
    if os.path.exists(out):
        os.remove(out)
    proc = run_mmdm("internal_ik", "--model", model, "--chain", chain, "--end", end, "--output", out, *argv)
    data = None
    if os.path.isfile(out):
        with open(out, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def reading(tag, chain, end, *argv, model=ARMS):
    """一条答案 + 它的 residual 那一行：rc 不是 0 时把整段读数带进失败信息里。"""
    proc, data = solve(tag, chain, end, *argv, model=model)
    if proc.returncode != 0 or data is None:
        raise AssertionError("internal_ik %s answered rc=%d without an answer file: %s"
                             % (tag, proc.returncode, proc.stdout + proc.stderr))
    return data


def residual_line(proc):
    for line in proc.stdout.splitlines():
        if "internal_ik.residual:" in line:
            return line.strip()
    return "(no residual line)"


def link_of(data, index):
    for one in data["result"]["links"]:
        if one["index"] == index:
            return one
    raise AssertionError("the answer reports no chain link %d (it reports %r)"
                         % (index, [one["index"] for one in data["result"]["links"]]))


def bone_of(data, index):
    for one in data["result"]["bones"]:
        if one["index"] == index:
            return one
    raise AssertionError("the answer reports no bone %d (it reports %d bones)"
                         % (index, len(data["result"]["bones"])))


def solved_position(data, index):
    return tuple(bone_of(data, index)["solved"]["position"])


class AtRestNothingMovesTest(unittest.TestCase):
    """一、静置：目标就是静止的末端时，两根链骨一个字节都不许动。"""

    def test_the_rest_goal_leaves_every_bone_bit_identical(self):
        facts = arms_facts()
        proc, data = solve("rest", ARM_CHAIN, WRIST, "--goal", triple(facts["end"]))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIsNotNone(data, "the solver wrote no answer: %s" % (proc.stdout + proc.stderr))
        result = data["result"]
        print("REST %s" % residual_line(proc))
        self.assertEqual(result["outcome"], "converged", "the rest goal is reachable and already met: %r" % result)
        self.assertTrue(result["analytic"],
                        "this chain has two links and no limit box, so it takes the closed form: %r" % result)
        self.assertLessEqual(result["residual"], TOLERANCE_METRES,
                             "the rest solve did not put the end on its own rest position (residual %r)"
                             % result["residual"])
        self.assertTrue(result["zero_displacement"], "the rest solve reports a displaced pose: %r" % result)
        self.assertFalse(result["moved"], "the rest solve reports a moved bone: %r" % result)
        moved = [one["index"] for one in result["bones"] if not one["bit_identical"]]
        self.assertEqual(moved, [], "the rest solve changed the world transform of bone(s) %r; every bone has to be "
                                    "bit identical to the initial value" % (moved,))
        for name in (ARM, ELBOW):
            bone = bone_of(data, facts["index"][name])
            self.assertEqual(bone["initial"], bone["solved"],
                             "the local value of %r changed at rest: initial %r vs solved %r"
                             % (name, bone["initial"], bone["solved"]))

    def test_the_same_reading_turns_when_the_goal_moves(self):
        #   反证：同一条读数在目标挪开之后必须变，否则上面那条「零位移」对什么都没说。
        facts = arms_facts()
        goal = plus(facts["end"], (0.4, 0.3, 0.2))
        data = reading("rest-counter", ARM_CHAIN, WRIST, "--goal", triple(goal))
        result = data["result"]
        print("REST-COUNTER outcome=%s moved=%s zero_displacement=%s residual=%.9g"
              % (result["outcome"], result["moved"], result["zero_displacement"], result["residual"]))
        self.assertTrue(result["moved"], "the goal moved off the rest end and no bone moved: %r" % result)
        self.assertFalse(result["zero_displacement"], "the goal moved and the answer still calls itself zero "
                                                      "displacement: %r" % result)
        changed = [one["index"] for one in result["bones"] if not one["bit_identical"]]
        self.assertIn(facts["index"][ELBOW], changed,
                      "the elbow did not move although the goal moved: %r" % (changed,))
        self.assertLessEqual(result["residual"], TOLERANCE_METRES,
                             "the moved goal is inside the reach and was not reached (residual %r)"
                             % result["residual"])


class ReachableGoalTest(unittest.TestCase):
    """二、可达范围内任意一点：末端与目标的差 <= 1e-4 m（产品自报这个数）。"""

    def test_the_end_lands_on_a_reachable_goal(self):
        facts = arms_facts()
        axis = unit((0.6, 0.5, -0.8))
        goal = plus(facts["root"], scale(axis, FACTOR_OF_THE_CHAIN * facts["length"]))
        proc, data = solve("reach", ARM_CHAIN, WRIST, "--goal", triple(goal))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        result = data["result"]
        end_position = solved_position(data, facts["index"][WRIST])
        print("REACH goal=%s end=%s residual=%.9g outcome=%s"
              % (tuple(round(v, 6) for v in goal), tuple(round(v, 6) for v in end_position),
                 result["residual"], result["outcome"]))
        self.assertEqual(result["outcome"], "converged", "a reachable goal was not called converged: %r" % result)
        self.assertTrue(result["analytic"], "a two link chain without a limit box takes the closed form: %r" % result)
        self.assertLessEqual(result["residual"], TOLERANCE_METRES,
                             "the product reports a residual of %.9g m, over the %.0e m tolerance it owes for a "
                             "reachable goal" % (result["residual"], TOLERANCE_METRES))
        self.assertLessEqual(distance(end_position, goal), TOLERANCE_METRES,
                             "the product's own solved end position is %.9g m away from the goal it was given"
                             % distance(end_position, goal))

    def test_a_goal_that_needs_a_bend_moves_the_elbow_off_the_line(self):
        facts = arms_facts()
        axis = unit((0.6, 0.5, -0.8))
        goal = plus(facts["root"], scale(axis, 0.5 * facts["length"]))
        data = reading("reach-bent", ARM_CHAIN, WRIST, "--goal", triple(goal))
        elbow = solved_position(data, facts["index"][ELBOW])
        rest_elbow = facts["mid"]
        print("REACH-BENT elbow=%s rest=%s |elbow - rest|=%.9g residual=%.9g"
              % (tuple(round(v, 6) for v in elbow), tuple(round(v, 6) for v in rest_elbow),
                 distance(elbow, rest_elbow), data["result"]["residual"]))
        self.assertGreater(distance(elbow, rest_elbow), 0.1,
                           "the goal needs a bent chain but the elbow stayed where it was")
        self.assertLessEqual(data["result"]["residual"], TOLERANCE_METRES)


class ThePolePicksTheSideTest(unittest.TestCase):
    """三、极向量换到另一侧：中间那一节的局部旋转变了、末端仍在目标上、肘落在极向量那一侧。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = arms_facts()
        cls.axis = unit((0.6, 0.5, -0.8))
        cls.goal = plus(cls.facts["root"], scale(cls.axis, FACTOR_OF_THE_CHAIN * cls.facts["length"]))
        cls.side = unit(perpendicular_to((0.0, 0.0, 1.0), cls.axis))
        on_the_line = plus(cls.facts["root"], scale(cls.axis, 0.5 * distance(cls.facts["root"], cls.goal)))
        cls.pole_a = plus(on_the_line, scale(cls.side, 1.5))
        cls.pole_b = minus(on_the_line, scale(cls.side, 1.5))
        cls.a = reading("pole-a", ARM_CHAIN, WRIST, "--goal", triple(cls.goal), "--pole", triple(cls.pole_a))
        cls.b = reading("pole-b", ARM_CHAIN, WRIST, "--goal", triple(cls.goal), "--pole", triple(cls.pole_b))

    def elbow_offset_along(self, data, pole):
        elbow = minus(solved_position(data, self.facts["index"][ELBOW]), self.facts["root"])
        return dot(perpendicular_to(elbow, self.axis), unit(perpendicular_to(minus(pole, self.facts["root"]),
                                                                           self.axis)))

    def test_both_sides_reach_the_same_goal(self):
        for name, data in (("a", self.a), ("b", self.b)):
            result = data["result"]
            print("POLE-%s outcome=%s residual=%.9g analytic=%s" % (name, result["outcome"], result["residual"],
                                                                    result["analytic"]))
            self.assertEqual(result["outcome"], "converged", "pole %s did not converge: %r" % (name, result))
            self.assertTrue(result["analytic"], "a two link chain took the iterative path: %r" % result)
            self.assertLessEqual(result["residual"], TOLERANCE_METRES,
                                 "pole %s did not put the end on the goal (residual %.9g)"
                                 % (name, result["residual"]))
            self.assertLessEqual(distance(solved_position(data, self.facts["index"][WRIST]), self.goal),
                                 TOLERANCE_METRES,
                                 "pole %s: the product's own solved end position is off the goal" % name)

    def test_the_middle_link_rotation_changes_with_the_pole(self):
        elbow_a = link_of(self.a, self.facts["index"][ELBOW])
        elbow_b = link_of(self.b, self.facts["index"][ELBOW])
        delta = quat_angle_degrees(elbow_a["final_local_rotation"], elbow_b["final_local_rotation"])
        print("POLE elbow final_local_rotation a=%r b=%r delta=%.6f deg"
              % (elbow_a["final_local_rotation"], elbow_b["final_local_rotation"], delta))
        self.assertGreater(delta, 30.0,
                           "moving the pole to the other side changed the elbow rotation by only %.6f deg: the pole "
                           "is not what decides the plane" % delta)

    def test_each_elbow_lands_on_the_side_of_its_pole(self):
        a = self.elbow_offset_along(self.a, self.pole_a)
        b = self.elbow_offset_along(self.b, self.pole_b)
        print("POLE side: elbow(a) . pole(a) = %.9g, elbow(b) . pole(b) = %.9g" % (a, b))
        self.assertGreater(a, 0.05, "the elbow of pole a is not on the side of pole a (dot %.9g)" % a)
        self.assertGreater(b, 0.05, "the elbow of pole b is not on the side of pole b (dot %.9g)" % b)

        elbow_a = perpendicular_to(minus(solved_position(self.a, self.facts["index"][ELBOW]), self.facts["root"]),
                                   self.axis)
        elbow_b = perpendicular_to(minus(solved_position(self.b, self.facts["index"][ELBOW]), self.facts["root"]),
                                   self.axis)
        self.assertLess(dot(elbow_a, elbow_b), 0.0,
                        "the two elbows are on the same side of the chain line, so this criterion cannot tell the "
                        "two poles apart")


class NamedFailuresTest(unittest.TestCase):
    """四、够不到与直腿奇异各自有具名结果，与「收敛」分得开。"""

    def test_a_goal_beyond_the_chain_is_named_unreachable(self):
        facts = arms_facts()
        axis = unit(minus(facts["end"], facts["root"]))
        goal = plus(facts["root"], scale(axis, facts["length"] + 0.5))
        data = reading("unreachable", ARM_CHAIN, WRIST, "--goal", triple(goal))
        result = data["result"]
        print("UNREACHABLE outcome=%s residual=%.9g zero_displacement=%s"
              % (result["outcome"], result["residual"], result["zero_displacement"]))
        self.assertEqual(result["outcome"], "unreachable",
                         "a goal %.3f m beyond the chain length is not named unreachable: %r"
                         % (distance(goal, facts["root"]) - facts["length"], result))
        self.assertFalse(result["converged"], "the drop named the answer converged anyway: %r" % result)
        self.assertGreater(result["residual"], TOLERANCE_METRES,
                           "an unreachable goal reports a residual inside the tolerance: %r" % result)

    def test_a_straight_chain_is_named_singular(self):
        facts = arms_facts()
        axis = unit(minus(facts["end"], facts["root"]))
        goal = plus(facts["root"], scale(axis, 0.6 * facts["length"]))
        data = reading("singular", ARM_CHAIN, WRIST, "--goal", triple(goal))
        result = data["result"]
        print("SINGULAR outcome=%s residual=%.9g zero_displacement=%s"
              % (result["outcome"], result["residual"], result["zero_displacement"]))
        self.assertEqual(result["outcome"], "singular_collinear",
                         "a straight chain whose goal is on its own line is not named singular: %r" % result)
        self.assertFalse(result["converged"], "the straight leg singularity was called converged: %r" % result)
        self.assertTrue(result["zero_displacement"], "a singular answer moved the chain: %r" % result)

    def test_a_pole_on_the_chain_line_is_named_singular(self):
        facts = arms_facts()
        axis = unit((0.6, 0.5, -0.8))
        goal = plus(facts["root"], scale(axis, FACTOR_OF_THE_CHAIN * facts["length"]))
        pole = plus(facts["root"], scale(axis, 0.3 * facts["length"]))
        data = reading("singular-pole", ARM_CHAIN, WRIST, "--goal", triple(goal), "--pole", triple(pole))
        result = data["result"]
        print("SINGULAR-POLE outcome=%s residual=%.9g" % (result["outcome"], result["residual"]))
        self.assertEqual(result["outcome"], "singular_collinear",
                         "a pole lying on the chain line gives no plane and has to be named so: %r" % result)
        self.assertNotEqual(result["outcome"], "unreachable",
                            "that goal IS reachable, so calling it unreachable would name the wrong thing")
        self.assertFalse(result["converged"], "a pole that gives no plane was called converged: %r" % result)


class MultiLinkChainsStillIterateTest(unittest.TestCase):
    """五、多节链仍走迭代解：三节手臂链与 miku 那条 12 节尾巴链。"""

    def test_a_three_link_arm_chain_runs_the_iterations(self):
        facts = arms_facts()
        shoulder = tuple(facts["bones"][SHOULDER]["origin"])
        chain_length = (distance(shoulder, facts["root"]) + distance(facts["root"], facts["mid"]) +
                        distance(facts["mid"], facts["end"]))
        goal = plus(shoulder, scale(unit((0.6, 0.5, -0.8)), 0.6 * chain_length))
        data = reading("three-link", THREE_LINK_CHAIN, WRIST, "--goal", triple(goal))
        result = data["result"]
        print("THREE-LINK outcome=%s iterations_used=%d analytic=%s residual=%.9g"
              % (result["outcome"], result["iterations_used"], result["analytic"], result["residual"]))
        self.assertFalse(result["analytic"], "a three link chain took the closed form: %r" % result)
        self.assertGreater(result["iterations_used"], 0, "the iterative solver ran no iteration: %r" % result)
        self.assertEqual(result["outcome"], "converged", "the three link chain did not reach its goal: %r" % result)
        self.assertLessEqual(result["residual"], TOLERANCE_METRES)

    def test_the_twelve_link_tail_of_the_asset_runs_the_iterations(self):
        miku = gt.require_miku()
        model = inspect_model(miku)["models"][0]
        bones = model["bones"]
        tails = [one["ik"] for one in bones if one["ik"]["enabled"] and len(one["ik"]["joints"]) == 12]
        self.assertEqual(len(tails), 1,
                         "this asset no longer carries exactly one twelve link IK chain (found %d): the premise of "
                         "the multi link arm of this criterion is gone" % len(tails))
        tail = tails[0]
        chain = ",".join(bones[one["bone"]]["name"] for one in reversed(tail["joints"]))
        end = bones[tail["target"]]["name"]
        goal = plus(tuple(bones[tail["target"]]["origin"]), (0.1, 0.05, 0.05))
        data = reading("twelve-link", chain, end, "--goal", triple(goal), "--iterations", "200", model=miku)
        result = data["result"]
        print("TWELVE-LINK bones=%d outcome=%s iterations_used=%d analytic=%s residual=%.9g"
              % (len(bones), result["outcome"], result["iterations_used"], result["analytic"], result["residual"]))
        self.assertEqual(len(chain.split(",")), 12, "the premise: this chain has twelve links: %r" % chain)
        self.assertFalse(result["analytic"], "a twelve link chain took the closed form: %r" % result)
        self.assertGreater(result["iterations_used"], 1,
                           "a twelve link chain needs several iterations, got %r" % result["iterations_used"])
        self.assertEqual(result["outcome"], "converged", "the twelve link chain did not reach its goal: %r" % result)
        self.assertLessEqual(result["residual"], TOLERANCE_METRES)


class ThePoleIsAnExecutionOnlyParameterTest(unittest.TestCase):
    """五、--pole 是执行入口的参数，与 --goal 一样分法（交互入口按名拒绝）。"""

    def test_the_declaration_carries_the_pole_on_the_execution_way_only(self):
        face = api_json_support.operator_face()["internal_ik"]
        params = {one["name"]: one for one in face["params"]}
        self.assertIn("pole", params, "--pole is not declared at all: the CLI would refuse it as unknown")
        self.assertEqual(params["pole"]["type"], "numbers", "--pole is a point, not %r" % params["pole"]["type"])
        self.assertEqual(params["pole"]["ways"], ["execute"],
                         "--pole is honoured on %r; it has to be an execution parameter like --goal (on the "
                         "interactive way it would be taken and silently ignored)"
                         % (params["pole"]["ways"],))
        self.assertEqual(params["goal"]["ways"], params["pole"]["ways"],
                         "--pole and --goal are split differently across the two ways")


if __name__ == "__main__":
    unittest.main(verbosity=2)
