#!/usr/bin/env python3
"""机器可读的那一份出口（`mmdm --api-json`）与它身上判的那几件事。

判的是行为与集合，不是措辞：

* **只读**：跑它不执行任何算子、不在磁盘上留任何文件（与 --version / --python-info 同族），
  多给一个参数按「拒绝」处理（退出码 2，且 stdout 一个字节都不许有）。
* **名字集合**：出口里的算子名集合 == `mmdm --help` 列出的入口集合（双向）。
  （内部入口今天也列在 CLI 的帮助里 —— 那 21 个名字是既有判据钉着的兼容性承诺，见
  tests/test_27_invalid_params_exit_code.py；所以这里判「同一个集合」，而可见/内部的划分
  由另一条用例拿注册表单测二进制的那份期望来对账。）
* **逐算子参数集合**：出口里每个算子的参数名集合 == `mmdm --help <算子>` 渲染的那张表（双向，
  连 required / takes-value 两个标记一起对）。
* **可见性**：内部集合 == 注册表单测二进制报的「exactly the acceptance instruments are internal」。
* **是否需要执行上下文**：需要上下文的集合 == 单测二进制报的「exactly these entries declare a poll」，
  且每个算子的 requires_context 与它那几位 context_requirements 自洽。
* **退出码**：四个码各出现一次，且 == 单测二进制与 CLI 实测的那一套（0/1/2/3 都能在命令行上打到）。
* **拒绝类型**：出口报的那些类名与入口名在**真的那个** mmdm 模块里逐个存在（不是抄一份名字）。
* **文档渲染**：从这份出口渲染出来的那份 Python API 文档逐字节稳定、版本字面量只有一处、
  没有绝对路径、没有日期、行尾恒 LF；以及它与出口**双向**对账（反证见 CounterProofTest）。
* **会话命令那一族**：出口里那一块 `session`（逐条：名字 / 参数名 / 一句英文接口文本）== 声明表
  （判据自己从 `src/cli/embedded_python.cpp` 里读）== 文档那一个 `## Session commands` 一节，
  三份双向；另有一份不在这条链上的读数 —— 执行器真的实现过哪几条，出口与文档都不许漏掉它
  （反证见 TheSessionFamilyCounterProofTest：剥掉一条时这几条判据都红并点名它）。
* **控制端口那一块**：出口多出 `control_port`（协议号 / 逐 op 表 / 请求与响应字段表 / 六张块表 /
  三条限额与连接上限、轮询间隔）—— 那一块是控制端口自己的词汇表，形状与自洽在这里判（线那一侧
  的行为由 tests/test_92 判；名字的另一份期望值也不在这里抄）。
"""
import ast
import copy
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import api_doc       # noqa: E402
import control_port_doc   # noqa: E402
import portable_common as common   # noqa: E402
import skill_doc     # noqa: E402
import hashing       # noqa: E402

# 判据自己那两条共用读法（帮助的入口清单与逐算子参数表）：从既有模块借，**不抄一份**。
from test_27_invalid_params_exit_code import global_help_operators  # noqa: E402
from test_27_invalid_params_exit_code import help_param_table  # noqa: E402
from test_83_operator_declarations import run_unit  # noqa: E402
from test_91_console_and_executor import read_declared_session_commands  # noqa: E402

import tmp_root

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(BUILD, "mmdm.exe")
TMP = tmp_root.tmp_dir("t84-api-json")

API_SCHEMA = "mmdm.api/2"
#: 退出码那四个值（判据自己写一份期望：它来自 ADR-0024 那张表，不是被测代码造出来的）。
EXIT_CODES = (0, 1, 2, 3)
#: 单测二进制里那两份声明集合的标记（名字的**另一份**期望值在那里）。
UNIT_DECL_MARKERS = {
    "poll": "exactly these entries declare a poll (",
    "internal": "exactly the acceptance instruments are internal (",
}
#: 单测二进制里那张退出码表的那一行。
UNIT_CODES_LINE = "one status -> exit code table (0 judged yes / 1 judged no / 2 refused / 3 no entry)"


def run_mmdm(*argv, cwd=None, timeout=900):
    os.makedirs(TMP, exist_ok=True)
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=cwd or ROOT)


def text_of(proc):
    return (proc.stdout or "") + (proc.stderr or "")


def empty_cwd(name):
    path = os.path.join(TMP, name)
    shutil.rmtree(path, ignore_errors=True)
    os.makedirs(path, exist_ok=True)
    return path


def api_exit(*argv, cwd=None):
    proc = run_mmdm("--api-json", *argv, cwd=cwd)
    return proc, json.loads(proc.stdout)


#: 出口里 control_port 那一块的键（键序写死在 src/cli/api_json.h 那张形状里：这里只钉有哪几把）。
CONTROL_PORT_KEYS = ("protocol", "ops", "request_fields", "response_fields", "widget_fields",
                     "phase_fields", "status_fields", "limit_fields", "control_absent_fields",
                     "control_block_fields", "limits", "max_clients", "poll_interval_ms")
#: 逐 op 表每一行的五格：op 名 / 一句英文接口文本 / 它收的请求字段 / 是不是控制类 / 为什么必须在那一类。
CONTROL_PORT_OP_KEYS = ("op", "summary", "takes", "control", "why")
#: 一份字段的声明那三格（请求字段 / 响应字段 / 六张块表**同一个形状**）。
CONTROL_PORT_FIELD_KEYS = ("name", "required", "meaning")
#: 那三条限额的键（端口文件与每个响应里印的就是这一组名字）。
CONTROL_PORT_LIMIT_KEYS = ("max_request_bytes", "client_timeout_ms", "send_timeout_ms")
#: 六张块表在出口里的键名（控件 / 相位 / 状态位 / 限额 / 控制类缺席 / 控制类多出）。
CONTROL_PORT_TABLES = ("widget_fields", "phase_fields", "status_fields", "limit_fields",
                       "control_absent_fields", "control_block_fields")


def field_table_problems(label, table):
    """一张字段表：每条一个对象、三格（名字 / 必填 / 一句说明），名字不重、说明非空。

    三格是**同一个形状**：请求字段、响应字段与六张块表都经这一条判（摆成一样的第二处一定会漂），
    于是「一块表漏了说明」与「另一块多了第四格」在这里是同一件事。
    """
    problems = []
    if not isinstance(table, list) or not table:
        return ["%s: it is not a non-empty list of field declarations: %r" % (label, table)]
    seen = set()
    for row in table:
        if not isinstance(row, dict):
            problems.append("%s: a row is not an object (a bare name cannot carry what the field means):"
                            " %r" % (label, row))
            continue
        if set(row) != set(CONTROL_PORT_FIELD_KEYS):
            problems.append("%s: a row carries the keys %r, every field declaration carries %r"
                            % (label, sorted(row), list(CONTROL_PORT_FIELD_KEYS)))
        name = row.get("name")
        if not (isinstance(name, str) and name.strip()):
            problems.append("%s: a row carries no name: %r" % (label, row))
        elif name in seen:
            problems.append("%s: the field %s shows up twice" % (label, name))
        else:
            seen.add(name)
        if not isinstance(row.get("required"), bool):
            problems.append("%s: the required cell of %r is not a boolean: %r"
                            % (label, name, row.get("required")))
        if not (isinstance(row.get("meaning"), str) and row["meaning"].strip()):
            problems.append("%s: the field %r carries no one-sentence meaning: %r"
                            % (label, name, row.get("meaning")))
    return problems


def ops_table_problems(block):
    """逐 op 表：每条五格，且它收的字段真的是**请求字段表**里声明过的名字。

    控制类那条分界线也在这里判：控制类的行必须说出「为什么它不能等窗口线程」，非控制类的行必须
    留空串 —— 这是声明里写下的契约（选错边只在窗口卡住时才暴露，所以它必须是可读的）。
    """
    problems = []
    ops = block.get("ops")
    if not isinstance(ops, list) or not ops:
        return ["control-port-ops: the per-op table is not a non-empty list of rows: %r" % (ops,)]
    declared = block.get("request_fields")
    known = ({str(row.get("name", "")) for row in declared if isinstance(row, dict)}
             if isinstance(declared, list) else set())
    seen = set()
    controls = []
    for row in ops:
        if not isinstance(row, dict):
            problems.append("control-port-ops: a row is not an object: %r" % (row,))
            continue
        if set(row) != set(CONTROL_PORT_OP_KEYS):
            problems.append("control-port-ops: a row carries the keys %r, every op carries %r"
                            % (sorted(row), list(CONTROL_PORT_OP_KEYS)))
        name = row.get("op")
        if not (isinstance(name, str) and name.strip()):
            problems.append("control-port-ops: a row carries no op name: %r" % (row,))
        elif name in seen:
            problems.append("control-port-ops: the op %s shows up twice" % name)
        else:
            seen.add(name)
        summary = row.get("summary")
        if not (isinstance(summary, str) and summary.strip()) or "\n" in str(summary):
            problems.append("control-port-ops: %s carries no one-sentence interface text: %r"
                            % (name, summary))
        takes = row.get("takes")
        if not isinstance(takes, list) or not all(isinstance(item, str) and item.strip()
                                                  for item in takes):
            problems.append("control-port-ops: %s does not carry the request fields it takes as a list"
                            " of names: %r" % (name, takes))
        else:
            for item in takes:
                if known and item not in known:
                    problems.append("control-port-ops: %s takes the field %s, which the request field"
                                    " table does not declare" % (name, item))
        control = row.get("control")
        if not isinstance(control, bool):
            problems.append("control-port-ops: the control cell of %s is not a boolean: %r"
                            % (name, control))
        elif control:
            controls.append(name)
        why = row.get("why")
        if not isinstance(why, str):
            problems.append("control-port-ops: the why cell of %s is not a string: %r" % (name, why))
        elif control is True and not why.strip():
            problems.append("control-port-ops: %s is a control-class request and its why is empty -- a"
                            " control-class row has to say why it cannot wait for the window's thread"
                            % name)
        elif control is False and why.strip():
            problems.append("control-port-ops: %s is not a control-class request and it still carries the"
                            " why %r -- only the control-class rows say why" % (name, why))
    if not controls:
        problems.append("control-port-ops: not one op is control-class (nothing answers while the"
                        " window's thread is stuck)")
    return problems


def control_port_number_problems(block):
    """那几条数：三条限额、同时在挂的连接上限、轮询间隔 —— 都必须是正整数。"""
    problems = []
    limits = block.get("limits")
    if not isinstance(limits, dict) or set(limits) != set(CONTROL_PORT_LIMIT_KEYS):
        problems.append("control-port-numbers: the three limits are not the three declared keys %s: %r"
                        % (list(CONTROL_PORT_LIMIT_KEYS), limits))
    else:
        for key in CONTROL_PORT_LIMIT_KEYS:
            value = limits[key]
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                problems.append("control-port-numbers: %s is not a positive whole number: %r"
                                % (key, value))
    for key in ("max_clients", "poll_interval_ms"):
        value = block.get(key)
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            problems.append("control-port-numbers: %s is not a positive whole number: %r" % (key, value))
    return problems


def control_port_problems(payload):
    """出口里 control_port 那一块：形状、自洽与那几条数（一条判词，点名坏掉的是哪一格）。

    判的是形状与集合，**不是措辞**：op 名、字段名、那句说明的文字都不是这里抄的（名字的另一份
    期望值在实现那一侧，tests/test_92 判线本身）。这里判的是「读它的人能不能拿它拼出一个请求」：
    逐 op 表每条五格、它收的字段都在请求字段表里、控制类那几条有话说；每张字段表三格且说明非空；
    那几条数都是正整数。
    """
    problems = []
    block = payload.get("control_port")
    if not isinstance(block, dict):
        return ["control-port-block: the exit reports no control_port block at all (expected one object,"
                " got %r)" % (block,)]
    for key in CONTROL_PORT_KEYS:
        if key not in block:
            problems.append("control-port-block: the block carries no %r (the shape pins these keys: %s)"
                            % (key, ", ".join(CONTROL_PORT_KEYS)))
    protocol = block.get("protocol")
    if not (isinstance(protocol, str) and re.fullmatch(r"mmdm\.control/[0-9]+", protocol)):
        problems.append("control-port-block: the protocol it reports is not a name of that shape: %r"
                        % (protocol,))
    problems += field_table_problems("control-port-request-fields", block.get("request_fields"))
    problems += field_table_problems("control-port-response-fields", block.get("response_fields"))
    for key in CONTROL_PORT_TABLES:
        problems += field_table_problems("control-port-" + key.replace("_", "-"), block.get(key))
    problems += ops_table_problems(block)
    problems += control_port_number_problems(block)
    return problems


