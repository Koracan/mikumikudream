#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 26 的守卫：**saba oracle harness 的配方必须在 git 里**，且取回/校验链路是通的。

为什么值得一条专门的守卫（2026-09 的事故）：那套 harness 曾经只以「某台机器上的一个 exe +
从没进过 git 的源码 + 从没进过 git 的构建配方」存在。一次清理把它删掉之后，5 条 saba 交叉验证
用例**静默跳过**了很久 —— 因为没有任何检查在看「这些东西还在不在」。

本模块钉三件事（每条都有能红的路，见票 26 的 Comments）：
  ① 配方文件在盘上**且被 git 跟踪**（只在盘上而没进版本库 ⇒ 同一次事故会重演）；
  ② 取回链路是连的：fetch 脚本 -> verify 脚本 -> vendor_refs 里登记的那一份参考源；
  ③ 部署好的 harness 能通过 `tools/verify_saba_harness.py` 的校验；
     ★ 反证 ★ 在一个**沙箱 vendor 根**里把部署副本改一个字节，校验器必须红（不动真树）。
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
if HERE not in sys.path:
    sys.path.insert(0, HERE)
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import vendor_refs  # noqa: E402  —— 参考源定位/取回的唯一实现

PY = sys.executable
RECIPE = os.path.join(TOOLS, "saba_harness")
VERIFY = os.path.join(TOOLS, "verify_saba_harness.py")
FETCH = os.path.join(TOOLS, "fetch_saba_harness.bat")
RECIPE_FILES = ("saba_dump.cpp", "saba_physics_stub.cpp", "CMakeLists.txt", "build.bat",
                "compare_bone_dumps.py", "README.md", "selftest.py", "fidelity.py")


def read(path):
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        return handle.read()


