#!/usr/bin/env python3
import json
import math
import os
import re
import struct
import subprocess
import unittest

import tmp_root

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
BUILD = os.path.join(ROOT, "build")
TMP = tmp_root.tmp_dir("internal-ik")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
LEG_MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")

HIP, KNEE, ANKLE = 1, 2, 3
HIP_NAME, KNEE_NAME, ANKLE_NAME = "hip", "knee", "ankle"
KNEE_BOX_DEGREES = "knee=-180,0,0,-0.5,0,0"
GOAL_UNREACHABLE = "0.5,-0.15,0"
GOAL_COLLINEAR = "0.5,0.15,0"
GOAL_OFF_AXIS = "0.8,0.45,0"

RESIDUAL_RE = re.compile(
    r"internal_ik\.residual: value=(\S+) value_6dp=(\S+) zero_displacement=(\w+) moved=(\w+) outcome=(\w+) "
    r"iterations_used=(\d+)")


def ensure_tmp():
    os.makedirs(TMP, exist_ok=True)


def run_mmdm(*argv, timeout=600):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT)


def run_internal_ik(tag, *argv):
    ensure_tmp()
    out = os.path.join(TMP, tag + ".json")
    proc = run_mmdm("internal_ik", "--model", LEG_MODEL, "--output", out, *argv)
    parsed = None
    match = RESIDUAL_RE.search(proc.stdout)
    if match:
        parsed = {
            "value": float(match.group(1)),
            "value_6dp": match.group(2),
            "zero_displacement": match.group(3) == "true",
            "moved": match.group(4) == "true",
            "outcome": match.group(5),
            "iterations_used": int(match.group(6)),
        }
    data = None
    if os.path.exists(out):
        with open(out, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data, parsed


def vmd_name(text):
    return text.encode("cp932")[:15].ljust(15, b"\x00")


def write_vmd(path, model_name, bone_keys, ik_keys=()):
    ensure_tmp()
    out = bytearray()
    out += b"Vocaloid Motion Data 0002".ljust(30, b"\x00")
    out += model_name.encode("cp932")[:20].ljust(20, b"\x00")
    out += struct.pack("<I", len(bone_keys))
    for name, frame, position, quat in bone_keys:
        out += vmd_name(name)
        out += struct.pack("<I", frame)
        out += struct.pack("<3f", *position)
        out += struct.pack("<4f", *quat)
        out += bytes(64)
    for _ in range(4):
        out += struct.pack("<I", 0)
    out += struct.pack("<I", len(ik_keys))
    for frame, states in ik_keys:
        out += struct.pack("<IBi", frame, 1, len(states))
        for name, enabled in states:
            out += vmd_name(name).ljust(20, b"\x00")
            out += struct.pack("<B", 1 if enabled else 0)
    with open(path, "wb") as handle:
        handle.write(bytes(out))
    return path


def knee_pose_vmd(tag, ik_enabled):
    half = math.radians(20.0) / 2.0
    quat = (math.sin(half), 0.0, 0.0, math.cos(half))
    return write_vmd(os.path.join(TMP, tag + ".vmd"), "左脚ＩＫ",
                     [("左ひざ", 0, (0.0, 0.0, 0.0), quat)],
                     [(0, [("左足ＩＫ", ik_enabled)])])


def dump_world_matrices(vmd, tag):
    ensure_tmp()
    out = os.path.join(TMP, tag + ".jsonl")
    proc = run_mmdm("dump_bones", "--model", LEG_MODEL, "--motion", vmd, "--start", "0", "--end", "0",
                    "--output", out, "--format", "json")
    if proc.returncode != 0:
        raise AssertionError("dump_bones failed: %s" % (proc.stdout + proc.stderr))
    rows = {}
    with open(out, encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            rows[row["idx"]] = row["m"]
    return rows


def dump_world_positions(vmd, tag):
    return {index: (m[3], m[7], m[11]) for index, m in dump_world_matrices(vmd, tag).items()}


def quat_from_matrix(m):
    trace = m[0] + m[5] + m[10]
    if trace > 0.0:
        s = math.sqrt(trace + 1.0) * 2.0
        return ((m[9] - m[6]) / s, (m[2] - m[8]) / s, (m[4] - m[1]) / s, 0.25 * s)
    if m[0] > m[5] and m[0] > m[10]:
        s = math.sqrt(1.0 + m[0] - m[5] - m[10]) * 2.0
        return (0.25 * s, (m[1] + m[4]) / s, (m[2] + m[8]) / s, (m[9] - m[6]) / s)
    if m[5] > m[10]:
        s = math.sqrt(1.0 + m[5] - m[0] - m[10]) * 2.0
        return ((m[1] + m[4]) / s, 0.25 * s, (m[6] + m[9]) / s, (m[2] - m[8]) / s)
    s = math.sqrt(1.0 + m[10] - m[0] - m[5]) * 2.0
    return ((m[2] + m[8]) / s, (m[6] + m[9]) / s, 0.25 * s, (m[4] - m[1]) / s)


def distance(a, b):
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))


