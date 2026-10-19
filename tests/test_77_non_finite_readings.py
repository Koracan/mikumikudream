#!/usr/bin/env python3
import json
import math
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

import fixture_bytes  # noqa: E402  资产读写的唯一实现：判据只读夹具，改动只在副本上
from test_13_gui_shell import (gui_environment, launch_key, produces_product,  # noqa: E402
                                text_of, SAME_COMMAND)

import tmp_root

from physics_invariants_support import (FIXTURES,
                                        NONFINITE_BODY,
                                        NONFINITE_BONE,
                                        NONFINITE_CHANNEL_SIZE,
                                        NONFINITE_FIXTURE,
                                        NONFINITE_GATE_ENV,
                                        NONFINITE_GATE_LINE,
                                        TMP,
                                        cli_exe,
                                        probe_cli)


FEASIBILITY_LINE = re.compile(
    r"feasibility \(zero tolerance[^)]*\), pre-roll end frame -?\d+: translation "
    r"(?P<violating>\d+)/(?P<judged>\d+) out of range")


def feasibility_counts(text):
    for line in text.splitlines():
        match = FEASIBILITY_LINE.search(line)
        if match:
            return int(match.group("violating")), int(match.group("judged"))
    return None




class ANonFiniteMeasurementIsVisibleTest(unittest.TestCase):
    """NaN 与任何数比较都是假，excess > worst 与 worst > 0 也假 ⇒ 零容差的盒子会静默放过它。"""

    @classmethod
    def setUpClass(cls):
        cls.clean_proc = probe_cli("nan-clean", [])
        cls.nan_proc = probe_cli("nan-corrupt", ["--corrupt_nan", "1"])
        cls.clean = feasibility_counts(text_of(cls.clean_proc))
        cls.nan = feasibility_counts(text_of(cls.nan_proc))
        if cls.clean is None or cls.nan is None:
            raise AssertionError("cannot read the feasibility line:\n%s" % text_of(cls.clean_proc))

    def test_the_clean_run_reports_the_asset_s_own_violations(self):
        violating, judged = self.clean
        self.assertEqual(judged, 5, "chain-hang has 5 joints: %r" % (self.clean,))
        self.assertLess(violating, judged,
                        "the clean run must leave joints that do not go out of bounds, otherwise this criterion cannot see a difference: %r" % (self.clean,))

    def test_a_nan_measurement_is_counted_as_out_of_range(self):
        self.assertEqual(self.nan[1], self.clean[1],
                         "the injection must not change the number of judged joints: %r vs %r" % (self.nan, self.clean))
        self.assertEqual(self.nan[0], self.clean[0] + 1,
                         "a NaN was read as inside the box: in a zero-tolerance box it has to count as out of bounds (%r vs %r)"
                         % (self.nan, self.clean))
        self.assertIn("--corrupt_nan 1", text_of(self.nan_proc),
                      "the injection has to name itself (otherwise this run looks like a normal one)")



# 位置非有限会先被探针那条 body position 必须有限的检查拦住；朝向非有限、位置有限才到得了写回那一端。



def nan_writeback_fixture():
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "nan-writeback.pmx")
    data = fixture_bytes.patched_body_floats(
        fixture_bytes.read_bytes(NONFINITE_FIXTURE), [(NONFINITE_BODY, "rotation[0]", float("nan"))])
    with open(path, "wb") as handle:
        handle.write(data)
    return path


def nonfinite_writeback_probe(name, model=None, red_arm=False):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name + ".json")
    if os.path.isfile(path):
        os.remove(path)
    env = dict(os.environ)
    env.pop(NONFINITE_GATE_ENV, None)
    if red_arm:
        env[NONFINITE_GATE_ENV] = "1"
    proc = subprocess.run([cli_exe(), "physics_probe", "--model", model or NONFINITE_FIXTURE,
                           "--frames", "2", "--output", path],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT, env=env)
    report = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            report = json.load(handle)
    return proc, report


def nonfinite_channel_reading(report, frame=0, bone=NONFINITE_BONE):
    reading = report["frames"][frame]["bones"][bone]
    assert len(reading) == NONFINITE_CHANNEL_SIZE, "the shape of the pose-channel reading changed: %r" % (reading,)
    return reading


def quat_length(reading):
    return (reading[3] ** 2 + reading[4] ** 2 + reading[5] ** 2 + reading[6] ** 2) ** 0.5


