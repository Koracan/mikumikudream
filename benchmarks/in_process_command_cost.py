#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一条普通命令的**进程内**代价：从 `tests/test_106` 搬过来的那条绝对量级读数（票 load/10）。

## 为什么它住 bench

原判据是「一条普通命令的**进程内**耗时必须 < 10 ms」（`SINGLE_DIGIT_MS`）。绝对量级写不出与负载
无关的判据（ADR-0037 第 3 条，本 feature 的口径：负载属于测量、不属于判定），所以这条读数搬进
`bench` 这个**测量入口**，而它下面这一条判据换成**同一次跑内两条路之差**：

    arm 「进程内」: `python` 入口（无头、跑完即退）里那段脚本用 `time.perf_counter()` 逐条量出来的
                    毫秒 —— 这是 `SINGLE_DIGIT_MS` 当初量的那一笔账；
    arm 「端口」:   同一条命令走控制端口（`run_script` 的 `duration_ms`）的那一笔 —— 它带着每次调用
                    的一个地板（Python 层 + socket + 收尾），那个地板就是**这台机器这一次跑**的尺子。

判据：`in_process_ms + SINGLE_DIGIT_MS <= port_ms` —— 一条普通命令自己的那笔账必须**至少**比它走
一趟端口便宜 `SINGLE_DIGIT_MS`（10 ms，那个数从 `tests/test_106` 逐字搬来，一个字节没动；ADR-0037
第 6 条：改判据与改常量是两件事）。两条路都在**同一次跑**里、**同一台机器**上量，忙的时候两条一起
被抬起来（端口的那个地板被抬得更多）⇒ 这条差只会更宽，不会因为机器忙而红。

**反证臂**就是 `tests/test_106` 当初自己带的那一条：把**端口那一笔**喂成「进程内那一笔」（那个形状 =
「这条命令自己开始付端口的账」）⇒ 判据必须红并点名它比的两个数。控制臂 = 这一跑真量到的两个数必须绿。
臂判空 = 这条判据不再能红 ⇒ 这一条待测项作废（读了它的读数的人不许拿它当回归依据）。

## 两条臂的耦合（读的人要点得出来的那一面）

这条判据把"进程内那一笔"与"端口那个地板"绑在一起：**端口那条路被优化到 10 ms 以下**的时候它会红，
而那时进程内那一笔一个字都没变。所以红了先看读数格里那两个数（`in_process_ms.*` 与 `port_ms.*`，判词也
把两个数念出来）：它判的是"这两条路差得多不多"，不是"进程内那一笔是不是 10 ms 以下" —— 后者是
**绝对量级**，只记不判（读数格 `absolute_budget_held.*` 就是它）。为什么值得这么绑：这条读数当初的意思
正是"这条命令自己的账远小于一趟端口的账"，而"远小于多少"只有拿同一次跑的另一条路才量得出来。

## 绝对读数只记不判

每条命令的进程内毫秒与端口毫秒**都进 `[READING]` 行**（连同 `SINGLE_DIGIT_MS` 与「原来的绝对上界
这一跑守住了没有」那一格）；文件头的 `calibration` 那一格是这一跑的机器尺子。判据用的**只有**那两条
路的差。

harness 不新造：真资产定位 = `tests/ground_truth.py`（缺 ⇒ 红，不 skip）；窗口二进制在哪 =
`tests/test_13_gui_shell.py` 的 `gui_environment()`；起窗口 / 发请求 = `tests/test_92_control_port.py`
的 `Port`；临时根 = `tests/tmp_root.py` 那**一个**。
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

#: 那一条上界常量：**从 tests/test_106 逐字搬来**（它原来的意思是「进程内的耗时 < 10 ms」）。
#: 搬到这里之后它判的是**两条路之差**（见模块说明），数值一个字没动。
SINGLE_DIGIT_MS = 10.0

#: 进程内那一跑的参数：与 tests/test_106 当初那条计时跑逐字相同（python 入口、无头、稳定档）。
IN_PROCESS_PROFILE = "stable"

#: 两条普通命令（`select_bone` 与**同帧** `set_frame`：库里的动作、什么都没改）与那条**点名**要外观
#: 的请求（`appearance`：装配这一批 —— 顶点流是这一批自有的那一半，索引流与材质段是它指向的那份共享的
#: 资产几何 —— 再给这同一批字节算一次内容摘要；那是「谁点名谁付钱」里该付的那一条）。
ORDINARY_BONE = 2
ORDINARY_FRAME = 0
APPEARANCE_COMMAND = "appearance"

