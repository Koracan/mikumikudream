#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 03：相机键的候选曲线。六条曲线先进视图当草稿，段内的取景跟着它变，而相机的姿态候选仍然优先。"""
import json
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import operator_call_support                        # noqa: E402
import tmp_root                                     # noqa: E402
from control_port_support import Port, run_code     # noqa: E402

TMP = tmp_root.tmp_dir("t121-a-camera-key-previews-its-candidate-curve")
PREV = 0
KEY = 100
BETWEEN = 50
OUTSIDE = 150
KEY_CURVE = [20, 20, 107, 107]
#: A curve the evaluator carries: 0..127 is the whole range VMD quantises a control point to.
STRONG = [105, 5, 110, 0]
NEAR = -45.0
FAR = -10.0
HELD_POSE = -7.0
MARK = "[C121] "

SCRIPT = operator_call_support.prelude() + """
import json

from mmdm import window

PREV = __PREV__
KEY = __KEY__
BETWEEN = __BETWEEN__
OUTSIDE = __OUTSIDE__
KEY_CURVE = __KEY_CURVE__
STRONG = __STRONG__
NEAR = __NEAR__
FAR = __FAR__
HELD_POSE = __HELD_POSE__


def state():
    return call("state")["data"] or {}


def framing():
    camera = ((call("properties")["data"] or {}).get("camera") or {})
    return {"source": camera.get("source"), "distance": camera.get("distance"),
            "look_at": camera.get("look_at"), "fov_degrees": camera.get("fov_degrees")}


def a_key(frame):
    records = call("camera_key", frame=frame)["data"] or []
    return records[0] if records else {}


def where_the_hand_stands():
    return {"depth": (call("history")["data"] or {}).get("depth"),
            "identity": (call("_appearance")["data"] or {}).get("edit_identity")}


def showed(frame):
    # 画面由钟的一拍画出来，而读数只在这个进程里：读之前让窗口走一拍。
    call("set_frame", frame=frame)
    window.refresh_widgets()
    call("beat", width=window.viewport_canvas()[0], height=window.viewport_canvas()[1])
    return framing()


def hold(frame=KEY, curve=STRONG):
    return call("_hold_camera_curve", phase="hold", frame=frame, interpolation={"distance": curve})


def drop():
    return call("_hold_camera_curve", phase="drop", frame=KEY)


def a_scene():
    call("new_project")
    call("camera_set_key", frame=PREV, look_at=[0.0, 10.0, 0.0], distance=NEAR, fov=30)
    call("camera_set_key", frame=KEY, look_at=[0.0, 10.0, 0.0], distance=FAR, fov=30,
         interpolation={"distance": KEY_CURVE})
    call("select_row", row="camera:0")


def say(report):
    print(__MARK__ + json.dumps(report, sort_keys=True))


report = {}
a_scene()
report["before"] = showed(BETWEEN)
report["key_before"] = a_key(KEY).get("interpolation")
# 造场景那两次写要先把它们自己那一格落下来，之后的两格才只可能是候选的。
report["setup_checkpoint"] = call("push_checkpoint", label="setup")
report["state_before"] = where_the_hand_stands()

report["held_answer"] = hold()
report["held"] = showed(BETWEEN)
report["key_held"] = a_key(KEY).get("interpolation")
report["undo_after_hold_answer"] = call("push_checkpoint", label="held")
report["state_held"] = where_the_hand_stands()

report["dropped_answer"] = drop()
report["dropped"] = showed(BETWEEN)
report["undo_after_drop_answer"] = call("push_checkpoint", label="dropped")
report["state_dropped"] = where_the_hand_stands()
report["key_outside"] = a_key(KEY).get("interpolation")

report["outside_before"] = showed(OUTSIDE)
report["outside_hold_answer"] = hold()
report["outside_held"] = showed(OUTSIDE)
report["outside_drop_answer"] = drop()
report["outside_dropped"] = showed(OUTSIDE)

# 相机的姿态候选压过曲线候选：整份取景是它，曲线候选只在那份取景之下。
a_scene()
report["pose_before"] = showed(BETWEEN)
report["pose_hold_answer"] = call("_edit_camera", component="camera_distance", value=HELD_POSE)
report["pose_held"] = showed(BETWEEN)
report["pose_curve_answer"] = hold()
report["pose_with_curve"] = showed(BETWEEN)
report["pose_curve_drop_answer"] = drop()
report["pose_after_drop"] = showed(BETWEEN)
say(report)
"""


