#!/usr/bin/env python3
# SELF-TEST-MODULE: mise run test -- the reader of the result files it leaves behind
"""读数机器那一半的判据：工具 tools/test_readings.py 到底读出了什么。

被判的是**测试机器自己**（它产出的结果文件怎么被读回来），不是产品；所以这一条住在**自检档**
（mise run test --tier self-test），快档与全量档都不收它。

## 它判的每一件事都成对

每个用例两臂：**正控**（好读数读得出该读出的东西）+ **反证**（同一份输入里只坏一处，读到的东西必须
跟着变，而且红里点名）。反证不是另一份夹具，而是**同一批夹具的另一臂**，所以「只动了被测的那一样」
这件事看得见：

  * 未知 kind / 未知字段：留着并报出来 <=> 静默丢掉（丢了就抓不到任何东西）；
  * 截断：不绿 + 说出被截断 <=> 静默当成一份完整读数；
  * 头部的键：缺的说缺、多的说明 <=> 假定头里有哪些键（load 那一格写入端已经删了）；
  * compare：忽略哪些字段**由 header.compare 那份契约决定** <=> 把契约拆掉之后它照样说等价
    （那说明它硬编码了一份忽略清单）；
  * 身份：commit / 脏不脏来自**那一份读数那棵树自己的** git <=> 拿当下这台机器的 HEAD 顶替
    （两个不同 commit 的树各给一份读数，它们的 commit 必须不一样）；
  * 只读：判据自己的 git 夹具在副本上；工具跑完，那份读数的字节一个都不变。

夹具是**本模块自己造的**：全在 build/test-tmp/test_readings_report/ 这一层里（tests/tmp_root.py
那个唯一落点），不进 src/fixtures，也不进任何别人拥有的目录。

## 这里不读时钟

本仓口径：tests/test_*.py 里不许取时间（时钟 / sleep / 把时长交给超时参数都不许）。所以这一份
**不**传任何 timeout、不 import time / datetime，也不量任何一处的墙钟。
"""
import ast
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

TOOL = os.path.join(TOOLS, "test_readings.py")
TMP = tmp_root.tmp_dir("test_readings_report")
FIXTURES = os.path.join(TMP, "fixtures")

#: 契约那一句**唯一**的一份在写入端（tests/run_all_collect.py）。夹具头里放的是它，不是手抄：
#: 写入端改了那句话而解析器认不出来时，本判据必须红（那正是「按字段名读、别猜」这件事的意义）。
CONTRACT = run_all_collect.COMPARE_NOTE

#: 一段输出的默认上界（需求书 §三.1：十几行以内）。这个数来自票面，不来自被测实现。
DEFAULT_OUTPUT_LINES = 15


# ============================ 夹具 ============================

def write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    return path


def header_cells(exe, **overrides):
    """头部那几格（写入端今天发的那一批；compare 那一格放的是**真的**那一句）。"""
    cells = [
        ("tier", overrides.pop("tier", "fast")),
        ("jobs", "2 (planned concurrency 2)"),
        ("pattern", "test_*.py"),
        ("exe", exe),
        ("exe-mtime", overrides.pop("exe-mtime", "2026-10-01 10:00:00")),
        ("stale", overrides.pop("stale", "the build inputs are not newer than it (nothing under src/ is)")),
        ("utc", overrides.pop("utc", "2026-10-01T10:00:00Z")),
        ("perf-target", "30s"),
        ("stall-timeout", "360s"),
        ("prestage", "not run (this run has no module that needs packaged artifacts)"),
        ("prestage-command", "(not run)"),
        ("collected", overrides.pop("collected", "3 cases (tier=fast; 2 modules)")),
        ("not-run", overrides.pop("not-run", "full tier 1 cases (modules: test_gamma) (run them with: mise run test --tier full)")),
    ]
    extra = overrides.pop("contract", CONTRACT)
    if extra is not None:
        cells.append(("compare", extra))
    for key in list(overrides):
        cells.append((key, overrides.pop(key)))
    return cells


def jsonl_text(cells, run, modules, blocks, cases, extras=(), stages=(), perfs=(), work=None):
    """一份机读孪生：header 一条 + run 一条 + stage/perf + module/block + case（写入端的顺序）。

    extras 是 (kind, fields) 对（例如一条未知 kind 的记录），插在 module 记录之前。
    work 是整跑那一行（[PERF] 的第二个生产者）：写入端把它紧排在 run 记录后面，所以这里也排在**所有
    stage / perf / module 记录之前**（与 txt_text 的顺序是同一个顺序 —— 两份孪生逐条读回同一份读数）。
    """
    lines = [json.dumps({"kind": "header", "fields": dict(cells)}, ensure_ascii=False)]
    if run is not None:
        lines.append(json.dumps(dict({"kind": "run"}, **run), ensure_ascii=False))
    if work is not None:
        lines.append(json.dumps(dict({"kind": "perf"}, **dict(work)), ensure_ascii=False))
    for kind, fields in extras:
        lines.append(json.dumps(dict({"kind": kind}, **dict(fields)), ensure_ascii=False))
    for record in stages:
        lines.append(json.dumps(dict({"kind": "stage"}, **dict(record)), ensure_ascii=False))
    for record in perfs:
        lines.append(json.dumps(dict({"kind": "perf"}, **dict(record)), ensure_ascii=False))
    for record in modules:
        lines.append(json.dumps(dict({"kind": "module"}, **dict(record)), ensure_ascii=False))
    for record in blocks:
        lines.append(json.dumps(dict({"kind": "block"}, **dict(record)), ensure_ascii=False))
    for record in cases:
        lines.append(json.dumps(dict({"kind": "case"}, **dict(record)), ensure_ascii=False))
    return "\n".join(lines) + "\n"


def txt_text(cells, run, modules, blocks, cases, transcripts=(), end_marker=True, stages=(), perfs=(),
             deaths=(), work=None):
    """一份人读孪生：头部、[RESULT-BEGIN]、逐行记录、转录、[RESULT-END]。

    形状照写入端 ResultRecorder.text_lines()（不抄它的代码，只抄它写出来的形状）。
    """
    lines = ["[HEADER]"]
    lines += ["%s = %s" % (key, value) for key, value in cells]
    lines.append("[RESULT-BEGIN]")
    if run is not None:
        lines.append("[RUN] tier=%s jobs=%s elapsed=%.1fs cases=%d pass=%d fail=%d error=%d skip=%d unknown=%d"
                     % (run["tier"], run["jobs"], run["elapsed"], run["cases"], run["passed"],
                        run["failed"], run["errored"], run["skipped"], run["unknown"]))
    if work is not None:
        #   整跑那一行紧跟 [RUN]（写入端 ResultRecorder.text_lines 的排法）。
        lines.append("[PERF] run work=%.1fs blocks=%d floor=%.1fs (a hint, not a verdict)"
                     % (work["work"], work["blocks"], work["floor"]))
    for record in stages:
        lines.append("[STAGE] name=%s ran=%d rc=%s elapsed=%.1fs command=%s why=%s"
                     % (record["name"], 1 if record["ran"] else 0, record["rc"], record["elapsed"],
                        record["command"] or "(none)", record["why"]))
    for record in modules:
        budget = "-" if record["cold_start_budget"] is None else str(record["cold_start_budget"])
        lines.append("[MODULE] module=%s cases=%d blocks=%d window_cold_starts=%d window_cold_start_budget=%s"
                     % (record["module"], record["cases"], record["blocks"],
                        record["window_cold_starts"], budget))
    for record in blocks:
        lines.append("[BLOCK] module=%s block=%s pid=%s rc=%s elapsed=%.1fs cases=%d"
                     % (record["module"], record["block"], record["pid"], record["rc"],
                        record["elapsed"], record["cases"]))
        #   **死掉的那一块紧跟它自己的 [BLOCK] 行多一行**（写入端 ResultRecorder.text_lines 的排法）。
        for death in deaths:
            if (death["module"], death["block"]) == (record["module"], record["block"]):
                lines.append("[BLOCK-DEATH] module=%s block=%s rc=%s died_on=%s output=%s transcript=%s"
                             % (death["module"], death["block"], death["rc"], death["died_on"],
                                death["output"], death["transcript"]))
    for record in perfs:
        lines.append("[PERF] module=%s block=%s elapsed=%.1fs target=%.1fs rc=%s cases=%d"
                     " (a hint, not a verdict)"
                     % (record["module"], record["block"], record["elapsed"], record["target"],
                        record["rc"], record["cases"]))
    for record in cases:
        reason = "" if not record["reason"] else " reason=%s" % record["reason"]
        elapsed = "unknown" if record["elapsed"] is None else "%.3fs" % record["elapsed"]
        lines.append("[CASE] module=%s case=%s status=%s elapsed=%s%s"
                     % (record["module"], record["case"], record["status"], elapsed, reason))
    for chunk in transcripts:
        lines.append("----- %s / %s -----" % (chunk["module"], chunk["block"]))
        lines.extend(chunk["lines"])
    if end_marker:
        lines.append("[RESULT-END]")
    return "\n".join(lines) + "\n"


def green_run(count=3, tier="fast"):
    """一份全绿的读数（两个模块、两个块、count 条通过）。"""
    modules = [
        {"module": "test_alpha", "cases": count - 1, "blocks": 1, "window_cold_starts": 0,
         "cold_start_budget": None, "status": "ran"},
        {"module": "test_beta", "cases": 1, "blocks": 1, "window_cold_starts": 3,
         "cold_start_budget": 7, "status": "ran"},
    ]
    blocks = [
        {"module": "test_alpha", "block": "whole-module", "pid": 4242, "rc": 0, "elapsed": 1.25,
         "cases": count - 1, "status": "ran"},
        {"module": "test_beta", "block": "whole-module", "pid": 4243, "rc": 0, "elapsed": 2.5,
         "cases": 1, "status": "ran"},
    ]
    cases = []
    for index in range(count - 1):
        cases.append({"case": "test_alpha.AlphaTest.test_%02d" % index, "status": "pass", "reason": "",
                      "elapsed": 0.5 + index, "module": "test_alpha"})
    cases.append({"case": "test_beta.BetaTest.test_the_only_one", "status": "pass", "reason": "",
                  "elapsed": 2.5, "module": "test_beta"})
    run = {"tier": tier, "jobs": 2, "elapsed": 12.5, "cases": count, "passed": count, "failed": 0,
           "errored": 0, "skipped": 0, "unknown": 0}
    return run, modules, blocks, cases


