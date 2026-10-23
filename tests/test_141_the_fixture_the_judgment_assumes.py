#!/usr/bin/env python3
"""票 18 削过：判「判别骨真的是付与子、付与親是 #1」那一条读的是 inspect 的人读文本（append_parent= 这一格），产品换一种同样正确的打印就红；夹具这一半由同模块里两条只读资产字节的用例担着。重新立的条件：付与親 / 付与率进机读出口（--api-json 或 dump 的 JSON 格）。"""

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
