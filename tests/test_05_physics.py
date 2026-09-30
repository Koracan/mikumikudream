# -*- coding: utf-8 -*-
"""票 05（物理：刚体 / 关节 / 定步长推进）的验收测试。

只通过 mmdm.exe 的子进程调用，不 import 项目里的任何东西；断言的是**物理性质**（挂得住、落得下、
摆得起来、互相撞得到、可复现），不是快照。每个阈值都来自实测，注释里写了实测值。

数据来源两类：

* assets/fixtures/*.pmx —— 票 02 生成的样机（三种刚体模式、链式悬挂、单关节摆、碰撞对、夹取、极值）。
* physics_probe --synthetic <scene> —— 本票自带的**合成**自检场景（不是 plan §5 的公开算子名）。

为什么需要合成场景：票 02 的 chain-hang 与 single-joint-pendulum 两份样机的关节参数本身是病态的
（弹簧刚度给在 X 上而载荷在 Y 上；单关节摆没有静态支点也没有初始力矩），照它们的数字没法验证
「关节会衰减/会摆动」。合成场景负责给出**有解析对照**的病例（自由落体速度 = 98*t、单摆周期、
单摆振幅衰减），样机负责「真实 PMX 读进来的东西真的能跑」。
"""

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

import hashing  # noqa: E402 —— 唯一的 sha256 实现（只算字节；见 ADR-0016）

import ground_truth as gt  # noqa: E402  —— 真值现场定位的**唯一**实现（tests/ground_truth.py）
import fixture_bytes as fb  # noqa: E402  —— 票 55 的独立字节读出器（改副本上的一个 float 用）

# ★ 票 51 ★ 「真实资产」= **完整人物模型**（.dsh/tda/miku.pmx），走 tests/ground_truth.py 的
# require_miku()：**任何情形下缺都 ⇒ 红**（第三类资产，没有 skip 这条路），定位只有那一份实现。
# 原来这里要的是第三方模型 那份第三方模型见证（ADR-（数字按政策移除） 不进仓库）⇒ 依赖整条清掉。
# 判据按新资产重新标定，数字都是**实测**（见下面每条用例的注释）。

# 重力沿用 MMD 约定（core/scene.h）：1 单位 = 8cm，所以是 -98 单位/s^2 而不是 -9.8。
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
    """跑 physics_probe 并返回解析好的 JSON（同一组参数只跑一次）。"""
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
    """验收：3 种刚体模式的语义区分正确（模式 0 跟随骨骼 / 1 物理+回写 / 2 物理但位置仍归动画）。"""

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
            # 初始朝向是绕 X 30 度（0.2588, 0, 0, 0.9659）：模式 0 连朝向都不该被物理改。
            q = quaternion(frame, index)
            self.assertLess(distance(q, body["initial_rotation"]), 1e-6, frame["frame"])
        # 它的骨骼也原地不动（模式 0 不写回）。
        bone = body["bone"]
        for frame in self.data["frames"]:
            self.assertLess(distance(bone_pose(frame, bone)[0:3], initial), 1e-6)

    def test_mode1_falls_and_writes_the_pose_back_to_the_bone(self):
        body = body_of(self.data, "mode1_box")
        index, bone = body["index"], body["bone"]
        self.assertEqual(body["mode"], "physics")
        last = self.data["frames"][-1]
        # 落在半高处（0.2 = 半个边长），而且真的动了。
        self.assertLess(abs(position(last, index)[1] - 0.2), 0.02, position(last, index))
        self.assertLess(position(last, index)[1], body["initial_position"][1] - 0.5)
        # 物理姿态回写到形变骨架：位置逐位跟随刚体。
        self.assertLess(distance(bone_pose(last, bone)[0:3], position(last, index)), 1e-5)
        # 骨骼朝向 = 物理朝向 * 初始偏移的逆（初始绕 X 倾斜 30 度、落地后基本是单位四元数，
        # 所以骨骼四元数的 x 分量应当是 -sin(15deg) = -0.2588）。
        self.assertLess(abs(bone_pose(last, bone)[3] + 0.2588), 0.05, bone_pose(last, bone))
        self.assertTrue(bone_pose(last, bone)[7], "the bone should be flagged as physics driven")

    def test_mode2_keeps_the_animated_position_but_takes_the_rotation(self):
        body = body_of(self.data, "mode2_box")
        index, bone = body["index"], body["bone"]
        self.assertEqual(body["mode"], "physics-and-bone")
        last = self.data["frames"][-1]
        # 刚体本身照常落到半高处（和模式 1 对称）。
        self.assertLess(abs(position(last, index)[1] - 0.2), 0.02, position(last, index))
        # 但骨骼位置仍然停在动画给的初始位置：这一条就是模式 2 与模式 1 的区别。
        # （如果回写照模式 1 那样写位置，这里会差 0.8 个单位，测试立刻失败。）
        self.assertLess(distance(bone_pose(last, bone)[0:3], body["initial_position"]), 1e-4, bone_pose(last, bone))
        # 朝向照旧取物理的。
        self.assertLess(abs(bone_pose(last, bone)[3] + 0.2588), 0.05, bone_pose(last, bone))


