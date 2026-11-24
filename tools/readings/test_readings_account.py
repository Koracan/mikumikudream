#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从记录里读出五个计数，给出一行身份、一行计数与一个退出码。

计数只从 run 记录读，逐条判决只从 case 记录的 status 读，不重算。
"""

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.readings.test_readings_identity import (
    identify,
)

from tools.readings.test_readings_model import (
    CASE_STATUS_WORDS,
    COUNT_WORDS,
    HEADER_FALLBACK,
    NOT_PASSING_WORDS,
    RUN_VERDICT_GREEN,
    RUN_VERDICT_MEANING,
    RUN_VERDICT_NO_VERDICT,
    RUN_VERDICT_NOTHING_RAN,
    RUN_VERDICT_PRODUCT_RED,
    STATUS_COUNT_WORD,
    _clip,
    verdict_cell,
)


def run_counts(readings):
    if not readings["runs"]:
        return None
    row = readings["runs"][-1]
    counts = dict((word, row.get(word)) for word in COUNT_WORDS)
    counts["cases"] = row.get("cases")
    return counts


def count_cases(readings, module=None):
    counts = dict((word, 0) for word in COUNT_WORDS)
    counts["not-run"] = 0
    counts["unrecognised"] = 0
    for row in readings["cases"]:
        if module is not None and row.get("module") != module:
            continue
        status = row.get("status")
        word = STATUS_COUNT_WORD.get(status)
        if word is not None:
            counts[word] += 1
        elif status in CASE_STATUS_WORDS:
            counts[status] += 1
        else:
            counts["unrecognised"] += 1
    counts["rows"] = (sum(counts[word] for word in COUNT_WORDS) + counts["not-run"]
                      + counts["unrecognised"])
    return counts


COUNT_WORD_STATUS = dict((word, status) for status, word in STATUS_COUNT_WORD.items())


def account_mismatches(readings):
    counts = run_counts(readings)
    if counts is None:
        return []
    rows = count_cases(readings)
    out = []
    for word in COUNT_WORDS:
        recorded = counts.get(word)
        if recorded is None:
            continue
        if recorded != rows[word]:
            out.append("the run record counts %s=%s while the case rows carry %d status=%s"
                       % (word, recorded, rows[word], COUNT_WORD_STATUS[word]))
    if counts.get("cases") is not None and counts["cases"] != rows["rows"]:
        out.append("the run record counts cases=%s while the case rows account for %d"
                   % (counts["cases"], rows["rows"]))
    if rows["unrecognised"]:
        out.append("%d case row(s) carry a status this reader does not know (they are counted in no count)"
                   % rows["unrecognised"])
    return out


def module_count_mismatches(readings):
    out = []
    for record in readings["modules"]:
        recorded = [(word, record.get(word)) for word in COUNT_WORDS if record.get(word) is not None]
        if not recorded:
            continue
        name = record.get("module")
        counts = count_cases(readings, module=name)
        for word, number in recorded:
            if number != counts[word]:
                out.append("the module record of %s counts %s=%s while its case rows carry %d status=%s"
                           % (name, word, number, counts[word], COUNT_WORD_STATUS[word]))
    return out


def not_passing(counts):
    if counts is None:
        return []
    return [(word, counts.get(word) or 0) for word in NOT_PASSING_WORDS if counts.get(word)]


def is_green(readings):
    counts = run_counts(readings)
    if counts is None or readings["truncated"]:
        return False
    if verdict_cell(readings)[1] in (RUN_VERDICT_PRODUCT_RED, RUN_VERDICT_NO_VERDICT,
                                     RUN_VERDICT_NOTHING_RAN):
        return False
    return not not_passing(counts)


def verdict(readings):
    """判决报告：退出码 0 全绿 / 1 有非通过 / 2 用法错。"""
    ident = identify(readings)
    counts = run_counts(readings)
    notes = []
    if counts is None:
        notes.append("no run record: this reading carries no counts, so it cannot be called green")
    elif readings["truncated"]:
        notes.append("the file looks truncated (%s): this reading cannot be called green"
                     % _clip("; ".join(readings["problems"][:2]) or "no end marker", 160))
    elif not_passing(counts):
        notes.append("not green: " + ", ".join("%s=%s" % (word, number)
                                               for word, number in not_passing(counts)))
    if readings["unknown_kinds"]:
        notes.append("%d record(s) of unknown kind are kept: %s (this reader does not know them, and it does"
                     " not drop them either)"
                     % (len(readings["unknown_kinds"]),
                        ", ".join(sorted(set(str(item["kind"]) for item in readings["unknown_kinds"])))))
    if readings["header_retired"]:
        notes.append("this reading carries a cell the writer no longer emits: %s (kept: the reading predates"
                     " the change)" % ", ".join(readings["header_retired"]))
    missing = [cell for cell in ("head", "dirty") if cell not in ident["header_claims"]]
    if missing:
        notes.append("the commit and the dirty flag are not recorded in this file (%s missing): what is shown"
                     " is that tree's own git read **now**, not necessarily the state this run was made in"
                     % " / ".join(missing))
    notes.extend("the two accounts in this file disagree (a shape fact, not a judgement): " + item
                 for item in account_mismatches(readings))
    notes.extend("a module record and its case rows disagree (a shape fact, not a judgement): " + item
                 for item in module_count_mismatches(readings))
    raw_verdict, word = verdict_cell(readings)
    green = is_green(readings)
    if word in (RUN_VERDICT_NO_VERDICT, RUN_VERDICT_NOTHING_RAN):
        notes.append("the header's verdict cell says %s (%s): %s, so this reading is not green -- the counts"
                     " alone would not tell that apart from a product red"
                     % (word, RUN_VERDICT_MEANING[word],
                        "nothing was judged" if word == RUN_VERDICT_NO_VERDICT else "no module ran"))
    elif word == RUN_VERDICT_PRODUCT_RED and not not_passing(counts or {}):
        notes.append("the header's verdict cell says product-red while the counts carry no failure, error or"
                     " undetermined case: the two accounts in this file disagree (a shape fact)")
    elif word == RUN_VERDICT_GREEN and not_passing(counts or {}):
        notes.append("the header's verdict cell says green while the counts carry %s: the two accounts in"
                     " this file disagree (a shape fact)"
                     % ", ".join("%s=%s" % (name, number) for name, number in not_passing(counts or {})))
    elif raw_verdict is not None and word is None:
        notes.append("the header's verdict cell says %r, which is not one of the words this reader knows"
                     " (kept as it is: the counts above are all this reader can answer)" % (raw_verdict,))
    return {
        "verb": "verdict",
        "identity": ident,
        "counts": counts,
        "counts_source": "the run record in the file (the reader never recomputes pass/fail)",
        "green": green,
        "rc": 0 if green else 1,
        "problems": readings["problems"],
        "notes": notes,
        "module_mismatches": module_count_mismatches(readings),
        "truncated": readings["truncated"],
        "format": readings["format"],
        "format_version": readings["format_version"],
        "format_version_note": readings["format_version_note"],
        "header_absent": readings["header_absent"],
        "header_retired": readings["header_retired"],
        "header_unexpected": readings["header_unexpected"],
        "header_fallback": dict((name, HEADER_FALLBACK.get(name, "")) for name in readings["header_absent"]),
        "unknown_kinds": readings["unknown_kinds"],
        "unknown_fields": readings["unknown_fields"],
        "header_verdict": raw_verdict,
        "header_verdict_word": word,
        "header_verdict_meaning": RUN_VERDICT_MEANING.get(word),
    }


def counts_line(counts, green, verdict=None):
    if counts is None:
        return "counts: (none) => no run record: not green"
    body = " ".join("%s=%s" % (word, counts.get(word)) for word in COUNT_WORDS)
    line = "counts: cases=%s %s => %s" % (counts.get("cases"), body, "green" if green else "not green")
    note = verdict_cell_note(verdict)
    return line + (" " + note if note else "")


def verdict_cell_note(verdict):
    if not verdict or verdict[0] is None:
        return ""
    raw, word = verdict
    if word is None:
        return ("[header verdict=%s: a word this reader does not know -- it is kept as it is, and the counts"
                " above are all this reader can answer]" % raw)
    return "[header verdict=%s: %s]" % (word, RUN_VERDICT_MEANING[word])
