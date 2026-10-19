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
from test_27_invalid_params_exit_code import help_param_table  # noqa: E402
from test_83_operator_declarations import run_unit  # noqa: E402

import tmp_root

from api_json_support import (api_exit,
                          api_exit)

class TheThreeProseSourcesCarryNoNamesAndNoNumbersTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _proc, cls.payload = api_exit()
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
        for entry in self.payload["exit_codes"]:
            if outcome in [part.strip() for part in entry["outcomes"].split("|")]:
                return str(entry["code"])
        self.fail("this exit reports no outcome named %r: this arm would spin on nothing" % outcome)


    def test_the_name_set_is_built_out_of_the_export(self):
        names = prose_forms.export_names(self.payload)
        self.assertGreaterEqual(len(names), 100,
                                "this exit declares only %d names: the set is not built from the export"
                                % len(names))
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
        for label, name, lines, sections, headers in self.sources:
            with self.subTest(source=name):
                self.assertEqual(prose_forms.skeleton_problems(sections, lines, label), [])
                self.assertEqual(prose_forms.prose_fence_problems(lines, label), [])
                self.assertEqual(prose_forms.prose_number_problems(lines, label), [])
                self.assertEqual(prose_forms.prose_table_problems(lines, label, headers), [])
                self.assertEqual(prose_forms.prose_name_problems(lines, self.payload, label), [])
                self.assertEqual(prose_forms.inline_problems(lines, self.payload, label), [])
        markers = sum(1 for line in self.prose["skill"]
                      if prose_forms.MARKER_SPAN.search(line))
        self.assertGreaterEqual(markers, 5, "only %d lines of the skill prose carry a marker" % markers)
        self.assertEqual(api_doc.api_doc_problems(self.payload, self.rendered["api-doc"]), [])
        self.assertEqual(skill_doc.skill_doc_problems(self.payload, self.rendered["api-doc"],
                                                      self.rendered["skill"]), [])
        self.assertEqual(control_port_doc.control_port_doc_problems(self.payload,
                                                                    self.rendered["control-port"]), [])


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
        self.assertIn(api_doc.API_DOC_PARAM_HEADER, self.rendered["api-doc"])
        self.assertTrue(control_port_doc.table_by_header(self.rendered["control-port"],
                                                         control_port_doc.FIELD_TABLE_HEADER),
                        "the control-port document shows no field table at all")

    def test_no_prose_source_names_an_export_name_in_backticks(self):
        for label, name, lines, sections, headers in self.sources:
            with self.subTest(source=name):
                self.assertEqual(prose_forms.prose_name_problems(lines, self.payload, label), [],
                                 "%s names something the exit declares" % name)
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
        line = next((line for line in self.prose["api-doc"] if "exit code" in line), None)
        self.assertIsNotNone(line, "the api-doc prose no longer carries that sentence at all")
        self.assertIn("{{exit_code:", line,
                      "the sentence that names an exit code carries no injection: %r" % line)
        self.assertEqual(prose_forms.DIGITS.findall(line), [],
                         "that line still writes the code as a digit: %r" % line)
        self.assertIn("exit code " + self.exit_code_of("NoInvoke"), self.rendered["api-doc"])

    def test_a_marker_that_renders_a_number_must_be_reported_by_the_export(self):
        with self.assertRaises(ValueError) as raised:
            prose_forms.expand_inline(self.payload, "exit code {{exit_code:NoSuchOutcome}}")
        self.assertIn("NoSuchOutcome", str(raised.exception))
        self.assertIn("exit_code", str(raised.exception))

    def test_a_marker_whose_key_the_export_does_not_report_is_red_and_names_the_key(self):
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
        """围栏块里那段示例会被原样喂给程序跑，所以块里的数字与名字不判；关不上的围栏块要判红。"""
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
