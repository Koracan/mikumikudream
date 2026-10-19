#!/usr/bin/env python3
import json
import os
import subprocess
import sys
import time

from run_all_collect import (BLOCK_LOG_TAIL_CHARS, BLOCK_LOG_TAIL_LINES, COMPARE_CELL, COMPARE_NOTE,
                             DEFAULT_PATTERN, RESULTS_DIRNAME, STAGE_MARK,
                             WINDOW_COLD_START_BUDGETS, buckets_text, case_count,
                             perf_target_note, perf_target_text, read_tail, run_label,
                             squash_lines, stall_timeout_text)
from run_all_graph import fmt_time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def reason_first_line(text):
    lines = [line for line in (text or "").rstrip().splitlines()]
    for line in reversed(lines):
        if line and not line[0].isspace():
            return line.strip()
    for line in reversed(lines):
        if line.strip():
            return line.strip()
    return "(no reason text)"


def flat_reason(text):
    return " ".join(str(text or "").split())


def verdict_label(item):
    return ("%s %s" % (item["case"], item.get("subtest") or "")).strip()


def utc_stamp():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def result_path(tier, jobs):
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    return os.path.abspath(os.path.join(ROOT, RESULTS_DIRNAME,
                                        "%s-%s-j%d.txt" % (stamp, tier, jobs)))


def jsonl_path(path):
    return os.path.splitext(path)[0] + ".jsonl"


def block_membership_diff(ran, planned):
    planned_set = set(planned)
    ran_set = set(ran)
    extra = [case for case in ran if case not in planned_set]
    missing = [case for case in planned if case not in ran_set]
    return extra, missing


def unattributed_verdicts(entry):
    names = set(entry["cases"])
    found = []
    for status, items in (("fail", entry["failures"]), ("error", entry["errors"]),
                          ("skip", entry["skipped"]), ("not-judged", entry.get("not_judged") or [])):
        for item in items:
            if item["case"] not in names:
                found.append({"status": status, "case": item["case"],
                              "subtest": item.get("subtest") or "", "reason": item["reason"]})
    return found


def unattributed_note(item):
    detail = (" " + item["subtest"]) if item["subtest"] else ""
    return "%s%s (%s): %s" % (item["case"], detail, item["status"], item["reason"])


def block_is_dead(rc, report):
    return bool((report or {}).get("status") != "done" or rc != 0)


def died_on_text(block):
    if not block.get("handed_back_cases"):
        return "none"
    return block.get("case") or "-"


def died_on_clause(block):
    if not block.get("dead"):
        return ""
    where = died_on_text(block)
    if where == "none":
        return "; it never handed back its case list"
    return "" if where == "-" else "; it died while it was on %s" % where


def block_log_tail(path):
    if not path:
        return ""
    return squash_lines(read_tail(path, BLOCK_LOG_TAIL_LINES, BLOCK_LOG_TAIL_CHARS),
                        BLOCK_LOG_TAIL_CHARS)


