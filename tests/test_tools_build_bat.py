#!/usr/bin/env python3
import os
import re
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BUILD_BAT = os.path.join(ROOT, "tools", "build.bat")
PIN_CHECK = os.path.join(ROOT, "tools", "verify_python_pin.py")
GUI_GUARD = os.path.join(ROOT, "tools", "gui_cache_guard.py")
PYTHON_PREFIX = os.path.dirname(os.path.abspath(sys.executable))
BUILD_OK_LINE = re.compile(r"\[OK\].*mmdm\.exe")
TMP = os.path.join(ROOT, "build", "test-tmp", "tools-build-bat")
CMD = os.environ.get("COMSPEC", "cmd.exe")


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="ascii", newline="\r\n") as handle:
        handle.write(text)


def make_fake_repo(name, build_rc="0", configure_rc="0", delete_exe_on_build=False,
                   stale_exe=True, build_exit_style=None):
    repo = os.path.join(TMP, name)
    shutil.rmtree(repo, ignore_errors=True)
    os.makedirs(os.path.join(repo, "build"), exist_ok=True)
    os.makedirs(os.path.join(repo, "bin"), exist_ok=True)
    os.makedirs(os.path.join(repo, "tools"), exist_ok=True)
    shutil.copyfile(BUILD_BAT, os.path.join(repo, "tools", "build.bat"))
    shutil.copyfile(PIN_CHECK, os.path.join(repo, "tools", "verify_python_pin.py"))
    shutil.copyfile(GUI_GUARD, os.path.join(repo, "tools", "gui_cache_guard.py"))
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
    lines += [":fake_configure", "echo [fake cmake] configure", "exit /b " + configure_rc]
    _write(os.path.join(repo, "bin", "cmake.bat"), "\n".join(lines) + "\n")
    for dummy in ("ninja.exe", "cl.exe"):
        _write(os.path.join(repo, "bin", dummy), "fake\n")
    _write(os.path.join(repo, "vcvars64.bat"),
           "@echo off\nset \"PATH=%~dp0bin;%PATH%\"\n")
    return repo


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


def run_build(repo, extra_env=None):
    env = dict(os.environ)
    # 这两个开关的结论由用例自己说了算：外面按文档推荐设着 MMDM_QT_ROOT 也不许把它弄漂（None = 删掉）。
    env.pop("MMDM_QT_ROOT", None)
    env.pop("MMDM_GUI_OFF", None)
    env["MMDM_VCVARS"] = os.path.join(repo, "vcvars64.bat")
    env["MMDM_CMAKE"] = os.path.join(repo, "bin", "cmake.bat")
    env["MMDM_NINJA"] = os.path.join(repo, "bin", "ninja.exe")
    env["MMDM_PYTHON_ROOT"] = PYTHON_PREFIX
    for key, value in (extra_env or {}).items():
        if value is None:
            env.pop(key, None)
        else:
            env[key] = value
    proc = subprocess.run([CMD, "/c", os.path.join("tools", "build.bat")], cwd=repo,
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=120, env=env)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


