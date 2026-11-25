#!/usr/bin/env python3
import json
import os

from tools.session import door

NAME = "one_call_cost"
SURFACE = "cli"
WHY = "the per-call cost a script pays when it loops one operator on the real miku.pmx + lamb-long.vmd session"
PARAMS = {"rounds": 7, "calls": 51}

SCRIPT_NAME = "one-call-cost.py"
RESULT_MARK = "RESULT "
WARMUP_CALLS = 20
DOOR_ARM = "set_frame"
DOOR_TARGET_UPPER_US = 20.0

MEASURE_SCRIPT = '''import json
import sys
import time

import mmdm

model, motion = sys.argv[1], sys.argv[2]
@OPENING@
rows = mmdm.invoke_operator('row_model')['data']['rows']
keyed = [row for row in rows if row.get('kind') == 'bone' and row.get('key_frames')]
if not keyed:
    raise SystemExit('this session has no bone row that holds a key, so there is no key to select')
bone = keyed[0]
row = bone['identity']
frame = bone['key_frames'][0]
written = [0]


def call_no_op(index):
    return mmdm.invoke_operator('no_op')


def call_select_key(index):
    return mmdm.invoke_operator('select_key', row=row, frame=frame, mode='replace')


def call_set_frame(index):
    return mmdm.invoke_operator('set_frame', frame=frame)


def call_motion_set_key(index):
    written[0] += 1
    return mmdm.invoke_operator('motion_set_key', name=bone['name'], frame=frame,
                                translation=[0.01 + written[0] * 1e-6, 0.0, 0.0])


ARMS = (('no_op', call_no_op), ('select_key', call_select_key),
        ('motion_set_key', call_motion_set_key), ('set_frame', call_set_frame))


def timed(call, index):
    began = time.perf_counter()
    call(index)
    return (time.perf_counter() - began) * 1000000.0


def rounds_of(call):
    for index in range(@WARMUP@):
        call(index)
    return [[timed(call, index) for index in range(@CALLS@)] for _round in range(@ROUNDS@)]


state = mmdm.invoke_operator('state')['data']
result = {'session': {key: state.get(key) for key in ('profile', 'profile_origin', 'substeps', 'physics',
                                                      'frame', 'start_frame', 'end_frame', 'preview')},
          'row_model_rows': len(rows), 'keyed_bone_rows': len(keyed),
          'row': {'identity': row, 'bone': bone['name'], 'frame': frame},
          'warmup_calls': @WARMUP@, 'arms': {}}
for name, call in ARMS:
    if name == 'set_frame':
        #   The door is the physics cell off on the frame the cursor already stands on: what a move of this
        #   frame costs (evaluation, physics, the world identity) belongs to the frame, not to the call.
        mmdm.invoke_operator('switch_physics', on=False)
        mmdm.invoke_operator('set_frame', frame=frame)
        result['arms'][name] = rounds_of(call)
        mmdm.invoke_operator('switch_physics', on=True)
        continue
    result['arms'][name] = rounds_of(call)
print('@RESULT@' + json.dumps(result, ensure_ascii=False))
'''

OPENING_TAIL = ("mmdm.invoke_operator('switch_physics', on=True)\n"
                "mmdm.invoke_operator('set_preview', name='export')\n"
                "mmdm.invoke_operator('set_frame', frame=0)\n")

NOTES = {
    "no_op": "an empty call: it reaches the door and returns, the floor every other arm is read against",
    "select_key": "one select_key on a bone row that holds a key at that frame",
    "set_frame": "the door: set_frame with the physics cell off on the frame the cursor already stands on",
    "motion_set_key": "one motion_set_key that writes a new translation on every call",
}

UNIT = "us"


def measure_script(model, motion, rounds, calls):
    return (MEASURE_SCRIPT.replace("@OPENING@", door.door_script(model, motion) + OPENING_TAIL)
            .replace("@RESULT@", RESULT_MARK)
            .replace("@WARMUP@", str(WARMUP_CALLS))
            .replace("@ROUNDS@", str(rounds))
            .replace("@CALLS@", str(calls)))


def write_script(env, model, motion, rounds, calls):
    path = os.path.join(env.tmp("scripts"), SCRIPT_NAME)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(measure_script(model, motion, rounds, calls))
    return path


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
    path = write_script(env, model, motion, rounds, calls)
    code, stdout, stderr = env.run_product(["python", path, "--", model, motion])
    payload = payload_of(code, stdout, stderr)
    arms = {}
    for name, note in NOTES.items():
        samples = payload["arms"][name]
        arms[name] = {"unit": UNIT, "note": note,
                      "rounds": [{"round": index + 1, "calls": len(values), "values": values}
                                 for index, values in enumerate(samples)]}
    arms[DOOR_ARM]["target_upper"] = DOOR_TARGET_UPPER_US
    session = payload.get("session") or {}
    row = payload.get("row") or {}
    readings = {"params.rounds": rounds, "params.calls": calls,
                "warmup_calls": payload.get("warmup_calls"),
                "row_model_rows": payload.get("row_model_rows"),
                "keyed_bone_rows": payload.get("keyed_bone_rows"),
                "row.identity": row.get("identity"), "row.bone": row.get("bone"),
                "row.frame": row.get("frame")}
    for key in ("profile", "profile_origin", "substeps", "physics", "frame", "start_frame", "end_frame"):
        readings["session." + key] = session.get(key)
    return {"arms": arms, "readings": readings}