def classify(results, plans):
    blocks = {}
    for result in results:
        report = result["report"] or {}
        handed_back_cases = isinstance(report.get("cases"), list)
        entry = {"module": result["module"], "block": result["block"], "slot": result["slot"],
                 "rc": result["rc"], "tail": result["tail"],
                 "elapsed": result["elapsed"], "pid": result["pid"],
                 "dead": block_is_dead(result["rc"], report),
                 "output": list(result.get("output") or []),
                 "transcript": result.get("transcript"),
                 "transcript_tail": list(result.get("transcript_tail") or []),
                 "log_tail": block_log_tail(result.get("transcript")),
                 "handed_back_cases": handed_back_cases,
                 "case": report.get("case") or "",
                 "scene_problems": (([result["stale_scene"]] if result.get("stale_scene") else [])
                                    + list(report.get("scene_problems") or [])),
                 "stall": result.get("stalled"),
                 "cases": list(report.get("cases") or result["planned_cases"] or []),
                 "text": report.get("text") or "",
                 "skipped": list(report.get("skipped") or []),
                 "failures": list(report.get("failures") or []),
                 "errors": list(report.get("errors") or []),
                 "not_judged": list(report.get("not_judged") or []),
                 "run": report.get("run") or 0,
                 "given": report.get("module"),
                 "given_block": report.get("block"),
                 "drift": list(report.get("drift") or []),
                 "cold_starts": report.get("window_cold_starts") or 0,
                 "cold_commands": list(report.get("window_commands") or []),
                 "case_times": {name: seconds for name, seconds
                                in (report.get("case_times") or []) if seconds is not None},
                 "hits": list(report.get("foreign_hits") or [])}
        extra, missing = (((), ()) if result["planned_cases"] is None
                          else block_membership_diff(entry["cases"], result["planned_cases"]))
        orphans = unattributed_verdicts(entry)
        if entry["stall"]:
            entry["status"] = "unknown"
        elif entry["drift"]:
            entry["status"] = "drift"
        elif (entry["given"] not in (None, result["module"])
              or (entry["given_block"] or result["block"]) != result["block"]):
            entry["status"] = "mismatch"
        elif extra or missing:
            entry["wrong_cases"] = (list(extra), list(missing))
            entry["status"] = "mismatch"
        elif orphans:
            entry["unattributed"] = orphans
            entry["status"] = "unattributed"
        elif report.get("status") != "done" or result["rc"] != 0:
            entry["status"] = "unknown"
        elif entry["hits"]:
            entry["status"] = "foreign"
        else:
            entry["status"] = "ran"
        blocks.setdefault(result["module"], []).append(entry)

    modules = {}
    for name, entries in blocks.items():
        problems = list((plans.get(name) or {}).get("problems") or [])
        first = entries[0]
        merged = {"module": name, "slot": first["slot"], "blocks": entries,
                  "pid": first["pid"], "rc": first["rc"],
                  "tail": first["tail"], "given": first["given"], "drift": first["drift"],
                  "status": first["status"],
                  "cases": [], "text": "", "skipped": [], "failures": [], "errors": [],
                  "run": 0, "case_times": {}, "hits": [],
                  "cold_starts": 0, "cold_commands": [],
                  "elapsed": max(entry["elapsed"] for entry in entries)}
        for entry in entries:
            merged["cases"].extend(entry["cases"])
            merged["text"] += entry["text"]
            merged["skipped"].extend(entry["skipped"])
            merged["failures"].extend(entry["failures"])
            merged["errors"].extend(entry["errors"])
            merged["run"] += entry["run"]
            merged["case_times"].update(entry["case_times"])
            merged["hits"].extend(entry["hits"])
            merged["cold_starts"] += entry["cold_starts"]
            merged["cold_commands"].extend(entry["cold_commands"])
            if entry["status"] == "ran":
                merged["status"] = "ran"
            elif entry["status"] == "foreign":
                merged["status"] = "foreign"
        if problems:
            merged["status"] = "undeclared"
            merged["declaration_problems"] = problems
        else:
            merged["declaration_problems"] = []
        modules[name] = merged
    for name in plans:
        if name not in modules:
            modules[name] = module_that_handed_back_nothing(name)
    return modules


WHOLE_MODULE_BLOCK_NAME = "whole-module"


def module_that_handed_back_nothing(name):
    block = {"module": name, "block": WHOLE_MODULE_BLOCK_NAME, "slot": 0,
             "status": "unknown", "dead": True, "handed_back_cases": False, "case": "",
             "rc": None, "tail": "", "elapsed": 0.0, "pid": None, "stall": None,
             "output": [], "transcript": None, "transcript_tail": [],
             "cases": [], "text": "", "skipped": [], "failures": [], "errors": [], "not_judged": [],
             "run": 0, "case_times": {}, "hits": [], "drift": [],
             "cold_starts": 0, "cold_commands": [], "given": name,
             "given_block": WHOLE_MODULE_BLOCK_NAME}
    return {"module": name, "slot": 0, "blocks": [block], "pid": None, "rc": None,
            "tail": "", "given": name, "drift": [], "status": "no-result",
            "cases": [], "text": "", "skipped": [], "failures": [], "errors": [],
            "run": 0, "case_times": {}, "hits": [], "cold_starts": 0, "cold_commands": [],
            "elapsed": 0.0, "declaration_problems": []}


def worker_death_line(entry):
    if entry["rc"] is None:
        how = "would not start"
    else:
        how = "died with rc=%s" % entry["rc"]
    if entry["tail"]:
        how += " (last line: %s)" % entry["tail"]
    return how + died_on_clause(entry)


