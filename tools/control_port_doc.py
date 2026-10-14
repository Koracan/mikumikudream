#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""包内那份控制端口文档：**渲染**与**判据**用的同一个形状（一份实现）。

它整份内容只来自两处：--api-json 报的那一块 control_port（协议号 / 逐 op 表 / 请求字段表 /
响应字段表 / 六张块表 / 三条限额与那两个只在实现里存在过的常量），以及与渲染器**并排**的散文源
tools/control_port_prose.md（骨架那十节，以及出口给不出的那几句话）。**没有生成时间、没有绝对
路径、恒 LF**，所以同一次构建渲染两次逐字节相同 —— 它才能进便携包而不让包变得不可复现。

为什么"渲染"与"判据"必须共用这一份：文档是从出口渲染的，所以"加一条 op / 一个字段忘了写文档"
只可能以**另一种**方式发生（判据读的是另一套解析）。两套形状各写一份的话，"文档漏了一条"永远判
不出来 —— 于是这里给出 control_port_doc_problems(payload, text)：它把文档解析回结构，与出口
**双向**对账（少一条 op / 多一条 op、少一个字段 / 多一个字段、摘要或说明漂了、少一条数、协议号多
了一处，都点名是哪一条）。

散文源那一条规矩是**结构上成立**的：散文里没有一条名字、也没有一个数字 —— 名字与数字整段由出口
注入（marker 那一行被替换成渲染出来的那一段），所以"散文复述了出口已经声明的东西"在判据上表现为
三类红：marker 之外**一个数字都不许有**（那几条数与协议号因此写不进去）、散文里**一行表格都不许
有**（名字只能经渲染进到文档里），以及**名字必须来自出口**（散文源里写成反引号的那种 token 认，
对照集合由出口构造：出口声明过的名字一个都不许手写，要写它就用注入）。同一份出口渲染两次逐字节
相同那一条，靠的是"没有时间戳、没有绝对路径、行尾恒 LF"。

那四条判据（骨架对账 / 不许有数字 / 不许有表格行 / 名字必须来自出口）与那一处**行内**注入
（`{{类:键}}`：句子中间点名与报一个数，回填出口自己报的那一个名字 / 那一个数）今天住在
tools/prose_forms.py，**三份散文源与三个渲染器共读那一处实现**：这一份是先例，另外两份（那份 Python
API 文档与 SKILL）照同一条形状收严。围栏代码块是那四条里唯一的例外（那段示例真的会被跑，里面的
数字与代码里的名字不判；例外不许宽出围栏块之外）。

用法：

    text = control_port_doc_text(payload)                 # 打包时写进暂存目录（票 04 那一张清单读它）
    problems = control_port_doc_problems(payload, text)   # 判据（空列表 = 一致）
