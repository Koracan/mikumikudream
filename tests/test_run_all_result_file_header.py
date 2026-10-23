#!/usr/bin/env python3
"""原来这里还判 [INFO] 行上的 pattern=...、[RESULT] 里的 no-verdict 从句与 [UNKNOWN] 行；
现在同一件事读 header 的 pattern / verdict / not-run 格子与 kind=run / kind=case 记录。
两条用例的 stdout 断言因此删掉，用例本身仍判同一批格子。
"""
# SELF-TEST-MODULE: tests/run_all.py -- the shape and the identity of the run that leaves the reading
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
if os.path.join(ROOT, "tools") not in sys.path:
    sys.path.insert(0, os.path.join(ROOT, "tools"))

import hashing            # noqa: E402
import run_all            # noqa: E402
from run_all import block  # noqa: E402
import run_all_harness as harness  # noqa: E402

from run_all_result_file_support import (  # noqa: E402
    BLOCK_TAIL_FIXED,
    CRASHING_CASE,
    FAILING,
    cells_of,
    header_cell_problems,
    header_keys,
    header_verdict,
    make_the_exe_older_than_the_sources,
    prepare_a_tree_that_can_be_asked,
    records_of,
    run_git,
)


SELF_TEST_MARKED = ("# SELF-TEST-MODULE: tests/run_all.py -- the fixture" + chr(10)
                    + harness.trivial_module(cases=2))


class RunLabelAndScopePerModeTest(unittest.TestCase):

    def plain_repo(self, name):
        return harness.make_repo(name, {"test_aaa_green.py": harness.trivial_module(cases=2)})

    def self_test_repo(self, name):
        return harness.make_repo(name, {
            "test_aaa_green.py": SELF_TEST_MARKED,
            "test_bbb_plain.py": harness.trivial_module(cases=1),
        }, registries={"SELF_TEST_ONLY": {"test_aaa_green": "the fixture self-test module"}})

    def test_a_pattern_run_says_the_collection_came_from_the_pattern(self):
        proc = harness.run(self.plain_repo("pattern-label"), "--pattern", "test_aaa_green.py")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        self.assertIn("tier", header_keys(body))
        self.assertIn("tier-requested", header_keys(body))
        self.assertIn("tier = pattern", body)
        self.assertIn("tier-requested = fast", body,
                      "a pattern run has to say which tier decided what to build")
        run_row = [line for line in body.splitlines() if line.startswith("[RUN] ")][0]
        self.assertIn("tier=pattern", run_row)
        self.assertIn("-pattern-j", harness.result_path(proc),
                      "the result file name carries the same label as the header")

    def test_the_reported_pattern_is_the_one_that_was_really_used(self):
        repo = self.plain_repo("pattern-reported")
        given = harness.run(repo, "--pattern", "test_aaa_green.py")
        without = harness.run(repo, "--pattern", "test_aaa_green")
        for label, proc in (("with the .py suffix", given), ("without it", without)):
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            body = harness.result_body(proc)
            self.assertIn("pattern = test_aaa_green.py", body,
                          "%s: the header has to carry the pattern that was really used: %s" % (label, body))
            self.assertIn("collected = 2 cases (tier=pattern; 1 modules)", body)
            self.assertEqual(harness.header_cell(proc, "pattern"), "test_aaa_green.py")

    def test_a_pattern_that_collects_nothing_still_says_which_pattern_it_used(self):
        repo = self.plain_repo("pattern-nothing")
        proc = harness.run(repo, "--pattern", "test_zzz_nothing")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        self.assertIn("pattern = test_zzz_nothing.py", body)
        self.assertIn("collected = 0 cases (tier=pattern; 0 modules)", body)
        self.assertEqual(harness.header_cell(proc, "pattern"), "test_zzz_nothing.py")

    def test_a_plain_run_carries_no_tier_requested_line(self):
        proc = harness.run(self.plain_repo("plain-label"))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        self.assertIn("tier = fast", body)
        self.assertNotIn("tier-requested", header_keys(body))

    def test_a_self_test_run_reports_no_scope(self):
        proc = harness.run(self.self_test_repo("scope-self-test"), "--tier", "self-test")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        self.assertIn("tier = self-test", body)
        self.assertNotIn("not-run", header_keys(body),
                         "a self-test run is an explicitly narrow run: it must not report a scope")
        self.assertNotIn("not-run", harness.reading(proc)["header"])

    def test_a_pattern_run_reports_no_scope_either(self):
        proc = harness.run(self.self_test_repo("scope-pattern"), "--pattern", "test_aaa_green.py")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        self.assertNotIn("not-run", header_keys(body))
        self.assertNotIn("not-run", harness.reading(proc)["header"])

    def test_a_fast_run_still_reports_its_scope(self):
        proc = harness.run(self.self_test_repo("scope-fast"), "--tier", "fast")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        self.assertIn("not-run", header_keys(body))
        self.assertIn("not-run = self-test tier 2 cases (modules: test_aaa_green)"
                      " (run them with: mise run test --tier self-test); foreign build 0 cases", body)
        self.assertIn("self-test tier 2 cases", harness.header_cell(proc, "not-run"))