def block_note(block):
    if block.get("stall"):
        return block["stall"] + died_on_clause(block)
    if block["status"] == "mismatch":
        return ("worker %d did not run the block it was supposed to (the parent asked for %s / %s,"
                " the child handed back %s / %s%s)"
                % (block["slot"], block["module"], block["block"], block["given"], block["given_block"],
                   wrong_cases_note(block)))
    if block["status"] == "unattributed":
        return ("worker %d handed back %d verdict(s) that belong to no case this block ran (%s)"
                " => which case they belong to is unknown, so this block's verdict is void"
                % (block["slot"], len(block["unattributed"]),
                   "; ".join(unattributed_note(item) for item in block["unattributed"])))
    return "worker %d %s" % (block["slot"], worker_death_line(block))


def skip_census(skipped):
    lines = ["[SKIP-CENSUS] skipped %d (a skip is not a failure; rc is decided only by failures / errors / unknowns)" % len(skipped)]
    if not skipped:
        lines.append("[SKIP-CENSUS]   0: every case in this module really ran")
    for item in skipped:
        lines.append("[SKIP-CENSUS]   %s :: %s" % (verdict_label(item), item["reason"]))
    return lines


class ResultRecorder(object):

    def __init__(self, header):
        self.header = list(header)
        self.run_row = None
        self.perf_run = None
        self.stages = []
        self.modules = []
        self.blocks = []
        self.perfs = []
        self.cases = []
        self.transcripts = []

    def attach_transcripts(self, prologue, blocks):
        self.transcripts = [list(prologue), list(blocks)]


    def record_run(self, **fields):
        self.run_row = fields

    def record_stage(self, **fields):
        self.stages.append(fields)

    def record_module(self, **fields):
        self.modules.append(fields)

    def record_block(self, **fields):
        self.blocks.append(fields)

    def record_perf(self, **fields):
        self.perfs.append(fields)

    def record_perf_run(self, **fields):
        self.perf_run = fields

    def record_case(self, **fields):
        self.cases.append(fields)


    def text_lines(self):
        lines = ["[HEADER]"]
        lines += ["%s = %s" % (key, value) for key, value in self.header]
        lines.append("[RESULT-BEGIN]")
        if self.run_row is not None:
            lines.append(format_run_row(self.run_row))
        if self.perf_run is not None:
            lines.append(format_perf_run_row(self.perf_run))
        lines += [format_stage_row(item) for item in self.stages]
        by_module = {}
        for row in self.cases:
            by_module.setdefault(row["module"], []).append(row)
        blocks_by_module = {}
        for row in self.blocks:
            blocks_by_module.setdefault(row["module"], []).append(row)
        perfs_by_module = {}
        for row in self.perfs:
            perfs_by_module.setdefault(row["module"], []).append(row)
        for module in self.modules:
            name = module["module"]
            lines.append(format_module_row(module))
            for row in blocks_by_module.get(name, []):
                lines.append(format_block_row(row))
                if row.get("dead"):
                    lines.append(format_block_death_row(row))
            for row in perfs_by_module.get(name, []):
                lines.append(format_perf_row(row))
            for row in by_module.get(name, []):
                lines.append(format_case_row(row))
        for block in self.transcripts:
            for chunk in block:
                lines.extend(chunk)
        lines.append("[RESULT-END]")
        return lines

    def jsonl_lines(self):
        lines = [json.dumps({"kind": "header",
                             "fields": {key: value for key, value in self.header}},
                            ensure_ascii=False)]
        if self.run_row is not None:
            lines.append(json.dumps({"kind": "run", **self.run_row}, ensure_ascii=False))
        if self.perf_run is not None:
            lines.append(json.dumps({"kind": "perf", **self.perf_run}, ensure_ascii=False))
        for item in self.stages:
            lines.append(json.dumps({"kind": "stage", **item}, ensure_ascii=False))
        for module in self.modules:
            lines.append(json.dumps({"kind": "module", **module}, ensure_ascii=False))
        for row in self.blocks:
            lines.append(json.dumps({"kind": "block", **row}, ensure_ascii=False))
        for row in self.perfs:
            lines.append(json.dumps({"kind": "perf", **row}, ensure_ascii=False))
        for row in self.cases:
            lines.append(json.dumps({"kind": "case", **row}, ensure_ascii=False))
        return lines


