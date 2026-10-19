#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
# 包内三份文本由打包那趟从窗口那个程序的机读出口渲染：判据读命令行那一份就少几条算子，却照样绿。
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import api_doc            # noqa: E402
import control_port_doc    # noqa: E402
import skill_doc           # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow   # noqa: E402
from test_13_gui_shell import run_gui   # noqa: E402
import tmp_root            # noqa: E402

TMP = tmp_root.tmp_dir("t118-which-copy")
PACKAGE = os.path.join(TMP, "package")
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
MCP_FILES = ("mmdm-mcp", "mmdm-mcp.ps1", "mmdm-mcp.py")
FIXTURE_MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
FIXTURE_MOTION = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.vmd")



LOOK = ("look at", "on screen", "what it shows", "you are looking at", "editing", "the person editing")
DELIVER = ("deliver", "criteria", "criterion", "judge")
REPRODUCIBLE = ("reproducib", "bit for bit", "bit-for-bit", "same reading", "same bytes")
MENU = ("menu",)
SETS = ("set the value", "sets the value", "sets it", "sets that", "set it to", "assign", "sets the mode")
TOGGLES = ("toggle", "invert", "flip", "complement")
REFUSED = ("refused by name", "refused", "rejected", "rejects", "refusal")
UNKNOWN = ("not one of the two", "unknown", "unrecognised", "unrecognized", "a name it does not know",
           "nonsense name")
FALLBACK = ("falling back", "fall back", "fallback", "default")
REAL_WINDOW = ("real window", "real one this platform", "window is a real one", "can actually draw",
               "can draw", "real display", "headless")
DEFAULT = ("opens in", "starts in", "default", "runs unless")
SYNCHRONOUS = ("synchronous", "synchronously", "waits", "wait for", "before the command answers",
               "answers when the work is done", "answers when it is done", "comes back when")
REBUILD = ("rebuild", "replay", "runs it from the start frame", "from the start frame")
PREROLL = ("pre-roll", "preroll", "pre roll")
SAME_BYTES = ("same bytes", "bit for bit", "bit-for-bit", "identical bytes", "the same bytes")
PRODUCT = ("product", "delivery", "bake", "write back")
NEVER_REACHES = ("never reach", "cannot reach", "does not reach", "never pollute", "cannot pollute",
                 "never touches", "cannot touch")
DISCARD = ("discard", "history", "reseed", "reseeded", "seed")
MOTION = ("motion",)
NO_UNDO = ("no undo", "not an edit", "undo entry", "undo stack", "leaves no undo")

CLAIMS = (
    ("which copy you are looking at: the export preview is the reproducible one delivery and criteria"
     " read, the real-time preview is the one you look at and is not reproducible",
     (("all", ("real-time", "export")), ("any", LOOK), ("any", DELIVER), ("any", REPRODUCIBLE))),
    ("the switch is the set_preview operator that sets the value it is given (never a toggle), the window's"
     " menu carries the same operator, and --preview declares the mode when the session is opened",
     (("all", ("set_preview", "--preview")), ("any", MENU), ("any", SETS), ("any", TOGGLES))),
    ("a preview name that is not one of the two is refused by name instead of falling back to the"
     " default",
     (("any", REFUSED), ("any", UNKNOWN), ("any", FALLBACK))),
    ("a session whose window is a real one this platform can draw in opens in the real-time preview,"
     " and every other session opens in the export preview",
     (("all", ("real-time", "export")), ("any", REAL_WINDOW), ("any", DEFAULT))),
    ("switching to the export preview synchronously rebuilds the world and runs it from the start"
     " frame to the frame the session stands on, pre-roll included, before the command answers",
     (("all", ("export",)), ("any", SYNCHRONOUS), ("any", REBUILD), ("any", PREROLL))),
    ("the same edit writes the same bytes in both previews, so the real-time preview never reaches"
     " the product delivery reads",
     (("any", SAME_BYTES), ("any", ("edit",)), ("any", PRODUCT), ("any", NEVER_REACHES))),
    ("reset_physics discards the world's history, reseeds it on the frame the session stands on, and"
     " does not touch the motion, does not move the frame number and leaves no undo entry",
     (("all", ("reset_physics",)), ("any", DISCARD), ("any", MOTION), ("any", NO_UNDO))),
)


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def paragraphs(text):
    out, current = [], []
    for line in str(text).splitlines():
        if line.strip():
            current.append(line)
        elif current:
            out.append("\n".join(current))
            current = []
    if current:
        out.append("\n".join(current))
    return out


