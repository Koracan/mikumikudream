#!/usr/bin/env python3
import os
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
UNIT = os.path.join(BUILD, "motion_sampler_key_order_test.exe")


class MotionSamplerKeyOrderUnitTest(unittest.TestCase):
    def test_unit_target_is_built_and_passes(self):
        self.assertTrue(os.path.exists(UNIT), "the unit test target was not built: %s" % UNIT)
        proc = subprocess.run([UNIT], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=60)
        print(proc.stdout, end="")
        self.assertIn("15/15 检查通过", proc.stdout)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)


if __name__ == "__main__":
    unittest.main()
