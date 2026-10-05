#!/usr/bin/env python3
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

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
BONE = "支点"
TMP = os.path.join(ROOT, "build", "test-tmp", "vmd-curve-semantics")

README = os.path.join(ROOT, "src", "io", "README.md")


# MMD 的 64 字节插值块布局：4 通道滑窗（同 src/io/vmd_file.cpp 的 4x16 rows）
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
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=300)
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


def real_witness_blocks(path):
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
    for dirpath, _dirnames, filenames in os.walk(os.path.join(ROOT, "src", "io")):
        for name in sorted(filenames):
            yield os.path.join(dirpath, name)


def normalize(text):
    for dash in ("\u2212", "\u2013", "\u2014", "\uff0d"):
        text = text.replace(dash, "-")
    return "".join(text.split())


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

    def test_no_file_under_src_io_states_the_flipped_mapping(self):
        offenders = []
        mentions = {}
        for path in io_text_files():
            with open(path, "r", encoding="utf-8", errors="replace") as handle:
                text = normalize(handle.read())
            if "107-y" in text:
                offenders.append(path)
            if "(x/127,y/127)" in text:
                mentions[os.path.basename(path)] = True
        self.assertEqual(offenders, [], "the wrong y-flipped formula is back in src/io/** (see the file above)")
        self.assertIn("README.md", mentions, "the README must state the correct mapping")
        self.assertIn("vmd_file.h", mentions, "the header comment must state the correct mapping too (otherwise it is the next trap)")
        with open(README, "r", encoding="utf-8") as handle:
            self.assertIn("y 不反转", handle.read())


if __name__ == "__main__":
    unittest.main(verbosity=2)
