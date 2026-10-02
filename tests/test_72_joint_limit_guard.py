#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""关节限位守卫：每个关节连接的两颗刚体，都不许离开它自己的限位盒。

三条判据，期望值都来自资产（PMX 的关节段与刚体段），被测值都是产品写出的每帧骨世界矩阵
（bake --ground-truth）。三条在同一个模型、同一份 profile、同一段时间上一起量：

  (1) **资产口径的盒**：帧锚在资产的静置数据上 —— frame_a = 刚体 A 的静置变换^-1 * J_rest、
      frame_b = 刚体 B 的静置变换^-1 * J_rest（J_rest = 关节在模型空间的静置 origin/orientation），
      判两体在 A 的关节系里的相对平移落在 lo..hi 内。这是引擎真正执行的那条约束（修好关节帧的
      产品就是这么建帧的，与 saba 的 CreateJoint 一致），所以它必须被看着 —— 它也不是自证：
      修之前它在真资产上是 102.4 单位 @しっぽ２（修好之后 0.309）。
  (2) **与 frame 无关的分离量**：t_rel(f) = (W_A(f)^-1 * W_B(f)).origin，也就是「在 A 自己的
      坐标系里，B 的相对平移」，与同一条关节**第一帧**的 t_rel 比。它不用任何关节 frame、不用
      Bullet 的任何约定，只问「这两颗体的相对位置变了多少」。
  (3) **角限位盒**：相对旋转的 XYZ 欧拉角（与 Bullet 的 btMatrix3x3::matrixToEulerXYZ 同一分解，
      6DOF 角限位逐轴判的就是它）vs angular_lower/upper_limit。

**上一版为什么是错的**（后来的人会踩同一个坑，所以写在这里）：上一版把两个帧都锚在「建世界那一刻
的世界点 J」上（frame_x = 体在起始帧的位姿^-1 * J），于是量里多出一项「两体的相对转角 × 常力臂
t_fb」—— 零宽限位盒只约束相对平移，那一项让判据量的是「这一对相对 J 转了多少」，而不是「盒子被
违反了多少」。修好关节帧的引擎改用资产口径（帧锚在刚体的静置变换上），所以旧口径在**修好之后**
依然红（真资产 4.040 单位、样机 6.063 单位，全是那一项）。现在 (1) 用资产口径、(2) 干脆不用 frame。

**口径按刚体模式分**（产品只把 mode 1 刚体的位置写回骨，mode 2 只写旋转，见
src/physics/bullet_physics_stepper.cpp 的 end_frame）：(1)(2) 只判两颗刚体都是 mode 0/1 的关节 ——
含 mode 2 的关节上「相对平移」在产物里没有定义（用 physics_probe 的真实刚体位姿比对：mode 0/1 的
重建误差 0.000001 单位，含 mode 2 的最大 3.210 单位）。那些关节由 (3) 判：旋转对所有模式都精确
（同一个比对里角口径与真实刚体位姿差 0.000000 rad）。每个关节**恰好**被一类判，两类量到的样本数
必须加起来等于 帧数 × 关节数（用例里的清单自证挡住「悄悄少判一类」）。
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

#: (1) 与 (2) 的余量（MMD 单位）。同一个数用在两条上，因为它们量的是同一件事的两种写法。
#: 取值理由（实测，两个模型 × 两个二进制，数字由本模块的用例打印出来）：
#:   * 已知好的一跑（起点 = 静置）上的最坏：(1) 真资产 0.308 / 样机 0.215；(2) 真资产 0.4956
#:     （左腰ベルト６ 第 11 帧）/ 样机 0.2286 —— 这是 10 次迭代的求解器留下的软约束余量。
#:   * 修好关节帧的那一跑（physics-fix 的二进制）上的最坏：(1) 0.309 / 0.853；(2) 0.4994 / 0.8387
#:     —— 余量 1.0 对它们有 1.2~3.2 倍余量（样机那 0.85 是最紧的一处，写在证据里）。
#:   * 崩坏那一跑的最坏：(1) 真资产 102.404 / 样机 61.556；(2) 105.4530 / 62.6065 —— 余量是它的
#:     1/100 与 1/60。也就是说这条判据的分辨力是「1 个单位 +」量级，判的是解体。
ALLOWANCE_UNITS = 1.0

