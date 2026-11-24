#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一趟测试读数的只读读者：把两种孪生结果文件渲染成有界的输出。

用法（薄壳是 mise run readings）：

    <python> tools/readings/test_readings.py verdict  build/test-results/<UTC>-<tier>-j<N>.jsonl
    <python> tools/readings/test_readings.py failures build/test-results/<UTC>-<tier>-j<N>.txt --tail
    <python> tools/readings/test_readings.py modules  <一份读数> --sort over
    <python> tools/readings/test_readings.py not-run  <一份读数>
    <python> tools/readings/test_readings.py compare  <读数A> <读数B>
    <python> tools/readings/test_readings.py timing   build/test-results --limit 5
    <python> tools/readings/test_readings.py latest   <一棵树或一个结果目录> ...
    <python> tools/readings/test_readings.py find     build/test-results --before <run_id> --green
"""

import argparse
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.readings.test_readings_model import (
    BLOCK_SCENE_MARK,
    CASE_STATUS_WORDS,
    COUNT_WORDS,
    DEFAULT_LIMIT,
    DEFAULT_LIMIT_PAIRED,
    FORMAT_VERSION,
    FORMAT_VERSION_NOTE,
    GIT_TIMEOUT,
    HEADER_CELLS_ASKED,
    HEADER_CELLS_RETIRED,
    HEADER_CELLS_TODAY,
    HEADER_FALLBACK,
    HERE,
    KIND_FIELDS,
    KIND_MARK,
    MARK_KIND,
    MARK_RE,
    NOT_PASSING_WORDS,
    ONE_LINE,
    OUTPUT_LINE_BUDGET,
    PLURAL,
    RAN_LINE_RE,
    READER_OWN_FIELDS,
    RED_STATUSES,
    RESULTS_DIRNAME,
    ROOT,
    ROW_KINDS,
    ROW_LIKE_RE,
    RUN_VERDICT_GREEN,
    RUN_VERDICT_MEANING,
    RUN_VERDICT_NOTHING_RAN,
    RUN_VERDICT_NOT_RECORDED,
    RUN_VERDICT_NO_VERDICT,
    RUN_VERDICT_PRODUCT_RED,
    ReadingsError,
    SKIP_CENSUS_MARK,
    STATUS_COUNT_WORD,
    TAIL_LINES,
    TRANSCRIPT_HEAD,
    TXT_END,
    TXT_HEADER_START,
    TXT_ROWS_START,
    PERF_RUN_RE,
    TXT_ROW_RE,
    TXT_ROW_SHAPES,
    block_log_tail,
    bounded,
    header_flag,
    header_int,
    limit_of,
    seconds_text,
    tail_lines_of,
    verdict_cell,
)

from tools.readings.test_readings_load import (
    HEADER_PROBE_BYTES,
    detect_format,
    load_run,
    load_summary,
    reading_id,
    twin_path,
)

from tools.readings.test_readings_identity import (
    IDENTITY_FILE_CELLS,
    git_identity,
    identify,
    identity_line,
    tree_of_exe,
)

from tools.readings.test_readings_account import (
    COUNT_WORD_STATUS,
    account_mismatches,
    count_cases,
    counts_line,
    is_green,
    module_count_mismatches,
    not_passing,
    run_counts,
    verdict,
    verdict_cell_note,
)

from tools.readings.test_readings_compare import (
    COMPARE_EQUIVALENT_WORDS,
    COMPARE_IGNORE_KEYS,
    COMPARE_KEYS,
    COMPARE_SHAPE_JSON,
    COMPARE_SHAPE_PROSE,
    KEY_FIELDS_OF,
    KIND_HAS_ELAPSED,
    UNNAMED_VOLATILE_KINDS,
    VERDICT_NOTE_LINES,
    cell_text,
    compare,
    compare_contract,
    compare_signature,
    contract_class,
    diff_readings,
    finding_line,
    kinds_present,
    make_compare,
    record_key,
    structured_compare_declaration,
    transcript_shapes,
    verdict_lines,
)

from tools.readings.test_readings_verbs import (
    case_rows_in_order,
    dash,
    dead_block_shape,
    died_on_of,
    discover_readings,
    expand_paths,
    make_failures,
    make_find,
    make_latest,
    make_modules,
    make_not_run,
    make_timing,
    make_verdict,
    md_cell,
    module_line,
    module_rows_of,
    percentile,
    rcs_text,
    render,
    render_md,
    results_dir_of,
    scene_problems_of,
    sort_modules,
    summary_row,
    transcript_tail,
)

from tools.readings.test_readings_load import (
    detect_format,
    load_run,
    load_summary,
    twin_path,
)

from tools.readings.test_readings_identity import (
    git_identity,
    identify,
    identity_line,
    tree_of_exe,
)

from tools.readings.test_readings_account import (
    COUNT_WORD_STATUS,
    account_mismatches,
    count_cases,
    counts_line,
    is_green,
    not_passing,
    run_counts,
    verdict,
)

from tools.readings.test_readings_compare import (
    KEY_FIELDS_OF,
    KIND_HAS_ELAPSED,
    cell_text,
    compare,
    compare_contract,
    contract_class,
    diff_readings,
    finding_line,
    kinds_present,
    make_compare,
    record_key,
    transcript_shapes,
    verdict_lines,
)

from tools.readings.test_readings_verbs import (
    case_rows_in_order,
    dash,
    dead_block_shape,
    discover_readings,
    expand_paths,
    make_failures,
    make_find,
    make_latest,
    make_modules,
    make_not_run,
    make_timing,
    make_verdict,
    md_cell,
    module_line,
    module_rows_of,
    percentile,
    rcs_text,
    render,
    render_md,
    results_dir_of,
    sort_modules,
    summary_row,
    transcript_tail,
)


VERB_HELP = {
    "verdict": "the identity line and the counts of one reading (two lines)",
    "failures": "the red cases (status=fail / status=error), one line each plus its reason line",
    "modules": "one line per module: the five counts, blocks, rc, elapsed, cold starts, budget",
    "not-run": "what this tier did not run, and why",
    "compare": "the structured difference between two readings",
    "timing": "per-case elapsed aggregated across readings, plus the perf rows",
    "latest": "the newest readings under a tree or a results directory",
    "find": "the most recent reading before X (--green: the most recent green one)",
}


def build_parser():
    parser = argparse.ArgumentParser(
        prog="test_readings.py",
        description="a read-only reader for this repository's test readings (the machine-readable twin"
                    " and the human one)",
        epilog="exit codes: 0 = the reading is green (or the verb found what it was asked for), 1 = at least"
               " one non-passing case (or the verb had nothing to report), 2 = usage error. The reader never"
               " writes, never runs a test and never recomputes pass/fail.")
    add_common(parser)
    subparsers = parser.add_subparsers(dest="verb", metavar="VERB")
    for name in ("verdict", "failures", "modules", "not-run"):
        sub = subparsers.add_parser(name, help=VERB_HELP[name])
        sub.add_argument("paths", nargs="+", metavar="PATH", help="a reading (.jsonl or .txt)")
        add_common(sub, suppress=True)
    compare = subparsers.add_parser("compare", help=VERB_HELP["compare"])
    compare.add_argument("paths", nargs=2, metavar="PATH", help="reading A and reading B")
    add_common(compare, suppress=True)
    timing = subparsers.add_parser("timing", help=VERB_HELP["timing"])
    timing.add_argument("paths", nargs="+", metavar="PATH", help="readings, or a results directory")
    add_common(timing, suppress=True)
    latest = subparsers.add_parser("latest", help=VERB_HELP["latest"])
    latest.add_argument("paths", nargs="+", metavar="PATH", help="a tree, or a results directory")
    add_common(latest, suppress=True)
    find = subparsers.add_parser("find", help=VERB_HELP["find"])
    find.add_argument("paths", nargs="*", metavar="PATH",
                      help="a tree or a results directory (default: this checkout's result directory)")
    add_common(find, suppress=True)
    return parser


def add_common(parser, suppress=False):
    """公共开关在动词前后都认；默认值只在最外层设一次。"""
    common = [
        ("--json", {"action": "store_true", "default": False,
                    "help": "dump the structured report as JSON (expands beyond the bounded default)"}),
        ("--md", {"action": "store_true", "default": False,
                  "help": "render markdown tables instead of the text lines"}),
        ("--limit", {"type": int, "default": None,
                     "help": "how many items a verb prints (default: %d, or %d for a verb whose items take"
                             " two lines)" % (DEFAULT_LIMIT, DEFAULT_LIMIT_PAIRED)}),
        ("--all", {"action": "store_true", "default": False,
                   "help": "print every item, not just --limit"}),
        ("--tail", {"nargs": "?", "const": TAIL_LINES, "default": None, "type": int,
                    "help": "expand the transcript next to a failure (the human twin only; default %d lines)"
                            % TAIL_LINES}),
        ("--tier", {"default": None, "help": "only readings of this tier (latest / find)"}),
        ("--before", {"default": None, "help": "find: the most recent reading before this run_id"}),
        ("--green", {"action": "store_true", "default": False, "help": "find: only a green reading"}),
        ("--sort", {"default": None,
                    "help": "modules: name | cases | fail | elapsed | over; timing: p90 | max | name"}),
    ]
    for flag, options in common:
        parser.add_argument(flag, **(dict(options, help=argparse.SUPPRESS) if suppress else options))


VERBS = {
    "verdict": make_verdict,
    "failures": make_failures,
    "modules": make_modules,
    "not-run": make_not_run,
    "compare": make_compare,
    "timing": make_timing,
    "latest": make_latest,
    "find": make_find,
}


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(list(sys.argv[1:] if argv is None else argv))
    if args.verb is None:
        parser.print_help(sys.stderr)
        return 2
    if args.json and args.md:
        sys.stderr.write("[USAGE] --json and --md are two exits: pick one\n")
        return 2
    mode = "json" if args.json else ("md" if args.md else "text")
    try:
        report = VERBS[args.verb](args.paths, args)
    except ReadingsError as exc:
        sys.stderr.write("[USAGE] %s\n" % exc)
        return 2
    except OSError as exc:
        sys.stderr.write("[USAGE] %s\n" % exc)
        return 2
    for line in render(report, mode):
        print(line)
    return int(report["rc"])


if __name__ == "__main__":
    sys.exit(main())
