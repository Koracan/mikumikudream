#!/usr/bin/env python3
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

import hashing                                  # noqa: E402
import tmp_root                                 # noqa: E402

TMP = tmp_root.tmp_dir("t114-world-keeps-running")

EXPORT = "export"
REAL_TIME = "real-time"

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
PENDULUM_MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
PENDULUM_MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")

# 一格 = 1000/30 ms 取整：这是定义，不是从被测代码现读的
TIMELINE_FPS = 30
BEAT_MS = 1000 // TIMELINE_FPS

RESIDENT_PHASE = "real_time_world_advance"
REPLAY_PHASE = "evaluation_replay"
ASSEMBLY_PHASE = "viewport_assembly"

ONE_GRID_MS = 33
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
HIDDEN_MS = 9000
INJECTION_ENV = "MMDM_WINDOW_HIDDEN_MS"
INJECTION_MARK = "is a TEST INJECTION"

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
    block = widgets.get("timeline")
    value = (block or {}).get(key) if isinstance(block, dict) else None
    return int(value) if isinstance(value, int) and not isinstance(value, bool) else missing


def injection_lines(lines):
    return [line for line in (lines or []) if INJECTION_ENV in line]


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


def resident_growth_problems(label, before, after, delta):
    problems = []
    beats = beats_of(delta)
    moved = handovers_of(after) - handovers_of(before)
    if beats <= 0:
        problems.append("%s: the resident advancement (%s) recorded not one beat (%s): the world did not keep"
                        " running" % (label, RESIDENT_PHASE, json.dumps(cell(delta, RESIDENT_PHASE))))
    if moved <= 0:
        problems.append("%s: the hand-over count did not move (%s -> %s): the window was never handed the world"
                        " this beat produced" % (label, handovers_of(before), handovers_of(after)))
    if identity_of(before) == identity_of(after):
        problems.append("%s: the viewport holds the same batch of bytes as before (%s) although the world kept"
                        " running" % (label, identity_of(after)[:12] or "(none)"))
    if viewport_frame_of(before) != viewport_frame_of(after):
        problems.append("%s: the viewport's own frame moved (%s -> %s): the world running must not push the cursor"
                        % (label, viewport_frame_of(before), viewport_frame_of(after)))
    return problems, beats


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


def the_clocks_own_numbers_problems(label, before, after, phase_beats, gap_polls, poll_ms):
    problems = []
    gap_beats = NOMINAL_BEATS_PER_S * (gap_polls * float(poll_ms) / 1000.0)
    for read, side in ((before, "before"), (after, "after")):
        lag = clock_cell(read, "schedule_lag_ms")
        if lag < 0:
            problems.append("%s: the %s reading carries no %s at all, so the clock's own promise is not visible"
                            " in this bracket" % (label, side, "schedule_lag_ms"))
        elif lag > ONE_GRID_MS:
            problems.append("%s: the clock reports a schedule lag of %d ms (%s the bracket) while one nominal"
                            " beat is %d ms: it owes its own schedule more than one whole grid, and at that point"
                            " it is supposed to have re-anchored to now" % (label, lag, side, BEAT_MS))
    walked = clock_cell(after, "beat_count") - clock_cell(before, "beat_count")
    if clock_cell(before, "beat_count") < 0 or clock_cell(after, "beat_count") < 0:
        problems.append("%s: the clock's own count is not in the widget reading at all (%s -> %s)"
                        % (label, before.get("timeline"), after.get("timeline")))
    else:
        allowance = 3 + int(gap_beats + 0.999) + int(0.05 * max(0, phase_beats) + 0.999)
        if abs(walked - phase_beats) > allowance:
            problems.append("%s: the clock walked %d beat(s) in this bracket while the phase account recorded"
                            " %d beat(s) (they may differ by at most %d: the two readings are %d of the window's"
                            " own poll ticks apart and both count one beat per tick): the clock's own count is not"
                            " the beats this world ran"
                            % (label, walked, phase_beats, allowance, gap_polls))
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