DEAD_BLOCK = {"module": "test_alpha", "block": "retry", "pid": None, "rc": 1, "elapsed": 2.0,
              "cases": 0, "status": "unknown"}
#: 「死得看得见」那一族的现场（票 load/02）：块记录自己多这五格，人读那份多 [BLOCK-DEATH] 那一行、
#: 外加转录里的 [BLOCK-SCENE]。**名字取自写入端自己的 record_block() 调用**（见
#: TheDeadBlockIsAShapeFactTest.test_the_writers_own_block_fields_are_all_known：那一条判据把这张
#: 表与 tests/run_all_report.py 里那一次调用钉在一起，谁加了第六格，这里当场红）。
DEAD_ON = "test_alpha.AlphaTest.test_03"
DEATH_ROW = {"module": "test_alpha", "block": "retry", "rc": 1, "died_on": DEAD_ON,
             "output": "last words of that block on stdout",
             "transcript": r"C:\tmp\retry.transcript.txt"}
SCENE_PROBLEM = "the scene could not be written: [Errno 13] Permission denied"
DIED_BLOCK = {"module": "test_alpha", "block": "retry", "pid": 4244, "rc": 1, "elapsed": 2.0,
              "cases": 0, "status": "unknown", "dead": True, "died_on": DEAD_ON,
              "output": DEATH_ROW["output"], "transcript": DEATH_ROW["transcript"],
              "scene_problems": [SCENE_PROBLEM]}
LONG_REASON = ("the assertion failed: the reading says 4 while the source of truth says 3 -- and this"
               " reason is deliberately long so that a reader that truncates it is caught right here")
RED_CASE = {"case": "test_alpha.AlphaTest.test_00", "status": "fail", "reason": LONG_REASON,
            "elapsed": 3.5, "module": "test_alpha"}


def red_run():
    """一份有红的读数：一条 fail（长理由）、一条 skip、一条 unknown、一块 0 例 rc=1 的块。"""
    run = {"tier": "fast", "jobs": 2, "elapsed": 33.0, "cases": 5, "passed": 2, "failed": 1,
           "errored": 0, "skipped": 1, "unknown": 1}
    modules = [
        {"module": "test_alpha", "cases": 4, "blocks": 2, "window_cold_starts": 0,
         "cold_start_budget": None, "status": "ran"},
        {"module": "test_gamma", "cases": 1, "blocks": 1, "window_cold_starts": 2,
         "cold_start_budget": 1, "status": "ran"},
    ]
    blocks = [
        {"module": "test_alpha", "block": "whole-module", "pid": 4242, "rc": 1, "elapsed": 3.5,
         "cases": 3, "status": "ran"},
        dict(DEAD_BLOCK),
        {"module": "test_gamma", "block": "whole-module", "pid": 4243, "rc": 0, "elapsed": 1.0,
         "cases": 1, "status": "ran"},
    ]
    cases = [
        dict(RED_CASE),
        {"case": "test_alpha.AlphaTest.test_01", "status": "pass", "reason": "", "elapsed": 0.25,
         "module": "test_alpha"},
        {"case": "test_alpha.AlphaTest.test_02", "status": "skip",
         "reason": "build/portable-build/mmdm.exe is missing (it is not there)", "elapsed": None,
         "module": "test_alpha"},
        {"case": "test_gamma.GammaTest.test_the_only_one", "status": "unknown",
         "reason": "the worker died with rc=1 before it handed a case list back", "elapsed": None,
         "module": "test_gamma"},
    ]
    return run, modules, blocks, cases


def fresh_dir(name):
    """这个判据自己的一个小目录（在它自己的临时根里）：**每个用例类一个**，每次都从空的开始。

    一个类一个目录是必须的：latest / find / timing 那些动词看的是**整个目录**，几个类共用一个目录
    时后一个类造的文件会改变前一个类看到的东西（那样这条判据就不知道自己判的是哪一份现场了）。
    """
    path = os.path.join(TMP, name)
    shutil.rmtree(path, ignore_errors=True)
    os.makedirs(path, exist_ok=True)
    return path


def exe_of(tree):
    return os.path.join(tree, "build", "mmdm.exe")


def write_green_twins(directory, tree, stem="20261001T100000Z-fast-j2", count=3, tier="fast",
                      **header_overrides):
    """同一个 run 的两份孪生（人读那份与机读那份同源：同一批记录，两种渲染）。"""
    run, modules, blocks, cases = green_run(count=count, tier=tier)
    cells = header_cells(exe_of(tree), tier=tier, **header_overrides)
    jsonl = write_text(os.path.join(directory, stem + ".jsonl"),
                       jsonl_text(cells, run, [dict(m) for m in modules], [dict(b) for b in blocks],
                                  [dict(c) for c in cases]))
    txt = write_text(os.path.join(directory, stem + ".txt"),
                     txt_text(cells, run, [dict(m) for m in modules], [dict(b) for b in blocks],
                              [dict(c) for c in cases]))
    return jsonl, txt


def run_tool(*args, cwd=None):
    """跑被测 CLI（**不**传超时参数：本仓口径里 tests/test_*.py 不许把时长交给超时参数）。"""
    proc = subprocess.run([sys.executable, TOOL] + [str(item) for item in args],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=cwd)
    return proc.returncode, proc.stdout, proc.stderr


def git(tree, *args):
    """判据自己算期望值时用的 git（不经过被测实现）。"""
    proc = subprocess.run(["git", "-C", tree] + list(args), capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise AssertionError("the fixture's own git could not run (rc=%d): %s"
                             % (proc.returncode, proc.stderr.strip()))
    return proc.stdout.strip()


def make_git_tree(name, dirty=False):
    """一棵**真的** git 树（判据自己的夹具）：一个 commit，(dirty=True 时)再改一个被跟踪的文件。

    两棵树的内容与提交信息**按名字各不相同** —— 不然两个 commit 的 sha 会一模一样（同样的内容
    + 同样的作者 + 同一秒的提交时间 = 同一个对象），而「两份读数报出两个不同的 commit」正是这条
    判据要判的那件事。
    """
    tree = os.path.join(TMP, name)
    shutil.rmtree(tree, ignore_errors=True)
    os.makedirs(os.path.join(tree, "src"), exist_ok=True)
    write_text(os.path.join(tree, "src", "thing.txt"), "the first line of %s\n" % name)
    os.makedirs(os.path.join(tree, "build"), exist_ok=True)
    git(tree, "init", "-q")
    git(tree, "add", "-A")
    git(tree, "-c", "user.email=fixture@example.invalid", "-c", "user.name=fixture",
        "-c", "commit.gpgsign=false", "commit", "-q", "-m", "the fixture commit for %s" % name)
    if dirty:
        write_text(os.path.join(tree, "src", "thing.txt"),
                   "the first line of %s\nand a second one\n" % name)
    return tree

def repo_of(path):
    """那份读数所在的假树：…/<repo>/build/test-results/<stem>.<ext> -> …/<repo>。"""
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(path))))


def porcelain_lines(repo):
    """那棵树（**它自己**）现在脏在哪几行 —— 前提要按构造开出来，红的时候也说得清是哪一行。"""
    return [line for line in git(repo, "status", "--porcelain").splitlines() if line.strip()]

# ============================ 判据 ============================


class TheReaderKeepsWhatItDoesNotKnowTest(unittest.TestCase):
    """未知 kind 与未知字段：报出来并保留 —— 静默丢掉的那些，判据一条也抓不到。"""

    def test_an_unknown_kind_and_an_unknown_field_survive_the_read(self):
        directory = fresh_dir("unknown")
        tree = os.path.join(TMP, "unknown-tree")
        run, modules, blocks, cases = green_run()
        cells = header_cells(exe_of(tree))
        galaxy = {"kind": "galaxy", "module": "test_alpha", "brightness": 11, "note": "a kind this reader has never seen"}
        cases = [dict(row) for row in cases]
        cases[0]["mystery"] = 7
        path = write_text(os.path.join(directory, "unknown.jsonl"),
                          jsonl_text(cells, run, modules, blocks, cases, extras=[("galaxy", galaxy)]))
        loaded = readings.load_run(path)
        kinds = [item["kind"] for item in loaded["unknown_kinds"]]
        self.assertEqual(kinds, ["galaxy"],
                         "the unknown kind must be reported (kept record) -- got %r; a reader that drops it"
                         " cannot be told apart from one that never saw it" % (kinds,))
        self.assertEqual(loaded["unknown_kinds"][0]["fields"].get("brightness"), 11,
                         "the unknown kind's own fields must survive verbatim, got %r"
                         % (loaded["unknown_kinds"][0]["fields"],))
        fields = [item["field"] for item in loaded["unknown_fields"] if item["kind"] == "case"]
        self.assertIn("mystery", fields,
                      "an unknown field on a **known** kind must be reported, got %r" % (fields,))
        self.assertEqual(loaded["cases"][0].get("mystery"), 7,
                         "the unknown field must be kept on the record it came from, got %r"
                         % (loaded["cases"][0],))
        self.assertTrue(any("galaxy" in problem for problem in loaded["problems"]),
                        "the problems must name the unknown kind so a reader of the tool sees it: %r"
                        % (loaded["problems"],))
        code, out, _err = run_tool("verdict", path)
        self.assertIn("galaxy", out, "the CLI output must say that a record of unknown kind was kept: %s" % out)
        self.assertEqual(code, 0, "an unknown kind does not make the reading red (the counts are the run"
                                  " record's): rc=%d" % code)


