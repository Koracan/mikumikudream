#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程（**八次**），所以它在 tests/run_all_collect.py 的 WINDOW_COLD_START_BUDGETS 里
#   有一笔预算：一台**离屏**控制端口窗口（切到导出 / 切回实时 / 切来切去的幂等 / 重置物理 / 它在导出下具名拒绝 /
#   世界落后游标时的重置 —— 全部在**同一台**窗口的同一条会话上读，因为这几条判据要的正是"同一份世界被切来切去、
#   被重置"），**四次**脚本入口（一次全程导出预览：它是"从会话一开始就在导出预览"那一臂；一次实时预览 + --start 5
#   （既是起始帧那条具名提示的一臂，也是"一个在那一帧被种下的实时世界"那份孪生参照）、一次导出预览 + --start 5：
#   起始帧那条具名提示的反向那一臂；一次"世界落后游标时重置"：它读重置之后那一帧的字节），加一次**窗口探针**
#   （菜单那一面：那一项挂的是同一条命令名，点了真的做事，不在实时预览下同样具名拒绝 —— 这一面只有探针那条路
#   读得到），再加**两次 timeline_dump**（同一个夹具、同一串请求、只差 --preview：预滚两段只属于导出那一份这条
#   算术要**两条臂各自**的读数 —— 世界的步数账、这一次建世界带的那两段、求值次数、每帧子步数；数据路径没有常驻
#   那一拍，所以那几个数是确定的）。八次是这几件事的最小值：每一条臂都是一份独立的开场声明或另一条路径
#   （端口 / 脚本 / 探针 / 数据），端口那一族必须在同一条会话上，而两条 timeline_dump 各自报自己那一份。
"""切模式与重置物理：切到导出**同步**重建、切回实时接着走、重置物理在当前帧重新播种。

判的是**行为与读数**：控制端口那条按需的只读 op（state）、点名的算子（dump_bones 写下来的骨矩阵、
evidence 的编辑摘要与产物 sha256）、以及那两条命令**自己的命令日志那一行**里的具名读数
（world_rebuilt= / rebuild_requests= / rebuild_reason= / replayed= / world_frame= / stepper_steps= /
world_start= / reseeded_at= / start_frame_hint=）。不读源码 —— 只有一条**形状**判据例外（重置物理是
"一条显式请求流过那条缝"，不是第二处"决定世界要不要从头再来"的判断），因为"只有一处"这件事读不出来。

这一票要买的东西（票面七条）：

* **切到导出：同步完成**。切完那一格就是导出、世界也真的站在你站的那一帧上，而那一行日志当下给出读数
  （世界真的被丢掉了、从起始帧连续跑到你这一帧、走了几笔求值）——不静默卡住。
* **切到导出之后，点名读到的证据与"从会话一开始就在导出预览"逐位相同**。这里的点名证据是 `dump_bones`
  写下来的那一份（每骨世界矩阵的 sha256，**帧摘要那一档**），外加 `evidence()` 的编辑摘要与产物
  sha256 两条（它们必须**前后不变** —— 产物与模式无关，那正是那两条读数的意义）。
* **切回实时接着走、切来切去幂等**：切回实时那一行读数说世界没重建、世界帧号没动、一笔求值都没跑；
  切去导出 -> 切回实时 -> 再切去导出，第三次与第一次**逐位相同**。
* **重置物理**：动作的字节与它的摘要一个字节都不变（摘要那条请求**点名**去问 —— 证据那一格里没有它）、
  帧号不变、而世界确实变了（世界被丢掉了：步数账
  当场落回去、那一帧的字节换了）。
* **重置物理不进撤销栈、不改脏；它只在实时预览下出现**（导出预览下具名拒绝、什么都不做）。
* **重置物理是"一条请求重建"流过那一条缝**（形状判据 + 反证）。
* **实时下改起始帧照旧成功，并给一句具名提示**（它此刻不改变你看见的那一份）。

这一票之后补上的两条（收尾补丁）：

* **预滚两段只属于导出那一份的世界种子**：实时那份在建世界前把预滚两段置 0（策略调输入，物理层不知道
  有模式这回事）⇒ 实时那一趟（第一次建世界 + 重置那一次）一个预滚子步都不跑，而导出那条路一字不变。
  读数是**一条算术**：世界的步数账 = 可见帧的 N × 帧数 + 这一次建世界带的那两段（实时那份 0+0）。
* **重置落在游标那一帧上**：世界落后游标（只挪了游标、还没点名要过读）时，重置把世界带到**游标那一帧**、
  在那一帧新种下、**不重放**中间那些帧（求值只多一次）；帧号 / 动作字节与摘要 / 撤销栈一个都不动。

每条判据都是一个纯函数：喂给真读数必须绿，喂给弄坏的读数必须红并点名它比的是哪两样；控制臂先自证真实读数
本来是绿的。夹具是仓库里那对单关节摆（4 根骨、0..40 帧）：这一票判的是"世界怎么被切、怎么被重置"，不是资产。
"""

import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _extra in (HERE, TOOLS):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

import hashing  # noqa: E402
from test_13_gui_shell import gui_environment   # noqa: E402
from test_92_control_port import Port           # noqa: E402 —— 既有那个起窗口的 harness

import tmp_root                                 # noqa: E402

TMP = tmp_root.tmp_dir("t115-switching-and-resetting")

#: 那 64 位摘要的形态（点名要它的时候判一次：名字对了、值也得是 sha256）。
HEX64 = re.compile(r"^[0-9a-f]{64}$")

#: 这一格的两个取值（期望值来自 session/preview_modes.h 那一份声明，不是被测代码自己造出来的）。
EXPORT = "export"
REAL_TIME = "real-time"
#: 世界的起点那两个答案（读数里出现的是这一对人话，不是枚举）。
START_FRAME = "start-frame"
CURRENT_STATE = "current-state"

#: 夹具（仓里那份小的单关节摆）：这一票判的不是资产。
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")

#: 那一串走法（几条臂逐字相同）：站到 5（世界第一次走到它）、往回擦到 2（**实时那条路不重置世界**）、
#: 再站到 5（世界带着它自己的历史继续）。于是"实时那份在这一帧的字节"与"导出那份在这一帧的字节"不同。
WALK = (5, 2, 5)
DEEP = 5
#: 起始帧那条提示用的那个起点（>=1 才看得出来"它不是 0 那个默认值"）。
NAMED_START = 5

#: 那两条命令在命令日志里交出来的具名读数（判据按名字取值，不按位置、也不判措辞）。
REBUILT = "world_rebuilt"
REQUESTS = "rebuild_requests"
REASON = "rebuild_reason"
REPLAYED = "replayed"
WORLD_FRAME = "world_frame"
STEPPER_STEPS = "stepper_steps"
WORLD_START = "world_start"
RESEEDED_AT = "reseeded_at"
HINT = "start_frame_hint"
START_FRAME_CELL = "start_frame"
EVALUATIONS = "evaluations"
#: 种子暂态那一族的读数（timeline_dump 交出来的那一份报告里那几格）。
WORLD_STEPS = "world_steps"
SEED_BLEND = "seed_preroll_blend_steps"
SEED_HOLD = "seed_preroll_hold_steps"
#: 世界落后游标那一格用的那一帧：只挪游标、世界还在原处（DEEP 就是那一串走法最后站的那一帧）。
LAG_FRAME = DEEP
#: 那三条重建判定各自的名字（导出那一侧唯一的一份实现给出来的）。
REASONS = ("frame-rewound", "world-inputs-changed", "same-frame-rerun")

#: 形状那一条读的两处：那条缝的调用点，与重置物理那一段的函数体。
TIMELINE_SOURCE = "src/session/timeline.cpp"
MACHINERY_SOURCE = "src/core/physics_stepper.h"
REBUILD_CALLS = (".request_rebuild(", "->request_rebuild(")
POLICY_HOST = "ExportWorldPolicy::apply"
RESET_HOST = "TimelineSession::reset_physics"
#: 重置那一段里**不许**出现的东西：任何"要不要重建"的判定（那是导出策略的回答）。
JUDGMENT_TOKENS = ("rebuild_reason(", "advance_world_policy(", "WorldRebuildReason", "starts_over(")
#: 公共结构里不许出现的模式名（这一族第一条判据的同一个名单；这里是它的一条浅显的钉子）。
MODE_TOKENS = ("kPreviewExport", "kPreviewRealTime", "WorldStartPoint", "start-frame", "current-state")

#: 脚本自己印出来的那两行（命令行日志那一行 / 这一跑读回来的那一格）。
LOG_PREFIX = "LOG "
CELL_PREFIX = "CELL "


def fold(text, limit=1400):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def fields(text):
    """一行里的 key=value 那几格（值里没有空格）—— 判据按名字取值，不按位置。"""
    out = {}
    for piece in (text or "").replace("\n", " ").split():
        if "=" not in piece:
            continue
        key, value = piece.split("=", 1)
        out[key] = value
    return out


def number_of(block, key, missing):
    value = block.get(key)
    if isinstance(value, bool) or value is None:
        return missing
    try:
        return int(value)
    except (TypeError, ValueError):
        return missing


def step_pair(text, key):
    """`<key>=<a>-><b>` 那一对（读不出来 ⇒ (None, None)）。"""
    raw = fields(text).get(key)
    if raw is None or "->" not in raw:
        return (None, None)
    left, right = raw.split("->", 1)
    try:
        return (int(left), int(right))
    except ValueError:
        return (None, None)


def log_line(answer):
    """这一跑**新增的会话账行**里的最后一行（= 最后那条命令自己的命令日志那一行）。

    控制端口那条 run_script 的答案里就有这一段切片（跑之前与跑完之后各读一次会话账，取那一段）：
    它从空开始，所以上一条命令的那一行不会流进来。
    """
    lines = answer.get("log")
    if not isinstance(lines, list) or not lines:
        return ""
    return str(lines[-1])


def printed_log_line(blob):
    """脚本自己印出来的那一行 LOG（命令行那条脚本入口：那一跑没有一份答案可读）。"""
    lines = [line[len(LOG_PREFIX):] for line in (blob or "").splitlines()
             if line.startswith(LOG_PREFIX)]
    return lines[-1] if lines else ""


def cell_line_fields(blob):
    """脚本自己印出来的那一行 CELL 读数（这一跑真的读回来的那一格）。"""
    for line in (blob or "").splitlines():
        if line.startswith(CELL_PREFIX):
            return fields(line[len(CELL_PREFIX):])
    return {}


def sha256_file(path):
    #   盘上那些字节的 sha256（唯一一份实现在 tools/hashing.py；只算字节，不做行尾归一化）。
    return hashing.sha256_file(path)


def problems_named(problems, token):
    return any(token in problem for problem in problems)


# ------------------------------------------------------------------ 纯判据函数

