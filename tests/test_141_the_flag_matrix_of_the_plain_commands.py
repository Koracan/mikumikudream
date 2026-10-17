#!/usr/bin/env python3
"""不带窗口的那几个入口的旗标矩阵：越界组合具名拒绝、改结果的旗标真的改结果（bake / dump_bones / export_abc / physics_probe / eval_spect / selftest）。

搬自下列窗口侧模块（搬的是位置：类、断言、期望值一个字没动）：
  * tests/test_29_silent_flags.py: BakeDestinationConflict, BakeGravityWithPhysicsOff, BakeSubstepsWithPhysicsOff, DumpBonesSubstepsWithoutProfile, ExportAbcSubstepsKept, PhysicsProbeFlagScope, PhysicsSelftestProfile
"""
import os
import sys
import json
import shutil
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root

from test_29_silent_flags import (
    CHAIN,
    CHAIN_MOTION,
    DROP,
    PENDULUM,
    PENDULUM_MOTION,
    PROFILE,
    out_path,
    read_bytes,
    run_mmdm,
    text_of,
)


class BakeDestinationConflictTest(unittest.TestCase):
    def test_both_destinations_are_refused_and_both_flags_are_named(self):
        one = out_path("dst-a")
        two = out_path("dst-b")
        for path in (one, two):
            shutil.rmtree(path, ignore_errors=True)
        proc = run_mmdm("bake", "--model", DROP, "--output", one, "--output-dir", two,
                        "--profile", PROFILE, "--end", "5")
        text = text_of(proc)
        self.assertEqual(proc.returncode, 2, text)
        self.assertIn("--output and --output-dir", text, "the error message must name both destinations")
        self.assertIn("no effect", text)
        self.assertNotIn("[OK]", proc.stdout, "it must not report an error and leave a green line at the same time")
        self.assertFalse(os.path.exists(one), "the --output directory was created")
        self.assertFalse(os.path.exists(two), "the --output-dir directory was created")

    def test_each_destination_alone_still_works(self):
        for flag, name in (("--output-dir", "dst-dir-only"), ("--output", "dst-out-only")):
            target = out_path(name)
            shutil.rmtree(target, ignore_errors=True)
            proc = run_mmdm("bake", "--model", DROP, flag, target, "--profile", PROFILE, "--end", "5")
            self.assertEqual(proc.returncode, 0, text_of(proc))
            self.assertIn("[OK] bake", proc.stdout)
            self.assertTrue(os.path.isfile(os.path.join(target, "manifest.json")), flag)
            self.assertTrue(os.path.isfile(os.path.join(target, "single-body-drop_baked.vmd")), flag)


class BakeGravityWithPhysicsOffTest(unittest.TestCase):
    """T07：--gravity 与 --physics off 同时给 ⇒ 拒绝（重力改不了没有世界的那一跑的任何一帧）。

    与 --substeps / --preroll 同一个形状：没有 stepper 时它只会进记账，改不了结果 —— 那种"给了却什么
    都没发生"的 flag 一律点名拒绝，不许静默收下。
    """

    def test_gravity_with_physics_off_is_refused(self):
        target = out_path("gravity-phys-off")
        shutil.rmtree(target, ignore_errors=True)
        proc = run_mmdm("bake", "--model", DROP, "--output-dir", target, "--profile", PROFILE,
                        "--gravity", "0,-50,0", "--physics", "off", "--end", "5")
        text = text_of(proc)
        self.assertEqual(proc.returncode, 2, text)
        self.assertIn("--gravity", text)
        self.assertIn("--physics", text)
        self.assertIn("no effect", text)
        self.assertFalse(os.path.exists(target), "a run refused at the entry point must not leave a product directory behind")

    def test_a_non_finite_gravity_is_refused_before_any_physics(self):
        """profile 是 JSON（写不出 nan/inf），命令行这一条通道能 —— 非有限的重力会一路变成 NaN 姿态。"""
        target = out_path("gravity-nan")
        shutil.rmtree(target, ignore_errors=True)
        proc = run_mmdm("bake", "--model", DROP, "--output-dir", target, "--profile", PROFILE,
                        "--gravity", "nan,0,0", "--end", "5")
        text = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, text)
        self.assertIn("--gravity", text)
        self.assertIn("finite", text)
        self.assertFalse(os.path.exists(target), "a run refused at the entry point must not leave a product directory behind")

    def test_gravity_with_physics_on_really_changes_the_result(self):
        ground_truth = {}
        for gravity in ("0,-98,0", "0,-50,0"):
            target = out_path("gravity-on-%s" % gravity.replace(",", "_").replace("-", "m"))
            shutil.rmtree(target, ignore_errors=True)
            gt = os.path.join(target, "gt.jsonl")
            proc = run_mmdm("bake", "--model", PENDULUM, "--motion", PENDULUM_MOTION, "--output-dir", target,
                            "--profile", PROFILE, "--gravity", gravity, "--end", "10", "--ground-truth", gt)
            self.assertEqual(proc.returncode, 0, text_of(proc))
            ground_truth[gravity] = read_bytes(gt)
        self.assertNotEqual(ground_truth["0,-98,0"], ground_truth["0,-50,0"],
                            "the per-frame world matrices of the two --gravity values must differ (otherwise they were silently ignored)")


