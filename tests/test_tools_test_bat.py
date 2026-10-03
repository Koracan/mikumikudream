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

BUILD_ARGS_TXT = "build-args.txt"
STUB_RESULT = os.path.join("build", "test-results", "stub.txt")
RUNNER_FLAGS = ("--tier", "--jobs", "-j", "--pattern", "--mmdm", "--verbose",
                "--allow-stale-binary", "--list")

# The fake runner reads the tier out of its own argv and journals every argument it got, so a
# criterion can tell "the runner was really given --tier full" from "the word full was printed".
STUB_RUN_ALL = '''import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def value_of(*flags):
    for flag in flags:
        if flag in sys.argv:
            return sys.argv[sys.argv.index(flag) + 1]
    return None


marker = os.path.join(REPO, "ran-tests.marker")
with open(marker, "w", encoding="utf-8") as handle:
    handle.write("ran" + chr(10))

results = os.path.join(REPO, "build", "test-results")
os.makedirs(results, exist_ok=True)
with open(os.path.join(results, "stub.txt"), "w", encoding="utf-8") as handle:
    handle.write("tier=%s" % (value_of("--tier") or "fast") + chr(10))
    handle.write("jobs=%s" % (value_of("-j", "--jobs") or "default") + chr(10))
    for arg in sys.argv[1:]:
        handle.write("argv=%s" % arg + chr(10))
print("[stub] run_all ran with", sys.argv[1:])
sys.exit(0)
'''