def angle_between(a, b):
    length = math.sqrt(sum(v * v for v in a)) * math.sqrt(sum(v * v for v in b))
    if length == 0.0:
        return 0.0
    dot = sum(a[i] * b[i] for i in range(3)) / length
    return math.degrees(math.acos(max(-1.0, min(1.0, dot))))


def quat_angle_degrees(a, b):
    dot = abs(sum(a[i] * b[i] for i in range(4)))
    return math.degrees(2.0 * math.acos(max(-1.0, min(1.0, dot))))


def solved_bones(data):
    return {bone["index"]: bone for bone in data["result"]["bones"]}


def solved_links(data):
    return {link["index"]: link for link in data["result"]["links"]}


class ResidualTest(unittest.TestCase):
    def test_unreachable_goal_gives_zero_displacement_and_residual_0_23(self):
        proc, data, parsed = run_internal_ik("unreachable", "--chain", "hip,knee", "--end", "ankle",
                                             "--goal", GOAL_UNREACHABLE)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("internal_ik.unreachable", proc.stdout)
        self.assertNotIn("singular_collinear", proc.stdout)
        self.assertIsNotNone(parsed, proc.stdout)
        self.assertTrue(parsed["zero_displacement"])
        self.assertFalse(parsed["moved"])
        self.assertEqual(parsed["outcome"], "unreachable")
        self.assertLess(abs(parsed["value"] - 0.23), 1e-6)
        self.assertEqual(parsed["value_6dp"], "0.230000")
        print("RESIDUAL(unreachable 0.90) %.9g  value_6dp=%s  zero_displacement=%s"
              % (parsed["value"], parsed["value_6dp"], parsed["zero_displacement"]))
        self.assertTrue(all(bone["bit_identical"] for bone in data["result"]["bones"]))
        self.assertAlmostEqual(data["result"]["chain_length"], 0.67, places=6)
        self.assertAlmostEqual(data["result"]["root_to_goal"], 0.90, places=6)
        self.assertAlmostEqual(parsed["value"], data["result"]["root_to_goal"] - data["result"]["chain_length"],
                               places=6)

    def test_collinear_goal_gives_zero_displacement_and_residual_0_07(self):
        proc, data, parsed = run_internal_ik("collinear", "--chain", "hip,knee", "--end", "ankle",
                                             "--goal", GOAL_COLLINEAR)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("internal_ik.singular_collinear", proc.stdout)
        self.assertNotIn("internal_ik.unreachable", proc.stdout)
        self.assertIsNotNone(parsed, proc.stdout)
        self.assertTrue(parsed["zero_displacement"])
        self.assertFalse(parsed["moved"])
        self.assertEqual(parsed["outcome"], "singular_collinear")
        self.assertLess(abs(parsed["value"] - 0.07), 1e-6)
        self.assertEqual(parsed["value_6dp"], "0.070000")
        print("RESIDUAL(singular 0.60)    %.9g  value_6dp=%s  zero_displacement=%s"
              % (parsed["value"], parsed["value_6dp"], parsed["zero_displacement"]))
        self.assertTrue(all(bone["bit_identical"] for bone in data["result"]["bones"]))
        self.assertAlmostEqual(parsed["value"], data["result"]["chain_length"] - data["result"]["root_to_goal"],
                               places=6)
        lines = [line for line in proc.stdout.splitlines() if "internal_ik." in line]
        self.assertTrue(any("singular_collinear" in line for line in lines), lines)
        warn = [line for line in proc.stdout.splitlines() if line.startswith("[WARN] internal_ik.singular_collinear")]
        self.assertTrue(warn and "DELIBERATE" in warn[0], warn)

    def test_failure_mode_residuals_hold_with_and_without_a_limit_box(self):
        cases = (("unreachable", GOAL_UNREACHABLE, 0.23, "unreachable"),
                 ("collinear", GOAL_COLLINEAR, 0.07, "singular_collinear"))
        measured = {}
        for box_tag, limits in (("no-box", ()), ("with-box", ("--limits", KNEE_BOX_DEGREES))):
            for case, goal, expected, outcome in cases:
                tag = "%s-%s" % (case, box_tag)
                proc, data, parsed = run_internal_ik(tag, "--chain", "hip,knee", "--end", "ankle",
                                                     "--goal", goal, *limits)
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                result = data["result"]
                measured[tag] = (result["residual"], json.dumps(result["bones"], sort_keys=True))
                print("RESIDUAL %-18s value=%.9g value_6dp=%s outcome=%s zero_displacement=%s"
                      % (tag, parsed["value"], parsed["value_6dp"], result["outcome"], result["zero_displacement"]))
                self.assertEqual(result["outcome"], outcome)
                self.assertTrue(result["zero_displacement"])
                self.assertFalse(result["moved"])
                self.assertLess(abs(result["residual"] - expected), 1e-6)
                self.assertTrue(all(bone["bit_identical"] for bone in result["bones"]))
        for case in ("unreachable", "collinear"):
            self.assertEqual(measured[case + "-no-box"], measured[case + "-with-box"],
                             "%s: the box must not change the geometric facts (residual and pose must be bit-identical)" % case)

    def test_json_result_is_machine_readable(self):
        _, data, _ = run_internal_ik("json-fields", "--chain", "hip,knee", "--end", "ankle", "--goal", GOAL_OFF_AXIS)
        result = data["result"]
        for key in ("outcome", "converged", "zero_displacement", "moved", "residual", "iterations_used",
                    "initial_outside_limit", "chain_length", "root_to_goal"):
            self.assertIn(key, result, "the JSON result must carry the machine-readable %s" % key)
        self.assertTrue(result["converged"])
        self.assertEqual(result["outcome"], "converged")
        self.assertIsInstance(result["residual"], float)
        self.assertIsInstance(result["iterations_used"], int)
        for link in result["links"]:
            for key in ("angle_radians", "angle_degrees", "clamped", "clamp_radians", "clamp_degrees",
                        "initial_outside_limit", "initial_euler_degrees", "final_euler_degrees"):
                self.assertIn(key, link, "the JSON link must carry %s" % key)

    def test_goal_bone_uses_that_bones_world_position_as_the_goal(self):
        proc, data, parsed = run_internal_ik("goal-bone", "--chain", "hip,knee", "--end", "ankle",
                                            "--goal_bone", "ankle")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("source=goal_bone", proc.stdout)
        self.assertEqual(parsed["outcome"], "converged")
        self.assertTrue(parsed["zero_displacement"])
        self.assertLess(parsed["value"], 1e-6)
        self.assertEqual(data["constraint"]["goal_bone"]["name"], "左足首")
        self.assertTrue(all(bone["bit_identical"] for bone in data["result"]["bones"]))
        self.assertEqual(parsed["iterations_used"], 1)

    def test_goal_and_goal_bone_together_are_refused(self):
        proc, _, _ = run_internal_ik("goal-both", "--chain", "hip,knee", "--end", "ankle",
                                     "--goal", GOAL_OFF_AXIS, "--goal_bone", "ankle")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("exactly one of --goal", proc.stdout + proc.stderr)

    def test_same_input_twice_is_bit_identical(self):
        first = run_internal_ik("determinism-a", "--chain", "hip,knee", "--end", "ankle", "--goal", GOAL_OFF_AXIS)
        second = run_internal_ik("determinism-b", "--chain", "hip,knee", "--end", "ankle", "--goal", GOAL_OFF_AXIS)
        self.assertEqual(first[0].returncode, 0, first[0].stdout + first[0].stderr)
        self.assertEqual(json.dumps(first[1]["result"], sort_keys=True),
                         json.dumps(second[1]["result"], sort_keys=True))

    def test_illegal_constraint_is_rc_nonzero_and_not_reported_as_unreachable(self):
        proc, _, _ = run_internal_ik("illegal-chain", "--chain", "knee,hip", "--end", "ankle",
                                     "--goal", GOAL_OFF_AXIS)
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("internal_ik.invalid_constraint", proc.stdout)
        self.assertNotIn("internal_ik.residual", proc.stdout)
        self.assertNotIn("unreachable", proc.stdout)


