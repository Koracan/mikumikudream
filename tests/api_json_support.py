#!/usr/bin/env python3
"""test_84* 那一族共用的**起跑口与共用常量**（唯一一份）。

拆自 tests/test_84_api_json_exit.py（2009 行）：那一族按「判的那一族」切成几份之后，起跑口
（`api_exit` / run_mmdm / text_of / empty_cwd）、被不止一份读的常量（出口 schema 与退出码那几张表、
控制端口那几张键名单、那一族（`mmdm.session.*`）的名字）与控制端口那一块的形状判词都收在这里 ——
一处事实一处来源，谁都不复制一份。

这个文件**不是**判据模块（没有用例、不进任何档），所以它自己不带窗口声明。

它同时是**帮助页读数自己那份形状检查**的家（票 14）：`help_reading` / `listing_reading` /
`require_well_formed` —— 判「这一趟读回来的那一页成形吗」的那一问住在**一处**，因为问这一句的
判据有两族（test_84* 与 test_132），而"读数事故"与"产品缺陷"必须由同一把尺子分开。

票 01（help-page-short-reads）把同一把尺子接到了**剩下那些读帮助的站点**上：那两个程序各自的
`--help <名字>` 那一页是同一个形状（`help_reading` / `entry_reading` 只是两层薄壳），第一段帮助
用 `listing_reading` 的三个参数分（`operators:` 与 `entries:`、有收尾与没有收尾）；读一页的叫法
收成四个门（`operator_listing_text` / `operator_page_text` / `entry_listing_text` /
`entry_page_text`）—— 交回来的文本已经证明过成形，判据此后读到的"少了一行"只可能是产品。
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

# 判据自己那几条共用读法（帮助的入口清单、逐算子参数表、以及**读数自己**的形状）：从既有模块借，
# **不抄一份**（行的语法住在 test_27，成形检查住在这一份 —— 见文件下半那一段）。
from test_27_invalid_params_exit_code import global_help_operators  # noqa: E402
from test_27_invalid_params_exit_code import help_param_rows  # noqa: E402
from test_27_invalid_params_exit_code import help_param_table  # noqa: E402
from test_27_invalid_params_exit_code import usage_flags  # noqa: E402
from test_83_operator_declarations import run_unit  # noqa: E402

# 逐用例的"这一次判不了"（票 14 第二笔）：那条信号的**一个家**在同层的 not_judged.py（判据从这里
# 抛它、机器那半从那里 import 来接住它）—— 判据**不 import 机器那半**，所以这里读的是那一份。
from not_judged import NotJudged  # noqa: E402

import tmp_root

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(BUILD, "mmdm.exe")
TMP = tmp_root.tmp_dir("t84-api-json")

API_SCHEMA = "mmdm.api/8"
#: 退出码那四个值（判据自己写一份期望：它来自 ADR-0024 那张表，不是被测代码造出来的）。
EXIT_CODES = (0, 1, 2, 3)
#: 单测二进制里那两份声明集合的标记（名字的**另一份**期望值在那里）。
UNIT_DECL_MARKERS = {
    "context_rule": "exactly these entries answer whether the context is enough (",
    "internal": "exactly the acceptance instruments are internal (",
}
#: 单测二进制里那张退出码表的那一行。
UNIT_CODES_LINE = "one status -> exit code table (0 judged yes / 1 judged no / 2 refused / 3 no entry)"


def run_mmdm(*argv, cwd=None):
    os.makedirs(TMP, exist_ok=True)
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=cwd or ROOT)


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


#: 算子面那张表在出口里的键名（一处：判据按这个名字读那一张表）。
OPERATORS_KEY = "operators"


def api_json_payload(*argv):
    """mmdm --api-json 的正文：**算子面那几列的唯一取数口**（判据不各自起这个 subprocess）。

    算子面那几列（名字 / 一句人话 / 参数表里逐参数的名字、必填、路、类型、闭集取值 / 这条算子的路 /
    上下文那几位）只写在产品的注册表里，机读出口是它的读者 —— 所以判据问的是这一份，而不是
    src/session/session_decls.cpp 的源码文本。表内私有列（这一行属于哪一类、有没有算子面、造不造会话）
    **不在这里**：它们不住在任何产品出口里，读法只有一处（tests/test_124 的 parse_rows）。

    出口报的算子表是空的就抛：一个算子都没有时，下面每一条对账都会空转（空表必须红）。
    """
    proc, payload = api_exit(*argv)
    operators = payload.get(OPERATORS_KEY) if isinstance(payload, dict) else None
    if not isinstance(operators, list) or not operators:
        raise AssertionError("%s --api-json reports %r under %r (rc=%d, %d character(s)): not one operator"
                             " means every reconciliation against the operator face spins on nothing"
                             % (MMDM, type(operators).__name__, OPERATORS_KEY, proc.returncode,
                                len(proc.stdout or "")))
    return payload


def operator_face(*argv):
    """这一版产品自己的算子面：{名字: 出口里那一行}（同一个取数口，按名字索引一次）。"""
    return dict((str(entry.get("name")), entry)
                for entry in api_json_payload(*argv)[OPERATORS_KEY])


#: 出口里 control_port 那一块的键（键序写死在 src/cli/api_json.h 那张形状里：这里只钉有哪几把）。
CONTROL_PORT_KEYS = ("protocol", "ops", "request_fields", "response_fields", "widget_fields",
                     "phase_fields", "status_fields", "limit_fields", "control_absent_fields",
                     "control_block_fields", "limits", "max_clients", "poll_interval_ms")
#: 逐算子与逐参数那两格「路」的名字（票 07 加的：一条算子在哪几个前端有入口、一条参数在哪几条
#: 路上会被履行）。顺序是**定死的**（execute 在前、invoke 在后），出口按它排。
WAY_NAMES = ("execute", "invoke")
#: 那一格在这两层都叫同一个名字（出口里一处键名，判据只写这一次）。
WAYS_KEY = "ways"


def _one_ways_cell_problems(label, cell, allow_empty=False):
    """一格「路」：每一项都是那个闭集里的名字、不重复、顺序 = 那个定序。

    allow_empty 只对**参数**那格开：一条参数可以哪条路都不履行（它留在表里是为了按名拒绝它），
    那时出口报的是空数组。算子那格不开 —— 一条算子没有任何一条路就是一条谁都调不起来的入口，
    而那个结论由安装期先报问题（见 fill_the_parameter_ways 家族）。
    """
    problems = []
    if not isinstance(cell, list) or (not cell and not allow_empty):
        return ["ways-cells: %s reports the ways %r (expected a non-empty list of names: %s)"
                % (label, cell, " / ".join(WAY_NAMES))]
    for item in cell:
        if not isinstance(item, str) or item not in WAY_NAMES:
            problems.append("ways-cells: %s reports the way %r, which is not one of %s"
                            % (label, item, " / ".join(WAY_NAMES)))
    if len(cell) != len(set(cell)):
        problems.append("ways-cells: %s reports the same way twice: %r" % (label, cell))
    positions = [WAY_NAMES.index(item) for item in cell
                 if isinstance(item, str) and item in WAY_NAMES]
    if positions != sorted(positions):
        problems.append("ways-cells: %s reports the ways in the order %r, the fixed order is %s"
                        % (label, cell, " then ".join(WAY_NAMES)))
    return problems


def ways_cell_problems(payload):
    """**每一条算子与每一条参数**都报出自己的「路」，且那几格只含定序的那两个名字。

    射程（这一问判什么、不判什么）：它判的是**出口的形状** —— 那两格在不在、里面的名字是不是那个
    闭集、顺序对不对。它**不**判某条算子实际有哪几条路（那是声明与安装期那一侧的事，
    tests/test_142 按行对账），也不判某个参数的适用域对不对（tests/test_05 那几个族判拒绝）。
    为什么这一条与涨号一起判：旧号里根本没有这两格，所以"这两格没了而不换号"这件事只可能在这里现形。
    """
    operators = payload.get("operators")
    if not isinstance(operators, list) or not operators:
        return ["ways-cells: the exit reports no operator at all (this criterion would spin on nothing)"]
    problems = []
    for entry in operators:
        name = str(entry.get("name", "?"))
        if WAYS_KEY not in entry:
            problems.append("ways-cells: the operator %s carries no %r cell (that cell says which front"
                            " ends have an entry for it)" % (name, WAYS_KEY))
        else:
            problems += _one_ways_cell_problems("the operator %s" % name, entry[WAYS_KEY])
        params = entry.get("params")
        if not isinstance(params, list):
            problems.append("ways-cells: the operator %s reports no parameter list: %r" % (name, params))
            continue
        for param in params:
            label = "the parameter %s of the operator %s" % (str(param.get("name", "?")), name)
            if WAYS_KEY not in param:
                problems.append("ways-cells: %s carries no %r cell (that cell says which ways honour it)"
                                % (label, WAYS_KEY))
            else:
                problems += _one_ways_cell_problems(label, param[WAYS_KEY], allow_empty=True)
    return problems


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


# ============================== help 页**读数自己**的形状（票 14） ==============================
#
# 这一族判的是「帮助渲染的那一份 == 出口声明的那一份」。**在让这份读数决定判决之前**先问一句：
# 读回来的那一页自己成形吗？
#
# 两个现场（2026-10-16 两趟集成读数各一条、复现不出来、形状同一个）说明为什么必须先问这一句：
# 子调用回来的 help 页短了一截（一条 `mmdm --help ik_takeover_probe -> rc=0 (stdout 0 characters in all)`，
# 一条少了 collapse 的最后一个参数 pmx_ik_fold），而判词说的是**产品**没有渲染那个参数 ——
# 把一次**读数事故**说成了**产品缺陷**。
#
# 期望值**不取自** `--api-json`（那是接下来要对账的**另一侧**，拿它当"该有的行"就会把产品真正的
# 渲染缺陷说成读数事故）：成形检查判的是**这一页自己**的自洽。渲染器
# （src/cli/main.cpp:print_operator_help）把同一个 op.params 走两遍 —— usage 行一遍、`params:`
# 那一段一遍 —— 所以一次**完整**的读数里这两处**不可能**不同；不同只可能是这一份读数的字节少了一截。
# 这条形状因此两头都站得住：它抓得住"被截短"（两条现场都落在它里面），也不会把产品的渲染缺陷
# 说成读数事故。

#: 一份 help 页读数短了一截时，判词的**第一句**（唯一一处：判词、反证与自检都读这个名字）。
SHORT_READING_MARK = "the help page this run read back came back short"
#: `--help <算子>` 那一页的两段（渲染器每次都写这两段：少一段就是少了一截）。
USAGE_HEADING = "usage:"
PARAMS_HEADING = "params:"
#: 参数一个都没有时，那两页的 `params:` 段里那唯一一行（"这一段是空的"也是渲染出来的一个事实）。
NO_PARAMS_NOTE = "(none)"
#: 全局清单（`--help`）里那一段的名字。
OPERATORS_HEADING = "operators:"
#: 窗口那个程序的第一段帮助：入口清单那一段的名字，以及清单之后**唯一**那一句收尾。
#: 收尾那一行是这一页固定的结尾（渲染器每次都写它），所以"它不在"就是这份读数没读到那里。
ENTRIES_HEADING = "entries:"
ENTRIES_CLOSING_NOTE = "(--help reads the entry table and runs nothing"
#: 两个程序各自的用法行起头：`--help <名字>` 那一页 usage 段里那一串 flag 就是这一页的参数。
CLI_PROGRAM = "mmdm"
ENTRY_PROGRAM = "mmdm_gui"


class ShortReading(NotJudged):
    """**这一趟读回来的 help 页短了一截** —— 它不是对产品的判决。

    它只在判据的那一侧用：读数的**前提**不成形时，这一格没有结论（既不是"产品被判为否"，也不是
    "通过"）。它**不许**用来把"产品看起来不对、而我不确定"记成"这次判不了"：判据知道产品不对，
    就照旧红（红是要人看的东西）。

    它就是 runner 那条逐用例的"没判定"出口（票 load/14 的第二笔：`run_all_collect.NotJudged`）
    在这个族里的名字 —— 抛出点只有一处（本文件的 `require_well_formed`），于是 [CASE] 行上
    `status=unknown` 的理由那一格就是本文件的 `short_reading_report`，整跑落到码表上的
    "没产出判定"（3 / 入口 7）而不是"判定为否"（1）。
    """


class FedReading(object):
    """**喂进来**的一份读数（反证用）：三格与 `subprocess.run(..., capture_output=True, text=True)` 一样。

    为什么反证只能喂数据：这台机器上没法让产品真的吐一份短页（那正是这一票的现场形状 ——
    "复现不出来"），所以"剪短一截"这件事由判据自己按字节做，产品那一侧不参与。
    """

    def __init__(self, text, rc=0, stderr=""):
        self.stdout = text
        self.stderr = stderr
        self.returncode = rc


def _preview(text, chars=400):
    return repr(text[:chars]) if text else "(empty)"


def _headline(text):
    """这一页的第一行非空行（判"这一页是不是那个算子的页"）。"""
    for line in text.splitlines():
        if line.strip():
            return line.strip()
    return ""


def _base_reading_problems(label, proc):
    """两种 help 页共有的那几格：rc、非空、以换行结尾（截在行中间时没有）。"""
    text = proc.stdout or ""
    problems = []
    if proc.returncode != 0:
        problems.append("%s came back with rc=%d (a help page is rc=0; stderr: %s)"
                        % (label, proc.returncode, _preview(proc.stderr)))
    if not text:
        problems.append("%s came back with 0 characters in all (stderr: %s)"
                        % (label, _preview(proc.stderr)))
    elif not text.endswith("\n"):
        problems.append("%s does not end in a newline: the bytes stop in the middle of a line"
                        " (last line: %s)" % (label, _preview(text.splitlines()[-1], 120)))
    return text, problems


def _name_list(names, cap=6):
    """几个名字 + 总数（"缺了哪些行"要读得出来，但不能把一行写成一份清单）。"""
    shown = list(names)[:cap]
    tail = ", ".join(shown) + (", ... (%d in all)" % len(names) if len(names) > cap else "")
    return tail


def _param_section_lines(text):
    """`params:` 那一段的行（到第一个空行或这一页的末尾为止）。"""
    lines = text.splitlines()
    stripped = [line.strip() for line in lines]
    if PARAMS_HEADING not in stripped:
        return []
    out = []
    for line in lines[stripped.index(PARAMS_HEADING) + 1:]:
        if not line.strip():
            break
        out.append(line)
    return out


def _page_reading(name, proc, declared, program, label):
    """一页 `--help <名字>` 读数 -> `(标签, 读数, 它自己的形状问题)`（问题为空 = 这一页成形）。

    **两个程序的那一页是同一个形状**（渲染器把同一张参数表走两遍：usage 行一遍、`params:` 那一段
    一遍），所以判它们的是同一份判词；只有"用法行起头是哪个程序名"与标签两格不同，而这两格是参数
    —— 某处要的那把尺子仍然是这一把，别处不复制一份。

    `declared` 是**声明里这个名字的参数名**（它只当"该不该有参数行"那一格的刻度："声明了参数而
    这一页一行都没有"；对账本身不在这里判）。

    判的全是**这份读数自己**：rc / 非空 / 以换行结尾 / 这是那个名字的那一页 / `usage:` 与
    `params:` 两段都在 / `params:` 那一段里以 `--` 开头却读不懂的行 / **这一页两处渲染的参数集合
    必须一致**（usage 行列出的 flags vs `params:` 那一段的行）/ `params:` 那一段既没有行也没有
    `(none)` / 声明了参数而这一页一行参数都没有。

    这条形状抓不住的截短（写在明处，不假装它判得动）：参数表不是这一页**最后**一个块的那几页
    （窗口探针那一页在参数表之后还印一段 op 语法），剪在那一段里的字节只有"以换行结尾"那一格
    抓得住；剪在一行的边界上时，它看起来与"这一段本来就这么长"一模一样。
    """
    declared = [str(item) for item in (declared or [])]
    text, problems = _base_reading_problems(label, proc)
    if not text:
        if declared:
            problems.append("%s: not one of the %d parameter row(s) the exit declares came back (%s)"
                            % (label, len(declared), _name_list(declared)))
        return label, proc, problems
    lines = text.splitlines()
    stripped = [line.strip() for line in lines]
    headline = _headline(text)
    if not headline.startswith(name + ":"):
        problems.append("%s is not the page of %s: its first non-empty line is %s"
                        % (label, name, _preview(headline, 120)))
    for heading in (USAGE_HEADING, PARAMS_HEADING):
        if heading not in stripped:
            problems.append("%s carries no %r section (every page renders both sections: a page"
                            " without it is a page that came back short)" % (label, heading))
    table, unreadable = help_param_rows(text)
    for line in unreadable:
        problems.append("%s: a line in its %r section cannot be read as a parameter row: %s"
                        % (label, PARAMS_HEADING, _preview(line.strip(), 120)))
    if not table and PARAMS_HEADING in stripped and NO_PARAMS_NOTE not in [
            line.strip() for line in _param_section_lines(text)]:
        #   那两页的 params: 段永远至少有一行：有参数就逐行渲染，没有就写 (none)。两者都没有，
        #   只可能是这一段被截掉了 —— 它与"产品不给参数"分得开。
        problems.append("%s renders neither a parameter row nor %r under %r (one of the two is "
                        "always there: a page with neither came back short)"
                        % (label, NO_PARAMS_NOTE, PARAMS_HEADING))
    flags = usage_flags(text, program)
    for missing in sorted(flags - set(table)):
        problems.append("%s: its usage line names --%s and its %r section renders no row for it"
                        % (label, missing, PARAMS_HEADING))
    for extra in sorted(set(table) - flags):
        problems.append("%s: its %r section renders --%s and its usage line does not name it"
                        % (label, PARAMS_HEADING, extra))
    if declared and not table:
        problems.append("%s renders not one parameter row although the exit declares %d of them (%s)"
                        % (label, len(declared), _name_list(declared)))
    return label, proc, problems


def help_reading(name, proc, declared=()):
    """一份 `mmdm --help <算子>` 读数（命令行那个程序；尺子见 `_page_reading`）。"""
    return _page_reading(name, proc, declared, CLI_PROGRAM, "--help %s" % name)


def entry_reading(name, proc, declared=()):
    """一份 `mmdm_gui --help <入口>` 读数（窗口那个程序；同一把尺子，见 `_page_reading`）。

    这里**不**判"这一页属于哪个程序"以外的任何产品事实：入口的参数表与命令行那个程序的参数表是
    同一种渲染（同一张声明表走两遍），所以它们的成形问题也由同一份判词回答。
    """
    return _page_reading(name, proc, declared, ENTRY_PROGRAM,
                         "%s --help %s" % (ENTRY_PROGRAM, name))


def listing_reading(proc, heading=OPERATORS_HEADING, label="--help", closing_note=None):
    """一份第一段帮助（`--help` 那份清单）读数 -> 同上。

    这一页的形状：一段固定抬头、然后每个可见名字**两行**（缩进 2 格的名字行 + 缩进 8 格的说明行）。
    一次完整的读数里这两行成对出现，所以"少了个尾巴 / 有一行既不是名字行也不是说明行 / 说明行
    在名字行前面 / 清单里夹着空行"只可能是这份读数短了一截。

    `heading` / `label` 是两份第一段帮助各自那一段的名字与那个程序的名字（命令行那个程序用
    `operators:`，窗口那个程序用 `entries:`）；`closing_note` 是清单之后**固定**的那一句收尾 ——
    窗口那个程序的那一页有它，命令行那个程序的那一页没有。

    有收尾的那一页因此多抓得住一种截短：丢掉整整几对之后，"这一页本来就这么长"与"读到一半就断了"
    由那一句收尾分开。没有收尾的那一页抓不住这种截短（写在明处，不假装它判得动）：剪的位置正好落在
    **一对的边界**上时，丢掉的几对看起来与"这份清单本来就这么长"一模一样 —— 那一页里没有第二处
    渲染这一份集合（逐名字的那几页才有那一处），所以那里没有更强的形状可用。
    """
    text, problems = _base_reading_problems(label, proc)
    if not text:
        return label, proc, problems
    lines = text.splitlines()
    stripped = [line.strip() for line in lines]
    if heading not in stripped:
        problems.append("%s carries no %r section (the listing has to say where the names start)"
                        % (label, heading))
        return label, proc, problems
    rows = lines[stripped.index(heading) + 1:]
    if closing_note is not None:
        at = [position for position, line in enumerate(rows) if line.startswith(closing_note)]
        if not at:
            problems.append("%s carries no closing note (%s): this page always ends with it, so a"
                            " listing without it is a listing that came back short"
                            % (label, _preview(closing_note, 80)))
        else:
            if any(line.strip() for line in rows[at[0] + 1:]):
                problems.append("%s keeps going after its closing note: %s"
                                % (label, _preview(rows[at[0] + 1].strip(), 120)))
            rows = rows[:at[0]]
    #   清单这一段自己的末尾可以有一个空行（页面排版），但段里不行：先掐掉尾部空行再逐行判。
    while rows and not rows[-1].strip():
        rows.pop()
    entries, pending = [], None
    for line in rows:
        if line.startswith("    "):
            if pending is None:
                problems.append("%s: a summary line came before any entry name (the listing stops"
                                " in the middle of a pair)" % label)
            pending = None
        elif line.startswith("  ") and line.strip():
            if pending is not None:
                problems.append("%s: the entry %s has no summary line below it"
                                % (label, pending))
            pending = line.strip()
            entries.append(pending)
        elif not line.strip():
            problems.append("%s has an empty line inside its %r section" % (label, heading))
        else:
            problems.append("%s: a line in its %r section is neither a name nor a summary"
                            " line: %s" % (label, heading, _preview(line.strip(), 120)))
    if pending is not None:
        problems.append("%s stops in the middle of a pair: %s is its last entry and it has no"
                        " summary line below it" % (label, pending))
    if not entries:
        problems.append("%s names nothing at all (a listing with an empty %r section is a listing"
                        " that came back short)" % (label, heading))
    return label, proc, problems


def short_readings(readings):
    """这一趟读回来的那几份里**短了一截**的（空 = 每一份都成形）。"""
    return [(label, proc, problems) for label, proc, problems in readings if problems]


def short_reading_report(label, proc, problems):
    """「这一趟读回来的 help 页短了一截」那一句话：算子 + 拿到多少字符 + 缺了哪些行。

    **它一句话都不许说产品坏了**：这一格里产品一次都没有被判过，所以判词自己把这件事说出来
    （读的人不必从退出码去猜 —— 那正是这一票要修的形状）。
    """
    text = proc.stdout or ""
    return ("%s: %s -> rc=%s, %d character(s) came back over %d line(s) (stderr: %s)\n"
            "  => this run's reading is what came up short; nothing about the product was judged here: %s"
            % (SHORT_READING_MARK, label, proc.returncode, len(text), len(text.splitlines()),
               _preview(proc.stderr), "; ".join(problems)))


def require_well_formed(readings):
    """这一趟读回来的那几份 help 页：成形就返回；短了一截就**具名**说清（不判产品）。

    这是这一族**唯一**的抛出点：抛的是 `ShortReading`，而它是一条 `NotJudged`（runner 那格逐用例的
    "这一次判不了"）—— 于是那一格记 `unknown`、理由就是 short_reading_report 那一句，整跑落到码表上
    的"没产出判定"（3 / 入口 7），既不是"判定为否"、也不是"通过"。
    """
    short = short_readings(readings)
    if short:
        raise ShortReading("\n".join(short_reading_report(label, proc, problems)
                                      for label, proc, problems in short))


def operator_page_text(proc, name, declared=()):
    """一页 `--help <算子>` 的**文本**：先用这一页自己的形状判它成形，成形了才交回去。

    交回去的这一份**已经证明过成形**：此后判据再多读到"少了一行 / 那一行不在"，说的就只可能是
    产品 —— 它不再把"这一次读少了字节"读成"产品没渲染"（短读在这一步就具名抛出，整跑落 no
    verdict）。
    """
    require_well_formed([help_reading(name, proc, declared)])
    return proc.stdout or ""


def operator_listing_text(proc):
    """第一段帮助（`mmdm --help` 的算子清单）的文本：同上（形状见 `listing_reading`）。"""
    require_well_formed([listing_reading(proc)])
    return proc.stdout or ""


def entry_page_text(proc, name, declared=()):
    """一页 `--help <入口>` 的**文本**：先用这一页自己的形状判它成形，成形了才交回去。

    交回去的这一份**已经证明过成形**：此后判据再多读到"少了一行"，说的就只可能是产品 ——
    它不再把"这一次读少了字节"读成"产品没渲染"（短读在这一步就具名抛出，整跑落 no verdict）。
    """
    require_well_formed([entry_reading(name, proc, declared)])
    return proc.stdout or ""


def entry_listing_text(proc):
    """第一段帮助（入口清单）的文本：同上（这一页的形状住在 `listing_reading` 的那几个参数里）。"""
    require_well_formed([listing_reading(proc, ENTRIES_HEADING, "%s --help" % ENTRY_PROGRAM,
                                        ENTRIES_CLOSING_NOTE)])
    return proc.stdout or ""
