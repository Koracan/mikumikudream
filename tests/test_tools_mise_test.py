#!/usr/bin/env python3
# SELF-TEST-MODULE: mise run test -- the test entry point and its tier orchestration
"""测试入口（mise-tasks/test.py，即 mise run test）的失败契约、参数分流与**它自己的编排**。

假仓库里跑的是**真的**入口脚本 + **真的**参数分流，假的是工具链（vcvars/cmake/ninja 的替身）
与 tests/run_all.py（一个把 tier/jobs 记账的 stub）。分流与退出码、分档建什么、--no-build、
--mmdm 隐含它这些用例直接跑入口脚本或走完整的 `mise run test`。
入口脚本读的**那一份** pattern 实现（tests/run_all_collect.py：补 .py 与默认 pattern 的判词只有一个
实现，runner 侧读的也是它）照原样放进假仓库 —— 缺了它入口在 import 那一句就死，判据会红在一个与
被测行为无关的地方（与 tests/test_tools_mise_clean.py 放真的 tests/run_all_lock.py 同源）。
**「守卫还响不响」那条用真的 runner**：stub 不做陈旧判定，问它等于没问，所以那条夹具换成
真的 tests/run_all.py（两张名单清空）+ 一份指定 mtime 的 src/main.cpp。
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
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from run_all import block  # noqa: E402 —— 块声明的唯一入口（ADR-0027：声明住在模块源码里）
import run_all_harness as harness  # noqa: E402
import run_all_collect  # noqa: E402 —— 整跑那张码表的唯一实现（这一入口读的也是它）
import tmp_root  # noqa: E402 —— 仓外落点只有那一份实现（每次整跑唯一）

PYTHON = sys.executable
PYTHON_PREFIX = os.path.dirname(os.path.abspath(sys.executable))
#: 假仓库的 tests/ 里要放**真的**哪几份：入口脚本 mise-tasks/test.py 与 runner 读同一份 pattern
#: 实现（补 .py 与那句默认 pattern 判词的唯一实现），而它自己 import tmp_root。**不手抄**：
#: 那几份的那一份名单住在 run_all_harness.RUNNER_PARTS（手抄一份会漂 —— 2026-10-17：run_all_collect
#: 多了一个 import，手抄清单少一件，假仓库里的入口当场起不来）。
COPIED_TESTS = tuple(harness.RUNNER_PARTS)
TMP = tmp_root.outside_tmp_dir("mmdm-mise-test")  # 每次整跑唯一的落点（两条树同时跑档位不再互删现场），见 tmp_root.outside_tmp_dir
MISE = "mise"
RUN_ALL = os.path.join(HERE, "run_all.py")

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
#   反证臂要的是 runner 那几种**退出码**（票 load/03）：一次产品红 / 一次「没产出判定」。
sys.exit(int(os.environ.get("STUB_RUN_ALL_RC") or 0))
'''

#: 夹具里的那一条真用例：它只证明「runner 真的跑了用例」，与产品无关。
TRIVIAL_TEST = """import unittest


class D3TrivialTest(unittest.TestCase):
    def test_trivial_runs(self):
        self.assertTrue(True)