class InjectedInitialValueTest(unittest.TestCase):
    INITIAL_A = "rest"
    INITIAL_B = "twist=35"

    def test_two_different_initial_values_give_two_different_solutions(self):
        proc_a, data_a, parsed_a = run_internal_ik("initial-a", "--chain", "hip,knee", "--end", "ankle",
                                                  "--goal", GOAL_OFF_AXIS, "--initial", self.INITIAL_A)
        proc_b, data_b, parsed_b = run_internal_ik("initial-b", "--chain", "hip,knee", "--end", "ankle",
                                                  "--goal", GOAL_OFF_AXIS, "--initial", self.INITIAL_B)
        self.assertEqual(proc_a.returncode, 0, proc_a.stdout + proc_a.stderr)
        self.assertEqual(proc_b.returncode, 0, proc_b.stdout + proc_b.stderr)
        print("INITIAL rest residual=%.9g outcome=%s | twist=35 residual=%.9g outcome=%s"
              % (parsed_a["value"], parsed_a["outcome"], parsed_b["value"], parsed_b["outcome"]))
        self.assertEqual(parsed_a["outcome"], "converged")
        self.assertEqual(parsed_b["outcome"], "converged")
        self.assertLess(parsed_a["value"], 1e-4)
        self.assertLess(parsed_b["value"], 1e-4)

        bones_a, bones_b = solved_bones(data_a), solved_bones(data_b)
        end_a = bones_a[ANKLE]["solved"]["position"]
        end_b = bones_b[ANKLE]["solved"]["position"]
        self.assertLess(distance(end_a, end_b), 1e-6, (end_a, end_b))
        hip_a, hip_b = bones_a[HIP]["solved"]["rotation"], bones_b[HIP]["solved"]["rotation"]
        knee_a, knee_b = bones_a[KNEE]["solved"]["rotation"], bones_b[KNEE]["solved"]["rotation"]
        print("SOLUTION hip rotation delta=%.6f deg  knee rotation delta=%.6f deg  end position delta=%.9g"
              % (quat_angle_degrees(hip_a, hip_b), quat_angle_degrees(knee_a, knee_b), distance(end_a, end_b)))
        self.assertGreater(quat_angle_degrees(hip_a, hip_b), 30.0)
        self.assertGreater(quat_angle_degrees(knee_a, knee_b), 30.0)
        links_a, links_b = solved_links(data_a), solved_links(data_b)
        for data in (data_a, data_b):
            for link in data["result"]["links"]:
                self.assertIn("angle_degrees", link)
                self.assertIn("angle_radians", link)
        self.assertAlmostEqual(links_a[HIP]["angle_degrees"], links_b[HIP]["angle_degrees"], places=3)
        self.assertAlmostEqual(links_b[HIP]["initial_euler_degrees"][1], -35.0, places=3)
        self.assertAlmostEqual(links_a[HIP]["initial_euler_degrees"][1], 0.0, places=3)