class TheWriteBackEndHasANonFiniteGateTest(unittest.TestCase):
    """JSON 打印器把非有限值印成 0（json::number），去掉闸门就看到一个看起来正常的 0、physics_driven=1。"""

    @classmethod
    def setUpClass(cls):
        cls.injected = nan_writeback_fixture()
        cls.gated_proc, cls.gated = nonfinite_writeback_probe("writeback-gated", model=cls.injected)
        cls.red_proc, cls.red = nonfinite_writeback_probe("writeback-red", model=cls.injected, red_arm=True)
        cls.clean_proc, cls.clean = nonfinite_writeback_probe("writeback-clean")
        for label, proc, report in (("the gated run", cls.gated_proc, cls.gated),
                                    ("the red-arm run", cls.red_proc, cls.red),
                                    ("the non-injected positive control", cls.clean_proc, cls.clean)):
            if report is None:
                raise AssertionError("%s did not write --output (rc=%s):\n%s"
                                     % (label, proc.returncode, text_of(proc)[:1200]))

    def test_the_gate_names_the_body_and_the_bone_it_refused(self):
        text = text_of(self.gated_proc)
        self.assertIn(NONFINITE_GATE_LINE, text,
                      "the gate did not name what it refused (naming is the half this criterion judges):\n" + text[:2000])
        line = [row for row in text.splitlines() if NONFINITE_GATE_LINE in row][0]
        for token in ("rigid body 1", NONFINITE_BODY, "bone %d" % NONFINITE_BONE, "mode physics",
                      "frame 0", "NOT finite"):
            self.assertIn(token, line, "the verdict is missing %r:\n%s" % (token, line))
        self.assertNotIn(NONFINITE_GATE_LINE, text_of(self.clean_proc),
                         "the run without the injection reported the gate too -- that means the gate is not triggered by the injection")

    def test_the_pose_channel_keeps_the_finite_fk_pose(self):
        reading = nonfinite_channel_reading(self.gated)
        self.assertFalse(reading[7], "the gate let it through: this bone is still marked physics_driven: %r" % (reading,))
        self.assertTrue(all(float(component) == float(component) for component in reading[:7]),
                        "a NaN was left in the pose channel: %r" % (reading,))
        self.assertAlmostEqual(quat_length(reading), 1.0, places=6,
                               msg="what remains after the gate has to be a real pose (a unit quaternion): %r" % (reading,))
        self.assertGreater(abs(reading[1]), 1.0e-3,
                           "the position of the FK pose has to be non-zero (otherwise not-written-back and wrote-back-zero cannot be told apart): %r" % (reading,))

    def test_the_clean_run_proves_the_write_back_normally_happens(self):
        reading = nonfinite_channel_reading(self.clean)
        self.assertTrue(reading[7],
                        "in the non-injected run this rigid body has to be written back as usual (otherwise the not-written-back criterion above has no discriminating power): %r"
                        % (reading,))

    def test_without_the_gate_the_non_finite_lands_in_the_channel(self):
        text = text_of(self.red_proc)
        self.assertNotIn(NONFINITE_GATE_LINE, text, "the switch was set yet the gate is still reported:\n" + text[:1200])
        reading = nonfinite_channel_reading(self.red)
        self.assertTrue(reading[7], "with the gate removed the write-back did not happen: %r" % (reading,))
        self.assertNotAlmostEqual(quat_length(reading), 1.0, places=6,
                                  msg="with the gate removed the channel should hold that non-finite write-back (the quaternion length is no longer 1): %r"
                                      % (reading,))
        self.assertEqual(reading[0:7], [0.0] * 7,
                         "the red-arm readings should be the non-finite values washed into 0 by the JSON printer (both position and quaternion): %r" % (reading,))

    def test_the_old_seam_really_cannot_reach_the_write_back(self):
        proc = probe_cli("nan-no-writeback", ["--corrupt_nan", "1"])
        text = text_of(proc)
        self.assertNotIn(NONFINITE_GATE_LINE, text,
                         "the NaN of --corrupt_nan claimed to have reached the write-back end:\n" + text[:1200])
        self.assertIn("physics produced non-finite body position values", text,
                      "the shape of the result of the old-seam run changed:\n" + text[:1200])


# VMD 关键帧就是 IEEE 浮点，读侧不校验有限性，损坏或手改的动作会原样进求值器。
NONFINITE_MOTION_SOURCE = os.path.join(FIXTURES, "single-body-drop.vmd")
NONFINITE_BAKE_MODEL = os.path.join(FIXTURES, "single-body-drop.pmx")
VMD_POSITION_OFFSET = 19          # 骨键里 position(3f) 的偏移：name[15] + frame u32。
BAKE_GATE_ENV = "MMDM_BAKE_NO_NONFINITE_GATE"
BAKE_GATE_LINE = "produced non-finite numbers"


def nan_motion_fixture():
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "nan-motion.vmd")
    data = bytearray(fixture_bytes.read_bytes(NONFINITE_MOTION_SOURCE))
    first = fixture_bytes.vmd(bytes(data))["bone_keys"][0]
    struct.pack_into("<f", data, first["offset"] + VMD_POSITION_OFFSET, float("nan"))
    with open(path, "wb") as handle:
        handle.write(bytes(data))
    return path, first["name"], first["frame"]


def nonfinite_bake_probe(name, motion, red_arm=False):
    out = os.path.join(TMP, name)
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out, exist_ok=True)
    env = dict(os.environ)
    env.pop(BAKE_GATE_ENV, None)
    if red_arm:
        env[BAKE_GATE_ENV] = "1"
    truth = os.path.join(out, "truth.jsonl")
    proc = subprocess.run([cli_exe(), "bake", "--model", NONFINITE_BAKE_MODEL, "--motion", motion,
                           "--output-dir", out, "--start", "0", "--end", "2",
                           "--ground-truth", truth],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT, env=env)
    return proc, out, truth


