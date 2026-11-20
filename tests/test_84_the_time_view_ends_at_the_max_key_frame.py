#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块只起一扇窗口（离屏平台），因为时间视图的右端与游标竖线只活在窗口里。
"""票 02：时间视图与属性面板报最大有键帧。三条判据读同一串窗口读数。"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root                                     # noqa: E402
from control_port_support import Port, run_code     # noqa: E402

TMP = tmp_root.tmp_dir("t482-the-time-view-ends-at-the-max-key-frame")
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
BONE = "\u652f\u70b9"
#: 键都在这些帧上，最大有键帧因此是 100；游标后来被推到它之外很远的一帧。
KEYS = (0, 40, 100)
FAR = 500
#: 旧工程文件里钉住末尾那一格的值：它不该再把右端推到键之外。
STALE_END = 400
#: 时间视图的标签列宽，与 src/gui/time_view.h 的 kLabelWidth 是同一个数。
LABEL_WIDTH = 168
MARK = "[T482] "

SCRIPT = """
import json

import mmdm


def call(name, **params):
    try:
        answer = mmdm.invoke_operator(name, **params)
        return {"ok": True, "data": answer.get("data"), "error": answer.get("error") or ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None, "text": str(exc)[:400],
                "error": (held or {}).get("error") if isinstance(held, dict) else None}


def widgets():
    # 窗口的格子只在一次 publish 之后才动，而脚本自己的调用要到脚本结束才关那一步：读之前先让窗口刷新一次。
    call("refresh_widgets")
    return call("widgets")["data"] or {}


def timeline():
    return call("timeline")["data"] or {}


def state():
    return call("state")["data"] or {}


def a_key(frame):
    return call("motion_set_key", bone=__BONE__, frame=frame, translation=[0.1, 0.0, 0.0])


def a_grid():
    for item in widgets().get("roster") or []:
        if item.get("name") == "mmdm_time_view_grid":
            return {"width": item.get("width"), "height": item.get("height")}
    return {}


def a_time_view():
    view = widgets().get("time_view") or {}
    return {"end": view.get("end_frame"), "start": view.get("start_frame"),
            "frame": view.get("frame"), "line_x": view.get("line_x"),
            "zoom": view.get("zoom"), "scroll": view.get("scroll_frame"), "grid": a_grid()}


call("new_project")
call("open_session", start=0)
call("add_model", path=__MODEL__)
call("select_row", row="model:0")
for frame in __KEYS__:
    a_key(frame)
out = {"within": a_time_view(),
       "within_max": timeline().get("max_key_frame"),
       "within_state_max": state().get("max_key_frame")}

# 存盘时游标还在第 0 帧，之后才推到所有键之外：旧文件那一臂读回来的当前帧因此仍是 0。
out["save"] = call("save_project", path=__P_SAVED__)
out["push"] = call("set_frame", frame=__FAR__)
out["pushed"] = a_time_view()
out["pushed_max"] = timeline().get("max_key_frame")
out["pushed_state"] = {"frame": state().get("frame"), "max": state().get("max_key_frame"),
                       "start": state().get("start_frame")}
out["pushed_data"] = out["push"]["data"]

# 旧工程文件带着钉住末尾的那一格：右端仍只由最大有键帧与当前帧决定。
with open(__P_SAVED__, encoding="utf-8") as handle:
    saved = json.load(handle)
saved["scene"]["timeline"]["end"] = __STALE__
saved["scene"]["timeline"]["end_live"] = __STALE__
with open(__P_OLD__, "w", encoding="utf-8", newline="\\n") as handle:
    json.dump(saved, handle, ensure_ascii=False)
out["open_old"] = call("open_project", path=__P_OLD__)
# 读一份工程只写编辑数据，游标停在原处：先把它放回第 0 帧，右端才只由键决定。
call("set_frame", frame=0)
out["old"] = a_time_view()
out["old_max"] = timeline().get("max_key_frame")

print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""


def script_of():
    body = SCRIPT.replace("__MODEL__", repr(MODEL)).replace("__BONE__", repr(BONE))
    body = body.replace("__KEYS__", repr(list(KEYS))).replace("__FAR__", str(FAR))
    body = body.replace("__STALE__", str(STALE_END)).replace("__MARK__", repr(MARK))
    body = body.replace("__P_SAVED__", repr(os.path.join(TMP, "saved.mmdm.json")))
    body = body.replace("__P_OLD__", repr(os.path.join(TMP, "old.mmdm.json")))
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
    window = Port(label="t482-window")
    if window.port is None:
        raise AssertionError("the window opened no control port at all: %s" % fold("\n".join(window.lines[-20:])))
    try:
        block = ran(window, script_of(), "the time view arm")
        block["lines"] = list(window.lines)
    finally:
        window.close()
    _ARMS["run"] = block
    return block


_ARMS = {}


def page_problems(view):
    """游标那一列真的在这一页上：右端把它盖住，列宽把它装下。"""
    problems = []
    grid = view.get("grid") or {}
    width = grid.get("width") or 0
    zoom = view.get("zoom") or 0
    scroll = view.get("scroll")
    frame = view.get("frame")
    line_x = view.get("line_x")
    if width <= LABEL_WIDTH or zoom <= 0:
        problems.append("时间视图的网格是 %r 宽、每帧 %r 像素：它没有可画的一页" % (width, zoom))
        return problems
    columns = (width - LABEL_WIDTH) // zoom
    if not isinstance(scroll, int) or not isinstance(frame, int):
        problems.append("读数里滚动起点是 %r、当前帧是 %r" % (scroll, frame))
        return problems
    if not (scroll <= frame < scroll + columns):
        problems.append("当前帧 %d 不在这一页 [%d..%d) 上" % (frame, scroll, scroll + columns))
    if not (LABEL_WIDTH <= (line_x or -1) <= width):
        problems.append("游标那条竖线画在第 %r 像素，而网格是 [%d..%d]" % (line_x, LABEL_WIDTH, width))
    return problems


