#!/usr/bin/env python3
# SELF-TEST-MODULE: tests/run_all.py -- the result file shape
"""结果文件的形状：**一条用例一行 + 稳定前缀 + 耗时**，外加一份机器可读的（同源）。

这一族钉的是**用户看得见的契约**（文件里那几段、那几行长什么样），所以「钉旧形状」的那几条在
票 18 里被改成钉新形状，而不是另起一套 —— 两套形状必然漂。

正控：一次正常的跑（绿 / 跳 / 红各一条）产出下面这些形状。
反证：
  * 把某条用例的耗时字段抽掉 ⇒ 读那个字段的判定必须**红**并点名是哪个模块哪条用例；
  * 某个模块的窗口冷启次数被抬过预算 ⇒ 整跑红、那个模块的结论作废、结果文件点名它
    （那一族在 test_run_all_cold_start_budget.py 里）。

**[CASE] 行的账与 [RUN] 的五个计数是同一份账**（TheCaseAccountIsTheRunCountsTest）：按 [CASE] 行
grep 判决不会漏、也不会多。子测试的判决属于**外层用例**（它自己那一行），块/模块的结论作废时块内
用例逐条记 not-run / unknown，异配置产物那一块的行记 not-run —— 一条用例的判决**只**由这两件事决定。

**死得看得见**（票 load/02，ADeadBlockLeavesAReadableSceneTest）：一个块非零退出 / 被杀 / 连用例清单
都没交回来时，结果文件里留下能查的现场 —— 退出码、**捕获到的输出**、死在**哪一例**、以及那一块的
**转录**（落点是唯一那个 scratch 根，整跑不删它）。现场不是问出来的：块自己**边跑边写**（[BLOCK-DEATH]
紧跟在它自己的 [BLOCK] 行后面，人读与机读孪生两份里是同一批字段），所以被硬杀的那一块也点得出死在
哪一例。反证按**构造的死法**做（自杀 / 硬杀 / 普通退出 / 未捕获异常 / 丢了清单各一种），不靠造负载。

**现场那条写盘的路**（这条线的回归修复）：现场**就地**写（截断 + 一次写 + flush），不 tmp + os.replace ——
MoveFileEx(REPLACE_EXISTING) 要目标名字的 delete 权限，而 build/test-tmp/run-all/ 这种**长期**目录里
indexer / AV 随手一按就给它 PermissionError: [WinError 5]；现场每跑一条用例重写一次（一趟几千次），
撞上一次就把整块带走（那次自检档与快档的回归就是这个）。写盘失败**不杀块**（那件事不许变成判决），
但要被点名（[BLOCK-SCENE] / scene_problems）；而「块交回它那份账」的唯一通道就是这份现场，所以父进程
还**只认带着这一趟身份的那一份**（run_token）—— 否则上一趟留在同一个名字上的现场会被当成这一趟的账，
那是一条**假绿**。两条各有自己的反证，就在下面那两条判据里（把旧写法 / 那把守卫注入回去 ⇒ 红）。
"""
import json
import os
import re
import shutil
import stat
import subprocess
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
import tmp_root           # noqa: E402 —— 那个 scratch 根的唯一实现（票 load/02 的落点判据读它）

PYTHON = sys.executable

SKIPPING = r'''import unittest


class SkipProbeTest(unittest.TestCase):
    def test_needs_a_missing_thing(self):
        raise unittest.SkipTest("build/portable-build/mmdm.exe is missing (it is not there)\n"
                                "  candidates searched: build/portable-build (missing)\n"
                                "  fetch back with: mise run portable-build")

    def test_still_runs(self):
        self.assertTrue(True)
'''

FAILING = '''import unittest


class FailingProbeTest(unittest.TestCase):
    def test_case_0(self):
        self.fail("deliberately red: this case is supposed to fail")

    def test_case_1(self):
        self.assertTrue(True)
'''

#: 文件头**必须**有的那几格。`verdict` 是票 load/03 加的那一格：这一次整跑**产出了什么**
#: （green / product-red / no-verdict / nothing-ran）—— 它住在头部而不是 [RUN] 那一行，因为那一行的
#: 七个格子是两个独立读者（tests/run_all_harness.py 与 tools/test_readings.py）锚定的字段表。
#   身份与机器事实那几格（写入端在**写的时候**就知道它们）：一份读数于是自带身份 —— 树过几天可能
#   就不在了、exe 可能被重新建过，那时再去问那棵树，问到的是今天的它。
#   还有几格（head / branch / dirty / exe_sha256）**只在量得到时才在**：git 认的那棵树必须就是这一棵
#   （假仓库常常落在另一棵真 checkout 里），而那颗 sha256 只有一处实现（tests/ 这一族要被整族复制进
#   假仓库，那种树里没有 tools/）。它们的判据自己把前提开出来（见 TheHeaderRecords... 那一族）。
HEADER_KEYS = ("tier", "jobs", "pattern", "exe", "exe-mtime", "stale", "utc", "verdict",
               "run_id", "checkout", "exe_mtime", "cpu_count", "stale_binary")

#: 文件头**不许**有的那一格（票 load/04）：跑一趟档位不必先回答「这台机器当时忙不忙」。
#: 负载声明整个退场 —— 结果文件头不再要求人声明任何东西（那件事属于测量，不属于判定）。
HEADER_KEYS_NOBODY_HANDS_IN = ("load",)

#: 一条 [CASE] 行的形状：稳定前缀 + 模块 + 用例名 + 判决 + 耗时（+ 可选的第一条理由）。
CASE_ROW = re.compile(r"^\[CASE\] module=(?P<module>\S+) case=(?P<case>\S+) status=(?P<status>\S+) "
                      r"elapsed=(?P<elapsed>\S*)(?: reason=(?P<reason>.*))?$")
#: 一条 [MODULE] 行的形状：模块 + 条数 + **块数** + 窗口冷启次数与预算。
#: 它**没有** elapsed：块并发之后「模块耗时」不再是一个时长（max？span？求和？都没有意义），
#: 耗时归到每块那一行。
MODULE_ROW = re.compile(r"^\[MODULE\] module=(?P<module>\S+) cases=(?P<cases>\d+) "
                        r"blocks=(?P<blocks>\d+) window_cold_starts=(?P<cold>\d+) "
                        r"window_cold_start_budget=(?P<budget>\S+)$")
#: 一条 [BLOCK] 行的形状：模块 / 块名 / pid / rc / 耗时 / 用例数。**取代**今天的 [WORKER] 行。
BLOCK_ROW = re.compile(r"^\[BLOCK\] module=(?P<module>\S+) block=(?P<block>\S+) pid=(?P<pid>\S+) "
                       r"rc=(?P<rc>\S+) elapsed=(?P<elapsed>\S+) cases=(?P<cases>\d+)$")
#: 一条 [BLOCK-DEATH] 行的形状（票 load/02）：块非零退出 / 被杀 / 丢了清单时，紧跟它自己的
#: [BLOCK] 行多出来的一行。output= 那一格是**单行化**的尾部 —— 所以这里的 output= 是 greedy 的，
#: 按**最后**一个 " transcript=" 切：捕获到的输出里正好写了那一串时这一行也不会被切错。
DEATH_ROW = re.compile(r"^\[BLOCK-DEATH\] module=(?P<module>\S+) block=(?P<block>\S+) rc=(?P<rc>\S+) "
                       r"died_on=(?P<died_on>\S+) output=(?P<output>.*) transcript=(?P<transcript>.*)$")
#: 一条 [RUN] 行：**形状没变**（票 load/03 没往这一行加格子 —— 它的七个格子是两个独立读者按行首
#: 行尾锚定的字段表：tests/run_all_harness.py 数五个计数，tools/test_readings.py 另有一份）。
#: 「这一次产出了什么」住在**头部**那一格 verdict = （见 HEADER_VERDICT 与 header_verdict）。
RUN_ROW = re.compile(r"^\[RUN\] tier=(?P<tier>\S+) jobs=(?P<jobs>\S+) elapsed=(?P<elapsed>\S+) "
                     r"cases=(?P<cases>\d+) pass=(?P<pass>\d+) fail=(?P<fail>\d+) "
                     r"error=(?P<error>\d+) skip=(?P<skip>\d+) unknown=(?P<unknown>\d+)$")
STAGE_ROW = re.compile(r"^\[STAGE\] name=(?P<name>\S+) ran=(?P<ran>[01]) rc=(?P<rc>\S+) "
                       r"elapsed=(?P<elapsed>\S+) command=(?P<command>.*?) why=(?P<why>.*)$")


def case_rows(body):
    """结果文件里那几行 [CASE]（形状不对的那一行照样给出来，让判据能点名它长什么样）。"""
    rows = []
    for line in body.splitlines():
        if not line.startswith("[CASE] "):
            continue
        match = CASE_ROW.match(line)
        rows.append(match.groupdict() if match else {"raw": line})
    return rows


def module_rows(body):
    rows = []
    for line in body.splitlines():
        if not line.startswith("[MODULE] "):
            continue
        match = MODULE_ROW.match(line)
        rows.append(match.groupdict() if match else {"raw": line})
    return rows


def block_rows(body):
    """结果文件里那几行 [BLOCK]（形状不对的那一行照样给出来，让判据能点名它长什么样）。"""
    rows = []
    for line in body.splitlines():
        if not line.startswith("[BLOCK] "):
            continue
        match = BLOCK_ROW.match(line)
        rows.append(match.groupdict() if match else {"raw": line})
    return rows


def scratch_root_for(repo):
    """一棵假仓库的 scratch 根：那个根的名字取自**唯一那处实现**（tests/tmp_root.py）。

    「测试临时文件的根叫什么、在哪儿」只有一个实现，判据②不许把它再拼一遍（自己拼一份就是第二处
    实现 —— 自检档那条纪律判的正是这件事）。假仓库里那份 runner 是逐字复制过去的，所以按名字把它
    搬到那棵树上就是对的。
    """
    return os.path.join(repo, "build", os.path.basename(tmp_root.TEST_TMP))


def scene_landing_for(repo, module, index=1):
    """某一棵假仓库里这个模块那一块的**落点**：(目录, 现场 JSON, 转录文本)。

    判据要**先**在那个落点上放一个持有者 / 占位物再跑那一趟，所以它得自己算得出那个路径；
    路径的名字从 run_all 那唯一一处实现里取（basename），不在判据里再拼一遍（自检档那条纪律）。
    """
    scene, transcript = run_all.block_scene_paths(index, module, run_all.WHOLE_MODULE_BLOCK)
    directory = os.path.join(scratch_root_for(repo), os.path.basename(run_all.scene_dir()))
    os.makedirs(directory, exist_ok=True)
    return (directory,
            os.path.join(directory, os.path.basename(scene)),
            os.path.join(directory, os.path.basename(transcript)))


