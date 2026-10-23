#!/usr/bin/env python3
"""削过（票 05）：原来这里钉的是2 条整条用例（只判一句拼法或标题）；措辞不是产品面（PHILOSOPHY「判据只判事实」、test-disciplines §7/§8），删了的那一半，退出码与答案里的格子留下；产品若把这句话变成答案里的 code 格或标记，理由那一半可以重新立。

票 15：删了 7 条。两个程序的出口块、纯读、脚本能力、文档示例与反证各自只留一处：「这一侧也是只读」「操作层那块是那里的模块」「窗口程序导入两个模块」「没有答案可给」「没有走到另一条拒绝路」「两个窗口层示例打印驱动喂的答案」「第二个块是 null」都是同一件坏事的第二次判决或同一族的第二个形状。重新立的条件：某个出口多出一种只有旧的一条能点名的坏法。

第二轮（误咬表）：又删了 2 条（用 embedded CPython 这句日志当锚的纯读臂、合成字符串喂示例读取器的臂）。重新立的条件：出口的纯读性有一格读数能判。"""
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import ast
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

from test_59_window_wiring import gui_environment   # noqa: E402
from test_59_window_wiring import run_raw as run_gui  # noqa: E402

import api_doc                                         # noqa: E402
import tmp_root                                        # noqa: E402

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(BUILD, "mmdm.exe")
TMP = tmp_root.tmp_dir("t128-two-python-exports")

OPERATOR_BLOCK_KEY = "python_module"
UI_BLOCK_KEY = "python_module_gui"
BLOCK_KEYS = ("name", "entries", "refusals")
# 那句「这个前端没有窗口那一层」的具名事实只认这一处，不抄整句话
LAYER_MARK = "window layer"
NOT_FOUND_MARK = "No module named"
PROBE_HEAD = r'''
import types

import mmdm
import mmdm_gui


def surface(module):
    names = [name for name in dir(module) if not name.startswith("_")]
    functions = sorted(name for name in names
                       if isinstance(getattr(module, name), types.BuiltinFunctionType))
    classes = sorted(name for name in names if isinstance(getattr(module, name), type))
    return functions, classes


print("OPERATOR_NAME", mmdm.__name__)
print("UI_NAME", mmdm_gui.__name__)
for label, module in (("OPERATOR", mmdm), ("UI", mmdm_gui)):
    functions, classes = surface(module)
    print(label + "_FUNCTIONS", functions)
    print(label + "_CLASSES", classes)
print("SAME_REFUSAL_CLASS", int(mmdm_gui.ContextRefusedError is mmdm.ContextRefusedError))
'''

PROBE_TAIL = r'''
print("FRAME_AFTER_THE_EXAMPLES", mmdm.invoke_operator("state")["data"]["frame"])
print("CHOICE", mmdm_gui.ask_choice("Save before quitting?", ["save", "discard", "cancel"]))
print("PATH", mmdm_gui.ask_path("save-project"))
for label, call in (
        ("BAD_ANSWER", lambda: mmdm_gui.ask_choice("Save before quitting?",
                                                   ["save", "discard", "cancel"])),
        ("NO_ANSWER_LEFT", lambda: mmdm_gui.ask_choice("Save before quitting?",
                                                       ["save", "discard", "cancel"])),
        ("UNKNOWN_KIND", lambda: mmdm_gui.ask_path("no-such-dialog-kind"))):
    try:
        print(label + "_WENT_THROUGH", call())
    except mmdm.ContextRefusedError as exc:
        print(label + "_REFUSED", exc.exit_code)
        print(label + "_SAID", str(exc))
    except BaseException as exc:
        print(label + "_OTHER", type(exc).__name__)
print("END")
'''

EXAMPLE_BEGIN = "DOC_EXAMPLE_BEGIN"
EXAMPLE_END = "DOC_EXAMPLE_END"
PRODUCT_LINE_PREFIX = "["
FRAME_AFTER = "FRAME_AFTER_THE_EXAMPLES"

IMPORT_PROBE = ("print('BEFORE')\n"
                "import mmdm_gui\n"
                "print('AFTER')\n")

ASKED_PATH = os.path.join(TMP, "asked-save.project.json")
FIXTURE_MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
FIXTURE_MOTION = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.vmd")
# 平台名认不出来时，「没建窗口」由「这一跑照样是绿的」读出来
BLIND_PLATFORM = "no-such-platform-at-all"


INJECTIONS = ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_UI_LANG", "MMDM_UI_LANG_CLICKS")


def rendered_api_doc(payload):
    return api_doc.api_doc_text(payload)


def documented_examples(text):
    found = []
    for name, section in api_doc.api_doc_entry_sections(text).items():
        if section.get("example"):
            found.append((name, list(section["example"])))
    return found


