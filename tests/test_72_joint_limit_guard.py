#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""关节限位守卫：每个关节连接的两颗刚体，都不许离开它自己的限位盒。

两条期望值/被测值的分界（这是这一条判据的全部要点）：

  * 期望值 = 资产（PMX 的关节段写死的那个限位盒 lo..hi，以及它连接哪两颗刚体、这两颗刚体
    挂在哪根骨上）。由 tools/pmx_limits.py 独立从 PMX 字节读出，不经过产品 ——
    否则「读侧读错」会同时决定期望值与判据，判据就永远绿。
  * 被测值 = 产品写出的每帧骨世界矩阵（bake --ground-truth）。

量的定义（与产品建约束的方式逐条对齐，见 src/physics/bullet_physics_stepper.cpp 建关节那一段）：

  关节帧在起始帧的两体位姿上重合（frameInA = A_start^-1 * J、frameInB = B_start^-1 * J，
  J = 关节在模型空间的静置 origin/orientation），于是约束的平移差是

      offset(f) = R(E_a * R_j)^T * ( E_b * o - E_a * o )，  E_x = W_x(f) * W_x(start)^-1

  （W_x 是宿主骨的世界矩阵：body = bone_world * bone_rest^-1 * body_rest，两边的 body_rest
  在 E 里抵消，所以刚体的位移就等于宿主骨的位移）。零点是起始帧，不是静置：用静置当零点会把
  「起始姿态 != 静置」本身判成越界，那是仪器的性质。