class WhatThisRunProducedIsItsOwnShapeTest(unittest.TestCase):

    def run_of(self, name, modules, *args):
        return harness.run(harness.make_repo(name, modules), *args)

    def verdict_cell(self, proc):
        body = harness.result_body(proc)
        rows = [line for line in body.splitlines() if line.startswith("[RUN] ")]
        self.assertEqual(len(rows), 1, "exactly one [RUN] line: %s" % body[:800])
        return header_verdict(body)

    def test_a_product_red_run_keeps_the_product_red_code(self):
        proc = self.run_of("produced-red", {"test_aaa_fail.py": FAILING}, "-j", "1")
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_PRODUCT_RED, blob)
        self.assertEqual(self.verdict_cell(proc), run_all.RUN_VERDICT_PRODUCT_RED, blob)
        self.assertEqual(harness.run_record(proc).get("failed"), 1)
        statuses = [row.get("status") for row in harness.case_records(proc)
                    if row.get("module") == "test_aaa_fail"]
        self.assertIn("fail", statuses, statuses)
        self.assertNotEqual(self.verdict_cell(proc), run_all.RUN_VERDICT_NO_VERDICT)

    def test_a_run_that_only_produced_unknowns_has_its_own_code(self):
        proc = self.run_of("produced-none", {"test_aaa_crash.py": CRASHING_CASE}, "-j", "1")
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_NO_VERDICT, blob)
        self.assertNotEqual(proc.returncode, run_all.RUN_EXIT_PRODUCT_RED, "that is the product-red code")
        self.assertNotEqual(proc.returncode, run_all.RUN_EXIT_REFUSED, "that is the refusal code")
        self.assertEqual(self.verdict_cell(proc), run_all.RUN_VERDICT_NO_VERDICT, blob)
        run = harness.run_record(proc)
        self.assertEqual(run.get("failed"), 0, blob)
        self.assertGreaterEqual(run.get("unknown") or 0, 1, blob)
        statuses = [row.get("status") for row in harness.case_records(proc)]
        self.assertIn("unknown", statuses, blob)
        self.assertEqual(statuses.count("fail"), 0, blob)

    def test_a_red_alongside_an_undetermined_case_is_still_a_product_red(self):
        proc = self.run_of("produced-red-and-unknown", {"test_aaa_fail.py": FAILING,
                                                        "test_bbb_crash.py": CRASHING_CASE}, "-j", "2")
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_PRODUCT_RED, blob)
        self.assertEqual(self.verdict_cell(proc), run_all.RUN_VERDICT_PRODUCT_RED, blob)
        run = harness.run_record(proc)
        self.assertEqual(run.get("unknown"), 2, blob)
        statuses = [row.get("status") for row in harness.case_records(proc)]
        self.assertEqual(statuses.count("unknown"), 2, blob)
        self.assertEqual(statuses.count("fail"), 1, blob)

    def test_the_code_table_is_one_table_with_four_distinct_shapes(self):
        codes = (run_all.RUN_EXIT_OK, run_all.RUN_EXIT_PRODUCT_RED, run_all.RUN_EXIT_REFUSED,
                 run_all.RUN_EXIT_NO_VERDICT)
        self.assertEqual(len(set(codes)), 4, "the four shapes need four codes: %s" % (codes,))
        self.assertEqual(run_all.RUN_EXIT_OK, 0)
        self.assertEqual(run_all.RUN_EXIT_PRODUCT_RED, 1)
        self.assertEqual(run_all.RUN_EXIT_REFUSED, 2)
        self.assertNotIn(run_all.RUN_EXIT_NO_VERDICT, (run_all.RUN_EXIT_OK, run_all.RUN_EXIT_PRODUCT_RED,
                                                      run_all.RUN_EXIT_REFUSED))
        green = {"pass": 1, "fail": 0, "error": 0, "skip": 0, "unknown": 0}
        self.assertEqual(run_all.run_verdict(green), run_all.RUN_VERDICT_GREEN)
        self.assertEqual(run_all.run_verdict(dict(green, fail=1)), run_all.RUN_VERDICT_PRODUCT_RED)
        self.assertEqual(run_all.run_verdict(dict(green, error=1)), run_all.RUN_VERDICT_PRODUCT_RED)
        self.assertEqual(run_all.run_verdict(dict(green, unknown=3)), run_all.RUN_VERDICT_NO_VERDICT)
        self.assertEqual(run_all.run_verdict(dict(green, fail=1, unknown=3)),
                         run_all.RUN_VERDICT_PRODUCT_RED,
                         "a red is a red: it takes the product-red code, the unknowns stay named")

    def test_the_whole_module_block_name_has_one_spelling(self):
        self.assertEqual(run_all.WHOLE_MODULE_BLOCK_NAME, run_all.WHOLE_MODULE_BLOCK)



