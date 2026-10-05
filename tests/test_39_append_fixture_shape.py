#!/usr/bin/env python3
import json
import math
import os
import struct
import subprocess
import unittest
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")

MODEL = os.path.join(FIXTURES, "append-keys.pmx")
MOTION = os.path.join(FIXTURES, "append-keys.vmd")
MANIFEST = os.path.join(FIXTURES, "manifest.json")

PARENT_NAME = "付与親"
ROT_CHILD = "回転付与子"
MOVE_CHILD = "移動付与子"
CONTROL = "対照"
ROOT_NAME = "全ての親"
KEY_FRAME = 20
ROT_WEIGHT = 0.6
MOVE_WEIGHT = 0.5

TOL = 1e-6
IDENTITY_Q = (0.0, 0.0, 0.0, 1.0)

FLAG_IK = 0x0020
FLAG_APPEND_ROTATE = 0x0100
FLAG_APPEND_MOVE = 0x0200


def quaternion(axis, degrees):
    half = math.radians(degrees) / 2.0
    s = math.sin(half)
    return (s * axis[0], s * axis[1], s * axis[2], math.cos(half))


PARENT_ROT = quaternion((1.0, 0.0, 0.0), 30.0)
CHILD_ROT = quaternion((0.0, 1.0, 0.0), 45.0)
CHILD_MOVE = (0.0, 0.0, 0.25)


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def sha256_of(data):
    return hashing.sha256_bytes(data)


def parse_pmx(data):
    assert data[:4] == b"PMX ", "not a PMX file"
    setting_count = data[8]
    encoding = data[9]
    additional_uv = data[10]
    vertex_index_size = data[11]
    texture_index_size = data[12]
    bone_index_size = data[14]
    off = 9 + setting_count

    def text(at):
        length = int.from_bytes(data[at:at + 4], "little")
        raw = data[at + 4:at + 4 + length]
        at += 4 + length
        if encoding == 0:
            return raw.decode("utf-16-le", "replace"), at
        return raw.decode("utf-8", "replace"), at

    def signed(at, width):
        return int.from_bytes(data[at:at + width], "little", signed=True), at + width

    for _ in range(4):
        _value, off = text(off)

    vertex_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    for _ in range(vertex_count):
        off += 12 + 12 + 8 + additional_uv * 16
        skin_type = data[off]
        off += 1
        if skin_type == 0:
            off += bone_index_size
        elif skin_type == 1:
            off += bone_index_size * 2 + 4
        elif skin_type in (2, 4):
            off += bone_index_size * 4 + 16
        elif skin_type == 3:
            off += bone_index_size * 2 + 4 + 36
        else:
            raise AssertionError("unknown skinning type %d" % skin_type)
        off += 4

    index_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + index_count * vertex_index_size

    texture_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    for _ in range(texture_count):
        _value, off = text(off)

    material_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    for _ in range(material_count):
        _value, off = text(off)
        _value, off = text(off)
        off += 16 + 12 + 4 + 12 + 1 + 16 + 4
        off += texture_index_size * 2 + 1
        common_toon = data[off]
        off += 1
        off += 1 if common_toon else texture_index_size
        _value, off = text(off)
        off += 4

    bone_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    bones = []
    for index in range(bone_count):
        name, off = text(off)
        name_en, off = text(off)
        off += 12
        parent, off = signed(off, bone_index_size)
        off += 4
        flags = int.from_bytes(data[off:off + 2], "little")
        off += 2
        off += bone_index_size if (flags & 0x0001) else 12
        append_parent = -1
        append_weight = 0.0
        append_weight_offset = None
        if flags & (FLAG_APPEND_ROTATE | FLAG_APPEND_MOVE):
            append_parent, off = signed(off, bone_index_size)
            append_weight_offset = off
            (append_weight,) = struct.unpack_from("<f", data, off)
            off += 4
        if flags & 0x0400:
            off += 12
        if flags & 0x0800:
            off += 24
        if flags & 0x2000:
            off += 4
        ik = None
        if flags & FLAG_IK:
            target, off = signed(off, bone_index_size)
            iterations, angle_limit, links = struct.unpack_from("<3i", data, off)
            off += 12
            off += links * (bone_index_size + 1 + 24)
            ik = {"target": target, "iterations": iterations, "angle_limit": angle_limit, "links": links}
        bones.append({"index": index, "name": name, "name_en": name_en, "parent": parent,
                      "flags": flags, "append_parent": append_parent,
                      "append_weight": append_weight, "append_weight_offset": append_weight_offset,
                      "append_rotate": bool(flags & FLAG_APPEND_ROTATE),
                      "append_move": bool(flags & FLAG_APPEND_MOVE),
                      "ik": ik})
    return {"bone_index_size": bone_index_size, "bones": bones}