def format_run_row(row):
    return ("[RUN] tier=%s jobs=%s elapsed=%.1fs cases=%d pass=%d fail=%d error=%d skip=%d unknown=%d"
            % (row["tier"], row["jobs"], row["elapsed"], row["cases"], row["passed"],
               row["failed"], row["errored"], row["skipped"], row["unknown"]))


def format_stage_row(item):
    elapsed = "%.1fs" % item["elapsed"] if item["ran"] else "0.0s"
    return ("[STAGE] name=%s ran=%d rc=%s elapsed=%s command=%s why=%s"
            % (item["name"], 1 if item["ran"] else 0, item["rc"], elapsed,
               item["command"] or "(none)", flat_reason(item["why"])))


def format_module_row(module):
    budget = module["cold_start_budget"]
    budget_text = "-" if budget is None else str(budget)
    # 模块行不带耗时：块是并发的，耗时归每块那一行
    return ("[MODULE] module=%s cases=%d blocks=%d window_cold_starts=%d window_cold_start_budget=%s"
            % (module["module"], module["cases"], module["blocks"],
               module["window_cold_starts"], budget_text))


def format_block_row(row):
    return ("[BLOCK] module=%s block=%s pid=%s rc=%s elapsed=%.1fs cases=%d"
            % (row["module"], row["block"], row["pid"], row["rc"], row["elapsed"], row["cases"]))


def format_block_death_row(row):
    return ("[BLOCK-DEATH] module=%s block=%s rc=%s died_on=%s output=%s transcript=%s"
            % (row["module"], row["block"], row["rc"], row["died_on"],
               row["output"] or "-", row["transcript"]))


def format_perf_row(row):
    return ("[PERF] module=%s block=%s elapsed=%.1fs target=%.1fs rc=%s cases=%d (%s)"
            % (row["module"], row["block"], row["elapsed"], row["target"], row["rc"], row["cases"],
               perf_row_note()))


def perf_row_note():
    override = perf_target_note()
    if override is None:
        return "a hint, not a verdict"
    return "a hint, not a verdict; target overridden by $%s" % override


def format_perf_run_row(row):
    return ("[PERF] run work=%.1fs blocks=%d floor=%.1fs (a hint, not a verdict)"
            % (row["work"], row["blocks"], row["floor"]))


def format_case_row(row):
    # 耗时来自 TimedTextResult 掐的表，没掐到（崩了 / 超时）写 unknown，不编一个数
    elapsed = "unknown" if row["elapsed"] is None else "%.3fs" % row["elapsed"]
    reason = ""
    if row.get("reason"):
        reason = " reason=%s" % flat_reason(row["reason"])
    return ("[CASE] module=%s case=%s status=%s elapsed=%s%s"
            % (row["module"], row["case"], row["status"], elapsed, reason))


def wrong_cases_note(entry):
    pair = entry.get("wrong_cases")
    if not pair:
        return ""
    extra, missing = pair
    parts = []
    if extra:
        parts.append("it also ran %d case(s) that are not this block's: %s" % (len(extra), ", ".join(extra)))
    if missing:
        parts.append("it did not run %d case(s) of this block: %s" % (len(missing), ", ".join(missing)))
    return "; " + "; ".join(parts)


def block_lines(entry):
    lines = ["----- %s / %s -----" % (entry["module"], entry["block"])]
    if entry["status"] == "foreign":
        lines.append("[NOT-RUN] not run: it executed %s, and that is not a target of this configuration => this block's verdict is void"
                     "(rebuild: mise run build, the GUI needs MMDM_QT_ROOT)"
                     % ", ".join(entry["hits"]))
    elif entry["status"] == "drift":
        note = "; ".join(entry["drift"])
        lines.append("[DRIFT] %s: the block partition this process computed is not the one the parent planned"
                     " => %d cases unknown in this block" % (note, max(1, len(entry["cases"]))))
        for case in entry["cases"] or ["%s (the case list was not handed back)" % entry["block"]]:
            lines.append("[DRIFT]   %s: %s" % (case, note))
    elif entry["status"] in ("unknown", "mismatch", "unattributed"):
        note = block_note(entry)
        lines.append("[UNKNOWN] %s, %d cases unknown in this block"
                     % (note, max(1, len(entry["cases"]))))
        for case in entry["cases"] or ["%s (the case list was not handed back)" % entry["block"]]:
            lines.append("[UNKNOWN]   %s: %s" % (case, note))
    lines.extend(skip_census(entry["skipped"]))
    for item in entry["failures"]:
        lines.append("[FAIL] %s: %s" % (verdict_label(item), item["reason"]))
    for item in entry["errors"]:
        lines.append("[ERROR] %s: %s" % (verdict_label(item), item["reason"]))
    not_judged = list(entry.get("not_judged") or [])
    if not_judged:
        lines.append("[NOT-JUDGED] %d case(s) said 'I cannot judge this run' (they are undetermined,"
                     " not judged no)" % len(not_judged))
        for item in not_judged:
            lines.append("[NOT-JUDGED]   %s: %s" % (verdict_label(item), item["reason"]))
    for problem in entry.get("scene_problems") or []:
        lines.append("[BLOCK-SCENE] %s" % problem)
    lines.extend(dead_block_evidence(entry))
    lines.append(entry["text"].rstrip("\n"))
    return lines


