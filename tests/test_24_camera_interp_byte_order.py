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
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402

import tmp_root

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
IO_SELFTEST = os.path.join(ROOT, "build", "mmdm_io_selftest.exe")
WORK = tmp_root.tmp_dir("t24-camera-interp")
CAM_AUTHORED_REL = ("cam-authored.vmd",)
CAM_AUTHORED_2_REL = ("cam-authored-2.vmd",)
CAM_AUTHORED_SHA = "63d71f8498328b3601057d551db55a716c6eb653d8195310dc7aaad67419b063"
CAM_AUTHORED_2_SHA = "f060b2e3195af399212295158be020c6507275100e3a91eac175db9344afbc55"
AUTHORED = os.path.join(ROOT, "assets", "mmd-authored")


def mmd_authored(*relparts):
    path = os.path.join(AUTHORED, *relparts)
    if not os.path.isfile(path):
        raise AssertionError(
            "the real MMD product in the repository is not there: %s -- it ships with the repository"
            " (assets/mmd-authored/, landed in by ticket 48; since ticket 52 the consumers read it from"
            " here instead of .dsh/ground/collect2/). Missing it = this checkout is incomplete => **red**"
            " (not a skip)."
            % path)
    return path


MMD_DEFAULT_GROUP = bytes((20, 107, 20, 107))
LEGACY_INTUITIVE_GROUP = bytes((20, 20, 107, 107))
DEFAULT_CURVE = (20, 20, 107, 107)

FIXTURE_CAMERA_CURVES = [
    [DEFAULT_CURVE, DEFAULT_CURVE, DEFAULT_CURVE, DEFAULT_CURVE, (12, 44, 88, 100), DEFAULT_CURVE],
    [(8, 12, 96, 100), (30, 5, 118, 90), DEFAULT_CURVE, (64, 8, 95, 96), (12, 44, 88, 100), (100, 2, 8, 120)],
    [DEFAULT_CURVE, DEFAULT_CURVE, (40, 60, 60, 40), DEFAULT_CURVE, (126, 1, 1, 126), DEFAULT_CURVE],
]
FIXTURE_VMDS = [
    "single-body-drop.vmd",
    "single-joint-pendulum.vmd",
    "chain-hang.vmd",
    "single-leg-ik.vmd",
    "append-chain.vmd",
    "collision-pair.vmd",
    "pmx21-soft-body.vmd",
]


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def sha256_of(path):
    return hashing.sha256_bytes(read_bytes(path))


def hexx(data):
    return " ".join("%02x" % b for b in data)


# 相机插值的打包规则（同 mmd_tools 的 exporter.__exportCameraAnimation：(x1,y1),(x2,y2) -> x1,x2,y1,y2）
def mmd_tools_pack(curves):
    out = bytearray()
    for (x1, y1, x2, y2) in curves:
        out += bytes((x1, x2, y1, y2))
    return bytes(out)


def legacy_intuitive_pack(curves):
    out = bytearray()
    for (x1, y1, x2, y2) in curves:
        out += bytes((x1, y1, x2, y2))
    return bytes(out)


def swap_in_group(block):
    out = bytearray(block)
    for group in range(0, len(out), 4):
        out[group + 1], out[group + 2] = out[group + 2], out[group + 1]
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


