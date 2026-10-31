#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""放行那一刻世界落后多少：从 `tests/test_122_the_beat_clock_keeps_its_schedule.py` 搬过来的那条
带宽（票 load/10 的 B5 那一半；E1 的重试跟着一起搬）。

## 搬的是什么、留下的又是什么

那段带宽的形状原来是：

    band = max(HOLD_BAND_MS,
               这一档自己的基线抖动 × 这一段有多长 / 基线有多长 + 两条读数自己的往返
               + SAMPLING_JITTER_BEATS 拍)

它把**这台机器自己在这一档里偷了多少拍**外推出来当带宽，绝对的那一半（`HOLD_BAND_MS = 300 ms`）接
"机器后来才抖起来"那一档。它就是一条**负载的读数**（机器忙不忙直接写进这个数里），所以按本 feature
的口径它住 `bench` 这个测量入口：常量与公式**逐字搬来**（改判据与改常量是两件事；
判据那一边见 `tests/test_122` 留下的绝对那两半：落后不可能比被占住的时间少、事后不许被吃掉）。

## 这一条待测项自己的尺子（同一次跑内两条臂）

    arm 「被占住的」: **产品自己报的**那两笔（占住脚本报了它占了多久 / 放行那一刻世界落后多少）——
                     它们的差就是"占住时长之外还丢了多久"（excess_ms）；
    arm 「这台机器」: **同一档里、占住之前**静观那一段测出来的抖动，按同一段时长外推（scaled_jitter_ms）
                     再加上那两条读数自己的往返（overhead_ms，也是量出来的）。

判据：`excess_ms <= max(HOLD_BAND_MS, scaled_jitter_ms + overhead_ms + SAMPLING_JITTER_BEATS 拍)` ——
左边是产品自报的两笔之差，右边是这台机器**这一次跑**自己的抖动（下界是那个绝对的 300 ms）。

## 控制臂 + 反证臂

控制臂 = 这一跑真量到的每一档必须绿；反证臂 = `tests/test_122` 原来那条"反证戊"搬过来（把放行那一刻的
落后喂成**占住时长 + 10 s**，末尾也不回落 —— 那是"丢掉的远多于被占住的"那个形状）⇒ 判据必须红并点名
它比的两个数。臂判空 ⇒ 这一条待测项作废并点名。**再量一档**（前提不满足时）也住这里：判据里不许重试，
bench 是测量，量几遍由它自己的估计量说了算（票 load/10 的 E1）。

