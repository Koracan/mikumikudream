#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一条只许**跑内差分**的计时判据：量级一致。

搬进来的是 `tests/test_102_command_phases.py` 的**量级一致**（计时那一族从 `test` 分出去，判据只许
同一次跑内的两臂之差，绝对读数只记不判）。**常量与阈值原样搬**：帧号、因子、余量一个字没动。判据的
**控制臂与反证臂一起搬**：控制臂 = 这一跑真量到的两个数；反证臂 = 把同一份读数喂成"累计没了"的那一份
（九相全零），它必须红并点名那两个数。两条臂都在这里判、都进读数行。

它**调用计数**那一半（挪游标不重放、点名才追赶、越界具名拒绝、九个相位按名字读得到、累计只增不减）
留在 `test` 那个模块里：那一半读的是相位调用数与状态格，与墙钟无关，红了要归因的是产品，不是机器。

**它量产品的哪一格**（读数行里点得出来）：一条会话上的动作自己那一次往返（调用方这一侧量的），与
phases 算子那块读数在同一个括号里的**差之和**（九个相位各自的 `ms` 与 `calls` 逐个进读数行 ——
哪一个相位是这一条量到的东西，在读数行里看得见）。

harness 不新造：起窗口 / 发一条请求是 `tests/control_port_support.py` 的 `Port` 与 `run_code`，真资产由
`tests/ground_truth.py` 定位（缺 ⇒ 红，不 skip），临时根仍是 `tests/tmp_root.py` 那一个。

反证那一枪走环境变量（`$MMDM_BENCH_READING_FAULT` = 待测项名）：它把一个**弄坏的数**喂给控制臂，
于是这一跑红并点名那两个数。它改的是这一跑量出来的读数、**不是产品** —— 所以它证明的是"这条判据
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
from gui_shell_support import gui_environment          # noqa: E402 —— 窗口二进制在哪：只有一份实现
from door import door_codes                           # noqa: E402 —— 开场那两次调用只有一份实现
from registry import bench_item                       # noqa: E402 —— 待测项的声明：只有一份实现

#: 这一条量的是**导出预览**：世界从起始帧连续跑到你那一帧（实时预览是另一个起点）。
#: 窗口那边没有真显示 ⇒ 会话开起来就是它；但读数不靠缺省：这条读数把自己那一格记下来。
PREVIEW_EXPORT = "export"
#: 世界真的走过没有，那一问今天只有诊断读数答得起（位置不是任何读者说得出的格）。
WORLD_READING = "world_diagnostics"
#: 相位读数里那两格（分相累计）。
CALLS_KEY = "calls"
MS_KEY = "ms"
#: 那些相位的稳定名（产品那边同一组名字；判据按名字取值，不按位置）。
PHASE_NAMES = ("edit_digest", "motion_encode", "viewport_assembly", "evaluation_replay",
               "state", "outline_and_live_range", "real_time_world_advance",
               "viewport_beat_hand_over", "viewport_beat_upload", "viewport_beat_draw")

# ---- 从 tests/test_102_command_phases.py 搬过来的（原样）----

#: 那个括号里那**一条**请求：先挪游标到 500，再点名要那一帧要画的那批字节。括号里带上那条点名的读
#: 是必须的 —— 挪游标那条路按规格什么都不算，世界只在有人点名要一个需要它的读数时才走过去，所以
#: "这个括号的耗时花在哪一相上"只有把点名那一步包进来才量得到；到第 500 帧时，这个括号的耗时真的是
#: 相里那一步（连续重放到这一帧 + 装配）。
READ_COMMAND = "mmdm.invoke_operator('set_frame', frame=500)\nmmdm.invoke_operator('appearance')['data']"
#: 那个括号把游标与世界都带到这一帧上（READ_COMMAND 里那个 500）：读数要看得出来量的就是这一笔。
MAGNITUDE_FRAME = 500
#: 计时是毫秒，而 Python 那一层的固定开销也在毫秒量级 ⇒ 太短的命令没有分辨力，先点名它。
SHORTEST_USEFUL_DURATION_MS = 5
#: 「同量级」那条闸：相位和与 duration_ms 各自不许跑到对方的五分之一以下 / 五倍以上（再加上一个
#: 固定余量，好让 Python / JSON 那一层不计入相位的固定开销不被读成缺陷）。
MAGNITUDE_FACTOR = 5.0
MAGNITUDE_SLACK_MS = 50.0

#: 这条待测项逐字发出去的那一行请求（声明里那一格 command 与它逐字相同；runner 的身份检查
#: —— 跑的那一行与声明里那一行对不上 ⇒ 这条读数标 invalid —— 就是这两份文本不许漂的那道闸）。
#: 那一段代码跑完把会话状态放进 result：这条读数的身份那几格从同一封答案里取。
MAGNITUDE_COMMAND = ('{"type": "run_script", "code": "import mmdm\\nmmdm.invoke_operator(\'set_frame\', frame=500)\\n'
                     'result = mmdm.invoke_operator(\'appearance\')[\'data\']"}')

#: 反证那一枪：把一个**弄坏的读数**喂给控制臂（判据必须红并点名那两个数）。取值 = 待测项名。
#: 它改的是这一跑量出来的读数、不是产品，所以它证明的是"这条判据真的在判那两个数"。
FAULT_ENV = "MMDM_BENCH_READING_FAULT"
MAGNITUDE_ITEM = "command_phase_magnitude"


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def ask(port, code):
    """跑一条会话脚本（分相累计那条按需读数也走它）—— 与那个模块同一形状。"""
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
    block = run_code(port.port, "import mmdm\nresult = mmdm.invoke_operator('phases')['data']").get("result")
    return block if isinstance(block, dict) else {}


