#!/usr/bin/env python3
import os
import re
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TEST_BAT = os.path.join(ROOT, "tools", "test.bat")
PIN_CHECK = os.path.join(ROOT, "tools", "verify_python_pin.py")
PYTHON_PREFIX = os.path.dirname(os.path.abspath(sys.executable))
TMP = os.path.join(ROOT, "build", "test-tmp", "tools-test-bat")

STUB_RUN_ALL = '''import os
import sys

marker = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ran-tests.marker")
with open(marker, "w", encoding="utf-8") as handle:
    handle.write("ran" + chr(10))
print("[stub] run_all ran with", sys.argv[1:])
sys.exit(0)
'''


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\r\n") as handle:
        handle.write(text)


def make_fake_repo(name, build_rc):
    repo = os.path.join(TMP, name)
    shutil.rmtree(repo, ignore_errors=True)
    os.makedirs(os.path.join(repo, "build"))
    os.makedirs(os.path.join(repo, "tools"))
    shutil.copyfile(TEST_BAT, os.path.join(repo, "tools", "test.bat"))
    shutil.copyfile(PIN_CHECK, os.path.join(repo, "tools", "verify_python_pin.py"))
    _write(os.path.join(repo, "tools", "build.bat"),
           "@echo off\necho [fake build.bat] rc=" + build_rc + "\nexit /b " + build_rc + "\n")
    stub = os.path.join(repo, "tests", "run_all.py")
    os.makedirs(os.path.dirname(stub), exist_ok=True)
    with open(stub, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(STUB_RUN_ALL)
    with open(os.path.join(repo, "build", "mmdm.exe"), "wb") as handle:
        handle.write(b"dummy\n")
    return repo, os.path.join(repo, "ran-tests.marker")


def break_pin_check(repo, version="0.0.0"):
    path = os.path.join(repo, "tools", "verify_python_pin.py")
    with open(path, "r", encoding="utf-8") as handle:
        text = handle.read()
    replaced = re.sub(r'^PIN_VERSION = "[^"]*"', 'PIN_VERSION = "%s"' % version, text,
                      count=1, flags=re.M)
    assert replaced != text, "没改到 PIN_VERSION"
    with open(path, "w", encoding="utf-8", newline=chr(10)) as handle:
        handle.write(replaced)
    return path


def run_test_bat(repo, extra_env=None, extra=()):
    env = dict(os.environ)
    env["MMDM_PYTHON_ROOT"] = PYTHON_PREFIX
    env.update(extra_env or {})
    proc = subprocess.run([env.get("COMSPEC", "cmd.exe"), "/c",
                           os.path.join("tools", "test.bat"), *extra],
                          cwd=repo, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=120, env=env)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


@unittest.skipUnless(os.name == "nt", "tools/test.bat 只在 Windows 上有意义")
class TestBatFailureContractTest(unittest.TestCase):
    def test_build_failure_blocks_tests(self):
        repo, marker = make_fake_repo("build-fail", "1")
        rc, out = run_test_bat(repo)
        self.assertEqual(rc, 2, out)
        self.assertFalse(os.path.exists(marker), "构建失败却把测试跑起来了：%s" % out)
        self.assertIn("build failed", out)
        self.assertIn("tests were not run", out)
        self.assertNotIn("[OK] tests", out)
        self.assertNotIn("[stub] run_all", out)

    def test_negative_build_rc_is_still_a_failure(self):
        repo, marker = make_fake_repo("build-neg", "-1")
        rc, out = run_test_bat(repo)
        self.assertEqual(rc, 2, out)
        self.assertFalse(os.path.exists(marker), "rc=-1 被当成成功、测试跑了：%s" % out)
        self.assertIn("rc=-1", out)

    def test_build_rc_is_reported_in_the_message(self):
        repo, marker = make_fake_repo("build-rc3", "3")
        rc, out = run_test_bat(repo)
        self.assertEqual(rc, 2, out)
        self.assertIn("rc=3", out, "失败信息要带 build.bat 的真实退出码")
        self.assertFalse(os.path.exists(marker))

    def test_a_bad_python_prefix_blocks_the_build_and_the_tests(self):
        repo, marker = make_fake_repo("py-pin-bad", "0")
        empty = os.path.join(repo, "no-such-prefix")
        rc, out = run_test_bat(repo, extra_env={"MMDM_PYTHON_ROOT": empty})
        self.assertEqual(rc, 1, out)
        self.assertFalse(os.path.exists(marker), "pin 没过却把测试跑起来了：%s" % out)
        self.assertIn("[FAIL]", out)
        self.assertIn("python not found", out)
        self.assertIn(os.path.join(empty, "python.exe"), out)
        self.assertNotIn("[OK] tests", out)
        self.assertNotIn("[stub] run_all", out)
        self.assertNotIn("[INFO] run tests", out)

    def test_a_wrong_pin_version_blocks_the_tests(self):
        repo, marker = make_fake_repo("py-pin-version", "0")
        break_pin_check(repo)
        rc, out = run_test_bat(repo)
        self.assertEqual(rc, 4, out)
        self.assertFalse(os.path.exists(marker), "pin 没过却把测试跑起来了：%s" % out)
        self.assertIn("[FAIL] embedded CPython pin check failed (rc=1)", out)
        self.assertIn("0.0.0", out)
        self.assertNotIn("[OK] tests", out)
        self.assertNotIn("[stub] run_all", out)

    def test_successful_build_runs_the_tests(self):
        repo, marker = make_fake_repo("build-ok", "0")
        rc, out = run_test_bat(repo)
        self.assertEqual(rc, 0, out)
        self.assertIn("[stub] run_all ran", out)
        self.assertIn("[OK] tests", out)
        self.assertTrue(os.path.exists(marker), "build 成功却没跑测试")

    def test_the_tier_switch_reaches_the_runner_through_the_one_command_entry(self):
        repo, marker = make_fake_repo("build-tier", "0")
        rc, out = run_test_bat(repo, extra=("--tier", "full"))
        self.assertEqual(rc, 0, out)
        self.assertIn("--tier", out)
        self.assertIn("full", out, "全量档必须能从那条唯一的入口跑到")


if __name__ == "__main__":
    unittest.main(verbosity=2)
