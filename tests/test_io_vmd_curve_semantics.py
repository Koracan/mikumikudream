#!/usr/bin/env python3
import json
import math
import os
import struct
import subprocess
import sys
import unittest

import tmp_root

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
BONE = "支点"
TMP = tmp_root.tmp_dir("vmd-curve-semantics")

# MMD 的 64 字节插值块是 4 通道 × 16 字节的滑窗。
def default_block(x1, y1, x2, y2):
    rows = [
        [x1, y1, 0, 0, y1, y1, y1, y1, x2, x2, x2, x2, y2, y2, y2, y2],
        [y1, x1, x1, y1, y1, y1, y1, x2, x2, x2, x2, y2, y2, y2, y2, 0],
        [x1, x1, y1, y1, y1, y1, x2, x2, x2, x2, y2, y2, y2, y2, 0, 0],
        [x1, y1, y1, y1, y1, x2, x2, x2, x2, y2, y2, y2, y2, 0, 0, 0],
    ]
    return bytes(value for row in rows for value in row)


def write_probe_vmd(path, block):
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
    vmd = write_probe_vmd(os.path.join(TMP, tag + ".vmd"), block)
    out_jsonl = os.path.join(TMP, tag + ".jsonl")
    proc = subprocess.run([MMDM, "dump_bones", "--model", MODEL, "--motion", vmd,
                           "--start", "0", "--end", "30", "--format", "json",
                           "--output", out_jsonl],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise AssertionError("dump_bones failed: %s%s" % (proc.stdout, proc.stderr))
    frames = {}
    with open(out_jsonl, "r", encoding="utf-8") as handle:
        for line in handle:
            record = json.loads(line)
            if record.get("bone") == BONE:
                m = record["m"]
                frames[record["frame"]] = math.degrees(math.atan2(-m[1], m[0]))
    return frames



class VmdCurveSemanticsTest(unittest.TestCase):
    def test_default_block_is_read_as_a_linear_curve(self):
        frames = angles_for("default", default_block(20, 20, 107, 107))
        self.assertAlmostEqual(frames[7], 21.0, delta=2e-3)
        self.assertAlmostEqual(frames[15], 45.0, delta=2e-3)
        self.assertAlmostEqual(frames[22], 66.0, delta=2e-3)

    def test_the_flip_readings_linear_block_is_not_linear_for_us(self):
        frames = angles_for("flipped-fixpoint", default_block(20, 90, 107, 17))
        self.assertGreater(abs(frames[15] - 45.0), 3.0,
                           "if this one also yields 45 degrees, the implementation is going through (x/127,(107-y)/107), which is the opposite of the measurement and of the MMD product")
        self.assertAlmostEqual(frames[15], 39.685, delta=0.05)

    # 删掉的判据：删前它在 src/io/** 的文本里找 "107-y" 与 "(x/127,y/127)"（哪份文件写着错的那条映射、
    # 哪份头注释写着对的那条）。它判不了什么：一句注释或一段代码里写着哪个记号，是源码文本的形状，判据
    # 不许读源码（ADR-0045）。它原来拦的那件事——实现换回 (x/127, (107-y)/107) 那条翻转映射——由上面
    # 按字节造出来的翻转插值块判：那块的曲线一旦被当成线性读，这里就红。


if __name__ == "__main__":
    unittest.main(verbosity=2)
