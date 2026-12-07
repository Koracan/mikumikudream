#!/usr/bin/env python3
# SELF-TEST-MODULE: the tree's recorded bytes -- one rule decides the line endings of every recorded path
import importlib.util
import json
import os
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
GUARD = os.path.join(TOOLS, "audit", "check_recorded_bytes_eol.py")

from tools.common import hashing  # noqa: E402


def load_guard():
    spec = importlib.util.spec_from_file_location("recorded_bytes_guard_under_test", GUARD)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


TREE = {
    "licenses/.gitattributes": "* text eol=lf\n",
    "licenses/Qt-GPL-3.0.txt": "GPL\n",
    "licenses/README.md": "LGPL\n",
    "profiles/.gitattributes": "stable.json text eol=lf\n",
    "profiles/stable.json": "{}\n",
    "scripts/.gitattributes": "* text eol=lf\nmmd_oracle_collect.py text eol=crlf\n",
    "scripts/mmd_oracle_collect.py": "collect()\n",
    "tools/.gitattributes": "* text eol=lf\nvendor/saba_harness/saba_dump.cpp text eol=crlf\n"
                          "vendor/saba_harness/saba_physics_stub.cpp text eol=crlf\n"
                          "vendor/saba_harness/CMakeLists.txt text eol=crlf\n"
                          "vendor/saba_harness/compare_bone_dumps.py text eol=crlf\n"
                          "vendor/saba_harness/selftest.py text eol=crlf\n"
                          "vendor/saba_harness/fidelity.py text eol=crlf\n",
    "tools/vendor/saba_harness/saba_dump.cpp": "int main() {}\n",
    "tools/vendor/saba_harness/saba_physics_stub.cpp": "int main() {}\n",
    "tools/vendor/saba_harness/CMakeLists.txt": "project(x)\n",
    "tools/vendor/saba_harness/compare_bone_dumps.py": "print()\n",
    "tools/vendor/saba_harness/selftest.py": "print()\n",
    "tools/vendor/saba_harness/fidelity.py": "print()\n",
    "assets/fixtures/.gitattributes": "*.pmx binary\nmanifest.json text eol=lf\n",
    "assets/fixtures/manifest.json": "{}\n",
    "assets/fixtures/sample.pmx": "\x00binary",
    "third_party/x/.gitattributes": "* -text\n",
    "third_party/x/LICENSE.txt": "license\n",
    "src/.gitattributes": "* text eol=lf\n",
    "src/sample.cpp": "int main() {}\n",
    "tests/.gitattributes": "* text eol=lf\n",
    "tests/sample.py": "print()\n",
    "scripts/other.py": "# not the collector\n",
    "tools/other.py": "# not a recipe\n",
}


class RecordedBytesEolTest(unittest.TestCase):
    def setUp(self):
        self.guard = load_guard()
        self._saved_recorded = list(self.guard.RECORDED)
        self._tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self._tmp.name, "tree")
        os.makedirs(self.root)
        for rel, text in TREE.items():
            path = os.path.join(self.root, rel.replace("/", os.sep))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as handle:
                handle.write(text.encode("utf-8"))
        subprocess.run(["git", "-C", self.root, "init", "-q"], check=True)
        subprocess.run(["git", "-C", self.root, "-c", "core.autocrlf=false", "add", "-A"], check=True)
        tracked = self.guard.tracked_files(self.root)
        self.guard.RECORDED = [entry for entry in self._saved_recorded
                               if any(self.guard.matches(entry["pattern"], path) for path in tracked)]

    def tearDown(self):
        self.guard.RECORDED = self._saved_recorded
        self._tmp.cleanup()

    def _write(self, rel, text):
        path = os.path.join(self.root, rel.replace("/", os.sep))
        with open(path, "wb") as handle:
            handle.write(text.encode("utf-8"))
        subprocess.run(["git", "-C", self.root, "-c", "core.autocrlf=false", "add", "-A"], check=True)

    def _entry(self, pattern):
        return next(entry for entry in self.guard.RECORDED if entry["pattern"] == pattern)

    def test_i_the_real_tree_is_green_and_the_table_is_not_empty(self):
        bad, table = self.guard.problems(ROOT)
        self.assertEqual([], bad, "the real tree must be green:\n" + "\n".join(bad))
        for needle in ("scripts/mmd_oracle_collect.py", "profiles/stable.json",
                       "tools/vendor/saba_harness/saba_dump.cpp", "licenses/Qt-GPL-3.0.txt",
                       "licenses/README.md"):
            self.assertIn(needle, table, "the hit table is missing a pinned target: %s" % needle)

    def test_ii_dropping_the_rule_reds_and_names_the_paths(self):
        self._write("licenses/.gitattributes", "# 规则被抽掉了\n")
        bad, _table = self.guard.problems(self.root)
        self.assertTrue(bad, "the rule was pulled out and it did not go red")
        joined = "\n".join(bad)
        self.assertIn("licenses/Qt-GPL-3.0.txt", joined, "when red it must name the concrete path:\n" + joined)
        self.assertIn("licenses/README.md", joined, joined)

    def test_iii_a_stale_entry_reds(self):
        self.guard.RECORDED = list(self.guard.RECORDED) + [
            dict(pattern="assets/nowhere/**", expect="lf", why="an injected stale entry")]
        bad, _table = self.guard.problems(self.root)
        joined = "\n".join(bad)
        self.assertIn("[STALE]", joined, "a stale entry must go red:\n" + joined)
        self.assertIn("assets/nowhere/**", joined, joined)

if __name__ == "__main__":
    unittest.main(verbosity=2)