def script_of():
    body = SCRIPT
    for token, value in (("__PREV__", str(PREV)), ("__KEY__", str(KEY)),
                         ("__BETWEEN__", str(BETWEEN)),
                         ("__OUTSIDE__", str(OUTSIDE)), ("__KEY_CURVE__", repr(KEY_CURVE)),
                         ("__STRONG__", repr(STRONG)), ("__NEAR__", repr(NEAR)), ("__FAR__", repr(FAR)),
                         ("__HELD_POSE__", repr(HELD_POSE)),
                         ("__MARK__", repr(MARK))):
        body = body.replace(token, value)
    return body


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def ran(host, script, what):
    answer = run_code(host.port, script)
    if answer.get("status") != "ok":
        raise AssertionError("%s did not run: %s" % (what, fold(json.dumps(answer))))
    for line in (answer.get("stdout") or "").splitlines():
        if line.startswith(MARK):
            return json.loads(line[len(MARK):])
    raise AssertionError("%s printed no reading line: %s" % (what, fold(json.dumps(answer))))


def the_arm():
    if "run" in _ARMS:
        return _ARMS["run"]
    os.makedirs(TMP, exist_ok=True)
    window = Port(label="c121-window")
    if window.port is None:
        raise AssertionError("the window opened no control port at all: %s"
                             % fold("\n".join(window.lines[-20:])))
    try:
        block = ran(window, script_of(), "the camera candidate curve arm")
        block["lines"] = list(window.lines)
    finally:
        window.close()
    _ARMS["run"] = block
    return block


_ARMS = {}


def answer_problems(reading, name):
    answer = reading.get(name) or {}
    if answer.get("ok") is not True:
        return ["%s 被拒绝了：%r" % (name, fold(str(answer)))]
    return []


def framing_problems(reading, held_name, dropped_name, before_name="before"):
    """段内那台相机真的跟着候选走，drop 之后又回到原处，而相机键的六条曲线一个都没动。"""
    problems = []
    before = reading.get(before_name) or {}
    held = reading.get(held_name) or {}
    dropped = reading.get(dropped_name) or {}
    if not before or not held or not dropped:
        problems.append("取景读数不完整：%r / %r / %r" % (before_name, held_name, dropped_name))
        return problems
    if held.get("distance") == before.get("distance") and held.get("look_at") == before.get("look_at"):
        problems.append("第 %d 帧的取景在 hold 一条强非线性曲线之后没有变：前后都是 %r" % (BETWEEN, before))
    if reading.get("key_before") != reading.get("key_held"):
        problems.append("hold 期间相机键自己的六条曲线变了：%r -> %r"
                        % (reading.get("key_before"), reading.get("key_held")))
    if (reading.get("key_held") or {}).get("distance") != KEY_CURVE:
        problems.append("相机键的 distance 曲线不再是它原来那四个数：%r"
                        % ((reading.get("key_held") or {}).get("distance"),))
    if dropped != before:
        problems.append("drop 之后第 %d 帧的取景是 %r，而不是 hold 之前的 %r" % (BETWEEN, dropped, before))
    problems.extend(answer_problems(reading, "held_answer"))
    problems.extend(answer_problems(reading, "dropped_answer"))
    return problems


