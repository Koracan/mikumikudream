import json
import os
import shutil
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
PYTHON = sys.executable
COMPARE = os.path.join(ROOT, "scripts", "h2_compare.py")
SYNTHETIC = os.path.join(ROOT, "assets", "oracle", "synthetic")
BASELINE = os.path.join(SYNTHETIC, "chain-hang.dump_bones.jsonl")
CONTROL_OURS = os.path.join(SYNTHETIC, "control-ours.jsonl")
TMP = os.path.join(ROOT, "build", "test-tmp", "t03-h2-window")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
FRAME_ZERO_SENTENCE = "the absolute values of frame 0 are not comparable"


def run_tool(argv, timeout=600):
    return subprocess.run([PYTHON, *argv], stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=ROOT,
                          encoding="utf-8", errors="replace", timeout=timeout)


def run_mmdm(*argv, timeout=600):
    return subprocess.run([MMDM, *argv], stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=ROOT,
                          encoding="utf-8", errors="replace", timeout=timeout)


def compare(tag, ours, oracle, *extra):
    out = os.path.join(TMP, "h2-%s.json" % tag)
    proc = run_tool([COMPARE, "--ours", ours, "--oracle", oracle, "--json", out,
                     "--generated-at", "2026-01-01T00:00:00Z", "--bone", "リンク4", "--axis", "y", *extra])
    payload = None
    if os.path.isfile(out):
        with open(out, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
    return proc, payload


class WindowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        shutil.rmtree(TMP, ignore_errors=True)
        os.makedirs(TMP)
        cls.default_proc, cls.default = compare("default", BASELINE, CONTROL_OURS)
        cls.zero_proc, cls.zero = compare("zero", BASELINE, CONTROL_OURS, "--window", "0")
        cls.auto_proc, cls.auto = compare("auto", BASELINE, CONTROL_OURS)

    def verdicts(self, payload):
        return {c["id"]: c["verdict"] for c in payload["criteria"]}

    def test_the_default_window_is_a_whole_envelope_segment(self):
        self.assertIn("window", self.default, "h2.json has to carry a window section (the optional extension of ticket 03)")
        window = self.default["window"]
        self.assertEqual(window["frames_aligned"], 61, window)
        self.assertEqual(window["frames_dropped"], 61 // 6, window)
        self.assertEqual(window["frames_analyzed"], 61 - 61 // 6, window)
        self.assertEqual(window["first_analyzed_frame"], 61 // 6, window)
        self.assertFalse(window["explicit"], window)
        self.assertIn("segments", window, window)
        self.assertEqual(self.default["alignment"]["matched_frames"], 61, self.default["alignment"])
        self.assertEqual(self.default["alignment"]["first_frame"], 0, self.default["alignment"])
        self.assertEqual(self.default["alignment"]["last_frame"], 60, self.default["alignment"])
        self.assertEqual(len(self.default["signal"]["ours_series"]), window["frames_analyzed"])

    def test_the_default_window_is_the_same_as_the_auto_rule(self):
        self.assertEqual(self.default["window"], self.auto["window"])
        self.assertEqual(self.default["criteria"], self.auto["criteria"])

    def test_window_zero_keeps_the_transient(self):
        window = self.zero["window"]
        self.assertEqual(window["frames_dropped"], 0, window)
        self.assertEqual(window["frames_analyzed"], 61, window)
        self.assertEqual(window["first_analyzed_frame"], 0, window)
        self.assertTrue(window["explicit"], window)
        self.assertEqual(self.zero["alignment"]["window_frames_dropped"], 0, self.zero["alignment"])

    def test_the_window_changes_the_conclusion(self):
        default_window = self.default["window"]["frames_dropped"]
        zero_window = self.zero["window"]["frames_dropped"]
        self.assertNotEqual(default_window, zero_window)
        self.assertNotEqual(self.default["criteria"], self.zero["criteria"],
                            "same input, window the only difference: the measured value of the criterion has to differ")
        flipped = [ident for ident in self.verdicts(self.default)
                   if self.verdicts(self.default)[ident] != self.verdicts(self.zero)[ident]]
        self.assertTrue(flipped, "at least one criterion verdict has to flip with the window: %r vs %r"
                        % (self.verdicts(self.default), self.verdicts(self.zero)))
        self.assertEqual(self.verdicts(self.zero)["dominant_frequency"], "FAIL")
        self.assertEqual(self.verdicts(self.default)["dominant_frequency"], "PASS")
        self.assertEqual(self.default["summary"]["verdict"], "FAIL")
        self.assertEqual(self.zero["summary"]["verdict"], "FAIL")
        self.assertEqual(self.default["summary"]["failed"], 1, self.default["summary"])
        self.assertEqual(self.zero["summary"]["failed"], 2, self.zero["summary"])

    def test_an_explicit_smaller_window_changes_the_numbers_too(self):
        proc, payload = compare("win30", BASELINE, CONTROL_OURS, "--window", "30")
        self.assertEqual(payload["window"]["frames_dropped"], 30, payload["window"])
        self.assertEqual(payload["window"]["frames_analyzed"], 31, payload["window"])
        self.assertNotEqual(payload["criteria"], self.default["criteria"])

    def test_negative_window_is_a_usage_error(self):
        out = os.path.join(TMP, "h2-negative.json")
        if os.path.exists(out):
            os.remove(out)
        proc = run_tool([COMPARE, "--ours", BASELINE, "--oracle", CONTROL_OURS, "--json", out,
                         "--bone", "リンク4", "--axis", "y", "--window", "-1"])
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertFalse(os.path.isfile(out), "a usage error must not write h2.json")

    def test_h2_json_and_stdout_carry_the_frame_zero_sentence(self):
        window = self.default["window"]
        self.assertIs(window["frame_zero_absolute_not_comparable"], True, window)
        self.assertIn(FRAME_ZERO_SENTENCE, window["note"], window)
        self.assertIn(FRAME_ZERO_SENTENCE, self.default_proc.stdout, self.default_proc.stdout)
        self.assertIn(FRAME_ZERO_SENTENCE, "\n".join(self.default["notes"]), self.default["notes"])


class ReportWindowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = os.path.join(TMP, "report-base")
        shutil.rmtree(cls.base, ignore_errors=True)
        os.makedirs(cls.base)
        proc = run_mmdm("bake", "--model", os.path.join(FIXTURES, "single-body-drop.pmx"),
                        "--motion", os.path.join(FIXTURES, "single-body-drop.vmd"),
                        "--output-dir", cls.base, "--profile", "stable", "--substeps", "2",
                        "--start", "0", "--end", "30")
        assert proc.returncode == 0, proc.stdout + proc.stderr
        cls.manifest = os.path.join(cls.base, "manifest.json")

    def report(self, *extra):
        proc = run_mmdm("report", "--artifacts", self.manifest, *extra)
        return proc

    def report_json(self):
        proc = self.report("--format", "json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        return json.loads(proc.stdout.strip().splitlines()[-1])

    def test_the_sentence_is_there_even_when_h2_is_not_executed(self):
        directory = os.path.join(TMP, "no-h2")
        shutil.rmtree(directory, ignore_errors=True)
        shutil.copytree(self.base, directory)
        manifest = os.path.join(directory, "manifest.json")
        proc = run_mmdm("report", "--artifacts", manifest)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("H2: not executed", proc.stdout)
        self.assertIn(FRAME_ZERO_SENTENCE, proc.stdout, proc.stdout)
        proc = run_mmdm("report", "--artifacts", manifest, "--format", "json")
        document = json.loads(proc.stdout.strip().splitlines()[-1])
        self.assertEqual(document["h2"]["status"], "NOT_EXECUTED", document["h2"])
        self.assertIsNone(document["h2"]["window"], document["h2"])
        self.assertIn(FRAME_ZERO_SENTENCE, document["h2"]["frame_zero_note"], document["h2"]["frame_zero_note"])

    def test_an_executed_h2_report_carries_the_window(self):
        directory = os.path.join(TMP, "with-h2")
        shutil.rmtree(directory, ignore_errors=True)
        shutil.copytree(self.base, directory)
        out = os.path.join(directory, "h2.json")
        proc = run_tool([COMPARE, "--ours", BASELINE, "--oracle", CONTROL_OURS, "--json", out,
                         "--generated-at", "2026-01-01T00:00:00Z", "--bone", "リンク4", "--axis", "y"])
        self.assertIn(proc.returncode, (0, 1), proc.stdout + proc.stderr)
        manifest = os.path.join(directory, "manifest.json")
        proc = run_mmdm("report", "--artifacts", manifest)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn(FRAME_ZERO_SENTENCE, proc.stdout, proc.stdout)
        self.assertIn("H2 window:", proc.stdout, proc.stdout)
        proc = run_mmdm("report", "--artifacts", manifest, "--format", "json")
        document = json.loads(proc.stdout.strip().splitlines()[-1])
        h2 = document["h2"]
        self.assertEqual(h2["status"], "EXECUTED", h2)
        self.assertTrue(h2["window"]["explicit"] is False, h2["window"])
        self.assertEqual(h2["window"]["frames_dropped"], 61 // 6, h2["window"])
        self.assertEqual(h2["window"]["frames_analyzed"], 61 - 61 // 6, h2["window"])
        self.assertIn(FRAME_ZERO_SENTENCE, h2["frame_zero_note"], h2["frame_zero_note"])

    def test_an_old_h2_json_without_a_window_still_works(self):
        payload = {"schema": "mmdm.h2/1", "h2_executed": True,
                   "summary": {"verdict": "PASS", "criteria_total": 3, "passed": 3, "failed": 0,
                               "not_executed": 0},
                   "criteria": [{"id": "amplitude", "verdict": "PASS", "ratio": 1.0, "thresholds": [0.8, 1.2]}]}
        directory = os.path.join(TMP, "old-h2")
        shutil.rmtree(directory, ignore_errors=True)
        shutil.copytree(self.base, directory)
        with open(os.path.join(directory, "h2.json"), "w", encoding="utf-8", newline="\n") as handle:
            json.dump(payload, handle, ensure_ascii=False, separators=(",", ":"))
        proc = run_mmdm("report", "--artifacts", os.path.join(directory, "manifest.json"), "--format", "json")
        document = json.loads(proc.stdout.strip().splitlines()[-1])
        h2 = document["h2"]
        self.assertEqual(h2["status"], "EXECUTED", h2)
        self.assertEqual(h2["verdict"], "PASS", h2)
        self.assertIsNone(h2["window"], h2)
        self.assertIn(FRAME_ZERO_SENTENCE, h2["frame_zero_note"], h2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