#: (3) 的余量（度）。角度没有模型尺度可依，所以取绝对角，取值理由是实测量：
#:   * 已知好的一跑（起点 = 静置）上，含 mode 2 的关节最坏越界 5.464 度（真资产，しっぽ吊第 10 帧
#:     的暂态；物理修好后 5.580 度），所以余量取 15 度 = 它的 2.7 倍。
#:   * 崩坏那一跑：同一批关节最坏 178.344 度（修前）、75.053 度（关节帧修好之后）。
#:   * 两体都是 mode 0/1 的那些关节不在此列：它们已知好的一跑就 30.5 度（しっぽ１），
#:     本实现的旋转限位在那些关节上本来就不硬，所以它们由 (1)(2) 判。
ANGLE_ALLOWANCE_DEG = 15.0
ANGLE_ALLOWANCE = math.radians(ANGLE_ALLOWANCE_DEG)

#: 控制臂必须离余量这么远（比例）：余量不许贴着「已知好的那一跑」定。
CONTROL_MARGIN = 0.6

#: 刚体模式字节：0 = follow-bone，1 = physics，2 = physics-and-bone。
LINEAR_MODES = (0, 1)
ANGULAR_MODE = 2

#: 静置那一跑第 0 帧的骨世界矩阵相对骨架静置的允许偏差（仪器自证用，MMD 单位）。
REST_SELF_CHECK = 0.01

TMP = os.path.join(ROOT, "build", "test-tmp", "t72-joint-limit-guard")
IDENTITY = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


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


def rotate(rotation, point):
    return tuple(sum(rotation[i][k] * point[k] for k in range(3)) for i in range(3))


def euler_to_matrix(euler):
    """静置朝向 -> 旋转矩阵。轴向合成按产品的约定（先 Z、再 X、再 Y 作用到向量上）。"""
    cx, sx = math.cos(euler[0]), math.sin(euler[0])
    cy, sy = math.cos(euler[1]), math.sin(euler[1])
    cz, sz = math.cos(euler[2]), math.sin(euler[2])
    rx = ((1, 0, 0), (0, cx, -sx), (0, sx, cx))
    ry = ((cy, 0, sy), (0, 1, 0), (-sy, 0, cy))
    rz = ((cz, -sz, 0), (sz, cz, 0), (0, 0, 1))
    return matrix_product(matrix_product(ry, rx), rz)


def matrix_to_euler_xyz(matrix):
    """Bullet btMatrix3x3::matrixToEulerXYZ：6DOF 角限位逐轴判的就是这三个角。"""
    m02 = matrix[0][2]
    if m02 < 1.0:
        if m02 > -1.0:
            return (math.atan2(-matrix[1][2], matrix[2][2]), math.asin(m02),
                    math.atan2(-matrix[0][1], matrix[0][0]))
        return (0.0, -math.pi / 2.0, -math.atan2(matrix[1][0], matrix[1][1]))
    return (0.0, math.pi / 2.0, math.atan2(matrix[1][0], matrix[1][1]))


def displacement(reference, now):
    """E = W(now) * W(参考)^-1（3x3 部分与其平移）。参考是**骨架静置**。"""
    rotation = matrix_product(now[0], transposed(reference[0]))
    translation = tuple(now[1][i] - sum(rotation[i][k] * reference[1][k] for k in range(3)) for i in range(3))
    return rotation, translation


def apply(transform, point):
    rotation, translation = transform
    return tuple(sum(rotation[i][k] * point[k] for k in range(3)) + translation[i] for i in range(3))


def compose(outer, inner):
    """两个刚体变换相乘。"""
    return (matrix_product(outer[0], inner[0]),
            tuple(apply(outer, inner[1])[i] for i in range(3)))


def bone_reference(model):
    """骨架静置：每根骨的世界矩阵 = 资产里的世界原点 + 单位旋转（PMX 的骨没有静置朝向）。"""
    return {index: (IDENTITY, tuple(bone["origin"])) for index, bone in enumerate(model["bones"])}


def body_rest(model, index):
    """刚体的静置变换：PMX 刚体段写死的 position/orientation。"""
    body = model["rigid_bodies"][index]
    return (euler_to_matrix(body["orientation"]), tuple(body["position"]))


