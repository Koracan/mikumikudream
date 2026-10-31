#!/usr/bin/env python3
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

from test_27_invalid_params_exit_code import global_help_operators  # noqa: E402
from test_27_invalid_params_exit_code import help_param_rows  # noqa: E402
from test_27_invalid_params_exit_code import help_param_table  # noqa: E402
from test_27_invalid_params_exit_code import usage_flags  # noqa: E402
from test_83_operator_declarations import run_unit  # noqa: E402

# 判据不从机器那半 import：NotJudged 从这里抛，机器那半自己 import 来接
from not_judged import NotJudged  # noqa: E402

import tmp_root

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(BUILD, "mmdm.exe")
TMP = tmp_root.tmp_dir("t84-api-json")

API_SCHEMA = "mmdm.api/20"
#: 退出码那四个名字与四个数。判据自己写这一份期望：数来自那张表，名字来自这一版给它们起
#: 的那一组身份 —— 两样都不是被测代码造出来的。
EXIT_CODE_IDENTITIES = (("judged_yes", 0), ("judged_no", 1), ("refused", 2), ("no_entry", 3))
EXIT_CODES = tuple(code for _name, code in EXIT_CODE_IDENTITIES)
#: `--help` 那一页上退出码那一节的标题（渲染器与读数读的是同一个常量）。
EXIT_CODES_HEADING = "exit codes:"
UNIT_DECL_MARKERS = {
    "context_rule": "exactly these entries answer whether the context is enough (",
    "internal": "exactly the acceptance instruments and the internal session face are internal (",
}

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


OPERATORS_KEY = "operators"


def api_json_payload(*argv):
    proc, payload = api_exit(*argv)
    operators = payload.get(OPERATORS_KEY) if isinstance(payload, dict) else None
    if not isinstance(operators, list) or not operators:
        raise AssertionError("%s --api-json reports %r under %r (rc=%d, %d character(s)): not one operator"
                             " means every reconciliation against the operator face spins on nothing"
                             % (MMDM, type(operators).__name__, OPERATORS_KEY, proc.returncode,
                                len(proc.stdout or "")))
    return payload


def operator_face(*argv):
    return dict((str(entry.get("name")), entry)
                for entry in api_json_payload(*argv)[OPERATORS_KEY])


CONTROL_PORT_KEYS = ("protocol", "ops", "request_fields", "response_fields", "widget_fields",
                     "phase_fields", "status_fields", "limit_fields", "control_absent_fields",
                     "control_block_fields", "limits", "max_clients", "poll_interval_ms")
# 那两格「路」的顺序是定死的（execute 在前、invoke 在后）
WAY_NAMES = ("execute", "invoke")
WAYS_KEY = "ways"


def _one_ways_cell_problems(label, cell, allow_empty=False):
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


def exit_code_identity_problems(rows, label):
    """出口报的那张退出码表 -> [点名的行]（空 = 四行、四个名字、四个数、每一行都带那两句话）。

    它判的是**出口自己报的那张表**：四个身份名各占一行、各带那一个数、每一行都说得出
    哪些状态给它，以及它自己那一句人话。第五个名字或第五个号在这条里就红（多一份表的意思）。
    """
    if not isinstance(rows, list) or not rows:
        return ["%s: the exit reports no exit-code table at all (expected the four rows of %r)"
                % (label, [name for name, _code in EXIT_CODE_IDENTITIES])]
    problems, numbers = [], {}
    for row in rows:
        if not isinstance(row, dict):
            problems.append("%s: a row is not an object: %r" % (label, row))
            continue
        name = row.get("name")
        if not (isinstance(name, str) and name.strip()):
            problems.append("%s: a row carries no identity name (it only says %r): the four codes are"
                            " named, so a row without one cannot say which code it is"
                            % (label, row.get("code")))
            continue
        if name in numbers:
            problems.append("%s: the identity %s shows up twice (codes %r and %r)"
                            % (label, name, numbers[name], row.get("code")))
            continue
        numbers[name] = row.get("code")
        if not (isinstance(row.get("meaning"), str) and row["meaning"].strip()):
            problems.append("%s: the code %s (%s) carries no one-line meaning"
                            % (label, row.get("code"), name))
        if not (isinstance(row.get("outcomes"), str) and row["outcomes"].strip()):
            problems.append("%s: the code %s (%s) does not say which states give it"
                            % (label, row.get("code"), name))
    wanted = dict(EXIT_CODE_IDENTITIES)
    for name, code in EXIT_CODE_IDENTITIES:
        if name not in numbers:
            problems.append("%s: no row carries the identity %s (this exit reports %r; the four are %r)"
                            % (label, name, sorted(numbers), sorted(wanted)))
        elif isinstance(numbers[name], bool) or numbers[name] != code:
            problems.append("%s: the identity %s is numbered %r, the table of  numbers it %d"
                            % (label, name, numbers[name], code))
    for name in sorted(set(numbers) - set(wanted)):
        problems.append("%s: the row %s is not one of the four identities %r (a fifth code is a second"
                        " table)" % (label, name, sorted(wanted)))
    return problems


