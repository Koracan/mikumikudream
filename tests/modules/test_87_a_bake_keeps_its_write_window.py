#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 06：烘焙收一个写窗口，种子仍是起始帧。六条判据读一次算子调用口的答案、产物里的帧与产物清单里的一组数。"""
import copy
import json
import os
import struct
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root                                                        # noqa: E402
from control_port_support import run_code, wait_for_the_export          # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow             # noqa: E402

TMP = tmp_root.tmp_dir("t482-a-bake-keeps-its-write-window")
TEMP_ROOT = os.path.join(TMP, "temp")
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
MOTION = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.vmd")
#: 夹具那一份动作把键放在第 0 与第 40 帧；再写第 100 帧那个键，最大有键帧就是它。
START = 0
LAST_KEY = 100
FIXTURE_KEYS = (0, 40)
SOURCE_KEYS = FIXTURE_KEYS + (LAST_KEY,)
#: 三格形态键：中间那一格落在每一个窗口里，两头那两格分别伸到左界之外与右界之外。
MORPH_KEYS = ((0, 0.25), (50, 0.75), (90, 0.125))
#: 左界给起始帧加十帧；右界越过最大有键帧二十帧；另一个窗口两头都落在源键之间。
CUT = START + 10
PAST = LAST_KEY + 20
NARROW_FIRST = 20
NARROW_LAST = 60
#: 另开一份起始帧在中间的会话：左界早于起始帧那一条要在那里拒。
FAR_START = 50
FAR_FIRST = FAR_START - 10
#: 一次走得很久的烘焙：算子必须在它跑完之前就答，进度按帧一格一格地报。
LONG_LAST = 600
ROD = "\u68d2"
PIVOT = "\u652f\u70b9"
MORPH = "\u30c6\u30b9\u30c8\u62bc\u4e0a"
MARK = "[T482] "
WINDOW_TOLERANCE = 1e-5

FULL = os.path.join(TMP, "full.vmd")
AT_THE_START = os.path.join(TMP, "at-the-start-frame.vmd")
WINDOWED = os.path.join(TMP, "windowed.vmd")
NARROW = os.path.join(TMP, "narrow.vmd")
PAST_KEYS = os.path.join(TMP, "past-the-keys.vmd")
REFUSED_BEFORE_START = os.path.join(TMP, "refused-before-the-start-frame.vmd")
REFUSED_BACKWARDS = os.path.join(TMP, "refused-backwards.vmd")
FAR_REFUSED = os.path.join(TMP, "far-refused.vmd")
FAR_ACCEPTED = os.path.join(TMP, "far-accepted.vmd")
LONG = os.path.join(TMP, "a-long-window.vmd")
PRODUCTS = (FULL, AT_THE_START, WINDOWED, NARROW, PAST_KEYS, REFUSED_BEFORE_START, REFUSED_BACKWARDS,
            FAR_REFUSED, FAR_ACCEPTED, LONG)

CALLS = """
import json
import os

import mmdm


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": True, "data": answer.get("data"), "error": answer.get("error") or ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None, "text": str(exc)[:400],
                "error": (held or {}).get("error") if isinstance(held, dict) else None}


def temp_entries():
    return sorted(os.listdir(__TEMP__))
"""

PREPARE = CALLS + """
out = {}
out["session"] = call("new_project")
if __START__:
    out["start"] = call("set_start_frame", frame=__START__)
call("add_model", path=__MODEL__)
call("select_row", row="model:0")
out["motion"] = call("open_motion", path=__MOTION__)
out["key"] = call("motion_set_key", name=__PIVOT__, frame=__LAST_KEY__, translation=[0.3, 0.0, 0.0])
out["morph_keys"] = [call("motion_set_morph_key", morph=__MORPH__, frame=frame, weight=weight)
                     for frame, weight in __MORPH_KEYS__]
out["timeline"] = call("timeline")
out["temp"] = temp_entries()
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

BAKE = CALLS + """
out = {"answer": call("export_baked_vmd", paths=[__PATH__], **__WINDOW__)}
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

REFUSED = CALLS + """
out = {"answer": call("export_baked_vmd", paths=[__PATH__], **__WINDOW__), "temp": temp_entries(),
       "product": os.path.isfile(__PATH__), "manifest": os.path.isfile(__MANIFEST__)}
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

POSES = CALLS + """
def poses_at(product, frame, output):
    call("new_project")
    session = call("new_project")
    session["profile"] = call("set_profile", profile="none")
    call("add_model", path=__MODEL__)
    call("select_row", row="model:0")
    call("set_frame", frame=0)
    opened = call("open_motion", path=product)
    placed = call("set_frame", frame=frame)
    written = call("dump_bones", output=output)
    rows = {}
    if os.path.isfile(output):
        with open(output, encoding="utf-8") as handle:
            for line in handle:
                row = json.loads(line)
                rows[row["bone"]] = row["m"]
    return {"session": session["ok"], "open": opened["ok"], "frame": placed["ok"], "dump": written["ok"],
            "poses": rows}


