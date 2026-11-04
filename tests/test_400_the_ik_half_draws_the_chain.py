#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The controller IK half draws the whole chain it solves, not only its links.

A two bone chain carries a subtree: the wrist brings the hand and every finger,
the chain root brings the twist bones. The solve turns those subtrees, so the
pose this frame is drawn with has to be the pose the solve answered -- which is
also exactly what folding the same controllers into FK writes (collapse_controllers).
The value written here carries a turn as well as a drag, so the comparison covers
position and orientation: a fold that bakes the chain but not the hand's turn is
not the pose the window draws.

The judgement reads only the product surface: the answers of set_controller_value
and collapse_controllers, the reading of controller_value, and the world matrices
dump_bones writes. The goal is computed here from the controller's captured rest
and the parent bone's world matrix, not read from the implementation.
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
import tmp_root  # noqa: E402
from door_support import door  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "arms-without-ik.pmx")
MOTION = os.path.join(FIXTURES, "arms-without-ik.vmd")
WORK = tmp_root.tmp_dir("t400-ik-half-draws-the-chain")

DRIVEN_FRAME = 30
OFFSET = (0.2, 0.0, 0.0)
TURN_AXIS = (0.0, 1.0, 0.0)
TURN_DEGREES = 90.0
TOLERANCE = 1.0e-4
GOAL = "left_arm_ik"
ARM = "左腕"
TWIST = "左腕捩"
ELBOW = "左ひじ"
WRIST = "左手首"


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


def dump_bones(port, name):
    path = work(name)
    ran(ask(port, "dump_bones", output=path), "dump_bones %s" % name)
    if not os.path.isfile(path):
        raise AssertionError("dump_bones said ok and wrote no file at %r" % (path,))
    bones = {}
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if int(row["frame"]) != DRIVEN_FRAME:
                raise AssertionError("the bone exit wrote frame %r for a request about frame %d"
                                     % (row["frame"], DRIVEN_FRAME))
            bones[row["bone"]] = [float(value) for value in row["m"]]
    return bones


def point(matrix):
    return [matrix[3], matrix[7], matrix[11]]


def transform(matrix, value):
    return [sum(matrix[row * 4 + column] * value[column] for column in range(3)) + matrix[row * 4 + 3]
            for row in range(3)]


def distance(one, other):
    return math.sqrt(sum((float(a) - float(b)) ** 2 for a, b in zip(one, other)))


def rotation_difference(one, other):
    """两份世界矩阵的朝向差多少：3x3 那一块逐格比。"""
    return max(abs(float(one[index]) - float(other[index]))
               for index in (0, 1, 2, 4, 5, 6, 8, 9, 10))


def quat_text(axis, degrees):
    half = math.radians(degrees) / 2.0
    scale = math.sin(half)
    return ",".join("%.9g" % value for value in (axis[0] * scale, axis[1] * scale, axis[2] * scale,
                                                 math.cos(half)))


def arm_bones(bones):
    names = [name for name in bones
             if name.startswith(ARM[0]) and any(mark in name for mark in ("腕", "ひじ", "手", "指"))]
    if not names:
        raise AssertionError("the dump holds no bone of this arm: %r" % (sorted(bones)[:20],))
    return names


