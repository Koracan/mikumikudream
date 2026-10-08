#!/usr/bin/env python3
import hashlib
import os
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
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
WORK = tmp_root.tmp_dir("t32-motion-edit")

# VMD 的字节布局（同 src/io/vmd_file.cpp：签名 30 + 模型名 20 + 骨段计数 4 + 111/条）
SIGNATURE = b"Vocaloid Motion Data 0002" + b"\x00" * 5
HEADER = 30 + 20
BONE_STRIDE = 111
# 64 字节插值块的规范布局（VMD 格式；同 src/io/vmd_file.cpp 的 canonical_bone_interpolation_block）
DEFAULT_CURVES = ((20, 20, 107, 107), (20, 20, 107, 107), (20, 20, 107, 107), (20, 20, 107, 107))
MORPH_STRIDE = 23
CAMERA_STRIDE = 61
LIGHT_STRIDE = 28
SELF_SHADOW_STRIDE = 9
IK_STRIDE = 9
IK_ENABLE_STRIDE = 21

CONTENT_MODEL = os.path.join(FIXTURES, "content-rich.pmx")
CONTENT_MOTION = os.path.join(FIXTURES, "content-rich.vmd")
AUTHORED = os.path.join(ROOT, "assets", "mmd-authored")
CAM_AUTHORED_REL = ("cam-authored.vmd",)
CAM_AUTHORED_2_REL = ("cam-authored-2.vmd",)


def mmd_authored(*relparts):
    path = os.path.join(AUTHORED, *relparts)
    if not os.path.isfile(path):
        raise AssertionError(
            "the real MMD product in the library is not there: %s -- it ships with the repo"
            " (assets/mmd-authored/, landed by ticket 48, read by consumers from ticket 52 on,"
            " no longer from .dsh/ground/collect2/). Missing it means this tree is incomplete"
            " => **red** (not a skip)."
            % path)
    return path


def ensure_work():
    os.makedirs(WORK, exist_ok=True)
    return WORK


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def run_mmdm(*args):
    argv = [MMDM] + [str(a) for a in args]
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return proc


def output_text(proc):
    return proc.stdout + proc.stderr


def fixed_name_bytes(text, size):
    raw = text.encode("cp932")
    assert len(raw) <= size, text
    return raw + b"\x00" * (size - len(raw))


def bone_records(blob):
    count = struct.unpack_from("<i", blob, HEADER)[0]
    start = HEADER + 4
    records = []
    for index in range(count):
        offset = start + index * BONE_STRIDE
        raw = blob[offset:offset + BONE_STRIDE]
        records.append((raw[:15].split(b"\x00", 1)[0], struct.unpack_from("<I", raw, 15)[0], raw, offset))
    return records, start + count * BONE_STRIDE


def curve_fields(block):
    curves = []
    for channel in range(4):
        values = block[channel * 16:(channel + 1) * 16]
        curves.append((values[0], values[4], values[8], values[12]))
    return curves


def canonical_block(curves):
    (xx1, xy1, xx2, xy2), (yx1, yy1, yx2, yy2), (zx1, zy1, zx2, zy2), (rx1, ry1, rx2, ry2) = curves
    rows = [
        [xx1, yx1, 0, 0, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2],
        [yx1, zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0],
        [zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0],
        [rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0, 0],
    ]
    out = bytearray()
    for row in rows:
        out += bytes(row)
    return bytes(out)


def with_bone_count(blob, count):
    return blob[:HEADER] + struct.pack("<i", count) + blob[HEADER + 4:]


def record_bytes(name, frame, position, rotation, block):
    return (fixed_name_bytes(name, 15) + struct.pack("<I", frame) + struct.pack("<3f", *position)
            + struct.pack("<4f", *rotation) + block)


def first_bone_of(blob):
    records, _ = bone_records(blob)
    return records[0][0].decode("cp932", "replace")


def assert_no_product(test, path):
    test.assertFalse(os.path.exists(path), "the refused run left a product behind: %s" % path)


class FixtureRecordScriptTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = os.path.join(FIXTURES, "single-leg-ik.pmx")
        cls.source = os.path.join(FIXTURES, "single-leg-ik.vmd")
        cls.blob = read_bytes(cls.source)
        cls.records, cls.bone_end = bone_records(cls.blob)
        cls.bone = cls.records[0][0].decode("cp932", "replace")

    def test_the_python_record_script_layout_matches_the_frozen_golden_block(self):
        default = canonical_block([(20, 20, 107, 107)] * 4)
        golden = bytes([
            20, 20, 0, 0, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107,
            20, 20, 20, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107, 0,
            20, 20, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107, 0, 0,
            20, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107, 0, 0, 0,
        ])
        self.assertEqual(default, golden, "the canonical block layout of this file does not agree with the golden bytes of ticket 25")

    def test_the_fixture_block_carries_a_non_default_Y_curve(self):
        raw = self.records[0][2][47:111]
        curves = curve_fields(raw)
        self.assertEqual(raw, canonical_block(curves), "the blocks of this sample are not the canonical encoding of the curves")
        self.assertNotEqual(curves[1], (20, 20, 107, 107), "the Y channel is the default curve => use a sample whose curves can be measured")

    def test_insert_splices_one_record_after_its_frame_neighbour(self):
        work = ensure_work()
        out = os.path.join(work, "fixture-insert.vmd")
        if os.path.exists(out):
            os.remove(out)
        rotation = (0.0, 0.0, 0.25881905, 0.96592583)
        proc = run_mmdm("motion_set_key", "--model", self.model, "--motion", self.source,
                        "--bone", self.bone, "--frame", "15", "--translation", "1,2,3",
                        "--rotation", ",".join(repr(v) for v in rotation), "--output", out)
        self.assertEqual(proc.returncode, 0, output_text(proc))
        got = read_bytes(out)
        right = self.records[1]
        new_record = record_bytes(self.bone, 15, (1.0, 2.0, 3.0), rotation,
                                  canonical_block(curve_fields(right[2][47:111])))
        splice = self.records[0][3] + BONE_STRIDE
        expected = with_bone_count(self.blob[:splice] + new_record + self.blob[splice:], len(self.records) + 1)
        self.assertEqual(len(got), len(self.blob) + BONE_STRIDE, "the product must grow by exactly one 111-byte record")
        self.assertEqual(got, expected, "the inserted record did not land between the frame-number neighbours on the same track, or the bytes are wrong")
        self.assertEqual(got[self.bone_end + BONE_STRIDE:], self.blob[self.bone_end:], "a section other than the bone section was changed")

    def test_replace_changes_only_the_named_bytes_and_keeps_the_raw_block(self):
        work = ensure_work()
        out = os.path.join(work, "fixture-replace.vmd")
        if os.path.exists(out):
            os.remove(out)
        rotation = (0.0, 0.0, -0.5, 0.8660254)
        proc = run_mmdm("motion_set_key", "--model", self.model, "--motion", self.source,
                        "--bone", self.bone, "--frame", "30",
                        "--rotation", ",".join(repr(v) for v in rotation), "--output", out)
        self.assertEqual(proc.returncode, 0, output_text(proc))
        got = read_bytes(out)
        offset = self.records[1][3]
        expected = (self.blob[:offset + 31] + struct.pack("<4f", *rotation)
                    + self.blob[offset + 47:])
        self.assertEqual(got, expected, "the substitution may only touch the named 16 bytes (the name field and the 64-byte interpolation block have to stay as they are)")
        self.assertEqual(got[offset + 47:offset + 111], self.blob[offset + 47:offset + 111])

    def test_a_key_inserted_into_a_track_with_no_keys_uses_the_default_curve(self):
        work = ensure_work()
        out = os.path.join(work, "fixture-insert-default.vmd")
        if os.path.exists(out):
            os.remove(out)
        self.assertEqual([r for r in self.records if r[0].decode("cp932", "replace") == "左つま先"], [],
                         "the 左つま先 of this sample has keys after all => it is not the no-neighbour case")
        proc = run_mmdm("motion_set_key", "--model", self.model, "--motion", self.source,
                        "--bone", "左つま先", "--frame", "15", "--rotation", "0,0,0,1", "--output", out)
        self.assertEqual(proc.returncode, 0, output_text(proc))
        got = read_bytes(out)
        bones_end = HEADER + 4 + BONE_STRIDE * len(self.records)
        expected_record = record_bytes("左つま先", 15, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0),
                                       canonical_block(DEFAULT_CURVES))
        expected = with_bone_count(self.blob[:bones_end] + expected_record + self.blob[bones_end:],
                                   len(self.records) + 1)
        self.assertEqual(got, expected,
                         "the new key without a neighbour did not take the default curve (左つま先@15 lands at the end of the bone section)")

    def test_a_key_inserted_after_the_last_key_takes_the_left_neighbour(self):
        work = ensure_work()
        hand = os.path.join(work, "left-neighbour.vmd")
        bones_end = HEADER + 4 + BONE_STRIDE * len(self.records)
        extra = record_bytes("左つま先", 40, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0),
                             canonical_block(DEFAULT_CURVES))
        hand_blob = with_bone_count(self.blob[:bones_end] + extra + self.blob[bones_end:], len(self.records) + 1)
        with open(hand, "wb") as handle:
            handle.write(hand_blob)
        last = self.records[1]
        self.assertEqual(last[1], 30, "the last key of 左足ＩＫ is not at frame 30 => the premise of this sample has changed")
        left_block = last[2][47:111]
        self.assertNotEqual(curve_fields(left_block), DEFAULT_CURVES,
                            "the curve at frame 30 is the default curve => this criterion cannot catch take-the-left-neighbour")
        translation = struct.unpack_from("<3f", last[2], 19)
        out = os.path.join(work, "left-neighbour-out.vmd")
        if os.path.exists(out):
            os.remove(out)
        proc = run_mmdm("motion_set_key", "--model", self.model, "--motion", hand,
                        "--bone", self.bone, "--frame", "35",
                        "--translation", ",".join(repr(v) for v in translation),
                        "--rotation", "0,0,0,1", "--output", out)
        self.assertEqual(proc.returncode, 0, output_text(proc))
        got = read_bytes(out)
        expected_record = record_bytes(self.bone, 35, translation, (0.0, 0.0, 0.0, 1.0),
                                       canonical_block(curve_fields(left_block)))
        expected = with_bone_count(hand_blob[:bones_end] + expected_record + hand_blob[bones_end:],
                                   len(self.records) + 2)
        self.assertEqual(got, expected, "the new key with no right neighbour did not take the curve of the left neighbour (frame 30), or the slot is wrong")

    def test_delete_removes_exactly_that_record(self):
        work = ensure_work()
        out = os.path.join(work, "fixture-delete.vmd")
        if os.path.exists(out):
            os.remove(out)
        proc = run_mmdm("motion_delete_key", "--model", self.model, "--motion", self.source,
                        "--bone", self.bone, "--frame", "30", "--output", out)
        self.assertEqual(proc.returncode, 0, output_text(proc))
        got = read_bytes(out)
        offset = self.records[1][3]
        expected = with_bone_count(self.blob[:offset] + self.blob[offset + BONE_STRIDE:], len(self.records) - 1)
        self.assertEqual(got, expected, "the deletion must remove exactly that one 111-byte record")


class InterleavedPrototypeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = CONTENT_MOTION
        cls.model = CONTENT_MODEL
        cls.blob = read_bytes(cls.source)
        cls.records, cls.bone_end = bone_records(cls.blob)
        cls.bone = "左腕"

    def test_insert_keeps_the_flat_record_order_and_only_adds_one_record(self):
        work = ensure_work()
        out = os.path.join(work, "prototype-insert.vmd")
        if os.path.exists(out):
            os.remove(out)
        rotation = (0.0, 0.0, 0.25881905, 0.96592583)
        proc = run_mmdm("motion_set_key", "--model", self.model, "--motion", self.source,
                        "--bone", self.bone, "--frame", "10", "--translation", "0.25,-0.5,0.125",
                        "--rotation", ",".join(repr(v) for v in rotation), "--output", out)
        self.assertEqual(proc.returncode, 0, output_text(proc))
        got = read_bytes(out)
        same_track = [r for r in self.records if r[0].decode("cp932", "replace") == self.bone]
        previous = max((r for r in same_track if r[1] < 10), key=lambda r: r[1])
        following = min((r for r in same_track if r[1] > 10), key=lambda r: r[1])
        self.assertEqual(previous[1], 0)
        self.assertEqual(following[1], 50)
        new_record = record_bytes(self.bone, 10, (0.25, -0.5, 0.125), rotation,
                                  canonical_block(curve_fields(following[2][47:111])))
        splice = previous[3] + BONE_STRIDE
        expected = with_bone_count(self.blob[:splice] + new_record + self.blob[splice:], len(self.records) + 1)
        self.assertEqual(len(got), len(self.blob) + BONE_STRIDE, "there must be exactly one more 111-byte record")
        self.assertEqual(got, expected, "the flat record order was rearranged, or the slot/bytes of the new record are wrong")
        self.assertEqual(got[self.bone_end + BONE_STRIDE:], self.blob[self.bone_end:],
                         "a section other than the bone section (morph/camera/IK...) was changed")

    def test_insert_slot_is_after_the_source_record_at_flat_index_4(self):
        work = ensure_work()
        out = os.path.join(work, "prototype-insert-slot.vmd")
        if os.path.exists(out):
            os.remove(out)
        proc = run_mmdm("motion_set_key", "--model", self.model, "--motion", self.source,
                        "--bone", self.bone, "--frame", "10", "--rotation", "0,0,0,1", "--output", out)
        self.assertEqual(proc.returncode, 0, output_text(proc))
        records, _ = bone_records(read_bytes(out))
        inserted = [i for i, r in enumerate(records)
                    if r[0].decode("cp932", "replace") == self.bone and r[1] == 10]
        self.assertEqual(len(inserted), 1, "the number of inserted records is not 1")
        self.assertEqual(inserted[0], 5, "the new record is not after 左腕@0 (index 4)")
        self.assertEqual(records[4][1], 0)
        self.assertEqual(records[6][1], 0, "the records after 5 must not be pushed out of the way")

    def test_the_prototype_really_has_non_canonical_blocks(self):
        non_canonical = [r for r in self.records if r[2][47:111] != canonical_block(curve_fields(r[2][47:111]))]
        self.assertGreaterEqual(len(non_canonical), 100,
                                "content-rich.vmd has fewer than 100 non-canonical interpolation blocks (measured 107) => the target is gone")

    def test_replace_keeps_a_non_canonical_block_of_the_edited_record(self):
        work = ensure_work()
        bone = "センター"
        candidates = []
        for name_bytes, frame, raw, offset in self.records:
            if name_bytes.decode("cp932", "replace") != bone:
                continue
            block = raw[47:111]
            if block != canonical_block(curve_fields(block)):
                candidates.append((frame, raw, offset, block))
        self.assertTrue(candidates, "content-rich.vmd has no editable record with a non-canonical interpolation block in %s" % bone)
        frame, raw, offset, block = candidates[0]
        out = os.path.join(work, "prototype-replace.vmd")
        if os.path.exists(out):
            os.remove(out)
        rotation = (0.0, 0.0, 0.5, 0.86602540)
        proc = run_mmdm("motion_set_key", "--model", self.model, "--motion", self.source,
                        "--bone", bone, "--frame", str(frame),
                        "--rotation", ",".join(repr(v) for v in rotation), "--output", out)
        self.assertEqual(proc.returncode, 0, output_text(proc))
        got = read_bytes(out)
        self.assertEqual(len(got), len(self.blob), "the substitution must not change the file length")
        self.assertEqual(got[offset + 47:offset + 111], block, "the original-bytes interpolation block of that record was rewritten")
        self.assertEqual(got[:offset + 31], self.blob[:offset + 31])
        self.assertEqual(got[offset + 47:], self.blob[offset + 47:])

    def test_insert_then_delete_gives_the_prototype_source_back(self):
        work = ensure_work()
        inserted = os.path.join(work, "prototype-roundtrip-insert.vmd")
        deleted = os.path.join(work, "prototype-roundtrip-delete.vmd")
        for path in (inserted, deleted):
            if os.path.exists(path):
                os.remove(path)
        first = run_mmdm("motion_set_key", "--model", self.model, "--motion", self.source,
                         "--bone", self.bone, "--frame", "10", "--rotation", "0,0,0,1", "--output", inserted)
        self.assertEqual(first.returncode, 0, output_text(first))
        second = run_mmdm("motion_delete_key", "--model", self.model, "--motion", inserted,
                          "--bone", self.bone, "--frame", "10", "--output", deleted)
        self.assertEqual(second.returncode, 0, output_text(second))
        self.assertEqual(read_bytes(deleted), self.blob,
                         "insert then delete must come back byte for byte to the committed sample (13373 bytes)")