class BakeSubstepsWithPhysicsOffTest(unittest.TestCase):
    def test_substeps_with_physics_off_is_refused(self):
        target = out_path("phys-off")
        shutil.rmtree(target, ignore_errors=True)
        proc = run_mmdm("bake", "--model", DROP, "--output-dir", target, "--profile", PROFILE,
                        "--substeps", "4", "--physics", "off", "--end", "5")
        text = text_of(proc)
        self.assertEqual(proc.returncode, 2, text)
        self.assertIn("--substeps", text)
        self.assertIn("--physics", text)
        self.assertIn("no effect", text)
        self.assertFalse(os.path.exists(target), "a run refused at the entry point must not leave a product directory behind")

    def test_physics_off_alone_still_works(self):
        target = out_path("phys-off-alone")
        shutil.rmtree(target, ignore_errors=True)
        proc = run_mmdm("bake", "--model", PENDULUM, "--motion", PENDULUM_MOTION, "--output-dir", target,
                        "--profile", PROFILE, "--physics", "off", "--end", "10")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertIn("physics off", proc.stdout)

    def test_substeps_really_change_the_result_when_physics_is_on(self):
        ground_truth = {}
        for substeps in ("2", "4"):
            target = out_path("on-%s" % substeps)
            shutil.rmtree(target, ignore_errors=True)
            gt = os.path.join(target, "gt.jsonl")
            proc = run_mmdm("bake", "--model", PENDULUM, "--motion", PENDULUM_MOTION, "--output-dir", target,
                            "--profile", PROFILE, "--substeps", substeps, "--end", "10",
                            "--ground-truth", gt)
            self.assertEqual(proc.returncode, 0, text_of(proc))
            self.assertIn("physics on", proc.stdout)
            ground_truth[substeps] = read_bytes(gt)
        self.assertNotEqual(ground_truth["2"], ground_truth["4"],
                            "the per-frame world matrices of --substeps 2 and 4 must differ (otherwise they were silently ignored)")
        manifests = []
        for substeps in ("2", "4"):
            with open(os.path.join(out_path("on-%s" % substeps), "manifest.json"), encoding="utf-8") as fh:
                manifests.append(json.load(fh)["physics"]["substeps"])
        self.assertEqual(manifests, [2, 4])


class DumpBonesSubstepsWithoutProfileTest(unittest.TestCase):
    def test_substeps_without_profile_is_refused(self):
        target = out_path("db-noprofile.jsonl")
        if os.path.exists(target):
            os.remove(target)
        proc = run_mmdm("dump_bones", "--model", CHAIN, "--motion", CHAIN_MOTION, "--start", "0", "--end", "20",
                        "--output", target, "--substeps", "4")
        text = text_of(proc)
        self.assertEqual(proc.returncode, 2, text)
        self.assertIn("--substeps", text)
        self.assertIn("--profile", text, "the error message must say what it needs in order to take effect")
        self.assertIn("no effect", text)
        self.assertFalse(os.path.exists(target), "a run refused at the entry point must not produce half a file")

    def test_with_a_profile_substeps_really_change_the_dump(self):
        dumps = {}
        for substeps in ("2", "4"):
            target = out_path("db-sub%s.jsonl" % substeps)
            if os.path.exists(target):
                os.remove(target)
            proc = run_mmdm("dump_bones", "--model", CHAIN, "--motion", CHAIN_MOTION, "--start", "0", "--end", "20",
                            "--output", target, "--profile", "stable", "--substeps", substeps)
            self.assertEqual(proc.returncode, 0, text_of(proc))
            self.assertIn("physics: profile 'stable'", proc.stdout)
            dumps[substeps] = read_bytes(target)
        self.assertNotEqual(dumps["2"], dumps["4"])


class ExportAbcSubstepsKeptTest(unittest.TestCase):
    def test_no_profile_substeps_is_a_named_warning_recording_the_value(self):
        abc = out_path("chain.abc")
        manifest = out_path("chain.manifest.json")
        for path in (abc, manifest):
            if os.path.exists(path):
                os.remove(path)
        proc = run_mmdm("export_abc", "--model", CHAIN, "--motion", CHAIN_MOTION, "--start", "0", "--end", "5",
                        "--substeps", "2", "--output", abc, "--manifest", manifest)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertIn("[WARN]", proc.stdout)
        self.assertIn("--substeps 2 is recorded but has NO effect", proc.stdout)
        self.assertIn("--profile", proc.stdout, "the WARN must name --profile as what is missing")
        with open(manifest, encoding="utf-8") as fh:
            physics = json.load(fh)["physics"]
        self.assertEqual(physics["profile_name"], "none")
        self.assertEqual(physics["substeps"], 2)

    def test_with_a_profile_substeps_is_honored_and_not_warned_about(self):
        abc = out_path("chain-phys.abc")
        manifest = out_path("chain-phys.manifest.json")
        proc = run_mmdm("export_abc", "--model", CHAIN, "--motion", CHAIN_MOTION, "--start", "0", "--end", "5",
                        "--profile", PROFILE, "--substeps", "2", "--output", abc, "--manifest", manifest)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertNotIn("has NO effect", proc.stdout)
        with open(manifest, encoding="utf-8") as fh:
            physics = json.load(fh)["physics"]
        self.assertEqual(physics["substeps"], 2)
        self.assertNotEqual(physics["profile_name"], "none")


