#!/usr/bin/env python3
# SELF-TEST-MODULE: tests/run_all.py -- the PERF channel
"""PERF 通道与它的两个生产者：**超目标时长的块**（票 06）与**整趟的工作量**（本票）。

块那一行量的是**尾巴**（哪一块超了门槛，于是该拆 / 该搬）；整跑那一行量的是**总量**（这一趟一共
多少块、多少工作量，除以并行度之后墙钟至少是多少）。两件事分开说，是因为快档的墙钟通常被总量顶住：
把一块 76 s 的块搬去全量档，省的其实只有 76 / j 秒 —— 只看尾巴那一行，这个数读不出来。


这条通道是**提示**，不是判据：它不改退出码、不改判决、不改冷启预算，也没有任何模块能静音。
所以这一族盯的是三件东西 —— 明细与数量的**分工**（结果文件一行 / stdout 一个数）、门槛的
**来源**（一份按档的具名声明 + 一个与 MMDM_TEST_STALL_TIMEOUT 同类的覆盖口子，这一档的生效值
回显在头部与每条 [PERF] 行上）、以及**它不参与判决**。

正控 + 反证（原始输出都贴在票 06 票面）：

  * 正控：假仓库里一个块睡过（被覆盖口子调小的）目标 ⇒ 结果文件里一行 [PERF]、[INFO] 上
    perf=1、rc=0、判决全绿；
  * 反证 ①：**同一份模块源码、同一条命令行**，只把门槛放回默认值 ⇒ 一行 [PERF] 都没有、perf=0
    （它不是恒亮；那一行的有无由门槛决定）；
  * 反证 ②：把 PERF 接到判决上 / 把计数塞进 [RESULT] ⇒ 正控与「结论不随浮动变」那两条红；
  * 反证 ③：把 [PERF] 从 normalise() 的剔除名单里去掉 ⇒ 两次运行（一次出、一次不出）的对比红。

代价：四份假仓库的整跑，每份一秒级（**没有一条真的睡到这一档的目标**：门槛是用覆盖口子
调小的）。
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

#: 一条 [PERF] 行的形状：模块 / 块名 / 本块耗时 / 生效目标 / rc / 用例数 +「它是提示」那句，
#: 以及在生效值被环境口子改过时点名那个口子的从句（没被改过时它不出现）。
#: **一行就要能定位** —— 少一格（目标值、用例数）这条正则就匹配不上。
PERF_ROW = re.compile(r"^\[PERF\] module=(?P<module>\S+) block=(?P<block>\S+) elapsed=(?P<elapsed>\S+) "
                      r"target=(?P<target>\S+) rc=(?P<rc>\S+) cases=(?P<cases>\d+) "
                      r"\(a hint, not a verdict(?P<overridden>; target overridden by \$\S+)?\)$")

#: **整跑那一行**的形状（[PERF] 的第二个生产者）：工作量 / 块数 / 除以并行度之后的下限 +「它是提示」那句。
#: 它与块那一行共用同一个标记，靠字段分清彼此（这一行没有 module=，块那一行没有 work=）。
PERF_RUN_ROW = re.compile(r"^\[PERF\] run work=(?P<work>\S+) blocks=(?P<blocks>\d+) floor=(?P<floor>\S+) "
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


def perf_lines(body):
    """结果文件里每一行 [PERF] -> [(形状, 字段)]，形状是 "block" / "run" / "raw"。

    "raw" = 两种形状都不是：判据照样把它给出来，好让红里点名它长什么样（静默丢掉一条写坏的行，
    正是这条通道最坏的坏法）。
    """
    rows = []
    for line in body.splitlines():
        if not line.startswith("[PERF] "):
            continue
        for shape, regex in (("block", PERF_ROW), ("run", PERF_RUN_ROW)):
            match = regex.match(line)
            if match:
                rows.append((shape, match.groupdict()))
                break
        else:
            rows.append(("raw", {"raw": line}))
    return rows


def perf_rows(body):
    """**块那一行**里超目标的那些（整跑那一行与写坏的行都不在这里）。"""
    return [fields for shape, fields in perf_lines(body) if shape == "block"]


def work_rows(body):
    """整跑那一行（每一趟恰好一行）。"""
    return [fields for shape, fields in perf_lines(body) if shape == "run"]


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
    """门槛住在 runner 的一份**按档**声明里，这一档的**生效值**回显在结果文件头。

    期望值来自 runner 自己那份声明（不是这里抄一份）：改了声明、忘了改这个判据，判据会红。
    """

    def test_the_target_is_a_named_constant_and_both_arms_echo_the_effective_value(self):
        self.assertEqual(set(run_all.PERF_TARGETS_BY_TIER), set(run_all.TIERS),
                         "every tier declares its own target: a tier without one would have to guess")
        for tier, seconds in run_all.PERF_TARGETS_BY_TIER.items():
            self.assertIsInstance(seconds, float, "tier %s: the target is a number of seconds" % tier)
            self.assertGreater(seconds, 0.0, "tier %s: a target of zero would make every block a hint" % tier)
            self.assertEqual(run_all.perf_target(tier), seconds,
                             "asking for a tier's target has to give that tier's own number (%s)" % tier)
        self.assertEqual(run_all.PERF_TARGET_ENV, "MMDM_TEST_PERF_TARGET",
                         "the override knob has to be named like the other one (MMDM_TEST_*)")

        #   这一跑没写 --tier ⇒ 快档；头部报的必须是**这一档**那一格，不是别处抄来的一个数。
        plain_value, plain_note = header_target(harness.result_body(below_target()))
        self.assertEqual(plain_value, "%gs" % run_all.PERF_TARGETS_BY_TIER[run_all.TIER_FAST],
                         "the header has to echo the **effective** target of this tier, not a second copy of it")
        self.assertEqual(plain_note, "", "nobody overrode it => no note claims otherwise")

        over_value, over_note = header_target(harness.result_body(over_target()))
        self.assertEqual(over_value, "0.1s",
                         "the header has to echo the value the override gave, that is the point of it")
        self.assertIn(run_all.PERF_TARGET_ENV, over_note,
                      "an overridden target has to name the knob that overrode it")
        #   那条 [PERF] 行说的是同一个数，也要说清它是谁给的：读那一行的人不该以为这是这一档的数。
        over_row = perf_rows(harness.result_body(over_target()))[0]
        self.assertEqual(over_row["target"], "0.1s", over_row)
        self.assertIn(run_all.PERF_TARGET_ENV, over_row["overridden"] or "",
                      "an overridden row has to name the knob that overrode it: %r" % (over_row,))

    def test_a_broken_override_falls_back_to_the_declaration_instead_of_breaking_the_run(self):
        """提示门槛坏掉不许把整跑带崩，也绝不许悄悄变成「永不超」/「恒超」。"""
        saved = os.environ.get(run_all.PERF_TARGET_ENV)
        try:
            for broken in ("", "not-a-number", "0", "-5"):
                os.environ[run_all.PERF_TARGET_ENV] = broken
                self.assertEqual(run_all.perf_target(run_all.TIER_FAST),
                                 run_all.PERF_TARGETS_BY_TIER[run_all.TIER_FAST],
                                 "a broken value (%r) must fall back to this tier's declaration" % broken)
                self.assertIsNone(run_all.perf_target_note(),
                                  "a broken value (%r) did not take effect, so nothing may claim it did"
                                  % broken)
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
        self.assertIn(run_all.PERF_TARGET_ENV, row["overridden"] or "",
                      "that row reports a target nobody declared, so it has to say who gave it: %r" % (row,))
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

        #   机器可读的那一份：同一个记录器产出的 kind:"perf"，字段与那一行对称。**块那一行**是
        #   带 module 的那一条（另一条是整跑那一行，见 TheRunWorkRowTest）。
        records = [record for record in jsonl_records(proc) if record["kind"] == "perf"]
        self.assertEqual(len(records), 2, "one work row for the whole run + one for the block: %r" % records)
        record = [item for item in records if "module" in item][0]
        self.assertEqual(len([item for item in records if "module" not in item]), 1,
                         "and exactly one of them is the whole-run work row: %r" % records)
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


class TheRunWorkRowTest(unittest.TestCase):
    """[PERF] 的第二个生产者：整趟的**工作量**（work / blocks / floor）。

    它与块那一行是同一条**提示**通道（不改判决、不进 [RESULT]、不上 stdout），但它说的是另一件事：
    块那一行量**尾巴**（哪一块超了门槛），这一行量**总量**（这一趟一共多少工作量、除以并行度之后墙钟
    至少是多少）。所以：

      * 正控：**一块都没超目标的那一趟里它照样在**（work 就是那一块自己的耗时），而且它紧跟 [RUN]；
      * 正控：floor = work / 这一趟真的用的并行度（不是「请求的那个数」）；
      * 反证：把它接到判决上、或把那一行塞进 stdout / [RESULT] ⇒ 这一族红。
    """

    def test_the_work_row_is_there_even_when_no_block_is_over_the_target(self):
        proc = below_target()          # 门槛是默认值：块那一行一条也没有
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        self.assertEqual([shape for shape, _ in perf_lines(body)], ["run"],
                         "no block is over the target here, and the work row is still there: %r"
                         % (perf_lines(body),))
        row = work_rows(body)[0]
        block = [line for line in body.splitlines() if line.startswith("[BLOCK] ")][0]
        block_elapsed = float(re.search(r"elapsed=([\d.]+)s", block).group(1))
        #   work 读的是 [BLOCK] 行自己那笔耗时（同一份账）；-j 1 时 floor 就是 work 本身。
        self.assertEqual(row["blocks"], "1", row)
        self.assertAlmostEqual(seconds(row["work"]), block_elapsed, delta=0.05, msg=row)
        self.assertAlmostEqual(seconds(row["floor"]), seconds(row["work"]), delta=0.01,
                               msg="at -j 1 the floor is the work itself: %r" % (row,))
        #   它紧跟在 [RUN] 后面，且整份文件里只有这一行 [PERF]（块那一行如实不在）。
        shapes = [line.split("]")[0] + (" run" if line.startswith("[PERF] run ") else "")
                  for line in body.splitlines() if line.startswith(("[RUN]", "[PERF] "))]
        self.assertEqual(shapes, ["[RUN", "[PERF run"], shapes)
        #   stdout 不许多一行、[RESULT] 不许带上它。
        self.assertNotIn("[PERF]", proc.stdout,
                         "the work row must not go to stdout: %s" % proc.stdout)
        self.assertNotIn("work=", harness.result_line(proc),
                         "[RESULT] must stay byte-for-byte the parallelism-independent line: %r"
                         % harness.result_line(proc))

    def test_the_floor_divides_the_work_by_the_jobs_the_run_really_used(self):
        repo = harness.make_repo("work-floor", {"test_aaa_one.py": harness.trivial_module(cases=1),
                                                "test_aaa_two.py": harness.trivial_module(cases=1)})
        proc = harness.run(repo, "-j", "2")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        row = work_rows(body)[0]
        self.assertEqual(row["blocks"], "2", "two undeclared modules = two blocks: %r" % (row,))
        self.assertIn("jobs = 2 ", body,
                      "positive control: this arm really used two slots (the divisor lives in the header):"
                      " %r" % body[:400])
        #   那个除法判在**机读**那一份上（人读那份把耗时印成 0.1 s 一格，与 [BLOCK] 行同一个口径；
        #   这里整除出来的小数目在半秒量级上会被那一格吃掉）。
        work_row = [record for record in jsonl_records(proc)
                    if record["kind"] == "perf" and "module" not in record]
        self.assertEqual(len(work_row), 1, work_row)
        self.assertEqual(work_row[0]["blocks"], 2, work_row)
        #   比到**读数自己的精度**（那一行两格都是千分之一秒就截断）：拿截断后的 work 去除，
        #   商与直接除原始值差不过那一格的半个量子，追到 1e-6 就是追到了读数里不存在的位。
        self.assertAlmostEqual(work_row[0]["floor"], work_row[0]["work"] / 2.0, delta=0.001 + 1e-9,
                               msg="floor = work / jobs (to the reading's own 1e-3 grid): %r"
                               % (work_row[0],))
        self.assertAlmostEqual(seconds(row["work"]), work_row[0]["work"], delta=0.05,
                               msg="the text row and the jsonl record are the same reading: %r / %r"
                               % (row, work_row[0]))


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
