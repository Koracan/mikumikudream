import json
import math
import os
import subprocess
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(REPO_ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(REPO_ROOT, "assets", "fixtures")
TMP = os.path.join(os.path.dirname(os.path.abspath(MMDM)), "test-tmp")

CHAIN = os.path.join(FIXTURES, "chain-hang.pmx")
CHAIN_VMD = os.path.join(FIXTURES, "chain-hang.vmd")
APPEND = os.path.join(FIXTURES, "append-chain.pmx")
APPEND_VMD = os.path.join(FIXTURES, "append-chain.vmd")
DROP = os.path.join(FIXTURES, "single-body-drop.pmx")
PAIR = os.path.join(FIXTURES, "collision-pair.pmx")
PAIR_B = os.path.join(FIXTURES, "collision-pair.b.pmx")

FRAMES = 30
QUAT_Y90 = (0.0, 0.7071067811865476, 0.0, 0.7071067811865476)
ROT_Y90 = ((0.0, 0.0, 1.0), (0.0, 1.0, 0.0), (-1.0, 0.0, 0.0))


def run_mmdm(*args, **kwargs):
    os.makedirs(TMP, exist_ok=True)
    return subprocess.run([MMDM, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=TMP,
                          encoding="utf-8", errors="replace", timeout=kwargs.pop("timeout", 900))


def physics_probe(tag, *args):
    out = os.path.join(TMP, "t05it-%s.json" % tag)
    if os.path.exists(out):
        os.remove(out)
    proc = run_mmdm("physics_probe", *args, "--output", out)
    data = None
    if os.path.exists(out):
        with open(out, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def eval_probe(tag, *args):
    out = os.path.join(TMP, "t05it-%s.json" % tag)
    dump = os.path.join(TMP, "t05it-%s.jsonl" % tag)
    for path in (out, dump):
        if os.path.exists(path):
            os.remove(path)
    proc = run_mmdm("eval_probe", *args, "--output", out, "--dump_frames", dump)
    data = None
    rows = []
    if os.path.exists(out):
        with open(out, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    if os.path.exists(dump):
        with open(dump, "r", encoding="utf-8") as handle:
            rows = [json.loads(line) for line in handle if line.strip()]
    return proc, data, rows


def inspect_model(path):
    proc = run_mmdm("inspect", "--model", path, "--format", "json")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    return json.loads(proc.stdout)


def apply_rotation(rotation, vector):
    return tuple(sum(rotation[r][c] * vector[c] for c in range(3)) for r in range(3))


def apply_transform(rotation, translation, vector):
    rotated = apply_rotation(rotation, vector)
    return (rotated[0] + translation[0], rotated[1] + translation[1], rotated[2] + translation[2])


def translation_of(matrix):
    return (matrix[3], matrix[7], matrix[11])


def basis_of(matrix):
    return ((matrix[0], matrix[1], matrix[2]), (matrix[4], matrix[5], matrix[6]), (matrix[8], matrix[9], matrix[10]))


def multiply_rotation(rotation, basis):
    return tuple(tuple(sum(rotation[r][k] * basis[k][c] for k in range(3)) for c in range(3)) for r in range(3))


def distance(a, b):
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))


def body_slice(data, model_index, frames_key="frames"):
    count = len([b for b in data["rigid_bodies"] if b["model"] == model_index])
    offset = len([b for b in data["rigid_bodies"] if b["model"] < model_index])
    return [frame["bodies"][offset:offset + count] for frame in data[frames_key]]


def dump_slice(rows, instance):
    out = []
    for row in rows:
        if row["instance"] != instance:
            continue
        out.append((row["frame"], json.dumps(row["bones"]), json.dumps(row["vertices"])))
    return out


class ScaleIsRefusedTest(unittest.TestCase):
    def test_non_uniform_scale_is_refused_with_the_values_named(self):
        proc, data = physics_probe("scale-nonuniform", "--model", DROP,
                                   "--instance_transform", "0:s=1,1,2", "--frames", "2")
        self.assertNotEqual(proc.returncode, 0, proc.stdout)
        self.assertIn("[FAIL]", proc.stdout)
        self.assertIn("scale (1, 1, 2)", proc.stdout)
        self.assertIn("non-uniform scale", proc.stdout)
        self.assertIn("nothing was moved", proc.stdout)
        self.assertIsNone(data, "a refusal must not leave a product behind")

    def test_uniform_scale_is_refused_too(self):
        proc, _ = physics_probe("scale-uniform", "--model", DROP, "--instance_transform", "0:s=2,2,2",
                                "--frames", "2")
        self.assertNotEqual(proc.returncode, 0, proc.stdout)
        self.assertIn("scale (2, 2, 2)", proc.stdout)

    def test_the_same_invocation_without_scale_succeeds(self):
        proc, data = physics_probe("scale-control", "--model", DROP, "--instance_transform", "0:t=1,0,0",
                                   "--frames", "2")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(data["instances"][0]["transform"]["translation"], [1, 0, 0], data["instances"])

    def test_instance_index_out_of_range_is_refused(self):
        proc, _ = physics_probe("index-range", "--model", DROP, "--instance_transform", "1:t=1,0,0",
                                "--frames", "2")
        self.assertNotEqual(proc.returncode, 0, proc.stdout)
        self.assertIn("out of range", proc.stdout)

    def test_model2_offset_and_instance_transform_together_are_refused(self):
        proc, _ = physics_probe("two-transforms", "--model", CHAIN, "--model2", CHAIN,
                                "--model2_offset", "1,0,0", "--instance_transform", "1:t=2,0,0", "--frames", "2")
        self.assertNotEqual(proc.returncode, 0, proc.stdout)
        self.assertIn("no defensible winner", proc.stdout)


class TwoInstancesPhysicsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t1 = physics_probe("two-t1", "--model", CHAIN, "--model2", CHAIN,
                               "--instance_transform", "0:t=0,0,0|1:t=1,0,0", "--frames", str(FRAMES))[1]
        cls.t2 = physics_probe("two-t2", "--model", CHAIN, "--model2", CHAIN,
                               "--instance_transform", "0:t=0,0,0|1:t=2,0,0", "--frames", str(FRAMES))[1]
        cls.m0 = physics_probe("two-m0", "--model", CHAIN, "--model2", CHAIN,
                               "--instance_transform", "0:t=5,0,0|1:t=1,0,0", "--frames", str(FRAMES))[1]
        cls.rot = physics_probe("two-rot", "--model", CHAIN, "--model2", CHAIN,
                                "--instance_transform", "0:t=0,0,0|1:t=1,2,3;r=0,0.70710678,0,0.70710678",
                                "--frames", "3")[1]

    def test_transforms_are_recorded_per_instance(self):
        self.assertEqual(self.t1["instances"][0]["transform"],
                         {"translation": [0, 0, 0], "rotation": [0, 0, 0, 1]})
        self.assertEqual(self.t1["instances"][1]["transform"],
                         {"translation": [1, 0, 0], "rotation": [0, 0, 0, 1]})

    def test_rigid_body_initial_positions_go_through_each_transform(self):
        bodies = self.t1["rigid_bodies"]
        count = len([b for b in bodies if b["model"] == 0])
        self.assertEqual(count, 6, [b["name"] for b in bodies])
        self.assertEqual(len(bodies), 2 * count)
        for i in range(count):
            a = bodies[i]["initial_position"]
            b = bodies[count + i]["initial_position"]
            self.assertEqual(bodies[i]["name"], bodies[count + i]["name"])
            self.assertLessEqual(distance(b, (a[0] + 1.0, a[1], a[2])), 1e-6, (a, b))
            self.assertGreater(distance(a, b), 0.5, (a, b))

    def test_rotation_is_applied_before_the_translation(self):
        bodies = self.rot["rigid_bodies"]
        count = len([b for b in bodies if b["model"] == 0])
        for i in range(count):
            source = bodies[i]["initial_position"]
            expected = apply_transform(ROT_Y90, (1.0, 2.0, 3.0), tuple(source))
            actual = tuple(bodies[count + i]["initial_position"])
            self.assertLessEqual(distance(actual, expected), 1e-5, (source, expected, actual))

    def test_changing_one_instance_leaves_the_other_bit_identical(self):
        self.assertEqual(body_slice(self.t1, 0), body_slice(self.t2, 0),
                         "changing the transform of instance 1 moved instance 0")
        self.assertNotEqual(body_slice(self.t1, 1), body_slice(self.t2, 1))
        self.assertEqual(body_slice(self.t1, 1), body_slice(self.m0, 1),
                         "changing the transform of instance 0 moved instance 1")
        self.assertNotEqual(body_slice(self.t1, 0), body_slice(self.m0, 0))


class DumpWorldMatricesAndSkinningTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        args = ["--model", APPEND, "--motion", APPEND_VMD, "--model2", APPEND, "--substeps", "2", "--frames", "5"]
        cls.base = eval_probe("dump-base", *(args + ["--instance_transform", "0:t=0,0,0|1:t=0,0,0"]))
        cls.rot = eval_probe("dump-rot", *(args + ["--instance_transform",
                                                   "0:t=0,0,0|1:t=1,0,0;r=0,0.70710678,0,0.70710678"]))
        cls.m0 = eval_probe("dump-m0", *(args + ["--instance_transform",
                                                 "0:t=5,0,0|1:t=1,0,0;r=0,0.70710678,0,0.70710678"]))
        for proc, data, rows in (cls.base, cls.rot, cls.m0):
            assert proc.returncode == 0, proc.stdout + proc.stderr
            assert data is not None and rows, "eval_probe 没有产出 dump"

    def test_dump_has_one_line_per_frame_and_instance(self):
        frames = sorted(set(row["frame"] for row, in zip(self.base[2])))
        self.assertEqual(frames, [0, 1, 2, 3, 4], frames)
        self.assertEqual(sorted(set(row["instance"] for row in self.base[2])), [0, 1])
        for row in self.base[2]:
            self.assertEqual(len(row["bones"]), 5, row["name"])
            self.assertTrue(len(row["vertices"]) > 0)

    def test_skinned_vertices_and_world_matrices_go_through_the_transform(self):
        base = {(row["frame"], row["instance"]): row for row in self.base[2]}
        rot = {(row["frame"], row["instance"]): row for row in self.rot[2]}
        worst_matrix = 0.0
        worst_vertex = 0.0
        for key, row in rot.items():
            if key[1] != 1:
                continue
            source = base[key]
            for m0, m1 in zip(source["bones"], row["bones"]):
                expected = multiply_rotation(ROT_Y90, basis_of(m0))
                expected_translation = apply_transform(ROT_Y90, (1.0, 0.0, 0.0), translation_of(m0))
                worst_matrix = max(worst_matrix,
                                   max(abs(expected[r][c] - basis_of(m1)[r][c]) for r in range(3) for c in range(3)),
                                   distance(expected_translation, translation_of(m1)))
            for v0, v1 in zip(source["vertices"], row["vertices"]):
                expected = apply_transform(ROT_Y90, (1.0, 0.0, 0.0), tuple(v0))
                worst_vertex = max(worst_vertex, distance(tuple(v1), expected))
        self.assertLessEqual(worst_matrix, 1e-5, worst_matrix)
        self.assertLessEqual(worst_vertex, 1e-4, worst_vertex)
        self.assertNotEqual(dump_slice(self.base[2], 1), dump_slice(self.rot[2], 1))

    def test_changing_one_instance_leaves_the_other_bit_identical(self):
        self.assertEqual(dump_slice(self.rot[2], 1), dump_slice(self.m0[2], 1),
                         "changing the transform of instance 0 moved the skinning/world matrix of instance 1")
        self.assertNotEqual(dump_slice(self.rot[2], 0), dump_slice(self.m0[2], 0))


class RestDataIsReadOnlyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.file_model = inspect_model(PAIR)
        cls.proc, cls.data = physics_probe(
            "rest-probe", "--model", PAIR, "--model2", PAIR,
            "--instance_transform", "0:t=0,0,0|1:t=1,2,3", "--frames", "5")
        cls.rest_proc, cls.rest_report, _ = eval_probe(
            "rest-eval", "--model", PAIR, "--model2", PAIR,
            "--instance_transform", "0:t=0,0,0|1:t=1,2,3", "--frames", "5", "--substeps", "2")
        cls.red_proc, cls.red_report, _ = eval_probe(
            "rest-corrupt", "--model", PAIR, "--model2", PAIR, "--frames", "5", "--substeps", "2",
            "--corrupt_rest", "1")

    def test_physics_probe_passes_and_reads_the_file_values(self):
        self.assertEqual(self.proc.returncode, 0, self.proc.stdout + self.proc.stderr)
        self.assertIn("[OK] rest data unchanged", self.proc.stdout)
        rest = self.data["rest"]
        self.assertEqual(rest["snapshot_changed"], 0, rest)
        self.assertEqual(rest["file_changed"], 0, rest)
        self.assertEqual(rest["snapshot_max_abs_diff"], 0.0, rest)
        self.assertEqual(rest["file_max_abs_diff"], 0.0, rest)
        file_origins = [tuple(body["origin"]) for body in self.file_model["models"][0]["rigid_bodies"]]
        bodies = self.data["rigid_bodies"]
        count = len(file_origins)
        self.assertEqual(count, 2, file_origins)
        self.assertEqual(len(bodies), 2 * count)
        for i in range(count):
            self.assertEqual(tuple(bodies[i]["initial_position"]), file_origins[i],
                             "the initial rigid body value of instance 0 != the origin in the file")
            expected = (file_origins[i][0] + 1.0, file_origins[i][1] + 2.0, file_origins[i][2] + 3.0)
            self.assertLessEqual(distance(tuple(bodies[count + i]["initial_position"]), expected), 1e-5)

    def test_eval_probe_rest_check_covers_bones_rigid_bodies_and_joints(self):
        self.assertEqual(self.rest_proc.returncode, 0, self.rest_proc.stdout + self.rest_proc.stderr)
        rest = self.rest_report["rest"]
        self.assertEqual(rest["changed_total"], 0, rest)
        self.assertEqual(rest["changed"], 0, rest)
        self.assertEqual(rest["rigid_bodies_changed"], 0, rest)
        self.assertEqual(rest["joints_changed"], 0, rest)
        self.assertGreater(rest["bones"], 0, rest)
        self.assertGreater(rest["rigid_bodies"], 0, rest)
        self.assertGreater(rest["joints"], 0, rest)

    def test_corrupt_rest_counter_proof_turns_the_check_red(self):
        self.assertNotEqual(self.red_proc.returncode, 0, self.red_proc.stdout)
        self.assertIn("[FAIL] rest data unchanged", self.red_proc.stdout)
        rest = self.red_report["rest"]
        self.assertEqual(rest["changed"], rest["bones"] * rest["instances"], rest)
        self.assertEqual(rest["max_abs_diff"], 1.0, rest)
        self.assertEqual(rest["rigid_bodies_changed"], rest["instances"], rest)
        self.assertEqual(rest["joints_changed"], rest["instances"], rest)
        self.assertEqual(rest["changed_total"],
                         rest["bones"] * rest["instances"] + 2 * rest["instances"], rest)


class CollisionBetweenTwoInstancesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        args = ["--model", PAIR, "--model2", PAIR_B, "--frames", "90"]
        cls.both_proc, cls.both = physics_probe("collide-both", *(args + ["--instance_transform", "1:t=0.05,0,0"]))
        cls.away_proc, cls.away = physics_probe("collide-away", *(args + ["--instance_transform", "1:t=0.85,0,0"]))
        cls.legacy_proc, cls.legacy = physics_probe("collide-legacy", *(args + ["--model2_offset", "0.05,0,0"]))
        cls.solo_proc, cls.solo = physics_probe("collide-solo", "--model", PAIR, "--frames", "90")

    def test_two_instances_at_different_positions_collide(self):
        self.assertEqual(self.both_proc.returncode, 0, self.both_proc.stdout + self.both_proc.stderr)
        contacts = self.both["contacts"]
        self.assertGreaterEqual(contacts["peak_cross_model_manifolds"], 2, contacts)
        self.assertGreaterEqual(contacts["frames_with_cross_model_contacts"], 60, contacts)
        for index, floor in ((1, 0.02), (3, 0.02)):
            body = self.both["rigid_bodies"][index]
            moved = max(distance(tuple(frame["bodies"][index][0:3]), tuple(body["initial_position"]))
                        for frame in self.both["frames"])
            self.assertGreater(moved, floor, (index, body["name"], moved))
        solo_moved = max(distance(tuple(frame["bodies"][1][0:3]), tuple(self.solo["rigid_bodies"][1]["initial_position"]))
                         for frame in self.solo["frames"])
        self.assertLess(solo_moved, 1e-6, solo_moved)

    def test_separating_them_removes_the_interaction_bit_exactly(self):
        self.assertEqual(self.away_proc.returncode, 0, self.away_proc.stdout + self.away_proc.stderr)
        self.assertEqual(self.away["contacts"]["frames_with_cross_model_contacts"], 0, self.away["contacts"])
        self.assertEqual(self.away["contacts"]["peak_cross_model_manifolds"], 0, self.away["contacts"])
        self.assertEqual(body_slice(self.away, 0), body_slice(self.solo, 0))
        b_block = self.away["rigid_bodies"][3]
        self.assertLessEqual(abs(b_block["initial_position"][0] - 1.05), 1e-5, b_block)
        self.assertNotEqual(body_slice(self.both, 0), body_slice(self.solo, 0))

    def test_model2_offset_is_the_same_path_as_instance_transform(self):
        self.assertEqual(self.legacy_proc.returncode, 0, self.legacy_proc.stdout + self.legacy_proc.stderr)
        self.assertEqual(json.dumps(self.legacy["frames"]), json.dumps(self.both["frames"]),
                         "the frame data of --model2_offset and of --instance_transform must be bit for bit identical (the same implementation)")
        self.assertEqual(json.dumps(self.legacy["rigid_bodies"]), json.dumps(self.both["rigid_bodies"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
