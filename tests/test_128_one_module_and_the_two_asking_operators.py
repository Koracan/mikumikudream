#!/usr/bin/env python3
"""随包那一个 Python 模块，以及问人那两条算子：它们从同一条模块入口按名可调。

这一份原来判的是"两个 Python 出口"（算子层一块模块加界面层一块），界面的那一块随票 04 整个删掉，
所以这里只判两件事：两个程序各报**一块**模块块（第二块再出现就是红），以及窗口那一跑的脚本入口
能把问人那两条算子按名调起来 —— 正常答案照驱动喂的那一格回，空选项与"答案不在选项里"各自具名
拒绝。三个臂与两条算子各一条判据，反证都在判读函数上喂假读数（不改产品）。

判不了的：那两条算子的散文与示例在文档里的位置（它由 tools/api_doc.py 的骨架判）；示例真的跑得通
这一条由下面 DOC_EXAMPLES 那几个臂判 —— 文档里 `## Operators` 那一组的围栏块原样喂给脚本。
"""
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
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
TMP = tmp_root.tmp_dir("t128-one-module-and-the-two-asking-operators")

MODULE_KEY = "python_module"
#: 那一块随界面层一起删掉的模块块：它的名字再出现在任何一份出口里都是红。
GONE_MODULE_KEY = "python_module_gui"
BLOCK_KEYS = ("name", "entries", "refusals")
#: 那句"这个前端没有窗口那一层"的具名事实只认这一处，不抄整句话
LAYER_MARK = "window layer"
NOT_FOUND_MARK = "No module named"
#: 一条拒绝一定说的那一件事。
NOTHING_DONE_MARK = "nothing was done"
REFUSED_CODE = 2

PROBE_HEAD = '''
import mmdm


def arm(label, **params):
    try:
        print(label + "_RAN " + repr(mmdm.invoke_operator("ask_choice", **params)["data"]))
    except BaseException as exc:
        print(label + "_REFUSED", getattr(exc, "exit_code", None), str(exc))
'''

PROBE_TAIL = '''
print("FRAME_AFTER_THE_EXAMPLES " + str(mmdm.invoke_operator("state")["data"]["frame"]))
print("CHOICE " + mmdm.invoke_operator("ask_choice", question=%(question)r,
                                       options=%(options)r)["data"]["option"])
print("PATH " + mmdm.invoke_operator("ask_path", kind="save-project")["data"]["path"])
arm("NO_ANSWER_AT_ALL", question=%(question)r, options="")
arm("NOT_ONE_OF_THEM", question=%(question)r, options=%(options)r)
try:
    print("UNKNOWN_KIND_RAN " + repr(mmdm.invoke_operator("ask_path", kind="no-such-dialog-kind")))
except BaseException as exc:
    print("UNKNOWN_KIND_REFUSED", getattr(exc, "exit_code", None), str(exc))
print("END")
'''

QUESTION = "Save before quitting?"
OPTIONS = "save, discard, cancel"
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

#: 驱动的答案队列。读一次一个进程，所以两条示例、两条算子与"答案不在选项里"那一个臂按脚本的顺序各取一格。
INJECTED_ANSWERS = ";".join(["save", ASKED_PATH, "save", ASKED_PATH, "nonsense"])
INJECTIONS = ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_UI_LANG", "MMDM_UI_LANG_CLICKS")


def rendered_api_doc(payload):
    return api_doc.api_doc_text(payload)


def documented_examples(text):
    """文档里真的会被跑的示例（名字, 那几行）：每一节 entry 的介绍那一段，加上算子那一组的围栏块。

    第二处是票 04 之后那两个问人算子的示例的家 —— 它们是可见算子里唯一还带示例的两条，围栏块仍由
    **同一个**读法读（api_doc 扫描围栏块的那一处），所以"喂给程序的就是文档里那几行"照旧成立。
    """
    found = [(name, list(section["example"]))
             for name, section in api_doc.api_doc_entry_sections(text).items() if section.get("example")]
    block = api_doc._group_lines(text, api_doc.API_DOC_OPERATORS_HEADING) or []
    for index, lines in enumerate(api_doc._fenced_examples(block)):
        found.append(("operators-example-%d" % (index + 1), list(lines)))
    return found


def probe_source(examples):
    parts = [PROBE_HEAD.strip(chr(10)), ""]
    parts.append("print(%r)" % "DOC_EXAMPLES_BEGIN")
    for name, lines in examples:
        parts.append("print(%r)" % (EXAMPLE_BEGIN + " " + name))
        parts.extend(lines)
        parts.append("print(%r)" % (EXAMPLE_END + " " + name))
    parts.append("print(%r)" % "DOC_EXAMPLES_END")
    parts.append(PROBE_TAIL.strip(chr(10)) % {"question": QUESTION, "options": OPTIONS})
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