def dead_block_evidence(entry):
    if not entry.get("dead"):
        return []
    lines = []
    if entry.get("output"):
        lines.append("[BLOCK-OUTPUT] what this block printed outside its own transcript (tail, %d line(s)):"
                     % len(entry["output"]))
        for line in entry["output"]:
            lines.append("[BLOCK-OUTPUT]   %s" % line)
    if entry.get("transcript_tail"):
        lines.append("[BLOCK-TRANSCRIPT] the tail of this block's own transcript (%s);"
                     " the whole transcript is at that path" % (entry["transcript"] or "?"))
        for line in entry["transcript_tail"]:
            lines.append("[BLOCK-TRANSCRIPT]   %s" % line)
    return lines


def module_lines(name, entry):
    lines = ["===== %s =====" % name]
    if entry is None:
        lines.append("[BLOCK] module %s has no result (was it never claimed?)" % name)
        return lines
    if entry.get("declaration_problems"):
        note = "; ".join(entry["declaration_problems"])
        lines.append("[UNDECLARED] %d cases unknown in this module: its block declaration is not usable"
                     % max(1, len(entry["cases"])))
        for problem in entry["declaration_problems"]:
            lines.append("[UNDECLARED]   %s" % problem)
        lines.append("[UNDECLARED]   it ran as ONE block, exactly like a module that declares nothing;"
                     " the verdict is void, not the run")
    if entry.get("cold_start_problems"):
        note = "; ".join(entry["cold_start_problems"])
        lines.append("[OVER-BUDGET] %d cases unknown in this slice" % max(1, len(entry["cases"])))
        for problem in entry["cold_start_problems"]:
            lines.append("[OVER-BUDGET]   %s" % problem)
        if entry["cold_commands"]:
            lines.append("[OVER-BUDGET]   window command samples (first %d): %s"
                         % (len(entry["cold_commands"]), " | ".join(entry["cold_commands"])))
        for case in entry["cases"]:
            lines.append("[OVER-BUDGET]   %s: %s" % (case, note))
    for block in entry["blocks"]:
        lines.extend(block_lines(block))
    return lines


def stage_lines(prestage, fatal):
    if not prestage.get("ran"):
        return []
    head = ("%s prestage failed => short-circuiting the whole run: rc=%s command=%s" if fatal
            else "%s packaging happens exactly once: rc=%s command=%s")
    lines = [head % (STAGE_MARK, prestage.get("rc"), prestage.get("command")),
             "%s elapsed=%.1fs" % (STAGE_MARK, prestage.get("elapsed") or 0.0)]
    lines += [STAGE_MARK + " " + line for line in (prestage.get("output") or "").rstrip().splitlines()]
    return lines


def cold_start_budget(module):
    entry = WINDOW_COLD_START_BUDGETS.get(module)
    return None if entry is None else entry[0]


def cold_start_over_budget(entry):
    name = entry["module"]
    budget = cold_start_budget(name)
    if budget is None or entry["cold_starts"] <= budget:
        return []
    why = WINDOW_COLD_START_BUDGETS[name][1]
    return ["%s started %d windows (budget %d) => this module's verdict is void: the window cold-start count grew from writing "
            "one window launch per assertion; write it as one window call driving a string of ops, with the assertions reading that string's per-op readings; the budget's reason: %s"
            % (name, entry["cold_starts"], budget, why)]


COUNTED_STATUSES = ("pass", "fail", "error", "skip", "unknown")
NO_CASE_LIST_SUFFIX = "no-case-list"

