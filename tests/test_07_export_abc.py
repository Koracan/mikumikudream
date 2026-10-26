#!/usr/bin/env python3
"""削过（票 05）：原来这里钉的是2 条英文句子断言（例如「physics is NOT advanced」）；措辞不是产品面（PHILOSOPHY「判据只判事实」、test-disciplines §7/§8），删了的那一半，退出码与答案里的格子留下；产品若把这句话变成答案里的 code 格或标记，理由那一半可以重新立。

票 13：删了「同一输入跑两遍逐字节相同」那一条——它与 test_08_manifest 里两个 run 各跑一遍真实管线的确定性判据是同一件坏事，判一次就够。重新立的条件：export_abc 不再被那一趟管线覆盖。

票 01（fixture-dsl）：setUpClass 不再跑 generate_fixtures——样机取自仓里已提交的 assets/fixtures/single-body-drop.pmx/.vmd 与 chain-hang.pmx/.vmd（它们进版本库，永远在；缺一份是检出坏了，不是「这台机器没有样机」）。ROOT 从 __file__ 来而不是从 exe 路径反推：MMDM_EXE 指向别处时 assets/ 与 profiles/ 该跟着仓库走。重新立的条件：export_abc 的样机重新成为生成器的产物。

票 21a：清单的 inputs / outputs 从「恰好这两件、按这个次序」改成「这两件都在」（产品合法地多记一件不再红）；重新立的条件：清单里少了哪一件由别的读数判不出来。"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
if os.path.dirname(os.path.abspath(__file__)) not in sys.path:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402

import ground_truth as gt  # noqa: E402

import tmp_root
TMP = tmp_root.tmp_dir("export-abc")
PYTHON = sys.executable

OGAWA_MAGIC = b"Ogawa"
OGAWA_VERSION = bytes([0xff, 0x00, 0x01])

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
SAMPLES = ("single-body-drop.pmx", "single-body-drop.vmd", "chain-hang.pmx", "chain-hang.vmd")


def require_real_model():
    return gt.require_miku()


def run_mmdm(*argv, cwd=None):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=cwd or TMP)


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
        missing = [name for name in SAMPLES if not os.path.isfile(os.path.join(FIXTURES, name))
                   or os.path.getsize(os.path.join(FIXTURES, name)) == 0]
        if missing:
            raise AssertionError(
                "the committed samples this class judges are missing or empty in %s: %s (they ship with the "
                "repository; a missing copy means the checkout is broken, not that there is no sample on this "
                "machine)" % (FIXTURES, ", ".join(missing)))
        cls.fixtures = FIXTURES
        cls.drop_pmx = os.path.join(FIXTURES, "single-body-drop.pmx")
        cls.drop_vmd = os.path.join(FIXTURES, "single-body-drop.vmd")
        cls.chain_pmx = os.path.join(FIXTURES, "chain-hang.pmx")
        cls.chain_vmd = os.path.join(FIXTURES, "chain-hang.vmd")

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
        for role in ("model", "motion"):
            self.assertIn(role, roles, "the manifest does not record the %r it read (the roles it does record: %r)" % (role, roles))
        for entry in manifest["inputs"] + manifest["outputs"]:
            path = entry["path"]
            self.assertTrue(os.path.isfile(path), "the path recorded in the manifest does not exist: %s" % path)
            self.assertEqual(entry["sha256"], sha256_of(path), "the sha256 does not match: %s" % path)
            self.assertEqual(entry["bytes"], os.path.getsize(path), "the byte count does not match: %s" % path)
        outputs = [entry["role"] for entry in manifest["outputs"]]
        for role in ("mesh_abc", "expected_vertices"):
            self.assertIn(role, outputs, "the manifest does not record the %r it wrote (the roles it does record: %r)" % (role, outputs))
        self.assertEqual(manifest["operators"][0]["name"], "export_abc")
        self.assertEqual(manifest["operators"][0]["params"]["end"], "5")

        self.assertEqual(manifest["physics"]["profile_name"], "none")
        self.assertEqual(manifest["physics"]["profile_sha256"], hashing.sha256_bytes(b"none"))
        self.assertEqual(manifest["physics"]["gravity"], [0, 0, 0])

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

    def test_unknown_profile_path_fails_instead_of_silently_using_the_builtin(self):
        process, _, _ = self.export(self.drop_pmx, "noprofile.abc", extra=["--profile", "no/such.json"])
        self.assertNotEqual(process.returncode, 0)
        out = process.stdout + process.stderr
        self.assertIn("[FAIL]", out)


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

if __name__ == "__main__":
    unittest.main(verbosity=2)
