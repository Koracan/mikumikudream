#!/usr/bin/env python3
# SELF-TEST-MODULE: tests/run_all.py -- the tier registry and the scope it reports
"""原来这里还判 --list 印出的 bucket 话术与 [RESULT] 里的 not-run 从句；现在同一件事读读数 header 的
not-run / collected 格子与 kind=run 的计数。删掉的两条（fast --list 的 bucket 顺序、self-test --list
不印 bucket）只剩 stdout 句子：bucket 的内容与顺序由 NotRunBucketsComeFromOneListTest 读 header 判。
--list 的模块清单本身仍判（它是三档双向覆盖那条结构判据的机器面）。
"""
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


def listed_ids(proc):
    return [line for line in (proc.stdout or "").splitlines() if not line.startswith("[INFO]")]

HEAVY_ENTRY = ("FULL_TIER_ONLY = {}", 'FULL_TIER_ONLY = {\n'
               '    "test_zzz_heavy": "a heavy module in the fixture: it has to be named as moved out of the fast tier",\n}')


FAKE_TIER_ENTRY = ("    (TIER_FULL, (REST_GROUP, FULL_TIER_ONLY), FULL_TIER_HINT),",
                   "    (TIER_FULL, (REST_GROUP, FULL_TIER_ONLY), FULL_TIER_HINT),\n"
                   "    ('fake', ({'test_zzz_fake': 'the fixture put it in a fake tier'},),"
                   " 'mise run test --tier fake'),")


SELF_TEST_MARKED = "# SELF-TEST-MODULE: tests/run_all.py -- the fixture\n" + harness.trivial_module(cases=2)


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
        run = harness.run_record(proc)
        self.assertEqual(run.get("passed"), 2)
        self.assertEqual(run.get("skipped"), 0, "not collecting is not a skip: the meaning of the 0-skip baseline is unchanged")
        not_run = harness.header_cell(proc, "not-run")
        self.assertRegex(not_run, r"^full tier 3 cases \(modules: test_zzz_heavy\)")
        self.assertIn("--tier full", not_run, "the header cell has to say how to reach them")

    def test_the_full_tier_collects_it(self):
        repo = harness.make_repo("tier-full", {
            "test_aaa_light.py": harness.trivial_module(cases=2),
            "test_zzz_heavy.py": harness.trivial_module(cases=3),
        }, edits=[HEAVY_ENTRY])
        proc = harness.run(repo, "--tier", "full")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        self.assertIn("test_zzz_heavy", harness.section_names(body))
        self.assertEqual(harness.run_record(proc).get("passed"), 5)
        not_run = harness.header_cell(proc, "not-run")
        self.assertNotIn("full tier 0 cases", not_run)
        self.assertRegex(not_run, r"^foreign build 0 cases; prestage not run ")
        self.assertRegex(body, r"(?m)^tier = full$")