def switch_to_export_problems(label, log, state, wanted_frame, start_frame):
    """切到导出：**同步**完成（世界真的被丢掉、从起始帧连续跑到你站的这一帧），而且给出读数。空 = 一致。"""
    problems = []
    got = fields(log)
    if state.get("preview") != EXPORT:
        problems.append("%s: after the switch the session's cell reads %r, not %r (the command says it switched and"
                        " the cell says otherwise)" % (label, state.get("preview"), EXPORT))
    if number_of(state, "frame", -1) != wanted_frame:
        problems.append("%s: the cursor stands at frame %r, not %d: this criterion judged another frame"
                        % (label, state.get("frame"), wanted_frame))
    if number_of(state, "world_frame", -2) != wanted_frame:
        problems.append("%s: the state's %s cell reads %r while the cursor is at %r - the world was NOT brought"
                        " along (a switch that only changes the cell is exactly the silent stall this criterion"
                        " exists for)" % (label, WORLD_FRAME, state.get("world_frame"), state.get("frame")))
    if got.get(WORLD_START) != START_FRAME:
        problems.append("%s: the switch's own reading says %s=%r, not %r"
                        % (label, WORLD_START, got.get(WORLD_START), START_FRAME))
    if got.get(REBUILT) != "1":
        problems.append("%s: the switch's own reading says %s=%r while the world must have been discarded (the old"
                        " world still carries its own history)" % (label, REBUILT, got.get(REBUILT)))
    if got.get(REQUESTS) != "1":
        problems.append("%s: the switch's own reading says %s=%r, not 1: the rebuild must have gone through the one"
                        " explicit request (the export policy's own judgment)"
                        % (label, REQUESTS, got.get(REQUESTS)))
    if got.get(REASON) not in REASONS:
        problems.append("%s: the switch's own reading names %s=%r, which is not one of the three judgments %r -"
                        " nobody can tell why the world was discarded"
                        % (label, REASON, got.get(REASON), list(REASONS)))
    if got.get(REPLAYED) != "%d->%d" % (start_frame, wanted_frame):
        problems.append("%s: the switch's own reading says %s=%r while it must have run continuously from the start"
                        " frame %d to frame %d (with the pre-roll, which is part of that world's seed)"
                        % (label, REPLAYED, got.get(REPLAYED), start_frame, wanted_frame))
    return problems


def switch_back_problems(label, log, before_state, after_state):
    """切回实时：**接着**那份世界继续走（不重建、不重新播种、世界帧号不动）。空 = 一致。"""
    problems = []
    got = fields(log)
    before_world = number_of(before_state, "world_frame", -2)
    if after_state.get("preview") != REAL_TIME:
        problems.append("%s: after switching back the cell reads %r, not %r"
                        % (label, after_state.get("preview"), REAL_TIME))
    if got.get(WORLD_START) != CURRENT_STATE:
        problems.append("%s: the switch's own reading says %s=%r, not %r"
                        % (label, WORLD_START, got.get(WORLD_START), CURRENT_STATE))
    if got.get(REBUILT) != "0" or got.get(REQUESTS) != "0":
        problems.append("%s: switching back to the real-time preview claims %s=%r %s=%r: this way must KEEP the world"
                        " it has (it is neither a rebuild nor a rewind)"
                        % (label, REBUILT, got.get(REBUILT), REQUESTS, got.get(REQUESTS)))
    if got.get(REPLAYED) != "none":
        problems.append("%s: switching back replayed %r: the real-time preview must not replay anything"
                        % (label, got.get(REPLAYED)))
    was, now = step_pair(log, WORLD_FRAME)
    if was != before_world or now != number_of(after_state, "world_frame", -2) or was != now:
        problems.append("%s: the world frame moved over the switch (%s=%r, the state says %r before and %r after):"
                        " switching back must leave the world where it is"
                        % (label, WORLD_FRAME, got.get(WORLD_FRAME), before_world, after_state.get("world_frame")))
    steps_was, steps_now = step_pair(log, STEPPER_STEPS)
    if steps_was is None or steps_was != steps_now:
        problems.append("%s: the world's step ledger moved over the switch (%s=%r): the world was re-seeded instead"
                        " of being carried on" % (label, STEPPER_STEPS, got.get(STEPPER_STEPS)))
    return problems


def bit_for_bit_problems(label, left, right, what):
    """两份点名读到的字节必须**逐位相同**。空 = 一致。"""
    if not left or not right:
        return ["%s: one of the two %s readings is empty (%r / %r): nothing was compared"
                % (label, what, str(left)[:16], str(right)[:16])]
    if left != right:
        return ["%s: the two %s readings differ: %s vs %s (this criterion compares those two, bit for bit)"
                % (label, what, str(left)[:16], str(right)[:16])]
    return []


def must_differ_problems(label, left, right, what, why):
    """两份点名读到的字节必须**不同**（否则那条判据是在空转）。空 = 一致。"""
    if not left or not right:
        return ["%s: one of the two %s readings is empty (%r / %r): nothing was compared"
                % (label, what, str(left)[:16], str(right)[:16])]
    if left == right:
        return ["%s: the two %s readings are the same (%s): %s" % (label, what, str(left)[:16], why)]
    return []



# ------------------------------------------------------------------ 种子暂态那一族（预滚只属于导出那份）

def preroll_only_belongs_to_export_problems(rt_arm, ex_arm):
    """**预滚两段只属于导出那一份的世界种子**：两条臂各自的步数账 = 可见帧的 N × 帧数 + 那两段。空 = 一致。

    两条臂读的是 timeline_dump 交出来的同一份报告（同一个夹具、同一串请求、只差 --preview），比的是
    **这四个数**：世界一共走了多少步、这一次建世界带的那两段（种子的暂态）、求值了几次、每帧几个子步。
    实时那一份的两段必须是 0+0（没有播种暂态），导出那一份必须不是；而两条臂的步数差必须**恰好**等于
    那两段之差 —— 这一条把"预滚只属于导出"钉成一条算术，不是一句靠散文推的话。

    边界（判据自己钉住它）：这条算术读的是**一次请求**、而且那一次**只建一次世界**（rewinds=0）的臂 ——
    那样"世界的步数账"才等于"求值次数 × N + 那两段"（多次请求里有重建、有缓存命中：那几个数是累计的，
    与"当前这个世界走了多少步"不是一回事）。
    """
    problems = []
    readings = {}
    for label, arm, want_transient in (("the real-time arm", rt_arm, False),
                                       ("the export arm", ex_arm, True)):
        requests = arm.get("requests")
        rewinds = number_of(arm, "rewinds", None)
        if not isinstance(requests, list) or len(requests) != 1 or rewinds != 0:
            problems.append("%s: this arm is not the single-request arm this arithmetic needs (requests=%r"
                            " rewinds=%r): the step ledger belongs to the CURRENT world, so a run with"
                            " rebuilds or cache hits reads cumulative numbers"
                            % (label, None if not isinstance(requests, list) else len(requests), rewinds))
            continue
        blend = number_of(arm, SEED_BLEND, None)
        hold = number_of(arm, SEED_HOLD, None)
        steps = number_of(arm, WORLD_STEPS, None)
        evaluations = number_of(arm, "evaluations", None)
        substeps = number_of(arm, "substeps", None)
        if None in (blend, hold, steps, evaluations, substeps):
            problems.append("%s: the run does not report the four numbers this criterion reads (%s=%r %s=%r %s=%r"
                            " evaluations=%r substeps=%r)"
                            % (label, WORLD_STEPS, arm.get(WORLD_STEPS), SEED_BLEND, arm.get(SEED_BLEND),
                               SEED_HOLD, arm.get(SEED_HOLD), arm.get("evaluations"), arm.get("substeps")))
            continue
        readings[label] = (blend, hold, steps, evaluations, substeps)
        expected = evaluations * substeps + blend + hold
        if steps != expected:
            problems.append("%s: the world took %d steps while %d evaluation(s) x %d substep(s) + a %d+%d step"
                            " transient = %d (this criterion compares those two numbers)"
                            % (label, steps, evaluations, substeps, blend, hold, expected))
        if want_transient and blend + hold <= 0:
            problems.append("%s: this run's world was seeded with NO transient (%s=%d %s=%d) while the export copy"
                            " is defined as running the profile's pre-roll from the start frame: the export bytes"
                            " would not be the export world"
                            % (label, SEED_BLEND, blend, SEED_HOLD, hold))
        if not want_transient and (blend, hold) != (0, 0):
            problems.append("%s: this run's world was seeded with a %d+%d step transient (%s=%d %s=%d) while the"
                            " real-time copy carries NO seed transient (its rigid bodies sit on the pose of the"
                            " frame it was built on, at zero velocity): the real-time copy would then be the"
                            " export world" % (label, blend, hold, SEED_BLEND, blend, SEED_HOLD, hold))
    if len(readings) == 2:
        rt = readings["the real-time arm"]
        ex = readings["the export arm"]
        got = ex[2] - rt[2]
        want = (ex[0] + ex[1]) - (rt[0] + rt[1])
        if got != want:
            problems.append("the two arms' step counts differ by %d while the two seed transients differ by %d"
                            " (real-time %d+%d, export %d+%d): the difference between the two copies must be"
                            " exactly the export copy's transient"
                            % (got, want, rt[0], rt[1], ex[0], ex[1]))
    return problems


