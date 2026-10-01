#!/usr/bin/env python3
import json
import os
import re
import shutil
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
TMP = os.path.join(ROOT, "build", "test-tmp", "t23-flag-scope")
MODEL = os.path.join("assets", "fixtures", "single-body-drop.pmx")
MOTION = os.path.join("assets", "fixtures", "single-body-drop.vmd")
START, END = 0, 30


def run_mmdm(*argv, cwd=None, timeout=600):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=cwd or ROOT)


def bake(out_dir):
    os.makedirs(out_dir, exist_ok=True)
    proc = run_mmdm("bake", "--model", MODEL, "--motion", MOTION, "--output-dir", out_dir,
                    "--profile", "stable", "--substeps", "2", "--start", str(START), "--end", str(END))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    return os.path.join(out_dir, "manifest.json"), os.path.join(out_dir, "single-body-drop_baked.vmd")


def report_json(manifest, *extra):
    proc = run_mmdm("report", "--artifacts", manifest, "--format", "json", *extra)
    document = None
    if proc.stdout.strip():
        try:
            document = json.loads(proc.stdout.strip().splitlines()[-1])
        except ValueError:
            document = None
    return proc, document


_PRODUCTS = {}


def products():
    if _PRODUCTS:
        return _PRODUCTS
    if os.path.isdir(TMP):
        shutil.rmtree(TMP)
    os.makedirs(TMP)
    manifest, baked_vmd = bake(os.path.join(TMP, "drop"))
    bones = os.path.join(TMP, "bones.jsonl")
    proc = run_mmdm("dump_bones", "--model", MODEL, "--motion", baked_vmd, "--start", str(START),
                    "--end", str(END), "--output", bones, "--format", "json")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    never_stops = os.path.join(TMP, "never-stops.jsonl")
    with open(bones, "r", encoding="utf-8") as source, open(never_stops, "w", encoding="utf-8",
                                                           newline="\n") as target:
        for line in source:
            sample = json.loads(line)
            if sample["bone"] == "落下物":
                sample["m"][7] += 0.05 * sample["frame"]
            target.write(json.dumps(sample, ensure_ascii=False, separators=(",", ":")) + "\n")
    _PRODUCTS.update({"manifest": manifest, "bones": bones, "never_stops": never_stops})
    return _PRODUCTS


class OutOfScopeFlagGuardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = products()["manifest"]

    def test_h1_mode_with_verify_is_rejected_and_names_flag_and_requirement(self):
        proc = run_mmdm("report", "--verify", self.manifest, "--h1-mode", "replay")
        text = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 2, text)
        self.assertIn("--h1-mode", text)
        self.assertIn("--artifacts", text, "报错必须说清它需要什么才能生效")
        self.assertIn("no effect", text)
        self.assertNotIn("[OK]", proc.stdout, "不许一边报错一边留一行绿色")

    def test_every_h1_only_flag_is_rejected_with_verify(self):
        for flag, value in (("--velocity-limit", "1"), ("--converge-limit", "0.5"),
                            ("--displacement-limit", "10"), ("--penetration-limit", "1"),
                            ("--penetration-tolerance", "0.05"), ("--persistent-frames", "10"),
                            ("--absolute-speed", "1"), ("--model", MODEL), ("--samples", self.manifest)):
            proc = run_mmdm("report", "--verify", self.manifest, flag, value)
            text = proc.stdout + proc.stderr
            self.assertEqual(proc.returncode, 2, "%s: %s" % (flag, text))
            self.assertIn(flag, text, text)
            self.assertIn("--artifacts", text, text)

    def test_flags_of_other_modes_are_rejected_too(self):
        proc = run_mmdm("report", "--manifest", self.manifest, "--output", os.path.join(TMP, "out.json"))
        text = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 2, text)
        self.assertIn("--output", text)
        self.assertIn("--artifacts", text)
        proc = run_mmdm("report", "--verify", self.manifest, "--from", self.manifest)
        text = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 2, text)
        self.assertIn("--from", text)
        self.assertIn("--compose", text)

    def test_an_empty_value_is_not_silently_dropped(self):
        proc = run_mmdm("report", "--verify", self.manifest, "--h1-mode", "")
        text = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 2, text)
        self.assertIn("--h1-mode", text)
        self.assertIn("empty value", text)

    def test_plain_verify_is_unchanged(self):
        proc = run_mmdm("report", "--verify", self.manifest)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("[OK] report --verify", proc.stdout)

    def test_plain_artifacts_is_unchanged(self):
        proc, document = report_json(self.manifest)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("h1", document)
        self.assertEqual(document["h1"]["mode"], "stability")


class ExitCodeIsTheVerdictTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = products()["manifest"]
        cls.never_stops = products()["never_stops"]

    def test_the_h1_section_is_really_there_in_text_mode(self):
        proc = run_mmdm("report", "--artifacts", self.manifest, "--samples", self.never_stops,
                        "--h1-mode", "replay")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("[INFO] H1 PASS", proc.stdout)
        self.assertIn("H1 mode: replay", proc.stdout)
        self.assertIn("H1 criterion", proc.stdout)

    def test_the_exit_code_follows_the_verdict_not_the_run(self):
        stability_proc, stability = report_json(self.manifest, "--samples", self.never_stops)
        self.assertEqual(stability_proc.returncode, 1, stability_proc.stdout + stability_proc.stderr)
        self.assertEqual(stability["h1"]["verdict"], "FAIL")
        self.assertEqual(stability["h1"]["mode"], "stability")

        replay_proc, replay = report_json(self.manifest, "--samples", self.never_stops, "--h1-mode", "replay")
        self.assertEqual(replay_proc.returncode, 0, replay_proc.stdout + replay_proc.stderr)
        self.assertEqual(replay["h1"]["verdict"], "PASS")
        tight_proc, tight = report_json(self.manifest, "--samples", self.never_stops, "--h1-mode", "replay",
                                        "--velocity-limit", "1")
        self.assertEqual(tight_proc.returncode, 1, tight_proc.stdout + tight_proc.stderr)
        self.assertEqual(tight["h1"]["verdict"], "FAIL")
        self.assertIn("velocity_bounded", [c["id"] for c in tight["h1"]["criteria"] if c["verdict"] == "FAIL"])


class HelpStatesTheConstraintTest(unittest.TestCase):
    def test_help_names_the_entry_point_a_scoped_flag_needs(self):
        for argv in (("--help", "report"), ("report", "--help"), ("help", "report")):
            proc = run_mmdm(*argv)
            self.assertEqual(proc.returncode, 0, "%r -> %s%s" % (argv, proc.stdout, proc.stderr))
            self.assertIn("only honored by --artifacts <manifest.json>", proc.stdout)
        proc = run_mmdm("report", "--help")
        lines = [line for line in proc.stdout.splitlines() if re.match(r"^\s+--h1-mode\b", line)]
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("--artifacts", lines[0])
        lines = [line for line in proc.stdout.splitlines() if re.match(r"^\s+--velocity-limit\b", line)]
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("--artifacts", lines[0])

    def test_extra_arguments_after_help_are_rejected_not_dropped(self):
        proc = run_mmdm("--help", "report", "junk")
        text = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 2, text)
        self.assertIn("junk", text)
        proc = run_mmdm("--help", "report")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("only honored by --artifacts", proc.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