def payload_operators(payload, visible=None):
    operators = payload.get("operators") or []
    if visible is None:
        return operators
    return [entry for entry in operators if bool(entry.get("visible")) is visible]


def names_of(operators):
    return sorted(entry["name"] for entry in operators)


def set_problems(label, left, right, why):
    """两个集合的**双向**差集（空 = 一致）；每一条都点名叫得出是哪个名字不在对方那里。"""
    problems = []
    for item in sorted(set(left) - set(right)):
        problems.append("%s: %s has %s, the other side does not (expected: one and the same set on both sides -- %s)"
                        % (label, label, item, why))
    for item in sorted(set(right) - set(left)):
        problems.append("%s: the other side has %s, the %s side does not (expected: one and the same set on both sides -- %s)"
                        % (label, item, label, why))
    return problems


EVIDENCE_LIMIT = 4000
PARAMS_HEADING = "params:"


def both_sides(entry, table, helped, problems):
    """判词 + **两边的原文**（`--api-json` 报的那一份，与 `--help <算子>` 渲染的那一份）。

    为什么：2026-10-04 这一族在 `operator='ik_takeover'` 上偶发红过一次（票面 Comments 已登记：
    只红那一次、单独跑三次全绿、同一二进制全量档全绿），而当时红里只有一句结论 —— 拿它判不出
    是哪一侧变了。判据红了要留下**判得动的证据**，不是只留一句结论（docs/agents/test-disciplines.md
    §1.3「红了先排除三个候选」的前提是先看得见那三样）。

    截断到 `EVIDENCE_LIMIT`：整份 `--help` 原样打进来会让结果文件那几行没法读，而出问题的那张
    参数表就在开头 —— 所以先给渲染出来的那一段（`params:` 之后），再给整份的截断。
    """
    declared = {param["name"]: (bool(param["required"]), bool(param["takes_value"]))
                for param in entry["params"]}
    helped_text = helped.stdout or ""
    params_at = helped_text.find(PARAMS_HEADING)
    table_section = (helped_text[params_at:params_at + EVIDENCE_LIMIT]
                     if params_at >= 0 else "(no params: section)")
    return "\n".join([
        "verdict: %s" % ("; ".join(problems) if problems else "(empty)"),
        "the table that was parsed (the product of help_param_table): %r" % (table,),
        "--- the side the exit --api-json reports: the params of %s ---" % entry["name"],
        json.dumps(declared, ensure_ascii=False, sort_keys=True),
        "--- the side the help renders: mmdm --help %s (after params:) ---" % entry["name"],
        table_section,
        "--- the side the help renders: the whole thing (truncated to %d characters) ---" % EVIDENCE_LIMIT,
        helped_text[:EVIDENCE_LIMIT],
        "--- command and exit code ---",
        "mmdm --help %s -> rc=%d (stdout %d characters in all; stderr: %s)"
        % (entry["name"], helped.returncode, len(helped_text), (helped.stderr or "(empty)")[:400]),
    ])


UNIT_LINE_PREFIX = "[ ok ] decl: "


def unit_decl_set(text, marker):
    """单测二进制那一行后面括号里的名单 —— 那几行是**换行续**的（join 写的），

    所以要从原始输出读，读不到就是 None（判据会红并把那行输出打出来）。
    """
    lines = text.splitlines()
    head = UNIT_LINE_PREFIX + marker
    for index, line in enumerate(lines):
        stripped = line.strip()
        if not stripped.startswith(head):
            continue
        names = stripped[len(head):].split()
        for tail in lines[index + 1:]:
            if tail.strip().endswith(")"):
                break
            names += [part for part in tail.split() if part]
        return names
    return None


def unit_decl_sets():
    """单测二进制报的那几份声明（名字的**另一份**期望值，不是被测实现的抄写）。"""
    _proc, text = run_unit("api-json")
    out = {key: unit_decl_set(text, marker) for key, marker in UNIT_DECL_MARKERS.items()}
    out["codes_line"] = [line.strip() for line in text.splitlines()
                         if UNIT_LINE_PREFIX + UNIT_CODES_LINE in line]
    out["text"] = text
    return out


#: 那一段脚本读的是**模块里真的有哪几个方法**（属性表），不是判据自己抄的名录。
SESSION_MODULE_SCRIPT = ("import mmdm\n\n"
                         "names = sorted(name for name in dir(mmdm.session) if not name.startswith('_'))\n"
                         "print('SESSION', names)\n")


def run_python_script(name, source):
    """在**真的那个** exe 里跑一段脚本（走的是命令行脚本入口那条路）。"""
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(source)
    return run_mmdm("-b", "--python", path)


#: 参数对象那一组键：两张表**同一个形状**（算子那张是这份形状的唯一一份参照，见下面的 key_sets）。
SESSION_PARAM_MIN_KEYS = ("name", "required", "takes_value", "help", "values")


def param_shape_problems(label, name, params, reference_keys):
    """一条命令 / 一个算子的参数那一格：带说明的对象列表，而且与**另一张表**同一个形状。

    reference_keys = 算子那张表里一个参数对象的键集合（判据从**同一个出口**里读，不抄一份键名）：
    "两张表同形状"因此是可判的，而不是"读起来像是同一样"。values 那一格是合法取值：空 = 不是闭集。
    """
    problems = []
    if not isinstance(params, list):
        problems.append("%s: %s does not carry its parameters as a list: %r" % (label, name, params))
        return problems
    seen = set()
    for param in params:
        if not isinstance(param, dict):
            problems.append("%s: %s carries a parameter that is not an object (a bare name cannot carry"
                             " what the parameter means): %r" % (label, name, param))
            continue
        param_name = param.get("name")
        if not (isinstance(param_name, str) and param_name.strip()):
            problems.append("%s: %s carries a parameter with no name: %r" % (label, name, param))
        elif " " in param_name:
            problems.append("%s: the parameter name %r of %s carries a space" % (label, param_name, name))
        elif param_name in seen:
            problems.append("%s: %s lists the parameter %s twice" % (label, name, param_name))
        else:
            seen.add(param_name)
        if reference_keys and set(param.keys()) != set(reference_keys):
            problems.append("%s: the parameter %s of %s carries the keys %r, the other table's parameters"
                             " carry %r -- the two tables have to be one and the same shape"
                             % (label, param_name, name, sorted(param), sorted(reference_keys)))
        if not (isinstance(param.get("help"), str) and param["help"].strip()):
            problems.append("%s: the parameter %s of %s carries no one-sentence help: %r"
                             % (label, param_name, name, param.get("help")))
        values = param.get("values")
        if not isinstance(values, list) or not all(isinstance(value, str) and value.strip() for value in values):
            problems.append("%s: the values of the parameter %s of %s are not a list of names: %r"
                             % (label, param_name, name, values))
    return problems


def session_shape_problems(payload):
    """出口里那一块 `session` 的形状：一块命令，每一条一个名字 / 参数对象 / 一句英文接口文本。

    名字本身与声明表对不对得上是**另一条**判据（export_session_problems）：这里只判"这一块长成了
    消费者能读的样子"—— 参数是**带说明的对象**（与算子那张同一个形状），不是一个计数、也不是一串
    光秃秃的名字（只知道收两个参数就没法真的把调用拼出来，也说不出闭集有哪些合法取值）。
    """
    block = payload.get("session")
    if not isinstance(block, list):
        return ["session-block: the exit reports no session block at all (expected a list of commands,"
                 " got %r)" % (block,)]
    problems = []
    if not block:
        problems.append("session-block: the exit reports an empty session block => the document can only"
                         " list nothing")
    reference_keys = ()
    for entry in payload_operators(payload):
        for param in (entry.get("params") or []):
            if isinstance(param, dict):
                reference_keys = tuple(sorted(param))
                break
        if reference_keys:
            break
    if not reference_keys:
        problems.append("session-block: the operators' table reports no parameter object at all, so 'the two"
                         " tables have one shape' cannot be told apart from 'nothing to compare'")
    seen = set()
    for entry in block:
        if not isinstance(entry, dict):
            problems.append("session-block: one entry is not an object: %r" % (entry,))
            continue
        name = str(entry.get("name", ""))
        if not name:
            problems.append("session-block: an entry carries no name: %r" % (entry,))
        elif name in seen:
            problems.append("session-block: the session command %s shows up twice" % name)
        else:
            seen.add(name)
        problems += param_shape_problems("session-block", name, entry.get("params"), reference_keys)
        summary = entry.get("summary")
        if not (isinstance(summary, str) and summary.strip()) or "\n" in str(summary):
            problems.append("session-block: %s carries no one-sentence interface text: %r" % (name, summary))
    return problems


#: 会话命令声明里那句签名：<命令名>(<参数名>, ...)（判据按它把摘要里的名字读回来，不抄一份名单）。
SESSION_SIGNATURE = re.compile(r"\b(?P<command>[a-z][a-z0-9_]*)\((?P<params>[^)]*)\)")


def param_names_of(entry):
    """出口里一条命令收的参数名（按声明顺序）—— 不管那一格是对象还是名字都能读。"""
    names = []
    for param in (entry.get("params") or []):
        names.append(str(param.get("name", "")) if isinstance(param, dict) else str(param))
    return names


def summary_signature(entry):
    """一条会话命令的摘要里写出的签名 -> [参数名]；摘要里没写 <它自己>(...) -> None。"""
    name = str(entry.get("name", ""))
    for match in SESSION_SIGNATURE.finditer(str(entry.get("summary", ""))):
        if match.group("command") == name:
            text = match.group("params").strip()
            return [] if not text else [part.strip() for part in text.split(",")]
    return None


def session_summary_problems(payload):
    """每条会话命令**声明**的参数名 == 它摘要里写出的那对括号里的名字（逐条、按顺序）。

    为什么单列这一条：声明表里同一行有两份文本 —— 参数那一格与 doc 那句 —— 而这两份漂过一次
    （keypose 声明 bone、摘要写 bone_name_or_None）：照摘要拼调用的消费者就拼错了名字。个数、名字
    与顺序都要对上，少一个 / 多一个都点名。
    """
    problems = []
    for entry in (payload.get("session") or []):
        name = str(entry.get("name", ""))
        declared = param_names_of(entry)
        found = summary_signature(entry)
        if not declared:
            #   不收参数的那几条：摘要里**不该**写出一个签名（写出来了就是漂：声明说零个，摘要说一个）。
            if found:
                problems.append("session-summary-signature: %s declares no parameter and its summary shows"
                                 " the signature %r" % (name, found))
            continue
        if found is None:
            problems.append("session-summary-signature: %s carries no %s(%s) in its one-sentence summary,"
                             " so a consumer reading it cannot tell what to pass"
                             % (name, name, ", ".join(declared)))
        elif found != declared:
            problems.append("session-summary-signature: %s declares the parameters %r and its summary says"
                             " %r; the two spellings in one declaration have to be the same names, in order"
                             % (name, declared, found))
    return problems


def export_session_problems(payload, declared):
    """出口那一块 == 声明表（判据自己从源码里读的那一份）：名字双向，形状另外判。"""
    problems = session_shape_problems(payload)
    block = payload.get("session") if isinstance(payload.get("session"), list) else []
    reported = [str(entry.get("name", "")) for entry in block if isinstance(entry, dict)]
    problems += set_problems("session-commands", reported, declared,
                             "the session commands the declaration table declares == the ones the exit"
                             " reports (each of them with the parameters it takes)")
    return problems


#: 那个执行器逐条比过会话命令的那一处分派：**实现**那一侧的读数（判据不抄一份名单）。
SESSION_DISPATCH = os.path.join(ROOT, "src", "gui", "session_executor.cpp")
SESSION_DISPATCH_ROW = re.compile(r'command\s*==\s*"([a-z][a-z0-9_]*)"')


def implemented_session_commands(path=SESSION_DISPATCH):
    """执行器真的实现过哪几个会话命令（从源码里读出那一处分派比过的名字）。"""
    with open(path, encoding="utf-8", errors="replace") as handle:
        return sorted(set(SESSION_DISPATCH_ROW.findall(handle.read())))


