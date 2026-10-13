#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程（**一次**），所以它在 tests/run_all_collect.py 的
#   WINDOW_COLD_START_BUDGETS 里有一笔预算：一台**真显示**的控制端口承载两档「占住窗口线程」的读数
#   （3 s 与 6 s 各一段），每一段都在**同一台**窗口上读完四件事：占住之前的那一次、放行那一刻的那一次、
#   放行之后 12 s 的采样（两条独立计数器：相位那一笔按名字取 + 钟自己的已走拍数），以及钟自己的日程落后。
#   两档必须落在同一台窗口上：判的是"这台钟被卡住之后怎么回来"，换一台窗口就换了一个起点。
#   冷启的数是 worker 里真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。
"""节拍钟在窗口线程被占住之后仍然守自己的日程：绝不连发、日程落后 <= 一格、世界落后 = 占住时长本身。

判的是**行为与读数**，而读数只从**这一次运行**里取（两条按需读数各取一半）：
`op=phases` 的 `real_time_world_advance.calls`（世界那一侧的拍数）与 `op=widgets` 的
`timeline.beat_count` / `timeline.schedule_lag_ms`（钟自己的两个数）。占住那一段只有一件事：
`op=run_script` 里一句 `time.sleep(N)` —— 控制端口那条请求是在**窗口线程**上跑的，所以这与一次长导出
命令是同一件事（同一根线程、同一段墙钟），占住的那一段里节拍器一拍都不会响。占住多久由**两条独立读数**
交出来：脚本自己量出来的毫秒，加上那条请求自己的 `duration_ms`。

三条判据（每条都是一个纯函数：喂真读数必须绿，喂弄坏的读数必须红并点名它比的是哪两个数）：

1. **绝不连发**：放行之后没有任何一格超过 40 拍/秒（两个计数器各判一遍）。
2. **日程落后 <= 一格**：钟自己报的那一个数在任何一次读数里都不超过一格名义周期（33 ms）。
3. **世界落后 = 占住时长本身，而且此后不许被吃掉**：从"占住之前"到"放行那一刻"该走的拍数减去
   实际走的拍数 = 占住时长；放行之后 12 s 里这个落后**任何回落**都红（回落 = 用连发把丢掉的时间
   补回来 —— 这一半是**绝对**的：机器再忙也不会让落后变短，所以它抗负载）。

   落后的**增长**（"此后也不涨"）在这里只**记不判**：落后会长的唯一来源是"这一拍迟到到一整格以上、
   钟于是重锚并丢掉那笔欠账"，而迟到由机器的抖动决定 —— 那就是 ADR-0040 决定 5 说的"长括号的利率是
   机器抖动的普查，不是钟的性质"。实测：8 路并跑里 12 s 自己就长 490 ms（两个独立计数器同时长，而
   占住前那 4.1 s 本机只偷 0.9 ms），而"后来才抖起来"是**突发**的、没法由那一小段安静基线外推 ⇒
   拿带子判它就是判机器（§1.3 那条处置在这里连相对基线都站不住）。读数行里逐格印出来，谁要谁看。

反证那一份是 ADR-0040 §被否决的里"追补"那一档的对照读数（拍/秒 120~148、最长连发 47 个 <= 2 ms 的
间隔）：它必须红，而且要点名它比的是哪两个数（那一格的拍/秒对 40，以及观察窗末尾的落后对放行那一刻的落后）
—— "把丢掉的时间连发补回来"那两个签名（连发、落后回落）都落在**绝对**的那几半里，所以"不涨"降级成
读数之后这条反证照样红。

长括号（60 s / 100 s / 600 s）的**利率不在本模块里**：那是机器抖动的普查，不是钟的性质
（ADR-0040 决定 5）。这里只判放行之后那几秒的形状与那两格落后。
"""

import json
import os
import subprocess
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_92_control_port import Port           # noqa: E402 —— 既有那个起真窗口的 harness

import tmp_root                                 # noqa: E402

TMP = tmp_root.tmp_dir("t122-beat-clock-keeps-its-schedule")

#: 真显示那一档：常驻循环与"卡住窗口线程"都只有真窗口才有（离屏是空壳）。
DISPLAY_PLATFORM = "windows"

#: 常驻那一笔在相位读数里的**自己的名字**（产品那一侧同一组名字；判据按名字取，不按位置）。
RESIDENT_PHASE = "real_time_world_advance"

#: 名义节拍周期（30fps 的一拍）。期望值来自**定义**（1000/30），不从被测实现现读。
NOMINAL_BEATS_PER_S = 30.0
NOMINAL_MS = 1000.0 / NOMINAL_BEATS_PER_S
#: 一格 = 一格名义周期。日程落后超过它就意味着钟欠它自己的日程一整格，而那时它本该重锚到"现在"。
ONE_GRID_MS = 33
#: 放行之后没有任何一格超过 40 拍/秒（ADR-0040 决定 3）。加一拍余量给"这一格里正好跨过一拍"的边界。
MAX_RATE_PER_S = 40.0

#: 占住窗口线程的两档（毫秒）与放行之后的观察窗（秒）。
HOLD_TIERS_MS = (3000, 6000)
OBSERVATION_S = 12.0

#: 夹具：仓里那对单关节摆。这一票判的是"钟被卡住之后怎么回来"，不是资产（世界那一侧只要一直在走）。
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
PENDULUM_MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
PENDULUM_MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")

