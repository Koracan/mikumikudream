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

API_DOC_TITLE = "# MikuMikuDream Python API"
API_DOC_ENTRIES_HEADING = "## Calling from Python"
API_DOC_ANSWERS_HEADING = "### Answers and failures"
#  The exit-code table and the refusals table both sit in the answers section: their rows are told apart
#  by their first cell, so one heading locates both and no third heading is needed for them.
API_DOC_CODES_HEADING = API_DOC_ANSWERS_HEADING
API_DOC_REFUSALS_HEADING = API_DOC_ANSWERS_HEADING
API_DOC_SCRIPTS_HEADING = "## Scripts and plugins"
API_DOC_SYS_PATH_HEADING = "### sys.path"
API_DOC_BUILTIN_SCRIPTS_HEADING = "### Built-in scripts"
API_DOC_PLUGINS_HEADING = "### Plugins"
API_DOC_FRONT_END_HEADING = "## The window"
API_DOC_PYSIDE6_HEADING = "### Qt scripts"
API_DOC_AVAILABILITY_HEADING = "### Availability and previews"
API_DOC_OPERATORS_HEADING = "## Operators"
API_DOC_MODULE_KEY = "python_module"
API_DOC_ENTRY_NOTE_GROUPS = ((API_DOC_MODULE_KEY, API_DOC_ENTRIES_HEADING),)
API_DOC_MODULE_GROUPS = tuple(group for _key, group in API_DOC_ENTRY_NOTE_GROUPS)
API_DOC_MODULE_OTHER_SECTIONS = (API_DOC_ANSWERS_HEADING,)
API_DOC_SECTIONS = (API_DOC_ENTRIES_HEADING, API_DOC_SCRIPTS_HEADING, API_DOC_FRONT_END_HEADING,
                    API_DOC_OPERATORS_HEADING)
API_DOC_GROUP_PREFIX = "## "
API_DOC_SECTION_PREFIX = "### "
#  One section may introduce more than one module entry: the heading, the entries it covers.
API_DOC_ENTRY_SECTIONS = ((API_DOC_SECTION_PREFIX + "scope and command", ("scope", "command")),)
API_DOC_VERSION_PREFIX = "- tool version: "
API_DOC_WRITES_PREFIX = "writes: "
API_DOC_WRITES_KEY = "writes"
API_DOC_DATA_PREFIX = "data: "
API_DOC_DATA_KEY = "data"
API_DOC_DATA_NO_CELL = "(no data cell)"
API_DOC_DATA_SHAPELESS_PREFIX = "(no fixed keys: "
API_DOC_DATA_TWO_KINDS_PREFIX = " (one key is written as two kinds: "
API_DOC_DATA_REASON_CLOSE = ")"
API_DOC_DATA_OPTIONAL = "?"
API_DOC_DATA_SEPARATOR = ", "
API_DOC_DATA_OBJECT_OPEN = chr(123)
API_DOC_DATA_OBJECT_CLOSE = chr(125)
API_DOC_DATA_LIST_OPEN = "["
API_DOC_DATA_LIST_CLOSE = "]"
API_DOC_DATA_KEY_SEPARATOR = ":"
API_DOC_PARAM_HEADER = "| parameter | required | type | values | help |"
API_DOC_PARAM_RULE = "|---|---|---|---|---|"
API_DOC_VALUES_SEPARATOR = ", "
API_DOC_MODULE_HEADER = "| entry | needs the session | what it does |"
API_DOC_MODULE_RULE = "|---|---|---|"
API_DOC_CODE_HEADER = "| code | name | outcome | meaning |"
API_DOC_CODE_RULE = "|---|---|---|---|"
API_DOC_REFUSAL_HEADER = "| exception | raised when | exit code |"
API_DOC_REFUSAL_RULE = "|---|---|---|"
API_DOC_NO_PARAMETERS = "(no parameters)"
#  The prose is the part a person reads in one sitting: everything one operator does is rendered under the
#  operators heading, so the hand-written half stays short enough to be read whole.
API_DOC_PROSE_MAX_LINES = 120
API_DOC_CODE_FENCE = "```"
API_DOC_CODE_FENCE_LANG = API_DOC_CODE_FENCE + "python"