#: 每条命令量几次、取**最小的那一次**（min-of-N：干扰只会加上去，所以最小值最接近「这条命令自己那笔
#: 账」；ADR-0037 第 3 条把 min-of-N 算在允许的估计量里）。两条路各取各的最小值。
REPEATS = 5
PORT_REPEATS = 3

ITEM_NAME = "ordinary_command_in_process_cost"

#: 反证那一枪（请**读**这一条环境变量，与 benchmarks/session_action_cost.py 同一族同一个名字）：
#: 取值 = 待测项名时，把**端口那一笔**当进程内那一笔喂给控制臂 ⇒ 这一跑红并点名它比的两个数。
#: 它改的是这一跑量出来的读数、不是产品 —— 所以它证明的是"这条判据真的在判那两个数"。
FAULT_ENV = "MMDM_BENCH_READING_FAULT"

#: 那一段脚本的模板（与 tests/test_106 当初那一份同形：它自己印机器前提，再逐条印毫秒）。
#: 命令的取值按**名字**填进去，模板本身不用 % 格式化（脚本里自己也用 %，两层 % 叠在一起最容易打错一行）。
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

#: 两条路各量的那几条命令（名字 -> 那一段会话脚本）：两条路跑的是**同一条**命令，所以两条路的数
#: 才是同一条命令的两笔账。
ORDINARY_LABEL = "select_bone"
SAME_FRAME_LABEL = "same_frame_set_frame"
APPEARANCE_LABEL = "appearance"
COMMANDS = ((ORDINARY_LABEL, "mmdm.invoke_operator('select_bone', index=%d)['data']" % ORDINARY_BONE),
            (SAME_FRAME_LABEL, "mmdm.invoke_operator('set_frame', frame=%d)['data']" % ORDINARY_FRAME),
            (APPEARANCE_LABEL, "mmdm.invoke_operator('%s')['data']" % APPEARANCE_COMMAND))


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def note(line):
    print("[BENCH] " + line, flush=True)


# ============================================================ 判据（纯函数：喂读数就得判词）


def road_gap_problems(label, in_process_ms, port_ms, budget_ms):
    """同一条命令的两笔账：进程内那一笔必须比端口那一笔**便宜至少 budget_ms**。空 = 一致。

    它只用两个数（这两条路在这一跑里自己量到的毫秒），所以把端口那一笔喂成「进程内那一笔」照样判 ——
    反证臂就是这么做的（那个形状正是「这条命令自己开始付端口的账」）。
    """
    if in_process_ms is None or port_ms is None:
        problems = []
        if in_process_ms is None:
            problems.append("%s: this run measured no in-process milliseconds for this command" % label)
        if port_ms is None:
            problems.append("%s: this run measured no port duration_ms for this command" % label)
        return problems
    if in_process_ms + budget_ms <= port_ms:
        return []
    return ["%s: the command costs %.3f ms inside the process while the same command through the port"
            " costs %.3f ms (the two roads of this one run): %.3f + %.1f ms is not at or under the port's"
            " own round trip any more - an ordinary command is supposed to stay at least %.1f ms below the"
            " per-request floor the port carries (Python layer + socket + teardown), and both numbers here"
            " were measured on this one machine in this one run"
            % (label, in_process_ms, port_ms, in_process_ms, budget_ms, budget_ms)]


def absolute_budget_held(in_process_ms):
    """原来那条绝对上界的读数（`in_process_ms < SINGLE_DIGIT_MS`）：**只记不判**（见模块说明）。"""
    if in_process_ms is None:
        return "not measured"
    return "yes" if in_process_ms < SINGLE_DIGIT_MS else "no (%.3f ms)" % in_process_ms


# ============================================================ 两条路各量一遍


def in_process_reading(model, motion, scratch):
    """进程内那一跑：python 入口（无头、跑完即退）+ 那段自己计时的脚本。-> (每条命令的 ms, 前提行)

    每条命令量 `REPEATS` 次、取最小的那一次。脚本自己印机器前提与每条命令的原始毫秒数（先打原始数字）。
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
    """端口那一跑：一台离屏窗口、同一个资产、**同一条**命令走 `run_script` 的 `duration_ms`。

    每条命令量 `PORT_REPEATS` 次、取最小的那一次。-> (每条命令的 ms, 会话自己交出来的 state)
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
        ms, samples, state = {}, {}, {}
        for _repeat in range(PORT_REPEATS):
            for label, code in COMMANDS:
                answer = port.ask_json({"op": "run_script", "script": "import mmdm\n" + code})
                if answer.get("refused") or not answer.get("ok"):
                    raise AssertionError("the command %r was refused through the port: %s"
                                         % (code, fold(json.dumps(answer))))
                value = answer.get("duration_ms")
                if not isinstance(value, (int, float)) or isinstance(value, bool):
                    continue
                samples.setdefault(label, []).append(float(value))
                state = answer.get("state") or state
        for label in samples:
            ms[label] = min(samples[label])
        return ms, state
    finally:
        port.close()


