#!/usr/bin/env python3

import os
import shutil
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

TOOLS = os.path.join(ROOT, "tools")
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.common import hashing  # noqa: E402

import operator_script_support  # noqa: E402
import tmp_root

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
IO_SELFTEST = os.path.join(ROOT, "build", "mmdm_io_selftest.exe")
WORK = tmp_root.tmp_dir("t24-camera-interp")
CAM_AUTHORED_REL = ("cam-authored.vmd",)
CAM_AUTHORED_2_REL = ("cam-authored-2.vmd",)
AUTHORED = os.path.join(ROOT, "assets", "mmd-authored")


def mmd_authored(*relparts):
    path = os.path.join(AUTHORED, *relparts)
    if not os.path.isfile(path):
        raise AssertionError(
            "the real MMD product in the repository is not there: %s -- it ships with the repository"
            " (assets/mmd-authored/, landed in by ticket 48; since ticket 52 the consumers read it from"
            " here instead of .local/ground/collect2/). Missing it = this checkout is incomplete => **red**"
            " (not a skip)."
            % path)
    return path


MMD_DEFAULT_GROUP = bytes((20, 107, 20, 107))
LEGACY_INTUITIVE_GROUP = bytes((20, 20, 107, 107))
DEFAULT_CURVE = (20, 20, 107, 107)

SPECS = os.path.join(ROOT, "fixtures", "specs")
CAMERA_SPEC = "camera-track"

# 曲线表手抄在本文件，按 (x1, y1, x2, y2) 记；不从规格读，否则判不出写侧挪格。
CAMERA_TRACK_CURVES = [
    [DEFAULT_CURVE, DEFAULT_CURVE, DEFAULT_CURVE, DEFAULT_CURVE, (12, 44, 88, 100), DEFAULT_CURVE],
    [(8, 12, 96, 100), (30, 5, 118, 90), DEFAULT_CURVE, (64, 8, 95, 96), (12, 44, 88, 100), (100, 2, 8, 120)],
    [DEFAULT_CURVE, DEFAULT_CURVE, (40, 60, 60, 40), DEFAULT_CURVE, (126, 1, 1, 126), DEFAULT_CURVE],
]

GROUP_NAMES = ("x", "y", "z", "rotation", "distance", "fov")


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def sha256_of(path):
    return hashing.sha256_bytes(read_bytes(path))


def hexx(data):
    return " ".join("%02x" % b for b in data)


# 相机插值的打包规则：mmd_tools exporter 的 (x1,y1),(x2,y2) 打成 x1,x2,y1,y2
def mmd_tools_pack(curves):
    out = bytearray()
    for (x1, y1, x2, y2) in curves:
        out += bytes((x1, x2, y1, y2))
    return bytes(out)


def camera_keys(path):
    data = read_bytes(path)
    if data[:25] != b"Vocaloid Motion Data 0002":
        raise AssertionError("not a VMD: " + path)
    off = 30 + 20
    bone_count = struct.unpack_from("<i", data, off)[0]
    off += 4 + bone_count * 111
    morph_count = struct.unpack_from("<i", data, off)[0]
    off += 4 + morph_count * 23
    camera_count = struct.unpack_from("<i", data, off)[0]
    off += 4
    keys = []
    for _ in range(camera_count):
        keys.append({"frame": struct.unpack_from("<I", data, off)[0], "interp": data[off + 32:off + 56]})
        off += 61
    return keys


def groups_of(interp):
    return [interp[i:i + 4] for i in range(0, 24, 4)]


def semantic_groups_of(interp):
    return [(g[0], g[2], g[1], g[3]) for g in groups_of(interp)]


def interp_problems(keys, curves):
    """逐键逐组把 24 字节与 mmd_tools 的次序对一遍：空 = 一致；否则每条点名键、帧号、组与组内第几字节。"""
    problems = []
    for index, key in enumerate(keys):
        if index >= len(curves):
            problems.append("camera key %d (frame %d) has no declared curve group in the table of this test" %
                            (index, key["frame"]))
            continue
        interp = key["interp"]
        for group, name in enumerate(GROUP_NAMES):
            expected = mmd_tools_pack([curves[index][group]])
            at = group * 4
            got = interp[at:at + 4]
            if got == expected:
                continue
            differ = ",".join(str(at + i) for i in range(4) if got[i:i + 1] != expected[i:i + 1])
            problems.append(
                "camera key %d (frame %d): group %s, bytes %d..%d of the 24: expected %s, got %s"
                " (the bytes that differ: %s)" % (index, key["frame"], name, at, at + 3, hexx(expected), hexx(got),
                                                  differ))
    return problems