#: 占住那一条脚本自己报的毫秒落在这行上（判据读的就是它，不是从请求的时长里推的）。
HELD_MARK = "T122-HELD"

#: 站住的那一帧：0 就够（世界在这一帧上继续走，游标不许动）。
STAND_FRAME = 0

def the_premise_problems(reading):
    """这一档量到的是一台**在走**的钟吗：看基线那一段自己走了几拍/秒。空 = 这一档可以判。"""
    rate = reading["baseline_beats_per_s"]
    if rate >= MIN_BASELINE_BEATS_PER_S:
        return []
    return ["%s: the clock walked %.1f beat(s)/s over the %s s before the hold (the nominal rate is %.0f), so"
            " this bracket's wall clock is not the clock walking at all: 'the lag equals the occupied time'"
            " cannot be judged in this bracket"
            % (reading["label"], rate, round(reading["baseline_s"], 1), NOMINAL_BEATS_PER_S)]


def the_hold_band_ms(reading):
    """放行那一刻的落后允许比占住时长多多少（毫秒）：这一段自己的**服务时间** + 同一档的**基线**外推 + 绝对那一半。

    为什么这么凑："这一段"的墙钟 = 占住（那一段里钟一拍都走不了，已经算进占住时长）+ 那两条读数自己的
    往返 —— 那个往返是**量出来的**，不是猜的（窗口线程在答我们的话，钟可能少走几拍）。机器抖动的那一份
    由**同一档里占住之前**的差分基线外推；绝对的那一半（HOLD_BAND_MS）接"机器后来才抖起来"那一档。
    下限那一侧（世界不可能比被占住的时间少丢）见 SAMPLING_JITTER_BEATS。
    """
    scaled = abs(reading["baseline_drift_ms"]) * (reading["stretch_s"] / max(reading["baseline_s"], 1e-6))
    return max(HOLD_BAND_MS, scaled + reading["overhead_ms"] + SAMPLING_JITTER_BEATS * ONE_GRID_MS)


#: 一档括号的**器械前提**：基线那一段（占住之前静观 BASELINE_S）里钟真的走了几拍/秒。
#: 窗口不可见 / 世界不在游标上时，窗口自己会把常驻那一拍卸掉（那是产品的行为，由 test_114 判），
#: 这一档的墙钟于是不是钟走过的 —— "世界落后 = 占住时长本身"与"不涨"在这个括号里判不了。
#: 这一格进读数行、进那两条判据的前提；**它不判机器**（低于它只是"这一档没量到"，不是红）。
MIN_BASELINE_BEATS_PER_S = 10.0

#: "世界落后 = 占住时长本身"这一半的两端允许的**采样抖动**（拍）：两次读数的时刻各有几毫秒，中间正好
#: 跨过一拍就差一拍，两端各算一次 ⇒ 两拍（66 ms）。它只让这一半更抗负载，不给追补那一版让路。
SAMPLING_JITTER_BEATS = 2

#: 占住时长之外允许丢多少毫秒 —— **绝对**的那一半，接"机器后来才抖起来"那一档（见 the_hold_band_ms）。
HOLD_BAND_MS = 300.0

#: 占住之前先静观这么长一段（秒），用同一把采样尺子量这台机器自己在这一档里偷了多少拍。
BASELINE_S = 4.0

#: 读数行里"落后随时间"的那几格（秒，相对放行那一刻）。
LAG_EDGE_S = (0.25, 0.5, 1.0, 2.0, 4.0, 8.0, 12.0)

#: 放行之后判"拍/秒"的那些格子（秒，相对放行那一刻；每条边取最后一个不超过它的采样）。
#: 为什么按固定格子而不是"相邻两次采样"：一格里的拍数带着 ±1 拍的采样抖动（两次按需读数各自的时刻
#: 有几毫秒的出入），格子越窄这一拍占比越大 —— 0.1 s 的格子上，多算一拍就能把读数顶过 40 拍/秒。
BUCKET_EDGE_S = (0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0, 12.0)


#: 把几条判词接成一段（判据自己拼消息时用；放在这里是为了让"-"的写法只有一处）。
CHANNEL_SEP = chr(10)


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


# ------------------------------------------------------------------ 两条按需读数

def asked(port, payload):
    """一条按需读数 + 它自己的时刻。

    时刻由端口自己报的服务时长反推（收到答案的墙钟 - duration_ms）：两端对齐的方式只有这一份，
    与"以端口能给的最快速度采样"那一套读数同一把尺子。
    """
    sent = time.perf_counter()
    answer = port.ask_json(payload, read_timeout=900)
    received = time.perf_counter()
    duration_ms = float(answer.get("duration_ms") or 0.0)
    return {"answer": answer, "duration_ms": duration_ms, "sent": sent, "received": received,
            "round_trip_ms": (received - sent) * 1000.0,
            "at": received - duration_ms / 1000.0}


def beats_of(answer):
    """世界那一侧的拍数（相位那一格里**按名字**取的那一格）。取不到就是 -1（不许当成 0）。"""
    block = answer.get("phases")
    cell = (block or {}).get(RESIDENT_PHASE)
    calls = (cell or {}).get("calls")
    return int(calls) if isinstance(calls, int) and not isinstance(calls, bool) else -1


def timeline_of(answer):
    block = answer.get("widgets")
    cell = (block or {}).get("timeline")
    return cell if isinstance(cell, dict) else {}