def says(paragraph, requirements):
    low = paragraph.lower()
    for kind, items in requirements:
        if kind == "all":
            if not all(str(item).lower() in low for item in items):
                return False
        elif not any(str(item).lower() in low for item in items):
            return False
    return True


def describe(requirements):
    parts = []
    for kind, items in requirements:
        parts.append("%s of %s" % ("all" if kind == "all" else "any",
                                   ", ".join(repr(item) for item in items)))
    return " + ".join(parts)


def claim_hits(text, requirements):
    return [paragraph for paragraph in paragraphs(text) if says(paragraph, requirements)]


def claim_problems(text, label, claims):
    problems = []
    for what, requirements in claims:
        if not claim_hits(text, requirements):
            problems.append("%s: nothing in %s says \"%s\" (no paragraph carries %s) - that sentence has"
                            " to be there" % (label, label, what, describe(requirements)))
    return problems


def without_the_claim(text, requirements):
    kept = [paragraph for paragraph in paragraphs(text) if not says(paragraph, requirements)]
    return "\n\n".join(kept) + "\n"



ORDINARY_BEFORE_PREVIEW = ("a", "an", "the", "this", "that", "which", "one", "any", "each", "every",
                           "another", "other", "no", "both", "same", "first", "second", "next",
                           "previous", "current")
BEFORE_PREVIEW = re.compile(r"(?<![A-Za-z0-9_-])([A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)*) preview\b")


GUI_EXIT = "mmdm_gui --api-json"


def api_exit():
    proc = run_gui("--api-json")
    if proc.returncode != 0:
        raise AssertionError("%s answered rc=%s: %s" % (GUI_EXIT, proc.returncode, fold(proc.stderr)))
    return json.loads(proc.stdout)


def rendered_texts(payload):
    doc = api_doc.api_doc_text(payload)
    return {
        skill_doc.SKILL_DOC_PATH: skill_doc.skill_doc_text(payload, doc),
        api_doc.API_DOC_PATH: doc,
        control_port_doc.CONTROL_PORT_DOC_PATH: control_port_doc.control_port_doc_text(payload),
    }


#: 预览开关在声明里的身份：算子名 + 参数名。认的是这两个名字，不是「恰好一个闭集参数」那个形状
#: （换个参数名就绕过，加个新算子又误认）。
MODE_SWITCH_OPERATOR = "set_preview"
MODE_SWITCH_PARAM = "name"


def switch_candidates(payload):
    """出口里带着一个闭集参数 MODE_SWITCH_PARAM 的那些算子（名字与它的闭集一起报出来）。"""
    found = []
    for entry in payload.get("operators") or []:
        if not isinstance(entry, dict):
            continue
        for param in entry.get("params") or []:
            if not isinstance(param, dict) or str(param.get("name")) != MODE_SWITCH_PARAM:
                continue
            values = [str(value) for value in (param.get("values") or [])]
            if values:
                found.append((str(entry.get("name", "")), values))
    return sorted(found)


def switch_command(payload):
    """那一条开关按身份取；取不到返回 None（由调用点报出它找过的那几个候选）。"""
    for command, values in switch_candidates(payload):
        if command == MODE_SWITCH_OPERATOR:
            return command, values
    return None


def mode_names_in(text):
    return sorted({match.group(1) for match in BEFORE_PREVIEW.finditer(str(text))}
                  - set(ORDINARY_BEFORE_PREVIEW))