class TheDrawnPoseIsThePoseTheSolveAnswersTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(WORK, exist_ok=True)
        with PortOnAHostWithNoWindow("t400-ik-half") as port:
            for operator, params in door(MODEL, MOTION):
                ran(ask(port, operator, **params), "%s %r" % (operator, params))
            ran(ask(port, "set_frame", frame=DRIVEN_FRAME), "set_frame %d" % DRIVEN_FRAME)
            ran(ask(port, "build_controllers"), "build_controllers")
            cls.source = dump_bones(port, "source.jsonl")
            cls.reading = ran(ask(port, "controller_value", name=GOAL, frame=DRIVEN_FRAME),
                              "controller_value %r" % (GOAL,))["data"]
            ran(ask(port, "set_controller_value", name=GOAL, frame=DRIVEN_FRAME, position=list(OFFSET)),
                "set_controller_value %r (the drag)" % (GOAL,))
            cls.dragged = dump_bones(port, "dragged.jsonl")
            ran(ask(port, "set_controller_value", name=GOAL, frame=DRIVEN_FRAME, position=list(OFFSET),
                    rotation=quat_text(TURN_AXIS, TURN_DEGREES)),
                "set_controller_value %r (the same drag, turned)" % (GOAL,))
            cls.drawn = dump_bones(port, "drawn.jsonl")
            ran(ask(port, "collapse_controllers"), "collapse_controllers")
            cls.folded = dump_bones(port, "folded.jsonl")
        cls.goal = transform(cls.source[cls.reading["controller_parent"]],
                             [float(cls.reading["controller_rest"][index]) + OFFSET[index] for index in range(3)])

    def test_the_drawn_chain_end_stands_on_the_goal(self):
        landed = point(self.drawn[WRIST])
        print("[T400] drawn %r, goal %r (%.9g away)" % (landed, self.goal, distance(landed, self.goal)))
        self.assertLessEqual(distance(landed, self.goal), TOLERANCE,
                             "on a frame %r drives, the chain end %r is drawn at %r and the controller's own value"
                             " puts the goal at %r: the half solves the chain and draws only its links"
                             % (GOAL, WRIST, landed, self.goal))

    def test_the_drawn_chain_end_moved_away_from_the_source_pose(self):
        moved = distance(point(self.source[WRIST]), point(self.drawn[WRIST]))
        self.assertGreater(moved, 1.0e-3,
                           "the chain end %r did not move away from its source pose although %r was written:"
                           " nothing was driven, so this frame judges nothing" % (WRIST, GOAL))

    def test_the_drawn_pose_is_the_folded_pose(self):
        names = arm_bones(self.source)
        worst = max(names, key=lambda name: distance(point(self.drawn[name]), point(self.folded[name])))
        off = distance(point(self.drawn[worst]), point(self.folded[worst]))
        print("[T400] worst of %d arm bones: %r at %.9g" % (len(names), worst, off))
        self.assertLessEqual(off, TOLERANCE,
                             "the pose drawn for %r is not the pose folding the same controllers into FK writes:"
                             " %r stands at %r drawn and at %r folded (%.9g MMD units apart)"
                             % (GOAL, worst, point(self.drawn[worst]), point(self.folded[worst]), off))

    def test_the_drawn_pose_is_the_folded_pose_in_orientation_too(self):
        turned = rotation_difference(self.drawn[WRIST], self.dragged[WRIST])
        self.assertGreater(turned, 0.1,
                           "the written turn did not reach the hand (the same drag without it left the hand's world"
                           " orientation %.9g away), so comparing the drawn orientation with the folded one judges"
                           " nothing on this frame" % (turned,))
        names = arm_bones(self.source)
        worst = max(names, key=lambda name: rotation_difference(self.drawn[name], self.folded[name]))
        off = rotation_difference(self.drawn[worst], self.folded[worst])
        print("[T400] worst orientation of %d arm bones: %r at %.9g" % (len(names), worst, off))
        self.assertLessEqual(off, TOLERANCE,
                             "the orientation drawn for %r is not the orientation folding the same controllers into"
                             " FK writes: %r is drawn with the world rotation %r and folded with %r (worst component"
                             " %.9g, tolerance %.9g)"
                             % (GOAL, worst, self.drawn[worst][:3] + self.drawn[worst][4:7] + self.drawn[worst][8:11],
                                self.folded[worst][:3] + self.folded[worst][4:7] + self.folded[worst][8:11],
                                off, TOLERANCE))

    def test_counter_evidence_a_fold_that_leaves_the_hand_unturned_is_caught(self):
        """反证：把折叠那一份里手的朝向换回源姿态（折叠没写手的键），同一条判断就红。"""
        unturned = dict(self.folded)
        unturned[WRIST] = list(self.source[WRIST])
        self.assertGreater(rotation_difference(self.drawn[WRIST], unturned[WRIST]), TOLERANCE,
                           "a folded pose whose hand kept the source orientation passed the orientation comparison:"
                           " this criterion cannot see a fold that bakes the chain but not the turn")


if __name__ == "__main__":
    unittest.main()
