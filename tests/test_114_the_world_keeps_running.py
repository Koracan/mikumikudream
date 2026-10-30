#!/usr/bin/env python3
"""第四刀（票 07）：删掉的四条是器械前提（注入的可见性、隐藏跨度落在窗口内、窗口放回来）与一条"探针跑完整串"的前置。这个模块的其余每一条都是一个行为加它的红臂，成对留下。重新立器械前提的条件：器械自身成了被判的对象。

票 14（文本 / i18n）：删了空身份那条判词 needle（nothing was compared）；problems 非空仍在判。重新立的条件：判定函数的问题变成一格 code。

票 07（界面那一份产物也不许带着那句话）：「窗口被藏起来一段时间」这件事的证明不再读那行 [WARN] 文本，改成
这一跑里可判的行为——世界开始走的那一刻落在产品自己的轮询格上（hidden_start_problems），以及看得见之前常驻
推进一次都没动（hidden_beats_problems），两条各带一条从外面改读数改出来的红臂。判不了什么：藏起来的时长本身
（产品不自报那一格），只判它不短于这一跑名义跨度的一大截。"""
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。

import json
import math
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
if os.path.join(ROOT, "tools") not in sys.path:
    sys.path.insert(0, os.path.join(ROOT, "tools"))

from test_13_gui_shell import gui_environment   # noqa: E402
from test_92_control_port import Port           # noqa: E402
from control_port_support import WINDOW_OP, run_cli   # noqa: E402
from door_support import door_script             # noqa: E402

import hashing                                  # noqa: E402
import tmp_root                                 # noqa: E402

TMP = tmp_root.tmp_dir("t114-world-keeps-running")

EXPORT = "export"
REAL_TIME = "real-time"

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
PENDULUM_MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
PENDULUM_MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")

RESIDENT_PHASE = "real_time_world_advance"
REPLAY_PHASE = "evaluation_replay"
ASSEMBLY_PHASE = "viewport_assembly"

NOMINAL_BEATS_PER_S = 30.0

# 跨度是这一族器械的定义（秒），判据不掐表：换算成产品自报的格数再等它走满
SPAN_S = {
    "hidden": 0.8,
    "grow": 0.9,
    "export": 1.5,
    "resume": 0.7,
    "after_edit": 0.6,
    "empty": 0.8,
    "reload": 0.6,
}

# 器械先隐藏、后显示回来；n 要盖住下面那几次读取，落在窗外即红
HIDDEN_MS = 15000
HIDDEN_ENV = "MMDM_WINDOW_HIDDEN_MS"
# "世界什么时候开始走"判在产品自己的轮询格上（见 hidden_start_problems）：这一跑的名义隐藏跨度折成格数，
# 打到这个份额仍算它整段停着。折扣留给端口在开门那几下重活上少走的格数
HIDDEN_START_SHARE = 0.4

# 探针那一行里 op 文本原样印出（可以带空格），所以读到 " ok=" 为止
STEP_LINE = re.compile(r"^\[STEP\] window op (\d+) (?P<op>.*?) ok=[01] status=\S+ "
                       r".*?state=(?P<state>.*?) upload_error=")
PHYSICS_LINE = re.compile(r"^\[PHYSICS\] window op (\d+) ")
TIMELINE_LINE = re.compile(r"^\[TIMELINE\] window op (\d+) ")


def fold(text, limit=1400):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]



def viewport_of(widgets):
    block = widgets.get("viewport")
    return block if isinstance(block, dict) else {}


def identity_of(widgets):
    return str(viewport_of(widgets).get("identity") or "")


def viewport_frame_of(widgets):
    return viewport_of(widgets).get("frame")


def handovers_of(widgets):
    value = widgets.get("handovers")
    return int(value) if isinstance(value, int) and not isinstance(value, bool) else -1


def phase_delta(before, after):
    delta = {}
    for name in sorted(set(before) | set(after)):
        was = before.get(name) if isinstance(before.get(name), dict) else {}
        now = after.get(name) if isinstance(after.get(name), dict) else {}
        delta[name] = {
            "calls": int(now.get("calls") or 0) - int(was.get("calls") or 0),
            "ms": round(float(now.get("ms") or 0.0) - float(was.get("ms") or 0.0), 6),
        }
    return delta


def cell(delta, name):
    reading = delta.get(name)
    return reading if isinstance(reading, dict) else {"calls": 0, "ms": 0.0}


def beats_of(delta):
    return int(cell(delta, RESIDENT_PHASE).get("calls") or 0)


def resident_calls(phases):
    block = (phases or {}).get(RESIDENT_PHASE)
    return int(block.get("calls") or 0) if isinstance(block, dict) else 0