余量（profile 允许的软约束余量）：ALLOWANCE_RATIO * D，D = 骨架静置包围盒对角线（资产自身尺度）。
取值理由见 ALLOWANCE_RATIO 的注释，两个模型上都实测过。
"""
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

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")

FIXTURE = os.path.join(ROOT, "assets", "fixtures", "chain-pinned")
PROFILE = "stable"
SUBSTEPS = 2
END = 120

#: profile 允许的软约束余量 = 模型自身静置尺度（骨架包围盒对角线 D）的比例。
#: 取值理由（实测，两个模型上各量过一遍；数字由本模块的用例打印出来）：
#:   * 已知好的一跑（起点姿态 = 静置）上的最坏越界：真资产 4.249 单位（= 0.17 * D，D = 25.553）、
#:     样机 0.215 单位（= 0.06 * D，D = 3.606）—— 这是 10 次迭代的求解器在零宽限位盒上留下的
#:     软约束余量，任何判据都必须让它过去，所以余量取 0.5 * D（真资产 3.0 倍、样机 8.4 倍）。
#:   * 崩坏那一跑的最坏越界：真资产 214.595 单位（= 8.4 * D）、样机 62.029 单位（= 17.2 * D）——
#:     余量是它的 1/17 与 1/34。
#: 也就是说这条判据的分辨力是「几十个单位」量级：它判的是解体，不是约束的精确残差。
ALLOWANCE_RATIO = 0.5

#: 起始帧上关节帧两体重合，offset 必须逐位是 0（浮点残差上限）。
START_FRAME_TOLERANCE = 1e-3

TMP = os.path.join(ROOT, "build", "test-tmp", "t72-joint-limit-guard")


def run_bake(model, motion, tag, end=END):
    """跑一次 bake 并取回逐帧骨世界矩阵（--ground-truth）。motion=None = 静置姿态。"""
    directory = os.path.join(TMP, tag)
    os.makedirs(directory, exist_ok=True)
    truth = os.path.join(directory, "ground-truth.jsonl")
    if os.path.isfile(truth):
        os.remove(truth)
    argv = [MMDM, "bake", "--model", model, "--output-dir", directory, "--start", "0", "--end", str(end),
            "--physics", "on", "--profile", PROFILE, "--substeps", str(SUBSTEPS), "--ground-truth", truth]
    if motion:
        argv += ["--motion", motion]
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=ROOT, timeout=1800)
    if proc.returncode != 0:
        raise AssertionError("bake 失败（%s）：\n%s" % (tag, (proc.stdout or "") + (proc.stderr or "")))
    frames = {}
    with open(truth, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            record = json.loads(line)
            frames.setdefault(int(record["frame"]), {})[int(record["idx"])] = record
    if not frames:
        raise AssertionError("bake --ground-truth 没有写出任何帧（%s）" % tag)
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
    """关节静置朝向 -> 旋转矩阵。轴向合成按产品的约定（先 Z、再 X、再 Y 作用到向量上）。"""
    cx, sx = math.cos(euler[0]), math.sin(euler[0])
    cy, sy = math.cos(euler[1]), math.sin(euler[1])
    cz, sz = math.cos(euler[2]), math.sin(euler[2])
    rx = ((1, 0, 0), (0, cx, -sx), (0, sx, cx))
    ry = ((cy, 0, sy), (0, 1, 0), (-sy, 0, cy))
    rz = ((cz, -sz, 0), (sz, cz, 0), (0, 0, 1))
    return matrix_product(matrix_product(ry, rx), rz)


def displacement(start, now):
    """E = W(now) * W(start)^-1（3x3 部分与其平移）。"""
    rotation = matrix_product(now[0], transposed(start[0]))
    translation = tuple(now[1][i] - sum(rotation[i][k] * start[1][k] for k in range(3)) for i in range(3))
    return rotation, translation


def apply(transform, point):
    rotation, translation = transform
    return tuple(sum(rotation[i][k] * point[k] for k in range(3)) + translation[i] for i in range(3))


def joint_offsets(model, start_rows, now_rows):
    """每个关节：两体在关节坐标系里的相对平移（相对起始帧）。"""
    out = []
    bodies = model["rigid_bodies"]
    for joint in model["joints"]:
        index_a, index_b = joint["rigid_body_a"], joint["rigid_body_b"]
        if index_a < 0 or index_b < 0 or index_a >= len(bodies) or index_b >= len(bodies):
            out.append({"joint": joint, "reason": "关节引用的刚体下标越界或为「无」"})
            continue
        bone_a, bone_b = bodies[index_a]["bone"], bodies[index_b]["bone"]
        if bone_a < 0 or bone_b < 0:
            out.append({"joint": joint, "reason": "刚体没有宿主骨，物理结果不会写回任何骨"})
            continue
        if bone_a not in start_rows or bone_b not in start_rows:
            out.append({"joint": joint, "reason": "宿主骨不在起始帧的骨矩阵里"})
            continue
        if bone_a not in now_rows or bone_b not in now_rows:
            out.append({"joint": joint, "reason": "宿主骨不在这一帧的骨矩阵里"})
            continue
        e_a = displacement(world_of(start_rows[bone_a]), world_of(now_rows[bone_a]))
        e_b = displacement(world_of(start_rows[bone_b]), world_of(now_rows[bone_b]))
        origin = joint["origin"]
        difference = tuple(apply(e_b, origin)[i] - apply(e_a, origin)[i] for i in range(3))
        basis = transposed(matrix_product(e_a[0], euler_to_matrix(joint["orientation"])))
        offset = tuple(sum(basis[i][k] * difference[k] for k in range(3)) for i in range(3))
        excess = max([0.0] + [joint["linear_lower_limit"][i] - offset[i] for i in range(3)]
                     + [offset[i] - joint["linear_upper_limit"][i] for i in range(3)])
        out.append({"joint": joint, "offset": offset, "excess": excess,
                    "body_a": bodies[index_a]["name"], "body_b": bodies[index_b]["name"]})
    return out


def measure(model, frames, allowance):
    """逐帧逐关节量一遍，返回 {worst, violations, measured, unmeasured}。"""
    start = frames[min(frames)]
    worst = None
    violations = []
    measured = 0
    unmeasured = []
    for frame in sorted(frames):
        for item in joint_offsets(model, start, frames[frame]):
            if "reason" in item:
                unmeasured.append((frame, item["joint"]["name"], item["reason"]))
                continue
            measured += 1
            if worst is None or item["excess"] > worst["excess"]:
                worst = dict(item, frame=frame)
            if item["excess"] > allowance:
                violations.append(dict(item, frame=frame))
    violations.sort(key=lambda entry: -entry["excess"])
    return {"worst": worst, "violations": violations, "measured": measured, "unmeasured": unmeasured,
            "frames": len(frames), "start": min(frames)}


def describe(model, entry, allowance):
    joint = entry["joint"]
    return ("关节 %r（刚体 %s -> %s）第 %d 帧：期望区间 [%s] .. [%s]（余量 %.3f，来自资产 %s），"
            "实际相对平移 = (%s)，越界 %.3f"
            % (joint["name"], entry.get("body_a"), entry.get("body_b"), entry["frame"],
               ", ".join("%.3f" % v for v in joint["linear_lower_limit"]),
               ", ".join("%.3f" % v for v in joint["linear_upper_limit"]), allowance, model["path"],
               ", ".join("%.3f" % v for v in entry["offset"]), entry["excess"]))


def assert_inside_boxes(case, model, frames, label):
    allowance = ALLOWANCE_RATIO * pmx_limits.scale_diagonal(model)
    result = measure(model, frames, allowance)
    worst = result["worst"]
    case.assertIsNotNone(worst, "%s：一个关节都没量到（骨矩阵里没有关节的宿主骨）" % label)
    case.assertEqual(result["unmeasured"], [],
                     "%s：有 %d 个关节量不了 —— 量不了的关节不许被当成「没越界」：%s"
                     % (label, len(result["unmeasured"]), result["unmeasured"][:4]))
    print("[T72] %s：模型尺度 D=%.3f，余量 %.3f（= %.2f * D）；%d 帧 × %d 个关节 = %d 个样本；"
          "最坏越界 %.3f @ %s"
          % (label, pmx_limits.scale_diagonal(model), allowance, ALLOWANCE_RATIO, result["frames"],
             len(model["joints"]), result["measured"], worst["excess"], describe(model, worst, allowance)))
    if result["violations"]:
        case.fail("%s：%d 个样本里 %d 个越界（余量 %.3f）。最坏 5 条：\n%s"
                  % (label, result["measured"], len(result["violations"]), allowance,
                     "\n".join("  " + describe(model, entry, allowance)
                               for entry in result["violations"][:5])))
    return result


class ChainPinnedFixtureTest(unittest.TestCase):
    """样机臂：不依赖 .dsh/，也不需要 Qt（CLI 的 bake）。"""

    @classmethod
    def setUpClass(cls):
        cls.model_path = FIXTURE + ".pmx"
        cls.model = pmx_limits.read(cls.model_path)
        cls.posed_proc, cls.posed = run_bake(cls.model_path, FIXTURE + ".vmd", "fixture-posed")
        cls.rest_proc, cls.rest = run_bake(cls.model_path, None, "fixture-rest")

    def test_the_mock_really_has_zero_width_boxes(self):
        """正控的前提：这条链的平移限位盒是零宽的（lo == hi == 0），否则它测的不是那件事。"""
        self.assertEqual(len(self.model["joints"]), 4, "样机的关节数变了")
        for joint in self.model["joints"]:
            self.assertEqual(list(joint["linear_lower_limit"]), [0.0, 0.0, 0.0],
                             "%s 的平移下限不是零宽：%s" % (joint["name"], joint["linear_lower_limit"]))
            self.assertEqual(list(joint["linear_upper_limit"]), [0.0, 0.0, 0.0],
                             "%s 的平移上限不是零宽：%s" % (joint["name"], joint["linear_upper_limit"]))

    def test_the_first_frame_is_the_zero_of_the_joint_frames(self):
        """仪器自证：起始帧上两体的关节帧重合，所以每个关节的 offset 必须逐位是 0。

        这一条把「零点定在静置而不是起始帧」和「刚体挂错了骨」这两类仪器错误挡在门外：
        前者会让起始帧就带着「起始姿态 != 静置」的差，后者会让差大得离谱。
        """
        start = self.posed[min(self.posed)]
        for item in joint_offsets(self.model, start, start):
            self.assertNotIn("reason", item, item.get("reason", ""))
            worst = max(abs(value) for value in item["offset"])
            self.assertLess(worst, START_FRAME_TOLERANCE,
                            "第 %d 帧（= 起始帧）关节 %r 的 offset 是 (%s)，不是 0：帧的零点定错了"
                            % (min(self.posed), item["joint"]["name"],
                               ", ".join("%.3f" % v for v in item["offset"])))

    def test_the_posed_start_leaves_every_joint_box(self):
        """★ 判据本体 ★：起始姿态 != 静置的那一跑，每个关节的两体都不许离开自己的限位盒。

        今天这条红：第 120 帧关节 'ジョイント0' 的越界量 47.953 单位（全程峰值 62.029 @ 118 帧）。
        """
        assert_inside_boxes(self, self.model, self.posed, "样机 chain-pinned：起始姿态转 180 度")

    def test_the_same_model_with_a_rest_start_stays_inside_its_boxes(self):
        """控制臂：同一份 PMX、同一份 profile、同一条判据、同一个余量，只把起始姿态换成静置。

        绿 ⇒ 红不是仪器和余量的性质，而是「起始姿态 != 静置」那一跑真的把链接两体拉开了。
        """
        result = assert_inside_boxes(self, self.model, self.rest, "样机 chain-pinned：起始姿态 = 静置")
        self.assertLess(result["worst"]["excess"], ALLOWANCE_RATIO * pmx_limits.scale_diagonal(self.model),
                        "控制臂自己就贴着余量：这条判据没有分辨力")


class RealAssetJointLimitTest(unittest.TestCase):
    """真资产臂：同一个量、同一份判据、同一个余量比例，量在真资产上。"""

    @classmethod
    def setUpClass(cls):
        cls.model_path = gt.require_miku()
        cls.motion = gt.require_lamb()
        cls.model = pmx_limits.read(cls.model_path)
        cls.posed_proc, cls.posed = run_bake(cls.model_path, cls.motion, "real-posed")
        cls.rest_proc, cls.rest = run_bake(cls.model_path, None, "real-rest")

    def test_the_real_asset_tail_leaves_its_boxes(self):
        """★ 判据本体 ★：真资产、真动作（7191 帧的动作取 0..120）。今天这条红。"""
        assert_inside_boxes(self, self.model, self.posed, "真资产 + lamb-long 0..120")

    def test_the_real_asset_with_a_rest_start_stays_inside_its_boxes(self):
        """控制臂：同一个模型、同一份 profile、同一份判据 —— 只是不喂动作（起点 = 静置）。"""
        assert_inside_boxes(self, self.model, self.rest, "真资产（不喂动作）")

    def test_a_joint_whose_asset_box_is_wide_is_not_flagged(self):
        """期望值是每个关节自己的限位盒，不是一条全局常数。

        同一次崩坏的那一帧上：13 个零宽限位的尾巴关节越界 20..215 单位，
        而资产里限位是 ±200 的那一颗的实际相对平移只有几个单位 ⇒ 它不越界。
        如果判据改用了一条常数（或把所有关节都按最紧的那个盒判），这一条会跟着红。
        """
        allowance = ALLOWANCE_RATIO * pmx_limits.scale_diagonal(self.model)
        wide = [joint for joint in self.model["joints"] if joint["linear_upper_limit"][0] >= 200.0]
        self.assertTrue(wide, "资产里没有宽限位的关节了（这一条控制臂的前提）")
        start = self.posed[min(self.posed)]
        frame = 120 if 120 in self.posed else max(self.posed)
        measured = joint_offsets(self.model, start, self.posed[frame])
        flagged_by_own_box = len([item for item in measured
                                  if "excess" in item and item["excess"] > allowance])
        self.assertGreater(flagged_by_own_box, 0,
                           "第 %d 帧上一个关节都没越界，那这条控制臂证明不了「按每个关节自己的盒判」" % frame)
        for joint in wide:
            item = dict([entry for entry in measured if entry.get("joint") is joint][0], frame=frame)
            self.assertNotIn("reason", item, item.get("reason", ""))
            self.assertLess(item["excess"], allowance,
                            "宽限位关节 %r 反而越界了 %.3f 单位：%s"
                            % (joint["name"], item["excess"], describe(self.model, item, allowance)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