#: 反证臂：把「只认这一趟写的现场」那一步拿掉（注入）—— 于是上一趟留下那份账会被照单收下。
NO_RUN_TOKEN_CHECK = (
    '    if report and report.get("run_token") != run_token:',
    '    if False:      # 反证臂：不认这一趟的身份')


#: 反证臂：把**旧的**写法（tmp + os.replace）注入回假仓库里那份 runner —— 它正是那次自检档回归。
RENAME_THE_SCENE_AGAIN = (
    '    with open(path, "w", encoding="utf-8", newline="\\n") as handle:\n'
    '        handle.write(json.dumps(payload, ensure_ascii=False))\n'
    '        handle.flush()',
    '    tmp = path + ".tmp"\n'
    '    with open(tmp, "w", encoding="utf-8", newline="\\n") as handle:\n'
    '        json.dump(payload, handle, ensure_ascii=False)\n'
    '    os.replace(tmp, path)')


def death_rows(body):
    """结果文件里那几行 [BLOCK-DEATH]（形状不对的那一行照样给出来，让判据能点名它长什么样）。"""
    rows = []
    for line in body.splitlines():
        if not line.startswith("[BLOCK-DEATH] "):
            continue
        match = DEATH_ROW.match(line)
        rows.append(match.groupdict() if match else {"raw": line})
    return rows


def death_row_of(body, module):
    """某个模块那一行 [BLOCK-DEATH]（一个模块一块的夹具里就是恰好一行）。"""
    return [row for row in death_rows(body) if row.get("module") == module]


def case_row_problems(rows, expected_total):
    """「一条用例一行、带稳定前缀、带耗时」那条判定。**反证就是从这里抽掉一个字段。**

    它同时覆盖三件事，缺一条都红：行数 == 收集到的条数（一条用例恰好一行，不多不少）、
    每行能被那个正则整个解析（稳定前缀）、耗时那一格在。`elapsed=unknown` 也算「在」——
    worker 崩了就是没有真耗时，编一个数才是错的（那正是今天缺的东西）。
    """
    problems = []
    if len(rows) != expected_total:
        problems.append("the file holds %d [CASE] lines while %d cases were collected (a case needs exactly one line)"
                        % (len(rows), expected_total))
    for row in rows:
        if "raw" in row:
            problems.append("this line is not shaped like [CASE] module=... case=... status=... elapsed=...: %s" % row["raw"])
            continue
        if not row.get("elapsed"):
            problems.append("%s / %s: the elapsed field is empty" % (row["module"], row["case"]))
    return problems


