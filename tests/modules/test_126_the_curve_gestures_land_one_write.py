#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块只起一扇窗口（离屏平台）：Linear、Copy/Paste、All 与步进箭头都是那扇窗口面板里的手。
"""票 07：曲线编辑的其余手势。

Linear 把当前通道写成 MMD 的线性曲线；Copy/Paste 在两条键之间搬四个数；All 一次写这条键的全部通道；步进箭头每按一次
改一个数并落一次键。四个手势都只产生一次键写、一格撤销，都不留下挂着的候选。
"""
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

TMP = tmp_root.tmp_dir("t126-the-curve-gestures-land-one-write")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
BONE = "\u652f\u70b9"
BONE_ROW = "bone:1"
CAMERA_ROW = "camera:0"
PREV = 0
KEY = 40
BETWEEN = 20
CAMERA_PREV = 0
CAMERA_KEY = 100
CAMERA_BETWEEN = 50
CAMERA_NEAR = -10.0
CAMERA_FAR = -30.0
BENT = "translation_y"
LINEAR = [20, 20, 107, 107]
TWO_BENT = {BENT: [35, 15, 100, 100], "translation_x": [30, 12, 100, 100]}
MARK = "[T126] "

SCRIPT = """
import json

import mmdm

MODEL = __MODEL__
MOTION = __MOTION__
BONE = __BONE__
BONE_ROW = __BONE_ROW__
CAMERA_ROW = __CAMERA_ROW__
PREV = __PREV__
KEY = __KEY__
BETWEEN = __BETWEEN__
CAMERA_PREV = __CAMERA_PREV__
CAMERA_KEY = __CAMERA_KEY__
CAMERA_BETWEEN = __CAMERA_BETWEEN__
CAMERA_NEAR = __CAMERA_NEAR__
CAMERA_FAR = __CAMERA_FAR__
BENT = __BENT__


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": True, "data": answer.get("data"), "error": ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None,
                "error": (held or {}).get("error") if isinstance(held, dict) else None,
                "text": str(exc)[:400]}


def checkpoint(label):
    return call("push_checkpoint", label=label)


def widgets():
    call("refresh_widgets")
    return call("widgets")["data"] or {}


def curve():
    return (widgets().get("curve") or {})


def state():
    return call("state")["data"] or {}


def a_shot(extra):
    out = {"curve": curve(), "bone": call("motion_key", name=BONE, frame=KEY)["data"] or {},
           "bone_at_prev": call("motion_key", name=BONE, frame=PREV)["data"] or {},
           "camera": call("camera_key", frame=CAMERA_KEY)["data"] or {},
           "depth": state().get("undo_depth"), "cursor": state().get("undo_cursor"),
           "identity": state().get("edit_identity")}
    out.update(extra)
    return out


def a_channel(shot, name):
    for channel in (shot.get("curve") or {}).get("curves") or []:
        if channel.get("name") == name:
            return channel
    return {}


def a_cell(shot, component):
    for cell in (shot.get("curve") or {}).get("cells") or []:
        if cell.get("component") == component:
            return cell
    return {}


def a_box(shot, name):
    return (shot.get("curve") or {}).get(name) or {}


def numbers(channel):
    return [channel.get("x1"), channel.get("y1"), channel.get("x2"), channel.get("y2")]


def a_click(box):
    x = box.get("x", 0) + box.get("width", 0) / 2.0
    y = box.get("y", 0) + box.get("height", 0) / 2.0
    call("window_pointer", at="%.3f,%.3f" % (x, y), phase="move")
    call("window_pointer", at="%.3f,%.3f" % (x, y), phase="press", button="left")
    call("window_pointer", at="%.3f,%.3f" % (x, y), phase="release", button="left")
    return {"x": x, "y": y}


def channel_box(name):
    return a_channel({"curve": curve()}, name)


def button_box(name):
    return a_box({"curve": curve()}, name)


def cell_box(component):
    return a_cell({"curve": curve()}, component).get("step_right") or {}


report = {}

# ---- 一段带 VMD 插值块的骨键 0 -> 40，段落站在这条键的 Y 平移上 -------------------------------------
call("new_project")
call("add_model", path=MODEL)
call("select_row", row="model:0")
call("set_frame", frame=0)
call("open_motion", path=MOTION)
call("select_row", row=BONE_ROW)
report["bone_select"] = call("select_key", row=BONE_ROW, frame=KEY)
call("set_frame", frame=BETWEEN)
report["channel_click"] = a_click(channel_box(BENT))
report["channel"] = (curve().get("active"))

# ---- Linear：一次写出 (20,20,107,107)；已经线性时再按一次答复 no_op，不产生第二格 ---------------------
report["linear_setup"] = checkpoint("before the linear curve")
report["linear_before"] = a_shot({})
report["linear_click"] = a_click(button_box("linear_button"))
report["linear_once"] = a_shot({"checkpoint": checkpoint("the linear curve")})
report["linear_again_click"] = a_click(button_box("linear_button"))
report["linear_again"] = a_shot({"checkpoint": checkpoint("linear again")})
report["linear_undo"] = call("undo")
report["linear_undone"] = a_shot({})

# ---- Copy / Paste：一条键抄走四个数，另一条键收到一样的四个数；一格撤销 -------------------------------
report["copy_setup"] = checkpoint("before the copy")
report["copy_before"] = a_shot({})
report["copy_click"] = a_click(button_box("copy_button"))
report["copy_after"] = a_shot({})
report["paste_select"] = call("select_key", row=BONE_ROW, frame=PREV)
report["paste_before"] = a_shot({})
report["paste_click"] = a_click(button_box("paste_button"))
report["paste_after"] = a_shot({"checkpoint": checkpoint("the paste")})
report["paste_undo"] = call("undo")
report["paste_undone"] = a_shot({})

# ---- 步进箭头：每按一次只改一个数，并且直接落一次键，候选不挂着 -------------------------------------
report["step_select"] = call("select_key", row=BONE_ROW, frame=KEY)
report["step_setup"] = checkpoint("before the steps")
report["step_before"] = a_shot({})
report["step_x1_click"] = a_click(cell_box("curve_x1"))
report["step_x1"] = a_shot({"checkpoint": checkpoint("one notch on x1")})
report["step_y2_click"] = a_click(cell_box("curve_y2"))
report["step_y2"] = a_shot({"checkpoint": checkpoint("one notch on y2")})
report["step_undo"] = call("undo")
report["step_undone"] = a_shot({})

# ---- All：勾着时一次写这条键的全部通道（相机那条六条），仍是一格撤销 ---------------------------------
call("camera_set_key", frame=CAMERA_PREV, look_at=[0.0, 10.0, 0.0], distance=CAMERA_NEAR, fov=30)
call("camera_set_key", frame=CAMERA_KEY, look_at=[0.0, 10.0, 0.0], distance=CAMERA_FAR, fov=30,
     interpolation={"distance": [50, 120, 107, 127], "look_at_x": [30, 12, 100, 100]})
call("select_row", row=CAMERA_ROW)
report["camera_select"] = call("select_key", row=CAMERA_ROW, frame=CAMERA_KEY)
call("set_frame", frame=CAMERA_BETWEEN)
report["camera_channel_click"] = a_click(channel_box("distance"))
report["all_setup"] = checkpoint("before All")
report["all_before"] = a_shot({})
report["all_click"] = a_click(button_box("switch"))
report["all_on"] = a_shot({})
report["all_linear_click"] = a_click(button_box("linear_button"))
report["all_after"] = a_shot({"checkpoint": checkpoint("all six channels")})
report["all_undo"] = call("undo")
report["all_undone"] = a_shot({})

# ---- 表：这一版窗口注册的名字 ---------------------------------------------------------------
report["table"] = call("capability_table")["data"] or {}

print(__MARK__ + json.dumps(report, sort_keys=True, ensure_ascii=False))
"""


