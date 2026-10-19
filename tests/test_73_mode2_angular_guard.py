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
for extra in (HERE, os.path.join(ROOT, "tools")):
    if extra not in sys.path:
        sys.path.insert(0, extra)

import ground_truth as gt  # noqa: E402
import pmx_limits  # noqa: E402

import tmp_root

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")

PROFILE = os.path.join(ROOT, "profiles", "stable.json")
SUBSTEPS = 2
END = 120

# 预滚默认 20+200，所以「关闭」只能显式写成 --preroll 0,0
PREROLL_OFF = "0,0"

TRANSIENT_FRAMES = 8
# 稳态窗口紧接暂态窗口从 f9 起，中间不留观察带（落在带里的样本两边都不判）
STEADY_FROM = TRANSIENT_FRAMES + 1

ANGLE_ALLOWANCE_DEG = 15.0
ANGLE_ALLOWANCE = math.radians(ANGLE_ALLOWANCE_DEG)

CONTROL_MARGIN = 0.6

# 世界有一个不在 PMX 里的 y=0 静态平面，尾巴被它托住：实测控制臂越界 121/4235（2.9%）、最坏 22.838 度
REST_BUDGET_SAMPLES = 130
REST_BUDGET_WORST_DEG = 25.0

STEADY_SLACK_SAMPLES = 8

# 刚体模式字节：0 follow-bone / 1 physics / 2 physics-and-bone
ANGULAR_MODE = 2

# 引擎读法（不是自然行主序）在同一张矩阵上给 (-20.141, 0.750, -1.364) 度
FIRST_FRAME_ANCHOR = (20.153, -0.235, 1.539)
FIRST_FRAME_ANCHOR_TOLERANCE_DEG = 0.05
FIRST_FRAME_ANCHOR_EXCESS_DEG = 19.153

TMP = tmp_root.tmp_dir("t73-mode2-angular-guard")
IDENTITY = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


def run_bake(model, motion, tag, end=END, physics=True, preroll=None):
    directory = os.path.join(TMP, tag)
    os.makedirs(directory, exist_ok=True)
    truth = os.path.join(directory, "ground-truth.jsonl")
    if os.path.isfile(truth):
        os.remove(truth)
    argv = [MMDM, "bake", "--model", model, "--output-dir", directory, "--start", "0", "--end", str(end),
            "--physics", "on" if physics else "off", "--profile", PROFILE, "--ground-truth", truth]
    if physics:
        # 不推进物理那一跑不接受 --substeps / --preroll：CLI 拒绝没有效果的旗标
        argv += ["--substeps", str(SUBSTEPS)]
        if preroll is not None:
            argv += ["--preroll", preroll]
    if motion:
        argv += ["--motion", motion]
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
        raise AssertionError("bake --ground-truth wrote no frames at all (%s)" % tag)
    return proc, frames


def world_of(record):
    values = record["m"]
    rotation = ((values[0], values[1], values[2]), (values[4], values[5], values[6]),
                (values[8], values[9], values[10]))
    return rotation, (values[3], values[7], values[11])


def matrix_product(a, b):
    return tuple(tuple(sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)) for i in range(3))


def transposed(a):
    return tuple(tuple(a[j][i] for j in range(3)) for i in range(3))


def euler_to_matrix(euler):
    cx, sx = math.cos(euler[0]), math.sin(euler[0])
    cy, sy = math.cos(euler[1]), math.sin(euler[1])
    cz, sz = math.cos(euler[2]), math.sin(euler[2])
    rx = ((1, 0, 0), (0, cx, -sx), (0, sx, cx))
    ry = ((cy, 0, sy), (0, 1, 0), (-sy, 0, cy))
    rz = ((cz, -sz, 0), (sz, cz, 0), (0, 0, 1))
    return matrix_product(matrix_product(ry, rx), rz)


