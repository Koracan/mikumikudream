#!/usr/bin/env python3
# SELF-TEST-MODULE: tests/run_all.py -- the block mechanism (ADR-0027) and its adversarial half
"""原来这里在 stdout 上逐字找 runner 的几句解释（stall / mismatch / 多跑了别人的一条），
现在同一件事读读数里的 kind=case 记录：status=unknown，reason 是 runner 自己搬进去的那句话；
只在 stdout 上出现、读数没搬的命名（跨块预算那一句）不再判。若哪天这些理由只在 stdout 上有，先让 runner 搬进 reason 再重新立。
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
from run_all import block  # noqa: E402

GOOD_BLOCKS = (("alpha", "these cases only read the argv name table; their product paths do not"
                       " intersect and they share no mutable state", 0, 1),
               ("beta", "this case runs the entry once; its product path is its own and it touches"
                       " no mutable state the other block touches", 2))

UNDECLARED_REASON = re.compile(r"^\[UNDECLARED\]   (?P<problem>.+)$", re.M)
UNKNOWN_LINE = re.compile(r"^\[UNKNOWN\] (?P<case>\S+) \(whole module\): (?P<why>.*)$", re.M)
UNKNOWN_BLOCK = re.compile(r"^\[UNKNOWN\]   (?P<case>\S+): (?P<why>.*)$", re.M)
DRIFT_BLOCK = re.compile(r"^\[DRIFT\]   (?P<case>\S+): (?P<why>.*)$", re.M)
OVER_BUDGET_REASON = re.compile(r"^\[OVER-BUDGET\]   (?P<name>\S+) started (?P<cold>\d+) windows"
                                r" \(budget (?P<budget>\d+)\)", re.M)
BLOCK_ROW = re.compile(r"^\[BLOCK\] module=(?P<module>\S+) block=(?P<block>\S+) pid=(?P<pid>\S+) "
                       r"rc=(?P<rc>\S+) elapsed=(?P<elapsed>\S+) cases=(?P<cases>\d+)$")
MODULE_ROW = re.compile(r"^\[MODULE\] module=(?P<module>\S+) cases=(?P<cases>\d+) "
                        r"blocks=(?P<blocks>\d+) window_cold_starts=(?P<cold>\d+) "
                        r"window_cold_start_budget=(?P<budget>\S+)$")
DEATH_ROW = re.compile(r"^\[BLOCK-DEATH\] module=(?P<module>\S+) block=(?P<block>\S+) rc=(?P<rc>\S+) "
                       r"died_on=(?P<died_on>\S+) output=(?P<output>.*) transcript=(?P<transcript>.*)$",
                       re.M)


def block_rows(body, module=None):
    rows = [BLOCK_ROW.match(line) for line in body.splitlines() if line.startswith("[BLOCK] ")]
    rows = [row.groupdict() for row in rows if row is not None]
    return [row for row in rows if module is None or row["module"] == module]


def module_rows(body):
    return [MODULE_ROW.match(line).groupdict() for line in body.splitlines()
            if line.startswith("[MODULE] ") and MODULE_ROW.match(line)]


def names_of(rows):
    return [row["block"] for row in rows]


DECLARING_MODULE = "test_87_gui_entries"
PLAIN_MODULE = "test_01_cli"


class TheScanIsGatedOnTheBytesTest(unittest.TestCase):

    def counts_during(self, name):
        import ast
        import tokenize
        calls = {"parse": 0, "tokenize": 0}
        real_parse, real_tokens = ast.parse, tokenize.generate_tokens

        def counting_parse(*args, **kwargs):
            calls["parse"] += 1
            return real_parse(*args, **kwargs)

        def counting_tokens(*args, **kwargs):
            calls["tokenize"] += 1
            return real_tokens(*args, **kwargs)

        ast.parse = counting_parse
        tokenize.generate_tokens = counting_tokens
        try:
            run_all.declaration_scan(name)
        finally:
            ast.parse = real_parse
            tokenize.generate_tokens = real_tokens
        return calls["parse"], calls["tokenize"]

    def test_a_module_that_cannot_declare_is_never_parsed(self):
        plain = self.counts_during(PLAIN_MODULE)
        self.assertEqual(plain, (0, 0),
                         "%s carries neither half's literal, so neither half may be looked for: %r"
                         % (PLAIN_MODULE, plain))
        declaring = self.counts_during(DECLARING_MODULE)
        self.assertEqual(declaring[0] > 0 and declaring[1] > 0, True,
                         "%s really declares blocks: both halves have to be asked (ast.parse, tokenize)"
                         " -> %r" % (DECLARING_MODULE, declaring))
        self.assertEqual(run_all.declaration_scan(PLAIN_MODULE),
                         {"marker": False, "function": False, "where": None})
        self.assertTrue(run_all.declaration_scan(DECLARING_MODULE)["marker"])

    def test_the_gate_admits_but_never_answers(self):
        for raw, why in ((b"# BLOCK-MODULE: block_partition\n", "the marker alone"),
                         (b"def block_partition():\n    return ()\n", "the function alone")):
            self.assertTrue(run_all.declaration_candidates(raw),
                            "the gate has to admit a source that carries %s" % why)
        text = 'NOTE = "BLOCK-MODULE: block_partition"\n' + "class ProbeTest:\n    pass\n"
        self.assertTrue(run_all.declaration_candidates(text.encode("utf-8")),
                        "the gate is admission only: a mention inside a string is admitted")
        self.assertIsNone(run_all.marker_comment_line(text),
                          "a mention inside a string is not a marker: %r" % text)
        self.assertIsNone(run_all.declared_function_line(text),
                          "a mention inside a string is not a declaration function: %r" % text)

    def test_no_module_that_carries_a_half_is_filtered_out(self):
        names = run_all.module_names("test_*.py")
        self.assertGreater(len(names), 100, "positive control: this really is the whole test tree: %d" % len(names))
        carriers = []
        for name in names:
            with open(os.path.join(HERE, name + ".py"), "rb") as handle:
                raw = handle.read()
            text = raw.decode("utf-8")
            has_half = (run_all.marker_comment_line(text) is not None
                        or run_all.declared_function_line(text) is not None)
            if not has_half:
                continue
            carriers.append(name)
            self.assertTrue(run_all.declaration_candidates(raw),
                            "%s really carries a half of the declaration, so the gate has to admit it"
                            % name)
        self.assertIn(DECLARING_MODULE, carriers,
                      "positive control: the module the other arms point at is one of the carriers: %r"
                      % carriers)


class DeclarationShapeTest(unittest.TestCase):

    def test_a_declared_module_runs_one_process_per_block_with_its_own_pid(self):
        module = harness.blocked_module(
            blocks=GOOD_BLOCKS, cases=3, pid=True,
            declaration=["return (",
                         "        block('alpha', 'these cases only read the argv name table; their"
                         " product paths do not intersect and they share no mutable state',"
                         " ProbeTest.test_case_0, ProbeTest.test_case_1, ProbeTest.test_prints_its_pid),",
                         "        block('beta', 'this case runs the entry once; its product path is its"
                         " own and it touches no mutable state the other block touches',"
                         " ProbeTest.test_case_2),",
                         "    )"])
        repo = harness.make_repo("shape", {"test_aaa_blocks.py": module})
        proc = harness.run(repo, "-j", "4")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        rows = block_rows(body, "test_aaa_blocks")
        self.assertEqual(names_of(rows), ["alpha", "beta"], rows)
        self.assertEqual([row["cases"] for row in rows], ["3", "1"], rows)
        self.assertEqual(len({row["pid"] for row in rows}), 2,
                         "one block, one process: the two pids must differ %s" % rows)
        self.assertEqual([row["rc"] for row in rows], ["0", "0"], rows)
        self.assertTrue(all(row["elapsed"].endswith("s") for row in rows), rows)
        cases = [line for line in body.splitlines() if line.startswith("[CASE] ")]
        self.assertEqual(len(cases), 4, "3 declared cases + the pid probe: %s" % cases)
        self.assertEqual(harness.result_line(proc).count("passed 4"), 1, harness.result_line(proc))
        parts = re.split(r"(?m)^-+ test_aaa_blocks / ", harness.module_text(body, "test_aaa_blocks"))
        self.assertIn("[PID]", parts[1])
        self.assertNotIn("[PID]", parts[2], "the other block must not have run it: %s" % parts[2])


    def test_the_module_row_carries_the_block_count_and_no_elapsed(self):
        repo = harness.make_repo("shape-module-row", {
            "test_aaa_blocks.py": harness.blocked_module(blocks=GOOD_BLOCKS, cases=3)})
        proc = harness.run(repo, "-j", "4")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        rows = module_rows(harness.result_body(proc))
        self.assertEqual([row["blocks"] for row in rows], ["2"], rows)
        self.assertEqual([row["cases"] for row in rows], ["3"], rows)
        self.assertNotRegex(harness.result_body(proc), r"(?m)^\[MODULE\] .*elapsed=",
                            "the module row must not carry an elapsed any more")

    def test_an_undeclared_module_is_still_exactly_one_process(self):
        modules = {"test_aaa_%s.py" % tag: harness.trivial_module(cases=2)
                   for tag in ("one", "two")}
        repo = harness.make_repo("shape-undeclared", modules)
        proc = harness.run(repo, "-j", "4")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        rows = block_rows(body)
        self.assertEqual(len(rows), 2, "two undeclared modules = two blocks, not four: %s" % rows)
        self.assertEqual(names_of(rows), ["whole-module", "whole-module"], rows)
        self.assertEqual(len({row["pid"] for row in rows}), 2, rows)
        self.assertNotIn("BLOCK-MODULE", harness.module_text(body, "test_aaa_one"),
                         "a module that declares nothing must not grow a marker")

    def test_the_runner_holds_no_roster_of_declaring_modules(self):
        source = "\n".join(harness.runner_family_texts().values())
        self.assertNotIn("BLOCKS_BY_MODULE", source)
        for table in ("DECLARED_BLOCK_MODULES", "BLOCK_PARTITIONS", "BLOCKS_BY_MODULE"):
            self.assertNotRegex(source, r"(?m)^%s = \{" % table,
                                "the runner must not carry a block roster: %s" % table)
        broken = source.replace("BLOCK_MODULE_MARK = \"BLOCK-MODULE:\"",
                                "BLOCKS_BY_MODULE = {\"test_aaa_blocks\": 2}", 1)
        self.assertIn("BLOCKS_BY_MODULE", broken, "positive control: the patch really landed")
        self.assertNotEqual(source, broken)


class ParentValidatesThePartitionTest(unittest.TestCase):

    def assert_undeclared(self, proc, needle, body=None):
        body = body if body is not None else harness.result_body(proc)
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_NO_VERDICT,
                         "a broken declaration has to make the run **undetermined** (its own code, not"
                         " the product-red one):\n%s" % (proc.stdout + proc.stderr))
        self.assertIn("verdict = no-verdict", body, body[:2000])
        named = UNDECLARED_REASON.findall(body)
        self.assertTrue(named, "the result file must name the broken declaration:\n%s" % body)
        joined = " ".join(named)
        self.assertIn(needle, joined,
                      "it must name **which** rule was broken (%r):\n%s" % (needle, joined))
        self.assertRegex(harness.result_line(proc), r"unknown [1-9]",
                         "the module has to be recorded as undetermined: %s"
                         % harness.result_line(proc))
        self.assertIn("[UNDECLARED]", body,
                      "the file has to mark the module as undeclared:\n%s" % body)
        return body


    PROCESS_IN_DECLARATION = [
        "import subprocess",
        "import sys",
        "def block_partition():",
        "    #   反证臂：声明函数里**起一个进程**。",
        "    subprocess.run([sys.executable, '-c', 'pass'])",
        "    return (block('only', 'product path of its own, no shared mutable state',",
        "                ProbeTest.test_case_0),)",
    ]

    WRITE_IN_DECLARATION = [
        "def block_partition():",
        "    #   反证臂：声明函数里**写一个文件**。",
        "    open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'declared-here.txt'), 'w')",
        "    return (block('only', 'product path of its own, no shared mutable state',",
        "                ProbeTest.test_case_0),)",
    ]

    def assert_impure(self, tag, declaration, needle):
        module = harness.blocked_module(blocks=(("only", "product path of its own", 0),),
                                        cases=1, declaration=declaration, whole=True)
        repo = harness.make_repo("impure-" + tag, {"test_aaa_blocks.py": module})
        proc = harness.run(repo, "-j", "1")
        body = self.assert_undeclared(proc, needle)
        self.assertIn("a declaration has to be pure", body,
                      "it must say **why** purity is required (it runs in the planning phase):\n%s" % body)
        return body

    def test_a_declaration_that_starts_a_process_is_red_and_named(self):
        body = self.assert_impure("process", self.PROCESS_IN_DECLARATION, "started a process")
        self.assertRegex(body, r"(?m)^\[UNDECLARED\]   test_aaa_blocks: its block_partition\(\) started"
                               r" a process", body)

    def test_a_declaration_that_writes_a_file_is_red_and_named(self):
        body = self.assert_impure("write", self.WRITE_IN_DECLARATION, "opened")
        self.assertRegex(body, r"(?m)^\[UNDECLARED\]   test_aaa_blocks: its block_partition\(\) opened"
                               r" .*declared-here\.txt", body)

    def test_the_purity_watch_is_on_the_real_seams_and_not_on_a_convention(self):
        watch = run_all.DeclarationWatch()
        self.assertEqual(watch.notes(), [], "before install() it must not notice anything")
        watch.install()
        try:
            subprocess.run([sys.executable, "-c", "pass"], capture_output=True)
            notes = watch.notes()
        finally:
            watch.uninstall()
        self.assertTrue(any("started a process" in note for note in notes),
                        "a process launch has to be noticed on the real seam: %s" % notes)
        self.assertEqual(watch.notes(), notes, "and uninstall() must leave the notes alone")
        self.assertIs(subprocess.Popen, run_all.subprocess.Popen,
                      "uninstall() has to put the real Popen back, not a copy")

    def test_a_declaration_that_only_reads_is_still_green(self):
        module = harness.blocked_module(
            blocks=GOOD_BLOCKS, cases=3,
            head="def read_a_file_for_reading():\n"
                 "    import os\n"
                 "    here = os.path.dirname(os.path.abspath(__file__))\n"
                 "    return open(os.path.join(here, 'run_all.py'), 'r').read()")
        module = module.replace("def block_partition():",
                                "def block_partition():\n    read_a_file_for_reading()", 1)
        repo = harness.make_repo("reads-only", {"test_aaa_blocks.py": module})
        proc = harness.run(repo, "-j", "1")
        self.assertEqual(proc.returncode, 0, "reading is not pollution:\n%s" % (proc.stdout + proc.stderr))
        self.assertNotIn("[UNDECLARED]", harness.result_body(proc))


    def test_a_marker_without_a_declaration_function_is_red_and_named(self):
        module = harness.blocked_module(blocks=GOOD_BLOCKS, cases=3,
                                        declaration=["raise AssertionError('never reached')"])
        module = module.replace("def block_partition():", "def block_something_else():")
        self.assertIn("def block_something_else():", module,
                      "positive control: the patch really renamed the declaration function")
        repo = harness.make_repo("no-function", {"test_aaa_blocks.py": module})
        proc = harness.run(repo, "-j", "1")
        body = self.assert_undeclared(proc, "there is no block_partition() to ask")
        self.assertIn("test_aaa_blocks", body)
        self.assertEqual(harness.result_line(proc).count("passed 0"), 1,
                         "the module runs as one block and its verdict is void: %s"
                         % harness.result_line(proc))


    def test_a_declaration_function_without_a_marker_is_red_and_named(self):
        module = harness.blocked_module(blocks=GOOD_BLOCKS, cases=3, mark=False)
        repo = harness.make_repo("no-marker", {"test_aaa_blocks.py": module})
        proc = harness.run(repo, "-j", "1")
        self.assert_undeclared(proc, "carries no BLOCK-MODULE: marker")


    def test_a_partition_that_leaves_a_case_out_is_red_and_names_that_case(self):
        module = harness.blocked_module(blocks=GOOD_BLOCKS, cases=3)
        module = module.replace("ProbeTest.test_case_0, ProbeTest.test_case_1)",
                                "ProbeTest.test_case_0)", 1)
        self.assertNotIn("ProbeTest.test_case_0, ProbeTest.test_case_1)", module,
                         "positive control: the patch really removed the case from the block")
        repo = harness.make_repo("incomplete", {"test_aaa_blocks.py": module})
        proc = harness.run(repo, "-j", "1")
        self.assert_undeclared(proc, "no block holds")
        body = harness.result_body(proc)
        self.assertRegex(body, r"(?m)^\[UNDECLARED\]   test_aaa_blocks: no block holds "
                               r"test_aaa_blocks\.ProbeTest\.test_case_1",
                         "it must name the exact case that no block holds:\n%s" % body)


    def test_a_case_in_two_blocks_is_red_and_names_both_blocks(self):
        module = harness.blocked_module(blocks=GOOD_BLOCKS, cases=3)
        module = module.replace("ProbeTest.test_case_2)", "ProbeTest.test_case_0)", 1)
        self.assertIn("ProbeTest.test_case_0)", module,
                      "positive control: the patch really duplicated the case")
        repo = harness.make_repo("overlap", {"test_aaa_blocks.py": module})
        proc = harness.run(repo, "-j", "1")
        body = self.assert_undeclared(proc, "blocks have to be pairwise disjoint")
        self.assertRegex(body, r"(?m)^\[UNDECLARED\]   test_aaa_blocks: "
                               r"test_aaa_blocks\.ProbeTest\.test_case_0 is in block 'alpha' and in"
                               r" block 'beta'", body)

    def test_a_block_that_names_a_case_which_does_not_exist_is_red_and_named(self):
        module = harness.blocked_module(blocks=GOOD_BLOCKS, cases=3)
        module = module.replace("ProbeTest.test_case_2)", "ProbeTest.test_case_9)", 1)
        self.assertIn("ProbeTest.test_case_9)", module,
                      "positive control: the patch really named a case that is not there")
        repo = harness.make_repo("phantom", {"test_aaa_blocks.py": module})
        proc = harness.run(repo, "-j", "1")
        body = self.assert_undeclared(proc, "test_case_9")
        self.assertRegex(body, r"(?m)^\[UNDECLARED\]   test_aaa_blocks: .*test_case_9", body)

    def test_a_block_that_names_something_which_is_not_a_case_at_all_is_red_and_named(self):
        module = harness.blocked_module(
            blocks=GOOD_BLOCKS, cases=3,
            head="def helper_that_is_not_a_case():\n    return None")
        module = module.replace("ProbeTest.test_case_2)", "helper_that_is_not_a_case)", 1)
        self.assertIn("helper_that_is_not_a_case)", module,
                      "positive control: the patch really named something that is not a case")
        repo = harness.make_repo("not-a-case", {"test_aaa_blocks.py": module})
        proc = harness.run(repo, "-j", "1")
        body = self.assert_undeclared(proc, "does not resolve")
        self.assertRegex(body, r"(?m)^\[UNDECLARED\]   test_aaa_blocks: block 'beta': its member"
                               r" helper_that_is_not_a_case does not resolve", body)
        self.assertIn("a block member has to be a method object of a test class", body)

    def test_a_block_that_writes_a_case_name_as_a_string_is_named_not_accepted(self):
        module = harness.blocked_module(blocks=GOOD_BLOCKS, cases=3)
        module = module.replace("ProbeTest.test_case_2)",
                                "__name__ and 'test_case_2' or ProbeTest.test_case_2)", 1)
        self.assertIn("'test_case_2' or ProbeTest.test_case_2)", module,
                      "positive control: the patch really replaced the reference with a string")
        compile(module, "test_aaa_blocks.py", "exec")
        repo = harness.make_repo("string-roster", {"test_aaa_blocks.py": module})
        proc = harness.run(repo, "-j", "1")
        self.assert_undeclared(proc, "is not a method object reference")

    def test_a_block_without_a_reason_is_red_and_named(self):
        module = harness.blocked_module(blocks=GOOD_BLOCKS, cases=3)
        module = re.sub(r"block\('alpha', '[^']*'", "block('alpha', '   '", module, count=1)
        repo = harness.make_repo("no-reason", {"test_aaa_blocks.py": module})
        proc = harness.run(repo, "-j", "1")
        self.assert_undeclared(proc, "its reason is empty")

    def test_two_blocks_with_the_same_name_are_red_and_named(self):
        module = harness.blocked_module(blocks=GOOD_BLOCKS, cases=3)
        module = module.replace("block('beta',", "block('alpha',", 1)
        repo = harness.make_repo("dup-name", {"test_aaa_blocks.py": module})
        proc = harness.run(repo, "-j", "1")
        self.assert_undeclared(proc, "that block name is used twice")


ALIVE_MODULE_HEAD = '''import os
import unittest

from run_all import block

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ALIVE = os.path.join(REPO, "alive")


def wait_for(path):
    """等一个**可判事件**：伙伴那一块自己写下的那个文件出现。

    不设界、不取时间、也不睡：真串行起来的时候这一等由 runner 那道**停滞检测**收走（整跑里唯一那道界）。
    """
    while not os.path.isfile(path):
        pass


def bump(mine, partner):
    """把「我这一块和伙伴那一块**同时活着**」这件事按构造开出来，数出来的两个数是确定的。

    两块各写自己的标记 -> 各等对方的标记 -> 各数一次 -> 各写一个「数过了」-> 等对方那个。谁都不动
    自己写过的东西（**没有清理**：删掉一个别人正在等的标记，就把"等"变成了一场赛跑），所以谁先
    谁后都不改变那两个数、也不会有人永远等下去。
    """
    here = os.path.join(ALIVE, mine)
    there = os.path.join(ALIVE, partner)
    counted = os.path.join(ALIVE, mine + ".counted")
    theirs_counted = os.path.join(ALIVE, partner + ".counted")
    os.makedirs(ALIVE, exist_ok=True)
    #   只清**自己**那两个名字（同一个仓库里再跑一趟时别继承自己上一趟的现场）；别人的一个都不动。
    for path in (here, counted):
        if os.path.isfile(path):
            os.remove(path)
    with open(here, "w", encoding="utf-8") as handle:
        handle.write("alive")
    wait_for(there)
    alive = int(os.path.isfile(here)) + int(os.path.isfile(there))
    print("[ALIVE] %s saw %d block(s) alive at once (its pair is %s)" % (mine, alive, partner))
    with open(counted, "w", encoding="utf-8") as handle:
        handle.write("counted")
    wait_for(theirs_counted)
'''

ALIVE_BLOCK_REASON = ("its case writes only this pair's two markers under alive/ and reads only those two"
                      " back; every other pair touches other names, and this pair's two blocks are the two"
                      " blocks this fixture exists to overlap")


def alive_pairs_module(blocks):
    lines = [ALIVE_MODULE_HEAD, "", "", "class ProbeTest(unittest.TestCase):"]
    for index, name in enumerate(blocks):
        partner = blocks[index + 1] if index % 2 == 0 else blocks[index - 1]
        lines.append("    def test_case_%d(self):" % index)
        lines.append("        bump(%r, %r)" % (name, partner))
    lines += ["", "", "# BLOCK-MODULE: block_partition", "", "", "def block_partition():",
              "    \"\"\"六块两两结对：每一对里的两块必须**同时活着**才走得下去（这一条判据要的正是这个）。\"\"\"",
              "    return ("]
    for index, name in enumerate(blocks):
        lines.append("        block(%r, %r, ProbeTest.test_case_%d)," % (name, ALIVE_BLOCK_REASON, index))
    lines += ["    )", ""]
    return "\n".join(lines)


# 不锚行首，unittest 的 verbose 行把那句接在进度行后面，中间没有换行
ALIVE_ROW = re.compile(r"\[ALIVE\] (?P<block>\S+) saw (?P<count>\d+) block\(s\) alive at once")
MIN_BLOCKS_ALIVE_AT_ONCE = 2


def alive_counts(body, module):
    text = harness.module_text(body, module)
    return {match.group("block"): int(match.group("count")) for match in ALIVE_ROW.finditer(text)}


def overlap_problems(label, jobs, blocks, counts):
    problems = []
    missing = [name for name in blocks if name not in counts]
    if missing:
        problems.append("%s: %d of %d block(s) never counted a block beside them (%s): nothing in this run"
                        " says they were ever alive at the same time"
                        % (label, len(missing), len(blocks), ", ".join(missing)))
    for name in blocks:
        counted = counts.get(name)
        if counted is None:
            continue
        if counted < MIN_BLOCKS_ALIVE_AT_ONCE:
            problems.append("%s: block %s counted %d block(s) alive at once while -j is %s, and a block"
                            " at -j %s is supposed to have another one beside it (%d at least): the pool"
                            " ran them one after another"
                            % (label, name, counted, jobs, jobs, MIN_BLOCKS_ALIVE_AT_ONCE))
        if counted > jobs:
            problems.append("%s: block %s counted %d block(s) alive at once, over the %s slot(s) this pool"
                            " has" % (label, name, counted, jobs))
    return problems


class BlocksAreScheduledAsTasksTest(unittest.TestCase):

    def repo(self, name="schedule", cases=4):
        blocks = (("one", "product paths disjoint, no shared mutable state", 0, 1),
                  ("two", "product paths disjoint, no shared mutable state", 2, 3))
        return harness.make_repo(name, {
            "test_aaa_blocks.py": harness.blocked_module(blocks=blocks, cases=cases),
            "test_zzz_plain.py": harness.trivial_module(cases=2),
        })

    def test_the_block_count_is_fixed_by_the_declaration_and_does_not_follow_jobs(self):
        for jobs in ("1", "2", "8"):
            proc = harness.run(self.repo("schedule-j%s" % jobs), "-j", jobs)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            body = harness.result_body(proc)
            self.assertEqual(names_of(block_rows(body, "test_aaa_blocks")), ["one", "two"],
                             "at -j %s the declared block count must not change: %s"
                             % (jobs, block_rows(body, "test_aaa_blocks")))
            self.assertEqual([row["blocks"] for row in module_rows(body)
                              if row["module"] == "test_aaa_blocks"], ["2"], jobs)

    def test_peak_concurrency_stays_below_jobs_because_blocks_share_one_pool(self):
        blocks = ("b0", "b1", "b2", "b3", "b4", "b5")
        repo = harness.make_repo("concurrency", {"test_aaa_many.py": alive_pairs_module(blocks)})
        proc = harness.run(repo, "-j", "2")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        self.assertEqual(names_of(block_rows(body, "test_aaa_many")), list(blocks), body)
        counts = alive_counts(body, "test_aaa_many")
        problems = overlap_problems("the six blocks at -j 2", 2, blocks, counts)
        print("[T-BLOCKS] at -j 2 every block counted the block beside it: %s"
              % ", ".join("%s=%d" % item for item in sorted(counts.items())))
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertRegex(body, r"(?m)^jobs = 2 ", body)

        problems = overlap_problems("the six blocks at -j 2", 2, blocks,
                                    {name: 1 for name in blocks})
        print("[T-BLOCKS] fed a serialised reading (each block counted only itself): %s"
              % " | ".join(problems))
        self.assertTrue(problems, "six blocks that each counted only themselves are still judged as"
                                  " overlapping => this criterion spins on nothing")
        self.assertIn("b0", "\n".join(problems))
        problems = overlap_problems("the six blocks at -j 2", 2, blocks,
                                    {name: 2 for name in blocks if name != "b3"})
        print("[T-BLOCKS] fed a reading with one block missing: %s" % " | ".join(problems))
        self.assertTrue(problems, "a block that counted nothing at all is still judged as a run where the"
                                  " pool overlapped => this criterion cannot see the block that never ran")
        self.assertIn("b3", "\n".join(problems))
        serialised = harness.make_repo("concurrency-serial",
                                      {"test_aaa_many.py": alive_pairs_module(blocks[:2])})
        one = harness.run(serialised, "-j", "1", env={"MMDM_TEST_STALL_TIMEOUT": "2"})
        self.assertNotEqual(one.returncode, 0, one.stdout + one.stderr)
        stalled = harness.case_records(one)
        self.assertTrue(stalled, one.stdout + one.stderr)
        killed = [row for row in stalled if row.get("status") == "unknown"]
        self.assertTrue(killed, "a stalled run leaves the killed block's cases undetermined: %s" % stalled)
        self.assertTrue(all(str(row.get("reason") or "").strip() for row in killed),
                        "the reading carries the stall reason into every unknown case: %s" % killed)
        serial_counts = alive_counts(harness.result_body(one), "test_aaa_many")
        problems = overlap_problems("the two blocks at -j 1", 1, blocks[:2], serial_counts)
        print("[T-BLOCKS] a real one-slot run (%d blocks at -j 1): rc=%s, the counts that came back: %s, and"
              " the criterion says: %s" % (len(blocks[:2]), one.returncode, serial_counts,
                                            " | ".join(problems)))
        self.assertTrue(problems, "two blocks that never ran beside each other are still judged as a pool"
                                  " that overlapped: %s" % harness.result_line(one))
        self.assertIn("b0", "\n".join(problems))

    def test_jobs_1_and_jobs_n_agree_after_normalising(self):
        repo = self.repo("agree-blocks")
        one = harness.run(repo, "-j", "1")
        many = harness.run(repo, "-j", "4")
        self.assertEqual(one.returncode, many.returncode)
        self.assertEqual(harness.result_line(one), harness.result_line(many),
                         "the summary line must not depend on the degree of parallelism")
        self.assertEqual(harness.normalise(harness.result_body(one)),
                         harness.normalise(harness.result_body(many)),
                         "apart from the header, the [BLOCK] rows and the elapsed fields, the two result"
                         " files must be equivalent once sorted by module name")

    def test_a_block_runs_only_its_own_cases(self):
        repo = harness.make_repo("only-own", {
            "test_aaa_blocks.py": harness.blocked_module(blocks=GOOD_BLOCKS, cases=3)})
        proc = harness.run(repo, "-j", "4")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        text = harness.module_text(body, "test_aaa_blocks")
        parts = re.split(r"(?m)^-+ test_aaa_blocks / ", text)
        self.assertEqual(len(parts), 3, "one transcript per block: %s" % text[-2000:])
        self.assertIn("test_case_0", parts[1])
        self.assertIn("test_case_1", parts[1])
        self.assertNotIn("test_case_2", parts[1],
                         "block alpha must not run beta's case: %s" % parts[1])
        self.assertIn("test_case_2", parts[2])
        self.assertNotIn("test_case_0", parts[2],
                         "block beta must not run alpha's case: %s" % parts[2])


class OneBlockDiesTest(unittest.TestCase):

    CRASH_IN_BETA = harness.blocked_module(
        blocks=GOOD_BLOCKS, cases=3,
        declaration=["return (",
                     "        block('alpha', 'these cases only read the argv name table; their product"
                     " paths do not intersect and they share no mutable state',"
                     " ProbeTest.test_case_0, ProbeTest.test_case_1),",
                     "        block('beta', 'this case runs the entry once; its product path is its own',"
                     " ProbeTest.test_case_2),",
                     "    )"],
        body_extra="")

    def crashing_module(self):
        module = self.CRASH_IN_BETA.replace(
            "    def test_case_2(self):\n        self.assertTrue(True)",
            "    def test_case_2(self):\n        import os\n        os._exit(3)")
        self.assertIn("os._exit(3)", module, "positive control: the fixture really crashes")
        return module

    def test_a_crash_destroys_only_its_own_block_and_names_every_case_in_it(self):
        repo = harness.make_repo("block-crash", {
            "test_aaa_blocks.py": self.crashing_module(),
            "test_zzz_plain.py": harness.trivial_module(cases=1)})
        proc = harness.run(repo, "-j", "4")
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_NO_VERDICT, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        self.assertIn("verdict = no-verdict", body, body[:2000])
        self.assertIn("this run produced no verdict", harness.result_line(proc),
                      harness.result_line(proc))
        rows = block_rows(body, "test_aaa_blocks")
        self.assertEqual([row["rc"] for row in rows], ["0", "3"],
                         "exactly the crashing block is red: %s" % rows)
        named = UNKNOWN_BLOCK.findall(harness.module_text(body, "test_aaa_blocks"))
        cases = [case for case, why in named if "died with rc=3" in why]
        self.assertEqual(cases, ["test_aaa_blocks.ProbeTest.test_case_2"],
                         "the cases inside the dead block are named one by one: %s" % named)
        self.assertIn("passed 3", harness.result_line(proc),
                      "alpha's two cases plus the other module's one: %s" % harness.result_line(proc))
        self.assertIn("unknown 1", harness.result_line(proc), harness.result_line(proc))
        rows = {row["case"]: row for row in harness.case_rows(body)}
        self.assertEqual(rows["test_aaa_blocks.ProbeTest.test_case_2"]["status"], "unknown",
                         "a case inside the dead block was never judged: %s" % rows)
        self.assertIn("died with rc=3", rows["test_aaa_blocks.ProbeTest.test_case_2"]["reason"], rows)
        self.assertEqual([row["status"] for row in rows.values()].count("pass"), 3, rows)
        self.assertEqual(harness.account(body)["problems"], [])

    HANGING_CASE = ('    def test_case_2(self):\n'
                    '        import socket\n'
                    '        listener = socket.socket()\n'
                    '        listener.bind(("127.0.0.1", 0))\n'
                    '        listener.listen(1)\n'
                    '        peer = socket.socket()\n'
                    '        peer.connect(listener.getsockname())\n'
                    '        conn, _ = listener.accept()\n'
                    '        conn.recv(1)\n')

    def test_a_stall_kills_only_the_block_that_hung(self):
        module = self.CRASH_IN_BETA.replace("    def test_case_2(self):\n        self.assertTrue(True)",
                                            self.HANGING_CASE)
        self.assertIn("conn.recv(1)", module, "positive control: the fixture really hangs")
        repo = harness.make_repo("block-stall", {"test_aaa_blocks.py": module})
        proc = harness.run(repo, "-j", "1", env={"MMDM_TEST_STALL_TIMEOUT": "2"})
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_NO_VERDICT, proc.stdout + proc.stderr)
        blob = proc.stdout + proc.stderr
        body = harness.result_body(proc)
        by_block = dict((row["block"], row) for row in block_rows(body, "test_aaa_blocks"))
        self.assertEqual(sorted(by_block), ["alpha", "beta"], body)
        self.assertEqual(by_block["alpha"]["rc"], "0", body)
        self.assertNotEqual(by_block["beta"]["rc"], "0", body)
        run = harness.run_record(proc)
        self.assertEqual(run.get("passed"), 2, run)
        self.assertEqual(run.get("unknown"), 1, run)
        named = UNKNOWN_BLOCK.findall(harness.module_text(body, "test_aaa_blocks"))
        cases = [case for case, why in named if "no new block has started" in why]
        self.assertEqual(cases, ["test_aaa_blocks.ProbeTest.test_case_2"], named)
        rows = dict((row["case"], row) for row in harness.case_rows(body))
        self.assertEqual(rows["test_aaa_blocks.ProbeTest.test_case_2"]["status"], "unknown", rows)
        self.assertEqual(harness.account(body)["problems"], [])
        deaths = [match.groupdict() for match in DEATH_ROW.finditer(body)]
        self.assertEqual(len(deaths), 1, "exactly the killed block leaves a death row: %s" % body[-2000:])
        death = deaths[0]
        self.assertEqual(death["block"], "beta", death)
        self.assertEqual(death["died_on"], "test_aaa_blocks.ProbeTest.test_case_2",
                         "the killed block's own scene says which case it was on: %s" % death)
        self.assertEqual(death["rc"], by_block["beta"]["rc"],
                         "the death row and the block row have to say the same exit code: %s" % death)
        self.assertTrue(os.path.isfile(death["transcript"]),
                        "the transcript of the killed block has to be on disk after the run: %s" % death)
        self.assertNotEqual(death["transcript"], "-", death)


WINDOW_BLOCK_MODULE = '''import os
import subprocess
import unittest

from run_all import block

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAKE = os.path.join(HERE, "build", "mmdm_gui.exe")


def window():
    return subprocess.run([FAKE, "setup"], capture_output=True, text=True)


# BLOCK-MODULE: block_partition


class ProbeTest(unittest.TestCase):
    def test_first(self):
        window()

    def test_second(self):
        window()


def block_partition():
    """这两块各起一次窗口，产物路径互不相交，也不共享可变状态。"""
    return (
        block("one", "one window, product path of its own, no shared mutable state",
              ProbeTest.test_first),
        block("two", "one window, product path of its own, no shared mutable state",
              ProbeTest.test_second),
    )
'''


def window_repo(name, module_text, budget, install_window=True):
    registry = {"WINDOW_COLD_START_BUDGETS": {"test_zzz_window": (budget, "the budget the fixture gives")},
                "WINDOW_HOST_REASONS": {"test_zzz_window": "[window-run] the fixture keeps this module on the window host, and it says so here"},
                "WINDOW_HOST_CLASSES": {"window-run": "the fixture's only host class: what it judges is a window"}}
    repo = harness.make_repo(name, {"test_zzz_window.py": module_text}, registries=registry,
                             ninja=None)
    if install_window:
        import shutil
        shutil.copyfile(os.path.join(os.environ.get("WINDIR", "C:/Windows"), "System32", "where.exe"),
                        os.path.join(repo, "build", run_all.WINDOW_BINARY_NAME))
    return repo


class BudgetIsSummedAcrossBlocksTest(unittest.TestCase):

    def test_two_blocks_whose_windows_sum_within_the_budget_are_green_and_the_count_is_the_sum(self):
        repo = window_repo("inside-budget-blocks", WINDOW_BLOCK_MODULE, budget=2)
        proc = harness.run(repo, "-j", "2")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        rows = [row for row in module_rows(body) if row["module"] == "test_zzz_window"]
        self.assertEqual(len(rows), 1, body)
        self.assertEqual(rows[0]["cold"], "2",
                         "the module row shows the **sum over the blocks**: %s" % rows)
        self.assertEqual(rows[0]["blocks"], "2", rows)
        self.assertNotIn("[OVER-BUDGET]", body)

    def test_two_blocks_whose_windows_sum_over_the_budget_void_the_whole_module(self):
        repo = window_repo("over-budget-blocks", WINDOW_BLOCK_MODULE, budget=1)
        proc = harness.run(repo, "-j", "2")
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_NO_VERDICT,
                         "going over budget voids the module's verdict: the run produced **no verdict**"
                         " here (its own code, not the product-red one):\n%s"
                         % (proc.stdout + proc.stderr))
        body = harness.result_body(proc)
        rows = block_rows(body, "test_zzz_window")
        self.assertEqual([row["block"] for row in rows], ["one", "two"], rows)
        self.assertEqual([row["rc"] for row in rows], ["0", "0"],
                         "both blocks really ran; it is the module\'s **verdict** that is void: %s" % rows)
        named = OVER_BUDGET_REASON.search(body)
        self.assertIsNotNone(named, "the result file must name the module:\n%s" % body)
        self.assertEqual(named.group("name"), "test_zzz_window")
        self.assertEqual(int(named.group("cold")), 2,
                         "the count is the **sum over the blocks**: %s" % body)
        self.assertEqual(int(named.group("budget")), 1)
        self.assertIn("unknown 2", harness.result_line(proc), harness.result_line(proc))
        self.assertEqual(sorted(row["status"] for row in harness.case_rows(body)
                                if row["module"] == "test_zzz_window"),
                         ["unknown", "unknown"], harness.result_body(proc))
        rows = [row for row in module_rows(body) if row["module"] == "test_zzz_window"]
        self.assertEqual(rows[0]["cold"], "2", "the module row shows the cross-block sum: %s" % rows)


class ParentAndWorkerMustAgreeTest(unittest.TestCase):


    def test_a_partition_that_drifts_between_the_parent_and_the_worker_is_red_and_named(self):
        module = harness.blocked_module(
            blocks=GOOD_BLOCKS, cases=3,
            declaration=["import sys",
                         "if '--_plan' in sys.argv:",
                         "    return (",
                         "        block('alpha', 'these cases only read the argv name table; their"
                         " product paths do not intersect and they share no mutable state',"
                         " ProbeTest.test_case_0, ProbeTest.test_case_1),",
                         "        block('beta', 'this case runs the entry once; its product path is its"
                         " own and it touches no mutable state the other block touches',"
                         " ProbeTest.test_case_2),",
                         "    )",
                         "#   被 worker 而不是规划子进程问时给出**另一份**答案：这就是漂移。",
                         "return (",
                         "    block('only-in-the-worker', 'a partition that depends on who is asking',"
                         " ProbeTest.test_case_0, ProbeTest.test_case_1, ProbeTest.test_case_2),",
                         ")"])
        self.assertIn("sys.argv", module, "positive control: the fixture really depends on the caller")
        repo = harness.make_repo("drift", {"test_aaa_blocks.py": module})
        proc = harness.run(repo, "-j", "4")
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_NO_VERDICT,
                         "a drifting partition voids the block's verdict: this run produced no verdict"
                         " (its own code, not the product-red one):\n%s" % (proc.stdout + proc.stderr))
        body = proc.stdout + proc.stderr
        self.assertIn("disagree about the block partition", body,
                      "it has to say **that** the parent and the worker disagree: %s" % body)
        self.assertIn("pure and independent of run order", body)
        named = DRIFT_BLOCK.findall(harness.module_text(harness.result_body(proc), "test_aaa_blocks"))
        self.assertTrue(named, "the cases of the drifting block are named one by one:\n%s"
                        % harness.module_text(harness.result_body(proc), "test_aaa_blocks"))
        self.assertIn("[DRIFT]", harness.result_body(proc))
        self.assertIn("unknown 3", harness.result_line(proc),
                      "every case of the drifting block is undetermined: %s" % harness.result_line(proc))
        self.assertNotIn("only-in-the-worker", harness.result_line(proc),
                         "the drifting partition must not be the one that gets scheduled")


    def test_a_plan_made_from_other_sources_is_red_and_named(self):
        repo = harness.make_repo(
            "sources", {"test_aaa_blocks.py": harness.blocked_module(blocks=GOOD_BLOCKS, cases=3)},
            edits=[('"--_sources", sources,',
                    '"--_sources", sources[:-1] + ("0" if sources[-1] != "0" else "1"),')])
        proc = harness.run(repo, "-j", "2")
        blob = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0, "a block whose sources moved on is not a green block: %s" % blob)
        # 那句「sources changed ... which cases this block runs」只在 worker 的 stderr 上，读数没搬；
        # 现在判的是它造成的形状：no-verdict + 有 case 未被判定 + 没有一条被判绿。
        self.assertEqual(harness.header_cell(proc, "verdict"), "no-verdict")
        run = harness.run_record(proc)
        self.assertGreater(run.get("unknown") or 0, 0,
                           "the cases of that block are undetermined: %r" % run)
        self.assertEqual(run.get("passed"), 0,
                         "not one case may be judged green when the plan is in doubt: %r" % run)



    def test_a_worker_that_reports_another_block_is_named_as_a_mismatch(self):
        repo = harness.make_repo("wrong-block", {
            "test_aaa_blocks.py": harness.blocked_module(blocks=GOOD_BLOCKS, cases=3)},
            edits=[('"block": block_name, "pid": os.getpid()',
                    '"block": "not-the-block-i-was-given", "pid": os.getpid()')])
        proc = harness.run(repo, "-j", "4")
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_NO_VERDICT, proc.stdout + proc.stderr)
        reasons = " ".join(str(row.get("reason") or "") for row in harness.case_records(proc))
        self.assertIn("not-the-block-i-was-given", reasons,
                      "the case record has to name the block that was actually run: %s" % reasons)
        self.assertIn("did not run the block it was supposed to", reasons, reasons)
        self.assertEqual(harness.run_record(proc).get("unknown"), 3,
                         "the block whose identity is in doubt is undetermined: %s"
                         % harness.run_record(proc))

    def test_a_worker_that_really_runs_another_blocks_cases_is_named_case_by_case(self):
        edit = ("        ran = [case for case in collected if case in wanted]",
                "        if args._block == \"beta\":\n"
                "            #   反证臂：beta 顺手把 alpha 的那一条也跑了。\n"
                "            wanted.add(\"test_aaa_blocks.ProbeTest.test_case_0\")\n"
                "        ran = [case for case in collected if case in wanted]")
        repo = harness.make_repo("steal-cases", {
            "test_aaa_blocks.py": harness.blocked_module(blocks=GOOD_BLOCKS, cases=3)},
            edits=[edit])
        proc = harness.run(repo, "-j", "4")
        body = harness.result_body(proc)
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_NO_VERDICT, proc.stdout + proc.stderr)
        reasons = " ".join(str(row.get("reason") or "") for row in harness.case_records(proc))
        self.assertIn("did not run the block it was supposed to", reasons,
                      "the beta block really ran a case that is not its own, and the reading says so:"
                      " %s" % reasons)
        self.assertIn("it also ran 1 case(s) that are not this block\u0027s:"
                      " test_aaa_blocks.ProbeTest.test_case_0", reasons,
                      "the case record has to name **which** case it ran that was not its own: %s" % reasons)
        run = harness.run_record(proc)
        self.assertEqual(run.get("unknown"), 2, run)
        self.assertEqual(run.get("passed"), 2, run)
        self.assertIn("[BLOCK]", body, "the block rows still record what really happened")


class BlockOrderIsNotTheContractTest(unittest.TestCase):

    def swapped_module(self, cases=3):
        module = harness.blocked_module(blocks=GOOD_BLOCKS, cases=cases)
        swapped = module.replace("ProbeTest.test_case_0, ProbeTest.test_case_1",
                                 "ProbeTest.test_case_1, ProbeTest.test_case_0", 1)
        self.assertNotEqual(module, swapped,
                            "positive control: the patch really swapped the two members")
        return swapped

    def test_members_written_in_the_other_order_are_still_green(self):
        module = self.swapped_module()
        repo = harness.make_repo("order-swapped", {"test_aaa_blocks.py": module})
        proc = harness.run(repo, "-j", "4")
        self.assertEqual(proc.returncode, 0,
                         "a correct declaration whose members are written in the other order must"
                         " stay green:\n%s" % (proc.stdout + proc.stderr))
        self.assertIn("passed 3", harness.result_line(proc), harness.result_line(proc))
        body = harness.result_body(proc)
        self.assertNotIn("[UNKNOWN]", body,
                         "order is not the contract: nothing may be undetermined because of it:\n%s" % body)
        self.assertEqual([row.get("status") for row in harness.case_records(proc)],
                         ["pass", "pass", "pass"],
                         "the mismatch branch must not be reachable by reordering:\n%s" % (proc.stdout + proc.stderr))
        self.assertEqual(names_of(block_rows(body, "test_aaa_blocks")), ["alpha", "beta"], body)

    def test_the_set_is_the_contract_so_swapping_every_block_stays_green(self):
        module = harness.blocked_module(
            blocks=(("alpha", "these cases only read the argv name table; their product paths do"
                             " not intersect and they share no mutable state", 0, 1, 2),
                    ("beta", "this case runs the entry once; its product path is its own and it"
                             " touches no mutable state the other block touches", 3)),
            cases=4)
        module = module.replace("ProbeTest.test_case_0, ProbeTest.test_case_1, ProbeTest.test_case_2",
                                "ProbeTest.test_case_2, ProbeTest.test_case_1, ProbeTest.test_case_0", 1)
        repo = harness.make_repo("order-swapped-all", {"test_aaa_blocks.py": module})
        proc = harness.run(repo, "-j", "4")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("passed 4", harness.result_line(proc), harness.result_line(proc))

    def test_reordering_is_still_accepted_by_the_declaration_itself(self):
        module = self.swapped_module()
        repo = harness.make_repo("order-digest", {"test_aaa_blocks.py": module})
        proc = harness.run(repo, "-j", "4")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        cases = [line for line in body.splitlines() if line.startswith("[CASE] ")]
        self.assertEqual(len(cases), 3, "every case still gets exactly one row: %s" % cases)
        names = [re.search(r"case=(\S+)", line).group(1) for line in cases]
        self.assertEqual([name.rsplit(".", 1)[1] for name in names],
                         ["test_case_0", "test_case_1", "test_case_2"],
                         "the rows come out in collection order, which is not the declared order: %s"
                         % names)


# BLOCK-MODULE: block_partition


def block_partition():
    return (
        block("scan-gate",
              "the byte gate in front of the declaration scan: the two cases that count ast.parse /"
              " tokenize on their real seams (a module that carries neither half is never parsed, one that"
              " declares really is asked) and the one that asks every module in this tree -- they only"
              " read tests/ and write nothing, and the gate they judge reads bytes and returns a bool."
              " These cases' product paths do not intersect and they share no mutable state.",
              TheScanIsGatedOnTheBytesTest.test_a_module_that_cannot_declare_is_never_parsed,
              TheScanIsGatedOnTheBytesTest.test_the_gate_admits_but_never_answers,
              TheScanIsGatedOnTheBytesTest.test_no_module_that_carries_a_half_is_filtered_out),

        block("declaration-shape",
              "the shape of a declaration: a module that declares blocks is several blocks, each with its"
              " own pid and its own [CASE] rows, while a module that declares nothing is still exactly one"
              " block; the last case reads the runner's source and pins that it carries no \"module -> block\""
              " roster. Each of the four makes its own fake repo (shape / shape-module-row / shape-undeclared),"
              " and the roster case only reads tests/run_all.py and writes nothing. These cases' product paths"
              " do not intersect and they share no mutable state.",
              DeclarationShapeTest
              .test_a_declared_module_runs_one_process_per_block_with_its_own_pid,
              DeclarationShapeTest.test_the_module_row_carries_the_block_count_and_no_elapsed,
              DeclarationShapeTest.test_an_undeclared_module_is_still_exactly_one_process,
              DeclarationShapeTest.test_the_runner_holds_no_roster_of_declaring_modules),

        block("partition-rules",
              "how the parent validates a partition: one negative control per rule, the two purity seams"
              " (starting a process / writing a file), and the positive control that reading is not pollution."
              " Twelve of them make their own fake repo (eleven broken declarations plus one positive control),"
              " and the thirteenth installs those two seams in-process and makes no repo at all:"
              " impure-process / impure-write / reads-only / no-function / no-marker / incomplete / overlap /"
              " phantom / not-a-case / string-roster / no-reason / dup-name. What they share is one process"
              " (cases that have to share belong in one block; unittest runs them one after another). These"
              " cases' product paths do not intersect and they share no mutable state.",
              ParentValidatesThePartitionTest.test_a_declaration_that_starts_a_process_is_red_and_named,
              ParentValidatesThePartitionTest.test_a_declaration_that_writes_a_file_is_red_and_named,
              ParentValidatesThePartitionTest
              .test_the_purity_watch_is_on_the_real_seams_and_not_on_a_convention,
              ParentValidatesThePartitionTest.test_a_declaration_that_only_reads_is_still_green,
              ParentValidatesThePartitionTest.test_a_marker_without_a_declaration_function_is_red_and_named,
              ParentValidatesThePartitionTest.test_a_declaration_function_without_a_marker_is_red_and_named,
              ParentValidatesThePartitionTest
              .test_a_partition_that_leaves_a_case_out_is_red_and_names_that_case,
              ParentValidatesThePartitionTest.test_a_case_in_two_blocks_is_red_and_names_both_blocks,
              ParentValidatesThePartitionTest
              .test_a_block_that_names_a_case_which_does_not_exist_is_red_and_named,
              ParentValidatesThePartitionTest
              .test_a_block_that_names_something_which_is_not_a_case_at_all_is_red_and_named,
              ParentValidatesThePartitionTest
              .test_a_block_that_writes_a_case_name_as_a_string_is_named_not_accepted,
              ParentValidatesThePartitionTest.test_a_block_without_a_reason_is_red_and_named,
              ParentValidatesThePartitionTest.test_two_blocks_with_the_same_name_are_red_and_named),

        block("scheduling",
              "scheduling: the block count is fixed by the declaration and does not follow -j; six blocks"
              " at -j 2 keep peak concurrency <= -j; -j 1 and -j 4 are line-for-line equivalent once"
              " normalised; a block runs only its own cases. Each of the four makes its own fake repos"
              " (schedule-j1 / schedule-j2 / schedule-j8 / concurrency / agree-blocks / only-own). These"
              " cases' product paths do not intersect and they share no mutable state.",
              BlocksAreScheduledAsTasksTest
              .test_the_block_count_is_fixed_by_the_declaration_and_does_not_follow_jobs,
              BlocksAreScheduledAsTasksTest.test_peak_concurrency_stays_below_jobs_because_blocks_share_one_pool,
              BlocksAreScheduledAsTasksTest.test_jobs_1_and_jobs_n_agree_after_normalising,
              BlocksAreScheduledAsTasksTest.test_a_block_runs_only_its_own_cases),

        block("one-block-dies",
              "a crash and a hang each destroy exactly one block: the cases inside it are named unknown one"
              " by one, while the block that already handed its account back keeps its own. Each of the two"
              " makes its own fake repo (block-crash / block-stall), and the hanging one runs at -j 1 so that"
              " the other block has really finished by the time the stall detector fires; the bound it is"
              " resolved by is that detector's own knob ($MMDM_TEST_STALL_TIMEOUT, which has nothing to do"
              " with the block declaration). The killed one also has to leave a readable scene (its own"
              " [BLOCK-DEATH] row names the case it was on and the transcript of that block), which the block"
              " writes itself while it runs and therefore needs no answer from it after the fact. These cases'"
              " product paths do not intersect and they share no mutable state.",
              OneBlockDiesTest
              .test_a_crash_destroys_only_its_own_block_and_names_every_case_in_it,
              OneBlockDiesTest.test_a_stall_kills_only_the_block_that_hung),

        block("cross-block-budget",
              "the window cold-start budget is summed across a module's blocks: each fixture renames"
              " where.exe into the window binary inside its own fake repo's build/, so each block really starts"
              " one window and the module row carries the sum over the two (inside-budget-blocks with budget 2"
              " is green / over-budget-blocks with budget 1 voids the whole module). The two fake repos have"
              " different names, so their product paths do not intersect and they share no mutable state.",
              BudgetIsSummedAcrossBlocksTest
              .test_two_blocks_whose_windows_sum_within_the_budget_are_green_and_the_count_is_the_sum,
              BudgetIsSummedAcrossBlocksTest
              .test_two_blocks_whose_windows_sum_over_the_budget_void_the_whole_module),

        block("agreement-and-order",
              "what the parent and the worker think about how many blocks there are and what each holds: drift has to be"
              " red and named, a block that was handed a plan made from other sources has to be red and named (the"
              " cheap half of that agreement -- the sources digest, which replaced recomputing the whole tier's plan in"
              " every block), a block that ran another block's cases has to be named case by case, while the order"
              " the members are written in is not the contract (three cases pin that half). Each of the seven makes its"
              " own fake repo (drift / sources / wrong-block / steal-cases / order-swapped / order-swapped-all /"
              " order-digest). These cases' product paths do not intersect and they share no mutable state.",
              ParentAndWorkerMustAgreeTest
              .test_a_partition_that_drifts_between_the_parent_and_the_worker_is_red_and_named,
              ParentAndWorkerMustAgreeTest.test_a_plan_made_from_other_sources_is_red_and_named,
              ParentAndWorkerMustAgreeTest.test_a_worker_that_reports_another_block_is_named_as_a_mismatch,
              ParentAndWorkerMustAgreeTest
              .test_a_worker_that_really_runs_another_blocks_cases_is_named_case_by_case,
              BlockOrderIsNotTheContractTest.test_members_written_in_the_other_order_are_still_green,
              BlockOrderIsNotTheContractTest.test_the_set_is_the_contract_so_swapping_every_block_stays_green,
              BlockOrderIsNotTheContractTest.test_reordering_is_still_accepted_by_the_declaration_itself),
    )


if __name__ == "__main__":
    unittest.main(verbosity=2)

    unittest.main(verbosity=2)
