#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
#   冷启的数是 worker 里真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。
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

from test_13_gui_shell import gui_environment, text_of  # noqa: E402

TMP = os.path.join(ROOT, "build", "test-tmp", "t19-key-space")
GUI = os.path.join(ROOT, "build", "mmdm_gui.exe")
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
    raise AssertionError("装置 %s 里 %s 没有帧 %d 的键" % (path, bone, frame))


def bone_index(name):
    proc = run_cli("inspect", "--model", MODEL)
    if proc.returncode != 0:
        raise AssertionError(proc.stdout + proc.stderr)
    line = inspect_bone_line(proc.stdout + proc.stderr, name)
    if line is None:
        raise AssertionError("inspect 里没有 %s 这一行" % name)
    return int(line.split("bone[", 1)[1].split("]", 1)[0])


def require_fixture():
    for path in (MODEL, MOTION):
        if not os.path.isfile(path):
            raise AssertionError(
                "缺 tracked 装置 %s（票 39 的 append-keys，由 build/mmdm.exe generate_fixtures 生成、"
                "在 assets/fixtures/manifest.json 里记账）；取回：mise run build 再跑那条 generate_fixtures" % path)


def run_gui(*argv, **kwargs):
    timeout = kwargs.pop("timeout", 600)
    extra = kwargs.pop("env", None) or {}
    if kwargs:
        raise TypeError("run_gui 收到多余的关键字参数：%r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name, value in extra.items():
        if value is None:
            env.pop(name, None)
        else:
            env[name] = value
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT, env=env)


def run_cli(*argv):
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("缺 %s；补：mise run build" % CLI)
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=600, cwd=ROOT)


def gizmo_dump(name, ops, extra=()):
    path = os.path.join(TMP, name)
    argv = ["gizmo_dump", "--output", path, "--model", MODEL, "--motion", MOTION,
            "--frame", str(FRAME)]
    for op in ops:
        argv += ["--op", op]
    argv += list(extra)
    proc = run_gui(*argv)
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


class FixtureShapeTest(unittest.TestCase):
    def test_the_discriminating_bone_really_is_an_append_child(self):
        require_fixture()
        proc = run_cli("inspect", "--model", MODEL)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        text = proc.stdout + proc.stderr
        line = inspect_bone_line(text, ROTATION_CHILD)
        self.assertIsNotNone(line, "inspect 没有报 %s 那一行 | %s" % (ROTATION_CHILD, text))
        parent = field_of(line, "append_parent=")
        ratio = field_of(line, "append_ratio=")
        self.assertEqual(parent, "1", "判别锚的付与親应当是 #1（读到 %s）" % parent)
        self.assertAlmostEqual(float(ratio), 0.6, places=6, msg=line)
        control = inspect_bone_line(text, CONTROL_BONE)
        self.assertIsNotNone(control, "inspect 没有报 %s 那一行 | %s" % (CONTROL_BONE, text))
        self.assertEqual(field_of(control, "append_parent="), "-1", "负控不该有付与親：%s" % control)

    def test_the_two_bones_have_identical_own_keys(self):
        require_fixture()
        child = key_at(MOTION, ROTATION_CHILD, FRAME)[2]
        control = key_at(MOTION, CONTROL_BONE, FRAME)[2]
        self.assertEqual(child, control, "%s 与 %s 的自有键不同 ⇒ 这一对不是控制" % (ROTATION_CHILD, CONTROL_BONE))
        self.assertNotAlmostEqual(child[1], 0.0, places=3, msg="the own key of the discriminating anchor is the identity quaternion => it has no discriminating power")


class SamplerNormalizationTest(unittest.TestCase):
    def test_double_normalization_is_the_control_and_float32_steps_move_two_ulps(self):
        require_fixture()
        raw = key_at(MOTION, ROTATION_CHILD, FRAME)[2]
        norm = math.sqrt(sum(value * value for value in raw))
        as_double = tuple(value / norm for value in raw)
        self.assertEqual(tuple(f32(v) for v in as_double), raw, "the control group: a double normalization must be returned as is")
        stepped = f32_normalize(raw)
        self.assertNotEqual(stepped, raw, "the step-by-step float32 simulation shows no difference => this disclosure does not hold (the anti-vacuity arm)")
        ulps = [ulp_distance(a, b) for a, b in zip(stepped, raw)]
        self.assertEqual(max(ulps), 2, "实测差 2 ulp；读到 %s" % ulps)


class KeyPoseEntranceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        require_fixture()
        os.makedirs(TMP, exist_ok=True)
        cls.proc, cls.dump = gizmo_dump("keypose.json", ["keypose:%s:%d" % (ROTATION_CHILD, FRAME),
                                      "keypose:%s:%d" % (CONTROL_BONE, FRAME)])
        cls.text = text_of(cls.proc)

    def result_at(self, index):
        self.assertIsNotNone(self.dump, "没有产物 | " + self.text)
        return self.dump["results"][index]

    def test_keypose_hands_the_bones_own_key_to_the_seam(self):
        result = self.result_at(0)
        self.assertTrue(result["ok"], self.text)
        self.assertEqual(result["bone_name"], ROTATION_CHILD)
        expected = f32_normalize(key_at(MOTION, ROTATION_CHILD, FRAME)[2])
        self.assertTrue(same_f32(result["transform"]["rotate"], expected),
                        "交出去的旋转不是这根骨自己的键 | 交出去 = %s | 期望 = %s | %s"
                        % (result["transform"]["rotate"], list(expected), self.text))
        self.assertTrue(same_f32(result["edit_request"]["transform"]["rotate"], expected), self.text)

    def test_the_handed_value_is_within_two_ulps_of_the_key_on_disk(self):
        written = self.result_at(0)["transform"]["rotate"]
        raw = key_at(MOTION, ROTATION_CHILD, FRAME)[2]
        ulps = [ulp_distance(a, b) for a, b in zip(written, raw)]
        self.assertLessEqual(max(ulps), 2, "每一分量都必须 <= 2 ulp（实测 2），读到 %s | %s" % (ulps, self.text))

    def test_the_control_bone_is_untouched_by_this_fix(self):
        result = self.result_at(1)
        self.assertTrue(result["ok"], self.text)
        expected = f32_normalize(key_at(MOTION, CONTROL_BONE, FRAME)[2])
        self.assertTrue(same_f32(result["transform"]["rotate"], expected), self.text)

    def test_the_cli_operator_reports_the_same_number(self):
        out = os.path.join(TMP, "cross.vmd")
        proc = run_cli("motion_set_key", "--model", MODEL, "--motion", MOTION, "--output", out,
                       "--bone", ROTATION_CHILD, "--frame", str(FRAME), "--rotation", "0,0,0,1")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        text = proc.stdout + proc.stderr
        marker = "anim_rotate=("
        self.assertIn(marker, text, "算子没有报 anim_rotate | " + text)
        start = text.index(marker) + len(marker)
        reported = tuple(float(value) for value in text[start:text.index(")", start)].split(","))
        self.assertTrue(same_f32(reported, self.result_at(0)["transform"]["rotate"]),
                        "GUI 的数与 CLI 算子报的数不是同一个 | GUI = %s | CLI = %s"
                        % (self.result_at(0)["transform"]["rotate"], list(reported)))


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
        ops = ["select:%d" % index,
               "grab:rotate:world:axis:0:%d,%d:%d,%d" % (px, py, px + 100, py)]
        cls.proc, cls.dump = gizmo_dump("drag.json", ops)
        cls.text = text_of(cls.proc)

    def test_the_drag_seed_is_the_bones_own_key(self):
        self.assertIsNotNone(self.dump, self.text)
        result = self.dump["results"][-1]
        self.assertEqual(result["kind"], "grab")
        self.assertTrue(result["ok"], self.text)
        self.assertTrue(result["edit_request"]["has_rotation"], self.text)
        expected = f32_normalize(key_at(MOTION, ROTATION_CHILD, FRAME)[2])
        self.assertTrue(same_f32(result["drag"]["start"]["rotate"], expected),
                        "拖拽种子不是键空间的数 | 种子 = %s | 期望 = %s | %s"
                        % (result["drag"]["start"]["rotate"], list(expected), self.text))

    def test_the_gizmo_was_actually_grabbed(self):
        self.assertIsNotNone(self.dump, self.text)
        result = self.dump["results"][-1]
        self.assertNotEqual(result["amount"], 0.0, self.text)
        self.assertNotEqual(result["bone_name"], "", self.text)


if __name__ == "__main__":
    unittest.main()