# The fake build.bat records what it was handed and refuses the runner's flags the way cmake does:
# the real accident was "CMake Error: Unknown argument --tier" + rc=2 out of the configure line.
# It writes "args:<what it got>" so a criterion can tell the untouched command line from a rebuilt
# one (cmd splits a batch argument at '=', so only the untouched string carries -DNAME=VALUE).
FAKE_BUILD_BAT = '''@echo off
set "ALLARGS=%*"
echo args:%ALLARGS%>"%~dp0..\\build-args.txt"
set "BAD="
:scan
if "%~1"=="" goto :ok
for %%R in (--tier --jobs -j --pattern --verbose --allow-stale-binary --list --mmdm) do if /i "%~1"=="%%R" set "BAD=%~1"
if defined BAD goto :bad
shift
goto :scan
:bad
echo CMake Error: Unknown argument %BAD% 1>&2
exit /b 2
:ok
echo [fake build.bat] args=%ALLARGS%
exit /b __RC__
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
    _write(os.path.join(repo, "tools", "build.bat"), FAKE_BUILD_BAT.replace("__RC__", build_rc))
    stub = os.path.join(repo, "tests", "run_all.py")
    os.makedirs(os.path.dirname(stub), exist_ok=True)
    with open(stub, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(STUB_RUN_ALL)
    with open(os.path.join(repo, "build", "mmdm.exe"), "wb") as handle:
        handle.write(b"dummy\n")
    return repo, os.path.join(repo, "ran-tests.marker")


def read_text(path):
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def build_arguments(repo):
    line = read_text(os.path.join(repo, BUILD_ARGS_TXT)).strip()
    return line[len("args:"):].split() if line.startswith("args:") else []


def stub_header(repo, key):
    for line in read_text(os.path.join(repo, STUB_RESULT)).splitlines():
        if line.startswith(key + "="):
            return line.split("=", 1)[1]
    return None


def break_pin_check(repo, series="3.13"):
    path = os.path.join(repo, "tools", "verify_python_pin.py")
    with open(path, "r", encoding="utf-8") as handle:
        text = handle.read()
    replaced = re.sub(r'^PIN_SERIES = "[^"]*"', 'PIN_SERIES = "%s"' % series, text,
                      count=1, flags=re.M)
    assert replaced != text, "没改到 PIN_SERIES"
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

    def test_a_wrong_pin_series_blocks_the_tests(self):
        repo, marker = make_fake_repo("py-pin-version", "0")
        break_pin_check(repo)
        rc, out = run_test_bat(repo)
        self.assertEqual(rc, 4, out)
        self.assertFalse(os.path.exists(marker), "pin 没过却把测试跑起来了：%s" % out)
        self.assertIn("[FAIL] embedded CPython pin check failed (rc=1)", out)
        self.assertIn("3.13", out, "要点名期望的系列")
        self.assertNotIn("[OK] tests", out)
        self.assertNotIn("[stub] run_all", out)

    def test_successful_build_runs_the_tests(self):
        repo, marker = make_fake_repo("build-ok", "0")
        rc, out = run_test_bat(repo)
        self.assertEqual(rc, 0, out)
        self.assertIn("[stub] run_all ran", out)
        self.assertIn("[OK] tests", out)
        self.assertTrue(os.path.exists(marker), "build 成功却没跑测试")

    def test_the_tier_switch_reaches_the_runner_and_not_the_build(self):
        repo, marker = make_fake_repo("build-tier", "0")
        rc, out = run_test_bat(repo, extra=("--tier", "full"))
        self.assertEqual(rc, 0, out)
        self.assertIn("[OK] tests", out)
        self.assertEqual(stub_header(repo, "tier"), "full",
                         "runner 收到的不是全量档（结果文件头 tier= 说了它真的收到什么）：%s" % out)
        self.assertEqual(build_arguments(repo), [],
                         "runner 参数被转给了 build.bat（真 build.bat 会把它接到 cmake 上）：%s" % out)

    def test_the_jobs_switch_reaches_the_runner_and_not_the_build(self):
        repo, marker = make_fake_repo("build-jobs", "0")
        rc, out = run_test_bat(repo, extra=("-j", "2"))
        self.assertEqual(rc, 0, out)
        self.assertEqual(stub_header(repo, "jobs"), "2", out)
        self.assertEqual(build_arguments(repo), [],
                         "runner 参数被转给了 build.bat：%s" % out)

    def test_a_build_argument_still_reaches_the_build_and_not_the_runner(self):
        repo, marker = make_fake_repo("build-define", "0")
        rc, out = run_test_bat(repo, extra=("-DMMDM_PORTABLE_BUILD=ON",))
        self.assertEqual(rc, 0, out)
        self.assertEqual(build_arguments(repo), ["-DMMDM_PORTABLE_BUILD=ON"],
                         "给 build.bat 的参数没到 build（cmd 在 '=' 处分词，只有原样串能保住它）：%s" % out)
        self.assertEqual(stub_header(repo, "tier"), "fast", out)
        self.assertNotIn("-DMMDM_PORTABLE_BUILD=ON", read_text(os.path.join(repo, STUB_RESULT)),
                         "build 的参数被转给了 runner：%s" % out)

    def test_runner_and_build_arguments_in_one_line_are_refused_by_name(self):
        repo, marker = make_fake_repo("build-mixed", "0")
        rc, out = run_test_bat(repo, extra=("--tier", "full", "-DMMDM_PORTABLE_BUILD=ON"))
        self.assertEqual(rc, 6, out)
        self.assertIn("runner arguments", out)
        self.assertFalse(os.path.exists(marker), "混用被拒却把测试跑起来了：%s" % out)
        self.assertNotIn("[fake build.bat]", out, "混用被拒却把 build 跑起来了：%s" % out)

    def test_no_argument_is_still_build_then_the_fast_tier(self):
        repo, marker = make_fake_repo("build-fast", "0")
        rc, out = run_test_bat(repo)
        self.assertEqual(rc, 0, out)
        self.assertEqual(stub_header(repo, "tier"), "fast", out)
        self.assertEqual(build_arguments(repo), [])
        self.assertLess(out.index("[fake build.bat]"), out.index("[stub] run_all"),
                        "不带参数必须先构建再跑快档：%s" % out)

    def test_help_prints_the_usage_without_building_or_running(self):
        repo, marker = make_fake_repo("build-help", "0")
        rc, out = run_test_bat(repo, extra=("--help",))
        self.assertEqual(rc, 0, out)
        self.assertFalse(os.path.exists(marker), "给 --help 却把测试跑起来了：%s" % out)
        self.assertNotIn("[fake build.bat]", out, "给 --help 却把 build 跑起来了：%s" % out)
        self.assertNotIn("[stub] run_all", out, "给 --help 却把测试跑起来了：%s" % out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
