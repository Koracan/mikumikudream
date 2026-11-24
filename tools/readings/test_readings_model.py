#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""读数的词汇、记录字段表、行首标记与归一化。"""

import os
import re
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)


HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))

RESULTS_DIRNAME = os.path.join("build", "test-results")

DEFAULT_LIMIT = 10
DEFAULT_LIMIT_PAIRED = 6
OUTPUT_LINE_BUDGET = 15
TAIL_LINES = 15
GIT_TIMEOUT = 60.0


#: 顺序就是输出顺序，别按字母排。
COUNT_WORDS = ("passed", "failed", "errored", "skipped", "unknown")
CASE_STATUS_WORDS = ("pass", "fail", "error", "skip", "unknown", "not-run")
STATUS_COUNT_WORD = {"pass": "passed", "fail": "failed", "error": "errored",
                     "skip": "skipped", "unknown": "unknown"}
RED_STATUSES = ("fail", "error")
NOT_PASSING_WORDS = ("failed", "errored", "unknown")

FORMAT_VERSION = None
FORMAT_VERSION_NOTE = ("the result file carries no format_version cell today (the writer has none yet): this"
                       " reader reports the version as None and pins the field names it understands instead")


ROW_KINDS = ("run", "stage", "module", "block", "block-death", "perf", "case")
KIND_FIELDS = {
    "run": ("tier", "jobs", "elapsed", "cases", "passed", "failed", "errored", "skipped", "unknown"),
    "stage": ("name", "ran", "rc", "elapsed", "command", "why"),
    "module": ("module", "cases", "blocks", "window_cold_starts", "cold_start_budget", "status",
               "passed", "failed", "errored", "skipped", "unknown", "elapsed"),
    "block": ("module", "block", "pid", "rc", "elapsed", "cases", "status",
              "dead", "died_on", "output", "transcript", "scene_problems", "log_tail"),
    "block-death": ("module", "block", "rc", "died_on", "output", "transcript"),
    "perf": ("module", "block", "elapsed", "target", "rc", "cases", "work", "blocks", "floor"),
    "case": ("case", "status", "reason", "elapsed", "module"),
}
PLURAL = {"run": "runs", "stage": "stages", "module": "modules", "block": "blocks",
          "block-death": "block_deaths", "perf": "perfs", "case": "cases"}

HEADER_CELLS_TODAY = ("tier", "tier-requested", "jobs", "pattern", "exe", "exe-mtime", "stale", "utc",
                      "perf-target", "stall-timeout", "prestage", "prestage-command", "collected",
                      "not-run", "compare", "verdict",
                      "run_id", "checkout", "branch", "head", "dirty", "exe_sha256", "exe_mtime",
                      "cpu_count", "stale_binary")
HEADER_CELLS_RETIRED = ("load",)
HEADER_CELLS_ASKED = ("run_id", "tier", "utc", "exe", "checkout", "branch", "head", "dirty",
                      "exe_sha256", "exe_mtime", "cpu_count", "stale_binary", "compare", "verdict")
HEADER_FALLBACK = {
    "run_id": "derived from the result file name (this file records no run_id cell)",
    "tier": "read from the run record (or the file name)",
    "utc": "not available: the file name usually carries the UTC stamp the writer used",
    "exe": "not available: the tree and the build directory cannot be named",
    "checkout": "the tree is derived from the header's exe cell instead",
    "branch": "asked of that tree's own git (read-only): the file records no branch cell",
    "head": "asked of that tree's own git (read-only): the file records no head cell",
    "dirty": "asked of that tree's own git (read-only): the file records no dirty cell",
    "exe_sha256": "not available: the file records no digest for the exe it measured",
    "exe_mtime": "not available: the human cell exe-mtime is the only record of that instant",
    "cpu_count": "not available: this file does not say which machine it was measured on",
    "stale_binary": "not available: the header's stale cell is prose, and prose is not read as a flag",
    "compare": "nothing is ignored: compare reports every difference it can see",
    "verdict": "the counts decide (the file records no verdict cell, so nothing else can)",
}

RUN_VERDICT_GREEN = "green"
RUN_VERDICT_PRODUCT_RED = "product-red"
RUN_VERDICT_NO_VERDICT = "no-verdict"
RUN_VERDICT_NOTHING_RAN = "nothing-ran"
RUN_VERDICT_NOT_RECORDED = "(not recorded)"
RUN_VERDICT_MEANING = {
    RUN_VERDICT_GREEN: "the run judged and nothing is red",
    RUN_VERDICT_PRODUCT_RED: "the product was judged red (there is a failure or an error)",
    RUN_VERDICT_NO_VERDICT: "the run decided nothing (nothing is red and something is undetermined)",
    RUN_VERDICT_NOTHING_RAN: "nothing ran at all",
}


def verdict_cell(readings):
    raw = readings["header"].get("verdict")
    return raw, (raw if raw in RUN_VERDICT_MEANING else None)