def ik_bones(pmx):
    return [bone for bone in pmx["bones"] if bone["flags"] & FLAG_IK]


def parse_vmd(data):
    assert data[:25].startswith(b"Vocaloid Motion Data"), "not a VMD file"
    off = 50
    bone_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    keys = []
    for _ in range(bone_count):
        name = data[off:off + 15].split(b"\x00")[0].decode("cp932")
        frame = int.from_bytes(data[off + 15:off + 19], "little")
        position = struct.unpack_from("<3f", data, off + 19)
        rotation = struct.unpack_from("<4f", data, off + 31)
        keys.append({"name": name, "frame": frame, "position": position, "rotation": rotation,
                     "offset": off})
        off += 111
    morph_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + morph_count * 23
    camera_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + camera_count * 61
    light_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + light_count * 28
    shadow_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + shadow_count * 9
    ik_count = int.from_bytes(data[off:off + 4], "little")
    return {"bone_keys": keys, "counts": {"bone": bone_count, "morph": morph_count,
                                          "camera": camera_count, "light": light_count,
                                          "shadow": shadow_count, "ik": ik_count}}


def keys_of(vmd, name):
    out = {}
    for key in vmd["bone_keys"]:
        if key["name"] != name:
            continue
        assert key["frame"] not in out, "%s has two keys at frame %d" % (name, key["frame"])
        out[key["frame"]] = (tuple(key["position"]), tuple(key["rotation"]))
    return out


def is_identity_rotation(rotation):
    return all(abs(a - b) < TOL for a, b in zip(rotation, IDENTITY_Q))


def is_zero_translation(position):
    return all(abs(a) < TOL for a in position)


def shape_problems(pmx, vmd):
    problems = []
    bones = pmx["bones"]

    iks = ik_bones(pmx)
    if iks:
        problems.append("the model has %d IK bones (%s) - this sample declares 0: it must not drag in the IK refusal path"
                        % (len(iks), ", ".join(b["name"] for b in iks)))

    children = [bone for bone in bones if bone["append_rotate"] or bone["append_move"]]
    if not children:
        problems.append("not one 付与子 in the model (neither 付与 flag 0x0100/0x0200 is set) - there is no shape to speak of")
        return problems

    for bone in children:
        if abs(bone["append_weight"]) < TOL:
            problems.append("the 付与率 of 付与子 %s is 0 => the 付与 does not propagate at all (the criterion requires **non-zero**)" % bone["name"])
        if bone["append_parent"] < 0:
            problems.append("付与子 %s has the 付与 flag on but no 付与親 (append_parent = -1)" % bone["name"])
        elif bone["append_parent"] >= len(bones):
            problems.append("the 付与親 of 付与子 %s has index %d, which is out of range (bone count %d)"
                            % (bone["name"], bone["append_parent"], len(bones)))

    rotate_children = [b for b in children if b["append_rotate"]]
    if not rotate_children:
        problems.append("no 付与子 with 回転付与 (0x0100) on => the **rotation branch** does not exist")
    rotate_ok = False
    for bone in rotate_children:
        own = keys_of(vmd, bone["name"])
        if not own:
            problems.append("the 付与子 %s of the rotation branch has **not one key** in the motion (the old append-chain sample has exactly this shape)"
                            % bone["name"])
            continue
        if any(not is_identity_rotation(rot) for _pos, rot in own.values()):
            rotate_ok = True
    if rotate_children and not rotate_ok:
        problems.append("the 付与子 of the rotation branch (%s) has **no** non-identity rotation key of its own => this sample cannot supply the 'expected value is non-identity' input"
                        % ", ".join(b["name"] for b in rotate_children))

    move_children = [b for b in children if b["append_move"]]
    if not move_children:
        problems.append("no 付与子 with 移動付与 (0x0200) on => the **translation branch** does not exist")
    move_ok = False
    for bone in move_children:
        own = keys_of(vmd, bone["name"])
        if not own:
            problems.append("the 付与子 %s of the translation branch has **not one key** in the motion (append-translate has exactly this shape)"
                            % bone["name"])
            continue
        if any(not is_zero_translation(pos) for pos, _rot in own.values()):
            move_ok = True
    if move_children and not move_ok:
        problems.append("the 付与子 of the translation branch (%s) has **no** non-zero translation key of its own => the shape that is needed here does not exist"
                        % ", ".join(b["name"] for b in move_children))

    for bone in children:
        if bone["append_parent"] < 0 or bone["append_parent"] >= len(bones):
            continue
        parent = bones[bone["append_parent"]]
        parent_keys = keys_of(vmd, parent["name"])
        own_keys = keys_of(vmd, bone["name"])
        if not parent_keys:
            problems.append("the 付与子 %s and its 付与親 %s have no key in the motion => the 付与 has no source"
                            % (bone["name"], parent["name"]))
            continue
        if all(is_identity_rotation(rot) for _pos, rot in parent_keys.values()) and \
           all(is_zero_translation(pos) for pos, _rot in parent_keys.values()):
            problems.append("every key of 付与親 %s is the identity => the story 'the parent bone moved and the child bone moved as well' does not hold"
                            % parent["name"])
        if own_keys == parent_keys:
            problems.append("the keys of 付与子 %s are **exactly identical** to those of 付与親 %s (same frames, same values) => "
                            "'the keys of the parent bone and of the child bone differ' does not hold (this sample degenerated into parent and child sharing one set of keys)"
                            % (bone["name"], parent["name"]))
    return problems