def one_reading(port):
    """一次读数：相位那一笔 + 钟自己的两个数，各自带着端口自己报的时刻。"""
    phases = asked(port, {"op": "phases"})
    widgets = asked(port, {"op": "widgets"})
    block = timeline_of(widgets["answer"])
    clock = block.get("beat_count")
    lag = block.get("schedule_lag_ms")
    return {"resident": beats_of(phases["answer"]),
            "resident_at": phases["at"],
            "clock": int(clock) if isinstance(clock, int) and not isinstance(clock, bool) else -1,
            "clock_at": widgets["at"],
            "schedule_lag_ms": int(lag) if isinstance(lag, int) and not isinstance(lag, bool) else -1,
            #   这一条读数自己的两部分耗时：端口报的服务时长（窗口线程为我们花的时间）与客户端的往返
            #   （含端口那条取件流水）。判"世界落后 = 占住时长"时它们是**这一段里量到的**余量。
            "served_ms": phases["duration_ms"] + widgets["duration_ms"],
            "round_trip_ms": phases["round_trip_ms"] + widgets["round_trip_ms"]}


def machine_state():
    """这一段里机器上还跑着什么（名单与"谁在争用"同一族）。它是读数行的前提，不是判据。"""
    names = ("cl.exe", "link.exe", "cmake.exe", "ninja.exe", "msbuild.exe", "mise.exe",
             "mmdm.exe", "mmdm_gui.exe", "python.exe", "vctip.exe", "cvtres.exe")
    try:
        out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=300).stdout
    except (OSError, subprocess.SubprocessError) as exc:   # noqa: BLE001 —— 量不到就如实说量不到
        return {"error": "%s: %s" % (type(exc).__name__, exc)}
    counted = {}
    for line in (out or "").splitlines():
        name = line.split(",")[0].strip().strip('"').lower()
        if name:
            counted[name] = counted.get(name, 0) + 1
    return {name.split(".")[0]: counted.get(name, 0) for name in names}


# ------------------------------------------------------------------ 占住窗口线程

def hold_the_window_thread(port, hold_ms):
    """在窗口线程上占住 hold_ms 毫秒；脚本自己报它真的占了多久。-> 那次请求的读数

    这一条请求是在控制端口的**窗口线程**上跑的（它自己就是把这一段墙钟占住的那件事），所以下面那句
    sleep 与一次长导出命令同形：占住的那一段里节拍器一拍都不会响。答案里的 duration_ms 是**第二条**
    独立读数（端口自己量的这一条请求有多长），脚本印出来的那一行是第一条。
    """
    script = ("import time\n"
              "held = time.perf_counter()\n"
              "time.sleep(%.3f)\n"
              "print(%r + str(int((time.perf_counter() - held) * 1000.0)))\n"
              % (float(hold_ms) / 1000.0, HELD_MARK + " "))
    answer = port.ask_json({"op": "run_script", "script": "import mmdm\n" + script}, read_timeout=900)
    reported = None
    for line in (answer.get("text") or "").splitlines():
        stripped = line.strip()
        if stripped.startswith(HELD_MARK):
            try:
                reported = int(stripped[len(HELD_MARK):].strip())
            except ValueError:
                reported = None
    return {"answer": answer, "duration_ms": float(answer.get("duration_ms") or 0.0),
            "reported_ms": reported}


# ------------------------------------------------------------------ 一份读数 -> 判据要读的那几格

def buckets_of(samples, count_key, at_key, edges=BUCKET_EDGE_S):
    """把采样摊成"相对放行那一刻"的固定格子：走了几拍、这一格多长、每秒几拍。"""
    picks = []
    for edge in edges:
        pick = None
        for one in samples:
            if one[at_key] - samples[0][at_key] <= edge + 1e-9:
                pick = one
        if pick is None:
            break
        if picks and pick[count_key] <= picks[-1][1][count_key]:
            continue    # 这一条边与上一条边取到同一条采样：它算不出一格来
        picks.append((edge, pick))
    out = []
    for (_first, earlier), (second, later) in zip(picks, picks[1:]):
        span = later[at_key] - earlier[at_key]
        beats = later[count_key] - earlier[count_key]
        out.append({"window_s": [round(earlier[at_key] - samples[0][at_key], 3), round(second, 3)],
                    "span_s": span, "beats": beats, "rate": (beats / span) if span > 0 else None})
    return out


def largest_slot_jump(samples, count_key):
    """相邻两次读数之间最大的那一跳（拍）：一次连发在读数序列上就是这个形状。"""
    jumps = [later[count_key] - earlier[count_key] for earlier, later in zip(samples, samples[1:])]
    return max(jumps) if jumps else None


def lost_ms_of(earlier, later, count_key, at_key):
    """世界落后（毫秒）：这一段该走的拍数 - 实际走的拍数（换成年名周期的毫秒）。"""
    span = later[at_key] - earlier[at_key]
    expected = span * NOMINAL_BEATS_PER_S
    walked = later[count_key] - earlier[count_key]
    return (expected - walked) * NOMINAL_MS


def lag_edges_of(before, series, edges):
    """落后随时间的几格：每一条边取"最后一个不超过它的采样"，两个计数器各算一遍。"""
    out = []
    for edge in edges:
        pick = None
        for one in series:
            if one["resident_at"] - series[0]["resident_at"] <= edge + 1e-9:
                pick = one
        if pick is None:
            continue
        out.append({"t": edge,
                    "resident_ms": round(lost_ms_of(before, pick, "resident", "resident_at"), 1),
                    "clock_ms": round(lost_ms_of(before, pick, "clock", "clock_at"), 1)})
    return out


