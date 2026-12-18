#!/usr/bin/env python3
import json
import os
import subprocess
import sys
import time

from run_all_collect import DEFAULT_PATTERN, RESULTS_DIRNAME, buckets_text, run_label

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
                                        "%s-%s-j%d.jsonl" % (stamp, tier, jobs)))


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


def module_is_dead(rc, report):
    return bool((report or {}).get("status") != "done" or rc != 0)


def died_on_text(entry):
    if not entry.get("handed_back_cases"):
        return "none"
    return entry.get("case") or "-"


def died_on_clause(entry):
    if not entry.get("dead"):
        return ""
    where = died_on_text(entry)
    if where == "none":
        return "; it never handed back its case list"
    return "" if where == "-" else "; it died while it was on %s" % where


def classify(results):
    modules = {}
    for result in results:
        report = result["report"] or {}
        handed_back_cases = isinstance(report.get("cases"), list)
        entry = {
            "module": result["module"], "slot": result["slot"], "rc": result["rc"],
            "tail": result["tail"], "elapsed": result["elapsed"], "pid": result["pid"],
            "dead": module_is_dead(result["rc"], report),
            "output": list(result.get("output") or []),
            "transcript": result.get("transcript"),
            "transcript_tail": list(result.get("transcript_tail") or []),
            "handed_back_cases": handed_back_cases,
            "case": report.get("case") or "",
            "scene_problems": list(report.get("scene_problems") or []),
            "stall": result.get("stalled"),
            "cases": list(report.get("cases") or []),
            "text": report.get("text") or "",
            "skipped": list(report.get("skipped") or []),
            "failures": list(report.get("failures") or []),
            "errors": list(report.get("errors") or []),
            "not_judged": list(report.get("not_judged") or []),
            "run": report.get("run") or 0,
            "given": report.get("module"),
            "case_times": {name: seconds for name, seconds
                           in (report.get("case_times") or []) if seconds is not None},
        }
        orphans = unattributed_verdicts(entry)
        if entry["stall"]:
            entry["status"] = "unknown"
        elif entry["given"] not in (None, result["module"]):
            entry["status"] = "mismatch"
            entry["void_note"] = ("worker %d handed back a result for another module (%r instead of %r)"
                                  % (entry["slot"], entry["given"], result["module"]))
        elif orphans:
            entry["unattributed"] = orphans
            entry["status"] = "unattributed"
        elif report.get("status") != "done" or result["rc"] != 0:
            entry["status"] = "unknown"
        else:
            entry["status"] = "ran"
        modules[result["module"]] = entry
    return modules


def worker_death_line(entry):
    if entry["rc"] is None:
        how = "would not start"
    else:
        how = "died with rc=%s" % entry["rc"]
    if entry["tail"]:
        how += " (last line: %s)" % entry["tail"]
    return how + died_on_clause(entry)


def module_note(entry):
    if entry.get("void_note"):
        return entry["void_note"]
    if entry.get("stall"):
        return entry["stall"] + died_on_clause(entry)
    if entry["status"] == "unattributed":
        return ("worker %d handed back %d verdict(s) that belong to no case this module ran (%s)"
                " => which case they belong to is unknown, so this module's verdict is void"
                % (entry["slot"], len(entry["unattributed"]),
                   "; ".join(unattributed_note(item) for item in entry["unattributed"])))
    return "worker %d %s" % (entry["slot"], worker_death_line(entry))


def skip_census(skipped):
    lines = ["[SKIP-CENSUS] skipped %d (a skip is not a failure; rc is decided only by failures / errors / unknowns)" % len(skipped)]
    if not skipped:
        lines.append("[SKIP-CENSUS]   0: every case in this module really ran")
    for item in skipped:
        lines.append("[SKIP-CENSUS]   %s :: %s" % (verdict_label(item), item["reason"]))
    return lines


class ResultRecorder(object):

    def __init__(self, header):
        self.header = dict(header)
        self.run_row = None
        self.stages = []
        self.modules = []
        self.cases = []

    def record_run(self, **fields):
        self.run_row = fields

    def record_stage(self, **fields):
        self.stages.append(fields)

    def record_module(self, **fields):
        self.modules.append(fields)

    def record_case(self, **fields):
        self.cases.append(fields)

    def jsonl_lines(self):
        lines = [json.dumps({"kind": "header", "fields": self.header}, ensure_ascii=False)]
        if self.run_row is not None:
            lines.append(json.dumps({"kind": "run", **self.run_row}, ensure_ascii=False))
        for item in self.stages:
            lines.append(json.dumps({"kind": "stage", **item}, ensure_ascii=False))
        for module in self.modules:
            lines.append(json.dumps({"kind": "module", **module}, ensure_ascii=False))
        for row in self.cases:
            lines.append(json.dumps({"kind": "case", **row}, ensure_ascii=False))
        return lines


COUNTED_STATUSES = ("pass", "fail", "error", "skip", "unknown")
NO_CASE_LIST_SUFFIX = "no-case-list"

RUN_VERDICT_GREEN = "green"
RUN_VERDICT_PRODUCT_RED = "product-red"
RUN_VERDICT_NO_VERDICT = "no-verdict"


def run_verdict(counts):
    if counts["fail"] or counts["error"]:
        return RUN_VERDICT_PRODUCT_RED
    if counts["unknown"]:
        return RUN_VERDICT_NO_VERDICT
    return RUN_VERDICT_GREEN


VOID_STATUSES = ("unknown", "mismatch", "unattributed", "no-result")