def implementation_problems(implemented, exported, section):
    """实现 ⊆ 出口、实现 ⊆ 文档。

    为什么单列这一条：声明表渲染出口、出口渲染文档 —— 这三份读数之间「表里剥掉一行」是**看不见的**
    （三份会一起少）。不在这条链上的只有实现那一侧，所以它是这件事的见证者。
    """
    problems = []
    for label, names in (("the exit", exported), ("the document", list(section))):
        for name in sorted(set(implemented) - set(names)):
            problems.append("session-implementation: the executor implements the session command %s and"
                             " %s does not report it" % (name, label))
    return problems


def document_session_problems(payload, text):
    """文档那一节 == 出口：名字双向，每条那一行的参数名与摘要逐字，逐参数（说明 / 合法取值）再双向。

    与 api_doc.session_section_problems 是**同一份实现**（那一节的一致性只有一处写法，文档与出口的
    对账不能有两套读法）：这里是"文档那一侧"那几条反证的入口。
    """
    if api_doc.api_doc_session_commands(text) is None:
        return ["session-section: the document has no %r section" % api_doc.API_DOC_SESSION_HEADING]
    return api_doc.session_section_problems(payload, text)


class TheExitItselfTest(unittest.TestCase):
    """只读、无副作用、逐字节稳定。"""

    def test_it_exits_zero_and_prints_one_json_object(self):
        proc = run_mmdm("--api-json")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["schema"], API_SCHEMA, "the shape of the exit is pinned in the code (src/cli/api_json.h)")
        self.assertTrue(payload["version"], "the exit has to report the version (it is the one and only version literal of the document)")

    def test_the_version_it_reports_is_the_one_version_prints(self):
        proc, payload = api_exit()
        self.assertEqual(proc.returncode, 0, text_of(proc))
        printed = run_mmdm("--version")
        found = re.search(r"MikuMikuDream ([0-9.]+) \(tool version\)", printed.stdout)
        self.assertIsNotNone(found, printed.stdout + printed.stderr)
        self.assertEqual(payload["version"], found.group(1),
                         "the two exits each state a version: the packaged document would then hold two version literals")

    def test_it_only_reads_the_registry_and_leaves_nothing_on_disk(self):
        work = empty_cwd("read-only")
        proc, _payload = api_exit(cwd=work)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(os.listdir(work), [], "this exit created files in an empty directory: %s" % work)
        for line in proc.stdout.splitlines():
            self.assertFalse(line.startswith(("[OK]", "[INFO]", "[FAIL]")),
                             "the exit printed operator run output (it must not run a single operator): %r" % line)

    def test_two_runs_are_byte_identical(self):
        first = run_mmdm("--api-json").stdout.encode("utf-8")
        second = run_mmdm("--api-json").stdout.encode("utf-8")
        self.assertEqual(hashing.sha256_bytes(first), hashing.sha256_bytes(second),
                         "two runs of the exit from the same build produce different bytes => the packaged document cannot be byte-for-byte reproducible")

    def test_an_extra_argument_is_refused_and_nothing_is_printed(self):
        proc = run_mmdm("--api-json", "junk")
        self.assertEqual(proc.returncode, 2, text_of(proc))
        self.assertIn("takes no arguments", text_of(proc))
        self.assertEqual(proc.stdout, "", "a refusal = nothing was done: stdout must not hold half a JSON\n%s" % proc.stdout)


class TheControlPortIsDeclaredOnceTest(unittest.TestCase):
    """出口里 control_port 那一块：控制端口自己的词汇表（协议号 / 逐 op 表 / 请求与响应字段 /
    六张块表 / 三条限额与那两个只在实现里存在过的常量 —— 同时在挂的连接上限与轮询间隔）。
    """

    @classmethod
    def setUpClass(cls):
        _proc, cls.payload = api_exit()

    def test_the_block_is_shaped_the_way_the_pinned_shape_says(self):
        problems = control_port_problems(self.payload)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_readings_are_not_empty(self):
        """控制组：这一块不是一具空壳（文档与别处的判据都从它读，空壳会把它们全变成空转）。"""
        block = self.payload["control_port"]
        self.assertGreaterEqual(len(block["ops"]), 5,
                                "only %d ops were reported: 'what can this port take' would still be a"
                                " matter of reading the implementation" % len(block["ops"]))
        self.assertTrue([row for row in block["ops"] if row["control"]],
                        "not one op is marked control-class: the class that answers while the window's"
                        " thread is stuck is not readable")
        self.assertTrue([row for row in block["ops"] if row["takes"]],
                        "not one op declares a request field, so what an op takes is not readable")
        for key in CONTROL_PORT_TABLES:
            self.assertTrue(block.get(key), "the block reports no %s at all" % key)
        self.assertTrue([row for row in block["ops"] if row["control"] and row["why"]],
                        "the control-class rows carry no reason why they must not wait for the window's"
                        " thread")
        self.assertTrue(block["limits"], "the block reports no limit value at all")


class TheControlPortBlockCounterProofTest(unittest.TestCase):
    """反证：把那一块里的一格改坏 ⇒ 上面那条判据红并点名改坏的是哪一格。"""

    @classmethod
    def setUpClass(cls):
        _proc, cls.payload = api_exit()

    def test_the_control_arm_is_silent(self):
        self.assertEqual(control_port_problems(self.payload), [])

    def test_a_control_class_op_that_lost_its_why_turns_it_red_and_names_it(self):
        payload = copy.deepcopy(self.payload)
        victim = next(row for row in payload["control_port"]["ops"] if row["control"])
        victim["why"] = ""
        problems = control_port_problems(payload)
        self.assertTrue(problems, "a control-class op lost the reason it cannot wait for the window's"
                                  " thread and the criterion is still green => it spins on nothing")
        self.assertIn(victim["op"], "\n".join(problems),
                      "when it goes red it has to name that op: %s" % "\n".join(problems))

    def test_a_take_that_is_not_a_declared_request_field_turns_it_red_and_names_it(self):
        payload = copy.deepcopy(self.payload)
        row = next(item for item in payload["control_port"]["ops"] if item["takes"])
        row["takes"] = row["takes"] + ["no_such_request_field"]
        problems = control_port_problems(payload)
        self.assertTrue(problems, "an op takes a field the request field table does not declare and the"
                                  " criterion is still green => it spins on nothing")
        self.assertIn("no_such_request_field", "\n".join(problems))

    def test_a_limit_that_is_not_a_number_turns_it_red_and_names_it(self):
        payload = copy.deepcopy(self.payload)
        payload["control_port"]["limits"]["client_timeout_ms"] = "soon"
        problems = control_port_problems(payload)
        self.assertTrue(problems, "a limit that is not a whole number is still green")
        self.assertIn("client_timeout_ms", "\n".join(problems))

    def test_dropping_a_block_table_turns_it_red_and_names_it(self):
        payload = copy.deepcopy(self.payload)
        del payload["control_port"]["control_block_fields"]
        problems = control_port_problems(payload)
        self.assertTrue(problems, "a block table the exit owes is gone and the criterion is still green")
        self.assertIn("control_block_fields", "\n".join(problems))


class TheDeclaredSetsAreTwoWayTest(unittest.TestCase):
    """出口报的集合与「另一份读数」逐个对账（帮助 / 注册表单测二进制）。"""

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.payload = api_exit()
        cls.help = run_mmdm("--help")

    def test_the_exit_ran(self):
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc))
        self.assertEqual(self.help.returncode, 0, text_of(self.help))

    def test_the_help_lists_exactly_the_visible_operators(self):
        """全局清单 == 注册表声明的**可见**集合（两向）。内部入口不进清单 —— 而它只是不进清单。"""
        listed = global_help_operators(self.help.stdout)
        visible = names_of(payload_operators(self.payload, visible=True))
        problems = set_problems("global-listing", listed, visible,
                                "the set of visible entries the help lists == the one the exit reports")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_every_registered_operator_is_still_reachable_by_name(self):
        """内部入口不列在清单里，但要**照样可被调用**：`--help <它>` 照样给完整参数表。"""
        for entry in payload_operators(self.payload):
            with self.subTest(operator=entry["name"]):
                helped = run_mmdm("--help", entry["name"])
                self.assertEqual(helped.returncode, 0, text_of(helped))
                self.assertTrue(helped.stdout.startswith(entry["name"] + ":"),
                                "the registry has it, --help does not render its page: %s" % helped.stdout)
                self.assertTrue(help_param_table(helped.stdout) or not entry["params"],
                                "the parameter table of the internal entry is empty: %s" % entry["name"])

    def test_every_operator_documents_exactly_the_parameters_it_declares(self):
        for entry in payload_operators(self.payload):
            with self.subTest(operator=entry["name"]):
                helped = run_mmdm("--help", entry["name"])
                self.assertEqual(helped.returncode, 0, text_of(helped))
                table = help_param_table(helped.stdout)
                declared = {param["name"]: (bool(param["required"]), bool(param["takes_value"]))
                            for param in entry["params"]}
                problems = set_problems("params(%s)" % entry["name"], set(table), set(declared),
                                        "the per-operator parameter sets (the table the help renders vs the one the exit reports)")
                #   红的时候**留下判得动的原文**：两边都打。
                #
                #   这一族红过一次（2026-10-04，operator='ik_takeover'，只红那一次、单独跑三次全绿、
                #   同一二进制全量档全绿），而当时留在这条判据里的只有一句结论
                #   「params(ik_takeover): 另一侧有 motion，而 params(ik_takeover) 这一侧没有」——
                #   拿它无法定位：是 `help_param_table` 的解析形状变了，还是 `--api-json` 那一侧的
                #   来源变了，还是并行时哪一处共享状态被踩。把两边的原文都打出来，下次复现时
                #   判词自己就是证据（票 18 硬要求 5；票面 Comments 已登记）。
                self.assertEqual(problems, [], both_sides(entry, table, helped, problems))
                for name, flags in declared.items():
                    self.assertEqual(table[name], flags,
                                     both_sides(entry, table, helped,
                                                ["%s --%s: the required / takes-value flags disagree with the rendered help"
                                                 % (entry["name"], name)]))

    def test_the_visible_partition_is_the_one_the_registry_unit_expects(self):
        decl = unit_decl_sets()
        self.assertIsNotNone(decl["internal"], "the unit binary did not report the internal set:\n%s" % decl["text"][:400])
        internal = names_of(payload_operators(self.payload, visible=False))
        problems = set_problems("internal", internal, decl["internal"],
                                "which entries are internal (the expectation the registry records for the tested binary vs the one the exit reports)")
        self.assertEqual(problems, [], "\n".join(problems))
        visible = names_of(payload_operators(self.payload, visible=True))
        self.assertEqual(sorted(internal + visible), names_of(payload_operators(self.payload)),
                         "the exit own visible + internal must be exactly all the operators (one missing means an operator whose visibility was not reported)")

    def test_needs_context_is_exactly_the_set_that_declares_a_poll(self):
        decl = unit_decl_sets()
        self.assertIsNotNone(decl["poll"], "the unit binary did not report the poll set:\n%s" % decl["text"][:400])
        needs = names_of([entry for entry in payload_operators(self.payload)
                          if entry["requires_context"]])
        problems = set_problems("requires-context", needs, decl["poll"],
                                "which entries need an execution context (the poll set vs the bit the exit reports)")
        self.assertEqual(problems, [], "\n".join(problems))
        for entry in payload_operators(self.payload):
            bits = entry["context_requirements"]
            self.assertEqual(entry["requires_context"], bool(bits),
                             "%s: requires_context contradicts context_requirements" % entry["name"])
            self.assertTrue(set(bits) <= {"window", "session", "ik_constraint_graph"},
                            "%s: reported context kinds that are not defined: %r" % (entry["name"], bits))

    def test_the_exit_code_table_is_one_table_with_four_values(self):
        rows = self.payload["exit_codes"]
        codes = [row["code"] for row in rows]
        self.assertEqual(sorted(codes), list(EXIT_CODES), "the exit code table is not those four values: %r" % codes)
        self.assertEqual(len(codes), len(set(codes)), "the same code showed up twice: %r" % codes)
        for row in rows:
            self.assertTrue(str(row["meaning"]).strip(), "the code %s has no human-readable sentence" % row["code"])
            self.assertTrue(str(row["outcomes"]).strip(), "the code %s does not say which states give it" % row["code"])
        decl = unit_decl_sets()
        self.assertTrue(decl["codes_line"], "the unit binary did not report that exit code table:\n%s" % decl["text"][:400])
        for code in EXIT_CODES:
            self.assertIn(str(code), decl["codes_line"][0],
                          "the line of the unit binary does not carry the code %s: %s" % (code, decl["codes_line"][0]))
        refusals = self.payload["python_module"]["refusals"]
        self.assertTrue(refusals, "the exit reports no refusal type at all")
        for row in refusals:
            self.assertEqual(row["exit_code"], 2,
                             "the code of a %s refusal is not 2 (a refusal has exactly one definition)" % row["exception"])

    def test_all_four_exit_codes_are_reachable_on_this_front_end(self):
        judged_yes = run_mmdm("version")
        self.assertEqual(judged_yes.returncode, 0, text_of(judged_yes))
        refused = run_mmdm("no_such_operator_at_all")
        self.assertEqual(refused.returncode, 2, text_of(refused))
        no_entry = run_mmdm("motion_restore_record", "--bone", "x", "--frame", "0")
        self.assertEqual(no_entry.returncode, 3,
                         "this front end has no such interactive entry => 3:\n%s" % text_of(no_entry))
        script = os.path.join(TMP, "crash.py")
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("raise ValueError(%r)\n" % "boom")
        crashed = run_mmdm("-b", "--python", script)
        self.assertEqual(crashed.returncode, 1, "the script crashing on its own is 1:\n%s" % text_of(crashed))

    def test_the_named_classes_and_entries_exist_in_the_real_module(self):
        module = self.payload["python_module"]
        self.assertEqual(module["name"], "mmdm", "the module name is the one that gets imported")
        wanted_entries = [entry["name"] for entry in module["entries"]]
        wanted_refusals = [row["exception"] for row in module["refusals"]]
        script = os.path.join(TMP, "surface.py")
        source = ["import mmdm"]
        source.append("print(%r, [name for name in %r if callable(getattr(mmdm, name, None))])"
                     % ("ENTRY", tuple(wanted_entries)))
        source.append("print(%r, [name for name in %r if hasattr(mmdm, name)])"
                     % ("REFUSAL", tuple(wanted_refusals)))
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("\n".join(source) + "\n")
        proc = run_mmdm("-b", "--python", script)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        fields = {}
        for line in proc.stdout.splitlines():
            key, _sep, value = line.partition(" ")
            if key in ("ENTRY", "REFUSAL"):
                fields[key] = ast.literal_eval(value)
        self.assertEqual(fields.get("ENTRY"), wanted_entries,
                         "the module entries the exit reports do not line up one by one with the callables in the real "
                         "module:\n%s" % text_of(proc))
        self.assertEqual(fields.get("REFUSAL"), wanted_refusals,
                         "the refusal types the exit reports do not line up one by one with the classes in the real "
                         "module:\n%s" % text_of(proc))