# ============================================================ 那一条待测项


def declared_command(item_name=ITEM_NAME):
    """声明里那一格的**唯一**一份：run() 交回的就是它（两处不可能漂）。"""
    for entry in BENCH_ITEMS:
        if entry["name"] == item_name:
            return entry["command"]
    raise AssertionError("this module declares no item named %r" % (item_name,))


def measured_command_line():
    """这一条待测项真的量了的那几条**产品命令**（逐字、一行）：COMMANDS 拼接出来的那一份。"""
    return " | ".join(code for _label, code in COMMANDS)


def identity_problems():
    """这一条读数**量的是产品的哪几格**：真的量了的那几条命令必须与声明里那一格逐字相同。

    判据里的读数与这一格说的是同一件事 —— 它错了，那条读数的身份就错了，所以本条目自己先红（不把一个
    身份不对的读数交上去让 runner 去标 invalid、让读的人猜是哪一边漂了）。
    """
    declared, measured = declared_command(), measured_command_line()
    if declared == measured:
        return []
    return ["the product commands this item measures are not the ones its declaration spells: measured"
            " %r, declared %r (the declaration is the identity a reader follows back to the product, so"
            " the two may not drift)" % (measured, declared)]


def arms_of(readings, budget_ms):
    """这一跑的两条臂：控制臂（这一跑真量到的两个数必须绿）与反证臂（喂端口那一笔必须红并点名）。

    -> [{"label", "what", "problems", "needles"}]（反证臂多一格 needles）。待测项与自证 CLI 读同一份表，
    所以「这一跑判过什么」与「重新喂一遍判什么」是同一件事。
    """
    arms = []
    for label, (in_process_ms, port_ms) in sorted(readings.items()):
        arms.append({"label": "control:%s" % label,
                     "what": "the command %s keeps at least %.1f ms below the port's own round trip"
                             % (label, budget_ms),
                     "problems": road_gap_problems(label, in_process_ms, port_ms, budget_ms),
                     "needles": []})
    for label, (in_process_ms, port_ms) in sorted(readings.items()):
        arms.append({"label": "fed-the-port-account:%s" % label,
                     "what": "the command %s fed the port's account as its in-process account (the shape"
                             " tests/test_106 used to feed this criterion)" % label,
                     "problems": road_gap_problems(label, port_ms, port_ms, budget_ms),
                     "needles": [str(port_ms), str(budget_ms)]})
    return arms


#: 反证臂的名字前缀（这一批臂里哪几只是"喂了一份弄坏的读数"那一半）。
REVERSE_PREFIX = "fed-the-port-account:"


def arm_problems(arms):
    """-> (这一条判据自己的判词, 反证那一半的判词)。

    控制臂红 = **这一条判据红**（它判的就是这一跑量到的那两个数）；反证臂判空 / 红了却没点名 = 这一批臂
    不作数（这条判据会不会红已经没人知道了）。
    """
    control, broken = [], []
    for arm in arms:
        if not arm["label"].startswith(REVERSE_PREFIX):
            if arm["problems"]:
                control.extend(arm["problems"])
            continue
        if not arm["problems"]:
            broken.append("the counter-proof arm %s spins on nothing: %s, and the criterion said nothing"
                          " about it, so it would be green on anything" % (arm["label"], arm["what"]))
            continue
        joined = " | ".join(arm["problems"])
        unnamed = [needle for needle in arm["needles"] if needle not in joined]
        if unnamed:
            broken.append("the counter-proof arm %s went red without naming %s: %s"
                          % (arm["label"], " / ".join(unnamed), joined))
    return control, broken



