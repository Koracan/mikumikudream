#!/usr/bin/env python3
import os
import shutil
import struct
import subprocess
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
if TESTS not in sys.path:
    sys.path.insert(0, TESTS)
import operator_script_support  # noqa: E402
import product_exe  # noqa: E402
import tmp_root  # noqa: E402

MMDM = product_exe.cli()
WORK = tmp_root.tmp_dir("t233-camera-spec")
SPECS = os.path.join(ROOT, "fixtures", "specs")
SAMPLE = "camera-track"

# 期望值来自那份资产，不由被测实现现造。
MODEL_NAME = "\u30ab\u30e1\u30e9"

# 这张表只判一个相机键的 37 个非曲线字节；六组曲线的 24 字节不在这里判。
CAMERA_KEYS = [
    {"frame": 0, "distance": -25.0, "position": (0.0, 8.0, 0.0), "rotation": (0.1, 0.0, 0.0),
     "fov": 30, "projection": 0},
    {"frame": 20, "distance": -40.0, "position": (5.5, 3.0, -12.0), "rotation": (0.25, 0.75, -0.05),
     "fov": 45, "projection": 0},
    {"frame": 40, "distance": -18.5, "position": (-4.0, 1.5, 6.0), "rotation": (-0.15, -0.35, 0.05),
     "fov": 22, "projection": 0},
]


def run_specs(spec_dir, out_dir):
    proc = operator_script_support.run(MMDM, "generate_fixtures",
                                       {"spec-dir": spec_dir, "output-dir": out_dir})
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")

def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def scratch(name):
    path = os.path.join(WORK, name)
    shutil.rmtree(path, ignore_errors=True)
    return path


def f32(*values):
    return tuple(struct.unpack("<f", struct.pack("<f", value))[0] for value in values)


def read_camera_keys(path):
    """独立字节读者：一个相机键 61 字节 = 帧 4 + 距离 4 + 位置 12 + 旋转 12 + 插值 24 + 视角 4 + 投影 1。"""
    data = read_bytes(path)
    assert data[:25] == b"Vocaloid Motion Data 0002", "the signature of %s is not a VMD" % path
    model_name = data[30:50].split(b"\x00")[0].decode("cp932", "replace")
    off = 30 + 20
    bone_count = struct.unpack_from("<i", data, off)[0]
    off += 4 + bone_count * 111
    morph_count = struct.unpack_from("<i", data, off)[0]
    off += 4 + morph_count * 23
    camera_count = struct.unpack_from("<i", data, off)[0]
    off += 4
    keys = []
    for _ in range(camera_count):
        keys.append({
            "frame": struct.unpack_from("<I", data, off)[0],
            "distance": struct.unpack_from("<f", data, off + 4)[0],
            "position": struct.unpack_from("<3f", data, off + 8),
            "rotation": struct.unpack_from("<3f", data, off + 20),
            "interp": data[off + 32:off + 56],
            "fov": struct.unpack_from("<i", data, off + 56)[0],
            "projection": data[off + 60],
        })
        off += 61
    return {"model_name": model_name, "camera_keys": keys, "bone_key_count": bone_count,
            "morph_key_count": morph_count}


def spec_lines():
    with open(os.path.join(SPECS, SAMPLE + ".spec"), encoding="utf-8") as handle:
        return handle.read().splitlines()


