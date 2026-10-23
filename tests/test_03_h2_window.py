"""票 17：删了 3 条。「默认窗口与显式 auto 逐格相同」是「默认窗口就是 auto 规则」那条的第二个样本；「--window 30 也改数」与 --window 0 那条是同一个旋钮的另一个值；「没有 window 段的旧 h2.json 仍然可用」是旧物的兼容验收（一次性）。重新立的条件：产品把「这份 h2.json 是哪一版」做成答案里的一格（版本格），那时旧文档的兼容才有判据可判。"""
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
COMPARE = os.path.join(ROOT, "scripts", "h2_compare.py")
SYNTHETIC = os.path.join(ROOT, "assets", "oracle", "synthetic")
BASELINE = os.path.join(SYNTHETIC, "chain-hang.dump_bones.jsonl")
CONTROL_OURS = os.path.join(SYNTHETIC, "control-ours.jsonl")
TMP = tmp_root.tmp_dir("t03-h2-window")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")


def run_tool(argv):
    return subprocess.run([PYTHON, *argv], stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=ROOT,
                          encoding="utf-8", errors="replace")


def run_mmdm(*argv):
    return subprocess.run([MMDM, *argv], stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=ROOT,
                          encoding="utf-8", errors="replace")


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

    def test_negative_window_is_a_usage_error(self):
        out = os.path.join(TMP, "h2-negative.json")
        if os.path.exists(out):
            os.remove(out)
        proc = run_tool([COMPARE, "--ours", BASELINE, "--oracle", CONTROL_OURS, "--json", out,
                         "--bone", "リンク4", "--axis", "y", "--window", "-1"])
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertFalse(os.path.isfile(out), "a usage error must not write h2.json")

    def test_h2_json_carries_the_frame_zero_cell(self):
        window = self.default["window"]
        self.assertIs(window["frame_zero_absolute_not_comparable"], True, window)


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

    def test_an_unexecuted_h2_report_says_so_and_carries_no_window(self):
        directory = os.path.join(TMP, "no-h2")
        shutil.rmtree(directory, ignore_errors=True)
        shutil.copytree(self.base, directory)
        manifest = os.path.join(directory, "manifest.json")
        proc = run_mmdm("report", "--artifacts", manifest, "--format", "json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        document = json.loads(proc.stdout.strip().splitlines()[-1])
        self.assertEqual(document["h2"]["status"], "NOT_EXECUTED", document["h2"])
        self.assertIsNone(document["h2"]["window"], document["h2"])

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
        proc = run_mmdm("report", "--artifacts", manifest, "--format", "json")
        document = json.loads(proc.stdout.strip().splitlines()[-1])
        h2 = document["h2"]
        self.assertEqual(h2["status"], "EXECUTED", h2)
        self.assertTrue(h2["window"]["explicit"] is False, h2["window"])
        self.assertEqual(h2["window"]["frames_dropped"], 61 // 6, h2["window"])
        self.assertEqual(h2["window"]["frames_analyzed"], 61 - 61 // 6, h2["window"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
