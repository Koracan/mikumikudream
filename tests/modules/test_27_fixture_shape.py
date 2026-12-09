#!/usr/bin/env python3
# SELF-TEST-MODULE: assets/fixtures -- the declared shape of every fixture
import os
import struct
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
if TESTS not in sys.path:
    sys.path.insert(0, TESTS)

import fixture_bytes as fb  # noqa: E402

CONTENT_PMX = os.path.join(FIXTURES, "content-rich.pmx")
CONTENT_VMD = os.path.join(FIXTURES, "content-rich.vmd")

CONTENT_BONES = 16
CONTENT_BONE_KEYS = 119
CONTENT_PATH_LAST_FRAME = 620
CONTENT_NON_CANONICAL = 107
CONTENT_TRACKS = 12
CONTENT_MORPH_BONE = "テスト押上"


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

SHRINKABLE_VMD = os.path.join(FIXTURES, "shrinkable-tail.vmd")
SHRINKABLE_BONE_KEYS = 111
SHRINKABLE_LAST_FRAME = 620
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
