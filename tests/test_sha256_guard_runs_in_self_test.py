#!/usr/bin/env python3
# SELF-TEST-MODULE: tests/run_all.py -- the sha256 anti-scatter guard on the tree the runner collects
import os
import re
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import tmp_root  # noqa: E402

GUARD = os.path.join(ROOT, "tools", "check_sha256_implementations.py")
PYTHON = sys.executable

NL = chr(10)

SCAN_DIRS = ("tools", "tests", "scripts")
# 要挡的那句话拼出来写，免得这份判据自己成了守卫眼里的下一处裸实现
BARE = "hashlib." + "sha256("
INJECTED = "tools/a-second-implementation.py"
COPY = tmp_root.tmp_dir("sha256-guard")
SURFACE_FLOOR = 150


SECOND = [
    "# a second implementation that must not be there",
    "import hashlib",
    "",
    "",
    "def digest(blob):",
    "    return " + BARE + "blob).hexdigest()",
]
SECOND_LINE = len(SECOND)


def run_guard(root, *options):
    proc = subprocess.run([PYTHON, GUARD, "--root", root] + list(options), cwd=ROOT,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return proc.returncode, proc.stdout.decode("utf-8", "replace")


def listing():
    rc, out = run_guard(ROOT, "--list")
    if rc != 0:
        raise AssertionError("the guard cannot even list its two tables (rc=%d):%s%s" % (rc, NL, out))
    allowed, exemptions = [], []
    for line in out.splitlines():
        match = re.match(r"\[EXEMPT\] (\S+) \(count=(\d+)\) -- (.+)$", line)
        if match:
            exemptions.append((match.group(1), int(match.group(2))))
        match = re.match(r"\[ALLOW\s*\] (\S+) ", line)
        if match:
            allowed.append(match.group(1))
    return exemptions, allowed


def surface_files():
    found = []
    for directory in SCAN_DIRS:
        for base, dirnames, names in os.walk(os.path.join(ROOT, directory)):
            dirnames[:] = [name for name in dirnames if name != "__pycache__"]
            for name in sorted(names):
                if name.endswith(".py"):
                    found.append(os.path.relpath(os.path.join(base, name), ROOT).replace(os.sep, "/"))
    return sorted(found)


class Sha256GuardOnTheTreeTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.exemptions, cls.allowed = listing()
        cls.files = [path for path, _count in cls.exemptions] + list(cls.allowed)
        shutil.rmtree(COPY, ignore_errors=True)
        for rel in cls.files:
            cls._copy(rel)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(COPY, ignore_errors=True)

    @classmethod
    def _path(cls, rel):
        return os.path.join(COPY, rel.replace("/", os.sep))

    @classmethod
    def _copy(cls, rel):
        dst = cls._path(rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(os.path.join(ROOT, rel.replace("/", os.sep)), dst)
        return dst

    @classmethod
    def _read(cls, rel):
        with open(cls._path(rel), "r", encoding="utf-8", newline="") as handle:
            return handle.read()

    def _write(self, rel, text):
        dst = self._path(rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)

    def _patch(self, rel, text):
        self.addCleanup(self._write, rel, self._read(rel))
        self._write(rel, text)

    def _drop(self, rel):
        try:
            os.remove(self._path(rel))
        except OSError:
            pass

    def _inject(self, rel, text):
        self._write(rel, text)
        self.addCleanup(self._drop, rel)

    def _append(self, rel, line):
        self._patch(rel, self._read(rel).rstrip(NL) + NL + line + NL)

    def _remove(self, rel):
        self.addCleanup(self._copy, rel)
        os.remove(self._path(rel))

    def _victim(self):
        for path, count in self.exemptions:
            if BARE in self._read(path):
                return path, count
        raise AssertionError("not one exemption file holds a bare implementation to decrement: %s"
                             % [path for path, _count in self.exemptions])


    def test_the_guard_runs_on_this_tree_and_reports_what_it_scanned(self):
        surface = surface_files()
        print("[SHA-GUARD] the one implementation on this surface: tools/hashing.py")
        print("[SHA-GUARD] the criterion: %s" % GUARD)
        print("[SHA-GUARD] the surface: %s -> %d .py file(s) under %s"
              % (", ".join(SCAN_DIRS), len(surface), ROOT))
        for path, count in self.exemptions:
            print("[SHA-GUARD] exemption: %s (count=%d)" % (path, count))
        for path in self.allowed:
            print("[SHA-GUARD] no limit on the count: %s" % path)
        rc, out = run_guard(ROOT, "--table")
        for line in out.splitlines():
            if line.startswith("[TABLE]") or line.startswith("[OK]") or line.startswith("[RED]"):
                print("[SHA-GUARD] %s" % line)
        self.assertEqual(0, rc, "the guard is red on this very tree:%s%s" % (NL, out))
        self.assertIn("[OK]", out, out)
        self.assertGreaterEqual(len(surface), SURFACE_FLOOR,
                                "the scan surface shrank to %d .py file(s): this criterion would spin on nothing"
                                % len(surface))
        for directory in SCAN_DIRS:
            self.assertTrue(any(rel.startswith(directory + "/") for rel in surface),
                            "the surface holds nothing under %s/ (the guard scans three trees)" % directory)
        self.assertNotIn("cxx", out, "the guard still reports a C++ surface:%s%s" % (NL, out))
        self.assertTrue(self.exemptions, "the exemption registry came back empty (rule B/C would judge nothing)")
        rows = [line for line in out.splitlines() if line.startswith("[TABLE] ")]
        hits = [line for line in rows if " hit(s) " in line]
        reported = int(re.search(r"holds (\d+) hits", out).group(1))
        self.assertEqual(reported, len(hits),
                         "the count the guard reports disagrees with its own table:%s%s" % (NL, out))
        for path, count in self.exemptions:
            self.assertTrue(any(path in line for line in hits),
                            "%s (count=%d) is registered but missing from the table:%s%s" % (path, count, NL, out))
        for path in self.allowed:
            self.assertTrue(any(path in line for line in hits),
                            "%s is always allowed but missing from the table:%s%s" % (path, NL, out))

    def test_the_clean_copy_is_green_and_holds_exactly_the_registered_files(self):
        rc, out = run_guard(COPY)
        self.assertEqual(0, rc, "a clean copy is not clean (premise violated):%s%s" % (NL, out))
        self.assertIn("%d files hit" % len(self.files), out,
                      "the copy holds exactly the files this criterion installed (%s):%s%s"
                      % (", ".join(self.files), NL, out))


    def test_a_second_bare_implementation_is_red_and_names_file_and_line(self):
        self._inject(INJECTED, NL.join(SECOND) + NL)
        rc, out = run_guard(COPY)
        self.assertNotEqual(0, rc, "a second implementation appeared in the copy and it did not turn red:%s%s"
                            % (NL, out))
        self.assertIn("[A] an unregistered raw implementation: %s:%d:" % (INJECTED, SECOND_LINE), out,
                      "if red, it has to name file:line:%s%s" % (NL, out))


    def test_an_exemption_file_with_one_more_than_registered_is_red(self):
        victim, count = self._victim()
        self._append(victim, "SECOND = " + BARE + "b" + chr(34) + "x" + chr(34) + ").hexdigest()")
        rc, out = run_guard(COPY)
        self.assertNotEqual(0, rc, "one more implementation than registered did not turn red:%s%s" % (NL, out))
        self.assertIn("[B] an exemption entry does not match reality: %s registers count=%d, measured %d"
                      % (victim, count, count + 1), out,
                      "if red, it has to name that entry and both numbers:%s%s" % (NL, out))

    def test_an_exemption_file_with_one_fewer_than_registered_is_red(self):
        victim, count = self._victim()
        original = self._read(victim)
        self.assertIn(BARE, original, "the victim holds nothing to decrement: %s" % victim)
        self._patch(victim, original.replace(BARE, "hashing." + "sha256_bytes(", 1))
        rc, out = run_guard(COPY)
        self.assertNotEqual(0, rc, "one fewer implementation than registered did not turn red:%s%s" % (NL, out))
        self.assertIn("[B] an exemption entry does not match reality: %s registers count=%d, measured %d"
                      % (victim, count, count - 1), out,
                      "if red, it has to name that entry and both numbers:%s%s" % (NL, out))


    def test_removing_the_one_python_implementation_is_red_and_names_it(self):
        self._remove("tools/hashing.py")
        rc, out = run_guard(COPY)
        self.assertNotEqual(0, rc, "the one implementation is gone from the copy and it did not turn red:%s%s"
                            % (NL, out))
        self.assertIn("[C] an always-allowed file is not on the scan surface: tools/hashing.py", out,
                      "if red, it has to name that file:%s%s" % (NL, out))

    def test_an_empty_tree_is_red_because_that_surface_is_gone(self):
        empty = tmp_root.tmp_dir("sha256-guard-empty")
        os.makedirs(empty, exist_ok=True)
        rc, out = run_guard(empty)
        self.assertNotEqual(0, rc, "an empty tree reads as 'one implementation': this criterion would be silent"
                                   " about everything:%s%s" % (NL, out))
        self.assertIn("[D] the python scan surface is **empty**", out, out)

    def test_an_exemption_whose_file_is_gone_is_red(self):
        victim = self.exemptions[-1][0]
        self._remove(victim)
        rc, out = run_guard(COPY)
        self.assertNotEqual(0, rc, "the file an exemption points at is missing and it did not turn red:%s%s"
                            % (NL, out))
        self.assertIn("[C] an exemption entry points at a file that is not on the scan surface: %s" % victim,
                      out, "if red, it has to name that entry:%s%s" % (NL, out))


if __name__ == "__main__":
    unittest.main(verbosity=2)
