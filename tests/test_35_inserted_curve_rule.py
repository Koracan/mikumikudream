#!/usr/bin/env python3
import os
import re
import struct
import subprocess
import sys
import unittest

import tmp_root

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
EVAL_SRC = os.path.join(ROOT, "src", "eval")
WORK = tmp_root.tmp_dir("t35-curve-rule")

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "content-rich.pmx")
SOURCE = os.path.join(FIXTURES, "content-rich.vmd")

RULE_HOME = "vmd_draft.h"
RULE_IMPL = "vmd_draft.cpp"
CALL_SITES = ("collapse_operator.cpp", "motion_edit.cpp")
CENSUS_FILES = (RULE_HOME, RULE_IMPL) + CALL_SITES

DEFAULT_CURVES = ((20, 20, 107, 107), (20, 20, 107, 107), (20, 20, 107, 107), (20, 20, 107, 107))
DEFAULT_LITERAL = re.compile(r"20\s*,\s*20\s*,\s*107\s*,\s*107")


def read_text(path):
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def run_mmdm(*args):
    return subprocess.run([MMDM] + [str(a) for a in args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def ensure_work():
    os.makedirs(WORK, exist_ok=True)
    return WORK


def bone_records(blob):
    count = struct.unpack_from("<i", blob, 50)[0]
    out = []
    for index in range(count):
        offset = 54 + index * 111
        rec = blob[offset:offset + 111]
        out.append((rec[:15].split(b"\x00", 1)[0].decode("cp932", "replace"),
                    struct.unpack_from("<I", rec, 15)[0], rec, offset))
    return out


def record_curves(rec):
    blk = rec[47:111]
    return tuple(tuple(blk[c * 16:c * 16 + 16][k] for k in (0, 4, 8, 12)) for c in range(4))


def canonical_curve_block(curves):
    (xx1, xy1, xx2, xy2), (yx1, yy1, yx2, yy2), (zx1, zy1, zx2, zy2), (rx1, ry1, rx2, ry2) = curves
    rows = [[xx1, yx1, 0, 0, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2],
            [yx1, zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0],
            [zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0],
            [rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0, 0]]
    return bytes(v for row in rows for v in row)


class OneImplementationCensusTest(unittest.TestCase):
    def test_both_call_sites_call_the_one_function(self):
        for name in CALL_SITES:
            text = read_text(os.path.join(EVAL_SRC, name))
            hits = text.count("inserted_key_curves(")
            self.assertEqual(hits, 1,
                             "%s calls inserted_key_curves() %d times (it should be exactly 1): "
                             "the inserted-key-curve rule has exactly one home, src/eval/%s; do not compute it at the call site" % (name, hits, RULE_HOME))
            print("T35 CENSUS: %-22s calls inserted_key_curves() exactly once" % name)

    def test_neither_call_site_reimplements_the_rule(self):
        banned = {
            "collapse_operator.cpp": ["source->curve[channel]", "io::VmdBezier{}"],
            "motion_edit.cpp": ["source->ix", "source->irotation", "key.ix = "],
        }
        for name, patterns in banned.items():
            text = read_text(os.path.join(EVAL_SRC, name))
            for pattern in patterns:
                self.assertNotIn(pattern, text,
                                 "'%s' shows up in %s again (the old inlined implementation) => the rule was copied back: "
                                 "change inserted_key_curves in src/eval/%s instead" % (name, pattern, RULE_HOME))
            print("T35 CENSUS: %-22s has no inlined copy of the rule" % name)

    def test_the_default_curve_literal_lives_in_exactly_one_file(self):
        found = {}
        for name in CENSUS_FILES:
            hits = len(DEFAULT_LITERAL.findall(read_text(os.path.join(EVAL_SRC, name))))
            if hits:
                found[name] = hits
        self.assertTrue(found, "not a single default curve (20,20,107,107) in %s? the rule has lost its home" % (CENSUS_FILES,))
        self.assertEqual(sorted(found), [RULE_HOME],
                         "the default curve literal is scattered over several places: %s => leave exactly one copy in %s (the member "
                         "initialisers of io::VmdBezier/InterpolationCurve are **type** defaults, not this rule, and are out "
                         "of scope for this census)" % (found, RULE_HOME))
        self.assertIn("return kDefaultInsertedKeyCurves;", read_text(os.path.join(EVAL_SRC, RULE_HOME)),
                      "the rule has no branch that goes back to the default curve (was the return of inserted_key_curves changed?)")
        print("T35 CENSUS: default curve literal only in %s (%d hit(s)); the rule still returns it"
              % (RULE_HOME, found[RULE_HOME]))


class BothCallSitesAgreeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = SOURCE
        cls.model = MODEL
        cls.blob = read_bytes(cls.source)
        cls.records = bone_records(cls.blob)
        cls.bone = "左腕"
        cls.frame = 10
        cls.right_frame = 50
        cls.left_frame = 0

    def curves_at(self, name, frame):
        for rec_name, rec_frame, rec, _offset in self.records:
            if rec_name == name and rec_frame == frame:
                return record_curves(rec)
        raise AssertionError("the source file has no %s@%d" % (name, frame))

    def test_the_pins_are_not_vacuous(self):
        right = self.curves_at(self.bone, self.right_frame)
        left = self.curves_at(self.bone, self.left_frame)
        self.assertNotEqual(right, left, "the curves of 左腕@%d and 左腕@%d are identical => the criterion is vacuous" % (self.right_frame, self.left_frame))
        self.assertNotEqual(right, DEFAULT_CURVES, "the curve of 左腕@%d is just the default => the criterion is vacuous" % self.right_frame)
        print("T35 AGREE: 左腕@%d curves=%s (left=%s default=%s)"
              % (self.right_frame, right, left, DEFAULT_CURVES))

    def fold_arm_chain(self):
        work = ensure_work()
        graph = os.path.join(work, "arm.ikgraph")
        output = os.path.join(work, "arm.collapse.vmd")
        converted = run_mmdm("fk_to_ik", "--model", self.model, "--chain", "左腕,左ひじ", "--end", "左手首",
                             "--bindings", graph)
        self.assertEqual(converted.returncode, 0, converted.stdout + converted.stderr)
        marked = run_mmdm("ik_takeover", "--model", self.model, "--bindings", graph,
                          "--motion", self.source, "--frames", "all")
        self.assertEqual(marked.returncode, 0, marked.stdout + marked.stderr)
        proc = run_mmdm("collapse", "--model", self.model, "--motion", self.source, "--bindings", graph,
                        "--output", output)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        return output, proc

    def edit_one_key(self):
        work = ensure_work()
        output = os.path.join(work, "edit.vmd")
        if os.path.exists(output):
            os.remove(output)
        proc = run_mmdm("motion_set_key", "--model", self.model, "--motion", self.source,
                        "--bone", self.bone, "--frame", str(self.frame),
                        "--translation", "0,0,0", "--rotation", "0,0,0.25881905,0.96592583",
                        "--output", output)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        return output, proc

    def test_the_same_key_inserted_by_the_fold_and_by_the_edit_gets_the_same_curves(self):
        folded, fold_proc = self.fold_arm_chain()
        edited, edit_proc = self.edit_one_key()
        expected = canonical_curve_block(self.curves_at(self.bone, self.right_frame))

        fold_rec = [r for r in bone_records(read_bytes(folded)) if r[0] == self.bone and r[1] == self.frame]
        edit_rec = [r for r in bone_records(read_bytes(edited)) if r[0] == self.bone and r[1] == self.frame]
        self.assertEqual(len(fold_rec), 1, "左腕@%d is not a single record in the fold product" % self.frame)
        self.assertEqual(len(edit_rec), 1, "左腕@%d is not a single record in the edit product" % self.frame)
        source_keys = {(n, f) for n, f, _r, _o in self.records}
        self.assertNotIn((self.bone, self.frame), source_keys, "the source file already holds 左腕@%d => this is not a 'newly inserted' key" % self.frame)

        fold_block = fold_rec[0][2][47:111]
        edit_block = edit_rec[0][2][47:111]
        print("T35 AGREE: fold block =%s" % fold_block.hex())
        print("T35 AGREE: edit block =%s" % edit_block.hex())
        print("T35 AGREE: expected   =%s (right neighbour 左腕@%d)" % (expected.hex(), self.right_frame))
        self.assertEqual(fold_block, expected,
                         "the curve inserted by the fold is not the right neighbour's (左腕@%d):\n%s" % (self.right_frame, fold_proc.stdout[-400:]))
        self.assertEqual(edit_block, expected,
                         "the curve inserted by the edit is not the right neighbour's (左腕@%d): %s" % (self.right_frame, edit_proc.stdout[-400:]))
        self.assertEqual(fold_block, edit_block,
                         "the two call sites wrote different curves for the same key => the one-single-implementation gap is back")
        print("T35 AGREE: the two call sites (fold / edit) wrote byte-for-byte identical curves for 左腕@%d " % self.frame)


if __name__ == "__main__":
    unittest.main(verbosity=2)