def records_of(proc):
    path = run_all.jsonl_path(harness.result_path(proc))
    with open(path, "r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle.read().splitlines()]


def consumer_modules():
    return {name + ".py": 'import unittest\n\n\nclass P(unittest.TestCase):\n'
                           '    def test_p(self):\n        self.assertTrue(True)\n'
            for name in run_all.PACKAGE_STAGE_CONSUMERS}


class ResultFileContractTest(unittest.TestCase):
    def test_stdout_is_three_summary_lines_and_the_file_carries_the_rest(self):
        repo = harness.make_repo("contract", {
            "test_aaa_green.py": harness.trivial_module(cases=2),
            "test_bbb_skip.py": SKIPPING,
            "test_ccc_fail.py": FAILING,
        })
        proc = harness.run(repo, "-j", "2")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        self.assertTrue(body, "there is no result file: %r" % (proc.stdout,))

        lines = harness.stdout_lines(proc)
        summary = [line for line in lines if line.startswith(("[INFO] ", "[RESULT] ", "[FILE] "))]
        self.assertEqual(len(summary), 4, "stdout may only hold the summary lines (one per file): %s" % lines)
        for line in lines:
            if line in summary:
                continue
            self.assertTrue(line.startswith(("[FAIL] ", "[ERROR] ", "[UNKNOWN] ")),
                            "apart from the summary only naming lines are allowed: %r" % line)

        self.assertEqual(header_cell_problems(body), [], "the file header is not the one this"
                         " criterion says a run leaves behind (a missing cell, or a cell that asks a"
                         " human to declare something): %s" % body.split("[RESULT-BEGIN]")[0])

        counts = harness.result_line(proc)
        self.assertIn("passed 4", counts)
        self.assertIn("failed 1", counts)
        self.assertIn("skipped 1", counts)
        self.assertIn("per-item reasons are in the result file", counts)

        self.assertEqual(harness.section_names(body),
                         ["test_aaa_green", "test_bbb_skip", "test_ccc_fail"],
                         "the file body has to be sorted by module name")
        self.assertIn("[SKIP-CENSUS] skipped 1", harness.module_text(body, "test_bbb_skip"))
        self.assertIn('fetch back with: mise run portable-build', body,
                      "the skip reason (with the fetch-back command) has to stay in the file")
        self.assertIn("test_needs_a_missing_thing", body)
        self.assertIn("Traceback (most recent call last)", body,
                      "the full tracebacks of failures and errors have to be in the file")
        self.assertIn("deliberately red: this case is supposed to fail", body)

    def test_a_hand_written_load_cell_in_the_header_is_red_and_named(self):
        """反证（票 load/04）：把「load= 由人写一句」那一格注入回文件头 ⇒ 判据必须红并点名它。

        负载声明退场之后，结果文件头里**不许**再有那样一格 —— 这一条就是那句话的会红路径：
        注入回去的那一格还是 runner 自己渲染的（改的是它自己那一行），不是本模块拼的文本。
        """
        repo = harness.make_repo("header-load", {"test_aaa_green.py": harness.trivial_module()},
                                 edits=[('        ("stale", stale_reason),\n'
                                         '        ("utc", utc_stamp()),',
                                         '        ("stale", stale_reason),\n'
                                         '        ("utc", utc_stamp()), ("load", "one bench run alone"),')])
        proc = harness.run(repo)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        self.assertIn("load = one bench run alone", body,
                      "the injected cell is not in the file header, so this falsification proves"
                      " nothing: %s" % body.split("[RESULT-BEGIN]")[0])
        problems = header_cell_problems(body)
        self.assertTrue(any("load" in problem for problem in problems),
                        "a header carrying a hand-written load cell has to be judged red and named:"
                        " %s" % problems)

    def test_the_failing_case_is_named_on_stdout_with_its_first_reason_line(self):
        repo = harness.make_repo("named-failure", {"test_aaa_fail.py": FAILING})
        proc = harness.run(repo)
        fail_lines = [line for line in harness.stdout_lines(proc) if line.startswith("[FAIL] ")]
        self.assertEqual(len(fail_lines), 1, fail_lines)
        self.assertIn("test_case_0", fail_lines[0])
        self.assertIn("deliberately red: this case is supposed to fail", fail_lines[0])

    def test_sections_stay_sorted_when_modules_finish_out_of_order(self):
        repo = harness.make_repo("sorted", {
            "test_aaa_slow.py": harness.trivial_module(cases=1, sleep=1.2),
            "test_mmm_mid.py": harness.trivial_module(cases=1, sleep=0.3),
            "test_zzz_fast.py": harness.trivial_module(cases=1),
        })
        proc = harness.run(repo, "-j", "3")
        names = harness.section_names(harness.result_body(proc))
        self.assertEqual(names, sorted(names), "the order in which parallel workers finished must not leak into the file body")

    def test_the_result_file_is_utc_named_under_build_test_results(self):
        repo = harness.make_repo("utc-name", {"test_aaa.py": harness.trivial_module()})
        proc = harness.run(repo)
        path = harness.result_path(proc)
        self.assertTrue(os.path.isfile(path), path)
        self.assertRegex(path.replace("\\", "/"),
                         r"/build/test-results/\d{8}T\d{6}Z-fast-j\d+\.txt$")
        stamp = path.replace("\\", "/").split("/")[-1]
        self.assertRegex(stamp, r"^\d{8}T\d{6}Z-")
        day = "%s-%s-%s" % (stamp[:4], stamp[4:6], stamp[6:8])
        self.assertIn("utc = %s" % day, harness.result_body(proc))

    def test_verbose_keeps_the_transcript_on_stdout(self):
        repo = harness.make_repo("verbose", {"test_aaa.py": harness.trivial_module()})
        proc = harness.run(repo, "--verbose")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("test_case_0 (test_aaa.ProbeTest.test_case_0) ... ok", proc.stdout)
        self.assertIn("[FILE] ", proc.stdout)

    def test_a_module_that_leaves_the_environment_changed_is_a_named_failure(self):
        module = '''import os
import unittest


class LeakyTest(unittest.TestCase):
    def test_leaks(self):
        os.environ["MMDM_HARNESS_LEAK"] = "1"
        self.assertTrue(True)
'''
        repo = harness.make_repo("env-leak", {"test_aaa_leak.py": module})
        proc = harness.run(repo)
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("MMDM_HARNESS_LEAK", harness.result_body(proc))


class OneLinePerCaseWithAnElapsedTest(unittest.TestCase):
    """第 2 项的正控 + 反证：一条用例一行、带稳定前缀、**带耗时**。"""

    def green_repo(self):
        return harness.make_repo("case-rows", {
            "test_aaa_green.py": harness.trivial_module(cases=3),
            "test_bbb_fail.py": FAILING,
        })

    def test_every_case_is_one_line_with_a_stable_prefix_and_its_own_elapsed(self):
        proc = harness.run(self.green_repo(), "-j", "2")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        rows = case_rows(harness.result_body(proc))
        self.assertEqual(case_row_problems(rows, 5), [], "see above")
        #   三个问题里最容易答的那个：这次哪条用例最慢 —— 按那一行里的耗时就能排出来。
        self.assertTrue(all(row["elapsed"].endswith("s") for row in rows), rows)
        self.assertTrue(all(float(row["elapsed"][:-1]) >= 0.0 for row in rows), rows)
        self.assertEqual(sorted({row["status"] for row in rows}), ["fail", "pass"])

    def test_a_failure_and_its_first_reason_are_greppable_on_that_one_line(self):
        proc = harness.run(self.green_repo(), "-j", "1")
        failed = [row for row in case_rows(harness.result_body(proc)) if row["status"] == "fail"]
        self.assertEqual(len(failed), 1, failed)
        self.assertEqual(failed[0]["module"], "test_bbb_fail")
        self.assertIn("test_case_0", failed[0]["case"])
        self.assertIn("deliberately red: this case is supposed to fail", failed[0]["reason"],
                      "the first reason of a failure has to land on that **line** (not only inside the traceback)")

    def test_dropping_one_case_elapsed_makes_the_shape_judgement_red_and_names_it(self):
        """反证：把某条用例的耗时字段抽掉 ⇒ 那条判定必须红，并点名是哪个模块哪条用例。"""
        proc = harness.run(self.green_repo(), "-j", "1")
        rows = case_rows(harness.result_body(proc))
        self.assertEqual(case_row_problems(rows, 5), [], "positive control: it was green before the change")
        victim = next(row for row in rows if row["status"] == "pass")
        #   抽掉那一格的**值**（`elapsed=` 后面空了）—— 与「字段被摘掉」同一种坏法。
        broken = [dict(row, elapsed="") if row is victim else row for row in rows]
        problems = case_row_problems(broken, 5)
        self.assertTrue(problems, "after removing one case\'s elapsed this criterion is still green => it spins on nothing")
        self.assertIn(victim["module"], " ".join(problems))
        self.assertIn(victim["case"], " ".join(problems))
        #   整行被摘掉也是同一种坏法（一条用例不再有一行）：行数对不上，同样红。
        self.assertTrue(case_row_problems([row for row in rows if row is not victim], 5),
                        "one [CASE] line short must go red too")


#: 一个用例里带子测试的假模块：子测试的失败 / 出错 / 跳过都是**外层用例**的判决，各一条 [CASE] 行。
SUBTEST_VERDICTS = '''import unittest


class SubTestProbeTest(unittest.TestCase):
    def test_case_fails_inside_a_subtest(self):
        with self.subTest(i=2):
            self.assertEqual(2, 1)

    def test_case_errors_inside_a_subtest(self):
        with self.subTest(i=3):
            raise RuntimeError("the subtest blew up")

    def test_case_skips_inside_a_subtest(self):
        with self.subTest(i=4):
            raise unittest.SkipTest("not here")

    def test_case_is_plainly_green(self):
        self.assertTrue(True)
'''

#: 一条用例里**两个**子测试失败（i=1 那条是真的过的）：它仍然只是**一条**失败的用例
#: （一行、一个计数），而两条失败各自那句理由照旧在转录里（证据不许因为并账就少一条）。
SUBTEST_FAILS_THREE_TIMES = '''import unittest


class ManySubTestsTest(unittest.TestCase):
    def test_case_0(self):
        for i in (1, 2, 3):
            with self.subTest(i=i):
                self.assertEqual(i, 1)

    def test_case_1(self):
        self.assertTrue(True)
'''

#: 一层的**前提**不在：unittest 把 setUpClass / setUpModule 的结论也当一条判决交回来，
#: 名字是 `setUpClass (mod.Class)` 这种 holder —— 它管的是那一层的**所有**用例（那一层整个没跑）。
CLASS_LEVEL_SKIP = '''import unittest


class SkippedTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raise unittest.SkipTest("build/portable-build is missing; paths searched: nowhere;"
                                " fetch back with: mise run portable-build")

    def test_case_0(self):
        self.assertTrue(True)

    def test_case_1(self):
        self.assertTrue(True)


class RunsTest(unittest.TestCase):
    def test_case_2(self):
        self.assertTrue(True)
'''

#: 模块级的前提（setUpModule）：unittest 的 holder 管的是这个模块的**所有**用例。
MODULE_LEVEL_SKIP = '''import unittest


def setUpModule():
    raise unittest.SkipTest("the module's premise is missing; paths searched: nowhere")


class ATest(unittest.TestCase):
    def test_case_0(self):
        self.assertTrue(True)


class BTest(unittest.TestCase):
    def test_case_1(self):
        self.assertTrue(True)
'''

CLASS_LEVEL_ERROR = '''import unittest


class ExplodingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raise RuntimeError("the fixture blew up before any case ran")

    def test_case_0(self):
        self.assertTrue(True)

    def test_case_1(self):
        self.assertTrue(True)
'''

#: 块里的用例在运行时把 worker 干掉：这一块的用例**一条都没被判**。
#: 它们自己的那一行不许说「通过」（那是漏读的另一种形态），理由也要在行上。
CRASHING_CASE = '''import os
import unittest


class CrashProbeTest(unittest.TestCase):
    def test_case_0(self):
        self.assertTrue(True)

    def test_case_1(self):
        os._exit(3)
'''


class TheCaseAccountIsTheRunCountsTest(unittest.TestCase):
    """**按 [CASE] 行 grep 判决不会漏**：[CASE] 的账与 [RUN] 的五个计数是同一份账。

    这一族钉的是那条 bug：一个用例里的子测试失败时，worker 记下的名字是子测试的名字
    （外层用例名 + 「 (i=2)」），而那个名字不在收集名单里 —— 按名字查判决的那一层于是把它当成
    「没有判决的用例 = 通过」，[RUN] 说 fail=1 而 2365 条 [CASE] 行里 0 条 status=fail。
    同样的形态还有：一条用例里多个子测试失败（计数按子测试数、行只有一条）、一层的 setUpClass /
    setUpModule 的结论（holder 的名字不是用例名，它管的是那一层的**所有**用例）、块/模块的结论作废
    （unknown 涨、行却说通过）、worker 崩了（行却说通过）、以及一条**落不到任何用例上**的判决。
    """

    def assert_account_closes(self, proc):
        """[RUN] 数出来的每一个判决都要有它自己的一行，一行也不许多、取值也不能是别的词。"""
        account = harness.account(harness.result_body(proc))
        self.assertEqual(account["problems"], [],
                         "the [CASE] rows and the [RUN] counts are not one account: %s"
                         % account["problems"])
        return account

    def rows_of(self, proc):
        return {row["case"]: row for row in harness.case_rows(harness.result_body(proc))}

    def test_a_normal_run_has_exactly_one_line_per_verdict(self):
        repo = harness.make_repo("account-plain", {
            "test_aaa_green.py": harness.trivial_module(cases=2),
            "test_bbb_skip.py": SKIPPING,
            "test_ccc_fail.py": FAILING,
        })
        proc = harness.run(repo, "-j", "1")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        account = self.assert_account_closes(proc)
        self.assertEqual(account["counts"]["cases"], "6", account["counts"])
        self.assertEqual(sorted(account["rows"][0]), ["case", "elapsed", "module", "reason", "status"])

    def test_a_subtest_failure_lands_on_its_own_cases_line(self):
        repo = harness.make_repo("account-subtests", {"test_aaa_subtests.py": SUBTEST_VERDICTS})
        proc = harness.run(repo, "-j", "1")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        rows = self.rows_of(proc)
        failing = "test_aaa_subtests.SubTestProbeTest.test_case_fails_inside_a_subtest"
        self.assertEqual(rows[failing]["status"], "fail",
                         "a verdict born inside a subTest belongs to the case that ran it: %s" % rows)
        self.assertIn("(i=2)", rows[failing]["reason"],
                      "the line has to say **which** subTest: %s" % rows[failing])
        self.assertIn("2 != 1", rows[failing]["reason"], rows[failing])
        #   出错与跳过同样落在外层用例上（同一条缝上的另外两半）。
        self.assertEqual(rows["test_aaa_subtests.SubTestProbeTest.test_case_errors_inside_a_subtest"]["status"],
                         "error", rows)
        self.assertEqual(rows["test_aaa_subtests.SubTestProbeTest.test_case_skips_inside_a_subtest"]["status"],
                         "skip", rows)
        self.assertEqual(rows["test_aaa_subtests.SubTestProbeTest.test_case_is_plainly_green"]["status"],
                         "pass", rows)
        #   子测试的那句理由照旧逐条在转录里点名（账并回了外层用例，证据一条不少）。
        body = harness.result_body(proc)
        for needle in ("[FAIL] test_aaa_subtests.SubTestProbeTest.test_case_fails_inside_a_subtest (i=2):",
                       "[ERROR] test_aaa_subtests.SubTestProbeTest.test_case_errors_inside_a_subtest (i=3):",
                       "[SKIP-CENSUS]   test_aaa_subtests.SubTestProbeTest.test_case_skips_inside_a_subtest (i=4) ::"):
            self.assertIn(needle, body, "the subTest itself still has to be named in full: %s" % body)
        self.assert_account_closes(proc)

    def test_two_failing_subtests_are_one_failing_case(self):
        repo = harness.make_repo("account-many-subtests",
                                 {"test_aaa_subtests.py": SUBTEST_FAILS_THREE_TIMES})
        proc = harness.run(repo, "-j", "1")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        account = self.assert_account_closes(proc)
        self.assertEqual(account["counts"]["fail"], "1",
                         "one case is one verdict, however many of its subTests failed: %s"
                         % account["counts"])
        self.assertEqual(account["counts"]["pass"], "1", account["counts"])
        body = harness.result_body(proc)
        self.assertEqual(body.count("[FAIL] test_aaa_subtests.ManySubTestsTest.test_case_0 (i="), 2,
                         "every failing subTest still gets its own naming line: %s" % body)

    def test_a_case_nobody_judged_does_not_pose_as_a_pass(self):
        repo = harness.make_repo("account-crash", {"test_aaa_crash.py": CRASHING_CASE})
        proc = harness.run(repo, "-j", "1")
        #   票 load/03：这一跑**没有判定过**那两条用例，也没有一条 fail/error ⇒ 「没产出判定」自己的码。
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_NO_VERDICT, proc.stdout + proc.stderr)
        rows = self.rows_of(proc)
        self.assertEqual([row["status"] for row in rows.values()], ["unknown", "unknown"], rows)
        self.assertIn("worker 1 died with rc=3", rows["test_aaa_crash.CrashProbeTest.test_case_0"]["reason"],
                      "the line has to say why it was not judged: %s" % rows)
        self.assert_account_closes(proc)

    def test_a_class_level_skip_lands_on_every_case_of_that_class(self):
        repo = harness.make_repo("account-class-skip", {"test_aaa_holder.py": CLASS_LEVEL_SKIP})
        proc = harness.run(repo, "-j", "1")
        self.assertEqual(proc.returncode, 0,
                         "a missing premise is a skip, not a failure: %s" % (proc.stdout + proc.stderr))
        rows = self.rows_of(proc)
        self.assertEqual([rows[name]["status"] for name in sorted(rows)],
                         ["pass", "skip", "skip"],
                         "the skipped class's cases have to say so one by one: %s" % rows)
        for name in ("test_aaa_holder.SkippedTest.test_case_0",
                     "test_aaa_holder.SkippedTest.test_case_1"):
            self.assertIn("paths searched", rows[name]["reason"],
                          "the skip reason (with the paths searched) has to land on the line: %s" % rows[name])
        self.assertIn("[SKIP-CENSUS] skipped 2", harness.result_body(proc),
                      "the census has to list the two skipped cases")
        self.assert_account_closes(proc)

    def test_a_module_level_skip_lands_on_every_case_of_that_module(self):
        repo = harness.make_repo("account-module-skip", {"test_aaa_module.py": MODULE_LEVEL_SKIP})
        proc = harness.run(repo, "-j", "1")
        self.assertEqual(proc.returncode, 0,
                         "a missing premise is a skip, not a failure: %s" % (proc.stdout + proc.stderr))
        rows = self.rows_of(proc)
        self.assertEqual(sorted(rows), ["test_aaa_module.ATest.test_case_0",
                                        "test_aaa_module.BTest.test_case_1"], rows)
        self.assertEqual({row["status"] for row in rows.values()}, {"skip"}, rows)
        self.assert_account_closes(proc)

    def test_a_class_level_error_lands_on_every_case_of_that_class(self):
        repo = harness.make_repo("account-class-error", {"test_aaa_holder.py": CLASS_LEVEL_ERROR})
        proc = harness.run(repo, "-j", "1")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        rows = self.rows_of(proc)
        self.assertEqual([rows[name]["status"] for name in sorted(rows)], ["error", "error"], rows)
        self.assertIn("the fixture blew up", rows["test_aaa_holder.ExplodingTest.test_case_0"]["reason"], rows)
        self.assert_account_closes(proc)

    def test_a_verdict_that_belongs_to_no_case_is_named_and_voids_that_block(self):
        """一条用例一行的账只有在「每条记下的判决都属于某条用例」时才闭合。

        这一条是那条 bug 的**通用形态**（子测试的名字、虚构用例的名字都曾落在这里）：判决既不许被
        悄悄丢掉，也不许凭空多出一行。它让**那一块**的结论作废，并逐条点名 —— 名字与理由都在。
        """
        repo = harness.make_repo("account-unattributed", {"test_aaa_subtests.py": SUBTEST_VERDICTS},
                                 edits=[('        return [verdict_record(subtest[0], subtest[1], reason)]',
                                         '        return [verdict_record("test_aaa_subtests.SubTestProbeTest.test_nobody",'
                                         ' subtest[1], reason)]')])
        proc = harness.run(repo, "-j", "1")
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_NO_VERDICT, blob)
        self.assertIn("test_aaa_subtests.SubTestProbeTest.test_nobody", blob,
                      "the verdict that landed on no case has to be named: %s" % blob)
        self.assertIn("2 != 1", blob, "its own reason has to be named too: %s" % blob)
        rows = self.rows_of(proc)
        self.assertEqual({row["status"] for row in rows.values()}, {"unknown"},
                         "the block whose account cannot be closed is void, case by case: %s" % rows)
        self.assert_account_closes(proc)


