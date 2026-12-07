#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 这一整个模块只判一扇真窗口里的手感：回车、焦点与一格的字。
"""回车收格并让出键盘；帧盒跟着会话；视口里的回车仍然写键；窗口启动没有 QML 接线警告。

一条控制端口带完整串：一扇窗口、一份会话、三次按键与一次点格，因为这些格子与它们落地的那次 publish 属于同一扇窗口。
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

import tmp_root                                               # noqa: E402
from control_port_support import Port, run_code                # noqa: E402

TMP = tmp_root.tmp_dir("t489-the-return-key-closes-the-box")
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
BONE = "\u652f\u70b9"
FRAME_BOX = "mmdm_time_view_frame"
#: 一格字里打进去的数：它落成当前帧，而键一个都不该被它写出来。
TYPED_FRAME = 100
#: 会话自己走到的那一帧：帧盒让出键盘之后就该写它，而不是写回上面那个数。
MOVED_FRAME = 110
#: 视口里那一回车的落点：键写在它上面。
VIEWPORT_FRAME = 60
MARK = "[T489] "

SCRIPT = """
import json
import os

import mmdm


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": True, "data": answer.get("data"), "error": answer.get("error") or ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None, "text": str(exc)[:300],
                "error": (held or {}).get("error") if isinstance(held, dict) else None}


def state():
    return call("state")["data"] or {}


def timeline():
    return call("timeline")["data"] or {}


def focus():
    return (call("window")["data"] or {}).get("focus")


def a_widget(name):
    for item in (call("widgets")["data"] or {}).get("roster", []):
        if item.get("name") == name:
            return item
    return None


def typed(text):
    for char in text:
        call("window_key", key=char)


def pose_cell_boxes():
    '''面板上那七格里能打字的那几格的盒子：读数说哪几格可打字，盒子就说它在哪。'''
    scene = call("widgets")["data"] or {}
    editable = set(one.get("component") for one in ((scene.get("properties") or {}).get("values") or [])
                   if one.get("enabled"))
    return [one for one in (scene.get("properties_scroll") or {}).get("cells") or []
            if one.get("component") in editable and one.get("visible")]


def toasts():
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQuick import QQuickWindow

    def walk(item):
        yield item
        for child in item.childItems():
            yield from walk(child)

    rows = []
    for window in QGuiApplication.allWindows():
        if not isinstance(window, QQuickWindow):
            continue
        for item in walk(window.contentItem()):
            name = item.objectName()
            if name.startswith("mmdm_toast_") and not name.startswith("mmdm_toastkind_"):
                rows.append([one for one in (cell.property("text") for cell in walk(item))
                             if isinstance(one, str) and one])
    return rows


call("new_project")
call("new_project")
call("add_model", path=__MODEL__)
call("select_row", row="model:0")
call("motion_set_key", name=__BONE__, frame=0, translation=[0.0, 0.0, 0.0])
call("refresh_widgets")

out = {"keys_before": timeline().get("max_key_frame")}

# 当前帧那一格：打一个数、回车。会话要走到那一帧，键盘要离开这一格，而且一个键都不该被写出来。
call("window_focus", widget=__FRAME_BOX__)
typed(str(__TYPED_FRAME__))
out["toasts_before_return"] = toasts()
out["frame_return"] = call("window_key", key="return")
call("refresh_widgets")
out["toasts_after_return"] = toasts()
out["frame_box"] = {"frame": state().get("frame"), "focus": focus(), "keys": timeline().get("max_key_frame")}

# 会话自己走到另一帧，再点回那一格直接回车：格子里的字该是会话那一帧，不是上一回打进去的数。
call("set_frame", frame=__MOVED_FRAME__)
call("refresh_widgets")
call("window_focus", widget=__FRAME_BOX__)
call("refresh_widgets")
out["second_return"] = call("window_key", key="return")
call("refresh_widgets")
out["follows"] = {"frame": state().get("frame"), "focus": focus(), "keys": timeline().get("max_key_frame")}

# 属性面板的一格：正文里按格高试探那第一格，找到一格之后打字、回车。
call("select_row", row="bone:0")
call("refresh_widgets")
body = a_widget("mmdm_properties_body") or {}
out["panel"] = {"body": body, "selected": state().get("selected_bones"), "frame": state().get("frame"),
                "start": state().get("start_frame")}
