#!/usr/bin/env python3
import os
import sys
import copy
import shutil
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root

TMP = tmp_root.tmp_dir("test_141_the_command_line_declares_its_answers")

from api_json_support import api_json_payload, operator_face  # noqa: E402
from test_124_session_actions_are_operators import (
    CREATING_NAMES,
    FACE_KINDS,
    MMDM,
    ON_THE_HEADLESS_WAY,
    SECOND_LIST_MARK,
    face_problems,
    fold,
    param_ways_problems,
    parse_rows,
    read,
    requirement_problems,
    second_list_problems,
)
from test_127_the_answer_says_it_refused import (
    FAIL_MARK,
    FORCE,
    INJECTION,
    INJECTIONS,
    JUDGED_NO,
    JUDGED_NO_OPERATOR,
    JUDGED_NO_PARAMS,
    REFUSED_CODE,
)
from test_132_typed_operator_parameters import (
    FedReading,
    INVALID_PARAMS_CLASS,
    SHORT_READING_MARK,
    SWITCH_OTHER_TEXTS,
    SWITCH_SPELLINGS,
    ShortReading,
    TYPE_NAMES,
    declared_params,
    help_param_table,
    param_object_problems,
    help_reading,
    help_vs_exit_problems,
    kind_refusal_problems,
    require_well_formed,
    run_mmdm,
    sha256_of,
    short_reading_report,
    short_readings,
    switch_gate_problems,
    switch_writeback_problems,
    type_name_problems,
)
from test_132_typed_operator_parameters import python_refusal_reading as _python_refusal_reading_in
from test_132_typed_operator_parameters import switch_gate_readings as _switch_gate_readings_in
from test_132_typed_operator_parameters import switch_writeback_readings as _switch_writeback_readings_in


def python_refusal_reading(code):
    return _python_refusal_reading_in(code, root=TMP)


def switch_gate_readings(payload, switch_params):
    return _switch_gate_readings_in(payload, switch_params, root=TMP)


def switch_writeback_readings():
    return _switch_writeback_readings_in(root=TMP)


def face_parameters(name):
    return (operator_face().get(name) or {}).get("params") or []


def face_param_names(name):
    return [str(param.get("name", "")) for param in face_parameters(name)]

class TheDeclarationIsTheOnlyPlaceTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.rows = parse_rows()
        cls.payload = api_json_payload()

    def test_the_table_is_read_at_all(self):
        self.assertGreaterEqual(len(self.rows), 20,
                                "only %d rows were read out of the declaration table => everything below"
                                " would spin on nothing" % len(self.rows))
        faces = [row["face"] for row in self.rows if row["face"]]
        self.assertGreaterEqual(len(faces), 15, "the table declares only %d operator faces" % len(faces))
        self.assertEqual(len(set(faces)), len(faces), "two rows declare the same operator face: %r" % faces)
        reasons = [row["face_note"] for row in self.rows if not row["face"]]
        self.assertTrue(reasons, "not one row declares why it has no operator face")
        self.assertTrue(all(reason.strip() for reason in reasons),
                        "a row without an operator face says nothing about why: %r" % reasons)
        for row in self.rows:
            if row["face"]:
                continue
            with self.subTest(row=row["name"]):
                self.assertTrue(row["face_note"].strip(),
                                "the row %s has no operator face and says nothing about why"
                                " (its note cell is %r)" % (row["name"], row["face_note"]))

    def test_the_product_reports_the_declaration_operator_by_operator(self):
        self.assertGreaterEqual(len(self.payload.get("operators") or []), 30,
                                "the exit reports %d operators" % len(self.payload.get("operators") or []))
        problems = face_problems(self.rows, self.payload)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_context_requirement_is_the_declaration_column(self):
        problems = requirement_problems(self.rows, self.payload)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_every_parameter_reports_the_ways_its_row_declares(self):
        pairs = [(row["face"], str(param.get("name", "")))
                 for row in self.rows if row["face"]
                 for param in (operator_face().get(row["face"]) or {}).get("params") or []]
        print("[T124] the parameters whose ways were judged: %d over %d row(s)"
              % (len(pairs), len([row for row in self.rows if row["face"]])))
        self.assertTrue(pairs, "not one parameter was read off the exit => this criterion spins on nothing")
        problems = param_ways_problems(self.rows, self.payload)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_an_exit_that_under_reports_one_cell_is_named_cell_by_cell(self):
        rows = [row for row in self.rows if row["face"]]
        self.assertTrue(rows, "no row declares an operator face => this arm spins on nothing")
        victim = next(row for row in rows if face_param_names(row["face"]))
        payload = copy.deepcopy(self.payload)
        entry = next(item for item in payload["operators"] if item["name"] == victim["face"])
        dropped = entry["params"].pop()
        problems = face_problems(self.rows, payload)
        print("[T124-under] the exit dropped the parameter %s of %s: %s"
              % (dropped["name"], victim["face"], " / ".join(problems)[:300]))
        self.assertTrue(problems, "an exit that under-reports one parameter went green")
        self.assertIn(victim["face"], " ".join(problems),
                      "the criterion did not name the operator whose parameter is missing: %r" % problems)
        self.assertIn(str(dropped["name"]), " ".join(problems),
                      "the criterion did not name the parameter that went missing: %r" % problems)
        victim = next(row for row in rows if row["context"] == "Session")
        payload = copy.deepcopy(self.payload)
        entry = next(item for item in payload["operators"] if item["name"] == victim["face"])
        self.assertIn("session", entry["context_requirements"],
                      "the exit does not report the session bit for %s => this arm spins on nothing"
                      % victim["face"])
        entry["context_requirements"] = [bit for bit in entry["context_requirements"]
                                         if bit != "session"]
        problems = requirement_problems(self.rows, payload)
        print("[T124-under] the exit dropped the session bit of %s: %s"
              % (victim["face"], " / ".join(problems)[:300]))
        self.assertTrue(problems, "an exit that under-reports one context bit went green")
        self.assertIn(victim["face"], " ".join(problems),
                      "the criterion did not name the row whose context bit is missing: %r" % problems)
        self.assertIn("session", " ".join(problems),
                      "the criterion did not name the bit that went missing: %r" % problems)
        victim = rows[0]
        payload = copy.deepcopy(self.payload)
        payload["operators"] = [item for item in payload["operators"]
                                if item["name"] != victim["face"]]
        problems = face_problems(self.rows, payload)
        print("[T124-under] the exit dropped the operator %s: %s"
              % (victim["face"], " / ".join(problems)[:300]))
        self.assertTrue(problems, "an exit that under-reports a whole operator went green")
        self.assertIn(victim["face"], " ".join(problems),
                      "the criterion did not name the operator that went missing: %r" % problems)
        missing = requirement_problems(self.rows, payload)
        self.assertIn(victim["face"], " ".join(missing),
                      "the context reading did not name the operator that went missing: %r" % missing)

    def test_the_third_front_end_has_no_such_entry_for_the_session_only_actions(self):
        faces = [row for row in self.rows if row["face"] and row["face_kind"] == FACE_KINDS[0]]
        self.assertTrue(faces, "no session-only row declares an operator face => this criterion spins on nothing")
        for row in faces:
            argv = [MMDM, row["face"]]
            for name in face_param_names(row["face"]):
                argv += ["--" + name, "1"]
            with self.subTest(operator=row["face"]):
                proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                                      errors="replace", cwd=ROOT)
                self.assertEqual(proc.returncode, 3,
                                 "the command line answered %d for %s (this front end has no such entry is"
                                 " 3; 'it ran and judged no' would be 1): %s"
                                 % (proc.returncode, row["face"], fold(proc.stdout + proc.stderr)))

    def test_the_two_path_row_really_has_an_entry_on_both_paths(self):
        rows = [row for row in self.rows if row["face_kind"] == FACE_KINDS[1]]
        self.assertTrue(rows, "no row declares the one name with two paths => this criterion spins on nothing")
        for row in rows:
            argv = [MMDM, row["face"]]
            for name in face_param_names(row["face"]):
                argv += ["--" + name, "1"]
            with self.subTest(operator=row["face"], path="headless"):
                proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                                      errors="replace", cwd=ROOT)
                self.assertNotEqual(proc.returncode, 3,
                                    "the command line answered %d for %s: 'this front end has no such"
                                    " entry' is 3, and this row declares that the headless path is one of"
                                    " the two it serves: %s"
                                    % (proc.returncode, row["face"], fold(proc.stdout + proc.stderr)))
            required = [str(param.get("name", "")) for param in face_parameters(row["face"])
                        if param.get("required")]
            self.assertTrue(required, "the two-path row requires nothing at all => nothing to drive with")
            required_argv = [MMDM, row["face"]]
            for name in required:
                required_argv += ["--" + name, "1"]
            with self.subTest(operator=row["face"], path="required-only"):
                proc = subprocess.run(required_argv, capture_output=True, text=True, encoding="utf-8",
                                      errors="replace", cwd=ROOT)
                self.assertEqual(proc.returncode, 2,
                                 "the command line answered %d for %s with only its required parameters:"
                                 " the headless path's own requirement has to be a refusal (2), never 'it"
                                 " ran and judged no' (1): %s"
                                 % (proc.returncode, row["face"], fold(proc.stdout + proc.stderr)))
                self.assertIn("--model", proc.stdout + proc.stderr,
                              "that refusal has to name the parameter this path needs: %s"
                              % fold(proc.stdout + proc.stderr))

    def test_the_second_list_is_gone_from_the_source(self):
        problems = second_list_problems(ROOT)
        self.assertEqual(problems, [], "the second list the declaration table replaced is back: %r"
                         % problems[:5])

    def test_every_rule_can_still_go_red_and_names_what_it_judged(self):
        rows = [dict(row) for row in self.rows]
        victim = next(row for row in rows if row["face"])
        others = set(row["face"] for row in rows if row["face"])
        self.assertIn(victim["face"], others, "the control group picked a row without a face")
        victim["face"] = victim["face"] + "_not_registered"
        problems = face_problems(rows, self.payload)
        self.assertTrue(problems, "a face nobody registered went green => this criterion spins on nothing")
        self.assertIn(victim["face"], "\n".join(problems))
        rows = [dict(row) for row in self.rows]
        victim = next(row for row in rows if row["face"] and row["context"] == "Session")
        victim["context"] = "None"
        problems = requirement_problems(rows, self.payload)
        self.assertTrue(problems, "a flipped context column went green => this criterion spins on nothing")
        self.assertIn(victim["face"], "\n".join(problems))
        self.assertIn("None", "\n".join(problems))
        payload = copy.deepcopy(self.payload)
        faceless = next((row for row in self.rows if not row["face"]), None)
        self.assertIsNotNone(faceless, "no faceless row is left in the declaration table => this arm spins"
                                       " on nothing")
        payload["operators"].append({
            "name": faceless["name"],
            "summary": faceless["doc"],
            "visible": True,
            "requires_context": True,
            "context_requirements": ["window", "session"],
            "writes_edit_data": False,
            "answer_carries_data": True,
            "params": [{"name": name, "required": True, "help": "", "values": [], "type": "text",
                        "ways": ["invoke"]}
                       for name in [cell["name"] for cell in faceless["facets"]]],
        })
        problems = face_problems(self.rows, payload)
        self.assertTrue(problems, "a faceless row masqueraded as a registered face and this criterion is"
                                   " still green => it spins on nothing")
        self.assertIn(faceless["name"], "\n".join(problems))
        stage = os.path.join(TMP, "second-list")
        shutil.rmtree(stage, ignore_errors=True)
        shutil.copytree(os.path.join(ROOT, "src"), os.path.join(stage, "src"))
        self.assertEqual(second_list_problems(stage), [],
                         "the control group (a copy of this tree) is red to begin with: this criterion has"
                         " no resolving power")
        victim_path = os.path.join(stage, "src", "gui", "session_executor.cpp")
        with open(victim_path, "a", encoding="utf-8", newline="\n") as handle:
            handle.write('\nbool %s(const std::string& command) { return !command.empty(); }\n'
                         '\nbool is_a_creating_one(const std::string& command) { return command == "%s" ||'
                         ' command == "%s"; }\n'
                         % (SECOND_LIST_MARK, CREATING_NAMES[0], CREATING_NAMES[1]))
        problems = second_list_problems(stage)
        self.assertEqual(len(problems), 2, "the scan named %r (it has to name both the second list and the"
                         " name it is known by)" % (problems,))
        self.assertIn("src/gui/session_executor.cpp", "\n".join(item[0] for item in problems))
        rows = [dict(row) for row in self.rows]
        victim = next((row for row in rows if row["face_kind"] == FACE_KINDS[1]), None)
        self.assertIsNotNone(victim, "no two-path row in the table => this arm spins on nothing")
        victim["face"] = ""
        victim["face_note"] = ""
        problems = face_problems(rows, self.payload)
        self.assertTrue(problems, "the two-path row lost its face and says nothing about it, and this"
                                  " criterion is still green")
        self.assertIn(victim["name"], "\n".join(problems))
        rows = [dict(row) for row in self.rows]
        victim = next((row for row in rows if row["face_kind"] == FACE_KINDS[1]), None)
        self.assertIsNotNone(victim, "no two-path row in the table => this arm spins on nothing")
        victim["facets"] = [dict(cell, paths=[ON_THE_HEADLESS_WAY]) for cell in victim["facets"]]
        problems = face_problems(rows, self.payload)
        joined = "\n".join(problems)
        self.assertTrue(problems, "a row that declares its name and only one of its two paths is green =>"
                                  " this criterion only judges 'the name is there'")
        self.assertIn(victim["name"], joined)
        payload = copy.deepcopy(self.payload)
        victim = next((row for row in self.rows if row["face_kind"] == FACE_KINDS[1]), None)
        self.assertIsNotNone(victim, "no two-path row in the table => this arm spins on nothing")
        entry = next(item for item in payload["operators"] if item["name"] == victim["name"])
        narrowed = [cell for cell in victim["facets"] if cell["session_values"]
                    and cell["session_values"] != cell["values"]]
        self.assertTrue(narrowed, "the two-path row declares no per-path value set => this arm spins on"
                                  " nothing")
        for param in entry["params"]:
            if param["name"] == narrowed[0]["name"]:
                param["values"] = [value for value in
                                   (narrowed[0]["session_values"] or "").split(",") if value]
        problems = face_problems(self.rows, payload)
        self.assertTrue(problems, "the registry reports another value set than the declaration column and"
                                  " the criterion is green")
        self.assertIn(narrowed[0]["name"], "\n".join(problems))


