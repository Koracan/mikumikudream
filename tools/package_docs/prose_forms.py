#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""三份散文源共用的结构判据与行内注入（一处实现）。"""

import re


MARKER_PREFIX = "{{"
MARKER_SUFFIX = "}}"
INLINE_SEPARATOR = ":"
FENCE = "```"
GROUP_PREFIX = "## "

BLOCK_SHAPE = MARKER_PREFIX + "<name>" + MARKER_SUFFIX
INLINE_SHAPE = MARKER_PREFIX + "<kind>" + INLINE_SEPARATOR + "<key>" + MARKER_SUFFIX

DIGITS = re.compile(r"[0-9]+")
LETTERS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
BACKTICKED = re.compile("`([^`]*)`")
MARKER_SPAN = re.compile(re.escape(MARKER_PREFIX) + "[^{}]*" + re.escape(MARKER_SUFFIX))


def _lines(prose):
    return [str(line) for line in prose]


def _unmarked(text):
    return MARKER_SPAN.sub("", str(text))


def is_inline_marker(text):
    stripped = str(text).strip()
    if not (stripped.startswith(MARKER_PREFIX) and stripped.endswith(MARKER_SUFFIX)):
        return False
    return INLINE_SEPARATOR in stripped[len(MARKER_PREFIX):-len(MARKER_SUFFIX)]


def is_block_marker(line):
    stripped = str(line).strip()
    return (stripped.startswith(MARKER_PREFIX) and stripped.endswith(MARKER_SUFFIX)
            and not is_inline_marker(stripped))


def block_marker_name(line):
    stripped = str(line).strip()
    return stripped[len(MARKER_PREFIX):-len(MARKER_SUFFIX)].strip()


def inline_parts(text):
    stripped = str(text).strip()
    body = stripped[len(MARKER_PREFIX):-len(MARKER_SUFFIX)]
    kind, _separator, key = body.partition(INLINE_SEPARATOR)
    return kind.strip(), key.strip()


def fenced_lines(prose):
    """散文源每行是否在围栏块内（围栏两行不算）；数字与名字判据共用这一处。"""
    inside = []
    opened = False
    for line in _lines(prose):
        stripped = line.strip()
        if not opened:
            if stripped.startswith(FENCE):
                opened = True
            inside.append(False)
            continue
        if stripped == FENCE:
            opened = False
            inside.append(False)
            continue
        inside.append(True)
    return inside


def skeleton_problems(sections, prose, label, text=None):
    wanted = [str(section) for section in sections]
    problems = []
    source = [line for line in _lines(prose) if line.startswith(GROUP_PREFIX)]
    if source != wanted:
        problems.append("%s-skeleton: the prose source's sections are %r, they have to be the same %d in"
                        " the same order: %r" % (label, source, len(wanted), wanted))
    if text is not None:
        found = [line for line in str(text).splitlines() if line.startswith(GROUP_PREFIX)]
        if found != wanted:
            problems.append("%s-skeleton: the document's sections are %r, this document has exactly %d"
                            " of them in this order: %r" % (label, found, len(wanted), wanted))
    return problems


def prose_fence_problems(prose, label):
    problems = []
    opened_at = None
    for number, line in enumerate(_lines(prose), 1):
        if not str(line).strip().startswith(FENCE):
            continue
        opened_at = None if opened_at is not None else number
    if opened_at is not None:
        problems.append("%s-prose-fence: line %d of the prose source opens a fenced block that is never"
                        " closed; the rest of the file would then be exempt from the number and the name"
                        " criteria, and that exemption belongs to the block alone" % (label, opened_at))
    return problems


def numbers_not_part_of_a_name(text):
    """两侧粘着字母的数字串是名字的一部分（带版本号的产品名、i18n 这类），不是散文自己写的数。"""
    written = str(text)
    found = []
    for match in DIGITS.finditer(written):
        before = written[match.start() - 1:match.start()]
        after = written[match.end():match.end() + 1]
        if (before and before in LETTERS) or (after and after in LETTERS):
            continue
        found.append(match.group(0))
    return found


def prose_number_problems(prose, label):
    problems = []
    inside = fenced_lines(prose)
    for number, line in enumerate(_lines(prose), 1):
        if inside[number - 1]:
            continue
        found = numbers_not_part_of_a_name(_unmarked(line))
        if found:
            problems.append("%s-prose-number: line %d of the prose source carries the number %s; every"
                            " number this document shows is rendered from the machine-readable export,"
                            " not written in the prose: %r"
                            % (label, number, ", ".join(found), line.strip()[:80]))
    return problems


