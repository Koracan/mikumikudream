#!/usr/bin/env python3
# SELF-TEST-MODULE: tests/run_all.py -- the tier registry and the scope it reports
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
               '    "test_zzz_heavy": "a heavy module in the fixture: it has to be named as moved out of the fast tier",\n}')


#: 假档注入：把 TIER_FULL 那一整行换成它自己 + 一条假档行（假仓库夹具往 TIER_SCOPE 里插一个假档
#: 就靠替换这一整行）。假档行形如判据钉的那样：一张具名表 + 一条命令。
FAKE_TIER_ENTRY = ("    (TIER_FULL, (REST_GROUP, FULL_TIER_ONLY), FULL_TIER_HINT),",
                   "    (TIER_FULL, (REST_GROUP, FULL_TIER_ONLY), FULL_TIER_HINT),\n"
                   "    ('fake', ({'test_zzz_fake': 'the fixture put it in a fake tier'},),"
                   " 'mise run test --tier fake'),")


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
                         "a module the fast tier does not collect must not show up in the result file")
        counts = harness.result_line(proc)
        self.assertIn("passed 2", counts)
        self.assertIn("skipped 0", counts, "not collecting is not a skip: the meaning of the 0-skip baseline is unchanged")
        self.assertIn("not run full tier 3 cases", counts)
        self.assertIn("--tier full", counts, "the summary has to say how to reach them")
        self.assertRegex(body, r"(?m)^not-run = full tier 3 cases \(modules: test_zzz_heavy\)")

    def test_the_full_tier_collects_it(self):
        repo = harness.make_repo("tier-full", {
            "test_aaa_light.py": harness.trivial_module(cases=2),
            "test_zzz_heavy.py": harness.trivial_module(cases=3),
        }, edits=[HEAVY_ENTRY])
        proc = harness.run(repo, "--tier", "full")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        self.assertIn("test_zzz_heavy", harness.section_names(body))
        self.assertIn("passed 5", harness.result_line(proc))
        #   旧断言钉的是噪声：全量档跑今天会印一句退化的 "full tier 0 cases"（hidden 硬编码成空的产物，
        #   不是信息）。泛化之后桶列表为空 ⇒ 那句整体不出现，剩下 foreign / prestage 两段照旧。
        self.assertNotIn("full tier 0 cases", harness.result_line(proc))
        self.assertRegex(harness.result_line(proc), r"not run foreign build 0 cases; prestage not run ")
        self.assertRegex(body, r"(?m)^tier = full$")


class NotRunBucketsComeFromOneListTest(unittest.TestCase):
    """未跑射程的三个使用点读的是同一份桶列表（TIER_SCOPE），不再各自硬编码档名。"""

    def test_an_injected_tier_shows_up_in_all_three_places_after_the_full_tier(self):
        repo = harness.make_repo("tier-fake", {
            "test_aaa_light.py": harness.trivial_module(cases=2),
            "test_zzz_heavy.py": harness.trivial_module(cases=3),
            "test_zzz_fake.py": harness.trivial_module(cases=2),
        }, edits=[HEAVY_ENTRY, FAKE_TIER_ENTRY])
        proc = harness.run(repo)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        line = harness.result_line(proc)
        #   [RESULT] 从句：full 那句在前、fake 那句在后（顺序 = TIER_SCOPE 的顺序，用 index 比，不靠人眼看）。
        self.assertIn("full tier 3 cases (run them with: mise run test --tier full)", line)
        self.assertIn("fake tier 2 cases (run them with: mise run test --tier fake)", line)
        self.assertLess(line.index("full tier 3 cases"), line.index("fake tier 2 cases"),
                        "the buckets are reported in the declared order: fast -> full -> ...")
        #   头部 not-run 键：同一份列表、带模块名的那一版。
        body = harness.result_body(proc)
        self.assertRegex(body, r"(?m)^not-run = full tier 3 cases \(modules: test_zzz_heavy\)"
                         r" \(run them with: mise run test --tier full\); "
                         r"fake tier 2 cases \(modules: test_zzz_fake\) \(run them with: mise run test --tier fake\)")
        #   --list 的 [INFO] 行：同一份列表，逐桶一行，顺序同样在 full 之后。
        listing = harness.run(repo, "--list")
        self.assertEqual(listing.returncode, 0, listing.stdout + listing.stderr)
        self.assertIn("[INFO] 1 more modules belong to the full tier (not collected this time): test_zzz_heavy;"
                      " run them with: mise run test --tier full", listing.stdout)
        self.assertIn("[INFO] 1 more modules belong to the fake tier (not collected this time): test_zzz_fake;"
                      " run them with: mise run test --tier fake", listing.stdout)
        self.assertLess(listing.stdout.index("the full tier"), listing.stdout.index("the fake tier"),
                        "the --list buckets are reported in the declared order too")

    def test_without_the_injected_tier_the_bucket_is_gone(self):
        """反证：同一份仓库、不带那条假档行 ⇒ fake 那句在三处都不出现。"""
        repo = harness.make_repo("tier-fake-absent", {
            "test_aaa_light.py": harness.trivial_module(cases=2),
            "test_zzz_heavy.py": harness.trivial_module(cases=3),
            "test_zzz_fake.py": harness.trivial_module(cases=2),
        }, edits=[HEAVY_ENTRY])
        proc = harness.run(repo)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertNotIn("fake tier", harness.result_line(proc))
        self.assertNotIn("fake tier", harness.result_body(proc))
        listing = harness.run(repo, "--list")
        self.assertEqual(listing.returncode, 0, listing.stdout + listing.stderr)
        self.assertNotIn("fake tier", listing.stdout)

    def test_with_no_declared_tier_beyond_the_run_the_bucket_sentence_is_gone(self):
        """桶列表为空时三处都不出现（同一条规则，不是三个特例）；foreign / prestage 两段照旧。"""
        repo = harness.make_repo("tier-empty", {
            "test_aaa_light.py": harness.trivial_module(cases=2),
        })
        proc = harness.run(repo)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        line = harness.result_line(proc)
        self.assertRegex(line, r"not run foreign build 0 cases; prestage not run ",
                         "with no declared tier beyond the run itself there is no bucket sentence")
        body = harness.result_body(proc)
        self.assertRegex(body, r"(?m)^not-run = foreign build 0 cases; prestage not run ")
        listing = harness.run(repo, "--list")
        self.assertEqual(listing.returncode, 0, listing.stdout + listing.stderr)
        self.assertNotIn("more modules belong to", listing.stdout)


