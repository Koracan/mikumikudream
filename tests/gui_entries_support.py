#!/usr/bin/env python3
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

DECLARATION = os.path.join(ROOT, "src", "gui", "entries.cpp")
GROUP_DECLARATION = os.path.join(ROOT, "src", "gui", "param_groups.cpp")

LIST_HEADING = "entries:"
PARAMS_HEADING = "params:"
LIST_NAME_ROW = re.compile(r"^ {2}(?P<name>[a-z][a-z0-9_]*)$")
LIST_SUMMARY_ROW = re.compile(r"^ {8}(?P<summary>\S.*)$")
PARAM_ROW = re.compile(r"^ {2}(?P<name>--[a-z][a-z0-9-]*) ")
ENTRY_LINE = re.compile(r"^[ \t]+(?P<name>--[a-z][a-z0-9-]*)\b")

ENTRY_ROW = re.compile(
    r'^\s*\{"(?P<name>[a-z][a-z0-9_]*)",\s*EntryVisibility::(?P<visibility>Visible|Internal),')
PARAM_DECL_ROW = re.compile(
    r'^\s*\{"(?P<name>[a-z][a-z0-9_-]*)",\s*(?P<required>true|false),\s*(?P<takes_value>true|false),')
MEMBER_CALL = re.compile(r'member_param\("(?P<tier>[a-z_]+)",\s*"(?P<member>[a-z0-9-]+)"\)')
# 组名词表要与 src/gui/param_groups.cpp 的声明一一对上：漏一个组，那份声明读数就少掉拼进来的参数
GROUP_CALL = re.compile(
    r"\b(?P<group>session_source_params|session_range_params|session_load_params|scrub_params|viewport_params)\(")
LEGACY_ROW = re.compile(r'\{"(?P<flag>--[a-z][a-z0-9-]*)",\s*"(?P<parameter>[a-z0-9-]*)",')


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


def declaration_rows(path=DECLARATION, groups=GROUP_DECLARATION):
    with open(path, encoding="utf-8") as handle:
        body = handle.read()
    rows = []
    tiers = {}
    for line in body.split("\n"):
        entry = ENTRY_ROW.match(line)
        if entry is not None:
            rows.append([entry.group("name"), entry.group("visibility"), []])
            continue
        if not rows:
            continue
        for group in GROUP_CALL.finditer(line):
            rows[-1][2].extend(read_group_rows(group.group("group"), groups))
        for one in MEMBER_CALL.finditer(line):
            tier, member = one.group("tier"), one.group("member")
            if tier not in tiers:
                tiers[tier] = dict(read_group_rows(tier, groups))
            if member not in tiers[tier]:
                raise AssertionError("the parameter %r is not declared in the group %r of %s"
                                     % (member, tier, groups))
            rows[-1][2].append((member, tiers[tier][member]))
        param = PARAM_DECL_ROW.match(line)
        if param is not None:
            rows[-1][2].append((param.group("name"), param.group("takes_value") == "true"))
    return [(name, visibility, params) for name, visibility, params in rows]


def read_declaration(path=DECLARATION, groups=GROUP_DECLARATION):
    return [(name, visibility, [param for param, _takes_value in params])
            for name, visibility, params in declaration_rows(path, groups)]


def declared_flags(path=DECLARATION, groups=GROUP_DECLARATION):
    return {param for _name, _visibility, params in declaration_rows(path, groups)
            for param, takes_value in params if not takes_value}


def declared_legacy_flags(path=DECLARATION):
    with open(path, encoding="utf-8") as handle:
        return [match.group("flag") for match in LEGACY_ROW.finditer(handle.read())]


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
