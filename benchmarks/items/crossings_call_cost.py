#!/usr/bin/env python3
import json
import os

from tools.session import door

NAME = "crossings_call_cost"
SURFACE = "cli"
WHY = ("the price of one crossings call on the real miku.pmx + lamb-long.vmd session, told in the two call shapes a"
       " solver writes: a scan carrying eighteen candidates and asking for no reading of the frame itself, and one call"
       " carrying a single zero turn, which is that frame's own reading and the only shape that walks every pair. The"
       " scan is carried for the three kinds of turn a solver searches over - a wrist, a foot, the root - beside a call"
       " carrying one of each, and the per-call fixed work is a call that names no candidate beside the zero turn's, so"
       " the difference between those two arms is the skin, the preparation of its points and the walk of every pair."
       " One more arm is the same frame's own reading over a named pair of groups at a deeper reach, so the price of"
       " buying depth with a narrower domain is a reading of this item and not an argument."
       " The first call's walk of the export preview's world over the whole range is timed once and kept out of the"
       " samples. The frames are sampled, not extrapolated from one.")
PARAMS = {"rounds": 2, "calls": 1, "frames": "0,300,1200,2400,3600,6000,7191",
          "angles-degrees": "2,4,6,8,10,12,14,16,18,20,22,24,26,28,30,32,34,36", "single-degrees": 24.0,
          "axis": "1,0,0", "reach-cm": 2.0, "min-depth-cm": 0.25, "k": 0,
          "group-reach-cm": 26.0, "group-min-depth-cm": 0.5,
          "arm-words": "腕,ひじ,手首,指", "torso-words": "上半身,下半身,首,胸",
          "wrist-bone": 85, "foot-bone": 150, "root-bone": 2}

RESULT_MARK = "RESULT "
PAIRS_AT_MOST = 16