out = {"one": poses_at(__ONE__, __FRAME_ONE__, __ONE_OUT__),
       "two": poses_at(__TWO__, __FRAME_TWO__, __TWO_OUT__)}
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

TEMP = CALLS + """
print(__MARK__ + json.dumps({"temp": temp_entries()}, ensure_ascii=False))
"""


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def script_of(text, **values):
    body = text.replace("__MODEL__", repr(MODEL)).replace("__MOTION__", repr(MOTION))
    body = body.replace("__PIVOT__", repr(PIVOT)).replace("__TEMP__", repr(TEMP_ROOT))
    body = body.replace("__MORPH__", repr(MORPH)).replace("__MORPH_KEYS__", repr(list(MORPH_KEYS)))
    body = body.replace("__MARK__", repr(MARK))
    numbers = {"START": START, "LAST_KEY": LAST_KEY}
    numbers.update(values)
    for name in ("START", "LAST_KEY"):
        body = body.replace("__%s__" % name, str(numbers[name]))
    for name, value in values.items():
        if name in ("START", "LAST_KEY"):
            continue
        body = body.replace("__%s__" % name, repr(value))
    return body


def ran(host, script, what):
    answer = run_code(host.port, script)
    if answer.get("status") != "ok":
        raise AssertionError("%s did not run: %s" % (what, fold(json.dumps(answer))))
    for line in (answer.get("stdout") or "").splitlines():
        if line.startswith(MARK):
            return json.loads(line[len(MARK):])
    raise AssertionError("%s printed no reading line: %s" % (what, fold(json.dumps(answer))))


def vmd_frames(path):
    """产物里每一段各自的帧号：骨记录 111 字节、形态 23 字节，属性段只用来跳过。"""
    with open(path, "rb") as handle:
        data = handle.read()
    if data[:20] != b"Vocaloid Motion Data":
        raise AssertionError("%s is not a VMD (the first 20 bytes are %r)" % (path, data[:20]))
    bones = {}
    count = struct.unpack_from("<i", data, 50)[0]
    for index in range(count):
        at = 54 + index * 111
        name = data[at:at + 15].split(b"\x00")[0].decode("cp932", "replace")
        bones.setdefault(name, []).append(struct.unpack_from("<I", data, at + 15)[0])
    at = 54 + count * 111
    morphs = struct.unpack_from("<i", data, at)[0]
    at += 4
    morph_frames = []
    morph_weights = {}
    for _index in range(morphs):
        name = data[at:at + 15].split(b"\x00")[0].decode("cp932", "replace")
        frame, weight = struct.unpack_from("<If", data, at + 15)
        morph_frames.append(frame)
        morph_weights.setdefault(name, []).append((frame, weight))
        at += 23
    cameras = struct.unpack_from("<i", data, at)[0]
    at += 4 + cameras * 61
    lights = struct.unpack_from("<i", data, at)[0]
    at += 4 + lights * 28
    shadows = struct.unpack_from("<i", data, at)[0]
    at += 4 + shadows * 9
    iks = struct.unpack_from("<i", data, at)[0]
    at += 4
    ik_frames = []
    for _index in range(iks):
        frame, _visible, enables = struct.unpack_from("<IBi", data, at)
        ik_frames.append(frame)
        at += 9 + enables * 21
    return {"bones": bones, "morphs": morph_frames, "morph_weights": morph_weights, "ik": ik_frames}


def read_product(path):
    if not os.path.isfile(path):
        return {"missing": True, "bones": {}, "morphs": [], "morph_weights": {}, "ik": []}
    return vmd_frames(path)


def every_frame(frames):
    return sorted(set(frame for group in frames["bones"].values() for frame in group)
                  | set(frames["morphs"]) | set(frames["ik"]))


def manifest_of(product):
    path = os.path.splitext(product)[0] + ".manifest.json"
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def gap(one, two):
    if one is None or two is None:
        return None
    return max(abs(float(a) - float(b)) for a, b in zip(one, two))