IDENTITY_KEYS = ("run_id", "checkout", "head", "branch", "dirty", "exe_sha256", "exe_mtime",
                 "cpu_count", "stale_binary")


STALE_ALWAYS_NO = (
    '    cells.append(("stale_binary", "yes" if stale_binary else "no"))',
    '    cells.append(("stale_binary", "no"))   # 反证臂：这一格不再量了')


DIRTY_ALWAYS_NO = (
    '            cells.append((key, "yes" if [line for line in answer.splitlines() if line.strip()] else "no"))',
    '            cells.append((key, "no"))   # 反证臂：这一格不再量了')


class TheHeaderRecordsWhoThisReadingIsTest(unittest.TestCase):

    def _repo(self, name, dirty=False):
        repo = harness.make_repo(name, {"test_aaa_green.py": harness.trivial_module(cases=2)})
        tracked = prepare_a_tree_that_can_be_asked(repo, dirty=dirty)
        return repo, tracked

    def test_every_identity_cell_is_the_thing_it_names(self):
        repo, tracked = self._repo("identity-cells")
        proc = harness.run(repo)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        self.assertEqual(header_cell_problems(body), [], body.split("[RESULT-BEGIN]")[0])
        cells = cells_of(body)
        header_text = body.split("[RESULT-BEGIN]")[0]
        for key in IDENTITY_KEYS:
            self.assertIn(key, cells, "the file header carries no %s cell: %s" % (key, header_text))
        exe = os.path.join(repo, "build", "mmdm.exe")
        path = harness.result_path(proc)
        self.assertEqual(cells["run_id"], os.path.splitext(os.path.basename(path))[0],
                         "the run id has to be the name this reading really landed under")
        self.assertEqual(os.path.normcase(os.path.abspath(cells["checkout"])), os.path.normcase(repo),
                         "the checkout cell has to name the tree this run was made in")
        self.assertEqual(cells["head"], tracked["head"],
                         "the head cell has to be the HEAD of that tree, not of this machine")
        self.assertEqual(cells["branch"], tracked["branch"])
        self.assertEqual(cells["dirty"], "no", "nothing was touched in this fixture tree")
        self.assertEqual(cells["exe_sha256"], hashing.sha256_file(exe),
                         "the digest has to be the bytes of the exe this run measured")
        self.assertEqual(int(cells["exe_mtime"]), int(os.path.getmtime(exe)))
        self.assertEqual(int(cells["cpu_count"]), os.cpu_count())
        self.assertEqual(cells["stale_binary"], "no",
                         "the fixture exe is newer than every source it was built from")

    def test_a_dirty_tree_says_so(self):
        repo, _tracked = self._repo("identity-dirty", dirty=True)
        proc = harness.run(repo)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        dirty = cells_of(harness.result_body(proc)).get("dirty")
        expected = "yes" if run_git(repo, "status", "--porcelain").strip() else "no"
        self.assertEqual(expected, "yes",
                         "the fixture tree has to really be dirty, or this arm means nothing")
        self.assertEqual(dirty, expected,
                         "one modified tracked file has to be recorded as dirty: %s"
                         % harness.result_body(proc).split("[RESULT-BEGIN]")[0])

    def test_a_dirty_flag_that_is_never_measured_is_what_that_check_rejects(self):
        repo, _tracked = self._repo("identity-falsified", dirty=True)
        harness.patch_repo(repo, [(DIRTY_ALWAYS_NO[0], DIRTY_ALWAYS_NO[1])])
        proc = harness.run(repo)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        dirty = cells_of(harness.result_body(proc)).get("dirty")
        self.assertEqual(dirty, "no",
                         "the injected writer has to report the wrong flag, or this arm proves nothing")
        expected = "yes" if run_git(repo, "status", "--porcelain").strip() else "no"
        self.assertNotEqual(dirty, expected,
                            "the doctored writer says dirty=%s while that tree is really %s: the check that"
                            " judges this cell has to catch exactly that" % (dirty, expected))
    def test_a_stale_binary_is_recorded_as_stale(self):
        repo, _tracked = self._repo("identity-stale")
        make_the_exe_older_than_the_sources(repo)
        proc = harness.run(repo, "--allow-stale-binary")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        cells = cells_of(harness.result_body(proc))
        self.assertEqual(cells.get("stale_binary"), "yes",
                         "the exe this run measured is older than the sources it was built from, and the"
                         " header has to say so in the flag cell (the prose cell stays): %s"
                         % harness.result_body(proc).split("[RESULT-BEGIN]")[0])
        self.assertTrue(cells.get("stale"), "and the human sentence stays where it always was")

    def test_a_stale_flag_that_is_never_measured_is_what_that_check_rejects(self):
        repo, _tracked = self._repo("identity-stale-falsified")
        make_the_exe_older_than_the_sources(repo)
        harness.patch_repo(repo, [(STALE_ALWAYS_NO[0], STALE_ALWAYS_NO[1])])
        proc = harness.run(repo, "--allow-stale-binary")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        cells = cells_of(harness.result_body(proc))
        self.assertEqual(cells.get("stale_binary"), "no",
                         "the injected writer has to report the wrong flag, or this arm proves nothing")
        self.assertNotEqual(cells.get("stale_binary"), "yes",
                            "the doctored writer says stale_binary=%s while that exe really is stale: the"
                            " check that judges that cell has to catch exactly that" % (cells.get("stale_binary"),))



