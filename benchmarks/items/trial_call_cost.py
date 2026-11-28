#!/usr/bin/env python3
import json
import os

from tools.common import hashing

MEASURE_SCRIPT = '''import json
import sys
import time

import mmdm

(model, motion, bones_path, frame, moved, quiet, root, count, all_pairs, rounds,
 calls) = (sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), int(sys.argv[6]),
           int(sys.argv[7]), int(sys.argv[8]), int(sys.argv[9]), int(sys.argv[10]), int(sys.argv[11]))

mmdm.invoke_operator('new_project')
mmdm.invoke_operator('add_model', path=model)
mmdm.invoke_operator('select_row', row='model:0')
mmdm.invoke_operator('open_motion', path=motion)
mmdm.invoke_operator('switch_physics', on=True)
mmdm.invoke_operator('set_preview', name='export')
mmdm.invoke_operator('set_frame', frame=frame)
mmdm.invoke_operator('dump_bones', output=bones_path)

NAMES = {}
for line in open(bones_path, encoding='utf-8'):
    if line.strip():
        row = json.loads(line)
        NAMES[row['idx']] = row['bone']

ANGLES = [round(-0.34 + 0.04 * step, 4) for step in range(count)]
LAST = {}


def turns(bone, wanted):
    return [[[NAMES[bone], 0.0, 1.0, 0.0, angle]] for angle in ANGLES[:wanted]]


ARMS = (('frame', []), ('quiet', turns(quiet, count)), ('moved', turns(moved, count)),
        ('all_pairs', turns(root, all_pairs)))


def call(candidates):
    began = time.perf_counter()
    answer = mmdm.invoke_operator('try_poses', frame=frame, candidates=candidates)
    return (time.perf_counter() - began) * 1000000.0, answer


cold = mmdm.invoke_operator('derived_store')['data']
#   The one look every later call reads for free: the asset's part facts, the pose table's walk over the range, and the
#   first placement of the geometry index. It is timed and reported, and it is in no sample below.
one_time, _answer = call([])
warm = mmdm.invoke_operator('derived_store')['data']
samples = {}
answers = {}
for name, candidates in ARMS:
    rows = []
    last = None
    for _round in range(rounds):
        values = []
        for _call in range(calls):
            spent, last = call(candidates)
            values.append(spent)
        rows.append(values)
    samples[name] = rows
    answers[name] = last['data']
state = mmdm.invoke_operator('state')['data']
result = {'samples': samples, 'one_time_us': one_time, 'answers': answers,
          'state': {key: state.get(key) for key in ('model_name', 'bones', 'frame', 'start_frame',
                                                    'max_key_frame', 'physics', 'preview')},
          'derived': {'cold': cold.get('held'), 'warm': warm.get('held')},
          'bones': {str(index): NAMES.get(index) for index in (moved, quiet, root)},
          'angles': ANGLES}
print('@RESULT@' + json.dumps(result, ensure_ascii=False))
'''

RESULT_MARK = "RESULT "
UNIT = "us"

NAME = "trial_call_cost"
SURFACE = "cli"
WHY = ("one try_poses call on one frame of the export preview: the call that names no candidate, eighteen candidates"
       " that turn a bone carrying no vertex, eighteen that turn a limb, and one that turns the bone above every"
       " other - building the frame, turning, and judging, kept apart so each of the three has a number of its own")
PARAMS = {"rounds": 2, "calls": 1, "candidates": 18, "all-pairs-candidates": 1, "frame": 12,
          "moved-bone": 150, "quiet-bone": 9, "root-bone": 1, "model-path": "", "motion-path": ""}

NOTES = {
    "frame": "one try_poses call that names no candidate: the pose out of the table, the geometry index placed over"
             " this frame's parts, and this frame's own crossings read once - the zero point every candidate of the"
             " call is read against",
    "quiet": "one try_poses call of that many candidates, all of them turning one bone no vertex hangs on: the"
             " frame's crossings and the turning, with nothing to judge",
    "moved": "one try_poses call of that many candidates, all of them turning one limb bone: the part pairs those"
             " vertices sit in are judged again and every pair they did not touch keeps the frame's answer",
    "all_pairs": "one try_poses call of that many candidates, all of them turning the bone above every other, so every"
                 " part pair of the model is judged again: the path this product does not take, measured beside the"
                 " one it does",
}

WHOLE_CELLS = ("rounds", "calls", "candidates", "all-pairs-candidates", "frame",
               "moved-bone", "quiet-bone", "root-bone")


