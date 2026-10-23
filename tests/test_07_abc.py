#!/usr/bin/env python3
"""削过（票 05）：原来这里钉的是1 条英文句子断言（例如「Could not open file」）；措辞不是产品面（PHILOSOPHY「判据只判事实」、test-disciplines §7/§8），删了的那一半，退出码与答案里的格子留下；产品若把这句话变成答案里的 code 格或标记，理由那一半可以重新立。"""
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

MMDM = os.environ.get("MMDM_EXE") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "build", "mmdm.exe")
if os.path.dirname(os.path.abspath(__file__)) not in sys.path:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402

import ground_truth as gt  # noqa: E402

import tmp_root

OGAWA_MAGIC = b"Ogawa"
OGAWA_VERSION = b"\xff\x00\x01"

EXPECTED_SCHEMA = "mmdm-abc-selftest-expected/1"
EXPECTED_SCHEMA_MODEL = "mmdm-abc-selftest-expected/2"

def require_real_model():
    return gt.require_miku()


def run_mmdm(*argv):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace",
                          cwd=os.path.dirname(os.path.abspath(__file__)))


sha256_of = hashing.sha256_file


class AbcSelftestTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tmp_root.tmp_dir("abc")
        os.makedirs(cls.tmp, exist_ok=True)

    def setUp(self):
        self.abc = os.path.join(self.tmp, "selftest.abc")
        self.json = os.path.join(self.tmp, "expected.json")
        self.abc2 = os.path.join(self.tmp, "selftest-run2.abc")
        self.json2 = os.path.join(self.tmp, "expected-run2.json")

    def write_pair(self, abc, expected):
        p = run_mmdm("abc_selftest", "--output", abc, "--expected-file", expected)
        self.assertEqual(p.returncode, 0, "stdout=%r stderr=%r" % (p.stdout, p.stderr))
        self.assertNotIn("[FAIL]", p.stdout + p.stderr)
        return p

    def test_selftest_writes_ogawa_archive_and_expected_json(self):
        p = self.write_pair(self.abc, self.json)
        out = p.stdout + p.stderr
        self.assertIn("[OK]", out)

        self.assertTrue(os.path.isfile(self.abc), self.abc)
        size = os.path.getsize(self.abc)
        self.assertGreater(size, 1024, "abc is too small, it looks like an empty archive: %d bytes" % size)

        with open(self.abc, "rb") as fh:
            head = fh.read(8)
        self.assertEqual(head[:5], OGAWA_MAGIC, "the Ogawa magic number is wrong: %r" % head)
        self.assertEqual(head[5:8], OGAWA_VERSION, "the Ogawa version header is wrong: %r" % head)

        with open(self.json, "r", encoding="utf-8") as fh:
            exp = json.load(fh)
        self.assertEqual(exp["schema"], EXPECTED_SCHEMA)

    def test_two_runs_are_bit_identical(self):
        self.write_pair(self.abc, self.json)
        self.write_pair(self.abc2, self.json2)
        self.assertEqual(sha256_of(self.abc), sha256_of(self.abc2), "the two ABCs written are not bit for bit identical")
        self.assertEqual(sha256_of(self.json), sha256_of(self.json2), "the two JSON files written are not bit for bit identical")

    def test_expected_json_matches_abc_parameters(self):
        self.write_pair(self.abc, self.json)
        with open(self.json, "r", encoding="utf-8") as fh:
            exp = json.load(fh)

        self.assertEqual(exp["fps"], 30)
        self.assertGreaterEqual(exp["frame_count"], 3)

        frames = exp["frames"]
        self.assertEqual(len(frames), exp["frame_count"], "the frame count in the JSON does not match frame_count")
        self.assertEqual([f["frame"] for f in frames], list(range(exp["frame_count"])))

        n_verts = exp["vertex_count"]
        self.assertEqual(len(exp["abc_vertices_frame0"]), n_verts)
        for f in frames:
            self.assertEqual(len(f["blender_vertices"]), n_verts,
                             "the vertex count of frame %s disagrees with vertex_count" % f["frame"])

        counts = exp["face_vertex_counts"]
        self.assertEqual(len(exp["face_indices"]), sum(counts), "the total number of face indices does not match face_vertex_counts")
        self.assertTrue(all(c >= 3 for c in counts), counts)
        self.assertTrue(all(0 <= i < n_verts for i in exp["face_indices"]), "a face index is out of range")
        self.assertGreaterEqual(len(counts), 12, "the self-check mesh should be a closed solid (dozens of vertices / a dozen faces)")

        abc_faces = exp["abc_face_indices"]
        self.assertEqual(len(abc_faces), len(exp["face_indices"]))
        self.assertEqual(abc_faces, exp["face_indices"],
                         "abc_face_indices no longer equals the internal face order: has the winding rule been changed? (if it really changed, the measured number in abc_file.h and the A/B on the Blender side have to change with it)")

        edges = {}
        off = 0
        for c in counts:
            face = exp["face_indices"][off:off + c]
            off += c
            for i in range(c):
                a, b = face[i], face[(i + 1) % c]
                edges[(a, b)] = edges.get((a, b), 0) + 1
        for (a, b), n in edges.items():
            self.assertEqual(n, 1, "the directed edge (%d, %d) appears %d times" % (a, b, n))
            self.assertIn((b, a), edges, "the edge (%d, %d) has no matching reverse edge, the mesh is not closed" % (a, b))

    def test_coordinate_rule_is_x_y_minus_z_then_blender_x_negz_y(self):
        self.write_pair(self.abc, self.json)
        with open(self.json, "r", encoding="utf-8") as fh:
            exp = json.load(fh)
        abc = exp["abc_vertices_frame0"]
        blender = exp["frames"][0]["blender_vertices"]
        self.assertEqual(len(abc), len(blender))

        worst = max(max(abs(b[0] - a[0]), abs(b[1] + a[2]), abs(b[2] - a[1]))
                    for a, b in zip(abc, blender))
        self.assertLessEqual(worst, 1e-6, "the expected Blender vertex is not (abc.x, -abc.z, abc.y): %g" % worst)

        self.assertGreater(max(abs(a[2]) for a in abc), 1e-3)
        self.assertGreater(max(abs(a[1]) for a in abc), 1e-3)
        z_span = max(abs(f["blender_vertices"][i][1]) for f in exp["frames"] for i in range(len(blender)))
        self.assertGreater(z_span, 1e-3)

    def test_unwritable_output_fails_loudly(self):
        bad = os.path.join(self.tmp, "no-such-dir", "x.abc")
        p = run_mmdm("abc_selftest", "--output", bad, "--expected-file", self.json)
        self.assertNotEqual(p.returncode, 0)
        out = p.stdout + p.stderr
        self.assertIn("[FAIL]", out)
        self.assertFalse(os.path.exists(bad), "on failure it must not leave a half-written archive behind")

    def test_missing_required_parameter_fails(self):
        p = run_mmdm("abc_selftest", "--output", self.abc)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("--expected-file", p.stdout + p.stderr)


