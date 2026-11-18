#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""包内那份控制端口文档：**渲染**与**判据**用的同一个形状（一份实现）。

它整份内容只来自两处：--api-json 报的那一块 control_port（协议号 / 那两条请求 / 答案的五格 / 三条限额
与连接上限和轮询间隔），以及与渲染器**并排**的散文源 tools/control_port_prose.md（骨架那四节，以及出口
给不出的那几句话）。**没有生成时间、没有绝对路径、恒 LF**，所以同一次构建渲染两次逐字节相同 —— 它才能
进便携包而不让包变得不可复现。

为什么"渲染"与"判据"必须共用这一份：文档是从出口渲染的，所以"加一条请求 / 少一格答案忘了写文档"
只可能以**另一种**方式发生（判据读的是另一套解析）。两套形状各写一份的话，"文档漏了一条"永远判不
出来 —— 于是这里给出 control_port_doc_problems(payload, text)：它把文档解析回结构，与出口**双向**
对账（少一条请求 / 多一条请求、少一格 / 多一格、摘要或说明漂了、少一条数、协议号多了一处，都点名
是哪一条）。

那两条请求里只有一条不进队列：它由端口线程直接答（宿主那条线程卡住时它照答）。这一句是**渲染**
出来的（出口里 skips_the_queue 那一格），不是散文里手写的一句；the_two_promises 按**集合与行为**
钉住它（不钉句子怎么写）。

散文源那一条规矩是**结构上成立**的：散文里没有一条名字、也没有一个数字 —— 名字与数字整段由出口
注入（marker 那一行被替换成渲染出来的那一段），所以"散文复述了出口已经声明的东西"在判据上表现为
三类红：marker 之外**一个数字都不许有**（那几条数与协议号因此写不进去）、散文里**一行表格都不许
有**（名字只能经渲染进到文档里），以及**名字必须来自出口**（散文源里写成反引号的那种 token 认）。
同一份出口渲染两次逐字节相同那一条，靠的是"没有时间戳、没有绝对路径、行尾恒 LF"。

那四条结构判据与那一处**行内**注入住在 tools/prose_forms.py，三份散文源与三个渲染器共读那一处实现。

用法：

    text = control_port_doc_text(payload)                 # 打包时写进暂存目录（那一张清单读它）
    problems = control_port_doc_problems(payload, text)   # 判据（空列表 = 一致）