class TheTruncatedFileIsNotGreenTest(unittest.TestCase):
    """被截断的文件：不是绿，而且要说出来 —— 静默当成完整读数是最坏的一种绿。"""

    def setUp(self):
        self.dir = fresh_dir("truncated")
        self.tree = os.path.join(TMP, "truncated-tree")
        run, modules, blocks, cases = red_run()
        cells = header_cells(exe_of(self.tree))
        whole = jsonl_text(cells, run, modules, blocks, cases)
        self.cut = write_text(os.path.join(self.dir, "truncated.jsonl"), whole[:int(len(whole) * 0.7)])
        self.whole = write_text(os.path.join(self.dir, "whole.jsonl"),
                                jsonl_text(cells, run, modules, blocks, cases))
        self.txt_cut = write_text(os.path.join(self.dir, "truncated.txt"),
                                  txt_text(cells, run, modules, blocks, cases, end_marker=False))

    def test_the_cut_is_named_and_the_reading_is_not_green(self):
        loaded = readings.load_run(self.cut)
        self.assertFalse(loaded["ends_with_newline"], "the cut file must be seen as unterminated")
        self.assertTrue(loaded["truncated"], "a file whose tail was cut must be reported as truncated")
        self.assertTrue(loaded["problems"], "the cut has to be named in the problems: %r" % (loaded["problems"],))
        self.assertTrue(readings.load_run(self.whole)["truncated"] is False,
                        "the control arm: the same reading **not** cut must not be called truncated")
        report = readings.verdict(loaded)
        self.assertFalse(report["green"], "a truncated reading must not be called green")
        self.assertEqual(report["rc"], 1, "a truncated reading exits 1 (never 0)")
        self.assertTrue(any("truncated" in note for note in report["notes"]),
                        "the verdict's notes must say the file looks truncated: %r" % (report["notes"],))

    def test_a_txt_twin_without_its_end_marker_is_not_green_either(self):
        loaded = readings.load_run(self.txt_cut)
        self.assertTrue(loaded["truncated"],
                        "the human twin always ends with [RESULT-END]; without it the file is truncated")
        self.assertEqual(readings.verdict(loaded)["rc"], 1, "a truncated text reading cannot be green")
        rows = readings.case_rows_in_order(loaded)
        self.assertEqual(len(rows), 4,
                         "the rows before the cut are still read (nothing is thrown away wholesale): %d"
                         % len(rows))


class TheHeaderIsAFreeBagTest(unittest.TestCase):
    """头部那一袋键：缺的说缺、多的说明 —— 不许假定它有哪些键（load 那一格写入端已经删了）。"""

    def setUp(self):
        self.dir = fresh_dir("header")
        self.tree = os.path.join(TMP, "header-tree")

    def test_the_retired_cell_is_kept_and_the_missing_ones_are_said_as_missing(self):
        run, modules, blocks, cases = green_run()
        cells = header_cells(exe_of(self.tree))
        cells.insert(4, ("load", "not declared (cpu_count=14; whoever ran this should use $MMDM_TEST_LOAD)"))
        cells.append(("cpu-count-from-the-future", "12"))
        path = write_text(os.path.join(self.dir, "old.txt"),
                          txt_text(cells, run, modules, blocks, cases))
        loaded = readings.load_run(path)
        self.assertIn("load", loaded["header"], "an old reading's retired cell must be kept, not dropped")
        self.assertEqual(loaded["header_retired"], ["load"],
                         "the cell the writer retired has to be named as retired (kept, and said to be old):"
                         " %r" % (loaded["header_retired"],))
        self.assertEqual(loaded["header_unexpected"], ["cpu-count-from-the-future"],
                         "a cell this reader has never heard of must be reported and kept: %r"
                         % (loaded["header_unexpected"],))
        for name in ("run_id", "checkout", "head", "dirty"):
            self.assertIn(name, loaded["header_absent"],
                          "a cell the reader asks for and the file does not carry must be reported as"
                          " missing: %r is not in %r" % (name, loaded["header_absent"]))
        report = readings.verdict(loaded)
        self.assertEqual(report["header_fallback"].get("run_id"),
                         readings.HEADER_FALLBACK["run_id"],
                         "every missing cell must come with how the reader falls back, got %r"
                         % (report["header_fallback"],))
        self.assertEqual(report["identity"]["run_id_source"], "the result file name (no run_id cell)",
                         "with no run_id cell the identity must say where the run id came from: %r"
                         % (report["identity"]["run_id_source"],))
        code, out, _err = run_tool("verdict", path)
        self.assertEqual(code, 0, "the old text-only reading is green: rc=%d stderr=%s" % (code, _err))
        self.assertTrue(out.startswith("#" + os.path.splitext(os.path.basename(path))[0]),
                        "the first line must be the identity line #run_id ...: %r" % out.splitlines()[:1])

    def test_a_txt_only_reading_is_an_old_reading_not_a_missing_one(self):
        run, modules, blocks, cases = green_run()
        cells = header_cells(exe_of(self.tree))
        path = write_text(os.path.join(self.dir, "20261001T090000Z-fast-j2.txt"),
                          txt_text(cells, run, modules, blocks, cases))
        self.assertFalse(os.path.isfile(os.path.splitext(path)[0] + ".jsonl"),
                         "the fixture has to be text-only (that is the point of this arm)")
        loaded = readings.load_run(path)
        self.assertEqual(loaded["format"], "txt", "the reader must accept the human twin on its own")
        self.assertEqual(len(loaded["cases"]), 3, "the rows of the human twin must be read")
        self.assertEqual(loaded["format_version"], None,
                         "today's format carries no version cell and the reader says so (None), got %r"
                         % (loaded["format_version"],))
        self.assertTrue(os.path.basename(readings.twin_path(loaded)).endswith(".jsonl"),
                        "the twin path points at the machine-readable twin next door")


class TheHeaderVerdictCellIsItsOwnWordTest(unittest.TestCase):
    """头部那一格 verdict（票 load/03）：读成一格、**不重算**，而它的词就是它要说的事。

    这一格为什么值得单判：五个计数里「没有判定」（没有 fail/error，有 unknown）与「判定为否」
    （有 fail/error）**长得不一样也长得一样** —— 长得一样的是「都不是绿」。区别只有这一格写得出。
    """

    def setUp(self):
        self.dir = fresh_dir("verdict-cell")
        self.tree = os.path.join(TMP, "verdict-cell-tree")

    def green_twins(self, **cells):
        """一份全绿的真读数 + 头部那一格（不传就一格都不加）。"""
        return write_green_twins(self.dir, self.tree, stem="20261001T100000Z-fast-j2", **cells)

    def test_the_cell_is_read_as_a_cell_and_kept(self):
        jsonl, _txt = self.green_twins(verdict="product-red")
        loaded = readings.load_run(jsonl)
        self.assertNotIn("verdict", loaded["header_unexpected"],
                         "the cell the writer emits today must be read as a cell, not reported as an"
                         " unexpected one: %r" % (loaded["header_unexpected"],))
        self.assertEqual(loaded["header"]["verdict"], "product-red",
                         "the cell's own value must be kept as written: %r" % (loaded["header"].get("verdict"),))
        report = readings.verdict(loaded)
        self.assertEqual((report["header_verdict"], report["header_verdict_word"]), ("product-red", "product-red"),
                         "the report must carry the cell and its word for --json consumers: %r"
                         % ({k: report[k] for k in ("header_verdict", "header_verdict_word")},))
        code, out, _err = run_tool("verdict", jsonl, "--json")
        payload = json.loads(out)
        self.assertEqual(payload["header_verdict_word"], "product-red",
                         "and the word must survive the JSON exit: %r" % (payload.get("header_verdict_word"),))
        self.assertEqual(code, 1, "the cell says product-red, so this is not green: rc=%d" % code)

    def test_a_run_that_decided_nothing_is_not_green(self):
        """反证臂：计数全绿 + 那一格说「没判定」⇒ **不许**叫绿（计数自己看不出这一件事）。"""
        control = os.path.join(self.dir, "control")
        os.makedirs(control, exist_ok=True)
        plain = write_green_twins(control, self.tree, stem="20261001T100000Z-fast-j2")
        code, out, _err = run_tool("verdict", plain[0])
        self.assertEqual(code, 0, "the positive control: the same counts with no cell are green (rc=%d)" % code)
        for word in ("no-verdict", "nothing-ran"):
            other = os.path.join(self.dir, word)
            os.makedirs(other, exist_ok=True)
            path = write_green_twins(other, self.tree, stem="20261001T100000Z-fast-j2", verdict=word)
            loaded = readings.load_run(path[0])
            counts = readings.run_counts(loaded)
            self.assertEqual([counts.get(name) for name in ("failed", "errored", "unknown")], [0, 0, 0],
                             "the fixture's counts must be green, otherwise this arm proves nothing: %r" % (counts,))
            self.assertFalse(readings.is_green(loaded),
                             "a run whose own verdict cell says %r must not be called green" % word)
            code, out, _err = run_tool("verdict", path[0])
            self.assertEqual(code, 1, "and it exits 1: word=%s rc=%d" % (word, code))
            self.assertIn("=> not green", out, "the counts line still says not green: %s" % out)
            self.assertIn(word, out, "and the cell's own word is printed beside it: %s" % out)
            self.assertTrue(any("not one case" in note or "nothing was judged" in note or "no module ran" in note
                                for note in readings.verdict(loaded)["notes"]),
                            "the notes must say what that word means in a sentence: %r"
                            % (readings.verdict(loaded)["notes"],))

    def test_the_two_words_are_told_apart_by_every_verb_that_prints_a_verdict(self):
        """no-verdict（没人判定过）与 product-red（判定为否）在**每一个印判决的动词**里都分得开。"""
        paths = {}
        for word in ("product-red", "no-verdict"):
            directory = os.path.join(self.dir, word)
            os.makedirs(directory, exist_ok=True)
            paths[word] = write_green_twins(directory, self.tree, stem="20261001T100000Z-fast-j2", verdict=word)[0]
        for verb in ("verdict", "failures", "modules"):
            seen = {}
            for word, path in paths.items():
                code, out, _err = run_tool(verb, path)
                self.assertIn(word, out,
                              "%s must print the cell's own word (%s): %s" % (verb, word, out))
                seen[word] = out
            self.assertNotEqual(seen["product-red"], seen["no-verdict"],
                                "%s printed the same thing for two different words: %s"
                                % (verb, seen["product-red"]))

    def test_the_words_are_the_writers_own_code_table(self):
        """四个词与写入端那张码表是**同一份**：写入端自己加一个词、改一个词，这里当场红。

        名字与值都从 tests/run_all_report.py 里读（那是写入端那张唯一实现的表），抄散文不算数。
        """
        source = os.path.join(os.path.dirname(TOOLS), "tests", "run_all_report.py")
        with open(source, encoding="utf-8") as handle:
            body = handle.read()
        words = {}
        for node in ast.walk(ast.parse(body)):
            if not isinstance(node, ast.Assign):
                continue
            for target in node.targets:
                if (isinstance(target, ast.Name) and target.id.startswith("RUN_VERDICT_")
                        and isinstance(node.value, ast.Constant)):
                    words[target.id] = node.value.value
        self.assertEqual(sorted(words.values()), sorted(readings.RUN_VERDICT_MEANING),
                         "the reader's four words must be exactly the writer's four (one code table, two"
                         " readers); the writer has %r, the reader has %r"
                         % (sorted(words.values()), sorted(readings.RUN_VERDICT_MEANING)))
        self.assertIn(readings.RUN_VERDICT_NOT_RECORDED, body,
                      "the writer's own word for 'this cell carries no verdict' must be the one the reader"
                      " knows it by: %r" % (readings.RUN_VERDICT_NOT_RECORDED,))

    def test_an_unexpected_cell_and_an_unexpected_word_are_still_reported(self):
        """这一格**不是**白名单：没见过的格子照旧报出来，没见过的词照旧原样留着、不许硬套判词。"""
        jsonl, _txt = self.green_twins(**{"verdict": "verdict-of-doom", "scene-count": "3"})
        loaded = readings.load_run(jsonl)
        self.assertEqual(loaded["header_unexpected"], ["scene-count"],
                         "a cell this reader has never heard of must still be reported (kept too): %r"
                         % (loaded["header_unexpected"],))
        self.assertEqual(loaded["header"]["scene-count"], "3",
                         "and kept in the header bag: %r" % (loaded["header"],))
        report = readings.verdict(loaded)
        self.assertIsNone(report["header_verdict_word"],
                          "a word this reader does not know must not be mapped onto a verdict: %r"
                          % (report.get("header_verdict_word"),))
        self.assertEqual(report["header_verdict"], "verdict-of-doom",
                         "the raw value is kept as written: %r" % (report.get("header_verdict"),))
        self.assertTrue(report["green"],
                        "and an unknown word does not veto the counts (the reader does not invent a verdict"
                        " out of a word it cannot read): %r" % (report["notes"],))
        code, out, _err = run_tool("verdict", jsonl)
        self.assertEqual(code, 0, "the control: the counts are all green, rc=%d" % code)
        self.assertIn("verdict=verdict-of-doom", out,
                      "the output must show the raw word (no invented verdict): %s" % out)
        self.assertIn("does not know", out, "and say that this reader cannot read that word: %s" % out)