"""

import io
import json
import os
import re

import prose_forms

# ---- 包内那一份住在哪儿（与那份 Python API 文档、SKILL 同层）----

#: 包内路径：与 README 同层的一个目录（docs/）。
CONTROL_PORT_DOC_DIR = "docs"
CONTROL_PORT_DOC_NAME = "CONTROL-PORT.md"
CONTROL_PORT_DOC_PATH = "%s/%s" % (CONTROL_PORT_DOC_DIR, CONTROL_PORT_DOC_NAME)

#: 生成器键（打包脚本按它认"这一份是渲染出来的"；票 04 那一张随包文本表读的就是它）。
GENERATED_CONTROL_PORT_DOC = "control-port"

#: 散文源：与渲染器**并排**（不是 docs/：那里只讲环境与构建）。它写骨架那十节与出口给不出的那几句
#: 话；名字与数字**一行都不在这里**，它们由下面的 marker 从出口注入。
PROSE_NAME = "control_port_prose.md"
PROSE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), PROSE_NAME)

# ---- 骨架（十节，顺序 = 散文源的顺序；渲染与判据读的是这一个常量）----
#
#   为什么另有一份常量：散文源给出**顺序**（它读起来是一条线：先是什么、再一次对话的形状、…），
#   而"这就是那十节、一节不少一节不多一个顺序"这句话得由判据说得出来。两边都有 ⇒ 在散文源里挪
#   一节而没挪这里，红的是"骨架"那一条。
DOC_SECTIONS = (
    "## What this is",
    "## One conversation",
    "## Writing a request",
    "## The requests",
    "## What a response looks like",
    "## Queueing and busy",
    "## Control-class requests",
    "## Exit codes",
    "## When a request is wrong",
    "## Three facts about this port",
)
GROUP_PREFIX = "## "
SECTION_PREFIX = "### "

# ---- marker：散文源里"这里整段由出口渲染" ----
#
#   一行的形状是 {{名字}}。九个表名**就是出口里的键名**（request_fields / response_fields /
#   widget_fields / phase_fields / window_fields / status_fields / limit_fields /
#   control_absent_fields / control_block_fields）：
#   于是"这一张表"在出口里、在渲染里、在判据里是同一个名字，不需要第二份对照表。
MARKER_PREFIX = prose_forms.MARKER_PREFIX
MARKER_SUFFIX = prose_forms.MARKER_SUFFIX
FIELD_TABLE_KEYS = ("request_fields", "response_fields", "widget_fields", "phase_fields",
                    "window_fields", "status_fields", "limit_fields", "control_absent_fields",
                    "control_block_fields")
#: 出口里那两把数的键（名字由出口的形状钉住，见 src/cli/api_json.h）：连接上限与轮询间隔。
NUMBER_KEYS = ("max_clients", "poll_interval_ms")
MARKERS = ("protocol", "numbers", "ops", "control_ops", "exit_codes") + FIELD_TABLE_KEYS

# ---- 文档的形状（渲染写、判据读，同一组常量）----

PROTOCOL_PREFIX = "protocol: "
FIELD_TABLE_HEADER = "| field | required | what it means |"
FIELD_TABLE_RULE = "|---|---|---|"
NUMBER_TABLE_HEADER = "| number | value | what it decides |"
NUMBER_TABLE_RULE = "|---|---|---|"
CONTROL_OP_TABLE_HEADER = "| op | takes | why it cannot wait for the window's thread |"
CONTROL_OP_TABLE_RULE = "|---|---|---|"
EXIT_CODE_TABLE_HEADER = "| code | outcomes | meaning |"
EXIT_CODE_TABLE_RULE = "|---|---|---|"

#: 逐 op 每一节的那几行：标题 = op 名，接着是出口那一句 summary（逐字），再是它收哪几个请求字段与
#: 它走哪一封信封（control == true 的走控制类）。
OP_TAKES_PREFIX = "- request fields it takes: "
OP_ENVELOPE_PREFIX = "- envelope: "
OP_WHY_PREFIX = "- why it cannot wait for the window's thread: "
#: 一个字段都不收的那一条写什么（与"收零个字段"是同一句话）。
OP_NO_FIELDS = "(none)"
#: 两封信封：控制类由端口线程直接答，其余的在窗口线程上排队。
OP_ENVELOPE_CONTROL = "the wire thread - it answers without waiting for the window"
OP_ENVELOPE_WINDOW = "the window's thread - it queues behind whatever is running"

#: 那两条常量的"它决定什么"：出口只有名字与值（那三条限额的说明在出口的 limit_fields 里），
#: 所以这两句写在这里 —— 它们是渲染器自己的文本，与出口里那些名字/数字不是同一类东西。
NUMBER_MEANINGS = {
    "max_clients": "how many connections may be open at the same time; the one that does not fit"
                   " is refused by name",
    "poll_interval_ms": "how often the wire thread looks at its sockets and at its queue",
}

#: 判据按这几行把"散文里长出了一张表"判出来（与 skill_doc 对它的散文源是同一条规矩）。
TABLE_HEADERS = (FIELD_TABLE_HEADER, FIELD_TABLE_RULE, NUMBER_TABLE_HEADER, NUMBER_TABLE_RULE,
                 CONTROL_OP_TABLE_HEADER, CONTROL_OP_TABLE_RULE, EXIT_CODE_TABLE_HEADER,
                 EXIT_CODE_TABLE_RULE)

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

#: 出口里那两块的名字：算子层那一半（每个前端都有）与界面层那一半（只有真的有那一层的前端才报）。
OPERATOR_HALF_KEY = "control_port"
INTERFACE_HALF_KEY = "control_port_interface"


def control_port_block(payload):
    """出口里 control_port 那一块（算子层那一半）；不是对象 -> 空字典（判据按空报"缺一块"）。"""
    block = (payload or {}).get(OPERATOR_HALF_KEY)
    return block if isinstance(block, dict) else {}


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


def control_port_ops(payload):
    """出口里逐 op 表那几行：**两半合起来**（顺序 = 出口报出来的顺序）。

    出口按"这个前端有哪几层"报两张 op 表：算子层那一半（control_port.ops，每个前端都有）与界面层
    那一半（control_port_interface.ops，只有真的有那一层的前端才报）。文档是**一份**文档，所以它列的
    是两半的并 —— 少了界面层那一半的渲染在"这一版这个前端有什么"上就说漏了；而"文档里那几节"与
    "出口里那几行"之间的双向对账（见 control_port_doc_problems）读的也是这一处，于是两半不会只
    渲染一半。没有界面层的那个前端里第二张表**整个缺席**，并集因此就是算子层那一半。
    """
    rows = []
    for key in (OPERATOR_HALF_KEY, INTERFACE_HALF_KEY):
        half = (payload or {}).get(key)
        ops = half.get("ops") if isinstance(half, dict) else None
        if isinstance(ops, list):
            rows += [row for row in ops if isinstance(row, dict)]
    return rows


def control_port_numbers(payload):
    """出口里那几条数 -> {名字: 值}：三条限额（名字从 limit_fields 读）＋连接上限与轮询间隔。

    名字与值都来自出口，所以"文档里那几个数"与"这一跑真的在用哪几个数"不可能漂成两份。
    """
    block = control_port_block(payload)
    limits = block.get("limits") if isinstance(block.get("limits"), dict) else {}
    numbers = {}
    for field in _field_rows(block, "limit_fields"):
        numbers[field[0]] = str(limits.get(field[0], ""))
    for key in NUMBER_KEYS:
        numbers[key] = str(block.get(key, ""))
    return numbers


# ============================ 渲染 ============================

def prose_lines():
    """散文源的每一行（**按 splitlines() 归一化**：渲染结果不随检出行尾变）。

    读的是字节再按行拆：CRLF 的检出与 LF 的检出渲染出**同一串**字节，所以这一份不需要仓库根的
    行尾规则（那正是 ADR-0016 禁止的那条通配）。散文源不在 ⇒ 抛（点名路径）：那说明打包器少了一
    半输入，不能悄悄渲染出一份没有骨架的文档。
    """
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
    """那几条数：三条限额（名字 / 值 / 说明都来自出口）＋连接上限与轮询间隔（名字 / 值来自出口）。"""
    block = control_port_block(payload)
    meanings = {field[0]: field[2] for field in _field_rows(block, "limit_fields")}
    rows = []
    for name, value in sorted(control_port_numbers(payload).items()):
        rows.append((name, value, meanings.get(name, NUMBER_MEANINGS.get(name, ""))))
    return _table(NUMBER_TABLE_HEADER, NUMBER_TABLE_RULE, rows)


def _field_table_lines(payload, key):
    """一张字段表：标题 = 出口里那一把键的名字，表体整段从出口渲染（名字 / 必填 / 说明）。"""
    return ([SECTION_PREFIX + key, ""]
            + _table(FIELD_TABLE_HEADER, FIELD_TABLE_RULE,
                     _field_rows(control_port_block(payload), key)))


def _op_section_lines(payload):
    """逐 op 那几节：标题 = op 名，介绍 = 出口那一句 summary（逐字），再是字段与信封这两行。"""
    out = []
    for row in control_port_ops(payload):
        takes = [str(item) for item in (row.get("takes") or [])]
        out.append(SECTION_PREFIX + str(row.get("op", "")))
        out.append("")
        out.append(str(row.get("summary", "")))
        out.append("")
        out.append(OP_TAKES_PREFIX + (", ".join(takes) if takes else OP_NO_FIELDS))
        out.append(OP_ENVELOPE_PREFIX
                   + (OP_ENVELOPE_CONTROL if row.get("control") else OP_ENVELOPE_WINDOW))
        if row.get("control"):
            out.append(OP_WHY_PREFIX + str(row.get("why", "")))
        out.append("")
    while out and not out[-1].strip():
        out.pop()
    return out


def _control_op_lines(payload):
    """控制类那几条：那些 control == true 的行（一张表，出口里那几格原样）。"""
    rows = []
    for row in control_port_ops(payload):
        if not row.get("control"):
            continue
        takes = [str(item) for item in (row.get("takes") or [])]
        rows.append((str(row.get("op", "")),
                     ", ".join(takes) if takes else OP_NO_FIELDS,
                     str(row.get("why", ""))))
    return _table(CONTROL_OP_TABLE_HEADER, CONTROL_OP_TABLE_RULE, rows)


def _exit_code_lines(payload):
    rows = []
    for entry in (payload or {}).get("exit_codes") or []:
        if not isinstance(entry, dict):
            continue
        rows.append((str(entry.get("code", "")), str(entry.get("outcomes", "")),
                     str(entry.get("meaning", ""))))
    return _table(EXIT_CODE_TABLE_HEADER, EXIT_CODE_TABLE_RULE, rows)


def _marker_lines(payload, name):
    """一个 marker 换成的那几行（**整段**来自出口；名字不认识 -> 抛并点名）。"""
    if name == "protocol":
        return _protocol_lines(payload)
    if name == "numbers":
        return _number_lines(payload)
    if name == "ops":
        return _op_section_lines(payload)
    if name == "control_ops":
        return _control_op_lines(payload)
    if name == "exit_codes":
        return _exit_code_lines(payload)
    if name in FIELD_TABLE_KEYS:
        return _field_table_lines(payload, name)
    raise ValueError("the prose source of the control-port document carries the marker %s%s%s, which"
                     " this renderer does not know (it knows: %s)"
                     % (MARKER_PREFIX, name, MARKER_SUFFIX, ", ".join(MARKERS)))


def doc_lines(payload, prose=None):
    """整份文档的每一行：散文源 + 每个 marker 换成的那一段（顺序 = 散文源那一份骨架的顺序）。

    prose 给定则用给定那一份（判据的反证用它，不必去改磁盘上的散文源）；不给则读散文源那一个文件。
    """
    lines = prose_lines() if prose is None else [str(line) for line in prose]
    out = []
    for line in lines:
        if is_marker(line):
            out += _marker_lines(payload, marker_name(line))
        else:
            #   行内那一处注入（`{{类:键}}`，见 prose_forms.expand_inline）：这一份散文源今天一个名字
            #   与一个数字都没写，所以这里今天什么都不换 —— 形状照样接上，三份散文源同一处实现。
            out.append(prose_forms.expand_inline(payload, line))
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


def op_sections(text):
    """## The requests 之下逐 op 那几节 -> [{op, summary, takes, envelope, why}]（顺序 = 文档里）。

    那一节不在 -> None。一节 = ### 标题 + 第一个非空行（出口那一句 summary）+ 那两行（收哪几个
    字段 / 走哪一封信封）+（控制类才有）那一句为什么。这就是"文档漏了一条 op / 少了一个字段 / 走错
    了信封"能被判出来的那一半。
    """
    block = group_lines(text, DOC_SECTIONS[3])
    if block is None:
        return None
    sections = []
    state = None
    for line in block:
        if line.startswith(SECTION_PREFIX):
            state = {"op": line[len(SECTION_PREFIX):].strip(), "summary": "", "takes": None,
                     "envelope": "", "why": None}
            sections.append(state)
            continue
        if state is None:
            continue
        stripped = line.strip()
        if stripped.startswith(OP_TAKES_PREFIX):
            rest = stripped[len(OP_TAKES_PREFIX):]
            state["takes"] = ([] if rest == OP_NO_FIELDS
                              else [part.strip() for part in rest.split(",") if part.strip()])
        elif stripped.startswith(OP_ENVELOPE_PREFIX):
            state["envelope"] = stripped[len(OP_ENVELOPE_PREFIX):]
        elif stripped.startswith(OP_WHY_PREFIX):
            state["why"] = stripped[len(OP_WHY_PREFIX):]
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


def exit_code_rows(text):
    """退出码那张表 -> [(code, outcomes, meaning)]；表头不在 -> None。"""
    rows = table_by_header(text, EXIT_CODE_TABLE_HEADER)
    if rows is None:
        return None
    return [(row[0], row[1] if len(row) > 1 else "", row[2] if len(row) > 2 else "")
            for row in rows]


def number_rows(text):
    """那几条数那张表 -> {名字: 值}；表头不在 -> None。"""
    rows = table_by_header(text, NUMBER_TABLE_HEADER)
    if rows is None:
        return None
    return {row[0]: (row[1] if len(row) > 1 else "") for row in rows}


# ============================ 判据 ============================

def _skeleton_problems(prose, text):
    """那十节：一节不少、一节不多、顺序就是 DOC_SECTIONS（散文源那一份骨架也必须同一条）。

    一个实现住在 prose_forms.skeleton_problems（三份散文源共用）：这里只把这份节表与这两个读法接上去。
    """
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
    """散文源里**一个数字都不许有**（那几条数与协议号因此写不进散文：它们由出口渲染）。

    这是"散文不许手写那一格数"那一半：协议号里也有一个数字，所以同一条判据连着协议号一起判。
    一个实现住在 prose_forms.prose_number_problems（三份散文源共用）；反证见
    tests/test_84_api_json_documents.py 的 TheControlPortDocumentCounterProofTest。
    """
    return prose_forms.prose_number_problems(prose, "control-port")


def _prose_fence_problems(prose):
    """围栏块那两行成不成对（例外不许宽到盖住散文行；一个实现住在 prose_forms）。"""
    return prose_forms.prose_fence_problems(prose, "control-port")


def _prose_name_problems(prose, payload):
    """散文源里一个出口声明过的名字都不许有（写成反引号的那种 token 认；一个实现住在 prose_forms）。

    这一份散文源今天一个反引号 token 都没有（名字与数字整段由出口渲染）—— 它是"零名字"那一半的
    先例；判据照样接上：谁往散文里写回一个名字（例如 `kill`）就红并点名那一行与那个名字。
    """
    return prose_forms.prose_name_problems(prose, payload, "control-port")


def _prose_marker_problems(prose, payload):
    """散文里每一个行内 marker 的键都得在出口里找得到（一个实现住在 prose_forms）。

    这一份散文源今天一个行内 marker 都没有；判据照样接上：谁写一个出口不报的键进去，那一条就红
    并点名那一行与那个键。
    """
    return prose_forms.inline_problems(prose, payload, "control-port")


def _prose_table_problems(prose):
    """散文源里**一行表格都不许有**：表整段由出口渲染（名字只能经渲染进到文档里）。

    一个实现住在 prose_forms.prose_table_problems（三份散文源共用；表头那一组常量由这边给，
    因为"这一份文档有哪几张表"是这份渲染器的事实）。
    """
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


def _op_problems(payload, text):
    """逐 op：名字双向、顺序 = 出口顺序、每条那一句逐字、它收的字段、它走的信封（控制类的还说为什么）。"""
    wanted = {}
    order = []
    for row in control_port_ops(payload):
        name = str(row.get("op", ""))
        wanted[name] = row
        order.append(name)
    if not wanted:
        return ["control-port-ops: the export reports no op at all, so the document can only list"
                " nothing"]
    sections = op_sections(text)
    if sections is None:
        return ["control-port-ops: the document has no %r section (the export reports %d requests)"
                % (DOC_SECTIONS[3], len(wanted))]
    problems = []
    found = [section["op"] for section in sections]
    for name in sorted(set(wanted) - set(found)):
        problems.append("control-port-op-missing: the document has no section for the request %s,"
                        " which the export reports (expected one %r heading under %r)"
                        % (name, SECTION_PREFIX, DOC_SECTIONS[3]))
    for name in sorted(set(found) - set(wanted)):
        problems.append("control-port-op-extra: the document has a section for the request %s, which"
                        " the export does not report" % name)
    if set(found) == set(wanted) and found != order:
        problems.append("control-port-op-order: the document's request sections are %r and the export"
                        " declares them %r" % (found, order))
    for section in sections:
        row = wanted.get(section["op"])
        if row is None:
            continue
        name = section["op"]
        if section["summary"] != str(row.get("summary", "")):
            problems.append("control-port-op-summary: %s is documented as %r, the export says %r (the"
                            " one-sentence text is the export's, verbatim)"
                            % (name, section["summary"][:60], str(row.get("summary", ""))[:60]))
        takes = [str(item) for item in (row.get("takes") or [])]
        if section["takes"] != takes:
            problems.append("control-port-op-takes: %s is documented as taking %r, the export declares"
                            " %r" % (name, section["takes"], takes))
        envelope = OP_ENVELOPE_CONTROL if row.get("control") else OP_ENVELOPE_WINDOW
        if section["envelope"] != envelope:
            problems.append("control-port-op-envelope: %s is documented with the envelope %r, expected"
                            " %r" % (name, section["envelope"], envelope))
        why = str(row.get("why", ""))
        if row.get("control"):
            if section["why"] != why:
                problems.append("control-port-op-why: %s is a control-class request and the document"
                                " says %r, the export says %r" % (name, section["why"], why))
        elif section["why"] is not None:
            problems.append("control-port-op-why: %s is not a control-class request and the document"
                            " still gives the reason %r" % (name, section["why"]))
    return problems


def _field_table_problems(payload, text):
    """每一张字段表：名字双向、每一格的必填标记与说明逐字（请求 / 响应 / 六张块表同一个形状）。"""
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


def _control_class_problems(payload, text):
    """控制类那一张表：那些 control == true 的行双向（名字 / 它收的字段 / 为什么不能等窗口线程）。"""
    wanted = []
    for row in control_port_ops(payload):
        if not row.get("control"):
            continue
        takes = [str(item) for item in (row.get("takes") or [])]
        wanted.append((str(row.get("op", "")), ", ".join(takes) if takes else OP_NO_FIELDS,
                       str(row.get("why", ""))))
    if not wanted:
        return ["control-port-control-ops: the export reports no control-class request at all (nothing"
                " answers while the window's thread is stuck), so the document can only list nothing"]
    rows = table_by_header(text, CONTROL_OP_TABLE_HEADER)
    if rows is None:
        return ["control-port-control-ops: the document has no control-class table (%r)"
                % CONTROL_OP_TABLE_HEADER]
    problems = []
    found = [tuple(row[:3]) for row in rows]
    wanted_names = [row[0] for row in wanted]
    found_names = [row[0] for row in found]
    for name in sorted(set(wanted_names) - set(found_names)):
        problems.append("control-port-control-op-missing: the document's control-class table has no"
                        " row for %s, which the export reports as control-class" % name)
    for name in sorted(set(found_names) - set(wanted_names)):
        problems.append("control-port-control-op-extra: the document's control-class table has a row"
                        " for %s, which the export does not report as control-class" % name)
    for wanted_row in wanted:
        for found_row in found:
            if found_row[0] != wanted_row[0]:
                continue
            if found_row != wanted_row:
                problems.append("control-port-control-op-drift: %s is documented as (takes, why) = %r,"
                                " the export declares %r"
                                % (wanted_row[0], found_row[1:], wanted_row[1:]))
    return problems


def _exit_code_problems(payload, text):
    """退出码那张表：那四个码与每条的 outcomes / meaning 逐字（出口那一张就是它的唯一来源）。"""
    wanted = []
    for entry in (payload or {}).get("exit_codes") or []:
        if isinstance(entry, dict):
            wanted.append((str(entry.get("code", "")), str(entry.get("outcomes", "")),
                           str(entry.get("meaning", ""))))
    if not wanted:
        return ["control-port-exit-codes: the export reports no exit code at all"]
    rows = exit_code_rows(text)
    if rows is None:
        return ["control-port-exit-codes: the document has no exit-code table (%r)"
                % EXIT_CODE_TABLE_HEADER]
    problems = []
    wanted_names = [row[0] for row in wanted]
    found_names = [row[0] for row in rows]
    for name in sorted(set(wanted_names) - set(found_names)):
        problems.append("control-port-exit-code-missing: the document's exit-code table has no row for"
                        " the code %s, which the export reports" % name)
    for name in sorted(set(found_names) - set(wanted_names)):
        problems.append("control-port-exit-code-extra: the document's exit-code table has a row for"
                        " the code %s, which the export does not report" % name)
    for wanted_row in wanted:
        for found_row in rows:
            if found_row[0] != wanted_row[0]:
                continue
            if found_row[1:] != wanted_row[1:]:
                problems.append("control-port-exit-code-drift: the code %s is documented as %r, the"
                                " export declares %r" % (wanted_row[0], found_row[1:], wanted_row[1:]))
    return problems


def control_port_doc_problems(payload, text, prose=None):
    """文档 == 那个出口（外加散文源那两条结构上的规矩）。-> [点名的行]（空 = 一致）。

    每一条都说清判了什么 / 期望 / 实际：骨架那十节、出口里每一条 op（名字双向、顺序、逐字摘要、
    它收的字段、它走的信封）、每一张字段表（名字双向、必填与说明逐字）、那几条数与每一个数字、
    控制类那一张表、退出码那一张表、协议号恰好一处。

    散文源那几条：整段 marker 每一个恰好一次、围栏块成对、一个数字都不许有（那几条数与协议号因此
    写不进散文里）、一行表格都不许有、一个出口声明过的名字都不许写成反引号 token、每一个行内 marker
    的键都在出口里找得到。prose 给定则判给定那一份（反证用它）。
    """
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
    problems += _op_problems(payload, text)
    problems += _field_table_problems(payload, text)
    problems += _number_problems(payload, text)
    problems += _control_class_problems(payload, text)
    problems += _exit_code_problems(payload, text)
    return problems


if __name__ == "__main__":
    import sys

    payload = json.load(io.open(sys.argv[1], encoding="utf-8"))
    sys.stdout.write(control_port_doc_text(payload))