"""

import io
import json
import os
import re

import package_names
import prose_forms

# ---- 包内那一份住在哪儿（与那份 Python API 文档、SKILL 同层）----

#: 包内路径：与 README 同层的一个目录（docs/）。
CONTROL_PORT_DOC_DIR = "docs"
CONTROL_PORT_DOC_NAME = "CONTROL-PORT.md"
CONTROL_PORT_DOC_PATH = "%s/%s" % (CONTROL_PORT_DOC_DIR, CONTROL_PORT_DOC_NAME)

#: 生成器键（打包脚本按它认"这一份是渲染出来的"）。
GENERATED_CONTROL_PORT_DOC = "control-port"

#: 散文源：与渲染器**并排**（不是 docs/：那里只讲环境与构建）。
PROSE_NAME = "control_port_prose.md"
PROSE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), PROSE_NAME)

# ---- 骨架（四节，顺序 = 散文源的顺序；渲染与判据读的是这一个常量）----

DOC_SECTIONS = (
    "## What this is",
    "## One conversation",
    "## The two requests",
    "## When a request is wrong",
)
GROUP_PREFIX = "## "
SECTION_PREFIX = "### "

# ---- marker：散文源里"这里整段由出口渲染" ----
#
#   一行的形状是 {{名字}}。字段表那一张的 marker 就是出口里的键名（response_fields），于是"这一张表"
#   在出口里、在渲染里、在判据里是同一个名字，不需要第二份对照表。
MARKER_PREFIX = prose_forms.MARKER_PREFIX
MARKER_SUFFIX = prose_forms.MARKER_SUFFIX
FIELD_TABLE_KEYS = ("response_fields",)
#: 出口里那两把数的键（名字由出口的形状钉住）：连接上限与轮询间隔。
NUMBER_KEYS = ("max_clients", "poll_interval_ms")
MARKERS = ("protocol", "numbers", "requests") + FIELD_TABLE_KEYS

# ---- 文档的形状（渲染写、判据读，同一组常量）----

PROTOCOL_PREFIX = "protocol: "
FIELD_TABLE_HEADER = "| field | required | what it means |"
FIELD_TABLE_RULE = "|---|---|---|"
NUMBER_TABLE_HEADER = "| number | value | what it decides |"
NUMBER_TABLE_RULE = "|---|---|---|"

#: 一条请求那一节的三行：它收哪几个字段（必填与可选合成一行，必填的写在前面）、谁答它、以及
#: （只有不进队列的那一条）它为什么不能等宿主那条线程。
REQUEST_TAKES_PREFIX = "- request fields it takes: "
REQUEST_ANSWERED_BY_PREFIX = "- answered by: "
REQUEST_WHY_PREFIX = "- why it cannot wait for the host's thread: "
#: 一个字段都不收的那一条写什么（与"收零个字段"是同一句话）。
REQUEST_NO_FIELDS = "(none)"
#: 两种答复：不排队的那一条由端口线程当场答；其余的在**宿主那条线程**上等（串行队列一次一条、按到达
#: 顺序）。这两句是**渲染**进来的：队列只有一处声明（host.h 的 QueueDrainer / HostDrain）、一处实现
#: （drain_once），而"这一条走哪一条"是出口里 skips_the_queue 那一格报的。
REQUEST_ANSWERED_BY_WIRE = "the wire thread - it answers without waiting for the host's thread at all"
REQUEST_ANSWERED_BY_HOST = ("the host's thread - it takes one request at a time, in the order they"
                            " arrived, so this one runs when the request in front of it is done")
#: 散文里不出现"必填 / 可选"这两类字段名，所以这一行把两族合起来报：必填的在前，可选的后。
#: 那两族各自在出口里是一格（required / optional），判据两向对账读的是出口的那两格。

#: 那一批的两句承诺：跑脚本那条路在**每个宿主**都服务（这一版只有一份声明，所以两条都是），而
#: "停掉正在跑的活"只有那一条 —— 它不进队列，宿主那条线程卡住时它照答。
SCRIPT_PATH = "run_script"
THE_ONE_REQUEST_THAT_STOPS_A_RUN = "kill"

#: 那五条数的"它决定什么"：出口只有名字与值，所以这几句写在这里 —— 它们是渲染器自己的文本。
NUMBER_MEANINGS = {
    "max_request_bytes": "how many bytes one request may be; a larger one is refused by name instead of"
                         " being read to its end",
    "client_timeout_ms": "how long a client may take to deliver its whole request; that is about"
                         " delivering the request, not about how long the answer may run",
    "send_timeout_ms": "how long an answer may wait to be written before that connection is dropped",
    "max_clients": "how many connections may be open at the same time; the one that does not fit"
                   " is refused by name",
    "poll_interval_ms": "how often the wire thread looks at its sockets and at its queue",
}

#: 判据按这几行把"散文里长出了一张表"判出来（与 skill_doc 对它的散文源是同一条规矩）。
TABLE_HEADERS = (FIELD_TABLE_HEADER, FIELD_TABLE_RULE, NUMBER_TABLE_HEADER, NUMBER_TABLE_RULE)

#: 数字：一段连续的数字（判据按它把"散文里手写了一格数 / 协议号"判出来，也把"文档里的每一个数字
#: 都是出口自己报过的"判出来）。
DIGITS = re.compile(r"[0-9]+")


# ============================ 表格那几格（转义与反转义共用这一对）============================

def _cell(text):
    """表格单元：转义竖线与反斜杠、压掉换行（出口里的说明里真的有竖线与反斜杠）。"""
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


def _split_row(line):
    """一行表格切成单元：**带转义的那种竖线不算分隔符**（_cell 把竖线写成反斜杠+竖线）。"""
    cells = []
    current = []
    escaped = False
    for character in str(line).strip().strip('|'):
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


def _row(cells):
    return "| " + " | ".join(_cell(cell) for cell in cells) + " |"


def _table(header, rule, rows):
    return [header, rule] + [_row(row) for row in rows]


# ============================ 出口那一侧：读法（渲染与判据共用）============================

#: 出口里那一块的名字：两台宿主报的是同一块（这一版只有一份声明）。
OPERATOR_HALF_KEY = "control_port"


def control_port_block(payload):
    """出口里 control_port 那一块；不是对象 -> 空字典（判据按空报"缺一块"）。"""
    block = (payload or {}).get(OPERATOR_HALF_KEY)
    return block if isinstance(block, dict) else {}


def control_port_requests(payload):
    """出口里那两条请求的行（顺序 = 出口报出来的顺序）。"""
    rows = control_port_block(payload).get("requests")
    return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []


def control_port_ops(payload):
    """那两条请求的名字与它收的字段（**旧名保留给随包判据那一行读数**：tools/check_portable*.py 读它）。

    形状：每条一格 op（= 请求名）、一格 control（= 它进不进队列）、一格 takes（必填 + 可选，名字）。
    """
    rows = []
    for row in control_port_requests(payload):
        rows.append({"op": str(row.get("type", "")),
                     "control": bool(row.get("skips_the_queue")),
                     "takes": ([str(item) for item in (row.get("required") or [])]
                               + [str(item) for item in (row.get("optional") or [])]),
                     "summary": str(row.get("summary", "")),
                     "why": str(row.get("why", ""))})
    return rows


def _field_rows(block, key):
    """出口里一张字段表 -> [(名字, 必填那一格, 说明)]；那一格不是列表 -> []。"""
    table = block.get(key)
    rows = []
    if not isinstance(table, list):
        return rows
    for field in table:
        if not isinstance(field, dict):
            continue
        rows.append((str(field.get("name", "")),
                     "yes" if field.get("required") else "no",
                     str(field.get("meaning", ""))))
    return rows


def control_port_numbers(payload):
    """出口里那几条数 -> {名字: 值}：三条限额 + 连接上限与轮询间隔。

    名字与值都来自出口，所以"文档里那几个数"与"这一跑真的在用哪几个数"不可能漂成两份。
    """
    block = control_port_block(payload)
    limits = block.get("limits") if isinstance(block.get("limits"), dict) else {}
    numbers = {}
    for key in limits:
        numbers[str(key)] = str(limits.get(key, ""))
    for key in NUMBER_KEYS:
        numbers[key] = str(block.get(key, ""))
    return numbers


# ============================ 渲染 ============================

def prose_lines():
    """散文源的每一行（**按 splitlines() 归一化**：渲染结果不随检出行尾变）。"""
    try:
        with io.open(PROSE_PATH, encoding="utf-8", newline="") as handle:
            body = handle.read()
    except OSError as exc:
        raise ValueError("the prose source of the control-port document is not there (%s): %s"
                         % (PROSE_PATH, exc))
    return body.splitlines()


def is_marker(line):
    """这一行是不是**整段**注入那一处的 marker（`{{名字}}` 独占一行；形状住在 prose_forms）。"""
    return prose_forms.is_block_marker(line)


def marker_name(line):
    """整段 marker 那一个名字（{{name}} -> name）。"""
    return prose_forms.block_marker_name(line)


def _protocol_lines(payload):
    return [PROTOCOL_PREFIX + str(control_port_block(payload).get("protocol", ""))]


def _number_lines(payload):
    """那几条数：名字 / 值来自出口，说明来自上面那张表（出口里没有它们的字段表）。"""
    rows = []
    for name, value in sorted(control_port_numbers(payload).items()):
        rows.append((name, value, NUMBER_MEANINGS.get(name, "")))
    return _table(NUMBER_TABLE_HEADER, NUMBER_TABLE_RULE, rows)


def _field_table_lines(payload, key):
    """一张字段表：标题 = 出口里那一把键的名字，表体整段从出口渲染（名字 / 必填 / 说明）。"""
    return ([SECTION_PREFIX + key, ""]
            + _table(FIELD_TABLE_HEADER, FIELD_TABLE_RULE,
                     _field_rows(control_port_block(payload), key)))


def _takes_of(row):
    takes = ([str(item) for item in (row.get("required") or [])]
             + [str(item) for item in (row.get("optional") or [])])
    return takes


def _request_section_lines(payload):
    """那两条请求各一节：标题 = 请求名，介绍 = 出口那一句 summary（逐字），再是字段与答复那几行。"""
    out = []
    for row in control_port_requests(payload):
        takes = _takes_of(row)
        out.append(SECTION_PREFIX + str(row.get("type", "")))
        out.append("")
        out.append(str(row.get("summary", "")))
        out.append("")
        out.append(REQUEST_TAKES_PREFIX + (", ".join(takes) if takes else REQUEST_NO_FIELDS))
        out.append(REQUEST_ANSWERED_BY_PREFIX
                   + (REQUEST_ANSWERED_BY_WIRE if row.get("skips_the_queue") else REQUEST_ANSWERED_BY_HOST))
        if row.get("skips_the_queue"):
            out.append(REQUEST_WHY_PREFIX + str(row.get("why", "")))
        out.append("")
    while out and not out[-1].strip():
        out.pop()
    return out


def _marker_lines(payload, name):
    """一个 marker 换成的那几行（**整段**来自出口；名字不认识 -> 抛并点名）。"""
    if name == "protocol":
        return _protocol_lines(payload)
    if name == "numbers":
        return _number_lines(payload)
    if name == "requests":
        return _request_section_lines(payload)
    if name in FIELD_TABLE_KEYS:
        return _field_table_lines(payload, name)
    raise ValueError("the prose source of the control-port document carries the marker %s%s%s, which"
                     " this renderer does not know (it knows: %s)"
                     % (MARKER_PREFIX, name, MARKER_SUFFIX, ", ".join(MARKERS)))


def doc_lines(payload, prose=None):
    """整份文档的每一行：散文源 + 每个 marker 换成的那一段（顺序 = 散文源那一份骨架的顺序）。"""
    lines = prose_lines() if prose is None else [str(line) for line in prose]
    out = []
    for line in lines:
        if is_marker(line):
            out += _marker_lines(payload, marker_name(line))
        else:
            out.append(package_names.fill_names(prose_forms.expand_inline(payload, line)))
    while out and not out[-1].strip():
        out.pop()
    return out


def control_port_doc_text(payload, prose=None):
    """整份文档的文本（恒为 LF，末尾一个换行）。"""
    return chr(10).join(doc_lines(payload, prose)) + chr(10)


# ============================ 判据那一侧：把文档读回结构 ============================

def group_lines(text, heading):
    """heading 那一节到**下一个 ## 标题之前**的那几行；heading 不在 -> None。"""
    lines = text.splitlines()
    if heading not in lines:
        return None
    out = []
    for line in lines[lines.index(heading) + 1:]:
        if line.startswith(GROUP_PREFIX):
            break
        out.append(line)
    return out


