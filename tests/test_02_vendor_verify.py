#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 02：三个 vendor 校验脚本的**输入可再生成**，并且被测试流程**真的调用**。

来由：`.dsh/vendor/` 与 `.dsh/spike/` 在一次清理里被删掉之后，`tools/verify_{nanoem,bullet,alembic}_vendor.py`
全成了「参考源找不到 → FAIL」的死脚本，而**没有人发现** —— 因为没有任何测试跑它们。
本文件把两件事钉住：

  1. **它们真的被跑**：参考源在盘上时，逐个真跑脚本并断言 rc=0 与摘要行（不是"文件存在"）；
     不在盘上时按票 01 的 skip 契约 skip（理由里带**取回命令**与**找过的所有候选路径**，
     定位唯一实现在 `tools/vendor_refs.py`；`[SKIP-CENSUS]` 会把它打出来）。
  2. **它们会失败**（票 02 的纪律：每个守护检查都要有一条会失败的路）。四条反证全部**不依赖网络**：
     ① tarball 的 sha256 不是 pin 的值 ⇒ 红；
     ② 把脚本的钉死 pin 改掉一个字符（在**临时副本**上改，不动仓库）⇒ 它必须红；
     ③ 参考源里改一个字节 ⇒ `VERDICT` 必须变成「有 N 处不一致」且 rc≠0；
     ④ 显式指定的 vendor 根里没有这一份参考源 ⇒ 红。

