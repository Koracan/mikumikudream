#!/usr/bin/env python3
"""H2 采集器与比较器的一跑。

fake export 双跑一遍采集：判采集器写出的 JSONL（行数 / 帧 / 矩阵格）与 provenance 的格子，再把这份写出的
JSONL 当 oracle 交给比较器，判比较器自己的输出。与真实 MMD 的对照数据不在仓库里，所以这里只有这一跑自比。
"""
# SELF-TEST-MODULE: scripts/mmd_oracle_collect.py -- the H2 recorder and the comparator, driven with a fake export double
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
FAKE_DIR = os.path.join(HERE, "fake_mmdbridge_for_tests")
FAKE_MMD = os.path.join(FAKE_DIR, "run_fake_export.py")
if FAKE_DIR not in sys.path:
    sys.path.insert(0, FAKE_DIR)
import fake_mmd_scene as fake_scene  # noqa: E402

import tmp_root
COLLECTOR = os.path.join(SCRIPTS, "mmd_oracle_collect.py")
COMPARE = os.path.join(SCRIPTS, "h2_compare.py")

PYTHON = os.environ.get("MMDM_PYTHON") or sys.executable
TMP = tmp_root.tmp_dir("t09")


def run(script, *args, env=None, cwd=None):
    full_env = dict(os.environ)
    if env:
        full_env.update(env)
    return subprocess.run([PYTHON, script, *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace",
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
                       "sample": "fake-chain-hang", "operator": "tests/test_12_oracle.py",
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
