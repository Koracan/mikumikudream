#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""VMD 插值控制点的**语义**：实测判定 —— 控制点 = `(x/127, y/127)`，**y 不反转**。

为什么要有这个文件：`src/io/README.md` 早先写着「实际控制点 = (x/127, (107 - y)/107)，即 y 是反着存的」。
这句话与**读写两侧的行为**都相反，也与 mmd_tools / 真实 MMD 产物相反。判定不能靠读代码，得跑：

  实验：一条 0° -> 90° 的旋转键（第 0 帧 / 第 30 帧），插值块四个通道都设成默认 (20,20,107,107)，
  然后用 `mmdm dump_bones` 读第 7/15/22 帧的世界矩阵算角度。
    实测：21.0004 / 45.0000 / 66.0006  -> 严格线性（= 21 / 45 / 66）
    「y 反转」读法会把同一块解成 (0.157, 0.813, 0.843, 0.0) 的强非线性曲线 —— 与实测不符；
    而按「y 反转」才是恒等的那个块 (20,90,107,17) 实测中点是 39.685°（不是 45°）-> 我们实现的不是那一条。

  真实产物复核：`.dsh/ground/tok.vmd`（真实 MMD 写的）2028 个骨骼键里有 849 个旋转通道就是默认块，
  把它那 64 个字节目原样喂进同一实验，同样得到 21.0 / 45.0 / 66.0。

