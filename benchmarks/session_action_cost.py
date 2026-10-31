#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""两条只许**跑内差分**的计时判据：段比与量级一致。

搬进来的是 `tests/test_107_nothing_replays_unless_someone_names_it.py` 的**段比**与
`tests/test_102_command_phases.py` 的**量级一致**（计时那一族从 `test` 分出去，判据只许
同一次跑内的两臂之差，绝对读数只记不判）。**常量与阈值原样搬**：帧号、走法、比例阈值、余量一个字
没动。两条判据各自的**控制臂与反证臂一起搬**：控制臂 = 这一跑真量到的两个数；反证臂 = 把同一份读数
喂成"弄坏的那一份"（追赶付了整段 / 累计没了），它必须红并点名那两个数。两条臂都在这里判、都进读数行。

它们**调用计数**那一半（挪游标不重放、点名才追赶、越界具名拒绝、九个相位按名字读得到、累计只增不减）
留在 `test` 那两个模块里：那一半读的是相位调用数与状态格，与墙钟无关，红了要归因的是产品，不是机器。

**这两条各量产品的哪一格**（读数行里点得出来）：

* `segment_ratio_of_the_catch_up`：那条点名请求（`appearance`）**自己那一次往返**（调用方这一侧量的：
  新形状的答案里没有"这条请求跑了多久"那一格）。同一个目标帧（900）两笔账 —— 从起始帧走过去那一笔，与
  只补 800→900 那一段那一笔 —— 的比就是这一条；那两笔各自的求值重放**调用数**与世界的帧号一并记下。
* `command_phase_magnitude`：一条会话上的动作自己那一次往返，与 phases 算子那块读数在同一个
  括号里的**差之和**（九个相位各自的 `ms` 与 `calls` 逐个进读数行 —— 哪一个相位是这一条量到的东西，
  在读数行里看得见）。

harness 不新造：起窗口 / 发一条请求是 `tests/control_port_support.py` 的 `Port` 与 `run_code`，真资产由
`tests/ground_truth.py` 定位（缺 ⇒ 红，不 skip），临时根仍是 `tests/tmp_root.py` 那一个。

反证那一枪走环境变量（`$MMDM_BENCH_READING_FAULT` = 待测项名）：它把一个**弄坏的数**喂给控制臂，
于是这一跑红并点名那两个数。它改的是这一跑量出来的读数、**不是产品** —— 所以它证明的是"这两条判据
真的在判那两个数"，而不是"产品坏了"。
"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, ROOT, os.path.join(ROOT, "tests"), os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import ground_truth                                   # noqa: E402 —— 真资产的定位与红契约
from control_port_support import (                    # noqa: E402 —— 起窗口 / 发一条请求：只有一份实现
    Port,
    ask_the_wire,
    run_code,
)
from test_13_gui_shell import gui_environment         # noqa: E402 —— 窗口二进制在哪：只有一份实现
from door import door_codes                           # noqa: E402 —— 开场那两次调用只有一份实现
from registry import bench_item                       # noqa: E402 —— 待测项的声明：只有一份实现

#: 这一票量的两条都在**导出预览**上：世界从起始帧连续跑到你那一帧（实时预览是另一个起点）。
#: 窗口那边没有真显示 ⇒ 会话开起来就是它；但读数不靠缺省：每条读数都把自己那一格记下来。
PREVIEW_EXPORT = "export"
#: 会话状态里"世界真的停在哪一帧"那一格（与游标那格分开报）。
WORLD_CELL = "world_frame"
#: 相位读数里那两格（分相累计）。
CALLS_KEY = "calls"
MS_KEY = "ms"
#: 那九个相位的稳定名（产品那边同一组名字；判据按名字取值，不按位置）。
PHASE_NAMES = ("edit_digest", "motion_encode", "viewport_assembly", "evaluation_replay",
               "state_and_log", "outline_and_live_range", "real_time_world_advance",
               "viewport_beat_hand_over", "viewport_beat_upload_and_draw")

# ---- 从 tests/test_107_nothing_replays_unless_someone_names_it.py 搬过来的（原样）----

