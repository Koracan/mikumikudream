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


#: 一个带 SELF-TEST-MODULE: 标记的假模块（标记是**注释**，所以扫描认它；正文里再出现这个串
#: 不算 —— 扫描只认注释 token）。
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
        #   全量档 = 全集 − 自检档（自检族既不进快档也不进全量档）。
        self_test = 0
        for group in suite:
            if isinstance(group, unittest.TestSuite) and run_all.module_label(group) in run_all.SELF_TEST_ONLY:
                self_test += group.countTestCases()
        # --list 的条数就是 countTestCases()：旧实现只走一层，405 vs 真数。
        self.assertEqual(reported, suite.countTestCases() - self_test)
        self.assertEqual(len(ids), reported)


class ThreeTiersCoverEverythingTest(unittest.TestCase):
    """三档集合：快档 = 全集 −(FULL ∪ SELF)、全量档 = 全集 − SELF、自检档 = SELF；并集恰好覆盖全集（双向）。

    比的是**模块集**（从真仓 --list 的用例 id 里取模块名）与进程内 discovery 出来的模块表，
    多出来/漏掉的都点名。条数也在同一份上下文里对（discovery 的条数 == --list 的条数）。
    """

    def discovered(self):
        """进程内 discovery 出来的模块表：模块名 -> 用例数。"""
        suite = unittest.defaultTestLoader.discover(HERE, pattern="test_*.py", top_level_dir=HERE)
        table = {}
        for group in suite:
            if isinstance(group, unittest.TestSuite):
                table[run_all.module_label(group)] = group.countTestCases()
        return table

    def listed(self, tier, files):
        '''真仓 --list 的某一档：-> (它报的条数, 它列出来的模块集)。

        模块名从用例 id 的括号里取（method (module.Class.method)）。**这份环境里 import 不进来的
        模块**在 --list 里只留下一行 _FailedTest（括号里是 unittest.loader...，不是一个真模块名），
        那种行不算模块、它的那一条用例在下面按 unimportable 单独抵掉 —— 本判据判的是三档**集合**，
        不是这台机器的可导入性（一份没有 build/ 的工作树里就有一个这样的模块）。
        '''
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

    def test_the_fast_tier_reports_the_full_and_self_test_buckets_in_order(self):
        proc = subprocess.run([PYTHON, RUN_ALL, "--list", "--tier", "fast"], cwd=harness.ROOT,
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=900)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        lines = [line for line in proc.stdout.splitlines() if "more modules belong to" in line]
        self.assertEqual(len(lines), 2, "the fast tier has to report exactly two buckets: %s" % lines)
        self.assertIn("the full tier", lines[0])
        self.assertIn("run them with: mise run test --tier full", lines[0])
        self.assertIn("the self-test tier", lines[1])
        self.assertIn("run them with: mise run test --tier self-test", lines[1])
        self.assertLess(proc.stdout.index("the full tier"), proc.stdout.index("the self-test tier"),
                        "the buckets are reported in the declared order: fast -> full -> self-test")

    def test_the_self_test_list_reports_no_buckets(self):
        proc = subprocess.run([PYTHON, RUN_ALL, "--list", "--tier", "self-test"], cwd=harness.ROOT,
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=900)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertNotIn("more modules belong to", proc.stdout)


class SelfTestTierReportsNoScopeTest(unittest.TestCase):
    """自检档是显式窄跑，三处都不报射程。"""

    def repo(self):
        return harness.make_repo("tier-self-test", {
            "test_aaa_green.py": SELF_TEST_MARKED,
            "test_bbb_plain.py": harness.trivial_module(cases=1),
        }, registries={"SELF_TEST_ONLY": {"test_aaa_green": "the fixture's self-test module"}})

    def test_the_self_test_run_reports_no_scope(self):
        proc = harness.run(self.repo(), "--tier", "self-test")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertNotIn("not run", harness.result_line(proc))
        body = harness.result_body(proc)
        self.assertNotRegex(body, r"(?m)^not-run = ")

    def test_the_same_repo_as_a_fast_run_still_reports_the_not_run_key(self):
        """正控：同一份仓库改成普通 fast 跑 ⇒ not-run 行在（自检桶被报出来）。"""
        proc = harness.run(self.repo(), "--tier", "fast")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertRegex(harness.result_body(proc), r"(?m)^not-run = ")


class SelfTestMarkerAndRegistryTest(unittest.TestCase):
    """标记 ↔ 登记表双向判：漏登记 / 多登记 / 被测入口为空，三者都红并点名。"""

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
        self.assertIn("test_aaa_marked", proc.stderr)
        self.assertIn("SELF-TEST-MODULE", proc.stderr)
        self.assertNotIn("[RESULT]", proc.stdout)

    def test_a_registered_module_without_its_marker_is_red(self):
        repo = harness.make_repo("self-test-unmarked", {
            "test_aaa_plain.py": harness.trivial_module(),
        }, registries={"SELF_TEST_ONLY": {"test_aaa_plain": "the fixture's self-test module without its marker"}})
        proc = harness.run(repo)
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("test_aaa_plain", proc.stderr)
        self.assertIn("SELF-TEST-MODULE", proc.stderr)

    def test_a_marker_with_an_empty_entry_is_red(self):
        repo = harness.make_repo("self-test-empty-entry", {
            "test_aaa_empty.py": "# SELF-TEST-MODULE:  -- the entry under test is missing\n" + harness.trivial_module(),
        }, registries={"SELF_TEST_ONLY": {"test_aaa_empty": "the fixture's self-test module with an empty entry"}})
        proc = harness.run(repo)
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("test_aaa_empty", proc.stderr)