def reset_at_the_cursor_problems(label, log, before_state, after_state, cursor, substeps):
    """世界**落后游标**时的重置：种在**游标那一帧**上、不重放中间那些帧、不带种子的暂态。空 = 一致。

    比的是：`reseeded_at` 与游标那一帧、`world_frame` 那对（旧世界那一帧 -> 游标那一帧）、
    `evaluations` 那对（必须只多一次 —— 一次求值就是"在这一帧重新种下"，重放 0..F 会多出 F+1 次）、
    以及 `stepper_steps` 那对（落地那一个数必须**恰好是 N**：实时那份不跑预滚，220+N 就是跑过了）。
    """
    problems = []
    got = fields(log)
    world_before = number_of(before_state, "world_frame", -2)
    if got.get(RESEEDED_AT) != str(cursor):
        problems.append("%s: the reset says %s=%r while the session stands on frame %d (the world was at %r):"
                        " the reseed must land on the frame the session stands on, not on the frame the world"
                        " happens to be on (this criterion compares those two frames)"
                        % (label, RESEEDED_AT, got.get(RESEEDED_AT), cursor, world_before))
    was, now = step_pair(log, WORLD_FRAME)
    if was != world_before or now != cursor:
        problems.append("%s: the world frame ledger reads %s=%r while the world was on %r and the cursor is on %d:"
                        " the world must be brought to the frame the session stands on"
                        % (label, WORLD_FRAME, got.get(WORLD_FRAME), world_before, cursor))
    if world_before == cursor:
        problems.append("%s: this arm is not the lagging one (the world was already on the cursor frame %d):"
                        " the criterion would spin idle" % (label, cursor))
    evaluations = step_pair(log, EVALUATIONS)
    if evaluations[0] is None:
        problems.append("%s: the reset reports no evaluation ledger (%s=%r): nobody can tell whether the frames"
                        " between the world and the cursor were replayed"
                        % (label, EVALUATIONS, got.get(EVALUATIONS)))
    elif evaluations[1] - evaluations[0] != 1:
        problems.append("%s: the reset evaluated %d frame(s) (%s=%r): reseeding on the cursor frame is ONE"
                        " evaluation, a replay from the world's frame would be %d (this criterion compares those"
                        " two counts)"
                        % (label, evaluations[1] - evaluations[0], EVALUATIONS, got.get(EVALUATIONS),
                           cursor - max(world_before, 0) + 1))
    steps_was, steps_now = step_pair(log, STEPPER_STEPS)
    if steps_was is None or steps_now is None:
        problems.append("%s: the reset's step ledger does not read back (%s=%r)"
                        % (label, STEPPER_STEPS, got.get(STEPPER_STEPS)))
    else:
        if steps_now != substeps:
            problems.append("%s: after the reset the world has taken %d step(s) while this frame is %d substep(s)"
                            " (%s=%r): the real-time copy carries no seed transient, so a reseed here must land"
                            " on exactly the substeps of this frame - %d means the pre-roll ran (this criterion"
                            " compares those two numbers)"
                            % (label, steps_now, substeps, STEPPER_STEPS, got.get(STEPPER_STEPS), substeps + 220))
        if steps_now >= steps_was:
            problems.append("%s: the step ledger did not drop (%s=%r): the world was NOT discarded"
                            % (label, STEPPER_STEPS, got.get(STEPPER_STEPS)))
    if got.get(WORLD_START) != CURRENT_STATE:
        problems.append("%s: the reset says %s=%r - it only does anything in the real-time preview"
                        % (label, WORLD_START, got.get(WORLD_START)))
    if number_of(after_state, "frame", -1) != cursor:
        problems.append("%s: the cursor moved over the reset (%d -> %r): it must not move"
                        % (label, cursor, after_state.get("frame")))
    if number_of(after_state, "world_frame", -2) != cursor:
        problems.append("%s: after the reset the world does not stand on the cursor frame (%r, the cursor is %d)"
                        % (label, after_state.get("world_frame"), cursor))
    if (after_state.get("undo_depth"), after_state.get("undo_cursor")) != \
       (before_state.get("undo_depth"), before_state.get("undo_cursor")):
        problems.append("%s: the undo stack moved over the reset (%r/%r -> %r/%r): it is NOT an edit"
                        % (label, before_state.get("undo_depth"), before_state.get("undo_cursor"),
                           after_state.get("undo_depth"), after_state.get("undo_cursor")))
    return problems


def reset_lands_on_that_frame_problems(label, reset_sha, twin_sha):
    """重置落在游标那一帧上：这一帧的字节 = **一个在那一帧被种下的实时世界**的字节。空 = 一致。

    "世界落后游标"这件事在字节里看不出来，所以参照是**同一个世界的一份孪生**："一个从那一帧起跑的实时
    会话"（同一条开场声明、同一份夹具、第一次点名读就在那一帧 ⇒ 世界在那一帧被种下、中间那些帧一帧没跑）。
    两份逐位相同 ⇒ 重置就是"在这一帧重新种下"；"世界真的换了"由重置自己那份步数账读（落到 N、而且比之前小）。
    """
    return list(bit_for_bit_problems(label, reset_sha, twin_sha,
                                     "frame readings (the reset's frame and a real-time world seeded on it)"))

def reset_problems(label, log, before_state, after_state, digest_before, digest_after,
                   product_before, product_after, sha_before, sha_after):
    """重置物理：当前帧重新播种（世界真的被丢掉、接着往下走），动作与帧号一个字节都不动。空 = 一致。"""
    problems = []
    got = fields(log)
    frame = number_of(before_state, "frame", -1)
    if got.get(WORLD_START) != CURRENT_STATE:
        problems.append("%s: the reset says %s=%r - it only does anything in the real-time preview"
                        % (label, WORLD_START, got.get(WORLD_START)))
    if got.get(RESEEDED_AT) != str(frame):
        problems.append("%s: the reset says %s=%r while the cursor stands at frame %r: the reseed must land on the"
                        " frame the session stands on" % (label, RESEEDED_AT, got.get(RESEEDED_AT), frame))
    if got.get(REQUESTS) != "1":
        problems.append("%s: the reset says %s=%r, not 1: it must be exactly one explicit rebuild request through"
                        " that seam" % (label, REQUESTS, got.get(REQUESTS)))
    was, now = step_pair(log, WORLD_FRAME)
    if was != frame or now != frame:
        problems.append("%s: the reset moved the world frame (%s=%r, the cursor is at %d): the frame number must not"
                        " move" % (label, WORLD_FRAME, got.get(WORLD_FRAME), frame))
    steps_was, steps_now = step_pair(log, STEPPER_STEPS)
    if steps_was is None or steps_now is None:
        problems.append("%s: the reset's own step ledger does not read back (%s=%r): nobody can tell whether the"
                        " world was discarded" % (label, STEPPER_STEPS, got.get(STEPPER_STEPS)))
    elif steps_now >= steps_was:
        problems.append("%s: the world's step ledger did not drop (%s=%r): the world was NOT discarded, so this is"
                        " not a reseed" % (label, STEPPER_STEPS, got.get(STEPPER_STEPS)))
    if number_of(after_state, "frame", -1) != frame:
        problems.append("%s: the cursor moved over the reset (%r -> %r)"
                        % (label, frame, after_state.get("frame")))
    if (after_state.get("undo_depth"), after_state.get("undo_cursor")) != \
       (before_state.get("undo_depth"), before_state.get("undo_cursor")):
        problems.append("%s: the undo stack moved over the reset (%r/%r -> %r/%r): it is NOT an edit"
                        % (label, before_state.get("undo_depth"), before_state.get("undo_cursor"),
                           after_state.get("undo_depth"), after_state.get("undo_cursor")))
    if digest_before != digest_after or not digest_before:
        problems.append("%s: the edit-data digest moved over the reset (%s -> %s): the action's bytes must not change"
                        " by one byte" % (label, str(digest_before)[:16], str(digest_after)[:16]))
    if product_before != product_after or not product_before:
        problems.append("%s: the product's sha256 moved over the reset (%s -> %s): the delivered bytes must not"
                        " change by one byte" % (label, str(product_before)[:16], str(product_after)[:16]))
    problems += must_differ_problems(label, sha_before, sha_after, "frame readings",
                                     "the world must really have changed: the reseed discarded its history")
    return problems


def reset_refusal_problems(label, answer, cell, wanted_cell):
    """重置物理**只在实时预览下出现**：别处具名拒绝、什么都不做。空 = 一致。"""
    problems = []
    if answer.get("ok"):
        problems.append("%s: the reset was ACCEPTED in the %r preview (it must only do anything in the %r one)"
                        % (label, cell, wanted_cell))
    if number_of(answer, "exit_code", -1) != 2:
        problems.append("%s: the refusal carries exit_code=%r (a refusal means nothing was done: 2)"
                        % (label, answer.get("exit_code")))
    text = " ".join(str(answer.get(key) or "") for key in ("refusal", "text", "traceback"))
    if "reset" not in text:
        problems.append("%s: the refusal does not name the command it refused: %s" % (label, fold(text, 400)))
    if cell not in text:
        problems.append("%s: the refusal does not name the preview this session is in (%r): %s"
                        % (label, cell, fold(text, 400)))
    if wanted_cell not in text:
        problems.append("%s: the refusal does not name the preview where this command does anything (%r): %s"
                        % (label, wanted_cell, fold(text, 400)))
    return problems


def start_frame_hint_problems(label, blob, cell, named_start):
    """实时下改起始帧照旧成功，且给一句**具名**提示（它此刻不改变你看见的那一份）。空 = 一致。"""
    problems = []
    lines = [line for line in (blob or "").splitlines() if HINT in line]
    if cell == REAL_TIME:
        if not lines:
            problems.append("%s: the load answers with no %s line at all, so the start frame %d was taken silently"
                            " (in this preview it does not decide the copy you are looking at)"
                            % (label, HINT, named_start))
            return problems
        got = fields("\n".join(lines))
        if got.get(START_FRAME_CELL) != str(named_start):
            problems.append("%s: the %s line names %s=%r while the session was opened with %d"
                            % (label, HINT, START_FRAME_CELL, got.get(START_FRAME_CELL), named_start))
        if got.get(WORLD_START) != CURRENT_STATE:
            problems.append("%s: the %s line says %s=%r while this preview answers %r"
                            % (label, HINT, WORLD_START, got.get(WORLD_START), CURRENT_STATE))
    else:
        if lines:
            problems.append("%s: the export preview answered with a %s line (%s): in that preview the start frame IS"
                            " what decides the copy you look at, so saying otherwise would be a lie"
                            % (label, HINT, fold(" ".join(lines), 200)))
    if ("%s %d" % (START_FRAME_CELL, named_start)) not in (blob or "") and \
       ("frames %d.." % named_start) not in (blob or ""):
        problems.append("%s: the run does not name the start frame %d anywhere (the load did not land it)"
                        % (label, named_start))
    return problems


# ------------------------------------------------------------------ 形状那一条（"只有一处"）

def source_text(rel):
    with open(os.path.join(ROOT, rel.replace("/", os.sep)), encoding="utf-8", errors="replace", newline="") as handle:
        return handle.read()


def enclosing_definition(lines, index):
    """调用点外面那个**顶层定义**（签名可能占好几行，所以拼起来看）：定义从第 0 列开始。"""
    for back in range(index, -1, -1):
        line = lines[back]
        if not line or line[0] in (" ", "\t"):
            continue
        if line.lstrip().startswith(("//", "*", "/*", "#")):
            continue
        joined = []
        for forward in range(back, min(index, back + 6) + 1):
            joined.append(lines[forward].strip())
            if lines[forward].rstrip().endswith("{"):
                break
        return " ".join(joined)
    return "(top level)"


def rebuild_call_sites(text):
    """`request_rebuild(` 的**调用点**（.request_rebuild( / ->request_rebuild(），带宿主的函数签名。"""
    lines = text.split("\n")
    sites = []
    for index, line in enumerate(lines):
        if not any(token in line for token in REBUILD_CALLS):
            continue
        sites.append({"line": index + 1, "text": line.strip(), "host": enclosing_definition(lines, index)})
    return sites


def reset_body(text):
    """重置那一段的函数体（从它的签名到它自己的收尾大括号）。"""
    start = text.find("PhysicsResetReadings TimelineSession::reset_physics(")
    if start < 0:
        return ""
    end = text.find("\n}\n", start)
    return text[start:end if end > 0 else len(text)]