class TimingsAreAllInTheFileTest(unittest.TestCase):
    """整跑 / 逐**块** / 前置阶段三档耗时都在文件里。

    模块行**不带**耗时 —— 这是本票一处**有意的契约改动**：块并发之后「模块耗时」不再是一个
    时长（是 max？是 span？是求和？都没有意义），所以耗时归到每块那一行，模块行改成带块数。
    """

    def test_the_run_the_blocks_and_the_stage_all_carry_their_elapsed(self):
        repo = harness.make_repo("elapsed", {"test_aaa.py": harness.trivial_module(cases=2),
                                              "test_zzz.py": harness.trivial_module(cases=1)})
        proc = harness.run(repo, "-j", "2")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)

        run_rows = [RUN_ROW.match(line) for line in body.splitlines() if line.startswith("[RUN] ")]
        self.assertEqual(len(run_rows), 1, "the whole run itself needs exactly one [RUN] line")
        self.assertEqual(run_rows[0].group("cases"), "3")
        self.assertTrue(run_rows[0].group("elapsed").endswith("s"))

        modules = module_rows(body)
        self.assertEqual([row["module"] for row in modules], ["test_aaa", "test_zzz"])
        for row in modules:
            self.assertEqual(row["blocks"], "1", "an undeclared module is exactly one block: %s" % row)
            self.assertEqual(row["cold"], "0", "the fake modules start no windows")
            self.assertNotIn("elapsed", row, "the module row must not carry an elapsed any more: %s" % row)

        blocks = block_rows(body)
        self.assertEqual([(row["module"], row["cases"]) for row in blocks],
                         [("test_aaa", "2"), ("test_zzz", "1")],
                         "one block row per block, with its own case count and elapsed")
        for row in blocks:
            self.assertTrue(row["elapsed"].endswith("s"), row)
            self.assertRegex(row["pid"], r"^\d+$", row)

        stages = [STAGE_ROW.match(line) for line in body.splitlines() if line.startswith("[STAGE] ")]
        self.assertEqual(len(stages), 1, "the prestage needs a line whether it ran or not")
        self.assertEqual(stages[0].group("ran"), "0")
        self.assertEqual(stages[0].group("elapsed"), "0.0s", "not run means 0.0s, never an invented number")
        self.assertIn("needs packaged artifacts", stages[0].group("why"))

    def test_the_stage_row_keeps_its_elapsed_when_the_stage_actually_ran(self):
        #   名单要与那一行 [STAGE] 同源：消费者模块名取自 runner 自己那张表
        #   （不是这里手抄一份），否则这条判据在判一份副本）。
        repo = harness.make_repo(
            "elapsed-stage", consumer_modules(),
            registries={"PACKAGE_STAGE_CONSUMERS": run_all.PACKAGE_STAGE_CONSUMERS})
        proc = harness.run(repo, "-j", "1",
                           env={"MMDM_TEST_PACK": '"%s" -c "pass"' % PYTHON})
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        stage = [match for match in
                 (STAGE_ROW.match(line) for line in harness.result_body(proc).splitlines()
                  if line.startswith("[STAGE] ")) if match is not None]
        self.assertEqual(len(stage), 1, "the prestage ran => exactly one [STAGE] line records it after [RUN]")
        self.assertEqual(stage[0].group("ran"), "1")
        self.assertEqual(stage[0].group("rc"), "0")
        self.assertTrue(stage[0].group("elapsed").endswith("s"))
        self.assertGreater(float(stage[0].group("elapsed")[:-1]), 0.0,
                           "the run that actually ran has to record its own elapsed")


#: 一个**在收到用例清单之前**就死掉的假模块：import 时先往 **stdout** 打一行（父进程捕获到的
#: 那一份输出里就该有它 —— stdout 今天从来没用过），然后立刻 os._exit(4)（连 flush 都不做）。
#: 走的就是**今天零覆盖**的那条路：`--_report` 从来没被写过。
LOST_CASE_LIST = '''import os
import sys

print("this module dies before the runner can hand back any case list")
sys.stdout.flush()
os._exit(4)
'''

#: 两条**注入的死法**（改假仓库里 runner 的副本）：块把用例清单交出去**之后**，一次走普通退出
#: （rc=7、什么也不打印），一次抛一个没人接的异常（rc=1、traceback 落在 stderr 上）。
#: 为什么要注入：这两条路在真实模块里就是「交完清单之后、跑用例之前」死掉，而那条缝没有别的
#: 构造办法 —— 注入的是**死法**，判据判的仍然是 runner 对这一死法的记录。
NORMAL_EXIT_AFTER_THE_SCENE = (
    "    scene.start(payload)\n",
    "    scene.start(payload)\n"
    "    #   反证臂：清单已经交出去了，然后这一块走**普通退出**这条路死掉。\n"
    "    import sys as _the_arm\n"
    "    _the_arm.exit(7)\n")

#: 反证臂：这一块**一起来就死**（连自己那份现场都还没开出来）—— 注入到 worker 的第一行。
DIES_AT_ITS_VERY_START = (
    "def worker_main(args):\n    index, total = parse_shard(args._shard)",
    "def worker_main(args):\n"
    "    #   反证臂：这一块在写下任何东西之前就死。\n"
    "    raise SystemExit(9)\n"
    "    index, total = parse_shard(args._shard)")

UNCAUGHT_AFTER_THE_SCENE = (
    "    scene.start(payload)\n",
    "    scene.start(payload)\n"
    "    #   反证臂：清单已经交出去了，然后这一块抛一个**没人接的异常**。\n"
    "    raise RuntimeError(\"this block dies right after it handed back its case list\")\n")


