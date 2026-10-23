#!/usr/bin/env python3
"""第四刀（票 07）：删掉的三条是前置（fixture 的骨名与模式表、FK 形状 90 度）与别处已有的同一件事（默认 profile 的输入读数在 test_78/test_79 里）。重新立 FK 形状的条件：它成为 90 度之外的一条产品声明。"""
# -*- coding: utf-8 -*-
import json
import math
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _extra in (HERE, os.path.join(ROOT, "tools")):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

import hashing  # noqa: E402
import pmx_limits  # noqa: E402

import tmp_root

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
PROFILE = os.path.join(ROOT, "profiles", "stable.json")
SUBSTEPS = 2
END = 120
STEADY_FROM = 100
STEADY = tuple(range(STEADY_FROM, END + 1))
TMP = tmp_root.tmp_dir("t76-physics-hang")

FIXTURE_MODEL = "assets/fixtures/chain-mode2-hang.pmx"
FIXTURE_MOTION = "assets/fixtures/chain-mode2-hang.vmd"
CONTROL_MODEL = "assets/fixtures/chain-mode1-hang.pmx"
CONTROL_MOTION = "assets/fixtures/chain-mode1-hang.vmd"

FIXTURE_POSITION_RATIO = 0.25
# 方向对齐阈值：真资产锚在采集（领带最坏 2.36 度 / 髪远端 5.14 度 ⇒ 6.4 / 2.9 倍余量），样机侧是 90 度的 1/6。
HANG_LIMIT_DEG = 15.0
CONTROL_ANGLE_MARGIN = 0.6
CONTROL_POSITION_MARGIN = 2.0

# 刚体模式字节：0 = 随骨、1 = 物理、2 = 物理 + 骨位置。
MODE_FOLLOW_BONE = 0
MODE_PHYSICS = 1
MODE_PHYSICS_AND_BONE = 2

NAME_WIDTH = 12


def absolute(relative):
    return os.path.join(ROOT, relative.replace("/", os.sep))


def sha256_of(path):
    # 盘上字节的 sha256 用 tools/hashing.py 那一份：只算字节，不做行尾归一化。
    return hashing.sha256_file(path)


def distance(a, b):
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))


def subtract(a, b):
    return tuple(a[i] - b[i] for i in range(3))


def position(matrix):
    return (matrix[3], matrix[7], matrix[11])


def rotation(matrix):
    return ((matrix[0], matrix[1], matrix[2]), (matrix[4], matrix[5], matrix[6]),
            (matrix[8], matrix[9], matrix[10]))


def angle_from_down(vector):
    length = math.sqrt(sum(value * value for value in vector))
    if length == 0.0:
        return 0.0
    return math.degrees(math.acos(max(-1.0, min(1.0, -vector[1] / length))))


def rotation_angle_deg(a, b):
    trace = sum(a[i][j] * b[i][j] for i in range(3) for j in range(3))
    return math.degrees(math.acos(max(-1.0, min(1.0, (trace - 1.0) / 2.0))))



def bone_rigid_modes(model):
    modes = {}
    for body in model["rigid_bodies"]:
        bone = body["bone"]
        if 0 <= bone < len(model["bones"]):
            modes[bone] = max(modes.get(bone, 0), body["mode"])
    return modes


def chain_angular_stiffness(model, members):
    host = set(members)
    found = []
    for joint in model["joints"]:
        bones = set()
        for index in (joint["rigid_body_a"], joint["rigid_body_b"]):
            if 0 <= index < len(model["rigid_bodies"]):
                bones.add(model["rigid_bodies"][index]["bone"])
        if bones & host:
            found.append(min(joint["angular_stiffness"]))
    return min(found) if found else None


