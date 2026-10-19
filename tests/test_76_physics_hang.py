#!/usr/bin/env python3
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

    def test_the_fixture_chain_hangs_under_a_bending_parent_bone(self):
        self.assertEqual([bone["name"] for bone in self.model["bones"]],
                         ["全ての親", "親", "リンク0", "リンク1", "リンク2", "リンク3", "リンク4"])
        self.assertEqual(self.chain["names"], ["リンク0", "リンク1", "リンク2", "リンク3", "リンク4"])
        modes = bone_rigid_modes(self.model)
        root = self.chain["root"]
        parent = self.model["bones"][root]["parent"]
        self.assertEqual(modes[root], MODE_PHYSICS_AND_BONE, "the chain root is not mode 2")
        self.assertEqual(modes[parent], MODE_FOLLOW_BONE,
                         "the parent bone of the chain root is not the follow bone (mode 0) -- it is not that bending parent")
        self.assertEqual([self.model["bones"][index]["name"] for index in self.chain["judged"]],
                         ["リンク1", "リンク2", "リンク3", "リンク4"])
        for index in self.chain["judged"]:
            self.assertEqual(modes[self.model["bones"][index]["parent"]], MODE_PHYSICS_AND_BONE,
                             "among the judged bones there is one whose parent is not mode 2: %s" % self.model["bones"][index]["name"])

    def test_the_fixture_chain_has_no_angular_limits(self):
        chain_bones = set(self.chain["members"])
        joints = []
        for joint in self.model["joints"]:
            hosts = {self.model["rigid_bodies"][index]["bone"]
                     for index in (joint["rigid_body_a"], joint["rigid_body_b"])}
            if hosts & chain_bones:
                joints.append(joint)
        self.assertEqual(len(joints), 5, "the chain does not have 5 joints: %d" % len(joints))
        for joint in joints:
            self.assertEqual(joint["type"], 2, "joint %s is not a spherical joint (P2P, byte 2)" % joint["name"])
            zeros = (joint["linear_lower_limit"] + joint["linear_upper_limit"]
                     + joint["angular_lower_limit"] + joint["angular_upper_limit"])
            self.assertEqual([value for value in zeros if value != 0.0], [],
                             "the limit box of joint %s is not all 0 (a spherical joint ignores the limit box): %r" % (joint["name"], zeros))
        self.assertEqual([body["mode"] for body in self.model["rigid_bodies"]],
                         [MODE_FOLLOW_BONE, MODE_PHYSICS_AND_BONE, MODE_PHYSICS_AND_BONE,
                          MODE_PHYSICS_AND_BONE, MODE_PHYSICS_AND_BONE, MODE_PHYSICS_AND_BONE])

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

    def test_the_default_run_is_the_profile_physics(self):
        inputs = self.on_manifest["physics_inputs"]
        self.assertEqual(inputs["profile_name"], "stable", inputs)
        self.assertEqual(inputs["substeps"], SUBSTEPS, inputs)
        self.assertEqual([inputs["preroll_blend_steps"], inputs["preroll_hold_steps"]], [20, 200], inputs)
        self.assertEqual(inputs["preroll_source"], "profile", "this run carried an override, so it is no longer the default behaviour: %r" % (inputs,))

    def test_the_fk_shape_is_ninety_degrees_off_vertical(self):
        rows = measure_directions(self.model, self.off, self.chain, STEADY)
        for row in rows:
            self.assertLess(abs(row["degrees"] - 90.0), 0.05,
                            "the direction of %s in the FK run is %.3f degrees, not the 90.000 degrees the asset works out"
                            % (row["bone"], row["degrees"]))
        print("[T76] fixture FK (physics off): the direction of %d bones = %s degrees (the asset works out to 90.000)"
              % (len(rows), ", ".join("%.3f" % row["degrees"] for row in rows)))

    def test_the_mode2_fixture_positions_move_with_physics(self):
        rows, violations = measure_positions(self.model, self.on, self.off, self.chain, STEADY, self.bound)
        print("[T76] fixture (mode 2, position): %d bones x %d frames; lower bound %.6f..%.6f units; measured max displacement %.6f..%.6f units"
              % (len(rows), len(STEADY), min(row["bound"] for row in rows),
                 max(row["bound"] for row in rows), min(row["units"] for row in rows),
                 max(row["units"] for row in rows)))
        if violations:
            self.fail("* the fixture chain-mode2-hang (mode 2): the world position of every bone below the chain "
                      "root on f%d..f%d must differ by more than the lower bound (%.2f x the arm length from that "
                      "bone to the pivot, the arm length read out of the PMX bytes) from the physics-off run. %d / "
                      "%d bones did not: \n %s \n (the control arm -- same shape, only the mode byte of the chain "
                      "bodies swapped for 1 -- sits at 1.15/1.74/2.34/2.90 units on this same criterion: those 5 "
                      "bytes are the whole difference between the two arms.)"
                      % (STEADY_FROM, END, FIXTURE_POSITION_RATIO, len(violations), len(rows),
                         describe_positions(violations)))

    def test_the_mode2_fixture_chain_hangs(self):
        rows = measure_directions(self.model, self.on, self.chain, STEADY)
        bad = [row for row in rows if row["degrees"] > HANG_LIMIT_DEG]
        print("[T76] fixture (mode 2, direction): %d bones x %d frames; measured worst %.3f degrees (threshold %.1f degrees; FK is 90.000 degrees)"
              % (len(rows), len(STEADY), rows[0]["degrees"], HANG_LIMIT_DEG))
        if bad:
            self.fail("* the fixture chain-mode2-hang (mode 2): the own-minus-parent direction of every link below "
                      "the chain root must be within %.1f degrees of straight down (a spherical joint has no angle "
                      "limit => the equilibrium shape can only be vertical; the FK run is 90.000 degrees). %d / %d "
                      "bones did not: \n %s"
                      % (HANG_LIMIT_DEG, len(bad), len(rows), describe_directions(bad)))

    def test_the_mode1_control_arm_is_green_with_margin(self):
        rows, violations = measure_positions(self.model, self.control, self.control_off, self.control_chain,
                                             STEADY, self.bound)
        self.assertEqual([], violations,
                         "the control arm (mode 1) is red on the position axis too => what is judged is not a mode 2 "
                         "position pinned down:\n%s"
                         % describe_positions(violations))
        tight = [row for row in rows if row["units"] < CONTROL_POSITION_MARGIN * row["bound"]]
        self.assertEqual([], tight,
                         "the control arm hugs the lower bound (margin < %.1fx) => this criterion has no discriminating power:\n%s"
                         % (CONTROL_POSITION_MARGIN, describe_positions(tight)))
        directions = measure_directions(self.model, self.control, self.control_chain, STEADY)
        worst = directions[0]
        self.assertLess(worst["degrees"], CONTROL_ANGLE_MARGIN * HANG_LIMIT_DEG,
                        "the control arm itself hugs the direction threshold (%.3f degrees against %.1f degrees) -- "
                        "this criterion has no discriminating power"
                        % (worst["degrees"], HANG_LIMIT_DEG))
        margins = ["%s %.6f/%.6f=%.1fx" % (row["bone"], row["units"], row["bound"],
                                           row["units"] / row["bound"]) for row in rows]
        print("[T76] control arm (mode 1, same shape same motion): position %s; direction worst %.3f degrees "
              "(threshold %.1f degrees, limit %.1f degrees)"
              % (", ".join(margins), worst["degrees"], HANG_LIMIT_DEG,
                 CONTROL_ANGLE_MARGIN * HANG_LIMIT_DEG))


if __name__ == "__main__":
    unittest.main(verbosity=2)
