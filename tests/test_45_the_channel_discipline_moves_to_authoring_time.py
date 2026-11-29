#!/usr/bin/env python3
import json
import os
import re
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
WORK = tmp_root.tmp_dir("t235-channel-discipline")
SPECS = os.path.join(ROOT, "fixtures", "specs")

# 相机键必须写全；本模块不改这条规矩。
CAMERA_KEY = ("camera_key frame=0 distance=-25 position=(0,8,0) rotation=(0.1,0,0) fov=30 projection=0 "
              "curve_x=(20,20,107,107) curve_y=(20,20,107,107) curve_z=(20,20,107,107) "
              "curve_rotation=(20,20,107,107) curve_distance=(12,44,88,100) curve_fov=(20,20,107,107)")
BONE_KEY = 'bone_key bone_name="bone.block" frame=0'
MORPH_KEY = 'morph_key morph_name="morph.blink" frame=0 weight=1'
IK_KEY = "ik_key frame=0 visible=true"
IK_ENABLE = 'ik_enable bone="bone.arm-ik" enabled=true'

# 正控拿规格声明的段对着字节读。
DECLARED = {
    "one-bone-block": {"bone": 1, "morph": 0, "camera": 0, "light": 0, "ik": 0},
    "camera-track": {"bone": 0, "morph": 0, "camera": 3, "light": 0, "ik": 0},
    "all-sections": {"bone": 2, "morph": 2, "camera": 0, "light": 1, "ik": 2},
    "arms-without-ik": {"bone": 5, "morph": 0, "camera": 0, "light": 0, "ik": 1},
    "arms-named-like-a-controller": {"bone": 5, "morph": 0, "camera": 0, "light": 0, "ik": 1},
    "overlapping-ik": {"bone": 1, "morph": 0, "camera": 0, "light": 0, "ik": 1},
    "key-reads-bone": {"bone": 4, "morph": 0, "camera": 0, "light": 0, "ik": 0},
    "append-child-first": {"bone": 7, "morph": 0, "camera": 0, "light": 0, "ik": 0},
    "key-reads-camera": {"bone": 0, "morph": 0, "camera": 4, "light": 0, "ik": 0},
    "leg-through-skirt": {"bone": 3, "morph": 0, "camera": 0, "light": 0, "ik": 0},
    "fold-within-one-part": {"bone": 4, "morph": 0, "camera": 0, "light": 0, "ik": 0},
    "shared-corner-across-parts": {"bone": 4, "morph": 0, "camera": 0, "light": 0, "ik": 0},
    "sleeve-carried-by-the-wrist": {"bone": 2, "morph": 0, "camera": 0, "light": 0, "ik": 0},
    "rest-ik-pull": {"bone": 1, "morph": 0, "camera": 0, "light": 0, "ik": 1},
    "depth-within-a-radius": {"bone": 4, "morph": 0, "camera": 0, "light": 0, "ik": 0},
}


def run_specs(spec_dir, out_dir):
    proc = operator_script_support.run(MMDM, "generate_fixtures",
                                       {"spec-dir": spec_dir, "output-dir": out_dir})
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def answer_data(log):
    """答案的 data：脚本把它当成一行 JSON 写到 stdout，诊断都走 stderr。"""
    for line in log.splitlines():
        if line.startswith("{"):
            return json.loads(line)
    raise AssertionError("the run printed no data at all:\n%s" % log)

def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def scratch(name):
    path = os.path.join(WORK, name)
    shutil.rmtree(path, ignore_errors=True)
    return path


def spec_lines(name):
    with open(os.path.join(SPECS, name + ".spec"), encoding="utf-8") as handle:
        return handle.read().splitlines()


def line_of(lines, needle):
    """返回改过的规格里那行的行号（1 起），由构造方算，不由被测实现说。"""
    for number, line in enumerate(lines, start=1):
        if line.startswith(needle):
            return number
    return 0


def products(out_dir):
    if not os.path.isdir(out_dir):
        return []
    return sorted(name for name in os.listdir(out_dir) if name.endswith((".pmx", ".vmd")))