class ChainHangTest(PhysicsCase):
    """验收：链式悬挂的关节撑得住、不会掉/炸。

    样机参数是病态的（见下方注释），所以这里断言的是「有界 + 明显下坠 + 晚段位置稳定」，
    「振幅衰减到 0」交给合成单摆与落体两条测试。
    """

    @classmethod
    def setUpClass(cls):
        cls.data = probe_json("chain-hang", "--model", fixture("chain-hang.pmx"), "--frames", "240")

    def test_links_droop_monotonically_down_the_chain(self):
        # 票 02 返工 ④（弹簧刚度从 X 轴挪到受载的 Y 轴、平移限位 ±0.05、质量 0.1）之后，
        # 下垂逐节变深：实测 0.030 / 0.036 / 0.116 / 0.203 / 0.253。
        # 旧断言 |y1-y0| < 0.25 卡在 0.25337 上 —— 那个上界来自旧样机的粘滑极限环，不是设计意图，
        # 所以换成形状断言：单调变深 + 有界 + 全程不塌落。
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
        # 全程有界：末节最低处比初始低 0.286（实测），这里留余量；自由落体 8 秒会掉 3136 个单位。
        for body in data["rigid_bodies"][1:]:
            index = body["index"]
            y0 = body["initial_position"][1]
            for frame in data["frames"]:
                y = position(frame, index)[1]
                self.assertGreater(y, y0 - 0.35, "%s fell at frame %d" % (body["name"], frame["frame"]))
                self.assertLess(y, y0 + 0.05, "%s jumped at frame %d" % (body["name"], frame["frame"]))

    def test_late_window_positions_are_frozen(self):
        # 票 02 返工 ④ 修好 chain-hang 之后，末 60 帧的位置范围是 **0.000000**（旧样机是 0.0366 的粘滑极限环）。
        # 判据只能用位置：Bullet 2.76 的 6DOF 弹簧把弹簧实现成「目标速度 = (fps/迭代数)·刚度·位移」的电机，
        # 静止时报告出来的速度读数并不为 0（合成的 chain-clean 也一样，实测 0.10..0.56）。
        # 所以速度读数只打印出来当参考，不进断言。
        data = self.data
        tail = data["frames"][-60:]
        for body in data["rigid_bodies"][1:]:
            index = body["index"]
            ys = [position(f, index)[1] for f in tail]
            vs = [speed(f, index) for f in tail]
            self.assertLess(max(ys) - min(ys), 1e-6,
                            "%s: late y range %r (speed reading %r is a reference, not a criterion)"
                            % (body["name"], max(ys) - min(ys), max(vs)))
            # 参考量：读数仍然远小于自由落体（实测 0.15..0.52 单位/帧，自由落体同期 500+）。
            self.assertLess(max(vs), 5.0, body["name"])
        # 相邻刚体之间的间距全程有界：关节确实把它们串在一起（实测 0.21..0.30）。
        for frame in data["frames"]:
            for a, b in zip(data["rigid_bodies"][1:], data["rigid_bodies"][2:]):
                gap = distance(position(frame, a["index"]), position(frame, b["index"]))
                self.assertGreater(gap, 0.15, "chain broke at frame %d" % frame["frame"])
                self.assertLess(gap, 0.45, "chain stretched at frame %d" % frame["frame"])

    def test_joint_types_are_all_in_range_with_no_fallback_warning(self):
        # 票 02 返工 ③ 之后：样机的关节类型字节全部落在 PMX 规范的 0..5 里
        # （旧样机的 ヒンジ 是 6，nanoem 会归一成 −1），所以「类型字节不可用 → 退回 6DOF 弹簧」
        # 这条警告**不该再出现**。1..5 仍然是 approximate（本票只做到按类型给对应约束 + 明确警告）。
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
        # 5 号字节（规范里的 hinge）只该产生「映射是近似的」那一条警告。
        hinge_warnings = [w for w in data["warnings"] if "'ヒンジ'" in w]
        self.assertEqual(len(hinge_warnings), 1, data["warnings"])
        self.assertIn("PMX type 5 (hinge)", hinge_warnings[0])

    def test_synthetic_chain_with_well_posed_springs_hangs(self):
        # 同一份拓扑、但弹簧刚度给在**受载的 Y 轴**上（20000）而不是 X 上：这才是「关节撑得住」的病例。
        data = synthetic("chain-clean", 90, tag="chain-clean")
        body = body_of(data, "link4")
        index = body["index"]
        last = data["frames"][-1]
        self.assertLess(position(last, index)[1], body["initial_position"][1] - 0.05)
        self.assertGreater(position(last, index)[1], body["initial_position"][1] - 0.3)
        for frame in data["frames"]:
            self.assertGreater(position(frame, index)[1], body["initial_position"][1] - 0.45, frame["frame"])


