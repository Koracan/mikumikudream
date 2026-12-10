#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块只起一扇窗口（离屏平台）：属性面板的七格与那行字、曲线段落、时间视图的删除与视口标记都只在进程里。
"""票 03：编辑器看见的是一根骨。

选中一个控制器，属性面板给与骨相同的七格：读这一帧的值、键入一个数举候选、回车落笔、Esc 与切帧丢掉候选；写入带旋转，
于是链的目标朝向第一次可写。时间视图的 Delete 删得掉控制器键，撤销带回它。曲线段落对控制器键可用，四条曲线可拖可键入，
回车写进同一条键。结构视图的控制器行与骨行同一个标签，视口里它的标记与可平移的骨同一个形状，面板那行字只差名字。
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

TMP = tmp_root.tmp_dir("t150-the-editor-sees-a-bone")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
ARMS = os.path.join(FIXTURES, "arms-without-ik.pmx")
GOAL = "left_arm_ik"
WRIST = "左手首"
GOAL_ROW = "controller:0"
WRIST_ROW = "bone:8"
PREV = 0
LAST = 100
BETWEEN = 50
NEXT = 51
#: 两键之间的一帧：曲线草稿改的是这一段，所以这一帧的位姿要跟着草稿走。
IN_SEGMENT = 75
#: 键入七格里的数：它只是候选，落笔之后键上就是它。
TYPED_X = 1.5
#: 键入旋转格里的数：候选上原样站着，落盘之后读回的是同一个旋转（单位化的写法）。
TYPED_RZ = 0.4
#: 曲线格键入的那个数：落在第一个通道的 x1 上。
TYPED_X1 = 30
MARK = "[T150] "

SCRIPT = face_prelude() + """
import json
import math

import mmdm
from mmdm import ui

GOAL = __GOAL__
WRIST = __WRIST__
GOAL_ROW = __GOAL_ROW__
WRIST_ROW = __WRIST_ROW__
PREV = __PREV__
LAST = __LAST__
BETWEEN = __BETWEEN__
NEXT = __NEXT__
IN_SEGMENT = __IN_SEGMENT__
TYPED_X = __TYPED_X__
TYPED_RZ = __TYPED_RZ__
TYPED_X1 = __TYPED_X1__


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": True, "data": answer.get("data"), "error": answer.get("error") or ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None, "text": str(exc)[:600],
                "error": (held or {}).get("error") if isinstance(held, dict) else None}


def checkpoint(label):
    return call("push_checkpoint", label=label)


def pose():
    return (call("properties")["data"] or {}).get("pose") or {}


def panel():
    ui.refresh_widgets()
    return face.data("widgets").get("properties") or {}


def the_cells(**typed):
    \"\"\"The seven numbers the panel shows, with the ones given typed into their cell.

    A hand types into one cell, and the call that holds a pose reads the seven the cells stand on.\"\"\"
    cells = {one.get("component"): one.get("value") for one in (panel().get("values") or [])}
    cells.update(typed)
    return cells


def curve():
    ui.refresh_widgets()
    shot = face.data("widgets").get("curve") or {}
    return dict(shot, draft=a_draft(shot))


def a_draft(shot):
    #   A draft is the section showing numbers of its own: the four it shows are not the four of the key it addresses.
    if shot.get("visible") is not True or shot.get("subject") not in ("bone", "camera"):
        return False
    frame = shot.get("key_frame")
    if shot.get("subject") == "bone":
        key = call("motion_key", name=GOAL, frame=frame)["data"]
    else:
        key = call("camera_key", frame=frame)["data"]
    four = ((key or {}).get("interpolation") or {}).get(shot.get("active"))
    return [shot.get(one) for one in ("x1", "y1", "x2", "y2")] != (four or [])


def key_of(name, frame):
    return call("motion_key", name=name, frame=frame)["data"] or {}


def row_of(identity):
    for row in (call("row_model")["data"] or {}).get("rows") or []:
        if row.get("identity") == identity:
            return {one: row.get(one) for one in ("identity", "kind", "name", "key_frames")}
    return {}


def cells_of(shot):
    return {one.get("component"): one for one in shot.get("values") or []}


