#!/usr/bin/env python3
"""票 19：删了 1 条断言（探针自报的「15/15 检查通过」）：检查条数是器械的话术，留下的是它自己的退出码。重新立的条件：探针不再以退出码报它的结论。"""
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
                              errors="replace")
        print(proc.stdout, end="")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)


if __name__ == "__main__":
    unittest.main()