class IdempotenceTest(unittest.TestCase):
    def test_second_identical_edit_is_a_noop_with_the_same_bytes(self):
        work = ensure_work()
        model = os.path.join(FIXTURES, "single-leg-ik.pmx")
        source = os.path.join(FIXTURES, "single-leg-ik.vmd")
        bone = first_bone_of(read_bytes(source))
        once = os.path.join(work, "idem-1.vmd")
        twice = os.path.join(work, "idem-2.vmd")
        for path in (once, twice):
            if os.path.exists(path):
                os.remove(path)
        args = ["--model", model, "--bone", bone, "--frame", "30", "--rotation", "0,0,0.70710678,0.70710678"]
        first = run_mmdm("motion_set_key", "--motion", source, "--output", once, *args)
        self.assertEqual(first.returncode, 0, output_text(first))
        second = run_mmdm("motion_set_key", "--motion", once, "--output", twice, *args)
        self.assertEqual(second.returncode, 0, output_text(second))
        self.assertIn("motion_set_key.unchanged", output_text(second), "the second run must name that nothing was changed")
        self.assertEqual(read_bytes(twice), read_bytes(once), "idempotent: the same input twice yields byte for byte identical output")


class RefusalTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = os.path.join(FIXTURES, "single-leg-ik.pmx")
        cls.source = os.path.join(FIXTURES, "single-leg-ik.vmd")
        cls.blob = read_bytes(cls.source)
        cls.bone = first_bone_of(cls.blob)
        cls.max_frame = max(frame for _, frame, _, _ in bone_records(cls.blob)[0])

    def _refuse(self, name, args, expect_rc, needles):
        work = ensure_work()
        out = os.path.join(work, name + ".vmd")
        if os.path.exists(out):
            os.remove(out)
        proc = run_mmdm("motion_set_key" if name.startswith("set") else "motion_delete_key", *args, "--output", out)
        text = output_text(proc)
        self.assertEqual(proc.returncode, expect_rc, "%s: wrong rc (%d):\n%s" % (name, proc.returncode, text))
        for needle in needles:
            self.assertIn(needle, text, "%s: it did not name %r:\n%s" % (name, needle, text))
        assert_no_product(self, out)
        return proc

    def test_unknown_bone_is_named(self):
        self._refuse("set-unknown-bone",
                     ["--model", self.model, "--motion", self.source, "--bone", "Kokoro-no-such-bone",
                      "--frame", "0", "--rotation", "0,0,0,1"],
                     1, ["Kokoro-no-such-bone", "motion_set_key", "is not in model", "bones"])

    def test_frame_out_of_range_is_named(self):
        self._refuse("set-frame-out-of-range",
                     ["--model", self.model, "--motion", self.source, "--bone", self.bone,
                      "--frame", "99999", "--rotation", "0,0,0,1"],
                     1, ["99999", "outside [0,", "max frame"])

    def test_delete_without_a_key_is_named(self):
        self._refuse("delete-missing",
                     ["--model", self.model, "--motion", self.source, "--bone", self.bone,
                      "--frame", "7"],
                     1, ["no key at frame 7", "nothing to delete"])

    def test_no_new_value_is_a_flag_scope_refusal_with_rc_2(self):
        self._refuse("set-no-value",
                     ["--model", self.model, "--motion", self.source, "--bone", self.bone, "--frame", "0"],
                     2, ["--translation", "--rotation", "no new value"])

    def test_missing_required_param_is_rc_2(self):
        work = ensure_work()
        out = os.path.join(work, "set-missing-bone.vmd")
        if os.path.exists(out):
            os.remove(out)
        proc = run_mmdm("motion_set_key", "--model", self.model, "--motion", self.source,
                        "--frame", "0", "--rotation", "0,0,0,1", "--output", out)
        self.assertEqual(proc.returncode, 2, output_text(proc))
        self.assertIn("--bone", output_text(proc))
        assert_no_product(self, out)

    def test_degenerate_rotation_is_named(self):
        self._refuse("set-degenerate-rotation",
                     ["--model", self.model, "--motion", self.source, "--bone", self.bone,
                      "--frame", "0", "--rotation", "0,0,0,0"],
                     1, ["degenerate", "motion_set_key"])

    def test_ambiguous_duplicate_records_are_refused(self):
        work = ensure_work()
        hand = os.path.join(work, "duplicate-frame30.vmd")
        count = struct.unpack_from("<i", self.blob, HEADER)[0]
        body_start = HEADER + 4
        section = self.blob[body_start:body_start + BONE_STRIDE * count]
        duplicate = (self.blob[:HEADER] + struct.pack("<i", count + 1) + section
                     + section[BONE_STRIDE:2 * BONE_STRIDE] + self.blob[body_start + BONE_STRIDE * count:])
        with open(hand, "wb") as handle:
            handle.write(duplicate)
        records, _ = bone_records(duplicate)
        self.assertEqual(sum(1 for r in records if r[1] == 30), 2, "the hand-built sample did not produce two records on the same frame")
        self._refuse("set-ambiguous",
                     ["--model", self.model, "--motion", hand, "--bone", self.bone,
                      "--frame", "30", "--rotation", "0,0,0,1"],
                     1, ["records at frame 30", "AMBIGUOUS", "nothing was written"])

    def test_a_source_the_internal_representation_cannot_carry_is_refused(self):
        source = mmd_authored(*CAM_AUTHORED_REL)
        model = CONTENT_MODEL
        work = ensure_work()
        out = os.path.join(work, "set-unreproducible.vmd")
        if os.path.exists(out):
            os.remove(out)
        proc = run_mmdm("motion_set_key", "--model", model, "--motion", source, "--bone", "左腕",
                        "--frame", "0", "--rotation", "0,0,0,1", "--output", out)
        text = output_text(proc)
        self.assertEqual(proc.returncode, 1, text)
        self.assertIn("motion_edit.source_not_reproducible", text, text)
        self.assertIn("first difference is at byte 367", text, text)
        assert_no_product(self, out)