class TheDeadBlockIsAShapeFactTest(unittest.TestCase):
    """一块 0 例 rc=1 的块：只给形状事实，永不裁定 flaky。"""

    def setUp(self):
        self.dir = fresh_dir("red")
        self.tree = os.path.join(TMP, "red-tree")
        run, modules, blocks, cases = red_run()
        cells = header_cells(exe_of(self.tree))
        self.path = write_text(os.path.join(self.dir, "red.jsonl"),
                              jsonl_text(cells, run, modules, blocks, cases))
        self.txt = write_text(os.path.join(self.dir, "red.txt"),
                              txt_text(cells, run, modules, blocks, cases,
                                       transcripts=[{"module": "test_alpha", "block": "retry",
                                                     "lines": ["[UNKNOWN] the worker died with rc=1",
                                                               "Traceback (most recent call last):",
                                                               "  File \"x.py\", line 1, in <module>",
                                                               "SystemExit: 1"]}]))

    def test_the_dead_block_is_kept_and_named_with_its_shape(self):
        loaded = readings.load_run(self.path)
        dead = [row for row in loaded["blocks"] if (row.get("cases") or 0) == 0]
        self.assertEqual(len(dead), 1, "the 0-case block must be kept (never dropped): got %d" % len(dead))
        self.assertEqual(dead[0]["rc"], 1, "its rc must be read as recorded, got %r" % (dead[0]["rc"],))
        self.assertIsNone(dead[0]["pid"], "a block that never got a pid records null, got %r" % (dead[0]["pid"],))
        code, out, _err = run_tool("not-run", self.path, "--all")
        self.assertEqual(code, 1, "the reading has non-passing cases, so the verb exits 1 (rc=%d)" % code)
        self.assertIn("rc=1", out, "the dead block's rc must be visible in the output: %s" % out)
        self.assertIn("cases=0", out, "the dead block's case count must be visible: %s" % out)
        self.assertIn("not recorded in this file", out,
                      "the reader must say which of the flaky questions this file cannot answer: %s" % out)
        self.assertNotIn("flaky", out.lower(),
                         "the reader never rules anything flaky (it gives shape facts only): %s" % out)

    def test_the_tail_comes_from_the_human_twin_only(self):
        code, out, _err = run_tool("failures", self.txt, "--tail", "3")
        self.assertEqual(code, 1, "this reading has a failure: rc=%d" % code)
        self.assertIn("SystemExit: 1", out, "the transcript tail of that block must be printed: %s" % out)
        code, out, _err = run_tool("failures", self.path, "--tail", "3")
        self.assertEqual(code, 1, "same reading, machine-readable twin: rc=%d" % code)
        self.assertIn("no transcripts at all", out,
                      "the machine-readable twin has no transcripts and the reader must say so instead of"
                      " pretending: %s" % out)

    def test_the_dead_blocks_own_fields_are_known_kept_and_visible_in_json(self):
        """票 load/02 那五格：认得（不许报成未知字段）、留着、并且 --json 里读得到。

        「认得」这件事有个反面：写入端自带的那几格如果落进 unknown_fields，那 reader 就是在用噪声
        换事实（grep died_on 的人只看到一句「这个字段我不认识」）。正面之外还要看到 --json 那一支：
        died_on 是这一族里最值钱的一格，消费者要能直接拿到它，而不是从一句话里啃出来。
        """
        directory = fresh_dir("dead-block")
        tree = os.path.join(TMP, "dead-block-tree")
        run, modules, blocks, cases = red_run()
        blocks = [dict(row) for row in blocks]
        blocks[1] = dict(DIED_BLOCK)
        cells = header_cells(exe_of(tree))
        path = write_text(os.path.join(directory, "dead.jsonl"),
                          jsonl_text(cells, run, modules, blocks, cases))
        loaded = readings.load_run(path)
        reported = [item["field"] for item in loaded["unknown_fields"] if item["kind"] == "block"]
        self.assertEqual(reported, [],
                         "not one of the writer's own block fields may be reported as unknown, got %r"
                         " (the field table lives in tools/test_readings_model.py)" % (reported,))
        block = [row for row in loaded["blocks"] if row.get("block") == "retry"][0]
        self.assertEqual(block["died_on"], DEAD_ON, "died_on must be read as recorded, got %r" % (block,))
        self.assertIs(block["dead"], True, "dead is a recorded boolean, got %r" % (block["dead"],))
        self.assertEqual(block["scene_problems"], [SCENE_PROBLEM],
                         "scene_problems must be kept as the writer wrote it, got %r" % (block,))
        code, out, _err = run_tool("not-run", path, "--json")
        self.assertEqual(code, 1, "this reading has a non-passing block: rc=%d" % code)
        payload = json.loads(out)
        rows = [row for row in payload["rows"] if row["class"] == "block"]
        by_item = dict((row["item"], row) for row in rows)
        self.assertEqual(by_item["test_alpha/retry"]["died_on"], DEAD_ON,
                         "a --json consumer must get died_on as its own field, got %r" % (rows,))
        self.assertEqual(by_item["test_alpha/retry"]["scene_problems"], [SCENE_PROBLEM],
                         "and the scene problems with it, got %r" % (by_item["test_alpha/retry"],))
        self.assertIsNone(by_item["test_alpha/whole-module"]["died_on"],
                          "a block that handed its account back has nothing to say here (rc=1 is enough to"
                          " list it, but no death was recorded): %r" % (by_item["test_alpha/whole-module"],))

    def test_the_two_new_rows_of_the_human_twin_are_read_as_records(self):
        """人读那份多出来的两行（[BLOCK-DEATH] / [BLOCK-SCENE]）：读成记录，不当散文噪声。

        两种孪生说的是同一件事，所以同一次读里两边都要给得出来：机读那份在块记录的五格上，人读那份
        在那两行上。这条判据比的就是这两条路给出同一个答案。
        """
        directory = fresh_dir("dead-txt")
        tree = os.path.join(TMP, "dead-txt-tree")
        run, modules, blocks, cases = red_run()
        blocks = [dict(entry) for entry in blocks]
        blocks[1] = dict(DIED_BLOCK)
        cells = header_cells(exe_of(tree))
        transcript = {"module": "test_alpha", "block": "retry",
                      "lines": ["[UNKNOWN] the worker died with rc=1",
                                "[BLOCK-SCENE] %s" % SCENE_PROBLEM,
                                "Traceback (most recent call last):",
                                "SystemExit: 1"]}
        txt = write_text(os.path.join(directory, "dead.txt"),
                         txt_text(cells, run, modules, blocks, cases, transcripts=[transcript],
                                  deaths=[DEATH_ROW]))
        loaded = readings.load_run(txt)
        self.assertEqual([item["kind"] for item in loaded["unknown_kinds"]], [],
                         "the two new marks must be known kinds, not unknown ones: %r"
                         % (loaded["unknown_kinds"],))
        self.assertEqual([entry["died_on"] for entry in loaded["block_deaths"]], [DEAD_ON],
                         "the [BLOCK-DEATH] row must be read as a record (with its own fields), got %r"
                         % (loaded["block_deaths"],))
        self.assertEqual(loaded["block_deaths"][0]["transcript"], DEATH_ROW["transcript"],
                         "a path with spaces in it must survive the read, got %r"
                         % (loaded["block_deaths"][0],))
        self.assertEqual([(item["module"], item["block"], item["problem"])
                          for item in loaded["scene_problems"]],
                         [("test_alpha", "retry", SCENE_PROBLEM)],
                         "the [BLOCK-SCENE] line belongs to the block named above it, got %r"
                         % (loaded["scene_problems"],))
        code, out, _err = run_tool("not-run", txt, "--all")
        self.assertEqual(code, 1, "this reading has a non-passing block: rc=%d" % code)
        self.assertIn("died_on=%s" % DEAD_ON, out,
                      "the human twin's only source of that fact is its [BLOCK-DEATH] row: %s" % out)
        self.assertIn(SCENE_PROBLEM, out,
                      "the scene problem must be named (it is a missing piece, not a verdict): %s" % out)
        self.assertIn("could not write their scene in full", out,
                      "and the reader must say in one line what those rows mean: %s" % out)

    def test_the_writers_own_block_fields_are_all_known(self):
        """字段表与写入端自己的代码钉在一起：谁加了第六格，这里当场红（不是靠抄一遍散文）。

        只认静态看得见的那种调用（显式关键字）。**kwargs 那种拼法读不出来 —— 那就是没覆盖到，这条
        判据把「覆盖了哪些 kind」写进断言里，免得它悄悄退化成什么都没查。
        """
        source = os.path.join(os.path.dirname(TOOLS), "tests", "run_all_report.py")
        with open(source, encoding="utf-8") as handle:
            writer = ast.parse(handle.read())
        found = {}
        for node in ast.walk(writer):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if not isinstance(func, ast.Attribute) or not func.attr.startswith("record_"):
                continue
            keywords = [keyword.arg for keyword in node.keywords if keyword.arg]
            if len(keywords) != len(node.keywords):
                continue
            found[func.attr[len("record_"):].replace("_", "-")] = keywords
        self.assertIn("block", found,
                      "the writer's record_block(...) call must be findable with explicit keywords --"
                      " if it moved or turned into a keyword bag, update this check: %r" % (sorted(found),))
        missing = {}
        for kind, keywords in sorted(found.items()):
            if kind not in readings.KIND_FIELDS:
                continue
            unknown = [name for name in keywords if name not in readings.KIND_FIELDS[kind]]
            if unknown:
                missing[kind] = unknown
        self.assertEqual(missing, {},
                         "the reader's field table must know every field the writer records (add them to"
                         " tools/test_readings_model.py if the reader should know them, or tell the lead if"
                         " it should not); kinds this check covered: %r" % (sorted(found),))

    def test_an_unknown_block_field_is_still_reported_and_kept(self):
        """反证：这张表不是白名单 —— 写入端以后加第六格时，它照旧报出来并留着。"""
        directory = fresh_dir("dead-extra")
        tree = os.path.join(TMP, "dead-extra-tree")
        run, modules, blocks, cases = red_run()
        blocks = [dict(entry) for entry in blocks]
        blocks[1] = dict(DIED_BLOCK, mystery_scene=7)
        cells = header_cells(exe_of(tree))
        path = write_text(os.path.join(directory, "dead-extra.jsonl"),
                          jsonl_text(cells, run, modules, blocks, cases))
        loaded = readings.load_run(path)
        reported = [item["field"] for item in loaded["unknown_fields"] if item["kind"] == "block"]
        self.assertIn("mystery_scene", reported,
                      "a field this reader does not know must still be reported, got %r" % (reported,))
        block = [entry for entry in loaded["blocks"] if entry.get("block") == "retry"][0]
        self.assertEqual(block.get("mystery_scene"), 7,
                         "and kept on the record it came from, got %r" % (block,))
        self.assertEqual(block["died_on"], DEAD_ON,
                         "the known fields around it are unaffected, got %r" % (block,))

    def test_the_two_accounts_are_reported_and_never_reconciled(self):
        loaded = readings.load_run(self.path)
        counts = readings.run_counts(loaded)
        rows = readings.count_cases(loaded)
        self.assertEqual(counts["passed"], 2, "the counts come from the run record, got %r" % (counts,))
        self.assertEqual(rows["passed"], 1, "the case rows carry their own account, got %r" % (rows,))
        self.assertEqual(counts["cases"], 5, "the run record's case count is read as recorded")
        mismatches = readings.account_mismatches(loaded)
        self.assertTrue(any("passed=2" in item for item in mismatches),
                        "the reader must name the disagreement between the two accounts: %r" % (mismatches,))
        code, out, _err = run_tool("failures", self.path)
        self.assertIn("account:", out,
                      "the CLI must print the account disagreement as a shape fact: %s" % out)
        self.assertIn("the reader does not invent the missing verdict", out,
                      "and it must refuse to invent the verdict no row carries: %s" % out)