def clock_cell(widgets, key, missing=-1):
    block = widgets.get("time_view")
    value = (block or {}).get(key) if isinstance(block, dict) else None
    return int(value) if isinstance(value, int) and not isinstance(value, bool) else missing


def hidden_span_polls(poll_ms):
    return int(math.ceil(HIDDEN_MS / float(poll_ms)))


#   隐藏那一格判的是这一跑里可判的行为，不读那行 [WARN] 文本：世界开始走的那一刻落在产品自己的轮询格上
#   （event_polls 从进程起来就是 0 起算，一格 = 一个轮询周期），而"整段停着"由这几格说。
#   拦：窗口明明在屏幕上，常驻推进从一开门就跟着走 —— 那么"走得跟钟一样、停也停得下来"就没有现场了。
#   产品换一种同样正确的写法它为什么仍绿：它不判窗口怎么被藏起来、不判那行字说什么，只判世界开始走的时刻与
#   "看得见之前一次都没走"。
#   判不了什么：藏起来的时长本身（产品不自报那一格），只判它不短于这一跑名义跨度的一大截；端口在重活上少走
#   几格是这台机器的负载，不是产品，折扣 HIDDEN_START_SHARE 就是给它的。
def hidden_start_problems(label, poll_ms, polls_at_open, polls_at_start, beats):
    nominal = hidden_span_polls(poll_ms)
    wanted = int(nominal * HIDDEN_START_SHARE)
    if polls_at_start < 0:
        return ["%s: the resident advancement never moved after the appearance was named (%d beat(s) on the"
                " counter, %d poll tick(s) after the opening): the window never came back, so 'the world carries"
                " on once the window is visible again' has no reading here" % (label, beats, polls_at_open)]
    if polls_at_open >= wanted:
        return ["%s: the opening alone took %d poll tick(s) of the %d this run's hidden span is worth (%d ms /"
                " %d ms), so the window was already back when this reading began: nothing about the stop is"
                " judged here - the span has to be longer than the opening"
                % (label, polls_at_open, nominal, HIDDEN_MS, poll_ms)]
    if polls_at_start < wanted:
        return ["%s: the resident advancement first moved at poll tick %d while the window was out of sight for"
                " this run's whole hidden span (%d ms = about %d poll ticks) and %d is the least of it that can"
                " still be that span: the world ran while the window was not visible"
                % (label, polls_at_start, HIDDEN_MS, nominal, wanted)]
    return []


def hidden_beats_problems(label, held):
    if held != 0:
        return ["%s: the resident advancement ran %d time(s) while the window was out of sight: it did not stop"
                % (label, held)]
    return []


def number_of(state, key, missing):
    value = state.get(key)
    if isinstance(value, bool) or value is None:
        return missing
    try:
        return int(value)
    except (TypeError, ValueError):
        return missing



def stopped_problems(label, before, after, delta):
    problems = []
    moved = handovers_of(after) - handovers_of(before)
    if moved != 0:
        problems.append("%s: the hand-over count moved by %d while nothing should be running (%s -> %s)"
                        % (label, moved, handovers_of(before), handovers_of(after)))
    if identity_of(before) != identity_of(after):
        problems.append("%s: the batch of bytes the viewport holds changed (%s -> %s) although nothing should"
                        " be running: the world kept going"
                        % (label, identity_of(before)[:12] or "(none)",
                           identity_of(after)[:12] or "(none)"))
    if viewport_frame_of(before) != viewport_frame_of(after):
        problems.append("%s: the viewport's own frame moved (%s -> %s) although nothing should be running"
                        % (label, viewport_frame_of(before), viewport_frame_of(after)))
    if beats_of(delta) != 0:
        problems.append("%s: the resident advancement (%s) ran %d time(s) while it should be stopped (%s)"
                        % (label, RESIDENT_PHASE, beats_of(delta), json.dumps(cell(delta, RESIDENT_PHASE))))
    return problems


