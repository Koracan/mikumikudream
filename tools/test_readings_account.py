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
    RUN_VERDICT_GREEN,
    RUN_VERDICT_MEANING,
    RUN_VERDICT_NO_VERDICT,
    RUN_VERDICT_NOTHING_RAN,
    RUN_VERDICT_PRODUCT_RED,
    STATUS_COUNT_WORD,
    _clip,
    verdict_cell,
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


def module_count_mismatches(readings):
    """模块记录**自己那笔账** vs 它逐条 case 行的账 —— 只在模块记录真的带那几个计数时才说。

    与 account_mismatches 是同一类东西（**形状事实**：只说两个数不一样，不裁定谁对）。它值得单说，
    是因为写入端那几个数与逐条 [CASE] 行是**同一份账**渲染出来的（一处账、两种渲染）——
    谁把它们分开算，两边的数就会开始漂，而漂的正是「哪个模块红了几条」这件事。
    老读数的模块记录没有那几个计数：那时这一层一个字也不说（读者自己数 case 行，并说清是它数的）。
    """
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
    """这份计数里那三个「不绿」的词与它们的数（别的词一律不算）。"""
    if counts is None:
        return []
    return [(word, counts.get(word) or 0) for word in NOT_PASSING_WORDS if counts.get(word)]


def is_green(readings):
    """这份读数是不是全绿：run 记录的三个不绿计数都是 0，而且文件没被截断。**不重算判决**。

    还有一格要说：头部的 verdict（票 load/03）—— 它说「这一次没有判定」（no-verdict）或者
    「一个模块都没跑」（nothing-ran）时，计数长得再干净也不许叫绿：那是文件自己写下来的事实，而
    「没有人判定过」与「判定为全绿」是两件事。（它说 product-red 时同理：红就是红，不看计数。）
    """
    counts = run_counts(readings)
    if counts is None or readings["truncated"]:
        return False
    if verdict_cell(readings)[1] in (RUN_VERDICT_PRODUCT_RED, RUN_VERDICT_NO_VERDICT,
                                     RUN_VERDICT_NOTHING_RAN):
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
    #   这一句是**有条件的**：这份文件自己记着 head / dirty 时它就是一份自带身份的读数（那两格是
    #   那一次的答案）—— 那时这句话必须消失，否则一条**猜**的注脚会永远挂在一份不猜的读数上。
    #   缺哪一格就点名哪一格（缺两格就是两格）。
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
        #   「这一次没有判定」不是「判定为否」：这一格就是文件里写那件事的地方，照它的词说。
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
        #   模块记录与它逐条 case 行的两个数（形状事实；老读数的模块记录没有那几个计数 => 空单子）。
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
    """那一行计数。**文件没写那一格时与从前逐字相同**（老读数的一个字节都不动）。

    写了就把头部那一格的**词**（连着它的意思）跟在后面：读输出的人不该为了分清「这一次没有判定」
    与「判定为否」去数 unknown，也不该从计数里把那件事推出来 —— 文件里有一格就是写这件事的。
    """
    if counts is None:
        return "counts: (none) => no run record: not green"
    body = " ".join("%s=%s" % (word, counts.get(word)) for word in COUNT_WORDS)
    line = "counts: cases=%s %s => %s" % (counts.get("cases"), body, "green" if green else "not green")
    note = verdict_cell_note(verdict)
    return line + (" " + note if note else "")


def verdict_cell_note(verdict):
    """头部那一格怎么念：认得的词连它的意思一起给；认不出来的写法原样给出来，并说读者不认识它。"""
    if not verdict or verdict[0] is None:
        return ""
    raw, word = verdict
    if word is None:
        return ("[header verdict=%s: a word this reader does not know -- it is kept as it is, and the counts"
                " above are all this reader can answer]" % raw)
    return "[header verdict=%s: %s]" % (word, RUN_VERDICT_MEANING[word])