def script_of():
    body = SCRIPT
    for token, value in (("__MODEL__", repr(MODEL)), ("__MOTION__", repr(MOTION)),
                         ("__BONE__", repr(BONE)), ("__BONE_ROW__", repr(BONE_ROW)),
                         ("__CAMERA_ROW__", repr(CAMERA_ROW)), ("__PREV__", str(PREV)),
                         ("__KEY__", str(KEY)), ("__BETWEEN__", str(BETWEEN)),
                         ("__CAMERA_PREV__", str(CAMERA_PREV)), ("__CAMERA_KEY__", str(CAMERA_KEY)),
                         ("__CAMERA_BETWEEN__", str(CAMERA_BETWEEN)),
                         ("__CAMERA_NEAR__", repr(CAMERA_NEAR)), ("__CAMERA_FAR__", repr(CAMERA_FAR)),
                         ("__BENT__", repr(BENT)), ("__MARK__", repr(MARK))):
        body = body.replace(token, value)
    return body


def fold(value, limit=900):
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def the_reading():
    if "run" in _READING:
        return _READING["run"]
    os.makedirs(TMP, exist_ok=True)
    window = Port(label="t126-window")
    if window.port is None:
        raise AssertionError("the window opened no control port at all: %s" % fold("\n".join(window.lines[-20:])))
    try:
        answer = run_code(window.port, script_of())
        if answer.get("status") != "ok":
            raise AssertionError("the gesture script did not run: %s" % fold(json.dumps(answer)))
        block = None
        for line in (answer.get("stdout") or "").splitlines():
            if line.startswith(MARK):
                block = json.loads(line[len(MARK):])
        if block is None:
            raise AssertionError("the gesture script printed no reading line: %s" % fold(json.dumps(answer)))
    finally:
        window.close()
    _READING["run"] = block
    return block