@unittest.skipUnless(os.name == "nt", "tools/build.bat 只在 Windows 上有意义")
class BuildBatExitCodeTest(unittest.TestCase):
    def test_build_failure_with_stale_exe_must_not_report_ok(self):
        rc, out = run_build(make_fake_repo("build-fail", build_rc="7"))
        self.assertNotEqual(rc, 0, "构建失败却返回 0 了：\n%s" % out)
        self.assertNotRegex(out, BUILD_OK_LINE, "构建失败却打印了构建成功那行 [OK] ...mmdm.exe：\n%s" % out)
        self.assertIn("[FAIL]", out)
        self.assertIn("rc=7", out, "失败信息里要带真实的 cmake 退出码")
        self.assertIn("[INFO] build", out, "configure 是成功的，应该真的走到 build 这一步")
        self.assertEqual(rc, 3, "build 失败应走 :build_failed（rc=3）")

    def test_negative_errorlevel_from_cmake_is_still_a_failure(self):
        rc, out = run_build(make_fake_repo("build-neg", build_exit_style="-1"))
        self.assertNotEqual(rc, 0, "rc=-1 被当成成功了：\n%s" % out)
        self.assertNotRegex(out, BUILD_OK_LINE, "构建失败却打印了构建成功那行 [OK] ...mmdm.exe")
        self.assertIn("rc=-1", out)

    def test_successful_build_still_reports_ok(self):
        rc, out = run_build(make_fake_repo("build-ok", build_rc="0"))
        self.assertEqual(rc, 0, out)
        self.assertRegex(out, BUILD_OK_LINE)
        self.assertNotIn("[FAIL]", out)

    def test_success_without_exe_is_a_failure(self):
        rc, out = run_build(make_fake_repo("no-exe", build_rc="0", delete_exe_on_build=True))
        self.assertNotEqual(rc, 0, out)
        self.assertNotRegex(out, BUILD_OK_LINE, "构建失败却打印了构建成功那行 [OK] ...mmdm.exe")
        self.assertEqual(rc, 4, "exe 不在应走 :no_exe（rc=4）")

    def test_configure_failure_never_reaches_the_build_step(self):
        rc, out = run_build(make_fake_repo("configure-fail", configure_rc="5"))
        self.assertNotEqual(rc, 0, out)
        self.assertNotRegex(out, BUILD_OK_LINE, "构建失败却打印了构建成功那行 [OK] ...mmdm.exe")
        self.assertIn("rc=5", out)
        self.assertEqual(rc, 2, "configure 失败应走 :configure_failed（rc=2）")
        self.assertNotIn("[INFO] build", out, "configure 就失败了，不该再去 build")

    def test_a_prefix_without_python_is_red_before_configure(self):
        empty = os.path.join(TMP, "no-python-here")
        shutil.rmtree(empty, ignore_errors=True)
        os.makedirs(empty)
        rc, out = run_build(make_fake_repo("py-pin-missing"), extra_env={"MMDM_PYTHON_ROOT": empty})
        self.assertNotEqual(rc, 0, out)
        self.assertNotRegex(out, BUILD_OK_LINE, "构建失败却打印了构建成功那行 [OK] ...mmdm.exe")
        self.assertIn("[FAIL]", out)
        self.assertIn(os.path.join(empty, "python.exe"), out)
        self.assertEqual(rc, 5, "python 不在应走 :no_python（rc=5）")
        self.assertNotIn("[INFO] configure", out, "pin 没过就不该去 configure")

    def test_a_python_that_cannot_run_is_red_by_name(self):
        broken = os.path.join(TMP, "broken-python")
        shutil.rmtree(broken, ignore_errors=True)
        os.makedirs(broken)
        with open(os.path.join(broken, "python.exe"), "w", encoding="ascii") as handle:
            handle.write("this is not an interpreter")
        rc, out = run_build(make_fake_repo("py-pin-broken"), extra_env={"MMDM_PYTHON_ROOT": broken})
        self.assertNotEqual(rc, 0, out)
        self.assertNotRegex(out, BUILD_OK_LINE, "构建失败却打印了构建成功那行 [OK] ...mmdm.exe")
        self.assertEqual(rc, 6, "pin 失败应走 :python_pin_failed（rc=6）")
        self.assertIn("python.exe", out)
        self.assertIn("pin check failed (rc=", out, "构建脚本要把校验器的 rc 带出来")
        self.assertIn("not the pinned interpreter", out)
        self.assertNotIn("[INFO] configure", out)

    def test_a_wrong_pin_version_is_red_by_name(self):
        repo = make_fake_repo("py-pin-version")
        break_pin_check(repo)
        rc, out = run_build(repo)
        self.assertNotEqual(rc, 0, out)
        self.assertEqual(rc, 6, "版本不符应走 :python_pin_failed（rc=6）")
        self.assertIn("0.0.0", out, "要点名期望的版本")
        self.assertIn("%d.%d.%d" % sys.version_info[:3], out, "要点名找到的版本")
        self.assertNotIn("[INFO] configure", out, "pin 没过就不该去 configure")
        self.assertNotRegex(out, BUILD_OK_LINE)

    def test_the_script_checks_the_exe_after_a_successful_build(self):
        rc, out = run_build(make_fake_repo("no-exe-2", build_rc="0", stale_exe=False))
        self.assertNotEqual(rc, 0, out)
        self.assertNotRegex(out, BUILD_OK_LINE, "构建失败却打印了构建成功那行 [OK] ...mmdm.exe")


#: 假构建目录里「上一次配置带 Qt」的样子：缓存里那两条真记号（MMDM_QT_ROOT 空串时第二条还在）。
QT_IN_CACHE = "D:/fake-qt/6.11.2/msvc2022_64"


def write_cache(repo, entries):
    """在假构建目录里写一份 CMakeCache.txt（真格式：KEY:TYPE=VALUE）。"""
    path = os.path.join(repo, "build", "CMakeCache.txt")
    with open(path, "w", encoding="utf-8", newline="\r\n") as handle:
        handle.write("//上一次 configure 写下的缓存\n" + "\n".join(entries) + "\n")
    return path


def cache_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


