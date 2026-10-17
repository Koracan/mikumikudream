#!/usr/bin/env python3
"""读数机器那条判据族的**夹具**：造一份结果文件（人读 / 机读两半）、造一棵带 git 的树、跑那个工具。

这些函数**不是判据** —— 判定住在用它们的两个模块里（读者那一半在 test_readings_report.py，写入端与
收尾那一句在 test_readings_report_writers.py）。拆出来的理由只有一条：合在一起装不进源文件 1500 行的
上限；而"造一份读数 / 造一棵树"本来就不是判据（与 gui_entries_support.py / control_port_support.py
那一族同形，文件名不是 test_*.py，不进收集）。

夹具是**这里造的**：全在 build/test-tmp/test_readings_report/ 那一层里（tests/tmp_root.py 那个唯一
落点），不进 src/fixtures，也不进任何别人拥有的目录。这一份不读时钟（本仓口径）。
"""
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

#: 契约那一句**唯一**的一份在写入端（tests/run_all_collect.py）。夹具头里放的是它，不是手抄。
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
        ("perf-target", "60s"),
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
