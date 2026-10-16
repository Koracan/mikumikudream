#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""测试读数的解析器（**读者**这一半）：把一趟结果文件的两种孪生读成几段可 grep、自带身份、有界的输出。

用法（薄壳是 mise run readings）：

    <python> tools/test_readings.py verdict  build/test-results/<UTC>-<tier>-j<N>.jsonl
    <python> tools/test_readings.py failures build/test-results/<UTC>-<tier>-j<N>.txt --tail
    <python> tools/test_readings.py modules  <一份读数> --sort over
    <python> tools/test_readings.py not-run  <一份读数>
    <python> tools/test_readings.py compare  <读数A> <读数B>
    <python> tools/test_readings.py timing   build/test-results --limit 5
    <python> tools/test_readings.py latest   <一棵树或一个结果目录> ...
    <python> tools/test_readings.py find     build/test-results --before <run_id> --green

## 它是什么、不是什么

**是**：build/test-results/<UTC>-<tier>-j<N>.{jsonl,txt} 这两种孪生的读者。八个动词把一份**已经
存在**的读数说清楚 —— 「这份读数属于哪棵树 / 哪个 commit / 哪个 exe」「和上一趟比到底变了什么」
「红的那条是什么形状」。

**不是**（本仓的边界，见需求书 §五）：

  * **不改**任何文件（stdout 是它唯一的输出），也不触发任何跑测试；
  * **不重算** pass/fail：五个计数**只**从文件里那条 run 记录读，逐条判决**只**从 case 记录的
    status 字段读，逐条理由**只**从 reason 字段读。解析器不解释用例的输出，也不做任何二次判定；
  * **永不裁定 flaky**：只给形状事实（rc / cases / 转录在不在），裁定留给人。

## 身份那几格（这一层最值钱）

树与 exe 从 header.exe 与结果文件路径读；commit / branch / 「脏不脏」**只读地问那棵树自己的 git**
（git -C <tree> rev-parse --short HEAD、git rev-parse --abbrev-ref HEAD、git status --porcelain，
一律带 --no-optional-locks ⇒ 连 index 都不刷新）。问不到就**如实说问不到** —— 不猜，也不拿当下这台
机器的 HEAD 顶替那份读数那棵树自己的 HEAD。

## 容忍未知（两条都要）

  * 未知 kind（机读那份的 kind 值 / 人读那份的行首 [MARK]）与已知 kind 上的未知字段**报出来并
    保留**：整条记录原样进 unknown_kinds，未知字段留在记录自己的字典里，谁都别想静默丢掉它。
  * 头部是一个**自由键值袋**，解析器**不假定**它有哪些键：缺的按「缺」说（header_absent），多出来的
    （例如写入端几小时前删掉的那一格 load）按「多」说（header_unexpected）。
  * 格式**今天还没有**版本格：format_version 如实报 None（不编一个数），解析器改成钉住自己认得的
    那批**字段名**。

## 这一份住哪

