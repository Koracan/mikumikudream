#!/usr/bin/env python3
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import instrument_self_report  # noqa: E402
from test_13_gui_shell import gui_environment  # noqa: E402

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
REPORT_EXE = os.path.join(BUILD, "window_entries_report.exe")
REPORT_HINT = ("build first (or set MMDM_BUILD): the target is window_entries_report, the instrument that"
               " prints the entry table of that front end as machine-readable lines")

#  参数组那几行（read_group / read_group_rows / GROUP_DECLARATION / PARAM_DECL_ROW / GROUP_CALL）随票 12
#  删掉：它们打开 src/gui/param_groups.cpp 读文本，而唯一的读者是 test_141 那条「每个声明过的参数要么来自
#  一个组、要么是入口自己写的那一行」。判据不读源码之后，入口表由下面这份器械自报的 ENTRY / ENTRY_PARAM
#  行说，参数来自哪一组不是任何读数里的一格。
LIST_HEADING = "entries:"
PARAMS_HEADING = "params:"
LIST_NAME_ROW = re.compile(r"^ {2}(?P<name>[a-z][a-z0-9_]*)$")
LIST_SUMMARY_ROW = re.compile(r"^ {8}(?P<summary>\S.*)$")
PARAM_ROW = re.compile(r"^ {2}(?P<name>--[a-z][a-z0-9-]*) ")

_DECLARED = {}


def fold(text):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:600]


def report_reading():
    """器械自报的入口表：ENTRY / ENTRY_PARAM 那些行，读者是 instrument_self_report（唯一解析器）。"""
    if "reading" not in _DECLARED:
        environment = gui_environment()
        env = dict(os.environ)
        env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
        _DECLARED["reading"] = instrument_self_report.read(REPORT_EXE, cwd=ROOT, env=env, hint=REPORT_HINT)
    return _DECLARED["reading"]


def declared_entries():
    """产品声明的那张入口表：[(入口, Visible|Internal, [参数])]，参数按声明顺序。"""
    if "entries" not in _DECLARED:
        reading = report_reading()
        rows = []
        for entry in reading.entries():
            params = [row["name"] for row in reading.entry_params(entry["name"])]
            if len(params) != entry["params"]:
                raise AssertionError("the instrument reports %d parameter(s) for the entry %r and prints %d"
                                     " ENTRY_PARAM row(s) for it: this reading came up short"
                                     % (entry["params"], entry["name"], len(params)))
            rows.append((entry["name"], entry["visibility"].title(), params))
        _DECLARED["entries"] = rows
    return _DECLARED["entries"]


def read_declaration():
    return declared_entries()


def declared_flags(reading=None):
    """声明里不吃值的那些名字：器械自报的 takes_value 那一格（reading 给反证换一份读数用）。"""
    reading = report_reading() if reading is None else reading
    return {row["name"] for row in reading.entry_params() if row["takes_value"] == 0}


def declared_params_of(entry):
    for name, _visibility, params in declared_entries():
        if name == entry:
            return params
    return []


def block_after(text, heading):
    lines = text.split("\n")
    if heading not in lines:
        raise AssertionError("stdout has no %r section: %s" % (heading, text[:2000]))
    at = lines.index(heading)
    out = []
    for line in lines[at + 1:]:
        if not line.strip():
            break
        out.append(line)
    return out


def listed_entries(help_stdout):
    rows = block_after(help_stdout, LIST_HEADING)
    out = {}
    current = None
    for line in rows:
        name_match = LIST_NAME_ROW.match(line)
        if name_match is not None:
            name = name_match.group("name")
            if name in out:
                raise AssertionError("the entry %r appears twice in the list" % name)
            out[name] = ""
            current = name
            continue
        summary_match = LIST_SUMMARY_ROW.match(line)
        if summary_match is not None and current is not None and not out[current]:
            out[current] = summary_match.group("summary")
            continue
        raise AssertionError("a line of the list is neither an entry name nor the sentence under it: %r (list: %s"
                             % (line, "\n".join(rows)))
    return out


def rendered_params(entry_help):
    out = []
    for line in block_after(entry_help, PARAMS_HEADING):
        match = PARAM_ROW.match(line)
        if match is None:
            if line.strip() == "(none)" and not out:
                return []
            raise AssertionError("a line of the parameter table is not 'parameter name ...': %r" % line)
        out.append(match.group("name")[2:])
    return out
