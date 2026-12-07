#!/usr/bin/env python3
"""两个 SHA-256 内核各自实现 64 轮，编译器检查不了它们是否一致：器械对同一串字节各跑一遍，用退出码报结论并判是否真的跑起来。"""
import os
import subprocess
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if TESTS not in sys.path:
    sys.path.insert(0, TESTS)

import product_exe  # noqa: E402

UNIT = product_exe.unit("hash_kernels_test")


def run(section):
    proc = subprocess.run([UNIT, section], capture_output=True, text=True, encoding="utf-8", errors="replace")
    print(proc.stdout, end="")
    if proc.stderr:
        print(proc.stderr, end="", file=sys.stderr)
    return proc.returncode


class HashKernelsTest(unittest.TestCase):

    def setUp(self):
        self.assertTrue(os.path.isfile(UNIT), "the hash kernels selftest exe was not built: %s" % UNIT)

    def test_the_two_sha256_kernels_agree_byte_for_byte(self):
        self.assertEqual(0, run("sha256"),
                         "the accelerated SHA-256 and the portable one do not agree (the red line above names the"
                         " length and both digests)")


if __name__ == "__main__":
    unittest.main(verbosity=2)
