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
* **那一族（`mmdm.session.*`）在出口与包里那份文档里都不在**（票 08 删掉了那一层）：顶层键集合里
  没有 `session`、整份文本里也没有那一行，那份文档里没有 `## Session commands` 那一组；反证**留着**
  （把那一块塞回出口 / 把那一组塞回文档 ⇒ 必须红并点名它，见
  TheSessionFamilyIsNotExportedTest）。"声明表那一份 == 注册表"这一半住在
  tests/test_124_session_actions_are_operators.py。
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


#: 那一族（`mmdm.session.*`）在出口里那一块与那份文档里那一组**名字**。票 08 把它连同那个 Python
#: 命名空间一起删了，所以这一族今天判的就是"**不在**"：顶层键里没有那把键、那份文档里没有那一组。
#: 判据按这两个名字判缺席（那是那一族自己的名字，不是一份名录）。
DELETED_EXIT_KEY = "session"
DELETED_DOC_GROUP = "## Session commands"
#: 那一族里读数那一条的名字：反证把它塞回那份文档时用的就是它（它在出口里**没有**算子面，
#: 所以"出口没有的那一节"这句话在那份反证里读得出来）。
DELETED_DOC_ROW = "log"
#: 出口顶层那几把键（这一版钉着的那几把）：控制组拿它证明读到的是一份**真的**出口，不是空对象。
EXIT_TOP_LEVEL_KEYS = ("control_port", "exit_codes", "operators", "python_module", "schema", "version")


def session_block_problems(payload, text):
    """出口里那一块不许在：顶层键集合里没有它，整份文本里也没有那一行。空 = 一致。"""
    keys = set(payload) if isinstance(payload, dict) else set()
    problems = []
    missing = [key for key in EXIT_TOP_LEVEL_KEYS if key not in keys]
    if missing:
        problems.append("exit-keys: the export is not the object of keys it is contracted to be (missing %r,"
                        " it has %r): this criterion would spin on nothing" % (missing, sorted(keys)))
        return problems
    if DELETED_EXIT_KEY in keys:
        problems.append("exit-session-block: the machine-readable exit still carries a top-level %r block"
                        " (this version has no such family)" % DELETED_EXIT_KEY)
    marker = '"' + DELETED_EXIT_KEY + '":'
    if marker in text:
        problems.append("exit-session-line: the machine-readable exit still has a %r line" % marker)
    return problems


