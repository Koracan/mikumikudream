#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 29：票 23 审计表里"越界项"的剩余项 —— 操作子**静默忽略**它无法履行的 flag。

票 23 把 report 修好了，把其余算子逐条记进审计表并留给 owner。本票逐条实测 + 修：

  1. bake --output X --output-dir Y      改前：rc=0，只用 --output-dir，--output 指的目录连建都不建。
  2. bake --substeps N --physics off     改前：rc=0，"0 step(s)"，--substeps 只改记账。
  3. dump_bones --substeps N（无 --profile）改前：rc=0，JSONL 与不给它逐位相同（票 29 用 cmp 复测）。
  4. physics_selftest --profile <任意值>  改前：rc=0，恒用 builtin-mmd，连 WARN 都没有。
  5. physics_probe --synthetic 与 --model/--model2/--model2_offset 同给（PMX 被静默丢）；
     --instances 不给 --synthetic（JSON 结果逐位相同）。
  6. export_abc --substeps（无 --profile） 改前已有**显式点名 WARN**；票 29 决定保持现状（这里钉住不许退化）。

口径（票 29，与票 23 的 report 一致）：首选 rc=2 + 点名 flag + 说清它需要什么；
只有"仓库内已有调用方就是这么传"时才退成**点名**的 WARN。唯一一条是 physics_selftest --profile
（证据：tests/test_01_cli.py:116/126/175 三处传 --profile 且断言 rc=0）。

本文件对每条都给三种状态里的两种：① 改后的 rc/文本（下面每个用例），③ 正对照（flag 在**正确**用法下
仍然真的生效 —— 免得"修静默"变成"把功能关掉"）。② 反证（把守卫拿掉 -> 本文件当场红）是手工做一次、
记录在票面 Comments 里（与 test_23 同一做法）。

