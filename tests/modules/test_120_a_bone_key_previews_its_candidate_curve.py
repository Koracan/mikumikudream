#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块只起一扇窗口（离屏平台）：候选曲线由窗口层的内部算子放进视图，位姿读数也只在这个进程里。
"""票 02：骨键的候选曲线。一条骨键的曲线先进视图当草稿，段内的位姿跟着它变，而键自己的四个数不动。"""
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

TMP = tmp_root.tmp_dir("t120-a-bone-key-previews-its-candidate-curve")
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
BONE = "棒"
OTHER_BONE = "支点"
PREV = 0
KEY = 100
BETWEEN = 50
OUTSIDE = 150
KEY_CURVE = [20, 20, 107, 107]
#: A curve the evaluator carries: 0..127 is the whole range VMD quantises a control point to.
STRONG = [105, 5, 110, 0]
ROD_END = 10.0
OTHER_END = 6.0
SECOND_END = 100.0
MARK = "[C120] "

SCRIPT = """
import json

import mmdm
from mmdm import ui

MODEL = __MODEL__
BONE = __BONE__
OTHER_BONE = __OTHER_BONE__
PREV = __PREV__
KEY = __KEY__
BETWEEN = __BETWEEN__
OUTSIDE = __OUTSIDE__
KEY_CURVE = __KEY_CURVE__
STRONG = __STRONG__
ROD_END = __ROD_END__
OTHER_END = __OTHER_END__
SECOND_END = __SECOND_END__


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


def properties():
    return call("properties")["data"] or {}


def a_key(bone, frame):
    return call("motion_key", name=bone, frame=frame)["data"] or {}


def translation():
    return ((properties().get("pose") or {}).get("translation") or [])


def where_the_hand_stands():
    return {"depth": state().get("undo_depth"), "identity": state().get("edit_identity")}


def showed(frame):
    # 画面由钟的一拍画出来，而读数只在这个进程里：读之前让窗口走一拍。
    call("set_frame", frame=frame)
    ui.refresh_widgets()
    call("beat", width=ui.viewport_canvas()[0], height=ui.viewport_canvas()[1])
    return translation()


def hold(frame=KEY, curve=STRONG, model=None):
    params = {"phase": "hold", "frame": frame, "bone": BONE, "interpolation": {"translation_x": curve}}
    if model is not None:
        params["model"] = model
    return call("hold_bone_curve", **params)


def drop():
    return call("hold_bone_curve", phase="drop", frame=KEY, bone=BONE)


def a_key_on(bone, frame, end, model=None):
    params = {"name": bone, "frame": frame, "translation": [end, 0.0, 0.0]}
    if model is not None:
        params["model"] = model
    return params


def a_scene():
    call("new_project")
    call("add_model", path=MODEL)
    call("select_row", row="model:0")
    call("motion_set_key", **a_key_on(BONE, PREV, 0.0))
    call("motion_set_key", **dict(a_key_on(BONE, KEY, ROD_END), interpolation={"translation_x": KEY_CURVE}))
    call("motion_set_key", **a_key_on(OTHER_BONE, PREV, 0.0))
    call("motion_set_key", **dict(a_key_on(OTHER_BONE, KEY, OTHER_END), interpolation={"translation_x": KEY_CURVE}))
    call("select_row", row="bone:2")


def say(report):
    print(__MARK__ + json.dumps(report, sort_keys=True))


report = {}
a_scene()
report["before"] = showed(BETWEEN)
report["key_before"] = a_key(BONE, KEY).get("interpolation")
# 造场景那几次写要先把它们自己那一格落下来，之后的两格才只可能是候选的。
report["setup_checkpoint"] = call("push_checkpoint", label="setup")
report["state_before"] = where_the_hand_stands()

report["held_answer"] = hold()
report["held"] = showed(BETWEEN)
report["key_held"] = a_key(BONE, KEY).get("interpolation")
report["undo_after_hold_answer"] = call("push_checkpoint", label="held")
report["state_held"] = where_the_hand_stands()

report["dropped_answer"] = drop()
report["dropped"] = showed(BETWEEN)
report["undo_after_drop_answer"] = call("push_checkpoint", label="dropped")
report["state_dropped"] = where_the_hand_stands()

report["outside_before"] = showed(OUTSIDE)
report["outside_hold_answer"] = hold()
report["outside_held"] = showed(OUTSIDE)
report["outside_drop_answer"] = drop()
report["outside_dropped"] = showed(OUTSIDE)
report["key_outside"] = a_key(BONE, KEY).get("interpolation")

report["other_frame_hold_answer"] = hold(frame=PREV)
report["other_frame"] = showed(BETWEEN)
drop()

call("select_row", row="bone:1")
report["other_bone_before"] = showed(BETWEEN)
call("select_row", row="bone:2")
report["other_bone_hold_answer"] = hold()
call("select_row", row="bone:1")
report["other_bone"] = showed(BETWEEN)
call("select_row", row="bone:2")
drop()

call("add_model", path=MODEL)
call("motion_set_key", **a_key_on(BONE, PREV, 0.0, model="#2"))
call("motion_set_key", **dict(a_key_on(BONE, KEY, SECOND_END, model="#2"),
                              interpolation={"translation_x": KEY_CURVE}))
call("select_row", row="model:1")
call("select_row", row="model:1/bone:2")
report["other_model_before"] = showed(BETWEEN)
report["other_model_hold_answer"] = hold(model="#1")
report["other_model_held"] = showed(BETWEEN)
report["other_model_drop_answer"] = drop()
report["other_model_dropped"] = showed(BETWEEN)
say(report)
"""


