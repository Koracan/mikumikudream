#!/usr/bin/env python3
import os
import subprocess
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if TESTS not in sys.path:
    sys.path.insert(0, TESTS)

import product_exe  # noqa: E402

UNIT = product_exe.unit("motion_sampler_key_order_test")


class MotionSamplerKeyOrderUnitTest(unittest.TestCase):
    def test_unit_target_is_built_and_passes(self):
        self.assertTrue(os.path.exists(UNIT), "the unit test target was not built: %s" % UNIT)
        proc = subprocess.run([UNIT], capture_output=True, text=True, encoding="utf-8",
                              errors="replace")
        print(proc.stdout, end="")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)


if __name__ == "__main__":
    unittest.main()