"""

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


def without_registries(text):
    """假仓库里没有名单上那些真模块：把这些表清空（它们钉的是本仓的 tests/ 目录，不是这个夹具）。
    与 tests/test_run_all_stale_guard.py 里那份同源，两边各自钉的是自己的夹具。类词表一起清空，理由同
    tests/run_all_harness.py 那一份。"""
    for name in ("FULL_TIER_ONLY", "SELF_TEST_ONLY", "PACKAGE_STAGE_CONSUMERS", "WINDOW_COLD_START_BUDGETS",
                "WINDOWLESS_HOST_MODULES", "WINDOW_HOST_REASONS", "WINDOW_HOST_CLASSES"):
        if "%s = {}" % name in text:
            continue
        if not re.search(r"(?m)^%s = \{" % name, text):
            continue                          # 这张表不住这一份文件里（窗口那一侧的账住 window_ledger.py）
        text = re.sub(r"(?ms)^%s = \{.*?\n\}" % name, "%s = {}" % name, text, count=1)
        assert "%s = {}" % name in text, "%s was not cleared" % name
    return text


def make_fake_repo(name, build_rc="0", configure_rc="0", stale_exe=True, exe_mtime=None,
                   newest_src_mtime=None):
    """假的是工具链与（默认）runner；newest_src_mtime 非空时改用**真的** runner + 一份 src/main.cpp，
    因为「陈旧守卫还响不响」只有真的 runner 答得上来。"""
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
    for name_ in COPIED_TESTS:
        shutil.copyfile(os.path.join(HERE, name_), os.path.join(repo, "tests", name_))
    fake = (FAKE_CMAKE.replace("__RC__", build_rc)
            .replace("__CONFIGURE_RC__", configure_rc))
    _write(os.path.join(repo, "bin", "cmake.bat"), fake)
    # ninja.exe / cl.exe 只要**在盘上**就够了：前者是 cmake_driver.toolchain() 的 isfile 那一眼、
    # 以及 configure 的 -DCMAKE_MAKE_PROGRAM，后者是 vcvars 之后 where cl.exe 找的那个名字。
    # 它们不是程序 —— 而 runner 的构建图在起 ninja 之前先判「这是不是一个能起的程序」
    # （tests/run_all.py 的 can_be_started）：不是映像就点名拒绝，不交给系统加载器，否则 Windows
    # 会弹「不支持的 16 位应用程序」模态框、整跑停在那儿等人点确定。这条安全性由下面那两条用
    # **真 runner** 的用例当场判着（TestNoBuildDoesNotEatTheGuardTest）。
    for dummy in ("ninja.exe", "cl.exe"):
        _write(os.path.join(repo, "bin", dummy), "not a program; nothing may start this file\n")
    _write(os.path.join(repo, "vcvars64.bat"), "@echo off\nset \"PATH=%~dp0bin;%PATH%\"\n")
    runner = os.path.join(repo, "tests", "run_all.py")
    if newest_src_mtime is None:
        with open(runner, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(STUB_RUN_ALL)
    else:
        #   整族一起复制：run_all.py 现在 import 它拆出来的那几层，缺一份就起不来。
        texts = harness.runner_family_texts()
        for name, text in list(texts.items()):
            #   整族都过一遍：窗口那一侧的账住在 window_ledger.py，不只在持有 FULL_TIER_ONLY 的那一份里。
            texts[name] = without_registries(text)
        harness.write_runner_family(os.path.join(repo, "tests"), texts)
        source = os.path.join(repo, "src", "main.cpp")
        _write(source, "// 只用来判陈旧，不参与编译\n")
        os.utime(source, (newest_src_mtime, newest_src_mtime))
        _write(os.path.join(repo, "tests", "test_zzz_fixture_trivial.py"), TRIVIAL_TEST)
    if stale_exe:
        exe = os.path.join(repo, "build", "mmdm.exe")
        _write(exe, "dummy\n")
        if exe_mtime is not None:
            os.utime(exe, (exe_mtime, exe_mtime))
    return repo, os.path.join(repo, MARKER)


def break_pin_check(repo, series="3.13"):
    path = os.path.join(repo, "tools", "verify_python_pin.py")
    with open(path, "r", encoding="utf-8") as handle:
        text = handle.read()
    replaced = re.sub(r'^PIN_SERIES = "[^"]*"', 'PIN_SERIES = "%s"' % series, text,
                      count=1, flags=re.M)
    assert replaced != text, "PIN_SERIES was not patched"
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
    """直接跑入口脚本（不经过 mise）：分流与退出码是它自己的契约。"""
    proc = subprocess.run([PYTHON, os.path.join("mise-tasks", "test.py"), *args], cwd=repo,
                          env=entry_env(repo, extra_env), capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def run_task(repo, args=(), extra_env=None):
    """走完整的 mise run test（用户在 shell 里敲的那一行）。"""
    proc = subprocess.run([MISE, "run", "test", *args], cwd=repo,
                          env=entry_env(repo, extra_env), capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def read_text(path):
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        return handle.read()


def configure_args(repo, build_dir):
    path = os.path.join(repo, build_dir, "configure-args.txt")
    return read_text(path) if os.path.isfile(path) else ""


def configure_order(out):
    """[(构建目录, 在输出里的位置)]：这一次运行 configure 了哪些目录、排在哪。
    读的是构建入口自己打的那一行（`[INFO] configure <root> -> <dir>`），不是从计时猜的。"""
    order = []
    for index, line in enumerate(out.splitlines()):
        if "[INFO] configure " not in line:
            continue
        order.append((line.rsplit("->", 1)[-1].strip(), index))
    return order


def stub_header(repo, key):
    for line in read_text(os.path.join(repo, "build", "test-results", STUB_RESULT)).splitlines():
        if line.startswith(key + "="):
            return line.split("=", 1)[1]
    return None


def result_body(out):
    """runner 那份完整结果文件的正文：stdout 只报汇总，「Ran N tests」在那份文件里。"""
    for line in out.splitlines():
        if line.startswith("[FILE] "):
            path = line[len("[FILE] "):].split(" (")[0].strip()
            return read_text(path) if os.path.isfile(path) else ""
    return ""


def stub_argv(repo):
    return [line[len("argv="):] for line
            in read_text(os.path.join(repo, "build", "test-results", STUB_RESULT)).splitlines()
            if line.startswith("argv=")]


def runner_flags_in(text):
    # 按**词**比而不是按子串：假仓库的目录名里就带着 -jobs 之类，子串比会把路径当成参数。
    tokens = text.split()
    return [flag for flag in RUNNER_FLAGS if flag in tokens]


@unittest.skipUnless(os.name == "nt", "the vcvars64 + fake-toolchain chain only makes sense on Windows")
class TestEntryPointFailureContractTest(unittest.TestCase):
    def test_build_failure_blocks_tests(self):
        repo, marker = make_fake_repo("build-fail", build_rc="1")
        rc, out = run_driver(repo)
        self.assertEqual(rc, 2, out)
        self.assertFalse(os.path.exists(marker), "the build failed yet the tests ran anyway: %s" % out)
        self.assertIn("build failed", out)
        self.assertIn("tests were not run", out)
        self.assertNotIn("[OK] tests", out)
        self.assertNotIn("[stub] run_all", out)

    def test_negative_build_rc_is_still_a_failure(self):
        repo, marker = make_fake_repo("build-neg", build_rc="-1")
        rc, out = run_driver(repo)
        self.assertEqual(rc, 2, out)
        self.assertFalse(os.path.exists(marker), "rc=-1 was taken for success and the tests ran: %s" % out)
        self.assertIn("rc=-1", out)

    def test_build_rc_is_reported_in_the_message(self):
        repo, marker = make_fake_repo("build-rc3", build_rc="3")
        rc, out = run_driver(repo)
        self.assertEqual(rc, 2, out)
        self.assertIn("rc=3", out, "the failure message has to carry the real exit code of the build entry point")
        self.assertFalse(os.path.exists(marker))

    def test_a_bad_python_prefix_blocks_the_build_and_the_tests(self):
        repo, marker = make_fake_repo("py-pin-bad")
        empty = os.path.join(repo, "no-such-prefix")
        rc, out = run_driver(repo, extra_env={"MMDM_PYTHON_ROOT": empty})
        self.assertEqual(rc, 1, out)
        self.assertFalse(os.path.exists(marker), "the pin did not pass yet the tests ran anyway: %s" % out)
        self.assertIn("[FAIL]", out)
        self.assertIn("the pinned CPython was not found", out,
                     "the verdict has to name the pinned interpreter that is missing (the entry point itself fixes rc=1): %s" % out)
        self.assertIn(os.path.join(empty, "python.exe"), out)
        self.assertNotIn("[OK] tests", out)
        self.assertNotIn("[stub] run_all", out)
        self.assertNotIn("[INFO] run tests", out)

    def test_a_wrong_pin_series_blocks_the_tests(self):
        repo, marker = make_fake_repo("py-pin-version")
        break_pin_check(repo)
        rc, out = run_driver(repo)
        self.assertEqual(rc, 4, out)
        self.assertFalse(os.path.exists(marker), "the pin did not pass yet the tests ran anyway: %s" % out)
        self.assertIn("[FAIL] embedded CPython pin check failed (rc=1)", out)
        self.assertIn("3.13", out, "it has to name the expected series")
        self.assertNotIn("[OK] tests", out)
        self.assertNotIn("[stub] run_all", out)

    def test_successful_build_runs_the_tests(self):
        repo, marker = make_fake_repo("build-ok")
        rc, out = run_driver(repo)
        self.assertEqual(rc, 0, out)
        self.assertIn("[stub] run_all ran", out)
        self.assertIn("[OK] tests", out)
        self.assertTrue(os.path.exists(marker), "the build succeeded yet the tests never ran")

    #   ---- 整跑那几种**退出码**怎么映射到这一入口自己的码（票 load/03）----------------------
    #   这一入口的编号空间与 runner 那一套不是同一张表：3 是「测出产品红」，runner 的**拒跑**
    #   （rc=2）今天也记 3（既有形状，本票不动），而「这一次没有判定」要有自己的一个码（7）。

    def stub_run_with(self, name, runner_rc):
        """跑一次入口（--no-build，所以只有真的 runner 那一步），假 runner 交出指定的退出码。"""
        repo, _marker = make_fake_repo(name)
        return run_driver(repo, args=("--no-build",), extra_env={"STUB_RUN_ALL_RC": str(runner_rc)})

    def test_a_product_red_from_the_runner_is_still_the_entrys_tests_failed(self):
        rc, out = self.stub_run_with("code-product-red", 1)
        self.assertEqual(rc, 3, out)
        self.assertIn("tests failed (exit 1)", out)
        self.assertNotIn("[OK] tests", out)

    def test_the_runner_no_verdict_code_gets_the_entrys_own_code(self):
        """runner 说「这一次没有判定」⇒ 入口给自己那个码（7），**不是** 3。"""
        rc, out = self.stub_run_with("code-no-verdict", run_all_collect.RUN_EXIT_NO_VERDICT)
        self.assertEqual(rc, 7, out)
        self.assertIn("this run produced no verdict", out)
        self.assertIn("nothing here was judged", out)
        self.assertNotIn("tests failed (exit", out,
                         "a run nobody judged is not reported as 'the tests failed': %s" % out)
        self.assertNotIn("[OK] tests", out)

    def test_the_two_code_tables_do_not_drift(self):
        """两张码表**不许各写一份**：入口读的是 runner 的常量，而它自己那个码必须与 3（产品红）分开。

        这里判的是那份**声明**（源码里那两句）：runner 的「没产出判定」是它自己的一个数，
        入口把它映射到自己这一层的 7；而 3 仍然只表示「测出产品红」（外加 runner 拒跑那条既有形状）。
        """
        text = read_text(os.path.join(ROOT, "mise-tasks", "test.py"))
        self.assertIn("from run_all_collect import RUN_EXIT_NO_VERDICT as RUNNER_NO_VERDICT_RC", text)
        self.assertIn("EXIT_TESTS_FAILED = 3", text)
        self.assertIn("EXIT_NO_VERDICT = 7", text)
        self.assertRegex(text, r"\*\*7 这一次没有判定\*\*",
                         "the entry's own table has to name its own code: %s" % text[:400])


@unittest.skipUnless(os.name == "nt", "the argument-splitting and named-refusal chain only makes sense on Windows")
class TestEntryPointArgumentRoutingTest(unittest.TestCase):
    """这个入口只认两类参数：**它自己的**（--no-build）与**runner 的**。构建参数一条也不接，
    不认识的名字自己点名 —— 宁可 rc=6 一句话，也不把 -D... 悄悄接到 cmake 上。"""

    def test_the_tier_switch_reaches_the_runner_and_not_the_build(self):
        repo, _marker = make_fake_repo("build-tier")
        rc, out = run_driver(repo, args=("--tier", "full"))
        self.assertEqual(rc, 0, out)
        self.assertIn("[OK] tests", out)
        self.assertEqual(stub_header(repo, "tier"), "full",
                         "the runner did not receive the full tier (the tier= in the result file header says what it really received): %s" % out)
        self.assertEqual(runner_flags_in(configure_args(repo, "build")), [],
                         "a runner argument was forwarded to the build (the real entry point would hand it to cmake): %s" % out)

    def test_the_jobs_switch_reaches_the_runner_and_not_the_build(self):
        repo, _marker = make_fake_repo("build-jobs")
        rc, out = run_driver(repo, args=("-j", "2"))
        self.assertEqual(rc, 0, out)
        self.assertEqual(stub_header(repo, "jobs"), "2", out)
        self.assertEqual(runner_flags_in(configure_args(repo, "build")), [],
                         "a runner argument was forwarded to the build: %s" % out)

    def test_a_build_argument_is_refused_by_name_and_names_the_build_command(self):
        repo, marker = make_fake_repo("build-define")
        rc, out = run_task(repo, args=("-DMMDM_PORTABLE_BUILD=ON",))
        self.assertEqual(rc, 6, out)
        self.assertIn("-DMMDM_PORTABLE_BUILD=ON", out, "the verdict has to name the argument that was refused: %s" % out)
        self.assertNotIn("is not an argument", out,
                         "what this one needs is that it is a build argument, go to that command, not that the name is unknown: %s" % out)
        self.assertIn("mise run build -- -DNAME=VALUE", out,
                      "the verdict has to name the command that argument really belongs to (the old habit will be pasted over as usual)")
        self.assertEqual(configure_args(repo, "build"), "", "having refused it, it ran the build anyway: %s" % out)
        self.assertFalse(os.path.exists(marker), "having refused it, it ran the tests anyway: %s" % out)

    def test_a_build_argument_after_the_separator_is_refused_by_name(self):
        # mise 会把 `--` 吃掉，所以用户敲的两种写法落到入口的 argv 上是同一条路 —— 判据就钉这一条。
        repo, marker = make_fake_repo("build-define-ddash")
        rc, out = run_task(repo, args=("--", "-DMMDM_PORTABLE_BUILD=ON"))
        self.assertEqual(rc, 6, out)
        self.assertNotIn("is not an argument", out,
                         "it has to be judged a build parameter here too, not an unknown argument: %s" % out)
        self.assertIn("mise run build -- -DNAME=VALUE", out)
        self.assertEqual(configure_args(repo, "build"), "", "having refused it, it ran the build anyway: %s" % out)
        self.assertFalse(os.path.exists(marker), "having refused it, it ran the tests anyway: %s" % out)

    def test_a_build_argument_next_to_a_runner_argument_is_still_refused_by_name(self):
        repo, marker = make_fake_repo("build-define-mixed")
        rc, out = run_task(repo, args=("--tier", "full", "-DMMDM_PORTABLE_BUILD=ON"))
        self.assertEqual(rc, 6, out)
        self.assertNotIn("is not an argument", out, "even mixed in it still has to be judged a build parameter: %s" % out)
        self.assertIn("mise run build -- -DNAME=VALUE", out)
        self.assertEqual(configure_args(repo, "build"), "", "having refused it, it ran the build anyway: %s" % out)
        self.assertEqual(configure_args(repo, "build/portable-build"), "",
                         "having refused it, it ran the portable build anyway: %s" % out)
        self.assertFalse(os.path.exists(marker), "having refused it, it ran the tests anyway: %s" % out)

    def test_an_unknown_argument_is_refused_by_name(self):
        repo, marker = make_fake_repo("build-unknown")
        rc, out = run_driver(repo, args=("--fast",))
        self.assertEqual(rc, 6, out)
        self.assertIn("--fast", out, "the verdict has to name the unknown name: %s" % out)
        self.assertIn("not an argument", out)
        self.assertIn("--tier fast|full|self-test", out, "the verdict has to list the legal tier names too")
        self.assertEqual(configure_args(repo, "build"), "", "having refused it, it ran the build anyway: %s" % out)
        self.assertFalse(os.path.exists(marker), "having refused it, it ran the tests anyway: %s" % out)

    def test_a_runner_flag_without_its_value_is_refused_by_name(self):
        repo, marker = make_fake_repo("build-novalue")
        rc, out = run_driver(repo, args=("--tier",))
        self.assertEqual(rc, 6, out)
        self.assertIn("takes a value", out)
        self.assertFalse(os.path.exists(marker), "the argument was incomplete yet the tests ran anyway: %s" % out)

    def test_an_unknown_tier_is_refused_before_anything_is_built(self):
        repo, marker = make_fake_repo("build-badtier")
        rc, out = run_task(repo, args=("--tier", "quick"))
        self.assertEqual(rc, 6, out)
        self.assertIn("--tier quick", out, "the verdict has to name the unknown tier: %s" % out)
        self.assertIn("fast or full or self-test", out)
        self.assertEqual(configure_args(repo, "build"), "",
                         "the tier is judged before the build with bold markers: an unknown tier must not make us pay for a build first: %s" % out)
        self.assertEqual(configure_args(repo, "build/portable-build"), "", out)
        self.assertFalse(os.path.exists(marker), "having refused it, it ran the tests anyway: %s" % out)

    def test_the_default_pattern_is_refused_before_anything_is_built(self):
        # 显式写出默认那个 pattern 串 = 一条隐蔽的「跑一切」：收集集由档位决定，要窄跑就写窄的。
        repo, marker = make_fake_repo("build-default-pattern")
        rc, out = run_task(repo, args=("--pattern", "test_*.py"))
        self.assertEqual(rc, 6, out)
        self.assertIn("test_*.py", out, "the verdict has to name the pattern that was refused: %s" % out)
        self.assertIn("default pattern", out,
                      "the verdict has to say that this is the default pattern: %s" % out)
        self.assertIn("decided by the tier", out,
                      "the verdict has to say that the collected set is decided by the tier: %s" % out)
        self.assertEqual(configure_args(repo, "build"), "",
                         "having refused it, it ran the build anyway: %s" % out)
        self.assertFalse(os.path.exists(marker), "having refused it, it ran the tests anyway: %s" % out)
        self.assertNotIn("[stub] run_all", out)
        # 一条规则：配 --list 也一样拒（--list 是 runner 的窄跑模式，不是放行默认 pattern 的借口）。
        repo, marker = make_fake_repo("build-default-pattern-list")
        rc, out = run_task(repo, args=("--pattern", "test_*.py", "--list"))
        self.assertEqual(rc, 6, out)
        self.assertIn("default pattern", out)
        self.assertFalse(os.path.exists(marker), "with --list it ran the tests anyway: %s" % out)
        # 同一条判词的**归一化**那一半：少写后缀的 test_* 归一化之后就是默认那个串，所以它照样
        # 在建之前被拒，判词要同时点名「你写的那个」与「它归一化成了哪一个」。
        repo, marker = make_fake_repo("build-default-pattern-suffixless")
        rc, out = run_task(repo, args=("--pattern", "test_*"))
        self.assertEqual(rc, 6, out)
        self.assertIn("--pattern test_*", out, "the verdict has to name what was written: %s" % out)
        self.assertIn("normalizes to test_*.py", out,
                      "the verdict has to say what it normalises to (that is why it is the default): %s" % out)
        self.assertIn("default pattern", out)
        self.assertIn("decided by the tier", out)
        self.assertEqual(configure_args(repo, "build"), "",
                         "having refused it, it ran the build anyway: %s" % out)
        self.assertFalse(os.path.exists(marker), "having refused it, it ran the tests anyway: %s" % out)
        self.assertNotIn("[stub] run_all", out)

    def test_a_narrower_pattern_is_let_through_to_the_runner(self):
        # 对照臂：显式 pattern 覆盖档位、原样到 runner —— 拒绝不许过火到把窄 pattern 也吃掉。
        repo, marker = make_fake_repo("build-narrow-pattern")
        rc, out = run_driver(repo, args=("--pattern", "test_zzz_*.py"))
        self.assertEqual(rc, 0, out)
        argv = stub_argv(repo)
        self.assertIn("--pattern", argv)
        self.assertIn("test_zzz_*.py", argv)
        self.assertTrue(os.path.exists(marker), out)
        # 少写后缀的窄 pattern 也**原样**到 runner：补 .py 是 runner 收集那一步的事，这一入口
        # 只判「它归一化之后是不是默认串」，不替 runner 改写参数。
        repo, marker = make_fake_repo("build-narrow-pattern-suffixless")
        rc, out = run_driver(repo, args=("--pattern", "test_zzz_*"))
        self.assertEqual(rc, 0, out)
        argv = stub_argv(repo)
        self.assertIn("test_zzz_*", argv)
        self.assertNotIn("test_zzz_*.py", argv,
                         "the entry point may not rewrite the pattern the runner was given: %s" % argv)

    def test_a_pattern_matching_nothing_is_still_let_through(self):
        # 命中不存在的名字也放行：rc 由 runner 决定，入口点不替它判。
        repo, marker = make_fake_repo("build-nothing-pattern")
        rc, out = run_driver(repo, args=("--pattern", "test_zzz_nothing.py"))
        self.assertEqual(rc, 0, out)
        argv = stub_argv(repo)
        self.assertIn("--pattern", argv)
        self.assertIn("test_zzz_nothing.py", argv)

    def test_no_argument_is_still_build_then_the_fast_tier(self):
        repo, marker = make_fake_repo("build-fast")
        rc, out = run_driver(repo)
        self.assertEqual(rc, 0, out)
        self.assertEqual(stub_header(repo, "tier"), "fast", out)
        self.assertTrue(os.path.exists(marker))
        self.assertLess(out.index("[fake cmake] build"), out.index("[stub] run_all"),
                        "with no arguments it has to build first and then run the fast tier: %s" % out)

    def test_help_prints_the_usage_without_building_or_running(self):
        repo, marker = make_fake_repo("build-help")
        rc, out = run_driver(repo, args=("--help",))
        self.assertEqual(rc, 0, out)
        self.assertIn("usage: mise run test", out)
        self.assertIn("--tier fast|full|self-test", out, "the usage has to name the tiers: %s" % out)
        self.assertIn("--mmdm EXE", out)
        task_group = out.index("task arguments")
        runner_group = out.index("runner arguments")
        self.assertLess(task_group, runner_group,
                        "the task arguments and the runner arguments have to be written as two separate blocks, not mixed into one line: %s" % out)
        task_block = out[task_group:runner_group]
        self.assertIn("--no-build", task_block,
                      "--no-build has to be written in the **task argument** block (being mentioned in passing in the runner block does not count"
                      "): %s" % out)
        runner_block = out[runner_group:]
        for flag in ("--tier", "--jobs", "-j", "--pattern", "--mmdm", "--verbose",
                     "--allow-stale-binary", "--list"):
            self.assertIn(flag, runner_block, "the usage is missing the runner argument %s: %s" % (flag, out))
        self.assertFalse(os.path.exists(marker), "given --help it ran the tests anyway: %s" % out)
        self.assertEqual(configure_args(repo, "build"), "", "given --help it ran the build anyway: %s" % out)

    def test_help_through_mise_builds_and_runs_nothing(self):
        # mise 自己会先截住 --help / -h 并打它那套提示；不管它截不截，这一行都**不该**建什么或跑什么。
        for args in (("--help",), ("-h",), ("--", "--help")):
            with self.subTest(args=args):
                repo, marker = make_fake_repo("help" + "-".join(args).replace("/", ""))
                rc, out = run_task(repo, args=args)
                self.assertEqual(rc, 0, out)
                self.assertFalse(os.path.exists(marker), "asked for the usage it ran the tests anyway: %s" % out)
                self.assertEqual(configure_order(out), [],
                                 "asked for the usage it configured anyway (any build directory counts, including the depends task): %s"
                                 % out)


@unittest.skipUnless(os.name == "nt", "the mise task orchestration chain only makes sense on Windows")
class TestTaskCompositionTest(unittest.TestCase):
    """mise.toml 里声明 + 入口自己排的那份编排：**按档建什么**，不是一律都建。
    快档里一条消费包的判据都没有（包那一族全在全量档），所以快档那份便携构建是纯白付。"""

    def test_the_fast_tier_builds_the_dev_variant_and_not_the_portable_one(self):
        repo, marker = make_fake_repo("task-portable")
        rc, out = run_task(repo)
        self.assertEqual(rc, 0, out)
        self.assertTrue(os.path.exists(marker), "did the whole mise run test chain run to the end: %s" % out)
        self.assertEqual(stub_header(repo, "tier"), "fast", out)
        self.assertIn('-DMMDM_PORTABLE_BUILD="OFF"', configure_args(repo, "build"),
                      "the developer build must still be OFF: %s" % out)
        self.assertTrue(os.path.isfile(os.path.join(repo, "build", "mmdm.exe")), out)
        portable = os.path.join(repo, "build", "portable-build")
        self.assertFalse(os.path.exists(portable),
                         "the fast tier built the portable binary too -- no criterion in the fast tier consumes the package, so those two minutes are wasted: %s"
                         % out)
        self.assertEqual([directory for directory, _index in configure_order(out)],
                         [os.path.join(repo, "build")],
                         "the fast tier has to configure exactly once (twice means a wasted build): %s" % out)

    def test_the_full_tier_builds_the_dev_variant_then_the_portable_one(self):
        repo, marker = make_fake_repo("task-full")
        rc, out = run_task(repo, args=("--tier", "full"))
        self.assertEqual(rc, 0, out)
        self.assertTrue(os.path.exists(marker), "did the whole mise run test chain run to the end: %s" % out)
        self.assertEqual(stub_header(repo, "tier"), "full", out)
        order = configure_order(out)
        self.assertEqual([directory for directory, _index in order],
                         [os.path.join(repo, "build"), os.path.join(repo, "build",
                                                                   "portable-build")],
                         "which directories the two configures of the full tier went to, and in what order: %s" % out)
        self.assertIn('-DMMDM_PORTABLE_BUILD="OFF"', configure_args(repo, "build"),
                      "the developer build must still be OFF: %s" % out)
        self.assertIn('-DMMDM_PORTABLE_BUILD="ON"', configure_args(repo, "build/portable-build"),
                      "the portable build has to be the MMDM_PORTABLE_BUILD=ON one: %s" % out)
        for relative in ("build", os.path.join("build", "portable-build")):
            self.assertTrue(os.path.isfile(os.path.join(repo, relative, "mmdm.exe")),
                            "both artifacts of the full tier have to be there: %s" % out)

    def test_the_self_test_tier_configures_once_and_never_builds_the_portable_one(self):
        # 自检档的判据测的是测试/构建入口机器本身，没有一条消费便携包：只 configure 一次、
        # 绝不建便携版（与快档同一条纪律，理由不同）。
        repo, marker = make_fake_repo("task-self-test")
        rc, out = run_task(repo, args=("--tier", "self-test"))
        self.assertEqual(rc, 0, out)
        self.assertTrue(os.path.exists(marker), "did the whole mise run test chain run to the end: %s" % out)
        self.assertEqual(stub_header(repo, "tier"), "self-test", out)
        self.assertIn("tier self-test", out,
                      "the self-report line has to name the tier this run built for: %s" % out)
        self.assertTrue(os.path.isfile(os.path.join(repo, "build", "mmdm.exe")), out)
        portable = os.path.join(repo, "build", "portable-build")
        self.assertFalse(os.path.exists(portable),
                         "the self-test tier built the portable binary too -- no criterion in the"
                         " self-test family consumes the package: %s" % out)
        self.assertEqual([directory for directory, _index in configure_order(out)],
                         [os.path.join(repo, "build")],
                         "the self-test tier has to configure exactly once (twice means a wasted"
                         " build): %s" % out)

    def test_the_full_tier_still_measures_the_dev_exe(self):
        # 全量档 110+ 个模块跑的是 build/mmdm.exe，便携那份只喂打包前置阶段：两份都要，
        # 而「被测的那一份」是开发版。
        repo, _marker = make_fake_repo("task-full-exe")
        rc, out = run_task(repo, args=("--tier", "full"))
        self.assertEqual(rc, 0, out)
        argv = [os.path.normcase(arg) for arg in stub_argv(repo)]
        self.assertIn(os.path.normcase(os.path.join(repo, "build", "mmdm.exe")), argv,
                      "what the full tier tested is not the portable one: %s" % out)

    def test_a_runner_flag_reaches_the_runner_through_the_whole_task(self):
        repo, _marker = make_fake_repo("task-tier")
        rc, out = run_task(repo, args=("--tier", "full"))
        self.assertEqual(rc, 0, out)
        self.assertEqual(stub_header(repo, "tier"), "full",
                         "a runner argument got eaten on the way through the chain: %s" % out)


@unittest.skipUnless(os.name == "nt", "the --no-build / --mmdm chain only makes sense on Windows")
class TestNoBuildTest(unittest.TestCase):
    """--no-build = 用户自己建好了，忠实地在那一份上测；--mmdm <exe> 隐含它（并且自己报一行）。"""

    def test_no_build_runs_no_configure_at_all_but_the_tests_still_run(self):
        repo, marker = make_fake_repo("task-nobuild")
        exe = os.path.join(repo, "build", "mmdm.exe")
        before = os.stat(exe).st_mtime_ns
        rc, out = run_task(repo, args=("--no-build",))
        self.assertEqual(rc, 0, out)
        self.assertEqual(configure_args(repo, "build"), "", "--no-build configured anyway: %s" % out)
        self.assertEqual(configure_args(repo, "build/portable-build"), "", out)
        self.assertEqual(os.stat(exe).st_mtime_ns, before,
                         "--no-build rewrote that exe anyway: %s" % out)
        self.assertIn("[INFO] --no-build", out, "--no-build has to report itself, it must not be silent magic")
        self.assertEqual(stub_header(repo, "tier"), "fast", out)
        self.assertTrue(os.path.exists(marker), "after --no-build the runner still has to reach a verdict: %s" % out)
        self.assertIn("[OK] tests", out)

    def test_no_build_also_skips_the_portable_build_in_the_full_tier(self):
        repo, marker = make_fake_repo("task-nobuild-full")
        rc, out = run_task(repo, args=("--no-build", "--tier", "full"))
        self.assertEqual(rc, 0, out)
        self.assertEqual(configure_args(repo, "build"), "", out)
        self.assertEqual(configure_args(repo, "build/portable-build"), "",
                         "--no-build builds nothing at all even in the full tier: %s" % out)
        self.assertEqual(stub_header(repo, "tier"), "full",
                         "--no-build must not eat the runner arguments as well: %s" % out)
        self.assertTrue(os.path.exists(marker), out)

    def test_no_build_and_allow_stale_binary_are_orthogonal(self):
        repo, marker = make_fake_repo("task-orthogonal")
        rc, out = run_task(repo, args=("--no-build", "--allow-stale-binary"))
        self.assertEqual(rc, 0, out)
        self.assertEqual(configure_args(repo, "build"), "", out)
        argv = stub_argv(repo)
        self.assertIn("--allow-stale-binary", argv,
                      "--no-build must not take --allow-stale-binary down with it (the two are orthogonal): %s" % out)
        self.assertTrue(os.path.exists(marker), out)

    def test_mmdm_implies_no_build_and_says_so(self):
        repo, _marker = make_fake_repo("task-own-exe")
        own = os.path.join(repo, "elsewhere", "my-mmdm.exe")
        _write(own, "not a real exe; the stub runner never runs it\n")
        exe = os.path.join(repo, "build", "mmdm.exe")
        before = os.stat(exe).st_mtime_ns
        rc, out = run_task(repo, args=("--mmdm", own))
        self.assertEqual(rc, 0, out)
        self.assertEqual(configure_args(repo, "build"), "",
                         "it was given its own exe yet it still built the default one for it: %s" % out)
        self.assertEqual(os.stat(exe).st_mtime_ns, before, out)
        self.assertIn("--no-build", out,
                      "the rule implied by --mmdm has to print a line of its own, it must not be silent magic: %s" % out)
        self.assertIn("--mmdm", out)

    def test_mmdm_reaches_the_runner_untouched(self):
        repo, _marker = make_fake_repo("task-own-exe-passthrough")
        own = os.path.join(repo, "elsewhere", "my-mmdm.exe")
        _write(own, "not a real exe; the stub runner never runs it\n")
        rc, out = run_task(repo, args=("--mmdm", own))
        self.assertEqual(rc, 0, out)
        argv = [os.path.normcase(arg) for arg in stub_argv(repo)]
        self.assertIn(os.path.normcase(own), argv,
                      "the exe the user gave has to reach the runner unchanged (the entry point must not swap in the default one): %s" % out)


@unittest.skipUnless(os.name == "nt", "the real runner stale guard chain only makes sense on Windows")
class TestNoBuildDoesNotEatTheGuardTest(unittest.TestCase):
    """--no-build 只免掉**构建**；陈旧守卫是 runner 自己的职责，照旧生效。
    这一类用真的 runner（不是 stub）：stub 不判陈旧，问它等于没问。"""

    NOW = 1700000000.0
    OLD = NOW - 3600.0

    def test_no_build_still_refuses_a_stale_binary_with_rc_2_and_names_the_newest_source(self):
        repo, _marker = make_fake_repo("stale-nobuild", exe_mtime=self.OLD,
                                       newest_src_mtime=self.NOW)
        rc, out = run_task(repo, args=("--no-build",))
        self.assertEqual(configure_args(repo, "build"), "",
                         "there must be no build in the --no-build case either: %s" % out)
        self.assertIn("refusing to run the tests on a stale binary", out)
        self.assertIn("main.cpp", out, "the guard has to name the newest file under src: %s" % out)
        self.assertIn("tests failed (exit 2)", out,
                      "the guard exit code is still the runner own 2 (the entry point 3 means this run did not finish): %s" % out)
        self.assertEqual(rc, 3, out)
        self.assertNotIn("Ran 1 test", out, "refusing to run means not one case line may appear (the only shape of a false green)")
        self.assertNotIn("[RESULT]", out, "refusing to run means there must be no summary line: %s" % out)
        self.assertEqual(result_body(out), "", "refusing to run means no result file may be written: %s" % out)
        self.assertNotIn("[OK] tests", out)
        # 夹具里那个 ninja.exe 是文本：守卫要自己点名拒绝它，**不许**把它交给系统加载器 ——
        # 起了它 Windows 就弹「不支持的 16 位应用程序」模态框（Wow64 Emulation Layer 事件 1109），
        # 无人值守的整跑停在那儿等人点确定。加载器的话长这样：cannot run it: [WinError 216] ...
        self.assertIn("not a program that can be started", out,
                      "the guard has to refuse the non-program ninja by name: %s" % out)
        self.assertNotIn("cannot run it", out,
                         "this fixture's ninja.exe was really handed to the loader -- that is the popup, not a verdict: %s" % out)

    def test_the_same_task_runs_the_tests_when_the_exe_is_fresh(self):
        # 对照臂：不许让上面那条靠「反正什么都跑不起来」变绿。
        repo, _marker = make_fake_repo("fresh-nobuild", exe_mtime=self.NOW + 120.0,
                                       newest_src_mtime=self.NOW)
        rc, out = run_task(repo, args=("--no-build",))
        self.assertEqual(rc, 0, out)
        self.assertIn("[RESULT] passed 1", out, "on a fresh exe the cases really have to run: %s" % out)
        self.assertIn("Ran 1 test", result_body(out))
        self.assertNotIn("refusing to run the tests on a stale binary", out)
        self.assertIn("[OK] tests", out)
        # 对照臂也照样问了一次构建图（守卫总是先问），所以「没交接给加载器」这一条在这里同样要判。
        self.assertIn("not a program that can be started", result_body(out),
                      "the guard has to refuse the non-program ninja by name: %s" % result_body(out))
        self.assertNotIn("cannot run it", out,
                         "this fixture's ninja.exe was really handed to the loader -- that is the popup, not a verdict: %s" % out)


# BLOCK-MODULE: block_partition


def block_partition():
    """本模块的 32 条用例划成六块：失败契约 / 参数分流里的拒绝臂 / 真的走到 runner 的那几条 / 全量档的编排 /
    快档与自检档的编排 / --no-build 那一族。

    这份声明只说**独立性**（哪些用例可以重叠），不说调度：块数固定是六、不跟随 -j，什么时候起几个
    进程仍然归 runner（ADR-0027）。它必须**纯且廉价**：它跑在规划阶段，一个进程也不起、一个文件也
    不写，所以这里只有**方法对象引用**（不是手打的用例名名册：改名 / 删用例会在这里当场炸）与每块
    一条理由。父进程校验并点名：并集 = 这个模块的全部 35 条用例 / 两两不相交 / 理由非空 /
    块名非空且唯一。

    独立性落在**假仓库的名字**上：这一族每条用例都在 %TEMP% 下造一个自己的假仓库，再在里面跑真的
    入口脚本或完整的 mise run test（make_fake_repo，路径 mmdm-mise-test/<用例自己的名字>）。块与块
    用的仓库名两两不同（下面逐块写清各自那几个），所以产物路径不相交（每个仓库自己的 build/、
    build/portable-build/、build/test-results/、ran-tests.marker）；跨用例共享的只有只读的 fixture
    （本仓的 mise.toml / mise-tasks/ 与 tools/ 那几份真实现），它们可读不可改。
    """
    return (
        block("failure-contract",
              "the entry point's failure contract: a failing build / a negative rc / the real rc carried into the"
              " verdict / a failing pin -- every one of them has to leave the cases unrun (no ran-tests.marker);"
              " plus the mapping of the runner's own exit codes onto this entry point's code table (ticket 03:"
              " the runner's product-red code stays this entry's 3, and its 'no verdict was produced' code gets"
              " this entry's own 7). Eight of the nine make their own fake repo (build-fail / build-neg /"
              " build-rc3 / py-pin-bad / py-pin-version / build-ok / code-product-red / code-no-verdict) with"
              " their own ran-tests.marker and build/test-results/stub.txt; the ninth reads the entry point's"
              " own source and builds nothing. These cases' product paths do not intersect and they share no"
              " mutable state.",
              TestEntryPointFailureContractTest.test_build_failure_blocks_tests,
              TestEntryPointFailureContractTest.test_negative_build_rc_is_still_a_failure,
              TestEntryPointFailureContractTest.test_build_rc_is_reported_in_the_message,
              TestEntryPointFailureContractTest.test_a_bad_python_prefix_blocks_the_build_and_the_tests,
              TestEntryPointFailureContractTest.test_a_wrong_pin_series_blocks_the_tests,
              TestEntryPointFailureContractTest.test_successful_build_runs_the_tests,
              TestEntryPointFailureContractTest
              .test_a_product_red_from_the_runner_is_still_the_entrys_tests_failed,
              TestEntryPointFailureContractTest.test_the_runner_no_verdict_code_gets_the_entrys_own_code,
              TestEntryPointFailureContractTest.test_the_two_code_tables_do_not_drift),

        block("refusals",
              "the arm of the argument routing that is refused before anything is built: a build argument is sent"
              " to mise run build, an unknown name is refused by name, a flag without its value, an unknown tier,"
              " the default pattern written out, and the two-block usage of --help. What this arm judges is that not"
              " a single byte was built, so its own build/ must not even hold configure-args.txt. Each makes its own"
              " fake repo (build-define / build-define-ddash / build-define-mixed / build-unknown / build-novalue /"
              " build-badtier / build-default-pattern, whose case runs three times and makes"
              " build-default-pattern-list the second time and build-default-pattern-suffixless the third /"
              " build-help) -- their product paths do not intersect and they share no mutable state.",
              TestEntryPointArgumentRoutingTest
              .test_a_build_argument_is_refused_by_name_and_names_the_build_command,
              TestEntryPointArgumentRoutingTest.test_a_build_argument_after_the_separator_is_refused_by_name,
              TestEntryPointArgumentRoutingTest
              .test_a_build_argument_next_to_a_runner_argument_is_still_refused_by_name,
              TestEntryPointArgumentRoutingTest.test_an_unknown_argument_is_refused_by_name,
              TestEntryPointArgumentRoutingTest.test_a_runner_flag_without_its_value_is_refused_by_name,
              TestEntryPointArgumentRoutingTest.test_an_unknown_tier_is_refused_before_anything_is_built,
              TestEntryPointArgumentRoutingTest.test_the_default_pattern_is_refused_before_anything_is_built,
              TestEntryPointArgumentRoutingTest.test_help_prints_the_usage_without_building_or_running),

        block("entry-runs",
              "the arm of the routing that is let through: runner arguments reach the runner untouched, a narrow"
              " pattern is not refused (with or without its .py suffix), no argument at all builds first and then"
              " runs the fast tier, and --help through mise builds and runs nothing. Each of the six makes its own"
              " fake repo (build-tier / build-jobs / build-narrow-pattern, whose case runs twice and makes"
              " build-narrow-pattern-suffixless the second time / build-nothing-pattern / build-fast / help--help /"
              " help-h / help----help) with its own ran-tests.marker and build/test-results/stub.txt. These cases' product"
              " paths do not intersect and they share no mutable state.",
              TestEntryPointArgumentRoutingTest.test_the_tier_switch_reaches_the_runner_and_not_the_build,
              TestEntryPointArgumentRoutingTest.test_the_jobs_switch_reaches_the_runner_and_not_the_build,
              TestEntryPointArgumentRoutingTest.test_a_narrower_pattern_is_let_through_to_the_runner,
              TestEntryPointArgumentRoutingTest.test_a_pattern_matching_nothing_is_still_let_through,
              TestEntryPointArgumentRoutingTest.test_no_argument_is_still_build_then_the_fast_tier,
              TestEntryPointArgumentRoutingTest.test_help_through_mise_builds_and_runs_nothing),

        block("full-tier-composition",
              "what the full tier builds: the dev variant and then the portable one (each configure receives its own"
              " MMDM_PORTABLE_BUILD), both products are on disk, the one under test is the dev one, and a runner"
              " argument survives the whole chain. Each of the three makes its own fake repo (task-full /"
              " task-full-exe / task-tier) with its own configure-args.txt and mmdm.exe under build/ and"
              " build/portable-build/. These cases' product paths do not intersect and they share no mutable state.",
              TestTaskCompositionTest.test_the_full_tier_builds_the_dev_variant_then_the_portable_one,
              TestTaskCompositionTest.test_the_full_tier_still_measures_the_dev_exe,
              TestTaskCompositionTest.test_a_runner_flag_reaches_the_runner_through_the_whole_task),

        block("fast-and-self-test-composition",
              "what the fast tier and the self-test tier build: both configure exactly once and neither builds the"
              " portable variant (the fast tier has no criterion that consumes the package; the self-test tier"
              " follows the same discipline for a different reason). Each of the two makes its own fake repo"
              " (task-portable / task-self-test) with its own build/configure-args.txt. These cases' product paths"
              " do not intersect and they share no mutable state.",
              TestTaskCompositionTest.test_the_fast_tier_builds_the_dev_variant_and_not_the_portable_one,
              TestTaskCompositionTest
              .test_the_self_test_tier_configures_once_and_never_builds_the_portable_one),

        block("no-build",
              "the --no-build family: it configures nothing while the cases still run, it does not eat the runner"
              " arguments, --mmdm implies it and says so in a line of its own, and a given exe reaches the runner"
              " unchanged; and it does not exempt the stale guard (those two cases use the real runner plus a"
              " src/main.cpp with a chosen mtime). Each of the seven makes its own fake repo (task-nobuild /"
              " task-nobuild-full / task-orthogonal / task-own-exe / task-own-exe-passthrough / stale-nobuild /"
              " fresh-nobuild). These cases' product paths do not intersect and they share no mutable state.",
              TestNoBuildTest.test_no_build_runs_no_configure_at_all_but_the_tests_still_run,
              TestNoBuildTest.test_no_build_also_skips_the_portable_build_in_the_full_tier,
              TestNoBuildTest.test_no_build_and_allow_stale_binary_are_orthogonal,
              TestNoBuildTest.test_mmdm_implies_no_build_and_says_so,
              TestNoBuildTest.test_mmdm_reaches_the_runner_untouched,
              TestNoBuildDoesNotEatTheGuardTest
              .test_no_build_still_refuses_a_stale_binary_with_rc_2_and_names_the_newest_source,
              TestNoBuildDoesNotEatTheGuardTest.test_the_same_task_runs_the_tests_when_the_exe_is_fresh),
    )


if __name__ == "__main__":
    unittest.main(verbosity=2)
