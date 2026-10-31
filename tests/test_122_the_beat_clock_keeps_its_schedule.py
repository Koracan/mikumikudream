#!/usr/bin/env python3
"""第四刀（票 07）：删掉的 lag 增长一条原来是"这是读数不是判据"的自述，它只判读数的两个键名；重新立的条件：增长进了答案里的一格。"""
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。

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

from control_port_support import ask_the_wire, run_code       # noqa: E402
from door_support import door_script            # noqa: E402
from test_92_control_port import Port           # noqa: E402

import tmp_root                                 # noqa: E402

TMP = tmp_root.tmp_dir("t122-beat-clock-keeps-its-schedule")

# 常驻循环与卡住窗口线程只有真窗口才有，离屏是空壳
DISPLAY_PLATFORM = "windows"

RESIDENT_PHASE = "real_time_world_advance"

# 名义节拍 = 1000/30 ms，期望值来自定义，不从被测实现读
NOMINAL_BEATS_PER_S = 30.0
NOMINAL_MS = 1000.0 / NOMINAL_BEATS_PER_S
ONE_GRID_MS = 33
MAX_RATE_PER_S = 40.0

HOLD_TIERS_MS = (3000, 6000)
OBSERVATION_S = 12.0

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
PENDULUM_MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
PENDULUM_MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")

# 占住时长读脚本自己放进 result 的那一格，不从往返时长里推

STAND_FRAME = 0
#   读数取样的时刻由宿主自己那一侧记下：这条判据量的是相隔两拍的时间差，而一条往返里有半拍是端口的轮询，
#   拿客户端发出那一刻当读数时刻会让每一段跨度都少算一次轮询。
PHASES_AT_ITS_OWN_INSTANT = ("import time\n"
                             "import mmdm\n"
                             "taken = time.perf_counter()\n"
                             "result = {'taken': taken, 'table': mmdm.execute_operator('phases')['data']}\n")
WIDGETS_AT_ITS_OWN_INSTANT = ("import time\n"
                              "import mmdm\n"
                              "taken = time.perf_counter()\n"
                              "result = {'taken': taken, 'table': mmdm.invoke_operator('widgets')['data']}\n")
READ_PHASES = PHASES_AT_ITS_OWN_INSTANT
READ_STATE = "import mmdm\nresult = mmdm.invoke_operator('state')['data']\n"
READ_WIDGETS = WIDGETS_AT_ITS_OWN_INSTANT

def the_premise_problems(reading):
    rate = reading["baseline_beats_per_s"]
    if rate >= MIN_BASELINE_BEATS_PER_S:
        return []
    return ["%s: the clock walked %.1f beat(s)/s over the %s s before the hold (the nominal rate is %.0f), so"
            " this bracket's wall clock is not the clock walking at all: 'the lag equals the occupied time'"
            " cannot be judged in this bracket"
            % (reading["label"], rate, round(reading["baseline_s"], 1), NOMINAL_BEATS_PER_S)]



MIN_BASELINE_BEATS_PER_S = 10.0

# 两端各算一次采样抖动，允许两拍（66 ms）
SAMPLING_JITTER_BEATS = 2

BASELINE_S = 4.0

LAG_EDGE_S = (0.25, 0.5, 1.0, 2.0, 4.0, 8.0, 12.0)

BUCKET_EDGE_S = (0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0, 12.0)



def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]



def asked(port, code, what):
    sent = time.perf_counter()
    answer = run_code(port, code)
    received = time.perf_counter()
    if answer.get("status") != "ok":
        raise AssertionError("%s did not run: %s" % (what, fold(answer.get("message"))))
    return {"answer": answer, "round_trip_ms": (received - sent) * 1000.0}


def taken_of(answer):
    value = (answer.get("result") or {}).get("taken")
    return float(value) if isinstance(value, float) or isinstance(value, int) else -1.0


def beats_of(answer):
    block = (answer.get("result") or {}).get("table")
    cell = (block or {}).get(RESIDENT_PHASE) if isinstance(block, dict) else None
    calls = (cell or {}).get("calls")
    return int(calls) if isinstance(calls, int) and not isinstance(calls, bool) else -1


