#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The goal a controller is dragged to lands in the reachable band, and the author's value stays.

What this judges, from the product surface only: the answers of set_controller_value,
controller_value and collapse_controllers, the world matrices dump_bones writes, and the
controller key the project file carries. The chain root, the two link lengths and the
requested goal are computed here from the rest dump and from the controller's own reading,
never read from the implementation.

The reachable band of a two link chain is [|upper - lower|, upper + lower]: the outer bound
is the arm stretched out, the inner one is the arm folded back to the stop. A drag beyond the
outer bound must leave the end on the outer bound, in the direction of the drag; a drag into
the shoulder pit must fold the arm to the inner stop; a drag inside the band must land on the
goal the author wrote. The value written into the track is never rewritten, and folding the
same far value into FK writes keys instead of refusing the replay.

Each criterion answers two questions. The far, inner, fold and reading criteria catch the
frozen arm: before the band existed the end did not move at all, the fold was refused, and
the log carried no requested goal. The reachable and read-back criteria catch a solver that
rewrites the goal it was given. All of them stay green for any correct solve: they read the
chain geometry and the product's own cells, not the step that clamps.
"""
import json
import math
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import hashing  # noqa: E402
from control_port_support import run_code  # noqa: E402
import tmp_root  # noqa: E402
from door_support import door  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "arms-without-ik.pmx")
MOTION = os.path.join(FIXTURES, "arms-without-ik.vmd")
WORK = tmp_root.tmp_dir("t401-reach-band")

FRAME = 30
GOAL = "left_arm_ik"
ARM = "左腕"
ELBOW = "左ひじ"
WRIST = "左手首"
TOLERANCE = 1.0e-4
# The margin the inner stop may carry is a convergence tolerance, far below this.
STOP_TOLERANCE = 1.0e-3
# The far drag asks for a goal this many MMD units below the chain end.
FAR_BELOW = 20.0
# The requested point in the shoulder pit, in MMD units from the chain root.
PIT_DISTANCE = 0.5

REQUESTED_CELLS = re.compile(r"requested_goal=\((?P<goal>[^)]*)\) requested_distance=(?P<distance>[-+0-9.eE]+)")


def work(name):
    os.makedirs(WORK, exist_ok=True)
    path = os.path.join(WORK, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def fold(text, limit=1400):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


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
    with open(path, "rb") as handle:
        blob = handle.read()
    bones = {}
    for line in blob.decode("utf-8").splitlines():
        row = json.loads(line)
        if int(row["frame"]) != FRAME:
            raise AssertionError("the bone exit wrote frame %r for a request about frame %d"
                                 % (row["frame"], FRAME))
        bones[row["bone"]] = [float(value) for value in row["m"]]
    return bones, hashing.sha256_bytes(blob)


def point(matrix):
    return [matrix[3], matrix[7], matrix[11]]


def transform(matrix, value):
    return [sum(matrix[row * 4 + column] * value[column] for column in range(3)) + matrix[row * 4 + 3]
            for row in range(3)]


def to_parent_space(matrix, world):
    translation = [matrix[3], matrix[7], matrix[11]]
    away = [world[index] - translation[index] for index in range(3)]
    return [sum(matrix[index * 4 + column] * away[column] for column in range(3)) for index in range(3)]


def distance(one, other):
    return math.sqrt(sum((float(a) - float(b)) ** 2 for a, b in zip(one, other)))


def unit(vector):
    size = math.sqrt(sum(value * value for value in vector))
    if size <= 1.0e-12:
        raise AssertionError("the rest chain has no direction to drag along: %r" % (vector,))
    return [value / size for value in vector]


def near(one, other, tolerance=TOLERANCE):
    return len(one) == len(other) and all(abs(float(a) - float(b)) <= tolerance for a, b in zip(one, other))


def reading(port, name, frame=FRAME):
    return ran(ask(port, "controller_value", name=name, frame=frame),
               "controller_value %r" % (name,))["data"]


def write_goal(port, offset):
    return ran(ask(port, "set_controller_value", name=GOAL, frame=FRAME,
                   position=",".join(repr(float(value)) for value in offset)),
               "set_controller_value %r" % (GOAL,))


def graph_driven_frames(port):
    data = ran(ask(port, "ik_graph"), "ik_graph")["data"]
    if not isinstance(data, dict) or "ik_graph_driven_frames" not in data:
        raise AssertionError("ik_graph answered without ik_graph_driven_frames: %s" % fold(json.dumps(data)))
    return data["ik_graph_driven_frames"]


def open_session(port):
    for operator, params in door(MODEL, MOTION):
        ran(ask(port, operator, **params), "%s %r" % (operator, params))
    ran(ask(port, "set_frame", frame=FRAME), "set_frame %d" % FRAME)
    ran(ask(port, "build_controllers"), "build_controllers")


class Arm(object):
    """The chain geometry the rest dump reports, and the world goal a value writes."""

    def __init__(self, rest, controller):
        self.rest = rest
        self.root = point(rest[ARM])
        self.upper = distance(self.root, point(rest[ELBOW]))
        self.lower = distance(point(rest[ELBOW]), point(rest[WRIST]))
        self.chain = self.upper + self.lower
        self.shortest = abs(self.upper - self.lower)
        self.parent = controller["controller_parent"]
        self.captured = [float(value) for value in controller["controller_rest"]]
        self.parent_matrix = rest[self.parent]

    def world_goal(self, offset):
        return transform(self.parent_matrix, [self.captured[index] + float(offset[index]) for index in range(3)])

    def offset_for(self, world):
        return [to_parent_space(self.parent_matrix, world)[index] - self.captured[index] for index in range(3)]


def reach_problems(rest, drawn, requested):
    """The far drag reaches for the goal it was dragged to instead of freezing."""
    problems = []
    before = distance(point(rest[WRIST]), requested)
    after = distance(point(drawn[WRIST]), requested)
    if not after < before - 1.0e-3:
        problems.append("the end is %.1f units from its goal, and it stood %.1f units away before the drag: the arm"
                        " did not reach for it" % (after, before))
    return problems


def band_problems(rest, drawn, arm, requested, expected_end):
    """The far drag: both links moved, and the end stands on the outer bound in the drag direction."""
    problems = []
    moved_wrist = distance(point(drawn[WRIST]), point(rest[WRIST]))
    moved_elbow = distance(point(drawn[ELBOW]), point(rest[ELBOW]))
    if moved_wrist <= 1.0e-3 or moved_elbow <= 1.0e-3:
        problems.append("the drag did not move the chain: the wrist moved %.9g and the elbow %.9g MMD units"
                        % (moved_wrist, moved_elbow))
    landed = point(drawn[WRIST])
    off = distance(landed, expected_end)
    if off > TOLERANCE:
        problems.append("the end is %.9g units from its goal: it stands at %r, and the reachable band's outer"
                        " bound along the drag direction %r is %r (chain root %r, chain length %.9g)"
                        % (off, landed, unit([requested[i] - arm.root[i] for i in range(3)]), expected_end,
                           arm.root, arm.chain))
    return problems


def inner_problems(rest, drawn, arm, requested):
    """The shoulder pit: the arm folds back to the inner stop in the drag direction."""
    problems = []
    moved_wrist = distance(point(drawn[WRIST]), point(rest[WRIST]))
    if moved_wrist <= 1.0e-3:
        problems.append("the drag into the shoulder pit did not move the chain end (%.9g MMD units)"
                        % (moved_wrist,))
    direction = unit([requested[i] - arm.root[i] for i in range(3)])
    expected = [arm.root[i] + arm.shortest * direction[i] for i in range(3)]
    landed = point(drawn[WRIST])
    off = distance(landed, expected)
    if off > STOP_TOLERANCE:
        problems.append("the end is %.9g units from the inner stop: it stands at %r, and the shortest reach"
                        " |upper - lower| = %.9g along the drag direction puts the stop at %r (chain root %r)"
                        % (off, landed, arm.shortest, expected, arm.root))
    reach = distance(landed, arm.root)
    if abs(reach - arm.shortest) > STOP_TOLERANCE:
        problems.append("the end stands %.9g MMD units from the chain root, and the folded stop is at %.9g"
                        % (reach, arm.shortest))
    return problems


def folded_problems(drawn, folded, names):
    """The fold wrote the pose the solve drew, over every bone the chain carries."""
    problems = []
    worst = max(names, key=lambda name: distance(point(drawn[name]), point(folded[name])))
    off = distance(point(drawn[worst]), point(folded[worst]))
    if off > TOLERANCE:
        problems.append("the folded pose is not the pose the solve drew: %r stands at %r drawn and at %r folded"
                        " (%.9g MMD units apart)" % (worst, point(drawn[worst]), point(folded[worst]), off))
    return problems


def arm_bones(bones):
    names = [name for name in bones if name.startswith("左") and any(mark in name for mark in ("腕", "ひじ", "手"))]
    if not names:
        raise AssertionError("the dump holds no bone of this arm: %r" % (sorted(bones)[:20],))
    return names


def requested_cells(text):
    match = REQUESTED_CELLS.search(text or "")
    if match is None:
        return None
    values = [float(value) for value in match.group("goal").split(",")]
    if len(values) != 3:
        return None
    return values, float(match.group("distance"))


def reading_problems(text, expected_goal, expected_distance):
    """The fold's own log line names the author's goal and the distance the end keeps from it."""
    cells = requested_cells(text)
    if cells is None:
        return ["the fold's log line carries no requested_goal=(...) requested_distance=... cells: %s" % fold(text)]
    problems = []
    goal, reported = cells
    if not near(goal, expected_goal, TOLERANCE):
        problems.append("the log names the requested goal %r, and the value written puts it at %r"
                        % (goal, expected_goal))
    if abs(reported - expected_distance) > STOP_TOLERANCE:
        problems.append("the log says the end is %.9g units from its requested goal, and the drag puts it %.9g units"
                        " beyond the reachable band" % (reported, expected_distance))
    return problems


def value_problems(current, written):
    problems = []
    if not current.get("controller_key"):
        problems.append("the controller carries no key on frame %d after the write: %r" % (FRAME, current))
    if not near(current.get("controller_value") or [], written, 1.0e-5):
        problems.append("the value reads back as %r and the author wrote %r"
                        % (current.get("controller_value"), written))
    return problems


def reachable_problems(drawn, requested):
    problems = []
    landed = point(drawn[WRIST])
    off = distance(landed, requested)
    if off > TOLERANCE:
        problems.append("the end is %.9g units from its goal: it stands at %r and the controller puts the goal at"
                        " %r" % (off, landed, requested))
    return problems


class TheFarDragStretchesTheArmIntoTheReachableBandTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(WORK, exist_ok=True)
        with PortOnAHostWithNoWindow("t401-far") as port:
            open_session(port)
            cls.rest, cls.rest_sha = dump_bones(port, "far-rest.jsonl")
            cls.arm = Arm(cls.rest, reading(port, GOAL))
            cls.requested = [point(cls.rest[WRIST])[index] + (0.0, -FAR_BELOW, 0.0)[index] for index in range(3)]
            cls.direction = unit([cls.requested[index] - cls.arm.root[index] for index in range(3)])
            cls.expected_end = [cls.arm.root[index] + cls.arm.chain * cls.direction[index] for index in range(3)]
            cls.expected_distance = distance(cls.requested, cls.arm.root) - cls.arm.chain
            cls.offset = cls.arm.offset_for(cls.requested)
            write_goal(port, cls.offset)
            cls.drawn, cls.drawn_sha = dump_bones(port, "far-drawn.jsonl")
            cls.current = reading(port, GOAL)
            cls.saved = work("far.project.json")
            ran(ask(port, "save_project", path=cls.saved), "save_project")
            cls.driven_before = graph_driven_frames(port)
            cls.fold = ask(port, "collapse_controllers")
            cls.driven_after = graph_driven_frames(port)
            cls.folded, cls.folded_sha = dump_bones(port, "far-folded.jsonl")

    def test_the_far_drag_reaches_for_the_goal_it_was_dragged_to(self):
        print("[T401] far: requested %r, end %r (%.9g before the drag)"
              % (self.requested, point(self.drawn[WRIST]), distance(point(self.rest[WRIST]), self.requested)))
        problems = reach_problems(self.rest, self.drawn, self.requested)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_far_drag_moves_the_wrist_and_the_elbow(self):
        print("[T401] far: wrist %r -> %r, elbow %r -> %r" % (point(self.rest[WRIST]), point(self.drawn[WRIST]),
                                                              point(self.rest[ELBOW]), point(self.drawn[ELBOW])))
        self.assertGreater(distance(point(self.drawn[WRIST]), point(self.rest[WRIST])), 1.0e-3,
                           "the far drag left the chain end where it was: the arm froze instead of reaching for the"
                           " goal %r" % (self.requested,))
        self.assertGreater(distance(point(self.drawn[ELBOW]), point(self.rest[ELBOW])), 1.0e-3,
                           "the far drag left the elbow where it was: the chain did not bend toward %r"
                           % (self.requested,))

    def test_the_dumped_bone_rows_of_the_chain_leave_the_rest_pose(self):
        print("[T401] far: rest sha %r, drawn sha %r" % (self.rest_sha, self.drawn_sha))
        for name in (WRIST, ELBOW):
            off = distance(point(self.drawn[name]), point(self.rest[name]))
            self.assertGreater(off, 1.0e-3,
                               "the dumped bone row of %r still stands at the rest pose %r (%.9g MMD units): the"
                               " artifact on disk is the pose before the drag"
                               % (name, point(self.rest[name]), off))

    def test_the_chain_end_stands_on_the_reachable_bands_outer_bound(self):
        problems = band_problems(self.rest, self.drawn, self.arm, self.requested, self.expected_end)
        print("[T401] far: expected end %r, landed %r" % (self.expected_end, point(self.drawn[WRIST])))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_authors_value_reads_back_unchanged(self):
        print("[T401] far: written %r, read back %r" % (self.offset, self.current.get("controller_value")))
        problems = value_problems(self.current, self.offset)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_saved_project_carries_the_authors_value(self):
        with open(self.saved, encoding="utf-8") as handle:
            document = json.load(handle)
        tracks = document["scene"]["models"][0]["motion"].get("controller_tracks") or []
        found = [track for track in tracks if track.get("name") == GOAL]
        self.assertEqual(len(found), 1, "the saved project holds %d controller track(s) named %r: %r"
                         % (len(found), GOAL, [track.get("name") for track in tracks]))
        keys = [key for key in found[0].get("keys") or [] if int(key["frame"]) == FRAME]
        self.assertEqual(len(keys), 1, "the saved project holds %d key(s) on frame %d: %r"
                         % (len(keys), FRAME, found[0].get("keys")))
        self.assertTrue(near(keys[0]["position"], self.offset, 1.0e-5),
                        "the track carries %r and the author wrote %r: the clamp rewrote the author's value"
                        % (keys[0]["position"], self.offset))

    def test_the_same_far_value_folds_and_the_fold_replays(self):
        print("[T401] far fold: %s" % fold(self.fold.get("text")))
        ran(self.fold, "collapse_controllers (the far value)")
        self.assertEqual(self.driven_before, 1, "precondition: the written key drives exactly one frame: %r"
                         % (self.driven_before,))
        self.assertEqual(self.driven_after, 0,
                         "the controller still drives the frame after the fold: the far value was not folded (%r)"
                         % (self.driven_after,))
        problems = folded_problems(self.drawn, self.folded, arm_bones(self.rest))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_fold_log_names_the_requested_goal_and_the_distance(self):
        print("[T401] far fold log: %s" % fold(self.fold.get("text")))
        problems = reading_problems(self.fold.get("text") or "", self.requested, self.expected_distance)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_counter_evidence_a_frozen_arm_is_caught_by_the_reach_criterion(self):
        frozen = dict(self.drawn)
        frozen[WRIST] = self.rest[WRIST]
        problems = reach_problems(self.rest, frozen, self.requested)
        self.assertTrue(problems, "a dump that still shows the rest pose passed the reach criterion: it cannot see a"
                                  " frozen arm")

    def test_counter_evidence_a_dump_that_did_not_move_is_caught(self):
        frozen = dict(self.drawn)
        frozen[WRIST] = self.rest[WRIST]
        frozen[ELBOW] = self.rest[ELBOW]
        problems = band_problems(self.rest, frozen, self.arm, self.requested, self.expected_end)
        self.assertTrue(problems, "a dump that still shows the rest pose passed the band criterion: it cannot see a"
                                  " frozen arm")

    def test_counter_evidence_a_wrong_log_cell_is_caught(self):
        good = "collapse_controllers: requested_goal=(%.9g,%.9g,%.9g) requested_distance=%.9g" % (
            self.requested[0], self.requested[1], self.requested[2], self.expected_distance)
        self.assertEqual(reading_problems(good, self.requested, self.expected_distance), [],
                         "precondition: a line that names the requested goal and the distance passes the reading"
                         " criterion")
        wrong = REQUESTED_CELLS.sub("requested_distance=1.0", good)
        problems = reading_problems(wrong, self.requested, self.expected_distance)
        self.assertTrue(problems, "a log line whose requested distance is wrong passed the reading criterion: it"
                                  " cannot see a forged cell")

    def test_counter_evidence_a_fold_that_did_not_replay_is_caught(self):
        not_folded = dict(self.drawn)
        moved = list(not_folded[WRIST])
        moved[3] = moved[3] + 1.0
        not_folded[WRIST] = moved
        problems = folded_problems(self.drawn, not_folded, arm_bones(self.rest))
        self.assertTrue(problems, "a folded dump that stands one unit off the drawn pose passed the fold criterion:"
                                  " it cannot see a fold that did not replay")

    def test_counter_evidence_a_rewritten_value_is_caught(self):
        tampered = dict(self.current)
        tampered["controller_value"] = [0.0, 0.0, 0.0]
        problems = value_problems(tampered, self.offset)
        self.assertTrue(problems, "a reading that says the value is zero passed the read-back criterion: it cannot"
                                  " see the author's value being rewritten")


class AReachableDragStaysOnItsGoalTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(WORK, exist_ok=True)
        with PortOnAHostWithNoWindow("t401-reachable") as port:
            open_session(port)
            cls.rest, cls.rest_sha = dump_bones(port, "reachable-rest.jsonl")
            cls.arm = Arm(cls.rest, reading(port, GOAL))
            cls.dumps = {}
            cls.goals = {}
            for amount in (1.0, 3.0):
                offset = [0.0, amount, 0.0]
                write_goal(port, offset)
                cls.dumps[amount] = dump_bones(port, "reachable-%g.jsonl" % amount)[0]
                cls.goals[amount] = cls.arm.world_goal(offset)

    def test_a_reachable_drag_lands_on_the_goal(self):
        for amount in (1.0, 3.0):
            problems = reachable_problems(self.dumps[amount], self.goals[amount])
            print("[T401] raise %g: goal %r, landed %r" % (amount, self.goals[amount],
                                                           point(self.dumps[amount][WRIST])))
            self.assertEqual(problems, [], "raise %g: %s" % (amount, "\n".join(problems)))

    def test_a_reachable_drag_still_moves_the_chain(self):
        for amount in (1.0, 3.0):
            self.assertGreater(distance(point(self.dumps[amount][WRIST]), point(self.rest[WRIST])), 1.0e-3,
                               "raise %g did not move the chain end" % (amount,))

    def test_counter_evidence_a_dump_off_its_goal_is_caught(self):
        shifted = dict(self.dumps[1.0])
        shifted[WRIST] = self.rest[WRIST]
        problems = reachable_problems(shifted, self.goals[1.0])
        self.assertTrue(problems, "a dump that stands on the rest pose passed the reachable criterion: it cannot see"
                                  " an end that is not on its goal")


class TheShoulderPitFoldsTheArmToTheStopTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(WORK, exist_ok=True)
        with PortOnAHostWithNoWindow("t401-pit") as port:
            open_session(port)
            cls.rest, cls.rest_sha = dump_bones(port, "pit-rest.jsonl")
            cls.arm = Arm(cls.rest, reading(port, GOAL))
            direction = unit([cls.arm.world_goal([0.0, 0.0, 0.0])[index] - cls.arm.root[index]
                              for index in range(3)])
            cls.requested = [cls.arm.root[index] + PIT_DISTANCE * direction[index] for index in range(3)]
            cls.offset = cls.arm.offset_for(cls.requested)
            write_goal(port, cls.offset)
            cls.drawn, cls.drawn_sha = dump_bones(port, "pit-drawn.jsonl")
            cls.driven_before = graph_driven_frames(port)
            cls.fold = ask(port, "collapse_controllers")
            cls.driven_after = graph_driven_frames(port)
            cls.folded, cls.folded_sha = dump_bones(port, "pit-folded.jsonl")

    def test_the_arm_folds_all_the_way_to_the_stop(self):
        print("[T401] pit: requested %r, landed %r, root %r, shortest %.9g"
              % (self.requested, point(self.drawn[WRIST]), self.arm.root, self.arm.shortest))
        problems = inner_problems(self.rest, self.drawn, self.arm, self.requested)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_shoulder_pit_fold_is_not_refused(self):
        print("[T401] pit fold: %s" % fold(self.fold.get("text")))
        ran(self.fold, "collapse_controllers (the value in the shoulder pit)")
        self.assertEqual(self.driven_before, 1, "precondition: the written key drives exactly one frame: %r"
                         % (self.driven_before,))
        self.assertEqual(self.driven_after, 0, "the controller still drives the frame after the fold: %r"
                         % (self.driven_after,))
        problems = folded_problems(self.drawn, self.folded, arm_bones(self.rest))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_fold_log_names_the_short_distance(self):
        problems = reading_problems(self.fold.get("text") or "", self.requested,
                                    self.arm.shortest - PIT_DISTANCE)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_counter_evidence_a_frozen_arm_in_the_pit_is_caught(self):
        frozen = dict(self.drawn)
        frozen[WRIST] = self.rest[WRIST]
        frozen[ELBOW] = self.rest[ELBOW]
        problems = inner_problems(self.rest, frozen, self.arm, self.requested)
        self.assertTrue(problems, "a dump that still shows the rest pose passed the inner stop criterion: it cannot"
                                  " see an arm that did not fold")


if __name__ == "__main__":
    unittest.main(verbosity=2)
