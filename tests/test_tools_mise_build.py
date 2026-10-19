#!/usr/bin/env python3
# SELF-TEST-MODULE: mise run build -- the build entry point's own contract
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
import verify_qt  # noqa: E402
from run_all import block  # noqa: E402
import tmp_root  # noqa: E402

TOOLS_COPIED = ("pinned_python.py", "verify_python_pin.py", "gui_cache_guard.py",
                "cmake_driver.py", "verify_qt.py", "dsh_root.py", "hashing.py",
                "build_dir_holders.py")
PYTHON_PREFIX = os.path.dirname(os.path.abspath(sys.executable))
BUILD_OK_LINE = re.compile(r"\[OK\].*mmdm\.exe")
TMP = tmp_root.outside_tmp_dir("mmdm-mise-build")  # 每次整跑一个唯一落点：两棵树同时跑档位时不互删现场。
MISE = "mise"


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="ascii", newline="\r\n") as handle:
        handle.write(text)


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
    for dummy in ("ninja.exe", "cl.exe"):
        _write(os.path.join(repo, "bin", dummy), "not a program; nothing may start this file\n")
    _write(os.path.join(repo, "vcvars64.bat"),
           "@echo off\nset \"PATH=%~dp0bin;%PATH%\"\n")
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
    env["MMDM_BUILD_DIR"] = os.path.join(repo, "build")
    env["MMDM_VCVARS"] = os.path.join(repo, "vcvars64.bat")
    env["MMDM_CMAKE"] = os.path.join(repo, "bin", "cmake.bat")
    env["MMDM_NINJA"] = os.path.join(repo, "bin", "ninja.exe")
    env["MMDM_PYTHON_ROOT"] = PYTHON_PREFIX
    # 假树在仓外，mise 会当未信任配置，要指名信任，别让提示挂住。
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


