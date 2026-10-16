#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""账：五个计数怎么从记录里读出来 —— 以及 verdict（一行身份 + 一行计数 + 一个退出码）。

判决**不重算**：计数只从那条 run 记录读，逐条判决只从 case 记录的 status 字段读。
account_mismatches 把同一份文件里那两本账的形状差异说出来（老文件里真的出现过「run 说 failed=1、
文件里 0 条 status=fail」）—— 只说事实，不裁定谁对。
"""

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from test_readings_identity import (
    identify,
)

from test_readings_model import (
    CASE_STATUS_WORDS,
    COUNT_WORDS,
    HEADER_FALLBACK,
    NOT_PASSING_WORDS,
    STATUS_COUNT_WORD,
    _clip,
)


# ============================ 账：从记录里数，不重算判决 ============================


def run_counts(readings):
    """那条 run 记录里的五个计数（文件说什么就是什么）。没有它就如实返回 None。"""
    if not readings["runs"]:
        return None
    row = readings["runs"][-1]
    counts = dict((word, row.get(word)) for word in COUNT_WORDS)
    counts["cases"] = row.get("cases")
    return counts


def count_cases(readings, module=None):
    """按记录里的 status 字段数一遍（**只**读记录，不解释任何用例的输出）。

    not-run 与认不出来的 status 各自单独一类：它们**不进**那五个计数。
    """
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


#: 计数词 -> 逐条 status 词（形状事实那一行要写清两个账各用哪个词）。
COUNT_WORD_STATUS = dict((word, status) for status, word in STATUS_COUNT_WORD.items())


def account_mismatches(readings):
    """同一份文件里那两本账的**形状**差异：run 记录的数 vs 逐条 case 记录的数。

    读者**不裁定**谁对、也不去猜那一条红的是什么：它只说两个数不一样。老读数里真的出现过
    「run 说 failed=1，文件里 0 条 status=fail」—— 那是写入端把两处记账并成一处之前的事。
    """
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


def not_passing(counts):
    """这份计数里那三个「不绿」的词与它们的数（别的词一律不算）。"""
    if counts is None:
        return []
    return [(word, counts.get(word) or 0) for word in NOT_PASSING_WORDS if counts.get(word)]


def is_green(readings):
    """这份读数是不是全绿：run 记录的三个不绿计数都是 0，而且文件没被截断。**不重算判决**。"""
    counts = run_counts(readings)
    if counts is None or readings["truncated"]:
        return False
    return not not_passing(counts)


def verdict(readings):
    """一趟读数的判决**形状**：一行身份 + 一行计数 + 一个退出码（0 全绿 / 1 有非通过 / 2 用法错）。

    「全绿」= 那条 run 记录里 failed / errored / unknown 三个计数都是 0（skipped 不算红：
    runner 自己的判词是「一条 skip 不是失败」）。**不重算**：计数就是文件里那一条记录。
    截断的读数**不能**说完美：它一律算非绿，并把「文件看起来被截断了」这条形状事实说出来。
    """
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
    claims = ident["header_claims"]
    if "head" not in claims and "dirty" not in claims:
        notes.append("the commit and the dirty flag are **that tree's git read now**: the file records no head"
                     " / dirty cell, so they are that tree's state today, not necessarily the state this run"
                     " was made in")
    notes.extend("the two accounts in this file disagree (a shape fact, not a judgement): " + item
                 for item in account_mismatches(readings))
    green = is_green(readings)
    return {
        "verb": "verdict",
        "identity": ident,
        "counts": counts,
        "counts_source": "the run record in the file (the reader never recomputes pass/fail)",
        "green": green,
        "rc": 0 if green else 1,
        "problems": readings["problems"],
        "notes": notes,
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
    }


def counts_line(counts, green):
    if counts is None:
        return "counts: (none) => no run record: not green"
    body = " ".join("%s=%s" % (word, counts.get(word)) for word in COUNT_WORDS)
    return "counts: cases=%s %s => %s" % (counts.get("cases"), body, "green" if green else "not green")
