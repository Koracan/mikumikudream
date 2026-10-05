#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""关节限位守卫：每个关节连接的两颗刚体，都不许离开它自己的限位盒。

两条判据，期望值都来自资产（PMX 的关节段与刚体段），被测值都是产品写出的每帧骨世界矩阵
（bake --ground-truth）：

  (1) **资产口径的盒**：帧锚在资产的静置数据上 —— frame_a = 刚体 A 的静置变换^-1 * J_rest、
      frame_b = 刚体 B 的静置变换^-1 * J_rest（J_rest = 关节在模型空间的静置 origin/orientation），
      判两体在 A 的关节系里的相对平移落在 lo..hi 内。这是引擎真正执行的那条约束（修好关节帧的
      产品就是这么建帧的，与 saba 的 CreateJoint 一致），所以它必须被看着 —— 它也不是自证：
      修之前它在真资产上是 102.404 单位 @しっぽ２（修好之后 0.309）。
  (2) **与 frame 无关的分离量**：t_rel(f) = (W_A(f)^-1 * W_B(f)).origin，也就是「在 A 自己的
      坐标系里，B 的相对平移」，与同一条关节**第一帧**的 t_rel 比。它不用任何关节 frame、不用
      Bullet 的任何约定，只问「这两颗体的相对位置变了多少」。

**上一版为什么是错的**（后来的人会踩同一个坑，所以写在这里）：上一版把两个帧都锚在「建世界那一刻
的世界点 J」上（frame_x = 体在起始帧的位姿^-1 * J），于是量里多出一项「两体的相对转角 × 常力臂
t_fb」—— 零宽限位盒只约束相对平移，那一项让判据量的是「这一对相对 J 转了多少」，而不是「盒子被
违反了多少」。修好关节帧的引擎改用资产口径（帧锚在刚体的静置变换上），所以旧口径在**修好之后**
依然红（真资产 4.040 单位、样机 6.063 单位，全是那一项）。现在 (1) 用资产口径、(2) 干脆不用 frame。

**这两条只判 34 个关节，另外 35 个当前判不了**（不是跳过，是判不了）：

  产品只把 mode 1（physics）刚体的**位置**写回骨；mode 2（physics-and-bone）只写**旋转**，
  模式 0（follow-bone）的位置由骨决定（见 src/physics/bullet_physics_stepper.cpp 的 end_frame）。
  所以「两体在关节坐标系里的相对平移」只在**两颗刚体都是 mode 0/1** 时等于约束的平移差：只要一边是
  mode 2，产物里就没有它的位置，从骨矩阵反推出的体位置是「FK 位置 × 物理旋转」。拿产品的
  physics_probe（逐帧真实刚体位姿）当真值比一遍：mode 0/1 的关节重建误差 0.000001 单位，含 mode 2
  的关节最大 3.210 单位（しっぽ吊：真实平移差 (0.000, 2.074, 2.450)，骨重建给出 (0.000, 0.000, 0.000)）
  —— 误差与真值同量级。把那些关节也拉进来判，判的是仪器自己的重建误差，不是产品的越界。

  用例里的清单自证：**可判的关节 + 判不了的关节 = 全部关节**（可判的那批必须量到 帧数 × 可判关节数
  个样本），判不了的那批在用例输出里点名列出并写明理由。那 35 个关节的**角限位盒**由
  tests/test_73_mode2_angular_guard.py 看着（旋转对所有模式都精确）。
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
#:   * 修好关节帧的那一跑上的最坏：(1) 真资产 0.309 / 样机 **0.529991**；(2) 真资产 0.4994 /
#:     样机 **0.085023** —— 余量 1.0 对它们有 1.9 倍与 11 倍余量（样机那个盒残差是最紧的一处）。
#:   * **重锚（预滚默认落地）**：上面样机那两个数原来记的是 0.853 / 0.8387。profile 的默认预滚现在是
#:     混合 20 + 保持 200 步，样机这一跑（不给覆写）因此从**已经沉下来的**世界开始：实测 121 帧 × 4
#:     个关节的盒残差最坏 0.529991（第 11 帧）、分离量最坏 0.085023（同一帧）。逐项对照（本文件重测，
#:     预滚关闭 = 显式 --preroll 0,0）：盒 0.853270 → 0.529991、分离量 0.826358 → 0.085023。
#:     分离量掉得最多，因为它量的是「相对第一帧」的变化，而第一帧现在已经是沉下来的姿态；两者都是
#:     变松，余量 1.0 一个字没动。转记的 0.8387 在本树上复现不出来（关闭预滚时我量到 0.826358）——
#:     以本文件打印的数为准。
#:   * 崩坏那一跑的最坏：(1) 真资产 102.404 / 样机 61.556；(2) 105.4530 / 62.6065 —— 余量是它的
#:     1/100 与 1/60。也就是说这条判据的分辨力是「1 个单位 +」量级，判的是解体。
#:   * **重锚（隐式地面）**：世界现在有一个 y=0 的静态平面（不在任何 PMX 里，见
#:     physics/bullet_physics_stepper.cpp 的 build_ground）。它对这条判据的**其余**臂一个字没动
#:     （静置臂、真资产臂都还在 1.0 以内），只动了样机 posed 那一臂 —— 那一臂的起始姿态把整条链绕 X
#:     转 180 度，四颗刚体（y = 2.75 / 2.25 / 1.75 / 1.25）因此都在 y<0，地面把它们托住、关节被顶开：
#:     实测盒最坏 1.846（157/484 个样本）、分离量最坏 4.218（174/484），第一帧 1.270。
#:     没有地面时同一跑是 0.530 / 0.085 / 0.455。所以那一臂单独用 POSED_FIXTURE_ALLOWANCE。
ALLOWANCE_UNITS = 1.0