class NotRunBucketsComeFromOneListTest(unittest.TestCase):

    def test_an_injected_tier_shows_up_in_all_three_places_after_the_full_tier(self):
        repo = harness.make_repo("tier-fake", {
            "test_aaa_light.py": harness.trivial_module(cases=2),
            "test_zzz_heavy.py": harness.trivial_module(cases=3),
            "test_zzz_fake.py": harness.trivial_module(cases=2),
        }, edits=[HEAVY_ENTRY, FAKE_TIER_ENTRY])
        proc = harness.run(repo)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        not_run = harness.header_cell(proc, "not-run")
        self.assertIn("full tier 3 cases", not_run)
        self.assertIn("fake tier 2 cases", not_run)
        self.assertIn("mise run test --tier full", not_run)
        self.assertIn("mise run test --tier fake", not_run)
        self.assertLess(not_run.index("full tier 3 cases"), not_run.index("fake tier 2 cases"),
                        "the buckets are declared in the declared order: fast -> full -> ...")
        body = harness.result_body(proc)
        self.assertRegex(body, r"(?m)^not-run = full tier 3 cases \(modules: test_zzz_heavy\)"
                         r" \(run them with: mise run test --tier full\); "
                         r"fake tier 2 cases \(modules: test_zzz_fake\) \(run them with: mise run test --tier fake\)")

    def test_without_the_injected_tier_the_bucket_is_gone(self):
        repo = harness.make_repo("tier-fake-absent", {
            "test_aaa_light.py": harness.trivial_module(cases=2),
            "test_zzz_heavy.py": harness.trivial_module(cases=3),
            "test_zzz_fake.py": harness.trivial_module(cases=2),
        }, edits=[HEAVY_ENTRY])
        proc = harness.run(repo)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertNotIn("fake tier", harness.header_cell(proc, "not-run"))
        self.assertNotIn("fake tier", harness.result_body(proc))

    def test_with_no_declared_tier_beyond_the_run_the_bucket_sentence_is_gone(self):
        repo = harness.make_repo("tier-empty", {
            "test_aaa_light.py": harness.trivial_module(cases=2),
        })
        proc = harness.run(repo)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        not_run = harness.header_cell(proc, "not-run")
        self.assertRegex(not_run, r"^foreign build 0 cases; prestage not run ",
                         "with no declared tier beyond the run itself there is no bucket sentence")
        body = harness.result_body(proc)
        self.assertRegex(body, r"(?m)^not-run = foreign build 0 cases; prestage not run ")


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
        self.assertIsNone(harness.result_path(proc),
                          "a broken registry means the run must not happen: no reading may be written")

    def test_a_registry_entry_with_an_empty_reason_is_red(self):
        repo = harness.make_repo("registry-empty-reason", {"test_aaa.py": harness.trivial_module()},
                                 edits=[("FULL_TIER_ONLY = {}", 'FULL_TIER_ONLY = {\n'
                                         '    "test_aaa": "",\n}')])
        proc = harness.run(repo)
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIsNone(harness.result_path(proc), "an empty reason refuses the run before any reading is written")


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

        proc = harness.run(repo, "--tier", "fast")
        self.assertEqual(harness.header_cell(proc, "collected"), "4 cases (tier=fast; 2 modules)")
        full = harness.run(repo, "--tier", "full", "--list")
        full_ids = [line for line in full.stdout.splitlines() if not line.startswith("[INFO]")]
        self.assertEqual(len(full_ids), 7)
        full_proc = harness.run(repo, "--tier", "full")
        self.assertEqual(harness.header_cell(full_proc, "collected"), "7 cases (tier=full; 3 modules)")

    def test_the_real_list_count_is_count_test_cases(self):
        proc = subprocess.run([PYTHON, RUN_ALL, "--tier", "full", "--list"], cwd=harness.ROOT,
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=900)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        ids = [line for line in proc.stdout.splitlines() if not line.startswith("[INFO]")]
        reported = int(re.search(r"(?m)^\[INFO\] (\d+) cases", proc.stdout).group(1))
        suite = unittest.defaultTestLoader.discover(HERE, pattern="test_*.py", top_level_dir=HERE)
        self_test = 0
        for group in suite:
            if isinstance(group, unittest.TestSuite) and run_all.module_label(group) in run_all.SELF_TEST_ONLY:
                self_test += group.countTestCases()
        self.assertEqual(reported, suite.countTestCases() - self_test)
        self.assertEqual(len(ids), reported)


class ThreeTiersCoverEverythingTest(unittest.TestCase):

    def discovered(self):
        suite = unittest.defaultTestLoader.discover(HERE, pattern="test_*.py", top_level_dir=HERE)
        table = {}
        for group in suite:
            if isinstance(group, unittest.TestSuite):
                table[run_all.module_label(group)] = group.countTestCases()
        return table

    def listed(self, tier, files):
        """import 不进来的模块在 --list 里只留一行 _FailedTest（括号里是 unittest.loader 的路径），不算模块"""
        proc = subprocess.run([PYTHON, RUN_ALL, "--list", "--tier", tier], cwd=harness.ROOT,
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=900)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        reported = None
        modules = set()
        for line in proc.stdout.splitlines():
            if line.startswith("[INFO] "):
                if " cases (tier=" in line:
                    reported = int(line.split()[1])
                continue
            if not line.strip():
                continue
            self.assertIn(" (", line, "this listed line does not name a module: %s" % line)
            name = line.split(" (", 1)[1].split(".", 1)[0]
            if name in files:
                modules.add(name)
        self.assertIsNotNone(reported, "no [INFO] count line in --list: %s" % proc.stdout)
        return reported, modules

    def test_the_three_tiers_cover_the_whole_tests_directory_both_ways(self):
        files = set(run_all.module_names("test_*.py"))
        discovered = self.discovered()
        unimportable = sorted(files - set(discovered))
        full = set(run_all.FULL_TIER_ONLY)
        self_test = set(run_all.SELF_TEST_ONLY)
        self.assertEqual(sorted(full & self_test), [], "the two registries must not intersect")
        self.assertEqual(sorted(self_test - files), [],
                         "the self-test registry names modules that are not in tests/: %s" % sorted(self_test - files))
        self.assertEqual(sorted(full - files), [],
                         "the full-tier registry names modules that are not in tests/: %s" % sorted(full - files))
        expected = {
            "fast": files - full - self_test,
            "full": files - self_test,
            "self-test": self_test,
        }
        union = set()
        for tier in ("fast", "full", "self-test"):
            reported, modules = self.listed(tier, files)
            want = expected[tier] - set(unimportable)
            self.assertEqual(sorted(modules - want), [],
                             "%s tier collects modules no registry puts there: %s" % (tier, sorted(modules - want)))
            self.assertEqual(sorted(want - modules), [],
                             "%s tier does not collect modules it is supposed to (this environment imported"
                             " %d of %d modules; the rest are excused): %s"
                             % (tier, len(discovered), len(files), sorted(want - modules)))
            excused = sum(1 for name in unimportable if name in expected[tier])
            held = sum(discovered[name] for name in sorted(modules))
            self.assertEqual(reported, held + excused,
                             "%s tier: --list reports %s cases but the listed modules hold %d (%d excused)"
                             % (tier, reported, held, excused))
            union |= modules
        self.assertEqual(sorted(union - files), [],
                         "a tier collects modules outside tests/: %s" % sorted(union - files))
        self.assertEqual(sorted(files - set(unimportable) - union), [],
                         "modules outside every tier: %s" % sorted(files - set(unimportable) - union))

    # 原来还判过 --list 印出的两句 bucket 话术及其先后（test_the_fast_tier_reports_the_full_and_self_test_buckets_in_order）
    # 与 self-test --list 不印它（test_the_self_test_list_reports_no_buckets）。那是 runner 的 stdout 散文；
    # bucket 的内容与顺序现在读 fast 那一跑读数 header 的 not-run 格子（NotRunBucketsComeFromOneListTest），
    # 而 test_run_all_result_file_header 判 fast 那一格真的在读数里。若 --list 的形状本身进了产品面，再重新立。


