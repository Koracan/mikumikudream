#!/usr/bin/env python3
# SELF-TEST-MODULE: mise run test -- the test entry point and its tier orchestration
import os
import re
import shutil
import subprocess
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
TOOLS = os.path.join(ROOT, "tools")
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)
if TESTS not in sys.path:
    sys.path.insert(0, TESTS)

from run_all import block  # noqa: E402
import fake_program  # noqa: E402
import run_all_harness as harness  # noqa: E402
import run_all_collect  # noqa: E402
import tmp_root  # noqa: E402
from tools.toolchain import cmake_driver  # noqa: E402
from tools.runtime import pip_wheels  # noqa: E402

PYTHON = sys.executable
IS_WINDOWS = os.name == "nt"
#: The product the entry point builds and the cases judge: the suffix is a Windows fact (CLI_BUILD_NAME in
#: tools/package_docs/package_names.py), and the fake tools are named the same way.
EXE_NAME = "mmdm.exe" if IS_WINDOWS else "mmdm"
#: The fake ninja is deliberately not a program on Windows: see make_fake_repo.
FAKE_NINJA_NAME = "ninja.exe" if IS_WINDOWS else "ninja"


def pinned_interpreter(root):
    """MMDM_PYTHON_ROOT is a CPython prefix: the interpreter stands in it on Windows and under bin/ elsewhere."""
    if IS_WINDOWS:
        return os.path.join(root, "python.exe")
    return os.path.join(root, "bin", "python3")


def python_prefix():
    """The prefix MMDM_PYTHON_ROOT names, chosen so that the interpreter the entry point starts is inside it."""
    if IS_WINDOWS:
        return os.path.dirname(os.path.abspath(sys.executable))
    for root in (sys.base_prefix, os.path.dirname(os.path.dirname(os.path.abspath(sys.executable)))):
        if os.path.isfile(pinned_interpreter(root)):
            return root
    return sys.base_prefix


PYTHON_PREFIX = python_prefix()
COPIED_TESTS = tuple(harness.RUNNER_PARTS)
TMP = tmp_root.outside_tmp_dir("mmdm-mise-test")  # 每次整跑一个唯一落点：两棵树同时跑档位时不互删现场。
MISE = "mise"
RUN_ALL = os.path.join(TESTS, "run_all.py")

STUB_RESULT = "stub.txt"
MARKER = "ran-tests.marker"
RUNNER_FLAGS = ("--tier", "--jobs", "-j", "--pattern", "--mmdm", "--verbose",
                "--allow-stale-binary", "--list")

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

TRIVIAL_TEST = """import unittest


class D3TrivialTest(unittest.TestCase):
    def test_trivial_runs(self):
        self.assertTrue(True)
"""

#: The fake cmake, one body for both platforms: two answers (-S = configure, --build = build), the configure
#: argv written next to the build dir, and the product name the entry point then looks for.
CMAKE_BODY = """import os
import sys

argv = sys.argv[1:]
raw = os.environ.get("__RAW__") or " ".join(argv)
if argv[:1] == ["--build"]:
    sys.stdout.write("[fake cmake] build\\n")
    sys.exit(__BUILD_RC__)
if argv[:1] == ["-S"]:
    sys.stdout.write("[fake cmake] configure\\n")
    sys.stdout.write("[fake cmake] args=" + raw + "\\n")
    build_dir = argv[3]
    os.makedirs(build_dir, exist_ok=True)
    with open(os.path.join(build_dir, "configure-args.txt"), "w", encoding="utf-8", newline="\\n") as handle:
        handle.write(raw + "\\n")
    sys.path.insert(0, __TESTS__)
    import fake_program
    fake_program.not_a_program(os.path.join(build_dir, "__EXE__"))
    sys.exit(__CONFIGURE_RC__)
sys.exit(0)
"""


def fake_cmake(repo, build_rc, configure_rc):
    body = (CMAKE_BODY.replace("__RAW__", fake_program.RAW_ARGV_ENV)
            .replace("__TESTS__", repr(TESTS)).replace("__EXE__", EXE_NAME)
            .replace("__BUILD_RC__", build_rc).replace("__CONFIGURE_RC__", configure_rc))
    return fake_program.write(os.path.join(repo, "bin"), "cmake", body)


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\r\n") as handle:
        handle.write(text)