#: 那一串"挪游标/点名"的走法：先站到 5 点名一次（世界从起始帧走到 5），然后
#: 900（从这里起世界第一次走到它）/ 100（往回 ⇒ 重建）/ 900（只补 100→900 那一段）/
#: 200（往回 ⇒ 重建）/ 800（只补 200→800）/ 900（只补 800→900：同一目标帧的第二笔账）。
CURSOR_WALK = (5, 900, 100, 900, 200, 800, 900)
#: 那两笔"同一个目标帧（900）"的账：第一次从起始帧起、最后一次只补最后一段。
FAR_FRAME = 900
NEAR_FRAME = 800
#: 追赶那一笔的闸：只补自己那一段 ⇒ 最后那一笔远小于第一次那一笔（同一次真跑里的两个数）。
SEGMENT_RATIO = 3.0
#: 点名要外观的那条算子，与它答案里那四格（读数只需要它自己的 duration_ms）。
APPEARANCE_COMMAND = "appearance"
#: 记账的那一相（求值重放）：两笔账各自跑了几次。
REPLAY_PHASE = "evaluation_replay"

# ---- 从 tests/test_102_command_phases.py 搬过来的（原样）----

#: 那个括号里那**一条**请求：先挪游标到 500，再点名要那一帧要画的那批字节。括号里带上那条点名的读
#: 是必须的 —— 挪游标那条路按规格什么都不算，世界只在有人点名要一个需要它的读数时才走过去，所以
#: "这个括号的耗时花在哪一相上"只有把点名那一步包进来才量得到；到第 500 帧时，这个括号的耗时真的是
#: 相里那一步（连续重放到这一帧 + 装配）。
READ_COMMAND = "mmdm.invoke_operator('set_frame', frame=500)['data']\nmmdm.invoke_operator('appearance')['data']"
#: 那个括号把游标与世界都带到这一帧上（READ_COMMAND 里那个 500）：读数要看得出来量的就是这一笔。
MAGNITUDE_FRAME = 500
#: 计时是毫秒，而 Python 那一层的固定开销也在毫秒量级 ⇒ 太短的命令没有分辨力，先点名它。
SHORTEST_USEFUL_DURATION_MS = 5
#: 「同量级」那条闸：相位和与 duration_ms 各自不许跑到对方的五分之一以下 / 五倍以上（再加上一个
#: 固定余量，好让 Python / JSON 那一层不计入相位的固定开销不被读成缺陷）。
MAGNITUDE_FACTOR = 5.0
MAGNITUDE_SLACK_MS = 50.0

#: 两条待测项逐字发出去的那一行请求（声明里那一格 command 与它逐字相同；runner 的身份检查
#: —— 跑的那一行与声明里那一行对不上 ⇒ 那条读数标 invalid —— 就是这两份文本不许漂的那道闸）。
#: 那一段代码跑完把会话状态放进 result：这条读数的身份那几格从同一封答案里取。
SEGMENT_CODE = "import mmdm\nresult = mmdm.invoke_operator('appearance')['data']"
MAGNITUDE_CODE = ("import mmdm\n"
                  "mmdm.invoke_operator('set_frame', frame=500)['data']\n"
                  "result = mmdm.invoke_operator('appearance')['data']")
SEGMENT_COMMAND = ('{"type": "run_script", "code": "import mmdm\\n'
                   'result = mmdm.invoke_operator(\'appearance\')[\'data\']"}')
MAGNITUDE_COMMAND = ('{"type": "run_script", "code": "import mmdm\\nmmdm.invoke_operator(\'set_frame\', frame=500)[\'data\']\\n'
                     'result = mmdm.invoke_operator(\'appearance\')[\'data\']"}')

#: 反证那一枪：把一个**弄坏的读数**喂给控制臂（判据必须红并点名那两个数）。取值 = 待测项名。
#: 它改的是这一跑量出来的读数、不是产品，所以它证明的是"判据真的在判那两个数"。
FAULT_ENV = "MMDM_BENCH_READING_FAULT"
SEGMENT_ITEM = "segment_ratio_of_the_catch_up"
MAGNITUDE_ITEM = "command_phase_magnitude"


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def ask(port, code):
    """跑一条会话脚本（分相累计那条按需读数也走它）—— 与那两个模块同一形状。"""
    return run_code(port.port, "import mmdm\n" + code)


def send(port, command):
    """把一条**声明过的**逐字命令行原样发出去。-> (那一封答案, 调用方这一侧的往返毫秒)。

    新形状的答案里没有"这条请求跑了多久"那一格：这一段由调用方自己量，量的是同一次往返。
    """
    began = time.perf_counter()
    answer = ask_the_wire(port.port, json.loads(command))
    return answer, (time.perf_counter() - began) * 1000.0


def phase_of(answer):
    """一条答案里的会话状态（这一次调用落在哪一帧、世界在哪一帧、哪一份预览）。"""
    block = answer.get("result")
    return block if isinstance(block, dict) else {}