def world_of(bone):
    path = __TMP__ + "/bones-at-the-frame.jsonl"
    answer = call("dump_bones", output=path)
    if not answer.get("ok"):
        return []
    for line in open(path, encoding="utf-8"):
        record = json.loads(line)
        if record.get("bone") == bone:
            return record.get("m") or []
    return []


def head_of(m):
    \"\"\"The point a world matrix carries: the last column of the four-by-four the bones are read in.\"\"\"
    if len(m) != 16:
        return []
    return [m[3], m[7], m[11]]


def turn_of(m):
    \"\"\"The rotation a world matrix carries, as the four numbers a rotation is read in.\"\"\"
    if len(m) != 16:
        return []
    trace = m[0] + m[5] + m[10]
    w = math.sqrt(max(0.0, 1.0 + trace)) / 2.0
    if w < 1e-9:
        return []
    return [(m[9] - m[6]) / (4.0 * w), (m[2] - m[8]) / (4.0 * w), (m[1] - m[4]) / (4.0 * w), w]


def press(x, y):
    return ui.pointer(at="%.6f,%.6f" % (x, y), phase="press", button="left")


def move(x, y):
    return ui.pointer(at="%.6f,%.6f" % (x, y), phase="move", button="left", held=True)


def release(x, y):
    return ui.pointer(at="%.6f,%.6f" % (x, y), phase="release", button="left")


def structure_rows():
    \"\"\"The rows the structure view has drawn, as [name, kind, keys] per line, read off the items themselves.\"\"\"
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQuick import QQuickWindow

    def walk(item):
        yield item
        for child in item.childItems():
            yield from walk(child)

    for window in QGuiApplication.allWindows():
        if not isinstance(window, QQuickWindow):
            continue
        for item in walk(window.contentItem()):
            if item.objectName() != "mmdm_structure_tree":
                continue
            lines = {}
            for drawn in walk(item):
                text = drawn.property("text")
                if not isinstance(text, str) or not text:
                    continue
                corner = drawn.mapToScene(QPointF(0.0, 0.0))
                lines.setdefault(round(corner.y()), []).append((corner.x(), text))
            return [[text for _, text in sorted(line)] for _, line in sorted(lines.items())]
    return []


def folded_indicators():
    \"\"\"The centres of the expand symbols the tree draws on rows that still stand folded, top to bottom.\"\"\"
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQuick import QQuickWindow

    def walk(item):
        yield item
        for child in item.childItems():
            yield from walk(child)

    out = []
    for window in QGuiApplication.allWindows():
        if not isinstance(window, QQuickWindow):
            continue
        for item in walk(window.contentItem()):
            if item.objectName() != "mmdm_structure_indicator" or not item.isVisible():
                continue
            chevrons = [one for one in item.childItems() if one.property("pointsDown") is not None]
            if not chevrons or chevrons[0].property("pointsDown"):
                continue
            corner = item.mapToScene(QPointF(item.width() / 2.0, item.height() / 2.0))
            out.append([corner.x(), corner.y()])
    return sorted(out, key=lambda one: one[1])


def open_every_group():
    \"\"\"Open every group row: the panel opens with the model rows alone, so a folded group's rows are not drawn.

    A group row opens when its expand symbol is pressed, which is what a person presses: one press per pass, because
    the rows a fold adds move every symbol below it. A tree taller than the panel is walked with the keys the panel
    itself takes, and the walk starts over from the top because the two readings below are the tree's two ends.\"\"\"
    face.data("window_focus", widget="mmdm_structure_tree")
    walked = 0
    for _ in range(60):
        if not (face.data("structure_view").get("folded") or []):
            break
        drawn = folded_indicators()
        if drawn:
            at = "%.3f,%.3f" % (drawn[0][0], drawn[0][1])
            ui.pointer(at=at, phase="move")
            ui.pointer(at=at, phase="press", button="left")
            ui.pointer(at=at, phase="release", button="left")
            walked = 0
        elif walked < 6:
            walked += 1
            face.data("window_focus", widget="mmdm_structure_tree")
            ui.press_key(key="pagedown")
        else:
            break
        let_the_tree_draw()
    ui.press_key(key="home")
    let_the_tree_draw()