class TheWorkRowIsItsOwnShapeTest(unittest.TestCase):
    """[PERF] 的第二个生产者：**整跑那一行**（work / blocks / floor）。

    它与块那一行是同一个标记、同一个 kind，所以读者只能靠**字段**分清它们（记录上没有第三格说明自己
    是哪一种）。这一族判三件事：

      * 正控：两种形状都读得回来，而且两份孪生读回**同一批**记录（写入端一个记录器渲染两次）；
      * 反证甲：一行写坏的整跑行必须被点名，而且**它后面的行照旧读** —— 漏掉后一半的话，一条坏行会把
        它下面整段行吞成转录（那是静默丢一截，不是「报出来并保留」）；
      * 反证乙：整跑行不许被当成块那一行（那会让 timing 那一栏长出一条 module=None 的「块」）。
    """

    def setUp(self):
        self.dir = fresh_dir("work-row")
        self.tree = os.path.join(TMP, "work-row-tree")
        self.run, self.modules, self.blocks, self.cases = green_run()
        #   work 是那两个块耗时的和（1.25 + 2.5），floor 是它除以 -j 2 —— 与写入端同一份算法。
        self.work = {"work": 3.75, "blocks": 2, "floor": 1.875}

    def _cells(self):
        return header_cells(exe_of(self.tree))

    def _jsonl(self, name, work):
        return write_text(os.path.join(self.dir, name),
                          jsonl_text(self._cells(), self.run, self.modules, self.blocks, self.cases,
                                     work=work))

    def _txt(self, name, work):
        return write_text(os.path.join(self.dir, name),
                          txt_text(self._cells(), self.run, self.modules, self.blocks, self.cases,
                                   work=work))

    def test_both_twins_read_the_work_row_back_the_same_way(self):
        jsonl = readings.load_run(self._jsonl("work.jsonl", self.work))
        txt = readings.load_run(self._txt("work.txt", self.work))

        def rows(loaded):
            return [dict((key, value) for key, value in row.items() if key != "elapsed_text")
                    for row in loaded["perfs"]]

        for loaded, label in ((jsonl, "the machine twin"), (txt, "the human twin")):
            self.assertEqual(len(loaded["perfs"]), 1,
                             "%s carries exactly the one work row this fixture wrote: %r"
                             % (label, loaded["perfs"]))
            row = loaded["perfs"][0]
            #   耗时那一格人读那份印到 0.1 s（与 [BLOCK] 的 elapsed 同一个口径），机读那份留真数。
            self.assertAlmostEqual(row["work"], 3.75, delta=0.05, msg="%s: %r" % (label, row))
            self.assertEqual(row["blocks"], 2, "%s: the block count is an int: %r" % (label, row))
            self.assertAlmostEqual(row["floor"], 1.875, delta=0.05, msg="%s: %r" % (label, row))
            self.assertEqual(loaded["unparsed"], [], "%s must read every line: %r" % (label, loaded["unparsed"]))
            self.assertEqual([item["field"] for item in loaded["unknown_fields"]], [],
                             "%s: work / blocks / floor are known fields: %r"
                             % (label, loaded["unknown_fields"]))
        machine, human = rows(jsonl)[0], rows(txt)[0]
        self.assertEqual((machine["blocks"], human["blocks"]), (2, 2),
                         "one writer renders these two files: the same record has to come back")
        self.assertAlmostEqual(machine["work"], 3.75, places=6,
                               msg="the machine twin keeps the real number: %r" % (machine,))
        for field in ("work", "floor"):
            self.assertAlmostEqual(machine[field], human[field], delta=0.05,
                                   msg="the two twins carry the same %r up to the human twin's 0.1 s"
                                       " grid: %r / %r" % (field, machine, human))

    def test_a_broken_work_row_is_named_and_the_rows_after_it_still_parse(self):
        text = txt_text(self._cells(), self.run, self.modules, self.blocks, self.cases, work=self.work)
        broken = text.replace("[PERF] run work=3.8s blocks=2 floor=1.9s (a hint, not a verdict)",
                              "[PERF] run work=3.8s blocks=many floor=1.9s (a hint, not a verdict)")
        self.assertNotEqual(text, broken, "positive control: the patch really broke that one line")
        path = write_text(os.path.join(self.dir, "broken.txt"), broken)
        loaded = readings.load_run(path)
        self.assertTrue(any("does not match the pinned shape" in item for item in loaded["problems"]),
                        "the broken line has to be named: %r" % (loaded["problems"],))
        self.assertEqual(len(loaded["perfs"]), 0, "and it is not a work row any more: %r" % (loaded["perfs"],))
        self.assertEqual(len(loaded["blocks"]), len(self.blocks),
                         "the rows **after** the broken one still parse (that is the point of naming it):"
                         " %r" % (loaded["blocks"],))
        self.assertEqual(len(loaded["cases"]), len(self.cases),
                         "and the case rows too: %r" % (len(loaded["cases"]),))

    def test_the_work_row_is_never_read_as_a_block_row(self):
        #   读的是**机读**那份：人读那份把耗时印成 0.1 s 一格，那几个数就不必在这里重算一遍。
        path = self._jsonl("timing.jsonl", self.work)
        code, out, _err = run_tool("timing", path, "--all")
        self.assertEqual(code, 0, "this reading is green: rc=%d, out=%s" % (code, out))
        self.assertIn("work=3.750s blocks=2 floor=1.875s", out,
                      "the work row is stated as itself (work / blocks / floor): %s" % out)
        self.assertNotIn("perf rows", out,
                         "a reading whose only [PERF] row is the work row has no **block** perf rows: %s" % out)
        self.assertNotIn("None/", out,
                         "nothing may be printed with the empty module/block cells of the work row: %s" % out)


