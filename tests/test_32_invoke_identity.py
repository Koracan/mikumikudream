#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 32：**两条入口产出的动作逐位相同**的 C++ 单测驱动（execute vs invoke）。

CLI 缝测不出这条判据：CLI 只走 execute，Python 的 invoke_operator 是 NotImplementedError
（src/cli/embedded_python.cpp:313-324），GUI 的会话是别人的。所以判据的载体是
build/motion_edit_invoke_identity_test.exe（源文件 tests/test_32_invoke_identity.cpp，
目标声明在 src/operators/CMakeLists.txt —— 与 tests/test_12_motion_sampler_key_order.cpp 同一个形状）。

二进制**缺了就算失败，不 skip**（照 tests/test_12_key_order.py:24-30）：否则这条缝会被悄悄忽略。
本文件跑两遍：一份样机（单腿 IK）与一份真实采集（那份第三方动作见证 / （数量按政策移除）骨记录 / （数量按政策移除））。

跑法：<python> tests/run_all.py（或 cmd //c tools\\test.bat）
"""
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import ground_truth as gt  # noqa: E402  —— 真值现场定位的**唯一**实现（票 01）

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
UNIT = os.path.join(BUILD, "motion_edit_invoke_identity_test.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
WORK = os.path.join(ROOT, "build", "t32_invoke_identity")
# ★ 票 51 ★ 这里原来有两条第三方采集的常量：那条"真实采集"用例改读**库内**动作 +
# 完整人物模型（gt.require_miku()），见它自己的注释。

# 这份单测的检查数（删掉一条检查必须让这一条红，而不是「看起来还是绿的」）。
EXPECTED_CHECKS = 26

BUILD_HINT = ("先 cmd //c \"tools\\build.bat\"（或设 MMDM_BUILD 指向别的构建目录）；"
              "目标名 motion_edit_invoke_identity_test，声明在 src/operators/CMakeLists.txt")


def run_identity(model, motion, bone, frame, translation, rotation):
    out_dir = os.path.join(WORK, bone + "-" + str(frame))
    os.makedirs(out_dir, exist_ok=True)
    argv = [UNIT, model, motion, out_dir, bone, str(frame),
            repr(translation[0]), repr(translation[1]), repr(translation[2]),
            repr(rotation[0]), repr(rotation[1]), repr(rotation[2]), repr(rotation[3])]
    return subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace")


class InvokeIdentityUnitTest(unittest.TestCase):
    def assert_identity(self, label, model, motion, bone, frame, translation, rotation):
        self.assertTrue(os.path.exists(UNIT), "单测目标没有构建出来：%s（%s）" % (UNIT, BUILD_HINT))
        proc = run_identity(model, motion, bone, frame, translation, rotation)
        text = proc.stdout + proc.stderr
        print(text, end="")
        self.assertEqual(proc.returncode, 0, "%s：%s" % (label, text))
        self.assertIn("%d/%d 检查通过" % (EXPECTED_CHECKS, EXPECTED_CHECKS), text,
                      "%s：检查数不是 %d 条全过（删检查也要红）" % (label, EXPECTED_CHECKS))

    def test_fixture_single_leg_ik(self):
        self.assert_identity("single-leg-ik", os.path.join(FIXTURES, "single-leg-ik.pmx"),
                             os.path.join(FIXTURES, "single-leg-ik.vmd"), "左足ＩＫ", 15,
                             (0.25, -0.5, 0.125), (0.0, 0.0, 0.25881905, 0.96592583))

    def test_the_models_own_motion_fixture(self):
        """★ 票 51 ★ 换成**库内**那份能驱动本模型的动作（一轨 左足ＩＫ、帧 0..120 逐帧稠密）：
        判据没改（execute 与 invoke 在同一份输入上逐位相同），只是输入的来路从第三方采集换成了库内字节。
        （历史触发点；见证已按政策移除，数字不可再生、不再作为判据）
        """
        self.assert_identity("miku-leg-ik-near-reach.vmd",
                             gt.require_miku(),
                             os.path.join(FIXTURES, "miku-leg-ik-near-reach.vmd"),
                             "頭", 10,
                             (0.25, -0.5, 0.125), (0.0, 0.0, 0.25881905, 0.96592583))


if __name__ == "__main__":
    unittest.main()