def ordinary_command_in_process_cost():
    """这一条待测项：两条路各量一遍，判「进程内那一笔比端口那一笔便宜至少 SINGLE_DIGIT_MS」。"""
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
    port_ms, state = port_reading(model, motion)
    for label, _code in COMMANDS:
        note("%-22s in-process %s ms  port %s ms"
             % (label, ["%.3f" % value for value in in_process["samples"].get(label, [])],
                "%.3f" % port_ms[label] if label in port_ms else "-"))

    readings_pairs = {}
    missing = []
    for label, _code in COMMANDS:
        in_ms = in_process["ms"].get(label)
        port = port_ms.get(label)
        if in_ms is None:
            missing.append("%s: the in-process run printed no TIME line for it" % label)
        if port is None:
            missing.append("%s: the port answered nothing measurable for it" % label)
        readings_pairs[label] = (in_ms, port)
    if missing:
        raise AssertionError("this reading's own premise is not met: " + " | ".join(missing))

    if os.environ.get(FAULT_ENV) == ITEM_NAME:
        #   ---- 反证那一枪：进程内那一笔喂成端口那一笔（tests/test_106 当初自己带的那一条臂）。
        print("[BENCH-FAULT] the counter-proof shot is loaded: every command is fed the port's own account"
              " as its in-process account (%s)" % FAULT_ENV)
        readings_pairs = {label: (port, port) for label, (_in_ms, port) in readings_pairs.items()}

    arms = arms_of(readings_pairs, SINGLE_DIGIT_MS)
    for arm in arms:
        note("%s: %s (%s)" % (arm["label"], "RED: " + " | ".join(arm["problems"]) if arm["problems"]
                             else "green", arm["what"]))
    control, broken = arm_problems(arms)
    if control:
        raise AssertionError("the criterion is red: " + " | ".join(control))
    if broken:
        raise AssertionError("this item's counter-proof arms are broken: " + " | ".join(broken))

    headline = readings_pairs[ORDINARY_LABEL][0]
    readings = {"duration_ms": round(headline, 3),
                "single_digit_ms": SINGLE_DIGIT_MS,
                "repeats_in_process": REPEATS,
                "repeats_port": PORT_REPEATS,
                "item_argv": "python benchmarks/run_bench.py --_item %s:%s" % (MODULE, ITEM_NAME)}
    for label, _code in COMMANDS:
        in_ms, port = readings_pairs[label]
        readings["in_process_ms.%s" % label] = round(in_ms, 3)
        readings["port_ms.%s" % label] = round(port, 3)
        readings["gap_ms.%s" % label] = round(port - in_ms, 3)
        readings["absolute_budget_held.%s" % label] = absolute_budget_held(in_ms)
    readings["control_arm"] = "green (this run's own two accounts: %s)" % " | ".join(
        "%s in-process %.3f ms / port %.3f ms" % (label, readings_pairs[label][0], readings_pairs[label][1])
        for label in sorted(readings_pairs))
    readings["counter_proof_arm"] = "red as it must be -- %s" % fold(" | ".join(
        "%s: %s" % (arm["label"], " | ".join(arm["problems"]))
        for arm in arms if arm["label"].startswith("fed-the-port-account:")), 400)
    world = state or {}
    return {"command": declared_command(),
            "guest_exe": os.path.abspath(gui_environment().exe),
            "preview": world.get("preview"),
            "world_frame": world.get("world_frame"),
            "start_frame": world.get("start_frame"),
            "readings": readings}


# BENCH-ITEM: ordinary_command_in_process_cost -- one ordinary command's own in-process cost against the same command's round trip through the control port, both in this one run
BENCH_ITEMS = (
    bench_item("ordinary_command_in_process_cost",
               "the contract this reads: an ordinary read-only session command pays nothing like a round trip."
               " The two arms are the SAME three commands measured twice in one run: inside the python"
               " entry's own process (perf_counter, the least of 5) and through the control port"
               " (duration_ms, the least of 3, the per-request floor: Python layer + socket + teardown)."
               " The criterion is the gap between those two accounts (in-process + SINGLE_DIGIT_MS <="
               " port), never an absolute millisecond; the absolute numbers (in-process ms, port ms, the"
               " SINGLE_DIGIT_MS constant tests/test_106 used to judge and whether that old bound held)"
               " are recorded in the readings",
               #   这一格必须是**字面量**（收集器读 AST、不 import 本模块），而且要与 PRODUCT_COMMAND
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
    raise KeyError("this module declares no item named %r" % (name,))


if __name__ == "__main__":
    #   不经 runner 也能单独跑一条（人读用）：逐字命令行与读数行一次打出来。
    _identity = identity_problems()
    if _identity:
        raise AssertionError(" | ".join(_identity))
    print("[BENCH-ITEM-LOCAL] %s" % json.dumps(run_item(ITEM_NAME), ensure_ascii=False, sort_keys=True))