MODULE_FAILED_FIXED = (
    '                               passed=scores["pass"], failed=scores["fail"],',
    '                               passed=scores["pass"], failed=0,   # 反证臂：这一格不再从账上算')


class TheModuleRecordAnswersWhichModuleWentRedTest(unittest.TestCase):

    STATUSES = (("passed", "pass"), ("failed", "fail"), ("errored", "error"),
                ("skipped", "skip"), ("unknown", "unknown"))
    MODULES = {"test_aaa_fail.py": FAILING,
               "test_bbb_green.py": harness.trivial_module(cases=2)}

    def counted(self, body, module, status):
        return len([row for row in harness.case_rows(body)
                    if row.get("module") == module and row.get("status") == status])

    def blocks_of(self, records, name):
        return [row for row in records if row["kind"] == "block" and row["module"] == name]

    def test_the_module_record_carries_the_same_account_as_the_case_rows(self):
        repo = harness.make_repo("module-account", self.MODULES)
        proc = harness.run(repo, "-j", "2")
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_PRODUCT_RED, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        records = records_of(proc)
        modules = dict((row["module"], row) for row in records if row["kind"] == "module")
        self.assertEqual(sorted(modules), sorted(name[:-3] for name in self.MODULES))
        for name in sorted(modules):
            record = modules[name]
            for word, status in self.STATUSES:
                self.assertIn(word, record,
                              "the module record of %s carries no %s field: %r" % (name, word, record))
                self.assertEqual(record[word], self.counted(body, name, status),
                                 "the module record of %s says %s=%s while its [CASE] rows count %d"
                                 " status=%s" % (name, word, record[word],
                                                  self.counted(body, name, status), status))
            blocks = self.blocks_of(records, name)
            self.assertTrue(blocks, "no block record for %s" % name)
            self.assertIn("elapsed", record,
                          "the module record of %s carries no elapsed field: %r" % (name, record))
            self.assertEqual(record["elapsed"], round(sum(float(row["elapsed"]) for row in blocks), 3),
                             "the module elapsed has to be the sum of that module own blocks, got %r"
                             % (record.get("elapsed"),))

    def test_a_module_scoreboard_that_is_not_that_account_is_what_the_check_rejects(self):
        repo = harness.make_repo("module-account-falsified", self.MODULES)
        harness.patch_repo(repo, [(MODULE_FAILED_FIXED[0], MODULE_FAILED_FIXED[1])])
        proc = harness.run(repo, "-j", "2")
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_PRODUCT_RED, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        record = [row for row in records_of(proc)
                  if row["kind"] == "module" and row["module"] == "test_aaa_fail"][0]
        self.assertEqual(record["failed"], 0,
                         "the injected writer has to report the wrong number, or this arm proves nothing")
        self.assertNotEqual(record["failed"], self.counted(body, "test_aaa_fail", "fail"),
                            "the doctored writer says failed=%s while the [CASE] rows count %d: the check"
                            " that judges that cell has to catch exactly that"
                            % (record["failed"], self.counted(body, "test_aaa_fail", "fail")))


