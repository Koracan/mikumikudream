#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程（**两次**），所以它在 tests/run_all_collect.py 的
#   WINDOW_COLD_START_BUDGETS 里有一笔预算：一台**真显示**的控制端口（本模块唯一那台真窗口：常驻循环那一整族读数
#   —— 静置在涨 / 隐藏即停 / 重新可见后接着走且不追补 / 切到导出必停 / 帧号与世界帧号一个字不变 / 相位的名字 ——
#   全部在它身上读），加一台**离屏**窗口探针（play:<n>：推帧那一半真的把那一帧的物理量带上了）。
"""实时预览下世界自己往下走：按节拍推一帧的物理量，不推播放头、不追补、不可见就停、导出下必停。

判的是**行为与读数**，而且读数只从**一次真跑**里取：控制端口那条按需的 readings（state / widgets / phases），
加上窗口探针自己印出来的那几行（[STEP] / [TIMELINE] / [PHYSICS]）。一个字都不读产品源码 —— 只有一条**形状**
判据例外（同一个 tick 里推帧与常驻互斥），它读的是那一处 tick 的文本，因为那一条**读不出来**：相位那一块只有
控制端口答（op=phases），而播放只有窗口探针那条 op 能驱动（play:<n>；时间轴那一个节拍器只有这两条入口），
所以"播放中的那一相"在同一台窗口上读不到。形状那一条与两条行为读数合起来钉住它。

这一票要买的东西（票面八条）：

* **静置时世界在走，而帧号一个字不变**：没人操作的这段时间里视口身份与移交计数在涨，视口自己那一格与
  世界帧号都不动。反证：喂给"什么都没动"的读数必须红。
* **一个循环、两件事互斥**：播放推帧（那一帧的物理量跟着来）、非播放且这一格是实时预览时才续走世界。
  前者读窗口探针（帧号真的走、那一帧真的推进过 substeps、字节换了），后者读控制端口（续走那一笔有自己的
  相位名），两者之间的"同一个 tick 只有一件"读那一处 tick 的文本（反证：把常驻那一笔改成无条件调用 ⇒ 红）。
* **不读挂钟、不追补**：落后就落后。读数只能解释成"按可见的节拍走了几步"——反证是"把停住那一段补回来"的那份读数，它必须红。
* **不可见（隐藏 / 最小化）即停，重新可见后接着走**：本模块的器械是 $MMDM_WINDOW_HIDDEN_MS=<n>
  （窗口建好时读一次：先把窗口隐藏 n 毫秒再显示回来，stderr 上有一行 [WARN] ... is a TEST INJECTION ...）。
  隐藏的那一段里什么都不涨（身份、移交、相位三样都不动），显示回来之后接着走 —— 而且只按可见的节拍走。
* **导出预览下必停**：切到导出之后同样静置什么都不涨；切回实时接着走。
* **没有会话 / 没有模型时没有循环**：新建工程之后（会话清空）静置什么都不涨，而同一台窗口上重新装载
  之后又涨 —— 所以上面那条红的是"没有会话"，不是"循环坏了"。（"没有模型"与"没有会话"是同一个可达形状：
  工程文件那条读法**拒绝**一份没有模型实例的文件，所以一个会话身上总是至少有一个模型。）
* **实时下播放、擦洗、撤销、重做都不重置世界**：帧号与世界帧号一直站在同一帧上（世界不会被扔回起始帧，
  也不变成"没有世界"）。
* **常驻那一笔耗时有自己的名字**：相位读数里 real_time_world_advance 的 calls 与 ms 两格都在动；
  而且**静置一个括号**（括号里只有节拍、一条请求都没有）时 evaluation_replay **一格都不许动** —— 那段时间里
  游标没动、世界没重建，一次重放都没有（反证：把这一拍的账记成 evaluation_replay 的那份读数必须红，
  而且要点名它比的是"重放记了几笔"与"这几拍一共走了几步"）。导出那条路的记账一个字都不许变。

每条判据都是一个纯函数：喂给真读数必须绿，喂给弄坏的读数必须红并点名它比的是哪两个数；控制臂先自证真读数本来是绿的。

夹具是仓库里那对单关节摆（4 根骨、动作只有 0 与 40 两帧）：这一票判的是"世界怎么往下走"，不是资产。
"""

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

from test_13_gui_shell import gui_environment   # noqa: E402
from test_92_control_port import Port           # noqa: E402 —— 既有那个起真窗口的 harness
#   票 06：那几段跨度的**证人**是产品自报的那两格 —— 窗口自己那一格计数与它声明的一格有多久。
from control_port_support import WINDOW_OP, run_cli   # noqa: E402