MEASURE_SCRIPT = '''import json
import math
import sys
import time

import mmdm

(model, motion, bones_path, frames_text, angles_text, axis_text, wrist_bone, foot_bone, root_bone,
 reach_cm, pairs_at_most, single_degrees, rounds, calls, min_depth_cm, group_reach_cm, group_min_depth_cm,
 arm_words_text, torso_words_text) = sys.argv[1:20]
frames = [int(part) for part in frames_text.split(',')]
angles = [float(part) for part in angles_text.split(',')]
axis = [float(part) for part in axis_text.split(',')]
wrist_bone, foot_bone, root_bone = int(wrist_bone), int(foot_bone), int(root_bone)
reach_cm, pairs_at_most = float(reach_cm), int(pairs_at_most)
min_depth_cm = float(min_depth_cm)
group_reach_cm, group_min_depth_cm = float(group_reach_cm), float(group_min_depth_cm)
single_degrees = float(single_degrees)
rounds, calls = int(rounds), int(calls)
@OPENING@
NAMES = {}
for line in open(bones_path, encoding='utf-8'):
    if line.strip():
        row = json.loads(line)
        NAMES[row['idx']] = row['bone']

#    The two groups a hand-written caller would name: the arm by its own words, the torso by its own with the
#    arm's names taken out, because a torso word like the neck is a substring of a wrist bone's name.
ARM_WORDS = [word for word in arm_words_text.split(',') if word]
TORSO_WORDS = [word for word in torso_words_text.split(',') if word]
ARM = sorted(name for name in NAMES.values() if any(word in name for word in ARM_WORDS))
TORSO = sorted(name for name in NAMES.values()
               if name not in ARM and any(word in name for word in TORSO_WORDS))


def turn(bone, degrees):
    #    A candidate is the key about to be written: a dict of bone name to the x,y,z,w a key carries.
    half = math.radians(degrees) / 2.0
    return {NAMES[bone]: [axis[0] * math.sin(half), axis[1] * math.sin(half), axis[2] * math.sin(half),
                          math.cos(half)]}


def a_scan_of(bone, degrees_list):
    return [turn(bone, degrees) for degrees in degrees_list]


ARMS = (('wrist_scan_one_call', a_scan_of(wrist_bone, angles), False),
        ('foot_scan_one_call', a_scan_of(foot_bone, angles), False),
        ('root_scan_one_call', a_scan_of(root_bone, angles), False),
        ('zero_turn_one_call', [turn(wrist_bone, 0.0)], False),
        ('groups_one_call', [turn(wrist_bone, 0.0)], True),
        ('wrist_single_one_call', [turn(wrist_bone, single_degrees)], False),
        ('foot_single_one_call', [turn(foot_bone, single_degrees)], False),
        ('root_single_one_call', [turn(root_bone, single_degrees)], False),
        ('settle_only', None, False))


def a_call(frame, candidates, by_groups=False):
    if by_groups:
        return mmdm.invoke_operator('crossings', frame=frame, candidates=candidates, reach_cm=group_reach_cm,
                                    min_depth_cm=group_min_depth_cm, k=pairs_at_most, groups=[ARM, TORSO])
    if candidates is None:
        return mmdm.invoke_operator('crossings', frame=frame, reach_cm=reach_cm, min_depth_cm=min_depth_cm,
                                    k=pairs_at_most)
    return mmdm.invoke_operator('crossings', frame=frame, candidates=candidates, reach_cm=reach_cm,
                                min_depth_cm=min_depth_cm, k=pairs_at_most)


def the_data(answer, arm):
    data = answer.get('data')
    if data is None:
        raise SystemExit('arm %s was refused: %s' % (arm, answer.get('error')))
    return data


def spent_on(frame, candidates, by_groups=False):
    began = time.perf_counter()
    answer = a_call(frame, candidates, by_groups)
    return (time.perf_counter() - began) * 1000000.0, answer


cold = mmdm.invoke_operator('derived_store')['data']
#   The one call every later one reads for free: the export preview's world walked over the whole range, and the first
#   placement of this asset's surface. It is timed here, it is reported on its own line, and it is in no sample below.
one_time, _answer = spent_on(frames[0], None)
warm = mmdm.invoke_operator('derived_store')['data']
samples = {name: [] for name, _candidates, _by_groups in ARMS}
answers = {name: {} for name, _candidates, _by_groups in ARMS}
groups_of = {}
for _round in range(rounds):
    per_frame = {name: [] for name, _candidates, _by_groups in ARMS}
    for frame in frames:
        #   One untimed call per frame: the frame's pose is read through the table once before its samples, so every
        #   sample below is the same warm call and no arm pays for the first read of a frame the others do not.
        a_call(frame, None)
        for name, candidates, by_groups in ARMS:
            for _call in range(calls):
                spent, answer = spent_on(frame, candidates, by_groups)
                per_frame[name].append(spent)
                if _call == 0:
                    data = the_data(answer, name)
                    answers[name][str(frame)] = data.get('candidates')
                    if by_groups:
                        groups_of[str(frame)] = data.get('groups')
    for name in samples:
        samples[name].append(per_frame[name])
state = mmdm.invoke_operator('state')['data']
result = {'samples': samples,
          'candidates_per_call': {name: len(candidates) if candidates else 0
                                  for name, candidates, _by_groups in ARMS},
          'one_time_us': one_time,
          'store': {'cold': {'builds': cold.get('crossings_geometry_builds'),
                             'pose_table': (cold.get('held') or {}).get('pose_table'),
                             'geometry': (cold.get('held') or {}).get('crossings_geometry')},
                    'warm': {'builds': warm.get('crossings_geometry_builds'),
                             'pose_table': (warm.get('held') or {}).get('pose_table'),
                             'geometry': (warm.get('held') or {}).get('crossings_geometry')}},
          'names': {str(index): NAMES.get(index) for index in (wrist_bone, foot_bone, root_bone)},
          'groups': {'arm': len(ARM), 'torso': len(TORSO), 'answers': groups_of},
          'state': {key: state.get(key) for key in ('model_name', 'bones', 'frame', 'start_frame',
                                                    'max_key_frame', 'physics', 'preview')},
          'answers': answers}
print('@RESULT@' + json.dumps(result, ensure_ascii=False))
'''

OPENING_TAIL = ("mmdm.invoke_operator('switch_physics', on=True)\n"
                "mmdm.invoke_operator('set_preview', name='export')\n"
                "mmdm.invoke_operator('set_frame', frame=frames[0])\n"
                "mmdm.invoke_operator('dump_bones', output=bones_path)\n")

NOTES = {
    "wrist_scan_one_call": "one call carrying the coarse turns of this skeleton's wrist bone about one axis and asking"
                           " for no reading of the frame itself: a sample is that call's cost over the candidates it"
                           " carried, so it reads as the per-candidate price of a scan written the way a solver writes"
                           " it",
    "foot_scan_one_call": "the same one call for the foot bone, whose turn carries a shorter chain than the wrist",
    "root_scan_one_call": "the same one call for the root bone, whose turn moves the whole skeleton below it",
    "zero_turn_one_call": "one call carrying a single zero turn, which is this frame's own reading: the frame's settle,"
                          " then the frame's skin, the preparation of its points and the walk of every pair - the one"
                          " call shape that pays that walk",
    "groups_one_call": "the frame's own reading as zero_turn_one_call, over the arm against the torso and at the"
                        " deeper reach that pair is read at: the two groups are named by this item's own words, the"
                        " torso's names taken out of the arm's because a torso word is a substring of a wrist bone's"
                        " name. A sample is that whole call, and the difference against zero_turn_one_call is what"
                        " naming groups buys at a reach the whole-model read cannot afford",
    "wrist_single_one_call": "one call carrying a single turn of the wrist bone: the same kind of candidate as the scan"
                             " arm, with the call's fixed work spread over one candidate instead of over the scan",
    "foot_single_one_call": "the same one-candidate call for the foot bone",
    "root_single_one_call": "the same one-candidate call for the root bone",
    "settle_only": "one call that names no candidate at all: the frame's settle through the pose table and nothing"
                   " else, with no candidate to skin, prepare or query",
}