def phase_block(port):
    block = run_code(port.port, "import mmdm\nresult = mmdm.execute_operator('phases')['data']").get("result")
    return block if isinstance(block, dict) else {}


def delta_of(before, after):
    """两次累计读数之差：按**名字**减，不假设顺序，也不假设一共几个名字。"""
    delta = {}
    for name in sorted(set(before) | set(after)):
        was = before.get(name) if isinstance(before.get(name), dict) else {}
        now = after.get(name) if isinstance(after.get(name), dict) else {}
        delta[name] = {
            CALLS_KEY: int(now.get(CALLS_KEY) or 0) - int(was.get(CALLS_KEY) or 0),
            MS_KEY: round(float(now.get(MS_KEY) or 0.0) - float(was.get(MS_KEY) or 0.0), 6),
        }
    return delta


def phase_sum_ms(delta):
    """那九个相位在这个括号里的毫秒和（不认识的名字不算进来，它们由名字那一半单独判）。"""
    return round(sum(float((delta.get(name) or {}).get(MS_KEY) or 0.0) for name in PHASE_NAMES), 6)


def replay_of(delta):
    """一个括号里那一相跑了几次；不是一个计数就交回 None（缺格与不是计数分开判）。"""
    if not isinstance(delta, dict) or not isinstance(delta.get(REPLAY_PHASE), dict):
        return None
    calls = delta[REPLAY_PHASE].get(CALLS_KEY)
    return calls if isinstance(calls, int) and not isinstance(calls, bool) else None


def segment_problems(label, first, last, ratio):
    """同一个目标帧的两笔账：最后一次只补它自己那一段 ⇒ 远小于第一次（从起始帧起那一笔）。"""
    if not isinstance(first, (int, float)) or not isinstance(last, (int, float)):
        return ["%s: this run reported no milliseconds for the two visits (%r / %r)"
                % (label, first, last)]
    if first <= 0:
        return ["%s: the first visit reported %r ms; with no cost at all nothing can be compared"
                % (label, first)]
    if last * ratio > first:
        return ["%s: the visit that only had to catch up over the last segment cost %r ms while the"
                " first visit (from the start frame) cost %r ms: a catch-up is supposed to pay only"
                " the segment it walks, not the whole range again (ratio %r > %r)"
                % (label, last, first, round(last / first, 3), ratio)]
    return []


def magnitude_problems(label, duration_ms, total_ms):
    """一个括号：相位和与那条命令的 duration_ms **同量级**（成对的下界与上界）。

    它只用两个数（产品的 duration_ms 与两次读数之差），所以把这一份读数换成"累计没了"的那一份
    （全零），这一条就红 —— 反证臂就是这么做的，不必去改产品。
    """
    if not isinstance(duration_ms, int) or isinstance(duration_ms, bool):
        return ["%s: this answer carries no duration_ms to compare against (%r)" % (label, duration_ms)]
    if duration_ms < SHORTEST_USEFUL_DURATION_MS:
        return ["%s: the command inside this bracket took %d ms, under the %d ms at which these two"
                " readings have any resolving power left (the fixed cost of the Python layer is of the"
                " same order, so the comparison would spin on nothing)"
                % (label, duration_ms, SHORTEST_USEFUL_DURATION_MS)]
    problems = []
    lower = duration_ms / MAGNITUDE_FACTOR
    upper = duration_ms * MAGNITUDE_FACTOR + MAGNITUDE_SLACK_MS
    if total_ms < lower:
        problems.append("%s: the phases account for %.3f ms of a command whose own duration_ms is %d"
                        " (under a fifth of it: either the accumulation is not there any more, or the"
                        " command's time is spent somewhere no phase counts)"
                        % (label, total_ms, duration_ms))
    if total_ms > upper:
        problems.append("%s: the phases account for %.3f ms of a command whose own duration_ms is %d"
                        " (over five times it: a phase is counting work this command did not do, or"
                        " counting the same work twice)"
                        % (label, total_ms, duration_ms))
    return problems


def open_the_session(port):
    """一台真窗口上一个装载好的会话：真资产（miku / lamb）+ 一根选中的骨 —— 与那两个模块同一形状。"""
    model = ground_truth.require_miku()
    motion = ground_truth.require_lamb()
    for label, code in door_codes(model, motion):
        answer = ask(port, code)
        if answer.get("status") != "ok":
            raise AssertionError("%s did not run: %s" % (label, fold(json.dumps(answer))))
    ask(port, "mmdm.invoke_operator('select_bone', index=0)['data']")
    return model, motion