class CameraInterpByteOrderTest(unittest.TestCase):
    def test_real_mmd_x_tweak_changes_only_group_0_contiguously(self):
        path = mmd_authored(*CAM_AUTHORED_2_REL)
        keys = camera_keys(path)
        self.assertEqual(len(keys), 2, "this real product has 2 camera keys (it is not the same motion as cam-authored.vmd, do not compare the two files)")
        self.assertEqual(hexx(keys[0]["interp"]), hexx(MMD_DEFAULT_GROUP * 6), "the key at frame 0 is all default")
        block = keys[1]["interp"]
        baseline = MMD_DEFAULT_GROUP * 6
        self.assertEqual(hexx(block[0:4]), "00 7f 7f 00", "the X group was stretched into a reversed S")
        self.assertEqual(hexx(block[4:24]), hexx(MMD_DEFAULT_GROUP * 5), "the other 5 groups must still be default")
        changed = [i for i in range(24) if block[i] != baseline[i]]
        self.assertEqual(changed, [0, 1, 2, 3],
                         "the X change has to land on 4 contiguous bytes (changed %s); the transposed reading gives 0/6/12/18" % changed)

    def test_the_x_golden_block_matches_the_mmd_tools_semantics(self):
        keys = camera_keys(mmd_authored(*CAM_AUTHORED_2_REL))
        self.assertEqual(semantic_groups_of(keys[1]["interp"])[0], (0, 127, 127, 0))

class OurCameraWriterTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(MMDM):
            raise unittest.SkipTest("there is no build/mmdm.exe (run mise run build first)")
        shutil.rmtree(WORK, ignore_errors=True)
        os.makedirs(WORK, exist_ok=True)
        proc = operator_script_support.run(MMDM, "generate_fixtures",
                                          {"spec-dir": SPECS, "output-dir": WORK})
        if proc.returncode != 0:
            raise AssertionError("generate_fixtures --spec-dir failed: %s%s" % (proc.stdout, proc.stderr))

    def test_our_writer_packs_all_six_camera_groups_in_mmd_tools_order(self):
        keys = camera_keys(os.path.join(WORK, CAMERA_SPEC + ".vmd"))
        self.assertEqual(len(CAMERA_TRACK_CURVES), len(keys),
                         "the camera motion this spec writes does not carry the three keys it declares")
        problems = interp_problems(keys, CAMERA_TRACK_CURVES)
        self.assertEqual([], problems, "our writer did not pack the six camera groups in the mmd_tools order:\n" +
                         "\n".join(problems))


class TheIoRoundTripTest(unittest.TestCase):

    @unittest.skipUnless(os.path.isfile(IO_SELFTEST), "it needs build/mmdm_io_selftest.exe")
    def test_io_selftest_camera_write_read_round_trip_is_green(self):
        if not os.path.isdir(WORK):
            os.makedirs(WORK, exist_ok=True)
        out_dir = os.path.join(WORK, "io-selftest")
        shutil.rmtree(out_dir, ignore_errors=True)
        os.makedirs(out_dir, exist_ok=True)
        proc = subprocess.run([IO_SELFTEST, out_dir], capture_output=True, text=True,
                              encoding="utf-8", errors="replace")
        blob = (proc.stdout or "") + (proc.stderr or "")
        camera_lines = [line for line in blob.splitlines() if "camera" in line.lower()]
        self.assertEqual(proc.returncode, 0,
                         "mmdm_io_selftest went red (the camera-section round trip is in it):\n" +
                         "\n".join(blob.splitlines()[-30:]))
        self.assertNotIn("[FAIL]", blob, "\n".join(camera_lines[-20:]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