class TheVisibilityFilterCounterProofTest(unittest.TestCase):
    """反证：把一个入口的可见性翻成内部，全局清单那条判据必须红，并点名是哪一个。"""

    @classmethod
    def setUpClass(cls):
        cls.help = run_mmdm("--help")
        _proc, cls.payload = api_exit()

    def listing_problems(self, payload):
        """那条判据本身（帮助列出来的 == 出口说可见的），便于反证复用同一份判断。"""
        return set_problems("global-listing", global_help_operators(self.help.stdout),
                            names_of(payload_operators(payload, visible=True)),
                            "the set of visible entries the help lists == the one the exit reports")

    def test_the_control_arm_is_silent(self):
        self.assertEqual(self.listing_problems(self.payload), [])

    def test_marking_one_entry_internal_takes_it_out_of_the_listing_and_turns_it_red(self):
        payload = copy.deepcopy(self.payload)
        for entry in payload["operators"]:
            if entry["name"] == "bake":
                entry["visible"] = False
                break
        else:
            self.fail("there is no bake in the exit (the counter-evidence changed nothing)")
        problems = self.listing_problems(payload)
        self.assertTrue(problems,
                        "after turning one entry internal the whole-list criterion is still green => it spins on nothing")
        joined = "\n".join(problems)
        self.assertIn("bake", joined, "when it goes red it has to name which one: %s" % joined)
        self.assertIn("bake", global_help_operators(self.help.stdout),
                         "control group: the help lists it (it is visible today) -- what the criterion has to catch is the side where the exit says it is not visible")
        self.assertNotIn("bake", names_of(payload_operators(payload, visible=True)),
                         "this injection did not change the visibility => the counter-evidence did not change the thing being judged")

class TheCatalogIsTheOnlyLanguageListTest(unittest.TestCase):
    """包里「有哪几种语言」只有一个来源：那份语言目录（按**它自己声明的形状**读）。

    为什么单独判：打包器读错形状的那一次，整条快档被共享前置阶段短路（README 的文件名变成一行
    注释，200 个字符），而当时判据只管「渲染出来的那一份」，没管「语言名单从哪儿来」。
    """

    @classmethod
    def setUpClass(cls):
        cls.catalog = os.path.join(ROOT, common.I18N_CATALOG_REL.replace("/", os.sep))

    def fake_catalog(self, name, body):
        os.makedirs(TMP, exist_ok=True)
        path = os.path.join(TMP, name)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(body)
        return path

    def test_the_language_set_is_exactly_what_the_catalog_declares(self):
        self.assertTrue(os.path.isfile(self.catalog), "the language catalog is not there: %s" % self.catalog)
        languages = common.catalog_languages()
        self.assertEqual(languages, common.package_languages(),
                         "the language list the packer uses is not the one the catalog declares itself")
        self.assertGreaterEqual(len(languages), 2,
                                "only one language was read: that catalog carries every language (the user picks their own "
                                "region): %r" % (languages,))

    def test_every_data_row_of_the_real_catalog_has_the_three_declared_fields(self):
        with open(self.catalog, encoding="utf-8") as handle:
            rows = handle.read().split("\n")
        data = [(number, row) for number, row in enumerate(rows, 1)
                if row.strip() and not row.startswith("#")]
        self.assertGreaterEqual(len(data), 4, "only %d data rows were read: this criterion is scanning an empty file" % len(data))
        for number, row in data:
            self.assertEqual(len(row.split("\t")), 3,
                             "line %d is not three TAB separated fields: %r" % (number, row[:60]))

    def test_a_comment_line_is_not_mistaken_for_a_language(self):
        """注释行是**忽略**，不是一种语言（它曾经被当成一种语言 ⇒ 文件名变成 200 字注释）。"""
        with open(self.catalog, encoding="utf-8") as handle:
            body = handle.read()
        noisy = "# 这一行是注释，不是一种语言\n" + body + "\n# 收尾也是一行注释\n"
        path = self.fake_catalog("with-comment.tsv", noisy)
        self.assertEqual(common.catalog_languages(path), common.catalog_languages(),
                         "after adding comment lines the language set that is read changed: the comments were taken for languages")
        real = set(common.catalog_languages())
        self.assertNotIn("这一行是注释", real, "a comment line was read as a language")

    def test_a_row_that_is_not_three_fields_is_red_and_names_the_line(self):
        """反证：一行数据少了字段 ⇒ 红，并点名行号与那一行。"""
        path = self.fake_catalog("short-row.tsv", "action.quit\ten\n"
                                 + open(self.catalog, encoding="utf-8").read())
        with self.assertRaises(ValueError) as caught:
            common.catalog_languages(path)
        joined = str(caught.exception)
        self.assertIn("line 1", joined, joined)
        self.assertIn("2 TAB separated fields", joined, joined)

    def test_a_row_with_an_empty_language_is_red(self):
        path = self.fake_catalog("empty-lang.tsv", "action.quit\t\tQuit\n"
                                 + open(self.catalog, encoding="utf-8").read())
        with self.assertRaises(ValueError) as caught:
            common.catalog_languages(path)
        self.assertIn("line 1", str(caught.exception))

    def test_the_text_column_is_not_mistaken_for_a_language(self):
        """读错列的另一种形态：语言集合与界面文案集合撞上了就说明读到了文本列。"""
        real = set(common.catalog_languages())
        texts = set()
        with open(self.catalog, encoding="utf-8") as handle:
            for row in handle.read().split("\n"):
                if row.strip() and not row.startswith("#"):
                    texts.add(row.split("\t")[2])
        self.assertFalse(real & texts,
                         "the language set collides with the interface-text set: the wrong column was read (%r)" % sorted(real & texts)[:3])

    def test_a_missing_catalog_is_red_and_names_the_path(self):
        missing = os.path.join(TMP, "no-such-catalog.tsv")
        with self.assertRaises(ValueError) as caught:
            common.catalog_languages(missing)
        joined = str(caught.exception)
        self.assertIn(missing, joined, "when it goes red it has to name which one is missing: %s" % joined)
        self.assertIn(common.I18N_CATALOG_REL, joined,
                      "when it goes red it also has to say where in the repository that catalog lives: %s" % joined)

    def test_there_is_no_second_language_list_left_in_tools(self):
        """「目录缺了就退化成一种语言」那个回落已经删掉：目录不在时是红，不是悄悄少一种。"""
        self.assertFalse(hasattr(common, "PRODUCT_UI_LANGUAGE"),
                         "portable_common still keeps the fallback to a single interface language: the catalog is the only source")
        hits = []
        for name in sorted(os.listdir(TOOLS)):
            if name.endswith(".py"):
                with open(os.path.join(TOOLS, name), encoding="utf-8", errors="replace") as handle:
                    if "PRODUCT_UI_LANGUAGE" in handle.read():
                        hits.append(name)
        self.assertEqual(hits, [], "there are still files reading that fallback constant: %s" % hits)

class TheRenderedDocumentTest(unittest.TestCase):
    """从出口渲染出来的那份文档（不需要包：渲染器本身也是被测实现的一半）。"""

    @classmethod
    def setUpClass(cls):
        _proc, cls.payload = api_exit()
        cls.text = api_doc.api_doc_text(cls.payload)

    def test_rendering_twice_gives_the_same_bytes(self):
        self.assertEqual(self.text, api_doc.api_doc_text(self.payload),
                         "rendering the same exit twice does not give the same bytes => the package cannot be byte-for-byte reproducible")

    def test_the_version_literal_appears_exactly_once(self):
        version = self.payload["version"]
        self.assertEqual(self.text.count(version), 1,
                         "the document holds %d version literals (only the one the exit reports is allowed)" % self.text.count(version))

    def test_no_machine_path_and_no_date_in_the_document(self):
        needles = common.machine_path_needles()
        self.assertTrue(needles, "the needles are empty => this criterion spins on nothing")
        hits = [needle for needle in needles if needle in self.text]
        self.assertEqual(hits, [], "an absolute path of the build machine showed up in the document: %r" % hits)
        dates = re.findall(r"[0-9]{4}-[0-9]{2}-[0-9]{2}|\b[0-9]{2}:[0-9]{2}:[0-9]{2}\b", self.text)
        self.assertEqual(dates, [], "a date / time of day showed up in the document (no generation time is allowed): %r" % dates)

    def test_the_line_endings_are_lf_only(self):
        self.assertNotIn("\r", self.text, "the document holds a CR: the line endings have to stay LF (ADR-0016)")

    def test_the_document_and_the_exit_agree(self):
        self.assertEqual(api_doc.api_doc_problems(self.payload, self.text), [])