def judged_by(model, joint):
    """这条关节该用哪一类判：两体模式都在 0/1 -> 'box'（(1)(2)），有一边是 2 -> 'angle'（(3)）。"""
    bodies = model["rigid_bodies"]
    index_a, index_b = joint["rigid_body_a"], joint["rigid_body_b"]
    if index_a < 0 or index_b < 0 or index_a >= len(bodies) or index_b >= len(bodies):
        return "unknown"
    modes = (bodies[index_a]["mode"], bodies[index_b]["mode"])
    if ANGULAR_MODE in modes:
        return "angle"
    return "box" if all(mode in LINEAR_MODES for mode in modes) else "unknown"


def joint_state(model, joint, reference, rows, first_rows):
    """一条关节在这一帧上的三条量：期望盒、被测值、越界量。量不了的写明理由。"""
    bodies = model["rigid_bodies"]
    index_a, index_b = joint["rigid_body_a"], joint["rigid_body_b"]
    if index_a < 0 or index_b < 0 or index_a >= len(bodies) or index_b >= len(bodies):
        return {"joint": joint, "reason": "关节引用的刚体下标越界或为「无」"}
    bone_a, bone_b = bodies[index_a]["bone"], bodies[index_b]["bone"]
    if bone_a < 0 or bone_b < 0:
        return {"joint": joint, "reason": "刚体没有宿主骨，物理结果不会写回任何骨"}
    for rowset, why in ((reference, "静置骨矩阵"), (rows, "这一帧的骨矩阵"), (first_rows, "第一帧的骨矩阵")):
        if bone_a not in rowset or bone_b not in rowset:
            return {"joint": joint, "reason": "宿主骨不在%s里" % why}
    kind = judged_by(model, joint)
    if kind == "unknown":
        return {"joint": joint, "reason": "刚体模式不在 0/1/2 里，两类判据都不适用"}
    e_a = displacement(reference[bone_a], world_of(rows[bone_a]))
    e_b = displacement(reference[bone_b], world_of(rows[bone_b]))
    basis_a = matrix_product(e_a[0], euler_to_matrix(joint["orientation"]))
    origin = joint["origin"]
    difference = tuple(apply(e_b, origin)[i] - apply(e_a, origin)[i] for i in range(3))
    offset = rotate(transposed(basis_a), difference)
    common = {"joint": joint, "kind": kind, "modes": (bodies[index_a]["mode"], bodies[index_b]["mode"]),
              "body_a": bodies[index_a]["name"], "body_b": bodies[index_b]["name"], "offset": offset}
    if kind == "angle":
        basis_b = matrix_product(e_b[0], euler_to_matrix(joint["orientation"]))
        angles = matrix_to_euler_xyz(matrix_product(transposed(basis_a), basis_b))
        lower, upper = joint["angular_lower_limit"], joint["angular_upper_limit"]
        excess = max([0.0] + [lower[i] - angles[i] for i in range(3)] + [angles[i] - upper[i] for i in range(3)])
        return dict(common, value=angles, lower=lower, upper=upper, excess=excess, unit="度")
    lower, upper = joint["linear_lower_limit"], joint["linear_upper_limit"]
    excess = max([0.0] + [lower[i] - offset[i] for i in range(3)] + [offset[i] - upper[i] for i in range(3)])
    # (2) 与 frame 无关的分离量：A 的坐标系里两体的相对平移，与第一帧比
    def relative(now_rows):
        w_a = compose(displacement(reference[bone_a], world_of(now_rows[bone_a])), body_rest(model, index_a))
        w_b = compose(displacement(reference[bone_b], world_of(now_rows[bone_b])), body_rest(model, index_b))
        return rotate(transposed(w_a[0]), tuple(w_b[1][i] - w_a[1][i] for i in range(3)))
    separation_now = relative(rows)
    separation_zero = relative(first_rows)
    separation = math.dist(separation_now, separation_zero)
    return dict(common, value=offset, lower=lower, upper=upper, excess=excess, unit="单位",
                separation_now=separation_now, separation_zero=separation_zero,
                separation_excess=separation)


def allowances():
    return {"box": ALLOWANCE_UNITS, "separation": ALLOWANCE_UNITS, "angle": ANGLE_ALLOWANCE}