#: 样机 posed 那一臂的余量（只有它用）。6.0 的理由：地面托住链之后实测最坏盒 1.846 / 分离量 4.218
#: （1.42 倍余量），而崩坏那一跑是 61.556 / 62.6065 —— 这条线离解体还有 10 倍，判的仍然是解体，
#: 不是「地面顶开链」这种量级。别的臂一个数都没动（它们仍然用 1.0）。
POSED_FIXTURE_ALLOWANCE = 6.0

#: 控制臂必须离余量这么远（比例）：余量不许贴着「已知好的那一跑」定。
CONTROL_MARGIN = 0.6

#: 刚体模式字节：0 = follow-bone，1 = physics，2 = physics-and-bone。
MEASURABLE_MODES = (0, 1)

#: 静置那一跑第 0 帧的骨世界矩阵相对骨架静置的允许偏差（仪器自证用，MMD 单位）。
REST_SELF_CHECK = 0.01

TMP = os.path.join(ROOT, "build", "test-tmp", "t72-joint-limit-guard")
IDENTITY = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


def run_bake(model, motion, tag, end=END, preroll=None):
    """跑一次 bake 并取回逐帧骨世界矩阵（--ground-truth）。motion=None = 静置姿态。

    preroll="<blend>,<hold>" 时走**显式覆写**；不给时吃 profile 的默认值（现在就是混合 20 + 保持 200）。
    """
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
                          cwd=ROOT, timeout=1800)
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
    """静置朝向 -> 旋转矩阵。轴向合成按产品的约定（先 Z、再 X、再 Y 作用到向量上）。"""
    cx, sx = math.cos(euler[0]), math.sin(euler[0])
    cy, sy = math.cos(euler[1]), math.sin(euler[1])
    cz, sz = math.cos(euler[2]), math.sin(euler[2])
    rx = ((1, 0, 0), (0, cx, -sx), (0, sx, cx))
    ry = ((cy, 0, sy), (0, 1, 0), (-sy, 0, cy))
    rz = ((cz, -sz, 0), (sz, cz, 0), (0, 0, 1))
    return matrix_product(matrix_product(ry, rx), rz)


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


