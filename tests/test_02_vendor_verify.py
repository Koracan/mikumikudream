#!/usr/bin/env python3
"""削过（票 05）：原来这里钉的是12 条英文句子断言（例如「VERDICT : byte for byte identical」）；措辞不是产品面（PHILOSOPHY「判据只判事实」、test-disciplines §7/§8），删了的那一半，退出码与答案里的格子留下；产品若把这句话变成答案里的 code 格或标记，理由那一半可以重新立。

票 15：删了 4 条。三个参考源的「验证器绿」收成一条（bullet，它把测得的摘要印在 pin 旁边）；「改 pin 让真 tarball 红」与「改 pin 让 nanoem 红」是同一件坏事；「显式 vendor 根缺这一份」与「显式 vendor 根不存在」是同一个「显式给了就必须红」。重新立的条件：某个参考源有一条只有旧的一条能判的取回路径。

第二轮（误咬表）：又删了 3 条（tools 脚本里的 --fetch/import、VERDICT 行、DIFFER 行）。重新立的条件：验证器多出一格退出码之外的事实。

票 14（文本 / i18n）：删了 [OK] reference source 那一句与两处 candidates searched；退出码、pin 与测得的 sha256、每条候选路径、取回命令都留下。重新立的条件：验证器多出一格退出码之外的事实。"""
# SELF-TEST-MODULE: tools/vendor_refs.py -- the reference sources on this machine and the checks that pin them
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

import vendor_refs  # noqa: E402

import tmp_root

PY = sys.executable
TMP = tmp_root.tmp_dir("vendor-verify")
NANOEM = "verify_nanoem_vendor.py"
BULLET = "verify_bullet_vendor.py"
ALEMBIC = "verify_alembic_vendor.py"
SABA = "verify_saba_harness.py"


def run_script(name, *args):
    return subprocess.run([PY, os.path.join(TOOLS, name), *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", cwd=ROOT)


def read(path):
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        return handle.read()


def write(path, text, newline="\n"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline=newline) as handle:
        handle.write(text)


@contextlib.contextmanager
def env(name, value):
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


def require_or_skip(_test, ref):
    try:
        return vendor_refs.require(ref)
    except vendor_refs.VendorRefUnavailable as exc:
        raise unittest.SkipTest(str(exc))


def copy_shared_modules(tree):
    for name in ("vendor_refs.py", "hashing.py", "dsh_root.py"):
        shutil.copyfile(os.path.join(TOOLS, name), os.path.join(tree, name))


BULLET_VENDOR = os.path.join(ROOT, "third_party", "bullet-2.76")
BULLET_PATCHES = os.path.join(ROOT, "third_party", "bullet-2.76-patches")
BULLET_DIFF = "0001-clang-cl-unary-minus.diff"


def a_fake_repo_with_bullet():
    """一份只装了 bullet 那棵树与它的补丁表的假仓库：补丁文件是这里唯一被改的东西。"""
    tree = os.path.join(TMP, "fake-bullet-repo")
    shutil.rmtree(tree, ignore_errors=True)
    os.makedirs(os.path.join(tree, "tools"))
    os.makedirs(os.path.join(tree, "third_party"))
    for name in (BULLET, "vendor_refs.py", "hashing.py", "dsh_root.py"):
        shutil.copyfile(os.path.join(TOOLS, name), os.path.join(tree, "tools", name))
    shutil.copytree(BULLET_VENDOR, os.path.join(tree, "third_party", "bullet-2.76"))
    shutil.copytree(BULLET_PATCHES, os.path.join(tree, "third_party", "bullet-2.76-patches"))
    return tree


def run_fake_bullet_verify(tree, tarball):
    proc = subprocess.run([PY, os.path.join(tree, "tools", BULLET), tarball,
                           os.path.join(tree, "third_party", "bullet-2.76")],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=tree)
    return proc.returncode, proc.stdout + proc.stderr


class VendorScriptsAreInvokedTest(unittest.TestCase):
    def test_bullet_verify_is_green_and_prints_the_measured_sha256(self):
        require_or_skip(self, "bullet")
        proc = run_script(BULLET)
        out = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, out)
        found = re.search(r"sha256  : ([0-9a-f]{64}) \(pin ([0-9a-f]{64})\)", out)
        self.assertTrue(found, "the measured sha256 has to be printed next to the pin:\n" + out)
        self.assertEqual(found.group(1), found.group(2), "the measured value and the pin must be equal character by character")
        self.assertEqual(len(found.group(1)), 64, "a sha256 is 64 hexadecimal characters")

class VendorScriptsHaveFailingPathsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)

    def a_tree_and_its_tarball(self):
        tarball = require_or_skip(self, "bullet")
        return a_fake_repo_with_bullet(), tarball

    def test_a_patch_file_that_was_corrupted_is_red_and_names_it(self):
        """补丁文件与仓库里的代码是同一件事：改坏它，校验必须红并点名那一份。"""
        tree, tarball = self.a_tree_and_its_tarball()
        diff = os.path.join(tree, "third_party", "bullet-2.76-patches", BULLET_DIFF)
        with open(diff, "r", encoding="utf-8") as handle:
            text = handle.read()
        with open(diff, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text.replace("m_appliedImpulse))", "m_appliedImpulse_half))", 1))
        code, out = run_fake_bullet_verify(tree, tarball)
        self.assertNotEqual(code, 0, "a diff that no longer produces the vendored bytes still passed:\n" + out)
        self.assertIn(BULLET_DIFF, out, out)

    def test_a_patch_file_that_is_gone_is_red_and_names_it(self):
        """表里登记了、盘上没有：那是"这条推导没人能重放"，不是"没有补丁"。"""
        tree, tarball = self.a_tree_and_its_tarball()
        os.remove(os.path.join(tree, "third_party", "bullet-2.76-patches", BULLET_DIFF))
        code, out = run_fake_bullet_verify(tree, tarball)
        self.assertNotEqual(code, 0, "a missing diff file still passed:\n" + out)
        self.assertIn("MISSING patch " + BULLET_DIFF, out, out)

    def test_the_good_tree_is_green_so_the_two_arms_above_are_not_vacuous(self):
        tree, tarball = self.a_tree_and_its_tarball()
        code, out = run_fake_bullet_verify(tree, tarball)
        self.assertEqual(code, 0, out)