class FallingBodyTest(PhysicsCase):
    """验收：单刚体自由落体停在地面（半高）、姿态写回骨骼；重力是 MMD 单位的 98。"""

    @classmethod
    def setUpClass(cls):
        cls.data = probe_json("drop", "--model", fixture("single-body-drop.pmx"), "--frames", "90")

    def test_sphere_rests_exactly_at_half_height(self):
        data = self.data
        sphere = body_of(data, "落下物")
        index = sphere["index"]
        last = data["frames"][-1]
        self.assertLess(abs(position(last, index)[1] - 0.2), 1e-3, position(last, index))
        self.assertLess(speed(last, index), 1e-4, speed(last, index))
        # 末 30 帧真的停下来（位置不再动、速度接近 0）。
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
        # 模式 0 的地面：刚体与骨骼都在原地。
        self.assertLess(distance(position(last, ground["index"]), ground["initial_position"]), 1e-6)
        self.assertLess(distance(bone_pose(last, ground["bone"])[0:3], (0.0, 0.0, 0.0)), 1e-6)

    def test_free_fall_matches_mmd_gravity(self):
        # 没有地面的合成场景 = 自由落体对照：v(t) = 98 * t，2 秒后约 196（实测 192.06，半隐式积分 + 阻尼）。
        data = synthetic("collision-demo", 60, "--instances", "1", tag="free-fall")
        index = body_of(data, "ball")["index"]
        first = data["frames"][0]
        last = data["frames"][-1]
        t = (last["frame"] - first["frame"]) / FRAME_RATE
        measured = speed(last, index)
        self.assertGreater(measured, 0.93 * GRAVITY * t, measured)
        self.assertLess(measured, GRAVITY * t, measured)
        # 水平方向完全不动（没有初速度、没有碰撞）。
        for frame in data["frames"]:
            self.assertLess(abs(position(frame, index)[0]), 1e-9)
        self.assertEqual(data["contacts"]["frames_with_cross_model_contacts"], 0)


