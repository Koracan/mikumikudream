#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""包内 SKILL 的渲染与判据。

用法：

    doc_text = api_doc.api_doc_text(payload)
    text = skill_doc_text(payload, doc_text)
    problems = skill_doc_problems(payload, doc_text, text)
"""
import collections
import io
import os
import sys
import re

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.package_docs import api_doc
from tools.package_docs import package_names
from tools.package_docs import prose_forms

SKILL_DOC_DIR = api_doc.API_DOC_DIR
SKILL_DOC_NAME = "SKILL.md"
SKILL_DOC_PATH = "%s/%s" % (SKILL_DOC_DIR, SKILL_DOC_NAME)

GENERATED_SKILL_DOC = "skill"

PROSE_NAME = "skill_prose.md"
PROSE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), PROSE_NAME)

SKILL_REFERENCE = "./" + api_doc.API_DOC_NAME

SKILL_SECTIONS = ("## How to call it", "## Performance", "## The undo stack is predictable",
                   "## The picture and the window stand on their own beat",
                   "## Python packages",
                   "## Coordinates",
                   "## Where the interfaces are written down")

SKILL_FRONTMATTER = "---"
SKILL_NAME_KEY = "name:"
SKILL_DESCRIPTION_KEY = "description:"

SKILL_POINTER_PREFIX = "- `"
SKILL_POINTER_MIDDLE = "` -> %s:" % SKILL_REFERENCE
SKILL_POINTER_SUMMARY_SEP = ", "

SUMMARY_STOP_MARKS = (":", ".")

FIXED_SECTION_SUMMARIES = (
    (api_doc.API_DOC_ENTRIES_HEADING,
     "the module a script imports, the entry every operator call goes through, and how delayed code"
     " gets a door"),
    (api_doc.API_DOC_ANSWERS_HEADING,
     "the three keys one call returns, what a failure leaves behind, the exit codes and the refusals"),
    (api_doc.API_DOC_SCRIPTS_HEADING,
     "the search path this run publishes, how a built-in script is run, and what a plugin is and"
     " may put on the window"),
    (api_doc.API_DOC_SYS_PATH_HEADING,
     "the one search path of a run, the trees it carries, and what a script's change outlives"),
    (api_doc.API_DOC_BUILTIN_SCRIPTS_HEADING,
     "how the programs that ship in the script tree are run from a script of your own"),
    (api_doc.API_DOC_PLUGINS_HEADING,
     "the directory the window loads, the entry it calls, and what a failure leaves behind"),
    (api_doc.API_DOC_FRONT_END_HEADING,
     "the operator names this run has, the preview a reading means, and the Qt a script reaches"),
    (api_doc.API_DOC_AVAILABILITY_HEADING,
     "which operator names exist here and which preview a reading means"),
    (api_doc.API_DOC_PYSIDE6_HEADING,
     "the one application and drawing thread, the scene a dialog stands over, and where nobody can"
     " answer"),
    (api_doc.API_DOC_OPERATORS_HEADING,
     "one section below per visible operator, with what it does, what it takes and what its answer"
     " carries"),
) + api_doc.entry_note_summaries()

DOC_HEADING_PREFIXES = (api_doc.API_DOC_GROUP_PREFIX, api_doc.API_DOC_SECTION_PREFIX)


def prose_lines():
    try:
        with io.open(PROSE_PATH, encoding="utf-8", newline="") as handle:
            body = handle.read()
    except OSError as exc:
        raise ValueError("the prose source of the skill is not there (%s): %s" % (PROSE_PATH, exc))
    return body.splitlines()


def is_heading(line):
    return str(line).startswith(tuple(DOC_HEADING_PREFIXES))


def heading_depth(line):
    if line.startswith(api_doc.API_DOC_SECTION_PREFIX):
        return 3
    if line.startswith(api_doc.API_DOC_GROUP_PREFIX):
        return 2
    return None


def doc_sections(doc_text):
    """标题 -> (标题, 首行, 末行)；末行含其下各级小节，不含尾部空行。"""
    lines = doc_text.splitlines()
    heads = [(index, heading_depth(line)) for index, line in enumerate(lines) if is_heading(line)]
    sections = []
    for position, (start, depth) in enumerate(heads):
        stop = len(lines)
        for later, later_depth in heads[position + 1:]:
            if later_depth <= depth:
                stop = later
                break
        end = stop - 1
        while end > start and not lines[end].strip():
            end -= 1
        sections.append((lines[start], start + 1, end + 1))
    return sections


def doc_section_groups(doc_text):
    groups = []
    group = ""
    for line in doc_text.splitlines():
        if line.startswith(api_doc.API_DOC_GROUP_PREFIX):
            group = line
        if is_heading(line):
            groups.append(group)
    return groups


def export_sections(payload):
    return [line for line in api_doc.doc_lines(payload) if is_heading(line)]


def _one_line(text):
    return (str(text).replace(chr(13) + chr(10), " ").replace(chr(10), " ")
            .replace(chr(13), " "))


def short_summary(text):
    one = _one_line(text)
    stops = [one.find(mark) for mark in SUMMARY_STOP_MARKS if mark in one]
    return one[:min(stops)].rstrip() if stops else one


def section_summary(payload, heading, group):
    for known, sentence in FIXED_SECTION_SUMMARIES:
        if heading == known:
            return sentence
    prefix = api_doc.API_DOC_SECTION_PREFIX
    name = heading[len(prefix):] if heading.startswith(prefix) else ""
    if name and group == api_doc.API_DOC_OPERATORS_HEADING:
        for entry in api_doc.visible_operators(payload):
            if str(entry.get("name", "")) == name:
                return short_summary(entry.get("summary", ""))
    raise ValueError("the skill has no one-line summary for the section %r under %r: an operator"
                     " section takes it from the machine-readable export and the fixed sections take it"
                     " from this generator; that heading is none of them, so its index line cannot be"
                     " rendered" % (heading, group))


def pointer_lines(payload, doc_text):
    sections = doc_sections(doc_text)
    groups = doc_section_groups(doc_text)
    if len(sections) != len(groups):
        raise ValueError("the document was split into %d sections and %d groups: that cannot be counted"
                         % (len(sections), len(groups)))
    return [SKILL_POINTER_PREFIX + heading + SKILL_POINTER_MIDDLE + "%d-%d" % (start, end)
            + SKILL_POINTER_SUMMARY_SEP + section_summary(payload, heading, group)
            for (heading, start, end), group in zip(sections, groups)]


def skill_doc_lines(payload, doc_text, prose=None):
    out = [package_names.fill_names(prose_forms.expand_inline(payload, line))
           for line in (prose_lines() if prose is None else prose)]
    while out and not out[-1].strip():
        out.pop()
    out.append("")
    out += pointer_lines(payload, doc_text)
    return out


def skill_doc_text(payload, doc_text, prose=None):
    return chr(10).join(skill_doc_lines(payload, doc_text, prose)) + chr(10)


def _pointer_pattern():
    return (re.compile("^" + re.escape(SKILL_POINTER_PREFIX) + "(?P<heading>.+?)"
                       + re.escape(SKILL_POINTER_MIDDLE) + "(?P<start>[0-9]+)-(?P<end>[0-9]+)"
                       + re.escape(SKILL_POINTER_SUMMARY_SEP) + "(?P<summary>.*)$"))


def skill_pointers(skill_text):
    pattern = _pointer_pattern()
    found = []
    for number, line in enumerate(skill_text.splitlines(), 1):
        stripped = line.strip()
        if not stripped.startswith(SKILL_POINTER_PREFIX):
            continue
        match = pattern.match(stripped)
        if match is None:
            raise ValueError("line %d of the skill is not \"%s<heading>%s<first>-<last>%s<summary>\": %r"
                             % (number, SKILL_POINTER_PREFIX, SKILL_POINTER_MIDDLE,
                                SKILL_POINTER_SUMMARY_SEP, line))
        found.append((match.group("heading"), int(match.group("start")), int(match.group("end")),
                      match.group("summary")))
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


def _table_problems(skill_text):
    lines = skill_text.splitlines()
    rows = [number for number, line in enumerate(lines, 1) if line.strip().startswith("|")]
    problems = []
    if rows:
        problems.append("skill-table: line %d of the skill is a table row (%r): the tables (what each"
                         " operator takes) live in the one document, the skill only points at it"
                         % (rows[0], lines[rows[0] - 1].strip()[:60]))
    for header in api_doc.TABLE_HEADERS:
        if header in lines:
            problems.append("skill-table: the skill repeats the table header %r: that table belongs to %s"
                             % (header, api_doc.API_DOC_PATH))
    return problems


def _pointer_problems(payload, doc_text, skill_text):
    sections = doc_sections(doc_text)
    groups = doc_section_groups(doc_text)
    wanted = export_sections(payload)
    problems = []
    doc_count = collections.Counter(heading for heading, _start, _end in sections)
    want_count = collections.Counter(wanted)
    counted = collections.Counter()
    for heading, start, _end in sections:
        counted[heading] += 1
        if counted[heading] > want_count[heading]:
            problems.append("skill-document-section: %s line %d is the heading %r, which the export of this"
                             " binary does not render as a section" % (api_doc.API_DOC_PATH, start, heading))
    counted = collections.Counter()
    for heading in wanted:
        counted[heading] += 1
        if counted[heading] > doc_count[heading]:
            problems.append("skill-document-section: the export of this binary renders the section %r and %s"
                             " has no heading with that text" % (heading, api_doc.API_DOC_PATH))
    try:
        found = skill_pointers(skill_text)
    except ValueError as exc:
        return problems + ["skill-pointer-shape: %s" % exc]
    pointer_count = collections.Counter(heading for heading, _start, _end, _summary in found)
    for heading in sorted(set(pointer_count) - set(want_count)):
        problems.append("skill-name-not-exported: the skill names %r, which the machine-readable export of"
                         " this binary does not report as a section (the skill may only name what that"
                         " export reports)" % heading)
    for heading in sorted(set(want_count) - set(pointer_count)):
        problems.append("skill-name-missing: the export of this binary renders the section %r and the skill"
                         " does not name it (every section has to be pointed at)" % heading)
    for heading in sorted(set(pointer_count) & set(want_count)):
        if pointer_count[heading] > want_count[heading]:
            problems.append("skill-pointer-duplicate: the skill points at %r %d times and that export renders"
                             " it %d time(s) (one line per section)"
                             % (heading, pointer_count[heading], want_count[heading]))
    for heading in sorted(set(pointer_count) - set(doc_count)):
        problems.append("skill-pointer-section: the skill points at %r and %s has no section with that"
                         " heading (that pointer lands nowhere)" % (heading, api_doc.API_DOC_PATH))
    occurrences = {}
    for heading, start, end in sections:
        occurrences.setdefault(heading, []).append((start, end))
    group_of = {}
    for (heading, start, end), group in zip(sections, groups):
        group_of.setdefault((heading, start, end), group)
    taken = collections.Counter()
    doc_lines = doc_text.splitlines()
    shown_operators = api_doc.api_doc_sections(doc_text)
    for heading, start, end, summary in found:
        queue = occurrences.get(heading)
        if not queue or taken[heading] >= len(queue):
            continue
        expected_start, expected_end = queue[taken[heading]]
        taken[heading] += 1
        if start != expected_start:
            landed = doc_lines[start - 1] if 1 <= start <= len(doc_lines) else "(past the end of the document)"
            problems.append("skill-pointer-landing: the skill says %r starts on line %d of %s and that line"
                             " holds %r; the range has to start on that section's own heading (line %d)"
                             % (heading, start, api_doc.API_DOC_PATH, landed, expected_start))
            continue
        if end != expected_end:
            problems.append("skill-pointer-range: the skill says %r ends on line %d and that section really"
                             " ends on line %d" % (heading, end, expected_end))
            continue
        group = group_of[(heading, start, end)]
        name = (heading[len(api_doc.API_DOC_SECTION_PREFIX):]
                if heading.startswith(api_doc.API_DOC_SECTION_PREFIX) else "")
        shown = None
        if name and group == api_doc.API_DOC_OPERATORS_HEADING:
            section = shown_operators.get(name)
            shown = section["summary"] if section else None
        if shown is None:
            continue
        if summary != short_summary(shown):
            problems.append("skill-summary-drift: the skill says the section %r under %r is %r and %s shows"
                             " %r for that section (the sentence has to be the one the document itself"
                             " renders, cut at the first colon or period)"
                             % (heading, group, summary, api_doc.API_DOC_PATH, shown))
    if len(found) != len(sections):
        problems.append("skill-pointer-count: the skill points at %d sections and the document has %d"
                         " (one line per section)" % (len(found), len(sections)))
    return problems


def _prose_problems(prose, payload):
    problems = prose_forms.skeleton_problems(SKILL_SECTIONS, prose, "skill")
    problems += prose_forms.prose_fence_problems(prose, "skill")
    problems += prose_forms.prose_number_problems(prose, "skill")
    problems += prose_forms.prose_table_problems(prose, "skill", api_doc.TABLE_HEADERS)
    problems += prose_forms.prose_name_problems(prose, payload, "skill")
    problems += prose_forms.inline_problems(prose, payload, "skill")
    return problems


def skill_doc_problems(payload, doc_text, skill_text, prose=None):
    lines = prose_lines() if prose is None else [str(line) for line in prose]
    problems = _prose_problems(lines, payload)
    problems += _header_problems(skill_text)
    problems += _table_problems(skill_text)
    problems += _pointer_problems(payload, doc_text, skill_text)
    return problems


if __name__ == "__main__":
    import json
    import sys

    payload = json.load(io.open(sys.argv[1], encoding="utf-8"))
    sys.stdout.write(skill_doc_text(payload, api_doc.api_doc_text(payload)))