def request_sections(text):
    """## The two requests 之下逐条那几节 -> [{request, summary, takes, answered_by, why}]。

    那一节不在 -> None。一节 = ### 标题 + 第一个非空行（出口那一句 summary）+ 那两行（收哪几个字段 /
    谁答它）+（不进队列的那一条才有）那一句为什么。这就是"文档漏了一条请求 / 少了一个字段 / 少了一行
    「谁答它」/ 走错了答复"能被判出来的那一半。
    """
    block = group_lines(text, DOC_SECTIONS[2])
    if block is None:
        return None
    sections = []
    state = None
    for line in block:
        if line.startswith(SECTION_PREFIX):
            name = line[len(SECTION_PREFIX):].strip()
            if name in FIELD_TABLE_KEYS:
                break
            state = {"request": name, "summary": "", "takes": None, "answered_by": "", "why": None}
            sections.append(state)
            continue
        if state is None:
            continue
        stripped = line.strip()
        if stripped.startswith(REQUEST_TAKES_PREFIX):
            rest = stripped[len(REQUEST_TAKES_PREFIX):]
            state["takes"] = ([] if rest == REQUEST_NO_FIELDS
                              else [part.strip() for part in rest.split(",") if part.strip()])
        elif stripped.startswith(REQUEST_ANSWERED_BY_PREFIX):
            state["answered_by"] = stripped[len(REQUEST_ANSWERED_BY_PREFIX):]
        elif stripped.startswith(REQUEST_WHY_PREFIX):
            state["why"] = stripped[len(REQUEST_WHY_PREFIX):]
        elif stripped and not state["summary"]:
            state["summary"] = stripped
    return sections