harness 不新造第二份：一台真显示窗口、那对夹具、"一次读数"、"一档占住"的读数形状、以及那条**前提**
（这一档的墙钟到底是不是钟在走）从 `tests/test_122` import —— 那一半留在套件里判绝对的边，测量形状两处
共用一份实现。**那两条请求是本模块自己的**：占住窗口线程的那段脚本逐字写在这里（两档各一条，占住了多久
由脚本自己放进 result），不再借测试模块的私有 helper 拼请求 —— 一条请求的形状是这条线的契约。
"""
import json
import os
import sys
import time

#: 本文件的名字（读数格 item_argv 按它拼）。
MODULE = os.path.splitext(os.path.basename(__file__))[0]

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, ROOT, os.path.join(ROOT, "tests"), os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import test_122_the_beat_clock_keeps_its_schedule as moved  # noqa: E402 —— 测量形状与前提只有那一份
from test_13_gui_shell import gui_environment               # noqa: E402 —— 窗口二进制在哪：只有一份实现
from control_port_support import (  # noqa: E402 —— 起窗口 / 发一条请求：只有一份实现
    Port,
    a_run_request,
    ask_the_wire,
    run_code,
)

from door import door_codes                                # noqa: E402 —— 开场那两次调用只有一份实现
from registry import bench_item                             # noqa: E402 —— 待测项的声明只有那一份实现

#: 那个绝对的半边：**从 tests/test_122 逐字搬来**（"占住时长之外允许丢多少毫秒"）。
HOLD_BAND_MS = 300.0

#: 前提不满足时**再量一档**的次数（这一半也是从 tests/test_122 搬来的：那边的 one_bracket(attempts=2)）。
ATTEMPTS = 2
#: 两次尝试之间那一下（搬来的一格）：它不是判据的一部分，是这个估计量自己的间隔。
RETRY_SPACING_SECONDS = 1.0

ITEM_NAME = "the_world_lag_equals_the_occupied_time"

#: 反证那一枪（与 benchmarks/session_action_cost.py 同一族同一个名字）：取值 = 待测项名时，把第一档喂成
#: tests/test_122 原来那条反证戊的形状（放行那一刻丢掉的远多于被占住的）⇒ 这一跑红并点名它比的两个数。
#: 它改的是这一跑量出来的读数、不是产品 —— 所以它证明的是"这条判据真的在判那两个数"。
FAULT_ENV = "MMDM_BENCH_READING_FAULT"

#: 这一条读数所量的那两条请求（逐字、一行）：两档各自那条**占住窗口线程**的请求。
#: 声明里那一格是**字面量**（收集器读 AST、不 import 本模块），真的发出去的那两条由 holding_request()
#: 拼出来，identity_problems() 把两处当场对账。
#: 那一段脚本自己量占住了多久，并把毫秒放进 result —— 答案里没有"这条请求跑了多久"这一格。


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def note(line):
    print("[BENCH] " + line, flush=True)


def hold_script(hold_ms):
    """占住窗口线程的那一段脚本（逐字）：睡满这一档，把自己真的占住了多少毫秒放进 result。"""
    return ("import mmdm\n"
            "import time\n"
            "held = time.perf_counter()\n"
            "time.sleep(%.3f)\n"
            "result['held_ms'] = int((time.perf_counter() - held) * 1000.0)\n"
            % (float(hold_ms) / 1000.0))


def holding_request(hold_ms):
    """那一档的请求：线上只有一种请求，它带的是这段代码。"""
    return a_run_request(hold_script(hold_ms))


def hold_the_window_thread(port, hold_ms):
    """占住窗口线程一次：窗口侧被占住了多久由这段脚本自己报，调用方这一侧量的是整次往返。"""
    sent = time.perf_counter()
    answer = ask_the_wire(port.port, holding_request(hold_ms))
    round_trip_ms = (time.perf_counter() - sent) * 1000.0
    reported = (answer.get("result") or {}).get("held_ms")
    return {"answer": answer, "window_ms": round_trip_ms,
            "reported_ms": int(reported) if isinstance(reported, int) else None}


def holding_command_line():
    """这一条待测项真的发出去的那两条请求（逐字、一行）：两档各一条**占住窗口线程**的请求。"""
    return " | ".join(json.dumps(holding_request(tier)) for tier in moved.HOLD_TIERS_MS)


# ============================================================ 那条带宽（从 tests/test_122 逐字搬来）


def band_of(reading):
    """这条读数允许的上限（毫秒）与它的两条臂，逐格交回来（公式与常量一个字没动）。

    band_ms = max(HOLD_BAND_MS, scaled_jitter_ms + overhead_ms + SAMPLING_JITTER_BEATS 拍)
      * scaled_jitter_ms：**这一档**占住之前那一段测出来的抖动，按这一段有多长外推；
      * overhead_ms：这一档那两条读数自己的往返（量出来的：窗口线程在答我们的话，钟可能少走几拍）；
      * SAMPLING_JITTER_BEATS 拍 × 一格名义周期：采样抖动那两拍；
      * HOLD_BAND_MS：绝对的那一半，接"机器后来才抖起来"那一档。
    """
    scaled = abs(reading["baseline_drift_ms"]) * (reading["stretch_s"]
                                                  / max(reading["baseline_s"], 1e-6))
    sampled = moved.SAMPLING_JITTER_BEATS * moved.ONE_GRID_MS
    return {"scaled_jitter_ms": scaled,
            "overhead_ms": reading["overhead_ms"],
            "sampling_jitter_ms": sampled,
            "hold_band_ms": HOLD_BAND_MS,
            "band_ms": max(HOLD_BAND_MS, scaled + reading["overhead_ms"] + sampled)}


def excess_of(reading, account):
    """放行那一刻的落后减去产品自报的占住时长（毫秒）：这条读数自己的两笔账之差。读不到就 None。"""
    lost = reading["lost_ms"].get(account)
    hold = reading["held_ms"].get("script")
    if not isinstance(lost, (int, float)) or not isinstance(hold, (int, float)) or hold < 0:
        return None
    return float(lost) - float(hold)


def the_excess_problems(label, reading, account, band):
    """一条臂：占住时长之外还丢了多久，必须落在那条带宽里。空 = 一致。

    它只用这一跑自己量到的那几个数（落后的差、基线外推、往返、常量），所以把落后那一格喂成
    "占住时长 + 10 s" 照样判 —— 反证臂就是这么做的（那一份读数来自 tests/test_122 原来那条反证戊）。
    """
    excess = excess_of(reading, account)
    hold = reading["held_ms"].get("script")
    if excess is None:
        return ["%s: this bracket's own two numbers are not both readable (%r ms behind, the holding script"
                " reported %r ms), so there is nothing to compare"
                % (label, reading["lost_ms"].get(account), hold)]
    if excess <= band["band_ms"]:
        return []
    return ["%s: right after the release the world is %.1f ms behind while the window thread was held %s ms"
            " (the %s account): %.1f ms of that falls outside this bracket's band of %.1f ms, and that band"
            " is this run's own jitter scaled over the same stretch (%.1f ms) plus the two readings' own"
            " round trip (%.1f ms) plus %d beat(s) of sampling jitter (%.1f ms) -- with HOLD_BAND_MS = %.0f ms"
            " as the absolute half of it. Both arms were measured in this one run on this one machine"
            % (label, reading["lost_ms"].get(account), hold, account, excess, band["band_ms"],
               band["scaled_jitter_ms"], band["overhead_ms"], moved.SAMPLING_JITTER_BEATS,
               band["sampling_jitter_ms"], band["hold_band_ms"])]


# ============================================================ 那一台真窗口上的两档


def sample_for(port, seconds, start):
    """按这一档的采样尺子连采一段：等的是"这一段的墙钟自己走到了"（端口自报的时刻那一条轴）。"""
    first = start if start is not None else moved.one_reading(port)
    samples = [first]
    deadline = first["resident_at"] + seconds
    while True:
        one = moved.one_reading(port)
        samples.append(one)
        if one["resident_at"] >= deadline:
            return samples


def one_attempt(port, hold_ms):
    """一档占住的**一次**尝试（基线 + 三段读数）——与 tests/test_122 的 one_attempt 同形。"""
    machine_before = moved.machine_state()
    baseline_start = moved.one_reading(port)
    baseline_series = sample_for(port, moved.BASELINE_S, baseline_start)
    baseline_span = baseline_series[-1]["resident_at"] - baseline_start["resident_at"]
    baseline_beats = baseline_series[-1]["resident"] - baseline_start["resident"]
    baseline = {"seconds": baseline_span,
                "drift_ms": max(abs(moved.lost_ms_of(baseline_start, baseline_series[-1], "resident",
                                                        "resident_at")),
                                 abs(moved.lost_ms_of(baseline_start, baseline_series[-1], "clock",
                                                        "clock_at"))),
                "beats": baseline_beats,
                "beats_per_s": (baseline_beats / baseline_span) if baseline_span > 0 else 0.0}
    before = moved.one_reading(port)
    held = hold_the_window_thread(port, hold_ms)
    release = moved.one_reading(port)
    samples = sample_for(port, moved.OBSERVATION_S, release)[1:]
    machine_after = moved.machine_state()
    reading = moved.judged_reading("the %.1fs hold" % (hold_ms / 1000.0), hold_ms, before, release,
                                   samples, held, baseline)
    #   这一段里机器上还跑着什么（与 tests/test_122 同一格：读数的前提，不是判据）。
    reading["machine_before"] = machine_before
    reading["machine_after"] = machine_after
    reading["hold_text"] = fold(held["answer"].get("stdout"), 200)
    return reading


def revive_the_resident_beat(port):
    """让窗口自己重判一次"常驻那一拍该不该装"（搬来的那一格：一次会话上的动作就会走到那一处）。"""
    return run_code(port.port, "import mmdm\nmmdm.invoke_operator('set_frame', frame=%d)['data']"
                               % moved.STAND_FRAME)


def one_bracket(port, hold_ms):
    """一档占住：前提不满足就**再量一档**（票 load/10 的 E1：这一半从 tests/test_122 搬过来）。-> (读数, 第几次)"""
    reading = None
    for attempt in range(1, ATTEMPTS + 1):
        reading = one_attempt(port, hold_ms)
        problems = moved.the_premise_problems(reading)
        if not problems:
            return reading, attempt
        note("%s attempt %d measured no walking clock: %s"
             % (reading["label"], attempt, " | ".join(problems)))
        if attempt < ATTEMPTS:
            revive_the_resident_beat(port)
            time.sleep(RETRY_SPACING_SECONDS)
    return reading, ATTEMPTS


# ============================================================ 身份与那两条臂


def declared_command(item_name=ITEM_NAME):
    """声明里那一格的**唯一**一份：run() 交回的就是它（两处不可能漂）。"""
    for entry in BENCH_ITEMS:
        if entry["name"] == item_name:
            return entry["command"]
    raise AssertionError("this module declares no item named %r" % (item_name,))


def identity_problems():
    """这一条读数**量的是产品的哪两条命令**：真的发出去的那两条必须与声明里那一格逐字相同。"""
    declared, measured = declared_command(), holding_command_line()
    if declared == measured:
        return []
    return ["the holding requests this item really sends are not the ones its declaration spells:"
            " measured %r, declared %r (the declaration is the identity a reader follows back to the"
            " product, so the two may not drift)" % (measured, declared)]


def fed_the_ten_seconds(reading):
    """反证那一份：放行那一刻的落后换成**占住时长 + 10 s**，末尾也不回落（tests/test_122 的反证戊）。"""
    fresh = dict(reading)
    ten_more = float(reading["hold_ms"]) + 10000.0
    fresh["lost_ms"] = {"resident": ten_more, "clock": ten_more}
    fresh["lost_ms_at_the_end"] = {"resident": ten_more + 5.0, "clock": ten_more + 5.0}
    return fresh


def arms_of(readings):
    """这一跑的两条臂：控制臂（每一档真量到的数必须绿）与反证臂（喂那个形状必须红并点名）。

    -> [{"label", "what", "problems", "needles"}]（反证臂多一格 needles）。
    """
    arms = []
    for reading in readings:
        band = band_of(reading)
        label = reading["label"]
        for account in ("resident", "clock"):
            arms.append({"label": "control:%s:%s" % (label, account),
                         "what": "the %s account of %s stays inside this bracket's own band" % (account, label),
                         "problems": the_excess_problems(label, reading, account, band),
                         "needles": []})
    first = readings[0]
    fed = fed_the_ten_seconds(first)
    fed_band = band_of(fed)
    for account in ("resident", "clock"):
        arms.append({"label": "fed-the-ten-seconds:%s:%s" % (first["label"], account),
                     "what": "the %s account of %s fed as the shape tests/test_122 used to feed (the world"
                             " ten seconds further behind than the occupied time)" % (account, first["label"]),
                     "problems": the_excess_problems(first["label"], fed, account, fed_band),
                     "needles": ["%.1f" % excess_of(fed, account), "%.1f" % fed_band["band_ms"]]})
    return arms


#: 反证臂的名字前缀（这一批臂里哪几只是"喂了一份弄坏的读数"那一半）。
REVERSE_PREFIX = "fed-the-ten-seconds:"


def arm_problems(arms):
    """-> (这一条判据自己的判词, 反证那一半的判词)。

    控制臂红 = **这一条判据红**（它判的就是这一跑两档量到的那几个数）；反证臂判空 / 红了却没点名 = 这一
    批臂不作数（这条判据会不会红已经没人知道了）。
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


