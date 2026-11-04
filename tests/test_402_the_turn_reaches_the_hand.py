#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 03：控制器上的转真的带动手。

判据只判产品面：set_controller_value / controller_value / collapse_controllers 的退出码与答案、dump_bones
写出的世界矩阵、save_project 的工程字节、--api-json 报出的那条参数文案。期望值来自样机（骨名与静置坐标）、
规范（键里的四元数是相对父骨当前朝向的增量，恒等 = 不驱动）与基线（只拖不转的拖动与这份产品逐字节
相同）；几何由判据自己算，不读被测实现。

四条判据各一处：一（写进 90° 之后手的朝向真的变了，而且只动了手）、二（只拖不转零位移，与基线逐字节相同）、
三（算子文案与数据同说"相对父骨当前朝向"）、四（重放守卫在朝向偏出容差时拒绝，报文说出偏在哪一半）。
每条都带一个从外面伪造读数的反证。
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

from control_port_support import run_code  # noqa: E402
import hashing  # noqa: E402
import tmp_root  # noqa: E402
from door_support import door  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "arms-without-ik.pmx")
MOTION = os.path.join(FIXTURES, "arms-without-ik.vmd")
WORK = tmp_root.tmp_dir("t402-the-turn-reaches-the-hand")

FRAME = 30
GOAL = "left_arm_ik"
PARENT = "左肩"
TORSO = "上半身"
WRIST = "左手首"
OFFSET = (0.2, 0.0, 0.0)
TURN_AXIS = (0.0, 1.0, 0.0)
TURN_DEGREES = 90.0
TORSO_DEGREES = 90.0
TOLERANCE = 1.0e-4
# 只拖不转的拖动写出的 dump：这一条判的是"恒等一个字都不动"。
BASE_DRAG_DUMP_SHA256 = "7d9f5d9e114e47ff18d2e2e019f92668fc662bafe68ac2640c79d937458d7778"


def fold(text, limit=1400):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def work(name):
    os.makedirs(WORK, exist_ok=True)
    path = os.path.join(WORK, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path, document):
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(document, handle, ensure_ascii=False)
    return path


def ask(port, operator, **params):
    return entry_answer(port, operator, params)


def ran(answer, what):
    if answer.get("exit_code") != 0:
        raise AssertionError("%s was refused (exit_code=%r): %s"
                             % (what, answer.get("exit_code"), fold(answer.get("text"))))
    return answer


def open_fixtures(port):
    for operator, params in door(MODEL, MOTION):
        ran(ask(port, operator, **params), "%s %r" % (operator, params))
    ran(ask(port, "set_frame", frame=FRAME), "set_frame %d" % FRAME)
    ran(ask(port, "build_controllers"), "build_controllers")


def dump_bones(port, name):
    path = work(name)
    ran(ask(port, "dump_bones", output=path), "dump_bones %s" % name)
    if not os.path.isfile(path):
        raise AssertionError("dump_bones said ok and wrote no file at %r" % (path,))
    bones = {}
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if int(row["frame"]) != FRAME:
                raise AssertionError("the bone exit wrote frame %r for a request about frame %d"
                                     % (row["frame"], FRAME))
            bones[row["bone"]] = [float(value) for value in row["m"]]
    return bones


def save(port, name):
    path = work(name)
    ran(ask(port, "save_project", path=path), "save_project %s" % name)
    if not os.path.isfile(path):
        raise AssertionError("save_project said ok and wrote no file at %r" % (path,))
    return path


def quat_text(axis, degrees):
    half = math.radians(degrees) / 2.0
    scale = math.sin(half)
    return ",".join("%.9g" % value for value in (axis[0] * scale, axis[1] * scale, axis[2] * scale,
                                                 math.cos(half)))


def rotation(matrix):
    return [[matrix[0], matrix[1], matrix[2]],
            [matrix[4], matrix[5], matrix[6]],
            [matrix[8], matrix[9], matrix[10]]]


def multiply(one, other):
    return [[sum(one[row][k] * other[k][column] for k in range(3)) for column in range(3)] for row in range(3)]


def transpose(matrix):
    return [[matrix[column][row] for column in range(3)] for row in range(3)]