class ADeadBlockLeavesAReadableSceneTest(unittest.TestCase):
    """非零退出 / 被杀 / 丢了清单 ⇒ 结果文件里留下**能查的现场**（票 load/02）。

    **不看负载**：这里的死法全是**按构造**开出来的 —— 一条用例自己 os._exit、停滞检测到界把卡住的
    那一块收走（在 test_run_all_blocks 那一族里）、把 runner 的副本改成「交完清单就普通退出 / 抛异常」、
    一条 import 到一半就死的假模块；没有一条判据掐时间，也没有一条要机器忙起来才红。

    每一臂读的都是**同一份东西**：真 runner 落下的两份结果文件（人读的那份 + .jsonl 那份），加上块
    自己写在**唯一那个 scratch 根**下的现场（.json 与人读的 .transcript.txt）。现场不是问出来的：块
    边跑边写，所以被硬杀的那一块也点得出死在哪一例。

    这五臂各自把「把新代码拿掉会怎样」说清：没有这一族的实现时，[BLOCK-DEATH] 那一行、块自己那份
    现场文件、以及「它死在哪一例」都不存在 ⇒ 这几条当场红并点名缺的是哪一样。**正控**是另一头：
    一次好好的跑**不许**留下这一行（否则这一族只是在数一行总会出现的字）。
    """

    def assert_death_row(self, body, module):
        rows = death_row_of(body, module)
        self.assertEqual(len(rows), 1,
                         "a block that died needs exactly one [BLOCK-DEATH] row: %s" % body[-3000:])
        self.assertNotIn("raw", rows[0], "this row is not shaped like a [BLOCK-DEATH] row: %s" % rows[0])
        return rows[0]

    def assert_the_run_is_not_green(self, proc):
        """这一跑不许看起来像绿。

        **退出码的取值**不在这里判：把「一次没有人判过」与「判出产品红」在码上分开是票 load/03 的
        事（它会多给一个自己的码）。这一族只要求它不是 0，并且汇总行里真的数出了未判定。
        """
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("unknown ", harness.result_line(proc), harness.result_line(proc))

    def test_a_case_it_died_in_names_the_case_the_code_and_the_transcript(self):
        """自杀：一条用例里 os._exit ⇒ 退出码、死在**哪一例**、以及那一块的转录都在。"""
        repo = harness.make_repo("death-selfkill", {"test_aaa_crash.py": CRASHING_CASE})
        proc = harness.run(repo, "-j", "1")
        self.assert_the_run_is_not_green(proc)
        body = harness.result_body(proc)
        row = self.assert_death_row(body, "test_aaa_crash")
        self.assertEqual(row["rc"], "3", row)
        self.assertEqual(row["block"], run_all.WHOLE_MODULE_BLOCK, row)
        self.assertEqual(row["died_on"], "test_aaa_crash.CrashProbeTest.test_case_1",
                         "the block's own scene says which case it was on when it died: %s" % row)
        #   转录：落点在**唯一那个 scratch 根**下、跑完之后**还在**，而且里面就是它死前写下的东西。
        transcript = row["transcript"]
        self.assertTrue(os.path.isfile(transcript), "the transcript has to survive the run: %r" % row)
        self.assertTrue(os.path.normcase(transcript).startswith(
            os.path.normcase(scratch_root_for(repo)) + os.sep),
            "the transcript has to land under the one scratch root: %s" % transcript)
        with open(transcript, "r", encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn("test_case_1 (test_aaa_crash.CrashProbeTest.test_case_1)", text,
                      "the transcript has to show the case it died in: %r" % text)
        self.assertIn("test_case_0 (test_aaa_crash.CrashProbeTest.test_case_0) ... ok", text,
                      "case 0 really finished before it, and the transcript says so: %r" % text)
        self.assertNotIn("test_case_1 (test_aaa_crash.CrashProbeTest.test_case_1) ... ok", text,
                         "it died **inside** case 1: that line never got its verdict: %r" % text)
        #   人读那份里贴了转录的尾巴，并点名它死在哪一例（同一句话也是 [CASE] 行上的那个理由）。
        self.assertIn("[BLOCK-TRANSCRIPT]", body, body[-3000:])
        naming = "worker 1 died with rc=3; it died while it was on test_aaa_crash.CrashProbeTest.test_case_1"
        self.assertIn(naming, body, body[-3000:])
        self.assertIn(naming, proc.stdout, proc.stdout)
        #   账照旧闭合：清单交回来了 ⇒ 那两条用例逐条记未判定（一条也不许说「通过」）。
        self.assertEqual(harness.account(body)["problems"], [])
        self.assertEqual([item["status"] for item in harness.case_rows(body)], ["unknown", "unknown"])

    def test_a_block_that_never_hands_back_its_case_list_is_named(self):
        """**今天零覆盖**的那条路：块在交出用例清单之前就死（--_report 从来没被写过）。

        它留下的四样：退出码、**捕获到的输出**（stdout 上那一行 —— stdout 今天从来不用）、「没有清单」
        这件事的点名、以及「一例都点不了名」（died_on=none）。
        """
        repo = harness.make_repo("death-no-list", {"test_aaa_gonepy.py": LOST_CASE_LIST})
        proc = harness.run(repo, "-j", "1")
        self.assert_the_run_is_not_green(proc)
        body = harness.result_body(proc)
        row = self.assert_death_row(body, "test_aaa_gonepy")
        self.assertEqual(row["rc"], "4", row)
        self.assertEqual(row["died_on"], "none",
                         "no case list came back, so no case can be named: %s" % row)
        self.assertIn("dies before the runner can hand back any case list", row["output"],
                      "the line this block printed on **stdout** has to be captured: %s" % row)
        #   文件里点名「没有清单」这件事（这一块的用例一条都没有 —— 不是「零条通过」）。
        self.assertIn("the case list was not handed back", body, body[-3000:])
        #   转录的**落点**照旧在：块一起来就把它建出来了（哪怕这一块死在收到清单之前，那时它是空的）。
        self.assertTrue(os.path.isfile(row["transcript"]), row)
        #   这一块**不许**长得像一块跑过的块：一条用例都没交回来的模块不是绿的。
        self.assertNotIn("status=pass", harness.module_text(body, "test_aaa_gonepy"), body[-2000:])
        #   **丢了清单也要记账闭合**（票 load/03）：那一条未判定有它自己的 [CASE] 行（名字点的是
        #   这一块与「没有清单」这件事），于是 [RUN] cases= 与五个计数对得上 —— 从前 cases=0 而
        #   unknown=1，读文件的人会把这笔不对称当成产品问题查。
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_NO_VERDICT, proc.stdout + proc.stderr)
        account = harness.account(body)
        self.assertEqual(account["problems"], [],
                         "the [CASE] rows and the [RUN] counts are not one account: %s"
                         % account["problems"])
        counted = sum(int(account["counts"][key]) for key in ("pass", "fail", "error", "skip", "unknown"))
        self.assertEqual(int(account["counts"]["cases"]), counted,
                         "the books have to close: cases= has to be the five counts, got %s"
                         % account["counts"])
        self.assertEqual(counted, 1, "that module has exactly one thing nobody judged: %s" % account["counts"])
        rows = harness.case_rows(body)
        self.assertEqual([row["case"] for row in rows], ["whole-module.no-case-list"], rows)
        self.assertEqual(rows[0]["status"], "unknown", rows)
        self.assertIn("never handed back its case list", rows[0]["reason"],
                      "the missing case list has to be named on that line: %s" % rows)
        #   而**这一跑产出了什么**在文件里与 stdout 上都说得出来（票 load/03）。
        self.assertIn("verdict = no-verdict", body, body[:2000])
        self.assertIn("this run produced no verdict", harness.result_line(proc), harness.result_line(proc))

    def test_a_normal_exit_after_the_case_list_is_recorded_as_a_death(self):
        """普通退出（rc=7）：清单交出去了，死在两条用例之间 —— 现场照旧有，一例都没开始。"""
        repo = harness.make_repo("death-normal-exit",
                                 {"test_aaa_green.py": harness.trivial_module(cases=2)},
                                 edits=[NORMAL_EXIT_AFTER_THE_SCENE])
        proc = harness.run(repo, "-j", "1")
        self.assert_the_run_is_not_green(proc)
        body = harness.result_body(proc)
        row = self.assert_death_row(body, "test_aaa_green")
        self.assertEqual(row["rc"], "7", row)
        self.assertEqual(row["died_on"], "-", "it died before any case started: %s" % row)
        self.assertEqual(row["output"], "-", "it printed nothing at all: %s" % row)
        #   清单交回来了 ⇒ 那两条用例逐条记未判定（不是 not-run、更不是通过）。
        self.assertEqual([item["status"] for item in harness.case_rows(body)], ["unknown", "unknown"])
        self.assertIn("worker 1 died with rc=7", body, body[-2000:])

    def test_an_uncaught_exception_keeps_its_traceback_and_the_case_list(self):
        """未捕获的异常：rc 与 traceback（**stderr** 上那一份）都留在文件里。

        这一臂判的正是「捕获到的输出」里 stderr 那一股：它死在用例之外，所以那一块自己的转录是空的，
        现场只剩父进程手上这一份。
        """
        repo = harness.make_repo("death-uncaught",
                                 {"test_aaa_green.py": harness.trivial_module(cases=1)},
                                 edits=[UNCAUGHT_AFTER_THE_SCENE])
        proc = harness.run(repo, "-j", "1")
        self.assert_the_run_is_not_green(proc)
        body = harness.result_body(proc)
        row = self.assert_death_row(body, "test_aaa_green")
        self.assertEqual(row["rc"], "1", row)
        self.assertIn("this block dies right after it handed back its case list", row["output"], row)
        self.assertIn("Traceback (most recent call last)", row["output"],
                      "the traceback is the whole point of that cell: %s" % row)
        self.assertIn("[BLOCK-OUTPUT]", body, "the captured output has to be readable in the file: %s" % body)
        self.assertEqual([item["status"] for item in harness.case_rows(body)], ["unknown"])

    def test_both_result_files_carry_the_same_death_scene(self):
        """人读与机读**孪生**两份里是同一批字段（同一个 record() 的两种渲染）。"""
        repo = harness.make_repo("death-twins", {"test_aaa_crash.py": CRASHING_CASE})
        proc = harness.run(repo, "-j", "1")
        body = harness.result_body(proc)
        row = self.assert_death_row(body, "test_aaa_crash")
        blocks = [record for record in records_of(proc) if record["kind"] == "block"]
        self.assertEqual(len(blocks), 1, blocks)
        record = blocks[0]
        self.assertEqual((record["module"], record["block"]), ("test_aaa_crash", row["block"]))
        self.assertTrue(record["dead"], "the machine readable twin has to carry the same fact: %s" % record)
        self.assertEqual(int(row["rc"]), record["rc"])
        self.assertEqual(row["died_on"], record["died_on"])
        self.assertEqual(row["output"], record["output"])
        self.assertEqual(row["transcript"], record["transcript"])
        self.assertTrue(os.path.isfile(record["transcript"]), record)

    def test_a_block_that_dies_before_writing_anything_is_not_given_a_stale_scene(self):
        """盲区：**上一趟**留下的同名转录不许被当成这一趟的现场（指针不许撒谎）。

        第一趟：好好的跑，于是 <那个落点>.transcript.txt 留在磁盘上。
        第二趟：**同一个假仓库、同一个落点名**，只是 runner 的副本被改成「这一块一起来就死」
        （它连自己那份现场都没开出来）⇒ 结果文件里那一格必须是「没有」，而不是上一趟那个文件。
        """
        repo = harness.make_repo("death-stale", {"test_aaa_green.py": harness.trivial_module(cases=1)})
        first = harness.run(repo, "-j", "1")
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        blocks = [record for record in records_of(first) if record["kind"] == "block"]
        self.assertEqual(len(blocks), 1, blocks)
        stale = blocks[0]["transcript"]
        self.assertTrue(os.path.isfile(stale), "positive control: the first run left that file: %s" % blocks)
        #   第二次跑之前，把那个文件的内容改掉：这一趟要是又把它当现场，下面读得出来。
        with open(stale, "w", encoding="utf-8") as handle:
            handle.write("evidence from a previous run, not from this one" + chr(10))
        harness.patch_repo(repo, [DIES_AT_ITS_VERY_START])
        proc = harness.run(repo, "-j", "1")
        self.assert_the_run_is_not_green(proc)
        body = harness.result_body(proc)
        row = self.assert_death_row(body, "test_aaa_green")
        self.assertEqual(row["rc"], "9", row)
        self.assertEqual(row["transcript"], "-",
                         "a block that died before opening its own scene may not be handed the"
                         " transcript of the previous run: %s" % row)
        self.assertEqual(row["died_on"], "none",
                         "it died before it could name any case, and the previous run's scene may not"
                         " be read as this run's: %s" % row)
        self.assertNotIn("evidence from a previous run", body,
                         "the previous run bytes may not leak into this run result file: %s"
                         % body[-2000:])

    def test_the_death_scene_does_not_change_with_the_job_count(self):
        """「留下了什么」不跟并行度变：同一个块，-j 1 与 -j 2 下留下同一份现场。

        （一个块**在什么时候**被杀当然与负载有关 —— 那是停滞检测判的事；而它**留下了什么**：退出码、
        死在哪一例、捕获到的输出、转录的落点，都是那个块自己的事实，不许跟着 -j 走。）
        """
        repo = harness.make_repo("death-parallel", {
            "test_aaa_crash.py": CRASHING_CASE,
            "test_zzz_green.py": harness.trivial_module(cases=1)})
        one = harness.run(repo, "-j", "1")
        first_body = harness.result_body(one)
        many = harness.run(repo, "-j", "2")
        self.assertEqual(harness.normalise(first_body), harness.normalise(harness.result_body(many)),
                         "apart from the [BLOCK] rows and the elapsed fields, the two runs have to agree")
        self.assertEqual(death_row_of(first_body, "test_aaa_crash"),
                         death_row_of(harness.result_body(many), "test_aaa_crash"),
                         "the death scene is a fact about that block, not about the job count")

    def test_a_holder_that_denies_delete_does_not_kill_the_block(self):
        """把现场那个文件**按住**（像 indexer / AV：允许读允许写、就是不给 delete）—— 块照旧跑完。

        这一臂是那次自检档回归的**构造版**：那时用的是 tmp + os.replace，而
        MoveFileEx(REPLACE_EXISTING) 要拿到目标名字的 delete 权限，一个普通 open(..., "rb") 的
        持有者恰好不给它 ⇒ PermissionError: [WinError 5]；而这条腿每跑一条用例走一次（一趟几千次），
        于是「这台机器上谁按着那个文件」变成了这一块的判决。

        **反证就在这条判据里**：同一个假仓库、同一个持有者，把 tmp + os.replace 注入回 runner 的
        副本 ⇒ 那一块必须当场死（rc≠0、判词里是 WinError 5、落点旁边留下 .tmp）—— 于是这一条判据
        真能红，且红的就是那次回归的形状。
        """
        module = "test_aaa_green"
        repo = harness.make_repo("scene-held", {module + ".py": harness.trivial_module(cases=2)})
        directory, scene_path, _transcript = scene_landing_for(repo, module)
        with open(scene_path, "w", encoding="utf-8") as handle:
            handle.write('{"status": "stale"}')
        holder = open(scene_path, "rb")          # 允许读允许写、不给 delete：watcher / AV 的普通持有
        self.addCleanup(holder.close)
        proc = harness.run(repo, "-j", "1")
        self.assertEqual(proc.returncode, 0,
                         "who is holding that file is not this block's verdict: %s" % (proc.stdout + proc.stderr))
        body = harness.result_body(proc)
        self.assertEqual(death_rows(body), [], body[-2000:])
        self.assertEqual(harness.account(body)["problems"], [])
        #   现场**就地**写成了这一块最后的账（一个 tmp + rename 的写法在这里根本写不动）。
        with open(scene_path, "r", encoding="utf-8") as handle:
            scene = json.load(handle)
        self.assertEqual(scene["status"], "done", scene.keys())
        self.assertEqual(scene["run"], 2, scene)
        self.assertEqual(len(scene["cases"]), 2, scene)
        self.assertEqual(scene["scene_problems"], [], scene)
        self.assertEqual([name for name in os.listdir(directory) if name.endswith(".tmp")], [],
                         "an atomic replace would have left its staging file behind")
        #   ---- 反证：把旧的写法注入回去 ⇒ 同一臂必须红 ----
        harness.patch_repo(repo, [RENAME_THE_SCENE_AGAIN])
        broken = harness.run(repo, "-j", "1")
        self.assertNotEqual(broken.returncode, 0,
                            "with tmp+os.replace back, a held destination has to take the whole block down: %s"
                            % broken.stdout)
        broken_body = harness.result_body(broken)
        self.assertEqual(len(death_row_of(broken_body, module)), 1, broken_body[-2000:])
        self.assertIn("WinError 5", broken_body, broken_body[-2000:])
        self.assertIn("written by another run", broken_body, broken_body[-2000:])
        self.assertTrue([name for name in os.listdir(directory) if name.endswith(".tmp")],
                        "the failed replace leaves its staging file behind: %s" % os.listdir(directory))

    def test_a_transcript_that_cannot_be_streamed_is_named_and_the_verdict_stands(self):
        """转录那个落点写不进去 ⇒ 块照旧跑、那些用例的判决照旧算它自己的，而这件事被**点名**。

        今天结果文件里那句是 [BLOCK-SCENE]（人读那份）与 block 记录上的 scene_problems（机读那份）：
        「一台机器当时按着哪个文件」是这台机器的事，不是这些用例判什么 —— 所以它不改变任何判决，
        也不许无声无息（这一条就是那句话会红的反证）。
        """
        module = "test_aaa_green"
        repo = harness.make_repo("scene-transcript-locked",
                                 {module + ".py": harness.trivial_module(cases=2)})
        _directory, _scene_path, transcript = scene_landing_for(repo, module)
        os.makedirs(transcript, exist_ok=True)      # 用**目录**占住那个落点：一个字节也写不进去
        proc = harness.run(repo, "-j", "1")
        self.assertEqual(proc.returncode, 0,
                         "a transcript nobody can stream is not this block's verdict: %s"
                         % (proc.stdout + proc.stderr))
        body = harness.result_body(proc)
        self.assertEqual([row["status"] for row in harness.case_rows(body)], ["pass", "pass"], body[-2000:])
        self.assertEqual(harness.account(body)["problems"], [])
        self.assertEqual(death_rows(body), [], body[-2000:])
        named = [line for line in body.splitlines() if line.startswith("[BLOCK-SCENE]")]
        self.assertEqual(len(named), 1, "this block's scenery problem has to be named once: %s" % body[-2000:])
        self.assertIn(module, named[0], named)
        self.assertIn(os.path.basename(transcript), named[0], named)
        #   那份转录**没有被丢掉**：它照旧从交回去的那份账里进结果文件（只是没有流式落盘那一半）。
        self.assertIn("... ok", harness.module_text(body, module), body[-2000:])
        #   孪生那份带着同一个事实（同一个 record() 的两种渲染）。
        blocks = [record for record in records_of(proc) if record["kind"] == "block"]
        self.assertEqual(len(blocks), 1, blocks)
        self.assertEqual(len(blocks[0]["scene_problems"]), 1, blocks[0])
        self.assertIn(os.path.basename(transcript), blocks[0]["scene_problems"][0], blocks[0])

    def test_a_scene_that_cannot_be_written_is_named_before_the_verdict_disappears(self):
        """现场那个落点一个字节也写不进去（最坏的一格）：判决确实没了，但**原因被点名**。

        这一格的边界要写清楚：块交回它那份账的**唯一**通道就是这份现场，所以它写不出去时这一块确实
        没有判决（记未判定、整跑红）—— 那是诚实的，不许编一个判决出来。这一条判的是**不许静默**：
        结果文件里读得到是谁、哪个落点、哪一个 OSError。
        """
        module = "test_aaa_green"
        repo = harness.make_repo("scene-locked", {module + ".py": harness.trivial_module(cases=2)})
        _directory, scene_path, _transcript = scene_landing_for(repo, module)
        os.makedirs(scene_path, exist_ok=True)      # 现场那个落点被一个**目录**占着
        proc = harness.run(repo, "-j", "1")
        self.assertNotEqual(proc.returncode, 0, proc.stdout)
        body = harness.result_body(proc)
        row = self.assert_death_row(body, module)
        self.assertEqual(row["died_on"], "none", row)
        self.assertIn("[WARN]", row["output"], "the reason has to travel with the block: %s" % row)
        self.assertIn(os.path.basename(scene_path), row["output"], row)
        self.assertIn("could not be written", row["output"], row)
        #   同一句话在那一块那一段里也读得到（捕获到的输出整段贴在 [BLOCK-OUTPUT] 下）。
        self.assertIn("[BLOCK-OUTPUT]", body, body[-2000:])
        self.assertIn(os.path.basename(scene_path), harness.module_text(body, module), body[-2000:])

    def test_a_scene_left_by_another_run_is_not_taken_as_this_blocks_account(self):
        """上一趟留在同一个名字上的现场**不许**被当成这一趟的账 —— 那是**假绿**（别人那一趟的判决）。

        构造（不靠撞时机）：第一趟好好的跑，落点上就是它那份账 ⇒ 把那个文件设成**只读**
        （这一趟写不进去、也删不掉，可是**读**得出来 —— 与「有人按着那个名字」同形）⇒ 第二趟：
        这一块必须按「什么都没交回来」记（未判定），并点名说清「磁盘上那一份不是这一趟写的」。

        **反证就在这条判据里**：同一个假仓库、同一个只读文件，把「只认这一趟写的现场」那一步拿掉
        （注入）⇒ 这一趟就把上一趟那份账照单收下、报出 2 条通过；而磁盘上那个文件从头到尾没被这一趟
        写过（下面断言它的 run token 一字未变）—— 那正是这条守卫要拦住的东西。
        """
        module = "test_aaa_green"
        repo = harness.make_repo("scene-stale", {module + ".py": harness.trivial_module(cases=2)})
        _directory, scene_path, _transcript = scene_landing_for(repo, module)
        first = harness.run(repo, "-j", "1")
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        with open(scene_path, "r", encoding="utf-8") as handle:
            first_scene = json.load(handle)
        first_token = first_scene["run_token"]
        self.assertTrue(first_token, "the first run stamped its scene: %s" % first_scene.keys())
        os.chmod(scene_path, stat.S_IREAD)          # 只读：写得进不来、删不掉、读得到
        self.addCleanup(os.chmod, scene_path, stat.S_IWRITE)
        proc = harness.run(repo, "-j", "1")
        self.assert_the_run_is_not_green(proc)
        body = harness.result_body(proc)
        row = self.assert_death_row(body, module)
        self.assertEqual(row["died_on"], "none", row)
        self.assertFalse([item for item in harness.case_rows(body) if item.get("status") == "pass"],
                         "the previous run's account may not become this run's verdict: %s" % body[-2000:])
        self.assertIn("unknown 1", harness.result_line(proc), harness.result_line(proc))
        self.assertIn("passed 0", harness.result_line(proc), harness.result_line(proc))
        named = [line for line in body.splitlines() if line.startswith("[BLOCK-SCENE]")]
        self.assertEqual(len(named), 1, body[-2000:])
        self.assertIn("written by another run", named[0], named)
        self.assertIn(os.path.basename(scene_path), named[0], named)
        with open(scene_path, "r", encoding="utf-8") as handle:
            self.assertEqual(json.load(handle)["run_token"], first_token,
                             "positive control: that file really was never written by this run")
        blocks = [record for record in records_of(proc) if record["kind"] == "block"]
        self.assertEqual(len(blocks), 1, blocks)
        self.assertIn("written by another run", " ".join(blocks[0]["scene_problems"]), blocks[0])
        #   ---- 反证：把「只认这一趟的身份」拿掉 ⇒ 上一趟那份账被照单收下（假绿）----
        harness.patch_repo(repo, [NO_RUN_TOKEN_CHECK])
        broken = harness.run(repo, "-j", "1")
        self.assertEqual(broken.returncode, 0,
                         "without the token check this run takes the previous account as its own: %s"
                         % (broken.stdout + broken.stderr))
        broken_body = harness.result_body(broken)
        self.assertEqual([item.get("status") for item in harness.case_rows(broken_body)], ["pass", "pass"],
                         "the stale account is accepted as this run's (that is the false green): %s"
                         % broken_body[-2000:])
        self.assertIn("passed 2", harness.result_line(broken), harness.result_line(broken))
        self.assertIn("unknown 0", harness.result_line(broken), harness.result_line(broken))
        with open(scene_path, "r", encoding="utf-8") as handle:
            self.assertEqual(json.load(handle)["run_token"], first_token,
                             "the false green came from that stale account: it was never rewritten")

    def test_a_healthy_run_leaves_no_death_row(self):
        """正控：一次**好好的跑**没有 [BLOCK-DEATH] 那一行，而每一块的那几格都是「没死」的形状。

        这一半是这一族有牙的前提：那一行只在块真的死掉时出现，不是每块都印一遍的装饰。
        """
        repo = harness.make_repo("death-control", {"test_aaa_green.py": harness.trivial_module(cases=2)})
        proc = harness.run(repo, "-j", "2")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        self.assertEqual(death_rows(body), [], "a run where nothing died may not leave a death row: %s" % body)
        self.assertNotIn("[BLOCK-DEATH]", body)
        self.assertNotIn("it died", body,
                         "and no naming line may claim a death that did not happen: %s" % body)
        blocks = [record for record in records_of(proc) if record["kind"] == "block"]
        self.assertEqual(len(blocks), 1, blocks)
        self.assertFalse(blocks[0]["dead"], blocks[0])
        self.assertEqual(blocks[0]["died_on"], "-", blocks[0])
        self.assertEqual(blocks[0]["output"], "-", blocks[0])
        self.assertEqual(blocks[0]["scene_problems"], [],
                         "a healthy run really wrote its scenery: %s" % blocks[0])
        self.assertNotIn("[BLOCK-SCENE]", body)
        #   而它自己那份现场与转录**照旧**在（活着的块也把现场留在那儿：死法是**跑的时候**才发生的）。
        self.assertTrue(os.path.isfile(blocks[0]["transcript"]), blocks[0])
        with open(blocks[0]["transcript"], "r", encoding="utf-8") as handle:
            self.assertIn("... ok", handle.read(),
                          "a block that ran to the end has its whole transcript on disk")

    def test_the_block_scene_lands_under_the_one_scratch_root(self):
        """落点与既有那**唯一**一处 scratch 根一致：tests/tmp_root.py 是它的唯一实现。"""
        self.assertEqual(run_all.scene_dir(), tmp_root.tmp_dir(run_all.SCENE_DIRNAME))
        self.assertTrue(run_all.scene_dir().startswith(tmp_root.TEST_TMP + os.sep), run_all.scene_dir())
        scene, transcript = run_all.block_scene_paths(7, "test_aaa_x", "b/2")
        self.assertTrue(scene.startswith(run_all.scene_dir() + os.sep), scene)
        self.assertEqual(run_all.transcript_of(scene), transcript)
        self.assertTrue(os.path.basename(scene).startswith("007-test_aaa_x-"), scene)
        self.assertNotIn("/", os.path.basename(scene).replace("\\", "/"),
                         "a block name may not smuggle a path separator into the landing: %s" % scene)


