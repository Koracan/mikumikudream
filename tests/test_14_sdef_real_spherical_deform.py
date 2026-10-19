#!/usr/bin/env python3
import json
import math
import os
import struct
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "sdef-skin.pmx")
MOTION = os.path.join(FIXTURES, "sdef-skin.vmd")

MODEL_SHA256 = "05b8700c788f2b61363da8e2052b09124b3fe5e1ef263563c2b9873a33a7fef4"
MOTION_SHA256 = "d8dcf289db147ac409010bdb942b1fee119efc1898e6b92c48499df28a4fb35e"
TRUTH_SOURCE = os.path.join(ROOT, "assets", "oracle", "sdef-skin", "oracle.vertices.jsonl")
TRUTH_SOURCE_SHA256 = "7f5247a7c21f0d5fb4f9d49cf2a13972e6571ab09713543bc152b7b6344065aa"

TRUTH_ABS_DELTA = [
    0.000000000e+00,
    0.000000000e+00,
    5.139748990e-05,
    2.055585757e-04,
    4.624092731e-04,
    8.217044754e-04,
    1.283297575e-03,
    1.846759108e-03,
    2.511783596e-03,
    3.277843060e-03,
    4.144499314e-03,
    5.111094369e-03,
    6.177055206e-03,
    7.341503605e-03,
    8.603772795e-03,
    9.962935168e-03,
    1.141811533e-02,
    1.296821263e-02,
    1.461217508e-02,
    1.634902718e-02,
    1.817744749e-02,
    2.009623996e-02,
    2.210398577e-02,
    2.419945870e-02,
    2.638107281e-02,
    2.864743411e-02,
    3.099700462e-02,
    3.342813912e-02,
    3.593910775e-02,
    3.852829899e-02,
    4.119384245e-02,
    4.393393811e-02,
    4.674688410e-02,
    4.963039324e-02,
    5.258280108e-02,
    5.560199595e-02,
    5.868583522e-02,
    6.183221124e-02,
    6.503904336e-02,
    6.830417738e-02,
    7.162526111e-02,
]

TOL_TRUTH = 1e-6
TOL_BDEF = 1e-6


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def dist(a, b):
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))


def unit(v):
    n = math.sqrt(sum(x * x for x in v))
    return [x / n for x in v]


def read_pmx_vertices(path):
    data = read_bytes(path)
    assert data[:4] == b"PMX ", path
    offset = 4
    (version,) = struct.unpack_from("<f", data, offset)
    del version
    offset += 4
    setting_count = data[offset]
    offset += 1
    globals_ = data[offset:offset + setting_count]
    offset += setting_count
    assert setting_count == 8, path
    additional_uv = globals_[1]
    bone_index_size = globals_[5]
    for _ in range(4):
        (length,) = struct.unpack_from("<i", data, offset)
        offset += 4 + length
    (count,) = struct.unpack_from("<i", data, offset)
    offset += 4

    def read_index(width):
        nonlocal offset
        value = int.from_bytes(data[offset:offset + width], "little", signed=(width == 4))
        offset += width
        return value

    vertices = []
    for _ in range(count):
        position = struct.unpack_from("<3f", data, offset)
        offset += 12 + 12 + 8 + 16 * additional_uv
        skin_type = data[offset]
        offset += 1
        record = {"type": skin_type, "position": position}
        if skin_type == 0:
            record["bones"] = [read_index(bone_index_size)]
            record["weights"] = [1.0]
        elif skin_type in (1, 3):
            record["bones"] = [read_index(bone_index_size), read_index(bone_index_size)]
            (w0,) = struct.unpack_from("<f", data, offset)
            offset += 4
            record["weights"] = [w0, 1.0 - w0]
            if skin_type == 3:
                record["c"] = struct.unpack_from("<3f", data, offset)
                offset += 12
                record["r0"] = struct.unpack_from("<3f", data, offset)
                offset += 12
                record["r1"] = struct.unpack_from("<3f", data, offset)
                offset += 12
        elif skin_type in (2, 4):
            record["bones"] = [read_index(bone_index_size) for _ in range(4)]
            record["weights"] = list(struct.unpack_from("<4f", data, offset))
            offset += 16
        else:
            raise AssertionError("unknown skinning type %d in %s" % (skin_type, path))
        offset += 4
        vertices.append(record)
    assert offset <= len(data), path
    return vertices


def mat_from_m(m):
    return [[m[4 * i + j] for j in range(4)] for i in range(4)]


