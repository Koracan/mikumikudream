#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 这一支判的是窗口那条按键入口把 ←/→/PgUp/PgDn 落成帧步进，以及时间视图的帧号跟着会话走；
#   它起一扇离屏窗口，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""票 06：一条步进算子（相对帧数、越界夹到首末帧），键位表里 ←/→ 走一帧、PgUp/PgDn 走十帧，键盘与脚本
走同一条；步进把世界带到游标那一帧（缓存答得了那一帧时世界不动）；每按一次恰走一步。

两臂：一扇离屏窗口走完整串按键（读键位表、每次按键的答案、会话状态那一份 frame 与时间视图的 frame /
frame_text），一台没有窗口的宿主（mmdm.exe）用同一批会话算子走脚本那条路（读 state 的 frame 与 world_frame
两格）。期望值来自样机的起始 / 末帧（资产事实）与产品自报的格子，不读 src 下的任何文本，不取时间。
"""
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _extra in (HERE, os.path.join(ROOT, "tools")):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

from test_13_gui_shell import gui_environment  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402
from control_port_support import run_code  # noqa: E402
from door_support import door_script  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t198-frame-stepping")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
# 样机动作的首末帧（资产事实；测试文件不向被测实现要期望值）。
START = 0
END = 40

BACK_ONE = "mmdm_action_step_back_one"
FORWARD_ONE = "mmdm_action_step_forward_one"
BACK_TEN = "mmdm_action_step_back_ten"
FORWARD_TEN = "mmdm_action_step_forward_ten"
STEP_ROWS = {
    BACK_ONE: "left",
    FORWARD_ONE: "right",
    BACK_TEN: "pageup",
    FORWARD_TEN: "pagedown",
}

WINDOW_SCRIPT = '''
import json
import mmdm


def say(tag, payload):
    print("READ " + tag + " " + json.dumps(payload, ensure_ascii=False, sort_keys=True))


def cell():
    state = mmdm.invoke_operator("state")["data"]
    return {name: state.get(name) for name in ("frame", "world_frame", "start_frame", "end_frame")}


def view():
    reading = mmdm.invoke_operator("time_view")["data"]
    return {"frame": reading.get("frame"), "frame_text": reading.get("frame_text")}


def said(name, **params):
    try:
        answer = mmdm.invoke_operator(name, **params)
    except BaseException as exc:
        return {"ok": False, "refused": True,
                "said": type(exc).__name__ + ": " + str(exc).replace(chr(10), " ")}
    return {"ok": bool(answer.get("ok")), "data": answer.get("data")}


@DOOR@say("KEYMAP", mmdm.invoke_operator("keymap")["data"])
say("CELL opened", cell())
say("VIEW opened", view())

say("SAID key_left_at_start", said("window_key", key="left"))
say("CELL key_left_at_start", cell())
say("SAID key_right", said("window_key", key="right"))
say("CELL key_right", cell())
say("VIEW key_right", view())
for index in range(3):
    say("SAID key_right_%d" % index, said("window_key", key="right"))
    say("CELL key_right_%d" % index, cell())
    say("VIEW key_right_%d" % index, view())

say("SAID set12", said("set_frame", frame=12))
say("CELL set12", cell())
say("SAID key_pageup", said("window_key", key="pageup"))
say("CELL key_pageup", cell())
say("SAID key_pagedown", said("window_key", key="pagedown"))
say("CELL key_pagedown", cell())
say("VIEW key_pagedown", view())

say("SAID setend", said("set_frame", frame=@END@))
say("CELL setend", cell())
say("SAID key_right_at_end", said("window_key", key="right"))
say("CELL key_right_at_end", cell())
say("SAID key_pagedown_at_end", said("window_key", key="pagedown"))
say("CELL key_pagedown_at_end", cell())

say("SAID set0", said("set_frame", frame=@START@))
say("SAID key_left_at_start2", said("window_key", key="left"))
say("CELL key_left_at_start2", cell())
say("SAID key_pageup_at_start", said("window_key", key="pageup"))
say("CELL key_pageup_at_start", cell())
say("SAID step_zero", said("step_frame", frames=0))
say("CELL step_zero", cell())
'''

HOST_SCRIPT = '''
import json
import mmdm


def say(tag, payload):
    print(tag + " " + json.dumps(payload, ensure_ascii=False, sort_keys=True))


def cell():
    state = mmdm.invoke_operator("state")["data"]
    return {name: state.get(name) for name in ("frame", "world_frame", "start_frame", "end_frame")}


def said(name, **params):
    try:
        answer = mmdm.invoke_operator(name, **params)
    except BaseException as exc:
        return {"ok": False, "refused": True,
                "said": type(exc).__name__ + ": " + str(exc).replace(chr(10), " ")}
    return {"ok": bool(answer.get("ok")), "data": answer.get("data")}


@DOOR@say("CELL opened", cell())
say("SAID back_at_start", said("step_frame", frames=-1))
say("CELL back_at_start", cell())
say("SAID forward_one", said("step_frame", frames=1))
say("CELL forward_one", cell())
say("SAID forward_ten", said("step_frame", frames=10))
say("CELL forward_ten", cell())
say("SAID back_ten", said("step_frame", frames=-10))
say("CELL back_ten", cell())
say("SAID set12", said("set_frame", frame=12))
say("CELL set12", cell())
say("SAID back_ten_from12", said("step_frame", frames=-10))
say("CELL back_ten_from12", cell())
say("SAID forward_ten_from2", said("step_frame", frames=10))
say("CELL forward_ten_from2", cell())
say("SAID setend", said("set_frame", frame=@END@))
say("CELL setend", cell())
say("SAID forward_at_end", said("step_frame", frames=1))
say("CELL forward_at_end", cell())
say("SAID forward_ten_at_end", said("step_frame", frames=10))
say("CELL forward_ten_at_end", cell())
say("SAID set0", said("set_frame", frame=@START@))
say("CELL set0", cell())
say("SAID back_at_start_again", said("step_frame", frames=-1))
say("CELL back_at_start_again", cell())
say("SAID back_ten_at_start", said("step_frame", frames=-10))
say("CELL back_ten_at_start", cell())
for index in range(3):
    say("SAID three_%d" % index, said("step_frame", frames=1))
    say("CELL three_%d" % index, cell())
say("SAID zero", said("step_frame", frames=0))
say("CELL zero", cell())
'''

READ = re.compile(r"^READ (?P<tag>\S.*?) (?P<json>\{.*\})$")
HOST_CELL = re.compile(r"^CELL (?P<tag>\S.*?) (?P<json>\{.*\})$")
HOST_SAID = re.compile(r"^SAID (?P<tag>\S.*?) (?P<json>\{.*\})$")


def text_of(proc):
    return (proc.stdout or "") + (proc.stderr or "")


def fold(text, limit=1600):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def write_script(name, body):
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    path = os.path.join(TMP, name)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body.replace("@DOOR@", door_script(MODEL, MOTION))
                     .replace("@START@", str(START)).replace("@END@", str(END)))
    return path


def run_window():
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name in ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
                 "MMDM_WINDOW_SYNC_HALF", "MMDM_OPERATOR_NO_ACCOUNTING", "MMDM_OPERATOR_READING_ARM"):
        env.pop(name, None)
    script = write_script("window.py", WINDOW_SCRIPT)
    return subprocess.run([environment.exe, "python", "--profile", "stable", "--script", script],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=ROOT)


def readings(proc):
    out = []
    for line in (proc.stdout or "").splitlines():
        match = READ.match(line.strip())
        if match is not None:
            out.append((match.group("tag"), json.loads(match.group("json"))))
    return out


def reading(proc, tag):
    for found, payload in readings(proc):
        if found == tag:
            return payload
    raise AssertionError("the window script printed no reading for %r: %s" % (tag, fold(text_of(proc))))


def ran(answer):
    return answer.get("status") == "ok"


#: 那条脚本印出来的几格（每一条移动帧之后都有一格）：一次移动之前世界站在哪，看它前面那一条。
MOVES = ("opened", "back_at_start", "forward_one", "forward_ten", "back_ten", "set12", "back_ten_from12",
         "forward_ten_from2", "setend", "forward_at_end", "forward_ten_at_end", "set0", "back_at_start_again",
         "back_ten_at_start", "three_0", "three_1", "three_2", "zero")


def the_move_before(tag, cells):
    index = MOVES.index(tag)
    return cells.get(MOVES[index - 1]) if index else None


def relation_problems(tag, cell, before):
    """一次移动帧之后：世界站在游标那一帧上，或者它一步没动（那是缓存答得了这一帧）。"""
    problems = []
    world = cell.get("world_frame")
    if world != cell.get("frame") and (before is None or world != before.get("world_frame")):
        problems.append("%s: the cursor stands at %r while the world stands at %r, and it did not stand there"
                        " before this move (%r) - a move either brings the world to the frame it names or leaves"
                        " it exactly where it was"
                        % (tag, cell.get("frame"), world, (before or {}).get("world_frame")))
    return problems


def host_cells(answer):
    out = {}
    for line in (answer.get("stdout") or "").splitlines():
        match = HOST_CELL.match(line.strip())
        if match is not None:
            out[match.group("tag")] = json.loads(match.group("json"))
    return out


def host_said(answer):
    out = {}
    for line in (answer.get("stdout") or "").splitlines():
        match = HOST_SAID.match(line.strip())
        if match is not None:
            out[match.group("tag")] = json.loads(match.group("json"))
    return out


class TheWindowKeysStepFramesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = run_window()
        if cls.proc.returncode != 0:
            raise AssertionError("the window's own Python exit answered rc=%s: %s"
                                 % (cls.proc.returncode, fold(text_of(cls.proc))))

    def test_the_keymap_carries_the_four_step_combinations(self):
        table = reading(self.proc, "KEYMAP")
        rows = {row.get("action"): row for row in table.get("table") or ()}
        problems = []
        for action, key in sorted(STEP_ROWS.items()):
            row = rows.get(action)
            if row is None:
                problems.append("%s: the keymap holds no row for this action" % action)
                continue
            if row.get("command") != key:
                problems.append("%s: the table gives it %r, and this ticket promises %r"
                                % (action, row.get("command"), key))
            if row.get("menu_target") != "step_frame":
                problems.append("%s: the row lands on %r, not on the one stepping operator"
                                % (action, row.get("menu_target")))
            if row.get("same_combination") is not True:
                problems.append("%s: the menu carries %r while the table names %r"
                                % (action, row.get("menu_shortcut"), row.get("command")))
            if row.get("menu_row_enabled") is not True:
                problems.append("%s: the menu row is grey right now" % action)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_each_key_lands_on_the_action_the_table_names(self):
        wanted = {
            "key_left_at_start": BACK_ONE,
            "key_right": FORWARD_ONE,
            "key_pageup": BACK_TEN,
            "key_pagedown": FORWARD_TEN,
        }
        problems = []
        for reading_name, action in sorted(wanted.items()):
            answer = reading(self.proc, "SAID " + reading_name)
            data = answer.get("data") or {}
            if answer.get("ok") is not True:
                problems.append("%s: the key was refused: %r" % (reading_name, answer.get("said")))
                continue
            if data.get("action") != action:
                problems.append("%s: the key landed on %r, not on %r"
                                % (reading_name, data.get("action"), action))
            if data.get("landed") != "step_frame":
                problems.append("%s: the key landed on %r, not on the stepping operator"
                                % (reading_name, data.get("landed")))
            if data.get("keymap_consulted") is not True:
                problems.append("%s: the key reached the window but the keymap was not consulted"
                                % reading_name)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_arrows_walk_one_frame_and_the_page_keys_ten(self):
        problems = []
        opened = reading(self.proc, "CELL opened")
        left = reading(self.proc, "CELL key_left_at_start")
        right = reading(self.proc, "CELL key_right")
        twelve = reading(self.proc, "CELL set12")
        pageup = reading(self.proc, "CELL key_pageup")
        pagedown = reading(self.proc, "CELL key_pagedown")
        cases = [
            ("opened", opened, START),
            ("left at the first frame", left, START),
            ("right from the first frame", right, START + 1),
            ("before the page keys", twelve, 12),
            ("page up from 12", pageup, 12 - 10),
            ("page down from 2", pagedown, 12),
        ]
        for label, cell, wanted in cases:
            if cell.get("frame") != wanted:
                problems.append("%s: the cursor stands at %r, and the step promised %r"
                                % (label, cell.get("frame"), wanted))
            if cell.get("start_frame") != START or cell.get("end_frame") != END:
                problems.append("%s: the live range reads %r..%r, and this fixture is %r..%r"
                                % (label, cell.get("start_frame"), cell.get("end_frame"), START, END))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_every_press_walks_exactly_one_step_and_the_box_follows(self):
        wanted = {0: 2, 1: 3, 2: 4}
        problems = []
        for index, frame in sorted(wanted.items()):
            cell = reading(self.proc, "CELL key_right_%d" % index)
            view = reading(self.proc, "VIEW key_right_%d" % index)
            if cell.get("frame") != frame:
                problems.append("press %d: the cursor stands at %r, not at %r (one press = one frame)"
                                % (index + 1, cell.get("frame"), frame))
            if view.get("frame") != frame or view.get("frame_text") != str(frame):
                problems.append("press %d: the time view reads frame=%r frame_text=%r while the session stands"
                                " on %r (the box has to follow the session, not keep a second copy)"
                                % (index + 1, view.get("frame"), view.get("frame_text"), frame))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_step_at_either_end_stays_on_the_first_and_the_last_frame(self):
        cases = [
            ("left at the first frame", "key_left_at_start2", reading(self.proc, "CELL key_left_at_start2"), START),
            ("page up at the first frame", "key_pageup_at_start", reading(self.proc, "CELL key_pageup_at_start"),
             START),
            ("right at the last frame", "key_right_at_end", reading(self.proc, "CELL key_right_at_end"), END),
            ("page down at the last frame", "key_pagedown_at_end", reading(self.proc, "CELL key_pagedown_at_end"),
             END),
        ]
        problems = []
        for label, said_tag, cell, wanted in cases:
            if cell.get("frame") != wanted:
                problems.append("%s: the cursor stands at %r, and a clamped step has to leave it on %r"
                                % (label, cell.get("frame"), wanted))
            answer = reading(self.proc, "SAID " + said_tag)
            if answer.get("ok") is not True:
                problems.append("%s: the step was refused instead of clamped: %r"
                                % (label, answer.get("said")))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_step_of_zero_frames_is_refused_and_moves_nothing(self):
        before = reading(self.proc, "CELL key_pageup_at_start")
        answer = reading(self.proc, "SAID step_zero")
        after = reading(self.proc, "CELL step_zero")
        self.assertIs(answer.get("refused"), True,
                      "step_frame(frames=0) has to be a named refusal, not a silent no-op: %r" % (answer,))
        said = str(answer.get("said") or "")
        self.assertIn("step_frame", said, "the refusal does not name the operator: %r" % said)
        self.assertIn("0", said, "the refusal does not name the count it was given: %r" % said)
        self.assertEqual((after.get("frame"), after.get("world_frame")),
                         (before.get("frame"), before.get("world_frame")),
                         "a refused step moved the session: %r -> %r" % (before, after))


class TheScriptPathWalksTheSameOperatorTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.port = PortOnAHostWithNoWindow(label="t198-no-window")
        try:
            if cls.port.port is None:
                raise AssertionError("the host with no window opened no control port at all")
            script = write_script("host.py", HOST_SCRIPT)
            with open(script, encoding="utf-8") as handle:
                body = handle.read()
            cls.answer = run_code(cls.port.port, body)
            cls.cells = host_cells(cls.answer)
            cls.said = host_said(cls.answer)
        finally:
            cls.port.close()

    def test_the_host_ran_the_whole_script(self):
        self.assertTrue(ran(self.answer),
                        "the script on the host with no window did not run: %s"
                        % fold(str(self.answer.get("message") or self.answer.get("stderr") or "")))
        self.assertIn("opened", self.cells, fold(str(self.answer.get("stdout") or "")))

    def test_the_relative_counts_walk_and_the_world_stands_on_the_cursor(self):
        steps = [
            ("forward_one", 1),
            ("forward_ten", 11),
            ("back_ten", 1),
            ("back_ten_from12", 2),
            ("forward_ten_from2", 12),
        ]
        problems = []
        for tag, wanted in steps:
            cell = self.cells.get(tag)
            if cell is None:
                problems.append("%s: the script printed no cell" % tag)
                continue
            if cell.get("frame") != wanted:
                problems.append("%s: the cursor stands at %r, not at %r" % (tag, cell.get("frame"), wanted))
            problems += relation_problems(tag, cell, the_move_before(tag, self.cells))
            answer = self.said.get(tag) or {}
            if answer.get("ok") is not True:
                problems.append("%s: the step was refused: %r" % (tag, answer.get("said")))
        opened = self.cells.get("opened") or {}
        if (opened.get("frame"), opened.get("world_frame")) != (START, START):
            problems.append("the session did not open with the cursor and the world on frame %r: %r"
                            % (START, opened))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_step_at_either_end_stays_on_the_first_and_the_last_frame(self):
        cases = [
            ("back_at_start", START),
            ("back_at_start_again", START),
            ("back_ten_at_start", START),
            ("forward_at_end", END),
            ("forward_ten_at_end", END),
        ]
        problems = []
        for tag, wanted in cases:
            cell = self.cells.get(tag)
            if cell is None:
                problems.append("%s: the script printed no cell" % tag)
                continue
            if cell.get("frame") != wanted:
                problems.append("%s: the cursor stands at %r, and a clamped step has to leave it on %r"
                                % (tag, cell.get("frame"), wanted))
            problems += relation_problems(tag, cell, the_move_before(tag, self.cells))
            answer = self.said.get(tag) or {}
            if answer.get("ok") is not True:
                problems.append("%s: the step was refused instead of clamped: %r"
                                % (tag, answer.get("said")))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_three_presses_walk_three_frames_and_the_world_follows_each_one(self):
        wanted = {0: 1, 1: 2, 2: 3}
        problems = []
        for index, frame in sorted(wanted.items()):
            cell = self.cells.get("three_%d" % index)
            if cell is None:
                problems.append("press %d: the script printed no cell" % (index + 1))
                continue
            if cell.get("frame") != frame:
                problems.append("press %d: the cursor stands at %r, not at %r (the presses were merged)"
                                % (index + 1, cell.get("frame"), frame))
            problems += relation_problems("three_%d" % index, cell, the_move_before("three_%d" % index, self.cells))
            answer = self.said.get("three_%d" % index) or {}
            if answer.get("ok") is not True:
                problems.append("press %d: the step was refused: %r" % (index + 1, answer.get("said")))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_zero_step_is_refused_by_name_and_leaves_the_cursor_alone(self):
        before = self.cells.get("three_2") or {}
        after = self.cells.get("zero") or {}
        answer = self.said.get("zero") or {}
        self.assertIs(answer.get("refused"), True,
                      "step_frame(frames=0) has to be a named refusal: %r" % (answer,))
        said = str(answer.get("said") or "")
        self.assertIn("step_frame", said, "the refusal does not name the operator: %s" % fold(said))
        self.assertEqual((after.get("frame"), after.get("world_frame")),
                         (before.get("frame"), before.get("world_frame")),
                         "a refused step moved the session: %r -> %r" % (before, after))


if __name__ == "__main__":
    unittest.main(verbosity=2)
