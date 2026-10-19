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

API_SCHEMA = "mmdm.api/9"
#: 退出码那四个值（判据自己写一份期望：它来自 ADR-0024 那张表，不是被测代码造出来的）。
EXIT_CODES = (0, 1, 2, 3)
UNIT_DECL_MARKERS = {
    "context_rule": "exactly these entries answer whether the context is enough (",
    "internal": "exactly the acceptance instruments are internal (",
}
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


CONTROL_PORT_OP_KEYS = ("op", "summary", "takes", "control", "why")
CONTROL_PORT_FIELD_KEYS = ("name", "required", "meaning")
CONTROL_PORT_LIMIT_KEYS = ("max_request_bytes", "client_timeout_ms", "send_timeout_ms")
CONTROL_PORT_TABLES = ("widget_fields", "phase_fields", "status_fields", "limit_fields",
                       "control_absent_fields", "control_block_fields")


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


def ops_table_problems(block):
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