MARK_KIND = {"RUN": "run", "STAGE": "stage", "MODULE": "module", "BLOCK": "block",
             "BLOCK-DEATH": "block-death", "PERF": "perf", "CASE": "case"}
KIND_MARK = dict((kind, mark) for mark, kind in MARK_KIND.items())
KIND_MARK["header"] = "HEADER"

TXT_HEADER_START = "[HEADER]"
TXT_ROWS_START = "[RESULT-BEGIN]"
TXT_END = "[RESULT-END]"
TRANSCRIPT_HEAD = re.compile(r"^----- (?P<module>.+?) / (?P<block>.+?) -----$")
MARK_RE = re.compile(r"^\[(?P<mark>[A-Z][A-Z0-9-]*)\]")
ROW_LIKE_RE = re.compile(r"^\[[A-Z][A-Z0-9-]*\] (?:[A-Za-z][A-Za-z0-9_-]*=|run\b)")

TXT_ROW_RE = {
    "run": re.compile(r"^\[RUN\] tier=(?P<tier>\S+) jobs=(?P<jobs>\S+) elapsed=(?P<elapsed>\S+) "
                      r"cases=(?P<cases>\d+) pass=(?P<passed>\d+) fail=(?P<failed>\d+) "
                      r"error=(?P<errored>\d+) skip=(?P<skipped>\d+) unknown=(?P<unknown>\d+)$"),
    "stage": re.compile(r"^\[STAGE\] name=(?P<name>\S+) ran=(?P<ran>[01]) rc=(?P<rc>\S+) "
                        r"elapsed=(?P<elapsed>\S+) command=(?P<command>.*?) why=(?P<why>.*)$"),
    "module": re.compile(r"^\[MODULE\] module=(?P<module>\S+) cases=(?P<cases>\d+) blocks=(?P<blocks>\d+) "
                         r"window_cold_starts=(?P<window_cold_starts>\d+) "
                         r"window_cold_start_budget=(?P<cold_start_budget>\S+)$"),
    "block": re.compile(r"^\[BLOCK\] module=(?P<module>\S+) block=(?P<block>\S+) pid=(?P<pid>\S+) "
                        r"rc=(?P<rc>\S+) elapsed=(?P<elapsed>\S+) cases=(?P<cases>\d+)$"),
    "block-death": re.compile(r"^\[BLOCK-DEATH\] module=(?P<module>\S+) block=(?P<block>\S+) "
                              r"rc=(?P<rc>\S+) died_on=(?P<died_on>\S+) output=(?P<output>.*) "
                              r"transcript=(?P<transcript>.*)$"),
    "perf": re.compile(r"^\[PERF\] module=(?P<module>\S+) block=(?P<block>\S+) elapsed=(?P<elapsed>\S+) "
                       r"target=(?P<target>\S+) rc=(?P<rc>\S+) cases=(?P<cases>\d+) "
                       r"\(a hint, not a verdict(?:; target overridden by \$\S+)?\)$"),
    "case": re.compile(r"^\[CASE\] module=(?P<module>\S+) case=(?P<case>\S+) status=(?P<status>\S+) "
                       r"elapsed=(?P<elapsed>\S*)(?: reason=(?P<reason>.*))?$"),
}

PERF_RUN_RE = re.compile(r"^\[PERF\] run work=(?P<work>\S+) blocks=(?P<blocks>\d+) floor=(?P<floor>\S+) "
                         r"\(a hint, not a verdict\)$")

TXT_ROW_SHAPES = {"perf": (TXT_ROW_RE["perf"], PERF_RUN_RE)}

RAN_LINE_RE = re.compile(r"^Ran \d+ tests? in \d+(?:\.\d+)?s$")
SKIP_CENSUS_MARK = "[SKIP-CENSUS]"
BLOCK_SCENE_MARK = "[BLOCK-SCENE]"

_INT_KEYS = ("cases", "passed", "failed", "errored", "skipped", "unknown",
             "blocks", "window_cold_starts", "pid", "rc", "jobs")
_SECONDS_KEYS = ("elapsed", "target", "work", "floor")
_BOOL_KEYS = ("ran", "dead")
_STRING_KEYS = ("tier", "module", "block", "case", "status", "name", "command", "why", "reason")
READER_OWN_FIELDS = ("elapsed_text",)
_NONE_TEXT = ("", "-", "None", "none", "unknown")


def ONE_LINE(value):
    return " ".join(str(value if value is not None else "").split())


class ReadingsError(Exception):
    """用法层面的错；CLI 把它翻成退出码 2。"""


def _clip(text, limit=400):
    text = ONE_LINE(text)
    return text if len(text) <= limit else text[:limit] + "...(clipped)"


def _as_int(value):
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if value is None:
        return None
    text = str(value).strip()
    if text in _NONE_TEXT:
        return None
    try:
        return int(text)
    except ValueError:
        return value


def _as_seconds(value):
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if text in _NONE_TEXT:
        return None
    if text.endswith("s"):
        text = text[:-1]
    try:
        return float(text)
    except ValueError:
        return None