def chains(model, mode):
    modes = bone_rigid_modes(model)
    bones = model["bones"]
    children = {}
    for index, bone in enumerate(bones):
        if bone["parent"] >= 0:
            children.setdefault(bone["parent"], []).append(index)
    groups = {}
    for index in sorted(index for index, value in modes.items() if value == mode):
        parent = bones[index]["parent"]
        top = index
        while parent >= 0 and modes.get(parent) == mode:
            top = parent
            parent = bones[parent]["parent"]
        groups.setdefault(top, []).append(index)
    out = []
    for top, members in sorted(groups.items()):
        members = sorted(members)
        inside = {bones[index]["parent"] for index in members}
        tails = [index for index in members if index not in inside]
        deepest = max(tails) if tails else members[-1]
        judged = [index for index in members
                  if bones[index]["parent"] >= 0 and modes.get(bones[index]["parent"]) == mode]
        depths = {}
        for index in judged:
            depth, walk = 0, bones[index]["parent"]
            while walk >= 0 and modes.get(walk) == mode:
                depth += 1
                walk = bones[walk]["parent"]
            depths[index] = depth
        member_set = set(members)
        out.append({
            "root": top,
            "members": members,
            "names": [bones[index]["name"] for index in members],
            "judged": judged,
            "depths": depths,
            "deepest": deepest,
            "descendants": sorted({child for index in members for child in children.get(index, [])
                                   if child not in member_set}),
            "offsets": {index: distance(bones[index]["origin"], bones[bones[index]["parent"]]["origin"])
                        for index in members if bones[index]["parent"] >= 0},
            "stiffness": chain_angular_stiffness(model, members),
        })
    return out