def weight_at(keys, frame):
    """一条形态轨在某一帧的权重：两头的键之间线性插值，两头之外取最近的那个键。"""
    if not keys:
        return None
    if frame <= keys[0][0]:
        return keys[0][1]
    if frame >= keys[-1][0]:
        return keys[-1][1]
    for (before, one), (after, two) in zip(keys, keys[1:]):
        if before <= frame <= after:
            span = float(after - before)
            return one if span <= 0.0 else one + (two - one) * (float(frame) - before) / span
    return None


_ARMS = {}


def the_arm():
    if "run" in _ARMS:
        return _ARMS["run"]
    os.makedirs(TMP, exist_ok=True)
    os.makedirs(TEMP_ROOT, exist_ok=True)
    for path in PRODUCTS:
        for stale in (path, os.path.splitext(path)[0] + ".manifest.json"):
            if os.path.isfile(stale):
                os.remove(stale)
    read = {"bakes": {}, "refusals": {}, "products": {}, "far": {}}
    host = PortOnAHostWithNoWindow(label="t482-arm", env={"TMP": TEMP_ROOT, "TEMP": TEMP_ROOT})
    try:
        read["prepare"] = ran(host, script_of(PREPARE), "the session")
        bakes = (("full", FULL, {}),
                 ("at_the_start", AT_THE_START, {"first_frame": START}),
                 ("windowed", WINDOWED, {"first_frame": CUT}),
                 ("narrow", NARROW, {"first_frame": NARROW_FIRST, "last_frame": NARROW_LAST}),
                 ("past", PAST_KEYS, {"last_frame": PAST}),
                 ("long", LONG, {"first_frame": CUT, "last_frame": LONG_LAST}))
        for name, path, window in bakes:
            started = ran(host, script_of(BAKE, PATH=path, WINDOW=window), "the %s bake" % name)
            read["bakes"][name] = {"started": started["answer"], "progress": wait_for_the_export(host.port),
                                  "path": path}
            read["products"][name] = read_product(path)
        refusals = (("before_start", REFUSED_BEFORE_START, {"first_frame": START - 1}),
                    ("backwards", REFUSED_BACKWARDS,
                     {"first_frame": NARROW_LAST, "last_frame": NARROW_FIRST}))
        for name, path, window in refusals:
            read["refusals"][name] = ran(host, script_of(REFUSED, PATH=path, WINDOW=window,
                                                        MANIFEST=os.path.splitext(path)[0] + ".manifest.json"),
                                         "the %s refusal" % name)
        read["far"]["prepare"] = ran(host, script_of(PREPARE, START=FAR_START), "the far session")
        read["far"]["refusal"] = ran(host, script_of(REFUSED, PATH=FAR_REFUSED,
                                                    WINDOW={"first_frame": FAR_FIRST},
                                                    MANIFEST=os.path.splitext(FAR_REFUSED)[0] + ".manifest.json"),
                                     "the refusal before a start frame in the middle")
        started = ran(host, script_of(BAKE, PATH=FAR_ACCEPTED, WINDOW={"first_frame": FAR_START}),
                      "the far session's own bake")
        read["far"]["bake"] = {"started": started["answer"], "progress": wait_for_the_export(host.port),
                               "path": FAR_ACCEPTED}
        read["far"]["product"] = read_product(FAR_ACCEPTED)
        read["compare"] = ran(host, script_of(POSES, ONE=FULL, TWO=WINDOWED, FRAME_ONE=CUT, FRAME_TWO=CUT,
                                              ONE_OUT=os.path.join(TMP, "full-at-cut.jsonl"),
                                              TWO_OUT=os.path.join(TMP, "windowed-at-cut.jsonl")),
                              "the two products at one frame")
        read["past_poses"] = ran(host, script_of(POSES, ONE=PAST_KEYS, TWO=PAST_KEYS,
                                                 FRAME_ONE=LAST_KEY, FRAME_TWO=PAST,
                                                 ONE_OUT=os.path.join(TMP, "past-at-last-key.jsonl"),
                                                 TWO_OUT=os.path.join(TMP, "past-beyond-the-keys.jsonl")),
                                 "the past-the-keys product at two frames")
        read["temp_at_the_end"] = ran(host, script_of(TEMP), "the temporary directory at the end")["temp"]
    finally:
        host.close()
    _ARMS["run"] = read
    return read


def bake_problems(read, name):
    problems = []
    bake = read["bakes"][name]
    answer = bake["started"] or {}
    if answer.get("ok") is not True:
        problems.append("the %s bake was refused: %s"
                        % (name, fold(str(answer.get("text") or answer.get("error")))))
    progress = bake["progress"] or {}
    if progress.get("finished") is not True:
        problems.append("the %s bake never finished: %s" % (name, fold(json.dumps(progress))))
    if progress.get("ok") is not True:
        problems.append("the %s bake did not land a product: %s" % (name, fold(str(progress.get("problem")))))
    return problems


