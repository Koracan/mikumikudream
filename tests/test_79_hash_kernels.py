#!/usr/bin/env python3
"""两处哈希各一条判据：SHA-256 的两个内核逐字节一致，vendored BLAKE3 复现上游公布的向量。

两个内核的那一条是唯一没有任何编译器能替我们看的东西：加速的那条与每个没有那些指令的 CPU 会走的
那条，自己写自己的 64 轮，只有把它们对同一串字节各跑一遍才知道答案一样。向量那一半判的是 vendored
的字节到底是不是 BLAKE3（不是我们抄错一个 IV、也不是 SIMD 那一份与 portable 那一份不一样）。

两条都落在 tests/test_79_hash_kernels.cpp 编出来的那枚器械上，它自己判、用退出码说结论；这里只判
它的退出码与它有没有跑起来。机器没有那些指令时第一条是同一个内核跑两遍，器械自己会印出来。
"""
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
UNIT = os.path.join(BUILD, "hash_kernels_test.exe")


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

    def test_the_vendored_blake3_reproduces_the_published_vectors(self):
        self.assertEqual(0, run("blake3"),
                         "the vendored BLAKE3 does not reproduce the vectors its upstream publishes (the red line"
                         " above names the length, the published hash and what the code answered)")


if __name__ == "__main__":
    unittest.main(verbosity=2)