def opened_port(label):
    """起一台真窗口；一个端口都没开就是这一条的结论（点名它，不拿空端口继续跑）。"""
    port = Port(label=label)
    if port.port is None:
        port.close()
        raise AssertionError("the window opened no control port at all: %s" % fold(" | ".join(port.lines[-6:])))
    return port


def catch_up_premises(label, visit, wanted_world_before):
    """这一条读数自己的前提：真在导出预览上、世界真的从那一帧起跑、那一笔真的跑了世界。"""
    problems = []
    state = visit.get("state") or {}
    if state.get("preview") != PREVIEW_EXPORT:
        problems.append("%s: this reading is about the %s preview while the session reported %r"
                        % (label, PREVIEW_EXPORT, state.get("preview")))
    if visit.get("world_before") != wanted_world_before:
        problems.append("%s: the world stood on frame %r when this read was named, not on %r (a ratio"
                        " between two starting frames that are not the ones this walk fixes measures"
                        " another segment)" % (label, visit.get("world_before"), wanted_world_before))
    replay = visit.get("replay")
    if not isinstance(replay, int) or replay <= 0:
        problems.append("%s: naming it left %s at %r: this visit did not run the world, so the two"
                        " numbers this criterion compares would not be two catch-ups"
                        % (label, REPLAY_PHASE, replay))
    return problems


def named_red(label, problems, numbers):
    """反证臂的那条红线：喂一份弄坏的读数必须红、必须点名这个括号、必须把判的那两个数说出来。"""
    text = "\n".join(problems)
    trouble = []
    if not problems:
        trouble.append("fed a reading that is wrong in the one way this criterion is about, it stayed"
                       " green: the criterion spins on nothing")
    else:
        if label not in text:
            trouble.append("when it went red it did not name the bracket it judged (%r): %s"
                           % (label, text))
        for number in numbers:
            if str(number) not in text:
                trouble.append("when it went red it did not name %r as one of the two numbers it"
                               " judged: %s" % (number, text))
    return trouble


