#!/usr/bin/env python3
"""内部算子清单：与那个出口的两半对账、与那份可见的文档同一个渲染函数、一条不打包也能读的命令。

这个模块判的是产品自报的读数与那份随包文本本身（不读 src/）：它自己构造一份 payload（出口的形状
就是它要判的形状），把两份文档各渲染一遍，然后

  * 出口里 internal 那一半 == 内部文档里那一半（两向，红时点名是谁多了 / 谁少了）；
  * 一个可见算子都不在这份文档里有一节，反过来内部算子也不在那份可见的文档里有一节；
  * 两份文档的逐算子那一节形状是同一段渲染（换过滤器复现另一份的逐字节，形状对得上规范的枚举）；
  * 新增一条 Internal 算子之后这份文档一个字不用改，自己就多出一节（散文源连一个字节都没动）；
  * 一条不打包也能读的命令（mise run api-internal 的那个入口）：同一份 payload 下它的 stdout 就是
    包里那一份的字节，把它写进一棵包树之后打包验收那条逐字节对账是绿的；
  * 反证两条：从渲染里摘掉一条内部算子 -> 两向对账当场红并点名它；把一条可见算子混进这份文档 ->
    消极判词红并点名它（反过来那条也算一遍）。

为什么这份 payload 是构造的：这份文档由出口渲染，而它有没有随包走不由这里判（这里没有包）。
打包那一趟的逐字节对账住在 tools/check_portable_docs.py 的 check_api_internal_doc（包里那个程序
自己的出口 + 同一份渲染），这里用同一份 payload 走同一条入口把两边接上。
"""
import copy
import io
import json
import os
import shutil
import subprocess
import sys
import tomllib
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import api_doc            # noqa: E402
import api_doc_internal   # noqa: E402
import check_portable     # noqa: E402

import tmp_root

TMP = tmp_root.tmp_dir("t182-internal-operators")

#: 那条不打包也能读的命令（mise.toml 里的任务名 + 它跑的那个入口）。
TASK_NAME = "api-internal"
ENTRY = "tools/api_doc_internal.py"
MISE_TOML = os.path.join(ROOT, "mise.toml")
PYTHON = sys.executable

#: 两份文档的逐算子那一节按规范枚举的形状（标题 + 摘要 + 上下文 / 写不写编辑数据 / 路 / 参数表 +
#: 是读还是做）。期望值来自 spec 里那一句枚举，不是从渲染器里读出来的。
KIND_HEADING = "heading"
KIND_SUMMARY = "summary"
KIND_CONTEXT = "context"
KIND_WRITES = "writes edit data"
KIND_WAYS = "ways"
KIND_PARAM_HEADER = "parameter header"
KIND_PARAM_RULE = "parameter rule"
KIND_PARAM_ROW = "parameter row"
KIND_NO_PARAMETERS = "no parameters"
KIND_READING = "reading"


def parameter(name, required, kind, values, help_text, ways):
    return {"name": name, "required": required, "ways": list(ways), "help": help_text,
            "values": list(values), "type": kind}


def operator(name, summary, visible, ways, parameters, reading, requires_context=False,
             context_requirements=(), writes_edit_data=False):
    return {"name": name, "summary": summary, "visible": visible, "ways": list(ways),
            "requires_context": requires_context,
            "context_requirements": list(context_requirements),
            "writes_edit_data": writes_edit_data, "answer_carries_data": False,
            "a_reading": reading, "params": parameters}


