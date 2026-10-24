#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一条普通命令的两笔账：进程内那一次调用，与同一条命令走控制端口的那一次请求 —— 一次跑里各量一遍，
只记不判。

## 它记哪几笔账

    「进程内」: python 入口（无头、跑完即退）里那段脚本用 time.perf_counter() 逐条量出来的毫秒
                —— 这是 tests/test_106 当初那一笔账（那里它被判「< 10 ms」，见 SINGLE_DIGIT_MS）。
    「端口」:   同一条命令走控制端口（run_script）的那一次请求，两格并排记下来：
                * duration_ms —— 窗口侧那一条请求自己花的时间（端口答案里那一格）；
                * wall_ms —— 调用方等的那一段（本条目自己掐的 perf_counter：发请求到读完答案）。
                  同一跑里这两格是同一次请求的两端，差出来的是 Python 层 + socket + 收尾。
    「地板」:   同一个窗口、同一跑里的一条空 run_script 请求（import mmdm 之后什么都不做），
                同样两格。它把「一条请求自己有多贵」放在读的人手边，不必由人声明。

## 它今天判不了什么，以及为什么还留着

这一条没有判据：它交回读数、不交回判决（judged 那一格逐字说它判了什么）。理由是量出来的：

* 进程内那一笔账是入口每次算子调用的固定开销，不是命令自己的活。一跑里三条命令的进程内毫秒彼此挤在
  一个窄带里（in_process_spread_ms / in_process_spread_over_min 就是那条带有多窄），换一条命令几乎
  不动它 —— 一头近似常数的账，差不出「这条命令贵不贵」。
* 端口那一笔 duration_ms 是窗口侧的时间，不是调用方等的：同一跑里 port_wall_ms.* 是它的两倍到三倍。
  旧形状 in_process_ms + SINGLE_DIGIT_MS <= port_ms 的前提（「端口带着每次调用的地板：Python 层 +
  socket + 收尾」）从来不是这一格的意思 —— 它把两条不共用同一个缝的账减了一遍，于是天天红，而红的内容
  是两个宿主之间的常数差，不是产品。

两条账不共用一个缝，差值就不归因于任何一条命令，于是「这条命令自己便宜」这件事今天量不出来。原判据那条
绝对上界（SINGLE_DIGIT_MS，从 tests/test_106 逐字搬来）是绝对量级，ADR-0043 把它划进「只记不判」；把它
改写成上面那条差之后仍然天天红，因为它判的仍是常数差。

留着它的理由只有一条：这几笔账（两条路的，加同一次跑的端口地板与调用方那一端）在仓库里只有这一处记着。
谁要重新立一条判据，先得有这几列数可读 —— 而「绝对读数只记不判」正是 ADR-0043 允许 bench 做的事。

## 它唯一会红的地方

红的是读数缺了一半，判词逐条点名哪条路、哪条命令：这一条要交回的是「同一条命令的两笔账」，一条路没量到
就不再成对（two_roads_problems()）。那条前提有一条当场跑出来的反证臂（counter_proof_arm 那一格：抽掉
一份账，前提必须红并点名），还有一条环境变量可以真的把这一跑打红（$MMDM_BENCH_READING_FAULT，见
fault_shot()）。命令慢了不会红 —— 慢是读数的含义，不是判决；这一条今天没有判据可红。

