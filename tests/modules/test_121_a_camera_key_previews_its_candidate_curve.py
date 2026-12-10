#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块只起一扇窗口（离屏平台）：相机候选曲线由窗口层的内部算子放进视图，取景读数也只在这个进程里。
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

import tmp_root                                     # noqa: E402
from control_port_support import Port, run_code     # noqa: E402

TMP = tmp_root.tmp_dir("t121-a-camera-key-previews-its-candidate-curve")
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
PREV = 0
KEY = 100
BETWEEN = 50
OUTSIDE = 150
KEY_CURVE = [20, 20, 107, 107]
#: A curve the evaluator carries: 0..127 is the whole range VMD quantises a control point to.
STRONG = [105, 5, 110, 0]
NEAR = -45.0
FAR = -10.0
LINEAR_MIDDLE = -27.5
HELD_POSE = -7.0
HELD_BONE = 4.0
FIRST_END = 10.0
SECOND_END = 100.0
BONE = "\u68d2"
MARK = "[C121] "

SCRIPT = """
import json

import mmdm
from mmdm import ui

MODEL = __MODEL__
PREV = __PREV__
KEY = __KEY__
BETWEEN = __BETWEEN__
OUTSIDE = __OUTSIDE__
KEY_CURVE = __KEY_CURVE__
STRONG = __STRONG__
NEAR = __NEAR__
FAR = __FAR__
HELD_POSE = __HELD_POSE__
HELD_BONE = __HELD_BONE__
FIRST_END = __FIRST_END__
SECOND_END = __SECOND_END__
BONE = "\u68d2"


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": True, "data": answer.get("data"), "error": ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None,
                "error": (held or {}).get("error") if isinstance(held, dict) else None,
                "text": str(exc)[:400]}


def state():
    return call("state")["data"] or {}


def framing():
    camera = ((call("properties")["data"] or {}).get("camera") or {})
    return {"source": camera.get("source"), "distance": camera.get("distance"),
            "look_at": camera.get("look_at"), "fov_degrees": camera.get("fov_degrees")}


def a_key(frame):
    return call("camera_key", frame=frame)["data"] or {}


def showed_pose(frame):
    call("set_frame", frame=frame)
    ui.refresh_widgets()
    call("beat", width=ui.viewport_canvas()[0], height=ui.viewport_canvas()[1])
    props = call("properties")["data"] or {}
    return {"translation": (props.get("pose") or {}).get("translation"),
            "camera": (props.get("camera") or {}).get("distance"),
            "candidate": who_holds_the_candidate()}


def where_the_hand_stands():
    return {"depth": state().get("undo_depth"), "identity": state().get("edit_identity")}


def who_holds_the_candidate():
    # gesture_bones 只列属于当前选中模型的那几条：候选是谁的，读的就是这一格。
    held = state()
    return {"bones": held.get("gesture_bones"), "poses": held.get("candidate_poses"),
            "model": held.get("model_identity")}


def two_models():
    # 两份同样的模型各写一条 0 -> 100 的骨键，于是一份候选落在哪一份上一眼就分得出来。
    call("new_project")
    call("add_model", path=MODEL)
    call("add_model", path=MODEL)
    call("motion_set_key", name=BONE, frame=PREV, translation=[0.0, 0.0, 0.0], model="#1")
    call("motion_set_key", name=BONE, frame=KEY, translation=[FIRST_END, 0.0, 0.0], model="#1")
    call("motion_set_key", name=BONE, frame=PREV, translation=[0.0, 0.0, 0.0], model="#2")
    call("motion_set_key", name=BONE, frame=KEY, translation=[SECOND_END, 0.0, 0.0], model="#2")
    call("camera_set_key", frame=PREV, look_at=[0.0, 10.0, 0.0], distance=NEAR, fov=30)
    call("camera_set_key", frame=KEY, look_at=[0.0, 10.0, 0.0], distance=FAR, fov=30,
         interpolation={"distance": KEY_CURVE})


def showed(frame):
    # 画面由钟的一拍画出来，而读数只在这个进程里：读之前让窗口走一拍。
    call("set_frame", frame=frame)
    ui.refresh_widgets()
    call("beat", width=ui.viewport_canvas()[0], height=ui.viewport_canvas()[1])
    return framing()


def hold(frame=KEY, curve=STRONG):
    return call("hold_camera_curve", phase="hold", frame=frame, interpolation={"distance": curve})


def drop():
    return call("hold_camera_curve", phase="drop", frame=KEY)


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
report["pose_hold_answer"] = call("edit_camera", component="camera_distance", value=HELD_POSE)
report["pose_held"] = showed(BETWEEN)
report["pose_curve_answer"] = hold()
report["pose_with_curve"] = showed(BETWEEN)
report["pose_curve_drop_answer"] = drop()
report["pose_after_drop"] = showed(BETWEEN)
# 这一格姿态候选由它自己的落键收走：下一段不再有它。
report["pose_keypose_answer"] = call("keypose", bone=None, frame=BETWEEN)

# 只有曲线候选在场时，keypose 的那一行不是姿态候选举起的一行，而它落的键就是画面上的取景。
a_scene()
report["keypose_before"] = showed(BETWEEN)
report["keypose_hold_answer"] = hold()
report["keypose_shown"] = showed(BETWEEN)
report["keypose_answer"] = call("keypose", bone=None, frame=BETWEEN)
report["keypose_key"] = a_key(BETWEEN)

# 相机候选曲线只移动外层帧：#1 上握着的那份骨姿态候选仍是 #1 的。
two_models()
call("select_row", row="model:0")
call("select_row", row="bone:2")
call("set_frame", frame=BETWEEN)
report["model_base"] = showed_pose(BETWEEN)
report["model_edit_answer"] = call("edit_pose", component="px", value=HELD_BONE)
report["model_held_on_one"] = showed_pose(BETWEEN)
call("select_row", row="model:1")
call("select_row", row="model:1/bone:2")
report["model_on_two_before"] = showed_pose(BETWEEN)
report["model_camera_answer"] = hold()
report["model_on_two_after"] = showed_pose(BETWEEN)
call("select_row", row="model:0")
call("select_row", row="bone:2")
report["model_back_on_one"] = showed_pose(BETWEEN)
report["model_camera_drop_answer"] = drop()
report["model_back_on_one_after_drop"] = showed_pose(BETWEEN)
say(report)
"""


