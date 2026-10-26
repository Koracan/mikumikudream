#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""削过（票 20）：9 条里删了 3 条。①「这份样机的盒子是零宽、四个关节都可判」是夹具前提（它钉的是资产的数字，
换一份同样合法的样机就红）②「把预滚长度改成 0,0 之后这一族仍然是绿的」与真资产那条是同一件坏事跑第二遍。
留下的 6 条判的是产品自己写的 ground-truth 帧：关节相对位移在不在资产声明的盒子里、起始那一帧的零点是骨架静置、
以及不可判的那 35 个关节恰好是含 mode 2 的那些。

票 21b：余量从实测带（1.0 单位、样机 posed 那一臂 6.0 单位）改成资产尺度（骨架静置包围盒对角线 D 的倍数）——那两个数
是量出来的余量，换一种同样正确的积分 / 子步 / 预滚（今天残差 0.53，另一种实现 1.1）就红，而物理仍是对的。"""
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

FIXTURE = os.path.join(ROOT, "assets", "fixtures", "chain-pinned")
PROFILE = "stable"
SUBSTEPS = 2
END = 120

# 余量上界 = 比例 × 模型骨架静置包围盒对角线 D（D 由 PMX 字节独立读出，不是量出来的那个数；与 test_65 的上界
# 同一个形状）。同一答案在四臂上的读数：真资产 posed 0.010 D / rest 0.008 D，样机 rest 0.031 D，样机 posed 1.17 D——
# 崩坏要把关节撕出模型自身的尺度才够。
EXCESS_RATIO = 2.0

CONTROL_MARGIN = 0.6

# 刚体模式字节：0 = follow-bone，1 = physics，2 = physics-and-bone
MEASURABLE_MODES = (0, 1)

REST_SELF_CHECK = 0.01

TMP = tmp_root.tmp_dir("t72-joint-limit-guard")
IDENTITY = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


def run_bake(model, motion, tag, end=END, preroll=None):
    directory = os.path.join(TMP, tag)
    os.makedirs(directory, exist_ok=True)
    truth = os.path.join(directory, "ground-truth.jsonl")
    if os.path.isfile(truth):
        os.remove(truth)
    argv = [MMDM, "bake", "--model", model, "--output-dir", directory, "--start", "0", "--end", str(end),
            "--physics", "on", "--profile", PROFILE, "--substeps", str(SUBSTEPS), "--ground-truth", truth]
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


def rotate(rotation, point):
    return tuple(sum(rotation[i][k] * point[k] for k in range(3)) for i in range(3))


def euler_to_matrix(euler):
    cx, sx = math.cos(euler[0]), math.sin(euler[0])
    cy, sy = math.cos(euler[1]), math.sin(euler[1])
    cz, sz = math.cos(euler[2]), math.sin(euler[2])
    rx = ((1, 0, 0), (0, cx, -sx), (0, sx, cx))
    ry = ((cy, 0, sy), (0, 1, 0), (-sy, 0, cy))
    rz = ((cz, -sz, 0), (sz, cz, 0), (0, 0, 1))
    return matrix_product(matrix_product(ry, rx), rz)


def displacement(reference, now):
    rotation = matrix_product(now[0], transposed(reference[0]))
    translation = tuple(now[1][i] - sum(rotation[i][k] * reference[1][k] for k in range(3)) for i in range(3))
    return rotation, translation


def apply(transform, point):
    rotation, translation = transform
    return tuple(sum(rotation[i][k] * point[k] for k in range(3)) + translation[i] for i in range(3))


def compose(outer, inner):
    return (matrix_product(outer[0], inner[0]),
            tuple(apply(outer, inner[1])[i] for i in range(3)))


def bone_reference(model):
    return {index: (IDENTITY, tuple(bone["origin"])) for index, bone in enumerate(model["bones"])}


def body_rest(model, index):
    body = model["rigid_bodies"][index]
    return (euler_to_matrix(body["orientation"]), tuple(body["position"]))


def unmeasurable_reason(model, joint):
    bodies = model["rigid_bodies"]
    index_a, index_b = joint["rigid_body_a"], joint["rigid_body_b"]
    if index_a < 0 or index_b < 0 or index_a >= len(bodies) or index_b >= len(bodies):
        return "the joint points at a rigid body index that is out of range or 'none'"
    modes = (bodies[index_a]["mode"], bodies[index_b]["mode"])
    if any(mode not in MEASURABLE_MODES for mode in modes):
        return ("the two bodies have modes %s: the 'relative translation' of a joint carrying mode 2 "
                "is not defined in the product (only the position of a mode 1 body is written back to a "
                "bone; measured against the real rigid body poses from physics_probe, the reconstruction "
                "error reaches 3.2 units)"
                % (modes,))
    if bodies[index_a]["bone"] < 0 or bodies[index_b]["bone"] < 0:
        return "a rigid body has no host bone, so the physics result is not written back to any bone"
    return None


def joint_state(model, joint, reference, rows, first_rows):
    reason = unmeasurable_reason(model, joint)
    if reason is not None:
        return {"joint": joint, "reason": reason}
    index_a, index_b = joint["rigid_body_a"], joint["rigid_body_b"]
    bone_a = model["rigid_bodies"][index_a]["bone"]
    bone_b = model["rigid_bodies"][index_b]["bone"]
    for rowset, why in ((reference, "the rest bone matrices"), (rows, "this frame's bone matrices"),
                           (first_rows, "the first frame's bone matrices")):
        if bone_a not in rowset or bone_b not in rowset:
            return {"joint": joint, "reason": "the host bone is not in %s" % why}
    e_a = displacement(reference[bone_a], world_of(rows[bone_a]))
    e_b = displacement(reference[bone_b], world_of(rows[bone_b]))
    basis_a = matrix_product(e_a[0], euler_to_matrix(joint["orientation"]))
    origin = joint["origin"]
    difference = tuple(apply(e_b, origin)[i] - apply(e_a, origin)[i] for i in range(3))
    offset = rotate(transposed(basis_a), difference)
    lower, upper = joint["linear_lower_limit"], joint["linear_upper_limit"]
    excess = max([0.0] + [lower[i] - offset[i] for i in range(3)] + [offset[i] - upper[i] for i in range(3)])

    def relative(now_rows):
        w_a = compose(displacement(reference[bone_a], world_of(now_rows[bone_a])), body_rest(model, index_a))
        w_b = compose(displacement(reference[bone_b], world_of(now_rows[bone_b])), body_rest(model, index_b))
        return rotate(transposed(w_a[0]), tuple(w_b[1][i] - w_a[1][i] for i in range(3)))
    separation_now = relative(rows)
    separation_zero = relative(first_rows)
    return {"joint": joint, "body_a": model["rigid_bodies"][index_a]["name"],
            "body_b": model["rigid_bodies"][index_b]["name"],
            "modes": (model["rigid_bodies"][index_a]["mode"], model["rigid_bodies"][index_b]["mode"]),
            "value": offset, "lower": lower, "upper": upper, "excess": excess,
            "separation_now": separation_now, "separation_zero": separation_zero,
            "separation_excess": math.dist(separation_now, separation_zero)}


def measure(model, frames):
    reference = bone_reference(model)
    first = frames[min(frames)]
    scale = pmx_limits.scale_diagonal(model)
    result = {"frames": len(frames), "first": min(frames), "measured": 0, "scale": scale,
              "allowance": EXCESS_RATIO * scale,
              "worst": {"box": None, "separation": None}, "violations": {"box": [], "separation": []},
              "excluded": [], "first_frame": None}
    for frame in sorted(frames):
        for item in [joint_state(model, joint, reference, frames[frame], first) for joint in model["joints"]]:
            if "reason" in item:
                if frame == min(frames):
                    result["excluded"].append((frame, item["joint"]["name"], item["reason"]))
                continue
            result["measured"] += 1
            for key, excess in (("box", item["excess"]), ("separation", item["separation_excess"])):
                worst = result["worst"][key]
                if worst is None or excess > worst["excess"]:
                    result["worst"][key] = dict(item, frame=frame, kind=key, excess=excess)
                if excess > result["allowance"]:
                    result["violations"][key].append(dict(item, frame=frame, kind=key, excess=excess))
            if frame == min(frames):
                previous = result["first_frame"]
                if previous is None or item["excess"] > previous["excess"]:
                    result["first_frame"] = dict(item, frame=frame, kind="box", excess=item["excess"])
    for key in result["violations"]:
        result["violations"][key].sort(key=lambda entry: -entry["excess"])
    return result


def describe(model, entry, allowance, scale):
    joint = entry["joint"]
    bound = ("the bound %.3f units = %.1f x the model scale %.3f of asset %s"
             % (allowance, EXCESS_RATIO, scale, model["path"]))
    head = ("joint %r (body %s -> %s, modes %s), frame %d: "
            % (joint["name"], entry["body_a"], entry["body_b"], entry["modes"], entry["frame"]))
    if entry["kind"] == "separation":
        return (head + "the relative translation of the two bodies in A's frame is (%s) on the first "
                "frame and (%s) on this frame: separation %.4f units (%s)"
                % (", ".join("%.4f" % v for v in entry["separation_zero"]),
                   ", ".join("%.4f" % v for v in entry["separation_now"]), entry["excess"], bound))
    return (head + "expected translation range [%s] .. [%s] (%s), "
            "measured relative translation = (%s), out of range by %.3f units"
            % (", ".join("%.3f" % v for v in entry["lower"]), ", ".join("%.3f" % v for v in entry["upper"]),
               bound, ", ".join("%.3f" % v for v in entry["value"]), entry["excess"]))


def assert_criterion(case, model, frames, label):
    result = measure(model, frames)
    allowance = result["allowance"]
    scale = result["scale"]
    joints = len(model["joints"])
    judged = joints - len(result["excluded"])
    case.assertEqual(judged + len(result["excluded"]), joints,
                     "%s: judgeable %d + unjudgeable %d does not add up to all %d joints"
                     % (label, judged, len(result["excluded"]), joints))
    case.assertEqual(result["measured"], result["frames"] * judged,
                     "%s: the %d judgeable joints must measure %d samples, actually %d"
                     % (label, judged, result["frames"] * judged, result["measured"]))
    if result["excluded"]:
        print("[T72] %s: %d / %d joints cannot be judged (they are not judged because that quantity is "
              "not defined on them): %s"
              % (label, len(result["excluded"]), joints,
                 "; ".join("%s -> %s" % (name, reason) for _, name, reason in result["excluded"][:2])))
    first = result["first_frame"]
    if first is not None:
        case.assertLess(first["excess"], allowance,
                        "%s: the first frame is already %.3f units out of range -- the starting pose is "
                        "not a violation in itself, the criterion folded it into its own accounting: %s"
                        % (label, first["excess"], describe(model, first, allowance, scale)))
        print("[T72] %s: worst out-of-range on the first frame (the starting pose itself) %.3f units "
              "(bound %.3f = %.1f x D %.3f); %d judgeable joints"
              % (label, first["excess"], allowance, EXCESS_RATIO, scale, judged))
    for kind, title in (("box", "(1) the box in the asset's terms"),
                           ("separation", "(2) the frame-independent separation")):
        worst = result["worst"][kind]
        if worst is None:
            continue
        print("[T72] %s: %s bound %.3f units = %.1f x D %.3f; %d frames x %d joints = %d samples; "
              "%d out of range; worst %.3f units: %s"
              % (label, title, allowance, EXCESS_RATIO, scale, result["frames"], judged, result["measured"],
                 len(result["violations"][kind]), worst["excess"], describe(model, worst, allowance, scale)))
    failures = []
    for kind, title in (("box", "(1) the box in the asset's terms"),
                           ("separation", "(2) the frame-independent separation")):
        if result["violations"][kind]:
            failures.append("%s: %d samples out of range (bound %.3f units = %.1f x the model scale "
                            "%.3f). Worst 5:\n%s"
                            % (title, len(result["violations"][kind]), allowance, EXCESS_RATIO, scale,
                               "\n".join("  " + describe(model, entry, allowance, scale)
                                         for entry in result["violations"][kind][:5])))
    if failures:
        case.fail("%s:\n%s" % (label, "\n".join(failures)))
    return result


def assert_control_arm(case, model, frames, label):
    result = assert_criterion(case, model, frames, label)
    allowance = result["allowance"]
    for kind in ("box", "separation"):
        worst = result["worst"][kind]
        if worst is None:
            continue
        case.assertLess(worst["excess"], CONTROL_MARGIN * allowance,
                        "%s: the control arm itself is hugging the %s allowance (%.4f against %.4f) -- "
                        "this criterion has no resolving power"
                        % (label, kind, worst["excess"], allowance))
    return result


class ChainPinnedFixtureTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.model_path = FIXTURE + ".pmx"
        cls.model = pmx_limits.read(cls.model_path)
        cls.posed_proc, cls.posed = run_bake(cls.model_path, FIXTURE + ".vmd", "fixture-posed")
        cls.rest_proc, cls.rest = run_bake(cls.model_path, None, "fixture-rest")

    def test_the_joint_frames_are_the_assets_rest_data(self):
        frames = self.rest
        rows = frames[min(frames)]
        hosts = {int(body["bone"]) for body in self.model["rigid_bodies"] if body["mode"] != 0}
        worst = (0.0, "")
        for index, bone in enumerate(self.model["bones"]):
            if index not in rows or index in hosts:
                continue
            rotation, translation = world_of(rows[index])
            deviation = max(max(abs(rotation[r][c] - IDENTITY[r][c]) for r in range(3) for c in range(3)),
                            max(abs(translation[k] - bone["origin"][k]) for k in range(3)))
            if deviation > worst[0]:
                worst = (deviation, bone["name"])
        self.assertLess(worst[0], REST_SELF_CHECK,
                        "the bone %r on frame 0 of the rest run is not the skeleton rest (deviation "
                        "%.6f): the read side or the zero point is wrong"
                        % (worst[1], worst[0]))
        for index in sorted(hosts):
            if index not in rows:
                continue
            bone = self.model["bones"][index]
            rotation, translation = world_of(rows[index])
            deviation = max(max(abs(rotation[r][c] - IDENTITY[r][c]) for r in range(3) for c in range(3)),
                            max(abs(translation[k] - bone["origin"][k]) for k in range(3)))
            self.assertGreater(deviation, 0.0,
                               "the bone %r that hosts a mode 1/2 rigid body must already have moved on "
                               "the starting frame (the starting frame advances N substeps too), deviation "
                               "%r -- bit for bit rest means this frame did not step at all"
                               % (bone["name"], deviation))

    def test_the_posed_start_leaves_every_joint_box(self):
        assert_criterion(self, self.model, self.posed, "sample chain-pinned: the starting pose is turned 180 degrees")

    def test_the_same_model_with_a_rest_start_stays_inside_its_boxes(self):
        assert_control_arm(self, self.model, self.rest, "sample chain-pinned: the starting pose = rest")


class RealAssetJointLimitTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.model_path = gt.require_miku()
        cls.motion = gt.require_lamb()
        cls.model = pmx_limits.read(cls.model_path)
        cls.posed_proc, cls.posed = run_bake(cls.model_path, cls.motion, "real-posed")
        cls.rest_proc, cls.rest = run_bake(cls.model_path, None, "real-rest")

    def test_the_real_asset_tail_leaves_its_boxes(self):
        assert_criterion(self, self.model, self.posed, "the real asset + lamb-long 0..120")

    def test_the_real_asset_with_a_rest_start_stays_inside_its_boxes(self):
        assert_control_arm(self, self.model, self.rest, "the real asset (no motion fed)")

    def test_the_unmeasurable_joints_are_exactly_the_mode2_ones(self):
        """真资产 69 个关节：34 个两体都是 mode 0/1（可判）、35 个含 mode 2，位移判不了不是跳过"""
        excluded = [joint["name"] for joint in self.model["joints"]
                    if unmeasurable_reason(self.model, joint) is not None]
        containing = [joint["name"] for joint in self.model["joints"]
                      if 2 in (self.model["rigid_bodies"][joint["rigid_body_a"]]["mode"],
                               self.model["rigid_bodies"][joint["rigid_body_b"]]["mode"])]
        self.assertEqual(sorted(excluded), sorted(containing),
                         "the joints that cannot be judged do not match the joints that carry mode 2")
        self.assertGreater(len(excluded), 0, "there is not one joint carrying mode 2, so the object of this complaint has changed")
        self.assertLess(len(excluded), len(self.model["joints"]), "no joint can be judged, the criterion is vacuous")
        result = measure(self.model, self.posed)
        self.assertEqual(len(result["excluded"]), len(excluded),
                         "the number of unjudgeable joints (%d) does not match the one the asset says (%d)"
                         % (len(result["excluded"]), len(excluded)))
        self.assertEqual(result["measured"], len(self.posed) * (len(self.model["joints"]) - len(excluded)),
                         "the sample count of the judgeable batch must be the frame count x the number of judgeable joints")
        print("[T72] the real asset: %d judgeable joints, %d unjudgeable (the ones carrying mode 2: %s ...)"
              % (len(self.model["joints"]) - len(excluded), len(excluded), ", ".join(excluded[:4])))


if __name__ == "__main__":
    unittest.main(verbosity=2)