import tmp_root                                 # noqa: E402

TMP = tmp_root.tmp_dir("t114-world-keeps-running")

#: 这一格的两个取值：真窗口缺省实时预览，导出那一份是可复现的那一份。
EXPORT = "export"
REAL_TIME = "real-time"

#: 夹具（仓里那份小的单关节摆）：这一票判的不是资产。
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
PENDULUM_MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
PENDULUM_MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")

#: 一拍（毫秒）：一拍的定义是每秒 30 拍，取整到整毫秒（1000 / 30）。
#: 期望值从**节拍的定义**来，不是从被测代码现读的那一份（否则"没在走"与"节拍变了"分不开）。
TIMELINE_FPS = 30
BEAT_MS = 1000 // TIMELINE_FPS

#: 常驻那一笔在相位读数里的**自己的名字**（产品那一侧同一组名字；判据按名字取值）。
RESIDENT_PHASE = "real_time_world_advance"
REPLAY_PHASE = "evaluation_replay"
ASSEMBLY_PHASE = "viewport_assembly"

#: 一格名义周期（30fps 的一拍 = 1000/30 ms）。日程落后超过它就说明钟欠它自己的日程一整格。
ONE_GRID_MS = 33
#: 名义节拍（拍/秒）。期望值来自**定义**（30），不从被测实现现读。
NOMINAL_BEATS_PER_S = 30.0

#: 那几段"等一段"的跨度（秒）：**这一族器械的定义**，不是量出来的读数。判据不掐表 —— 它把每一段
#: 换算成**窗口自己那一格计数**（window.event_polls；走一格多久由产品自己声明的 poll_interval_ms 说），
#: 然后等那个计数走满那么多格（见 wait_for_polls）。
SPAN_S = {
    "hidden": 0.8,
    "grow": 0.9,
    "export": 1.5,
    "resume": 0.7,
    "after_edit": 0.6,
    "empty": 0.8,
    "reload": 0.6,
}

#: 本模块的器械：$MMDM_WINDOW_HIDDEN_MS=<n>。它**先隐藏、后显示回来**，所以"不可见即停"与"重新可见后接着走"
#: 这两半在同一台窗口上判得到。n 读得大一点：隐藏那一段要盖住下面那几次读取（读之前先看表，落在窗外就是红的）。
HIDDEN_MS = 9000
INJECTION_ENV = "MMDM_WINDOW_HIDDEN_MS"
INJECTION_MARK = "is a TEST INJECTION"

#: 探针的那几行：一条 op 的结论（它带 state=，里面有 frame= / preview= / has_model=）与这一帧的物理读数。
#: 那一行里 op 文本是**原样**印出来的（它可以带空格：一个 `console:` 的 op 就是一整段代码），
#: 所以 op 那一格读到 " ok=" 之前为止 —— 拿 \S+ 读会把一条带空格的 op 切成半个名字。
STEP_LINE = re.compile(r"^\[STEP\] window op (\d+) (?P<op>.*?) ok=[01] status=\S+ "
                       r".*?state=(?P<state>.*?) upload_error=")
PHYSICS_LINE = re.compile(r"^\[PHYSICS\] window op (\d+) ")
TIMELINE_LINE = re.compile(r"^\[TIMELINE\] window op (\d+) ")

#: 形状那一条读的文件：同一个 tick 的两个分支只在这一处。
PANEL_SOURCE = os.path.join("src", "gui", "timeline_panel.cpp")


def fold(text, limit=1400):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


# ------------------------------------------------------------------ 读数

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
    """两次相位读数之差：按**名字**减，不假设顺序，也不假设只有这几个名字。"""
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
    """这一段里常驻那一拍走了几次（按它自己的名字读）。"""
    return int(cell(delta, RESIDENT_PHASE).get("calls") or 0)


def resident_calls(phases):
    """一次相位读数里常驻那一拍自己的调用数（按时钟的名字读；取不到就是 0）。"""
    block = (phases or {}).get(RESIDENT_PHASE)
    return int(block.get("calls") or 0) if isinstance(block, dict) else 0


def clock_cell(widgets, key, missing=-1):
    """钟自己的两个数里的一格（`widgets["timeline"][key]`）；取不到就是 missing（不许当成 0）。"""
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


# ------------------------------------------------------------------ 纯判据函数