def frames_problems(read, name, first, last, what):
    problems = []
    frames = read["products"][name]
    every = every_frame(frames)
    if not every:
        problems.append("%s carries no key at all" % what)
        return problems
    if every[0] != first:
        problems.append("%s carries its first frame at %r, while the window begins at %d" % (what, every[0], first))
    if every[-1] != last:
        problems.append("%s carries its last frame at %r, while the window ends at %d" % (what, every[-1], last))
    outside = [frame for frame in every if frame < first or frame > last]
    if outside:
        problems.append("%s carries frames outside %d..%d: %r" % (what, first, last, outside[:8]))
    return problems


def landed_sha256(progress):
    """一次烘焙落下的那一份产物的 sha256：批量只写一份模型时它只有一个。"""
    products = (progress or {}).get("products") or []
    return products[0].get("sha256") if len(products) == 1 else None


def default_window_problems(read):
    problems = bake_problems(read, "full")
    timeline = ((read["prepare"] or {}).get("timeline") or {}).get("data") or {}
    if timeline.get("start_frame") != START or timeline.get("max_key_frame") != LAST_KEY:
        problems.append("the session reads start_frame=%r max_key_frame=%r, while the keys run %d..%d"
                        % (timeline.get("start_frame"), timeline.get("max_key_frame"), START, LAST_KEY))
    problems += frames_problems(read, "full", START, LAST_KEY, "a bake with no window")
    problems += bake_problems(read, "at_the_start")
    problems += frames_problems(read, "at_the_start", START, LAST_KEY, "a bake whose left bound is the start frame")
    one = landed_sha256(read["bakes"]["full"]["progress"])
    two = landed_sha256(read["bakes"]["at_the_start"]["progress"])
    if not one or one != two:
        problems.append("naming the start frame as the left bound produced %r, while leaving the window out produced"
                        " %r: the two windows are the same one" % (two, one))
    return problems


def left_bound_problems(read):
    problems = bake_problems(read, "windowed")
    problems += frames_problems(read, "windowed", CUT, LAST_KEY, "a bake whose left bound is frame %d" % CUT)
    compare = read["compare"] or {}
    for name in ("one", "two"):
        arm = compare.get(name) or {}
        if not all(arm.get(key) for key in ("session", "open", "frame", "dump")):
            problems.append("reading %s of the two products failed: %s" % (name, fold(json.dumps(arm))))
    if problems:
        return problems
    poses_one = (compare.get("one") or {}).get("poses") or {}
    poses_two = (compare.get("two") or {}).get("poses") or {}
    if sorted(poses_one) != sorted(poses_two):
        problems.append("the two products name different bones at frame %d: %r vs %r"
                        % (CUT, sorted(poses_one), sorted(poses_two)))
    for name in sorted(set(poses_one) & set(poses_two)):
        where = gap(poses_one[name], poses_two[name])
        if where is None:
            problems.append("bone %r has no world matrix in one of the two products" % (name,))
        elif where > WINDOW_TOLERANCE:
            problems.append("at frame %d the pose of bone %r differs between the default product and the one whose"
                            " window begins there by %.9g" % (CUT, name, where))
    return problems


def before_start_problems(read):
    problems = []
    far_session = (((read["far"] or {}).get("prepare") or {}).get("timeline") or {}).get("data") or {}
    if far_session.get("start_frame") != FAR_START:
        problems.append("the second session reads start_frame=%r, while it was opened on %d"
                        % (far_session.get("start_frame"), FAR_START))
    arms = (("a session that starts at %d" % START, read["refusals"]["before_start"], START - 1, START),
            ("a session that starts at %d" % FAR_START, (read["far"] or {}).get("refusal") or {}, FAR_FIRST,
             FAR_START))
    for name, arm, first, start in arms:
        answer = arm.get("answer") or {}
        if answer.get("ok") is not False:
            problems.append("a window beginning at frame %d, before %s, was accepted" % (first, name))
        if arm.get("product"):
            problems.append("the refused window (%s) left a product file behind" % name)
        if arm.get("manifest"):
            problems.append("the refused window (%s) left a manifest behind" % name)
        if arm.get("temp"):
            problems.append("the refused window (%s) left something in the temporary directory: %r"
                            % (name, arm.get("temp")))
    problems += bake_problems(read, "at_the_start")
    far_bake = (read["far"] or {}).get("bake") or {}
    far_answer = far_bake.get("started") or {}
    if far_answer.get("ok") is not True or (far_bake.get("progress") or {}).get("ok") is not True:
        problems.append("the same session refused a window that begins at its own start frame (%d): %s"
                        % (FAR_START, fold(str(far_answer.get("text") or far_answer.get("error")))))
    else:
        far_frames = every_frame((read["far"] or {}).get("product") or {})
        if not far_frames or far_frames[0] != FAR_START:
            problems.append("the accepted window beginning at %d produced a product whose first frame is %r"
                            % (FAR_START, far_frames[0] if far_frames else None))
    return problems


