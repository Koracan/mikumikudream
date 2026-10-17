#!/usr/bin/env python3
# SELF-TEST-MODULE: mise run test -- the writing side of the result files: the answer says who it is
"""读数机器那一半的判据：**写入端**那几格（读数自带身份）与跑档位收尾那一句。

被判的同样是测试机器自己，所以这一族住在自检档。与 tests/test_readings_report.py 分开的理由只有一条：
合在一起装不进源文件 1500 行的上限；两边共享同一份夹具（tests/readings_report_support.py）。

这一半判的是：一份读数**自己**报得出的身份（哪棵树、哪个 commit、脏不脏）与它记得的东西对得上；
compare 那句契约在两种渲染里是同一份声明；模块与块那两格记录的就是读者印出来的那一格；以及跑档位
收尾那一句 —— 入口印的正是读者给出的答案。
"""
import glob
import json
import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
if HERE not in sys.path:
    sys.path.insert(0, HERE)
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import run_all_collect            # noqa: E402 —— 契约那一句就是从这里拿的（不抄第二份）
import tmp_root                   # noqa: E402
import test_readings as readings  # noqa: E402 —— 被测的那个工具


from readings_report_support import (  # noqa: E402 —— 夹具只有那一份实现
    exe_of,
    fresh_dir,
    git,
    green_run,
    header_cells,
    jsonl_text,
    make_git_tree,
    red_run,
    run_tool,
    txt_text,
    write_text,
    porcelain_lines,
    repo_of,
)
from readings_report_support import (  # noqa: E402 —— 夹具自己的常量与那几份样品记录
    HERE,
    ROOT,
    TMP,
    TOOLS,
)

# ============================ 写入端那几格：读数自带身份 ============================

#: 写入端在写的时候记下来的那几格（树 / commit / 分支 / 脏不脏 / 哪一份字节 / 几核 / 陈旧）。
#: 它们指向的那棵树**不在这台机器上**（甚至不存在），而这份读数照样答得出自己是谁 ——
#: 这正是那几格存在的理由：读的人不必去问那棵树**今天**是什么样子。
IDENTITY_CELLS = (
    ("run_id", "20261001T100000Z-fast-j2"),
    ("checkout", "D:/a-tree-that-is-not-here-any-more"),
    ("head", "0123456789ab"),
    ("branch", "readings/02"),
    ("dirty", "yes"),
    ("exe_sha256", "0" * 64),
    ("exe_mtime", "1700000000"),
    ("cpu_count", "14"),
    ("stale_binary", "no"),
)
#: 老读数里那一整句人话的**原样字节**（从一份真的老读数上抄下来的：那一句里少了一个空格）。
#: 「老证据还在盘上」正是要判的事，所以用的是**它的字节**，不是写入端今天渲染的那一句。
LEGACY_CONTRACT = ("apart from the [HEADER] section, the elapsed fields on the [RUN] / [BLOCK] / [CASE] lines,"
                   " each module's [BLOCK] / [SKIP-CENSUS] lines, and the \"Ran N tests in ...s\" lines inside"
                   " the module transcripts, the two result files areline-for-line equivalent once sorted by"
                   " module name")
#: 写入端那份声明的两种渲染（**不手抄**：它们与真读数里那一格是同一份实现）。
CONTRACT_CELL = run_all_collect.COMPARE_CELL
CONTRACT_PROSE = run_all_collect.COMPARE_NOTE
#: 「身份那几格没记在本文件里」那句话的特征片段（两向都用它：不许出现 / 必须出现）。
GUESS_NOTE = "not recorded in this file"