class TheControlPortDocumentTest(unittest.TestCase):
    """从出口渲染出来的那份控制端口文档：与那份 API 文档同一族（不需要包）。

    这里判的是**这一份**自己的形状：十节（五个 op 各一节算一节）、协议号恰好出现一次、那几条数与
    每一张表都来自出口、两次渲染逐字节相同、恒 LF、没有时间戳与绝对路径，以及**散文源里一个数字
    都没有**（那几条数与协议号是渲染进去的，不是写进去的）。与出口的双向对账住在
    control_port_doc.control_port_doc_problems 里（渲染与判据共用那一份形状）。
    """

    @classmethod
    def setUpClass(cls):
        _proc, cls.payload = api_exit()
        cls.block = cls.payload["control_port"]
        cls.text = control_port_doc.control_port_doc_text(cls.payload)

    def test_rendering_twice_gives_the_same_bytes(self):
        self.assertEqual(self.text, control_port_doc.control_port_doc_text(self.payload),
                         "rendering the same exit twice does not give the same bytes => the package cannot"
                         " be byte-for-byte reproducible")

    def test_the_line_endings_are_lf_only(self):
        self.assertNotIn("\r", self.text,
                         "the document holds a CR: the line endings have to stay LF (ADR-0016)")

    def test_no_machine_path_and_no_date_in_the_document(self):
        needles = common.machine_path_needles()
        self.assertTrue(needles, "the needles are empty => this criterion spins on nothing")
        hits = [needle for needle in needles if needle in self.text]
        self.assertEqual(hits, [], "an absolute path of the build machine showed up in the document: %r"
                         % hits)
        dates = re.findall(r"[0-9]{4}-[0-9]{2}-[0-9]{2}|\b[0-9]{2}:[0-9]{2}:[0-9]{2}\b", self.text)
        self.assertEqual(dates, [], "a date / time of day showed up in the document (no generation time is"
                         " allowed): %r" % dates)

    def test_the_exit_carries_what_this_document_is_rendered_from(self):
        """控制组：出口那一块不是空壳，否则下面每一条都会变成空转。"""
        problems = control_port_problems(self.payload)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertGreaterEqual(len(self.block["ops"]), 5,
                                "only %d ops were reported" % len(self.block["ops"]))
        self.assertTrue(self.block["protocol"], "the export reports no protocol at all")

    def test_it_has_the_ten_sections_in_the_pinned_order(self):
        headings = [line for line in self.text.splitlines()
                    if line.startswith(control_port_doc.GROUP_PREFIX)]
        self.assertEqual(len(headings), 10,
                         "the document has %d sections, the plan has ten: %r" % (len(headings), headings))
        self.assertEqual(headings, list(control_port_doc.DOC_SECTIONS),
                         "the document's sections are not the ten the renderer pins, in that order")
        prose = [line for line in control_port_doc.prose_lines()
                 if line.startswith(control_port_doc.GROUP_PREFIX)]
        self.assertEqual(prose, list(control_port_doc.DOC_SECTIONS),
                         "the prose source's skeleton is not those ten sections in that order (the"
                         " rendered document's skeleton is the prose's)")

    def test_the_five_ops_are_one_section_each_in_the_export_order(self):
        rows = self.block["ops"]
        sections = control_port_doc.op_sections(self.text)
        self.assertIsNotNone(sections, "the document has no request section at all")
        self.assertGreaterEqual(len(sections), 5, "only %d request sections: %r"
                                % (len(sections), [section["op"] for section in sections]))
        self.assertEqual([section["op"] for section in sections], [row["op"] for row in rows],
                         "the request sections are not the export's ops in the export's order")
        for section, row in zip(sections, rows):
            with self.subTest(op=row["op"]):
                self.assertEqual(section["summary"], row["summary"],
                                 "%s is documented with another sentence than the one the export carries"
                                 % row["op"])
                self.assertEqual(section["takes"], [str(item) for item in row["takes"]],
                                 "%s is documented as taking other request fields than the export declares"
                                 % row["op"])
                envelope = (control_port_doc.OP_ENVELOPE_CONTROL if row["control"]
                            else control_port_doc.OP_ENVELOPE_WINDOW)
                self.assertEqual(section["envelope"], envelope,
                                 "%s is documented with the other envelope" % row["op"])

    def test_the_protocol_shows_up_exactly_once(self):
        protocol = self.block["protocol"]
        self.assertEqual(self.text.count(protocol), 1,
                         "the protocol literal shows up %d times in the document (exactly the one the"
                         " export reports is allowed)" % self.text.count(protocol))

    def test_every_number_in_the_document_comes_from_the_export(self):
        """出口报的那几条数都在文档里，而且文档里没有第二个数字不是出口报过的。"""
        export_numbers = set(control_port_doc.DIGITS.findall(json.dumps(self.payload)))
        document_numbers = set(control_port_doc.DIGITS.findall(self.text))
        self.assertTrue(export_numbers, "the export carries no number at all")
        self.assertTrue(document_numbers, "the document carries no number at all")
        for name, value in sorted(control_port_doc.control_port_numbers(self.payload).items()):
            with self.subTest(number=name):
                self.assertIn(value, document_numbers,
                              "%s = %r is not in the document at all" % (name, value))
        self.assertEqual(sorted(document_numbers - export_numbers), [],
                         "these numbers are in the document and in no part of the export: %r"
                         % sorted(document_numbers - export_numbers))

    def test_the_prose_source_carries_no_number_at_all(self):
        prose = control_port_doc.prose_lines()
        self.assertTrue(prose, "the prose source is empty")
        problems = control_port_doc.prose_number_problems(prose)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_every_table_in_the_document_is_read_back(self):
        """控制组：上面那几条双向对账真的读到了每一张表的行。"""
        for key in control_port_doc.FIELD_TABLE_KEYS:
            with self.subTest(table=key):
                self.assertTrue(control_port_doc.field_table(self.text, key),
                                "the document shows no row of %s at all" % key)
        self.assertTrue(control_port_doc.number_rows(self.text),
                        "the document shows no number at all")
        self.assertTrue(control_port_doc.exit_code_rows(self.text),
                        "the document shows no exit code at all")
        self.assertTrue(control_port_doc.table_by_header(
                            self.text, control_port_doc.CONTROL_OP_TABLE_HEADER),
                        "the document shows no control-class request at all")

    def test_the_document_and_the_exit_agree(self):
        problems = control_port_doc.control_port_doc_problems(self.payload, self.text)
        self.assertEqual(problems, [], "\n".join(problems))


class TheControlPortDocumentCounterProofTest(unittest.TestCase):
    """反证：出口变了 / 文档变了 / 散文源里手写了一格数 ⇒ 判据红并点名改坏的是哪一条。"""

    @classmethod
    def setUpClass(cls):
        _proc, cls.payload = api_exit()
        cls.text = control_port_doc.control_port_doc_text(cls.payload)

    def test_the_control_arm_is_silent(self):
        self.assertEqual(control_port_doc.control_port_doc_problems(self.payload, self.text), [])

    def test_dropping_an_op_from_the_export_turns_it_red_and_names_it(self):
        payload = copy.deepcopy(self.payload)
        victim = payload["control_port"]["ops"][0]["op"]
        payload["control_port"]["ops"] = [row for row in payload["control_port"]["ops"]
                                          if row["op"] != victim]
        problems = control_port_doc.control_port_doc_problems(payload, self.text)
        self.assertTrue(problems, "the export lost a request and the criterion is still green => it spins"
                                  " on nothing")
        joined = "\n".join(problems)
        self.assertIn(victim, joined, "when it goes red it has to name that request: %s" % joined)

    def test_dropping_a_field_from_the_export_turns_it_red_and_names_it(self):
        payload = copy.deepcopy(self.payload)
        table = payload["control_port"]["response_fields"]
        victim = table[0]["name"]
        payload["control_port"]["response_fields"] = [row for row in table if row["name"] != victim]
        problems = control_port_doc.control_port_doc_problems(payload, self.text)
        self.assertTrue(problems, "the export lost a response field and the criterion is still green")
        joined = "\n".join(problems)
        self.assertIn(victim, joined, "when it goes red it has to name that field: %s" % joined)

    def test_a_row_that_only_the_document_has_turns_it_red_and_names_it(self):
        """另一个方向：文档有而出口没有（手抄了一行）。"""
        text = self.text.replace(control_port_doc.FIELD_TABLE_RULE,
                                 control_port_doc.FIELD_TABLE_RULE
                                 + "\n| no_such_field | no | invented |", 1)
        self.assertNotEqual(text, self.text, "this injection changed no byte => it judges nothing")
        problems = control_port_doc.control_port_doc_problems(self.payload, text)
        self.assertTrue(problems, "a field the export does not declare showed up in the document and the"
                                  " criterion is still green")
        joined = "\n".join(problems)
        self.assertIn("no_such_field", joined, joined)

    def test_deleting_a_row_from_the_document_turns_it_red_and_names_it(self):
        victim = self.payload["control_port"]["response_fields"][0]["name"]
        lines = self.text.splitlines()
        index = next((number for number, line in enumerate(lines)
                      if line.startswith("| %s |" % victim)), None)
        self.assertIsNotNone(index, "the document has no row for %s at all" % victim)
        text = "\n".join(lines[:index] + lines[index + 1:]) + "\n"
        problems = control_port_doc.control_port_doc_problems(self.payload, text)
        self.assertTrue(problems, "a row the export declares was deleted from the document and the"
                                  " criterion is still green")
        joined = "\n".join(problems)
        self.assertIn(victim, joined, joined)

    def test_one_summary_drifting_turns_it_red_and_names_it(self):
        victim = self.payload["control_port"]["ops"][0]
        text = self.text.replace(victim["summary"], "a sentence nobody rendered", 1)
        self.assertNotEqual(text, self.text, "this injection changed no byte => it judges nothing")
        problems = control_port_doc.control_port_doc_problems(self.payload, text)
        self.assertTrue(problems, "one request's sentence drifted from the export and the criterion is"
                                  " still green")
        joined = "\n".join(problems)
        self.assertIn(victim["op"], joined, joined)
        self.assertIn("control-port-op-summary", joined, joined)

    def test_handing_a_number_into_the_prose_source_turns_it_red_and_names_it(self):
        """散文里手写一格数（那几条数只许由出口渲染）⇒ 红，并点名那一行与那个数。"""
        prose = list(control_port_doc.prose_lines())
        prose.insert(1, "The wire thread polls its sockets every 5000 milliseconds.")
        text = control_port_doc.control_port_doc_text(self.payload, prose=prose)
        problems = control_port_doc.control_port_doc_problems(self.payload, text, prose=prose)
        self.assertTrue(problems, "a number written into the prose is still green => the export is not"
                                  " the only source of the numbers")
        joined = "\n".join(problems)
        self.assertIn("5000", joined, joined)
        self.assertIn("control-port-prose-number", joined, joined)

    def test_moving_a_section_in_the_prose_source_turns_it_red(self):
        prose = list(control_port_doc.prose_lines())
        first = prose.index(control_port_doc.DOC_SECTIONS[7])
        second = prose.index(control_port_doc.DOC_SECTIONS[8])
        swapped = prose[:first] + prose[second:] + prose[first:second]
        text = control_port_doc.control_port_doc_text(self.payload, prose=swapped)
        problems = control_port_doc.control_port_doc_problems(self.payload, text, prose=swapped)
        self.assertTrue(problems, "the skeleton moved and the criterion is still green => the ten"
                                  " sections' order is judged by nothing")
        self.assertIn("control-port-skeleton", "\n".join(problems))

    def test_a_second_protocol_literal_turns_it_red(self):
        text = self.text + self.payload["control_port"]["protocol"] + "\n"
        problems = control_port_doc.control_port_doc_problems(self.payload, text)
        self.assertTrue(problems, "the document holds a second protocol literal and the criterion is"
                                  " still green")
        self.assertIn("control-port-protocol", "\n".join(problems))


