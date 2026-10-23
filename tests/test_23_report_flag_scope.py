#!/usr/bin/env python3
"""削过（票 05）：原来这里钉的是1 条整条用例（只判一句拼法或标题）；措辞不是产品面（PHILOSOPHY「判据只判事实」、test-disciplines §7/§8），删了的那一半，退出码与答案里的格子留下；产品若把这句话变成答案里的 code 格或标记，理由那一半可以重新立。

票 17：又删了 5 条。「--h1-mode 一条」与「其余模式自己的 flag 一条」收成一条参数化的正控（含 --from 要 --compose 那一条）；「空值不许被悄悄丢掉」判的是那句 empty value；「纯 --verify 不改」与「文本模式里真有 H1 那一节」判的是 stdout 的 [OK] / [INFO] H1 散文，而退出码跟判词走那一条已经判了同一件事。重新立的条件：产品把「这个 flag 属于哪种模式」做成答案里的格子。"""
import json
import os
import re
import shutil
import subprocess
import unittest

import tmp_root

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
TMP = tmp_root.tmp_dir("t23-flag-scope")
MODEL = os.path.join("assets", "fixtures", "single-body-drop.pmx")
MOTION = os.path.join("assets", "fixtures", "single-body-drop.vmd")
START, END = 0, 30


def run_mmdm(*argv, cwd=None):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=cwd or ROOT)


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

    def test_every_out_of_scope_flag_is_rejected_and_names_what_it_needs(self):
        for flag, value in (("--h1-mode", "replay"), ("--velocity-limit", "1"), ("--converge-limit", "0.5"),
                            ("--displacement-limit", "10"), ("--penetration-limit", "1"),
                            ("--penetration-tolerance", "0.05"), ("--persistent-frames", "10"),
                            ("--absolute-speed", "1"), ("--model", MODEL), ("--samples", self.manifest)):
            proc = run_mmdm("report", "--verify", self.manifest, flag, value)
            text = proc.stdout + proc.stderr
            self.assertEqual(proc.returncode, 2, "%s: %s" % (flag, text))
            self.assertIn(flag, text, text)
            self.assertIn("--artifacts", text,
                          "%s: the refusal has to say what makes it take effect: %s" % (flag, text))
        proc = run_mmdm("report", "--verify", self.manifest, "--from", self.manifest)
        text = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 2, text)
        self.assertIn("--from", text)
        self.assertIn("--compose", text)



class ExitCodeIsTheVerdictTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = products()["manifest"]
        cls.never_stops = products()["never_stops"]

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
    def test_extra_arguments_after_help_are_rejected_not_dropped(self):
        proc = run_mmdm("--help", "report", "junk")
        text = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 2, text)
        self.assertIn("junk", text)
        proc = run_mmdm("--help", "report")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
