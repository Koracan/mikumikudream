#!/usr/bin/env python3
import json
import os
import re
import shutil
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
TMP = os.path.join(ROOT, "build", "test-tmp", "t29-silent-flags")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
PROFILE = os.path.join(ROOT, "profiles", "stable.json")
DROP = os.path.join(FIXTURES, "single-body-drop.pmx")
DROP_MOTION = os.path.join(FIXTURES, "single-body-drop.vmd")
PENDULUM = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
PENDULUM_MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
CHAIN = os.path.join(FIXTURES, "chain-hang.pmx")
CHAIN_MOTION = os.path.join(FIXTURES, "chain-hang.vmd")


def run_mmdm(*argv, timeout=600):
    os.makedirs(TMP, exist_ok=True)
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT)


def text_of(proc):
    return proc.stdout + proc.stderr


def out_path(name):
    os.makedirs(TMP, exist_ok=True)
    return os.path.join(TMP, name)


def read_bytes(path):
    with open(path, "rb") as fh:
        return fh.read()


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
        self.assertIn("--output and --output-dir", text, "报错必须同时点名两个目的地")
        self.assertIn("no effect", text)
        self.assertNotIn("[OK]", proc.stdout, "不许一边报错一边留一行绿色")
        self.assertFalse(os.path.exists(one), "--output 的目录被建了")
        self.assertFalse(os.path.exists(two), "--output-dir 的目录被建了")

    def test_each_destination_alone_still_works(self):
        for flag, name in (("--output-dir", "dst-dir-only"), ("--output", "dst-out-only")):
            target = out_path(name)
            shutil.rmtree(target, ignore_errors=True)
            proc = run_mmdm("bake", "--model", DROP, flag, target, "--profile", PROFILE, "--end", "5")
            self.assertEqual(proc.returncode, 0, text_of(proc))
            self.assertIn("[OK] bake", proc.stdout)
            self.assertTrue(os.path.isfile(os.path.join(target, "manifest.json")), flag)
            self.assertTrue(os.path.isfile(os.path.join(target, "single-body-drop_baked.vmd")), flag)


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
        self.assertFalse(os.path.exists(target), "拒绝执行的运行不该留下产物目录")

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
                            "--substeps 2 与 4 的逐帧世界矩阵必须不同（否则就是被静默忽略了）")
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
        self.assertIn("--profile", text, "报错必须说清它需要什么才能生效")
        self.assertIn("no effect", text)
        self.assertFalse(os.path.exists(target), "拒绝执行的运行不该产出半个文件")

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
        self.assertIn("--synthetic", text, "报错必须说清它需要什么才能生效")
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
        self.assertIn("--profile", proc.stdout, "WARN 必须点名缺的是 --profile")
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


class HelpStatesTheConstraintTest(unittest.TestCase):
    def param_line(self, argv, flag):
        proc = run_mmdm(*argv)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        lines = [line for line in proc.stdout.splitlines() if re.match(r"^\s+%s\b" % re.escape(flag), line)]
        self.assertEqual(len(lines), 1, "%r: %r" % (flag, lines))
        return lines[0]

    def test_bake_help_states_both_constraints(self):
        line = self.param_line(("--help", "bake"), "--output-dir")
        self.assertIn("--output", line)
        line = self.param_line(("--help", "bake"), "--substeps")
        self.assertIn("--physics on", line)

    def test_dump_bones_help_says_substeps_needs_a_profile(self):
        line = self.param_line(("--help", "dump_bones"), "--substeps")
        self.assertIn("--profile", line)

    def test_physics_selftest_help_says_the_profile_has_no_effect(self):
        line = self.param_line(("--help", "physics_selftest"), "--profile")
        self.assertIn("NO effect", line)


if __name__ == "__main__":
    unittest.main(verbosity=2)