def mat_mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def mat_inverse_rigid(g):
    rotation = [[g[i][j] for j in range(3)] for i in range(3)]
    translation = [g[i][3] for i in range(3)]
    transposed = [[rotation[j][i] for j in range(3)] for i in range(3)]
    inverse_t = [-sum(transposed[i][k] * translation[k] for k in range(3)) for i in range(3)]
    return [[transposed[i][j] for j in range(3)] + [inverse_t[i]] for i in range(3)] + [[0.0, 0.0, 0.0, 1.0]]


def transform_point(m, p):
    return tuple(sum(m[i][j] * p[j] for j in range(3)) + m[i][3] for i in range(3))


def bdef_blend(vertex, matrices, rest_matrices):
    weight_sum = sum(vertex["weights"])
    if weight_sum <= 0.0:
        return tuple(vertex["position"])
    acc = [0.0, 0.0, 0.0]
    for bone, weight in zip(vertex["bones"], vertex["weights"]):
        if weight == 0.0:
            continue
        skinning = mat_mul(matrices[bone], mat_inverse_rigid(rest_matrices[bone]))
        point = transform_point(skinning, vertex["position"])
        for k in range(3):
            acc[k] += weight * point[k]
    return tuple(acc)


class SdefRealSphericalDeformTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(MMDM):
            raise unittest.SkipTest("mmdm.exe does not exist (build it first): %s" % MMDM)
        cls._tmp = tempfile.TemporaryDirectory()
        bones_path = os.path.join(cls._tmp.name, "bones.jsonl")
        vertices_path = os.path.join(cls._tmp.name, "vertices.jsonl")
        argv = [MMDM, "dump_bones", "--model", MODEL, "--motion", MOTION,
                "--start", "0", "--end", "40", "--output", bones_path,
                "--vertices", vertices_path]
        proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if proc.returncode != 0:
            raise AssertionError("dump_bones failed: %s%s" % (proc.stdout or "", proc.stderr or ""))
        cls.our_vertices = [row["v"] for row in cls._load_rows(vertices_path)]
        cls.bones = {}
        for row in cls._load_rows(bones_path):
            cls.bones[(row["frame"], row["idx"])] = mat_from_m(row["m"])
        cls.vertex_records = read_pmx_vertices(MODEL)
        cls.rest = []
        for origin in ((0.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.5, 1.0, 0.0)):
            matrix = [[1.0 if i == j else 0.0 for j in range(4)] for i in range(4)]
            matrix[0][3], matrix[1][3], matrix[2][3] = origin
            cls.rest.append(matrix)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    @staticmethod
    def _load_rows(path):
        with open(path, "r", encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]

    def exercise_matrices(self, frame):
        return {bone: self.bones[(frame, bone)] for bone in range(len(self.rest))}


    def test_fixture_premise_is_a_bit_identical_twin_pair(self):
        for path, want in ((MODEL, MODEL_SHA256), (MOTION, MOTION_SHA256)):
            digest = hashing.sha256_bytes(read_bytes(path))
            self.assertEqual(digest, want, "%s: its sha256 changed => the truth anchors of this file no longer apply" % path)
        self.assertEqual(len(self.vertex_records), 24)
        v21, v22 = self.vertex_records[21], self.vertex_records[22]
        self.assertEqual(v21["type"], 1, "vertex 21 must be BDEF2")
        self.assertEqual(v22["type"], 3, "vertex 22 must be SDEF")
        self.assertEqual(v21["position"], v22["position"], "the rest positions of the twin vertices must be bit for bit identical")
        self.assertEqual(v21["bones"], v22["bones"], "the bones of the twin vertices must be the same")
        self.assertEqual(v21["weights"], v22["weights"], "the weights of the twin vertices must be the same")
        self.assertEqual(v21["bones"], [1, 2], "the bone pair = (腕元, 肘)")
        self.assertEqual([round(w, 6) for w in v22["weights"]], [0.5, 0.5])
        self.assertEqual([round(x, 6) for x in v22["c"]], [0.5, 1.0, 0.0], "C = the rest origin of 肘")
        want = struct.unpack("<3f", struct.pack("<3f", 0.35, 1.0, 0.0))
        self.assertEqual(v22["r0"], want, "R0 = the rest position of the vertex")
        self.assertEqual(v22["r1"], want, "R1 = the rest position of the vertex")
        self.assertEqual([record["type"] for record in self.vertex_records].count(3), 1,
                         "this sample has exactly 1 SDEF vertex (the other 23 are BDEF1/2/4)")


    def test_sdef_correction_matches_mmd_truth_anchors(self):
        truth_path = TRUTH_SOURCE
        self.assertTrue(os.path.isfile(truth_path), "the truth file is not in the repo: %s" % truth_path)
        self.assertEqual(hashing.sha256_bytes(read_bytes(truth_path)), TRUTH_SOURCE_SHA256,
                         "the truth file was changed: %s => the truth anchors of this file (TRUTH_ABS_DELTA) no longer apply" % truth_path)
        self.assertEqual(len(self.our_vertices), 41, "it must cover the frames 0..40")
        ours = [dist(row[21], row[22]) for row in self.our_vertices]
        self.assertLessEqual(ours[0], 1e-9, "at the rest frame the two formulas must have the same solution (difference 0.000e+00)")
        worst = 0.0
        worst_at = None
        for frame in range(0, 40):
            truth = TRUTH_ABS_DELTA[frame + 1]
            error = abs(ours[frame] - truth)
            if error > worst:
                worst, worst_at = error, frame
            self.assertLessEqual(
                error, TOL_TRUTH,
                "frame %d (truth vertex frame %d): |v21-v22| = %.9e, truth = %.9e, difference = %.3e > %.1e"
                % (frame, frame + 1, ours[frame], truth, error, TOL_TRUTH))
        print("frames 0..39 vs truth (displacement aligned): worst difference %.3e @ our frame %s" % (worst, worst_at))
        for frame, truth, label in ((14, 9.962935168e-03, "truth f15 = 9.963e-03"),
                                    (28, 3.852829899e-02, "truth f29 = 3.853e-02"),
                                    (39, 7.162526111e-02, "truth f40 = 7.163e-02")):
            print("  our frame %d: |v21-v22| = %.9e (%s)" % (frame, ours[frame], label))
            self.assertAlmostEqual(ours[frame], truth, delta=TOL_TRUTH,
                                   msg="our frame %d must match %s" % (frame, label))
        for frame in range(1, 40):
            self.assertGreaterEqual(ours[frame] + TOL_TRUTH, ours[frame - 1],
                                    "frame %d is smaller than frame %d => the correction runs backwards (the truth is monotonic)" % (frame, frame - 1))
        for frame, want in ((14, [0.93358, 0.35837, 0.0]), (28, [0.74314, 0.66913, 0.0]),
                            (30, [0.70711, 0.70711, 0.0])):
            elbow = [self.bones[(frame, 2)][k][3] for k in range(3)]
            pull = unit([elbow[k] - self.our_vertices[frame][22][k] for k in range(3)])
            for k in range(3):
                self.assertAlmostEqual(pull[k], want[k], delta=1e-3,
                                       msg="frame %d, component %d of the correction direction: %s vs the truth %s" % (frame, k, pull, want))


    def test_bdef2_twin_is_untouched(self):
        for frame in (14, 28, 39):
            self.assertAlmostEqual(dist(self.our_vertices[frame][21], self.our_vertices[frame][22]),
                                   TRUTH_ABS_DELTA[frame + 1], delta=TOL_TRUTH,
                                   msg="frame %d (truth vertex frame %d): |v21-v22| must land on the truth"
                                       % (frame, frame + 1))
        worst = 0.0
        worst_at = None
        for frame in range(41):
            matrices = self.exercise_matrices(frame)
            for index, vertex in enumerate(self.vertex_records):
                if vertex["type"] == 3:
                    continue
                expected = bdef_blend(vertex, matrices, self.rest)
                error = dist(expected, self.our_vertices[frame][index])
                if error > worst:
                    worst, worst_at = error, (frame, index)
                self.assertLessEqual(
                    error, TOL_BDEF,
                    "frame %d vertex %d (type=%d, the BDEF path) differs from the independent BDEF blend by %.3e > %.1e"
                    % (frame, index, vertex["type"], error, TOL_BDEF))
        print("23 non-SDEF vertices x 41 frames vs the independent BDEF implementation: worst difference %.3e @ %s" % (worst, worst_at))
        deviation = 0.0
        for frame in range(41):
            expected = bdef_blend(self.vertex_records[22], self.exercise_matrices(frame), self.rest)
            deviation = max(deviation, dist(expected, self.our_vertices[frame][22]))
        self.assertGreater(deviation, 7.0e-02,
                           "v22 took the BDEF2 semantics (its worst deviation from the independent BDEF blend is only %.3e) => SDEF is not in effect" % deviation)
        print("v22 deviates from the independent BDEF blend by at most %.3e (the magnitude of the SDEF correction in the truth = 7.2e-02)" % deviation)


if __name__ == "__main__":
    unittest.main(verbosity=2)
