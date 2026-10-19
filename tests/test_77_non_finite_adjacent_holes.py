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

from physics_invariants_support import (CHAIN,
                                        FIXTURES,
                                        NONFINITE_BODY,
                                        TMP,
                                        cli_exe)


# max_of 遇 NaN 返回另一个操作数，要两个实例才看得见；NaN 与任何数比较都是假，所以既不点名也没说法。
CHAIN_BODY = "リンク0"        # chain-hang 的 mode 1 刚体（夹具让 4/5 个关节越界）。
CHAIN_ANCHOR = "アンカー"      # chain-hang 的 mode 0 刚体（运动学；改它的系数不会把世界改发散）。
NONFINITE_SETTLING_SOURCE = os.path.join(FIXTURES, "single-body-drop.pmx")
SETTLING_LINE = re.compile(r"settling .*max per-step displacement=(?P<value>\S+)")
COEFFICIENT_VERDICT = "is NOT finite"


def patched_fixture(name, source, patches):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name + ".pmx")
    data = fixture_bytes.patched_body_floats(fixture_bytes.read_bytes(source), patches)
    with open(path, "wb") as handle:
        handle.write(data)
    return path


def coefficient_probe(name, model):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name + ".json")
    if os.path.isfile(path):
        os.remove(path)
    proc = subprocess.run([cli_exe(), "physics_probe", "--model", model, "--motion",
                           os.path.join(FIXTURES, "chain-hang.vmd"), "--frames", "2", "--output", path],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT)
    report = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            report = json.load(handle)
    return proc, report


def is_non_finite_reading(token):
    try:
        return not math.isfinite(float(token))
    except ValueError:
        return True


def two_instance_settling(name, model):
    proc = subprocess.run([cli_exe(), "physics_probe", "--model", model, "--model2",
                           NONFINITE_SETTLING_SOURCE, "--model2_offset", "3,0,0", "--frames", "2"],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT)
    match = SETTLING_LINE.search(text_of(proc))
    return proc, (match.group("value") if match else None)


class TheSettlingReadingDoesNotEraseANonFiniteMeasurementTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.nan_model = patched_fixture("nan-position", NONFINITE_SETTLING_SOURCE,
                                        [(NONFINITE_BODY, "position[0]", float("nan"))])
        cls.nan_proc, cls.nan_value = two_instance_settling("settling-nan", cls.nan_model)
        cls.clean_proc, cls.clean_value = two_instance_settling("settling-clean",
                                                                NONFINITE_SETTLING_SOURCE)
        if cls.nan_value is None or cls.clean_value is None:
            raise AssertionError("cannot read the settling line:\n%s\n%s"
                                 % (text_of(cls.nan_proc)[:800], text_of(cls.clean_proc)[:800]))

    def test_the_seam_really_put_a_non_finite_body_in_the_world(self):
        text = text_of(self.nan_proc)
        self.assertIn("dynamic bodies=2", text, "the two instances each have one dynamic rigid body:\n" + text[:800])
        self.assertIn("physics produced non-finite body position values", text,
                      "the injection did not really put a non-finite rigid body into the world:\n" + text[:800])

    def test_a_non_finite_displacement_is_not_erased_by_the_next_finite_body(self):
        self.assertTrue(is_non_finite_reading(self.nan_value),
                        "the non-finite displacement was pushed out by the finite rigid body behind it (the reading came out as %r): %s"
                        % (self.nan_value, text_of(self.nan_proc)[:800]))

    def test_the_control_run_reads_a_finite_displacement(self):
        self.assertFalse(is_non_finite_reading(self.clean_value),
                         "the reading of the clean run must not be non-finite: %r" % (self.clean_value,))
        self.assertGreater(float(self.clean_value), 0.0,
                           "the clean run has to measure a real displacement: %r" % (self.clean_value,))

    def test_the_seam_did_not_turn_the_other_two_settling_readings_non_finite(self):
        text = text_of(self.nan_proc)
        for field in ("max |linear velocity|", "max |angular velocity|"):
            match = re.search(re.escape(field) + r"=(?P<value>\S+)", text)
            self.assertIsNotNone(match, "cannot read %s: %s" % (field, text[:800]))
            self.assertFalse(is_non_finite_reading(match.group("value")),
                             "%s also became non-finite -- that means what moved is not the thing being judged: %r"
                             % (field, match.group("value")))


