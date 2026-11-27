#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""包内控制端口文档的渲染与判据。

用法：

    text = control_port_doc_text(payload)
    problems = control_port_doc_problems(payload, text)
"""

import io
import json
import os
import sys
import re

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.package_docs import package_names
from tools.package_docs import prose_forms


CONTROL_PORT_DOC_DIR = "docs"
CONTROL_PORT_DOC_NAME = "CONTROL-PORT.md"
CONTROL_PORT_DOC_PATH = "%s/%s" % (CONTROL_PORT_DOC_DIR, CONTROL_PORT_DOC_NAME)

GENERATED_CONTROL_PORT_DOC = "control-port"

PROSE_NAME = "control_port_prose.md"
PROSE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), PROSE_NAME)


SECTION_WHAT_THIS_IS = "## What this is"
SECTION_FINDING_THE_PORT = "## Finding the port"
SECTION_ONE_CONVERSATION = "## One conversation"
SECTION_THE_TWO_REQUESTS = "## The two requests"
SECTION_A_CLIENT_IN_PYTHON = "## A client in Python"
SECTION_WHEN_A_REQUEST_IS_WRONG = "## When a request is wrong"

DOC_SECTIONS = (
    SECTION_WHAT_THIS_IS,
    SECTION_FINDING_THE_PORT,
    SECTION_ONE_CONVERSATION,
    SECTION_THE_TWO_REQUESTS,
    SECTION_A_CLIENT_IN_PYTHON,
    SECTION_WHEN_A_REQUEST_IS_WRONG,
)
GROUP_PREFIX = "## "
SECTION_PREFIX = "### "

MARKER_PREFIX = prose_forms.MARKER_PREFIX
MARKER_SUFFIX = prose_forms.MARKER_SUFFIX
FIELD_TABLE_KEYS = ("response_fields",)
NUMBER_KEYS = ("max_clients", "poll_interval_ms")
MARKERS = ("numbers", "requests") + FIELD_TABLE_KEYS


FIELD_TABLE_HEADER = "| field | required | what it means |"
FIELD_TABLE_RULE = "|---|---|---|"
NUMBER_TABLE_HEADER = "| number | value | what it decides |"
NUMBER_TABLE_RULE = "|---|---|---|"

REQUEST_TAKES_PREFIX = "- request fields it takes: "
REQUEST_ANSWERED_BY_PREFIX = "- answered by: "
REQUEST_WHY_PREFIX = "- why it cannot wait for the host's thread: "
REQUEST_NO_FIELDS = "(none)"
REQUEST_ANSWERED_BY_WIRE = "the wire thread - it answers without waiting for the host's thread at all"
REQUEST_ANSWERED_BY_HOST = ("the host's thread - it takes one request at a time, in the order they"
                            " arrived, so this one runs when the request in front of it is done")

SCRIPT_PATH = "run_script"
THE_ONE_REQUEST_THAT_STOPS_A_RUN = "kill"

NUMBER_MEANINGS = {
    "max_request_bytes": "how many bytes one request may be; a larger one is refused by name instead of"
                         " being read to its end",
    "client_timeout_ms": "how long a client may take to deliver its whole request; that is about"
                         " delivering the request, not about how long the answer may run",
    "send_timeout_ms": "how long an answer may wait to be written before that connection is dropped",
    "max_clients": "how many connections may be open at the same time; the one that does not fit"
                   " is refused by name",
    "poll_interval_ms": "how often the wire thread looks at its sockets and at its queue",
}

TABLE_HEADERS = (FIELD_TABLE_HEADER, FIELD_TABLE_RULE, NUMBER_TABLE_HEADER, NUMBER_TABLE_RULE)

DIGITS = re.compile(r"[0-9]+")


def _cell(text):
    return (str(text).replace(chr(92) + chr(92), chr(92) * 4).replace("|", chr(92) + "|")
            .replace(chr(13) + chr(10), " ").replace(chr(10), " ").replace(chr(13), " "))


def _uncell(text):
    out = []
    escaped = False
    for character in str(text):
        if escaped:
            out.append(character)
            escaped = False
        elif character == chr(92):
            escaped = True
        else:
            out.append(character)
    return "".join(out)


def _split_row(line):
    cells = []
    current = []
    escaped = False
    for character in str(line).strip().strip('|'):
        if escaped:
            current.append(character)
            escaped = False
        elif character == chr(92):
            escaped = True
            current.append(character)
        elif character == '|':
            cells.append(''.join(current))
            current = []
        else:
            current.append(character)
    cells.append(''.join(current))
    return [cell.strip() for cell in cells]


def _row(cells):
    return "| " + " | ".join(_cell(cell) for cell in cells) + " |"


def _table(header, rule, rows):
    return [header, rule] + [_row(row) for row in rows]


OPERATOR_HALF_KEY = "control_port"


def control_port_block(payload):
    block = (payload or {}).get(OPERATOR_HALF_KEY)
    return block if isinstance(block, dict) else {}


def control_port_requests(payload):
    rows = control_port_block(payload).get("requests")
    return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []


def control_port_ops(payload):
    rows = []
    for row in control_port_requests(payload):
        rows.append({"op": str(row.get("type", "")),
                     "control": bool(row.get("skips_the_queue")),
                     "takes": ([str(item) for item in (row.get("required") or [])]
                               + [str(item) for item in (row.get("optional") or [])]),
                     "summary": str(row.get("summary", "")),
                     "why": str(row.get("why", ""))})
    return rows


def _field_rows(block, key):
    table = block.get(key)
    rows = []
    if not isinstance(table, list):
        return rows
    for field in table:
        if not isinstance(field, dict):
            continue
        rows.append((str(field.get("name", "")),
                     "yes" if field.get("required") else "no",
                     str(field.get("meaning", ""))))
    return rows


def control_port_numbers(payload):
    block = control_port_block(payload)
    limits = block.get("limits") if isinstance(block.get("limits"), dict) else {}
    numbers = {}
    for key in limits:
        numbers[str(key)] = str(limits.get(key, ""))
    for key in NUMBER_KEYS:
        numbers[key] = str(block.get(key, ""))
    return numbers


def prose_lines():
    try:
        with io.open(PROSE_PATH, encoding="utf-8", newline="") as handle:
            body = handle.read()
    except OSError as exc:
        raise ValueError("the prose source of the control-port document is not there (%s): %s"
                         % (PROSE_PATH, exc))
    return body.splitlines()


def is_marker(line):
    return prose_forms.is_block_marker(line)


def marker_name(line):
    return prose_forms.block_marker_name(line)


def _number_lines(payload):
    rows = []
    for name, value in sorted(control_port_numbers(payload).items()):
        rows.append((name, value, NUMBER_MEANINGS.get(name, "")))
    return _table(NUMBER_TABLE_HEADER, NUMBER_TABLE_RULE, rows)


def _field_table_lines(payload, key):
    return ([SECTION_PREFIX + key, ""]
            + _table(FIELD_TABLE_HEADER, FIELD_TABLE_RULE,
                     _field_rows(control_port_block(payload), key)))


def _takes_of(row):
    takes = ([str(item) for item in (row.get("required") or [])]
             + [str(item) for item in (row.get("optional") or [])])
    return takes


def _request_section_lines(payload):
    out = []
    for row in control_port_requests(payload):
        takes = _takes_of(row)
        out.append(SECTION_PREFIX + str(row.get("type", "")))
        out.append("")
        out.append(str(row.get("summary", "")))
        out.append("")
        out.append(REQUEST_TAKES_PREFIX + (", ".join(takes) if takes else REQUEST_NO_FIELDS))
        out.append(REQUEST_ANSWERED_BY_PREFIX
                   + (REQUEST_ANSWERED_BY_WIRE if row.get("skips_the_queue") else REQUEST_ANSWERED_BY_HOST))
        if row.get("skips_the_queue"):
            out.append(REQUEST_WHY_PREFIX + str(row.get("why", "")))
        out.append("")
    while out and not out[-1].strip():
        out.pop()
    return out


def _marker_lines(payload, name):
    if name == "numbers":
        return _number_lines(payload)
    if name == "requests":
        return _request_section_lines(payload)
    if name in FIELD_TABLE_KEYS:
        return _field_table_lines(payload, name)
    raise ValueError("the prose source of the control-port document carries the marker %s%s%s, which"
                     " this renderer does not know (it knows: %s)"
                     % (MARKER_PREFIX, name, MARKER_SUFFIX, ", ".join(MARKERS)))


def doc_lines(payload, prose=None):
    lines = prose_lines() if prose is None else [str(line) for line in prose]
    out = []
    for line in lines:
        if is_marker(line):
            out += _marker_lines(payload, marker_name(line))
        else:
            out.append(package_names.fill_names(prose_forms.expand_inline(payload, line)))
    while out and not out[-1].strip():
        out.pop()
    return out


def control_port_doc_text(payload, prose=None):
    return chr(10).join(doc_lines(payload, prose)) + chr(10)


def group_lines(text, heading):
    lines = text.splitlines()
    if heading not in lines:
        return None
    out = []
    for line in lines[lines.index(heading) + 1:]:
        if line.startswith(GROUP_PREFIX):
            break
        out.append(line)
    return out


def request_sections(text):
    block = group_lines(text, SECTION_THE_TWO_REQUESTS)
    if block is None:
        return None
    sections = []
    state = None
    for line in block:
        if line.startswith(SECTION_PREFIX):
            name = line[len(SECTION_PREFIX):].strip()
            if name in FIELD_TABLE_KEYS:
                break
            state = {"request": name, "summary": "", "takes": None, "answered_by": "", "why": None}
            sections.append(state)
            continue
        if state is None:
            continue
        stripped = line.strip()
        if stripped.startswith(REQUEST_TAKES_PREFIX):
            rest = stripped[len(REQUEST_TAKES_PREFIX):]
            state["takes"] = ([] if rest == REQUEST_NO_FIELDS
                              else [part.strip() for part in rest.split(",") if part.strip()])
        elif stripped.startswith(REQUEST_ANSWERED_BY_PREFIX):
            state["answered_by"] = stripped[len(REQUEST_ANSWERED_BY_PREFIX):]
        elif stripped.startswith(REQUEST_WHY_PREFIX):
            state["why"] = stripped[len(REQUEST_WHY_PREFIX):]
        elif stripped and not state["summary"]:
            state["summary"] = stripped
    return sections


def table_by_header(text, header):
    lines = text.splitlines()
    if header not in lines:
        return None
    rows = []
    for line in lines[lines.index(header) + 1:]:
        stripped = line.strip()
        if not stripped.startswith("|"):
            break
        if stripped in TABLE_HEADERS:
            continue
        rows.append([_uncell(cell) for cell in _split_row(stripped)])
    return rows


def field_table(text, key):
    lines = text.splitlines()
    heading = SECTION_PREFIX + key
    if heading not in lines:
        return None
    found = {}
    for line in lines[lines.index(heading) + 1:]:
        stripped = line.strip()
        if stripped.startswith(GROUP_PREFIX) or stripped.startswith(SECTION_PREFIX):
            break
        if not stripped.startswith("|") or stripped in TABLE_HEADERS:
            continue
        cells = [_uncell(cell) for cell in _split_row(stripped)]
        if len(cells) >= 3:
            found[cells[0]] = (cells[1], cells[2])
    return found


def number_rows(text):
    rows = table_by_header(text, NUMBER_TABLE_HEADER)
    if rows is None:
        return None
    return {row[0]: (row[1] if len(row) > 1 else "") for row in rows}


def _skeleton_problems(prose, text):
    return prose_forms.skeleton_problems(DOC_SECTIONS, prose, "control-port", text)


def _marker_problems(prose):
    problems = []
    counts = {}
    for line in prose:
        if not is_marker(line):
            continue
        name = marker_name(line)
        counts[name] = counts.get(name, 0) + 1
    for name in MARKERS:
        if counts.get(name, 0) != 1:
            problems.append("control-port-marker: the prose source carries the marker %s%s%s %d times,"
                            " expected exactly 1 (that is where the export renders that part)"
                            % (MARKER_PREFIX, name, MARKER_SUFFIX, counts.get(name, 0)))
    for name in sorted(set(counts) - set(MARKERS)):
        problems.append("control-port-marker: the prose source carries the marker %s%s%s, which this"
                        " renderer does not know (it knows: %s)"
                        % (MARKER_PREFIX, name, MARKER_SUFFIX, ", ".join(MARKERS)))
    return problems


def prose_number_problems(prose):
    return prose_forms.prose_number_problems(prose, "control-port")


def _prose_fence_problems(prose):
    return prose_forms.prose_fence_problems(prose, "control-port")


def _prose_name_problems(prose, payload):
    return prose_forms.prose_name_problems(prose, payload, "control-port")


def _prose_marker_problems(prose, payload):
    return prose_forms.inline_problems(prose, payload, "control-port")


def _prose_table_problems(prose):
    return prose_forms.prose_table_problems(prose, "control-port", TABLE_HEADERS)


def _answered_by(row):
    return REQUEST_ANSWERED_BY_WIRE if row.get("skips_the_queue") else REQUEST_ANSWERED_BY_HOST


def _request_problems(payload, text):
    wanted = {}
    order = []
    for row in control_port_requests(payload):
        name = str(row.get("type", ""))
        wanted[name] = row
        order.append(name)
    if not wanted:
        return ["control-port-requests: the export reports no request at all, so the document can only"
                " list nothing"]
    sections = request_sections(text)
    if sections is None:
        return ["control-port-requests: the document has no %r section (the export reports %d requests)"
                % (SECTION_THE_TWO_REQUESTS, len(wanted))]
    problems = []
    found = [section["request"] for section in sections]
    for name in sorted(set(wanted) - set(found)):
        problems.append("control-port-request-missing: the document has no section for the request %s,"
                        " which the export reports (expected one %r heading under %r)"
                        % (name, SECTION_PREFIX, SECTION_THE_TWO_REQUESTS))
    for name in sorted(set(found) - set(wanted)):
        problems.append("control-port-request-extra: the document has a section for the request %s,"
                        " which the export does not report" % name)
    if set(found) == set(wanted) and found != order:
        problems.append("control-port-request-order: the document's request sections are %r and the"
                        " export declares them %r" % (found, order))
    for section in sections:
        row = wanted.get(section["request"])
        if row is None:
            continue
        name = section["request"]
        if section["summary"] != str(row.get("summary", "")):
            problems.append("control-port-request-summary: %s is documented as %r, the export says %r (the"
                            " one-sentence text is the export's, verbatim)"
                            % (name, section["summary"][:60], str(row.get("summary", ""))[:60]))
        takes = _takes_of(row)
        if section["takes"] != takes:
            problems.append("control-port-request-takes: %s is documented as taking %r, the export"
                            " declares %r" % (name, section["takes"], takes))
        answered_by = _answered_by(row)
        if section["answered_by"] != answered_by:
            problems.append("control-port-request-answered-by: %s is documented as answered by %r,"
                            " expected %r" % (name, section["answered_by"], answered_by))
        why = str(row.get("why", ""))
        if row.get("skips_the_queue"):
            if section["why"] != why:
                problems.append("control-port-request-why: %s is the request that does not queue and the"
                                " document says %r, the export says %r" % (name, section["why"], why))
        elif section["why"] is not None:
            problems.append("control-port-request-why: %s queues behind the host's thread and the document"
                            " still gives the reason %r" % (name, section["why"]))
    return problems


def _field_table_problems(payload, text):
    block = control_port_block(payload)
    problems = []
    for key in FIELD_TABLE_KEYS:
        wanted = _field_rows(block, key)
        if not wanted:
            problems.append("control-port-field-table: the export reports no %s at all, so the"
                            " document can only list nothing" % key)
            continue
        found = field_table(text, key)
        if found is None:
            problems.append("control-port-field-table: the document has no %s section (the export"
                            " reports %d fields, expected one %r heading)"
                            % (key, len(wanted), SECTION_PREFIX + key))
            continue
        wanted_names = [row[0] for row in wanted]
        for name in sorted(set(wanted_names) - set(found)):
            problems.append("control-port-field-missing: the document's %s table has no row for %s,"
                            " which the export declares" % (key, name))
        for name in sorted(set(found) - set(wanted_names)):
            problems.append("control-port-field-extra: the document's %s table has a row for %s,"
                            " which the export does not declare" % (key, name))
        if set(found) == set(wanted_names) and list(found) != wanted_names:
            problems.append("control-port-field-order: the document's %s table lists %r and the export"
                            " declares them %r" % (key, list(found), wanted_names))
        for name, required, meaning in wanted:
            if name not in found:
                continue
            if found[name] != (required, meaning):
                problems.append("control-port-field-drift: %s of %s is documented as (required, what"
                                " it means) = %r, the export declares %r"
                                % (name, key, found[name], (required, meaning)))
    return problems


def _number_problems(payload, text):
    wanted = control_port_numbers(payload)
    if not wanted:
        return ["control-port-numbers: the export reports no limit and no constant at all, so the"
                " document can only list nothing"]
    found = number_rows(text)
    problems = []
    if found is None:
        problems.append("control-port-numbers: the document has no numbers table (%r)"
                        % NUMBER_TABLE_HEADER)
    else:
        for name in sorted(set(wanted) - set(found)):
            problems.append("control-port-number-missing: the document's numbers table has no row for"
                            " %s, which the export reports" % name)
        for name in sorted(set(found) - set(wanted)):
            problems.append("control-port-number-extra: the document's numbers table has a row for %s,"
                            " which the export does not report" % name)
        for name in sorted(set(wanted) & set(found)):
            if str(found[name]) != wanted[name]:
                problems.append("control-port-number-drift: %s is documented as %r, the export reports"
                                " %r" % (name, str(found[name]), wanted[name]))
    #   A fenced block is the prose's own: a listing shows a port a host happened to get, a byte count it
    #   reads, a limit it divides - numbers the export cannot report because they are an example's. Every
    #   number in the sentences and in the tables still has to be one the export reports.
    inside = prose_forms.fenced_lines(text.splitlines())
    allowed = set(DIGITS.findall(json.dumps(payload)))
    for number, line in enumerate(text.splitlines(), 1):
        if inside[number - 1]:
            continue
        for written in sorted(set(DIGITS.findall(line)) - allowed):
            problems.append("control-port-number-not-declared: line %d of the document carries the number %s,"
                            " which the machine-readable export does not report anywhere (a number the prose"
                            " writes of its own belongs in a fenced block)" % (number, written))
    return problems


def _section_body_problems(text):
    lines = str(text).splitlines()
    problems = []
    for at, line in enumerate(lines):
        if not line.startswith(GROUP_PREFIX):
            continue
        body = []
        for after in lines[at + 1:]:
            if after.startswith(GROUP_PREFIX):
                break
            body.append(after)
        if not any(one.strip() for one in body):
            problems.append("control-port-section-body: the document's section %r has nothing under it; a"
                            " heading with no sentence beside it names a part of this port a reader cannot use"
                            % line)
    return problems


def _code_block_problems(text):
    lines = str(text).splitlines()
    problems = []
    blocks = 0
    filled = 0
    opened = False
    for line in lines:
        if line.strip().startswith(prose_forms.FENCE):
            if opened:
                blocks += 1
                if filled == 0:
                    problems.append("control-port-code-block: fenced block %d of the document has nothing in it"
                                    % blocks)
                filled = 0
                opened = False
            else:
                opened = True
            continue
        if opened and line.strip():
            filled += 1
    if blocks == 0:
        problems.append("control-port-code-block: the document carries no fenced block at all, and this is the"
                        " document a client is written from: the shape of a request, of an answer and of a"
                        " connection are bytes, and words alone do not give them")
    return problems


def the_two_promises(text):
    """钉住两条约束：run_script 由宿主线程服务，kill 由端口线程立即回答。"""
    problems = []
    sections = request_sections(text)
    if sections is None:
        return ["control-port-request-answered-by: the document has no %r section at all, so neither the"
                " script path nor the request that stops a run is rendered anywhere"
                % SECTION_THE_TWO_REQUESTS]
    found = {section["request"]: section for section in sections}
    section = found.get(SCRIPT_PATH)
    if section is None:
        problems.append("control-port-script-path: the document has no section for the request %s, which"
                        " runs Python in this host's session - and a host with no window serves it too"
                        % SCRIPT_PATH)
    elif section["answered_by"] != REQUEST_ANSWERED_BY_HOST:
        problems.append("control-port-script-path: %s is documented as answered by %r, and it has to be"
                        " %r: it runs Python in this host's session, one request at a time"
                        % (SCRIPT_PATH, section["answered_by"], REQUEST_ANSWERED_BY_HOST))
    section = found.get(THE_ONE_REQUEST_THAT_STOPS_A_RUN)
    if section is None:
        problems.append("control-port-the-one-cancel: the document has no section for the request %s,"
                        " which is the one request that stops work already running"
                        % THE_ONE_REQUEST_THAT_STOPS_A_RUN)
    elif section["answered_by"] != REQUEST_ANSWERED_BY_WIRE:
        problems.append("control-port-the-one-cancel: %s is documented as answered by %r, and it has to"
                        " be %r: it is the one request that stops work already running, so it answers"
                        " while the host's thread is stuck inside it"
                        % (THE_ONE_REQUEST_THAT_STOPS_A_RUN, section["answered_by"],
                           REQUEST_ANSWERED_BY_WIRE))
    return problems


def control_port_doc_problems(payload, text, prose=None):
    lines = prose_lines() if prose is None else [str(line) for line in prose]
    problems = []
    problems += _skeleton_problems(lines, text)
    problems += _marker_problems(lines)
    problems += _prose_fence_problems(lines)
    problems += prose_number_problems(lines)
    problems += _prose_table_problems(lines)
    problems += _prose_name_problems(lines, payload)
    problems += _prose_marker_problems(lines, payload)
    problems += _request_problems(payload, text)
    problems += _field_table_problems(payload, text)
    problems += _number_problems(payload, text)
    problems += _section_body_problems(text)
    problems += _code_block_problems(text)
    problems += the_two_promises(text)
    return problems


if __name__ == "__main__":
    import sys

    payload = json.load(io.open(sys.argv[1], encoding="utf-8"))
    sys.stdout.write(control_port_doc_text(payload))