# ============================================================ 那一条待测项


def the_world_lag_equals_the_occupied_time():
    """这一条待测项：一台真窗口、两档占住，判"占住时长之外还丢了多久"落在那条带宽里。"""
    identity = identity_problems()
    if identity:
        raise AssertionError("this item's identity is broken: " + " | ".join(identity))
    port = Port(label="bench-hold-band", env={"QT_QPA_PLATFORM": moved.DISPLAY_PLATFORM})
    try:
        if port.port is None:
            raise AssertionError("the window opened no control port at all: %s"
                                 % fold(" | ".join(port.lines[-6:])))
        loading = door_codes(moved.PENDULUM_MODEL, moved.PENDULUM_MOTION)
        loading.append(("stand", "mmdm.invoke_operator('set_frame', frame=%d)['data']"
                                 % moved.STAND_FRAME))
        for label, code in loading:
            answer = run_code(port.port, "import mmdm\n" + code)
            if answer.get("status") != "ok":
                raise AssertionError("%s did not run: %s" % (label, fold(json.dumps(answer))))
        opened = run_code(port.port, "import mmdm\nresult = mmdm.invoke_operator('state')['data']")
        state = opened.get("result") if isinstance(opened.get("result"), dict) else {}
        #   常驻那一拍装机之后钟才开始走：先等它真的走起来（与 tests/test_122 同一形状；这一段的读数
        #   不参与判据）。
        warm = moved.one_reading(port)
        while warm["resident"] <= 0:
            time.sleep(0.1)
            warm = moved.one_reading(port)
        brackets, trials = [], {}
        for hold_ms in moved.HOLD_TIERS_MS:
            reading, attempt = one_bracket(port, hold_ms)
            brackets.append(reading)
            trials[reading["label"]] = attempt
            moved.print_reading(reading)
    finally:
        port.close()

    judged = [reading for reading in brackets if not moved.the_premise_problems(reading)]
    dropped = {reading["label"]: " | ".join(moved.the_premise_problems(reading))
               for reading in brackets if moved.the_premise_problems(reading)}
    problems = ["not one tier measured a walking clock, so this item judged nothing: %s"
                % json.dumps(dropped, ensure_ascii=False)] if not judged else []
    if dropped:
        note("tier(s) whose wall clock was not the clock walking (they are not judged): %s"
             % json.dumps(dropped, ensure_ascii=False))

    if os.environ.get(FAULT_ENV) == ITEM_NAME and judged:
        #   ---- 反证那一枪：把被占住的那一档喂成 tests/test_122 原来那条反证戊的形状（丢掉的远多于
        #   被占住的），于是**控制臂**红并点名它比的两个数。
        print("[BENCH-FAULT] the counter-proof shot is loaded: the first tier is fed as the shape"
              " tests/test_122 used to feed (the world ten seconds further behind than the occupied"
              " time) (%s)" % FAULT_ENV)
        judged = [fed_the_ten_seconds(judged[0])] + judged[1:]

    arms = arms_of(judged) if judged else []
    for arm in arms:
        note("%s: %s (%s)" % (arm["label"],
                              "RED: " + " | ".join(arm["problems"]) if arm["problems"] else "green",
                              arm["what"]))
    control, broken = arm_problems(arms)
    problems = problems + control
    if problems:
        raise AssertionError("the criterion is red: " + " | ".join(problems))
    if broken:
        raise AssertionError("this item's counter-proof arms are broken: " + " | ".join(broken))

    headline = judged[0]
    readings = {"duration_ms": float(headline["held_ms"]["script"]),
                "hold_band_ms": HOLD_BAND_MS,
                "attempts_allowed": ATTEMPTS,
                "item_argv": "python benchmarks/run_bench.py --_item %s:%s" % (MODULE, ITEM_NAME)}
    for reading in judged:
        label = reading["label"]
        band = band_of(reading)
        readings["attempts.%s" % label] = trials.get(label)
        readings["hold_ms.%s" % label] = reading["held_ms"]["script"]
        readings["band_ms.%s" % label] = round(band["band_ms"], 3)
        readings["scaled_jitter_ms.%s" % label] = round(band["scaled_jitter_ms"], 3)
        readings["overhead_ms.%s" % label] = round(band["overhead_ms"], 3)
        readings["baseline_drift_ms.%s" % label] = round(reading["baseline_drift_ms"], 3)
        readings["baseline_beats_per_s.%s" % label] = round(reading["baseline_beats_per_s"], 3)
        readings["schedule_lag_max_ms.%s" % label] = reading["schedule_lag_max_ms"]
        for account in ("resident", "clock"):
            readings["lost_ms.%s.%s" % (label, account)] = round(reading["lost_ms"][account], 3)
            readings["excess_ms.%s.%s" % (label, account)] = round(excess_of(reading, account), 3)
            readings["lag_growth_ms.%s.%s" % (label, account)] = round(reading["growth_ms"][account], 3)
    readings["control_arm"] = "green (this run's own tiers: %s)" % " | ".join(
        "%s hold %s ms, band %.1f ms, excess %s"
        % (reading["label"], reading["held_ms"]["script"], band_of(reading)["band_ms"],
           "/".join("%.1f ms" % excess_of(reading, account) for account in ("resident", "clock")))
        for reading in judged)
    readings["counter_proof_arm"] = "red as it must be -- %s" % fold(" | ".join(
        "%s: %s" % (arm["label"], " | ".join(arm["problems"])) for arm in arms
        if arm["label"].startswith("fed-the-ten-seconds:")), 400)
    return {"command": declared_command(),
            "guest_exe": os.path.abspath(gui_environment().exe),
            "preview": state.get("preview"),
            "world_frame": state.get("world_frame"),
            "start_frame": state.get("start_frame"),
            "readings": readings}


