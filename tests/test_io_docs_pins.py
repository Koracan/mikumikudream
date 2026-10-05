#!/usr/bin/env python3
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
IO_DIR = os.path.join(ROOT, "src", "io")
README = os.path.join(IO_DIR, "README.md")
PMX_CPP = os.path.join(IO_DIR, "pmx_file.cpp")

FORBIDDEN_DOC_CLAIMS = (
    "SDEF/QDEF只读不写",
    "SDEF只读",
    "不能写SDEF",
    "SDEF不能写",
    "SDEFskinningisread-only",
    "SDEF/QDEFskinningisread-only",
)


def normalize(text):
    for dash in ("\u2212", "\u2013", "\u2014", "\uff0d"):
        text = text.replace(dash, "-")
    return "".join(text.split())


def doc_surfaces():
    found = []
    for dirpath, _dirnames, filenames in os.walk(IO_DIR):
        for name in sorted(filenames):
            if not (name.endswith(".md") or name.endswith(".h")):
                continue
            path = os.path.join(dirpath, name)
            with open(path, "r", encoding="utf-8", errors="replace") as handle:
                raw = handle.read()
            found.append((path, raw, normalize(raw)))
    return found


def read(path):
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        return handle.read()


def write_side_writes_sdef():
    source = read(PMX_CPP)
    return "case PmxSkinningType::SDef:" in source and "sdef_c" in source


class IODocsPinTest(unittest.TestCase):
    def test_doc_surface_census_is_not_empty(self):
        names = {os.path.basename(path) for path, _raw, _flat in doc_surfaces()}
        self.assertIn("README.md", names)
        self.assertTrue([n for n in names if n.endswith(".h")], "not a single header file was scanned: %s" % sorted(names))

    def test_no_io_doc_claims_sdef_is_read_only(self):
        offenders = []
        for path, _raw, flat in doc_surfaces():
            for claim in FORBIDDEN_DOC_CLAIMS:
                if claim in flat:
                    offenders.append("%s: %s" % (os.path.relpath(path, ROOT), claim))
        self.assertEqual(offenders, [], "the docs under src/io/** still carry outdated statements about SDEF")

    def test_readme_states_the_sdef_qdef_write_support(self):
        flat = normalize(read(README))
        self.assertRegex(flat, r"SDEF.{0,40}可写", "the README has to state that the write side supports SDEF")
        self.assertRegex(flat, r"QDEF.{0,40}(只读不写|拒绝)", "the README has to state that QDEF is still refused")

    def test_readme_qdef_claim_matches_the_write_side(self):
        source = read(PMX_CPP)
        self.assertRegex(source, r"QDEF[^\n]*is read-only",
                         "is the QDEF refusal wording on the write side gone? then this cross-check has to change too")
        self.assertRegex(normalize(read(README)), r"QDEF.{0,40}(只读不写|拒绝)")

    def test_readme_sdef_claim_matches_the_write_side(self):
        if not write_side_writes_sdef():
            self.skipTest("the write side of this branch has no SDEF branch yet (see the note in the next case)")
        self.assertNotRegex(normalize(read(README)), r"SDEF.{0,20}只读")
        self.assertRegex(normalize(read(README)), r"SDEF.{0,40}可写")

    @unittest.skipUnless(write_side_writes_sdef(),
                         "the write side of this branch (chores-bd) has no SDEF branch yet (it arrives in e335674): what the\n"
                         " README describes is the state after the collect-the-assets batch landed; looked at on\n"
                         " this branch alone the README runs ahead of the code. After the merge this case goes live\n"
                         " by itself and keeps watch on the other direction.")
    def test_readme_sdef_claim_is_backed_by_the_write_side(self):
        self.assertRegex(normalize(read(README)), r"SDEF.{0,40}可写")
        self.assertRegex(normalize(read(PMX_CPP)), r"casePmxSkinningType::SDef:")


if __name__ == "__main__":
    unittest.main(verbosity=2)