class TheReadingAnswersForItselfTest(unittest.TestCase):
    """身份那几格记在文件里时，读者**从文件里读**（那一次的答案），一句猜的注脚都不许有。

    两向都判：记了 => 那句注脚不出现（收尾这一向就是那两格落地要换来的东西）；没记（老读数）=> 它在**并点名缺的是哪一格**
    （只判第一向的判据会让那句注脚悄悄回来）。
    """

    def setUp(self):
        self.dir = fresh_dir("identity-cells")

    def _reading(self, name, tree, extra=()):
        run, modules, blocks, cases = green_run()
        cells = header_cells(exe_of(tree)) + [(key, value) for key, value in extra]
        return write_text(os.path.join(self.dir, name),
                          jsonl_text(cells, run, modules, blocks, cases))

    def test_a_reading_with_the_cells_carries_no_note_about_a_guess(self):
        gone = os.path.join(TMP, "identity-cells-tree-gone")
        shutil.rmtree(gone, ignore_errors=True)
        path = self._reading("with-cells.jsonl", gone, extra=IDENTITY_CELLS)
        loaded = readings.load_run(path)
        ident = readings.identify(loaded)
        self.assertEqual(ident["commit"], "0123456789ab",
                         "the file records head: the reader reads it instead of asking a tree")
        self.assertEqual(ident["branch"], "readings/02")
        self.assertIs(ident["dirty"], True, "the file records the dirty flag: %r" % (ident,))
        self.assertEqual(ident["commit_source"], "header.head (the file itself records it)")
        self.assertIn("header.checkout", ident["tree_source"])
        self.assertEqual(ident["exe_sha256"], "0" * 64)
        self.assertEqual(ident["cpu_count"], 14)
        self.assertIs(ident["stale_binary"], False)
        self.assertEqual([note for note in ident["notes"] if "not on this machine" in note], [],
                         "the tree does not have to exist any more: the file answers for it, got %r"
                         % (ident["notes"],))
        notes = readings.verdict(loaded)["notes"]
        self.assertEqual([note for note in notes if GUESS_NOTE in note], [],
                         "a reading that carries the cells must not carry a guess note: %r" % (notes,))
        code, out, _err = run_tool("verdict", path)
        self.assertEqual(code, 0, out)
        first = out.splitlines()[0]
        for fragment in ("@0123456789ab", "branch=readings/02", "exe-sha256=" + "0" * 64, "cpus=14",
                         "stale=no"):
            self.assertIn(fragment, first, "the identity line has to carry %r: %r" % (fragment, first))
        self.assertNotIn("note:", out, "no note at all for this reading: %s" % out)


    def test_a_stale_flag_from_the_file_is_shown_and_a_missing_one_is_not_guessed(self):
        """那一格记着 yes 就印 stale=yes；没记就不印（老读数不许被猜成「不陈旧」）。"""
        gone = os.path.join(TMP, "identity-cells-tree-gone")
        stale = self._reading("stale.jsonl", gone,
                              extra=[(key, "yes" if key == "stale_binary" else value)
                                     for key, value in IDENTITY_CELLS])
        ident = readings.identify(readings.load_run(stale))
        self.assertIs(ident["stale_binary"], True, "%r" % (ident,))
        code, out, _err = run_tool("verdict", stale)
        self.assertEqual(code, 0, out)
        self.assertIn("stale=yes", out.splitlines()[0], out.splitlines()[0])
        legacy = self._reading("legacy-no-flag.jsonl", gone)
        ident = readings.identify(readings.load_run(legacy))
        self.assertIsNone(ident["stale_binary"],
                          "an old reading does not say: the reader must not guess (it is not green"
                          " and it is not stale either)")
        code, out, _err = run_tool("verdict", legacy)
        self.assertEqual(code, 0, out)
        self.assertNotIn("stale=", out.splitlines()[0], out.splitlines()[0])
    def test_a_legacy_reading_keeps_the_note_and_it_names_the_missing_cells(self):
        tree = make_git_tree("identity-legacy-tree")
        path = self._reading("legacy.jsonl", tree)
        notes = readings.verdict(readings.load_run(path))["notes"]
        guess = [note for note in notes if GUESS_NOTE in note]
        self.assertEqual(len(guess), 1, "the legacy reading has to keep that sentence: %r" % (notes,))
        self.assertIn("head", guess[0])
        self.assertIn("dirty", guess[0])
        code, out, _err = run_tool("verdict", path)
        self.assertEqual(code, 0, out)
        self.assertIn("note:", out, "and the verb has to print it: %s" % out)

    def test_only_the_cell_that_is_missing_is_named(self):
        tree = make_git_tree("identity-partial-tree")
        path = self._reading("partial.jsonl", tree,
                             extra=(("head", "0123456789ab"), ("branch", "readings/02")))
        ident = readings.identify(readings.load_run(path))
        self.assertEqual(ident["commit"], "0123456789ab",
                         "the recorded cell wins even when only one cell is missing")
        self.assertEqual(ident["dirty_source"],
                         "that tree's own git, read now (the file records no dirty cell)")
        guess = [note for note in readings.verdict(readings.load_run(path))["notes"]
                 if GUESS_NOTE in note]
        self.assertEqual(len(guess), 1, "%r" % (guess,))
        self.assertIn("dirty", guess[0])
        self.assertNotIn("head", guess[0],
                         "the head cell is recorded: it must not be named as missing: %s" % guess[0])