def without_registries(text):
    for name in ("FULL_TIER_ONLY", "SELF_TEST_ONLY", "PACKAGE_CONSUMERS", "WINDOW_COLD_START_BUDGETS",
                "WINDOWLESS_HOST_MODULES", "WINDOW_HOST_REASONS", "WINDOW_HOST_CLASSES"):
        if "%s = {}" % name in text:
            continue
        if not re.search(r"(?m)^%s = \{" % name, text):
            continue
        text = re.sub(r"(?ms)^%s = \{.*?\n\}" % name, "%s = {}" % name, text, count=1)
        assert "%s = {}" % name in text, "%s was not cleared" % name
    return text


FAKE_MSVC_VERSION = "14.99.99999"
FAKE_SDK_VERSION = "10.0.99999.0"


def make_fake_toolchain(repo):
    """一份假的 MSVC 工具目录与一份假的 SDK：五个值各自能在这两棵树里被找到。"""
    msvc_root = os.path.join(repo, "toolchain", "msvc")
    msvc_bin = os.path.join(msvc_root, "VC", "Tools", "MSVC", FAKE_MSVC_VERSION, "bin", "Hostx64",
                            "x64")
    for dummy in ("link.exe", "lib.exe"):
        fake_program.not_a_program(os.path.join(msvc_bin, dummy))
    sdk_root = os.path.join(repo, "toolchain", "sdk")
    sdk_bin = os.path.join(sdk_root, "bin", FAKE_SDK_VERSION, "x64")
    for dummy in ("rc.exe", "mt.exe"):
        fake_program.not_a_program(os.path.join(sdk_bin, dummy))
    os.makedirs(os.path.join(sdk_root, "Include", FAKE_SDK_VERSION), exist_ok=True)
    return msvc_root, sdk_root


