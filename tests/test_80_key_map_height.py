#!/usr/bin/env python3
"""一处事实一条判据：帧映射的高度由它持有的帧决定。

高度不进任何签名，它只露在两处：一个表建不出那么深的层时，那个帧的读与删答什么；以及同一批记录不论
怎么写进去、之后又怎么删回原样，身份是不是同一枚。判据落在 tests/test_80_key_map_height.cpp 编出来的
那枚器械上，它自己判、用退出码说结论；这里只判它的退出码与它有没有跑起来。
"""
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
UNIT = os.path.join(BUILD, "key_map_height_test.exe")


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
