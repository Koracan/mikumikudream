#!/usr/bin/env python3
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

PY = sys.executable
TMP = os.path.join(ROOT, "build", "test-tmp", "vendor-verify")
NANOEM = "verify_nanoem_vendor.py"
BULLET = "verify_bullet_vendor.py"
ALEMBIC = "verify_alembic_vendor.py"
SABA = "verify_saba_harness.py"


def run_script(name, *args):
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


class VendorScriptsAreInvokedTest(unittest.TestCase):
    def test_nanoem_verify_is_green_using_its_default_reference(self):
        require_or_skip(self, "nanoem")
        proc = run_script(NANOEM)
        out = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, out)
        self.assertIn("VERDICT : byte for byte identical", out)
        self.assertIn("[OK] reference source", out)
        self.assertIn("files   : archive checked", out)
        self.assertIn("30acffaa29f5d2eb9e997d69418f2e4b97b5894f", out)

    def test_bullet_verify_is_green_and_prints_the_measured_sha256(self):
        require_or_skip(self, "bullet")
        proc = run_script(BULLET)
        out = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, out)
        self.assertIn("VERDICT : byte for byte identical, no patch", out)
        self.assertIn("[OK] reference source", out)
        found = re.search(r"sha256  : ([0-9a-f]{64}) \(pin ([0-9a-f]{64})\)", out)
        self.assertTrue(found, "the measured sha256 has to be printed next to the pin:\n" + out)
        self.assertEqual(found.group(1), found.group(2), "the measured value and the pin must be equal character by character")
        self.assertEqual(len(found.group(1)), 64, "a sha256 is 64 hexadecimal characters")

    def test_alembic_and_imath_verify_are_green(self):
        require_or_skip(self, "alembic")
        require_or_skip(self, "imath")
        proc = run_script(ALEMBIC)
        out = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, out)
        self.assertIn("VERDICT : byte for byte identical, no patch", out)
        self.assertIn("alembic  1.8.12 @ 6f59e4d0c9012c67e242da510b31d96504db8e01", out)
        self.assertIn("imath    v3.2.1 @ fbcfb9833fe78277299080e8700fcf749a468bb0", out)
        self.assertIn("manifest sha256:", out)

    def test_every_script_can_regenerate_its_own_input(self):
        for name, ref in ((NANOEM, "nanoem"), (BULLET, "bullet"), (ALEMBIC, "alembic"),
                          (SABA, "saba-harness")):
            text = read(os.path.join(TOOLS, name))
            self.assertIn("--fetch", text, "%s has no --fetch" % name)
            self.assertIn("import vendor_refs", text, "%s does not go through the shared fetch implementation" % name)
            self.assertIn("vendor_refs.", text)
        self.assertIn("def fetch_nanoem", read(os.path.join(TOOLS, "vendor_refs.py")))
        self.assertIn("def fetch_bullet", read(os.path.join(TOOLS, "vendor_refs.py")))
        self.assertIn("def fetch_tag_clone", read(os.path.join(TOOLS, "vendor_refs.py")))


class VendorScriptsHaveFailingPathsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)

    def test_a_tarball_whose_sha256_is_not_the_pin_is_rejected(self):
        fake = os.path.join(TMP, "not-bullet-2.76.tgz")
        write(fake, "definitely not the official bullet tarball\n")
        vendor = os.path.join(TMP, "fake-vendor")
        os.makedirs(os.path.join(vendor, "src"), exist_ok=True)
        proc = run_script(BULLET, fake, vendor)
        out = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0, "the sha256 does not match yet it went green:\n" + out)
        self.assertIn("tarball sha256 is not", out)
        self.assertRegex(out, r"VERDICT : \d+ mismatches")
        self.assertIn("[FAIL]", out)

    def test_a_mutated_pin_makes_the_nanoem_script_red(self):
        ref = require_or_skip(self, "nanoem")
        tree = os.path.join(TMP, "mutated-nanoem")
        shutil.rmtree(tree, ignore_errors=True)
        os.makedirs(tree)
        copy_shared_modules(tree)
        text = read(os.path.join(TOOLS, NANOEM))
        mutated = re.sub(r'NANOEM_SHA = "([0-9a-f]{40})"',
                         lambda m: 'NANOEM_SHA = "%s"' % ("0" * 39 + ("1" if m.group(1)[-1] != "1" else "2")),
                         text, count=1)
        self.assertNotEqual(mutated, text, "NANOEM_SHA was not changed? then this counter-evidence does not hold")
        script = os.path.join(tree, NANOEM)
        write(script, mutated)
        vendor = os.path.join(ROOT, "third_party", "nanoem")
        proc = subprocess.run([PY, script, ref, vendor], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=900, cwd=ROOT)
        out = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0, "the pin was changed yet it is still green (then the pin is decoration):\n" + out)
        self.assertIn("[FAIL]", out)
        self.assertIn("git archive failed", out)

    def test_a_mutated_pin_rejects_the_real_bullet_tarball(self):
        ref = require_or_skip(self, "bullet")
        tree = os.path.join(TMP, "mutated-bullet")
        shutil.rmtree(tree, ignore_errors=True)
        os.makedirs(tree)
        copy_shared_modules(tree)
        text = read(os.path.join(TOOLS, BULLET))
        mutated = re.sub(r'TGZ_SHA256 = "([0-9a-f]{64})"',
                         lambda m: 'TGZ_SHA256 = "%s"' % ("f" * 63 + ("0" if m.group(1)[-1] != "0" else "1")),
                         text, count=1)
        self.assertNotEqual(mutated, text, "TGZ_SHA256 was not changed? then this counter-evidence does not hold")
        script = os.path.join(tree, BULLET)
        write(script, mutated)
        vendor = os.path.join(ROOT, "third_party", "bullet-2.76")
        proc = subprocess.run([PY, script, ref, vendor], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=900, cwd=ROOT)
        out = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0, "the pin was changed yet it is still green:\n" + out)
        self.assertIn("tarball sha256 is not", out)
        self.assertIn("f" * 63, out)
        self.assertIn("99276578f52b59a9f3873ac1f654668d81029443644796daaeecbae1618385a3", out)

    def test_one_changed_byte_in_the_vendored_tree_is_detected(self):
        ref = require_or_skip(self, "nanoem")
        tree = os.path.join(TMP, "byte-flip")
        shutil.rmtree(tree, ignore_errors=True)
        shutil.copytree(os.path.join(ROOT, "third_party", "nanoem"), tree)
        target = os.path.join(tree, "vendor", "nanoem", "nanoem.h")
        with open(target, "rb") as handle:
            data = bytearray(handle.read())
        data[len(data) // 2] ^= 0x20
        with open(target, "wb") as handle:
            handle.write(bytes(data))
        proc = run_script(NANOEM, ref, tree)
        out = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0, "one byte was changed yet it is still green:\n" + out)
        self.assertIn("DIFFER  vendor/nanoem/nanoem.h", out)
        self.assertIn("VERDICT : 1 mismatches", out)


class VendorLocatorSkipContractTest(unittest.TestCase):
    def test_no_reference_anywhere_skips_with_every_candidate_and_the_fetch_command(self):
        with tempfile.TemporaryDirectory() as lonely:
            with env(vendor_refs.VENDOR_DIR_ENV, None):
                for ref in ("nanoem", "bullet", "alembic", "imath"):
                    with self.assertRaises(vendor_refs.VendorRefUnavailable) as caught:
                        vendor_refs.require(ref, anchor=lonely)
                    text = str(caught.exception)
                    self.assertIn("candidates searched", text)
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
        self.assertIn("candidates searched", text)

    def test_an_explicit_vendor_dir_without_this_reference_is_red(self):
        empty = os.path.join(TMP, "empty-vendor-root")
        os.makedirs(empty, exist_ok=True)
        with env(vendor_refs.VENDOR_DIR_ENV, empty):
            with self.assertRaises(vendor_refs.VendorRefBroken) as caught:
                vendor_refs.require("nanoem")
            text = str(caught.exception)
        self.assertIn("does not hold that reference source", text)
        self.assertIn("mise run fetch_vendor_refs", text)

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