def session_section_problems(text):
    """那份文档里那一组不许在。空 = 一致。"""
    groups = skill_doc.doc_section_groups(text)
    if not groups:
        return ["doc-groups: the document has no group at all: this criterion would spin on nothing"]
    if DELETED_DOC_GROUP in groups:
        return ["doc-session-section: the document still carries the %r group (this version has no such"
                " family): %r" % (DELETED_DOC_GROUP, groups)]
    return []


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

    def test_the_parameter_table_carries_the_values_column_beside_the_type_one(self):
        """那五栏：取值那一栏紧挨类型那一栏（两栏一起回答"这个参数收什么"）。"""
        lines = self.text.splitlines()
        self.assertIn(api_doc.API_DOC_PARAM_HEADER, lines,
                      "the document holds no parameter table header of the pinned five cells: %r"
                      % api_doc.API_DOC_PARAM_HEADER)
        at = lines.index(api_doc.API_DOC_PARAM_HEADER)
        self.assertEqual(lines[at + 1], api_doc.API_DOC_PARAM_RULE,
                         "the rule under that header is not the five-cell one")
        cells = [cell.strip() for cell in api_doc.API_DOC_PARAM_HEADER.strip().strip("|").split("|")]
        self.assertEqual(cells, ["parameter", "required", "type", "values", "help"],
                         "the parameter table's cells are not those five in that order")

    def test_every_declared_closed_set_is_listed_name_by_name_in_that_order(self):
        """出口声明了闭集的每一个参数：那一栏逐个列出，名字与顺序与出口相同（读的是文档的字节）。"""
        sections = api_doc.api_doc_sections(self.text)
        checked = []
        for entry in api_doc.visible_operators(self.payload):
            for param in entry.get("params") or []:
                declared = api_doc.declared_values(param)
                if not declared:
                    continue
                cell = sections[entry["name"]]["params"][param["name"]][2]
                self.assertEqual(api_doc.values_cell_names(cell), declared,
                                 "%s --%s is documented with the values %r and the exit declares %r"
                                 % (entry["name"], param["name"], cell, declared))
                checked.append("%s --%s = %s" % (entry["name"], param["name"],
                                                 api_doc.API_DOC_VALUES_SEPARATOR.join(declared)))
        self.assertGreaterEqual(len(checked), 5,
                                "only %d parameters with a closed set were read: this criterion would"
                                " leave the column it judges unchecked" % len(checked))
        #   另一个方向：那一栏里**不是**那句"任意值"的每一格，都必须正好是出口声明过的一个闭集
        #   （文档里有出口没报的取值 ⇒ 这里就红）。
        sentence = api_doc.open_values_sentence()
        shown = {section["params"][name][2]
                 for section in sections.values() for name in section["params"]}
        declared_cells = {api_doc.API_DOC_VALUES_SEPARATOR.join(declared) for declared in
                          [api_doc.declared_values(param)
                           for entry in api_doc.visible_operators(self.payload)
                           for param in entry.get("params") or []] if declared}
        self.assertEqual(sorted(shown - {sentence}), sorted(declared_cells),
                         "the values column carries cells that are neither a closed set this exit declares"
                         " nor the sentence the prose source holds (readings: %r)" % checked)

    def test_a_parameter_without_a_closed_set_holds_the_sentence_the_prose_source_holds(self):
        """没声明闭集的那一栏就是散文源里那一句（开关那一类也在里面：渲染器不替类型推断取值）。"""
        sentence = api_doc.open_values_sentence()
        self.assertTrue(sentence.strip(), "the prose source holds no sentence for that cell at all")
        sections = api_doc.api_doc_sections(self.text)
        switches, open_ones = [], []
        for entry in api_doc.visible_operators(self.payload):
            for param in entry.get("params") or []:
                if api_doc.declared_values(param):
                    continue
                open_ones.append("%s --%s" % (entry["name"], param["name"]))
                if str(param.get("type", "")) == "switch":
                    switches.append("%s --%s" % (entry["name"], param["name"]))
                cell = sections[entry["name"]]["params"][param["name"]][2]
                self.assertEqual(cell, sentence,
                                 "%s --%s is documented with the values %r, expected the sentence the prose"
                                 " source holds (%r) -- the renderer infers no values from a type"
                                 % (entry["name"], param["name"], cell, sentence))
        self.assertGreaterEqual(len(open_ones), 20,
                                "only %d parameters without a closed set were read: this criterion is"
                                " scanning almost nothing" % len(open_ones))
        self.assertGreaterEqual(len(switches), 5,
                                "only %d switch parameters were read: the type whose values must not be"
                                " inferred would have gone unchecked" % len(switches))

    def test_the_open_values_sentence_lives_in_exactly_one_place(self):
        """那一句人话只住一处（散文源那一行）：渲染器里没有第二份写着它的字面量。"""
        sentence = api_doc.open_values_sentence()
        held = [line for line in api_doc.prose_lines()
                if api_doc.is_held(line) and api_doc.held_key(line) == api_doc.HELD_OPEN_VALUES_KEY]
        self.assertEqual(len(held), 1,
                         "the prose source holds %d lines under %r: %r"
                         % (len(held), api_doc.HELD_OPEN_VALUES_KEY, held))
        with open(os.path.splitext(api_doc.__file__)[0] + ".py", encoding="utf-8") as handle:
            source = handle.read()
        self.assertNotIn(sentence, source,
                         "the renderer carries a second copy of that sentence (it has to live in the prose"
                         " source, and be read from there)")
        self.assertGreaterEqual(self.text.count(sentence), 5,
                                "that sentence never reached the document: this criterion reads the wrong"
                                " thing")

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