def resident_phase_problems(label, delta, handovers_moved):
    problems = []
    resident = cell(delta, RESIDENT_PHASE)
    replay = cell(delta, REPLAY_PHASE)
    assembly = cell(delta, ASSEMBLY_PHASE)
    calls = int(resident.get("calls") or 0)
    if calls < handovers_moved:
        problems.append("%s: the window was handed the world %d time(s) while %s recorded %d call(s) - the"
                        " resident advancement is not accounted by its own name"
                        % (label, handovers_moved, RESIDENT_PHASE, calls))
    if calls != int(assembly.get("calls") or 0):
        problems.append("%s: %s recorded %d call(s) while the assembly recorded %r: one beat is exactly one"
                        " assembly, and nothing else in this bracket assembles"
                        % (label, RESIDENT_PHASE, calls, assembly.get("calls")))
    if float(resident.get("ms") or 0.0) <= 0.0:
        problems.append("%s: %s recorded %r milliseconds over %d beat(s): the milliseconds cell does not move"
                        % (label, RESIDENT_PHASE, resident.get("ms"), calls))
    replay_calls = int(replay.get("calls") or 0)
    if replay_calls != 0:
        problems.append("%s: %s recorded %d call(s) while %d beat(s) happened and not one request entered the"
                        " bracket (the cursor never moved and the world was not rebuilt): the resident beat is"
                        " being accounted as a replay" % (label, REPLAY_PHASE, replay_calls, calls))
    if int(assembly.get("calls") or 0) < handovers_moved:
        problems.append("%s: the window was handed the world %d time(s) while the assembly ran %r time(s): the"
                        " naming half of the beat is not the one that handed it over"
                        % (label, handovers_moved, assembly.get("calls")))
    return problems


def no_catch_up_problems(label, beats, walked, stopped_beats):
    problems = []
    if walked < 0:
        problems.append("%s: the clock's own count is not in the widget reading at all, so this criterion has no"
                        " ruler to compare %d beat(s) against" % (label, beats))
        return problems
    expected = float(walked)
    elapsed = expected + float(stopped_beats)
    if beats < max(3.0, expected * 0.25):
        problems.append("%s: %d beat(s) while the clock itself walked %d beat(s) in the same stretch: it did not"
                        " carry on where it left off" % (label, beats, walked))
    if beats > expected * 2.5 + 5:
        problems.append("%s: %d beat(s) while the clock itself walked only %d beat(s): a beat is not one frame's"
                        " worth of physics any more" % (label, beats, walked))
    if beats >= elapsed * 0.6:
        problems.append("%s: %d beat(s) while the clock itself walked %d in the visible stretch and the stopped"
                        " stretch was worth about %d beat(s) more: the lagging real time was made up - the world"
                        " is catching up instead of carrying on"
                        % (label, beats, walked, int(stopped_beats + 0.5)))
    return problems


def world_stays_put_problems(label, state, wanted_frame):
    problems = []
    if state.get("has_session") is not True:
        return ["%s: this reading carries no session, so it proves nothing: %s"
                % (label, fold(json.dumps(state, sort_keys=True)))]
    frame = state.get("frame")
    world = state.get("world_frame")
    if number_of(state, "frame", -1) != wanted_frame:
        problems.append("%s: the cursor is at frame %r, not %d" % (label, frame, wanted_frame))
    if number_of(state, "world_frame", -2) != wanted_frame:
        problems.append("%s: the world stands at frame %r while the cursor is at frame %r - the world was"
                        " RESET (it must stay where it is and keep going)" % (label, world, frame))
    return problems


#   这里原来判"一拍的循环只有互斥的两半"：读 src/gui/timeline_panel.cpp 的 tick()，数 resident_beat_()
#   的调用点、看它落在 !playing_ 那一支里、且在 session_->advance() 之前。反证是把那一行挪到分支外面再读一遍。
#     原来拦：一拍里两个半边同时跑 - 播放时的每一拍里，常驻那一半也把世界推进一次。
#     现在由谁拦：one_advance_per_tick_problems，两臂都是 probe 自己打印的读数 - 一臂用 play 算子走 n 拍，
#     一臂用 set_frame 逐帧推到同一帧，两臂的姿态水印与帧号/骨数必须逐位相同（票 10：全模型内容摘要退出
#     默认路径之后，这一族读数改由姿态水印说同一件事）。常驻那一半在
#     播放里也跑时，计时的那一臂一拍多跑一帧物理，四个格子里当场有一个对不上。开窗从 2 次涨到 3 次（多一个
#     probe），理由写在 tests/window_ledger.py 那一行里面。
#     读数接不住的一半：调用点的个数与它们的先后（一个不改变行为的重复调用点外面看不出来，因此不判）。



def probe_lines(blob):
    steps, physics, timelines = {}, {}, {}
    for line in (blob or "").split("\n"):
        stripped = line.strip()
        match = STEP_LINE.match(stripped)
        if match:
            steps[int(match.group(1))] = {"op": match.group("op"), "state": key_value_fields(match.group("state"))}
            continue
        match = PHYSICS_LINE.match(stripped)
        if match:
            physics[int(match.group(1))] = key_value_fields(stripped)
            continue
        match = TIMELINE_LINE.match(stripped)
        if match:
            timelines[int(match.group(1))] = key_value_fields(stripped)
    return steps, physics, timelines