def script_of():
    body = SCRIPT
    for token, value in (("__MODEL__", repr(MODEL)), ("__PREV__", str(PREV)), ("__KEY__", str(KEY)),
                         ("__BETWEEN__", str(BETWEEN)),
                         ("__OUTSIDE__", str(OUTSIDE)), ("__KEY_CURVE__", repr(KEY_CURVE)),
                         ("__STRONG__", repr(STRONG)), ("__NEAR__", repr(NEAR)), ("__FAR__", repr(FAR)),
                         ("__HELD_POSE__", repr(HELD_POSE)), ("__HELD_BONE__", repr(HELD_BONE)),
                         ("__FIRST_END__", repr(FIRST_END)), ("__SECOND_END__", repr(SECOND_END)),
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


def keypose_problems(reading):
    """只有曲线候选在场时，keypose 的相机行不是姿态候选举起的，而它落的键就是画面上的取景。"""
    problems = []
    if (reading.get("keypose_before") or {}).get("source") != "track":
        problems.append("这一段里还有姿态候选在场（source=%r）：这条判据的前提不成立"
                        % ((reading.get("keypose_before") or {}).get("source"),))
    rows = ((reading.get("keypose_answer") or {}).get("data") or {}).get("rows") or []
    camera_rows = [row for row in rows if row.get("kind") == "camera"]
    if len(camera_rows) != 1:
        problems.append("keypose 没有答复唯一一条相机行：%r" % (rows,))
        return problems
    if camera_rows[0].get("held") is not False:
        problems.append("只有曲线候选在场，keypose 的相机行却说自己被姿态候选举着：%r" % (camera_rows[0],))
    shown = (reading.get("keypose_shown") or {}).get("distance")
    key = reading.get("keypose_key") or {}
    if key.get("found") is not True:
        problems.append("第 %d 帧没有落下相机键：%r" % (BETWEEN, key))
        return problems
    if key.get("distance") != shown:
        problems.append("keypose 落的键写着 distance=%r，而画面上的取景是 %r" % (key.get("distance"), shown))
    problems.extend(answer_problems(reading, "keypose_hold_answer"))
    return problems


def candidate_identity_problems(reading):
    """相机曲线候选只移动外层的帧：#1 上握着的那份骨姿态候选仍是 #1 的，也不漏进 #2 的位姿。"""
    problems = []
    for name in ("model_base", "model_held_on_one", "model_on_two_before", "model_on_two_after",
                 "model_back_on_one", "model_back_on_one_after_drop"):
        if not reading.get(name):
            problems.append("%s 没有读数" % name)
    if problems:
        return problems
    base = reading["model_base"]
    held = reading["model_held_on_one"]
    if (base.get("candidate") or {}).get("bones") != []:
        problems.append("#1 上还没有举候选时读数已经有骨候选了：%r（这条判据的前提不成立）"
                        % ((base.get("candidate") or {}).get("bones"),))
    if (held.get("candidate") or {}).get("bones") != [BONE]:
        problems.append("#1 上举着的姿态候选没有被读数看见：%r" % ((held.get("candidate") or {}).get("bones"),))
    if held.get("translation") != [HELD_BONE, 0.0, 0.0]:
        problems.append("#1 上举着 px=%r 的姿态候选，位姿却读作 %r" % (HELD_BONE, held.get("translation")))
    on_two_before = reading["model_on_two_before"]
    if (on_two_before.get("candidate") or {}).get("bones") != []:
        problems.append("选到 #2 之后 #1 的骨姿态候选仍然算在 #2 头上：%r（这条判据的前提不成立）"
                        % ((on_two_before.get("candidate") or {}).get("bones"),))
    on_two = reading["model_on_two_after"]
    if (on_two.get("candidate") or {}).get("model") != "#2":
        problems.append("相机候选曲线举着时选中的模型读作 %r，而不是 #2" % ((on_two.get("candidate") or {}).get("model"),))
    if (on_two.get("candidate") or {}).get("bones") != []:
        problems.append("#1 的骨姿态候选在相机候选曲线举着时被算成了 #2 的：%r"
                        % ((on_two.get("candidate") or {}).get("bones"),))
    if on_two.get("translation") != [SECOND_END / 2.0, 0.0, 0.0]:
        problems.append("#2 的位姿被 #1 的骨姿态候选改了：%r，而 #2 自己的键上读的是 %r"
                        % (on_two.get("translation"), [SECOND_END / 2.0, 0.0, 0.0]))
    if on_two.get("camera") != (reading.get("held") or {}).get("distance"):
        problems.append("#2 选中时相机候选曲线没有生效：取景是 %r，而在第 %d 帧举着同一条候选时读到的是 %r"
                        % (on_two.get("camera"), BETWEEN, (reading.get("held") or {}).get("distance")))
    back = reading["model_back_on_one"]
    if (back.get("candidate") or {}).get("bones") != [BONE]:
        problems.append("选回 #1 之后那份骨姿态候选不在了：%r" % ((back.get("candidate") or {}).get("bones"),))
    if back.get("translation") != [HELD_BONE, 0.0, 0.0]:
        problems.append("选回 #1 之后位姿是 %r，而不是候选举着的 %r"
                        % (back.get("translation"), [HELD_BONE, 0.0, 0.0]))
    after = reading["model_back_on_one_after_drop"]
    if (after.get("candidate") or {}).get("bones") != [BONE]:
        problems.append("drop 相机候选曲线顺手丢掉了骨姿态候选：%r" % ((after.get("candidate") or {}).get("bones"),))
    if after.get("translation") != [HELD_BONE, 0.0, 0.0]:
        problems.append("drop 相机候选曲线之后 #1 的位姿是 %r，而不是候选举着的 %r"
                        % (after.get("translation"), [HELD_BONE, 0.0, 0.0]))
    for name in ("model_edit_answer", "model_camera_answer", "model_camera_drop_answer"):
        problems.extend(answer_problems(reading, name))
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

    def test_keypose_does_not_call_the_curve_a_held_framing(self):
        problems = keypose_problems(self.door)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[C121] keypose: rows=%r key=%r"
              % (((self.door.get("keypose_answer") or {}).get("data") or {}).get("rows"),
                 (self.door.get("keypose_key") or {}).get("distance")))

    def test_the_candidate_writes_no_edit_data_and_no_undo_step(self):
        problems = undo_problems(self.door)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[C121] undo: before=%r held=%r dropped=%r"
              % (self.door.get("state_before"), self.door.get("state_held"), self.door.get("state_dropped")))

    def test_the_camera_curve_leaves_the_outer_candidates_model_alone(self):
        problems = candidate_identity_problems(self.door)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[C121] candidate identity: held_on_one=%r on_two=%r back_on_one=%r"
              % (self.door.get("model_held_on_one"), self.door.get("model_on_two_after"),
                 self.door.get("model_back_on_one")))


