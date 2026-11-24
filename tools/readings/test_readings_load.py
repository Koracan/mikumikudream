#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""读两种孪生：机读的 .jsonl 与人读的 .txt，产出同一份规范化读数。

load_run 读任一种；load_summary 只读身份与计数；twin_path 算旁边那份的路径。
只读：不认识的东西保留并报出来，不认识的写法原样留着。
"""

import io
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.readings.test_readings_model import (
    MARK_KIND,
    MARK_RE,
    ROW_LIKE_RE,
    ReadingsError,
    TRANSCRIPT_HEAD,
    TXT_END,
    TXT_HEADER_START,
    TXT_ROWS_START,
    TXT_ROW_RE,
    TXT_ROW_SHAPES,
    _blank_readings,
    _clip,
    _file_record,
    _finish_readings,
    _keep_unknown_field,
)


def _read_text(path):
    try:
        with io.open(path, "r", encoding="utf-8", errors="replace", newline="") as handle:
            return handle.read()
    except OSError as exc:
        raise ReadingsError("cannot read %s: %s" % (path, exc))


def detect_format(path, text):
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
    mark = MARK_RE.match(line)
    if not mark:
        return None
    kind = MARK_KIND.get(mark.group("mark"))
    if kind is None:
        return None
    for regex in TXT_ROW_SHAPES.get(kind, (TXT_ROW_RE[kind],)):
        match = regex.match(line)
        if match:
            groups = match.groupdict()
            fields = dict((key, value) for key, value in groups.items() if value is not None)
            fields["elapsed_text"] = groups.get("elapsed")
            return kind, fields
    return None


def load_run(path):
    """读任一种孪生 -> 规范化读数：按 kind 分列的记录、未知项与形状事实。"""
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
    stem, ext = os.path.splitext(readings["path"])
    return stem + (".txt" if ext.lower() == ".jsonl" else ".jsonl")


#: 扫目录只读开头这么多字节，避免把几 MB 的转录整份读进来。
HEADER_PROBE_BYTES = 65536


def reading_id(path):
    """只读开头取 run_id；读不到就返回 None，不许把目录扫描带崩。"""
    abspath = os.path.abspath(path)
    try:
        with io.open(abspath, "r", encoding="utf-8", errors="replace", newline="") as handle:
            head = handle.read(HEADER_PROBE_BYTES)
    except OSError:
        return None
    if not head:
        return None
    readings = _blank_readings(abspath, detect_format(abspath, head))
    if readings["format"] == "jsonl":
        _load_jsonl(readings, head)
    else:
        _load_txt(readings, head)
    recorded = readings["header"].get("run_id")
    return str(recorded) if recorded else os.path.splitext(os.path.basename(abspath))[0]


def load_summary(path):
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
