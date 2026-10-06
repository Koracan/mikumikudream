#!/usr/bin/env python3
# SELF-TEST-MODULE: tests/run_all.py -- the PERF channel
"""PERF 通道与它的第一个生产者：**超目标时长的块**（票 06）。

这条通道是**提示**，不是判据：它不改退出码、不改判决、不改冷启预算，也没有任何模块能静音。
所以这一族盯的是三件东西 —— 明细与数量的**分工**（结果文件一行 / stdout 一个数）、门槛的
**来源**（一个具名常量 + 一个与 MMDM_TEST_WORKER_TIMEOUT 同类的覆盖口子，生效值回显在头部）、
以及**它不参与判决**。

正控 + 反证（原始输出都贴在票 06 票面）：

  * 正控：假仓库里一个块睡过（被覆盖口子调小的）目标 ⇒ 结果文件里一行 [PERF]、[INFO] 上
    perf=1、rc=0、判决全绿；
  * 反证 ①：**同一份模块源码、同一条命令行**，只把门槛放回默认值 ⇒ 一行 [PERF] 都没有、perf=0
    （它不是恒亮；那一行的有无由门槛决定）；
  * 反证 ②：把 PERF 接到判决上 / 把计数塞进 [RESULT] ⇒ 正控与「结论不随浮动变」那两条红；
  * 反证 ③：把 [PERF] 从 normalise() 的剔除名单里去掉 ⇒ 两次运行（一次出、一次不出）的对比红。

代价：四份假仓库的整跑，每份一秒级（**没有一条真的睡 30 秒**：门槛是用覆盖口子调小的）。
"""
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import run_all            # noqa: E402
import run_all_harness as harness  # noqa: E402

#: 覆盖口子与它的名字都**从源码里拿**，不在这儿手抄一份（准则 §3.1：期望值不许是被测实现
#: 自己那一份抄写）。
OVER_ENV = {run_all.PERF_TARGET_ENV: "0.1"}
BELOW_ENV = {run_all.PERF_TARGET_ENV: "0.001"}

#: 一条 [PERF] 行的形状：模块 / 块名 / 本块耗时 / 生效目标 / rc / 用例数 +「它是提示」那句。
#: **一行就要能定位** —— 少一格（目标值、用例数）这条正则就匹配不上。
PERF_ROW = re.compile(r"^\[PERF\] module=(?P<module>\S+) block=(?P<block>\S+) elapsed=(?P<elapsed>\S+) "
                      r"target=(?P<target>\S+) rc=(?P<rc>\S+) cases=(?P<cases>\d+) "
                      r"\(a hint, not a verdict\)$")

#: 头部那个 perf-target 键：生效值，以及它是不是被覆盖口子改过的。
HEADER_TARGET = re.compile(r"(?m)^perf-target = (?P<value>\S+)(?P<note> \(.*\))?$")

#: 假模块：一个块真的睡 0.5s（门槛被压到 0.1s ⇒ 它超；门槛是默认值 ⇒ 它不超）。
SLEEPING = harness.trivial_module(cases=1, sleep=0.5)

#: 假模块：**两个**块，两块都必然超过 1ms 的门槛 —— 用来钉「每个超目标的块**一行**」。
TWO_BLOCKS = harness.blocked_module(
    blocks=(("alpha", "this case only reads one table; its product path is its own"
                      " and it shares no mutable state", 0),
            ("beta", "this case only writes its own product; the two paths do not intersect"
                     " and they share no mutable state", 1)),
    cases=2)

_RUNS = {}


def run_once(key, repo_name, modules, *args, **kwargs):
    """同一次整跑只做一遍（读它好几遍的是**判据**，不是 runner）。"""
    if key not in _RUNS:
        repo = harness.make_repo(repo_name, modules)
        _RUNS[key] = harness.run(repo, *args, **kwargs)
    return _RUNS[key]


def over_target():
    """一个睡过（被覆盖口子调小的）门槛的块。"""
    return run_once("over", "perf-over", {"test_aaa_slow.py": SLEEPING},
                    "-j", "1", env=dict(OVER_ENV))


def below_target():
    """门槛放回默认：**逐字同一份模块源码、同一条命令行**，只是那个环境变量没给。"""
    return run_once("below", "perf-under", {"test_aaa_slow.py": SLEEPING}, "-j", "1")


def perf_rows(body):
    """结果文件里那几行 [PERF]（形状不对的那一行照样给出来，让判据能点名它长什么样）。"""
    rows = []
    for line in body.splitlines():
        if not line.startswith("[PERF] "):
            continue
        match = PERF_ROW.match(line)
        rows.append(match.groupdict() if match else {"raw": line})
    return rows


def header_target(body):
    match = HEADER_TARGET.search(body)
    if match is None:
        return None, ""
    return match.group("value"), match.group("note") or ""


def info_lines(proc):
    return [line for line in harness.stdout_lines(proc) if line.startswith("[INFO] ")]


