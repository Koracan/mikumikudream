#!/usr/bin/env python3
"""削过（票 05）：原来这里钉的是1 条英文句子断言（例如「laid out flat by frame number」）；措辞不是产品面（PHILOSOPHY「判据只判事实」、test-disciplines §7/§8），删了的那一半，退出码与答案里的格子留下；产品若把这句话变成答案里的 code 格或标记，理由那一半可以重新立。"""
import os
import struct
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import fixture_bytes as fb  # noqa: E402

CONTENT_PMX = os.path.join(FIXTURES, "content-rich.pmx")
CONTENT_VMD = os.path.join(FIXTURES, "content-rich.vmd")
DEGENERATE_PMX = os.path.join(FIXTURES, "degenerate-clamp.pmx")
DEGENERATE_VMD = os.path.join(FIXTURES, "degenerate-clamp.vmd")
TWO_KEY_VMD = os.path.join(FIXTURES, "two-key-attribution.vmd")
TWO_KEY_MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")

CONTENT_BONES = 16
CONTENT_BONE_KEYS = 119
CONTENT_PATH_LAST_FRAME = 620
CONTENT_NON_CANONICAL = 107
CONTENT_TRACKS = 12
CONTENT_MORPH_BONE = "テスト押上"

DEGENERATE_BODIES = 7
PLATE_BODY = "薄板"
SPHERE_BODY = "貫通球"
CLAMPED_ANGULAR = "角減衰"
CLAMPED_LINEAR = "線減衰"
LEGAL_HIGH = "合法高"
ZERO_FRICTION = "摩擦零"
HUGE_MASS = "巨質量"

TWO_KEY_BONE = "全ての親"
TWO_KEY_FRAMES = [0, 30]


def read(path):
    with open(path, "rb") as handle:
        return handle.read()


def angle_degrees(quaternion):
    import math
    w = max(-1.0, min(1.0, abs(quaternion[3])))
    return math.degrees(2.0 * math.acos(w))


def runs_of(records):
    runs = 0
    previous = None
    for record in records:
        name = record["name"]
        if name != previous:
            runs += 1
            previous = name
    return runs