def prose_table_problems(prose, label, headers):
    problems = []
    for number, line in enumerate(_lines(prose), 1):
        stripped = line.strip()
        if stripped.startswith("|"):
            problems.append("%s-prose-table: line %d of the prose source is a table row (%r): the tables"
                            " live in the export and are rendered into the document"
                            % (label, number, stripped[:60]))
        elif stripped in headers:
            problems.append("%s-prose-table: line %d of the prose source repeats the table header %r:"
                            " that table belongs to the export" % (label, number, stripped))
    return problems


def export_names(payload):
    payload = payload if isinstance(payload, dict) else {}
    names = set()

    def add(row, field):
        if isinstance(row, dict):
            names.add(str(row.get(field, "")))

    for entry in payload.get("operators") or []:
        if not isinstance(entry, dict):
            continue
        names.add(str(entry.get("name", "")))
        for param in entry.get("params") or []:
            if not isinstance(param, dict):
                continue
            name = str(param.get("name", ""))
            names.add(name)
            names.add("--" + name)
            for value in param.get("values") or []:
                names.add(str(value))
    block = payload.get("python_module")
    if isinstance(block, dict):
        names.add(str(block.get("name", "")))
        for entry in block.get("entries") or []:
            add(entry, "name")
        for row in block.get("refusals") or []:
            add(row, "exception")
    block = payload.get("control_port")
    if isinstance(block, dict):
        for row in block.get("requests") or []:
            add(row, "type")
            if isinstance(row, dict):
                for name in (row.get("required") or []) + (row.get("optional") or []):
                    names.add(str(name))
        for row in block.get("ops") or []:
            add(row, "op")
        for row in block.get("blocks") or []:
            add(row, "name")
        for key, table in block.items():
            if not key.endswith("_fields") or not isinstance(table, list):
                continue
            for field in table:
                add(field, "name")
        for key in ("max_clients", "poll_interval_ms"):
            names.add(key)
    names.discard("")
    return names


def prose_name_problems(prose, payload, label):
    names = export_names(payload)
    problems = []
    inside = fenced_lines(prose)
    for number, line in enumerate(_lines(prose), 1):
        if inside[number - 1]:
            continue
        for token in BACKTICKED.findall(line):
            written = _unmarked(token).strip()
            if written and written in names:
                problems.append("%s-prose-name: line %d of the prose source names %s in backticks;"
                                " every name this document shows is rendered from the machine-readable"
                                " export, so a name goes in as a marker (%s or %s): %r"
                                % (label, number, written, BLOCK_SHAPE, INLINE_SHAPE, line.strip()[:80]))
    return problems


INLINE_KIND_MODULE = "module"
INLINE_KIND_MODULE_ENTRY = "module_entry"
INLINE_KIND_OPERATOR = "operator"
INLINE_KIND_PARAMETER = "parameter"
INLINE_KIND_VALUE = "value"
INLINE_KIND_OP = "op"
INLINE_KIND_REQUEST_FIELD = "request_field"
INLINE_KIND_FIELD = "field"
INLINE_KIND_EXIT_CODE = "exit_code"


def _module_blocks(payload):
    payload = payload if isinstance(payload, dict) else {}
    return [block for block in (payload.get("python_module"),) if isinstance(block, dict)]


def _rows(rows):
    return [row for row in rows or [] if isinstance(row, dict)]


def _operator_rows(payload):
    payload = payload if isinstance(payload, dict) else {}
    return _rows(payload.get("operators"))


def _control_port_block(payload):
    payload = payload if isinstance(payload, dict) else {}
    block = payload.get("control_port")
    return block if isinstance(block, dict) else {}


def _named(rows, key):
    for row in rows:
        name = str(row.get("name", ""))
        if name == key:
            return name
    return None


def _inline_module(payload, key):
    for block in _module_blocks(payload):
        if str(block.get("name", "")) == key:
            return str(block.get("name", ""))
    return None


def _inline_module_entry(payload, key):
    for block in _module_blocks(payload):
        found = _named(_rows(block.get("entries")), key)
        if found is not None:
            return found
    return None


def _inline_operator(payload, key):
    return _named(_operator_rows(payload), key)


def _inline_parameter(payload, key):
    for row in _operator_rows(payload):
        found = _named(_rows(row.get("params")), key)
        if found is not None:
            return "--" + found
    return None


def _inline_value(payload, key):
    for row in _operator_rows(payload):
        for param in _rows(row.get("params")):
            for value in param.get("values") or []:
                if str(value) == key:
                    return str(value)
    return None