def world_block(port):
    """世界自己的那本诊断账。位置本身不是任何读者说得出的格，这一条答的是"它真的走过没有"。"""
    block = run_code(port.port,
                     "import mmdm\nresult = mmdm.invoke_operator('world_diagnostics')['data']").get("result")
    return block if isinstance(block, dict) else {}


def state_block(port):
    """会话自己的状态读数：这一次落在哪一帧、哪一份预览、世界从哪一帧起。"""
    block = run_code(port.port, "import mmdm\nresult = mmdm.invoke_operator('state')['data']").get("result")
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
    """一台真窗口上一个装载好的会话：真资产（miku / lamb）+ 一根选中的骨 —— 与那个模块同一形状。"""
    model = ground_truth.require_miku()
    motion = ground_truth.require_lamb()
    for label, code in door_codes(model, motion):
        answer = ask(port, code)
        if answer.get("status") != "ok":
            raise AssertionError("%s did not run: %s" % (label, fold(json.dumps(answer))))
    ask(port, "mmdm.invoke_operator('select_bone', index=0)")
    return model, motion


def opened_port(label):
    """起一台真窗口；一个端口都没开就是这一条的结论（点名它，不拿空端口继续跑）。"""
    port = Port(label=label)
    if port.port is None:
        port.close()
        raise AssertionError("the window opened no control port at all: %s" % fold(" | ".join(port.lines[-6:])))
    return port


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


def command_phase_magnitude():
    """一条会话上的动作自己的 duration_ms 与那九个相位在同一个括号里的差之和。"""
    fault = os.environ.get(FAULT_ENV) == MAGNITUDE_ITEM
    #   同一条红线：声明里那一行、发出去的那一行、判据里那个括号，是同一件事。
    spelled = json.loads(MAGNITUDE_COMMAND)["code"]
    wanted = ("import mmdm\nmmdm.invoke_operator('set_frame', frame=500)\n"
              "result = mmdm.invoke_operator('appearance')['data']")
    if spelled != wanted:
        raise AssertionError("the command line this item declares is not the bracket this criterion"
                             " documents: %r vs %r" % (spelled, wanted))
    port = opened_port("bench-phase-magnitude")
    try:
        open_the_session(port)
        before = phase_block(port)
        world_before = world_block(port)
        answer, duration_ms = send(port, MAGNITUDE_COMMAND)
        after = phase_block(port)
        world_after = world_block(port)
        #   括号量完了才读这一格：它答的是"那个括号里的 set_frame 真的把世界走过一遍没有"。
        world = world_block(port)
        if answer.get("status") != "ok":
            raise AssertionError("the read bracket did not run: %s" % fold(json.dumps(answer)))
        delta = delta_of(before, after)
        total = phase_sum_ms(delta)
        duration = int(round(duration_ms))
        state = state_block(port)
        world_steps = int(world_after.get("steps") or 0) - int(world_before.get("steps") or 0)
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
    if state.get("frame") != MAGNITUDE_FRAME:
        problems.append("%s: the cursor stands on frame %r, not on the %d this bracket moves it to"
                        % (label, state.get("frame"), MAGNITUDE_FRAME))
    if world_steps <= 0:
        problems.append("%s: the world took %d step(s) across this bracket (%s reads %r before and %r"
                        " after): a frame the cache answers is not the replay + assembly this bracket is"
                        " supposed to pay for"
                        % (label, world_steps, WORLD_READING, world_before, world_after))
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
                "world_steps": world_steps,
                "phase_sum_over_duration": round(total / float(duration or 1), 3),
                "control_arm": control,
                "counter_proof_arm": "red as it must be -- " + fold("\n".join(counter), 400)}
    for name in PHASE_NAMES:
        readings["phase.%s.ms" % name] = (delta.get(name) or {}).get(MS_KEY)
        readings["phase.%s.calls" % name] = (delta.get(name) or {}).get(CALLS_KEY)
    return {"command": MAGNITUDE_COMMAND,
            "guest_exe": os.path.abspath(gui_environment().exe),
            "preview": state.get("preview"),
            "world_frame": "cursor frame %s; the world's own account across the bracket: %d step(s), %r"
                           " substep(s) in the last read, hit=%r"
                           % (state.get("frame"), world_steps, world_after.get("substeps"),
                              world_after.get("hit")),
            "start_frame": state.get("start_frame"),
            "readings": readings}


#   声明放在**最后**：`bench_item` 的第 4 个位置参数是**对象引用**（不是字符串名册），所以那个函数
#   必须已经存在。标记与声明两半都有，收集（父进程）一次都不 import 这个模块。
# BENCH-ITEM: command_phase_magnitude -- one session action's own duration_ms against the sum of the nine phase readings (op=phases) that bracket it, both in this one run
BENCH_ITEMS = (
    bench_item("command_phase_magnitude",
               "one session action's own duration_ms (the control port's account of what the caller"
               " waited for) against the nine phase readings of op=phases over the same bracket"
               " (sum of their ms)",
               '{"type": "run_script", "code": "import mmdm\\nmmdm.invoke_operator(\'set_frame\', frame=500)'
               '\\nresult = mmdm.invoke_operator(\'appearance\')[\'data\']"}',
               command_phase_magnitude),
)
