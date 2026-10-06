#!/usr/bin/env python3
import json
import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402

SCRIPTS = os.path.join(ROOT, "scripts")
ASSETS = os.path.join(ROOT, "assets", "oracle")
SYNTHETIC = os.path.join(ASSETS, "synthetic")
BASELINE = os.path.join(SYNTHETIC, "chain-hang.dump_bones.jsonl")
BASELINE_SHA256 = "c927da2fc9cde42dccf7666cbeb97a0790feb08a477767e0c3487922d9bbd695"
FAKE_DIR = os.path.join(HERE, "fake_mmdbridge_for_tests")
FAKE_MMD = os.path.join(FAKE_DIR, "run_fake_export.py")
if FAKE_DIR not in sys.path:
    sys.path.insert(0, FAKE_DIR)
import fake_mmd_scene as fake_scene  # noqa: E402
COLLECTOR = os.path.join(SCRIPTS, "mmd_oracle_collect.py")
COMPARE = os.path.join(SCRIPTS, "h2_compare.py")
FAKE_ORACLE = os.path.join(SCRIPTS, "h2_make_fake_oracle.py")

# 这**不是**回落：这里要的就是「跑我这份 suite 的那个解释器」，而它由 mise 给（落在 pin 系列内，
# series 不符时 tests/test_02_python_pin.py 自己会红）。MMDM_PYTHON 是显式覆盖，缺省不猜第二份。
PYTHON = os.environ.get("MMDM_PYTHON") or sys.executable
TMP = os.path.join(ROOT, "build", "test-tmp", "t09")

MODEL_ARGS = ["--amp", "0.6", "--tau", "1.5", "--freq", "1.0", "--bone", "リンク4", "--axis", "y"]
COMPARE_ARGS = ["--bone", "リンク4", "--axis", "y"]

CONTROL_GROUPS = [
    ("identity", [], {"amplitude": "PASS", "decay_tau": "PASS", "dominant_frequency": "PASS"}, 0),
    ("amp-10pct", ["--amp-scale", "1.1"],
     {"amplitude": "PASS", "decay_tau": "PASS", "dominant_frequency": "PASS"}, 0),
    ("amp-50pct", ["--amp-scale", "1.5"],
     {"amplitude": "FAIL", "decay_tau": "PASS", "dominant_frequency": "PASS"}, 1),
    ("tau-x1.2", ["--tau-scale", "1.2"],
     {"amplitude": "PASS", "decay_tau": "PASS", "dominant_frequency": "PASS"}, 0),
    ("tau-x2.0", ["--tau-scale", "2.0"],
     {"amplitude": "PASS", "decay_tau": "FAIL", "dominant_frequency": "PASS"}, 1),
    ("freq-x5", ["--freq-scale", "5.0"],
     {"amplitude": "PASS", "decay_tau": "PASS", "dominant_frequency": "FAIL"}, 1),
]