def within_problems(door):
    problems = []
    view = door.get("within") or {}
    if view.get("end") != KEYS[-1]:
        problems.append("键都在第 %d 帧以内，时间视图的右端却是 %r" % (KEYS[-1], view.get("end")))
    if door.get("within_max") != KEYS[-1]:
        problems.append("键都在第 %d 帧以内，时间轴读作 %r" % (KEYS[-1], door.get("within_max")))
    if door.get("within_state_max") != KEYS[-1]:
        problems.append("属性面板的第二格读作 %r，而最大的键在第 %d 帧"
                        % (door.get("within_state_max"), KEYS[-1]))
    problems.extend(page_problems(view))
    return problems


def pushed_problems(door):
    problems = []
    if (door.get("push") or {}).get("ok") is not True:
        problems.append("把当前帧推到所有键之外被拒绝了：%r" % (fold(str((door.get("push") or {}).get("data"))),))
        return problems
    view = door.get("pushed") or {}
    if view.get("end") != FAR:
        problems.append("当前帧推到第 %d 帧，时间视图的右端却是 %r" % (FAR, view.get("end")))
    if view.get("frame") != FAR:
        problems.append("当前帧推到第 %d 帧，时间视图里却是 %r" % (FAR, view.get("frame")))
    if door.get("pushed_max") != KEYS[-1]:
        problems.append("推到第 %d 帧之后最大有键帧读作 %r，而键没有动过" % (FAR, door.get("pushed_max")))
    state = door.get("pushed_state") or {}
    if state.get("frame") != FAR:
        problems.append("读数里当前帧是 %r，而不是推过去的第 %d 帧" % (state.get("frame"), FAR))
    if state.get("max") != KEYS[-1]:
        problems.append("属性面板的第二格跟着游标走到了 %r，而它报的是最大有键帧 %d"
                        % (state.get("max"), KEYS[-1]))
    problems.extend(page_problems(view))
    return problems


def old_file_problems(door):
    problems = []
    if (door.get("open_old") or {}).get("ok") is not True:
        problems.append("带钉住末尾那一格的旧工程读不进来：%r" % (fold(str(door.get("open_old"))),))
        return problems
    view = door.get("old") or {}
    if door.get("old_max") != KEYS[-1]:
        problems.append("旧工程读进来之后最大有键帧是 %r，而它的键只到第 %d 帧" % (door.get("old_max"), KEYS[-1]))
    if view.get("end") != KEYS[-1]:
        problems.append("旧工程带着钉住的末尾 %d，时间视图的右端读作 %r，而键只到第 %d 帧"
                        % (STALE_END, view.get("end"), KEYS[-1]))
    problems.extend(page_problems(view))
    return problems


class TheTimeViewEndsAtTheLastKeyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.door = the_arm()

    def test_the_right_end_is_the_last_key(self):
        problems = within_problems(self.door)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T482] within: end=%r max=%r state_max=%r"
              % (self.door["within"].get("end"), self.door.get("within_max"), self.door.get("within_state_max")))

    def test_the_right_end_follows_the_cursor_past_every_key(self):
        problems = pushed_problems(self.door)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T482] pushed: end=%r frame=%r line_x=%r scroll=%r grid=%r"
              % (self.door["pushed"].get("end"), self.door["pushed"].get("frame"),
                 self.door["pushed"].get("line_x"), self.door["pushed"].get("scroll"),
                 self.door["pushed"].get("grid")))

    def test_a_pinned_end_in_an_old_file_moves_nothing(self):
        problems = old_file_problems(self.door)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T482] old: end=%r max=%r" % (self.door["old"].get("end"), self.door.get("old_max")))


class TheDoctoredReadingsGoRedTest(unittest.TestCase):
    """反证只改判据这一侧的读数。"""

    def test_an_end_that_stops_at_the_last_key_is_red(self):
        door = json.loads(json.dumps(the_arm()))
        door["pushed"]["end"] = KEYS[-1]
        door["pushed"]["frame"] = KEYS[-1]
        problems = pushed_problems(door)
        self.assertTrue(problems, "游标推到键之外、右端却停在最大有键帧上的读数被接受了")
        self.assertIn("右端", " ".join(problems))
        print("[T482] counter-proof (an end that stops at the keys): %s" % problems[0][:200])

    def test_a_playhead_line_outside_the_grid_is_red(self):
        door = json.loads(json.dumps(the_arm()))
        door["pushed"]["line_x"] = (door["pushed"].get("grid") or {}).get("width", 0) + 24
        problems = pushed_problems(door)
        self.assertTrue(problems, "画到网格之外的游标竖线被接受了")
        self.assertIn("竖线", " ".join(problems))
        print("[T482] counter-proof (a line outside the grid): %s" % problems[0][:200])

    def test_a_panel_cell_that_follows_the_cursor_is_red(self):
        door = json.loads(json.dumps(the_arm()))
        door["pushed_state"]["max"] = FAR
        problems = pushed_problems(door)
        self.assertTrue(problems, "属性面板的第二格跟着游标走的读数被接受了")
        self.assertIn("最大有键帧", " ".join(problems))
        print("[T482] counter-proof (a panel cell that follows the cursor): %s" % problems[0][:200])


if __name__ == "__main__":
    unittest.main(verbosity=2)