def content_rich_problems(pmx, parsed):
    problems = []
    if pmx["end"] != pmx["size"]:
        problems.append("content-rich.pmx was not read to the end (%d/%d bytes)" % (pmx["end"], pmx["size"]))
    if pmx["counts"]["bones"] != CONTENT_BONES:
        problems.append("the bone count of content-rich.pmx = %d, the declared %d" % (pmx["counts"]["bones"], CONTENT_BONES))
    if pmx["counts"]["rigid_bodies"] != 0:
        problems.append("content-rich.pmx must not have rigid bodies (%d of them)" % pmx["counts"]["rigid_bodies"])
    ik = [bone for bone in pmx["bones"] if bone["name"] == "左足ＩＫ"]
    if len(ik) != 1:
        problems.append("content-rich.pmx has no unique IK bone 左足ＩＫ")
    else:
        if ik[0]["ik"] is None or sorted(ik[0]["ik"]["links"]) != [1, 2]:
            problems.append("the IK links of 左足ＩＫ are not [左足, 左ひざ]: %r" % (ik[0]["ik"],))
    children = [bone for bone in pmx["bones"]
                if bone["flags"] & (fb.PMX_BONE_FLAG_APPEND_ROTATE | fb.PMX_BONE_FLAG_APPEND_MOVE)]
    if len(children) != 2:
        problems.append("the append bones of content-rich.pmx are not 2: %r" % ([b["name"] for b in children],))

    if parsed["end"] != parsed["size"]:
        problems.append("content-rich.vmd was not read to the end (%d/%d bytes)" % (parsed["end"], parsed["size"]))
    keys = parsed["bone_keys"]
    if len(keys) != CONTENT_BONE_KEYS:
        problems.append("the bone key count of content-rich.vmd = %d, the declared %d" % (len(keys), CONTENT_BONE_KEYS))
    frames = [key["frame"] for key in keys]
    if max(frames) != CONTENT_PATH_LAST_FRAME:
        problems.append("the last frame of content-rich.vmd = %d, the declared %d" % (max(frames), CONTENT_PATH_LAST_FRAME))
    if 0 not in frames or CONTENT_PATH_LAST_FRAME not in frames:
        problems.append("the frame range of content-rich.vmd is not 0..%d" % CONTENT_PATH_LAST_FRAME)
    tracks = {}
    for key in keys:
        tracks.setdefault(key["name"], []).append(key["frame"])
    if len(tracks) != CONTENT_TRACKS:
        problems.append("the bone name count of content-rich.vmd = %d, the declared %d" % (len(tracks), CONTENT_TRACKS))
    names = {bone["name"] for bone in pmx["bones"]}
    for name in tracks:
        if name not in names:
            problems.append("the bone name %r in content-rich.vmd is not the original name of this PMX" % (name,))

    non_canonical = fb.non_canonical_blocks(parsed)
    if len(non_canonical) != CONTENT_NON_CANONICAL:
        problems.append("the non-canonical interpolation blocks of content-rich.vmd = %d, the declared %d"
                        % (len(non_canonical), CONTENT_NON_CANONICAL))
    if not non_canonical or len(non_canonical) == len(keys):
        problems.append("content-rich.vmd has only one kind of interpolation block (non-canonical %d / %d in all)"
                        % (len(non_canonical), len(keys)))

    if frames != sorted(frames):
        problems.append("the bone blocks of content-rich.vmd are not laid out flat by frame number (a frame number goes backwards)")
    flat_runs = runs_of(keys)
    if flat_runs <= len(tracks):
        problems.append("the records of content-rich.vmd are not interleaved: %d runs of the same bone name <= %d tracks"
                        % (flat_runs, len(tracks)))

    center = sorted(tracks.get("センター", []))
    if len(center) < 20:
        problems.append("センター has only %d keys in content-rich.vmd (no longer locally dense)" % len(center))
    else:
        steps = [b - a for a, b in zip(center, center[1:])]
        if min(steps) != 2:
            problems.append("the smallest key distance of センター in content-rich.vmd = %d (not the locally dense 2 frames)" % min(steps))
    head = sorted(tracks.get("頭", []))
    if head != [0, CONTENT_PATH_LAST_FRAME]:
        problems.append("頭 in content-rich.vmd is not the sparse two endpoints: %r" % (head,))
    if 518 not in center:
        problems.append("センター has no key on frame 518 in content-rich.vmd (that is the one visible frame of the "
                        "motion on the disk)")

    if parsed["camera_keys"] or parsed["light_keys"] or parsed["self_shadow_keys"]:
        problems.append("content-rich.vmd holds camera / lighting / self-shadow blocks: cams=%r lights=%d shadows=%d"
                        % (parsed["camera_keys"], parsed["light_keys"], parsed["self_shadow_keys"]))
    ik_frames = [key["frame"] for key in parsed["ik_keys"]]
    enabled = [entry[1] for key in parsed["ik_keys"] for entry in key["enables"]]
    if ik_frames != [0, 300, CONTENT_PATH_LAST_FRAME] or enabled != [False, True, False]:
        problems.append("the IK on-off keys of content-rich.vmd are not 0 off / 300 on / %d off: %r %r"
                        % (CONTENT_PATH_LAST_FRAME, ik_frames, enabled))
    for link in ("左ひざ", "左足首"):
        if link not in tracks:
            problems.append("there is no key of the IK link bone %s itself in content-rich.vmd" % link)
        elif [frame for frame in tracks[link] if frame not in (0, CONTENT_PATH_LAST_FRAME)]:
            problems.append("the keys of %s fall inside the interval where IK is on: %r" % (link, tracks[link]))
    for child in ("回転付与子", "移動付与子"):
        if not tracks.get(child):
            problems.append("the append bone %s has not a single key in content-rich.vmd" % child)
    return problems