def measure(model, frames):
    """逐帧逐关节量一遍，按类别分开统计：((1) 盒 / (3) 角) 与 ((2) 分离)。"""
    limits = allowances()
    reference = bone_reference(model)
    first = frames[min(frames)]
    result = {"frames": len(frames), "first": min(frames),
              "measured": {"box": 0, "angle": 0},
              "worst": {"box": None, "angle": None, "separation": None},
              "violations": {"box": [], "angle": [], "separation": []},
              "unmeasured": [], "first_frame": None}
    for frame in sorted(frames):
        for item in [joint_state(model, joint, reference, frames[frame], first) for joint in model["joints"]]:
            if "reason" in item:
                result["unmeasured"].append((frame, item["joint"]["name"], item["reason"]))
                continue
            result["measured"][item["kind"]] += 1
            pairs = [("box", item["excess"])] if item["kind"] == "box" else [("angle", item["excess"])]
            if item["kind"] == "box":
                pairs.append(("separation", item["separation_excess"]))
            for key, excess in pairs:
                worst = result["worst"][key]
                if worst is None or excess > worst["excess"]:
                    result["worst"][key] = dict(item, frame=frame, kind=key, excess=excess)
                if excess > limits[key]:
                    result["violations"][key].append(dict(item, frame=frame, kind=key, excess=excess))
                if frame == min(frames) and key == "box":
                    previous = result["first_frame"]
                    if previous is None or excess > previous["excess"]:
                        result["first_frame"] = dict(item, frame=frame, kind=key, excess=excess)
    for key in result["violations"]:
        result["violations"][key].sort(key=lambda entry: -entry["excess"])
    return result


def describe(model, entry):
    joint = entry["joint"]
    head = ("关节 %r（刚体 %s -> %s，模式 %s）第 %d 帧："
            % (joint["name"], entry["body_a"], entry["body_b"], entry["modes"], entry["frame"]))
    if entry["kind"] == "angle":
        return (head + "期望角区间 [%s] .. [%s] 度（余量 %.1f 度，来自资产 %s），实际相对旋转 = (%s) 度，"
                "越界 %.3f 度"
                % (", ".join("%.2f" % math.degrees(v) for v in entry["lower"]),
                   ", ".join("%.2f" % math.degrees(v) for v in entry["upper"]), ANGLE_ALLOWANCE_DEG,
                   model["path"], ", ".join("%.2f" % math.degrees(v) for v in entry["value"]),
                   math.degrees(entry["excess"])))
    if entry["kind"] == "separation":
        return (head + "第一帧时两体在 A 的坐标系里的相对平移是 (%s)，这一帧是 (%s)：分离量 %.4f 单位"
                "（余量 %.3f，来自资产 %s）"
                % (", ".join("%.4f" % v for v in entry["separation_zero"]),
                   ", ".join("%.4f" % v for v in entry["separation_now"]), entry["excess"],
                   ALLOWANCE_UNITS, model["path"]))
    return (head + "期望平移区间 [%s] .. [%s]（余量 %.3f 单位，来自资产 %s），实际相对平移 = (%s)，"
            "越界 %.3f 单位"
            % (", ".join("%.3f" % v for v in entry["lower"]), ", ".join("%.3f" % v for v in entry["upper"]),
               ALLOWANCE_UNITS, model["path"], ", ".join("%.3f" % v for v in entry["value"]), entry["excess"]))


