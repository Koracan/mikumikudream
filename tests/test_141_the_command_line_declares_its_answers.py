#!/usr/bin/env python3
"""票 09 削过：删了13 条只做反证（把某一格改坏）+ 1 条读数非空的材料臂；留下的十九条判的是声明表就是唯一来源、三格退出码、类型格、开关拼法、帮助渲染类型、以及 Python 面不再把一切串化。正控的反证今天由注入的坏法给（票面那张表），要重新立一条只做反证的用例，先答它拦住的是哪件真事。
"""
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
from test_124_session_actions_are_operators import MMDM, fold  # noqa: E402
from test_123_session_state_shape import read_declaration_rows  # noqa: E402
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


#  这一份读数不再是「声明表的文本」，而是器械自报的 SESSIONDECL 行（唯一读法在
#  tests/test_123_session_state_shape.py）。器械报 name / kind / context / creates / face / params（这一行有
#  几个参数）/ impl；doc、face_kind、每个参数各自的路径它不报 —— 靠那几列下结论的几条判据在票 12 里删掉
#  并留了话（见下面 those classes' 注释）。
BITS_OF_CONTEXT = {"None": ["window"], "Session": ["window", "session"]}


def face_problems(rows, payload):
    """这一行装出来的算子面必须在产品自报的那张表里，而且参数条数一样。"""
    declared = dict((entry["name"], entry) for entry in payload.get("operators") or [])
    problems = []
    for row in rows:
        if not row["face"]:
            continue
        entry = declared.get(row["face"])
        if entry is None:
            problems.append("the row %s declares the operator face %s and the registry does not have it"
                            % (row["name"], row["face"]))
            continue
        if len(entry.get("params") or []) != row["params"]:
            problems.append("the operator %s reports %d parameter(s) and its row declares %d -- the same"
                            " row, so the two counts have to be one count"
                            % (row["face"], len(entry.get("params") or []), row["params"]))
    return problems


def requirement_problems(rows, payload):
    """context 那一列（None / Session）与注册表报的 context_requirements 是同一件事的两种说法。"""
    declared = dict((entry["name"], entry) for entry in payload.get("operators") or [])
    problems = []
    for row in rows:
        if not row["face"]:
            continue
        entry = declared.get(row["face"])
        if entry is None:
            problems.append("the operator %s is not in the exit at all" % row["face"])
            continue
        want = sorted(BITS_OF_CONTEXT[row["context"]])
        got = sorted(entry.get("context_requirements") or [])
        if want != got:
            problems.append("the operator %s reports the context requirements %r; its row declares %s"
                            " (which means %r)" % (row["face"], got, row["context"], want))
        elif bool(entry.get("requires_context")) != bool(want):
            problems.append("the operator %s reports requires_context=%r and its row declares %s"
                            % (row["face"], entry.get("requires_context"), row["context"]))
    return problems


def face_parameters(name):
    return (operator_face().get(name) or {}).get("params") or []


def face_param_names(name):
    return [str(param.get("name", "")) for param in face_parameters(name)]

class TheDeclarationIsTheOnlyPlaceTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.rows = read_declaration_rows()
        cls.payload = api_json_payload()

    def test_the_product_reports_the_declaration_operator_by_operator(self):
        self.assertGreaterEqual(len(self.payload.get("operators") or []), 30,
                                "the exit reports %d operators" % len(self.payload.get("operators") or []))
        problems = face_problems(self.rows, self.payload)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_context_requirement_is_the_declaration_column(self):
        problems = requirement_problems(self.rows, self.payload)
        self.assertEqual(problems, [], "\n".join(problems))

#  test_every_parameter_reports_the_ways_its_row_declares 已删（票 12）：它把「这个参数这一行给了哪几条路」
#  对着声明表那一列逐参数比。器械自报的 SESSIONDECL 行只报「这一行有几个参数」，每个参数各自的路径不在任何
#  读数里 —— 那一列判不了。现在由谁拦：参数本身（名字、必填、类型、取值）由 ENTRY_PARAM 行与产品 --help 两向
#  对账（test_87 / test_88 / test_132），一个算子声明了哪几条路由注册表自己的 ways 那一格报（test_142），而
#  「这一行把哪个参数限定在哪条路上」从此没人守。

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
