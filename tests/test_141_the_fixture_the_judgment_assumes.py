#!/usr/bin/env python3
"""夹具自己的形状：那两根骨头真的可分辨、那次归一化真的只差两个 ulp —— 判据假设的前提先自己站稳（这一类从来不起窗口）。

搬自下列窗口侧模块（搬的是位置：类、断言、期望值一个字没动）：
  * tests/test_19_ik_grab_key_space.py: FixtureShape, SamplerNormalization
"""
import os
import sys
import math
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root

from test_19_ik_grab_key_space import (
    CONTROL_BONE,
    FRAME,
    MODEL,
    MOTION,
    ROTATION_CHILD,
    f32,
    f32_normalize,
    field_of,
    inspect_bone_line,
    key_at,
    require_fixture,
    run_cli,
    ulp_distance,
)


class FixtureShapeTest(unittest.TestCase):
    def test_the_discriminating_bone_really_is_an_append_child(self):
        require_fixture()
        proc = run_cli("inspect", "--model", MODEL)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        text = proc.stdout + proc.stderr
        line = inspect_bone_line(text, ROTATION_CHILD)
        self.assertIsNotNone(line, "inspect reports no line for %s | %s" % (ROTATION_CHILD, text))
        parent = field_of(line, "append_parent=")
        ratio = field_of(line, "append_ratio=")
        self.assertEqual(parent, "1", "the 付与親 of the discriminating anchor has to be #1 (read %s)" % parent)
        self.assertAlmostEqual(float(ratio), 0.6, places=6, msg=line)
        control = inspect_bone_line(text, CONTROL_BONE)
        self.assertIsNotNone(control, "inspect reports no line for %s | %s" % (CONTROL_BONE, text))
        self.assertEqual(field_of(control, "append_parent="), "-1", "the negative control must not have a 付与親: %s" % control)

    def test_the_two_bones_have_identical_own_keys(self):
        require_fixture()
        child = key_at(MOTION, ROTATION_CHILD, FRAME)[2]
        control = key_at(MOTION, CONTROL_BONE, FRAME)[2]
        self.assertEqual(child, control, "the own keys of %s and %s differ => this pair is not a control" % (ROTATION_CHILD, CONTROL_BONE))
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
        self.assertEqual(max(ulps), 2, "the measurement differs by 2 ulp; read %s" % ulps)
