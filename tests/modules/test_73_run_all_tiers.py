#!/usr/bin/env python3
# SELF-TEST-MODULE: tests/run_all.py -- the tier registry and the scope it reports
import os
import re
import subprocess
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if TESTS not in sys.path:
    sys.path.insert(0, TESTS)

import run_all            # noqa: E402
import run_all_harness as harness  # noqa: E402

PYTHON = sys.executable
RUN_ALL = os.path.join(TESTS, "run_all.py")

#: import 不进来的模块在 --list 里只有一行 unittest.loader._FailedTest 占位：它算 runner 数进去的一个 case。
PLACEHOLDER_MODULE = "unittest.loader"


def module_of(group):
    """一个 import 不进来的模块在 discovery 里只剩一条占位用例：它的方法名就是那个模块的名字。"""
    label = run_all.module_label(group)
    if label != PLACEHOLDER_MODULE:
        return label
    for case in group:
        name = getattr(case, "_testMethodName", "")
        if name.startswith("test_"):
            return name
    return label


def parse_listing(stdout, files):
    """--list 的机读面逐行读回来：每行是一个 case id，行尾括号里是它的模块 -> (自报 case 数, 模块, 行数, 占位行数)"""
    reported = None
    modules, rows, placeholders = set(), 0, 0
    for line in stdout.splitlines():
        if line.startswith("[INFO] "):
            if " cases (tier=" in line:
                reported = int(line.split()[1])
            continue
        if not line.strip():
            continue
        rows += 1
        if " (" not in line:
            raise AssertionError("this listed line does not name a module: %s" % line)
        tail = line.split(" (", 1)[1]
        if tail.startswith(PLACEHOLDER_MODULE + "."):
            placeholders += 1
            continue
        name = tail.split(".", 1)[0]
        if name not in files:
            raise AssertionError("this listed line names %r, which is not a module under tests/modules/: %s" % (name, line))
        modules.add(name)
    return reported, modules, rows, placeholders


def count_problems(reported, rows, held, placeholders):
    """自报数 == 行数，且 == 各模块 case 数之和加占位行数；两条都要。"""
    if reported is None:
        return ["--list printed no [INFO] <n> cases line: the runner did not say how many cases it counted"]
    problems = []
    if reported != rows:
        problems.append("--list reports %d case(s) but printed %d case id line(s)" % (reported, rows))
    if reported != held + placeholders:
        problems.append("--list reports %d case(s) but the listed modules hold %d case(s) and %d placeholder"
                        " line(s) hold the rest" % (reported, held, placeholders))
    return problems


HEAVY_ENTRY = ("FULL_TIER_ONLY = {}", 'FULL_TIER_ONLY = {\n'
               '    "test_zzz_heavy": "[slow] a heavy module in the fixture: it has to be named as moved out of the fast tier",\n}')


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


class RegistryMustBeRealTest(unittest.TestCase):
    def test_the_real_registry_names_real_modules_with_non_empty_reasons(self):
        self.assertTrue(run_all.FULL_TIER_ONLY, "the fast-tier registry is empty: the heavy modules have to be named as moved out")
        self.assertEqual(run_all.registry_problems(run_all.FULL_TIER_ONLY), [])
        self.assertEqual(run_all.registry_problems(run_all.PACKAGE_STAGE_CONSUMERS), [])


class ListMatchesTheCollectedSetTest(unittest.TestCase):
    def test_the_real_list_count_is_count_test_cases(self):
        proc = subprocess.run([PYTHON, RUN_ALL, "--tier", "full", "--list"], cwd=harness.ROOT,
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=900)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        ids = [line for line in proc.stdout.splitlines() if not line.startswith("[INFO]")]
        reported = int(re.search(r"(?m)^\[INFO\] (\d+) cases", proc.stdout).group(1))
        suite = unittest.defaultTestLoader.discover(harness.MODULES, pattern="test_*.py",
                                                    top_level_dir=harness.MODULES)
        self_test = 0
        for group in suite:
            if isinstance(group, unittest.TestSuite) and module_of(group) in run_all.SELF_TEST_ONLY:
                self_test += group.countTestCases()
        self.assertEqual(reported, suite.countTestCases() - self_test)
        self.assertEqual(len(ids), reported)


