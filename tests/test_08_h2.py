#!/usr/bin/env python3
import json
import os
import shutil
import subprocess
import sys
import unittest

import tmp_root

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
PYTHON = sys.executable
TMP = tmp_root.tmp_dir("t08-h2")
MODEL = os.path.join("assets", "fixtures", "single-body-drop.pmx")
MOTION = os.path.join("assets", "fixtures", "single-body-drop.vmd")
BASELINE = os.path.join(ROOT, "assets", "oracle", "synthetic", "chain-hang.dump_bones.jsonl")
FAKE_ORACLE = os.path.join(ROOT, "scripts", "h2_make_fake_oracle.py")
COMPARE = os.path.join(ROOT, "scripts", "h2_compare.py")


def run_mmdm(*argv, cwd=None, timeout=600):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=cwd or ROOT)


def run_tool(argv, timeout=600):
    return subprocess.run([PYTHON, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT)


def bake_manifest(out_dir):
    proc = subprocess.run([MMDM, "bake", "--model", MODEL, "--motion", MOTION, "--output-dir", out_dir,
                           "--profile", "stable", "--substeps", "2", "--start", "0", "--end", "30"],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600,
                          cwd=ROOT)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    return out_dir


def report(manifest, *extra, cwd=None):
    proc = run_mmdm("report", "--artifacts", manifest, "--format", "json", *extra, cwd=cwd)
    document = None
    if proc.stdout.strip():
        document = json.loads(proc.stdout.strip().splitlines()[-1])
    return proc, document


class H2Case(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.path.isdir(TMP):
            shutil.rmtree(TMP)
        os.makedirs(TMP)
        cls.base = bake_manifest(os.path.join(TMP, "base"))
        cls.counter = 0

    def fresh_dir(self, name=None):
        cls = type(self)
        cls.counter = getattr(cls, "counter", 0) + 1
        target = os.path.join(TMP, name or ("case-%d" % cls.counter))
        os.makedirs(target, exist_ok=True)
        for file in ("manifest.json", "single-body-drop_baked.vmd"):
            shutil.copy2(os.path.join(self.base, file), os.path.join(target, file))
        manifest_path = os.path.join(target, "manifest.json")
        with open(manifest_path, "r", encoding="utf-8") as handle:
            manifest = json.load(handle)
        for entry in manifest["inputs"]:
            entry["path"] = os.path.relpath(os.path.join(ROOT, entry["path"]), target).replace(os.sep, "/")
        with open(manifest_path, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(manifest, handle, ensure_ascii=False, separators=(",", ":"))
            handle.write("\n")
        return target

    def write_h2(self, directory, payload, raw=None):
        path = os.path.join(directory, "h2.json")
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            if raw is not None:
                handle.write(raw)
            else:
                json.dump(payload, handle, ensure_ascii=False, separators=(",", ":"))
                handle.write("\n")
        return path

    def assert_not_executed(self, document):
        h2 = document["h2"]
        self.assertEqual(h2["status"], "NOT_EXECUTED", h2)
        self.assertEqual(h2["verdict"], "NOT_EXECUTED", h2)
        self.assertIs(h2["executed"], False, h2)
        self.assertNotEqual(h2["verdict"], "PASS")
        self.assertEqual(h2["criteria"], [], "when it did not run it must not produce any verdict")
        self.assertNotEqual(h2["reason"], "", "not having run must come with a reason")


class H2NotExecutedTest(H2Case):
    def test_no_file_at_all(self):
        directory = self.fresh_dir()
        proc, document = report(os.path.join(directory, "manifest.json"))
        self.assertEqual(proc.returncode, 0, "H2 not having run does not affect the conclusion of H1")
        self.assert_not_executed(document)
        self.assertIn("does not exist", document["h2"]["detail"])

    def test_text_mode_says_not_executed(self):
        directory = self.fresh_dir()
        proc = run_mmdm("report", "--artifacts", os.path.join(directory, "manifest.json"))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("H2: not executed", proc.stdout)
        self.assertIn("NOT_EXECUTED", proc.stdout)
        self.assertNotIn("H2 PASS", proc.stdout)

    def test_empty_object(self):
        directory = self.fresh_dir()
        self.write_h2(directory, {})
        _, document = report(os.path.join(directory, "manifest.json"))
        self.assert_not_executed(document)
        self.assertIn("mmdm.h2/1", document["h2"]["detail"])

    def test_executed_false_with_a_pass_verdict_is_still_not_executed(self):
        directory = self.fresh_dir()
        self.write_h2(directory, {
            "schema": "mmdm.h2/1",
            "h2_executed": False,
            "not_executed_reason": "oracle 未采集",
            "summary": {"verdict": "PASS", "criteria_total": 3, "passed": 3, "failed": 0, "not_executed": 0},
            "criteria": [{"id": "amplitude", "verdict": "PASS", "ratio": 1.0, "thresholds": [0.8, 1.2]},
                         {"id": "decay_tau", "verdict": "PASS", "ratio": 1.0, "thresholds": [0.7, 1.3]},
                         {"id": "dominant_frequency", "verdict": "PASS", "ratio": 1.0, "thresholds": [0.5, 2.0]}],
        })
        _, document = report(os.path.join(directory, "manifest.json"))
        self.assert_not_executed(document)
        self.assertEqual(document["h2"]["summary"]["passed"], 0)
        self.assertIn("h2_executed=false", document["h2"]["detail"])

    def test_executed_true_without_a_verdict(self):
        directory = self.fresh_dir()
        self.write_h2(directory, {"schema": "mmdm.h2/1", "h2_executed": True, "summary": {}})
        _, document = report(os.path.join(directory, "manifest.json"))
        self.assert_not_executed(document)
        self.assertIn("summary.verdict", document["h2"]["detail"])

    def test_executed_true_with_an_empty_verdict(self):
        directory = self.fresh_dir()
        self.write_h2(directory, {"schema": "mmdm.h2/1", "h2_executed": True, "summary": {"verdict": ""}})
        _, document = report(os.path.join(directory, "manifest.json"))
        self.assert_not_executed(document)

    def test_non_boolean_h2_executed(self):
        directory = self.fresh_dir()
        self.write_h2(directory, {"schema": "mmdm.h2/1", "h2_executed": "yes", "summary": {"verdict": "PASS"}})
        _, document = report(os.path.join(directory, "manifest.json"))
        self.assert_not_executed(document)
        self.assertIn("not a boolean", document["h2"]["detail"])

    def test_wrong_schema(self):
        directory = self.fresh_dir()
        self.write_h2(directory, {"schema": "mmdm.other/9", "h2_executed": True, "summary": {"verdict": "PASS"}})
        _, document = report(os.path.join(directory, "manifest.json"))
        self.assert_not_executed(document)
        self.assertIn("mmdm.other/9", document["h2"]["detail"])

    def test_invalid_json(self):
        directory = self.fresh_dir()
        self.write_h2(directory, None, raw="{ this is not json")
        _, document = report(os.path.join(directory, "manifest.json"))
        self.assert_not_executed(document)
        self.assertIn("not a valid JSON object", document["h2"]["reason"])


class H2ExecutedTest(H2Case):
    def run_compare(self, directory, *args):
        out = os.path.join(directory, "h2.json")
        proc = run_tool([COMPARE, "--json", out, "--generated-at", "2026-01-01T00:00:00Z", "--quiet", *args])
        return proc, out

    def test_a_real_comparator_run_without_oracle_is_not_executed(self):
        directory = self.fresh_dir()
        proc, out = self.run_compare(directory, "--ours", BASELINE)
        self.assertEqual(proc.returncode, 3, proc.stdout + proc.stderr)
        payload = json.load(open(out, encoding="utf-8"))
        self.assertIs(payload["h2_executed"], False)
        _, document = report(os.path.join(directory, "manifest.json"))
        self.assert_not_executed(document)
        self.assertIn("oracle", document["h2"]["reason"])

    def test_a_real_comparator_run_with_data_becomes_executed(self):
        directory = self.fresh_dir()
        ours = os.path.join(directory, "ours.jsonl")
        identity = os.path.join(directory, "identity.jsonl")
        model_args = ["--baseline", BASELINE, "--amp", "0.6", "--tau", "1.5", "--freq", "1.0",
                      "--bone", "リンク4", "--axis", "y"]
        for out in (ours, identity):
            proc = run_tool([FAKE_ORACLE, "--out", out, *model_args])
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        with open(os.path.join(directory, "provenance.json"), "w", encoding="utf-8", newline="\n") as handle:
            json.dump({"schema": "mmdm.oracle.provenance/1", "synthetic": True, "collected": False}, handle)
        proc, out = self.run_compare(directory, "--ours", ours, "--oracle", identity,
                                     "--bone", "リンク4", "--axis", "y")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        _, document = report(os.path.join(directory, "manifest.json"))
        h2 = document["h2"]
        self.assertEqual(h2["status"], "EXECUTED", h2)
        self.assertEqual(h2["verdict"], "PASS", h2)
        self.assertIs(h2["executed"], True)
        self.assertEqual([c["id"] for c in h2["criteria"]], ["amplitude", "decay_tau", "dominant_frequency"])
        for criterion in h2["criteria"]:
            self.assertEqual(criterion["verdict"], "PASS", criterion)
            self.assertAlmostEqual(criterion["ratio"], 1.0, places=9)
            self.assertEqual(len(criterion["thresholds"]), 2, criterion)
        self.assertIs(h2["synthetic"], True)
        text = run_mmdm("report", "--artifacts", os.path.join(directory, "manifest.json")).stdout
        self.assertIn("H2 PASS", text)
        self.assertIn("synthetic", text)
        self.assertNotIn("not executed", text)
        self.assertNotIn("NOT_EXECUTED", text)

    def test_a_hand_written_h2_json_flips_the_state(self):
        directory = self.fresh_dir()
        manifest = os.path.join(directory, "manifest.json")
        _, before = report(manifest)
        self.assert_not_executed(before)
        self.write_h2(directory, {
            "schema": "mmdm.h2/1",
            "generated_at": "2026-01-01T00:00:00Z",
            "h2_executed": True,
            "not_executed_reason": None,
            "summary": {"verdict": "FAIL", "criteria_total": 1, "passed": 0, "failed": 1, "not_executed": 0},
            "criteria": [{"id": "amplitude", "verdict": "FAIL", "ours": 2.0, "oracle": 1.0, "ratio": 2.0,
                          "thresholds": [0.8, 1.2], "unit": "mmd units", "reason": "too big"}],
        })
        proc, after = report(manifest)
        self.assertEqual(proc.returncode, 0, "a FAIL of H2 does not change the exit code of H1")
        self.assertEqual(after["h2"]["status"], "EXECUTED")
        self.assertEqual(after["h2"]["verdict"], "FAIL")
        self.assertIs(after["h2"]["executed"], True)
        self.assertEqual(after["h2"]["criteria"][0]["ratio"], 2.0)
        self.assertEqual(after["h2"]["criteria"][0]["thresholds"], [0.8, 1.2])
        os.remove(os.path.join(directory, "h2.json"))
        _, again = report(manifest)
        self.assert_not_executed(again)


class H2ExitCodePolicyTest(H2Case):
    @staticmethod
    def _h2(verdict):
        return {"schema": "mmdm.h2/1", "h2_executed": True,
                "summary": {"verdict": verdict, "criteria_total": 1, "passed": 1 if verdict == "PASS" else 0,
                            "failed": 0 if verdict == "PASS" else 1, "not_executed": 0},
                "criteria": [{"id": "amplitude", "verdict": verdict, "ratio": 1.0, "thresholds": [0.8, 1.2]}]}

    def test_h2_fail_without_the_switch_is_still_rc0(self):
        directory = self.fresh_dir()
        self.write_h2(directory, self._h2("FAIL"))
        proc, document = report(os.path.join(directory, "manifest.json"))
        self.assertEqual(proc.returncode, 0, "by default (ADR-0001: H1 hard, H2 soft) the rc is decided by H1 alone")
        self.assertEqual(document["h2"]["verdict"], "FAIL")
        self.assertEqual(document["h1"]["verdict"], "PASS")
        self.assertIs(document["require_h2"], False)
        self.assertIn("h1 only", document["exit_code_policy"])
        self.assertIs(document["ok"], True)

    def test_h2_fail_with_the_switch_is_rc1(self):
        directory = self.fresh_dir()
        self.write_h2(directory, self._h2("FAIL"))
        proc, document = report(os.path.join(directory, "manifest.json"), "--require-h2", "1")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertEqual(document["h1"]["verdict"], "PASS", "the verdict itself did not change; what changed is the exit-code policy")
        self.assertEqual(document["h2"]["verdict"], "FAIL")
        self.assertIs(document["ok"], False)
        self.assertIs(document["require_h2"], True)
        self.assertIn("--require-h2", document["exit_code_policy"])
        self.assertIn("--require-h2 is on and H2 is EXECUTED/FAIL", proc.stderr)
        text = run_mmdm("report", "--artifacts", os.path.join(directory, "manifest.json"), "--require-h2", "1")
        self.assertEqual(text.returncode, 1)
        self.assertIn("exit code policy: H1 and H2", text.stdout)
        self.assertIn("--require-h2 is on and H2 is EXECUTED/FAIL", text.stdout)

    def test_h2_not_executed_with_the_switch_is_rc1(self):
        directory = self.fresh_dir()
        proc, document = report(os.path.join(directory, "manifest.json"), "--require-h2", "1")
        self.assertEqual(proc.returncode, 1, "'did not run' is the easiest thing to mistake for 'no problem', so with the switch on it has to block as well")
        self.assertEqual(document["h2"]["status"], "NOT_EXECUTED")
        self.assertEqual(document["h1"]["verdict"], "PASS")
        self.assertIs(document["ok"], False)
        text = run_mmdm("report", "--artifacts", os.path.join(directory, "manifest.json"), "--require-h2", "1").stdout
        self.assertIn("exit code policy: H1 and H2", text)
        self.assertIn("not executed", text)

    def test_h2_pass_with_the_switch_is_rc0(self):
        directory = self.fresh_dir()
        self.write_h2(directory, self._h2("PASS"))
        proc, document = report(os.path.join(directory, "manifest.json"), "--require-h2", "1")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIs(document["require_h2"], True)
        self.assertIs(document["ok"], True)

    def test_explicit_zero_is_the_same_as_the_default(self):
        directory = self.fresh_dir()
        self.write_h2(directory, self._h2("FAIL"))
        proc, document = report(os.path.join(directory, "manifest.json"), "--require-h2", "0")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIs(document["require_h2"], False)

    def test_a_bad_switch_value_is_rejected(self):
        #   --require-h2 那一格在声明里是 switch：一段不是开关的文本由**参数表**具名拒绝
        #   （rc=2：拒绝 = 什么都没做），不是跑到一半才发现。判的还是"写错要点名"。
        directory = self.fresh_dir()
        proc = run_mmdm("report", "--artifacts", os.path.join(directory, "manifest.json"), "--require-h2", "maybe")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("--require-h2 must be a switch", proc.stderr or proc.stdout)

    def test_h1_fail_still_fails_without_the_switch(self):
        directory = self.fresh_dir()
        manifest = os.path.join(directory, "manifest.json")
        raw = os.path.join(directory, "samples.jsonl")
        patched = os.path.join(directory, "samples-over-limit.jsonl")
        proc = run_mmdm("dump_bones", "--model", MODEL, "--motion", MOTION, "--start", "0", "--end", "30",
                        "--output", raw, "--format", "json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        with open(raw, "r", encoding="utf-8") as source, open(patched, "w", encoding="utf-8",
                                                              newline="\n") as target:
            for line in source:
                sample = json.loads(line)
                if sample["frame"] == 5:
                    sample["m"][3] += 50.0
                target.write(json.dumps(sample, ensure_ascii=False, separators=(",", ":")) + "\n")
        proc, document = report(manifest, "--samples", patched)
        self.assertEqual(proc.returncode, 1, proc.stdout)
        self.assertEqual(document["h1"]["verdict"], "FAIL")
        failed = [c["id"] for c in document["h1"]["criteria"] if c["verdict"] == "FAIL"]
        self.assertIn("displacement_bounded", failed, failed)
        self.assertIn("velocity_bounded", failed, failed)
        self.assertGreater(document["h1"]["stats"]["max_displacement"], 5.0, document["h1"]["stats"])
        self.assertIs(document["require_h2"], False)


class H2PathTest(H2Case):
    def test_default_lookup_is_next_to_the_manifest(self):
        directory = self.fresh_dir()
        self.write_h2(directory, {"schema": "mmdm.h2/1", "h2_executed": True, "summary": {"verdict": "PASS"},
                                  "criteria": []})
        _, document = report(os.path.join(directory, "manifest.json"))
        self.assertEqual(document["h2"]["status"], "EXECUTED")

    def test_manifest_directory_wins_over_the_cwd(self):
        directory = self.fresh_dir()
        self.write_h2(directory, {"schema": "mmdm.h2/1", "h2_executed": True, "summary": {"verdict": "FAIL"},
                                  "criteria": []})
        elsewhere = os.path.join(TMP, "cwd-decoy")
        os.makedirs(elsewhere, exist_ok=True)
        self.write_h2(elsewhere, {"schema": "mmdm.h2/1", "h2_executed": True, "summary": {"verdict": "PASS"},
                                  "criteria": []})
        _, document = report(os.path.join(directory, "manifest.json"), cwd=elsewhere)
        self.assertEqual(document["h2"]["verdict"], "FAIL", "it has to use the copy that sits next to the manifest")

    def test_cwd_is_the_fallback(self):
        directory = self.fresh_dir()
        elsewhere = os.path.join(TMP, "cwd-fallback")
        os.makedirs(elsewhere, exist_ok=True)
        self.write_h2(elsewhere, {"schema": "mmdm.h2/1", "h2_executed": True, "summary": {"verdict": "PASS"},
                                  "criteria": []})
        _, document = report(os.path.join(directory, "manifest.json"), cwd=elsewhere)
        self.assertEqual(document["h2"]["status"], "EXECUTED")

    def test_explicit_h2_path(self):
        directory = self.fresh_dir()
        custom = os.path.join(TMP, "explicit-h2.json")
        with open(custom, "w", encoding="utf-8", newline="\n") as handle:
            json.dump({"schema": "mmdm.h2/1", "h2_executed": True, "summary": {"verdict": "FAIL"}, "criteria": []},
                      handle)
        _, document = report(os.path.join(directory, "manifest.json"), "--h2", custom)
        self.assertEqual(document["h2"]["verdict"], "FAIL")
        self.assertEqual(document["h2"]["path"], custom)


if __name__ == "__main__":
    unittest.main()