def unmeasurable_reason(model, joint):
    """这条关节为什么当前判不了平移口径（判得了就返回 None）。"""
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
    """一条关节在这一帧上的两条量：期望盒、被测值、越界量。判不了的写明理由。"""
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


def measure(model, frames, allowance=ALLOWANCE_UNITS):
    """逐帧逐关节量一遍：可判的关节两条量都算，判不了的点名列出。

    allowance 只决定「哪些样本算越界」（默认模块级的 1.0 单位；样机 posed 那一臂传它自己的余量）。
    """
    reference = bone_reference(model)
    first = frames[min(frames)]
    result = {"frames": len(frames), "first": min(frames), "measured": 0,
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
                if excess > allowance:
                    result["violations"][key].append(dict(item, frame=frame, kind=key, excess=excess))
            if frame == min(frames):
                previous = result["first_frame"]
                if previous is None or item["excess"] > previous["excess"]:
                    result["first_frame"] = dict(item, frame=frame, kind="box", excess=item["excess"])
    for key in result["violations"]:
        result["violations"][key].sort(key=lambda entry: -entry["excess"])
    return result


def describe(model, entry, allowance=ALLOWANCE_UNITS):
    joint = entry["joint"]
    head = ("joint %r (body %s -> %s, modes %s), frame %d: "
            % (joint["name"], entry["body_a"], entry["body_b"], entry["modes"], entry["frame"]))
    if entry["kind"] == "separation":
        return (head + "the relative translation of the two bodies in A's frame is (%s) on the first "
                "frame and (%s) on this frame: separation %.4f units (allowance %.3f, from asset %s)"
                % (", ".join("%.4f" % v for v in entry["separation_zero"]),
                   ", ".join("%.4f" % v for v in entry["separation_now"]), entry["excess"],
                   allowance, model["path"]))
    return (head + "expected translation range [%s] .. [%s] (allowance %.3f units, from asset %s), "
            "measured relative translation = (%s), out of range by %.3f units"
            % (", ".join("%.3f" % v for v in entry["lower"]), ", ".join("%.3f" % v for v in entry["upper"]),
               allowance, model["path"], ", ".join("%.3f" % v for v in entry["value"]), entry["excess"]))


def assert_criterion(case, model, frames, label, allowance=ALLOWANCE_UNITS):
    """★ 判据本体 ★：两条一起判；可判的关节一个都不许漏，判不了的必须点名说清。

    allowance 默认是模块级的 ALLOWANCE_UNITS（1.0 单位）。只有样机 posed 那一臂传另一个数：世界现在有
    一个 y=0 的隐式地面，而那个样机的起始姿态把整条链绕 X 转 180 度 ⇒ 四颗刚体都在 y<0，地面把它们
    托住、关节因此被顶开（见 POSED_FIXTURE_ALLOWANCE）。
    """
    result = measure(model, frames, allowance=allowance)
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
                        % (label, first["excess"], describe(model, first, allowance)))
        print("[T72] %s: worst out-of-range on the first frame (the starting pose itself) %.3f units "
              "(allowance %.3f); %d judgeable joints"
              % (label, first["excess"], allowance, judged))
    for kind, title in (("box", "(1) the box in the asset's terms"),
                           ("separation", "(2) the frame-independent separation")):
        worst = result["worst"][kind]
        if worst is None:
            continue
        print("[T72] %s: %s allowance %.3f units; %d frames x %d joints = %d samples; %d out of range; "
              "worst %.3f units: %s"
              % (label, title, allowance, result["frames"], judged, result["measured"],
                 len(result["violations"][kind]), worst["excess"], describe(model, worst, allowance)))
    failures = []
    for kind, title in (("box", "(1) the box in the asset's terms"),
                           ("separation", "(2) the frame-independent separation")):
        if result["violations"][kind]:
            failures.append("%s: %d samples out of range (allowance %.3f units). Worst 5:\n%s"
                            % (title, len(result["violations"][kind]), allowance,
                               "\n".join("  " + describe(model, entry, allowance)
                                         for entry in result["violations"][kind][:5])))
    if failures:   # 两条一起报：只报先撞上的那一条会把另一条藏起来
        case.fail("%s:\n%s" % (label, "\n".join(failures)))
    return result