class PendulumTest(PhysicsCase):
    """验收：单关节摆会摆、且振幅衰减（不爆炸）。"""

    def test_fixture_pendulum_swings_around_its_static_pivot(self):
        # 票 02 返工 ④ 之后：支点 是模式 0 的静态球刚体，一个 P2P 把 棒 挂在它上面（先端 只有骨、没有刚体）。
        # 实测（150 帧）：23 次变向、同侧极值间隔 6~7 帧（解析半周期 6.35 帧）、
        # 摆长（棒到支点）0.426540~0.443154（解析 0.424264）、振幅 0.2808 → 0.1884 衰减。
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
            # 支点不动（模式 0 且没有动作）：整根摆是绕它转的。
            self.assertLess(distance(position(frame, pivot["index"]), pivot0), 1e-6, frame["frame"])
        xs, ys, lengths = [], [], []
        for frame in data["frames"]:
            point = position(frame, rod["index"])
            xs.append(point[0])
            ys.append(point[1])
            lengths.append(distance(point, pivot0))
        # 摆长有界：P2P 在最快处最多拉长 4.4%（实测 0.443154 = 1.044 × 解析 0.424264）。
        self.assertGreater(min(lengths), 0.42, min(lengths))
        self.assertLess(max(lengths), 0.45, max(lengths))
        # 真的在摆：横穿支点正下方的次数 / 半周期（解析 60/(2*π/0.455s) ≈ 6.35 帧）。
        reversals = [i for i, (a, b) in enumerate(zip(xs, xs[1:])) if a * b < 0]
        self.assertGreaterEqual(len(reversals), 15, len(reversals))
        self.assertLessEqual(len(reversals), 30, len(reversals))
        intervals = [b - a for a, b in zip(reversals, reversals[1:])]
        mean_interval = sum(intervals) / len(intervals)
        self.assertGreater(mean_interval, 5.0, intervals)
        self.assertLess(mean_interval, 8.0, intervals)
        # 绕支点摆而不是整体自由落体：全程待在支点下方 0.42 左右的球面上（实测 y 0.5589..0.6666）。
        self.assertLess(max(ys), pivot0[1], max(ys))
        self.assertGreater(min(ys), pivot0[1] - 0.5, min(ys))
        # 振幅衰减（实测 0.2808 → 0.1884）。
        first_peak = max(abs(x) for x in xs[:20])
        last_peak = max(abs(x) for x in xs[-20:])
        self.assertLess(last_peak, first_peak * 0.8, (first_peak, last_peak))
        self.all_finite(data)

    def test_synthetic_pendulum_swings_and_decays(self):
        data = synthetic("pendulum-static", 180, tag="pendulum")
        bob = body_of(data, "bob")
        index = bob["index"]
        pivot = position(data["frames"][0], body_of(data, "pivot")["index"])
        distances = [distance(position(f, index), pivot) for f in data["frames"]]
        # 支点距离有界：开始时摆得快，约束会短暂被拉长（实测最多 0.5666），后半段回到 0.500..0.505。
        self.assertLess(max(distances), 0.58, max(distances))
        self.assertGreater(min(distances), 0.49, min(distances))
        late = distances[60:]
        self.assertLess(max(abs(d - 0.5) for d in late), 0.01, max(late))
        # 真的摆起来了：越过最低点（x 变号）多次，角速度峰值不小。
        xs = [position(f, index)[0] for f in data["frames"]]
        crossings = sum(1 for a, b in zip(xs, xs[1:]) if a * b < 0 and abs(a) > 1e-6)
        self.assertGreaterEqual(crossings, 4, xs[:20])
        self.assertGreater(max(spin(f, index) for f in data["frames"]), 5.0)
        # 极值（|x| 的局部极大）：实测极值 |x| = 0.4711 -> 0.3756 -> 0.2965 -> 0.2290 -> 0.1893，逐次衰减。
        frames_x = [(f["frame"], x) for f, x in zip(data["frames"], xs)]
        apexes = []
        for (_, a), (frame_b, b), (_, c) in zip(frames_x[:-2], frames_x[1:-1], frames_x[2:]):
            if abs(b) >= abs(a) and abs(b) >= abs(c) and abs(b) > 0.03:
                apexes.append((frame_b, abs(b)))
        self.assertGreaterEqual(len(apexes), 4, apexes)
        # 前 6 个极值严格变小（实测比值 0.80/0.79/0.77/0.83/0.87/0.90），整体必须衰减到一半以下。
        for (_, a), (_, b) in zip(apexes[:6], apexes[1:7]):
            self.assertLess(b, a, apexes)
        self.assertLess(apexes[5][1], apexes[0][1] * 0.5, apexes[:6])
        # 周期与解析值同量级：物理摆 T = 2*pi*sqrt(I/(m*g*d)) = 2*pi*sqrt(0.2567/49) = 0.455s
        # -> 13.7 帧；实测同侧极值间隔 15 帧。
        same_side = [frame for index, (frame, _) in enumerate(apexes) if index % 2 == 0]
        periods = [b - a for a, b in zip(same_side, same_side[1:])]
        self.assertTrue(periods, apexes)
        for period in periods:
            self.assertGreater(period, 11.0, periods)
            self.assertLess(period, 20.0, periods)
        self.all_finite(data)