def timeline_of(answer):
    block = (answer.get("result") or {}).get("table")
    cell = (block or {}).get("time_view") if isinstance(block, dict) else None
    return cell if isinstance(cell, dict) else {}


def one_reading(port):
    phases = asked(port.port, READ_PHASES, "the phase table")
    widgets = asked(port.port, READ_WIDGETS, "the live widget reading")
    block = timeline_of(widgets["answer"])
    clock = block.get("beat_count")
    lag = block.get("schedule_lag_ms")
    resident_at = taken_of(phases["answer"])
    clock_at = taken_of(widgets["answer"])
    if resident_at < 0.0 or clock_at < 0.0:
        raise AssertionError("a reading came back without the instant it was taken at: %r / %r"
                             % (phases["answer"].get("result"), widgets["answer"].get("result")))
    return {"resident": beats_of(phases["answer"]),
            "resident_at": resident_at,
            "clock": int(clock) if isinstance(clock, int) and not isinstance(clock, bool) else -1,
            "clock_at": clock_at,
            "schedule_lag_ms": int(lag) if isinstance(lag, int) and not isinstance(lag, bool) else -1,
            "round_trip_ms": phases["round_trip_ms"] + widgets["round_trip_ms"]}


def machine_state():
    names = ("cl.exe", "link.exe", "cmake.exe", "ninja.exe", "msbuild.exe", "mise.exe",
             "mmdm.exe", "mmdm_gui.exe", "python.exe", "vctip.exe", "cvtres.exe")
    try:
        out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True,
                             encoding="utf-8", errors="replace").stdout
    except (OSError, subprocess.SubprocessError) as exc:   # noqa: BLE001
        return {"error": "%s: %s" % (type(exc).__name__, exc)}
    counted = {}
    for line in (out or "").splitlines():
        name = line.split(",")[0].strip().strip('"').lower()
        if name:
            counted[name] = counted.get(name, 0) + 1
    return {name.split(".")[0]: counted.get(name, 0) for name in names}



def holding_request(hold_ms):
    script = ("import time\n"
              "held = time.perf_counter()\n"
              "time.sleep(%.3f)\n"
              "result['held_ms'] = int((time.perf_counter() - held) * 1000.0)\n"
              % (float(hold_ms) / 1000.0,))
    return {"type": "run_script", "code": "import mmdm\n" + script}


def hold_the_window_thread(port, hold_ms):
    #   占住的那一段由客户端这一侧的往返量：新形状的答案里没有"这条请求跑了多久"这一格。
    sent = time.perf_counter()
    answer = ask_the_wire(port.port, holding_request(hold_ms))
    round_trip_ms = (time.perf_counter() - sent) * 1000.0
    reported = (answer.get("result") or {}).get("held_ms")
    return {"answer": answer, "window_ms": round_trip_ms,
            "reported_ms": int(reported) if isinstance(reported, int) else None}



def buckets_of(samples, count_key, at_key, edges=BUCKET_EDGE_S):
    picks = []
    for edge in edges:
        pick = None
        for one in samples:
            if one[at_key] - samples[0][at_key] <= edge + 1e-9:
                pick = one
        if pick is None:
            break
        if picks and pick[count_key] <= picks[-1][1][count_key]:
            continue
        picks.append((edge, pick))
    out = []
    for (_first, earlier), (second, later) in zip(picks, picks[1:]):
        span = later[at_key] - earlier[at_key]
        beats = later[count_key] - earlier[count_key]
        out.append({"window_s": [round(earlier[at_key] - samples[0][at_key], 3), round(second, 3)],
                    "span_s": span, "beats": beats, "rate": (beats / span) if span > 0 else None})
    return out


def largest_slot_jump(samples, count_key):
    jumps = [later[count_key] - earlier[count_key] for earlier, later in zip(samples, samples[1:])]
    return max(jumps) if jumps else None


def lost_ms_of(earlier, later, count_key, at_key):
    span = later[at_key] - earlier[at_key]
    expected = span * NOMINAL_BEATS_PER_S
    walked = later[count_key] - earlier[count_key]
    return (expected - walked) * NOMINAL_MS