class SelfTestTierReportsNoScopeTest(unittest.TestCase):

    def repo(self):
        return harness.make_repo("tier-self-test", {
            "test_aaa_green.py": SELF_TEST_MARKED,
            "test_bbb_plain.py": harness.trivial_module(cases=1),
        }, registries={"SELF_TEST_ONLY": {"test_aaa_green": "the fixture's self-test module"}})

    def test_the_self_test_run_reports_no_scope(self):
        proc = harness.run(self.repo(), "--tier", "self-test")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertNotIn("not-run", harness.reading(proc)["header"])
        body = harness.result_body(proc)
        self.assertNotRegex(body, r"(?m)^not-run = ")

    def test_the_same_repo_as_a_fast_run_still_reports_the_not_run_key(self):
        proc = harness.run(self.repo(), "--tier", "fast")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertRegex(harness.result_body(proc), r"(?m)^not-run = ")


class SelfTestMarkerAndRegistryTest(unittest.TestCase):

    def test_the_real_markers_and_the_registry_agree(self):
        self.assertEqual(run_all.self_test_registry_problems(), [])
        self.assertEqual(sorted(run_all.declared_self_test_modules()), sorted(run_all.SELF_TEST_ONLY),
                         "the marked modules and the registry keys have to be the same set")

    def test_a_marked_module_that_is_not_in_the_registry_is_red(self):
        repo = harness.make_repo("self-test-unregistered", {
            "test_aaa_marked.py": SELF_TEST_MARKED,
        })
        proc = harness.run(repo)
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIsNone(harness.result_path(proc),
                          "an unregistered self-test module refuses the run before any reading is written")

    def test_a_registered_module_without_its_marker_is_red(self):
        repo = harness.make_repo("self-test-unmarked", {
            "test_aaa_plain.py": harness.trivial_module(),
        }, registries={"SELF_TEST_ONLY": {"test_aaa_plain": "the fixture's self-test module without its marker"}})
        proc = harness.run(repo)
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIsNone(harness.result_path(proc), "a registry entry without its marker refuses the run")

    def test_a_marker_with_an_empty_entry_is_red(self):
        repo = harness.make_repo("self-test-empty-entry", {
            "test_aaa_empty.py": "# SELF-TEST-MODULE:  -- the entry under test is missing\n" + harness.trivial_module(),
        }, registries={"SELF_TEST_ONLY": {"test_aaa_empty": "the fixture's self-test module with an empty entry"}})
        proc = harness.run(repo)
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIsNone(harness.result_path(proc), "an empty marker refuses the run")


def collected_modules(pattern):
    return run_all.module_names(run_all.normalize_pattern(pattern))


