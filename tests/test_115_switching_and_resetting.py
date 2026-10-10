#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程（**五次**），所以它在 tests/run_all_collect.py 的 WINDOW_COLD_START_BUDGETS 里
#   有一笔预算：一台**离屏**控制端口窗口（切到导出 / 切回实时 / 切来切去的幂等 / 重置物理 / 它在导出下具名拒绝
#   —— 全部在**同一台**窗口的同一条会话上读，因为这几条判据要的正是"同一份世界被切来切去"），**三次**脚本入口
#   （一次全程导出预览：它是"从会话一开始就在导出预览"那一臂；一次实时预览 + --start 5、一次导出预览 + --start 5：
#   起始帧那条具名提示的正反两臂），加一次**窗口探针**（菜单那一面：那一项挂的是同一条命令名，点了真的做事，
#   不在实时预览下同样具名拒绝 —— 这一面只有探针那条路读得到）。五次是这几件事的最小值：那三条臂各自是一份
#   独立的会话（那条提示与"起点的两臂"都必须从**开场声明**出发），端口那一族必须在同一条会话上，而菜单是
#   另一个面（它走的是窗口的动作表那条路，不是会话命令那条）。
"""切模式与重置物理：切到导出**同步**重建、切回实时接着走、重置物理在当前帧重新播种。

判的是**行为与读数**：控制端口那条按需的只读 op（state）、点名的会话命令（dump_bones 写下来的骨矩阵、
evidence 的编辑摘要与产物 sha256）、以及那两条命令**自己的命令日志那一行**里的具名读数
（world_rebuilt= / rebuild_requests= / rebuild_reason= / replayed= / world_frame= / stepper_steps= /
world_start= / reseeded_at= / start_frame_hint=）。不读源码 —— 只有一条**形状**判据例外（重置物理是
"一条显式请求流过那条缝"，不是第二处"决定世界要不要从头再来"的判断），因为"只有一处"这件事读不出来。

这一票要买的东西（票面七条）：

* **切到导出：同步完成**。切完那一格就是导出、世界也真的站在你站的那一帧上，而那一行日志当下给出读数
  （世界真的被丢掉了、从起始帧连续跑到你这一帧、走了几笔求值）——不静默卡住。
* **切到导出之后，点名读到的证据与"从会话一开始就在导出预览"逐位相同**。这里的点名证据是 `dump_bones`
  写下来的那一份（每骨世界矩阵的 sha256，**帧指纹那一档**），外加 `evidence()` 的编辑摘要与产物
  sha256 两条（它们必须**前后不变** —— 产物与模式无关，那正是那两条读数的意义）。
* **切回实时接着走、切来切去幂等**：切回实时那一行读数说世界没重建、世界帧号没动、一笔求值都没跑；
  切去导出 -> 切回实时 -> 再切去导出，第三次与第一次**逐位相同**。
* **重置物理**：动作的字节与它的摘要一个字节都不变、帧号不变、而世界确实变了（世界被丢掉了：步数账
  当场落回去、那一帧的字节换了）。
* **重置物理不进撤销栈、不改脏；它只在实时预览下出现**（导出预览下具名拒绝、什么都不做）。
* **重置物理是"一条请求重建"流过那一条缝**（形状判据 + 反证）。
* **实时下改起始帧照旧成功，并给一句具名提示**（它此刻不改变你看见的那一份）。

每条判据都是一个纯函数：喂给真读数必须绿，喂给弄坏的读数必须红并点名它比的是哪两样；控制臂先自证真实读数
本来是绿的。夹具是仓库里那对单关节摆（4 根骨、0..40 帧）：这一票判的是"世界怎么被切、怎么被重置"，不是资产。
"""

import hashlib
import json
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
from test_92_control_port import Port           # noqa: E402 —— 既有那个起窗口的 harness

import tmp_root                                 # noqa: E402

TMP = tmp_root.tmp_dir("t115-switching-and-resetting")

#: 这一格的两个取值（期望值来自 gui/preview_modes.h 那一份声明，不是被测代码自己造出来的）。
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
#: 那三条重建判定各自的名字（导出那一侧唯一的一份实现给出来的）。
REASONS = ("frame-rewound", "world-inputs-changed", "same-frame-rerun")

#: 形状那一条读的两处：那条缝的调用点，与重置物理那一段的函数体。
TIMELINE_SOURCE = "src/gui/timeline.cpp"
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
    """这一条脚本印出来的**那一行命令日志**（最后一条命令的）。"""
    lines = [line[len(LOG_PREFIX):] for line in (answer.get("text") or "").splitlines()
             if line.startswith(LOG_PREFIX)]
    return lines[-1] if lines else ""


def cell_line_fields(blob):
    """脚本自己印出来的那一行 CELL 读数（这一跑真的读回来的那一格）。"""
    for line in (blob or "").splitlines():
        if line.startswith(CELL_PREFIX):
            return fields(line[len(CELL_PREFIX):])
    return {}


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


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


def run_port_script(port, code, extra_prints=True):
    body = PORT_SCRIPT_HEAD + code + "\n"
    if extra_prints:
        body += "print(%r + mmdm.session.log()[-1])\n" % LOG_PREFIX
    return port.ask_json({"op": "run_script", "script": body}, read_timeout=900)