class RegistryMustBeRealTest(unittest.TestCase):
    def test_the_real_registry_names_real_modules_with_non_empty_reasons(self):
        self.assertTrue(run_all.FULL_TIER_ONLY, "the fast-tier registry is empty: the heavy modules have to be named as moved out")
        self.assertEqual(run_all.registry_problems(run_all.FULL_TIER_ONLY), [])
        self.assertEqual(run_all.registry_problems(run_all.PACKAGE_STAGE_CONSUMERS), [])

    def test_a_registry_entry_naming_a_module_that_does_not_exist_is_red(self):
        repo = harness.make_repo("registry-bogus", {"test_aaa.py": harness.trivial_module()},
                                 edits=[("FULL_TIER_ONLY = {}", 'FULL_TIER_ONLY = {\n'
                                         '    "test_zzz_not_a_module": "a reason that reads very well",\n}')])
        proc = harness.run(repo)
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("test_zzz_not_a_module", proc.stderr)
        self.assertIn("does not exist", proc.stderr)
        self.assertNotIn("[RESULT]", proc.stdout, "a broken registry means the run must not happen")

    def test_a_registry_entry_with_an_empty_reason_is_red(self):
        repo = harness.make_repo("registry-empty-reason", {"test_aaa.py": harness.trivial_module()},
                                 edits=[("FULL_TIER_ONLY = {}", 'FULL_TIER_ONLY = {\n'
                                         '    "test_aaa": "",\n}')])
        proc = harness.run(repo)
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("test_aaa", proc.stderr)
        self.assertIn("the reason is empty", proc.stderr)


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
        self.assertRegex(fast.stdout, r"(?m)^\[INFO\] 4 cases \(tier=fast; 2 modules\)$")
        self.assertIn("1 more modules belong to the full tier (not collected this time): test_zzz_heavy", fast.stdout)
        self.assertIn("--tier full", fast.stdout)

        proc = harness.run(repo, "--tier", "fast")
        self.assertIn("collected = 4 cases (tier=fast; 2 modules)", harness.result_body(proc))
        full = harness.run(repo, "--tier", "full", "--list")
        full_ids = [line for line in full.stdout.splitlines() if not line.startswith("[INFO]")]
        self.assertEqual(len(full_ids), 7)
        full_proc = harness.run(repo, "--tier", "full")
        self.assertIn("collected = 7 cases (tier=full; 3 modules)", harness.result_body(full_proc))

    def test_the_real_list_count_is_count_test_cases(self):
        proc = subprocess.run([PYTHON, RUN_ALL, "--tier", "full", "--list"], cwd=harness.ROOT,
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=900)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        ids = [line for line in proc.stdout.splitlines() if not line.startswith("[INFO]")]
        reported = int(re.search(r"(?m)^\[INFO\] (\d+) cases", proc.stdout).group(1))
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
        reported = int(re.search(r"(?m)^\[INFO\] (\d+) cases", fast.stdout).group(1))
        self.assertEqual(reported, suite.countTestCases() - heavy)


if __name__ == "__main__":
    unittest.main(verbosity=2)
