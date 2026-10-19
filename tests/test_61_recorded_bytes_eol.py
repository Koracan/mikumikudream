#!/usr/bin/env python3
import importlib.util
import json
import os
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
GUARD = os.path.join(TOOLS, "check_recorded_bytes_eol.py")

import hashing  # noqa: E402


def load_guard():
    spec = importlib.util.spec_from_file_location("recorded_bytes_guard_under_test", GUARD)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


TREE = {
    "assets/oracle/.gitattributes": "* text eol=lf\n",
    "assets/oracle/sample/oracle.jsonl": "{}\n",
    "assets/oracle/sample/provenance.json": "{}\n",
    "licenses/.gitattributes": "* text eol=lf\n",
    "licenses/Qt-GPL-3.0.txt": "GPL\n",
    "profiles/.gitattributes": "stable.json text eol=crlf\n",
    "profiles/stable.json": "{}\n",
    "scripts/.gitattributes": "* text eol=lf\nmmd_oracle_collect.py text eol=crlf\n",
    "scripts/mmd_oracle_collect.py": "# collector\n",
    "tools/.gitattributes": "* text eol=lf\nsaba_harness/** text eol=crlf\n",
    "tools/saba_harness/saba_dump.cpp": "int main() {}\n",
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
                       "tools/saba_harness/saba_dump.cpp"):
            self.assertIn(needle, table, "the hit table is missing a pinned target: %s" % needle)
        self.assertTrue(any(path.startswith("assets/oracle/") and path.endswith("oracle.jsonl")
                            for path in table), "the oracle asset is missing from the hit table")

    def test_the_small_tree_is_green_before_injection(self):
        bad, _table = self.guard.problems(self.root)
        self.assertEqual([], bad, "the small tree positive control does not hold:\n" + "\n".join(bad))

    def test_ii_dropping_the_rule_reds_and_names_the_paths(self):
        self._write("assets/oracle/.gitattributes", "# 规则被抽掉了\n")
        bad, _table = self.guard.problems(self.root)
        self.assertTrue(bad, "the rule was pulled out and it did not go red")
        joined = "\n".join(bad)
        self.assertIn("assets/oracle/sample/oracle.jsonl", joined, "when red it must name the concrete path:\n" + joined)
        self.assertIn("assets/oracle/sample/provenance.json", joined, joined)
        self.assertIn("has no fixed line endings", joined, joined)
        self.assertIn("text eol=lf", joined, "when red it must say which rule to add:\n" + joined)

    def test_ii_b_text_without_eol_is_red_too(self):
        self._write("assets/oracle/.gitattributes", "* text\n")
        bad, _table = self.guard.problems(self.root)
        joined = "\n".join(bad)
        self.assertIn("the rule for", joined, "writing only text should go red:\n" + joined)
        self.assertIn("text eol=lf", joined, joined)

    def test_iii_b_the_trees_ticket_23_records_red_when_their_rule_is_dropped(self):
        self._write("src/.gitattributes", "# 规则被抽掉了\n")
        bad, _table = self.guard.problems(self.root)
        joined = "\n".join(bad)
        self.assertIn("src/sample.cpp", joined, "dropping the src/ line-ending rule did not go red, or did not name the file:\n" + joined)
        self.assertIn("has no fixed line endings", joined, joined)

    def test_iii_a_stale_entry_reds(self):
        self.guard.RECORDED = list(self.guard.RECORDED) + [
            dict(pattern="assets/nowhere/**", expect="lf", why="an injected stale entry")]
        bad, _table = self.guard.problems(self.root)
        joined = "\n".join(bad)
        self.assertIn("[STALE]", joined, "a stale entry must go red:\n" + joined)
        self.assertIn("assets/nowhere/**", joined, joined)

    def test_iv_a_changed_expectation_reds(self):
        self._entry("profiles/stable.json")["expect"] = "lf"
        bad, _table = self.guard.problems(self.root)
        joined = "\n".join(bad)
        self.assertIn("profiles/stable.json", joined, joined)
        self.assertIn("disagrees with the registry", joined, joined)

    def test_v_an_empty_list_reds(self):
        self.guard.RECORDED = []
        bad, _table = self.guard.problems(self.root)
        self.assertTrue(bad, "an empty manifest went green")
        self.assertIn("the registry is empty", "\n".join(bad))

    def test_vi_the_recorded_profile_carries_the_new_field_set_with_crlf(self):
        path = os.path.join(ROOT, "profiles", "stable.json")
        with open(path, "rb") as handle:
            raw = handle.read()
        self.assertNotIn(b"\n", raw.replace(b"\r\n", b""),
                         "profiles/stable.json has bare LF mixed in: the checked-out bytes vary with the platform and so does the recorded sha")
        self.assertIn(b"\r\n", raw, "the checked-out bytes of profiles/stable.json are not CRLF")
        document = json.loads(raw.decode("utf-8"))
        self.assertEqual(document["schema"], "mmdm.physics.profile/2",
                         "the recorded bytes are not the bytes of the new field set (the schema is still on the old version)")
        self.assertEqual(document["version"], "2.0.0")
        self.assertEqual(sorted(document.keys()),
                         sorted(["schema", "name", "version", "notes", "frame_rate", "substeps", "gravity",
                                 "solver", "erp", "erp2", "sleeping", "additional_damping", "joints", "preroll"]))
        # 行尾规则一丢，同一个内容在不同 core.autocrlf 下就有不同的 sha：被记账那份必须是纯 CRLF
        self.assertEqual(document["preroll"], {"blend_steps": 20, "hold_steps": 200})
        self.assertNotEqual(hashing.sha256_bytes(raw),
                            hashing.sha256_bytes(raw.replace(b"\r\n", b"\n")),
                            "the line endings changed and the sha did not: this rule has no resolving power for this file")


if __name__ == "__main__":
    unittest.main(verbosity=2)
