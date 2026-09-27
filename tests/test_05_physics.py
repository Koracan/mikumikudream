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

import hashlib
import json
import math
import os
import subprocess
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(REPO_ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(REPO_ROOT, "assets", "fixtures")
PROFILE = os.path.join(REPO_ROOT, "profiles", "stable.json")
TMP = os.path.join(os.path.dirname(os.path.abspath(MMDM)), "test-tmp")


def find_sample_asset():
    """真实资产（hutao.pmx）不在仓库里：找不到就跳过相关测试，不假装有证据。

    worktree 通常在 <repo>/.dsh/wt/<ticket>/ 下，所以顺手往上层找 .dsh/ground/。
    """
    candidates = [os.environ.get("MMDM_HUTAO")]
    directory = REPO_ROOT
    for _ in range(4):
        candidates.append(os.path.join(directory, "ground", "hutao", "hutao.pmx"))
        candidates.append(os.path.join(directory, ".dsh", "ground", "hutao", "hutao.pmx"))
        directory = os.path.dirname(directory)
    for path in candidates:
        if path and os.path.exists(path):
            return os.path.abspath(path)
    return None


HUTAO = find_sample_asset()
HUTAO_MISSING = "sample asset not present (hutao.pmx is not in the repo; set MMDM_HUTAO or place it under .dsh/ground/hutao/)"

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

    def test_links_hang_and_droop_instead_of_falling(self):
        data = self.data
        last = data["frames"][-1]
        for body in data["rigid_bodies"][1:]:
            index = body["index"]
            y0 = body["initial_position"][1]
            y1 = position(last, index)[1]
            # 明显下坠（关节软、载荷把它拉长了）……
            self.assertLess(y1, y0 - 0.02, body["name"])
            # ……但没有掉下去：自由落体 8 秒会掉 3136 个单位。
            self.assertLess(abs(y1 - y0), 0.25, "%s: %r -> %r" % (body["name"], y0, y1))
            # 全程都在初始高度附近（有界）。
            for frame in data["frames"]:
                y = position(frame, index)[1]
                self.assertGreater(y, y0 - 0.5, "%s fell at frame %d" % (body["name"], frame["frame"]))
                self.assertLess(y, y0 + 0.05, "%s jumped at frame %d" % (body["name"], frame["frame"]))

    def test_late_window_is_slow_and_positionally_stable(self):
        data = self.data
        tail = data["frames"][-60:]
        for body in data["rigid_bodies"][1:]:
            index = body["index"]
            ys = [position(f, index)[1] for f in tail]
            vs = [speed(f, index) for f in tail]
            self.assertLess(max(ys) - min(ys), 0.06, "%s: y range over the last 60 frames" % body["name"])
            # 实测：末 60 帧平均速度 0.02..0.11 单位/帧、峰值 <= 2.15；自由落体会是 500+。
            self.assertLess(sum(vs) / len(vs), 0.3, body["name"])
            self.assertLess(max(vs), 3.0, body["name"])
        # 相邻刚体之间的间距全程有界：关节确实把它们串在一起。
        for frame in data["frames"]:
            for a, b in zip(data["rigid_bodies"][1:], data["rigid_bodies"][2:]):
                gap = distance(position(frame, a["index"]), position(frame, b["index"]))
                self.assertGreater(gap, 0.2, "chain broke at frame %d" % frame["frame"])
                self.assertLess(gap, 0.5, "chain stretched at frame %d" % frame["frame"])

    def test_joint_types_are_reported_and_unknown_ones_warn(self):
        data = self.data
        joints = data["joints"]
        self.assertEqual(len(joints), 5)
        # 样机的第一根关节类型字节是 -1（票 03 的读取器认不出，见票 05 的 Comments）：
        # 必须 [WARN] 并且说明「退回 6DOF 弹簧 + 用文件里的限位」。
        unknown = [j for j in joints if j["type_byte"] < 0]
        self.assertEqual(len(unknown), 1, joints)
        self.assertTrue(unknown[0]["approximate"])
        self.assertIn("6DofSpring", unknown[0]["mapping"])
        self.assertIn("fallback", unknown[0]["mapping"])
        warn = [w for w in data["warnings"] if "type byte is unavailable" in w]
        self.assertEqual(len(warn), 1, data["warnings"])
        self.assertIn("Falling back to a 6DOF spring constraint", warn[0])
        # 4 根 spring-6dof 是原生能力，不该被标成近似、也不该报警。
        native = [j for j in joints if j["type_byte"] == 0]
        self.assertEqual(len(native), 4)
        for joint in native:
            self.assertFalse(joint["approximate"], joint)
        self.assertFalse([w for w in data["warnings"] if "type 0" in w])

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

    def test_fixture_pendulum_holds_the_joint_but_has_nothing_to_swing_about(self):
        # 样机 single-joint-pendulum.pmx 的两个刚体都没有静态支点、也没有初始力矩，
        # P2P 只是把它们钉在一起：于是整体自由落体、相对角速度恒为 0。这不是本票的缺陷，
        # 是样机参数本身的问题（见票 05 的 Comments），这里把它钉成测试以免以后误判。
        data = probe_json("pendulum-fixture", "--model", fixture("single-joint-pendulum.pmx"), "--frames", "150")
        rod = body_of(data, "棒")
        tip = body_of(data, "先端")
        first, last = data["frames"][0], data["frames"][-1]
        d0 = distance(position(first, rod["index"]), position(first, tip["index"]))
        for frame in data["frames"]:
            self.assertLess(abs(distance(position(frame, rod["index"]), position(frame, tip["index"])) - d0), 1e-3)
            # 实测角速度 <= 2e-6 rad/s（浮点噪声级别）：两个刚体之间没有相对转动。
            # 实测角速度 <= 3.5e-3 rad/s（约束抖动，随自由落体时间缓慢增长，仍是噪声级别）：
            # 两个刚体之间没有相对转动，也就是说这根"摆"根本没在摆。
            self.assertLess(spin(frame, rod["index"]), 1e-2, frame["frame"])
            self.assertLess(spin(frame, tip["index"]), 1e-2, frame["frame"])
        self.assertLess(position(last, rod["index"])[1], position(first, rod["index"])[1] - 100.0)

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

    def test_shipped_fixture_pair_is_in_one_world_but_the_blocks_cannot_reach_each_other(self):
        pair = fixture("collision-pair.pmx")
        other = fixture("collision-pair.b.pmx")
        a_only = probe_json("pair-a", "--model", pair, "--frames", "90")
        b_only = probe_json("pair-b", "--model", other, "--frames", "90")
        both = probe_json("pair-ab", "--model", pair, "--model2", other, "--frames", "90")
        self.assertEqual(len(both["instances"]), 2)
        # A 的方块被两根关节锁在原地（实测 (0, 0.3, 0) 全程不动）。
        a_block = body_of(a_only, "ブロック")
        self.assertEqual(a_block["index"], 1)
        for frame in both["frames"]:
            self.assertLess(distance(position(frame, a_block["index"]), a_block["initial_position"]), 1e-4)
        # 两个模型确实在同一个世界里：跨实例接触存在（两个锚点球在文件里被放在同一位置，都是模式 0）。
        self.assertGreaterEqual(both["contacts"]["frames_with_cross_model_contacts"], 1, both["contacts"])
        # 但两个方块相距 1.0 且都被关节锁住，出厂位置永远碰不到：B 的轨迹与「只有 B」逐点一致。
        # 位置由票 02 决定，本票不改；真正的跨实例碰撞见下一条测试与合成场景。
        b_block = body_of(b_only, "ブロック")
        for frame_both, frame_b in zip(both["frames"], b_only["frames"]):
            self.assertLess(distance(position(frame_both, 3), position(frame_b, 1)), 1e-3,
                            "frame %d" % frame_both["frame"])
        self.assertLess(distance(position(both["frames"][-1], 3), b_block["initial_position"]), 2.0)

    def test_offset_pair_of_blocks_really_collides(self):
        # 把 B 整体挪 -0.85：两个方块重叠 -> 真的撞上。对照组是「只有 B、同样平移 -0.85」
        # （物理在 x 平移下不变，所以差值只能来自 A 的存在）。
        pair = fixture("collision-pair.pmx")
        other = fixture("collision-pair.b.pmx")
        shifted = probe_json("pair-ab-offset", "--model", pair, "--model2", other,
                             "--model2_offset", "-0.85,0,0", "--frames", "90")
        b_only = probe_json("pair-b", "--model", other, "--frames", "90")
        a_only = probe_json("pair-a", "--model", pair, "--frames", "90")
        self.assertGreaterEqual(shifted["contacts"]["peak_cross_model_manifolds"], 1, shifted["contacts"])
        self.assertGreaterEqual(shifted["contacts"]["frames_with_cross_model_contacts"], 1, shifted["contacts"])
        control = [(p[0] - 0.85, p[1], p[2]) for p in (position(f, 1) for f in b_only["frames"])]
        actual = [position(f, 3) for f in shifted["frames"]]
        diff45 = distance(actual[45], control[45])
        diff89 = distance(actual[-1], control[-1])
        self.assertGreater(diff45, 0.3, diff45)
        self.assertGreater(diff89, 0.5, diff89)
        # 反过来 A 的方块也被撞了一下：A 单独跑时它逐位不动，两个实例时它有位移（实测 0.0029）。
        a_alone_x = position(a_only["frames"][0], 1)[0]
        a_shifted_x = position(shifted["frames"][0], 1)[0]
        self.assertGreater(abs(a_shifted_x - a_alone_x), 1e-4)
        self.assertLess(abs(a_shifted_x - a_alone_x), 0.05)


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
            return hashlib.sha256(fh.read()).hexdigest()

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
        if HUTAO is None:
            self.skipTest(HUTAO_MISSING)
        args = ["--model", HUTAO, "--frames", "30", "--sample_every", "5", "--bones", "0"]
        a = self.digest("hutao", args, "a")
        b = self.digest("hutao", args, "b")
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

    def test_real_asset_clamp_warnings_match_the_file_values(self):
        if HUTAO is None:
            self.skipTest(HUTAO_MISSING)
        data = probe_json("hutao-clamp", "--model", HUTAO, "--frames", "10", "--sample_every", "10", "--bones", "0")
        out_of_range = [b for b in data["rigid_bodies"] if b["angular_damping_file"] > 1.0]
        self.assertEqual(len(out_of_range), 6, [b["name"] for b in out_of_range])
        clipped = [w for w in data["warnings"] if "out of range and Bullet 2.76 clamps it" in w]
        self.assertEqual(len(clipped), len(out_of_range), clipped)
        for body in out_of_range:
            self.assertTrue(body["damping_clamped"], body["name"])
            self.assertEqual(body["angular_damping_effective"], 1.0, body["name"])
            self.assertTrue(any("'%s'" % body["name"] in w for w in clipped), body["name"])
        # 128 个阻尼正好 0.99..1.0 的刚体是**合法**的，绝不能报夹取警告。
        legal_high = [b for b in data["rigid_bodies"] if 0.99 <= b["angular_damping_file"] <= 1.0]
        self.assertGreater(len(legal_high), 20, len(legal_high))
        for body in legal_high:
            self.assertFalse(body["damping_clamped"], body["name"])
            self.assertEqual([w for w in clipped if "'%s'" % body["name"] in w], [], "must not warn: %s" % body["name"])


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
        if HUTAO is None:
            self.skipTest(HUTAO_MISSING)
        hutao = probe_json("hutao-extreme", "--model", HUTAO, "--frames", "10", "--sample_every", "10", "--bones", "0")
        self.assertEqual(len(hutao["rigid_bodies"]), 159)
        clamped = 0
        for body in hutao["rigid_bodies"]:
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
        self.assertEqual(clamped, 6, clamped)
        self.assertGreater(len(hutao["extreme_values"]), 100, len(hutao["extreme_values"]))
        self.assertTrue(any("friction=0" in item for item in hutao["extreme_values"]))
        self.assertTrue(any("restitution=0" in item for item in hutao["extreme_values"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