def stopped_problems(label, before, after, delta):
    """循环该停着的时候：视口身份、移交计数、这一拍自己的相位三样一个都不许动。空 = 一致。"""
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
    """循环该走着的时候：身份与移交在涨，而帧号一个字不变。返回 (problems, beats)。空 = 一致。"""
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
    """常驻那一笔耗时**自己的名字**：每一拍只按那个名字记一次，而且两格都在动。空 = 一致。

    「走了几拍」这个数**不**从那一相自己读（那会空转），两个独立的格子各钉一半：
      * **装配那一相**与它在**同一个括号**里（一次移交 = 一次装配），所以两者必须**一格不差**；
      * **窗口被交了几次**是另一条缝上的读数（先读 widgets 再读 phases，两个括号不是同一段），
        所以它只给下界：相位那一格**不许**比它少（少了就是那些拍没记在自己名下）。
    """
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
    #   这一段里**一条请求都没有**（括号里只有节拍）：游标一格没动、世界一次没重建 ⇒ 重放那一相
    #   必须一格都不动。它要是跟着节拍涨，读它的人就会以为"又重放了一遍"（而那一笔其实是这一拍的）。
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
    """钟自己的两个数（已走拍数 / 日程落后）与那一格相位账：三样独立读数必须互相说得通。空 = 一致。

    为什么这么判：
      * **日程落后 <= 一格**是钟自己报的数。超过一格就意味着它欠自己的日程一整格，而按定义它那时本该
        重锚到"现在"（欠账丢掉）—— 所以这个数一旦越界，"落后只丢不补"就不是它自己在说的话；
      * **那两个计数器数的是同一批拍**：相位那一笔（`real_time_world_advance.calls`）与钟自己的已走
        拍数是两条独立入口上的读数，同一段静置里它们的差只允许是**这一次运行自己量出来的那两小段空档**
        里跨过去的拍，再加一个小的记账余量（实测 200 拍上差 0~2 拍）。差得更多就是"这两个数数的不是
        同一件事"：冻结的计数器、翻倍的计数器、中途被重新起锚（清成 0）的计数器都落在这里。
    """
    problems = []
    #   那两小段空档（两个按需读数之间）也是**计数**：几格 x 产品自己声明的一格多久 = 几拍。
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
        #   这一次运行自己的孔径：两个按需读数之间那两小段空档里至多跨过几拍（读数之间的**格数** x 产品
        #   自己声明的一格多久 x "一拍 1/30 s" 这条定义），加一个 5% 的记账余量 —— 两条入口的计数器都
        #   单调，同一段静置里它们数的就是同一批拍。
        allowance = 3 + int(gap_beats + 0.999) + int(0.05 * max(0, phase_beats) + 0.999)
        if abs(walked - phase_beats) > allowance:
            problems.append("%s: the clock walked %d beat(s) in this bracket while the phase account recorded"
                            " %d beat(s) (they may differ by at most %d: the two readings are %d of the window's"
                            " own poll ticks apart and both count one beat per tick): the clock's own count is not"
                            " the beats this world ran"
                            % (label, walked, phase_beats, allowance, gap_polls))
    return problems


def no_catch_up_problems(label, beats, walked, stopped_beats):
    """「不追补」：可见的那一段根**钟自己**走了几步，就只能解释成"按那几步走的"。空 = 一致。

    三个数全是**产品自报**的（票 06：这一把尺子原来拿判据自己量的秒数当尺子）：
      * walked —— 可见那一段里**钟自己**走的拍数（beat_count 之差；这一段里它单调）；
      * stopped_beats —— 停着那一段的**格数** x 产品声明的一格多久 x "一拍 1/30 s" 这条**定义**
        （导出预览里钟自己也不走了，所以那一段只能用格数折）；
      * beats —— 常驻那一相在自己名下记的拍数。
    beats 必须落在钟自己走的那个量级上，而且必须明显小于"钟走的 + 停着那一段本该走的" ——
    把落后的现实时间补回来的那种实现落在后者上。
    """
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
    """推帧那一半（这里由一次点名的重放驱动）走的时候，常驻那一拍一笔都不许记。空 = 一致。"""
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
    """擦洗 / 编辑 / 撤销 / 重做都不重置世界：世界仍然站在游标那一帧上。空 = 一致。"""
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
    """播放那一半：帧号真的走了，而且每一帧的物理量跟着来了。空 = 一致。"""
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