class TheRigidBodyCoefficientsAreNamedWhenTheyAreNotFiniteTest(unittest.TestCase):

    # (报告里的字段名, PMX 里的字段名, 刚体名)：PMX 的线性阻尼那一段叫 move_damping，报告里叫 linear_damping。
    CASES = (("friction", "friction", CHAIN_BODY),
             ("restitution", "restitution", CHAIN_BODY),
             ("linear_damping", "move_damping", CHAIN_ANCHOR))

    @classmethod
    def setUpClass(cls):
        cls.runs = {}
        for field, pmx_field, body in cls.CASES:
            model = patched_fixture("nonfinite-" + field, CHAIN,
                                    [(body, pmx_field + "[0]", float("nan"))])
            cls.runs[field] = (body, coefficient_probe("coefficient-" + field, model))
        cls.clean_proc, cls.clean_report = coefficient_probe("coefficient-clean", CHAIN)

    def test_each_non_finite_coefficient_is_named_with_its_field(self):
        for field, (body, (proc, _report)) in self.runs.items():
            text = text_of(proc)
            self.assertEqual(proc.returncode, 0, "this run should have finished as usual:\n" + text[:1200])
            lines = [row for row in text.splitlines() if COEFFICIENT_VERDICT in row]
            self.assertTrue(lines, "%s is NaN, yet not one sentence names it:\n%s" % (field, text[:1200]))
            line = lines[0]
            self.assertIn(field, line, "the naming does not say which field: %s" % line)
            self.assertIn(body, line, "the naming does not say which rigid body: %s" % line)

    def test_a_non_finite_damping_is_not_reported_as_a_bullet_clamp(self):
        text = text_of(self.runs["linear_damping"][1][0])
        self.assertNotIn("clamps it to nan", text,
                         "a non-finite value was described as clamped to NaN by Bullet -- clamping is a comparison too, so that statement is wrong:\n" + text[:1200])
        self.assertNotIn("clamps it to", text, "a non-finite damping must not take the clamping verdict:\n" + text[:1200])

    def test_the_clean_run_names_nothing(self):
        self.assertNotIn(COEFFICIENT_VERDICT, text_of(self.clean_proc),
                         "the clean run reports non-finite too -- that means this criterion is not triggered by the seam")

    def test_the_seam_only_moved_the_field_it_names(self):
        changed = {"friction": "friction_effective", "restitution": "restitution_effective",
                   "linear_damping": "linear_damping_effective"}
        for field, (_body, (_proc, report)) in self.runs.items():
            self.assertIsNotNone(report, field)
            patched_by_index = {entry["index"]: entry for entry in report["rigid_bodies"]}
            for entry in self.clean_report["rigid_bodies"]:
                other = patched_by_index[entry["index"]]
                for key in ("linear_damping_effective", "angular_damping_effective", "friction_effective",
                            "restitution_effective", "mass", "mode", "initial_position"):
                    if key == changed[field]:
                        continue
                    self.assertEqual(entry[key], other[key],
                                     "%s: changed %s, and the %s of rigid body %s changed with it"
                                     % (field, field, entry["index"], key))

    def test_the_probe_drops_the_report_warnings_when_it_refuses_a_diverged_run(self):
        model = patched_fixture("nonfinite-damping-mode1", CHAIN,
                                [(CHAIN_BODY, "move_damping[0]", float("nan"))])
        proc, _report = coefficient_probe("coefficient-damping-mode1", model)
        text = text_of(proc)
        self.assertIn("physics produced non-finite body position values", text,
                      "the NaN damping on this rigid body was supposed to send the world diverging:\n" + text[:1200])
        self.assertNotIn("clamps it to", text, "the diverging branch must not produce a wrong statement:\n" + text[:1200])
        self.assertNotIn(COEFFICIENT_VERDICT, text,
                         "the probe now prints report.warnings into the log -- rewrite this criterion as a visible naming:\n"
                         + text[:1200])

if __name__ == "__main__":
    unittest.main(verbosity=2)