所以：**代码是对的（读 `src/eval/motion_sampler.cpp:19` 的 v/127、写 `src/bake/bake_operator.cpp:269-271` 的 *127），
错的是这句话** —— 本文件把它钉住（改的是文档，没碰 src/**）。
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
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import ground_truth as gt  # noqa: E402  —— 真值现场定位的**唯一**实现（tests/ground_truth.py）

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
BONE = "支点"
TMP = os.path.join(ROOT, "build", "test-tmp", "vmd-curve-semantics")
# 仓库外的真实 MMD 产物：<repo>/.dsh/ground/tok.vmd。**不许**写
# `join(dirname(dirname(ROOT)), "ground", ...)`（写死工作树深度；在仓库根上指向仓库的父目录 ⇒ 永远 skip）。
# 定位规则见 tests/ground_truth.py；可用 $MMDM_GROUND_DIR 显式换现场。
TOK_VMD_REL = ("tok.vmd",)
README = os.path.join(ROOT, "src", "io", "README.md")


def default_block(x1, y1, x2, y2):
    """MMD 的 64 字节插值块布局（4 通道滑窗；src/io/vmd_file.cpp 的 4x16 rows）。"""
    rows = [
        [x1, y1, 0, 0, y1, y1, y1, y1, x2, x2, x2, x2, y2, y2, y2, y2],
        [y1, x1, x1, y1, y1, y1, y1, x2, x2, x2, x2, y2, y2, y2, y2, 0],
        [x1, x1, y1, y1, y1, y1, x2, x2, x2, x2, y2, y2, y2, y2, 0, 0],
        [x1, y1, y1, y1, y1, x2, x2, x2, x2, y2, y2, y2, y2, 0, 0, 0],
    ]
    return bytes(value for row in rows for value in row)


def write_probe_vmd(path, block):
    """0°@f0 -> 90°@f30 的旋转键（骨头 支点），插值块用给定的 64 字节。"""
    out = bytearray()
    out += b"Vocaloid Motion Data 0002" + b"\x00" * 5
    out += "probe".encode("cp932").ljust(20, b"\x00")
    out += struct.pack("<i", 2)
    for frame, degrees in ((0, 0.0), (30, 90.0)):
        half = math.radians(degrees) / 2.0
        out += BONE.encode("cp932").ljust(15, b"\x00")
        out += struct.pack("<I", frame) + struct.pack("<3f", 0.0, 0.0, 0.0)
        out += struct.pack("<4f", 0.0, 0.0, math.sin(half), math.cos(half))
        out += block
    out += struct.pack("<4i", 0, 0, 0, 0) + struct.pack("<i", 0)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(bytes(out))
    return path


def angles_for(tag, block):
    """跑 dump_bones，返回 {帧: 支点 绕 Z 的角度（度）}。"""
    vmd = write_probe_vmd(os.path.join(TMP, tag + ".vmd"), block)
    out_jsonl = os.path.join(TMP, tag + ".jsonl")
    proc = subprocess.run([MMDM, "dump_bones", "--model", MODEL, "--motion", vmd,
                           "--start", "0", "--end", "30", "--format", "json",
                           "--output", out_jsonl],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=300)
    if proc.returncode != 0:
        raise AssertionError("dump_bones 失败：%s%s" % (proc.stdout, proc.stderr))
    frames = {}
    with open(out_jsonl, "r", encoding="utf-8") as handle:
        for line in handle:
            record = json.loads(line)
            if record.get("bone") == BONE:
                m = record["m"]
                frames[record["frame"]] = math.degrees(math.atan2(-m[1], m[0]))
    return frames


def real_tok_blocks(path):
    """从真实 MMD 产物 tok.vmd 里抽出骨骼键的 (名字, 帧, 64 字节块)。"""
    with open(path, "rb") as handle:
        data = handle.read()
    offset = 30 + 20
    count = struct.unpack_from("<i", data, offset)[0]
    offset += 4
    blocks = []
    for _ in range(count):
        name = data[offset:offset + 15].split(b"\x00")[0].decode("cp932", "replace")
        offset += 15
        frame = struct.unpack_from("<I", data, offset)[0]
        offset += 4 + 12 + 16
        blocks.append((name, frame, data[offset:offset + 64]))
        offset += 64
    return blocks


def rotation_curve(block):
    return (block[48], block[52], block[56], block[60])


def io_text_files():
    """src/io/** 下的所有文件（递归）—— 文档钉要覆盖整棵子树，不能只查一个文件名。"""
    for dirpath, _dirnames, filenames in os.walk(os.path.join(ROOT, "src", "io")):
        for name in sorted(filenames):
            yield os.path.join(dirpath, name)


def normalize(text):
    """Unicode 减号统一成 '-'，去掉所有空白 —— 让 `(107 - y)` / `107 − y` 这类写法无处可躲。"""
    for dash in ("\u2212", "\u2013", "\u2014", "\uff0d"):
        text = text.replace(dash, "-")
    return "".join(text.split())


class VmdCurveSemanticsTest(unittest.TestCase):

    def test_default_block_is_read_as_a_linear_curve(self):
        """★ 主判定 ★ 默认块 (20,20,107,107) 必须是严格线性（21 / 45 / 66）。"""
        frames = angles_for("default", default_block(20, 20, 107, 107))
        self.assertAlmostEqual(frames[7], 21.0, delta=2e-3)
        self.assertAlmostEqual(frames[15], 45.0, delta=2e-3)
        self.assertAlmostEqual(frames[22], 66.0, delta=2e-3)

    def test_the_flip_readings_linear_block_is_not_linear_for_us(self):
        """反证：按「y 反转」才是恒等的块 (20,90,107,17)，我们读出 39.685°（不是 45°）。"""
        frames = angles_for("flipped-fixpoint", default_block(20, 90, 107, 17))
        self.assertGreater(abs(frames[15] - 45.0), 3.0,
                           "如果这里也给出 45°，说明实现走的是 (x/127,(107-y)/107)，与实测和 MMD 产物都相反")
        self.assertAlmostEqual(frames[15], 39.685, delta=0.05)

    def test_real_mmd_default_block_is_linear(self):
        """真实 MMD 写的 64 字节块原样喂进去：同样必须线性。

        真值现场**整体**不在本机 ⇒ gt.require 抛 SkipTest（理由里带全部候选）；
        现场在而 tok.vmd 不在 ⇒ 抛 AssertionError ⇒ **红**（曾经是静默 skip）。
        """
        blocks = real_tok_blocks(gt.require(*TOK_VMD_REL))
        defaults = [b for b in blocks if rotation_curve(b[2]) == (20, 20, 107, 107)]
        self.assertGreater(len(defaults), 100, "tok.vmd 里应该有大量默认块")
        name, frame, block = defaults[len(defaults) // 2]
        frames = angles_for("real-default", block)
        self.assertAlmostEqual(frames[7], 21.0, delta=2e-3, msg="%s@%d" % (name, frame))
        self.assertAlmostEqual(frames[15], 45.0, delta=2e-3)
        self.assertAlmostEqual(frames[22], 66.0, delta=2e-3)

    def test_real_mmd_ease_block_behaves_like_a_real_ease_curve(self):
        """真实非默认块 (66,0,66,127)：按不反转读是缓入缓出（中点 42.35）；按反转读会顶到 ~90。"""
        gt.require(*TOK_VMD_REL)          # 与上一条同一套门槛：现场在而 tok.vmd 不在 ⇒ **红**
        block = default_block(66, 0, 66, 127)
        frames = angles_for("real-ease", block)
        self.assertGreater(frames[15], 40.0)
        self.assertLess(frames[15], 45.0)
        self.assertLess(frames[7], frames[15] / 2.0, "缓入：前段要明显慢")

    def test_no_file_under_src_io_states_the_flipped_mapping(self):
        """★ 文档钉（覆盖整个 src/io/**，不是单个文件）★

        同一个规范句在仓库里不许出现两种说法：任何 src/io/** 下的文件（.md/.h/.cpp/...）
        都不许再写出「y 反转」那条错公式；而正确的映射必须在 README 与 vmd_file.h 里都写着。
        归一化：Unicode 减号/连字符都当成 '-'，空白全部去掉 —— 所以 `(107 - y)`、`(107-y)`、
        `107 − y` 都跑不掉。
        """
        offenders = []
        mentions = {}
        for path in io_text_files():
            with open(path, "r", encoding="utf-8", errors="replace") as handle:
                text = normalize(handle.read())
            if "107-y" in text:
                offenders.append(path)
            if "(x/127,y/127)" in text:
                mentions[os.path.basename(path)] = True
        self.assertEqual(offenders, [], "src/io/** 里又出现了「y 反转」那条错公式（见上面的文件）")
        self.assertIn("README.md", mentions, "README 必须写明正确的映射")
        self.assertIn("vmd_file.h", mentions, "头文件注释也必须写明正确的映射（否则就是下一个陷阱）")
        with open(README, "r", encoding="utf-8") as handle:
            self.assertIn("y 不反转", handle.read())


if __name__ == "__main__":
    unittest.main(verbosity=2)