def assert_criterion(case, model, frames, label):
    """★ 判据本体 ★：三条一起判，两条口径各判它该判的那批关节，清点必须对得上。"""
    result = measure(model, frames)
    joints = len(model["joints"])
    case.assertEqual(result["unmeasured"], [],
                     "%s：有 %d 个关节量不了 —— 量不了的关节不许被当成「没越界」：%s"
                     % (label, len(result["unmeasured"]), result["unmeasured"][:4]))
    for kind in ("box", "angle"):
        expected = len([joint for joint in model["joints"] if judged_by(model, joint) == kind])
        case.assertEqual(result["measured"][kind], result["frames"] * expected,
                         "%s：%s 类判到 %d 个样本，按资产（%d 个关节）应当是 %d 个 —— 清点对不上"
                         % (label, kind, result["measured"][kind], expected, result["frames"] * expected))
    case.assertEqual(sum(result["measured"].values()), result["frames"] * joints,
                     "%s：两类加起来 %s 个样本，应当是 %d 个（帧数 × 关节数）"
                     % (label, result["measured"], result["frames"] * joints))
    first = result["first_frame"]
    if first is not None:
        case.assertLess(first["excess"], ALLOWANCE_UNITS,
                        "%s：第一帧就有 %.3f 单位的越界 —— 起始姿态本身不是违例，判据把它自己算进去了：%s"
                        % (label, first["excess"], describe(model, first)))
        print("[T72] %s：第一帧（起始姿态本身）最坏越界 %.3f 单位（余量 %.3f）"
              % (label, first["excess"], ALLOWANCE_UNITS))
    for kind, title in (("box", "(1) 资产口径的盒"), ("separation", "(2) 与 frame 无关的分离量"),
                        ("angle", "(3) 角限位盒")):
        worst = result["worst"][kind]
        if worst is None:
            continue
        allowance = ANGLE_ALLOWANCE if kind == "angle" else ALLOWANCE_UNITS
        print("[T72] %s：%s 余量 %s；%d 帧 × %d 个关节 = %d 个样本；越界 %d 个；最坏 %s：%s"
              % (label, title, "%.2f 度" % ANGLE_ALLOWANCE_DEG if kind == "angle" else "%.3f 单位" % allowance,
                 result["frames"], len([j for j in model["joints"] if judged_by(model, j) ==
                                        ("angle" if kind == "angle" else "box")]),
                 result["measured"]["box" if kind != "angle" else "angle"],
                 len(result["violations"][kind]),
                 "%.3f 度" % math.degrees(worst["excess"]) if kind == "angle"
                 else "%.3f 单位" % worst["excess"], describe(model, worst)))
    failures = []
    for kind, title in (("box", "(1) 资产口径的盒"), ("separation", "(2) 与 frame 无关的分离量"),
                        ("angle", "(3) 角限位盒")):
        if result["violations"][kind]:
            allowance = ANGLE_ALLOWANCE if kind == "angle" else ALLOWANCE_UNITS
            failures.append("%s：%d 个样本越界（余量 %s）。最坏 5 条：\n%s"
                            % (title, len(result["violations"][kind]),
                               "%.2f 度" % math.degrees(allowance) if kind == "angle"
                               else "%.3f 单位" % allowance,
                               "\n".join("  " + describe(model, entry)
                                         for entry in result["violations"][kind][:5])))
    if failures:   # 三条一起报：只报先撞上的那一条会把另外两条藏起来
        case.fail("%s：\n%s" % (label, "\n".join(failures)))
    return result


def assert_control_arm(case, model, frames, label):
    """控制臂：绿之外还要离余量有距离，否则余量是贴着「已知好的那一跑」定的。"""
    result = assert_criterion(case, model, frames, label)
    for kind in ("box", "separation", "angle"):
        worst = result["worst"][kind]
        if worst is None:
            continue
        allowance = ANGLE_ALLOWANCE if kind == "angle" else ALLOWANCE_UNITS
        case.assertLess(worst["excess"], CONTROL_MARGIN * allowance,
                        "%s：控制臂自己就贴着 %s 的余量（%.4f 对 %.4f）—— 这条判据没有分辨力"
                        % (label, kind, worst["excess"], allowance))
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

    def test_every_joint_of_the_mock_is_judged_by_its_own_box(self):
        """样机的两体都是模式 0/1，所以四个关节全部走 (1)(2)，角口径一个都不判。

        这是「口径按资产自己写的模式分」的清单自证：一个关节都不许漏判到角口径上去。
        """
        self.assertGreater(len(self.model["joints"]), 0, "样机没有关节")
        for joint in self.model["joints"]:
            self.assertEqual(judged_by(self.model, joint), "box",
                             "%s：样机的刚体模式不是 0/1，平移口径在它上面没有定义" % joint["name"])
        result = measure(self.model, self.posed)
        self.assertEqual(result["measured"]["angle"], 0, "样机不该有角口径的样本")

    def test_the_joint_frames_are_the_assets_rest_data(self):
        """仪器自证：不喂动作的那一跑第 0 帧，骨世界矩阵必须正好是骨架静置。

        它一次挡住两类仪器错误：「骨世界矩阵不是世界矩阵」（局部原点当成世界的）与
        「把起始姿态当作静置」（那样这条自证在带姿态的那一跑上会大得离谱）。
        """
        frames = self.rest
        rows = frames[min(frames)]
        worst = (0.0, "")
        for index, bone in enumerate(self.model["bones"]):
            if index not in rows:
                continue
            rotation, translation = world_of(rows[index])
            deviation = max(max(abs(rotation[r][c] - IDENTITY[r][c]) for r in range(3) for c in range(3)),
                            max(abs(translation[k] - bone["origin"][k]) for k in range(3)))
            if deviation > worst[0]:
                worst = (deviation, bone["name"])
        self.assertLess(worst[0], REST_SELF_CHECK,
                        "静置那一跑第 0 帧的骨 %r 不是骨架静置（偏差 %.6f）：读侧或零点定错了"
                        % (worst[1], worst[0]))

    def test_the_posed_start_leaves_every_joint_box(self):
        """★ 判据本体 ★：起始姿态 != 静置的那一跑，每个关节的两体都不许离开自己的限位盒。

        今天这条红：(1) 61.556 单位、(2) 62.6065 单位，都在第 118 帧的 'ジョイント0' 上。
        """
        assert_criterion(self, self.model, self.posed, "样机 chain-pinned：起始姿态转 180 度")

    def test_the_same_model_with_a_rest_start_stays_inside_its_boxes(self):
        """控制臂：同一份 PMX、同一份 profile、同一条判据、同一个余量，只把起始姿态换成静置。

        绿 ⇒ 红不是仪器和余量的性质，而是「起始姿态 != 静置」那一跑真的把链接两体拉开了。
        """
        assert_control_arm(self, self.model, self.rest, "样机 chain-pinned：起始姿态 = 静置")


