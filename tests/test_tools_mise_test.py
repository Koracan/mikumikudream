#!/usr/bin/env python3
"""测试入口（mise-tasks/test.py，即 mise run test）的失败契约与参数分流。

假仓库里跑的是**真的**入口脚本 + **真的**参数分流，假的是工具链（vcvars/cmake/ninja 的替身）
与 tests/run_all.py（一个把 tier/jobs 记账的 stub）。分流与退出码这些用例直接跑入口脚本；
另外两条走完整的 mise run test，顺带钉住「整跑先建便携版」那条编排。
"""
import os
import re
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

PYTHON = sys.executable
PYTHON_PREFIX = os.path.dirname(os.path.abspath(sys.executable))
TMP = os.path.join(os.environ.get("TEMP") or os.path.join(ROOT, "build"), "mmdm-mise-test")
MISE = "mise"

STUB_RESULT = "stub.txt"
MARKER = "ran-tests.marker"
RUNNER_FLAGS = ("--tier", "--jobs", "-j", "--pattern", "--mmdm", "--verbose",
                "--allow-stale-binary", "--list")

#: 假 runner 从自己的 argv 里把 tier/jobs 读出来并记账，于是判据能分辨「runner 真的收到了
#: --tier full」与「某个地方只打印了 full 这个词」。
STUB_RUN_ALL = '''import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def value_of(*flags):
    for flag in flags:
        if flag in sys.argv:
            return sys.argv[sys.argv.index(flag) + 1]
    return None


with open(os.path.join(REPO, "ran-tests.marker"), "w", encoding="utf-8") as handle:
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

#: 假 cmake 记下它收到的 configure 参数（%*）到**自己那个构建目录**里，于是判据能分别看开发构建
#: 与便携构建各自收到了什么。它还在 configure 之后落下 mmdm.exe：真的 cmake 不会，但构建入口会判
#: 「产物在不在」（rc=4），少了它每一条用例都会先死在便携那一相上。
FAKE_CMAKE = """@echo off
if "%1"=="--build" goto :fake_build
if "%1"=="-S" goto :fake_configure
exit /b 0
:fake_build
echo [fake cmake] build
exit /b __RC__
:fake_configure
echo [fake cmake] configure
echo [fake cmake] args=%*
set "D=%~4"
if not exist "%D%" mkdir "%D%"
set "ARGS=%*"
echo %ARGS%>"%D%\\configure-args.txt"
echo dummy>"%D%\\mmdm.exe"
exit /b __CONFIGURE_RC__
"""


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\r\n") as handle:
        handle.write(text)


def make_fake_repo(name, build_rc="0", configure_rc="0", stale_exe=True):
    repo = os.path.join(TMP, name)
    shutil.rmtree(repo, ignore_errors=True)
    for part in ("", "bin", "tools", "mise-tasks", "build", "tests"):
        os.makedirs(os.path.join(repo, part), exist_ok=True)
    shutil.copyfile(os.path.join(ROOT, "mise.toml"), os.path.join(repo, "mise.toml"))
    shutil.copytree(os.path.join(ROOT, "mise-tasks"), os.path.join(repo, "mise-tasks"),
                    dirs_exist_ok=True)
    for name_ in ("pinned_python.py", "verify_python_pin.py", "gui_cache_guard.py",
                  "cmake_driver.py", "verify_qt.py", "dsh_root.py", "hashing.py"):
        shutil.copyfile(os.path.join(TOOLS, name_), os.path.join(repo, "tools", name_))
    fake = (FAKE_CMAKE.replace("__RC__", build_rc)
            .replace("__CONFIGURE_RC__", configure_rc))
    _write(os.path.join(repo, "bin", "cmake.bat"), fake)
    for dummy in ("ninja.exe", "cl.exe"):
        _write(os.path.join(repo, "bin", dummy), "fake\n")
    _write(os.path.join(repo, "vcvars64.bat"), "@echo off\nset \"PATH=%~dp0bin;%PATH%\"\n")
    with open(os.path.join(repo, "tests", "run_all.py"), "w", encoding="utf-8", newline="\n") as h:
        h.write(STUB_RUN_ALL)
    if stale_exe:
        _write(os.path.join(repo, "build", "mmdm.exe"), "dummy\n")
    return repo, os.path.join(repo, MARKER)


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


def entry_env(repo, extra_env=None):
    env = dict(os.environ)
    env.pop("MMDM_QT_ROOT", None)
    env.pop("MMDM_GUI_OFF", None)
    env.pop("MMDM_DSH_ROOT", None)
    env["MMDM_BUILD_DIR"] = os.path.join(repo, "build")
    env["MMDM_VCVARS"] = os.path.join(repo, "vcvars64.bat")
    env["MMDM_CMAKE"] = os.path.join(repo, "bin", "cmake.bat")
    env["MMDM_NINJA"] = os.path.join(repo, "bin", "ninja.exe")
    env["MMDM_PYTHON_ROOT"] = PYTHON_PREFIX
    env["MISE_TRUSTED_CONFIG_PATHS"] = repo
    env["MISE_TASK_OUTPUT"] = "interleave"
    for key, value in (extra_env or {}).items():
        if value is None:
            env.pop(key, None)
        else:
            env[key] = value
    return env


def run_driver(repo, args=(), extra_env=None):
    """直接跑入口脚本（不经过 mise 的 depends）：分流与退出码是它自己的契约。"""
    proc = subprocess.run([PYTHON, os.path.join("mise-tasks", "test.py"), *args], cwd=repo,
                          env=entry_env(repo, extra_env), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=300)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def run_task(repo, args=(), extra_env=None):
    """走完整的 mise run test（含 mise.toml 里声明的 portable-build 前置）。"""
    proc = subprocess.run([MISE, "run", "test", *args], cwd=repo,
                          env=entry_env(repo, extra_env), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=900)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def read_text(path):
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        return handle.read()


def configure_args(repo, build_dir):
    path = os.path.join(repo, build_dir, "configure-args.txt")
    return read_text(path) if os.path.isfile(path) else ""


def stub_header(repo, key):
    for line in read_text(os.path.join(repo, "build", "test-results", STUB_RESULT)).splitlines():
        if line.startswith(key + "="):
            return line.split("=", 1)[1]
    return None


def runner_flags_in(text):
    # 按**词**比而不是按子串：假仓库的目录名里就带着 -jobs 之类，子串比会把路径当成参数。
    tokens = text.split()
    return [flag for flag in RUNNER_FLAGS if flag in tokens]


@unittest.skipUnless(os.name == "nt", "vcvars64 + 假工具链这条链只在 Windows 上有意义")
class TestEntryPointFailureContractTest(unittest.TestCase):
    def test_build_failure_blocks_tests(self):
        repo, marker = make_fake_repo("build-fail", build_rc="1")
        rc, out = run_driver(repo)
        self.assertEqual(rc, 2, out)
        self.assertFalse(os.path.exists(marker), "构建失败却把测试跑起来了：%s" % out)
        self.assertIn("build failed", out)
        self.assertIn("tests were not run", out)
        self.assertNotIn("[OK] tests", out)
        self.assertNotIn("[stub] run_all", out)

    def test_negative_build_rc_is_still_a_failure(self):
        repo, marker = make_fake_repo("build-neg", build_rc="-1")
        rc, out = run_driver(repo)
        self.assertEqual(rc, 2, out)
        self.assertFalse(os.path.exists(marker), "rc=-1 被当成成功、测试跑了：%s" % out)
        self.assertIn("rc=-1", out)

    def test_build_rc_is_reported_in_the_message(self):
        repo, marker = make_fake_repo("build-rc3", build_rc="3")
        rc, out = run_driver(repo)
        self.assertEqual(rc, 2, out)
        self.assertIn("rc=3", out, "失败信息要带构建入口的真实退出码")
        self.assertFalse(os.path.exists(marker))

    def test_a_bad_python_prefix_blocks_the_build_and_the_tests(self):
        repo, marker = make_fake_repo("py-pin-bad")
        empty = os.path.join(repo, "no-such-prefix")
        rc, out = run_driver(repo, extra_env={"MMDM_PYTHON_ROOT": empty})
        self.assertEqual(rc, 1, out)
        self.assertFalse(os.path.exists(marker), "pin 没过却把测试跑起来了：%s" % out)
        self.assertIn("[FAIL]", out)
        self.assertIn("the pinned CPython was not found", out,
                     "判词要点名缺的是那个 pinned 解释器（rc=1 由入口自己定）：%s" % out)

        self.assertIn(os.path.join(empty, "python.exe"), out)
        self.assertNotIn("[OK] tests", out)
        self.assertNotIn("[stub] run_all", out)
        self.assertNotIn("[INFO] run tests", out)

    def test_a_wrong_pin_series_blocks_the_tests(self):
        repo, marker = make_fake_repo("py-pin-version")
        break_pin_check(repo)
        rc, out = run_driver(repo)
        self.assertEqual(rc, 4, out)
        self.assertFalse(os.path.exists(marker), "pin 没过却把测试跑起来了：%s" % out)
        self.assertIn("[FAIL] embedded CPython pin check failed (rc=1)", out)
        self.assertIn("3.13", out, "要点名期望的系列")
        self.assertNotIn("[OK] tests", out)
        self.assertNotIn("[stub] run_all", out)

    def test_successful_build_runs_the_tests(self):
        repo, marker = make_fake_repo("build-ok")
        rc, out = run_driver(repo)
        self.assertEqual(rc, 0, out)
        self.assertIn("[stub] run_all ran", out)
        self.assertIn("[OK] tests", out)
        self.assertTrue(os.path.exists(marker), "构建成功却没跑测试")


@unittest.skipUnless(os.name == "nt", "参数分流这条链只在 Windows 上有意义")
class TestEntryPointArgumentSplitTest(unittest.TestCase):
    def test_the_tier_switch_reaches_the_runner_and_not_the_build(self):
        repo, _marker = make_fake_repo("build-tier")
        rc, out = run_driver(repo, args=("--tier", "full"))
        self.assertEqual(rc, 0, out)
        self.assertIn("[OK] tests", out)
        self.assertEqual(stub_header(repo, "tier"), "full",
                         "runner 收到的不是全量档（结果文件头 tier= 说了它真的收到什么）：%s" % out)
        self.assertEqual(runner_flags_in(configure_args(repo, "build")), [],
                         "runner 参数被转给了构建（真入口会把它接到 cmake 上）：%s" % out)

    def test_the_jobs_switch_reaches_the_runner_and_not_the_build(self):
        repo, _marker = make_fake_repo("build-jobs")
        rc, out = run_driver(repo, args=("-j", "2"))
        self.assertEqual(rc, 0, out)
        self.assertEqual(stub_header(repo, "jobs"), "2", out)
        self.assertEqual(runner_flags_in(configure_args(repo, "build")), [],
                         "runner 参数被转给了构建：%s" % out)

    def test_a_build_argument_still_reaches_the_build_and_not_the_runner(self):
        repo, _marker = make_fake_repo("build-define")
        rc, out = run_driver(repo, args=("-DMMDM_PORTABLE_BUILD=ON",))
        self.assertEqual(rc, 0, out)
        self.assertIn("-DMMDM_PORTABLE_BUILD=ON", configure_args(repo, "build"),
                      "给构建的参数没到 configure（引号或转义把它切碎了）：%s" % out)
        self.assertEqual(stub_header(repo, "tier"), "fast", out)
        self.assertNotIn("-DMMDM_PORTABLE_BUILD=ON", read_text(
            os.path.join(repo, "build", "test-results", STUB_RESULT)),
            "构建的参数被转给了 runner：%s" % out)

    def test_runner_and_build_arguments_in_one_line_are_refused_by_name(self):
        repo, marker = make_fake_repo("build-mixed")
        rc, out = run_driver(repo, args=("--tier", "full", "-DMMDM_PORTABLE_BUILD=ON"))
        self.assertEqual(rc, 6, out)
        self.assertIn("runner arguments", out)
        self.assertIn("mise run build -- -DNAME=VALUE", out, "判词要给出分开跑的那两条命令")
        self.assertFalse(os.path.exists(marker), "混用被拒却把测试跑起来了：%s" % out)
        self.assertEqual(configure_args(repo, "build"), "", "混用被拒却把构建跑起来了：%s" % out)

    def test_a_runner_flag_without_its_value_is_refused_by_name(self):
        repo, marker = make_fake_repo("build-novalue")
        rc, out = run_driver(repo, args=("--tier",))
        self.assertEqual(rc, 6, out)
        self.assertIn("takes a value", out)
        self.assertFalse(os.path.exists(marker), "参数残缺却把测试跑起来了：%s" % out)

    def test_no_argument_is_still_build_then_the_fast_tier(self):
        repo, marker = make_fake_repo("build-fast")
        rc, out = run_driver(repo)
        self.assertEqual(rc, 0, out)
        self.assertEqual(stub_header(repo, "tier"), "fast", out)
        self.assertTrue(os.path.exists(marker))
        self.assertLess(out.index("[fake cmake] build"), out.index("[stub] run_all"),
                        "不带参数必须先构建再跑快档：%s" % out)

    def test_help_prints_the_usage_without_building_or_running(self):
        repo, marker = make_fake_repo("build-help")
        rc, out = run_driver(repo, args=("--help",))
        self.assertEqual(rc, 0, out)
        self.assertIn("usage: mise run test", out)
        self.assertIn("--tier fast|full", out, "用法里要点名档位：%s" % out)
        self.assertFalse(os.path.exists(marker), "给 --help 却把测试跑起来了：%s" % out)
        self.assertEqual(configure_args(repo, "build"), "", "给 --help 却把构建跑起来了：%s" % out)


@unittest.skipUnless(os.name == "nt", "mise 的任务编排这条链只在 Windows 上有意义")
class TestTaskCompositionTest(unittest.TestCase):
    """mise.toml 里声明的编排：**整跑的前置阶段是便携构建**，否则消费它的模块只能 skip。"""

    def test_the_whole_task_builds_the_portable_variant_first(self):
        repo, marker = make_fake_repo("task-portable")
        rc, out = run_task(repo)
        self.assertEqual(rc, 0, out)
        self.assertTrue(os.path.exists(marker), "mise run test 整条链跑到底了吗：%s" % out)
        portable = os.path.join(repo, "build", "portable-build", "mmdm.exe")
        self.assertTrue(os.path.isfile(portable),
                        "整跑之前没有建便携版（消费那个包的模块会 skip）：%s" % out)
        self.assertIn('-DMMDM_PORTABLE_BUILD="ON"', configure_args(repo, "build/portable-build"),
                      "便携构建必须是 MMDM_PORTABLE_BUILD=ON 那一份：%s" % out)
        self.assertIn('-DMMDM_PORTABLE_BUILD="OFF"', configure_args(repo, "build"),
                      "开发构建那份必须还是 OFF：%s" % out)

    def test_a_runner_flag_reaches_the_runner_through_the_whole_task(self):
        repo, _marker = make_fake_repo("task-tier")
        rc, out = run_task(repo, args=("--tier", "full"))
        self.assertEqual(rc, 0, out)
        self.assertEqual(stub_header(repo, "tier"), "full",
                         "整条链里 runner 参数被吃掉了：%s" % out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