def table_by_header(text, header):
    """按表头那一行找表 -> 数据行（每行已反转义）；表头不在 -> None。"""
    lines = text.splitlines()
    if header not in lines:
        return None
    rows = []
    for line in lines[lines.index(header) + 1:]:
        stripped = line.strip()
        if not stripped.startswith("|"):
            break
        if stripped in TABLE_HEADERS:
            continue
        rows.append([_uncell(cell) for cell in _split_row(stripped)])
    return rows


def field_table(text, key):
    """### <出口里那一把键> 之下的那张字段表 -> {名字: (必填那一格, 说明)}；那一节不在 -> None。"""
    lines = text.splitlines()
    heading = SECTION_PREFIX + key
    if heading not in lines:
        return None
    found = {}
    for line in lines[lines.index(heading) + 1:]:
        stripped = line.strip()
        if stripped.startswith(GROUP_PREFIX) or stripped.startswith(SECTION_PREFIX):
            break
        if not stripped.startswith("|") or stripped in TABLE_HEADERS:
            continue
        cells = [_uncell(cell) for cell in _split_row(stripped)]
        if len(cells) >= 3:
            found[cells[0]] = (cells[1], cells[2])
    return found


def number_rows(text):
    """那几条数那张表 -> {名字: 值}；表头不在 -> None。"""
    rows = table_by_header(text, NUMBER_TABLE_HEADER)
    if rows is None:
        return None
    return {row[0]: (row[1] if len(row) > 1 else "") for row in rows}


