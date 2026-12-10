#!/usr/bin/env python3
# SELF-TEST-MODULE: assets/fixtures -- the committed samples and the bytes the spec writer produces
import json
import os
import shutil
import subprocess
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)

TOOLS = os.path.join(ROOT, "tools")
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import operator_script_support  # noqa: E402
import product_exe              # noqa: E402
import tmp_root

MMDM = product_exe.cli()
WORK = tmp_root.tmp_dir("t02-fixtures")
COMMITTED = os.path.join(ROOT, "assets", "fixtures")

SPECS = os.path.join(ROOT, "assets", "specs")

MMD_LOADS_PMX = (
    "single-body-drop.pmx",
    "single-joint-pendulum.pmx",
    "chain-hang.pmx",
    "single-leg-ik.pmx",
    "append-chain.pmx",
    "collision-pair.pmx",
    "collision-pair.b.pmx",
    "pmx21-soft-body.pmx",
    "content-rich.pmx",
    "chain-pinned.pmx",
    "structure-groups.pmx",
)


def run_generate(out_dir, spec_dir=None):
    params = {"output-dir": out_dir}
    if spec_dir is not None:
        params["spec-dir"] = spec_dir
    proc = operator_script_support.run(MMDM, "_generate_fixtures", params)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def answer_data(log):
    """答案的 data：脚本把它当成一行 JSON 写到 stdout，拒绝与诊断都走 stderr。"""
    for line in log.splitlines():
        if line.startswith("{"):
            return json.loads(line)
    return {}


def scratch(name):
    path = os.path.join(WORK, name)
    shutil.rmtree(path, ignore_errors=True)
    return path


