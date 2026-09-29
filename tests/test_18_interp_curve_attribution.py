#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 18：VMD 插值曲线的**归属** —— 区间的曲线属于**右端点（目标键）**，不是左端点。

测试缝照旧只有 CLI（plan §7）：这里自己造一份 2 键的 VMD（写进 build/test-tmp/t18），
喂给 `dump_bones`，断言中间帧的旋转/平移**等于右键曲线**、且**不等于左键曲线**。

为什么这不是「快照我们自己的实现」：
  * 期望值由本测试自己用**独立的二分实现**从曲线的 8 位量化控制点算出来，不调我们任何代码；
  * 「曲线属于右端点」这条语义的锚点是**真实 MMD 的逐帧 oracle**（证据链与数字见
    .scratch/cli-bake-pipeline/issues/18-vmd-interp-curve-attribution.md）：
    右ひじ 逐帧局部旋转在「右键 + slerp」下最大 0.0201°，在「左键 + slerp」下最大 78.49°。
  所以有人把归属改回左键时，下面两条断言会真的失败（这就是本票要的反证）。

第 3 条用例需要仓库外的真实数据（.dsh/ground/**），缺失时 **skip 并打印理由**（ADR-0005：
第三方模型资产不进仓库），绝不静默变成绿。
"""
import json
import math
import os
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
TMP = os.path.join(ROOT, "build", "test-tmp", "t18")
FIXTURE_PMX = os.path.join(ROOT, "assets", "fixtures", "single-body-drop.pmx")
ROOT_BONE = "全ての親"          # single-body-drop.pmx 的根骨，origin (0,0,0)，parent -1

DEFAULT_CURVE = (20, 20, 107, 107)      # 线性（x1=20/127, y1=20/127, ...）
SHARP_CURVE = (110, 10, 120, 120)       # 强非线性，和默认曲线在 t=0.5 上差得很远

if os.path.dirname(os.path.abspath(__file__)) not in sys.path:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# ★ 票 51 ★ 这里原来有 import ground_truth as gt + ORACLE_REL / MODEL_REL / MOTION_REL，指向
# .dsh/ground/{oracle/oracle.jsonl, 那份第三方模型见证/那份第三方模型见证, 那份第三方动作见证}（第三方派生真值 + 第三方模型/动作）。
# 按用户 2026-09-29 的决定清掉 —— 见文件末尾 RealOracleTest 那一段的登记。



# --------------------------------------------------------------- 独立参考实现

def cubic(p1, p2, s):
    it = 1.0 - s
    return 3.0 * s * it * it * p1 + 3.0 * s * s * it * p2 + s * s * s


def curve_y(curve, t):
    """给定 8 位量化控制点 (x1,y1,x2,y2) 与归一化时间 t，返回曲线上的 y。

    与我们的实现无关：这里是教科书三次贝塞尔 + 二分反解 x（e = 1e-12，比实现的 1e-5 更严）。
    """
    if t <= 0.0:
        return 0.0
    if t >= 1.0:
        return 1.0
    x1, y1, x2, y2 = [v / 127.0 for v in curve]
    lo, hi = 0.0, 1.0
    for _ in range(200):
        s = 0.5 * (lo + hi)
        if cubic(x1, x2, s) < t:
            lo = s
        else:
            hi = s
    return cubic(y1, y2, 0.5 * (lo + hi))


def interp_block(curves):
    """按读侧/mmd_tools 的布局写 64 字节块：通道 c 的 (x1,y1,x2,y2) 在 16c+{0,4,8,12}。"""
    block = bytearray(64)
    for channel, (x1, y1, x2, y2) in enumerate(curves):
        block[16 * channel + 0] = x1
        block[16 * channel + 4] = y1
        block[16 * channel + 8] = x2
        block[16 * channel + 12] = y2
    return bytes(block)


def write_vmd(path, keys):
    """keys = [(frame, position, quaternion, 4 条曲线)]，骨名固定为 ROOT_BONE。"""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    name = ROOT_BONE.encode("cp932")
    assert len(name) <= 15, "骨名必须 <= 15 字节（VMD 是定长）"
    out = bytearray()
    out += b"Vocaloid Motion Data 0002".ljust(30, b"\x00")
    out += "t18".encode("cp932").ljust(20, b"\x00")
    out += struct.pack("<I", len(keys))
    for frame, position, quaternion, curves in keys:
        out += name.ljust(15, b"\x00")
        out += struct.pack("<I", frame)
        out += struct.pack("<3f", *position)
        out += struct.pack("<4f", *quaternion)
        out += interp_block(curves)
    out += struct.pack("<I", 0)   # 形态键
    out += struct.pack("<I", 0)   # 相机键
    out += struct.pack("<I", 0)   # 灯光键
    out += struct.pack("<I", 0)   # 自阴影
    out += struct.pack("<I", 0)   # IK 开关
    with open(path, "wb") as handle:
        handle.write(bytes(out))
    return path


def dump_bones(motion, end, extra=()):
    os.makedirs(TMP, exist_ok=True)
    out = os.path.join(TMP, "t18.jsonl")
    proc = subprocess.run([MMDM, "dump_bones", "--model", FIXTURE_PMX, "--motion", motion,
                           "--start", "0", "--end", str(end), "--output", out, *extra],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=ROOT, timeout=300)
    if proc.returncode != 0:
        raise AssertionError("dump_bones 失败：\n%s\n%s" % (proc.stdout, proc.stderr))
    samples = {}
    with open(out, "r", encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            samples[(row["frame"], row["bone"])] = row["m"]
    return samples


def rotation_angle_degrees(matrix):
    """世界矩阵旋转部分的测地角（相对单位旋转）。"""
    trace = matrix[0] + matrix[5] + matrix[10]
    return math.degrees(math.acos(max(-1.0, min(1.0, (trace - 1.0) / 2.0))))


class CurveAttributionTest(unittest.TestCase):
    """区间 (k0, k1) 的形状由 k1 的曲线描述。两条曲线刻意差得很远。"""

    def test_rotation_uses_the_target_key_curve(self):
        half = math.sin(math.radians(45.0))
        keys = [
            (0, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0), [DEFAULT_CURVE] * 4),
            (60, (0.0, 0.0, 0.0), (0.0, half, 0.0, half), [DEFAULT_CURVE] * 3 + [SHARP_CURVE]),
        ]
        motion = write_vmd(os.path.join(TMP, "t18-rot.vmd"), keys)
        samples = dump_bones(motion, 60)
        got = rotation_angle_degrees(samples[(30, ROOT_BONE)])
        want_right = 90.0 * curve_y(SHARP_CURVE, 0.5)
        want_left = 90.0 * curve_y(DEFAULT_CURVE, 0.5)
        print("[INFO] 帧 30 旋转角：实测 %.4f° | 右键曲线 %.4f° | 左键曲线 %.4f°"
              % (got, want_right, want_left))
        self.assertAlmostEqual(got, want_right, delta=0.02,
                               msg="旋转没有用右端点（目标键）的曲线：实测 %.4f，期望 %.4f"
                                   % (got, want_right))
        self.assertGreater(abs(got - want_left), 5.0,
                           "两种归属的结果没有分开（这条件就测不出这件事）")

    def test_translation_uses_the_target_key_curve(self):
        keys = [
            (0, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0), [DEFAULT_CURVE] * 4),
            (60, (0.0, 10.0, 0.0), (0.0, 0.0, 0.0, 1.0),
             [DEFAULT_CURVE, SHARP_CURVE, DEFAULT_CURVE, DEFAULT_CURVE]),
        ]
        motion = write_vmd(os.path.join(TMP, "t18-pos.vmd"), keys)
        samples = dump_bones(motion, 60)
        got = samples[(30, ROOT_BONE)][7]          # 平移 y（根骨 rest 原点 = 0）
        want_right = 10.0 * curve_y(SHARP_CURVE, 0.5)
        want_left = 10.0 * curve_y(DEFAULT_CURVE, 0.5)
        print("[INFO] 帧 30 平移 y：实测 %.4f | 右键曲线 %.4f | 左键曲线 %.4f"
              % (got, want_right, want_left))
        self.assertAlmostEqual(got, want_right, delta=0.01,
                               msg="平移没有用右端点（目标键）的曲线：实测 %.4f，期望 %.4f"
                                   % (got, want_right))
        self.assertGreater(abs(got - want_left), 1.0,
                           "两种归属的结果没有分开（这条件就测不出这件事）")


# ★ 票 51：RealOracleTest（真 MMD 逐帧骨骼真值 .dsh/ground/oracle/oracle.jsonl）**删除**。
# 它判的是**插值曲线的归属**：区间的曲线属于**右端点**（目标键）—— 在真 MMD 的逐帧骨矩阵上，
# 右键归属的最大差远小于阈值，而左键归属会给出大得多的差。那是唯一能判这件事的见证（真 MMD 的
# 逐帧矩阵只能由 MMD 产生；第三方模型派生的采集依 ADR-0005 不可入库）。
# ★ 那些读数（样本总数、帧域、骨数、两个角度）都按政策移除：历史触发点；见证已按政策移除，
#   数字不可再生、不再作为判据。★
#   ★ 今天谁判：**没有了** ★ —— 本文件上面那条自造判据（自造 2 键 VMD + 解析解）只判
#   "我们按我们的规则算"，对左键/右键**都能变绿**（见 CurveAttributionTest 的注释）。
#   ★ 票 58 已把替代物入库并立起判据 ★：新造 2 键稀疏非默认曲线样机 assets/fixtures/two-key-attribution.vmd
#   + 一次人工 MMD 采集（.dsh/ground/collect/t11-two-key-attribution ⇒ assets/oracle/t11-two-key-attribution/）。
#   真证据在 tests/test_58_real_mmd_attribution.py：入库的 MMD 逐帧矩阵在**帧 1..29** 上支持右端点归属
#   （最大测地角 0.033669°），把两块互换（左键归属）后最大 72.606204° —— 那才是「归属 == 真 MMD」的判据；
#   本文件上面的自造判据只判「我们按我们的规则算」，**不能**单独判定归属方向。



if __name__ == "__main__":
    unittest.main()