class TheCompareContractIsOneDeclarationInTwoRenderingsTest(unittest.TestCase):
    """那一格是**一份声明**：机读那份是 JSON，人读那份是同一份声明渲染出来的人话 —— 同一条契约。

    四样都判：①那份 JSON 的条款被映射出来、没有读不懂的键；②同一份声明的两种渲染映射到**同一条**
    契约上（一份老读数与一份新读数照样落在同一条契约上）；③真老读数那一整句原样的字节照样读得懂；
    ④读者不认识的键**报出来并保留**（一条硬编码忽略清单的读者在这里会装作没看见）。
    """

    def setUp(self):
        self.dir = fresh_dir("compare-declaration")
        self.tree = os.path.join(TMP, "compare-declaration-tree")
        self.run, self.modules, self.blocks, self.cases = green_run()
        self.stages = [{"name": "package", "ran": False, "rc": None, "elapsed": 0.0, "command": None,
                        "why": "this run has no module that needs packaged artifacts"}]
        self.perfs = [{"module": "test_beta", "block": "whole-module", "elapsed": 31.5, "target": 30.0,
                       "rc": 0, "cases": 1}]

    def _write(self, name, contract, utc="2026-10-01T10:00:00Z"):
        cells = header_cells(exe_of(self.tree), utc=utc, contract=contract)
        return write_text(os.path.join(self.dir, name),
                          jsonl_text(cells, self.run, self.modules, self.blocks, self.cases,
                                     stages=self.stages, perfs=self.perfs))

    def test_the_structured_cell_maps_every_clause_it_names(self):
        contract = readings.compare_contract(
            readings.load_run(self._write("structured.jsonl", CONTRACT_CELL)))
        self.assertEqual(contract["shape"], readings.COMPARE_SHAPE_JSON, "%r" % (contract,))
        self.assertEqual(contract["unmatched"], [],
                         "every clause the writer own declaration names has to be mapped by the reader: %r"
                         % (contract["unmatched"],))
        self.assertEqual(contract["elapsed_kinds"], ["run", "block", "case"])
        self.assertTrue(contract["ignore_header"] and contract["block_rows"]
                        and contract["skip_census_lines"] and contract["ran_lines"], "%r" % (contract,))
        self.assertEqual(contract["silent_rows"], ["PERF", "STAGE"])
        self.assertTrue(contract["note"],
                        "the human sentence travels with the declaration: %r" % (contract,))

    def test_the_two_renderings_of_one_declaration_are_one_contract(self):
        structured = readings.load_run(self._write("render-json.jsonl", CONTRACT_CELL))
        prose = readings.load_run(self._write("render-prose.jsonl", CONTRACT_PROSE,
                                             utc="2026-10-01T11:00:00Z"))
        legacy = readings.load_run(self._write("render-legacy.jsonl", LEGACY_CONTRACT,
                                             utc="2026-10-01T12:00:00Z"))
        shapes = [readings.compare_contract(item)["shape"] for item in (structured, prose, legacy)]
        self.assertEqual(shapes, [readings.COMPARE_SHAPE_JSON, readings.COMPARE_SHAPE_PROSE,
                                  readings.COMPARE_SHAPE_PROSE], "%r" % (shapes,))
        signatures = [readings.compare_contract(item)["signature"] for item in (structured, prose, legacy)]
        self.assertEqual(len(set(signatures)), 1,
                         "one declaration, one contract -- whichever way it is written: %r" % (signatures,))
        self.assertEqual(readings.compare_contract(legacy)["unmatched"], [],
                         "the sentence old readings carry names no mark this reader cannot map")

    def test_a_reading_with_the_declaration_compares_with_a_legacy_one(self):
        now = self._write("compare-json.jsonl", CONTRACT_CELL)
        then = self._write("compare-legacy.jsonl", LEGACY_CONTRACT, utc="2026-10-01T11:00:00Z")
        diff = readings.compare(readings.load_run(now), readings.load_run(then))
        self.assertTrue(diff["comparable"],
                        "the two files declare the same contract (one statement, two renderings): %r"
                        % (diff["contract_problems"],))
        self.assertTrue(diff["equivalent"], "and only the header (which is ignored) differs: %r"
                        % (diff["compared"][:4],))
        self.assertEqual(diff["rc"], 0)

    def test_a_clause_this_reader_does_not_know_is_reported_and_kept(self):
        doctored = json.loads(CONTRACT_CELL)
        doctored["ignore"]["group_by"] = "module"
        doctored["scene-count"] = 3
        path = self._write("unknown-clause.jsonl", json.dumps(doctored, ensure_ascii=False))
        contract = readings.compare_contract(readings.load_run(path))
        self.assertEqual(contract["unmatched"], ["ignore.group_by", "scene-count"],
                         "a clause this reader cannot map has to be reported (and kept, not dropped): %r"
                         % (contract,))
        self.assertEqual(contract["elapsed_kinds"], ["run", "block", "case"],
                         "the clauses it does know still map: %r" % (contract,))
        self.assertEqual(contract["signature"],
                         readings.compare_contract(readings.load_run(
                             self._write("known-only.jsonl", CONTRACT_CELL)))["signature"],
                         "an unknown clause is reported, never used to refuse the comparison")
        code, out, _err = run_tool("compare", path, self._write("plain.jsonl", CONTRACT_CELL))
        self.assertEqual(code, 0, out)
        self.assertIn("does not map", out, "the verb has to print it: %s" % out)