class TheBlockRecordCarriesItsOwnSceneTest(unittest.TestCase):

    def one_block(self, repo, name):
        proc = harness.run(repo)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        blocks = [row for row in records_of(proc) if row["kind"] == "block"]
        self.assertEqual(len(blocks), 1, "the fixture has exactly one block: %r" % (blocks,))
        return blocks[0]

    def test_every_block_records_the_path_of_its_transcript_and_its_last_words(self):
        block = self.one_block(harness.make_repo("block-scene", {
            "test_aaa_green.py": harness.trivial_module(cases=2)}), "block-scene")
        self.assertTrue(block.get("transcript"),
                        "a block record has to name its own transcript: %r" % (block,))
        self.assertTrue(os.path.isfile(block["transcript"]),
                        "that path has to really be there: %r" % (block,))
        tail = block.get("log_tail")
        self.assertTrue(tail and tail != "-",
                        "the record has to carry the tail of that file: %r" % (block,))
        with open(block["transcript"], encoding="utf-8", errors="replace") as handle:
            whole = " ".join(handle.read().split())
        self.assertIn(" ".join(tail.lstrip(".").split()), whole,
                      "the recorded tail is not that file words: %r" % (tail,))

    def test_a_tail_that_was_never_read_is_what_the_check_rejects(self):
        repo = harness.make_repo("block-scene-falsified", {
            "test_aaa_green.py": harness.trivial_module(cases=2)})
        harness.patch_repo(repo, [(BLOCK_TAIL_FIXED[0], BLOCK_TAIL_FIXED[1])])
        block = self.one_block(repo, "block-scene-falsified")
        self.assertEqual(block["log_tail"], "-",
                         "the injected writer has to leave the cell empty, or this arm proves nothing")
        self.assertFalse(block["log_tail"] and block["log_tail"] != "-",
                         "a block record has to carry the tail of its own transcript: the doctored one"
                         " carries %r" % (block["log_tail"],))