def _patch(data, at, raw):
    mutated = bytearray(data)
    mutated[at:at + len(raw)] = raw
    return bytes(mutated)


def child_key_to_identity(vmd_bytes, child_name, frame=KEY_FRAME):
    vmd = parse_vmd(vmd_bytes)
    for key in vmd["bone_keys"]:
        if key["name"] == child_name and key["frame"] == frame:
            raw = struct.pack("<3f", 0.0, 0.0, 0.0) + struct.pack("<4f", 0.0, 0.0, 0.0, 1.0)
            return _patch(vmd_bytes, key["offset"] + 19, raw)
    raise AssertionError("cannot find %s@%d in the copy" % (child_name, frame))


def append_weight_to_zero(pmx_bytes, child_name):
    pmx = parse_pmx(pmx_bytes)
    for bone in pmx["bones"]:
        if bone["name"] != child_name:
            continue
        assert bone["append_weight_offset"] is not None, "%s has no 付与率 field (there is nothing for the counter-evidence to work on)" % child_name
        return _patch(pmx_bytes, bone["append_weight_offset"], struct.pack("<f", 0.0))
    raise AssertionError("cannot find the 付与 bone %s in the copy" % child_name)


def parent_keys_copied_into_child(vmd_bytes, parent_name, child_name, frame=KEY_FRAME):
    vmd = parse_vmd(vmd_bytes)
    source = None
    target = None
    for key in vmd["bone_keys"]:
        if key["frame"] != frame:
            continue
        if key["name"] == parent_name:
            source = key
        if key["name"] == child_name:
            target = key
    assert source is not None and target is not None, \
        "cannot find %s/%s@%d in the copy" % (parent_name, child_name, frame)
    raw = struct.pack("<3f", *source["position"]) + struct.pack("<4f", *source["rotation"])
    return _patch(vmd_bytes, target["offset"] + 19, raw)