def mode_name_problems(payload, texts):
    found = switch_command(payload)
    if found is None:
        return ["the exit declares no operator %r carrying a closed value list under the parameter %r: the"
                " preview switch these texts are reconciled against is gone. What the exit reports with a"
                " closed list under %r is %r"
                % (MODE_SWITCH_OPERATOR, MODE_SWITCH_PARAM, MODE_SWITCH_PARAM,
                   switch_candidates(payload))]
    command, declared = found
    problems = []
    others = [row for row in switch_candidates(payload) if row[0] != command]
    if others:
        problems.append("the exit also declares a closed value list under the parameter %r for %r: two"
                        " switches shaped the same way cannot be told apart by their declaration"
                        % (MODE_SWITCH_PARAM, others))
    for path, text in sorted(texts.items()):
        named = mode_names_in(text)
        for name in sorted(set(named) - set(declared)):
            problems.append("%s names the preview %r, which --api-json does not declare for the operator"
                            " command %r (it declares %r): a name may not be written a second time by"
                            " hand" % (path, name, command, declared))
        for name in sorted(set(declared) - set(named)):
            problems.append("%s never names the preview %r that --api-json declares for %r (that text"
                            " names %r): the text has to name both of the two"
                            % (path, name, command, named))
        if command not in text:
            problems.append("%s never names the operator %r that --api-json declares for the"
                            " switch (a text that only describes a switch names nothing)" % (path, command))
    return problems





def stage_package():
    shutil.rmtree(PACKAGE, ignore_errors=True)
    os.makedirs(os.path.join(PACKAGE, "mcp"))
    shutil.copyfile(CLI, os.path.join(PACKAGE, "mmdm.exe"))
    for name in MCP_FILES:
        shutil.copyfile(os.path.join(ROOT, "mcp", name), os.path.join(PACKAGE, "mcp", name))
    return PACKAGE


def py_run(code, data_dir):
    env = dict(os.environ)
    for name in list(env):
        if name.startswith("MMDM_") and name != "MMDM_DATA_DIR":
            env.pop(name, None)
    env["MMDM_DATA_DIR"] = data_dir
    return subprocess.run([sys.executable, os.path.join(PACKAGE, "mcp", "mmdm-mcp.py"), "py", code],
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=TMP)