def spec_ids(spec_dir):
    ids = []
    for name in sorted(os.listdir(spec_dir)):
        if not name.endswith(".spec"):
            continue
        with open(os.path.join(spec_dir, name), encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("fixture "):
                    ids.append(line.split()[1])
                    break
            else:
                raise AssertionError("%s carries no 'fixture <id>' line" % name)
    return ids



def tree(root):
    found = []
    for base, _dirs, files in os.walk(root):
        for name in files:
            found.append(os.path.relpath(os.path.join(base, name), root).replace(os.sep, "/"))
    return sorted(found)


def sample_files(root):
    return sorted(rel for rel in tree(root) if rel.endswith(".pmx") or rel.endswith(".vmd"))


STRICT_PARSER = os.path.join(ROOT, "tools", "pmx", "pmx_strict_parser.py")
WIDTH_SLOTS = (
    "vertex_index_size",
    "texture_index_size",
    "material_index_size",
    "bone_index_size",
    "morph_index_size",
    "rigidbody_index_size",
)


def load_strict_parser():
    import importlib.util

    spec = importlib.util.spec_from_file_location("mmdm_strict_pmx", STRICT_PARSER)
    module = importlib.util.module_from_spec(spec)
    sys.modules["mmdm_strict_pmx"] = module
    spec.loader.exec_module(module)
    return module


class TestStrictPmxSelfConsistency(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.strict = load_strict_parser()
        cls.pmx = sorted(rel for rel in sample_files(COMMITTED) if rel.endswith(".pmx"))
        if not cls.pmx:
            raise AssertionError("assets/fixtures holds not one pmx")

    def parse_committed(self, rel):
        path = os.path.join(COMMITTED, rel)
        with open(path, "rb") as handle:
            data = handle.read()
        return data, self.strict.parse(data, rel)

    def test_every_committed_fixture_parses_strictly_to_eof(self):
        self.assertTrue(os.path.isfile(STRICT_PARSER), "the strict parser tools/pmx/pmx_strict_parser.py is missing")
        for rel in self.pmx:
            data, parsed = self.parse_committed(rel)
            self.assertEqual([], parsed.errors, "the strict parse of %s failed: %s" % (rel, parsed.errors[:2]))
            self.assertEqual(len(data), parsed.end,
                             "%s did not read exactly to the end of the file (read %d of %d)" % (rel, parsed.end, len(data)))
            self.assertTrue(parsed.ok, rel)
        print("[INFO] strict parse: %d committed pmx read to the last byte" % len(self.pmx))

    def test_declared_width_is_the_width_every_field_is_written_with(self):
        for rel in self.pmx:
            data, parsed = self.parse_committed(rel)
            for slot in WIDTH_SLOTS:
                used = self.strict.width_dependent_fields(data, slot, rel)
                if not used:
                    continue
                declared = parsed.widths[slot]
                for other in (1, 2, 4):
                    if other == declared:
                        continue
                    broken = bytearray(data)
                    broken[11 + WIDTH_SLOTS.index(slot)] = other
                    probe = self.strict.parse(bytes(broken), rel)
                    self.assertFalse(
                        probe.ok,
                        "%s declares the %s slot as %d (it is actually written as %d, in %d places), yet it still reads through — "
                        "the strict parser does not really check the width of this slot"
                        % (rel, slot, other, declared, len(used)))

    def test_every_fixture_has_a_morph_and_an_expression_frame(self):
        for rel in MMD_LOADS_PMX:
            _data, parsed = self.parse_committed(rel)
            n_morphs = parsed.counts.get("morphs", 0)
            self.assertGreaterEqual(
                n_morphs, 1,
                "%s has no morph at all — a real MMD would hang after the model information dialog and exit (measured on ticket 02c)" % rel)

            frames = parsed.extra.get("frames", [])
            expression = [f for f in frames if f["name"] == "表情"]
            self.assertEqual(
                1, len(expression),
                "%s must hold exactly one \u8868\u60c5 display slot (every real model has one), actual frames=%s" % (rel, frames))
            self.assertEqual(
                n_morphs, expression[0]["count"],
                "the \u8868\u60c5 slot element count of %s is %d != the morph count %d (they are equal in every real model)"
                % (rel, expression[0]["count"], n_morphs))


class TheOperatorWritesOnlyWhatTheSpecsNameTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.out = scratch("specs-only")
        cls.rc, cls.log = run_generate(cls.out, SPECS)

    def test_the_run_writes_exactly_the_samples_the_specs_name(self):
        wanted = set()
        for ident in spec_ids(SPECS):
            wanted.add(ident + ".pmx")
            wanted.add(ident + ".vmd")
        self.assertTrue(wanted, "assets/specs holds not one .spec file: this reading would judge nothing")
        self.assertEqual(0, self.rc, "the spec dir did not generate:\n%s" % self.log)
        written = set(tree(self.out))
        self.assertEqual(sorted(wanted - written), [],
                         "the run did not write the samples the specs name:\n%s" % self.log[-2000:])
        self.assertEqual(sorted(written - wanted), [],
                         "the run wrote files no spec names (a second way to make samples is back): "
                         + ", ".join(sorted(written - wanted)))
        self.assertNotIn("manifest.json", written,
                         "the run wrote a registry of its own: no file copies the bytes it registers")
        for name in ("README.md", "README.template.md"):
            self.assertNotIn(name, written,
                             "the run wrote " + name + ": it was another copy of the registry and this tree keeps none")
        print("[INFO] specs only: %d .spec file(s) -> %d sample file(s) written, no manifest, no README, no malformed"
              % (len(spec_ids(SPECS)), len(written)))


class TheDefaultSpecDirTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.default = os.path.join(os.path.dirname(os.path.abspath(MMDM)), "assets", "specs")
        cls.out = scratch("default-dir")
        cls.rc, cls.log = run_generate(cls.out)

    def test_the_run_never_invents_a_spec_dir_of_its_own(self):
        named = str(answer_data(self.log).get("spec_dir") or "") or self.log
        self.assertIn(self.default.replace(os.sep, "/"), named.replace(os.sep, "/").replace("\\\\", "/"),
                      "the answer does not name <exe dir>/assets/specs (%s):\n%s" % (self.default, self.log))

    def test_a_missing_default_spec_dir_is_named_and_leaves_nothing_behind(self):
        written = tree(self.out)
        if os.path.isdir(self.default):
            self.assertEqual(0, self.rc, "the default spec dir %s exists, yet the run came back red:\n%s"
                             % (self.default, self.log))
            self.assertEqual(str(answer_data(self.log).get("spec_dir") or "").replace(os.sep, "/"),
                             self.default.replace(os.sep, "/"),
                             "the run read another directory than the one beside the executable:\n%s" % self.log)
            self.assertTrue(written, "the run wrote not one file into " + self.out)
            print("[INFO] default spec dir present: %s -> rc=%d, %d file(s) written"
                  % (self.default, self.rc, len(written)))
            return
        self.assertEqual(1, self.rc,
                         "the default spec dir is absent and the run did not answer ok=false (rc=1):\n%s" % self.log)
        self.assertIn(self.default.replace(os.sep, "/"), self.log.replace(os.sep, "/").replace("\\\\", "/"),
                      "the refusal does not name the directory it looked in:\n%s" % self.log)
        self.assertEqual([], written,
                         "a run that could not find its spec dir still wrote files: " + ", ".join(written))
        print("[INFO] default spec dir absent: %s -> rc=%d, nothing written, the reading names it"
              % (self.default, self.rc))


if __name__ == "__main__":
    unittest.main(verbosity=2)