# 一扇没人看的窗口还没画过一帧，面板的格子就没有自己的位置：画一帧（这一跑不留图）再试探。
call("screenshot", path=os.path.join(__TMP__, "one-frame.png"))

probe = {"found": False, "at": "", "focus": ""}
# 面板的格子是它自己那一拍 publish 的产物：先让这一拍落地，再按读数给出的盒子点进一格能打字的那一格。
if body:
    for attempt in range(4):
        call("refresh_widgets")
        cells = pose_cell_boxes()
        if cells:
            cell = cells[0]
            at = "%d,%d" % (cell.get("x", 0) + cell.get("width", 0) // 2,
                            cell.get("y", 0) + cell.get("height", 0) // 2)
            # 指针先移过去，按下才落到那个像素上的条目里（没有 hover 的那一下，按下只到窗口）。
            call("window_pointer", at=at, phase="move")
            call("window_pointer", at=at, phase="press", button="left")
            call("window_pointer", at=at, phase="release", button="left")
            where = focus()
            probe = {"found": str(where).startswith("mmdm_prop_"), "at": at, "focus": where, "attempt": attempt,
                     "component": cell.get("component")}
            if probe["found"]:
                break
out["probe"] = probe
if probe["found"]:
    keys_before_cell = timeline().get("max_key_frame")
    typed("0.5")
    out["cell_return"] = call("window_key", key="return")
    call("refresh_widgets")
    out["cell"] = {"focus": focus(), "keys": timeline().get("max_key_frame"), "keys_before": keys_before_cell}

# 视口里那一回车仍然是写键的那条路：keypose 不点名骨，写的是选中的那几行。
call("set_start_frame", frame=0)
call("set_frame", frame=__VIEWPORT_FRAME__)
call("refresh_widgets")
call("window_focus", widget="mmdm_viewport")
out["viewport_return"] = call("window_key", key="return")
call("refresh_widgets")
out["viewport"] = {"keys": timeline().get("max_key_frame"), "frame": state().get("frame"),
                   "selected": state().get("selected_bones")}

print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""


def script_of():
    body = SCRIPT.replace("__MODEL__", repr(MODEL)).replace("__BONE__", repr(BONE))
    body = body.replace("__FRAME_BOX__", repr(FRAME_BOX))
    body = body.replace("__TYPED_FRAME__", str(TYPED_FRAME)).replace("__MOVED_FRAME__", str(MOVED_FRAME))
    body = body.replace("__VIEWPORT_FRAME__", str(VIEWPORT_FRAME))
    body = body.replace("__TMP__", repr(TMP)).replace("__MARK__", repr(MARK))
    return body


def fold(text, limit=900):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


_WINDOW = {}


def the_window_arm():
    if "run" in _WINDOW:
        return _WINDOW["run"]
    os.makedirs(TMP, exist_ok=True)
    window = Port(label="t489-window")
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
    _WINDOW["run"] = block
    return block


def box_problems(block, box, wanted_frame, what):
    problems = []
    seen = block.get(box) or {}
    if seen.get("frame") != wanted_frame:
        problems.append("%s 之后会话站在第 %r 帧，而这一格落地的是第 %d 帧"
                        % (what, seen.get("frame"), wanted_frame))
    if not str(seen.get("focus") or "").startswith("mmdm_time_view"):
        problems.append("%s 之后键盘停在 %r，没有离开这一格" % (what, seen.get("focus")))
    if str(seen.get("focus") or "") == FRAME_BOX:
        problems.append("%s 之后键盘还在原来那一格里（%r）" % (what, seen.get("focus")))
    return problems


def no_key_problems(block, seen, wanted, what):
    if seen.get("keys") != wanted:
        return ["%s 之后最大有键帧读作 %r，而这个动作一个键都不该写出来（键仍在第 %d 帧）"
                % (what, seen.get("keys"), wanted)]
    return []


def follows_problems(block):
    problems = []
    seen = block.get("follows") or {}
    if seen.get("frame") != MOVED_FRAME:
        problems.append("会话走到第 %d 帧之后，再点进帧盒直接回车，会话落到了第 %r 帧：格子里还是上一回打进去的数"
                        % (MOVED_FRAME, seen.get("frame")))
    if str(seen.get("focus") or "") == FRAME_BOX:
        problems.append("第二次回车之后键盘还留在帧盒里（%r）" % (seen.get("focus"),))
    return problems


def cell_problems(block):
    probe = block.get("probe") or {}
    if not probe.get("found"):
        return ["属性面板里那七格可打的格子，一格都没拿到键盘（最后落在 %r，位置 %r，格子 %r；面板 %r）"
                % (probe.get("focus"), probe.get("at"), probe.get("component"), block.get("panel"))]
    problems = []
    seen = block.get("cell") or {}
    if str(seen.get("focus") or "").startswith("mmdm_prop_"):
        problems.append("属性格回车之后键盘还在那一格里（%r）" % (seen.get("focus"),))
    if seen.get("keys") != seen.get("keys_before"):
        problems.append("属性格回车之后最大有键帧从 %r 变成 %r：一次数值确认不该写键"
                        % (seen.get("keys_before"), seen.get("keys")))
    return problems


def viewport_problems(block):
    seen = block.get("viewport") or {}
    if seen.get("keys") != VIEWPORT_FRAME:
        return ["视口里那一回车之后最大有键帧是 %r，而它该把键写在第 %d 帧（选中的是 %r）"
                % (seen.get("keys"), VIEWPORT_FRAME, seen.get("selected"))]
    return []


def warning_lines(lines):
    return [line for line in lines or [] if "QML Connections" in line]


class TheReturnKeyClosesTheBoxTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.block = the_window_arm()

    def test_the_frame_box_lands_the_number_and_lets_the_keyboard_go(self):
        problems = box_problems(self.block, "frame_box", TYPED_FRAME, "帧盒回车")
        problems += no_key_problems(self.block, self.block.get("frame_box") or {}, 0, "帧盒回车")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T489] frame box: %r" % (self.block.get("frame_box"),))

    def test_reading_the_number_says_nothing(self):
        before = self.block.get("toasts_before_return")
        after = self.block.get("toasts_after_return")
        self.assertEqual(before, after, "帧盒读出了一个数，窗口却弹了话：%r -> %r" % (before, after))

    def test_the_frame_box_follows_the_session(self):
        problems = follows_problems(self.block)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T489] follows: %r" % (self.block.get("follows"),))

    def test_a_property_cell_lets_the_keyboard_go(self):
        problems = cell_problems(self.block)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T489] cell: %r probe=%r" % (self.block.get("cell"), self.block.get("probe")))

    def test_the_return_in_the_viewport_still_writes_a_key(self):
        problems = viewport_problems(self.block)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T489] viewport: %r" % (self.block.get("viewport"),))

    def test_the_window_starts_without_a_qml_handler_warning(self):
        found = warning_lines(self.block.get("lines"))
        self.assertEqual(found, [], "窗口启动时还在报 QML 接线警告：\n" + fold("\n".join(found)))


