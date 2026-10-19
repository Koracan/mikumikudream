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

from api_json_support import (DELETED_DOC_GROUP,
                          ROOT,
                          api_exit)

def skill_text_of(payload):
    return skill_doc.skill_doc_text(payload, api_doc.api_doc_text(payload))



class TheSkillDocumentTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _proc, cls.payload = api_exit()
        cls.doc = api_doc.api_doc_text(cls.payload)
        cls.text = skill_text_of(cls.payload)

    def test_the_readings_are_not_empty(self):
        sections = skill_doc.doc_sections(self.doc)
        self.assertGreaterEqual(len(sections), 8,
                                "only %d sections were read out of the document: this criterion is scanning an empty thing"
                                % len(sections))
        self.assertTrue(api_doc.visible_operators(self.payload), "that export point reports no visible operator")
        pointers = skill_doc.skill_pointers(self.text)
        self.assertGreaterEqual(len(pointers), 8,
                                "only %d pointers were read out of the skill: this criterion is scanning an empty thing"
                                % len(pointers))

    def test_the_skill_and_the_export_agree_both_ways(self):
        self.assertEqual(skill_doc.skill_doc_problems(self.payload, self.doc, self.text), [],
                         "the skill and the export of the same binary are not reconciled")

    def test_every_pointer_lands_on_the_heading_of_the_section_it_names(self):
        doc_lines = self.doc.splitlines()
        pointers = skill_doc.skill_pointers(self.text)
        sections = skill_doc.doc_sections(self.doc)
        self.assertEqual([heading for heading, _start, _end, _summary in pointers],
                         [heading for heading, _start, _end in sections],
                         "the skill names another set of sections (or another order) than the document has")
        for heading, start, end, _summary in pointers:
            landed = doc_lines[start - 1] if 1 <= start <= len(doc_lines) else "(past the end of the document)"
            self.assertEqual(landed, heading,
                             "the first line of the range the skill gives for %r is not that section's heading: %r"
                             % (heading, landed))
            self.assertLessEqual(start, end, "the skill gives %r an empty or inverted range %d-%d" % (heading, start, end))

    def test_the_names_it_shows_are_the_ones_the_export_reports(self):
        shown = {heading for heading, _start, _end, _summary in skill_doc.skill_pointers(self.text)}
        self.assertEqual(shown, set(skill_doc.export_sections(self.payload)),
                         "the names in the skill are not the sections that export renders (both directions matter)")

    def pointers_with_their_groups(self):
        sections = skill_doc.doc_sections(self.doc)
        groups = skill_doc.doc_section_groups(self.doc)
        pointers = skill_doc.skill_pointers(self.text)
        self.assertEqual([heading for heading, _start, _end, _summary in pointers],
                         [heading for heading, _start, _end in sections],
                         "the pointers and the sections of the document are not the same list (or order)")
        return list(zip(pointers, groups))

    def test_every_operator_pointer_carries_the_summary_the_document_shows(self):
        shown = api_doc.api_doc_sections(self.doc)
        wanted = {str(entry.get("name", "")) for entry in api_doc.visible_operators(self.payload)}
        self.assertTrue(wanted, "that export point reports no visible operator: this criterion would spin on nothing")
        checked = []
        for (heading, _start, _end, summary), group in self.pointers_with_their_groups():
            if group != api_doc.API_DOC_OPERATORS_HEADING:
                continue
            if not heading.startswith(api_doc.API_DOC_SECTION_PREFIX):
                continue
            name = heading[len(api_doc.API_DOC_SECTION_PREFIX):]
            if name not in wanted:
                continue
            self.assertIn(name, shown, "the document has no section for the operator %s" % name)
            self.assertEqual(summary, shown[name]["summary"],
                             "the skill says %s is %r and the document itself shows %r"
                             % (heading, summary, shown[name]["summary"]))
            checked.append(name)
        self.assertEqual(sorted(checked), sorted(wanted),
                         "this criterion has to check one summary per visible operator (checked %r)" % sorted(checked))

    def test_the_skill_points_at_no_deleted_session_section(self):
        groups = skill_doc.doc_section_groups(self.doc)
        self.assertTrue(groups, "the document has no group at all => this criterion would spin on nothing")
        self.assertNotIn(DELETED_DOC_GROUP, groups,
                         "the document still carries the %r group: %r" % (DELETED_DOC_GROUP, groups))
        self.assertNotIn(DELETED_DOC_GROUP, self.text,
                         "the skill points at the %r group the document does not have" % DELETED_DOC_GROUP)

    def test_it_carries_no_second_table(self):
        for number, line in enumerate(self.text.splitlines(), 1):
            self.assertFalse(line.strip().startswith("|"),
                             "line %d of the skill is a table row: the operator table lives in the document"
                             % number)
        for header in api_doc.TABLE_HEADERS:
            self.assertNotIn(header, self.text, "the skill repeats the table header %r" % header)

    def test_the_header_a_harness_shows_is_there(self):
        name, description = skill_doc.skill_header(self.text)
        self.assertTrue(name.strip(),
                        "the skill carries no name in its frontmatter (that is the name a harness directory shows)")
        self.assertTrue(description.strip(),
                        "the skill carries no description in its frontmatter (that is the sentence a harness directory shows)")

    def test_rendering_twice_gives_the_same_bytes(self):
        self.assertEqual(self.text, skill_text_of(self.payload),
                         "rendering the same export twice does not give the same bytes => the package cannot be byte-for-byte reproducible")

    def test_no_machine_path_and_no_date_in_the_skill(self):
        needles = common.machine_path_needles()
        self.assertTrue(needles, "the needles are empty => this criterion spins on nothing")
        hits = [needle for needle in needles if needle in self.text]
        self.assertEqual(hits, [], "an absolute path of the build machine showed up in the skill: %r" % hits)
        dates = re.findall(r"[0-9]{4}-[0-9]{2}-[0-9]{2}|\b[0-9]{2}:[0-9]{2}:[0-9]{2}\b", self.text)
        self.assertEqual(dates, [], "a date / time of day showed up in the skill (no generation time is allowed): %r" % dates)

    def test_the_line_endings_are_lf_only(self):
        self.assertNotIn("\r", self.text, "the skill holds a CR: the line endings have to stay LF (ADR-0016)")

    def test_the_prose_source_sits_under_a_deterministic_line_ending_rule(self):
        proc = subprocess.run(["git", "-C", ROOT, "check-attr", "text", "eol", "--", skill_doc.PROSE_PATH],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertEqual(proc.returncode, 0,
                         "git check-attr cannot say anything about %s: %s"
                         % (skill_doc.PROSE_NAME, (proc.stderr or proc.stdout).strip()))
        table = {}
        for line in proc.stdout.splitlines():
            if not line.strip():
                continue
            _path, attribute, value = line.rsplit(":", 2)
            table[attribute.strip()] = value.strip()
        self.assertEqual(table.get("text"), "set",
                         "%s has no certain line-ending rule (text=%s): without one its bytes vary with core.autocrlf"
                         % (skill_doc.PROSE_NAME, table.get("text")))
        self.assertEqual(table.get("eol"), "lf",
                         "%s has text but no eol (text=%s eol=%s): that is still platform dependent"
                         % (skill_doc.PROSE_NAME, table.get("text"), table.get("eol")))
        with open(skill_doc.PROSE_PATH, "rb") as handle:
            raw = handle.read()
        self.assertNotIn(b"\r", raw,
                         "the prose source holds a CR: the rule says LF and the file on disk has to agree")




class TheSkillPointerCounterProofTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _proc, cls.payload = api_exit()
        cls.doc = api_doc.api_doc_text(cls.payload)
        cls.text = skill_text_of(cls.payload)
        cls.sections = skill_doc.doc_sections(cls.doc)

    def problems(self, doc=None, text=None):
        return skill_doc.skill_doc_problems(self.payload,
                                            self.doc if doc is None else doc,
                                            self.text if text is None else text)

    def one_pointer_name(self):
        counts = {}
        for heading, _start, _end in self.sections:
            counts[heading] = counts.get(heading, 0) + 1
        for heading, _start, _end in reversed(self.sections):
            if counts[heading] == 1:
                return heading
        self.fail("every section name appears twice: this counter-proof cannot name one single pointer")

    def test_the_control_arm_is_silent(self):
        self.assertEqual(self.problems(), [])

    def test_inserting_one_line_into_the_document_shifts_every_range_and_turns_it_red(self):
        lines = self.doc.splitlines()
        shifted = "\n".join(lines[:1] + ["a line that was not there when the skill was rendered"] + lines[1:]) + "\n"
        problems = self.problems(doc=shifted)
        self.assertTrue(problems,
                        "the document grew a line, so every range shifted by one, and the pointer criterion is still green")
        joined = "\n".join(problems)
        self.assertIn("skill-pointer-landing", joined)
        victim = self.sections[-1]
        self.assertIn("the skill says %r starts on line %d" % (victim[0], victim[1]), joined,
                      "when it goes red it has to name that pointer (the section and the line it claims): %s" % joined)

    def test_moving_one_section_away_turns_it_red_and_names_that_section(self):
        start = self.doc.index(api_doc.API_DOC_SECTION_PREFIX + "bake")
        end = self.doc.index(api_doc.API_DOC_SECTION_PREFIX, start + 10)
        problems = self.problems(doc=self.doc[:start] + self.doc[end:])
        self.assertTrue(problems, "a section was moved out of the document and the pointer criterion is still green")
        joined = "\n".join(problems)
        self.assertIn("skill-pointer-section", joined)
        self.assertIn(api_doc.API_DOC_SECTION_PREFIX + "bake", joined,
                      "when it goes red it has to name that section: %s" % joined)

    def test_a_name_the_export_does_not_report_turns_it_red(self):
        text = self.text + "- `### fake_probe` -> %s:1-2, a sentence that export never reported\n" % skill_doc.SKILL_REFERENCE
        joined = "\n".join(self.problems(text=text))
        self.assertIn("skill-name-not-exported", joined)
        self.assertIn("fake_probe", joined, "when it goes red it has to name that name: %s" % joined)

    def test_dropping_one_name_from_the_skill_turns_it_red_and_names_it(self):
        victim = self.one_pointer_name()
        kept = [line for line in self.text.splitlines()
                if not line.startswith(skill_doc.SKILL_POINTER_PREFIX + victim)]
        self.assertEqual(len(kept), len(self.text.splitlines()) - 1,
                         "this injection did not drop a single line => it judges nothing")
        joined = "\n".join(self.problems(text="\n".join(kept) + "\n"))
        self.assertIn("skill-name-missing", joined)
        self.assertIn(victim, joined, "when it goes red it has to name that name: %s" % joined)

    def test_a_table_in_the_skill_turns_it_red(self):
        joined = "\n".join(self.problems(text=self.text + "| --model | yes | yes | some help |\n"))
        self.assertIn("skill-table", joined)

    def test_a_line_that_looks_like_a_pointer_but_is_not_turns_it_red(self):
        joined = "\n".join(self.problems(text=self.text + "- `### bake` -> %s 97-120, a sentence\n"
                                       % skill_doc.SKILL_REFERENCE))
        self.assertIn("skill-pointer-shape", joined)

    def test_changing_one_summary_in_the_skill_turns_it_red_and_names_that_section(self):
        victim = self.one_pointer_name()
        found = [item for item in skill_doc.skill_pointers(self.text) if item[0] == victim]
        self.assertEqual(len(found), 1, "the skill has no single pointer for %r: %r" % (victim, found))
        heading, start, end, summary = found[0]
        old_line = (skill_doc.SKILL_POINTER_PREFIX + heading + skill_doc.SKILL_POINTER_MIDDLE
                    + "%d-%d" % (start, end) + skill_doc.SKILL_POINTER_SUMMARY_SEP + summary)
        new_line = (skill_doc.SKILL_POINTER_PREFIX + heading + skill_doc.SKILL_POINTER_MIDDLE
                    + "%d-%d" % (start, end) + skill_doc.SKILL_POINTER_SUMMARY_SEP
                    + "a sentence the document does not show")
        self.assertIn(old_line, self.text, "that pointer line is not where this counter-proof thinks it is")
        joined = "\n".join(self.problems(text=self.text.replace(old_line, new_line)))
        self.assertIn("skill-summary-drift", joined,
                      "a changed summary in the skill and the criterion is still green: %s" % joined)
        self.assertIn(victim, joined, "when it goes red it has to name that section: %s" % joined)
        self.assertNotIn("skill-pointer-landing", joined,
                         "the summary counter-proof moved the range, so it judges another thing: %s" % joined)



if __name__ == "__main__":
    unittest.main(verbosity=2)