class LimitBoxTest(unittest.TestCase):
    def test_straight_leg_inside_the_pmx_box_can_be_solved(self):
        proc, data, parsed = run_internal_ik("straight-leg-box", "--chain", "hip,knee", "--end", "ankle",
                                             "--goal", GOAL_OFF_AXIS, "--limits", KNEE_BOX_DEGREES,
                                             "--initial", "rest")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        result = data["result"]
        print("STRAIGHT-LEG+BOX outcome=%s moved=%s residual=%.9g clamped=%s"
              % (result["outcome"], result["moved"], result["residual"], solved_links(data)[KNEE]["clamped"]))
        self.assertEqual(result["outcome"], "converged")
        self.assertTrue(result["converged"])
        self.assertTrue(result["moved"])
        self.assertFalse(result["zero_displacement"])
        self.assertLess(result["residual"], 1e-4)
        link = solved_links(data)[KNEE]
        self.assertAlmostEqual(link["initial_euler_degrees"][0], 0.0, places=4)
        self.assertTrue(link["initial_outside_limit"])
        self.assertTrue(result["initial_outside_limit"])
        self.assertTrue(link["clamped"])
        self.assertLessEqual(link["final_euler_degrees"][0], -0.5 + 1e-4)
        self.assertGreaterEqual(link["final_euler_degrees"][0], -180.0 - 1e-4)
        self.assertGreater(link["clamp_degrees"], 0.0)
        self.assertTrue([w for w in result["warnings"] if w["code"] == "internal_ik.initial_outside_limit"])

    def test_fk_pose_outside_the_box_is_recorded_and_the_injected_pose_is_not_rewritten(self):
        proc, data, parsed = run_internal_ik("outside-box", "--chain", "hip,knee", "--end", "ankle",
                                             "--goal", GOAL_OFF_AXIS, "--limits", KNEE_BOX_DEGREES,
                                             "--initial", "knee:20,0,0")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        result = data["result"]
        link = solved_links(data)[KNEE]
        print("OUTSIDE-BOX outcome=%s residual=%.9g initial_euler=%.6f final_euler=%.6f clamp_deg=%.6f"
              % (result["outcome"], result["residual"], link["initial_euler_degrees"][0],
                 link["final_euler_degrees"][0], link["clamp_degrees"]))
        self.assertTrue(result["initial_outside_limit"])
        self.assertTrue(link["initial_outside_limit"])
        self.assertTrue([w for w in result["warnings"] if w["code"] == "internal_ik.initial_outside_limit"])
        self.assertIn("internal_ik.initial_outside_limit", proc.stdout)
        self.assertAlmostEqual(link["initial_euler_degrees"][0], 20.0, places=4,
                               msg="the initial value injected by the caller must be echoed back as is (+20 degrees here): getting another value means the initial value was altered")
        self.assertLessEqual(link["final_euler_degrees"][0], -0.5 + 1e-4)
        self.assertGreaterEqual(link["final_euler_degrees"][0], -180.0 - 1e-4)
        self.assertTrue(link["clamped"])
        self.assertGreater(link["clamp_degrees"], 0.0)
        warn = [line for line in proc.stdout.splitlines() if "internal_ik.initial_outside_limit" in line]
        self.assertTrue(warn and "20" in warn[0] and "deg" in warn[0], warn)

    def test_the_limit_box_never_rewrites_the_injected_initial_pose(self):
        args = ("--chain", "hip,knee", "--end", "ankle", "--goal", GOAL_OFF_AXIS, "--initial", "knee:20,0,0")
        _, data_without, _ = run_internal_ik("initial-no-box", *args)
        _, data_with_box, _ = run_internal_ik("initial-with-box", *args, "--limits", KNEE_BOX_DEGREES)

        def initial_block(data):
            return {
                "bones": [{"index": b["index"], "initial": b["initial"]} for b in data["result"]["bones"]],
                "links": [{"index": l["index"], "initial_euler_degrees": l["initial_euler_degrees"]}
                          for l in data["result"]["links"]],
            }

        first, second = initial_block(data_without), initial_block(data_with_box)
        print("INITIAL-POSE without box == with box: %s (knee initial euler %.6f)"
              % (json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True),
                 solved_links(data_with_box)[KNEE]["initial_euler_degrees"][0]))
        self.assertEqual(json.dumps(first, sort_keys=True), json.dumps(second, sort_keys=True),
                         "the limit box must not rewrite the initial value injected by the caller: the initial block of the JSON must be byte for byte identical with and without the box")
        self.assertAlmostEqual(solved_links(data_with_box)[KNEE]["initial_euler_degrees"][0], 20.0, places=4,
                               msg="the initial value injected by the caller must be echoed back as is (+20 degrees here): getting another value means the initial value was altered")
        self.assertFalse(solved_links(data_without)[KNEE]["initial_outside_limit"])
        self.assertTrue(solved_links(data_with_box)[KNEE]["initial_outside_limit"])

    def test_fk_playback_keeps_the_same_pose_that_the_constraint_reports_outside_the_box(self):
        vmd = knee_pose_vmd("knee20-ikoff", False)
        positions = dump_world_positions(vmd, "knee20-ikoff")
        knee, ankle = positions[KNEE], positions[ANKLE]
        segment = tuple(ankle[i] - knee[i] for i in range(3))
        print("PLAYBACK knee=%s ankle=%s |knee->ankle|=%.9f angle_from_-Y=%.6f deg"
              % (knee, ankle, distance(knee, ankle), angle_between(segment, (0.0, -1.0, 0.0))))
        self.assertAlmostEqual(distance(knee, ankle), 0.34, places=5)
        self.assertAlmostEqual(angle_between(segment, (0.0, -1.0, 0.0)), 20.0, places=4)
        proc, data, parsed = run_internal_ik("playback-pair", "--chain", "hip,knee", "--end", "ankle",
                                             "--goal", GOAL_OFF_AXIS, "--limits", KNEE_BOX_DEGREES,
                                             "--initial", "knee:20,0,0")
        result = data["result"]
        link = solved_links(data)[KNEE]
        self.assertTrue(result["initial_outside_limit"])
        self.assertTrue([w for w in result["warnings"] if w["code"] == "internal_ik.initial_outside_limit"])
        self.assertAlmostEqual(link["initial_euler_degrees"][0], 20.0, places=4)
        self.assertLessEqual(link["final_euler_degrees"][0], -0.5 + 1e-4)

    def test_the_box_does_take_effect_inside_the_solve(self):
        proc, data, parsed = run_internal_ik("inside-box", "--chain", "hip,knee", "--end", "ankle",
                                             "--goal", GOAL_OFF_AXIS, "--limits", KNEE_BOX_DEGREES,
                                             "--initial", "knee:-40,0,0")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(parsed["outcome"], "converged")
        link = solved_links(data)[KNEE]
        self.assertTrue(link["clamped"])
        self.assertLessEqual(link["final_euler_degrees"][0], -0.5 + 1e-4)
        self.assertGreaterEqual(link["final_euler_degrees"][0], -180.0 - 1e-4)
        self.assertAlmostEqual(link["final_euler_degrees"][1], 0.0, places=4)
        self.assertAlmostEqual(link["final_euler_degrees"][2], 0.0, places=4)

    def test_mmd_own_ik_and_the_internal_constraint_are_two_different_paths(self):
        on = dump_world_positions(knee_pose_vmd("knee20-ikon", True), "knee20-ikon")
        off = dump_world_positions(knee_pose_vmd("knee20-ikoff", False), "knee20-ikoff")
        angle_on = angle_between(tuple(on[ANKLE][i] - on[KNEE][i] for i in range(3)), (0.0, -1.0, 0.0))
        angle_off = angle_between(tuple(off[ANKLE][i] - off[KNEE][i] for i in range(3)), (0.0, -1.0, 0.0))
        print("TWO PATHS mmd_ik_on=%.6f deg mmd_ik_off=%.6f deg" % (angle_on, angle_off))
        self.assertAlmostEqual(angle_off, 20.0, places=4)
        self.assertGreater(abs(angle_on - angle_off), 10.0)
        _, data, _ = run_internal_ik("two-paths-internal", "--chain", "hip,knee", "--end", "ankle",
                                     "--goal", GOAL_OFF_AXIS, "--limits", KNEE_BOX_DEGREES,
                                     "--initial", "knee:20,0,0")
        link = solved_links(data)[KNEE]
        self.assertTrue(data["result"]["initial_outside_limit"])
        self.assertAlmostEqual(link["initial_euler_degrees"][0], 20.0, places=4)