def segment_ratio_of_the_catch_up():
    """同一个目标帧的两笔账：从起始帧走过去那一笔 vs 只补 800→900 那一段那一笔。"""
    fault = os.environ.get(FAULT_ENV) == SEGMENT_ITEM
    #   声明里那一行（runner 拿它当身份）与判据里那条命令**必须是同一条**：漂了就是这一条读数在量
    #   别的东西，当场说清，不静默。
    spelled = json.loads(SEGMENT_COMMAND)["code"]
    #   同一条命令，按**今天那条面**拼出来（一次算子调用：名字 + 那一格数据；那格数据里就带着会话状态）。
    wanted = "import mmdm\nresult = mmdm.invoke_operator('%s')['data']" % APPEARANCE_COMMAND
    if spelled != wanted:
        raise AssertionError("the command line this item declares is not the named read this criterion"
                             " documents: %r vs %r" % (spelled, wanted))
    port = opened_port("bench-segment-ratio")
    try:
        open_the_session(port)
        visits = []
        for target in CURSOR_WALK:
            cursor = ask(port, "result = mmdm.invoke_operator('set_frame', frame=%d)['data']" % target)
            if cursor.get("status") != "ok":
                raise AssertionError("the cursor did not move to frame %d: %s"
                                     % (target, fold(json.dumps(cursor))))
            before = phase_block(port)
            answer, duration_ms = send(port, SEGMENT_COMMAND)
            after = phase_block(port)
            if answer.get("status") != "ok":
                raise AssertionError("the named read at frame %d did not run: %s"
                                     % (target, fold(json.dumps(answer))))
            state = phase_of(answer)
            visit = {"target": target, "world_before": phase_of(cursor).get(WORLD_CELL),
                     "duration_ms": round(duration_ms, 3), "state": state,
                     "replay": replay_of(delta_of(before, after))}
            visits.append(visit)
            print("[BENCH] the read at frame %-5s while the world stood on %-5s cost %-7s ms"
                  " (%s ran %s time(s), cursor answered on frame %s)"
                  % (target, visit["world_before"], visit["duration_ms"], REPLAY_PHASE,
                     visit["replay"], state.get("frame")))
    finally:
        port.close()

    first, last = visits[1], visits[6]
    label = "the second visit to frame %d (caught up from frame %d)" % (FAR_FRAME, NEAR_FRAME)
    problems = (catch_up_premises("the first visit to frame %d" % FAR_FRAME, first, CURSOR_WALK[0])
                + catch_up_premises(label, last, NEAR_FRAME))
    if problems:
        raise AssertionError("this reading's own premise is not met: %s" % "\n".join(problems))

    measured = first["duration_ms"] if fault else last["duration_ms"]
    if fault:
        print("[BENCH] the counter-proof shot is loaded: the catch-up is fed as if it had paid the"
              " whole range (%s ms)" % measured)
    problems = segment_problems(label, first["duration_ms"], measured, SEGMENT_RATIO)
    if problems:
        raise AssertionError("the criterion is red: %s" % "\n".join(problems))
    control = ("pass (the catch-up over the last segment cost %s ms against the first visit's %s ms:"
               " %.3f of it, at or under the %sx this criterion allows)"
               % (measured, first["duration_ms"], measured / float(first["duration_ms"]), SEGMENT_RATIO))

    #   反证臂：同一条判据函数，喂给它"追赶付了整段"的那一份（第二次那一笔 = 第一次那一笔）。
    doctored = first["duration_ms"]
    counter = segment_problems(label, first["duration_ms"], doctored, SEGMENT_RATIO)
    trouble = named_red(label, counter, (doctored, first["duration_ms"]))
    if trouble:
        raise AssertionError("the counter-proof arm of this criterion is broken: %s" % "\n".join(trouble))
    print("[BENCH] control arm: %s" % control)
    print("[BENCH] counter-proof arm: red as it must be -- %s" % fold("\n".join(counter)))

    return {"command": SEGMENT_COMMAND,
            "guest_exe": os.path.abspath(gui_environment().exe),
            "preview": (last["state"] or {}).get("preview"),
            "world_frame": (last["state"] or {}).get(WORLD_CELL),
            "start_frame": (last["state"] or {}).get("start_frame"),
            "readings": {
                "duration_ms": measured,
                "first_visit_ms": first["duration_ms"],
                "second_visit_ms": last["duration_ms"],
                "segment_ratio": round(measured / float(first["duration_ms"]), 3),
                "segment_ratio_limit": SEGMENT_RATIO,
                "first_visit_from_frame": first["world_before"],
                "second_visit_from_frame": last["world_before"],
                "target_frame": FAR_FRAME,
                "first_visit_replay_calls": first["replay"],
                "second_visit_replay_calls": last["replay"],
                "control_arm": control,
                "counter_proof_arm": "red as it must be -- " + fold("\n".join(counter), 400),
            }}