def backwards_problems(read):
    arm = read["refusals"]["backwards"]
    answer = arm.get("answer") or {}
    problems = []
    if answer.get("ok") is not False:
        problems.append("a window %d..%d, ending before it begins, was accepted" % (NARROW_LAST, NARROW_FIRST))
    if arm.get("product"):
        problems.append("the refused window left a product file behind")
    if arm.get("manifest"):
        problems.append("the refused window left a manifest behind")
    if arm.get("temp"):
        problems.append("the refused window left something in the temporary directory: %r" % (arm.get("temp"),))
    problems += bake_problems(read, "narrow")
    return problems


def past_the_keys_problems(read):
    problems = bake_problems(read, "past")
    problems += frames_problems(read, "past", START, PAST, "a bake whose right bound is frame %d" % PAST)
    pivot = sorted(read["products"]["past"]["bones"].get(PIVOT) or [])
    if pivot != list(SOURCE_KEYS):
        problems.append("the pivot bone keeps %r in a window that holds every one of its source keys %r: a frame"
                        " past the last key was given a key nobody wrote" % (pivot, list(SOURCE_KEYS)))
    arms = read["past_poses"] or {}
    first = (arms.get("one") or {}).get("poses") or {}
    second = (arms.get("two") or {}).get("poses") or {}
    if PIVOT not in first or PIVOT not in second:
        problems.append("the pivot bone is missing from the product read back at frames %d and %d"
                        % (LAST_KEY, PAST))
    else:
        where = gap(first[PIVOT], second[PIVOT])
        if where is None or where > WINDOW_TOLERANCE:
            problems.append("at frame %d the pivot bone differs from its own pose at the last key (frame %d) by %r:"
                            " a frame past the last key is a frame with no key" % (PAST, LAST_KEY, where))
    return problems


def manifest_problems(read, manifests=None):
    problems = []
    for name, window in (("full", (START, LAST_KEY)), ("windowed", (CUT, LAST_KEY))):
        path = read["bakes"][name]["path"]
        manifest = manifest_of(path) if manifests is None else manifests.get(name)
        if manifest is None:
            problems.append("the %s product has no manifest beside it" % name)
            continue
        timeline = manifest.get("timeline") or {}
        inputs = manifest.get("physics_inputs") or {}
        if timeline.get("start") != window[0] or timeline.get("end") != window[1]:
            problems.append("the %s manifest reports the window %r..%r, while the call wrote %d..%d"
                            % (name, timeline.get("start"), timeline.get("end"), window[0], window[1]))
        if timeline.get("frames") != window[1] - window[0] + 1:
            problems.append("the %s manifest reports frames=%r, while its own start/end are %r..%r"
                            % (name, timeline.get("frames"), timeline.get("start"), timeline.get("end")))
        if inputs.get("start_frame") != START:
            problems.append("the %s manifest reports physics_inputs.start_frame=%r, while the session starts at %d"
                            % (name, inputs.get("start_frame"), START))
        source = inputs.get("start_frame_source")
        if not source or source == "invocation":
            problems.append("the %s manifest reports physics_inputs.start_frame_source=%r: the seed is the"
                            " session's own start frame, not something the call named" % (name, source))
        outputs = manifest.get("outputs") or []
        if not outputs or outputs[0].get("path") != os.path.basename(path):
            problems.append("the %s manifest names %r as its product, while the file beside it is %r"
                            % (name, (outputs[0].get("path") if outputs else None), os.path.basename(path)))
    return problems


def dense_inside_the_window_problems(read):
    problems = bake_problems(read, "narrow")
    for name, first, last in (("windowed", CUT, LAST_KEY), ("narrow", NARROW_FIRST, NARROW_LAST)):
        pivot = sorted(read["products"][name]["bones"].get(PIVOT) or [])
        if pivot != list(range(first, last + 1)):
            problems.append("in the %s window %d..%d the pivot bone carries %d key(s) from %r to %r, while its source"
                            " keys %r reach outside that window and it must carry every frame inside it"
                            % (name, first, last, len(pivot), pivot[:1], pivot[-1:], list(SOURCE_KEYS)))
    full = sorted(read["products"]["full"]["bones"].get(PIVOT) or [])
    if full != list(SOURCE_KEYS):
        problems.append("in the window that holds every source key of the pivot bone, it carries %r instead of the"
                        " source keys themselves %r" % (full, list(SOURCE_KEYS)))
    return problems


