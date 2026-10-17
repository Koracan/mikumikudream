#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""compare：忽略哪些字段**由 header.compare 那份契约决定**（不让用户选，也不硬编码）。

契约不在（或两份的契约不是同一句）⇒ 读者不编一份忽略清单：照样把差异全列出来，但「等不等价」
它答不了（equivalent=None）。契约没点到的行（[PERF] 是 hint、[STAGE] 的耗时）只在「契约外」那一类
报出来，**不折进** value —— hint 不许把一次比较判红。
"""

import json
import os
import re
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from test_readings_account import (
    counts_line,
    run_counts,
    verdict,
)

from test_readings_identity import (
    identify,
    identity_line,
)

from test_readings_load import (
    load_run,
)

from test_readings_model import (
    COUNT_WORDS,
    KIND_MARK,
    MARK_KIND,
    PLURAL,
    RAN_LINE_RE,
    ROW_KINDS,
    SKIP_CENSUS_MARK,
    _clip,
    bounded,
    limit_of,
    seconds_text,
)


# ============================ compare（忽略哪些字段由 header.compare 那份契约决定） ============================

#: 头部那一格今天是一份声明的**一行 JSON**（写入端渲染的），老读数里是那一整句人话 —— 两种都读
#: （老证据还在盘上、还在别人手里）。这一格是「怎么比两趟」的**中心定义**，读者不另编一份。
COMPARE_SHAPE_JSON = "json"
COMPARE_SHAPE_PROSE = "prose"
#: 那一份 JSON 认得的键。**不认得的键报出来并保留**：写入端加了条款而读者还没跟上，是必须看得见的
#: 事（一条硬编码忽略清单的读者在这里会装作没看见）。
COMPARE_KEYS = ("format", "ignore", "equivalent", "note")
COMPARE_IGNORE_KEYS = ("header", "elapsed", "block_rows", "skip_census_lines", "ran_lines")
#: 等价那一句里**认得**的两个写法（写入端声明里的字面；与那条人话正则读的是同一对词）。
COMPARE_EQUIVALENT_WORDS = {"how": "line-for-line equivalent", "order": "sorted by module name"}

#: 哪种记录自己带耗时（契约的忽略从句只管带耗时的那些行）。
KIND_HAS_ELAPSED = {"run": True, "stage": True, "module": False, "block": True, "block-death": False,
                    "perf": True, "case": True}

#: 契约**没点名**、行里又带「会随现场变的格子」的那几种：它们的差异只报不折（与 hint 同一档）。
#: [PERF] 是负载的函数（runner 自己说它是 hint，不是判决）；[BLOCK-DEATH] 的 output= 是捕获到的输出
#: 尾巴。两者都不许把一次比较判红 —— 判决词只说证据（case / module / stage / 未跑集）。
UNNAMED_VOLATILE_KINDS = ("perf", "block-death")


def structured_compare_declaration(cell):
    """那一格是**结构化声明**吗？-> (声明, 不认得的那些键) / None（不是 JSON，或形状不认识）。

    形状不认识（例如没有 ignore 那一格）时退回人话那条路：读者不假装读懂了它没读懂的东西。
    """
    text = str(cell or "").strip()
    if not text.startswith("{"):
        return None
    try:
        parsed = json.loads(text)
    except ValueError:
        return None
    if not isinstance(parsed, dict) or not isinstance(parsed.get("ignore"), dict):
        return None
    unmatched = [key for key in parsed if key not in COMPARE_KEYS]
    unmatched.extend("ignore.%s" % key for key in parsed["ignore"] if key not in COMPARE_IGNORE_KEYS)
    return parsed, sorted(unmatched)


def _equivalent_words(equivalent, contract, structured):
    """等价那一句认得的那两个写法 -> (how 认得吗, order 认得吗)。

    两种渲染都要给出同一对布尔（一句人话与一份 JSON 说的是同一件事）—— 认不出来的写法进 unmatched：
    读者不装作读懂了它没读懂的那一句。
    """
    if not structured:
        known = bool(contract["sorted_by_module"])
        return known, known
    if not isinstance(equivalent, dict):
        return False, False
    how = str(equivalent.get("how") or "")
    order = str(equivalent.get("order") or "")
    if how != COMPARE_EQUIVALENT_WORDS["how"]:
        contract["unmatched"].append("equivalent.how")
    if order != COMPARE_EQUIVALENT_WORDS["order"]:
        contract["unmatched"].append("equivalent.order")
    return how == COMPARE_EQUIVALENT_WORDS["how"], order == COMPARE_EQUIVALENT_WORDS["order"]


def compare_signature(contract):
    """一份契约的**规范形态**（判两份读数带的是不是同一条契约）-> tuple。

    两种渲染 —— 那一整句人话与那份 JSON —— 只要说的是同一件事就给出**同一个元组**：一份老读数与
    一份新读数于是照样落在同一条契约上（「怎么比两趟」不该因为写法换了年代而变）。
    """
    return (bool(contract["ignore_header"]), tuple(sorted(contract["elapsed_kinds"])),
            bool(contract["block_rows"]), bool(contract["skip_census_lines"]),
            bool(contract["ran_lines"]), tuple(contract["equivalent_words"]))


def compare_contract(readings):
    """读 header.compare 那份**契约**（「怎么比两趟」的中心定义）—— **不让用户选**。

    那一格今天是**一份声明**（一行 JSON：把哪些东西不比、等价是什么意思写在键上，note 键里是同一份
    声明渲染出来的人话）；老读数里是那一整句人话（正则认它）。两种都读，而忽略条款两边映射到
    **同一组** clause 上（判据当场判这件事：同一份声明的两种渲染 -> 同一条契约）。

    解析器认得出这几种从句：

      * the [HEADER] section —— 整段头部不比；
      * the elapsed fields on the [RUN] / [BLOCK] / [CASE] lines —— 这几行的耗时不比（认契约里真写的
        那几种标记 / kind 名，不写死）；
      * each module's [BLOCK] / [SKIP-CENSUS] lines —— [BLOCK] 行整行不比（pid 与耗时本来随调度变），
        [SKIP-CENSUS] 行同理；
      * the "Ran N tests in ...s" lines inside the module transcripts；
      * line-for-line equivalent once sorted by module name —— 等价的判据（按模块名排过之后逐行相同）。

    **契约没提到的行不会被偷偷放过**：它们单独一类报出来，不折进等价判词；契约里出现而解析器不认识的
    东西（那一句里的标记 / 那份 JSON 里的键）进 unmatched，同样报出来。契约整格不在 => **什么都不
    忽略**，compare 老实报出它能看见的每一条差异（这一条是反证：把契约拆掉，两条读数的耗时差异立刻
    出现在输出里）。
    """
    note = readings["header"].get("compare")
    contract = {"note": note, "source": "header.compare" if note else None, "shape": None,
                "declaration": None, "ignore_header": False, "elapsed_kinds": [], "block_rows": False,
                "skip_census_lines": False, "ran_lines": False, "sorted_by_module": False,
                "recognised_marks": [], "recognised": [], "unmatched": [], "problems": [],
                "equivalent_words": (False, False), "silent_rows": [], "signature": ("absent",)}
    if not note:
        contract["problems"].append("the header carries no compare cell at all: nothing is ignored, so this"
                                    " reader reports every difference it can see (the elapsed fields and the"
                                    " block rows included)")
        return contract
    structured = structured_compare_declaration(note)
    recognised = set()
    if structured is not None:
        declaration, unmatched = structured
        contract["shape"] = COMPARE_SHAPE_JSON
        contract["declaration"] = declaration
        contract["unmatched"].extend(unmatched)
        ignore = declaration["ignore"]
        contract["ignore_header"] = bool(ignore.get("header"))
        if contract["ignore_header"]:
            recognised.add("HEADER")
        elapsed = ignore.get("elapsed") or []
        if isinstance(elapsed, str):
            elapsed = [elapsed]
        for kind in elapsed:
            kind = str(kind)
            if kind in ROW_KINDS:
                contract["elapsed_kinds"].append(kind)
                contract["recognised_marks"].append(KIND_MARK[kind])
                recognised.add(KIND_MARK[kind])
            else:
                contract["unmatched"].append("ignore.elapsed[%s]" % kind)
        if ignore.get("block_rows"):
            contract["block_rows"] = True
            recognised.add("BLOCK")
        if ignore.get("skip_census_lines"):
            contract["skip_census_lines"] = True
            recognised.add("SKIP-CENSUS")
        if ignore.get("ran_lines"):
            contract["ran_lines"] = True
            recognised.add("RAN-LINES")
        contract["equivalent_words"] = _equivalent_words(declaration.get("equivalent"), contract, True)
        contract["sorted_by_module"] = contract["equivalent_words"][1]
    else:
        text = str(note)
        contract["shape"] = COMPARE_SHAPE_PROSE
        if "[HEADER]" in text:
            contract["ignore_header"] = True
            recognised.add("HEADER")
        match = re.search(r"the elapsed fields on the ((?:\[[A-Z][A-Z0-9-]*\](?:\s*/\s*)?)+)\s*lines", text)
        if match:
            marks = re.findall(r"\[([A-Z][A-Z0-9-]*)\]", match.group(1))
            contract["elapsed_kinds"] = [MARK_KIND[mark] for mark in marks if mark in MARK_KIND]
            contract["recognised_marks"].extend(mark for mark in marks if mark in MARK_KIND)
            recognised.update(marks)
        match = re.search(r"each module's ((?:\[[A-Z][A-Z0-9-]*\](?:\s*/\s*)?)+)\s*lines", text)
        if match:
            marks = re.findall(r"\[([A-Z][A-Z0-9-]*)\]", match.group(1))
            if "BLOCK" in marks:
                contract["block_rows"] = True
            if "SKIP-CENSUS" in marks:
                contract["skip_census_lines"] = True
            contract["recognised_marks"].extend(mark for mark in marks if mark in MARK_KIND)
            recognised.update(marks)
        if re.search(r'"?Ran N tests? in .*?s"? lines inside the module transcripts', text):
            contract["ran_lines"] = True
            recognised.add("RAN-LINES")
        if "line-for-line equivalent" in text and "sorted by module name" in text:
            contract["sorted_by_module"] = True
        for mark in re.findall(r"\[([A-Z][A-Z0-9-]*)\]", text):
            if mark not in recognised:
                contract["unmatched"].append(mark)
        contract["equivalent_words"] = _equivalent_words(None, contract, False)
    contract["recognised"] = sorted(recognised)
    present = kinds_present(readings)
    contract["silent_rows"] = sorted(
        KIND_MARK[kind] for kind in present
        if KIND_MARK[kind] not in recognised
        and (KIND_HAS_ELAPSED[kind] or kind in UNNAMED_VOLATILE_KINDS))
    contract["signature"] = compare_signature(contract)
    return contract


def kinds_present(readings):
    return set(kind for kind in ROW_KINDS if readings[PLURAL[kind]])


def contract_class(kind, field, contract):
    """这条差异算不算进「两趟等价」：compared（算）/ ignored（契约折叠掉）/ uncovered（契约没提）。"""
    if kind == "block" and contract["block_rows"]:
        return "ignored"
    if kind in UNNAMED_VOLATILE_KINDS:
        return "uncovered"
    if field == "elapsed" and kind in contract["elapsed_kinds"]:
        return "ignored"
    if field == "elapsed":
        return "uncovered"
    return "compared"


#: 每种记录的**键**：哪几个字段一起认出一条记录；None = 按位置配（一趟只有一条的那种）。
KEY_FIELDS_OF = {"run": None, "stage": ("name",), "module": ("module",),
                 "block": ("module", "block"), "block-death": ("module", "block"),
                 "perf": None, "case": ("case",)}


def record_key(kind, row):
    return tuple(row.get(field) for field in KEY_FIELDS_OF[kind])


def _diff_fields(kind, key, left, right, contract, findings):
    for field in sorted(set(list(left) + list(right))):
        if field == "elapsed_text":
            continue
        if left.get(field) == right.get(field):
            continue
        findings.append({"class": contract_class(kind, field, contract), "kind": kind, "row": key,
                         "field": field, "a": left.get(field), "b": right.get(field)})


def diff_readings(a, b):
    """两份读数之间的**结构化差异**：相同的折叠成一个计数；只在一趟里存在的 case 单独一类。"""
    contract = compare_contract(a)
    other = compare_contract(b)
    problems = list(other["problems"])
    #   两份带的是**同一条契约**吗：判的是规范形态（忽略条款那一组），而不是那句话的字节 ——
    #   同一份声明的两种渲染（人话 / JSON）说的是同一条契约，一份老读数与一份新读数照样落在它上面。
    if contract["signature"] != other["signature"]:
        problems.append("the two readings carry different compare cells: the reader used the first one"
                        " (the contract has to be one contract, otherwise there is no centre to compare)"
                        " -- the second one says: %s" % _clip(b["header"].get("compare"), 160))
    problems.extend(contract["problems"])
    findings = []
    ignored = {"header": 0, "block_rows": 0, "elapsed_fields": 0, "skip_census_lines": 0, "ran_lines": 0}
    if contract["ignore_header"]:
        ignored["header"] = len(set(list(a["header"]) + list(b["header"])))
    else:
        for field in sorted(set(list(a["header"]) + list(b["header"]))):
            if a["header"].get(field) != b["header"].get(field):
                findings.append({"class": "uncovered", "kind": "header", "row": "header", "field": field,
                                 "a": a["header"].get(field), "b": b["header"].get(field)})
    for kind in ("run", "module", "case", "stage", "perf", "block"):
        left_rows = a[PLURAL[kind]]
        right_rows = b[PLURAL[kind]]
        if contract["block_rows"] and kind == "block":
            ignored["block_rows"] = max(len(left_rows), len(right_rows))
            continue
        key_fields = KEY_FIELDS_OF[kind]
        if key_fields is None:
            if len(left_rows) != len(right_rows):
                #   条数也**按契约**分类：一撮 hint（[PERF]）的条数是负载的函数，它不许把 value 翻成
                #   different —— 否则同一段输出里「perf 行是 hint」与「perf 条数是变化」自相矛盾。
                findings.append({"class": contract_class(kind, "record count", contract), "kind": kind,
                                 "row": kind, "field": "record count",
                                 "a": len(left_rows), "b": len(right_rows)})
            for index, (left, right) in enumerate(zip(left_rows, right_rows)):
                _diff_fields(kind, "%s[%d]" % (kind, index), left, right, contract, findings)
            continue
        #   一条记录的**键**是这几个字段拼出来的元组：块必须带上模块名（两个模块可以各有一个同名的
        #   块，只用块名当键会把它们合成一条 —— 那正好是「静默丢掉一条差异」）。
        left_map = dict((record_key(kind, row), row) for row in left_rows)
        right_map = dict((record_key(kind, row), row) for row in right_rows)
        for key in sorted(set(left_map) | set(right_map), key=lambda value: str(value)):
            row_key = "%s %s" % (kind, key)
            if key not in left_map:
                findings.append({"class": "compared", "kind": kind, "row": row_key, "field": "record",
                                 "a": None, "b": "present"})
                continue
            if key not in right_map:
                findings.append({"class": "compared", "kind": kind, "row": row_key, "field": "record",
                                 "a": "present", "b": None})
                continue
            _diff_fields(kind, row_key, left_map[key], right_map[key], contract, findings)
    shapes_a = transcript_shapes(a)
    shapes_b = transcript_shapes(b)
    if shapes_a is not None or shapes_b is not None:
        if shapes_a is None or shapes_b is None:
            findings.append({"class": "uncovered", "kind": "transcripts", "row": "transcripts",
                             "field": "presence",
                             "a": "attached" if shapes_a is not None else "(the machine-readable twin has none)",
                             "b": "attached" if shapes_b is not None else "(the machine-readable twin has none)"})
        else:
            for key in sorted(set(shapes_a) | set(shapes_b)):
                left = shapes_a.get(key)
                right = shapes_b.get(key)
                if left == right:
                    continue
                findings.append({"class": "compared", "kind": "transcripts",
                                 "row": "transcript %s / %s" % key, "field": "lines",
                                 "a": None if left is None else "%d line(s)" % len(left),
                                 "b": None if right is None else "%d line(s)" % len(right)})
            ignored["skip_census_lines"] = sum(1 for chunk in (a["transcripts"] + b["transcripts"])
                                               for line in chunk["lines"]
                                               if line.strip().startswith(SKIP_CENSUS_MARK))
            ignored["ran_lines"] = sum(1 for chunk in (a["transcripts"] + b["transcripts"])
                                       for line in chunk["lines"] if RAN_LINE_RE.match(line.strip()))
    for index in range(max(len(a["unknown_kinds"]), len(b["unknown_kinds"]))):
        left = a["unknown_kinds"][index] if index < len(a["unknown_kinds"]) else None
        right = b["unknown_kinds"][index] if index < len(b["unknown_kinds"]) else None
        left_text = json.dumps(left, sort_keys=True, ensure_ascii=False) if left else None
        right_text = json.dumps(right, sort_keys=True, ensure_ascii=False) if right else None
        if left_text != right_text:
            findings.append({"class": "compared", "kind": "unknown-kind", "row": "unknown kind[%d]" % index,
                             "field": "record", "a": left_text, "b": right_text})
    compared = [item for item in findings if item["class"] == "compared"]
    uncovered = [item for item in findings if item["class"] == "uncovered"]
    ignored["elapsed_fields"] = len([item for item in findings if item["class"] == "ignored"])
    left_cases = dict((row.get("case"), row) for row in a["cases"])
    right_cases = dict((row.get("case"), row) for row in b["cases"])
    same = 0
    for key in set(left_cases) & set(right_cases):
        left = left_cases[key]
        right = right_cases[key]
        if ((left.get("status"), left.get("reason") or "", left.get("module"))
                == (right.get("status"), right.get("reason") or "", right.get("module"))):
            same += 1
    only_a = sorted(key for key in left_cases if key not in right_cases)
    only_b = sorted(key for key in right_cases if key not in left_cases)
    #   契约不在（或两份的契约不是同一句）=> 读者**不编**一份忽略清单：它照样把差异全列出来，但
    #   「等不等价」这个问题它答不了（equivalent=None）。这一条是「忽略哪些字段由契约决定」的边界。
    comparable = contract["source"] is not None and contract["signature"] == other["signature"]
    equivalent = (not compared) if comparable else None
    return {"verb": "compare",
            "comparable": comparable,
            "perf_counts": (len(a["perfs"]), len(b["perfs"])),
            "identities": [identify(a), identify(b)],
            "contract": contract,
            "contract_problems": problems,
            "equivalent": equivalent,
            "rc": 0 if equivalent is True else 1,
            "same_cases": same,
            "only_in_a": only_a,
            "only_in_b": only_b,
            "compared": compared,
            "uncovered": uncovered,
            "ignored": ignored,
            "counts_a": run_counts(a),
            "counts_b": run_counts(b),
            "problems": list(a["problems"]) + list(b["problems"]) + problems}


def transcript_shapes(readings):
    """人读那份的转录形状：{(module, block): [行…]}（按契约剔掉跳过普查与 Ran 行）；机读那份 => None。"""
    if not readings["transcripts"] and not readings["transcript_prologue"]:
        return None
    shapes = {}

    def wanted(line):
        stripped = line.strip()
        return bool(stripped) and not stripped.startswith(SKIP_CENSUS_MARK) and not RAN_LINE_RE.match(stripped)

    if readings["transcript_prologue"]:
        shapes[("(prologue)", "(prologue)")] = [line.strip() for line in readings["transcript_prologue"]
                                                if wanted(line)]
    for chunk in readings["transcripts"]:
        shapes[(chunk["module"], chunk["block"])] = [line.strip() for line in chunk["lines"] if wanted(line)]
    return shapes


def cell_text(value, field=None):
    """一格差异的两种读数；耗时那两格按秒渲染（不然浮点尾巴会占满一行）。"""
    if field in ("elapsed", "target"):
        return "none" if value is None else seconds_text(value)
    text = "none" if value is None else str(value)
    return text if len(text) <= 120 else text[:120] + "...(clipped)"


def finding_line(item):
    return "%s %s" % (item["row"], item["field"])


def compare(a, b):
    """库入口：两份**已经 load 过**的读数之间的结构化差异（CLI 的 compare 动词也读它）。

    忽略哪些字段由 header.compare 那份契约决定，**不让用户选**；相同的折叠成计数；只在一趟里存在的
    case 单独一类（only_in_a / only_in_b）。这一份与 diff_readings 是同一个实现的两面（一处来源）。
    """
    return diff_readings(a, b)


#: 跑档位收尾印 verdict 时**最多**带几条 note：那一段要的是「有界的一小段」，不是一份报告。
VERDICT_NOTE_LINES = 4


def verdict_lines(readings, notes_limit=None):
    """一趟读数的两行：身份那一行 + 计数那一行（CLI 的 verdict 打印的就是它）。

    notes_limit 非空时 note 收在这么多行以内（多了折成一句「还有几条」并说清去哪读全文）：跑档位
    收尾那一次调用要的是一段**有界**的输出（2~6 行），而判词本身一个字也不许丢（折的那句指路）。
    """
    report = verdict(readings)
    lines = [identity_line(report["identity"]), counts_line(report["counts"], report["green"])]
    notes = list(report["notes"])
    if notes_limit is not None and len(notes) > max(0, int(notes_limit)):
        kept = max(0, int(notes_limit))
        lines.extend("note: %s" % note for note in notes[:kept])
        lines.append("note: ... %d more note(s) (mise run readings -- verdict <this file> prints them all)"
                     % (len(notes) - kept))
    else:
        lines.extend("note: %s" % note for note in notes)
    return lines


def make_compare(paths, args):
    """compare A B：默认**只打印变化**，相同的折叠成一个计数，只在一趟里的 case 单独一类。"""
    a = load_run(paths[0])
    b = load_run(paths[1])
    diff = diff_readings(a, b)
    limit = limit_of(args)
    contract = diff["contract"]
    counts_a = diff["counts_a"] or {}
    counts_b = diff["counts_b"] or {}
    lines = [identity_line(diff["identities"][0]), identity_line(diff["identities"][1])]
    rows = []
    lines.append("counts: a[%s] -> b[%s]" % (" ".join("%s=%s" % (word, counts_a.get(word))
                                                      for word in COUNT_WORDS),
                                            " ".join("%s=%s" % (word, counts_b.get(word))
                                                     for word in COUNT_WORDS)))
    if contract["source"] is None:
        lines.append("compare contract: (none in the header) -- nothing is ignored, every difference below is raw")
    else:
        lines.append("compare contract: %s | ignored: header=%s block_rows=%s elapsed_on=%s skip_census=%s ran_lines=%s"
                     % (contract["source"], "yes" if contract["ignore_header"] else "no",
                        diff["ignored"]["block_rows"], ",".join(contract["elapsed_kinds"]) or "none",
                        "yes" if contract["skip_census_lines"] else "no",
                        "yes" if contract["ran_lines"] else "no"))
    if diff["equivalent"] is None:
        value = ("not comparable (this reader will not invent an ignore list: the header carries no compare"
                 " cell, or the two cells are not the same sentence)")
    elif diff["equivalent"]:
        value = "equivalent"
    else:
        value = "different"
    lines.append("value: %s (%d case(s) identical and folded; %d case(s) only in a; %d only in b)"
                 % (value, diff["same_cases"], len(diff["only_in_a"]), len(diff["only_in_b"])))
    #   hint 的条数变化**不是**变化：它单独一行说，绝不进 changed、也绝不翻 value —— 判决词只说证据
    #   （case / module / stage / 未跑集），hint 只报形状。
    if diff["perf_counts"][0] != diff["perf_counts"][1]:
        lines.append("hints: [PERF] records %d -> %d (the runner calls a perf row a hint, not a verdict: it is"
                     " reported below and takes no part in the value)"
                     % (diff["perf_counts"][0], diff["perf_counts"][1]))
        #   两个出口都要有它（--md 印的是这张表，不是 lines）：hint 是**一类**行，不是一条变化。
        rows.append({"class": "hint", "what": "[PERF] records", "a": diff["perf_counts"][0],
                     "b": diff["perf_counts"][1]})
    if diff["identities"][0]["run_id"] == diff["identities"][1]["run_id"]:
        lines.append("note: the two paths are the two twins of one run (same run_id): a difference here is a"
                     " difference between the two renderings, not between two runs (the human twin does not"
                     " render every field the machine-readable one carries)")
    for key in bounded(diff["only_in_a"], limit):
        lines.append("only in a: %s" % key)
        rows.append({"class": "only-in-a", "what": key, "a": "present", "b": "none"})
    if limit is not None and len(diff["only_in_a"]) > limit:
        lines.append("... %d more case(s) only in a (use --all or --limit N)" % (len(diff["only_in_a"]) - limit))
    for key in bounded(diff["only_in_b"], limit):
        lines.append("only in b: %s" % key)
        rows.append({"class": "only-in-b", "what": key, "a": "none", "b": "present"})
    if limit is not None and len(diff["only_in_b"]) > limit:
        lines.append("... %d more case(s) only in b (use --all or --limit N)" % (len(diff["only_in_b"]) - limit))
    for item in bounded(diff["compared"], limit):
        lines.append("changed: %s : %s -> %s" % (finding_line(item), cell_text(item["a"], item["field"]),
                                                    cell_text(item["b"], item["field"])))
        rows.append({"class": "changed", "what": finding_line(item), "a": item["a"], "b": item["b"]})
    if limit is not None and len(diff["compared"]) > limit:
        lines.append("... %d more change(s) (use --all or --limit N)" % (len(diff["compared"]) - limit))
    if diff["uncovered"]:
        by_field = {}
        for item in diff["uncovered"]:
            key = "%s %s" % (KIND_MARK.get(item["kind"], item["kind"]), item["field"])
            by_field[key] = by_field.get(key, 0) + 1
        lines.append("outside the contract (%d difference(s), reported and not folded into the value): %s"
                     % (len(diff["uncovered"]),
                        ", ".join("%s x%d" % (key, by_field[key]) for key in sorted(by_field))))
        for item in bounded(diff["uncovered"], limit):
            lines.append("outside: %s : %s -> %s" % (finding_line(item), cell_text(item["a"], item["field"]),
                                                     cell_text(item["b"], item["field"])))
            rows.append({"class": "outside-contract", "what": finding_line(item), "a": item["a"],
                         "b": item["b"]})
    if contract.get("silent_rows"):
        lines.append("the contract is silent about these rows: %s (their elapsed is reported as outside the"
                     " contract, never folded into the value)" % ", ".join(contract["silent_rows"]))
    if contract["unmatched"]:
        lines.append("the contract mentions marks this reader does not map: %s" % ", ".join(contract["unmatched"]))
    for problem in diff["contract_problems"]:
        lines.append("contract: %s" % problem)
    tables = [{"title": "compare", "columns": ["class", "what", "a", "b"],
               "rows": [[row["class"], row["what"], cell_text(row["a"]), cell_text(row["b"])] for row in rows]}]
    return {"verb": "compare", "identity": diff["identities"][0], "rc": diff["rc"], "lines": lines,
            "rows": rows, "tables": tables, "problems": diff["problems"],
            "equivalent": diff["equivalent"], "comparable": diff["comparable"],
            "contract": contract, "ignored": diff["ignored"],
            "same_cases": diff["same_cases"], "only_in_a": diff["only_in_a"], "only_in_b": diff["only_in_b"],
            "perf_counts": diff["perf_counts"],
            "compared": diff["compared"], "uncovered": diff["uncovered"]}