def degenerate_clamp_problems(pmx, parsed):
    problems = []
    if pmx["end"] != pmx["size"]:
        problems.append("degenerate-clamp.pmx was not read to the end (%d/%d bytes)" % (pmx["end"], pmx["size"]))
    bodies = {body["name"]: body for body in pmx["rigid_bodies"]}
    if len(bodies) != DEGENERATE_BODIES:
        problems.append("the rigid body count of degenerate-clamp.pmx = %d, the declared %d" % (len(bodies), DEGENERATE_BODIES))
    plate = bodies.get(PLATE_BODY)
    if plate is None:
        problems.append("there is no rigid body named %s (the zero-thickness box)" % PLATE_BODY)
    else:
        if plate["shape"] != 1:
            problems.append("%s is not a box (shape byte %d)" % (PLATE_BODY, plate["shape"]))
        if any(abs(a - b) > 1e-6 for a, b in zip(plate["size"], (0.3, 0.3, 0.0))):
            problems.append("the half extents of %s are not (0.3, 0.3, 0): %r" % (PLATE_BODY, plate["size"]))
        if plate["size"][2] != 0.0:
            problems.append("the z half extent of %s is not **exactly 0** (so it is not a zero-thickness box): %r"
                            % (PLATE_BODY, plate["size"][2]))
        if plate["mode"] != 0:
            problems.append("%s is not mode 0 (static): %d" % (PLATE_BODY, plate["mode"]))
    sphere = bodies.get(SPHERE_BODY)
    if sphere is None:
        problems.append("there is no rigid body named %s (the sphere that pierces through)" % SPHERE_BODY)
    elif plate is not None:
        import math
        dx = sphere["position"][0] - plate["position"][0]
        dy = sphere["position"][1] - plate["position"][1]
        dz = sphere["position"][2] - plate["position"][2]
        depth = sphere["size"][0] - math.sqrt(dx * dx + dy * dy + dz * dz)
        if depth <= 0.05:
            problems.append("the geometric penetration depth of sphere and plate %.4f is not greater than the default "
                            "tolerance 0.05 => the criterion on persistent penetration cannot count it"
                            % depth)
    for name, axis, value in ((CLAMPED_ANGULAR, "rotation_damping", 2.0),
                              (CLAMPED_LINEAR, "move_damping", 1.5)):
        body = bodies.get(name)
        if body is None:
            problems.append("there is no rigid body named %s (out-of-range damping)" % name)
        elif body[axis] != value:
            problems.append("the %s of %s = %r, the declared %r" % (name, axis, body[axis], value))
        elif body["mode"] == 0:
            problems.append("%s is mode 0 (static): a grab only shows its consequence on a **dynamic** rigid body" % name)
    legal = bodies.get(LEGAL_HIGH)
    if legal is None:
        problems.append("there is no rigid body named %s (the control against the legal high setting)" % LEGAL_HIGH)
    else:
        if not (0.0 <= legal["move_damping"] <= 1.0 and 0.0 <= legal["rotation_damping"] <= 1.0):
            problems.append("the damping of %s is not in [0,1] (so it is not the legal-high control): %r / %r"
                            % (LEGAL_HIGH, legal["move_damping"], legal["rotation_damping"]))
        if legal["move_damping"] < 0.99 or legal["rotation_damping"] < 0.99:
            problems.append("the damping of %s is below 0.99 (not the legal-high arm): %r / %r"
                            % (LEGAL_HIGH, legal["move_damping"], legal["rotation_damping"]))
    zero = bodies.get(ZERO_FRICTION)
    if zero is None:
        problems.append("there is no rigid body named %s (zero friction / restitution)" % ZERO_FRICTION)
    elif zero["friction"] != 0.0 or zero["restitution"] != 0.0:
        problems.append("the friction / restitution of %s is not 0: %r / %r" % (ZERO_FRICTION, zero["friction"], zero["restitution"]))
    huge = bodies.get(HUGE_MASS)
    if huge is None:
        problems.append("there is no rigid body named %s (huge mass)" % HUGE_MASS)
    elif not (huge["mass"] > 1e29):
        problems.append("the mass of %s = %r (not the huge-mass arm)" % (HUGE_MASS, huge["mass"]))

    if parsed["end"] != parsed["size"]:
        problems.append("degenerate-clamp.vmd was not read to the end (%d/%d bytes)" % (parsed["end"], parsed["size"]))
    if parsed["camera_keys"] or parsed["light_keys"]:
        problems.append("degenerate-clamp.vmd holds camera / lighting blocks (a model motion must not have those)")
    names = {bone["name"] for bone in pmx["bones"]}
    for key in parsed["bone_keys"]:
        if key["name"] not in names:
            problems.append("the bone name %r in degenerate-clamp.vmd is not the original name of this PMX" % (key["name"],))
    if [key["frame"] for key in parsed["bone_keys"]] != [0, 30]:
        problems.append("the bone key frames of degenerate-clamp.vmd are not [0, 30]: %r"
                        % ([key["frame"] for key in parsed["bone_keys"]],))
    return problems