class TheSessionFamilyIsDocumentedOnceTest(unittest.TestCase):
    """会话命令那一族：出口里的 session 块 == 声明表 == 文档那一节（三份，双向）。

    为什么这一族要有判据：真正驱动眼前这个会话的就是这些名字（脚本与控制端口说的都是它们），而它们
    在机器可读出口里与包内那份文档里此前一个字都没有 —— 读文档的人会以为那个模块只有两条入口。
    """

    @classmethod
    def setUpClass(cls):
        _proc, cls.payload = api_exit()
        cls.text = api_doc.api_doc_text(cls.payload)
        cls.declared = read_declared_session_commands()

    def test_the_readings_are_not_empty(self):
        """控制组：三份读数都读到了东西 —— 否则下面几条都会变成空转。"""
        self.assertGreaterEqual(len(self.declared), 8,
                                "only %d session commands were read out of the declaration table"
                                % len(self.declared))
        self.assertTrue(api_doc.session_commands(self.payload),
                        "the exit reports no session command at all")
        self.assertTrue(api_doc.api_doc_session_commands(self.text),
                        "the document has no \"## Session commands\" section")
        self.assertTrue(api_doc.api_doc_session_params(self.text),
                        "the document shows no per-parameter row at all (what each parameter means and the"
                        " values it takes): that half of the criterion would spin on nothing")

    def test_the_export_reports_the_whole_declared_family_with_its_parameters(self):
        problems = export_session_problems(self.payload, self.declared)
        self.assertEqual(problems, [], "\n".join(problems))
        entries = [entry for entry in self.payload["session"]]
        self.assertTrue([entry for entry in entries if entry["params"]],
                        "not one session command reports a parameter: a consumer could not"
                        " really call any of them")
        self.assertTrue([param for entry in entries for param in entry["params"] if param.get("values")],
                        "not one session command declares a closed set of legal values, so the"
                        " 'a closed set carries its legal values' half of this criterion spins on nothing")
        self.assertTrue([param for entry in entries for param in entry["params"] if param.get("help")],
                        "not one session parameter carries a one-sentence help: a consumer learns nothing"
                        " about what to pass")
        for entry in entries:
            for param in entry["params"]:
                self.assertNotIn(" ", param["name"], "a parameter name carries a space: %r" % (entry,))

    def test_every_name_the_export_reports_is_one_the_module_really_has(self):
        proc = run_python_script("session-surface.py", SESSION_MODULE_SCRIPT)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        names = None
        for line in proc.stdout.splitlines():
            if line.startswith("SESSION "):
                names = ast.literal_eval(line[len("SESSION "):])
        self.assertIsNotNone(names, "the script reported no method list for mmdm.session:\n%s"
                             % text_of(proc))
        reported = [entry["name"] for entry in self.payload["session"]]
        problems = set_problems("session-module", reported, names,
                                "every session command the exit reports is a method the module really"
                                " has (and the other way round)")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_every_declared_parameter_name_shows_up_in_that_command_summary(self):
        """声明里那两处文本必须一致 参数的声明名 == 它摘要里写出的签名里的名字（逐条、按顺序）。"""
        problems = session_summary_problems(self.payload)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertTrue([entry for entry in self.payload["session"] if entry["params"]],
                        "not one session command declares a parameter, so this criterion spins on nothing")

    def test_the_document_lists_the_whole_family(self):
        problems = document_session_problems(self.payload, self.text)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_family_the_executor_implements_is_reported_and_documented(self):
        """声明表之外**还有**一份读数：那个执行器真的实现过哪几条（它才是"真的有的"那一侧）。"""
        implemented = implemented_session_commands()
        self.assertGreaterEqual(len(implemented), 8,
                                "only %d implemented session commands were read out of the dispatcher"
                                % len(implemented))
        exported = [entry["name"] for entry in self.payload["session"]]
        section = api_doc.api_doc_session_commands(self.text) or {}
        problems = implementation_problems(implemented, exported, section)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_document_and_the_export_agree_on_the_session_family(self):
        problems = api_doc.api_doc_problems(self.payload, self.text)
        self.assertEqual(problems, [], "\n".join(problems))


class TheSessionFamilyCounterProofTest(unittest.TestCase):
    """反证：声明表里剥掉一条（出口与文档各是什么读数）⇒ 三条判据都红并点名那一条。

    会话命令那一块是**声明表渲染出来的**，所以「表里少一行」与「出口少一条」是同一件事；注入落在
    出口这一侧，文档保持剥掉之前的样子 —— 那正是这三份读数必须互相看得见的那件事（判据不能改源码
    再重建那个 exe）。
    """

    @classmethod
    def setUpClass(cls):
        _proc, cls.payload = api_exit()
        cls.text = api_doc.api_doc_text(cls.payload)
        cls.declared = read_declared_session_commands()
        cls.implemented = implemented_session_commands()
        #   挑一条**实现里真的在**、而且收参数的会话命令：于是出口欠实现、文档欠出口，两条都在
        #   跑起来之后才看得见（判据不自己拼一份名单）。
        with_params = [entry["name"] for entry in cls.payload["session"]
                       if entry["params"] and entry["name"] in cls.implemented]
        cls.victim = with_params[0] if with_params else (
            cls.implemented[0] if cls.implemented else cls.payload["session"][0]["name"])

    def stripped(self):
        payload = copy.deepcopy(self.payload)
        payload["session"] = [entry for entry in payload["session"] if entry["name"] != self.victim]
        return payload

    def test_the_control_arm_is_silent(self):
        self.assertEqual(export_session_problems(self.payload, self.declared), [])
        self.assertEqual(document_session_problems(self.payload, self.text), [])
        self.assertEqual(api_doc.api_doc_problems(self.payload, self.text), [])

    def test_the_injection_really_changed_the_export(self):
        payload = self.stripped()
        self.assertIn(self.victim, self.declared,
                      "the counter-evidence picks a command the declaration table does not declare")
        self.assertIn(self.victim, [entry["name"] for entry in self.payload["session"]],
                      "the exit does not report %s to begin with => this counter-evidence spins on nothing"
                      % self.victim)
        self.assertIn(self.victim, api_doc.api_doc_session_commands(self.text) or {},
                      "the control group: the document does not list %s at all" % self.victim)
        self.assertNotIn(self.victim, [entry["name"] for entry in payload["session"]])
        self.assertEqual(len(payload["session"]), len(self.payload["session"]) - 1)

    def test_stripping_one_declaration_turns_the_export_red_and_names_it(self):
        problems = export_session_problems(self.stripped(), self.declared)
        self.assertTrue(problems, "one row of the declaration table is gone and the export side is still"
                                  " green => it spins on nothing")
        self.assertIn(self.victim, "\n".join(problems),
                      "when it goes red it has to name the missing command:\n%s" % "\n".join(problems))

    def test_stripping_one_declaration_turns_the_document_red_and_names_it(self):
        problems = document_session_problems(self.stripped(), self.text)
        self.assertTrue(problems, "the document still lists a command the declaration table lost and this"
                                  " verdict is still green")
        self.assertIn(self.victim, "\n".join(problems),
                      "when it goes red it has to name the missing command:\n%s" % "\n".join(problems))

    def test_stripping_one_declaration_turns_the_reconciliation_red_and_names_it(self):
        problems = api_doc.api_doc_problems(self.stripped(), self.text)
        self.assertTrue(problems, "the exit lost a session command and the document was not reconciled"
                                  " against it => the criterion spins on nothing")
        joined = "\n".join(problems)
        self.assertIn(self.victim, joined)
        self.assertIn("session-command-extra", joined)
        self.assertEqual(api_doc.api_doc_problems(self.stripped(),
                                                  api_doc.api_doc_text(self.stripped())), [],
                         "rendering that same exit once turns it green => the red just now came from the"
                         " stale document, not from a criterion nothing can satisfy")

    def test_stripping_one_declaration_turns_the_implementation_reading_red_and_names_it(self):
        self.assertIn(self.victim, self.implemented,
                      "control group: the executor does not implement %s, so this arm would spin on"
                      " nothing" % self.victim)
        payload = self.stripped()
        exported = [entry["name"] for entry in payload["session"]]
        problems = implementation_problems(self.implemented, exported,
                                           api_doc.api_doc_session_commands(self.text) or {})
        self.assertTrue(problems, "the executor still implements a command the exit dropped and this"
                                  " verdict is still green")
        joined = "\n".join(problems)
        self.assertIn(self.victim, joined,
                      "when it goes red it has to name the missing command:\n%s" % joined)
        self.assertIn("and the exit does not report it", joined)
        #   文档跟着出口一起重建时（打包时就是那样）文档那一侧也欠它 —— 同一条判据的另一半。
        rebuilt = implementation_problems(self.implemented, exported,
                                         api_doc.api_doc_session_commands(api_doc.api_doc_text(payload)) or {})
        self.assertTrue(rebuilt, "the document was rerendered from that same exit and is still green")
        rebuilt_joined = "\n".join(rebuilt)
        self.assertIn(self.victim, rebuilt_joined)
        self.assertIn("and the document does not report it", rebuilt_joined)

    def test_deleting_the_section_from_the_document_turns_it_red_and_names_it(self):
        lines = self.text.splitlines()
        #   这一族现在是**一条命令一节**：删掉那一节（标题到下一个标题之前的最后一个非空行）才叫
        #   "这一条从文档里没了"。区间由文档自己的形状给出（skill_doc 那一份读法），判据不猜它有几行。
        found = [(start, end) for (heading, start, end), group in
                 zip(skill_doc.doc_sections(self.text), skill_doc.doc_section_groups(self.text))
                 if group == api_doc.API_DOC_SESSION_HEADING
                 and heading == api_doc.API_DOC_SECTION_PREFIX + self.victim]
        self.assertEqual(len(found), 1,
                         "the document does not hold exactly one section for %s => this injection judges"
                         " nothing: %r" % (self.victim, found))
        start, end = found[0]
        kept = lines[:start - 1] + lines[end:]
        self.assertEqual(len(kept), len(lines) - (end - start + 1),
                         "this injection did not drop exactly that section => it judges nothing")
        problems = api_doc.api_doc_problems(self.payload, "\n".join(kept) + "\n")
        self.assertTrue(problems, "a session command was dropped from the document and the two sides are"
                                  " still reconciled")
        joined = "\n".join(problems)
        self.assertIn(self.victim, joined)
        self.assertIn("session-command-missing", joined)

    def test_dropping_one_parameter_name_turns_it_red_and_names_the_parameter(self):
        """参数不是「收两个」那个计数：少一个**名字**也要点名（消费者拼不出调用就等于没有参数）。"""
        payload = copy.deepcopy(self.payload)
        entry = next(item for item in payload["session"] if len(item["params"]) > 1)
        victim_param = entry["params"][-1]["name"]
        entry["params"] = entry["params"][:-1]
        problems = api_doc.api_doc_problems(payload, self.text)
        self.assertTrue(problems, "%s lost the parameter %s and the two sides are still reconciled"
                                  % (entry["name"], victim_param))
        joined = "\n".join(problems)
        self.assertIn(entry["name"], joined)
        self.assertIn(victim_param, joined, "when it goes red it has to name that parameter:\n%s" % joined)

    def test_changing_one_parameter_help_in_the_export_turns_it_red_and_names_it(self):
        """反证（出口那一侧）改一个参数的**说明**、文档不重渲 ⇒ 红并点名那一个参数。

        这正是本票第 8 条那个方向：说明长在出口里（页内那份文档是**生成物**），改了出口不改文档
        必须判得出来。
        """
        payload = copy.deepcopy(self.payload)
        entry = next(item for item in payload["session"] if item["params"])
        victim = entry["params"][-1]
        victim["help"] = "a sentence the packaged document does not show"
        problems = api_doc.api_doc_problems(payload, self.text)
        self.assertTrue(problems, "%s's parameter %s changed its help and the two sides are still reconciled"
                                  % (entry["name"], victim["name"]))
        joined = "\n".join(problems)
        self.assertIn(entry["name"], joined)
        self.assertIn(victim["name"], joined, "when it goes red it has to name that parameter:\n%s" % joined)
        self.assertEqual(api_doc.api_doc_problems(payload, api_doc.api_doc_text(payload)), [],
                         "rendering that same exit once turns it green => the red just now came from the"
                         " stale document, not from a criterion nothing can satisfy")

    def test_changing_one_what_it_means_cell_by_hand_turns_it_red_and_names_it(self):
        """反证（文档那一侧）手改文档里那一格 ⇒ 红并点名那一条命令与那个参数。"""
        entry = next(item for item in self.payload["session"] if len(item["params"]) > 1)
        victim = entry["params"][-1]["name"]
        lines = self.text.splitlines()
        #   那一行住在这条命令**自己那一节**里（一列：参数名 / 它什么意思 / 接受哪些取值）：按组把
        #   那一节切出来，参数名撞车（别的命令也有同名的参数）就不会读错行。
        found = [(start, end) for (heading, start, end), group in
                 zip(skill_doc.doc_sections(self.text), skill_doc.doc_section_groups(self.text))
                 if group == api_doc.API_DOC_SESSION_HEADING
                 and heading == api_doc.API_DOC_SECTION_PREFIX + entry["name"]]
        self.assertEqual(len(found), 1,
                         "the document does not hold exactly one section for %s: %r" % (entry["name"], found))
        start, end = found[0]
        want = "| %s |" % victim
        touched = [index for index in range(start - 1, end) if lines[index].startswith(want)]
        self.assertEqual(len(touched), 1,
                         "that parameter has more than one row inside its own section: %r" % touched)
        edited = list(lines)
        edited[touched[0]] = "| %s | a sentence no exit reported | (any value) |" % victim
        problems = api_doc.api_doc_problems(self.payload, "\n".join(edited) + "\n")
        self.assertTrue(problems, "a hand-edited 'what it means' cell and the two sides are still reconciled")
        joined = "\n".join(problems)
        self.assertIn(entry["name"], joined)
        self.assertIn(victim, joined, "when it goes red it has to name that parameter:\n%s" % joined)

    def test_a_summary_naming_another_parameter_turns_it_red_and_names_it(self):
        """反证 摘要里那个名字与声明那一格不一致 ⇒ 红并点名那条命令（keypose 当初就是这样）。"""
        payload = copy.deepcopy(self.payload)
        entry = next(item for item in payload["session"] if len(item["params"]) == 1)
        entry["summary"] = "%s(another_name)" % entry["name"]
        problems = session_summary_problems(payload)
        self.assertTrue(problems, "the declaration and its own summary disagree about the parameter name and"
                                  " the criterion is still green")
        joined = "\n".join(problems)
        self.assertIn(entry["name"], joined)
        self.assertIn("another_name", joined, "when it goes red it has to name that other name:\n%s" % joined)
        self.assertNotIn(entry["name"], "\n".join(session_summary_problems(self.payload)),
                         "control group: the export as it really is does not go red")

    def test_a_command_the_export_does_not_report_turns_it_red_and_names_it(self):
        payload = copy.deepcopy(self.payload)
        payload["session"].append({"name": "fake_probe",
                                   "params": [{"name": "value", "required": True, "takes_value": True,
                                               "help": "a fake parameter", "values": []}],
                                   "summary": "a fake session command"})
        problems = api_doc.api_doc_problems(payload, self.text)
        self.assertTrue(problems, "the exit gained a session command and the criterion is still green")
        joined = "\n".join(problems)
        self.assertIn("fake_probe", joined, "when it goes red it has to name that command: %s" % joined)
        self.assertIn("session-command-missing", joined)
        self.assertEqual(api_doc.api_doc_problems(payload, api_doc.api_doc_text(payload)), [],
                         "rendering that same exit once turns it green")