class WorldSideTest(unittest.TestCase):
    def test_injected_pose_is_the_same_world_side_as_the_evaluator(self):
        vmd = knee_pose_vmd("worldside-ikoff", False)
        dumped = dump_world_matrices(vmd, "worldside-ikoff")
        _, data, _ = run_internal_ik("worldside", "--chain", "hip,knee", "--end", "ankle",
                                     "--goal", GOAL_OFF_AXIS, "--initial", "knee:20,0,0")
        bones = {b["index"]: b for b in data["result"]["bones"]}
        worst_position, worst_component, worst_bone = 0.0, 0.0, None
        worst_angle = 0.0
        for index, matrix in sorted(dumped.items()):
            position = (matrix[3], matrix[7], matrix[11])
            position_delta = distance(bones[index]["initial"]["position"], position)
            dumped_quat = quat_from_matrix(matrix)
            component_delta = max(abs(bones[index]["initial"]["rotation"][i] - dumped_quat[i]) for i in range(4))
            angle_delta = quat_angle_degrees(bones[index]["initial"]["rotation"], dumped_quat)
            if max(position_delta, component_delta) > max(worst_position, worst_component):
                worst_bone = index
            worst_position = max(worst_position, position_delta)
            worst_component = max(worst_component, component_delta)
            worst_angle = max(worst_angle, angle_delta)
        print("WORLD-SIDE bones=%d max_position_delta=%.9g max_quat_component_delta=%.9g (angle %.6f deg, "
              "acos amplifies the last-bit error into sqrt(2*delta) -- so the criterion uses component deltas) bone=%s"
              % (len(dumped), worst_position, worst_component, worst_angle, worst_bone))
        self.assertLess(worst_position, 1e-6)
        self.assertLess(worst_component, 1e-6)