def key_value_fields(text):
    fields = {}
    for piece in (text or "").split():
        if "=" not in piece:
            continue
        key, value = piece.split("=", 1)
        fields[key] = value
    return fields


def probe_script(lines):
    """探针这一次跑的脚本落在本模块自己的临时目录里（票 07：--script 只收文件，不收行内源码）。"""
    os.makedirs(TMP, exist_ok=True)
    source = "import mmdm\n" + "".join(line + "\n" for line in lines)
    path = os.path.join(TMP, "probe-%s.py" % hashing.sha256_bytes(source.encode("utf-8"))[:16])
    if not os.path.isfile(path):
        scratch = path + ".%d.part" % os.getpid()
        with open(scratch, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(source)
        os.replace(scratch, path)
    return path


def door_lines(model, motion=None):
    return door_script(model, motion).strip().split("\n")


def run_probe(*lines, **kwargs):
    if kwargs:
        raise TypeError("run_probe got a surplus keyword argument: %r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    env.pop(HIDDEN_ENV, None)
    argv = [environment.exe, "python", "--script", probe_script(lines)]
    return subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, cwd=ROOT)




class TheWindowThatKeepsRunningTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.port = Port(label="t114-resident", env={"QT_QPA_PLATFORM": "windows",
                                                    HIDDEN_ENV: str(HIDDEN_MS)})
        if cls.port.port is None:
            raise AssertionError("the window opened no control port at all: %s" % fold("\n".join(cls.port.lines)))
        cls.poll_ms = int(json.loads(run_cli("--api-json").stdout)["control_port"]["poll_interval_ms"])
        answer = cls.run_script(door_script(PENDULUM_MODEL, PENDULUM_MOTION))
        if not answer.get("ok"):
            raise AssertionError("the door did not run: %s" % fold(json.dumps(answer)))
        cls.opened = cls.state()
        # 世界什么时候开始走，从门回答这一刻起算在轮询格上（进程起来那一格是 0）
        cls.polls_at_open = cls.the_windows_own_polls()
        cls.hidden_beats_before = resident_calls(cls.phases())

        cls.hidden_before = cls.widgets()
        cls.hidden_span = cls.wait_for_polls("hidden", cls.polls_at_open)
        cls.hidden_after = cls.widgets()
        cls.hidden_phases_after = cls.phases()

        cls.bracket_phases_before = cls.phases()
        cls.bracket_before_state = cls.state()
        cls.bracket_answer = cls.run_script("mmdm.invoke_operator('set_frame', frame=5)['data']\nmmdm.invoke_operator('appearance')['data']")
        cls.bracket_after_state = cls.state()
        cls.bracket_phases_after = cls.phases()
        cls.bracket_delta = phase_delta(cls.bracket_phases_before, cls.bracket_phases_after)
        # 按需读一次读数也会把世界交出去一次，所以不能用 handovers 判节拍是否回来；这里等的是常驻那一格自己动
        cls.polls_after_the_bracket = cls.the_windows_own_polls()
        cls.beats_after_the_bracket = resident_calls(cls.bracket_phases_after)
        cls.started_polls, cls.started_beats = cls.until_the_world_starts(cls.polls_after_the_bracket,
                                                                         cls.beats_after_the_bracket)
        cls.grow_commands_before = cls.state().get("account_lines")
        cls.grow_polls_before = cls.the_windows_own_polls()
        cls.grow_phases_before = cls.phases()
        cls.grow_widgets_before_polls = cls.the_windows_own_polls()
        cls.grow_before = cls.widgets()
        cls.grow_span = cls.wait_for_polls("grow", cls.grow_polls_before)
        cls.grow_after = cls.widgets()
        cls.grow_widgets_after_polls = cls.the_windows_own_polls()
        cls.grow_phases_after = cls.phases()
        cls.grow_polls_after = cls.the_windows_own_polls()
        cls.grow_gap_polls = ((cls.grow_widgets_before_polls - cls.grow_polls_before) +
                              (cls.grow_polls_after - cls.grow_widgets_after_polls))
        cls.grow_delta = phase_delta(cls.grow_phases_before, cls.grow_phases_after)
        cls.grow_commands_after = cls.state().get("account_lines")

        cls.to_export = cls.run_script("mmdm.invoke_operator('set_preview', name=%r)['data']" % EXPORT)
        cls.export_phases_before = cls.phases()
        cls.export_before = cls.widgets()
        cls.export_span = cls.wait_for_polls("export")
        cls.export_after = cls.widgets()
        cls.export_phases_after = cls.phases()
        cls.export_delta = phase_delta(cls.export_phases_before, cls.export_phases_after)
        cls.export_stopped_beats = cls.beats_in_polls(cls.export_span[1] - cls.export_span[0])

        cls.to_real_time = cls.run_script("mmdm.invoke_operator('set_preview', name=%r)['data']" % REAL_TIME)
        cls.resume_phases_before = cls.phases()
        cls.resume_before = cls.widgets()
        cls.resume_span = cls.wait_for_polls("resume")
        cls.resume_after = cls.widgets()
        cls.resume_phases_after = cls.phases()
        cls.resume_delta = phase_delta(cls.resume_phases_before, cls.resume_phases_after)
        cls.resume_walked = (clock_cell(cls.resume_after, "beat_count")
                             - clock_cell(cls.resume_before, "beat_count"))

        cls.scrub_answer = cls.run_script("mmdm.invoke_operator('set_frame', frame=5)['data']\nmmdm.invoke_operator('appearance')['data']")
        cls.state_after_scrub = cls.state()
        cls.select_answer = cls.run_script("mmdm.invoke_operator('select_bone', index=0)['data']")
        cls.edit_answer = cls.run_script("mmdm.invoke_operator('edit_pose', component='py', value=1.0)['data']")
        cls.state_after_edit = cls.edit_answer.get("state") or {}
        cls.undo_answer = cls.run_script("mmdm.invoke_operator('undo')['data']")
        cls.state_after_undo = cls.undo_answer.get("state") or {}
        cls.redo_answer = cls.run_script("mmdm.invoke_operator('redo')['data']")
        cls.state_after_redo = cls.redo_answer.get("state") or {}
        cls.after_edit_named = cls.run_script("mmdm.invoke_operator('appearance')['data']")
        cls.after_edit_phases_before = cls.phases()
        cls.after_edit_before = cls.widgets()
        cls.after_edit_span = cls.wait_for_polls("after_edit")
        cls.after_edit_after = cls.widgets()
        cls.after_edit_phases_after = cls.phases()
        cls.after_edit_delta = phase_delta(cls.after_edit_phases_before, cls.after_edit_phases_after)

        cls.new_project = cls.run_script("mmdm.invoke_operator('new_project')['data']")
        cls.state_after_new_project = cls.state()
        cls.empty_phases_before = cls.phases()
        cls.empty_before = cls.widgets()
        cls.empty_span = cls.wait_for_polls("empty")
        cls.empty_after = cls.widgets()
        cls.empty_phases_after = cls.phases()
        cls.empty_delta = phase_delta(cls.empty_phases_before, cls.empty_phases_after)
        cls.reloaded = [cls.run_script("mmdm.invoke_operator('add_model', path=%r)['data']" % PENDULUM_MODEL),
                        cls.run_script("mmdm.invoke_operator('open_motion', path=%r)['data']" % PENDULUM_MOTION)]
        cls.reload_phases_before = cls.phases()
        cls.reload_before = cls.widgets()
        cls.reload_span = cls.wait_for_polls("reload")
        cls.reload_after = cls.widgets()
        cls.reload_phases_after = cls.phases()
        cls.reload_delta = phase_delta(cls.reload_phases_before, cls.reload_phases_after)

        print("[T114] hidden: %d of the window's own poll ticks (the window is told to hide itself for the first"
              " %d ms = about %d poll ticks), handovers %s -> %s, identity %s -> %s; resident beats %d while out of"
              " sight (%d at the opening, %d after the bracket), so the world first moved at poll tick %d (%d beat(s)"
              " there; %d is the least that can still be that whole span)"
              % (cls.hidden_span[1] - cls.hidden_span[0], HIDDEN_MS, hidden_span_polls(cls.poll_ms),
                 handovers_of(cls.hidden_before), handovers_of(cls.hidden_after),
                 identity_of(cls.hidden_before)[:12] or "(none)",
                 identity_of(cls.hidden_after)[:12] or "(none)", cls.hidden_beats_held(),
                 cls.hidden_beats_before, cls.beats_after_the_bracket, cls.started_polls, cls.started_beats,
                 int(hidden_span_polls(cls.poll_ms) * HIDDEN_START_SHARE)))
        print("[T114] the bracket that pushes a frame (while hidden): replay calls %d, resident calls %d,"
              " cursor %r -> %r, world frame %r"
              % (cell(cls.bracket_delta, REPLAY_PHASE)["calls"], beats_of(cls.bracket_delta),
                 cls.bracket_before_state.get("frame"), cls.bracket_after_state.get("frame"),
                 cls.bracket_after_state.get("world_frame")))
        print("[T114] visible: %d of the window's own poll ticks, handovers %s -> %s (resident calls %d,"
              " resident ms %s, replay calls %d, assembly calls %r)"
              % (cls.grow_span[1] - cls.grow_span[0], handovers_of(cls.grow_before), handovers_of(cls.grow_after),
                 beats_of(cls.grow_delta), cell(cls.grow_delta, RESIDENT_PHASE)["ms"],
                 cell(cls.grow_delta, REPLAY_PHASE)["calls"],
                 cell(cls.grow_delta, ASSEMBLY_PHASE)["calls"]))
        print("[T114] export: %d of the window's own poll ticks (~%d beat(s) of real time), handovers %s -> %s;"
              " back to the real-time preview: %d of the window's own poll ticks, handovers %s -> %s (%d beats,"
              " the clock itself walked %d)"
              % (cls.export_span[1] - cls.export_span[0], int(cls.export_stopped_beats),
                 handovers_of(cls.export_before), handovers_of(cls.export_after),
                 cls.resume_span[1] - cls.resume_span[0], handovers_of(cls.resume_before),
                 handovers_of(cls.resume_after), beats_of(cls.resume_delta), cls.resume_walked))
        print("[T114] the world frame after the scrub / the edit / the undo / the redo: %s / %s / %s / %s"
              " (the cursor stands at %s)"
              % (cls.state_after_scrub.get("world_frame"), cls.state_after_edit.get("world_frame"),
                 cls.state_after_undo.get("world_frame"), cls.state_after_redo.get("world_frame"),
                 cls.state_after_redo.get("frame")))
        print("[T114] no session: handovers %s -> %s; after reloading the fixture: %s -> %s (%d beats)"
              % (handovers_of(cls.empty_before), handovers_of(cls.empty_after),
                 handovers_of(cls.reload_before), handovers_of(cls.reload_after), beats_of(cls.reload_delta)))

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    @classmethod
    def ask(cls, request):
        return cls.port.ask_json(request)

    @classmethod
    def run_script(cls, code):
        return cls.ask({"op": "run_script", "script": "import mmdm\n" + code})

    @classmethod
    def widgets(cls):
        block = cls.ask({"op": "widgets"}).get("widgets")
        return block if isinstance(block, dict) else {}

    @classmethod
    def phases(cls):
        block = cls.ask({"op": "phases"}).get("phases")
        return block if isinstance(block, dict) else {}

    @classmethod
    def state(cls):
        return cls.run_script("mmdm.invoke_operator('state')['data']").get("state") or {}


    @classmethod
    def the_windows_own_polls(cls):
        block = cls.ask({"op": WINDOW_OP}).get("window")
        value = (block or {}).get("event_polls") if isinstance(block, dict) else None
        return int(value) if isinstance(value, int) and not isinstance(value, bool) else -1

    @classmethod
    def polls_for(cls, span):
        return int(math.ceil(SPAN_S[span] * 1000.0 / float(cls.poll_ms)))

    @classmethod
    def wait_for_polls(cls, span, start=None):
        if start is None:
            start = cls.the_windows_own_polls()
        if start < 0:
            raise AssertionError("the window block carries no event_polls cell at all, so no span here can be"
                                 " measured: %s" % fold("\n".join(cls.port.lines[-4:])))
        wanted = cls.polls_for(span)
        while cls.the_windows_own_polls() - start < wanted:
            pass
        return start, cls.the_windows_own_polls()

    @classmethod
    def beats_in_polls(cls, polls):
        return NOMINAL_BEATS_PER_S * (polls * float(cls.poll_ms) / 1000.0)

    @classmethod
    def hidden_beats_held(cls):
        return resident_calls(cls.hidden_phases_after) - cls.hidden_beats_before

    #   等到常驻那一格自己动：动的那一刻产品自己的轮询格就是"窗口回来了、世界接着走"的读数。-1 = 这一跑里
    #   它一次都没动（窗口没回来）。等的是可判事件，不设时长，等不到由这一格的预算收走
    @classmethod
    def until_the_world_starts(cls, start_polls, start_beats):
        budget = hidden_span_polls(cls.poll_ms) + cls.polls_for("grow") + 40
        while True:
            polls = cls.the_windows_own_polls()
            beats = resident_calls(cls.phases())
            if beats > start_beats:
                return polls, beats
            if polls - start_polls > budget:
                return -1, beats







    def test_the_export_preview_keeps_the_world_still(self):
        self.assertTrue(self.to_export.get("ok"), "set_preview(%r) did not run: %s"
                        % (EXPORT, fold(json.dumps(self.to_export))))
        problems = stopped_problems("the same window in the export preview", self.export_before, self.export_after,
                                    self.export_delta)
        self.assertEqual(problems, [], "\n".join(problems))


    def test_a_reset_world_turns_that_criterion_red(self):
        control = world_stays_put_problems("after undoing that edit", self.state_after_undo, 5)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        thrown_away = dict(self.state_after_undo)
        thrown_away["world_frame"] = -1
        problems = world_stays_put_problems("after undoing that edit", thrown_away, 5)
        self.assertTrue(problems, "an edit that threw the world away is still judged as fine")
        self.assertIn("-1", "\n".join(problems))
        restarted = dict(self.state_after_redo)
        restarted["world_frame"] = 0
        problems = world_stays_put_problems("after redoing that edit", restarted, 5)
        self.assertTrue(problems, "an edit that ran the world back to the start frame is still judged as fine")
        self.assertIn("0", "\n".join(problems))


    def test_the_world_starts_again_only_after_the_window_is_back(self):
        problems = hidden_start_problems("the same window from its opening", self.poll_ms, self.polls_at_open,
                                        self.started_polls, self.started_beats)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T114] the world first moved at poll tick %d of this run; the opening took %d of the about %d the"
              " hidden span is worth, and %d is the least of it this criterion lets pass"
              % (self.started_polls, self.polls_at_open, hidden_span_polls(self.poll_ms),
                 int(hidden_span_polls(self.poll_ms) * HIDDEN_START_SHARE)))


    def test_a_world_that_ran_from_the_first_poll_turns_that_criterion_red(self):
        control = hidden_start_problems("the same window from its opening", self.poll_ms, self.polls_at_open,
                                       self.started_polls, self.started_beats)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        problems = hidden_start_problems("the same window from its opening", self.poll_ms, self.polls_at_open, 3,
                                        self.started_beats)
        self.assertTrue(problems, "a window whose world started at the third poll tick is still judged as stopped"
                                  " while it was out of sight")
        joined = "\n".join(problems)
        self.assertIn("poll tick 3", joined, "the red does not name the poll tick it read: %r" % (problems,))
        self.assertIn(str(int(hidden_span_polls(self.poll_ms) * HIDDEN_START_SHARE)), joined,
                      "the red does not name the least it lets pass: %r" % (problems,))
        never = hidden_start_problems("the same window from its opening", self.poll_ms, self.polls_at_open, -1,
                                     self.started_beats)
        self.assertTrue(never, "a window that never came back is still judged as 'the world carries on'")
        self.assertIn("never moved", "\n".join(never))
        late = hidden_start_problems("the same window from its opening", self.poll_ms,
                                    int(hidden_span_polls(self.poll_ms) * HIDDEN_START_SHARE), 400, 40)
        self.assertTrue(late, "an opening that already outlasted the whole hidden span is still judged as a reading"
                              " of the stop")
        self.assertIn("the span has to be longer than the opening", "\n".join(late))


    def test_the_world_holds_still_while_the_window_is_out_of_sight(self):
        problems = hidden_beats_problems("the same window while it is out of sight", self.hidden_beats_held())
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T114] while out of sight the resident advancement moved %d time(s) over %d of the window's own poll"
              " ticks" % (self.hidden_beats_held(), self.hidden_span[1] - self.hidden_span[0]))


    def test_a_world_that_ran_out_of_sight_turns_that_criterion_red(self):
        self.assertEqual(hidden_beats_problems("the same window while it is out of sight", self.hidden_beats_held()),
                         [], "the control arm is red to begin with: %d beat(s) while hidden" % self.hidden_beats_held())
        problems = hidden_beats_problems("the same window while it is out of sight", 7)
        self.assertTrue(problems, "a world that ran 7 time(s) while the window was out of sight is still judged"
                                  " as stopped")
        self.assertIn("ran 7 time(s)", "\n".join(problems))