class TheDoctoredReadingsGoRedTest(unittest.TestCase):
    """反证只改判据这一侧的读数。"""

    def test_a_box_that_keeps_the_keyboard_is_red(self):
        block = json.loads(json.dumps(the_window_arm()))
        block["frame_box"]["focus"] = FRAME_BOX
        problems = box_problems(block, "frame_box", TYPED_FRAME, "帧盒回车")
        self.assertTrue(problems, "回车之后键盘还在格子里，却被接受了")
        self.assertIn("还在原来那一格里", " ".join(problems))

    def test_a_box_that_keeps_its_old_number_is_red(self):
        block = json.loads(json.dumps(the_window_arm()))
        block["follows"]["frame"] = TYPED_FRAME
        problems = follows_problems(block)
        self.assertTrue(problems, "格子里还是上一回的数、把会话拽回去，却被接受了")
        self.assertIn("上一回打进去的数", " ".join(problems))

    def test_a_return_that_writes_a_key_from_the_box_is_red(self):
        block = json.loads(json.dumps(the_window_arm()))
        block["frame_box"]["keys"] = TYPED_FRAME
        problems = no_key_problems(block, block["frame_box"], 0, "帧盒回车")
        self.assertTrue(problems, "在帧盒里按回车顺手写了一个键，却被接受了")
        self.assertIn("一个键都不该写出来", " ".join(problems))

    def test_a_startup_warning_is_red(self):
        block = json.loads(json.dumps(the_window_arm()))
        block["lines"] = list(block.get("lines") or []) + [
            'qrc:/qml/PropertiesCell.qml:148:5: QML Connections: Detected function "onThe_cell_was_written"']
        self.assertTrue(warning_lines(block["lines"]), "一条 QML 接线警告被吞掉了")


if __name__ == "__main__":
    unittest.main(verbosity=2)