class PatternNormalisationTest(unittest.TestCase):
    """少写 .py 的 pattern 静默收 0 个模块而 rc 仍是 0（看起来像绿），所以归一化要判"""

    def test_a_segment_without_the_suffix_gets_the_suffix_filled_in(self):
        self.assertEqual(run_all.normalize_pattern("test_84_api_json_exit"),
                         "test_84_api_json_exit.py")
        for given in ("test_84_api_json_exit.py", "test_84_*.py", "test_*.py"):
            self.assertEqual(run_all.normalize_pattern(given), given)

    def test_not_giving_a_pattern_stays_not_giving_one(self):
        self.assertIsNone(run_all.normalize_pattern(None),
                          "no --pattern at all means the tier decides; it is not the default string")

    def test_the_suffixless_spelling_of_the_default_pattern_lands_on_the_default(self):
        self.assertEqual(run_all.normalize_pattern("test_*"), run_all.DEFAULT_PATTERN)

    def test_a_union_normalises_segment_by_segment(self):
        self.assertEqual(run_all.normalize_pattern("test_aaa.py|test_bbb"), "test_aaa.py|test_bbb.py")
        self.assertEqual(run_all.normalize_pattern("test_aaa|test_bbb"), "test_aaa.py|test_bbb.py")

    def test_the_collected_modules_do_not_depend_on_the_suffix(self):
        want = collected_modules("test_84_api_json_exit.py")
        self.assertEqual(want, ["test_84_api_json_exit"],
                         "the module this ticket names has to really exist in tests/")
        self.assertEqual(collected_modules("test_84_api_json_exit"), want)
        self.assertEqual(collected_modules("test_84_api_json_exit*"), want)

    def test_a_union_collects_every_named_module_and_counts_a_module_once(self):
        first = collected_modules("test_run_all_tiers.py")
        second = collected_modules("test_run_all_result_file.py")
        self.assertEqual(collected_modules("test_run_all_tiers|test_run_all_result_file"),
                         sorted(set(first) | set(second)))
        self.assertEqual(collected_modules("test_run_all_tiers.py|test_run_all_tiers.py"), first,
                         "a module named twice is still one module")


class PatternWithoutThePySuffixRunsTheSameCasesTest(unittest.TestCase):

    def fixture(self, name):
        return harness.make_repo(name, {
            "test_aaa_green.py": harness.trivial_module(cases=2),
            "test_bbb_green.py": harness.trivial_module(cases=3)})

    def test_the_suffixless_pattern_lists_exactly_the_same_thing(self):
        repo = self.fixture("pattern-suffixless")
        with_suffix = harness.run(repo, "--pattern", "test_aaa_green.py", "--list")
        without = harness.run(repo, "--pattern", "test_aaa_green", "--list")
        self.assertEqual(without.returncode, 0, without.stdout + without.stderr)
        self.assertEqual(listed_ids(without), listed_ids(with_suffix),
                         "the two spellings of the same pattern have to collect the very same cases")
        self.assertEqual(len(listed_ids(without)), 2)

    def test_a_union_pattern_lists_every_named_module(self):
        repo = self.fixture("pattern-union")
        proc = harness.run(repo, "--pattern", "test_aaa_green|test_bbb_green.py", "--list")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(len(listed_ids(proc)), 5,
                         "a union has to collect every segment it names, not the first one only")


class DefaultPatternRefusalTest(unittest.TestCase):

    def test_the_default_pattern_is_refused_before_anything_runs(self):
        proc = subprocess.run([PYTHON, RUN_ALL, "--tier", "fast", "--pattern", "test_*.py"],
                              cwd=harness.ROOT, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=900)
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIsNone(harness.result_path(proc),
                          "the default pattern is refused before anything runs: no reading may be written")

    def test_a_suffixless_spelling_of_the_default_pattern_is_refused_too(self):
        proc = subprocess.run([PYTHON, RUN_ALL, "--tier", "fast", "--pattern", "test_*"],
                              cwd=harness.ROOT, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=900)
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIsNone(harness.result_path(proc),
                          "the suffixless spelling of the default pattern is refused before anything runs")

    def test_a_narrower_pattern_is_not_refused(self):
        proc = subprocess.run([PYTHON, RUN_ALL, "--tier", "full", "--pattern", "test_run_all_tiers.py", "--list"],
                              cwd=harness.ROOT, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=900)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_the_default_pattern_does_not_drift_between_the_two_sides(self):
        with open(os.path.join(harness.ROOT, "mise-tasks", "test.py"), "r", encoding="utf-8") as handle:
            text = handle.read()
        match = re.search(r'(?m)^DEFAULT_PATTERN = "(.*)"$', text)
        self.assertTrue(match, "mise-tasks/test.py has to declare DEFAULT_PATTERN")
        self.assertEqual(run_all.DEFAULT_PATTERN, match.group(1))


if __name__ == "__main__":
    unittest.main(verbosity=2)