class RealAssetJointLimitTest(unittest.TestCase):
    """真资产臂：同一个量、同一份判据、同一个余量，量在真资产上。"""

    @classmethod
    def setUpClass(cls):
        cls.model_path = gt.require_miku()
        cls.motion = gt.require_lamb()
        cls.model = pmx_limits.read(cls.model_path)
        cls.posed_proc, cls.posed = run_bake(cls.model_path, cls.motion, "real-posed")
        cls.rest_proc, cls.rest = run_bake(cls.model_path, None, "real-rest")

    def test_the_real_asset_tail_leaves_its_boxes(self):
        """★ 判据本体 ★：真资产、真动作（7191 帧的动作取 0..120）。今天这条红。"""
        assert_criterion(self, self.model, self.posed, "真资产 + lamb-long 0..120")

    def test_the_real_asset_with_a_rest_start_stays_inside_its_boxes(self):
        """控制臂：同一个模型、同一份 profile、同一份判据 —— 只是不喂动作（起点 = 静置）。"""
        assert_control_arm(self, self.model, self.rest, "真资产（不喂动作）")

    def test_the_two_kinds_split_exactly_by_the_assets_own_modes(self):
        """口径不是一条全局常数，而是每个关节按资产自己写的刚体模式分：清单必须两向都对得上。

        真资产 69 个关节：34 个两体都是模式 0/1（走 (1)(2)）、35 个含 mode 2（走 (3)）。
        如果哪天有人把某一类悄悄换成「不判」，或者把两类合成一条，这一条会红。
        """
        counts = {"box": 0, "angle": 0}
        for joint in self.model["joints"]:
            kind = judged_by(self.model, joint)
            self.assertIn(kind, counts, "关节 %r 的模式不在 0/1/2 里" % joint["name"])
            counts[kind] += 1
        self.assertGreater(counts["box"], 0, "一个模式 0/1 的关节都没有，(1)(2) 空转")
        self.assertGreater(counts["angle"], 0, "一个含 mode 2 的关节都没有，(3) 空转")
        result = measure(self.model, self.posed)
        for kind in ("box", "angle"):
            self.assertEqual(result["measured"][kind], len(self.posed) * counts[kind],
                             "%s 类判到的样本数与「按模式分出来的关节数」对不上" % kind)
        frame = 120 if 120 in self.posed else max(self.posed)
        reference = bone_reference(self.model)
        states = {item["joint"]["name"]: item
                  for item in (joint_state(self.model, joint, reference, self.posed[frame], self.posed[min(self.posed)])
                               for joint in self.model["joints"])}
        wide = [joint for joint in self.model["joints"] if joint["linear_upper_limit"][0] >= 200.0]
        self.assertTrue(wide, "资产里没有宽限位的关节了（这一条控制臂的前提）")
        for joint in wide:
            self.assertEqual(states[joint["name"]].get("kind"), "angle",
                             "宽限位关节 %r（平移 +/-200）应当是角口径判的（它的一边是 mode 2），"
                             "但它进了平移口径：%s" % (joint["name"], states[joint["name"]]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