class SeparationFromPmxIkTest(unittest.TestCase):
    def test_clearing_the_pmx_ik_changes_the_counter_but_not_the_internal_solve(self):
        args = ("--chain", "hip,knee", "--end", "ankle", "--goal", GOAL_OFF_AXIS)
        proc_on, data_on, _ = run_internal_ik("pmx-ik-on", *args, "--pmx_ik", "on")
        proc_off, data_off, _ = run_internal_ik("pmx-ik-off", *args, "--pmx_ik", "off")
        self.assertEqual(proc_on.returncode, 0, proc_on.stdout + proc_on.stderr)
        self.assertEqual(proc_off.returncode, 0, proc_off.stdout + proc_off.stderr)
        print("PMX-IK on: ik_bones_enabled=%d | off: ik_bones_enabled=%d"
              % (data_on["model"]["ik_bones_enabled"], data_off["model"]["ik_bones_enabled"]))
        self.assertEqual(data_on["model"]["ik_bones_enabled"], 1)
        self.assertEqual(data_off["model"]["ik_bones_enabled"], 0)
        self.assertEqual(json.dumps(data_on["result"], sort_keys=True),
                         json.dumps(data_off["result"], sort_keys=True))
        self.assertGreater(len(data_on["result"]["bones"]), 0)

    def test_a_spelling_other_than_on_off_is_taken_and_the_canonical_text_is_what_is_reported(self):
        """闸放行的每一个拼法都收下，而答案与日志里那一格报的仍是这一类值的**规范文本**（on/off）。

        票 02 之前这条参数只收 on/off（比闸窄），实现自己把它当文本比；现在两侧读的是同一个类型。
        判的是行为：--pmx_ik no 跑完（rc=0）、那一跑真的清了模型自带的 IK，而报出来的那一格是 off。
        """
        args = ("--chain", "hip,knee", "--end", "ankle", "--goal", GOAL_OFF_AXIS)
        proc, data, _ = run_internal_ik("pmx-ik-no", *args, "--pmx_ik", "no")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(data["model"]["ik_bones_enabled"], 0)
        self.assertIn("pmx_ik=off", proc.stdout)
        self.assertEqual(data["model"]["pmx_ik"], "off")

    def test_a_value_that_is_not_a_spelling_of_that_type_is_refused_by_the_declaration(self):
        """一段不是这一类值的文本落在**闸**上：拒绝（rc=2，什么都没做）并点名那条参数。

        这条是"某条实现只与 off 比较"那条**源码**读法的行为那一半（票 02 删掉了那条读法：它钉的
        正是被删掉的那次比较）。
        """
        args = ("--chain", "hip,knee", "--end", "ankle", "--goal", GOAL_OFF_AXIS)
        proc = run_mmdm("internal_ik", "--model", LEG_MODEL, "--output", os.path.join(TMP, "bad-pmx-ik.json"),
                        *args, "--pmx_ik", "maybe")
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("--pmx_ik", proc.stdout + proc.stderr)

    def test_the_solver_sources_never_read_bone_ik(self):
        solver_files = [os.path.join(ROOT, "src", "eval", "internal_ik.h"),
                        os.path.join(ROOT, "src", "eval", "internal_ik.cpp")]
        forbidden = ["Bone::ik", "BoneIk", "translate_instance", "SkeletonEvaluator", "skeleton_evaluator",
                     "PoseChannel", "motion_sampler", "ik_enabled"]
        def code_only(text):
            return "\n".join(line.split("//")[0] for line in text.splitlines())

        for path in solver_files:
            with open(path, encoding="utf-8") as handle:
                text = code_only(handle.read())
            for token in forbidden:
                self.assertNotIn(token, text, "%s must not contain %s in its code" % (path, token))
        with open(os.path.join(ROOT, "src", "eval", "internal_ik_operator.cpp"), encoding="utf-8") as handle:
            operator_text = handle.read()
        for token in ["translate_instance", "SkeletonEvaluator", "PoseChannel", "skeleton_evaluator"]:
            self.assertNotIn(token, operator_text)
        self.assertEqual(operator_text.count(".ik.enabled = false"), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
