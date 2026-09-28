#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tools/test.bat 与 build.bat 配套的**失败语义**：构建失败 => rc=2、**一行测试都不跑**、stderr 说清原因。

实测（本仓 2026-09，用独占锁制造真 LNK1104）：`tools\test.bat` 在 build 失败时 rc=2、不出现 `Ran ` 行、
不出现 `[OK] tests`，stderr 是 `[FAIL] build failed (rc=…), tests were not run`。这条契约必须钉住：
否则「构建失败 + 旧 exe」会被读成「测试通过」。

顺带把 `call build.bat` 之后的判据也收成和 build.bat 同一套（存 %ERRORLEVEL% 再比，不用裸 `if errorlevel 1`）——
裸写法在 cmd 里遇到 -1 会漏判（E5 实测过），那正好是本文件 neg-rс 那条用例要抓的东西。

本文件自带假仓库（复制**当次**的 tools/test.bat），不依赖真 VS/ninja，也不碰别人的测试。
"""
import os
import shutil
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TEST_BAT = os.path.join(ROOT, "tools", "test.bat")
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
    """假仓库：真 tools/test.bat + 假 tools/build.bat（指定 rc）+ 会写 marker 的 run_all.py 替身。"""
    repo = os.path.join(TMP, name)
    shutil.rmtree(repo, ignore_errors=True)
    os.makedirs(os.path.join(repo, "build"))
    os.makedirs(os.path.join(repo, "tools"))
    shutil.copyfile(TEST_BAT, os.path.join(repo, "tools", "test.bat"))
    _write(os.path.join(repo, "tools", "build.bat"),
           "@echo off\necho [fake build.bat] rc=" + build_rc + "\nexit /b " + build_rc + "\n")
    stub = os.path.join(repo, "tests", "run_all.py")
    os.makedirs(os.path.dirname(stub), exist_ok=True)
    with open(stub, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(STUB_RUN_ALL)
    with open(os.path.join(repo, "build", "mmdm.exe"), "wb") as handle:
        handle.write(b"dummy\n")
    return repo, os.path.join(repo, "ran-tests.marker")


def run_test_bat(repo):
    proc = subprocess.run([os.environ.get("COMSPEC", "cmd.exe"), "/c",
                           os.path.join("tools", "test.bat")],
                          cwd=repo, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=120)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


@unittest.skipUnless(os.name == "nt", "tools/test.bat 只在 Windows 上有意义")
class TestBatFailureContractTest(unittest.TestCase):

    def test_build_failure_blocks_tests(self):
        """★ 主负例 ★ build rc=1 -> test.bat rc=2、不跑测试、stderr 说清原因。"""
        repo, marker = make_fake_repo("build-fail", "1")
        rc, out = run_test_bat(repo)
        self.assertEqual(rc, 2, out)
        self.assertFalse(os.path.exists(marker), "构建失败却把测试跑起来了：%s" % out)
        self.assertIn("build failed", out)
        self.assertIn("tests were not run", out)
        self.assertNotIn("[OK] tests", out)
        self.assertNotIn("[stub] run_all", out)

    def test_negative_build_rc_is_still_a_failure(self):
        """假 build.bat `exit /b -1`（cmd 里真会出现的形态）-> 仍然不许放行测试。"""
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

    def test_successful_build_runs_the_tests(self):
        repo, marker = make_fake_repo("build-ok", "0")
        rc, out = run_test_bat(repo)
        self.assertEqual(rc, 0, out)
        self.assertIn("[stub] run_all ran", out)
        self.assertIn("[OK] tests", out)
        self.assertTrue(os.path.exists(marker), "build 成功却没跑测试")


if __name__ == "__main__":
    unittest.main(verbosity=2)