class OneRecorderTwoProductsTest(unittest.TestCase):
    """机器可读的那一份与给人看的那一份由**同一个记录器**产出（不许两处各拼一份字符串）。"""

    def test_the_jsonl_is_the_same_run_and_agrees_row_for_row(self):
        repo = harness.make_repo("two-products", {
            "test_aaa.py": harness.trivial_module(cases=2),
            "test_bbb_fail.py": FAILING,
        })
        #   票 06 有意同步：把目标调到 1ms，让这一次**真的**出 PERF 记录，于是「记录种类集合」
        #   （它钉的是**精确**集合，不是一份拷贝）也顺带钉住 kind:"perf" 这一个新种类。
        #   没有这一步，这一族里唯一会看见 [PERF] 的一次运行根本不存在（默认门槛下假模块
        #   永远不超），新种类就永远钉不到。
        proc = harness.run(repo, "-j", "1", env={"MMDM_TEST_PERF_TARGET": "0.001"})
        path = harness.result_path(proc)
        jsonl = run_all.jsonl_path(path)
        self.assertTrue(os.path.isfile(jsonl), jsonl)
        self.assertEqual(os.path.splitext(jsonl)[0], os.path.splitext(path)[0],
                         "both files have to point at the same run (same UTC stamp / tier / job count)")
        records = records_of(proc)
        self.assertEqual({record["kind"] for record in records},
                         {"header", "run", "stage", "module", "block", "perf", "case"})

        text_cases = [(row["module"], row["case"], row["status"])
                      for row in case_rows(harness.result_body(proc))]
        jsonl_cases = [(record["module"], record["case"], record["status"])
                       for record in records if record["kind"] == "case"]
        self.assertEqual(text_cases, jsonl_cases,
                         "the per-case verdicts of the two files have to agree case by case (they come out of the same recorder)")
        text_modules = [row["module"] for row in module_rows(harness.result_body(proc))]
        jsonl_modules = [record["module"] for record in records if record["kind"] == "module"]
        self.assertEqual(text_modules, jsonl_modules)
        #   块行同样对称：[BLOCK] 与 JSONL 的 block 记录是同一批 record() 的两种渲染。
        text_blocks = [(row["module"], row["block"], int(row["cases"]))
                       for row in block_rows(harness.result_body(proc))]
        jsonl_blocks = [(record["module"], record["block"], record["cases"])
                        for record in records if record["kind"] == "block"]
        self.assertEqual(text_blocks, jsonl_blocks,
                         "the per-block rows of the two files have to agree (they come out of the same recorder)")

    def test_the_three_questions_are_answerable_by_reading_the_jsonl(self):
        repo = harness.make_repo("three-questions", {
            "test_aaa.py": harness.trivial_module(cases=3, sleep=0.4),
            "test_zzz.py": harness.trivial_module(cases=1),
            "test_bbb_fail.py": FAILING,
        })
        proc = harness.run(repo, "-j", "2")
        records = records_of(proc)
        #   ① 这次哪 10 条用例最慢
        slowest = sorted((record for record in records if record["kind"] == "case"),
                         key=lambda record: -(record["elapsed"] or 0.0))[:3]
        self.assertEqual(len(slowest), 3)
        self.assertGreaterEqual(slowest[0]["elapsed"], slowest[-1]["elapsed"])
        #   ② 哪些用例失败/跳过、第一条理由是什么
        bad = [(record["case"], record["reason"]) for record in records
               if record["kind"] == "case" and record["status"] in ("fail", "error", "skip")]
        self.assertEqual(len(bad), 1, bad)
        self.assertIn("test_case_0", bad[0][0])
        self.assertIn("deliberately red", bad[0][1])
        #   ③ 逐**块**耗时（模块行不再有耗时：块并发之后它不再是一个时长）
        per_block = {(record["module"], record["block"]): record["elapsed"] for record in records
                     if record["kind"] == "block"}
        self.assertEqual(sorted(per_block),
                         [("test_aaa", run_all.WHOLE_MODULE_BLOCK),
                          ("test_bbb_fail", run_all.WHOLE_MODULE_BLOCK),
                          ("test_zzz", run_all.WHOLE_MODULE_BLOCK)])
        self.assertGreaterEqual(per_block[("test_aaa", run_all.WHOLE_MODULE_BLOCK)],
                                 per_block[("test_zzz", run_all.WHOLE_MODULE_BLOCK)])


