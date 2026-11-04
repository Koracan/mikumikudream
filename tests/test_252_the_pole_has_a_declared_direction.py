#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 02：极向量的方向是一条约定，不再由静置姿态里那一点弯曲单独决定。

判据只判产品面：build_controllers 的退出码、row_model 报出的行、controller_value 报出的捕获位置与父骨、
dump_bones 写出的世界矩阵。期望值来自样机自己的静置坐标（骨名与骨表）与规范：角色朝 -z，所以背后是 +z；
链长 3% 以下的静置弯曲读不出作者的意图（直臂样机是 0%，miku 是 0.758%）。

一、直臂样机不被拒绝：四条控制器行，两边各两条（IK 目标与极向量）。
二、直臂那条链的极向量捕获在链根的背后偏下。
三、两条静置弯曲都低于门槛的链拿到同一个方向 —— 门槛判的是链长，不是静置弯曲。
四、把 IK 目标抬高 3：末端落在目标上，肘落在肩的背后、低于肩的高度。
五、没有极向量的腿那条路一格不动：生成手臂控制器前后，那一帧的腿骨逐位相同。

场景：样机不带动作（第 0 帧就是静置），miku 把物理关掉（这几条判解算，不判物理写回）。
"""
import json
import math
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_port_support import run_code  # noqa: E402
import ground_truth  # noqa: E402
import tmp_root  # noqa: E402
from door_support import door  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "arms-without-ik.pmx")
# 一份真的在驱动 miku 左足ＩＫ 的动作：这一帧上腿离静置已经很远（膝走了 2.76），于是「腿没动」判得到东西。
LEG_MOTION = os.path.join(FIXTURES, "miku-leg-ik-near-reach.vmd")
LEG_FRAME = 60
LEG_MARKS = ("足", "ひざ", "つま先")
WORK = tmp_root.tmp_dir("t252-pole-direction")

# 样机的两条手臂链与它们那两个控制器（骨名来自样机，控制器名来自生成的命名规则）。
ARMS = {
    "left": {"side": "left", "arm": "左腕", "elbow": "左ひじ", "wrist": "左手首", "shoulder": "左肩",
             "goal": "left_arm_ik", "pole": "left_elbow_pole"},
    "right": {"side": "right", "arm": "右腕", "elbow": "右ひじ", "wrist": "右手首", "shoulder": "右肩",
              "goal": "right_arm_ik", "pole": "right_elbow_pole"},
}
CONTROLLER_NAMES = [ARMS[side][role] for side in ARMS for role in ("goal", "pole")]
RAISE = (0.0, 3.0, 0.0)
LANDING_TOLERANCE = 1.0e-4
# 两条链「拿到同一个方向」：约定是一个方向，不是每条链各算一个。
SAME_DIRECTION_DEGREES = 2.0


def fold(text, limit=1400):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def work(name):
    os.makedirs(WORK, exist_ok=True)
    path = os.path.join(WORK, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def ask(port, operator, **params):
    code = ("try:\n"
            "    result['answer'] = mmdm.invoke_operator(%r, **%r)\n"
            "except Exception as exc:\n"
            "    result['error'] = type(exc).__name__\n"
            "    result['exit_code'] = getattr(exc, 'exit_code', 1)\n"
            "    result['text'] = str(exc)\n" % (operator, dict(params)))
    seen = (run_code(port.port, "import mmdm\n" + code) or {}).get("result") or {}
    if "answer" in seen:
        answer = seen["answer"]
        return {"ok": True, "exit_code": 0, "text": "\n".join(str(line) for line in answer.get("log") or []),
                "data": answer.get("data")}
    return {"ok": False, "exit_code": seen.get("exit_code"), "text": str(seen.get("text") or "")}


def ran(answer, what):
    if answer.get("exit_code") != 0:
        raise AssertionError("%s was refused (exit_code=%r): %s"
                             % (what, answer.get("exit_code"), fold(answer.get("text"))))
    return answer


def dump_bones(port, name, frame=0):
    ran(ask(port, "set_frame", frame=frame), "set_frame %d" % frame)
    path = work(name)
    ran(ask(port, "dump_bones", output=path), "dump_bones %s" % name)
    if not os.path.isfile(path):
        raise AssertionError("dump_bones said ok and wrote no file at %r" % (path,))
    bones = {}
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if int(row["frame"]) != frame:
                raise AssertionError("the bone exit wrote frame %r for a request about frame %d"
                                     % (row["frame"], frame))
            bones[row["bone"]] = [float(value) for value in row["m"]]
    return bones


def reading(port, name, frame=0):
    return ran(ask(port, "controller_value", name=name, frame=frame),
               "controller_value %r" % (name,))["data"]


def controller_rows(port):
    data = ran(ask(port, "row_model"), "row_model")["data"]
    rows = data.get("rows")
    if not isinstance(rows, list):
        raise AssertionError("the row model answered no rows at all: %r" % (data,))
    return [row for row in rows if row.get("kind") == "controller"]


def point(matrix):
    return [matrix[3], matrix[7], matrix[11]]


def transform(matrix, value):
    return [sum(matrix[row * 4 + column] * value[column] for column in range(3)) + matrix[row * 4 + 3]
            for row in range(3)]


def distance(one, other):
    return math.sqrt(sum((float(a) - float(b)) ** 2 for a, b in zip(one, other)))


def unit(value):
    length = math.sqrt(sum(component * component for component in value))
    if length <= 0.0:
        raise AssertionError("a zero length direction cannot name a side: %r" % (value,))
    return [component / length for component in value]


def degrees_between(one, other):
    cosine = sum(a * b for a, b in zip(unit(one), unit(other)))
    return math.degrees(math.acos(max(-1.0, min(1.0, cosine))))


def pole_direction(bones, reading_of_pole, root_name):
    """极向量相对链根的方向：捕获位置活在父骨空间里，第 0 帧没有键时父骨的世界矩阵只是一个平移。"""
    parent = reading_of_pole["controller_parent"]
    if parent not in bones:
        raise AssertionError("the reading says the pole lives in the parent bone %r, and this frame holds no such"
                             " bone (%d of them)" % (parent, len(bones)))
    rest = [float(value) for value in reading_of_pole["controller_rest"]]
    where = transform(bones[parent], rest)
    return unit([where[index] - point(bones[root_name])[index] for index in range(3)])


def row_problems(rows, wanted):
    """四条控制器行，两边各两条：IK 目标与它的极向量。"""
    names = sorted(row.get("name") or "" for row in rows)
    problems = []
    if names != sorted(wanted):
        problems.append("the controller rows are %r, and this chain pair names exactly %r (one IK target and one"
                        " pole per side)" % (names, sorted(wanted)))
    for side, arm in ARMS.items():
        mine = [name for name in names if name in (arm["goal"], arm["pole"])]
        if len(mine) != 2:
            problems.append("the %s side has %d controller row(s) (%r): a side that was not refused carries its IK"
                            " target and its pole" % (side, len(mine), mine))
    return problems


def pole_side_problems(direction):
    """背后偏下：角色朝 -z，所以背后是 +z；「偏下」是 -y。"""
    problems = []
    if direction[2] <= 0.0:
        problems.append("the pole sits at z=%+.6f from the chain root, so it is not behind it: a character faces -z,"
                        " and the declared fallback is behind and a little below" % (direction[2],))
    if direction[1] >= 0.0:
        problems.append("the pole sits at y=%+.6f from the chain root, so it is not below it: the declared fallback"
                        " is behind AND a little below" % (direction[1],))
    return problems


def one_direction_problems(directions):
    """两条静置弯曲都低于门槛的链：方向由那条约定给，于是两条链拿到同一个方向。"""
    problems = []
    for label, direction in directions.items():
        if len(direction) != 3:
            problems.append("%s: the reading gave no direction at all (%r)" % (label, direction))
    if problems:
        return problems
    labels = sorted(directions)
    first = directions[labels[0]]
    for label in labels[1:]:
        angle = degrees_between(first, directions[label])
        if angle > SAME_DIRECTION_DEGREES:
            problems.append("%s points %r and %s points %r: %.3f degrees apart, and both rest bends are below the"
                            " gate (0%% and 0.758%% of the chain), so one convention has to answer for both"
                            % (labels[0], [round(value, 6) for value in first], label,
                               [round(value, 6) for value in directions[label]], angle))
    return problems


def raised_arm_problems(bones, reading_of_goal, offset, arm):
    problems = []
    parent = reading_of_goal["controller_parent"]
    if parent not in bones:
        raise AssertionError("the reading says the goal lives in the parent bone %r, and this frame holds no such"
                             " bone (%d of them)" % (parent, len(bones)))
    rest = [float(value) for value in reading_of_goal["controller_rest"]]
    goal = transform(bones[parent], [rest[index] + float(offset[index]) for index in range(3)])
    landed = point(bones[arm["wrist"]])
    error = distance(landed, goal)
    if error > LANDING_TOLERANCE:
        problems.append("the chain end %r stands %r and the raised controller puts the goal at %r (%.9g MMD units"
                        " away, tolerance %.9g)" % (arm["wrist"], landed, goal, error, LANDING_TOLERANCE))
    elbow = point(bones[arm["elbow"]])
    shoulder = point(bones[arm["shoulder"]])
    if elbow[2] <= shoulder[2]:
        problems.append("the elbow stands at z=%.6f and the shoulder at z=%.6f, so the elbow is not behind the"
                        " shoulder: a raised arm bends the elbow backwards" % (elbow[2], shoulder[2]))
    if elbow[1] >= shoulder[1]:
        problems.append("the elbow stands at y=%.6f and the shoulder at y=%.6f, so the elbow is not below the"
                        " shoulder: the pole is behind AND a little below, so the elbow cannot sit at shoulder"
                        " height" % (elbow[1], shoulder[1]))
    return problems


def leg_bones(bones):
    names = sorted(name for name in bones if any(mark in name for mark in LEG_MARKS))
    if not names:
        raise AssertionError("this frame holds no leg bone at all (%d bones in the dump): the leg path is not in it,"
                             " so 'the legs did not move' would be true of nothing" % (len(bones),))
    return names


def leg_movement_problems(before, after):
    """没有极向量的腿那条路：生成手臂控制器前后，这一帧的腿骨世界矩阵逐位相同。"""
    problems = []
    for name in leg_bones(before):
        if name not in after:
            problems.append("the leg bone %r is in the frame before generation and not in the frame after it" % (name,))
            continue
        moved = max(abs(float(one) - float(other)) for one, other in zip(before[name], after[name]))
        if moved != 0.0:
            problems.append("the leg bone %r moved by %.9g when the arm controllers were generated: the leg path has"
                            " no pole and reads its plane from the current knee every frame, so generation must leave"
                            " it exactly where it was" % (name, moved))
    return problems


_FACTS = {}


def fixture_facts():
    """样机：静置（不带动作）下生成一次，读出四条行与两个极向量的方向。"""
    if "fixture" in _FACTS:
        return _FACTS["fixture"]
    facts = {}
    with PortOnAHostWithNoWindow("t252-fixture") as port:
        for operator, params in door(MODEL):
            ran(ask(port, operator, **params), "%s %r" % (operator, params))
        facts["answer"] = ask(port, "build_controllers")
        ran(facts["answer"], "build_controllers")
        facts["rows"] = controller_rows(port)
        bones = dump_bones(port, "fixture-rest.jsonl")
        facts["bones"] = bones
        facts["directions"] = {}
        for side, arm in ARMS.items():
            held = reading(port, arm["pole"])
            facts["directions"][side] = pole_direction(bones, held, arm["arm"])
    _FACTS["fixture"] = facts
    return facts


def miku_facts():
    """miku：静置弯曲是链长的 0.758%（低于门槛），抬高 3 之后读肘与末端。"""
    if "miku" in _FACTS:
        return _FACTS["miku"]
    model = ground_truth.require_miku()
    facts = {}
    with PortOnAHostWithNoWindow("t252-miku") as port:
        ran(ask(port, "add_model", path=model), "add_model %r" % (model,))
        if (ran(ask(port, "state"), "state")["data"] or {}).get("physics"):
            ran(ask(port, "switch_physics", on="off"), "switch_physics")
        ran(ask(port, "build_controllers"), "build_controllers")
        bones = dump_bones(port, "miku-rest.jsonl")
        facts["bones"] = bones
        facts["directions"] = {"right": pole_direction(bones, reading(port, ARMS["right"]["pole"]),
                                                      ARMS["right"]["arm"])}
        ran(ask(port, "set_controller_value", name=ARMS["right"]["goal"], frame=0,
                position=",".join(repr(value) for value in RAISE)), "set_controller_value %r" % (ARMS["right"]["goal"],))
        facts["raised_reading"] = reading(port, ARMS["right"]["goal"])
        facts["raised"] = dump_bones(port, "miku-raised.jsonl")
    _FACTS["miku"] = facts
    return facts


class AStraightChainIsNotRefusedTest(unittest.TestCase):
    """一、二：直臂样机生成得出四条控制器行，两条极向量都在链根的背后偏下。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = fixture_facts()

    def test_the_straight_arm_yields_four_controller_rows(self):
        rows = self.facts["rows"]
        problems = row_problems(rows, CONTROLLER_NAMES)
        print("[T252] controller rows: %r" % ([row.get("name") for row in rows],))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_counter_evidence_a_missing_row_is_caught(self):
        """反证：把读数里那一行抽掉一份（产品拒绝生成的样子），同一条判据必须红。"""
        rows = list(self.facts["rows"])
        dropped = [row for row in rows if row.get("name") != ARMS["left"]["pole"]]
        self.assertTrue(row_problems(dropped, CONTROLLER_NAMES),
                        "the criterion stayed green on a row reading that lost %r" % (ARMS["left"]["pole"],))
        self.assertTrue(row_problems([], CONTROLLER_NAMES),
                        "the criterion stayed green on a row reading with no controller row at all")

    def test_the_poles_of_a_straight_chain_sit_behind_and_below_its_roots(self):
        for side, direction in sorted(self.facts["directions"].items()):
            with self.subTest(side=side):
                print("[T252] %s pole direction %r" % (side, [round(value, 6) for value in direction]))
                problems = pole_side_problems(direction)
                self.assertEqual(problems, [], "%s: %s" % (side, "\n".join(problems)))

    def test_counter_evidence_a_pole_on_the_chain_line_is_caught(self):
        """反证：把捕获位置挪成链线上 / 纯侧向（旧兜底的样子），同一条判据必须红。"""
        bones = self.facts["bones"]
        arm = ARMS["left"]
        held = {"controller_parent": arm["shoulder"], "controller_rest": [1.0, -3.0, 0.0]}
        lateral = pole_direction(bones, held, arm["arm"])
        self.assertTrue(pole_side_problems(lateral),
                        "the criterion stayed green on a pole captured at %r (pure lateral, the old fallback)"
                        % ([round(value, 6) for value in lateral],))
        held = {"controller_parent": arm["shoulder"], "controller_rest": [1.0, -2.8, 0.0]}
        self.assertTrue(pole_side_problems(pole_direction(bones, held, arm["arm"])),
                        "the criterion stayed green on a pole captured on the chain line itself")