def script_of():
    body = SCRIPT
    for token, value in (("__MODEL__", repr(MODEL)), ("__BONE__", repr(BONE)),
                         ("__OTHER_BONE__", repr(OTHER_BONE)), ("__PREV__", str(PREV)),
                         ("__KEY__", str(KEY)), ("__BETWEEN__", str(BETWEEN)),
                         ("__OUTSIDE__", str(OUTSIDE)), ("__KEY_CURVE__", repr(KEY_CURVE)),
                         ("__STRONG__", repr(STRONG)), ("__ROD_END__", repr(ROD_END)),
                         ("__OTHER_END__", repr(OTHER_END)), ("__SECOND_END__", repr(SECOND_END)),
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
    window = Port(label="c120-window")
    if window.port is None:
        raise AssertionError("the window opened no control port at all: %s"
                             % fold("\n".join(window.lines[-20:])))
    try:
        block = ran(window, script_of(), "the candidate curve arm")
        block["lines"] = list(window.lines)
    finally:
        window.close()
    _ARMS["run"] = block
    return block


_ARMS = {}


def answer_problems(reading, name):
    problems = []
    answer = reading.get(name) or {}
    if answer.get("ok") is not True:
        problems.append("%s 被拒绝了：%r" % (name, fold(str(answer)))
                        )
    return problems


def preview_problems(reading):
    """段内那一位姿真的跟着候选走，而键自己的四个数一个都没动。"""
    problems = []
    before = reading.get("before") or []
    held = reading.get("held") or []
    if not before or not held:
        problems.append("候选前后的位姿读数不完整：before=%r held=%r" % (before, held))
        return problems
    if held == before:
        problems.append("第 %d 帧的位姿在 hold 一条强非线性曲线之后没有变：前后都是 %r" % (BETWEEN, before))
    if reading.get("key_before") != reading.get("key_held"):
        problems.append("hold 期间键自己的四个数变了：%r -> %r"
                        % (reading.get("key_before"), reading.get("key_held")))
    if (reading.get("key_held") or {}).get("translation_x") != KEY_CURVE:
        problems.append("键的 translation_x 不再是它原来那四个数：%r"
                        % ((reading.get("key_held") or {}).get("translation_x"),))
    problems.extend(answer_problems(reading, "held_answer"))
    return problems


def drop_problems(reading):
    """drop 之后位姿回到 hold 之前的那一份数。"""
    problems = []
    before = reading.get("before") or []
    dropped = reading.get("dropped") or []
    if not before or not dropped:
        problems.append("drop 前后的位姿读数不完整：before=%r dropped=%r" % (before, dropped))
        return problems
    if dropped != before:
        problems.append("drop 之后第 %d 帧的位姿是 %r，而不是 hold 之前的 %r" % (BETWEEN, dropped, before))
    problems.extend(answer_problems(reading, "dropped_answer"))
    return problems


def outside_problems(reading):
    """段外那一帧不受候选影响：它在候选前后读的是同一份数。"""
    problems = []
    outside = reading.get("outside_before") or []
    if not outside:
        problems.append("段外那一帧没有位姿读数")
        return problems
    if reading.get("outside_held") != outside:
        problems.append("第 %d 帧在候选的段外，hold 之后位姿却从 %r 变成了 %r"
                        % (OUTSIDE, outside, reading.get("outside_held")))
    if reading.get("outside_dropped") != outside:
        problems.append("第 %d 帧在候选的段外，drop 之后位姿是 %r 而不是 %r"
                        % (OUTSIDE, reading.get("outside_dropped"), outside))
    if outside == (reading.get("before") or []):
        problems.append("段外的第 %d 帧与段内的第 %d 帧读出同一份位姿 %r：这条判据的前提不成立"
                        % (OUTSIDE, BETWEEN, outside))
    if reading.get("key_outside") != reading.get("key_before"):
        problems.append("段外这一臂里键自己的四个数动了：%r -> %r"
                        % (reading.get("key_before"), reading.get("key_outside")))
    return problems


def scope_problems(reading):
    """候选只对指定的模型、指定的骨、指定的键帧生效。"""
    problems = []
    if reading.get("other_frame_hold_answer", {}).get("ok") is not True:
        problems.append("把候选放在第 %d 帧上被拒绝了：%r" % (PREV, fold(str(reading.get("other_frame_hold_answer")))))
    if reading.get("other_frame") != reading.get("before"):
        problems.append("候选说的是第 %d 帧那条键，第 %d 帧的位姿却从 %r 变成了 %r"
                        % (PREV, BETWEEN, reading.get("before"), reading.get("other_frame")))
    if reading.get("other_bone_hold_answer", {}).get("ok") is not True:
        problems.append("hold 被拒绝了：%r" % (fold(str(reading.get("other_bone_hold_answer"))),))
    if reading.get("other_bone_before") != [OTHER_END / 2.0, 0.0, 0.0]:
        problems.append("别的骨（%s）在第 %d 帧的位姿是 %r，而不是它自己那一段的 %r"
                        % (OTHER_BONE, BETWEEN, reading.get("other_bone_before"), [OTHER_END / 2.0, 0.0, 0.0]))
    if reading.get("other_bone") != reading.get("other_bone_before"):
        problems.append("别的骨（%s）的位姿在候选期间从 %r 变成了 %r"
                        % (OTHER_BONE, reading.get("other_bone_before"), reading.get("other_bone")))
    if reading.get("other_model_hold_answer", {}).get("ok") is not True:
        problems.append("对 #1 的 hold 被拒绝了：%r" % (fold(str(reading.get("other_model_hold_answer"))),))
    if reading.get("other_model_before") != [SECOND_END / 2.0, 0.0, 0.0]:
        problems.append("#2 那一份模型在第 %d 帧的位姿是 %r，而不是它自己键上的 %r"
                        % (BETWEEN, reading.get("other_model_before"), [SECOND_END / 2.0, 0.0, 0.0]))
    if reading.get("other_model_held") != reading.get("other_model_before"):
        problems.append("#1 的候选动了 #2 的位姿：%r -> %r"
                        % (reading.get("other_model_before"), reading.get("other_model_held")))
    return problems


def undo_problems(reading):
    """候选只写视图：编辑数据的身份与撤销的深度都不动。"""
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


class ABoneKeyPreviewsItsCandidateCurveTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.door = the_arm()

    def test_the_preview_moves_the_pose_and_not_the_key(self):
        problems = preview_problems(self.door)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[C120] preview: before=%r held=%r key=%r"
              % (self.door.get("before"), self.door.get("held"),
                 (self.door.get("key_held") or {}).get("translation_x")))

    def test_dropping_returns_the_pose(self):
        problems = drop_problems(self.door)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[C120] dropped: %r" % (self.door.get("dropped"),))

    def test_outside_the_section_nothing_moves(self):
        problems = outside_problems(self.door)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[C120] outside: before=%r held=%r"
              % (self.door.get("outside_before"), self.door.get("outside_held")))

    def test_only_the_named_model_bone_and_key_frame_read_it(self):
        problems = scope_problems(self.door)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[C120] scope: other_frame=%r other_bone=%r other_model=%r"
              % (self.door.get("other_frame"), self.door.get("other_bone"), self.door.get("other_model_held")))

    def test_the_candidate_writes_no_edit_data_and_no_undo_step(self):
        problems = undo_problems(self.door)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[C120] undo: before=%r held=%r dropped=%r"
              % (self.door.get("state_before"), self.door.get("state_held"), self.door.get("state_dropped")))