# ============================ 判据 ============================

def _skeleton_problems(prose, text):
    """那四节：一节不少、一节不多、顺序就是 DOC_SECTIONS（散文源那一份骨架也必须同一条）。"""
    return prose_forms.skeleton_problems(DOC_SECTIONS, prose, "control-port", text)


def _marker_problems(prose):
    """marker：每一个都在、都只出现一次；散文源里没有第二个不认识的 marker。"""
    problems = []
    counts = {}
    for line in prose:
        if not is_marker(line):
            continue
        name = marker_name(line)
        counts[name] = counts.get(name, 0) + 1
    for name in MARKERS:
        if counts.get(name, 0) != 1:
            problems.append("control-port-marker: the prose source carries the marker %s%s%s %d times,"
                            " expected exactly 1 (that is where the export renders that part)"
                            % (MARKER_PREFIX, name, MARKER_SUFFIX, counts.get(name, 0)))
    for name in sorted(set(counts) - set(MARKERS)):
        problems.append("control-port-marker: the prose source carries the marker %s%s%s, which this"
                        " renderer does not know (it knows: %s)"
                        % (MARKER_PREFIX, name, MARKER_SUFFIX, ", ".join(MARKERS)))
    return problems


def prose_number_problems(prose):
    """散文源里**一个数字都不许有**（那几条数与协议号因此写不进散文：它们由出口渲染）。"""
    return prose_forms.prose_number_problems(prose, "control-port")


def _prose_fence_problems(prose):
    """围栏块那两行成不成对（例外不许宽到盖住散文行；一个实现住在 prose_forms）。"""
    return prose_forms.prose_fence_problems(prose, "control-port")


def _prose_name_problems(prose, payload):
    """散文源里一个出口声明过的名字都不许有（写成反引号的那种 token 认；一个实现住在 prose_forms）。"""
    return prose_forms.prose_name_problems(prose, payload, "control-port")


def _prose_marker_problems(prose, payload):
    """散文里每一个行内 marker 的键都得在出口里找得到（一个实现住在 prose_forms）。"""
    return prose_forms.inline_problems(prose, payload, "control-port")


def _prose_table_problems(prose):
    """散文源里**一行表格都不许有**：表整段由出口渲染（名字只能经渲染进到文档里）。"""
    return prose_forms.prose_table_problems(prose, "control-port", TABLE_HEADERS)


def _protocol_problems(payload, text):
    protocol = str(control_port_block(payload).get("protocol", ""))
    if not protocol:
        return ["control-port-protocol: the export reports no protocol at all, so the document cannot"
                " carry one"]
    found = text.count(protocol)
    if found == 1:
        return []
    return ["control-port-protocol: the document carries the protocol %r %d times, expected exactly 1"
            " (the one the export reports)" % (protocol, found)]


def _answered_by(row):
    return REQUEST_ANSWERED_BY_WIRE if row.get("skips_the_queue") else REQUEST_ANSWERED_BY_HOST