def morph_window_problems(read):
    problems = bake_problems(read, "narrow")
    source = list(MORPH_KEYS)
    full = sorted(read["products"]["full"]["morph_weights"].get(MORPH) or [])
    if full != source:
        problems.append("the product whose window holds every morph key carries %r instead of the source keys %r"
                        % (full, source))
    for name, first, last in (("windowed", CUT, LAST_KEY), ("narrow", NARROW_FIRST, NARROW_LAST)):
        keys = sorted(read["products"][name]["morph_weights"].get(MORPH) or [])
        if [frame for frame, _weight in keys] != list(range(first, last + 1)):
            problems.append("in the %s window %d..%d the morph track carries %d key(s) from %r to %r, while its source"
                            " keys %r reach outside that window and it must carry every frame inside it"
                            % (name, first, last, len(keys), keys[:1], keys[-1:], source))
            continue
        wanted = weight_at(source, first)
        if wanted is None or abs(keys[0][1] - wanted) > WINDOW_TOLERANCE:
            problems.append("in the %s window the morph key at frame %d weighs %r, while the same frame of the source"
                            " keys weighs %r" % (name, first, keys[0][1], wanted))
    return problems


def one_flight_problems(read):
    """一次烘焙一个线程、算子立刻返回、进度逐帧：这三件事只看调用口交出的两格读数。"""
    problems = []
    bake = read["bakes"]["long"]
    started = bake["started"] or {}
    if started.get("ok") is not True:
        problems.append("the long bake was refused: %s"
                        % fold(str(started.get("text") or started.get("error"))))
        return problems
    answer = started.get("data") or {}
    if answer.get("running") is not True or answer.get("finished") is not False:
        problems.append("the call answered with running=%r finished=%r, while the bake it started runs %d frames: an"
                        " export answers before its own end and its progress is read from another call"
                        % (answer.get("running"), answer.get("finished"), LONG_LAST - START + 1))
    progress = bake["progress"] or {}
    walked = LONG_LAST - START + 1
    for key, wanted in (("frames", walked), ("frame_first", 1), ("frame_last", walked), ("frame_total", walked)):
        if progress.get(key) != wanted:
            problems.append("the progress reading reports %s=%r, while the walk runs %d frames from the seed at frame"
                            " %d" % (key, progress.get(key), walked, START))
    if progress.get("per_frame") is not True or progress.get("monotone") is not True:
        problems.append("the progress reading reports per_frame=%r monotone=%r: every frame has to be reported once,"
                        " in order" % (progress.get("per_frame"), progress.get("monotone")))
    if progress.get("ok") is not True:
        problems.append("the long bake did not land a product: %s" % fold(str(progress.get("problem"))))
    problems += frames_problems(read, "long", CUT, LONG_LAST, "a bake of %d frames" % walked)
    return problems


def temporary_directory_problems(read):
    problems = []
    for name in ("full", "at_the_start", "windowed", "narrow", "past", "long"):
        progress = (read["bakes"][name] or {}).get("progress") or {}
        scratch = progress.get("scratch") or ""
        if scratch and os.path.exists(scratch):
            problems.append("the %s bake left its temporary directory %r behind" % (name, scratch))
    if (read["prepare"] or {}).get("temp"):
        problems.append("the session's own start left something in the temporary directory: %r"
                        % ((read["prepare"] or {}).get("temp"),))
    if read.get("temp_at_the_end"):
        problems.append("the temporary directory is not empty after the bakes: %r" % (read.get("temp_at_the_end"),))
    return problems


class ABakeKeepsItsWriteWindowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.read = the_arm()

    def test_the_default_window_runs_from_the_start_frame_to_the_max_key(self):
        problems = default_window_problems(self.read)
        self.assertEqual(problems, [], "\n".join(problems))
        frames = self.read["products"]["full"]
        print("[T482] default window: first=%r last=%r rod keys=%d pivot keys=%r sha=%r"
              % (every_frame(frames)[:1], every_frame(frames)[-1:], len(frames["bones"].get(ROD) or []),
                 sorted(frames["bones"].get(PIVOT) or []),
                 (self.read["bakes"]["full"]["progress"] or {}).get("sha256")))

    def test_a_left_bound_cuts_the_product_and_the_kept_frame_holds_its_pose(self):
        problems = left_bound_problems(self.read)
        self.assertEqual(problems, [], "\n".join(problems))
        compare = self.read["compare"]
        widest = max((gap(compare["one"]["poses"].get(name), compare["two"]["poses"].get(name)) or 0.0)
                     for name in compare["two"]["poses"])
        print("[T482] windowed: first=%r last=%r widest pose gap at frame %d=%.9g"
              % (every_frame(self.read["products"]["windowed"])[:1],
                 every_frame(self.read["products"]["windowed"])[-1:], CUT, widest))

    def test_a_left_bound_before_the_start_frame_is_refused_and_writes_nothing(self):
        problems = before_start_problems(self.read)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T482] refused before the start frame: %s"
              % fold(str((self.read["far"]["refusal"]["answer"] or {}).get("error")))[:240])

    def test_a_window_that_ends_before_it_begins_is_refused_and_writes_nothing(self):
        problems = backwards_problems(self.read)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T482] refused backwards: %s"
              % fold(str((self.read["refusals"]["backwards"]["answer"] or {}).get("error")))[:240])

    def test_a_right_bound_past_the_last_key_is_a_normal_frame(self):
        problems = past_the_keys_problems(self.read)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T482] past the keys: last=%r pivot keys=%r"
              % (every_frame(self.read["products"]["past"])[-1:],
                 sorted(self.read["products"]["past"]["bones"].get(PIVOT) or [])))

    def test_the_manifest_reports_the_window_and_the_seed(self):
        problems = manifest_problems(self.read)
        self.assertEqual(problems, [], "\n".join(problems))
        readings = {}
        for name in ("full", "windowed"):
            manifest = manifest_of(self.read["bakes"][name]["path"])
            readings[name] = {"timeline": manifest.get("timeline"),
                              "seed": (manifest.get("physics_inputs") or {}).get("start_frame"),
                              "seed_source": (manifest.get("physics_inputs") or {}).get("start_frame_source")}
        print("[T482] manifests: %s" % json.dumps(readings, ensure_ascii=False))

    def test_a_bone_whose_source_keys_leave_the_window_is_dense_inside_it(self):
        problems = dense_inside_the_window_problems(self.read)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T482] dense inside the window: %s"
              % json.dumps({name: [group[0], group[-1], len(group)]
                            for name, group in ((name, sorted(self.read["products"][name]["bones"].get(PIVOT) or []))
                                                for name in ("windowed", "narrow"))}))

    def test_the_window_holds_for_morph_keys_too(self):
        problems = morph_window_problems(self.read)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T482] morph keys inside the window: %s"
              % json.dumps({name: [keys[0][0], keys[-1][0], len(keys)]
                            for name, keys in ((name, sorted(self.read["products"][name]["morph_weights"]
                                                             .get(MORPH) or []))
                                               for name in ("windowed", "narrow"))}))

    def test_one_bake_answers_at_once_and_counts_its_frames_one_by_one(self):
        problems = one_flight_problems(self.read)
        self.assertEqual(problems, [], "\n".join(problems))
        progress = self.read["bakes"]["long"]["progress"]
        print("[T482] one flight: frames=%r first=%r last=%r total=%r per_frame=%r monotone=%r"
              % (progress.get("frames"), progress.get("frame_first"), progress.get("frame_last"),
                 progress.get("frame_total"), progress.get("per_frame"), progress.get("monotone")))

    def test_the_bakes_left_nothing_in_the_temporary_directory(self):
        problems = temporary_directory_problems(self.read)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T482] temporary directory after the bakes: %r" % (self.read.get("temp_at_the_end"),))