def exit_code_name_collision_problems(payload):
    """那四个身份名不许已经是出口里某一格读数的名字 -> [点名的行]（空 = 没撞名）。"""
    identities = [str(row.get("name", "")) for row in (payload or {}).get("exit_codes") or []]
    if not identities:
        return ["exit-code-names: the exit reports no identity name at all (this criterion would spin"
                " on nothing)"]
    taken = {}

    def claim(name, what):
        taken.setdefault(str(name), []).append(what)

    for key in (payload or {}):
        claim(key, "a top-level key of the exit")
    for entry in (payload or {}).get("operators") or []:
        claim(entry.get("name", ""), "an operator")
        for param in entry.get("params") or []:
            claim(param.get("name", ""), "a parameter of the operator %s" % entry.get("name"))
            for value in param.get("values") or []:
                claim(value, "a value the parameter %s declares" % param.get("name"))
            for way in param.get("ways") or []:
                claim(way, "a way of the parameter %s" % param.get("name"))
        for way in entry.get("ways") or []:
            claim(way, "a way of the operator %s" % entry.get("name"))
    problems = []
    for name in identities:
        for what in taken.get(name, []):
            problems.append("exit-code-names: the identity %s is already %s (one name, one reading)"
                            % (name, what))
    return problems


def help_exit_code_rows(text):
    """`--help` 那一页上的退出码表 -> (表, 读不成行的那些行)；那一节整个不在 -> (None, [])。

    一行三格：号、名字、那一句（前两格被空白隔开，剩下整段就是那一句）。认不出的一行不许被跳过：
    它进第二个返回值，由判据点名。
    """
    lines = str(text or "").splitlines()
    stripped = [line.strip() for line in lines]
    if EXIT_CODES_HEADING not in stripped:
        return None, []
    rows, unreadable = {}, []
    for line in lines[stripped.index(EXIT_CODES_HEADING) + 1:]:
        if not line.strip():
            break
        parts = line.strip().split(None, 2)
        if len(parts) < 3 or not parts[0].isdigit():
            unreadable.append(line)
            continue
        rows[parts[1]] = (int(parts[0]), parts[2])
    return rows, unreadable


def exit_code_agreement_problems(reported, helped):
    """两向对账：机读出口报的那张表与 --help 渲染的那张表 -> [点名的行]（空 = 一张表两个出口）。

    两向都判：出口报了而那一页没渲染、那一页渲染了而出口没报；同名那几行再比号与那一句。第二张
    手抄的表若与这一张有一处不同，它就在那一处红并点名。
    """
    if not reported:
        return ["exit-codes: the exit reports no identity at all (this criterion would spin on nothing)"]
    if helped is None:
        return ["exit-codes: the help page renders no %r section (the exit reports %r)"
                % (EXIT_CODES_HEADING, sorted(reported))]
    problems = []
    for name in sorted(set(reported) - set(helped)):
        problems.append("exit-codes: the exit reports the identity %s and the help page does not render"
                        " it (that page renders %r)" % (name, sorted(helped)))
    for name in sorted(set(helped) - set(reported)):
        problems.append("exit-codes: the help page renders the identity %s and the exit reports no such"
                        " row (the exit reports %r)" % (name, sorted(reported)))
    for name in sorted(set(helped) & set(reported)):
        wanted_code, wanted_meaning = reported[name]
        got_code, got_meaning = helped[name]
        if got_code != wanted_code:
            problems.append("exit-codes: the help page numbers %s %r and the exit numbers it %r (one table,"
                            " one number)" % (name, got_code, wanted_code))
        if got_meaning != wanted_meaning:
            problems.append("exit-codes: the help page gives %s the sentence %r and the exit gives it %r"
                            % (name, got_meaning, wanted_meaning))
    return problems

CONTROL_PORT_KEYS = ("protocol", "requests", "response_fields", "limits", "max_clients",
                     "poll_interval_ms")