RUN_VERDICT_GREEN = "green"
RUN_VERDICT_PRODUCT_RED = "product-red"
RUN_VERDICT_NO_VERDICT = "no-verdict"
RUN_VERDICT_NOTHING_RAN = "nothing-ran"


def run_verdict(counts):
    if counts["fail"] or counts["error"]:
        return RUN_VERDICT_PRODUCT_RED
    if counts["unknown"]:
        return RUN_VERDICT_NO_VERDICT
    return RUN_VERDICT_GREEN


NOT_RUN_STATUS = "not-run"
VOID_BLOCK_STATUSES = ("drift", "mismatch", "unknown", "unattributed")


def module_void_note(entry):
    return "; ".join(list(entry.get("declaration_problems") or []) + cold_start_over_budget(entry))


def block_case_verdicts(block, note):
    recorded = {}
    for status, items in (("fail", block["failures"]), ("error", block["errors"]), ("skip", block["skipped"])):
        for item in items:
            recorded.setdefault(item["case"], (status, item))
    not_judged = {}
    for item in block.get("not_judged") or []:
        not_judged.setdefault(item["case"], item)
    rows = []
    for case in block["cases"]:
        elapsed = block["case_times"].get(case)
        item = recorded.get(case)
        if item is not None:
            status, verdict = item
            detail = ("%s " % verdict["subtest"]) if verdict.get("subtest") else ""
            rows.append({"case": case, "status": status,
                         "reason": flat_reason(detail + verdict["reason"]), "elapsed": elapsed})
        elif case in not_judged:
            verdict = not_judged[case]
            detail = ("%s " % verdict["subtest"]) if verdict.get("subtest") else ""
            rows.append({"case": case, "status": "unknown",
                         "reason": flat_reason(detail + verdict["reason"]), "elapsed": elapsed})
        elif block["status"] == "foreign":
            rows.append({"case": case, "status": NOT_RUN_STATUS, "reason": "", "elapsed": None})
        elif note:
            rows.append({"case": case, "status": "unknown", "reason": note, "elapsed": None})
        else:
            rows.append({"case": case, "status": "pass", "reason": "", "elapsed": elapsed})
    return rows


def unnamed_case_id(block):
    return "%s.%s" % (block.get("block") or "the-block", NO_CASE_LIST_SUFFIX)


def module_account(entry):
    void = module_void_note(entry)
    rows = []
    for block in entry["blocks"]:
        note = void or (block_note(block) if block["status"] in VOID_BLOCK_STATUSES else "")
        rows.extend(block_case_verdicts(block, note))
        if note and not block["cases"]:
            rows.append({"case": unnamed_case_id(block), "status": "unknown",
                         "reason": note, "elapsed": None})
    return {"rows": rows}


def case_rows(name, entry):
    return [dict(row, module=name) for row in module_account(entry)["rows"]]


def perf_rows(entries, order, target):
    rows = []
    for name in order:
        entry = entries.get(name)
        if entry is None:
            continue
        for block in entry["blocks"]:
            if block["elapsed"] > target:
                rows.append({"module": block["module"], "block": block["block"],
                             "elapsed": block["elapsed"], "target": target,
                             "rc": block["rc"], "cases": len(block["cases"])})
    return rows


def perf_run_row(entries, order, jobs):
    blocks = [block for name in order for block in ((entries.get(name) or {}).get("blocks") or [])]
    work = sum(float(block["elapsed"] or 0.0) for block in blocks)
    slots = max(1, int(jobs or 1))
    return {"work": round(work, 3), "blocks": len(blocks), "floor": round(work / slots, 3)}


def module_scoreboard(entry):
    counts = dict((status, 0) for status in COUNTED_STATUSES)
    for row in module_account(entry)["rows"]:
        if row["status"] in counts:
            counts[row["status"]] += 1
    total = sum(float(block["elapsed"] or 0.0) for block in entry["blocks"])
    return {"pass": counts["pass"], "fail": counts["fail"], "error": counts["error"],
            "skip": counts["skip"], "unknown": counts["unknown"], "elapsed": round(total, 3)}