def turn_matrix(axis, degrees):
    """罗德里格斯：绕那根轴转那个角。期望值由规范给，不由被测实现给。"""
    length = math.sqrt(sum(value * value for value in axis))
    x, y, z = [value / length for value in axis]
    angle = math.radians(degrees)
    c, s = math.cos(angle), math.sin(angle)
    t = 1.0 - c
    return [[t * x * x + c, t * x * y - s * z, t * x * z + s * y],
            [t * x * y + s * z, t * y * y + c, t * y * z - s * x],
            [t * x * z - s * y, t * y * z + s * x, t * z * z + c]]


def difference(one, other):
    return max(abs(one[row][column] - other[row][column]) for row in range(3) for column in range(3))


def point(matrix):
    return [matrix[3], matrix[7], matrix[11]]


def distance(one, other):
    return math.sqrt(sum((float(a) - float(b)) ** 2 for a, b in zip(one, other)))


def turn_problems(before, after, parent, axis, degrees):
    """这一转的读数：手的朝向相对"只拖不转"的那一份变了多少，期望值 = 父骨当前朝向那一帧里的那一转。"""
    problems = []
    parent_rotation = rotation(parent)
    delta = multiply(multiply(parent_rotation, turn_matrix(axis, degrees)), transpose(parent_rotation))
    expected = multiply(delta, rotation(before))
    error = difference(expected, rotation(after))
    if error > TOLERANCE:
        problems.append("the hand's world orientation after the written turn is not the orientation before it turned"
                        " by %.6g degrees in the parent bone's current frame (worst component %.9g, tolerance %.9g)"
                        % (degrees, error, TOLERANCE))
    return problems


def frame_problems(before, after_rotation, axis, degrees):
    """世界那一份读法必须对不上：父骨转着的时候两个坐标系是分得开的。"""
    world = multiply(turn_matrix(axis, degrees), rotation(before))
    if difference(world, after_rotation) <= TOLERANCE:
        return ["the hand's orientation is the one a turn about the world axis %.3g,%.3g,%.3g would give: the"
                " written value is not read in the parent bone's current frame" % tuple(axis)]
    return []


def entry_answer(port, name, params=None, entry="invoke_operator", with_state=False):
    """One module entry named once by the script; the cells below are what that script saw."""
    code = ("try:\n"
            "    result['answer'] = mmdm.%s(%r, **%r)\n"
            "except Exception as exc:\n"
            "    result['error'] = type(exc).__name__\n"
            "    result['exit_code'] = getattr(exc, 'exit_code', 1)\n"
            "    result['text'] = str(exc)\n" % (entry, name, dict(params or {})))
    if with_state:
        code += "result['state'] = mmdm.invoke_operator('state')['data']\n"
    seen = (run_code(port.port, "import mmdm\n" + code) or {}).get("result") or {}
    if "answer" in seen:
        log = seen["answer"].get("log") or []
        return {"ok": True, "exit_code": 0, "refused": False, "log": log,
                "text": "\n".join(str(line) for line in log), "data": seen["answer"].get("data"),
                "state": seen.get("state") or {}}
    return {"ok": False, "exit_code": seen.get("exit_code"), "refused": seen.get("exit_code") == 2,
            "error": seen.get("error"), "log": [], "text": str(seen.get("text") or ""),
            "state": seen.get("state") or {}}