def run(script, *args, env=None, cwd=None, timeout=300):
    full_env = dict(os.environ)
    if env:
        full_env.update(env)
    return subprocess.run([PYTHON, script, *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout,
                          cwd=cwd or ROOT, env=full_env)


def read_json(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def read_jsonl(path):
    rows = []
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


class OracleCollectorTest(unittest.TestCase):
    def test_help_and_noargs_outside_mmd_fail_loudly(self):
        clean = os.path.join(TMP, "clean-cwd")
        shutil.rmtree(clean, ignore_errors=True)
        os.makedirs(clean, exist_ok=True)
        for args in (["--help"], [], ["--out", "whatever"]):
            proc = run(COLLECTOR, *args, cwd=clean)
            self.assertNotEqual(proc.returncode, 0,
                                "--help must fail even without MMD (rc!=0)")
            self.assertEqual(proc.returncode, 3, "the rc of the missing-MMD environment must be 3")
            blob = proc.stdout + proc.stderr
            self.assertIn("此脚本必须在 MMDBridge 环境内的 MMD 中运行", blob)
            self.assertIn("没有检测到 MMDBridge 的 mmdbridge 模块", blob)
        self.assertEqual(os.listdir(clean), [],
                         "without MMD the collection script must not create a single file")

    def test_fake_export_writes_isomorphic_jsonl(self):
        work = os.path.join(TMP, "fake-export")
        shutil.rmtree(work, ignore_errors=True)
        base = os.path.join(work, "mmd")
        out = os.path.join(work, "out")
        os.makedirs(os.path.join(base, "mmdbridge_scripts"), exist_ok=True)
        os.makedirs(out, exist_ok=True)
        model = os.path.join(base, "model.pmx")
        shutil.copyfile(os.path.join(ROOT, "assets", "fixtures", "chain-hang.pmx"), model)
        motion = os.path.join(ROOT, "assets", "fixtures", "chain-hang.vmd")
        collector_copy = fake_scene.install_collector(base)
        config = os.path.join(work, "config.json")
        with open(config, "w", encoding="utf-8") as handle:
            json.dump({"output_dir": out, "objects": [0], "bones": "all",
                       "sample": "fake-chain-hang", "operator": "tests/test_09_oracle.py",
                       "motion_path": motion, "mmdbridge_version": "test-double",
                       "mmd_version": "not-a-real-mmd"}, handle, ensure_ascii=False)

        proc = run(FAKE_MMD, COLLECTOR, base, "0", "4", "30",
                   env={"MMDM_ORACLE_CONFIG": config, "FAKE_MMD_MODEL": model})
        self.assertEqual(proc.returncode, 0, "stdout=%r stderr=%r" % (proc.stdout, proc.stderr))

        jsonl = os.path.join(out, "oracle.jsonl")
        provenance_path = os.path.join(out, "provenance.json")
        self.assertTrue(os.path.isfile(jsonl), "the collection script must write oracle.jsonl")
        self.assertTrue(os.path.isfile(provenance_path), "there must be a provenance.json in the same directory")

        rows = read_jsonl(jsonl)
        self.assertEqual(len(rows), 15, "5 frames x 3 bones = 15 samples")
        self.assertEqual(sorted({row["frame"] for row in rows}), [0, 1, 2, 3, 4])
        for row in rows:
            self.assertEqual(set(row.keys()), {"frame", "bone", "idx", "m"})
            self.assertEqual(len(row["m"]), 16)
            self.assertIsInstance(row["bone"], str)
        by_frame = {(row["frame"], row["idx"]): row["m"] for row in rows}
        for frame in range(5):
            root = by_frame[(frame, 0)]
            self.assertAlmostEqual(root[3], 0.1 * frame, places=6, msg="the translation x is in m[3]")
            self.assertAlmostEqual(root[7], 0.0, places=6, msg="the translation y is in m[7]")
            self.assertAlmostEqual(root[11], -0.05 * frame, places=6, msg="the translation z is in m[11]")
            self.assertAlmostEqual(root[12], 0.0, places=6)
            self.assertAlmostEqual(root[15], 1.0, places=6)
            link1 = by_frame[(frame, 2)]
            self.assertAlmostEqual(link1[0], 0.0, places=6)
            self.assertAlmostEqual(link1[1], -1.0, places=6)
            self.assertAlmostEqual(link1[4], 1.0, places=6)

        provenance = read_json(provenance_path)
        self.assertEqual(provenance["schema"], "mmdm.oracle.provenance/2")
        self.assertIs(provenance["manual_step"], True, "the manual step has to leave a trace")
        self.assertIs(provenance["collected"], True)
        self.assertEqual(provenance["frames"], {"start": 0, "end": 4})
        self.assertEqual(provenance["export_fps"], 30.0)
        self.assertEqual(provenance["objects"], [0])
        self.assertEqual(provenance["bones"], {"0": [0, 1, 2]})
        self.assertIn("转置", provenance["matrix_layout"])
        self.assertIn("sha256", provenance["model"]["0"])
        self.assertEqual(len(provenance["model"]["0"]["sha256"]), 64)
        self.assertEqual(len(provenance["motion"]["sha256"]), 64)
        self.assertIsNotNone(provenance["written_at"])
        with open(collector_copy, "rb") as handle:
            self.assertEqual(provenance["collector_sha256"], hashing.sha256_bytes(handle.read()),
                             "collector_sha256 must be the sha256 of that on-site copy (it hashes itself)")
        self.assertEqual(provenance["collector_path"], collector_copy)
        self.assertIsInstance(provenance["physics_reset"], bool,
                              "physics_reset is always a boolean (null must not pose as never-done)")

        h2 = os.path.join(work, "h2.json")
        proc = run(COMPARE, "--ours", jsonl, "--oracle", jsonl, "--json", h2,
                   "--bone", "ルート", "--axis", "x")
        self.assertEqual(proc.returncode, 1, "stdout=%r stderr=%r" % (proc.stdout, proc.stderr))
        payload = read_json(h2)
        self.assertIs(payload["h2_executed"], True)
        self.assertEqual(payload["alignment"]["matched_frames"], 5)
        self.assertEqual(payload["alignment"]["selector"], "ルート")
        self.assertEqual([c["id"] for c in payload["criteria"]],
                         ["amplitude", "decay_tau", "dominant_frequency"])
        by_id = {c["id"]: c for c in payload["criteria"]}
        self.assertAlmostEqual(by_id["amplitude"]["ratio"], 1.0, places=9)
        self.assertAlmostEqual(by_id["dominant_frequency"]["ratio"], 1.0, places=9)
        self.assertEqual(by_id["decay_tau"]["verdict"], "FAIL")
        self.assertIn("not_measurable", by_id["decay_tau"]["reason"])

    def test_wrong_export_fps_refuses_to_write(self):
        work = os.path.join(TMP, "bad-fps")
        shutil.rmtree(work, ignore_errors=True)
        base = os.path.join(work, "mmd")
        out = os.path.join(work, "out")
        os.makedirs(base, exist_ok=True)
        os.makedirs(out, exist_ok=True)
        config = os.path.join(work, "config.json")
        with open(config, "w", encoding="utf-8") as handle:
            json.dump({"output_dir": out}, handle)
        proc = run(FAKE_MMD, COLLECTOR, base, "0", "2", "60", env={"MMDM_ORACLE_CONFIG": config})
        self.assertEqual(proc.returncode, 0)
        self.assertIn("ExportFPS=60.0 != 30", proc.stdout + proc.stderr)
        self.assertEqual(os.listdir(out), [], "when ExportFPS is not 30 it must not write any data")


class H2CompareTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.work = os.path.join(TMP, "compare")
        shutil.rmtree(cls.work, ignore_errors=True)
        os.makedirs(cls.work, exist_ok=True)
        cls.ours = os.path.join(cls.work, "ours.jsonl")
        cls.identity = os.path.join(cls.work, "identity.jsonl")
        proc = run(FAKE_ORACLE, "--baseline", BASELINE, "--out", cls.ours, *MODEL_ARGS)
        assert proc.returncode == 0, proc.stderr
        proc = run(FAKE_ORACLE, "--baseline", BASELINE, "--out", cls.identity, *MODEL_ARGS)
        assert proc.returncode == 0, proc.stderr

    def compare(self, oracle, *extra):
        out = os.path.join(self.work, "h2-%d.json" % len(os.listdir(self.work)))
        proc = run(COMPARE, "--ours", self.ours, "--oracle", oracle, "--json", out,
                   "--generated-at", "2026-01-01T00:00:00Z", *COMPARE_ARGS, *extra)
        return proc, read_json(out) if os.path.isfile(out) else None

    def test_missing_oracle_is_rc3_and_never_pass(self):
        missing = os.path.join(self.work, "does-not-exist.jsonl")
        out = os.path.join(self.work, "h2-missing.json")
        proc = run(COMPARE, "--ours", self.ours, "--oracle", missing, "--json", out,
                   "--generated-at", "2026-01-01T00:00:00Z", *COMPARE_ARGS)
        self.assertEqual(proc.returncode, 3, "a missing oracle must be its own rc=3")
        payload = read_json(out)
        self.assertIs(payload["h2_executed"], False)
        self.assertEqual(payload["summary"]["verdict"], "NOT_EXECUTED")
        self.assertEqual(payload["criteria"], [])
        self.assertIn("未采集", proc.stdout + proc.stderr)
        self.assertIn("未采集", payload["not_executed_reason"])
        self.assertNotEqual(payload["summary"]["verdict"], "PASS")
        self.assertNotIn("[OK] H2", proc.stdout)
        blob = json.dumps(payload, ensure_ascii=False)
        self.assertNotIn('"verdict": "PASS"', blob)

    def test_default_oracle_path_also_rc3(self):
        out = os.path.join(self.work, "h2-default.json")
        proc = run(COMPARE, "--ours", self.ours, "--json", out,
                   "--generated-at", "2026-01-01T00:00:00Z", *COMPARE_ARGS)
        self.assertEqual(proc.returncode, 3, "stdout=%r" % proc.stdout)
        payload = read_json(out)
        self.assertIs(payload["h2_executed"], False)
        self.assertEqual(payload["summary"]["verdict"], "NOT_EXECUTED")
        self.assertFalse(os.path.isfile(os.path.join(ASSETS, "oracle.jsonl")),
                         "assets/oracle/oracle.jsonl must not exist -- the real oracle was never collected")

    def test_empty_oracle_is_rc3(self):
        empty = os.path.join(self.work, "empty.jsonl")
        with open(empty, "w", encoding="utf-8"):
            pass
        out = os.path.join(self.work, "h2-empty.json")
        proc = run(COMPARE, "--ours", self.ours, "--oracle", empty, "--json", out,
                   "--generated-at", "2026-01-01T00:00:00Z", *COMPARE_ARGS)
        self.assertEqual(proc.returncode, 3)
        self.assertEqual(read_json(out)["summary"]["verdict"], "NOT_EXECUTED")

    def test_identity_is_rc0_all_pass(self):
        proc, payload = self.compare(self.identity)
        self.assertEqual(proc.returncode, 0, "stdout=%r stderr=%r" % (proc.stdout, proc.stderr))
        self.assertIs(payload["h2_executed"], True)
        self.assertEqual(payload["summary"]["verdict"], "PASS")
        self.assertEqual(payload["summary"]["passed"], 3)
        self.assertEqual(payload["summary"]["failed"], 0)
        for criterion in payload["criteria"]:
            self.assertEqual(criterion["verdict"], "PASS", criterion["id"])
            self.assertAlmostEqual(criterion["ratio"], 1.0, places=9)

    def test_amplitude_failure_is_rc1(self):
        fake = os.path.join(self.work, "amp-50pct.jsonl")
        proc = run(FAKE_ORACLE, "--baseline", BASELINE, "--out", fake,
                   "--amp-scale", "1.5", *MODEL_ARGS)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        proc, payload = self.compare(fake)
        self.assertEqual(proc.returncode, 1, "when there is a FAIL the rc must be 1")
        self.assertEqual(payload["summary"]["verdict"], "FAIL")
        verdicts = {item["id"]: item["verdict"] for item in payload["criteria"]}
        self.assertEqual(verdicts["amplitude"], "FAIL")
        amplitude = [item for item in payload["criteria"] if item["id"] == "amplitude"][0]
        self.assertAlmostEqual(amplitude["ratio"], 1.5, places=3)
        self.assertIn("[FAIL]", proc.stdout)

    def test_h2_json_fields(self):
        proc, payload = self.compare(self.identity)
        self.assertEqual(payload["schema"], "mmdm.h2/1")
        self.assertEqual(payload["generated_at"], "2026-01-01T00:00:00Z")
        self.assertEqual(payload["tool"], "scripts/h2_compare.py")
        self.assertEqual(len(payload["inputs"]["ours"]["sha256"]), 64)
        self.assertEqual(len(payload["inputs"]["oracle"]["sha256"]), 64)
        ours_sha = payload["inputs"]["ours"]["sha256"]
        with open(self.ours, "rb") as handle:
            self.assertEqual(hashing.sha256_bytes(handle.read()), ours_sha)
        self.assertEqual(payload["alignment"]["key"], "bone")
        self.assertEqual(payload["alignment"]["shift"], 0)
        self.assertEqual(payload["alignment"]["matched_frames"], 61)
        self.assertEqual(payload["alignment"]["first_frame"], 0)
        self.assertEqual(payload["alignment"]["last_frame"], 60)
        self.assertEqual(payload["alignment"]["selector"], "リンク4")
        self.assertEqual(payload["signal"]["mode"], "pos")
        self.assertEqual(payload["signal"]["axis"], "y")
        self.assertEqual(payload["signal"]["fps"], 30.0)
        self.assertEqual(len(payload["signal"]["ours_series"]), 51)
        self.assertEqual(payload["window"]["frames_aligned"], 61, payload["window"])
        self.assertEqual(payload["window"]["frames_dropped"], 10, payload["window"])
        self.assertEqual(payload["window"]["frames_analyzed"], 51, payload["window"])
        self.assertEqual(payload["window"]["first_analyzed_frame"], 10, payload["window"])
        self.assertIs(payload["window"]["frame_zero_absolute_not_comparable"], True, payload["window"])
        self.assertIn("the absolute values of frame 0 are not comparable", payload["window"]["note"], payload["window"])
        self.assertEqual([item["id"] for item in payload["criteria"]],
                         ["amplitude", "decay_tau", "dominant_frequency"])
        for criterion in payload["criteria"]:
            for field in ("definition", "quantity", "rule", "thresholds", "ours", "oracle",
                          "ratio", "verdict"):
                self.assertIn(field, criterion, "%s is missing %s" % (criterion["id"], field))
            self.assertIsNotNone(criterion["ours"])
            self.assertIsNotNone(criterion["oracle"])
        ranges = {item["id"]: item["thresholds"] for item in payload["criteria"]}
        self.assertAlmostEqual(ranges["amplitude"][0], 0.8, places=9)
        self.assertAlmostEqual(ranges["amplitude"][1], 1.2, places=9)
        self.assertAlmostEqual(ranges["decay_tau"][0], 0.7, places=9)
        self.assertAlmostEqual(ranges["decay_tau"][1], 1.3, places=9)
        self.assertAlmostEqual(ranges["dominant_frequency"][0], 0.5, places=9)
        self.assertAlmostEqual(ranges["dominant_frequency"][1], 2.0, places=9)

    def test_six_control_groups(self):
        measured = {}
        for name, extra, expected, expected_rc in CONTROL_GROUPS:
            fake = os.path.join(self.work, "ctl-%s.jsonl" % name)
            proc = run(FAKE_ORACLE, "--baseline", BASELINE, "--out", fake, *MODEL_ARGS, *extra)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            proc, payload = self.compare(fake)
            self.assertEqual(proc.returncode, expected_rc,
                             "%s: rc=%d stdout=%r stderr=%r" % (name, proc.returncode,
                                                                proc.stdout, proc.stderr))
            verdicts = {item["id"]: item["verdict"] for item in payload["criteria"]}
            self.assertEqual(verdicts, expected, "the three criteria verdicts of %s do not match" % name)
            self.assertEqual(payload["summary"]["verdict"], "PASS" if expected_rc == 0 else "FAIL")
            measured[name] = {item["id"]: item["ratio"] for item in payload["criteria"]}
        self.assertAlmostEqual(measured["identity"]["amplitude"], 1.0, places=6)
        self.assertAlmostEqual(measured["amp-10pct"]["amplitude"], 1.1, places=3)
        self.assertAlmostEqual(measured["amp-50pct"]["amplitude"], 1.5, places=3)
        self.assertAlmostEqual(measured["tau-x1.2"]["decay_tau"], 1.2554948, places=5)
        self.assertAlmostEqual(measured["tau-x2.0"]["decay_tau"], 2.5761032, places=5)
        self.assertAlmostEqual(measured["freq-x5"]["dominant_frequency"], 5.3125, places=6)

        exact = {}
        for name, extra, _expected, _rc in CONTROL_GROUPS:
            fake = os.path.join(self.work, "ctl-nw-%s.jsonl" % name)
            proc = run(FAKE_ORACLE, "--baseline", BASELINE, "--out", fake, *MODEL_ARGS, *extra)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            proc, payload = self.compare(fake, "--window", "0")
            self.assertEqual(payload["window"]["frames_dropped"], 0, payload["window"])
            exact[name] = {item["id"]: item["ratio"] for item in payload["criteria"]}
        self.assertAlmostEqual(exact["identity"]["amplitude"], 1.0, places=6)
        self.assertAlmostEqual(exact["identity"]["decay_tau"], 1.0, places=6)
        self.assertAlmostEqual(exact["identity"]["dominant_frequency"], 1.0, places=6)
        self.assertAlmostEqual(exact["amp-10pct"]["amplitude"], 1.1, places=3)
        self.assertAlmostEqual(exact["amp-50pct"]["amplitude"], 1.5, places=3)
        self.assertAlmostEqual(exact["tau-x1.2"]["decay_tau"], 1.2, delta=0.05)
        self.assertAlmostEqual(exact["tau-x2.0"]["decay_tau"], 2.0, delta=0.1)
        self.assertAlmostEqual(exact["freq-x5"]["dominant_frequency"], 5.0, places=2)
        with open(self.ours, "rb") as handle:
            synthetic_ours = hashing.sha256_bytes(handle.read())
        with open(BASELINE, "rb") as handle:
            real_ours = hashing.sha256_bytes(handle.read())
        self.assertNotEqual(synthetic_ours, real_ours,
                            "the synthesized ours and the real dump must be two different files (same shape, different source)")

    def test_real_dump_as_ours_fails_until_physics_lands(self):
        out = os.path.join(self.work, "h2-real-ours.json")
        proc = run(COMPARE, "--ours", BASELINE, "--oracle", self.ours, "--json", out,
                   "--generated-at", "2026-01-01T00:00:00Z", *COMPARE_ARGS)
        self.assertEqual(proc.returncode, 1,
                         "real data as ours must FAIL right now; stdout=%r stderr=%r"
                         % (proc.stdout, proc.stderr))
        payload = read_json(out)
        self.assertIs(payload["h2_executed"], True, "this group really made a verdict, it is not NOT_EXECUTED")
        self.assertEqual(payload["summary"]["verdict"], "FAIL")
        self.assertEqual(payload["summary"]["failed"], 1)
        self.assertEqual(payload["window"]["frames_dropped"], 10, payload["window"])
        with open(BASELINE, "rb") as handle:
            self.assertEqual(payload["inputs"]["ours"]["sha256"],
                             hashing.sha256_bytes(handle.read()),
                             "the ours side must really be that real dump")
        with open(BASELINE, "rb") as handle:
            self.assertEqual(hashing.sha256_bytes(handle.read()), BASELINE_SHA256,
                             "chain-hang.dump_bones.jsonl changed: this baseline was regenerated once after each of the two evaluation-semantics fixes (tickets 10/11 and ticket 18); please sync the bookkeeping table of assets/oracle/README.md and the control-* synthesis comparison")
        by_id = {item["id"]: item for item in payload["criteria"]}
        self.assertEqual(by_id["amplitude"]["verdict"], "PASS")
        self.assertAlmostEqual(by_id["amplitude"]["ratio"], 1.10976, places=4)
        self.assertEqual(by_id["decay_tau"]["verdict"], "FAIL")
        self.assertAlmostEqual(by_id["decay_tau"]["ours"], 10.9203, places=3)
        self.assertAlmostEqual(by_id["decay_tau"]["ratio"], 0.188904, places=5)
        self.assertAlmostEqual(by_id["dominant_frequency"]["ours"], 0.585938, places=6)
        self.assertAlmostEqual(by_id["dominant_frequency"]["oracle"], 0.9375, places=6)
        self.assertAlmostEqual(by_id["dominant_frequency"]["ratio"], 1.6, places=6)
        self.assertEqual(by_id["dominant_frequency"]["verdict"], "PASS")
        zero_out = os.path.join(self.work, "h2-real-ours-window0.json")
        proc = run(COMPARE, "--ours", BASELINE, "--oracle", self.ours, "--json", zero_out, "--window", "0",
                   "--generated-at", "2026-01-01T00:00:00Z", *COMPARE_ARGS)
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        zero = read_json(zero_out)
        self.assertEqual(zero["window"]["frames_dropped"], 0, zero["window"])
        self.assertEqual(zero["summary"]["failed"], 2, zero["summary"])
        zero_by_id = {item["id"]: item for item in zero["criteria"]}
        self.assertEqual(zero_by_id["decay_tau"]["verdict"], "FAIL")
        self.assertIsNone(zero_by_id["decay_tau"]["ratio"])
        self.assertIn("not_measurable", zero_by_id["decay_tau"]["reason"])
        self.assertIn("不衰减", zero_by_id["decay_tau"]["reason"])
        self.assertEqual(zero_by_id["dominant_frequency"]["verdict"], "FAIL")
        self.assertAlmostEqual(zero_by_id["dominant_frequency"]["ratio"], 2.125, places=3)
        self.assertAlmostEqual(zero_by_id["dominant_frequency"]["ours"], 0.46875, places=6)

    def test_key_idx_and_shift(self):
        renamed = os.path.join(self.work, "renamed.jsonl")
        with open(renamed, "w", encoding="utf-8", newline="\n") as handle:
            for row in read_jsonl(self.identity):
                row["bone"] = "MMD:" + row["bone"]
                handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
        out = os.path.join(self.work, "h2-renamed.json")
        proc = run(COMPARE, "--ours", self.ours, "--oracle", renamed, "--json", out,
                   "--key", "idx", "--bone-index", "6", "--axis", "y",
                   "--generated-at", "2026-01-01T00:00:00Z")
        self.assertEqual(proc.returncode, 0, "stdout=%r stderr=%r" % (proc.stdout, proc.stderr))
        self.assertEqual(read_json(out)["summary"]["verdict"], "PASS")
        proc = run(COMPARE, "--ours", self.ours, "--oracle", renamed, "--json", out,
                   "--bone", "リンク4", "--axis", "y")
        self.assertEqual(proc.returncode, 2, "a mismatch must be the data error rc=2, not a PASS")

        shifted = os.path.join(self.work, "shifted.jsonl")
        with open(shifted, "w", encoding="utf-8", newline="\n") as handle:
            for row in read_jsonl(self.identity):
                row["frame"] = row["frame"] + 1
                handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
        out2 = os.path.join(self.work, "h2-shifted.json")
        proc = run(COMPARE, "--ours", self.ours, "--oracle", shifted, "--json", out2,
                   "--shift", "-1", "--generated-at", "2026-01-01T00:00:00Z", *COMPARE_ARGS)
        self.assertEqual(proc.returncode, 0, "stdout=%r stderr=%r" % (proc.stdout, proc.stderr))
        payload = read_json(out2)
        self.assertEqual(payload["alignment"]["shift"], -1)
        self.assertEqual(payload["alignment"]["matched_frames"], 61)
        self.assertEqual(payload["summary"]["verdict"], "PASS")

    def test_degenerate_signal_is_not_pass(self):
        flat = os.path.join(self.work, "flat.jsonl")
        with open(flat, "w", encoding="utf-8", newline="\n") as handle:
            for row in read_jsonl(self.identity):
                row["m"] = list(row["m"])
                for index in (3, 7, 11):
                    row["m"][index] = 0.0
                handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
        proc, payload = self.compare(flat)
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(payload["summary"]["verdict"], "FAIL")
        amplitude = [item for item in payload["criteria"] if item["id"] == "amplitude"][0]
        self.assertEqual(amplitude["verdict"], "FAIL")
        self.assertIsNone(amplitude["ratio"])
        self.assertIn("不可定义", amplitude["reason"])

    def test_definitions_exit_zero(self):
        proc = run(COMPARE, "--definitions")
        self.assertEqual(proc.returncode, 0)
        for token in ("amplitude", "decay_tau", "dominant_frequency",
                      "±20", "±30", "同量级"):
            self.assertIn(token, proc.stdout + proc.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