class RealModelRestPoseTest(unittest.TestCase):
    def test_model_rest_pose_abc_and_expected_json(self):
        sample = require_real_model()
        tmp = tempfile.mkdtemp(prefix="mmdm-abc-model-")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        abc = os.path.join(tmp, "rest.abc")
        exp_path = os.path.join(tmp, "rest.json")
        p = run_mmdm("abc_selftest", "--output", abc, "--expected-file", exp_path, "--model", sample)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        with open(exp_path, "rb") as fh:
            raw = fh.read()
        exp = json.loads(raw.decode("utf-8"))

        self.assertEqual(exp["schema"], EXPECTED_SCHEMA_MODEL)
        self.assertEqual(exp["source_model"], sample)
        self.assertEqual(exp["fps"], 30)
        self.assertEqual(exp["frame_count"], 1)
        self.assertEqual(len(exp["frames"]), 1)
        self.assertEqual([f["frame"] for f in exp["frames"]], [0])

        verts = exp["frames"][0]["blender_vertices"]
        counts = exp["face_vertex_counts"]
        self.assertEqual(len(exp["blender_normals"]), len(verts))
        self.assertEqual(exp["vertex_count"], len(verts))
        self.assertGreater(len(verts), 1000, "the real model should be a mesh of some scale")
        self.assertGreater(len(counts), 1000)
        self.assertEqual(exp["abc_face_indices"], exp["face_indices"])
        self.assertEqual(counts, [3] * len(counts), "the faces of the PMX are all triangles")
        self.assertLessEqual(max(exp["face_indices"]), len(verts) - 1)

        norms = exp["blender_normals"]
        lens = [math.sqrt(sum(c * c for c in n)) for n in norms]
        outside = [i for i, L in enumerate(lens) if not 0.9 <= L <= 1.1]
        self.assertEqual(outside[:5], [], "%d normals have a crazy length (the first few: %s)" % (len(outside), outside[:5]))
        near_unit = sum(1 for L in lens if abs(L - 1.0) <= 1e-2)
        self.assertGreaterEqual(near_unit, 0.99 * len(lens),
                                "only %d/%d normals are within 1+/-1e-2 (min %.6f, max %.6f)"
                                % (near_unit, len(lens), min(lens), max(lens)))
        distinct = {(round(n[0], 4), round(n[1], 4), round(n[2], 4)) for n in norms}
        self.assertGreater(len(distinct), 1000, "if all the normals are the same, the winding criterion on the Blender side has no discriminating power")

        with open(abc, "rb") as fh:
            head = fh.read(8)
            size = os.path.getsize(abc)
        self.assertEqual(head[:5], OGAWA_MAGIC)
        self.assertEqual(head[5:8], OGAWA_VERSION)
        self.assertGreater(size, 10000, "the ABC of the real model should not be this small")


if __name__ == "__main__":
    unittest.main(verbosity=2)
