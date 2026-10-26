#!/usr/bin/env python3
"""票 14：删了「新生成的 manifest 遵守通道纪律」（与提交的那一份是同一件坏事，提交的那一份才是要发的）、「README 指向 disciplines.md」、「disciplines.md 的表与字节对账」三条：后两条判的是随包/仓内文本怎么写、放在哪（归 04 与文档守护），纪律本身由 manifest 的两向不变量和它的三条反证判。重新立的条件：docs/ 那张表成为机器消费的产品面。

第二轮（误咬表）：又删了 2 条（生成器日志那句、新夹具的计数）。重新立的条件：通道纪律多出一件不靠计数判的事实。

票 06（fixture-dsl）：删了 FixtureChannelDisciplineTest 里唯一跑 exe 的那一半 —— setUpClass 里那次 generate_fixtures --output-dir 与它读的那份 fresh manifest 都是「样机还能被重造」的产物，配方退场之后那条路不存在了（这条命令现在只按规格写，见 test_232 / test_233）。留下来的判据全部只读 assets/fixtures/manifest.json 这一份登记册：纪律的两向不变量、9 份历史负例的冻结值，以及 -nocam 两对、camera-only 与「没有一个 vmd 混装骨键与相机键」的字节事实。重新立的条件：登记册不再是通道纪律的唯一读源。
三条反证一条没删，读法改成对着登记册的深拷贝：每一条都先确认原样的登记册干净，再改一格，要求 invariant 红、并且红里点名那份文件。反证落在判据的输入上（登记册副本），不在产品上。
同一刀删了三个没有调用者的东西：_camera_rows、_documented_violations（它们读的是已随生成器退场的 README / disciplines 那张表）与 TICK / re 两个只为它们存在的名字，以及 NEW_FIXTURES、MMDM、WORK 三个服务那一半的常量。重新立的条件：那张表重新成为机器消费的产品面。

票 14（文本 / i18n）：删了第三条反证里那句 measures the ik segment；那一份文件被点名、problems 非空仍在判。重新立的条件：不变量把不符的那处报成一格。
"""
# SELF-TEST-MODULE: assets/fixtures/manifest.json -- the fixture channel discipline (the generator and its register)
import copy
import glob
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402

import test_02_fixtures as t02   # noqa: E402

COMMITTED = os.path.join(ROOT, "assets", "fixtures")

SEGMENT_ORDER = ("bone", "morph", "camera", "light", "ik")
OPTIONAL_SEGMENTS = ("camera", "light")
MODEL_CHANNELS = ("bone", "morph", "ik")

KNOWN_VIOLATIONS = {
    "single-body-drop.vmd": "none",
    "single-joint-pendulum.vmd": "none",
    "chain-hang.vmd": "none",
    "single-leg-ik.vmd": "ik",
    "append-chain.vmd": "none",
    "collision-pair.vmd": "none",
    "pmx21-soft-body.vmd": "none",
    "ik-toggle-on.vmd": "ik",
    "ik-toggle-off.vmd": "ik",
}


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def vmd_model_key_counts(path):
    data = read_bytes(path)
    bone_count = int.from_bytes(data[50:54], "little")
    morph_count = int.from_bytes(data[54 + bone_count * 111:58 + bone_count * 111], "little")
    return bone_count, morph_count


def sha256_of(path):
    return hashing.sha256_bytes(read_bytes(path))