#: 一个带 SELF-TEST-MODULE: 标记的假模块（标记在**注释**里；扫描只认注释 token，正文里再出现不算）。
SELF_TEST_MARKED = ("# SELF-TEST-MODULE: tests/run_all.py -- the fixture" + chr(10)
                    + harness.trivial_module(cases=2))


def header_keys(body):
    '''结果文件头部那一格的键（判「某一格在不在」用它，不拿正则啃散文）。'''
    keys = []
    for line in body.split("[RESULT-BEGIN]", 1)[0].splitlines():
        if " = " in line:
            keys.append(line.split(" = ", 1)[0].strip())
    return keys


def header_verdict(body):
    """这一次整跑**产出了什么**：头部那一格 verdict 的值（没有就问文件头要）。"""
    for line in body.split("[RESULT-BEGIN]", 1)[0].splitlines():
        if line.startswith("verdict = "):
            return line.split(" = ", 1)[1].strip()
    return ""


def header_cell_problems(body):
    '''文件头那几格：该在的在，**不许**有人手写的那一格。-> [判词]

    两个方向都判：少一格 = 读的人拿不到那件事；多一格 `load = …` = 跑一趟档位又要人回答
    「这台机器当时忙不忙」（负载声明退场，票 load/04）。
    '''
    keys = header_keys(body)
    problems = []
    for key in HEADER_KEYS:
        if key not in keys:
            problems.append("the file header carries no %s cell" % key)
    for key in HEADER_KEYS_NOBODY_HANDS_IN:
        if key in keys:
            problems.append("the file header still carries a hand-written %s cell: a tier run must not"
                            " ask anyone whether this machine was busy" % key)
    return problems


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
#: 判据造一棵真的 git 树时提交者用谁（与 tests/test_readings_report.py 那份夹具同一个理由：
#: 两棵内容相同的树 + 同一秒的提交 = 同一个对象，而「两棵树报出两个 commit」要判得动）。
FAKE_GIT_COMMITTER = ("-c", "user.email=fixture@example.invalid", "-c", "user.name=fixture",
                      "-c", "commit.gpgsign=false")