def baked_products(out):
    if not os.path.isdir(out):
        return []
    return sorted(os.path.join(out, name) for name in os.listdir(out))


def vmd_non_finite_keys(path):
    parsed = fixture_bytes.vmd(fixture_bytes.read_bytes(path))
    bad = []
    for key in parsed["bone_keys"]:
        values = tuple(key["position"]) + tuple(key["rotation"])
        if not all(math.isfinite(value) for value in values):
            bad.append((key["name"], key["frame"]))
    return bad


class TheEvaluationRangeHasANonFiniteGateTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.motion, cls.bone_name, cls.bone_frame = nan_motion_fixture()
        cls.gated_proc, cls.gated_out, cls.gated_truth = nonfinite_bake_probe("nan-bake-gated", cls.motion)
        cls.red_proc, cls.red_out, cls.red_truth = nonfinite_bake_probe("nan-bake-red", cls.motion, red_arm=True)
        cls.clean_proc, cls.clean_out, cls.clean_truth = nonfinite_bake_probe("nan-bake-clean",
                                                                             NONFINITE_MOTION_SOURCE)

    def test_the_gate_names_the_frame_and_the_bone(self):
        text = text_of(self.gated_proc)
        self.assertNotEqual(self.gated_proc.returncode, 0,
                            "the non-finite evaluation range ran green:\n" + text[:2000])
        self.assertIn(BAKE_GATE_LINE, text, "the gate named nothing:\n" + text[:2000])
        line = [row for row in text.splitlines() if BAKE_GATE_LINE in row][0]
        self.assertIn("frame %d" % self.bone_frame, line)
        self.assertIn("bone 0", line)
        self.assertIn(self.bone_name, line)
        self.assertIn("position", line)
        self.assertIn("NO product", line)

    def test_the_refused_bake_writes_no_product(self):
        self.assertEqual([], baked_products(self.gated_out),
                         "the refusing run left a product behind: %r" % (baked_products(self.gated_out),))
        self.assertFalse(os.path.isfile(self.gated_truth), "the refusing run still wrote --ground-truth")

    def test_the_clean_bake_writes_products_and_none_of_them_carries_a_non_finite_number(self):
        self.assertEqual(self.clean_proc.returncode, 0, text_of(self.clean_proc)[:2000])
        products = baked_products(self.clean_out)
        names = [os.path.basename(path) for path in products]
        self.assertTrue(any(name.endswith("_baked.vmd") for name in names), names)
        self.assertIn("manifest.json", names, names)
        self.assertTrue(os.path.isfile(self.clean_truth))
        vmd = [path for path in products if path.endswith(".vmd")][0]
        self.assertEqual([], vmd_non_finite_keys(vmd), "the VMD of the clean run holds non-finite floats")
        for path in products + [self.clean_truth]:
            raw = fixture_bytes.read_bytes(path)
            self.assertNotIn(b"nan", raw.lower(), path)
            self.assertNotIn(b"inf", raw.lower(), path)

    def test_without_the_gate_the_product_carries_the_non_finite_value(self):
        self.assertEqual(self.red_proc.returncode, 0,
                         "with the gate removed this run should run as usual (that is the whole point of the red arm):\n"
                         + text_of(self.red_proc)[:2000])
        vmd = [path for path in baked_products(self.red_out) if path.endswith(".vmd")]
        self.assertEqual(1, len(vmd), baked_products(self.red_out))
        bad = vmd_non_finite_keys(vmd[0])
        self.assertTrue(bad, "with the gate removed the VMD should hold non-finite floats (otherwise this criterion spins on nothing)")
        self.assertIn((self.bone_name, self.bone_frame), bad,
                      "the injected bone is not among the non-finite keys: %r" % (bad,))
        raw = fixture_bytes.read_bytes(self.red_truth)
        self.assertNotIn(b"nan", raw.lower(),
                         "nan showed up in the --ground-truth JSON: the json::number reading changed,"
                         "so this criterion (whose product side looks at binary floats, not text) has to be looked at again")

    def test_the_red_arm_only_moved_the_injected_key(self):
        clean_vmd = [path for path in baked_products(self.clean_out) if path.endswith(".vmd")][0]
        red_vmd = [path for path in baked_products(self.red_out) if path.endswith(".vmd")][0]
        clean_keys = [(key["name"], key["frame"])
                      for key in fixture_bytes.vmd(fixture_bytes.read_bytes(clean_vmd))["bone_keys"]]
        red_keys = [(key["name"], key["frame"])
                    for key in fixture_bytes.vmd(fixture_bytes.read_bytes(red_vmd))["bone_keys"]]
        self.assertEqual(clean_keys, red_keys, "the red arm changed the key set (so it is not just a different number)")
        self.assertEqual([], vmd_non_finite_keys(clean_vmd))

if __name__ == "__main__":
    unittest.main(verbosity=2)