_READING = {}


def element(shot):
    return (shot or {}).get("curve") or {}


def draft(shot):
    return element(shot).get("draft") or ""


def a_checkpoint(shot):
    return (shot or {}).get("checkpoint") or {}


def appended(shot):
    return (a_checkpoint(shot).get("data") or {}).get("checkpoint")


def interpolation(shot, prev=False):
    """The whole channel map a bone key reads; the second bone key of this scene is the one before it."""
    key = (shot or {}).get("bone_at_prev" if prev else "bone") or {}
    return (key.get("interpolation") or {})


def camera_interpolation(shot):
    return ((shot or {}).get("camera") or {}).get("interpolation") or {}


def channels_of(shot):
    return [channel.get("name") for channel in element(shot).get("curves") or []]


def linear_problems(reading):
    """Linear 写的是 MMD 的线性曲线，一次一格；已经线性时再按一次不产生第二格。"""
    problems = []
    before = reading.get("linear_before") or {}
    once = reading.get("linear_once") or {}
    again = reading.get("linear_again") or {}
    undone = reading.get("linear_undone") or {}
    if not before or not once or not again:
        return ["Linear 的读数不完整"]
    if interpolation(before) == LINEAR:
        problems.append("这一条键的 %s 本来就是线性曲线，这一臂的前提不成立：%r" % (BENT, interpolation(before)))
    if interpolation(once).get(BENT) != LINEAR:
        problems.append("按了 Linear 之后 %s 是 %r，而不是 %r"
                        % (BENT, interpolation(once).get(BENT), LINEAR))
    if appended(once) is not True:
        problems.append("Linear 没有落下那一格撤销：%r" % (a_checkpoint(once),))
    if once.get("cursor") != (before.get("cursor") or 0) + 1:
        problems.append("Linear 落了 %r 格撤销，而不是一格" % ((once.get("cursor") or 0) - (before.get("cursor") or 0),))
    if draft(once):
        problems.append("Linear 之后候选还挂着：%r" % (draft(once),))
    if appended(again) is not False:
        problems.append("已经是线性的时候再按一次，又落了一格：%r" % (a_checkpoint(again),))
    if again.get("cursor") != once.get("cursor"):
        problems.append("已经是线性的时候再按一次，手在撤销栈上换了格子：%r -> %r"
                        % (once.get("cursor"), again.get("cursor")))
    if interpolation(again).get(BENT) != LINEAR:
        problems.append("再按一次之后 %s 是 %r" % (BENT, interpolation(again).get(BENT)))
    if interpolation(undone).get(BENT) != interpolation(before).get(BENT):
        problems.append("撤销一次之后 %s 是 %r，而不是按之前那一份 %r"
                        % (BENT, interpolation(undone).get(BENT), interpolation(before).get(BENT)))
    return problems