PLAY_TICKS = 5
PUSH_CALLS = ["mmdm.invoke_operator('set_frame', frame=%d)" % frame for frame in range(1, PLAY_TICKS + 1)]


#   同一次调用的两份写法：脚本里那一行，与探针为它印的 [STEP] 标签那一格（票 07：脚本那条输入的标签是
#   "算子名 + 参数"）。两列说的是同一件事，换的只是这一次输入怎么写的。
def frame_call(frame):
    return "mmdm.invoke_operator('set_frame', frame=%d)" % frame


def play_call(ticks):
    return "mmdm.invoke_operator('play', ticks=%d)" % ticks


def frame_label(frame):
    return "set_frame frame=%d" % frame


def play_label(ticks):
    return "play ticks=%d" % ticks
#   两条路走到同一帧时要交同一份世界：帧的全模型内容摘要退出默认路径之后，这一格由姿态水印
#   （廉价水印，仍然在默认路径上）与帧号/骨数说同一件事——多推了一拍物理，姿态当场不同。
WORLD_IDENTITY_CELLS = ("pose", "frame", "bones")


def one_advance_per_tick_problems(label, played, pushed, frame):
    problems = []
    for cell in WORLD_IDENTITY_CELLS:
        left = (played or {}).get(cell)
        right = (pushed or {}).get(cell)
        if not left or not right or "-" in (left, right):
            problems.append("%s: one of the two arms reports no %s (%r / %r): nothing was compared (a tick with no"
                            " reading of its own would pass this criterion)" % (label, cell, left, right))
            continue
        if left != right:
            problems.append("%s: the world %d tick(s) walked to reads %s %s while pushing the same %d frame(s)"
                            " one by one reads %s: one tick advanced the world more than once (the resident beat ran"
                            " inside the playing half)"
                            % (label, frame, cell, str(left)[:12], frame, str(right)[:12]))
    if not problems and not pushed:
        problems.append("%s: the pushed arm printed no world readings at all: this criterion judged nothing" % label)
    return problems


class TheFramePushCarriesItsPhysicsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.ops = door_lines(PENDULUM_MODEL, PENDULUM_MOTION) + [
            "mmdm.invoke_operator('set_preview', name=%r)" % REAL_TIME,
            frame_call(0),
            play_call(PLAY_TICKS)]
        cls.proc = run_probe(*cls.ops)
        cls.blob = (cls.proc.stdout or "") + (cls.proc.stderr or "")
        cls.printed_ops = ["new_project",
                           "add_model path=%s" % PENDULUM_MODEL,
                           "open_motion path=%s" % PENDULUM_MOTION,
                           "set_preview name=%s" % REAL_TIME,
                           frame_label(0),
                           play_label(PLAY_TICKS)]
        cls.steps, cls.physics, cls.timelines = probe_lines(cls.blob)
        cls.index_of = {}
        for index, step in cls.steps.items():
            cls.index_of.setdefault(step["op"], index)
        cls.push_ops = cls.ops[:len(cls.ops) - 1] + PUSH_CALLS
        cls.push_proc = run_probe(*cls.push_ops)
        cls.push_blob = (cls.push_proc.stdout or "") + (cls.push_proc.stderr or "")
        push_steps, cls.push_physics, _push_timelines = probe_lines(cls.push_blob)
        cls.push_index_of = {}
        for index, step in push_steps.items():
            cls.push_index_of.setdefault(step["op"], index)
        print("[T114] the probe (rc=%d): %s" % (cls.proc.returncode, fold(cls.blob, 1200)))
        print("[T114] the pushed arm (rc=%d) at frame %d: %s"
              % (cls.push_proc.returncode, PLAY_TICKS,
                 json.dumps({cell: str((cls.push_physics.get(cls.push_index_of.get(frame_label(PLAY_TICKS),
                                                                      -1)) or {}).get(cell))[:12]
                             for cell in WORLD_IDENTITY_CELLS}, sort_keys=True)))

    def test_one_tick_advances_the_world_once_and_not_twice(self):
        played = self.physics[self.index_of[play_label(PLAY_TICKS)]]
        pushed = self.push_physics[self.push_index_of[frame_label(PLAY_TICKS)]]
        problems = one_advance_per_tick_problems("the %d ticks against the same frames pushed" % PLAY_TICKS,
                                                 played, pushed, PLAY_TICKS)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T114] the clocked arm at frame %d: %s"
              % (PLAY_TICKS, json.dumps({cell: str(played.get(cell))[:12] for cell in WORLD_IDENTITY_CELLS},
                                        sort_keys=True)))

    def test_a_tick_that_advanced_the_world_twice_turns_that_criterion_red(self):
        played = self.physics[self.index_of[play_label(PLAY_TICKS)]]
        pushed = self.push_physics[self.push_index_of[frame_label(PLAY_TICKS)]]
        control = one_advance_per_tick_problems("the ticks against the pushed frames", played, pushed, PLAY_TICKS)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        doubled = dict(played)
        doubled["pose"] = "f" * 64
        problems = one_advance_per_tick_problems("the ticks against the pushed frames", doubled, pushed, PLAY_TICKS)
        self.assertTrue(problems, "a clocked arm that carries one frame's physics too many is still judged fine")
        joined = "\n".join(problems)
        self.assertIn("reads pose ffffffffffff", joined,
                      "the violation does not say which cell moved: %r" % (problems,))
        self.assertIn("f" * 12, joined)
        self.assertIn(str(pushed["pose"])[:12], joined)
        empty = dict(played)
        empty["pose"] = "-"
        problems = one_advance_per_tick_problems("the ticks against the pushed frames", empty, pushed, PLAY_TICKS)
        self.assertTrue(problems, "an arm that reports no pose watermark is still judged as compared")


if __name__ == "__main__":
    unittest.main(verbosity=2)
