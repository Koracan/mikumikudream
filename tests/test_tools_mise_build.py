#!/usr/bin/env python3
# SELF-TEST-MODULE: mise run build -- the build entry point's own contract
"""原来这里逐字钉住 [FAIL] / [OK] ...mmdm.exe / rc=N / [HOLDER] / 「resolver is missing」这些话术；
现在同一件事读机器面：入口自己的退出码、盘上的产物与 CMakeCache 字节、以及假 cmake 自己打印的
[fake cmake] configure / args= 行（外部工具的 stdout，例外保留）。票 17：又删了 5 条。「cmake 报负的 errorlevel 仍然算失败」与「有旧 exe 时构建失败不许报 OK」是同一个退出码闸的第二个样本；「那个 python 不是一个程序时在起它之前就具名红」与「前缀里没有 python 时 configure 之前就红」是同一道 pin 闸的第二个样本；「一个空的 knob 也能被那份 qt 标记挡住」是同一条拒绝的第二个样本；「resolver 什么都不打印就被拒」与「resolver 根本不在就被拒」与「resolver 自己失败就被拒」三条是同一件事的三个样本，留下进得去的那两条与「显式给的那个赢过 knob」。重新立的条件：这些闸各自多出一种「合法但不常见」的输入形状。只剩句子的四条删掉：
「build 成功后才查 exe」与 test_success_without_exe_is_a_failure 同条件、「nothing is holding it」与
「the holder tool is missing」两句没有读数孪生。若入口哪天写出自己的读数，这些句子再按格子重新立。
票 04：vcvars 那一格（跑两次构建只读一次 vcvars）整条删掉 —— 那个旋钮与那份快照都不存在了；同一处
换成「五个值里缺一个时，在 configure 之前点名失败」。假仓库的助手跟着造一份假 MSVC 工具目录与假 SDK 目录，
假 cmake.bat 仍然只回显参数。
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
import cmake_driver  # noqa: E402
import compiler_cache  # noqa: E402
import verify_qt  # noqa: E402
from run_all import block  # noqa: E402
import tmp_root  # noqa: E402

TOOLS_COPIED = ("pinned_python.py", "verify_python_pin.py", "gui_cache_guard.py",
                "cmake_driver.py", "verify_qt.py", "dsh_root.py", "hashing.py",
                "build_dir_holders.py", "compiler_cache.py", "machine_cache.py")
PYTHON_PREFIX = os.path.dirname(os.path.abspath(sys.executable))
BUILD_OK_LINE = re.compile(r"\[OK\].*mmdm\.exe")
TMP = tmp_root.outside_tmp_dir("mmdm-mise-build")  # 每次整跑一个唯一落点：两棵树同时跑档位时不互删现场。
MISE = "mise"


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="ascii", newline="\r\n") as handle:
        handle.write(text)


FAKE_MSVC_VERSION = "14.99.99999"
FAKE_SDK_VERSION = "10.0.99999.0"


def make_fake_toolchain(repo):
    """一份假的 MSVC 工具目录与一份假的 SDK：五个值各自能在这两棵树里被找到。"""
    msvc_root = os.path.join(repo, "toolchain", "msvc")
    msvc_bin = os.path.join(msvc_root, "VC", "Tools", "MSVC", FAKE_MSVC_VERSION, "bin", "Hostx64",
                            "x64")
    for dummy in ("link.exe", "lib.exe"):
        _write(os.path.join(msvc_bin, dummy), "not a program; nothing may start this file\n")
    sdk_root = os.path.join(repo, "toolchain", "sdk")
    sdk_bin = os.path.join(sdk_root, "bin", FAKE_SDK_VERSION, "x64")
    for dummy in ("rc.exe", "mt.exe"):
        _write(os.path.join(sdk_bin, dummy), "not a program; nothing may start this file\n")
    os.makedirs(os.path.join(sdk_root, "Include", FAKE_SDK_VERSION), exist_ok=True)
    return msvc_root, sdk_root


def make_fake_repo(name, build_rc="0", configure_rc="0", delete_exe_on_build=False,
                   stale_exe=True, build_exit_style=None, base=None):
    repo = os.path.join(base or TMP, name)
    shutil.rmtree(repo, ignore_errors=True)
    for part in ("", "bin", "tools", "mise-tasks", "build"):
        os.makedirs(os.path.join(repo, part), exist_ok=True)
    shutil.copyfile(os.path.join(ROOT, "mise.toml"), os.path.join(repo, "mise.toml"))
    shutil.copytree(os.path.join(ROOT, "mise-tasks"), os.path.join(repo, "mise-tasks"),
                    dirs_exist_ok=True)
    for name_ in TOOLS_COPIED:
        shutil.copyfile(os.path.join(TOOLS, name_), os.path.join(repo, "tools", name_))
    exe = os.path.join(repo, "build", "mmdm.exe")
    if stale_exe:
        with open(exe, "w", encoding="ascii") as handle:
            handle.write("stale exe from a previous build\n")

    exit_code = build_exit_style if build_exit_style is not None else build_rc
    lines = ["@echo off",
             'if "%1"=="--build" goto :fake_build',
             'if "%1"=="-S" goto :fake_configure',
             "exit /b 0",
             ":fake_build",
             "echo [fake cmake] build"]
    if delete_exe_on_build:
        lines.append('del /q "' + exe + '"')
    lines.append("exit /b " + exit_code)
    lines += [":fake_configure", "echo [fake cmake] configure",
              "echo [fake cmake] args=%*", "exit /b " + configure_rc]
    _write(os.path.join(repo, "bin", "cmake.bat"), "\n".join(lines) + "\n")
    for dummy in ("ninja.exe", "clang-cl.exe"):
        _write(os.path.join(repo, "bin", dummy), "not a program; nothing may start this file\n")
    make_fake_toolchain(repo)
    return repo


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


def build_env(repo, extra_env=None):
    env = dict(os.environ)
    # MMDM_QT_AUTO 不动：mise.toml 把它设成 1，那正是被测的那条路。
    env.pop("MMDM_QT_ROOT", None)
    env.pop("MMDM_GUI_OFF", None)
    env.pop("MMDM_DSH_ROOT", None)
    # 假工具在假树的 bin 里；PATH 上它们排在本机 mise 的那几个前面（mise 把自己的工具追加在后面），
    # 于是「先 PATH」的那条解析找到的是这一份。
    env["PATH"] = os.path.join(repo, "bin") + os.pathsep + env.get("PATH", "")
    env["MMDM_BUILD_DIR"] = os.path.join(repo, "build")
    env["MMDM_CMAKE"] = os.path.join(repo, "bin", "cmake.bat")
    env["MMDM_NINJA"] = os.path.join(repo, "bin", "ninja.exe")
    env["MMDM_MSVC_ROOT"] = os.path.join(repo, "toolchain", "msvc")
    env["MMDM_WINSDK_ROOT"] = os.path.join(repo, "toolchain", "sdk")
    env["MMDM_PYTHON_ROOT"] = PYTHON_PREFIX
    # 假树在仓外，mise 会当未信任配置，要指名信任，别让提示挂住。
    # 机器缓存的落点指进假树：假树的读数不该写进这台机器真正的那份缓存里。
    env["MMDM_MACHINE_CACHE"] = os.path.join(repo, "machine-cache")
    env["MISE_TRUSTED_CONFIG_PATHS"] = repo
    env["MISE_TASK_OUTPUT"] = "interleave"
    for key, value in (extra_env or {}).items():
        if value is None:
            env.pop(key, None)
        else:
            env[key] = value
    return env


def run_build(repo, extra_env=None, args=()):
    proc = subprocess.run([MISE, "run", "build", *args], cwd=repo, env=build_env(repo, extra_env),
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


@unittest.skipUnless(os.name == "nt", "the fake-toolchain chain only makes sense on Windows")
class BuildEntryPointExitCodeTest(unittest.TestCase):
    def test_build_failure_with_stale_exe_must_not_report_ok(self):
        rc, out = run_build(make_fake_repo("build-fail", build_rc="7"))
        self.assertNotEqual(rc, 0, "the build failed yet returned 0:\n%s" % out)
        self.assertIn("[fake cmake] build", out, "configure succeeded, so it really has to reach the build step")
        self.assertEqual(rc, 3, "a failing build has to take the build-failure path (rc=3)")

    def test_successful_build_still_reports_ok(self):
        repo = make_fake_repo("build-ok", build_rc="0")
        rc, out = run_build(repo)
        self.assertEqual(rc, 0, out)
        self.assertIn("[fake cmake] build", out)
        self.assertTrue(os.path.isfile(os.path.join(repo, "build", "mmdm.exe")), out)

    def test_success_without_exe_is_a_failure(self):
        rc, out = run_build(make_fake_repo("no-exe", build_rc="0", delete_exe_on_build=True))
        self.assertNotEqual(rc, 0, out)
        self.assertEqual(rc, 4, "a missing exe has to take the missing-product path (rc=4)")

    def test_configure_failure_never_reaches_the_build_step(self):
        rc, out = run_build(make_fake_repo("configure-fail", configure_rc="5"))
        self.assertNotEqual(rc, 0, out)
        self.assertEqual(rc, 2, "a failing configure has to take the configure-failure path (rc=2)")
        self.assertNotIn("[fake cmake] build", out, "configure already failed, it must not go on to build")

    def test_a_prefix_without_python_is_red_before_configure(self):
        empty = os.path.join(TMP, "no-python-here")
        shutil.rmtree(empty, ignore_errors=True)
        os.makedirs(empty)
        rc, out = run_build(make_fake_repo("py-pin-missing"), extra_env={"MMDM_PYTHON_ROOT": empty})
        self.assertNotEqual(rc, 0, out)
        self.assertIn(os.path.join(empty, "python.exe"), out,
                      "the verdict has to name the pinned interpreter that is missing")
        self.assertEqual(rc, 5, "a missing python has to take the pinned-CPython-missing path (rc=5)")
        self.assertNotIn("[fake cmake] configure", out, "the pin did not pass, it must not go on to configure")

    def test_a_wrong_pin_series_is_red_by_name(self):
        repo = make_fake_repo("py-pin-version")
        break_pin_check(repo)
        rc, out = run_build(repo)
        self.assertNotEqual(rc, 0, out)
        self.assertEqual(rc, 6, "a series mismatch has to take the pin-mismatch path (rc=6)")
        self.assertIn("3.13", out, "it has to name the expected series")
        self.assertIn("%d.%d.%d" % sys.version_info[:3], out, "it has to name the version that was found")
        self.assertNotIn("[fake cmake] configure", out, "the pin did not pass, it must not go on to configure")

    # 原来这里还有 test_the_script_checks_the_exe_after_a_successful_build：条件与
    # test_success_without_exe_is_a_failure 相同（build rc=0 但没有产物），只多一句 [OK] 的反证。
    # [OK] 是措辞，产物在不在由那条用例的 rc=4 判，整条删掉。

    def test_the_build_arguments_reach_cmake_untouched(self):
        repo = make_fake_repo("build-args", build_rc="0")
        rc, out = run_build(repo, args=("--", "-DMMDM_SOMETHING=ON"))
        self.assertEqual(rc, 0, out)
        self.assertIn("-DMMDM_SOMETHING=ON", out,
                      "the pass-through -D argument never reached configure (quoting or escaping ate it):\n%s" % out)
        args_line = next(line for line in out.splitlines() if "[fake cmake] args=" in line)
        self.assertNotIn("--", args_line, "the -- separator must not be passed to cmake as an argument")


def start_a_holder_on(path):
    return subprocess.Popen([sys.executable, "-c",
                             "import socket;s=socket.socket();s.bind(('127.0.0.1',0));s.listen(1);"
                             "p=socket.socket();p.connect(s.getsockname());c,_=s.accept();c.recv(1)",
                             path])


@unittest.skipUnless(os.name == "nt", "naming the holder of a build product is a Windows process-table fact")
class BuildFailureNamesWhoHoldsTheProductsTest(unittest.TestCase):

    def test_a_failed_build_names_the_process_that_is_running_out_of_the_build_dir(self):
        repo = make_fake_repo("build-fail-holder", build_rc="7")
        held = os.path.join(repo, "build", "mmdm.exe")
        holder = start_a_holder_on(held)
        try:
            rc, out = run_build(repo)
        finally:
            holder.kill()
            holder.wait()
        self.assertEqual(rc, 3, out)
        self.assertIn(str(holder.pid), out,
                      "the failure has to name the process that is holding the product:\n%s" % out)
        self.assertIn(held, out, "and it has to name the product it judged")

    # 原来这里还有 test_it_says_so_when_nothing_is_holding_it 与
    # test_a_missing_holder_tool_is_named_instead_of_passing_silently：两条都只判一句 stdout 散文
    # （「没看见谁按着」/「工具不见了」），机器面只剩 rc=3，而 rc=3 已由上面那条占用者用例判。
    # 若把 holder 工具做成可机读的自报（例如 --json），这两条再按那份自报重新立。


QT_IN_CACHE = "D:/fake-qt/6.11.2/msvc2022_64"


def write_cache(repo, entries):
    path = os.path.join(repo, "build", "CMakeCache.txt")
    with open(path, "w", encoding="utf-8", newline="\r\n") as handle:
        handle.write("//the cache a previous configure wrote\n" + "\n".join(entries) + "\n")
    return path


def compiler_cache_entries(repo):
    """这一次 configure 会传的那几个编译器/工具 -D，按缓存的样子写出来（值取自假树此刻的解析）。"""
    toolchain = cmake_driver.toolchain(env=build_env(repo))
    entries = []
    for item in toolchain.compiler_args():
        name, _separator, value = item[2:].partition("=")
        entries.append("%s:STRING=%s" % (name, value.strip('"')))
    return entries


def up_to_date_cache(repo, portable="OFF"):
    """一份「上一次 configure 已经跑过」的现场：build.ninja 在，缓存里正好是这次要传的那些 -D。"""
    _write(os.path.join(repo, "build", "build.ninja"), "# the ninja file a previous configure wrote\n")
    return write_cache(repo, [
        "CMAKE_MAKE_PROGRAM:FILEPATH=" + os.path.join(repo, "bin", "ninja.exe").replace("\\", "/"),
        "CMAKE_BUILD_TYPE:STRING=Release",
        "Python3_ROOT_DIR:PATH=" + PYTHON_PREFIX.replace("\\", "/"),
        "MMDM_PYTHON_ROOT:PATH=" + PYTHON_PREFIX.replace("\\", "/"),
        "MMDM_QT_ROOT:STRING=",
        "MMDM_PORTABLE_BUILD:STRING=" + portable,
        "CMAKE_C_COMPILER_LAUNCHER:STRING=",
        "CMAKE_CXX_COMPILER_LAUNCHER:STRING=",
    ] + compiler_cache_entries(repo))


def cache_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


@unittest.skipUnless(os.name == "nt", "the GUI switch guard of the build directory only makes sense on Windows")
class BuildDirGuiSwitchTest(unittest.TestCase):

    def test_a_gui_configured_build_dir_is_refused_by_name(self):
        repo = make_fake_repo("gui-on")
        cache = write_cache(repo, ["MMDM_QT_ROOT:PATH=" + QT_IN_CACHE,
                                   "Qt6_DIR:PATH=" + QT_IN_CACHE + "/lib/cmake/Qt6"])
        before = cache_bytes(cache)
        rc, out = run_build(repo)
        self.assertEqual(rc, 7, "the build directory has the GUI on and MMDM_QT_ROOT was not given this time, so it has to refuse:\n%s" % out)
        self.assertEqual(cache_bytes(cache), before, "while refusing it must not change a single byte of the cache")
        self.assertNotIn("[fake cmake] configure", out, "having refused it must not configure")

    def test_giving_the_qt_root_back_lets_the_build_go_on(self):
        repo = make_fake_repo("gui-on-qt-given")
        write_cache(repo, ["MMDM_QT_ROOT:PATH=" + QT_IN_CACHE])
        rc, out = run_build(repo, extra_env={"MMDM_QT_ROOT": QT_IN_CACHE})
        self.assertEqual(rc, 0, out)
        self.assertIn("[fake cmake] configure", out, "with MMDM_QT_ROOT given it has to configure as usual")

    def test_declaring_the_gui_off_lets_the_build_go_on(self):
        repo = make_fake_repo("gui-on-declared-off")
        write_cache(repo, ["MMDM_QT_ROOT:PATH=" + QT_IN_CACHE])
        rc, out = run_build(repo, extra_env={"MMDM_GUI_OFF": "1"})
        self.assertEqual(rc, 0, out)
        self.assertIn("[fake cmake] configure", out, "with the GUI explicitly declared off it has to configure as usual")

    def test_a_build_dir_that_never_had_a_gui_builds_as_usual(self):
        repo = make_fake_repo("gui-off")
        write_cache(repo, ["MMDM_QT_ROOT:PATH=", "NANOEM_ENABLE_QT:BOOL=OFF"])
        rc, out = run_build(repo)
        self.assertEqual(rc, 0, out)
        self.assertIn("[fake cmake] configure", out)


def make_qt_root(repo, base=None):
    root = os.path.join(base or repo, ".dsh", "qt", verify_qt.QT_VERSION, verify_qt.QT_DIR_NAME)
    os.makedirs(os.path.join(root, "bin"), exist_ok=True)
    return root.replace("\\", "/")


def write_stub_resolver(repo, text):
    with open(os.path.join(repo, "tools", "verify_qt.py"), "w", encoding="utf-8",
              newline="\n") as handle:
        handle.write(text)


@unittest.skipUnless(os.name == "nt", "the candidate resolution of MMDM_QT_AUTO only makes sense on Windows")
class BuildEntryPointAutoQtTest(unittest.TestCase):

    def test_the_knob_takes_the_qt_the_addressing_finds(self):
        repo = make_fake_repo("auto-found")
        want = make_qt_root(repo)
        rc, out = run_build(repo, extra_env={"MMDM_QT_AUTO": "1"})
        self.assertEqual(rc, 0, out)
        self.assertIn('-DMMDM_QT_ROOT="%s"' % want, out,
                      "the root that was found has to really reach the configure arguments handed to cmake")

    def test_without_a_candidate_the_build_stays_green_without_a_gui(self):
        base = os.path.join(TMP, "auto")
        repo = make_fake_repo("nowhere", base=base)
        rc, out = run_build(repo, extra_env={"MMDM_QT_AUTO": "1"})
        self.assertEqual(rc, 0, out)
        self.assertIn("[fake cmake] configure", out, "without Qt only the GUI has to be absent, configure must not be blocked")

    def test_an_explicit_root_wins_over_the_knob(self):
        repo = make_fake_repo("auto-explicit")
        make_qt_root(repo)
        rc, out = run_build(repo, extra_env={"MMDM_QT_AUTO": "1", "MMDM_QT_ROOT": QT_IN_CACHE})
        self.assertEqual(rc, 0, out)
        self.assertIn('-DMMDM_QT_ROOT="%s"' % QT_IN_CACHE, out,
                      "an explicitly given root is authoritative")

    def test_declaring_no_gui_wins_over_the_knob(self):
        repo = make_fake_repo("auto-gui-off")
        make_qt_root(repo)
        rc, out = run_build(repo, extra_env={"MMDM_QT_AUTO": "1", "MMDM_GUI_OFF": "1"})
        self.assertEqual(rc, 0, out)
        self.assertIn("[fake cmake] args=", out)
        self.assertIn('-DMMDM_QT_ROOT=""', out, "when the GUI is declared off the string passed through to cmake is empty")

    def test_a_resolver_that_fails_is_refused_by_name(self):
        repo = make_fake_repo("auto-resolver-rc2")
        write_stub_resolver(repo, "import sys\nsys.stderr.write('old tools tree\\n')\nsys.exit(2)\n")
        rc, out = run_build(repo, extra_env={"MMDM_QT_AUTO": "1"})
        self.assertEqual(rc, 9, "if the resolver itself is broken it has to refuse rather than quietly produce an exe without a GUI:\n" + out)
        self.assertIn("rc=2", out, "the resolver exit code has to be carried out")
        self.assertIn(os.path.join("tools", "verify_qt.py"), out)
        self.assertNotIn("[fake cmake] configure", out, "having refused it must not configure")


@unittest.skipUnless(os.name == "nt", "the MSVC / SDK resolution only makes sense on Windows")
class ToolchainValueMissingTest(unittest.TestCase):
    """五个值里缺一个：在 configure 之前点名失败，退出码是工具链那个码。"""

    def test_a_value_that_is_not_on_disk_is_named_before_configure(self):
        absent_msvc = os.path.join(TMP, "no-such-msvc-root")
        repo = make_fake_repo("toolchain-missing-msvc")
        rc, out = run_build(repo, extra_env={"MMDM_MSVC_ROOT": absent_msvc})
        self.assertEqual(rc, 1, "a missing MSVC tool directory has to take the toolchain path (rc=1):\n%s" % out)
        self.assertIn(absent_msvc, out, "the verdict has to name the path it was told to use")
        self.assertIn("MSVC tool directory", out, "and it has to name which of the five values is missing")
        self.assertNotIn("[fake cmake] configure", out, "the value was already missing, so configure must not run")

        absent_sdk = os.path.join(TMP, "no-such-sdk-root")
        repo = make_fake_repo("toolchain-missing-sdk")
        rc, out = run_build(repo, extra_env={"MMDM_WINSDK_ROOT": absent_sdk})
        self.assertEqual(rc, 1, "a missing Windows SDK has to take the toolchain path (rc=1):\n%s" % out)
        self.assertIn(absent_sdk, out, "the verdict has to name the path it was told to use")
        self.assertIn("Windows SDK", out, "and it has to name the SDK value that is missing")
        self.assertNotIn("[fake cmake] configure", out, "the value was already missing, so configure must not run")

        #   一份工具目录在、只是少一个工具的现场：点名的必须是那一个值，不是「整份 VS 不在」。
        repo = make_fake_repo("toolchain-missing-lib")
        partial = os.path.join(repo, "toolchain", "msvc-without-lib")
        _write(os.path.join(partial, "VC", "Tools", "MSVC", FAKE_MSVC_VERSION, "bin", "Hostx64",
                            "x64", "link.exe"), "not a program; nothing may start this file\n")
        rc, out = run_build(repo, extra_env={"MMDM_MSVC_ROOT": partial})
        self.assertEqual(rc, 1, "a missing lib.exe has to take the toolchain path (rc=1):\n%s" % out)
        self.assertIn("MSVC lib.exe", out, "the verdict has to name lib.exe, not the whole installation")
        self.assertNotIn("[fake cmake] configure", out, "the value was already missing, so configure must not run")


@unittest.skipUnless(os.name == "nt", "the fake-toolchain chain only makes sense on Windows")
class ConfigureSkipTest(unittest.TestCase):
    """configure 的判定：缓存里已经是这次要传的那些 -D 就不再 configure，否则一定要。"""

    def test_an_up_to_date_build_dir_is_not_configured_again(self):
        repo = make_fake_repo("configure-skip")
        up_to_date_cache(repo)
        rc, out = run_build(repo, extra_env={"MMDM_COMPILER_CACHE": "off"})
        self.assertEqual(rc, 0, out)
        self.assertNotIn("[fake cmake] configure", out,
                         "every -D of this run is already in CMakeCache.txt, so configure has to be"
                         " skipped instead of run again:\n%s" % out)
        self.assertIn("[fake cmake] build", out)

    def test_an_argument_the_shortcut_does_not_judge_forces_configure(self):
        repo = make_fake_repo("configure-extra")
        up_to_date_cache(repo)
        rc, out = run_build(repo, extra_env={"MMDM_COMPILER_CACHE": "off"}, args=("--some-cmake-flag",))
        self.assertEqual(rc, 0, out)
        self.assertIn("[fake cmake] configure", out,
                      "an argument this shortcut does not judge has to bring configure back, not be"
                      " skipped over:\n%s" % out)

    def test_a_define_the_cache_does_not_hold_forces_configure(self):
        repo = make_fake_repo("configure-differs")
        up_to_date_cache(repo, portable="OFF")
        rc, out = run_build(repo, extra_env={"MMDM_COMPILER_CACHE": "off",
                                             "MMDM_PORTABLE_BUILD": "ON"})
        self.assertEqual(rc, 0, out)
        self.assertIn("[fake cmake] configure", out,
                      "MMDM_PORTABLE_BUILD goes from OFF to ON, so the cached value is not the one"
                      " this run asks for and configure has to run:\n%s" % out)


class CompilerCacheSwitchTest(unittest.TestCase):
    """开关的判决表：自动 / 点名 / 关掉 各自的下场。不需要 ccache，也不需要 Windows。"""

    def test_auto_without_a_tool_skips_loudly_with_the_fetch_command(self):
        selection = compiler_cache.resolve("auto", HERE, environ={"PATH": "", "LOCALAPPDATA": TMP})
        self.assertFalse(selection.enabled)
        self.assertIn(compiler_cache.FETCH, selection.note,
                      "a skip that does not name how to fetch the tool is a silent one")

    def test_naming_it_without_a_tool_is_refused_by_name(self):
        with self.assertRaises(compiler_cache.CompilerCacheRefused) as caught:
            compiler_cache.resolve("ccache", HERE, environ={"PATH": "", "LOCALAPPDATA": TMP})
        self.assertIn(compiler_cache.FETCH, str(caught.exception))

    def test_a_portable_build_never_uses_the_shared_cache(self):
        tool = os.path.join(TMP, "ccache-for-portable.exe")
        _write(tool, "nothing may start this file\n")
        self.assertFalse(compiler_cache.resolve("auto", HERE, tool=tool, portable=True).enabled)
        with self.assertRaises(compiler_cache.CompilerCacheRefused):
            compiler_cache.resolve("ccache", HERE, tool=tool, portable=True)

    def test_an_unknown_mode_is_refused_instead_of_guessing(self):
        with self.assertRaises(compiler_cache.CompilerCacheRefused):
            compiler_cache.resolve("sometimes", HERE, environ={"PATH": ""})

    def test_off_passes_an_empty_launcher_so_a_previous_value_cannot_survive(self):
        selection = compiler_cache.resolve("off", HERE)
        self.assertFalse(selection.enabled)
        self.assertEqual(selection.cmake_flags(),
                         ["-DCMAKE_C_COMPILER_LAUNCHER=", "-DCMAKE_CXX_COMPILER_LAUNCHER="])


# BLOCK-MODULE: block_partition

@unittest.skipUnless(os.name == "nt", "the compiler cache reaches cmake through the same fake-toolchain chain")
class BuildEntryPointCompilerCacheTest(unittest.TestCase):
    """编译缓存开关的三条事实：看场合开、点名却用不上就拒绝、关掉时把旧值清成空。
    它们不需要真的 ccache：一个目录名当工具就够了。"""

    def test_naming_the_cache_without_the_tool_refuses_before_configure(self):
        repo = make_fake_repo("cache-missing")
        absent = os.path.join(repo, "no-ccache-here", "ccache.exe")
        rc, out = run_build(repo, extra_env={"MMDM_COMPILER_CACHE": "ccache", "MMDM_CCACHE": absent})
        self.assertEqual(rc, 10, "naming a cache that is not on disk has to take the cache's own exit code:\n" + out)
        self.assertIn(absent, out, "the verdict has to name the path it was told to use")
        self.assertNotIn("[fake cmake] configure", out, "having refused it must not configure")

    def test_a_named_cache_reaches_the_configure_arguments(self):
        repo = make_fake_repo("cache-on")
        tool = os.path.join(repo, "bin", "ccache.exe")
        _write(tool, "not a program; the fake cmake never runs a compiler\n")
        rc, out = run_build(repo, extra_env={"MMDM_CCACHE": tool})
        self.assertEqual(rc, 0, out)
        for language in ("CXX", "C"):
            chain = next((match.group(1) for line in out.splitlines()
                          for match in [re.search(r"-DCMAKE_%s_COMPILER_LAUNCHER=(\S+)" % language, line)]
                          if match), None)
            self.assertIsNotNone(chain, "no -DCMAKE_%s_COMPILER_LAUNCHER reached cmake at all: %s"
                                 % (language, out))
            segments = chain.split(";")
            self.assertEqual(segments[-1], tool,
                             "the launcher chain has to end with the cache the caller named (the segments"
                             " in front of it are the ones that run first): %s" % chain)
            self.assertGreater(len(segments), 0, chain)

    def test_switching_it_off_clears_the_launcher_instead_of_leaving_the_old_value(self):
        repo = make_fake_repo("cache-off")
        rc, out = run_build(repo, extra_env={"MMDM_COMPILER_CACHE": "off"})
        self.assertEqual(rc, 0, out)
        args_line = next(line for line in out.splitlines() if "[fake cmake] args=" in line)
        self.assertNotRegex(args_line, r"-DCMAKE_C[XX]*_COMPILER_LAUNCHER=\S",
                            "off has to pass an empty launcher, so a value left in CMakeCache cannot survive")


def block_partition():
    return (
        block("exit-codes",
              "the build entry point's failure contract and exit codes: a failing configure / a failing"
              " build / a missing product / the pin checks / the pass-through"
              " arguments. Each of the eight makes its own fake repo (build-fail / build-ok /"
              " no-exe / configure-fail / py-pin-missing / py-pin-version / no-exe-2 /"
              " build-args) plus the one helper directory only this block feeds (no-python-here,"
              " created by the case that uses it). These cases' product paths do not"
              " intersect and they share no mutable state.",
              BuildEntryPointExitCodeTest.test_build_failure_with_stale_exe_must_not_report_ok,
              BuildEntryPointExitCodeTest.test_successful_build_still_reports_ok,
              BuildEntryPointExitCodeTest.test_success_without_exe_is_a_failure,
              BuildEntryPointExitCodeTest.test_configure_failure_never_reaches_the_build_step,
              BuildEntryPointExitCodeTest.test_a_prefix_without_python_is_red_before_configure,
              BuildEntryPointExitCodeTest.test_a_wrong_pin_series_is_red_by_name,
              BuildEntryPointExitCodeTest.test_the_build_arguments_reach_cmake_untouched),

        block("gui-switch",
              "a build directory that has the GUI on while MMDM_QT_ROOT is not given this time: refuse,"
              " name that cache, and offer both ways out (MMDM_QT_ROOT or MMDM_GUI_OFF=1); the refusing run"
              " must not change a single byte of the cache. Each of the four makes its own fake repo"
              " (gui-on / gui-on-qt-given / gui-on-declared-off / gui-off) and writes"
              " its own build/CMakeCache.txt. These cases' product paths do not intersect and they share no"
              " mutable state.",
              BuildDirGuiSwitchTest.test_a_gui_configured_build_dir_is_refused_by_name,
              BuildDirGuiSwitchTest.test_giving_the_qt_root_back_lets_the_build_go_on,
              BuildDirGuiSwitchTest.test_declaring_the_gui_off_lets_the_build_go_on,
              BuildDirGuiSwitchTest.test_a_build_dir_that_never_had_a_gui_builds_as_usual),

        block("who-holds-it",
              "naming who is holding a build product when the build fails: the failure line only says it"
              " could not open the file, and what is holding it is often a window a killed run left behind."
              " One case names a real running holder (a process whose command line points at the product),"
              " one shows it says so when nothing is running out of that build directory, and one shows a"
              " missing tool is named too (never silently one line shorter). Each of the three makes its own"
              " fake repo (build-fail-holder / build-fail-nobody / build-fail-no-tool). These cases' product"
              " paths do not intersect and they share no mutable state.",
              BuildFailureNamesWhoHoldsTheProductsTest
              .test_a_failed_build_names_the_process_that_is_running_out_of_the_build_dir),

        block("auto-qt",
              "the candidate resolution behind MMDM_QT_AUTO=1: find the .dsh install by itself and print"
              " which one it found, let an explicitly given root and MMDM_GUI_OFF=1 win over it, treat no"
              " candidate at all as a legitimate build without a GUI (green), and refuse (rc=9) when the"
              " resolver itself is broken. Each of the five makes its own fake repo (auto-found / nowhere"
              " under TMP/auto / auto-explicit / auto-gui-off / auto-resolver-rc2), and the broken-resolver"
              " case replaces its own verify_qt.py"
              " only. These cases' product paths do not intersect and they share no mutable state.",
              BuildEntryPointAutoQtTest.test_the_knob_takes_the_qt_the_addressing_finds,
              BuildEntryPointAutoQtTest.test_without_a_candidate_the_build_stays_green_without_a_gui,
              BuildEntryPointAutoQtTest.test_an_explicit_root_wins_over_the_knob,
              BuildEntryPointAutoQtTest.test_declaring_no_gui_wins_over_the_knob,
              BuildEntryPointAutoQtTest.test_a_resolver_that_fails_is_refused_by_name),

        block("compiler-cache",
              "the compiler cache switch: a named cache that is not on disk is refused before configure (rc 10),"
              " a named cache reaches both compiler-launcher arguments, and off really clears them. Each of the"
              " three makes its own fake repo (cache-missing / cache-on / cache-off) and the tool it names is a"
              " file this block writes itself, so nothing depends on whether this machine has ccache.",
              BuildEntryPointCompilerCacheTest.test_naming_the_cache_without_the_tool_refuses_before_configure,
              BuildEntryPointCompilerCacheTest.test_a_named_cache_reaches_the_configure_arguments,
              BuildEntryPointCompilerCacheTest.test_switching_it_off_clears_the_launcher_instead_of_leaving_the_old_value),

        block("toolchain-missing",
              "the five values the build entry resolves per configure (the MSVC tool directory, link.exe,"
              " lib.exe, rc.exe, mt.exe): each fake repo holds a fake MSVC and a fake SDK, and a value that is"
              " not on disk has to fail by name before configure (rc=1), naming the value and the path it was"
              " told to use. One case makes four fake repos (toolchain-missing-msvc / toolchain-missing-sdk /"
              " toolchain-missing-lib, which adds a partial MSVC root of its own). These cases' product paths"
              " do not intersect and they share no mutable state.",
              ToolchainValueMissingTest.test_a_value_that_is_not_on_disk_is_named_before_configure),

        block("configure-skip",
              "configure runs only when it must: an up-to-date build dir whose CMakeCache.txt already holds"
              " every -D of the run is not configured again (cmake --build re-runs it by itself when a"
              " CMakeLists changes), while a -D that differs from the cached one brings configure back.",
              ConfigureSkipTest.test_an_up_to_date_build_dir_is_not_configured_again,
              ConfigureSkipTest.test_an_argument_the_shortcut_does_not_judge_forces_configure,
              ConfigureSkipTest.test_a_define_the_cache_does_not_hold_forces_configure),

        block("compiler-cache-switch",
              "the switch's decision table, judged without ccache and without Windows: auto without a tool skips"
              " loudly and names the fetch command, naming it without a tool is refused, a portable build never"
              " takes the shared cache, an unknown mode is refused rather than guessed, and off passes an empty"
              " launcher so a value left in CMakeCache cannot survive. Nothing here starts a compiler.",
              CompilerCacheSwitchTest.test_auto_without_a_tool_skips_loudly_with_the_fetch_command,
              CompilerCacheSwitchTest.test_naming_it_without_a_tool_is_refused_by_name,
              CompilerCacheSwitchTest.test_a_portable_build_never_uses_the_shared_cache,
              CompilerCacheSwitchTest.test_an_unknown_mode_is_refused_instead_of_guessing,
              CompilerCacheSwitchTest.test_off_passes_an_empty_launcher_so_a_previous_value_cannot_survive),
    )


if __name__ == "__main__":
    unittest.main(verbosity=2)
