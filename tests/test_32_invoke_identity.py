#!/usr/bin/env python3
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import ground_truth as gt  # noqa: E402

import tmp_root

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
UNIT = os.path.join(BUILD, "motion_edit_invoke_identity_test.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
WORK = tmp_root.tmp_dir("t32-invoke-identity")

#: 26 条身份检查 + 34 条算子声明检查（上下文规则 / 可见性 / 写编辑数据 / 执行路径 / 上下文副本，
#: 加上票 08 那 15 处"这条路不收它"的两半对账：路的规则按名拒它、而声明那格不写着这条路）。
EXPECTED_CHECKS = 60

BUILD_HINT = ("run mise run build first (or point MMDM_BUILD at another build directory); "
              "the target is motion_edit_invoke_identity_test, declared in src/operators/CMakeLists.txt")


def run_identity(model, motion, bone, frame, translation, rotation):
    out_dir = os.path.join(WORK, bone + "-" + str(frame))
    os.makedirs(out_dir, exist_ok=True)
    argv = [UNIT, model, motion, out_dir, bone, str(frame),
            repr(translation[0]), repr(translation[1]), repr(translation[2]),
            repr(rotation[0]), repr(rotation[1]), repr(rotation[2]), repr(rotation[3])]
    return subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace")


class InvokeIdentityUnitTest(unittest.TestCase):
    def assert_identity(self, label, model, motion, bone, frame, translation, rotation):
        self.assertTrue(os.path.exists(UNIT), "the unit test target was not built: %s (%s)" % (UNIT, BUILD_HINT))
        proc = run_identity(model, motion, bone, frame, translation, rotation)
        text = proc.stdout + proc.stderr
        print(text, end="")
        self.assertEqual(proc.returncode, 0, "%s: %s" % (label, text))
        self.assertIn("%d/%d 检查通过" % (EXPECTED_CHECKS, EXPECTED_CHECKS), text,
                      "%s: the check count is not %d all passed (deleting a check has to be red too)" % (label, EXPECTED_CHECKS))

    def test_fixture_single_leg_ik(self):
        self.assert_identity("single-leg-ik", os.path.join(FIXTURES, "single-leg-ik.pmx"),
                             os.path.join(FIXTURES, "single-leg-ik.vmd"), "左足ＩＫ", 15,
                             (0.25, -0.5, 0.125), (0.0, 0.0, 0.25881905, 0.96592583))

    def test_the_models_own_motion_fixture(self):
        self.assert_identity("miku-leg-ik-near-reach.vmd",
                             gt.require_miku(),
                             os.path.join(FIXTURES, "miku-leg-ik-near-reach.vmd"),
                             "頭", 10,
                             (0.25, -0.5, 0.125), (0.0, 0.0, 0.25881905, 0.96592583))


if __name__ == "__main__":
    unittest.main()