def load_json(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def vmd_entries(manifest):
    return {entry["path"].rsplit("/", 1)[1]: entry
            for entry in manifest.get("fixtures", []) if entry.get("kind") == "vmd"}


def pollution_record(entry):
    pollution = entry.get("pollution", "")
    return pollution if isinstance(pollution, dict) else {}


def frozen_registry(manifest):
    return {name: pollution_record(entry).get("frozen_sha256", "")
            for name, entry in vmd_entries(manifest).items() if entry.get("pollution")}


def channel_problems(manifest):
    problems = []
    registered = set()
    for name, entry in sorted(vmd_entries(manifest).items()):
        kind = entry.get("vmd_kind")
        tracks = list(entry.get("tracks", []))
        measures = entry.get("measures", "none")
        pollution = entry.get("pollution", "")
        known = KNOWN_VIOLATIONS.get(name)
        frozen_sha = pollution_record(entry).get("frozen_sha256", "")

        unknown = [segment for segment in tracks if segment not in SEGMENT_ORDER]
        if unknown:
            problems.append("%s carries segments in tracks that are not known: %r" % (name, unknown))
        elif tracks != sorted(tracks, key=SEGMENT_ORDER.index):
            problems.append("%s tracks are not in the file order: %r" % (name, tracks))

        if kind == "model_motion":
            bad = [segment for segment in tracks if segment in OPTIONAL_SEGMENTS]
            if bad and known is None:
                problems.append(
                    "%s declares itself a model motion (vmd_kind=model_motion) yet carries the %s segment -- a camera "
                    "motion and a model motion are two different files in MMD (a model motion with camera "
                    "frames is unreasonable either way); and a non-empty camera segment keeps MMD from "
                    "reading the segments behind it" % (name, "/".join(bad)))
            if not any(segment in ("bone", "morph") for segment in tracks):
                problems.append("%s declares itself a model motion, but both the bone keys and the morph keys are empty (the declaration does not match the content)" % name)
        elif kind == "camera_motion":
            bad = [segment for segment in tracks if segment in MODEL_CHANNELS]
            if bad:
                problems.append(
                    "%s declares itself a camera motion (vmd_kind=camera_motion) yet carries the model channel %s -- a "
                    "camera motion may not have bone/morph/IK segments (that is the content of a model motion)" % (name, "/".join(bad)))
            if "camera" not in tracks:
                problems.append("%s declares itself a camera motion, but has not a single camera key (the declaration does not match the content)" % name)
        else:
            problems.append("the vmd_kind of %s is not one of the known kinds: %r" % (name, kind))

        if measures != "none":
            if measures not in tracks:
                problems.append("%s declares it measures the %s segment, but tracks has no such segment (the declaration does not match the content)"
                                % (name, measures))
            elif measures in SEGMENT_ORDER:
                before = [segment for segment in SEGMENT_ORDER
                          if SEGMENT_ORDER.index(segment) < SEGMENT_ORDER.index(measures)
                          and segment in OPTIONAL_SEGMENTS and segment in tracks]
                if before and known is None:
                    problems.append(
                        "%s declares it measures the %s segment, but it has a **non-empty %s segment** in front of it -- "
                        "the real MMD will not read it, so not-read would masquerade as different-semantics"
                        % (name, measures, "/".join(before)))

        if pollution:
            registered.add(name)
            if known is None:
                problems.append("%s carries a pollution record, but it is not in the known violations list -- a new fixture may not "
                                "use that escape door (either fix the fixture or have a human add it explicitly to KNOWN_VIOLATIONS)" % name)
            elif known != measures:
                problems.append("the pollution record of %s does not agree with the list: the manifest declares measures=%s, "
                                "the list records %s" % (name, measures, known))
            if not frozen_sha:
                problems.append("%s registers a pollution but has **no frozen value** (pollution.frozen_sha256 is empty) -- a "
                                "historical negative case must be anchored by value, otherwise a byte drift is not caught (ticket 26)" % name)

    missing = sorted(set(KNOWN_VIOLATIONS) - registered)
    if missing:
        problems.append("the files registered as known violations have no pollution record in the manifest: %s"
                        % ", ".join(missing))
    return problems


def vmd_layout(data):
    off = 50
    bone_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + bone_count * 111
    morph_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + morph_count * 23

    camera_count_offset = off
    camera_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    camera_start = off
    off += camera_count * 61
    camera_end = off

    light_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + light_count * 28
    shadow_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + shadow_count * 1
    ik_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    enable_offsets = []
    for _ in range(ik_count):
        off += 4 + 1
        entries = int.from_bytes(data[off:off + 4], "little")
        off += 4
        for _ in range(entries):
            enable_offsets.append(off + 20)
            off += 21
    return {
        "bone_count": bone_count,
        "morph_count": morph_count,
        "camera_count_offset": camera_count_offset,
        "camera_count": camera_count,
        "camera_start": camera_start,
        "camera_end": camera_end,
        "light_count": light_count,
        "shadow_count": shadow_count,
        "ik_count": ik_count,
        "ik_enable_offsets": enable_offsets,
        "end": off,
        "total": len(data),
    }

class FixtureChannelDisciplineTest(unittest.TestCase):
    """射程：assets/fixtures/manifest.json 这一份登记册（只读：不跑 exe、不重造任何样机、不读 src/）
    —— vmd 条目的类与段是否自洽（模型动作不许带相机/光照段、相机动作不许带模型通道、声明的段必须
    真的在 tracks 里）、9 份历史负例的 pollution.frozen_sha256 与冻结的字节是否相等，以及 -nocam 两对、
    camera-only 与「没有一个 vmd 混装骨键与相机键」的字节事实。它判不到「规格写出来的动作」：那一半在
    DSL 那侧，由 test_232 / test_233 判。重新立的条件：登记册不再是通道纪律的唯一读源。"""

    @classmethod
    def setUpClass(cls):
        cls.committed_manifest = load_json(os.path.join(COMMITTED, "manifest.json"))

    def entry(self, manifest, name):
        for entry in manifest["fixtures"]:
            if entry["path"].endswith("/" + name):
                return entry
        self.fail("the registry has no " + name)

    def mutated(self, mutate):
        """反证只改登记册的一份深拷贝：仓里那份 manifest 与任何一个样机字节都不动。"""
        manifest = copy.deepcopy(self.committed_manifest)
        self.assertEqual([], channel_problems(manifest), "precondition: the untouced registry has to be clean")
        mutate(manifest)
        return channel_problems(manifest)

    def test_committed_manifest_obeys_the_channel_discipline(self):
        self.assertEqual([], channel_problems(self.committed_manifest))
        print("[INFO] registry: %d vmd entries obey the channel discipline, %d of them registered historical "
              "negatives" % (len(vmd_entries(self.committed_manifest)), len(frozen_registry(self.committed_manifest))))

    def test_counter_evidence_a_camera_key_added_to_a_model_motion(self):
        target = "ik-toggle-off-nocam.vmd"

        def add_one_camera_key(manifest):
            entry = self.entry(manifest, target)
            self.assertEqual(["bone", "ik"], entry["tracks"],
                             "precondition: the -nocam motion carries no camera segment")
            entry["tracks"] = ["bone", "camera", "ik"]
            entry["counts"]["camera_keys"] = 1
            entry["key_frames"]["camera"] = [0]

        problems = self.mutated(add_one_camera_key)
        self.assertTrue(problems, "a camera section was added to the model motion and the criterion did not go red -- "
                                  "this invariant is empty")
        joined = " ".join(problems)
        self.assertIn(target, joined, "the red does not name the file whose declaration went wrong: " + joined)
        self.assertIn("model_motion", joined, "the red does not say why a model motion may not carry camera keys: " + joined)
        print("[INFO] counter-evidence 1: one camera key added to %s -> %d red line(s): %s"
              % (target, len(problems), problems[0]))

    def test_counter_evidence_a_camera_motion_that_carries_a_model_channel(self):
        target = "camera-only.vmd"

        def add_one_bone_key(manifest):
            entry = self.entry(manifest, target)
            self.assertEqual("camera_motion", entry["vmd_kind"], "precondition: %s is a camera motion" % target)
            entry["tracks"] = ["bone"] + list(entry["tracks"])
            entry["counts"]["bone_keys"] = 1

        problems = self.mutated(add_one_bone_key)
        self.assertTrue(problems, "a model channel was added to the camera motion and the criterion did not go red -- "
                                  "this invariant is empty")
        joined = " ".join(problems)
        self.assertIn(target, joined, "the red does not name the file whose declaration went wrong: " + joined)
        self.assertIn("camera_motion", joined, "the red does not say why a camera motion may not carry bone keys: " + joined)
        print("[INFO] counter-evidence 2: one bone key added to %s -> %d red line(s): %s"
              % (target, len(problems), problems[0]))

    def test_counter_evidence_a_declared_segment_that_the_bytes_do_not_carry(self):
        target = "single-leg-ik.vmd"

        def drop_the_segment_it_declares_it_measures(manifest):
            entry = self.entry(manifest, target)
            self.assertEqual("ik", entry["measures"], "precondition: %s declares it measures the ik segment" % target)
            entry["tracks"] = ["bone"]

        problems = self.mutated(drop_the_segment_it_declares_it_measures)
        self.assertTrue(problems, "a declaration that names a segment the motion does not carry stayed green -- "
                                  "this invariant is empty")
        joined = " ".join(problems)
        self.assertIn(target, joined, "the red does not name the file whose declaration went wrong: " + joined)
        print("[INFO] counter-evidence 3: %s declares the ik segment and carries only bone -> %d red line(s): %s"
              % (target, len(problems), problems[0]))

    def test_known_violations_are_exactly_the_frozen_nine(self):
        entries = vmd_entries(self.committed_manifest)
        registered = {name for name, entry in entries.items() if entry.get("pollution")}
        self.assertEqual(set(KNOWN_VIOLATIONS), registered)
        frozen = frozen_registry(self.committed_manifest)
        self.assertEqual(sorted(KNOWN_VIOLATIONS), sorted(frozen), "a frozen registration has to carry the frozen value entry by entry")
        for name in sorted(KNOWN_VIOLATIONS):
            entry = entries[name]
            self.assertEqual("model_motion", entry["vmd_kind"], name)
            self.assertIn("camera", entry["tracks"], name + " must still carry the camera segment (the bytes are frozen)")
            self.assertNotIn("light", entry["tracks"], name)
            self.assertEqual(KNOWN_VIOLATIONS[name], entry["measures"], name)
            self.assertEqual(64, len(frozen[name]), name + " has the wrong frozen sha256 length")
            self.assertTrue(pollution_record(entry).get("note"), name + " has no reason written in its pollution record")


    def test_camera_section_is_the_only_difference_for_the_nocam_pairs(self):
        for enabled in ("on", "off"):
            with_camera = read_bytes(os.path.join(COMMITTED, "ik-toggle-%s.vmd" % enabled))
            without = read_bytes(os.path.join(COMMITTED, "ik-toggle-%s-nocam.vmd" % enabled))
            a, b = vmd_layout(with_camera), vmd_layout(without)
            self.assertEqual(3, a["camera_count"])
            self.assertEqual(0, b["camera_count"])
            self.assertEqual(a["camera_count_offset"], b["camera_count_offset"],
                             "the layout before the camera section has to agree")
            prefix = a["camera_count_offset"]
            self.assertEqual(with_camera[:prefix], without[:prefix],
                             "the prefix (header + bone keys + morph keys) has to be byte-for-byte identical")
            self.assertEqual(with_camera[a["camera_end"]:], without[b["camera_end"]:],
                             "the suffix after the camera section (light/shadow/ik) has to be byte-for-byte identical")
            self.assertEqual(183, a["camera_end"] - a["camera_start"], "the difference has to be exactly the 3 camera keys")
            self.assertEqual(183, len(with_camera) - len(without))
            self.assertEqual(3, int.from_bytes(with_camera[prefix:prefix + 4], "little"))
            self.assertEqual(0, int.from_bytes(without[prefix:prefix + 4], "little"))

    def test_nocam_pair_differs_only_in_the_ik_enable_bits(self):
        on = read_bytes(os.path.join(COMMITTED, "ik-toggle-on-nocam.vmd"))
        off = read_bytes(os.path.join(COMMITTED, "ik-toggle-off-nocam.vmd"))
        self.assertEqual(len(on), len(off), "the two -nocam files have to have the same length")
        layout = vmd_layout(on)
        self.assertEqual(3, layout["ik_count"])
        self.assertEqual(layout["total"], layout["end"], "the VMD has to be read to the end")
        diffs = [index for index in range(len(on)) if on[index] != off[index]]
        self.assertEqual(layout["ik_enable_offsets"], diffs,
                         "the difference must land **only** on the enabled byte of the IK section")
        for index in diffs:
            self.assertEqual(1, on[index], "the IK bit of the on copy has to be 1")
            self.assertEqual(0, off[index], "the IK bit of the off copy has to be 0")

    def test_camera_only_fixture_carries_the_real_camera_keys(self):
        path = os.path.join(COMMITTED, "camera-only.vmd")
        cameras, ik_keys, consumed, total = t02.read_vmd_tracks(path)
        self.assertEqual(consumed, total, "the bytes after the camera section do not line up (the VMD was not read to the end)")
        self.assertEqual([], ik_keys, "a camera motion should hold no IK section")
        self.assertEqual([0, 15, 30], [camera["frame"] for camera in cameras], "the camera frame numbers are not a sparse distribution")
        self.assertTrue(any(abs(camera["distance"] + 40.0) < 1e-5 for camera in cameras),
                        "there is no non-default distance -40")
        self.assertTrue(any(camera["fov"] == 45 for camera in cameras), "there is no non-default field of view 45")
        self.assertGreater(len({camera["position"] for camera in cameras}), 1, "the camera position did not change")
        self.assertGreater(len({camera["rotation"] for camera in cameras}), 1, "the camera rotation did not change")
        default_block = bytes([20, 20, 107, 107] * 6)
        self.assertTrue(any(camera["interp"] != default_block for camera in cameras),
                        "the camera interpolation block is all default values")


    def test_no_vmd_mixes_bone_keys_with_camera_keys(self):
        paths = sorted(glob.glob(os.path.join(COMMITTED, "*.vmd")))
        self.assertGreaterEqual(len(paths), 17)
        for path in paths:
            name = os.path.basename(path)
            cameras, ik_keys, consumed, total = t02.read_vmd_tracks(path)
            self.assertEqual(consumed, total, name + " was not read to the end")
            bone_keys, morph_keys = vmd_model_key_counts(path)
            has_model = bone_keys > 0 or morph_keys > 0
            if not cameras:
                continue
            if has_model:
                self.assertIn(name, KNOWN_VIOLATIONS,
                              "%s is a **new** mix: a model motion (with bone keys / morph keys) carries camera frames. The MMD "
                              "convention is that a camera motion is a file of its own; the spec side refuses to "
                              "write such a motion (see test_232 / test_233)." % name)
            else:
                self.assertNotIn(name, KNOWN_VIOLATIONS, name + " no longer mixes anything, please delete it from the list")
                self.assertEqual(0, bone_keys, name)
                self.assertEqual(0, morph_keys, name)
                self.assertEqual([], ik_keys, name + " is a camera motion and must not carry an IK segment")

    def test_existing_camera_mixing_fixtures_are_byte_frozen(self):
        frozen = frozen_registry(self.committed_manifest)
        self.assertEqual(sorted(KNOWN_VIOLATIONS), sorted(frozen))
        for name, expected in sorted(frozen.items()):
            self.assertEqual(expected, sha256_of(os.path.join(COMMITTED, name)),
                             name + " bytes changed -- it is a finalized historical negative case (not a template), it is only registered, never remade")


if __name__ == "__main__":
    unittest.main(verbosity=2)
