# -*- coding: utf-8 -*-
"""票 05（每实例变换）的验收测试 —— CLI 缝（plan §7：测试缝只有 CLI，断言只看算子输出与退出码）。

被测事实（票面 + tech lead 的设计约束）：
  * 模型实例拥有真正的变换：**平移 + 旋转四元数**，语义写死为 p_scene = R * p_model + T（先旋转、再平移）；
  * 同一个 PMX 的两个实例各自变换、**互不影响**：刚体初值、蒙皮结果、dump 的世界矩阵都经过它；
  * 非均匀缩放**当场被拒**（rc≠0 + 一行点名缩放的信息），不许静默取平均 / 取 x；
  * 旧路径 translate_instance()（把偏移加进 Bone::origin / RigidBody::origin / Joint::origin）删掉之后，
    静置数据跑完仍**逐位等于文件里的值**；
  * 物理世界里两个实例的刚体在**不同位置**互相碰撞（collision-pair 样机的结论，只是搬到实例变换上）。

每个守护检查都配一条**会失败的路径**（plan §11 的教训：验证工具本身也会骗人）：
  * 缩放拒绝：同一条命令去掉 s= 必须 rc=0（正对照）；
  * 「改一个不影响另一个」：同一对比较里，被改的那个实例自己的轨迹必须**不相等**（证明比较器不是空的）；
  * 静置只读：--corrupt_rest 1 必须把那条检查打红，否则它是空转的；
  * 每实例碰撞：把两个实例分开（1:t=0.85,0,0）之后跨实例接触必须归零，且 A 的轨迹逐位回到「单独跑」。

数字全部来自本机实测（写在注释里）：实例变换是纯平移时，本项目的新路径与旧的 translate_instance()
路径**逐位相同**（见报告里的 baseline 对比），所以下面这些阈值与既有票 05 的数字是同一套。
"""
import json
import math
import os
import subprocess
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(REPO_ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(REPO_ROOT, "assets", "fixtures")
TMP = os.path.join(os.path.dirname(os.path.abspath(MMDM)), "test-tmp")

CHAIN = os.path.join(FIXTURES, "chain-hang.pmx")
CHAIN_VMD = os.path.join(FIXTURES, "chain-hang.vmd")
# append-chain：5 根骨、**0 刚体**（付与/付与親链），所以「实例变换作用在世界矩阵上」这条关系
# 不被物理耦合干扰 —— 逐帧都能用解析期望值断言（链式下垂那类模型转了 90° 之后重力方向相对变了，
# 物理轨迹本来就不再是两个实例的旋转副本，那不是实例变换的错）。
APPEND = os.path.join(FIXTURES, "append-chain.pmx")
APPEND_VMD = os.path.join(FIXTURES, "append-chain.vmd")
DROP = os.path.join(FIXTURES, "single-body-drop.pmx")
PAIR = os.path.join(FIXTURES, "collision-pair.pmx")
PAIR_B = os.path.join(FIXTURES, "collision-pair.b.pmx")

FRAMES = 30
# 绕 +Y 转 +90°的四元数（x,y,z,w）。本仓库的约定（src/core/instance_transform.cpp 的 basis 公式）是
# 「列向量 v' = R v」，于是 R = [[0,0,1],[0,1,0],[-1,0,0]]：+X 轴被送到 -Z，+Z 轴被送到 +X。
# 这条期望值在下面多处出现，就是用它把「先旋转再平移」这个语义钉住。
QUAT_Y90 = (0.0, 0.7071067811865476, 0.0, 0.7071067811865476)
ROT_Y90 = ((0.0, 0.0, 1.0), (0.0, 1.0, 0.0), (-1.0, 0.0, 0.0))


def run_mmdm(*args, **kwargs):
    os.makedirs(TMP, exist_ok=True)
    return subprocess.run([MMDM, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=TMP,
                          encoding="utf-8", errors="replace", timeout=kwargs.pop("timeout", 900))


def physics_probe(tag, *args):
    """跑 physics_probe，返回 (proc, json)。rc 由调用方断言（有些用例故意要红）。"""
    out = os.path.join(TMP, "t05it-%s.json" % tag)
    if os.path.exists(out):
        os.remove(out)
    proc = run_mmdm("physics_probe", *args, "--output", out)
    data = None
    if os.path.exists(out):
        with open(out, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def eval_probe(tag, *args):
    """跑 eval_probe（可带 --dump_frames），返回 (proc, json, dump 行列表)。"""
    out = os.path.join(TMP, "t05it-%s.json" % tag)
    dump = os.path.join(TMP, "t05it-%s.jsonl" % tag)
    for path in (out, dump):
        if os.path.exists(path):
            os.remove(path)
    proc = run_mmdm("eval_probe", *args, "--output", out, "--dump_frames", dump)
    data = None
    rows = []
    if os.path.exists(out):
        with open(out, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    if os.path.exists(dump):
        with open(dump, "r", encoding="utf-8") as handle:
            rows = [json.loads(line) for line in handle if line.strip()]
    return proc, data, rows


def inspect_model(path):
    """inspect 没有 --output：JSON 直接打 stdout（它是**独立**的一条读路径，只读文件、不跑物理）。"""
    proc = run_mmdm("inspect", "--model", path, "--format", "json")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    return json.loads(proc.stdout)


def apply_rotation(rotation, vector):
    return tuple(sum(rotation[r][c] * vector[c] for c in range(3)) for r in range(3))


def apply_transform(rotation, translation, vector):
    rotated = apply_rotation(rotation, vector)
    return (rotated[0] + translation[0], rotated[1] + translation[1], rotated[2] + translation[2])


def translation_of(matrix):
    return (matrix[3], matrix[7], matrix[11])


def basis_of(matrix):
    return ((matrix[0], matrix[1], matrix[2]), (matrix[4], matrix[5], matrix[6]), (matrix[8], matrix[9], matrix[10]))


def multiply_rotation(rotation, basis):
    """R * B（两个 3x3）：实例变换作用在世界矩阵上时，左上 3x3 是**矩阵乘**（不是把行当向量转）。"""
    return tuple(tuple(sum(rotation[r][k] * basis[k][c] for k in range(3)) for c in range(3)) for r in range(3))


def distance(a, b):
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))


def body_slice(data, model_index, frames_key="frames"):
    """逐帧取某个实例的刚体样本（physeter_probe 的 frames 是扁平列表：实例 0 的刚体先来）。"""
    count = len([b for b in data["rigid_bodies"] if b["model"] == model_index])
    offset = len([b for b in data["rigid_bodies"] if b["model"] < model_index])
    return [frame["bodies"][offset:offset + count] for frame in data[frames_key]]


def dump_slice(rows, instance):
    """某个实例在 dump 里的 (bones, vertices)：比较用**文本**，所以「逐位相同」是可判定的。"""
    out = []
    for row in rows:
        if row["instance"] != instance:
            continue
        out.append((row["frame"], json.dumps(row["bones"]), json.dumps(row["vertices"])))
    return out


class ScaleIsRefusedTest(unittest.TestCase):
    """非均匀缩放必须**当场报错**（rc≠0 + 一行点名缩放），不许静默取平均 / 取 x。"""

    def test_non_uniform_scale_is_refused_with_the_values_named(self):
        proc, data = physics_probe("scale-nonuniform", "--model", DROP,
                                   "--instance_transform", "0:s=1,1,2", "--frames", "2")
        self.assertNotEqual(proc.returncode, 0, proc.stdout)
        self.assertIn("[FAIL]", proc.stdout)
        self.assertIn("scale (1, 1, 2)", proc.stdout)     # 点名具体数值
        self.assertIn("non-uniform scale", proc.stdout)   # 点名「非均匀」
        self.assertIn("nothing was moved", proc.stdout)    # 说清后果
        self.assertIsNone(data, "拒绝之后不许留下产物")

    def test_uniform_scale_is_refused_too(self):
        # 单位以外的缩放一律不支持（实例变换里根本没有缩放通道）：均匀缩放也必须红，
        # 否则「貌似支持 2 倍」会变成一个静默的错误承诺。
        proc, _ = physics_probe("scale-uniform", "--model", DROP, "--instance_transform", "0:s=2,2,2",
                                "--frames", "2")
        self.assertNotEqual(proc.returncode, 0, proc.stdout)
        self.assertIn("scale (2, 2, 2)", proc.stdout)

    def test_the_same_invocation_without_scale_succeeds(self):
        # 正对照：同一条命令去掉 s= 必须绿 —— 证明上面两条红的是缩放，不是「这条命令本身不合法」。
        proc, data = physics_probe("scale-control", "--model", DROP, "--instance_transform", "0:t=1,0,0",
                                   "--frames", "2")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(data["instances"][0]["transform"]["translation"], [1, 0, 0], data["instances"])

    def test_instance_index_out_of_range_is_refused(self):
        proc, _ = physics_probe("index-range", "--model", DROP, "--instance_transform", "1:t=1,0,0",
                                "--frames", "2")
        self.assertNotEqual(proc.returncode, 0, proc.stdout)
        self.assertIn("out of range", proc.stdout)

    def test_model2_offset_and_instance_transform_together_are_refused(self):
        # 两个入口都设实例 1 的平移：没有可辩护的优先级，所以拒绝而不是静默挑一个。
        proc, _ = physics_probe("two-transforms", "--model", CHAIN, "--model2", CHAIN,
                                "--model2_offset", "1,0,0", "--instance_transform", "1:t=2,0,0", "--frames", "2")
        self.assertNotEqual(proc.returncode, 0, proc.stdout)
        self.assertIn("no defensible winner", proc.stdout)


class TwoInstancesPhysicsTest(unittest.TestCase):
    """同一个 PMX 的两个实例，各自的刚体初值与逐帧轨迹随各自的变换变化，且互不影响。"""

    @classmethod
    def setUpClass(cls):
        # 实例 1 平移 1.0 / 2.0；实例 0 平移 0 / 5.0。两条链相距至少 1.0（链节半径 0.03），互不接触，
        # 所以「改一个不影响另一个」是**逐位**可断言的（实测：下面 test_ 的断言在 30 帧上全过）。
        cls.t1 = physics_probe("two-t1", "--model", CHAIN, "--model2", CHAIN,
                               "--instance_transform", "0:t=0,0,0|1:t=1,0,0", "--frames", str(FRAMES))[1]
        cls.t2 = physics_probe("two-t2", "--model", CHAIN, "--model2", CHAIN,
                               "--instance_transform", "0:t=0,0,0|1:t=2,0,0", "--frames", str(FRAMES))[1]
        cls.m0 = physics_probe("two-m0", "--model", CHAIN, "--model2", CHAIN,
                               "--instance_transform", "0:t=5,0,0|1:t=1,0,0", "--frames", str(FRAMES))[1]
        cls.rot = physics_probe("two-rot", "--model", CHAIN, "--model2", CHAIN,
                                "--instance_transform", "0:t=0,0,0|1:t=1,2,3;r=0,0.70710678,0,0.70710678",
                                "--frames", "3")[1]

    def test_transforms_are_recorded_per_instance(self):
        self.assertEqual(self.t1["instances"][0]["transform"],
                         {"translation": [0, 0, 0], "rotation": [0, 0, 0, 1]})
        self.assertEqual(self.t1["instances"][1]["transform"],
                         {"translation": [1, 0, 0], "rotation": [0, 0, 0, 1]})

    def test_rigid_body_initial_positions_go_through_each_transform(self):
        bodies = self.t1["rigid_bodies"]
        count = len([b for b in bodies if b["model"] == 0])
        self.assertEqual(count, 6, [b["name"] for b in bodies])
        self.assertEqual(len(bodies), 2 * count)
        for i in range(count):
            a = bodies[i]["initial_position"]
            b = bodies[count + i]["initial_position"]
            self.assertEqual(bodies[i]["name"], bodies[count + i]["name"])
            # 两个实例是同一个 PMX，所以文件里的静置原点是同一批：实例 1 的初值必须恰好是 +1.0。
            self.assertLessEqual(distance(b, (a[0] + 1.0, a[1], a[2])), 1e-6, (a, b))
            self.assertGreater(distance(a, b), 0.5, (a, b))

    def test_rotation_is_applied_before_the_translation(self):
        # p_scene = R * p_model + T，R = 绕 +Y 转 +90°（QUAT_Y90），T = (1,2,3)。
        bodies = self.rot["rigid_bodies"]
        count = len([b for b in bodies if b["model"] == 0])
        for i in range(count):
            source = bodies[i]["initial_position"]          # 实例 0 是单位变换 ⇒ 就是文件里的值
            expected = apply_transform(ROT_Y90, (1.0, 2.0, 3.0), tuple(source))
            actual = tuple(bodies[count + i]["initial_position"])
            self.assertLessEqual(distance(actual, expected), 1e-5, (source, expected, actual))

    def test_changing_one_instance_leaves_the_other_bit_identical(self):
        # 改实例 1 的变换：实例 0 的逐帧刚体样本必须**逐位**相同（列表整体比较 = 逐位）。
        self.assertEqual(body_slice(self.t1, 0), body_slice(self.t2, 0),
                         "改实例 1 的变换动到了实例 0")
        # 反证：被改的那个实例自己**必须**变（否则上面的等式可能只是「什么都没算」）。
        self.assertNotEqual(body_slice(self.t1, 1), body_slice(self.t2, 1))
        # 另一个方向：改实例 0，实例 1 逐位不变。
        self.assertEqual(body_slice(self.t1, 1), body_slice(self.m0, 1),
                         "改实例 0 的变换动到了实例 1")
        self.assertNotEqual(body_slice(self.t1, 0), body_slice(self.m0, 0))


class DumpWorldMatricesAndSkinningTest(unittest.TestCase):
    """dump 的世界矩阵与蒙皮顶点都经过各自的实例变换（tech lead 指定用 eval_probe 观测）。

    模型用 append-chain.pmx：5 根骨、**0 刚体**，所以两件事同时成立 ——
      ① 实例 1 的 (世界矩阵, 蒙皮顶点) 恰好是实例 0 的 (R·, R·+T)：可以逐帧用解析期望值断言；
      ② 两个实例之间没有物理耦合，所以「改一个不影响另一个」可以要求**逐位**。
    """

    @classmethod
    def setUpClass(cls):
        args = ["--model", APPEND, "--motion", APPEND_VMD, "--model2", APPEND, "--substeps", "2", "--frames", "5"]
        cls.base = eval_probe("dump-base", *(args + ["--instance_transform", "0:t=0,0,0|1:t=0,0,0"]))
        cls.rot = eval_probe("dump-rot", *(args + ["--instance_transform",
                                                   "0:t=0,0,0|1:t=1,0,0;r=0,0.70710678,0,0.70710678"]))
        cls.m0 = eval_probe("dump-m0", *(args + ["--instance_transform",
                                                 "0:t=5,0,0|1:t=1,0,0;r=0,0.70710678,0,0.70710678"]))
        for proc, data, rows in (cls.base, cls.rot, cls.m0):
            assert proc.returncode == 0, proc.stdout + proc.stderr
            assert data is not None and rows, "eval_probe 没有产出 dump"

    def test_dump_has_one_line_per_frame_and_instance(self):
        frames = sorted(set(row["frame"] for row, in zip(self.base[2])))
        self.assertEqual(frames, [0, 1, 2, 3, 4], frames)
        self.assertEqual(sorted(set(row["instance"] for row in self.base[2])), [0, 1])
        for row in self.base[2]:
            self.assertEqual(len(row["bones"]), 5, row["name"])      # append-chain 有 5 根骨
            self.assertTrue(len(row["vertices"]) > 0)

    def test_skinned_vertices_and_world_matrices_go_through_the_transform(self):
        # 实例 1：t=(1,0,0) 且绕 +Y 转 90°。每一个世界矩阵都必须满足 m1 = T * R * m0（R 作用在左上 3x3
        # 与平移列上），每个蒙皮顶点都必须满足 v1 = R*v0 + T —— 蒙皮与世界矩阵是同一份变换的两个出口。
        base = {(row["frame"], row["instance"]): row for row in self.base[2]}
        rot = {(row["frame"], row["instance"]): row for row in self.rot[2]}
        worst_matrix = 0.0
        worst_vertex = 0.0
        for key, row in rot.items():
            if key[1] != 1:
                continue
            source = base[key]
            for m0, m1 in zip(source["bones"], row["bones"]):
                # m1 = T(1,0,0) * R * m0：旋转部分左乘、平移列 = R * t0 + T。
                expected = multiply_rotation(ROT_Y90, basis_of(m0))
                expected_translation = apply_transform(ROT_Y90, (1.0, 0.0, 0.0), translation_of(m0))
                worst_matrix = max(worst_matrix,
                                   max(abs(expected[r][c] - basis_of(m1)[r][c]) for r in range(3) for c in range(3)),
                                   distance(expected_translation, translation_of(m1)))
            for v0, v1 in zip(source["vertices"], row["vertices"]):
                expected = apply_transform(ROT_Y90, (1.0, 0.0, 0.0), tuple(v0))
                worst_vertex = max(worst_vertex, distance(tuple(v1), expected))
        self.assertLessEqual(worst_matrix, 1e-5, worst_matrix)
        self.assertLessEqual(worst_vertex, 1e-4, worst_vertex)
        # 反证：这条比较不是空的 —— 单位变换那一遍的实例 1 与旋转后那一遍必须不同。
        self.assertNotEqual(dump_slice(self.base[2], 1), dump_slice(self.rot[2], 1))

    def test_changing_one_instance_leaves_the_other_bit_identical(self):
        # 改实例 0 的变换（0,0,0 → 5,0,0）之后，实例 1 的 dump 行必须**逐位**相同（文本相等）。
        self.assertEqual(dump_slice(self.rot[2], 1), dump_slice(self.m0[2], 1),
                         "改实例 0 的变换动到了实例 1 的蒙皮/世界矩阵")
        # 反证：实例 0 自己的 dump 必须变（同一个比较器，换一个实例就红）。
        self.assertNotEqual(dump_slice(self.rot[2], 0), dump_slice(self.m0[2], 0))


class RestDataIsReadOnlyTest(unittest.TestCase):
    """静置数据（Bone::origin / RigidBody::origin / Joint::origin）跑完仍逐位等于文件里的值。"""

    @classmethod
    def setUpClass(cls):
        cls.file_model = inspect_model(PAIR)
        # 两个实例、实例 1 平移 (1,2,3)：旧路径会把这个偏移加进静置原点，新路径只动场景世界里的摆放。
        cls.proc, cls.data = physics_probe(
            "rest-probe", "--model", PAIR, "--model2", PAIR,
            "--instance_transform", "0:t=0,0,0|1:t=1,2,3", "--frames", "5")
        cls.rest_proc, cls.rest_report, _ = eval_probe(
            "rest-eval", "--model", PAIR, "--model2", PAIR,
            "--instance_transform", "0:t=0,0,0|1:t=1,2,3", "--frames", "5", "--substeps", "2")
        cls.red_proc, cls.red_report, _ = eval_probe(
            "rest-corrupt", "--model", PAIR, "--model2", PAIR, "--frames", "5", "--substeps", "2",
            "--corrupt_rest", "1")

    def test_physics_probe_passes_and_reads_the_file_values(self):
        self.assertEqual(self.proc.returncode, 0, self.proc.stdout + self.proc.stderr)
        self.assertIn("[OK] rest data unchanged", self.proc.stdout)
        rest = self.data["rest"]
        self.assertEqual(rest["snapshot_changed"], 0, rest)
        self.assertEqual(rest["file_changed"], 0, rest)
        self.assertEqual(rest["snapshot_max_abs_diff"], 0.0, rest)
        self.assertEqual(rest["file_max_abs_diff"], 0.0, rest)
        # 逐位等于**文件里的值**：实例 0 是单位变换，所以它的刚体初值就是 PMX 里的 origin（inspect 读的
        # 是同一个文件的同一个字段，两个进程、两条读路径）。
        file_origins = [tuple(body["origin"]) for body in self.file_model["models"][0]["rigid_bodies"]]
        bodies = self.data["rigid_bodies"]
        count = len(file_origins)
        self.assertEqual(count, 2, file_origins)          # collision-pair.pmx 两个刚体
        self.assertEqual(len(bodies), 2 * count)
        for i in range(count):
            self.assertEqual(tuple(bodies[i]["initial_position"]), file_origins[i],
                             "实例 0 的刚体初值 != 文件里的 origin")
            expected = (file_origins[i][0] + 1.0, file_origins[i][1] + 2.0, file_origins[i][2] + 3.0)
            self.assertLessEqual(distance(tuple(bodies[count + i]["initial_position"]), expected), 1e-5)

    def test_eval_probe_rest_check_covers_bones_rigid_bodies_and_joints(self):
        self.assertEqual(self.rest_proc.returncode, 0, self.rest_proc.stdout + self.rest_proc.stderr)
        rest = self.rest_report["rest"]
        self.assertEqual(rest["changed_total"], 0, rest)
        self.assertEqual(rest["changed"], 0, rest)
        self.assertEqual(rest["rigid_bodies_changed"], 0, rest)
        self.assertEqual(rest["joints_changed"], 0, rest)
        # 覆盖面不是空的：这三类各自都有被检查的对象（否则「0 个变化」毫无意义）。
        self.assertGreater(rest["bones"], 0, rest)
        self.assertGreater(rest["rigid_bodies"], 0, rest)
        self.assertGreater(rest["joints"], 0, rest)

    def test_corrupt_rest_counter_proof_turns_the_check_red(self):
        self.assertNotEqual(self.red_proc.returncode, 0, self.red_proc.stdout)
        self.assertIn("[FAIL] rest data unchanged", self.red_proc.stdout)
        rest = self.red_report["rest"]
        # 反证开关对**每个实例**的每一根骨都 +1，所以 changed 是「骨数 × 实例数」；
        # rigid_bodies_changed / joints_changed 是「每个实例的第一个刚体/关节」。
        self.assertEqual(rest["changed"], rest["bones"] * rest["instances"], rest)
        self.assertEqual(rest["max_abs_diff"], 1.0, rest)
        self.assertEqual(rest["rigid_bodies_changed"], rest["instances"], rest)
        self.assertEqual(rest["joints_changed"], rest["instances"], rest)
        self.assertEqual(rest["changed_total"],
                         rest["bones"] * rest["instances"] + 2 * rest["instances"], rest)


class CollisionBetweenTwoInstancesTest(unittest.TestCase):
    """两个实例的刚体在**不同位置**互相碰撞（collision-pair 样机的结论，走实例变换这条路）。"""

    @classmethod
    def setUpClass(cls):
        args = ["--model", PAIR, "--model2", PAIR_B, "--frames", "90"]
        # 实例 1 平移 +0.05：B 的方块中心从 0.20 到 0.25，与 A 的方块（中心 0）仍然重叠 0.05。
        cls.both_proc, cls.both = physics_probe("collide-both", *(args + ["--instance_transform", "1:t=0.05,0,0"]))
        # 对照：平移 +0.85（B 的方块到 1.05，两块不再重叠）→ 跨实例接触必须归零。
        cls.away_proc, cls.away = physics_probe("collide-away", *(args + ["--instance_transform", "1:t=0.85,0,0"]))
        # 另一条入口（简写）必须走同一条路：帧数据逐位相同。
        cls.legacy_proc, cls.legacy = physics_probe("collide-legacy", *(args + ["--model2_offset", "0.05,0,0"]))
        cls.solo_proc, cls.solo = physics_probe("collide-solo", "--model", PAIR, "--frames", "90")

    def test_two_instances_at_different_positions_collide(self):
        self.assertEqual(self.both_proc.returncode, 0, self.both_proc.stdout + self.both_proc.stderr)
        contacts = self.both["contacts"]
        # 实测：peak 2 个跨实例流形、90/90 帧都有接触。
        self.assertGreaterEqual(contacts["peak_cross_model_manifolds"], 2, contacts)
        self.assertGreaterEqual(contacts["frames_with_cross_model_contacts"], 60, contacts)
        # 两个方块都被对方推开（实测 0.022416 / 0.022854）：单独跑时 A 的方块逐位不动。
        for index, floor in ((1, 0.02), (3, 0.02)):
            body = self.both["rigid_bodies"][index]
            moved = max(distance(tuple(frame["bodies"][index][0:3]), tuple(body["initial_position"]))
                        for frame in self.both["frames"])
            self.assertGreater(moved, floor, (index, body["name"], moved))
        solo_moved = max(distance(tuple(frame["bodies"][1][0:3]), tuple(self.solo["rigid_bodies"][1]["initial_position"]))
                         for frame in self.solo["frames"])
        self.assertLess(solo_moved, 1e-6, solo_moved)

    def test_separating_them_removes_the_interaction_bit_exactly(self):
        self.assertEqual(self.away_proc.returncode, 0, self.away_proc.stdout + self.away_proc.stderr)
        self.assertEqual(self.away["contacts"]["frames_with_cross_model_contacts"], 0, self.away["contacts"])
        self.assertEqual(self.away["contacts"]["peak_cross_model_manifolds"], 0, self.away["contacts"])
        # A 的轨迹逐位回到「单独跑」；B 的方块则整体落在 0.85 + 0.20 = 1.05（这就是实例变换的平移）。
        self.assertEqual(body_slice(self.away, 0), body_slice(self.solo, 0))
        b_block = self.away["rigid_bodies"][3]
        self.assertLessEqual(abs(b_block["initial_position"][0] - 1.05), 1e-5, b_block)
        # 反证：碰撞那一遍的 A 必须**不**等于单独跑（否则上面的等式是空的）。
        self.assertNotEqual(body_slice(self.both, 0), body_slice(self.solo, 0))

    def test_model2_offset_is_the_same_path_as_instance_transform(self):
        self.assertEqual(self.legacy_proc.returncode, 0, self.legacy_proc.stdout + self.legacy_proc.stderr)
        self.assertEqual(json.dumps(self.legacy["frames"]), json.dumps(self.both["frames"]),
                         "--model2_offset 与 --instance_transform 的帧数据必须逐位相同（同一个实现）")
        self.assertEqual(json.dumps(self.legacy["rigid_bodies"]), json.dumps(self.both["rigid_bodies"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