定位一律走 `tools/vendor_refs.py`：本文件不自己拼 `.dsh/vendor` 路径，也不写死本机绝对路径。
"""
import contextlib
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
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import vendor_refs  # noqa: E402 —— 参考源定位/取回的唯一实现

PY = sys.executable
TMP = os.path.join(ROOT, "build", "test-tmp", "vendor-verify")
NANOEM = "verify_nanoem_vendor.py"
BULLET = "verify_bullet_vendor.py"
ALEMBIC = "verify_alembic_vendor.py"
SABA = "verify_saba_harness.py"


def run_script(name, *args):
    """跑一个校验脚本（`tools/<name>`），返回 CompletedProcess（stdout/stderr 已解码）。"""
    return subprocess.run([PY, os.path.join(TOOLS, name), *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=900, cwd=ROOT)


def read(path):
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        return handle.read()


def write(path, text, newline="\n"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline=newline) as handle:
        handle.write(text)


@contextlib.contextmanager
def env(name, value):
    """临时改一个环境变量（value=None = 删掉它），无论成败都还原。"""
    saved = os.environ.get(name)
    if value is None:
        os.environ.pop(name, None)
    else:
        os.environ[name] = value
    try:
        yield
    finally:
        if saved is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = saved


def require_or_skip(test, ref):
    """要一份参考源：不在盘上就按票 01 的契约 skip（reason 里带取回命令与全部候选）。"""
    try:
        return vendor_refs.require(ref)
    except vendor_refs.VendorRefUnavailable as exc:
        test.skipTest(str(exc))
        raise  # pragma: no cover - skipTest 已经抛了


def copy_shared_modules(tree):
    """把被改脚本 import 的**兄弟模块**一起拷进临时树。

    这两条反证把 @tools/<verify_*_vendor.py>@ 拷到临时树里改一个 pin；脚本的 import 链是
    @verify_*_vendor.py -> vendor_refs.py -> hashing.py@（sha256 的**唯一**实现）+ @dsh_root.py@
    （@@.dsh/@@ 寻址的**唯一**实现）—— 缺哪一个，死因都是 ImportError 而不是 pin（那条反证就变成空转）。
    """
    for name in ("vendor_refs.py", "hashing.py", "dsh_root.py"):
        shutil.copyfile(os.path.join(TOOLS, name), os.path.join(tree, name))


class VendorScriptsAreInvokedTest(unittest.TestCase):
    """★ 主控 ★ 三个脚本在参考源在盘上时**真跑**：rc=0 + 摘要行。"""

    def test_nanoem_verify_is_green_using_its_default_reference(self):
        """不带参数跑：脚本自己按 `tools/vendor_refs.py` 的定位规则找参考源（= 真实用法）。"""
        require_or_skip(self, "nanoem")
        proc = run_script(NANOEM)
        out = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, out)
        self.assertIn("VERDICT : 逐字节一致", out)
        self.assertIn("[OK] 参考源", out)
        self.assertIn("files   : archive 校验", out)
        # 摘要行里的 commit 必须是脚本钉的那个（不是"某个 commit"）
        self.assertIn("30acffaa29f5d2eb9e997d69418f2e4b97b5894f", out)

    def test_bullet_verify_is_green_and_prints_the_measured_sha256(self):
        require_or_skip(self, "bullet")
        proc = run_script(BULLET)
        out = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, out)
        self.assertIn("VERDICT : 逐字节一致，未打补丁", out)
        self.assertIn("[OK] 参考源", out)
        found = re.search(r"sha256  : ([0-9a-f]{64})（pin ([0-9a-f]{64})）", out)
        self.assertTrue(found, "要把实测 sha256 与 pin 一起打出来：\n" + out)
        self.assertEqual(found.group(1), found.group(2), "实测值与 pin 必须逐字符相等")
        self.assertEqual(len(found.group(1)), 64, "sha256 是 64 个十六进制字符")

    def test_alembic_and_imath_verify_are_green(self):
        require_or_skip(self, "alembic")
        require_or_skip(self, "imath")
        proc = run_script(ALEMBIC)
        out = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, out)
        self.assertIn("VERDICT : 逐字节一致，未打补丁", out)
        self.assertIn("alembic  1.8.12 @ 6f59e4d0c9012c67e242da510b31d96504db8e01", out)
        self.assertIn("imath    v3.2.1 @ fbcfb9833fe78277299080e8700fcf749a468bb0", out)
        self.assertIn("manifest sha256:", out)

    def test_every_script_can_regenerate_its_own_input(self):
        """「输入可再生成」的静态面：三个脚本都暴露 `--fetch`，且取回走同一份实现。"""
        for name, ref in ((NANOEM, "nanoem"), (BULLET, "bullet"), (ALEMBIC, "alembic"),
                          (SABA, "saba-harness")):
            text = read(os.path.join(TOOLS, name))
            self.assertIn("--fetch", text, "%s 没有 --fetch" % name)
            self.assertIn("import vendor_refs", text, "%s 没有走共享的取回实现" % name)
            self.assertIn("vendor_refs.", text)
        self.assertIn("def fetch_nanoem", read(os.path.join(TOOLS, "vendor_refs.py")))
        self.assertIn("def fetch_bullet", read(os.path.join(TOOLS, "vendor_refs.py")))
        self.assertIn("def fetch_tag_clone", read(os.path.join(TOOLS, "vendor_refs.py")))


class VendorScriptsHaveFailingPathsTest(unittest.TestCase):
    """★ 四条会失败的路 ★（不依赖网络；"改掉 pin 必须红"这条纪律的可执行版本）"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)

    def test_a_tarball_whose_sha256_is_not_the_pin_is_rejected(self):
        """反证 ①：随便一个 tarball ⇒ 脚本必须红，并打印「拿到 X / pin Y」。"""
        fake = os.path.join(TMP, "not-bullet-2.76.tgz")
        write(fake, "definitely not the official bullet tarball\n")
        vendor = os.path.join(TMP, "fake-vendor")
        os.makedirs(os.path.join(vendor, "src"), exist_ok=True)
        proc = run_script(BULLET, fake, vendor)
        out = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0, "sha256 不符却绿了：\n" + out)
        self.assertIn("tarball sha256 不是", out)
        self.assertIn("VERDICT : 有", out)
        self.assertIn("[FAIL]", out)

    def test_a_mutated_pin_makes_the_nanoem_script_red(self):
        """反证 ②：把 `NANOEM_SHA` 改掉一个字符（临时副本）⇒ 它必须红，不许静默绿。

        这是"钉死的 pin 是**承重**的"的直接证据：改一个字符，`git archive` 就取不到那份字节。
        """
        ref = require_or_skip(self, "nanoem")
        tree = os.path.join(TMP, "mutated-nanoem")
        shutil.rmtree(tree, ignore_errors=True)
        os.makedirs(tree)
        # 脚本 import 的兄弟模块（vendor_refs -> dsh_root）副本旁边也得有（否则死因是 ImportError，不是 pin）。
        copy_shared_modules(tree)
        text = read(os.path.join(TOOLS, NANOEM))
        mutated = re.sub(r'NANOEM_SHA = "([0-9a-f]{40})"',
                         lambda m: 'NANOEM_SHA = "%s"' % ("0" * 39 + ("1" if m.group(1)[-1] != "1" else "2")),
                         text, count=1)
        self.assertNotEqual(mutated, text, "没改到 NANOEM_SHA？那这条反证不成立")
        script = os.path.join(tree, NANOEM)
        write(script, mutated)
        vendor = os.path.join(ROOT, "third_party", "nanoem")
        proc = subprocess.run([PY, script, ref, vendor], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=900, cwd=ROOT)
        out = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0, "pin 改掉了却还是绿的（那 pin 就是摆设）：\n" + out)
        self.assertIn("[FAIL]", out)
        self.assertIn("git archive 失败", out)

    def test_a_mutated_pin_rejects_the_real_bullet_tarball(self):
        """反证 ②'：真 tarball + 改坏的 `TGZ_SHA256` ⇒ 红（实测 6193578 B 也过不了）。"""
        ref = require_or_skip(self, "bullet")
        tree = os.path.join(TMP, "mutated-bullet")
        shutil.rmtree(tree, ignore_errors=True)
        os.makedirs(tree)
        copy_shared_modules(tree)
        text = read(os.path.join(TOOLS, BULLET))
        mutated = re.sub(r'TGZ_SHA256 = "([0-9a-f]{64})"',
                         lambda m: 'TGZ_SHA256 = "%s"' % ("f" * 63 + ("0" if m.group(1)[-1] != "0" else "1")),
                         text, count=1)
        self.assertNotEqual(mutated, text, "没改到 TGZ_SHA256？那这条反证不成立")
        script = os.path.join(tree, BULLET)
        write(script, mutated)
        vendor = os.path.join(ROOT, "third_party", "bullet-2.76")
        proc = subprocess.run([PY, script, ref, vendor], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=900, cwd=ROOT)
        out = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0, "pin 改掉了却还是绿的：\n" + out)
        self.assertIn("tarball sha256 不是", out)
        # 真值也要打出来：改坏的那个 pin 与实际值都在消息里
        self.assertIn("f" * 63, out)
        self.assertIn("99276578f52b59a9f3873ac1f654668d81029443644796daaeecbae1618385a3", out)

    def test_one_changed_byte_in_the_vendored_tree_is_detected(self):
        """反证 ③：把 vendored 树里的一个字节改掉 ⇒ `DIFFER` + rc≠0（逐字节比对不是空转）。"""
        ref = require_or_skip(self, "nanoem")
        tree = os.path.join(TMP, "byte-flip")
        shutil.rmtree(tree, ignore_errors=True)
        shutil.copytree(os.path.join(ROOT, "third_party", "nanoem"), tree)
        target = os.path.join(tree, "vendor", "nanoem", "nanoem.h")
        with open(target, "rb") as handle:
            data = bytearray(handle.read())
        data[len(data) // 2] ^= 0x20          # 翻一个字节：只改一个字符的大小写
        with open(target, "wb") as handle:
            handle.write(bytes(data))
        proc = run_script(NANOEM, ref, tree)
        out = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0, "改了一个字节却还是绿的：\n" + out)
        self.assertIn("DIFFER  vendor/nanoem/nanoem.h", out)
        self.assertIn("VERDICT : 有 1 处不一致", out)