class TheCompareContractDecidesTest(unittest.TestCase):
    """忽略哪些字段**由 header.compare 那份契约决定** —— 不让用户选，也不许硬编码。"""

    def setUp(self):
        self.dir = fresh_dir("compare")
        self.tree = os.path.join(TMP, "compare-tree")
        self.run, self.modules, self.blocks, self.cases = green_run()
        self.cells = header_cells(exe_of(self.tree))
        self.stages = [{"name": "package", "ran": False, "rc": None, "elapsed": 0.0, "command": None,
                        "why": "this run has no module that needs packaged artifacts"}]
        self.perfs = [{"module": "test_beta", "block": "whole-module", "elapsed": 31.5, "target": 30.0,
                       "rc": 0, "cases": 1}]
        self.base = self._write("base.jsonl", self.cells, self.run, self.modules, self.blocks, self.cases)

    def _write(self, name, cells, run, modules, blocks, cases, extras=(), stages=None, perfs=None):
        return write_text(os.path.join(self.dir, name),
                          jsonl_text(cells, run, modules, blocks, cases, extras=extras,
                                     stages=self.stages if stages is None else stages,
                                     perfs=self.perfs if perfs is None else perfs))

    def _noisy_twin(self, name):
        """同一个形状，只有契约说要忽略的那几格变了（头部 / 耗时 / 块的 pid）。"""
        cells = header_cells(exe_of(self.tree), utc="2026-10-01T11:00:00Z",
                             **{"exe-mtime": "2026-10-01 11:00:00", "stale": "another sentence entirely"})
        run = dict(self.run, elapsed=99.0)
        blocks = [dict(row) for row in self.blocks]
        blocks[0]["pid"] = 9999
        blocks[0]["elapsed"] = 7.5
        blocks[1]["elapsed"] = 8.5
        cases = [dict(row) for row in self.cases]
        for row in cases:
            row["elapsed"] = (row["elapsed"] or 0.0) + 1.0
        return self._write(name, cells, run, self.modules, blocks, cases)

    def test_the_contract_is_read_and_its_clauses_are_mapped(self):
        contract = readings.compare_contract(readings.load_run(self.base))
        self.assertEqual(contract["source"], "header.compare",
                         "the contract cell is where the ignore list comes from, got %r" % (contract,))
        self.assertEqual(contract["elapsed_kinds"], ["run", "block", "case"],
                         "the elapsed clause names which rows' elapsed is not compared, got %r"
                         % (contract["elapsed_kinds"],))
        self.assertTrue(contract["block_rows"],
                        "the contract puts the whole [BLOCK] row outside the comparison (pid and elapsed are"
                        " scheduling noise), got %r" % (contract,))
        self.assertTrue(contract["skip_census_lines"] and contract["ran_lines"],
                        "the skip census and the Ran lines are named by the contract, got %r" % (contract,))
        self.assertEqual(contract["unmatched"], [],
                         "every mark the **writer's own** compare sentence names has to be mapped by the"
                         " reader; if the writer rewrote that sentence, this is the red that says so: %r"
                         % (contract["unmatched"],))
        self.assertEqual(contract["silent_rows"], ["PERF", "STAGE"],
                         "the rows the contract is silent about must be named as such (they are reported,"
                         " never folded into the value): %r" % (contract["silent_rows"],))

    def test_only_the_contracted_fields_are_folded_away(self):
        twin = self._noisy_twin("noisy.jsonl")
        diff = readings.compare(readings.load_run(self.base), readings.load_run(twin))
        self.assertEqual(diff["compared"], [],
                         "nothing but the contracted fields changed, so nothing may be reported as a"
                         " change: %r" % (diff["compared"][:4],))
        self.assertTrue(diff["equivalent"],
                        "two runs whose only differences are the contracted ones are equivalent, got %r"
                        % (diff["compared"][:4],))
        self.assertEqual(diff["rc"], 0, "and the verb exits 0")
        self.assertGreater(diff["ignored"]["header"], 0,
                           "the header section was ignored -- a reader that only says 'equal' without having"
                           " seen the differences cannot be told apart from a blind one: %r" % (diff["ignored"],))
        self.assertEqual(diff["ignored"]["block_rows"], 2,
                         "both block rows were folded away, got %r" % (diff["ignored"],))
        self.assertGreater(diff["ignored"]["elapsed_fields"], 0,
                           "the elapsed differences were seen and folded, got %r" % (diff["ignored"],))
        self.assertEqual(diff["same_cases"], len(self.cases),
                         "every case is identical once the contracted fields are folded: %r"
                         % (diff["same_cases"],))

    def test_the_hint_rows_never_turn_the_value_red(self):
        """反证：两份读数只差 [PERF] 行（哪几块慢是负载的函数）⇒ **等价**，hint 只在契约外报。

        这一臂判的是那条一致性：hint 的行、以及它的**条数**，都不许出现在 changed 里、也不许把
        value 翻成 different。把「条数」那一处重新按「变化」分类，这条立刻红并点名 perf。
        """
        perfs = [{"module": "test_beta", "block": "whole-module", "elapsed": 44.0, "target": 30.0,
                  "rc": 0, "cases": 1},
                 {"module": "test_alpha", "block": "whole-module", "elapsed": 61.5, "target": 30.0,
                  "rc": 0, "cases": 2},
                 {"module": "test_alpha", "block": "retry", "elapsed": 72.5, "target": 30.0,
                  "rc": 0, "cases": 0}]
        path = self._write("hints.jsonl", self.cells, self.run, self.modules, self.blocks, self.cases,
                           perfs=perfs)
        diff = readings.compare(readings.load_run(self.base), readings.load_run(path))
        self.assertEqual(diff["perf_counts"], (1, 3),
                         "the two readings really do carry a different number of hint rows: %r"
                         % (diff["perf_counts"],))
        self.assertEqual(diff["compared"], [],
                         "a hint row is not a change: nothing about [PERF] may land under changed, got %r"
                         % (diff["compared"][:4],))
        self.assertTrue(diff["equivalent"],
                        "the readings agree on every piece of evidence a reader uses (the case verdicts, the"
                        " module/stage records, the not-run set), so they are equivalent, got %r"
                        % (diff["compared"][:4],))
        self.assertEqual(diff["rc"], 0, "and the verb exits 0")
        self.assertTrue(any(item["kind"] == "perf" for item in diff["uncovered"]),
                        "the hint rows are still reported (outside the value, per row): %r"
                        % (diff["uncovered"][:3],))
        code, out, _err = run_tool("compare", self.base, path)
        self.assertEqual(code, 0, "the CLI agrees: rc=%d" % code)
        self.assertIn("value: equivalent", out, "and says so in words: %s" % out)
        self.assertIn("hints: [PERF] records 1 -> 3", out,
                      "the count is stated as a hint line, never as a change: %s" % out)
        changes = [line for line in out.splitlines() if line.startswith("changed:")]
        self.assertEqual(changes, [], "nothing may be printed as a change: %r" % (changes,))
        self.assertIn("outside:", out, "the per-row detail is kept in the outside section: %s" % out)
        code, out, _err = run_tool("compare", self.base, path, "--md")
        self.assertEqual(code, 0, "the markdown exit carries the same answer: rc=%d" % code)
        self.assertIn("| hint | [PERF] records | 1 | 3 |", out,
                      "and both exits carry the hint (--md prints the table, not the lines): %s" % out)

    def test_a_real_change_is_not_folded_away(self):
        cases = [dict(row) for row in self.cases]
        cases[0]["status"] = "fail"
        cases[0]["reason"] = "now it is red"
        changed = [row for row in cases if row["case"] != cases[-1]["case"]]
        name = "changed.jsonl"
        cells = header_cells(exe_of(self.tree), utc="2026-10-01T11:00:00Z")
        path = self._write(name, cells, dict(self.run, passed=1, failed=1, cases=2), self.modules,
                           self.blocks, changed)
        diff = readings.compare(readings.load_run(self.base), readings.load_run(path))
        self.assertFalse(diff["equivalent"], "a status change is a real change, not noise")
        self.assertEqual(diff["rc"], 1, "a changed shape exits 1")
        named = " ".join("%s %s" % (item["row"], item["field"]) for item in diff["compared"])
        self.assertIn(cases[0]["case"], named, "the changed case must be named: %r" % (diff["compared"],))
        self.assertEqual(len(diff["only_in_a"]), 1,
                         "the case that only exists in a is its own class (never merged into 'changed'): %r"
                         % (diff["only_in_a"],))

    def test_without_the_contract_nothing_is_ignored_and_nothing_is_claimed(self):
        """反证：把契约那一格拆掉 ⇒ **同一对**读数立刻不再等价（说明忽略清单是从契约读来的）。

        这一臂是那条性质的反面：契约不在时读者**不编**一份忽略清单 —— 它照样把差异全列出来，但
        「等不等价」这个问题它答不了（equivalent=None）。把一个硬编码忽略清单的读者放到这一臂上，
        它会照旧说「等价」。
        """
        base_cells = header_cells(exe_of(self.tree), contract=None)
        twin_cells = header_cells(exe_of(self.tree), contract=None, utc="2026-10-01T11:00:00Z")
        base = self._write("nocon-base.jsonl", base_cells, self.run, self.modules, self.blocks, self.cases)
        run = dict(self.run, elapsed=99.0)
        blocks = [dict(row) for row in self.blocks]
        blocks[0]["pid"] = 9999
        blocks[0]["elapsed"] = 7.5
        path = self._write("nocon-twin.jsonl", twin_cells, run, self.modules, blocks, self.cases)
        diff = readings.compare(readings.load_run(base), readings.load_run(path))
        self.assertIsNone(diff["equivalent"],
                          "with no contract the reader answers 'not comparable' instead of inventing an"
                          " ignore list, got %r" % (diff["equivalent"],))
        self.assertFalse(diff["comparable"], "and it says the two are not comparable at all")
        self.assertEqual(diff["rc"], 1, "not comparable exits 1")
        self.assertIsNone(diff["contract"]["source"], "it says where the contract would have been")
        self.assertEqual(diff["ignored"]["block_rows"], 0,
                         "the block rows are no longer folded away (the contract's clause is gone)")
        self.assertTrue(any(item["kind"] == "block" for item in diff["compared"] + diff["uncovered"]),
                        "the block rows' differences show up in the open: %r"
                        % ((diff["compared"] + diff["uncovered"])[:3],))
        self.assertTrue(any(item["field"] == "elapsed" for item in diff["uncovered"]),
                        "and neither is the elapsed: %r" % (diff["uncovered"][:3],))
        self.assertTrue(any(item["kind"] == "header" for item in diff["uncovered"]),
                        "nor the header section: %r" % (diff["uncovered"][:3],))
        code, out, _err = run_tool("compare", base, path)
        self.assertEqual(code, 1, "the CLI agrees: rc=%d" % code)
        self.assertIn("not comparable", out, "and says so in words: %s" % out)

    def test_two_different_contract_cells_are_refused_not_merged(self):
        """两份读数带着**不同**的契约句 => 不合并成一句：读者说明这件事，并且不去比。"""
        other = header_cells(exe_of(self.tree), contract="nothing is comparable: every line of these two"
                                                        " files says what it says")
        base = self._write("two-contracts-a.jsonl", header_cells(exe_of(self.tree)), self.run,
                           self.modules, self.blocks, self.cases)
        path = self._write("two-contracts-b.jsonl", other, self.run, self.modules, self.blocks, self.cases)
        diff = readings.compare(readings.load_run(base), readings.load_run(path))
        self.assertFalse(diff["comparable"], "two contracts are not one centre to compare around")
        self.assertIsNone(diff["equivalent"], "so the reader refuses to answer 'equivalent'")
        self.assertTrue(any("different compare cells" in problem for problem in diff["contract_problems"]),
                        "and it names the disagreement: %r" % (diff["contract_problems"],))