def _request_problems(payload, text):
    """那两条请求：名字双向、顺序 = 出口顺序、每条那一句逐字、它收的字段、谁答它（不排队的还说为什么）。"""
    wanted = {}
    order = []
    for row in control_port_requests(payload):
        name = str(row.get("type", ""))
        wanted[name] = row
        order.append(name)
    if not wanted:
        return ["control-port-requests: the export reports no request at all, so the document can only"
                " list nothing"]
    sections = request_sections(text)
    if sections is None:
        return ["control-port-requests: the document has no %r section (the export reports %d requests)"
                % (DOC_SECTIONS[2], len(wanted))]
    problems = []
    found = [section["request"] for section in sections]
    for name in sorted(set(wanted) - set(found)):
        problems.append("control-port-request-missing: the document has no section for the request %s,"
                        " which the export reports (expected one %r heading under %r)"
                        % (name, SECTION_PREFIX, DOC_SECTIONS[2]))
    for name in sorted(set(found) - set(wanted)):
        problems.append("control-port-request-extra: the document has a section for the request %s,"
                        " which the export does not report" % name)
    if set(found) == set(wanted) and found != order:
        problems.append("control-port-request-order: the document's request sections are %r and the"
                        " export declares them %r" % (found, order))
    for section in sections:
        row = wanted.get(section["request"])
        if row is None:
            continue
        name = section["request"]
        if section["summary"] != str(row.get("summary", "")):
            problems.append("control-port-request-summary: %s is documented as %r, the export says %r (the"
                            " one-sentence text is the export's, verbatim)"
                            % (name, section["summary"][:60], str(row.get("summary", ""))[:60]))
        takes = _takes_of(row)
        if section["takes"] != takes:
            problems.append("control-port-request-takes: %s is documented as taking %r, the export"
                            " declares %r" % (name, section["takes"], takes))
        answered_by = _answered_by(row)
        if section["answered_by"] != answered_by:
            problems.append("control-port-request-answered-by: %s is documented as answered by %r,"
                            " expected %r" % (name, section["answered_by"], answered_by))
        why = str(row.get("why", ""))
        if row.get("skips_the_queue"):
            if section["why"] != why:
                problems.append("control-port-request-why: %s is the request that does not queue and the"
                                " document says %r, the export says %r" % (name, section["why"], why))
        elif section["why"] is not None:
            problems.append("control-port-request-why: %s queues behind the host's thread and the document"
                            " still gives the reason %r" % (name, section["why"]))
    return problems


def _field_table_problems(payload, text):
    """每一张字段表：名字双向、每一格的必填标记与说明逐字。"""
    block = control_port_block(payload)
    problems = []
    for key in FIELD_TABLE_KEYS:
        wanted = _field_rows(block, key)
        if not wanted:
            problems.append("control-port-field-table: the export reports no %s at all, so the"
                            " document can only list nothing" % key)
            continue
        found = field_table(text, key)
        if found is None:
            problems.append("control-port-field-table: the document has no %s section (the export"
                            " reports %d fields, expected one %r heading)"
                            % (key, len(wanted), SECTION_PREFIX + key))
            continue
        wanted_names = [row[0] for row in wanted]
        for name in sorted(set(wanted_names) - set(found)):
            problems.append("control-port-field-missing: the document's %s table has no row for %s,"
                            " which the export declares" % (key, name))
        for name in sorted(set(found) - set(wanted_names)):
            problems.append("control-port-field-extra: the document's %s table has a row for %s,"
                            " which the export does not declare" % (key, name))
        if set(found) == set(wanted_names) and list(found) != wanted_names:
            problems.append("control-port-field-order: the document's %s table lists %r and the export"
                            " declares them %r" % (key, list(found), wanted_names))
        for name, required, meaning in wanted:
            if name not in found:
                continue
            if found[name] != (required, meaning):
                problems.append("control-port-field-drift: %s of %s is documented as (required, what"
                                " it means) = %r, the export declares %r"
                                % (name, key, found[name], (required, meaning)))
    return problems


