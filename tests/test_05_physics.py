import json
import math
import os
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(REPO_ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(REPO_ROOT, "assets", "fixtures")
PROFILE = os.path.join(REPO_ROOT, "profiles", "stable.json")
TMP = os.path.join(os.path.dirname(os.path.abspath(MMDM)), "test-tmp")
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

    def test_joint_types_are_all_in_range_with_no_fallback_warning(self):
        data = self.data
        joints = data["joints"]
        self.assertEqual(len(joints), 5)
        for joint in joints:
            self.assertGreaterEqual(joint["type_byte"], 0, joint)
            self.assertLessEqual(joint["type_byte"], 5, joint)
        self.assertEqual([j["type_byte"] for j in joints], [5, 0, 0, 0, 0], joints)
        self.assertEqual(joints[0]["type"], "hinge", joints[0])
        self.assertTrue(joints[0]["approximate"], joints[0])
        self.assertIn("btHingeConstraint", joints[0]["mapping"], joints[0])
        self.assertEqual([j["type"] for j in joints[1:]], ["spring-6dof"] * 4, joints)
        for joint in joints[1:]:
            self.assertFalse(joint["approximate"], joint)
        self.assertEqual([w for w in data["warnings"] if "type byte is unavailable" in w], [], data["warnings"])
        hinge_warnings = [w for w in data["warnings"] if "'ヒンジ'" in w]
        self.assertEqual(len(hinge_warnings), 1, data["warnings"])
        self.assertIn("PMX type 5 (hinge)", hinge_warnings[0])

    def test_synthetic_chain_with_well_posed_springs_hangs(self):
        data = synthetic("chain-clean", 90, tag="chain-clean")
        body = body_of(data, "link4")
        index = body["index"]
        last = data["frames"][-1]
        self.assertLess(position(last, index)[1], body["initial_position"][1] - 0.05)
        self.assertGreater(position(last, index)[1], body["initial_position"][1] - 0.3)
        for frame in data["frames"]:
            self.assertGreater(position(frame, index)[1], body["initial_position"][1] - 0.45, frame["frame"])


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
        # 重锚（隐式地面）：这个样机自己的地面盒顶面正好也在 y=0，球现在同时坐在**两张重合的面**上，
        # 静止残差从 < 1e-4 涨到 3.16476618e-04（位置本身不动：末 30 帧 y 的极差实测 0）。
        # 判的是「停住」，所以这一格与下面那条末 30 帧的界对齐到同一个 1e-3（实测 0.32 倍余量）。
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
        # 重锚（默认预滚打开）：这条量的是「球从静止起、只受重力」的速度曲线，而下界 GRAVITY*t 里的 t 是
        # **可见**帧数。预滚开着时世界在起始帧之前就沉下来了（合成场景没有姿态通道，两段预滚等于从静置态
        # 保持 200 步），球在可见范围开始**之前**已经落完并停在地上，实测末帧速率 524.636719 单位/秒
        # （下界 0.93*98*2 = 182.28、上界 196）—— 那不是"自由落体"，是"落体已经结束"。所以这一条把预滚
        # 显式写成 0 + 0：它量的是从起始帧姿态、零速度起跑的那段自由落体，也就是关闭预滚的世界种子。
        # 重锚（隐式地面）：世界现在**每个**都有一个 y=0 的静态平面，而 collision-demo 的球从 y=1 起落，
        # 0.13 秒就落到半径高度上（实测末帧速率 3.57627869e-07）—— 这条判据要的自由落体窗口里已经含
        # 一次落地。把实例抬到 +200 单位：61 帧里最多落 0.5*98*(61/30)² = 202.6… 实测末帧仍在空中
        # （y = 6.0455、速率 192.060699，与加地面之前逐位相同）。判据、时间基与两个界一个数都没改。
        data = synthetic("collision-demo", 60, "--preroll", "0,0", "--instances", "1",
                         "--instance_transform", "0:t=0,200,0", tag="free-fall")
        index = body_of(data, "ball")["index"]
        first = data["frames"][0]
        last = data["frames"][-1]
        # 时间基重锚（每一个可见帧都推进 N 个子步，起始帧也是）：第一个采样帧**已经**走完它自己的 N 个子步，
        # 所以从它到末帧的模拟时间是（末帧 - 首帧 + 1）帧，而不是（末帧 - 首帧）帧 —— 旧写法只在
        # 「起始帧不推进」时等于模拟时间。实测：末帧速率 192.060699，g*t(2.0s)=196（旧时间基下界 192.733）。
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

    def test_synthetic_pendulum_swings_and_decays(self):
        # 重锚（默认预滚打开）：这条数的是可见范围里摆了几个来回、每次摆幅掉多少。预滚开着时摆已经在
        # 200 步保持里摆过并被阻尼，可见范围里只剩很小的残余摆动（实测 max spin 2.76240253 < 5.0），
        # 数的就不再是"这个摆怎么衰减"而是一条已经停下的摆。所以这里显式 0 + 0，恢复这条判据的前提：
        # 摆从起始帧的（不可行/被拉住的）姿态开始摆 —— 那是关闭预滚的世界种子。
        data = synthetic("pendulum-static", 180, "--preroll", "0,0", tag="pendulum")
        bob = body_of(data, "bob")
        index = bob["index"]
        pivot = position(data["frames"][0], body_of(data, "pivot")["index"])
        distances = [distance(position(f, index), pivot) for f in data["frames"]]
        self.assertLess(max(distances), 0.58, max(distances))
        self.assertGreater(min(distances), 0.49, min(distances))
        late = distances[60:]
        self.assertLess(max(abs(d - 0.5) for d in late), 0.01, max(late))
        xs = [position(f, index)[0] for f in data["frames"]]
        crossings = sum(1 for a, b in zip(xs, xs[1:]) if a * b < 0 and abs(a) > 1e-6)
        self.assertGreaterEqual(crossings, 4, xs[:20])
        self.assertGreater(max(spin(f, index) for f in data["frames"]), 5.0)
        frames_x = [(f["frame"], x) for f, x in zip(data["frames"], xs)]
        apexes = []
        for (_, a), (frame_b, b), (_, c) in zip(frames_x[:-2], frames_x[1:-1], frames_x[2:]):
            if abs(b) >= abs(a) and abs(b) >= abs(c) and abs(b) > 0.03:
                apexes.append((frame_b, abs(b)))
        self.assertGreaterEqual(len(apexes), 4, apexes)
        for (_, a), (_, b) in zip(apexes[:6], apexes[1:7]):
            self.assertLess(b, a, apexes)
        self.assertLess(apexes[5][1], apexes[0][1] * 0.5, apexes[:6])
        same_side = [frame for index, (frame, _) in enumerate(apexes) if index % 2 == 0]
        periods = [b - a for a, b in zip(same_side, same_side[1:])]
        self.assertTrue(periods, apexes)
        for period in periods:
            self.assertGreater(period, 11.0, periods)
            self.assertLess(period, 20.0, periods)
        self.all_finite(data)


class CollisionAcrossInstancesTest(PhysicsCase):
    def test_two_instances_push_each_other_apart(self):
        # 重锚（默认预滚打开）：这条要的跨实例碰撞发生在**可见帧里**（要求 >= 3 帧有跨模型接触）。预滚
        # 开着时 200 步保持已经把两颗球撞开、落定，可见范围里一个接触都没有（实测 frames_with_cross_
        # model_contacts = 0，判据因此红）。所以这里显式 0 + 0：这两颗球从起始帧姿态、零速度起跑时才会
        # 在可见范围里撞上 —— 关闭预滚是这条判据的前提，不是它的放宽。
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
        # 重锚（隐式地面）：两颗球现在还会一起落在 y=0 的平面上，于是求解顺序（球 0 的地面接触先于
        # 球 1）在两颗球的速度上留下 2.15000001e-06 的不对称（没有地面时 < 1e-6）。判的是「这一对是
        # 对称的」，所以界跟着解算器的噪声量级走：1e-5（实测 2.15e-6，4.6 倍余量），比两颗球的速率
        # 本身小 7 个数量级。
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

    def test_repeat_runs_are_bit_identical(self):
        for name, args in self.CASES.items():
            resolved = []
            for arg in args:
                resolved.append(fixture(arg) if arg.endswith(".pmx") else arg)
            with self.subTest(case=name):
                a = self.digest(name, resolved, "a")
                b = self.digest(name, resolved, "b")
                self.assertEqual(a, b, "%s: sha256 differs" % name)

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

    def test_out_of_range_values_are_clamped(self):
        data = self.data
        expected = {
            "tilt_clamped": (2.0, 1.0, "angular"),
            "clamp_linear": (1.5, 1.0, "linear"),
            "clamp_negative": (-0.5, 0.0, "linear"),
        }
        for name, (file_value, effective, axis) in expected.items():
            body = body_of(data, name)
            self.assertTrue(body["damping_clamped"], name)
            if axis == "angular":
                self.assertEqual(body["angular_damping_file"], file_value, name)
                self.assertEqual(body["angular_damping_effective"], effective, name)
                self.assertNotEqual(body["angular_damping_effective"], body["angular_damping_file"], name)
            else:
                self.assertEqual(body["linear_damping_file"], file_value, name)
                self.assertEqual(body["linear_damping_effective"], effective, name)
                self.assertNotEqual(body["linear_damping_effective"], body["linear_damping_file"], name)
        body = body_of(data, "clamp_negative")
        self.assertEqual(body["angular_damping_file"], -1.0)
        self.assertEqual(body["angular_damping_effective"], 0.0)

    def test_warnings_state_the_consequence(self):
        warnings = self.data["warnings"]
        clipped = [w for w in warnings if "out of range and Bullet 2.76 clamps it" in w]
        self.assertEqual(len(clipped), 4, warnings)
        for text in clipped:
            self.assertIn("btRigidBody.cpp:149-153", text)
            self.assertIn("Consequence:", text)
        angular = [w for w in clipped if "angular damping 2" in w][0]
        self.assertIn("tilt_clamped", angular)
        self.assertIn("clamps it to 1", angular)
        self.assertIn("forced to zero on every step", angular)
        self.assertIn("cannot keep spinning", angular)
        self.assertIn("still tips flat", angular)
        linear = [w for w in clipped if "linear damping 1.5" in w][0]
        self.assertIn("cannot fall, slide or coast", linear)
        negative = [w for w in clipped if "linear damping -0.5" in w][0]
        self.assertIn("no damping at all", negative)

    def test_linear_clamp_freezes_the_body_in_mid_air(self):
        data = self.data
        index = body_of(data, "clamp_linear")["index"]
        for frame in data["frames"]:
            self.assertLess(distance(position(frame, index), (0.9, 1.0, 0.0)), 1e-6, frame["frame"])
            self.assertLess(speed(frame, index), 1e-9, frame["frame"])
        faller = body_of(data, "clamp_negative")["index"]
        self.assertLess(position(data["frames"][-1], faller)[1], 0.21)
        self.assertGreater(position(data["frames"][-1], faller)[1], 0.19)

    def test_legal_damping_produces_no_clamp_warning(self):
        data = self.data
        self.assertFalse([w for w in data["warnings"] if "tilt_control" in w], data["warnings"])
        control = body_of(data, "tilt_control")
        self.assertFalse(control["damping_clamped"])
        self.assertEqual(control["angular_damping_effective"], control["angular_damping_file"])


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

    def test_the_warnings_name_each_clamped_body_and_state_the_consequence(self):
        warnings = self.data["warnings"]
        clipped = [w for w in warnings if "out of range and Bullet 2.76 clamps it" in w]
        self.assertEqual(2, len(clipped), warnings)
        for name in sorted(self.CLAMPED):
            hits = [w for w in clipped if "'" + name + "'" in w]
            self.assertEqual(1, len(hits), "no clamping warning that names %s explicitly: %r" % (name, clipped))
            self.assertIn("Consequence:", hits[0])
            self.assertIn("btRigidBody.cpp:149-153", hits[0])
        angular = [w for w in clipped if "'" + self.CLAMPED_ANGULAR + "'" in w][0]
        self.assertIn("angular damping 2", angular)
        self.assertIn("forced to zero on every step", angular)
        self.assertIn("cannot keep spinning", angular)
        linear = [w for w in clipped if "'" + self.CLAMPED_LINEAR + "'" in w][0]
        self.assertIn("linear damping 1.5", linear)
        self.assertIn("cannot fall, slide or coast", linear)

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

    def test_the_linear_clamp_freezes_the_body_in_mid_air(self):
        data = self.data
        index = body_of(data, self.CLAMPED_LINEAR)["index"]
        ys = [position(frame, index)[1] for frame in data["frames"]]
        self.assertLess(max(ys) - min(ys), 1e-9, "the clamped rigid body actually moved: y range %r" % (max(ys) - min(ys),))
        self.assertLess(max(speed(frame, index) for frame in data["frames"]), 1e-9)
        legal = body_of(data, self.LEGAL_HIGH)["index"]
        self.assertLess(position(data["frames"][-1], legal)[1], 0.9)
        self.all_finite(data)

    def test_the_degenerate_box_is_reported_as_zero_thickness(self):
        warnings = self.data["warnings"]
        hits = [w for w in warnings if "'" + self.PLATE + "'" in w and "zero thickness" in w]
        self.assertEqual(1, len(hits), warnings)
        self.assertIn("built as-is", hits[0])

    def test_the_extreme_values_pass_through_unchanged_and_are_named(self):
        data = self.data
        zero = body_of(data, self.ZERO_FRICTION)
        self.assertEqual(0.0, zero["friction_file"])
        self.assertEqual(0.0, zero["friction_effective"])
        self.assertEqual(0.0, zero["restitution_file"])
        self.assertEqual(0.0, zero["restitution_effective"])
        self.assertEqual(2, len(zero["extreme"]), zero["extreme"])
        for item in zero["extreme"]:
            self.assertIn("passed through unchanged", item)
        huge = body_of(data, self.HUGE_MASS)
        self.assertGreater(huge["mass"], 1e29)
        self.assertEqual(huge["friction_effective"], huge["friction_file"])
        self.assertEqual(huge["restitution_effective"], huge["restitution_file"])
        self.assertFalse(huge["damping_clamped"], huge)
        joined = "\n".join(data["extreme_values"])
        self.assertIn("friction=0", joined)
        self.assertIn("restitution=0", joined)
        self.assertIn("linear_damping=0.9999", joined)
        self.assertIn("angular_damping=0.99", joined)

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
