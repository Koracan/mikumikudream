#!/usr/bin/env python3
"""新的判据模块：相机段第一次有规格可写（本模块还没有删过东西）。

射程：fixtures/specs/camera-track.spec 从零到落盘 —— 一条命令的退出码与它自报的读数，以及那份相机 vmd 里每个
相机键的 37 个非曲线字节（帧号、距离、位置、旋转、视角、投影），键的次序就是规格的声明次序，外加「一个相机键
必须把六组曲线逐组写出来，缺一组即拒绝」这一条。那 24 字节（六组 x 四）的打包次序不在这里判：它由
test_24_camera_interp_byte_order.py 的 B 段在同一份文件上判（本模块只判「六组在规格里看得见、写全了」）。

两件它判不到的事先说清楚。算子的写后复核（parse_* 读回 + compare_* 与规格逐字段比）与写入同源：同一个规格
POD 既写又比，所以判不出「写侧把规格读错了」——那一半由本模块那个不 import 产品代码的字节读者判。相机键混进
模型动作（或反过来）是通道纪律的事，不在本模块。反证打在哪两条上：把规格里三个键的声明次序倒过来（盘上键的
次序必须跟着倒，而不是按帧号排序），以及从一个键里删掉一组曲线（生成失败，读数点名文件、行与缺的那一组）。

重新立的条件：判据有了第二份读规格的实现（那就不必靠字节读者防「写侧读错了规格」），或者相机键在规格里换了
形状（比如曲线改成一条表达式）时，这份账要跟着改。
"""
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
import operator_script_support  # noqa: E402
import tmp_root  # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
WORK = tmp_root.tmp_dir("t233-camera-spec")
SPECS = os.path.join(ROOT, "fixtures", "specs")
SAMPLE = "camera-track"

# 这两格是规格里那两个符号名指过去的名字（映射的唯一一张表在 src/mmd/names.h）：期望值来自那份资产，
# 不由被测实现现造。
MODEL_NAME = "\u30ab\u30e1\u30e9"

# 手抄自规格的三条 camera_key 行：帧号、距离、位置、旋转、视角、投影。六组曲线的 24 字节不在这张表里
# （它们由 test_24 判），这张表判的是同一个键的另外 37 字节。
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
    """独立字节读者：只走相机段，不 import 产品代码。

    一个相机键 61 字节：帧 4、距离 4、位置 12、旋转 12、插值 24、视角 4、投影 1。
    """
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
    """把改过的规格放进一个临时规格目录；旁边那份规格不进来，读数与产物都只由这一份说。"""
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
        self.assertIn("[OK] %s.vmd: 0 bone keys, 0 morph keys, 3 camera keys" % SAMPLE, self.log,
                      "the reading does not name the camera motion and its three keys:\n%s" % self.log)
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