CONTROL_PORT_REQUEST_KEYS = ("type", "summary", "required", "optional", "skips_the_queue", "why")
CONTROL_PORT_FIELD_KEYS = ("name", "required", "meaning")
CONTROL_PORT_LIMIT_KEYS = ("max_request_bytes", "client_timeout_ms", "send_timeout_ms")
#: 那两条请求：一条跑代码，一条杀掉正在跑的那条（后者不进队列）。
CONTROL_PORT_REQUESTS = ("run_script", "kill")
#: 出口里还报得出来的那几张表（今天只有答案的五格）。
CONTROL_PORT_TABLES = ("response_fields",)
#: 旧形状报过、今天一条都不许再出现的那几张表：逐 op 表、六张读数块、控制类缺格表。
CONTROL_PORT_RETIRED = ("ops", "blocks", "request_fields", "widget_fields", "phase_fields",
                        "status_fields", "limit_fields", "control_absent_fields",
                        "control_block_fields")
#: 控制端口那一块的答案格：一条请求一条答案，格子恒定。
CONTROL_PORT_ANSWER_CELLS = ("status", "result", "stdout", "stderr", "message")


def field_table_problems(label, table):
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


def _name_list_problems(label, cell):
    problems = []
    if not isinstance(cell, list):
        return ["%s: it is not a list of field names: %r" % (label, cell)]
    for item in cell:
        if not isinstance(item, str) or not item.strip():
            problems.append("%s: it carries %r, which is not a field name" % (label, item))
    if len(cell) != len(set(cell)):
        problems.append("%s: the same field name shows up twice: %r" % (label, cell))
    return problems


def request_table_problems(block):
    """那两条请求：名字、一句话、必填与可选字段、是不是不进队列的那条。"""
    problems = []
    rows = block.get("requests")
    if not isinstance(rows, list) or not rows:
        return ["control-port-requests: the export declares no request at all: %r" % (rows,)]
    seen = set()
    skips = []
    for row in rows:
        if not isinstance(row, dict):
            problems.append("control-port-requests: a row is not an object: %r" % (row,))
            continue
        if set(row) != set(CONTROL_PORT_REQUEST_KEYS):
            problems.append("control-port-requests: a row carries the keys %r, every request carries %r"
                            % (sorted(row), list(CONTROL_PORT_REQUEST_KEYS)))
        name = row.get("type")
        if not (isinstance(name, str) and name.strip()):
            problems.append("control-port-requests: a row carries no request name: %r" % (row,))
        elif name in seen:
            problems.append("control-port-requests: the request %s shows up twice" % name)
        else:
            seen.add(name)
        summary = row.get("summary")
        if not (isinstance(summary, str) and summary.strip()) or "\n" in str(summary):
            problems.append("control-port-requests: %s carries no one-sentence text: %r" % (name, summary))
        problems += _name_list_problems("control-port-requests: the required fields of %s" % name,
                                        row.get("required"))
        problems += _name_list_problems("control-port-requests: the optional fields of %s" % name,
                                        row.get("optional"))
        skips_the_queue = row.get("skips_the_queue")
        if not isinstance(skips_the_queue, bool):
            problems.append("control-port-requests: the skips_the_queue cell of %s is not a boolean: %r"
                            % (name, skips_the_queue))
        elif skips_the_queue:
            skips.append(name)
        why = row.get("why")
        if not isinstance(why, str):
            problems.append("control-port-requests: the why cell of %s is not a string: %r" % (name, why))
        elif skips_the_queue is True and not why.strip():
            problems.append("control-port-requests: %s is the request that does not queue, and its why is"
                            " empty -- it has to say why it cannot wait for the host's thread" % name)
        elif skips_the_queue is False and why.strip():
            problems.append("control-port-requests: %s queues behind the host's thread and it still carries"
                            " the why %r -- only the one that skips the queue says why" % (name, why))
    if sorted(seen) != sorted(CONTROL_PORT_REQUESTS):
        problems.append("control-port-requests: the export declares %r, and this port serves %r"
                        % (sorted(seen), list(CONTROL_PORT_REQUESTS)))
    if skips != ["kill"]:
        problems.append("control-port-requests: the requests that skip the queue are %r, expected exactly"
                        " ['kill']: it is the one that answers while the host's thread is stuck" % (skips,))
    return problems


def answer_cell_problems(block):
    problems = field_table_problems("control-port-answer-cells", block.get("response_fields"))
    got = [str(row.get("name")) for row in block.get("response_fields") or [] if isinstance(row, dict)]
    if got and got != list(CONTROL_PORT_ANSWER_CELLS):
        problems.append("control-port-answer-cells: the export declares the cells %r, and a real answer"
                        " carries %r in that order" % (got, list(CONTROL_PORT_ANSWER_CELLS)))
    return problems