产物写在 build/test-tmp/t29-silent-flags 下（绝对路径；运行期环境是空的）。
"""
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
    """① bake --output 与 --output-dir 同时给：rc=2 + 点名两个 flag，且不许有副作用。"""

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
        # 拒绝 = 什么都没做：两个目录都不该被建出来。
        self.assertFalse(os.path.exists(one), "--output 的目录被建了")
        self.assertFalse(os.path.exists(two), "--output-dir 的目录被建了")

    def test_each_destination_alone_still_works(self):
        # 正对照：两个写法各自**单独**用时都必须照旧工作（否则就是把功能关掉了）。
        for flag, name in (("--output-dir", "dst-dir-only"), ("--output", "dst-out-only")):
            target = out_path(name)
            shutil.rmtree(target, ignore_errors=True)
            proc = run_mmdm("bake", "--model", DROP, flag, target, "--profile", PROFILE, "--end", "5")
            self.assertEqual(proc.returncode, 0, text_of(proc))
            self.assertIn("[OK] bake", proc.stdout)
            self.assertTrue(os.path.isfile(os.path.join(target, "manifest.json")), flag)
            self.assertTrue(os.path.isfile(os.path.join(target, "single-body-drop_baked.vmd")), flag)


class BakeSubstepsWithPhysicsOffTest(unittest.TestCase):
    """② bake --substeps N --physics off：rc=2 + 点名；--physics on 时 --substeps 必须仍然真的生效。"""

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
        # 正对照 0：--physics off 本身是合法的 A/B 开关（票 06 的验收项），不能被误伤。
        target = out_path("phys-off-alone")
        shutil.rmtree(target, ignore_errors=True)
        proc = run_mmdm("bake", "--model", PENDULUM, "--motion", PENDULUM_MOTION, "--output-dir", target,
                        "--profile", PROFILE, "--physics", "off", "--end", "10")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertIn("physics off", proc.stdout)

    def test_substeps_really_change_the_result_when_physics_is_on(self):
        # 正对照：--substeps 是物理离散化的一部分，物理 on 时必须改结果（改了才叫"生效"）。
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
    """③ dump_bones --substeps 不给 --profile：rc=2 + 点名；给了 profile 之后必须仍然真的生效。"""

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
        # 正对照：chain-hang 有刚体，--profile stable 下 --substeps 2 与 4 的逐帧世界矩阵必须不同。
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
    """④ physics_selftest --profile：**点名的 WARN**（不是 rc=2）—— 证据见 tests/test_01_cli.py。"""

    def test_known_profile_value_now_warns_and_names_the_flag(self):
        # 改前：--profile stable 连一条 WARN 都没有（输出与不给它逐行相同）-> 静默。
        proc = run_mmdm("physics_selftest", "--profile", "stable")
        text = text_of(proc)
        self.assertEqual(proc.returncode, 0, text)
        self.assertIn("[WARN]", text)
        self.assertIn("--profile 'stable'", text)
        self.assertIn("NO effect", text)

    def test_unknown_profile_keeps_the_old_wording_and_still_exits_zero(self):
        # 既有契约（tests/test_01_cli.py:114-123）：未知名字照样 rc=0，并说清"回退内置默认"。
        proc = run_mmdm("physics_selftest", "--profile", "does-not-exist-yet")
        text = text_of(proc)
        self.assertEqual(proc.returncode, 0, text)
        self.assertIn("--profile 'does-not-exist-yet'", text)
        self.assertIn("unknown profile 'does-not-exist-yet'", text)
        self.assertIn("falling back to the builtin default", text)

    def test_builtin_alias_still_exits_zero(self):
        # tests/test_01_cli.py:126 就这么传（--profile builtin）且断言 rc=0。
        proc = run_mmdm("physics_selftest", "--profile", "builtin")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertIn("--profile 'builtin'", proc.stdout)

    def test_without_profile_the_selftest_is_unchanged_and_has_no_warning(self):
        # 正对照：不给 --profile 时零变化（没有 WARN，五条以上断言全绿）。
        proc = run_mmdm("physics_selftest")
        text = text_of(proc)
        self.assertEqual(proc.returncode, 0, text)
        self.assertNotIn("[WARN]", text)
        self.assertNotIn("[FAIL]", text)
        self.assertGreaterEqual(text.count("[OK]"), 5)
        self.assertIn("N=2", text)
        self.assertIn("steps=180", text)


class PhysicsProbeFlagScopeTest(unittest.TestCase):
    """⑤ physics_probe：--synthetic 与 PMX 参数同给、--instances 不给 --synthetic —— 都 rc=2 + 点名。

    票 05 加进来的一条**反方向**断言（--instance_transform 必须在 --synthetic 那条路上真的生效）：
    它**不**在"被丢弃"名单里（合成场景也有实例，可以变换），所以给它是被履行的、不是被静默忽略的。
    守卫的失败路径：谁把它加进 flag_scope 的丢弃名单、或者把解析挪到 PMX 分支里，这条就红。
    """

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
        # 正对照：--synthetic 这条路一点没被堵。collision-demo 有 2 个实例。
        two = self.probe("--synthetic", "collision-demo", "--frames", "3")
        self.assertEqual(two.returncode, 0, text_of(two))
        with open(out_path("probe.json"), encoding="utf-8") as fh:
            self.assertEqual(len(json.load(fh)["instances"]), 2)
        one = self.probe("--synthetic", "collision-demo", "--frames", "3", "--instances", "1")
        self.assertEqual(one.returncode, 0, text_of(one))
        with open(out_path("probe.json"), encoding="utf-8") as fh:
            self.assertEqual(len(json.load(fh)["instances"]), 1)

    def test_instance_transform_is_honored_on_synthetic_scenes_too(self):
        # 合成场景虽然不带 PMX，但实例是真的（collision-demo 有两个）：实例变换必须真的作用上去，
        # 而不是"接受了但丢掉"（旧 translate_instance() 时代就是这么丢掉一条路径的）。
        proc = self.probe("--synthetic", "collision-demo", "--instance_transform", "0:t=5,0,0", "--frames", "3")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        with open(out_path("probe.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(data["instances"][0]["transform"]["translation"], [5.0, 0.0, 0.0],
                         data["instances"])
        # 刚体初值必须落在 x=5（合成场景里实例 0 的球在 x=0）。
        first = [b for b in data["rigid_bodies"] if b["model"] == 0][0]
        self.assertAlmostEqual(first["initial_position"][0], 5.0, places=5, msg=first)

    def test_pmx_path_still_works_with_and_without_model2(self):
        # 正对照：model / model2 / model2_offset 这条路也只在不跟 --synthetic 同给时才拦。
        single = self.probe("--model", CHAIN, "--frames", "3")
        self.assertEqual(single.returncode, 0, text_of(single))
        pair = self.probe("--model", CHAIN, "--model2", CHAIN, "--model2_offset", "1,0,0", "--frames", "3")
        self.assertEqual(pair.returncode, 0, text_of(pair))
        with open(out_path("probe.json"), encoding="utf-8") as fh:
            self.assertEqual(len(json.load(fh)["instances"]), 2)


class ExportAbcSubstepsKeptTest(unittest.TestCase):
    """⑥ export_abc --substeps 不给 --profile：**保持现状**（已有显式点名 WARN，且值进 manifest）。"""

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
        # 值确实被记账（这就是"不升级成 rc=2"的理由之一）：标记成 none + substeps 2。
        self.assertEqual(physics["profile_name"], "none")
        self.assertEqual(physics["substeps"], 2)

    def test_with_a_profile_substeps_is_honored_and_not_warned_about(self):
        # 正对照：给了 --profile 时同一条调用必须照旧工作，且不再有那条"no effect"的 WARN。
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
    """help 是唯一用户可见的契约（ADR-0007）：约束必须写在参数行里，不许滞后成新的谎言。"""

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
