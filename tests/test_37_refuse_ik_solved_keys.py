#!/usr/bin/env python3
import json
import os
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402

import ground_truth as gt  # noqa: E402

import tmp_root

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
WORK = tmp_root.tmp_dir("t37-ik-solved-keys")

MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")
SOURCE = os.path.join(FIXTURES, "single-leg-ik.vmd")
IK_BONE = "左ひざ"
IK_ROOT = "左足"
IK_HANDLE = "左足ＩＫ"
NON_LINK = "左つま先"
CONTENT_MOTION = os.path.join(FIXTURES, "content-rich.vmd")

ON_FRAME = 20
MAX_FRAME = 30
REPLAY_TOL = 1.0e-5

# VMD 的字节布局（同 src/io/vmd_file.cpp：签名 30 + 模型名 20 + 骨段计数 4 + 111/条；IK 段 9 + 21*N）
SIGNATURE = b"Vocaloid Motion Data 0002" + b"\x00" * 5
HEADER = 30 + 20
BONE_STRIDE = 111
IK_HEADER_STRIDE = 9
IK_ENABLE_STRIDE = 21
MORPH_STRIDE = 23
CAMERA_STRIDE = 61
LIGHT_STRIDE = 28
SELF_SHADOW_STRIDE = 9
DEFAULT_CURVES = ((20, 20, 107, 107),) * 4


def ensure_work():
    os.makedirs(WORK, exist_ok=True)
    return WORK


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def sha256(path):
    return hashing.sha256_bytes(read_bytes(path))


