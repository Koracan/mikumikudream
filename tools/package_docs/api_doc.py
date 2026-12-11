#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""包内 Python API 文档的渲染与判据。

用法：

    text = api_doc_text(payload)
    problems = api_doc_problems(payload, text)
    internal = api_doc_text(payload, keep=is_internal_operator)
"""

import io
import os
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.package_docs import package_names
from tools.package_docs import prose_forms

API_DOC_DIR = "docs"
API_DOC_NAME = "PYTHON-API.md"
API_DOC_PATH = "%s/%s" % (API_DOC_DIR, API_DOC_NAME)

GENERATED_API_JSON_DOC = "api-json"

PROSE_NAME = "api_doc_prose.md"
PROSE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), PROSE_NAME)

API_DOC_ENTRIES_HEADING = "## Calling from Python"
API_DOC_ANSWERS_HEADING = "### When a call is refused"
API_DOC_REFUSALS_HEADING = API_DOC_ANSWERS_HEADING
API_DOC_OPERATORS_HEADING = "## Operators"
API_DOC_MODULE_KEY = "python_module"
API_DOC_ENTRY_NOTE_GROUPS = ((API_DOC_MODULE_KEY, API_DOC_ENTRIES_HEADING),)
API_DOC_MODULE_GROUPS = tuple(group for _key, group in API_DOC_ENTRY_NOTE_GROUPS)
API_DOC_MODULE_OTHER_SECTIONS = (API_DOC_ANSWERS_HEADING,)
API_DOC_GROUP_PREFIX = "## "
API_DOC_SECTION_PREFIX = "### "
#  One section may introduce more than one module entry: the heading, the entries it covers.
API_DOC_ENTRY_SECTIONS = ((API_DOC_SECTION_PREFIX + "How a call is written",
                           ("ops", "undo_group", "callback")),)
API_DOC_VERSION_PREFIX = "- tool version: "
API_DOC_PARAM_HEADER = "| parameter | required | type | values | help |"
API_DOC_PARAM_RULE = "|---|---|---|---|---|"
API_DOC_VALUES_SEPARATOR = ", "
API_DOC_MODULE_HEADER = "| entry | what it does |"
API_DOC_MODULE_RULE = "|---|---|"
API_DOC_REFUSAL_HEADER = "| exception | raised when |"
API_DOC_REFUSAL_RULE = "|---|---|"
API_DOC_NO_PARAMETERS = "(no parameters)"
#  What a call writes: one clause per part of the session its declaration names, so a reader can tell whether the
#  document goes dirty.
API_DOC_WRITES_KEY = "writes"
API_DOC_WRITES_CLAUSES = {"document": "edits the document", "view": "moves the view",
                          "history": "edits the history"}
API_DOC_WRITES_READS = "Reads."
API_DOC_WRITES_JOIN = ", "
API_DOC_WRITES_LAST_JOIN = " and "
#  One parameter declaration read as its Python type: the document renders the export, and the export carries no
#  annotations, so the words are this renderer's own.
API_DOC_PARAM_ANNOTATIONS = {
    "text": "str",
    "texts": "list[str]",
    "groups": "list[list[str]]",
    "integer": "int",
    "number": "float",
    "switch": "bool",
    "integers": "list[int]",
    "numbers": "list[float]",
    "curves": "dict[str, list[float]]",
    "poses": "list[dict[str, list[float]]]",
}
#  What the answer carries: a Python dict of key to type, so the shape is read with the same rules the call is
#  written by.
API_DOC_ANSWER_KEY = "data"
API_DOC_ANSWER_TYPES = {"object": "dict", "list": "list", "string": "str", "int": "int",
                        "number": "float", "bool": "bool", "null": "None"}
API_DOC_ANSWER_OBJECT_OPEN = chr(123)
API_DOC_ANSWER_OBJECT_CLOSE = chr(125)
API_DOC_ANSWER_LIST_OPEN = "list["
API_DOC_ANSWER_LIST_CLOSE = "]"
API_DOC_ANSWER_QUOTE = chr(34)
API_DOC_ANSWER_KEY_MARK = ": "
API_DOC_ANSWER_SEPARATOR = ", "
#  A cell that declares no fixed keys is a dict whose keys the run decides.
API_DOC_ANSWER_OPEN_KEYS = "dict"
#  The prose is the part a person reads in one sitting: everything one operator does is rendered under the
#  operators heading, so the hand-written half stays short enough to be read whole.
API_DOC_PROSE_MAX_LINES = 60
API_DOC_CODE_FENCE = "```"
API_DOC_CODE_FENCE_LANG = API_DOC_CODE_FENCE + "python"


MARKER_PREFIX = prose_forms.MARKER_PREFIX
MARKER_SUFFIX = prose_forms.MARKER_SUFFIX
MARKER_VERSION = "version"
MARKER_SCHEMA = "schema"
MARKER_MODULE_ENTRIES = "module_entries"
MARKER_MODULE_REFUSALS = "module_refusals"
MARKER_OPERATORS = "operators"
MARKERS = (MARKER_VERSION, MARKER_SCHEMA, MARKER_MODULE_ENTRIES, MARKER_MODULE_REFUSALS,
           MARKER_OPERATORS)

API_DOC_SCHEMA_PREFIX = "- machine-readable exit schema: "

HELD_PREFIX = "<!--"
HELD_SUFFIX = "-->"
HELD_KEY_SEPARATOR = ": "
HELD_SKILL_PREFIX = "skill/"
HELD_OPEN_VALUES_KEY = "values/open"


def prose_lines():
    try:
        with io.open(PROSE_PATH, encoding="utf-8", newline="") as handle:
            body = handle.read()
    except OSError as exc:
        raise ValueError("the prose source of the Python API document is not there (%s): %s"
                         % (PROSE_PATH, exc))
    return body.splitlines()


def is_marker(line):
    return prose_forms.is_block_marker(line)


def marker_name(line):
    return prose_forms.block_marker_name(line)


def is_held(line):
    stripped = str(line).strip()
    return stripped.startswith(HELD_PREFIX) and stripped.endswith(HELD_SUFFIX)


def held_key(line):
    body = str(line).strip()[len(HELD_PREFIX):-len(HELD_SUFFIX)].strip()
    return body.split(HELD_KEY_SEPARATOR, 1)[0].strip()


def held_text(line):
    body = str(line).strip()[len(HELD_PREFIX):-len(HELD_SUFFIX)].strip()
    if HELD_KEY_SEPARATOR not in body:
        return ""
    return body.split(HELD_KEY_SEPARATOR, 1)[1].strip()


def held_lines(prose=None):
    lines = prose_lines() if prose is None else [str(line) for line in prose]
    return [(held_key(line), held_text(line)) for line in lines if is_held(line)]


def held_sentence(key, prose=None):
    found = held_lines(prose)
    for known, text in found:
        if known == key:
            return text
    raise ValueError("the prose source of the Python API document holds no sentence under %r (it"
                     " holds: %s)" % (key, ", ".join(name for name, _text in found)))


def open_values_sentence(prose=None):
    return held_sentence(HELD_OPEN_VALUES_KEY, prose)


def declared_values(param):
    return [str(value) for value in ((param or {}).get("values") or [])]


def param_annotation(param):
    type_name = str((param or {}).get("type", ""))
    annotation = API_DOC_PARAM_ANNOTATIONS.get(type_name)
    if annotation is None:
        raise ValueError("the export reports the parameter type %r and this renderer has no Python"
                         " annotation for it (API_DOC_PARAM_ANNOTATIONS knows: %s)"
                         % (type_name, ", ".join(sorted(API_DOC_PARAM_ANNOTATIONS))))
    return annotation


def param_values_cell(param, prose=None):
    values = declared_values(param)
    if values:
        return API_DOC_VALUES_SEPARATOR.join(values)
    return open_values_sentence(prose)


def values_cell_names(cell):
    text = str(cell or "").strip()
    if not text:
        return []
    return [name.strip() for name in text.split(API_DOC_VALUES_SEPARATOR)]


def entry_section_heading(name):
    for heading, entries in API_DOC_ENTRY_SECTIONS:
        if name in entries:
            return heading
    return API_DOC_SECTION_PREFIX + name


def entry_section_name(name):
    return entry_section_heading(name)[len(API_DOC_SECTION_PREFIX):]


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


def _row(cells):
    return "| " + " | ".join(_cell(cell) for cell in cells) + " |"


def _table(header, rule, rows):
    return [header, rule] + [_row(row) for row in rows]


def _module_rows(block):
    return [(entry.get("name", ""), entry.get("summary", ""))
            for entry in (block.get("entries") or [])]


def _refusal_rows(module_name, block):
    return [(module_name + "." + str(row.get("exception", "")), row.get("when", ""))
            for row in (block.get("refusals") or [])]


def is_visible_operator(entry):
    return bool((entry or {}).get("visible"))


def is_internal_operator(entry):
    return not is_visible_operator(entry)


OPERATOR_HALF_VISIBLE = "visible"
OPERATOR_HALF_INTERNAL = "internal"
OPERATOR_HALF_KEEP = {OPERATOR_HALF_VISIBLE: is_visible_operator,
                      OPERATOR_HALF_INTERNAL: is_internal_operator}


def operators_where(payload, keep):
    return [entry for entry in ((payload or {}).get("operators") or []) if keep(entry)]


def visible_operators(payload):
    return operators_where(payload, is_visible_operator)


def internal_operators(payload):
    return operators_where(payload, is_internal_operator)


def _marker_lines(payload, name, prose=None, keep=None):
    module = payload.get(API_DOC_MODULE_KEY) or {}
    if name == MARKER_VERSION:
        return [API_DOC_VERSION_PREFIX + str(payload.get("version") or "")]
    if name == MARKER_SCHEMA:
        return [API_DOC_SCHEMA_PREFIX + "%s" % payload.get("schema", "")]
    if name == MARKER_MODULE_ENTRIES:
        return _table(API_DOC_MODULE_HEADER, API_DOC_MODULE_RULE, _module_rows(module))
    if name == MARKER_MODULE_REFUSALS:
        return _table(API_DOC_REFUSAL_HEADER, API_DOC_REFUSAL_RULE,
                      _refusal_rows(str(module.get("name") or ""), module))
    if name == MARKER_OPERATORS:
        return _operator_section_lines(payload, prose, keep)
    raise ValueError("the prose source of the Python API document carries the marker %s%s%s, which"
                     " this renderer does not know (it knows: %s)"
                     % (MARKER_PREFIX, name, MARKER_SUFFIX, ", ".join(MARKERS)))


def writes_sentence(entry):
    name = str((entry or {}).get("name", ""))
    if API_DOC_WRITES_KEY not in (entry or {}):
        raise ValueError("the machine-readable export reports no %s cell for the operator %s: that line"
                         " says what one call writes, and the cell is the only source of it"
                         % (API_DOC_WRITES_KEY, name))
    clauses = []
    for part in (entry.get(API_DOC_WRITES_KEY) or []):
        clause = API_DOC_WRITES_CLAUSES.get(str(part))
        if clause is None:
            raise ValueError("the export reports the write %r of %s and this renderer has no clause for it"
                             " (it knows: %s)" % (part, name,
                                                  ", ".join(sorted(API_DOC_WRITES_CLAUSES))))
        clauses.append(clause)
    if not clauses:
        return API_DOC_WRITES_READS
    head = API_DOC_WRITES_JOIN.join(clauses[:-1])
    written = clauses[-1] if not head else head + API_DOC_WRITES_LAST_JOIN + clauses[-1]
    return written.capitalize() + "."


def answer_shape(entry):
    name = str((entry or {}).get("name", ""))
    if API_DOC_ANSWER_KEY not in (entry or {}):
        raise ValueError("the machine-readable export reports no %s cell for the operator %s: that line"
                         " says what the answer carries, and the cell is the only source of it"
                         % (API_DOC_ANSWER_KEY, name))
    cell = entry.get(API_DOC_ANSWER_KEY) or {}
    if str(cell.get("shapeless") or ""):
        return API_DOC_ANSWER_OPEN_KEYS
    return _answer_fields_text(cell.get("fields") or [])


def _answer_fields_text(fields):
    written = [_answer_field_text(field) for field in fields]
    return (API_DOC_ANSWER_OBJECT_OPEN + API_DOC_ANSWER_SEPARATOR.join(written)
            + API_DOC_ANSWER_OBJECT_CLOSE)


def _answer_field_text(field):
    return (API_DOC_ANSWER_QUOTE + str((field or {}).get("name", "")) + API_DOC_ANSWER_QUOTE
            + API_DOC_ANSWER_KEY_MARK + _answer_type_text(field))


def _answer_type_text(field):
    kind = str((field or {}).get("type", ""))
    inner = (field or {}).get("fields") or []
    if kind == "object" and inner:
        return _answer_fields_text(inner)
    if kind == "list" and inner:
        return API_DOC_ANSWER_LIST_OPEN + _answer_fields_text(inner) + API_DOC_ANSWER_LIST_CLOSE
    written = API_DOC_ANSWER_TYPES.get(kind)
    if written is None:
        raise ValueError("the export reports the answer type %r of one field and this renderer has no"
                         " Python type for it (it knows: %s)"
                         % (kind, ", ".join("%s -> %s" % pair for pair in sorted(API_DOC_ANSWER_TYPES.items()))))
    return written


def _operator_section_lines(payload, prose=None, keep=None):
    out = []
    for entry in operators_where(payload, keep or is_visible_operator):
        out.append("")
        out.append(API_DOC_SECTION_PREFIX + str(entry.get("name", "")))
        out.append("")
        out.append(str(entry.get("summary", "")))
        out.append("")
        params = entry.get("params") or []
        if params:
            out += _table(API_DOC_PARAM_HEADER, API_DOC_PARAM_RULE,
                          [(str(param.get("name", "")),
                            "yes" if param.get("required") else "no",
                            param_annotation(param),
                            param_values_cell(param, prose),
                            param.get("help", ""))
                           for param in params])
        else:
            out.append(API_DOC_NO_PARAMETERS)
        out.append("")
        out.append(writes_sentence(entry))
        out.append(answer_shape(entry))
    return out


def _expand(payload, lines, prose, keep=None):
    out = []
    index = 0
    while index < len(lines):
        line = lines[index]
        if is_held(line):
            index += 1
            continue
        if not is_marker(line):
            out.append(package_names.fill_names(prose_forms.expand_inline(payload, line)))
            index += 1
            continue
        out += _marker_lines(payload, marker_name(line), prose, keep)
        index += 1
    return out


def doc_lines(payload, prose=None, keep=None):
    lines = prose_lines() if prose is None else [str(line) for line in prose]
    out = _expand(payload, lines, lines, keep)
    while out and out[-1] == "":
        out.pop()
    return out


def api_doc_text(payload, prose=None, keep=None):
    return chr(10).join(doc_lines(payload, prose, keep)) + chr(10)


TABLE_HEADERS = (API_DOC_PARAM_HEADER, API_DOC_PARAM_RULE, API_DOC_MODULE_HEADER,
                 API_DOC_MODULE_RULE, API_DOC_REFUSAL_HEADER, API_DOC_REFUSAL_RULE)


def _split_row(line):
    cells = []
    current = []
    escaped = False
    for character in line.strip().strip('|'):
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


def _is_rule_row(cells):
    return bool(cells) and all(cell and set(cell) <= {"-"} for cell in cells)


def _rows_of(lines):
    rows = []
    for line in lines:
        stripped = line.strip()
        if not stripped.startswith("|") or stripped in TABLE_HEADERS:
            continue
        cells = _split_row(stripped)
        if _is_rule_row(cells):
            continue
        rows.append([_uncell(cell) for cell in cells])
    return rows


def _table_after(text, heading):
    lines = text.splitlines()
    try:
        start = lines.index(heading)
    except ValueError:
        return None
    rows = []
    for line in lines[start + 1:]:
        stripped = line.strip()
        if stripped.startswith("## "):
            break
        rows.extend(_rows_of([line]))
    return rows


def _group_lines(text, heading):
    lines = text.splitlines()
    if heading not in lines:
        return None
    out = []
    for line in lines[lines.index(heading) + 1:]:
        if line.startswith(API_DOC_GROUP_PREFIX):
            break
        out.append(line)
    return out


def _fenced_examples(block):
    blocks = []
    current = None
    for line in block:
        stripped = line.strip()
        if current is None:
            if stripped.startswith(API_DOC_CODE_FENCE):
                current = []
            continue
        if stripped == API_DOC_CODE_FENCE:
            blocks.append(current)
            current = None
            continue
        current.append(line)
    return blocks


def _fenced_example(block):
    blocks = _fenced_examples(block)
    return blocks[0] if blocks else None


def api_doc_module_example(text):
    block = _group_lines(text, API_DOC_ENTRIES_HEADING)
    return None if block is None else _fenced_example(block)


def api_doc_sections(text):
    sections = {}
    state = {"name": None, "block": []}

    def flush():
        name = state["name"]
        if name is None:
            return
        prose = [line.strip() for line in state["block"]
                 if line.strip() and not line.strip().startswith("|")
                 and line.strip() != API_DOC_NO_PARAMETERS]
        params = {}
        for cells in _rows_of(state["block"]):
            if len(cells) >= 4:
                params[cells[0]] = (cells[1], cells[2], cells[3] if len(cells) >= 5 else "")
        sections[name] = {"summary": prose[0] if prose else "",
                          "writes": prose[1] if len(prose) > 1 else None,
                          "answer": prose[2] if len(prose) > 2 else None,
                          "params": params}

    in_operators = False
    for line in text.splitlines():
        if not in_operators:
            if line == API_DOC_OPERATORS_HEADING:
                in_operators = True
            continue
        if line.startswith(API_DOC_SECTION_PREFIX):
            flush()
            state = {"name": line[len(API_DOC_SECTION_PREFIX):].strip(), "block": []}
            continue
        if state["name"] is not None:
            state["block"].append(line)
    flush()
    return sections


def _prose_problems(prose, payload):
    problems = prose_forms.prose_fence_problems(prose, "api-doc")
    problems += prose_forms.prose_number_problems(prose, "api-doc")
    problems += prose_forms.prose_table_problems(prose, "api-doc", TABLE_HEADERS)
    problems += prose_forms.prose_name_problems(prose, payload, "api-doc")
    problems += prose_forms.inline_problems(prose, payload, "api-doc")
    if len(prose) > API_DOC_PROSE_MAX_LINES:
        problems.append("api-doc-prose-length: the prose source carries %d lines and the hand-written"
                        " half is meant to be read in one sitting, so it stays within %d: what one"
                        " operator does belongs in its own rendered section"
                        % (len(prose), API_DOC_PROSE_MAX_LINES))
    return problems


def version_problems(payload, text):
    version = str(payload.get("version") or "")
    if not version:
        return ["version-missing: the exit reports no version, so the document cannot carry one"]
    found = text.count(version)
    if found == 1:
        return []
    return ["version-literal: the document carries the tool version %r %d times, expected exactly 1"
            " (the only one is the one the exit reports)" % (version, found)]


def _module_problems(payload, text):
    module = payload.get(API_DOC_MODULE_KEY) or {}
    name = str(module.get("name") or "")
    problems = []
    rows = _table_after(text, API_DOC_ENTRIES_HEADING) or []
    for entry in (module.get("entries") or []):
        want = str(entry.get("name", ""))
        seen = [row for row in rows if row and row[0] == want]
        if not seen:
            problems.append("entry-missing: the document does not document the module entry %s,"
                             " expected one row in %r" % (want, API_DOC_MODULE_HEADER))
    rows = _table_after(text, API_DOC_REFUSALS_HEADING) or []
    for refusal in (module.get("refusals") or []):
        want = name + "." + str(refusal.get("exception", ""))
        seen = [row for row in rows if row and row[0] == want]
        if not seen:
            problems.append("refusal-missing: the document does not document the refusal %s,"
                             " expected one row in %r" % (want, API_DOC_REFUSAL_HEADER))
            continue
        row = seen[0]
        got = row[1] if len(row) > 1 else ""
        expected = str(refusal.get("when", ""))
        if got != expected:
            problems.append("refusal-when: %s is documented as raised when %r, expected %r"
                             % (want, got, expected))
    return problems


def api_doc_entry_sections(text):
    sections = {}
    group = ""
    heading = None
    block = []

    def flush():
        if heading is None:
            return
        blocks = _fenced_examples(block)
        prose = []
        inside = False
        for line in block:
            stripped = line.strip()
            if not inside and stripped.startswith(API_DOC_CODE_FENCE):
                inside = True
                continue
            if inside and stripped == API_DOC_CODE_FENCE:
                inside = False
                continue
            if not inside and stripped:
                prose.append(stripped)
        sections[heading] = {
            "group": group,
            "prose": " ".join(prose),
            "example": blocks[0] if blocks else None}

    for line in text.splitlines():
        if line.startswith(API_DOC_GROUP_PREFIX):
            flush()
            group = line.strip()
            heading, block = None, []
            continue
        if line.startswith(API_DOC_SECTION_PREFIX):
            flush()
            name = line[len(API_DOC_SECTION_PREFIX):].strip()
            heading = (name if group in API_DOC_MODULE_GROUPS
                       and line.strip() not in API_DOC_MODULE_OTHER_SECTIONS else None)
            block = []
            continue
        if heading is not None:
            block.append(line)
    flush()
    return sections


def prose_entry_notes(prose=None):
    lines = prose_lines() if prose is None else [str(line) for line in prose]
    found = []
    group = ""
    for line in lines:
        if line.startswith(API_DOC_GROUP_PREFIX):
            group = line.strip()
            continue
        if line.startswith(API_DOC_SECTION_PREFIX):
            if line.strip() in API_DOC_MODULE_OTHER_SECTIONS:
                continue
            found.append((group, line.strip()[len(API_DOC_SECTION_PREFIX):].strip()))
            continue
        if is_held(line):
            key = held_key(line)
            if key.startswith(HELD_SKILL_PREFIX):
                found.append((group, key[len(HELD_SKILL_PREFIX):]))
    return found


def _entry_note_problems(payload, text, prose=None):
    sections = api_doc_entry_sections(text)
    notes = prose_entry_notes(prose)
    wanted = {}
    problems = []
    for key, group in API_DOC_ENTRY_NOTE_GROUPS:
        block = payload.get(key) if isinstance(payload, dict) else None
        if not isinstance(block, dict):
            continue
        entries = [str(entry.get("name", "")) for entry in (block.get("entries") or [])]
        for name in entries:
            wanted[name] = group
        introduced = set(entry_section_name(name) for name in entries)
        for name in sorted(set(entry for known_group, entry in notes if known_group == group)
                           - introduced):
            problems.append("entry-note-stale: the prose source holds an introduction for %r and the"
                            " module block %r of this exit does not report that entry"
                            % (name, key))
    checked = set()
    for name in sorted(wanted):
        section_name = entry_section_name(name)
        if section_name not in sections:
            problems.append("entry-note-missing: the document has no introduction for the module entry"
                            " %s (this exit reports it, so it takes one %s%s section under %r)"
                            % (name, API_DOC_SECTION_PREFIX, section_name, wanted[name]))
            continue
        if section_name in checked:
            continue
        checked.add(section_name)
        section = sections[section_name]
        if section["group"] != wanted[name]:
            problems.append("entry-note-group: the introduction of the entry %s sits under %r, expected"
                            " it under %r" % (name, section["group"], wanted[name]))
        if not section["prose"]:
            problems.append("entry-note-prose: the introduction of the entry %s carries no prose (a"
                            " heading and an example do not say how it is called)" % name)
        if section["example"] is None:
            problems.append("entry-note-example: the introduction of the entry %s carries no fenced"
                            " example (each of them shows a call that really runs)" % name)
    for name in sorted(set(sections) - set(entry_section_name(one) for one in wanted)):
        problems.append("entry-note-extra: the document introduces the entry %s and no module block of"
                        " this exit reports that name" % name)
    return problems


def _param_values_problems(op_name, param_name, declared, expected, cell):
    got = str(cell or "")
    expected = str(expected)
    if got == expected:
        return []
    problems = ["param-values-drift: %s %s is documented with the values %r, expected %r (that cell"
                " holds the values this exit declares, in the order it declares them)"
                % (op_name, param_name, got, expected)]
    extra = [item for item in values_cell_names(got) if item not in declared]
    if extra:
        problems.append("param-values-extra: %s %s is documented with %s, which this exit does not report"
                        " among the values of that parameter (%r)"
                        % (op_name, param_name, ", ".join(repr(item) for item in extra), declared))
    return problems


def operator_problems(payload, text, prose=None, keep=None, half=OPERATOR_HALF_VISIBLE):
    sections = api_doc_sections(text)
    wanted = {}
    for entry in operators_where(payload, keep or is_visible_operator):
        wanted[str(entry.get("name", ""))] = entry
    problems = []
    for name in sorted(wanted):
        entry = wanted[name]
        if name not in sections:
            problems.append("operator-missing: the document has no section for the operator %s, but"
                             " the exit reports it as %s (expected one %r heading)"
                             % (name, half, API_DOC_SECTION_PREFIX))
            continue
        section = sections[name]
        if section["summary"] != str(entry.get("summary", "")):
            problems.append("summary-drift: %s is documented with a different one-sentence summary"
                             " (%r)" % (name, section["summary"][:60]))
        if API_DOC_WRITES_KEY not in entry:
            problems.append("writes-line-missing: the exit reports no %s cell for the operator %s"
                             " (the sentence saying what it writes has no source without it)"
                             % (API_DOC_WRITES_KEY, name))
        elif section["writes"] != writes_sentence(entry):
            problems.append("writes-drift: %s is documented as writing %r, expected %r"
                             " (that sentence is the cell this exit declares)"
                             % (name, section["writes"], writes_sentence(entry)))
        if API_DOC_ANSWER_KEY not in entry:
            problems.append("answer-missing: the exit reports no %s cell for the operator %s"
                            " (the answer shape has no source without it)" % (API_DOC_ANSWER_KEY, name))
        elif section["answer"] is None:
            problems.append("answer-missing: %s carries no line saying the shape of its answer, and this"
                            " exit declares a %s cell for that operator" % (name, API_DOC_ANSWER_KEY))
        elif section["answer"] != answer_shape(entry):
            problems.append("answer-drift: %s documents the answer shape %r, and this exit declares %r"
                             % (name, section["answer"], answer_shape(entry)))
        want_params = {}
        want_values = {}
        want_declared = {}
        for param in (entry.get("params") or []):
            key = str(param.get("name", ""))
            want_params[key] = ("yes" if param.get("required") else "no", param_annotation(param))
            want_values[key] = param_values_cell(param, prose)
            want_declared[key] = declared_values(param)
        for param in sorted(set(want_params) - set(section["params"])):
            problems.append("param-missing: %s does not document the parameter %s, expected it in"
                             " its parameter table" % (name, param))
        for param in sorted(set(section["params"]) - set(want_params)):
            problems.append("param-extra: %s documents the parameter %s, which the exit does not"
                             " declare" % (name, param))
        for param in sorted(set(want_params) & set(section["params"])):
            got = section["params"][param]
            if got[:2] != want_params[param]:
                problems.append("param-drift: %s %s is documented as (required, type) = %r,"
                                 " expected %r" % (name, param, got[:2], want_params[param]))
            problems += _param_values_problems(name, param, want_declared[param],
                                               want_values[param], got[2])
    for name in sorted(set(sections) - set(wanted)):
        problems.append("operator-extra: the document has a section for %s, which the exit does not"
                         " report as a %s operator" % (name, half))
    return problems


def other_half_section_problems(payload, text, half):
    other = OPERATOR_HALF_INTERNAL if half == OPERATOR_HALF_VISIBLE else OPERATOR_HALF_VISIBLE
    lines = [line.strip() for line in str(text).splitlines()]
    problems = []
    for entry in operators_where(payload, OPERATOR_HALF_KEEP[other]):
        name = str(entry.get("name", ""))
        if name and (API_DOC_SECTION_PREFIX + name) in lines:
            problems.append("other-half-section: the document carries the %s half and it has a section"
                             " for the operator %s, which this exit reports as %s" % (half, name, other))
    return problems


DELETED_EXIT_KEY = "session"
DELETED_DOC_GROUP = "## Session commands"


def _deleted_group_problems(payload, text):
    """判已删除的 session 块与组没有回来：那把键不参与渲染，逐字节比对看不见。"""
    problems = []
    keys = set(payload) if isinstance(payload, dict) else set()
    if DELETED_EXIT_KEY in keys:
        problems.append("session-block: the exit reports a top-level %r block, and this document has no"
                        " section for it" % DELETED_EXIT_KEY)
    marker = '"' + DELETED_EXIT_KEY + '":'
    if marker in text:
        problems.append("session-line: the document carries a %r line" % marker)
    if DELETED_DOC_GROUP in text:
        problems.append("session-section: the document carries the %r group" % DELETED_DOC_GROUP)
    return problems


def api_doc_problems(payload, text, prose=None):
    lines = prose_lines() if prose is None else [str(line) for line in prose]
    problems = _prose_problems(lines, payload)
    problems += version_problems(payload, text)
    problems += _module_problems(payload, text)
    problems += _entry_note_problems(payload, text, lines)
    problems += operator_problems(payload, text, lines)
    problems += other_half_section_problems(payload, text, OPERATOR_HALF_VISIBLE)
    problems += _deleted_group_problems(payload, text)
    return problems


if __name__ == "__main__":
    import io
    import json
    import sys

    payload = json.load(io.open(sys.argv[1], encoding="utf-8"))
    sys.stdout.write(api_doc_text(payload))
