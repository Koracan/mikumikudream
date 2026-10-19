#!/usr/bin/env python3
# 本模块只起 mmdm.exe，不起窗口，所以不写窗口声明、也不占冷启预算那一笔。
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import fixture_bytes  # noqa: E402  资产读写的唯一实现：判据只读夹具，改动只在副本上

import tmp_root

from physics_invariants_support import (MODEL,
                                        MOTION,
                                        TMP,
                                        cli_exe,
                                        lex_lines,
                                        load_pairs,
                                        patch_pairs,
                                        probe_cli,
                                        run_cli,
                                        text_of,
                                        timeline_dump)


DT_ENTRY_FILES = ("src/eval/skeleton_evaluator.cpp", "src/eval/dump_bones_operator.cpp",
                  "src/eval/eval_probe_operator.cpp", "src/export/export_abc_operator.cpp",
                  "src/bake/bake_operator.cpp",
                  "src/session/timeline.cpp", "src/session/timeline_world.cpp",
                  "src/session/timeline_edit.cpp", "src/session/timeline_digest.cpp",
                  "src/session/timeline_run.cpp", "src/session/timeline_internal.h",
                  "src/physics/physics_driver.h", "src/physics/physics_probe_operator.cpp")
DT_DIVISION = re.compile(r"1\.0?\s*/")


def hand_rolled_dt_offenders(pairs):
    offenders = []
    for rel, text in pairs:
        _no_comments, code_only = lex_lines(text)
        for index, line in enumerate(code_only):
            if "frame_rate" not in line and "substep" not in line:
                continue
            if DT_DIVISION.search(line):
                offenders.append("%s:%d computed dt itself again (dt may only be computed by resolve_physics_inputs()): %s"
                                 % (rel, index + 1, line.strip()))
    return offenders



SUBSTEPS_PROBE_DEFAULT = 4
SUBSTEPS_PROBE_EXPLICIT = 2
SUBSTEPS_PROBE_FRAMES = 5
SUBSTEPS_PROBE_DIR = os.path.join(TMP, "substeps-probe")
SUBSTEPS_PROBE_PROFILE = os.path.join(SUBSTEPS_PROBE_DIR, "profiles", "sub4.json")


