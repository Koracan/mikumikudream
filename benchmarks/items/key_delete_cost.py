#!/usr/bin/env python3
import json
import os

NAME = "key_delete_cost"
SURFACE = "cli"
WHY = ("one delete_key over a whole dense action: the call deletes every selected key in one step, so its cost is the"
       " set and not the key")
PARAMS = {"frames": 1200, "rounds": 3}

SCRIPT_NAME = "key-delete-cost.py"
RESULT_MARK = "RESULT "

MEASURE_SCRIPT = '''import json
import os
import struct
import sys
import time

import mmdm

model, out_dir, frames_per_bone, rounds = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])


def a_dense_action(names):
    body = bytearray()
    body += b"Vocaloid Motion Data 0002".ljust(30, b"\\x00")
    body += "dense".encode("shift_jis").ljust(20, b"\\x00")
    body += struct.pack("<I", len(names) * frames_per_bone)
    for raw in names:
        padded = raw.ljust(15, b"\\x00")
        for frame in range(frames_per_bone):
            body += padded + struct.pack("<I", frame) + struct.pack("<3f", 0.01 * frame, 0.0, 0.0)
            body += struct.pack("<4f", 0.0, 0.0, 0.0, 1.0) + bytes([20, 20, 107, 107] * 16)
    body += struct.pack("<I", 0)
    body += struct.pack("<I", 0)
    return bytes(body)


def open_a_session(motion=None):
    mmdm.invoke_operator("new_project")
    mmdm.invoke_operator("add_model", path=model)
    mmdm.invoke_operator("select_row", row="model:0")
    if motion is not None:
        mmdm.invoke_operator("open_motion", path=motion)


open_a_session()
bone_rows = [row for row in mmdm.invoke_operator("row_model")["data"]["rows"] if row.get("kind") == "bone"]
names = []
for row in bone_rows:
    try:
        raw = row["name"].encode("shift_jis")
    except UnicodeEncodeError:
        continue
    if 0 < len(raw) <= 15:
        names.append(raw)
motion = os.path.join(out_dir, "dense-%d.vmd" % frames_per_bone)
with open(motion, "wb") as handle:
    handle.write(a_dense_action(names))

samples = []
keys_answered = []
identities = []
selected_keys = 0
for _round in range(rounds):
    open_a_session(motion)
    keys = 0
    for index, row in enumerate(bone_rows):
        answer = mmdm.invoke_operator("select_keys", row=row["identity"], first_frame=0,
                                      last_frame=frames_per_bone - 1, mode="replace" if index == 0 else "add")
        keys = answer["data"].get("keys", keys)
    began = time.perf_counter()
    answer = mmdm.invoke_operator("delete_key")
    samples.append((time.perf_counter() - began) * 1000.0)
    keys_answered.append((answer.get("data") or {}).get("keys"))
    identities.append(mmdm.invoke_operator("state")["data"].get("edit_identity"))
    selected_keys = keys

print("@RESULT@" + json.dumps({"ms": samples, "answered": keys_answered, "keys": selected_keys,
                              "identities": identities, "bones": len(names),
                              "key_count": len(names) * frames_per_bone}))
'''


def parameters(env):
    try:
        frames = int(env.params["frames"])
        rounds = int(env.params["rounds"])
    except (TypeError, ValueError):
        raise ValueError("frames and rounds are whole numbers")
    if frames < 1 or rounds < 1:
        raise ValueError("frames and rounds are at least 1")
    return frames, rounds


def write_script(env):
    path = os.path.join(env.tmp("scripts"), SCRIPT_NAME)
    text = MEASURE_SCRIPT.replace("@RESULT@", RESULT_MARK)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    return path


def payload_of(code, stdout, stderr):
    if code != 0:
        raise RuntimeError("the measuring process exited %d: %s"
                           % (code, (stdout + stderr).strip()[-800:]))
    for line in (stdout or "").splitlines():
        if line.startswith(RESULT_MARK):
            return json.loads(line[len(RESULT_MARK):])
    raise RuntimeError("the measuring process printed no %s line: %s"
                       % (RESULT_MARK.strip(), (stdout + stderr).strip()[-800:]))


def measure(env):
    frames, rounds = parameters(env)
    model = env.asset("model")
    path = write_script(env)
    out_dir = env.tmp("motion")
    code, stdout, stderr = env.run_product(["python", path, "--", model, out_dir, frames, rounds])
    payload = payload_of(code, stdout, stderr)
    arm = {"unit": "ms",
           "note": "one delete_key that deletes every key of a dense action, its motion reopened before each round",
           "rounds": []}
    for index, value in enumerate(payload["ms"]):
        arm["rounds"].append({"round": index + 1, "calls": 1, "values": [value]})
    readings = {"params.frames": frames, "params.rounds": rounds,
                "dense_bones": payload.get("bones"), "dense_keys": payload.get("key_count"),
                "selected_keys": payload.get("keys"),
                "keys_answered": payload.get("answered"),
                "edit_identity": payload.get("identities")}
    return {"arms": {"delete_key": arm}, "readings": readings}