def judged_reading(label, hold_ms, before, release, samples, held, baseline=None):
    """这一次运行的读数 -> 判据要读的那几格（两个计数器各一格）。"""
    series = [release] + list(samples)
    at_the_release = {account: lost_ms_of(before, release, account, axis)
                      for account, axis in (("resident", "resident_at"), ("clock", "clock_at"))}
    at_the_end = {account: lost_ms_of(before, series[-1], account, axis)
                  for account, axis in (("resident", "resident_at"), ("clock", "clock_at"))}
    return {
        "label": label,
        "hold_ms": float(hold_ms),
        "held_ms": {"script": held["reported_ms"] if held["reported_ms"] is not None else -1,
                    "window": held["duration_ms"]},
        "buckets": {"resident": buckets_of(series, "resident", "resident_at"),
                    "clock": buckets_of(series, "clock", "clock_at")},
        "largest_slot_jump": {"resident": largest_slot_jump(series, "resident"),
                              "clock": largest_slot_jump(series, "clock")},
        "schedule_lag_max_ms": max([release["schedule_lag_ms"]] +
                                   [one["schedule_lag_ms"] for one in samples] + [-1]),
        "lost_ms": at_the_release,
        "lost_ms_at_the_end": at_the_end,
        "lag_edges": lag_edges_of(before, series, LAG_EDGE_S),
        "baseline_s": baseline["seconds"] if baseline else 0.0,
        "baseline_drift_ms": baseline["drift_ms"] if baseline else 0.0,
        "baseline_beats": baseline["beats"] if baseline else 0,
        "baseline_beats_per_s": baseline["beats_per_s"] if baseline else 0.0,
        "reading_release": {"resident": release["resident"], "clock": release["clock"]},
        "reading_end": {"resident": series[-1]["resident"], "clock": series[-1]["clock"]},
        #   "占住之前 -> 放行那一刻"这一段有多长（resident 那一条轴上量）与那两条读数自己的往返：
        #   the_hold_band_ms 用的是这两格（量到的，不是猜的）。
        "stretch_s": release["resident_at"] - before["resident_at"],
        "overhead_ms": before["round_trip_ms"] + release["round_trip_ms"],
        #   放行之后落后**长**了多少（毫秒 / 每秒）—— 只记不判的那一格（见模块 docstring 第 3 条）。
        #   两个计数器各算一遍；判据一个都不读它。
        "growth_ms": {account: at_the_end[account] - at_the_release[account] for account in at_the_end},
        "growth_per_s": {account: (at_the_end[account] - at_the_release[account]) /
                                  max(series[-1]["resident_at"] - release["resident_at"], 1e-6)
                         for account in at_the_end},
        "covered_s": series[-1]["resident_at"] - release["resident_at"],
        "samples": len(series),
    }


# ------------------------------------------------------------------ 纯判据

def the_hold_problems(reading):
    """这一次运行真的把窗口线程占住了多久：两条独立读数都要在、都要 >= 被请求的那一档。空 = 一致。"""
    problems = []
    hold = reading["hold_ms"]
    script = reading["held_ms"]["script"]
    window = reading["held_ms"]["window"]
    if script < 0:
        problems.append("%s: the holding script never reported its own milliseconds, so the occupancy of this"
                        " bracket is a guess" % reading["label"])
    elif script < hold:
        problems.append("%s: the holding script was asked for %.0f ms and reports %d ms: the window thread was"
                        " not held for the bracket it claims" % (reading["label"], hold, script))
    if window < hold:
        problems.append("%s: the request that held the window thread took %.0f ms as the port measured it,"
                        " while it was asked for %.0f ms" % (reading["label"], window, hold))
    if script >= 0 and window < script:
        problems.append("%s: the port measured the holding request at %.0f ms while the script inside it"
                        " measured %d ms: the answer cannot be shorter than the sleep it contains"
                        % (reading["label"], window, script))
    return problems