def two_key_problems(parsed):
    problems = []
    if parsed["end"] != parsed["size"]:
        problems.append("two-key-attribution.vmd was not read to the end (%d/%d bytes)" % (parsed["end"], parsed["size"]))
    keys = parsed["bone_keys"]
    if len(keys) != 2:
        problems.append("the bone key count of two-key-attribution.vmd = %d, the declared 2" % len(keys))
    names = sorted({key["name"] for key in keys})
    if names != [TWO_KEY_BONE]:
        problems.append("the bone names of two-key-attribution.vmd = %r, the declared [%r]" % (names, TWO_KEY_BONE))
    frames = sorted(key["frame"] for key in keys)
    if frames != TWO_KEY_FRAMES:
        problems.append("the frames of two-key-attribution.vmd = %r, the declared %r" % (frames, TWO_KEY_FRAMES))
    if len(keys) == 2 and keys[0]["block"] == keys[1]["block"]:
        problems.append("the two interpolation blocks of two-key-attribution.vmd are **byte-for-byte identical** => "
                        "which block belongs to which key cannot be told apart")
    if parsed["morph_keys"]:
        problems.append("two-key-attribution.vmd has morph keys (%d of them) -- this copy only keeps bone keys" % len(parsed["morph_keys"]))
    if parsed["camera_keys"]:
        problems.append("two-key-attribution.vmd has camera keys (%r)" % (parsed["camera_keys"],))
    if parsed["light_keys"] or parsed["self_shadow_keys"]:
        problems.append("two-key-attribution.vmd has lighting / self-shadow blocks (%d / %d)"
                        % (parsed["light_keys"], parsed["self_shadow_keys"]))
    if parsed["ik_keys"]:
        problems.append("two-key-attribution.vmd has IK blocks (%d of them) -- this copy only keeps bone keys" % len(parsed["ik_keys"]))
    return problems


class ContentRichStructureTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw_pmx = read(CONTENT_PMX)
        cls.raw_vmd = read(CONTENT_VMD)
        cls.pmx = fb.pmx(cls.raw_pmx)
        cls.parsed = fb.vmd(cls.raw_vmd)

    def test_the_bytes_are_self_consistent(self):
        self.assertEqual(self.pmx["end"], self.pmx["size"], "the PMX was not read to the end")
        self.assertEqual(self.parsed["end"], self.parsed["size"], "the VMD was not read to the end")
        self.assertEqual(fb.canonical_bone_block(fb.DEFAULT_CURVES), fb.golden_default_block(),
                         "the golden bytes of the canonical interpolation block self-check do not match -- the second implementation in this file has drifted")

    def test_the_declared_structure_holds(self):
        self.assertEqual([], content_rich_problems(self.pmx, self.parsed))

    def test_the_numbers_are_printed(self):
        non_canonical = fb.non_canonical_blocks(self.parsed)
        frames = [key["frame"] for key in self.parsed["bone_keys"]]
        print("[t55] content-rich: bones %d / bone keys %d / bone names %d / frames %d..%d / "
              "non-canonical blocks %d / canonical blocks %d / interleaved runs %d"
              % (self.pmx["counts"]["bones"], len(self.parsed["bone_keys"]),
                 len({key["name"] for key in self.parsed["bone_keys"]}), min(frames), max(frames),
                 len(non_canonical), len(self.parsed["bone_keys"]) - len(non_canonical),
                 runs_of(self.parsed["bone_keys"])))

    def test_a_non_canonical_block_really_differs_from_its_canonical_form(self):
        non_canonical = fb.non_canonical_blocks(self.parsed)
        self.assertTrue(non_canonical, "not one non-canonical block -- the original-bytes tier has no carrier")
        for key in non_canonical[:5]:
            rebuilt = fb.canonical_bone_block(fb.curve_fields(key["block"]))
            self.assertNotEqual(key["block"], rebuilt, "the block of %s@%d is in fact a canonical block" % (key["name"], key["frame"]))


class DegenerateClampStructureTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pmx = fb.pmx(read(DEGENERATE_PMX))
        cls.parsed = fb.vmd(read(DEGENERATE_VMD))

    def test_the_declared_structure_holds(self):
        self.assertEqual([], degenerate_clamp_problems(self.pmx, self.parsed))

    def test_the_numbers_are_printed(self):
        for body in self.pmx["rigid_bodies"]:
            print("[t55] degenerate-clamp: rigid body %-6s shape=%d size=%r mass=%r move=%r rot=%r "
                  "friction=%r restitution=%r mode=%d"
                  % (body["name"], body["shape"], body["size"], body["mass"], body["move_damping"],
                     body["rotation_damping"], body["friction"], body["restitution"], body["mode"]))


class TwoKeyAttributionStructureTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parsed = fb.vmd(read(TWO_KEY_VMD))

    def test_the_declared_structure_holds(self):
        self.assertEqual([], two_key_problems(self.parsed))

    def test_the_carrier_model_has_this_bone_and_it_is_not_ik_driven(self):
        pmx = fb.pmx(read(TWO_KEY_MODEL))
        matches = [bone for bone in pmx["bones"] if bone["name"] == TWO_KEY_BONE]
        self.assertEqual(1, len(matches), "the carrier model has no unique %s" % TWO_KEY_BONE)
        self.assertEqual(0, matches[0]["index"], "%s is not bone[0] (the capture recipe is written against it)" % TWO_KEY_BONE)
        self.assertEqual(-1, matches[0]["parent"], "%s is not a root bone (its parent = %d)" % (TWO_KEY_BONE, matches[0]["parent"]))
        self.assertIsNone(matches[0]["ik"], "%s is itself an IK bone" % TWO_KEY_BONE)
        links = [bone["name"] for bone in pmx["bones"] if bone["ik"] is not None for _l in bone["ik"]["links"]]
        self.assertNotIn(TWO_KEY_BONE, links, "%s is in some IK chain => MMD overrides its rotation" % TWO_KEY_BONE)

    def test_the_two_keys_are_far_apart_and_the_blocks_are_canonical(self):
        keys = self.parsed["bone_keys"]
        self.assertEqual(2, len(keys))
        angle = angle_degrees(keys[1]["rotation"])
        print("[t55] two-key-attribution: block 0 = %s" % keys[0]["block"].hex())
        print("[t55] two-key-attribution: block 1 = %s" % keys[1]["block"].hex())
        print("[t55] two-key-attribution: the rotation on frame %d is %.4f°" % (keys[1]["frame"], angle))
        self.assertGreaterEqual(angle, 60.0, "the rotation of frame %d is only %.4f degrees" % (keys[1]["frame"], angle))
        for key in keys:
            self.assertEqual(fb.canonical_bone_block(fb.curve_fields(key["block"])), key["block"],
                             "the block of %s@%d is not the canonical encoding of its own four curves" % (key["name"], key["frame"]))
        self.assertNotEqual(keys[0]["block"], keys[1]["block"])


def mutated_content_vmd(drop_non_canonical=False, group_by_name=False):
    raw = read(CONTENT_VMD)
    parsed = fb.vmd(raw)
    keys = parsed["bone_keys"]
    header = raw[:parsed["bone_end"] - len(keys) * fb.VMD_BONE_STRIDE]
    tail = raw[parsed["bone_end"]:]
    records = [bytearray(key["record"]) for key in keys]
    if drop_non_canonical:
        for index, key in enumerate(keys):
            if key["block"] != fb.canonical_bone_block(fb.curve_fields(key["block"])):
                rebuilt = fb.canonical_bone_block(fb.curve_fields(key["block"]))
                records[index][fb.VMD_INTERPOLATION_OFFSET:] = rebuilt
                break
    if group_by_name:
        order = sorted(range(len(keys)), key=lambda index: (keys[index]["name"], keys[index]["frame"]))
        records = [records[index] for index in order]
    return header + b"".join(bytes(record) for record in records) + tail


class ContentRichReverseProofTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw_pmx = read(CONTENT_PMX)
        cls.pmx = fb.pmx(cls.raw_pmx)
        cls.good = fb.vmd(read(CONTENT_VMD))

    def test_the_pristine_copy_is_clean(self):
        self.assertEqual([], content_rich_problems(self.pmx, self.good), "precondition: the copy in the repository has to be clean")

    def test_reverse_proof_a_one_block_rebuilt_canonically(self):
        stolen = fb.non_canonical_blocks(self.good)[0]
        mutated_bytes = mutated_content_vmd(drop_non_canonical=True)
        self.assertNotEqual(mutated_bytes, read(CONTENT_VMD), "the copy was not modified -- this counter-evidence tested nothing")
        mutated = fb.vmd(mutated_bytes)
        counts = len(fb.non_canonical_blocks(mutated))
        self.assertEqual(CONTENT_NON_CANONICAL - 1, counts, "the non-canonical block count did not drop by 1")
        problems = content_rich_problems(self.pmx, mutated)
        self.assertTrue(problems, "one non-canonical block was swapped for a canonical one, yet the criterion did not go red -- "
                                  "the words non-canonical block say nothing")
        joined = " ".join(problems)
        print("[t55] reverse proof A (the block of %s@%d -> rebuilt canonically) is red: %s" % (stolen["name"], stolen["frame"], joined))
        self.assertIn("non-canonical interpolation block", joined)

    def test_reverse_proof_b_records_grouped_by_bone_name(self):
        mutated_bytes = mutated_content_vmd(group_by_name=True)
        self.assertNotEqual(mutated_bytes, read(CONTENT_VMD), "the copy was not modified -- this counter-evidence measured nothing")
        mutated = fb.vmd(mutated_bytes)
        self.assertEqual(mutated["size"], mutated["end"], "the reordered copy is not even complete itself")
        problems = content_rich_problems(self.pmx, mutated)
        self.assertTrue(problems, "the records were grouped by bone name, yet the criterion did not go red -- the word "
                                  "interleaved says nothing")
        joined = " ".join(problems)
        print("[t55] reverse proof B (bone runs -> the order grouped by bone name) is red: %s" % joined)


class TwoKeyAttributionReverseProofTest(unittest.TestCase):
    def test_the_pristine_copy_is_clean(self):
        self.assertEqual([], two_key_problems(fb.vmd(read(TWO_KEY_VMD))), "precondition: the copy in the repository has to be clean")

    def test_reverse_proof_c_make_the_two_blocks_equal(self):
        raw = read(TWO_KEY_VMD)
        parsed = fb.vmd(raw)
        keys = parsed["bone_keys"]
        self.assertEqual(2, len(keys))
        mutated = bytearray(raw)
        second = keys[1]["offset"] + fb.VMD_INTERPOLATION_OFFSET
        mutated[second:second + 64] = keys[0]["block"]
        self.assertNotEqual(bytes(mutated), raw, "the copy was not modified -- this counter-evidence measured nothing")
        problems = two_key_problems(fb.vmd(bytes(mutated)))
        self.assertTrue(problems, "the two blocks were made identical, yet the criterion did not go red -- the words the two "
                                  "blocks differ say nothing")
        joined = " ".join(problems)
        print("[t55] reverse proof C (the block of key 30 -> the block of key 0) is red: %s" % joined)
        self.assertIn("byte-for-byte identical", joined)


SHRINKABLE_VMD = os.path.join(FIXTURES, "shrinkable-tail.vmd")
SHRINKABLE_BONE_KEYS = 111
SHRINKABLE_LAST_FRAME = 620
SHRINKABLE_KEYS_AT_LAST_FRAME = ["センター", "頭"]
SHRINKABLE_MORPH_FRAME = 615
SHRINKABLE_IK_FRAMES = [0, 300, 610]
SHRINKABLE_NON_CANONICAL = 99
SHRINKABLE_RAW_NAME_FRAMES = [605, 608]
SHRINKABLE_TRACKS = 13
SHRINKABLE_CARRIER_PMX = os.path.join(FIXTURES, "content-rich.pmx")


def tail_range_after_deleting_the_last_frame(parsed):
    frames = [key["frame"] for key in parsed["bone_keys"]]
    before = max(frames) if frames else 0
    others = ([key["frame"] for key in parsed["morph_keys"]] + [key["frame"] for key in parsed["ik_keys"]]
              + list(parsed["camera_keys"]))
    remaining = [frame for frame in frames if frame != before] + others
    return before, (max(remaining) if remaining else 0)