def write_spec_into(scene, lines):
    specs = os.path.join(scene, "specs")
    os.makedirs(specs, exist_ok=True)
    with open(os.path.join(specs, SAMPLE + ".spec"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")
    return specs


class TheCameraSectionLandsOnDiskTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.out = scratch("first")
        cls.rc, cls.log = run_specs(SPECS, cls.out)

    def test_the_command_ends_green_and_names_the_camera_motion(self):
        self.assertEqual(0, self.rc, "the spec dir did not generate:\n%s" % self.log)
        path = os.path.join(self.out, SAMPLE + ".vmd")
        self.assertTrue(os.path.isfile(path), "the camera motion is missing: " + SAMPLE + ".vmd")
        self.assertGreater(os.path.getsize(path), 0, "the camera motion is empty: " + SAMPLE + ".vmd")

    def test_the_independent_reader_finds_every_camera_field_per_key(self):
        motion = read_camera_keys(os.path.join(self.out, SAMPLE + ".vmd"))
        self.assertEqual(MODEL_NAME, motion["model_name"], "the vmd names another model than the spec's symbol")
        self.assertEqual(0, motion["bone_key_count"], "a camera motion carries no bone key")
        self.assertEqual(0, motion["morph_key_count"], "a camera motion carries no morph key")
        self.assertEqual(len(CAMERA_KEYS), len(motion["camera_keys"]),
                         "the motion does not hold the three camera keys the spec declares")
        for index, (got, want) in enumerate(zip(motion["camera_keys"], CAMERA_KEYS)):
            where = "camera key %d" % index
            self.assertEqual(want["frame"], got["frame"], where + ": the frame is not the declared one")
            self.assertEqual(f32(want["distance"]), f32(got["distance"]),
                             where + ": the distance is not the declared one")
            self.assertEqual(f32(*want["position"]), f32(*got["position"]),
                             where + ": the position is not the declared one")
            self.assertEqual(f32(*want["rotation"]), f32(*got["rotation"]),
                             where + ": the rotation is not the declared one")
            self.assertEqual(want["fov"], got["fov"], where + ": the field of view is not the declared one")
            self.assertEqual(want["projection"], got["projection"],
                             where + ": the projection is not the declared one")
            self.assertEqual(24, len(got["interp"]), where + ": the interpolation block is not 24 bytes")


class TheDeclarationOrderIsTheWriteOrderTest(unittest.TestCase):

    def test_reversed_keys_land_on_disk_in_the_order_they_are_declared(self):
        lines = spec_lines()
        seats = [index for index, line in enumerate(lines) if line.startswith("camera_key ")]
        self.assertEqual(len(CAMERA_KEYS), len(seats), "the sample no longer declares three camera keys")
        reversed_lines = [lines[seat] for seat in reversed(seats)]
        for seat, line in zip(seats, reversed_lines):
            lines[seat] = line
        scene = scratch("reordered")
        specs = write_spec_into(scene, lines)

        out = os.path.join(scene, "out")
        rc, log = run_specs(specs, out)
        self.assertEqual(0, rc, "the reordered spec dir did not generate:\n%s" % log)
        motion = read_camera_keys(os.path.join(out, SAMPLE + ".vmd"))
        frames = [key["frame"] for key in motion["camera_keys"]]
        self.assertEqual([40, 20, 0], frames,
                         "the keys on disk are not in the order the spec declares them (a sorter would give 0, 20, 40)")
        distances = [f32(key["distance"])[0] for key in motion["camera_keys"]]
        self.assertEqual([-18.5, -40.0, -25.0], distances,
                         "the fields did not travel with their key lines: %r" % (distances,))


class ACameraKeyThatLeavesAGroupOutIsRejectedTest(unittest.TestCase):

    def test_the_failure_names_the_file_the_line_and_the_missing_group(self):
        lines = spec_lines()
        seat = 0
        for number, line in enumerate(lines, start=1):
            if line.startswith("camera_key ") and "curve_fov=" in line:
                seat = number
                lines[number - 1] = line.split(" curve_fov=")[0]
                break
        self.assertNotEqual(0, seat, "the sample no longer declares a curve_fov group")
        scene = scratch("missing-group")
        specs = write_spec_into(scene, lines)

        out = os.path.join(scene, "out")
        rc, log = run_specs(specs, out)
        self.assertEqual(1, rc, "a camera key without one curve group came back green:\n%s" % log)
        self.assertIn("%s.spec:%d: camera_key: this record names every field of its table (nothing is defaulted),"
                      " missing: curve_fov" % (SAMPLE, seat), log,
                      "the failure does not name the file, the line and the group that is missing:\n%s" % log)
        self.assertFalse(os.path.isfile(os.path.join(out, SAMPLE + ".vmd")),
                         "a spec that failed to parse still left a motion on disk")


if __name__ == "__main__":
    unittest.main(verbosity=2)
