#!/usr/bin/env python3
import json
import os
import re
import shutil
import subprocess
import unittest

import tmp_root

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
TMP = tmp_root.tmp_dir("t29-silent-flags")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
PROFILE = os.path.join(ROOT, "profiles", "stable.json")
DROP = os.path.join(FIXTURES, "single-body-drop.pmx")
DROP_MOTION = os.path.join(FIXTURES, "single-body-drop.vmd")
PENDULUM = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
PENDULUM_MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
CHAIN = os.path.join(FIXTURES, "chain-hang.pmx")
CHAIN_MOTION = os.path.join(FIXTURES, "chain-hang.vmd")


def run_mmdm(*argv):
    os.makedirs(TMP, exist_ok=True)
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT)


def text_of(proc):
    return proc.stdout + proc.stderr


def out_path(name):
    os.makedirs(TMP, exist_ok=True)
    return os.path.join(TMP, name)


def read_bytes(path):
    with open(path, "rb") as fh:
        return fh.read()



# 没有 --profile 时各入口语义就不同（bake 用内置默认 profile 推进物理，dump_bones/export_abc/GUI 是空步进器）
ILLEGAL_SUBSTEPS = ("3", "1024")
ALLOWED_SUBSTEPS = ("2", "4")
NOT_A_COUNT = ("0", "abc")
REFUSAL_HEAD = ("--substeps %s is not allowed by the profile 'stable' (allowed [1, 2, 4]): the substep count "
                "is the physical discretisation, so a value outside the profile would make the result "
                "incomparable with anything recorded")
REFUSAL_ENTRIES = ("dump_bones", "bake", "export_abc", "physics_probe", "eval_probe")

def matrix_physics_probe(substeps):
    out = out_path("matrix-probe-%s.json" % substeps)
    if os.path.exists(out):
        os.remove(out)
    return run_mmdm("physics_probe", "--model", PENDULUM, "--frames", "3",
                    "--profile", "stable", "--substeps", substeps, "--output", out), out


def matrix_eval_probe(substeps):
    out = out_path("matrix-eval-%s.json" % substeps)
    if os.path.exists(out):
        os.remove(out)
    return run_mmdm("eval_probe", "--model", PENDULUM, "--motion", PENDULUM_MOTION, "--frames", "3",
                    "--profile", "stable", "--substeps", substeps, "--output", out), out


def matrix_bake(substeps):
    target = out_path("matrix-bake-%s" % substeps)
    shutil.rmtree(target, ignore_errors=True)
    proc = run_mmdm("bake", "--model", PENDULUM, "--motion", PENDULUM_MOTION, "--output-dir", target,
                    "--start", "0", "--end", "3", "--profile", "stable", "--substeps", substeps)
    return proc, os.path.join(target, "manifest.json")


def matrix_export_abc(substeps):
    manifest = out_path("matrix-abc-%s.manifest.json" % substeps)
    if os.path.exists(manifest):
        os.remove(manifest)
    proc = run_mmdm("export_abc", "--model", PENDULUM, "--motion", PENDULUM_MOTION, "--start", "0", "--end", "3",
                    "--profile", "stable", "--substeps", substeps,
                    "--output", out_path("matrix-abc-%s.abc" % substeps), "--manifest", manifest)
    return proc, manifest


def matrix_timeline_dump(substeps):
    path = out_path("matrix-timeline-%s.json" % substeps)
    if os.path.isfile(path):
        os.remove(path)
    proc = run_mmdm("timeline_dump", "--output", path, "--model", PENDULUM,
                    "--motion", PENDULUM_MOTION, "--scrub", "0,1", "--profile", "stable",
                    "--substeps", substeps)
    return proc, path


MATRIX_ENTRIES = {
    "dump_bones": lambda s: (run_mmdm("dump_bones", "--model", PENDULUM, "--motion", PENDULUM_MOTION,
                                      "--start", "0", "--end", "3", "--profile", "stable", "--substeps", s,
                                      "--output", out_path("matrix-dump-%s.jsonl" % s)),
                             out_path("matrix-dump-%s.jsonl" % s)),
    "bake": matrix_bake,
    "export_abc": matrix_export_abc,
    "physics_probe": matrix_physics_probe,
    "eval_probe": matrix_eval_probe,
    "timeline_dump": matrix_timeline_dump,
}


