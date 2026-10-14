#!/usr/bin/env python3
"""切模式与重置物理（一台离屏控制端口窗口上的那一族）：切到导出**同步**重建、切回实时接着走、
重置物理在当前帧重新播种。

拆自原来那一份 tests/test_115_switching_and_resetting.py（1501 行）：其余几族各自成模块，
共用的起跑口与臂在 tests/switch_reset_support.py。判的是**行为与读数**：控制端口那条按需的
只读 op（state）、点名的算子（dump_bones 写下来的骨矩阵、evidence 的编辑摘要与产物 sha256）、
以及那两条命令**自己的命令日志那一行**里的具名读数（world_rebuilt= / rebuild_requests= /
rebuild_reason= / replayed= / world_frame= / stepper_steps= / world_start= / reseeded_at= /
start_frame_hint=）。

这一份买的东西：
* 切到导出：同步完成，切完那一格就是导出、世界真的站在你站的那一帧上，而那一行日志当下给出
  读数（世界真的被丢掉了、从起始帧连续跑到你这一帧、走了几笔求值）—— 不静默卡住；
* 切到导出之后，点名读到的证据与「从会话一开始就在导出预览」逐位相同（产物与模式无关）；
* 切回实时接着走、切来切去幂等：第三次与第一次**逐位相同**；
* 重置物理：动作的字节与它的摘要一个字节都不变（摘要那条请求点名去问）、帧号不变、而世界确实
  变了（步数账当场落回去、那一帧的字节换了）；
* 重置物理不进撤销栈、不改脏；它只在实时预览下出现（导出预览下具名拒绝、什么都不做）；
* 重置物理是「一条请求重建」流过那一条缝（**形状**判据 + 反证：读源码的只有这一条）；
* 世界落后游标（只挪了游标、还没点名要过读）时重置落在**游标那一帧**上：不重放中间那些帧。
"""
# WINDOW-MODULE: 本模块起窗口进程（一台离屏控制端口窗口，同一条会话上跑一串切换 / 重置 op），所以它在 tests/run_all_collect.py 的
#   WINDOW_COLD_START_BUDGETS 里有一笔预算；那个数由 worker 真的数出来（数在 subprocess.Popen
#   那条缝上），不是按耗时估的。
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

from switch_reset_support import (CURRENT_STATE,
                               DEEP,
                               EVALUATIONS,
                               EXPORT,
                               HEX64,
                               JUDGMENT_TOKENS,
                               LAG_FRAME,
                               MACHINERY_SOURCE,
                               MODEL,
                               MODE_TOKENS,
                               MOTION,
                               POLICY_HOST,
                               REAL_TIME,
                               REASON,
                               REASONS,
                               REBUILD_CALLS,
                               REBUILT,
                               REPLAYED,
                               REQUESTS,
                               RESEEDED_AT,
                               RESET_HOST,
                               ROOT,
                               START_FRAME,
                               STEPPER_STEPS,
                               TIMELINE_SOURCE,
                               TMP,
                               WALK,
                               WORLD_FRAME,
                               WORLD_START,
                               bit_for_bit_problems,
                               fields,
                               fold,
                               log_line,
                               number_of,
                               problems_named,
                               run_port_script,
                               sha256_file,
                               step_pair,
                               the_from_the_start_arm)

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



def must_differ_problems(label, left, right, what, why):
    """两份点名读到的字节必须**不同**（否则那条判据是在空转）。空 = 一致。"""
    if not left or not right:
        return ["%s: one of the two %s readings is empty (%r / %r): nothing was compared"
                % (label, what, str(left)[:16], str(right)[:16])]
    if left == right:
        return ["%s: the two %s readings are the same (%s): %s" % (label, what, str(left)[:16], why)]
    return []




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



if __name__ == "__main__":
    unittest.main(verbosity=2)