def one_place_problems(text, machinery):
    """重置物理是**一条请求流过那条缝**，不是第二处判定。空 = 一致。"""
    problems = []
    sites = rebuild_call_sites(text)
    hosts = [site["host"] for site in sites]
    if len(sites) != 2:
        problems.append("%s: request_rebuild( is called from %d place(s) (%s): it must be exactly two - the export"
                        " policy's own judgment (%s) and the one explicit request the reset makes (%s). One more"
                        " caller is a second place that decides whether the world starts over."
                        % (TIMELINE_SOURCE, len(sites),
                           "; ".join("line %d in %s" % (site["line"], site["host"]) for site in sites),
                           POLICY_HOST, RESET_HOST))
    else:
        for site in sites:
            if POLICY_HOST not in site["host"] and RESET_HOST not in site["host"]:
                problems.append("%s: request_rebuild( is called at line %d from %s, which is neither the export"
                                " policy nor the reset - a third place decides whether the world starts over"
                                % (TIMELINE_SOURCE, site["line"], site["host"]))
    if not any(RESET_HOST in host for host in hosts):
        problems.append("%s: the reset does not go through request_rebuild( at all - it must be that one explicit"
                        " request (anything else is a second implementation of 'discard the world')"
                        % TIMELINE_SOURCE)
    body = reset_body(text)
    if not body:
        problems.append("%s: cannot find %s's body (the criterion has come adrift from the code)"
                        % (TIMELINE_SOURCE, RESET_HOST))
        return problems
    for token in JUDGMENT_TOKENS:
        if token in body:
            problems.append("%s: the reset's body contains %r: the reset must not JUDGE whether the world starts over"
                            " (that answer lives in the export policy, and it is asked exactly once)"
                            % (TIMELINE_SOURCE, token))
    offenders = [token for token in MODE_TOKENS if token in machinery]
    if offenders:
        problems.append("%s: the common machinery names the preview mode (%s): the two previews stand on one"
                        " machinery and it knows neither of their names"
                        % (MACHINERY_SOURCE, ", ".join(offenders)))
    return problems


# ------------------------------------------------------------------ 那一台离屏控制端口窗口

PORT_SCRIPT_HEAD = "import mmdm\nimport os\n"


def run_port_script(port, code):
    """一条脚本请求：那一跑新增的会话账行由**答案**交回来（见 log_line），脚本不必自己去够。"""
    body = PORT_SCRIPT_HEAD + code + "\n"
    return port.ask_json({"op": "run_script", "script": body}, read_timeout=900)



#: 那两条 timeline_dump 的臂（种子暂态那一族）与那一条"世界落后游标"的脚本臂：各建一次。
_DUMP_ARMS = {}
_RESET_AT_THE_CURSOR = {}
_SEEDED_AT_START = {}


def run_timeline_dump(tag, preview, scrub):
    """一次 timeline_dump：那一跑自己的 JSON 报告就是这里的读数来源（数据路径，没有常驻那一拍）。"""
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, tag + ".json")
    if os.path.isfile(path):
        os.remove(path)
    environment = gui_environment()
    process_env = dict(os.environ)
    process_env["PATH"] = environment.qt_bin + os.pathsep + process_env.get("PATH", "")
    process_env["QT_QPA_PLATFORM"] = "offscreen"
    proc = subprocess.run([environment.exe, "timeline_dump", "--output", path, "--model", MODEL,
                           "--motion", MOTION, "--preview", preview, "--scrub", scrub],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=900, env=process_env, cwd=ROOT)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def timeline_dump_arm(preview):
    """那一跑（同一个夹具、同一串请求、只差 --preview）：读数就是它自己的 JSON 报告。只建一次。"""
    if preview not in _DUMP_ARMS:
        proc, data = run_timeline_dump("dump-" + preview, preview, str(LAG_FRAME))
        if proc.returncode != 0 or data is None:
            raise AssertionError("the %s timeline_dump arm did not run (rc=%d): %s"
                                 % (preview, proc.returncode, fold((proc.stdout or "") + (proc.stderr or ""))))
        _DUMP_ARMS[preview] = data
    return _DUMP_ARMS[preview]


#: "世界落后游标时重置"那一臂的脚本：先点名读一次让世界停在第 0 帧，**只挪游标**到 LAG_FRAME，再重置 ——
#: 于是种子必须落在游标那一帧上，而中间那些帧一帧都不跑。
RESET_AT_THE_CURSOR_LINES = [
    "import mmdm",
    "import os",
    "out = os.environ['T115_OUT']",
    "tag = os.environ['T115_TAG']",
    "mmdm.invoke_operator('set_frame', frame=0)['data']",
    "mmdm.invoke_operator('appearance')['data']",
    "mmdm.invoke_operator('dump_bones', output=os.path.join(out, tag + '-world-frame.jsonl'))['data']",
    "mmdm.invoke_operator('set_frame', frame=LAG_FRAME_VALUE)['data']",
    "reset = mmdm.invoke_operator('reset_physics')",
    "print('LOG ' + reset['log'][-1])",
    "mmdm.invoke_operator('dump_bones', output=os.path.join(out, tag + '-reset-frame.jsonl'))['data']",
    "state = mmdm.invoke_operator('state')['data']",
    "print('CELL frame=%s world_frame=%s undo_depth=%s undo_cursor=%s'"
    " % (state['frame'], state['world_frame'], state['undo_depth'], state['undo_cursor']))",
]


def reset_at_the_cursor_arm():
    """那一条臂（只建一次）：世界落后游标时的重置 —— 那一行日志 + 两份骨矩阵（世界那一帧 / 重置那一帧）。"""
    if "arm" not in _RESET_AT_THE_CURSOR:
        os.makedirs(TMP, exist_ok=True)
        tag = "reset-at-the-cursor"
        script = os.path.join(TMP, "arm-%s.py" % tag)
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("\n".join(RESET_AT_THE_CURSOR_LINES).replace("LAG_FRAME_VALUE", str(LAG_FRAME)) + "\n")
        proc = run_script_entry(["python", "--script", script, "--model", MODEL, "--motion", MOTION,
                                 "--preview", REAL_TIME],
                                env={"T115_OUT": TMP, "T115_TAG": tag})
        blob = (proc.stdout or "") + (proc.stderr or "")
        if proc.returncode != 0:
            raise AssertionError("the reset-at-the-cursor arm did not run (rc=%d): %s"
                                 % (proc.returncode, fold(blob)))
        reset_path = os.path.join(TMP, tag + "-reset-frame.jsonl")
        world_path = os.path.join(TMP, tag + "-world-frame.jsonl")
        _RESET_AT_THE_CURSOR["arm"] = {
            "proc": proc, "blob": blob,
            "log": printed_log_line(blob),
            "cell": cell_line_fields(blob),
            "reset_path": reset_path, "world_path": world_path,
            "reset_sha256": sha256_file(reset_path) if os.path.isfile(reset_path) else "",
            "world_sha256": sha256_file(world_path) if os.path.isfile(world_path) else "",
        }
    return _RESET_AT_THE_CURSOR["arm"]


def the_real_time_world_seeded_at_start_arm():
    """**一个从 NAMED_START 那一帧起跑的实时会话**（第一次点名读就在那一帧）：重置那一族的孪生参照。只建一次。"""
    if "arm" not in _SEEDED_AT_START:
        arm = entry_arm("real-time-start-%d" % NAMED_START, REAL_TIME, NAMED_START, False)
        if arm["proc"].returncode != 0:
            raise AssertionError("the real-time world seeded at frame %d did not run (rc=%d): %s"
                                 % (NAMED_START, arm["proc"].returncode, fold(arm["blob"])))
        _SEEDED_AT_START["arm"] = arm
    return _SEEDED_AT_START["arm"]


#: "从会话一开始就在导出预览"那一臂：两种跑法（先跑哪一类）都要它，所以只建一次。
_FROM_THE_START = {}


def the_from_the_start_arm():
    if "arm" not in _FROM_THE_START:
        _FROM_THE_START["arm"] = entry_arm("export-from-the-start", EXPORT, None, True)
        arm = _FROM_THE_START["arm"]
        if arm["proc"].returncode != 0:
            raise AssertionError("the export-from-the-start arm did not run (rc=%d): %s"
                                 % (arm["proc"].returncode, fold(arm["blob"])))
    return _FROM_THE_START["arm"]