def outside_problems(reading):
    problems = []
    outside = reading.get("outside_before") or {}
    if not outside:
        problems.append("段外那一帧没有取景读数")
        return problems
    if reading.get("outside_held") != outside:
        problems.append("第 %d 帧在候选的段外，hold 之后取景却从 %r 变成了 %r"
                        % (OUTSIDE, outside, reading.get("outside_held")))
    if reading.get("outside_dropped") != outside:
        problems.append("第 %d 帧在候选的段外，drop 之后取景是 %r 而不是 %r"
                        % (OUTSIDE, reading.get("outside_dropped"), outside))
    if outside == (reading.get("before") or {}):
        problems.append("段外的第 %d 帧与段内的第 %d 帧读出同一份取景：这条判据的前提不成立" % (OUTSIDE, BETWEEN))
    if reading.get("key_outside") != reading.get("key_before"):
        problems.append("段外这一臂里相机键的曲线动了：%r -> %r"
                        % (reading.get("key_before"), reading.get("key_outside")))
    return problems


def pose_candidate_problems(reading):
    """整份取景的姿态候选压过曲线候选：曲线候选进进出出，取景一直是姿态候选那一份。"""
    problems = []
    held = reading.get("pose_held") or {}
    with_curve = reading.get("pose_with_curve") or {}
    after = reading.get("pose_after_drop") or {}
    for name in ("pose_before", "pose_held", "pose_with_curve", "pose_after_drop"):
        if not reading.get(name):
            problems.append("%s 没有读数" % name)
    if problems:
        return problems
    if held.get("source") != "candidate" or held.get("distance") != HELD_POSE:
        problems.append("姿态候选举起之后取景是 %r，而不是 source=candidate、distance=%r 的那一份"
                        % (held, HELD_POSE))
    if with_curve.get("source") != "candidate" or with_curve.get("distance") != HELD_POSE:
        problems.append("曲线候选把姿态候选盖掉了：%r -> %r" % (held, with_curve))
    if after.get("source") != "candidate" or after.get("distance") != HELD_POSE:
        problems.append("drop 一条曲线候选顺手丢掉了姿态候选：%r -> %r" % (with_curve, after))
    problems.extend(answer_problems(reading, "pose_hold_answer"))
    problems.extend(answer_problems(reading, "pose_curve_answer"))
    problems.extend(answer_problems(reading, "pose_curve_drop_answer"))
    return problems


def undo_problems(reading):
    problems = []
    for name in ("state_before", "state_held", "state_dropped"):
        if not reading.get(name):
            problems.append("%s 没有读数" % name)
    if problems:
        return problems
    if reading["state_held"] != reading["state_before"]:
        problems.append("hold 之后手站在别处了：%r -> %r" % (reading["state_before"], reading["state_held"]))
    if reading["state_dropped"] != reading["state_before"]:
        problems.append("drop 之后手站在别处了：%r -> %r" % (reading["state_before"], reading["state_dropped"]))
    for name in ("undo_after_hold_answer", "undo_after_drop_answer"):
        if (reading.get(name) or {}).get("ok") is not True:
            problems.append("%s 被拒绝了：%r" % (name, fold(str(reading.get(name)))))
    return problems


class ACameraKeyPreviewsItsCandidateCurveTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.door = the_arm()

    def test_the_preview_moves_the_framing_and_not_the_key(self):
        problems = framing_problems(self.door, "held", "dropped")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[C121] preview: before=%r held=%r key=%r"
              % (self.door.get("before"), self.door.get("held"),
                 (self.door.get("key_held") or {}).get("distance")))

    def test_outside_the_section_nothing_moves(self):
        problems = outside_problems(self.door)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[C121] outside: before=%r held=%r"
              % (self.door.get("outside_before"), self.door.get("outside_held")))

    def test_a_held_framing_wins_over_the_curve(self):
        problems = pose_candidate_problems(self.door)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[C121] pose candidate: held=%r with_curve=%r after_drop=%r"
              % (self.door.get("pose_held"), self.door.get("pose_with_curve"), self.door.get("pose_after_drop")))

    def test_the_candidate_writes_no_edit_data_and_no_undo_step(self):
        problems = undo_problems(self.door)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[C121] undo: before=%r held=%r dropped=%r"
              % (self.door.get("state_before"), self.door.get("state_held"), self.door.get("state_dropped")))

if __name__ == "__main__":
    unittest.main(verbosity=2)