class CollisionAcrossInstancesTest(PhysicsCase):
    """验收：多个实例装进同一个世界后真的会互相影响。"""

    def test_two_instances_push_each_other_apart(self):
        two = synthetic("collision-demo", 60, tag="collide-two")
        one = synthetic("collision-demo", 60, "--instances", "1", tag="collide-one")
        self.assertEqual(len(two["instances"]), 2)
        self.assertEqual(len(one["instances"]), 1)
        self.assertEqual(len(two["frames"][-1]["bodies"]), 2)
        self.assertEqual(len(one["frames"][-1]["bodies"]), 1)
        # 对照（只有一半模型）：球沿 x 一动不动。
        for frame in one["frames"]:
            self.assertLess(abs(position(frame, 0)[0]), 1e-9)
        # 两个实例：两个球都从初始位置被推开 1.7 个单位以上（实测 -1.764 / +2.014，初始 0 / 0.25）。
        last = two["frames"][-1]
        self.assertLess(position(last, 0)[0], -0.5, position(last, 0))
        self.assertGreater(position(last, 1)[0], 0.75, position(last, 1))
        # 而且确实发生了跨实例接触（不是靠别的机制分开的）。
        self.assertGreaterEqual(two["contacts"]["peak_cross_model_manifolds"], 1, two["contacts"])
        self.assertGreaterEqual(two["contacts"]["frames_with_cross_model_contacts"], 3, two["contacts"])
        self.assertEqual(one["contacts"]["frames_with_cross_model_contacts"], 0)
        # 竖直方向仍然是同一个自由落体，说明它们只是被水平推开了。
        self.assertLess(abs(speed(last, 0) - speed(last, 1)), 1e-6)

    def test_pair_blocks_collide_at_the_factory_position(self):
        # 票 02 返工 ④ 把 collision-pair 的两个方块从「相距 1.0、各自锁死」改成「出厂就重叠 0.10」，
        # 所以这里直接验成品行为：**出厂即碰撞**，而且是双向的（两个实例都被对方推开）。
        # 旧测试断言的恰是返工要修掉的缺陷（"碰不到"），已经删掉换成这两条。
        pair = fixture("collision-pair.pmx")
        other = fixture("collision-pair.b.pmx")
        a_only = probe_json("pair-a", "--model", pair, "--frames", "90")
        b_only = probe_json("pair-b", "--model", other, "--frames", "90")
        both = probe_json("pair-ab", "--model", pair, "--model2", other, "--frames", "90")
        self.assertEqual(len(both["instances"]), 2)
        # 出厂位置就接触：跨实例流形从第 0 帧起就有，全程不断（实测 peak 2 manifolds / 90 帧）。
        self.assertGreaterEqual(both["contacts"]["peak_cross_model_manifolds"], 2, both["contacts"])
        self.assertGreaterEqual(both["contacts"]["frames_with_cross_model_contacts"], 60, both["contacts"])
        # 两个方块都被对方推开。A 的方块被两根关节锁着，单独跑时逐位不动；合在一起时被推出 0.04 以上。
        a_block = body_of(a_only, "ブロック")
        self.assertEqual(a_block["index"], 1)
        self.assertLess(distance(position(a_only["frames"][-1], a_block["index"]), a_block["initial_position"]), 1e-6)
        a_shift = max(distance(position(f, a_block["index"]), a_block["initial_position"]) for f in both["frames"])
        self.assertGreater(a_shift, 0.02, a_shift)
        self.assertLess(a_shift, 0.2, a_shift)
        # B 的方块（第二个实例：#2 是它的锚点、#3 是它的方块）轨迹相对「只有 B」也有明显偏移。
        b_block = body_of(b_only, "ブロック")
        self.assertEqual(b_block["index"], 1)
        b_shift = max(distance(position(f_both, 2 + b_block["index"]), position(f_solo, b_block["index"]))
                      for f_both, f_solo in zip(both["frames"], b_only["frames"]))
        self.assertGreater(b_shift, 0.02, b_shift)

    def test_separating_the_pair_removes_the_interaction(self):
        # 反向对照：把 B 整体平移 +0.85（两块不再重叠）之后，跨实例接触必须消失，
        # 而且两个方块各自的轨迹与「单独跑」逐位一致 —— 说明上面那条影响确实来自碰撞，
        # 不是两个实例同处一个世界时别的东西造成的。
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
            # A 的方块回到「单独跑」的姿态（逐位相同）。
            self.assertLess(distance(position(f_away, a_block["index"]), position(f_a, a_block["index"])), 1e-6,
                            "frame %d" % f_away["frame"])
            # B 的方块 == 「只有 B」整体平移 +0.85。
            shifted = (position(f_b, b_block["index"])[0] + 0.85, position(f_b, b_block["index"])[1],
                       position(f_b, b_block["index"])[2])
            self.assertLess(distance(position(f_away, 2 + b_block["index"]), shifted), 1e-6,
                            "frame %d" % f_away["frame"])


