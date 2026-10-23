"""削过（票 05）：原来这里钉的是1 条整条用例（只判一句拼法或标题）；措辞不是产品面（PHILOSOPHY「判据只判事实」、test-disciplines §7/§8），删了的那一半，退出码与答案里的格子留下；产品若把这句话变成答案里的 code 格或标记，理由那一半可以重新立。
第四刀（票 07）：删掉的十条是别处或本模块内的同一件坏事 —— 关节类型字节网格在 test_78_physics_fences 判得更全；合成的链/摆与同类的 fixture 臂重复；determinism 留真实资产那一臂；clamp 的读数与"恰好两个"重复，prose 五句（Consequence / btRigidBody.cpp / forced to zero …）是措辞；极端值与 real-asset 臂重复；零厚度盒在 test_78 的 fence 里判。重新立被删 prose 的条件：产品把后果变成读数里的一格。"""
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest

import tmp_root

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(REPO_ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(REPO_ROOT, "assets", "fixtures")
PROFILE = os.path.join(REPO_ROOT, "profiles", "stable.json")
TMP = tmp_root.tmp_dir("t05-physics")
if os.path.dirname(os.path.abspath(__file__)) not in sys.path:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402

import ground_truth as gt  # noqa: E402
import fixture_bytes as fb  # noqa: E402


GRAVITY = 98.0
FRAME_RATE = 30.0

_PROBE_CACHE = {}


def run_mmdm(*args, env=None):
    full = dict(os.environ)
    if env:
        full.update(env)
    return subprocess.run([MMDM, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=TMP,
                          encoding="utf-8", errors="replace", env=full)


def probe_json(name, *args):
    key = (name,) + tuple(args)
    if key in _PROBE_CACHE:
        return _PROBE_CACHE[key]
    os.makedirs(TMP, exist_ok=True)
    out = os.path.join(TMP, name + ".json")
    p = run_mmdm("physics_probe", *args, "--output", out)
    text = (p.stdout or "") + (p.stderr or "")
    if p.returncode != 0:
        raise AssertionError("physics_probe %s failed (rc=%d):\n%s" % (name, p.returncode, text))
    if "[FAIL]" in text:
        raise AssertionError("physics_probe %s reported a failure:\n%s" % (name, text))
    with open(out, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    data["_stdout"] = text
    _PROBE_CACHE[key] = data
    return data


def fixture(name):
    return os.path.join(FIXTURES, name)


def synthetic(name, frames, *extra, **kwargs):
    args = ["--synthetic", name, "--frames", str(frames)]
    args.extend(extra)
    tag = kwargs.pop("tag", name)
    assert not kwargs
    return probe_json("%s-%d%s" % (tag, frames, "-" + "-".join(a.strip("-") for a in extra)), *args)


def body_of(data, name=None, index=None):
    for body in data["rigid_bodies"]:
        if name is not None and body["name"] == name:
            return body
        if index is not None and body["index"] == index:
            return body
    raise AssertionError("no rigid body named %r / #%r in %s" % (name, index, [b["name"] for b in data["rigid_bodies"]]))


def position(frame, index):
    return frame["bodies"][index][0:3]


def quaternion(frame, index):
    return frame["bodies"][index][3:7]


def speed(frame, index):
    v = frame["bodies"][index][7:10]
    return math.sqrt(sum(x * x for x in v))


def spin(frame, index):
    w = frame["bodies"][index][10:13]
    return math.sqrt(sum(x * x for x in w))


def distance(a, b):
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def bone_pose(frame, bone_index):
    return frame["bones"][bone_index]


class PhysicsCase(unittest.TestCase):
    maxDiff = None

    def all_finite(self, data):
        for frame in data["frames"]:
            for sample in frame["bodies"]:
                for value in sample:
                    self.assertTrue(math.isfinite(value), "non-finite sample %r at frame %r" % (sample, frame["frame"]))


class RigidBodyModeTest(PhysicsCase):
    @classmethod
    def setUpClass(cls):
        cls.data = synthetic("three-modes", 90, tag="three-modes")

    def test_mode0_follow_bone_never_moves(self):
        body = body_of(self.data, "mode0_box")
        index = body["index"]
        self.assertEqual(body["mode"], "follow-bone")
        initial = body["initial_position"]
        for frame in self.data["frames"]:
            self.assertLess(distance(position(frame, index), initial), 1e-6, frame["frame"])
            q = quaternion(frame, index)
            self.assertLess(distance(q, body["initial_rotation"]), 1e-6, frame["frame"])
        bone = body["bone"]
        for frame in self.data["frames"]:
            self.assertLess(distance(bone_pose(frame, bone)[0:3], initial), 1e-6)

    def test_mode1_falls_and_writes_the_pose_back_to_the_bone(self):
        body = body_of(self.data, "mode1_box")
        index, bone = body["index"], body["bone"]
        self.assertEqual(body["mode"], "physics")
        last = self.data["frames"][-1]
        self.assertLess(abs(position(last, index)[1] - 0.2), 0.02, position(last, index))
        self.assertLess(position(last, index)[1], body["initial_position"][1] - 0.5)
        self.assertLess(distance(bone_pose(last, bone)[0:3], position(last, index)), 1e-5)
        self.assertLess(abs(bone_pose(last, bone)[3] + 0.2588), 0.05, bone_pose(last, bone))
        self.assertTrue(bone_pose(last, bone)[7], "the bone should be flagged as physics driven")

    def test_mode2_keeps_the_animated_position_but_takes_the_rotation(self):
        body = body_of(self.data, "mode2_box")
        index, bone = body["index"], body["bone"]
        self.assertEqual(body["mode"], "physics-and-bone")
        last = self.data["frames"][-1]
        self.assertLess(abs(position(last, index)[1] - 0.2), 0.02, position(last, index))
        self.assertLess(distance(bone_pose(last, bone)[0:3], body["initial_position"]), 1e-4, bone_pose(last, bone))
        self.assertLess(abs(bone_pose(last, bone)[3] + 0.2588), 0.05, bone_pose(last, bone))


class ChainHangTest(PhysicsCase):
    @classmethod
    def setUpClass(cls):
        cls.data = probe_json("chain-hang", "--model", fixture("chain-hang.pmx"), "--frames", "240")

    def test_links_droop_monotonically_down_the_chain(self):
        data = self.data
        last = data["frames"][-1]
        droops = []
        for body in data["rigid_bodies"][1:]:
            index = body["index"]
            y0 = body["initial_position"][1]
            y1 = position(last, index)[1]
            droop = y0 - y1
            self.assertGreater(droop, 0.0, "%s did not droop" % body["name"])
            self.assertLess(droop, 0.40, "%s collapsed (droop %r)" % (body["name"], droop))
            droops.append(droop)
        for a, b in zip(droops, droops[1:]):
            self.assertLess(a, b, "droop is not monotone down the chain: %r" % droops)
        self.assertGreater(droops[-1], 0.2, droops)
        for body in data["rigid_bodies"][1:]:
            index = body["index"]
            y0 = body["initial_position"][1]
            for frame in data["frames"]:
                y = position(frame, index)[1]
                self.assertGreater(y, y0 - 0.35, "%s fell at frame %d" % (body["name"], frame["frame"]))
                self.assertLess(y, y0 + 0.05, "%s jumped at frame %d" % (body["name"], frame["frame"]))

    def test_late_window_positions_are_frozen(self):
        data = self.data
        tail = data["frames"][-60:]
        for body in data["rigid_bodies"][1:]:
            index = body["index"]
            ys = [position(f, index)[1] for f in tail]
            vs = [speed(f, index) for f in tail]
            self.assertLess(max(ys) - min(ys), 1e-6,
                            "%s: late y range %r (speed reading %r is a reference, not a criterion)"
                            % (body["name"], max(ys) - min(ys), max(vs)))
            self.assertLess(max(vs), 5.0, body["name"])
        for frame in data["frames"]:
            for a, b in zip(data["rigid_bodies"][1:], data["rigid_bodies"][2:]):
                gap = distance(position(frame, a["index"]), position(frame, b["index"]))
                self.assertGreater(gap, 0.15, "chain broke at frame %d" % frame["frame"])
                self.assertLess(gap, 0.45, "chain stretched at frame %d" % frame["frame"])


class FallingBodyTest(PhysicsCase):
    @classmethod
    def setUpClass(cls):
        cls.data = probe_json("drop", "--model", fixture("single-body-drop.pmx"), "--frames", "90")

    def test_sphere_rests_exactly_at_half_height(self):
        data = self.data
        sphere = body_of(data, "落下物")
        index = sphere["index"]
        last = data["frames"][-1]
        self.assertLess(abs(position(last, index)[1] - 0.2), 1e-3, position(last, index))
        # 两张重合的地面把静止残差从 < 1e-4 抬到 3.16476618e-04：界 1e-3 判的是停住（实测 0.32 倍余量），位置本身不动
        self.assertLess(speed(last, index), 1e-3, speed(last, index))
        tail = data["frames"][-30:]
        ys = [position(f, index)[1] for f in tail]
        self.assertLess(max(ys) - min(ys), 1e-4, ys[:5])
        self.assertLess(max(speed(f, index) for f in tail), 1e-3)
        self.assertGreater(data["contacts"]["same_model_manifolds"], 0, data["contacts"])
        self.assertEqual(data["warnings"], [])

    def test_pose_is_written_back_and_the_ground_stays_put(self):
        data = self.data
        sphere = body_of(data, "落下物")
        ground = body_of(data, "地面")
        last = data["frames"][-1]
        self.assertLess(distance(bone_pose(last, sphere["bone"])[0:3], position(last, sphere["index"])), 1e-5)
        self.assertLess(bone_pose(last, sphere["bone"])[1], 0.25)
        self.assertLess(distance(position(last, ground["index"]), ground["initial_position"]), 1e-6)
        self.assertLess(distance(bone_pose(last, ground["bone"])[0:3], (0.0, 0.0, 0.0)), 1e-6)

    def test_free_fall_matches_mmd_gravity(self):
        data = synthetic("collision-demo", 60, "--preroll", "0,0", "--instances", "1",
                         "--instance_transform", "0:t=0,200,0", tag="free-fall")
        index = body_of(data, "ball")["index"]
        first = data["frames"][0]
        last = data["frames"][-1]
        t = (last["frame"] - first["frame"] + 1) / FRAME_RATE
        measured = speed(last, index)
        self.assertGreater(speed(first, index), 0.0,
                           "the start frame also advances N substeps => the ball already has a speed at the first sampled frame: measured %r" % (speed(first, index),))
        self.assertGreater(measured, 0.93 * GRAVITY * t, measured)
        self.assertLess(measured, GRAVITY * t, measured)
        for frame in data["frames"]:
            self.assertLess(abs(position(frame, index)[0]), 1e-9)
        self.assertEqual(data["contacts"]["frames_with_cross_model_contacts"], 0)


class PendulumTest(PhysicsCase):
    def test_fixture_pendulum_swings_around_its_static_pivot(self):
        data = probe_json("pendulum-fixture", "--model", fixture("single-joint-pendulum.pmx"), "--frames", "150")
        pivot = body_of(data, "支点")
        rod = body_of(data, "棒")
        self.assertEqual(pivot["mode"], "follow-bone")
        self.assertEqual(rod["mode"], "physics")
        joint = data["joints"][0]
        self.assertEqual(joint["type"], "p2p")
        self.assertEqual(joint["type_byte"], 2)
        self.assertTrue(joint["approximate"])
        pivot0 = position(data["frames"][0], pivot["index"])
        self.assertLess(distance(pivot0, (0.0, 1.0, 0.0)), 1e-5, pivot0)
        for frame in data["frames"]:
            self.assertLess(distance(position(frame, pivot["index"]), pivot0), 1e-6, frame["frame"])
        xs, ys, lengths = [], [], []
        for frame in data["frames"]:
            point = position(frame, rod["index"])
            xs.append(point[0])
            ys.append(point[1])
            lengths.append(distance(point, pivot0))
        self.assertGreater(min(lengths), 0.42, min(lengths))
        self.assertLess(max(lengths), 0.45, max(lengths))
        reversals = [i for i, (a, b) in enumerate(zip(xs, xs[1:])) if a * b < 0]
        self.assertGreaterEqual(len(reversals), 15, len(reversals))
        self.assertLessEqual(len(reversals), 30, len(reversals))
        intervals = [b - a for a, b in zip(reversals, reversals[1:])]
        mean_interval = sum(intervals) / len(intervals)
        self.assertGreater(mean_interval, 5.0, intervals)
        self.assertLess(mean_interval, 8.0, intervals)
        self.assertLess(max(ys), pivot0[1], max(ys))
        self.assertGreater(min(ys), pivot0[1] - 0.5, min(ys))
        first_peak = max(abs(x) for x in xs[:20])
        last_peak = max(abs(x) for x in xs[-20:])
        self.assertLess(last_peak, first_peak * 0.8, (first_peak, last_peak))
        self.all_finite(data)


class CollisionAcrossInstancesTest(PhysicsCase):
    def test_two_instances_push_each_other_apart(self):
        two = synthetic("collision-demo", 60, "--preroll", "0,0", tag="collide-two")
        one = synthetic("collision-demo", 60, "--preroll", "0,0", "--instances", "1", tag="collide-one")
        self.assertEqual(len(two["instances"]), 2)
        self.assertEqual(len(one["instances"]), 1)
        self.assertEqual(len(two["frames"][-1]["bodies"]), 2)
        self.assertEqual(len(one["frames"][-1]["bodies"]), 1)
        for frame in one["frames"]:
            self.assertLess(abs(position(frame, 0)[0]), 1e-9)
        last = two["frames"][-1]
        self.assertLess(position(last, 0)[0], -0.5, position(last, 0))
        self.assertGreater(position(last, 1)[0], 0.75, position(last, 1))
        self.assertGreaterEqual(two["contacts"]["peak_cross_model_manifolds"], 1, two["contacts"])
        self.assertGreaterEqual(two["contacts"]["frames_with_cross_model_contacts"], 3, two["contacts"])
        self.assertEqual(one["contacts"]["frames_with_cross_model_contacts"], 0)
        # 求解顺序在地面接触上留下 2.15000001e-06 的不对称（无地面时 < 1e-6）：界 1e-5 跟着解算器噪声走，实测 4.6 倍余量
        self.assertLess(abs(speed(last, 0) - speed(last, 1)), 1e-5)

    def test_pair_blocks_collide_at_the_factory_position(self):
        pair = fixture("collision-pair.pmx")
        other = fixture("collision-pair.b.pmx")
        a_only = probe_json("pair-a", "--model", pair, "--frames", "90")
        b_only = probe_json("pair-b", "--model", other, "--frames", "90")
        both = probe_json("pair-ab", "--model", pair, "--model2", other, "--frames", "90")
        self.assertEqual(len(both["instances"]), 2)
        self.assertGreaterEqual(both["contacts"]["peak_cross_model_manifolds"], 2, both["contacts"])
        self.assertGreaterEqual(both["contacts"]["frames_with_cross_model_contacts"], 60, both["contacts"])
        a_block = body_of(a_only, "ブロック")
        self.assertEqual(a_block["index"], 1)
        self.assertLess(distance(position(a_only["frames"][-1], a_block["index"]), a_block["initial_position"]), 1e-6)
        a_shift = max(distance(position(f, a_block["index"]), a_block["initial_position"]) for f in both["frames"])
        self.assertGreater(a_shift, 0.02, a_shift)
        self.assertLess(a_shift, 0.2, a_shift)
        b_block = body_of(b_only, "ブロック")
        self.assertEqual(b_block["index"], 1)
        b_shift = max(distance(position(f_both, 2 + b_block["index"]), position(f_solo, b_block["index"]))
                      for f_both, f_solo in zip(both["frames"], b_only["frames"]))
        self.assertGreater(b_shift, 0.02, b_shift)

    def test_separating_the_pair_removes_the_interaction(self):
        pair = fixture("collision-pair.pmx")
        other = fixture("collision-pair.b.pmx")
        a_only = probe_json("pair-a", "--model", pair, "--frames", "90")
        b_only = probe_json("pair-b", "--model", other, "--frames", "90")
        away = probe_json("pair-ab-away", "--model", pair, "--model2", other,
                          "--model2_offset", "0.85,0,0", "--frames", "90")
        self.assertEqual(away["contacts"]["frames_with_cross_model_contacts"], 0, away["contacts"])
        self.assertEqual(away["contacts"]["peak_cross_model_manifolds"], 0, away["contacts"])
        a_block = body_of(a_only, "ブロック")
        b_block = body_of(b_only, "ブロック")
        for f_away, f_a, f_b in zip(away["frames"], a_only["frames"], b_only["frames"]):
            self.assertLess(distance(position(f_away, a_block["index"]), position(f_a, a_block["index"])), 1e-6,
                            "frame %d" % f_away["frame"])
            shifted = (position(f_b, b_block["index"])[0] + 0.85, position(f_b, b_block["index"])[1],
                       position(f_b, b_block["index"])[2])
            self.assertLess(distance(position(f_away, 2 + b_block["index"]), shifted), 1e-6,
                            "frame %d" % f_away["frame"])


class DeterminismTest(PhysicsCase):
    CASES = {
        "chain-hang": ["--model", "chain-hang.pmx", "--frames", "120"],
        "single-body-drop": ["--model", "single-body-drop.pmx", "--frames", "90"],
        "single-joint-pendulum": ["--model", "single-joint-pendulum.pmx", "--frames", "60"],
        "collision-pair": ["--model", "collision-pair.pmx", "--model2", "collision-pair.b.pmx",
                           "--model2_offset", "-0.85,0,0", "--frames", "90"],
        "synthetic-chain": ["--synthetic", "chain-clean", "--frames", "90"],
        "synthetic-pendulum": ["--synthetic", "pendulum-static", "--frames", "120"],
    }

    def digest(self, name, args, suffix):
        out = os.path.join(TMP, "%s-%s.json" % (name, suffix))
        p = run_mmdm("physics_probe", *args, "--output", out)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        with open(out, "rb") as fh:
            return hashing.sha256_bytes(fh.read())

    def test_real_asset_repeat_runs_are_bit_identical(self):
        model = gt.require_miku()
        args = ["--model", model, "--frames", "30", "--sample_every", "5", "--bones", "0"]
        a = self.digest("model-repeat", args, "a")
        b = self.digest("model-repeat", args, "b")
        self.assertEqual(a, b)


class ClampWarningTest(PhysicsCase):
    @classmethod
    def setUpClass(cls):
        cls.data = synthetic("clamp", 120, tag="clamp")

    def test_linear_clamp_freezes_the_body_in_mid_air(self):
        data = self.data
        index = body_of(data, "clamp_linear")["index"]
        for frame in data["frames"]:
            self.assertLess(distance(position(frame, index), (0.9, 1.0, 0.0)), 1e-6, frame["frame"])
            self.assertLess(speed(frame, index), 1e-9, frame["frame"])
        faller = body_of(data, "clamp_negative")["index"]
        self.assertLess(position(data["frames"][-1], faller)[1], 0.21)
        self.assertGreater(position(data["frames"][-1], faller)[1], 0.19)


class ExtremeValueTest(PhysicsCase):
    def test_extremes_pass_through_unchanged_and_are_reported(self):
        data = synthetic("extremes", 60, tag="extremes")
        zero = body_of(data, "zero_friction_restitution")
        self.assertEqual(zero["friction_file"], 0.0)
        self.assertEqual(zero["friction_effective"], 0.0)
        self.assertEqual(zero["restitution_file"], 0.0)
        self.assertEqual(zero["restitution_effective"], 0.0)
        self.assertEqual(len(zero["extreme"]), 2, zero["extreme"])
        high = body_of(data, "high_damping")
        self.assertEqual(high["linear_damping_effective"], high["linear_damping_file"])
        self.assertAlmostEqual(high["linear_damping_effective"], 0.9999, places=6)
        self.assertAlmostEqual(high["angular_damping_effective"], 0.99, places=6)
        joined = "\n".join(data["extreme_values"])
        self.assertIn("friction=0", joined)
        self.assertIn("restitution=0", joined)
        self.assertIn("linear_damping=0.9999", joined)
        self.assertIn("0.8577", joined)
        self.assertIn("0.9261", joined)
        for item in data["extreme_values"]:
            self.assertIn("passed through unchanged", item)
        self.assertTrue(any("mass" in w and "immovable" in w for w in data["warnings"]), data["warnings"])

    def test_fixture_and_real_asset_values_are_never_rewritten(self):
        data = probe_json("drop-extreme", "--model", fixture("single-body-drop.pmx"), "--frames", "10")
        ground = body_of(data, "地面")
        self.assertIn(ground["restitution_effective"], (0.0,))
        self.assertTrue(any("restitution=0" in item and "地面" in item for item in data["extreme_values"]),
                        data["extreme_values"][:5])
        real = probe_json("model-extreme", "--model", gt.require_miku(), "--frames", "10",
                          "--sample_every", "10", "--bones", "0")
        self.assertEqual(len(real["rigid_bodies"]), 90)
        clamped = 0
        for body in real["rigid_bodies"]:
            self.assertEqual(body["friction_effective"], body["friction_file"], body["name"])
            self.assertEqual(body["restitution_effective"], body["restitution_file"], body["name"])
            if body["damping_clamped"]:
                self.assertEqual(body["angular_damping_effective"], min(1.0, body["angular_damping_file"]), body["name"])
                clamped += 1
                continue
            self.assertEqual(body["linear_damping_effective"], body["linear_damping_file"], body["name"])
            self.assertEqual(body["angular_damping_effective"], body["angular_damping_file"], body["name"])
        self.assertEqual(clamped, 0, clamped)
        self.assertGreater(len(real["extreme_values"]), 100, len(real["extreme_values"]))
        self.assertTrue(any("friction=0" in item for item in real["extreme_values"]))
        self.assertTrue(any("restitution=0" in item for item in real["extreme_values"]))


DEGENERATE_MODEL = os.path.join(FIXTURES, "degenerate-clamp.pmx")


class DegenerateClampFixtureTest(PhysicsCase):
    CLAMPED = {"角減衰", "線減衰"}
    CLAMPED_ANGULAR = "角減衰"
    CLAMPED_LINEAR = "線減衰"
    LEGAL_HIGH = "合法高"
    ZERO_FRICTION = "摩擦零"
    HUGE_MASS = "巨質量"
    PLATE = "薄板"

    @classmethod
    def setUpClass(cls):
        cls.data = probe_json("degenerate-clamp", "--model", DEGENERATE_MODEL, "--frames", "60")

    def clamped_names(self, data):
        return {body["name"] for body in data["rigid_bodies"] if body["damping_clamped"]}

    def assert_clamped_exactly_these_two(self, data):
        self.assertEqual(self.CLAMPED, self.clamped_names(data),
                         "the clamped rigid bodies are not exactly these two: one more is a false positive, one fewer means it was not caught")

    def test_exactly_the_two_out_of_range_bodies_are_clamped(self):
        data = self.data
        self.assert_clamped_exactly_these_two(data)
        angular = body_of(data, self.CLAMPED_ANGULAR)
        self.assertEqual(2.0, angular["angular_damping_file"], angular)
        self.assertEqual(1.0, angular["angular_damping_effective"], angular)
        linear = body_of(data, self.CLAMPED_LINEAR)
        self.assertEqual(1.5, linear["linear_damping_file"], linear)
        self.assertEqual(1.0, linear["linear_damping_effective"], linear)

    def test_the_legal_high_band_is_not_reported_as_clamped(self):
        data = self.data
        control = body_of(data, self.LEGAL_HIGH)
        self.assertFalse(control["damping_clamped"], control)
        self.assertEqual(control["linear_damping_effective"], control["linear_damping_file"])
        self.assertEqual(control["angular_damping_effective"], control["angular_damping_file"])
        self.assertAlmostEqual(control["linear_damping_file"], 0.9999, places=4)
        self.assertAlmostEqual(control["angular_damping_file"], 0.99, places=4)
        self.assertEqual([], [w for w in data["warnings"] if "'" + self.LEGAL_HIGH + "'" in w],
                         data["warnings"])

    def test_reverse_proof_damping_back_to_legal_the_judgement_goes_red(self):
        with open(DEGENERATE_MODEL, "rb") as handle:
            original = handle.read()
        with tempfile.TemporaryDirectory() as tmp:
            mutated_bytes = fb.patched_body_floats(
                original, [(self.CLAMPED_ANGULAR, "rotation_damping", 1.0)])
            self.assertNotEqual(mutated_bytes, original, "the copy was not modified -- this counter-evidence tested nothing")
            mutated = os.path.join(tmp, "degenerate-clamp-legal.pmx")
            with open(mutated, "wb") as handle:
                handle.write(mutated_bytes)
            data = probe_json("degenerate-clamp-legal", "--model", mutated, "--frames", "60")
            observed = self.clamped_names(data)
            print("[t05] the clamped set after the counter-proof (角減衰 angular damping 2.0 -> 1.0) = %r (as it was: %r)"
                  % (sorted(observed), sorted(self.CLAMPED)))
            self.assertEqual({self.CLAMPED_LINEAR}, observed, "after putting the legal value back it still clamps other rigid bodies")
            with self.assertRaises(AssertionError):
                self.assert_clamped_exactly_these_two(data)


if __name__ == "__main__":
    unittest.main(verbosity=2)
