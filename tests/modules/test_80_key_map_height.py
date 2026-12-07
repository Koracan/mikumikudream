#!/usr/bin/env python3
"""帧映射的高度不进签名，只在建表过深时的读写结果与删除后身份上露出；器械用退出码报结论。"""
import os
import subprocess
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if TESTS not in sys.path:
    sys.path.insert(0, TESTS)

import product_exe  # noqa: E402

UNIT = product_exe.unit("key_map_height_test")


class KeyMapHeightTest(unittest.TestCase):

    def setUp(self):
        self.assertTrue(os.path.isfile(UNIT), "the key map height selftest exe was not built: %s" % UNIT)

    def test_the_height_of_a_frame_map_follows_what_it_holds(self):
        proc = subprocess.run([UNIT], capture_output=True, text=True, encoding="utf-8", errors="replace")
        print(proc.stdout, end="")
        if proc.stderr:
            print(proc.stderr, end="", file=sys.stderr)
        self.assertEqual(0, proc.returncode,
                         "the frame map's height no longer follows the frames it holds (the red lines above name"
                         " which judgement broke)")


if __name__ == "__main__":
    unittest.main(verbosity=2)
