#!/usr/bin/env python3
# SELF-TEST-MODULE: tests/run_all.py -- the shape and the identity of the run that leaves the reading
"""这一趟跑**自己的形状与身份**：头部那几格与判决那一格、它自报的标签与射程、"这一次产出了什么"
那张码表、头部记的身份 / 脏 / 陈旧，以及模块那笔账与块那笔账各自的现场。

这一半与 tests/test_run_all_result_file.py 分开只因为一件事：合在一起装不进源文件 1500 行的上限
（那一半判的是**文件里有什么**，这一半判的是**写这份读数的那一趟跑是谁、跑了什么、产出了什么**）。
两半共享同一份夹具：tests/run_all_result_file_support.py（与 readings_report_support.py 同形，不进收集）。

成对的判据：每一条都成对，各自把同一处写入端换成坏的一臂（改的是假仓库里那份 runner 的**副本**，
不是本模块拼的文本）：
  * 头部那几格：该在的在、该量到的量到 ⇔ 把「脏不脏」「陈旧不陈旧」换成永远 no；
  * 这一次产出了什么：绿 / 产品红 / 没有判定 三种结局的码与那一格 ⇔ 码表只有一份、四个形状四张码，
    而拒跑（2）不许与「没有判定」（3）混；
  * 模块那一条记录：五个计数与逐条 [CASE] 行数出来的逐个相同 ⇔ 把 failed 写死；
  * 块那一条记录：它自己那份转录的路径与最后一截 ⇔ 把 log_tail 写死成 "-"。
这一族不读时钟、不设超时、不重试（等的是一个可判事件：子进程结束 / 一次读文件）。
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
if os.path.join(ROOT, "tools") not in sys.path:
    sys.path.insert(0, os.path.join(ROOT, "tools"))

import hashing            # noqa: E402 —— 全仓唯一那份 sha256 实现（写入端用它算 exe 的摘要）
import run_all            # noqa: E402
from run_all import block  # noqa: E402 —— 块声明的唯一入口（声明住在模块源码里）
import run_all_harness as harness  # noqa: E402

from run_all_result_file_support import (  # noqa: E402 —— 夹具只有那一份实现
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


#: 一个带 SELF-TEST-MODULE: 标记的假模块（标记在**注释**里；扫描只认注释 token，正文里再出现不算）。
SELF_TEST_MARKED = ("# SELF-TEST-MODULE: tests/run_all.py -- the fixture" + chr(10)
                    + harness.trivial_module(cases=2))


class RunLabelAndScopePerModeTest(unittest.TestCase):
    '''跑标签按模式分：pattern 覆盖时 tier = pattern 且多一行 tier-requested；不覆盖时那一行不出现。

    射程自报也按模式分：self-test 与 pattern 三处都不报 —— 头部**没有** not-run 那一格（不是空值），
    [RESULT] 从句里整段 not-run 尾句不出现（不能留一个悬空的分号），--list 没有桶行。
    '''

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
        '''报出来的 pattern 是**真的拿去收集**的那一个（归一化之后的），不是用户敲的那个半截串。

        已经带 .py 的输入报出来的字节**逐字不变**（归一化对它恒等）；少写后缀的那个报的是补全之后
        的串 —— 读的人于是看得出这次到底拿什么去收集了。
        '''
        repo = self.plain_repo("pattern-reported")
        given = harness.run(repo, "--pattern", "test_aaa_green.py")
        without = harness.run(repo, "--pattern", "test_aaa_green")
        for label, proc in (("with the .py suffix", given), ("without it", without)):
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            body = harness.result_body(proc)
            self.assertIn("pattern = test_aaa_green.py", body,
                          "%s: the header has to carry the pattern that was really used: %s" % (label, body))
            self.assertIn("collected = 2 cases (tier=pattern; 1 modules)", body)
            self.assertIn("pattern=test_aaa_green.py", proc.stdout,
                          "%s: the [INFO] line has to carry the pattern that was really used" % label)

    def test_a_pattern_that_collects_nothing_still_says_which_pattern_it_used(self):
        '''0 个模块不是绿：文件头与 [INFO] 行都写着真的拿去找的那个 pattern（补过 .py 的那一个）。

        rc 仍是 0：既有判据（tests/test_run_all_stale_guard.py 那条用不存在的 pattern 判陈旧守卫）
        钉着「命中 0 个模块不改变退出码」，所以「看起来像绿」只能靠「打出来的是实际用的那个串」治。
        '''
        repo = self.plain_repo("pattern-nothing")
        proc = harness.run(repo, "--pattern", "test_zzz_nothing")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        self.assertIn("pattern = test_zzz_nothing.py", body)
        self.assertIn("collected = 0 cases (tier=pattern; 0 modules)", body)
        self.assertIn("pattern=test_zzz_nothing.py", proc.stdout)

    def test_a_plain_run_carries_no_tier_requested_line(self):
        # 反证：不给 pattern 时 tier 是档名、tier-requested 那一格**不出现**。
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
        self.assertNotIn("not run", harness.result_line(proc),
                         "the [RESULT] clause must not keep a dangling not-run tail")
        self.assertNotIn("more modules belong to", proc.stdout)

    def test_a_pattern_run_reports_no_scope_either(self):
        proc = harness.run(self.self_test_repo("scope-pattern"), "--pattern", "test_aaa_green.py")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        self.assertNotIn("not-run", header_keys(body))
        self.assertNotIn("not run", harness.result_line(proc))

    def test_a_fast_run_still_reports_its_scope(self):
        # 正控：同一份仓库（自检表非空）改成普通 fast 跑 ⇒ not-run 那一格**在**，且报的是自检桶。
        proc = harness.run(self.self_test_repo("scope-fast"), "--tier", "fast")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        self.assertIn("not-run", header_keys(body))
        self.assertIn("not-run = self-test tier 2 cases (modules: test_aaa_green)"
                      " (run them with: mise run test --tier self-test); foreign build 0 cases", body)
        self.assertIn("not run self-test tier 2 cases", harness.result_line(proc))


class WhatThisRunProducedIsItsOwnShapeTest(unittest.TestCase):
    """**未判定 ≠ 判定为否**（票 load/03）：一次「没人判定过」与一次「判定为否」在**退出码、结果
    文件、stdout** 三处都分得开。

    它把哪两种结局分开：①码 1（有 fail / error）与码 3（没有 fail / error，但有 unknown）；
    ②码 3 与「拒跑」那个码 2（名单坏了 / 陈旧二进制 / 锁被占 / 参数不对）也不许混。
    等的是一个可判事件（子进程结束），这一族不掐时间、不设任何超时、**不重试**。
    """

    def run_of(self, name, modules, *args):
        return harness.run(harness.make_repo(name, modules), *args)

    def verdict_cell(self, proc):
        """这一跑产出了什么 —— 读**头部那一格**（不是 [RUN] 那一行：它的形状没被动过）。"""
        body = harness.result_body(proc)
        rows = [line for line in body.splitlines() if line.startswith("[RUN] ")]
        self.assertEqual(len(rows), 1, "exactly one [RUN] line: %s" % body[:800])
        return header_verdict(body)

    def test_a_product_red_run_keeps_the_product_red_code(self):
        """正控的另一半：真的判出产品红 ⇒ 码 1，文件头里 verdict = product-red，而「没有判定」那句话
        **不出现**（否则「没有人判定过」这句话会被读成一次红）。"""
        proc = self.run_of("produced-red", {"test_aaa_fail.py": FAILING}, "-j", "1")
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_PRODUCT_RED, blob)
        self.assertEqual(self.verdict_cell(proc), run_all.RUN_VERDICT_PRODUCT_RED, blob)
        self.assertIn("failed 1", harness.result_line(proc), harness.result_line(proc))
        self.assertNotIn("produced no verdict", harness.result_line(proc), harness.result_line(proc))
        self.assertNotEqual(self.verdict_cell(proc), run_all.RUN_VERDICT_NO_VERDICT)

    def test_a_run_that_only_produced_unknowns_has_its_own_code(self):
        """一次**一条 fail/error 都没有、只有未判定**的跑：自己的码（不是 1）、自己的说法。"""
        proc = self.run_of("produced-none", {"test_aaa_crash.py": CRASHING_CASE}, "-j", "1")
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_NO_VERDICT, blob)
        self.assertNotEqual(proc.returncode, run_all.RUN_EXIT_PRODUCT_RED, "that is the product-red code")
        self.assertNotEqual(proc.returncode, run_all.RUN_EXIT_REFUSED, "that is the refusal code")
        self.assertEqual(self.verdict_cell(proc), run_all.RUN_VERDICT_NO_VERDICT, blob)
        line = harness.result_line(proc)
        self.assertIn("this run produced no verdict", line, line)
        self.assertIn("a case nobody judged is not a case that was judged no", line, line)
        self.assertIn("failed 0", line, line)
        #   未判定那件事照旧**逐条点名**（码变了不等于理由可以少）。
        self.assertIn("[UNKNOWN] ", proc.stdout, blob)

    def test_a_red_alongside_an_undetermined_case_is_still_a_product_red(self):
        """两种都有时：码说的是**产品被判为否**（1）——未判定那一半在计数与结果行里照旧点名。"""
        proc = self.run_of("produced-red-and-unknown", {"test_aaa_fail.py": FAILING,
                                                        "test_bbb_crash.py": CRASHING_CASE}, "-j", "2")
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_PRODUCT_RED, blob)
        self.assertEqual(self.verdict_cell(proc), run_all.RUN_VERDICT_PRODUCT_RED, blob)
        self.assertNotIn("produced no verdict", harness.result_line(proc), harness.result_line(proc))
        line = harness.result_line(proc)
        self.assertIn("unknown 2", line, line)
        self.assertIn("case(s) were never judged (they are undetermined, not judged no)", line, line)

    def test_the_code_table_is_one_table_with_four_distinct_shapes(self):
        """码表只有一份（run_all_collect 的 RUN_EXIT_*）：四个形状互不相同，而判决那一格由
        run_verdict 一处算出来。拒跑那个码（2）不许与「没产出判定」（3）混。"""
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
        """那份账（run_all_report）不能 import worker 那一侧的常量，所以名字写了两处 —— 判在**一处**。"""
        self.assertEqual(run_all.WHOLE_MODULE_BLOCK_NAME, run_all.WHOLE_MODULE_BLOCK)


# ============================ 写入端那几格：读数自带身份 ============================

#: 头部那几格身份 / 机器事实的键（判据按名字取，不啃散文）。
IDENTITY_KEYS = ("run_id", "checkout", "head", "branch", "dirty", "exe_sha256", "exe_mtime",
                 "cpu_count", "stale_binary")


#: 反证臂：那一格不再量（写死 no）—— 一棵陈旧树上的读数照样被记成不陈旧。
STALE_ALWAYS_NO = (
    '    cells.append(("stale_binary", "yes" if stale_binary else "no"))',
    '    cells.append(("stale_binary", "no"))   # 反证臂：这一格不再量了')


#: 反证臂：写入端算「脏不脏」的那一处换成「永远 no」—— 一个从不测量的格子。
DIRTY_ALWAYS_NO = (
    '            cells.append((key, "yes" if [line for line in answer.splitlines() if line.strip()] else "no"))',
    '            cells.append((key, "no"))   # 反证臂：这一格不再量了')


class TheHeaderRecordsWhoThisReadingIsTest(unittest.TestCase):
    """头部那几格身份：**写的时候记**下来的 —— 读的人不必事后去问那棵树今天是什么样子。

    正控：一棵真的 git 树（干净 / 脏各一条）、一份真的 exe：写出来的每一格与判据自己算的那一个相同。
    反证：把写入端算脏不脏的那一处换成「永远 no」⇒ 同一条判据在脏树那条臂上当场红并点名 `dirty`。
    """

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
        """反证：算「脏不脏」那一处换成「永远 no」⇒ 同一条检查在脏树那条臂上抓到它（红并点名）。"""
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
        """一棵**陈旧**的树（exe 比它自己的源旧，守卫放行）上，布尔那一格必须是 yes。"""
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
        """反证：那一格写死 no ⇒ 同一条检查在陈旧树那条臂上当场红并点名 `stale_binary`。"""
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


# ============================ 模块与块自己那一笔账 / 现场 ============================

#: 反证臂：模块记录那五个计数不再从那一处账算（写死一个数）。
MODULE_FAILED_FIXED = (
    '                               passed=scores["pass"], failed=scores["fail"],',
    '                               passed=scores["pass"], failed=0,   # 反证臂：这一格不再从账上算')


class TheModuleRecordAnswersWhichModuleWentRedTest(unittest.TestCase):
    """模块记录自带五个计数 + 累计块耗时 ⇒ 「哪个模块红了几条」不必先 join 三千多条 case 行。

    正控：记录上那五个数与判据自己从 [CASE] 行数出来的那五个逐个相同（写入端**一处账**渲染两次），
    而 elapsed 是它那几块自己的耗时之和。
    反证：把 failed 那一格写死成 0 ⇒ 同一条检查当场抓到它（红并点名 failed，而 [CASE] 行一个字没动）。
    """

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
        """反证：failed 写死成 0（而 [CASE] 行照旧数得出 1）⇒ 上面那条检查当场红并点名。"""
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
    """块记录自带现场：它自己那份转录落在哪，以及那一小截尾巴（写入端当场读的）。

    正控：那个路径真的指着一个文件，而那一格里的字真的是那个文件末尾的那一截 —— 判据自己去读它
    （不拿记录里另一句自报当证据）。
    反证：把那一格写死成 "-" ⇒ 同一条检查当场抓到它（红并点名 log_tail）。
    """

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
        """反证：那一格写死成 "-"（不再读那块自己的转录）⇒ 上面那条检查当场红并点名 log_tail。"""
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
    """本模块的 21 条用例划成五块（一个类一块）：这一趟跑**自己的形状与身份**。

    这份声明只说**独立性**（哪些用例可以重叠），不说调度 —— 块数固定是五、不跟随 -j。
    它跑在规划阶段，所以**纯且廉价**：没有进程、没有文件，只有方法对象引用（改名 / 删用例会在这里
    当场炸）与每块一条理由。

    五块为什么彼此独立：每一条用例自己造**一棵**假仓库（build/test-tmp/run-all 下按用例名分的
    子目录，见 harness.make_repo），点在它自己那棵树上跑一趟整跑，读那棵树自己写下的两份读数；
    本模块没有 setUpClass / setUpModule，也没有模块级的可变缓存，两个用例之间没有同名的那棵树。
    整跑的锁认的是**那棵假仓库自己**的 build/test-tmp，所以每棵假仓库一把锁、互不相干。
    那几棵要真的 git 树的（identity-*）也各在自己那棵假仓库里 init，谁也不碰谁。
    """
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