class TheIdentityIsThatTreesTest(unittest.TestCase):
    """commit / 脏不脏来自**那份读数那棵树自己的** git —— 不拿当下这台机器的 HEAD 顶替。"""

    def setUp(self):
        self.dir = fresh_dir("identity")
        self.tree_a = make_git_tree("identity-tree-a", dirty=False)
        self.tree_b = make_git_tree("identity-tree-b", dirty=True)
        self.sha_a = git(self.tree_a, "rev-parse", "HEAD")
        self.sha_b = git(self.tree_b, "rev-parse", "HEAD")

    def _reading_for(self, tree, name):
        run, modules, blocks, cases = green_run()
        cells = header_cells(exe_of(tree))
        return write_text(os.path.join(self.dir, name),
                          jsonl_text(cells, run, modules, blocks, cases))

    def test_the_commit_comes_from_that_tree_not_from_this_machine(self):
        first = readings.identify(readings.load_run(self._reading_for(self.tree_a, "tree-a.jsonl")))
        second = readings.identify(readings.load_run(self._reading_for(self.tree_b, "tree-b.jsonl")))
        self.assertEqual(first["tree"], self.tree_a,
                         "the tree is derived from the header's exe cell, got %r" % (first["tree"],))
        self.assertEqual(second["tree"], self.tree_b, "got %r" % (second["tree"],))
        self.assertTrue(self.sha_a.startswith(first["commit"]),
                        "the commit must be tree A's own HEAD (%s), got %r" % (self.sha_a[:8], first["commit"]))
        self.assertTrue(self.sha_b.startswith(second["commit"]),
                        "the commit must be tree B's own HEAD (%s), got %r" % (self.sha_b[:8], second["commit"]))
        self.assertNotEqual(first["commit"], second["commit"],
                            "two readings of two trees at two commits must not report the same commit"
                            " (that is exactly what substituting the current machine's HEAD would do):"
                            " %r vs %r" % (first["commit"], second["commit"]))
        self.assertFalse(first["dirty"], "tree A is clean, got dirty=%r" % (first["dirty"],))
        self.assertTrue(second["dirty"], "tree B has one modified tracked file, got dirty=%r"
                        % (second["dirty"],))
        self.assertEqual(first["dirty_lines"], 0, "a clean tree has no porcelain line")
        self.assertEqual(second["dirty_lines"], 1, "one modified file is one porcelain line, got %r"
                         % (second["dirty_lines"],))
        self.assertTrue(first["branch"], "the branch has to be read too, got %r" % (first["branch"],))

    def test_a_tree_that_is_gone_is_reported_as_unreachable_not_guessed(self):
        gone = os.path.join(TMP, "identity-tree-gone")
        shutil.rmtree(gone, ignore_errors=True)
        ident = readings.identify(readings.load_run(self._reading_for(gone, "gone.jsonl")))
        self.assertIsNone(ident["commit"], "a tree that is not there has no commit to ask for, got %r"
                          % (ident["commit"],))
        self.assertIsNone(ident["dirty"], "and no dirty flag, got %r" % (ident["dirty"],))
        self.assertTrue(any("not on this machine" in note for note in ident["notes"]),
                        "the reader must say it could not ask that tree's git: %r" % (ident["notes"],))
        head_here = git(ROOT, "rev-parse", "HEAD")
        self.assertNotEqual(ident["commit"], head_here[:8],
                            "and it must never substitute this checkout's HEAD")
        code, out, _err = run_tool("verdict", self._reading_for(gone, "gone.jsonl"))
        self.assertEqual(code, 0, "the reading itself is still green (only its identity is unreachable): %d"
                         % code)
        self.assertIn("(commit unknown)", out, "the identity line says so: %s" % out)


class TheDefaultOutputIsBoundedTest(unittest.TestCase):
    """默认输出有界（十几行以内），--all / --json 才展开；身份字段永不截断。"""

    def setUp(self):
        self.dir = fresh_dir("bounded")
        self.tree = os.path.join(TMP, "bounded-tree")
        self.count = readings.DEFAULT_LIMIT * 2 + 5

    def _many(self, name, reds=False):
        modules, blocks, cases = [], [], []
        for index in range(self.count):
            module = "test_%03d" % index
            modules.append({"module": module, "cases": 1, "blocks": 1, "window_cold_starts": 0,
                            "cold_start_budget": None, "status": "ran"})
            blocks.append({"module": module, "block": "whole-module", "pid": 1000 + index, "rc": 0,
                           "elapsed": 1.0, "cases": 1, "status": "ran"})
            cases.append({"case": "%s.AReallyLongTestName.test_the_only_case_%03d" % (module, index),
                          "status": "fail" if reds else "pass",
                          "reason": "the assertion failed on purpose" if reds else "",
                          "elapsed": 0.5, "module": module})
        run = {"tier": "fast", "jobs": 2, "elapsed": 20.0, "cases": self.count,
               "passed": 0 if reds else self.count, "failed": self.count if reds else 0,
               "errored": 0, "skipped": 0, "unknown": 0}
        cells = header_cells(exe_of(self.tree))
        return write_text(os.path.join(self.dir, name),
                          jsonl_text(cells, run, modules, blocks, cases))

    def test_the_default_is_bounded_and_says_what_it_dropped(self):
        path = self._many("many.jsonl")
        code, out, _err = run_tool("modules", path)
        lines = out.splitlines()
        self.assertLessEqual(len(lines), DEFAULT_OUTPUT_LINES,
                             "the default output has to stay within %d lines, got %d:\n%s"
                             % (DEFAULT_OUTPUT_LINES, len(lines), out))
        self.assertIn("more module(s)", out, "and it has to say how many it dropped: %s" % out)
        self.assertIn("test_%03d" % (self.count - 1), run_tool("modules", path, "--all")[1],
                      "--all prints every module")
        self.assertLessEqual(len(run_tool("modules", path, "--all")[1].splitlines()),
                             self.count + 4, "--all is not bounded by the default limit")

    def test_the_default_failure_list_is_bounded_and_the_reason_is_never_truncated(self):
        path = self._many("many-red.jsonl", reds=True)
        code, out, _err = run_tool("failures", path)
        self.assertLessEqual(len(out.splitlines()), DEFAULT_OUTPUT_LINES,
                             "the default failure list has to stay within %d lines, got %d:\n%s"
                             % (DEFAULT_OUTPUT_LINES, len(out.splitlines()), out))
        self.assertIn("more failure(s)", out, "and say how many it dropped: %s" % out)
        self.assertIn("the assertion failed on purpose", out,
                      "the reason is an identity field: it is printed whole, never truncated")
        reasons = [line[len("    reason: "):] for line in out.splitlines() if line.startswith("    reason: ")]
        self.assertTrue(reasons, "every red case carries its reason line: %s" % out)
        self.assertEqual(reasons, ["the assertion failed on purpose"] * len(reasons),
                         "the reason is printed whole, never clipped: %r" % (reasons,))
        head = out.splitlines()[0]
        self.assertIn(self.tree + "@", head, "the identity line names the tree in full: %r" % head)
        self.assertIn(os.path.join(self.tree, "build", "mmdm.exe"), head,
                      "and the exe in full: %r" % head)
        full = run_tool("failures", path, "--all")[1]
        self.assertIn("test_the_only_case_%03d" % (self.count - 1), full, "--all prints every failure")