class ATurnTurnsTheHandAndNothingElseTest(unittest.TestCase):
    """一：写进 90° 之后骨的世界矩阵真的变了，而且只动了末端骨自己。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(WORK, exist_ok=True)
        with PortOnAHostWithNoWindow("t402-turn") as port:
            open_fixtures(port)
            ran(ask(port, "set_controller_value", name=GOAL, frame=FRAME,
                    position="%g,%g,%g" % OFFSET), "set_controller_value (the drag)")
            cls.dragged = dump_bones(port, "dragged.jsonl")
            cls.reading = ran(ask(port, "controller_value", name=GOAL, frame=FRAME),
                              "controller_value %r" % (GOAL,))["data"]
            ran(ask(port, "set_controller_value", name=GOAL, frame=FRAME,
                    position="%g,%g,%g" % OFFSET, rotation=quat_text(TURN_AXIS, TURN_DEGREES)),
                "set_controller_value (the same drag, turned)")
            cls.turned = dump_bones(port, "turned.jsonl")

    def test_the_written_turn_reaches_the_hand(self):
        print("[T402] the hand's first rotation row: dragged %r, turned %r"
              % (self.dragged[WRIST][:3], self.turned[WRIST][:3]))
        problems = turn_problems(self.dragged[WRIST], self.turned[WRIST], self.dragged[PARENT], TURN_AXIS,
                                 TURN_DEGREES)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_turn_moves_no_point_of_the_chain(self):
        moved = [name for name in self.dragged
                 if name != WRIST and self.dragged[name] != self.turned[name]]
        self.assertEqual(moved, [],
                         "a turn about the end bone's head moved other bones: %r changed between the drag and the"
                         " same drag turned (the turn must pivot on the end bone's head and leave the chain where the"
                         " solve put it)" % (moved,))
        off = distance(point(self.dragged[WRIST]), point(self.turned[WRIST]))
        self.assertLessEqual(off, TOLERANCE,
                             "the turn moved the end bone's head by %.9g MMD units: the turn has to pivot on it"
                             % (off,))
        self.assertIs(self.reading["controller_key"], True,
                      "precondition: the drag wrote a controller key on frame %d: %r" % (FRAME, self.reading))

    def test_counter_evidence_a_turn_that_does_not_reach_the_hand_is_caught(self):
        """反证：把"转过"那一份的读数换回"没转"的那一份（手没动），同一条判断就红。"""
        untouched = dict(self.turned)
        untouched[WRIST] = list(self.dragged[WRIST])
        problems = turn_problems(self.dragged[WRIST], untouched[WRIST], self.dragged[PARENT], TURN_AXIS,
                                 TURN_DEGREES)
        self.assertTrue(problems, "the hand was left exactly where the drag put it and the turn comparison stayed"
                                 " green: this criterion cannot see a turn that never reached the hand")


class ADragThatNeverTurnsIsTheBaseCommitTest(unittest.TestCase):
    """二：只拖不转的拖动与基线（32de51f7）逐字节相同；恒等的转也不改一个字节。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(WORK, exist_ok=True)
        with PortOnAHostWithNoWindow("t402-drag") as port:
            open_fixtures(port)
            ran(ask(port, "set_controller_value", name=GOAL, frame=FRAME,
                    position="%g,%g,%g" % OFFSET), "set_controller_value (the drag)")
            cls.dragged_path = work("drag.jsonl")
            ran(ask(port, "dump_bones", output=cls.dragged_path), "dump_bones (the drag)")
            ran(ask(port, "set_controller_value", name=GOAL, frame=FRAME,
                    position="%g,%g,%g" % OFFSET, rotation="0,0,0,1"),
                "set_controller_value (the drag, identity)")
            cls.identity_path = work("drag-identity.jsonl")
            ran(ask(port, "dump_bones", output=cls.identity_path), "dump_bones (the drag, identity)")
        cls.dragged_bytes = read_bytes(cls.dragged_path)
        cls.identity_bytes = read_bytes(cls.identity_path)

    def test_a_drag_that_never_turns_writes_the_base_commits_dump(self):
        print("[T402] the drag's dump: %d bytes sha256=%s" % (len(self.dragged_bytes),
                                                              hashing.sha256_bytes(self.dragged_bytes)))
        self.assertEqual(hashing.sha256_bytes(self.dragged_bytes), BASE_DRAG_DUMP_SHA256,
                         "a controller that was only dragged (never turned) no longer writes the dump the base"
                         " commit wrote: %d bytes sha256=%s, the pinned %s (the pinned reading is this product's"
                         " dump for the same drag; a change to the pose the solve draws is what re-pins it)"
                         % (len(self.dragged_bytes), hashing.sha256_bytes(self.dragged_bytes),
                            BASE_DRAG_DUMP_SHA256))

    def test_an_identity_turn_changes_no_byte(self):
        self.assertEqual(self.dragged_bytes, self.identity_bytes,
                         "writing the identity rotation on top of the same drag changed the drawn pose (%d vs %d"
                         " bytes): identity has to mean 'do not drive it'"
                         % (len(self.dragged_bytes), len(self.identity_bytes)))

    def test_counter_evidence_a_displaced_hand_is_caught(self):
        """反证：把盘上那份读数里的手挪 0.01，基线那一份就不再相等。"""
        shifted = displace_the_hand(self.dragged_bytes, WRIST, 0.01)
        self.assertNotEqual(shifted, self.dragged_bytes,
                            "precondition: the reading was not changed at all (the wrist's y was not found)")
        self.assertNotEqual(hashing.sha256_bytes(shifted), BASE_DRAG_DUMP_SHA256,
                            "a dump with the hand moved by 0.01 MMD units still hashes to the base commit's"
                            " sha256: this criterion cannot see a displacement")