@unittest.skipUnless(os.name == "nt", "the vcvars64 + fake-toolchain chain only makes sense on Windows")
class BuildEntryPointExitCodeTest(unittest.TestCase):
    def test_build_failure_with_stale_exe_must_not_report_ok(self):
        rc, out = run_build(make_fake_repo("build-fail", build_rc="7"))
        self.assertNotEqual(rc, 0, "the build failed yet returned 0:\n%s" % out)
        self.assertNotRegex(out, BUILD_OK_LINE, "the build failed yet it printed the build-succeeded [OK] ...mmdm.exe line:\n%s" % out)
        self.assertIn("[FAIL]", out)
        self.assertIn("rc=7", out, "the failure message has to carry the real cmake exit code")
        self.assertIn("[INFO] build", out, "configure succeeded, so it really has to reach the build step")
        self.assertEqual(rc, 3, "a failing build has to take the build-failure path (rc=3)")

    def test_negative_errorlevel_from_cmake_is_still_a_failure(self):
        rc, out = run_build(make_fake_repo("build-neg", build_exit_style="-1"))
        self.assertNotEqual(rc, 0, "rc=-1 was taken for success:\n%s" % out)
        self.assertNotRegex(out, BUILD_OK_LINE, "the build failed yet it printed the build-succeeded [OK] ...mmdm.exe line")
        self.assertIn("rc=-1", out, "the verdict has to carry the real code cmd reported (not its unsigned rendering)")

    def test_successful_build_still_reports_ok(self):
        rc, out = run_build(make_fake_repo("build-ok", build_rc="0"))
        self.assertEqual(rc, 0, out)
        self.assertRegex(out, BUILD_OK_LINE)
        self.assertNotIn("[FAIL]", out)

    def test_success_without_exe_is_a_failure(self):
        rc, out = run_build(make_fake_repo("no-exe", build_rc="0", delete_exe_on_build=True))
        self.assertNotEqual(rc, 0, out)
        self.assertNotRegex(out, BUILD_OK_LINE, "the build failed yet it printed the build-succeeded [OK] ...mmdm.exe line")
        self.assertEqual(rc, 4, "a missing exe has to take the missing-product path (rc=4)")

    def test_configure_failure_never_reaches_the_build_step(self):
        rc, out = run_build(make_fake_repo("configure-fail", configure_rc="5"))
        self.assertNotEqual(rc, 0, out)
        self.assertNotRegex(out, BUILD_OK_LINE, "the build failed yet it printed the build-succeeded [OK] ...mmdm.exe line")
        self.assertIn("rc=5", out)
        self.assertEqual(rc, 2, "a failing configure has to take the configure-failure path (rc=2)")
        self.assertNotIn("[INFO] build", out, "configure already failed, it must not go on to build")

    def test_a_prefix_without_python_is_red_before_configure(self):
        empty = os.path.join(TMP, "no-python-here")
        shutil.rmtree(empty, ignore_errors=True)
        os.makedirs(empty)
        rc, out = run_build(make_fake_repo("py-pin-missing"), extra_env={"MMDM_PYTHON_ROOT": empty})
        self.assertNotEqual(rc, 0, out)
        self.assertNotRegex(out, BUILD_OK_LINE, "the build failed yet it printed the build-succeeded [OK] ...mmdm.exe line")
        self.assertIn("[FAIL]", out)
        self.assertIn(os.path.join(empty, "python.exe"), out)
        self.assertEqual(rc, 5, "a missing python has to take the pinned-CPython-missing path (rc=5)")
        self.assertNotIn("[INFO] configure", out, "the pin did not pass, it must not go on to configure")

    def test_a_python_that_is_not_a_program_is_red_by_name_without_starting_it(self):
        # 假 exe 只当盘上的文件：真去起它 Windows 会弹「不支持的 16 位应用程序」模态框。
        broken = os.path.join(TMP, "broken-python")
        shutil.rmtree(broken, ignore_errors=True)
        os.makedirs(broken)
        with open(os.path.join(broken, "python.exe"), "w", encoding="ascii") as handle:
            handle.write("this is not an interpreter")
        rc, out = run_build(make_fake_repo("py-pin-broken"), extra_env={"MMDM_PYTHON_ROOT": broken})
        self.assertNotEqual(rc, 0, out)
        self.assertNotRegex(out, BUILD_OK_LINE, "the build failed yet it printed the build-succeeded [OK] ...mmdm.exe line")
        self.assertEqual(rc, 6, "a failing pin has to take the pin-mismatch path (rc=6)")
        self.assertIn(os.path.join(broken, "python.exe").replace("\\", "/"),
                      out.replace("\\", "/"), "the verdict has to name that file")
        self.assertIn("not a program that can be started", out,
                      "the verdict has to name that it is not a launchable image -- that comes from the image header, not from the system loader")
        self.assertIn("refused here instead of being started", out,
                      "it has to spell out that this time it did **not** launch it (launching it pops a modal box)")
        self.assertNotIn("[INFO] configure", out)

    def test_a_wrong_pin_series_is_red_by_name(self):
        repo = make_fake_repo("py-pin-version")
        break_pin_check(repo)
        rc, out = run_build(repo)
        self.assertNotEqual(rc, 0, out)
        self.assertEqual(rc, 6, "a series mismatch has to take the pin-mismatch path (rc=6)")
        self.assertIn("3.13", out, "it has to name the expected series")
        self.assertIn("%d.%d.%d" % sys.version_info[:3], out, "it has to name the version that was found")
        self.assertNotIn("[INFO] configure", out, "the pin did not pass, it must not go on to configure")
        self.assertNotRegex(out, BUILD_OK_LINE)

    def test_the_script_checks_the_exe_after_a_successful_build(self):
        rc, out = run_build(make_fake_repo("no-exe-2", build_rc="0", stale_exe=False))
        self.assertNotEqual(rc, 0, out)
        self.assertNotRegex(out, BUILD_OK_LINE, "the build failed yet it printed the build-succeeded [OK] ...mmdm.exe line")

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
        self.assertIn("[FAIL] build failed", out)
        self.assertIn("[HOLDER] pid=%d" % holder.pid, out,
                      "the failure has to name the process that is holding the product:\n%s" % out)
        self.assertIn(held, out, "and it has to name the product it judged")

    def test_it_says_so_when_nothing_is_holding_it(self):
        repo = make_fake_repo("build-fail-nobody", build_rc="7")
        rc, out = run_build(repo)
        self.assertEqual(rc, 3, out)
        self.assertIn("nothing this host can see is running out of", out, out)

    def test_a_missing_holder_tool_is_named_instead_of_passing_silently(self):
        repo = make_fake_repo("build-fail-no-tool", build_rc="7")
        os.remove(os.path.join(repo, "tools", "build_dir_holders.py"))
        rc, out = run_build(repo)
        self.assertEqual(rc, 3, out)
        self.assertIn("the holder tool is missing", out, out)