harness 不新造：真资产定位 = tests/ground_truth.py（缺 ⇒ 红，不 skip）；窗口二进制在哪 =
tests/test_13_gui_shell.py 的 gui_environment()；起窗口 / 发请求 = tests/test_92_control_port.py 的
Port；临时根 = tests/tmp_root.py 那一个。
"""
import json
import os
import subprocess
import sys
import time

#: 本文件的名字（读数格 item_argv 按它拼；改名 ⇒ 读数格指不到这一条待测项）。
MODULE = os.path.splitext(os.path.basename(__file__))[0]

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, ROOT, os.path.join(ROOT, "tests"), os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import ground_truth                                   # noqa: E402 —— 真资产的定位与红契约
import tmp_root                                       # noqa: E402 —— 临时文件的唯一落点
from test_92_control_port import Port                 # noqa: E402 —— 起窗口 / 发请求：只有一份实现
from test_13_gui_shell import gui_environment         # noqa: E402 —— 窗口二进制在哪：只有一份实现

from registry import bench_item                       # noqa: E402 —— 待测项的声明只有那一份实现

#: 那条上界常量：从 tests/test_106 逐字搬来（它原来的意思是「进程内的耗时 < 10 ms」）。它今天只作一格
#: 的记录（absolute_budget_held.*）：绝对量级不是判据（ADR-0043），所以它不参与任何判决，数值一个字没动。
SINGLE_DIGIT_MS = 10.0

#: 进程内那一跑的参数：与 tests/test_106 当初那条计时跑逐字相同（python 入口、无头、稳定档）。
IN_PROCESS_PROFILE = "stable"

#: 两条普通命令（select_bone 与同帧 set_frame：库里的动作、什么都没改）与那条点名要外观的请求
#: （appearance：装配这一批 —— 顶点流是这一批自有的那一半，索引流与材质段是它指向的那份共享的资产几何
#: —— 再给这同一批字节算一次内容摘要；那是「谁点名谁付钱」里该付的那一条）。
ORDINARY_BONE = 2
ORDINARY_FRAME = 0
APPEARANCE_COMMAND = "appearance"

#: 每条命令量几次、取最小的那一次（min-of-N：干扰只会加上去，所以最小值最接近「这条命令自己那笔账」；
#: ADR-0043 把 min-of-N 算在允许的估计量里）。两条路各取各的最小值。
REPEATS = 5
PORT_REPEATS = 3

ITEM_NAME = "ordinary_command_in_process_cost"

#: 反证那一枪（请读这一条环境变量，与 benchmarks/session_action_cost.py 同一个名字）：取值点名待测项时，
#: 把一份账抽掉 ⇒ 这一跑的前提红并点名那条路、那条命令。它改的是这一跑量出来的读数、不是产品 —— 所以它
#: 证明的是「这条前提真的在看那两笔账」，而不是「产品坏了」。
FAULT_ENV = "MMDM_BENCH_READING_FAULT"

#: 负责那条空请求的脚本：同一个窗口、同一种请求（run_script）、什么都不做。地板的唯一一份。
FLOOR_SCRIPT = "import mmdm\npass"

#: 那一段脚本的模板（与 tests/test_106 当初那一份同形：它自己印机器前提，再逐条印毫秒）。命令的取值按
#: 名字填进去，模板本身不用 % 格式化（脚本里自己也用 %，两层 % 叠在一起最容易打错一行）。
IN_PROCESS_TEMPLATE = """import os
import platform
import time

print("PREMISE", platform.platform(), os.cpu_count(), "cpu(s)")
import mmdm


def measured(label, function, *args):
    began = time.perf_counter()
    function(*args)
    print("TIME %s %.3f" % (label, (time.perf_counter() - began) * 1000.0))


print("SESSION", mmdm.invoke_operator('state')['data']["frame"], mmdm.invoke_operator('state')['data']["end_frame"])
for _repeat in range(@REPEATS@):
    measured("select_bone", lambda value: mmdm.invoke_operator('select_bone', index=value)['data'], @BONE@)
    measured("same_frame_set_frame", lambda value: mmdm.invoke_operator('set_frame', frame=value)['data'], @FRAME@)
    measured("appearance", lambda: mmdm.invoke_operator('appearance')['data'])
