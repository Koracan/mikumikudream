#!/usr/bin/env python3
"""第四刀（票 08）：删掉的两条是 —— CLI 算子报同一个数（与 keypose 入口那条同一个数，第二处读数）、"手柄真的被抓住了"（前提）；重新立的条件：CLI 那一路的数是另一份来源。"""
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

from test_13_gui_shell import text_of  # noqa: E402

import tmp_root

TMP = tmp_root.tmp_dir("t19-key-space")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "append-keys.pmx")
MOTION = os.path.join(FIXTURES, "append-keys.vmd")

ROTATION_CHILD = "回転付与子"
CONTROL_BONE = "対照"
TRANSLATION_CHILD = "移動付与子"
FRAME = 20
HANDLE_PROBE_PIXEL = "640,400"


def vmd_bone_keys(path):
    with open(path, "rb") as handle:
        data = handle.read()
    count = struct.unpack_from("<I", data, 50)[0]
    offset = 54
    tracks = {}
    for _ in range(count):
        name = data[offset:offset + 15].split(b"\x00")[0].decode("cp932")
        frame = struct.unpack_from("<I", data, offset + 15)[0]
        translate = struct.unpack_from("<3f", data, offset + 19)
        rotate = struct.unpack_from("<4f", data, offset + 31)
        tracks.setdefault(name, []).append((frame, translate, rotate))
        offset += 111
    return tracks


def f32(value):
    return struct.unpack("<f", struct.pack("<f", value))[0]


def f32_normalize(quat):
    x, y, z, w = quat
    total = f32(f32(f32(f32(x * x) + f32(y * y)) + f32(z * z)) + f32(w * w))
    norm = f32(math.sqrt(total))
    if norm <= 0.0:
        return (0.0, 0.0, 0.0, 0.0)
    inv = f32(1.0 / norm)
    return (f32(x * inv), f32(y * inv), f32(z * inv), f32(w * inv))


def same_f32(a, b):
    return all(f32(x) == f32(y) for x, y in zip(a, b))


def key_at(path, bone, frame):
    for entry in vmd_bone_keys(path).get(bone, []):
        if entry[0] == frame:
            return entry
    raise AssertionError("the motion %s holds no key for %s on frame %d" % (path, bone, frame))


def bone_index(name):
    proc = run_cli("inspect", "--model", MODEL)
    if proc.returncode != 0:
        raise AssertionError(proc.stdout + proc.stderr)
    line = inspect_bone_line(proc.stdout + proc.stderr, name)
    if line is None:
        raise AssertionError("inspect reports no line for %s" % name)
    return int(line.split("bone[", 1)[1].split("]", 1)[0])


def require_fixture():
    for path in (MODEL, MOTION):
        if not os.path.isfile(path):
            raise AssertionError(
                "the tracked fixture %s is missing (ticket 39's append-keys: a committed sample accounted "
                "for in assets/fixtures/manifest.json); fetch it back with git checkout -- assets/fixtures -- "
                "there is no writer that reproduces it" % path)


def run_cli(*argv):
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("%s is missing; build it: mise run build" % CLI)
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT)


def gizmo_dump(name, ops, extra=()):
    path = os.path.join(TMP, name)
    argv = ["gizmo_dump", "--output", path, "--model", MODEL, "--motion", MOTION,
            "--frame", str(FRAME)]
    for op in ops:
        argv += ["--op", op]
    argv += list(extra)
    proc = run_cli(*argv)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def ulp_distance(a, b):
    pa = struct.unpack("<i", struct.pack("<f", f32(a)))[0]
    pb = struct.unpack("<i", struct.pack("<f", f32(b)))[0]
    return abs(pa - pb)


def lines_of(text):
    return text.split(chr(10))


def inspect_bone_line(text, name):
    for line in lines_of(text):
        if "bone[" in line and ("'" + name + "'") in line:
            return line
    return None


def field_of(line, key):
    if line is None or key not in line:
        return None
    rest = line.split(key, 1)[1]
    return rest.split(" ", 1)[0]


class KeyPoseEntranceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        require_fixture()
        os.makedirs(TMP, exist_ok=True)
        cls.proc, cls.dump = gizmo_dump("keypose.json", ["keypose:%s:%d" % (ROTATION_CHILD, FRAME),
                                      "keypose:%s:%d" % (CONTROL_BONE, FRAME)])
        cls.text = text_of(cls.proc)

    def result_at(self, index):
        self.assertIsNotNone(self.dump, "there is no artifact | " + self.text)
        return self.dump["results"][index]

    def test_the_control_bone_is_untouched_by_this_fix(self):
        result = self.result_at(1)
        self.assertTrue(result["ok"], self.text)
        expected = f32_normalize(key_at(MOTION, CONTROL_BONE, FRAME)[2])
        self.assertTrue(same_f32(result["transform"]["rotate"], expected), self.text)


class DragSeedEntranceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        require_fixture()
        os.makedirs(TMP, exist_ok=True)
        index = bone_index(ROTATION_CHILD)
        probe, probe_dump = gizmo_dump("drag-probe.json", ["select:%d" % index,
                                                          "hit:rotate:" + HANDLE_PROBE_PIXEL])
        cls.probe_text = text_of(probe)
        if probe.returncode != 0 or probe_dump is None:
            raise AssertionError(cls.probe_text)
        pivot = probe_dump["results"][-1]["handle_hit"]["pivot_screen"]
        px, py = int(round(pivot[0])), int(round(pivot[1]))
        #   一次手势 = 拖 + 回车：松开只结束这次拖拽，写键的是回车那一下（keypose 那条动作）。
        ops = ["select:%d" % index,
               "grab:rotate:world:axis:0:%d,%d:%d,%d" % (px, py, px + 100, py),
               "keypose:%s:%d" % (ROTATION_CHILD, FRAME)]
        cls.proc, cls.dump = gizmo_dump("drag.json", ops)
        cls.text = text_of(cls.proc)

    def test_the_drag_seed_is_the_bones_own_key(self):
        self.assertIsNotNone(self.dump, self.text)
        grabbed = self.dump["results"][-2]
        result = self.dump["results"][-1]
        self.assertEqual(grabbed["kind"], "grab")
        self.assertTrue(grabbed["ok"], self.text)
        self.assertFalse(grabbed["edit"]["attempted"],
                         "the release of the grab reached the write-back seam: a release only ends the drag")
        self.assertEqual(result["kind"], "keypose")
        self.assertTrue(result["edit_request"]["has_rotation"], self.text)
        expected = f32_normalize(key_at(MOTION, ROTATION_CHILD, FRAME)[2])
        self.assertTrue(same_f32(grabbed["drag"]["start"]["rotate"], expected),
                        "the drag seed is not the key-space number | seed = %s | expected = %s | %s"
                        % (grabbed["drag"]["start"]["rotate"], list(expected), self.text))


if __name__ == "__main__":
    unittest.main()