class CounterProofTest(unittest.TestCase):
    """反证：把「出口变了 / 文档变了」的那一样改坏，判据必须红并点名。"""

    @classmethod
    def setUpClass(cls):
        _proc, cls.payload = api_exit()
        cls.text = api_doc.api_doc_text(cls.payload)

    def test_a_fake_visible_operator_in_the_registry_turns_it_red_and_names_it(self):
        """出口里多一个可见算子而文档没跟着长 ⇒ 红，并点名是哪一个算子。"""
        payload = copy.deepcopy(self.payload)
        payload["operators"].append({"name": "fake_probe", "summary": "a fake entry",
                                     "visible": True, "requires_context": False,
                                     "context_requirements": [], "writes_edit_data": False,
                                     "params": []})
        problems = api_doc.api_doc_problems(payload, self.text)
        self.assertTrue(problems, "the exit gained a visible operator and the criterion is still green => it spins on nothing")
        joined = "\n".join(problems)
        self.assertIn("fake_probe", joined, "when it goes red it has to name that operator: %s" % joined)
        self.assertIn("no section", joined, joined)
        self.assertEqual(api_doc.api_doc_problems(payload, api_doc.api_doc_text(payload)), [],
                         "rendering the same exit once turns it green => the red just now came from that old document, not from the criterion itself")

    def test_a_section_the_exit_does_not_report_turns_it_red(self):
        payload = copy.deepcopy(self.payload)
        payload["operators"] = [entry for entry in payload["operators"] if entry["name"] != "bake"]
        problems = api_doc.api_doc_problems(payload, self.text)
        self.assertTrue(problems, "the exit under-reports a visible operator and the criterion is still green")
        joined = "\n".join(problems)
        self.assertIn("bake", joined, "when it goes red it has to name the extra section: %s" % joined)

    def test_deleting_one_section_from_the_document_turns_it_red(self):
        text = self.text
        start = text.index(api_doc.API_DOC_SECTION_PREFIX + "bake")
        end = text.index(api_doc.API_DOC_SECTION_PREFIX, start + 10)
        problems = api_doc.api_doc_problems(self.payload, text[:start] + text[end:])
        self.assertTrue(problems, "deleting a section of the document and the criterion is still green")
        self.assertIn("bake", "\n".join(problems))

    def test_one_parameter_flag_drifting_turns_it_red(self):
        text = self.text.replace("| --model | yes | yes |", "| --model | no | yes |", 1)
        self.assertNotEqual(text, self.text, "this injection did not change a single byte => it judges nothing")
        problems = api_doc.api_doc_problems(self.payload, text)
        self.assertTrue(problems, "one parameter flag was changed and the criterion is still green")
        joined = "\n".join(problems)
        self.assertIn("model", joined, joined)
        self.assertIn("param-drift", joined, joined)

    def test_a_second_version_literal_turns_it_red(self):
        problems = api_doc.api_doc_problems(self.payload, self.text + self.payload["version"] + "\n")
        self.assertTrue(problems, "the document holds a second version literal and the criterion is still green")
        self.assertIn("version-literal", "\n".join(problems))



def skill_text_of(payload):
    """从出口渲染出来的那份 SKILL —— 与那份 Python API 文档**同一次渲染**的另一个产物。

    两者读的是同一个 payload：文档是 api_doc.api_doc_text(payload)，SKILL 数的是**这一串字节**的
    行号，所以这里不给 SKILL 留"自己读一次文档"的余地。
    """
    return skill_doc.skill_doc_text(payload, api_doc.api_doc_text(payload))