def recorded_substeps(entry, substeps, proc, artifact):
    text = text_of(proc)
    if entry == "dump_bones":
        match = re.search(r"(\d+) substep\(s\)", text)
        return int(match.group(1)) if match else None
    if entry == "timeline_dump":
        if not os.path.isfile(artifact):
            return None
        with open(artifact, encoding="utf-8") as handle:
            return json.load(handle).get("substeps")
    if entry in ("bake", "export_abc"):
        if not os.path.isfile(artifact):
            return None
        with open(artifact, encoding="utf-8") as handle:
            return json.load(handle)["physics"]["substeps"]
    if os.path.isfile(artifact):
        with open(artifact, encoding="utf-8") as handle:
            return json.load(handle)["run"]["substeps"]
    return None


class IllegalSubstepsIsRefusedAtEveryEntryTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.table = {}
        for substeps in ALLOWED_SUBSTEPS + ILLEGAL_SUBSTEPS + NOT_A_COUNT:
            row = {}
            for entry, run in sorted(MATRIX_ENTRIES.items()):
                proc, artifact = run(substeps)
                row[entry] = (proc, text_of(proc), recorded_substeps(entry, substeps, proc, artifact))
            cls.table[substeps] = row
        judged = sorted(cls.table["2"])
        print("[T29] over-privileged N matrix: entries %s; allowed %s -> accepted; illegal %s -> refused; not a number %s -> refused"
              % (judged, list(ALLOWED_SUBSTEPS), list(ILLEGAL_SUBSTEPS), list(NOT_A_COUNT)))
        for substeps in ILLEGAL_SUBSTEPS + NOT_A_COUNT:
            print("[T29]   --substeps %-4s -> %s" % (substeps, {e: cls.table[substeps][e][0].returncode
                                                                for e in judged}))

    def test_the_matrix_judged_every_entry_it_can(self):
        for entry in REFUSAL_ENTRIES:
            self.assertIn(entry, self.table["2"],
                          "the matrix is missing the CLI entry %s (then this criterion is speaking on its behalf): %s"
                          % (entry, sorted(self.table["2"])))

    def test_an_allowed_substeps_is_accepted_everywhere_and_really_used(self):
        for substeps in ALLOWED_SUBSTEPS:
            for entry, (proc, text, recorded) in sorted(self.table[substeps].items()):
                with self.subTest(substeps=substeps, entry=entry):
                    self.assertEqual(proc.returncode, 0, "%s --substeps %s has to be accepted:\n%s"
                                     % (entry, substeps, text))
                    self.assertEqual(recorded, int(substeps),
                                     "%s took --substeps %s but the product records %r (that means it was silently ignored)"
                                     % (entry, substeps, recorded))

    def test_an_illegal_substeps_is_refused_at_every_entry(self):
        for substeps in ILLEGAL_SUBSTEPS:
            for entry, (proc, text, _recorded) in sorted(self.table[substeps].items()):
                with self.subTest(substeps=substeps, entry=entry):
                    self.assertNotEqual(proc.returncode, 0,
                                        "%s took the over-privileged --substeps %s (rc=0) -- the same illegal combination gets "
                                        "two conclusions at different entries:\n%s" % (entry, substeps, text))
                    self.assertIn("--substeps", text, "the refusal of %s does not name the flag:\n%s" % (entry, text))
                    self.assertIn("'stable'", text, "the refusal of %s does not name the profile:\n%s" % (entry, text))
                    self.assertIn("[1, 2, 4]", text, "the refusal of %s does not name the allowed set:\n%s" % (entry, text))

    def test_the_cli_entries_refuse_with_the_same_sentence(self):
        for substeps in ILLEGAL_SUBSTEPS:
            for entry in REFUSAL_ENTRIES:
                proc, text, _recorded = self.table[substeps][entry]
                with self.subTest(substeps=substeps, entry=entry):
                    self.assertNotEqual(proc.returncode, 0, text)
                    self.assertIn(REFUSAL_HEAD % substeps, text,
                                  "the refusal of %s is not the same sentence as the one at another entry:\n%s" % (entry, text))

    def test_a_value_that_is_not_a_count_is_refused_everywhere(self):
        for substeps in NOT_A_COUNT:
            for entry, (proc, text, _recorded) in sorted(self.table[substeps].items()):
                with self.subTest(substeps=substeps, entry=entry):
                    self.assertNotEqual(proc.returncode, 0, "%s took --substeps %r:\n%s"
                                        % (entry, substeps, text))
                    self.assertIn("--substeps", text, text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