def jsonl_records(proc):
    path = run_all.jsonl_path(harness.result_path(proc))
    with open(path, "r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle.read().splitlines()]


def seconds(field):
    return float(field[:-1])


class TheTargetIsANamedConstantTest(unittest.TestCase):
    """门槛住在 runner 的一个具名常量里，**生效值**回显在结果文件头。

    期望值来自 runner 自己的常量（不是这里抄一份）：改了常量、忘了改这个判据，判据会红。
    """

    def test_the_target_is_a_named_constant_and_both_arms_echo_the_effective_value(self):
        self.assertIsInstance(run_all.PERF_TARGET_SECONDS, float)
        self.assertGreater(run_all.PERF_TARGET_SECONDS, 0.0)
        self.assertEqual(run_all.PERF_TARGET_ENV, "MMDM_TEST_PERF_TARGET",
                         "the override knob has to be named like the other one (MMDM_TEST_*)")

        plain_value, plain_note = header_target(harness.result_body(below_target()))
        self.assertEqual(plain_value, "%gs" % run_all.PERF_TARGET_SECONDS,
                         "the header has to echo the **effective** target, not a second copy of it")
        self.assertEqual(plain_note, "", "nobody overrode it => no note claims otherwise")

        over_value, over_note = header_target(harness.result_body(over_target()))
        self.assertEqual(over_value, "0.1s",
                         "the header has to echo the value the override gave, that is the point of it")
        self.assertIn(run_all.PERF_TARGET_ENV, over_note,
                      "an overridden target has to name the knob that overrode it")

    def test_a_broken_override_falls_back_to_the_constant_instead_of_breaking_the_run(self):
        """提示门槛坏掉不许把整跑带崩，也绝不许悄悄变成「永不超」/「恒超」。"""
        saved = os.environ.get(run_all.PERF_TARGET_ENV)
        try:
            for broken in ("", "not-a-number", "0", "-5"):
                os.environ[run_all.PERF_TARGET_ENV] = broken
                self.assertEqual(run_all.perf_target(), run_all.PERF_TARGET_SECONDS,
                                 "a broken value (%r) must fall back to the constant" % broken)
        finally:
            if saved is None:
                os.environ.pop(run_all.PERF_TARGET_ENV, None)
            else:
                os.environ[run_all.PERF_TARGET_ENV] = saved


class OverTargetBlockIsNamedTest(unittest.TestCase):
    """正控 + 反证 ①：超了有一行、没超一行也没有，而两次之间**只差门槛**。"""

    def test_the_block_gets_one_row_and_stdout_only_reports_the_count(self):
        proc = over_target()
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

        rows = perf_rows(harness.result_body(proc))
        self.assertEqual(len(rows), 1, "one over-target block gets exactly one row: %s" % rows)
        self.assertNotIn("raw", rows[0], "the row has to carry module / block / elapsed / target: %s" % rows)
        row = rows[0]
        self.assertEqual(row["module"], "test_aaa_slow")
        self.assertEqual(row["block"], run_all.WHOLE_MODULE_BLOCK)
        self.assertGreaterEqual(seconds(row["elapsed"]), 0.5,
                                "that block really slept 0.5s: %s" % row)
        self.assertEqual(row["target"], "0.1s")
        self.assertEqual(row["rc"], "0")
        self.assertEqual(row["cases"], "1")
        #   一行就能定位：它长在**自己那个模块**那一段里，紧跟它自己的 [BLOCK] 行 ——
        #   那一行说「它花了多久」，这一行说「它超了没有」，两块挨着才读得出「超的是哪一块」。
        body = harness.result_body(proc)
        at = body.index("[PERF] module=test_aaa_slow")
        self.assertLess(body.index("[MODULE] module=test_aaa_slow"), at)
        self.assertLess(body.index("[BLOCK] module=test_aaa_slow"), at, body)
        self.assertNotIn("[PERF]", harness.module_text(body, "test_aaa_slow"),
                         "it is a row of its own, not part of the module transcript")

        #   stdout：只报数量，**不报明细**，也不新增行。
        self.assertNotIn("[PERF]", proc.stdout,
                         "the per-block detail must not go to stdout: %s" % proc.stdout)
        info = info_lines(proc)
        self.assertEqual(len(info), 1, info)
        self.assertRegex(info[0], r" perf=1$", "the count is the tail of the existing [INFO] line: %r" % info[0])

        #   机器可读的那一份：同一个记录器产出的 kind:"perf"，字段与那一行对称。
        records = [record for record in jsonl_records(proc) if record["kind"] == "perf"]
        self.assertEqual(len(records), 1, records)
        record = records[0]
        self.assertEqual((record["module"], record["block"], str(record["rc"]), record["cases"]),
                         (row["module"], row["block"], row["rc"], int(row["cases"])),
                         "the jsonl perf record has to be the same row the text file carries")
        self.assertAlmostEqual(record["target"], seconds(row["target"]), places=6)
        self.assertAlmostEqual(record["elapsed"], seconds(row["elapsed"]), delta=0.05,
                               msg="the text row rounds to 0.1s, the jsonl keeps the real number")

    def test_the_very_same_blocks_below_the_target_produce_no_row_at_all(self):
        """反证 ①：门槛放回默认 ⇒ 同一个块、同一份模块源码，一行 [PERF] 都没有、计数 0。"""
        proc = below_target()
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(perf_rows(harness.result_body(proc)), [],
                         "this run is green with the same blocks: the channel is not always on")
        self.assertRegex(info_lines(proc)[0], r" perf=0$")
        #   正控臂的前置条件：这一份真的只差门槛（块照跑、判决照旧）。
        self.assertIn("passed 1", harness.result_line(proc))
        self.assertIn("[BLOCK] module=test_aaa_slow", harness.result_body(proc))

    def test_a_perf_row_is_a_hint_and_touches_no_verdict(self):
        """它是提示：退出码、五个计数、那行汇总都不许因为它动。"""
        proc = over_target()
        body = harness.result_body(proc)
        self.assertEqual(harness.result_line(proc),
                         harness.result_line(below_target()),
                         "the summary line must not carry the perf count: %r"
                         % harness.result_line(proc))
        self.assertNotIn("perf", harness.result_line(proc),
                         "[RESULT] must stay byte-for-byte the parallel-degree-independent line")
        counts = harness.result_line(proc)
        self.assertIn("passed 1", counts)
        self.assertIn("failed 0", counts)
        self.assertIn("errored 0", counts)
        self.assertIn("unknown 0", counts,
                      "no verdict moved: a hint that voids a module would show up right here")
        self.assertNotIn("[OVER-BUDGET]", body, "the cold-start budget is not this channel's business")


class BothInfoVariantsCarryTheCountTest(unittest.TestCase):
    """[INFO] 有**两个**变体，两个都要带 perf= —— 既有的断言是子串式的，漏一个不会被抓到。"""

    def test_the_count_survives_on_both_info_variants(self):
        normal = over_target()                      # -j 1，夹子没有夹（jobs == requested）
        clamped = run_once("clamped", "perf-clamp", {"test_aaa_slow.py": SLEEPING},
                           "-j", "99", env=dict(OVER_ENV))
        self.assertEqual(normal.returncode, 0, normal.stdout + normal.stderr)
        self.assertEqual(clamped.returncode, 0, clamped.stdout + clamped.stderr)
        normal_info, clamped_info = info_lines(normal)[0], info_lines(clamped)[0]
        self.assertIn("there are only 1 blocks to hand out", clamped_info,
                      "positive control: this arm really is the clamped variant: %r" % clamped_info)
        self.assertNotIn("there are only", normal_info,
                         "positive control: this arm really is the plain variant: %r" % normal_info)
        for line in (normal_info, clamped_info):
            self.assertRegex(line, r" perf=1$",
                             "both [INFO] variants carry the count: %r" % line)


class OneRowPerOverTargetBlockTest(unittest.TestCase):
    """每个超目标的块**一行**，计数数的是块、不是模块。"""

    def test_two_blocks_two_rows_and_a_count_of_two(self):
        proc = run_once("two-blocks", "perf-blocks", {"test_aaa_blocks.py": TWO_BLOCKS},
                        "-j", "2", env=dict(BELOW_ENV))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        blocks = [line for line in body.splitlines() if line.startswith("[BLOCK] ")]
        self.assertEqual(len(blocks), 2, "positive control: the fixture really has two blocks: %s" % blocks)
        rows = perf_rows(body)
        self.assertEqual(len(rows), 2, "one row per over-target block (not one per module): %s" % rows)
        self.assertEqual(sorted(row["block"] for row in rows), ["alpha", "beta"], rows)
        for row in rows:
            self.assertEqual(row["module"], "test_aaa_blocks")
            self.assertGreater(seconds(row["elapsed"]), seconds(row["target"]), row)
        self.assertRegex(info_lines(proc)[0], r" perf=2$",
                         "the count on stdout is a count of blocks: %r" % info_lines(proc)[0])


class TheConclusionDoesNotDependOnItTest(unittest.TestCase):
    """反证 ② / ③ 的正控：一次出 PERF、一次不出，两次的**结论与归一化后的文件**必须逐字相同。

    这一族与 tests/test_run_all_parallel.py 那条同形（那边用 -j 造差别，这里用**负载**造
    差别）：差别来自哪里不要紧，要紧的是「结论与那个会浮动的量无关」。
    """

    def test_two_loads_of_the_same_cases_reach_the_same_conclusion(self):
        over, below = over_target(), below_target()
        self.assertEqual(over.returncode, below.returncode)
        self.assertEqual(harness.result_line(over), harness.result_line(below),
                         "the summary line must not carry anything that floats with the load")
        self.assertEqual(harness.normalise(harness.result_body(over)),
                         harness.normalise(harness.result_body(below)),
                         "apart from the header, the [PERF] rows and the elapsed fields, the two"
                         " result files have to be equivalent: [PERF] is exempt in normalise()"
                         " because **whether it is there at all** depends on the load")


if __name__ == "__main__":
    unittest.main(verbosity=2)