class EvaluationVisibilityTest(unittest.TestCase):
    def test_the_edited_bone_pose_changes_and_its_ancestor_does_not(self):
        work = ensure_work()
        model = os.path.join(FIXTURES, "single-leg-ik.pmx")
        source = os.path.join(FIXTURES, "single-leg-ik.vmd")
        bone = first_bone_of(read_bytes(source))
        edited = os.path.join(work, "eval-visibility.vmd")
        if os.path.exists(edited):
            os.remove(edited)
        proc = run_mmdm("motion_set_key", "--model", model, "--motion", source, "--bone", bone,
                        "--frame", "30", "--rotation", "0,0,0,1", "--output", edited)
        self.assertEqual(proc.returncode, 0, output_text(proc))
        self.assertIn("pose_changed=true", output_text(proc),
                      "the operator's own evaluation witness did not report the pose changing (frame 30 / %s)" % bone)
        before = os.path.join(work, "dump-before.jsonl")
        after = os.path.join(work, "dump-after.jsonl")
        for path, motion in ((before, source), (after, edited)):
            dump = run_mmdm("dump_bones", "--model", model, "--motion", motion, "--start", "30", "--end", "30",
                            "--output", path)
            self.assertEqual(dump.returncode, 0, output_text(dump))
        lines_before = read_bytes(before).decode("utf-8").strip().splitlines()
        lines_after = read_bytes(after).decode("utf-8").strip().splitlines()
        self.assertEqual(len(lines_before), len(lines_after), "the bone count changed")
        changed = [i for i, (a, b) in enumerate(zip(lines_before, lines_after)) if a != b]
        self.assertTrue(changed, "not a single bone pose on that frame changed after the edit")
        for index in changed:
            self.assertIn('"bone":"%s"' % bone, lines_after[index],
                          "more than the edited bone changed: %s" % lines_after[index])