@unittest.skipUnless(os.name == "nt", "tools/build.bat 只在 Windows 上有意义")
class BuildDirGuiSwitchTest(unittest.TestCase):
    """构建目录里 GUI 是开的、而这次没有 MMDM_QT_ROOT ⇒ 拒绝，不许静默把它关掉。

    静默重配的代价：mmdm_gui 不再是本次构建图的 target，而上一枚 mmdm_gui.exe 留在原地 ——
    谁跑那枚 exe，判的就是树外的代码。rc=7 只有「拒绝」那条路能产生，所以它同时钉住了判词。
    """

    def test_a_gui_configured_build_dir_is_refused_by_name(self):
        repo = make_fake_repo("gui-on")
        cache = write_cache(repo, ["MMDM_QT_ROOT:PATH=" + QT_IN_CACHE,
                                   "Qt6_DIR:PATH=" + QT_IN_CACHE + "/lib/cmake/Qt6"])
        before = cache_bytes(cache)
        rc, out = run_build(repo)
        self.assertEqual(rc, 7, "构建目录里 GUI 是开的、这次又没给 MMDM_QT_ROOT，必须拒绝：\n%s" % out)
        self.assertIn("[FAIL]", out)
        self.assertIn("CMakeCache.txt", out, "判词要点名它判的是哪份缓存")
        self.assertIn("MMDM_QT_ROOT", out)
        self.assertIn("MMDM_GUI_OFF", out, "判词要给出「显式声明关掉」那条出路")
        self.assertEqual(cache_bytes(cache), before, "拒绝时缓存一个字节都不许改")
        self.assertNotIn("[INFO] configure", out, "拒绝了就不该再 configure")
        self.assertNotIn("[fake cmake] configure", out)
        self.assertNotRegex(out, BUILD_OK_LINE)

    def test_the_qt_marker_that_survives_an_empty_knob_is_enough(self):
        # 事故之后的形状：空串 -D 把 MMDM_QT_ROOT:PATH 清成空，而 Qt6*_DIR 还在（本机实测过）。
        repo = make_fake_repo("gui-on-empty-knob")
        cache = write_cache(repo, ["MMDM_QT_ROOT:PATH=",
                                   "Qt6Core_DIR:PATH=" + QT_IN_CACHE + "/lib/cmake/Qt6Core"])
        before = cache_bytes(cache)
        rc, out = run_build(repo)
        self.assertEqual(rc, 7, out)
        self.assertIn("Qt6Core_DIR", out, "判词要点名缓存里真正的那条记号")
        self.assertEqual(cache_bytes(cache), before, "拒绝时缓存一个字节都不许改")
        self.assertNotIn("[INFO] configure", out)
        self.assertNotRegex(out, BUILD_OK_LINE)

    def test_giving_the_qt_root_back_lets_the_build_go_on(self):
        repo = make_fake_repo("gui-on-qt-given")
        write_cache(repo, ["MMDM_QT_ROOT:PATH=" + QT_IN_CACHE])
        rc, out = run_build(repo, extra_env={"MMDM_QT_ROOT": QT_IN_CACHE})
        self.assertEqual(rc, 0, out)
        self.assertIn("[fake cmake] configure", out, "给了 MMDM_QT_ROOT 就该照常 configure")
        self.assertRegex(out, BUILD_OK_LINE)
        self.assertNotIn("[FAIL]", out)

    def test_declaring_the_gui_off_lets_the_build_go_on(self):
        repo = make_fake_repo("gui-on-declared-off")
        write_cache(repo, ["MMDM_QT_ROOT:PATH=" + QT_IN_CACHE])
        rc, out = run_build(repo, extra_env={"MMDM_GUI_OFF": "1"})
        self.assertEqual(rc, 0, out)
        self.assertIn("[fake cmake] configure", out, "显式声明要关 GUI 就该照常 configure")
        self.assertRegex(out, BUILD_OK_LINE)
        self.assertNotIn("[FAIL]", out)

    def test_a_build_dir_that_never_had_a_gui_builds_as_usual(self):
        # 没有 GUI 的构建是合法的：上一次就是 GUI OFF 的缓存里只有一条空的开关（外加别的条目）。
        repo = make_fake_repo("gui-off")
        write_cache(repo, ["MMDM_QT_ROOT:PATH=", "NANOEM_ENABLE_QT:BOOL=OFF"])
        rc, out = run_build(repo)
        self.assertEqual(rc, 0, out)
        self.assertIn("[fake cmake] configure", out)
        self.assertRegex(out, BUILD_OK_LINE)
        self.assertNotIn("[FAIL]", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