def fixture_payload():
    """这个模块判的那一份出口（形状 = --api-json 报的：两块模块块 + 逐算子那些格）。"""
    return {
        "schema": "mmdm.api/11",
        "version": "0.0.0-fixture",
        "exit_codes": [
            {"name": "judged_yes", "code": 0, "outcomes": "Ran (judged yes)",
             "meaning": "it ran and the judgement was yes"},
            {"name": "judged_no", "code": 1, "outcomes": "Ran (judged no)",
             "meaning": "it ran and the judgement was no"},
            {"name": "refused", "code": 2,
             "outcomes": "Ran (refused) | UnknownOperator | InvalidParams | FlagScopeRefused | ContextRefused",
             "meaning": "it was refused: nothing was done"},
            {"name": "no_entry", "code": 3, "outcomes": "NoExecute | NoInvoke",
             "meaning": "this front end has no such entry"},
        ],
        "python_module": {
            "name": "mmdm",
            "entries": [
                {"name": "execute_operator", "needs_context": False,
                 "summary": "run one operator with pure parameters"},
                {"name": "invoke_operator", "needs_context": True,
                 "summary": "run one operator through this front end's own session"},
            ],
            "refusals": [],
        },
        "operators": [
            operator("public_alpha", "the visible operator with no parameter at all", True,
                     ["execute"], [], False),
            operator("public_beta", "the visible operator that needs the session and writes",
                     True, ["invoke"],
                     [parameter("count", True, "integer", [],
                                "how many steps this one takes", ["invoke"])],
                     True, requires_context=True, context_requirements=["session"],
                     writes_edit_data=True),
            operator("internal_alpha", "the internal operator that only reads a number", False,
                     ["execute"],
                     [parameter("row", True, "integer", [],
                                "which row this reading is about", ["execute"])],
                     True),
            operator("internal_beta", "the internal operator that acts on the window", False,
                     ["invoke"],
                     [parameter("mode", False, "text", ["fast", "slow"],
                                "how the action is paced", ["invoke"])],
                     False, requires_context=True, context_requirements=["window"]),
            operator("internal_delta", "the internal operator that takes nothing at all", False,
                     ["execute"], [], True),
        ],
    }


def internal_names(payload):
    return [str(entry.get("name", "")) for entry in api_doc_internal.internal_operators(payload)]


def visible_names(payload):
    return [str(entry.get("name", "")) for entry in api_doc.visible_operators(payload)]


def section_block(text, name):
    """那一节从标题行到下一节标题之前的原始行（没有这一节 -> None）。"""
    lines = str(text).splitlines()
    heading = api_doc.API_DOC_SECTION_PREFIX + name
    start = next((index for index, line in enumerate(lines) if line.strip() == heading), None)
    if start is None:
        return None
    for index in range(start + 1, len(lines)):
        stripped = lines[index].strip()
        if (stripped.startswith(api_doc.API_DOC_SECTION_PREFIX)
                or stripped.startswith(api_doc.API_DOC_GROUP_PREFIX)):
            return lines[start:index]
    return lines[start:]


def section_kinds(block):
    """那一节每一行是什么（空行不算）：形状对账读它，不读任何一句具体的话。"""
    kinds = []
    for line in block or []:
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith(api_doc.API_DOC_SECTION_PREFIX):
            kinds.append(KIND_HEADING)
        elif stripped.startswith(api_doc.API_DOC_CONTEXT_PREFIX):
            kinds.append(KIND_CONTEXT)
        elif stripped.startswith(api_doc.API_DOC_WRITES_PREFIX):
            kinds.append(KIND_WRITES)
        elif stripped.startswith(api_doc.API_DOC_WAYS_PREFIX):
            kinds.append(KIND_WAYS)
        elif stripped.startswith(api_doc.API_DOC_READING_PREFIX):
            kinds.append(KIND_READING)
        elif stripped == api_doc.API_DOC_PARAM_HEADER:
            kinds.append(KIND_PARAM_HEADER)
        elif stripped == api_doc.API_DOC_PARAM_RULE:
            kinds.append(KIND_PARAM_RULE)
        elif stripped.startswith("| --"):
            kinds.append(KIND_PARAM_ROW)
        elif stripped == api_doc.API_DOC_NO_PARAMETERS:
            kinds.append(KIND_NO_PARAMETERS)
        else:
            kinds.append(KIND_SUMMARY)
    return kinds


def expected_kinds(entry):
    kinds = [KIND_HEADING, KIND_SUMMARY, KIND_CONTEXT, KIND_WRITES, KIND_WAYS]
    if entry.get("params"):
        kinds += [KIND_PARAM_HEADER, KIND_PARAM_RULE] + [KIND_PARAM_ROW] * len(entry["params"])
    else:
        kinds.append(KIND_NO_PARAMETERS)
    kinds.append(KIND_READING)
    return kinds


