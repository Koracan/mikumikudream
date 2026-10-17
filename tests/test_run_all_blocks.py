#!/usr/bin/env python3
# SELF-TEST-MODULE: tests/run_all.py -- the block mechanism (ADR-0027) and its adversarial half
"""块声明与分块调度：声明的形状、父进程的校验、逐块的调度、账、以及它的九条反证。

**缝**：假仓库 + 真 runner（tests/run_all_harness.py 那一套）。这一族全部落在这里 ——
本票**不转换任何真实模块**：整套机制在假仓库夹具里端到端证明。

正控：
  * 声明了块的模块 = 若干块，每块跑在自己的进程里（pid 互不相同），块内用例逐条出 [CASE] 行；
  * 未声明的模块仍然**恰好一个进程**（这是「一模块一进程」那条被有意放宽后仍然成立的那一半）；
  * 块数由**声明**固定，不跟随 -j；-j 1 与 -j N 的结论与归一化后的结果文件逐行等价；
  * 崩溃 / 卡死只毁掉**一个块**，块内用例逐条 unknown，已经交账的块照旧算它自己的账；
  * 冷启预算按模块**跨块求和**，超预算 ⇒ 整模块记未判定。

九条反证（每条都要**先红并点名**，见 issue 03 的记录）：
  1. 划分漂移（父进程与 worker 算出不同的划分）
  2. 漏掉一条用例
  3. 同一条出现在两块
  4. 块里写了不存在的用例
  5. 有 marker 没有声明函数
  6. 有声明函数没有 marker
  7. 一块跑了别人块的用例
  8. 声明函数里起进程或写文件
  9. 跨块求和超过预算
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
from run_all import block  # noqa: E402 —— 块声明的唯一入口（ADR-0027：声明住在模块源码里，runner 不带名单表）

#: 一个模块的**正确**声明：两块，3 条用例，每条恰好在一块里。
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
#: 一条 [BLOCK-DEATH] 行（票 load/02）：**死掉**的那一块紧跟它自己的 [BLOCK] 行多出来的一行 ——
#: 退出码 / 死在哪一例 / 捕获到的输出尾部 / 那一块的转录。output= 那一格是单行化的，所以通配安全。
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


#: 声明了块的模块（真名单）：预筛必须把它们全放进来，而它们之外的模块绝大多数该被挡在
#: tokenize / ast.parse 之外。**这一格不是抄来的名单**：判据自己在真树上问「谁真有半份」，
#: 这里只是一个正控臂要指的模块（下面 test_the_scan_really_skips_what_cannot_declare 会再验它）。
DECLARING_MODULE = "test_87_gui_entries"
PLAIN_MODULE = "test_01_cli"


class TheScanIsGatedOnTheBytesTest(unittest.TestCase):
    """扫声明之前那道字节预筛：它只做**准入**，而且真的把不能声明的模块挡在 tokenize / ast.parse 之外。

    为什么这件事值得一条判据：worker 每起一个块都要把整个档的模块扫一遍（plan_blocks →
    declared_block_modules），所以这道预筛省下的是**每一块**都要付的那笔常数。它的失效方式有两条，
    方向相反，两条都要红：

      * **挡住了一个真有半份的模块** ⇒ 那个模块的块声明静默消失（快档少跑几块，而且看不出来）；
      * **只准入不结算**（准入放过、下面照旧全量解析）⇒ 一个字节都不省，成本静默回来。

    所以这一族判的是两件事：谁被放进来（真实树上双向），以及放进来之前真的没有解析（数在
    ast.parse / tokenize.generate_tokens 这两条缝上，不是相信一句约定）。
    """

    def counts_during(self, name):
        """扫一份模块时那两条缝被调用了几次 -> (ast.parse 次数, tokenize 次数)。"""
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
        """正控：没有那两个半份的字面 ⇒ 一次解析都不发生；有的 ⇒ 两半都真的去问了。"""
        plain = self.counts_during(PLAIN_MODULE)
        self.assertEqual(plain, (0, 0),
                         "%s carries neither half's literal, so neither half may be looked for: %r"
                         % (PLAIN_MODULE, plain))
        declaring = self.counts_during(DECLARING_MODULE)
        self.assertEqual(declaring[0] > 0 and declaring[1] > 0, True,
                         "%s really declares blocks: both halves have to be asked (ast.parse, tokenize)"
                         " -> %r" % (DECLARING_MODULE, declaring))
        #   正控臂的前置条件：这两条用例点名的模块**真的**是它说的那一种（哪一个都没声明的话，
        #   上面两条会同时变空）。
        self.assertEqual(run_all.declaration_scan(PLAIN_MODULE),
                         {"marker": False, "function": False, "where": None})
        self.assertTrue(run_all.declaration_scan(DECLARING_MODULE)["marker"])

    def test_the_gate_admits_but_never_answers(self):
        """反证：预筛只看字节，所以它**必须**放过「字面只出现在字符串里」的那一份 —— 而答案仍由
        上面那两半给（把它改成 grep 语义，这一条立刻红：一份谈论这套声明的模块会变成声明了块）。

        同时钉住那一对字面**两个都在**：只留 marker 那一个，下面「只有函数那一半」的臂立刻红。
        """
        #   两个半份各自的字面，各自单独出现时都要被放行（窄掉任何一个 = 那个半份静默看不见）。
        for raw, why in ((b"# BLOCK-MODULE: block_partition\n", "the marker alone"),
                         (b"def block_partition():\n    return ()\n", "the function alone")):
            self.assertTrue(run_all.declaration_candidates(raw),
                            "the gate has to admit a source that carries %s" % why)
        #   只有字符串里出现那个字面：放行是**对的**（准入），答案必须是「没有」。
        text = 'NOTE = "BLOCK-MODULE: block_partition"\n' + "class ProbeTest:\n    pass\n"
        self.assertTrue(run_all.declaration_candidates(text.encode("utf-8")),
                        "the gate is admission only: a mention inside a string is admitted")
        self.assertIsNone(run_all.marker_comment_line(text),
                          "a mention inside a string is not a marker: %r" % text)
        self.assertIsNone(run_all.declared_function_line(text),
                          "a mention inside a string is not a declaration function: %r" % text)

    def test_no_module_that_carries_a_half_is_filtered_out(self):
        """真实树上的那一半：凡是真的有半份的模块，预筛就必须把它放行（漏一个就是一句静默的丢失）。"""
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
    """声明的形状：marker + 一个返回完整划分的函数 + 方法对象引用。"""

    def test_a_declared_module_runs_one_process_per_block_with_its_own_pid(self):
        #   那条打印 pid 的探针**也在划分里**（alpha 块）：「并集 = 全部用例」那条校验会抓到漏掉的
        #   它，所以这里必须把它写进声明，而不是靠它不存在。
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
        #   每条用例仍然恰好一行 [CASE]，条数一条不少。
        cases = [line for line in body.splitlines() if line.startswith("[CASE] ")]
        self.assertEqual(len(cases), 4, "3 declared cases + the pid probe: %s" % cases)
        self.assertEqual(harness.result_line(proc).count("passed 4"), 1, harness.result_line(proc))
        #   而那条 [PID] 探针只出现在它自己那块（alpha）的转录里。
        parts = re.split(r"(?m)^-+ test_aaa_blocks / ", harness.module_text(body, "test_aaa_blocks"))
        self.assertIn("[PID]", parts[1])
        self.assertNotIn("[PID]", parts[2], "the other block must not have run it: %s" % parts[2])


    def test_the_module_row_carries_the_block_count_and_no_elapsed(self):
        """模块行**去掉**耗时、**加上**块数：块并发之后「模块耗时」不再是一个时长。"""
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
        """**有意**的语义改动的另一半：一模块一进程被放宽成「一个模块 = 它声明的块」，
        而没有声明的模块仍然恰好一个进程、恰好一块。"""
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
        """runner **不新增名单表**：缺 marker = 不并行 = 永远安全（与预算表不同，后者缺一行
        = 无上限，所以必须有表）。这里从 runner 的源码上判：块机制里没有「模块 -> 块」的常量。"""
        #   判的是**整族**源码：块机制拆到 run_all_plan.py 之后，只读入口那一份会漏掉它。
        source = "\n".join(harness.runner_family_texts().values())
        self.assertNotIn("BLOCKS_BY_MODULE", source)
        for table in ("DECLARED_BLOCK_MODULES", "BLOCK_PARTITIONS", "BLOCKS_BY_MODULE"):
            self.assertNotRegex(source, r"(?m)^%s = \{" % table,
                                "the runner must not carry a block roster: %s" % table)
        #   反证：往 runner 里塞一张名单表 ⇒ 这条必须红。
        broken = source.replace("BLOCK_MODULE_MARK = \"BLOCK-MODULE:\"",
                                "BLOCKS_BY_MODULE = {\"test_aaa_blocks\": 2}", 1)
        self.assertIn("BLOCKS_BY_MODULE", broken, "positive control: the patch really landed")
        self.assertNotEqual(source, broken)


class ParentValidatesThePartitionTest(unittest.TestCase):
    """父进程校验并点名：五条里任何一条不满足 ⇒ 整个模块记未判定并点名是哪一条。"""

    def assert_undeclared(self, proc, needle, body=None):
        """一个声明坏了的模块：用例照跑（一条不少），但结论记未判定并点名。

        退出码是**未判定那个**（票 load/03）：这一跑一条 fail/error 都没有，它只是**没判定**，
        不许借产品红那个码 —— 那也是这一族要分开的两件事。
        """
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
        #   记未判定是**结论**层面的事实：汇总行的 unknown 涨，整跑红，文件里逐条点名。
        self.assertRegex(harness.result_line(proc), r"unknown [1-9]",
                         "the module has to be recorded as undetermined: %s"
                         % harness.result_line(proc))
        self.assertIn("[UNDECLARED]", body,
                      "the file has to mark the module as undeclared:\n%s" % body)
        return body

    # ---- 反证 8：声明函数里起进程或写文件 ----

    #   两条臂共用一个形状：一份**合法**的声明（并集完整、理由非空），只是它在返回之前动了现场。
    #   这样红的是「声明必须纯且廉价」那一条，而不是别的规则先撞上。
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
        """"纯"是被**数**出来的：钩子装在进程启动与文件写这两条真的缝上，而不是靠一条约定。

        读一个文件不算（读不改变现场），起一个进程 / 写一个文件才算。
        """
        watch = run_all.DeclarationWatch()
        self.assertEqual(watch.notes(), [], "before install() it must not notice anything")
        watch.install()
        try:
            #   **只**记这条数：钩子装上之后测试自己再做的事（unittest 的记账等）不该被算进来。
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
        """读文件不是污染现场：一份只**读**的声明不该被纯度钩子判红（钩子只看写模式）。"""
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

    # ---- 反证 5：有 marker 没有声明函数 ----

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

    # ---- 反证 6：有声明函数没有 marker ----

    def test_a_declaration_function_without_a_marker_is_red_and_named(self):
        module = harness.blocked_module(blocks=GOOD_BLOCKS, cases=3, mark=False)
        repo = harness.make_repo("no-marker", {"test_aaa_blocks.py": module})
        proc = harness.run(repo, "-j", "1")
        self.assert_undeclared(proc, "carries no BLOCK-MODULE: marker")

    # ---- 反证 2：漏掉一条用例 ----

    def test_a_partition_that_leaves_a_case_out_is_red_and_names_that_case(self):
        """把 test_case_1 从 alpha 块里拿掉 —— 划分不再完整，红的那一条必须点名**哪一条**用例没人管。"""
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

    # ---- 反证 3：同一条出现在两块 ----

    def test_a_case_in_two_blocks_is_red_and_names_both_blocks(self):
        """把 beta 那一条换成 alpha 已经有的那条 —— 同一条出现在两块。"""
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
        """引用一个**取不到**的方法对象（改名 / 删用例之后的典型坏法）。"""
        module = harness.blocked_module(blocks=GOOD_BLOCKS, cases=3)
        module = module.replace("ProbeTest.test_case_2)", "ProbeTest.test_case_9)", 1)
        self.assertIn("ProbeTest.test_case_9)", module,
                      "positive control: the patch really named a case that is not there")
        repo = harness.make_repo("phantom", {"test_aaa_blocks.py": module})
        proc = harness.run(repo, "-j", "1")
        body = self.assert_undeclared(proc, "test_case_9")
        self.assertRegex(body, r"(?m)^\[UNDECLARED\]   test_aaa_blocks: .*test_case_9", body)

    def test_a_block_that_names_something_which_is_not_a_case_at_all_is_red_and_named(self):
        """引用一个**存在但不是用例**的东西（这里是模块级 helper）。

        取属性这一步成功，所以 Python 自己不报错 —— 只有「每个引用都解析得到」那条能抓到它。
        这是一个**不是用例**的东西被写进块里；手写的名册更不会（它连对象都没有）。
        """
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
        """块成员写**方法对象**，不写字符串名册：手打的字符串会被点名（改名会静默腐烂）。"""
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


#: 一个**按构造**开出并发来的假模块的头：每一对里的两块必须**同时活着**才走得下去。
#: 它不取时间、也不睡（判据里两样都不许有）：两块各写一个标记，再各自**等**对方那个标记出现。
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

#: 这些块为什么可以重叠（声明里每块都要有一条非空的理由，这一族里它是一条**真话**）：
#: 每一块只写自己那一对的两个名字、只读那两个名字，别的对不动它们；而这一对的两块正是这个夹具有意
#: 叠在一起跑的那两块。
ALIVE_BLOCK_REASON = ("its case writes only this pair's two markers under alive/ and reads only those two"
                      " back; every other pair touches other names, and this pair's two blocks are the two"
                      " blocks this fixture exists to overlap")


def alive_pairs_module(blocks):
    """造一个**按构造**开出并发来的假模块：blocks 两两配对，每一对的两块必须同时活着才走得下去。"""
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


#: 结果文件里那一块**自己**数出来的那一行（块名 + 它数到几个块同时活着）。
#: 不锚行首：unittest 的 verbose 行把那一块自己印的那句接在它的进度行后面（`test_case_0 (...) ... [ALIVE] …`），
#: 所以这一行与那一句之间没有换行 —— 判据认的是这一句的形状本身。
ALIVE_ROW = re.compile(r"\[ALIVE\] (?P<block>\S+) saw (?P<count>\d+) block\(s\) alive at once")
#: 一块至少要数到几块同时活着才算「池子真的把它们叠在一起跑过」。它是一格**计数**，与时长无关。
MIN_BLOCKS_ALIVE_AT_ONCE = 2


def alive_counts(body, module):
    """结果文件里每一块**自己**数出来的那个数：块名 -> 数（一块都没数到的块不在这里）。"""
    text = harness.module_text(body, module)
    return {match.group("block"): int(match.group("count")) for match in ALIVE_ROW.finditer(text)}


def overlap_problems(label, jobs, blocks, counts):
    """同时活着的块数：每一块都必须数到 >= MIN_BLOCKS_ALIVE_AT_ONCE 个块，而且谁也不许越过 -j。

    三个参数都是**计数**（块名单 / 每块数到的数 / -j），与时长一个关系都没有 —— 这台机器当时有多忙不会
    改变它们的任何一格。-> [problem, ...]；空 = 这个池子真的把块叠在一起跑过。
    """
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
    """调度：计划项 = (模块, 块)；块数由声明固定、不跟随 -j；峰值并发仍 <= -j。"""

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
        """块是**同一个**工作池里的任务：**同时活着的块数**（计数）既 >= 2 又不越过 -j。

        这一条**等**的是"我这一块和另一块同时活着"这件事：每一块写下自己的标记之后**等伙伴那一块**
        写下它自己的（一个可判事件，本身不设界、不取时间、也不睡）。它把两种结局分开：

          * 池子真的把两块叠在一起（-j 2）⇒ 每一块都数到 2 个块同时活着 ⇒ 绿；
          * 池子把它们一个接一个跑（-j 1 / 一个槽）⇒ 等不到那个标记，那一块由 runner 那道停滞检测收走
            （唯一那道界）⇒ 判据红并点名"这一跑里没有任何东西说它曾经和谁同时活着"。

        原来是读**两块墙钟之差**（`elapsed[-1] - elapsed[0] <= 2.0`）—— 那个差正是"这台机器当时忙不忙"
        （票 load/10 的 B1）。现在读的每一格都是**计数**：块名单、每块数到的数、`-j`。计数由块自己数
        （它写在那一块自己的转录里，随结果文件一起交回来）—— runner 侧那份"谁在跑"的账
        （`StallWatch.live`）今天不进任何产物，而 run_all.py 是别人那一票的文件；那一格以后可以由
        runner 自己记下来，这一条判据读的就是同一件事。
        """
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

        #   ---- 反证甲：同一份判据函数喂给"池子把它们一个接一个跑"的那一份读数（每块只数到自己）。
        problems = overlap_problems("the six blocks at -j 2", 2, blocks,
                                    {name: 1 for name in blocks})
        print("[T-BLOCKS] fed a serialised reading (each block counted only itself): %s"
              % " | ".join(problems))
        self.assertTrue(problems, "six blocks that each counted only themselves are still judged as"
                                  " overlapping => this criterion spins on nothing")
        self.assertIn("b0", "\n".join(problems))
        #   ---- 反证乙：有一块根本没数到（它没跑起来 / 它的账没交回来）：也必须红并点名那一块。
        problems = overlap_problems("the six blocks at -j 2", 2, blocks,
                                    {name: 2 for name in blocks if name != "b3"})
        print("[T-BLOCKS] fed a reading with one block missing: %s" % " | ".join(problems))
        self.assertTrue(problems, "a block that counted nothing at all is still judged as a run where the"
                                  " pool overlapped => this criterion cannot see the block that never ran")
        self.assertIn("b3", "\n".join(problems))
        #   ---- 反证丙：真跑一遍**一个槽**（-j 1）：串行的池子等不到伙伴那一块，两块先后被那道停滞检测
        #   收走，于是判据红并点名"b0 没有任何东西说它曾经和谁同时活着"。界只有 runner 那一道，所以这里
        #   把它的口子调小（不能为了测它真等 360 s）。
        serialised = harness.make_repo("concurrency-serial",
                                      {"test_aaa_many.py": alive_pairs_module(blocks[:2])})
        one = harness.run(serialised, "-j", "1", env={"MMDM_TEST_STALL_TIMEOUT": "2"})
        self.assertNotEqual(one.returncode, 0, one.stdout + one.stderr)
        self.assertIn("no new block has started", one.stdout + one.stderr, one.stdout + one.stderr)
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
        """一块只跑自己那一块的用例：worker 收到的是**这一块的**名单，不是整个模块的。"""
        repo = harness.make_repo("only-own", {
            "test_aaa_blocks.py": harness.blocked_module(blocks=GOOD_BLOCKS, cases=3)})
        proc = harness.run(repo, "-j", "4")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        text = harness.module_text(body, "test_aaa_blocks")
        #   每块自己的转录里只有它那几条用例的 verbose 行。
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
    """崩溃 / 卡死**只毁掉一个块**：块内用例逐条点名 unknown，已经交账的块照旧算它自己的账。

    卡死那一臂被收走的是整跑里**唯一**那道界（停滞检测）：它判「整跑有没有在推进」，判词点名
    「没有任何新块启动」那件事与那个数。那一臂跑 -j 1（块一个接一个），于是「别的块当时没在跑」
    是按构造开出来的，不赌「另一块是否恰好在刀落下之前跑完」。

    **硬杀也要点得出死在哪一例**（票 load/02）：被杀的那一块在刀落下**之前**就把它自己的现场写在
    磁盘上了（[BLOCK-DEATH] 那一行的 died_on= 与 transcript=），所以「被杀的块死在哪一例」不是问
    出来的、也不靠它来得及回答。这一臂的死法是**按构造**开的：那条用例阻塞在一个没有对端的读上。
    """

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
        """beta 那块里的那条用例在运行时崩掉 —— 崩的是**一个块**，不是整个模块。"""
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
        #   **未判定 ≠ 判定为否**（票 load/03）：这一跑只有未判定，没有一条 fail/error ⇒ 自己的码；
        #   结果文件（头部那一格）与 stdout 都说「这一次没有判定」。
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
        #   崩掉的那一块之外的用例照常计入通过，另一个模块也照常跑完。
        self.assertIn("passed 3", harness.result_line(proc),
                      "alpha's two cases plus the other module's one: %s" % harness.result_line(proc))
        self.assertIn("unknown 1", harness.result_line(proc), harness.result_line(proc))
        #   而**没人判过的那一条**不许在 [CASE] 行上说「通过」：行的账与 [RUN] 的计数是同一份账。
        rows = {row["case"]: row for row in harness.case_rows(body)}
        self.assertEqual(rows["test_aaa_blocks.ProbeTest.test_case_2"]["status"], "unknown",
                         "a case inside the dead block was never judged: %s" % rows)
        self.assertIn("died with rc=3", rows["test_aaa_blocks.ProbeTest.test_case_2"]["reason"], rows)
        self.assertEqual([row["status"] for row in rows.values()].count("pass"), 3, rows)
        self.assertEqual(harness.account(body)["problems"], [])

    #: beta 那块里那条**故意卡死**的用例：阻塞在一个没有对端的读上（对端连上了却一个字节也不送）。
    #: 它不取时间、也不睡 —— 「这一块永远不返回」按构造开出来，界由 $MMDM_TEST_STALL_TIMEOUT 调小。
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
        """一块卡死 ⇒ 停滞检测把它收走：**只有**那一块的用例记未判定，另一块照旧算它自己的账。

        前提按构造开出来：这一臂跑 -j 1，所以 alpha 那一块**已经跑完并交账**（它的进程早就不在
        「当时还在运行的块」里）之后，beta 才开始 —— 不赌它是否恰好在刀落下之前跑完。
        """
        module = self.CRASH_IN_BETA.replace("    def test_case_2(self):\n        self.assertTrue(True)",
                                            self.HANGING_CASE)
        self.assertIn("conn.recv(1)", module, "positive control: the fixture really hangs")
        repo = harness.make_repo("block-stall", {"test_aaa_blocks.py": module})
        proc = harness.run(repo, "-j", "1", env={"MMDM_TEST_STALL_TIMEOUT": "2"})
        #   票 load/03：被杀的那一块记**未判定**，所以这一跑走的是「没产出判定」那个码 ——
        #   与「产品被判为否」在码上分得开（这一跑一条 fail/error 都没有）。
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_NO_VERDICT, proc.stdout + proc.stderr)
        blob = proc.stdout + proc.stderr
        body = harness.result_body(proc)
        by_block = dict((row["block"], row) for row in block_rows(body, "test_aaa_blocks"))
        self.assertEqual(sorted(by_block), ["alpha", "beta"], body)
        #   已经交账的那一块照旧是干净的；被杀的那一块不许长得像一块干净跑完的块。
        self.assertEqual(by_block["alpha"]["rc"], "0", body)
        self.assertNotEqual(by_block["beta"]["rc"], "0", body)
        self.assertIn("no new block has started", blob, blob)
        self.assertIn("passed 2", harness.result_line(proc), harness.result_line(proc))
        self.assertIn("unknown 1", harness.result_line(proc), harness.result_line(proc))
        #   被杀的那一块整块记未判定、判词点名停滞那件事（转录里逐条点名，[CASE] 行同一句话）。
        named = UNKNOWN_BLOCK.findall(harness.module_text(body, "test_aaa_blocks"))
        cases = [case for case, why in named if "no new block has started" in why]
        self.assertEqual(cases, ["test_aaa_blocks.ProbeTest.test_case_2"], named)
        rows = dict((row["case"], row) for row in harness.case_rows(body))
        self.assertEqual(rows["test_aaa_blocks.ProbeTest.test_case_2"]["status"], "unknown", rows)
        self.assertEqual(harness.account(body)["problems"], [])
        #   **硬杀也要点得出死在哪一例**：被杀的那一块自己在刀落下之前就写下了现场。
        #   已经交账的 alpha 那一块**没有**这一行（它没死；正常跑照旧只有 [BLOCK]）。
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


#: 一个**每块起一次窗口**的假模块：两块各一条用例，各起一次窗口进程。
#: 它的产物路径互不相交，也不共享可变状态 —— 所以它可以合法地拆成两块。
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
    """一个假仓库：模块起「窗口」，而 runner 的副本里给它装上那一笔预算。

    ninja=None：不要那份假构建图 —— 它会把夹具里那个「窗口」认成**异配置产物**，
    于是这一个模块的结论先被 [NOT-RUN] 作废（另一条守卫在起作用，与本族无关）。
    """
    registry = {"WINDOW_COLD_START_BUDGETS": {"test_zzz_window": (budget, "the budget the fixture gives")},
                "WINDOW_HOST_REASONS": {"test_zzz_window": "[window-run] the fixture keeps this module on the window host, and it says so here"},
                #   这份账只带它自己用的那一类：类词表与理由表两向对账（定义了没人用也红）。
                "WINDOW_HOST_CLASSES": {"window-run": "the fixture's only host class: what it judges is a window"}}
    repo = harness.make_repo(name, {"test_zzz_window.py": module_text}, registries=registry,
                             ninja=None)
    if install_window:
        #   一份改名后仍能启动的最小可执行文件（Windows 自带）：钩子只按**可执行文件名**数，
        #   所以「一次窗口调用 = 一次进程启动」这条等式在夹具里也成立。
        import shutil
        shutil.copyfile(os.path.join(os.environ.get("WINDIR", "C:/Windows"), "System32", "where.exe"),
                        os.path.join(repo, "build", run_all.WINDOW_BINARY_NAME))
    return repo


class BudgetIsSummedAcrossBlocksTest(unittest.TestCase):
    """冷启预算按**模块跨块求和**：块数不改变预算的语义，模块才是被预算管的那一层。

    正控：两块各起 1 次窗口、预算 2 ⇒ 绿，且模块行上的那个数是**求和** 2。
    反证 9：同样的模块、预算 1 ⇒ 每块都在预算内，但跨块求和超了 ⇒ **整模块**记未判定。
    """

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
        """每块各起 1 次窗口，预算 1：单块都在预算内，**跨块求和**超了 ⇒ 整模块记未判定。"""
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
        #   模块的结论作废 ⇒ 它那两条用例的行也记未判定（不许说「通过」），账与计数同源。
        self.assertEqual(sorted(row["status"] for row in harness.case_rows(body)
                                if row["module"] == "test_zzz_window"),
                         ["unknown", "unknown"], harness.result_body(proc))
        rows = [row for row in module_rows(body) if row["module"] == "test_zzz_window"]
        self.assertEqual(rows[0]["cold"], "2", "the module row shows the cross-block sum: %s" % rows)
        self.assertIn("test_zzz_window", proc.stdout, "the naming has to land on stdout")


class ParentAndWorkerMustAgreeTest(unittest.TestCase):
    """父子两个进程对「这个模块有几块、每块装什么」的看法必须逐字一致。"""

    # ---- 反证 1：划分漂移 ----

    def test_a_partition_that_drifts_between_the_parent_and_the_worker_is_red_and_named(self):
        """声明在不同进程里给出不同的划分 ⇒ 漂移 ⇒ 红并点名（不许静默跑错的那一块）。

        这一份漂移是**跨进程**的：规划子进程与每条块的 worker 各自问了一遍**这个模块**的声明，而这份
        声明按**自己是怎么被叫起来的**（runner 的未文档化参数）给出不同的答案 —— 也就是它依赖了运行时
        状态。规划只做一次（父进程那一趟）之后，跨进程比对这件事一点没少：每条块仍然自己问一遍它那个
        模块，摘要不同就是漂移。
        """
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

    # ---- 反证 10：一趟跑着的时候源码变了 ----

    def test_a_plan_made_from_other_sources_is_red_and_named(self):
        """父进程交给这块的「规划所依据的那批源码」对不上 ⇒ 红并点名（有人在一趟跑着的时候改了 tests/）。

        这一臂按构造把那一个数弄错（父进程传下去的那个摘要改掉最后一个字符）：判的是**这一步真的在核对**，
        而不是「块相信父进程说的话」。为什么不再逐块重算整档的划分：那件事每块要一个解释器 + 几个模块的
        import，而它回答的正是这一个问题（这块跑的用例还是不是父进程计划的那一批）—— 见 ADR-0027 那一节。
        """
        repo = harness.make_repo(
            "sources", {"test_aaa_blocks.py": harness.blocked_module(blocks=GOOD_BLOCKS, cases=3)},
            edits=[('"--_sources", sources,',
                    '"--_sources", sources[:-1] + ("0" if sources[-1] != "0" else "1"),')])
        proc = harness.run(repo, "-j", "2")
        blob = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0, "a block whose sources moved on is not a green block: %s" % blob)
        self.assertIn("the sources changed while the run was going", blob,
                      "it has to name **that** the sources moved, not just die: %s" % blob)
        self.assertIn("which cases this block runs", blob,
                      "and it has to say why that matters (the block's case list is a coin flip): %s" % blob)
        #   那一块的两条用例记未判定（没人判过 ≠ 判为否），另一块也一起，因为两条块都读了这一步。
        self.assertIn("verdict = no-verdict", harness.result_body(proc), harness.result_body(proc)[:2000])
        self.assertRegex(harness.result_line(proc), r"unknown [1-9]",
                         "the cases of that block are undetermined: %s" % harness.result_line(proc))
        self.assertIn("passed 0", harness.result_line(proc),
                      "not one case may be judged green when the plan is in doubt: %s"
                      % harness.result_line(proc))


    # ---- 反证 7：一块跑了别人块的用例 ----

    def test_a_worker_that_reports_another_block_is_named_as_a_mismatch(self):
        """worker 交回的块名不是父进程点的那一块 ⇒ 点名「跑错了块」，这一块的结论作废。"""
        repo = harness.make_repo("wrong-block", {
            "test_aaa_blocks.py": harness.blocked_module(blocks=GOOD_BLOCKS, cases=3)},
            edits=[('"block": block_name, "pid": os.getpid()',
                    '"block": "not-the-block-i-was-given", "pid": os.getpid()')])
        proc = harness.run(repo, "-j", "4")
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_NO_VERDICT, proc.stdout + proc.stderr)
        self.assertIn("not-the-block-i-was-given", proc.stdout + proc.stderr,
                      "it must name the block that was actually run: %s" % (proc.stdout + proc.stderr))
        self.assertIn("did not run the block it was supposed to", proc.stdout + proc.stderr,
                      proc.stdout + proc.stderr)
        self.assertIn("unknown 3", harness.result_line(proc),
                      "the block whose identity is in doubt is undetermined: %s"
                      % harness.result_line(proc))

    def test_a_worker_that_really_runs_another_blocks_cases_is_named_case_by_case(self):
        """更强的同一族：worker 忽略自己那块、跑了**别人块**的一条用例。

        块名对得上，但交回的用例名单与父进程计划里这一块的那一份不一致 ⇒ mismatch，
        **多跑 / 漏跑的那几条被点名**，它们逐条记未判定；另一块照常跑完。
        """
        #   反证臂：worker 给**自己**那一块加一条别人块的用例（块名照旧，所以只有「这一块
        #   该跑哪些用例」这条核对能抓到它）。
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
        self.assertIn("did not run the block it was supposed to", proc.stdout + proc.stderr,
                      "the beta block really ran a case that is not its own, and the parent says so:"
                      " %s" % (proc.stdout + proc.stderr))
        self.assertIn("it also ran 1 case(s) that are not this block\u0027s:"
                      " test_aaa_blocks.ProbeTest.test_case_0", proc.stdout + proc.stderr,
                      "it has to name **which** case it ran that was not its own: %s"
                      % (proc.stdout + proc.stderr))
        #   beta 这一块 2 条未判定；alpha 那一块一条不少地照常跑完（2 条通过）。
        self.assertIn("unknown 2", harness.result_line(proc), harness.result_line(proc))
        self.assertIn("passed 2", harness.result_line(proc), harness.result_line(proc))
        self.assertIn("[BLOCK]", body, "the block rows still record what really happened")


class BlockOrderIsNotTheContractTest(unittest.TestCase):
    """一个块的契约是它的**成员集合**，不是成员的**书写顺序**。

    声明里写成员的顺序只是作者读起来顺不顺；worker 跑的是 unittest 的收集顺序。两者不同
    是**正常**的，不该有任何一条判据因此变红。这条判据就是钉住这一点：它与
    `ParentAndWorkerMustAgreeTest` 里「一块跑了别人块的用例 ⇒ 红并逐条点名」是同一族的另一半 ——
    放松顺序**不许**把真跑错块的那一条一起放松掉，所以那一条仍然在这里（先红 → 转绿的证据
    见提交信息）。
    """

    def swapped_module(self, cases=3):
        """一份**合法**的声明，只是 alpha 块里两条用例的书写顺序与收集顺序相反。"""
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
        self.assertNotIn("did not run the block", proc.stdout + proc.stderr,
                         "the mismatch branch must not be reachable by reordering:\n%s"
                         % (proc.stdout + proc.stderr))
        self.assertEqual(names_of(block_rows(body, "test_aaa_blocks")), ["alpha", "beta"], body)

    def test_the_set_is_the_contract_so_swapping_every_block_stays_green(self):
        """不止一块：每一块都反过来写一遍，整跑仍然绿。"""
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
        """顺序变了，声明本身照样成立：runner 收下的成员**集合**与顺序无关（摘要按集合比）。"""
        module = self.swapped_module()
        repo = harness.make_repo("order-digest", {"test_aaa_blocks.py": module})
        proc = harness.run(repo, "-j", "4")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        cases = [line for line in body.splitlines() if line.startswith("[CASE] ")]
        self.assertEqual(len(cases), 3, "every case still gets exactly one row: %s" % cases)
        #   收集顺序是 test_case_0, test_case_1, test_case_2 —— 与声明里写的顺序相反。
        names = [re.search(r"case=(\S+)", line).group(1) for line in cases]
        self.assertEqual([name.rsplit(".", 1)[1] for name in names],
                         ["test_case_0", "test_case_1", "test_case_2"],
                         "the rows come out in collection order, which is not the declared order: %s"
                         % names)


# BLOCK-MODULE: block_partition


def block_partition():
    """本模块的 35 条用例划成七块：扫描那道预筛 / 声明的形状 / 父进程的校验 / 调度 / 一块崩掉 / 跨块预算 /
    父子一致与顺序。

    这份声明只说**独立性**（哪些用例可以重叠），不说调度：块数固定是六、不跟随 -j，什么时候起几个
    进程仍然归 runner（ADR-0027）。它必须**纯且廉价**：它跑在规划阶段，一个进程也不起、一个文件也
    不写，所以这里只有**方法对象引用**（不是手打的用例名名册：改名 / 删用例会在这里当场炸）与每块
    一条理由。父进程校验并点名：并集 = 这个模块的全部 31 条用例 / 两两不相交 / 理由非空 /
    块名非空且唯一。

    独立性落在**假仓库的名字**上：这一族每条用例都自己造一个假仓库，再在里面起一次真 runner
    （harness.make_repo，路径 build/test-tmp/run-all-harness/<用例自己的名字>）。块与块用的仓库名
    两两不同（下面逐块写清各自那几个），所以产物路径不相交；跨用例共享的只有只读的 fixture
    （tests/run_all.py 的源码文本与 tests/fake_ninja_for_tests/ 那份假 ninja），它们可读不可改。
    """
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
