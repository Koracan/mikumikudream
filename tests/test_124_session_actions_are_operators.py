#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import copy
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from test_59_window_wiring import gui_environment  # noqa: E402
from test_92_control_port import Port              # noqa: E402
from api_json_support import api_json_payload      # noqa: E402
import tmp_root                                    # noqa: E402

import shutil                                      # noqa: E402

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(BUILD, "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
TMP = tmp_root.tmp_dir("t124-session-actions")
#  这份表格读数（TABLE + parse_rows）本模块自己的判据一条也不调用（它们读的是两个前端与产品自己的
#  机读出口）。它还留在这里是因为别的几族 import 它：test_122 / 125 / 126 / 131 / 135 / 141 / 146 /
#  148 / 150。判据不读源码这条口径要落到这里，得先让那几族搬到器械自报（这一票只搬了自己那几族，
#  所以 export 先留着）。
TABLE = os.path.join(ROOT, "src", "session", "session_decls.cpp")
SCRIPT_ENTRY = "python"

BITS_OF_CONTEXT = {"None": ["window"], "Session": ["window", "session"]}
CREATING_NAMES = ("new_project", "open_model", "open_motion", "open_project")
SECOND_LIST_MARK = "makes_the_session"
FACE_KINDS = ("SessionDeclFaceKind::Interactive", "SessionDeclFaceKind::TwoWays")
IMPLEMENTATION_SUFFIX = "Row"
ON_THE_SESSION_WAY = "kWayInvoke"
ON_THE_HEADLESS_WAY = "kWayExecute"
AS_A_PIN_ON_THE_SESSION_WAY = "kAsAPinOnTheSessionWay"
WAY_TOKENS = (ON_THE_SESSION_WAY, ON_THE_HEADLESS_WAY, AS_A_PIN_ON_THE_SESSION_WAY)
SOURCE_SUFFIXES = (".cpp", ".h")
CONST_TEXT = re.compile(r'const char\* const (?P<name>[a-zA-Z0-9_]+) =\s*(?P<body>(?:"(?:[^"\\]|\\.)*"\s*)+);')
WAYS_OF_FACE_KIND = {"SessionDeclFaceKind::Interactive": ["invoke"],
                     "SessionDeclFaceKind::TwoWays": ["execute", "invoke"]}
WAY_OF_PARAM_PATH = {ON_THE_SESSION_WAY: "invoke", ON_THE_HEADLESS_WAY: "execute",
                     AS_A_PIN_ON_THE_SESSION_WAY: "invoke"}
# 那两格路名的定序：出口按它排，execute 在前
WAY_ORDER = ("execute", "invoke")

DRIVE = r'''
import mmdm

answer = mmdm.invoke_operator('set_frame', frame='5')
print('RAN', answer['ok'])
print('DATA_FRAME', answer['data']['frame'])
print('DATA_SURFACE', answer['data']['surface'])
print('TEXT', answer['log'][0][:60])
print('OLD_FACE_FRAME', mmdm.invoke_operator("state")["data"]['frame'])
print('ACCOUNT_BEFORE', mmdm.invoke_operator("state")["data"]['account_lines'])
for name, params in (('window', {}), ('screenshot', {'path': 'only-if-real-window.png'})):
    try:
        mmdm.invoke_operator(name, **params)
        print('NOT_REFUSED', name)
    except mmdm.ContextRefusedError as exc:
        print('REFUSED', name, exc.exit_code)
    except BaseException as exc:
        print('OTHER', name, type(exc).__name__)
print('ACCOUNT_AFTER', mmdm.invoke_operator("state")["data"]['account_lines'])
print('FRAME_AFTER', mmdm.invoke_operator("state")["data"]['frame'])
'''


def read(path):
    with open(path, encoding="utf-8", errors="replace", newline="") as handle:
        return handle.read()


def fold(text, limit=1400):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def fields_of(stdout):
    found = {}
    for line in (stdout or "").splitlines():
        key, sep, value = line.partition(" ")
        if sep and key.isupper():
            found.setdefault(key, []).append(value.strip())
    return found


def source_files(root):
    found = []
    for base, _dirs, names in os.walk(os.path.join(root, "src")):
        for name in names:
            if name.endswith(SOURCE_SUFFIXES):
                found.append(os.path.join(base, name))
    return sorted(found)



ROW_START = re.compile(r'^\s*\{"(?P<name>[a-z][a-z0-9_]*)",\s*\{', re.M)
TABLE_BEGIN = "const std::vector<SessionDecl>& session_decls()"
TABLE_END = "};\n    return table;"


def declaration_text():
    return read(TABLE)


def table_block(text=None, path=TABLE):
    body = read(path) if text is None else text
    if TABLE_BEGIN not in body:
        raise AssertionError("%s no longer holds %s (the declaration table moved again?)"
                             % (path, TABLE_BEGIN))
    return body.split(TABLE_BEGIN, 1)[1].split(TABLE_END, 1)[0]


def scan_row(text):
    tokens = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == '"':
            i += 1
            body = ""
            while i < n and text[i] != '"':
                if text[i] == "\\":
                    i += 1
                    body += text[i] if i < n else ""
                else:
                    body += text[i]
                i += 1
            i += 1
            tokens.append(("string", body))
            continue
        if c == "{":
            depth = 0
            start = i
            while i < n:
                if text[i] == "{":
                    depth += 1
                elif text[i] == "}":
                    depth -= 1
                    if depth == 0:
                        i += 1
                        break
                i += 1
            tokens.append(("group", text[start:i]))
            continue
        match = re.match(r"[A-Za-z_][A-Za-z0-9_]*(?:::[A-Za-z_][A-Za-z0-9_]*)*", text[i:])
        if match:
            tokens.append(("word", match.group(0)))
            i += len(match.group(0))
            continue
        i += 1
    return tokens


def braced_row(raw, name):
    start = raw.index("{")
    depth = 0
    i = start
    while i < len(raw):
        if raw[i] == '"':
            i += 1
            while i < len(raw) and raw[i] != '"':
                i += 2 if raw[i] == "\\" else 1
            i += 1
            continue
        if raw[i] == "{":
            depth += 1
        elif raw[i] == "}":
            depth -= 1
            if depth == 0:
                code = "\n".join(line.split("//", 1)[0] for line in raw[i + 1:].split("\n"))
                for shape in ('{"', "SessionDeclKind::", "SessionDeclContext::",
                              "SessionDeclRequirement::"):
                    if shape in code:
                        raise AssertionError("the row %r swallowed what comes after it (%r is in the rest)"
                                             % (name, shape))
                return raw[start + 1:i]
        i += 1
    raise AssertionError("the row %r has no closing brace (the declaration table is not readable)" % name)

def constant_text(body):
    return "".join(value for kind, value in scan_row(body) if kind == "string")


def constant_notes(body):
    return dict((match.group("name"), constant_text(match.group("body")))
                for match in CONST_TEXT.finditer(body))


def parse_rows(text=None):
    rows = []
    body = read(TABLE) if text is None else text
    block = table_block(body)
    notes = constant_notes(body)
    matches = list(ROW_START.finditer(block))
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(block)
        inside = braced_row(block[match.start():end], match.group("name"))
        tokens = scan_row(inside)
        groups = [(kind, value) for kind, value in tokens if kind == "group"]
        strings = [value for kind, value in tokens if kind == "string"]
        words = [value for kind, value in tokens if kind == "word"]
        if len(groups) != 1 or len(strings) < 2 or len(words) < 3 or len(tokens) < 6:
            raise AssertionError("the row %r is not the declared shape (strings=%r words=%r groups=%d)"
                                 % (match.group("name"), strings, words, len(groups)))
        group_at = [position for position, item in enumerate(tokens) if item[0] == "group"][0]
        tail = tokens[group_at + 1:]
        impl = ""
        cells = list(tail)
        if cells and cells[-1][0] == "word" and cells[-1][1].endswith(IMPLEMENTATION_SUFFIX):
            impl = cells.pop()[1].split("::")[-1]
        if not impl:
            raise AssertionError("the row %r declares no implementation cell as its last cell (%r)"
                                 % (match.group("name"), [item[1] for item in tail]))
        face_kind = FACE_KINDS[0]
        if cells and cells[-1][0] == "word" and cells[-1][1].startswith("SessionDeclFaceKind::"):
            face_kind = cells.pop()[1]
        if len(cells) < 4 or cells[-1][0] not in ("string", "word") \
                or cells[-2][0] != "word" or cells[-3][0] != "word" or cells[-4][0] != "word":
            raise AssertionError("the row %r does not declare the cells in order (%r)"
                                 % (match.group("name"), [item[0] for item in tail]))
        if face_kind not in FACE_KINDS:
            raise AssertionError("the row %r declares the last cell as %r, which is not one of the two "
                                 "shapes a face can have (%r)"
                                 % (match.group("name"), face_kind, sorted(FACE_KINDS)))
        if any(item[0] != "string" for item in cells[:-4]):
            raise AssertionError("the row %r does not start with one sentence (%r)"
                                 % (match.group("name"), [item[0] for item in tail]))
        doc = "".join(item[1] for item in cells[:-4])
        note_cell = cells[-1]
        note = note_cell[1] if note_cell[0] == "string" else notes.get(note_cell[1])
        if note is None:
            raise AssertionError("the row %r says why it has no operator face with the symbol %r, and this"
                                 " table's text declares no such constant (%r)"
                                 % (match.group("name"), note_cell[1], sorted(notes)))
        kinds = [word for word in words if word.startswith("SessionDeclKind::")]
        contexts = [word for word in words if word.startswith("SessionDeclContext::")]
        bools = [word for word in words if word in ("true", "false")]
        if len(kinds) != 1 or len(contexts) != 1 or len(bools) != 1:
            raise AssertionError("the row %r does not declare exactly one kind / context / "
                                 "creates-the-session cell (kinds=%r contexts=%r bools=%r)"
                                 % (match.group("name"), kinds, contexts, bools))
        rows.append({
            "name": strings[0],
            "params": groups[0][1],
            "doc": doc,
            "kind": kinds[0].split("::", 1)[1],
            "context": contexts[0].split("::", 1)[1],
            "creates": bools[0] == "true",
            "face_note": note,
            "face": "" if note.strip() else strings[0],
            "face_kind": face_kind,
            "impl": impl,
            "facets": param_cells(groups[0][1]),
        })
    kinds_in_the_table = block.count("SessionDeclKind::")
    if len(rows) != kinds_in_the_table:
        raise AssertionError("%d row(s) were read out of a table that declares %d kind cell(s): the parser"
                             " is skipping rows (a row whose first cells are not a quoted name followed by a"
                             " brace group is never read as a row)"
                             % (len(rows), kinds_in_the_table))
    return rows


def braced_blocks(group):
    body = group.strip()
    if not (body.startswith("{") and body.endswith("}")):
        raise AssertionError("the parameter group is not a braced list: %r" % group[:60])

    def skip_string(text, i):
        i += 1
        while i < len(text) and text[i] != '"':
            i += 2 if text[i] == "\\" else 1
        return i + 1

    def skip_comment(text, i):
        end = text.find("\n", i)
        return len(text) if end < 0 else end

    inner = body[1:-1]
    blocks = []
    i = 0
    while i < len(inner):
        if inner[i] == '"':
            i = skip_string(inner, i)
            continue
        if inner.startswith("//", i):
            i = skip_comment(inner, i)
            continue
        if inner[i] != "{":
            i += 1
            continue
        depth = 0
        start = i
        while i < len(inner):
            if inner[i] == '"':
                i = skip_string(inner, i)
                continue
            if inner.startswith("//", i):
                i = skip_comment(inner, i)
                continue
            if inner[i] == "{":
                depth += 1
            elif inner[i] == "}":
                depth -= 1
                if depth == 0:
                    i += 1
                    break
            i += 1
        blocks.append(inner[start:i])
    return blocks


def param_cells(group):
    out = []
    for raw in braced_blocks(group):
        tokens = scan_row(raw[1:-1])
        strings = [value for kind, value in tokens if kind == "string"]
        if not strings:
            raise AssertionError("a parameter of that group carries no name: %r" % raw[:90])
        at = len(tokens) - 1
        if at < 0 or tokens[at][0] != "word" or not tokens[at][1].startswith("ParamType::"):
            raise AssertionError("the parameter %r declares no value type as its last cell (got %r)"
                                 % (strings[0], tokens[at][1] if at >= 0 else None))
        type_name = tokens[at][1]
        at -= 1
        paths = []
        while at >= 0 and tokens[at][0] == "word" and tokens[at][1] in WAY_TOKENS:
            paths.append(tokens[at][1])
            at -= 1
        spelled_required = at >= 0 and tokens[at][0] == "word" and tokens[at][1] in ("true", "false")
        required = tokens[at][1] == "true" if spelled_required else True
        if spelled_required:
            at -= 1
        spelled_session_values = at >= 0 and tokens[at][0] == "string"
        session_values = tokens[at][1] if spelled_session_values else ""
        values = ""
        if at - 1 >= 0 and tokens[at - 1][0] in ("string", "word"):
            values = tokens[at - 1][1]
        out.append({"name": strings[0], "values": values,
                    "session_values": session_values,
                    "required": required,
                    "paths": sorted(paths) if paths else [ON_THE_SESSION_WAY],
                    "type": type_name,
                    "spelled": bool(paths),
                    "spelled_required": spelled_required,
                    "spelled_session_values": spelled_session_values})
    return out


def param_names(group):
    return [cell["name"] for cell in param_cells(group)]




def face_problems(rows, payload, operators_seen=None):
    problems = []
    declared = dict((entry["name"], entry) for entry in payload.get("operators") or [])
    for row in rows:
        if not row["face"]:
            if not row["face_note"].strip():
                problems.append("the row %s declares no operator face and does not say why (that silence is"
                                " what turns into a silently dropped registration)" % row["name"])
                continue
            other = declared.get(row["name"])
            if other is not None:
                if bool(other.get("answer_carries_data")) or \
                        [p["name"] for p in other.get("params") or []] == param_names(row["params"]):
                    problems.append("the row %s declares no operator face, yet the registry's operator of"
                                    " that name looks like this row's own face (that is not the sort of"
                                    " clash the table declares)" % row["name"])
            continue
        entry = declared.get(row["face"])
        if entry is None:
            problems.append("the row %s declares the operator face %s and the registry does not have it"
                            % (row["name"], row["face"]))
            continue
        if entry.get("summary") != row["doc"]:
            problems.append("the operator %s does not carry its row's one sentence (%r vs %r)"
                            % (row["face"], entry.get("summary"), row["doc"]))
        if [p["name"] for p in entry.get("params") or []] != param_names(row["params"]):
            problems.append("the operator %s does not carry its row's parameters (%r vs %r)"
                            % (row["face"], [p["name"] for p in entry.get("params") or []],
                               param_names(row["params"])))
        wanted_ways = WAYS_OF_FACE_KIND[row["face_kind"]]
        reported_ways = [str(name) for name in entry.get("ways") or []]
        if reported_ways != wanted_ways:
            problems.append("the operator %s reports the ways %r; its row declares %s, which is %r"
                            % (row["face"], reported_ways, row["face_kind"].split("::", 1)[1],
                               wanted_ways))
        if face_requirements_problems(row, entry):
            problems.append(face_requirements_problems(row, entry))
        if row["face_kind"] == "SessionDeclFaceKind::TwoWays":
            problems.extend(two_path_problems(row, entry))
    if operators_seen is not None:
        wanted = sorted(row["face"] for row in rows if row["face"])
        got = sorted(operators_seen)
        if wanted != got:
            problems.append("the faces this criterion read out of the source are not the ones it counted"
                            " in the registry: source=%r registry=%r" % (wanted, got))
    return problems


def param_ways_problems(rows, payload):
    reported = dict((str(entry.get("name")), entry) for entry in payload.get("operators") or [])
    problems = []
    for row in rows:
        if not row["face"]:
            continue
        entry = reported.get(row["face"])
        if entry is None:
            continue
        names = [str(param.get("name", "")) for param in entry.get("params") or []]
        if names != [cell["name"] for cell in row["facets"]]:
            continue
        for cell, param in zip(row["facets"], entry.get("params") or []):
            wanted = sorted(set(WAY_OF_PARAM_PATH[path] for path in cell["paths"]), key=WAY_ORDER.index)
            got = [str(name) for name in param.get("ways") or []]
            if got != wanted:
                problems.append("the parameter %s of the operator %s reports the ways %r; its row"
                                " declares %r, which is %r"
                                % (cell["name"], row["face"], got, list(cell["paths"]), wanted))
    return problems


def two_path_problems(row, entry):
    problems = []
    facets = row["facets"]
    unspelled = [cell["name"] for cell in facets
                 if not (cell["spelled"] and cell["spelled_required"] and cell["spelled_session_values"])]
    if unspelled:
        problems.append("the row %s declares the operator face %s as one name with two paths and does not"
                        " spell out the per-parameter cells of %r (a row that carries two paths says which"
                        " path honors which parameter, cell by cell)"
                        % (row["name"], row["face"], unspelled))
    here = [cell["name"] for cell in facets
            if ON_THE_SESSION_WAY in cell["paths"] or AS_A_PIN_ON_THE_SESSION_WAY in cell["paths"]]
    headless_only = [cell["name"] for cell in facets
                     if ON_THE_HEADLESS_WAY in cell["paths"]
                     and ON_THE_SESSION_WAY not in cell["paths"]
                     and AS_A_PIN_ON_THE_SESSION_WAY not in cell["paths"]]
    if not here:
        problems.append("the row %s declares the operator face %s and not one parameter this path takes:"
                        " what is left is a name, not the two parameter tables that name promises"
                        % (row["name"], row["face"]))
    if not headless_only:
        problems.append("the row %s declares the operator face %s and not one parameter of the headless"
                        " entry alone: this is not the 'one name, two paths' it declares itself to be"
                        % (row["name"], row["face"]))
    differing = [cell for cell in facets
                 if cell["session_values"] and cell["session_values"] != cell["values"]]
    if not differing:
        problems.append("the row %s declares the operator face %s with two paths and not one parameter"
                        " where the two paths take different values: \"which path takes which value\""
                        " is then not a reading anywhere" % (row["name"], row["face"]))
    reported = [param for param in entry.get("params") or []]
    names_here = [str(param.get("name", "")) for param in reported]
    if names_here != [cell["name"] for cell in facets]:
        problems.append("the row %s carries the parameters %r and the registry reports %r for that name:"
                        " one name carries one table, so the two spellings have to be the same list"
                        % (row["name"], [cell["name"] for cell in facets], names_here))
        return problems
    for cell, param in zip(facets, reported):
        if bool(param.get("required")) != bool(cell["required"]):
            problems.append("the parameter %s of %s is declared required=%r and the registry reports"
                            " required=%r (that cell has one source: the declaration)"
                            % (cell["name"], row["name"], cell["required"], param.get("required")))
        if cell["values"] and [str(value) for value in param.get("values") or []] != \
                [value for value in cell["values"].split(",") if value]:
            problems.append("the parameter %s of %s declares the values %r and the registry reports %r"
                            % (cell["name"], row["name"],
                               [value for value in cell["values"].split(",") if value],
                               param.get("values")))
    return problems


def face_requirements_problems(row, entry):
    want = sorted(BITS_OF_CONTEXT[row["context"]])
    got = sorted(entry.get("context_requirements") or [])
    if want != got:
        return ("the operator %s reports the context requirements %r; its row declares %s (which means %r)"
                % (row["face"], got, row["context"], want))
    if bool(entry.get("requires_context")) != bool(want):
        return "the operator %s reports requires_context=%r and its row declares %s" % (
            row["face"], entry.get("requires_context"), row["context"])
    return ""


def requirement_problems(rows, payload):
    declared = dict((entry["name"], entry) for entry in payload.get("operators") or [])
    problems = []
    for row in rows:
        if not row["face"]:
            continue
        if row["face"] not in declared:
            problems.append("the operator %s is not in the exit at all" % row["face"])
            continue
        problem = face_requirements_problems(row, declared[row["face"]])
        if problem:
            problems.append(problem)
    return problems


def second_list_problems(root):
    problems = []
    for path in source_files(root):
        for number, line in enumerate(read(path).split("\n"), 1):
            rel = os.path.relpath(path, root).replace(os.sep, "/")
            if SECOND_LIST_MARK in line:
                problems.append((rel, number, line.strip()[:120]))
                continue
            quoted = [name for name in CREATING_NAMES if '"%s"' % name in line]
            if len(quoted) > 1:
                problems.append((rel, number, line.strip()[:120]))
    return problems


class TheScriptDrivesTheSessionThroughTheOperatorTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        environment = gui_environment()
        os.makedirs(TMP, exist_ok=True)
        cls.script = os.path.join(TMP, "drive.py")
        with open(cls.script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(DRIVE)
        env = dict(os.environ)
        env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
        env["QT_QPA_PLATFORM"] = "offscreen"
        env["MMDM_DATA_DIR"] = os.path.join(TMP, "script-entry-data")
        for name in ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_UI_LANG", "MMDM_UI_LANG_CLICKS"):
            env.pop(name, None)
        cls.proc = subprocess.run([environment.exe, SCRIPT_ENTRY, "--script", cls.script,
                                   "--model", MODEL, "--motion", MOTION],
                                  capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT, env=env)
        cls.fields = fields_of(cls.proc.stdout)

    def test_the_run_itself_is_green(self):
        self.assertEqual(self.proc.returncode, 0, fold(self.proc.stdout + self.proc.stderr))
        self.assertIn("RAN", self.fields, "the script printed nothing the criterion can read: %s"
                      % fold(self.proc.stdout + self.proc.stderr))

    def unique(self, key):
        return sorted(set(self.fields.get(key) or []))

    def test_the_answer_carries_the_session_state_and_it_can_be_indexed(self):
        self.assertEqual(self.unique("RAN"), ["True"],
                         "the operator entry did not run in a front end that has a session: %s"
                         % fold(self.proc.stdout + self.proc.stderr))
        self.assertEqual(self.unique("DATA_FRAME"), ["5"],
                         "the data half of the answer does not say which frame it scrubbed to: %s"
                         % fold(self.proc.stdout + self.proc.stderr))
        self.assertEqual(self.unique("DATA_SURFACE"), ["script_entry"],
                         "the data half does not say which front end it came out of: %s"
                         % fold(self.proc.stdout + self.proc.stderr))
        self.assertTrue(self.unique("TEXT"), "the answer carries no text conclusion at all")

    def test_the_old_face_reads_the_same_frame(self):
        self.assertEqual(self.unique("OLD_FACE_FRAME"), ["5"],
                         "the old face and the operator face disagree about the session they just drove: %s"
                         % fold(self.proc.stdout + self.proc.stderr))

    def test_the_actions_that_name_a_window_are_refused_and_do_nothing(self):
        self.assertEqual(self.unique("REFUSED"), ["screenshot 2", "window 2"],
                         "the two window actions were not refused by name (rc=2): %s"
                         % fold(self.proc.stdout + self.proc.stderr))
        self.assertNotIn("NOT_REFUSED", self.fields)
        self.assertNotIn("OTHER", self.fields)
        self.assertEqual(self.unique("ACCOUNT_BEFORE"), self.unique("ACCOUNT_AFTER"),
                         "a refused action touched the session account: %s"
                         % fold(self.proc.stdout + self.proc.stderr))
        self.assertEqual(self.unique("FRAME_AFTER"), ["5"],
                         "a refused action moved the session: %s"
                         % fold(self.proc.stdout + self.proc.stderr))


class TheControlPortAnswersWithBothHalvesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="t124-port")
        cls.script_report = cls.ask({"op": "run_script", "script": "import mmdm\nmmdm.invoke_operator('open_model', path=%r)['data']\n"
                                                             "mmdm.invoke_operator('open_motion', path=%r)['data']\n"
                                                             % (MODEL, MOTION)})
        cls.answer = cls.ask({"op": "run_operator", "operator": "set_frame",
                              "params": {"frame": "7"}, "context": "invoke"})
        cls.refusals = dict((name, cls.ask({"op": "run_operator", "operator": name, "params": params,
                                            "context": "invoke"}))
                            for name, params in (("window", {}),
                                                 ("screenshot", {"path": "only-if-real-window.png"})))
        cls.execute_path = cls.ask({"op": "run_operator", "operator": "set_frame",
                                    "params": {"frame": "7"}, "context": "execute"})

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    @classmethod
    def ask(cls, request):
        return cls.port.ask_json(request)

    def test_the_session_was_open_for_this_request(self):
        self.assertEqual(self.script_report.get("exit_code"), 0, fold(json.dumps(self.script_report))[:600])

    def test_the_answer_carries_the_conclusion_and_the_data(self):
        answer = self.answer
        self.assertEqual(answer.get("exit_code"), 0, fold(json.dumps(answer))[:900])
        self.assertTrue(answer.get("text", "").strip(), "the answer carries no text conclusion")
        self.assertIn("set_frame", answer.get("text", ""),
                      "the text conclusion does not name the action that ran: %r" % answer.get("text"))
        data = answer.get("data")
        self.assertIsInstance(data, dict,
                              "the answer carries no data cell (it has to be one JSON object): %r"
                              % (data,))
        self.assertEqual(data.get("frame"), 7, "the data cell does not report the frame just scrubbed to")
        self.assertEqual(data.get("surface"), "control_port",
                         "the data cell does not say which front end it came out of")
        self.assertEqual(answer.get("state"), data,
                         "the envelope's own state readings and the data cell disagree about the session")

    def test_the_two_window_actions_are_refused_by_name_and_do_nothing(self):
        before = self.answer.get("state") or {}
        self.assertTrue(before, "the control group has no state readings => this criterion spins on nothing")
        for name, answer in sorted(self.refusals.items()):
            with self.subTest(operator=name):
                self.assertEqual(answer.get("exit_code"), 2,
                                 "a refusal has to be exit code 2 (nothing was done): %s"
                                 % fold(json.dumps(answer))[:900])
                self.assertIs(answer.get("refused"), True, fold(json.dumps(answer))[:900])
                self.assertTrue(answer.get("refusal", "").startswith(name + ":"),
                                "the refusal has to name the action it refused: %r" % answer.get("refusal"))
                self.assertIn("window", answer.get("refusal", ""),
                              "the refusal has to name what is missing: %r" % answer.get("refusal"))
                self.assertNotIn("data", answer,
                                 "a refused answer carries the data half: %r" % sorted(answer))
                state = answer.get("state") or {}
                self.assertEqual(state.get("account_lines"), before.get("account_lines"),
                                 "the refusal touched the session account: %s"
                                 % fold(json.dumps(answer))[:600])
                self.assertEqual(state.get("frame"), 7, "the refusal moved the session")

    def test_the_execute_path_is_no_such_entry_not_a_judgement(self):
        answer = self.execute_path
        self.assertEqual(answer.get("exit_code"), 3,
                         "the execute path has to be 'this front end has no such entry' (3), not a"
                         " judgement: %s" % fold(json.dumps(answer))[:900])




def gui_operators():
    environment = gui_environment()
    variables = dict(os.environ)
    variables["PATH"] = environment.qt_bin + os.pathsep + variables.get("PATH", "")
    variables["QT_QPA_PLATFORM"] = "offscreen"
    variables["MMDM_DATA_DIR"] = os.path.join(TMP, "api-json-data")
    for name in ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_UI_LANG", "MMDM_UI_LANG_CLICKS"):
        variables.pop(name, None)
    os.makedirs(TMP, exist_ok=True)
    proc = subprocess.run([environment.exe, "--api-json"], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", cwd=ROOT, env=variables)
    if proc.returncode != 0:
        raise AssertionError("mmdm_gui --api-json answered rc=%s: %s"
                             % (proc.returncode, fold(proc.stderr)))
    payload = json.loads(proc.stdout)
    return list(payload.get("operators") or [])


def front_end_difference_problems(headless, windowed):
    problems = []
    if not headless or not windowed:
        problems.append("one of the two exits reported no operator at all (%d / %d): this reading judges"
                        " nothing" % (len(headless), len(windowed)))
        return problems, []
    headless_names = [str(row.get("name")) for row in headless]
    windowed_names = [str(row.get("name")) for row in windowed]
    missing = [name for name in headless_names if name not in windowed_names]
    if missing:
        problems.append("the front end that has the interface layer does not report %r, and the one that"
                        " has not does: that is not a difference that layer can explain" % (missing,))
    extra = [name for name in windowed_names if name not in headless_names]
    if not extra:
        problems.append("the two front ends report the same operator names (%d of them): 'the interface"
                        " layer registers its own operators' is not readable here" % len(headless_names))
    table = dict((str(row.get("name")), row) for row in headless)
    for row in windowed:
        name = str(row.get("name"))
        if name in table and table[name] != row:
            problems.append("the operator %s is reported differently by the two front ends: %r vs %r"
                            % (name, table[name], row))
    return problems, extra


class TheInterfaceLayerRegistersItsOwnOperatorsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.headless = list(api_json_payload().get("operators") or [])
        cls.windowed = gui_operators()
        cls.problems, cls.extra = front_end_difference_problems(cls.headless, cls.windowed)
        print("[T124] %d operator(s) on the front end with no interface layer, %d on the window one,"
              " %r only there" % (len(cls.headless), len(cls.windowed), cls.extra))

    def test_the_two_front_ends_differ_by_exactly_the_interface_layers_own_operators(self):
        self.assertEqual(self.problems, [], "\n".join(self.problems))
        self.assertGreaterEqual(len(self.headless), 20,
                                "only %d operator(s) on the front end with no interface layer"
                                % len(self.headless))

    def test_the_names_that_layer_adds_are_not_on_the_front_end_that_has_no_layer(self):
        headless_names = [str(row.get("name")) for row in self.headless]
        for name in self.extra:
            with self.subTest(operator=name):
                self.assertNotIn(name, headless_names,
                                 "%s is on the front end that has no interface layer" % name)

    def test_a_name_the_other_front_end_dropped_turns_it_red_and_names_it(self):
        self.assertEqual(self.problems, [], "the control group is red to begin with")
        victim = str(self.headless[-1].get("name"))
        dropped = [row for row in self.windowed if str(row.get("name")) != victim]
        problems, _extra = front_end_difference_problems(self.headless, dropped)
        self.assertTrue(problems, "an operator the window front end quietly dropped stayed green")
        self.assertIn(victim, "\n".join(problems))

    def test_another_cell_on_a_shared_row_turns_it_red_and_names_it(self):
        victim = str(self.headless[0].get("name"))
        doctored = [dict(row, summary=str(row.get("summary")) + " (and another word)")
                    if str(row.get("name")) == victim else row for row in self.windowed]
        problems, _extra = front_end_difference_problems(self.headless, doctored)
        self.assertTrue(problems, "a shared operator reported differently by the two exits stayed green")
        self.assertIn(victim, "\n".join(problems))

    def test_two_tables_that_are_the_same_turns_it_red(self):
        problems, _extra = front_end_difference_problems(self.headless, self.headless)
        self.assertTrue(problems, "two identical operator tables stayed green: then 'the layer adds its"
                                  " own operators' is not readable")


if __name__ == "__main__":
    unittest.main(verbosity=2)