def lag_edges_of(before, series, edges):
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
    series = [release] + list(samples)
    at_the_release = {account: lost_ms_of(before, release, account, axis)
                      for account, axis in (("resident", "resident_at"), ("clock", "clock_at"))}
    at_the_end = {account: lost_ms_of(before, series[-1], account, axis)
                  for account, axis in (("resident", "resident_at"), ("clock", "clock_at"))}
    return {
        "label": label,
        "hold_ms": float(hold_ms),
        "held_ms": {"script": held["reported_ms"] if held["reported_ms"] is not None else -1,
                    "window": held["window_ms"]},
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
        "stretch_s": release["resident_at"] - before["resident_at"],
        "overhead_ms": before["round_trip_ms"] + release["round_trip_ms"],
        "growth_ms": {account: at_the_end[account] - at_the_release[account] for account in at_the_end},
        "growth_per_s": {account: (at_the_end[account] - at_the_release[account]) /
                                  max(series[-1]["resident_at"] - release["resident_at"], 1e-6)
                         for account in at_the_end},
        "covered_s": series[-1]["resident_at"] - release["resident_at"],
        "samples": len(series),
    }



def the_hold_problems(reading):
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
        problems.append("%s: the round trip that held the window thread took %.0f ms as this reading"
                        " measured it, while it was asked for %.0f ms" % (reading["label"], window, hold))
    if script >= 0 and window < script:
        problems.append("%s: the round trip around the holding request took %.0f ms while the script inside"
                        " it measured %d ms: the answer cannot be shorter than the sleep it contains"
                        % (reading["label"], window, script))
    return problems


def beat_clock_problems(reading):
    problems = []
    hold_ms = reading["held_ms"]["script"]
    label = reading["label"]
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
    if reading["schedule_lag_max_ms"] < 0:
        problems.append("%s: the timeline reading carries no schedule lag at all, so the clock's own promise is"
                        " not visible in this bracket" % label)
    elif reading["schedule_lag_max_ms"] > ONE_GRID_MS:
        problems.append("%s: the clock reports a schedule lag of %d ms while one nominal beat is %.0f ms: it owes"
                        " its own schedule more than one whole grid (at that point it has to re-anchor to now)"
                        % (label, reading["schedule_lag_max_ms"], NOMINAL_MS))
    for account in ("resident", "clock"):
        lost = reading["lost_ms"][account]
        if lost < hold_ms - SAMPLING_JITTER_BEATS * ONE_GRID_MS:
            problems.append("%s: the world is %s ms behind right after the release while the window thread was"
                            " held %d ms (the %s account): less than the occupied time was lost"
                            % (label, round(lost, 1), hold_ms, account))
        at_end = reading["lost_ms_at_the_end"][account]
        if at_end < reading["lost_ms"][account] - SAMPLING_JITTER_BEATS * ONE_GRID_MS:
            problems.append("%s: the world was %s ms behind right after the release and %s ms behind at the end"
                            " of the %.0fs window (the %s account): the lost time was eaten - the clock caught up"
                            " with the time it was held"
                            % (label, round(reading["lost_ms"][account], 1), round(at_end, 1),
                               reading["covered_s"], account))
    return problems


def the_catch_up_reading():
    hold_ms = 3000.0
    slots = ((0.0, 0.25, 148.0), (0.25, 0.5, 141.0), (0.5, 0.75, 133.0), (0.75, 1.0, 120.0))
    buckets = [{"window_s": [first, second], "span_s": second - first,
                "beats": int(round(rate * (second - first))), "rate": rate}
               for first, second, rate in slots]
    return {
        "label": "the catch-up version (120~148 beat/s right after the release, a run of 47 intervals"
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
        "growth_ms": {"resident": -2991.8, "clock": -2991.8},
        "growth_per_s": {"resident": -249.3, "clock": -249.3},
        "stretch_s": 3.05,
        "overhead_ms": 210.0,
        "covered_s": 12.0,
        "samples": 121,
    }



class TheBeatClockKeepsItsScheduleTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.port = Port(label="t122-beat-clock", env={"QT_QPA_PLATFORM": DISPLAY_PLATFORM})
        if cls.port.port is None:
            raise AssertionError("the window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        for label, code in (("the door", door_script(PENDULUM_MODEL, PENDULUM_MOTION)),
                            ("stand", "mmdm.invoke_operator('set_frame', frame=%d)['data']" % STAND_FRAME)):
            answer = cls.run_script(code)
            if answer.get("status") != "ok":
                raise AssertionError("%s did not run: %s" % (label, fold(json.dumps(answer))))
        cls.opened = cls.state()
        first = one_reading(cls.port)
        while first["resident"] <= 0:
            first = one_reading(cls.port)
        cls.warm = first
        cls.brackets = []
        for hold_ms in HOLD_TIERS_MS:
            cls.brackets.append(cls.one_bracket(hold_ms))
            print_reading(cls.brackets[-1])
        cls.dropped = {reading["label"]: " | ".join(the_premise_problems(reading))
                       for reading in cls.brackets if the_premise_problems(reading)}
        cls.judgeable = [reading for reading in cls.brackets if not the_premise_problems(reading)]

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    @classmethod
    def run_script(cls, code):
        return run_code(cls.port.port, "import mmdm\n" + code)

    @classmethod
    def state(cls):
        answer = run_code(cls.port.port, READ_STATE)
        if answer.get("status") != "ok":
            raise AssertionError("the state reading did not run: %s" % fold(answer.get("message")))
        block = answer.get("result")
        return block if isinstance(block, dict) else {}

    @classmethod
    def sample_for(cls, seconds, start=None):
        first = start if start is not None else one_reading(cls.port)
        samples = [first]
        deadline = first["resident_at"] + seconds
        while True:
            one = one_reading(cls.port)
            samples.append(one)
            if one["resident_at"] >= deadline:
                return samples

    @classmethod
    def one_bracket(cls, hold_ms):
        reading = cls.one_attempt(hold_ms)
        problems = the_premise_problems(reading)
        if problems:
            print("[T122] %s measured no walking clock (this tier is named and not judged): %s"
                  % (reading["label"], " | ".join(problems)))
        return reading

    @classmethod
    def one_attempt(cls, hold_ms):
        machine_before = machine_state()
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
        reading["hold_text"] = fold(held["answer"].get("stdout"), 200)
        return reading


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
        self.assertTrue(self.judgeable,
                        "not one tier measured a walking clock, so this module judged nothing: %s"
                        % json.dumps(self.dropped, ensure_ascii=False))
        if self.dropped:
            print("[T122] tier(s) whose wall clock was not the clock walking (they are not judged): %s"
                  % json.dumps(self.dropped, ensure_ascii=False))


    def a_judgeable_reading(self):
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
        fresh = self.a_judgeable_reading()
        fresh["buckets"]["resident"][0] = {"window_s": [0.0, 0.25], "span_s": 0.25, "beats": 37,
                                           "rate": 148.0}
        problems = beat_clock_problems(fresh)
        self.assertTrue(problems, "one slot that walked 37 beat(s) in 0.25s is still judged as fine")
        self.assertIn("148.0 beat/s", "\n".join(problems))
        fresh = self.a_judgeable_reading()
        fresh["lost_ms_at_the_end"] = {"resident": 12.0, "clock": 12.0}
        problems = beat_clock_problems(fresh)
        self.assertTrue(problems, "a world whose lag shrank to 12 ms by the end of the window is still judged as"
                                  " fine")
        self.assertIn("eaten", "\n".join(problems))
        fresh = self.a_judgeable_reading()
        fresh["schedule_lag_max_ms"] = 500
        problems = beat_clock_problems(fresh)
        self.assertTrue(problems, "a clock that owes its own schedule 500 ms is still judged as fine")
        self.assertIn("500", "\n".join(problems))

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



def print_reading(reading):
    print("[T122] %s: the holding script reports %s ms, the round trip around it took %s ms;"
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