def beat_clock_problems(reading):
    """放行之后：没有一格超过 40 拍/秒、日程落后 <= 一格、世界落后 = 占住时长本身、而且此后不被吃掉。

    这几个数各钉一半，两个独立计数器各判一遍：
      * 每一格的拍/秒（这一格走了几拍 / 这一格多长，格子见 BUCKET_EDGE_S）对 40 拍/秒 —— **绝对**；
      * 钟自己报的日程落后对一格名义周期（33 ms）—— **绝对**（它按定义 <= 一格）；
      * 世界落后对**脚本自己报的**占住时长（两端各给 SAMPLING_JITTER_BEATS 拍，上限见 the_hold_band_ms）；
      * 放行之后 12 s 末尾的落后对放行那一刻的落后：**回落就红**（"被吃掉"）—— **绝对**，机器再忙也不会
        让落后变短。落后的**增长**不在这里判：它是机器抖动的普查（见模块 docstring 第 3 条），
        只在读数行里记。
    空 = 一致。
    """
    problems = []
    hold_ms = reading["held_ms"]["script"]
    band = the_hold_band_ms(reading)
    label = reading["label"]
    #   ---- 绝不连发：没有任何一格超过 40 拍/秒（加一拍余量给格里正好跨过一拍的边界）
    for account in ("resident", "clock"):
        slots = reading["buckets"][account]
        if not slots:
            problems.append("%s: the %s account has not one slot to judge right after the release, so this"
                            " criterion judged nothing" % (label, account))
            continue
        for bucket in slots:
            allowed = MAX_RATE_PER_S * bucket["span_s"] + 1.0
            if bucket["beats"] > allowed:
                problems.append("%s: the %s account walked %d beat(s) in the slot %s (%.3fs, %.1f beat/s) right"
                                " after the release while no slot may exceed %.0f beat/s: the clock is making up"
                                " the time it lost instead of carrying on"
                                % (label, account, bucket["beats"], bucket["window_s"], bucket["span_s"],
                                   bucket["rate"] if bucket["rate"] is not None else float("nan"),
                                   MAX_RATE_PER_S))
    #   ---- 日程落后 <= 一格（钟自己报的那一个数）
    if reading["schedule_lag_max_ms"] < 0:
        problems.append("%s: the timeline reading carries no schedule lag at all, so the clock's own promise is"
                        " not visible in this bracket" % label)
    elif reading["schedule_lag_max_ms"] > ONE_GRID_MS:
        problems.append("%s: the clock reports a schedule lag of %d ms while one nominal beat is %.0f ms: it owes"
                        " its own schedule more than one whole grid (at that point it has to re-anchor to now)"
                        % (label, reading["schedule_lag_max_ms"], NOMINAL_MS))
    #   ---- 世界落后 = 占住时长本身
    for account in ("resident", "clock"):
        lost = reading["lost_ms"][account]
        if lost < hold_ms - SAMPLING_JITTER_BEATS * ONE_GRID_MS:
            problems.append("%s: the world is %s ms behind right after the release while the window thread was"
                            " held %d ms (the %s account): less than the occupied time was lost"
                            % (label, round(lost, 1), hold_ms, account))
        elif lost > hold_ms + band:
            problems.append("%s: the world is %s ms behind right after the release while the window thread was"
                            " held %d ms (a band of %s ms around it is allowed; the %s account)"
                            % (label, round(lost, 1), hold_ms, round(band, 1), account))
        at_end = reading["lost_ms_at_the_end"][account]
        if at_end < reading["lost_ms"][account] - SAMPLING_JITTER_BEATS * ONE_GRID_MS:
            problems.append("%s: the world was %s ms behind right after the release and %s ms behind at the end"
                            " of the %.0fs window (the %s account): the lost time was eaten - the clock caught up"
                            " with the time it was held"
                            % (label, round(reading["lost_ms"][account], 1), round(at_end, 1),
                               reading["covered_s"], account))
    return problems


def the_catch_up_reading():
    """被否决的"追补"那一档的对照读数（ADR-0040 §被否决的）：拍/秒 120~148、1~2 秒抹平。

    这一份数**不是**本模块量出来的：它是那一条记录里的两个数（连发 120~148 拍/秒、最长连发 47 个
    <= 2 ms 的间隔）。这里按它们的**形状**搭出判据要读的那几格 —— 判据必须在这份读数上红并点名。
    落后那两格是它的定义：被占住的时间被连发抹平，所以观察窗末尾的落后回落到零附近。
    """
    hold_ms = 3000.0
    slots = ((0.0, 0.25, 148.0), (0.25, 0.5, 141.0), (0.5, 0.75, 133.0), (0.75, 1.0, 120.0))
    buckets = [{"window_s": [first, second], "span_s": second - first,
                "beats": int(round(rate * (second - first))), "rate": rate}
               for first, second, rate in slots]
    return {
        "label": "the catch-up version (ADR-0040: 120~148 beat/s right after the release, a run of 47 intervals"
                 " <= 2 ms)",
        "hold_ms": hold_ms,
        "held_ms": {"script": 3000, "window": 3222},
        "buckets": {"resident": [dict(one) for one in buckets], "clock": [dict(one) for one in buckets]},
        "largest_slot_jump": {"resident": 18, "clock": 18},
        "schedule_lag_max_ms": 0,
        "baseline_s": BASELINE_S,
        "baseline_drift_ms": 0.0,
        "baseline_beats": int(BASELINE_S * NOMINAL_BEATS_PER_S),
        "baseline_beats_per_s": NOMINAL_BEATS_PER_S,
        "lost_ms": {"resident": 3003.8, "clock": 3003.8},
        "lost_ms_at_the_end": {"resident": 12.0, "clock": 12.0},
        "lag_edges": [{"t": LAG_EDGE_S[-1], "resident_ms": 12.0, "clock_ms": 12.0}],
        "reading_release": {"resident": 8, "clock": 8},
        "reading_end": {"resident": 60, "clock": 60},
        #   它那一段里落后的增长是**负的**（丢掉的时间被连发抹平）：只记不判那一格照记。
        "growth_ms": {"resident": -2991.8, "clock": -2991.8},
        "growth_per_s": {"resident": -249.3, "clock": -249.3},
        "stretch_s": 3.05,
        "overhead_ms": 210.0,
        "covered_s": 12.0,
        "samples": 121,
    }


# ------------------------------------------------------------------ 这一台真窗口

