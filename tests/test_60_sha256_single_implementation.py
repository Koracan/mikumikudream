#!/usr/bin/env python3
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
GUARD = os.path.join(ROOT, "tools", "check_sha256_implementations.py")
PY = sys.executable

BARE = "hashlib." + "sha256("


def load_guard():
    spec = importlib.util.spec_from_file_location("sha256_guard_under_test", GUARD)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_guard(root):
    proc = subprocess.run([PY, GUARD, "--root", root], cwd=ROOT,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return proc.returncode, proc.stdout.decode("utf-8", "replace")


class Sha256SingleImplementationTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self._tmp.name, "copy")
        guard = load_guard()
        self.exemptions = [dict(entry) for entry in guard.EXEMPTIONS]
        self.allowed = sorted(guard.ALWAYS_ALLOWED)
        os.makedirs(self.root, exist_ok=True)
        for rel in self.allowed + [entry["path"] for entry in self.exemptions]:
            self._copy(rel)

    def tearDown(self):
        self._tmp.cleanup()

    def _copy(self, rel):
        dst = os.path.join(self.root, rel.replace("/", os.sep))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(os.path.join(ROOT, rel.replace("/", os.sep)), dst)
        return dst

    def _path(self, rel):
        return os.path.join(self.root, rel.replace("/", os.sep))

    def _write(self, rel, text):
        dst = self._path(rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "wb") as handle:
            handle.write(text.encode("utf-8"))
        return dst

    def test_the_clean_copy_is_green_and_the_surface_is_not_empty(self):
        rc, out = run_guard(self.root)
        self.assertEqual(0, rc, "the clean copy should be green (premise violated):\n" + out)
        self.assertIn("[OK]", out)
        self.assertIn("%d files hit" % (len(self.allowed) + len(self.exemptions)), out)

    def test_a_new_bare_implementation_in_tools_is_red_and_names_the_line(self):
        self._write("tools/new_helper.py",
                    "import hashlib" + chr(10) + chr(10) +
                    "def fingerprint(blob):" + chr(10) +
                    "    return " + BARE + "blob).hexdigest()" + chr(10))
        rc, out = run_guard(self.root)
        self.assertNotEqual(0, rc, "a new bare implementation appeared but it did not turn red:\n" + out)
        self.assertIn("[A] an unregistered raw implementation: tools/new_helper.py:4:", out,
                      "if red, it must name file:line:\n" + out)

    def test_replacing_the_bare_call_with_the_shared_helper_stays_green(self):
        self._write("tools/new_helper.py",
                    "import hashing" + chr(10) + chr(10) +
                    "def fingerprint(blob):" + chr(10) +
                    "    return hashing.sha256_bytes(blob)" + chr(10))
        rc, out = run_guard(self.root)
        self.assertEqual(0, rc, "it uses the single implementation yet was judged red (false red):\n" + out)
        self.assertNotIn("[A]", out)

    def test_an_exemption_whose_implementation_is_gone_is_red(self):
        victim = self.exemptions[0]["path"]
        with open(self._path(victim), "rb") as handle:
            original = handle.read().decode("utf-8", "replace")
        self._write(victim, original.replace(BARE, "hashing." + "sha256_bytes("))
        rc, out = run_guard(self.root)
        self.assertNotEqual(0, rc, "the exemption's implementation is gone from the file but it did not turn red:\n" + out)
        self.assertIn("[B] an exemption entry does not match reality: %s" % victim, out,
                      "if red, it must name that registry entry:\n" + out)

    def test_an_exemption_pointing_at_a_deleted_file_is_red(self):
        victim = self.exemptions[-1]["path"]
        os.remove(self._path(victim))
        rc, out = run_guard(self.root)
        self.assertNotEqual(0, rc, "the file the exemption points at is missing but it did not turn red:\n" + out)
        self.assertIn("[C] an exemption entry points at a file that is not on the scan surface: %s" % victim, out, out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
