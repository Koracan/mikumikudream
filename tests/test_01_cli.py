#!/usr/bin/env python3
"""票 01 的 CLI 缝测试：只通过 subprocess 跑 mmdm，断言退出码与 stdout/stderr（plan §7）。

被构建的 mmdm 路径从环境变量 MMDM_EXE 拿（tests/run_all.py 设置）。
"""
import os
import subprocess
import unittest

MMDM = os.environ.get("MMDM_EXE") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "build", "mmdm.exe")

EXE_SUFFIX = ".exe" if os.name == "nt" else ""


def run_mmdm(*argv, timeout=300):
    """跑一次 mmdm，返回 CompletedProcess（stdout/stderr 已解码）。"""
    return subprocess.run(
        [MMDM, *argv],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        cwd=os.path.dirname(os.path.abspath(__file__)),
    )


class VersionTest(unittest.TestCase):
    def test_version_flag_exits_zero_and_reports_linked_bullet(self):
        p = run_mmdm("--version")
        self.assertEqual(p.returncode, 0, "stderr=%r" % p.stderr)
        out = p.stdout + p.stderr
        self.assertIn("MikuMikuDream", out)
        # 必须能看出链接进来的是 Bullet 2.76（issue 01 验收项）
        self.assertIn("BT_BULLET_VERSION=276", out)
        self.assertIn("Bullet 2.76", out)

    def test_version_operator_matches_version_flag(self):
        flag = run_mmdm("--version")
        op = run_mmdm("version")
        self.assertEqual(op.returncode, 0, "stderr=%r" % op.stderr)
        bullet_flag = [l for l in flag.stdout.splitlines() if "BT_BULLET_VERSION" in l]
        bullet_op = [l for l in op.stdout.splitlines() if "BT_BULLET_VERSION" in l]
        self.assertTrue(bullet_flag and bullet_op)
        self.assertEqual(bullet_flag, bullet_op)


class HelpTest(unittest.TestCase):
    def test_help_exits_zero_and_lists_version(self):
        p = run_mmdm("--help")
        self.assertEqual(p.returncode, 0, "stderr=%r" % p.stderr)
        self.assertIn("usage", p.stdout)
        self.assertIn("version", p.stdout)
        self.assertIn("physics_selftest", p.stdout)


class ArgumentErrorTest(unittest.TestCase):
    def test_unknown_operator_exits_nonzero(self):
        p = run_mmdm("no_such_operator")
        self.assertNotEqual(p.returncode, 0)
        self.assertNotIn("Traceback", p.stderr)
        self.assertIn("unknown operator", p.stderr + p.stdout)

    def test_unknown_parameter_exits_nonzero(self):
        p = run_mmdm("version", "--bogus", "1")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("no parameter --bogus", p.stderr + p.stdout)

    def test_unknown_global_option_exits_nonzero(self):
        p = run_mmdm("--definitely-not-an-option")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("unknown global option", p.stderr + p.stdout)


class PhysicsSelftestTest(unittest.TestCase):
    """physics_selftest：MMD 重力约定下的单刚体下落 + 阻尼夹取（plan §5、issue 01 验收项）。"""

    def test_selftest_is_green_and_reports_fixed_substeps(self):
        p = run_mmdm("physics_selftest")
        out = p.stdout + p.stderr
        self.assertEqual(p.returncode, 0, out)
        self.assertNotIn("[FAIL]", out)
        # 子步数 N 必须写出来（plan §6：N 进报告）
        self.assertIn("N=180", out)
        # 五条以上断言全绿
        self.assertGreaterEqual(out.count("[OK]"), 5)
        # 链接进来的必须是 2.76，且越界阻尼被夹取
        self.assertIn("BT_BULLET_VERSION=276", out)
        self.assertIn("clamped to 1.0", out)
        self.assertIn("half height", out)

    def test_substeps_parameter_is_honoured(self):
        p = run_mmdm("physics_selftest", "--substeps", "300")
        out = p.stdout + p.stderr
        self.assertEqual(p.returncode, 0, out)
        self.assertIn("N=300", out)
        self.assertNotIn("[FAIL]", out)

    def test_bad_substeps_exits_nonzero(self):
        p = run_mmdm("physics_selftest", "--substeps", "abc")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("[FAIL]", p.stdout + p.stderr)

    def test_unknown_profile_warns_but_still_passes(self):
        # 具名 profile 是票 05 的产物；本票要给 WARN 但正常跑完。
        p = run_mmdm("physics_selftest", "--profile", "does-not-exist-yet")
        out = p.stdout + p.stderr
        self.assertEqual(p.returncode, 0, out)
        self.assertIn("[WARN]", out)
        self.assertIn("N=180", out)

    def test_builtin_profile_runs(self):
        p = run_mmdm("physics_selftest", "--profile", "builtin")
        out = p.stdout + p.stderr
        self.assertEqual(p.returncode, 0, out)
        self.assertNotIn("[FAIL]", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
