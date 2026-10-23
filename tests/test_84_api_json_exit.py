#!/usr/bin/env python3
"""那个机读出口自己：版本、ways 格、可见性、退出码那张表的定义。

原来这里还判：文档里没有会话那一节、文档与出口仍然对账、以及"文档里又长出那一节就红"。
那三条判的是那份副本怎么写（它已经有它自己的三件事实，见 test_84b_packaged_api_doc），
删掉它们以后这一份只判出口自己。重新立的条件：有人发现文档与出口不再从同一处来。

票 03：旧 schema 号 mmdm.api/10 不再出现在字节里那一条已删；现在只判本版 schema 是
mmdm.api/11，以及每一格的两向对账。重新立旧号缺席的判据：产品把“支持的版本集合”报成读数。
削过（票 12）：删掉的是 --version 与版本格的两源对账、六条短的帮助读法反证、可见性过滤反证、会话块「已删」那一族、四条出口码反证与帮助页渲染那张表（文档那一半归票 04），以及只判「它跑了」的前提。重新立：某件事实答不出「什么改动是对的而它仍然绿」。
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

import control_port_doc   # noqa: E402
import portable_common as common   # noqa: E402
import prose_forms   # noqa: E402
import hashing       # noqa: E402

from test_27_invalid_params_exit_code import global_help_operators  # noqa: E402
from test_27_invalid_params_exit_code import help_param_table  # noqa: E402
from test_83_operator_declarations import run_unit  # noqa: E402

import tmp_root

from api_json_support import (API_SCHEMA,
                          DELETED_EXIT_KEY,
                          EXIT_CODE_IDENTITIES,
                          EXIT_CODES_HEADING,
                          SHORT_READING_MARK,
                          TMP,
                          UNIT_DECL_MARKERS,
                          FedReading,
                          ShortReading,
                          api_exit,
                          empty_cwd,
                          exit_code_agreement_problems,
                          exit_code_identity_problems,
                          exit_code_name_collision_problems,
                          help_exit_code_rows,
                          help_reading,
                          listing_reading,
                          require_well_formed,
                          run_mmdm,
                          short_reading_report,
                          text_of,
                          ways_cell_problems,
                          WAY_NAMES,
                          WAYS_KEY)



def payload_operators(payload, visible=None):
    operators = payload.get("operators") or []
    if visible is None:
        return operators
    return [entry for entry in operators if bool(entry.get("visible")) is visible]


def names_of(operators):
    return sorted(entry["name"] for entry in operators)


def set_problems(label, left, right, why):
    problems = []
    for item in sorted(set(left) - set(right)):
        problems.append("%s: %s has %s, the other side does not (expected: one and the same set on both sides -- %s)"
                        % (label, label, item, why))
    for item in sorted(set(right) - set(left)):
        problems.append("%s: the other side has %s, the %s side does not (expected: one and the same set on both sides -- %s)"
                        % (label, item, label, why))
    return problems


EVIDENCE_LIMIT = 4000
PARAMS_HEADING = "params:"


def both_sides(entry, table, helped, problems):
    declared = {param["name"]: bool(param["required"]) for param in entry["params"]}
    helped_text = helped.stdout or ""
    params_at = helped_text.find(PARAMS_HEADING)
    table_section = (helped_text[params_at:params_at + EVIDENCE_LIMIT]
                     if params_at >= 0 else "(no params: section)")
    return "\n".join([
        "verdict: %s" % ("; ".join(problems) if problems else "(empty)"),
        "the table that was parsed (the product of help_param_table): %r" % (table,),
        "--- the side the exit --api-json reports: the params of %s ---" % entry["name"],
        json.dumps(declared, ensure_ascii=False, sort_keys=True),
        "--- the side the help renders: mmdm --help %s (after params:) ---" % entry["name"],
        table_section,
        "--- the side the help renders: the whole thing (truncated to %d characters) ---" % EVIDENCE_LIMIT,
        helped_text[:EVIDENCE_LIMIT],
        "--- command and exit code ---",
        "mmdm --help %s -> rc=%d (stdout %d characters in all; stderr: %s)"
        % (entry["name"], helped.returncode, len(helped_text), (helped.stderr or "(empty)")[:400]),
    ])


UNIT_LINE_PREFIX = "[ ok ] decl: "


def unit_decl_set(text, marker):
    lines = text.splitlines()
    head = UNIT_LINE_PREFIX + marker
    for index, line in enumerate(lines):
        stripped = line.strip()
        if not stripped.startswith(head):
            continue
        names = stripped[len(head):].split()
        for tail in lines[index + 1:]:
            if tail.strip().endswith(")"):
                break
            names += [part for part in tail.split() if part]
        return names
    return None


def unit_decl_sets():
    _proc, text = run_unit("api-json")
    out = {key: unit_decl_set(text, marker) for key, marker in UNIT_DECL_MARKERS.items()}
    out["text"] = text
    return out



EXIT_TOP_LEVEL_KEYS = ("control_port", "exit_codes", "operators", "python_module", "schema", "version")


def session_block_problems(payload, text):
    keys = set(payload) if isinstance(payload, dict) else set()
    problems = []
    missing = [key for key in EXIT_TOP_LEVEL_KEYS if key not in keys]
    if missing:
        problems.append("exit-keys: the export is not the object of keys it is contracted to be (missing %r,"
                        " it has %r): this criterion would spin on nothing" % (missing, sorted(keys)))
        return problems
    if DELETED_EXIT_KEY in keys:
        problems.append("exit-session-block: the machine-readable exit still carries a top-level %r block"
                        " (this version has no such family)" % DELETED_EXIT_KEY)
    marker = '"' + DELETED_EXIT_KEY + '":'
    if marker in text:
        problems.append("exit-session-line: the machine-readable exit still has a %r line" % marker)
    return problems



class TheExitItselfTest(unittest.TestCase):

    def test_it_exits_zero_and_prints_one_json_object(self):
        proc = run_mmdm("--api-json")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["schema"], API_SCHEMA,
                         "the exit reports the schema %r, this version promises %r"
                         % (payload.get("schema"), API_SCHEMA))
        self.assertTrue(payload["version"], "the exit has to report the version (it is the one and only version literal of the document)")

    def test_two_runs_are_byte_identical(self):
        first = run_mmdm("--api-json").stdout.encode("utf-8")
        second = run_mmdm("--api-json").stdout.encode("utf-8")
        self.assertEqual(hashing.sha256_bytes(first), hashing.sha256_bytes(second),
                         "two runs of the exit from the same build produce different bytes => the packaged document cannot be byte-for-byte reproducible")

    def test_an_extra_argument_is_refused_and_nothing_is_printed(self):
        proc = run_mmdm("--api-json", "junk")
        self.assertEqual(proc.returncode, 2, text_of(proc))
        self.assertIn("takes no arguments", text_of(proc))
        self.assertEqual(proc.stdout, "", "a refusal = nothing was done: stdout must not hold half a JSON\n%s" % proc.stdout)

class TheWayCellsAndTheNewNumberArriveTogetherTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = run_mmdm("--api-json")
        cls.payload = json.loads(cls.proc.stdout) if cls.proc.returncode == 0 else {}

class TheDeclaredSetsAreTwoWayTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.payload = api_exit()
        cls.help = run_mmdm("--help")

    def test_the_help_lists_exactly_the_visible_operators(self):
        require_well_formed([listing_reading(self.help)])
        listed = global_help_operators(self.help.stdout)
        visible = names_of(payload_operators(self.payload, visible=True))
        problems = set_problems("global-listing", listed, visible,
                                "the set of visible entries the help lists == the one the exit reports")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_all_four_exit_codes_are_reachable_on_this_front_end(self):
        judged_yes = run_mmdm("version")
        self.assertEqual(judged_yes.returncode, 0, text_of(judged_yes))
        refused = run_mmdm("no_such_operator_at_all")
        self.assertEqual(refused.returncode, 2, text_of(refused))
        no_entry = run_mmdm("motion_restore_record", "--bone", "x", "--frame", "0")
        self.assertEqual(no_entry.returncode, 3,
                         "this front end has no such interactive entry => 3:\n%s" % text_of(no_entry))
        script = os.path.join(TMP, "crash.py")
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("raise ValueError(%r)\n" % "boom")
        crashed = run_mmdm("-b", "--python", script)
        self.assertEqual(crashed.returncode, 1, "the script crashing on its own is 1:\n%s" % text_of(crashed))

class TheExitCodesHaveOneDefinitionTest(unittest.TestCase):

    # 「退出码只有一处定义」这件事由两样东西守着，两样都不读源码文本：产品自报的那张表（四个身份名、
    # 四个数、四句人话；机读出口与帮助页各渲染一次，两处两向对账），以及类型 —— 前端每一条返回路径都
    # 回 ExitCode，那个类型里只有这四个值，所以一个手写的 return 2; 编译不过（那是编译器的事，这条
    # 判据不把它再说一遍）。

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.payload = api_exit()
        cls.help = run_mmdm("--help")
        cls.reported = dict((str(row.get("name")), (row.get("code"), row.get("meaning")))
                            for row in cls.payload.get("exit_codes") or [])
        cls.helped, cls.unreadable = help_exit_code_rows(cls.help.stdout)
        print("[T84-codes] the exit reports %r; the help page renders %r; the identities this criterion"
              " expects (ADR-0024) are %r"
              % (sorted(cls.reported),
                 "(no %s section)" % EXIT_CODES_HEADING if cls.helped is None else sorted(cls.helped),
                 [name for name, _code in EXIT_CODE_IDENTITIES]))

    def test_the_exit_reports_the_four_codes_with_their_names_their_numbers_and_their_meanings(self):
        problems = exit_code_identity_problems(self.payload.get("exit_codes"), "mmdm --api-json")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_help_page_renders_that_same_table(self):
        self.assertEqual(self.unreadable, [],
                         "a line in the %r section of the help page cannot be read as a row (this exit"
                         " reports %r): %r" % (EXIT_CODES_HEADING, sorted(self.reported), self.unreadable))
        self.assertIsNotNone(self.helped,
                             "the help page renders no %r section although the exit reports %r"
                             % (EXIT_CODES_HEADING, sorted(self.reported)))
        problems = exit_code_agreement_problems(self.reported, self.helped)
        self.assertEqual(problems, [], "\n".join(problems))


class TheShortHelpReadingIsThisRunsReadingTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _proc, cls.payload = api_exit()
        entries = payload_operators(cls.payload)
        _count, cls.name = max((len(entry.get("params") or []), str(entry.get("name")))
                               for entry in entries)
        cls.entry = [entry for entry in entries if str(entry.get("name")) == cls.name][0]
        cls.declared = [str(param.get("name")) for param in cls.entry.get("params") or []]
        cls.page_proc = run_mmdm("--help", cls.name)
        cls.listing_proc = run_mmdm("--help")
        print("[T84-reading] the counter-evidence reads --help %s (%d declared parameter(s)); the listing"
              " is %d characters" % (cls.name, len(cls.declared), len(cls.listing_proc.stdout or "")))

    def reading(self, text, rc=0):
        return help_reading(self.name, FedReading(text, rc=rc), self.declared)

    def cut_at_a_line_boundary(self):
        return "".join((self.page_proc.stdout or "").splitlines(True)[:-1])


    def test_a_complete_reading_is_judged_well_formed(self):
        for label, proc, problems in (self.reading(self.page_proc.stdout),
                                      listing_reading(self.listing_proc)):
            self.assertEqual(problems, [], "%s was judged short although it is the real reading" % label)


    def test_a_reading_that_came_back_with_zero_characters_is_named_as_this_runs_reading(self):
        reading = self.reading("")
        self.assertTrue(reading[2], "a reading that came back with 0 characters was judged well formed")
        report = short_reading_report(*reading)
        print("[T84-reading] the same reading, 0 characters, rc=0:\n%s" % report)
        self.assertIn(SHORT_READING_MARK, report)
        self.assertIn(self.name, report)
        self.assertIn("0 character", report)
        self.assertIn(self.declared[0], report,
                      "the report has to name which rows are missing: %s" % report)
        self.assertNotIn("does not render", report,
                         "a short reading must not be told as the product not rendering it: %s" % report)
        with self.assertRaises(ShortReading):
            require_well_formed([reading])

    def test_a_reading_that_came_back_with_zero_characters_is_named_as_this_runs_reading(self):
        reading = self.reading("")
        self.assertTrue(reading[2], "a reading that came back with 0 characters was judged well formed")
        report = short_reading_report(*reading)
        print("[T84-reading] the same reading, 0 characters, rc=0:\n%s" % report)
        self.assertIn(SHORT_READING_MARK, report)
        self.assertIn(self.name, report)
        self.assertIn("0 character", report)
        self.assertIn(self.declared[0], report,
                      "the report has to name which rows are missing: %s" % report)
        self.assertNotIn("does not render", report,
                         "a short reading must not be told as the product not rendering it: %s" % report)
        with self.assertRaises(ShortReading):
            require_well_formed([reading])

    def test_a_page_that_lost_its_last_row_is_named_as_this_runs_reading(self):
        page = self.cut_at_a_line_boundary()
        reading = self.reading(page)
        self.assertTrue(reading[2], "a page that lost its last parameter row was judged well formed")
        report = short_reading_report(*reading)
        print("[T84-reading] the same page, cut at a line boundary:\n%s" % report)
        self.assertIn(SHORT_READING_MARK, report)
        self.assertIn(self.name, report)
        self.assertIn("%d character" % len(page), report,
                      "the report has to say how many characters came back: %s" % report)
        self.assertIn(self.declared[-1], report,
                      "the report has to name which row is missing: %s" % report)
        self.assertNotIn("does not render", report)

    def test_a_listing_that_stops_inside_a_pair_is_named_as_this_runs_reading(self):
        text = "".join((self.listing_proc.stdout or "").splitlines(True)[:-1])
        reading = listing_reading(FedReading(text))
        self.assertTrue(reading[2], "a listing that lost its last summary line was judged well formed")
        report = short_reading_report(*reading)
        print("[T84-reading] the same listing, cut inside a pair:\n%s" % report)
        self.assertIn(SHORT_READING_MARK, report)
        self.assertIn("stops in the middle of a pair", report)

    def test_a_complete_reading_that_disagrees_with_the_exit_still_reds(self):
        page = run_mmdm("--help", self.name)
        shape = help_reading(self.name, page, self.declared)
        self.assertEqual(shape[2], [], "the real page of %s is not well formed: %r"
                         % (self.name, shape[2]))
        table = help_param_table(page.stdout)
        declared = {str(param["name"]): bool(param["required"]) for param in self.entry["params"]}
        declared.pop(self.declared[-1])
        problems = set_problems("params(%s)" % self.name, set(table), set(declared),
                                "the per-operator parameter sets (the table the help renders vs the"
                                " one the exit reports)")
        print("[T84-reading] a complete reading against a declaration that lost --%s: %s"
              % (self.declared[-1], problems[0]))
        self.assertTrue(problems, "a declaration that disagrees with a complete reading stayed green")
        self.assertIn(self.declared[-1], problems[0])

    def test_without_the_shape_check_the_same_reading_blames_the_product(self):
        helped = FedReading("")
        table = help_param_table(helped.stdout)
        declared = {param["name"]: bool(param["required"]) for param in self.entry["params"]}
        problems = set_problems("params(%s)" % self.name, set(table), set(declared),
                                "the per-operator parameter sets (the table the help renders vs the"
                                " one the exit reports)")
        print("[T84-reading] the same reading without the shape check: %d problem(s), the first one:"
              " %s" % (len(problems), problems[0]))
        self.assertTrue(problems, "an empty reading has to come out as today's wording without the check")
        self.assertIn("the params(%s) side does not" % self.name, " ".join(problems))
        self.assertIn(self.declared[-1], " ".join(problems))
        self.assertNotIn(SHORT_READING_MARK, " ".join(problems))
        evidence = both_sides(self.entry, table, helped, problems)




if __name__ == "__main__":
    unittest.main(verbosity=2)