QT_IN_CACHE = "D:/fake-qt/6.11.2/msvc2022_64"


def write_cache(repo, entries):
    path = os.path.join(repo, "build", "CMakeCache.txt")
    with open(path, "w", encoding="utf-8", newline="\r\n") as handle:
        handle.write("//the cache a previous configure wrote\n" + "\n".join(entries) + "\n")
    return path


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
        self.assertIn("[FAIL]", out)
        self.assertIn("CMakeCache.txt", out, "the verdict has to name which cache it judged")
        self.assertIn("MMDM_QT_ROOT", out)
        self.assertIn("MMDM_GUI_OFF", out, "the verdict has to offer the way out: declaring it off explicitly")
        self.assertEqual(cache_bytes(cache), before, "while refusing it must not change a single byte of the cache")
        self.assertNotIn("[INFO] configure", out, "having refused it must not configure")
        self.assertNotIn("[fake cmake] configure", out)
        self.assertNotRegex(out, BUILD_OK_LINE)

    def test_the_qt_marker_that_survives_an_empty_knob_is_enough(self):
        # 空串 -D 把 MMDM_QT_ROOT:PATH 清成空，而 Qt6*_DIR 还在（本机实测）。
        repo = make_fake_repo("gui-on-empty-knob")
        cache = write_cache(repo, ["MMDM_QT_ROOT:PATH=",
                                   "Qt6Core_DIR:PATH=" + QT_IN_CACHE + "/lib/cmake/Qt6Core"])
        before = cache_bytes(cache)
        rc, out = run_build(repo)
        self.assertEqual(rc, 7, out)
        self.assertIn("Qt6Core_DIR", out, "the verdict has to name the real entry in the cache")
        self.assertEqual(cache_bytes(cache), before, "while refusing it must not change a single byte of the cache")
        self.assertNotIn("[INFO] configure", out)

    def test_giving_the_qt_root_back_lets_the_build_go_on(self):
        repo = make_fake_repo("gui-on-qt-given")
        write_cache(repo, ["MMDM_QT_ROOT:PATH=" + QT_IN_CACHE])
        rc, out = run_build(repo, extra_env={"MMDM_QT_ROOT": QT_IN_CACHE})
        self.assertEqual(rc, 0, out)
        self.assertIn("[fake cmake] configure", out, "with MMDM_QT_ROOT given it has to configure as usual")
        self.assertRegex(out, BUILD_OK_LINE)
        self.assertNotIn("[FAIL]", out)

    def test_declaring_the_gui_off_lets_the_build_go_on(self):
        repo = make_fake_repo("gui-on-declared-off")
        write_cache(repo, ["MMDM_QT_ROOT:PATH=" + QT_IN_CACHE])
        rc, out = run_build(repo, extra_env={"MMDM_GUI_OFF": "1"})
        self.assertEqual(rc, 0, out)
        self.assertIn("[fake cmake] configure", out, "with the GUI explicitly declared off it has to configure as usual")
        self.assertRegex(out, BUILD_OK_LINE)
        self.assertNotIn("[FAIL]", out)

    def test_a_build_dir_that_never_had_a_gui_builds_as_usual(self):
        repo = make_fake_repo("gui-off")
        write_cache(repo, ["MMDM_QT_ROOT:PATH=", "NANOEM_ENABLE_QT:BOOL=OFF"])
        rc, out = run_build(repo)
        self.assertEqual(rc, 0, out)
        self.assertIn("[fake cmake] configure", out)
        self.assertRegex(out, BUILD_OK_LINE)
        self.assertNotIn("[FAIL]", out)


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
        self.assertIn("[INFO] MMDM_QT_AUTO=1: Qt found automatically = %s" % want, out,
                      "the Qt that was found has to be named (the fake repo own .dsh is the first automatic candidate)")
        self.assertIn('-DMMDM_QT_ROOT="%s"' % want, out,
                      "the root that was found has to really reach the configure arguments handed to cmake")

    def test_without_a_candidate_the_build_stays_green_without_a_gui(self):
        base = os.path.join(TMP, "auto")
        repo = make_fake_repo("nowhere", base=base)
        rc, out = run_build(repo, extra_env={"MMDM_QT_AUTO": "1"})
        self.assertEqual(rc, 0, out)
        self.assertNotIn("[FAIL]", out, "no Qt among the automatic candidates is not a failure: a build without a GUI is legitimate")
        self.assertIn("no automatic candidate holds a Qt install", out)
        self.assertIn("[fake cmake] configure", out, "without Qt only the GUI has to be absent, configure must not be blocked")
        self.assertRegex(out, BUILD_OK_LINE)

    def test_an_explicit_root_wins_over_the_knob(self):
        repo = make_fake_repo("auto-explicit")
        make_qt_root(repo)
        rc, out = run_build(repo, extra_env={"MMDM_QT_AUTO": "1", "MMDM_QT_ROOT": QT_IN_CACHE})
        self.assertEqual(rc, 0, out)
        self.assertNotIn("Qt found automatically", out, "an explicitly given root is authoritative, the find-it-yourself path must not run")
        self.assertIn('-DMMDM_QT_ROOT="%s"' % QT_IN_CACHE, out)

    def test_declaring_no_gui_wins_over_the_knob(self):
        repo = make_fake_repo("auto-gui-off")
        make_qt_root(repo)
        rc, out = run_build(repo, extra_env={"MMDM_QT_AUTO": "1", "MMDM_GUI_OFF": "1"})
        self.assertEqual(rc, 0, out)
        self.assertNotIn("Qt found automatically", out,
                         "MMDM_GUI_OFF=1 is the declaration that this run has no GUI, so the find-it-yourself path must not run")
        self.assertIn("[fake cmake] args=", out)
        self.assertIn('-DMMDM_QT_ROOT=""', out, "when the GUI is declared off the string passed through to cmake is empty")

    def test_a_resolver_that_fails_is_refused_by_name(self):
        repo = make_fake_repo("auto-resolver-rc2")
        write_stub_resolver(repo, "import sys\nsys.stderr.write('old tools tree\\n')\nsys.exit(2)\n")
        rc, out = run_build(repo, extra_env={"MMDM_QT_AUTO": "1"})
        self.assertEqual(rc, 9, "if the resolver itself is broken it has to refuse rather than quietly produce an exe without a GUI:\n" + out)
        self.assertIn("[FAIL]", out)
        self.assertIn("rc=2", out, "the resolver exit code has to be carried out")
        self.assertIn(os.path.join("tools", "verify_qt.py"), out)
        self.assertNotIn("[INFO] configure", out, "having refused it must not configure")

    def test_a_resolver_that_prints_nothing_is_refused_by_name(self):
        repo = make_fake_repo("auto-resolver-empty")
        write_stub_resolver(repo, "import sys\nsys.exit(0)\n")
        rc, out = run_build(repo, extra_env={"MMDM_QT_AUTO": "1"})
        self.assertEqual(rc, 9, out)
        self.assertIn("printed no path", out, "exit code 0 with not a single character printed deserves its own naming")
        self.assertNotIn("[INFO] configure", out)

    def test_a_missing_resolver_is_refused_by_name(self):
        repo = make_fake_repo("auto-resolver-missing")
        os.remove(os.path.join(repo, "tools", "verify_qt.py"))
        rc, out = run_build(repo, extra_env={"MMDM_QT_AUTO": "1"})
        self.assertEqual(rc, 9, out)
        self.assertIn("resolver is missing", out)
        self.assertIn("refusing to guess", out, "the verdict has to offer both ways out")
        self.assertNotIn("[INFO] configure", out)