class VendorLocatorSkipContractTest(unittest.TestCase):
    """★ 跳过 vs 红 ★（票 01 的契约；skip 理由必须能被人照着补回来）"""

    def test_no_reference_anywhere_skips_with_every_candidate_and_the_fetch_command(self):
        with tempfile.TemporaryDirectory() as lonely:
            with env(vendor_refs.VENDOR_DIR_ENV, None):
                for ref in ("nanoem", "bullet", "alembic", "imath"):
                    with self.assertRaises(vendor_refs.VendorRefUnavailable) as caught:
                        vendor_refs.require(ref, anchor=lonely)
                    text = str(caught.exception)
                    self.assertIn("找过的候选", text)
                    for _label, path in vendor_refs.vendor_candidates(lonely):
                        self.assertIn(path, text, "skip 理由里少了候选路径：%s" % path)
                    self.assertIn("fetch_vendor_refs.bat", text, "skip 理由里必须有取回命令")

    def test_an_explicit_vendor_dir_that_does_not_exist_is_red(self):
        bogus = os.path.join(TMP, "no-such-vendor-root")
        shutil.rmtree(bogus, ignore_errors=True)
        with env(vendor_refs.VENDOR_DIR_ENV, bogus):
            with self.assertRaises(vendor_refs.VendorRefBroken) as caught:
                vendor_refs.require("nanoem")
            text = str(caught.exception)
        self.assertIn(vendor_refs.VENDOR_DIR_ENV, text)
        self.assertIn("找过的候选", text)

    def test_an_explicit_vendor_dir_without_this_reference_is_red(self):
        """显式指了一个**存在**的根、但里面没有这一份参考源 ⇒ 红（不许当成"没有参考源"）。"""
        empty = os.path.join(TMP, "empty-vendor-root")
        os.makedirs(empty, exist_ok=True)
        with env(vendor_refs.VENDOR_DIR_ENV, empty):
            with self.assertRaises(vendor_refs.VendorRefBroken) as caught:
                vendor_refs.require("nanoem")
            text = str(caught.exception)
        self.assertIn("没有这一份参考源", text)
        self.assertIn("fetch_vendor_refs.bat", text)

    def test_pointing_at_the_real_vendor_root_is_green(self):
        resolved = vendor_refs.vendor_site()
        if not resolved.found:
            # 票 01 / AGENTS.md ②：skip 理由必须带**取回命令**。这条「整体没找到」的路原先漏了它 ——
            # test_no_reference_anywhere_skips_* 只盖了 require() 那条路，盖不到 vendor_site()。
            self.skipTest("vendor 参考源整体不在本机（要的四份：nanoem / bullet / alembic / imath）。"
                          "取回命令：%s；saba-harness 单独取：%s。%s"
                          % (vendor_refs.FETCH_COMMAND, vendor_refs.FETCH_COMMANDS["saba-harness"],
                             resolved.describe()))
        with env(vendor_refs.VENDOR_DIR_ENV, resolved.root):
            for ref in ("nanoem", "bullet", "alembic", "imath"):
                if vendor_refs.require(ref):     # 显式指了根就必须齐（有缺就是 Broken ⇒ 红）
                    pass
            self.assertTrue(vendor_refs.require("nanoem"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
