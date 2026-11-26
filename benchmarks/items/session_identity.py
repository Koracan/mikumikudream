#!/usr/bin/env python3
import json
import os

from tools.session import door

NAME = "session_identity"
SURFACE = "cli"
WHY = ("the identity this session's value is written to: the same input driven twice in one reading, so a digest that"
       " moved between two runs of one binary would show up here")
PARAMS = {"calls": 25}

RESULT_MARK = "RESULT "

MEASURE_SCRIPT = '''import json
import sys
import time

import mmdm

model, motion = sys.argv[1], sys.argv[2]
@OPENING@
rows = mmdm.invoke_operator('row_model')['data']['rows']
keyed = [row for row in rows if row['kind'] == 'bone' and row.get('key_frames')]
if not keyed:
    raise SystemExit('this session has no bone row that holds a key, so the key set stays empty')
row = keyed[0]['identity']
frame = keyed[0]['key_frames'][0]
mmdm.invoke_operator('select_key', row=row, frame=frame)
before = mmdm.invoke_operator('appearance')['data']
began = time.perf_counter()
identities = [mmdm.invoke_operator('appearance')['data'] for _index in range(@CALLS@)]
elapsed = [(time.perf_counter() - began) * 1000000.0]
state = mmdm.invoke_operator('state')['data']
result = {'session': {key: state.get(key) for key in ('profile', 'profile_origin', 'substeps', 'physics',
                                                      'frame', 'start_frame', 'end_frame', 'preview')},
          'row': row, 'frame': frame, 'row_model_rows': len(rows),
          'before': {key: before.get(key) for key in ('frame', 'edit_identity', 'view_key', 'pose_sha256')},
          'after': {key: identities[-1].get(key) for key in ('frame', 'edit_identity', 'view_key', 'pose_sha256')},
          'calls': @CALLS@, 'us': elapsed}
print('@RESULT@' + json.dumps(result, ensure_ascii=False))
'''

NOTES = {
    "identity_one_run": "one run of the same input: the door, one key selected, then the identity of the value read"
                        " back; the two arms are two runs of one binary and their identities have to agree",
    "identity_another_run": "the same input driven a second time in the same reading: nothing of the first run"
                            " survives into it, so this arm's identity can only hold if the bytes are a function of"
                            " the input",
}

UNIT = "us"


def measure_script(model, motion, calls):
    return (MEASURE_SCRIPT.replace("@OPENING@", door.door_script(model, motion))
            .replace("@RESULT@", RESULT_MARK)
            .replace("@CALLS@", str(calls)))


def payload_of(code, stdout, stderr):
    if code != 0:
        raise RuntimeError("the measuring process exited %d: %s"
                           % (code, (stdout + stderr).strip()[-800:]))
    for line in (stdout or "").splitlines():
        if line.startswith(RESULT_MARK):
            return json.loads(line[len(RESULT_MARK):])
    raise RuntimeError("the measuring process printed no %s line: %s"
                       % (RESULT_MARK.strip(), (stdout + stderr).strip()[-800:]))


def calls_of(env):
    try:
        calls = int(env.params["calls"])
    except (TypeError, ValueError):
        raise ValueError("calls is a whole number")
    if calls < 1:
        raise ValueError("calls is at least 1")
    return calls


def write_script(env, model, motion, calls):
    path = os.path.join(env.tmp("scripts"), "session-identity.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(measure_script(model, motion, calls))
    return path


def measure(env):
    calls = calls_of(env)
    model = env.asset("model")
    motion = env.asset("motion")
    path = write_script(env, model, motion, calls)
    runs = []
    for _run in range(2):
        code, stdout, stderr = env.run_product(["python", path, "--", model, motion])
        runs.append(payload_of(code, stdout, stderr))
    for run in runs:
        if not run.get("after", {}).get("view_key"):
            raise RuntimeError("a run read no session identity, so nothing was compared: %s" % json.dumps(run)[:600])
    first = runs[0]["after"]
    second = runs[1]["after"]
    if first != second:
        raise RuntimeError("the two runs of one input wrote two identities: %s vs %s"
                           % (first.get("view_key"), second.get("view_key")))
    arms = {}
    for name, note in NOTES.items():
        run = runs[0] if name == "identity_one_run" else runs[1]
        arms[name] = {"unit": UNIT, "note": note,
                      "rounds": [{"round": 1, "calls": run.get("calls"), "values": run.get("us")}]}
    session = runs[0].get("session") or {}
    readings = {"params.calls": calls,
                "row": runs[0].get("row"), "frame": runs[0].get("frame"),
                "row_model_rows": runs[0].get("row_model_rows"),
                "before.view_key": (runs[0].get("before") or {}).get("view_key"),
                "run_one.view_key": first.get("view_key"),
                "run_two.view_key": second.get("view_key"),
                "edit_identity": first.get("edit_identity"),
                "frame_identity": first.get("frame")}
    for key in ("profile", "profile_origin", "substeps", "physics", "frame", "start_frame", "end_frame"):
        readings["session." + key] = session.get(key)
    return {"arms": arms, "readings": readings}