def make_fake_repo(name, build_rc="0", configure_rc="0", stale_exe=True, exe_mtime=None,
                   newest_src_mtime=None):
    repo = os.path.join(TMP, name)
    shutil.rmtree(repo, ignore_errors=True)
    for part in ("", "bin", "tools", "mise-tasks", "build", "tests"):
        os.makedirs(os.path.join(repo, part), exist_ok=True)
    os.makedirs(os.path.join(repo, "tests", "modules"), exist_ok=True)
    shutil.copyfile(os.path.join(ROOT, "mise.toml"), os.path.join(repo, "mise.toml"))
    shutil.copytree(os.path.join(ROOT, "mise-tasks"), os.path.join(repo, "mise-tasks"),
                    dirs_exist_ok=True)
    harness.copy_tools(repo, ("runtime/pinned_python.py", "runtime/verify_python_pin.py",
                              "toolchain/gui_cache_guard.py", "toolchain/cmake_driver.py",
                              "runtime/verify_qt.py", "common/local_root.py", "common/hashing.py",
                              "toolchain/compiler_cache.py", "toolchain/machine_cache.py"))
    harness.copy_tools(repo, ("runtime/pip_wheels.py", "runtime/wheel_cache.py"))
    stage_pip_cache(repo)
    for name_ in COPIED_TESTS:
        shutil.copyfile(os.path.join(TESTS, name_), os.path.join(repo, "tests", name_))
    harness.write_runner_tools(repo)
    fake_cmake(repo, build_rc, configure_rc)
    # The five MSVC / SDK values are Win32 facts (cmake_driver.toolchain() resolves cmake and ninja only on
    # POSIX), so the toolchain tree and the compiler dummies belong to the Windows branch. The ninja stand-in
    # is the one file that stays deliberately unstartable there: the stale guard has to refuse it before the
    # loader sees it. On POSIX it is looked up by the exec bit alone, so there it has to be a program.
    if IS_WINDOWS:
        fake_program.not_a_program(os.path.join(repo, "bin", FAKE_NINJA_NAME))
        fake_program.not_a_program(os.path.join(repo, "bin", "clang-cl.exe"))
        make_fake_toolchain(repo)
    else:
        fake_program.write(os.path.join(repo, "bin"), FAKE_NINJA_NAME,
                           "import sys\nsys.stderr.write(\"fake ninja: this fake tree has no build graph\\n\")\n"
                           "sys.exit(1)\n")
    runner = os.path.join(repo, "tests", "run_all.py")
    if newest_src_mtime is None:
        with open(runner, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(STUB_RUN_ALL)
    else:
        texts = harness.runner_family_texts()
        for name, text in list(texts.items()):
            texts[name] = without_registries(text)
        harness.write_runner_family(os.path.join(repo, "tests"), texts)
        source = os.path.join(repo, "src", "main.cpp")
        _write(source, "// 只用来判陈旧，不参与编译\n")
        os.utime(source, (newest_src_mtime, newest_src_mtime))
        _write(os.path.join(repo, "tests", "modules", "test_zzz_fixture_trivial.py"), TRIVIAL_TEST)
    if stale_exe:
        exe = os.path.join(repo, "build", EXE_NAME)
        fake_program.not_a_program(exe, "dummy")
        if exe_mtime is not None:
            os.utime(exe, (exe_mtime, exe_mtime))
    return repo, os.path.join(repo, MARKER)


def stage_pip_cache(repo):
    wheel = pip_wheels.local_wheel()
    if not os.path.isfile(wheel):
        raise AssertionError("the pinned pip wheel is not in the shared cache: %s -- fetch it with: mise run fetch_pip"
                             % wheel)
    cache = os.path.join(repo, ".local", "pip")
    os.makedirs(cache, exist_ok=True)
    shutil.copyfile(wheel, os.path.join(cache, os.path.basename(wheel)))


def break_pin_check(repo, series="3.13"):
    path = os.path.join(repo, "tools", "runtime", "verify_python_pin.py")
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
    # 假工具排在 PATH 前面：mise 把自己的工具追加在后面。
    env["PATH"] = os.path.join(repo, "bin") + os.pathsep + env.get("PATH", "")
    env["MMDM_BUILD_DIR"] = os.path.join(repo, "build")
    env["MMDM_CMAKE"] = fake_program.path(os.path.join(repo, "bin"), "cmake")
    env["MMDM_NINJA"] = os.path.join(repo, "bin", FAKE_NINJA_NAME)
    if IS_WINDOWS:
        # These two only exist on Windows: on POSIX toolchain() resolves cmake and ninja and nothing else.
        env["MMDM_MSVC_ROOT"] = os.path.join(repo, "toolchain", "msvc")
        env["MMDM_WINSDK_ROOT"] = os.path.join(repo, "toolchain", "sdk")
    env["MMDM_PYTHON_ROOT"] = PYTHON_PREFIX
    env["MMDM_MACHINE_CACHE"] = os.path.join(repo, "machine-cache")
    env["MISE_TRUSTED_CONFIG_PATHS"] = repo
    env["MISE_TASK_OUTPUT"] = "interleave"
    for key, value in (extra_env or {}).items():
        if value is None:
            env.pop(key, None)
        else:
            env[key] = value
    return env


def run_driver(repo, args=(), extra_env=None):
    proc = subprocess.run([PYTHON, os.path.join("mise-tasks", "test.py"), *args], cwd=repo,
                          env=entry_env(repo, extra_env), capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def run_task(repo, args=(), extra_env=None):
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
    # 按词比不按子串：假仓库的目录名里就带着 -jobs 之类。
    tokens = text.split()
    return [flag for flag in RUNNER_FLAGS if flag in tokens]


class TestEntryPointFailureContractTest(unittest.TestCase):
    def test_build_failure_blocks_tests(self):
        repo, marker = make_fake_repo("build-fail", build_rc="1")
        rc, out = run_driver(repo)
        self.assertEqual(rc, 2, out)
        self.assertFalse(os.path.exists(marker), "the build failed yet the tests ran anyway: %s" % out)


    def test_a_bad_python_prefix_blocks_the_build_and_the_tests(self):
        repo, marker = make_fake_repo("py-pin-bad")
        empty = os.path.join(repo, "no-such-prefix")
        rc, out = run_driver(repo, extra_env={"MMDM_PYTHON_ROOT": empty})
        self.assertEqual(rc, 1, out)
        self.assertFalse(os.path.exists(marker), "the pin did not pass yet the tests ran anyway: %s" % out)
        self.assertIn(pinned_interpreter(empty), out,
                      "the verdict has to name the pinned interpreter that is missing")

    def test_a_wrong_pin_series_blocks_the_tests(self):
        repo, marker = make_fake_repo("py-pin-version")
        break_pin_check(repo)
        rc, out = run_driver(repo)
        self.assertEqual(rc, 4, out)
        self.assertFalse(os.path.exists(marker), "the pin did not pass yet the tests ran anyway: %s" % out)
        self.assertIn("3.13", out, "it has to name the expected series")

    def test_successful_build_runs_the_tests(self):
        repo, marker = make_fake_repo("build-ok")
        rc, out = run_driver(repo)
        self.assertEqual(rc, 0, out)
        self.assertTrue(os.path.exists(marker), "the build succeeded yet the tests never ran")

    # 入口的编号空间与 runner 不同：拒跑 rc=2 也记 3，「没有判定」是 7。

    def stub_run_with(self, name, runner_rc):
        repo, _marker = make_fake_repo(name)
        return run_driver(repo, args=("--no-build",), extra_env={"STUB_RUN_ALL_RC": str(runner_rc)})

    def test_a_product_red_from_the_runner_is_still_the_entrys_tests_failed(self):
        rc, out = self.stub_run_with("code-product-red", 1)
        self.assertEqual(rc, 3, out)

    def test_the_runner_no_verdict_code_gets_the_entrys_own_code(self):
        rc, out = self.stub_run_with("code-no-verdict", run_all_collect.RUN_EXIT_NO_VERDICT)
        self.assertEqual(rc, 7, out)


class TestEntryPointArgumentRoutingTest(unittest.TestCase):

    def test_the_tier_switch_reaches_the_runner_and_not_the_build(self):
        repo, _marker = make_fake_repo("build-tier")
        rc, out = run_driver(repo, args=("--tier", "full"))
        self.assertEqual(rc, 0, out)
        self.assertEqual(stub_header(repo, "tier"), "full",
                         "the runner did not receive the full tier (the tier= in the result file header says what it really received): %s" % out)
        self.assertEqual(runner_flags_in(configure_args(repo, "build")), [],
                         "a runner argument was forwarded to the build (the real entry point would hand it to cmake): %s" % out)

    def test_a_build_argument_is_refused_by_name_and_names_the_build_command(self):
        repo, marker = make_fake_repo("build-define")
        rc, out = run_task(repo, args=("-DMMDM_PORTABLE_BUILD=ON",))
        self.assertEqual(rc, 6, out)
        self.assertEqual(configure_args(repo, "build"), "", "having refused it, it ran the build anyway: %s" % out)
        self.assertFalse(os.path.exists(marker), "having refused it, it ran the tests anyway: %s" % out)

    def test_an_unknown_argument_is_refused_by_name(self):
        repo, marker = make_fake_repo("build-unknown")
        rc, out = run_driver(repo, args=("--fast",))
        self.assertEqual(rc, 6, out)
        self.assertEqual(configure_args(repo, "build"), "", "having refused it, it ran the build anyway: %s" % out)
        self.assertFalse(os.path.exists(marker), "having refused it, it ran the tests anyway: %s" % out)

    def test_a_runner_flag_without_its_value_is_refused_by_name(self):
        repo, marker = make_fake_repo("build-novalue")
        rc, out = run_driver(repo, args=("--tier",))
        self.assertEqual(rc, 6, out)
        self.assertFalse(os.path.exists(marker), "the argument was incomplete yet the tests ran anyway: %s" % out)

    def test_an_unknown_tier_is_refused_before_anything_is_built(self):
        repo, marker = make_fake_repo("build-badtier")
        rc, out = run_task(repo, args=("--tier", "quick"))
        self.assertEqual(rc, 6, out)
        self.assertEqual(configure_args(repo, "build"), "",
                         "the tier is judged before the build with bold markers: an unknown tier must not make us pay for a build first: %s" % out)
        self.assertEqual(configure_args(repo, "build/portable-build"), "", out)
        self.assertFalse(os.path.exists(marker), "having refused it, it ran the tests anyway: %s" % out)

    def test_the_default_pattern_is_refused_before_anything_is_built(self):
        repo, marker = make_fake_repo("build-default-pattern")
        rc, out = run_task(repo, args=("--pattern", "test_*.py"))
        self.assertEqual(rc, 6, out)
        self.assertEqual(configure_args(repo, "build"), "",
                         "having refused it, it ran the build anyway: %s" % out)
        self.assertFalse(os.path.exists(marker), "having refused it, it ran the tests anyway: %s" % out)
        repo, marker = make_fake_repo("build-default-pattern-list")
        rc, out = run_task(repo, args=("--pattern", "test_*.py", "--list"))
        self.assertEqual(rc, 6, out)
        self.assertFalse(os.path.exists(marker), "with --list it ran the tests anyway: %s" % out)
        repo, marker = make_fake_repo("build-default-pattern-suffixless")
        rc, out = run_task(repo, args=("--pattern", "test_*"))
        self.assertEqual(rc, 6, out)
        self.assertEqual(configure_args(repo, "build"), "",
                         "having refused it, it ran the build anyway: %s" % out)
        self.assertFalse(os.path.exists(marker), "having refused it, it ran the tests anyway: %s" % out)

    def test_a_narrower_pattern_is_let_through_to_the_runner(self):
        repo, marker = make_fake_repo("build-narrow-pattern")
        rc, out = run_driver(repo, args=("--pattern", "test_zzz_*.py"))
        self.assertEqual(rc, 0, out)
        argv = stub_argv(repo)
        self.assertIn("--pattern", argv)
        self.assertIn("test_zzz_*.py", argv)
        self.assertTrue(os.path.exists(marker), out)
        repo, marker = make_fake_repo("build-narrow-pattern-suffixless")
        rc, out = run_driver(repo, args=("--pattern", "test_zzz_*"))
        self.assertEqual(rc, 0, out)
        argv = stub_argv(repo)
        self.assertIn("test_zzz_*", argv)
        self.assertNotIn("test_zzz_*.py", argv,
                         "the entry point may not rewrite the pattern the runner was given: %s" % argv)

    def test_no_argument_is_still_build_then_the_fast_tier(self):
        repo, marker = make_fake_repo("build-fast")
        rc, out = run_driver(repo)
        self.assertEqual(rc, 0, out)
        self.assertEqual(stub_header(repo, "tier"), "fast", out)
        self.assertTrue(os.path.exists(marker))
        self.assertNotEqual(configure_args(repo, "build"), "",
                            "with no arguments it has to build first and then run the fast tier")

    def test_help_through_mise_builds_and_runs_nothing(self):
        # mise 自己会先截住 --help / -h。
        for args in (("--help",), ("-h",), ("--", "--help")):
            with self.subTest(args=args):
                repo, marker = make_fake_repo("help" + "-".join(args).replace("/", ""))
                rc, out = run_task(repo, args=args)
                self.assertEqual(rc, 0, out)
                self.assertFalse(os.path.exists(marker), "asked for the usage it ran the tests anyway: %s" % out)
                self.assertEqual(configure_order(out), [],
                                 "asked for the usage it configured anyway (any build directory counts, including the depends task): %s"
                                 % out)


class TestTaskCompositionTest(unittest.TestCase):

    def test_the_fast_tier_builds_the_dev_variant_and_not_the_portable_one(self):
        repo, marker = make_fake_repo("task-portable")
        rc, out = run_task(repo)
        self.assertEqual(rc, 0, out)
        self.assertTrue(os.path.exists(marker), "did the whole mise run test chain run to the end: %s" % out)
        self.assertEqual(stub_header(repo, "tier"), "fast", out)
        self.assertIn(cmake_driver.define("MMDM_PORTABLE_BUILD", "OFF"), configure_args(repo, "build"),
                      "the developer build must still be OFF: %s" % out)
        self.assertTrue(os.path.isfile(os.path.join(repo, "build", EXE_NAME)), out)
        portable = os.path.join(repo, "build", "portable-build")
        self.assertFalse(os.path.exists(portable),
                         "the fast tier built the portable binary too -- no criterion in the fast tier consumes the package, so those two minutes are wasted: %s"
                         % out)
        self.assertNotEqual(configure_args(repo, "build"), "",
                            "the fast tier has to configure the dev build exactly once")

    def test_the_full_tier_builds_the_dev_variant_then_the_portable_one(self):
        repo, marker = make_fake_repo("task-full")
        rc, out = run_task(repo, args=("--tier", "full"))
        self.assertEqual(rc, 0, out)
        self.assertTrue(os.path.exists(marker), "did the whole mise run test chain run to the end: %s" % out)
        self.assertEqual(stub_header(repo, "tier"), "full", out)
        self.assertIn(cmake_driver.define("MMDM_PORTABLE_BUILD", "OFF"), configure_args(repo, "build"),
                      "the developer build must still be OFF: %s" % out)
        self.assertIn(cmake_driver.define("MMDM_PORTABLE_BUILD", "ON"),
                      configure_args(repo, "build/portable-build"),
                      "the portable build has to be the MMDM_PORTABLE_BUILD=ON one: %s" % out)
        for relative in ("build", os.path.join("build", "portable-build")):
            self.assertTrue(os.path.isfile(os.path.join(repo, relative, EXE_NAME)),
                            "both artifacts of the full tier have to be there: %s" % out)

    def test_the_self_test_tier_configures_once_and_never_builds_the_portable_one(self):
        # 自检档没有一条消费便携包：只 configure 一次，绝不建便携版。
        repo, marker = make_fake_repo("task-self-test")
        rc, out = run_task(repo, args=("--tier", "self-test"))
        self.assertEqual(rc, 0, out)
        self.assertTrue(os.path.exists(marker), "did the whole mise run test chain run to the end: %s" % out)
        self.assertEqual(stub_header(repo, "tier"), "self-test", out)
        self.assertTrue(os.path.isfile(os.path.join(repo, "build", EXE_NAME)), out)
        portable = os.path.join(repo, "build", "portable-build")
        self.assertFalse(os.path.exists(portable),
                         "the self-test tier built the portable binary too -- no criterion in the"
                         " self-test family consumes the package: %s" % out)
        self.assertNotEqual(configure_args(repo, "build"), "",
                            "the self-test tier has to configure the dev build exactly once")


class TestNoBuildTest(unittest.TestCase):

    def test_no_build_runs_no_configure_at_all_but_the_tests_still_run(self):
        repo, marker = make_fake_repo("task-nobuild")
        exe = os.path.join(repo, "build", EXE_NAME)
        before = os.stat(exe).st_mtime_ns
        rc, out = run_task(repo, args=("--no-build",))
        self.assertEqual(rc, 0, out)
        self.assertEqual(configure_args(repo, "build"), "", "--no-build configured anyway: %s" % out)
        self.assertEqual(configure_args(repo, "build/portable-build"), "", out)
        self.assertEqual(os.stat(exe).st_mtime_ns, before,
                         "--no-build rewrote that exe anyway: %s" % out)
        self.assertEqual(stub_header(repo, "tier"), "fast", out)
        self.assertTrue(os.path.exists(marker), "after --no-build the runner still has to reach a verdict: %s" % out)

    def test_no_build_and_allow_stale_binary_are_orthogonal(self):
        repo, marker = make_fake_repo("task-orthogonal")
        rc, out = run_task(repo, args=("--no-build", "--allow-stale-binary"))
        self.assertEqual(rc, 0, out)
        self.assertEqual(configure_args(repo, "build"), "", out)
        argv = stub_argv(repo)
        self.assertIn("--allow-stale-binary", argv,
                      "--no-build must not take --allow-stale-binary down with it (the two are orthogonal): %s" % out)
        self.assertTrue(os.path.exists(marker), out)

    def test_mmdm_reaches_the_runner_untouched(self):
        repo, _marker = make_fake_repo("task-own-exe-passthrough")
        own = os.path.join(repo, "elsewhere", "my-" + EXE_NAME)
        fake_program.not_a_program(own, "not a real exe; the stub runner never runs it")
        rc, out = run_task(repo, args=("--mmdm", own))
        self.assertEqual(rc, 0, out)
        argv = [os.path.normcase(arg) for arg in stub_argv(repo)]
        self.assertIn(os.path.normcase(own), argv,
                      "the exe the user gave has to reach the runner unchanged (the entry point must not swap in the default one): %s" % out)


class TestNoBuildDoesNotEatTheGuardTest(unittest.TestCase):

    NOW = 1700000000.0
    OLD = NOW - 3600.0
    #: What the stale guard says when it cannot ask this fixture's build graph. On Windows the fixture's ninja
    #: is refused before it is started ("not a program that can be started"); on POSIX every file with the
    #: exec bit is handed to the loader, so there the fake ninja is a program that starts and answers nothing,
    #: and the honest verdict is the conservative one. Either way it names the ninja it could not ask.
    GRAPH_UNASKABLE = ("not a program that can be started" if IS_WINDOWS
                       else "build graph unavailable => conservative verdict")

    def test_no_build_still_refuses_a_stale_binary_with_rc_2_and_names_the_newest_source(self):
        repo, _marker = make_fake_repo("stale-nobuild", exe_mtime=self.OLD,
                                       newest_src_mtime=self.NOW)
        rc, out = run_task(repo, args=("--no-build",))
        self.assertEqual(configure_args(repo, "build"), "",
                         "there must be no build in the --no-build case either: %s" % out)
        self.assertEqual(rc, 3, out)
        self.assertEqual(result_body(out), "", "refusing to run means no result file may be written: %s" % out)
        # 夹具里的 ninja.exe 是文本，交给系统加载器会弹模态框卡住整跑。
        self.assertIn(self.GRAPH_UNASKABLE, out,
                      "the guard has to say why it could not ask the build graph, and name the ninja: %s" % out)
        self.assertNotIn("cannot run it", out,
                         "this fixture's ninja was handed to the loader and could not run -- that is a broken"
                         " tool, not a verdict: %s" % out)

    def test_the_same_task_runs_the_tests_when_the_exe_is_fresh(self):
        repo, _marker = make_fake_repo("fresh-nobuild", exe_mtime=self.NOW + 120.0,
                                       newest_src_mtime=self.NOW)
        rc, out = run_task(repo, args=("--no-build",))
        self.assertEqual(rc, 0, out)
        self.assertEqual(harness.reading_from_text(out)["records"][0].get("passed"), 1,
                         "on a fresh exe the cases really have to run: %s" % out)
        self.assertIn("Ran 1 test", result_body(out))
        self.assertIn(self.GRAPH_UNASKABLE, result_body(out),
                      "the guard has to say why it could not ask the build graph, and name the ninja: %s"
                      % result_body(out))
        self.assertNotIn("cannot run it", out,
                         "this fixture's ninja was handed to the loader and could not run -- that is a broken"
                         " tool, not a verdict: %s" % out)


# BLOCK-MODULE: block_partition


def block_partition():
    return (
        block("failure-contract",
              "the entry point's failure contract: a failing build / the real rc carried into the verdict / a"
              " failing pin -- every one of them has to leave the cases unrun (no ran-tests.marker); plus the"
              " mapping of the runner's own exit codes onto this entry point's code table (ticket 03: the"
              " runner's product-red code stays this entry's 3, and its 'no verdict was produced' code gets this"
              " entry's own 7). Each of the six makes its own fake repo (build-fail / py-pin-bad / py-pin-version /"
              " build-ok / code-product-red / code-no-verdict) with its own ran-tests.marker and"
              " build/test-results/stub.txt. These cases' product paths do not intersect and they share no mutable"
              " state.",
              TestEntryPointFailureContractTest.test_build_failure_blocks_tests,
              TestEntryPointFailureContractTest.test_a_bad_python_prefix_blocks_the_build_and_the_tests,
              TestEntryPointFailureContractTest.test_a_wrong_pin_series_blocks_the_tests,
              TestEntryPointFailureContractTest.test_successful_build_runs_the_tests,
              TestEntryPointFailureContractTest
              .test_a_product_red_from_the_runner_is_still_the_entrys_tests_failed,
              TestEntryPointFailureContractTest.test_the_runner_no_verdict_code_gets_the_entrys_own_code),

        block("refusals",
              "the arm of the argument routing that is refused before anything is built: a build argument is sent"
              " to mise run build, an unknown name is refused by name, a flag without its value, an unknown tier,"
              " and the default pattern written out. What this arm judges is that not"
              " a single byte was built, so its own build/ must not even hold configure-args.txt. Each makes its own"
              " fake repo (build-define / build-unknown / build-novalue / build-badtier / build-default-pattern,"
              " whose case runs three times and makes build-default-pattern-list the second time and"
              " build-default-pattern-suffixless the third) -- their product paths do not intersect and they share"
              " no mutable state.",
              TestEntryPointArgumentRoutingTest
              .test_a_build_argument_is_refused_by_name_and_names_the_build_command,
              TestEntryPointArgumentRoutingTest.test_an_unknown_argument_is_refused_by_name,
              TestEntryPointArgumentRoutingTest.test_a_runner_flag_without_its_value_is_refused_by_name,
              TestEntryPointArgumentRoutingTest.test_an_unknown_tier_is_refused_before_anything_is_built,
              TestEntryPointArgumentRoutingTest.test_the_default_pattern_is_refused_before_anything_is_built),

        block("entry-runs",
              "the arm of the routing that is let through: a runner argument reaches the runner and not the build,"
              " a narrow pattern is not refused (with or without its .py suffix), no argument at all builds first"
              " and then runs the fast tier, and --help through mise builds and runs nothing. Each of the four"
              " makes its own fake repo (build-tier / build-narrow-pattern, whose case runs twice and makes"
              " build-narrow-pattern-suffixless the second time / build-fast / help--help / help-h / help----help)"
              " with its own ran-tests.marker and build/test-results/stub.txt. These cases' product paths do not"
              " intersect and they share no mutable state.",
              TestEntryPointArgumentRoutingTest.test_the_tier_switch_reaches_the_runner_and_not_the_build,
              TestEntryPointArgumentRoutingTest.test_a_narrower_pattern_is_let_through_to_the_runner,
              TestEntryPointArgumentRoutingTest.test_no_argument_is_still_build_then_the_fast_tier,
              TestEntryPointArgumentRoutingTest.test_help_through_mise_builds_and_runs_nothing),

        block("full-tier-composition",
              "what the full tier builds: the dev variant and then the portable one (each configure receives its own"
              " MMDM_PORTABLE_BUILD) and both products are on disk (build/mmdm.exe on Windows, build/mmdm"
              " elsewhere). It makes its own fake repo (task-full) with its"
              " own configure-args.txt and the product under build/ and build/portable-build/. These cases' product"
              " paths do not intersect and they share no mutable state.",
              TestTaskCompositionTest.test_the_full_tier_builds_the_dev_variant_then_the_portable_one),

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
              "the --no-build family: it configures nothing while the cases still run, a given exe (--mmdm)"
              " reaches the runner unchanged, it does not eat --allow-stale-binary, and it does not exempt the"
              " stale guard (those two cases use the real runner plus a src/main.cpp with a chosen mtime). Each of"
              " the four makes its own fake repo (task-nobuild / task-orthogonal / task-own-exe-passthrough /"
              " stale-nobuild / fresh-nobuild). These cases' product paths do not intersect and they share no"
              " mutable state.",
              TestNoBuildTest.test_no_build_runs_no_configure_at_all_but_the_tests_still_run,
              TestNoBuildTest.test_no_build_and_allow_stale_binary_are_orthogonal,
              TestNoBuildTest.test_mmdm_reaches_the_runner_untouched,
              TestNoBuildDoesNotEatTheGuardTest
              .test_no_build_still_refuses_a_stale_binary_with_rc_2_and_names_the_newest_source,
              TestNoBuildDoesNotEatTheGuardTest.test_the_same_task_runs_the_tests_when_the_exe_is_fresh),
    )


if __name__ == "__main__":
    unittest.main(verbosity=2)