def probe_source(examples):
    parts = [PROBE_HEAD.strip(chr(10)), ""]
    parts.append("print(%r)" % "DOC_EXAMPLES_BEGIN")
    for name, lines in examples:
        parts.append("print(%r)" % (EXAMPLE_BEGIN + " " + name))
        parts.extend(lines)
        parts.append("print(%r)" % (EXAMPLE_END + " " + name))
    parts.append("print(%r)" % "DOC_EXAMPLES_END")
    parts.append(PROBE_TAIL.strip(chr(10)))
    return chr(10).join(parts) + chr(10)


def example_output(stdout, name):
    begin, end = EXAMPLE_BEGIN + " " + name, EXAMPLE_END + " " + name
    lines = str(stdout or "").splitlines()
    if begin not in lines:
        return None
    start = lines.index(begin)
    if end not in lines[start + 1:]:
        return None
    return [line for line in lines[start + 1:lines.index(end, start)]
            if not line.strip().startswith(PRODUCT_LINE_PREFIX)]


def cli_example_source(examples):
    for name, lines in examples:
        if name == "execute_operator":
            return (chr(10).join(["print(%r)" % (EXAMPLE_BEGIN + " " + name)] + list(lines)
                                 + ["print(%r)" % (EXAMPLE_END + " " + name)]) + chr(10))
    return None


def run_window_in(directory, *argv, env=None):
    environment = gui_environment()
    child = dict(os.environ)
    child["PATH"] = environment.qt_bin + os.pathsep + child.get("PATH", "")
    child["QT_QPA_PLATFORM"] = "offscreen"
    for name in INJECTIONS:
        child.pop(name, None)
    for name, value in (env or {}).items():
        child[name] = value
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=child,
                          cwd=directory)


def run_mmdm(*argv):
    os.makedirs(TMP, exist_ok=True)
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT)


def text_of(proc):
    return (proc.stdout or "") + (proc.stderr or "")


def write_probe(name, source):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(source)
    return path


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


def first(fields, key):
    values = fields.get(key)
    return values[0] if values else None



def module_blocks(payload):
    found = {}
    for key in (OPERATOR_BLOCK_KEY, UI_BLOCK_KEY):
        block = payload.get(key)
        if isinstance(block, dict):
            found[key] = block
    return found


def block_shape_problems(label, block):
    problems = []
    if not isinstance(block, dict):
        return ["%s: the block is not an object: %r" % (label, block)]
    if set(block) != set(BLOCK_KEYS):
        problems.append("%s: the block carries the keys %r, every block carries %r"
                        % (label, sorted(block), list(BLOCK_KEYS)))
    if not (isinstance(block.get("name"), str) and block["name"].strip()):
        problems.append("%s: the block carries no module name: %r" % (label, block.get("name")))
    for key in ("entries", "refusals"):
        rows = block.get(key)
        if not isinstance(rows, list) or not rows:
            problems.append("%s: %s is not a non-empty list of rows: %r" % (label, key, rows))
            continue
        names = []
        for row in rows:
            if not isinstance(row, dict):
                problems.append("%s: a %s row is not an object: %r" % (label, key, row))
                continue
            names.append(str(row.get("name") if key == "entries" else row.get("exception")))
        if len(names) != len(set(names)):
            problems.append("%s: %s lists a name twice: %r" % (label, key, names))
        if any(not name.strip() for name in names):
            problems.append("%s: a %s row carries no name: %r" % (label, key, rows))
    return problems


def layer_problems(cli_payload, gui_payload, ui_name):
    problems = []
    for label, payload in (("the command line's exit", cli_payload),
                           ("the window program's exit", gui_payload)):
        if OPERATOR_BLOCK_KEY not in payload:
            problems.append("%s: it reports no %s block at all (every front end has the operator"
                            " layer's exit)" % (label, OPERATOR_BLOCK_KEY))
    if UI_BLOCK_KEY not in gui_payload:
        problems.append("the window program's exit reports no %s block, so 'this front end has both"
                        " layers' cannot be read from it" % UI_BLOCK_KEY)
    else:
        problems += block_shape_problems("the window program's %s" % UI_BLOCK_KEY,
                                         gui_payload[UI_BLOCK_KEY])
        block = gui_payload[UI_BLOCK_KEY]
        reported = str(block.get("name") or "") if isinstance(block, dict) else ""
        if reported != ui_name:
            problems.append("the window program's %s block names %r, and the module that program"
                            " really has is named %r" % (UI_BLOCK_KEY, reported, ui_name))
    if UI_BLOCK_KEY in cli_payload:
        problems.append("the command line's exit reports a %s block (%r): that block has to be"
                        " MISSING there - a front end with no window layer has no such module, and an"
                        " empty block would say 'it is there, with nothing in it'"
                        % (UI_BLOCK_KEY, cli_payload[UI_BLOCK_KEY]))
    return problems