class DeterminismTest(PhysicsCase):
    """验收：同一输入跑两次逐位相同（sha256）。"""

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
        # 规模：完整人物模型 90 根刚体 / 69 个关节 / 30 帧（原来读的是被移除的那一份模型）。
        # 性质一个字没改：两次跑逐位相同。
        model = gt.require_miku()
        args = ["--model", model, "--frames", "30", "--sample_every", "5", "--bones", "0"]
        a = self.digest("model-repeat", args, "a")
        b = self.digest("model-repeat", args, "b")
        self.assertEqual(a, b)


class ClampWarningTest(PhysicsCase):
    """验收：越界的阻尼值被夹取（clamp）**并**给出说明后果的 [WARN]。

    反向自证：断言 effective != file。如果实现不夹取（把 2.0 / 1.5 / -0.5 原样交给 Bullet），
    effective 会等于 file，下面每一条都会失败。
    """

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
        # -1.0 的角阻尼同样夹到 0。
        body = body_of(data, "clamp_negative")
        self.assertEqual(body["angular_damping_file"], -1.0)
        self.assertEqual(body["angular_damping_effective"], 0.0)

    def test_warnings_state_the_consequence(self):
        warnings = self.data["warnings"]
        # clamp_negative 同时越界两根轴（线 -0.5、角 -1.0），所以是 4 条。
        clipped = [w for w in warnings if "out of range and Bullet 2.76 clamps it" in w]
        self.assertEqual(len(clipped), 4, warnings)
        for text in clipped:
            self.assertIn("btRigidBody.cpp:149-153", text)
            self.assertIn("Consequence:", text)
        angular = [w for w in clipped if "angular damping 2" in w][0]
        self.assertIn("tilt_clamped", angular)
        self.assertIn("clamps it to 1", angular)
        # 后果必须具体：每步清零 + 不能自转；并且必须把「接触冲量仍能在一步内转动物体」这个
        # 实测限制写进去（不能夸大成「永远无法旋转」）。
        self.assertIn("forced to zero on every step", angular)
        self.assertIn("cannot keep spinning", angular)
        self.assertIn("still tips flat", angular)
        linear = [w for w in clipped if "linear damping 1.5" in w][0]
        self.assertIn("cannot fall, slide or coast", linear)
        negative = [w for w in clipped if "linear damping -0.5" in w][0]
        self.assertIn("no damping at all", negative)

    def test_linear_clamp_freezes_the_body_in_mid_air(self):
        # 「无阻尼可乘」的直接物理后果：线速度每步清零，于是它悬在空中不动。
        data = self.data
        index = body_of(data, "clamp_linear")["index"]
        for frame in data["frames"]:
            self.assertLess(distance(position(frame, index), (0.9, 1.0, 0.0)), 1e-6, frame["frame"])
            self.assertLess(speed(frame, index), 1e-9, frame["frame"])
        # 同一场景里「负阻尼 -> 夹到 0」的球照常落地：说明上面那条不是因为场景本身没重力。
        faller = body_of(data, "clamp_negative")["index"]
        self.assertLess(position(data["frames"][-1], faller)[1], 0.21)
        self.assertGreater(position(data["frames"][-1], faller)[1], 0.19)

    def test_legal_damping_produces_no_clamp_warning(self):
        # 反向对照：同一个代码路径、同样的场景，只要值合法就不该有夹取警告。
        data = self.data
        self.assertFalse([w for w in data["warnings"] if "tilt_control" in w], data["warnings"])
        control = body_of(data, "tilt_control")
        self.assertFalse(control["damping_clamped"])
        self.assertEqual(control["angular_damping_effective"], control["angular_damping_file"])

    # ★ 票 51：`test_real_asset_clamp_warnings_match_the_file_values` **删除**。
    # 它判的是「**真实资产**里越界（>1.0）的阻尼被夹到 1.0、且**逐根被点名**、合法的高阻尼（0.99..1.0）
    # 不被误报」（原来在第三方模型上实测 6 根越界 / 128 根合法高档）。
    # ★ 今天谁判：夹取机制与「逐根点名 + 反向对照」由本类那几个**合成场景**用例断言，判据没放宽
    #   （test_out_of_range_values_are_clamped / test_warnings_state_the_consequence /
    #    test_legal_damping_produces_no_clamp_warning，走 synthetic("clamp", ...)）；
    # 而"真实资产上恰好有多少根越界"这一档**没有了** —— 完整人物模型实测 **0** 根越界阻尼
    # （合法高档 10 根），那份第三方模型的取值分布不可再生。★