def shrinkable_tail_problems(parsed):
    problems = []
    if parsed["end"] != parsed["size"]:
        problems.append("shrinkable-tail.vmd was not read to the end (%d/%d bytes)" % (parsed["end"], parsed["size"]))
    keys = parsed["bone_keys"]
    if len(keys) != SHRINKABLE_BONE_KEYS:
        problems.append("the bone key count of shrinkable-tail.vmd = %d, the declared %d" % (len(keys), SHRINKABLE_BONE_KEYS))
    frames = [key["frame"] for key in keys]
    if frames != sorted(frames):
        problems.append("the bone blocks of shrinkable-tail.vmd are not laid out flat by frame number (a frame number "
                        "goes backwards)")
    if max(frames) != SHRINKABLE_LAST_FRAME or 0 not in frames:
        problems.append("the frame range of shrinkable-tail.vmd is not 0..%d (measured %d..%d)"
                        % (SHRINKABLE_LAST_FRAME, min(frames), max(frames)))
    tracks = {}
    for key in keys:
        tracks.setdefault(key["name"], []).append(key["frame"])
    if len(tracks) != SHRINKABLE_TRACKS:
        problems.append("the bone name count of shrinkable-tail.vmd = %d, the declared %d" % (len(tracks), SHRINKABLE_TRACKS))
    runs = runs_of(keys)
    if runs <= len(tracks):
        problems.append("the records of shrinkable-tail.vmd are not interleaved: %d runs of the same bone name <= %d tracks"
                        % (runs, len(tracks)))

    non_canonical = fb.non_canonical_blocks(parsed)
    if len(non_canonical) != SHRINKABLE_NON_CANONICAL:
        problems.append("the non-canonical interpolation blocks of shrinkable-tail.vmd = %d, the declared %d"
                        % (len(non_canonical), SHRINKABLE_NON_CANONICAL))
    if not non_canonical or len(non_canonical) == len(keys):
        problems.append("shrinkable-tail.vmd has only one kind of interpolation block (non-canonical %d / %d in all)"
                        % (len(non_canonical), len(keys)))

    strict_bad = []
    for key in keys:
        semantic = key["record"][:15].split(b"\x00")[0]
        try:
            semantic.decode("cp932")
        except UnicodeDecodeError:
            strict_bad.append(key["frame"])
    if sorted(strict_bad) != SHRINKABLE_RAW_NAME_FRAMES:
        problems.append("the records of shrinkable-tail.vmd whose name field is not legal CP932 are at frame %r, the declared %r"
                        % (sorted(strict_bad), SHRINKABLE_RAW_NAME_FRAMES))

    if parsed["camera_keys"] or parsed["light_keys"] or parsed["self_shadow_keys"]:
        problems.append("shrinkable-tail.vmd holds camera / lighting / self-shadow blocks: cams=%r lights=%d shadows=%d"
                        % (parsed["camera_keys"], parsed["light_keys"], parsed["self_shadow_keys"]))
    morph_frames = [key["frame"] for key in parsed["morph_keys"]]
    if morph_frames != [SHRINKABLE_MORPH_FRAME]:
        problems.append("the morph key frames of shrinkable-tail.vmd = %r, the declared [%d]"
                        % (morph_frames, SHRINKABLE_MORPH_FRAME))
    ik_frames = [key["frame"] for key in parsed["ik_keys"]]
    enabled = [entry[1] for key in parsed["ik_keys"] for entry in key["enables"]]
    if ik_frames != SHRINKABLE_IK_FRAMES or enabled != [False, True, False]:
        problems.append("the IK on-off keys of shrinkable-tail.vmd are not 0 off / 300 on / 610 off: %r %r"
                        % (ik_frames, enabled))

    before, after = tail_range_after_deleting_the_last_frame(parsed)
    if not (after < before):
        problems.append("shrinkable-tail.vmd: the live range does not get smaller (it is %d both before and after "
                        "deleting the bone keys of the last frame) -- other blocks on the last frame pin it there" % before)
    elif after != SHRINKABLE_MORPH_FRAME:
        problems.append("after the live range contracts it lands on %d, the declared new last frame (the morph block) is %d"
                        % (after, SHRINKABLE_MORPH_FRAME))
    return problems


class ShrinkableTailStructureTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = read(SHRINKABLE_VMD)
        cls.parsed = fb.vmd(cls.raw)

    def test_the_declared_structure_holds(self):
        self.assertEqual([], shrinkable_tail_problems(self.parsed))

    def test_the_numbers_are_printed(self):
        parsed = self.parsed
        before, after = tail_range_after_deleting_the_last_frame(parsed)
        non_canonical = fb.non_canonical_blocks(parsed)
        print("[t55b] shrinkable-tail: bone keys %d / bone names %d / frame range %d..%d / non-canonical blocks %d / interleaved runs %d"
              % (len(parsed["bone_keys"]), len({key["name"] for key in parsed["bone_keys"]}),
                 min(key["frame"] for key in parsed["bone_keys"]),
                 max(key["frame"] for key in parsed["bone_keys"]),
                 len(non_canonical), runs_of(parsed["bone_keys"])))
        print("[t55b] shrinkable-tail: the bone keys on the last frame %d = %r; morph key frames = %r; IK frames = %r"
              % (before, [key["name"] for key in parsed["bone_keys"] if key["frame"] == before],
                 [key["frame"] for key in parsed["morph_keys"]], [key["frame"] for key in parsed["ik_keys"]]))
        print("[t55b] shrinkable-tail: live range (before -> after deleting the last-frame bone keys) = %d -> %d" % (before, after))

    def test_the_carrier_model_owns_the_track_names(self):
        pmx = fb.pmx(read(SHRINKABLE_CARRIER_PMX))
        names = {bone["name"] for bone in pmx["bones"]}
        for key in self.parsed["bone_keys"]:
            try:
                semantic = key["record"][:15].split(b"\x00")[0].decode("cp932")
            except UnicodeDecodeError:
                continue
            self.assertIn(semantic, names,
                          "the bone name %r in shrinkable-tail.vmd is not the original name of the carrier PMX" % (semantic,))


class ShrinkableTailReverseProofTest(unittest.TestCase):
    def _with_ik_key_moved_to_the_last_frame(self):
        raw = read(SHRINKABLE_VMD)
        parsed = fb.vmd(raw)
        offset = parsed["bone_end"]
        offset += 4 + len(parsed["morph_keys"]) * fb.VMD_MORPH_STRIDE
        offset += 4 + len(parsed["camera_keys"]) * fb.VMD_CAMERA_STRIDE
        offset += 4 + parsed["light_keys"] * fb.VMD_LIGHT_STRIDE
        offset += 4 + parsed["self_shadow_keys"] * fb.VMD_SELF_SHADOW_STRIDE
        count = int.from_bytes(raw[offset:offset + 4], "little")
        offset += 4
        moved = None
        mutated = bytearray(raw)
        for _ in range(count):
            frame = int.from_bytes(raw[offset:offset + 4], "little")
            entries = int.from_bytes(raw[offset + 5:offset + 9], "little")
            if frame == SHRINKABLE_IK_FRAMES[-1]:
                moved = offset
                struct.pack_into("<I", mutated, offset, SHRINKABLE_LAST_FRAME)
            offset += 9 + entries * fb.VMD_IK_ENABLE_STRIDE
        self.assertIsNotNone(moved, "the copy has no IK record for frame %d" % SHRINKABLE_IK_FRAMES[-1])
        return raw, bytes(mutated)

    def test_the_pristine_copy_is_clean(self):
        self.assertEqual([], shrinkable_tail_problems(fb.vmd(read(SHRINKABLE_VMD))),
                         "precondition: the copy in the repository has to be clean")

    def test_reverse_proof_d_the_ik_key_back_on_the_last_frame(self):
        raw, mutated = self._with_ik_key_moved_to_the_last_frame()
        self.assertNotEqual(mutated, raw, "the copy was not modified -- this counter-evidence measured nothing")
        copy = fb.vmd(mutated)
        self.assertEqual(copy["end"], copy["size"], "the copy is not even complete itself after the change")
        before, after = tail_range_after_deleting_the_last_frame(copy)
        self.assertEqual((before, after), (SHRINKABLE_LAST_FRAME, SHRINKABLE_LAST_FRAME),
                         "the live range still contracted after the IK key was moved back to the last frame -- this "
                         "counter-evidence has no weight")
        problems = shrinkable_tail_problems(copy)
        self.assertTrue(problems, "the IK key is back on the last frame, yet the criterion did not go red -- the words the live "
                                  "range can contract say nothing")
        joined = " ".join(problems)
        print("[t55b] reverse proof D (the IK off key 610 -> 620) is red: %s" % joined)
        self.assertIn("the live range does not get smaller", joined)


if __name__ == "__main__":
    unittest.main(verbosity=2)
