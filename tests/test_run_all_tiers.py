#!/usr/bin/env python3
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import run_all            # noqa: E402
import run_all_harness as harness  # noqa: E402

PYTHON = sys.executable
RUN_ALL = os.path.join(HERE, "run_all.py")

HEAVY_ENTRY = ("FULL_TIER_ONLY = {}", 'FULL_TIER_ONLY = {\n'
               '    "test_zzz_heavy": "夹具里的重模块：它要被点名移出快档",\n}')


class FastTierIsACollectionLayerTest(unittest.TestCase):
    def test_a_heavy_module_is_not_collected_in_the_fast_tier_and_is_reported(self):
        repo = harness.make_repo("tier-fast", {
            "test_aaa_light.py": harness.trivial_module(cases=2),
            "test_zzz_heavy.py": harness.trivial_module(cases=3),
        }, edits=[HEAVY_ENTRY])
        proc = harness.run(repo)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        self.assertNotIn("test_zzz_heavy", harness.section_names(body),
                         "快档不收集的模块不该出现在结果文件里")
        counts = harness.result_line(proc)
        self.assertIn("通过 2", counts)
        self.assertIn("跳过 0", counts, "不收集不是 skip：0-skip 基线语义不变")
        self.assertIn("未跑 全量档 3 条", counts)
        self.assertIn("--tier full", counts, "汇总必须给出怎么跑到它们")
        self.assertRegex(body, r"(?m)^not-run = 全量档 3 条（模块：test_zzz_heavy）")

    def test_the_full_tier_collects_it(self):
        repo = harness.make_repo("tier-full", {
            "test_aaa_light.py": harness.trivial_module(cases=2),
            "test_zzz_heavy.py": harness.trivial_module(cases=3),
        }, edits=[HEAVY_ENTRY])
        proc = harness.run(repo, "--tier", "full")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        self.assertIn("test_zzz_heavy", harness.section_names(body))
        self.assertIn("通过 5", harness.result_line(proc))
        self.assertIn("未跑 全量档 0 条", harness.result_line(proc))
        self.assertRegex(body, r"(?m)^tier = full$")


class RegistryMustBeRealTest(unittest.TestCase):
    def test_the_real_registry_names_real_modules_with_non_empty_reasons(self):
        self.assertTrue(run_all.FULL_TIER_ONLY, "快档名单是空的：重的模块得被点名移出")
        self.assertEqual(run_all.registry_problems(run_all.FULL_TIER_ONLY), [])
        self.assertEqual(run_all.registry_problems(run_all.PACKAGE_STAGE_CONSUMERS), [])

    def test_a_registry_entry_naming_a_module_that_does_not_exist_is_red(self):
        repo = harness.make_repo("registry-bogus", {"test_aaa.py": harness.trivial_module()},
                                 edits=[("FULL_TIER_ONLY = {}", 'FULL_TIER_ONLY = {\n'
                                         '    "test_zzz_not_a_module": "理由写得很像样",\n}')])
        proc = harness.run(repo)
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("test_zzz_not_a_module", proc.stderr)
        self.assertIn("不存在", proc.stderr)
        self.assertNotIn("[RESULT]", proc.stdout, "名单坏了就不该跑")

    def test_a_registry_entry_with_an_empty_reason_is_red(self):
        repo = harness.make_repo("registry-empty-reason", {"test_aaa.py": harness.trivial_module()},
                                 edits=[("FULL_TIER_ONLY = {}", 'FULL_TIER_ONLY = {\n'
                                         '    "test_aaa": "",\n}')])
        proc = harness.run(repo)
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("test_aaa", proc.stderr)
        self.assertIn("理由为空", proc.stderr)


class ListMatchesTheCollectedSetTest(unittest.TestCase):
    def test_list_reflects_the_tier_and_the_counts_agree(self):
        repo = harness.make_repo("list-tier", {
            "test_aaa_one.py": harness.trivial_module(cases=2),
            "test_bbb_two.py": harness.trivial_module(cases=2),
            "test_zzz_heavy.py": harness.trivial_module(cases=3),
        }, edits=[HEAVY_ENTRY])
        fast = harness.run(repo, "--tier", "fast", "--list")
        self.assertEqual(fast.returncode, 0, fast.stdout + fast.stderr)
        ids = [line for line in fast.stdout.splitlines() if not line.startswith("[INFO]")]
        self.assertEqual(len(ids), 4)
        self.assertRegex(fast.stdout, r"(?m)^\[INFO\] 4 个用例（tier=fast；2 个模块）$")
        self.assertIn("另有 1 个模块属于全量档（本次不收集）：test_zzz_heavy", fast.stdout)
        self.assertIn("--tier full", fast.stdout)

        proc = harness.run(repo, "--tier", "fast")
        self.assertIn("collected = 4 条（tier=fast；模块 2 个）", harness.result_body(proc))
        full = harness.run(repo, "--tier", "full", "--list")
        full_ids = [line for line in full.stdout.splitlines() if not line.startswith("[INFO]")]
        self.assertEqual(len(full_ids), 7)
        full_proc = harness.run(repo, "--tier", "full")
        self.assertIn("collected = 7 条（tier=full；模块 3 个）", harness.result_body(full_proc))

    def test_the_real_list_count_is_count_test_cases(self):
        proc = subprocess.run([PYTHON, RUN_ALL, "--tier", "full", "--list"], cwd=harness.ROOT,
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=900)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        ids = [line for line in proc.stdout.splitlines() if not line.startswith("[INFO]")]
        reported = int(re.search(r"(?m)^\[INFO\] (\d+) 个用例", proc.stdout).group(1))
        suite = unittest.defaultTestLoader.discover(HERE, pattern="test_*.py", top_level_dir=HERE)
        # --list 的条数就是 countTestCases()：旧实现只走一层，405 vs 真数。
        self.assertEqual(reported, suite.countTestCases())
        self.assertEqual(len(ids), reported)

    def test_the_fast_list_is_the_full_list_minus_the_heavy_modules(self):
        suite = unittest.defaultTestLoader.discover(HERE, pattern="test_*.py", top_level_dir=HERE)
        heavy = 0
        for group in suite:
            if isinstance(group, unittest.TestSuite) and run_all.module_label(group) in run_all.FULL_TIER_ONLY:
                heavy += group.countTestCases()
        fast = subprocess.run([PYTHON, RUN_ALL, "--tier", "fast", "--list"], cwd=harness.ROOT,
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=900)
        reported = int(re.search(r"(?m)^\[INFO\] (\d+) 个用例", fast.stdout).group(1))
        self.assertEqual(reported, suite.countTestCases() - heavy)


if __name__ == "__main__":
    unittest.main(verbosity=2)