class TheModuleRecordIsWhatTheReaderShowsTest(unittest.TestCase):
    """模块记录自己那笔账：读者优先读它，而在它与逐条 case 行的账不一样时**点名**（形状事实）。

    正控：记录与 [CASE] 行一致 => 读者用记录上的数，并说清那是哪一种账；两份不一样的由形状事实那一句
    点名（与「file 里两份账不一样」同一类东西，不裁定谁对）。
    老读数没有那几格 => 退路是自己数 case 行，并把「这是我数的」写出来。
    """

    def setUp(self):
        self.dir = fresh_dir("module-record")
        self.tree = os.path.join(TMP, "module-record-tree")
        self.run, self.modules, self.blocks, self.cases = red_run()
        #   red_run 的 case 行：alpha 一红一过一跳，gamma 一条未判定 —— 记录照这一份写。
        self.recorded = [dict(self.modules[0], passed=1, failed=1, errored=0, skipped=1, unknown=0,
                              elapsed=3.5),
                         dict(self.modules[1], passed=0, failed=0, errored=0, skipped=0, unknown=1,
                              elapsed=1.0)]

    def _write(self, name, modules):
        cells = header_cells(exe_of(self.tree))
        return write_text(os.path.join(self.dir, name),
                          jsonl_text(cells, self.run, modules, self.blocks, self.cases))

    def test_the_recorded_account_is_used_and_a_disagreement_is_named(self):
        loaded = readings.load_run(self._write("recorded.jsonl", self.recorded))
        self.assertEqual([item["field"] for item in loaded["unknown_fields"] if item["kind"] == "module"],
                         [], "the writer own module fields have to be known to the reader")
        cells = dict((cell["module"], cell) for cell in readings.module_rows_of(loaded))
        self.assertEqual((cells["test_alpha"]["passed"], cells["test_alpha"]["failed"]), (1, 1))
        self.assertIn("module record", cells["test_alpha"]["counts_source"])
        self.assertEqual(cells["test_alpha"]["recorded_elapsed"], 3.5)
        self.assertEqual(readings.module_count_mismatches(loaded), [],
                         "these two accounts agree: %r" % (readings.module_count_mismatches(loaded),))
        doctored = [dict(self.recorded[0], failed=0), self.recorded[1]]
        other = readings.load_run(self._write("doctored.jsonl", doctored))
        problems = readings.module_count_mismatches(other)
        self.assertTrue(any("failed=0" in item and "test_alpha" in item for item in problems),
                        "the two accounts in this file disagree and that has to be named: %r" % (problems,))
        code, out, _err = run_tool("modules", self._write("doctored-2.jsonl", doctored))
        self.assertIn("account:", out, "the verb prints it as a shape fact: %s" % out)
        self.assertTrue(any("failed" in note for note in readings.verdict(other)["notes"]),
                        "and the verdict notes carry it: %r" % (readings.verdict(other)["notes"],))
        self.assertEqual(readings.verdict(other)["module_mismatches"], problems)

    def test_a_legacy_module_record_falls_back_to_the_case_rows(self):
        loaded = readings.load_run(self._write("legacy.jsonl", self.modules))
        cells = dict((cell["module"], cell) for cell in readings.module_rows_of(loaded))
        self.assertIn("case rows", cells["test_alpha"]["counts_source"],
                      "a record that carries no counts: the reader counts the rows and says so: %r"
                      % (cells["test_alpha"],))
        self.assertIsNone(cells["test_alpha"]["recorded_elapsed"])
        self.assertEqual((cells["test_alpha"]["passed"], cells["test_alpha"]["failed"]), (1, 1),
                         "and the numbers it shows are the ones it counted: %r" % (cells["test_alpha"],))
        self.assertEqual(readings.module_count_mismatches(loaded), [],
                         "nothing to compare against: that sentence must not appear for an old file")