tools/test_readings.py（本文件：库 + CLI）只被 mise.toml 的 [tasks.readings] 与
tests/test_readings_report.py 点名。它**不进** runner 的写入路径：解析器是读者，跑档位不依赖它。
"""

import argparse
import io
import json
import math
import os
import re
import statistics
import subprocess
import sys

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


def _read_text(path):
    try:
        with io.open(path, "r", encoding="utf-8", errors="replace", newline="") as handle:
            return handle.read()
    except OSError as exc:
        raise ReadingsError("cannot read %s: %s" % (path, exc))


def detect_format(path, text):
    """这份读数是机读孪生还是人读那份 —— 按内容认，其次才按后缀（贴过来的证据后缀常是错的）。"""
    first = ""
    for line in text.splitlines():
        if line.strip():
            first = line.strip()
            break
    if first.startswith("{"):
        try:
            json.loads(first)
        except ValueError:
            pass
        else:
            return "jsonl"
    if TXT_HEADER_START in text or TXT_ROWS_START in text:
        return "txt"
    if os.path.splitext(path)[1].lower() == ".jsonl":
        return "jsonl"
    return "txt"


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


# ============================ 读：机读孪生 ============================


def _load_jsonl(readings, text):
    lines = text.splitlines()
    numbered = [(index, line) for index, line in enumerate(lines, 1) if line.strip()]
    last = numbered[-1][0] if numbered else 0
    for index, line in numbered:
        try:
            parsed = json.loads(line)
        except ValueError as exc:
            readings["unparsed"].append({"line": index, "raw": _clip(line)})
            readings["problems"].append("line %d of the machine-readable twin is not JSON (%s): the line is"
                                        " kept verbatim" % (index, _clip(exc, 80)))
            if index == last:
                readings["truncated"] = True
            continue
        if not isinstance(parsed, dict) or "kind" not in parsed:
            fields = parsed if isinstance(parsed, dict) else {"record": parsed}
            readings["unknown_kinds"].append({"kind": None, "position": index, "fields": fields,
                                              "raw": _clip(line)})
            continue
        kind = parsed["kind"]
        rest = dict((key, value) for key, value in parsed.items() if key != "kind")
        if kind == "header":
            bag = rest.pop("fields", None)
            if isinstance(bag, dict):
                readings["header"].update(bag)
            for name in rest:
                _keep_unknown_field(readings, "header", name, index)
            continue
        _file_record(readings, kind, rest, index, raw=line)


# ============================ 读：人读那份 ============================


def _load_txt(readings, text):
    lines = text.splitlines()
    total = len(lines)
    index = 0
    seen_header = False
    rows_started = False
    while index < total:
        line = lines[index]
        index += 1
        stripped = line.strip()
        if stripped == TXT_HEADER_START and not seen_header:
            seen_header = True
            continue
        if stripped == TXT_ROWS_START:
            rows_started = True
            break
        if not seen_header:
            if stripped:
                readings["problems"].append("line %d sits above %s and is kept verbatim: %s"
                                            % (index, TXT_HEADER_START, _clip(stripped, 120)))
            continue
        if not stripped:
            continue
        key, sep, value = line.partition(" = ")
        if not sep:
            readings["unparsed"].append({"line": index, "raw": _clip(line)})
            readings["problems"].append("line %d in the header section is not key = value (kept verbatim): %s"
                                        % (index, _clip(line, 120)))
            continue
        readings["header"][key.strip()] = value
    if not rows_started:
        readings["truncated"] = True
        readings["problems"].append("the text twin never reaches %s" % TXT_ROWS_START)
        return
    in_rows = True
    chunk = None
    position = index
    for line in lines[index:]:
        position += 1
        stripped = line.strip()
        if stripped == TXT_END:
            readings["end_marker"] = TXT_END
            break
        if not stripped:
            continue
        if in_rows:
            hit = _txt_row(stripped)
            if hit is not None:
                _file_record(readings, hit[0], hit[1], position)
                continue
            mark = MARK_RE.match(stripped)
            if mark and mark.group("mark") not in MARK_KIND and ROW_LIKE_RE.match(stripped):
                readings["unknown_kinds"].append({"kind": mark.group("mark"), "position": position,
                                                  "fields": {}, "raw": stripped})
                continue
            if ROW_LIKE_RE.match(stripped):
                readings["unparsed"].append({"line": position, "raw": _clip(stripped)})
                readings["problems"].append("line %d looks like a row but does not match the pinned shape of"
                                            " any known kind (kept verbatim): %s"
                                            % (position, _clip(stripped, 160)))
                continue
            in_rows = False
        head = TRANSCRIPT_HEAD.match(stripped)
        if head:
            chunk = {"module": head.group("module"), "block": head.group("block"), "lines": []}
            readings["transcripts"].append(chunk)
            continue
        if chunk is None:
            readings["transcript_prologue"].append(line)
        else:
            chunk["lines"].append(line)
    if readings["end_marker"] is None:
        readings["truncated"] = True
        readings["problems"].append("the text twin never reaches %s: it looks truncated" % TXT_END)
    readings["transcript_note"] = ("the transcripts of the human twin: %d block chunk(s)%s"
                                   % (len(readings["transcripts"]),
                                      "" if not readings["transcript_prologue"] else
                                      " and %d line(s) before the first chunk (the short-circuit run prints"
                                      " the failed stage there)" % len(readings["transcript_prologue"])))


def _txt_row(line):
    """一行人读记录 -> (kind, fields)；不是已知 kind 或形状对不上 => None（交给调用方分类）。"""
    mark = MARK_RE.match(line)
    if not mark:
        return None
    kind = MARK_KIND.get(mark.group("mark"))
    if kind is None:
        return None
    match = TXT_ROW_RE[kind].match(line)
    if not match:
        return None
    groups = match.groupdict()
    fields = dict((key, value) for key, value in groups.items() if value is not None)
    fields["elapsed_text"] = groups.get("elapsed")
    return kind, fields


# ============================ load_run ============================


def load_run(path):
    """吃 .jsonl **或** .txt（老证据、别人贴的证据常常只有人读那份）-> 一份规范化读数。

    返回一个普通字典（JSON 可序列化），键是：

        header / runs / stages / modules / blocks / perfs / cases   规范化的记录（按 kind 分列）
        unknown_kinds / unknown_fields / unparsed                   **报出来并保留**的那些
        format_version / format_version_note                        今天没有版本格 => None
        problems / truncated / ends_with_newline / end_marker       形状事实（不是判决）
        transcript_prologue / transcripts / transcript_note         人读那份后面的转录（机读那份没有）

    它**只读**：不认识的东西一律保留 + 报出来，不认识的写法一律原样留着。
    """
    abspath = os.path.abspath(path)
    if os.path.isdir(abspath):
        raise ReadingsError("%s is a directory, not a result file" % abspath)
    text = _read_text(abspath)
    fmt = detect_format(abspath, text)
    readings = _blank_readings(abspath, fmt)
    readings["ends_with_newline"] = text.endswith("\n") or text == ""
    if fmt == "jsonl":
        _load_jsonl(readings, text)
        readings["transcript_note"] = ("the machine-readable twin carries no transcripts at all (it is one"
                                       " record per line): --tail can only expand the human twin")
    else:
        _load_txt(readings, text)
    if not readings["ends_with_newline"]:
        readings["truncated"] = True
        readings["problems"].append("the file does not end with a newline: the writer always ends both twins"
                                    " with one, so the tail of this file looks cut")
    return _finish_readings(readings)


def twin_path(readings):
    """这份读数的人读孪生在哪（旁边那一份）—— 只算路径，不读。"""
    stem, ext = os.path.splitext(readings["path"])
    return stem + (".txt" if ext.lower() == ".jsonl" else ".jsonl")


def load_summary(path):
    """只读一趟的**身份与计数**：header 与第一条 run 记录（latest / find 列几十份时用）。

    与 load_run 同一套解析，只是不把几千条 case 记录收进内存 —— 但它照样看文件**结尾那一行**，
    因为「这份读数被截断了」是 verdict 的一条形状事实。
    """
    abspath = os.path.abspath(path)
    if os.path.isdir(abspath):
        raise ReadingsError("%s is a directory, not a result file" % abspath)
    text = _read_text(abspath)
    fmt = detect_format(abspath, text)
    readings = _blank_readings(abspath, fmt)
    readings["ends_with_newline"] = text.endswith("\n") or text == ""
    if not readings["ends_with_newline"]:
        readings["truncated"] = True
    lines = text.splitlines()
    numbered = [(index, line) for index, line in enumerate(lines, 1) if line.strip()]
    last = numbered[-1][0] if numbered else 0
    if fmt == "jsonl":
        for index, line in numbered:
            try:
                parsed = json.loads(line)
            except ValueError:
                if index == last:
                    readings["truncated"] = True
                continue
            if not isinstance(parsed, dict) or "kind" not in parsed:
                continue
            kind = parsed["kind"]
            if kind == "header":
                bag = parsed.get("fields")
                if isinstance(bag, dict):
                    readings["header"].update(bag)
                continue
            if kind == "run" and not readings["runs"]:
                rest = dict((key, value) for key, value in parsed.items() if key != "kind")
                _file_record(readings, kind, rest, index)
                break
    else:
        seen_header = False
        for index, line in numbered:
            stripped = line.strip()
            if stripped == TXT_HEADER_START:
                seen_header = True
                continue
            if stripped == TXT_END:
                readings["end_marker"] = TXT_END
                break
            if stripped == TXT_ROWS_START or not seen_header:
                continue
            hit = _txt_row(stripped) if ROW_LIKE_RE.match(stripped) else None
            if hit is not None:
                if hit[0] == "run" and not readings["runs"]:
                    _file_record(readings, hit[0], hit[1], index)
                    break
                continue
            key, sep, value = line.partition(" = ")
            if sep:
                readings["header"][key.strip()] = value
        if readings["end_marker"] is None:
            readings["truncated"] = True
    return _finish_readings(readings)


# ============================ 身份：树 / commit / 脏不脏 ============================

_GIT_CACHE = {}


def _git(tree, args):
    """只读地问**那棵树自己的** git。-> (stdout 或 None, 失败原因或 "")

    一律带 --no-optional-locks：git status 平时会顺手刷新 index（那是**写**），读者不写任何东西。
    """
    key = (tree, tuple(args))
    if key in _GIT_CACHE:
        return _GIT_CACHE[key]
    command = ["git", "--no-optional-locks", "-C", tree] + list(args)
    try:
        proc = subprocess.run(command, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=GIT_TIMEOUT)
    except FileNotFoundError:
        result = (None, "git is not on PATH")
    except subprocess.SubprocessError as exc:
        result = (None, "git could not run (%s)" % _clip(exc, 80))
    else:
        if proc.returncode != 0:
            result = (None, "git %s exited rc=%d: %s" % (args[0], proc.returncode, _clip(proc.stderr, 120)))
        else:
            result = (proc.stdout, "")
    _GIT_CACHE[key] = result
    return result


def tree_of_exe(exe):
    """从 header 的 exe 那格推回去那棵树：<tree>/build/mmdm.exe -> <tree>。

    只在**路径分量**上找构建目录那一段（build / build-*），找不到就如实返回 None
    —— 猜一棵树比说「猜不出来」危险得多。
    """
    if exe is None:
        return None
    raw = str(exe).strip()
    if not raw:
        return None
    sep = "\\" if raw.count("\\") >= raw.count("/") else "/"
    parts = re.split(r"[\\/]+", raw)
    cut = None
    for index in range(len(parts) - 2, 0, -1):
        name = parts[index].lower()
        if name == "build" or name.startswith("build-"):
            cut = index
            break
    if cut is None or not parts[0]:
        return None
    return sep.join(parts[:cut])


def git_identity(tree):
    """那棵树的 commit / 分支 / 脏不脏（都是只读查询）。-> dict（问不到就带着原因说不知道）。"""
    out = {"tree": tree, "commit": None, "branch": None, "dirty": None,
           "dirty_lines": None, "notes": []}
    if not tree:
        out["notes"].append("no tree: the header carries no exe cell to derive one from")
        return out
    if not os.path.isdir(tree):
        out["notes"].append("the tree %s is not on this machine (removed, or it lives elsewhere): its commit"
                            " and dirty flag cannot be asked of it" % tree)
        return out
    text, why = _git(tree, ["rev-parse", "--short", "HEAD"])
    if text is None:
        out["notes"].append("cannot ask that tree's git for HEAD: %s" % why)
    else:
        out["commit"] = text.strip() or None
    text, why = _git(tree, ["rev-parse", "--abbrev-ref", "HEAD"])
    if text is None:
        out["notes"].append("cannot ask that tree's git for its branch: %s" % why)
    else:
        out["branch"] = text.strip() or None
    text, why = _git(tree, ["status", "--porcelain"])
    if text is None:
        out["notes"].append("cannot ask that tree's git whether it is dirty: %s" % why)
    else:
        lines = [line for line in text.splitlines() if line.strip()]
        out["dirty"] = bool(lines)
        out["dirty_lines"] = len(lines)
    return out


def identify(readings):
    """一趟读数的身份：run_id / tier / exe / tree / commit / branch / 脏不脏。**从不猜**。"""
    header = readings["header"]
    run = readings["runs"][0] if readings["runs"] else {}
    exe = header.get("exe")
    tree = header.get("checkout") or tree_of_exe(exe)
    stem = os.path.splitext(os.path.basename(readings["path"]))[0]
    ident = {
        "path": readings["path"],
        "format": readings["format"],
        "run_id": header.get("run_id") or stem,
        "run_id_source": "header.run_id" if header.get("run_id") else "the result file name (no run_id cell)",
        "tier": header.get("tier") or run.get("tier") or _tier_of_name(stem) or "(unknown)",
        "tier_source": ("header.tier" if header.get("tier") else
                        ("the run record" if run.get("tier") else "the result file name")),
        "utc": header.get("utc"),
        "exe": str(exe) if exe is not None else None,
        "tree": tree,
        "tree_source": ("header.checkout" if header.get("checkout")
                        else ("derived from header.exe" if tree else "unknown")),
        "checkout": header.get("checkout"),
        "commit": None,
        "branch": None,
        "dirty": None,
        "dirty_lines": None,
        "commit_source": None,
        "notes": [],
        "header_claims": dict((name, header[name]) for name in
                              ("run_id", "checkout", "branch", "head", "dirty") if name in header),
    }
    ident["commit_source"] = ("header.head (the file itself records it)" if header.get("head")
                              else "that tree's own git, read now (the file records no head cell)")
    if exe is None:
        ident["notes"].append("the header carries no exe cell: the exe and the build directory cannot be named")
    git = git_identity(tree)
    ident["commit"] = git["commit"]
    ident["branch"] = git["branch"]
    ident["dirty"] = git["dirty"]
    ident["dirty_lines"] = git["dirty_lines"]
    ident["notes"].extend(git["notes"])
    claim = ident["header_claims"].get("head")
    if claim and ident["commit"] and not str(claim).startswith(ident["commit"]):
        ident["notes"].append("the header claims head=%s while that tree's git says %s (two sources disagree:"
                              " this reader trusts the tree's git)" % (claim, ident["commit"]))
    claim = ident["header_claims"].get("dirty")
    if claim is not None and ident["dirty"] is not None:
        claimed = str(claim).strip().lower() in ("1", "true", "yes", "dirty")
        if claimed != ident["dirty"]:
            ident["notes"].append("the header claims dirty=%s while that tree's git says %s"
                                  % (claim, "yes" if ident["dirty"] else "no"))
    return ident


def _tier_of_name(stem):
    parts = stem.split("-")
    if len(parts) >= 3 and parts[-1].startswith("j") and parts[-1][1:].isdigit():
        return "-".join(parts[1:-1])
    return None


def identity_line(ident):
    """一段输出的**第一行**：#run_id tier tree@commit exe，后面括号里带上脏不脏与分支。

    身份字段（tree / commit / exe / run_id / tier / 模块名 / case 全名 / reason）**永不截断**；
    会被截的只有「为什么问不到」那种注解。
    """
    tree = ident.get("tree") or "(tree unknown)"
    commit = ident.get("commit") or "(commit unknown)"
    exe = ident.get("exe") or "(no exe cell)"
    dirty = {True: "yes", False: "no", None: "unknown"}[ident.get("dirty")]
    line = "#%s %s %s@%s %s (dirty=%s, branch=%s)" % (ident.get("run_id"), ident.get("tier"), tree,
                                                      commit, exe, dirty, ident.get("branch") or "unknown")
    if ident.get("notes"):
        line += " [%s]" % _clip("; ".join(ident["notes"]), 200)
    return line

# ============================ 账：从记录里数，不重算判决 ============================


def run_counts(readings):
    """那条 run 记录里的五个计数（文件说什么就是什么）。没有它就如实返回 None。"""
    if not readings["runs"]:
        return None
    row = readings["runs"][-1]
    counts = dict((word, row.get(word)) for word in COUNT_WORDS)
    counts["cases"] = row.get("cases")
    return counts


def count_cases(readings, module=None):
    """按记录里的 status 字段数一遍（**只**读记录，不解释任何用例的输出）。

    not-run 与认不出来的 status 各自单独一类：它们**不进**那五个计数。
    """
    counts = dict((word, 0) for word in COUNT_WORDS)
    counts["not-run"] = 0
    counts["unrecognised"] = 0
    for row in readings["cases"]:
        if module is not None and row.get("module") != module:
            continue
        status = row.get("status")
        word = STATUS_COUNT_WORD.get(status)
        if word is not None:
            counts[word] += 1
        elif status in CASE_STATUS_WORDS:
            counts[status] += 1
        else:
            counts["unrecognised"] += 1
    counts["rows"] = (sum(counts[word] for word in COUNT_WORDS) + counts["not-run"]
                      + counts["unrecognised"])
    return counts


#: 计数词 -> 逐条 status 词（形状事实那一行要写清两个账各用哪个词）。
COUNT_WORD_STATUS = dict((word, status) for status, word in STATUS_COUNT_WORD.items())


def account_mismatches(readings):
    """同一份文件里那两本账的**形状**差异：run 记录的数 vs 逐条 case 记录的数。

    读者**不裁定**谁对、也不去猜那一条红的是什么：它只说两个数不一样。老读数里真的出现过
    「run 说 failed=1，文件里 0 条 status=fail」—— 那是写入端把两处记账并成一处之前的事。
    """
    counts = run_counts(readings)
    if counts is None:
        return []
    rows = count_cases(readings)
    out = []
    for word in COUNT_WORDS:
        recorded = counts.get(word)
        if recorded is None:
            continue
        if recorded != rows[word]:
            out.append("the run record counts %s=%s while the case rows carry %d status=%s"
                       % (word, recorded, rows[word], COUNT_WORD_STATUS[word]))
    if counts.get("cases") is not None and counts["cases"] != rows["rows"]:
        out.append("the run record counts cases=%s while the case rows account for %d"
                   % (counts["cases"], rows["rows"]))
    if rows["unrecognised"]:
        out.append("%d case row(s) carry a status this reader does not know (they are counted in no count)"
                   % rows["unrecognised"])
    return out


def not_passing(counts):
    """这份计数里那三个「不绿」的词与它们的数（别的词一律不算）。"""
    if counts is None:
        return []
    return [(word, counts.get(word) or 0) for word in NOT_PASSING_WORDS if counts.get(word)]


def is_green(readings):
    """这份读数是不是全绿：run 记录的三个不绿计数都是 0，而且文件没被截断。**不重算判决**。"""
    counts = run_counts(readings)
    if counts is None or readings["truncated"]:
        return False
    return not not_passing(counts)


def verdict(readings):
    """一趟读数的判决**形状**：一行身份 + 一行计数 + 一个退出码（0 全绿 / 1 有非通过 / 2 用法错）。

    「全绿」= 那条 run 记录里 failed / errored / unknown 三个计数都是 0（skipped 不算红：
    runner 自己的判词是「一条 skip 不是失败」）。**不重算**：计数就是文件里那一条记录。
    截断的读数**不能**说完美：它一律算非绿，并把「文件看起来被截断了」这条形状事实说出来。
    """
    ident = identify(readings)
    counts = run_counts(readings)
    notes = []
    if counts is None:
        notes.append("no run record: this reading carries no counts, so it cannot be called green")
    elif readings["truncated"]:
        notes.append("the file looks truncated (%s): this reading cannot be called green"
                     % _clip("; ".join(readings["problems"][:2]) or "no end marker", 160))
    elif not_passing(counts):
        notes.append("not green: " + ", ".join("%s=%s" % (word, number)
                                               for word, number in not_passing(counts)))
    if readings["unknown_kinds"]:
        notes.append("%d record(s) of unknown kind are kept: %s (this reader does not know them, and it does"
                     " not drop them either)"
                     % (len(readings["unknown_kinds"]),
                        ", ".join(sorted(set(str(item["kind"]) for item in readings["unknown_kinds"])))))
    if readings["header_retired"]:
        notes.append("this reading carries a cell the writer no longer emits: %s (kept: the reading predates"
                     " the change)" % ", ".join(readings["header_retired"]))
    claims = ident["header_claims"]
    if "head" not in claims and "dirty" not in claims:
        notes.append("the commit and the dirty flag are **that tree's git read now**: the file records no head"
                     " / dirty cell, so they are that tree's state today, not necessarily the state this run"
                     " was made in")
    notes.extend("the two accounts in this file disagree (a shape fact, not a judgement): " + item
                 for item in account_mismatches(readings))
    green = is_green(readings)
    return {
        "verb": "verdict",
        "identity": ident,
        "counts": counts,
        "counts_source": "the run record in the file (the reader never recomputes pass/fail)",
        "green": green,
        "rc": 0 if green else 1,
        "problems": readings["problems"],
        "notes": notes,
        "truncated": readings["truncated"],
        "format": readings["format"],
        "format_version": readings["format_version"],
        "format_version_note": readings["format_version_note"],
        "header_absent": readings["header_absent"],
        "header_retired": readings["header_retired"],
        "header_unexpected": readings["header_unexpected"],
        "header_fallback": dict((name, HEADER_FALLBACK.get(name, "")) for name in readings["header_absent"]),
        "unknown_kinds": readings["unknown_kinds"],
        "unknown_fields": readings["unknown_fields"],
    }


def counts_line(counts, green):
    if counts is None:
        return "counts: (none) => no run record: not green"
    body = " ".join("%s=%s" % (word, counts.get(word)) for word in COUNT_WORDS)
    return "counts: cases=%s %s => %s" % (counts.get("cases"), body, "green" if green else "not green")


# ============================ 各动词的报告 ============================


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
        lines.append(counts_line(report["counts"], report["green"]))
        for note in report["notes"]:
            lines.append("note: %s" % note)
        rows.append({"identity": report["identity"], "counts": report["counts"], "green": report["green"],
                     "truncated": report["truncated"], "format": report["format"]})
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
            "unknown_kinds": readings[0]["unknown_kinds"] if readings else [],
            "unknown_fields": readings[0]["unknown_fields"] if readings else []}


def case_rows_in_order(readings):
    return [{"module": row.get("module"), "case": row.get("case"), "status": row.get("status"),
             "reason": row.get("reason") or "", "elapsed": row.get("elapsed")} for row in readings["cases"]]


def seconds_text(value):
    return "unknown" if value is None else "%.3fs" % value


def transcript_tail(readings, module, count):
    """那个模块的转录尾巴（--tail 才走这条路）。机读那份里没有转录 => 如实说，并指一下孪生在哪。"""
    chunks = [chunk for chunk in readings["transcripts"] if chunk["module"] == module]
    if not chunks:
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
    lines = [identity_line(ident), counts_line(counts, green)]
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
    """每个模块一行所需的那笔账（module / block / case 三种记录 join 起来，只读不判）。"""
    modules = {}
    order = []
    def cell_for(name):
        if name not in modules:
            modules[name] = {"module": name, "recorded_cases": None, "recorded_blocks": None,
                             "cold_starts": None, "budget": None, "status": None}
            order.append(name)
        return modules[name]
    for row in readings["modules"]:
        cell = cell_for(row.get("module") or "(no module recorded)")
        cell["recorded_cases"] = row.get("cases")
        cell["recorded_blocks"] = row.get("blocks")
        cell["cold_starts"] = row.get("window_cold_starts")
        cell["budget"] = row.get("cold_start_budget")
        cell["status"] = row.get("status")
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
            " rc=%s sum_block_elapsed=%.1fs cold_starts=%s budget=%s%s"
            % (cell["module"], cell["recorded_cases"], cell["passed"], cell["failed"], cell["errored"],
               cell["skipped"], cell["unknown"], cell["not-run"], cell["rows"], cell["recorded_blocks"],
               cell["block_rows"], rcs_text(cell), cell["block_elapsed"], dash(cell["cold_starts"]),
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
    lines = [identity_line(ident), counts_line(counts, green),
             "modules: %d module(s) recorded (the counts come from the recorded case status field; the"
             " elapsed is the sum of that module's block rows, because a module has no elapsed of its own)"
             % len(rows)]
    if not readings["modules"]:
        lines.append("note: this file carries no module record at all (the reader does not invent one)")
    for cell in shown:
        lines.append(module_line(cell))
    if limit is not None and len(rows) > len(shown):
        lines.append("... %d more module(s) (use --all or --limit N)" % (len(rows) - len(shown)))
    for item in account_mismatches(readings):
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


def dead_block_shape(readings, block):
    """一块「没有用例」或「rc 非零」的形状**事实**（不给裁定：flaky 这个词不在这里出现）。"""
    parts = ["module=%s block=%s pid=%s rc=%s cases=%s elapsed=%s"
             % (block.get("module"), block.get("block"), block.get("pid"), block.get("rc"),
                block.get("cases"), seconds_text(block.get("elapsed")))]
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
    lines = [identity_line(ident), counts_line(counts, green)]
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
        rows.append({"class": "block", "item": "%s/%s" % (row.get("module"), row.get("block")),
                     "reason": shape})
    if limit is not None and len(dead) > limit:
        lines.append("... %d more block(s) with no case or a non-zero rc (use --all or --limit N)"
                     % (len(dead) - limit))
    if not rows:
        lines.append("this reading names nothing that did not run")
    tables = [{"title": "not run / undetermined", "columns": ["class", "item", "reason"],
               "rows": [[row["class"], row["item"], row["reason"]] for row in rows]}]
    return {"verb": "not-run", "identity": ident, "rc": 0 if green else 1, "lines": lines,
            "rows": rows, "tables": tables, "problems": readings["problems"]}

# ============================ compare（忽略哪些字段由 header.compare 那份契约决定） ============================

#: 哪种记录自己带耗时（契约的忽略从句只管带耗时的那些行）。
KIND_HAS_ELAPSED = {"run": True, "stage": True, "module": False, "block": True, "perf": True, "case": True}


def compare_contract(readings):
    """读 header.compare 那份**契约**（「怎么比两趟」的中心定义）—— **不让用户选**。

    解析器认得出这几种从句（今天写入端那一句就长这样）：

      * the [HEADER] section —— 整段头部不比；
      * the elapsed fields on the [RUN] / [BLOCK] / [CASE] lines —— 这几行的耗时不比（认契约里真写的
        那几种标记，不写死）；
      * each module's [BLOCK] / [SKIP-CENSUS] lines —— [BLOCK] 行整行不比（pid 与耗时本来随调度变），
        [SKIP-CENSUS] 行同理；
      * the "Ran N tests in ...s" lines inside the module transcripts；
      * line-for-line equivalent once sorted by module name —— 等价的判据（按模块名排过之后逐行相同）。

    **契约没提到的行不会被偷偷放过**：它们单独一类报出来，不折进等价判词；契约里出现而解析器不认识的
    标记进 unmatched，同样报出来。契约整格不在 => **什么都不忽略**，compare 老实报出它能看见的每一条
    差异（这一条是反证：把契约拆掉，两条读数的耗时差异立刻出现在输出里）。
    """
    note = readings["header"].get("compare")
    contract = {"note": note, "source": "header.compare" if note else None,
                "ignore_header": False, "elapsed_kinds": [], "block_rows": False,
                "skip_census_lines": False, "ran_lines": False, "sorted_by_module": False,
                "recognised_marks": [], "unmatched": [], "problems": []}
    if not note:
        contract["problems"].append("the header carries no compare cell at all: nothing is ignored, so this"
                                    " reader reports every difference it can see (the elapsed fields and the"
                                    " block rows included)")
        return contract
    text = str(note)
    recognised = set()
    if "[HEADER]" in text:
        contract["ignore_header"] = True
        recognised.add("HEADER")
    match = re.search(r"the elapsed fields on the ((?:\[[A-Z][A-Z0-9-]*\](?:\s*/\s*)?)+)\s*lines", text)
    if match:
        marks = re.findall(r"\[([A-Z][A-Z0-9-]*)\]", match.group(1))
        contract["elapsed_kinds"] = [MARK_KIND[mark] for mark in marks if mark in MARK_KIND]
        contract["recognised_marks"].extend(mark for mark in marks if mark in MARK_KIND)
        recognised.update(marks)
    match = re.search(r"each module's ((?:\[[A-Z][A-Z0-9-]*\](?:\s*/\s*)?)+)\s*lines", text)
    if match:
        marks = re.findall(r"\[([A-Z][A-Z0-9-]*)\]", match.group(1))
        if "BLOCK" in marks:
            contract["block_rows"] = True
        if "SKIP-CENSUS" in marks:
            contract["skip_census_lines"] = True
        contract["recognised_marks"].extend(mark for mark in marks if mark in MARK_KIND)
        recognised.update(marks)
    if re.search(r'"?Ran N tests? in .*?s"? lines inside the module transcripts', text):
        contract["ran_lines"] = True
        recognised.add("RAN-LINES")
    if "line-for-line equivalent" in text and "sorted by module name" in text:
        contract["sorted_by_module"] = True
    for mark in re.findall(r"\[([A-Z][A-Z0-9-]*)\]", text):
        if mark not in recognised:
            contract["unmatched"].append(mark)
    present = kinds_present(readings)
    contract["silent_rows"] = sorted(KIND_MARK[kind] for kind in present
                                     if KIND_MARK[kind] not in recognised and KIND_HAS_ELAPSED[kind])
    return contract


def kinds_present(readings):
    return set(kind for kind in ROW_KINDS if readings[PLURAL[kind]])


def contract_class(kind, field, contract):
    """这条差异算不算进「两趟等价」：compared（算）/ ignored（契约折叠掉）/ uncovered（契约没提）。"""
    if kind == "block" and contract["block_rows"]:
        return "ignored"
    if kind == "perf":
        return "uncovered"
    if field == "elapsed" and kind in contract["elapsed_kinds"]:
        return "ignored"
    if field == "elapsed":
        return "uncovered"
    return "compared"


#: 每种记录的**键**：哪几个字段一起认出一条记录；None = 按位置配（一趟只有一条的那种）。
KEY_FIELDS_OF = {"run": None, "stage": ("name",), "module": ("module",), "block": ("module", "block"),
                 "perf": None, "case": ("case",)}


def record_key(kind, row):
    return tuple(row.get(field) for field in KEY_FIELDS_OF[kind])


def _diff_fields(kind, key, left, right, contract, findings):
    for field in sorted(set(list(left) + list(right))):
        if field == "elapsed_text":
            continue
        if left.get(field) == right.get(field):
            continue
        findings.append({"class": contract_class(kind, field, contract), "kind": kind, "row": key,
                         "field": field, "a": left.get(field), "b": right.get(field)})


def diff_readings(a, b):
    """两份读数之间的**结构化差异**：相同的折叠成一个计数；只在一趟里存在的 case 单独一类。"""
    contract = compare_contract(a)
    problems = list(compare_contract(b)["problems"])
    if contract["note"] != b["header"].get("compare"):
        problems.append("the two readings carry different compare cells: the reader used the first one"
                        " (the contract has to be one sentence, otherwise there is no centre to compare)"
                        " -- the second one says: %s" % _clip(b["header"].get("compare"), 160))
    problems.extend(contract["problems"])
    findings = []
    ignored = {"header": 0, "block_rows": 0, "elapsed_fields": 0, "skip_census_lines": 0, "ran_lines": 0}
    if contract["ignore_header"]:
        ignored["header"] = len(set(list(a["header"]) + list(b["header"])))
    else:
        for field in sorted(set(list(a["header"]) + list(b["header"]))):
            if a["header"].get(field) != b["header"].get(field):
                findings.append({"class": "uncovered", "kind": "header", "row": "header", "field": field,
                                 "a": a["header"].get(field), "b": b["header"].get(field)})
    for kind in ("run", "module", "case", "stage", "perf", "block"):
        left_rows = a[PLURAL[kind]]
        right_rows = b[PLURAL[kind]]
        if contract["block_rows"] and kind == "block":
            ignored["block_rows"] = max(len(left_rows), len(right_rows))
            continue
        key_fields = KEY_FIELDS_OF[kind]
        if key_fields is None:
            if len(left_rows) != len(right_rows):
                #   条数也**按契约**分类：一撮 hint（[PERF]）的条数是负载的函数，它不许把 value 翻成
                #   different —— 否则同一段输出里「perf 行是 hint」与「perf 条数是变化」自相矛盾。
                findings.append({"class": contract_class(kind, "record count", contract), "kind": kind,
                                 "row": kind, "field": "record count",
                                 "a": len(left_rows), "b": len(right_rows)})
            for index, (left, right) in enumerate(zip(left_rows, right_rows)):
                _diff_fields(kind, "%s[%d]" % (kind, index), left, right, contract, findings)
            continue
        #   一条记录的**键**是这几个字段拼出来的元组：块必须带上模块名（两个模块可以各有一个同名的
        #   块，只用块名当键会把它们合成一条 —— 那正好是「静默丢掉一条差异」）。
        left_map = dict((record_key(kind, row), row) for row in left_rows)
        right_map = dict((record_key(kind, row), row) for row in right_rows)
        for key in sorted(set(left_map) | set(right_map), key=lambda value: str(value)):
            row_key = "%s %s" % (kind, key)
            if key not in left_map:
                findings.append({"class": "compared", "kind": kind, "row": row_key, "field": "record",
                                 "a": None, "b": "present"})
                continue
            if key not in right_map:
                findings.append({"class": "compared", "kind": kind, "row": row_key, "field": "record",
                                 "a": "present", "b": None})
                continue
            _diff_fields(kind, row_key, left_map[key], right_map[key], contract, findings)
    shapes_a = transcript_shapes(a)
    shapes_b = transcript_shapes(b)
    if shapes_a is not None or shapes_b is not None:
        if shapes_a is None or shapes_b is None:
            findings.append({"class": "uncovered", "kind": "transcripts", "row": "transcripts",
                             "field": "presence",
                             "a": "attached" if shapes_a is not None else "(the machine-readable twin has none)",
                             "b": "attached" if shapes_b is not None else "(the machine-readable twin has none)"})
        else:
            for key in sorted(set(shapes_a) | set(shapes_b)):
                left = shapes_a.get(key)
                right = shapes_b.get(key)
                if left == right:
                    continue
                findings.append({"class": "compared", "kind": "transcripts",
                                 "row": "transcript %s / %s" % key, "field": "lines",
                                 "a": None if left is None else "%d line(s)" % len(left),
                                 "b": None if right is None else "%d line(s)" % len(right)})
            ignored["skip_census_lines"] = sum(1 for chunk in (a["transcripts"] + b["transcripts"])
                                               for line in chunk["lines"]
                                               if line.strip().startswith(SKIP_CENSUS_MARK))
            ignored["ran_lines"] = sum(1 for chunk in (a["transcripts"] + b["transcripts"])
                                       for line in chunk["lines"] if RAN_LINE_RE.match(line.strip()))
    for index in range(max(len(a["unknown_kinds"]), len(b["unknown_kinds"]))):
        left = a["unknown_kinds"][index] if index < len(a["unknown_kinds"]) else None
        right = b["unknown_kinds"][index] if index < len(b["unknown_kinds"]) else None
        left_text = json.dumps(left, sort_keys=True, ensure_ascii=False) if left else None
        right_text = json.dumps(right, sort_keys=True, ensure_ascii=False) if right else None
        if left_text != right_text:
            findings.append({"class": "compared", "kind": "unknown-kind", "row": "unknown kind[%d]" % index,
                             "field": "record", "a": left_text, "b": right_text})
    compared = [item for item in findings if item["class"] == "compared"]
    uncovered = [item for item in findings if item["class"] == "uncovered"]
    ignored["elapsed_fields"] = len([item for item in findings if item["class"] == "ignored"])
    left_cases = dict((row.get("case"), row) for row in a["cases"])
    right_cases = dict((row.get("case"), row) for row in b["cases"])
    same = 0
    for key in set(left_cases) & set(right_cases):
        left = left_cases[key]
        right = right_cases[key]
        if ((left.get("status"), left.get("reason") or "", left.get("module"))
                == (right.get("status"), right.get("reason") or "", right.get("module"))):
            same += 1
    only_a = sorted(key for key in left_cases if key not in right_cases)
    only_b = sorted(key for key in right_cases if key not in left_cases)
    #   契约不在（或两份的契约不是同一句）=> 读者**不编**一份忽略清单：它照样把差异全列出来，但
    #   「等不等价」这个问题它答不了（equivalent=None）。这一条是「忽略哪些字段由契约决定」的边界。
    comparable = contract["source"] is not None and contract["note"] == b["header"].get("compare")
    equivalent = (not compared) if comparable else None
    return {"verb": "compare",
            "comparable": comparable,
            "perf_counts": (len(a["perfs"]), len(b["perfs"])),
            "identities": [identify(a), identify(b)],
            "contract": contract,
            "contract_problems": problems,
            "equivalent": equivalent,
            "rc": 0 if equivalent is True else 1,
            "same_cases": same,
            "only_in_a": only_a,
            "only_in_b": only_b,
            "compared": compared,
            "uncovered": uncovered,
            "ignored": ignored,
            "counts_a": run_counts(a),
            "counts_b": run_counts(b),
            "problems": list(a["problems"]) + list(b["problems"]) + problems}


def transcript_shapes(readings):
    """人读那份的转录形状：{(module, block): [行…]}（按契约剔掉跳过普查与 Ran 行）；机读那份 => None。"""
    if not readings["transcripts"] and not readings["transcript_prologue"]:
        return None
    shapes = {}

    def wanted(line):
        stripped = line.strip()
        return bool(stripped) and not stripped.startswith(SKIP_CENSUS_MARK) and not RAN_LINE_RE.match(stripped)

    if readings["transcript_prologue"]:
        shapes[("(prologue)", "(prologue)")] = [line.strip() for line in readings["transcript_prologue"]
                                                if wanted(line)]
    for chunk in readings["transcripts"]:
        shapes[(chunk["module"], chunk["block"])] = [line.strip() for line in chunk["lines"] if wanted(line)]
    return shapes


def cell_text(value, field=None):
    """一格差异的两种读数；耗时那两格按秒渲染（不然浮点尾巴会占满一行）。"""
    if field in ("elapsed", "target"):
        return "none" if value is None else seconds_text(value)
    text = "none" if value is None else str(value)
    return text if len(text) <= 120 else text[:120] + "...(clipped)"


def finding_line(item):
    return "%s %s" % (item["row"], item["field"])


def compare(a, b):
    """库入口：两份**已经 load 过**的读数之间的结构化差异（CLI 的 compare 动词也读它）。

    忽略哪些字段由 header.compare 那份契约决定，**不让用户选**；相同的折叠成计数；只在一趟里存在的
    case 单独一类（only_in_a / only_in_b）。这一份与 diff_readings 是同一个实现的两面（一处来源）。
    """
    return diff_readings(a, b)


def verdict_lines(readings):
    """一趟读数的两行：身份那一行 + 计数那一行（需求书 §二.1 的形状；CLI 的 verdict 就是它）。"""
    report = verdict(readings)
    lines = [identity_line(report["identity"]), counts_line(report["counts"], report["green"])]
    for note in report["notes"]:
        lines.append("note: %s" % note)
    return lines


def make_compare(paths, args):
    """compare A B：默认**只打印变化**，相同的折叠成一个计数，只在一趟里的 case 单独一类。"""
    a = load_run(paths[0])
    b = load_run(paths[1])
    diff = diff_readings(a, b)
    limit = limit_of(args)
    contract = diff["contract"]
    counts_a = diff["counts_a"] or {}
    counts_b = diff["counts_b"] or {}
    lines = [identity_line(diff["identities"][0]), identity_line(diff["identities"][1])]
    rows = []
    lines.append("counts: a[%s] -> b[%s]" % (" ".join("%s=%s" % (word, counts_a.get(word))
                                                      for word in COUNT_WORDS),
                                            " ".join("%s=%s" % (word, counts_b.get(word))
                                                     for word in COUNT_WORDS)))
    if contract["source"] is None:
        lines.append("compare contract: (none in the header) -- nothing is ignored, every difference below is raw")
    else:
        lines.append("compare contract: %s | ignored: header=%s block_rows=%s elapsed_on=%s skip_census=%s ran_lines=%s"
                     % (contract["source"], "yes" if contract["ignore_header"] else "no",
                        diff["ignored"]["block_rows"], ",".join(contract["elapsed_kinds"]) or "none",
                        "yes" if contract["skip_census_lines"] else "no",
                        "yes" if contract["ran_lines"] else "no"))
    if diff["equivalent"] is None:
        value = ("not comparable (this reader will not invent an ignore list: the header carries no compare"
                 " cell, or the two cells are not the same sentence)")
    elif diff["equivalent"]:
        value = "equivalent"
    else:
        value = "different"
    lines.append("value: %s (%d case(s) identical and folded; %d case(s) only in a; %d only in b)"
                 % (value, diff["same_cases"], len(diff["only_in_a"]), len(diff["only_in_b"])))
    #   hint 的条数变化**不是**变化：它单独一行说，绝不进 changed、也绝不翻 value —— 判决词只说证据
    #   （case / module / stage / 未跑集），hint 只报形状。
    if diff["perf_counts"][0] != diff["perf_counts"][1]:
        lines.append("hints: [PERF] records %d -> %d (the runner calls a perf row a hint, not a verdict: it is"
                     " reported below and takes no part in the value)"
                     % (diff["perf_counts"][0], diff["perf_counts"][1]))
        #   两个出口都要有它（--md 印的是这张表，不是 lines）：hint 是**一类**行，不是一条变化。
        rows.append({"class": "hint", "what": "[PERF] records", "a": diff["perf_counts"][0],
                     "b": diff["perf_counts"][1]})
    if diff["identities"][0]["run_id"] == diff["identities"][1]["run_id"]:
        lines.append("note: the two paths are the two twins of one run (same run_id): a difference here is a"
                     " difference between the two renderings, not between two runs (the human twin does not"
                     " render every field the machine-readable one carries)")
    for key in bounded(diff["only_in_a"], limit):
        lines.append("only in a: %s" % key)
        rows.append({"class": "only-in-a", "what": key, "a": "present", "b": "none"})
    if limit is not None and len(diff["only_in_a"]) > limit:
        lines.append("... %d more case(s) only in a (use --all or --limit N)" % (len(diff["only_in_a"]) - limit))
    for key in bounded(diff["only_in_b"], limit):
        lines.append("only in b: %s" % key)
        rows.append({"class": "only-in-b", "what": key, "a": "none", "b": "present"})
    if limit is not None and len(diff["only_in_b"]) > limit:
        lines.append("... %d more case(s) only in b (use --all or --limit N)" % (len(diff["only_in_b"]) - limit))
    for item in bounded(diff["compared"], limit):
        lines.append("changed: %s : %s -> %s" % (finding_line(item), cell_text(item["a"], item["field"]),
                                                    cell_text(item["b"], item["field"])))
        rows.append({"class": "changed", "what": finding_line(item), "a": item["a"], "b": item["b"]})
    if limit is not None and len(diff["compared"]) > limit:
        lines.append("... %d more change(s) (use --all or --limit N)" % (len(diff["compared"]) - limit))
    if diff["uncovered"]:
        by_field = {}
        for item in diff["uncovered"]:
            key = "%s %s" % (KIND_MARK.get(item["kind"], item["kind"]), item["field"])
            by_field[key] = by_field.get(key, 0) + 1
        lines.append("outside the contract (%d difference(s), reported and not folded into the value): %s"
                     % (len(diff["uncovered"]),
                        ", ".join("%s x%d" % (key, by_field[key]) for key in sorted(by_field))))
        for item in bounded(diff["uncovered"], limit):
            lines.append("outside: %s : %s -> %s" % (finding_line(item), cell_text(item["a"], item["field"]),
                                                     cell_text(item["b"], item["field"])))
            rows.append({"class": "outside-contract", "what": finding_line(item), "a": item["a"],
                         "b": item["b"]})
    if contract.get("silent_rows"):
        lines.append("the contract is silent about these rows: %s (their elapsed is reported as outside the"
                     " contract, never folded into the value)" % ", ".join(contract["silent_rows"]))
    if contract["unmatched"]:
        lines.append("the contract mentions marks this reader does not map: %s" % ", ".join(contract["unmatched"]))
    for problem in diff["contract_problems"]:
        lines.append("contract: %s" % problem)
    tables = [{"title": "compare", "columns": ["class", "what", "a", "b"],
               "rows": [[row["class"], row["what"], cell_text(row["a"]), cell_text(row["b"])] for row in rows]}]
    return {"verb": "compare", "identity": diff["identities"][0], "rc": diff["rc"], "lines": lines,
            "rows": rows, "tables": tables, "problems": diff["problems"],
            "equivalent": diff["equivalent"], "comparable": diff["comparable"],
            "contract": contract, "ignored": diff["ignored"],
            "same_cases": diff["same_cases"], "only_in_a": diff["only_in_a"], "only_in_b": diff["only_in_b"],
            "perf_counts": diff["perf_counts"],
            "compared": diff["compared"], "uncovered": diff["uncovered"]}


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
    tables = [{"title": "case timing", "columns": ["case", "runs", "recorded", "median", "max", "p90"],
               "rows": [[cell["case"], cell["runs"], cell["recorded"], seconds_text(cell["median"]),
                         seconds_text(cell["max"]), seconds_text(cell["p90"])] for cell in shown]}]
    rc = 0
    for reading in readings:
        if not is_green(reading):
            rc = 1
    return {"verb": "timing", "identity": identify(readings[0]), "rc": rc, "lines": lines,
            "rows": shown, "tables": tables, "problems": [], "perf_rows": perf_rows,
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
        lines = [identity_line(ident), counts_line(row["counts"], row["green"])]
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


# ============================ CLI ============================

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
    """公共开关：写在动词前或动词后都认（默认值只在最外层设一次，子解析器不覆盖它）。

    这一处就是「--json / --md / --limit / --all / --tail / --tier / --before / --green / --sort
    在两侧都成立」的唯一实现 —— 两份各自解析一定会漂（tools/*.py 的 CLI 形状照 check_portable.py）。
    """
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


