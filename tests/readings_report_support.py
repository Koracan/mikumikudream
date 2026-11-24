#!/usr/bin/env python3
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
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import run_all_collect            # noqa: E402
import tmp_root                   # noqa: E402
from tools.readings import test_readings as readings  # noqa: E402

TOOL = os.path.join(TOOLS, "readings", "test_readings.py")
TMP = tmp_root.tmp_dir("test_56_readings_report")
FIXTURES = os.path.join(TMP, "fixtures")

CONTRACT = run_all_collect.COMPARE_NOTE

# 一段输出的默认上界写死，不从被测实现读出来。
DEFAULT_OUTPUT_LINES = 15



def write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    return path


def header_cells(exe, **overrides):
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
    lines = ["[HEADER]"]
    lines += ["%s = %s" % (key, value) for key, value in cells]
    lines.append("[RESULT-BEGIN]")
    if run is not None:
        lines.append("[RUN] tier=%s jobs=%s elapsed=%.1fs cases=%d pass=%d fail=%d error=%d skip=%d unknown=%d"
                     % (run["tier"], run["jobs"], run["elapsed"], run["cases"], run["passed"],
                        run["failed"], run["errored"], run["skipped"], run["unknown"]))
    if work is not None:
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
    path = os.path.join(TMP, name)
    shutil.rmtree(path, ignore_errors=True)
    os.makedirs(path, exist_ok=True)
    return path


def exe_of(tree):
    return os.path.join(tree, "build", "mmdm.exe")


def write_green_twins(directory, tree, stem="20261001T100000Z-fast-j2", count=3, tier="fast",
                      **header_overrides):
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
    proc = subprocess.run([sys.executable, TOOL] + [str(item) for item in args],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=cwd)
    return proc.returncode, proc.stdout, proc.stderr


def git(tree, *args):
    proc = subprocess.run(["git", "-C", tree] + list(args), capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise AssertionError("the fixture's own git could not run (rc=%d): %s"
                             % (proc.returncode, proc.stderr.strip()))
    return proc.stdout.strip()


def make_git_tree(name, dirty=False):
    """两棵夹具树的内容与提交信息按名字不同：同内容 + 同作者 + 同秒 ⇒ git 是同一个 commit 对象"""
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
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(path))))


def porcelain_lines(repo):
    return [line for line in git(repo, "status", "--porcelain").splitlines() if line.strip()]
