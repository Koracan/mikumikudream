#!/usr/bin/env python3
import importlib.util
import json
import os
import subprocess
import sys
import unittest

import tmp_root

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
TMP = tmp_root.tmp_dir("t03-inspect")
if os.path.dirname(os.path.abspath(__file__)) not in sys.path:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ground_truth as gt  # noqa: E402

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
STRICT_PARSER = os.path.join(ROOT, "tools", "pmx_strict_parser.py")


def load_strict_parser():
    spec = importlib.util.spec_from_file_location("mmdm_strict_pmx_t03inspect", STRICT_PARSER)
    module = importlib.util.module_from_spec(spec)
    sys.modules["mmdm_strict_pmx_t03inspect"] = module
    spec.loader.exec_module(module)
    return module


def run_mmdm(*argv, timeout=300):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=os.path.dirname(os.path.abspath(__file__)))


def write_temp(name, data):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    with open(path, "wb") as handle:
        handle.write(data)
    return path


class ModelInspectTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model_path = gt.require_miku()
        cls.strict = load_strict_parser()
        cls.process = run_mmdm("inspect", "--model", cls.model_path, "--format", "json")
        cls.stdout = cls.process.stdout
        cls.parsed = json.loads(cls.stdout)
        cls.model = cls.parsed["models"][0]
        with open(cls.model_path, "rb") as handle:
            cls.raw = handle.read()
        cls.independent = cls.strict.parse(cls.raw, os.path.basename(cls.model_path))

    def test_json_output_is_machine_readable(self):
        self.assertEqual(self.process.returncode, 0, "stderr=%r" % self.process.stderr)
        self.assertTrue(self.stdout.lstrip().startswith("{"))
        self.assertEqual(self.parsed["schema"], "mmdm.inspect/1")
        self.assertEqual(len(self.parsed["models"]), 1)

    def test_counts_match_the_independent_strict_parser(self):
        strict = self.independent
        self.assertEqual([], strict.errors, "the strict parser cannot read this model: %s" % strict.errors[:2])
        self.assertEqual(len(self.raw), strict.end, "the strict parser did not land exactly on the end of the file")
        counts = self.model["counts"]
        for ours, theirs in (("vertices", "vertices"), ("indices", "indices"),
                             ("materials", "materials"), ("textures", "textures"),
                             ("bones", "bones"), ("morphs", "morphs"),
                             ("display_frames", "frames"), ("rigid_bodies", "rigid_bodies"),
                             ("joints", "joints"), ("soft_bodies", "soft_bodies")):
            self.assertEqual(counts[ours], strict.counts[theirs], "the count %s differs between the two sides" % ours)
        self.assertEqual(self.model["format"], "PMX 2.0")

    def test_source_bytes_are_kept_for_lossless_write(self):
        self.assertEqual(self.model["source_byte_count"], len(self.raw))

    def test_rigid_body_transform_types_cover_the_three_pmx_modes(self):
        types = [body["mode_byte"] for body in self.model["rigid_bodies"]]
        self.assertEqual(sorted(set(types)), [0, 1, 2])
        self.assertNotIn("unknown", [body["mode"] for body in self.model["rigid_bodies"]])

    def test_bone_and_rigid_body_indices_are_in_range(self):
        strict = self.independent
        self.assertTrue(strict.ok, "the strict parser reported this model as unclean: %s" % strict.errors[:2])
        bones = self.model["bones"]
        for bone in bones:
            parent = bone["parent"]
            if parent >= 0:
                self.assertLess(parent, len(bones), "the parent bone of bone '%s' is out of range" % bone["name"])
            self.assertLess(bone["ik"]["target"], len(bones), "the IK target of bone '%s' is out of range" % bone["name"])
            for joint in bone["ik"]["joints"]:
                self.assertLess(joint["bone"], len(bones), "the IK chain link of bone '%s' is out of range" % bone["name"])
        bodies = self.model["rigid_bodies"]
        self.assertGreater(len(bodies), 0)
        for body in bodies:
            if body["bone"] >= 0:
                self.assertLess(body["bone"], len(bones), "the host bone of rigid body '%s' is out of range" % body["name"])
            body_bone = body["bone"]
            self.assertTrue(-1 <= body_bone < len(bones), body["name"])
        for entry in self.model["joints"]:
            for side in ("rigid_body_a", "rigid_body_b"):
                self.assertLess(entry[side], len(bodies), "the %s of joint '%s' is out of range" % (entry["name"], side))

    def test_text_format_dumps_the_scene_structure(self):
        process = run_mmdm("inspect", "--model", self.model_path)
        self.assertEqual(process.returncode, 0, "stderr=%r" % process.stderr)
        out = process.stdout
        self.assertIn("[OK] inspect", out)
        self.assertIn("bones %d" % self.model["counts"]["bones"], out)
        self.assertIn("rigid bodies %d" % self.model["counts"]["rigid_bodies"], out)
        self.assertIn("joints %d" % self.model["counts"]["joints"], out)
        self.assertIn("'全ての親'", out)
        self.assertIn("rigid_body[0]", out)
        self.assertIn("joint[0]", out)
        self.assertIn("morph '", out)

    def test_missing_file_exits_nonzero_with_fail(self):
        process = run_mmdm("inspect", "--model",
                           os.path.join(os.path.dirname(self.model_path), "does-not-exist.pmx"))
        self.assertNotEqual(process.returncode, 0)
        self.assertIn("[FAIL]", process.stderr)
        self.assertNotIn("Traceback", process.stderr)

    def test_unknown_format_is_rejected(self):
        process = run_mmdm("inspect", "--model", self.model_path, "--format", "yaml")
        self.assertNotEqual(process.returncode, 0)
        self.assertIn("[FAIL]", process.stderr + process.stdout)


class MalformedPmxTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model_path = gt.require_miku()
        with open(cls.model_path, "rb") as handle:
            cls.raw = handle.read()

    def assert_rejected(self, path, expect_text=None):
        process = run_mmdm("inspect", "--model", path)
        self.assertNotEqual(process.returncode, 0, "a corrupt input must exit non-zero: %s" % path)
        self.assertTrue(0 < process.returncode < 0xC0000000, "abnormal exit code %d (a crash?)" % process.returncode)
        self.assertIn("[FAIL]", process.stderr)
        self.assertNotIn("Traceback", process.stderr)
        if expect_text is not None:
            self.assertIn(expect_text, process.stderr + process.stdout)
        return process

    def test_truncated_to_the_first_half_is_rejected(self):
        path = write_temp("t03-truncated-half.pmx", self.raw[: len(self.raw) // 2])
        self.assert_rejected(path)

    def test_truncated_header_only_is_rejected(self):
        path = write_temp("t03-truncated-header.pmx", self.raw[:8])
        self.assert_rejected(path)

    def test_empty_file_is_rejected(self):
        path = write_temp("t03-empty.pmx", b"")
        self.assert_rejected(path)

    def test_info_length_tampered_is_rejected(self):
        broken = bytearray(self.raw)
        self.assertEqual(broken[8], 8)
        broken[8] = 7
        path = write_temp("t03-info-length-7.pmx", bytes(broken))
        self.assert_rejected(path, expect_text="info_length")

    def test_bad_signature_is_rejected(self):
        broken = bytearray(self.raw[:64])
        broken[1] = ord("X")
        path = write_temp("t03-bad-signature.pmx", bytes(broken))
        self.assert_rejected(path)

    def test_truncated_tail_keeps_nanoem_honest(self):
        path = write_temp("t03-short-tail.pmx", self.raw[:-4096])
        self.assert_rejected(path)


class FixtureManifestTest(unittest.TestCase):
    def test_fixtures_manifest_matches_inspect_counts(self):
        manifest_path = os.path.join(FIXTURES, "manifest.json")
        if not os.path.isfile(manifest_path):
            self.skipTest("skipped: fixtures not present (%s)" % manifest_path)
        with open(manifest_path, encoding="utf-8") as handle:
            manifest = json.load(handle)
        checked = 0
        for fixture in manifest.get("fixtures", []):
            if fixture.get("kind") != "pmx":
                continue
            logical = fixture["path"]
            relative = logical.split("fixtures/", 1)[-1]
            path = os.path.join(FIXTURES, *relative.split("/"))
            if not os.path.isfile(path):
                self.fail("the manifest lists %s but the file does not exist: %s" % (logical, path))
            process = run_mmdm("inspect", "--model", path, "--format", "json")
            self.assertEqual(process.returncode, 0, "%s: stderr=%r" % (logical, process.stderr))
            counts = json.loads(process.stdout)["models"][0]["counts"]
            expected = fixture["counts"]
            for key in ("vertices", "indices", "materials", "bones", "morphs", "rigid_bodies", "joints", "soft_bodies"):
                if key in expected:
                    self.assertEqual(counts[key], expected[key], "%s: %s" % (logical, key))
            if "frames" in expected:
                self.assertEqual(counts["display_frames"], expected["frames"], "%s: display frames" % logical)
            checked += 1
        self.assertGreater(checked, 0, "the manifest holds no PMX sample model at all")
        for entry in manifest.get("malformed", []):
            if entry.get("expected") != "parse-error":
                continue
            relative = entry["path"].split("fixtures/", 1)[-1]
            path = os.path.join(FIXTURES, *relative.split("/"))
            if not os.path.isfile(path):
                continue
            process = run_mmdm("inspect", "--model", path)
            self.assertNotEqual(process.returncode, 0, "%s should have been rejected" % entry["path"])
            self.assertIn("[FAIL]", process.stderr)
            self.assertTrue(0 < process.returncode < 0xC0000000)


if __name__ == "__main__":
    unittest.main(verbosity=2)
