#!/usr/bin/env python3
"""三份散文源（控制端口 / SKILL / Python API 那三份）共用那四条判据与那一处行内注入。

拆自 tests/test_84_api_json_exit.py（2009 行）：共用的起跑口与共用常量在
tests/api_json_support.py。

四条判据是一份实现、三份一起收严：骨架对账（每一节在源里都有）、不许有数字、不许有表格行、
名字必须来自出口。反证是那一处行内注入：往任一份源里塞一格数 / 一个表格行 / 一个出口里没有
的名字 ⇒ 红并点名。
"""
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

# 判据自己那两条共用读法（帮助的入口清单与逐算子参数表）：从既有模块借，**不抄一份**。
from test_27_invalid_params_exit_code import global_help_operators  # noqa: E402
from test_27_invalid_params_exit_code import help_param_table  # noqa: E402
from test_83_operator_declarations import run_unit  # noqa: E402

import tmp_root

from api_json_support import (api_exit,
                          api_exit)

class TheThreeProseSourcesCarryNoNamesAndNoNumbersTest(unittest.TestCase):
    """三份散文源共用那四条判据与那一处行内注入：**一份实现**，三份一起收严。

    【票 09】那四条（骨架对账 / 不许有数字 / 不许有表格行 / 名字必须来自出口）与那一处行内注入住在
    tools/prose_forms.py，三个渲染器与它们的判据读的都是那一份（这里是它们的**读者**，不是第二份
    实现）。这里判的是三份散文源各自的形态读数：骨架 == 渲染器钉住的那一份节表、一个数字都没有
    （marker 之外、围栏块之外）、一行表格都没有、一个出口声明过的名字都没有写成反引号 token；
    另加行内注入那几条边界（出口不报那个键时：名字那一类渲染回填散文写的那一个、由 inline_problems
    判红并点名那一行与那个键，数那一类抛并点名它；两类形状不许混用；围栏块那条例外的边界），以及
    **散文行**那一侧的反证（手写一个名字 / 一个数字 / 挪走一节 ⇒ 红并点名）。
    """

    @classmethod
    def setUpClass(cls):
        _proc, cls.payload = api_exit()
        #   三份散文源各自那一份：名字 / 行 / 它渲染器钉住的那一份节表 / 它认的那一组表头。
        cls.sources = (
            ("api-doc", api_doc.PROSE_NAME, api_doc.prose_lines(), api_doc.API_DOC_SECTIONS,
             api_doc.TABLE_HEADERS),
            ("skill", skill_doc.PROSE_NAME, skill_doc.prose_lines(), skill_doc.SKILL_SECTIONS,
             api_doc.TABLE_HEADERS),
            ("control-port", control_port_doc.PROSE_NAME, control_port_doc.prose_lines(),
             control_port_doc.DOC_SECTIONS, control_port_doc.TABLE_HEADERS),
        )
        cls.prose = {label: lines for label, _name, lines, _sections, _headers in cls.sources}
        cls.doc = api_doc.api_doc_text(cls.payload)
        cls.rendered = {
            "api-doc": cls.doc,
            "skill": skill_doc.skill_doc_text(cls.payload, cls.doc),
            "control-port": control_port_doc.control_port_doc_text(cls.payload),
        }

    def exit_code_of(self, outcome):
        """出口给那个结果名（outcomes 里那一格）的那个码 —— 判据自己不去猜那个数。"""
        for entry in self.payload["exit_codes"]:
            if outcome in [part.strip() for part in entry["outcomes"].split("|")]:
                return str(entry["code"])
        self.fail("this exit reports no outcome named %r: this arm would spin on nothing" % outcome)

    # ---- 控制组：那四条不许空转 ----

    def test_the_name_set_is_built_out_of_the_export(self):
        """对照集合由出口构造（不是手抄名单）：出口声明的名字在，程序名 / 路径 / 环境变量不在。"""
        names = prose_forms.export_names(self.payload)
        self.assertGreaterEqual(len(names), 100,
                                "this exit declares only %d names: the set is not built from the export"
                                % len(names))
        #   这一份出口（不走窗口的那个程序）报的那些层：模块名与它的两条模块入口、四条异常名、
        #   算子名、参数名（带与不带那两个横线）、闭集取值名、控制端口那几个请求名与那几格名字。
        for wanted in ("state", "set_preview", "reset_physics", "evidence", "appearance", "bake",
                       "mmdm", "execute_operator", "invoke_operator", "ContextRefusedError",
                       "preview", "--preview", "export", "widgets", "phases", "kill", "status",
                       "protocol", "max_clients", "poll_interval_ms"):
            self.assertIn(wanted, names,
                          "%r is a name this exit declares and the set missed it" % wanted)
        for other in ("PATH", "mmdm-mcp", "mmdm.exe", "MikuMikuDream.exe", "--help", "--api-json",
                      "./PYTHON-API.md"):
            self.assertNotIn(other, names,
                             "%r is not a name the exit declares: a program name, a path or an"
                             " environment variable must not be pulled into the set" % other)

    def test_the_three_arms_are_silent_when_nothing_moves(self):
        """正控：三份散文源都不动时，那几条判据与三个公开入口一条都不响。"""
        for label, name, lines, sections, headers in self.sources:
            with self.subTest(source=name):
                self.assertEqual(prose_forms.skeleton_problems(sections, lines, label), [])
                self.assertEqual(prose_forms.prose_fence_problems(lines, label), [])
                self.assertEqual(prose_forms.prose_number_problems(lines, label), [])
                self.assertEqual(prose_forms.prose_table_problems(lines, label, headers), [])
                self.assertEqual(prose_forms.prose_name_problems(lines, self.payload, label), [])
                self.assertEqual(prose_forms.inline_problems(lines, self.payload, label), [])
        #   控制组：这一份散文源真的有行内 marker（不是"没有 marker 所以判据没话说"）。
        markers = sum(1 for line in self.prose["skill"]
                      if prose_forms.MARKER_SPAN.search(line))
        self.assertGreaterEqual(markers, 5, "only %d lines of the skill prose carry a marker" % markers)
        self.assertEqual(api_doc.api_doc_problems(self.payload, self.rendered["api-doc"]), [])
        self.assertEqual(skill_doc.skill_doc_problems(self.payload, self.rendered["api-doc"],
                                                      self.rendered["skill"]), [])
        self.assertEqual(control_port_doc.control_port_doc_problems(self.payload,
                                                                    self.rendered["control-port"]), [])

    # ---- 三份散文源各自的形态读数 ----

    def test_every_prose_source_has_the_skeleton_its_renderer_pins(self):
        for label, name, lines, sections, headers in self.sources:
            with self.subTest(source=name):
                groups = [line for line in lines if line.startswith(prose_forms.GROUP_PREFIX)]
                self.assertEqual(groups, list(sections),
                                 "%s: the prose source's sections are not the ones its renderer pins"
                                 % name)
                self.assertGreaterEqual(len(groups), 2,
                                        "%s has fewer than two sections: this criterion scans almost"
                                        " nothing" % name)

    def test_no_prose_source_carries_a_number_outside_a_marker(self):
        for label, name, lines, sections, headers in self.sources:
            with self.subTest(source=name):
                self.assertEqual(prose_forms.prose_number_problems(lines, label), [],
                                 "%s carries a handwritten number" % name)
                self.assertTrue(prose_forms.DIGITS.search(self.rendered[label]),
                                "%s shows no number at all: this arm would spin on nothing" % label)
        #   围栏块那条例外真的是在干活：那份 API 文档的散文源**有**数字，而每一个都在围栏块里。
        mask = prose_forms.fenced_lines(self.prose["api-doc"])
        digits = [number for number, line in enumerate(self.prose["api-doc"], 1)
                  if prose_forms.DIGITS.search(line)]
        self.assertTrue(digits, "the api-doc prose carries no digit at all, not even in its example")
        self.assertEqual([number for number in digits if not mask[number - 1]], [],
                         "a digit sits outside the fenced block: the exemption has grown past it")

    def test_no_prose_source_carries_a_table_row(self):
        for label, name, lines, sections, headers in self.sources:
            with self.subTest(source=name):
                self.assertEqual(prose_forms.prose_table_problems(lines, label, headers), [],
                                 "%s carries a table row" % name)
        #   控制组：那三份文档自己是有表的（表格只住在那里），否则上一条是空转。
        self.assertIn(api_doc.API_DOC_PARAM_HEADER, self.rendered["api-doc"])
        self.assertTrue(control_port_doc.table_by_header(self.rendered["control-port"],
                                                         control_port_doc.FIELD_TABLE_HEADER),
                        "the control-port document shows no field table at all")

    def test_no_prose_source_names_an_export_name_in_backticks(self):
        for label, name, lines, sections, headers in self.sources:
            with self.subTest(source=name):
                self.assertEqual(prose_forms.prose_name_problems(lines, self.payload, label), [],
                                 "%s names something the exit declares" % name)
        #   控制组：那些名字真的在渲染出来的那一份里（行内注入回填的），所以"散文里没有"不是
        #   "文档里也没有"。
        for shown in ("`--preview`", "`export`", "`set_preview`", "`reset_physics`",
                      "`widgets`", "`phases`", "`mmdm.invoke_operator('evidence')`",
                      "`mmdm.invoke_operator('appearance')`"):
            self.assertIn(shown, self.rendered["skill"],
                          "the rendered skill does not show %s: the inline injection lost it" % shown)

    def test_no_marker_reaches_a_rendered_document(self):
        for label, text in sorted(self.rendered.items()):
            with self.subTest(text=label):
                self.assertIsNone(prose_forms.MARKER_SPAN.search(text),
                                  "a marker reached the rendered %s: it was not expanded" % label)

    # ---- 行内注入那一处：口径、边界、以及那个数真的来自出口 ----

    def test_an_inline_marker_comes_back_as_the_export_s_own_spelling(self):
        expand = lambda text: prose_forms.expand_inline(self.payload, text)   # noqa: E731
        self.assertEqual(expand("the operator `{{operator:set_preview}}` and `{{parameter:preview}}`"),
                         "the operator `set_preview` and `--preview`")
        self.assertEqual(expand("`{{module:mmdm}}.{{module_entry:invoke_operator}}('{{operator:evidence}}')`"),
                         "`mmdm.invoke_operator('evidence')`")
        self.assertEqual(expand("the port's own `{{op:widgets}}` and `{{value:export}}`"),
                         "the port's own `widgets` and `export`")
        self.assertEqual(expand("exit code {{exit_code:NoInvoke}}"),
                         "exit code %s" % self.exit_code_of("NoInvoke"))

    def test_the_exit_code_that_sentence_names_is_rendered_out_of_the_export(self):
        """那句人话里那个码今天是**行内注入**回填的：散文源里一个数字都没有。"""
        line = next((line for line in self.prose["api-doc"] if "exit code" in line), None)
        self.assertIsNotNone(line, "the api-doc prose no longer carries that sentence at all")
        self.assertIn("{{exit_code:", line,
                      "the sentence that names an exit code carries no injection: %r" % line)
        self.assertEqual(prose_forms.DIGITS.findall(line), [],
                         "that line still writes the code as a digit: %r" % line)
        self.assertIn("exit code " + self.exit_code_of("NoInvoke"), self.rendered["api-doc"])

    def test_a_marker_that_renders_a_number_must_be_reported_by_the_export(self):
        """回填一个**数**的那个类：出口不报那个键就抛并点名它 —— 散文里一个数字都不许有，写不出它。"""
        with self.assertRaises(ValueError) as raised:
            prose_forms.expand_inline(self.payload, "exit code {{exit_code:NoSuchOutcome}}")
        self.assertIn("NoSuchOutcome", str(raised.exception))
        self.assertIn("exit_code", str(raised.exception))

    def test_a_marker_whose_key_the_export_does_not_report_is_red_and_names_the_key(self):
        """回填一个**名字**的那个类：出口不报那个键时渲染回填散文写的那一个（那句话照样读得通），

        判据把"这份文本里写着一个这个二进制没有的名字"判红并点名那一行与那个键 —— 渲染那一步不抛，
        因为要判的正是"那份文本里写着什么"（把那一份拿去看的人读到的就是那个名字）。
        """
        for marker, wanted in (("{{operator:no_such_operator}}", "no_such_operator"),
                               ("{{parameter:no_such_parameter}}", "no_such_parameter"),
                               ("{{value:no_such_value}}", "no_such_value"),
                               ("{{module:no_such_module}}", "no_such_module"),
                               ("{{op:no_such_request}}", "no_such_request")):
            with self.subTest(marker=marker):
                self.assertEqual(prose_forms.expand_inline(self.payload, marker), wanted,
                                 "the rendered sentence lost the name the prose wrote")
                prose = ["## A", "a line with " + marker + " in it"]
                problems = prose_forms.inline_problems(prose, self.payload, "x")
                self.assertEqual(len(problems), 1, "%r: %r" % (marker, problems))
                self.assertIn("x-prose-marker", problems[0])
                self.assertIn("line 2 of the prose source", problems[0])
                self.assertIn(wanted, problems[0],
                              "the red has to name the key: %s" % problems[0])
        #   同一件事在真出口上：把出口改名之后，三份文本里仍然写着散文写的那个名字，而这一条点名它。
        renamed = json.loads(json.dumps(self.payload))
        for entry in renamed["operators"]:
            if entry.get("name") == "set_preview":
                entry["name"] = "set_preview_renamed"
        skill = skill_doc.skill_doc_text(renamed, api_doc.api_doc_text(renamed))
        self.assertIn("`set_preview`", skill,
                      "the rendered skill lost the name the prose wrote: this arm judges nothing")
        problems = skill_doc.skill_doc_problems(renamed, api_doc.api_doc_text(renamed), skill)
        joined = chr(10).join(problems)
        self.assertIn("skill-prose-marker", joined, joined)
        self.assertIn("set_preview", joined, joined)

    def test_a_kind_the_renderer_does_not_know_is_named(self):
        with self.assertRaises(ValueError) as raised:
            prose_forms.expand_inline(self.payload, "{{operator_kind:state}}")
        self.assertIn("operator_kind", str(raised.exception),
                      "an unknown kind has to be named: %s" % raised.exception)
        #   判据那一侧读到同一个形状是一条**点名的判词**（不是抛）：谁在散文里写一个渲染器不认识的类，
        #   判词要说清那一行与它认识的类。
        problems = prose_forms.inline_problems(["## A", "a {{operator_kind:state}} marker"],
                                               self.payload, "x")
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("x-prose-marker", problems[0])
        self.assertIn("operator_kind", problems[0])
        self.assertIn("it knows:", problems[0],
                      "the red has to say which kinds it does know: %s" % problems[0])

    def test_the_block_shape_has_to_stand_on_a_line_of_its_own(self):
        with self.assertRaises(ValueError) as raised:
            prose_forms.expand_inline(self.payload, "a line with {{kill}} in the middle")
        self.assertIn("{{kill}}", str(raised.exception))
        self.assertEqual(prose_forms.expand_inline(self.payload, "{{kill}}"), "{{kill}}",
                         "a block marker alone on a line belongs to the renderer's own family")

    def test_the_exemption_covers_the_fenced_block_and_not_the_prose_line(self):
        """围栏块里那段示例真的会被跑（判据把它的每一行原样喂给程序），所以里面的数字与名字不判；
        同一行搬到**散文行**上照样红（那两条反证就在下面几条里）。

        把围栏块关不上的那种写法也判红：不判的话，文件剩下的每一行都会被划进这条例外里。
        """
        prose = list(self.prose["api-doc"])
        inside = prose_forms.fenced_lines(prose).index(True)
        prose.insert(inside, "# a comment inside the example: `state`, 5000")
        self.assertEqual(prose_forms.prose_name_problems(prose, self.payload, "api-doc"), [])
        self.assertEqual(prose_forms.prose_number_problems(prose, "api-doc"), [])
        balanced = ["## A", "a prose line", prose_forms.FENCE, "code 6000", prose_forms.FENCE,
                    "a prose line with 7000"]
        self.assertEqual(prose_forms.prose_fence_problems(balanced, "x"), [])
        numbers = prose_forms.prose_number_problems(balanced, "x")
        self.assertEqual(len(numbers), 1, "only the digit outside the block is a hit: %r" % numbers)
        self.assertIn("7000", numbers[0])
        unclosed = balanced[:2] + [prose_forms.FENCE, "code 6000", "a prose line with 7000"]
        self.assertIn("x-prose-fence", chr(10).join(prose_forms.prose_fence_problems(unclosed, "x")))
        self.assertEqual(prose_forms.prose_number_problems(unclosed, "x"), [],
                         "with the block left open the rest of the file is exempt from that criterion:"
                         " that is exactly what the fence criterion refuses")

    # ---- 反证：往散文行里手写一个名字 / 一个数字、或者把一节挪走 ----

    def test_a_name_written_into_a_prose_line_turns_it_red_and_names_the_line_and_the_name(self):
        prose = list(self.prose["api-doc"])
        prose.insert(1, "The operator `state` answers with the session's state right now.")
        problems = api_doc.api_doc_problems(self.payload, api_doc.api_doc_text(self.payload, prose),
                                            prose)
        joined = chr(10).join(problems)
        self.assertTrue(problems, "a name written into the prose is still green => the exit is not the"
                                  " only source of the names")
        self.assertIn("api-doc-prose-name", joined, joined)
        self.assertIn("state", joined, "when it goes red it has to name that name: %s" % joined)
        self.assertIn("line 2 of the prose source", joined,
                      "when it goes red it has to name that line: %s" % joined)

    def test_a_name_written_into_the_skill_prose_turns_that_arm_red_too(self):
        prose = list(self.prose["skill"])
        prose.insert(1, "The operator `state` answers with the session's state right now.")
        text = skill_doc.skill_doc_text(self.payload, self.doc, prose)
        problems = skill_doc.skill_doc_problems(self.payload, self.doc, text, prose)
        joined = chr(10).join(problems)
        self.assertIn("skill-prose-name", joined, joined)
        self.assertIn("line 2 of the prose source", joined, joined)

    def test_a_number_written_into_a_prose_line_turns_it_red_and_names_it(self):
        prose = list(self.prose["api-doc"])
        prose.insert(1, "This front end gives that answer 5000 milliseconds.")
        problems = api_doc.api_doc_problems(self.payload, api_doc.api_doc_text(self.payload, prose),
                                            prose)
        joined = chr(10).join(problems)
        self.assertTrue(problems, "a number written into the prose is still green => the exit is not"
                                  " the only source of the numbers")
        self.assertIn("api-doc-prose-number", joined, joined)
        self.assertIn("5000", joined, "when it goes red it has to name that number: %s" % joined)
        self.assertIn("line 2 of the prose source", joined, joined)

    def test_moving_a_section_in_a_prose_source_turns_the_skeleton_red(self):
        #   挑那两节挪：它们都在界面层那一对标记行之后，所以这一次注入挪的只是**顺序**
        #   （拿前面那两节来挪会把那一对拆散，渲染那一步先抛 —— 判的就不是骨架那一条了）。
        prose = list(self.prose["api-doc"])
        first = prose.index(api_doc.API_DOC_SECTIONS[2])
        second = prose.index(api_doc.API_DOC_SECTIONS[3])
        moved = prose[:first] + prose[second:] + prose[first:second]
        problems = api_doc.api_doc_problems(self.payload, api_doc.api_doc_text(self.payload, moved),
                                            moved)
        self.assertIn("api-doc-skeleton", chr(10).join(problems),
                      "the skeleton moved and the criterion is still green => that order is judged by"
                      " nothing")
        skill_prose = list(self.prose["skill"])
        start = skill_prose.index(skill_doc.SKILL_SECTIONS[0])
        stop = skill_prose.index(skill_doc.SKILL_SECTIONS[1])
        swapped = skill_prose[:start] + skill_prose[stop:] + skill_prose[start:stop]
        skill_problems = skill_doc.skill_doc_problems(
            self.payload, self.doc,
            skill_doc.skill_doc_text(self.payload, self.doc, swapped), swapped)
        self.assertIn("skill-skeleton", chr(10).join(skill_problems))



if __name__ == "__main__":
    unittest.main(verbosity=2)