class TheCommandLineReadsThatCellTest(unittest.TestCase):

    def judged_no_argv(self):
        argv = [JUDGED_NO_OPERATOR]
        for key, value in sorted(JUDGED_NO_PARAMS.items()):
            argv += ["--" + key, value]
        return argv

    def run_cli(self, argv, env=None):
        environ = dict(os.environ)
        for name in INJECTIONS:
            environ.pop(name, None)
        environ.update(env or {})
        return subprocess.run([MMDM] + argv, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", cwd=ROOT, env=environ)

    def test_a_run_that_judged_no_is_one(self):
        proc = self.run_cli(self.judged_no_argv())
        print("[T127] mmdm %s -> rc=%d" % (" ".join(self.judged_no_argv()), proc.returncode))
        self.assertEqual(proc.returncode, JUDGED_NO,
                         "'it ran and the judgement was no' has to be 1 on this front end too:\n%s"
                         % fold(proc.stdout + proc.stderr))
        self.assertIn(FAIL_MARK, proc.stdout,
                      "the run that judged no printed no verdict line on stdout:\n%s"
                      % fold(proc.stdout + proc.stderr))

    def test_the_same_run_reported_as_a_refusal_is_two_and_prints_on_stderr(self):
        proc = self.run_cli(self.judged_no_argv(), env={INJECTION: FORCE})
        print("[T127] mmdm %s ($%s=%s) -> rc=%d"
              % (" ".join(self.judged_no_argv()), INJECTION, FORCE, proc.returncode))
        self.assertEqual(proc.returncode, REFUSED_CODE,
                         "a run that judged no, injected as a refusal, did not report 2:\n%s"
                         % fold(proc.stdout + proc.stderr))
        self.assertEqual(proc.stdout, "",
                         "a refused run printed on stdout (every refusal of this front end prints its"
                         " line on stderr):\n%s" % fold(proc.stdout))
        self.assertIn(FAIL_MARK, proc.stderr,
                      "a refused run printed no verdict line on stderr:\n%s"
                      % fold(proc.stdout + proc.stderr))


class TheBoolWriteBackIsTheTypesOwnTextTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.readings = switch_writeback_readings()
        print("[T132] one bool handed to a switch parameter was written out as %r" % (cls.readings,))

    def test_a_bool_is_written_out_as_the_canonical_text_of_that_type(self):
        problems = switch_writeback_problems(self.readings)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_write_back_that_is_not_the_canonical_text_turns_it_red_and_names_the_branch(self):
        self.assertEqual(switch_writeback_problems(self.readings), [],
                         "the positive control is not green => this counter-evidence proves nothing")
        broken = {"true": self.readings["true"], "false": self.readings["true"]}
        problems = switch_writeback_problems(broken)
        self.assertTrue(problems, "a write-back that never says 'off' stayed green")
        self.assertIn("false", " ".join(problems))
        self.assertIn("off", " ".join(problems))


class TheDeclarationCarriesATypeTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.payload = api_json_payload()
        cls.declared = declared_params(cls.payload)
        print("[T132] the exit declares %d parameter(s) over %d operator(s); the type names it uses: %r"
              % (len(cls.declared), len(cls.payload.get("operators") or []),
                 sorted(set(row[0] for row in cls.declared.values()))))

    def test_every_declared_parameter_carries_one_of_the_declared_type_names(self):
        problems = type_name_problems(self.declared)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_type_is_a_grid_of_its_own_not_a_copy_of_the_closed_values(self):
        problems = []
        closed = 0
        for entry in self.payload.get("operators") or []:
            for param in entry.get("params") or []:
                if not param.get("values"):
                    continue
                closed += 1
                if param.get("type") not in TYPE_NAMES:
                    problems.append("%s --%s has a closed value list and type %r"
                                    % (entry.get("name"), param.get("name"), param.get("type")))
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertTrue(closed, "no parameter declares a closed value list => this pair judges nothing")

    def test_every_parameter_object_carries_exactly_those_cells(self):
        problems = param_object_problems(self.payload)
        self.assertEqual(problems, [], "\n".join(problems))

    def first_parameter(self, payload):
        for entry in sorted(payload.get("operators") or [], key=lambda row: str(row.get("name"))):
            params = sorted(entry.get("params") or [], key=lambda row: str(row.get("name")))
            if params:
                return entry, params[0]
        self.fail("the exit reports no parameter object at all => no counter-evidence is possible")

    def test_a_parameter_that_lost_its_type_turns_it_red_and_names_it(self):
        broken = copy.deepcopy(self.payload)
        _entry, victim = self.first_parameter(broken)
        victim.pop("type", None)
        problems = param_object_problems(broken)
        self.assertTrue(problems, "a parameter object without a type stayed green")
        self.assertIn(str(victim.get("name")), " ".join(problems))

    def test_a_parameter_that_says_it_takes_no_value_turns_it_red_and_names_it(self):
        broken = copy.deepcopy(self.payload)
        _entry, victim = self.first_parameter(broken)
        victim["takes_value"] = False
        problems = param_object_problems(broken)
        self.assertTrue(problems, "a parameter object that says it takes no value stayed green")
        self.assertIn(str(victim.get("name")), " ".join(problems))
        self.assertIn("takes_value", " ".join(problems))

    def test_an_exit_with_no_parameter_object_at_all_turns_it_red(self):
        self.assertTrue(param_object_problems({"operators": []}),
                        "an exit with no parameter object stayed green => this criterion has no range")

    def test_a_parameter_whose_type_is_outside_the_set_turns_it_red_and_names_it(self):
        broken = dict(self.declared)
        operator, param = sorted(broken)[0]
        broken[(operator, param)] = ("undeclared",) + broken[(operator, param)][1:]
        problems = type_name_problems(broken)
        self.assertTrue(problems, "a type name outside the declared set stayed green")
        self.assertIn(param, " ".join(problems))
        self.assertIn("undeclared", " ".join(problems))


class TheGateTakesEverySpellingOfASwitchTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.payload = api_json_payload()
        cls.declared = declared_params(cls.payload)
        cls.switch_params = sorted(key for key, row in cls.declared.items() if row[0] == "switch")
        cls.type_name = cls.declared[cls.switch_params[0]][0] if cls.switch_params else "switch"
        cls.readings = switch_gate_readings(cls.payload, cls.switch_params) if cls.switch_params else {}
        print("[T132] %d switch parameter(s) x %d text(s) were read at the gate (the type that says %r)"
              % (len(cls.switch_params), len(SWITCH_SPELLINGS) + len(SWITCH_OTHER_TEXTS), cls.type_name))

    def test_the_readings_are_not_empty(self):
        self.assertTrue(self.switch_params,
                        "the exit declares no switch parameter => the switch judgement spins on nothing")
        self.assertEqual(sorted(self.readings), self.switch_params,
                         "the readings must cover every declared switch parameter")

    def test_every_declared_switch_parameter_takes_the_spellings_and_refuses_the_others(self):
        problems = switch_gate_problems(self.readings, self.type_name)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_table_missing_one_spelling_turns_it_red_and_names_it(self):
        self.assertEqual(switch_gate_problems(self.readings, self.type_name), [],
                         "the positive control is not green => this counter-evidence proves nothing")
        operator, param = self.switch_params[0]

        broken = dict((key, dict(rows)) for key, rows in self.readings.items())
        broken[(operator, param)]["yes"] = ("refused", str(REFUSED_CODE),
                                            "--%s must be a switch (on/1/true, or off/0/false/no)" % param)
        problems = switch_gate_problems(broken, self.type_name)
        self.assertTrue(problems, "a spelling that the gate refuses stayed green")
        self.assertIn("yes", " ".join(problems))
        self.assertIn("--" + param, " ".join(problems))

        broken = dict((key, dict(rows)) for key, rows in self.readings.items())
        text = SWITCH_OTHER_TEXTS[0]
        verdict, code, sentence = broken[(operator, param)][text]
        broken[(operator, param)][text] = (verdict, code, sentence.replace("/yes", ""))
        problems = switch_gate_problems(broken, self.type_name)
        self.assertTrue(problems, "a refusal that under-reports the spellings stayed green")
        self.assertIn("yes", " ".join(problems))
        self.assertIn("--" + param, " ".join(problems))


class TheHelpRendersTheTypeTheExitDeclaresTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.payload = api_json_payload()
        cls.declared = declared_params(cls.payload)
        cls.helped = {}
        cls.pages = {}
        cls.readings = []
        for entry in cls.payload.get("operators") or []:
            name = str(entry.get("name"))
            names = [str(param.get("name")) for param in entry.get("params") or []]
            proc = run_mmdm("--help", name)
            cls.pages[name] = proc.stdout
            cls.readings.append(help_reading(name, proc, names))
            cls.helped[name] = help_param_table(proc.stdout)
        counted = [(len(entry.get("params") or []), str(entry.get("name")))
                   for entry in cls.payload.get("operators") or []]
        _count, cls.cut_name = max(counted)
        cls.cut_names = [str(param.get("name"))
                         for entry in cls.payload.get("operators") or []
                         if str(entry.get("name")) == cls.cut_name
                         for param in entry.get("params") or []]
        print("[T132] the help of %d operator(s) was read; %d parameter row(s) carry a type;"
              " %d page(s) came back short; the page the counter-evidence cuts is %s (%d parameter(s))"
              % (len(cls.helped), sum(len(rows) for rows in cls.helped.values()),
                 len(short_readings(cls.readings)), cls.cut_name, len(cls.cut_names)))

    def short_pages(self):
        return short_readings(self.readings)

    def require_the_pages_are_well_formed(self):
        require_well_formed(self.readings)

    def cut_at_a_line_boundary(self):
        return "".join(self.pages[self.cut_name].splitlines(True)[:-1])

    def cut_in_the_middle_of_a_line(self):
        return self.pages[self.cut_name].rstrip("\r\n")[:-4]

    def test_every_operator_help_renders_the_type_the_exit_declares(self):
        self.require_the_pages_are_well_formed()
        problems = help_vs_exit_problems(self.declared, self.helped)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_readings_are_not_empty(self):
        self.require_the_pages_are_well_formed()
        self.assertTrue(self.declared, "the exit declares no parameter => the comparison spins on nothing")
        rows = [row for operator in self.helped for row in self.helped[operator].values()]
        self.assertTrue(rows, "no operator help rendered a parameter row at all")
        self.assertTrue(any(row[2] in TYPE_NAMES for row in rows),
                        "no help row carried a type name at all: %r" % rows[:5])

    def test_a_help_row_with_another_type_turns_it_red_and_names_the_parameter(self):
        helped = dict((name, dict(rows)) for name, rows in self.helped.items())
        operator = sorted(helped)[0]
        param = sorted(helped[operator])[0]
        required, takes_a_value, type_name = helped[operator][param]
        helped[operator][param] = (required, takes_a_value, "text" if type_name != "text" else "switch")
        problems = help_vs_exit_problems(self.declared, helped)
        self.assertTrue(problems, "a help row with another type stayed green")
        self.assertIn(param, " ".join(problems))

    def test_a_switch_parameter_row_still_renders_a_value(self):
        switches = sorted(key for key, row in self.declared.items() if row[0] == "switch")
        self.assertTrue(switches, "the exit declares no switch parameter => this criterion judges nothing")
        problems = []
        for operator, param in switches:
            row = self.helped.get(operator, {}).get(param)
            if row is None:
                problems.append("the help of %s renders no row for the switch --%s" % (operator, param))
                continue
            if not row[1]:
                problems.append("%s --%s is a switch and its row renders no value (a switch's value is"
                                " on / off)" % (operator, param))
            if row[2] != "switch":
                problems.append("%s --%s is declared a switch and its row names %r" % (operator, param, row[2]))
        print("[T132] %d switch parameter(s) read from the help, the first one: %s --%s"
              % (len(switches), switches[0][0], switches[0][1]))
        self.assertEqual(problems, [], "\n".join(problems))


    def type_cell_replaced(self, page, param, was, other):
        lines = page.splitlines(True)
        for index, line in enumerate(lines):
            parts = line.split()
            if parts[:1] == ["--" + param] and len(parts) >= 4 and parts[3] == was:
                lines[index] = line.replace(parts[3], other, 1)
                return "".join(lines)
        self.fail("no row for --%s in the page of %s: %r" % (param, self.cut_name, page[:200]))

    def test_a_complete_page_that_names_another_type_still_reds_and_names_the_parameter(self):
        page = self.pages[self.cut_name]
        param = sorted(self.helped[self.cut_name])[0]
        rendered_type = help_param_table(page)[param][2]
        other = "text" if rendered_type != "text" else "switch"
        doctored = self.type_cell_replaced(page, param, rendered_type, other)
        reading = help_reading(self.cut_name, FedReading(doctored), self.cut_names)
        self.assertEqual(reading[2], [], "this page is still a well formed reading: %r" % (reading[2],))
        helped = dict((name, dict(rows)) for name, rows in self.helped.items())
        helped[self.cut_name] = help_param_table(doctored)
        problems = help_vs_exit_problems(self.declared, helped)
        print("[T132-reading] a complete page with --%s rendered as %r: %s"
              % (param, other, " / ".join(problems)))
        self.assertTrue(problems, "a page that names another type stayed green")
        self.assertIn(param, " ".join(problems))

    def test_a_complete_reading_is_judged_well_formed(self):
        self.assertEqual(self.short_pages(), [],
                         "a complete reading was judged as short: %r" % (self.short_pages(),))
        self.require_the_pages_are_well_formed()

    def test_a_page_that_lost_its_last_row_is_named_as_this_runs_reading(self):
        page = self.cut_at_a_line_boundary()
        reading = help_reading(self.cut_name, FedReading(page), self.cut_names)
        self.assertTrue(reading[2], "a page that lost its last parameter row was judged well formed")
        report = short_reading_report(*reading)
        print("[T132-reading] the same page, cut at a line boundary:\n%s" % report)
        self.assertIn(SHORT_READING_MARK, report)
        self.assertIn(self.cut_name, report)
        self.assertIn("%d character" % len(page), report,
                      "the report has to say how many characters came back: %s" % report)
        self.assertIn(self.cut_names[-1], report,
                      "the report has to name which row is missing: %s" % report)
        self.assertNotIn("does not render the parameter", report,
                         "a short reading must not be told as the product not rendering it: %s" % report)
        with self.assertRaises(ShortReading):
            require_well_formed([reading])

    def test_a_page_cut_in_the_middle_of_a_line_is_named_as_this_runs_reading(self):
        page = self.cut_in_the_middle_of_a_line()
        reading = help_reading(self.cut_name, FedReading(page), self.cut_names)
        self.assertTrue(reading[2], "a page cut in the middle of a line was judged well formed")
        report = short_reading_report(*reading)
        print("[T132-reading] the same page, cut in the middle of a line:\n%s" % report)
        self.assertIn(SHORT_READING_MARK, report)
        self.assertIn(self.cut_name, report)
        self.assertIn("middle of a line", report)
        self.assertNotIn("does not render the parameter", report)

    def test_without_the_shape_check_the_same_short_reading_blames_the_product(self):
        page = self.cut_at_a_line_boundary()
        helped = dict((name, dict(rows)) for name, rows in self.helped.items())
        helped[self.cut_name] = help_param_table(page)
        problems = help_vs_exit_problems(self.declared, helped)
        print("[T132-reading] the same page without the shape check: %s" % " / ".join(problems))
        self.assertEqual(problems,
                         ["the help of %s does not render the parameter %s at all"
                          % (self.cut_name, self.cut_names[-1])],
                         "the short reading has to come out as today's wording without the check")
        self.assertNotIn(SHORT_READING_MARK, "\n".join(problems))


class ThePythonFaceStopsStringifyingEverythingTest(unittest.TestCase):

    CASES = (
        ("a list for an integer",
         "mmdm.execute_operator('motion_set_key', bone='head', frame=['3'])", "frame", "integer"),
        ("a list for text",
         "mmdm.execute_operator('motion_set_key', bone=['head'], frame=3)", "bone", "text"),
        ("a dict for text",
         "mmdm.execute_operator('motion_set_key', bone={'a': 1}, frame=3)", "bone", "text"),
        ("a list that is not all numbers",
         "mmdm.execute_operator('physics_probe', synthetic='three-modes', preroll=[0, 'x'])",
         "preroll", "integers"),
        ("an empty list for a comma separated one",
         "mmdm.execute_operator('physics_probe', synthetic='three-modes', preroll=[])",
         "preroll", "integers"),
    )

    def test_every_one_of_them_is_a_named_refusal(self):
        problems = []
        for label, code, param, type_name in self.CASES:
            name, exit_code, sentence = python_refusal_reading(code)
            problems += ["%s: %s" % (label, problem)
                         for problem in kind_refusal_problems(name, exit_code, sentence, param, type_name)]
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_value_whose_kind_the_type_takes_is_written_out_for_it(self):
        cli_out = os.path.join(TMP, "conversion-cli.json")
        native_out = os.path.join(TMP, "conversion-native.json")
        textual_out = os.path.join(TMP, "conversion-text.json")
        proc = run_mmdm("physics_probe", "--synthetic", "three-modes", "--frames", "3", "--bones", "0",
                        "--preroll", "0,0", "--output", cli_out)
        self.assertEqual(proc.returncode, 0, fold(proc.stdout + proc.stderr))
        native = python_refusal_reading(
            "mmdm.execute_operator('physics_probe', synthetic='three-modes', frames=3, bones=0,"
            " preroll=[0, 0], output=%r)" % native_out)
        textual = python_refusal_reading(
            "mmdm.execute_operator('physics_probe', synthetic='three-modes', frames='3', bones='0',"
            " preroll='0,0', output=%r)" % textual_out)
        self.assertEqual(native[0], "ran",
                         "a native value of a kind the type takes was refused: %r" % (native,))
        self.assertEqual(textual[0], "ran", "the canonical spelling was refused: %r" % (textual,))
        self.assertTrue(os.path.isfile(native_out) and os.path.isfile(textual_out),
                        "one of the two script faces wrote no report at all")
        self.assertEqual(sha256_of(cli_out), sha256_of(native_out),
                         "the native value [0, 0] and the command line's 0,0 gave two different products")
        self.assertEqual(sha256_of(cli_out), sha256_of(textual_out),
                         "the canonical spelling gave a different product than the command line")

    def test_the_refusal_is_not_a_silent_conversion(self):
        name, exit_code, sentence = python_refusal_reading(
            "mmdm.execute_operator('motion_set_key', bone=['head'], frame=3)")
        self.assertEqual(name, INVALID_PARAMS_CLASS, sentence)
        self.assertEqual(exit_code, "2", sentence)
        self.assertNotIn("['head']", sentence,
                         "the refusal quotes a str()ed value => the conversion still happens somewhere")

    def test_the_invoke_path_refuses_the_same_value_the_same_way(self):
        execute = python_refusal_reading("mmdm.execute_operator('motion_set_key', bone=['head'], frame=3)")
        invoke = python_refusal_reading("mmdm.invoke_operator('motion_set_key', bone=['head'], frame=3)")
        self.assertEqual(invoke, execute,
                         "the two execution paths answered one value differently: %r vs %r"
                         % (invoke, execute))
        problems = kind_refusal_problems(*invoke, "bone", "text")
        self.assertEqual(problems, [], "\n".join(problems))
