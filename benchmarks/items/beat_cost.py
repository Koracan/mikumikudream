#!/usr/bin/env python3
import json

from tools.session import door

NAME = "beat_cost"
SURFACE = "gui"
WHY = ("the per-call cost a script pays when it beats the viewport: a beat that assembles this frame's"
       " batch of bytes and hands it over, beside one handed the batch key it already holds, on the real"
       " miku.pmx + lamb-long.vmd session")
PARAMS = {"rounds": 7, "calls": 51}

RESULT_MARK = "RESULT "
WARMUP_CALLS = 20
FRAME_WALK = 60

MEASURE_SCRIPT = '''import json
import sys
import time

import mmdm
from mmdm import window

model, motion = sys.argv[1], sys.argv[2]
@OPENING@
WALK = @WALK@
counts = {}
#   The pixel pair is read once, outside every timed stretch: the beat it is handed to is what this measures.
WIDTH, HEIGHT = window.viewport_canvas()


def phase_calls(name):
    return mmdm.ops._phases().get(name, {}).get('calls', 0)


last_batch = ['']


def beat():
    held = last_batch[0]
    if held:
        key = mmdm.ops.beat(width=WIDTH, height=HEIGHT, held=held)
    else:
        key = mmdm.ops.beat(width=WIDTH, height=HEIGHT)
    last_batch[0] = key
    return key


def walk(index):
    mmdm.ops.set_frame(frame=index % WALK + 1)


def prepare_assembles(index):
    walk(index)


def prepare_in_hand(index):
    pass


def call(index):
    return beat()


ARMS = (('beat_assembles', prepare_assembles), ('beat_in_hand', prepare_in_hand))


def timed(prepare, index):
    prepare(index)
    began = time.perf_counter()
    call(index)
    return (time.perf_counter() - began) * 1000000.0


def rounds_of(prepare):
    counts.clear()
    before_assembled = phase_calls('viewport_assembly')
    before_in_hand = phase_calls('viewport_beat_skipped')
    for index in range(@WARMUP@):
        prepare(index)
        call(index)
    rounds = [[timed(prepare, index) for index in range(@CALLS@)] for _round in range(@ROUNDS@)]
    counts['assembled'] = phase_calls('viewport_assembly') - before_assembled
    counts['in_hand'] = phase_calls('viewport_beat_skipped') - before_in_hand
    return rounds


session = {}
for source in (mmdm.ops.state(), mmdm.ops.config(), mmdm.ops.timeline()):
    session.update(source)
result = {'session': {key: session.get(key) for key in ('profile', 'profile_origin', 'substeps', 'physics',
                                                       'frame', 'start_frame', 'max_key_frame', 'preview')},
          'warmup_calls': @WARMUP@, 'frame_walk': WALK, 'arms': {}, 'beats': {}}
for name, prepare in ARMS:
    result['arms'][name] = rounds_of(prepare)
    result['beats'][name] = dict(counts)
result['last'] = {'batch_key': beat()}
print('@RESULT@' + json.dumps(result, ensure_ascii=False))
'''

OPENING_TAIL = ("mmdm.ops._switch_physics(on=False)\n"
                "mmdm.ops.set_preview(name='export')\n"
                "mmdm.ops.set_frame(frame=0)\n")

NOTES = {
    "beat_assembles": "one beat on a frame the cursor walked to just before the clock started: it"
                      " assembles this frame's batch of bytes and hands it over, and answers the batch key the"
                      " next beat is handed",
    "beat_in_hand": "one beat on the frame the batch already stands on, naming the key the previous beat answered:"
                    " the gate finds the picture in hand, nothing is assembled and nothing is handed over",
}

UNIT = "us"


def measure_script(model, motion, rounds, calls):
    return (MEASURE_SCRIPT.replace("@OPENING@", door.door_lines(model, motion) + OPENING_TAIL)
            .replace("@RESULT@", RESULT_MARK)
            .replace("@WARMUP@", str(WARMUP_CALLS))
            .replace("@ROUNDS@", str(rounds))
            .replace("@CALLS@", str(calls))
            .replace("@WALK@", str(FRAME_WALK)))


def payload_of(code, stdout, stderr):
    if code != 0:
        raise RuntimeError("the measuring process exited %d: %s"
                           % (code, (stdout + stderr).strip()[-800:]))
    for line in (stdout or "").splitlines():
        if line.startswith(RESULT_MARK):
            payload = json.loads(line[len(RESULT_MARK):])
            arms = payload.get("arms") or {}
            missing = [name for name in NOTES if name not in arms]
            if missing:
                raise RuntimeError("the measuring process handed back no arm %s"
                                   % ", ".join(sorted(missing)))
            beats = payload.get("beats") or {}
            if not (beats.get("beat_assembles") or {}).get("assembled"):
                raise RuntimeError("no beat of the arm that walks the cursor assembled a batch, so the readings"
                                   " measure no assembly: %s" % (stdout + stderr).strip()[-800:])
            if not (beats.get("beat_in_hand") or {}).get("in_hand"):
                raise RuntimeError("no beat of the arm that names the held key skipped assembly, so the readings"
                                   " measure no hand-over skip: %s" % (stdout + stderr).strip()[-800:])
            return payload
    raise RuntimeError("the measuring process printed no %s line: %s"
                       % (RESULT_MARK.strip(), (stdout + stderr).strip()[-800:]))


def parameters(env):
    try:
        rounds = int(env.params["rounds"])
        calls = int(env.params["calls"])
    except (TypeError, ValueError):
        raise ValueError("rounds and calls are whole numbers")
    if rounds < 1 or calls < 1:
        raise ValueError("rounds and calls are at least 1")
    return rounds, calls


def measure(env):
    rounds, calls = parameters(env)
    model = env.asset("model")
    motion = env.asset("motion")
    code, stdout, stderr = env.gui_script(measure_script(model, motion, rounds, calls), [model, motion])
    payload = payload_of(code, stdout, stderr)
    arms = {}
    for name, note in NOTES.items():
        samples = payload["arms"][name]
        arms[name] = {"unit": UNIT, "note": note,
                      "rounds": [{"round": index + 1, "calls": len(values), "values": values}
                                 for index, values in enumerate(samples)]}
    session = payload.get("session") or {}
    beats = payload.get("beats") or {}
    last = payload.get("last") or {}
    readings = {"params.rounds": rounds, "params.calls": calls,
                "warmup_calls": payload.get("warmup_calls"), "frame_walk": payload.get("frame_walk")}
    for name in NOTES:
        counts = beats.get(name) or {}
        readings["beats." + name + ".assembled"] = counts.get("assembled", 0)
        readings["beats." + name + ".in_hand"] = counts.get("in_hand", 0)
    readings["last.batch_key"] = last.get("batch_key")
    for key in ("profile", "profile_origin", "substeps", "physics", "frame", "start_frame", "max_key_frame"):
        readings["session." + key] = session.get(key)
    return {"arms": arms, "readings": readings}