def substeps_probe_profile():
    os.makedirs(os.path.dirname(SUBSTEPS_PROBE_PROFILE), exist_ok=True)
    with open(os.path.join(ROOT, "profiles", "stable.json"), encoding="utf-8") as handle:
        document = json.load(handle)
    document["substeps"]["default"] = SUBSTEPS_PROBE_DEFAULT
    with open(SUBSTEPS_PROBE_PROFILE, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(document, handle, ensure_ascii=False, indent=2)
    return SUBSTEPS_PROBE_PROFILE


def substeps_probe_cli(name, *argv):
    return subprocess.run([cli_exe(), name, *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", cwd=ROOT)


def probe_timeline_dump(name, *argv):
    path = os.path.join(SUBSTEPS_PROBE_DIR, name + ".json")
    if os.path.isfile(path):
        os.remove(path)
    proc = run_cli("timeline_dump", "--output", path, "--model", MODEL, "--motion", MOTION,
                   "--scrub", "0,1", *argv)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def entry_substeps(profile, substeps=None, tag="probe"):
    os.makedirs(SUBSTEPS_PROBE_DIR, exist_ok=True)
    extra = ["--substeps", str(substeps)] if substeps is not None else []
    frames = str(SUBSTEPS_PROBE_FRAMES - 1)
    got, failures = {}, []

    def record(entry, proc, value, where):
        if proc.returncode != 0:
            failures.append("%s（%s) rc=%d:\n%s" % (entry, where, proc.returncode, text_of(proc)[-800:]))
            return
        if value is None:
            failures.append("%s（%s) does not write N into %s" % (entry, where, where))
            return
        got[entry] = value

    proc = substeps_probe_cli("dump_bones", "--model", MODEL, "--motion", MOTION, "--start", "0", "--end", frames,
                     "--profile", profile, "--output", os.path.join(SUBSTEPS_PROBE_DIR, tag + "-dump.jsonl"),
                     *extra)
    match = re.search(r"(\d+) substep\(s\)", text_of(proc))
    record("dump_bones", proc, int(match.group(1)) if match else None, "the 'N substep(s)'")

    bake_dir = os.path.join(SUBSTEPS_PROBE_DIR, tag + "-bake")
    proc = substeps_probe_cli("bake", "--model", MODEL, "--motion", MOTION, "--start", "0", "--end", frames,
                     "--output-dir", bake_dir, "--profile", profile, *extra)
    manifest = os.path.join(bake_dir, "manifest.json")
    record("bake", proc, read_json(manifest)["physics"]["substeps"] if os.path.isfile(manifest) else None,
           "manifest.json 的 physics.substeps")

    abc_manifest = os.path.join(SUBSTEPS_PROBE_DIR, tag + "-abc.manifest.json")
    proc = substeps_probe_cli("export_abc", "--model", MODEL, "--motion", MOTION, "--start", "0", "--end", frames,
                     "--profile", profile, "--output", os.path.join(SUBSTEPS_PROBE_DIR, tag + "-abc.abc"),
                     "--manifest", abc_manifest, *extra)
    record("export_abc", proc, read_json(abc_manifest)["physics"]["substeps"] if os.path.isfile(abc_manifest) else None,
           "--manifest 的 physics.substeps")

    probe_json = os.path.join(SUBSTEPS_PROBE_DIR, tag + "-physics-probe.json")
    proc = substeps_probe_cli("physics_probe", "--synthetic", "chain-clean", "--frames", str(SUBSTEPS_PROBE_FRAMES),
                     "--profile", profile, "--output", probe_json, *extra)
    record("physics_probe", proc, read_json(probe_json)["run"]["substeps"] if os.path.isfile(probe_json) else None,
           "--output 的 run.substeps")

    eval_json = os.path.join(SUBSTEPS_PROBE_DIR, tag + "-eval-probe.json")
    proc = substeps_probe_cli("eval_probe", "--model", MODEL, "--motion", MOTION, "--frames", str(SUBSTEPS_PROBE_FRAMES),
                     "--profile", profile, "--output", eval_json, *extra)
    record("eval_probe", proc, read_json(eval_json)["run"]["substeps"] if os.path.isfile(eval_json) else None,
           "--output 的 run.substeps")

    proc, data = probe_timeline_dump(tag + "-timeline", "--profile", profile, *extra)
    record("timeline_dump", proc, data.get("substeps") if data else None, "timeline_dump 的 substeps")

    if failures:
        raise AssertionError("these entry points give no N (so one profile and one discretisation cannot be judged):\n  "
                             + "\n  ".join(failures))
    return got


class OneProfileOneSubstepCountAtEveryEntryTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.profile = substeps_probe_profile()
        cls.default_runs = entry_substeps(cls.profile, None, "default")
        cls.explicit_runs = entry_substeps(cls.profile, SUBSTEPS_PROBE_EXPLICIT, "explicit")
        print("[T77] 子步默认值探针（profile 默认 %d，allowed [1, 2, 4]）：不给 --substeps %s；"
              "--substeps %d %s"
              % (SUBSTEPS_PROBE_DEFAULT, sorted(cls.default_runs.items()),
                 SUBSTEPS_PROBE_EXPLICIT, sorted(cls.explicit_runs.items())))

    def test_no_entry_has_its_own_substep_default(self):
        wrong = {entry: value for entry, value in self.default_runs.items()
                 if value != SUBSTEPS_PROBE_DEFAULT}
        self.assertEqual(wrong, {},
                         "这些入口没有采纳 profile 自己的默认 N=%d，而是用了自己的常量 %s："
                         "同一份 profile 于是在入口之间是两个离散化（profiles/stable.json 的 notes "
                         "自己写着换了 N 就不要指望逐帧一致）"
                         % (SUBSTEPS_PROBE_DEFAULT, wrong))

    def test_every_entry_agrees_on_the_same_n(self):
        values = sorted(set(self.default_runs.values()))
        self.assertEqual(values, [SUBSTEPS_PROBE_DEFAULT],
                         "the N differs across entry points: %s" % sorted(self.default_runs.items()))

    def test_an_explicit_substeps_still_wins_at_every_entry(self):
        wrong = {entry: value for entry, value in self.explicit_runs.items()
                 if value != SUBSTEPS_PROBE_EXPLICIT}
        self.assertEqual(wrong, {},
                         "the explicit --substeps %d does not take effect on these entry points (what was read is not this run N): %s"
                         % (SUBSTEPS_PROBE_EXPLICIT, wrong))


if __name__ == "__main__":
    unittest.main(verbosity=2)
