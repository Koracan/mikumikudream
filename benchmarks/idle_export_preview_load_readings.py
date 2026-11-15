#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Three load readings on one idle export preview: skipped beats, one widget refresh, one call's assemblies.

All three are taken on the same real window, in the same session, on the same fixed point: the fixture model and
the fixture motion that every bench item in this tree loads through the same door, in the export preview, with no
pointer, key or operator input between the readings. The identity cells name the model and the motion (path, bytes,
sha256), the verbatim commands, the preview, the frames the world stands on and the window binary the reading
came from (that binary's sha256 is one premise of the run's header, and is not copied here a second time).

The first reading brackets a span of no input. The phase table is read, the window's own beat clock is read, the
bench waits STANDSTILL_SECONDS, and both are read again. The reading is the delta of the skipped beats next to the
delta of the window's own beat count, with the deltas of assembly, hand-over and world advance beside them. The clock
is read through beat_viewport, the one operator that asks for the picture now: it pumps one beat of its own, so one such
pump falls on each side of the phase bracket and both deltas count the same span.

The second reading calls refresh_widgets a few times inside one script and times every call with the script's own
clock. Between calls it reads the phase table, so every sample carries the assemblies that refresh did or did not
cause; a refresh writes this window's widgets and walks no beat, so its hand-over and skipped cells are recorded
where they are (zero) rather than as the one beat such a call used to kick. The caller's round trip of that whole
request is a separate cell, not one of the per-call numbers.

The third reading brackets each call between two phase reads inside one script. A script runs synchronously on the
window's thread, so no beat of the window's own clock can fire inside a bracket: the assembly delta is the call's
own. The calls are a few that write the session (the frame family and the selection) next to one that reads and
asks for the picture.