def tick_exclusivity_problems(source):
    """同一个 tick 里推帧与常驻互斥：那**一处** tick 的文本里，常驻那一笔只在"没在播放"那一边。

    为什么这一条读文本：相位那一块只有控制端口答，而播放只有窗口探针那条 op 能驱动 —— 两者不在同一台窗口上，
    所以"播放中的那一相"读不到（真正的行为读数在另外两条：探针那条真的把每一帧的物理推出来了，控制端口那条
    真的只在没播放时走世界）。这一条钉的是"只有一个循环、两个分支"这件结构事实。
    """
    problems = []
    if source.count("resident_beat_()") != 1:
        problems.append("%s: the resident beat is called %d time(s) (exactly one tick may call it)"
                        % (PANEL_SOURCE, source.count("resident_beat_()")))
    guard = source.find("if (!playing_)")
    if guard < 0:
        problems.append("%s: the tick has no 'not playing' branch any more (the two halves of the one beat"
                        " cannot be told apart)" % PANEL_SOURCE)
        return problems
    call = source.find("resident_beat_()", guard)
    play_body = source.find("session_->advance()", guard)
    if play_body < 0:
        problems.append("%s: the tick no longer pushes the frame through the session (session_->advance())"
                        % PANEL_SOURCE)
        return problems
    if call < 0 or call > play_body:
        problems.append("%s: the resident beat is not called inside the 'not playing' branch of the tick"
                        " (it is at %d, the branch starts at %d and the frame push is at %d)"
                        % (PANEL_SOURCE, call, guard, play_body))
    return problems


# ------------------------------------------------------------------ 探针那几行

def probe_lines(blob):
    """探针每一次 op 印出来的那三行，按 op 序。"""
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
    """一行 key=value 里的那几格（值里没有空格）。"""
    fields = {}
    for piece in (text or "").split():
        if "=" not in piece:
            continue
        key, value = piece.split("=", 1)
        fields[key] = value
    return fields


def run_probe(*ops, **kwargs):
    """一次窗口探针（离屏）：op 语法只有那一处实现，判据只拼 op 文本。"""
    if kwargs:
        raise TypeError("run_probe got a surplus keyword argument: %r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    env.pop(INJECTION_ENV, None)
    argv = [environment.exe, "window_probe"]
    for op in ops:
        argv += ["--op", op]
    return subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, cwd=ROOT)


# ---------------------------------------------------------------- 那一台真窗口