# BLOCK-MODULE: block_partition


def block_partition():
    return (
        block("the-run-label-and-scope",
              "跑标签与射程自报那 7 条：pattern-label / pattern-reported / pattern-empty / plain / "
              "self-test / pattern-scope / fast-scope 各一棵自己的假仓库（每条都自己跑一趟整跑再读头部），"
              "与其余十块不相交。",
              RunLabelAndScopePerModeTest.test_a_pattern_run_says_the_collection_came_from_the_pattern,
              RunLabelAndScopePerModeTest.test_the_reported_pattern_is_the_one_that_was_really_used,
              RunLabelAndScopePerModeTest.test_a_pattern_that_collects_nothing_still_says_which_pattern_it_used,
              RunLabelAndScopePerModeTest.test_a_plain_run_carries_no_tier_requested_line,
              RunLabelAndScopePerModeTest.test_a_self_test_run_reports_no_scope,
              RunLabelAndScopePerModeTest.test_a_pattern_run_reports_no_scope_either,
              RunLabelAndScopePerModeTest.test_a_fast_run_still_reports_its_scope),

        block("what-this-run-produced",
              "「这一次产出了什么」那 5 条：produced-<形状> 各一棵自己的假仓库（产品红 / 只有未判定 / "
              "红与未判定并存 / 那张码表读的是源码 / 整块那个名字只有一种拼法），与其余十块不相交。",
              WhatThisRunProducedIsItsOwnShapeTest.test_a_product_red_run_keeps_the_product_red_code,
              WhatThisRunProducedIsItsOwnShapeTest.test_a_run_that_only_produced_unknowns_has_its_own_code,
              WhatThisRunProducedIsItsOwnShapeTest.test_a_red_alongside_an_undetermined_case_is_still_a_product_red,
              WhatThisRunProducedIsItsOwnShapeTest.test_the_code_table_is_one_table_with_four_distinct_shapes,
              WhatThisRunProducedIsItsOwnShapeTest.test_the_whole_module_block_name_has_one_spelling),

        block("who-this-reading-is",
              "头部那几格身份那 5 条：identity-cells / identity-dirty / dirty-falsified / stale / "
              "stale-falsified 各一棵自己的假仓库（后两条把写入端那一处换成「永远 no」），与其余十块"
              "不相交。",
              TheHeaderRecordsWhoThisReadingIsTest.test_every_identity_cell_is_the_thing_it_names,
              TheHeaderRecordsWhoThisReadingIsTest.test_a_dirty_tree_says_so,
              TheHeaderRecordsWhoThisReadingIsTest.test_a_dirty_flag_that_is_never_measured_is_what_that_check_rejects,
              TheHeaderRecordsWhoThisReadingIsTest.test_a_stale_binary_is_recorded_as_stale,
              TheHeaderRecordsWhoThisReadingIsTest.test_a_stale_flag_that_is_never_measured_is_what_that_check_rejects),

        block("the-module-record",
              "模块那一条记录与逐条用例的账同源（module-account / -falsified 两棵自己的树），与其余"
              "十块不相交。",
              TheModuleRecordAnswersWhichModuleWentRedTest.test_the_module_record_carries_the_same_account_as_the_case_rows,
              TheModuleRecordAnswersWhichModuleWentRedTest.test_a_module_scoreboard_that_is_not_that_account_is_what_the_check_rejects),

        block("the-block-record",
              "块那一条记录带着自己那份转录的路径与最后几行（block-scene / -falsified 两棵自己的树），"
              "与其余十块不相交。",
              TheBlockRecordCarriesItsOwnSceneTest.test_every_block_records_the_path_of_its_transcript_and_its_last_words,
              TheBlockRecordCarriesItsOwnSceneTest.test_a_tail_that_was_never_read_is_what_the_check_rejects),
    )


if __name__ == "__main__":
    unittest.main(verbosity=2)