def run_bake(model, motion, tag, physics=True):
    directory = os.path.join(TMP, tag)
    os.makedirs(directory, exist_ok=True)
    truth = os.path.join(directory, "ground-truth.jsonl")
    if os.path.isfile(truth):
        os.remove(truth)
    argv = [MMDM, "bake", "--model", model, "--output-dir", directory, "--start", "0", "--end", str(END),
            "--physics", "on" if physics else "off", "--ground-truth", truth]
    if motion:
        argv += ["--motion", motion]
    if physics:
        argv += ["--profile", PROFILE, "--substeps", str(SUBSTEPS)]
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=ROOT)
    if proc.returncode != 0:
        raise AssertionError("bake failed (%s):\n%s" % (tag, (proc.stdout or "") + (proc.stderr or "")))
    frames = {}
    with open(truth, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            record = json.loads(line)
            frames.setdefault(int(record["frame"]), {})[int(record["idx"])] = record
    if not frames:
        raise AssertionError("bake --ground-truth wrote no frame at all (%s)" % tag)
    manifest = None
    manifest_path = os.path.join(directory, "manifest.json")
    if os.path.isfile(manifest_path):
        with open(manifest_path, encoding="utf-8") as handle:
            manifest = json.load(handle)
    return proc, frames, manifest


def world(frames, frame, index):
    return frames[frame][index]["m"]


def arm_at(model, chain, index):
    bones = model["bones"]
    pivot = bones[chain["root"]]["parent"]
    return distance(bones[index]["origin"], bones[pivot]["origin"]) if pivot >= 0 else 0.0


def displacement(frames_on, frames_off, index, window):
    worst_frame, worst_units = None, 0.0
    for frame in window:
        units = distance(position(world(frames_on, frame, index)), position(world(frames_off, frame, index)))
        if worst_frame is None or units > worst_units:
            worst_frame, worst_units = frame, units
    return worst_frame, worst_units



def measure_positions(model, frames_on, frames_off, chain, window, bound_of):
    rows = []
    for index in chain["judged"]:
        frame, units = displacement(frames_on, frames_off, index, window)
        rows.append({"bone": model["bones"][index]["name"], "index": index, "frame": frame,
                     "bound": bound_of(index), "units": units, "rule": "per-bone"})
    rows.sort(key=lambda row: row["units"] - row["bound"])
    return rows, [row for row in rows if row["units"] <= row["bound"]]


def describe_positions(rows):
    return "\n".join("  %-*s frame %3d: expected > %.6f units (%s), got %.6f units (short by %.6f)"
                     % (NAME_WIDTH, row["bone"], row["frame"], row["bound"], row["rule"], row["units"],
                        row["units"] - row["bound"]) for row in rows)


def measure_directions(model, frames, chain, window, indices=None):
    rows = []
    for index in (chain["judged"] if indices is None else indices):
        parent = model["bones"][index]["parent"]
        worst_frame, worst_degrees = None, 0.0
        for frame in window:
            vector = subtract(position(world(frames, frame, index)), position(world(frames, frame, parent)))
            degrees = angle_from_down(vector)
            if worst_frame is None or degrees > worst_degrees:
                worst_frame, worst_degrees = frame, degrees
        rows.append({"bone": model["bones"][index]["name"], "index": index, "frame": worst_frame,
                     "degrees": worst_degrees})
    rows.sort(key=lambda row: -row["degrees"])
    return rows


def describe_directions(rows):
    return "\n".join("  %-*s frame %3d: expected <= %.1f degrees, got %.3f degrees"
                     % (NAME_WIDTH, row["bone"], row["frame"], HANG_LIMIT_DEG, row["degrees"])
                     for row in rows)



class FixtureHangTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.model = pmx_limits.read(absolute(FIXTURE_MODEL))
        cls.control_model = pmx_limits.read(absolute(CONTROL_MODEL))
        cls.chain = chains(cls.model, MODE_PHYSICS_AND_BONE)[0]
        cls.control_chain = chains(cls.control_model, MODE_PHYSICS)[0]
        cls.on_proc, cls.on, cls.on_manifest = run_bake(FIXTURE_MODEL, FIXTURE_MOTION, "fixture-mode2-on")
        cls.off_proc, cls.off, cls.off_manifest = run_bake(FIXTURE_MODEL, FIXTURE_MOTION,
                                                           "fixture-mode2-off", physics=False)
        cls.control_proc, cls.control, cls.control_manifest = run_bake(CONTROL_MODEL, CONTROL_MOTION,
                                                                      "fixture-mode1-on")
        cls.control_off_proc, cls.control_off, _ = run_bake(CONTROL_MODEL, CONTROL_MOTION,
                                                            "fixture-mode1-off", physics=False)

    def bound(self, index):
        return FIXTURE_POSITION_RATIO * arm_at(self.model, self.chain, index)

    def test_the_two_fixtures_differ_only_in_the_rigid_body_mode_bytes(self):
        with open(absolute(FIXTURE_MODEL), "rb") as handle:
            first = handle.read()
        with open(absolute(CONTROL_MODEL), "rb") as handle:
            second = handle.read()
        self.assertEqual(len(first), len(second), "the two PMX files have different lengths")
        diffs = [offset for offset in range(len(first)) if first[offset] != second[offset]]
        self.assertEqual(len(diffs), 5, "the byte difference of the two PMX files is not those 5 bytes: %d (%r)" % (len(diffs), diffs))
        pairs = sorted({(first[offset], second[offset]) for offset in diffs})
        self.assertEqual(pairs, [(MODE_PHYSICS_AND_BONE, MODE_PHYSICS)],
                         "the differing bytes are not those 5 (first mode 2, second mode 1), but %r" % (pairs,))
        self.assertEqual(self.model["bones"], self.control_model["bones"], "the bone sections of the two differ")
        self.assertEqual(self.model["joints"], self.control_model["joints"], "the joint sections of the two differ")
        strip_mode = lambda bodies: [{key: value for key, value in body.items() if key != "mode"}
                                     for body in bodies]
        self.assertEqual(strip_mode(self.model["rigid_bodies"]), strip_mode(self.control_model["rigid_bodies"]),
                         "the rigid-body sections of the two differ in more than the mode")
        self.assertEqual([body["mode"] for body in self.control_model["rigid_bodies"]],
                         [MODE_FOLLOW_BONE, MODE_PHYSICS, MODE_PHYSICS, MODE_PHYSICS, MODE_PHYSICS,
                          MODE_PHYSICS])
        self.assertEqual(sha256_of(absolute(FIXTURE_MOTION)), sha256_of(absolute(CONTROL_MOTION)),
                         "the two motions are not byte-for-byte identical (then the two arms differ by more than the mode byte)")


if __name__ == "__main__":
    unittest.main(verbosity=2)