class ExtremeValueTest(PhysicsCase):
    """验收：合法但极端的值原样透传（不静默改），并在报告里点名 + 说后果。"""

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
        self.assertIn("0.8577", joined)   # pow(1-0.9999, 1/60)
        self.assertIn("0.9261", joined)   # pow(1-0.99, 1/60)
        for item in data["extreme_values"]:
            self.assertIn("passed through unchanged", item)
        # 质量 0 的动态刚体：不能悄悄变成静态，要说清楚后果。
        self.assertTrue(any("mass" in w and "immovable" in w for w in data["warnings"]), data["warnings"])

    def test_fixture_and_real_asset_values_are_never_rewritten(self):
        data = probe_json("drop-extreme", "--model", fixture("single-body-drop.pmx"), "--frames", "10")
        ground = body_of(data, "地面")
        self.assertIn(ground["restitution_effective"], (0.0,))
        self.assertTrue(any("restitution=0" in item and "地面" in item for item in data["extreme_values"]),
                        data["extreme_values"][:5])
        real = probe_json("model-extreme", "--model", gt.require_miku(), "--frames", "10",
                          "--sample_every", "10", "--bones", "0")
        # 完整人物模型实测 90 根刚体。
        # （被移除的那份第三方模型的刚体数按政策移除：历史触发点；数字不可再生、不再作为判据。）
        self.assertEqual(len(real["rigid_bodies"]), 90)
        clamped = 0
        for body in real["rigid_bodies"]:
            # 摩擦/弹性永不改写（本票没有夹取它们的取值域）。
            self.assertEqual(body["friction_effective"], body["friction_file"], body["name"])
            self.assertEqual(body["restitution_effective"], body["restitution_file"], body["name"])
            if body["damping_clamped"]:
                # 越界的阻尼是**明确例外**：夹到 [0,1] 并 [WARN]（见 ClampWarningTest）。
                self.assertEqual(body["angular_damping_effective"], min(1.0, body["angular_damping_file"]), body["name"])
                clamped += 1
                continue
            self.assertEqual(body["linear_damping_effective"], body["linear_damping_file"], body["name"])
            self.assertEqual(body["angular_damping_effective"], body["angular_damping_file"], body["name"])
        # 这份模型实测**没有**越界阻尼（0 根）—— clamp 的例外路径由上面那个合成场景用例覆盖；
        # 这里照样逐根断言「摩擦/弹性/阻尼永不改写」（下界 100 是模型规模，实测 151 条）
        self.assertEqual(clamped, 0, clamped)
        self.assertGreater(len(real["extreme_values"]), 100, len(real["extreme_values"]))
        self.assertTrue(any("friction=0" in item for item in real["extreme_values"]))
        self.assertTrue(any("restitution=0" in item for item in real["extreme_values"]))