class TheDoctoredReadingsGoRedTest(unittest.TestCase):
    """反证只改判据这一侧的读数。"""

    def doctored(self):
        return json.loads(json.dumps(the_arm()))

    def test_a_preview_that_did_not_move_the_pose_is_red(self):
        door = self.doctored()
        door["held"] = list(door["before"])
        problems = preview_problems(door)
        self.assertTrue(problems, "hold 之后位姿没变的读数被接受了")
        print("[C120] counter-proof (a preview that moved nothing): %s" % problems[0][:200])

    def test_a_preview_that_moved_the_key_is_red(self):
        door = self.doctored()
        door["key_held"] = {"translation_x": STRONG}
        problems = preview_problems(door)
        self.assertTrue(problems, "候选把键自己的四个数改了的读数被接受了")
        print("[C120] counter-proof (a key that moved under the candidate): %s" % problems[0][:200])

    def test_a_drop_that_kept_the_preview_is_red(self):
        door = self.doctored()
        door["dropped"] = list(door["held"])
        problems = drop_problems(door)
        self.assertTrue(problems, "drop 之后位姿停在候选上的读数被接受了")
        print("[C120] counter-proof (a drop that kept the preview): %s" % problems[0][:200])

    def test_a_preview_reaching_outside_its_section_is_red(self):
        door = self.doctored()
        door["outside_held"] = [1.0, 0.0, 0.0]
        problems = outside_problems(door)
        self.assertTrue(problems, "候选改到段外那一帧的读数被接受了")
        print("[C120] counter-proof (a preview outside its section): %s" % problems[0][:200])

    def test_a_preview_reaching_another_bone_is_red(self):
        door = self.doctored()
        door["other_bone"] = [4.0, 0.0, 0.0]
        problems = scope_problems(door)
        self.assertTrue(problems, "候选改到别的骨上的读数被接受了")
        print("[C120] counter-proof (a preview on another bone): %s" % problems[0][:200])

    def test_an_undo_step_under_the_candidate_is_red(self):
        door = self.doctored()
        door["state_held"] = {"depth": (door["state_before"].get("depth") or 0) + 1,
                              "identity": door["state_before"].get("identity")}
        problems = undo_problems(door)
        self.assertTrue(problems, "候选压了一格撤销的读数被接受了")
        print("[C120] counter-proof (an undo step under the candidate): %s" % problems[0][:200])


if __name__ == "__main__":
    unittest.main(verbosity=2)