UNIT_OF_A_CANDIDATE = "us/candidate"
UNIT_OF_A_CALL = "us"


def measure_script(model, motion):
    return (MEASURE_SCRIPT.replace("@OPENING@", door.door_script(model, motion) + OPENING_TAIL)
            .replace("@RESULT@", RESULT_MARK))


def write_script(env, model, motion):
    path = os.path.join(env.tmp("scripts"), "crossings-call-cost.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(measure_script(model, motion))
    return path


def payload_of(code, stdout, stderr):
    if code != 0:
        raise RuntimeError("the measuring process exited %d: %s"
                           % (code, (stdout + stderr).strip()[-800:]))
    for line in (stdout or "").splitlines():
        if line.startswith(RESULT_MARK):
            payload = json.loads(line[len(RESULT_MARK):])
            samples = payload.get("samples") or {}
            carried = payload.get("candidates_per_call") or {}
            missing = [name for name in NOTES if name not in samples or name not in carried]
            if missing:
                raise RuntimeError("the measuring process handed back no arm %s"
                                   % ", ".join(sorted(missing)))
            empty = [name for name in NOTES if not any(samples[name])]
            if empty:
                raise RuntimeError("the measuring process handed back no sample for the arm %s"
                                   % ", ".join(sorted(empty)))
            return payload
    raise RuntimeError("the measuring process printed no %s line: %s"
                       % (RESULT_MARK.strip(), (stdout + stderr).strip()[-800:]))


def _parts(env, key):
    return [part.strip() for part in str(env.params[key]).split(",") if part.strip()]


def _number(env, key):
    try:
        return float(env.params[key])
    except (TypeError, ValueError):
        raise ValueError("%s is a number" % key)


def _whole(env, key, least):
    try:
        value = int(env.params[key])
    except (TypeError, ValueError):
        raise ValueError("%s is a whole number" % key)
    if value < least:
        raise ValueError("%s is at least %d" % (key, least))
    return value


def parameters(env):
    rounds = _whole(env, "rounds", 1)
    calls = _whole(env, "calls", 1)
    pairs_at_most = _whole(env, "k", 0)
    if pairs_at_most > PAIRS_AT_MOST:
        raise ValueError("k is at most %d, the most one candidate's answer carries" % PAIRS_AT_MOST)
    try:
        frames = [int(part) for part in _parts(env, "frames")]
    except ValueError:
        raise ValueError("frames is a comma separated list of whole frames")
    if not frames or any(frame < 0 for frame in frames):
        raise ValueError("frames names at least one frame and none of them is negative")
    try:
        angles = [float(part) for part in _parts(env, "angles-degrees")]
        axis = [float(part) for part in _parts(env, "axis")]
    except ValueError:
        raise ValueError("angles-degrees and axis are comma separated lists of numbers")
    if not angles:
        raise ValueError("angles-degrees names at least one angle")
    if len(axis) != 3 or not any(axis):
        raise ValueError("axis is three numbers, not all zero")
    reach_cm = _number(env, "reach-cm")
    if not reach_cm > 0.0:
        raise ValueError("reach-cm is greater than zero: it is the distance past which a depth reads as zero")
    min_depth_cm = _number(env, "min-depth-cm")
    if not 0.0 <= min_depth_cm < reach_cm:
        raise ValueError("min-depth-cm is not negative and stands below reach-cm: it is the floor a crossing is"
                         " counted above")
    group_min_depth_cm = _number(env, "group-min-depth-cm")
    if not 0.0 <= group_min_depth_cm:
        raise ValueError("group-min-depth-cm is not negative: it is the floor the group pair is counted above")
    group_reach_cm = _number(env, "group-reach-cm")
    if not group_reach_cm > group_min_depth_cm:
        raise ValueError("group-reach-cm is greater than group-min-depth-cm: the group pair is read in the band"
                         " between them")
    arm_words = _parts(env, "arm-words")
    torso_words = _parts(env, "torso-words")
    if not arm_words or not torso_words:
        raise ValueError("arm-words and torso-words each name at least one word a bone name carries")
    single_degrees = _number(env, "single-degrees")
    bones = (_whole(env, "wrist-bone", 0), _whole(env, "foot-bone", 0), _whole(env, "root-bone", 0))
    return (rounds, calls, frames, angles, axis, single_degrees, reach_cm, pairs_at_most, bones,
            min_depth_cm, group_reach_cm, group_min_depth_cm, arm_words, torso_words)


def text_of(values):
    return ",".join(str(value) for value in values)


def per_frame_answers(answered, field):
    return {frame: [candidate.get(field) for candidate in candidates or []]
            for frame, candidates in answered.items()}


def measure(env):
    (rounds, calls, frames, angles, axis, single_degrees, reach_cm, pairs_at_most, bones,
     min_depth_cm, group_reach_cm, group_min_depth_cm, arm_words, torso_words) = parameters(env)
    model = env.asset("model")
    motion = env.asset("motion")
    bones_path = os.path.join(env.tmp("bones"), "bones.jsonl")
    script = write_script(env, model, motion)
    code, stdout, stderr = env.run_product(
        ["python", script, "--", model, motion, bones_path, text_of(frames), text_of(angles),
         text_of(axis), bones[0], bones[1], bones[2], reach_cm, pairs_at_most, single_degrees,
         rounds, calls, min_depth_cm, group_reach_cm, group_min_depth_cm, text_of(arm_words),
         text_of(torso_words)])
    payload = payload_of(code, stdout, stderr)
    carried = payload["candidates_per_call"]
    arms = {}
    for name, note in NOTES.items():
        per_call = int(carried[name])
        arms[name] = {"unit": UNIT_OF_A_CANDIDATE if per_call else UNIT_OF_A_CALL, "note": note,
                      "rounds": [{"round": index + 1, "calls": len(values),
                                  "values": [spent / per_call if per_call else spent for spent in values]}
                                 for index, values in enumerate(payload["samples"][name])]}
    state = payload.get("state") or {}
    cold = (payload.get("store") or {}).get("cold") or {}
    warm = (payload.get("store") or {}).get("warm") or {}
    names = payload.get("names") or {}
    groups = payload.get("groups") or {}
    readings = {"one_time.us": payload.get("one_time_us"),
                "one_time.builds_after": warm.get("builds"),
                "one_time.builds_before": cold.get("builds"),
                "store.pose_table_bytes": warm.get("pose_table"),
                "store.crossings_geometry_bytes": warm.get("geometry"),
                "params.rounds": rounds, "params.calls": calls, "params.frames": frames,
                "params.angles_degrees": angles, "params.single_degrees": single_degrees,
                "params.axis": axis, "params.reach_cm": reach_cm, "params.k": pairs_at_most,
                "params.min_depth_cm": min_depth_cm,
                "params.group_reach_cm": group_reach_cm, "params.group_min_depth_cm": group_min_depth_cm,
                "params.arm_words": arm_words, "params.torso_words": torso_words,
                "groups.arm_bones": groups.get("arm"), "groups.torso_bones": groups.get("torso"),
                "groups.echo": groups.get("answers"),
                "params.wrist_bone": bones[0], "params.foot_bone": bones[1], "params.root_bone": bones[2],
                "bones.wrist": names.get(str(bones[0])), "bones.foot": names.get(str(bones[1])),
                "bones.root": names.get(str(bones[2])),
                "samples.order": "one round visits params.frames in order, params.calls samples per frame"}
    for name in NOTES:
        readings["candidates_per_call." + name] = int(carried[name])
        answered = (payload.get("answers") or {}).get(name) or {}
        readings["delta_hits." + name] = per_frame_answers(answered, "delta_hits")
        readings["touched_hits." + name] = per_frame_answers(answered, "touched_hits")
        readings["frame_hits." + name] = per_frame_answers(answered, "frame_hits")
        readings["touched_deepest_cm." + name] = per_frame_answers(answered, "touched_deepest_cm")
        readings["delta_depth." + name] = per_frame_answers(answered, "delta_depth")
        readings["frame_deepest_cm." + name] = per_frame_answers(answered, "frame_deepest_cm")
        readings["pairs." + name] = {frame: [candidate.get("pairs") for candidate in candidates or []]
                                     for frame, candidates in answered.items()}
    for key in ("model_name", "bones", "frame", "start_frame", "max_key_frame", "physics", "preview"):
        readings["session." + key] = state.get(key)
    return {"arms": arms, "readings": readings}