class AppendFixtureShapeTest(unittest.TestCase):
    def setUp(self):
        self.pmx_bytes = read_bytes(MODEL)
        self.vmd_bytes = read_bytes(MOTION)
        self.pmx = parse_pmx(self.pmx_bytes)
        self.vmd = parse_vmd(self.vmd_bytes)

    def test_the_fixture_carries_the_shape(self):
        problems = shape_problems(self.pmx, self.vmd)
        print("[t39] model %s" % MODEL)
        print("[t39] motion %s" % MOTION)
        for bone in self.pmx["bones"]:
            print("[t39]   bone %-8s parent=%-2d append(rot=%s move=%s parent=%d ratio=%.6f) ik=%s"
                  % (bone["name"], bone["parent"], bone["append_rotate"], bone["append_move"],
                     bone["append_parent"], bone["append_weight"], bool(bone["ik"])))
        for key in self.vmd["bone_keys"]:
            print("[t39]   key %-8s f=%-2d pos=(%s) rot=(%s)"
                  % (key["name"], key["frame"],
                     ", ".join("%.6f" % v for v in key["position"]),
                     ", ".join("%.6f" % v for v in key["rotation"])))
        print("[t39] %d IK bone(s); the VMD section counts %s" % (len(ik_bones(self.pmx)), self.vmd["counts"]))
        self.assertEqual([], problems)

    def test_exact_values_match_the_declared_shape(self):
        bones = {bone["name"]: bone for bone in self.pmx["bones"]}
        self.assertEqual(sorted([ROOT_NAME, PARENT_NAME, ROT_CHILD, MOVE_CHILD, CONTROL]),
                         sorted(bones), "the bone names/count are not the 5 this sample declares")
        rotate_child = bones[ROT_CHILD]
        self.assertTrue(rotate_child["append_rotate"] and not rotate_child["append_move"],
                        "回転付与子 must have only 回転付与 on (each of the two keeps one 付与 slot)")
        self.assertAlmostEqual(ROT_WEIGHT, rotate_child["append_weight"], places=6)
        move_child = bones[MOVE_CHILD]
        self.assertTrue(move_child["append_move"] and not move_child["append_rotate"],
                        "移動付与子 must have only 移動付与 on")
        self.assertAlmostEqual(MOVE_WEIGHT, move_child["append_weight"], places=6)
        self.assertFalse(bones[CONTROL]["append_rotate"] or bones[CONTROL]["append_move"],
                         "the control bone is the internal negative control of the sample and must not carry a 付与 marker")
        self.assertEqual(PARENT_NAME, self.pmx["bones"][rotate_child["append_parent"]]["name"])
        self.assertEqual(PARENT_NAME, self.pmx["bones"][move_child["append_parent"]]["name"])
        self.assertEqual(0, len(ik_bones(self.pmx)), "this sample declares 0 IK bones (that does not involve ticket 37)")

        parent_keys = keys_of(self.vmd, PARENT_NAME)
        child_keys = keys_of(self.vmd, ROT_CHILD)
        move_keys = keys_of(self.vmd, MOVE_CHILD)
        for label, table in (("付与親", parent_keys), ("回転付与子", child_keys), ("移動付与子", move_keys)):
            self.assertEqual([0, KEY_FRAME], sorted(table), "the keys of %s belong only on frames 0 / %d" % (label, KEY_FRAME))
        self.assertTrue(is_identity_rotation(parent_keys[0][1]) and is_zero_translation(parent_keys[0][0]),
                        "frame 0 must be the identity key (only then are the two ends of the shape readable)")
        for label, expected, got in (("付与親 rotation at frame 20", PARENT_ROT, parent_keys[KEY_FRAME][1]),
                                     ("回転付与子 rotation at frame 20", CHILD_ROT, child_keys[KEY_FRAME][1])):
            for index, (want, actual) in enumerate(zip(expected, got)):
                self.assertAlmostEqual(want, actual, places=6, msg="%s: component %d" % (label, index))
        self.assertAlmostEqual(0.5, parent_keys[KEY_FRAME][0][0], places=6,
                               msg="the translation of 付与親 at frame 20 must be +0.5x (the source of the translation 付与)")
        for index, expected in enumerate(CHILD_MOVE):
            self.assertAlmostEqual(expected, move_keys[KEY_FRAME][0][index], places=6,
                                   msg="the translation of 移動付与子 at frame 20 (the translation branch's own key)")
        self.assertTrue(is_identity_rotation(move_keys[KEY_FRAME][1]),
                        "the rotation of the translation branch is the identity throughout -- the displacement can only come from the translation 付与 (variable isolation)")
        self.assertEqual(child_keys, keys_of(self.vmd, CONTROL),
                         "the control must be key for key identical to 回転付与子 (the only difference is that it carries no 付与 marker)")
        self.assertEqual(0, self.vmd["counts"]["camera"])
        self.assertEqual(0, self.vmd["counts"]["light"])
        self.assertEqual(0, self.vmd["counts"]["ik"])

    def test_manifest_accounts_for_the_fixture(self):
        manifest = json.loads(read_bytes(MANIFEST).decode("utf-8"))
        entries = {entry["path"].split("assets/fixtures/", 1)[1]: entry
                   for entry in manifest["fixtures"]}
        for name, data, kind in (("append-keys.pmx", self.pmx_bytes, "pmx"),
                                 ("append-keys.vmd", self.vmd_bytes, "vmd")):
            self.assertIn(name, entries, "the manifest has no " + name)
            entry = entries[name]
            self.assertEqual(kind, entry["kind"], name)
            self.assertEqual("", entry.get("pollution", ""), name + " is a new sample, it must not carry pollution")
            self.assertEqual(sha256_of(data), entry["sha256"], name + ": the manifest sha256 disagrees with the actual bytes")
            self.assertTrue(entry["purpose"], name + " has no purpose")
            self.assertTrue(entry["notes"], name + " has no notes")
        vmd_entry = entries["append-keys.vmd"]
        self.assertEqual("model_motion", vmd_entry["vmd_kind"])
        self.assertEqual(["bone"], vmd_entry["tracks"], "this one has only the bone key section (0 camera / 0 lighting / 0 IK)")
        self.assertEqual(8, vmd_entry["counts"]["bone_keys"])
        self.assertEqual([key["frame"] for key in self.vmd["bone_keys"]],
                         vmd_entry["key_frames"]["bone"],
                         "the bone key frames recorded in the manifest disagree with the per-entry frames in the bytes")
        self.assertEqual([0, KEY_FRAME], sorted(set(vmd_entry["key_frames"]["bone"])),
                         "the bone keys belong only on frames 0 and %d (the shape of this sample is exactly two endpoints)" % KEY_FRAME)
        self.assertEqual([], vmd_entry["key_frames"]["camera"])
        self.assertEqual([], vmd_entry["key_frames"]["ik"])
        self.assertEqual(5, entries["append-keys.pmx"]["counts"]["bones"])

    def test_our_reader_reads_the_same_numbers(self):
        if not os.path.isfile(MMDM):
            self.fail("mmdm.exe is needed to check that our own reader accepts this sample too: %s does not exist; "
                      "build first with mise run build (set MMDM_QT_ROOT as well when Qt is involved)" % MMDM)
        proc = subprocess.run([MMDM, "inspect", "--model", MODEL, "--motion", MOTION, "--format", "json"],
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              cwd=ROOT, timeout=300)
        self.assertEqual(0, proc.returncode, "inspect cannot read this sample:\n%s%s" % (proc.stdout, proc.stderr))
        document = json.loads(proc.stdout)
        model = document["models"][0]
        bones = {bone["name"]: bone for bone in model["bones"]}
        self.assertAlmostEqual(ROT_WEIGHT, bones[ROT_CHILD]["append"]["ratio"], places=6)
        self.assertTrue(bones[ROT_CHILD]["append"]["orientation"])
        self.assertFalse(bones[ROT_CHILD]["append"]["translation"])
        self.assertTrue(bones[MOVE_CHILD]["append"]["translation"])
        self.assertFalse(bones[MOVE_CHILD]["append"]["orientation"])
        self.assertEqual(PARENT_NAME, model["bones"][bones[ROT_CHILD]["append"]["parent"]]["name"])
        self.assertEqual(0, sum(1 for bone in model["bones"] if bone["ik"]["enabled"]))
        tracks = {track["bone_name"]: {key["frame"]: key for key in track["keyframes"]}
                  for track in model["motion"]["bone_tracks"]}
        for name, frame, want_pos, want_rot, where in (
                (PARENT_NAME, KEY_FRAME, (0.5, 0.0, 0.0), PARENT_ROT, "付与親@20"),
                (ROT_CHILD, KEY_FRAME, (0.0, 0.0, 0.0), CHILD_ROT, "回転付与子@20"),
                (MOVE_CHILD, KEY_FRAME, CHILD_MOVE, IDENTITY_Q, "移動付与子@20")):
            key = tracks[name][frame]
            for index, expected in enumerate(want_pos):
                self.assertAlmostEqual(expected, key["translation"][index], places=6,
                                       msg="%s: translation component %d" % (where, index))
            for index, expected in enumerate(want_rot):
                self.assertAlmostEqual(expected, key["rotation"][index], places=6,
                                       msg="%s: rotation component %d" % (where, index))
        independent = {key["name"]: key for key in self.vmd["bone_keys"] if key["frame"] == KEY_FRAME}
        for name in (PARENT_NAME, ROT_CHILD, MOVE_CHILD, CONTROL):
            key = tracks[name][KEY_FRAME]
            for index in range(3):
                self.assertAlmostEqual(independent[name]["position"][index], key["translation"][index],
                                       places=6, msg="%s: translation (two implementations)" % name)
            for index in range(4):
                self.assertAlmostEqual(independent[name]["rotation"][index], key["rotation"][index],
                                       places=6, msg="%s: rotation (two implementations)" % name)

    def test_red_when_the_child_key_becomes_identity(self):
        self.assertEqual([], shape_problems(self.pmx, self.vmd),
                         "precondition: the original sample must be clean (otherwise the red below explains nothing)")
        for child in (ROT_CHILD, MOVE_CHILD):
            mutated = child_key_to_identity(self.vmd_bytes, child)
            self.assertNotEqual(self.vmd_bytes, mutated,
                                "the copy was not modified (%s) - this counter-evidence tested nothing" % child)
            problems = shape_problems(self.pmx, parse_vmd(mutated))
            self.assertTrue(problems, "after the keys of %s were made the identity the criterion did not go red - the criterion is vacuous" % child)
            joined = " ".join(problems)
            self.assertIn(child, joined, "when it goes red it must name which bone it is: %s" % joined)
            print("[t39] counter-evidence A (the keys of %s -> identity) went red: %s" % (child, joined))

    def test_red_when_the_append_weight_becomes_zero(self):
        self.assertEqual([], shape_problems(self.pmx, self.vmd), "precondition: the original sample must be clean")
        for child in (ROT_CHILD, MOVE_CHILD):
            mutated = append_weight_to_zero(self.pmx_bytes, child)
            self.assertNotEqual(self.pmx_bytes, mutated, "the copy was not modified (%s)" % child)
            patched = parse_pmx(mutated)
            weights = {bone["name"]: bone["append_weight"] for bone in patched["bones"]}
            self.assertEqual(0.0, weights[child], "the 付与率 of %s in the copy was not driven to 0 (the counter-evidence is vacuous)" % child)
            problems = shape_problems(patched, self.vmd)
            self.assertTrue(problems, "after the 付与率 of %s was driven to 0 the criterion did not go red - the criterion is vacuous" % child)
            joined = " ".join(problems)
            self.assertIn(child, joined, "when it goes red it must name which bone it is: %s" % joined)
            self.assertIn("付与率", joined)
            print("[t39] counter-evidence B (the 付与率 of %s -> 0) went red: %s" % (child, joined))

    def test_red_when_the_child_key_is_copied_from_the_parent(self):
        self.assertEqual([], shape_problems(self.pmx, self.vmd), "precondition: the original sample must be clean")
        mutated = parent_keys_copied_into_child(self.vmd_bytes, PARENT_NAME, ROT_CHILD)
        self.assertNotEqual(self.vmd_bytes, mutated, "the copy was not modified -- this counter-evidence tested nothing")
        patched = parse_vmd(mutated)
        self.assertEqual(keys_of(self.vmd, ROT_CHILD)[0], keys_of(patched, ROT_CHILD)[0],
                         "frame 0 must not be touched (only the one at frame %d is changed)" % KEY_FRAME)
        self.assertEqual(len(keys_of(self.vmd, ROT_CHILD)), len(keys_of(patched, ROT_CHILD)),
                         "the key count must not change -- this counter-evidence has to prove that the criterion does not only compare counts")
        problems = shape_problems(self.pmx, patched)
        self.assertTrue(problems, "after copying the keys of the child bone into the parent bone the criterion did not go red -- the keys of the parent differ from those of the child is vacuous")
        joined = " ".join(problems)
        self.assertIn("of 付与親", joined, joined)
        print("[t39] counter-evidence C (copying the parent bone's keys into the child bone) went red: %s" % joined)


if __name__ == "__main__":
    unittest.main(verbosity=2)