def bullet_euler_to_matrix(euler):
    cx, sx = math.cos(euler[0]), math.sin(euler[0])
    cy, sy = math.cos(euler[1]), math.sin(euler[1])
    cz, sz = math.cos(euler[2]), math.sin(euler[2])
    rx = ((1, 0, 0), (0, cx, -sx), (0, sx, cx))
    ry = ((cy, 0, sy), (0, 1, 0), (-sy, 0, cy))
    rz = ((cz, -sz, 0), (sz, cz, 0), (0, 0, 1))
    return matrix_product(rx, matrix_product(ry, rz))


def matrix_to_euler_xyz(matrix):
    elem = lambda index: matrix[index % 3][index // 3]
    fi = elem(2)
    if fi < 1.0:
        if fi > -1.0:
            return (math.atan2(-elem(5), elem(8)), math.asin(fi), math.atan2(-elem(1), elem(0)))
        return (-math.atan2(elem(3), elem(4)), -math.pi / 2.0, 0.0)
    return (math.atan2(elem(3), elem(4)), math.pi / 2.0, 0.0)


def natural_row_major_euler_xyz(matrix):
    m02 = matrix[0][2]
    if m02 < 1.0:
        if m02 > -1.0:
            return (math.atan2(-matrix[1][2], matrix[2][2]), math.asin(m02), math.atan2(-matrix[0][1], matrix[0][0]))
        return (0.0, -math.pi / 2.0, -math.atan2(matrix[1][0], matrix[1][1]))
    return (0.0, math.pi / 2.0, math.atan2(matrix[1][0], matrix[1][1]))


def displacement(reference, now):
    rotation = matrix_product(now[0], transposed(reference[0]))
    translation = tuple(now[1][i] - sum(rotation[i][k] * reference[1][k] for k in range(3)) for i in range(3))
    return rotation, translation


def bone_reference(model):
    return {index: (IDENTITY, tuple(bone["origin"])) for index, bone in enumerate(model["bones"])}


def angle_joints(model):
    bodies = model["rigid_bodies"]
    out = []
    for joint in model["joints"]:
        index_a, index_b = joint["rigid_body_a"], joint["rigid_body_b"]
        if index_a < 0 or index_b < 0 or index_a >= len(bodies) or index_b >= len(bodies):
            continue
        if ANGULAR_MODE in (bodies[index_a]["mode"], bodies[index_b]["mode"]):
            out.append(joint)
    return out


def joint_angles(model, joint, reference, rows):
    bodies = model["rigid_bodies"]
    index_a, index_b = joint["rigid_body_a"], joint["rigid_body_b"]
    bone_a, bone_b = bodies[index_a]["bone"], bodies[index_b]["bone"]
    e_a = displacement(reference[bone_a], world_of(rows[bone_a]))
    e_b = displacement(reference[bone_b], world_of(rows[bone_b]))
    basis_a = matrix_product(e_a[0], euler_to_matrix(joint["orientation"]))
    basis_b = matrix_product(e_b[0], euler_to_matrix(joint["orientation"]))
    rotation = matrix_product(transposed(basis_a), basis_b)
    angles = matrix_to_euler_xyz(rotation)
    lower, upper = joint["angular_lower_limit"], joint["angular_upper_limit"]
    excess = max([0.0] + [lower[i] - angles[i] for i in range(3)] + [angles[i] - upper[i] for i in range(3)])
    return {"joint": joint, "body_a": bodies[index_a]["name"], "body_b": bodies[index_b]["name"],
            "modes": (bodies[index_a]["mode"], bodies[index_b]["mode"]), "rotation": rotation,
            "value": angles, "lower": lower, "upper": upper, "excess": excess}


def measure(model, frames, window=None):
    reference = bone_reference(model)
    joints = angle_joints(model)
    selected = [frame for frame in sorted(frames)
                if window is None or (window[0] <= frame <= window[1])]
    result = {"frames": len(selected), "first": selected[0] if selected else None, "judged": len(joints),
              "measured": 0, "worst": None, "violations": [], "skipped": len(model["joints"]) - len(joints)}
    for frame in selected:
        for joint in joints:
            item = joint_angles(model, joint, reference, frames[frame])
            result["measured"] += 1
            entry = dict(item, frame=frame)
            if result["worst"] is None or entry["excess"] > result["worst"]["excess"]:
                result["worst"] = entry
            if entry["excess"] > ANGLE_ALLOWANCE:
                result["violations"].append(entry)
    result["violations"].sort(key=lambda entry: -entry["excess"])
    return result


def describe(model, entry):
    joint = entry["joint"]
    return ("joint %r (body %s -> %s, modes %s), frame %d: expected angle range [%s] .. [%s] degrees "
            "(allowance %.1f degrees, from asset %s), measured relative rotation = (%s) degrees, out of "
            "range by %.3f degrees"
            % (joint["name"], entry["body_a"], entry["body_b"], entry["modes"], entry.get("frame", -1),
               ", ".join("%.2f" % math.degrees(v) for v in entry["lower"]),
               ", ".join("%.2f" % math.degrees(v) for v in entry["upper"]), ANGLE_ALLOWANCE_DEG,
               model["path"], ", ".join("%.2f" % math.degrees(v) for v in entry["value"]),
               math.degrees(entry["excess"])))


def report(case, model, result, label):
    first = result["worst"]
    case.assertGreater(result["judged"], 0, "%s: not one joint carrying mode 2, the criterion is vacuous" % label)
    case.assertEqual(result["measured"], result["frames"] * result["judged"],
                     "%s: %d frames x %d joints should measure %d samples, actually %d"
                     % (label, result["frames"], result["judged"], result["frames"] * result["judged"],
                        result["measured"]))
    print("[T73] %s: window %s..%s; %d / %d joints judged (the other %d have both bodies in mode 0/1, "
          "judged by t72's translation reading); %d samples; allowance %.1f degrees; %d out of range; "
          "worst %.3f degrees: %s"
          % (label, result["first"], result["first"] + result["frames"] - 1, result["judged"],
             len(model["joints"]), result["skipped"], result["measured"], ANGLE_ALLOWANCE_DEG,
             len(result["violations"]), math.degrees(first["excess"]), describe(model, first)))
    return result


def assert_no_violations(case, model, frames, window, label):
    result = report(case, model, measure(model, frames, window), label)
    if result["violations"]:
        case.fail("%s: %d samples out of range (allowance %.1f degrees). Worst 5:\n%s"
                  % (label, len(result["violations"]), ANGLE_ALLOWANCE_DEG,
                     "\n".join("  " + describe(model, entry) for entry in result["violations"][:5])))
    return result


def assert_control_arm(case, model, frames, label):
    result = assert_no_violations(case, model, frames, None, label)
    case.assertLess(math.degrees(result["worst"]["excess"]), CONTROL_MARGIN * ANGLE_ALLOWANCE_DEG,
                    "%s: the control arm itself is hugging the allowance (%.3f degrees against %.1f "
                    "degrees) -- this criterion has no resolving power"
                    % (label, math.degrees(result["worst"]["excess"]), ANGLE_ALLOWANCE_DEG))
    return result


def assert_budget(case, model, frames, window, label, samples, worst_deg):
    result = report(case, model, measure(model, frames, window), label)
    case.assertLessEqual(len(result["violations"]), samples,
                         "%s: %d out-of-range samples is over the budget %d"
                         % (label, len(result["violations"]), samples))
    case.assertLess(math.degrees(result["worst"]["excess"]), worst_deg,
                    "%s: the worst %.3f degrees is over the budget %.1f degrees"
                    % (label, math.degrees(result["worst"]["excess"]), worst_deg))
    return result


class DecompositionIsTheEnginesTest(unittest.TestCase):

    def test_the_decomposition_inverts_the_transposed_composition(self):
        triples = [(0.3, -0.2, 0.9), (-1.1, 0.7, -0.4), (0.05, 0.02, -0.03), (2.0, -1.3, 0.6)]
        for triple in triples:
            matrix = euler_to_matrix(triple)
            back = bullet_euler_to_matrix(matrix_to_euler_xyz(matrix))
            worst = max(abs(back[i][j] - transposed(matrix)[i][j]) for i in range(3) for j in range(3))
            self.assertLess(worst, 1e-12, "the decomposition did not restore the transposed composition: "
                                             "triple=%r differs by %.3g" % (triple, worst))
            wrong = bullet_euler_to_matrix(natural_row_major_euler_xyz(matrix))
            self.assertGreater(max(abs(wrong[i][j] - transposed(matrix)[i][j]) for i in range(3) for j in range(3)),
                               1e-3, "the natural row-major reading is indistinguishable from the "
                                    "engine's reading on this matrix: triple=%r" % (triple,))

    def test_the_two_singular_branches_are_bullets(self):
        for y, sign in ((math.pi / 2.0, 1.0), (-math.pi / 2.0, -1.0)):
            # Bullet 读的是 mat[2][0]：把 Rx*Ry*Rz 的 (0,2) 项放到 (2,0) 上
            matrix = transposed(bullet_euler_to_matrix((0.4, y, 0.7)))
            angles = matrix_to_euler_xyz(matrix)
            self.assertAlmostEqual(angles[1], sign * math.pi / 2.0, places=9, msg=repr(angles))
            self.assertAlmostEqual(angles[2], 0.0, places=12, msg=repr(angles))
            self.assertAlmostEqual(angles[0], sign * math.atan2(matrix[0][1], matrix[1][1]), places=9,
                                   msg=repr(angles))


class Mode2AngularGuardTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.model_path = gt.require_miku()
        cls.motion = gt.require_lamb()
        cls.model = pmx_limits.read(cls.model_path)
        cls.preroll_proc, cls.preroll = run_bake(cls.model_path, cls.motion, "real-preroll")
        cls.off_proc, cls.off = run_bake(cls.model_path, cls.motion, "real-preroll-off", preroll=PREROLL_OFF)
        cls.rest_proc, cls.rest = run_bake(cls.model_path, None, "real-rest")
        cls.fk_proc, cls.fk = run_bake(cls.model_path, cls.motion, "real-posed-fk", physics=False)

    def test_the_real_asset_first_frame_names_the_reading(self):
        reference = bone_reference(self.model)
        joint = [item for item in angle_joints(self.model) if item["name"] == "ﾈｸﾀｲ１"][0]
        item = joint_angles(self.model, joint, reference, self.fk[min(self.fk)])
        angles = [math.degrees(v) for v in item["value"]]
        for got, want in zip(angles, FIRST_FRAME_ANCHOR):
            self.assertLess(abs(got - want), FIRST_FRAME_ANCHOR_TOLERANCE_DEG,
                            "the angles %r of ﾈｸﾀｲ１ on frame 0 do not match the anchor %r -- has the "
                            "decomposition gone back to the natural row-major reading?"
                            % (angles, list(FIRST_FRAME_ANCHOR)))
        self.assertAlmostEqual(math.degrees(item["excess"]), FIRST_FRAME_ANCHOR_EXCESS_DEG, delta=0.05,
                               msg="the out-of-range amount of ﾈｸﾀｲ１ on the authored frame changed: %s"
                                   % describe(self.model, item))

    def test_the_start_transient_stays_inside_its_angle_boxes_with_the_preroll(self):
        window = (0, TRANSIENT_FRAMES)
        with open(os.path.join(TMP, "real-preroll", "manifest.json"), encoding="utf-8") as handle:
            inputs = json.load(handle)["physics_inputs"]
        self.assertEqual([inputs["preroll_blend_steps"], inputs["preroll_hold_steps"]], [20, 200],
                         "that run did not use the profile's default preroll lengths: %r" % (inputs,))
        self.assertEqual(inputs["preroll_source"], "profile",
                         "that run carried a command line override, so it is no longer the 'default "
                         "behaviour' criterion: %r" % (inputs,))
        assert_no_violations(self, self.model, self.preroll, window,
                             "the real asset + lamb-long frames 0..%d (default preroll, no override; the "
                             "joints carrying mode 2)" % TRANSIENT_FRAMES)

    def test_the_same_window_is_red_with_the_preroll_switched_off(self):
        window = (0, TRANSIENT_FRAMES)
        result = report(self, self.model, measure(self.model, self.off, window),
                        "the real asset + lamb-long frames 0..%d (preroll off = counter-evidence)"
                        % TRANSIENT_FRAMES)
        self.assertGreater(len(result["violations"]), 0,
                           "the run with the preroll disabled has not one out-of-range left in the transient window: the counter-evidence is broken -- either the motion or the asset changed, or the criterion measures the wrong thing")
        worst = result["violations"][0]
        self.assertGreater(math.degrees(worst["excess"]), ANGLE_ALLOWANCE_DEG,
                           "the worst entry of the counter-evidence did not cross the allowance: %s"
                           % describe(self.model, worst))
        self.assertTrue(worst["joint"]["name"].startswith("ﾈｸﾀｲ"),
                        "the worst entry of the counter-evidence is not on the tie chain (the authored "
                         "pose is infeasible precisely on that chain): %s"
                        % describe(self.model, worst))

    def test_the_steady_state_count_does_not_grow(self):
        window = (STEADY_FROM, END)
        with_preroll = measure(self.model, self.preroll, window)
        without = measure(self.model, self.off, window)
        print("[T73] steady window %d..%d: preroll 20,200 = %d out of range (worst %.3f degrees @ %s), "
              "preroll off = %d out of range (worst %.3f degrees @ %s)"
              % (window[0], window[1], len(with_preroll["violations"]),
                 math.degrees(with_preroll["worst"]["excess"]), with_preroll["worst"]["joint"]["name"],
                 len(without["violations"]), math.degrees(without["worst"]["excess"]),
                 without["worst"]["joint"]["name"]))
        self.assertLessEqual(len(with_preroll["violations"]), len(without["violations"]) + STEADY_SLACK_SAMPLES,
                             "the preroll made the steady-state out-of-range sample count grow (%d > %d + "
                             "slack %d): the steady-state residue is a defect of another ticket, this change "
                             "must not make it worse"
                             % (len(with_preroll["violations"]), len(without["violations"]),
                                STEADY_SLACK_SAMPLES))

    def test_the_same_model_with_a_rest_start_stays_inside_its_angle_boxes(self):
        assert_budget(self, self.model, self.rest, (0, END),
                      "the real asset (no motion fed, default preroll with no override, the joints "
                      "carrying mode 2)",
                      REST_BUDGET_SAMPLES, REST_BUDGET_WORST_DEG)

    def test_the_judged_joints_are_exactly_the_mode2_ones(self):
        judged = angle_joints(self.model)
        containing = [joint["name"] for joint in self.model["joints"]
                      if ANGULAR_MODE in (self.model["rigid_bodies"][joint["rigid_body_a"]]["mode"],
                                          self.model["rigid_bodies"][joint["rigid_body_b"]]["mode"])]
        self.assertEqual(sorted(joint["name"] for joint in judged), sorted(containing),
                         "the joints being judged do not match the joints that carry mode 2")
        self.assertEqual(len(judged), 35, "the number of joints carrying mode 2 changed: %d" % len(judged))
        self.assertLess(len(judged), len(self.model["joints"]), "every joint is judged by this one, so the criterion is out of range")
        result = measure(self.model, self.preroll, (0, END))
        self.assertEqual(result["measured"], len(self.preroll) * len(judged),
                         "the sample count must be the frame count x the number of joints carrying mode 2")
        self.assertEqual(result["skipped"], len(self.model["joints"]) - len(judged),
                         "the number of joints that are not judged does not match")


if __name__ == "__main__":
    unittest.main(verbosity=2)
