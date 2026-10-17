#!/usr/bin/env python3
"""从那份出口**渲染出来的两份文档**：Python API 文档与控制端口文档（都不需要包）。

拆自 tests/test_84_api_json_exit.py（2009 行）：共用的起跑口与共用常量在
tests/api_json_support.py。

判的是渲染器本身（它也是被测实现的一半）：逐字节稳定、版本字面量只有一处、没有绝对路径、
没有生成日期、行尾恒 LF；控制端口那一份判它自己的形状（十节、协议号恰好出现一次、那几条
数与限额对得上）；两边都与出口**双向**对账。外加那条「包里有哪些语言只有一个来源」的目录
判据。反证（CounterProofTest 那一族）：出口变了 / 文档变了 / 散文源里手写了一格数 ⇒ 红并
点名改坏的是哪一条。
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

from api_json_support import (ROOT,
                          TMP,
                          TOOLS,
                          api_exit,
                          control_port_problems)

class TheCatalogIsTheOnlyLanguageListTest(unittest.TestCase):
    """包里「有哪几种语言」只有一个来源：那份语言目录（按**它自己声明的形状**读）。

    为什么单独判：打包器读错形状的那一次，整条快档被共享前置阶段短路（README 的文件名变成一行
    注释，200 个字符），而当时判据只管「渲染出来的那一份」，没管「语言名单从哪儿来」。
    """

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
        """注释行是**忽略**，不是一种语言（它曾经被当成一种语言 ⇒ 文件名变成 200 字注释）。"""
        with open(self.catalog, encoding="utf-8") as handle:
            body = handle.read()
        noisy = "# 这一行是注释，不是一种语言\n" + body + "\n# 收尾也是一行注释\n"
        path = self.fake_catalog("with-comment.tsv", noisy)
        self.assertEqual(common.catalog_languages(path), common.catalog_languages(),
                         "after adding comment lines the language set that is read changed: the comments were taken for languages")
        real = set(common.catalog_languages())
        self.assertNotIn("这一行是注释", real, "a comment line was read as a language")

    def test_a_row_that_is_not_three_fields_is_red_and_names_the_line(self):
        """反证：一行数据少了字段 ⇒ 红，并点名行号与那一行。"""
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
        """读错列的另一种形态：语言集合与界面文案集合撞上了就说明读到了文本列。"""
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
        """「目录缺了就退化成一种语言」那个回落已经删掉：目录不在时是红，不是悄悄少一种。"""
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
    """从出口渲染出来的那份文档（不需要包：渲染器本身也是被测实现的一半）。"""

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
        """那六栏：取值那一栏紧挨类型那一栏（两栏一起回答"这个参数收什么"），路那一栏在最末
        （它回答的是另一个问题：这条参数在哪几条路上会被履行 —— 票 07 加的那一格）。"""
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
        """逐算子那一节那两处「路」：算子自己那一行、以及参数表那一栏 —— 都取自出口同一格。

        射程：判的是**渲染**（文档里那一行 / 那一栏与出口那两格逐字一致），不是某个算子实际有哪几条
        路。反证在 CounterProofTest 里（改一格那条判据必须红并点名）。
        """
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
        """出口声明了闭集的每一个参数：那一栏逐个列出，名字与顺序与出口相同（读的是文档的字节）。"""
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
        #   另一个方向：那一栏里**不是**那句"任意值"的每一格，都必须正好是出口声明过的一个闭集
        #   （文档里有出口没报的取值 ⇒ 这里就红）。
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
        """没声明闭集的那一栏就是散文源里那一句（开关那一类也在里面：渲染器不替类型推断取值）。"""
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
        """那一句人话只住一处（散文源那一行）：渲染器里没有第二份写着它的字面量。"""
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
    """从出口渲染出来的那份控制端口文档：与那份 API 文档同一族（不需要包）。

    这里判的是**这一份**自己的形状：十节（五个 op 各一节算一节）、协议号恰好出现一次、那几条数与
    每一张表都来自出口、两次渲染逐字节相同、恒 LF、没有时间戳与绝对路径，以及**散文源里一个数字
    都没有**（那几条数与协议号是渲染进去的，不是写进去的）。与出口的双向对账住在
    control_port_doc.control_port_doc_problems 里（渲染与判据共用那一份形状）。
    """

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
        """控制组：出口那一块不是空壳，否则下面每一条都会变成空转。"""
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
        """出口报的那几条数都在文档里，而且文档里没有第二个数字不是出口报过的。"""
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
        """控制组：上面那几条双向对账真的读到了每一张表的行。"""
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
    """反证：出口变了 / 文档变了 / 散文源里手写了一格数 ⇒ 判据红并点名改坏的是哪一条。"""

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
        """另一个方向：文档有而出口没有（手抄了一行）。"""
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
        """散文里手写一格数（那几条数只许由出口渲染）⇒ 红，并点名那一行与那个数。"""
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
    """反证：把「出口变了 / 文档变了」的那一样改坏，判据必须红并点名。"""

    @classmethod
    def setUpClass(cls):
        _proc, cls.payload = api_exit()
        cls.text = api_doc.api_doc_text(cls.payload)

    def test_a_fake_visible_operator_in_the_registry_turns_it_red_and_names_it(self):
        """出口里多一个可见算子而文档没跟着长 ⇒ 红，并点名是哪一个算子。"""
        payload = copy.deepcopy(self.payload)
        payload["operators"].append({"name": "fake_probe", "summary": "a fake entry",
                                     "visible": True, "requires_context": False,
                                     "context_requirements": [], "writes_edit_data": False,
                                     "params": []})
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
        """文档少一条 entry 的用法介绍 / 多一条出口没报的 entry 的介绍 ⇒ 红并点名那两个名字。"""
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
        """那张表里多留一行（出口没报那个 entry）⇒ 红并点名它：那张表不许留旧行。

        【票 07 重锚】那一条"哪条 entry 有介绍"的表从渲染器搬进了散文源，所以注入点从模块常量改成
        **给定散文**（api_doc_problems 的 prose 口子）—— 判的还是同一件事：那一行出口没报过。注入
        落在散文源的一行上，所以它**不改那份文档的字节**（下面那一条对照就是这件事），于是"逐字节
        相同"看不见它，只有这条对账看得见。
        """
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
        """票 07 的那一栏：把一条参数的那一格改坏（两条路改成一条）⇒ 红并点名那个参数。

        射程：一条 doc 侧的判据要能抓得住"那一栏写着出口没报的那条路"，而不只是"那一栏在"。
        """
        entry = next(entry for entry in api_doc.visible_operators(self.payload)
                     if any(param.get("ways") == ["execute", "invoke"] for param in entry.get("params") or []))
        param = next(param for param in entry["params"] if param.get("ways") == ["execute", "invoke"])
        cell = api_doc.ways_cell(param)
        #   那一条参数那一行**在这个算子那一节里**（按位置找：一行 "--model" 的开头在几十个算子
        #   底下都有，全局取第一条会改到别的算子那一行上去）。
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
        """同一条口径用在算子自己那一行上（那条线在参数表外面，容易漏判）。

        注入按**位置**改（那个算子那一节底下那一行），不按全文第一次出现的那个字符串：同一句
        "ways: execute" 在几十节里都出现，按字符串改会改到别的算子那一行上，判词里点名的也就不是
        这里挑的那一个了。
        """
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

    # ---- 取值那一栏（票 08）：四个方向都要红，而且都点名是哪个算子哪个参数 ----

    def one_closed_set_parameter(self):
        """出口第一个声明了闭集的参数 -> (算子, 参数, 那一串名字)。读不到就 fail（不能空转）。"""
        for entry in api_doc.visible_operators(self.payload):
            for param in entry.get("params") or []:
                declared = api_doc.declared_values(param)
                if declared:
                    return entry["name"], param["name"], declared
        self.fail("this exit declares no closed set at all: the counter-evidence would spin on nothing")

    def test_the_control_arm_of_the_values_criterion_is_silent(self):
        self.assertEqual(api_doc.api_doc_problems(self.payload, self.text), [])

    def test_a_values_cell_that_lost_a_name_turns_it_red_and_names_it(self):
        """反证②③：把某个参数那一栏里一个名字删掉 ⇒ 红并点名哪个算子哪个参数（期望与实际都打出来）。"""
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
        """另一个方向：那一栏列了出口没报的名字 ⇒ 也红并点名那个名字。"""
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
        """那一格空了（那一栏还在）⇒ 红并点名：闭集那七个名字一个都不在了。"""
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