class TheCliVerbsAndExitCodesTest(unittest.TestCase):
    """CLI：七个动词、三个退出码、两个出口（--json / --md）、薄壳 mise run readings。"""

    def setUp(self):
        self.dir = fresh_dir("cli")
        self.tree = os.path.join(TMP, "cli-tree")
        self.green, _txt = write_green_twins(self.dir, self.tree, stem="20261001T100000Z-fast-j2")
        run, modules, blocks, cases = red_run()
        cells = header_cells(exe_of(self.tree))
        self.red = write_text(os.path.join(self.dir, "20261001T110000Z-fast-j2.jsonl"),
                              jsonl_text(cells, run, modules, blocks, cases))

    def test_the_exit_codes_are_the_readings_verdict(self):
        code, out, err = run_tool("verdict", self.green)
        self.assertEqual(code, 0, "a green reading exits 0 (stderr=%s)" % err)
        first = out.splitlines()[0]
        self.assertTrue(first.startswith("#20261001T100000Z-fast-j2 fast "),
                        "the first line must be the identity line #run_id tier ... : %r" % first)
        self.assertIn("(dirty=", first, "and it must name the dirty flag: %r" % first)
        order = [word for word in ("passed=", "failed=", "errored=", "skipped=", "unknown=")]
        second = out.splitlines()[1]
        self.assertEqual([second.index(word) for word in order], sorted(second.index(word) for word in order),
                         "the five counts keep the runner's fixed order: %r" % second)
        code, _out, _err = run_tool("verdict", self.red)
        self.assertEqual(code, 1, "a reading with a failure exits 1")
        code, _out, _err = run_tool("verdict", os.path.join(self.dir, "no-such-file.jsonl"))
        self.assertEqual(code, 2, "an unreadable path is a usage error, not a reading")
        code, _out, _err = run_tool("no-such-verb", self.green)
        self.assertEqual(code, 2, "an unknown verb is a usage error")
        code, _out, _err = run_tool("verdict", self.green, "--json", "--md")
        self.assertEqual(code, 2, "two exits at once is a usage error")
        code, _out, err = run_tool(self.green)
        self.assertEqual(code, 2, "no verb at all is a usage error")
        self.assertIn("usage", err.lower(), "and it prints the usage (argparse writes it to stderr): %r"
                      % err[:200])

    def test_the_two_exits_exist_and_carry_the_same_identity(self):
        code, out, _err = run_tool("verdict", self.green, "--json")
        self.assertEqual(code, 0, "the json exit keeps the reading's exit code")
        payload = json.loads(out)
        self.assertEqual(payload["identity"]["run_id"], "20261001T100000Z-fast-j2",
                         "the json exit carries the structured identity, got %r" % (payload.get("identity"),))
        self.assertEqual(payload["counts"]["passed"], 3, "and the counts from the run record")
        code, out, _err = run_tool("modules", self.green, "--md", "--limit", "1")
        self.assertTrue(out.startswith("#"), "the markdown exit also starts with the identity line: %r"
                        % out.splitlines()[:1])
        self.assertIn("| module |", out, "and carries a table: %s" % out)

    def test_every_verb_runs_on_the_same_reading(self):
        for verb in ("verdict", "failures", "modules", "not-run"):
            code, out, err = run_tool(verb, self.green)
            self.assertIn(code, (0, 1), "the verb %s must not fall over: rc=%d stderr=%s" % (verb, code, err))
            self.assertTrue(out.startswith("#"), "the verb %s must start with the identity line: %r"
                            % (verb, out.splitlines()[:1]))
        for verb in ("timing", "latest"):
            code, out, err = run_tool(verb, self.dir)
            self.assertIn(code, (0, 1), "the verb %s must not fall over: rc=%d stderr=%s" % (verb, code, err))
        code, out, err = run_tool("find", self.dir, "--green")
        self.assertEqual(code, 0, "find has a green reading in this directory: rc=%d stderr=%s" % (code, err))
        self.assertIn("passed=3", out, "and it reports that reading's counts: %s" % out)
        code, out, err = run_tool("compare", self.green, self.red)
        self.assertEqual(code, 1, "two different readings compare as different: rc=%d stderr=%s" % (code, err))

    def test_the_mise_shell_reads_a_reading(self):
        mise = shutil.which("mise")
        self.assertIsNotNone(mise, "mise is how this repository is driven (searched: PATH); without it the"
                                   " reading shell cannot be judged at all")
        proc = subprocess.run([mise, "run", "readings", "--", "verdict", self.green], cwd=ROOT,
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertEqual(proc.returncode, 0,
                         "mise run readings -- verdict <green> must exit 0: rc=%d stdout=%s stderr=%s"
                         % (proc.returncode, proc.stdout[-500:], proc.stderr[-500:]))
        self.assertIn("#20261001T100000Z-fast-j2 fast ", proc.stdout,
                      "and print the identity line (the task shell may print its own banner first): %r"
                      % proc.stdout.splitlines()[:4])


class TheReaderWritesNothingTest(unittest.TestCase):
    """只读：跑完之后，那份读数的字节一个都没变，边上也没有多出一个文件。"""

    def test_the_bytes_are_the_same_and_no_new_file_appears(self):
        directory = fresh_dir("readonly")
        tree = os.path.join(TMP, "readonly-tree")
        jsonl, txt = write_green_twins(directory, tree, stem="20261001T120000Z-fast-j2")
        run, modules, blocks, cases = red_run()
        cells = header_cells(exe_of(tree))
        red = write_text(os.path.join(directory, "20261001T130000Z-fast-j2.txt"),
                         txt_text(cells, run, modules, blocks, cases))
        before_names = sorted(os.listdir(directory))
        before = dict((path, open(path, "rb").read()) for path in (jsonl, txt, red))
        for args in (("verdict", jsonl), ("failures", red, "--tail", "4"), ("modules", jsonl),
                     ("not-run", red), ("compare", jsonl, txt), ("timing", directory, "--limit", "2"),
                     ("latest", directory, "--limit", "2"), ("find", directory, "--green")):
            run_tool(*args)
        after_names = sorted(os.listdir(directory))
        self.assertEqual(after_names, before_names,
                         "the reader must not land a single file next to the readings: %r"
                         % (sorted(set(after_names) - set(before_names)),))
        for path, blob in before.items():
            self.assertEqual(open(path, "rb").read(), blob,
                             "the reader must not change one byte of %s" % os.path.basename(path))


class TheToolIsAShapeOfToolsTest(unittest.TestCase):
    """tools/*.py 的形状：main()、--help、退出码；并且它不进 runner 的写入路径。"""

    def test_help_works_and_names_the_verbs(self):
        code, out, err = run_tool("--help")
        self.assertEqual(code, 0, "--help exits 0 (stderr=%s)" % err)
        for verb in ("verdict", "failures", "modules", "not-run", "compare", "timing", "latest", "find"):
            self.assertIn(verb, out, "the verbs the ticket asks for have to be reachable: %s missing" % verb)
        self.assertIn("exit codes", out, "the help states the exit codes")

    def test_the_entry_re_exports_every_public_name_of_the_parts(self):
        """入口把每一份里定义的公开名字都再导出了一遍 —— 拆开之后各自长出来的新名字也算。

        这条臂是给**以后**的：拆完的那一天各份还会长新名字（这一票就长了十来个），入口那几张名单
        是手写的，手写的名单一定会漂。名字在这里从各份自己的源码里数出来，不抄一遍。
        """
        missing = {}
        for path in sorted(glob.glob(os.path.join(os.path.dirname(TOOLS), "tools",
                                                  "test_readings_*.py"))):
            defined = []
            for node in ast.parse(open(path, encoding="utf-8").read()).body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    defined.append(node.name)
                elif isinstance(node, ast.Assign):
                    defined.extend(target.id for target in node.targets if isinstance(target, ast.Name))
            gone = sorted(name for name in defined
                          if not name.startswith("_") and not hasattr(readings, name))
            if gone:
                missing[os.path.basename(path)] = gone
        self.assertEqual(missing, {},
                         "every public name a part defines must still be reachable as test_readings.<name>"
                         " (the entry re-exports them; add the new names there): %r" % (missing,))

    def test_the_reader_is_not_in_the_writers_path(self):
        """读数的读者不许进跑档位那条路：runner 那一族 import 的名单里没有它。"""
        for name in ("run_all.py", "run_all_report.py", "run_all_worker.py", "run_all_plan.py"):
            text = open(os.path.join(HERE, name), encoding="utf-8").read()
            self.assertNotIn("test_readings", text,
                             "the runner must not import or name the reader (%s): the reader stays out of"
                             " the write path" % name)
        writer = open(os.path.join(HERE, "run_all_collect.py"), encoding="utf-8").read()
        self.assertNotIn("import test_readings", writer,
                         "the collect module must not import the reader either (the only mention allowed"
                         " there is the SELF_TEST_ONLY row this feature registers)")
        self.assertNotIn("test_readings.", writer.replace("tools/test_readings.py", ""),
                         "and it must not call into the reader: the writing side stays one source")
        registered = run_all_collect.SELF_TEST_ONLY.get("test_readings_report")
        self.assertTrue(registered, "this module has to be registered in SELF_TEST_ONLY (self-test tier)")
        self.assertTrue(registered.strip(), "and its reason has to be non-empty")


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