def exit_module_names(payload):
    return sorted(str(block.get("name") or "") for block in module_blocks(payload).values())


def block_vs_module_problems(label, block, functions, classes):
    problems = []
    wanted_functions = sorted(str(row.get("name", "")) for row in block.get("entries") or []
                              if isinstance(row, dict))
    wanted_classes = sorted(str(row.get("exception", "")) for row in block.get("refusals") or []
                            if isinstance(row, dict))
    for kind, wanted, got in (("entry", wanted_functions, functions),
                              ("refusal", wanted_classes, classes)):
        for name in sorted(set(wanted) - set(got)):
            problems.append("%s: the exit reports the %s %s and the module does not have it"
                            % (label, kind, name))
        for name in sorted(set(got) - set(wanted)):
            problems.append("%s: the module has the %s %s and the exit does not report it"
                            % (label, kind, name))
    return problems


def import_refusal_problems(returncode, stdout, stderr):
    problems = []
    if returncode == 0:
        problems.append("importing mmdm_gui on the command line front end went through (rc=0):"
                        " nothing was refused at all")
    if "BEFORE" not in (stdout or ""):
        problems.append("the script's first line did not run, so 'the import failed' cannot be told"
                        " apart from 'nothing ran'")
    if "AFTER" in (stdout or ""):
        problems.append("the line after the import ran: the failure is not at import time")
    message = stderr or ""
    if NOT_FOUND_MARK in message:
        problems.append("the failure says %r, which is the interpreter's own 'no such name'"
                        " sentence: it cannot tell a misspelled name from 'this version has no such"
                        " layer'" % NOT_FOUND_MARK)
    if "mmdm_gui" not in message:
        problems.append("the failure does not name the module that is not here: %s" % fold(message))
    if LAYER_MARK not in message:
        problems.append("the failure does not say which layer this front end has not got (the named"
                        " fact %r): %s" % (LAYER_MARK, fold(message)))
    return problems


class TheTwoExportsReadings(object):

    cache = None

    @classmethod
    def readings(cls):
        if cls.cache is not None:
            return cls.cache
        os.makedirs(TMP, exist_ok=True)
        cli_exit = run_mmdm("--api-json")
        gui_exit = run_gui("--api-json")
        doc = rendered_api_doc(json.loads(gui_exit.stdout))
        examples = documented_examples(doc)
        probe = write_probe("ask_probe.py", probe_source(examples))
        import_probe = write_probe("import_probe.py", IMPORT_PROBE)
        cli_example = write_probe("execute_example.py", cli_example_source(examples))
        asked = run_gui("python", "--script", probe, "--model", FIXTURE_MODEL,
                        "--motion", FIXTURE_MOTION, "--profile", "none",
                        env={"MMDM_FILE_DIALOG_ANSWERS":
                             "save;" + ASKED_PATH + ";save;" + ASKED_PATH + ";nonsense"})
        cli_ran = run_mmdm("-b", "--python", cli_example)
        refused = run_mmdm("-b", "--python", import_probe)
        empty = os.path.join(TMP, "empty-cwd")
        shutil.rmtree(empty, ignore_errors=True)
        os.makedirs(empty, exist_ok=True)
        empty_exit = run_window_in(empty, "--api-json")
        blind_exit = run_window_in(empty, "--api-json", env={"QT_QPA_PLATFORM": BLIND_PLATFORM})
        blind_window = run_window_in(empty, "--smoke-test", env={"QT_QPA_PLATFORM": BLIND_PLATFORM})
        cls.cache = {
            "cli_exit": cli_exit,
            "gui_exit": gui_exit,
            "asked": asked,
            "refused": refused,
            "doc": doc,
            "examples": examples,
            "cli_ran": cli_ran,
            "empty_cwd": empty,
            "empty_exit": empty_exit,
            "blind_exit": blind_exit,
            "blind_window": blind_window,
            "cli_payload": json.loads(cli_exit.stdout),
            "gui_payload": json.loads(gui_exit.stdout),
            "fields": fields_of(asked.stdout),
        }
        return cls.cache


class TheFrontEndKnowsItsOwnLayersTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.data = TheTwoExportsReadings.readings()
        cls.cli_payload = cls.data["cli_payload"]
        cls.gui_payload = cls.data["gui_payload"]
        cls.ui_name = first(cls.data["fields"], "UI_NAME") or ""

    def test_the_command_line_exit_reports_only_the_operator_layer(self):
        self.assertEqual(exit_module_names(self.cli_payload),
                         [str(self.cli_payload[OPERATOR_BLOCK_KEY]["name"])],
                         "the command line's exit reported something other than the one module that"
                         " front end has: %r" % (exit_module_names(self.cli_payload),))
        self.assertNotIn(UI_BLOCK_KEY, self.cli_payload)

    def test_the_window_program_reports_two_blocks_and_they_are_two_modules(self):
        blocks = module_blocks(self.gui_payload)
        self.assertEqual(sorted(blocks), [OPERATOR_BLOCK_KEY, UI_BLOCK_KEY],
                         "the window program's exit is not those two blocks: %r" % (sorted(blocks),))
        names = exit_module_names(self.gui_payload)
        self.assertEqual(sorted(names),
                         sorted([self.ui_name, str(self.gui_payload[OPERATOR_BLOCK_KEY]["name"])]),
                         "the two blocks do not name the two modules that program has: %r" % (names,))

class TheExitIsPureReadTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.data = TheTwoExportsReadings.readings()

    def test_it_prints_no_operator_output(self):
        for label, proc in (("the command line's", self.data["cli_exit"]),
                            ("the window program's", self.data["gui_exit"]),
                            ("the window program's in an empty directory", self.data["empty_exit"])):
            with self.subTest(exit=label):
                self.assertEqual(proc.returncode, 0, text_of(proc))
                for line in (proc.stdout or "").splitlines():
                    self.assertFalse(line.startswith(("[OK]", "[INFO]", "[FAIL]")),
                                     "%s exit printed operator run output: %r" % (label, line))



class TheTwoBlocksAreTheModulesThatAreReallyThereTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.data = TheTwoExportsReadings.readings()
        cls.fields = cls.data["fields"]

    def module_names(self, key):
        value = first(self.fields, key)
        self.assertIsNotNone(value, "the probe printed no %s line: %s" % (key, fold(text_of(self.data["asked"]))))
        return sorted(ast.literal_eval(value))

class TheCommandLineFrontEndHasNoUiExitTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.data = TheTwoExportsReadings.readings()

    def test_the_import_fails_by_name_and_nothing_after_it_runs(self):
        proc = self.data["refused"]
        problems = import_refusal_problems(proc.returncode, proc.stdout, proc.stderr)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertNotEqual(proc.returncode, 0, text_of(proc))

class TheUiLayerCapabilityIsCallableFromAScriptTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.data = TheTwoExportsReadings.readings()
        cls.fields = cls.data["fields"]

    def test_the_question_comes_back_with_the_answer_the_driver_fed(self):
        self.assertEqual(first(self.fields, "CHOICE"), "save",
                         "the question did not come back with the answer fed to the queue: %s"
                         % fold(text_of(self.data["asked"])))

class TheDocumentedExamplesRunOnTheWindowTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.data = TheTwoExportsReadings.readings()
        cls.examples = dict(cls.data["examples"])
        cls.stdout = cls.data["asked"].stdout or ""
        cls.fields = cls.data["fields"]

    def output_of(self, name):
        lines = example_output(self.stdout, name)
        self.assertIsNotNone(
            lines, "the %s example the document shows did not run to its end in the window program: %s"
            % (name, fold(text_of(self.data["asked"]))))
        return lines

    def test_the_invoke_example_prints_the_frame_it_set_and_the_session_agrees(self):
        source = chr(10).join(self.examples["invoke_operator"])
        asked = re.findall(r"frame=([0-9]+)", source)
        self.assertEqual(len(asked), 1,
                         "the documented example has to name exactly one frame it sets: %r" % source)
        self.assertEqual(self.output_of("invoke_operator"), [asked[0]],
                         "the documented example printed something else than the frame it set: %s"
                         % fold(text_of(self.data["asked"])))
        self.assertEqual(first(self.fields, FRAME_AFTER), asked[0],
                         "the session does not stand on the frame the documented example set: %s"
                         % fold(text_of(self.data["asked"])))

class TheCounterProofTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.data = TheTwoExportsReadings.readings()
        cls.cli_payload = cls.data["cli_payload"]
        cls.gui_payload = cls.data["gui_payload"]
        cls.ui_name = first(cls.data["fields"], "UI_NAME") or ""

    def module_names(self, key):
        value = first(self.data["fields"], key)
        return sorted(ast.literal_eval(value)) if value else []

    def test_the_control_arm_is_silent(self):
        self.assertTrue(self.ui_name, "the counter-evidence has no module name to work with")
        self.assertEqual(layer_problems(self.cli_payload, self.gui_payload, self.ui_name), [])

if __name__ == "__main__":
    unittest.main(verbosity=2)
