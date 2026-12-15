#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""包内 SKILL 的渲染。

用法：

    text = skill_doc_text(payload)
"""
import io
import os
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.package_docs import package_names
from tools.package_docs import prose_forms

SKILL_DOC_DIR = "docs"
SKILL_DOC_NAME = "SKILL.md"
SKILL_DOC_PATH = "%s/%s" % (SKILL_DOC_DIR, SKILL_DOC_NAME)

GENERATED_SKILL_DOC = "skill"

VARIANT_PORTABLE = "portable"
VARIANT_MINIMAL = "minimal"

PROSE_NAME = "skill_prose.md"
PROSE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), PROSE_NAME)

ENTRY_PREFIX = "- "
ENTRY_SEPARATOR = ": "

#  One list line is the operator's own first clause, and a clause still longer than a line is cut at a word boundary:
#  the bound is the longest clause that still reads as a line.
SUMMARY_STOP_MARKS = (":", ".")
SUMMARY_MAX = 120
SUMMARY_CUT = chr(8230)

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


def skill_doc_lines(payload, prose=None, variant=VARIANT_PORTABLE):
    lines = prose_lines() if prose is None else [str(line) for line in prose]
    out = [package_names.fill_names(prose_forms.expand_inline(payload, line))
           for line in prose_forms.select_variant(lines, variant)]
    while out and not out[-1].strip():
        out.pop()
    out.append("")
    out += [entry_line(entry) for entry in visible_operators(payload)]
    return out


def skill_doc_text(payload, prose=None, variant=VARIANT_PORTABLE):
    return chr(10).join(skill_doc_lines(payload, prose, variant)) + chr(10)


if __name__ == "__main__":
    import json

    payload = json.load(io.open(sys.argv[1], encoding="utf-8"))
    sys.stdout.write(skill_doc_text(payload))
