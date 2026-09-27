#!/usr/bin/env python3
"""票 12：取样器**不依赖上游排序**的 C++ 单测目标驱动。

CLI 缝测不出这条：读侧 nanoem 对骨/形态/表示枠键都做了 qsort（nanoem.c:5322/5354/5480），
CLI 前面的取样器拿到的永远是升序 —— tests/test_04_eval.py 的 KeyOrderTest 只是那种 canary。
所以这里跑 src/eval 的单测可执行文件 build/motion_sampler_key_order_test.exe：
它把乱序的骨轨 / IK 开关轨**直接塞进内存里的 Motion**，绕开读侧。
未修前（按文件顺序扫 + break）它会失败：骨轨 1.5 而不是 6.0、IK 帧 15 是开而不是关（见票 12 Comments）。

二进制由 tools/build.bat 的默认目标构建；**缺了就算失败**（不 skip），否则这条缝会被悄悄忽略。
"""
import os
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
UNIT = os.path.join(BUILD, "motion_sampler_key_order_test.exe")


class MotionSamplerKeyOrderUnitTest(unittest.TestCase):
    """直接调 MotionSampler：乱序轨道上必须按帧号取段。"""

    def test_unit_target_is_built_and_passes(self):
        self.assertTrue(os.path.exists(UNIT), "单测目标没有构建出来：%s" % UNIT)
        proc = subprocess.run([UNIT], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=60)
        print(proc.stdout, end="")
        self.assertIn("6/6 检查通过", proc.stdout)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)


if __name__ == "__main__":
    unittest.main()
