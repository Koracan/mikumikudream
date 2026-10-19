#!/usr/bin/env python3
# SELF-TEST-MODULE: tests/run_all.py -- the PERF channel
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

# 覆盖口子与它的名字都从源码里拿，这里不手抄一份
OVER_ENV = {run_all.PERF_TARGET_ENV: "0.1"}
BELOW_ENV = {run_all.PERF_TARGET_ENV: "0.001"}

PERF_ROW = re.compile(r"^\[PERF\] module=(?P<module>\S+) block=(?P<block>\S+) elapsed=(?P<elapsed>\S+) "
                      r"target=(?P<target>\S+) rc=(?P<rc>\S+) cases=(?P<cases>\d+) "
                      r"\(a hint, not a verdict(?P<overridden>; target overridden by \$\S+)?\)$")

PERF_RUN_ROW = re.compile(r"^\[PERF\] run work=(?P<work>\S+) blocks=(?P<blocks>\d+) floor=(?P<floor>\S+) "
                          r"\(a hint, not a verdict\)$")

HEADER_TARGET = re.compile(r"(?m)^perf-target = (?P<value>\S+)(?P<note> \(.*\))?$")

SLEEPING = harness.trivial_module(cases=1, sleep=0.5)

TWO_BLOCKS = harness.blocked_module(
    blocks=(("alpha", "this case only reads one table; its product path is its own"
                      " and it shares no mutable state", 0),
            ("beta", "this case only writes its own product; the two paths do not intersect"
                     " and they share no mutable state", 1)),
    cases=2)

_RUNS = {}


def run_once(key, repo_name, modules, *args, **kwargs):
    if key not in _RUNS:
        repo = harness.make_repo(repo_name, modules)
        _RUNS[key] = harness.run(repo, *args, **kwargs)
    return _RUNS[key]


def over_target():
    return run_once("over", "perf-over", {"test_aaa_slow.py": SLEEPING},
                    "-j", "1", env=dict(OVER_ENV))


def below_target():
    return run_once("below", "perf-under", {"test_aaa_slow.py": SLEEPING}, "-j", "1")


def perf_lines(body):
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
    return [fields for shape, fields in perf_lines(body) if shape == "block"]


def work_rows(body):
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

        plain_value, plain_note = header_target(harness.result_body(below_target()))
        self.assertEqual(plain_value, "%gs" % run_all.PERF_TARGETS_BY_TIER[run_all.TIER_FAST],
                         "the header has to echo the **effective** target of this tier, not a second copy of it")
        self.assertEqual(plain_note, "", "nobody overrode it => no note claims otherwise")

        over_value, over_note = header_target(harness.result_body(over_target()))
        self.assertEqual(over_value, "0.1s",
                         "the header has to echo the value the override gave, that is the point of it")
        self.assertIn(run_all.PERF_TARGET_ENV, over_note,
                      "an overridden target has to name the knob that overrode it")
        over_row = perf_rows(harness.result_body(over_target()))[0]
        self.assertEqual(over_row["target"], "0.1s", over_row)
        self.assertIn(run_all.PERF_TARGET_ENV, over_row["overridden"] or "",
                      "an overridden row has to name the knob that overrode it: %r" % (over_row,))

    def test_a_broken_override_falls_back_to_the_declaration_instead_of_breaking_the_run(self):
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
        body = harness.result_body(proc)
        at = body.index("[PERF] module=test_aaa_slow")
        self.assertLess(body.index("[MODULE] module=test_aaa_slow"), at)
        self.assertLess(body.index("[BLOCK] module=test_aaa_slow"), at, body)
        self.assertNotIn("[PERF]", harness.module_text(body, "test_aaa_slow"),
                         "it is a row of its own, not part of the module transcript")

        self.assertNotIn("[PERF]", proc.stdout,
                         "the per-block detail must not go to stdout: %s" % proc.stdout)
        info = info_lines(proc)
        self.assertEqual(len(info), 1, info)
        self.assertRegex(info[0], r" perf=1$", "the count is the tail of the existing [INFO] line: %r" % info[0])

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
        proc = below_target()
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(perf_rows(harness.result_body(proc)), [],
                         "this run is green with the same blocks: the channel is not always on")
        self.assertRegex(info_lines(proc)[0], r" perf=0$")
        self.assertIn("passed 1", harness.result_line(proc))
        self.assertIn("[BLOCK] module=test_aaa_slow", harness.result_body(proc))

    def test_a_perf_row_is_a_hint_and_touches_no_verdict(self):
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

    def test_the_count_survives_on_both_info_variants(self):
        normal = over_target()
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

    def test_the_work_row_is_there_even_when_no_block_is_over_the_target(self):
        proc = below_target()
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        self.assertEqual([shape for shape, _ in perf_lines(body)], ["run"],
                         "no block is over the target here, and the work row is still there: %r"
                         % (perf_lines(body),))
        row = work_rows(body)[0]
        block = [line for line in body.splitlines() if line.startswith("[BLOCK] ")][0]
        block_elapsed = float(re.search(r"elapsed=([\d.]+)s", block).group(1))
        self.assertEqual(row["blocks"], "1", row)
        self.assertAlmostEqual(seconds(row["work"]), block_elapsed, delta=0.05, msg=row)
        self.assertAlmostEqual(seconds(row["floor"]), seconds(row["work"]), delta=0.01,
                               msg="at -j 1 the floor is the work itself: %r" % (row,))
        shapes = [line.split("]")[0] + (" run" if line.startswith("[PERF] run ") else "")
                  for line in body.splitlines() if line.startswith(("[RUN]", "[PERF] "))]
        self.assertEqual(shapes, ["[RUN", "[PERF run"], shapes)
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
        work_row = [record for record in jsonl_records(proc)
                    if record["kind"] == "perf" and "module" not in record]
        self.assertEqual(len(work_row), 1, work_row)
        self.assertEqual(work_row[0]["blocks"], 2, work_row)
        self.assertAlmostEqual(work_row[0]["floor"], work_row[0]["work"] / 2.0, delta=0.001 + 1e-9,
                               msg="floor = work / jobs (to the reading's own 1e-3 grid): %r"
                               % (work_row[0],))
        self.assertAlmostEqual(seconds(row["work"]), work_row[0]["work"], delta=0.05,
                               msg="the text row and the jsonl record are the same reading: %r / %r"
                               % (row, work_row[0]))


class TheConclusionDoesNotDependOnItTest(unittest.TestCase):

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