class TheGateIsTheChainLengthTest(unittest.TestCase):
    """三：两条静置弯曲都低于门槛的链（0% 与 0.758%）拿到同一个方向。"""

    @classmethod
    def setUpClass(cls):
        cls.fixture = fixture_facts()
        cls.miku = miku_facts()

    def directions(self):
        both = {}
        for side, direction in self.fixture["directions"].items():
            both["the straight chain (%s)" % side] = direction
        for side, direction in self.miku["directions"].items():
            both["the nearly straight chain (%s)" % side] = direction
        return both

    def test_two_chains_below_the_gate_get_one_direction(self):
        directions = self.directions()
        print("[T252] the two directions: %r"
              % (dict((label, [round(value, 6) for value in direction])
                      for label, direction in sorted(directions.items())),))
        problems = one_direction_problems(directions)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_counter_evidence_a_direction_taken_from_the_rest_bend_is_caught(self):
        """反证：把 miku 那个方向换成静置肘的垂足（0.758% 那一点弯），同一条判据必须红。"""
        directions = self.directions()
        directions["the nearly straight chain (right)"] = [0.070452, -0.095816, 0.992903]
        self.assertTrue(one_direction_problems(directions),
                        "the criterion stayed green on miku's pole pointing where its rest elbow does (the 0.758%%"
                        " bend) while the straight chain points elsewhere")


