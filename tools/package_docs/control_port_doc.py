#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""包内控制端口文档的渲染。

用法：

    text = control_port_doc_text(payload)
"""

import io
import json
import os
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.package_docs import package_names
from tools.package_docs import prose_forms


CONTROL_PORT_DOC_DIR = "docs"
CONTROL_PORT_DOC_NAME = "CONTROL-PORT.md"
CONTROL_PORT_DOC_PATH = "%s/%s" % (CONTROL_PORT_DOC_DIR, CONTROL_PORT_DOC_NAME)

GENERATED_CONTROL_PORT_DOC = "control-port"

VARIANT_PORTABLE = "portable"
VARIANT_MINIMAL = "minimal"

PROSE_NAME = "control_port_prose.md"
PROSE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), PROSE_NAME)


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

def _cell(text):
    return (str(text).replace(chr(92) + chr(92), chr(92) * 4).replace("|", chr(92) + "|")
            .replace(chr(13) + chr(10), " ").replace(chr(10), " ").replace(chr(13), " "))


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


def doc_lines(payload, prose=None, variant=VARIANT_PORTABLE):
    lines = prose_lines() if prose is None else [str(line) for line in prose]
    lines = prose_forms.select_variant(lines, variant)
    out = []
    for line in lines:
        if is_marker(line):
            out += _marker_lines(payload, marker_name(line))
        else:
            out.append(package_names.fill_names(prose_forms.expand_inline(payload, line)))
    while out and not out[-1].strip():
        out.pop()
    return out


def control_port_doc_text(payload, prose=None, variant=VARIANT_PORTABLE):
    return chr(10).join(doc_lines(payload, prose, variant)) + chr(10)


if __name__ == "__main__":
    import sys

    payload = json.load(io.open(sys.argv[1], encoding="utf-8"))
    sys.stdout.write(control_port_doc_text(payload))