def bare(line):
    text = str(line or "").strip()
    marker = "[FAIL] "
    return text[len(marker):] if text.startswith(marker) else text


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
    return dict((key, payload[key]) for key in (MODULE_KEY, GONE_MODULE_KEY)
                if isinstance(payload.get(key), dict))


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


def one_module_problems(readings):
    """每一份出口只报**一块**模块块，而且报的是同一个模块 -> [点名的行]（空 = 只有那一块）。

    readings 是 {那个程序的出口: payload}。第二块再出现（界面层那一块回来）就是红：这一版随包只有
    一个内嵌模块，出口报两块就是对"这一版有什么"的第二份答案。
    """
    problems = []
    names = {}
    for label, payload in sorted(readings.items()):
        blocks = module_blocks(payload)
        if MODULE_KEY not in blocks:
            problems.append("%s: it reports no %s block at all (every front end has the operator"
                            " layer's exit)" % (label, MODULE_KEY))
            continue
        problems += block_shape_problems("%s %s" % (label, MODULE_KEY), blocks[MODULE_KEY])
        names[label] = str(blocks[MODULE_KEY].get("name") or "")
        for key in sorted(set(blocks) - {MODULE_KEY}):
            problems.append("%s: it reports the block %r (%r), and this version embeds one module:"
                            " a second block is a second answer to 'which layers this version has'"
                            % (label, key, blocks[key]))
    if len(set(names.values())) > 1:
        problems.append("the exits name different modules (%r): they are the same package's two"
                        " programs, so the one module they report has to be the same one"
                        % (names,))
    return problems


def arm_verdict(fields, key):
    """探针印出来的一个臂 -> (结局, 退出码, 那一句)；没有这一行 -> None。"""
    value = first(fields, key + "_REFUSED")
    if value is not None:
        code, _sep, sentence = value.partition(" ")
        return "refused", code.strip(), bare(sentence)
    value = first(fields, key + "_RAN")
    if value is not None:
        return "ran", "0", value
    return None


def refusal_problems(verdict, names, label):
    """一个臂必须**按名拒绝**：退出码是那一个、那一句点着名、并且说清什么都没做 -> [点名的行]。"""
    if verdict is None:
        return ["%s: the probe printed no line for that arm (the call was never reached)" % label]
    outcome, code, sentence = verdict
    problems = []
    if outcome != "refused":
        return ["%s: it ran instead of being refused (%r): a refusal means nothing was done"
                % (label, sentence)]
    if str(code) != str(REFUSED_CODE):
        problems.append("%s: it is refused with exit code %r, expected %d (nothing was done)"
                        % (label, code, REFUSED_CODE))
    if not sentence:
        problems.append("%s: the refusal carries no sentence at all" % label)
    for name in names:
        if name not in sentence:
            problems.append("%s: the refusal does not name %r: %s" % (label, name, fold(sentence, 400)))
    if NOTHING_DONE_MARK not in sentence:
        problems.append("%s: the refusal does not say nothing was done: %s"
                        % (label, fold(sentence, 400)))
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


class TheOneModuleReadings(object):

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
        asked = run_gui("python", "--script", probe, "--model", FIXTURE_MODEL,
                        "--motion", FIXTURE_MOTION, "--profile", "none",
                        env={"MMDM_FILE_DIALOG_ANSWERS": INJECTED_ANSWERS})
        refused = run_mmdm("python", import_probe)
        empty = os.path.join(TMP, "empty-cwd")
        shutil.rmtree(empty, ignore_errors=True)
        os.makedirs(empty, exist_ok=True)
        empty_exit = run_window_in(empty, "--api-json")
        cls.cache = {
            "cli_exit": cli_exit,
            "gui_exit": gui_exit,
            "asked": asked,
            "refused": refused,
            "doc": doc,
            "examples": examples,
            "empty_exit": empty_exit,
            "cli_payload": json.loads(cli_exit.stdout),
            "gui_payload": json.loads(gui_exit.stdout),
            "fields": fields_of(asked.stdout),
        }
        return cls.cache


class BothProgramsReportTheOneModuleTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.data = TheOneModuleReadings.readings()
        cls.readings = {"the command line's exit": cls.data["cli_payload"],
                        "the window program's exit": cls.data["gui_payload"]}

    def test_each_exit_reports_one_module_block_and_it_is_the_same_one(self):
        problems = one_module_problems(self.readings)
        self.assertEqual(problems, [], "\n".join(problems))
        names = sorted(str(module_blocks(payload)[MODULE_KEY]["name"])
                       for payload in self.readings.values())
        print("[T128] the one module both exits report: %r" % names)

    def test_a_second_module_block_is_named_and_red(self):
        doctored = dict(self.readings)
        with_second = dict(self.data["gui_payload"])
        with_second[GONE_MODULE_KEY] = dict(self.data["gui_payload"][MODULE_KEY])
        doctored["the window program's exit"] = with_second
        problems = one_module_problems(doctored)
        self.assertTrue(problems, "a second module block reconciled silently")
        self.assertIn(GONE_MODULE_KEY, "\n".join(problems),
                      "the red line has to name the block that came back: %r" % problems)
        emptied = dict(self.data["cli_payload"])
        emptied.pop(MODULE_KEY)
        problems = one_module_problems({"the command line's exit": emptied})
        self.assertTrue(problems, "an exit with no module block at all reconciled silently")


class TheExitIsPureReadTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.data = TheOneModuleReadings.readings()

    def test_it_prints_no_operator_output(self):
        for label, proc in (("the command line's", self.data["cli_exit"]),
                            ("the window program's", self.data["gui_exit"]),
                            ("the window program's in an empty directory", self.data["empty_exit"])):
            with self.subTest(exit=label):
                self.assertEqual(proc.returncode, 0, text_of(proc))
                for line in (proc.stdout or "").splitlines():
                    self.assertFalse(line.startswith(("[OK]", "[INFO]", "[FAIL]")),
                                     "%s exit printed operator run output: %r" % (label, line))


class TheCommandLineFrontEndHasNoUiExitTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.data = TheOneModuleReadings.readings()

    def test_the_import_fails_by_name_and_nothing_after_it_runs(self):
        proc = self.data["refused"]
        problems = import_refusal_problems(proc.returncode, proc.stdout, proc.stderr)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertNotEqual(proc.returncode, 0, text_of(proc))


class TheTwoAskingOperatorsAnswerThroughTheOneEntryTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.data = TheOneModuleReadings.readings()
        cls.fields = cls.data["fields"]

    def test_the_question_comes_back_with_the_answer_the_driver_fed(self):
        self.assertEqual(first(self.fields, "CHOICE"), "save",
                         "the question did not come back with the answer fed to the queue: %s"
                         % fold(text_of(self.data["asked"])))
        self.assertEqual(first(self.fields, "PATH"), ASKED_PATH,
                         "the path did not come back from the queue: %s"
                         % fold(text_of(self.data["asked"])))

    def test_the_examples_of_the_two_asking_entries_print_those_same_answers(self):
        examples = dict(self.data["examples"])
        names = sorted(name for name in examples if name.startswith("operators-example-"))
        self.assertEqual(len(names), 2,
                         "the document shows %d example(s) in the operators group, expected the two"
                         " asking entries': %r" % (len(names), sorted(examples)))
        outputs = []
        for name in names:
            lines = example_output(self.data["asked"].stdout, name)
            self.assertIsNotNone(
                lines, "the %s the document shows did not run to its end in the window program: %s"
                % (name, fold(text_of(self.data["asked"]))))
            outputs.append(lines)
        self.assertEqual(outputs, [["save"], [ASKED_PATH]],
                         "the documented examples printed something else than the answers the driver"
                         " fed them: %s" % fold(text_of(self.data["asked"])))


class TheAskingOperatorsRefuseByTheirOwnNamesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.data = TheOneModuleReadings.readings()
        cls.fields = cls.data["fields"]

    def test_a_question_with_no_answer_at_all_is_refused_by_name(self):
        problems = refusal_problems(arm_verdict(self.fields, "NO_ANSWER_AT_ALL"),
                                    ("ask_choice", "--options"), "a question whose options are empty")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_an_answer_that_is_not_one_of_the_options_is_refused_by_name(self):
        problems = refusal_problems(arm_verdict(self.fields, "NOT_ONE_OF_THEM"),
                                    ("save, discard, cancel",), "an answer outside the options")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_counter_evidence_names_what_is_wrong_with_a_refusal(self):
        problems = refusal_problems(("refused", str(REFUSED_CODE), "ask_choice: refused"),
                                    ("ask_choice", "--options"), "a sentence that names no answer")
        self.assertTrue(problems, "a refusal that names nothing reconciled silently")
        problems = refusal_problems(("ran", "0", "save"), ("ask_choice",), "an arm that ran")
        self.assertTrue(problems, "an arm that ran instead of being refused reconciled silently")
        problems = refusal_problems(None, ("ask_choice",), "an arm the probe never printed")
        self.assertTrue(problems, "a missing arm reconciled silently")


class TheDocumentedExamplesRunOnTheWindowTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.data = TheOneModuleReadings.readings()
        cls.examples = dict(cls.data["examples"])
        cls.fields = cls.data["fields"]

    def output_of(self, name):
        lines = example_output(self.data["asked"].stdout, name)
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