def run_mmdm(*args):
    return subprocess.run([MMDM] + [str(a) for a in args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def output_text(proc):
    return proc.stdout + proc.stderr


def assert_no_product(test, path):
    test.assertFalse(os.path.exists(path), "the refused run left products behind: %s" % path)


def canonical_block(curves=DEFAULT_CURVES):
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


class Vmd(object):
    def __init__(self, blob, path="<bytes>"):
        self.path = path
        self.size = len(blob)
        self.blob = blob

        def take(offset, size, what):
            if offset < 0 or offset + size > self.size:
                raise AssertionError(
                    "independent VMD parser reads past the end of %s while reading %s "
                    "(offset %d, size %d, file is %d bytes)" % (self.path, what, offset, size, self.size))
            return offset + size

        offset = take(HEADER, 4, "the bone section count")
        count = struct.unpack_from("<i", blob, HEADER)[0]
        self.bone_records = []
        for index in range(count):
            offset = take(offset, BONE_STRIDE, "bone record %d" % index)
            start = offset - BONE_STRIDE
            raw = blob[start:start + BONE_STRIDE]
            self.bone_records.append((raw[:15].split(b"\x00", 1)[0].decode("cp932", "replace"),
                                      struct.unpack_from("<I", raw, 15)[0], raw, start))
        self.bone_end = offset

        def section(offset, stride, what):
            offset = take(offset, 4, "the %s count" % what)
            length = struct.unpack_from("<i", blob, offset - 4)[0]
            if length < 0:
                raise AssertionError("independent VMD parser: negative %s count %d in %s"
                                     % (what, length, self.path))
            return take(offset, stride * length, "the %s section" % what)

        offset = section(offset, MORPH_STRIDE, "morph")
        offset = section(offset, CAMERA_STRIDE, "camera")
        offset = section(offset, LIGHT_STRIDE, "light")
        offset = section(offset, SELF_SHADOW_STRIDE, "self shadow")

        offset = take(offset, 4, "the ik section count")
        ik_count = struct.unpack_from("<i", blob, offset - 4)[0]
        if ik_count < 0:
            raise AssertionError("independent VMD parser: negative ik count %d in %s" % (ik_count, self.path))
        self.ik_records = []
        self.ik_tracks = {}
        for index in range(ik_count):
            start = offset
            offset = take(offset, IK_HEADER_STRIDE, "ik record %d" % index)
            frame = struct.unpack_from("<I", blob, start)[0]
            visible = blob[start + 4]
            enables = struct.unpack_from("<i", blob, start + 5)[0]
            if enables < 0:
                raise AssertionError("independent VMD parser: negative ik enable count %d in %s"
                                     % (enables, self.path))
            for k in range(enables):
                entry = offset + IK_ENABLE_STRIDE * k
                take(entry, IK_ENABLE_STRIDE, "ik enable %d of record %d" % (k, index))
                name = blob[entry:entry + 20].split(b"\x00", 1)[0].decode("cp932", "replace")
                enabled = blob[entry + 20]
                self.ik_records.append((name, frame, visible, enabled))
                self.ik_tracks.setdefault(name, []).append((frame, enabled))
            offset += IK_ENABLE_STRIDE * enables
        self.ik_end = offset
        assert offset == len(blob), (
            "independent VMD parser did not end exactly at EOF for %s: parsed %d bytes, file is %d bytes"
            % (path, offset, len(blob)))

    def keys_of(self, bone):
        return sorted(frame for name, frame, _raw, _off in self.bone_records if name == bone)

    def record_of(self, bone, frame):
        for name, rec_frame, raw, offset in self.bone_records:
            if name == bone and rec_frame == frame:
                return raw, offset
        return None, None


def parse_vmd(path):
    return Vmd(read_bytes(path), path)


def with_bone_count(blob, count):
    return blob[:HEADER] + struct.pack("<i", count) + blob[HEADER + 4:]


def make_record(name, frame, position, rotation, block):
    def fixed(text, size):
        raw = text.encode("cp932")
        assert len(raw) <= size, text
        return raw + b"\x00" * (size - len(raw))
    return (fixed(name, 15) + struct.pack("<I", frame) + struct.pack("<3f", *position)
            + struct.pack("<4f", *rotation) + block)


def splice_records(blob, records):
    parsed = Vmd(blob)
    return Vmd(with_bone_count(blob[:parsed.bone_end] + b"".join(records) + blob[parsed.bone_end:],
                               len(parsed.bone_records) + len(records)))


def dump_world(tag, model, motion):
    out = os.path.join(ensure_work(), tag + ".jsonl")
    if os.path.exists(out):
        os.remove(out)
    proc = run_mmdm("dump_bones", "--model", model, "--motion", motion, "--start", "0", "--end", str(MAX_FRAME),
                    "--output", out)
    if proc.returncode != 0:
        raise AssertionError("dump_bones failed for %s:\n%s" % (motion, output_text(proc)))
    table = {}
    with open(out, encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            table[(row["frame"], row["bone"])] = [float(v) for v in row["m"]]
    return table


def replay_verdict(reference, product):
    worst = 0.0
    worst_at = None
    changed = []
    frames = sorted({frame for frame, _bone in reference})
    for frame in frames:
        frame_worst = 0.0
        for key, ref in reference.items():
            if key[0] != frame or key not in product:
                continue
            value = max(abs(a - b) for a, b in zip(ref, product[key]))
            if value > worst:
                worst = value
                worst_at = key
            frame_worst = max(frame_worst, value)
        if frame_worst > REPLAY_TOL:
            changed.append(frame)
    return changed, worst, worst_at


def mat_mul(a, b):
    out = [0.0] * 16
    for row in range(4):
        for col in range(4):
            out[row * 4 + col] = sum(a[row * 4 + k] * b[k * 4 + col] for k in range(4))
    return out


def mat_inverse_rigid(m):
    out = [0.0] * 16
    for row in range(3):
        for col in range(3):
            out[row * 4 + col] = m[col * 4 + row]
    for row in range(3):
        out[row * 4 + 3] = -(out[row * 4 + 0] * m[3] + out[row * 4 + 1] * m[7] + out[row * 4 + 2] * m[11])
    out[15] = 1.0
    return out


def local_from_world(parent_world, child_world):
    return mat_mul(mat_inverse_rigid(parent_world), child_world)


class IndependentParserTest(unittest.TestCase):
    def test_it_ends_exactly_at_eof_on_the_fixture_and_on_the_library_prototype(self):
        for path, size in ((SOURCE, 569), (CONTENT_MOTION, 13373)):
            with self.subTest(path=os.path.basename(path)):
                parsed = parse_vmd(path)
                self.assertEqual(parsed.ik_end, size, "the parse of %s did not land on the known length" % path)
                self.assertEqual(parsed.size, size)

    def test_the_eof_self_check_has_teeth(self):
        blob = read_bytes(SOURCE)
        for label, mutated, needle in (
                ("truncated by one byte", blob[:-1], "reads past the end of"),
                ("one byte past the end", blob + b"\x00", "did not end exactly at EOF")):
            with self.subTest(mutation=label):
                with self.assertRaises(AssertionError) as caught:
                    Vmd(mutated, "<mutated>")
                self.assertIn(needle, str(caught.exception), "%s: the reason it went red is the wrong one" % label)

    def test_the_fixture_ik_track_is_independently_0_off_15_on_30_off(self):
        parsed = parse_vmd(SOURCE)
        self.assertEqual(parsed.ik_tracks.get("左足ＩＫ"), [(0, 0), (15, 1), (30, 0)],
                         "the show frame of the sample is no longer 0=off / 15=on / 30=off => the premise of this ticket has changed")
        proc = run_mmdm("inspect", "--model", MODEL, "--motion", SOURCE)
        self.assertEqual(proc.returncode, 0, output_text(proc))
        self.assertIn("ik_track '左足ＩＫ' keyframes=3", output_text(proc), "the loader and my parser disagree on the count")
        self.assertIn("links=2", output_text(proc), "the chain-link count of this IK is no longer 2")


class RefusalTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.blob = read_bytes(SOURCE)
        cls.sha_before = hashing.sha256_bytes(cls.blob)

    def _refuse(self, name, args, needles):
        work = ensure_work()
        out = os.path.join(work, name + ".vmd")
        if os.path.exists(out):
            os.remove(out)
        proc = run_mmdm(*args, "--output", out)
        text = output_text(proc)
        self.assertEqual(proc.returncode, 1, "%s: rc is not the 1 of an operator-level refusal:\n%s" % (name, text))
        for needle in needles:
            self.assertIn(needle, text, "%s: it does not name %r:\n%s" % (name, needle, text))
        assert_no_product(self, out)
        self.assertEqual(sha256(SOURCE), self.sha_before, "%s: the source file was modified" % name)
        return text

    def test_a_rotation_on_a_link_at_an_on_frame_is_refused_by_name(self):
        text = self._refuse("set-knee-on", [
            "motion_set_key", "--model", MODEL, "--motion", SOURCE,
            "--bone", IK_BONE, "--frame", str(ON_FRAME), "--rotation", "0,0,0.5,0.8660254"],
            ["motion_set_key", "'左ひざ'", "index 2", "frame 20", "'左足ＩＫ'", "model's own IK",
             "SWITCHED ON", "joints:", "'左足'", "'左足首'",
             "WHAT TO DO", "translate handle", "fk_to_ik", "ik_takeover", "collapse", "Nothing was written"])
        self.assertIn("fold this segment into PURE FK", text)

    def test_the_same_bone_at_an_off_frame_is_allowed_and_the_key_lands(self):
        for frame in (0, 12, 30):
            with self.subTest(frame=frame):
                out = os.path.join(ensure_work(), "set-knee-off-%d.vmd" % frame)
                if os.path.exists(out):
                    os.remove(out)
                proc = run_mmdm("motion_set_key", "--model", MODEL, "--motion", SOURCE, "--bone", IK_BONE,
                                "--frame", str(frame), "--rotation", "0,0,0.5,0.8660254", "--output", out)
                self.assertEqual(proc.returncode, 0, output_text(proc))
                self.assertTrue(os.path.exists(out), "it was allowed and yet nothing was written")
                product = parse_vmd(out)
                self.assertEqual(product.keys_of(IK_BONE), [frame], "the keys of frame %d did not land on that bone" % frame)
                self.assertEqual(product.ik_tracks, parse_vmd(SOURCE).ik_tracks,
                                 "the allowed path must not touch the IK segment (frame %d)" % frame)

    def test_a_translation_only_on_a_link_at_an_on_frame_is_allowed_and_says_why(self):
        out = os.path.join(ensure_work(), "set-knee-on-translate.vmd")
        if os.path.exists(out):
            os.remove(out)
        proc = run_mmdm("motion_set_key", "--model", MODEL, "--motion", SOURCE, "--bone", IK_BONE,
                        "--frame", str(ON_FRAME), "--translation", "0.125,-0.25,0.5", "--output", out)
        text = output_text(proc)
        self.assertEqual(proc.returncode, 0, text)
        self.assertIn("ik_link_translation_only", text, "the allowed path did not state the reason:\n%s" % text)
        self.assertIn("'左足ＩＫ'", text)
        product = parse_vmd(out)
        raw, _offset = product.record_of(IK_BONE, ON_FRAME)
        self.assertIsNotNone(raw, "the translation key did not land on that bone")
        self.assertEqual(struct.unpack_from("<3f", raw, 19), (0.125, -0.25, 0.5))
        self.assertEqual(struct.unpack_from("<4f", raw, 31), (0.0, 0.0, 0.0, 1.0))
        self.assertEqual(product.ik_tracks, parse_vmd(SOURCE).ik_tracks, "the path that was allowed must not touch the IK section")

    def test_a_delete_on_a_link_at_an_on_frame_is_refused_even_though_a_key_is_there(self):
        work = ensure_work()
        records = [make_record(IK_BONE, 12, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0), canonical_block()),
                   make_record(IK_BONE, 20, (0.0, 0.0, 0.0), (0.0, 0.0, 0.5, 0.8660254), canonical_block())]
        hand_blob = splice_records(self.blob, records).blob
        hand = os.path.join(work, "knee-keys.vmd")
        with open(hand, "wb") as handle:
            handle.write(hand_blob)
        self.assertEqual(parse_vmd(hand).keys_of(IK_BONE), [12, 20], "the hand-built sample did not produce two keys")
        refused = os.path.join(work, "delete-knee-on.vmd")
        if os.path.exists(refused):
            os.remove(refused)
        proc = run_mmdm("motion_delete_key", "--model", MODEL, "--motion", hand, "--bone", IK_BONE,
                        "--frame", str(ON_FRAME), "--output", refused)
        text = output_text(proc)
        self.assertEqual(proc.returncode, 1, text)
        for needle in ("motion_delete_key", "refusing to delete", "'左ひざ'", "frame 20", "'左足ＩＫ'",
                       "carries BOTH the translation and the rotation", "WHAT TO DO", "Nothing was written"):
            self.assertIn(needle, text, "it does not name %r:\n%s" % (needle, text))
        assert_no_product(self, refused)
        allowed = os.path.join(work, "delete-knee-off.vmd")
        if os.path.exists(allowed):
            os.remove(allowed)
        proc = run_mmdm("motion_delete_key", "--model", MODEL, "--motion", hand, "--bone", IK_BONE,
                        "--frame", "12", "--output", allowed)
        self.assertEqual(proc.returncode, 0, output_text(proc))
        self.assertEqual(parse_vmd(allowed).keys_of(IK_BONE), [20], "the deletion at frame 12 did not take effect (the positive control)")
        self.assertEqual(len(parse_vmd(allowed).bone_records), len(Vmd(hand_blob).bone_records) - 1)

    def test_a_bone_that_is_not_a_link_is_allowed(self):
        out = os.path.join(ensure_work(), "set-toe.vmd")
        if os.path.exists(out):
            os.remove(out)
        proc = run_mmdm("motion_set_key", "--model", MODEL, "--motion", SOURCE, "--bone", NON_LINK,
                        "--frame", str(ON_FRAME), "--rotation", "0,0,0.5,0.8660254", "--output", out)
        self.assertEqual(proc.returncode, 0, output_text(proc))
        self.assertEqual(parse_vmd(out).keys_of(NON_LINK), [ON_FRAME])
        self.assertNotIn("ik_link_translation_only", output_text(proc), "a bone that is not a chain link must not be given that chain link's note")


class MainSamplerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = gt.require_miku()
        cls.motion = CONTENT_MOTION
        cls.frame = 518

    def _product(self, name):
        out = os.path.join(ensure_work(), name + ".vmd")
        if os.path.exists(out):
            os.remove(out)
        return out

    def test_an_append_child_of_a_link_is_refused_and_the_message_names_the_append_chain(self):
        out = self._product("miku-append-child")
        proc = run_mmdm("motion_set_key", "--model", self.model, "--motion", self.motion, "--bone", "左ひざD",
                        "--frame", str(self.frame), "--rotation", "0,0,0.5,0.8660254", "--output", out)
        text = output_text(proc)
        self.assertEqual(proc.returncode, 1, text)
        for needle in ("'左ひざD'", "through append", "'左ひざ'", "'左足ＩＫ'", "SWITCHED ON", "WHAT TO DO",
                       "Nothing was written"):
            self.assertIn(needle, text, "it does not name %r:\n%s" % (needle, text))
        assert_no_product(self, out)

    def test_the_same_append_child_accepts_a_translation_only_key(self):
        out = self._product("miku-append-child-translate")
        proc = run_mmdm("motion_set_key", "--model", self.model, "--motion", self.motion, "--bone", "左ひざD",
                        "--frame", str(self.frame), "--translation", "0.5,-0.25,0.125", "--output", out)
        text = output_text(proc)
        self.assertEqual(proc.returncode, 0, text)
        self.assertIn("ik_link_translation_only", text, text)
        self.assertTrue(os.path.exists(out), "it was allowed and yet nothing was written")

    def test_a_bone_that_is_not_a_link_is_allowed_on_the_main_sampler(self):
        for bone, tag in (("センター", "center"), ("頭", "head")):
            with self.subTest(bone=bone):
                out = self._product("miku-non-link-" + tag)
                proc = run_mmdm("motion_set_key", "--model", self.model, "--motion", self.motion, "--bone", bone,
                                "--frame", str(self.frame), "--rotation", "0,0,0.5,0.8660254", "--output", out)
                self.assertEqual(proc.returncode, 0, output_text(proc))
                self.assertTrue(os.path.exists(out), "it was allowed but wrote no product (%s)" % bone)


class CandidateDistinguishingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        work = ensure_work()
        cls.source_world = dump_world("t37-source", MODEL, SOURCE)
        cls.fold_on = os.path.join(work, "fold-on.vmd")
        cls.fold_off = os.path.join(work, "fold-off.vmd")
        for suffix, takeover_args, fold, output in (
                ("", ["--frames", "all"], "on", cls.fold_on),
                (".sparse", ["--frame", str(ON_FRAME)], "off", cls.fold_off)):
            graph = os.path.join(work, "chain" + suffix + ".graph")
            for path in (graph, output):
                if os.path.exists(path):
                    os.remove(path)
            converted = run_mmdm("fk_to_ik", "--model", MODEL, "--chain", "左足,左ひざ", "--end", "左足首",
                                 "--bindings", graph)
            assert converted.returncode == 0, output_text(converted)
            marked = run_mmdm("ik_takeover", "--model", MODEL, "--motion", SOURCE, "--bindings", graph,
                              *takeover_args)
            assert marked.returncode == 0, output_text(marked)
            collapsed = run_mmdm("collapse", "--model", MODEL, "--motion", SOURCE, "--bindings", graph,
                                 "--pmx_ik_fold", fold, "--output", output)
            assert collapsed.returncode == 0, output_text(collapsed)
        cls.fold_on_vmd = parse_vmd(cls.fold_on)
        cls.fold_off_vmd = parse_vmd(cls.fold_off)
        b_raw, _offset = cls.fold_on_vmd.record_of(IK_BONE, ON_FRAME)
        assert b_raw is not None, "折叠产物里没有 左ひざ@20"
        cls.b_rotation_bytes = b_raw[31:47]
        cls.product_a = os.path.join(work, "candidate-a.vmd")
        with open(cls.product_a, "wb") as handle:
            handle.write(splice_records(read_bytes(SOURCE), [b_raw]).blob)
        cls.a_vmd = parse_vmd(cls.product_a)

    def judge_ik_switch(self, parsed):
        return [frame for frame, enabled in parsed.ik_tracks.get(IK_HANDLE, []) if enabled]

    def judge_density(self, parsed):
        missing = []
        for bone in (IK_ROOT, IK_BONE):
            if parsed.keys_of(bone) != list(range(0, MAX_FRAME + 1)):
                missing.append(bone)
        return missing

    def judge_replay(self, tag, product):
        return replay_verdict(self.source_world, dump_world(tag, MODEL, product))

    def test_the_three_judges_pass_the_folded_product_and_fail_the_other_two(self):
        verdicts = {}
        for name, parsed, product in (("A", self.a_vmd, self.product_a),
                                      ("B", self.fold_on_vmd, self.fold_on),
                                      ("C", self.fold_off_vmd, self.fold_off)):
            changed, worst, worst_at = self.judge_replay("t37-replay-" + name, product)
            verdicts[name] = (self.judge_ik_switch(parsed), self.judge_density(parsed), changed, worst, worst_at)
            print("T37 CANDIDATE %s: ik_still_on=%s links_not_dense=%s frames_over_tol=%d/%d worst=%.9g at %s"
                  % (name, verdicts[name][0], verdicts[name][1], len(changed), MAX_FRAME + 1, worst, worst_at))
        self.assertEqual(verdicts["B"][0], [], "that IK is still on in the product of B (the whole-segment yield did not happen)")
        self.assertEqual(verdicts["B"][1], [], "the chain-link track in the product of B is not dense over the whole segment")
        self.assertEqual(verdicts["B"][2], [], "the replay of B's product does not match the source (> %g)" % REPLAY_TOL)
        self.assertLessEqual(verdicts["B"][3], REPLAY_TOL)
        self.assertEqual(verdicts["A"][0], [15], "the switch state of that IK in the product of A is not unchanged")
        self.assertEqual(verdicts["A"][1], [IK_ROOT, IK_BONE], "the chain-link track of A is dense after all")
        self.assertEqual(len(verdicts["A"][2]), MAX_FRAME + 1, "the replay of A does not drift on every frame")
        self.assertGreater(verdicts["A"][3], 0.1, "the worst drift magnitude of A is wrong")
        self.assertNotEqual(verdicts["C"][0], [], "that IK is still on at other frames in the product of C (the yield happens only at frame 20)")
        self.assertEqual(verdicts["C"][1], [IK_ROOT, IK_BONE], "the chain-link track of C is dense after all")
        self.assertGreater(len(verdicts["C"][2]), 0, "the replay of C does not drift")

    def test_a_key_value_judge_cannot_tell_a_from_b(self):
        a_raw, _offset = self.a_vmd.record_of(IK_BONE, ON_FRAME)
        self.assertIsNotNone(a_raw)
        self.assertEqual(a_raw[31:47], self.b_rotation_bytes,
                         "candidates A and B no longer write the same numbers at 左ひざ@20 => the premise of this demonstration has changed")
        self.assertNotEqual(self.judge_ik_switch(self.a_vmd), self.judge_ik_switch(self.fold_on_vmd))
        self.assertNotEqual(self.judge_density(self.a_vmd), self.judge_density(self.fold_on_vmd))

    def test_the_density_and_switch_judges_have_a_third_opinion(self):
        self.assertEqual(self.judge_density(self.fold_off_vmd), [IK_ROOT, IK_BONE])
        self.assertEqual(self.fold_off_vmd.keys_of(IK_BONE), [ON_FRAME],
                         "the fold-off shape changed (ticket 19 records one key each @20)")
        self.assertEqual(self.fold_on_vmd.keys_of(IK_BONE), list(range(0, MAX_FRAME + 1)),
                         "the fold-on shape changed (ticket 19 records 0..30 dense)")


class CarrierPremiseTest(unittest.TestCase):
    PARENTS = ((NON_LINK, "左足首"), (IK_BONE, "左足"))

    def test_the_new_carrier_keeps_the_premise(self):
        parsed = parse_vmd(SOURCE)
        self.assertEqual(parsed.keys_of(NON_LINK), [], "(a) the source motion has a track for 左つま先 after all")
        self.assertIsNone(parsed.record_of(NON_LINK, 15)[0], "(d) there is a key of 左つま先 at frame 15 after all")
        proc = run_mmdm("inspect", "--model", MODEL, "--motion", SOURCE)
        text = output_text(proc)
        self.assertEqual(proc.returncode, 0, text)
        self.assertNotRegex(text, r"append_parent=[0-9]",
                            "(c) a 付与 bone showed up in this model => the premise that it is not a 付与子 has to be judged again")
        on = dump_world("t37-premise-on", MODEL, os.path.join(FIXTURES, "ik-toggle-on-nocam.vmd"))
        off = dump_world("t37-premise-off", MODEL, os.path.join(FIXTURES, "ik-toggle-off-nocam.vmd"))
        diffs = {}
        for bone, parent in self.PARENTS:
            worst = 0.0
            for frame in range(0, MAX_FRAME + 1):
                a = local_from_world(on[(frame, parent)], on[(frame, bone)])
                b = local_from_world(off[(frame, parent)], off[(frame, bone)])
                worst = max(worst, max(abs(x - y) for x, y in zip(a, b)))
            diffs[bone] = worst
        print("T37 CARRIER premise: max |delta local| over the IK on/off pair = " + json.dumps(diffs))
        self.assertLess(diffs[NON_LINK], 1.0e-5, "(b) there is an IK contribution in the local of 左つま先 => it is not a clean carrier")
        self.assertGreater(diffs[IK_BONE], 1.0e-2, "the control of (b) does not hold: there is no IK contribution in the local of 左ひざ")


if __name__ == "__main__":
    unittest.main()
