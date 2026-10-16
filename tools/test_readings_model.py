#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""这条读数是什么：词汇（与 runner 一致、顺序固定）、记录字段表、人读那份的行标记，以及记录的归一化。

它是一处事实的**唯一**落点：那种「五个计数叫什么、一条记录有哪些字段、哪个标记是哪一种记录」
的说法只在这里。别的几份 import 它，不各写一份。读者自己的几个旋钮（默认输出几条、tail 几行、
git 查询等多久）也摆在这一份里。

**容忍未知**这条边界就落在这里：未知字段留在记录自己的字典里（只有**报出来**这件事在外层），
头部是自由键值袋（缺的说缺、退场的说明）。
"""

import os
import re
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)


HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

#: 结果目录（读者自己的默认值；它不是写入端的契约，两份各自会漂，所以这里只当默认值用）。
RESULTS_DIRNAME = os.path.join("build", "test-results")

#: 一条输出默认最多几项（需求书 §三.1：默认输出有界）；--all / --limit N 才展开。
DEFAULT_LIMIT = 10
#: 一项要**两行**的动词（failures：一条判决 + 一行理由）默认更少，好让整段仍落在十几行以内。
DEFAULT_LIMIT_PAIRED = 6
#: 一段输出默认的行上界（需求书 §三.1 的「十几行以内」，票面给的就是这个数）。
OUTPUT_LINE_BUDGET = 15
#: --tail 默认展开的现场行数（只对有人读那份成立：机读孪生里没有转录）。
TAIL_LINES = 15
#: 一次只读的 git 查询最多等多久（工具自己的保险；判据里一律不传超时参数）。
GIT_TIMEOUT = 60.0

# ============================ 词汇（与 runner 一致，顺序固定） ============================

#: 那条 run 记录的五个计数，**顺序就是输出的顺序**（不要按字母排；grep 与 diff 都靠这一份顺序）。
COUNT_WORDS = ("passed", "failed", "errored", "skipped", "unknown")
#: 一条 case 记录的判决取值（runner 自己的那一份：pass/fail/error/skip/unknown/not-run）。
CASE_STATUS_WORDS = ("pass", "fail", "error", "skip", "unknown", "not-run")
#: 逐条判决 -> 计数词。
STATUS_COUNT_WORD = {"pass": "passed", "fail": "failed", "error": "errored",
                     "skip": "skipped", "unknown": "unknown"}
#: 红的那两条（unknown 是未判定：它不算红，但它也**不是**通过 ⇒ 单独一类）。
RED_STATUSES = ("fail", "error")
#: 让一趟读数不绿的那三个计数（runner 的判词：rc 只由 fail / error / unknown 决定）。
NOT_PASSING_WORDS = ("failed", "errored", "unknown")

#: 今天这份格式**没有**版本格。
FORMAT_VERSION = None
FORMAT_VERSION_NOTE = ("the result file carries no format_version cell today (the writer has none yet): this"
                       " reader reports the version as None and pins the field names it understands instead")

# ============================ 记录的字段名（按 kind 读，不按行序、不假定字段集合） ============================

#: 记录种类。header 是自由键值袋（没有字段表），其余六种各有一张字段表。
ROW_KINDS = ("run", "stage", "module", "block", "perf", "case")
KIND_FIELDS = {
    "run": ("tier", "jobs", "elapsed", "cases", "passed", "failed", "errored", "skipped", "unknown"),
    "stage": ("name", "ran", "rc", "elapsed", "command", "why"),
    "module": ("module", "cases", "blocks", "window_cold_starts", "cold_start_budget", "status"),
    "block": ("module", "block", "pid", "rc", "elapsed", "cases", "status"),
    "perf": ("module", "block", "elapsed", "target", "rc", "cases"),
    "case": ("case", "status", "reason", "elapsed", "module"),
}
PLURAL = {"run": "runs", "stage": "stages", "module": "modules",
          "block": "blocks", "perf": "perfs", "case": "cases"}

# ---- 头部：今天写入端发的那几格 / 已经退场的那格 / 提案里还没落的那几格 ----
HEADER_CELLS_TODAY = ("tier", "tier-requested", "jobs", "pattern", "exe", "exe-mtime", "stale", "utc",
                      "perf-target", "stall-timeout", "prestage", "prestage-command", "collected",
                      "not-run", "compare")
#: 写入端几小时前删掉的那一格（老读数里还在）。**不假定它**，但它出现时要认出来并留着。
HEADER_CELLS_RETIRED = ("load",)
#: 写入端票 02 的提案（今天没有 ⇒ 如实说缺）。解析器**不**依赖它们。
HEADER_CELLS_PROPOSED = ("run_id", "checkout", "branch", "head", "dirty", "exe_sha256", "exe_mtime", "cpu_count")
#: 解析器**想问**的那几格（问不到就按缺说）。这是「读者想问什么」，不是「格式保证什么」。
HEADER_CELLS_ASKED = ("run_id", "tier", "utc", "exe", "checkout", "branch", "head", "dirty", "compare")
#: 问不到时读者**怎么退**（每一格一句，让「缺」这件事有下文）。
HEADER_FALLBACK = {
    "run_id": "derived from the result file name (the writer records no run_id today)",
    "tier": "read from the run record (or the file name)",
    "utc": "not available: the file name usually carries the UTC stamp the writer used",
    "exe": "not available: the tree and the build directory cannot be named",
    "checkout": "the tree is derived from the header's exe cell instead",
    "branch": "asked of that tree's own git (read-only)",
    "head": "asked of that tree's own git (read-only)",
    "dirty": "asked of that tree's own git (read-only)",
    "compare": "nothing is ignored: compare reports every difference it can see",
}

# ---- 人读那份里的行首标记 -> 记录种类 ----
MARK_KIND = {"RUN": "run", "STAGE": "stage", "MODULE": "module",
             "BLOCK": "block", "PERF": "perf", "CASE": "case"}
KIND_MARK = dict((kind, mark) for mark, kind in MARK_KIND.items())
KIND_MARK["header"] = "HEADER"

TXT_HEADER_START = "[HEADER]"
TXT_ROWS_START = "[RESULT-BEGIN]"
TXT_END = "[RESULT-END]"
TRANSCRIPT_HEAD = re.compile(r"^----- (?P<module>.+?) / (?P<block>.+?) -----$")
MARK_RE = re.compile(r"^\[(?P<mark>[A-Z][A-Z0-9-]*)\]")
#: 「像一行记录」：标记后面紧跟 key=。转录里也有 [STAGE] … 那种散文行（短路那趟的前置阶段就是用
#: [STAGE] 打的），所以只认 key= 紧跟其后的那一种。
ROW_LIKE_RE = re.compile(r"^\[[A-Z][A-Z0-9-]*\] [A-Za-z][A-Za-z0-9_-]*=")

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
    "perf": re.compile(r"^\[PERF\] module=(?P<module>\S+) block=(?P<block>\S+) elapsed=(?P<elapsed>\S+) "
                       r"target=(?P<target>\S+) rc=(?P<rc>\S+) cases=(?P<cases>\d+) "
                       r"\(a hint, not a verdict\)$"),
    "case": re.compile(r"^\[CASE\] module=(?P<module>\S+) case=(?P<case>\S+) status=(?P<status>\S+) "
                       r"elapsed=(?P<elapsed>\S*)(?: reason=(?P<reason>.*))?$"),
}

#: 转录里那句「Ran N tests in …s」——header.compare 的契约把它排除在逐行等价之外。
RAN_LINE_RE = re.compile(r"^Ran \d+ tests? in \d+(?:\.\d+)?s$")
#: 转录里 [SKIP-CENSUS] 开头的行同理（契约点名的另一种）。
SKIP_CENSUS_MARK = "[SKIP-CENSUS]"

_INT_KEYS = ("cases", "passed", "failed", "errored", "skipped", "unknown",
             "blocks", "window_cold_starts", "pid", "rc", "jobs")
_SECONDS_KEYS = ("elapsed", "target")
_BOOL_KEYS = ("ran",)
_STRING_KEYS = ("tier", "module", "block", "case", "status", "name", "command", "why", "reason")
#: 读者自己往记录上挂的**记账**格（人读那份的原始耗时文本）：它不是写入端的字段，别报成未知字段。
READER_OWN_FIELDS = ("elapsed_text",)
_NONE_TEXT = ("", "-", "None", "none", "unknown")


def ONE_LINE(value):
    """一行化（写入端 flat_reason 的同口径）：理由那一行要能 grep、能 diff。"""
    return " ".join(str(value if value is not None else "").split())


class ReadingsError(Exception):
    """用法层面的错（路径读不到、给的是目录…）—— CLI 把它翻成退出码 2。"""


# ============================ 小工具 ============================


def _clip(text, limit=400):
    text = ONE_LINE(text)
    return text if len(text) <= limit else text[:limit] + "...(clipped)"


def _as_int(value):
    """-> int / None / 原样（认不出来的写法原样留着，别把它抹掉）。"""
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
    """-> float / None。0.0s / 6.6s / unknown / 空 都要能吃。"""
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
    """把一条记录里认得的那几格归一化（类型）：认得的按类型转，未知字段原样留着。"""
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
        "runs": [], "stages": [], "modules": [], "blocks": [], "perfs": [], "cases": [],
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
    """一条记录进账：已知 kind 归一化后进它自己那一列，未知 kind **原样保留**并报出来。"""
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
    #   已经退场的那一格（load）：认出来、留着、并且说「这是老的」——不假装它是今天的字段，
    #   也不假装它是个陌生字段。
    readings["header_retired"] = [name for name in HEADER_CELLS_RETIRED if name in header]
    known = set(HEADER_CELLS_TODAY) | set(HEADER_CELLS_RETIRED) | set(HEADER_CELLS_PROPOSED)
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
    return readings


def limit_of(args, default=DEFAULT_LIMIT):
    """这个动词这次印几项：--all 不设限，--limit N 说了算，否则按动词自己的默认（见 DEFAULT_LIMIT*）。

    --limit 的默认是 None（= 没写），所以「一项两行」的动词可以有自己的默认数，而这一段输出仍然
    落在 OUTPUT_LINE_BUDGET 以内。
    """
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
