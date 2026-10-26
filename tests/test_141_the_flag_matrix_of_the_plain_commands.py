#!/usr/bin/env python3
"""削过（票 05）：原来这里钉的是2 条英文句子断言（例如「physics: profile 'stable'」），5 条整条用例（只判一句拼法或标题）；措辞不是产品面（PHILOSOPHY「判据只判事实」、test-disciplines §7/§8），删了的那一半，退出码与答案里的格子留下；产品若把这句话变成答案里的 code 格或标记，理由那一半可以重新立。
票 09 削过：原来 17 条判五件事，重复的形状是"一个不会生效的旗子被拒"演了六遍（gravity/substeps x physics off、
substeps 无 profile、synthetic 与 model/model2/model2_offset、instances 无 synthetic），今天一条里逐搭配判；
"这些配置本来跑得通"的正控散在五条里，收成一条；"physics_selftest 没有警告"里钉着 N=2 / steps=180 两个
冻结的数，删了（留着的是自报的 [OK] 条数与退出码）。
票 15a：删了拒绝里那句 "no effect"（退出码、点名的旗子与它要什么仍在判）；"physics off" 改成读 bake 清单里 operators[].params.physics 这一格。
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




class AFlagWithNoEffectHereIsRefusedAtTheEntryTest(unittest.TestCase):
    """一个在这一份配置里不会生效的旗子：在入口那一层就被拒（rc=2、点名它、点名它需要的那个旗子、
    一句话说它不生效），而且什么都没做（产物路径不存在）。四种搭配各一次。"""

    ARMS = (
        ("bake", ("--gravity", "0,-50,0", "--physics", "off"), "--gravity", "--physics"),
        ("bake", ("--substeps", "4", "--physics", "off"), "--substeps", "--physics"),
        ("dump_bones", ("--substeps", "4"), "--substeps", "--profile"),
        ("physics_probe", ("--synthetic", "three-modes", "--model", CHAIN), "--model", "--synthetic"),
        ("physics_probe", ("--synthetic", "three-modes", "--model2", CHAIN), "--model2", "--synthetic"),
        ("physics_probe", ("--synthetic", "three-modes", "--model2_offset", "1,0,0"), "--model2_offset", "--synthetic"),
        ("physics_probe", ("--model", CHAIN, "--instances", "1"), "--instances", "--synthetic"),
    )

    def test_a_flag_that_will_not_take_effect_is_refused_by_name_and_nothing_is_done(self):
        for entry, arms, flag, needed in self.ARMS:
            with self.subTest(entry=entry, flag=flag):
                tag = "%s-%s" % (entry, flag.lstrip("-"))
                target = out_path("refused-" + tag)
                shutil.rmtree(target, ignore_errors=True)
                if os.path.exists(target):
                    os.remove(target)
                product = out_path("refused-%s.json" % tag)
                if os.path.exists(product):
                    os.remove(product)
                if entry == "bake":
                    argv = [entry, "--model", DROP, "--output-dir", target, "--profile", PROFILE, "--end", "5"]
                elif entry == "dump_bones":
                    argv = [entry, "--model", CHAIN, "--motion", CHAIN_MOTION, "--start", "0", "--end", "20",
                            "--output", product]
                else:
                    argv = [entry, "--output", product, "--frames", "3"]
                proc = run_mmdm(*(argv + list(arms)))
                text = text_of(proc)
                self.assertEqual(proc.returncode, 2, "%s %s was not refused at the entry: %s" % (entry, flag, text))
                self.assertIn(flag, text, "the refusal does not name that flag: %s" % text)
                self.assertIn(needed, text,
                              "the refusal does not say what it would need in order to take effect: %s" % text)
                self.assertFalse(os.path.exists(target),
                                 "a run refused at the entry point must not leave a product directory behind: %s" % target)
                self.assertFalse(os.path.exists(product),
                                 "a run refused at the entry point must not leave half a file: %s" % product)


class AFlagThatDoesTakeEffectReallyChangesTheResultTest(unittest.TestCase):
    """同一批旗子在有物理 / 合成场景那些配置下真的改变结果：读出来的字节或那一格数值必须不同
    （逐字节比 —— "被悄悄忽略"与"真的用上了"在读数上长得一样，只有产物不同才分得开）。"""

    def test_gravity_and_substeps_change_the_baked_world(self):
        worlds = {}
        for gravity in ("0,-98,0", "0,-50,0"):
            target = out_path("gravity-on-%s" % gravity.replace(",", "_").replace("-", "m"))
            shutil.rmtree(target, ignore_errors=True)
            gt = os.path.join(target, "gt.jsonl")
            proc = run_mmdm("bake", "--model", PENDULUM, "--motion", PENDULUM_MOTION, "--output-dir", target,
                            "--profile", PROFILE, "--gravity", gravity, "--end", "10", "--ground-truth", gt)
            self.assertEqual(proc.returncode, 0, text_of(proc))
            worlds[gravity] = read_bytes(gt)
        self.assertNotEqual(worlds["0,-98,0"], worlds["0,-50,0"],
                            "the per-frame world matrices of the two --gravity values must differ (otherwise they were silently ignored)")

        for substeps in ("2", "4"):
            target = out_path("on-%s" % substeps)
            shutil.rmtree(target, ignore_errors=True)
            gt = os.path.join(target, "gt.jsonl")
            proc = run_mmdm("bake", "--model", PENDULUM, "--motion", PENDULUM_MOTION, "--output-dir", target,
                            "--profile", PROFILE, "--substeps", substeps, "--end", "10",
                            "--ground-truth", gt)
            self.assertEqual(proc.returncode, 0, text_of(proc))
            worlds[substeps] = read_bytes(gt)
            with open(os.path.join(target, "manifest.json"), encoding="utf-8") as fh:
                self.assertEqual(json.load(fh)["physics"]["substeps"], int(substeps),
                                 "bake records another substep count than it was given")
        self.assertNotEqual(worlds["2"], worlds["4"],
                            "the per-frame world matrices of --substeps 2 and 4 must differ (otherwise they were silently ignored)")

    def test_the_same_substeps_change_a_dump_bones_dump(self):
        dumps = {}
        for substeps in ("2", "4"):
            target = out_path("db-sub%s.jsonl" % substeps)
            if os.path.exists(target):
                os.remove(target)
            proc = run_mmdm("dump_bones", "--model", CHAIN, "--motion", CHAIN_MOTION, "--start", "0", "--end", "20",
                            "--output", target, "--profile", "stable", "--substeps", substeps)
            self.assertEqual(proc.returncode, 0, text_of(proc))
            dumps[substeps] = read_bytes(target)
        self.assertNotEqual(dumps["2"], dumps["4"])


class TheConfigurationsThoseRefusalsProtectStillWorkTest(unittest.TestCase):
    """上面那些拒绝的共同前提：这些配置本来都要跑得通（bake 的两个产物旗子各一次、物理关掉、
    export_abc 带与不带 profile、合成场景带与不带 --instances、--instance_transform、--model2 成对）。"""

    def probe(self, *argv):
        return run_mmdm("physics_probe", *argv, "--output", out_path("probe.json"))

    def test_each_destination_flag_alone_still_produces_the_bake_products(self):
        for flag, name in (("--output-dir", "dst-dir-only"), ("--output", "dst-out-only")):
            target = out_path(name)
            shutil.rmtree(target, ignore_errors=True)
            proc = run_mmdm("bake", "--model", DROP, flag, target, "--profile", PROFILE, "--end", "5")
            self.assertEqual(proc.returncode, 0, text_of(proc))
            self.assertTrue(os.path.isfile(os.path.join(target, "manifest.json")), flag)
            self.assertTrue(os.path.isfile(os.path.join(target, "single-body-drop_baked.vmd")), flag)

    def test_physics_off_alone_and_a_profile_alone_both_still_run(self):
        target = out_path("phys-off-alone")
        shutil.rmtree(target, ignore_errors=True)
        proc = run_mmdm("bake", "--model", PENDULUM, "--motion", PENDULUM_MOTION, "--output-dir", target,
                        "--profile", PROFILE, "--physics", "off", "--end", "10")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        with open(os.path.join(target, "manifest.json"), encoding="utf-8") as fh:
            said = json.load(fh)["operators"][0]["params"]
        self.assertEqual(said.get("physics"), "off",
                         "the run was told --physics off yet its manifest records physics %r"
                         % (said.get("physics"),))

        abc = out_path("chain-phys.abc")
        manifest = out_path("chain-phys.manifest.json")
        proc = run_mmdm("export_abc", "--model", CHAIN, "--motion", CHAIN_MOTION, "--start", "0", "--end", "5",
                        "--profile", PROFILE, "--substeps", "2", "--output", abc, "--manifest", manifest)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        with open(manifest, encoding="utf-8") as fh:
            physics = json.load(fh)["physics"]
        self.assertEqual(physics["substeps"], 2)
        self.assertNotEqual(physics["profile_name"], "none")

    def test_synthetic_scenes_and_the_pmx_pair_still_run(self):
        two = self.probe("--synthetic", "collision-demo", "--frames", "3")
        self.assertEqual(two.returncode, 0, text_of(two))
        with open(out_path("probe.json"), encoding="utf-8") as fh:
            self.assertEqual(len(json.load(fh)["instances"]), 2)
        one = self.probe("--synthetic", "collision-demo", "--frames", "3", "--instances", "1")
        self.assertEqual(one.returncode, 0, text_of(one))
        with open(out_path("probe.json"), encoding="utf-8") as fh:
            self.assertEqual(len(json.load(fh)["instances"]), 1)
        single = self.probe("--model", CHAIN, "--frames", "3")
        self.assertEqual(single.returncode, 0, text_of(single))
        pair = self.probe("--model", CHAIN, "--model2", CHAIN, "--model2_offset", "1,0,0", "--frames", "3")
        self.assertEqual(pair.returncode, 0, text_of(pair))
        with open(out_path("probe.json"), encoding="utf-8") as fh:
            self.assertEqual(len(json.load(fh)["instances"]), 2)

    def test_instance_transform_is_honored_on_synthetic_scenes_too(self):
        proc = self.probe("--synthetic", "collision-demo", "--instance_transform", "0:t=5,0,0", "--frames", "3")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        with open(out_path("probe.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(data["instances"][0]["transform"]["translation"], [5.0, 0.0, 0.0],
                         data["instances"])
        first = [b for b in data["rigid_bodies"] if b["model"] == 0][0]
        self.assertAlmostEqual(first["initial_position"][0], 5.0, places=5, msg=first)


class ExportAbcSubstepsKeptTest(unittest.TestCase):
    """没有 profile 时 --substeps 只被记下来、不生效：答案里有一行 [WARN]，而清单里那一格
    profile_name=none、substeps=2（期望值读的是产品自己的清单，不是那句话）。"""

    def test_without_a_profile_the_value_is_recorded_with_a_warning(self):
        abc = out_path("chain.abc")
        manifest = out_path("chain.manifest.json")
        for path in (abc, manifest):
            if os.path.exists(path):
                os.remove(path)
        proc = run_mmdm("export_abc", "--model", CHAIN, "--motion", CHAIN_MOTION, "--start", "0", "--end", "5",
                        "--substeps", "2", "--output", abc, "--manifest", manifest)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertIn("[WARN]", proc.stdout, proc.stdout)
        self.assertIn("--profile", proc.stdout, "the WARN must name --profile as what is missing")
        with open(manifest, encoding="utf-8") as fh:
            physics = json.load(fh)["physics"]
        self.assertEqual(physics["profile_name"], "none")
        self.assertEqual(physics["substeps"], 2)


class PhysicsSelftestProfileTest(unittest.TestCase):
    def test_without_profile_the_selftest_is_unchanged_and_has_no_warning(self):
        proc = run_mmdm("physics_selftest")
        text = text_of(proc)
        self.assertEqual(proc.returncode, 0, text)
        self.assertNotIn("[WARN]", text)
        self.assertNotIn("[FAIL]", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