class TheDoctoredReadingsGoRedTest(unittest.TestCase):
    """反证只改判据这一侧的读数。"""

    def doctored(self):
        return json.loads(json.dumps(the_arm()))

    def test_a_preview_that_did_not_move_the_framing_is_red(self):
        door = self.doctored()
        door["held"] = dict(door["before"])
        problems = framing_problems(door, "held", "dropped")
        self.assertTrue(problems, "hold 之后取景没变的读数被接受了")
        print("[C121] counter-proof (a preview that moved nothing): %s" % problems[0][:200])

    def test_a_preview_that_moved_the_key_is_red(self):
        door = self.doctored()
        door["key_held"] = {"distance": STRONG}
        problems = framing_problems(door, "held", "dropped")
        self.assertTrue(problems, "候选把相机键自己的曲线改了的读数被接受了")
        print("[C121] counter-proof (a key that moved under the candidate): %s" % problems[0][:200])

    def test_a_drop_that_kept_the_preview_is_red(self):
        door = self.doctored()
        door["dropped"] = dict(door["held"])
        problems = framing_problems(door, "held", "dropped")
        self.assertTrue(problems, "drop 之后取景停在候选上的读数被接受了")
        print("[C121] counter-proof (a drop that kept the preview): %s" % problems[0][:200])

    def test_a_preview_reaching_outside_its_section_is_red(self):
        door = self.doctored()
        door["outside_held"] = {"source": "track", "distance": -1.0, "look_at": [0.0, 10.0, 0.0],
                                "fov_degrees": 30.0}
        problems = outside_problems(door)
        self.assertTrue(problems, "候选改到段外那一帧的读数被接受了")
        print("[C121] counter-proof (a preview outside its section): %s" % problems[0][:200])

    def test_a_curve_that_covers_the_held_framing_is_red(self):
        door = self.doctored()
        door["pose_with_curve"] = dict(door["pose_held"])
        door["pose_with_curve"]["distance"] = LINEAR_MIDDLE
        problems = pose_candidate_problems(door)
        self.assertTrue(problems, "曲线候选盖掉姿态候选的读数被接受了")
        print("[C121] counter-proof (a curve over a held framing): %s" % problems[0][:200])

    def test_a_keypose_that_calls_the_curve_a_held_framing_is_red(self):
        door = self.doctored()
        door["keypose_answer"]["data"]["rows"][0]["held"] = True
        problems = keypose_problems(door)
        self.assertTrue(problems, "keypose 把曲线候选说成姿态候选的读数被接受了")
        print("[C121] counter-proof (a keypose that calls the curve held): %s" % problems[0][:200])

    def test_an_undo_step_under_the_candidate_is_red(self):
        door = self.doctored()
        door["state_held"] = {"depth": (door["state_before"].get("depth") or 0) + 1,
                              "identity": door["state_before"].get("identity")}
        problems = undo_problems(door)
        self.assertTrue(problems, "候选压了一格撤销的读数被接受了")
        print("[C121] counter-proof (an undo step under the candidate): %s" % problems[0][:200])

    def test_a_bone_candidate_rehomed_onto_another_model_is_red(self):
        door = self.doctored()
        door["model_on_two_after"]["candidate"]["bones"] = [BONE]
        door["model_on_two_after"]["candidate"]["poses"] = 1
        problems = candidate_identity_problems(door)
        self.assertTrue(problems, "#1 的骨姿态候选被改写成了 #2 的读数被接受了")
        print("[C121] counter-proof (a bone candidate rehomed onto another model): %s" % problems[0][:200])

    def test_a_bone_candidate_lost_from_its_own_model_is_red(self):
        door = self.doctored()
        door["model_back_on_one"]["candidate"]["bones"] = []
        door["model_back_on_one"]["candidate"]["poses"] = 0
        problems = candidate_identity_problems(door)
        self.assertTrue(problems, "选回 #1 之后骨姿态候选不见了的读数被接受了")
        print("[C121] counter-proof (a bone candidate lost from its own model): %s" % problems[0][:200])

    def test_a_bone_candidate_that_moved_another_models_pose_is_red(self):
        door = self.doctored()
        door["model_on_two_after"]["translation"] = [HELD_BONE, 0.0, 0.0]
        problems = candidate_identity_problems(door)
        self.assertTrue(problems, "#1 的骨姿态候选漏进 #2 位姿的读数被接受了")
        print("[C121] counter-proof (a bone candidate that moved another model's pose): %s" % problems[0][:200])


if __name__ == "__main__":
    unittest.main(verbosity=2)