# ★ 票 55 ★ 库内的「退化形状 + 夹取」样机 ------------------------------------------------------------
#
# 为什么需要这一族（票 51 的后果）：原来「越界阻尼被夹取、**逐根点名**、合法高档不误报」这一档的载体是
# 第三方模型（ADR-0005 不进仓库）⇒ 随整条依赖一起清掉了；完整人物模型上实测 **0 根**越界阻尼
# （见 ExtremeValueTest）。现在把这一档重新立在**库内字节**上：degenerate-clamp.pmx 自己带两根越界
# （角阻尼 2.0 / 线阻尼 1.5）与一根合法高档（0.9999 / 0.99，反向对照）。
#
# 判据的分工（一处只判一件事）：
#   * 这份 PMX 的**结构**（哪个刚体的哪个字段是多少）由 tests/test_55_fixture_shape.py 从字节独立钉住；
#   * 这里是**引擎行为**：真的夹取了、逐根点名、合法高档不误报、夹取的行为后果真的发生了。
DEGENERATE_MODEL = os.path.join(FIXTURES, "degenerate-clamp.pmx")


class DegenerateClampFixtureTest(PhysicsCase):
    """验收：库内的退化/夹取样机上真的夹取（逐根点名 + 合法高档不误报 + 行为后果）。"""

    #: 这份样机上**恰好**该被夹取的两根（名字由 test_55_fixture_shape 从字节钉住）。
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
        """**判据本体**（反证直接喂一份被改过的副本进来验它有没有牙）。"""
        self.assertEqual(self.CLAMPED, self.clamped_names(data),
                         "被夹取的刚体不是**恰好**这两根：多一根 = 误报，少一根 = 没判到")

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
            self.assertEqual(1, len(hits), "没有**点名**%s 的夹取告警：%r" % (name, clipped))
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
        """反向对照：同一个代码路径、同一份场景，值只要在 [0,1] 里就**不许**报夹取。"""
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
        """夹取**真的发生了**的行为后果：线阻尼夹到 1.0 ⇒ 每步线速度清零 ⇒ 它悬在空中一点不掉。"""
        data = self.data
        index = body_of(data, self.CLAMPED_LINEAR)["index"]
        ys = [position(frame, index)[1] for frame in data["frames"]]
        self.assertLess(max(ys) - min(ys), 1e-9, "被夹的刚体居然动了：y 范围 %r" % (max(ys) - min(ys),))
        self.assertLess(max(speed(frame, index) for frame in data["frames"]), 1e-9)
        # 对照：同一份场景里「合法高档」那根照常下落 ⇒ 上面那条不是因为场景本身没重力。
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
        """★ 反证 ★：把 角減衰 的角阻尼从 2.0 改回**合法**的 1.0（副本上一个 float）⇒ 判据必须红。

        这条同时证明上面那条判据不是「总会绿」：它比的是**恰好这两根**，少一根就红。
        仓库字节一个都不动（副本在临时目录里，用完就删）。
        """
        with open(DEGENERATE_MODEL, "rb") as handle:
            original = handle.read()
        with tempfile.TemporaryDirectory() as tmp:
            mutated_bytes = fb.patched_body_floats(
                original, [(self.CLAMPED_ANGULAR, "rotation_damping", 1.0)])
            self.assertNotEqual(mutated_bytes, original, "副本没被改动 —— 这条反证什么都没测")
            mutated = os.path.join(tmp, "degenerate-clamp-legal.pmx")
            with open(mutated, "wb") as handle:
                handle.write(mutated_bytes)
            data = probe_json("degenerate-clamp-legal", "--model", mutated, "--frames", "60")
            observed = self.clamped_names(data)
            print("[t05] 反证（角減衰 的角阻尼 2.0 -> 1.0）后的夹取集合 = %r（原样是 %r）"
                  % (sorted(observed), sorted(self.CLAMPED)))
            self.assertEqual({self.CLAMPED_LINEAR}, observed, "改回合法后居然还夹着别的刚体")
            with self.assertRaises(AssertionError):
                self.assert_clamped_exactly_these_two(data)


if __name__ == "__main__":
    unittest.main(verbosity=2)