class TheBeatClockKeepsItsScheduleTest(unittest.TestCase):
    """一台真显示窗口、一对夹具、两档占住：放行之后的形状与那两格落后。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.port = Port(label="t122-beat-clock", env={"QT_QPA_PLATFORM": DISPLAY_PLATFORM})
        if cls.port.port is None:
            raise AssertionError("the window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        for label, code in (("open_model", "mmdm.invoke_operator('open_model', path=%r)['data']" % PENDULUM_MODEL),
                            ("open_motion", "mmdm.invoke_operator('open_motion', path=%r)['data']" % PENDULUM_MOTION),
                            ("stand", "mmdm.invoke_operator('set_frame', frame=%d)['data']" % STAND_FRAME)):
            answer = cls.run_script(code)
            if not answer.get("ok"):
                raise AssertionError("%s did not run: %s" % (label, fold(json.dumps(answer))))
        cls.opened = cls.state()
        #   常驻那一拍装机之后钟才开始走：先等它真的走起来（这一段的读数不参与判据）。
        deadline = time.perf_counter() + 5.0
        first = one_reading(cls.port)
        while time.perf_counter() < deadline and first["resident"] <= 0:
            time.sleep(0.1)
            first = one_reading(cls.port)
        cls.warm = first
        cls.brackets = []
        for hold_ms in HOLD_TIERS_MS:
            cls.brackets.append(cls.one_bracket(hold_ms))
            print_reading(cls.brackets[-1])
        #   判不了的那几档（那一档里钟根本没在走）：读数行已经点名了原因，判据只落在量到了的档上。
        #   一档都量不到 ⇒ 这个模块什么都没判（那是红的，见下面那两条用例）。
        cls.dropped = {reading["label"]: " | ".join(the_premise_problems(reading))
                       for reading in cls.brackets if the_premise_problems(reading)}
        cls.judgeable = [reading for reading in cls.brackets if not the_premise_problems(reading)]

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    @classmethod
    def run_script(cls, code):
        return cls.port.ask_json({"op": "run_script", "script": "import mmdm\n" + code}, read_timeout=900)

    @classmethod
    def state(cls):
        return cls.run_script("mmdm.invoke_operator('state')['data']").get("state") or {}

    @classmethod
    def sample_for(cls, seconds, start=None):
        """按这一档的采样尺子连采一段：最后一条就是"这一段末尾"的那次读数。"""
        first = start if start is not None else one_reading(cls.port)
        samples = [first]
        deadline = first["resident_at"] + seconds
        while True:
            one = one_reading(cls.port)
            samples.append(one)
            if one["resident_at"] >= deadline:
                return samples

    @classmethod
    def revive_the_resident_beat(cls):
        """让窗口自己重判一次"常驻那一拍该不该装"：一次会话上的动作就会走到那一处（产品的 sync_resident_beat）。

        窗口不可见 / 世界不在游标上时，窗口把常驻那一拍卸掉 —— 那时钟不走，而这一档的墙钟就不是
        钟走过的。这不是产品缺陷（那一条由 test_114 判），是这一档没量到：叫一声让窗口重判，
        再量一档。
        """
        return cls.run_script("mmdm.invoke_operator('set_frame', frame=%d)['data']" % STAND_FRAME)

    @classmethod
    def one_bracket(cls, hold_ms, attempts=2):
        """一档占住：基线 / 占住之前 / 放行那一刻 / 放行之后 OBSERVATION_S 的采样。前提不满足就再量一档。"""
        reading = None
        for attempt in range(1, attempts + 1):
            reading = cls.one_attempt(hold_ms)
            problems = the_premise_problems(reading)
            if not problems:
                return reading
            print("[T122] %s attempt %d measured no walking clock: %s"
                  % (reading["label"], attempt, " | ".join(problems)))
            if attempt < attempts:
                cls.revive_the_resident_beat()
                time.sleep(1.0)
        return reading

    @classmethod
    def one_attempt(cls, hold_ms):
        """一档占住的**一次**尝试（基线 + 三段读数）。"""
        machine_before = machine_state()
        #   基线：机器自己在**这一档**里偷了几拍（同一把采样尺子）。它是"放行之后落后会不会继续长"
        #   那一条的差分对照 —— 不量它的话，一趟并发跑的括号会把机器的抖动判到钟头上。
        baseline_start = one_reading(cls.port)
        baseline_series = cls.sample_for(BASELINE_S, baseline_start)
        baseline_span = baseline_series[-1]["resident_at"] - baseline_start["resident_at"]
        baseline_beats = baseline_series[-1]["resident"] - baseline_start["resident"]
        baseline = {"seconds": baseline_span,
                    "drift_ms": max(abs(lost_ms_of(baseline_start, baseline_series[-1], "resident",
                                                   "resident_at")),
                                    abs(lost_ms_of(baseline_start, baseline_series[-1], "clock",
                                                   "clock_at"))),
                    "beats": baseline_beats,
                    "beats_per_s": (baseline_beats / baseline_span) if baseline_span > 0 else 0.0}
        before = one_reading(cls.port)
        held = hold_the_window_thread(cls.port, hold_ms)
        release = one_reading(cls.port)
        samples = []
        deadline = release["resident_at"] + OBSERVATION_S
        while True:
            one = one_reading(cls.port)
            samples.append(one)
            if one["resident_at"] >= deadline:
                break
        machine_after = machine_state()
        reading = judged_reading("the %.1fs hold" % (hold_ms / 1000.0), hold_ms, before, release, samples,
                                held, baseline)
        reading["machine_before"] = machine_before
        reading["machine_after"] = machine_after
        reading["hold_text"] = fold(held["answer"].get("text"), 200)
        return reading

    # ---- 前提：这一次运行真的占住了窗口线程，而且占住之前钟真的在走

    def test_the_instrument_really_held_the_window_thread(self):
        problems = []
        if self.opened.get("has_model") is not True:
            problems.append("the session carries no model, so there is no world to hold: %s"
                            % fold(json.dumps(self.opened, sort_keys=True)))
        if self.opened.get("preview") != "real-time":
            problems.append("the window did not open in the real-time preview (it reads %r): this whole module"
                            " judges the copy whose beats carry the world" % self.opened.get("preview"))
        if self.warm["resident"] <= 0:
            problems.append("not one beat was recorded before the first hold (%s): there is nothing to hold"
                            % json.dumps(self.warm))
        for reading in self.brackets:
            problems.extend(the_hold_problems(reading))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_instrument_measured_a_walking_clock_in_at_least_one_tier(self):
        """至少有一档量到了一台**在走**的钟：一档都量不到 ⇒ 这个模块什么都没判（红）。

        这是**器械的前提**，不是判机器的判据：窗口不可见 / 世界不在游标上时，窗口自己会把常驻那一拍
        卸掉（那是产品的行为，由 test_114 判），那一档的墙钟就不是钟走过的 —— 那种档在上面被点名、
        不参与判据；但**两档都**量不到就说明这个模块什么都没判，那就必须是红的（守卫不许是空的）。
        """
        self.assertTrue(self.judgeable,
                        "not one tier measured a walking clock, so this module judged nothing: %s"
                        % json.dumps(self.dropped, ensure_ascii=False))
        if self.dropped:
            print("[T122] tier(s) whose wall clock was not the clock walking (they are not judged): %s"
                  % json.dumps(self.dropped, ensure_ascii=False))

    # ---- 判据：绝不连发 / 日程落后 <= 一格 / 世界落后 = 占住时长本身

    def a_judgeable_reading(self):
        """量到了的那一档的一份可改写的拷贝（反证臂要在真读数上动一格）。"""
        self.assertTrue(self.judgeable, "no tier measured a walking clock, so there is nothing to feed back: %s"
                        % json.dumps(self.dropped, ensure_ascii=False))
        return json.loads(json.dumps({key: value for key, value in self.judgeable[0].items()
                                      if key not in ("machine_before", "machine_after")}))

    def test_the_beat_clock_keeps_its_schedule_after_the_window_thread_was_held(self):
        self.assertTrue(self.judgeable, "not one tier measured a walking clock, so nothing was judged: %s"
                        % json.dumps(self.dropped, ensure_ascii=False))
        problems = []
        for reading in self.judgeable:
            problems.extend(beat_clock_problems(reading))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_clock_that_bursts_after_the_release_turns_that_criterion_red(self):
        for reading in self.judgeable:
            control = beat_clock_problems(reading)
            self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        #   ---- 反证甲：喂"追补"那一档的对照读数（拍/秒 120~148 + 被抹平的落后）
        catch_up = the_catch_up_reading()
        problems = beat_clock_problems(catch_up)
        self.assertTrue(problems, "a clock that bursts at 120~148 beat/s right after the release is still judged"
                                  " as fine")
        joined = "\n".join(problems)
        self.assertIn("148.0 beat/s", joined, joined)
        self.assertIn("%.0f beat/s" % MAX_RATE_PER_S, joined, joined)
        self.assertIn("eaten", joined, joined)
        self.assertIn("3003.8", joined, joined)
        self.assertIn("12.0", joined, joined)
        #   ---- 反证乙：只把真读数里**放行之后的第一格**换成连发那一档（其余一个字不动）
        fresh = self.a_judgeable_reading()
        fresh["buckets"]["resident"][0] = {"window_s": [0.0, 0.25], "span_s": 0.25, "beats": 37,
                                           "rate": 148.0}
        problems = beat_clock_problems(fresh)
        self.assertTrue(problems, "one slot that walked 37 beat(s) in 0.25s is still judged as fine")
        self.assertIn("148.0 beat/s", "\n".join(problems))
        #   ---- 反证丙：把落后那一格换成"被吃掉"那一版（放行那一刻 3000 ms，12 s 末尾 12 ms）
        fresh = self.a_judgeable_reading()
        fresh["lost_ms_at_the_end"] = {"resident": 12.0, "clock": 12.0}
        problems = beat_clock_problems(fresh)
        self.assertTrue(problems, "a world whose lag shrank to 12 ms by the end of the window is still judged as"
                                  " fine")
        self.assertIn("eaten", "\n".join(problems))
        #   ---- 反证丁：钟欠它自己日程一格以上（日程落后那一格换成 500 ms）
        fresh = self.a_judgeable_reading()
        fresh["schedule_lag_max_ms"] = 500
        problems = beat_clock_problems(fresh)
        self.assertTrue(problems, "a clock that owes its own schedule 500 ms is still judged as fine")
        self.assertIn("500", "\n".join(problems))

        #   ---- 反证戊：放行那一刻世界丢掉的远多于被占住的时间（那一格换成占住时长 + 10 s）
        fresh = self.a_judgeable_reading()
        ten_more = fresh["hold_ms"] + 10000.0
        fresh["lost_ms"] = {"resident": ten_more, "clock": ten_more}
        fresh["lost_ms_at_the_end"] = {"resident": ten_more + 5.0, "clock": ten_more + 5.0}
        problems = beat_clock_problems(fresh)
        joined = CHANNEL_SEP.join(problems)
        self.assertTrue(problems, "a world that lost ten seconds more than the occupied time is still judged"
                                  " as fine")
        self.assertIn("13000", joined, joined)
        self.assertIn("3000", joined, joined)
        self.assertNotIn("eaten", joined, joined)

    def test_the_growth_of_the_lag_is_a_reading_and_not_a_criterion(self):
        """落后"会长"这一格是**读数**（只记不判）：给它一个巨大的增长，判据也不许红 —— 那一格判的是机器。

        为什么这条边界要写出来：8 路并跑里 12 s 自己就长 490 ms（两个独立计数器同时长，而占住前那
        4.1 s 本机只偷 0.9 ms），而"后来才抖起来"是突发的 —— 拿带子判它就是判机器（§1.3 那条处置在这里
        连相对基线都站不住）。铁的一面仍在：**回落**（被吃掉）是绝对的。
        """
        for reading in self.judgeable:
            self.assertIn("resident", reading["growth_ms"])
            self.assertIn("clock", reading["growth_per_s"])
        fresh = self.a_judgeable_reading()
        fresh["growth_ms"] = {"resident": 5000.0, "clock": 5000.0}
        fresh["growth_per_s"] = {"resident": 416.7, "clock": 416.7}
        self.assertEqual(beat_clock_problems(fresh), [],
                         "a bracket whose lag grew by 5 s is red on a cell that is a reading, not a criterion:"
                         " that cell is the machine's own jitter, not the clock")
        fresh["lost_ms_at_the_end"] = {"resident": 12.0, "clock": 12.0}
        self.assertTrue(beat_clock_problems(fresh),
                        "the same bracket with the lost time eaten is still judged as fine")

    def test_a_hold_that_never_did_hold_turns_the_premise_red(self):
        reading = self.a_judgeable_reading()
        control = the_hold_problems(reading)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        never = json.loads(json.dumps({key: value for key, value in reading.items()
                                       if key not in ("machine_before", "machine_after")}))
        never["held_ms"] = {"script": 40, "window": 41}
        problems = the_hold_problems(never)
        self.assertTrue(problems, "a bracket whose script slept 40 ms while the tier is %.0f ms is still judged"
                                  " as a hold" % reading["hold_ms"])
        self.assertIn("40", "\n".join(problems))


# ------------------------------------------------------------------ 读数行

def print_reading(reading):
    """这一次运行的那几行原始读数（人读那一份）：拍/秒桶、落后随时间、最大槽跳变、窗口自报的占住时长。"""
    print("[T122] %s: the holding script reports %s ms, the request itself took %s ms (the port's own measure);"
          " %d sample(s) over %.2fs"
          % (reading["label"], reading["held_ms"]["script"], round(reading["held_ms"]["window"], 1),
             reading["samples"], reading["covered_s"]))
    for account in ("resident", "clock"):
        buckets = reading["buckets"][account]
        worst = max(buckets, key=lambda one: (one["rate"] or 0.0)) if buckets else None
        biggest = reading["largest_slot_jump"][account]
        print("[T122]   %s: the first 8 slots after the release: %s"
              % (account, " ".join("%.2f-%.2fs:%d/%.1f" % (one["window_s"][0], one["window_s"][1], one["beats"],
                                                           one["rate"] or 0.0) for one in buckets[:8])))
        print("[T122]   %s: the worst slot %s -> %s beat(s) %.1f beat/s; the biggest slot jump %s beat(s);"
              " the schedule lag never exceeded %d ms (one grid is %.1f ms)"
              % (account, worst["window_s"] if worst else "-",
                 worst["beats"] if worst else "-", (worst["rate"] or 0.0) if worst else 0.0, biggest,
                 reading["schedule_lag_max_ms"], NOMINAL_MS))
        print("[T122]   %s: the world's lag right after the release %s ms -> at the end of the window %s ms"
              % (account, round(reading["lost_ms"][account], 1),
                 round(reading["lost_ms_at_the_end"][account], 1)))
    print("[T122]   before the hold, over %s s: the clock walked %d beat(s) = %s/s (the nominal rate is %.0f;"
          " below %.0f the bracket is not judged), and this machine's own drift was %s ms (the differential"
          " baseline for the release reading)"
          % (round(reading["baseline_s"], 1), reading["baseline_beats"],
             round(reading["baseline_beats_per_s"], 1), NOMINAL_BEATS_PER_S, MIN_BASELINE_BEATS_PER_S,
             round(reading["baseline_drift_ms"], 1)))
    print("[T122]   the lag's growth over the %.2fs window -- a READING, not a criterion (the machine's own"
          " jitter; see the module docstring): resident %+s ms (%+s ms/s), clock %+s ms (%+s ms/s)"
          % (reading["covered_s"],
             round(reading["growth_ms"]["resident"], 1), round(reading["growth_per_s"]["resident"], 1),
             round(reading["growth_ms"]["clock"], 1), round(reading["growth_per_s"]["clock"], 1)))
    print("[T122]   the world's lag over time (seconds after the release -> resident/clock ms): %s"
          % " ".join("%.2fs:%s/%s" % (one["t"], one["resident_ms"], one["clock_ms"])
                     for one in reading["lag_edges"]))
    print("[T122]   the machine while this bracket ran: %s -> %s"
          % (json.dumps(reading["machine_before"], sort_keys=True),
             json.dumps(reading["machine_after"], sort_keys=True)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