def assert_control_arm(case, model, frames, label, allowance=ALLOWANCE_UNITS):
    """控制臂：绿之外还要离余量有距离，否则余量是贴着「已知好的那一跑」定的。"""
    result = assert_criterion(case, model, frames, label, allowance=allowance)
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
    """样机臂：不依赖 .dsh/，也不需要 Qt（CLI 的 bake）。"""

    @classmethod
    def setUpClass(cls):
        cls.model_path = FIXTURE + ".pmx"
        cls.model = pmx_limits.read(cls.model_path)
        cls.posed_proc, cls.posed = run_bake(cls.model_path, FIXTURE + ".vmd", "fixture-posed")
        cls.rest_proc, cls.rest = run_bake(cls.model_path, None, "fixture-rest")

    def test_the_mock_really_has_zero_width_boxes(self):
        """正控的前提：这条链的平移限位盒是零宽的（lo == hi == 0），否则它测的不是那件事。"""
        self.assertEqual(len(self.model["joints"]), 4, "the joint count of the sample changed")
        for joint in self.model["joints"]:
            self.assertEqual(list(joint["linear_lower_limit"]), [0.0, 0.0, 0.0],
                             "the lower translation limit of %s is not zero-width: %s"
                             % (joint["name"], joint["linear_lower_limit"]))
            self.assertEqual(list(joint["linear_upper_limit"]), [0.0, 0.0, 0.0],
                             "the upper translation limit of %s is not zero-width: %s"
                             % (joint["name"], joint["linear_upper_limit"]))

    def test_every_joint_of_the_mock_is_measurable(self):
        """样机的两体都是模式 0/1，所以四个关节全部可判 —— 一个都不许被「判不了」吞掉。"""
        self.assertGreater(len(self.model["joints"]), 0, "the sample has no joints")
        for joint in self.model["joints"]:
            self.assertIsNone(unmeasurable_reason(self.model, joint),
                              "%s: the rigid body modes of the sample are not 0/1, the translation "
                              "reading is not defined on it" % joint["name"])
        result = measure(self.model, self.posed)
        self.assertEqual(result["excluded"], [], "the sample must not have joints that cannot be judged")
        self.assertEqual(result["measured"], len(self.posed) * len(self.model["joints"]),
                         "the sample count of the sample must equal the frame count x the joint count")

    def test_the_joint_frames_are_the_assets_rest_data(self):
        """仪器自证：不喂动作的那一跑第 0 帧，**物理写不到的那批骨**的世界矩阵必须正好是骨架静置。

        它一次挡住两类仪器错误：「骨世界矩阵不是世界矩阵」（局部原点当成世界的）与
        「把起始姿态当作静置」（那样这条自证在带姿态的那一跑上会大得离谱）。

        起始帧自己也推进 N 个子步：本样机的 ピン0..ピン3 各自宿主一颗模式 1 刚体（正是这批骨的
        宿主，链上再没有别的骨），所以它们在起始帧上已经离开静置（实测逐节变大，最坏 0.040631
        单位在 ピン2 上）—— 那不是零点定错了，是这一帧真的跑了物理。判据因此分成两半：
        物理写不到的骨必须逐位是静置，被物理写的那批**必须已经动过**（动了才说明
        「起始帧也推进」真的落到了产物里）。
        """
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
        """★ 判据本体 ★：起始姿态 != 静置的那一跑，每个关节的两体都不许离开自己的限位盒。

        反证（关节帧建错时）：(1) 61.556 单位、(2) 62.6065 单位，都在第 118 帧的 'ジョイント0' 上。

        重锚（隐式地面）：这一臂的起始姿态把整条链绕 X 转 180 度，四颗刚体因此都在 y<0 —— 世界现在有
        一个 y=0 的静态平面，它把链托住、关节被顶开（实测盒 1.846、分离量 4.218、第一帧 1.270；没有
        地面时是 0.530 / 0.085 / 0.455）。所以这一臂的余量单独取 POSED_FIXTURE_ALLOWANCE（6.0），
        它离崩坏那一跑（61.556 / 62.6065）还有 10 倍 —— 判的仍然是解体。
        """
        assert_criterion(self, self.model, self.posed, "sample chain-pinned: the starting pose is turned 180 degrees",
                         allowance=POSED_FIXTURE_ALLOWANCE)

    def test_the_same_model_with_a_rest_start_stays_inside_its_boxes(self):
        """控制臂：同一份 PMX、同一份 profile、同一条判据、同一个余量，只把起始姿态换成静置。

        绿 ⇒ 红不是仪器和余量的性质，而是「起始姿态 != 静置」那一跑真的把链接两体拉开了。
        """
        assert_control_arm(self, self.model, self.rest, "sample chain-pinned: the starting pose = rest")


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
        assert_criterion(self, self.model, self.posed, "the real asset + lamb-long 0..120")

    def test_the_real_asset_with_a_rest_start_stays_inside_its_boxes(self):
        """控制臂：同一个模型、同一份 profile、同一份判据 —— 只是不喂动作（起点 = 静置）。"""
        assert_control_arm(self, self.model, self.rest, "the real asset (no motion fed)")

    def test_the_family_stays_green_with_both_preroll_lengths_overridden_to_zero(self):
        """★ 关节 frame 不依赖世界种子 ★：把预滚两段都**显式覆写成 0** 再跑一遍，这一族仍然绿。

        为什么要单独跑这一条：预滚把世界种子放在**建模静置态**之后，而旧的「按建世界那一刻的刚体
        世界变换反推 frame」写法在种子处会**碰巧**给出正确答案（种子处刚体世界变换 = 刚体静置变换）
        —— 于是「预滚让崩坏消失」可能只是巧合，不是修复。把两段都设成 0（世界仍然建在起始帧的姿态上，
        与修好之前那条路只差种子）再判一遍：绿，才说明 frame 是从**资产的静置变换**构造的。

        两跑对照（同一个量、同一份判据、同一个余量）：预滚 20,200 那一跑与 0,0 那一跑都必须绿。
        """
        proc_zero, zero = run_bake(self.model_path, self.motion, "real-posed-preroll-zero", preroll="0,0")
        proc_on, on = run_bake(self.model_path, self.motion, "real-posed-preroll-on", preroll="20,200")
        zero_result = assert_criterion(self, self.model, zero,
                                         "the real asset + lamb-long 0..120 (--preroll 0,0)")
        on_result = assert_criterion(self, self.model, on,
                                     "the real asset + lamb-long 0..120 (--preroll 20,200)")
        print("[T72] the two runs side by side: --preroll 0,0 box worst %.4f / separation worst %.4f; "
              "--preroll 20,200 box worst %.4f / separation worst %.4f (allowance %.2f units)"
              % (zero_result["worst"]["box"]["excess"], zero_result["worst"]["separation"]["excess"],
                 on_result["worst"]["box"]["excess"], on_result["worst"]["separation"]["excess"],
                 ALLOWANCE_UNITS))

    def test_the_unmeasurable_joints_are_exactly_the_mode2_ones(self):
        """判不了的必须正好是「含 mode 2」那批，而且要在输出里点名 —— 判不了不等于跳过。

        真资产 69 个关节：34 个两体都是模式 0/1（可判）、35 个含 mode 2（当前判不了位移，
        由 tests/test_73_mode2_angular_guard.py 从角限位盒那边看着）。
        """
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
