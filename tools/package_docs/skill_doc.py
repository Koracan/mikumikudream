#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""包内 SKILL 的渲染与判据。

用法：

    text = skill_doc_text(payload)
    problems = skill_doc_problems(payload, text)
"""
import io
import os
import re
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.package_docs import package_names
from tools.package_docs import prose_forms

SKILL_DOC_DIR = "docs"
SKILL_DOC_NAME = "SKILL.md"
SKILL_DOC_PATH = "%s/%s" % (SKILL_DOC_DIR, SKILL_DOC_NAME)

GENERATED_SKILL_DOC = "skill"

PROSE_NAME = "skill_prose.md"
PROSE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), PROSE_NAME)

SKILL_FRONTMATTER = "---"
SKILL_NAME_KEY = "name:"
SKILL_DESCRIPTION_KEY = "description:"

ENTRY_PREFIX = "- "
ENTRY_SEPARATOR = ": "
ENTRY_LINE = re.compile("^" + re.escape(ENTRY_PREFIX) + "(?P<name>[a-z_][a-z0-9_]*)"
                        + re.escape(ENTRY_SEPARATOR) + "(?P<summary>.*)$")

#  One list line is the operator's own first clause, and a clause still longer than a line is cut at a word boundary:
#  the bound is the longest clause that still reads as a line.
SUMMARY_STOP_MARKS = (":", ".")
SUMMARY_MAX = 120
SUMMARY_CUT = chr(8230)

STALE_NAMES = ("PYTHON-API",)
POINTER_LINE = re.compile(r"->\s*\S+\.md:[0-9]")
TABLE_PREFIX = "|"


def prose_lines():
    try:
        with io.open(PROSE_PATH, encoding="utf-8", newline="") as handle:
            body = handle.read()
    except OSError as exc:
        raise ValueError("the prose source of the skill is not there (%s): %s" % (PROSE_PATH, exc))
    return body.splitlines()


def is_visible(entry):
    return bool((entry or {}).get("visible"))


def visible_operators(payload):
    payload = payload if isinstance(payload, dict) else {}
    return [entry for entry in payload.get("operators") or []
            if isinstance(entry, dict) and is_visible(entry)]


def _one_line(text):
    return (str(text).replace(chr(13) + chr(10), " ").replace(chr(10), " ")
            .replace(chr(13), " "))


def first_clause(text):
    one = _one_line(text)
    stops = [one.find(mark) for mark in SUMMARY_STOP_MARKS if mark in one]
    return one[:min(stops)].rstrip() if stops else one


def cut_at_a_word(text):
    if len(text) <= SUMMARY_MAX:
        return text
    head = text[:SUMMARY_MAX]
    space = head.rfind(" ")
    return (head if space <= 0 else head[:space]).rstrip() + SUMMARY_CUT


def entry_line(entry):
    sentence = first_clause(entry.get("summary", ""))
    return (ENTRY_PREFIX + str(entry.get("name", "")) + ENTRY_SEPARATOR + cut_at_a_word(sentence))


def skill_doc_lines(payload, prose=None):
    out = [package_names.fill_names(prose_forms.expand_inline(payload, line))
           for line in (prose_lines() if prose is None else prose)]
    while out and not out[-1].strip():
        out.pop()
    out.append("")
    out += [entry_line(entry) for entry in visible_operators(payload)]
    return out


def skill_doc_text(payload, prose=None):
    return chr(10).join(skill_doc_lines(payload, prose)) + chr(10)


def skill_entries(skill_text):
    found = []
    for line in skill_text.splitlines():
        match = ENTRY_LINE.match(line.strip())
        if match is not None:
            found.append((match.group("name"), match.group("summary")))
    return found


def skill_header(skill_text):
    lines = skill_text.splitlines()
    name = description = ""
    if not lines or lines[0].strip() != SKILL_FRONTMATTER:
        return name, description
    for line in lines[1:]:
        if line.strip() == SKILL_FRONTMATTER:
            break
        stripped = line.strip()
        if stripped.startswith(SKILL_NAME_KEY) and not name:
            name = stripped[len(SKILL_NAME_KEY):].strip()
        elif stripped.startswith(SKILL_DESCRIPTION_KEY) and not description:
            description = stripped[len(SKILL_DESCRIPTION_KEY):].strip()
    return name, description


def _header_problems(skill_text):
    name, description = skill_header(skill_text)
    problems = []
    if not name:
        problems.append("skill-header: the skill carries no \"%s <name>\" line in its frontmatter"
                        " (that is the name a harness directory shows)" % SKILL_NAME_KEY)
    if not description:
        problems.append("skill-header: the skill carries no \"%s <one sentence>\" line in its"
                        " frontmatter (that is the sentence a harness directory shows)"
                        % SKILL_DESCRIPTION_KEY)
    return problems


def _stale_problems(skill_text):
    problems = []
    for number, line in enumerate(skill_text.splitlines(), 1):
        for name in STALE_NAMES:
            if name in line:
                problems.append("skill-stale: line %d of the skill names %s, which does not ship beside it:"
                                " the operator table is mmdm.ops, and help() reads it" % (number, name))
        if POINTER_LINE.search(line):
            problems.append("skill-pointer: line %d of the skill carries a line range (%r): the skill points at"
                            " operator names, not at lines of another document" % (number, line.strip()[:80]))
        if line.strip().startswith(TABLE_PREFIX):
            problems.append("skill-table: line %d of the skill is a table row (%r): one line per operator"
                            % (number, line.strip()[:80]))
    return problems


def _list_problems(payload, skill_text):
    expected = [(str(entry.get("name", "")), cut_at_a_word(first_clause(entry.get("summary", ""))))
                for entry in visible_operators(payload)]
    found = skill_entries(skill_text)
    names = [name for name, _summary in found]
    wanted = [name for name, _summary in expected]
    problems = []
    for name in sorted(set(wanted) - set(names)):
        problems.append("skill-name-missing: the export reports the visible operator %r and the list does not name"
                        " it (every visible operator is one line)" % name)
    for name in sorted(set(names) - set(wanted)):
        problems.append("skill-name-not-exported: the list names %r, which the export does not report as a visible"
                        " operator" % name)
    for name in sorted(set(names)):
        if names.count(name) > 1:
            problems.append("skill-name-duplicate: the list names %r %d times (one line per operator)"
                            % (name, names.count(name)))
    if names == list(dict.fromkeys(names)) and names != wanted:
        problems.append("skill-order: the list names %r and the export reports %r (one line per visible operator,"
                        " in the order the export reports them)" % (names, wanted))
    for (name, summary), (wanted_name, wanted_summary) in zip(found, expected):
        if name == wanted_name and summary != wanted_summary:
            problems.append("skill-summary: the list says %r is %r and that operator's own sentence starts %r"
                            " (cut at the first %s, then at a word boundary with %s)"
                            % (name, summary, wanted_summary, " or ".join(SUMMARY_STOP_MARKS), SUMMARY_CUT))
    return problems


def _prose_problems(prose, payload):
    problems = prose_forms.prose_fence_problems(prose, "skill")
    problems += prose_forms.prose_number_problems(prose, "skill")
    problems += prose_forms.prose_table_problems(prose, "skill", ())
    problems += prose_forms.prose_name_problems(prose, payload, "skill")
    problems += prose_forms.inline_problems(prose, payload, "skill")
    return problems


def skill_doc_problems(payload, skill_text, prose=None):
    lines = prose_lines() if prose is None else [str(line) for line in prose]
    problems = _prose_problems(lines, payload)
    problems += _header_problems(skill_text)
    problems += _stale_problems(skill_text)
    problems += _list_problems(payload, skill_text)
    return problems


if __name__ == "__main__":
    import json

    payload = json.load(io.open(sys.argv[1], encoding="utf-8"))
    sys.stdout.write(skill_doc_text(payload))