def record_into(recorder, entries, order, prestage, args, jobs, counts, elapsed, perf, perf_run):
    recorder.record_run(tier=run_label(args), jobs=jobs, elapsed=float(elapsed), cases=counts["cases"],
                        passed=counts["pass"], failed=counts["fail"], errored=counts["error"],
                        skipped=counts["skip"], unknown=counts["unknown"])
    recorder.record_perf_run(**perf_run)
    recorder.record_stage(name="package", ran=bool(prestage.get("ran")),
                          rc=prestage.get("rc"), elapsed=float(prestage.get("elapsed") or 0.0),
                          command=prestage.get("command"),
                          why=None if prestage.get("ran") else prestage.get("why"))
    for row in perf:
        recorder.record_perf(**row)
    for name in order:
        entry = entries.get(name)
        if entry is None:
            continue
        scores = module_scoreboard(entry)
        recorder.record_module(module=name, cases=len(entry["cases"]),
                               blocks=len(entry["blocks"]),
                               window_cold_starts=entry["cold_starts"],
                               cold_start_budget=cold_start_budget(name),
                               status=entry["status"],
                               passed=scores["pass"], failed=scores["fail"],
                               errored=scores["error"], skipped=scores["skip"],
                               unknown=scores["unknown"], elapsed=scores["elapsed"])
        for block in entry["blocks"]:
            recorder.record_block(module=name, block=block["block"], pid=block["pid"], rc=block["rc"],
                                  elapsed=block["elapsed"], cases=len(block["cases"]),
                                  status=block["status"],
                                  dead=block["dead"],
                                  died_on=died_on_text(block),
                                  output=squash_lines(block["output"]) or "-",
                                  transcript=block["transcript"] or "-",
                                  log_tail=block["log_tail"] or "-",
                                  scene_problems=list(block["scene_problems"]))
        for row in case_rows(name, entry):
            recorder.record_case(**row)
    return recorder


def not_run_text(entries, order, pattern, tier, counts, prestage_why, with_modules=False):
    parts = [buckets_text(pattern, tier, counts, with_modules=with_modules)]
    foreign = {}
    for name in order:
        entry = entries.get(name)
        if entry is None or entry["status"] != "foreign":
            continue
        for hit in entry["hits"]:
            bucket = foreign.setdefault(os.path.basename(hit), {"cases": 0, "modules": []})
            bucket["cases"] += max(1, len(entry["cases"]))
            bucket["modules"].append(name)
    if foreign:
        hits = []
        for binary in sorted(foreign):
            bucket = foreign[binary]
            hits.append("%s is not a target of this configuration => not run %s (%s); rebuild: mise run build"
                        % (binary, case_count(bucket["cases"]), ", ".join(sorted(bucket["modules"]))))
        parts.append("foreign build " + ", ".join(hits))
    else:
        parts.append("foreign build 0 cases")
    if prestage_why:
        parts.append("prestage not run (%s)" % flat_reason(prestage_why))
    return "; ".join(part for part in parts if part)


GIT_TIMEOUT_SECONDS = 60.0


def git_answer(tree, args):
    command = ["git", "--no-optional-locks", "-C", tree] + list(args)
    try:
        proc = subprocess.run(command, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=GIT_TIMEOUT_SECONDS)
    except (OSError, subprocess.SubprocessError) as exc:
        return None, "%s: %s" % (type(exc).__name__, exc)
    if proc.returncode != 0:
        return None, "git %s exited rc=%d (%s)" % (args[0], proc.returncode,
                                                   " ".join((proc.stderr or "").split())[:120])
    return proc.stdout, None


def tree_identity_cells(tree):
    top, _why = git_answer(tree, ["rev-parse", "--show-toplevel"])
    if top is None:
        return []
    if os.path.normcase(os.path.abspath(top.strip())) != os.path.normcase(os.path.abspath(tree)):
        return []
    cells = []
    for key, argv in (("head", ["rev-parse", "--short", "HEAD"]),
                      ("branch", ["rev-parse", "--abbrev-ref", "HEAD"]),
                      ("dirty", ["status", "--porcelain"])):
        answer, _why = git_answer(tree, argv)
        if answer is None:
            continue
        if key == "dirty":
            cells.append((key, "yes" if [line for line in answer.splitlines() if line.strip()] else "no"))
        elif answer.strip():
            cells.append((key, answer.strip()))
    return cells