def let_the_tree_draw():
    \"\"\"The rows a fold just added stand on the next beat of the scene, so hand it a few before reading them.\"\"\"
    from PySide6.QtCore import QCoreApplication
    ui.refresh_widgets()
    for _ in range(4):
        QCoreApplication.processEvents()


def report():
    out = {}
    call("new_project")
    call("add_model", path=__ARMS__)
    call("select_row", row="model:0")
    call("motion_set_key", name=GOAL, frame=PREV, translation=[0.0, 0.0, 0.0])
    call("motion_set_key", name=GOAL, frame=LAST, translation=[0.0, 0.0, 1.0])
    call("select_row", row=GOAL_ROW)
    call("set_frame", frame=BETWEEN)
    ui.refresh_widgets()
    call("beat", width=ui.viewport_canvas()[0], height=ui.viewport_canvas()[1])

    out["pose_before"] = pose()
    out["panel_before"] = panel()
    out["wrist_before"] = head_of(world_of(WRIST))
    out["typing"] = call("hold_pose", confirming=False, **the_cells(px=TYPED_X))
    out["pose_held"] = pose()
    out["wrist_held"] = head_of(world_of(WRIST))
    out["undo_held"] = {one: (call("state")["data"] or {}).get(one) for one in ("undo_depth", "undo_cursor")}
    face.data("window_focus", widget="mmdm_viewport")
    out["return"] = ui.press_key(key="return")
    out["key_after_return"] = key_of(GOAL, BETWEEN)
    out["pose_after_return"] = pose()
    out["panel_after_return"] = panel()
    out["wrist_rotation_before"] = turn_of(world_of(WRIST))

    out["rotation_typing"] = call("hold_pose", confirming=False, **the_cells(rz=TYPED_RZ))
    out["pose_rotation_held"] = pose()
    face.data("window_focus", widget="mmdm_viewport")
    out["rotation_return"] = ui.press_key(key="return")
    out["key_rotation"] = key_of(GOAL, BETWEEN)
    out["pose_rotation_after"] = pose()
    out["wrist_rotation"] = turn_of(world_of(WRIST))
    out["chain"] = [one for one in (call("ik_chains")["data"] or {}).get("chains") or []
                    if one.get("name") == GOAL]

    call("hold_pose", confirming=False, **the_cells(px=9.0))
    out["pose_escape_held"] = pose()
    face.data("window_focus", widget="mmdm_viewport")
    out["escape"] = ui.press_key(key="escape")
    ui.refresh_widgets()
    out["pose_after_escape"] = pose()

    call("hold_pose", confirming=False, **the_cells(px=7.0))
    call("set_frame", frame=NEXT)
    ui.refresh_widgets()
    call("beat", width=ui.viewport_canvas()[0], height=ui.viewport_canvas()[1])
    out["pose_other_frame"] = pose()
    out["key_between_still"] = key_of(GOAL, BETWEEN)

    call("select_row", row=WRIST_ROW)
    call("set_frame", frame=BETWEEN)
    out["bone_line"] = panel().get("pose_line")
    call("select_row", row=GOAL_ROW)
    out["controller_line"] = panel().get("pose_line")

    call("select_key", row=GOAL_ROW, frame=LAST)
    shot = curve()
    out["curve_before"] = {one: shot.get(one) for one in ("visible", "editable", "row", "name", "key_frame",
                                                          "previous_key_frame", "channels", "x1", "y1", "x2", "y2",
                                                          "title", "problem")}
    out["curve_cell_click"] = face.data("window_focus", widget="mmdm_prop_curve_x1")
    for char in str(TYPED_X1):
        ui.press_key(key=char)
    out["curve_typing"] = {"draft": curve().get("draft"), "x1": curve().get("x1"), "key": key_of(GOAL, LAST)}
    out["curve_return"] = ui.press_key(key="return")
    out["key_after_curve"] = key_of(GOAL, LAST)
    out["curve_after"] = {one: curve().get(one) for one in ("x1", "y1", "x2", "y2", "draft", "problem")}

    shot = curve()
    one = shot.get("point1") or {}
    out["curve_drag_start"] = [one.get("x"), one.get("y")]
    if one.get("x"):
        #   草稿改的是这一段的插值，所以立在两键之间的那一帧读到的位姿要跟着草稿走，而键自己的四个数不动。
        call("set_frame", frame=IN_SEGMENT)
        ui.refresh_widgets()
        call("beat", width=ui.viewport_canvas()[0], height=ui.viewport_canvas()[1])
        out["preview_before"] = {"pose": pose(), "wrist": head_of(world_of(WRIST)), "key": key_of(GOAL, LAST)}
        press(one.get("x"), one.get("y"))
        move(one.get("x") + 14.0, one.get("y") + 20.0)
        call("beat", width=ui.viewport_canvas()[0], height=ui.viewport_canvas()[1])
        out["curve_dragging"] = {"draft": curve().get("draft"), "x1": curve().get("x1"), "y1": curve().get("y1"),
                                 "key": key_of(GOAL, LAST), "pose": pose(),
                                 "wrist": head_of(world_of(WRIST))}
        release(one.get("x") + 14.0, one.get("y") + 20.0)
        out["key_after_drag"] = key_of(GOAL, LAST)
        out["curve_dragged"] = {one: curve().get(one) for one in ("x1", "y1", "x2", "y2", "draft", "problem")}

    out["select_key"] = call("select_key", row=GOAL_ROW, frame=BETWEEN)
    out["delete_key"] = checkpoint("before the delete")
    out["delete_before"] = {"row": row_of(GOAL_ROW), "key": key_of(GOAL, BETWEEN)}
    out["delete"] = call("delete_key")
    out["delete_after"] = {"row": row_of(GOAL_ROW), "key": key_of(GOAL, BETWEEN)}
    out["undo"] = checkpoint("after the delete")
    out["undo_answer"] = call("undo")
    out["undo_after"] = {"row": row_of(GOAL_ROW), "key": key_of(GOAL, BETWEEN)}

    ui.refresh_widgets()
    open_every_group()
    out["structure_rows_top"] = structure_rows()
    face.data("window_focus", widget="mmdm_structure_tree")
    ui.press_key(key="end")
    let_the_tree_draw()
    out["structure_rows_end"] = structure_rows()

    call("set_frame", frame=PREV)
    call("motion_set_key", name=GOAL, frame=PREV, translation=[2.0, 0.0, 0.0])
    ui.refresh_widgets()
    call("beat", width=ui.viewport_canvas()[0], height=ui.viewport_canvas()[1])
    handles = call("handles", width=716, height=540)["data"]
    pivot = (handles.get("translate") or {}).get("pivot_screen") or []
    out["marker_pivot"] = pivot
    if len(pivot) == 2:
        picked = call("pick", x=pivot[0], y=pivot[1], width=716, height=540)["data"]
        out["marker"] = {one: picked.get(one) for one in ("hit", "handle", "shape", "bone", "bone_name",
                                                          "controller", "hits")}
    #   选中它的第二条路：视口里那一个标记。先把选择清空（同一行再点一次是取消选中），再按标记自己那一点。
    viewport = [one for one in face.data("widgets").get("roster") or []
                if one.get("name") == "mmdm_viewport"]
    call("select_row", row=GOAL_ROW, mode="remove")
    ui.refresh_widgets()
    out["cleared_pose"] = pose()
    if len(pivot) == 2 and viewport:
        x = viewport[0].get("x", 0) + pivot[0]
        y = viewport[0].get("y", 0) + pivot[1]
        out["marker_point"] = [x, y]
        ui.pointer(at="%.3f,%.3f" % (x, y), phase="move")
        ui.pointer(at="%.3f,%.3f" % (x, y), phase="press", button="left")
        ui.pointer(at="%.3f,%.3f" % (x, y), phase="release", button="left")
        ui.refresh_widgets()
        out["marker_pose"] = pose()
        out["marker_line"] = panel().get("pose_line")
    print(__MARK__ + json.dumps(out, ensure_ascii=False, default=str))
    return out


