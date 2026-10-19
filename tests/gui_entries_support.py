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

#   这一份仍然读源码文本：它只剩一个读者 —— test_89 那一族（参数组的声明文本），它的退役坐在票 07 把
#   test_89 迁走这件事上。本项目其余模块读的是器械自报的入口表（declared_entries）或产品自己的 --help。
GROUP_DECLARATION = os.path.join(ROOT, "src", "gui", "param_groups.cpp")
PARAM_DECL_ROW = re.compile(
    r'^\s*\{"(?P<name>[a-z][a-z0-9_-]*)",\s*(?P<required>true|false),\s*(?P<takes_value>true|false),')
GROUP_CALL = re.compile(
    r"\b(?P<group>session_source_params|session_range_params|session_load_params|scrub_params|viewport_params)\(")

LIST_HEADING = "entries:"
PARAMS_HEADING = "params:"
LIST_NAME_ROW = re.compile(r"^ {2}(?P<name>[a-z][a-z0-9_]*)$")
LIST_SUMMARY_ROW = re.compile(r"^ {8}(?P<summary>\S.*)$")
PARAM_ROW = re.compile(r"^ {2}(?P<name>--[a-z][a-z0-9-]*) ")

_DECLARED = {}


def fold(text):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:600]


def read_group_rows(name, path=GROUP_DECLARATION):
    with open(path, encoding="utf-8") as handle:
        lines = handle.read().split("\n")
    start = None
    for index, line in enumerate(lines):
        if line.startswith("const std::vector<EntryParam>& %s(" % name):
            start = index
            break
    if start is None:
        raise AssertionError("the parameter group %s is not declared in %s" % (name, path))
    rows = []
    for line in lines[start + 1:]:
        if line.strip() == "};":
            break
        param = PARAM_DECL_ROW.match(line)
        if param is not None:
            rows.append((param.group("name"), param.group("takes_value") == "true"))
    return rows


def read_group(name, path=GROUP_DECLARATION):
    return [param for param, _takes_value in read_group_rows(name, path)]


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