def copy_paste_problems(reading):
    """Copy 存四个数，Paste 把它们写到另一条键的同一个通道上，读回一致，一格撤销。"""
    problems = []
    copied = reading.get("copy_before") or {}
    after_copy = reading.get("copy_after") or {}
    target = reading.get("paste_before") or {}
    pasted = reading.get("paste_after") or {}
    undone = reading.get("paste_undone") or {}
    if not copied or not target or not pasted:
        return ["Copy/Paste 的读数不完整"]
    if interpolation(after_copy) != interpolation(copied):
        problems.append("Copy 自己写了键：%r -> %r" % (interpolation(copied), interpolation(after_copy)))
    wanted = interpolation(copied).get(BENT)
    if interpolation(target, prev=True).get(BENT) == wanted:
        problems.append("另一条键的 %s 本来就是 %r，这一臂分不出 Paste 有没有写：%r"
                        % (BENT, wanted, interpolation(target, prev=True).get(BENT)))
    if interpolation(pasted, prev=True).get(BENT) != wanted:
        problems.append("Paste 之后键上的 %s 是 %r，而不是抄来的 %r"
                        % (BENT, interpolation(pasted, prev=True).get(BENT), wanted))
    untouched = {name: four for name, four in interpolation(target, prev=True).items() if name != BENT}
    kept = {name: four for name, four in interpolation(pasted, prev=True).items() if name != BENT}
    if kept != untouched:
        problems.append("Paste 只该写当前通道，别的通道却变了：%r -> %r" % (untouched, kept))
    if appended(pasted) is not True:
        problems.append("Paste 没有落下那一格撤销：%r" % (a_checkpoint(pasted),))
    if pasted.get("cursor") != (target.get("cursor") or 0) + 1:
        problems.append("Paste 落了 %r 格撤销，而不是一格" % ((pasted.get("cursor") or 0) - (target.get("cursor") or 0),))
    if draft(pasted):
        problems.append("Paste 之后候选还挂着：%r" % (draft(pasted),))
    if interpolation(undone, prev=True) != interpolation(target, prev=True):
        problems.append("撤销一次之后那条键是 %r，而不是粘贴之前那一份 %r"
                        % (interpolation(undone, prev=True), interpolation(target, prev=True)))
    return problems


def step_problems(reading):
    """步进箭头每按一次只改一个数，并且直接落一次键；候选从头到尾不挂着。"""
    problems = []
    before = reading.get("step_before") or {}
    one = reading.get("step_x1") or {}
    two = reading.get("step_y2") or {}
    undone = reading.get("step_undone") or {}
    if not before or not one or not two:
        return ["步进的读数不完整"]
    was = interpolation(before).get(BENT) or []
    first = interpolation(one).get(BENT) or []
    second = interpolation(two).get(BENT) or []
    if len(was) != 4 or len(first) != 4 or len(second) != 4:
        problems.append("步进前后的四个数不完整：%r / %r / %r" % (was, first, second))
        return problems
    if first[0] != min(was[0] + 1, was[2]):
        problems.append("按一下 x1 的右箭头，x1 从 %r 变成 %r（x2 是 %r）" % (was[0], first[0], was[2]))
    if first[1:] != was[1:]:
        problems.append("按一下 x1 的右箭头，别的三个数也动了：%r -> %r" % (was, first))
    if appended(one) is not True:
        problems.append("步进没有落下那一格撤销：%r" % (a_checkpoint(one),))
    if second[3] != min(was[3] + 1, 127):
        problems.append("按一下 y2 的右箭头，y2 从 %r 变成 %r" % (first[3], second[3]))
    if second[:3] != first[:3]:
        problems.append("按一下 y2 的右箭头，别的三个数也动了：%r -> %r" % (first, second))
    if appended(two) is not True:
        problems.append("第二步没有落下那一格撤销：%r" % (a_checkpoint(two),))
    if two.get("cursor") != (one.get("cursor") or 0) + 1:
        problems.append("两次步进落了 %r 格撤销，而不是两格" % ((two.get("cursor") or 0) - (before.get("cursor") or 0),))
    for name in ("step_before", "step_x1", "step_y2"):
        if draft(reading.get(name)):
            problems.append("%s 上候选还挂着：%r" % (name, draft(reading.get(name))))
    if interpolation(undone).get(BENT) != first:
        problems.append("撤销一次之后 %s 是 %r，而不是第一步之后的 %r"
                        % (BENT, interpolation(undone).get(BENT), first))
    return problems


