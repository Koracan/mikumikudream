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
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
TMP = os.path.join(ROOT, "build", "test-tmp", "t18")
FIXTURE_PMX = os.path.join(ROOT, "assets", "fixtures", "single-body-drop.pmx")
ROOT_BONE = "全ての親"

DEFAULT_CURVE = (20, 20, 107, 107)
SHARP_CURVE = (110, 10, 120, 120)

if os.path.dirname(os.path.abspath(__file__)) not in sys.path:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def cubic(p1, p2, s):
    it = 1.0 - s
    return 3.0 * s * it * it * p1 + 3.0 * s * s * it * p2 + s * s * s


def curve_y(curve, t):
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
    block = bytearray(64)
    for channel, (x1, y1, x2, y2) in enumerate(curves):
        block[16 * channel + 0] = x1
        block[16 * channel + 4] = y1
        block[16 * channel + 8] = x2
        block[16 * channel + 12] = y2
    return bytes(block)


def write_vmd(path, keys):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    name = ROOT_BONE.encode("cp932")
    assert len(name) <= 15, "the bone name must be <= 15 bytes (VMD is fixed length)"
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
    out += struct.pack("<I", 0)
    out += struct.pack("<I", 0)
    out += struct.pack("<I", 0)
    out += struct.pack("<I", 0)
    out += struct.pack("<I", 0)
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
        raise AssertionError("dump_bones failed:\n%s\n%s" % (proc.stdout, proc.stderr))
    samples = {}
    with open(out, "r", encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            samples[(row["frame"], row["bone"])] = row["m"]
    return samples


def rotation_angle_degrees(matrix):
    trace = matrix[0] + matrix[5] + matrix[10]
    return math.degrees(math.acos(max(-1.0, min(1.0, (trace - 1.0) / 2.0))))


class CurveAttributionTest(unittest.TestCase):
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
        print("[INFO] frame 30 rotation angle: measured %.4f° | right-key curve %.4f° | left-key curve %.4f°"
              % (got, want_right, want_left))
        self.assertAlmostEqual(got, want_right, delta=0.02,
                               msg="the rotation did not use the curve of the right endpoint (the target key): measured %.4f, expected %.4f"
                                   % (got, want_right))
        self.assertGreater(abs(got - want_left), 5.0,
                           "the results of the two attributions did not separate (this condition cannot measure this at all)")

    def test_translation_uses_the_target_key_curve(self):
        keys = [
            (0, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0), [DEFAULT_CURVE] * 4),
            (60, (0.0, 10.0, 0.0), (0.0, 0.0, 0.0, 1.0),
             [DEFAULT_CURVE, SHARP_CURVE, DEFAULT_CURVE, DEFAULT_CURVE]),
        ]
        motion = write_vmd(os.path.join(TMP, "t18-pos.vmd"), keys)
        samples = dump_bones(motion, 60)
        got = samples[(30, ROOT_BONE)][7]
        want_right = 10.0 * curve_y(SHARP_CURVE, 0.5)
        want_left = 10.0 * curve_y(DEFAULT_CURVE, 0.5)
        print("[INFO] frame 30 translation y: measured %.4f | right-key curve %.4f | left-key curve %.4f"
              % (got, want_right, want_left))
        self.assertAlmostEqual(got, want_right, delta=0.01,
                               msg="the translation did not use the curve of the right endpoint (the target key): measured %.4f, expected %.4f"
                                   % (got, want_right))
        self.assertGreater(abs(got - want_left), 1.0,
                           "the results of the two attributions did not separate (this condition cannot measure this at all)")


if __name__ == "__main__":
    unittest.main()
