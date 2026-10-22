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

from api_json_support import (ROOT,
                          TMP,
                          TOOLS,
                          api_exit,
                          control_port_problems)

class TheCatalogIsTheOnlyLanguageListTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.catalog = os.path.join(ROOT, common.I18N_CATALOG_REL.replace("/", os.sep))

    def fake_catalog(self, name, body):
        os.makedirs(TMP, exist_ok=True)
        path = os.path.join(TMP, name)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(body)
        return path

    def test_the_language_set_is_exactly_what_the_catalog_declares(self):
        self.assertTrue(os.path.isfile(self.catalog), "the language catalog is not there: %s" % self.catalog)
        languages = common.catalog_languages()
        self.assertEqual(languages, common.package_languages(),
                         "the language list the packer uses is not the one the catalog declares itself")
        self.assertGreaterEqual(len(languages), 2,
                                "only one language was read: that catalog carries every language (the user picks their own "
                                "region): %r" % (languages,))

    def test_every_data_row_of_the_real_catalog_has_the_three_declared_fields(self):
        with open(self.catalog, encoding="utf-8") as handle:
            rows = handle.read().split("\n")
        data = [(number, row) for number, row in enumerate(rows, 1)
                if row.strip() and not row.startswith("#")]
        self.assertGreaterEqual(len(data), 4, "only %d data rows were read: this criterion is scanning an empty file" % len(data))
        for number, row in data:
            self.assertEqual(len(row.split("\t")), 3,
                             "line %d is not three TAB separated fields: %r" % (number, row[:60]))

    def test_a_comment_line_is_not_mistaken_for_a_language(self):
        with open(self.catalog, encoding="utf-8") as handle:
            body = handle.read()
        noisy = "# 这一行是注释，不是一种语言\n" + body + "\n# 收尾也是一行注释\n"
        path = self.fake_catalog("with-comment.tsv", noisy)
        self.assertEqual(common.catalog_languages(path), common.catalog_languages(),
                         "after adding comment lines the language set that is read changed: the comments were taken for languages")
        real = set(common.catalog_languages())
        self.assertNotIn("这一行是注释", real, "a comment line was read as a language")

    def test_a_row_that_is_not_three_fields_is_red_and_names_the_line(self):
        path = self.fake_catalog("short-row.tsv", "action.quit\ten\n"
                                 + open(self.catalog, encoding="utf-8").read())
        with self.assertRaises(ValueError) as caught:
            common.catalog_languages(path)
        joined = str(caught.exception)
        self.assertIn("line 1", joined, joined)
        self.assertIn("2 TAB separated fields", joined, joined)

    def test_a_row_with_an_empty_language_is_red(self):
        path = self.fake_catalog("empty-lang.tsv", "action.quit\t\tQuit\n"
                                 + open(self.catalog, encoding="utf-8").read())
        with self.assertRaises(ValueError) as caught:
            common.catalog_languages(path)
        self.assertIn("line 1", str(caught.exception))

    def test_the_text_column_is_not_mistaken_for_a_language(self):
        real = set(common.catalog_languages())
        texts = set()
        with open(self.catalog, encoding="utf-8") as handle:
            for row in handle.read().split("\n"):
                if row.strip() and not row.startswith("#"):
                    texts.add(row.split("\t")[2])
        self.assertFalse(real & texts,
                         "the language set collides with the interface-text set: the wrong column was read (%r)" % sorted(real & texts)[:3])

    def test_a_missing_catalog_is_red_and_names_the_path(self):
        missing = os.path.join(TMP, "no-such-catalog.tsv")
        with self.assertRaises(ValueError) as caught:
            common.catalog_languages(missing)
        joined = str(caught.exception)
        self.assertIn(missing, joined, "when it goes red it has to name which one is missing: %s" % joined)
        self.assertIn(common.I18N_CATALOG_REL, joined,
                      "when it goes red it also has to say where in the repository that catalog lives: %s" % joined)

    def test_there_is_no_second_language_list_left_in_tools(self):
        self.assertFalse(hasattr(common, "PRODUCT_UI_LANGUAGE"),
                         "portable_common still keeps the fallback to a single interface language: the catalog is the only source")
        hits = []
        for name in sorted(os.listdir(TOOLS)):
            if name.endswith(".py"):
                with open(os.path.join(TOOLS, name), encoding="utf-8", errors="replace") as handle:
                    if "PRODUCT_UI_LANGUAGE" in handle.read():
                        hits.append(name)
        self.assertEqual(hits, [], "there are still files reading that fallback constant: %s" % hits)


class TheRenderedDocumentTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _proc, cls.payload = api_exit()
        cls.text = api_doc.api_doc_text(cls.payload)

    def test_rendering_twice_gives_the_same_bytes(self):
        self.assertEqual(self.text, api_doc.api_doc_text(self.payload),
                         "rendering the same exit twice does not give the same bytes => the package cannot be byte-for-byte reproducible")

    def test_the_version_literal_appears_exactly_once(self):
        version = self.payload["version"]
        self.assertEqual(self.text.count(version), 1,
                         "the document holds %d version literals (only the one the exit reports is allowed)" % self.text.count(version))

    def test_no_machine_path_and_no_date_in_the_document(self):
        needles = common.machine_path_needles()
        self.assertTrue(needles, "the needles are empty => this criterion spins on nothing")
        hits = [needle for needle in needles if needle in self.text]
        self.assertEqual(hits, [], "an absolute path of the build machine showed up in the document: %r" % hits)
        dates = re.findall(r"[0-9]{4}-[0-9]{2}-[0-9]{2}|\b[0-9]{2}:[0-9]{2}:[0-9]{2}\b", self.text)
        self.assertEqual(dates, [], "a date / time of day showed up in the document (no generation time is allowed): %r" % dates)

    def test_the_line_endings_are_lf_only(self):
        self.assertNotIn("\r", self.text, "the document holds a CR: the line endings have to stay LF (ADR-0016)")

    def test_the_parameter_table_carries_the_values_column_beside_the_type_one(self):
        lines = self.text.splitlines()
        self.assertIn(api_doc.API_DOC_PARAM_HEADER, lines,
                      "the document holds no parameter table header of the pinned six cells: %r"
                      % api_doc.API_DOC_PARAM_HEADER)
        at = lines.index(api_doc.API_DOC_PARAM_HEADER)
        self.assertEqual(lines[at + 1], api_doc.API_DOC_PARAM_RULE,
                         "the rule under that header is not the six-cell one")
        cells = [cell.strip() for cell in api_doc.API_DOC_PARAM_HEADER.strip().strip("|").split("|")]
        self.assertEqual(cells, ["parameter", "required", "type", "values", "help", "ways"],
                         "the parameter table's cells are not those six in that order")

    def test_every_operator_section_says_which_ways_its_parameters_are_honoured_on(self):
        sections = api_doc.api_doc_sections(self.text)
        checked = 0
        for entry in api_doc.visible_operators(self.payload):
            section = sections[entry["name"]]
            self.assertEqual(section["ways"], api_doc.ways_cell(entry),
                             "%s: the document says its ways are %r and the exit declares %r"
                             % (entry["name"], section["ways"], api_doc.ways_cell(entry)))
            for param in entry.get("params") or []:
                self.assertEqual(section["params"][param["name"]][3], api_doc.ways_cell(param),
                                 "%s --%s: the document's ways cell is %r and the exit declares %r"
                                 % (entry["name"], param["name"],
                                    section["params"][param["name"]][3], api_doc.ways_cell(param)))
                checked += 1
        self.assertGreater(checked, 1, "the criterion checked %d parameter ways cell(s): it would not"
                                       " notice a missing one" % checked)

    def test_every_declared_closed_set_is_listed_name_by_name_in_that_order(self):
        sections = api_doc.api_doc_sections(self.text)
        checked = []
        for entry in api_doc.visible_operators(self.payload):
            for param in entry.get("params") or []:
                declared = api_doc.declared_values(param)
                if not declared:
                    continue
                cell = sections[entry["name"]]["params"][param["name"]][2]
                self.assertEqual(api_doc.values_cell_names(cell), declared,
                                 "%s --%s is documented with the values %r and the exit declares %r"
                                 % (entry["name"], param["name"], cell, declared))
                checked.append("%s --%s = %s" % (entry["name"], param["name"],
                                                 api_doc.API_DOC_VALUES_SEPARATOR.join(declared)))
        self.assertGreaterEqual(len(checked), 5,
                                "only %d parameters with a closed set were read: this criterion would"
                                " leave the column it judges unchecked" % len(checked))
        sentence = api_doc.open_values_sentence()
        shown = {section["params"][name][2]
                 for section in sections.values() for name in section["params"]}
        declared_cells = {api_doc.API_DOC_VALUES_SEPARATOR.join(declared) for declared in
                          [api_doc.declared_values(param)
                           for entry in api_doc.visible_operators(self.payload)
                           for param in entry.get("params") or []] if declared}
        self.assertEqual(sorted(shown - {sentence}), sorted(declared_cells),
                         "the values column carries cells that are neither a closed set this exit declares"
                         " nor the sentence the prose source holds (readings: %r)" % checked)

    def test_a_parameter_without_a_closed_set_holds_the_sentence_the_prose_source_holds(self):
        sentence = api_doc.open_values_sentence()
        self.assertTrue(sentence.strip(), "the prose source holds no sentence for that cell at all")
        sections = api_doc.api_doc_sections(self.text)
        switches, open_ones = [], []
        for entry in api_doc.visible_operators(self.payload):
            for param in entry.get("params") or []:
                if api_doc.declared_values(param):
                    continue
                open_ones.append("%s --%s" % (entry["name"], param["name"]))
                if str(param.get("type", "")) == "switch":
                    switches.append("%s --%s" % (entry["name"], param["name"]))
                cell = sections[entry["name"]]["params"][param["name"]][2]
                self.assertEqual(cell, sentence,
                                 "%s --%s is documented with the values %r, expected the sentence the prose"
                                 " source holds (%r) -- the renderer infers no values from a type"
                                 % (entry["name"], param["name"], cell, sentence))
        self.assertGreaterEqual(len(open_ones), 20,
                                "only %d parameters without a closed set were read: this criterion is"
                                " scanning almost nothing" % len(open_ones))
        self.assertGreaterEqual(len(switches), 5,
                                "only %d switch parameters were read: the type whose values must not be"
                                " inferred would have gone unchecked" % len(switches))

    def test_the_open_values_sentence_lives_in_exactly_one_place(self):
        sentence = api_doc.open_values_sentence()
        held = [line for line in api_doc.prose_lines()
                if api_doc.is_held(line) and api_doc.held_key(line) == api_doc.HELD_OPEN_VALUES_KEY]
        self.assertEqual(len(held), 1,
                         "the prose source holds %d lines under %r: %r"
                         % (len(held), api_doc.HELD_OPEN_VALUES_KEY, held))
        with open(os.path.splitext(api_doc.__file__)[0] + ".py", encoding="utf-8") as handle:
            source = handle.read()
        self.assertNotIn(sentence, source,
                         "the renderer carries a second copy of that sentence (it has to live in the prose"
                         " source, and be read from there)")
        self.assertGreaterEqual(self.text.count(sentence), 5,
                                "that sentence never reached the document: this criterion reads the wrong"
                                " thing")

    def test_the_document_and_the_exit_agree(self):
        self.assertEqual(api_doc.api_doc_problems(self.payload, self.text), [])



class TheControlPortDocumentTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _proc, cls.payload = api_exit()
        cls.block = cls.payload["control_port"]
        cls.text = control_port_doc.control_port_doc_text(cls.payload)

    def test_rendering_twice_gives_the_same_bytes(self):
        self.assertEqual(self.text, control_port_doc.control_port_doc_text(self.payload),
                         "rendering the same exit twice does not give the same bytes => the package cannot"
                         " be byte-for-byte reproducible")

    def test_the_line_endings_are_lf_only(self):
        self.assertNotIn("\r", self.text,
                         "the document holds a CR: the line endings have to stay LF (ADR-0016)")

    def test_no_machine_path_and_no_date_in_the_document(self):
        needles = common.machine_path_needles()
        self.assertTrue(needles, "the needles are empty => this criterion spins on nothing")
        hits = [needle for needle in needles if needle in self.text]
        self.assertEqual(hits, [], "an absolute path of the build machine showed up in the document: %r"
                         % hits)
        dates = re.findall(r"[0-9]{4}-[0-9]{2}-[0-9]{2}|\b[0-9]{2}:[0-9]{2}:[0-9]{2}\b", self.text)
        self.assertEqual(dates, [], "a date / time of day showed up in the document (no generation time is"
                         " allowed): %r" % dates)

    def test_the_exit_carries_what_this_document_is_rendered_from(self):
        problems = control_port_problems(self.payload)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertGreaterEqual(len(self.block["ops"]), 5,
                                "only %d ops were reported" % len(self.block["ops"]))
        self.assertTrue(self.block["protocol"], "the export reports no protocol at all")

    def test_it_has_the_ten_sections_in_the_pinned_order(self):
        headings = [line for line in self.text.splitlines()
                    if line.startswith(control_port_doc.GROUP_PREFIX)]
        self.assertEqual(len(headings), 10,
                         "the document has %d sections, the plan has ten: %r" % (len(headings), headings))
        self.assertEqual(headings, list(control_port_doc.DOC_SECTIONS),
                         "the document's sections are not the ten the renderer pins, in that order")
        prose = [line for line in control_port_doc.prose_lines()
                 if line.startswith(control_port_doc.GROUP_PREFIX)]
        self.assertEqual(prose, list(control_port_doc.DOC_SECTIONS),
                         "the prose source's skeleton is not those ten sections in that order (the"
                         " rendered document's skeleton is the prose's)")

    def test_the_five_ops_are_one_section_each_in_the_export_order(self):
        rows = self.block["ops"]
        sections = control_port_doc.op_sections(self.text)
        self.assertIsNotNone(sections, "the document has no request section at all")
        self.assertGreaterEqual(len(sections), 5, "only %d request sections: %r"
                                % (len(sections), [section["op"] for section in sections]))
        self.assertEqual([section["op"] for section in sections], [row["op"] for row in rows],
                         "the request sections are not the export's ops in the export's order")
        for section, row in zip(sections, rows):
            with self.subTest(op=row["op"]):
                self.assertEqual(section["summary"], row["summary"],
                                 "%s is documented with another sentence than the one the export carries"
                                 % row["op"])
                self.assertEqual(section["takes"], [str(item) for item in row["takes"]],
                                 "%s is documented as taking other request fields than the export declares"
                                 % row["op"])
                envelope = (control_port_doc.OP_ENVELOPE_CONTROL if row["control"]
                            else control_port_doc.OP_ENVELOPE_WINDOW)
                self.assertEqual(section["envelope"], envelope,
                                 "%s is documented with the other envelope" % row["op"])

    def test_the_protocol_shows_up_exactly_once(self):
        protocol = self.block["protocol"]
        self.assertEqual(self.text.count(protocol), 1,
                         "the protocol literal shows up %d times in the document (exactly the one the"
                         " export reports is allowed)" % self.text.count(protocol))

    def test_every_number_in_the_document_comes_from_the_export(self):
        export_numbers = set(control_port_doc.DIGITS.findall(json.dumps(self.payload)))
        document_numbers = set(control_port_doc.DIGITS.findall(self.text))
        self.assertTrue(export_numbers, "the export carries no number at all")
        self.assertTrue(document_numbers, "the document carries no number at all")
        for name, value in sorted(control_port_doc.control_port_numbers(self.payload).items()):
            with self.subTest(number=name):
                self.assertIn(value, document_numbers,
                              "%s = %r is not in the document at all" % (name, value))
        self.assertEqual(sorted(document_numbers - export_numbers), [],
                         "these numbers are in the document and in no part of the export: %r"
                         % sorted(document_numbers - export_numbers))

    def test_the_prose_source_carries_no_number_at_all(self):
        prose = control_port_doc.prose_lines()
        self.assertTrue(prose, "the prose source is empty")
        problems = control_port_doc.prose_number_problems(prose)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_every_table_in_the_document_is_read_back(self):
        for key in control_port_doc.FIELD_TABLE_KEYS:
            with self.subTest(table=key):
                self.assertTrue(control_port_doc.field_table(self.text, key),
                                "the document shows no row of %s at all" % key)
        self.assertTrue(control_port_doc.number_rows(self.text),
                        "the document shows no number at all")
        self.assertTrue(control_port_doc.exit_code_rows(self.text),
                        "the document shows no exit code at all")
        self.assertTrue(control_port_doc.table_by_header(
                            self.text, control_port_doc.CONTROL_OP_TABLE_HEADER),
                        "the document shows no control-class request at all")

    def test_the_document_and_the_exit_agree(self):
        problems = control_port_doc.control_port_doc_problems(self.payload, self.text)
        self.assertEqual(problems, [], "\n".join(problems))


class TheControlPortDocumentCounterProofTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _proc, cls.payload = api_exit()
        cls.text = control_port_doc.control_port_doc_text(cls.payload)

    def test_the_control_arm_is_silent(self):
        self.assertEqual(control_port_doc.control_port_doc_problems(self.payload, self.text), [])

    def test_dropping_an_op_from_the_export_turns_it_red_and_names_it(self):
        payload = copy.deepcopy(self.payload)
        victim = payload["control_port"]["ops"][0]["op"]
        payload["control_port"]["ops"] = [row for row in payload["control_port"]["ops"]
                                          if row["op"] != victim]
        problems = control_port_doc.control_port_doc_problems(payload, self.text)
        self.assertTrue(problems, "the export lost a request and the criterion is still green => it spins"
                                  " on nothing")
        joined = "\n".join(problems)
        self.assertIn(victim, joined, "when it goes red it has to name that request: %s" % joined)

    def test_dropping_a_field_from_the_export_turns_it_red_and_names_it(self):
        payload = copy.deepcopy(self.payload)
        table = payload["control_port"]["response_fields"]
        victim = table[0]["name"]
        payload["control_port"]["response_fields"] = [row for row in table if row["name"] != victim]
        problems = control_port_doc.control_port_doc_problems(payload, self.text)
        self.assertTrue(problems, "the export lost a response field and the criterion is still green")
        joined = "\n".join(problems)
        self.assertIn(victim, joined, "when it goes red it has to name that field: %s" % joined)

    def test_a_row_that_only_the_document_has_turns_it_red_and_names_it(self):
        text = self.text.replace(control_port_doc.FIELD_TABLE_RULE,
                                 control_port_doc.FIELD_TABLE_RULE
                                 + "\n| no_such_field | no | invented |", 1)
        self.assertNotEqual(text, self.text, "this injection changed no byte => it judges nothing")
        problems = control_port_doc.control_port_doc_problems(self.payload, text)
        self.assertTrue(problems, "a field the export does not declare showed up in the document and the"
                                  " criterion is still green")
        joined = "\n".join(problems)
        self.assertIn("no_such_field", joined, joined)

    def test_deleting_a_row_from_the_document_turns_it_red_and_names_it(self):
        victim = self.payload["control_port"]["response_fields"][0]["name"]
        lines = self.text.splitlines()
        index = next((number for number, line in enumerate(lines)
                      if line.startswith("| %s |" % victim)), None)
        self.assertIsNotNone(index, "the document has no row for %s at all" % victim)
        text = "\n".join(lines[:index] + lines[index + 1:]) + "\n"
        problems = control_port_doc.control_port_doc_problems(self.payload, text)
        self.assertTrue(problems, "a row the export declares was deleted from the document and the"
                                  " criterion is still green")
        joined = "\n".join(problems)
        self.assertIn(victim, joined, joined)

    def test_one_summary_drifting_turns_it_red_and_names_it(self):
        victim = self.payload["control_port"]["ops"][0]
        text = self.text.replace(victim["summary"], "a sentence nobody rendered", 1)
        self.assertNotEqual(text, self.text, "this injection changed no byte => it judges nothing")
        problems = control_port_doc.control_port_doc_problems(self.payload, text)
        self.assertTrue(problems, "one request's sentence drifted from the export and the criterion is"
                                  " still green")
        joined = "\n".join(problems)
        self.assertIn(victim["op"], joined, joined)
        self.assertIn("control-port-op-summary", joined, joined)

    def test_handing_a_number_into_the_prose_source_turns_it_red_and_names_it(self):
        prose = list(control_port_doc.prose_lines())
        prose.insert(1, "The wire thread polls its sockets every 5000 milliseconds.")
        text = control_port_doc.control_port_doc_text(self.payload, prose=prose)
        problems = control_port_doc.control_port_doc_problems(self.payload, text, prose=prose)
        self.assertTrue(problems, "a number written into the prose is still green => the export is not"
                                  " the only source of the numbers")
        joined = "\n".join(problems)
        self.assertIn("5000", joined, joined)
        self.assertIn("control-port-prose-number", joined, joined)

    def test_moving_a_section_in_the_prose_source_turns_it_red(self):
        prose = list(control_port_doc.prose_lines())
        first = prose.index(control_port_doc.DOC_SECTIONS[7])
        second = prose.index(control_port_doc.DOC_SECTIONS[8])
        swapped = prose[:first] + prose[second:] + prose[first:second]
        text = control_port_doc.control_port_doc_text(self.payload, prose=swapped)
        problems = control_port_doc.control_port_doc_problems(self.payload, text, prose=swapped)
        self.assertTrue(problems, "the skeleton moved and the criterion is still green => the ten"
                                  " sections' order is judged by nothing")
        self.assertIn("control-port-skeleton", "\n".join(problems))

    def test_a_second_protocol_literal_turns_it_red(self):
        text = self.text + self.payload["control_port"]["protocol"] + "\n"
        problems = control_port_doc.control_port_doc_problems(self.payload, text)
        self.assertTrue(problems, "the document holds a second protocol literal and the criterion is"
                                  " still green")
        self.assertIn("control-port-protocol", "\n".join(problems))

class CounterProofTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _proc, cls.payload = api_exit()
        cls.text = api_doc.api_doc_text(cls.payload)

    def test_a_fake_visible_operator_in_the_registry_turns_it_red_and_names_it(self):
        payload = copy.deepcopy(self.payload)
        payload["operators"].append({"name": "fake_probe", "summary": "a fake entry",
                                     "visible": True, "requires_context": False,
                                     "context_requirements": [], "writes_edit_data": False,
                                     "a_reading": False, "params": []})
        problems = api_doc.api_doc_problems(payload, self.text)
        self.assertTrue(problems, "the exit gained a visible operator and the criterion is still green => it spins on nothing")
        joined = "\n".join(problems)
        self.assertIn("fake_probe", joined, "when it goes red it has to name that operator: %s" % joined)
        self.assertIn("no section", joined, joined)
        self.assertEqual(api_doc.api_doc_problems(payload, api_doc.api_doc_text(payload)), [],
                         "rendering the same exit once turns it green => the red just now came from that old document, not from the criterion itself")

    def test_a_section_the_exit_does_not_report_turns_it_red(self):
        payload = copy.deepcopy(self.payload)
        payload["operators"] = [entry for entry in payload["operators"] if entry["name"] != "bake"]
        problems = api_doc.api_doc_problems(payload, self.text)
        self.assertTrue(problems, "the exit under-reports a visible operator and the criterion is still green")
        joined = "\n".join(problems)
        self.assertIn("bake", joined, "when it goes red it has to name the extra section: %s" % joined)

    def test_deleting_one_section_from_the_document_turns_it_red(self):
        text = self.text
        start = text.index(api_doc.API_DOC_SECTION_PREFIX + "bake")
        end = text.index(api_doc.API_DOC_SECTION_PREFIX, start + 10)
        problems = api_doc.api_doc_problems(self.payload, text[:start] + text[end:])
        self.assertTrue(problems, "deleting a section of the document and the criterion is still green")
        self.assertIn("bake", "\n".join(problems))

    def test_a_document_that_loses_an_entry_introduction_turns_it_red(self):
        text = self.text.replace("### execute_operator", "### execute_operator_renamed", 1)
        self.assertNotEqual(text, self.text,
                            "this injection did not change a single byte => it judges nothing")
        problems = api_doc.api_doc_problems(self.payload, text)
        joined = "\n".join(problems)
        self.assertIn("entry-note-missing", joined, joined)
        self.assertIn("execute_operator", joined, joined)
        self.assertIn("entry-note-extra", joined, joined)
        self.assertIn("execute_operator_renamed", joined, joined)

    def test_an_introduction_for_an_entry_the_exit_does_not_report_turns_it_red(self):
        prose = list(api_doc.prose_lines())
        where = prose.index(api_doc.API_DOC_SECTION_PREFIX + "execute_operator")
        prose.insert(where + 1, "<!-- skill/fake_entry: one sentence for an entry this exit does not"
                                " report -->")
        self.assertEqual(api_doc.api_doc_text(self.payload, prose),
                         api_doc.api_doc_text(self.payload),
                         "that stale row changed the document's bytes => this arm is not about"
                         " the table the criterion reads")
        problems = api_doc.api_doc_problems(self.payload, api_doc.api_doc_text(self.payload), prose)
        self.assertTrue(problems, "a stale row in the table is still green => that criterion spins on"
                                  " nothing")
        self.assertIn("fake_entry", "\n".join(problems))
        self.assertIn("entry-note-stale", "\n".join(problems))

    def test_one_parameter_flag_drifting_turns_it_red(self):
        text = self.text.replace("| --model | yes | text |", "| --model | no | text |", 1)
        self.assertNotEqual(text, self.text, "this injection did not change a single byte => it judges nothing")
        problems = api_doc.api_doc_problems(self.payload, text)
        self.assertTrue(problems, "one parameter flag was changed and the criterion is still green")
        joined = "\n".join(problems)
        self.assertIn("model", joined, joined)
        self.assertIn("param-drift", joined, joined)

    def test_one_parameter_ways_cell_drifting_turns_it_red_and_names_it(self):
        entry = next(entry for entry in api_doc.visible_operators(self.payload)
                     if any(param.get("ways") == ["execute", "invoke"] for param in entry.get("params") or []))
        param = next(param for param in entry["params"] if param.get("ways") == ["execute", "invoke"])
        cell = api_doc.ways_cell(param)
        # 按位置在那一节里找 --model：全局取第一条会改到别的算子的行上。
        lines = self.text.splitlines()
        at = lines.index(api_doc.API_DOC_SECTION_PREFIX + entry["name"])
        target = next(index for index in range(at + 1, len(lines))
                      if lines[index].startswith("| --%s |" % param["name"]))
        victim = lines[target]
        self.assertTrue(victim.endswith("| %s |" % cell), victim)
        lines[target] = victim[:-len("| %s |" % cell)] + "| execute |"
        text = "\n".join(lines) + "\n"
        self.assertNotEqual(text, self.text, "this injection did not change a single byte => it judges nothing")
        problems = api_doc.api_doc_problems(self.payload, text)
        self.assertTrue(problems, "one parameter ways cell was changed and the criterion is still green")
        joined = "\n".join(problems)
        self.assertIn("param-ways-drift", joined, joined)
        self.assertIn(param["name"], joined, joined)

    def test_one_operator_ways_line_drifting_turns_it_red_and_names_it(self):
        entry = next(entry for entry in api_doc.visible_operators(self.payload)
                     if entry.get("ways") == ["execute"])
        lines = self.text.splitlines()
        at = lines.index(api_doc.API_DOC_SECTION_PREFIX + entry["name"])
        target = next(index for index in range(at + 1, len(lines))
                      if lines[index].startswith(api_doc.API_DOC_WAYS_PREFIX))
        lines[target] = api_doc.API_DOC_WAYS_PREFIX + "invoke"
        text = "\n".join(lines) + "\n"
        self.assertNotEqual(text, self.text, "this injection did not change a single byte => it judges nothing")
        problems = api_doc.api_doc_problems(self.payload, text)
        self.assertTrue(problems, "one operator ways line was changed and the criterion is still green")
        joined = "\n".join(problems)
        self.assertIn("ways-drift", joined, joined)
        self.assertIn(entry["name"], joined, joined)

    def test_a_second_version_literal_turns_it_red(self):
        problems = api_doc.api_doc_problems(self.payload, self.text + self.payload["version"] + "\n")
        self.assertTrue(problems, "the document holds a second version literal and the criterion is still green")
        self.assertIn("version-literal", "\n".join(problems))


    def one_closed_set_parameter(self):
        for entry in api_doc.visible_operators(self.payload):
            for param in entry.get("params") or []:
                declared = api_doc.declared_values(param)
                if declared:
                    return entry["name"], param["name"], declared
        self.fail("this exit declares no closed set at all: the counter-evidence would spin on nothing")

    def test_the_control_arm_of_the_values_criterion_is_silent(self):
        self.assertEqual(api_doc.api_doc_problems(self.payload, self.text), [])

    def test_a_values_cell_that_lost_a_name_turns_it_red_and_names_it(self):
        name, param, declared = self.one_closed_set_parameter()
        expected = api_doc.API_DOC_VALUES_SEPARATOR.join(declared)
        self.assertIn(expected, self.text,
                      "the document does not show %s --%s as %r at all: this arm judges nothing"
                      % (name, param, expected))
        text = self.text.replace(expected, api_doc.API_DOC_VALUES_SEPARATOR.join(declared[:-1]), 1)
        self.assertNotEqual(text, self.text, "this injection changed no byte => it judges nothing")
        problems = api_doc.api_doc_problems(self.payload, text)
        joined = "\n".join(problems)
        self.assertTrue(problems, "a name of that closed set was dropped from the document and the"
                                  " criterion is still green => it spins on nothing")
        self.assertIn("param-values-drift", joined, joined)
        self.assertIn(name, joined, "when it goes red it has to name that operator: %s" % joined)
        self.assertIn("--" + param, joined, "when it goes red it has to name that parameter: %s" % joined)
        self.assertIn(expected, joined, "the red line has to carry what it expected: %s" % joined)

    def test_a_values_cell_that_grew_a_name_turns_it_red_and_names_it(self):
        name, param, declared = self.one_closed_set_parameter()
        expected = api_doc.API_DOC_VALUES_SEPARATOR.join(declared)
        text = self.text.replace(expected,
                                 expected + api_doc.API_DOC_VALUES_SEPARATOR + "no_such_value", 1)
        self.assertNotEqual(text, self.text, "this injection changed no byte => it judges nothing")
        problems = api_doc.api_doc_problems(self.payload, text)
        joined = "\n".join(problems)
        self.assertTrue(problems, "the document lists a value this exit does not declare and the"
                                  " criterion is still green")
        self.assertIn("no_such_value", joined, joined)
        self.assertIn("param-values-extra", joined, joined)
        self.assertIn(name, joined, "when it goes red it has to name that operator: %s" % joined)

    def test_a_values_cell_that_went_empty_turns_it_red_and_names_it(self):
        name, param, declared = self.one_closed_set_parameter()
        expected = api_doc.API_DOC_VALUES_SEPARATOR.join(declared)
        text = self.text.replace("| %s |" % expected, "|  |", 1)
        self.assertNotEqual(text, self.text, "this injection changed no byte => it judges nothing")
        problems = api_doc.api_doc_problems(self.payload, text)
        joined = "\n".join(problems)
        self.assertTrue(problems, "the values cell of a closed set went empty and the criterion is still"
                                  " green")
        self.assertIn("param-values-drift", joined, joined)
        self.assertIn("--" + param, joined, joined)
        self.assertIn(expected, joined, joined)



if __name__ == "__main__":
    unittest.main(verbosity=2)