class VendorLocatorSkipContractTest(unittest.TestCase):
    def test_no_reference_anywhere_skips_with_every_candidate_and_the_fetch_command(self):
        with tempfile.TemporaryDirectory() as lonely:
            with env(vendor_refs.VENDOR_DIR_ENV, None):
                for ref in ("nanoem", "bullet", "alembic", "imath"):
                    with self.assertRaises(vendor_refs.VendorRefUnavailable) as caught:
                        vendor_refs.require(ref, anchor=lonely)
                    text = str(caught.exception)
                    for _label, path in vendor_refs.vendor_candidates(lonely):
                        self.assertIn(path, text, "the skip reason is missing a candidate path: %s" % path)
                    self.assertIn("mise run fetch_vendor_refs", text, "the skip reason must carry the fetch-back command")

    def test_an_explicit_vendor_dir_that_does_not_exist_is_red(self):
        bogus = os.path.join(TMP, "no-such-vendor-root")
        shutil.rmtree(bogus, ignore_errors=True)
        with env(vendor_refs.VENDOR_DIR_ENV, bogus):
            with self.assertRaises(vendor_refs.VendorRefBroken) as caught:
                vendor_refs.require("nanoem")
            text = str(caught.exception)
        self.assertIn(vendor_refs.VENDOR_DIR_ENV, text)

    def test_pointing_at_the_real_vendor_root_is_green(self):
        resolved = vendor_refs.vendor_site()
        if not resolved.found:
            self.skipTest("none of the vendor reference sources are on this machine (the four it needs: "
                          "nanoem / bullet / alembic / imath). Fetch-back command: %s; saba-harness is fetched "
                          "separately: %s. %s"
                          % (vendor_refs.FETCH_COMMAND, vendor_refs.FETCH_COMMANDS["saba-harness"],
                             resolved.describe()))
        with env(vendor_refs.VENDOR_DIR_ENV, resolved.root):
            for ref in ("nanoem", "bullet", "alembic", "imath"):
                if vendor_refs.require(ref):
                    pass
            self.assertTrue(vendor_refs.require("nanoem"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
