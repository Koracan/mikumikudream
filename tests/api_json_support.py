#!/usr/bin/env python3
"""test_84* 那一族共用的**起跑口与共用常量**（唯一一份）。

拆自 tests/test_84_api_json_exit.py（2009 行）：那一族按「判的那一族」切成几份之后，起跑口
（`api_exit` / run_mmdm / text_of / empty_cwd）、被不止一份读的常量（出口 schema 与退出码那几张表、
控制端口那几张键名单、那一族（`mmdm.session.*`）的名字）与控制端口那一块的形状判词都收在这里 ——
一处事实一处来源，谁都不复制一份。

这个文件**不是**判据模块（没有用例、不进任何档），所以它自己不带窗口声明。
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
import prose_forms   # noqa: E402
import skill_doc     # noqa: E402
import hashing       # noqa: E402

# 判据自己那两条共用读法（帮助的入口清单与逐算子参数表）：从既有模块借，**不抄一份**。
from test_27_invalid_params_exit_code import global_help_operators  # noqa: E402
from test_27_invalid_params_exit_code import help_param_table  # noqa: E402
from test_83_operator_declarations import run_unit  # noqa: E402

import tmp_root

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(BUILD, "mmdm.exe")
TMP = tmp_root.tmp_dir("t84-api-json")

API_SCHEMA = "mmdm.api/4"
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



#: 那一族（`mmdm.session.*`）在出口里那一块与那份文档里那一组**名字**。票 08 把它连同那个 Python
#: 命名空间一起删了，所以这一族今天判的就是"**不在**"：顶层键里没有那把键、那份文档里没有那一组。
#: 判据按这两个名字判缺席（那是那一族自己的名字，不是一份名录）。
DELETED_EXIT_KEY = "session"
DELETED_DOC_GROUP = "## Session commands"
#: 那一族里读数那一条的名字：反证把它塞回那份文档时用的就是它（它在出口里**没有**算子面，
#: 所以"出口没有的那一节"这句话在那份反证里读得出来）。
DELETED_DOC_ROW = "log"