MARKER_PREFIX = prose_forms.MARKER_PREFIX
MARKER_SUFFIX = prose_forms.MARKER_SUFFIX
MARKER_VERSION = "version"
MARKER_SCHEMA = "schema"
MARKER_MODULE_ENTRIES = "module_entries"
MARKER_EXIT_CODES = "exit_codes"
MARKER_MODULE_REFUSALS = "module_refusals"
MARKER_OPERATORS = "operators"
MARKERS = (MARKER_VERSION, MARKER_SCHEMA, MARKER_MODULE_ENTRIES, MARKER_EXIT_CODES,
           MARKER_MODULE_REFUSALS, MARKER_OPERATORS)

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


def entry_note_summaries(prose=None):
    return tuple((API_DOC_SECTION_PREFIX + name[len(HELD_SKILL_PREFIX):], text)
                 for name, text in held_lines(prose) if name.startswith(HELD_SKILL_PREFIX))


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
    return [(entry.get("name", ""), "yes" if entry.get("needs_context") else "no",
             entry.get("summary", ""))
            for entry in (block.get("entries") or [])]


def _refusal_rows(module_name, block):
    return [(module_name + "." + str(row.get("exception", "")), row.get("status", ""),
             str(row.get("exit_code", "")))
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
    if name == MARKER_EXIT_CODES:
        return _table(API_DOC_CODE_HEADER, API_DOC_CODE_RULE,
                      [(row.get("code", ""), row.get("name", ""), row.get("outcomes", ""),
                        row.get("meaning", ""))
                       for row in (payload.get("exit_codes") or [])])
    if name == MARKER_MODULE_REFUSALS:
        return _table(API_DOC_REFUSAL_HEADER, API_DOC_REFUSAL_RULE,
                      _refusal_rows(str(module.get("name") or ""), module))
    if name == MARKER_OPERATORS:
        return _operator_section_lines(payload, prose, keep)
    raise ValueError("the prose source of the Python API document carries the marker %s%s%s, which"
                     " this renderer does not know (it knows: %s)"
                     % (MARKER_PREFIX, name, MARKER_SUFFIX, ", ".join(MARKERS)))


def writes_cell(entry):
    name = str((entry or {}).get("name", ""))
    if API_DOC_WRITES_KEY not in (entry or {}):
        raise ValueError("the machine-readable export reports no %s cell for the operator %s: the"
                         " section says which inputs one call may write, and that cell is the"
                         " only source of it (the prose source carries no second table of which operator"
                         " reads and which one acts, and no name list may stand in for it)"
                         % (API_DOC_WRITES_KEY, name))
    return "{%s}" % ",".join(str(part) for part in (entry.get(API_DOC_WRITES_KEY) or []))


def data_cell(entry):
    name = str((entry or {}).get("name", ""))
    if API_DOC_DATA_KEY not in (entry or {}):
        raise ValueError("the machine-readable export reports no %s cell for the operator %s: the section says"
                         " which keys that answer's data cell carries, and that cell is the only source of it"
                         % (API_DOC_DATA_KEY, name))
    cell = entry.get(API_DOC_DATA_KEY) or {}
    shapeless = str(cell.get("shapeless") or "")
    if shapeless:
        return API_DOC_DATA_SHAPELESS_PREFIX + shapeless + API_DOC_DATA_REASON_CLOSE
    fields = cell.get("fields") or []
    if not fields:
        return API_DOC_DATA_NO_CELL
    rendered = _data_fields_text(fields)
    kinds = str(cell.get("one_key_two_kinds") or "")
    return rendered if not kinds else rendered + API_DOC_DATA_TWO_KINDS_PREFIX + kinds + API_DOC_DATA_REASON_CLOSE


def _data_fields_text(fields):
    written = []
    for field in fields:
        written.append(_data_field_text(field))
    return API_DOC_DATA_OBJECT_OPEN + API_DOC_DATA_SEPARATOR.join(written) + API_DOC_DATA_OBJECT_CLOSE


def _data_field_text(field):
    name = str((field or {}).get("name", ""))
    if (field or {}).get("optional"):
        name += API_DOC_DATA_OPTIONAL
    return name + API_DOC_DATA_KEY_SEPARATOR + _data_type_text(field)


def _data_type_text(field):
    kind = str((field or {}).get("type", ""))
    fields = (field or {}).get("fields") or []
    if kind == "object":
        return _data_fields_text(fields)
    if kind == "list":
        inner = _data_fields_text(fields) if fields else ""
        return API_DOC_DATA_LIST_OPEN + inner + API_DOC_DATA_LIST_CLOSE
    return kind


def declared_data_paths(cell):
    """字段树 -> {路径: (类型, 是否可选)}；列表元素写成 a[].b。"""
    paths = {}

    def walk(fields, prefix):
        for field in fields or []:
            name = str((field or {}).get("name", ""))
            path = name if not prefix else prefix + "." + name
            paths[path] = (str(field.get("type", "")), bool(field.get("optional")))
            walk(field.get("fields") or [], path + "[]" if str(field.get("type", "")) == "list" else path)

    walk(((cell or {}).get("fields") or []), "")
    return paths


class _DataTreeReader:

    def __init__(self, text):
        self.text = text
        self.at = 0

    def read(self):
        paths = {}
        self._walk(paths, "")
        if self.at != len(self.text):
            raise ValueError("the data cell line reads as a tree of keys and carries more after it: %r"
                             % self.text[self.at:])
        return paths

    def _walk(self, paths, prefix):
        self._expect(API_DOC_DATA_OBJECT_OPEN)
        if self._peek() == API_DOC_DATA_OBJECT_CLOSE:
            self.at += 1
            return
        while True:
            name = self._name()
            optional = name.endswith(API_DOC_DATA_OPTIONAL)
            if optional:
                name = name[:-1]
            self._expect(API_DOC_DATA_KEY_SEPARATOR)
            path = name if not prefix else prefix + "." + name
            if self._peek() == API_DOC_DATA_OBJECT_OPEN:
                paths[path] = ("object", optional)
                self._walk(paths, path)
            elif self._peek() == API_DOC_DATA_LIST_OPEN:
                paths[path] = ("list", optional)
                self.at += 1
                if self._peek() == API_DOC_DATA_LIST_CLOSE:
                    self.at += 1
                else:
                    self._walk(paths, path + "[]")
                    self._expect(API_DOC_DATA_LIST_CLOSE)
            else:
                paths[path] = (self._name(), optional)
            if self._peek() == API_DOC_DATA_SEPARATOR.strip():
                self.at += 1
                self._expect(" ")
                continue
            self._expect(API_DOC_DATA_OBJECT_CLOSE)
            return

    def _name(self):
        start = self.at
        while self.at < len(self.text) and self.text[self.at] not in (
                API_DOC_DATA_KEY_SEPARATOR, API_DOC_DATA_SEPARATOR.strip(), API_DOC_DATA_OBJECT_CLOSE,
                API_DOC_DATA_LIST_OPEN):
            self.at += 1
        if self.at == start:
            raise ValueError("the data cell line carries no name at %d" % start)
        return self.text[start:self.at]

    def _peek(self):
        return self.text[self.at:self.at + 1]

    def _expect(self, character):
        if self._peek() != character:
            raise ValueError("the data cell line does not read at %d: expected %r, found %r"
                             % (self.at, character, self._peek()))
        self.at += 1


def parse_data_cell(text):
    written = str(text or "")
    if written == API_DOC_DATA_NO_CELL:
        return {}, {"shapeless": "", "one_key_two_kinds": ""}
    if written.startswith(API_DOC_DATA_SHAPELESS_PREFIX) and written.endswith(API_DOC_DATA_REASON_CLOSE):
        reason = written[len(API_DOC_DATA_SHAPELESS_PREFIX):-1]
        return {}, {"shapeless": reason, "one_key_two_kinds": ""}
    kinds = ""
    tree = written
    at = written.find(API_DOC_DATA_TWO_KINDS_PREFIX)
    if at >= 0:
        tree = written[:at]
        kinds = written[at + len(API_DOC_DATA_TWO_KINDS_PREFIX):]
        if kinds.endswith(API_DOC_DATA_REASON_CLOSE):
            kinds = kinds[:-1]
    paths = _DataTreeReader(tree).read()
    return paths, {"shapeless": "", "one_key_two_kinds": kinds}


def data_cell_problems(name, cell, text):
    claimed = cell or {}
    try:
        got_paths, read = parse_data_cell(text)
    except ValueError as exc:
        return ["data-drift: %s carries a %s line this reader cannot read (%s): %r"
                % (name, API_DOC_DATA_KEY, exc, text)]
    problems = []
    for reason in ("shapeless", "one_key_two_kinds"):
        want = str(claimed.get(reason) or "")
        got = read.get(reason, "")
        if want == got:
            continue
        if want:
            problems.append("data-drift: %s is documented with the %s reason %r, expected %r"
                            % (name, reason, got, want))
        else:
            problems.append("data-extra: %s is documented with the %s reason %r, and this exit says none"
                            % (name, reason, got))
    want_paths = declared_data_paths(claimed)
    for path in sorted(want_paths):
        if path not in got_paths:
            problems.append("data-drift: %s does not render the data cell key %r, expected it in the %r line"
                            % (name, path, API_DOC_DATA_PREFIX))
            continue
        if got_paths[path] != want_paths[path]:
            problems.append("data-drift: %s renders the data cell key %r as %r, expected %r (type, optional)"
                            % (name, path, got_paths[path], want_paths[path]))
    for path in sorted(set(got_paths) - set(want_paths)):
        problems.append("data-extra: %s renders the data cell key %r, which this exit does not declare"
                        % (name, path))
    return problems


def data_cell_problems_of(entry, cell_text):
    return data_cell_problems(str((entry or {}).get("name", "")),
                              (entry or {}).get(API_DOC_DATA_KEY) or {}, cell_text)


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
                          [("--%s" % param.get("name", ""),
                            "yes" if param.get("required") else "no",
                            str(param.get("type", "")),
                            param_values_cell(param, prose),
                            param.get("help", ""))
                           for param in params])
        else:
            out.append(API_DOC_NO_PARAMETERS)
        out.append("")
        out.append(API_DOC_WRITES_PREFIX + writes_cell(entry))
        out.append(API_DOC_DATA_PREFIX + data_cell(entry))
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
                 API_DOC_MODULE_RULE, API_DOC_CODE_HEADER, API_DOC_CODE_RULE,
                 API_DOC_REFUSAL_HEADER, API_DOC_REFUSAL_RULE)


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
        summary, writes, data, params = "", "", None, {}
        for line in state["block"]:
            if line.startswith(API_DOC_WRITES_PREFIX):
                writes = line[len(API_DOC_WRITES_PREFIX):].strip()
            elif line.startswith(API_DOC_DATA_PREFIX):
                data = line[len(API_DOC_DATA_PREFIX):].strip()
            elif line.strip().startswith("|"):
                continue
            elif line.strip() and not summary:
                summary = line.strip()
        for cells in _rows_of(state["block"]):
            if len(cells) >= 4 and cells[0].startswith("--"):
                params[cells[0][2:]] = (cells[1], cells[2], cells[3] if len(cells) >= 5 else "")
        sections[name] = {"summary": summary, "writes": writes, "data": data, "params": params}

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
    problems = prose_forms.skeleton_problems(API_DOC_SECTIONS, prose, "api-doc")
    problems += prose_forms.prose_fence_problems(prose, "api-doc")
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
            continue
        row = seen[0]
        want_session = "yes" if entry.get("needs_context") else "no"
        got_session = row[1] if len(row) > 1 else ""
        if got_session != want_session:
            problems.append("entry-session: %s is documented as needing the session %r,"
                             " expected %r" % (want, got_session, want_session))
    rows = _table_after(text, API_DOC_REFUSALS_HEADING) or []
    for refusal in (module.get("refusals") or []):
        want = name + "." + str(refusal.get("exception", ""))
        seen = [row for row in rows if row and row[0] == want]
        if not seen:
            problems.append("refusal-missing: the document does not document the refusal %s,"
                             " expected one row in %r" % (want, API_DOC_REFUSAL_HEADER))
            continue
        row = seen[0]
        got = (row[1] if len(row) > 1 else "", row[2] if len(row) > 2 else "")
        expected = (str(refusal.get("status", "")), str(refusal.get("exit_code", "")))
        if got != expected:
            problems.append("refusal-semantics: %s is documented as (raised when, exit code) = %r,"
                             " expected %r" % (want, got, expected))
    rows = _table_after(text, API_DOC_CODES_HEADING) or []
    for entry in (payload.get("exit_codes") or []):
        want = str(entry.get("code", ""))
        seen = [row for row in rows if row and row[0] == want]
        if not seen:
            problems.append("exit-code-missing: the document has no row for exit code %s" % want)
            continue
        row = seen[0]
        got = (row[1] if len(row) > 1 else "", row[2] if len(row) > 2 else "",
               row[3] if len(row) > 3 else "")
        expected = (str(entry.get("name", "")), str(entry.get("outcomes", "")),
                    str(entry.get("meaning", "")))
        if got != expected:
            problems.append("exit-code-meaning: exit code %s is documented as (name, outcome, meaning)"
                             " = %r, expected %r" % (want, got, expected))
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
    problems = ["param-values-drift: %s --%s is documented with the values %r, expected %r (that cell"
                " holds the values this exit declares, in the order it declares them)"
                % (op_name, param_name, got, expected)]
    extra = [item for item in values_cell_names(got) if item not in declared]
    if extra:
        problems.append("param-values-extra: %s --%s is documented with %s, which this exit does not report"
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
            problems.append("writes-cell-missing: the exit reports no %s cell for the operator %s"
                             " (that line has no source without it)"
                             % (API_DOC_WRITES_KEY, name))
        elif section["writes"] != writes_cell(entry):
            problems.append("writes-drift: %s is documented with the writes cell %r, expected %r"
                             " (that line holds the cell this exit declares for the operator)"
                             % (name, section["writes"], writes_cell(entry)))
        if API_DOC_DATA_KEY not in entry:
            problems.append("data-cell-missing: the exit reports no %s cell for the operator %s"
                            " (that line has no source without it)" % (API_DOC_DATA_KEY, name))
        elif section["data"] is None:
            problems.append("data-cell-missing: %s carries no %s line, and this exit declares a data cell for"
                            " that operator" % (name, API_DOC_DATA_PREFIX.strip()))
        else:
            problems += data_cell_problems_of(entry, section["data"])
        want_params = {}
        want_values = {}
        want_declared = {}
        for param in (entry.get("params") or []):
            key = str(param.get("name", ""))
            want_params[key] = ("yes" if param.get("required") else "no", str(param.get("type", "")))
            want_values[key] = param_values_cell(param, prose)
            want_declared[key] = declared_values(param)
        for param in sorted(set(want_params) - set(section["params"])):
            problems.append("param-missing: %s does not document the parameter --%s, expected it in"
                             " its parameter table" % (name, param))
        for param in sorted(set(section["params"]) - set(want_params)):
            problems.append("param-extra: %s documents the parameter --%s, which the exit does not"
                             " declare" % (name, param))
        for param in sorted(set(want_params) & set(section["params"])):
            got = section["params"][param]
            if got[:2] != want_params[param]:
                problems.append("param-drift: %s --%s is documented as (required, type) = %r,"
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