class TheDoctoredReadingsGoRedTest(unittest.TestCase):
    """反证：只改判据这一侧的读数，它们各自必须红。"""

    def doctored(self, change):
        read = copy.deepcopy(the_arm())
        change(read)
        return read

    def test_a_product_whose_first_frame_is_not_the_start_frame_is_red(self):
        def change(read):
            read["products"]["full"] = {"bones": {PIVOT: [CUT, LAST_KEY]}, "morphs": [], "morph_weights": {},
                                        "ik": []}
        problems = default_window_problems(self.doctored(change))
        self.assertTrue(problems, "产物从起始帧之后才开始，被接受了")
        self.assertIn("first frame", " ".join(problems))
        print("[T482] counter-proof (a product that starts late): %s" % problems[0][:200])

    def test_a_sparse_bone_inside_a_cut_window_is_red(self):
        def change(read):
            read["products"]["windowed"]["bones"][PIVOT] = [0, 40, LAST_KEY]
        problems = dense_inside_the_window_problems(self.doctored(change))
        self.assertTrue(problems, "一根源键跨出窗口的骨却只搬了源键，被接受了")
        self.assertIn("must carry every frame", " ".join(problems))
        print("[T482] counter-proof (a bone that kept its sparse keys): %s" % problems[0][:200])

    def test_a_morph_track_that_kept_a_frame_outside_the_window_is_red(self):
        def change(read):
            read["products"]["windowed"]["morph_weights"].setdefault(MORPH, []).insert(0, (0, 0.25))
        problems = morph_window_problems(self.doctored(change))
        self.assertTrue(problems, "产物里留下一格窗口之外的形态键被接受了")
        self.assertIn("must carry every frame", " ".join(problems))
        print("[T482] counter-proof (a morph key outside the window): %s" % problems[0][:200])

    def test_a_manifest_whose_seed_moved_to_the_window_is_red(self):
        manifests = {"full": {"timeline": {"start": START, "end": LAST_KEY, "frames": LAST_KEY - START + 1},
                              "physics_inputs": {"start_frame": START, "start_frame_source": "session_start_frame"},
                              "outputs": [{"path": os.path.basename(FULL)}]},
                     "windowed": {"timeline": {"start": CUT, "end": LAST_KEY, "frames": LAST_KEY - CUT + 1},
                                  "physics_inputs": {"start_frame": CUT, "start_frame_source": "session_start_frame"},
                                  "outputs": [{"path": os.path.basename(WINDOWED)}]}}
        problems = manifest_problems(the_arm(), manifests=manifests)
        self.assertTrue(problems, "窗口左界当成种子的清单被接受了")
        self.assertIn("physics_inputs.start_frame", " ".join(problems))
        print("[T482] counter-proof (a manifest whose seed is the window's left): %s" % problems[0][:200])

    def test_a_manifest_that_reports_the_default_window_is_red(self):
        manifests = {"full": {"timeline": {"start": START, "end": LAST_KEY, "frames": LAST_KEY - START + 1},
                              "physics_inputs": {"start_frame": START, "start_frame_source": "session_start_frame"},
                              "outputs": [{"path": os.path.basename(FULL)}]},
                     "windowed": {"timeline": {"start": START, "end": LAST_KEY, "frames": LAST_KEY - START + 1},
                                  "physics_inputs": {"start_frame": START, "start_frame_source": "session_start_frame"},
                                  "outputs": [{"path": os.path.basename(WINDOWED)}]}}
        problems = manifest_problems(the_arm(), manifests=manifests)
        self.assertTrue(problems, "报着默认窗口的清单被接受了")
        self.assertIn("reports the window", " ".join(problems))
        print("[T482] counter-proof (a manifest that reports the default window): %s" % problems[0][:200])

    def test_a_key_invented_past_the_last_key_is_red(self):
        def change(read):
            read["products"]["past"]["bones"][PIVOT] = list(SOURCE_KEYS) + [LAST_KEY + 5]
        problems = past_the_keys_problems(self.doctored(change))
        self.assertTrue(problems, "窗口里头多出来一个没人写过的键被接受了")
        self.assertIn("nobody wrote", " ".join(problems))
        print("[T482] counter-proof (a key invented past the last key): %s" % problems[0][:200])

    def test_a_refusal_that_wrote_a_file_is_red(self):
        def change(read):
            read["refusals"]["backwards"]["product"] = True
            read["refusals"]["backwards"]["answer"]["ok"] = True
        problems = backwards_problems(self.doctored(change))
        self.assertTrue(problems, "一个被接受、还写下了文件的窗口被放过了")
        self.assertIn("product file behind", " ".join(problems))
        print("[T482] counter-proof (a refused window that wrote): %s" % problems[0][:200])

    def test_a_progress_that_is_not_one_report_per_frame_is_red(self):
        def change(read):
            read["bakes"]["long"]["progress"]["per_frame"] = False
        problems = one_flight_problems(self.doctored(change))
        self.assertTrue(problems, "不逐帧报的进度被接受了")
        self.assertIn("every frame", " ".join(problems))
        print("[T482] counter-proof (a progress that skips frames): %s" % problems[0][:200])

    def test_a_bake_that_left_its_temporary_directory_is_red(self):
        def change(read):
            read["temp_at_the_end"] = ["mmdm-export-baked-vmd-0000-run-1"]
        problems = temporary_directory_problems(self.doctored(change))
        self.assertTrue(problems, "烘完留下的临时目录被放过了")
        self.assertIn("not empty", " ".join(problems))
        print("[T482] counter-proof (a temporary directory left behind): %s" % problems[0][:200])


if __name__ == "__main__":
    unittest.main(verbosity=2)
