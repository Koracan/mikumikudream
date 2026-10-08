#!/usr/bin/env python3
import json
import os
import struct
import subprocess
import glob
import sys
import unittest

import tmp_root

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
TMP = tmp_root.tmp_dir("t03-motion")
if os.path.dirname(os.path.abspath(__file__)) not in sys.path:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ground_truth as gt  # noqa: E402

# 64 字节插值块的规范布局（VMD 格式；同 src/io/vmd_file.cpp 的 canonical_bone_interpolation_block）
DEFAULT_CURVE = [20, 20, 107, 107]
VMD_HEADER = 50
BONE_KEYFRAME_STRIDE = 111


def run_mmdm(*argv, timeout=600):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=os.path.dirname(os.path.abspath(__file__)))


def inspect_json(model, motion):
    process = run_mmdm("inspect", "--model", model, "--motion", motion, "--format", "json")
    if process.returncode != 0:
        raise AssertionError("inspect failed (%s): %s" % (motion, process.stderr))
    return json.loads(process.stdout)


def write_temp(name, data):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    with open(path, "wb") as handle:
        handle.write(data)
    return path


class MalformedMotionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = gt.require_miku()
        cls.source = gt.require_lamb()
        with open(cls.source, "rb") as handle:
            cls.raw = handle.read()
        cls.baseline = inspect_json(cls.model, cls.source)
        cls.baseline_tracks = cls.baseline["models"][0]["motion"]["bone_track_count"]

    def assert_rejected(self, path, expect_text=None):
        process = run_mmdm("inspect", "--model", self.model, "--motion", path, "--format", "json")
        self.assertNotEqual(process.returncode, 0, "a corrupted input has to exit non-zero: %s" % path)
        self.assertTrue(0 < process.returncode < 0xC0000000,
                        "abnormal exit code %d (a crash?)" % process.returncode)
        self.assertIn("[FAIL]", process.stderr)
        self.assertNotIn("Traceback", process.stderr)
        if expect_text is not None:
            self.assertIn(expect_text, process.stderr + process.stdout)
        return process

    def test_truncated_to_the_first_half_is_rejected(self):
        self.assert_rejected(write_temp("t03-trunc-half.vmd", self.raw[: len(self.raw) // 2]))

    def test_header_only_is_rejected(self):
        self.assert_rejected(write_temp("t03-vmd-header-only.vmd", self.raw[:VMD_HEADER]))

    def test_empty_is_rejected(self):
        self.assert_rejected(write_temp("t03-vmd-empty.vmd", b""))

    def test_bone_keyframe_count_larger_than_the_file_is_rejected(self):
        broken = bytearray(self.raw)
        struct.pack_into("<i", broken, VMD_HEADER, struct.unpack_from("<i", self.raw, VMD_HEADER)[0] + 10)
        self.assert_rejected(write_temp("t03-vmd-count-plus.vmd", bytes(broken)), expect_text="keyframe")

    def test_bone_keyframe_count_smaller_than_the_file_is_rejected(self):
        broken = bytearray(self.raw)
        struct.pack_into("<i", broken, VMD_HEADER, 3)
        self.assert_rejected(write_temp("t03-vmd-count-minus.vmd", bytes(broken)))

    def test_illegal_cp932_bytes_in_every_bone_name_are_rejected(self):
        broken = bytearray(self.raw)
        count = struct.unpack_from("<i", self.raw, VMD_HEADER)[0]
        for i in range(count):
            at = VMD_HEADER + 4 + i * BONE_KEYFRAME_STRIDE
            broken[at] = 0x81
            broken[at + 1] = 0x20
        self.assert_rejected(write_temp("t03-vmd-all-bad-names.vmd", bytes(broken)), expect_text="CP932")

    def test_a_few_illegal_cp932_bone_names_warn_but_do_not_reject_the_file(self):
        broken = bytearray(self.raw)
        broken[VMD_HEADER + 4] = 0x81
        broken[VMD_HEADER + 5] = 0x20
        path = write_temp("t03-vmd-one-bad-name.vmd", bytes(broken))
        process = run_mmdm("inspect", "--model", self.model, "--motion", path, "--format", "json")
        self.assertEqual(process.returncode, 0, process.stderr)
        document = json.loads(process.stdout)
        codes = [warning["code"] for warning in document["warnings"]]
        self.assertIn("vmd.bone_name_not_cp932", codes)
        self.assertEqual(document["models"][0]["motion"]["bone_track_count"],
                         self.baseline_tracks + 1)

    def test_bad_signature_is_rejected(self):
        broken = bytearray(self.raw)
        broken[2] = ord("X")
        self.assert_rejected(write_temp("t03-vmd-bad-signature.vmd", bytes(broken)),
                             expect_text="Vocaloid Motion Data")

    def test_model_without_motion_still_works(self):
        process = run_mmdm("inspect", "--model", self.model)
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertIn("motion: none", process.stdout)


def interpolation_block_of(curves):
    (xx1, xy1, xx2, xy2), (yx1, yy1, yx2, yy2), (zx1, zy1, zx2, zy2), (rx1, ry1, rx2, ry2) = curves
    rows = [
        [xx1, yx1, 0, 0, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2],
        [yx1, zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0],
        [zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0],
        [rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0, 0],
    ]
    return bytes(value for row in rows for value in row)


def true_curves_of_block(block):
    return [tuple(block[16 * ch + stride] for stride in (0, 4, 8, 12)) for ch in range(4)]


def old_curves_of_block(block):
    return [tuple(block[ch + 4 * index] for index in range(4)) for ch in range(4)]


class InterpolationBlockTest(unittest.TestCase):
    FIXTURES = os.path.join(ROOT, "assets", "fixtures")
    CHANNELS = ("x", "y", "z", "rotation")

    def check_motion(self, model, motion):
        document = inspect_json(model, motion)
        keys = {}
        for track in document["models"][0]["motion"]["bone_tracks"]:
            for key in track["keyframes"]:
                keys[(track["bone_name"], key["frame"])] = key
        with open(motion, "rb") as handle:
            raw = handle.read()
        count = struct.unpack_from("<i", raw, VMD_HEADER)[0]
        checked = 0
        skipped = 0
        non_default = 0
        for index in range(count):
            at = VMD_HEADER + 4 + index * BONE_KEYFRAME_STRIDE
            try:
                name = raw[at:at + 15].split(b"\x00")[0].decode("cp932")
            except UnicodeDecodeError:
                skipped += 1
                continue
            frame = struct.unpack_from("<I", raw, at + 15)[0]
            key = keys.get((name, frame))
            if key is None:
                skipped += 1
                continue
            block = raw[at + 47:at + 111]
            self.assertEqual(len(block), 64)
            got = [tuple(key["interpolation"][channel]) for channel in self.CHANNELS]
            self.assertEqual(got, true_curves_of_block(block),
                             "the curves of %s@%d are not the true layout" % (name, frame))
            old = old_curves_of_block(block)
            self.assertEqual(got[0], old[0], "the X translation changed (%s@%d)" % (name, frame))
            self.assertEqual(got[1], old[1], "the Y translation changed (%s@%d)" % (name, frame))
            non_default += 1 if got != [(20, 20, 107, 107)] * 4 else 0
            checked += 1
        return checked, skipped, non_default

    def test_real_mmd_asset_matches_the_true_layout(self):
        model = gt.require_miku()
        motion = gt.require_lamb()
        checked, skipped, non_default = self.check_motion(model, motion)
        self.assertEqual(checked, 15037, "the number of bone keys in lamb-long.vmd changed (is it a different file?)")
        self.assertEqual(skipped, 0, "every bone name in lamb-long.vmd must decode and must match a track")
        self.assertEqual(non_default, 13075,
                         "the number of bone keys that differ from the default curve changed in this real motion (is it a different file?)")

    @staticmethod
    def vmd_segment_counts(path):
        with open(path, "rb") as handle:
            raw = handle.read()
        counts = {}
        at = VMD_HEADER
        for name, stride in (("bone", BONE_KEYFRAME_STRIDE), ("morph", 23), ("camera", 61), ("light", 28)):
            if at + 4 > len(raw):
                raise AssertionError("%s: the file ended before the %s section was read (truncated?)" % (path, name))
            counts[name] = struct.unpack_from("<i", raw, at)[0]
            at += 4 + counts[name] * stride
        counts["shadow"] = struct.unpack_from("<i", raw, at)[0]
        if counts["shadow"] != 0:
            raise AssertionError("%s: the self-shadow section holds %d keys -- this tool does not produce it, "
                                  "and the byte strides of this case do not have it either"
                                  % (path, counts["shadow"]))
        at += 4
        counts["ik"] = struct.unpack_from("<i", raw, at)[0]
        return counts

    def test_fixture_motions_match_the_true_layout(self):
        if not os.path.isdir(self.FIXTURES):
            self.skipTest("fixtures not present (%s)" % self.FIXTURES)
        motions = sorted(glob.glob(os.path.join(self.FIXTURES, "*.vmd")))
        if not motions:
            self.skipTest("fixtures not present (no .vmd in %s)" % self.FIXTURES)

        with open(os.path.join(self.FIXTURES, "manifest.json"), "r", encoding="utf-8") as handle:
            manifest = json.load(handle)
        declared_camera = {entry["path"].rsplit("/", 1)[1] for entry in manifest["fixtures"]
                           if entry.get("kind") == "vmd" and entry.get("vmd_kind") == "camera_motion"}

        model = gt.require_miku()
        total = 0
        non_default = 0
        camera_checked = []
        for motion in motions:
            name = os.path.basename(motion)
            counts = self.vmd_segment_counts(motion)
            measured_camera = counts["bone"] == 0 and counts["camera"] > 0
            self.assertEqual(
                "camera_motion" if measured_camera else "model_motion",
                "camera_motion" if name in declared_camera else "model_motion",
                "the kind of %s: the bytes read out say it is a %s motion, the manifest declares it a %s "
                "motion (did the generator paste the wrong label?)"
                % (name, "camera" if measured_camera else "model",
                   "camera" if name in declared_camera else "model"))
            if measured_camera:
                self.assertGreater(counts["camera"], 0, motion)
                self.assertEqual(0, counts["bone"], "%s is a camera motion, it may not have bone keys" % name)
                self.assertEqual(0, counts["morph"], "%s is a camera motion, it may not have morph keys" % name)
                self.assertEqual(0, counts["ik"], "%s is a camera motion, it may not have IK blocks" % name)
                camera_checked.append(name)
                continue
            checked, _skipped, keys_non_default = self.check_motion(model, motion)
            self.assertGreater(checked, 0, motion)
            total += checked
            non_default += keys_non_default

        self.assertEqual(sorted(declared_camera), sorted(camera_checked))
        self.assertGreater(total, 0)
        self.assertGreater(non_default, 0, "the sample model should hold non-default curves (otherwise this fix is not covered)")

    def test_the_block_formula_round_trips(self):
        for curves in ([(20, 20, 107, 107)] * 4,
                       [(0, 0, 127, 127), (45, 21, 100, 100), (66, 0, 63, 127), (20, 20, 107, 107)],
                       [(127, 127, 0, 0)] * 4):
            block = interpolation_block_of(curves)
            self.assertEqual(true_curves_of_block(block), [tuple(c) for c in curves])
            if curves[2][0] != 0:
                self.assertEqual(old_curves_of_block(block)[2][0], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