report()
"""


def script_of():
    body = SCRIPT
    for token, value in (("__GOAL__", repr(GOAL)), ("__WRIST__", repr(WRIST)),
                         ("__GOAL_ROW__", repr(GOAL_ROW)), ("__WRIST_ROW__", repr(WRIST_ROW)),
                         ("__PREV__", str(PREV)), ("__LAST__", str(LAST)), ("__BETWEEN__", str(BETWEEN)),
                         ("__NEXT__", str(NEXT)), ("__IN_SEGMENT__", str(IN_SEGMENT)),
                         ("__TYPED_X__", repr(TYPED_X)),
                         ("__TYPED_RZ__", repr(TYPED_RZ)), ("__TYPED_X1__", str(TYPED_X1)),
                         ("__ARMS__", repr(ARMS)), ("__TMP__", repr(TMP)), ("__MARK__", repr(MARK))):
        body = body.replace(token, value)
    return body


def fold(text, limit=900):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


_ARMS = {}


def the_arm():
    if "run" in _ARMS:
        return _ARMS["run"]
    os.makedirs(TMP, exist_ok=True)
    window = Port(label="t150-window")
    if window.port is None:
        raise AssertionError("the window opened no control port at all: %s" % fold("\n".join(window.lines[-20:])))
    try:
        answer = run_code(window.port, script_of())
        if answer.get("status") != "ok":
            raise AssertionError("the window script did not run: %s" % fold(json.dumps(answer)))
        block = None
        for line in (answer.get("stdout") or "").splitlines():
            if line.startswith(MARK):
                block = json.loads(line[len(MARK):])
        if block is None:
            raise AssertionError("the window script printed no reading line: %s" % fold(json.dumps(answer)))
        block["lines"] = list(window.lines)
    finally:
        window.close()
    _ARMS["run"] = block
    return block


def close(left, right, tolerance=1.0e-4):
    return abs(float(left) - float(right)) <= tolerance


def cells_of(shot):
    return {one.get("component"): one for one in shot.get("values") or []}


def unit(four):
    norm = math.sqrt(sum(one * one for one in four)) or 1.0
    return [one / norm for one in four]


def the_seven_cells_problems(reading):
    problems = []
    before = reading.get("pose_before") or {}
    if before.get("ok") is not True:
        return ["选中控制器时那七格没有答案：%r" % (fold(json.dumps(before, ensure_ascii=False)),)]
    if before.get("bone_name") != GOAL:
        problems.append("那七格属于 %r，而不是选中的控制器 %r" % (before.get("bone_name"), GOAL))
    if not (before.get("can_translate") and before.get("can_rotate")):
        problems.append("控制器的两半都该可写，读数说 %r" % (before,))
    panel_before = reading.get("panel_before") or {}
    cells = cells_of(panel_before)
    if sorted(cells) != ["px", "py", "pz", "rw", "rx", "ry", "rz"]:
        problems.append("面板上的格子是 %r，而不是那七格" % (sorted(cells),))
    elif not all(cells[one].get("enabled") for one in cells):
        problems.append("有格子不能键入：%r" % (cells,))
    else:
        wanted = [before.get("translation", [0, 0, 0])[0]]
        if not close(cells["px"].get("value"), wanted[0]):
            problems.append("面板 px 是 %r，而这一帧读到的值是 %r" % (cells["px"].get("value"), wanted[0]))
    if not (panel_before.get("visible") or {}).get("transform"):
        problems.append("选中控制器时没有属性页：%r" % (panel_before.get("visible"),))
    held = reading.get("pose_held") or {}
    if not close(held.get("translation", [0, 0, 0])[0], TYPED_X):
        problems.append("键入 %r 之后那七格读的是 %r：候选没有进这一格"
                        % (TYPED_X, held.get("translation")))
    if reading.get("wrist_before") == reading.get("wrist_held"):
        problems.append("键入一个数之后画面没有跟着动：腕的世界位置前后都是 %r"
                        % (reading.get("wrist_held"),))
    return problems


def the_return_problems(reading):
    problems = []
    held = reading.get("pose_held") or {}
    key = reading.get("key_after_return") or {}
    after = reading.get("pose_after_return") or {}
    if key.get("found") is not True:
        return ["回车没有在控制器那一行写下键：%r" % (fold(json.dumps(key, ensure_ascii=False)),)]
    if not close(key.get("translation", [0, 0, 0])[0], TYPED_X):
        problems.append("回车之后键上的平移是 %r，而不是候选上的 %r" % (key.get("translation"), TYPED_X))
    if not close(after.get("translation", [0, 0, 0])[0], TYPED_X):
        problems.append("回车之后那七格读的是 %r，而不是 %r" % (after.get("translation"), TYPED_X))
    cells = cells_of(reading.get("panel_after_return") or {})
    if "px" in cells and not close(cells["px"].get("value"), TYPED_X):
        problems.append("回车之后面板 px 是 %r，而不是 %r" % (cells["px"].get("value"), TYPED_X))
    if reading.get("typing", {}).get("ok") is not True:
        problems.append("键入那一格被拒绝了：%r" % (fold(json.dumps(reading.get("typing"), ensure_ascii=False)),))
    if held.get("ok") is not True:
        problems.append("举着候选时那七格没有答案：%r" % (held,))
    return problems


def the_candidate_dropping_problems(reading):
    problems = []
    after_escape = reading.get("pose_after_escape") or {}
    if not close(after_escape.get("translation", [0, 0, 0])[0], TYPED_X):
        problems.append("Esc 之后那七格还是候选取的数：%r" % (after_escape.get("translation"),))
    key = reading.get("key_between_still") or {}
    if not close(key.get("translation", [0, 0, 0])[0], TYPED_X):
        problems.append("Esc 与切帧都不该动键：%r" % (key.get("translation"),))
    other = reading.get("pose_other_frame") or {}
    typed_but_dropped = other.get("translation", [0, 0, 0])[0]
    if close(typed_but_dropped, 7.0):
        problems.append("切帧之后候选还挂着：第 %d 帧读的是 %r" % (NEXT, typed_but_dropped))
    if other.get("frame") != NEXT:
        problems.append("切帧之后读数停在第 %r 帧" % (other.get("frame"),))
    return problems


def the_rotation_problems(reading):
    problems = []
    key = reading.get("key_rotation") or {}
    rotation = key.get("rotation") or []
    if len(rotation) != 4 or not close(rotation[2], TYPED_RZ):
        problems.append("回车之后键上的旋转是 %r，而不是键入的 rz=%r" % (rotation, TYPED_RZ))
        return problems
    #   The goal's orientation as the properties reading shows it: the typed rotation, in its unit spelling (a key keeps
    #   the four numbers it was given, and the reading speaks the rotation they mean).
    shown = (reading.get("pose_rotation_after") or {}).get("rotation") or []
    wanted = unit(rotation)
    if len(shown) != 4 or not all(close(one, two) for one, two in zip(shown, wanted)):
        problems.append("那七格读到的目标朝向是 %r，而不是键入的那个旋转 %r" % (shown, wanted))
    chain = (reading.get("chain") or [{}])[0]
    if chain.get("driven") is not True:
        problems.append("写下目标之后这条链在这一帧没被驱动：%r" % (fold(json.dumps(chain, ensure_ascii=False)),))
    #   And it reaches the picture: the wrist is turned by it, so the world orientation it carries is no longer the one
    #   the same goal held with an identity rotation - the arm's own reach is the same on both sides.
    before = reading.get("wrist_rotation_before") or []
    after = reading.get("wrist_rotation") or []
    if len(after) != 4 or not all(close(one, two) for one, two in zip(before, after)):
        return problems
    problems.append("写下旋转之后腕的世界朝向还是 %r：朝向没有进画面" % (after,))
    return problems


def the_sentence_problems(reading):
    problems = []
    bone = reading.get("bone_line") or ""
    controller = reading.get("controller_line") or ""
    if not bone or not controller:
        return ["面板那行字读空了：骨 %r / 控制器 %r" % (bone, controller)]
    if bone.replace(WRIST, "@") != controller.replace(GOAL, "@"):
        problems.append("骨与控制器那行字不只是名字不同：%r / %r" % (bone, controller))
    for word in ("controller", "控制器"):
        if word in controller:
            problems.append("控制器那行字里出现了 %r：%r" % (word, controller))
    return problems


def the_curve_problems(reading):
    problems = []
    before = reading.get("curve_before") or {}
    if before.get("visible") is not True or before.get("editable") is not True:
        return ["控制器键上没有曲线段落：%r" % (fold(json.dumps(before, ensure_ascii=False)),)]
    if before.get("channels") != 4:
        problems.append("曲线段落上的通道是 %r，而不是四条" % (before.get("channels"),))
    if (reading.get("curve_cell_click") or {}).get("focus") != "mmdm_prop_curve_x1":
        problems.append("点第一个数的格子，键盘落到了 %r" % ((reading.get("curve_cell_click") or {}).get("focus"),))
    typed = reading.get("curve_typing") or {}
    if not typed.get("draft"):
        problems.append("键入期间那一段没有举着草稿：%r" % (typed.get("draft"),))
    if (typed.get("key") or {}).get("interpolation", {}).get("translation_x", [None])[0] == TYPED_X1:
        problems.append("键入期间键自己就被写了一个数：%r" % (typed.get("key"),))
    landed = (reading.get("key_after_curve") or {}).get("interpolation") or {}
    if (landed.get("translation_x") or [])[:1] != [TYPED_X1]:
        problems.append("回车之后同一条键上的第一个数是 %r，而不是键入的 %r"
                        % ((landed.get("translation_x") or [])[:1], TYPED_X1))
    after = reading.get("curve_after") or {}
    if after.get("x1") != TYPED_X1:
        problems.append("回车之后段落上读回的第一个数是 %r，而不是 %r" % (after.get("x1"), TYPED_X1))
    dragging = reading.get("curve_dragging") or {}
    if not dragging.get("draft"):
        problems.append("拖动期间那一段没有举着草稿：%r" % (dragging.get("draft"),))
    if (dragging.get("key") or {}).get("interpolation", {}).get("translation_x", [None])[0] == dragging.get("x1"):
        problems.append("拖动期间键自己就被写了：%r" % (dragging.get("key"),))
    problems.extend(the_preview_problems(reading))
    dragged = (reading.get("key_after_drag") or {}).get("interpolation") or {}
    if (dragged.get("translation_x") or [None])[0] == TYPED_X1:
        problems.append("松开之后键上的第一个数还是 %r：拖动没有落键" % (TYPED_X1,))
    return problems


def the_preview_problems(reading):
    """段内那一帧：草稿在手里的时候位姿跟着它走，键自己的四个数一个都没动。"""
    before = reading.get("preview_before") or {}
    held = reading.get("curve_dragging") or {}
    was = before.get("pose") or {}
    now = held.get("pose") or {}
    if was.get("ok") is not True or now.get("ok") is not True:
        return ["段内第 %d 帧的位姿读不出来：%r / %r" % (IN_SEGMENT, was, now)]
    problems = []
    if now.get("translation") == was.get("translation"):
        problems.append("举着草稿时段内第 %d 帧的位姿还是 %r：画面没有跟着草稿走"
                        % (IN_SEGMENT, was.get("translation")))
    if before.get("wrist") and before.get("wrist") == held.get("wrist"):
        problems.append("举着草稿时腕还站在 %r：画面没有跟着草稿走" % (held.get("wrist"),))
    if (held.get("key") or {}).get("interpolation") != (before.get("key") or {}).get("interpolation"):
        problems.append("举着草稿时键自己的四个数就变了：%r -> %r"
                        % ((before.get("key") or {}).get("interpolation"),
                           (held.get("key") or {}).get("interpolation")))
    return problems


def the_delete_problems(reading):
    problems = []
    if ((reading.get("delete") or {}).get("data") or {}).get("keys") != 1:
        problems.append("时间视图的 Delete 没有删掉选中的那一条键：%r" % (reading.get("delete"),))
    after = reading.get("delete_after") or {}
    if (after.get("key") or {}).get("found") is not False:
        problems.append("删除之后第 %d 帧的控制器键还在：%r" % (BETWEEN, after.get("key")))
    if BETWEEN in ((after.get("row") or {}).get("key_frames") or []):
        problems.append("删除之后那一行还写着第 %d 帧有键：%r" % (BETWEEN, after.get("row")))
    if (reading.get("undo_answer") or {}).get("ok") is not True:
        return ["撤销被拒绝了：%r" % (fold(json.dumps(reading.get("undo_answer"), ensure_ascii=False)),)]
    back = reading.get("undo_after") or {}
    if (back.get("key") or {}).get("found") is not True:
        problems.append("撤销之后那条键没有回来：%r" % (back.get("key"),))
    if BETWEEN not in ((back.get("row") or {}).get("key_frames") or []):
        problems.append("撤销之后那一行没有写着第 %d 帧：%r" % (BETWEEN, back.get("row")))
    return problems


def the_label_problems(reading):
    problems = []
    top = [line for line in reading.get("structure_rows_top") or [] if len(line) >= 2]
    bottom = [line for line in reading.get("structure_rows_end") or [] if len(line) >= 2]
    bone_labels = {line[0]: line[1] for line in top}
    controller_labels = {line[0]: line[1] for line in bottom}
    bone = bone_labels.get(WRIST)
    controller = controller_labels.get(GOAL)
    if bone is None:
        return ["结构视图里没有画出一根骨的行（%r）：%r" % (WRIST, top[:6])]
    if controller is None:
        return ["结构视图滚到底也没有画出控制器 %r 的行：%r" % (GOAL, bottom[-6:])]
    if bone != controller:
        problems.append("控制器行的标签是 %r，骨行的是 %r" % (controller, bone))
    return problems


def the_marker_problems(reading):
    problems = []
    marker = reading.get("marker") or {}
    if marker.get("hit") is not True:
        return ["视口里控制器站立的那一点上没有任何标记：%r" % (marker,)]
    if marker.get("controller") != GOAL:
        problems.append("那一点上的标记是 %r，而不是控制器 %r"
                        % (marker.get("controller") or marker.get("bone_name"), GOAL))
    if marker.get("shape") != "square":
        problems.append("控制器的标记形状是 %r，而可平移的骨是方" % (marker.get("shape"),))
    #   And the marker is a way of selecting it: a press on that very pixel hands the panel the same seven cells.
    if (reading.get("cleared_pose") or {}).get("ok") is not False:
        problems.append("取消选中之后那七格还有答案：%r" % (reading.get("cleared_pose"),))
    pressed = reading.get("marker_pose") or {}
    if pressed.get("ok") is not True or pressed.get("bone_name") != GOAL:
        problems.append("按在标记上之后那七格属于 %r（ok=%r），而不是 %r"
                        % (pressed.get("bone_name"), pressed.get("ok"), GOAL))
    elif GOAL not in (reading.get("marker_line") or ""):
        problems.append("按在标记上之后那行字没有点名 %r：%r" % (GOAL, reading.get("marker_line")))
    return problems


class TheEditorSeesABoneTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reading = the_arm()

    def test_the_seven_cells_are_this_frames_value_and_a_typed_number_reaches_the_picture(self):
        problems = the_seven_cells_problems(self.reading)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T150] cells: %r" % ((self.reading.get("pose_before") or {}).get("translation"),))

    def test_one_return_lands_the_candidate_and_no_cell_alone_writes_a_key(self):
        problems = the_return_problems(self.reading)
        problems += the_candidate_dropping_problems(self.reading)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T150] return: %r escapes to %r"
              % ((self.reading.get("key_after_return") or {}).get("translation"),
                 (self.reading.get("pose_after_escape") or {}).get("translation")))

    def test_a_rotation_cell_writes_the_goal_orientation(self):
        problems = the_rotation_problems(self.reading)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T150] rotation: key %r / wrist %r"
              % ((self.reading.get("key_rotation") or {}).get("rotation"), self.reading.get("wrist_rotation")))

    def test_a_controller_key_carries_the_curves_of_the_section(self):
        problems = the_curve_problems(self.reading)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T150] curve: %r -> %r"
              % ((self.reading.get("curve_before") or {}).get("x1"),
                 (self.reading.get("key_after_drag") or {}).get("interpolation")))

    def test_the_time_view_delete_takes_a_controller_key_and_undo_brings_it_back(self):
        problems = the_delete_problems(self.reading)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T150] delete: %r -> %r"
              % ((self.reading.get("delete_before") or {}).get("row"),
                 (self.reading.get("undo_after") or {}).get("row")))

    def test_a_controller_speaks_the_bones_sentence_and_is_labelled_like_one(self):
        problems = the_sentence_problems(self.reading) + the_label_problems(self.reading)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T150] sentences: %r / %r"
              % (self.reading.get("bone_line"), self.reading.get("controller_line")))

    def test_the_viewport_draws_it_with_the_translatable_bones_marker(self):
        problems = the_marker_problems(self.reading)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T150] marker: %r" % (self.reading.get("marker"),))


if __name__ == "__main__":
    unittest.main(verbosity=2)