def all_problems(reading):
    """All 勾着时一次写这条键的全部通道，仍是一格撤销。"""
    problems = []
    before = reading.get("all_before") or {}
    on = reading.get("all_on") or {}
    after = reading.get("all_after") or {}
    undone = reading.get("all_undone") or {}
    if not before or not on or not after:
        return ["All 的读数不完整"]
    if element(before).get("all") is not False:
        problems.append("这一臂开始时 All 是勾着的：%r" % (element(before).get("all"),))
    if element(on).get("all") is not True:
        problems.append("点在 All 上，它自己的格子没有翻：%r" % (element(on).get("all"),))
    if camera_interpolation(on) != camera_interpolation(before):
        problems.append("只勾 All 就写了键：%r -> %r"
                        % (camera_interpolation(before), camera_interpolation(on)))
    was = camera_interpolation(before)
    got = camera_interpolation(after)
    if len(got) != 6:
        problems.append("相机那条键有 %d 条通道，不是六条：%r" % (len(got), sorted(got)))
    bent = [name for name, four in was.items() if four != LINEAR]
    if not bent:
        problems.append("这一条相机键的六条通道本来就是线性，这一臂的前提不成立：%r" % (was,))
    for name, four in got.items():
        if four != LINEAR:
            problems.append("All 勾着按 Linear，通道 %r 是 %r，而不是 %r" % (name, four, LINEAR))
    if appended(after) is not True:
        problems.append("All 那一写没有落下那一格撤销：%r" % (a_checkpoint(after),))
    if after.get("cursor") != (before.get("cursor") or 0) + 1:
        problems.append("All 那一写落了 %r 格撤销，而不是一格"
                        % ((after.get("cursor") or 0) - (before.get("cursor") or 0),))
    if draft(after):
        problems.append("All 之后候选还挂着：%r" % (draft(after),))
    if camera_interpolation(undone) != was:
        problems.append("撤销一次之后六条通道是 %r，而不是 %r" % (camera_interpolation(undone), was))
    return problems


def table_problems(reading):
    """表里没有只改曲线的编辑数据入口：带 curve 的名字是三条候选（只写视图）与一条读（什么都不写）。"""
    problems = []
    calls = (reading.get("table") or {}).get("calls") or []
    if not calls:
        return ["窗口没有报出它注册的名字：%r" % ((reading.get("table") or {}),)]
    for name in ("motion_set_key", "camera_set_key", "hold_bone_curve", "hold_camera_curve", "hold_preroll_curve",
                 "curve_plot"):
        if name not in calls:
            problems.append("这一版窗口的表里没有 %r" % (name,))
    curve_names = sorted(name for name in calls if "curve" in name)
    if curve_names != ["curve_plot", "hold_bone_curve", "hold_camera_curve", "hold_preroll_curve"]:
        problems.append("表里带 curve 的名字是 %r，而只有三条候选（只写视图）与一条读（什么都不写）" % (curve_names,))
    return problems


class TheCurveGesturesLandOneWriteTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reading = the_reading()

    def test_linear_writes_the_linear_curve_once_and_no_op_is_not_a_second_cell(self):
        problems = linear_problems(self.reading)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T126] linear: %r -> %r -> %r cursor %r -> %r -> %r"
              % (interpolation(self.reading["linear_before"]).get(BENT),
                 interpolation(self.reading["linear_once"]).get(BENT),
                 interpolation(self.reading["linear_again"]).get(BENT),
                 self.reading["linear_before"].get("cursor"), self.reading["linear_once"].get("cursor"),
                 self.reading["linear_again"].get("cursor")))

    def test_copy_and_paste_move_the_four_numbers_once(self):
        problems = copy_paste_problems(self.reading)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T126] copy/paste: %r -> key %d %r"
              % (interpolation(self.reading["copy_before"]).get(BENT), PREV,
                 interpolation(self.reading["paste_after"]).get(BENT)))

    def test_a_step_arrow_moves_one_number_and_lands_one_write(self):
        problems = step_problems(self.reading)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T126] steps: %r -> %r -> %r"
              % (interpolation(self.reading["step_before"]).get(BENT),
                 interpolation(self.reading["step_x1"]).get(BENT),
                 interpolation(self.reading["step_y2"]).get(BENT)))

    def test_all_writes_six_channels_in_one_write(self):
        problems = all_problems(self.reading)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T126] all: %r -> %r cursor %r -> %r"
              % (camera_interpolation(self.reading["all_before"]), camera_interpolation(self.reading["all_after"]),
                 self.reading["all_before"].get("cursor"), self.reading["all_after"].get("cursor")))

    def test_the_table_carries_no_curve_only_edit_data_entry(self):
        problems = table_problems(self.reading)
        self.assertEqual(problems, [], "\n".join(problems))
        calls = (self.reading.get("table") or {}).get("calls") or []
        print("[T126] table: %d names, curve names %r"
              % (len(calls), sorted(name for name in calls if "curve" in name)))


class TheDoctoredReadingsGoRedTest(unittest.TestCase):
    """反证只改判据这一侧的读数。"""

    def doctored(self):
        return json.loads(json.dumps(the_reading()))

    def test_a_linear_that_wrote_another_curve_is_red(self):
        reading = self.doctored()
        reading["linear_once"]["bone"]["interpolation"][BENT] = [1, 2, 3, 4]
        problems = linear_problems(reading)
        self.assertTrue(problems, "Linear 写成别的曲线的读数被接受了")
        print("[T126] counter-proof (linear that is not MMD's): %s" % problems[0][:200])

    def test_a_second_linear_that_appended_a_cell_is_red(self):
        reading = self.doctored()
        reading["linear_again"]["checkpoint"]["data"]["checkpoint"] = True
        reading["linear_again"]["cursor"] = (reading["linear_once"].get("cursor") or 0) + 1
        problems = linear_problems(reading)
        self.assertTrue(problems, "no_op 又落了一格的读数被接受了")
        print("[T126] counter-proof (a no_op that appended): %s" % problems[0][:200])

    def test_a_paste_that_wrote_every_channel_is_red(self):
        reading = self.doctored()
        reading["paste_after"]["bone_at_prev"]["interpolation"]["translation_x"] = [9, 9, 9, 9]
        problems = copy_paste_problems(reading)
        self.assertTrue(problems, "Paste 顺手改了别的通道的读数被接受了")
        print("[T126] counter-proof (a paste that wrote more): %s" % problems[0][:200])

    def test_a_step_that_moved_two_numbers_is_red(self):
        reading = self.doctored()
        four = list(reading["step_x1"]["bone"]["interpolation"][BENT])
        four[1] += 1
        reading["step_x1"]["bone"]["interpolation"][BENT] = four
        problems = step_problems(reading)
        self.assertTrue(problems, "步进改了第二个数的读数被接受了")
        print("[T126] counter-proof (a step that moved two): %s" % problems[0][:200])

    def test_an_all_that_left_a_channel_alone_is_red(self):
        reading = self.doctored()
        reading["all_after"]["camera"]["interpolation"]["fov"] = [50, 120, 107, 127]
        problems = all_problems(reading)
        self.assertTrue(problems, "All 漏了一条通道的读数被接受了")
        print("[T126] counter-proof (an all that skipped one): %s" % problems[0][:200])

    def test_a_curve_only_write_name_is_red(self):
        reading = self.doctored()
        reading["table"]["calls"] = list(reading["table"]["calls"]) + ["curve_set_key"]
        problems = table_problems(reading)
        self.assertTrue(problems, "表里冒出一个只改曲线的写入口的读数被接受了")
        print("[T126] counter-proof (a curve-only write in the table): %s" % problems[0][:200])


if __name__ == "__main__":
    unittest.main(verbosity=2)
