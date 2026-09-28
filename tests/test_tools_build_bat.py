#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tools/build.bat 的退出码纪律：**构建失败绝不许打印 [OK]**。

实测坑（本仓库 2026-09，父 agent 并发跑两套测试时撞出来的真事）：
  被另一进程锁住 mmdm.exe 时：cmake --build 打印 LINK : fatal error LNK1104 / ninja: build stopped，
  但 cmd 里 `if errorlevel 1` 之后看到的 %ERRORLEVEL% 是 **-1**（不是 2），而 `if errorlevel 1` 的语义是
  「>= 1」⇒ -1 被当成成功；旧 exe 还在 ⇒ 旧脚本打印 [OK] ...mmdm.exe 并 exit /b 0。
  实测复现（真仓库 + 独占锁 + 碰一下 src/cli/main.cpp）：旧脚本 rc=0 且打印 [OK]；
  改成本段这套（call + 立刻存 %ERRORLEVEL% + if not "%RC%"=="0"）之后 rc=3 且 [FAIL] 里写明 rc=-1。

本文件用**假 cmake**（坏掉时目标文件仍然在）把这条路钉死：
  * 能红的那条：假 cmake 在 --build 时非零退出、旧 exe 还在 ⇒ 断言脚本**非零退出**且**不打印 [OK]**；
  * 正控：假 cmake 成功 ⇒ rc=0 且打印 [OK]（否则上面那条会被「永远报错」蒙混过关）；
  * 成功但 exe 被删 ⇒ rc=4、不打印 [OK]；configure 失败 ⇒ rc=2、不打印 [OK]、不进 build；
  * 假 cmake 用 `exit /b -1`（就是上面那个真坑的形态）⇒ 仍然必须判失败。
"""
import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BUILD_BAT = os.path.join(ROOT, "tools", "build.bat")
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


def run_build(repo):
    env = dict(os.environ)
    env["MMDM_VCVARS"] = os.path.join(repo, "vcvars64.bat")
    env["MMDM_CMAKE"] = os.path.join(repo, "bin", "cmake.bat")
    env["MMDM_NINJA"] = os.path.join(repo, "bin", "ninja.exe")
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
        self.assertNotIn("[OK]", out, "构建失败却打印了 [OK]：\n%s" % out)
        self.assertIn("[FAIL]", out)
        self.assertIn("rc=7", out, "失败信息里要带真实的 cmake 退出码")
        self.assertIn("[INFO] build", out, "configure 是成功的，应该真的走到 build 这一步")
        self.assertEqual(rc, 3, "build 失败应走 :build_failed（rc=3）")

    def test_negative_errorlevel_from_cmake_is_still_a_failure(self):
        """就是那个真坑的形态：cmd 里 %ERRORLEVEL% = -1（if errorlevel 1 会漏判）。"""
        rc, out = run_build(make_fake_repo("build-neg", build_exit_style="-1"))
        self.assertNotEqual(rc, 0, "rc=-1 被当成成功了：\n%s" % out)
        self.assertNotIn("[OK]", out)
        self.assertIn("rc=-1", out)

    def test_successful_build_still_reports_ok(self):
        rc, out = run_build(make_fake_repo("build-ok", build_rc="0"))
        self.assertEqual(rc, 0, out)
        self.assertIn("[OK]", out)
        self.assertNotIn("[FAIL]", out)

    def test_success_without_exe_is_a_failure(self):
        rc, out = run_build(make_fake_repo("no-exe", build_rc="0", delete_exe_on_build=True))
        self.assertNotEqual(rc, 0, out)
        self.assertNotIn("[OK]", out)
        self.assertEqual(rc, 4, "exe 不在应走 :no_exe（rc=4）")

    def test_configure_failure_never_reaches_the_build_step(self):
        rc, out = run_build(make_fake_repo("configure-fail", configure_rc="5"))
        self.assertNotEqual(rc, 0, out)
        self.assertNotIn("[OK]", out)
        self.assertIn("rc=5", out)
        self.assertEqual(rc, 2, "configure 失败应走 :configure_failed（rc=2）")
        self.assertNotIn("[INFO] build", out, "configure 就失败了，不该再去 build")

    def test_the_script_checks_the_exe_after_a_successful_build(self):
        """把「目标文件在不在」这条也钉住：成功但没产物必须红（否则等于只看 rc）。"""
        rc, out = run_build(make_fake_repo("no-exe-2", build_rc="0", stale_exe=False))
        self.assertNotEqual(rc, 0, out)
        self.assertNotIn("[OK]", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