class TheSwitchAndTheResetTest(unittest.TestCase):
    """**一台**离屏控制端口窗口：切到导出 / 切回实时 / 切来切去 / 重置物理 / 具名拒绝，全在同一条会话上。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.port = Port(label="t115-switch")
        if cls.port.port is None:
            raise AssertionError("the window opened no control port at all: %s" % fold("\n".join(cls.port.lines)))
        answer = cls.script("mmdm.invoke_operator('open_model', path=%r)['data']\nmmdm.invoke_operator('open_motion', path=%r)['data']" % (MODEL, MOTION))
        if not answer.get("ok"):
            raise AssertionError("the fixture did not load: %s" % fold(json.dumps(answer)))

        def dump(tag):
            path = os.path.join(TMP, tag + ".jsonl")
            return cls.script("mmdm.invoke_operator('dump_bones', output=%r)['data']" % path), path

        # ---- 实时：那一串走法（世界带着它自己的历史走），然后读这一帧的字节 ----
        cls.to_real_time = cls.script("mmdm.invoke_operator('set_preview', name=%r)['data']" % REAL_TIME)
        for frame in WALK:
            cls.script("mmdm.invoke_operator('set_frame', frame=%d)['data']\nmmdm.invoke_operator('appearance')['data']" % frame)
        cls.before_switch = cls.script("mmdm.invoke_operator('state')['data']").get("state") or {}
        cls.rt_dump, cls.rt_path = dump("real-time")
        cls.rt_evidence = cls.named("mmdm.invoke_operator('evidence')['data']")
        cls.rt_digest = cls.edit_digest()
        cls.rt_product = cls.rt_evidence.get("product_sha256")

        # ---- 切到导出（同步）：读数 + 那一帧的字节 ----
        cls.to_export = cls.script("mmdm.invoke_operator('set_preview', name=%r)['data']" % EXPORT)
        cls.to_export_log = log_line(cls.to_export)
        cls.after_export = cls.to_export.get("state") or {}
        cls.switched_dump, cls.switched_path = dump("switched-once")
        cls.switched_evidence = cls.named("mmdm.invoke_operator('evidence')['data']")
        cls.switched_digest = cls.edit_digest()
        cls.switched_product = cls.switched_evidence.get("product_sha256")

        # ---- 切回实时：读数（接着走、不重建） ----
        cls.back = cls.script("mmdm.invoke_operator('set_preview', name=%r)['data']" % REAL_TIME)
        cls.back_log = log_line(cls.back)
        cls.after_back = cls.back.get("state") or {}

        # ---- 再切到导出：第三次与第一次逐位相同 ----
        cls.to_export_again = cls.script("mmdm.invoke_operator('set_preview', name=%r)['data']" % EXPORT)
        cls.to_export_again_log = log_line(cls.to_export_again)
        cls.switched_again_dump, cls.switched_again_path = dump("switched-twice")

        # ---- 切回实时，然后**重置物理** ----
        cls.back_again = cls.script("mmdm.invoke_operator('set_preview', name=%r)['data']" % REAL_TIME)
        cls.back_again_log = log_line(cls.back_again)
        cls.before_reset = cls.script("mmdm.invoke_operator('state')['data']").get("state") or {}
        cls.reset = cls.script("mmdm.invoke_operator('reset_physics')['data']")
        cls.reset_log = log_line(cls.reset)
        cls.after_reset = cls.reset.get("state") or {}
        cls.reset_dump, cls.reset_path = dump("after-reset")
        cls.reset_evidence = cls.named("mmdm.invoke_operator('evidence')['data']")
        cls.reset_digest = cls.edit_digest()
        cls.reset_product = cls.reset_evidence.get("product_sha256")
        cls.undo_after_reset = cls.script("mmdm.invoke_operator('undo')['data']")

        # ---- 导出预览下：同一条命令**具名拒绝** ----
        cls.to_export_for_the_refusal = cls.script("mmdm.invoke_operator('set_preview', name=%r)['data']" % EXPORT)
        cls.refusal_state = cls.to_export_for_the_refusal.get("state") or {}
        cls.refused = cls.script("mmdm.invoke_operator('reset_physics')['data']")
        cls.after_refusal = cls.script("mmdm.invoke_operator('state')['data']").get("state") or {}

        # ---- 世界**落后游标**那一格：只挪游标、世界还在原处 —— 重置要种在**游标那一帧**上 ----
        #   先把世界摆到第 0 帧（点名读一次），再只挪游标：这一步之后 cursor=5 而 world=0，正是那一格。
        cls.back_for_the_lag = cls.script("mmdm.invoke_operator('set_preview', name=%r)['data']" % REAL_TIME)
        cls.read_at_the_world_frame = cls.script("mmdm.invoke_operator('set_frame', frame=0)['data']\nmmdm.invoke_operator('appearance')['data']")
        cls.lag_world_state = cls.script("mmdm.invoke_operator('state')['data']").get("state") or {}
        cls.move_the_cursor = cls.script("mmdm.invoke_operator('set_frame', frame=%d)['data']" % LAG_FRAME)
        cls.lag_before = cls.script("mmdm.invoke_operator('state')['data']").get("state") or {}
        cls.lag_reset = cls.script("mmdm.invoke_operator('reset_physics')['data']")
        cls.lag_reset_log = log_line(cls.lag_reset)
        cls.lag_after = cls.lag_reset.get("state") or {}
        cls.lag_undo = cls.script("mmdm.invoke_operator('undo')['data']")

        for name, answer in (("set_preview(real-time) for the lagging arm", cls.back_for_the_lag),
                             ("the read at the world frame", cls.read_at_the_world_frame),
                             ("the cursor move", cls.move_the_cursor),
                             ("the reset at the cursor frame", cls.lag_reset)):
            if not answer.get("ok"):
                raise AssertionError("%s did not run: %s" % (name, fold(json.dumps(answer))))

        for name, answer in (("set_preview(real-time)", cls.to_real_time),
                             ("set_preview(export)", cls.to_export),
                             ("set_preview(real-time) again", cls.back),
                             ("set_preview(export) again", cls.to_export_again),
                             ("reset_physics", cls.reset)):
            if not answer.get("ok"):
                raise AssertionError("%s did not run: %s" % (name, fold(json.dumps(answer))))
        print("[T115] the switch to the export preview: %s" % fold(cls.to_export_log, 800))
        print("[T115] the switch back to the real-time preview: %s" % fold(cls.back_log, 600))
        print("[T115] the reset: %s" % fold(cls.reset_log, 700))
        print("[T115] the refused reset in the export preview: rc=%s text=%s"
              % (cls.refused.get("exit_code"), fold(str(cls.refused.get("refusal") or cls.refused.get("text")), 400)))
        print("[T115] the frame-%d bytes: real-time %s | switched once %s | switched twice %s | after the reset %s"
              % (DEEP, sha256_file(cls.rt_path)[:16], sha256_file(cls.switched_path)[:16],
                 sha256_file(cls.switched_again_path)[:16], sha256_file(cls.reset_path)[:16]))
        print("[T115] the world lagging the cursor: cursor %s world %s -> after the reset cursor %s world %s | %s"
              % (cls.lag_before.get("frame"), cls.lag_before.get("world_frame"),
                 cls.lag_after.get("frame"), cls.lag_after.get("world_frame"), fold(cls.lag_reset_log, 500)))

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    @classmethod
    def script(cls, code):
        return run_port_script(cls.port, code)

    @classmethod
    def edit_digest(cls):
        """编辑数据的那 64 位：**点名**问一次（那一次点名走摘要算子）—— 证据里没有这一格。"""
        answer = cls.named("mmdm.invoke_operator('digest', scope='edit_data', frame='None', start_frame='None', preview='None')['data']")
        value = str(answer.get("digest_value") or "")
        if not HEX64.match(value):
            raise AssertionError("naming the edit-data digest answered %r, not a sha256: %s"
                                 % (value, fold(json.dumps(answer))))
        return value

    @classmethod
    def named(cls, code):
        """某个算子**自己交出来的那份对象**（脚本把它原样印出来，判据读的就是它）。"""
        answer = cls.script("import json\nprint('NAMED ' + json.dumps(%s, sort_keys=True))" % code)
        if not answer.get("ok"):
            raise AssertionError("the named command did not run: %s" % fold(json.dumps(answer)))
        for line in (answer.get("text") or "").splitlines():
            if line.startswith("NAMED "):
                return json.loads(line[len("NAMED "):])
        raise AssertionError("the script printed no NAMED line: %s" % fold(json.dumps(answer)))

    def sha(self, path):
        return sha256_file(path)

    # ---- 判据 1：切到导出同步完成，当下给一句具名的话 ----

    def test_switching_to_the_export_preview_rebuilds_the_world_synchronously(self):
        problems = switch_to_export_problems("the switch to the export preview", self.to_export_log,
                                             self.after_export, DEEP, 0)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_switch_that_only_changed_the_cell_turns_that_criterion_red(self):
        control = switch_to_export_problems("the switch to the export preview", self.to_export_log,
                                            self.after_export, DEEP, 0)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        stale = dict(self.after_export)
        stale["world_frame"] = 0
        problems = switch_to_export_problems("the switch to the export preview", self.to_export_log, stale, DEEP, 0)
        self.assertTrue(problems, "a switch that left the world behind is still judged as fine")
        self.assertIn(WORLD_FRAME, "\n".join(problems))
        silent = " ".join(token for token in self.to_export_log.split() if not token.startswith(REBUILT + "="))
        problems = switch_to_export_problems("the switch to the export preview", silent, self.after_export, DEEP, 0)
        self.assertTrue(problems, "a switch that says nothing about the rebuild is still judged as fine")
        self.assertIn(REBUILT, "\n".join(problems))
        not_replayed = " ".join(token for token in self.to_export_log.split() if not token.startswith(REPLAYED + "="))
        problems = switch_to_export_problems("the switch to the export preview", not_replayed, self.after_export,
                                             DEEP, 0)
        self.assertTrue(problems, "a switch that does not say where the replay ran is still judged as fine")
        self.assertIn(REPLAYED, "\n".join(problems))

    # ---- 判据 2：切到导出之后点名读到的证据与"从会话一开始就在导出"逐位相同 ----

    def test_the_switched_session_reads_bit_for_bit_what_an_export_session_reads(self):
        self.assertTrue(os.path.isfile(self.switched_path), "the switched session wrote no bone dump")
        reference = the_from_the_start_arm()
        problems = bit_for_bit_problems("the frame-%d bytes" % DEEP, self.sha(self.switched_path),
                                        reference["sha256"],
                                        "bone dumps (this family's frame digest)")
        self.assertEqual(problems, [], "\n".join(problems))
        #   控制组：实时那一份在同一个帧号上**不是**这一份（否则上面那条比的是同一个世界，什么都没判）。
        problems = must_differ_problems("the frame-%d bytes" % DEEP, self.sha(self.rt_path),
                                        self.sha(self.switched_path), "bone dumps",
                                        "the real-time world carried its own history, so a switch that did nothing"
                                        " would leave these two identical")
        self.assertEqual(problems, [], "\n".join(problems))
        #   点名证据那两条（编辑摘要与产物 sha256）**前后不变**：产物与模式无关，那正是它们的意义。
        problems = bit_for_bit_problems("the named evidence", self.rt_digest, self.switched_digest,
                                        "edit-data digests")
        problems += bit_for_bit_problems("the named evidence", self.rt_product, self.switched_product,
                                         "product sha256s")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_switched_session_that_reads_another_world_turns_that_criterion_red(self):
        reference = the_from_the_start_arm()
        control = bit_for_bit_problems("the frame-%d bytes" % DEEP, self.sha(self.switched_path),
                                       reference["sha256"], "bone dumps")
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        problems = bit_for_bit_problems("the frame-%d bytes" % DEEP, self.sha(self.rt_path),
                                        reference["sha256"], "bone dumps")
        self.assertTrue(problems, "the real-time world's bytes pass as the export ones: this criterion cannot see"
                                  " whether the switch happened at all")
        joined = "\n".join(problems)
        self.assertIn(self.sha(self.rt_path)[:12], joined)
        self.assertIn(reference["sha256"][:12], joined)
        problems = must_differ_problems("the frame-%d bytes" % DEEP, self.sha(self.switched_path),
                                        self.sha(self.switched_path), "bone dumps", "control arm")
        self.assertTrue(problems, "two identical readings pass the 'these two must differ' arm")

    # ---- 判据 3：切回实时接着走；切来切去幂等 ----

    def test_switching_back_keeps_the_world_it_has(self):
        problems = switch_back_problems("the switch back to the real-time preview", self.back_log,
                                        self.after_export, self.after_back)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_switch_back_that_reseeds_the_world_turns_that_criterion_red(self):
        control = switch_back_problems("the switch back to the real-time preview", self.back_log,
                                       self.after_export, self.after_back)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        rebuilt = self.back_log.replace(REBUILT + "=0", REBUILT + "=1")
        self.assertNotEqual(rebuilt, self.back_log, "the anchor for this counter-proof is not in the reading")
        problems = switch_back_problems("the switch back to the real-time preview", rebuilt,
                                        self.after_export, self.after_back)
        self.assertTrue(problems, "a switch back that rebuilt the world is still judged as fine")
        self.assertIn(REBUILT, "\n".join(problems))
        moved = dict(self.after_back)
        moved["world_frame"] = DEEP + 3
        problems = switch_back_problems("the switch back to the real-time preview", self.back_log,
                                        self.after_export, moved)
        self.assertTrue(problems, "a switch back that moved the world frame is still judged as fine")
        self.assertIn(WORLD_FRAME, "\n".join(problems))

    def test_switching_back_and_forth_is_idempotent(self):
        self.assertTrue(os.path.isfile(self.switched_again_path), "the second switch wrote no bone dump")
        problems = bit_for_bit_problems("the third reading against the first",
                                        self.sha(self.switched_again_path), self.sha(self.switched_path),
                                        "bone dumps")
        first = fields(self.to_export_log)
        third = fields(self.to_export_again_log)
        for cell in (WORLD_START, REBUILT, REQUESTS, REASON, REPLAYED):
            if first.get(cell) != third.get(cell):
                problems.append("the third switch's %s reads %r while the first one read %r: switching back and forth"
                                " must be idempotent" % (cell, third.get(cell), first.get(cell)))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_third_switch_that_lands_elsewhere_turns_that_criterion_red(self):
        control = bit_for_bit_problems("the third reading against the first",
                                       self.sha(self.switched_again_path), self.sha(self.switched_path), "bone dumps")
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        problems = bit_for_bit_problems("the third reading against the first", self.sha(self.rt_path),
                                        self.sha(self.switched_path), "bone dumps")
        self.assertTrue(problems, "the real-time world's bytes pass as the third switch's reading")
        doctored = self.to_export_again_log.replace(REASON + "=frame-rewound", REASON + "=same-frame-rerun")
        self.assertNotEqual(doctored, self.to_export_again_log,
                            "the anchor for this counter-proof is not in the reading")
        first = fields(self.to_export_log)
        third = fields(doctored)
        self.assertNotEqual(first.get(REASON), third.get(REASON),
                            "the two readings this counter-proof compares do not actually differ")


    # ---- 判据 4 的另一半：世界**落后游标**时，重置种在**游标那一帧**上 ----

    def test_the_reset_seeds_on_the_frame_the_session_stands_on(self):
        problems = reset_at_the_cursor_problems("the reset with the world lagging the cursor", self.lag_reset_log,
                                                self.lag_before, self.lag_after, LAG_FRAME,
                                                number_of(self.lag_before, "substeps", -1))
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertFalse(self.lag_undo.get("ok"),
                         "the lagging reset left something on the undo stack: %s" % fold(json.dumps(self.lag_undo)))
        self.assertEqual(number_of(self.lag_world_state, "world_frame", -2), 0,
                         "the arm is not the lagging one: after the read at frame 0 the world is %r"
                         % self.lag_world_state.get("world_frame"))

    def test_a_reset_that_seeded_on_the_old_world_frame_turns_that_criterion_red(self):
        control = reset_at_the_cursor_problems("the reset with the world lagging the cursor", self.lag_reset_log,
                                               self.lag_before, self.lag_after, LAG_FRAME,
                                               number_of(self.lag_before, "substeps", -1))
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        world_before = number_of(self.lag_before, "world_frame", -2)
        stale = self.lag_reset_log.replace("%s=%d" % (RESEEDED_AT, LAG_FRAME),
                                           "%s=%d" % (RESEEDED_AT, world_before))
        self.assertNotEqual(stale, self.lag_reset_log, "the anchor for this counter-proof is not in the reading")
        problems = reset_at_the_cursor_problems("the reset with the world lagging the cursor", stale,
                                                self.lag_before, self.lag_after, LAG_FRAME,
                                                number_of(self.lag_before, "substeps", -1))
        self.assertTrue(problems, "a reset that seeded on the frame the world happened to be on is still fine")
        self.assertTrue(problems_named(problems, RESEEDED_AT), "the red does not name %s: %r"
                        % (RESEEDED_AT, problems))
        left = self.lag_reset_log.replace("%s=%d->%d" % (WORLD_FRAME, world_before, LAG_FRAME),
                                          "%s=%d->%d" % (WORLD_FRAME, world_before, world_before))
        self.assertNotEqual(left, self.lag_reset_log, "the anchor for this counter-proof is not in the reading")
        problems = reset_at_the_cursor_problems("the reset with the world lagging the cursor", left,
                                                self.lag_before, self.lag_after, LAG_FRAME,
                                                number_of(self.lag_before, "substeps", -1))
        self.assertTrue(problems, "a reset that left the world where it was is still judged as fine")
        self.assertTrue(problems_named(problems, WORLD_FRAME), "the red does not name %s: %r"
                        % (WORLD_FRAME, problems))

    def test_a_reset_that_replayed_the_frames_or_ran_the_pre_roll_turns_that_criterion_red(self):
        substeps = number_of(self.lag_before, "substeps", -1)
        control = reset_at_the_cursor_problems("the reset with the world lagging the cursor", self.lag_reset_log,
                                               self.lag_before, self.lag_after, LAG_FRAME, substeps)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        evaluations = step_pair(self.lag_reset_log, EVALUATIONS)
        replayed = self.lag_reset_log.replace("%s=%d->%d" % (EVALUATIONS, evaluations[0], evaluations[1]),
                                              "%s=%d->%d" % (EVALUATIONS, evaluations[0],
                                                             evaluations[0] + LAG_FRAME + 1))
        self.assertNotEqual(replayed, self.lag_reset_log, "the anchor for this counter-proof is not in the reading")
        problems = reset_at_the_cursor_problems("the reset with the world lagging the cursor", replayed,
                                                self.lag_before, self.lag_after, LAG_FRAME, substeps)
        self.assertTrue(problems, "a reset that replayed the frames between the world and the cursor is still fine")
        self.assertTrue(problems_named(problems, EVALUATIONS), "the red does not name %s: %r"
                        % (EVALUATIONS, problems))
        steps = step_pair(self.lag_reset_log, STEPPER_STEPS)
        preroll = self.lag_reset_log.replace("%s=%d->%d" % (STEPPER_STEPS, steps[0], steps[1]),
                                             "%s=%d->%d" % (STEPPER_STEPS, steps[0], steps[1] + 220))
        self.assertNotEqual(preroll, self.lag_reset_log, "the anchor for this counter-proof is not in the reading")
        problems = reset_at_the_cursor_problems("the reset with the world lagging the cursor", preroll,
                                                self.lag_before, self.lag_after, LAG_FRAME, substeps)
        self.assertTrue(problems, "a reset whose world ran the pre-roll is still judged as fine")
        self.assertTrue(problems_named(problems, STEPPER_STEPS), "the red does not name %s: %r"
                        % (STEPPER_STEPS, problems))

    # ---- 判据 4/5：重置物理 ----

    def test_the_reset_reseeds_in_place_and_moves_nothing_else(self):
        problems = reset_problems("the reset", self.reset_log, self.before_reset, self.after_reset,
                                  self.switched_digest, self.reset_digest,
                                  self.switched_product, self.reset_product,
                                  self.sha(self.switched_again_path), self.sha(self.reset_path))
        self.assertEqual(problems, [], "\n".join(problems))
        #   撤销栈那一格**另有一条**读数：重置之后撤销**什么都没有**（拒绝），所以它没有留下可撤销的条目。
        self.assertFalse(self.undo_after_reset.get("ok"),
                         "the reset left something on the undo stack: %s"
                         % fold(json.dumps(self.undo_after_reset)))
        self.assertEqual(number_of(self.after_reset, "undo_depth", -1), 0,
                         "the reset pushed an undo-stack entry: %s" % self.after_reset)

    def test_a_reset_that_discarded_nothing_turns_that_criterion_red(self):
        control = reset_problems("the reset", self.reset_log, self.before_reset, self.after_reset,
                                 self.switched_digest, self.reset_digest,
                                 self.switched_product, self.reset_product,
                                 self.sha(self.switched_again_path), self.sha(self.reset_path))
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        kept = self.reset_log.replace(REQUESTS + "=1", REQUESTS + "=0")
        self.assertNotEqual(kept, self.reset_log, "the anchor for this counter-proof is not in the reading")
        problems = reset_problems("the reset", kept, self.before_reset, self.after_reset,
                                  self.switched_digest, self.reset_digest,
                                  self.switched_product, self.reset_product,
                                  self.sha(self.switched_again_path), self.sha(self.reset_path))
        self.assertTrue(problems, "a reset that sent no rebuild request is still judged as fine")
        self.assertIn(REQUESTS, "\n".join(problems))
        ledger = re.sub(r"%s=\d+->\d+" % STEPPER_STEPS, STEPPER_STEPS + "=232->234", self.reset_log)
        self.assertNotEqual(ledger, self.reset_log, "the anchor for this counter-proof is not in the reading")
        problems = reset_problems("the reset", ledger, self.before_reset, self.after_reset,
                                  self.switched_digest, self.reset_digest,
                                  self.switched_product, self.reset_product,
                                  self.sha(self.switched_again_path), self.sha(self.reset_path))
        self.assertTrue(problems,
                        "a reset whose step ledger grew (the world kept its history) is still judged as fine")
        self.assertIn(STEPPER_STEPS, "\n".join(problems))
        problems = reset_problems("the reset", self.reset_log, self.before_reset, self.after_reset,
                                  self.switched_digest, "0" * 64,
                                  self.switched_product, self.reset_product,
                                  self.sha(self.switched_again_path), self.sha(self.reset_path))
        self.assertTrue(problems, "a reset that moved the edit digest is still judged as fine")
        self.assertIn("digest", "\n".join(problems))
        problems = reset_problems("the reset", self.reset_log, self.before_reset, self.after_reset,
                                  self.switched_digest, self.reset_digest,
                                  self.switched_product, self.reset_product,
                                  self.sha(self.switched_again_path), self.sha(self.switched_again_path))
        self.assertTrue(problems, "a reset that left the world's bytes alone is still judged as fine")
        self.assertIn("frame readings", "\n".join(problems))
        stack = dict(self.after_reset)
        stack["undo_depth"] = 1
        problems = reset_problems("the reset", self.reset_log, self.before_reset, stack,
                                  self.switched_digest, self.reset_digest,
                                  self.switched_product, self.reset_product,
                                  self.sha(self.switched_again_path), self.sha(self.reset_path))
        self.assertTrue(problems, "a reset that pushed an undo entry is still judged as fine")
        self.assertIn("undo", "\n".join(problems))

    def test_the_reset_is_refused_by_name_outside_the_real_time_preview(self):
        problems = reset_refusal_problems("the reset in the export preview", self.refused, EXPORT, REAL_TIME)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(number_of(self.after_refusal, "frame", -1), DEEP, str(self.after_refusal))
        self.assertEqual(number_of(self.after_refusal, "world_frame", -2), DEEP, str(self.after_refusal))
        self.assertEqual(self.after_refusal.get("undo_depth"), self.refusal_state.get("undo_depth"))

    def test_an_accepted_reset_in_the_export_preview_turns_that_criterion_red(self):
        control = reset_refusal_problems("the reset in the export preview", self.refused, EXPORT, REAL_TIME)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        accepted = dict(self.refused)
        accepted["ok"] = True
        accepted["exit_code"] = 0
        problems = reset_refusal_problems("the reset in the export preview", accepted, EXPORT, REAL_TIME)
        self.assertTrue(problems, "a reset that was ACCEPTED in the export preview is still judged as fine")
        self.assertIn(EXPORT, "\n".join(problems))

    # ---- 判据 6：重置物理是"一条请求流过那条缝"（形状 + 反证） ----

    def test_the_reset_is_one_explicit_request_and_not_a_second_judgment(self):
        problems = one_place_problems(source_text(TIMELINE_SOURCE), source_text(MACHINERY_SOURCE))
        self.assertEqual(problems, [], "\n".join(problems))
        sites = rebuild_call_sites(source_text(TIMELINE_SOURCE))
        print("[T115] the two call sites of request_rebuild(: %s"
              % "; ".join("line %d in %s" % (site["line"], site["host"]) for site in sites))

    def test_a_third_place_that_requests_a_rebuild_turns_that_criterion_red(self):
        text = source_text(TIMELINE_SOURCE)
        machinery = source_text(MACHINERY_SOURCE)
        control = one_place_problems(text, machinery)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        anchor = "    const bool starts_over = world_starts_over();\n"
        self.assertIn(anchor, text, "the anchor for this counter-proof is not in the source")
        patched = text.replace(anchor,
                               anchor + "    if (world_frame_ < 0) owned_stepper_->request_rebuild(target,"
                                        " PhysicsWorldRebuildNote{});\n", 1)
        problems = one_place_problems(patched, machinery)
        self.assertTrue(problems, "a third place that requests a rebuild is still judged as fine")
        self.assertIn("TimelineSession::seek_world", "\n".join(problems))
        #   反证二：让重置自己判一次"要不要"（那就是第二处判定）。
        body = reset_body(text)
        self.assertTrue(body, "the reset's body was not found")
        judged = text.replace(body, body.replace("owned_stepper_->request_rebuild(frame, note);",
                                                 "if (world_policy_.starts_over()) {}\n"
                                                 "    owned_stepper_->request_rebuild(frame, note);", 1), 1)
        problems = one_place_problems(judged, machinery)
        self.assertTrue(problems, "a reset that judges whether the world starts over is still judged as fine")
        self.assertIn("starts_over(", "\n".join(problems))

    def test_a_mode_name_in_the_common_machinery_turns_that_criterion_red(self):
        text = source_text(TIMELINE_SOURCE)
        machinery = source_text(MACHINERY_SOURCE)
        control = one_place_problems(text, machinery)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        patched = machinery.replace("class PhysicsStepper {",
                                    "class PhysicsStepper {\n    static constexpr int kPreviewExportMode = 0;", 1)
        problems = one_place_problems(text, patched)
        self.assertTrue(problems, "a mode name in the common machinery is still judged as fine")
        self.assertIn(MACHINERY_SOURCE, "\n".join(problems))


# ------------------------------------------------------------------ 那三条脚本入口的臂

ENTRY_LINES = [
    "import mmdm",
    "import os",
    "out = os.environ['T115_OUT']",
    "tag = os.environ['T115_TAG']",
    "state = mmdm.invoke_operator('state')['data']",
    "print('CELL preview=%s start=%s frame=%s' % (state['preview'], state['start_frame'], state['frame']))",
    "WALK",
    "mmdm.invoke_operator('dump_bones', output=os.path.join(out, tag + '.jsonl'))['data']",
    "state = mmdm.invoke_operator('state')['data']",
    "print('CELL preview=%s start=%s frame=%s' % (state['preview'], state['start_frame'], state['frame']))",
]


def run_script_entry(argv, timeout=900, env=None):
    environment = gui_environment()
    process_env = dict(os.environ)
    process_env["PATH"] = environment.qt_bin + os.pathsep + process_env.get("PATH", "")
    process_env["QT_QPA_PLATFORM"] = "offscreen"
    for key, value in (env or {}).items():
        process_env[key] = value
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, env=process_env, cwd=ROOT)


def entry_arm(tag, preview, start, walk):
    """一条脚本入口的臂：开场声明那一份 + 那一串走法 + 一份骨矩阵。读数就是这一跑自己的输出与那个文件。"""
    os.makedirs(TMP, exist_ok=True)
    script = os.path.join(TMP, "arm-%s.py" % tag)
    walk_code = "".join("mmdm.invoke_operator('set_frame', frame=%d)['data']\nmmdm.invoke_operator('appearance')['data']\n" % frame
                        for frame in WALK) if walk else ""
    with open(script, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(ENTRY_LINES).replace("WALK", walk_code) + "\n")
    argv = ["python", "--script", script, "--model", MODEL, "--motion", MOTION, "--preview", preview]
    if start is not None:
        argv += ["--start", str(start)]
    proc = run_script_entry(argv, env={"T115_OUT": TMP, "T115_TAG": tag})
    blob = (proc.stdout or "") + (proc.stderr or "")
    path = os.path.join(TMP, tag + ".jsonl")
    return {"proc": proc, "blob": blob, "path": path,
            "sha256": sha256_file(path) if os.path.isfile(path) else ""}


class TheStartFrameInTheRealTimePreviewTest(unittest.TestCase):
    """实时预览下改起始帧**照旧成功**，并给一句具名提示：它此刻不改变你看见的那一份。

    三条臂：全程导出预览（"从会话一开始就在导出"那一份，也是判据 2 的参照）；实时预览 + --start N
    （提示的那一臂）；导出预览 + --start N（反向那一臂：同一条声明，那条提示**不出现**）。
    """

    @classmethod
    def setUpClass(cls):
        cls.from_the_start = the_from_the_start_arm()
        cls.real_time_named = the_real_time_world_seeded_at_start_arm()
        cls.export_named = entry_arm("export-start-%d" % NAMED_START, EXPORT, NAMED_START, False)
        for name, arm in (("export-from-the-start", cls.from_the_start),
                          ("real-time with a named start frame", cls.real_time_named),
                          ("export with a named start frame", cls.export_named)):
            if arm["proc"].returncode != 0:
                raise AssertionError("the %s arm did not run (rc=%d): %s"
                                     % (name, arm["proc"].returncode, fold(arm["blob"])))
        print("[T115] the export-from-the-start arm: sha=%s" % cls.from_the_start["sha256"][:16])
        print("[T115] the real-time arm named start frame %d: %s"
              % (NAMED_START, fold("\n".join([line for line in cls.real_time_named["blob"].splitlines()
                                               if HINT in line]) or "(no hint line)", 900)))

    def test_the_named_start_frame_still_lands_and_gets_a_named_hint_in_the_real_time_preview(self):
        problems = start_frame_hint_problems("the real-time arm with a named start frame",
                                             self.real_time_named["blob"], REAL_TIME, NAMED_START)
        self.assertEqual(problems, [], "\n".join(problems))
        cell = cell_line_fields(self.real_time_named["blob"])
        self.assertEqual(cell.get("preview"), REAL_TIME, self.real_time_named["blob"])
        self.assertEqual(cell.get("start"), str(NAMED_START), self.real_time_named["blob"])
        self.assertEqual(cell.get("frame"), str(NAMED_START), self.real_time_named["blob"])

    def test_the_same_declaration_in_the_export_preview_has_no_such_hint(self):
        problems = start_frame_hint_problems("the export arm with a named start frame",
                                             self.export_named["blob"], EXPORT, NAMED_START)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_hint_arms_turn_that_criterion_red_when_they_are_swapped(self):
        control = start_frame_hint_problems("the real-time arm with a named start frame",
                                            self.real_time_named["blob"], REAL_TIME, NAMED_START)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        swapped = start_frame_hint_problems("the real-time arm with a named start frame",
                                            self.export_named["blob"], REAL_TIME, NAMED_START)
        self.assertTrue(problems_named(swapped, HINT),
                        "a run that never printed the hint passes as the real-time arm: %r" % (swapped,))
        other = start_frame_hint_problems("the export arm with a named start frame",
                                          self.real_time_named["blob"], EXPORT, NAMED_START)
        self.assertTrue(problems_named(other, HINT),
                        "a run whose answer carries the hint passes as the export arm: %r" % (other,))
        wrong_start = start_frame_hint_problems("the real-time arm with a named start frame",
                                                self.real_time_named["blob"], REAL_TIME, NAMED_START + 1)
        self.assertTrue(problems_named(wrong_start, START_FRAME_CELL),
                        "a hint that names another start frame is still judged as fine: %r" % (wrong_start,))


# ------------------------------------------------------------------ 菜单那一面（GUI 动作表）

PROBE_STEP = re.compile(
    r"^\[STEP\] window op (?P<index>\d+) (?P<op>\S+) ok=(?P<ok>[01]) status=(?P<status>\S+) "
    r"action=(?P<action>\S+) command=(?P<command>\S+) account_delta=(?P<account_delta>-?\d+) "
    r"account_lines=(?P<account_lines>\d+) record_delta=(?P<record_delta>-?\d+) "
    r"record_lines=(?P<record_lines>\d+) upload=(?P<upload>\S+) viewport=(?P<viewport>\S+) "
    r"upload_vertices=(?P<upload_vertices>\d+) upload_indices=(?P<upload_indices>\d+) "
    r"upload_frame=(?P<upload_frame>\d+) state=(?P<state>.*?) "
    r"upload_error=(?P<upload_error>.*?) message=(?P<message>.*)$")
PROBE_ACTION = re.compile(
    r"^\[OK\]\s+window action (?P<name>\S+) found=1 objectName=\S+ menu=(?P<menu>\S+) "
    r"command=(?P<command>\S+) ticket=(?P<ticket>\d+) label=(?P<label>.*)$")

#: 菜单那一项（人点得到的那一条）与它挂的命令名。
RESET_ACTION = "mmdm_action_view_reset_physics"
RESET_COMMAND = "reset_physics"
RESET_MENU = "mmdm_menu_view"


def run_window_probe(*ops, timeout=900):
    environment = gui_environment()
    process_env = dict(os.environ)
    process_env["PATH"] = environment.qt_bin + os.pathsep + process_env.get("PATH", "")
    process_env["QT_QPA_PLATFORM"] = "offscreen"
    argv = ["window_probe", "--profile", "stable"]
    for op in ops:
        argv += ["--op", op]
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, env=process_env, cwd=ROOT)


def probe_steps(proc):
    out = {}
    for line in (proc.stdout or "").splitlines():
        match = PROBE_STEP.match(line.strip())
        if match:
            out[int(match.group("index"))] = match.groupdict()
    return out


def probe_actions(proc):
    out = {}
    for line in (proc.stdout or "").splitlines():
        match = PROBE_ACTION.match(line.strip())
        if match:
            out[match.group("name")] = match.groupdict()
    return out


def menu_face_problems(label, action, ran, refused):
    """菜单那一面：那一项挂的是同一条命令名；点了真的做事；不在实时预览下具名拒绝。空 = 一致。"""
    problems = []
    if action is None:
        problems.append("%s: the window has no %s menu item at all (the action table must carry it: people"
                        " click it, agents send the same command name)" % (label, RESET_ACTION))
        return problems
    if action.get("command") != RESET_COMMAND:
        problems.append("%s: the menu item %s is wired to the command %r, not %r (the menu path and the session"
                        " command must be one and the same)"
                        % (label, RESET_ACTION, action.get("command"), RESET_COMMAND))
    if action.get("menu") != RESET_MENU:
        problems.append("%s: the menu item %s sits in %r, not %r"
                        % (label, RESET_ACTION, action.get("menu"), RESET_MENU))
    if action.get("ticket") != "0":
        problems.append("%s: the menu item %s still carries ticket=%r (it is implemented now)"
                        % (label, RESET_ACTION, action.get("ticket")))
    if ran is None:
        problems.append("%s: the trigger of %s produced no step reading at all" % (label, RESET_ACTION))
    else:
        if ran.get("action") != RESET_ACTION or ran.get("command") != RESET_COMMAND:
            problems.append("%s: the step after clicking the menu item reports action=%r command=%r, not %r/%r"
                            % (label, ran.get("action"), ran.get("command"), RESET_ACTION, RESET_COMMAND))
        #   重置物理真的动了会话（在世界里重新播种）⇒ 那一行账在**会话账**里，而且恰好一行。
        account = int(ran.get("account_delta") or 0)
        record = int(ran.get("record_delta") or 0)
        if ran.get("status") != "ok" or account != 1 or account + record != 1:
            problems.append("%s: clicking the menu item in the real-time preview gave status=%r"
                            " account_delta=%r record_delta=%r (it has to really run and add exactly one"
                            " line, to the session's own account): %s"
                            % (label, ran.get("status"), ran.get("account_delta"), ran.get("record_delta"),
                               fold(ran.get("message"), 400)))
        if RESEEDED_AT + "=" not in (ran.get("message") or ""):
            problems.append("%s: the click's own conclusion does not name the reseed (%s= ...): %s"
                            % (label, RESEEDED_AT, fold(ran.get("message"), 400)))
    if refused is None:
        problems.append("%s: clicking %s in the export preview produced no step reading" % (label, RESET_ACTION))
    else:
        if refused.get("status") != "refused" or refused.get("ok") != "0":
            problems.append("%s: clicking %s in the export preview gave status=%r ok=%r (it must be a named"
                            " refusal there)" % (label, RESET_ACTION, refused.get("status"), refused.get("ok")))
        message = refused.get("message") or ""
        if "export" not in message or "real-time" not in message:
            problems.append("%s: the refusal does not name the preview this session is in (%r) and the one where"
                            " this command does anything (%r): %s"
                            % (label, "export", "real-time", fold(message, 400)))
    return problems


class TheMenuFaceTest(unittest.TestCase):
    """菜单那一面：**人点得到同一条命令名**，而且它在导出预览下同样具名拒绝（一张声明表不能按时态变化）。"""

    @classmethod
    def setUpClass(cls):
        ops = ["open-model:" + MODEL, "open-motion:" + MOTION,
               "trigger:mmdm_action_view_preview_real_time",
               "trigger:" + RESET_ACTION,
               "trigger:mmdm_action_view_preview_export",
               "trigger:" + RESET_ACTION]
        cls.proc = run_window_probe(*ops)
        cls.blob = (cls.proc.stdout or "") + (cls.proc.stderr or "")
        cls.actions = probe_actions(cls.proc)
        cls.steps = probe_steps(cls.proc)
        #   op 0/1 = 装载，op 2 = 切到实时，op 3 = 点那一项（真的做事），op 4 = 切回导出，op 5 = 再点一次（具名拒绝）。
        cls.ran = cls.steps.get(3)
        cls.refused = cls.steps.get(5)
        #   这一跑**故意**以一条具名拒绝收尾（导出预览下点那一项），所以探针自己的退出码是 1：这一条判据要的
        #   读数就是那条拒绝本身（每一条 op 的 status 都在下面逐一比）。缺 op / 崩掉 ⇒ 步骤表里少东西 ⇒ 红。
        missing = [index for index in (0, 1, 2, 3, 4, 5) if index not in cls.steps]
        if missing:
            raise AssertionError("the probe run did not produce the op readings %s (rc=%d): %s"
                                 % (missing, cls.proc.returncode, fold(cls.blob)))
        print("[T115] the menu item %s: %s" % (RESET_ACTION, fold(json.dumps(cls.actions.get(RESET_ACTION, {})), 300)))
        print("[T115] clicking it in the real-time preview: status=%s account_delta=%s record_delta=%s message=%s"
              % (None if cls.ran is None else cls.ran.get("status"),
                 None if cls.ran is None else cls.ran.get("account_delta"),
                 None if cls.ran is None else cls.ran.get("record_delta"),
                 fold(None if cls.ran is None else cls.ran.get("message"), 400)))
        print("[T115] clicking it in the export preview: status=%s message=%s"
              % (None if cls.refused is None else cls.refused.get("status"),
                 fold(None if cls.refused is None else cls.refused.get("message"), 300)))

    def test_the_menu_item_carries_the_same_command_and_refuses_outside_the_real_time_preview(self):
        problems = menu_face_problems("the menu item " + RESET_ACTION, self.actions.get(RESET_ACTION),
                                      self.ran, self.refused)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_menu_item_wired_to_another_command_or_a_click_that_did_nothing_turns_that_criterion_red(self):
        control = menu_face_problems("the menu item " + RESET_ACTION, self.actions.get(RESET_ACTION),
                                     self.ran, self.refused)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        elsewhere = dict(self.actions.get(RESET_ACTION) or {})
        elsewhere["command"] = "set_preview"
        problems = menu_face_problems("the menu item " + RESET_ACTION, elsewhere, self.ran, self.refused)
        self.assertTrue(problems, "a menu item wired to another command is still judged as fine")
        self.assertIn(RESET_COMMAND, "\n".join(problems))
        accepted = dict(self.refused or {})
        accepted["status"] = "ok"
        accepted["ok"] = "1"
        problems = menu_face_problems("the menu item " + RESET_ACTION, self.actions.get(RESET_ACTION),
                                      self.ran, accepted)
        self.assertTrue(problems, "a click that was ACCEPTED in the export preview is still judged as fine")
        self.assertIn("export", "\n".join(problems))
        silent = dict(self.ran or {})
        silent["message"] = "reset physics: nothing to say"
        problems = menu_face_problems("the menu item " + RESET_ACTION, self.actions.get(RESET_ACTION),
                                      silent, self.refused)
        self.assertTrue(problems, "a click whose conclusion names no reseed is still judged as fine")
        self.assertIn(RESEEDED_AT, "\n".join(problems))

# ------------------------------------------------------------------ 种子暂态那一族（预滚只属于导出那份）

class TheSeedTransientTest(unittest.TestCase):
    """**预滚两段只属于导出那一份的世界种子**：实时那份没有播种暂态，而且它真的没跑过那两段。

    两条臂各自点名：timeline_dump 那两跑（同一个夹具、同一串请求、只差 --preview）读"这一次建世界带的那两段"
    与世界的步数账；再加一条脚本臂（世界落后游标时的重置）读"重置之后那一帧的字节 = 一个在那一帧被种下的
    实时世界的字节"。
    """

    @classmethod
    def setUpClass(cls):
        cls.rt_dump = timeline_dump_arm(REAL_TIME)
        cls.ex_dump = timeline_dump_arm(EXPORT)
        cls.lag = reset_at_the_cursor_arm()
        cls.seeded_at_start = the_real_time_world_seeded_at_start_arm()
        print("[T115] the seed transient: real-time steps=%s preroll=(%s,%s) evaluations=%s substeps=%s |"
              " export steps=%s preroll=(%s,%s) evaluations=%s substeps=%s"
              % (cls.rt_dump.get(WORLD_STEPS), cls.rt_dump.get(SEED_BLEND), cls.rt_dump.get(SEED_HOLD),
                 cls.rt_dump.get("evaluations"), cls.rt_dump.get("substeps"),
                 cls.ex_dump.get(WORLD_STEPS), cls.ex_dump.get(SEED_BLEND), cls.ex_dump.get(SEED_HOLD),
                 cls.ex_dump.get("evaluations"), cls.ex_dump.get("substeps")))
        print("[T115] the reset at the cursor frame: %s" % fold(cls.lag["log"], 700))
        print("[T115] the reset frame's bytes: reset-at-the-cursor %s | a real-time world seeded on that frame %s"
              " | the world's own frame %s"
              % (cls.lag["reset_sha256"][:16], cls.seeded_at_start["sha256"][:16],
                 cls.lag["world_sha256"][:16]))

    def test_the_pre_roll_belongs_to_the_export_copy_only(self):
        problems = preroll_only_belongs_to_export_problems(self.rt_dump, self.ex_dump)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_real_time_run_that_carried_the_export_transient_turns_that_criterion_red(self):
        control = preroll_only_belongs_to_export_problems(self.rt_dump, self.ex_dump)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        problems = preroll_only_belongs_to_export_problems(self.ex_dump, self.ex_dump)
        self.assertTrue(problems, "a real-time run that ran the export pre-roll is still judged as fine")
        self.assertTrue(problems_named(problems, SEED_BLEND) or problems_named(problems, WORLD_STEPS),
                        "the red does not name the numbers it compared: %r" % (problems,))
        stripped = dict(self.ex_dump)
        stripped[SEED_BLEND] = 0
        stripped[SEED_HOLD] = 0
        stripped[WORLD_STEPS] = stripped["evaluations"] * stripped["substeps"]
        problems = preroll_only_belongs_to_export_problems(stripped, stripped)
        self.assertTrue(problems, "an export run seeded without its transient is still judged as fine")
        self.assertTrue(problems_named(problems, SEED_BLEND),
                        "the red does not name the seed transient: %r" % (problems,))

    def test_the_reset_lands_on_that_frame_bit_for_bit(self):
        problems = reset_lands_on_that_frame_problems("the reset with the world lagging the cursor",
                                                      self.lag["reset_sha256"], self.seeded_at_start["sha256"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_reset_that_landed_on_another_frame_turns_that_criterion_red(self):
        control = reset_lands_on_that_frame_problems("the reset with the world lagging the cursor",
                                                     self.lag["reset_sha256"], self.seeded_at_start["sha256"])
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        problems = reset_lands_on_that_frame_problems("the reset with the world lagging the cursor",
                                                      self.lag["world_sha256"], self.seeded_at_start["sha256"])
        self.assertTrue(problems, "the world's own frame bytes pass as the reset's frame bytes")
        joined = "\n".join(problems)
        self.assertIn(self.lag["world_sha256"][:12], joined)
        self.assertIn(self.seeded_at_start["sha256"][:12], joined)




if __name__ == "__main__":
    unittest.main(verbosity=2)
