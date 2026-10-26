#!/usr/bin/env python3
"""第四刀（票 07）：删掉的两条一条是整段 IK 关的第三次重演（由 test_10 的记录判据判），一条是与 instrument baseline 同形的第二条基线判据。重新立的条件：被删的那条读到的是另一份产品读数。"""
import json
import math
import os
import struct
import subprocess
import unittest
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402

import tmp_root

CLI = os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")
SOURCE = os.path.join(FIXTURES, "single-leg-ik.vmd")
TOGGLE_OFF = os.path.join(FIXTURES, "ik-toggle-off-nocam.vmd")
TMP = tmp_root.tmp_dir("t19-fold")
GOAL = "0.8,0.45,0"
#   控制器的键里写的是"静止位置 -> 目标点"这一段平移：左足ＩＫ 的静止位置是 (0.5, 0.75, 0)。
CONTROLLER_KEY = "0.3,-0.3,0"
#   这一帧的 IK 是开的（源动作的 IK 段是 0 关 / 15 开 / 30 关），所以求值器会解它，折叠照抄那个解。
EDITED_FRAME = 22
HIP, KNEE, ANKLE = "左足", "左ひざ", "左足首"
IK_BONE = "左足ＩＫ"


def parse_vmd(path):
    with open(path, "rb") as handle:
        data = handle.read()
    offset = 50
    bone_count = struct.unpack_from("<I", data, offset)[0]
    offset += 4
    bones = []
    for _ in range(bone_count):
        name = data[offset:offset + 15].split(bytes([0]))[0].decode("cp932", "replace")
        frame = struct.unpack_from("<I", data, offset + 15)[0]
        translate = struct.unpack_from("<3f", data, offset + 19)
        rotate = struct.unpack_from("<4f", data, offset + 31)
        bones.append((name, frame, translate, rotate))
        offset += 111
    morph_count = struct.unpack_from("<I", data, offset)[0]
    offset += 4 + morph_count * 23
    camera_count = struct.unpack_from("<I", data, offset)[0]
    offset += 4 + camera_count * 61
    light_count = struct.unpack_from("<I", data, offset)[0]
    offset += 4 + light_count * 28
    tail = data[offset:]
    ik = None
    for skip in range(0, 10):
        cursor = skip
        try:
            count = struct.unpack_from("<I", tail, cursor)[0]
            cursor += 4
            records = []
            for _ in range(count):
                frame = struct.unpack_from("<I", tail, cursor)[0]
                cursor += 5
                entries = struct.unpack_from("<I", tail, cursor)[0]
                cursor += 4
                pairs = []
                for _ in range(entries):
                    bone = tail[cursor:cursor + 20].split(bytes([0]))[0].decode("cp932", "replace")
                    cursor += 20
                    pairs.append((bone, tail[cursor]))
                    cursor += 1
                records.append((frame, pairs))
            if cursor == len(tail):
                ik = records
                break
        except Exception:
            pass
    if ik is None:
        raise AssertionError("cannot locate the IK section of %s" % path)
    return {"bones": bones, "camera_keys": camera_count, "ik": ik, "size": len(data),
            "sha256": hashing.sha256_bytes(data)}


def tracks_of(parsed):
    out = {}
    for name, frame, translate, rotate in parsed["bones"]:
        out.setdefault(name, []).append((frame, translate, rotate))
    return {name: sorted(entries) for name, entries in out.items()}


def ik_state(parsed, bone):
    state = {}
    for frame, pairs in parsed["ik"]:
        for name, enabled in pairs:
            if name == bone:
                state[frame] = enabled
    return state


def need_cli():
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("%s is missing; remedy: mise run build" % CLI)


def run_cli(*argv):
    need_cli()
    proc = subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT)
    if proc.returncode != 0:
        raise AssertionError(" | ".join(argv) + " failed: " + proc.stdout + proc.stderr)
    return proc