def collected_modules(pattern):
    """一个用户会写出来的 pattern 收集到的模块表：归一化 + 收集（入口点走的就是这两步）。"""
    return run_all.module_names(run_all.normalize_pattern(pattern))


class PatternNormalisationTest(unittest.TestCase):
    """--pattern 的归一化：没写 .py 的段补上后缀，PATTERN_SEPARATOR 分隔的几段是并集。

    这条病的老样子：`--pattern test_84_api_json_exit` 静默收集 0 个模块、rc 仍是 0（看起来像绿）。
    归一化**只有一处实现**（tests/run_all_collect.py 的 normalize_pattern），两个入口点读同一份；
    这里判的是那一份的行为与「已经带 .py 的输入逐字不变」。
    """

    def test_a_segment_without_the_suffix_gets_the_suffix_filled_in(self):
        self.assertEqual(run_all.normalize_pattern("test_84_api_json_exit"),
                         "test_84_api_json_exit.py")
        # 反证：已经带 .py 的段**一个字节都不动**（收集集与打出来的那个 pattern 都不跟着变）。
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
        # 这一条判的是「glob 也收得到同一批」，所以 glob 要**恰好**只盖住这一个模块：
        # 那一份按族切开之后 test_84_* 底下多了四份兄弟（split 那一票），于是把 glob 收窄到
        # 这个名字自己的前缀 —— 判的东西（后缀不影响收集集）一个字没变。
        self.assertEqual(collected_modules("test_84_api_json_exit*"), want)

    def test_a_union_collects_every_named_module_and_counts_a_module_once(self):
        first = collected_modules("test_run_all_tiers.py")
        second = collected_modules("test_run_all_result_file.py")
        self.assertEqual(collected_modules("test_run_all_tiers|test_run_all_result_file"),
                         sorted(set(first) | set(second)))
        self.assertEqual(collected_modules("test_run_all_tiers.py|test_run_all_tiers.py"), first,
                         "a module named twice is still one module")


class PatternWithoutThePySuffixRunsTheSameCasesTest(unittest.TestCase):
    """端到端那一半（假仓库里跑真的 runner）：少写后缀收集到的用例**逐字相同**，不是 0 条。"""

    def fixture(self, name):
        return harness.make_repo(name, {
            "test_aaa_green.py": harness.trivial_module(cases=2),
            "test_bbb_green.py": harness.trivial_module(cases=3)})

    def test_the_suffixless_pattern_lists_exactly_the_same_thing(self):
        repo = self.fixture("pattern-suffixless")
        with_suffix = harness.run(repo, "--pattern", "test_aaa_green.py", "--list")
        without = harness.run(repo, "--pattern", "test_aaa_green", "--list")
        self.assertEqual(without.returncode, 0, without.stdout + without.stderr)
        self.assertEqual(without.stdout.splitlines(), with_suffix.stdout.splitlines(),
                         "the two spellings of the same pattern have to collect the very same cases")
        self.assertIn("[INFO] 2 cases (tier=pattern; 1 modules)", without.stdout)

    def test_a_union_pattern_lists_every_named_module(self):
        repo = self.fixture("pattern-union")
        proc = harness.run(repo, "--pattern", "test_aaa_green|test_bbb_green.py", "--list")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("[INFO] 5 cases (tier=pattern; 2 modules)", proc.stdout,
                      "a union has to collect every segment it names, not the first one only")


class DefaultPatternRefusalTest(unittest.TestCase):
    """默认 pattern 串在 runner 侧建之前被拒（与入口点那句判词同一口气）。"""

    def test_the_default_pattern_is_refused_before_anything_runs(self):
        proc = subprocess.run([PYTHON, RUN_ALL, "--tier", "fast", "--pattern", "test_*.py"],
                              cwd=harness.ROOT, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=900)
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        fail_lines = [line for line in proc.stderr.splitlines() if line.startswith("[FAIL] ")]
        self.assertEqual(len(fail_lines), 3, "the refusal has to be three [FAIL] lines: %s" % fail_lines)
        self.assertIn("test_*.py", fail_lines[0])
        self.assertIn("the collected set is decided by the tier", fail_lines[0])
        self.assertNotIn("[RESULT]", proc.stdout)

    def test_a_suffixless_spelling_of_the_default_pattern_is_refused_too(self):
        """少写后缀的 test_* 归一化之后就是默认那个串：同一条判词、同一个退出码，且两个都点名。"""
        proc = subprocess.run([PYTHON, RUN_ALL, "--tier", "fast", "--pattern", "test_*"],
                              cwd=harness.ROOT, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=900)
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        fail_lines = [line for line in proc.stderr.splitlines() if line.startswith("[FAIL] ")]
        self.assertEqual(len(fail_lines), 3, "the refusal has to be three [FAIL] lines: %s" % fail_lines)
        self.assertIn("--pattern test_*", fail_lines[0],
                      "the verdict has to name what was written: %s" % fail_lines[0])
        self.assertIn("normalizes to test_*.py", fail_lines[0],
                      "the verdict has to say what it normalises to (that is why it is the default): %s"
                      % fail_lines[0])
        self.assertIn("the collected set is decided by the tier", fail_lines[0])
        self.assertNotIn("[RESULT]", proc.stdout)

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