class TheBlockRecordCarriesItsOwnSceneTest(unittest.TestCase):
    """块记录带着那一小截现场尾巴时，机读那份也答得出「红的那块最后说了什么」（--tail 读它）。"""

    def test_the_tail_recorded_in_the_file_is_what_the_machine_twin_shows(self):
        directory = fresh_dir("block-tail")
        tree = os.path.join(TMP, "block-tail-tree")
        run, modules, blocks, cases = red_run()
        tail = "the assertion failed: the reading says 4 while the source of truth says 3"
        blocks = [dict(blocks[0], log_tail=tail)] + [dict(row) for row in blocks[1:]]
        cells = header_cells(exe_of(tree))
        path = write_text(os.path.join(directory, "tail.jsonl"),
                          jsonl_text(cells, run, modules, blocks, cases))
        loaded = readings.load_run(path)
        block = [row for row in loaded["blocks"] if row["block"] == "whole-module"][0]
        self.assertEqual(readings.block_log_tail(block), tail,
                         "the recorded tail has to survive the read: %r" % (block,))
        code, out, _err = run_tool("failures", path, "--tail", "3")
        self.assertEqual(code, 1, out)
        self.assertIn(tail, out, "the tail the file records is what this twin has to show: %s" % out)
        self.assertNotIn("no transcripts at all", out, "this file does carry a scene: %s" % out)
        self.assertIn("the tail this file records", out,
                      "and it has to say where that came from: %s" % out)


# ============================ 跑档位收尾那一句：入口印的就是读者给的答案 ============================

#: 跑档位收尾那一次的假仓库里放什么：**真的**入口脚本（整份 mise-tasks/）、**真的**读数机器
#: （tools/test_readings*.py）、入口自己 import 的那几份（pin 那两份 + 整跑那张码表的实现），
#: 以及一个只写下一对孪生、然后交回一个退出码的假 runner。名单从**盘上的目录**取，不手抄。
ENTRY_REPO_TOOLS = ("pinned_python.py", "verify_python_pin.py")
#: run_all_collect 从 window_ledger 再导出窗口那一侧的账，所以这一份假仓库里也要有它 —— 少一份就在
#: import 那一句死（ModuleNotFoundError: window_ledger），判据红在一个与被测行为无关的地方。
ENTRY_REPO_TESTS = ("run_all_collect.py", "window_ledger.py", "tmp_root.py", "not_judged.py")
#: 假 runner 写下的那份读数叫什么（一对孪生的主干；写入端那一对也照这个名字落）。
ENTRY_STEM = "20261001T100000Z-fast-j2"
#: 另一个 run_id：别人（判据在块里起的嵌套整跑就是这一类）写下的那一份读数。
ENTRY_OTHER_STEM = "20261001T100500Z-pattern-j8"
#: 同一份读数被复制到**另一个名字**下时那个名字：入口不许在这两份里挑一份念。
ENTRY_ALIAS_STEM = "20261001T100000Z-fast-copy"
#: 假 runner：把判据准备好的那一对孪生搬进 build/test-results/（按环境变量还可以再摆两份），
#: 报自己写下的那一对（收尾那两行 **[FILE]**，人读那份在前），再交回指定的码。
#: 它答的是「这一跑写下了哪一份读数」，与 runner 真实做了什么无关 —— 入口收尾那一次调用要的就是这一件。
STUB_RUNNER = '''import os
import shutil
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
results = os.path.join(REPO, "build", "test-results")
os.makedirs(results, exist_ok=True)


def copy_pair(source, stem):
    for ext in ("txt", "jsonl"):
        shutil.copyfile(os.path.join(REPO, "fixture", source + "." + ext),
                        os.path.join(results, stem + "." + ext))


stem = os.environ["STUB_READING_STEM"]
copy_pair("reading", stem)
if os.environ.get("STUB_DECOY_STEM"):
    #   别人那一份：另一个 run_id，同一个结果目录（嵌套整跑就是这种局面）
    copy_pair("decoy", os.environ["STUB_DECOY_STEM"])
if os.environ.get("STUB_ALIAS_STEM"):
    #   这一份读数被复制到另一个名字下：**同一条 run_id** 落在两个名字上
    copy_pair("reading", os.environ["STUB_ALIAS_STEM"])
print("[FILE] %s (the whole run result, one line per case)" % os.path.join(results, stem + ".txt"))
print("[FILE] %s (machine readable, one record per line; the recorder that wrote the other one wrote this)"
      % os.path.join(results, stem + ".jsonl"))
sys.exit(int(os.environ.get("STUB_READING_RC") or 0))
'''


