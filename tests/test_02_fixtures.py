#!/usr/bin/env python3
import json
import os
import shutil
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402

import tmp_root

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
WORK = tmp_root.tmp_dir("t02-fixtures")
COMMITTED = os.path.join(ROOT, "assets", "fixtures")

FIXTURES = [
    "single-body-drop",
    "single-joint-pendulum",
    "chain-hang",
    "single-leg-ik",
    "append-chain",
    "collision-pair",
    "pmx21-soft-body",
]
NEW_PMX_VMD = [
    "content-rich",
    "degenerate-clamp",
    "chain-pinned",
    "chain-mode2-hang",
    "chain-mode1-hang",
]
NEW_VMD_ONLY = [
    "two-key-attribution",
    "shrinkable-tail",
]
#: 目录里**人工维护**的文本：生成器不产出它，所以"提交的树 == 刚生成的树"这条比较要跳过它
#: （它的内容由 tests/test_fixture_channel_discipline.py 与 manifest 逐条核对，不是没人管）。
HAND_MAINTAINED = ("disciplines.md",)

MALFORMED = [
    "truncated-bone.pmx",
    "bad-bone-ref.pmx",
    "width-mismatch.pmx",
    "old-soft-body-width-bug.pmx",
    "bad-vmd-counts.vmd",
]


