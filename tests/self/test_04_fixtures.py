#!/usr/bin/env python3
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


def run_generate(out_dir, spec_dir=None):
    params = {"output_dir": out_dir}
    if spec_dir is not None:
        params["spec_dir"] = spec_dir
    proc = operator_script_support.run(MMDM, "_generate_fixtures", params)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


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
        print("[INFO] specs only: %d .spec file(s) -> %d sample file(s) written, no manifest, no README, no malformed"
              % (len(spec_ids(SPECS)), len(written)))

if __name__ == "__main__":
    unittest.main(verbosity=2)