class TheEntryPointPrintsTheVerdictTheReaderGaveTest(unittest.TestCase):
    """跑档位收尾那一句：入口把这一跑写下的读数交给读数机器念，印出来的**就是它给的答案**。

    判三样：①印出来的那几行与 test_readings.verdict_lines(load_run(<同一份文件>)) 逐字相同
    （一处来源：入口不重算、也不自己拼一份判词）；②那份读数自带身份时没有猜的注脚，老读数时那一句
    如实的话还在（两向）；③收尾这一句**不改**入口自己的码（码只由 runner 决定）。
    """

    def entry_repo(self, name, with_cells=True, rc="0", decoy=False, alias=False, dirty=False):
        repo = os.path.join(TMP, name)
        shutil.rmtree(repo, ignore_errors=True)
        for part in ("tools", "mise-tasks", "build", "tests", "fixture"):
            os.makedirs(os.path.join(repo, part), exist_ok=True)
        shutil.copytree(os.path.join(ROOT, "mise-tasks"), os.path.join(repo, "mise-tasks"),
                        dirs_exist_ok=True)
        for tool in ENTRY_REPO_TOOLS:
            shutil.copyfile(os.path.join(TOOLS, tool), os.path.join(repo, "tools", tool))
        for path in sorted(glob.glob(os.path.join(TOOLS, "test_readings*.py"))):
            shutil.copyfile(path, os.path.join(repo, "tools", os.path.basename(path)))
        for part in ENTRY_REPO_TESTS:
            shutil.copyfile(os.path.join(HERE, part), os.path.join(repo, "tests", part))
        run, modules, blocks, cases = green_run()
        cells = header_cells(exe_of(repo))
        if with_cells:
            cells = cells + list(IDENTITY_CELLS)
        write_text(os.path.join(repo, "fixture", "reading.jsonl"),
                   jsonl_text(cells, run, modules, blocks, cases))
        write_text(os.path.join(repo, "fixture", "reading.txt"),
                   txt_text(cells, run, modules, blocks, cases))
        #   别人那一份读数：同一套格子，**run_id 那一格是另一个名字**（嵌套整跑写下的就是这种）。
        other = [(key, ENTRY_OTHER_STEM if key == "run_id" else value) for key, value in cells]
        write_text(os.path.join(repo, "fixture", "decoy.jsonl"), jsonl_text(other, run, modules, blocks, cases))
        write_text(os.path.join(repo, "fixture", "decoy.txt"), txt_text(other, run, modules, blocks, cases))
        write_text(os.path.join(repo, "tests", "run_all.py"), STUB_RUNNER)
        #   这棵假树是**它自己**的 git 树 —— 判据自己按构造开出来的前提：老读数没有身份那几格，读者会
        #   退回「问那份读数**所在的那棵树**」，而假仓库躺在外面那棵真 checkout 的目录里，`tree_of_exe`
        #   往上走就会走到**它** —— 于是这个用例的两个时刻（入口那一次子进程、判据自己这一次）读到的
        #   是**这台机器上别的进程刚刚做了什么**，两次能给出两个不同的答案。有了自己的仓库，那两件事
        #   就都由这条判据说了算：一个它自己的 commit、一棵按构造干净的树（dirty=True 时才故意脏）。
        write_text(os.path.join(repo, "marker.txt"), "a tracked file of this fixture, so it has something"
                                                     " to be dirty about\n")
        #   这一趟自己写下的东西（结果文件、那个 scratch 根、解释器的 __pycache__）不算「脏」：真仓的
        #   忽略表里就是这几样（同一个理由见写入端那条判据）。
        write_text(os.path.join(repo, ".gitignore"), "build/\n__pycache__/\n")
        git(repo, "init", "-q")
        git(repo, "add", "-A")
        git(repo, "-c", "user.email=fixture@example.invalid", "-c", "user.name=fixture",
            "-c", "commit.gpgsign=false", "commit", "-q", "-m", "the fixture commit for %s" % name)
        if dirty:
            write_text(os.path.join(repo, "marker.txt"),
                       "a tracked file of this fixture, so it has something to be dirty about\nan uncommitted"
                       " line\n")
        env = dict(os.environ)
        env["MMDM_PYTHON_ROOT"] = os.path.dirname(os.path.abspath(sys.executable))
        env["MMDM_BUILD_DIR"] = os.path.join(repo, "build")
        env["STUB_READING_STEM"] = ENTRY_STEM
        env["STUB_READING_RC"] = rc
        if decoy:
            env["STUB_DECOY_STEM"] = ENTRY_OTHER_STEM
        if alias:
            env["STUB_ALIAS_STEM"] = ENTRY_ALIAS_STEM
        proc = subprocess.run([sys.executable, os.path.join("mise-tasks", "test.py"), "--no-build"],
                              cwd=repo, env=env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace")
        return proc, os.path.join(repo, "build", "test-results", ENTRY_STEM + ".jsonl")

    def printed_verdict(self, out):
        """入口印的那一段：它自己的行都以 [ 开头，读数机器印的是 #… / counts:… / note:… 几种。"""
        return [line for line in out.splitlines() if line and not line.startswith("[")]

    def assert_prints_the_readers_answer(self, proc, path):
        expected = readings.verdict_lines(readings.load_run(path))
        printed = self.printed_verdict(proc.stdout)
        self.assertGreaterEqual(len(printed), 2, "the block has to carry at least the reader two lines: %r"
                                % (printed,))
        self.assertLessEqual(len(printed), 6, "that block is bounded (2 to 6 lines): %r" % (printed,))
        #   比的是两份**同源**的答案（入口印的 / 这里现读的），所以信息要一上来就说清是哪一行不一样
        #   （assertEqual 那种信息以 difflib 的标记开头，结果文件里的 reason= 那一格就读不出东西）。
        self.assertTrue(printed[:2] == expected[:2],
                        "the identity line and the counts line have to be the reader own two -- printed %r,"
                        " the reader says %r" % (printed[:2], expected[:2]))
        notes = [line for line in printed[2:] if not line.startswith("note: ...")]
        self.assertTrue(notes == expected[2:2 + len(notes)],
                        "every note it prints has to be the reader own (a prefix of them when the block is"
                        " bounded) -- printed %r, the reader says %r" % (notes, expected[2:]))
        for line in printed[2:]:
            if line.startswith("note: ..."):
                self.assertIn("more note(s)", line)
                self.assertIn("mise run readings", line, "the folded line has to point at the way to read"
                              " them all: %r" % (line,))
        return printed

    def test_the_lines_it_prints_are_the_readers_own_answer(self):
        proc, path = self.entry_repo("entry-verdict")
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertTrue(os.path.isfile(path), "the fixture reading is not there: %s" % blob)
        printed = self.assert_prints_the_readers_answer(proc, path)
        self.assertTrue(printed[0].startswith("#" + ENTRY_STEM),
                        "the first line is the identity line: %r" % (printed[0],))
        self.assertNotIn("note:", proc.stdout,
                         "this reading carries its own identity: not one guess note: %s" % proc.stdout)

    def test_a_legacy_reading_gets_the_note_and_the_block_still_matches(self):
        proc, path = self.entry_repo("entry-verdict-legacy", with_cells=False)
        repo = repo_of(path)
        #   这条臂判的是**一棵它自己造的树**：老读数没有身份那几格，读者会退回「问那份读数所在的那棵树」，
        #   所以那棵树必须是这一份夹具自己的仓库、而且按构造干净 —— 不然这一格的答案就是「这台机器上别的
        #   进程刚刚做了什么」，同一个用例的两个时刻能给出两个不同的答案（不是这一条判据能构造的事实）。
        self.assertTrue(porcelain_lines(repo) == [],
                        "the fixture tree has to be its own clean repository (with no identity cells the"
                        " reader falls back to that tree own git, so anything else makes this arm judge the"
                        " machine around it) -- the lines that make it dirty: %s"
                        % (porcelain_lines(repo),))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        expected = readings.verdict_lines(readings.load_run(path))
        self.assertTrue(any(GUESS_NOTE in line for line in expected),
                        "the legacy fixture has to carry that note for this arm to mean anything: %r"
                        % (expected,))
        printed = self.assert_prints_the_readers_answer(proc, path)
        self.assertTrue(any(line.startswith("note:") for line in printed),
                        "and the entry point prints it too: %r" % (printed,))
        head_here = git(repo, "rev-parse", "--short", "HEAD")
        self.assertIn("@" + head_here, printed[0],
                      "with no identity cells the answer has to come from **the tree this reading lives in**"
                      " (this fixture commit %s), not from the checkout around it: %r" % (head_here, printed[0]))
        self.assertIn("dirty=no", printed[0],
                      "and that tree is clean by construction (see the porcelain pin above): %r" % (printed[0],))

    def test_the_fallback_answers_with_the_tree_this_reading_lives_in(self):
        """没有身份那几格时，答案来自**这份读数所在的那棵树**：把**那一棵**弄脏，行里就是 yes。

        与上一条只差一件事：这一个夹具的树自己脏了（改了一个被它 git 盯着的文件）—— 于是「脏不脏」
        这一格只能来自这棵树，别处的状态一概与它无关。
        """
        proc, path = self.entry_repo("entry-verdict-legacy-dirty", with_cells=False, dirty=True)
        repo = repo_of(path)
        dirty_lines = porcelain_lines(repo)
        self.assertEqual(len(dirty_lines), 1,
                         "this fixture is dirty in exactly one place: %r" % (dirty_lines,))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        printed = self.printed_verdict(proc.stdout)
        self.assertGreaterEqual(len(printed), 1, "the entry has to print the reading it wrote: %s"
                                % proc.stdout)
        head_here = git(repo, "rev-parse", "--short", "HEAD")
        self.assertIn("@" + head_here, printed[0],
                      "the tree it answers with has to be **this** one: %r" % (printed[0],))
        self.assertIn("dirty=yes", printed[0],
                      "a fixture tree that is dirty has to read back as dirty (%s): %r"
                      % (dirty_lines, printed[0]))

    def test_the_entry_code_is_the_runner_code_not_the_verdicts(self):
        """收尾这一句念的是**同一趟**的读数，不是第二个判决：码只由 runner 决定（念完了才轮到码）。"""
        for rc, expected_code in (("1", 3), ("2", 3), ("3", 7)):
            proc, _path = self.entry_repo("entry-verdict-rc%s" % rc, rc=rc)
            blob = proc.stdout + proc.stderr
            self.assertEqual(proc.returncode, expected_code,
                             "the runner returned %s and the entry has to map it to %d -- the verdict block"
                             " must not change the code: %s" % (rc, expected_code, blob))
            self.assertGreaterEqual(len(self.printed_verdict(proc.stdout)), 2,
                                    "and it still prints the reading: %s" % blob)

    def test_it_finds_its_own_reading_beside_another_runs(self):
        """别人也在同一个结果目录里写读数（块里的嵌套整跑就是这种局面）：这一跑照样只认自己那一份。"""
        proc, path = self.entry_repo("entry-verdict-decoy", decoy=True)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertTrue(os.path.isfile(path), blob)
        printed = self.assert_prints_the_readers_answer(proc, path)
        self.assertTrue(printed[0].startswith("#" + ENTRY_STEM),
                        "the block has to be the reader own answer for **this** run: %r" % (printed[0],))
        self.assertNotIn(ENTRY_OTHER_STEM, proc.stdout,
                         "the other run reading is not this run own: the block must not name it: %s" % blob)

    def test_it_names_how_many_it_saw_and_prints_no_verdict_when_it_cannot(self):
        """同一条 run_id 落在**两个名字**下（被复制过一份）：数得出来 => 印一句如实的话，一个字也不猜。"""
        proc, _path = self.entry_repo("entry-verdict-alias", alias=True)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertEqual(self.printed_verdict(proc.stdout), [],
                         "two readings carry this run id: nothing that looks like a verdict may be"
                         " printed: %s" % blob)
        self.assertIn("[INFO] no verdict printed: 2 reading(s)", proc.stdout,
                      "the line has to say how many it saw: %s" % blob)
        for stem in (ENTRY_STEM, ENTRY_ALIAS_STEM):
            self.assertIn(stem, proc.stdout, "and which ones those were: %s" % blob)