class TheSessionFamilyIsNotExportedTest(unittest.TestCase):
    """那一族在机读出口与包里那份文档里**都不在**了（票 08：`mmdm.session.*` 这一层整个消失）。

    【票 08 重锚】从前这一族判的是"出口里那一块 == 声明表 == 文档那一节（三份，双向，另加一份
    '执行器真的实现过哪几条'的读数）"。那一层删掉之后三份读数里只剩"没有"，所以主张换成**缺席**：
    顶层键里没有那一块、整份文本里没有那一行、那份文档里没有那一组。反证臂**留着**（把那一块塞回
    出口 / 把那一组塞回文档 ⇒ 必须红并点名它）。"声明表那一份 == 注册表"这一半今天住在
    tests/test_124_session_actions_are_operators.py（那一层还在，读的也是同一张表）。
    """

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.payload = api_exit()
        cls.raw = cls.proc.stdout
        cls.text = api_doc.api_doc_text(cls.payload)

    def test_the_export_has_no_session_block(self):
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc))
        problems = session_block_problems(self.payload, self.raw)
        self.assertEqual(problems, [], "\n".join(problems))
        #   控制组：这一份出口真的是那一份（不是一份空对象把上面两条都变成空转）。
        self.assertIn("operators", self.payload)
        self.assertIn("python_module", self.payload)

    def test_the_document_has_no_session_section(self):
        problems = session_section_problems(self.text)
        self.assertEqual(problems, [], "\n".join(problems))
        #   控制组：那份文档真的读得到组（不是"一组的影子都没有"）。
        self.assertGreaterEqual(len(skill_doc.doc_section_groups(self.text)), 2,
                                "the document has fewer than two groups: this criterion scans an empty thing")

    def test_the_document_and_the_export_are_still_reconciled(self):
        #   那一组不在之后，这份出口与那份文档仍然逐条对得上（不是"两边都空"）。
        self.assertEqual(api_doc.api_doc_problems(self.payload, self.text), [])

    # ---- 反证 ----

    def test_a_payload_that_still_carries_the_block_turns_it_red_and_names_it(self):
        payload = copy.deepcopy(self.payload)
        payload[DELETED_EXIT_KEY] = []
        doctored = self.raw + '"' + DELETED_EXIT_KEY + '": [],' + chr(10)
        problems = session_block_problems(payload, doctored)
        self.assertTrue(problems, "a payload that still carries that block is judged as fine => this"
                                  " criterion spins on nothing")
        joined = "\n".join(problems)
        self.assertIn(DELETED_EXIT_KEY, joined)
        self.assertIn("exit-session-line", joined)
        #   同一把键塞回出口、而那份文档一字节都没动：渲染不读那把键，于是"逐字节相同"看不见它 ——
        #   "文档 == 出口"那条对账自己必须红并点名它（判词在 tools/api_doc.py 的 _deleted_group_problems）。
        reconciled = api_doc.api_doc_problems(payload, self.text)
        self.assertIn("session-block", "\n".join(reconciled))

    def test_a_document_that_still_carries_that_section_turns_it_red_and_names_it(self):
        doctored = (self.text.rstrip(chr(10)) + chr(10) + chr(10) + DELETED_DOC_GROUP + chr(10) + chr(10)
                    + api_doc.API_DOC_SECTION_PREFIX + DELETED_DOC_ROW + chr(10) + chr(10)
                    + "a line that section carried when it was rendered" + chr(10))
        problems = session_section_problems(doctored)
        self.assertTrue(problems, "a document that still carries that group is judged as fine => this"
                                  " criterion spins on nothing")
        self.assertIn(DELETED_DOC_GROUP, "\n".join(problems))
        #   同一份文档喂给"文档 == 出口"那条对账：那一族**逐条小节**会被当成"出口没有的那一节"。
        reconciled = api_doc.api_doc_problems(self.payload, doctored)
        self.assertTrue(reconciled, "a document that grew sections the export does not report is still"
                                    " reconciled")
        self.assertIn(DELETED_DOC_ROW, "\n".join(reconciled))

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

    def test_a_document_that_loses_an_entry_introduction_turns_it_red(self):
        """文档少一条 entry 的用法介绍 / 多一条出口没报的 entry 的介绍 ⇒ 红并点名那两个名字。"""
        text = self.text.replace("### execute_operator", "### execute_operator_renamed", 1)
        self.assertNotEqual(text, self.text,
                            "this injection did not change a single byte => it judges nothing")
        problems = api_doc.api_doc_problems(self.payload, text)
        joined = "\n".join(problems)
        self.assertIn("entry-note-missing", joined, joined)
        self.assertIn("execute_operator", joined, joined)
        self.assertIn("entry-note-extra", joined, joined)
        self.assertIn("execute_operator_renamed", joined, joined)

    def test_an_introduction_for_an_entry_the_exit_does_not_report_turns_it_red(self):
        """那张表里多留一行（出口没报那个 entry）⇒ 红并点名它：那张表不许留旧行。

        【票 07 重锚】那一条"哪条 entry 有介绍"的表从渲染器搬进了散文源，所以注入点从模块常量改成
        **给定散文**（api_doc_problems 的 prose 口子）—— 判的还是同一件事：那一行出口没报过。注入
        落在散文源的一行上，所以它**不改那份文档的字节**（下面那一条对照就是这件事），于是"逐字节
        相同"看不见它，只有这条对账看得见。
        """
        prose = list(api_doc.prose_lines())
        where = prose.index(api_doc.API_DOC_SECTION_PREFIX + "execute_operator")
        prose.insert(where + 1, "<!-- skill/fake_entry: one sentence for an entry this exit does not"
                                " report -->")
        self.assertEqual(api_doc.api_doc_text(self.payload, prose),
                         api_doc.api_doc_text(self.payload),
                         "that stale row changed the document's bytes => this arm is not about"
                         " the table the criterion reads")
        problems = api_doc.api_doc_problems(self.payload, api_doc.api_doc_text(self.payload), prose)
        self.assertTrue(problems, "a stale row in the table is still green => that criterion spins on"
                                  " nothing")
        self.assertIn("fake_entry", "\n".join(problems))
        self.assertIn("entry-note-stale", "\n".join(problems))

    def test_one_parameter_flag_drifting_turns_it_red(self):
        text = self.text.replace("| --model | yes | text |", "| --model | no | text |", 1)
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

    # ---- 取值那一栏（票 08）：四个方向都要红，而且都点名是哪个算子哪个参数 ----

    def one_closed_set_parameter(self):
        """出口第一个声明了闭集的参数 -> (算子, 参数, 那一串名字)。读不到就 fail（不能空转）。"""
        for entry in api_doc.visible_operators(self.payload):
            for param in entry.get("params") or []:
                declared = api_doc.declared_values(param)
                if declared:
                    return entry["name"], param["name"], declared
        self.fail("this exit declares no closed set at all: the counter-evidence would spin on nothing")

    def test_the_control_arm_of_the_values_criterion_is_silent(self):
        self.assertEqual(api_doc.api_doc_problems(self.payload, self.text), [])

    def test_a_values_cell_that_lost_a_name_turns_it_red_and_names_it(self):
        """反证②③：把某个参数那一栏里一个名字删掉 ⇒ 红并点名哪个算子哪个参数（期望与实际都打出来）。"""
        name, param, declared = self.one_closed_set_parameter()
        expected = api_doc.API_DOC_VALUES_SEPARATOR.join(declared)
        self.assertIn(expected, self.text,
                      "the document does not show %s --%s as %r at all: this arm judges nothing"
                      % (name, param, expected))
        text = self.text.replace(expected, api_doc.API_DOC_VALUES_SEPARATOR.join(declared[:-1]), 1)
        self.assertNotEqual(text, self.text, "this injection changed no byte => it judges nothing")
        problems = api_doc.api_doc_problems(self.payload, text)
        joined = "\n".join(problems)
        self.assertTrue(problems, "a name of that closed set was dropped from the document and the"
                                  " criterion is still green => it spins on nothing")
        self.assertIn("param-values-drift", joined, joined)
        self.assertIn(name, joined, "when it goes red it has to name that operator: %s" % joined)
        self.assertIn("--" + param, joined, "when it goes red it has to name that parameter: %s" % joined)
        self.assertIn(expected, joined, "the red line has to carry what it expected: %s" % joined)

    def test_a_values_cell_that_grew_a_name_turns_it_red_and_names_it(self):
        """另一个方向：那一栏列了出口没报的名字 ⇒ 也红并点名那个名字。"""
        name, param, declared = self.one_closed_set_parameter()
        expected = api_doc.API_DOC_VALUES_SEPARATOR.join(declared)
        text = self.text.replace(expected,
                                 expected + api_doc.API_DOC_VALUES_SEPARATOR + "no_such_value", 1)
        self.assertNotEqual(text, self.text, "this injection changed no byte => it judges nothing")
        problems = api_doc.api_doc_problems(self.payload, text)
        joined = "\n".join(problems)
        self.assertTrue(problems, "the document lists a value this exit does not declare and the"
                                  " criterion is still green")
        self.assertIn("no_such_value", joined, joined)
        self.assertIn("param-values-extra", joined, joined)
        self.assertIn(name, joined, "when it goes red it has to name that operator: %s" % joined)

    def test_a_values_cell_that_went_empty_turns_it_red_and_names_it(self):
        """那一格空了（那一栏还在）⇒ 红并点名：闭集那七个名字一个都不在了。"""
        name, param, declared = self.one_closed_set_parameter()
        expected = api_doc.API_DOC_VALUES_SEPARATOR.join(declared)
        text = self.text.replace("| %s |" % expected, "|  |", 1)
        self.assertNotEqual(text, self.text, "this injection changed no byte => it judges nothing")
        problems = api_doc.api_doc_problems(self.payload, text)
        joined = "\n".join(problems)
        self.assertTrue(problems, "the values cell of a closed set went empty and the criterion is still"
                                  " green")
        self.assertIn("param-values-drift", joined, joined)
        self.assertIn("--" + param, joined, joined)
        self.assertIn(expected, joined, joined)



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

    def test_the_skill_points_at_no_deleted_session_section(self):
        """那一族那一组今天在那份文档里不存在 ⇒ 那份 SKILL 里也不许有一条指着它的指针。

        【票 08 重锚】从前这一条判的是"那一族的每一条指针都带文档那一节**自己**显示的那一句"
        （`dump_bones` 曾两处同名，命令那一节与算子那一节各有一句）。那一组的主体没了
        （`## Session commands` 那一节不再渲染）⇒ 主张换成**没有那一组**：文档里没有它，那份 SKILL
        里也没有它。而"每一条指针带的是**它自己那一组**的那一句"仍由上面那条算子判据与
        pointers_with_their_groups 的逐项对齐钉着。
        """
        groups = skill_doc.doc_section_groups(self.doc)
        self.assertTrue(groups, "the document has no group at all => this criterion would spin on nothing")
        self.assertNotIn(DELETED_DOC_GROUP, groups,
                         "the document still carries the %r group: %r" % (DELETED_DOC_GROUP, groups))
        self.assertNotIn(DELETED_DOC_GROUP, self.text,
                         "the skill points at the %r group the document does not have" % DELETED_DOC_GROUP)

    def test_it_carries_no_second_table(self):
        """第二份算子表不许在这里长出来：表只住在那份文档里。"""
        for number, line in enumerate(self.text.splitlines(), 1):
            self.assertFalse(line.strip().startswith("|"),
                             "line %d of the skill is a table row: the operator table lives in the document"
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
    #:
    #: **票 03 加了一条成员**：run_session_gesture 是 --session 那一条手势的入口，它与 run_batch /
    #: run_data_dir_command 同族（每一处返回都问 exit_code_judged / exit_code_refused 那一份定义，
    #: 自己在 cli/session_host.cpp 里一个数字都不写）。这不是重锚：名单里的老成员一个字的读法都没变，
    #: 变的只是"同族的入口多了一个"，而这个入口的码由同一条判据（下面那三条 in 判定）看着。
    ALLOWED_RETURNS = ("mmdm::exit_code", "mmdm::print_python_info", "run_operator_command",
                       "run_data_dir_command", "run_batch", "mmdm::run_python_script",
                       "mmdm::run_session_gesture")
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



class TheThreeProseSourcesCarryNoNamesAndNoNumbersTest(unittest.TestCase):
    """三份散文源共用那四条判据与那一处行内注入：**一份实现**，三份一起收严。

    【票 09】那四条（骨架对账 / 不许有数字 / 不许有表格行 / 名字必须来自出口）与那一处行内注入住在
    tools/prose_forms.py，三个渲染器与它们的判据读的都是那一份（这里是它们的**读者**，不是第二份
    实现）。这里判的是三份散文源各自的形态读数：骨架 == 渲染器钉住的那一份节表、一个数字都没有
    （marker 之外、围栏块之外）、一行表格都没有、一个出口声明过的名字都没有写成反引号 token；
    另加行内注入那几条边界（出口不报那个键时：名字那一类渲染回填散文写的那一个、由 inline_problems
    判红并点名那一行与那个键，数那一类抛并点名它；两类形状不许混用；围栏块那条例外的边界），以及
    **散文行**那一侧的反证（手写一个名字 / 一个数字 / 挪走一节 ⇒ 红并点名）。
    """

    @classmethod
    def setUpClass(cls):
        _proc, cls.payload = api_exit()
        #   三份散文源各自那一份：名字 / 行 / 它渲染器钉住的那一份节表 / 它认的那一组表头。
        cls.sources = (
            ("api-doc", api_doc.PROSE_NAME, api_doc.prose_lines(), api_doc.API_DOC_SECTIONS,
             api_doc.TABLE_HEADERS),
            ("skill", skill_doc.PROSE_NAME, skill_doc.prose_lines(), skill_doc.SKILL_SECTIONS,
             api_doc.TABLE_HEADERS),
            ("control-port", control_port_doc.PROSE_NAME, control_port_doc.prose_lines(),
             control_port_doc.DOC_SECTIONS, control_port_doc.TABLE_HEADERS),
        )
        cls.prose = {label: lines for label, _name, lines, _sections, _headers in cls.sources}
        cls.doc = api_doc.api_doc_text(cls.payload)
        cls.rendered = {
            "api-doc": cls.doc,
            "skill": skill_doc.skill_doc_text(cls.payload, cls.doc),
            "control-port": control_port_doc.control_port_doc_text(cls.payload),
        }

    def exit_code_of(self, outcome):
        """出口给那个结果名（outcomes 里那一格）的那个码 —— 判据自己不去猜那个数。"""
        for entry in self.payload["exit_codes"]:
            if outcome in [part.strip() for part in entry["outcomes"].split("|")]:
                return str(entry["code"])
        self.fail("this exit reports no outcome named %r: this arm would spin on nothing" % outcome)

    # ---- 控制组：那四条不许空转 ----

    def test_the_name_set_is_built_out_of_the_export(self):
        """对照集合由出口构造（不是手抄名单）：出口声明的名字在，程序名 / 路径 / 环境变量不在。"""
        names = prose_forms.export_names(self.payload)
        self.assertGreaterEqual(len(names), 100,
                                "this exit declares only %d names: the set is not built from the export"
                                % len(names))
        #   这一份出口（不走窗口的那个程序）报的那些层：模块名与它的两条模块入口、四条异常名、
        #   算子名、参数名（带与不带那两个横线）、闭集取值名、控制端口那几个请求名与那几格名字。
        for wanted in ("state", "set_preview", "reset_physics", "evidence", "appearance", "bake",
                       "mmdm", "execute_operator", "invoke_operator", "ContextRefusedError",
                       "preview", "--preview", "export", "widgets", "phases", "kill", "status",
                       "protocol", "max_clients", "poll_interval_ms"):
            self.assertIn(wanted, names,
                          "%r is a name this exit declares and the set missed it" % wanted)
        for other in ("PATH", "mmdm-mcp", "mmdm.exe", "MikuMikuDream.exe", "--help", "--api-json",
                      "./PYTHON-API.md"):
            self.assertNotIn(other, names,
                             "%r is not a name the exit declares: a program name, a path or an"
                             " environment variable must not be pulled into the set" % other)

    def test_the_three_arms_are_silent_when_nothing_moves(self):
        """正控：三份散文源都不动时，那几条判据与三个公开入口一条都不响。"""
        for label, name, lines, sections, headers in self.sources:
            with self.subTest(source=name):
                self.assertEqual(prose_forms.skeleton_problems(sections, lines, label), [])
                self.assertEqual(prose_forms.prose_fence_problems(lines, label), [])
                self.assertEqual(prose_forms.prose_number_problems(lines, label), [])
                self.assertEqual(prose_forms.prose_table_problems(lines, label, headers), [])
                self.assertEqual(prose_forms.prose_name_problems(lines, self.payload, label), [])
                self.assertEqual(prose_forms.inline_problems(lines, self.payload, label), [])
        #   控制组：这一份散文源真的有行内 marker（不是"没有 marker 所以判据没话说"）。
        markers = sum(1 for line in self.prose["skill"]
                      if prose_forms.MARKER_SPAN.search(line))
        self.assertGreaterEqual(markers, 5, "only %d lines of the skill prose carry a marker" % markers)
        self.assertEqual(api_doc.api_doc_problems(self.payload, self.rendered["api-doc"]), [])
        self.assertEqual(skill_doc.skill_doc_problems(self.payload, self.rendered["api-doc"],
                                                      self.rendered["skill"]), [])
        self.assertEqual(control_port_doc.control_port_doc_problems(self.payload,
                                                                    self.rendered["control-port"]), [])

    # ---- 三份散文源各自的形态读数 ----

    def test_every_prose_source_has_the_skeleton_its_renderer_pins(self):
        for label, name, lines, sections, headers in self.sources:
            with self.subTest(source=name):
                groups = [line for line in lines if line.startswith(prose_forms.GROUP_PREFIX)]
                self.assertEqual(groups, list(sections),
                                 "%s: the prose source's sections are not the ones its renderer pins"
                                 % name)
                self.assertGreaterEqual(len(groups), 2,
                                        "%s has fewer than two sections: this criterion scans almost"
                                        " nothing" % name)

    def test_no_prose_source_carries_a_number_outside_a_marker(self):
        for label, name, lines, sections, headers in self.sources:
            with self.subTest(source=name):
                self.assertEqual(prose_forms.prose_number_problems(lines, label), [],
                                 "%s carries a handwritten number" % name)
                self.assertTrue(prose_forms.DIGITS.search(self.rendered[label]),
                                "%s shows no number at all: this arm would spin on nothing" % label)
        #   围栏块那条例外真的是在干活：那份 API 文档的散文源**有**数字，而每一个都在围栏块里。
        mask = prose_forms.fenced_lines(self.prose["api-doc"])
        digits = [number for number, line in enumerate(self.prose["api-doc"], 1)
                  if prose_forms.DIGITS.search(line)]
        self.assertTrue(digits, "the api-doc prose carries no digit at all, not even in its example")
        self.assertEqual([number for number in digits if not mask[number - 1]], [],
                         "a digit sits outside the fenced block: the exemption has grown past it")

    def test_no_prose_source_carries_a_table_row(self):
        for label, name, lines, sections, headers in self.sources:
            with self.subTest(source=name):
                self.assertEqual(prose_forms.prose_table_problems(lines, label, headers), [],
                                 "%s carries a table row" % name)
        #   控制组：那三份文档自己是有表的（表格只住在那里），否则上一条是空转。
        self.assertIn(api_doc.API_DOC_PARAM_HEADER, self.rendered["api-doc"])
        self.assertTrue(control_port_doc.table_by_header(self.rendered["control-port"],
                                                         control_port_doc.FIELD_TABLE_HEADER),
                        "the control-port document shows no field table at all")

    def test_no_prose_source_names_an_export_name_in_backticks(self):
        for label, name, lines, sections, headers in self.sources:
            with self.subTest(source=name):
                self.assertEqual(prose_forms.prose_name_problems(lines, self.payload, label), [],
                                 "%s names something the exit declares" % name)
        #   控制组：那些名字真的在渲染出来的那一份里（行内注入回填的），所以"散文里没有"不是
        #   "文档里也没有"。
        for shown in ("`--preview`", "`export`", "`set_preview`", "`reset_physics`",
                      "`widgets`", "`phases`", "`mmdm.invoke_operator('evidence')`",
                      "`mmdm.invoke_operator('appearance')`"):
            self.assertIn(shown, self.rendered["skill"],
                          "the rendered skill does not show %s: the inline injection lost it" % shown)

    def test_no_marker_reaches_a_rendered_document(self):
        for label, text in sorted(self.rendered.items()):
            with self.subTest(text=label):
                self.assertIsNone(prose_forms.MARKER_SPAN.search(text),
                                  "a marker reached the rendered %s: it was not expanded" % label)

    # ---- 行内注入那一处：口径、边界、以及那个数真的来自出口 ----

    def test_an_inline_marker_comes_back_as_the_export_s_own_spelling(self):
        expand = lambda text: prose_forms.expand_inline(self.payload, text)   # noqa: E731
        self.assertEqual(expand("the operator `{{operator:set_preview}}` and `{{parameter:preview}}`"),
                         "the operator `set_preview` and `--preview`")
        self.assertEqual(expand("`{{module:mmdm}}.{{module_entry:invoke_operator}}('{{operator:evidence}}')`"),
                         "`mmdm.invoke_operator('evidence')`")
        self.assertEqual(expand("the port's own `{{op:widgets}}` and `{{value:export}}`"),
                         "the port's own `widgets` and `export`")
        self.assertEqual(expand("exit code {{exit_code:NoInvoke}}"),
                         "exit code %s" % self.exit_code_of("NoInvoke"))

    def test_the_exit_code_that_sentence_names_is_rendered_out_of_the_export(self):
        """那句人话里那个码今天是**行内注入**回填的：散文源里一个数字都没有。"""
        line = next((line for line in self.prose["api-doc"] if "exit code" in line), None)
        self.assertIsNotNone(line, "the api-doc prose no longer carries that sentence at all")
        self.assertIn("{{exit_code:", line,
                      "the sentence that names an exit code carries no injection: %r" % line)
        self.assertEqual(prose_forms.DIGITS.findall(line), [],
                         "that line still writes the code as a digit: %r" % line)
        self.assertIn("exit code " + self.exit_code_of("NoInvoke"), self.rendered["api-doc"])

    def test_a_marker_that_renders_a_number_must_be_reported_by_the_export(self):
        """回填一个**数**的那个类：出口不报那个键就抛并点名它 —— 散文里一个数字都不许有，写不出它。"""
        with self.assertRaises(ValueError) as raised:
            prose_forms.expand_inline(self.payload, "exit code {{exit_code:NoSuchOutcome}}")
        self.assertIn("NoSuchOutcome", str(raised.exception))
        self.assertIn("exit_code", str(raised.exception))

    def test_a_marker_whose_key_the_export_does_not_report_is_red_and_names_the_key(self):
        """回填一个**名字**的那个类：出口不报那个键时渲染回填散文写的那一个（那句话照样读得通），

        判据把"这份文本里写着一个这个二进制没有的名字"判红并点名那一行与那个键 —— 渲染那一步不抛，
        因为要判的正是"那份文本里写着什么"（把那一份拿去看的人读到的就是那个名字）。
        """
        for marker, wanted in (("{{operator:no_such_operator}}", "no_such_operator"),
                               ("{{parameter:no_such_parameter}}", "no_such_parameter"),
                               ("{{value:no_such_value}}", "no_such_value"),
                               ("{{module:no_such_module}}", "no_such_module"),
                               ("{{op:no_such_request}}", "no_such_request")):
            with self.subTest(marker=marker):
                self.assertEqual(prose_forms.expand_inline(self.payload, marker), wanted,
                                 "the rendered sentence lost the name the prose wrote")
                prose = ["## A", "a line with " + marker + " in it"]
                problems = prose_forms.inline_problems(prose, self.payload, "x")
                self.assertEqual(len(problems), 1, "%r: %r" % (marker, problems))
                self.assertIn("x-prose-marker", problems[0])
                self.assertIn("line 2 of the prose source", problems[0])
                self.assertIn(wanted, problems[0],
                              "the red has to name the key: %s" % problems[0])
        #   同一件事在真出口上：把出口改名之后，三份文本里仍然写着散文写的那个名字，而这一条点名它。
        renamed = json.loads(json.dumps(self.payload))
        for entry in renamed["operators"]:
            if entry.get("name") == "set_preview":
                entry["name"] = "set_preview_renamed"
        skill = skill_doc.skill_doc_text(renamed, api_doc.api_doc_text(renamed))
        self.assertIn("`set_preview`", skill,
                      "the rendered skill lost the name the prose wrote: this arm judges nothing")
        problems = skill_doc.skill_doc_problems(renamed, api_doc.api_doc_text(renamed), skill)
        joined = chr(10).join(problems)
        self.assertIn("skill-prose-marker", joined, joined)
        self.assertIn("set_preview", joined, joined)

    def test_a_kind_the_renderer_does_not_know_is_named(self):
        with self.assertRaises(ValueError) as raised:
            prose_forms.expand_inline(self.payload, "{{operator_kind:state}}")
        self.assertIn("operator_kind", str(raised.exception),
                      "an unknown kind has to be named: %s" % raised.exception)
        #   判据那一侧读到同一个形状是一条**点名的判词**（不是抛）：谁在散文里写一个渲染器不认识的类，
        #   判词要说清那一行与它认识的类。
        problems = prose_forms.inline_problems(["## A", "a {{operator_kind:state}} marker"],
                                               self.payload, "x")
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("x-prose-marker", problems[0])
        self.assertIn("operator_kind", problems[0])
        self.assertIn("it knows:", problems[0],
                      "the red has to say which kinds it does know: %s" % problems[0])

    def test_the_block_shape_has_to_stand_on_a_line_of_its_own(self):
        with self.assertRaises(ValueError) as raised:
            prose_forms.expand_inline(self.payload, "a line with {{kill}} in the middle")
        self.assertIn("{{kill}}", str(raised.exception))
        self.assertEqual(prose_forms.expand_inline(self.payload, "{{kill}}"), "{{kill}}",
                         "a block marker alone on a line belongs to the renderer's own family")

    def test_the_exemption_covers_the_fenced_block_and_not_the_prose_line(self):
        """围栏块里那段示例真的会被跑（判据把它的每一行原样喂给程序），所以里面的数字与名字不判；
        同一行搬到**散文行**上照样红（那两条反证就在下面几条里）。

        把围栏块关不上的那种写法也判红：不判的话，文件剩下的每一行都会被划进这条例外里。
        """
        prose = list(self.prose["api-doc"])
        inside = prose_forms.fenced_lines(prose).index(True)
        prose.insert(inside, "# a comment inside the example: `state`, 5000")
        self.assertEqual(prose_forms.prose_name_problems(prose, self.payload, "api-doc"), [])
        self.assertEqual(prose_forms.prose_number_problems(prose, "api-doc"), [])
        balanced = ["## A", "a prose line", prose_forms.FENCE, "code 6000", prose_forms.FENCE,
                    "a prose line with 7000"]
        self.assertEqual(prose_forms.prose_fence_problems(balanced, "x"), [])
        numbers = prose_forms.prose_number_problems(balanced, "x")
        self.assertEqual(len(numbers), 1, "only the digit outside the block is a hit: %r" % numbers)
        self.assertIn("7000", numbers[0])
        unclosed = balanced[:2] + [prose_forms.FENCE, "code 6000", "a prose line with 7000"]
        self.assertIn("x-prose-fence", chr(10).join(prose_forms.prose_fence_problems(unclosed, "x")))
        self.assertEqual(prose_forms.prose_number_problems(unclosed, "x"), [],
                         "with the block left open the rest of the file is exempt from that criterion:"
                         " that is exactly what the fence criterion refuses")

    # ---- 反证：往散文行里手写一个名字 / 一个数字、或者把一节挪走 ----

    def test_a_name_written_into_a_prose_line_turns_it_red_and_names_the_line_and_the_name(self):
        prose = list(self.prose["api-doc"])
        prose.insert(1, "The operator `state` answers with the session's state right now.")
        problems = api_doc.api_doc_problems(self.payload, api_doc.api_doc_text(self.payload, prose),
                                            prose)
        joined = chr(10).join(problems)
        self.assertTrue(problems, "a name written into the prose is still green => the exit is not the"
                                  " only source of the names")
        self.assertIn("api-doc-prose-name", joined, joined)
        self.assertIn("state", joined, "when it goes red it has to name that name: %s" % joined)
        self.assertIn("line 2 of the prose source", joined,
                      "when it goes red it has to name that line: %s" % joined)

    def test_a_name_written_into_the_skill_prose_turns_that_arm_red_too(self):
        prose = list(self.prose["skill"])
        prose.insert(1, "The operator `state` answers with the session's state right now.")
        text = skill_doc.skill_doc_text(self.payload, self.doc, prose)
        problems = skill_doc.skill_doc_problems(self.payload, self.doc, text, prose)
        joined = chr(10).join(problems)
        self.assertIn("skill-prose-name", joined, joined)
        self.assertIn("line 2 of the prose source", joined, joined)

    def test_a_number_written_into_a_prose_line_turns_it_red_and_names_it(self):
        prose = list(self.prose["api-doc"])
        prose.insert(1, "This front end gives that answer 5000 milliseconds.")
        problems = api_doc.api_doc_problems(self.payload, api_doc.api_doc_text(self.payload, prose),
                                            prose)
        joined = chr(10).join(problems)
        self.assertTrue(problems, "a number written into the prose is still green => the exit is not"
                                  " the only source of the numbers")
        self.assertIn("api-doc-prose-number", joined, joined)
        self.assertIn("5000", joined, "when it goes red it has to name that number: %s" % joined)
        self.assertIn("line 2 of the prose source", joined, joined)

    def test_moving_a_section_in_a_prose_source_turns_the_skeleton_red(self):
        #   挑那两节挪：它们都在界面层那一对标记行之后，所以这一次注入挪的只是**顺序**
        #   （拿前面那两节来挪会把那一对拆散，渲染那一步先抛 —— 判的就不是骨架那一条了）。
        prose = list(self.prose["api-doc"])
        first = prose.index(api_doc.API_DOC_SECTIONS[2])
        second = prose.index(api_doc.API_DOC_SECTIONS[3])
        moved = prose[:first] + prose[second:] + prose[first:second]
        problems = api_doc.api_doc_problems(self.payload, api_doc.api_doc_text(self.payload, moved),
                                            moved)
        self.assertIn("api-doc-skeleton", chr(10).join(problems),
                      "the skeleton moved and the criterion is still green => that order is judged by"
                      " nothing")
        skill_prose = list(self.prose["skill"])
        start = skill_prose.index(skill_doc.SKILL_SECTIONS[0])
        stop = skill_prose.index(skill_doc.SKILL_SECTIONS[1])
        swapped = skill_prose[:start] + skill_prose[stop:] + skill_prose[start:stop]
        skill_problems = skill_doc.skill_doc_problems(
            self.payload, self.doc,
            skill_doc.skill_doc_text(self.payload, self.doc, swapped), swapped)
        self.assertIn("skill-skeleton", chr(10).join(skill_problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