def tracked(path):
    proc = subprocess.run(["git", "ls-files", "--error-unmatch", path], cwd=ROOT,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return proc.returncode == 0


class SabaRecipeIsInGitTest(unittest.TestCase):
    """① 配方在版本库里（反证：把其中一个文件从索引里摘掉 ⇒ 红）。"""

    def test_every_recipe_file_exists_and_is_tracked(self):
        for name in RECIPE_FILES:
            path = os.path.join(RECIPE, name)
            self.assertTrue(os.path.isfile(path), "配方文件不在盘上：%s" % path)
            self.assertTrue(tracked(path),
                            "%s 在盘上但**没有被 git 跟踪** —— 配方必须进版本库，否则删掉就没法重建" % path)

    def test_the_verifier_and_fetch_script_are_tracked_too(self):
        for path in (VERIFY, FETCH):
            self.assertTrue(os.path.isfile(path), "不在盘上：%s" % path)
            self.assertTrue(tracked(path), "没有被 git 跟踪：%s" % path)


class SabaFetchChainTest(unittest.TestCase):
    """② 取回链路：fetch 脚本 -> verify 脚本 -> vendor_refs 登记的那一份。"""

    def test_the_fetch_script_calls_the_verifier_in_fetch_mode(self):
        text = read(FETCH)
        self.assertIn("verify_saba_harness.py", text, "fetch 脚本必须调校验器（pin 只住在那里）")
        self.assertIn("--fetch", text, "fetch 脚本必须以 --fetch 调它")
        self.assertIn("verify_python_pin.py", text, "要沿用仓库的 CPython pin 纪律")

    def test_the_pin_lives_in_the_verifier_and_is_a_full_sha(self):
        text = read(VERIFY)
        found = re.search(r"SABA_REV\s*=\s*\"([0-9a-f]{40})\"", text)
        self.assertTrue(found, "SABA_REV 必须是 40 位十六进制（pin 只住这里）")
        self.assertIn("SABA_URL", text)
        self.assertIn("import vendor_refs", text, "定位必须走唯一实现")

    def test_vendor_refs_registers_the_harness_and_its_own_fetch_command(self):
        text = read(os.path.join(TOOLS, "vendor_refs.py"))
        self.assertIn("\"saba-harness\"", text, "参考源表里必须登记这一份")
        self.assertIn("FETCH_COMMANDS", text, "每份参考源的取回命令只有一份")
        self.assertIn("fetch_saba_harness.bat", text)


class SabaDeployedHarnessTest(unittest.TestCase):
    """③ 部署好的 harness 要能过校验；★ 反证 ★ 沙箱里改一个字节必须红。"""

    def test_the_verifier_is_green_on_this_machine(self):
        try:
            vendor_refs.require("saba-harness")   # 缺 ⇒ SkipTest（带候选 + 取回命令）；显式指错 ⇒ 红
        except vendor_refs.VendorRefUnavailable as exc:
            self.skipTest(str(exc))
        proc = subprocess.run([PY, VERIFY], cwd=ROOT, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT)
        out = proc.stdout.decode("utf-8", "replace")
        self.assertEqual(0, proc.returncode, out)
        self.assertIn("[OK]", out)

    def test_a_tampered_deployed_copy_is_rejected(self):
        """★ 反证 ★：在**沙箱 vendor 根**里把部署副本改一个字节 ⇒ 校验器必须点名红（不动真树）。"""
        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.join(tmp, "vendor")
            harness = os.path.join(root, "saba-harness")
            os.makedirs(harness, exist_ok=True)
            for name in RECIPE_FILES:
                shutil.copyfile(os.path.join(RECIPE, name), os.path.join(harness, name))
            # 沙箱里也放一份“saba 源码副本”，让失败只可能来自「部署 != 配方」
            source = os.path.join(root, "saba")
            os.makedirs(source, exist_ok=True)
            pin = re.search(r"SABA_REV\s*=\s*\"([0-9a-f]{40})\"", read(VERIFY)).group(1)
            with open(os.path.join(source, "REVISION.txt"), "w", encoding="utf-8") as handle:
                handle.write("origin https://example.invalid/saba.git" + chr(10))
                handle.write("revision " + pin + chr(10))
            # 先把 exe 也“就位”（空文件即可：这一步只测「部署 == 配方」那条）
            open(os.path.join(harness, "saba_dump.exe"), "wb").close()
            env = dict(os.environ)
            env["MMDM_VENDOR_DIR"] = root
            clean = subprocess.run([PY, VERIFY], cwd=ROOT, env=env, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT)
            clean_out = clean.stdout.decode("utf-8", "replace")
            self.assertEqual(0, clean.returncode,
                             "沙箱前提不成立（干净副本就该绿）：" + clean_out)
            with open(os.path.join(harness, "saba_dump.cpp"), "ab") as handle:
                handle.write(b"\n// tampered\n")
            dirty = subprocess.run([PY, VERIFY], cwd=ROOT, env=env, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT)
            dirty_out = dirty.stdout.decode("utf-8", "replace")
            self.assertNotEqual(0, dirty.returncode,
                                "改了一个字节却没红 —— 这条校验是空的：\n" + dirty_out)
            self.assertIn("saba_dump.cpp", dirty_out, "红的时候必须点名是哪个文件：\n" + dirty_out)

    def test_an_explicit_but_broken_vendor_root_is_red_not_skipped(self):
        """规矩 2 的严格分支：$MMDM_VENDOR_DIR 显式指了却没有这一份 ⇒ **红**（不是 skip）。"""
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ)
            env["MMDM_VENDOR_DIR"] = tmp   # 目录在，但没有 saba-harness
            proc = subprocess.run(
                [PY, "-c",
                 "import sys; sys.path.insert(0, %r); import vendor_refs;"
                 "vendor_refs.require(\"saba-harness\")" % TOOLS],
                cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            out = proc.stdout.decode("utf-8", "replace")
            self.assertNotEqual(0, proc.returncode, "显式指定却缺必须是红：\n" + out)
            self.assertIn("VendorRefBroken", out)


if __name__ == "__main__":
    unittest.main()