def command_phase_magnitude():
    """一条会话上的动作自己的 duration_ms 与那九个相位在同一个括号里的差之和。"""
    fault = os.environ.get(FAULT_ENV) == MAGNITUDE_ITEM
    #   同一条红线：声明里那一行、发出去的那一行、判据里那个括号，是同一件事。
    spelled = json.loads(MAGNITUDE_COMMAND)["code"]
    wanted = ("import mmdm\nmmdm.invoke_operator('set_frame', frame=500)['data']\n"
              "result = mmdm.invoke_operator('appearance')['data']")
    if spelled != wanted:
        raise AssertionError("the command line this item declares is not the bracket this criterion"
                             " documents: %r vs %r" % (spelled, wanted))
    port = opened_port("bench-phase-magnitude")
    try:
        open_the_session(port)
        before = phase_block(port)
        answer, duration_ms = send(port, MAGNITUDE_COMMAND)
        after = phase_block(port)
        if answer.get("status") != "ok":
            raise AssertionError("the read bracket did not run: %s" % fold(json.dumps(answer)))
        delta = delta_of(before, after)
        total = phase_sum_ms(delta)
        duration = int(round(duration_ms))
        state = phase_of(answer)
        print("[BENCH] the bracket %r: duration_ms=%r sum_ms=%.3f (sum over duration = %.3f)"
              % (READ_COMMAND, duration, total, total / float(duration or 1)))
        for name in PHASE_NAMES:
            print("[BENCH]   phase %-26s calls=%-4s ms=%s"
                  % (name, (delta.get(name) or {}).get(CALLS_KEY), (delta.get(name) or {}).get(MS_KEY)))
    finally:
        port.close()

    #   这一条读数自己的前提：真在导出预览上、世界真的走你站的那一帧上（那一笔的耗时才是连着重放 +
    #   装配那一笔），九格相位读数一格不少（少一格 = 相位和量的是别的东西）。
    label = "the read bracket (%s)" % READ_COMMAND.replace("\n", " + ")
    problems = []
    if state.get("preview") != PREVIEW_EXPORT:
        problems.append("%s: this reading is about the %s preview while the session reported %r"
                        % (label, PREVIEW_EXPORT, state.get("preview")))
    if state.get("frame") != MAGNITUDE_FRAME or state.get(WORLD_CELL) != MAGNITUDE_FRAME:
        problems.append("%s: the cursor stands on frame %r and the world on frame %r, not on the %d"
                        " this bracket moves them to"
                        % (label, state.get("frame"), state.get(WORLD_CELL), MAGNITUDE_FRAME))
    missing = sorted(set(PHASE_NAMES) - (set(before) & set(after)))
    if missing:
        problems.append("%s: the phase block carries no reading for %s (the sum this criterion divides"
                        " by duration_ms is over these eight names): %s"
                        % (label, ", ".join(missing), sorted(set(before) & set(after))))
    if problems:
        raise AssertionError("this reading's own premise is not met: %s" % "\n".join(problems))

    measured = 0.0 if fault else total
    if fault:
        print("[BENCH] the counter-proof shot is loaded: the accumulation is fed as if it had vanished"
              " (0.000 ms)")
    problems = magnitude_problems(label, duration, measured)
    if problems:
        raise AssertionError("the criterion is red: %s" % "\n".join(problems))
    control = ("pass (the phases account for %.3f ms of a command whose own duration_ms is %r: %.3f of"
               " it, between 1/%s and %sx + %s ms)"
               % (measured, duration, measured / float(duration or 1), MAGNITUDE_FACTOR,
                  MAGNITUDE_FACTOR, MAGNITUDE_SLACK_MS))

    #   反证臂：同一条判据函数，喂给它"累计没了"的那一份（九相全零、duration_ms 原样）。
    counter = magnitude_problems(label, duration, 0.0)
    trouble = named_red(label, counter, (duration,))
    if trouble:
        raise AssertionError("the counter-proof arm of this criterion is broken: %s" % "\n".join(trouble))
    print("[BENCH] control arm: %s" % control)
    print("[BENCH] counter-proof arm: red as it must be -- %s" % fold("\n".join(counter)))

    readings = {"duration_ms": duration, "phase_sum_ms": total,
                "phase_sum_over_duration": round(total / float(duration or 1), 3),
                "control_arm": control,
                "counter_proof_arm": "red as it must be -- " + fold("\n".join(counter), 400)}
    for name in PHASE_NAMES:
        readings["phase.%s.ms" % name] = (delta.get(name) or {}).get(MS_KEY)
        readings["phase.%s.calls" % name] = (delta.get(name) or {}).get(CALLS_KEY)
    return {"command": MAGNITUDE_COMMAND,
            "guest_exe": os.path.abspath(gui_environment().exe),
            "preview": state.get("preview"),
            "world_frame": state.get(WORLD_CELL),
            "start_frame": state.get("start_frame"),
            "readings": readings}


#   声明放在**最后**：`bench_item` 的第 4 个位置参数是**对象引用**（不是字符串名册），所以那两个函数
#   必须已经存在。标记与声明两半都有，收集（父进程）一次都不 import 这个模块。
# BENCH-ITEM: segment_ratio_of_the_catch_up -- the duration_ms of the named read that catches the world up from frame 800 to frame 900, against the first visit to frame 900 (from the start frame), both in this one run
# BENCH-ITEM: command_phase_magnitude -- one session action's own duration_ms against the sum of the nine phase readings (op=phases) that bracket it, both in this one run
BENCH_ITEMS = (
    bench_item("segment_ratio_of_the_catch_up",
               "the same target frame visited twice in one run: the duration_ms of the named read"
               " that only had to catch up over 800..900, against its first visit (from the start"
               " frame) — the world pays only the segment it walks",
               '{"type": "run_script", "code": "import mmdm\\n'
               'result = mmdm.invoke_operator(\'appearance\')[\'data\']"}',
               segment_ratio_of_the_catch_up),
    bench_item("command_phase_magnitude",
               "one session action's own duration_ms (the control port's account of what the caller"
               " waited for) against the nine phase readings of op=phases over the same bracket"
               " (sum of their ms)",
               '{"type": "run_script", "code": "import mmdm\\nmmdm.invoke_operator(\'set_frame\', frame=500)[\'data\']'
               '\\nresult = mmdm.invoke_operator(\'appearance\')[\'data\']"}',
               command_phase_magnitude),
)