class ThreeTiersCoverEverythingTest(unittest.TestCase):

    def discovered(self):
        suite = unittest.defaultTestLoader.discover(harness.MODULES, pattern="test_*.py",
                                                    top_level_dir=harness.MODULES)
        table = {}
        for group in suite:
            if isinstance(group, unittest.TestSuite):
                table[run_all.module_label(group)] = group.countTestCases()
        return table

    def listed(self, tier, files):
        proc = subprocess.run([PYTHON, RUN_ALL, "--list", "--tier", tier], cwd=harness.ROOT,
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=900)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        return parse_listing(proc.stdout, files)

    def test_the_three_tiers_cover_the_whole_tests_directory_both_ways(self):
        files = set(run_all.module_names("test_*.py"))
        discovered = self.discovered()
        # 这一趟没 discovery 到的模块：自己不带用例的辅助模块与 import 不进来的模块都在这里。
        not_discovered = sorted(files - set(discovered))
        full = set(run_all.FULL_TIER_ONLY)
        self_test = set(run_all.SELF_TEST_ONLY)
        self.assertEqual(sorted(full & self_test), [], "the two registries must not intersect")
        self.assertEqual(sorted(self_test - files), [],
                         "the self-test registry names modules that are not in tests/modules/: %s" % sorted(self_test - files))
        self.assertEqual(sorted(full - files), [],
                         "the full-tier registry names modules that are not in tests/modules/: %s" % sorted(full - files))
        expected = {
            "fast": files - full - self_test,
            "full": files - self_test,
            "self-test": self_test,
        }
        union = set()
        for tier in ("fast", "full", "self-test"):
            reported, modules, rows, placeholders = self.listed(tier, files)
            want = expected[tier] - set(not_discovered)
            self.assertEqual(sorted(modules - want), [],
                             "%s tier collects modules no registry puts there: %s" % (tier, sorted(modules - want)))
            self.assertEqual(sorted(want - modules), [],
                             "%s tier does not collect modules it is supposed to (this environment imported"
                             " %d of %d modules; the rest are excused): %s"
                             % (tier, len(discovered), len(files), sorted(want - modules)))
            self.assertEqual(sorted(set(modules) - set(discovered)), [],
                             "%s tier lists %s, which this process could not discover: their case counts are unknown"
                             % (tier, sorted(set(modules) - set(discovered))))
            held = sum(discovered[name] for name in sorted(modules))
            problems = count_problems(reported, rows, held, placeholders)
            self.assertEqual(problems, [],
                             "%s tier: the case count --list reported and the lines it printed come from one "
                             "source and have to agree" % tier)
            union |= modules
        self.assertEqual(sorted(union - files), [],
                         "a tier collects modules outside tests/modules/: %s" % sorted(union - files))
        self.assertEqual(sorted(files - set(not_discovered) - union), [],
                         "modules outside every tier: %s" % sorted(files - set(not_discovered) - union))

    def test_the_count_judge_reads_a_placeholder_line_as_the_one_case_it_counts(self):
        stdout = """[INFO] 3 cases (tier=fast; 2 modules)
test_a (test_aaa_light.Light.test_a)
test_b (test_aaa_light.Light.test_b)
test_zzz_unimportable (unittest.loader._FailedTest.test_zzz_unimportable)
"""
        reported, modules, rows, placeholders = parse_listing(stdout, {"test_aaa_light"})
        self.assertEqual(sorted(modules), ["test_aaa_light"], "the placeholder line is not a module")
        self.assertEqual((reported, rows, placeholders), (3, 3, 1))
        self.assertEqual(count_problems(reported, rows, 2, placeholders), [],
                         "two cases in the listed module plus the one placeholder line is what the runner counted")

    def test_the_count_judge_goes_red_when_the_count_names_a_line_it_did_not_print(self):
        stdout = """[INFO] 3 cases (tier=fast; 1 module)
test_a (test_aaa_light.Light.test_a)
test_b (test_aaa_light.Light.test_b)
"""
        reported, _modules, rows, placeholders = parse_listing(stdout, {"test_aaa_light"})
        problems = count_problems(reported, rows, 2, placeholders)
        self.assertTrue(problems, "a --list that counted one case more than it printed went green")
        self.assertEqual(len(problems), 2, "both invariants are broken by that reading: %s" % problems)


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


class SelfTestMarkerAndRegistryTest(unittest.TestCase):

    def test_the_real_markers_and_the_registry_agree(self):
        self.assertEqual(run_all.self_test_registry_problems(), [])
        self.assertEqual(sorted(run_all.declared_self_test_modules()), sorted(run_all.SELF_TEST_ONLY),
                         "the marked modules and the registry keys have to be the same set")


def collected_modules(pattern):
    return run_all.module_names(run_all.normalize_pattern(pattern))


class PatternNormalisationTest(unittest.TestCase):
    """少写 .py 的 pattern 静默收 0 个模块而 rc 仍是 0，所以归一化要判。"""

    def test_the_collected_modules_do_not_depend_on_the_suffix(self):
        want = collected_modules("test_02_local_root.py")
        self.assertEqual(want, ["test_02_local_root"],
                         "the module this arm names has to really exist in tests/modules/")
        self.assertEqual(collected_modules("test_02_local_root"), want)
        self.assertEqual(collected_modules("test_02_local_root*"), want)


class PatternWithoutThePySuffixRunsTheSameCasesTest(unittest.TestCase):

    def fixture(self, name):
        return harness.make_repo(name, {
            "test_aaa_green.py": harness.trivial_module(cases=2),
            "test_bbb_green.py": harness.trivial_module(cases=3)})


class DefaultPatternRefusalTest(unittest.TestCase):

    def test_the_default_pattern_is_refused_before_anything_runs(self):
        proc = subprocess.run([PYTHON, RUN_ALL, "--tier", "fast", "--pattern", "test_*.py"],
                              cwd=harness.ROOT, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=900)
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIsNone(harness.result_path(proc),
                          "the default pattern is refused before anything runs: no reading may be written")

    def test_a_narrower_pattern_is_not_refused(self):
        proc = subprocess.run([PYTHON, RUN_ALL, "--tier", "full", "--pattern", "test_73_run_all_tiers.py", "--list"],
                              cwd=harness.ROOT, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=900)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
