#!/usr/bin/env python3
import json
import os
import shutil
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
TMP = os.path.join(ROOT, "build", "test-tmp", "t08-e2e-test")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = "single-body-drop.pmx"
MOTION = "single-body-drop.vmd"
START, END = 0, 30
SECTIONS = ["tool", "bullet", "conventions", "timeline", "physics", "inputs", "outputs", "operators"]


def run_mmdm(*argv, cwd=None, timeout=600):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=cwd or ROOT)


def read_json(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path, doc):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(doc, handle, ensure_ascii=False, separators=(",", ":"))
        handle.write("\n")
    return path


def pipeline(out):
    bake_dir = os.path.join(out, "bake")
    os.makedirs(bake_dir, exist_ok=True)
    span = ["--start", str(START), "--end", str(END), "--profile", "stable", "--substeps", "2"]
    bake = run_mmdm("bake", "--model", os.path.join("assets", "fixtures", MODEL),
                    "--motion", os.path.join("assets", "fixtures", MOTION), "--output-dir", bake_dir, *span)
    assert bake.returncode == 0, bake.stdout + bake.stderr
    abc_manifest = os.path.join(out, "abc.manifest.json")
    abc = run_mmdm("export_abc", "--model", os.path.join("assets", "fixtures", MODEL),
                   "--motion", os.path.join("assets", "fixtures", MOTION),
                   "--output", os.path.join(out, "mesh.abc"), "--manifest", abc_manifest, *span)
    assert abc.returncode == 0, abc.stdout + abc.stderr
    composed = os.path.join(out, "manifest.json")
    compose = run_mmdm("report", "--compose", composed, "--from",
                       os.path.join(bake_dir, "manifest.json") + "," + abc_manifest, "--format", "json")
    assert compose.returncode == 0, compose.stdout + compose.stderr
    return os.path.join(bake_dir, "manifest.json"), abc_manifest, composed, compose


class EndToEndManifestTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = os.path.join(TMP, "e2e")
        if os.path.isdir(cls.out):
            shutil.rmtree(cls.out)
        os.makedirs(cls.out)
        cls.bake_manifest, cls.abc_manifest, cls.composed, cls.compose_proc = pipeline(cls.out)
        cls.manifest = read_json(cls.composed)
        cls.entries = cls.manifest["inputs"] + cls.manifest["outputs"]

    def test_compose_reports_a_clean_self_verify(self):
        summary = json.loads(self.compose_proc.stdout.strip().splitlines()[-1])
        self.assertTrue(summary["ok"], summary)
        self.assertEqual(summary["verify"]["entries_failed"], 0, summary)
        self.assertEqual(summary["verify"]["entries_checked"], len(self.entries))
        self.assertEqual(summary["manifest_sha256"].__len__(), 64)

    def test_every_plan_section_is_present(self):
        missing = [key for key in SECTIONS if key not in self.manifest]
        self.assertEqual(missing, [], missing)
        self.assertEqual(self.manifest["schema"], "mmdm.manifest/1")
        self.assertEqual(self.manifest["tool"]["name"], "MikuMikuDream")
        self.assertEqual(self.manifest["bullet"]["bt_bullet_version"], 276)

    def test_inputs_and_outputs_cover_the_whole_pipeline(self):
        roles = sorted(entry["role"] for entry in self.entries)
        self.assertIn("model", roles)
        self.assertIn("motion", roles)
        self.assertIn("baked_motion", roles, roles)
        self.assertIn("mesh_abc", roles, roles)
        self.assertEqual(roles.count("model"), 1, roles)
        self.assertEqual(roles.count("motion"), 1, roles)

    def test_physics_section_names_the_profile_it_ran_with(self):
        physics = self.manifest["physics"]
        self.assertEqual(physics["profile_name"], "stable")
        self.assertGreaterEqual(physics["profile_version"], 1)
        self.assertEqual(len(physics["profile_sha256"]), 64)
        self.assertGreaterEqual(physics["substeps"], 1)
        self.assertEqual(physics, read_json(self.bake_manifest)["physics"])
        self.assertIn("start_frame", physics, physics)
        self.assertEqual(physics["start_frame"], 0, physics)
        abc_physics = read_json(self.abc_manifest)["physics"]
        self.assertNotIn("start_frame", abc_physics, abc_physics)
        self.assertEqual({key: value for key, value in physics.items() if key != "start_frame"}, abc_physics)

    def test_operators_list_both_upstream_operators(self):
        names = [entry["name"] for entry in self.manifest["operators"]]
        self.assertEqual(names.count("bake"), 1, names)
        self.assertIn("export_abc", names, names)
        params = {entry["name"]: entry["params"] for entry in self.manifest["operators"]}
        self.assertEqual(params["bake"]["profile"], "stable")
        self.assertEqual(params["bake"]["substeps"], "2")

    def test_every_path_is_relative_to_the_manifest_directory(self):
        base = os.path.dirname(self.composed)
        for entry in self.entries:
            self.assertFalse(os.path.isabs(entry["path"]), entry)
            self.assertNotIn("\\", entry["path"], entry)
            self.assertTrue(os.path.isfile(os.path.join(base, entry["path"])), entry)

    def test_verify_passes_from_another_cwd(self):
        elsewhere = os.path.join(self.out, "elsewhere")
        os.makedirs(elsewhere, exist_ok=True)
        proc = run_mmdm("report", "--verify", os.path.relpath(self.composed, elsewhere), cwd=elsewhere)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("[OK] report --verify", proc.stdout)

    def test_verify_passes_from_an_empty_cwd_even_with_a_decoy_next_to_it(self):
        empty = os.path.join(self.out, "empty-cwd")
        if os.path.isdir(empty):
            shutil.rmtree(empty)
        os.makedirs(empty)
        os.makedirs(os.path.join(empty, "bake"))
        with open(os.path.join(empty, "bake", "single-body-drop_baked.vmd"), "wb") as handle:
            handle.write(b"decoy")
        proc = run_mmdm("report", "--verify", self.composed, cwd=empty)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("[OK] report --verify", proc.stdout)

    def test_compose_is_deterministic(self):
        again = os.path.join(self.out, "manifest-again.json")
        proc = run_mmdm("report", "--compose", again, "--from",
                        self.bake_manifest + "," + self.abc_manifest)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        with open(self.composed, "rb") as left, open(again, "rb") as right:
            self.assertEqual(left.read(), right.read())


class ComposeFailureTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = os.path.join(TMP, "failures")
        if os.path.isdir(cls.out):
            shutil.rmtree(cls.out)
        os.makedirs(cls.out)
        cls.bake_manifest, cls.abc_manifest, _, _ = pipeline(cls.out)
        cls.original = read_json(cls.bake_manifest)

    def tampered(self, name, mutate):
        doc = json.loads(json.dumps(self.original))
        mutate(doc)
        return write_json(os.path.join(os.path.dirname(self.bake_manifest), name), doc)

    def compose(self, source, out_name):
        target = os.path.join(self.out, out_name)
        proc = run_mmdm("report", "--compose", target, "--from", source)
        return proc, target

    def test_disagreeing_physics_is_rejected(self):
        bad = self.tampered("bad-physics.json", lambda doc: doc["physics"].__setitem__("profile_sha256", "0" * 64))
        proc, target = self.compose(self.bake_manifest + "," + bad, "composed-bad-physics.json")
        self.assertEqual(proc.returncode, 1, proc.stdout)
        self.assertIn("disagree on physics.profile_sha256", proc.stderr or proc.stdout)
        self.assertFalse(os.path.exists(target), "on failure it must not leave a half-written manifest behind")

    def test_stale_sha_in_an_upstream_is_rejected(self):
        bad = self.tampered("bad-sha.json", lambda doc: doc["outputs"][0].__setitem__("sha256", "a" * 64))
        proc, target = self.compose(self.bake_manifest + "," + bad, "composed-bad-sha.json")
        self.assertEqual(proc.returncode, 1, proc.stdout)
        self.assertIn("does not match the bytes on disk", proc.stderr or proc.stdout)
        self.assertIn("aaaa", proc.stderr or proc.stdout)
        self.assertFalse(os.path.exists(target))

    def test_missing_upstream_file_is_rejected(self):
        bad = self.tampered("missing-file.json",
                            lambda doc: doc["inputs"][1].__setitem__("path", "no-such-motion.vmd"))
        proc, target = self.compose(bad, "composed-missing.json")
        self.assertEqual(proc.returncode, 1, proc.stdout)
        self.assertIn("cannot re-hash inputs entry", proc.stderr or proc.stdout)
        self.assertFalse(os.path.exists(target))

    def test_compose_without_sources_is_rejected(self):
        proc = run_mmdm("report", "--compose", os.path.join(self.out, "nothing.json"))
        self.assertEqual(proc.returncode, 1, proc.stdout)
        self.assertIn("--from", proc.stderr or proc.stdout)
        self.assertFalse(os.path.exists(os.path.join(self.out, "nothing.json")))


class DriverScriptTest(unittest.TestCase):
    def test_driver_reports_a_green_end_to_end_run(self):
        out = os.path.join(TMP, "driver")
        proc = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "verify_manifest_e2e.py"),
                               "--mmdm", MMDM, "--out", out], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=900, cwd=ROOT)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        summary = json.loads(proc.stdout.strip().splitlines()[-1])
        self.assertTrue(summary["ok"], summary)
        self.assertEqual(summary["sections_missing"], [], summary)
        self.assertEqual(summary["absolute_paths"], [])
        self.assertEqual(summary["unresolved_from_manifest_dir"], [])
        self.assertTrue(summary["verify_from_other_cwd_ok"], summary)
        self.assertTrue(summary["verify_absolute_from_empty_cwd_ok"], summary)
        self.assertEqual(summary["h1_verdict"], "PASS", summary)
        self.assertEqual(summary["h2_status"], "NOT_EXECUTED", summary)
        self.assertEqual(summary["h2_verdict"], "NOT_EXECUTED", summary)
        self.assertTrue(summary["h2_not_executed_ok"], summary)
        self.assertEqual(summary["roles"], ["baked_motion", "mesh_abc", "model", "motion"], summary)
        self.assertEqual(summary["steps"][5]["name"], "report_artifacts", summary["steps"])
        self.assertEqual(summary["steps"][5]["rc"], 0, summary["steps"][5])
        self.assertTrue(summary["require_h2_gate_ok"], summary)
        self.assertEqual(summary["require_h2_gate_rc"], 1, summary)
        self.assertIs(summary["require_h2_in_report"], False, summary)
        self.assertIn("h1 only", summary["exit_code_policy"], summary)
        replay_step = [step for step in summary["steps"] if step["name"] == "report_h1_mode_replay"]
        self.assertEqual(len(replay_step), 1, [step["name"] for step in summary["steps"]])
        self.assertEqual(replay_step[0]["rc"], 0, replay_step[0]["name"])
        self.assertEqual(summary["replay_h1_mode"], "replay", summary)
        self.assertEqual(summary["replay_h1_verdict"], "PASS", summary)
        self.assertTrue(summary["replay_not_applicable_ok"], summary)
        self.assertTrue(summary["replay_no_stability_verdicts_ok"], summary)


if __name__ == "__main__":
    unittest.main()