#: 反证臂：那一格不再量（写死 no）—— 一棵陈旧树上的读数照样被记成不陈旧。
STALE_ALWAYS_NO = (
    '    cells.append(("stale_binary", "yes" if stale_binary else "no"))',
    '    cells.append(("stale_binary", "no"))   # 反证臂：这一格不再量了')


def make_the_exe_older_than_the_sources(repo):
    """把这份 exe 弄成**陈旧**的（比构建它的源旧）：这是那一道守卫的前件，判据自己按构造开出来。"""
    exe = os.path.join(repo, "build", "mmdm.exe")
    os.utime(exe, (harness.OLD - 600.0, harness.OLD - 600.0))
    return exe
#: 反证臂：写入端算「脏不脏」的那一处换成「永远 no」—— 一个从不测量的格子。
DIRTY_ALWAYS_NO = (
    '            cells.append((key, "yes" if [line for line in answer.splitlines() if line.strip()] else "no"))',
    '            cells.append((key, "no"))   # 反证臂：这一格不再量了')


def run_git(repo, *args):
    """判据自己算期望值时用的 git（不经过被测实现）。"""
    proc = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    assert proc.returncode == 0, "the fixture own git could not run (%s): %s" % (args, proc.stderr)
    return proc.stdout


def cells_of(body):
    """文件头那一袋键 -> 值（**不**归一化：判的就是写下来那几个字节）。"""
    cells = {}
    for line in body.split("[RESULT-BEGIN]", 1)[0].splitlines():
        if " = " in line:
            key, value = line.split(" = ", 1)
            cells[key.strip()] = value
    return cells


def prepare_a_tree_that_can_be_asked(repo, dirty=False):
    """给假仓库一棵**真的** git 树 + 那一份唯一的 sha256 实现。-> {"head": …, "branch": …}

    两样都是写入端量那几格时真的要用到的东西：一棵 git 树（`git -C <repo>` 认的必须是**这一棵**，
    不是外面那一棵 —— 假仓库常常落在另一棵真 checkout 的目录里），以及 tools/hashing.py（假仓库里
    本来没有 tools/，而写入端不许抄第二份实现）。所以这条判据自己把前提开出来。
    """
    os.makedirs(os.path.join(repo, "tools"), exist_ok=True)
    shutil.copyfile(os.path.join(ROOT, "tools", "hashing.py"), os.path.join(repo, "tools", "hashing.py"))
    with open(os.path.join(repo, "marker.txt"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write("a tracked file, so this tree has something to be dirty about\n")
    #   这一趟自己写下的东西（结果文件、那个 scratch 根、解释器的 __pycache__）不算「脏」：真仓的
    #   忽略表里就是这几样，而一个假仓库里没它，一次跑就会让「干净的那条臂」永远读到 yes
    #   （那判的就不是这件事了）。判据只抄**它需要的那几行**，不抄整张表：多一行就说明这里判的是
    #   别的东西。
    with open(os.path.join(repo, ".gitignore"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write("build/\n__pycache__/\n")
    run_git(repo, "init", "-q")
    run_git(repo, "add", "-A")
    run_git(repo, *FAKE_GIT_COMMITTER, "commit", "-q", "-m", "the fixture commit")
    if dirty:
        with open(os.path.join(repo, "marker.txt"), "a", encoding="utf-8", newline="\n") as handle:
            handle.write("an uncommitted line\n")
    return {"head": run_git(repo, "rev-parse", "--short", "HEAD").strip(),
            "branch": run_git(repo, "rev-parse", "--abbrev-ref", "HEAD").strip()}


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
#: 反证臂：块记录那一格现场尾巴不再读那块自己的转录。
BLOCK_TAIL_FIXED = (
    '                                  log_tail=block["log_tail"] or "-",',
    '                                  log_tail="-",   # 反证臂：这一格不再读现场')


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
    """本模块的 56 条用例划成十一块（一个类一块）。

    这份声明只说**独立性**（哪些用例可以重叠），不说调度 —— 块数固定是十一、不跟随 -j。
    它跑在规划阶段，所以**纯且廉价**：没有进程、没有文件，只有方法对象引用（改名 / 删用例会在这里
    当场炸）与每块一条理由。

    十一块为什么彼此独立：每一条用例自己造**一棵**假仓库（build/test-tmp/run-all 下按用例名分的
    子目录，见 harness.make_repo），点在它自己那棵树上跑一趟整跑，读那棵树自己写下的两份读数；
    本模块没有 setUpClass / setUpModule，也没有模块级的可变缓存，两个用例之间没有同名的那棵树。
    整跑的锁认的是**那棵假仓库自己**的 build/test-tmp，所以每棵假仓库一把锁、互不相干。最贵的那块
    （块死掉留下的现场那十三条）自己那十几棵树各是各的，彼此与其余十块都不相交。
    """
    return (
        block("the-file-contract",
              "读数文件的形状那 7 条：contract / header-load / named-failure / sorted / utc-name / "
              "verbose / env-leak 各一棵自己的假仓库，读的是那棵树写下的两份文件；与其余十块不相交。",
              ResultFileContractTest.test_stdout_is_three_summary_lines_and_the_file_carries_the_rest,
              ResultFileContractTest.test_a_hand_written_load_cell_in_the_header_is_red_and_named,
              ResultFileContractTest.test_the_failing_case_is_named_on_stdout_with_its_first_reason_line,
              ResultFileContractTest.test_sections_stay_sorted_when_modules_finish_out_of_order,
              ResultFileContractTest.test_the_result_file_is_utc_named_under_build_test_results,
              ResultFileContractTest.test_verbose_keeps_the_transcript_on_stdout,
              ResultFileContractTest.test_a_module_that_leaves_the_environment_changed_is_a_named_failure),

        block("one-line-per-case",
              "一条用例一行那 3 条：case-rows 那一棵树上跑一趟，另外两条把那一行的形状弄坏（注入的写入端）"
              "—— 都在自己那棵树上，与其余十块不相交。",
              OneLinePerCaseWithAnElapsedTest.test_every_case_is_one_line_with_a_stable_prefix_and_its_own_elapsed,
              OneLinePerCaseWithAnElapsedTest.test_a_failure_and_its_first_reason_are_greppable_on_that_one_line,
              OneLinePerCaseWithAnElapsedTest.test_dropping_one_case_elapsed_makes_the_shape_judgement_red_and_names_it),

        block("the-case-account",
              "逐条判决那本账那 8 条：account-<形状> 各一棵自己的假仓库（普通 / 子测试 / 类级跳过 / "
              "模块级跳过 / 类级出错 / 崩了 / 归不到用例的那一条），彼此不相交，与其余十块也不相交。",
              TheCaseAccountIsTheRunCountsTest.test_a_normal_run_has_exactly_one_line_per_verdict,
              TheCaseAccountIsTheRunCountsTest.test_a_subtest_failure_lands_on_its_own_cases_line,
              TheCaseAccountIsTheRunCountsTest.test_two_failing_subtests_are_one_failing_case,
              TheCaseAccountIsTheRunCountsTest.test_a_case_nobody_judged_does_not_pose_as_a_pass,
              TheCaseAccountIsTheRunCountsTest.test_a_class_level_skip_lands_on_every_case_of_that_class,
              TheCaseAccountIsTheRunCountsTest.test_a_module_level_skip_lands_on_every_case_of_that_module,
              TheCaseAccountIsTheRunCountsTest.test_a_class_level_error_lands_on_every_case_of_that_class,
              TheCaseAccountIsTheRunCountsTest.test_a_verdict_that_belongs_to_no_case_is_named_and_voids_that_block),

        block("the-elapsed-fields",
              "耗时那两格（整跑 / 块 / 前置阶段都带自己的耗时，前置阶段真跑时那一格不许被抹掉）："
              "elapsed 与 elapsed-stage 两棵自己的假仓库，与其余十块不相交。",
              TimingsAreAllInTheFileTest.test_the_run_the_blocks_and_the_stage_all_carry_their_elapsed,
              TimingsAreAllInTheFileTest.test_the_stage_row_keeps_its_elapsed_when_the_stage_actually_ran),

        block("the-death-scene",
              "块死掉留下的现场那 13 条：death-<形状> / scene-<形状> 各一棵自己的假仓库（死在某一例、"
              "没交回清单、正常退出但没写、未捕获异常、并发两趟的同一份现场、不许删的持有者、写不进去的"
              "现场、上一次跑留下的现场不许冒领），一条一树，与其余十块不相交。",
              ADeadBlockLeavesAReadableSceneTest.test_a_case_it_died_in_names_the_case_the_code_and_the_transcript,
              ADeadBlockLeavesAReadableSceneTest.test_a_block_that_never_hands_back_its_case_list_is_named,
              ADeadBlockLeavesAReadableSceneTest.test_a_normal_exit_after_the_case_list_is_recorded_as_a_death,
              ADeadBlockLeavesAReadableSceneTest.test_an_uncaught_exception_keeps_its_traceback_and_the_case_list,
              ADeadBlockLeavesAReadableSceneTest.test_both_result_files_carry_the_same_death_scene,
              ADeadBlockLeavesAReadableSceneTest.test_a_block_that_dies_before_writing_anything_is_not_given_a_stale_scene,
              ADeadBlockLeavesAReadableSceneTest.test_the_death_scene_does_not_change_with_the_job_count,
              ADeadBlockLeavesAReadableSceneTest.test_a_holder_that_denies_delete_does_not_kill_the_block,
              ADeadBlockLeavesAReadableSceneTest.test_a_transcript_that_cannot_be_streamed_is_named_and_the_verdict_stands,
              ADeadBlockLeavesAReadableSceneTest.test_a_scene_that_cannot_be_written_is_named_before_the_verdict_disappears,
              ADeadBlockLeavesAReadableSceneTest.test_a_scene_left_by_another_run_is_not_taken_as_this_blocks_account,
              ADeadBlockLeavesAReadableSceneTest.test_a_healthy_run_leaves_no_death_row,
              ADeadBlockLeavesAReadableSceneTest.test_the_block_scene_lands_under_the_one_scratch_root),

        block("two-products-one-recorder",
              "同一批记录器调用渲染的两份产物（two-products / three-questions 各一棵自己的树），与其余"
              "十块不相交。",
              OneRecorderTwoProductsTest.test_the_jsonl_is_the_same_run_and_agrees_row_for_row,
              OneRecorderTwoProductsTest.test_the_three_questions_are_answerable_by_reading_the_jsonl),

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