def build_product(tag, goal, fold):
    """抓一帧 = 给控制器（这条链的 IK 骨）写一个键：那一帧从此由它驱动，折叠把求值器解出来的姿态写下来。"""
    graph = os.path.join(TMP, tag + ".ikgraph")
    product = os.path.join(TMP, tag + ".vmd")
    motion = SOURCE
    run_cli("fk_to_ik", "--model", MODEL, "--motion", SOURCE, "--chain", HIP + "," + KNEE,
            "--end", ANKLE, "--bindings", graph)
    if goal is not None:
        motion = os.path.join(TMP, tag + "-keyed.vmd")
        run_cli("motion_set_key", "--model", MODEL, "--motion", SOURCE, "--bone", IK_BONE,
                "--frame", str(EDITED_FRAME), "--translation", CONTROLLER_KEY, "--output", motion)
    run_cli("collapse", "--model", MODEL, "--motion", motion, "--bindings", graph, "--output",
            product, "--pmx_ik_fold", "on" if fold else "off")
    return {"product": product, "motion": motion}


def replay(motion, tag):
    out = os.path.join(TMP, tag + ".jsonl")
    run_cli("dump_bones", "--model", MODEL, "--motion", motion, "--start", "0", "--end", "30",
            "--output", out, "--format", "json")
    frames = {}
    with open(out, encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            row = json.loads(line)
            frames[(row["frame"], row["bone"])] = row["m"]
    return frames


def position(matrix):
    return (matrix[3], matrix[7], matrix[11])


def distance(a, b):
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def worst_position_delta(left, right, frames):
    worst = 0.0
    where = None
    for frame in frames:
        for key, matrix in left.items():
            if key[0] != frame:
                continue
            other = right.get(key)
            if other is None:
                continue
            delta = distance(position(matrix), position(other))
            if delta > worst:
                worst = delta
                where = key
    return worst, where


_CACHE = {}


def products():
    if not _CACHE:
        os.makedirs(TMP, exist_ok=True)
        _CACHE["p1"] = build_product("p1", GOAL, True)
        _CACHE["p2"] = build_product("p2", GOAL, False)
        _CACHE["b4"] = build_product("b4", None, True)
    return _CACHE


def bake_product():
    if "bake" not in _CACHE:
        out = os.path.join(TMP, "bake")
        run_cli("bake", "--model", MODEL, "--motion", SOURCE, "--output-dir", out,
                "--physics", "off")
        names = [n for n in os.listdir(out) if n.endswith(".vmd")]
        if len(names) != 1:
            raise AssertionError("bake should have written exactly one VMD, got %r" % names)
        _CACHE["bake"] = os.path.join(out, names[0])
    return _CACHE["bake"]


class ByteLevelTest(unittest.TestCase):

    def test_the_link_tracks_are_dense_over_the_whole_motion(self):
        tracks = tracks_of(parse_vmd(products()["p1"]["product"]))
        for bone in (HIP, KNEE):
            frames = sorted(frame for frame, _, _ in tracks.get(bone, []))
            self.assertEqual(frames, list(range(0, 31)), "the track of %s is not dense frame by frame over 0..30" % bone)
        source = sorted(frame for frame, _, _ in tracks_of(parse_vmd(products()["p1"]["motion"])).get(IK_BONE, []))
        written = sorted(frame for frame, _, _ in tracks.get(IK_BONE, []))
        self.assertEqual(written, source,
                         "the fold must hand the controller's own track back untouched (the input carries it on %r)"
                         % (source,))
        self.assertEqual(len(written), 3, "this motion's controller carries a key on 0, 22 and 30")

    def test_collapse_carries_the_camera_section_but_bake_does_not(self):
        self.assertEqual(parse_vmd(products()["p1"]["product"])["camera_keys"], 3)
        self.assertEqual(parse_vmd(bake_product())["camera_keys"], 0)


class ReplayTest(unittest.TestCase):
    def test_untouched_frames_match_the_source_and_the_edited_frame_lands_on_the_goal(self):
        source = replay(products()["p1"]["motion"], "src")
        product = replay(products()["p1"]["product"], "p1")
        untouched = [f for f in range(0, 31) if f != EDITED_FRAME]
        worst, where = worst_position_delta(source, product, untouched)
        self.assertLess(worst, 1e-6, "the untouched frames drifted %.9g at %s" % (worst, where))
        goal = tuple(float(v) for v in GOAL.split(","))
        delta = distance(position(product[(EDITED_FRAME, ANKLE)]), goal)
        #   这个残差是求值器自己的（这条链的膝盖限位盒把它夹在那里），不是折叠的：判据用 1e-3 收。
        self.assertLess(delta, 1e-3, "the tip at frame %d is %.9g away from the goal the controller's key names"
                        % (EDITED_FRAME, delta))
        unedited = replay(SOURCE, "src-unedited")
        moved = distance(position(unedited[(EDITED_FRAME, ANKLE)]), position(product[(EDITED_FRAME, ANKLE)]))
        self.assertGreater(moved, 1e-3, "the tip at frame %d hardly moved (%.9g) => this edit has no discriminating power" % (EDITED_FRAME, moved))

    def test_outside_the_edited_frame_the_product_is_bit_identical_to_the_no_edit_pipeline(self):
        baseline = replay(products()["b4"]["product"], "b4")
        product = replay(products()["p1"]["product"], "p1")
        #   控制器自己的那根骨不参与比较：它的轨迹是两个输入之间的差别（一个多了一个键），不是折叠写的。
        differ = sorted(key for key in product
                        if key[1] != IK_BONE and product[key] != baseline.get(key))
        self.assertTrue(differ, "the product is exactly the no-edit baseline => this edit did nothing (no discriminating power)")
        frames = sorted({key[0] for key in differ})
        #   控制器上的那个键只够得着模型自带 IK 醒着的那些帧（源动作的 IK 段：0 关 / 15 开 / 30 关），
        #   它的插值从 0 一路铺到 30，但 IK 关着的地方画面不该动。
        self.assertEqual(frames, list(range(15, 30)),
                         "the frames that differ from the no-edit pipeline are not the window where this model's own "
                         "IK is live: %s" % frames)


class CounterProofTest(unittest.TestCase):
    def test_the_sparse_recipe_without_the_fold_drifts(self):
        source = replay(products()["p2"]["motion"], "src-counter")
        product = replay(products()["p2"]["product"], "p2")
        untouched = [f for f in range(0, 31) if f != EDITED_FRAME]
        worst, where = worst_position_delta(source, product, untouched)
        self.assertGreater(worst, 0.1, "the counter-evidence did not go red (the untouched frames only drifted %.9g at %s) => the criterion has no teeth" % (worst, where))
        tracks = tracks_of(parse_vmd(products()["p2"]["product"]))
        frames = sorted(frame for frame, _, _ in tracks[KNEE])
        self.assertNotEqual(frames, list(range(0, 31)), "the chain-link track of the counter-evidence got denser too => that is not the behaviour ticket 08 asks for")


class BaselineEligibilityTest(unittest.TestCase):
    def test_the_instrument_baseline_is_the_same_curves_with_the_ik_off(self):
        source = parse_vmd(SOURCE)
        baseline = parse_vmd(TOGGLE_OFF)
        self.assertEqual(baseline["bones"], source["bones"],
                         "the bone records of B3 and of the source motion are not bit for bit identical => it is not the same set of curves and cannot serve as the instrument baseline")
        self.assertEqual(ik_state(baseline, IK_BONE), {0: 0, 15: 0, 30: 0}, "the IK of B3 is not off for the whole run")
        self.assertEqual(baseline["camera_keys"], 0, "B3 carries a camera segment => it breaks the 18-20 rule by itself")


if __name__ == "__main__":
    unittest.main()
