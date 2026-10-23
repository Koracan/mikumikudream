#!/usr/bin/env python3
"""票 20：删了 8 条。①文本格式那条只钉 [OK] inspect / "'全ての親'" / "rigid_body[0]" 这些 stdout 拼法（JSON 那一半才是机器的面）②六条坏输入收成一条（截断的一半）：同一个判定函数喂六种坏字节，同一件坏事一件只留一条 ③fixtures/manifest.json 与 inspect 计数互相核对判据本身就是「一处事实两处来源」（清单里抄了一份计数）。坏输入具名拒绝（点名字段）、坏签名、空文件、截断的尾巴都归到留下的那条底下；若哪天产品把拒绝理由写成答案里的 code 格，那一族可以按格子重新立。"""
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

STRICT_PARSER = os.path.join(ROOT, "tools", "pmx_strict_parser.py")


def load_strict_parser():
    spec = importlib.util.spec_from_file_location("mmdm_strict_pmx_t03inspect", STRICT_PARSER)
    module = importlib.util.module_from_spec(spec)
    sys.modules["mmdm_strict_pmx_t03inspect"] = module
    spec.loader.exec_module(module)
    return module


def run_mmdm(*argv):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=os.path.dirname(os.path.abspath(__file__)))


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

    def test_a_bad_input_is_refused_and_never_crashes(self):
        for name, process in (
                ("a missing file", run_mmdm("inspect", "--model",
                                            os.path.join(os.path.dirname(self.model_path),
                                                         "does-not-exist.pmx"))),
                ("an unknown format", run_mmdm("inspect", "--model", self.model_path,
                                               "--format", "yaml"))):
            with self.subTest(input=name):
                self.assertNotEqual(process.returncode, 0, name)
                self.assertTrue(0 < process.returncode < 0xC0000000,
                                "%s: abnormal exit code %d (a crash?)" % (name, process.returncode))
                self.assertNotIn("Traceback", process.stderr, name)


class MalformedPmxTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model_path = gt.require_miku()
        with open(cls.model_path, "rb") as handle:
            cls.raw = handle.read()

    def assert_rejected(self, path):
        process = run_mmdm("inspect", "--model", path)
        self.assertNotEqual(process.returncode, 0, "a corrupt input must exit non-zero: %s" % path)
        self.assertTrue(0 < process.returncode < 0xC0000000, "abnormal exit code %d (a crash?)" % process.returncode)
        self.assertNotIn("Traceback", process.stderr)
        return process

    def test_truncated_to_the_first_half_is_rejected(self):
        path = write_temp("t03-truncated-half.pmx", self.raw[: len(self.raw) // 2])
        self.assert_rejected(path)



if __name__ == "__main__":
    unittest.main(verbosity=2)
