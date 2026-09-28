#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tools/build.bat 的退出码纪律：**构建失败绝不许打印 [OK]**。

实测坑（本仓库 2026-09，父 agent 并发跑两套测试时撞出来的真事）：
  被另一进程锁住 mmdm.exe 时：cmake --build 打印 LINK : fatal error LNK1104 / ninja: build stopped，
  但 cmd 里 `if errorlevel 1` 之后看到的 %ERRORLEVEL% 是 **-1**（不是 2），而 `if errorlevel 1` 的语义是
  「>= 1」⇒ -1 被当成成功；旧 exe 还在 ⇒ 旧脚本打印 [OK] ...mmdm.exe 并 exit /b 0。
  实测复现（真仓库 + 独占锁 + 碰一下 src/cli/main.cpp）：旧脚本 rc=0 且打印 [OK]；
  改成本段这套（call + 立刻存 %ERRORLEVEL% + if not "%RC%"=="0"）之后 rc=3 且 [FAIL] 里写明 rc=-1。

票 02 又加了一道前置闸门：**嵌入的 CPython 的 pin 校验**（tools/verify_python_pin.py 是 pin 的唯一来源）。
所以假仓库里也要有那个校验器 —— 它是 build.bat 的**一步**，不能被"假仓库里没有"绕过：
  * 前缀里没有 python.exe ⇒ rc=5、点名那个路径、**不去 configure**；
  * 前缀里有个跑不起来的假 python.exe ⇒ rc=6、点名那个路径与校验器的 rc。

本文件用**假 cmake**（坏掉时目标文件仍然在）把这条路钉死：
  * 能红的那条：假 cmake 在 --build 时非零退出、旧 exe 还在 ⇒ 断言脚本**非零退出**且**不打印 [OK]**；
  * 正控：假 cmake 成功 ⇒ rc=0 且打印 [OK]（否则上面那条会被「永远报错」蒙混过关）；
  * 成功但 exe 被删 ⇒ rc=4、不打印 [OK]；configure 失败 ⇒ rc=2、不打印 [OK]、不进 build；
  * 假 cmake 用 `exit /b -1`（就是上面那个真坑的形态）⇒ 仍然必须判失败。
"""
import os
import re
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BUILD_BAT = os.path.join(ROOT, "tools", "build.bat")
# 票 02: build.bat 会先跑 pin 校验器, 所以假仓库里必须也放一份(真文件), 并且把
# MMDM_PYTHON_ROOT 指到**跑本测试的那个解释器**的前缀(= tools/test.bat 保证的那一个)。
PIN_CHECK = os.path.join(ROOT, "tools", "verify_python_pin.py")
PYTHON_PREFIX = os.path.dirname(os.path.abspath(sys.executable))
# build.bat 成功时打的那行（带 exe 路径）。票 02 之后 build.bat 里还会先打**一行**
# pin 校验器的 [OK]（那是另一步，而且真的绿了），所以「构建失败绝不许声称成功」必须
# **点住这一行**，而不是「输出里一个 [OK] 都没有」（后者会把 pin 那行也算进来）。
BUILD_OK_LINE = re.compile(r"\[OK\].*mmdm\.exe")
TMP = os.path.join(ROOT, "build", "test-tmp", "tools-build-bat")
CMD = os.environ.get("COMSPEC", "cmd.exe")


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="ascii", newline="\r\n") as handle:
        handle.write(text)


def make_fake_repo(name, build_rc="0", configure_rc="0", delete_exe_on_build=False,
                   stale_exe=True, build_exit_style=None):
    """造一个假仓库：只有 tools/build.bat（真文件）+ 假 cmake/ninja/cl/vcvars。"""
    repo = os.path.join(TMP, name)
    shutil.rmtree(repo, ignore_errors=True)
    os.makedirs(os.path.join(repo, "build"), exist_ok=True)
    os.makedirs(os.path.join(repo, "bin"), exist_ok=True)
    os.makedirs(os.path.join(repo, "tools"), exist_ok=True)
    shutil.copyfile(BUILD_BAT, os.path.join(repo, "tools", "build.bat"))
    shutil.copyfile(PIN_CHECK, os.path.join(repo, "tools", "verify_python_pin.py"))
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
    """把假仓库里那份校验器的 PIN_VERSION 改掉（"版本不符"这条路的唯一造法）。"""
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
    env["MMDM_VCVARS"] = os.path.join(repo, "vcvars64.bat")
    env["MMDM_CMAKE"] = os.path.join(repo, "bin", "cmake.bat")
    env["MMDM_NINJA"] = os.path.join(repo, "bin", "ninja.exe")
    # 默认指到跑本测试的那个解释器: pin 校验器在假仓库里也要有意义地跑起来。
    env["MMDM_PYTHON_ROOT"] = PYTHON_PREFIX
    env.update(extra_env or {})
    proc = subprocess.run([CMD, "/c", os.path.join("tools", "build.bat")], cwd=repo,
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=120, env=env)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


@unittest.skipUnless(os.name == "nt", "tools/build.bat 只在 Windows 上有意义")
class BuildBatExitCodeTest(unittest.TestCase):

    def test_build_failure_with_stale_exe_must_not_report_ok(self):
        """★ 主负例 ★ 非零退出 + 旧 exe 还在 -> 不许 [OK]，退出码必须非 0。"""
        rc, out = run_build(make_fake_repo("build-fail", build_rc="7"))
        self.assertNotEqual(rc, 0, "构建失败却返回 0 了：\n%s" % out)
        self.assertNotRegex(out, BUILD_OK_LINE, "构建失败却打印了构建成功那行 [OK] ...mmdm.exe：\n%s" % out)
        self.assertIn("[FAIL]", out)
        self.assertIn("rc=7", out, "失败信息里要带真实的 cmake 退出码")
        self.assertIn("[INFO] build", out, "configure 是成功的，应该真的走到 build 这一步")
        self.assertEqual(rc, 3, "build 失败应走 :build_failed（rc=3）")

    def test_negative_errorlevel_from_cmake_is_still_a_failure(self):
        """就是那个真坑的形态：cmd 里 %ERRORLEVEL% = -1（if errorlevel 1 会漏判）。"""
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
        """★ 票 02 ★ 前缀里没有 python.exe ⇒ 红、点名路径、**不去 configure**（rc=5）。"""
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
        """前缀里有个跑不起来的 python.exe ⇒ rc=6（pin 失败），点名那个路径与校验器的 rc。"""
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
        """★ 票 02：版本不符这条路 ★ 校验器说"找到 X / 期望 Y" ⇒ rc=6、不 configure。"""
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
        """把「目标文件在不在」这条也钉住：成功但没产物必须红（否则等于只看 rc）。"""
        rc, out = run_build(make_fake_repo("no-exe-2", build_rc="0", stale_exe=False))
        self.assertNotEqual(rc, 0, out)
        self.assertNotRegex(out, BUILD_OK_LINE, "构建失败却打印了构建成功那行 [OK] ...mmdm.exe")


if __name__ == "__main__":
    unittest.main(verbosity=2)
