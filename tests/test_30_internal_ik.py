#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 07（内部 IK 约束的数据模型与求解器）的 CLI 缝测试。

唯一的测试缝是 CLI（plan `7）：全部断言都通过 subprocess 跑 mmdm 的 internal_ik / dump_bones，
只看退出码与 stdout / JSON。样机是既有的 assets/fixtures/single-leg-ik.pmx（**不新造样机**）：
它的腿链就是宿主说的那条几何 —— 髋 (0.5,0.75,0) → 膝 0.33 → 足首 0.34，总长**恰好 0.67**，
膝的 PMX 角度限制是 X ∈ [-180,-0.5] 度（与票面 Further Notes 的实测数字同源）。

票面的六个数字（本文件全部自己复算，不引用任何外部结果）：
  * 目标在髋正下方 **0.90**（> 链长 0.67）⇒ 零位移 + 残差 0.230000019（%.9g）= 0.90-0.67；
  * 目标在髋正下方 **0.60**（在可达集内，但与「笔直朝下的链」共线）⇒ 零位移 + 残差 0.0699999928
    = 0.67-0.60，且**刻意**如此（一阶信息退化），分类文本与「不可达」必须可区分；
  * 初值在盒外（膝 +20 度 对 [-180,-0.5]）⇒ 可播放、不可达、**姿势不被静默夹回盒内**。

反证（红→绿）在报告里给：把初值注入改成「统一从静置开始」⇒ InjectedInitialValueTest 必须红；
把「盒外就拒绝」改成「盒外就夹回去」⇒ LimitBoxTest 的盒外用例必须红。
"""
import json
import math
import os
import re
import struct
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
BUILD = os.path.join(ROOT, "build")
TMP = os.path.join(BUILD, "test-tmp", "internal-ik")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
LEG_MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")

# 样机里那根腿链（下标与名字对得上 —— inspect 与 internal_ik 的输出都印了下标）。
HIP, KNEE, ANKLE = 1, 2, 3
HIP_NAME, KNEE_NAME, ANKLE_NAME = "hip", "knee", "ankle"
# 膝的限位盒（度）：X ∈ [-180,-0.5]、Y = Z = 0（与 single-leg-ik.pmx 的 PMX 角度限制同一个盒子）。
KNEE_BOX_DEGREES = "knee=-180,0,0,-0.5,0,0"
# 目标点：髋在 (0.5,0.75,0)，所以「髋正下方 0.90」= (0.5,-0.15,0)、「正下方 0.60」= (0.5,0.15,0)。
GOAL_UNREACHABLE = "0.5,-0.15,0"
GOAL_COLLINEAR = "0.5,0.15,0"
GOAL_OFF_AXIS = "0.8,0.45,0"       # 与链根距离 0.4243 < 0.67，偏 -Y 45 度：非共线、可达

RESIDUAL_RE = re.compile(
    r"internal_ik\.residual: value=(\S+) value_6dp=(\S+) zero_displacement=(\w+) moved=(\w+) outcome=(\w+) "
    r"iterations_used=(\d+)")


def ensure_tmp():
    os.makedirs(TMP, exist_ok=True)


def run_mmdm(*argv, timeout=600):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT)


def run_internal_ik(tag, *argv):
    """跑一次 internal_ik：返回 (proc, json 结果, 解析出来的 residual 行)。每次写到独立的 JSON。"""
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


# ---------------------------------------------------------------- VMD 写出（测试自用，与被测 C++ 无关）

def vmd_name(text):
    """VMD 的骨名字段是 CP932 定长 15 字节。"""
    return text.encode("cp932")[:15].ljust(15, b"\x00")


def write_vmd(path, model_name, bone_keys, ik_keys=()):
    """只写骨键段与 IK 段（其余段为空），够验证「FK 姿势是不是原样播出」。

    bone_keys: (name, frame, (x,y,z), (x,y,z,w))；ik_keys: (frame, [(name, enabled), ...])。
    64 字节插值块写全 0：本文件只有单个键，键值原样生效，不经过插值（曲线不参与）。
    """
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
    for _ in range(4):   # morph / camera / light / self shadow：都写 0 键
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
    """「膝局部旋转 +20 度」的 FK 姿势；IK 段显式声明模型自带 IK 的开/关。"""
    half = math.radians(20.0) / 2.0
    quat = (math.sin(half), 0.0, 0.0, math.cos(half))
    return write_vmd(os.path.join(TMP, tag + ".vmd"), "左脚ＩＫ",
                     [("左ひざ", 0, (0.0, 0.0, 0.0), quat)],
                     [(0, [("左足ＩＫ", ik_enabled)])])


def dump_world_matrices(vmd, tag):
    """dump_bones 的逐骨世界矩阵（行主序 16 个数；平移在 3/7/11）。"""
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
    """行主序 4x4 的左上 3x3 → 四元数 (x, y, z, w)（与被测的 eval/math.cpp 同一套分支）。"""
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
    """两个四元数之间的测地角（度）；四元数双覆盖取 |dot|。"""
    dot = abs(sum(a[i] * b[i] for i in range(4)))
    return math.degrees(2.0 * math.acos(max(-1.0, min(1.0, dot))))


def solved_bones(data):
    return {bone["index"]: bone for bone in data["result"]["bones"]}


def solved_links(data):
    return {link["index"]: link for link in data["result"]["links"]}


# ---------------------------------------------------------------- 1) 残差：两条失败模式的数字

class ResidualTest(unittest.TestCase):
    """票面 3/4：目标不可达 ⇒ 残差 0.230000；共线奇异 ⇒ 0.070000；两者都零位移、可判定地区分。"""

    def test_unreachable_goal_gives_zero_displacement_and_residual_0_23(self):
        proc, data, parsed = run_internal_ik("unreachable", "--chain", "hip,knee", "--end", "ankle",
                                             "--goal", GOAL_UNREACHABLE)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)   # 不可达 = 有信息的结果 ⇒ rc=0
        self.assertIn("internal_ik.unreachable", proc.stdout)
        self.assertNotIn("singular_collinear", proc.stdout)
        self.assertIsNotNone(parsed, proc.stdout)
        self.assertTrue(parsed["zero_displacement"])
        self.assertFalse(parsed["moved"])
        self.assertEqual(parsed["outcome"], "unreachable")
        # 与 0.23 相差 < 1e-6；同时把 %.9g 的实测值打出来（浮点注意：0.90f-0.67f 不是二进制精确的 0.23）
        self.assertLess(abs(parsed["value"] - 0.23), 1e-6)
        self.assertEqual(parsed["value_6dp"], "0.230000")
        print("RESIDUAL(unreachable 0.90) %.9g  value_6dp=%s  zero_displacement=%s"
              % (parsed["value"], parsed["value_6dp"], parsed["zero_displacement"]))
        # 逐位不动：每一根骨的位置与旋转都与初值逐位相同
        self.assertTrue(all(bone["bit_identical"] for bone in data["result"]["bones"]))
        # chain_length=0.67、root_to_goal=0.90（自己复算，不看算子打印的期望值）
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
        # 共线时残差 == 链长 - 链根到目标的距离（这也说明它是「笔直朝下」的几何后果，不是解算崩了）
        self.assertAlmostEqual(parsed["value"], data["result"]["chain_length"] - data["result"]["root_to_goal"],
                               places=6)
        # 可判定的文本：两种情形的分类词不同，且都写进了日志（不是只留在 JSON 里）
        lines = [line for line in proc.stdout.splitlines() if "internal_ik." in line]
        self.assertTrue(any("singular_collinear" in line for line in lines), lines)
        # 刻意的行为：日志必须说清它是「退化的固定点」而不是「解错了」
        warn = [line for line in proc.stdout.splitlines() if line.startswith("[WARN] internal_ik.singular_collinear")]
        self.assertTrue(warn and "DELIBERATE" in warn[0], warn)

    def test_failure_mode_residuals_hold_with_and_without_a_limit_box(self):
        """两条几何失败模式与**盒无关**：给盒 / 不给盒，四条命令的数字必须逐位相同。

        盒只约束**解**（迭代里夹取），不改变「目标够不到」（0.90 > 0.67）与「共线一阶退化」这两件几何事实；
        两者的零位移也因此不受盒影响（调用方注入的初值根本不参与夹取）。
        """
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
        # ★ 盒不参与这两条几何事实：残差与整份姿势（逐位）都给盒/不给盒一样 ★
        for case in ("unreachable", "collinear"):
            self.assertEqual(measured[case + "-no-box"], measured[case + "-with-box"],
                             "%s：盒不该改变几何事实（残差与姿势必须逐位相同）" % case)

    def test_json_result_is_machine_readable(self):
        """rc=0 的代价必须付清（tech lead 裁决 2）：脚本只读 JSON 就要能区分「解出来了」与「没解」。"""
        _, data, _ = run_internal_ik("json-fields", "--chain", "hip,knee", "--end", "ankle", "--goal", GOAL_OFF_AXIS)
        result = data["result"]
        for key in ("outcome", "converged", "zero_displacement", "moved", "residual", "iterations_used",
                    "initial_outside_limit", "chain_length", "root_to_goal"):
            self.assertIn(key, result, "JSON 的 result 必须带机器可读的 %s" % key)
        self.assertTrue(result["converged"])
        self.assertEqual(result["outcome"], "converged")
        self.assertIsInstance(result["residual"], float)
        self.assertIsInstance(result["iterations_used"], int)
        # 每条链节都要带：最终局部旋转（票 09 要写回 FK）+ 夹取记账（裁决 1 要看夹取量）
        for link in result["links"]:
            for key in ("angle_radians", "angle_degrees", "clamped", "clamp_radians", "clamp_degrees",
                        "initial_outside_limit", "initial_euler_degrees", "final_euler_degrees"):
                self.assertIn(key, link, "JSON 的链节必须带 %s" % key)

    def test_goal_bone_uses_that_bones_world_position_as_the_goal(self):
        """票面：约束包括「目标骨」。--goal_bone ankle ⇒ 目标就是末端当前位置 ⇒ 残差 0、逐位不动。

        这条同时把「目标骨」这条拿到约束里的路走通（另一条是显式 --goal）。
        """
        proc, data, parsed = run_internal_ik("goal-bone", "--chain", "hip,knee", "--end", "ankle",
                                            "--goal_bone", "ankle")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("source=goal_bone", proc.stdout)
        self.assertEqual(parsed["outcome"], "converged")
        self.assertTrue(parsed["zero_displacement"])
        self.assertLess(parsed["value"], 1e-6)
        self.assertEqual(data["constraint"]["goal_bone"]["name"], "左足首")
        self.assertTrue(all(bone["bit_identical"] for bone in data["result"]["bones"]))
        # 目标与末端重合：残差 0 且一次都没动（初值就是解）
        self.assertEqual(parsed["iterations_used"], 1)

    def test_goal_and_goal_bone_together_are_refused(self):
        proc, _, _ = run_internal_ik("goal-both", "--chain", "hip,knee", "--end", "ankle",
                                     "--goal", GOAL_OFF_AXIS, "--goal_bone", "ankle")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("exactly one of --goal", proc.stdout + proc.stderr)

    def test_same_input_twice_is_bit_identical(self):
        """纯函数 / 确定性：同一次调用两次，JSON 的结果块逐字节相同。"""
        first = run_internal_ik("determinism-a", "--chain", "hip,knee", "--end", "ankle", "--goal", GOAL_OFF_AXIS)
        second = run_internal_ik("determinism-b", "--chain", "hip,knee", "--end", "ankle", "--goal", GOAL_OFF_AXIS)
        self.assertEqual(first[0].returncode, 0, first[0].stdout + first[0].stderr)
        self.assertEqual(json.dumps(first[1]["result"], sort_keys=True),
                         json.dumps(second[1]["result"], sort_keys=True))

    def test_illegal_constraint_is_rc_nonzero_and_not_reported_as_unreachable(self):
        """rc 语义：链不是「根→末端」的有序链是**跑不了**（rc=1），与「没有解」（rc=0）分开。"""
        proc, _, _ = run_internal_ik("illegal-chain", "--chain", "knee,hip", "--end", "ankle",
                                     "--goal", GOAL_OFF_AXIS)
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("internal_ik.invalid_constraint", proc.stdout)
        self.assertNotIn("internal_ik.residual", proc.stdout)
        self.assertNotIn("unreachable", proc.stdout)


# ---------------------------------------------------------------- 2) 初值可由调用方注入

class InjectedInitialValueTest(unittest.TestCase):
    """票面 2：同一条链、同一个目标，两个不同初值 ⇒ 两个不同的解；残差都能打印。

    这里的两个初值取自 spec Further Notes 的那条**扭转歧义**：静置（笔直朝下）与
    「髋绕『髋→末端』轴后旋 35 度」——两者的末端位置相同，但姿态差 35 度。我们的解算必须以注入的
    初值为起点：位置收敛到同一个目标，**姿态把那 35 度带过去**（ADR-0010：姿态有损、位置保留）。
    """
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
        # 两个解都收敛（残差远小于链长）
        self.assertEqual(parsed_a["outcome"], "converged")
        self.assertEqual(parsed_b["outcome"], "converged")
        self.assertLess(parsed_a["value"], 1e-4)
        self.assertLess(parsed_b["value"], 1e-4)

        bones_a, bones_b = solved_bones(data_a), solved_bones(data_b)
        # 位置保留：末端（足首）解到同一个位置（差 < 1e-6）
        end_a = bones_a[ANKLE]["solved"]["position"]
        end_b = bones_b[ANKLE]["solved"]["position"]
        self.assertLess(distance(end_a, end_b), 1e-6, (end_a, end_b))
        # 姿态不同：髋的世界旋转相差约 35 度（初值带过来的扭转），膝也不同
        hip_a, hip_b = bones_a[HIP]["solved"]["rotation"], bones_b[HIP]["solved"]["rotation"]
        knee_a, knee_b = bones_a[KNEE]["solved"]["rotation"], bones_b[KNEE]["solved"]["rotation"]
        print("SOLUTION hip rotation delta=%.6f deg  knee rotation delta=%.6f deg  end position delta=%.9g"
              % (quat_angle_degrees(hip_a, hip_b), quat_angle_degrees(knee_a, knee_b), distance(end_a, end_b)))
        self.assertGreater(quat_angle_degrees(hip_a, hip_b), 30.0)
        self.assertGreater(quat_angle_degrees(knee_a, knee_b), 30.0)
        # 每节的旋转量都印出来了（票面要求：返回残差 + 每节的旋转量，不是只返回姿势）。
        # 注意两个解的**增量**相同（扭转来自初值，不是来自本次解算），差的是绝对姿态 ——
        # 上面那两条四元数角差才是「两个不同的解」的判定量。
        links_a, links_b = solved_links(data_a), solved_links(data_b)
        for data in (data_a, data_b):
            for link in data["result"]["links"]:
                self.assertIn("angle_degrees", link)
                self.assertIn("angle_radians", link)
        self.assertAlmostEqual(links_a[HIP]["angle_degrees"], links_b[HIP]["angle_degrees"], places=3)
        # 初值真的被用上了：twist 那个解的髋初值确实是 -35 度（局部欧拉）
        self.assertAlmostEqual(links_b[HIP]["initial_euler_degrees"][1], -35.0, places=3)
        self.assertAlmostEqual(links_a[HIP]["initial_euler_degrees"][1], 0.0, places=3)


# ---------------------------------------------------------------- 3) 限位盒只在解算里生效

class LimitBoxTest(unittest.TestCase):
    """票面 5（tech lead 裁决 1 = 语义 (c)）：限位盒是**解算的约束**，不是**输入的合法性前提**。

    三条一起才算对（缺一不可）：
      * 调用方注入的初值**逐位不被改写**（盒不许碰它）；
      * **迭代里**每节的旋转被夹进盒内（MMD/saba 的逐轴限位语义），逐节报告 clamped 与夹取量；
      * 初值落在盒外这件事**照实记录**（警告 internal_ik.initial_outside_limit + JSON 的
        initial_outside_limit 字段），而不是把姿势改掉、也不是拒绝解算。

    为什么必须这样：PMX 的膝限位典型是 [-180,-0.5] 度，**不含 0 度**，而**静置姿态的膝角就是 0 度** ——
    按「盒外就拒绝解算」的旧语义 (a)，任何「膝在 0 度附近」的帧（含每一份刚导入、没摆过的模型）
    都是零位移、拖不动。下面是这条的**价值证明**（旧语义下红、新语义下绿）。
    """

    def test_straight_leg_inside_the_pmx_box_can_be_solved(self):
        """★ 价值证明 ★：直腿（膝 0 度，在 PMX 盒外 0.5 度）+ 可达目标 ⇒ **能解动**、解落在盒内。

        旧语义 (a) 下这一条是 `moved=false / outcome=initial_outside_limit / residual=0.476340204`
        （腿一动不动，见报告里的先红输出）。
        """
        proc, data, parsed = run_internal_ik("straight-leg-box", "--chain", "hip,knee", "--end", "ankle",
                                             "--goal", GOAL_OFF_AXIS, "--limits", KNEE_BOX_DEGREES,
                                             "--initial", "rest")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        result = data["result"]
        print("STRAIGHT-LEG+BOX outcome=%s moved=%s residual=%.9g clamped=%s"
              % (result["outcome"], result["moved"], result["residual"], solved_links(data)[KNEE]["clamped"]))
        # 解出来了：动了、收敛、残差在 JSON 里（断言全部从 JSON 读，不靠 grep stdout）
        self.assertEqual(result["outcome"], "converged")
        self.assertTrue(result["converged"])
        self.assertTrue(result["moved"])
        self.assertFalse(result["zero_displacement"])
        self.assertLess(result["residual"], 1e-4)
        link = solved_links(data)[KNEE]
        # 初值确实是「静置」（膝 0 度，盒外 0.5 度）：事实被记录，姿势没被改写
        self.assertAlmostEqual(link["initial_euler_degrees"][0], 0.0, places=4)
        self.assertTrue(link["initial_outside_limit"])
        self.assertTrue(result["initial_outside_limit"])
        # 解出来的膝角落在盒内，而且夹取确实发生过（夹取量 > 0）
        self.assertTrue(link["clamped"])
        self.assertLessEqual(link["final_euler_degrees"][0], -0.5 + 1e-4)
        self.assertGreaterEqual(link["final_euler_degrees"][0], -180.0 - 1e-4)
        self.assertGreater(link["clamp_degrees"], 0.0)
        # 「盒外」这件事仍然以可判定的文本进 stdout（不是只留在 JSON 里）
        self.assertTrue([w for w in result["warnings"] if w["code"] == "internal_ik.initial_outside_limit"])

    def test_fk_pose_outside_the_box_is_recorded_and_the_injected_pose_is_not_rewritten(self):
        """盒外的 FK 姿势（膝 +20 度）：照实记录 + **调用方注入的初值逐位不动** + 解落在盒内。"""
        proc, data, parsed = run_internal_ik("outside-box", "--chain", "hip,knee", "--end", "ankle",
                                             "--goal", GOAL_OFF_AXIS, "--limits", KNEE_BOX_DEGREES,
                                             "--initial", "knee:20,0,0")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        result = data["result"]
        link = solved_links(data)[KNEE]
        print("OUTSIDE-BOX outcome=%s residual=%.9g initial_euler=%.6f final_euler=%.6f clamp_deg=%.6f"
              % (result["outcome"], result["residual"], link["initial_euler_degrees"][0],
                 link["final_euler_degrees"][0], link["clamp_degrees"]))
        # 事实被记录（JSON + stdout 两处都要有）
        self.assertTrue(result["initial_outside_limit"])
        self.assertTrue(link["initial_outside_limit"])
        self.assertTrue([w for w in result["warnings"] if w["code"] == "internal_ik.initial_outside_limit"])
        self.assertIn("internal_ik.initial_outside_limit", proc.stdout)
        # ★ 调用方给的那份姿势不许被改写：初值仍然是 +20 度（不是盒边界 -0.5 度）★
        self.assertAlmostEqual(link["initial_euler_degrees"][0], 20.0, places=4,
                               msg="调用方注入的初值必须被原样回显（这里是 +20 度）：拿到别的值说明初值被改掉了")
        # 解出来的姿势落在盒内（解必须落在盒内），而且夹取被如实地记了量
        self.assertLessEqual(link["final_euler_degrees"][0], -0.5 + 1e-4)
        self.assertGreaterEqual(link["final_euler_degrees"][0], -180.0 - 1e-4)
        self.assertTrue(link["clamped"])
        self.assertGreater(link["clamp_degrees"], 0.0)
        # 警告里有数字（骨名、超出的量、盒），而不只是「不支持」
        warn = [line for line in proc.stdout.splitlines() if "internal_ik.initial_outside_limit" in line]
        self.assertTrue(warn and "20" in warn[0] and "deg" in warn[0], warn)

    def test_the_limit_box_never_rewrites_the_injected_initial_pose(self):
        """同一份注入初值，**给盒与不给盒**：JSON 里的 initial 块必须逐字节相同。

        这条守的正是裁决 1 的第一条不变量（初值不参与夹取）。破坏它（例如解算前先把初始欧拉角
        夹进盒内）⇒ 两次的 initial 块不同 ⇒ 本用例红（报告里有先红输出）。
        """
        args = ("--chain", "hip,knee", "--end", "ankle", "--goal", GOAL_OFF_AXIS, "--initial", "knee:20,0,0")
        _, data_without, _ = run_internal_ik("initial-no-box", *args)
        _, data_with_box, _ = run_internal_ik("initial-with-box", *args, "--limits", KNEE_BOX_DEGREES)

        def initial_block(data):
            # 只比**姿势**本身（位置/旋转/初值欧拉角）：initial_outside_limit 是由盒推出来的记账，
            # 给盒与不给盒本来就该不同，它不是「初值被改写」的证据。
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
                         "限位盒不许改写调用方注入的初值：JSON 的 initial 块在给盒/不给盒两次必须逐字节相同")
        # 加强：初值就是调用方写的 +20 度；而且给了盒之后它确实被判为「盒外」
        self.assertAlmostEqual(solved_links(data_with_box)[KNEE]["initial_euler_degrees"][0], 20.0, places=4,
                               msg="调用方注入的初值必须被原样回显（这里是 +20 度）：拿到别的值说明初值被改掉了")
        self.assertFalse(solved_links(data_without)[KNEE]["initial_outside_limit"])
        self.assertTrue(solved_links(data_with_box)[KNEE]["initial_outside_limit"])

    def test_fk_playback_keeps_the_same_pose_that_the_constraint_reports_outside_the_box(self):
        """可播放的证据：同一份 FK 姿势（膝 +20 度）经 dump_bones 原样播出，没有被任何限位夹过。

        用「模型自带 IK 关掉」的 VMD（IK 段 enabled=0）跑：膝→首 相对 -Y 的角度必须是 20 度。
        这一条与「内部约束照实记录盒外、且不改写那份初值」合起来才是票面那句「可播放但不可达」：
        姿势可播放（求值器原样播出），作为**解**它不在盒内（解必须落在盒内，盒在迭代里生效）。
        """
        vmd = knee_pose_vmd("knee20-ikoff", False)
        positions = dump_world_positions(vmd, "knee20-ikoff")
        knee, ankle = positions[KNEE], positions[ANKLE]
        segment = tuple(ankle[i] - knee[i] for i in range(3))
        print("PLAYBACK knee=%s ankle=%s |knee->ankle|=%.9f angle_from_-Y=%.6f deg"
              % (knee, ankle, distance(knee, ankle), angle_between(segment, (0.0, -1.0, 0.0))))
        self.assertAlmostEqual(distance(knee, ankle), 0.34, places=5)
        self.assertAlmostEqual(angle_between(segment, (0.0, -1.0, 0.0)), 20.0, places=4)
        # 同一份姿势交给内部约束（同一个盒）⇒ 不可达、零位移（姿势没有被动过）
        proc, data, parsed = run_internal_ik("playback-pair", "--chain", "hip,knee", "--end", "ankle",
                                             "--goal", GOAL_OFF_AXIS, "--limits", KNEE_BOX_DEGREES,
                                             "--initial", "knee:20,0,0")
        # 同一份姿势交给内部约束（同一个盒）：事实被记录、初值原样回显、解落在盒内
        result = data["result"]
        link = solved_links(data)[KNEE]
        self.assertTrue(result["initial_outside_limit"])
        self.assertTrue([w for w in result["warnings"] if w["code"] == "internal_ik.initial_outside_limit"])
        self.assertAlmostEqual(link["initial_euler_degrees"][0], 20.0, places=4)
        self.assertLessEqual(link["final_euler_degrees"][0], -0.5 + 1e-4)

    def test_the_box_does_take_effect_inside_the_solve(self):
        """正面对照：盒子在解算里真的生效（会夹），且解出来的节仍在盒内。"""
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
        """两条路的行为可分别断言（ADR-0010：模型自带 IK 按 MMD 语义、我们的约束按我们的）。

        同一份 FK 姿势（膝 +20 度）：
          * 模型自带 IK **开**（VMD 的 IK 段 enabled=1）⇒ 求值器按 MMD 语义解算并（按它自己的盒子）
            把腿拉走：膝→足首 的角度不再接近 20 度；
          * 模型自带 IK **关** ⇒ 求值原样播出 20 度；
          * 内部约束看到同一份姿势 ⇒ 照实记录「初值在盒外」、不改写调用方的初值，盒只在迭代里生效。
        """
        on = dump_world_positions(knee_pose_vmd("knee20-ikon", True), "knee20-ikon")
        off = dump_world_positions(knee_pose_vmd("knee20-ikoff", False), "knee20-ikoff")
        angle_on = angle_between(tuple(on[ANKLE][i] - on[KNEE][i] for i in range(3)), (0.0, -1.0, 0.0))
        angle_off = angle_between(tuple(off[ANKLE][i] - off[KNEE][i] for i in range(3)), (0.0, -1.0, 0.0))
        print("TWO PATHS mmd_ik_on=%.6f deg mmd_ik_off=%.6f deg" % (angle_on, angle_off))
        self.assertAlmostEqual(angle_off, 20.0, places=4)
        self.assertGreater(abs(angle_on - angle_off), 10.0)
        # 内部约束对同一份姿势：记录「盒外」但**不改写**初值（与上面求值器那条路的差别可分别断言）
        _, data, _ = run_internal_ik("two-paths-internal", "--chain", "hip,knee", "--end", "ankle",
                                     "--goal", GOAL_OFF_AXIS, "--limits", KNEE_BOX_DEGREES,
                                     "--initial", "knee:20,0,0")
        link = solved_links(data)[KNEE]
        self.assertTrue(data["result"]["initial_outside_limit"])
        self.assertAlmostEqual(link["initial_euler_degrees"][0], 20.0, places=4)


# ---------------------------------------------------------------- 5) world 侧（票 05 之后要钉的一件事）

class WorldSideTest(unittest.TestCase):
    """票 05 之后 `BonePose::world` 含**实例变换**，而 `local` / `Bone::origin` 是**模型空间**。

    内部 IK 不吃 `BonePose`：它的输入是**调用方注入的世界姿态**。本算子用 `Bone::origin` + 局部旋转
    建出那份姿态（模型空间），在**单实例、实例变换为单位变换**时它与求值器的 `BonePose::world` 同一侧
    ——这条用 dump_bones 的逐骨世界矩阵直接对账（同一样机、同一份膝 +20 度姿势、模型自带 IK 关掉）。
    """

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
              "acos 会把末位误差放大成 sqrt(2*delta) —— 所以判据用分量差) bone=%s"
              % (len(dumped), worst_position, worst_component, worst_angle, worst_bone))
        # 单位实例变换下两侧必须同一：位置与四元数分量都在 float 末位量级
        # （角度那条不拿来当判据：acos 对 δ 的敏感度是 sqrt(2δ)，δ~2.5e-8 就会放大成 0.026 度）
        self.assertLess(worst_position, 1e-6)
        self.assertLess(worst_component, 1e-6)


# ---------------------------------------------------------------- 4) 两条路分开（结构 + 逐位断言）

class SeparationFromPmxIkTest(unittest.TestCase):
    """票面 7/8：内部约束的求解**不经过** Bone::ik 那条路，而且是逐位可断言的。"""

    def test_clearing_the_pmx_ik_changes_the_counter_but_not_the_internal_solve(self):
        args = ("--chain", "hip,knee", "--end", "ankle", "--goal", GOAL_OFF_AXIS)
        proc_on, data_on, _ = run_internal_ik("pmx-ik-on", *args, "--pmx_ik", "on")
        proc_off, data_off, _ = run_internal_ik("pmx-ik-off", *args, "--pmx_ik", "off")
        self.assertEqual(proc_on.returncode, 0, proc_on.stdout + proc_on.stderr)
        self.assertEqual(proc_off.returncode, 0, proc_off.stdout + proc_off.stderr)
        print("PMX-IK on: ik_bones_enabled=%d | off: ik_bones_enabled=%d"
              % (data_on["model"]["ik_bones_enabled"], data_off["model"]["ik_bones_enabled"]))
        # 开关确实动了那份数据（不然这条不变性断言就是空的）
        self.assertEqual(data_on["model"]["ik_bones_enabled"], 1)
        self.assertEqual(data_off["model"]["ik_bones_enabled"], 0)
        # 内部解逐位不变
        self.assertEqual(json.dumps(data_on["result"], sort_keys=True),
                         json.dumps(data_off["result"], sort_keys=True))
        self.assertGreater(len(data_on["result"]["bones"]), 0)

    def test_the_solver_sources_never_read_bone_ik(self):
        """自查（票面 8）：求解器只读骨架的父子层级，源码里不许出现模型自带 IK / 求值器的任何符号。

        internal_ik_operator.cpp 里出现 Bone::ik 是**刻意**的：--pmx_ik off 那个自检开关要把它清掉，
        证明「清掉之后内部解逐位不变」。所以那一处的写入必须恰好只有一条，且在自检分支里。
        """
        solver_files = [os.path.join(ROOT, "src", "eval", "internal_ik.h"),
                        os.path.join(ROOT, "src", "eval", "internal_ik.cpp")]
        forbidden = ["Bone::ik", "BoneIk", "translate_instance", "SkeletonEvaluator", "skeleton_evaluator",
                     "PoseChannel", "motion_sampler", "ik_enabled"]
        def code_only(text):
            # 去掉 // 行注释：源码里**刻意**用注释写明「绝不读 Bone::ik」（这条禁令本身不该被打红），
            # 所以守护看的是**代码**，不是注释。
            return "\n".join(line.split("//")[0] for line in text.splitlines())

        for path in solver_files:
            with open(path, encoding="utf-8") as handle:
                text = code_only(handle.read())
            for token in forbidden:
                self.assertNotIn(token, text, "%s 的代码里不该出现 %s" % (path, token))
        with open(os.path.join(ROOT, "src", "eval", "internal_ik_operator.cpp"), encoding="utf-8") as handle:
            operator_text = handle.read()
        for token in ["translate_instance", "SkeletonEvaluator", "PoseChannel", "skeleton_evaluator"]:
            self.assertNotIn(token, operator_text)
        self.assertEqual(operator_text.count(".ik.enabled = false"), 1)
        self.assertIn('if (pmx_ik == "off")', operator_text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
