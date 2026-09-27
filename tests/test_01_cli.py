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


if __name__ == "__main__":
    unittest.main(verbosity=2)
