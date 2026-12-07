#!/usr/bin/env python3
# SELF-TEST-MODULE: tools/vendor/vendor_refs.py -- the reference sources on this machine and the checks that pin them
import contextlib
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
TOOLS = os.path.join(ROOT, "tools")
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.vendor import vendor_refs  # noqa: E402
from tools.vendor import verify_nanoem_vendor  # noqa: E402

import tmp_root

PY = sys.executable
TMP = tmp_root.tmp_dir("vendor-verify")
NANOEM = "verify_nanoem_vendor.py"
BULLET = "verify_bullet_vendor.py"
VULKAN = "verify_vulkan_headers_vendor.py"
SABA = "verify_saba_harness.py"


def run_script(name, *args):
    return subprocess.run([PY, os.path.join(TOOLS, "vendor", name), *args], capture_output=True, text=True,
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


BULLET_VENDOR = os.path.join(ROOT, "third_party", "bullet-2.76")
BULLET_PATCHES = os.path.join(ROOT, "third_party", "bullet-2.76-patches")
BULLET_DIFF = "0001-clang-cl-unary-minus.diff"


COPIED = ((BULLET, "vendor"), ("vendor_refs.py", "vendor"), ("hashing.py", "common"), ("local_root.py", "common"))


def a_fake_repo_with_bullet():
    tree = os.path.join(TMP, "fake-bullet-repo")
    shutil.rmtree(tree, ignore_errors=True)
    os.makedirs(os.path.join(tree, "third_party"))
    for folder in ("", "common", "vendor"):
        tools_dir = os.path.join(tree, "tools", folder)
        os.makedirs(tools_dir, exist_ok=True)
        write(os.path.join(tools_dir, "__init__.py"), "")
    for name, folder in COPIED:
        shutil.copyfile(os.path.join(TOOLS, folder, name), os.path.join(tree, "tools", folder, name))
    shutil.copytree(BULLET_VENDOR, os.path.join(tree, "third_party", "bullet-2.76"))
    shutil.copytree(BULLET_PATCHES, os.path.join(tree, "third_party", "bullet-2.76-patches"))
    return tree


def run_fake_bullet_verify(tree, tarball):
    proc = subprocess.run([PY, os.path.join(tree, "tools", "vendor", BULLET), tarball,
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

class TheVendoredHeadersAreProvenTest(unittest.TestCase):
    def test_the_vulkan_header_verify_is_green_and_prints_the_measured_sha256(self):
        require_or_skip(self, "vulkan-headers")
        proc = run_script(VULKAN)
        out = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, out)
        found = re.search(r"sha256  : ([0-9a-f]{64}) \(pin ([0-9a-f]{64})\)", out)
        self.assertTrue(found, "the measured sha256 has to be printed next to the pin:\n" + out)
        self.assertEqual(found.group(1), found.group(2))

    def test_one_changed_header_byte_and_one_extra_file_are_both_red(self):
        tarball = require_or_skip(self, "vulkan-headers")
        tree = os.path.join(TMP, "fake-vulkan-headers")
        shutil.rmtree(tree, ignore_errors=True)
        shutil.copytree(os.path.join(ROOT, "third_party", "vulkan-headers"), tree)
        with open(os.path.join(tree, "include", "vulkan", "vulkan.h"), "ab") as handle:
            handle.write(b"X")
        proc = subprocess.run([PY, os.path.join(TOOLS, "vendor", VULKAN), tarball, tree],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertNotEqual(proc.returncode, 0, proc.stdout)
        self.assertIn("DIFFERENT BYTES: include/vulkan/vulkan.h", proc.stdout)

        shutil.rmtree(tree, ignore_errors=True)
        shutil.copytree(os.path.join(ROOT, "third_party", "vulkan-headers"), tree)
        shutil.copyfile(os.path.join(tree, "include", "vulkan", "vulkan.h"),
                        os.path.join(tree, "include", "vulkan", "extra.h"))
        proc = subprocess.run([PY, os.path.join(TOOLS, "vendor", VULKAN), tarball, tree],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertNotEqual(proc.returncode, 0, proc.stdout)
        self.assertIn("NOT IN THE TARBALL", proc.stdout)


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
        tree, tarball = self.a_tree_and_its_tarball()
        os.remove(os.path.join(tree, "third_party", "bullet-2.76-patches", BULLET_DIFF))
        code, out = run_fake_bullet_verify(tree, tarball)
        self.assertNotEqual(code, 0, "a missing diff file still passed:\n" + out)
        self.assertIn("MISSING patch " + BULLET_DIFF, out, out)

    def test_the_good_tree_is_green_so_the_two_arms_above_are_not_vacuous(self):
        tree, tarball = self.a_tree_and_its_tarball()
        code, out = run_fake_bullet_verify(tree, tarball)
        self.assertEqual(code, 0, out)

class ThePinnedBytesIgnoreTheHostLineEndingConfigTest(unittest.TestCase):
    """宿主的 core.autocrlf 改的是检出，不是 pin 处 commit 的 blob。"""

    def a_clone_checked_out_with_crlf(self):
        base = os.path.join(TMP, "nanoem-crlf")
        shutil.rmtree(base, ignore_errors=True)
        repo = os.path.join(base, "clone")
        os.makedirs(os.path.join(repo, "nanoem"))

        def git(*args):
            return subprocess.run(["git", "-C", repo] + list(args), check=True, capture_output=True, text=True)

        git("init", "-q")
        git("config", "core.autocrlf", "true")
        git("config", "user.email", "a@b")
        git("config", "user.name", "a")
        write(os.path.join(repo, "nanoem", "x.c"), "int a;\nint b;\n")
        write(os.path.join(repo, "LICENSE.MIT"), "Copyright\n\nPermission is granted.\n")
        write(os.path.join(repo, "LICENSE.md"), "MIT\n")
        git("add", "-A")
        git("commit", "-q", "-m", "pin")
        commit = git("rev-parse", "HEAD").stdout.strip()
        os.remove(os.path.join(repo, "LICENSE.MIT"))
        git("checkout", "--", "LICENSE.MIT")
        with open(os.path.join(repo, "LICENSE.MIT"), "rb") as handle:
            self.assertIn(b"\r\n", handle.read(), "the premise: the config rewrote the checkout")
        vendor = os.path.join(base, "vendor")
        for upstream, local in (("nanoem/x.c", "vendor/nanoem/x.c"),
                                ("LICENSE.MIT", "LICENSE.MIT"),
                                ("LICENSE.md", "LICENSE.md")):
            target = os.path.join(vendor, *local.split("/"))
            os.makedirs(os.path.dirname(target), exist_ok=True)
            blob = subprocess.run(["git", "-C", repo, "cat-file", "blob", "HEAD:" + upstream],
                                  check=True, capture_output=True).stdout
            with open(target, "wb") as handle:
                handle.write(blob)
        return repo, vendor, commit

    def test_a_clone_whose_checkout_got_crlf_verifies_green(self):
        repo, vendor, commit = self.a_clone_checked_out_with_crlf()
        saved = verify_nanoem_vendor.NANOEM_SHA
        verify_nanoem_vendor.NANOEM_SHA = commit
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                rc = verify_nanoem_vendor.main(["verify_nanoem_vendor.py", repo, vendor])
        finally:
            verify_nanoem_vendor.NANOEM_SHA = saved
        self.assertEqual(rc, 0, out.getvalue())

class VendorLocatorSkipContractTest(unittest.TestCase):
    def test_no_reference_anywhere_skips_with_every_candidate_and_the_fetch_command(self):
        with tempfile.TemporaryDirectory() as lonely:
            with env(vendor_refs.VENDOR_DIR_ENV, None):
                for ref in ("nanoem", "bullet"):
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
            self.skipTest("none of the vendor reference sources are on this machine (the two it needs: "
                          "nanoem / bullet). Fetch-back command: %s; saba-harness is fetched "
                          "separately: %s. %s"
                          % (vendor_refs.FETCH_COMMAND, vendor_refs.FETCH_COMMANDS["saba-harness"],
                             resolved.describe()))
        with env(vendor_refs.VENDOR_DIR_ENV, resolved.root):
            for ref in ("nanoem", "bullet"):
                if vendor_refs.require(ref):
                    pass
            self.assertTrue(vendor_refs.require("nanoem"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