class TheSkillDocumentTest(unittest.TestCase):
    """SKILL：与那份文档同一趟、同一个出口渲染出来，只写简介与**指向文档的行号区间**。

    这里判的是**指针**（不需要包）。两条"双向"是同一件事的两面：

      * SKILL 里出现的名字集合 == 出口**经那一个渲染器**产出的那一节的集合；
      * 每条指针的区间首行就是那一节的标题（原文），且区间数 == 文档里那几节的数量。

    判据**不是**"两份文档互相对账"：两份是同一次渲染的两个产物。能漂的只有指针，而指针正是这里判的。
    """

    @classmethod
    def setUpClass(cls):
        _proc, cls.payload = api_exit()
        cls.doc = api_doc.api_doc_text(cls.payload)
        cls.text = skill_text_of(cls.payload)

    def test_the_readings_are_not_empty(self):
        """控制组：三份读数都读到了东西 —— 否则下面几条都会变成空转。"""
        sections = skill_doc.doc_sections(self.doc)
        self.assertGreaterEqual(len(sections), 8,
                                "only %d sections were read out of the document: this criterion is scanning an empty thing"
                                % len(sections))
        self.assertTrue(api_doc.visible_operators(self.payload), "that export point reports no visible operator")
        pointers = skill_doc.skill_pointers(self.text)
        self.assertGreaterEqual(len(pointers), 8,
                                "only %d pointers were read out of the skill: this criterion is scanning an empty thing"
                                % len(pointers))

    def test_the_skill_and_the_export_agree_both_ways(self):
        self.assertEqual(skill_doc.skill_doc_problems(self.payload, self.doc, self.text), [],
                         "the skill and the export of the same binary are not reconciled")

    def test_every_pointer_lands_on_the_heading_of_the_section_it_names(self):
        doc_lines = self.doc.splitlines()
        pointers = skill_doc.skill_pointers(self.text)
        sections = skill_doc.doc_sections(self.doc)
        self.assertEqual([heading for heading, _start, _end, _summary in pointers],
                         [heading for heading, _start, _end in sections],
                         "the skill names another set of sections (or another order) than the document has")
        for heading, start, end, _summary in pointers:
            landed = doc_lines[start - 1] if 1 <= start <= len(doc_lines) else "(past the end of the document)"
            self.assertEqual(landed, heading,
                             "the first line of the range the skill gives for %r is not that section's heading: %r"
                             % (heading, landed))
            self.assertLessEqual(start, end, "the skill gives %r an empty or inverted range %d-%d" % (heading, start, end))

    def test_the_names_it_shows_are_the_ones_the_export_reports(self):
        shown = {heading for heading, _start, _end, _summary in skill_doc.skill_pointers(self.text)}
        self.assertEqual(shown, set(skill_doc.export_sections(self.payload)),
                         "the names in the skill are not the sections that export renders (both directions matter)")

    def pointers_with_their_groups(self):
        """每一条指针 + 它在文档里的**哪一组**（两份读数都是从**同一份文档**数出来的，逐项对齐）。

        为什么必须有"组"：`### dump_bones` 这个名字**两处都用**（`## Operators` 之下一节、
        `## Session commands` 之下一节），只按标题字符串分辨的话，命令那一行会被当成算子那一节。
        """
        sections = skill_doc.doc_sections(self.doc)
        groups = skill_doc.doc_section_groups(self.doc)
        pointers = skill_doc.skill_pointers(self.text)
        self.assertEqual([heading for heading, _start, _end, _summary in pointers],
                         [heading for heading, _start, _end in sections],
                         "the pointers and the sections of the document are not the same list (or order)")
        return list(zip(pointers, groups))

    def test_every_operator_pointer_carries_the_summary_the_document_shows(self):
        """一句话摘要 算子那一节索引行上的那一句 == **文档自己显示的那一句**（逐字，逐算子）。

        判据解析的是**渲染出来的那份文档**（api_doc.py 的解析），不是从出口另取一份 —— "两份文档互相
        对账"那种东西不做。固定那五节没有可解析的算子 summary，它们的那一句由生成器写死（另判）。
        """
        shown = api_doc.api_doc_sections(self.doc)
        wanted = {str(entry.get("name", "")) for entry in api_doc.visible_operators(self.payload)}
        self.assertTrue(wanted, "that export point reports no visible operator: this criterion would spin on nothing")
        checked = []
        for (heading, _start, _end, summary), group in self.pointers_with_their_groups():
            if group != api_doc.API_DOC_OPERATORS_HEADING:
                continue
            if not heading.startswith(api_doc.API_DOC_SECTION_PREFIX):
                continue
            name = heading[len(api_doc.API_DOC_SECTION_PREFIX):]
            if name not in wanted:
                continue
            self.assertIn(name, shown, "the document has no section for the operator %s" % name)
            self.assertEqual(summary, shown[name]["summary"],
                             "the skill says %s is %r and the document itself shows %r"
                             % (heading, summary, shown[name]["summary"]))
            checked.append(name)
        self.assertEqual(sorted(checked), sorted(wanted),
                         "this criterion has to check one summary per visible operator (checked %r)" % sorted(checked))

    def test_every_session_pointer_carries_the_summary_the_document_shows(self):
        """会话命令那一族同一条规矩（**按组**）：那一行的一句必须是文档那一节**自己**显示的那一句。

        这一条正是`dump_bones`那一处的判据：命令那一节与算子那一节同名，两节各有各的一句；把某一节
        的摘要取成了另一组的那一句（生成器少给了组信息就是那个病），这里逐字比得出来。
        """
        shown = api_doc.api_doc_session_rows(self.doc) or {}
        wanted = {str(entry.get("name", "")) for entry in api_doc.session_commands(self.payload)}
        self.assertTrue(wanted, "that export point reports no session command: this criterion would spin on nothing")
        checked = []
        for (heading, _start, _end, summary), group in self.pointers_with_their_groups():
            if group != api_doc.API_DOC_SESSION_HEADING:
                continue
            if not heading.startswith(api_doc.API_DOC_SECTION_PREFIX):
                continue
            name = heading[len(api_doc.API_DOC_SECTION_PREFIX):]
            self.assertIn(name, wanted, "the skill names %r as a session command; the export does not" % name)
            self.assertIn(name, shown, "the document has no section for the session command %s" % name)
            self.assertEqual(summary, shown[name]["summary"],
                             "the skill says %s is %r and the document itself shows %r for that session"
                             " command" % (heading, summary, shown[name]["summary"]))
            checked.append(name)
        self.assertEqual(sorted(checked), sorted(wanted),
                         "this criterion has to check one summary per session command (checked %r)"
                         % sorted(checked))

    def test_it_carries_no_second_table(self):
        """第二份算子表 / 会话命令表不许在这里长出来：表只住在那份文档里。"""
        for number, line in enumerate(self.text.splitlines(), 1):
            self.assertFalse(line.strip().startswith("|"),
                             "line %d of the skill is a table row: the operator table and the session-command table live in the document"
                             % number)
        for header in api_doc.TABLE_HEADERS:
            self.assertNotIn(header, self.text, "the skill repeats the table header %r" % header)

    def test_the_header_a_harness_shows_is_there(self):
        name, description = skill_doc.skill_header(self.text)
        self.assertTrue(name.strip(),
                        "the skill carries no name in its frontmatter (that is the name a harness directory shows)")
        self.assertTrue(description.strip(),
                        "the skill carries no description in its frontmatter (that is the sentence a harness directory shows)")

    def test_rendering_twice_gives_the_same_bytes(self):
        self.assertEqual(self.text, skill_text_of(self.payload),
                         "rendering the same export twice does not give the same bytes => the package cannot be byte-for-byte reproducible")

    def test_no_machine_path_and_no_date_in_the_skill(self):
        needles = common.machine_path_needles()
        self.assertTrue(needles, "the needles are empty => this criterion spins on nothing")
        hits = [needle for needle in needles if needle in self.text]
        self.assertEqual(hits, [], "an absolute path of the build machine showed up in the skill: %r" % hits)
        dates = re.findall(r"[0-9]{4}-[0-9]{2}-[0-9]{2}|\b[0-9]{2}:[0-9]{2}:[0-9]{2}\b", self.text)
        self.assertEqual(dates, [], "a date / time of day showed up in the skill (no generation time is allowed): %r" % dates)

    def test_the_line_endings_are_lf_only(self):
        self.assertNotIn("\r", self.text, "the skill holds a CR: the line endings have to stay LF (ADR-0016)")

    def test_the_prose_source_sits_under_a_deterministic_line_ending_rule(self):
        """散文源住在 tools/ 下：那条 \"* text eol=lf\" 就是它的规则（ADR-0016，规则住在被管的那棵树旁边）。

        渲染器另外还把它的行尾归一化一次（splitlines + LF 拼回去），所以包内那一份的字节不随检出配置
        变；这条判据钉的是"规则真的在"这件事。包内那一份的规则是**暂存根**那条（tests/test_84b...py）。
        """
        proc = subprocess.run(["git", "-C", ROOT, "check-attr", "text", "eol", "--", skill_doc.PROSE_PATH],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertEqual(proc.returncode, 0,
                         "git check-attr cannot say anything about %s: %s"
                         % (skill_doc.PROSE_NAME, (proc.stderr or proc.stdout).strip()))
        table = {}
        for line in proc.stdout.splitlines():
            if not line.strip():
                continue
            _path, attribute, value = line.rsplit(":", 2)
            table[attribute.strip()] = value.strip()
        self.assertEqual(table.get("text"), "set",
                         "%s has no certain line-ending rule (text=%s): without one its bytes vary with core.autocrlf"
                         % (skill_doc.PROSE_NAME, table.get("text")))
        self.assertEqual(table.get("eol"), "lf",
                         "%s has text but no eol (text=%s eol=%s): that is still platform dependent"
                         % (skill_doc.PROSE_NAME, table.get("text"), table.get("eol")))
        with open(skill_doc.PROSE_PATH, "rb") as handle:
            raw = handle.read()
        self.assertNotIn(b"\r", raw,
                         "the prose source holds a CR: the rule says LF and the file on disk has to agree")



class TheSkillPointerCounterProofTest(unittest.TestCase):
    """反证：文档挪一行 / 挪走一节，SKILL 少一条名字 / 多一条名字 ⇒ 指针判据必须红并点名它。

    这就是本票验收清单上那条反证（**落点指错不许静默通过**）：注入落在**文档**那一侧 —— 数据挪了、
    指针没跟着重排 —— 因为判据不许改源码再重建那个 exe。
    """

    @classmethod
    def setUpClass(cls):
        _proc, cls.payload = api_exit()
        cls.doc = api_doc.api_doc_text(cls.payload)
        cls.text = skill_text_of(cls.payload)
        cls.sections = skill_doc.doc_sections(cls.doc)

    def problems(self, doc=None, text=None):
        return skill_doc.skill_doc_problems(self.payload,
                                            self.doc if doc is None else doc,
                                            self.text if text is None else text)

    def one_pointer_name(self):
        """挑一节**名字唯一**的当那一条指针的落点。

        有的名字两处都用（会话那一族的 `dump_bones` / `window` 与算子各有一节），它们本来就有两条
        指针 —— 拿它们当"一条指针"的反证会一次删掉两行，判的就不是这件事了。所以这里**先自证**
        这个名字只有一条指针，再把它交给注入。
        """
        counts = {}
        for heading, _start, _end in self.sections:
            counts[heading] = counts.get(heading, 0) + 1
        for heading, _start, _end in reversed(self.sections):
            if counts[heading] == 1:
                return heading
        self.fail("every section name appears twice: this counter-proof cannot name one single pointer")

    def test_the_control_arm_is_silent(self):
        self.assertEqual(self.problems(), [])

    def test_inserting_one_line_into_the_document_shifts_every_range_and_turns_it_red(self):
        """验收清单上那一条 文档里多一行 ⇒ 区间整体偏移 ⇒ 红，并点名那条指针。"""
        lines = self.doc.splitlines()
        shifted = "\n".join(lines[:1] + ["a line that was not there when the skill was rendered"] + lines[1:]) + "\n"
        problems = self.problems(doc=shifted)
        self.assertTrue(problems,
                        "the document grew a line, so every range shifted by one, and the pointer criterion is still green")
        joined = "\n".join(problems)
        self.assertIn("skill-pointer-landing", joined)
        victim = self.sections[-1]
        self.assertIn("the skill says %r starts on line %d" % (victim[0], victim[1]), joined,
                      "when it goes red it has to name that pointer (the section and the line it claims): %s" % joined)

    def test_moving_one_section_away_turns_it_red_and_names_that_section(self):
        """把某一节从文档里挪走 ⇒ 红，并点名那一条指着它的指针。"""
        start = self.doc.index(api_doc.API_DOC_SECTION_PREFIX + "bake")
        end = self.doc.index(api_doc.API_DOC_SECTION_PREFIX, start + 10)
        problems = self.problems(doc=self.doc[:start] + self.doc[end:])
        self.assertTrue(problems, "a section was moved out of the document and the pointer criterion is still green")
        joined = "\n".join(problems)
        self.assertIn("skill-pointer-section", joined)
        self.assertIn(api_doc.API_DOC_SECTION_PREFIX + "bake", joined,
                      "when it goes red it has to name that section: %s" % joined)

    def test_a_name_the_export_does_not_report_turns_it_red(self):
        text = self.text + "- `### fake_probe` -> %s:1-2, a sentence that export never reported\n" % skill_doc.SKILL_REFERENCE
        joined = "\n".join(self.problems(text=text))
        self.assertIn("skill-name-not-exported", joined)
        self.assertIn("fake_probe", joined, "when it goes red it has to name that name: %s" % joined)

    def test_dropping_one_name_from_the_skill_turns_it_red_and_names_it(self):
        victim = self.one_pointer_name()
        kept = [line for line in self.text.splitlines()
                if not line.startswith(skill_doc.SKILL_POINTER_PREFIX + victim)]
        self.assertEqual(len(kept), len(self.text.splitlines()) - 1,
                         "this injection did not drop a single line => it judges nothing")
        joined = "\n".join(self.problems(text="\n".join(kept) + "\n"))
        self.assertIn("skill-name-missing", joined)
        self.assertIn(victim, joined, "when it goes red it has to name that name: %s" % joined)

    def test_a_table_in_the_skill_turns_it_red(self):
        joined = "\n".join(self.problems(text=self.text + "| --model | yes | yes | some help |\n"))
        self.assertIn("skill-table", joined)

    def test_a_line_that_looks_like_a_pointer_but_is_not_turns_it_red(self):
        """一行像指针却不是那个形状 ⇒ 红（不然判据读漏一行也是绿）。"""
        joined = "\n".join(self.problems(text=self.text + "- `### bake` -> %s 97-120, a sentence\n"
                                       % skill_doc.SKILL_REFERENCE))
        self.assertIn("skill-pointer-shape", joined)

    def test_changing_one_summary_in_the_skill_turns_it_red_and_names_that_section(self):
        """反证 把 SKILL 里某一节的摘要改掉 ⇒ 红，并点名**那一节**（摘要必须来自文档自己）。

        注入落在 SKILL 那一侧：区间没动、名字也没动，动的只有那一句话 —— 于是红的必须是摘要那一条，
        不是落点或集合那几条。
        """
        victim = self.one_pointer_name()
        found = [item for item in skill_doc.skill_pointers(self.text) if item[0] == victim]
        self.assertEqual(len(found), 1, "the skill has no single pointer for %r: %r" % (victim, found))
        heading, start, end, summary = found[0]
        old_line = (skill_doc.SKILL_POINTER_PREFIX + heading + skill_doc.SKILL_POINTER_MIDDLE
                    + "%d-%d" % (start, end) + skill_doc.SKILL_POINTER_SUMMARY_SEP + summary)
        new_line = (skill_doc.SKILL_POINTER_PREFIX + heading + skill_doc.SKILL_POINTER_MIDDLE
                    + "%d-%d" % (start, end) + skill_doc.SKILL_POINTER_SUMMARY_SEP
                    + "a sentence the document does not show")
        self.assertIn(old_line, self.text, "that pointer line is not where this counter-proof thinks it is")
        joined = "\n".join(self.problems(text=self.text.replace(old_line, new_line)))
        self.assertIn("skill-summary-drift", joined,
                      "a changed summary in the skill and the criterion is still green: %s" % joined)
        self.assertIn(victim, joined, "when it goes red it has to name that section: %s" % joined)
        self.assertNotIn("skill-pointer-landing", joined,
                         "the summary counter-proof moved the range, so it judges another thing: %s" % joined)


class TheExitCodesHaveOneDefinitionTest(unittest.TestCase):
    """技术负责人登记的那一条：CLI 的退出码必须走注册表那**一份**定义。"""

    SOURCES = ("src/cli/main.cpp", "src/cli/embedded_python.cpp", "src/cli/api_json.cpp")
    #: main() 的返回只许是这几种：注册表那份定义，或者转发给一个同样问那份定义的函数
    #: （run_python_script 自己报的是 Python 前端的退出码，它内部也问同一份定义）。
    ALLOWED_RETURNS = ("mmdm::exit_code", "mmdm::print_python_info", "run_operator_command",
                       "run_data_dir_command", "run_batch", "mmdm::run_python_script")
    #: bool parse_params() 那个辅助函数的返回值不是进程退出码（它返回「解析成功没有」）。
    BOOL_HELPER_RETURNS = ("true", "false")

    @classmethod
    def setUpClass(cls):
        cls.texts = {}
        for rel in cls.SOURCES:
            with open(os.path.join(ROOT, rel.replace("/", os.sep)), encoding="utf-8") as handle:
                cls.texts[rel] = handle.read()

    def test_no_front_end_returns_a_numeric_exit_code(self):
        """退出码不许以字面量出现在**报进程的码**那条路上。

        两档判：main.cpp 与 api_json.cpp（它们只报进程码）里一个数字字面量都不许有；
        embedded_python.cpp 里 0 是允许的（refusal_exit_code() 的「不是拒绝」那个哨兵值，
        不是进程码），但 1 / 2 / 3 一律不许 —— 那三个正是「判否 / 拒绝 / 没有这条入口」。
        """
        every = re.compile(r"return\s+[0-9]\s*;")
        refusal_codes = re.compile(r"return\s+[123]\s*;")
        hits = []
        for rel, body in sorted(self.texts.items()):
            pattern = every if rel != "src/cli/embedded_python.cpp" else refusal_codes
            found = pattern.search(body)
            if found:
                hits.append("%s: %s" % (rel, found.group(0)))
        self.assertEqual(hits, [],
                         "there are still literal exit codes in the front end (the exit codes have exactly one "
                         "definition): %s" % hits)
        for rel in self.SOURCES:
            body = self.texts[rel]
            self.assertTrue("exit_code" in body,
                            "%s asks the registry definition nowhere at all" % rel)

    def test_every_exit_path_of_the_cli_asks_the_registry(self):
        main = self.texts["src/cli/main.cpp"]
        returns = [item.strip() for item in re.findall(r"return\s+([^;]+);", main)]
        bad = [item for item in returns
               if not item.startswith(self.ALLOWED_RETURNS)
               and item not in self.BOOL_HELPER_RETURNS]
        self.assertEqual(bad, [],
                         "these returns do not go through that one registry definition (only %s is allowed): %s"
                         % (self.ALLOWED_RETURNS, bad))
        for entry in ("exit_code_for(", "exit_code_refused(", "exit_code_judged("):
            self.assertIn(entry, main,
                          "src/cli/main.cpp has no %s -- who defines the code that path reports now?" % entry)

    def test_the_registry_still_defines_the_four_codes_in_one_place(self):
        with open(os.path.join(ROOT, "src", "operators", "registry.h"), encoding="utf-8") as handle:
            header = handle.read()
        for name in ("kExitJudgedYes", "kExitJudgedNo", "kExitRefused", "kExitNoEntry"):
            self.assertEqual(header.count(name), 1,
                             "%s shows up %d times in registry.h: the four codes are defined in exactly one place, writing "
                             "it a second time is a second map" % (name, header.count(name)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