class ARaisedArmKeepsTheElbowBehindAndBelowTest(unittest.TestCase):
    """四：把 IK 目标抬高 3 之后，末端落在目标上，肘在肩的背后且低于肩。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = miku_facts()

    def test_the_raised_end_lands_on_the_target_and_the_elbow_stays_behind_and_below(self):
        arm = ARMS["right"]
        problems = raised_arm_problems(self.facts["raised"], self.facts["raised_reading"], RAISE, arm)
        print("[T252] raised: elbow %r shoulder %r"
              % ([round(value, 6) for value in point(self.facts["raised"][arm["elbow"]])],
                 [round(value, 6) for value in point(self.facts["raised"][arm["shoulder"]])]))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_counter_evidence_an_elbow_at_shoulder_height_is_caught(self):
        """反证：把那一帧的肘摆到肩的高度、搬到肩的前面，同一条判据必须红。"""
        arm = ARMS["right"]
        bones = dict((name, list(matrix)) for name, matrix in self.facts["raised"].items())
        shoulder = point(bones[arm["shoulder"]])
        elbow = list(bones[arm["elbow"]])
        elbow[3], elbow[7], elbow[11] = shoulder[0], shoulder[1], shoulder[2] - 1.0
        bones[arm["elbow"]] = elbow
        self.assertTrue(raised_arm_problems(bones, self.facts["raised_reading"], RAISE, arm),
                        "the criterion stayed green on an elbow standing at the shoulder's height and in front of"
                        " it")


class TheLegPathDoesNotMoveTest(unittest.TestCase):
    """五：没有极向量的腿那条路一格不动 —— 生成手臂控制器前后，这一帧的腿骨逐位相同。"""

    @classmethod
    def setUpClass(cls):
        model = ground_truth.require_miku()
        with PortOnAHostWithNoWindow("t252-legs") as port:
            ran(ask(port, "add_model", path=model), "add_model %r" % (model,))
            ran(ask(port, "open_motion", path=LEG_MOTION), "open_motion %r" % (LEG_MOTION,))
            if (ran(ask(port, "state"), "state")["data"] or {}).get("physics"):
                ran(ask(port, "switch_physics", on="off"), "switch_physics")
            cls.rest = dump_bones(port, "legs-rest.jsonl", 0)
            cls.before = dump_bones(port, "legs-before.jsonl", LEG_FRAME)
            ran(ask(port, "build_controllers"), "build_controllers")
            cls.after = dump_bones(port, "legs-after.jsonl", LEG_FRAME)

    def test_the_legs_are_where_they_were_before_the_arm_controllers_were_made(self):
        names = leg_bones(self.before)
        moved_away = max(abs(float(one) - float(other))
                         for name in names for one, other in zip(self.rest[name], self.before[name]))
        print("[T252] %d leg bones, the motion moves them %.6f away from the rest pose at frame %d"
              % (len(names), moved_away, LEG_FRAME))
        self.assertGreater(moved_away, 1.0e-3,
                           "precondition: this frame's legs are the rest pose (%.9g away), so 'the legs did not move'"
                           " would be true of nothing" % (moved_away,))
        problems = leg_movement_problems(self.before, self.after)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_counter_evidence_a_moved_leg_bone_is_caught(self):
        """反证：把生成之后那一份读数里的一根腿骨挪一格，同一条判据必须红。"""
        after = dict((name, list(matrix)) for name, matrix in self.after.items())
        knee = "左ひざ"
        if knee not in after:
            raise AssertionError("the frame holds no %r to doctor: %r" % (knee, sorted(after)[:20]))
        after[knee][7] = after[knee][7] + 1.0
        self.assertTrue(leg_movement_problems(self.before, after),
                        "the criterion stayed green on a leg frame whose %r stands one unit away from the frame before"
                        " generation" % (knee,))


if __name__ == "__main__":
    unittest.main(verbosity=2)