class CarrierTableTest(unittest.TestCase):
    def _row(self, name, model, motion, expect_rc, needles):
        work = ensure_work()
        out = os.path.join(work, "carrier-" + name + ".vmd")
        if os.path.exists(out):
            os.remove(out)
        records, _ = bone_records(read_bytes(motion))
        bone = records[0][0].decode("cp932", "replace") if records else "左腕"
        proc = run_mmdm("motion_set_key", "--model", model, "--motion", motion, "--bone", bone,
                        "--frame", "0", "--rotation", "0,0,0,1", "--output", out)
        text = output_text(proc)
        self.assertEqual(proc.returncode, expect_rc, "%s: wrong rc:\n%s" % (name, text))
        for needle in needles:
            self.assertIn(needle, text, "%s: it does not contain %r:\n%s" % (name, needle, text))
        if expect_rc == 0:
            self.assertTrue(os.path.exists(out), "%s: it accepted the request but wrote no product" % name)
        else:
            assert_no_product(self, out)

    def test_the_twelve_fixtures_and_the_library_prototype_are_editable(self):
        fixtures = [
            "append-chain", "append-translate", "chain-hang", "collision-pair", "deform-after-physics",
            "pendulum-free", "pendulum-tilt", "pmx21-soft-body", "sdef-skin", "single-body-drop",
            "single-joint-pendulum", "single-leg-ik",
        ]
        for stem in fixtures:
            with self.subTest(fixture=stem):
                self._row(stem, os.path.join(FIXTURES, stem + ".pmx"), os.path.join(FIXTURES, stem + ".vmd"),
                          0, ["motion_edit.carrier", "identical=true"])
        with self.subTest(real="content-rich"):
            self._row("content-rich", CONTENT_MODEL, CONTENT_MOTION, 0,
                      ["motion_edit.carrier", "identical=true"])

    def test_the_camera_products_with_light_and_self_shadow_are_refused(self):
        for label, rel, offset in (("cam-authored", CAM_AUTHORED_REL, 367),
                                   ("cam-authored-2", CAM_AUTHORED_2_REL, 184)):
            with self.subTest(real=label):
                self._row(label, CONTENT_MODEL, mmd_authored(*rel), 1,
                          ["motion_edit.source_not_reproducible", "first difference is at byte %d" % offset])


if __name__ == "__main__":
    unittest.main()