def exe_identity_cells(exe):
    tools = os.path.join(ROOT, "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    cells = []
    try:
        import hashing
    except ImportError:
        hashing = None
    if hashing is not None:
        try:
            cells.append(("exe_sha256", hashing.sha256_file(exe)))
        except OSError:
            pass
    cells.append(("exe_mtime", "%d" % int(os.path.getmtime(exe))))
    return cells


def run_id_of(path):
    return os.path.splitext(os.path.basename(path))[0]


def identity_cells(run_id, exe, stale_binary):
    cells = [("run_id", run_id), ("checkout", ROOT)]
    cells.extend(tree_identity_cells(ROOT))
    cells.extend(exe_identity_cells(exe))
    count = os.cpu_count()
    if count:
        cells.append(("cpu_count", "%d" % count))
    cells.append(("stale_binary", "yes" if stale_binary else "no"))
    return cells


def build_header(args, mmdm, stale_reason, jobs, actual_jobs, collected, not_run_header, prestage,
                 verdict=None, run_id=None, stale_binary=False):
    header = [("tier", run_label(args))]
    if args.pattern is not None:
        header.append(("tier-requested", args.tier))
    header += [
        ("jobs", "%d (planned concurrency %d)" % (jobs, actual_jobs)),
        ("pattern", args.pattern or DEFAULT_PATTERN),
        ("exe", mmdm),
        ("exe-mtime", fmt_time(os.path.getmtime(mmdm))),
        ("stale", stale_reason),
        ("utc", utc_stamp()),
        ("perf-target", perf_target_text(args.tier)),
        ("stall-timeout", stall_timeout_text()),
        ("prestage", "ran once: %s" % prestage.get("command") if prestage.get("ran")
         else "not run (%s)" % flat_reason(prestage.get("why"))),
        ("prestage-command", prestage.get("command") or "(not run)"),
        ("verdict", verdict if verdict is not None else "(not recorded)"),
        ("collected", collected),
    ]
    if run_id is not None:
        for key, value in identity_cells(run_id, mmdm, stale_binary):
            header.append((key, value))
    if not_run_header:
        header.append(("not-run", not_run_header))
    header.append(("compare", COMPARE_CELL))
    return header


def stdout_summary(args, jobs, requested, work_items, modules, counts, elapsed, path, not_run,
                   failures, errors, unknowns, perf):
    verdict = run_verdict(counts)
    lines = ["[INFO] tier=%s jobs=%d pattern=%s elapsed=%.1fs perf=%d"
             % (run_label(args), jobs, args.pattern or DEFAULT_PATTERN, elapsed, perf) if jobs == requested else
             "[INFO] tier=%s jobs=%d (asked for %d, there are only %d blocks to hand out, in %d modules)"
             " pattern=%s elapsed=%.1fs perf=%d"
             % (run_label(args), jobs, requested, work_items, modules, args.pattern or DEFAULT_PATTERN, elapsed, perf),
             "[RESULT] passed %d, failed %d, errored %d, skipped %d, unknown %d (per-item reasons are in the result file)%s%s"
             % (counts["pass"], counts["fail"], counts["error"], counts["skip"], counts["unknown"],
                "; not run " + not_run if not_run else "",
                ("; this run produced no verdict: %d case(s) were never judged, and not one case was"
                 " judged as a failure (a case nobody judged is not a case that was judged no)"
                 % counts["unknown"]) if verdict == RUN_VERDICT_NO_VERDICT else
                ("; %d case(s) were never judged (they are undetermined, not judged no)"
                 % counts["unknown"]) if counts["unknown"] else ""),
             "[FILE] %s (full result: one line per case [CASE] (stable prefix + verdict + elapsed), per-module [MODULE], "
             "per-block [BLOCK] (the elapsed of a module is no longer one number: its blocks run in parallel), "
             "whole-run [RUN], prestage [STAGE], and the tracebacks plus the per-item skip reasons (with the paths that were searched and the fetch-back command), "
             "sorted by module name)" % path,
             "[FILE] %s (machine readable: produced by the same recorder as the one above, one record per line; "
             "the three questions -- slowest cases / failures and skips / per-block elapsed -- are answered by reading it directly)" % jsonl_path(path)]
    for case, reason in failures:
        lines.append("[FAIL] %s: %s" % (case, reason))
    for case, reason in errors:
        lines.append("[ERROR] %s: %s" % (case, reason))
    for case, note in unknowns:
        lines.append("[UNKNOWN] %s: %s" % (case, note))
    return lines