def response_of(proc):
    try:
        return json.loads(proc.stdout.rstrip(bytes([0])).decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None




DELETED_DOC_GROUP = "## Session commands"
SET_PREVIEW_CALL = re.compile(r"invoke_operator\(\s*'" + MODE_SWITCH_OPERATOR + r"'\s*,\s*"
                             + MODE_SWITCH_PARAM + r"=\s*(['\"])(?P<name>[^'\"]+)\1\s*\)")
PREVIEW_SCRIPT_LABEL = "the preview script this criterion drives"


def doc_fenced_examples(text):
    blocks, current = [], None
    for line in str(text or "").splitlines():
        stripped = line.strip()
        if current is None:
            if stripped.startswith(api_doc.API_DOC_CODE_FENCE):
                current = []
            continue
        if stripped == api_doc.API_DOC_CODE_FENCE:
            blocks.append(current)
            current = None
            continue
        current.append(line)
    return blocks


def preview_example_from_the_declaration(command, declared):
    lines = ["import mmdm",
             "print(mmdm.invoke_operator('state')['data']['preview'])"]
    for name in declared:
        lines.append("mmdm.invoke_operator('%s', name=%r)['data']" % (command, name))
        lines.append("print(mmdm.invoke_operator('state')['data']['preview'])")
    return lines


def declared_example_problems(text):
    declared = []
    module_example = api_doc.api_doc_module_example(text)
    if module_example is not None:
        declared.append(list(module_example))
    for _name, section in sorted(api_doc.api_doc_entry_sections(text).items()):
        if section.get("example"):
            declared.append(list(section["example"]))
    problems = []
    for block in doc_fenced_examples(text):
        if list(block) not in declared:
            problems.append("the document shows a fenced example no section of it declares: %r"
                            % (block,))
    return problems

def deleted_preview_example_problems(text):
    problems = []
    headings = [line.strip() for line in str(text or "").splitlines()
                if line.strip().startswith(api_doc.API_DOC_GROUP_PREFIX)]
    if DELETED_DOC_GROUP in headings:
        problems.append("the document still renders the deleted group %r" % DELETED_DOC_GROUP)
    problems += declared_example_problems(text)
    for block in doc_fenced_examples(text):
        if SET_PREVIEW_CALL.search(chr(10).join(block)):
            problems.append("a fenced example in the document still switches the preview: %r" % (block,))
    return problems


def example_problems(label, proc):
    blob = fold(proc.stdout.decode("utf-8", "replace") + " / " + proc.stderr.decode("utf-8", "replace"))
    response = response_of(proc)
    problems = []
    if proc.returncode != 0:
        problems.append("%s: the documented example did not run under py (rc=%s): %s"
                        % (label, proc.returncode, blob))
    if response is None:
        problems.append("%s: py answered no JSON object at all: %s" % (label, blob))
        return problems
    if response.get("exit_code") != 0:
        problems.append("%s: the documented example is not a judged-yes run (exit_code=%r): %s"
                        % (label, response.get("exit_code"), blob))
    if response.get("refused"):
        problems.append("%s: the documented example was refused: %s" % (label, blob))
    if str(response.get("traceback") or "").strip():
        problems.append("%s: the documented example came back with a traceback: %s" % (label, blob))
    state = response.get("state") or {}
    if state.get("has_session") is not True:
        problems.append("%s: the documented example did not run in a session (has_session=%r): %s"
                        % (label, state.get("has_session"), blob))
    return problems


def printed_lines(response):
    return [line.strip() for line in str(response.get("text") or "").splitlines() if line.strip()]


def named_switches(example):
    return [match.group("name") for match in SET_PREVIEW_CALL.finditer("\n".join(example or []))]


def example_reading_problems(label, printed, before_cell, switches, after_cell, declared):
    wanted = [before_cell] + list(switches)
    problems = []
    if len(printed) != len(wanted):
        return ["%s: the example printed %d line(s), %r; the cell this session stands in and the %d"
                " switch(es) it makes read %d line(s)" % (label, len(printed), printed, len(switches),
                                                          len(wanted))]
    for index, (got, want) in enumerate(zip(printed, wanted)):
        if got != want:
            problems.append("%s: line %d the example printed is %r, and %s is %r"
                            % (label, index + 1, got,
                               "the port's own reading of the cell this session stands in" if index == 0
                               else "--api-json's declared preview name for a switch the example makes",
                               want))
    for name in switches:
        if name not in declared:
            problems.append("%s: the example switches to the preview %r, which --api-json does not"
                            " declare for that command (it declares %r)" % (label, name, declared))
    if switches and printed and printed[-1] != after_cell:
        problems.append("%s: after the example ran, the port reads the cell %r and the example's last"
                        " line says %r (that is its own switch)" % (label, after_cell, printed[-1]))
    return problems


def another_preview_name(payload):
    declared = set()
    for _command, values in switch_candidates(payload):
        declared |= set(values)
    for candidate in ("live", "realtime", "realtime-preview", "export-preview", "instant", "replay"):
        if candidate not in declared:
            return candidate
    raise AssertionError("every candidate name is declared by that export: %r" % sorted(declared))




class TheThreeTextsSayWhichCopyTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.payload = api_exit()
        cls.texts = rendered_texts(cls.payload)

    def test_the_readings_are_not_empty(self):
        self.assertEqual(len(self.texts), 3,
                         "the three texts of the package did not all render: %r" % sorted(self.texts))
        for path, text in sorted(self.texts.items()):
            with self.subTest(path=path):
                self.assertGreater(len(text.splitlines()), 5, "%s rendered as an empty thing" % path)
        self.assertGreaterEqual(len(CLAIMS), 7, "the claim table lost an entry: %r" % (CLAIMS,))

    def test_every_claim_is_said_in_every_one_of_the_three_texts(self):
        problems = []
        for path, text in sorted(self.texts.items()):
            found = paragraphs(text)
            print("[T118] %s: %d line(s), %d paragraph(s)" % (path, len(text.splitlines()), len(found)))
            for what, requirements in CLAIMS:
                hits = claim_hits(text, requirements)
                print("[T118]   %-4s %s <- %s" % (len(hits) and "ok" or "MISS", what,
                                                 fold(hits[0], 96) if hits else "(no paragraph says it)"))
                if not hits:
                    problems.append("%s: nothing in %s says \"%s\" (no paragraph carries %s) - that"
                                    " sentence has to be there"
                                    % (path, path, what, describe(requirements)))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_taking_the_sentence_out_turns_that_criterion_red_and_names_the_claim(self):
        for path, text in sorted(self.texts.items()):
            self.assertEqual(claim_problems(text, path, CLAIMS), [],
                             "the control arm is red to begin with: %s" % path)
            for what, requirements in CLAIMS:
                with self.subTest(path=path, claim=what):
                    trimmed = without_the_claim(text, requirements)
                    self.assertNotEqual(trimmed, text,
                                        "this injection dropped no paragraph => it judges nothing (%s / %s)"
                                        % (path, what))
                    problems = claim_problems(trimmed, path, CLAIMS)
                    self.assertIn(what, "\n".join(problems),
                                  "after that sentence was taken out the criterion has to name the claim"
                                  " %r: %s" % (what, "\n".join(problems) or "(no problem at all)"))




class TheNamesComeFromTheOneDeclarationTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.payload = api_exit()
        cls.texts = rendered_texts(cls.payload)
        cls.command, cls.declared = cls.one_declaration(cls.payload)
        for path, text in sorted(cls.texts.items()):
            print("[T118] %s names the previews %s" % (path, mode_names_in(text)))
        print("[T118] --api-json declares one switch: %s -> %r" % (cls.command, cls.declared))

    @classmethod
    def one_declaration(cls, payload):
        found = switch_command(payload)
        if found is None:
            raise AssertionError("the exit declares no preview switch: %r" % (switch_candidates(payload),))
        return found

    def test_the_two_names_in_the_three_texts_are_the_declared_closed_set(self):
        self.assertEqual(sorted(self.declared), sorted(set(self.declared)),
                         "the declared closed set carries a duplicate name: %r" % (self.declared,))
        self.assertEqual(len(self.declared), 2,
                         "the declared closed set is not two names: %r" % (self.declared,))
        problems = mode_name_problems(self.payload, self.texts)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_name_the_export_does_not_declare_turns_that_criterion_red(self):
        control = mode_name_problems(self.payload, self.texts)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        bogus = another_preview_name(self.payload)
        broken = dict(self.texts)
        broken[api_doc.API_DOC_PATH] = (broken[api_doc.API_DOC_PATH]
                                        + chr(10) + "The " + bogus + " preview is the one nobody declared." + chr(10))
        problems = mode_name_problems(self.payload, broken)
        self.assertTrue(problems, "a text that names %r (which the export does not declare) is still"
                                  " judged as fine" % bogus)
        joined = "\n".join(problems)
        self.assertIn(bogus, joined, "the red has to name the name the text wrote: %s" % joined)
        self.assertIn(self.command, joined, "the red has to name the declaration it compared with: %s" % joined)

    def test_a_name_the_export_renames_turns_that_criterion_red(self):
        control = mode_name_problems(self.payload, self.texts)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        bogus = another_preview_name(self.payload)
        renamed = json.loads(json.dumps(self.payload))
        for entry in renamed["operators"]:
            for param in entry.get("params") or []:
                if isinstance(param, dict) and isinstance(param.get("values"), list):
                    param["values"] = [bogus if str(value) in self.declared else value
                                       for value in param["values"]]
        problems = mode_name_problems(renamed, rendered_texts(renamed))
        self.assertTrue(problems, "an export that renamed a preview and texts that still write the old"
                                  " name are still judged as fine")
        joined = "\n".join(problems)
        self.assertIn(bogus, joined, "the red has to name the name the export now declares: %s" % joined)
        for old in self.declared:
            self.assertIn(old, joined, "the red has to name the old name %r the text still writes: %s"
                          % (old, joined))

    def test_a_second_switch_of_the_same_shape_turns_that_criterion_red_and_names_it(self):
        control = mode_name_problems(self.payload, self.texts)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        doubled = json.loads(json.dumps(self.payload))
        for entry in doubled["operators"]:
            if entry.get("name") == self.command:
                twin = json.loads(json.dumps(entry))
                twin["name"] = twin["name"] + "-twin"
                doubled["operators"].append(twin)
        problems = mode_name_problems(doubled, rendered_texts(doubled))
        self.assertTrue(problems, "a second operator with the same declared shape stayed green")
        self.assertIn(self.command + "-twin", "\n".join(problems),
                      "the red has to name the twin: %s" % "\n".join(problems))

    def test_a_switch_command_with_another_name_turns_that_criterion_red(self):
        control = mode_name_problems(self.payload, self.texts)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        renamed = json.loads(json.dumps(self.payload))
        for entry in renamed["operators"]:
            if entry.get("name") == self.command:
                entry["name"] = self.command + "-renamed"
        problems = mode_name_problems(renamed, rendered_texts(renamed))
        self.assertTrue(problems, "an export that renamed the switch command and texts that still name"
                                  " the old one are still judged as fine")
        joined = "\n".join(problems)
        self.assertIn(self.command, joined, "the red has to name the command the text still writes: %s" % joined)
        self.assertIn(self.command + "-renamed", joined,
                      "the red has to name the command the export now declares: %s" % joined)




class TheDocumentedPreviewExampleRunsOnTheLiveSessionTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        stage_package()
        cls.payload = api_exit()
        cls.command, cls.declared = TheNamesComeFromTheOneDeclarationTest.one_declaration(cls.payload)
        cls.doc = api_doc.api_doc_text(cls.payload)
        cls.example = preview_example_from_the_declaration(cls.command, cls.declared)
        cls.switches = named_switches(cls.example)
        cls.port = PortOnAHostWithNoWindow(label="t118-docs")
        if cls.port.port is None:
            raise AssertionError("that host opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        for label, code in (("open_model", "mmdm.invoke_operator('open_model', path=%r)['data']" % FIXTURE_MODEL),
                            ("open_motion", "mmdm.invoke_operator('open_motion', path=%r)['data']" % FIXTURE_MOTION)):
            answer = cls.run_script(code)
            if not answer.get("ok"):
                raise AssertionError("%s did not run: %s" % (label, fold(json.dumps(answer))))
        switched = cls.run_script("mmdm.invoke_operator('set_preview', name=%r)['data']" % cls.declared[-1])
        if not switched.get("ok"):
            raise AssertionError("the port could not switch the session: %s" % fold(json.dumps(switched)))
        cls.before = cls.cell_of(cls.run_script("mmdm.invoke_operator('state')['data']"))
        proc = py_run(cls.verbatim(cls.example), cls.port.data)
        cls.example_problems = example_problems(PREVIEW_SCRIPT_LABEL, proc)
        cls.response = response_of(proc)
        cls.printed = printed_lines(cls.response)
        cls.after = cls.cell_of(cls.run_script("mmdm.invoke_operator('state')['data']"))
        print("[T118] --api-json declares one switch: %s -> %r" % (cls.command, cls.declared))
        print("[T118] the example the document shows : %r" % (cls.example,))
        print("[T118] this session answers %r before the example and %r after it"
              % (cls.before, cls.after))
        print("[T118] the example printed: %r" % (cls.printed,))

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    @classmethod
    def run_script(cls, code):
        return cls.port.ask_json({"op": "run_script", "script": "import mmdm\n" + code})

    @classmethod
    def cell_of(cls, answer):
        state = answer.get("state") or {}
        return str(state.get("preview") or "")

    @classmethod
    def verbatim(cls, lines):
        return chr(10).join(list(lines)) + chr(10)

    def test_the_document_shows_the_module_example_and_no_deleted_preview_script(self):
        module = api_doc.api_doc_module_example(self.doc)
        self.assertIsNotNone(module, "the document shows no fenced example under %r"
                             % api_doc.API_DOC_ENTRIES_HEADING)
        self.assertEqual(len(module), 2,
                         "the example under %r is not the two-line script it says it is: %r"
                         % (api_doc.API_DOC_ENTRIES_HEADING, module))
        problems = deleted_preview_example_problems(self.doc)
        self.assertEqual(problems, [], "the deleted section left a trace in the document: %s"
                         % "; ".join(problems))
        self.assertGreaterEqual(len(self.example), 5,
                                "the preview script is not a script: %r" % (self.example,))
        self.assertEqual(self.example[0], "import mmdm",
                         "the preview script does not start the way every script does: %r"
                         % (self.example,))
        self.assertGreaterEqual(len(self.switches), 2,
                                "the preview script does not switch at all: %r" % (self.example,))

    def test_a_document_that_still_shows_the_preview_script_is_red_and_names_it(self):
        tail = chr(10).join([DELETED_DOC_GROUP, "", "### set_preview", "",
                             api_doc.API_DOC_CODE_FENCE_LANG]
                            + list(self.example) + [api_doc.API_DOC_CODE_FENCE, ""])
        problems = deleted_preview_example_problems(self.doc.rstrip() + chr(10) + chr(10) + tail)
        print("[T118] the counter-proof arm (a document that still shows that script): %s"
              % fold("; ".join(problems)))
        self.assertNotEqual(problems, [], "a document that still shows the deleted script passed => this"
                                          " criterion cannot tell the two apart")
        joined = chr(10).join(problems)
        self.assertIn(DELETED_DOC_GROUP, joined, fold(joined))
    def test_the_example_runs_and_prints_the_cells_this_session_really_answers(self):
        self.assertEqual(self.example_problems, [], "\n".join(self.example_problems))
        problems = example_reading_problems(PREVIEW_SCRIPT_LABEL, self.printed, self.before,
                                            self.switches, self.after, self.declared)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_printing_of_another_cell_turns_that_criterion_red(self):
        control = example_reading_problems(PREVIEW_SCRIPT_LABEL, self.printed, self.before,
                                           self.switches, self.after, self.declared)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        wrong = list(self.printed)
        wrong[0] = self.declared[0] if wrong[0] != self.declared[0] else self.declared[-1]
        problems = example_reading_problems(PREVIEW_SCRIPT_LABEL, wrong, self.before,
                                            self.switches, self.after, self.declared)
        self.assertTrue(problems, "an example whose first line is not this session's cell is still judged"
                                  " as fine")
        joined = "\n".join(problems)
        self.assertIn(wrong[0], joined, "the red has to name what it printed: %s" % joined)
        self.assertIn(self.before, joined, "the red has to name what the port read: %s" % joined)

    def test_an_example_that_reads_a_constant_turns_that_criterion_red(self):
        control = example_reading_problems(PREVIEW_SCRIPT_LABEL, self.printed, self.before,
                                           self.switches, self.after, self.declared)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        broken = list(self.example)
        for index, line in enumerate(broken):
            if line.startswith("print("):
                broken[index] = "print(%r)" % (self.declared[0],)
                break
        proc = py_run(self.verbatim(broken), self.port.data)
        blob = fold(proc.stdout.decode("utf-8", "replace") + " / "
                    + proc.stderr.decode("utf-8", "replace"))
        self.assertEqual(example_problems(PREVIEW_SCRIPT_LABEL, proc), [],
                         "the doctored example did not even run: %s" % blob)
        problems = example_reading_problems(PREVIEW_SCRIPT_LABEL, printed_lines(response_of(proc)),
                                            self.before, self.switches, self.after, self.declared)
        self.assertTrue(problems, "an example that prints a constant instead of this session's cell is"
                                  " still judged as fine")
        joined = "\n".join(problems)
        self.assertIn(self.declared[0], joined, "the red has to name what it printed: %s" % joined)
        self.assertIn(self.before, joined, "the red has to name what the port read: %s" % joined)

    def test_an_example_that_switches_nowhere_turns_that_criterion_red(self):
        control = example_reading_problems(PREVIEW_SCRIPT_LABEL, self.printed, self.before,
                                           self.switches, self.after, self.declared)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        bogus = another_preview_name(self.payload)
        replacement = "mmdm.invoke_operator('set_preview', name=%r)['data']" % bogus
        doctored = [SET_PREVIEW_CALL.sub(lambda _match: replacement, line) for line in self.example]
        problems = example_reading_problems(PREVIEW_SCRIPT_LABEL, self.printed, self.before,
                                            named_switches(doctored), self.after, self.declared)
        self.assertTrue(problems, "an example that switches to a name the export does not declare is still"
                                  " judged as fine")
        self.assertIn(bogus, "\n".join(problems),
                      "the red has to name the name it switched to: %s" % "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