Nothing here is a criterion. There is no threshold, no stored baseline and no comparison with another run; nothing
goes red for being slow. Every number is recorded and the reader applies whatever target they hold. The door's
nesting depth is not one of the cells a script can read - only a listener registered inside the process sees it -
so each call is recorded with the name and the surface its own answer came back with, and nothing is invented for
depth.
"""
import hashlib
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, ROOT, os.path.join(ROOT, "tests"), os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_port_support import MODEL as FIXTURE_MODEL, MOTION as FIXTURE_MOTION  # noqa: E402 -- the fixture: one implementation
from gui_shell_support import gui_environment                     # noqa: E402 -- which window binary: one implementation
from control_port_support import (  # noqa: E402 -- starting the window / sending one request: one implementation
    Port,
    a_run_request,
    ask_the_wire,
    run_code,
)

from door import door_script  # noqa: E402 -- the opening calls: one implementation
from registry import bench_item  # noqa: E402 -- the item declaration: one implementation

MODULE = os.path.splitext(os.path.basename(__file__))[0]

#: The one request this item declares and sends verbatim for its two standstill phase snapshots.
PHASES_CODE = "import mmdm\nresult = mmdm.invoke_operator('phases')['data']"
COMMAND = ('{"type": "run_script", "code": "import mmdm\\n'
           'result = mmdm.invoke_operator(\'phases\')[\'data\']"}')

#: The preview these readings are about. It is stated, not inherited: a host with a real display starts its
#: session in the other preview, so the reading would otherwise depend on which plugin built the window.
PREVIEW = "export"

#: The session the readings are taken on: the fixture model and motion, loaded through the door every item uses.
LOAD_COMMAND = ("import mmdm\n" + door_script(FIXTURE_MODEL, FIXTURE_MOTION)
                + "result = mmdm.invoke_operator('set_preview', name=%r)['data']\n" % PREVIEW)

#: How long the no-input span is. The window's own beat count says how many beats really fell inside it.
STANDSTILL_SECONDS = 1.0

REFRESH_SAMPLES = 5

#: The phase cells every bracket records (the beat's own cells and the assembly it guards).
BRACKET_PHASES = ("viewport_beat_skipped", "viewport_assembly", "viewport_beat_hand_over",
                  "real_time_world_advance", "viewport_beat_upload", "viewport_beat_draw")

CLOCK_CELLS = ("beat_count", "schedule_lag_ms")

#: The calls the third reading brackets: (label, what it does to the session, the verbatim call expression).
CALLS = (
    ("set_frame", "writes the session: the frame family", "mmdm.invoke_operator('set_frame', frame=5)"),
    ("step_frame", "writes the session: the frame family", "mmdm.invoke_operator('step_frame', frames=5)"),
    ("select_bone", "writes the session: the selection", "mmdm.invoke_operator('select_bone', index=0)"),
    ("appearance", "reads the picture in hand (it assembles nothing)", "mmdm.invoke_operator('appearance')"),
)


def note(line):
    print("[BENCH] " + line, flush=True)


def fold(text, limit=800):
    return " / ".join(part.strip() for part in str(text or "").splitlines() if part.strip())[:limit]


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def asset_cells(path):
    """One fixture file named by its repository-relative path plus the bytes and the sha256 that identify it."""
    return {"path": path,
            "bytes": os.path.getsize(os.path.join(ROOT, path)),
            "sha256": sha256_of(os.path.join(ROOT, path))}


def run_script(port, code, what):
    answer = run_code(port.port, code)
    if answer.get("status") != "ok":
        raise AssertionError("%s: %s" % (what, fold(answer.get("message") or answer.get("stderr")
                                                    or json.dumps(answer, ensure_ascii=False))))
    return answer


def run_operator(port, name):
    answer = run_script(port, "import mmdm\nresult = mmdm.invoke_operator(%r)['data']" % name,
                        "the %s reading" % name)
    data = answer.get("result")
    if not isinstance(data, dict):
        raise AssertionError("the window answered no data half for %s: %s"
                             % (name, fold(answer.get("message") or json.dumps(answer, ensure_ascii=False))))
    return data


def phase_block(port):
    block = ask_the_wire(port.port, json.loads(COMMAND)).get("result")
    return block if isinstance(block, dict) else {}


def calls_of(block, name):
    """How many times one phase ran; not a count reads -1 (a missing cell and a zero are two things)."""
    cell = block.get(name) if isinstance(block, dict) else None
    value = cell.get("calls") if isinstance(cell, dict) else None
    if isinstance(value, bool) or not isinstance(value, int):
        return -1
    return value


def ms_of(block, name):
    cell = block.get(name) if isinstance(block, dict) else None
    value = cell.get("ms") if isinstance(cell, dict) else None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def beat_clock(port):
    #   钟那两格住在画面那一侧：beat_viewport 答它们；它自己泵一拍，所以两头各一次，两头的读数落在同一把尺上。
    clock = run_operator(port, "beat_viewport").get("beat_clock")
    if not isinstance(clock, dict):
        raise AssertionError("the picture's own reading carries no beat_clock block: this item reads the window's"
                             " own beat count from there and has no other reader for it")
    for name in CLOCK_CELLS:
        value = clock.get(name)
        if isinstance(value, bool) or not isinstance(value, int):
            raise AssertionError("the window's beat clock reports %s=%r: the two clock cells are what this item"
                                 " reads the span against" % (name, value))
    return dict((name, clock[name]) for name in CLOCK_CELLS)


def missing_cells(block):
    return sorted(name for name in BRACKET_PHASES if calls_of(block, name) < 0)


def bracket(before, after):
    delta = {}
    for name in BRACKET_PHASES:
        was, now = ms_of(before, name), ms_of(after, name)
        delta[name] = {"calls": calls_of(after, name) - calls_of(before, name),
                       "ms": round(now - was, 6) if (was is not None and now is not None) else None}
    return delta


def checked_bracket(where, before, after):
    broken = missing_cells(before) + missing_cells(after)
    if broken:
        raise AssertionError("%s: the phase table carries no %s cell: there is no reading to take"
                             % (where, ", ".join(sorted(set(broken)))))
    return bracket(before, after)


def standstill(port):
    before = phase_block(port)
    clock_before = beat_clock(port)
    time.sleep(STANDSTILL_SECONDS)
    after = phase_block(port)
    clock_after = beat_clock(port)
    return {"before": before, "after": after,
            "clock_before": clock_before, "clock_after": clock_after,
            "delta": checked_bracket("the standstill span", before, after)}


def refresh_script(samples):
    return "\n".join([
        "import mmdm",
        "import time",
        "samples = []",
        "for index in range(%d):" % samples,
        "    before = mmdm.invoke_operator('phases')['data']",
        "    began = time.perf_counter()",
        "    answer = mmdm.invoke_operator('refresh_widgets')",
        "    ended = time.perf_counter()",
        "    after = mmdm.invoke_operator('phases')['data']",
        "    samples.append({'ms': (ended - began) * 1000.0, 'operator': answer.get('operator'),",
        "                     'ok': bool(answer.get('ok')), 'before': before, 'after': after})",
        "result = {'samples': samples}",
    ])


def refresh_readings(port):
    script = refresh_script(REFRESH_SAMPLES)
    began = time.perf_counter()
    answer = run_script(port, script, "the widget refresh script")
    round_trip_ms = (time.perf_counter() - began) * 1000.0
    samples = (answer.get("result") or {}).get("samples")
    if not isinstance(samples, list) or len(samples) != REFRESH_SAMPLES:
        raise AssertionError("the widget refresh script came back with %r sample(s), expected %d: %s"
                             % (len(samples) if isinstance(samples, list) else samples, REFRESH_SAMPLES,
                                fold(json.dumps(answer, ensure_ascii=False))))
    rows = []
    for index, sample in enumerate(samples, start=1):
        if sample.get("operator") != "refresh_widgets" or sample.get("ok") is not True:
            raise AssertionError("refresh sample %d did not answer as a ran refresh_widgets call: %s"
                                 % (index, fold(json.dumps(sample, ensure_ascii=False))))
        delta = checked_bracket("refresh sample %d" % index, sample.get("before") or {}, sample.get("after") or {})
        rows.append({"ms": float(sample["ms"]), "delta": delta})
    return {"script": script, "round_trip_ms": round(round_trip_ms, 3), "samples": rows}


def call_script(code):
    return "\n".join([
        "import mmdm",
        "import time",
        "before = mmdm.invoke_operator('phases')['data']",
        "frame_before = mmdm.invoke_operator('state')['data']",
        "began = time.perf_counter()",
        "answer = " + code,
        "ended = time.perf_counter()",
        "after = mmdm.invoke_operator('phases')['data']",
        "frame_after = mmdm.invoke_operator('state')['data']",
        "result = {'ms': (ended - began) * 1000.0, 'answer': answer, 'before': before, 'after': after,",
        "          'frame_before': frame_before.get('frame'), 'frame_after': frame_after.get('frame')}",
    ])


def call_readings(port):
    rows = []
    for name, kind, code in CALLS:
        script = call_script(code)
        began = time.perf_counter()
        answer = run_script(port, script, "the %s bracket" % name)
        round_trip_ms = (time.perf_counter() - began) * 1000.0
        block = answer.get("result") or {}
        inner = block.get("answer") or {}
        data = inner.get("data") if isinstance(inner.get("data"), dict) else {}
        if inner.get("operator") != name or inner.get("ok") is not True:
            raise AssertionError("the %s bracket did not answer as a ran %s call: %s"
                                 % (name, name, fold(json.dumps(inner, ensure_ascii=False))))
        delta = checked_bracket("the %s call" % name, block.get("before") or {}, block.get("after") or {})
        log = inner.get("log") if isinstance(inner.get("log"), list) else []
        rows.append({"name": name, "kind": kind, "code": code, "script": script,
                     "operator": inner.get("operator"), "ok": inner.get("ok"),
                     "surface": data.get("surface"), "picture_frame": data.get("upload_frame"),
                     "answer_log": fold(log[0], 400) if log else "",
                     "ms": round(float(block.get("ms") or 0.0), 6),
                     "round_trip_ms": round(round_trip_ms, 3),
                     "frame_before": block.get("frame_before"), "frame_after": block.get("frame_after"),
                     "delta": delta})
    return rows


def declared_command(item_name):
    for entry in BENCH_ITEMS:
        if entry["name"] == item_name:
            return entry["command"]
    raise AssertionError("this module declares no item named %r (it declares: %s)"
                         % (item_name, ", ".join(entry["name"] for entry in BENCH_ITEMS)))


def self_command(item_name):
    return "python benchmarks/run_bench.py --_item %s:%s" % (MODULE, item_name)


def duration_summary(samples):
    values = sorted(sample["ms"] for sample in samples)
    count = len(values)
    mean = sum(values) / float(count)
    middle = count // 2
    median = values[middle] if count % 2 else (values[middle - 1] + values[middle]) / 2.0
    return {"min": round(values[0], 6), "median": round(median, 6), "mean": round(mean, 6),
            "max": round(values[-1], 6)}


def idle_export_preview_load_readings():
    """One idle export preview, three load readings: skipped beats, one widget refresh, one call's assemblies."""
    if json.dumps(a_run_request(PHASES_CODE)) != COMMAND:
        raise AssertionError("the request this item declares is not the one it sends: %r vs %r"
                             % (json.dumps(a_run_request(PHASES_CODE)), COMMAND))
    with Port(label="bench-idle-preview") as port:
        if port.port is None:
            raise AssertionError("the window opened no control port at all: %s"
                                 % " | ".join(port.lines[-6:]))
        run_script(port, LOAD_COMMAND, "the fixture session")
        picture = run_operator(port, "beat_viewport")
        state = run_operator(port, "state")
        if state.get("preview") != PREVIEW:
            raise AssertionError("this session reports the preview %r: these readings are the idle export"
                                 " preview's (no pointer, no key, no play)" % state.get("preview"))
        if picture.get("identity") is None or picture.get("batch_sha256") is None:
            raise AssertionError("the beat_viewport reading carries no picture identity: the span has no picture to be"
                                 " the one already in hand: %s" % fold(json.dumps(picture, ensure_ascii=False)))
        span = standstill(port)
        refresh = refresh_readings(port)
        calls = call_readings(port)
        platform = (port.environment or {}).get("QT_QPA_PLATFORM")

    clock = span["clock_before"]
    beats = span["clock_after"]["beat_count"] - clock["beat_count"]
    skipped = span["delta"]["viewport_beat_skipped"]["calls"]
    readings = {"standstill.window_seconds": STANDSTILL_SECONDS,
                "standstill.picture_identity": picture.get("identity"),
                "standstill.picture_batch_sha256": picture.get("batch_sha256"),
                "standstill.picture_frame": picture.get("frame"),
                "standstill.picture_camera_matrix_sha256": picture.get("camera_matrix_sha256"),
                "standstill.beat_count.before": clock["beat_count"],
                "standstill.beat_count.after": span["clock_after"]["beat_count"],
                "standstill.beat_count.delta": beats,
                "standstill.schedule_lag_ms.before": clock["schedule_lag_ms"],
                "standstill.schedule_lag_ms.after": span["clock_after"]["schedule_lag_ms"],
                "standstill.skipped_per_window_beat": (round(skipped / float(beats), 6) if beats else None),
                "refresh.samples": len(refresh["samples"]),
                "refresh.round_trip_ms": refresh["round_trip_ms"],
                "refresh.script": refresh["script"].replace("\n", " | "),
                "calls_bracketed": len(calls),
                "window.display_platform": "" if platform is None else platform,
                "item_argv": self_command("idle_export_preview_load_readings"),
                "phases.source": ("the phases operator of one real window, read twice around a no-input span and"
                                  " around every call bracket of the same session"),
                "clock.source": ("the beat_viewport reading of that same window and session: the window's own two beat"
                                 " clock cells and the beat count this span is read against (it pumps one beat of"
                                 " its own, and one such pump sits on each side of the phase bracket)"),
                "state.source": ("the state operator of that same window and session: the preview and the frame"
                                 " cells each call bracket starts and ends on"),
                "door.name.source": ("the operator cell every answer came back with (the name the door answered"
                                     " the call under), plus the surface cell of its data half"),
                "door.depth.source": ("not a cell a script can read: the door's nesting depth is readable only by"
                                      " a listener registered inside the process, so this item records no depth and"
                                      " invents none")}
    for name in BRACKET_PHASES:
        readings["standstill.%s.calls" % name] = span["delta"][name]["calls"]
        readings["standstill.%s.ms" % name] = span["delta"][name]["ms"]
    summary = duration_summary(refresh["samples"])
    readings["duration_ms"] = summary["median"]
    for key in ("min", "median", "mean", "max"):
        readings["refresh.%s_ms" % key] = summary[key]
    for index, sample in enumerate(refresh["samples"], start=1):
        prefix = "refresh.sample%d" % index
        readings["%s.ms" % prefix] = round(sample["ms"], 6)
        readings["%s.assembly_calls" % prefix] = sample["delta"]["viewport_assembly"]["calls"]
        readings["%s.skipped_calls" % prefix] = sample["delta"]["viewport_beat_skipped"]["calls"]
        readings["%s.hand_over_calls" % prefix] = sample["delta"]["viewport_beat_hand_over"]["calls"]
    readings["refresh.assembly_calls"] = sum(sample["delta"]["viewport_assembly"]["calls"]
                                             for sample in refresh["samples"])
    for index, row in enumerate(calls, start=1):
        prefix = "call%d" % index
        readings["%s.name" % prefix] = row["name"]
        readings["%s.kind" % prefix] = row["kind"]
        readings["%s.code" % prefix] = row["code"]
        readings["%s.operator" % prefix] = row["operator"]
        readings["%s.surface" % prefix] = "" if row["surface"] is None else row["surface"]
        readings["%s.picture_frame" % prefix] = row["picture_frame"]
        readings["%s.answer_log" % prefix] = row["answer_log"]
        readings["%s.script" % prefix] = row["script"].replace("\n", " | ")
        readings["%s.ms" % prefix] = row["ms"]
        readings["%s.round_trip_ms" % prefix] = row["round_trip_ms"]
        readings["%s.frame_before" % prefix] = row["frame_before"]
        readings["%s.frame_after" % prefix] = row["frame_after"]
        for name in BRACKET_PHASES:
            readings["%s.%s.calls" % (prefix, name)] = row["delta"][name]["calls"]
            readings["%s.%s.ms" % (prefix, name)] = row["delta"][name]["ms"]
    for label, cells in (("model", asset_cells(FIXTURE_MODEL)), ("motion", asset_cells(FIXTURE_MOTION))):
        readings["%s" % label] = cells["path"]
        readings["%s_bytes" % label] = cells["bytes"]
        readings["%s_sha256" % label] = cells["sha256"]
    readings["load_command"] = LOAD_COMMAND.replace("\n", " | ")

    note("standstill %ss: window beats %+d, skipped %+d, assembly %+d, hand-over %+d (skipped per beat %s)"
         % (STANDSTILL_SECONDS, beats, skipped, span["delta"]["viewport_assembly"]["calls"],
            span["delta"]["viewport_beat_hand_over"]["calls"],
            readings["standstill.skipped_per_window_beat"]))
    note("refresh_widgets x%d: min %.6f ms, median %.6f ms, mean %.6f ms, max %.6f ms; assemblies %+d"
         % (len(refresh["samples"]), summary["min"], summary["median"], summary["mean"], summary["max"],
            readings["refresh.assembly_calls"]))
    for index, row in enumerate(calls, start=1):
        note("call %d %-12s %-34s assemblies %+d, hand-over %+d, skipped %+d, frame %s -> %s"
             % (index, row["name"], row["kind"], row["delta"]["viewport_assembly"]["calls"],
                row["delta"]["viewport_beat_hand_over"]["calls"], row["delta"]["viewport_beat_skipped"]["calls"],
                row["frame_before"], row["frame_after"]))

    return {"command": declared_command("idle_export_preview_load_readings"),
            "guest_exe": os.path.abspath(gui_environment().exe),
            "preview": state.get("preview"),
            "world_frame": "cursor frame %s (the world's own position is not a reading)"
                           % state.get("frame"),
            "start_frame": state.get("start_frame"),
            "readings": readings}


