#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""八个动词的输出与两个出口的渲染（verdict 那两行在 account 那一份里）。

failures / modules / not-run（一份读数）与 timing / latest / find（几份读数）各自把记录说成人能读的
几行：默认有界（十几行以内）、身份字段永不截断、第一行永远是身份。render / render_md 是两个出口
（--md 印的是同一份报告的表格那一面）。
"""

import json
import math
import os
import statistics
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from test_readings_account import (
    account_mismatches,
    count_cases,
    counts_line,
    is_green,
    module_count_mismatches,
    run_counts,
    verdict,
)

from test_readings_identity import (
    identify,
    identity_line,
)

from test_readings_load import (
    load_run,
    load_summary,
    twin_path,
)

from test_readings_model import (
    COUNT_WORDS,
    DEFAULT_LIMIT_PAIRED,
    block_log_tail,
    FORMAT_VERSION,
    FORMAT_VERSION_NOTE,
    RED_STATUSES,
    RESULTS_DIRNAME,
    ROOT,
    ReadingsError,
    bounded,
    limit_of,
    seconds_text,
    tail_lines_of,
    verdict_cell,
)


# ============================ 各动词的报告 ============================


def make_verdict(paths, args):
    """verdict PATH...：一行身份 + 一行计数（需求书 §二.1）。"""
    limit = limit_of(args)
    readings = [load_run(path) for path in bounded(paths, limit)]
    lines = []
    rows = []
    rc = 0
    for index, reading in enumerate(readings):
        report = verdict(reading)
        if index:
            lines.append("")
        lines.append(identity_line(report["identity"]))
        lines.append(counts_line(report["counts"], report["green"],
                                (report["header_verdict"], report["header_verdict_word"])))
        for note in report["notes"]:
            lines.append("note: %s" % note)
        rows.append({"identity": report["identity"], "counts": report["counts"], "green": report["green"],
                     "truncated": report["truncated"], "format": report["format"],
                     #   头部那一格（票 load/03）逐条带上：--json 的消费者要能直接读到那个词。
                     "header_verdict": report["header_verdict"],
                     "header_verdict_word": report["header_verdict_word"]})
        rc = max(rc, report["rc"])
    if limit is not None and len(paths) > len(readings):
        lines.append("... %d more reading(s) (use --all or --limit N)" % (len(paths) - len(readings)))
    return {"verb": "verdict", "identity": rows[0]["identity"] if rows else None,
            "counts": rows[0]["counts"] if rows else None,
            "green": rows[0]["green"] if rows else False,
            "counts_source": ("the run record in the file (the reader never recomputes pass/fail)"),
            "rc": rc, "lines": lines, "rows": rows, "tables": [], "problems": [],
            "format_version": readings[0]["format_version"] if readings else FORMAT_VERSION,
            "format_version_note": readings[0]["format_version_note"] if readings else FORMAT_VERSION_NOTE,
            "header_absent": readings[0]["header_absent"] if readings else [],
            "header_unexpected": readings[0]["header_unexpected"] if readings else [],
            "header_verdict": rows[0]["header_verdict"] if rows else None,
            "header_verdict_word": rows[0]["header_verdict_word"] if rows else None,
            "unknown_kinds": readings[0]["unknown_kinds"] if readings else [],
            "unknown_fields": readings[0]["unknown_fields"] if readings else []}


def case_rows_in_order(readings):
    return [{"module": row.get("module"), "case": row.get("case"), "status": row.get("status"),
             "reason": row.get("reason") or "", "elapsed": row.get("elapsed")} for row in readings["cases"]]


def transcript_tail(readings, module, count):
    """那个模块的现场尾巴（--tail 才走这条路）。

    优先人读那份挂着的转录（那是全文）；机读那份没有挂转录，但它带着**每一块自己那份转录的尾巴**
    —— 写入端当场读下来的那一小截，有它就印它，没有才说「这份读数没有转录」并指一下孪生在哪。
    """
    chunks = [chunk for chunk in readings["transcripts"] if chunk["module"] == module]
    if not chunks:
        recorded = [block for block in readings["blocks"]
                    if block.get("module") == module and block_log_tail(block)]
        if recorded:
            lines = []
            for block in recorded:
                lines.append("  ----- %s / %s (the tail this file records for that block) -----"
                             % (block.get("module"), block.get("block")))
                lines.append("  %s" % block_log_tail(block))
            return lines
        note = (" (no transcript chunk for %s in this reading)" % (module or "?"))
        if readings["format"] != "txt" and os.path.isfile(twin_path(readings)):
            note = (" (the machine-readable twin carries no transcripts at all: read %s)"
                    % twin_path(readings))
        elif readings["format"] != "txt":
            note = " (the machine-readable twin carries no transcripts at all)"
        return ["  --tail:%s" % note]
    lines = []
    for chunk in chunks:
        lines.append("  ----- %s / %s -----" % (chunk["module"], chunk["block"]))
        body = chunk["lines"]
        tail = body[-count:]
        if len(body) > len(tail):
            lines.append("  ... %d earlier line(s) of this block's transcript" % (len(body) - len(tail)))
        for line in tail:
            lines.append("  " + line)
    return lines


def make_failures(paths, args):
    """failures PATH：红的那几条（fail / error），一行一条 + 原因一行；--tail 才展开现场。"""
    readings = load_run(paths[0])
    counts = run_counts(readings)
    green = is_green(readings)
    ident = identify(readings)
    limit = limit_of(args, DEFAULT_LIMIT_PAIRED)
    tail = tail_lines_of(args)
    rows = case_rows_in_order(readings)
    reds = [row for row in rows if row["status"] in RED_STATUSES]
    undetermined = [row for row in rows if row["status"] == "unknown"]
    shown = bounded(reds, limit)
    lines = [identity_line(ident), counts_line(counts, green, verdict_cell(readings))]
    if not reds:
        lines.append("failures: none (no case record carries status=fail or status=error)")
    for row in shown:
        lines.append("[%s] %s %s (elapsed=%s)" % (row["status"].upper(), row["module"], row["case"],
                                                  seconds_text(row["elapsed"])))
        lines.append("    reason: %s" % (row["reason"] or "(the record carries no reason)"))
        if tail is not None:
            lines.extend(transcript_tail(readings, row["module"], tail))
    if limit is not None and len(reds) > len(shown):
        lines.append("... %d more failure(s) (use --all or --limit N)" % (len(reds) - len(shown)))
    if undetermined:
        lines.append("this reading also carries %d undetermined case(s) (status=unknown): they are not green"
                     " either; use not-run or modules for those" % len(undetermined))
    if readings["truncated"]:
        lines.append("note: the file looks truncated, so a failure could sit past the cut")
    for item in account_mismatches(readings):
        lines.append("account: %s (the reader does not invent the missing verdict)" % item)
    tables = [{"title": "failures", "columns": ["module", "case", "status", "elapsed", "reason"],
               "rows": [[row["module"], row["case"], row["status"], seconds_text(row["elapsed"]),
                         row["reason"]] for row in shown]}]
    return {"verb": "failures", "identity": ident, "rc": 0 if green else 1, "lines": lines,
            "rows": shown, "tables": tables, "problems": readings["problems"]}


def module_rows_of(readings):
    """每个模块一行所需的那笔账（module / block / case 三种记录 join 起来，只读不判）。

    那个模块**自己那笔账**（模块记录上的五个计数与累计块耗时）在场时**以它为准**：它是写入端
    「一处账」的渲染（与逐条 [CASE] 行同源）。老读数的模块记录没有这几格，那时这一层的退路是
    自己数 case 行（`count_cases`），并把「这是我数的」写进 counts_source —— 两个来源都在 --json 里，
    而它们不一样时由 module_count_mismatches 说出来（形状事实，不裁定谁对）。
    """
    modules = {}
    order = []
    def cell_for(name):
        if name not in modules:
            modules[name] = {"module": name, "recorded_cases": None, "recorded_blocks": None,
                             "cold_starts": None, "budget": None, "status": None,
                             "recorded_counts": {}, "recorded_elapsed": None, "counts_source": None,
                             "elapsed_source": None}
            order.append(name)
        return modules[name]
    for row in readings["modules"]:
        cell = cell_for(row.get("module") or "(no module recorded)")
        cell["recorded_cases"] = row.get("cases")
        cell["recorded_blocks"] = row.get("blocks")
        cell["cold_starts"] = row.get("window_cold_starts")
        cell["budget"] = row.get("cold_start_budget")
        cell["status"] = row.get("status")
        cell["recorded_counts"] = dict((word, row.get(word)) for word in COUNT_WORDS
                                       if row.get(word) is not None)
        cell["recorded_elapsed"] = row.get("elapsed")
    for row in readings["blocks"]:
        cell = cell_for(row.get("module") or "(no module recorded)")
        cell.setdefault("block_rcs", []).append(row.get("rc"))
        cell.setdefault("block_elapsed", 0.0)
        if row.get("elapsed") is not None:
            cell["block_elapsed"] += float(row["elapsed"])
        cell.setdefault("block_rows", 0)
        cell["block_rows"] += 1
    for name in order:
        cell = modules[name]
        cell.update(count_cases(readings, module=name))
        if cell["recorded_counts"]:
            cell["counts_source"] = "the module record (the writer's one account, rendered for both twins)"
            for word, number in cell["recorded_counts"].items():
                cell[word] = number
        else:
            cell["counts_source"] = "the case rows of this module (this file's module record carries no counts)"
        cell["elapsed_source"] = ("the module record" if cell["recorded_elapsed"] is not None
                                  else "not recorded in this file (only the blocks carry an elapsed)")
        rcs = cell.get("block_rcs", [])
        cell["block_rcs"] = sorted(set(rcs), key=lambda value: (value is None, value))
        cell["block_elapsed"] = round(cell.get("block_elapsed", 0.0), 3)
        cell["block_rows"] = cell.get("block_rows", 0)
        cell["over_budget"] = (cell["budget"] is not None and cell["cold_starts"] is not None
                               and cell["cold_starts"] > cell["budget"])
    return [modules[name] for name in order]


def rcs_text(cell):
    rcs = cell.get("block_rcs") or []
    return "-" if not rcs else ",".join("None" if value is None else str(value) for value in rcs)


def module_line(cell):
    return ("%s cases=%s pass=%d fail=%d err=%d skip=%d unknown=%d not-run=%d rows=%d blocks=%s(%d)"
            " rc=%s sum_block_elapsed=%.1fs elapsed=%s cold_starts=%s budget=%s%s"
            % (cell["module"], cell["recorded_cases"], cell["passed"], cell["failed"], cell["errored"],
               cell["skipped"], cell["unknown"], cell["not-run"], cell["rows"], cell["recorded_blocks"],
               cell["block_rows"], rcs_text(cell), cell["block_elapsed"],
               seconds_text(cell["recorded_elapsed"]), dash(cell["cold_starts"]),
               dash(cell["budget"]), " *OVER-BUDGET" if cell["over_budget"] else ""))


def dash(value):
    """缺的那一格写 -（与写入端人读那份同一口径：window_cold_start_budget=- 就是「这个模块没有预算」）。"""
    return "-" if value is None else value


def sort_modules(rows, sort):
    if sort == "cases":
        rows.sort(key=lambda cell: (-(cell["recorded_cases"] or cell["rows"] or 0), cell["module"]))
    elif sort == "fail":
        rows.sort(key=lambda cell: (-(cell["failed"] + cell["errored"] + cell["unknown"]), cell["module"]))
    elif sort == "elapsed":
        rows.sort(key=lambda cell: (-cell["block_elapsed"], cell["module"]))
    elif sort == "over":
        rows.sort(key=lambda cell: (not cell["over_budget"], -(cell["cold_starts"] or 0), cell["module"]))
    return rows


def make_modules(paths, args):
    """modules PATH：每模块一行 —— cases / 五个计数 / 未跑 / blocks / rc / 累计块耗时 / 冷启 / 预算。"""
    readings = load_run(paths[0])
    counts = run_counts(readings)
    green = is_green(readings)
    ident = identify(readings)
    rows = sort_modules(module_rows_of(readings), getattr(args, "sort", None) or "name")
    limit = limit_of(args)
    shown = bounded(rows, limit)
    lines = [identity_line(ident), counts_line(counts, green, verdict_cell(readings)),
             "modules: %d module(s) recorded (the five counts come from that module's own record when it"
             " carries them, otherwise they are counted from its case rows; elapsed= is the module record's"
             " own number and sum_block_elapsed= is what this reader adds up from the block rows)" % len(rows)]
    if not readings["modules"]:
        lines.append("note: this file carries no module record at all (the reader does not invent one)")
    for cell in shown:
        lines.append(module_line(cell))
    if limit is not None and len(rows) > len(shown):
        lines.append("... %d more module(s) (use --all or --limit N)" % (len(rows) - len(shown)))
    for item in account_mismatches(readings) + module_count_mismatches(readings):
        lines.append("account: %s" % item)
    tables = [{"title": "modules",
               "columns": ["module", "cases", "passed", "failed", "errored", "skipped", "unknown",
                           "not-run", "rows", "blocks", "rc", "sum_block_elapsed", "cold_starts", "budget"],
               "rows": [[cell["module"], cell["recorded_cases"], cell["passed"], cell["failed"],
                         cell["errored"], cell["skipped"], cell["unknown"], cell["not-run"], cell["rows"],
                         cell["recorded_blocks"], rcs_text(cell), "%.1fs" % cell["block_elapsed"],
                         dash(cell["cold_starts"]), dash(cell["budget"])] for cell in shown]}]
    return {"verb": "modules", "identity": ident, "rc": 0 if green else 1, "lines": lines,
            "rows": shown, "tables": tables, "problems": readings["problems"]}


def died_on_of(readings, block):
    """这一块**死在哪一例**（票 load/02）：块记录自己的 died_on 那一格，或者人读那份的 [BLOCK-DEATH] 行。

    两种孪生说同一件事（写入端一个 record() 渲染两次），所以两处都认；都没有就如实返回 None
    （老读数里没有这一格 —— 那时只能从转录尾巴上看出它在跑哪一例）。
    """
    if block.get("died_on") is not None:
        return block.get("died_on")
    for row in readings["block_deaths"]:
        if (row.get("module"), row.get("block")) == (block.get("module"), block.get("block")):
            return row.get("died_on")
    return None


def scene_problems_of(readings, module, block):
    """这一块自己交代的写盘失败（人读那份的 [BLOCK-SCENE] 行 / 机读那份的 scene_problems 格）。"""
    return [item["problem"] for item in readings["scene_problems"]
            if item["module"] == module and item["block"] == block]


def dead_block_shape(readings, block):
    """一块「没有用例」或「rc 非零」的形状**事实**（不给裁定：flaky 这个词不在这里出现）。"""
    parts = ["module=%s block=%s pid=%s rc=%s cases=%s elapsed=%s"
             % (block.get("module"), block.get("block"), block.get("pid"), block.get("rc"),
                block.get("cases"), seconds_text(block.get("elapsed")))]
    where = died_on_of(readings, block)
    if where is not None:
        parts.append("died_on=%s" % where)
    if block.get("dead") is not None:
        parts.append("dead=%s" % ("yes" if block.get("dead") else "no"))
    if readings["format"] == "txt":
        chunk = [item for item in readings["transcripts"]
                 if item["module"] == block.get("module") and item["block"] == block.get("block")]
        parts.append("the transcript is attached (%d line(s))" % (len(chunk[0]["lines"]) if chunk else 0))
    else:
        parts.append("the machine-readable twin carries no transcript (%s)" % twin_path(readings))
    parts.append("whether another run was in flight at the same time is not recorded in this file")
    return "; ".join(parts)


def make_not_run(paths, args):
    """not-run PATH：这一档**没跑什么、为什么没跑**（档位关系 + per-item 的 skip/unknown 原因）。"""
    readings = load_run(paths[0])
    counts = run_counts(readings)
    green = is_green(readings)
    ident = identify(readings)
    header = readings["header"]
    limit = limit_of(args)
    lines = [identity_line(ident), counts_line(counts, green, verdict_cell(readings))]
    rows = []
    if "collected" in header:
        lines.append("collected: %s" % header["collected"])
        rows.append({"class": "scope", "item": "collected", "reason": header["collected"]})
    else:
        lines.append("collected: the header carries no collected cell for this run")
    if "not-run" in header:
        lines.append("not-run: %s" % header["not-run"])
        rows.append({"class": "scope", "item": "not-run", "reason": header["not-run"]})
    else:
        lines.append("not-run: the header carries no not-run cell (this run reports no scope)")
    for name in ("prestage", "prestage-command"):
        if name in header:
            lines.append("%s: %s" % (name, header[name]))
            rows.append({"class": "stage", "item": name, "reason": header[name]})
    cases = case_rows_in_order(readings)
    skipped = [row for row in cases if row["status"] == "skip"]
    unknown = [row for row in cases if row["status"] == "unknown"]
    odd_modules = [cell for cell in module_rows_of(readings) if cell["status"] not in (None, "ran")]
    dead = [row for row in readings["blocks"] if (row.get("cases") or 0) == 0 or row.get("rc") not in (0, None)]
    lines.append("undetermined/not run: %d module(s) with a status other than ran, %d skip(s), %d unknown"
                 " case(s), %d block(s) with no case or a non-zero rc"
                 % (len(odd_modules), len(skipped), len(unknown), len(dead)))
    for cell in bounded(odd_modules, limit):
        lines.append("module %s: status=%s (the runner did not call this module's verdict)"
                     % (cell["module"], cell["status"]))
        rows.append({"class": "module", "item": cell["module"], "reason": "status=%s" % cell["status"]})
    if len(odd_modules) > len(bounded(odd_modules, limit)):
        lines.append("... %d more module(s) with no verdict (use --all)" % (len(odd_modules) - len(bounded(odd_modules, limit))))
    for row in bounded(skipped, limit):
        lines.append("skip: %s %s :: %s" % (row["module"], row["case"], row["reason"]))
        rows.append({"class": "skip", "item": row["case"], "reason": row["reason"]})
    if limit is not None and len(skipped) > limit:
        lines.append("... %d more skip(s) (use --all or --limit N)" % (len(skipped) - limit))
    for row in bounded(unknown, limit):
        lines.append("unknown: %s %s :: %s" % (row["module"], row["case"], row["reason"]))
        rows.append({"class": "unknown", "item": row["case"], "reason": row["reason"]})
    if limit is not None and len(unknown) > limit:
        lines.append("... %d more unknown case(s) (use --all or --limit N)" % (len(unknown) - limit))
    for row in bounded(dead, limit):
        shape = dead_block_shape(readings, row)
        lines.append("block: %s" % shape)
        #   结构化那几格也一并给：--json 的消费者要能**直接读到** died_on（一份读数里除了用例清单，
        #   它是最有用的一格），而不是从上面那句话里啃出来。
        rows.append({"class": "block", "item": "%s/%s" % (row.get("module"), row.get("block")),
                     "reason": shape, "died_on": died_on_of(readings, row),
                     "dead": row.get("dead"), "rc": row.get("rc"), "cases": row.get("cases"),
                     "scene_problems": scene_problems_of(readings, row.get("module"), row.get("block"))})
    if limit is not None and len(dead) > limit:
        lines.append("... %d more block(s) with no case or a non-zero rc (use --all or --limit N)"
                     % (len(dead) - limit))
    scenes = readings["scene_problems"]
    if scenes:
        #   「这一块没能把它自己的现场写全」是**缺件**，不是判决：它说的是「本来能读到的现场有一部分没
        #   写下来」，所以它住在 not-run 这一节（那份缺失的清单本来就归这里）。
        lines.append("scene: %d block(s) could not write their scene in full (what they printed or which"
                     " case they were on may be missing; the runner names each one below)" % len(scenes))
        for item in bounded(scenes, limit):
            lines.append("scene: %s/%s :: %s" % (item["module"], item["block"], item["problem"]))
            rows.append({"class": "scene", "item": "%s/%s" % (item["module"], item["block"]),
                         "reason": item["problem"]})
        if limit is not None and len(scenes) > limit:
            lines.append("... %d more scene problem(s) (use --all or --limit N)" % (len(scenes) - limit))
    if not rows:
        lines.append("this reading names nothing that did not run")
    tables = [{"title": "not run / undetermined", "columns": ["class", "item", "reason"],
               "rows": [[row["class"], row["item"], row["reason"]] for row in rows]}]
    return {"verb": "not-run", "identity": ident, "rc": 0 if green else 1, "lines": lines,
            "rows": rows, "tables": tables, "problems": readings["problems"]}


# ============================ timing / latest / find ============================


def discover_readings(directory, limit=None):
    """一个结果目录里的读数，**新的在前**（按文件名里的 UTC 戳排：解析器不读时钟）。

    同一个 run_id 的两份孪生只算一条：机读孪生优先（人读那份只在没有它时上场，比如老证据）。
    """
    try:
        names = os.listdir(directory)
    except OSError as exc:
        raise ReadingsError("cannot list %s: %s" % (directory, exc))
    stems = {}
    for name in names:
        stem, ext = os.path.splitext(name)
        if ext.lower() not in (".jsonl", ".txt"):
            continue
        if not os.path.isfile(os.path.join(directory, name)):
            continue
        current = stems.get(stem)
        if current is None or (ext.lower() == ".jsonl" and current.lower().endswith(".txt")):
            stems[stem] = name
    ordered = sorted(stems, reverse=True)
    if limit is not None:
        ordered = ordered[:limit]
    return [os.path.join(directory, stems[stem]) for stem in ordered]


def results_dir_of(argument):
    """一个参数要么就是结果目录，要么是一棵树（那就认它下面的 build/test-results）。"""
    nested = os.path.join(argument, RESULTS_DIRNAME)
    if os.path.isdir(nested):
        return nested
    return argument


def expand_paths(arguments, limit=None, tier=None):
    """参数里的目录 -> 那个目录里被收录的那些读数（同一个 run_id 的两份孪生只算一份）。

    tier 非空时只留那一档的读数（按 header.tier 判，不按文件名猜），并且**先过滤再截断**：
    否则 --limit 3 --tier self-test 会取最近三条再筛，一条也不剩。
    """
    paths = []
    for argument in arguments:
        if not os.path.isdir(argument):
            paths.append(argument)
            continue
        for path in discover_readings(results_dir_of(argument), None):
            if tier is not None and load_summary(path)["header"].get("tier") != tier:
                continue
            paths.append(path)
            if limit is not None and len(paths) >= limit:
                return paths
    if tier is not None or limit is None:
        return paths
    return paths[:limit]


def percentile(values, fraction):
    """已排序的一份数值里的分位点（取最近的**上**界那一项；n=1 就是那一项）。"""
    if not values:
        return None
    index = max(0, min(len(values) - 1, math.ceil(fraction * len(values)) - 1))
    return values[index]


def make_timing(paths, args):
    """timing PATH...：跨多趟按 case 名聚合耗时（中位 / 最大 / p90），另给 perf 记录一栏。"""
    limit = limit_of(args)
    expand = None if getattr(args, "all", False) else limit
    list_paths = expand_paths(paths, expand, tier=getattr(args, "tier", None))
    if not list_paths:
        raise ReadingsError("no reading found under %s%s" % (", ".join(paths),
                                                             "" if not getattr(args, "tier", None)
                                                             else " for tier=%s" % args.tier))
    readings = [load_run(path) for path in list_paths]
    aggregates = {}
    perf_rows = []
    work_rows = []
    for reading in readings:
        ident = identify(reading)
        for row in reading["cases"]:
            case = row.get("case")
            if case is None:
                continue
            cell = aggregates.setdefault(case, {"case": case, "module": row.get("module"),
                                                "values": [], "runs": 0})
            cell["runs"] += 1
            if row.get("elapsed") is not None:
                cell["values"].append(float(row["elapsed"]))
        for row in reading["perfs"]:
            if row.get("module") is None:
                #   整趟那一行（[PERF] 的第二个生产者）：它不属于任何一块，所以另起一栏，不与块那一行混排。
                work_rows.append({"reading": ident["run_id"], "work": row.get("work"),
                                  "blocks": row.get("blocks"), "floor": row.get("floor")})
                continue
            perf_rows.append({"reading": ident["run_id"], "module": row.get("module"),
                              "block": row.get("block"), "elapsed": row.get("elapsed"),
                              "target": row.get("target"), "rc": row.get("rc"), "cases": row.get("cases")})
    rows = list(aggregates.values())
    for cell in rows:
        values = sorted(cell["values"])
        cell["recorded"] = len(values)
        cell["median"] = statistics.median(values) if values else None
        cell["max"] = max(values) if values else None
        cell["p90"] = percentile(values, 0.9)
    sort = getattr(args, "sort", None) or "p90"
    if sort == "max":
        rows.sort(key=lambda cell: (-(cell["max"] or 0.0), cell["case"]))
    elif sort == "name":
        rows.sort(key=lambda cell: cell["case"])
    else:
        rows.sort(key=lambda cell: (-(cell["p90"] or 0.0), -(cell["max"] or 0.0), cell["case"]))
    shown = bounded(rows, limit)
    lines = [identity_line(identify(readings[0])),
             "timing: %d reading(s), %d case name(s) aggregated (median / max / p90 over the readings that"
             " recorded that case)" % (len(readings), len(rows))]
    for cell in shown:
        lines.append("%s runs=%d recorded=%d median=%s max=%s p90=%s"
                     % (cell["case"], cell["runs"], cell["recorded"], seconds_text(cell["median"]),
                        seconds_text(cell["max"]), seconds_text(cell["p90"])))
    if limit is not None and len(rows) > len(shown):
        lines.append("... %d more case name(s) (use --all or --limit N)" % (len(rows) - len(shown)))
    if perf_rows:
        lines.append("perf rows (elapsed vs target; the runner calls a perf row a hint, not a verdict): %d"
                     % len(perf_rows))
        for row in bounded(perf_rows, limit):
            lines.append("%s %s/%s elapsed=%s target=%s rc=%s cases=%s"
                         % (row["reading"], row["module"], row["block"], seconds_text(row["elapsed"]),
                            seconds_text(row["target"]), row["rc"], row["cases"]))
    if work_rows:
        lines.append("whole-run work ([PERF] run rows: work / blocks / work divided by jobs; the runner calls"
                     " these hints too): %d" % len(work_rows))
        for row in bounded(work_rows, limit):
            lines.append("%s work=%s blocks=%s floor=%s"
                         % (row["reading"], seconds_text(row["work"]),
                            "-" if row["blocks"] is None else row["blocks"], seconds_text(row["floor"])))
    tables = [{"title": "case timing", "columns": ["case", "runs", "recorded", "median", "max", "p90"],
               "rows": [[cell["case"], cell["runs"], cell["recorded"], seconds_text(cell["median"]),
                         seconds_text(cell["max"]), seconds_text(cell["p90"])] for cell in shown]}]
    rc = 0
    for reading in readings:
        if not is_green(reading):
            rc = 1
    return {"verb": "timing", "identity": identify(readings[0]), "rc": rc, "lines": lines,
            "rows": shown, "tables": tables, "problems": [], "perf_rows": perf_rows,
            "work_rows": work_rows,
            "readings": [reading["path"] for reading in readings]}


def summary_row(path, tier=None):
    summary = load_summary(path)
    if tier and summary["header"].get("tier") != tier:
        return None
    ident = identify(summary)
    counts = run_counts(summary)
    return {"identity": ident, "counts": counts, "truncated": summary["truncated"],
            "green": is_green(summary), "format": summary["format"]}


def make_latest(paths, args):
    """latest TREE...：一棵树（或一个结果目录）最近的那几趟 —— 每棵树最新一趟 + commit + 脏不脏。"""
    limit = limit_of(args)
    tier = getattr(args, "tier", None)
    rows = []
    for argument in paths:
        directory = results_dir_of(argument)
        if not os.path.isdir(directory):
            raise ReadingsError("%s is neither a result directory nor a tree with %s under it"
                                % (argument, RESULTS_DIRNAME))
        for path in discover_readings(directory, None):
            row = summary_row(path, tier)
            if row is not None:
                rows.append(row)
    if not rows:
        return {"verb": "latest", "identity": None, "rc": 1, "rows": [], "tables": [], "problems": [],
                "lines": ["#(no reading)",
                          "latest: no reading found under %s" % ", ".join(paths)]}
    shown = bounded(rows, limit)
    lines = [identity_line(shown[0]["identity"]),
             "latest: %d reading(s), newest first (ordered by the UTC stamp in the file name; the reader"
             " reads no clock)%s" % (len(rows), " [tier=%s]" % tier if tier else "")]
    table_rows = []
    for row in shown:
        counts = row["counts"] or {}
        lines.append("#%s %s %s@%s %s (dirty=%s, branch=%s) passed=%s failed=%s errored=%s skipped=%s unknown=%s"
                     % (row["identity"]["run_id"], row["identity"]["tier"],
                        row["identity"]["tree"] or "(tree unknown)", row["identity"]["commit"] or "(unknown)",
                        row["identity"]["exe"] or "(no exe cell)",
                        {True: "yes", False: "no", None: "unknown"}[row["identity"]["dirty"]],
                        row["identity"]["branch"] or "unknown", counts.get("passed"), counts.get("failed"),
                        counts.get("errored"), counts.get("skipped"), counts.get("unknown")))
        table_rows.append([row["identity"]["run_id"], row["identity"]["tier"], row["identity"]["tree"],
                           row["identity"]["commit"],
                           {True: "yes", False: "no", None: "unknown"}[row["identity"]["dirty"]],
                           row["green"], counts.get("passed"), counts.get("failed"), counts.get("errored"),
                           counts.get("skipped"), counts.get("unknown")])
    if limit is not None and len(rows) > len(shown):
        lines.append("... %d more reading(s) (use --all or --limit N)" % (len(rows) - len(shown)))
    tables = [{"title": "latest", "columns": ["run_id", "tier", "tree", "commit", "dirty", "green",
                                              "passed", "failed", "errored", "skipped", "unknown"],
               "rows": table_rows}]
    return {"verb": "latest", "identity": shown[0]["identity"], "rc": 0, "lines": lines, "rows": shown,
            "tables": tables, "problems": []}


def make_find(paths, args):
    """find [DIR...]：X 之前最近的一趟（--green 才是最近一趟绿的）。"""
    before = getattr(args, "before", None)
    want_green = bool(getattr(args, "green", False))
    tier = getattr(args, "tier", None)
    arguments = list(paths) or [os.path.join(ROOT, RESULTS_DIRNAME)]
    candidates = []
    for argument in arguments:
        if os.path.isdir(argument):
            candidates.extend(discover_readings(results_dir_of(argument), None))
        elif os.path.isfile(argument):
            candidates.append(argument)
        else:
            raise ReadingsError("%s is neither a result directory nor a reading" % argument)
    for path in sorted(set(candidates), reverse=True):
        summary = load_summary(path)
        ident = identify(summary)
        if before and ident["run_id"] >= before:
            continue
        if tier and ident["tier"] != tier:
            continue
        if want_green and not is_green(summary):
            continue
        row = {"identity": ident, "counts": run_counts(summary), "green": is_green(summary),
               "truncated": summary["truncated"], "format": summary["format"]}
        lines = [identity_line(ident), counts_line(row["counts"], row["green"], verdict_cell(summary))]
        if not row["green"]:
            lines.append("note: this is the most recent reading that matched; it is not green (the caller did"
                         " not ask for a green one)")
        tables = [{"title": "find", "columns": ["run_id", "tier", "tree", "commit", "dirty", "green"],
                   "rows": [[ident["run_id"], ident["tier"], ident["tree"], ident["commit"],
                             {True: "yes", False: "no", None: "unknown"}[ident["dirty"]], row["green"]]]}]
        return {"verb": "find", "identity": ident, "rc": 0, "lines": lines, "rows": [row],
                "tables": tables, "problems": []}
    return {"verb": "find", "identity": None, "rc": 1, "rows": [], "tables": [], "problems": [],
            "lines": ["#(nothing found)",
                      "find: no reading%s%s matched under %s"
                      % (" before %s" % before if before else "",
                         " that is green" if want_green else "", ", ".join(arguments))]}


# ============================ 渲染 ============================


def render(report, mode):
    if mode == "json":
        payload = dict(report)
        payload.pop("lines", None)
        return [json.dumps(payload, ensure_ascii=False, indent=2, default=str)]
    if mode == "md":
        return render_md(report)
    return list(report["lines"])


def render_md(report):
    """markdown 出口：第一行仍是身份那一行（在 markdown 里它渲染成一个标题）。"""
    lines = []
    if report.get("identity"):
        lines.append(identity_line(report["identity"]))
    lines.append("## %s" % report["verb"])
    for table in report.get("tables") or []:
        lines.append("")
        lines.append("| %s |" % " | ".join(str(column) for column in table["columns"]))
        lines.append("| %s |" % " | ".join("---" for _ in table["columns"]))
        for row in table["rows"]:
            lines.append("| %s |" % " | ".join(md_cell(value) for value in row))
    for item in report.get("problems") or []:
        lines.append("")
        lines.append("- %s" % item)
    return lines


def md_cell(value):
    text = "none" if value is None else str(value)
    return text.replace("|", "\\|").replace("\n", " ")