class CameraInterpByteOrderTest(unittest.TestCase):
    def test_real_mmd_default_camera_block_is_14_6b_14_6b(self):
        path = mmd_authored(*CAM_AUTHORED_REL)
        self.assertEqual(sha256_of(path), CAM_AUTHORED_SHA,
                         "the external product has been changed: first confirm that this file is still the MMD v9.32 product of that run")
        keys = camera_keys(path)
        self.assertEqual(len(keys), 5, "the real product has 5 camera keys")
        for key in keys:
            self.assertEqual(hexx(key["interp"]), hexx(MMD_DEFAULT_GROUP * 6),
                             "frame %d: the default block of real MMD is 6 groups of 14 6b 14 6b" % key["frame"])
            self.assertEqual(semantic_groups_of(key["interp"]), [DEFAULT_CURVE] * 6,
                             "frame %d: read as (x1,x2,y1,y2) it must be the linear default (20,20,107,107)" % key["frame"])

    def test_real_mmd_x_tweak_changes_only_group_0_contiguously(self):
        path = mmd_authored(*CAM_AUTHORED_2_REL)
        self.assertEqual(sha256_of(path), CAM_AUTHORED_2_SHA,
                         "the external product has been changed: first confirm that this file is still the MMD v9.32 product of that run")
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

    def test_the_x_golden_block_is_a_palindrome_so_it_cannot_prove_in_group_order(self):
        self.assertEqual(swap_in_group(bytes((0, 127, 127, 0))), bytes((0, 127, 127, 0)))
        self.assertNotEqual(swap_in_group(MMD_DEFAULT_GROUP), MMD_DEFAULT_GROUP,
                            "the default block 14 6b 14 6b has discriminating power: swapping the middle two bytes makes it 14 14 6b 6b")

    def test_the_x_golden_block_matches_the_mmd_tools_semantics(self):
        keys = camera_keys(mmd_authored(*CAM_AUTHORED_2_REL))
        self.assertEqual(semantic_groups_of(keys[1]["interp"])[0], (0, 127, 127, 0))

    """B. 我们的写侧（走 generate_fixtures 这个 CLI 门）。"""

    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(MMDM):
            raise unittest.SkipTest("there is no build/mmdm.exe (run mise run build first)")
        shutil.rmtree(WORK, ignore_errors=True)
        os.makedirs(WORK, exist_ok=True)
        proc = subprocess.run([MMDM, "generate_fixtures", "--output-dir", WORK],
                              capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
        if proc.returncode != 0:
            raise AssertionError("generate_fixtures failed: %s%s" % (proc.stdout, proc.stderr))

    def test_our_writer_default_camera_group_equals_the_mmd_golden_bytes(self):
        default_groups = 0
        for name in FIXTURE_VMDS:
            for index, key in enumerate(camera_keys(os.path.join(WORK, name))):
                for channel, curve in enumerate(FIXTURE_CAMERA_CURVES[index]):
                    if curve != DEFAULT_CURVE:
                        continue
                    default_groups += 1
                    got = key["interp"][channel * 4:channel * 4 + 4]
                    self.assertEqual(hexx(got), "14 6b 14 6b",
                                     "%s: the 4 bytes of channel %d (the semantic default) of camera key %d are %s; MMD/mmd_tools"
                                     " writes 14 6b 14 6b (a writer using the intuitive (x1,y1,x2,y2) order would"
                                     " produce 14 14 6b 6b)" % (name, channel, index, hexx(got)))
                    self.assertNotEqual(hexx(got), "14 14 6b 6b")
        self.assertGreater(default_groups, 0, "is there not one default camera curve in the sample? check fixture_specs_builders.cpp::add_camera_track")

    def test_our_writer_packs_all_six_camera_groups_in_mmd_tools_order(self):
        checked = 0
        for name in FIXTURE_VMDS:
            keys = camera_keys(os.path.join(WORK, name))
            self.assertEqual(len(keys), len(FIXTURE_CAMERA_CURVES), name + " camera key count")
            for index, key in enumerate(keys):
                expected = mmd_tools_pack(FIXTURE_CAMERA_CURVES[index])
                self.assertEqual(hexx(key["interp"]), hexx(expected),
                                 "%s: the 24 bytes of camera key %d (frame %d): expected %s, got %s" %
                                 (name, index, key["frame"], hexx(expected), hexx(key["interp"])))
                checked += 1
        self.assertGreater(checked, 0, "do the samples carry no camera keys any more? see the note of this case (plan 21.5 action 1)")

    """C. 判别力自检（反证）。"""

    def test_the_golden_bytes_have_discriminating_power_over_the_legacy_order(self):
        self.assertEqual(hexx(LEGACY_INTUITIVE_GROUP), "14 14 6b 6b")
        self.assertEqual(hexx(MMD_DEFAULT_GROUP), "14 6b 14 6b")
        self.assertNotEqual(MMD_DEFAULT_GROUP, LEGACY_INTUITIVE_GROUP)
        for curves in FIXTURE_CAMERA_CURVES:
            self.assertNotEqual(mmd_tools_pack(curves), legacy_intuitive_pack(curves),
                                "the non-palindromic sample curves must differ under the two orders")
        non_palindromic = [(10, 30, 120, 100)] * 6
        self.assertEqual(hexx(mmd_tools_pack(non_palindromic)[:4]), "0a 78 1e 64")
        self.assertEqual(hexx(legacy_intuitive_pack(non_palindromic)[:4]), "0a 1e 78 64")
        self.assertEqual(semantic_groups_of(mmd_tools_pack(non_palindromic))[0], (10, 30, 120, 100))

    """D. 读写互为逆（写 -> load_motion_file 读 -> 逐字段相同），由 io 自检钉。"""

    @unittest.skipUnless(os.path.isfile(IO_SELFTEST), "it needs build/mmdm_io_selftest.exe")
    def test_io_selftest_camera_write_read_round_trip_is_green(self):
        if not os.path.isdir(WORK):
            os.makedirs(WORK, exist_ok=True)
        out_dir = os.path.join(WORK, "io-selftest")
        shutil.rmtree(out_dir, ignore_errors=True)
        os.makedirs(out_dir, exist_ok=True)
        proc = subprocess.run([IO_SELFTEST, out_dir], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=600)
        blob = (proc.stdout or "") + (proc.stderr or "")
        camera_lines = [line for line in blob.splitlines() if "camera" in line.lower()]
        self.assertEqual(proc.returncode, 0,
                         "mmdm_io_selftest went red (the camera-section round trip is in it):\n" +
                         "\n".join(blob.splitlines()[-30:]))
        self.assertNotIn("[FAIL]", blob, "\n".join(camera_lines[-20:]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