# BLOCK-MODULE: block_partition


def block_partition():
    return (
        block("exit-codes",
              "the build entry point's failure contract and exit codes: a failing configure / a failing"
              " build / a negative errorlevel / a missing product / the pin checks / the pass-through"
              " arguments. Each of the ten makes its own fake repo (build-fail / build-neg / build-ok /"
              " no-exe / configure-fail / py-pin-missing / py-pin-broken / py-pin-version / no-exe-2 /"
              " build-args) plus the two helper directories only this block feeds (no-python-here /"
              " broken-python, each created by the case that uses it). These cases' product paths do not"
              " intersect and they share no mutable state.",
              BuildEntryPointExitCodeTest.test_build_failure_with_stale_exe_must_not_report_ok,
              BuildEntryPointExitCodeTest.test_negative_errorlevel_from_cmake_is_still_a_failure,
              BuildEntryPointExitCodeTest.test_successful_build_still_reports_ok,
              BuildEntryPointExitCodeTest.test_success_without_exe_is_a_failure,
              BuildEntryPointExitCodeTest.test_configure_failure_never_reaches_the_build_step,
              BuildEntryPointExitCodeTest.test_a_prefix_without_python_is_red_before_configure,
              BuildEntryPointExitCodeTest
              .test_a_python_that_is_not_a_program_is_red_by_name_without_starting_it,
              BuildEntryPointExitCodeTest.test_a_wrong_pin_series_is_red_by_name,
              BuildEntryPointExitCodeTest.test_the_script_checks_the_exe_after_a_successful_build,
              BuildEntryPointExitCodeTest.test_the_build_arguments_reach_cmake_untouched),

        block("gui-switch",
              "a build directory that has the GUI on while MMDM_QT_ROOT is not given this time: refuse,"
              " name that cache, and offer both ways out (MMDM_QT_ROOT or MMDM_GUI_OFF=1); the refusing run"
              " must not change a single byte of the cache. Each of the five makes its own fake repo"
              " (gui-on / gui-on-empty-knob / gui-on-qt-given / gui-on-declared-off / gui-off) and writes"
              " its own build/CMakeCache.txt. These cases' product paths do not intersect and they share no"
              " mutable state.",
              BuildDirGuiSwitchTest.test_a_gui_configured_build_dir_is_refused_by_name,
              BuildDirGuiSwitchTest.test_the_qt_marker_that_survives_an_empty_knob_is_enough,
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
              .test_a_failed_build_names_the_process_that_is_running_out_of_the_build_dir,
              BuildFailureNamesWhoHoldsTheProductsTest.test_it_says_so_when_nothing_is_holding_it,
              BuildFailureNamesWhoHoldsTheProductsTest
              .test_a_missing_holder_tool_is_named_instead_of_passing_silently),

        block("auto-qt",
              "the candidate resolution behind MMDM_QT_AUTO=1: find the .dsh install by itself and print"
              " which one it found, let an explicitly given root and MMDM_GUI_OFF=1 win over it, treat no"
              " candidate at all as a legitimate build without a GUI (green), and refuse (rc=9) when the"
              " resolver itself is broken. Each of the seven makes its own fake repo (auto-found / nowhere"
              " under TMP/auto / auto-explicit / auto-gui-off / auto-resolver-rc2 / auto-resolver-empty /"
              " auto-resolver-missing), and the three broken-resolver cases replace their own verify_qt.py"
              " only. These cases' product paths do not intersect and they share no mutable state.",
              BuildEntryPointAutoQtTest.test_the_knob_takes_the_qt_the_addressing_finds,
              BuildEntryPointAutoQtTest.test_without_a_candidate_the_build_stays_green_without_a_gui,
              BuildEntryPointAutoQtTest.test_an_explicit_root_wins_over_the_knob,
              BuildEntryPointAutoQtTest.test_declaring_no_gui_wins_over_the_knob,
              BuildEntryPointAutoQtTest.test_a_resolver_that_fails_is_refused_by_name,
              BuildEntryPointAutoQtTest.test_a_resolver_that_prints_nothing_is_refused_by_name,
              BuildEntryPointAutoQtTest.test_a_missing_resolver_is_refused_by_name),
    )


if __name__ == "__main__":
    unittest.main(verbosity=2)