#: "从会话一开始就在导出预览"那一臂：两种跑法（先跑哪一类）都要它，所以只建一次（四次冷启预算里的那一次）。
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
        answer = cls.script("mmdm.session.open_model(%r)\nmmdm.session.open_motion(%r)" % (MODEL, MOTION),
                            extra_prints=False)
        if not answer.get("ok"):
            raise AssertionError("the fixture did not load: %s" % fold(json.dumps(answer)))

        def dump(tag):
            path = os.path.join(TMP, tag + ".jsonl")
            return cls.script("mmdm.session.dump_bones(%r)" % path), path

        # ---- 实时：那一串走法（世界带着它自己的历史走），然后读这一帧的字节 ----
        cls.to_real_time = cls.script("mmdm.session.set_preview(%r)" % REAL_TIME)
        for frame in WALK:
            cls.script("mmdm.session.set_frame(%d)\nmmdm.session.appearance()" % frame)
        cls.before_switch = cls.script("mmdm.session.state()").get("state") or {}
        cls.rt_dump, cls.rt_path = dump("real-time")
        cls.rt_evidence = cls.named("mmdm.session.evidence()")
        cls.rt_digest = cls.rt_evidence.get("edit_digest")
        cls.rt_product = cls.rt_evidence.get("product_sha256")

        # ---- 切到导出（同步）：读数 + 那一帧的字节 ----
        cls.to_export = cls.script("mmdm.session.set_preview(%r)" % EXPORT)
        cls.to_export_log = log_line(cls.to_export)
        cls.after_export = cls.to_export.get("state") or {}
        cls.switched_dump, cls.switched_path = dump("switched-once")
        cls.switched_evidence = cls.named("mmdm.session.evidence()")
        cls.switched_digest = cls.switched_evidence.get("edit_digest")
        cls.switched_product = cls.switched_evidence.get("product_sha256")

        # ---- 切回实时：读数（接着走、不重建） ----
        cls.back = cls.script("mmdm.session.set_preview(%r)" % REAL_TIME)
        cls.back_log = log_line(cls.back)
        cls.after_back = cls.back.get("state") or {}

        # ---- 再切到导出：第三次与第一次逐位相同 ----
        cls.to_export_again = cls.script("mmdm.session.set_preview(%r)" % EXPORT)
        cls.to_export_again_log = log_line(cls.to_export_again)
        cls.switched_again_dump, cls.switched_again_path = dump("switched-twice")

        # ---- 切回实时，然后**重置物理** ----
        cls.back_again = cls.script("mmdm.session.set_preview(%r)" % REAL_TIME)
        cls.back_again_log = log_line(cls.back_again)
        cls.before_reset = cls.script("mmdm.session.state()").get("state") or {}
        cls.reset = cls.script("mmdm.session.reset_physics()")
        cls.reset_log = log_line(cls.reset)
        cls.after_reset = cls.reset.get("state") or {}
        cls.reset_dump, cls.reset_path = dump("after-reset")
        cls.reset_evidence = cls.named("mmdm.session.evidence()")
        cls.reset_digest = cls.reset_evidence.get("edit_digest")
        cls.reset_product = cls.reset_evidence.get("product_sha256")
        cls.undo_after_reset = cls.script("mmdm.session.undo()")

        # ---- 导出预览下：同一条命令**具名拒绝** ----
        cls.to_export_for_the_refusal = cls.script("mmdm.session.set_preview(%r)" % EXPORT)
        cls.refusal_state = cls.to_export_for_the_refusal.get("state") or {}
        cls.refused = cls.script("mmdm.session.reset_physics()")
        cls.after_refusal = cls.script("mmdm.session.state()").get("state") or {}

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

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    @classmethod
    def script(cls, code, extra_prints=True):
        return run_port_script(cls.port, code, extra_prints=extra_prints)

    @classmethod
    def named(cls, code):
        """某条会话命令**自己交出来的那份对象**（脚本把它原样印出来，判据读的就是它）。"""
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
                                        "bone dumps (this family's frame fingerprint)")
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
    "state = mmdm.session.state()",
    "print('CELL preview=%s start=%s frame=%s' % (state['preview'], state['start_frame'], state['frame']))",
    "WALK",
    "mmdm.session.dump_bones(os.path.join(out, tag + '.jsonl'))",
    "state = mmdm.session.state()",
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
    walk_code = "".join("mmdm.session.set_frame(%d)\nmmdm.session.appearance()\n" % frame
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
        cls.real_time_named = entry_arm("real-time-start-%d" % NAMED_START, REAL_TIME, NAMED_START, False)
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
    r"action=(?P<action>\S+) command=(?P<command>\S+) log_delta=(?P<log_delta>-?\d+) "
    r"log_lines=(?P<log_lines>\d+) upload=(?P<upload>\S+) viewport=(?P<viewport>\S+) "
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
        if ran.get("status") != "ok" or ran.get("log_delta") != "1":
            problems.append("%s: clicking the menu item in the real-time preview gave status=%r log_delta=%r"
                            " (it has to really run and add exactly one log line): %s"
                            % (label, ran.get("status"), ran.get("log_delta"), fold(ran.get("message"), 400)))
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
        print("[T115] clicking it in the real-time preview: status=%s log_delta=%s message=%s"
              % (None if cls.ran is None else cls.ran.get("status"),
                 None if cls.ran is None else cls.ran.get("log_delta"),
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