class PhysicsProbeFlagScopeTest(unittest.TestCase):
    def probe(self, *argv):
        return run_mmdm("physics_probe", *argv, "--output", out_path("probe.json"))

    def test_synthetic_with_model_is_refused(self):
        proc = self.probe("--synthetic", "three-modes", "--model", CHAIN, "--frames", "3")
        text = text_of(proc)
        self.assertEqual(proc.returncode, 2, text)
        self.assertIn("--model", text)
        self.assertIn("--synthetic", text)
        self.assertIn("no effect", text)

    def test_synthetic_with_the_second_model_and_offset_is_refused(self):
        for extra in (("--model2", CHAIN), ("--model2_offset", "1,0,0")):
            with self.subTest(extra=extra):
                proc = self.probe("--synthetic", "three-modes", *extra, "--frames", "3")
                text = text_of(proc)
                self.assertEqual(proc.returncode, 2, text)
                self.assertIn(extra[0], text)
                self.assertIn("--synthetic", text)

    def test_instances_without_synthetic_is_refused(self):
        proc = self.probe("--model", CHAIN, "--instances", "1", "--frames", "3")
        text = text_of(proc)
        self.assertEqual(proc.returncode, 2, text)
        self.assertIn("--instances", text)
        self.assertIn("--synthetic", text, "the error message must say what it needs in order to take effect")
        self.assertIn("no effect", text)

    def test_synthetic_scenes_still_work_with_and_without_instances(self):
        two = self.probe("--synthetic", "collision-demo", "--frames", "3")
        self.assertEqual(two.returncode, 0, text_of(two))
        with open(out_path("probe.json"), encoding="utf-8") as fh:
            self.assertEqual(len(json.load(fh)["instances"]), 2)
        one = self.probe("--synthetic", "collision-demo", "--frames", "3", "--instances", "1")
        self.assertEqual(one.returncode, 0, text_of(one))
        with open(out_path("probe.json"), encoding="utf-8") as fh:
            self.assertEqual(len(json.load(fh)["instances"]), 1)

    def test_instance_transform_is_honored_on_synthetic_scenes_too(self):
        proc = self.probe("--synthetic", "collision-demo", "--instance_transform", "0:t=5,0,0", "--frames", "3")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        with open(out_path("probe.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(data["instances"][0]["transform"]["translation"], [5.0, 0.0, 0.0],
                         data["instances"])
        first = [b for b in data["rigid_bodies"] if b["model"] == 0][0]
        self.assertAlmostEqual(first["initial_position"][0], 5.0, places=5, msg=first)

    def test_pmx_path_still_works_with_and_without_model2(self):
        single = self.probe("--model", CHAIN, "--frames", "3")
        self.assertEqual(single.returncode, 0, text_of(single))
        pair = self.probe("--model", CHAIN, "--model2", CHAIN, "--model2_offset", "1,0,0", "--frames", "3")
        self.assertEqual(pair.returncode, 0, text_of(pair))
        with open(out_path("probe.json"), encoding="utf-8") as fh:
            self.assertEqual(len(json.load(fh)["instances"]), 2)


class PhysicsSelftestProfileTest(unittest.TestCase):
    def test_known_profile_value_now_warns_and_names_the_flag(self):
        proc = run_mmdm("physics_selftest", "--profile", "stable")
        text = text_of(proc)
        self.assertEqual(proc.returncode, 0, text)
        self.assertIn("[WARN]", text)
        self.assertIn("--profile 'stable'", text)
        self.assertIn("NO effect", text)

    def test_unknown_profile_keeps_the_old_wording_and_still_exits_zero(self):
        proc = run_mmdm("physics_selftest", "--profile", "does-not-exist-yet")
        text = text_of(proc)
        self.assertEqual(proc.returncode, 0, text)
        self.assertIn("--profile 'does-not-exist-yet'", text)
        self.assertIn("unknown profile 'does-not-exist-yet'", text)
        self.assertIn("falling back to the builtin default", text)

    def test_builtin_alias_still_exits_zero(self):
        proc = run_mmdm("physics_selftest", "--profile", "builtin")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertIn("--profile 'builtin'", proc.stdout)

    def test_without_profile_the_selftest_is_unchanged_and_has_no_warning(self):
        proc = run_mmdm("physics_selftest")
        text = text_of(proc)
        self.assertEqual(proc.returncode, 0, text)
        self.assertNotIn("[WARN]", text)
        self.assertNotIn("[FAIL]", text)
        self.assertGreaterEqual(text.count("[OK]"), 5)
        self.assertIn("N=2", text)
        self.assertIn("steps=180", text)