def _number_problems(payload, text):
    """那几条数：名字双向、值逐字；而且文档里**每一个数字都是出口自己报过的**。"""
    wanted = control_port_numbers(payload)
    if not wanted:
        return ["control-port-numbers: the export reports no limit and no constant at all, so the"
                " document can only list nothing"]
    found = number_rows(text)
    problems = []
    if found is None:
        problems.append("control-port-numbers: the document has no numbers table (%r)"
                        % NUMBER_TABLE_HEADER)
    else:
        for name in sorted(set(wanted) - set(found)):
            problems.append("control-port-number-missing: the document's numbers table has no row for"
                            " %s, which the export reports" % name)
        for name in sorted(set(found) - set(wanted)):
            problems.append("control-port-number-extra: the document's numbers table has a row for %s,"
                            " which the export does not report" % name)
        for name in sorted(set(wanted) & set(found)):
            if str(found[name]) != wanted[name]:
                problems.append("control-port-number-drift: %s is documented as %r, the export reports"
                                " %r" % (name, str(found[name]), wanted[name]))
    #   文档里出现的**每一个数字**都必须是出口自己带着的那个：手写一格数就会在这里红。
    allowed = set(DIGITS.findall(json.dumps(payload)))
    for number in sorted(set(DIGITS.findall(text)) - allowed):
        problems.append("control-port-number-not-declared: the document carries the number %s, which"
                        " the machine-readable export does not report anywhere" % number)
    return problems


def the_two_promises(text):
    """那一份文档必须说得出的两件事（判**集合与行为**，不判句子怎么写）-> [点名的行]。

    ① **跑脚本那条路每个宿主都服务**：这一版只有一份声明，两条请求都是每个宿主的 —— 那一节必须
       在那儿，而且它答的是宿主那条线程（脚本要跑在这个会话上，串行队列一次一条）；
    ② **停掉正在跑的活只有那一条请求**：那一节必须答的是端口线程那一封（宿主那条线程卡住时它照
       答）。出口把那一格翻掉，这一份就跟不下去，这里点名它。
    """
    problems = []
    sections = request_sections(text)
    if sections is None:
        return ["control-port-request-answered-by: the document has no %r section at all, so neither the"
                " script path nor the request that stops a run is rendered anywhere" % DOC_SECTIONS[2]]
    found = {section["request"]: section for section in sections}
    section = found.get(SCRIPT_PATH)
    if section is None:
        problems.append("control-port-script-path: the document has no section for the request %s, which"
                        " runs Python in this host's session - and a host with no window serves it too"
                        % SCRIPT_PATH)
    elif section["answered_by"] != REQUEST_ANSWERED_BY_HOST:
        problems.append("control-port-script-path: %s is documented as answered by %r, and it has to be"
                        " %r: it runs Python in this host's session, one request at a time"
                        % (SCRIPT_PATH, section["answered_by"], REQUEST_ANSWERED_BY_HOST))
    section = found.get(THE_ONE_REQUEST_THAT_STOPS_A_RUN)
    if section is None:
        problems.append("control-port-the-one-cancel: the document has no section for the request %s,"
                        " which is the one request that stops work already running"
                        % THE_ONE_REQUEST_THAT_STOPS_A_RUN)
    elif section["answered_by"] != REQUEST_ANSWERED_BY_WIRE:
        problems.append("control-port-the-one-cancel: %s is documented as answered by %r, and it has to"
                        " be %r: it is the one request that stops work already running, so it answers"
                        " while the host's thread is stuck inside it"
                        % (THE_ONE_REQUEST_THAT_STOPS_A_RUN, section["answered_by"],
                           REQUEST_ANSWERED_BY_WIRE))
    return problems


def control_port_doc_problems(payload, text, prose=None):
    """文档 == 那个出口（外加散文源那几条结构上的规矩）。-> [点名的行]（空 = 一致）。"""
    lines = prose_lines() if prose is None else [str(line) for line in prose]
    problems = []
    problems += _skeleton_problems(lines, text)
    problems += _marker_problems(lines)
    problems += _prose_fence_problems(lines)
    problems += prose_number_problems(lines)
    problems += _prose_table_problems(lines)
    problems += _prose_name_problems(lines, payload)
    problems += _prose_marker_problems(lines, payload)
    problems += _protocol_problems(payload, text)
    problems += _request_problems(payload, text)
    problems += _field_table_problems(payload, text)
    problems += _number_problems(payload, text)
    problems += the_two_promises(text)
    return problems


if __name__ == "__main__":
    import sys

    payload = json.load(io.open(sys.argv[1], encoding="utf-8"))
    sys.stdout.write(control_port_doc_text(payload))