# BENCH-ITEM: idle_export_preview_load_readings -- three load readings on one idle export preview: the skipped beats of a span, one refresh_widgets wall clock, and the assemblies one call does
BENCH_ITEMS = (
    bench_item("idle_export_preview_load_readings",
               "the contract this reads: how much work one unit of each kind does on an idle export preview -"
               " a resident beat (the phase table read twice around a no-input span, next to the window's own"
               " beat count), one refresh_widgets call (timed by this bench's own clock inside one script, with"
               " the phase table between calls), and one call that writes the session or reads the picture in"
               " hand (the assembly delta inside the call's own script bracket, the frame the answer names, and the"
               " name and surface it came back with). The fixed point is the fixture model and motion of"
               " assets/fixtures, loaded"
               " through the door; nothing is judged here: there is no threshold, no stored baseline and no"
               " comparison with another run",
               '{"type": "run_script", "code": "import mmdm\\n'
               'result = mmdm.invoke_operator(\'phases\')[\'data\']"}',
               idle_export_preview_load_readings),
)


def run_item(name):
    """The half the runner calls in a child process: run one item and hand back its reading."""
    for entry in BENCH_ITEMS:
        if entry["name"] == name:
            return entry["run"]()
    raise KeyError("this module declares no item named %r (it declares %s)"
                   % (name, ", ".join(entry["name"] for entry in BENCH_ITEMS)))


if __name__ == "__main__":
    print("[BENCH-ITEM-LOCAL] %s" % json.dumps(run_item(BENCH_ITEMS[0]["name"]), ensure_ascii=False,
                                                sort_keys=True))
