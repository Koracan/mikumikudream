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

from api_json_support import (API_SCHEMA,
                          DELETED_DOC_GROUP,
                          DELETED_DOC_ROW,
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


def session_section_problems(text):
    groups = skill_doc.doc_section_groups(text)
    if not groups:
        return ["doc-groups: the document has no group at all: this criterion would spin on nothing"]
    if DELETED_DOC_GROUP in groups:
        return ["doc-session-section: the document still carries the %r group (this version has no such"
                " family): %r" % (DELETED_DOC_GROUP, groups)]
    return []



class TheExitItselfTest(unittest.TestCase):

    def test_it_exits_zero_and_prints_one_json_object(self):
        proc = run_mmdm("--api-json")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["schema"], API_SCHEMA,
                         "the exit reports the schema %r, this version promises %r"
                         % (payload.get("schema"), API_SCHEMA))
        self.assertTrue(payload["version"], "the exit has to report the version (it is the one and only version literal of the document)")

    def test_the_version_it_reports_is_the_one_version_prints(self):
        proc, payload = api_exit()
        self.assertEqual(proc.returncode, 0, text_of(proc))
        printed = run_mmdm("--version")
        found = re.search(r"MikuMikuDream ([0-9.]+) \(tool version\)", printed.stdout)
        self.assertIsNotNone(found, printed.stdout + printed.stderr)
        self.assertEqual(payload["version"], found.group(1),
                         "the two exits each state a version: the packaged document would then hold two version literals")

    def test_it_only_reads_the_registry_and_leaves_nothing_on_disk(self):
        work = empty_cwd("read-only")
        proc, _payload = api_exit(cwd=work)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(os.listdir(work), [], "this exit created files in an empty directory: %s" % work)
        for line in proc.stdout.splitlines():
            self.assertFalse(line.startswith(("[OK]", "[INFO]", "[FAIL]")),
                             "the exit printed operator run output (it must not run a single operator): %r" % line)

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

    def test_it_ran(self):
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc))

    def test_the_shape_it_reports_is_the_new_number(self):
        self.assertEqual(self.payload.get("schema"), API_SCHEMA,
                         "the exit still reports a schema other than the one this version promises")
        self.assertEqual(API_SCHEMA, "mmdm.api/11",
                         "this criterion pins the number the way cells arrived with; changing it here"
                         " without changing the criterion is how an old reading gets rewritten silently")

    def test_the_old_number_does_not_show_up_anywhere_in_the_bytes(self):
        self.assertNotIn("mmdm.api/10", self.proc.stdout,
                         "the old schema number is still in the bytes the exit prints: a reader would"
                         " not be able to tell which shape the two cells belong to")

    def test_every_operator_and_every_parameter_reports_its_ways(self):
        problems = ways_cell_problems(self.payload)
        self.assertEqual(problems, [], "\n".join(problems))
        operators = self.payload["operators"]
        cells = sum(1 for entry in operators) + sum(len(entry["params"]) for entry in operators)
        self.assertGreater(cells, 1, "the criterion judged %d way cell(s): it would not notice a missing"
                                     " one" % cells)
        print("[T84-ways] %d operator cells + %d parameter cells carry %r"
              % (len(operators), sum(len(entry["params"]) for entry in operators), list(WAY_NAMES)))

    def test_a_missing_or_renamed_way_cell_turns_it_red_and_names_it(self):
        dropped_operator = copy.deepcopy(self.payload)
        dropped_operator["operators"][0].pop(WAYS_KEY, None)
        problems = ways_cell_problems(dropped_operator)
        self.assertTrue(problems, "an operator without that cell went green => this criterion spins on nothing")
        self.assertIn(dropped_operator["operators"][0]["name"], "\n".join(problems))
        dropped_param = copy.deepcopy(self.payload)
        victim = next(entry for entry in dropped_param["operators"] if entry["params"])
        victim["params"][0].pop(WAYS_KEY, None)
        problems = ways_cell_problems(dropped_param)
        self.assertTrue(problems, "a parameter without that cell went green => this criterion spins on nothing")
        self.assertIn(victim["params"][0]["name"], "\n".join(problems))
        renamed = copy.deepcopy(self.payload)
        renamed["operators"][0][WAYS_KEY] = ["both"]
        problems = ways_cell_problems(renamed)
        self.assertTrue(problems, "a way name outside the closed set went green")
        self.assertIn("both", "\n".join(problems))

class TheDeclaredSetsAreTwoWayTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.payload = api_exit()
        cls.help = run_mmdm("--help")

    def test_the_exit_ran(self):
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc))
        self.assertEqual(self.help.returncode, 0, text_of(self.help))

    def test_the_help_lists_exactly_the_visible_operators(self):
        require_well_formed([listing_reading(self.help)])
        listed = global_help_operators(self.help.stdout)
        visible = names_of(payload_operators(self.payload, visible=True))
        problems = set_problems("global-listing", listed, visible,
                                "the set of visible entries the help lists == the one the exit reports")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_every_registered_operator_is_still_reachable_by_name(self):
        for entry in payload_operators(self.payload):
            with self.subTest(operator=entry["name"]):
                helped = run_mmdm("--help", entry["name"])
                require_well_formed([help_reading(entry["name"], helped,
                                                 [str(param["name"]) for param in entry["params"]])])
                self.assertEqual(helped.returncode, 0, text_of(helped))
                self.assertTrue(helped.stdout.startswith(entry["name"] + ":"),
                                "the registry has it, --help does not render its page: %s" % helped.stdout)
                self.assertTrue(help_param_table(helped.stdout) or not entry["params"],
                                "the parameter table of the internal entry is empty: %s" % entry["name"])

    def test_every_operator_documents_exactly_the_parameters_it_declares(self):
        for entry in payload_operators(self.payload):
            with self.subTest(operator=entry["name"]):
                helped = run_mmdm("--help", entry["name"])
                require_well_formed([help_reading(entry["name"], helped,
                                                 [str(param["name"]) for param in entry["params"]])])
                self.assertEqual(helped.returncode, 0, text_of(helped))
                table = help_param_table(helped.stdout)
                declared = {param["name"]: bool(param["required"]) for param in entry["params"]}
                problems = set_problems("params(%s)" % entry["name"], set(table), set(declared),
                                        "the per-operator parameter sets (the table the help renders vs the one the exit reports)")
                self.assertEqual(problems, [], both_sides(entry, table, helped, problems))
                for name, required in declared.items():
                    self.assertTrue(table[name][1],
                                    both_sides(entry, table, helped,
                                               ["%s --%s: the help renders this row without a value, and"
                                                " every parameter takes one" % (entry["name"], name)]))
                    self.assertEqual(table[name][0], required,
                                     both_sides(entry, table, helped,
                                                ["%s --%s: the required flag disagrees with the rendered help"
                                                 % (entry["name"], name)]))

    def test_the_visible_partition_is_the_one_the_registry_unit_expects(self):
        decl = unit_decl_sets()
        self.assertIsNotNone(decl["internal"], "the unit binary did not report the internal set:\n%s" % decl["text"][:400])
        internal = names_of(payload_operators(self.payload, visible=False))
        problems = set_problems("internal", internal, decl["internal"],
                                "which entries are internal (the expectation the registry records for the tested binary vs the one the exit reports)")
        self.assertEqual(problems, [], "\n".join(problems))
        visible = names_of(payload_operators(self.payload, visible=True))
        self.assertEqual(sorted(internal + visible), names_of(payload_operators(self.payload)),
                         "the exit own visible + internal must be exactly all the operators (one missing means an operator whose visibility was not reported)")

    def test_needs_context_is_exactly_the_set_that_answers_about_the_context(self):
        decl = unit_decl_sets()
        self.assertIsNotNone(decl["context_rule"],
                             "the unit binary did not report the context-rule set:\n%s" % decl["text"][:400])
        needs = names_of([entry for entry in payload_operators(self.payload)
                          if entry["requires_context"]])
        problems = set_problems("requires-context", needs, decl["context_rule"],
                                "which entries need an execution context (the context-rule set vs the bit the exit reports)")
        self.assertEqual(problems, [], "\n".join(problems))
        for entry in payload_operators(self.payload):
            bits = entry["context_requirements"]
            self.assertEqual(entry["requires_context"], bool(bits),
                             "%s: requires_context contradicts context_requirements" % entry["name"])
            self.assertTrue(set(bits) <= {"window", "session", "ik_constraint_graph"},
                            "%s: reported context kinds that are not defined: %r" % (entry["name"], bits))

    def test_every_refusal_type_carries_the_refused_code(self):
        #   那张四个值的表由 TheExitCodesHaveOneDefinitionTest 判（名字、数、两句人话，两个出口各一份、
        #   两向对账）；这一条只判拒绝那一族自己那一格：它们带的是「什么都没做」那一个码。
        refusals = self.payload["python_module"]["refusals"]
        self.assertTrue(refusals, "the exit reports no refusal type at all")
        for row in refusals:
            self.assertEqual(row["exit_code"], 2,
                             "the code of a %s refusal is not 2 (a refusal has exactly one definition)" % row["exception"])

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

    def test_the_named_classes_and_entries_exist_in_the_real_module(self):
        module = self.payload["python_module"]
        self.assertEqual(module["name"], "mmdm", "the module name is the one that gets imported")
        wanted_entries = [entry["name"] for entry in module["entries"]]
        wanted_refusals = [row["exception"] for row in module["refusals"]]
        script = os.path.join(TMP, "surface.py")
        source = ["import mmdm"]
        source.append("print(%r, [name for name in %r if callable(getattr(mmdm, name, None))])"
                     % ("ENTRY", tuple(wanted_entries)))
        source.append("print(%r, [name for name in %r if hasattr(mmdm, name)])"
                     % ("REFUSAL", tuple(wanted_refusals)))
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("\n".join(source) + "\n")
        proc = run_mmdm("-b", "--python", script)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        fields = {}
        for line in proc.stdout.splitlines():
            key, _sep, value = line.partition(" ")
            if key in ("ENTRY", "REFUSAL"):
                fields[key] = ast.literal_eval(value)
        self.assertEqual(fields.get("ENTRY"), wanted_entries,
                         "the module entries the exit reports do not line up one by one with the callables in the real "
                         "module:\n%s" % text_of(proc))
        self.assertEqual(fields.get("REFUSAL"), wanted_refusals,
                         "the refusal types the exit reports do not line up one by one with the classes in the real "
                         "module:\n%s" % text_of(proc))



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
        self.assertIn("stdout 0 characters in all", evidence,
                      "the only place today's wording says how many characters came back is the"
                      " evidence block")


class TheVisibilityFilterCounterProofTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.help = run_mmdm("--help")
        _proc, cls.payload = api_exit()

    def listing_problems(self, payload):
        require_well_formed([listing_reading(self.help)])
        return set_problems("global-listing", global_help_operators(self.help.stdout),
                            names_of(payload_operators(payload, visible=True)),
                            "the set of visible entries the help lists == the one the exit reports")

    def test_the_control_arm_is_silent(self):
        self.assertEqual(self.listing_problems(self.payload), [])

    def test_marking_one_entry_internal_takes_it_out_of_the_listing_and_turns_it_red(self):
        payload = copy.deepcopy(self.payload)
        for entry in payload["operators"]:
            if entry["name"] == "bake":
                entry["visible"] = False
                break
        else:
            self.fail("there is no bake in the exit (the counter-evidence changed nothing)")
        problems = self.listing_problems(payload)
        self.assertTrue(problems,
                        "after turning one entry internal the whole-list criterion is still green => it spins on nothing")
        joined = "\n".join(problems)
        self.assertIn("bake", joined, "when it goes red it has to name which one: %s" % joined)
        self.assertIn("bake", global_help_operators(self.help.stdout),
                         "control group: the help lists it (it is visible today) -- what the criterion has to catch is the side where the exit says it is not visible")
        self.assertNotIn("bake", names_of(payload_operators(payload, visible=True)),
                         "this injection did not change the visibility => the counter-evidence did not change the thing being judged")

class TheSessionFamilyIsNotExportedTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.payload = api_exit()
        cls.raw = cls.proc.stdout
        cls.text = api_doc.api_doc_text(cls.payload)

    def test_the_export_has_no_session_block(self):
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc))
        problems = session_block_problems(self.payload, self.raw)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertIn("operators", self.payload)
        self.assertIn("python_module", self.payload)

    def test_the_document_has_no_session_section(self):
        problems = session_section_problems(self.text)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertGreaterEqual(len(skill_doc.doc_section_groups(self.text)), 2,
                                "the document has fewer than two groups: this criterion scans an empty thing")

    def test_the_document_and_the_export_are_still_reconciled(self):
        self.assertEqual(api_doc.api_doc_problems(self.payload, self.text), [])


    def test_a_payload_that_still_carries_the_block_turns_it_red_and_names_it(self):
        payload = copy.deepcopy(self.payload)
        payload[DELETED_EXIT_KEY] = []
        doctored = self.raw + '"' + DELETED_EXIT_KEY + '": [],' + chr(10)
        problems = session_block_problems(payload, doctored)
        self.assertTrue(problems, "a payload that still carries that block is judged as fine => this"
                                  " criterion spins on nothing")
        joined = "\n".join(problems)
        self.assertIn(DELETED_EXIT_KEY, joined)
        self.assertIn("exit-session-line", joined)
        reconciled = api_doc.api_doc_problems(payload, self.text)
        self.assertIn("session-block", "\n".join(reconciled))

    def test_a_document_that_still_carries_that_section_turns_it_red_and_names_it(self):
        doctored = (self.text.rstrip(chr(10)) + chr(10) + chr(10) + DELETED_DOC_GROUP + chr(10) + chr(10)
                    + api_doc.API_DOC_SECTION_PREFIX + DELETED_DOC_ROW + chr(10) + chr(10)
                    + "a line that section carried when it was rendered" + chr(10))
        problems = session_section_problems(doctored)
        self.assertTrue(problems, "a document that still carries that group is judged as fine => this"
                                  " criterion spins on nothing")
        self.assertIn(DELETED_DOC_GROUP, "\n".join(problems))
        reconciled = api_doc.api_doc_problems(self.payload, doctored)
        self.assertTrue(reconciled, "a document that grew sections the export does not report is still"
                                    " reconciled")
        self.assertIn(DELETED_DOC_ROW, "\n".join(reconciled))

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

    def test_both_readings_came_back(self):
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc))
        self.assertEqual(self.help.returncode, 0, text_of(self.help))
        require_well_formed([listing_reading(self.help)])

    def test_the_exit_reports_the_four_codes_with_their_names_their_numbers_and_their_meanings(self):
        problems = exit_code_identity_problems(self.payload.get("exit_codes"), "mmdm --api-json")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_four_names_do_not_take_a_name_this_exit_already_uses(self):
        problems = exit_code_name_collision_problems(self.payload)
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

    def test_a_renamed_identity_in_the_report_turns_it_red_and_names_it(self):
        payload = copy.deepcopy(self.payload)
        row = payload["exit_codes"][0]
        was = row.get("name")
        row["name"] = "judged_ok"
        problems = exit_code_identity_problems(payload["exit_codes"], "mmdm --api-json")
        print("[T84-codes] the identity %r renamed to judged_ok -> %s" % (was, "\n".join(problems)))
        self.assertTrue(problems, "a renamed identity stayed green => this criterion spins on nothing")
        joined = "\n".join(problems)
        self.assertIn("judged_ok", joined, "it goes red without naming the name that is there: %s" % joined)
        self.assertIn(str(was), joined, "it goes red without naming the identity it expected: %s" % joined)

    def test_a_renumbered_identity_in_the_report_turns_it_red_and_names_it(self):
        payload = copy.deepcopy(self.payload)
        row = [item for item in payload["exit_codes"] if item.get("name") == "refused"][0]
        row["code"] = 1
        problems = exit_code_identity_problems(payload["exit_codes"], "mmdm --api-json")
        print("[T84-codes] the code of the identity refused moved to 1 -> %s" % "\n".join(problems))
        self.assertTrue(problems, "a renumbered identity stayed green => this criterion spins on nothing")
        joined = "\n".join(problems)
        self.assertIn("refused", joined, "it goes red without naming which identity moved: %s" % joined)
        self.assertIn("1", joined, "it goes red without naming the number it found: %s" % joined)
        self.assertIn("2", joined, "it goes red without naming the number it expected: %s" % joined)

    def test_a_fifth_code_in_the_report_turns_it_red_and_names_it(self):
        payload = copy.deepcopy(self.payload)
        payload["exit_codes"].append({"name": "not_judged", "code": 4,
                                      "outcomes": "NothingRan", "meaning": "no verdict was reached"})
        problems = exit_code_identity_problems(payload["exit_codes"], "mmdm --api-json")
        print("[T84-codes] a fifth row appended -> %s" % "\n".join(problems))
        self.assertTrue(problems, "a fifth code stayed green => a second table would go unnoticed")
        self.assertIn("not_judged", "\n".join(problems))

    def test_a_second_table_that_disagrees_with_the_exit_turns_it_red_and_names_it(self):
        shared = sorted(set(self.reported) & set(self.helped or {}))
        self.assertTrue(shared, "the exit and the help page share not one identity: this arm has nothing"
                                " to break")
        victim = shared[0]
        code, meaning = self.reported[victim]
        renumbered = dict(self.helped)
        renumbered[victim] = (code + 1, meaning)
        problems = exit_code_agreement_problems(self.reported, renumbered)
        print("[T84-codes] the help page numbers %s %r while the exit numbers it %r -> %s"
              % (victim, code + 1, code, "\n".join(problems)))
        self.assertTrue(problems, "a second table that disagrees with the first stayed green")
        self.assertIn(victim, "\n".join(problems))
        renamed = dict(self.helped)
        renamed["judged_renamed"] = renamed.pop(victim)
        problems = exit_code_agreement_problems(self.reported, renamed)
        print("[T84-codes] the help page names %s judged_renamed -> %s" % (victim, "\n".join(problems)))
        self.assertTrue(problems, "two sides that use different names for one code stayed green")
        joined = "\n".join(problems)
        self.assertIn("judged_renamed", joined)
        self.assertIn(victim, joined)




if __name__ == "__main__":
    unittest.main(verbosity=2)