"""
IN_PROCESS_SCRIPT = (IN_PROCESS_TEMPLATE.replace("@REPEATS@", str(REPEATS))
                     .replace("@BONE@", str(ORDINARY_BONE))
                     .replace("@FRAME@", str(ORDINARY_FRAME)))

TIME_MARK = "TIME "
PREMISE_MARK = "PREMISE "
SESSION_MARK = "SESSION "

#: 两条路各量的那几条命令（名字 -> 那一段会话脚本）：两条路跑的是同一条命令，所以两条路的数才是同一条
#: 命令的两笔账。
ORDINARY_LABEL = "select_bone"
SAME_FRAME_LABEL = "same_frame_set_frame"
APPEARANCE_LABEL = "appearance"
COMMANDS = ((ORDINARY_LABEL, "mmdm.invoke_operator('select_bone', index=%d)['data']" % ORDINARY_BONE),
            (SAME_FRAME_LABEL, "mmdm.invoke_operator('set_frame', frame=%d)['data']" % ORDINARY_FRAME),
            (APPEARANCE_LABEL, "mmdm.invoke_operator('%s')['data']" % APPEARANCE_COMMAND))

#: 那两条路的名字（判词的针：抽掉一份账时，判词必须念出是哪一条路）。
IN_PROCESS_ROAD = "in-process"
PORT_ROAD = "port"

#: 一次请求两端那两格的名字（同一次请求的两个读数，按名字取）。
HANDLER_CELL = "duration_ms"
WALL_CELL = "wall_ms"


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def note(line):
    print("[BENCH] " + line, flush=True)


# ============================================================ 前提（唯一会红的地方）


def two_roads_problems(pairs):
    """这一条读数的前提：两条路各自都量到了每一项命令。空 = 两笔账成对。

    pairs = {label: (in_process_ms, port_handler_ms)}（量不到的那一格是 None）。判词逐条点名缺的是哪条路、
    哪条命令 —— 它判的是「读数缺了一半」，不是「命令慢了」：后者是判据，而这一条今天没有判据（见模块
    说明）。
    """
    problems = []
    for label in sorted(pairs):
        in_process_ms, port_handler_ms = pairs[label]
        if in_process_ms is None:
            problems.append("%s: the %s road handed back no milliseconds for this command in this run, so"
                            " this item has no pair of accounts to hand back (a pair is what this item"
                            " checks: a reading that carries one road is not a reading of two)"
                            % (label, IN_PROCESS_ROAD))
        if port_handler_ms is None:
            problems.append("%s: the %s road handed back no %s for this command in this run, so this item"
                            " has no pair of accounts to hand back (a pair is what this item checks: a"
                            " reading that carries one road is not a reading of two)"
                            % (label, PORT_ROAD, HANDLER_CELL))
    return problems


def absolute_budget_held(in_process_ms):
    """原来那条绝对上界的读数（in_process_ms < SINGLE_DIGIT_MS）：只记不判（见模块说明）。"""
    if in_process_ms is None:
        return "not measured"
    return "yes" if in_process_ms < SINGLE_DIGIT_MS else "no (%.3f ms)" % in_process_ms


def fault_shot(value):
    """这一跑要抽掉哪一份账：-> (road, label) 或 None（控制臂那一跑）。

    取值 = 待测项名 ⇒ 抽掉端口那一路给 appearance 的那一份账；<待测项名>:<road>:<label> ⇒ 抽掉点名的
    那一份（road 是 in-process / port）。看不懂的取值按名字拒绝，不猜。
    """
    if not value:
        return None
    name, _separator, rest = value.partition(":")
    if name != ITEM_NAME:
        return None
    labels = [label for label, _code in COMMANDS]
    if not rest:
        return PORT_ROAD, APPEARANCE_LABEL
    parts = rest.split(":")
    if len(parts) == 2 and parts[0] in (IN_PROCESS_ROAD, PORT_ROAD) and parts[1] in labels:
        return parts[0], parts[1]
    raise AssertionError("this run's %s names a counter-proof shot this item does not have: %r (it takes"
                         " %r, or <item>:%s:<label>, or <item>:%s:<label>, the labels being %s)"
                         % (FAULT_ENV, value, ITEM_NAME, IN_PROCESS_ROAD, PORT_ROAD, ", ".join(labels)))


def drop_one_account(pairs, road, label):
    """把点名的那一份账抽掉（其余原样）：反证臂与那一枪都喂它。"""
    doctored = dict(pairs)
    in_process_ms, port_handler_ms = doctored.get(label, (None, None))
    doctored[label] = ((None, port_handler_ms) if road == IN_PROCESS_ROAD
                       else (in_process_ms, None))
    return doctored


# ============================================================ 两条路各量一遍


def least(values):
    """一条读数取最小值：量不到的那几次不算；一次都没量到 ⇒ None。"""
    kept = [value for value in values if value is not None]
    return min(kept) if kept else None


def least_of_each(samples):
    """{label: {格: [几次读数]}} -> {label: {格: 最小值}}。"""
    return {label: {cell: least(readings[cell]) for cell in (HANDLER_CELL, WALL_CELL)}
            for label, readings in samples.items()}


def in_process_reading(model, motion, scratch):
    """进程内那一跑：python 入口（无头、跑完即退）+ 那段自己计时的脚本。

    每条命令量 REPEATS 次、取最小的那一次。-> {ms, samples, premise, session, text, returncode}
    """
    script = os.path.join(scratch, "per-call-ms.py")
    os.makedirs(scratch, exist_ok=True)
    with open(script, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(IN_PROCESS_SCRIPT)
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    argv = [environment.exe, "python", "--model", model, "--motion", motion,
            "--profile", IN_PROCESS_PROFILE, "--script", script]
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, cwd=ROOT)
    report = {"returncode": proc.returncode, "text": proc.stdout + proc.stderr,
              "ms": {}, "samples": {}, "premise": "", "session": ""}
    for line in (proc.stdout or "").splitlines():
        stripped = line.strip()
        if stripped.startswith(PREMISE_MARK):
            report["premise"] = stripped[len(PREMISE_MARK):].strip()
        elif stripped.startswith(SESSION_MARK):
            report["session"] = stripped[len(SESSION_MARK):].strip()
        elif stripped.startswith(TIME_MARK):
            parts = stripped[len(TIME_MARK):].split()
            if len(parts) == 2:
                try:
                    value = float(parts[1])
                except ValueError:
                    continue
                label = parts[0]
                report["samples"].setdefault(label, []).append(value)
                report["ms"][label] = min(report["samples"][label])
    if proc.returncode != 0:
        raise AssertionError("the in-process run did not conclude (rc=%d): %s"
                             % (proc.returncode, fold(report["text"])))
    return report


def port_reading(model, motion):
    """端口那一跑：一台窗口、同一个资产、同一条命令走 run_script。

    每条命令量 PORT_REPEATS 次、取最小的那一次；每一次都同时记两格（窗口侧的 duration_ms 与调用方等的
    wall_ms），两格各取各的最小值。每一轮先起一条空请求当地板（同样的两格）—— 地板与命令交替量，于是
    两组读数落在同一段负载里。

    -> ({label: {duration_ms, wall_ms}}, {duration_ms, wall_ms}, 会话自己交出来的 state)
    """
    port = Port(label="bench-in-process-cost")
    try:
        if port.port is None:
            raise AssertionError("the window opened no control port at all: %s"
                                 % fold(" | ".join(port.lines[-6:])))
        for label, code in (("open_model", "mmdm.invoke_operator('open_model', path=%r)['data']" % model),
                            ("open_motion", "mmdm.invoke_operator('open_motion', path=%r)['data']" % motion)):
            answer = port.ask_json({"op": "run_script", "script": "import mmdm\n" + code})
            if not answer.get("ok"):
                raise AssertionError("%s did not run: %s" % (label, fold(json.dumps(answer))))

        def one_request(script):
            """一次请求的两端：窗口侧自己报的那一格，与调用方等的那一段。"""
            began = time.perf_counter()
            answer = port.ask_json({"op": "run_script", "script": script})
            wall_ms = (time.perf_counter() - began) * 1000.0
            if answer.get("refused") or not answer.get("ok"):
                raise AssertionError("the request %r was refused through the port: %s"
                                     % (script, fold(json.dumps(answer))))
            value = answer.get(HANDLER_CELL)
            handler = (float(value) if isinstance(value, (int, float)) and not isinstance(value, bool)
                       else None)
            return {HANDLER_CELL: handler, WALL_CELL: wall_ms, "state": answer.get("state") or {}}

        samples, floor_samples, state = {}, {HANDLER_CELL: [], WALL_CELL: []}, {}
        for _repeat in range(PORT_REPEATS):
            floor = one_request(FLOOR_SCRIPT)
            floor_samples[HANDLER_CELL].append(floor[HANDLER_CELL])
            floor_samples[WALL_CELL].append(floor[WALL_CELL])
            for label, code in COMMANDS:
                reading = one_request("import mmdm\n" + code)
                cell = samples.setdefault(label, {HANDLER_CELL: [], WALL_CELL: []})
                cell[HANDLER_CELL].append(reading[HANDLER_CELL])
                cell[WALL_CELL].append(reading[WALL_CELL])
                state = reading["state"] or state
        floor = {HANDLER_CELL: least(floor_samples[HANDLER_CELL]),
                 WALL_CELL: least(floor_samples[WALL_CELL])}
        return least_of_each(samples), floor, state
    finally:
        port.close()


# ============================================================ 那一条待测项


def declared_command(item_name=ITEM_NAME):
    """声明里那一格的唯一一份：run() 交回的就是它（两处不可能漂）。"""
    for entry in BENCH_ITEMS:
        if entry["name"] == item_name:
            return entry["command"]
    raise AssertionError("this module declares no item named %r" % (item_name,))


def measured_command_line():
    """这一条待测项真的量了的那几条产品命令（逐字、一行）：COMMANDS 拼接出来的那一份。"""
    return " | ".join(code for _label, code in COMMANDS)


def identity_problems():
    """这一条读数量的是产品的哪几格：真的量了的那几条命令必须与声明里那一格逐字相同。

    读数与这一格说的是同一件事 —— 它错了，那条读数的身份就错了，所以本条目自己先红（不把一个身份不对的
    读数交上去让 runner 去标 invalid、让读的人猜是哪一边漂了）。
    """
    declared, measured = declared_command(), measured_command_line()
    if declared == measured:
        return []
    return ["the product commands this item measures are not the ones its declaration spells: measured"
            " %r, declared %r (the declaration is the identity a reader follows back to the product, so"
            " the two may not drift)" % (measured, declared)]


def cannot_judge_note(spread_ms, spread_over_min, wall_ms, handler_ms):
    """cannot_judge 那一格：这一跑自己的数指着「为什么这两笔账减不出任何一条命令」。"""
    return ("nothing about how expensive an ordinary command is: the in-process account is the python"
            " entry's own per-call cost, not the command's work (this run's three commands sit %.3f ms"
            " apart, %.1f%% of the smallest, so swapping the command hardly moves the number), and the"
            " port's %s is the window's own side of the request, not what the caller paid (this run"
            " waited %.3f ms at the port for %r against %.3f ms inside the window). Two accounts that do"
            " not share a seam cannot be subtracted, so the old shape (in-process + SINGLE_DIGIT_MS <="
            " port) was a difference of two host constants; the numbers below are recorded so a later"
            " criterion can be founded on them (absolute milliseconds are recorded, never judged -"
            " ADR-0043)"
            % (spread_ms, (spread_over_min or 0.0) * 100.0, HANDLER_CELL, wall_ms,
               ORDINARY_LABEL, handler_ms or 0.0))


def ordinary_command_in_process_cost():
    """这一条待测项：两条路各量一遍、地板一并量，交回读数 —— 判决一格都没有（见模块说明）。"""
    identity = identity_problems()
    if identity:
        raise AssertionError("this item's identity is broken: " + " | ".join(identity))
    model = ground_truth.require_miku()
    motion = ground_truth.require_lamb()
    scratch = tmp_root.tmp_dir("bench-in-process-cost")
    in_process = in_process_reading(model, motion, scratch)
    if not in_process["premise"]:
        raise AssertionError("the in-process script printed no machine premise, so its numbers have no"
                             " premise: %s" % fold(in_process["text"]))
    note("in-process (%s): premise=%s session frames=%s"
         % (IN_PROCESS_PROFILE, in_process["premise"], in_process["session"] or "-"))
    port_ms, floor, state = port_reading(model, motion)
    for label, _code in COMMANDS:
        note("%-22s in-process %s ms  port %s %s ms / caller wait %s ms"
             % (label, ["%.3f" % value for value in in_process["samples"].get(label, [])],
                HANDLER_CELL,
                "%.3f" % port_ms[label][HANDLER_CELL]
                if port_ms[label][HANDLER_CELL] is not None else "-",
                "%.3f" % port_ms[label][WALL_CELL]
                if port_ms[label][WALL_CELL] is not None else "-"))
    note("the port's own floor in this run (an empty run_script request): %s %s ms / caller wait %.3f ms"
         % (HANDLER_CELL,
            "%.3f" % floor[HANDLER_CELL] if floor[HANDLER_CELL] is not None else "-",
            floor[WALL_CELL] or 0.0))

    pairs = {}
    for label, _code in COMMANDS:
        pairs[label] = (in_process["ms"].get(label), port_ms[label][HANDLER_CELL])

    #   这一跑交回的前提：两条路各自都量到了每一项命令。
    premise = two_roads_problems(pairs)
    shot = fault_shot(os.environ.get(FAULT_ENV))
    if shot is not None:
        road, label = shot
        print("[BENCH-FAULT] the counter-proof shot is loaded: this run drops the %s account of %r"
              " (%s), so the premise of this reading must go red and name that road and that command"
              % (road, label, FAULT_ENV), flush=True)
        pairs = drop_one_account(pairs, road, label)
        premise = two_roads_problems(pairs)
        if not premise:
            raise AssertionError("this item's counter-proof shot did not make its premise red: the %s"
                                 " account of %r was dropped and two_roads_problems() said nothing, so"
                                 " this item would be green on half a reading" % (road, label))
        raise AssertionError("the reading's premise is red because this run dropped one account on"
                             " purpose (the counter-proof shot): " + " | ".join(premise))
    if premise:
        raise AssertionError("this reading's own premise is not met: " + " | ".join(premise))

    #   反证臂：同一条前提函数，喂给它一份「抽掉了一条路」的账（它必须红并点名那条路、那条命令）。
    broken_premise = two_roads_problems(drop_one_account(pairs, IN_PROCESS_ROAD, ORDINARY_LABEL))
    needles = [IN_PROCESS_ROAD, ORDINARY_LABEL]
    if not broken_premise:
        raise AssertionError("this item's red path spins on nothing: dropping the %s account of %r left"
                             " the premise green, so this item would hand back half a reading as if it"
                             " were a pair" % (IN_PROCESS_ROAD, ORDINARY_LABEL))
    unnamed = [needle for needle in needles if needle not in " | ".join(broken_premise)]
    if unnamed:
        raise AssertionError("this item's red path went red without naming %s: %s"
                             % (" / ".join(unnamed), " | ".join(broken_premise)))

    in_ms_values = [pairs[label][0] for label, _code in COMMANDS if pairs[label][0] is not None]
    spread_ms = (max(in_ms_values) - min(in_ms_values)) if len(in_ms_values) > 1 else None
    smallest = min(in_ms_values) if in_ms_values else None
    spread_over_min = (spread_ms / smallest) if (spread_ms is not None and smallest) else None
    headline = pairs[ORDINARY_LABEL][0]

    readings = {"duration_ms": round(headline, 3),
                "single_digit_ms": SINGLE_DIGIT_MS,
                "repeats_in_process": REPEATS,
                "repeats_port": PORT_REPEATS,
                "item_argv": "python benchmarks/run_bench.py --_item %s:%s" % (MODULE, ITEM_NAME),
                "judged": ("nothing: this item hands back two accounts of the same command and a"
                           " verdict on neither of them (absolute milliseconds are recorded, never"
                           " judged - ADR-0043)"),
                "judged_source": ("the only thing this item can red on is its own premise: a road that"
                                  " measured no account for a declared command"
                                  " (two_roads_problems), and that red path is proven in this run by"
                                  " counter_proof_arm"),
                "premise_arm": ("green (this run measured both roads for every declared command: %s)"
                                % " | ".join("%s in-process %.3f ms / port %s %.3f ms"
                                             % (label, pairs[label][0], HANDLER_CELL,
                                                pairs[label][1])
                                             for label in sorted(pairs))),
                "counter_proof_arm": ("red as it must be -- %s"
                                      % fold(" | ".join(broken_premise), 400)),
                "fault_shot": ("none (this run fed the accounts it measured)" if shot is None
                               else "loaded: %s:%s" % (shot[0], shot[1])),
                "cannot_judge": cannot_judge_note(spread_ms or 0.0, spread_over_min,
                                                  port_ms[ORDINARY_LABEL][WALL_CELL],
                                                  pairs[ORDINARY_LABEL][1]),
                "in_process_spread_ms": round(spread_ms, 3) if spread_ms is not None else None,
                "in_process_spread_over_min": (round(spread_over_min, 4)
                                               if spread_over_min is not None else None),
                "port_floor.%s" % HANDLER_CELL: floor[HANDLER_CELL],
                "port_floor.%s" % WALL_CELL: round(floor[WALL_CELL], 3),
                "port_floor.script": FLOOR_SCRIPT.replace("\n", "; "),
                "port_floor.source": ("the same window and the same request shape as the commands"
                                      " below, an empty run_script body: one request's own two ends"
                                      " (the least of %d)" % PORT_REPEATS),
                "in_process_source": ("the python entry of the same window binary, headless, %s profile:"
                                      " time.perf_counter() around each call, the least of %d"
                                      % (IN_PROCESS_PROFILE, REPEATS)),
                "port_source": ("the control port of one window, run_script: the request's own %s cell"
                                " and the caller's own wait, each the least of %d"
                                % (HANDLER_CELL, PORT_REPEATS))}
    for label, _code in COMMANDS:
        in_ms, handler_ms = pairs[label]
        readings["in_process_ms.%s" % label] = round(in_ms, 3)
        readings["in_process_samples_ms.%s" % label] = " / ".join(
            "%.3f" % value for value in in_process["samples"].get(label, []))
        readings["port_handler_ms.%s" % label] = round(handler_ms, 3)
        readings["port_wall_ms.%s" % label] = round(port_ms[label][WALL_CELL], 3)
        readings["port_handler_minus_floor_ms.%s" % label] = (
            round(handler_ms - floor[HANDLER_CELL], 3) if floor[HANDLER_CELL] is not None else None)
        readings["port_wall_minus_handler_ms.%s" % label] = round(
            port_ms[label][WALL_CELL] - handler_ms, 3)
        readings["absolute_budget_held.%s" % label] = absolute_budget_held(in_ms)
    world = state or {}
    return {"command": declared_command(),
            "guest_exe": os.path.abspath(gui_environment().exe),
            "preview": world.get("preview"),
            "world_frame": world.get("world_frame"),
            "start_frame": world.get("start_frame"),
            "readings": readings}


# BENCH-ITEM: ordinary_command_in_process_cost -- one ordinary command's two accounts measured in this one run (inside the python entry, and through the control port with the port's own empty-request floor), recorded and not judged
BENCH_ITEMS = (
    bench_item("ordinary_command_in_process_cost",
               "the two accounts of the SAME three commands measured in one run: inside the python"
               " entry's own process (perf_counter, the least of 5) and through the control port (the"
               " request's own duration_ms and the caller's own wait, each the least of 3), plus the"
               " port's own floor (an empty run_script request of the same window) and the samples"
               " behind every number. Nothing is judged: the two accounts do not share a seam (one is"
               " the entry's fixed per-call cost, the other the window's side of a request), so the"
               " reading says so in its judged / cannot_judge cells, and the only red this item has is"
               " its own premise (a road that measured no account for a declared command, proven in"
               " this run by its counter-proof arm)",
               #   这一格必须是字面量（收集器读 AST、不 import 本模块），而且要与 COMMANDS 拼出来的那一行
               #   逐字相同 —— 本条目真的跑了哪几条命令由 identity 那一格当场对账。
               "mmdm.invoke_operator('select_bone', index=2)['data']"
               " | mmdm.invoke_operator('set_frame', frame=0)['data']"
               " | mmdm.invoke_operator('appearance')['data']",
               ordinary_command_in_process_cost),
)


def run_item(name):
    """runner 派生子进程时叫的那一半（与 registry 的约定同名）。"""
    for entry in BENCH_ITEMS:
        if entry["name"] == name:
            return entry["run"]()
    raise KeyError("this module declares no item named %r (it declares %s)"
                   % (name, ", ".join(entry["name"] for entry in BENCH_ITEMS)))


if __name__ == "__main__":
    #   不经 runner 也能单独跑一条（人读用）：逐字命令行与读数行一次打出来。
    _identity = identity_problems()
    if _identity:
        raise AssertionError(" | ".join(_identity))
    print("[BENCH-ITEM-LOCAL] %s" % json.dumps(run_item(ITEM_NAME), ensure_ascii=False, sort_keys=True))
