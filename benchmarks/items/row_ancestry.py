#!/usr/bin/env python3
import json

from tools.session import door

NAME = "row_ancestry"
SURFACE = "gui"
WHY = ("the per-click cost of resolving a row of the row model from its identity: one click on the first bone row and"
       " one on the last, both inside one run, on the real miku.pmx + lamb-long.vmd session")
PARAMS = {"rounds": 7, "calls": 25}

RESULT_MARK = "RESULT "
WARMUP_CALLS = 5

MEASURE_SCRIPT = '''import json
import sys
import time

import mmdm

model, motion = sys.argv[1], sys.argv[2]
@OPENING@
rows = mmdm.ops.row_model()
bones = [row['identity'] for row in rows if row['kind'] == 'bone']
if len(bones) < 2:
    raise SystemExit('this session has fewer than two bone rows, so there is no pair of row positions to click')
first, last = bones[0], bones[-1]
marked = {}


def click(identity):
    mmdm.ops.select_row(row=identity, mode='replace')


def call_first(index):
    return click(first)


def call_last(index):
    return click(last)


ARMS = (('click_the_first_bone', call_first), ('click_the_last_bone', call_last))


def timed(call, index):
    began = time.perf_counter()
    call(index)
    return (time.perf_counter() - began) * 1000000.0


def rounds_of(call):
    for index in range(@WARMUP@):
        call(index)
    return [[timed(call, index) for index in range(@CALLS@)] for _round in range(@ROUNDS@)]


session = {}
for source in (mmdm.ops.state(), mmdm.ops.config(), mmdm.ops.timeline()):
    session.update(source)
result = {'session': {key: session.get(key) for key in ('profile', 'profile_origin', 'substeps', 'physics',
                                                        'frame', 'start_frame', 'max_key_frame', 'preview')},
          'row_model_rows': len(rows), 'bone_rows': len(bones),
          'rows': {'first': first, 'last': last},
          'warmup_calls': @WARMUP@, 'arms': {}}
for name, call in ARMS:
    result['arms'][name] = rounds_of(call)
for identity in (first, last):
    mmdm.ops.select_row(row=identity, mode='replace')
    marked[identity] = len(mmdm.ops.selection().get('bones') or [])
result['marked'] = dict(marked)
print('@RESULT@' + json.dumps(result, ensure_ascii=False))
'''

NOTES = {
    "click_the_first_bone": "one click on the first bone row of the session's row model: the name is resolved to a row,"
                            " and the selection is written from it",
    "click_the_last_bone": "the same click on the last bone row of the same row model: every row of the model stands"
                           " before it, so a lookup that walks the rows pays for all of them here and only here",
}

UNIT = "us"


def measure_script(model, motion, rounds, calls):
    return (MEASURE_SCRIPT.replace("@OPENING@", door.door_lines(model, motion))
            .replace("@RESULT@", RESULT_MARK)
            .replace("@WARMUP@", str(WARMUP_CALLS))
            .replace("@ROUNDS@", str(rounds))
            .replace("@CALLS@", str(calls)))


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
            marked = payload.get("marked") or {}
            rows = payload.get("rows") or {}
            if marked.get(rows.get("last")) != 1:
                raise RuntimeError("the last-row arm marked no row, so the readings measure no mark: %s"
                                   % (stdout + stderr).strip()[-800:])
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
    rows = payload.get("rows") or {}
    marked = payload.get("marked") or {}
    readings = {"params.rounds": rounds, "params.calls": calls,
                "warmup_calls": payload.get("warmup_calls"),
                "row_model_rows": payload.get("row_model_rows"),
                "bone_rows": payload.get("bone_rows"),
                "rows.first": rows.get("first"), "rows.last": rows.get("last"),
                "marked.first": marked.get(rows.get("first")),
                "marked.last": marked.get(rows.get("last"))}
    for key in ("profile", "profile_origin", "substeps", "physics", "frame", "start_frame", "max_key_frame"):
        readings["session." + key] = session.get(key)
    return {"arms": arms, "readings": readings}