def parameters(env):
    try:
        whole = {key: int(env.params[key]) for key in WHOLE_CELLS}
    except (TypeError, ValueError):
        raise ValueError("every numeric parameter is a whole number")
    for key in ("rounds", "calls", "candidates", "all-pairs-candidates"):
        if whole[key] < 1:
            raise ValueError("%s is at least 1" % key)
    for key in ("moved-bone", "quiet-bone", "root-bone"):
        if whole[key] < 0:
            raise ValueError("%s is a bone index and not negative" % key)
    if whole["frame"] < 0:
        raise ValueError("frame is not negative")
    return whole


def resolve(env):
    model = env.params["model-path"]
    motion = env.params["motion-path"]
    if model:
        model = os.path.abspath(model)
        env.record("model.path", model)
        env.record("model.sha256", hashing.sha256_file(model))
        env.record("model.bytes", os.path.getsize(model))
    else:
        model = env.asset("model")
    if motion:
        motion = os.path.abspath(motion)
        env.record("motion.path", motion)
        env.record("motion.sha256", hashing.sha256_file(motion))
        env.record("motion.bytes", os.path.getsize(motion))
    else:
        motion = env.asset("motion")
    for path, label in ((model, "model"), (motion, "motion")):
        if not os.path.isfile(path):
            raise RuntimeError("the %s this run names is not a file: %s" % (label, path))
    return model, motion


def write_script(env):
    path = os.path.join(env.tmp("scripts"), "trial-call-cost.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(MEASURE_SCRIPT.replace("@RESULT@", RESULT_MARK))
    return path


def payload_of(code, stdout, stderr):
    if code != 0:
        raise RuntimeError("the measuring process exited %d: %s"
                           % (code, (stdout + stderr).strip()[-800:]))
    for line in (stdout or "").splitlines():
        if line.startswith(RESULT_MARK):
            payload = json.loads(line[len(RESULT_MARK):])
            for name in NOTES:
                if not (payload.get("samples") or {}).get(name):
                    raise RuntimeError("the measuring process handed back no arm %r" % name)
            return payload
    raise RuntimeError("the measuring process printed no %s line: %s"
                       % (RESULT_MARK.strip(), (stdout + stderr).strip()[-800:]))


def measure(env):
    whole = parameters(env)
    model, motion = resolve(env)
    bones_path = os.path.join(env.tmp("bones"), "bones.jsonl")
    script = write_script(env)
    code, stdout, stderr = env.run_product(
        ["python", script, "--", model, motion, bones_path, whole["frame"], whole["moved-bone"],
         whole["quiet-bone"], whole["root-bone"], whole["candidates"],
         whole["all-pairs-candidates"], whole["rounds"], whole["calls"]])
    payload = payload_of(code, stdout, stderr)
    arms = {}
    for name, note in NOTES.items():
        rows = payload["samples"][name]
        arms[name] = {"unit": UNIT, "note": note,
                      "rounds": [{"round": index + 1, "calls": len(values), "values": values}
                                 for index, values in enumerate(rows)]}
    state = payload.get("state") or {}
    derived = payload.get("derived") or {}
    answers = payload.get("answers") or {}
    readings = {"one_time.us": payload.get("one_time_us")}
    readings.update({"params." + key: whole[key] for key in WHOLE_CELLS})
    for key in ("model_name", "bones", "frame", "start_frame", "max_key_frame", "physics", "preview"):
        readings["session." + key] = state.get(key)
    bones = payload.get("bones") or {}
    readings["bones.moved"] = bones.get(str(whole["moved-bone"]))
    readings["bones.quiet"] = bones.get(str(whole["quiet-bone"]))
    readings["bones.root"] = bones.get(str(whole["root-bone"]))
    readings["candidates.angles"] = payload.get("angles")
    frame_answer = answers.get("frame") or {}
    readings["parts.bone_groups"] = (frame_answer.get("parts") or {}).get("bone_groups")
    readings["parts.vertex_groups"] = (frame_answer.get("parts") or {}).get("vertex_groups")
    readings["frame.candidates"] = frame_answer.get("candidates")
    readings["frame.approximation"] = frame_answer.get("approximation")
    moved_answer = answers.get("moved") or {}
    readings["moved.tiers0"] = ((moved_answer.get("candidates") or [{}])[0] or {}).get("tiers")
    readings["moved.approximation"] = moved_answer.get("approximation")
    for phase, cell in (("cold", derived.get("cold") or {}), ("warm", derived.get("warm") or {})):
        for key in ("penetration", "pose_table", "world", "rig"):
            readings["derived.%s.%s" % (phase, key)] = cell.get(key)
    return {"arms": arms, "readings": readings}
