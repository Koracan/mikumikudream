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

    def test_the_table_is_read_at_all(self):
        self.assertGreaterEqual(len(self.rows), 20,
                                "only %d rows were read out of the declaration table => everything below"
                                " would spin on nothing" % len(self.rows))
        faces = [row["face"] for row in self.rows if row["face"]]
        self.assertGreaterEqual(len(faces), 15, "the table declares only %d operator faces" % len(faces))
        self.assertEqual(len(set(faces)), len(faces), "two rows declare the same operator face: %r" % faces)
        #  「没有算子面的那一行写了为什么」不再单独判：器械那一格是算子面名或者 '-'，而 '-' 的定义就是这一行
        #  写了一句为什么（同一条事实的第二个来源不该再判一遍）。还判得动的是：这一列真的有人用 '-'。
        faceless = [row for row in self.rows if not row["face"]]
        self.assertTrue(faceless, "not one row reports no operator face ('-'): the face column would then"
                                  " judge only the rows that have one")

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
        self.assertIn("%d" % victim["params"], " ".join(problems),
                      "the criterion did not name the count its row declares: %r" % problems)
        victim = next(row for row in rows if row["face"] and row["context"] == "Session")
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

#  test_the_third_front_end_has_no_such_entry_for_the_session_only_actions 已删（票 12）：它按声明表里
#  「这一行有没有两条路」那一列挑出只有会话面的行，再拿命令行逐条问 rc=3。那一列（face_kind）器械不报，判据
#  也不许再读源码去拿它。现在由谁拦：一个算子在这个前台是不是一条入口，由 test_143 / test_144 的链接集合
#  （哪一份被链进哪个目标）与产品自己的 --help 说；「会话面才有的那些动作在命令行上不是入口」今天
#  没有一条按 rc 逐条问的判据（随 test_131 整份删除一起消失），要重新立就按本表的 face 列与退出码重造。

#  test_the_two_path_row_really_has_an_entry_on_both_paths 已删（票 12）：同一列，同一条理由。现在由谁拦：
#  「一个名字两条路」这一件事由 test_132 的 typed parameters 一族按 --help 与 --api-json 的两向对账判，
#  每个参数在哪条路上收下什么值同样在那里判（help_vs_exit_problems）。

#  test_the_second_list_is_gone_from_the_source 已删（票 12）：它在 src/ 全树里找「第二份名单」的形迹（哪个
#  文件里同时出现两个创建会话的动作名）。判不了：那是源码文本。现在由谁拦：名单本身只有一处来源 —— 会话声明
#  由 session_state_shape_test 自报，一个动作做什么由 test_124 / test_125 的答案读数判；「没有第二
#  份手抄名单」这件事从此没有判据盯着（判据不读源码，就没有「还有第二处拼法」这个读数）。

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
#  这一条原来还有三条反证：一行没有算子面的行冒充成一个注册过的面（它靠 doc / 参数表 / ways 三样比对才认
#  得出）、一份「第二份名单」被写进一次性的 src/ 副本、以及两条路那一行的每个参数路径。前两条靠的是器械不报
#  的列与 src/ 的文本，第三条靠的参数路径也不在任何读数里 —— 三条随票 12 删掉，上面那条
#  test_every_parameter_reports_the_ways_its_row_declares 的注释写着它们原来各拦什么、现在由谁拦。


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