def displace_the_hand(data, bone, amount):
    """在 dump 的字节里把那根骨的世界矩阵抬一点：只改一个数，别的字节一个不动。"""
    text = data.decode("utf-8")
    lines = text.splitlines(True)
    for index, line in enumerate(lines):
        if '"bone":"%s"' % bone not in line:
            continue
        start = line.index('"m":[') + len('"m":[')
        stop = line.index(']', start)
        values = line[start:stop].split(",")
        values[7] = repr(float(values[7]) + amount)
        lines[index] = line[:start] + ",".join(values) + line[stop:]
        break
    return "".join(lines).encode("utf-8")


class TheOperatorTextAndTheDataAgreeTest(unittest.TestCase):
    """三：算子说这一转是相对父骨当前朝向的增量，数据也真的按那一帧换基。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(WORK, exist_ok=True)
        proc = subprocess.run([MMDM, "--api-json"], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", cwd=ROOT)
        payload = json.loads(proc.stdout or "{}")
        entry = [one for one in payload.get("operators") or [] if one.get("name") == "set_controller_value"]
        cls.entry = entry[0] if entry else None
        cls.rotation_help = ""
        if cls.entry is not None:
            for param in cls.entry.get("params") or []:
                if param.get("name") == "rotation":
                    cls.rotation_help = str(param.get("help") or "")
        with PortOnAHostWithNoWindow("t402-frame") as port:
            open_fixtures(port)
            ran(ask(port, "set_controller_value", name=TORSO, frame=FRAME,
                    rotation=quat_text((0.0, 0.0, 1.0), TORSO_DEGREES)), "set_controller_value (the torso)")
            ran(ask(port, "set_controller_value", name=GOAL, frame=FRAME,
                    position="%g,%g,%g" % OFFSET), "set_controller_value (the drag)")
            cls.dragged = dump_bones(port, "frame-dragged.jsonl")
            ran(ask(port, "set_controller_value", name=GOAL, frame=FRAME,
                    position="%g,%g,%g" % OFFSET, rotation=quat_text(TURN_AXIS, TURN_DEGREES)),
                "set_controller_value (the same drag, turned)")
            cls.turned = dump_bones(port, "frame-turned.jsonl")

    def test_the_operator_says_the_turn_is_relative_to_the_parent_bones_orientation(self):
        print("[T402] the rotation parameter says: %s" % self.rotation_help)
        self.assertIsNotNone(self.entry, "the exit reports no set_controller_value operator at all")
        problems = text_problems(self.rotation_help)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_data_turns_the_hand_in_the_parent_bones_frame(self):
        parent = rotation(self.dragged[PARENT])
        self.assertGreater(difference(parent, [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]), 0.1,
                           "precondition: the controller's parent bone is turned on this frame, so the parent's"
                           " frame and the world's frame are two different readings: %r" % (self.dragged[PARENT],))
        problems = turn_problems(self.dragged[WRIST], self.turned[WRIST], self.dragged[PARENT], TURN_AXIS,
                                 TURN_DEGREES)
        problems += frame_problems(self.dragged[WRIST], rotation(self.turned[WRIST]), TURN_AXIS, TURN_DEGREES)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_counter_evidence_the_old_wording_is_caught(self):
        """反证：旧文案（"相对捕获的静置旋转"）过不了同一条判断。"""
        problems = text_problems("x,y,z,w quaternion in VMD order (relative to the captured rest rotation); a"
                                 " degenerate quaternion is refused. On an existing key only this part changes")
        self.assertTrue(problems, "the old wording 'relative to the captured rest rotation' passed the text check:"
                                  " this criterion cannot see the text this change is about")

    def test_counter_evidence_a_world_frame_reading_is_caught(self):
        """反证：把同一份读数按世界轴算，判断就红 —— 两个坐标系在这一帧上是分得开的。"""
        self.assertTrue(frame_problems(self.dragged[WRIST], multiply(turn_matrix(TURN_AXIS, TURN_DEGREES),
                                                                     rotation(self.dragged[WRIST])),
                                       TURN_AXIS, TURN_DEGREES),
                        "a hand turned about the world axis passed the frame check: this criterion cannot tell the"
                        " two frames apart on this frame")


def text_problems(text):
    problems = []
    if "parent bone's current orientation" not in text:
        problems.append("the rotation parameter does not say the value is relative to the parent bone's current"
                        " orientation (it says %r)" % (text,))
    if "captured rest rotation" in text:
        problems.append("the rotation parameter still says the value is relative to a captured rest rotation"
                        " (it says %r)" % (text,))
    return problems


class TheReplayGuardNamesTheHalfThatDriftedTest(unittest.TestCase):
    """四：重放守卫在朝向偏出容差时拒绝，报文说出偏在哪一半；可重放的折叠照旧放行。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(WORK, exist_ok=True)
        with PortOnAHostWithNoWindow("t402-project") as port:
            open_fixtures(port)
            ran(ask(port, "set_controller_value", name=GOAL, frame=FRAME,
                    position="%g,%g,%g" % OFFSET, rotation=quat_text(TURN_AXIS, TURN_DEGREES)),
                "set_controller_value (the drag, turned)")
            cls.project = save(port, "replayable.project.json")
        with PortOnAHostWithNoWindow("t402-fold") as port:
            ran(ask(port, "open_project", path=cls.project), "open_project (the replayable one)")
            ran(ask(port, "set_frame", frame=FRAME), "set_frame %d" % FRAME)
            cls.accepted = ask(port, "collapse_controllers")
        cls.drifted = cls.with_a_second_wrist_track(cls.project)
        with PortOnAHostWithNoWindow("t402-guard") as port:
            ran(ask(port, "open_project", path=cls.drifted), "open_project (the one whose replay drifts)")
            ran(ask(port, "set_frame", frame=FRAME), "set_frame %d" % FRAME)
            cls.before = save(port, "drifted-before.project.json")
            cls.refused = ask(port, "collapse_controllers")
            cls.after = save(port, "drifted-after.project.json")

    @staticmethod
    def with_a_second_wrist_track(project):
        """盘上的动作多带一条同名的腕轨：求值读最后一条，写键写第一条 —— 折叠写下的键就重放不回去。"""
        document = read_json(project)
        motion = document["scene"]["models"][0]["motion"]
        source = [track for track in motion["bone_tracks"] if track["name"] == WRIST][0]
        key = dict(source["keys"][0])
        key["frame"] = FRAME
        motion["bone_tracks"].append({"name": WRIST, "keys": [key]})
        return write_json(work("drifted.project.json"), document)

    def test_a_replayable_fold_is_accepted(self):
        print("[T402] the replayable fold: %s" % fold(self.accepted.get("text")))
        self.assertEqual(self.accepted.get("exit_code"), 0,
                         "a fold whose written keys do replay was refused: %s" % fold(self.accepted.get("text")))

    def test_the_fold_refuses_when_the_orientation_drifts(self):
        print("[T402] the drifted fold: %s" % fold(self.refused.get("text")))
        self.assertNotEqual(self.refused.get("exit_code"), 0,
                            "a motion whose replay turns the hand away from the pose the fold solved was folded"
                            " anyway (exit 0): %s" % fold(self.refused.get("text")))
        problems = guard_problems(self.refused.get("text") or "")
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(read_bytes(self.before), read_bytes(self.after),
                         "a fold that was refused still wrote the project (%d -> %d bytes)"
                         % (len(read_bytes(self.before)), len(read_bytes(self.after))))

    def test_counter_evidence_a_message_that_names_the_wrong_half_is_caught(self):
        """反证：把报文里的那一半换成另一半，同一条判断就红。"""
        text = self.refused.get("text") or ""
        wrong = text.replace("orientation", "position")
        self.assertNotEqual(wrong, text, "precondition: the refusal names the orientation half: %s" % fold(text))
        self.assertTrue(guard_problems(wrong),
                        "a refusal that names the position half passed the check: this criterion cannot see which"
                        " half the message names")


def guard_problems(text):
    problems = []
    lowered = text.lower()
    if "orientation" not in lowered:
        problems.append("the refusal does not name the orientation half: %r" % (fold(text),))
    if "position half drifted" in lowered or "both halves drifted" in lowered:
        problems.append("the refusal says the position half drifted too, although the chain end replayed onto its"
                        " goal: %r" % (fold(text),))
    return problems


if __name__ == "__main__":
    unittest.main(verbosity=2)