def run_generate(out_dir):
    shutil.rmtree(out_dir, ignore_errors=True)
    proc = subprocess.run(
        [MMDM, "generate_fixtures", "--output-dir", out_dir],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def polluted_entries(fixtures_dir):
    manifest = json.loads(read_bytes(os.path.join(fixtures_dir, "manifest.json")).decode("utf-8"))
    return {entry["path"].split("assets/fixtures/", 1)[1]: entry
            for entry in manifest["fixtures"] if entry.get("pollution")}


def frozen_fixture_registry(fixtures_dir):
    registry = {}
    for name, entry in polluted_entries(fixtures_dir).items():
        pollution = entry["pollution"]
        value = pollution.get("frozen_sha256") if isinstance(pollution, dict) else ""
        registry[name] = value or ""
    return registry


def read_pmx_bones(path):
    data = read_bytes(path)
    assert data[:4] == b"PMX ", path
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
        elif skin_type == 2:
            off += bone_index_size * 4 + 16
        elif skin_type == 3:
            off += bone_index_size * 2 + 4 + 36
        elif skin_type == 4:
            off += bone_index_size * 4 + 16
        else:
            raise AssertionError("unknown skinning type %d in %s" % (skin_type, path))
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
        off += 16 + 12 + 4 + 12
        off += 1
        off += 16 + 4
        off += texture_index_size * 2 + 1
        common_toon = data[off]
        off += 1
        off += 1 if common_toon else texture_index_size
        _value, off = text(off)
        off += 4
    bone_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    bones = []
    for _ in range(bone_count):
        name, off = text(off)
        name_en, off = text(off)
        off += 12
        parent = int.from_bytes(data[off:off + bone_index_size], "little")
        off += bone_index_size
        off += 4
        flags = int.from_bytes(data[off:off + 2], "little")
        off += 2
        off += bone_index_size if (flags & 0x0001) else 12
        append_parent = -1
        if flags & (0x0100 | 0x0200):
            append_parent = int.from_bytes(data[off:off + bone_index_size], "little")
            off += bone_index_size + 4
        if flags & 0x0400:
            off += 12
        if flags & 0x0800:
            off += 24
        if flags & 0x2000:
            off += 4
        if flags & 0x0020:
            off += bone_index_size + 4 + 4
            link_count = int.from_bytes(data[off:off + 4], "little")
            off += 4
            for _ in range(link_count):
                off += bone_index_size
                has_limit = data[off]
                off += 1
                if has_limit:
                    off += 24
        bones.append({"name": name, "name_en": name_en, "parent": parent, "append_parent": append_parent})
    return bones


def read_vmd_names(path):
    data = read_bytes(path)
    off = 50
    bone_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    bones = []
    for _ in range(bone_count):
        bones.append(data[off:off + 15].split(b"\x00")[0].decode("cp932"))
        off += 111
    morph_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    morphs = []
    for _ in range(morph_count):
        morphs.append(data[off:off + 15].split(b"\x00")[0].decode("cp932"))
        off += 23
    return {"bones": bones, "morphs": morphs}


def read_vmd_tracks(path):
    data = read_bytes(path)
    assert data[:25] == b"Vocaloid Motion Data 0002", path
    off = 50
    for size in (111, 23):
        count = int.from_bytes(data[off:off + 4], "little")
        off += 4 + count * size
    camera_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    cameras = []
    for _ in range(camera_count):
        cameras.append({
            "frame": int.from_bytes(data[off:off + 4], "little"),
            "distance": struct.unpack_from("<f", data, off + 4)[0],
            "position": struct.unpack_from("<3f", data, off + 8),
            "rotation": struct.unpack_from("<3f", data, off + 20),
            "interp": bytes(data[off + 32:off + 56]),
            "fov": int.from_bytes(data[off + 56:off + 60], "little", signed=True),
        })
        off += 61
    light_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + light_count * 28
    off += 4
    ik_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    ik_keys = []
    for _ in range(ik_count):
        frame = int.from_bytes(data[off:off + 4], "little")
        visible = data[off + 4] != 0
        entries = int.from_bytes(data[off + 5:off + 9], "little")
        off += 9
        enables = []
        for _ in range(entries):
            name = data[off:off + 15].split(b"\x00")[0].decode("cp932", "replace")
            enables.append((name, data[off + 20] != 0))
            off += 21
        ik_keys.append({"frame": frame, "visible": visible, "enables": enables})
    return cameras, ik_keys, off, len(data)


class FixtureGenerationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out_a = os.path.join(WORK, "a")
        cls.out_b = os.path.join(WORK, "b")
        cls.rc_a, cls.log_a = run_generate(cls.out_a)
        cls.rc_b, cls.log_b = run_generate(cls.out_b)

    def test_operator_exits_zero_and_verifier_is_green(self):
        self.assertEqual(self.rc_a, 0, "the generate_fixtures exit code is not 0:\n" + self.log_a)
        self.assertNotIn("[FAIL]", self.log_a, "the generator's self-check reported a failure:\n" + self.log_a)
        ok_lines = [line for line in self.log_a.splitlines() if line.startswith("[OK]")]
        self.assertGreaterEqual(len(ok_lines), 15, "too few [OK] lines came out of the self-check")

    def test_every_fixture_exists_and_is_nonempty(self):
        expected = []
        for name in FIXTURES:
            expected.append(name + ".pmx")
            expected.append(name + ".vmd")
        expected.append("collision-pair.b.pmx")
        for name in NEW_PMX_VMD:
            expected.append(name + ".pmx")
            expected.append(name + ".vmd")
        for name in NEW_VMD_ONLY:
            expected.append(name + ".vmd")
        expected.extend(["manifest.json", "README.md"])
        expected.extend(os.path.join("malformed", name) for name in MALFORMED)
        for rel in expected:
            path = os.path.join(self.out_a, rel)
            self.assertTrue(os.path.isfile(path), "the artifact is missing: " + rel)
            self.assertGreater(os.path.getsize(path), 0, "the artifact is empty: " + rel)

    def test_magic_numbers(self):
        for name in FIXTURES + NEW_PMX_VMD:
            pmx = read_bytes(os.path.join(self.out_a, name + ".pmx"))
            self.assertEqual(pmx[:4], b"PMX ", "the magic number of " + name + ".pmx is wrong")
            version = int.from_bytes(pmx[4:8], "little")
            self.assertIn(version, (0x40000000, 0x40066666), "the version of " + name + ".pmx is not 2.0/2.1")
        for name in FIXTURES + NEW_PMX_VMD + NEW_VMD_ONLY:
            vmd = read_bytes(os.path.join(self.out_a, name + ".vmd"))
            self.assertEqual(vmd[:20], b"Vocaloid Motion Data", "the signature of " + name + ".vmd is wrong")
            self.assertEqual(vmd[20:25], b" 0002", name + ".vmd is not 0002")

    def test_independent_byte_verifier_accepts_every_fixture(self):
        for name in FIXTURES:
            self.assertIn("[OK] fixtures/" + name + ".pmx", self.log_a, name + ".pmx was not checked by the independent verifier")
            self.assertIn("[OK] fixtures/" + name + ".vmd", self.log_a, name + ".vmd was not checked by the independent verifier")
        self.assertIn("[OK] fixtures/collision-pair.b.pmx", self.log_a)
        for name in NEW_PMX_VMD:
            self.assertIn("[OK] fixtures/" + name + ".pmx", self.log_a, name + ".pmx was not checked by the independent verifier")
            self.assertIn("[OK] fixtures/" + name + ".vmd", self.log_a, name + ".vmd was not checked by the independent verifier")
        for name in NEW_VMD_ONLY:
            self.assertIn("[OK] fixtures/" + name + ".vmd", self.log_a, name + ".vmd was not checked by the independent verifier")

    def test_malformed_samples_are_rejected_with_a_reason(self):
        for name in MALFORMED:
            marker = "[OK] malformed/" + name + " rejected as expected:"
            line = next((l for l in self.log_a.splitlines() if l.startswith(marker)), None)
            self.assertIsNotNone(line, "the malformed sample was not rejected: " + name + "\n" + self.log_a)
            self.assertGreater(len(line.split(":", 1)[1].strip()), 5, "the rejection reason is too thin: " + line)

    def test_two_runs_are_bit_identical(self):
        self.assertEqual(self.rc_b, 0, self.log_b)
        tree_a = self._tree(self.out_a)
        tree_b = self._tree(self.out_b)
        self.assertEqual(sorted(tree_a), sorted(tree_b), "the file sets of the two generations differ")
        for rel in sorted(tree_a):
            self.assertEqual(read_bytes(os.path.join(self.out_a, rel)),
                             read_bytes(os.path.join(self.out_b, rel)),
                             "the bytes of the two generations differ: " + rel)

    def test_committed_assets_match_the_current_code(self):
        self.assertTrue(os.path.isdir(COMMITTED), "there is no assets/fixtures in the repository")
        tree_committed = [f for f in self._tree(COMMITTED) if not f.startswith(".")]
        tree_fresh = self._tree(self.out_a)
        committed_generated = [f for f in tree_committed if f not in HAND_MAINTAINED]
        self.assertEqual(sorted(committed_generated), sorted(tree_fresh),
                         "assets/fixtures and the file set just generated differ (it has to be regenerated and committed)")
        for name in HAND_MAINTAINED:
            self.assertIn(name, tree_committed, "the hand-maintained %s is missing from assets/fixtures" % name)
            self.assertNotIn(name, tree_fresh, "%s must stay hand-maintained: the generator started producing it" % name)
        frozen = frozen_fixture_registry(COMMITTED)
        registered = polluted_entries(COMMITTED)
        self.assertEqual(sorted(frozen), sorted(registered),
                         "the frozen whole list contradicts itself: the pollution entries in the manifest do not match the frozen values inside it")
        self.assertTrue(frozen, "not one frozen record in the manifest? the historical negative case must be anchored by value")
        dangling = sorted(name for name in frozen if name not in set(tree_fresh))
        self.assertEqual([], dangling, "the frozen fixtures in the registry do not exist in the artifacts at all: " + ", ".join(dangling))
        for rel in sorted(tree_fresh):
            committed_bytes = read_bytes(os.path.join(COMMITTED, rel))
            if rel in frozen:
                self.assertTrue(frozen[rel], rel + " is registered but has no frozen value (pollution.frozen_sha256 is empty)")
                self.assertEqual(frozen[rel], hashing.sha256_bytes(committed_bytes),
                                 rel + ": its bytes drifted — it is a registered historical negative case (not a "
                                       "template, its camera block holds the old byte order from before ticket 24): "
                                       "it may only be anchored on the frozen value in the registry, never "
                                       "regenerated, and its bytes never hand-edited")
                continue
            self.assertEqual(committed_bytes, read_bytes(os.path.join(self.out_a, rel)),
                             "assets/fixtures differs from what the current code generates: " + rel)

    def test_manifest_matches_the_files_it_describes(self):
        manifest = json.loads(read_bytes(os.path.join(self.out_a, "manifest.json")).decode("utf-8"))
        self.assertTrue(manifest["fixtures"], "there are no fixtures in the manifest")
        seen = set()
        for entry in manifest["fixtures"]:
            rel = entry["path"].split("assets/fixtures/", 1)[1]
            self.assertNotIn(rel, seen, "the manifest has a duplicate entry: " + rel)
            seen.add(rel)
            data = read_bytes(os.path.join(self.out_a, rel))
            self.assertEqual(hashing.sha256_bytes(data), entry["sha256"], "the sha256 of " + rel + " does not match")
            if entry.get("pollution"):
                pollution = entry["pollution"]
                value = pollution.get("frozen_sha256") if isinstance(pollution, dict) else ""
                self.assertTrue(value, rel + " registers a pollution but has no pollution.frozen_sha256")
                self.assertEqual(64, len(value), "the frozen sha256 of " + rel + " has the wrong length")
                self.assertTrue(pollution.get("note"), rel + ": its pollution does not state a reason (note is empty)")
            self.assertIn("counts", entry)
        for entry in manifest["malformed"]:
            rel = "malformed/" + entry["path"].rsplit("/", 1)[1]
            self.assertTrue(os.path.isfile(os.path.join(self.out_a, rel)), "the distorted file the manifest mentions does not exist")
            self.assertIn(entry["expected"], ("parse-error", "semantic-problem"))
            self.assertTrue(entry["observed"])

    def test_vmd_bone_names_are_the_pmx_original_names(self):
        for name in FIXTURES:
            bones = read_pmx_bones(os.path.join(self.out_a, name + ".pmx"))
            original = [b["name"] for b in bones]
            long_names = [n for n in original if len(n.encode("cp932")) > 15]
            vmd_names = read_vmd_names(os.path.join(self.out_a, name + ".vmd"))["bones"]
            self.assertTrue(vmd_names, name + ".vmd has no bone keys")
            for vmd_name in vmd_names:
                if vmd_name in original:
                    continue
                self.assertTrue(long_names, "the bone name %r of %s.vmd is not among the model's original names" % (vmd_name, name))
                self.assertTrue(
                    any(n.encode("cp932").startswith(vmd_name.encode("cp932")) for n in long_names),
                    "the bone name %r of %s.vmd is not a CP932 prefix of any original name" % (vmd_name, name))
            for bone in bones:
                if bone["name_en"] and bone["name_en"] != bone["name"]:
                    self.assertNotIn(bone["name_en"], vmd_names,
                                     "%s.vmd uses the English name %r (MMD matches on the original names, so it would drive not one bone)"
                                     % (name, bone["name_en"]))

    def test_long_bone_name_is_unreachable_from_any_vmd(self):
        bones = read_pmx_bones(os.path.join(self.out_a, "append-chain.pmx"))
        original = [b["name"] for b in bones]
        long_names = [n for n in original if len(n.encode("cp932")) > 15]
        self.assertTrue(long_names, "append-chain must hold a bone whose original name is longer than 15 bytes")
        long_name = long_names[0]
        names = read_vmd_names(os.path.join(self.out_a, "append-chain.vmd"))["bones"]
        truncated = [n for n in names if n not in original]
        self.assertEqual(len(truncated), 1, "the bone with the over-long original name should appear in the VMD only as one truncated string")
        cut = truncated[0]
        raw = cut.encode("cp932")
        self.assertLessEqual(len(raw), 15)
        self.assertTrue(long_name.encode("cp932").startswith(raw), "the truncated string must be a CP932 prefix of the original name")
        self.assertLess(len(raw), 15, "this sample deliberately puts the 15th byte in the middle of a kanji, so that character has to be dropped entirely")
        self.assertNotIn(cut, original, "the truncated name must not match any bone (so that bone is not driven by the motion)")
        driven = set(names) & set(original)
        self.assertTrue(driven, "append-chain.vmd does not drive any referencable bone")
        children = [b for b in bones if b["append_parent"] >= 0]
        self.assertTrue(children, "there is no 付与 bone in append-chain")
        for child in children:
            source = child["append_parent"]
            seen = set()
            while source >= 0 and bones[source]["append_parent"] >= 0 and source not in seen:
                seen.add(source)
                source = bones[source]["append_parent"]
            self.assertIn(bones[source]["name"], driven,
                          "the head of the append chain %r is not driven by the motion, so the whole chain will not move" % bones[source]["name"])

    def test_camera_track_has_real_keyframes(self):
        cameras, _ik, consumed, total = read_vmd_tracks(os.path.join(self.out_a, "collision-pair.vmd"))
        self.assertEqual(consumed, total, "the bytes after the camera section do not add up")
        self.assertEqual([c["frame"] for c in cameras], [0, 15, 30], "the camera frame numbers are not sparsely spread")
        self.assertTrue(any(abs(c["distance"] + 40.0) < 1e-5 for c in cameras), "there is no non-default distance -40.0")
        self.assertTrue(any(c["fov"] == 45 for c in cameras), "there is no non-default field of view 45")
        self.assertGreater(len({c["position"] for c in cameras}), 1, "the camera position does not change")
        self.assertGreater(len({c["rotation"] for c in cameras}), 1, "the camera rotation does not change")
# 64 字节插值块的规范布局（VMD 格式；同 src/io/vmd_file.cpp 的 canonical_bone_interpolation_block）
        default_block = bytes([20, 20, 107, 107] * 6)
        self.assertTrue(any(c["interp"] != default_block for c in cameras), "the camera interpolation blocks are all default values")

    def test_ik_toggle_track_in_every_vmd(self):
        cameras, ik_keys, consumed, total = read_vmd_tracks(os.path.join(self.out_a, "single-leg-ik.vmd"))
        del cameras
        self.assertEqual(consumed, total)
        self.assertEqual([k["frame"] for k in ik_keys], [0, 15, 30])
        self.assertFalse(ik_keys[0]["enables"][0][1], "the IK key at frame 0 must be off (the bake of ticket 06 has to write this shape)")
        self.assertTrue(ik_keys[1]["enables"][0][1])
        self.assertFalse(ik_keys[2]["enables"][0][1])
        for name in FIXTURES:
            _cameras, keys, consumed2, total2 = read_vmd_tracks(os.path.join(self.out_a, name + ".vmd"))
            self.assertEqual(consumed2, total2, name + ".vmd was not read through completely")
            self.assertTrue(keys, name + ".vmd has no IK toggle keys")

    def test_manifest_lists_key_frames(self):
        manifest = json.loads(read_bytes(os.path.join(self.out_a, "manifest.json")).decode("utf-8"))
        vmd = {e["path"].rsplit("/", 1)[1]: e for e in manifest["fixtures"] if e["kind"] == "vmd"}
        self.assertEqual(vmd["collision-pair.vmd"]["key_frames"]["camera"], [0, 15, 30])
        self.assertEqual(vmd["single-leg-ik.vmd"]["key_frames"]["ik"], [0, 15, 30])
        for name in FIXTURES:
            entry = vmd[name + ".vmd"]
            self.assertTrue(entry["key_frames"]["camera"], "the manifest of " + name + ".vmd records no camera frames")
            self.assertTrue(entry["key_frames"]["ik"], "the manifest of " + name + ".vmd records no IK frames")

    @staticmethod
    def _tree(root):
        found = []
        for base, _dirs, files in os.walk(root):
            for name in files:
                found.append(os.path.relpath(os.path.join(base, name), root))
                found[-1] = found[-1].replace(os.sep, "/")
        return found


STRICT_PARSER = os.path.join(ROOT, "tools", "pmx_strict_parser.py")
ALL_PMX = FIXTURES + ["collision-pair.b"] + NEW_PMX_VMD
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

    def parse_committed(self, rel):
        path = os.path.join(COMMITTED, rel)
        with open(path, "rb") as handle:
            data = handle.read()
        return data, self.strict.parse(data, rel)

    def test_every_committed_fixture_parses_strictly_to_eof(self):
        self.assertTrue(os.path.isfile(STRICT_PARSER), "the strict parser tools/pmx_strict_parser.py is missing")
        for name in ALL_PMX:
            rel = name + ".pmx"
            data, parsed = self.parse_committed(rel)
            self.assertEqual([], parsed.errors, "the strict parse of %s failed: %s" % (rel, parsed.errors[:2]))
            self.assertEqual(len(data), parsed.end,
                             "%s did not read exactly to the end of the file (read %d of %d)" % (rel, parsed.end, len(data)))
            self.assertTrue(parsed.ok, rel)

    def test_declared_width_is_the_width_every_field_is_written_with(self):
        for name in ALL_PMX:
            rel = name + ".pmx"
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

    def test_wrong_declared_width_is_rejected_negative_case(self):
        data, parsed = self.parse_committed("append-chain.pmx")
        self.assertTrue(parsed.ok, "precondition: the original file must be self-consistent")
        self.assertEqual(2, parsed.widths["vertex_index_size"])

        broken = bytearray(data)
        broken[11] = 4
        probe = self.strict.parse(bytes(broken), "append-chain.pmx@wrong-width")
        self.assertFalse(probe.ok, "a file whose declared width disagrees with the written width was accepted -- the regression assertion has lost its teeth")
        self.assertNotEqual(len(broken), probe.end, "after the misalignment it cannot still land exactly at the end of the file")

        broken1 = bytearray(data)
        broken1[11] = 1
        self.assertFalse(self.strict.parse(bytes(broken1), "append-chain.pmx@wrong-width-1").ok)

    def test_every_fixture_has_a_morph_and_an_expression_frame(self):
        for name in ALL_PMX:
            rel = name + ".pmx"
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

    def test_morphs_are_not_empty_shells_and_their_indices_are_in_range(self):
        for name in ALL_PMX:
            rel = name + ".pmx"
            _data, parsed = self.parse_committed(rel)
            morphs = parsed.extra.get("morphs", [])
            self.assertTrue(morphs, rel)
            for morph in morphs:
                self.assertGreaterEqual(
                    morph["count"], 1,
                    "the morph %r of %s has not one offset (it is an empty shell)" % (morph["name"], rel))
            for ref in parsed.refs:
                if ref.section == "morphs" and ref.field.endswith(".vertex"):
                    self.assertGreaterEqual(ref.value, 0, rel)
                    self.assertLess(ref.value, parsed.counts["vertices"],
                                    "the vertex index of the %s in %s is out of range" % (rel, ref.label))

    def test_generator_malformed_width_samples_are_rejected(self):
        for rel in ("malformed/width-mismatch.pmx", "malformed/old-soft-body-width-bug.pmx"):
            path = os.path.join(COMMITTED, rel)
            if not os.path.isfile(path):
                self.skipTest("the distorted samples are not on disk yet (run generate_fixtures first)")
            with open(path, "rb") as handle:
                data = handle.read()
            parsed = self.strict.parse(data, rel)
            self.assertFalse(parsed.ok, "%s has to be rejected by the strict parser" % rel)


if __name__ == "__main__":
    unittest.main(verbosity=2)