class TheWindowThatKeepsRunningTest(unittest.TestCase):
    """一台真显示窗口：静置在涨、隐藏即停、重新可见后接着走、导出下必停、帧号与世界帧号不动。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.port = Port(label="t114-resident", env={"QT_QPA_PLATFORM": "windows",
                                                    INJECTION_ENV: str(HIDDEN_MS)})
        if cls.port.port is None:
            raise AssertionError("the window opened no control port at all: %s" % fold("\n".join(cls.port.lines)))
        cls.injection_warning = injection_lines(cls.port.lines)
        #   票 06：一格有多久由**产品自己声明**（mmdm --api-json 里的 control_port.poll_interval_ms）：
        #   下面每一段跨度都换算成这一格计数，判据不掐表。
        cls.poll_ms = int(json.loads(run_cli("--api-json").stdout)["control_port"]["poll_interval_ms"])
        for label, code in (("open_model", "mmdm.invoke_operator('open_model', path=%r)['data']" % PENDULUM_MODEL),
                            ("open_motion", "mmdm.invoke_operator('open_motion', path=%r)['data']" % PENDULUM_MOTION)):
            answer = cls.run_script(code)
            if not answer.get("ok"):
                raise AssertionError("%s did not run: %s" % (label, fold(json.dumps(answer))))
        cls.opened = cls.state()

        # ---- 隐藏着的那一段：什么都不许涨。顺手把"推帧那一半"那个括号在窗外读掉（窗外没有节拍，
        #      所以那个括号的相位差只属于那一条请求）。
        #   票 06：这一段原来睡 0.8 s。判据不掐表、也不睡 —— 它等的是**产品自报**的那一格：窗口自己
        #   的 event_polls 走满 SPAN_S["hidden"] 那么多格（实测隐藏的那一段里那一格照旧一格一格地走，
        #   而节拍一拍都不响）。它是这一段跨度的**独立证人**：一个"不可见却照旧在跑"的实现改变不了它，
        #   所以"这一段里那个循环走了几步"是一个真的判断。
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
        # ---- 等它重新可见：那件事也由**产品自报**的那一格说 —— 常驻那一拍又开始把世界交出去了
        #   （handovers 动了；那条注入的窗口到期时产品就是这么做的）。等的上界是**计数**不是表：
        #   那条注入的窗口按产品自己声明的格数算出来的格数，再加一段跨度 —— 那件事要是压根没发生，
        #   这一族要抢在"我们还在等"之前把话说清楚（下面"静置时世界在走"那一条会红并点名它没在走），
        #   而不是让整块挂在那里。
        #   判"它又可见了"读的是**常驻那一拍自己的名字**（相位读数里 real_time_world_advance 的 calls）：
        #   隐藏期间它一格都不动，重新可见之后它才动。为什么不用 handovers：**按需读一次读数**也会把
        #   世界交出去一次（上面那个推帧的括号就是），所以那一格动不等于节拍回来了 —— 而"按需那一读
        #   不动常驻那一格"正是下面「静置一个括号」那一条判据自己钉住的事。
        cls.hide_covers_polls = (int(math.ceil(HIDDEN_MS / float(cls.poll_ms)))
                                 + 2 * cls.polls_for("grow") + 20)
        cls.showed_again = False
        beats_when_hidden = resident_calls(cls.hidden_phases_after)
        while cls.the_windows_own_polls() - cls.hidden_span[0] < cls.hide_covers_polls:
            if resident_calls(cls.phases()) != beats_when_hidden:
                cls.showed_again = True
                break
        #   这一段是**静置一个括号**：括号里只有节拍，一条**会话动作**都没有（会话账那两格之差必须是 0）
        #   —— 常驻那一拍自己的账落在**前端记录**里，不进会话账。相位的名字那一条判据正是落在这一段上。
        #   票 06：下面那个 0.9 s 的睡换成了**产品自报的计数**（同一格 event_polls 走满
        #   SPAN_S["grow"] 格）。为什么是那一格而不是节拍那一格：节拍坏掉（不响）时它照旧在走，
        #   所以"这一段里节拍走了几步"才是一个真的判断。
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
        #   两条按需读数之间那两小段空档（也读成**计数**）：钟自己那两个数与相位账的差只允许是这几格
        #   里跨过去的拍。
        cls.grow_gap_polls = ((cls.grow_widgets_before_polls - cls.grow_polls_before) +
                              (cls.grow_polls_after - cls.grow_widgets_after_polls))
        cls.grow_delta = phase_delta(cls.grow_phases_before, cls.grow_phases_after)
        cls.grow_commands_after = cls.state().get("account_lines")

        # ---- 切到导出预览：同一台窗口、同一份世界，静置同样什么都不许涨；切回实时再涨，而且不追补。
        cls.to_export = cls.run_script("mmdm.invoke_operator('set_preview', name=%r)['data']" % EXPORT)
        cls.export_phases_before = cls.phases()
        cls.export_before = cls.widgets()
        cls.export_span = cls.wait_for_polls("export")
        cls.export_after = cls.widgets()
        cls.export_phases_after = cls.phases()
        cls.export_delta = phase_delta(cls.export_phases_before, cls.export_phases_after)
        #   停着的那一段相当于几拍（**定义**换算：一格多少毫秒由产品自己声明、一拍 1/30 s）。
        cls.export_stopped_beats = cls.beats_in_polls(cls.export_span[1] - cls.export_span[0])

        cls.to_real_time = cls.run_script("mmdm.invoke_operator('set_preview', name=%r)['data']" % REAL_TIME)
        cls.resume_phases_before = cls.phases()
        cls.resume_before = cls.widgets()
        cls.resume_span = cls.wait_for_polls("resume")
        cls.resume_after = cls.widgets()
        cls.resume_phases_after = cls.phases()
        cls.resume_delta = phase_delta(cls.resume_phases_before, cls.resume_phases_after)
        #   「不追补」那把尺子（票 06）：**钟自己走的拍数**（产品自报的 beat_count，这一段里它单调）
        #   对比常驻相位记的拍数（也是产品自报的）。
        cls.resume_walked = (clock_cell(cls.resume_after, "beat_count")
                             - clock_cell(cls.resume_before, "beat_count"))

        # ---- 擦洗 / 编辑 / 撤销 / 重做都不重置世界（世界留在原地，而不是被扔回起始帧）。
        cls.scrub_answer = cls.run_script("mmdm.invoke_operator('set_frame', frame=5)['data']\nmmdm.invoke_operator('appearance')['data']")
        cls.state_after_scrub = cls.state()
        cls.select_answer = cls.run_script("mmdm.invoke_operator('select_bone', index=0)['data']")
        cls.edit_answer = cls.run_script("mmdm.invoke_operator('edit_pose', component='py', value=1.0)['data']")
        cls.state_after_edit = cls.edit_answer.get("state") or {}
        cls.undo_answer = cls.run_script("mmdm.invoke_operator('undo')['data']")
        cls.state_after_undo = cls.undo_answer.get("state") or {}
        cls.redo_answer = cls.run_script("mmdm.invoke_operator('redo')['data']")
        cls.state_after_redo = cls.redo_answer.get("state") or {}
        #   编辑之后"求值器手里那份"作废 ⇒ 常驻那一拍先停着，直到有人点名要一帧（那一次点名就在下面）。
        cls.after_edit_named = cls.run_script("mmdm.invoke_operator('appearance')['data']")
        cls.after_edit_phases_before = cls.phases()
        cls.after_edit_before = cls.widgets()
        cls.after_edit_span = cls.wait_for_polls("after_edit")
        cls.after_edit_after = cls.widgets()
        cls.after_edit_phases_after = cls.phases()
        cls.after_edit_delta = phase_delta(cls.after_edit_phases_before, cls.after_edit_phases_after)

        # ---- 没有会话 / 没有模型：新建工程之后静置什么都不涨，而重新装载之后又涨。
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

    # ---- 票 06：那几段跨度的证人（产品自报的计数），以及"一格 = 多久"那一句换算

    @classmethod
    def the_windows_own_polls(cls):
        """窗口自己那一格计数（产品自报的 window.event_polls；取不到就是 -1）。

        为什么是它：它在窗口那条线程自己的定时器上走，**节拍响不响、窗口可见不可见都不影响它**
        （实测：隐藏的那 8 秒里它照旧一格一格地走，而节拍一拍都没响）。所以"这一段时间过去了"这件事
        在这条判据里由一个**产品自报、而与被告的那件事无关**的计数说 —— 不是判据自己掐的表。
        """
        block = cls.ask({"op": WINDOW_OP}).get("window")
        value = (block or {}).get("event_polls") if isinstance(block, dict) else None
        return int(value) if isinstance(value, int) and not isinstance(value, bool) else -1

    @classmethod
    def polls_for(cls, span):
        """那一段跨度 -> **几格**（两个数都是定义：跨度是这一族器械的定义，一格走多久是产品自己声明的）。"""
        return int(math.ceil(SPAN_S[span] * 1000.0 / float(cls.poll_ms)))

    @classmethod
    def wait_for_polls(cls, span, start=None):
        """等这一段跨度走满：等的是**产品自报**的那个计数。-> (start, end)（两个都是产品自报的数）

        等的事件：窗口自己那一格计数又走了 polls_for(span) 格。它把两种结局分开：这一段真的过去了
        （计数在走，而这一段里节拍走没走是**读出来的**）/ 计数不再往前走（那条线程不在了 —— 等不到
        由 runner 那道停滞检测收走，整块记未判定）。
        """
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
        """那几格计数相当于几拍 —— **定义**：一拍 1/30 s（NOMINAL_BEATS_PER_S），一格多少毫秒由产品
        自己声明（poll_interval_ms）。

        为什么可以用这一句换算：它把"过去了多久"从一个判据自己的钟换成一个**产品自报的计数**乘一条
        定义。机器忙的时候这个乘积跟着那台机器的钟一起变大，而"这一段的读数是不是那条钟该给出的量级"
        这句话不依赖于它具体是多少。
        """
        return NOMINAL_BEATS_PER_S * (polls * float(cls.poll_ms) / 1000.0)

    # ---- 前提：器械真的在、而且是它自己点名的

    def test_the_visibility_instrument_is_armed_and_names_itself(self):
        self.assertTrue(self.injection_warning,
                        "the window never printed the line of $%s: the instrument is not armed, so the 'it stops"
                        " while it is not visible' half of this module would judge nothing:\n%s"
                        % (INJECTION_ENV, fold("\n".join(self.port.lines))))
        joined = "\n".join(self.injection_warning)
        self.assertIn(INJECTION_ENV, joined, joined)
        self.assertIn(INJECTION_MARK, joined, joined)
    def test_the_hidden_span_this_module_reads_fits_inside_the_window_it_hides(self):
        """器械的前提（**定义 vs 定义**，不读任何读数）：被隐藏盖住的那一段跨度必须落在那条注入的窗口里。

        它要是越出去了，"这一段里什么都没动"就可能是"我们读晚了"而不是"它停着" —— 那是**器械**的
        前提，不是产品的行为。两个数都是这一族自己的常数：那一段跨度换算出来的格数（x 产品自己声明的
        一格多久）与那条注入的窗口毫秒数；这里要求跨度至多用掉窗口的一半（留一倍余量）。
        """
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
        """器械的前提之半：那条注入了的窗口真的把窗口显示回来了（两个半都要在同一台窗口上判到）。

        等的事件是**产品自报**的（常驻那一拍又开始把世界交出去了）。它没发生的话，下面那一族判的其实是
        "窗口一直不可见"，所以这一条红**点名的是前提**（那条器械没兑现），不是产品。
        """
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

    # ---- 不可见即停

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

    # ---- 同一个 tick 里推帧与常驻互斥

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

    def test_the_one_beat_loop_has_exactly_two_mutually_exclusive_halves(self):
        with open(os.path.join(ROOT, PANEL_SOURCE), encoding="utf-8") as handle:
            source = handle.read()
        problems = tick_exclusivity_problems(source)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T114] the one beat loop: %d call(s) of the resident beat, and the frame push comes after the"
              " 'not playing' guard" % source.count("resident_beat_()"))

    def test_a_beat_called_outside_the_not_playing_branch_turns_that_criterion_red(self):
        with open(os.path.join(ROOT, PANEL_SOURCE), encoding="utf-8") as handle:
            source = handle.read()
        control = tick_exclusivity_problems(source)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        guard = "    if (!playing_) {"
        self.assertIn(guard, source, "the tick's 'not playing' guard is not where this criterion looks for it")
        patched = source.replace(guard, "    if (resident_beat_) resident_beat_();\n" + guard, 1)
        problems = tick_exclusivity_problems(patched)
        self.assertTrue(problems, "a tick that calls the resident beat unconditionally is still judged as fine")
        self.assertIn(PANEL_SOURCE, "\n".join(problems))

    # ---- 静置时世界在走，而帧号一个字不变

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

    # ---- 钟自己的两个数（已走拍数 / 日程落后）与那一格相位账是三条独立读数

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
        #   ---- 反证甲：钟自己的已走拍数**冻住**了（相位账照旧记了这么多拍）。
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
        #   ---- 反证乙：钟欠它自己的日程一格以上（日程落后那一格 = 好几格）。
        late = dict(self.grow_after)
        late["timeline"] = dict(self.grow_after.get("timeline") or {})
        late["timeline"]["schedule_lag_ms"] = 10 * ONE_GRID_MS
        problems = the_clocks_own_numbers_problems("the visible stretch", self.grow_before, late, beats,
                                                   self.grow_gap_polls, self.poll_ms)
        self.assertTrue(problems, "a clock that owes its own schedule ten whole grids is still judged as fine")
        joined = "\n".join(problems)
        self.assertIn(str(10 * ONE_GRID_MS), joined, joined)
        self.assertIn(str(BEAT_MS), joined, joined)
        #   ---- 反证丙：钟自己的那一格整个缺席（"没有这一格"与"这一格是 0"不是一回事）。
        missing = dict(self.grow_after)
        missing["timeline"] = dict(self.grow_after.get("timeline") or {})
        missing["timeline"].pop("schedule_lag_ms", None)
        problems = the_clocks_own_numbers_problems("the visible stretch", self.grow_before, missing, beats,
                                                   self.grow_gap_polls, self.poll_ms)
        self.assertTrue(problems, "a widget reading without the clock's own schedule lag is still judged as"
                                  " fine")
        self.assertIn("schedule_lag_ms", "\n".join(problems))
    # ---- 常驻那一笔耗时有自己的名字

    def test_the_resident_beat_is_accounted_by_its_own_name_and_not_as_a_replay(self):
        moved = handovers_of(self.grow_after) - handovers_of(self.grow_before)
        #   前提：那一段真的是"静置一个括号" —— 括号里一条**会话动作**都没跑（会话账那一格没长）。
        #   少了这一条，"重放那一格没动"就可能是"那段时间里根本没人干活"；而"真的有人干活"由同一个
        #   括号里的常驻那一相（resident 的调用数与交接数）判 —— 那笔账住在相位读数与控件读数里，
        #   不在会话账上（常驻那一拍不是会话上的动作）。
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
        #   那一拍被记成了重放（常驻那一相一笔不涨、重放那一相跟着节拍涨）：这正是被退回的那一份读数。
        as_a_replay = dict(self.grow_delta)
        as_a_replay[RESIDENT_PHASE] = {"calls": 0, "ms": 0.0}
        as_a_replay[REPLAY_PHASE] = {"calls": moved, "ms": 1.0}
        problems = resident_phase_problems("the visible stretch", as_a_replay, moved)
        self.assertTrue(problems, "a beat that was recorded as a replay is still judged as fine")
        joined = "\n".join(problems)
        self.assertIn(RESIDENT_PHASE, joined)   # 常驻那一相一笔都没涨
        self.assertIn(REPLAY_PHASE, joined)     # 重放那一相却跟着节拍记了几笔
        self.assertIn(str(moved), joined)
        #   另一份：那一相整个缺席（名字不在读数里）也必须红。
        missing = dict(self.grow_delta)
        missing.pop(RESIDENT_PHASE, None)
        problems = resident_phase_problems("the visible stretch", missing, moved)
        self.assertTrue(problems, "a phase reading without the resident name is still judged as fine")
        self.assertIn(RESIDENT_PHASE, "\n".join(problems))

    # ---- 不追补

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
        #   反证：喂一份"把停住那一段补回来"的读数 —— 走的拍数 = 钟自己走的 + 停着那一段本该走的。
        made_up = int(round(self.resume_walked + self.export_stopped_beats))
        problems = no_catch_up_problems("the stretch after switching back", made_up, self.resume_walked,
                                        self.export_stopped_beats)
        self.assertTrue(problems, "a world that caught up with the real time it lost is still judged as fine")
        joined = "\n".join(problems)
        self.assertIn("made up", joined)
        self.assertIn(str(made_up), joined)

    # ---- 导出预览下必停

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

    # ---- 擦洗 / 编辑 / 撤销 / 重做都不重置世界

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

    # ---- 没有会话 / 没有模型时没有循环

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


# ---------------------------------------------------------------- 推帧那一半（窗口探针）


PLAY_TICKS = 5


class TheFramePushCarriesItsPhysicsTest(unittest.TestCase):
    """一台离屏窗口探针：play:<n> 真的把游标推了 n 帧，而**每一帧的物理量跟着来了**。

    直接量"播放时常驻那一相一动不动"读不到（相位那一块只有控制端口答、播放只有探针能驱动），所以这一条把
    它的行为那一半读出来：帧号走了、每一帧真的推进过 substeps、字节换了；结构那一半（同一个 tick 只有一件）
    在上面那台真窗口的类里读 tick 的文本。
    """

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.ops = ["console:import mmdm",
                   "open-model:" + PENDULUM_MODEL,
                   "open-motion:" + PENDULUM_MOTION,
                   "console:mmdm.invoke_operator('set_preview', name='real-time')['data']",
                   "frame:0",
                   "play:%d" % PLAY_TICKS]
        cls.proc = run_probe(*cls.ops)
        cls.blob = (cls.proc.stdout or "") + (cls.proc.stderr or "")
        #   探针印出来的 op 那一格**就是**交进去的那一串（连里面的空格一起），所以这里逐条照抄它 ——
        #   判据读的是产品自己印的那一格，不是它替产品编的缩写。
        cls.printed_ops = ["console:import mmdm",
                           "open-model:" + PENDULUM_MODEL,
                           "open-motion:" + PENDULUM_MOTION,
                           "console:mmdm.invoke_operator('set_preview', name='real-time')['data']",
                           "frame:0",
                           "play:%d" % PLAY_TICKS]
        cls.steps, cls.physics, cls.timelines = probe_lines(cls.blob)
        cls.index_of = {}
        for index, step in cls.steps.items():
            cls.index_of.setdefault(step["op"], index)
        print("[T114] the probe (rc=%d): %s" % (cls.proc.returncode, fold(cls.blob, 1200)))

    def test_the_probe_ran_the_whole_string_and_the_cell_is_real_time(self):
        self.assertEqual(self.proc.returncode, 0, "the window probe went red: %s" % fold(self.blob, 2000))
        #   探针把每一条 op 的文本原样印在 [STEP] 那一行里，所以这里按**序号**钉住"这六条 op 真的按
        #   这个顺序跑过"，而不是拿拼出来的那串文本去比它印出来的那串。
        for index, printed in enumerate(self.printed_ops):
            self.assertIn(printed, self.index_of, "the probe printed no [STEP] line for %r: %s"
                          % (printed, fold(self.blob, 2000)))
            self.assertEqual(self.index_of[printed], index,
                             "the probe ran %r at op %d, not %d: %s"
                             % (printed, self.index_of[printed], index, fold(self.blob, 2000)))
        self.assertEqual(self.steps[self.index_of["frame:0"]]["state"].get("preview"), REAL_TIME,
                         "the cell was not switched to the real-time preview, so the ticks below would judge the"
                         " export path: %s" % self.steps[self.index_of["frame:0"]]["state"])

    def test_playing_pushes_the_frame_and_every_frame_carries_its_physics(self):
        zero = self.index_of["frame:0"]
        play = self.index_of["play:%d" % PLAY_TICKS]
        self.assertLess(zero, play, "the probe ran the ticks before it stood on frame 0: %s" % fold(self.blob))
        problems = play_carries_the_physics_problems("the %d ticks" % PLAY_TICKS, self.physics[zero],
                                                     self.physics[play], self.steps[play]["state"], PLAY_TICKS)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(int(self.timelines[play].get("matched", "0")), 1,
                         "the timeline panel and the session do not stand on the same frame after the ticks: %s"
                         % self.timelines[play])

    def test_ticks_that_leave_the_physics_behind_turn_that_criterion_red(self):
        zero = self.index_of["frame:0"]
        play = self.index_of["play:%d" % PLAY_TICKS]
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