def replay_bracket_problems(label, delta, before_state, after_state, wanted_frame):
    problems = []
    replay = cell(delta, REPLAY_PHASE)
    if int(replay.get("calls") or 0) <= 0:
        problems.append("%s: the frame-advancing path did not run at all (%s counts %r) - the bracket judged"
                        " nothing" % (label, REPLAY_PHASE, replay.get("calls")))
    if number_of(after_state, "frame", -1) != wanted_frame:
        problems.append("%s: the cursor did not move to frame %d (it is %r): the frame-advancing half did not"
                        " happen" % (label, wanted_frame, after_state.get("frame")))
    if number_of(after_state, "world_frame", -2) != wanted_frame:
        problems.append("%s: after the naming read the world stands at frame %r while the cursor is at %r: the"
                        " frame that was pushed did not carry its own physics"
                        % (label, after_state.get("world_frame"), after_state.get("frame")))
    if beats_of(delta) != 0:
        problems.append("%s: the resident advancement (%s) ran %d time(s) inside the same bracket as the"
                        " frame-advancing path (%s, the cursor stood at frame %r before it): the two halves are"
                        " not mutually exclusive"
                        % (label, RESIDENT_PHASE, beats_of(delta), json.dumps(cell(delta, RESIDENT_PHASE)),
                           before_state.get("frame")))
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


def play_carries_the_physics_problems(label, before, play, play_state, wanted_frame):
    problems = []
    frame = play_state.get("frame")
    if number_of(play_state, "frame", -1) != wanted_frame:
        problems.append("%s: the ticks landed on frame %r, not %d" % (label, frame, wanted_frame))
    if int(play.get("stepper") or 0) != 1:
        problems.append("%s: the frame the ticks reached carries no physics stepper at all (%s)"
                        % (label, fold(json.dumps(play, sort_keys=True))))
    if int(play.get("advanced") or 0) != 1:
        problems.append("%s: the frame the ticks reached did not advance the world (%s)"
                        % (label, fold(json.dumps(play, sort_keys=True))))
    if not play.get("bone_sha256") or play.get("bone_sha256") == before.get("bone_sha256"):
        problems.append("%s: the bones of frame %d read %s while frame %s reads %s: the physics of the frames"
                        " the ticks pushed did not come along"
                        % (label, wanted_frame, str(play.get("bone_sha256", "-"))[:12], before.get("frame"),
                           str(before.get("bone_sha256", "-"))[:12]))
    if play.get("world_sha256") == before.get("world_sha256"):
        problems.append("%s: the world of frame %d reads the same sha as frame %s (%s)"
                        % (label, wanted_frame, before.get("frame"),
                           str(play.get("world_sha256", "-"))[:12]))
    return problems


#   这里原来判"一拍的循环只有互斥的两半"：读 src/gui/timeline_panel.cpp 的 tick()，数 resident_beat_()
#   的调用点、看它落在 !playing_ 那一支里、且在 session_->advance() 之前。反证是把那一行挪到分支外面再读一遍。
#     原来拦：一拍里两个半边同时跑 - 播放时的每一拍里，常驻那一半也把世界推进一次。
#     现在由谁拦：one_advance_per_tick_problems，两臂都是 probe 自己打印的读数 - 一臂用 play 算子走 n 拍，
#     一臂用 set_frame 逐帧推到同一帧，两臂的 world/bone/pose/vertex_sha256 必须逐位相同。常驻那一半在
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


def run_probe(*lines, **kwargs):
    if kwargs:
        raise TypeError("run_probe got a surplus keyword argument: %r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    env.pop(INJECTION_ENV, None)
    argv = [environment.exe, "window_probe", "--script", probe_script(lines)]
    return subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, cwd=ROOT)




class TheWindowThatKeepsRunningTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.port = Port(label="t114-resident", env={"QT_QPA_PLATFORM": "windows",
                                                    INJECTION_ENV: str(HIDDEN_MS)})
        if cls.port.port is None:
            raise AssertionError("the window opened no control port at all: %s" % fold("\n".join(cls.port.lines)))
        cls.injection_warning = injection_lines(cls.port.lines)
        cls.poll_ms = int(json.loads(run_cli("--api-json").stdout)["control_port"]["poll_interval_ms"])
        for label, code in (("open_model", "mmdm.invoke_operator('open_model', path=%r)['data']" % PENDULUM_MODEL),
                            ("open_motion", "mmdm.invoke_operator('open_motion', path=%r)['data']" % PENDULUM_MOTION)):
            answer = cls.run_script(code)
            if not answer.get("ok"):
                raise AssertionError("%s did not run: %s" % (label, fold(json.dumps(answer))))
        cls.opened = cls.state()

        cls.hidden_phases_before = cls.phases()
        cls.hidden_before = cls.widgets()
        cls.hidden_span = cls.wait_for_polls("hidden", cls.the_windows_own_polls())
        cls.hidden_after = cls.widgets()
        cls.hidden_phases_after = cls.phases()
        cls.hidden_delta = phase_delta(cls.hidden_phases_before, cls.hidden_phases_after)

        cls.bracket_phases_before = cls.phases()
        cls.bracket_before_state = cls.state()
        cls.bracket_answer = cls.run_script("mmdm.invoke_operator('set_frame', frame=5)['data']\nmmdm.invoke_operator('appearance')['data']")
        cls.bracket_after_state = cls.state()
        cls.bracket_phases_after = cls.phases()
        cls.bracket_delta = phase_delta(cls.bracket_phases_before, cls.bracket_phases_after)
        # 按需读一次读数也会把世界交出去一次，所以不能用 handovers 判节拍是否回来
        cls.hide_covers_polls = (int(math.ceil(HIDDEN_MS / float(cls.poll_ms)))
                                 + 2 * cls.polls_for("grow") + 20)
        cls.showed_again = False
        beats_when_hidden = resident_calls(cls.hidden_phases_after)
        while cls.the_windows_own_polls() - cls.hidden_span[0] < cls.hide_covers_polls:
            if resident_calls(cls.phases()) != beats_when_hidden:
                cls.showed_again = True
                break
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
        cls.reloaded = [cls.run_script("mmdm.invoke_operator('open_model', path=%r)['data']" % PENDULUM_MODEL),
                        cls.run_script("mmdm.invoke_operator('open_motion', path=%r)['data']" % PENDULUM_MOTION)]
        cls.reload_phases_before = cls.phases()
        cls.reload_before = cls.widgets()
        cls.reload_span = cls.wait_for_polls("reload")
        cls.reload_after = cls.widgets()
        cls.reload_phases_after = cls.phases()
        cls.reload_delta = phase_delta(cls.reload_phases_before, cls.reload_phases_after)

        print("[T114] the injection line: %s" % fold("\n".join(cls.injection_warning)))
        print("[T114] hidden: %d of the window's own poll ticks (the injected window hides it for the first %d"
              " ms), handovers %s -> %s, identity %s -> %s; the window showed up again inside that window: %s"
              % (cls.hidden_span[1] - cls.hidden_span[0], HIDDEN_MS, handovers_of(cls.hidden_before),
                 handovers_of(cls.hidden_after), identity_of(cls.hidden_before)[:12] or "(none)",
                 identity_of(cls.hidden_after)[:12] or "(none)", cls.showed_again))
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


    def test_the_visibility_instrument_is_armed_and_names_itself(self):
        self.assertTrue(self.injection_warning,
                        "the window never printed the line of $%s: the instrument is not armed, so the 'it stops"
                        " while it is not visible' half of this module would judge nothing:\n%s"
                        % (INJECTION_ENV, fold("\n".join(self.port.lines))))
        joined = "\n".join(self.injection_warning)
        self.assertIn(INJECTION_ENV, joined, joined)
        self.assertIn(INJECTION_MARK, joined, joined)
    def test_the_hidden_span_this_module_reads_fits_inside_the_window_it_hides(self):
        problems = []
        span_ticks = self.polls_for("hidden")
        span_ms = span_ticks * self.poll_ms
        if span_ms * 2 > HIDDEN_MS:
            problems.append("the hidden span is %d of the window's own poll ticks (%d ms at the declared %d ms"
                            " per tick) while the injected window ($%s) hides the window for only %d ms: those"
                            " readings could fall outside the hidden window - the instrument's own premise, not"
                            " the product's behaviour"
                            % (span_ticks, span_ms, self.poll_ms, INJECTION_ENV, HIDDEN_MS))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_injected_window_put_the_window_back_up_again(self):
        self.assertTrue(self.showed_again,
                        "the window never handed the world over again within the poll counts that cover the"
                        " injected window ($%s=%d ms ~ %d of its own ticks) plus one span: the 'it carries on"
                        " once it is visible again' half of this module judged nothing (the premise of the"
                        " instrument, not the product's behaviour)"
                        % (INJECTION_ENV, HIDDEN_MS, self.hide_covers_polls))

    def test_the_real_window_starts_in_the_real_time_preview(self):
        problems = []
        if self.opened.get("preview") != REAL_TIME:
            problems.append("a real-display window opened the session in %r, not %r: the resident loop of this"
                            " module would never run" % (self.opened.get("preview"), REAL_TIME))
        if self.opened.get("has_model") is not True:
            problems.append("the session carries no model: %s" % fold(json.dumps(self.opened, sort_keys=True)))
        if number_of(self.opened, "world_frame", -2) != number_of(self.opened, "frame", -1):
            problems.append("the world does not stand on the cursor's frame after the load: world_frame=%r"
                            " frame=%r" % (self.opened.get("world_frame"), self.opened.get("frame")))
        self.assertEqual(problems, [], "\n".join(problems))


    def test_a_window_that_is_not_visible_keeps_the_world_still(self):
        problems = stopped_problems("the window while it is hidden", self.hidden_before, self.hidden_after,
                                    self.hidden_delta)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_hidden_window_that_keeps_running_turns_that_criterion_red(self):
        control = stopped_problems("the window while it is hidden", self.hidden_before, self.hidden_after,
                                   self.hidden_delta)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        moved = dict(self.hidden_after)
        moved["handovers"] = handovers_of(self.hidden_after) + 7
        problems = stopped_problems("the window while it is hidden", self.hidden_before, moved, self.hidden_delta)
        self.assertTrue(problems, "a window that was hidden and yet handed the world over seven times is still"
                                  " judged as fine")
        self.assertIn("7", "\n".join(problems))
        drifted = dict(self.hidden_after)
        drifted["viewport"] = dict(viewport_of(self.hidden_after))
        drifted["viewport"]["identity"] = "f" * 64
        problems = stopped_problems("the window while it is hidden", self.hidden_before, drifted, self.hidden_delta)
        self.assertTrue(problems, "a hidden window whose viewport moved on is still judged as fine")
        self.assertIn("f" * 12, "\n".join(problems))
        ran = dict(self.hidden_delta)
        ran[RESIDENT_PHASE] = {"calls": 3, "ms": 1.0}
        problems = stopped_problems("the window while it is hidden", self.hidden_before, self.hidden_after, ran)
        self.assertTrue(problems, "a hidden window whose resident advancement recorded three beats is still"
                                  " judged as fine")
        self.assertIn(RESIDENT_PHASE, "\n".join(problems))


    def test_the_frame_advancing_path_runs_without_a_resident_beat_in_the_same_bracket(self):
        problems = replay_bracket_problems("the bracket that pushes a frame", self.bracket_delta,
                                           self.bracket_before_state, self.bracket_after_state, 5)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_bracket_that_also_counts_a_resident_beat_turns_that_criterion_red(self):
        control = replay_bracket_problems("the bracket that pushes a frame", self.bracket_delta,
                                          self.bracket_before_state, self.bracket_after_state, 5)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        both = dict(self.bracket_delta)
        both[RESIDENT_PHASE] = {"calls": 4, "ms": 0.5}
        problems = replay_bracket_problems("the bracket that pushes a frame", both, self.bracket_before_state,
                                           self.bracket_after_state, 5)
        self.assertTrue(problems, "a bracket in which the frame-advancing path and the resident advancement both"
                                  " ran is still judged as fine")
        self.assertIn(RESIDENT_PHASE, "\n".join(problems))
        stale = dict(self.bracket_after_state)
        stale["world_frame"] = 0
        problems = replay_bracket_problems("the bracket that pushes a frame", self.bracket_delta,
                                           self.bracket_before_state, stale, 5)
        self.assertTrue(problems, "a frame that was pushed without its physics is still judged as fine")
        self.assertIn("world", "\n".join(problems))
        none = dict(self.bracket_delta)
        none[REPLAY_PHASE] = {"calls": 0, "ms": 0.0}
        problems = replay_bracket_problems("the bracket that pushes a frame", none, self.bracket_before_state,
                                           self.bracket_after_state, 5)
        self.assertTrue(problems, "a bracket in which nothing replayed at all is still judged as fine")
        self.assertIn(REPLAY_PHASE, "\n".join(problems))

    def test_a_standing_window_keeps_the_world_running_without_moving_the_cursor(self):
        problems, beats = resident_growth_problems("the window while nobody operates it", self.grow_before,
                                                   self.grow_after, self.grow_delta)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertGreater(beats, 0)
        problems = resident_phase_problems("the visible stretch", self.grow_delta,
                                           handovers_of(self.grow_after) - handovers_of(self.grow_before))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_standing_window_that_moves_the_cursor_turns_that_criterion_red(self):
        control, beats = resident_growth_problems("the window while nobody operates it", self.grow_before,
                                                  self.grow_after, self.grow_delta)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        moved = dict(self.grow_after)
        moved["viewport"] = dict(viewport_of(self.grow_after))
        moved["viewport"]["frame"] = number_of(viewport_of(self.grow_after), "frame", 0) + 1
        problems, _ = resident_growth_problems("the window while nobody operates it", self.grow_before, moved,
                                               self.grow_delta)
        self.assertTrue(problems, "a resident loop that pushed the cursor is still judged as fine")
        self.assertIn("cursor", "\n".join(problems))
        frozen = dict(self.grow_delta)
        frozen[RESIDENT_PHASE] = {"calls": 0, "ms": 0.0}
        problems, frozen_beats = resident_growth_problems("the window while nobody operates it", self.grow_before,
                                                          self.grow_after, frozen)
        self.assertTrue(problems, "a window whose resident advancement recorded nothing is still judged as fine")
        self.assertIn(RESIDENT_PHASE, "\n".join(problems))
        self.assertEqual(frozen_beats, 0)


    def test_the_clocks_own_two_numbers_account_for_the_same_beats(self):
        problems = the_clocks_own_numbers_problems("the visible stretch", self.grow_before, self.grow_after,
                                                   beats_of(self.grow_delta), self.grow_gap_polls, self.poll_ms)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T114] the clock's own cells over the idle bracket: beat_count %s -> %s, schedule_lag_ms %s ->"
              " %s, the phase account recorded %d beat(s) over %d of the window's own poll ticks (the two"
              " readings are %d tick(s) apart)"
              % (clock_cell(self.grow_before, "beat_count"), clock_cell(self.grow_after, "beat_count"),
                 clock_cell(self.grow_before, "schedule_lag_ms"), clock_cell(self.grow_after,
                                                                             "schedule_lag_ms"),
                 beats_of(self.grow_delta), self.grow_span[1] - self.grow_span[0], self.grow_gap_polls))

    def test_a_clock_that_is_not_the_beats_turns_that_criterion_red(self):
        control = the_clocks_own_numbers_problems("the visible stretch", self.grow_before, self.grow_after,
                                                  beats_of(self.grow_delta), self.grow_gap_polls, self.poll_ms)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        beats = beats_of(self.grow_delta)
        frozen = dict(self.grow_after)
        frozen["timeline"] = dict(self.grow_after.get("timeline") or {})
        frozen["timeline"]["beat_count"] = clock_cell(self.grow_before, "beat_count")
        problems = the_clocks_own_numbers_problems("the visible stretch", self.grow_before, frozen, beats,
                                                   self.grow_gap_polls, self.poll_ms)
        self.assertTrue(problems, "a clock whose own count stood still while %d beat(s) ran is still judged as"
                                  " fine" % beats)
        joined = "\n".join(problems)
        self.assertIn("0 beat(s)", joined, joined)
        self.assertIn(str(beats), joined, joined)
        late = dict(self.grow_after)
        late["timeline"] = dict(self.grow_after.get("timeline") or {})
        late["timeline"]["schedule_lag_ms"] = 10 * ONE_GRID_MS
        problems = the_clocks_own_numbers_problems("the visible stretch", self.grow_before, late, beats,
                                                   self.grow_gap_polls, self.poll_ms)
        self.assertTrue(problems, "a clock that owes its own schedule ten whole grids is still judged as fine")
        joined = "\n".join(problems)
        self.assertIn(str(10 * ONE_GRID_MS), joined, joined)
        self.assertIn(str(BEAT_MS), joined, joined)
        missing = dict(self.grow_after)
        missing["timeline"] = dict(self.grow_after.get("timeline") or {})
        missing["timeline"].pop("schedule_lag_ms", None)
        problems = the_clocks_own_numbers_problems("the visible stretch", self.grow_before, missing, beats,
                                                   self.grow_gap_polls, self.poll_ms)
        self.assertTrue(problems, "a widget reading without the clock's own schedule lag is still judged as"
                                  " fine")
        self.assertIn("schedule_lag_ms", "\n".join(problems))

    def test_the_resident_beat_is_accounted_by_its_own_name_and_not_as_a_replay(self):
        moved = handovers_of(self.grow_after) - handovers_of(self.grow_before)
        ran_inside = int(self.grow_commands_after or -1) - int(self.grow_commands_before or -2)
        self.assertEqual(ran_inside, 0,
                         "a session action ran inside the 'idle' bracket (account_lines %r -> %r), so it does not"
                         " judge a beat-only stretch" % (self.grow_commands_before, self.grow_commands_after))
        self.assertGreater(moved, 0,
                           "the resident beat handed over NOT ONE batch inside the bracket: then this stretch"
                           " judges nothing")
        problems = resident_phase_problems("the visible stretch", self.grow_delta, moved)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T114] the idle bracket (beats only, no session action in between): account_lines %s -> %s,"
              " resident calls %d / ms %s, evaluation_replay calls %d"
              % (self.grow_commands_before, self.grow_commands_after, beats_of(self.grow_delta),
                 cell(self.grow_delta, RESIDENT_PHASE)["ms"], cell(self.grow_delta, REPLAY_PHASE)["calls"]))

    def test_a_beat_recorded_as_a_replay_turns_that_criterion_red(self):
        moved = handovers_of(self.grow_after) - handovers_of(self.grow_before)
        control = resident_phase_problems("the visible stretch", self.grow_delta, moved)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        as_a_replay = dict(self.grow_delta)
        as_a_replay[RESIDENT_PHASE] = {"calls": 0, "ms": 0.0}
        as_a_replay[REPLAY_PHASE] = {"calls": moved, "ms": 1.0}
        problems = resident_phase_problems("the visible stretch", as_a_replay, moved)
        self.assertTrue(problems, "a beat that was recorded as a replay is still judged as fine")
        joined = "\n".join(problems)
        self.assertIn(RESIDENT_PHASE, joined)
        self.assertIn(REPLAY_PHASE, joined)
        self.assertIn(str(moved), joined)
        missing = dict(self.grow_delta)
        missing.pop(RESIDENT_PHASE, None)
        problems = resident_phase_problems("the visible stretch", missing, moved)
        self.assertTrue(problems, "a phase reading without the resident name is still judged as fine")
        self.assertIn(RESIDENT_PHASE, "\n".join(problems))


    def test_the_world_carries_on_without_making_up_the_time_it_was_stopped(self):
        beats = beats_of(self.resume_delta)
        problems = no_catch_up_problems("the stretch after switching back to the real-time preview", beats,
                                        self.resume_walked, self.export_stopped_beats)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_world_that_makes_up_the_stopped_time_turns_that_criterion_red(self):
        beats = beats_of(self.resume_delta)
        control = no_catch_up_problems("the stretch after switching back", beats, self.resume_walked,
                                       self.export_stopped_beats)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        made_up = int(round(self.resume_walked + self.export_stopped_beats))
        problems = no_catch_up_problems("the stretch after switching back", made_up, self.resume_walked,
                                        self.export_stopped_beats)
        self.assertTrue(problems, "a world that caught up with the real time it lost is still judged as fine")
        joined = "\n".join(problems)
        self.assertIn("made up", joined)
        self.assertIn(str(made_up), joined)


    def test_the_export_preview_keeps_the_world_still(self):
        self.assertTrue(self.to_export.get("ok"), "set_preview(%r) did not run: %s"
                        % (EXPORT, fold(json.dumps(self.to_export))))
        problems = stopped_problems("the same window in the export preview", self.export_before, self.export_after,
                                    self.export_delta)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_an_export_preview_that_keeps_running_turns_that_criterion_red(self):
        control = stopped_problems("the same window in the export preview", self.export_before, self.export_after,
                                   self.export_delta)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        ignored = dict(self.export_after)
        ignored["handovers"] = handovers_of(self.export_after) + 11
        problems = stopped_problems("the same window in the export preview", self.export_before, ignored,
                                    self.export_delta)
        self.assertTrue(problems, "an export preview that kept running is still judged as fine")
        self.assertIn("11", "\n".join(problems))

    def test_switching_back_to_the_real_time_preview_starts_it_again(self):
        problems, beats = resident_growth_problems("the stretch after switching back to the real-time preview",
                                                   self.resume_before, self.resume_after, self.resume_delta)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertGreater(beats, 0)


    def test_scrubbing_editing_undoing_and_redoing_never_reset_the_world(self):
        for label, state in (("after scrubbing to frame 5", self.state_after_scrub),
                             ("after editing a pose component", self.state_after_edit),
                             ("after undoing that edit", self.state_after_undo),
                             ("after redoing that edit", self.state_after_redo)):
            with self.subTest(step=label):
                problems = world_stays_put_problems(label, state, 5)
                self.assertEqual(problems, [], "\n".join(problems))
        self.assertTrue(self.edit_answer.get("ok"), "the edit did not run at all: %s"
                        % fold(json.dumps(self.edit_answer)))
        self.assertTrue(self.undo_answer.get("ok"), "the undo did not run at all: %s"
                        % fold(json.dumps(self.undo_answer)))
        self.assertTrue(self.redo_answer.get("ok"), "the redo did not run at all: %s"
                        % fold(json.dumps(self.redo_answer)))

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

    def test_the_world_carries_on_again_after_the_edit(self):
        problems, beats = resident_growth_problems("the stretch after the edit was named", self.after_edit_before,
                                                   self.after_edit_after, self.after_edit_delta)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertGreater(beats, 0)


    def test_without_a_session_there_is_no_loop(self):
        self.assertIs(self.state_after_new_project.get("has_session"), False,
                      "new_project left a session behind: %s" % fold(json.dumps(self.state_after_new_project)))
        problems = stopped_problems("the window without a session", self.empty_before, self.empty_after,
                                    self.empty_delta)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertTrue(all(answer.get("ok") for answer in self.reloaded),
                        "reloading the fixture after the new project did not run: %s"
                        % fold(json.dumps(self.reloaded)))
        problems, beats = resident_growth_problems("the same window after reloading", self.reload_before,
                                                   self.reload_after, self.reload_delta)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertGreater(beats, 0, "the same window never ran a beat again after the reload")

    def test_a_loop_without_a_session_turns_that_criterion_red(self):
        control = stopped_problems("the window without a session", self.empty_before, self.empty_after,
                                   self.empty_delta)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        ran = dict(self.empty_delta)
        ran[RESIDENT_PHASE] = {"calls": 5, "ms": 0.5}
        problems = stopped_problems("the window without a session", self.empty_before, self.empty_after, ran)
        self.assertTrue(problems, "a loop that runs without a session is still judged as fine")
        self.assertIn(RESIDENT_PHASE, "\n".join(problems))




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
WORLD_IDENTITY_CELLS = ("world_sha256", "bone_sha256", "pose_sha256", "vertex_sha256")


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
        cls.ops = ["mmdm.invoke_operator('open_model', path=%r)" % PENDULUM_MODEL,
                   "mmdm.invoke_operator('open_motion', path=%r)" % PENDULUM_MOTION,
                   "mmdm.invoke_operator('set_preview', name=%r)" % REAL_TIME,
                   frame_call(0),
                   play_call(PLAY_TICKS)]
        cls.proc = run_probe(*cls.ops)
        cls.blob = (cls.proc.stdout or "") + (cls.proc.stderr or "")
        cls.printed_ops = ["open_model path=%s" % PENDULUM_MODEL,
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

    def test_the_probe_ran_the_whole_string_and_the_cell_is_real_time(self):
        self.assertEqual(self.proc.returncode, 0, "the window probe went red: %s" % fold(self.blob, 2000))
        for index, printed in enumerate(self.printed_ops):
            self.assertIn(printed, self.index_of, "the probe printed no [STEP] line for %r: %s"
                          % (printed, fold(self.blob, 2000)))
            self.assertEqual(self.index_of[printed], index,
                             "the probe ran %r at op %d, not %d: %s"
                             % (printed, self.index_of[printed], index, fold(self.blob, 2000)))
        self.assertEqual(self.steps[self.index_of[frame_label(0)]]["state"].get("preview"), REAL_TIME,
                         "the cell was not switched to the real-time preview, so the ticks below would judge the"
                         " export path: %s" % self.steps[self.index_of[frame_label(0)]]["state"])

    def test_playing_pushes_the_frame_and_every_frame_carries_its_physics(self):
        zero = self.index_of[frame_label(0)]
        play = self.index_of[play_label(PLAY_TICKS)]
        self.assertLess(zero, play, "the probe ran the ticks before it stood on frame 0: %s" % fold(self.blob))
        problems = play_carries_the_physics_problems("the %d ticks" % PLAY_TICKS, self.physics[zero],
                                                     self.physics[play], self.steps[play]["state"], PLAY_TICKS)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(int(self.timelines[play].get("matched", "0")), 1,
                         "the timeline panel and the session do not stand on the same frame after the ticks: %s"
                         % self.timelines[play])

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
        doubled["world_sha256"] = "f" * 64
        problems = one_advance_per_tick_problems("the ticks against the pushed frames", doubled, pushed, PLAY_TICKS)
        self.assertTrue(problems, "a clocked arm that carries one frame's physics too many is still judged fine")
        joined = "\n".join(problems)
        self.assertIn("world_sha256", joined)
        self.assertIn("f" * 12, joined)
        self.assertIn(str(pushed["world_sha256"])[:12], joined)
        empty = dict(played)
        empty["vertex_sha256"] = "-"
        problems = one_advance_per_tick_problems("the ticks against the pushed frames", empty, pushed, PLAY_TICKS)
        self.assertTrue(problems, "an arm that reports no vertex identity is still judged as compared")
        self.assertIn("nothing was compared", "\n".join(problems))

    def test_ticks_that_leave_the_physics_behind_turn_that_criterion_red(self):
        zero = self.index_of[frame_label(0)]
        play = self.index_of[play_label(PLAY_TICKS)]
        control = play_carries_the_physics_problems("the ticks", self.physics[zero], self.physics[play],
                                                    self.steps[play]["state"], PLAY_TICKS)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        frozen = dict(self.physics[play])
        frozen["advanced"] = 0
        problems = play_carries_the_physics_problems("the ticks", self.physics[zero], frozen,
                                                     self.steps[play]["state"], PLAY_TICKS)
        self.assertTrue(problems, "a play whose frames did not advance the world is still judged as fine")
        self.assertIn("advance", "\n".join(problems))
        stale = dict(self.physics[play])
        stale["bone_sha256"] = self.physics[zero]["bone_sha256"]
        problems = play_carries_the_physics_problems("the ticks", self.physics[zero], stale,
                                                     self.steps[play]["state"], PLAY_TICKS)
        self.assertTrue(problems, "a play whose frames kept the bones of frame 0 is still judged as fine")
        self.assertIn(str(self.physics[zero]["bone_sha256"])[:12], "\n".join(problems))
        stuck = dict(self.steps[play]["state"])
        stuck["frame"] = "0"
        problems = play_carries_the_physics_problems("the ticks", self.physics[zero], self.physics[play], stuck,
                                                     PLAY_TICKS)
        self.assertTrue(problems, "a play that never moved the cursor is still judged as fine")
        self.assertIn("0", "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
