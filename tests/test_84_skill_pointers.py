#!/usr/bin/env python3
"""SKILL：与那份文档同一趟、同一个出口渲染出来，只写简介与**指向文档的行号区间**。

拆自 tests/test_84_api_json_exit.py（2009 行）：共用的起跑口与共用常量在
tests/api_json_support.py。

这里判的是**指针**（不需要包）：每条指针的区间首行就是那一节的标题、区间数 == 文档里那几节
的数量、每一条都带文档里那一句摘要，两份读数从**同一份文档**数出来并逐项对齐。反证（验收
清单上那条「落点指错不许静默通过」）：文档挪一行 / 挪走一节、SKILL 少一条名字 / 多一条
名字 ⇒ 红并点名它。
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

from api_json_support import (DELETED_DOC_GROUP,
                          ROOT,
                          api_exit)

def skill_text_of(payload):
    """从出口渲染出来的那份 SKILL —— 与那份 Python API 文档**同一次渲染**的另一个产物。

    两者读的是同一个 payload：文档是 api_doc.api_doc_text(payload)，SKILL 数的是**这一串字节**的
    行号，所以这里不给 SKILL 留"自己读一次文档"的余地。
    """
    return skill_doc.skill_doc_text(payload, api_doc.api_doc_text(payload))



class TheSkillDocumentTest(unittest.TestCase):
    """SKILL：与那份文档同一趟、同一个出口渲染出来，只写简介与**指向文档的行号区间**。

    这里判的是**指针**（不需要包）。两条"双向"是同一件事的两面：

      * SKILL 里出现的名字集合 == 出口**经那一个渲染器**产出的那一节的集合；
      * 每条指针的区间首行就是那一节的标题（原文），且区间数 == 文档里那几节的数量。

    判据**不是**"两份文档互相对账"：两份是同一次渲染的两个产物。能漂的只有指针，而指针正是这里判的。
    """

    @classmethod
    def setUpClass(cls):
        _proc, cls.payload = api_exit()
        cls.doc = api_doc.api_doc_text(cls.payload)
        cls.text = skill_text_of(cls.payload)

    def test_the_readings_are_not_empty(self):
        """控制组：三份读数都读到了东西 —— 否则下面几条都会变成空转。"""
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
        """每一条指针 + 它在文档里的**哪一组**（两份读数都是从**同一份文档**数出来的，逐项对齐）。

        为什么必须有"组"：`### dump_bones` 这个名字**两处都用**（`## Operators` 之下一节、
        `## Session commands` 之下一节），只按标题字符串分辨的话，命令那一行会被当成算子那一节。
        """
        sections = skill_doc.doc_sections(self.doc)
        groups = skill_doc.doc_section_groups(self.doc)
        pointers = skill_doc.skill_pointers(self.text)
        self.assertEqual([heading for heading, _start, _end, _summary in pointers],
                         [heading for heading, _start, _end in sections],
                         "the pointers and the sections of the document are not the same list (or order)")
        return list(zip(pointers, groups))

    def test_every_operator_pointer_carries_the_summary_the_document_shows(self):
        """一句话摘要 算子那一节索引行上的那一句 == **文档自己显示的那一句**（逐字，逐算子）。

        判据解析的是**渲染出来的那份文档**（api_doc.py 的解析），不是从出口另取一份 —— "两份文档互相
        对账"那种东西不做。固定那五节没有可解析的算子 summary，它们的那一句由生成器写死（另判）。
        """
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
        """那一族那一组今天在那份文档里不存在 ⇒ 那份 SKILL 里也不许有一条指着它的指针。

        【票 08 重锚】从前这一条判的是"那一族的每一条指针都带文档那一节**自己**显示的那一句"
        （`dump_bones` 曾两处同名，命令那一节与算子那一节各有一句）。那一组的主体没了
        （`## Session commands` 那一节不再渲染）⇒ 主张换成**没有那一组**：文档里没有它，那份 SKILL
        里也没有它。而"每一条指针带的是**它自己那一组**的那一句"仍由上面那条算子判据与
        pointers_with_their_groups 的逐项对齐钉着。
        """
        groups = skill_doc.doc_section_groups(self.doc)
        self.assertTrue(groups, "the document has no group at all => this criterion would spin on nothing")
        self.assertNotIn(DELETED_DOC_GROUP, groups,
                         "the document still carries the %r group: %r" % (DELETED_DOC_GROUP, groups))
        self.assertNotIn(DELETED_DOC_GROUP, self.text,
                         "the skill points at the %r group the document does not have" % DELETED_DOC_GROUP)

    def test_it_carries_no_second_table(self):
        """第二份算子表不许在这里长出来：表只住在那份文档里。"""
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
        """散文源住在 tools/ 下：那条 \"* text eol=lf\" 就是它的规则（ADR-0016，规则住在被管的那棵树旁边）。

        渲染器另外还把它的行尾归一化一次（splitlines + LF 拼回去），所以包内那一份的字节不随检出配置
        变；这条判据钉的是"规则真的在"这件事。包内那一份的规则是**暂存根**那条（tests/test_84b...py）。
        """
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
    """反证：文档挪一行 / 挪走一节，SKILL 少一条名字 / 多一条名字 ⇒ 指针判据必须红并点名它。

    这就是本票验收清单上那条反证（**落点指错不许静默通过**）：注入落在**文档**那一侧 —— 数据挪了、
    指针没跟着重排 —— 因为判据不许改源码再重建那个 exe。
    """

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
        """挑一节**名字唯一**的当那一条指针的落点。

        有的名字两处都用（会话那一族的 `dump_bones` / `window` 与算子各有一节），它们本来就有两条
        指针 —— 拿它们当"一条指针"的反证会一次删掉两行，判的就不是这件事了。所以这里**先自证**
        这个名字只有一条指针，再把它交给注入。
        """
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
        """验收清单上那一条 文档里多一行 ⇒ 区间整体偏移 ⇒ 红，并点名那条指针。"""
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
        """把某一节从文档里挪走 ⇒ 红，并点名那一条指着它的指针。"""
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
        """一行像指针却不是那个形状 ⇒ 红（不然判据读漏一行也是绿）。"""
        joined = "\n".join(self.problems(text=self.text + "- `### bake` -> %s 97-120, a sentence\n"
                                       % skill_doc.SKILL_REFERENCE))
        self.assertIn("skill-pointer-shape", joined)

    def test_changing_one_summary_in_the_skill_turns_it_red_and_names_that_section(self):
        """反证 把 SKILL 里某一节的摘要改掉 ⇒ 红，并点名**那一节**（摘要必须来自文档自己）。

        注入落在 SKILL 那一侧：区间没动、名字也没动，动的只有那一句话 —— 于是红的必须是摘要那一条，
        不是落点或集合那几条。
        """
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
