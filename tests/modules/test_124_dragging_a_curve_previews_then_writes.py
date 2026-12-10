#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块只起一扇窗口（离屏平台）：拖动与键入是那扇窗口属性面板里曲线段落的手，画面与读数也只在这个进程里。
"""票 06：拖动与键入，候选预览与落键。

图上按下控制点、拖动、松开：每次移动把草稿写进候选，画面（properties 的位姿与取景）跟着变，而键自己的四个数不动；
松开才写一次键，写成功后丢掉候选。数字格键入走同一条路，Enter 才落键。骨键与相机键都判。
"""
import json
import math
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
from window_face_support import prelude as face_prelude  # noqa: E402

TMP = tmp_root.tmp_dir("t124-dragging-a-curve-previews-then-writes")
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
# 竖直拖动的一步：横向两个像素、纵向二十个像素，与用户报告的手法一致。
DRAG_STEP_X = 2
DRAG_STEP_Y = 20
DRAG_STEPS = 6
#   A number cell counts its drag in notches of this many pixels.
NOTCH_PIXELS = 4
MARK = "[T124] "

SCRIPT = face_prelude() + """
import json

import mmdm
from mmdm import ui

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
    # 一段脚本是一层作用域：这一格就是那一步，松开之后的那次写才落得下来。
    return call("push_checkpoint", label=label)


def widgets():
    ui.refresh_widgets()
    return face.data("widgets")


def curve():
    shot = widgets()
    element = dict(shot.get("curve") or {})
    element["draft"] = bool(a_draft(shot.get("curve") or {}))
    return {"curve": element, "main_row": shot.get("main_key_row"),
            "main_frame": shot.get("main_key_frame"), "scroll": shot.get("properties_scroll") or {}}


def a_draft(shot):
    #   A draft is the section showing numbers of its own: the four it shows are not the four of the key it addresses.
    if shot.get("visible") is not True or shot.get("subject") not in ("bone", "camera"):
        return False
    frame = shot.get("key_frame")
    if shot.get("subject") == "bone":
        key = call("motion_key", name=BONE, frame=frame)["data"]
    else:
        key = call("camera_key", frame=frame)["data"]
    four = ((key or {}).get("interpolation") or {}).get(shot.get("active"))
    return [shot.get(one) for one in ("x1", "y1", "x2", "y2")] != (four or [])


def pose():
    return ((call("properties")["data"] or {}).get("pose") or {}).get("translation") or []


def framing():
    return ((call("properties")["data"] or {}).get("camera") or {}).get("distance")


def depth():
    return (call("state")["data"] or {}).get("undo_depth")


def cursor():
    return (call("state")["data"] or {}).get("undo_cursor")


def bone_key():
    return call("motion_key", name=BONE, frame=KEY)["data"] or {}


def camera_key():
    return call("camera_key", frame=CAMERA_KEY)["data"] or {}


def an_active(shot):
    curve = shot["curve"]
    return {"name": curve.get("active"),
            "x1": curve.get("x1"), "y1": curve.get("y1"), "x2": curve.get("x2"), "y2": curve.get("y2")}


def numbers(channel):
    return [channel.get("x1"), channel.get("y1"), channel.get("x2"), channel.get("y2")]


def a_cell(shot, component):
    for cell in shot["curve"].get("cells") or []:
        if cell.get("component") == component:
            return cell
    return {}


def choose(name):
    curve()
    face.curve_section().choose_channel(name)
    return {"name": name}


def focus_cell(component):
    return face.data("window_focus", widget="mmdm_prop_" + component)


def press(x, y):
    answer = ui.pointer(at="%.6f,%.6f" % (x, y), phase="press", button="left")
    return {"answer": answer, "focus": face.data("window").get("focus")}


def move(x, y):
    return ui.pointer(at="%.6f,%.6f" % (x, y), phase="move", button="left", held=True)


def release(x, y):
    return ui.pointer(at="%.6f,%.6f" % (x, y), phase="release", button="left")


def a_map(shot):
    \"\"\"The two affine maps the plot draws the numbers with, solved from the handles it published.\"\"\"
    active = an_active(shot)
    one = shot["curve"].get("point1") or {}
    two = shot["curve"].get("point2") or {}
    x1, y1, x2, y2 = numbers(active)
    out = {"x1": x1, "y1": y1, "x2": x2, "y2": y2,
           "point1": [one.get("x"), one.get("y")], "point2": [two.get("x"), two.get("y")]}
    if x2 != x1:
        out["scale_x"] = (two.get("x") - one.get("x")) / float(x2 - x1)
        out["left"] = one.get("x") - x1 * out["scale_x"]
    if y2 != y1:
        out["scale_y"] = (one.get("y") - two.get("y")) / float(y2 - y1)
        out["bottom"] = one.get("y") + y1 * out["scale_y"]
    return out


def pixel_x(m, value):
    return int(round(m["left"] + value * m["scale_x"]))


def pixel_y(m, value):
    return int(round(m["bottom"] - value * m["scale_y"]))


def value_x(m, px):
    return int(round((px - m["left"]) / m["scale_x"]))


def value_y(m, py):
    return int(round((m["bottom"] - py) / m["scale_y"]))


def a_bone_shot(extra):
    shot = curve()
    out = {"curve": shot, "main_row": shot.get("main_row"), "main_frame": shot.get("main_frame"),
           "scroll": shot.get("scroll"), "draft": shot["curve"].get("draft"),
           "numbers": [shot["curve"].get("x1"), shot["curve"].get("y1"),
                       shot["curve"].get("x2"), shot["curve"].get("y2")],
           "pose": pose(), "key": bone_key(), "depth": depth(), "cursor": cursor()}
    out.update(extra)
    return out


def a_camera_shot(extra):
    shot = curve()
    out = {"curve": shot, "framing": framing(), "key": camera_key(), "depth": depth(), "cursor": cursor()}
    out.update(extra)
    return out


report = {}

# ---- 骨键：一段 0 -> 40 的键，键上带着文件给自己的插值块；这一段的两个键在 Y 平移上不同 ----------
call("new_project")
call("add_model", path=MODEL)
call("select_row", row="model:0")
call("set_frame", frame=0)
call("open_motion", path=MOTION)
call("select_row", row=BONE_ROW)
report["bone_select"] = call("select_key", row=BONE_ROW, frame=KEY)
call("set_frame", frame=BETWEEN)
report["bone_channel_click"] = choose(BENT)
first = curve()
m = a_map(first)
report["bone_map"] = m
target_x1 = min(m["x2"], m["x1"] + 30)
# 拖到的那个数也要落在 VMD 量化控制点的那一档（0..127）之内，否则这一臂拖不进图里。
target_y1 = 120 if m["y1"] <= 60 else 5
px = pixel_x(m, target_x1)
py = pixel_y(m, target_y1)
report["bone_target"] = [min(value_x(m, px), m["x2"]), value_y(m, py), m["x2"], m["y2"]]
report["bone_pixel"] = [px, py]

report["bone_setup_checkpoint"] = checkpoint("before the drag")
report["bone_before"] = a_bone_shot({})
report["bone_press"] = press(m["point1"][0], m["point1"][1])
report["bone_pressed"] = a_bone_shot({})
move(px, py)
# 拖动到一半：这一格只可能是候选写的；mmdm.ui 的刷新与钟的一拍都不许把手里的草稿覆盖掉。
report["bone_dragging"] = a_bone_shot({"checkpoint": checkpoint("the drag in hand"),
                                      "refresh": ui.refresh_widgets(),
                                      "beat": call("beat", width=ui.viewport_canvas()[0],
                                                    height=ui.viewport_canvas()[1])})
release(px, py)
report["bone_released"] = a_bone_shot({"checkpoint": checkpoint("the drag")})
report["bone_undo"] = call("undo")
report["bone_undone"] = a_bone_shot({})

# ---- 拖出图外：只丢候选，不写 ----------------------------------------------------------------
plot = report["bone_before"]["curve"]["curve"].get("plot") or {}
outside = (plot.get("x", 0) + plot.get("width", 0) + 40, plot.get("y", 0) + plot.get("height", 0) / 2.0)
report["bone_outside_press"] = press(m["point1"][0], m["point1"][1])
move(outside[0], outside[1])
report["bone_outside_dragging"] = a_bone_shot({})
release(outside[0], outside[1])
report["bone_outside_released"] = a_bone_shot({"checkpoint": checkpoint("a drag out of the plot")})

# ---- 拖回原数：四个数一个都没动，所以没有写 ----------------------------------------------------
report["bone_back_press"] = press(m["point1"][0], m["point1"][1])
move(px, py)
move(m["point1"][0], m["point1"][1])
release(m["point1"][0], m["point1"][1])
report["bone_back"] = a_bone_shot({"checkpoint": checkpoint("a drag back to its own numbers")})

# ---- 换主键 / 清空选择：草稿与候选都丢掉，一个键也不写 ------------------------------------------
report["bone_change_press"] = press(m["point1"][0], m["point1"][1])
move(px, py)
report["bone_change_dragging"] = a_bone_shot({})
report["bone_change_select"] = call("select_key", row=BONE_ROW, frame=PREV)
report["bone_changed"] = a_bone_shot({})
release(px, py)
report["bone_changed_released"] = a_bone_shot({"checkpoint": checkpoint("the main key moved on")})

report["bone_select_back"] = call("select_key", row=BONE_ROW, frame=KEY)
report["bone_empty_press"] = press(m["point1"][0], m["point1"][1])
move(px, py)
report["bone_empty_remove"] = call("select_key", row=BONE_ROW, frame=KEY, mode="remove")
report["bone_emptied"] = a_bone_shot({})
release(px, py)
report["bone_emptied_released"] = a_bone_shot({"checkpoint": checkpoint("the selection emptied")})

# ---- 数字格：点进去打一个数，画面跟着变，Enter 才落键 ------------------------------------------
call("select_key", row=BONE_ROW, frame=KEY)
call("set_frame", frame=BETWEEN)
report["typing_channel_click"] = choose(BENT)
typing_map = a_map(curve())
report["typing_map"] = typing_map
typed = min(127, typing_map["x2"])
if typed == typing_map["x1"]:
    typed = max(0, typing_map["x1"] - 10)
report["typing_value"] = typed
report["typing_cell_click"] = focus_cell("curve_x1")
report["typing_before"] = a_bone_shot({"cell": a_cell(curve(), "curve_x1")})
for char in str(typed):
    ui.press_key(key=char)
report["typing_during"] = a_bone_shot({"cell": a_cell(curve(), "curve_x1"),
                                      "checkpoint": checkpoint("the number in hand")})
report["typing_return"] = ui.press_key(key="return")
report["typing_confirmed"] = a_bone_shot({"cell": a_cell(curve(), "curve_x1"),
                                          "checkpoint": checkpoint("the typed number")})
report["typing_undo"] = call("undo")
report["typing_undone"] = a_bone_shot({"cell": a_cell(curve(), "curve_x1")})

# ---- 字母与越界：格子不接受，键也不动 ----------------------------------------------------------
report["letter_cell_click"] = focus_cell("curve_x1")
report["letter_before"] = a_bone_shot({"cell": a_cell(curve(), "curve_x1")})
ui.press_key(key="a")
report["letter_typed"] = a_bone_shot({"cell": a_cell(curve(), "curve_x1")})
report["letter_return"] = ui.press_key(key="return")
report["letter_after"] = a_bone_shot({"cell": a_cell(curve(), "curve_x1"),
                                      "checkpoint": checkpoint("a letter")})

report["range_cell_click"] = focus_cell("curve_x1")
report["range_before"] = a_bone_shot({"cell": a_cell(curve(), "curve_x1")})
for char in "130":
    ui.press_key(key=char)
report["range_typed"] = a_bone_shot({"cell": a_cell(curve(), "curve_x1")})
report["range_return"] = ui.press_key(key="return")
report["range_after"] = a_bone_shot({"cell": a_cell(curve(), "curve_x1"),
                                     "checkpoint": checkpoint("a number past 127")})

# ---- 相机键：同一条候选与落键的路，量的是取景 --------------------------------------------------
call("camera_set_key", frame=CAMERA_PREV, look_at=[0.0, 10.0, 0.0], distance=CAMERA_NEAR, fov=30)
call("camera_set_key", frame=CAMERA_KEY, look_at=[0.0, 10.0, 0.0], distance=CAMERA_FAR, fov=30)
call("select_row", row=CAMERA_ROW)
report["camera_select"] = call("select_key", row=CAMERA_ROW, frame=CAMERA_KEY)
call("set_frame", frame=CAMERA_BETWEEN)
report["camera_channel_click"] = choose("distance")
cm = a_map(curve())
report["camera_map"] = cm
camera_x1 = min(cm["x2"], cm["x1"] + 30)
camera_y1 = 120 if cm["y1"] <= 60 else 5
cpx = pixel_x(cm, camera_x1)
cpy = pixel_y(cm, camera_y1)
report["camera_target"] = [min(value_x(cm, cpx), cm["x2"]), value_y(cm, cpy), cm["x2"], cm["y2"]]

report["camera_setup_checkpoint"] = checkpoint("before the camera drag")
report["camera_before"] = a_camera_shot({})
report["camera_press"] = press(cm["point1"][0], cm["point1"][1])
move(cpx, cpy)
report["camera_dragging"] = a_camera_shot({"checkpoint": checkpoint("the camera drag in hand"),
                                          "refresh": ui.refresh_widgets()})
release(cpx, cpy)
report["camera_released"] = a_camera_shot({"checkpoint": checkpoint("the camera drag")})
report["camera_undo"] = call("undo")
report["camera_undone"] = a_camera_shot({})

# ---- 骨行与键一起选中：面板的内容高于视口，竖直拖动仍是曲线图的手 -------------------------------
call("select_row", row=BONE_ROW)
report["tall_select"] = call("select_key", row=BONE_ROW, frame=KEY)
call("set_frame", frame=BETWEEN)
report["tall_channel_click"] = choose(BENT)
tall = a_bone_shot({})
report["tall_before"] = tall
report["tall_map"] = a_map(tall["curve"])
tall_start = [tall["curve"]["curve"].get("point2", {}).get("x"),
              tall["curve"]["curve"].get("point2", {}).get("y")]
report["tall_press"] = press(tall_start[0], tall_start[1])
tall_steps = []
for at in range(1, __DRAG_STEPS__ + 1):
    x = tall_start[0] + __DRAG_STEP_X__ * at
    y = tall_start[1] + __DRAG_STEP_Y__ * at
    answer = move(x, y)
    shot = a_bone_shot({})
    tall_steps.append({"at": [x, y], "item": answer.get("item"), "draft": shot.get("draft"),
                       "numbers": shot.get("numbers"), "scroll": shot.get("scroll")})
report["tall_steps"] = tall_steps
report["tall_release"] = release(x, y)
report["tall_released"] = a_bone_shot({})

# ---- 数字格起手：竖直抖动也是格子的手，面板一步也没滚 -------------------------------------------
plot = tall["curve"]["curve"].get("plot") or {}
report["cell_focus_press"] = press(plot.get("x", 0) + 4, plot.get("y", 0) + 4)
report["cell_focus_release"] = release(plot.get("x", 0) + 4, plot.get("y", 0) + 4)
cell = a_cell(curve(), "curve_x1")
report["cell_before"] = a_bone_shot({"cell": cell})
cell_x = cell.get("x", 0) + cell.get("width", 0) / 2.0
cell_y = cell.get("y", 0) + cell.get("height", 0) / 2.0
report["cell_press"] = press(cell_x, cell_y)
cell_steps = []
for at in range(1, __DRAG_STEPS__ + 1):
    x = cell_x + __DRAG_STEP_X__ * at
    y = cell_y + __DRAG_STEP_Y__ * at
    answer = move(x, y)
    shot = a_bone_shot({})
    cell_steps.append({"at": [x, y], "item": answer.get("item"),
                       "text": a_cell(shot["curve"], "curve_x1").get("text"), "numbers": shot.get("numbers"),
                       "key": shot.get("key"), "scroll": shot.get("scroll")})
report["cell_steps"] = cell_steps
report["cell_release"] = release(x, y)
report["cell_after"] = a_bone_shot({"cell": a_cell(curve(), "curve_x1")})

# ---- 只选中键：面板装得下一屏，竖直拖动照旧连续走完并落键 ---------------------------------------
call("new_project")
call("add_model", path=MODEL)
call("select_row", row="model:0")
call("set_frame", frame=0)
call("open_motion", path=MOTION)
report["solo_select"] = call("select_key", row=BONE_ROW, frame=KEY)
call("set_frame", frame=BETWEEN)
report["solo_channel_click"] = choose(BENT)
solo = a_bone_shot({})
report["solo_before"] = solo
report["solo_map"] = a_map(solo["curve"])
solo_start = [solo["curve"]["curve"].get("point2", {}).get("x"), solo["curve"]["curve"].get("point2", {}).get("y")]
report["solo_press"] = press(solo_start[0], solo_start[1])
solo_steps = []
for at in range(1, __DRAG_STEPS__ + 1):
    x = solo_start[0] + __DRAG_STEP_X__ * at
    y = solo_start[1] + __DRAG_STEP_Y__ * at
    answer = move(x, y)
    shot = a_bone_shot({})
    solo_steps.append({"at": [x, y], "item": answer.get("item"), "draft": shot.get("draft"),
                       "numbers": shot.get("numbers"), "scroll": shot.get("scroll")})
report["solo_steps"] = solo_steps
report["solo_release"] = release(x, y)
report["solo_released"] = a_bone_shot({})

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
                         ("__BENT__", repr(BENT)), ("__MARK__", repr(MARK)),
                         ("__DRAG_STEPS__", repr(DRAG_STEPS)), ("__DRAG_STEP_X__", repr(DRAG_STEP_X)),
                         ("__DRAG_STEP_Y__", repr(DRAG_STEP_Y))):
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
    window = Port(label="t124-window")
    if window.port is None:
        raise AssertionError("the window opened no control port at all: %s" % fold("\n".join(window.lines[-20:])))
    try:
        answer = run_code(window.port, script_of())
        if answer.get("status") != "ok":
            raise AssertionError("the drag script did not run: %s" % fold(json.dumps(answer)))
        block = None
        for line in (answer.get("stdout") or "").splitlines():
            if line.startswith(MARK):
                block = json.loads(line[len(MARK):])
        if block is None:
            raise AssertionError("the drag script printed no reading line: %s" % fold(json.dumps(answer)))
    finally:
        window.close()
    _READING["run"] = block
    return block


_READING = {}


def element(shot):
    """The curve object of the widgets answer a shot stands on."""
    return (shot.get("curve") or {}).get("curve") or {}


def an_active_of(shot):
    curve = element(shot)
    return {"name": curve.get("active"),
            "x1": curve.get("x1"), "y1": curve.get("y1"), "x2": curve.get("x2"), "y2": curve.get("y2")}


def four(channel):
    return [channel.get("x1"), channel.get("y1"), channel.get("x2"), channel.get("y2")]


def channel_of_key(key, name):
    return ((key or {}).get("interpolation") or {}).get(name)


def a_checkpoint(shot):
    return (shot or {}).get("checkpoint") or {}


def appended(shot):
    return (a_checkpoint(shot).get("data") or {}).get("checkpoint")


def preview_problems(reading, subject, bent):
    """拖动中间：画面（位姿/取景）已经变了，而键自己的四个数一个都没动，撤销的深度也没动。"""
    problems = []
    before = reading.get("%s_before" % subject) or {}
    dragging = reading.get("%s_dragging" % subject) or {}
    if not before or not dragging:
        return ["%s 的拖动读数不完整：before=%r dragging=%r" % (subject, before, dragging)]
    if subject == "bone":
        if not before.get("pose") or not dragging.get("pose"):
            problems.append("位姿读数不完整：%r -> %r" % (before.get("pose"), dragging.get("pose")))
        elif dragging.get("pose") == before.get("pose"):
            problems.append("第 %d 帧的位姿在拖动中间没有跟着候选变：前后都是 %r" % (BETWEEN, before.get("pose")))
    elif dragging.get("framing") == before.get("framing"):
        problems.append("相机的取景在拖动中间没有跟着候选变：前后都是 %r" % (before.get("framing"),))
    if channel_of_key(dragging.get("key"), bent) != channel_of_key(before.get("key"), bent):
        problems.append("拖动中间键自己的四个数动了：%r -> %r"
                        % (channel_of_key(before.get("key"), bent), channel_of_key(dragging.get("key"), bent)))
    if dragging.get("cursor") != before.get("cursor"):
        problems.append("候选更新进了一格撤销：游标从 %r 变成 %r"
                        % (before.get("cursor"), dragging.get("cursor")))
    if appended(dragging) is not False:
        problems.append("拖动中间那一格检查点压了一格撤销：%r" % (a_checkpoint(dragging),))
    if not element(dragging).get("draft"):
        problems.append("拖动中间曲线段落没有挂着的草稿：%r" % (element(dragging).get("draft"),))
    if element(dragging).get("point1") == element(before).get("point1"):
        problems.append("拖动中间第一个控制点还站在原处：%r" % (element(dragging).get("point1"),))
    if (dragging.get("refresh") or {}).get("error"):
        problems.append("拖动中间 mmdm.ui 的刷新被拒绝了：%r" % (fold(str(dragging.get("refresh"))),))
    return problems


def landing_problems(reading, subject, bent):
    """松手：读回目标的四个数，文件块位变假，候选丢掉，撤销一格就回到拖动前。"""
    problems = []
    before = reading.get("%s_before" % subject) or {}
    released = reading.get("%s_released" % subject) or {}
    undone = reading.get("%s_undone" % subject) or {}
    target = reading.get("%s_target" % subject) or []
    if not before or not released or not undone:
        return ["%s 的落键读数不完整：before=%r released=%r undone=%r" % (subject, before, released, undone)]
    if len(target) != 4:
        problems.append("%s 的目标四个数不完整：%r" % (subject, target))
        return problems
    landed = channel_of_key(released.get("key"), bent)
    if landed != target:
        problems.append("松开之后键上的 %s 是 %r，而不是拖到的 %r" % (bent, landed, target))
    if appended(released) is not True:
        problems.append("一次拖动没有落下那一格撤销：%r" % (a_checkpoint(released),))
    if released.get("cursor") != (before.get("cursor") or 0) + 1:
        problems.append("一次拖动落了 %r 格撤销，而不是一格（游标 %r -> %r）"
                        % ((released.get("cursor") or 0) - (before.get("cursor") or 0),
                           before.get("cursor"), released.get("cursor")))
    if element(released).get("draft"):
        problems.append("松开之后候选还挂着：草稿是 %r" % (element(released).get("draft"),))
    if four(an_active_of(released)) == four(an_active_of(before)):
        problems.append("松开之后段落上的四个数还是原来的：%r" % (four(an_active_of(released)),))
    if undone.get("cursor") != before.get("cursor") or undone.get("depth") != released.get("depth"):
        problems.append("撤销一次之后游标/深度是 %r/%r，而不是拖动之前的 %r/%r"
                        % (undone.get("cursor"), undone.get("depth"), before.get("cursor"), released.get("depth")))
    if channel_of_key(undone.get("key"), bent) != channel_of_key(before.get("key"), bent):
        problems.append("撤销一次之后键上的 %s 是 %r，而不是拖动之前的 %r"
                        % (bent, channel_of_key(undone.get("key"), bent), channel_of_key(before.get("key"), bent)))
    if subject == "bone":
        if (before.get("key") or {}).get("interpolation_from_file") is not True:
            problems.append("这一条骨键原本带着文件给自己的插值块，读数却是 %r"
                            % ((before.get("key") or {}).get("interpolation_from_file"),))
        if (released.get("key") or {}).get("interpolation_from_file") is not False:
            problems.append("写了一条曲线之后文件块位还是 %r"
                            % ((released.get("key") or {}).get("interpolation_from_file"),))
        if (undone.get("key") or {}).get("interpolation_from_file") is not True:
            problems.append("撤销之后文件块位没有回来：%r"
                            % ((undone.get("key") or {}).get("interpolation_from_file"),))
    return problems


def cancelled_problems(reading, tag, bent=BENT):
    """只丢候选、不写：四个数与撤销的深度都不动，草稿也不挂着。"""
    problems = []
    before = reading.get("bone_before") or {}
    after = reading.get(tag) or {}
    if not before or not after:
        return ["%s 的读数不完整：%r" % (tag, after)]
    if channel_of_key(after.get("key"), bent) != channel_of_key(before.get("key"), bent):
        problems.append("%s 之后键上的四个数动了：%r -> %r"
                        % (tag, channel_of_key(before.get("key"), bent), channel_of_key(after.get("key"), bent)))
    if after.get("cursor") != before.get("cursor"):
        problems.append("%s 之后手在撤销栈上换了格子：游标 %r -> %r"
                        % (tag, before.get("cursor"), after.get("cursor")))
    if a_checkpoint(after) and appended(after) is not False:
        problems.append("%s 之后那一格检查点压了一格撤销：%r" % (tag, a_checkpoint(after)))
    if element(after).get("draft"):
        problems.append("%s 之后候选还挂着：%r" % (tag, element(after).get("draft")))
    return problems


def js_round(value):
    """画图与数字格用的都是 JavaScript 的取整，Python 的 round 在两半上取的另一边。"""
    return int(math.floor(value + 0.5)) if value >= 0 else -int(math.floor(-value + 0.5))


def value_x(m, px):
    return int(round((px - m["left"]) / m["scale_x"]))


def value_y(m, py):
    return int(round((m["bottom"] - py) / m["scale_y"]))


def pressed_item(shot):
    """press() 把指针自己的读数放在 answer 下面：这一格就是按下那一刻接住这根手指的项。"""
    return ((shot or {}).get("answer") or {}).get("item")


def a_drag_target(m, steps=DRAG_STEPS):
    """竖直拖那么多步之后键上该有的四个数：用图自己那套换算，钳位也照图的做法。"""
    if not m.get("scale_x") or not m.get("scale_y"):
        return []
    start = m.get("point2") or [0.0, 0.0]
    return [m.get("x1"), m.get("y1"), max(value_x(m, start[0] + DRAG_STEP_X * steps), m.get("x1")),
            max(0, min(127, value_y(m, start[1] + DRAG_STEP_Y * steps)))]


def drag_steps_problems(reading, tag):
    """竖直拖动的每一步：四个数与草稿都跟着指针走，指针始终在曲线图上，面板一步也没滚。"""
    problems = []
    steps = reading.get(tag) or []
    if len(steps) != DRAG_STEPS:
        return ["%s 读了 %d 步，而不是 %d 步：%r" % (tag, len(steps), DRAG_STEPS, steps)]
    previous = (reading.get(tag.replace("_steps", "_before")) or {}).get("numbers")
    for at, step in enumerate(steps, 1):
        if step.get("item") != "mmdm_curve_plot":
            problems.append("%s 第 %d 步指针落到了 %r 上，而不是曲线图上" % (tag, at, step.get("item")))
        if (step.get("scroll") or {}).get("content_y") != 0:
            problems.append("%s 第 %d 步面板滚到了 %r" % (tag, at, (step.get("scroll") or {}).get("content_y")))
        if not step.get("draft"):
            problems.append("%s 第 %d 步没有挂着的草稿：%r" % (tag, at, step.get("draft")))
        if step.get("numbers") == previous:
            problems.append("%s 第 %d 步的四个数停在 %r 上，没有跟着指针走" % (tag, at, previous))
        previous = step.get("numbers")
    return problems


def tall_drag_problems(reading):
    """骨行与键一起选中、面板的内容高于视口：竖直拖动每一步都还是曲线图的手，松开就落键。"""
    problems = []
    before = reading.get("tall_before") or {}
    scroll = before.get("scroll") or {}
    if not (scroll.get("bar") or {}).get("visible"):
        problems.append("这条判据要的面板装不下一屏，读数里滚动条却不在：%r" % (fold(scroll),))
    if (scroll.get("content_height") or 0) <= (scroll.get("height") or 0):
        problems.append("面板的内容 %r 没有高过 %r 的视口，这一屏本来就是不滚的"
                        % (scroll.get("content_height"), scroll.get("height")))
    if pressed_item(reading.get("tall_press")) != "mmdm_curve_plot":
        problems.append("按在第二个控制点上，指针落在 %r 上" % (pressed_item(reading.get("tall_press")),))
    problems.extend(drag_steps_problems(reading, "tall_steps"))
    target = a_drag_target(reading.get("tall_map") or {})
    if len(target) != 4:
        problems.append("这条键的四个数没有画出来，量不出拖到的是哪个数：%r" % (reading.get("tall_map"),))
        return problems
    released = reading.get("tall_released") or {}
    landed = channel_of_key(released.get("key"), BENT)
    if landed != target:
        problems.append("松开之后键上的 %s 是 %r，而不是拖到的 %r" % (BENT, landed, target))
    if four(an_active_of(released)) != target:
        problems.append("松开之后段落上的四个数是 %r，而不是 %r" % (four(an_active_of(released)), target))
    if element(released).get("draft"):
        problems.append("松开之后候选还挂着：%r" % (element(released).get("draft"),))
    return problems


def cell_drag_problems(reading):
    """数字格起手的竖直抖动：每一步仍是格子的手，面板一步也没滚，数按步进走。"""
    problems = []
    before = reading.get("cell_before") or {}
    steps = reading.get("cell_steps") or []
    if len(steps) != DRAG_STEPS:
        return ["数字格的竖直拖动读了 %d 步，而不是 %d 步" % (len(steps), DRAG_STEPS)]
    item = "mmdm_prop_curve_x1_number"
    if pressed_item(reading.get("cell_press")) != item:
        problems.append("按在数字格上，指针落在 %r 上" % (pressed_item(reading.get("cell_press")),))
    was = channel_of_key(before.get("key"), BENT) or []
    if len(was) != 4:
        problems.append("数字格拖动之前的四个数不完整：%r" % (was,))
        return problems
    for at, step in enumerate(steps, 1):
        if step.get("item") != item:
            problems.append("第 %d 步指针落到了 %r 上，而不是数字格上" % (at, step.get("item")))
        if (step.get("scroll") or {}).get("content_y") != 0:
            problems.append("第 %d 步面板滚到了 %r" % (at, (step.get("scroll") or {}).get("content_y")))
        dx = DRAG_STEP_X * at
        notches = js_round(dx / float(NOTCH_PIXELS)) if abs(dx) >= NOTCH_PIXELS else 0
        wanted = min(was[0] + notches, was[2])
        landed = channel_of_key(step.get("key"), BENT) or []
        if landed[:1] != [wanted]:
            problems.append("第 %d 步键上的第一个数是 %r，而不是按步进走的 %r" % (at, landed[:1], wanted))
        if landed[1:] != was[1:]:
            problems.append("第 %d 步别的三个数也动了：%r -> %r" % (at, was, landed))
        if (step.get("text") or "") != ("" if not landed else str(landed[0])):
            problems.append("第 %d 步格子里的字是 %r，而键上是 %r" % (at, step.get("text"), landed))
    landed = channel_of_key((reading.get("cell_after") or {}).get("key"), BENT) or []
    if landed[:1] == was[:1]:
        problems.append("横向抖了 %d 个像素，第一个数还站在 %r 上" % (DRAG_STEP_X * DRAG_STEPS, was[:1]))
    if landed[1:] != was[1:]:
        problems.append("松开之后别的三个数也动了：%r -> %r" % (was, landed))
    return problems


def solo_drag_problems(reading):
    """只选中键：面板装得下一屏，竖直拖动照旧连续走完并落键。"""
    problems = []
    scroll = (reading.get("solo_before") or {}).get("scroll") or {}
    if (scroll.get("bar") or {}).get("visible"):
        problems.append("只选中键时内容装得下一屏，滚动条却在：%r" % (fold(scroll),))
    problems.extend(drag_steps_problems(reading, "solo_steps"))
    target = a_drag_target(reading.get("solo_map") or {})
    landed = channel_of_key((reading.get("solo_released") or {}).get("key"), BENT)
    if landed != target:
        problems.append("只选中键的竖直拖动松开之后，键上是 %r，而不是拖到的 %r" % (landed, target))
    return problems


class DraggingACurvePreviewsThenWritesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reading = the_reading()

    def test_the_drag_previews_the_pose_and_leaves_the_bone_key_alone(self):
        reading = self.reading
        self.assertTrue((reading.get("bone_select") or {}).get("ok"), fold(reading.get("bone_select")))
        self.assertTrue(reading.get("bone_map", {}).get("scale_x"), "图没有把四个数画出来：%r"
                        % (reading.get("bone_map"),))
        self.assertEqual((reading.get("bone_press") or {}).get("focus"), "mmdm_curve_plot",
                         "按在控制点上，键盘落在图上：%r" % ((reading.get("bone_press") or {}).get("focus"),))
        problems = preview_problems(reading, "bone", BENT)
        self.assertEqual(problems, [], "\n".join(problems))
        before = reading["bone_before"]
        dragging = reading["bone_dragging"]
        print("[T124] bone drag: pose %r -> %r key %r map=%r"
              % (before.get("pose"), dragging.get("pose"),
                 channel_of_key(before.get("key"), BENT), reading.get("bone_map")))

    def test_the_release_lands_one_write_and_undo_comes_back(self):
        problems = landing_problems(self.reading, "bone", BENT)
        self.assertEqual(problems, [], "\n".join(problems))
        released = self.reading["bone_released"]
        print("[T124] bone landing: %r depth %r -> %r from file %r -> %r"
              % (channel_of_key(released.get("key"), BENT), self.reading["bone_before"].get("depth"),
                 released.get("depth"), self.reading["bone_before"]["key"].get("interpolation_from_file"),
                 released["key"].get("interpolation_from_file")))

    def test_a_drag_out_of_the_plot_writes_nothing(self):
        reading = self.reading
        problems = cancelled_problems(reading, "bone_outside_released")
        if (reading.get("bone_outside_dragging") or {}).get("curve", {}).get("draft"):
            problems.append("拖出图外时草稿还挂着：%r"
                            % (element(reading["bone_outside_dragging"]).get("draft"),))
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T124] outside: key %r depth %r draft %r"
              % (channel_of_key(reading["bone_outside_released"].get("key"), BENT),
                 reading["bone_outside_released"].get("depth"),
                 element(reading["bone_outside_released"]).get("draft")))

    def test_a_drag_back_to_its_own_numbers_writes_nothing(self):
        problems = cancelled_problems(self.reading, "bone_back")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T124] back: key %r depth %r"
              % (channel_of_key(self.reading["bone_back"].get("key"), BENT),
                 self.reading["bone_back"].get("depth")))

    def test_the_main_key_moving_or_emptying_drops_the_draft(self):
        reading = self.reading
        self.assertTrue((reading.get("bone_change_select") or {}).get("ok"), fold(reading.get("bone_change_select")))
        changed = reading["bone_changed"]
        self.assertEqual(element(changed).get("key_frame"), PREV, "换主键之后段落跟着新的那一条：%r"
                         % (element(changed),))
        problems = cancelled_problems(reading, "bone_changed")
        problems.extend(cancelled_problems(reading, "bone_changed_released"))
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertFalse(element(changed).get("draft"), fold(element(changed).get("draft")))

        emptied = reading["bone_emptied"]
        self.assertIs(element(emptied).get("visible"), False,
                      "清空选择之后整段不出现：%s" % fold(emptied["curve"]))
        problems = cancelled_problems(reading, "bone_emptied")
        problems.extend(cancelled_problems(reading, "bone_emptied_released"))
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T124] leaving: changed=%r emptied=%r"
              % (element(changed).get("key_frame"), element(emptied).get("visible")))

    def test_a_typed_number_previews_then_lands_on_enter(self):
        reading = self.reading
        before = reading["typing_before"]
        during = reading["typing_during"]
        typed = reading.get("typing_value")
        self.assertEqual((reading.get("typing_cell_click") or {}).get("focus"), "mmdm_prop_curve_x1",
                         "点进数字格，键盘落在这一格：%r" % (reading.get("typing_cell_click"),))
        self.assertIsNotNone(typed, "没有读到一个要打进去的数")
        if during.get("pose") == before.get("pose"):
            self.fail("键入到一半，第 %d 帧的位姿没有跟着草稿变：%r" % (BETWEEN, before.get("pose")))
        self.assertEqual(channel_of_key(during.get("key"), BENT), channel_of_key(before.get("key"), BENT),
                         "键入到一半键自己的四个数就动了：%r" % fold(during.get("key")))
        self.assertEqual(during.get("cursor"), before.get("cursor"), "键入的每次变化都进了一格撤销：游标 %r -> %r"
                         % (before.get("cursor"), during.get("cursor")))
        self.assertIs(appended(during), False, "键入到一半那一格检查点压了一格撤销：%r" % (a_checkpoint(during),))
        self.assertTrue(element(during).get("draft"), "键入到一半没有挂着的草稿：%r"
                        % (element(during).get("draft"),))
        confirmed = reading["typing_confirmed"]
        landed = channel_of_key(confirmed.get("key"), BENT) or []
        self.assertEqual(landed[0], typed, "Enter 之后键上的第一个数是 %r，而不是打进去的 %r" % (landed, typed))
        self.assertEqual(landed[2:], (channel_of_key(before.get("key"), BENT) or [])[2:],
                         "Enter 只写改过的那一个数，其余三个保持：%r" % (landed,))
        self.assertIs(appended(confirmed), True, "Enter 没有落下那一格撤销：%r" % (a_checkpoint(confirmed),))
        self.assertEqual(confirmed.get("cursor"), (before.get("cursor") or 0) + 1,
                         "Enter 落了 %r 格撤销，而不是一格" % ((confirmed.get("cursor") or 0) - (before.get("cursor") or 0),))
        self.assertFalse(element(confirmed).get("draft"), "Enter 之后候选还挂着：%r"
                         % (element(confirmed).get("draft"),))
        self.assertEqual(channel_of_key(reading["typing_undone"].get("key"), BENT),
                         channel_of_key(before.get("key"), BENT), "撤销一次之后键上的四个数没有回来：%r"
                         % (channel_of_key(reading["typing_undone"].get("key"), BENT),))
        print("[T124] typing: %r -> %r cursor %r -> %r"
              % (channel_of_key(before.get("key"), BENT), landed, before.get("cursor"), confirmed.get("cursor")))

    def test_a_letter_and_a_number_past_127_are_not_taken(self):
        reading = self.reading
        before = reading["letter_before"]
        text_before = (before.get("cell") or {}).get("text")
        self.assertTrue(text_before, "格子里没有字：%r" % (before.get("cell"),))
        typed = reading["letter_typed"]
        self.assertEqual((typed.get("cell") or {}).get("text"), text_before,
                         "打一个字母之后格子里的字变了：%r -> %r"
                         % (text_before, (typed.get("cell") or {}).get("text")))
        self.assertEqual(channel_of_key(typed.get("key"), BENT), channel_of_key(before.get("key"), BENT),
                         "打一个字母就写了键：%r" % fold(typed.get("key")))
        after = reading["letter_after"]
        self.assertEqual(channel_of_key(after.get("key"), BENT), channel_of_key(before.get("key"), BENT),
                         "打一个字母再回车就写了键：%r" % fold(after.get("key")))
        self.assertIs(appended(after), False, "打一个字母并按回车落了一格撤销：%r" % (a_checkpoint(after),))

        start = reading["range_before"]
        past = reading["range_typed"]
        text = (past.get("cell") or {}).get("text") or ""
        self.assertNotEqual(text, "130", "越界的数字被格子接受了：%r" % (text,))
        numbers = channel_of_key(past.get("key"), BENT) or []
        self.assertTrue(all(isinstance(one, int) and 0 <= one <= 127 for one in numbers),
                        "键上的四个数跑出了 0..127：%r" % (numbers,))
        landed = channel_of_key(reading["range_after"].get("key"), BENT) or []
        self.assertEqual(len(landed), 4, "回车之后没有读回四个数：%r" % (landed,))
        self.assertTrue(all(isinstance(one, int) and 0 <= one <= 127 for one in landed),
                        "回车之后键上的四个数跑出了 0..127：%r" % (landed,))
        shown = (reading["range_after"].get("cell") or {}).get("text") or ""
        self.assertEqual(shown, str(landed[0]), "回车之后格子里是 %r，而键上是 %r" % (shown, landed[0]))
        self.assertEqual([one for one in landed[1:]], (channel_of_key(start.get("key"), BENT) or [])[1:],
                         "越界那一格只该动第一个数，其余三个保持：%r" % (landed,))
        print("[T124] refusals: letter text=%r range text=%r key=%r" % (text_before, text, landed))

    def test_the_camera_key_walks_the_same_candidate_and_the_same_write(self):
        reading = self.reading
        self.assertTrue((reading.get("camera_select") or {}).get("ok"), fold(reading.get("camera_select")))
        self.assertTrue(reading.get("camera_map", {}).get("scale_x"), "相机那条曲线没有画出来：%r"
                        % (reading.get("camera_map"),))
        problems = preview_problems(reading, "camera", "distance")
        problems.extend(landing_problems(reading, "camera", "distance"))
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T124] camera: %r -> %r framing %r -> %r depth %r -> %r"
              % (channel_of_key(reading["camera_before"].get("key"), "distance"),
                 channel_of_key(reading["camera_released"].get("key"), "distance"),
                 reading["camera_before"].get("framing"), reading["camera_dragging"].get("framing"),
                 reading["camera_before"].get("depth"), reading["camera_released"].get("depth")))


    def test_a_vertical_drag_in_a_scrollable_panel_stays_on_the_plot(self):
        problems = tall_drag_problems(self.reading)
        self.assertEqual(problems, [], "\n".join(problems))
        steps = self.reading["tall_steps"]
        print("[T124] tall drag: %d steps item %r contentY %r key %r"
              % (len(steps), [step.get("item") for step in steps],
                 [(step.get("scroll") or {}).get("content_y") for step in steps],
                 channel_of_key(self.reading["tall_released"].get("key"), BENT)))

    def test_a_vertical_drag_from_a_number_cell_still_steps(self):
        problems = cell_drag_problems(self.reading)
        self.assertEqual(problems, [], "\n".join(problems))
        steps = self.reading["cell_steps"]
        print("[T124] cell drag: %d steps item %r contentY %r key %r"
              % (len(steps), [step.get("item") for step in steps],
                 [(step.get("scroll") or {}).get("content_y") for step in steps],
                 channel_of_key(self.reading["cell_after"].get("key"), BENT)))

    def test_a_vertical_drag_with_only_the_key_selected_still_lands(self):
        problems = solo_drag_problems(self.reading)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T124] solo drag: item %r contentY %r key %r"
              % ([step.get("item") for step in self.reading["solo_steps"]],
                 [(step.get("scroll") or {}).get("content_y") for step in self.reading["solo_steps"]],
                 channel_of_key(self.reading["solo_released"].get("key"), BENT)))


class TheDoctoredReadingsGoRedTest(unittest.TestCase):
    """反证只改判据这一侧的读数。"""

    def doctored(self):
        return json.loads(json.dumps(the_reading()))

    def test_a_vertical_drag_the_scroll_took_is_red(self):
        reading = self.doctored()
        reading["tall_steps"][2]["item"] = "mmdm_properties_body"
        reading["tall_steps"][2]["scroll"]["content_y"] = 60
        problems = tall_drag_problems(reading)
        self.assertTrue(problems, "被面板的滚动抢走的竖直拖动被接受了")
        print("[T124] counter-proof (a vertical drag the scroll took): %s" % problems[0][:200])

    def test_a_vertical_drag_that_froze_is_red(self):
        reading = self.doctored()
        reading["tall_steps"][3]["numbers"] = list(reading["tall_steps"][2]["numbers"])
        reading["tall_steps"][3]["draft"] = ""
        problems = tall_drag_problems(reading)
        self.assertTrue(problems, "第三步之后草稿冻住的竖直拖动被接受了")
        print("[T124] counter-proof (a vertical drag that froze): %s" % problems[0][:200])

    def test_a_vertical_drag_that_landed_another_number_is_red(self):
        reading = self.doctored()
        reading["solo_released"]["key"]["interpolation"][BENT] = [1, 2, 3, 4]
        problems = solo_drag_problems(reading)
        self.assertTrue(problems, "只选中键的竖直拖动落到别处去的读数被接受了")
        print("[T124] counter-proof (a vertical drag that landed elsewhere): %s" % problems[0][:200])

    def test_a_number_cell_drag_that_took_no_notch_is_red(self):
        reading = self.doctored()
        reading["cell_steps"][1]["key"]["interpolation"][BENT] = list(reading["cell_before"]["key"]["interpolation"][BENT])
        problems = cell_drag_problems(reading)
        self.assertTrue(problems, "数字格上一步没走的竖直拖动被接受了")
        print("[T124] counter-proof (a number cell drag that stepped nowhere): %s" % problems[0][:200])

    def test_a_preview_that_moved_nothing_is_red(self):
        reading = self.doctored()
        reading["bone_dragging"]["pose"] = list(reading["bone_before"]["pose"])
        problems = preview_problems(reading, "bone", BENT)
        self.assertTrue(problems, "拖动中间位姿没变的读数被接受了")
        print("[T124] counter-proof (a drag that moved nothing): %s" % problems[0][:200])

    def test_a_preview_that_wrote_the_key_is_red(self):
        reading = self.doctored()
        reading["bone_dragging"]["key"]["interpolation"][BENT] = list(reading["bone_target"])
        problems = preview_problems(reading, "bone", BENT)
        self.assertTrue(problems, "拖动中间键就变了的读数被接受了")
        print("[T124] counter-proof (a key written during the drag): %s" % problems[0][:200])

    def test_a_preview_that_took_an_undo_step_is_red(self):
        reading = self.doctored()
        reading["bone_dragging"]["cursor"] = (reading["bone_before"].get("cursor") or 0) + 1
        problems = preview_problems(reading, "bone", BENT)
        self.assertTrue(problems, "候选更新进了一格撤销的读数被接受了")
        print("[T124] counter-proof (a candidate in the history): %s" % problems[0][:200])

    def test_a_preview_that_dropped_the_draft_is_red(self):
        reading = self.doctored()
        reading["bone_dragging"]["curve"]["curve"]["draft"] = ""
        problems = preview_problems(reading, "bone", BENT)
        self.assertTrue(problems, "拖动中间草稿丢了的读数被接受了")
        print("[T124] counter-proof (a refresh that overwrote the draft): %s" % problems[0][:200])

    def test_a_release_that_landed_another_number_is_red(self):
        reading = self.doctored()
        reading["bone_released"]["key"]["interpolation"][BENT] = [1, 2, 3, 4]
        problems = landing_problems(reading, "bone", BENT)
        self.assertTrue(problems, "落键落到别处去的读数被接受了")
        print("[T124] counter-proof (a release that landed elsewhere): %s" % problems[0][:200])

    def test_a_release_that_kept_the_block_or_the_draft_is_red(self):
        reading = self.doctored()
        reading["bone_released"]["key"]["interpolation_from_file"] = True
        problems = landing_problems(reading, "bone", BENT)
        self.assertTrue(problems, "写了一条曲线却说文件块位还在的读数被接受了")
        reading = self.doctored()
        reading["bone_released"]["curve"]["curve"]["draft"] = "drag"
        problems = landing_problems(reading, "bone", BENT)
        self.assertTrue(problems, "松开之后候选还挂着的读数被接受了")
        print("[T124] counter-proof (a block or a draft left behind): %s" % problems[0][:200])

    def test_an_undo_that_did_not_come_back_is_red(self):
        reading = self.doctored()
        reading["bone_undone"]["key"] = json.loads(json.dumps(reading["bone_released"]["key"]))
        problems = landing_problems(reading, "bone", BENT)
        self.assertTrue(problems, "撤销一次没回到拖动前的读数被接受了")
        print("[T124] counter-proof (an undo that came back nowhere): %s" % problems[0][:200])

    def test_a_cancelled_drag_that_wrote_the_key_is_red(self):
        reading = self.doctored()
        reading["bone_outside_released"]["key"]["interpolation"][BENT] = list(reading["bone_target"])
        problems = cancelled_problems(reading, "bone_outside_released")
        self.assertTrue(problems, "拖出图外却写了键的读数被接受了")
        print("[T124] counter-proof (a cancelled drag that wrote): %s" % problems[0][:200])


if __name__ == "__main__":
    unittest.main(verbosity=2)