def case_verdicts(entry, note):
    recorded = {}
    for status, items in (("fail", entry["failures"]), ("error", entry["errors"]), ("skip", entry["skipped"])):
        for item in items:
            recorded.setdefault(item["case"], (status, item))
    not_judged = {}
    for item in entry.get("not_judged") or []:
        not_judged.setdefault(item["case"], item)
    rows = []
    for case in entry["cases"]:
        elapsed = entry["case_times"].get(case)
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
        elif note:
            rows.append({"case": case, "status": "unknown", "reason": note, "elapsed": None})
        else:
            rows.append({"case": case, "status": "pass", "reason": "", "elapsed": elapsed})
    return rows


def unnamed_case_id(entry):
    return "%s.%s" % (entry.get("module") or "the-module", NO_CASE_LIST_SUFFIX)


def module_account(entry):
    note = module_note(entry) if entry["status"] in VOID_STATUSES else ""
    rows = case_verdicts(entry, note)
    if note and not entry["cases"]:
        rows.append({"case": unnamed_case_id(entry), "status": "unknown",
                     "reason": note, "elapsed": None})
    return {"rows": rows}


def case_rows(name, entry):
    return [dict(row, module=name) for row in module_account(entry)["rows"]]


def module_scoreboard(entry):
    counts = dict((status, 0) for status in COUNTED_STATUSES)
    for row in module_account(entry)["rows"]:
        if row["status"] in counts:
            counts[row["status"]] += 1
    return {"pass": counts["pass"], "fail": counts["fail"], "error": counts["error"],
            "skip": counts["skip"], "unknown": counts["unknown"],
            "elapsed": round(float(entry["elapsed"] or 0.0), 3)}


def record_into(recorder, entries, order, prestage, args, jobs, counts, elapsed):
    recorder.record_run(tier=run_label(args), jobs=jobs, elapsed=float(elapsed), cases=counts["cases"],
                        passed=counts["pass"], failed=counts["fail"], errored=counts["error"],
                        skipped=counts["skip"], unknown=counts["unknown"])
    recorder.record_stage(name="package", ran=bool(prestage.get("ran")),
                          rc=prestage.get("rc"), elapsed=float(prestage.get("elapsed") or 0.0),
                          command=prestage.get("command"),
                          why=None if prestage.get("ran") else prestage.get("why"))
    for name in order:
        entry = entries.get(name)
        if entry is None:
            continue
        scores = module_scoreboard(entry)
        recorder.record_module(module=name, cases=len(entry["cases"]),
                               status=entry["status"],
                               passed=scores["pass"], failed=scores["fail"],
                               errored=scores["error"], skipped=scores["skip"],
                               unknown=scores["unknown"], elapsed=scores["elapsed"])
        for row in case_rows(name, entry):
            recorder.record_case(**row)
    return recorder


def not_run_text(pattern, tier, prestage_why, with_modules=False):
    parts = [buckets_text(pattern, tier, with_modules=with_modules)]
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
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    cells = []
    try:
        from tools.common import hashing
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


def identity_cells(run_id, exe):
    cells = [("run_id", run_id), ("checkout", ROOT)]
    cells.extend(tree_identity_cells(ROOT))
    cells.extend(exe_identity_cells(exe))
    count = os.cpu_count()
    if count:
        cells.append(("cpu_count", "%d" % count))
    return cells


def build_header(args, mmdm, jobs, actual_jobs, collected, verdict, run_id):
    header = {
        "tier": run_label(args),
        "pattern": args.pattern or DEFAULT_PATTERN,
        "jobs": "%d (planned concurrency %d)" % (jobs, actual_jobs),
        "exe": mmdm,
        "utc": utc_stamp(),
        "verdict": verdict,
        "collected": collected,
    }
    for key, value in identity_cells(run_id, mmdm):
        header[key] = value
    return header


def result_file_line(path):
    return ("[FILE] %s (JSONL result: one record per line, kinds header / run / stage / module / case)"
            % path)


def stdout_summary(args, jobs, requested, work_items, modules, counts, elapsed, path, not_run,
                   failures, errors, unknowns):
    verdict = run_verdict(counts)
    if jobs == requested:
        info = ("[INFO] tier=%s jobs=%d pattern=%s elapsed=%.1fs"
                % (run_label(args), jobs, args.pattern or DEFAULT_PATTERN, elapsed))
    else:
        info = ("[INFO] tier=%s jobs=%d (asked for %d, there are only %d modules)"
                " pattern=%s elapsed=%.1fs"
                % (run_label(args), jobs, requested, work_items, args.pattern or DEFAULT_PATTERN, elapsed))
    lines = [info,
             "[RESULT] passed %d, failed %d, errored %d, skipped %d, unknown %d (per-item reasons are in the result file)%s%s"
             % (counts["pass"], counts["fail"], counts["error"], counts["skip"], counts["unknown"],
                "; not run " + not_run if not_run else "",
                ("; this run produced no verdict: %d case(s) were never judged, and not one case was"
                 " judged as a failure (a case nobody judged is not a case that was judged no)"
                 % counts["unknown"]) if verdict == RUN_VERDICT_NO_VERDICT else
                ("; %d case(s) were never judged (they are undetermined, not judged no)"
                 % counts["unknown"]) if counts["unknown"] else ""),
             result_file_line(path)]
    for case, reason in failures:
        lines.append("[FAIL] %s: %s" % (case, reason))
    for case, reason in errors:
        lines.append("[ERROR] %s: %s" % (case, reason))
    for case, note in unknowns:
        lines.append("[UNKNOWN] %s: %s" % (case, note))
    return lines
