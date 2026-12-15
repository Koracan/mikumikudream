#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""三份散文源共用的行内注入（一处实现）。"""

import re


MARKER_PREFIX = "{{"
MARKER_SUFFIX = "}}"
INLINE_SEPARATOR = ":"

INLINE_SHAPE = MARKER_PREFIX + "<kind>" + INLINE_SEPARATOR + "<key>" + MARKER_SUFFIX

MARKER_SPAN = re.compile(re.escape(MARKER_PREFIX) + "[^{}]*" + re.escape(MARKER_SUFFIX))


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


INLINE_KIND_MODULE = "module"
INLINE_KIND_MODULE_ENTRY = "module_entry"
INLINE_KIND_OPERATOR = "operator"
INLINE_KIND_PARAMETER = "parameter"
INLINE_KIND_VALUE = "value"
INLINE_KIND_OP = "op"
INLINE_KIND_REQUEST_FIELD = "request_field"
INLINE_KIND_FIELD = "field"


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


INLINE_LOOKUPS = (
    (INLINE_KIND_MODULE, _inline_module, False),
    (INLINE_KIND_MODULE_ENTRY, _inline_module_entry, False),
    (INLINE_KIND_OPERATOR, _inline_operator, False),
    (INLINE_KIND_PARAMETER, _inline_parameter, False),
    (INLINE_KIND_VALUE, _inline_value, False),
    (INLINE_KIND_OP, _inline_op, False),
    (INLINE_KIND_REQUEST_FIELD, _inline_request_field, False),
    (INLINE_KIND_FIELD, _inline_field, False),
)

VARIANT_PORTABLE = "portable"
VARIANT_MINIMAL = "minimal"
VARIANT_MARKERS = (VARIANT_PORTABLE, VARIANT_MINIMAL)
VARIANT_PREFIX = MARKER_PREFIX + "variant:"
VARIANT_END = MARKER_PREFIX + "end" + MARKER_SUFFIX


def select_variant(lines, variant):
    if variant not in VARIANT_MARKERS:
        raise ValueError("unknown prose variant %r (it knows: %s)"
                         % (variant, ", ".join(VARIANT_MARKERS)))
    out = []
    current = None
    for line in lines:
        stripped = str(line).strip()
        if stripped == VARIANT_END:
            current = None
            continue
        if stripped.startswith(VARIANT_PREFIX) and stripped.endswith(MARKER_SUFFIX):
            name = stripped[len(VARIANT_PREFIX):-len(MARKER_SUFFIX)].strip()
            if name not in VARIANT_MARKERS:
                raise ValueError("the prose variant marker %s names %r, which this renderer does not know"
                                 " (it knows: %s)" % (stripped, name,
                                                       ", ".join(VARIANT_MARKERS)))
            current = name
            continue
        if current is None or current == variant:
            out.append(line)
    return out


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