def write_payload(name, payload):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    with io.open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(payload, indent=1, ensure_ascii=False))
    return path


def doc_path(tree):
    return os.path.join(tree, api_doc_internal.API_INTERNAL_DOC_PATH.replace("/", os.sep))


def write_doc(tree, payload):
    """把这份出口渲染的那一份写进一棵包树（目录按渲染器给的那条包内路径）。"""
    path = doc_path(tree)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(api_doc_internal.api_doc_internal_text(payload))
    return path


def package_tree(name, payload):
    tree = os.path.join(TMP, name)
    shutil.rmtree(tree, ignore_errors=True)
    os.makedirs(tree, exist_ok=True)
    write_doc(tree, payload)
    return tree


class TheInternalHalfIsTheExportTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.payload = fixture_payload()
        cls.text = api_doc_internal.api_doc_internal_text(cls.payload)
        cls.sections = api_doc.api_doc_sections(cls.text)

    def test_the_internal_half_of_the_export_is_exactly_the_document_s_half(self):
        wanted = internal_names(self.payload)
        self.assertGreaterEqual(len(wanted), 2,
                                "this payload reports %d internal operator(s): a two-way check on that"
                                " would judge almost nothing" % len(wanted))
        problems = []
        for name in sorted(set(wanted) - set(self.sections)):
            problems.append("the exit reports %s as internal and the document has no section for it"
                            % name)
        for name in sorted(set(self.sections) - set(wanted)):
            problems.append("the document has a section for %s and the exit does not report that"
                            " operator as internal" % name)
        self.assertEqual(problems, [], chr(10).join(problems))
        self.assertEqual(api_doc_internal.api_doc_internal_problems(self.payload, self.text), [])

    def test_a_visible_operator_gets_no_section_here_and_an_internal_one_gets_none_there(self):
        lines = [line.strip() for line in self.text.splitlines()]
        for name in visible_names(self.payload):
            self.assertNotIn(api_doc.API_DOC_SECTION_PREFIX + name, lines,
                             "the visible operator %s has a section in the internal document" % name)
        public = api_doc.api_doc_text(self.payload)
        public_sections = api_doc.api_doc_sections(public)
        self.assertEqual(sorted(public_sections), sorted(visible_names(self.payload)),
                         "the visible document's sections are not exactly the exit's visible half")
        public_lines = [line.strip() for line in public.splitlines()]
        for name in internal_names(self.payload):
            self.assertNotIn(api_doc.API_DOC_SECTION_PREFIX + name, public_lines,
                             "the internal operator %s has a section in the visible document" % name)
        self.assertEqual(api_doc.api_doc_problems(self.payload, public), [])
        self.assertEqual(api_doc.other_half_section_problems(self.payload, public,
                                                            api_doc.OPERATOR_HALF_VISIBLE), [])
        self.assertEqual(api_doc.other_half_section_problems(self.payload, self.text,
                                                            api_doc.OPERATOR_HALF_INTERNAL), [])

    def test_the_two_documents_render_one_per_operator_section_shape(self):
        public = api_doc.api_doc_text(self.payload)
        entries = dict((str(entry["name"]), entry) for entry in self.payload["operators"])
        for name in sorted(self.sections):
            block = section_block(self.text, name)
            self.assertIsNotNone(block, "the internal document has no section for %s" % name)
            self.assertEqual(section_kinds(block), expected_kinds(entries[name]),
                             "%s: the internal section is not the shape the spec spells out (%r)"
                             % (name, section_kinds(block)))
        public_sections = api_doc.api_doc_sections(public)
        for name in sorted(public_sections):
            block = section_block(public, name)
            self.assertIsNotNone(block, "the visible document has no section for %s" % name)
            self.assertEqual(section_kinds(block), expected_kinds(entries[name]),
                             "%s: the visible section is not the shape the spec spells out (%r)"
                             % (name, section_kinds(block)))
        self.assertEqual(section_kinds(section_block(self.text, "internal_delta")),
                         section_kinds(section_block(public, "public_alpha")),
                         "the two documents do not even agree on the shape of a section without"
                         " parameters")
        #   同一段渲染，只换过滤器：把过滤器换成内部那一半重渲染，逐字节就是这份文档的那几节。
        other = api_doc.api_doc_text(self.payload, keep=api_doc.is_internal_operator)
        for name in internal_names(self.payload):
            self.assertEqual(section_block(other, name), section_block(self.text, name),
                             "%s: the internal document's section is not the one the shared renderer"
                             " emits for that operator" % name)

    def test_a_new_internal_operator_gains_a_section_and_the_prose_does_not_move(self):
        prose_before = list(api_doc_internal.prose_lines())
        payload = copy.deepcopy(self.payload)
        payload["operators"].append(
            operator("internal_gamma", "a third internal operator the prose never heard of", False,
                     ["execute"],
                     [parameter("span", False, "integers", [], "how far the reading reaches",
                                ["execute"])],
                     True))
        text = api_doc_internal.api_doc_internal_text(payload)
        self.assertNotEqual(text, self.text, "the new operator changed nothing in the document")
        self.assertEqual(list(api_doc_internal.prose_lines()), prose_before,
                         "rendering a new operator rewrote the prose source")
        block = section_block(text, "internal_gamma")
        self.assertIsNotNone(block, "the new internal operator gained no section at all")
        kinds = section_kinds(block)
        self.assertEqual(kinds, expected_kinds(payload["operators"][-1]),
                         "the new section does not carry the shape the spec spells out: %r" % kinds)
        self.assertIn("a third internal operator the prose never heard of", chr(10).join(block))
        self.assertEqual(api_doc_internal.api_doc_internal_problems(payload, text), [])
        other = api_doc.api_doc_text(payload)
        self.assertEqual(api_doc.api_doc_problems(payload, other), [],
                         "the visible document stopped reconciling once an internal operator was added")
        self.assertNotIn("internal_gamma", other,
                         "a new internal operator reached the visible document")

    def test_a_missing_reading_cell_is_named_and_no_document_is_rendered(self):
        halves = (("internal_alpha", api_doc_internal.api_doc_internal_text,
                   api_doc_internal.api_doc_internal_problems, self.text),
                  ("public_alpha", api_doc.api_doc_text, api_doc.api_doc_problems,
                   api_doc.api_doc_text(self.payload)))
        for name, render, judge, text in halves:
            payload = copy.deepcopy(self.payload)
            for entry in payload["operators"]:
                if entry["name"] == name:
                    entry.pop("a_reading")
            with self.assertRaises(ValueError) as raised:
                render(payload)
            message = str(raised.exception)
            self.assertIn(api_doc.API_DOC_READING_KEY, message,
                          "the refusal has to name the cell it is missing: %s" % message)
            self.assertIn(name, message, "the refusal has to name that operator: %s" % message)
            problems = judge(payload, text)
            self.assertIn("reading-cell-missing", chr(10).join(problems),
                          "a payload without that cell reconciled silently: %r" % problems)
            self.assertIn(name, chr(10).join(problems),
                          "the missing cell has to be named with its operator: %r" % problems)

    def test_the_command_renders_that_same_copy_for_the_packaged_criterion(self):
        payload_path = write_payload("payload.json", self.payload)
        proc = subprocess.run([PYTHON, os.path.join(ROOT, *ENTRY.split("/")), "--payload",
                               payload_path],
                              cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                              errors="replace")
        self.assertEqual(proc.returncode, 0,
                         "the command that reads this list without packaging went red: %s"
                         % ((proc.stderr or "").strip()[:400],))
        self.assertEqual(proc.stdout, self.text,
                         "the command's bytes are not the bytes this renderer produces for the same"
                         " payload")
        tree = package_tree("package-of-the-command", self.payload)
        with io.open(doc_path(tree), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(proc.stdout)
        rc, lines = check_portable.check_api_internal_doc(tree, payload=self.payload)
        self.assertEqual(rc, 0, "the package's byte-for-byte check on that copy is red: %s"
                         % chr(10).join(lines))

    def test_the_task_that_reads_it_without_packaging_runs_that_entry(self):
        with io.open(MISE_TOML, encoding="utf-8") as handle:
            tasks = tomllib.loads(handle.read()).get("tasks") or {}
        self.assertIn(TASK_NAME, tasks,
                      "mise.toml has no %r task: the list would only be readable after a package is"
                      " built (it has: %s)" % (TASK_NAME, sorted(tasks)))
        run = str(tasks[TASK_NAME].get("run") or "").strip()
        words = run.split()
        self.assertTrue(words and words[-1].endswith(ENTRY),
                        "that task does not run %s: %r" % (ENTRY, run))
        self.assertNotIn("--payload", run,
                         "that task has to read a program's own exit, not a payload file: %r" % run)
        self.assertTrue(api_doc_internal.default_exe().endswith(".exe"),
                        "the entry's default program is not a program: %r"
                        % api_doc_internal.default_exe())


class TheCounterProofTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.payload = fixture_payload()
        cls.text = api_doc_internal.api_doc_internal_text(cls.payload)
        cls.sections = api_doc.api_doc_sections(cls.text)

    def test_dropping_an_internal_operator_from_the_render_turns_the_two_way_check_red(self):
        victim = internal_names(self.payload)[0]
        lines = self.text.splitlines()
        start = lines.index(api_doc.API_DOC_SECTION_PREFIX + victim)
        text = chr(10).join(lines[:start]) + chr(10)
        self.assertNotEqual(text, self.text, "this injection changed no byte => it judges nothing")
        problems = api_doc_internal.api_doc_internal_problems(self.payload, text)
        joined = chr(10).join(problems)
        self.assertTrue(problems, "a section the exit declares was deleted and the criterion is still"
                                  " green")
        self.assertIn("operator-missing", joined, joined)
        self.assertIn(victim, joined, "the red has to name that operator: %s" % joined)
        sections = api_doc.api_doc_sections(text)
        self.assertNotIn(victim, sections,
                         "the criterion still reads a section for %s: this arm judges nothing"
                         % victim)
        self.assertEqual(api_doc_internal.api_doc_internal_problems(self.payload, self.text), [],
                         "the untouched render has to stay green: the red just now came from the"
                         " deletion, not from the criterion")

    def test_mixing_a_visible_operator_into_this_document_turns_the_negative_check_red(self):
        victim = visible_names(self.payload)[0]
        public = api_doc.api_doc_text(self.payload)
        block = section_block(public, victim)
        self.assertIsNotNone(block, "the visible document has no section for %s" % victim)
        text = self.text + chr(10) + chr(10).join(block) + chr(10)
        self.assertNotEqual(text, self.text, "this injection changed no byte => it judges nothing")
        problems = api_doc_internal.api_doc_internal_problems(self.payload, text)
        joined = chr(10).join(problems)
        self.assertTrue(problems, "a visible operator's section showed up in the internal document"
                                  " and the criterion is still green")
        self.assertIn("other-half-section", joined, joined)
        self.assertIn("operator-extra", joined, joined)
        self.assertIn(victim, joined, "the red has to name that operator: %s" % joined)
        self.assertEqual(api_doc_internal.api_doc_internal_problems(self.payload, self.text), [],
                         "the untouched render has to stay green")

    def test_mixing_an_internal_operator_into_the_visible_document_turns_that_one_red(self):
        victim = internal_names(self.payload)[1]
        other = api_doc.api_doc_text(self.payload, keep=api_doc.is_internal_operator)
        block = section_block(other, victim)
        self.assertIsNotNone(block, "the shared renderer emits no section for %s" % victim)
        public = api_doc.api_doc_text(self.payload)
        text = public + chr(10) + chr(10).join(block) + chr(10)
        problems = api_doc.api_doc_problems(self.payload, text)
        joined = chr(10).join(problems)
        self.assertTrue(problems, "an internal operator's section showed up in the visible document"
                                  " and the criterion is still green")
        self.assertIn("other-half-section", joined, joined)
        self.assertIn(victim, joined, "the red has to name that operator: %s" % joined)

    def test_a_visible_name_or_a_number_written_into_the_prose_turns_it_red(self):
        prose = list(api_doc_internal.prose_lines())
        named = prose[:1] + ["The operator `%s` answers with that reading."
                             % visible_names(self.payload)[0]] + prose[1:]
        text = api_doc_internal.api_doc_internal_text(self.payload, named)
        joined = chr(10).join(api_doc_internal.api_doc_internal_problems(self.payload, text, named))
        self.assertIn("api-doc-internal-prose-name", joined, joined)
        self.assertIn(visible_names(self.payload)[0], joined, joined)
        numbered = prose[:1] + ["That reading takes 5000 milliseconds."] + prose[1:]
        text = api_doc_internal.api_doc_internal_text(self.payload, numbered)
        joined = chr(10).join(api_doc_internal.api_doc_internal_problems(self.payload, text, numbered))
        self.assertIn("api-doc-internal-prose-number", joined, joined)
        self.assertIn("5000", joined, joined)

    def test_one_changed_byte_in_the_packaged_copy_turns_that_check_red(self):
        tree = package_tree("package-of-one-byte", self.payload)
        with io.open(doc_path(tree), "a", encoding="utf-8", newline="\n") as handle:
            handle.write("A line nobody rendered." + chr(10))
        rc, lines = check_portable.check_api_internal_doc(tree, payload=self.payload)
        joined = chr(10).join(lines)
        self.assertEqual(rc, 2, "a hand edited copy in the package is still green: %s" % joined)
        self.assertIn(api_doc_internal.API_INTERNAL_DOC_PATH, joined,
                      "the red has to name that document: %s" % joined)
        self.assertIn("not the same bytes", joined,
                      "the red has to say the bytes differ: %s" % joined)

    def test_a_flipped_reading_cell_in_the_packaged_copy_turns_that_check_red(self):
        tree = package_tree("package-of-a-flipped-cell", self.payload)
        path = doc_path(tree)
        with io.open(path, encoding="utf-8", newline="") as handle:
            text = handle.read()
        flipped = text.replace(api_doc.API_DOC_READING_PREFIX + "yes",
                               api_doc.API_DOC_READING_PREFIX + "no", 1)
        self.assertNotEqual(flipped, text, "this injection changed no byte => it judges nothing")
        with io.open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(flipped)
        rc, lines = check_portable.check_api_internal_doc(tree, payload=self.payload)
        joined = chr(10).join(lines)
        self.assertEqual(rc, 2, "a flipped reading cell in the package is still green: %s" % joined)
        self.assertIn("reading-drift", joined, joined)

    def test_a_visible_section_in_the_packaged_copy_turns_that_check_red(self):
        tree = package_tree("package-with-a-leak", self.payload)
        victim = visible_names(self.payload)[0]
        public = api_doc.api_doc_text(self.payload)
        with io.open(doc_path(tree), "a", encoding="utf-8", newline="\n") as handle:
            handle.write(chr(10) + chr(10).join(section_block(public, victim)) + chr(10))
        rc, lines = check_portable.check_api_internal_doc(tree, payload=self.payload)
        joined = chr(10).join(lines)
        self.assertEqual(rc, 2, "a visible operator's section in the packaged copy is still green:"
                         " %s" % joined)
        self.assertIn(victim, joined, "the red has to name that operator: %s" % joined)

    def test_the_packaged_copy_missing_turns_that_check_red(self):
        tree = os.path.join(TMP, "package-without-the-doc")
        shutil.rmtree(tree, ignore_errors=True)
        os.makedirs(tree, exist_ok=True)
        rc, lines = check_portable.check_api_internal_doc(tree, payload=self.payload)
        self.assertEqual(rc, 2, "a package without that document is still green")
        self.assertIn(api_doc_internal.API_INTERNAL_DOC_PATH, chr(10).join(lines))


if __name__ == "__main__":
    unittest.main(verbosity=2)