def control_port_number_problems(block):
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
    problems = []
    block = payload.get("control_port")
    if not isinstance(block, dict):
        return ["control-port-block: the exit reports no control_port block at all (expected one object,"
                " got %r)" % (block,)]
    for key in CONTROL_PORT_KEYS:
        if key not in block:
            problems.append("control-port-block: the block carries no %r (the shape pins these keys: %s)"
                            % (key, ", ".join(CONTROL_PORT_KEYS)))
    for key in sorted(set(block) - set(CONTROL_PORT_KEYS)):
        problems.append("control-port-block: the block carries %r, which is no longer declared: a reader of"
                        " the old shape would take it for a table this port still serves" % (key,))
    for key in CONTROL_PORT_RETIRED:
        if key in block:
            problems.append("control-port-block: %r is one of the tables of the old shape and it is still"
                            " declared" % (key,))
    if "control_port_interface" in payload:
        problems.append("control-port-block: the exit still reports a second half for the hosts that carry"
                        " an interface layer: two requests are served by every host, so there is one"
                        " declaration")
    protocol = block.get("protocol")
    if not (isinstance(protocol, str) and re.fullmatch(r"mmdm\.control/[0-9]+", protocol)):
        problems.append("control-port-block: the protocol it reports is not a name of that shape: %r"
                        % (protocol,))
    problems += request_table_problems(block)
    problems += answer_cell_problems(block)
    problems += control_port_number_problems(block)
    return problems


# 这一族今天判的是「不在」：顶层键与那份文档里都不许有它
DELETED_EXIT_KEY = "session"
DELETED_DOC_GROUP = "## Session commands"
DELETED_DOC_ROW = "log"


# 渲染器把同一个 op.params 走两遍（usage 一行、params: 一段），两处不同只可能是这份读数少了字节

SHORT_READING_MARK = "the help page this run read back came back short"
USAGE_HEADING = "usage:"
PARAMS_HEADING = "params:"
# 没有参数时 params: 段里也会渲染一行 (none)，两者都没有只可能是这一段被截掉了
NO_PARAMS_NOTE = "(none)"
OPERATORS_HEADING = "operators:"
ENTRIES_HEADING = "entries:"
ENTRIES_CLOSING_NOTE = "(--help reads the entry table and runs nothing"
CLI_PROGRAM = "mmdm"
ENTRY_PROGRAM = "mmdm_gui"


class ShortReading(NotJudged):
    """这一趟读回来的 help 页短了一截：这一格没有结论（既不是判定为否也不是通过），整跑落没产出判定"""


class FedReading(object):

    def __init__(self, text, rc=0, stderr=""):
        self.stdout = text
        self.stderr = stderr
        self.returncode = rc


def _preview(text, chars=400):
    return repr(text[:chars]) if text else "(empty)"


def _headline(text):
    for line in text.splitlines():
        if line.strip():
            return line.strip()
    return ""


def _base_reading_problems(label, proc):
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
    shown = list(names)[:cap]
    tail = ", ".join(shown) + (", ... (%d in all)" % len(names) if len(names) > cap else "")
    return tail


def _param_section_lines(text):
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
    return _page_reading(name, proc, declared, CLI_PROGRAM, "--help %s" % name)


def entry_reading(name, proc, declared=()):
    return _page_reading(name, proc, declared, ENTRY_PROGRAM,
                         "%s --help %s" % (ENTRY_PROGRAM, name))


def listing_reading(proc, heading=OPERATORS_HEADING, label="--help", closing_note=None):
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
    # 清单这一段末尾可以有一个空行（页面排版），段里不行：先掐掉尾部空行再逐行判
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
    return [(label, proc, problems) for label, proc, problems in readings if problems]


def short_reading_report(label, proc, problems):
    text = proc.stdout or ""
    return ("%s: %s -> rc=%s, %d character(s) came back over %d line(s) (stderr: %s)\n"
            "  => this run's reading is what came up short; nothing about the product was judged here: %s"
            % (SHORT_READING_MARK, label, proc.returncode, len(text), len(text.splitlines()),
               _preview(proc.stderr), "; ".join(problems)))


def require_well_formed(readings):
    short = short_readings(readings)
    if short:
        raise ShortReading("\n".join(short_reading_report(label, proc, problems)
                                      for label, proc, problems in short))


def operator_page_text(proc, name, declared=()):
    require_well_formed([help_reading(name, proc, declared)])
    return proc.stdout or ""


def operator_listing_text(proc):
    require_well_formed([listing_reading(proc)])
    return proc.stdout or ""


def entry_page_text(proc, name, declared=()):
    require_well_formed([entry_reading(name, proc, declared)])
    return proc.stdout or ""


def entry_listing_text(proc):
    require_well_formed([listing_reading(proc, ENTRIES_HEADING, "%s --help" % ENTRY_PROGRAM,
                                        ENTRIES_CLOSING_NOTE)])
    return proc.stdout or ""
