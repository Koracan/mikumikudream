#!/usr/bin/env python3
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

MMDM = os.environ.get("MMDM_EXE") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "build", "mmdm.exe")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(MMDM)))
if os.path.dirname(os.path.abspath(__file__)) not in sys.path:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402

import ground_truth as gt  # noqa: E402
TMP = os.path.join(os.path.dirname(os.path.abspath(MMDM)), "test-tmp", "export-abc")
PYTHON = sys.executable

OGAWA_MAGIC = b"Ogawa"
OGAWA_VERSION = bytes([0xff, 0x00, 0x01])

MOTION = os.path.join(ROOT, "assets", "fixtures", "miku-leg-ik-near-reach.vmd")


def require_real_model():
    return gt.require_miku()


def require_real_motion():
    if not os.path.isfile(MOTION):
        raise AssertionError("the in-repo motion is missing (the checkout is incomplete): %s" % MOTION)
    return MOTION


def run_mmdm(*argv, timeout=600, cwd=None):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=cwd or TMP)


sha256_of = hashing.sha256_file


def load_json(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def max_abs_diff(frames_a, frames_b):
    worst, worst_frame = 0.0, None
    for a, b in zip(frames_a, frames_b):
        for pa, pb in zip(a["blender_vertices"], b["blender_vertices"]):
            d = max(abs(x - y) for x, y in zip(pa, pb))
            if d > worst:
                worst, worst_frame = d, a["frame"]
    return worst, worst_frame


class ExportAbcFixtureTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.fixtures = os.path.join(TMP, "fixtures")
        process = run_mmdm("generate_fixtures", "--output-dir", cls.fixtures, timeout=600)
        if process.returncode != 0:
            raise AssertionError("generate_fixtures failed: %s%s" % (process.stdout, process.stderr))
        cls.drop_pmx = os.path.join(cls.fixtures, "single-body-drop.pmx")
        cls.drop_vmd = os.path.join(cls.fixtures, "single-body-drop.vmd")
        cls.chain_pmx = os.path.join(cls.fixtures, "chain-hang.pmx")
        cls.chain_vmd = os.path.join(cls.fixtures, "chain-hang.vmd")

    def export(self, pmx, abc_name, extra=(), motion=None, expected=None, manifest=None):
        abc = os.path.join(TMP, abc_name)
        argv = ["export_abc", "--model", pmx, "--output", abc]
        if motion:
            argv += ["--motion", motion]
        if expected:
            argv += ["--expected-file", os.path.join(TMP, expected)]
        if manifest:
            argv += ["--manifest", os.path.join(TMP, manifest)]
        argv += list(extra)
        return run_mmdm(*argv), abc, expected


    def test_abc_and_manifest_are_written(self):
        process, abc, _ = self.export(self.drop_pmx, "drop.abc", motion=self.drop_vmd,
                                      expected="drop.json", manifest="drop.manifest.json",
                                      extra=["--start", "0", "--end", "5"])
        out = process.stdout + process.stderr
        self.assertEqual(process.returncode, 0, out)
        self.assertNotIn("[FAIL]", out)
        self.assertTrue(os.path.isfile(abc))
        with open(abc, "rb") as handle:
            head = handle.read(8)
        self.assertEqual(head[:5], OGAWA_MAGIC, "the Ogawa magic is wrong: %r" % head)
        self.assertEqual(head[5:8], OGAWA_VERSION, "the Ogawa version header is wrong: %r" % head)

        manifest = load_json(os.path.join(TMP, "drop.manifest.json"))
        self.assertEqual(manifest["schema"], "mmdm.manifest/1")
        self.assertEqual(manifest["tool"]["name"], "MikuMikuDream")
        self.assertEqual(manifest["bullet"]["version"], "2.76")
        self.assertEqual(manifest["bullet"]["bt_bullet_version"], 276)
        self.assertEqual(manifest["conventions"]["fps"], 30)
        self.assertEqual(manifest["timeline"]["fps"], 30)
        self.assertEqual((manifest["timeline"]["start"], manifest["timeline"]["end"]), (0, 5))
        self.assertEqual(manifest["timeline"]["frames"], 6)

        roles = [entry["role"] for entry in manifest["inputs"]]
        self.assertEqual(roles, ["model", "motion"])
        for entry in manifest["inputs"] + manifest["outputs"]:
            path = entry["path"]
            self.assertTrue(os.path.isfile(path), "the path recorded in the manifest does not exist: %s" % path)
            self.assertEqual(entry["sha256"], sha256_of(path), "the sha256 does not match: %s" % path)
            self.assertEqual(entry["bytes"], os.path.getsize(path), "the byte count does not match: %s" % path)
        self.assertEqual([entry["role"] for entry in manifest["outputs"]], ["mesh_abc", "expected_vertices"])
        self.assertEqual(manifest["operators"][0]["name"], "export_abc")
        self.assertEqual(manifest["operators"][0]["params"]["end"], "5")

        self.assertEqual(manifest["physics"]["profile_name"], "none")
        self.assertEqual(manifest["physics"]["profile_sha256"], hashing.sha256_bytes(b"none"))
        self.assertEqual(manifest["physics"]["gravity"], [0, 0, 0])
        self.assertIn("physics is NOT advanced", out)

    def test_face_indices_are_passed_through_unchanged(self):
        _, _, expected = self.export(self.drop_pmx, "faces.abc", motion=self.drop_vmd,
                                     expected="faces.json", extra=["--start", "0", "--end", "0"])
        exp = load_json(os.path.join(TMP, expected))
        self.assertEqual(exp["schema"], "mmdm-abc-export-expected/1")
        counts = exp["face_vertex_counts"]
        self.assertEqual(set(counts), {3}, "the faces of the PMX are all triangles")
        self.assertEqual(len(exp["face_indices"]), sum(counts))
        self.assertEqual(exp["abc_face_indices"], exp["face_indices"],
                         "abc_face_indices no longer equals the internal face order: has the winding rule been changed?")
        self.assertTrue(all(0 <= i < exp["vertex_count"] for i in exp["face_indices"]))
        self.assertEqual([f["frame"] for f in exp["frames"]], [0])
        for frame in exp["frames"]:
            self.assertEqual(len(frame["blender_vertices"]), exp["vertex_count"])


    def test_physics_changes_the_exported_vertices(self):
        _, _, plain = self.export(self.chain_pmx, "chain-plain.abc", motion=self.chain_vmd,
                                  expected="chain-plain.json", extra=["--start", "0", "--end", "10"])
        process, _, phys = self.export(self.chain_pmx, "chain-phys.abc", motion=self.chain_vmd,
                                       expected="chain-phys.json",
                                       extra=["--start", "0", "--end", "10", "--profile", "stable",
                                              "--substeps", "2"])
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        a = load_json(os.path.join(TMP, plain))["frames"]
        b = load_json(os.path.join(TMP, phys))["frames"]
        per_frame = []
        for fa, fb in zip(a, b):
            d = max(max(abs(x - y) for x, y in zip(pa, pb))
                    for pa, pb in zip(fa["blender_vertices"], fb["blender_vertices"]))
            per_frame.append((fa["frame"], d))
        worst_frame, worst = max(per_frame, key=lambda item: item[1])
        print("[INFO] chain-hang physics vs none: frame0=%g worst frame %d = %g (per frame %s)"
              % (per_frame[0][1], worst_frame, worst, ["%.4g" % d for _, d in per_frame]))
        # 重锚（新契约：起始帧也推进 N 个子步）：帧 0 的导出顶点已经含它自己的物理，不再等于 --physics off；
        # 帧 1 于是积累了起始帧与它自己那两帧的物理（实测 0.264948，旧语义下一帧的标定是 0.07476）。
        self.assertGreater(per_frame[0][1], 1e-3,
                           "the exported vertices of the start frame (frame 0) must already carry its own physics: measured difference %g" % per_frame[0][1])
        self.assertGreater(per_frame[1][1], per_frame[0][1],
                           "the difference must grow over time: frame 0 = %g, frame 1 = %g" % (per_frame[0][1], per_frame[1][1]))
        self.assertLess(per_frame[1][1], 0.35,
                        "frame 1 must only have accumulated the physics of the start frame and of its own two frames: measured %g" % per_frame[1][1])
        self.assertLess(per_frame[0][1], worst, "frame 0 must not be the maximum of the whole run (worst=%g is at frame %d)" % (worst, worst_frame))
        self.assertGreater(worst_frame, 0, "the worst must come after the start frame (frame 0 is 0): measured at frame %d" % worst_frame)
        self.assertGreater(worst, 0.05, "the physics did not enter the product: the per-frame maximum difference is only %g" % worst)
        self.assertNotEqual(sha256_of(os.path.join(TMP, "chain-plain.abc")),
                            sha256_of(os.path.join(TMP, "chain-phys.abc")),
                            "the two exported ABCs are bit for bit identical -- the physics did not enter the product")

        manifest = load_json(os.path.join(TMP, "chain-phys.manifest.json"))
        profile_path = os.path.join(ROOT, "profiles", "stable.json")
        self.assertTrue(os.path.isfile(profile_path), profile_path)
        self.assertEqual(manifest["physics"]["profile_name"], "stable")
        self.assertGreaterEqual(manifest["physics"]["profile_version"], 1)
        self.assertEqual(manifest["physics"]["profile_sha256"], sha256_of(profile_path),
                         "profile_sha256 is not the digest of that profile file")
        self.assertEqual(manifest["physics"]["substeps"], 2)
        self.assertEqual(manifest["physics"]["gravity"], [0, -98, 0])

    def test_dump_bones_vertices_agree_with_the_export(self):
        _, _, expected = self.export(self.drop_pmx, "xcheck.abc", motion=self.drop_vmd,
                                     expected="xcheck.json", extra=["--start", "0", "--end", "5"])
        exp = load_json(os.path.join(TMP, expected))
        path = os.path.join(TMP, "xcheck-bones.jsonl")
        vertices_path = os.path.join(TMP, "xcheck-vertices.jsonl")
        process = run_mmdm("dump_bones", "--model", self.drop_pmx, "--motion", self.drop_vmd,
                           "--start", "0", "--end", "5", "--output", path, "--format", "json",
                           "--vertices", vertices_path)
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        with open(vertices_path, "r", encoding="utf-8") as handle:
            dumped = [json.loads(line) for line in handle if line.strip()]
        self.assertEqual(len(dumped), len(exp["frames"]))
        worst = 0.0
        for record, frame in zip(dumped, exp["frames"]):
            self.assertEqual(record["frame"], frame["frame"])
            self.assertEqual(record["count"], exp["vertex_count"])
            for internal, blender in zip(record["v"], frame["blender_vertices"]):
                want = (blender[0], blender[2], blender[1])
                worst = max(worst, max(abs(p - q) for p, q in zip(internal, want)))
        print("[INFO] dump_bones --vertices vs export_abc expected JSON: max |d| = %.3e" % worst)
        self.assertLessEqual(worst, 1e-6)

    def test_rest_pose_vertices_are_exact_on_the_fixture(self):
        for name in ("single-body-drop", "chain-hang"):
            pmx = os.path.join(self.fixtures, name + ".pmx")
            _, _, expected = self.export(pmx, "rest-anchor-%s.abc" % name,
                                         expected="rest-anchor-%s.json" % name)
            raw_path = os.path.join(TMP, "rest-anchor-%s-raw.json" % name)
            process = run_mmdm("abc_selftest", "--model", pmx,
                               "--output", os.path.join(TMP, "rest-anchor-%s-raw.abc" % name),
                               "--expected-file", raw_path)
            self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
            ours = load_json(os.path.join(TMP, expected))["frames"][0]["blender_vertices"]
            raw = load_json(raw_path)["frames"][0]["blender_vertices"]
            self.assertEqual(len(ours), len(raw))
            single, bdef4, ratios = [], [], []
            for index, (pa, pb) in enumerate(zip(ours, raw)):
                d = max(abs(x - y) for x, y in zip(pa, pb))
                if index % 3 == 2:
                    bdef4.append(d)
                    ratios.append(max(abs(pa[k] / pb[k] - 1.0) for k in range(3) if abs(pb[k]) > 1e-3))
                else:
                    single.append(d)
            print("[INFO] fixture rest anchor (%s): BDEF1/2 max |d| = %.3g (%d verts), BDEF4 max |d| = %.3g, max |ratio-1| = %.3g (%d verts)"
                  % (name, max(single), len(single), max(bdef4), max(ratios), len(bdef4)))
            self.assertEqual(max(single), 0.0,
                             "%s: the BDEF1/BDEF2 vertices must equal the raw asset vertices bit for bit" % name)
            self.assertLessEqual(max(bdef4), 1e-5,
                                 "%s: the BDEF4 vertices must equal the raw asset vertices too (since issue 02 the weights sum to 1)" % name)
            self.assertLessEqual(max(ratios), 1e-5,
                                 "%s: the scaling of the BDEF4 vertices is no longer 1 (the weights of the fixture do not sum to 1 any more?)" % name)


    def test_frame_range_flags_drive_the_timeline(self):
        _, _, expected = self.export(self.drop_pmx, "range.abc", motion=self.drop_vmd,
                                     expected="range.json", manifest="range.manifest.json",
                                     extra=["--start", "3", "--end", "7"])
        exp = load_json(os.path.join(TMP, expected))
        self.assertEqual(exp["frame_count"], 5)
        self.assertEqual(exp["start_frame"], 3)
        self.assertEqual([f["frame"] for f in exp["frames"]], [3, 4, 5, 6, 7])
        manifest = load_json(os.path.join(TMP, "range.manifest.json"))
        self.assertEqual((manifest["timeline"]["start"], manifest["timeline"]["end"],
                          manifest["timeline"]["frames"]), (3, 7, 5))

    def test_end_before_start_fails(self):
        process, abc, _ = self.export(self.drop_pmx, "bad-range.abc", extra=["--start", "5", "--end", "2"])
        self.assertNotEqual(process.returncode, 0)
        self.assertIn("[FAIL]", process.stdout + process.stderr)
        self.assertFalse(os.path.exists(abc))

    def test_missing_required_parameters(self):
        process = run_mmdm("export_abc", "--output", os.path.join(TMP, "x.abc"))
        self.assertEqual(process.returncode, 2)
        self.assertIn("--model", process.stdout + process.stderr)
        process = run_mmdm("export_abc", "--model", self.drop_pmx)
        self.assertEqual(process.returncode, 2)
        self.assertIn("--output", process.stdout + process.stderr)

    def test_unknown_profile_path_fails_instead_of_silently_using_the_builtin(self):
        process, _, _ = self.export(self.drop_pmx, "noprofile.abc", extra=["--profile", "no/such.json"])
        self.assertNotEqual(process.returncode, 0)
        out = process.stdout + process.stderr
        self.assertIn("[FAIL]", out)
        self.assertIn("does not exist", out)


    def test_two_runs_are_bit_identical(self):
        workdir = os.path.join(TMP, "determinism")
        shutil.rmtree(workdir, ignore_errors=True)
        os.makedirs(workdir)
        command = [PYTHON, os.path.join(ROOT, "tools", "check_determinism.py"),
                   "--workdir", workdir, "--no-ignore-json-fields", "--",
                   MMDM, "export_abc", "--model", self.chain_pmx, "--motion", self.chain_vmd,
                   "--start", "0", "--end", "5", "--profile", "stable", "--substeps", "2",
                   "--output", "x.abc", "--manifest", "x.manifest.json", "--expected-file", "x.json"]
        process = subprocess.run(command, capture_output=True, text=True, encoding="utf-8",
                                 errors="replace", timeout=600)
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertIn("[OK] deterministic", process.stdout)


class RealModelExportAbcTest(unittest.TestCase):
    def setUp(self):
        self.pmx = require_real_model()

    def test_rest_pose_export_matches_the_raw_asset_vertices(self):
        tmp = tempfile.mkdtemp(prefix="mmdm-abc-anchor-")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        ours = os.path.join(tmp, "rest.json")
        raw = os.path.join(tmp, "raw.json")
        process = run_mmdm("export_abc", "--model", self.pmx, "--output", os.path.join(tmp, "rest.abc"),
                           "--expected-file", ours, "--manifest", os.path.join(tmp, "rest.manifest.json"))
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        process = run_mmdm("abc_selftest", "--model", self.pmx, "--output", os.path.join(tmp, "raw.abc"),
                           "--expected-file", raw)
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)

        a = load_json(ours)["frames"][0]["blender_vertices"]
        b = load_json(raw)["frames"][0]["blender_vertices"]
        self.assertEqual(len(a), len(b))
        diffs = [max(abs(x - y) for x, y in zip(pa, pb)) for pa, pb in zip(a, b)]
        near = sum(1 for d in diffs if d <= 1e-7)
        within = sum(1 for d in diffs if d <= 1e-5)
        print("[INFO] anchor model rest: exact %d/%d (%.2f%%), <=1e-5 %d/%d (%.2f%%), max %.6g"
              % (near, len(diffs), 100.0 * near / len(diffs), within, len(diffs),
                 100.0 * within / len(diffs), max(diffs)))
        self.assertGreaterEqual(near, int(0.80 * len(diffs)),
                                "only %d/%d vertices are exactly equal to the raw asset vertices" % (near, len(diffs)))
        self.assertGreaterEqual(within, int(0.85 * len(diffs)),
                                "only %d/%d vertices are within 1e-5 (before the skinning fix this was 0%%)" % (within, len(diffs)))
        self.assertLessEqual(max(diffs), 0.01,
                             "the maximum deviation is %g: the skinning/evaluation is broken (before the skinning fix this was 17.51)" % max(diffs))

    def test_animated_multi_frame_export(self):
        motion = require_real_motion()
        tmp = tempfile.mkdtemp(prefix="mmdm-abc-anim-")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        abc = os.path.join(tmp, "anim.abc")
        expected = os.path.join(tmp, "anim.json")
        manifest_path = os.path.join(tmp, "anim.manifest.json")
        process = run_mmdm("export_abc", "--model", self.pmx, "--motion", motion, "--start", "0",
                           "--end", "9", "--profile", "stable", "--substeps", "2", "--output", abc,
                           "--expected-file", expected, "--manifest", manifest_path)
        out = process.stdout + process.stderr
        self.assertEqual(process.returncode, 0, out)
        exp = load_json(expected)
        self.assertEqual(exp["frame_count"], 10)
        self.assertEqual(len(exp["frames"]), 10)
        self.assertEqual([f["frame"] for f in exp["frames"]], list(range(10)))
        counts = exp["face_vertex_counts"]
        self.assertEqual(set(counts), {3})
        self.assertGreater(exp["vertex_count"], 1000)
        self.assertGreater(len(counts), 1000)
        self.assertEqual(exp["winding_check"], "none")
        self.assertNotIn("blender_normals", exp)
        self.assertIn("REST pose", exp["winding_check_note"])
        worst = max(max(abs(x - y) for x, y in zip(pa, pb))
                    for pa, pb in zip(exp["frames"][0]["blender_vertices"],
                                      exp["frames"][5]["blender_vertices"]))
        print("[INFO] model frames 0 vs 5: max |d| = %.6g (motion really moved the mesh)" % worst)
        self.assertGreater(worst, 1e-3)
        self.assertGreater(os.path.getsize(abc), 100000)
        manifest = load_json(manifest_path)
        self.assertEqual(manifest["timeline"]["fps"], 30)
        self.assertEqual((manifest["timeline"]["start"], manifest["timeline"]["end"],
                          manifest["timeline"]["frames"]), (0, 9, 10))
        self.assertEqual(manifest["physics"]["profile_name"], "stable")
        self.assertEqual(manifest["physics"]["substeps"], 2)
        self.assertEqual([entry["role"] for entry in manifest["outputs"]],
                         ["mesh_abc", "expected_vertices"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