def read_vmd_sections(path):
    """独立字节读者：按 VMD 次序数各段键数并读到文件末尾；骨 111、形态 23、相机 61、光照 28、自阴影 1、IK 4+1（后跟 21 字节开关）。"""
    data = read_bytes(path)
    assert data[:25] == b"Vocaloid Motion Data 0002", "the signature of %s is not a VMD" % path
    off = 50
    counts = {}
    bone = struct.unpack_from("<i", data, off)[0]
    off += 4 + bone * 111
    morph = struct.unpack_from("<i", data, off)[0]
    off += 4 + morph * 23
    camera = struct.unpack_from("<i", data, off)[0]
    off += 4 + camera * 61
    light = struct.unpack_from("<i", data, off)[0]
    off += 4 + light * 28
    shadow = struct.unpack_from("<i", data, off)[0]
    off += 4 + shadow * 1
    ik = struct.unpack_from("<i", data, off)[0]
    off += 4
    for _ in range(ik):
        off += 4 + 1
        entries = struct.unpack_from("<i", data, off)[0]
        off += 4 + entries * 21
    assert off == len(data), "%s was not read to the last byte: %d of %d" % (path, off, len(data))
    counts.update({"bone": bone, "morph": morph, "camera": camera, "light": light, "ik": ik})
    return counts