# BENCH-ITEM: the_world_lag_equals_the_occupied_time -- how much the world is further behind than the occupied time, against this run's own jitter band, on a real-display window
BENCH_ITEMS = (
    bench_item("the_world_lag_equals_the_occupied_time",
               "the contract this reads: right after the window thread is released, the world is behind by"
               " the occupied time and by nothing this machine did not do itself. The two arms are measured"
               " on ONE real-display window in this one run: what the product itself reports (how long the"
               " holding script really occupied the thread, and how far behind the world is at the release)"
               " against this machine's own jitter, read in the same bracket over the quiet stretch before"
               " the hold and scaled to the same length (plus the two readings' own round trip). The"
               " criterion is that gap against that band, with HOLD_BAND_MS = 300 ms (moved verbatim from"
               " tests/test_122) as the band's absolute half; the absolute numbers are recorded. Two tiers"
               " (3 s and 6 s), two attempts at most per tier (the retry moved here with this half)",
               '{"type": "run_script", "code": "import mmdm\\nimport time\\nheld = time.perf_counter()\\n'
               'time.sleep(3.000)\\nresult[\'held_ms\'] = int((time.perf_counter() - held) * 1000.0)\\n"}'
               ' | {"type": "run_script", "code": "import mmdm\\nimport time\\nheld = time.perf_counter()\\n'
               'time.sleep(6.000)\\nresult[\'held_ms\'] = int((time.perf_counter() - held) * 1000.0)\\n"}',
               the_world_lag_equals_the_occupied_time),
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