def _normalize(kind, fields):
    out = {}
    for key, value in fields.items():
        out[key] = value
    for key in _INT_KEYS:
        if key in out and out[key] is not None:
            out[key] = _as_int(out[key])
    for key in _SECONDS_KEYS:
        if key in out and out[key] is not None:
            out[key] = _as_seconds(out[key])
    for key in _BOOL_KEYS:
        if key in out:
            out[key] = bool(_as_int(out[key]))
    if kind == "module" and out.get("cold_start_budget") is not None:
        out["cold_start_budget"] = _as_int(out["cold_start_budget"])
    for key in _STRING_KEYS:
        if out.get(key) is not None:
            out[key] = str(out[key])
    return out


def _blank_readings(path, fmt):
    return {
        "path": os.path.abspath(path),
        "format": fmt,
        "format_version": FORMAT_VERSION,
        "format_version_note": FORMAT_VERSION_NOTE,
        "header": {},
        "header_absent": [],
        "header_retired": [],
        "header_unexpected": [],
        "runs": [], "stages": [], "modules": [], "blocks": [], "block_deaths": [], "perfs": [],
        "cases": [],
        "scene_problems": [],
        "unknown_kinds": [],
        "unknown_fields": [],
        "unparsed": [],
        "transcript_prologue": [],
        "transcripts": [],
        "transcript_note": "",
        "end_marker": None,
        "truncated": False,
        "ends_with_newline": True,
        "problems": [],
    }


def _keep_unknown_field(readings, kind, field, position):
    for item in readings["unknown_fields"]:
        if item["kind"] == kind and item["field"] == field:
            return
    readings["unknown_fields"].append({"kind": kind, "field": field, "position": position})


def _file_record(readings, kind, fields, position, raw=None):
    known = kind if kind in KIND_FIELDS else None
    if known is None:
        readings["unknown_kinds"].append({"kind": kind, "position": position,
                                          "fields": fields, "raw": raw})
        return
    fields = _normalize(known, fields)
    for name in fields:
        if name not in KIND_FIELDS[known] and name not in READER_OWN_FIELDS:
            _keep_unknown_field(readings, known, name, position)
    readings[PLURAL[known]].append(fields)


def _finish_readings(readings):
    header = readings["header"]
    readings["header_absent"] = [name for name in HEADER_CELLS_ASKED if name not in header]
    readings["header_retired"] = [name for name in HEADER_CELLS_RETIRED if name in header]
    known = set(HEADER_CELLS_TODAY) | set(HEADER_CELLS_RETIRED)
    readings["header_unexpected"] = [name for name in header if name not in known]
    if not header:
        readings["problems"].append("the header carries no cell at all (there is nothing to read for the"
                                    " identity)")
    if not readings["runs"]:
        readings["problems"].append("there is no run record in this file: it carries no counts at all")
    for item in readings["unknown_kinds"]:
        readings["problems"].append("unknown kind %r at line %s is kept verbatim (this reader does not know"
                                    " it, so it does not drop it either)" % (item["kind"], item["position"]))
    for item in readings["unknown_fields"]:
        readings["problems"].append("a record of kind %s carries a field this reader does not know: %s (kept)"
                                    % (item["kind"], item["field"]))
    readings["scene_problems"] = _scene_problems(readings)
    return readings


def _scene_problems(readings):
    problems = []
    for block in readings["blocks"]:
        for problem in block.get("scene_problems") or []:
            problems.append({"module": block.get("module"), "block": block.get("block"),
                             "problem": ONE_LINE(problem)})
    for chunk in readings["transcripts"]:
        for line in chunk["lines"]:
            stripped = line.strip()
            if stripped.startswith(BLOCK_SCENE_MARK + " "):
                problems.append({"module": chunk["module"], "block": chunk["block"],
                                 "problem": stripped[len(BLOCK_SCENE_MARK) + 1:].strip()})
    return problems


def limit_of(args, default=DEFAULT_LIMIT):
    if getattr(args, "all", False):
        return None
    given = getattr(args, "limit", None)
    return max(1, int(given)) if given is not None else max(1, int(default))


def bounded(items, limit):
    return list(items) if limit is None else list(items)[:limit]


def tail_lines_of(args):
    value = getattr(args, "tail", None)
    if value is None:
        return None
    return TAIL_LINES if value is True else max(1, int(value))


def seconds_text(value):
    return "unknown" if value is None else "%.3fs" % value


def header_flag(readings, name):
    """读成 True / False / None；读不出来是 None，不是 False。"""
    raw = readings["header"].get(name)
    if raw is None:
        return None
    text = str(raw).strip().lower()
    if text in ("yes", "true", "1", "on"):
        return True
    if text in ("no", "false", "0", "off"):
        return False
    return None


def header_int(readings, name):
    value = _as_int(readings["header"].get(name))
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def block_log_tail(row):
    value = row.get("log_tail")
    if value is None:
        return ""
    text = str(value).strip()
    return "" if text in _NONE_TEXT else text