def write_variant(scene, name, lines):
    specs = os.path.join(scene, "specs")
    os.makedirs(specs, exist_ok=True)
    with open(os.path.join(specs, name + ".spec"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")
    return specs


class TheSpecsInTheRepositoryDeclareWhatTheyWriteTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.out = scratch("controls")
        cls.rc, cls.log = run_specs(SPECS, cls.out)

    def test_every_declared_control_is_green_and_each_writes_its_motion(self):
        self.assertEqual(0, self.rc, "the committed spec dir did not generate:\n%s" % self.log)
        specs = answer_data(self.log)["specs"]
        self.assertEqual(len(specs), len(DECLARED),
                         "the answer counted %d specs, the committed spec dir holds %d:\n%s"
                         % (len(specs), len(DECLARED), self.log))
        for name in sorted(DECLARED):
            path = os.path.join(self.out, name + ".vmd")
            self.assertTrue(os.path.isfile(path), "the motion is missing: " + name + ".vmd")
            self.assertGreater(os.path.getsize(path), 0, "the motion is empty: " + name + ".vmd")

    def test_each_motion_carries_the_segments_its_line_declares(self):
        for name in sorted(DECLARED):
            counts = read_vmd_sections(os.path.join(self.out, name + ".vmd"))
            self.assertEqual(DECLARED[name], counts,
                             "%s.vmd does not carry the segments its own line declares" % name)
        self.assertEqual(1, DECLARED["all-sections"]["light"],
                         "the control that carries a light key in a model motion is gone; the reasoning above changed")


class AModelMotionMayNotCarryTheCameraSectionTest(unittest.TestCase):

    def test_the_rejection_names_the_line_and_the_measured_fact(self):
        lines = spec_lines("one-bone-block") + ["", CAMERA_KEY]
        seat = line_of(lines, "vmd ")
        self.assertNotEqual(0, seat, "the sample no longer declares a vmd record")
        scene = scratch("model-with-camera")
        specs = write_variant(scene, "model-with-camera", lines)

        out = os.path.join(scene, "out")
        rc, log = run_specs(specs, out)
        self.assertEqual(1, rc, "a model motion carrying a camera key came back green:\n%s" % log)
        self.assertIn("model-with-camera.spec:%d: vmd: declares itself a model motion (kind=model_motion) "
                      "yet carries the camera segment" % seat, log,
                      "the failure does not name the file, the line and the kind it declared:\n%s" % log)
        self.assertEqual([], products(out), "a spec that failed its own declaration still left a product on disk")


class ACameraMotionMayNotCarryTheModelChannelsTest(unittest.TestCase):

    def camera_motion(self, extra):
        lines = [line for line in spec_lines("camera-track") if not line.startswith("camera_key ")]
        return lines + extra

    def test_a_bone_key_a_morph_key_and_an_ik_key_are_each_refused(self):
        for extra in ([BONE_KEY], [MORPH_KEY], [IK_KEY, IK_ENABLE]):
            with self.subTest(extra=extra[0].split(" ")[0]):
                lines = self.camera_motion(extra)
                seat = line_of(lines, "vmd ")
                scene = scratch("camera-with-" + extra[0].split(" ")[0])
                specs = write_variant(scene, "camera-with", lines)
                out = os.path.join(scene, "out")
                rc, log = run_specs(specs, out)
                self.assertEqual(1, rc, "a camera motion carrying a model channel came back green:\n%s" % log)
                self.assertIn("camera-with.spec:%d: vmd: declares itself a camera motion (kind=camera_motion) "
                              "yet carries the model channel" % seat, log,
                              "the failure does not name the file, the line and the kind it declared:\n%s" % log)
                self.assertEqual([], products(out),
                                 "a spec that failed its own declaration still left a product on disk")

    def test_a_camera_motion_without_a_single_camera_key_is_refused(self):
        lines = self.camera_motion([])
        seat = line_of(lines, "vmd ")
        scene = scratch("camera-without-camera")
        specs = write_variant(scene, "camera-without-camera", lines)
        out = os.path.join(scene, "out")
        rc, log = run_specs(specs, out)
        self.assertEqual(1, rc, "a camera motion with no camera key came back green:\n%s" % log)
        self.assertIn("camera-without-camera.spec:%d: vmd: declares itself a camera motion (kind=camera_motion), "
                      "but not one camera key" % seat, log,
                      "the failure does not say that the declared class has no content at all:\n%s" % log)
        self.assertEqual([], products(out), "a spec that failed its own declaration still left a product on disk")


class ADeclaredSegmentMustBeInTheContentTest(unittest.TestCase):

    def test_a_declared_ik_segment_the_content_does_not_carry_is_refused(self):
        lines = [line.replace("measures=bone", "measures=ik") for line in spec_lines("one-bone-block")]
        seat = line_of(lines, "vmd ")
        self.assertNotEqual(0, seat, "the sample no longer declares a vmd record")
        scene = scratch("measures-ik")
        specs = write_variant(scene, "measures-ik", lines)

        out = os.path.join(scene, "out")
        rc, log = run_specs(specs, out)
        self.assertEqual(1, rc, "a spec measuring a segment its content does not carry came back green:\n%s" % log)
        self.assertIn("measures-ik.spec:%d: vmd: declares it measures the ik segment, but this motion carries "
                      "only the bone segment" % seat, log,
                      "the failure does not name the file, the line, the segment it declares and the ones it carries:\n%s" % log)
        self.assertEqual([], products(out), "a spec that failed its own declaration still left a product on disk")

    def test_a_declared_segment_behind_a_light_segment_is_refused(self):
        lines = [line.replace("measures=bone", "measures=ik") for line in spec_lines("all-sections")]
        seat = line_of(lines, "vmd ")
        scene = scratch("measures-behind-light")
        specs = write_variant(scene, "measures-behind-light", lines)

        out = os.path.join(scene, "out")
        rc, log = run_specs(specs, out)
        self.assertEqual(1, rc, "a spec measuring a segment a light segment sits in front of came back "
                                "green:\n%s" % log)
        self.assertIn("measures-behind-light.spec:%d: vmd: declares it measures the ik segment, but a non-empty "
                      "light segment is in front of it" % seat, log,
                      "the failure does not name the segment that stands in the way:\n%s" % log)
        self.assertEqual([], products(out), "a spec that failed its own declaration still left a product on disk")


class TheDeclarationIsNotOptionalTest(unittest.TestCase):

    def test_a_vmd_line_without_kind_or_without_measures_is_refused(self):
        for field, needle in (("kind", " kind=model_motion"), ("measures", " measures=bone")):
            with self.subTest(field=field):
                lines = [line.replace(needle, "") for line in spec_lines("one-bone-block")]
                seat = line_of(lines, "vmd ")
                scene = scratch("no-" + field)
                specs = write_variant(scene, "no-" + field, lines)
                out = os.path.join(scene, "out")
                rc, log = run_specs(specs, out)
                self.assertEqual(1, rc, "a vmd line without %s came back green:\n%s" % (field, log))
                self.assertIn("no-%s.spec:%d: vmd: this record names every field of its table (nothing is "
                              "defaulted), missing: %s" % (field, seat, field), log,
                              "the failure does not name the file, the line and the field that is missing:\n%s" % log)
                self.assertEqual([], products(out),
                                 "a spec that failed its own declaration still left a product on disk")

    def test_an_unknown_word_is_refused_with_its_table(self):
        cases = (("kind", "kind=model_motion", "kind=model", "model_motion, camera_motion"),
                 ("measures", "measures=bone", "measures=eyes", "bone, morph, camera, light, ik"))
        for field, needle, replacement, table in cases:
            with self.subTest(field=field):
                lines = [line.replace(needle, replacement) for line in spec_lines("one-bone-block")]
                seat = line_of(lines, "vmd ")
                scene = scratch("unknown-" + field)
                specs = write_variant(scene, "unknown-" + field, lines)
                out = os.path.join(scene, "out")
                rc, log = run_specs(specs, out)
                self.assertEqual(1, rc, "an unknown %s word came back green:\n%s" % (field, log))
                self.assertIn("unknown-%s.spec:%d: vmd: %s: no such word: \"%s\" (this field takes: %s)"
                              % (field, seat, field, replacement.split("=")[1], table), log,
                              "the failure does not name the word and the table it was checked against:\n%s" % log)
                self.assertEqual([], products(out),
                                 "a spec that failed its own declaration still left a product on disk")


if __name__ == "__main__":
    unittest.main(verbosity=2)