def _inline_op(payload, key):
    block = _control_port_block(payload)
    for row in _rows(block.get("requests")):
        if str(row.get("type", "")) == key:
            return str(row.get("type", ""))
    for row in _rows(block.get("ops")):
        if str(row.get("op", "")) == key:
            return str(row.get("op", ""))
    for row in _rows(block.get("blocks")):
        if str(row.get("name", "")) == key:
            return str(row.get("name", ""))
    return None


def _inline_request_field(payload, key):
    block = _control_port_block(payload)
    for row in _rows(block.get("requests")):
        named = [str(item) for item in (row.get("required") or []) + (row.get("optional") or [])]
        if key in named:
            return key
    return None


def _inline_field(payload, key):
    block = _control_port_block(payload)
    for name, table in block.items():
        if not name.endswith("_fields") or not isinstance(table, list):
            continue
        found = _named(_rows(table), key)
        if found is not None:
            return found
    return None


def _inline_exit_code(payload, key):
    payload = payload if isinstance(payload, dict) else {}
    for entry in _rows(payload.get("exit_codes")):
        outcomes = [part.strip() for part in str(entry.get("outcomes", "")).split("|")]
        if key in outcomes:
            return str(entry.get("code", ""))
    return None


INLINE_LOOKUPS = (
    (INLINE_KIND_MODULE, _inline_module, False),
    (INLINE_KIND_MODULE_ENTRY, _inline_module_entry, False),
    (INLINE_KIND_OPERATOR, _inline_operator, False),
    (INLINE_KIND_PARAMETER, _inline_parameter, False),
    (INLINE_KIND_VALUE, _inline_value, False),
    (INLINE_KIND_OP, _inline_op, False),
    (INLINE_KIND_REQUEST_FIELD, _inline_request_field, False),
    (INLINE_KIND_FIELD, _inline_field, False),
    (INLINE_KIND_EXIT_CODE, _inline_exit_code, True),
)


def inline_lookup(payload, kind, key):
    found = inline_lookup_or_none(payload, kind, key)
    if found is None:
        raise ValueError(_unknown_kind_message(kind, key))
    return found


def _unknown_kind_message(kind, key):
    return ("the prose source writes the inline marker %s%s%s%s%s, which this renderer does not know"
            " (it knows: %s)" % (MARKER_PREFIX, kind, INLINE_SEPARATOR, key, MARKER_SUFFIX,
                                 ", ".join(name for name, _lookup, _is_number in INLINE_LOOKUPS)))


def inline_lookup_or_none(payload, kind, key):
    """未知类 -> None；出口缺键 -> (None, 是否数字)；其余 -> (回填文本, 是否数字)。"""
    for known, lookup, is_number in INLINE_LOOKUPS:
        if kind == known:
            return lookup(payload, key), is_number
    return None


def inline_text(payload, kind, key):
    found, is_number = inline_lookup(payload, kind, key)
    if found is not None:
        return found
    if is_number:
        raise ValueError("the prose source writes the inline marker %s%s%s%s%s and the machine-readable"
                         " export reports no %s by that key; a marker that renders a number has nothing"
                         " the prose could carry instead (the prose writes no number of its own), so it"
                         " cannot be rendered"
                         % (MARKER_PREFIX, kind, INLINE_SEPARATOR, key, MARKER_SUFFIX, kind))
    return key


def inline_problems(prose, payload, label):
    problems = []
    for number, line in enumerate(_lines(prose), 1):
        for match in MARKER_SPAN.finditer(line):
            span = match.group(0)
            if not is_inline_marker(span):
                continue
            kind, key = inline_parts(span)
            found = inline_lookup_or_none(payload, kind, key)
            if found is None:
                problems.append("%s-prose-marker: line %d of the prose source: %s"
                                % (label, number, _unknown_kind_message(kind, key)))
                continue
            if found[0] is None:
                problems.append("%s-prose-marker: line %d of the prose source writes the inline marker %s"
                                " and the machine-readable export reports no %s by that key; the sentence"
                                " then shows the name the prose wrote, which this binary does not have: %r"
                                % (label, number, span, kind, line.strip()[:80]))
    return problems


def expand_inline(payload, line):
    text = str(line)
    if MARKER_SPAN.search(text) is None:
        return text
    out = []
    index = 0
    for match in MARKER_SPAN.finditer(text):
        span = match.group(0)
        if not is_inline_marker(span):
            if span == text.strip():
                continue
            raise ValueError("the prose source carries the marker %s in the middle of a line: a marker"
                             " without a %s belongs on a line of its own, and the inline shape is %s"
                             % (span, INLINE_SEPARATOR, INLINE_SHAPE))
        out.append(text[index:match.start()])
        out.append(inline_text(payload, *inline_parts(span)))
        index = match.end()
    out.append(text[index:])
    return "".join(out)
