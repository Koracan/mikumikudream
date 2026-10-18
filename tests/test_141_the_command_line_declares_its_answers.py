#!/usr/bin/env python3
"""命令行程序自己的答案那一族：帮助 / 机读出口 / 参数类型 / 拒绝，判据读的是那些文本与声明（那个程序不链 Qt）。

搬自下列窗口侧模块（搬的是位置：类、断言、期望值一个字没动）：
  * tests/test_124_session_actions_are_operators.py: TheDeclarationIsTheOnlyPlace
  * tests/test_127_the_answer_says_it_refused.py: TheCommandLineReadsThatCell
  * tests/test_132_typed_operator_parameters.py: TheBoolWriteBackIsTheTypesOwnText, TheDeclarationCarriesAType, TheGateTakesEverySpellingOfASwitch, TheHelpRendersTheTypeTheExitDeclares, ThePythonFaceStopsStringifyingEverything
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

#   声明表那一侧的读法只有一处（tests/test_124 的 parse_rows）：这一族 import 的是那个读法，不是那份
#   源码文本，也不自己解析它。算子面那几列的对账另一侧问产品：取数口只有一处（tests/api_json_support）。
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
    """脚本出口那一次被接住的调用：脚本落在**这一份**的 scratch 里。"""
    return _python_refusal_reading_in(code, root=TMP)


def switch_gate_readings(switch_params):
    """开关那一族每段文本的结论：闸的探针脚本落在**这一份**的 scratch 里。"""
    return _switch_gate_readings_in(switch_params, root=TMP)


def switch_writeback_readings():
    """bool 写回出来的那段文本：探针脚本与它写的产物都落在**这一份**的 scratch 里。"""
    return _switch_writeback_readings_in(root=TMP)


def face_parameters(name):
    """产品对那条算子报的参数表（逐参数一个对象）；出口里没有这个名字 ⇒ 空表。

    判据**驱动**那个入口时用的参数名就是这一份：那是产品自己的声明，不是这里抄的一张表，也不是
    声明表源码文本里那一段。
    """
    return (operator_face().get(name) or {}).get("params") or []


def face_param_names(name):
    """同上，只要你那几个参数名（顺序 = 产品报的顺序）。"""
    return [str(param.get("name", "")) for param in face_parameters(name)]

class TheDeclarationIsTheOnlyPlaceTest(unittest.TestCase):
    """声明表 × 机读出口：算子面真的注册了、"要什么上下文"报的就是那一列、第二份名单不在了。"""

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
        #   没有算子面的行要**说清为什么**（撞名那一条就是这个形状）：那一格的话是一个字面量，或者
        #   表上面那份只有一份的说明符号 —— 两种都由 parse_rows 读成**那句话本身**（解符号那一步只有
        #   那一处），所以这里问的就是"这句话读得出来吗"。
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
        """逐参数那一格：声明里说"哪几条路会履行它" == 出口对那个参数报的那几个路名（按路判）。"""
        pairs = [(row["face"], str(param.get("name", "")))
                 for row in self.rows if row["face"]
                 for param in (operator_face().get(row["face"]) or {}).get("params") or []]
        print("[T124] the parameters whose ways were judged: %d over %d row(s)"
              % (len(pairs), len([row for row in self.rows if row["face"]])))
        self.assertTrue(pairs, "not one parameter was read off the exit => this criterion spins on nothing")
        problems = param_ways_problems(self.rows, self.payload)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_an_exit_that_under_reports_one_cell_is_named_cell_by_cell(self):
        """反证：机读出口**少报一格** ⇒ 对账必须红，并点名是哪一行、哪一格。

        三条臂各少一格：一条算子的一个参数 / 一条算子的一位上下文 / 整条算子。产品那一侧一个字节都
        不动（少报的那一份是判据自己的副本），所以这条反证判的就是"那几条等号真的判得动"：
        两条边都从同一个地方读出来的等号，这里一条也红不了。
        """
        rows = [row for row in self.rows if row["face"]]
        self.assertTrue(rows, "no row declares an operator face => this arm spins on nothing")
        #   ① 少报一个参数。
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
        #   ② 少报一位上下文。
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
        #   ③ 少报整条算子。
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
        """命令行那个程序里，**只有交互那一半**的那些动作一条也不是"跑了但判定否"：是"这个前端没有这条入口"。"""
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
        """**按路**：一个名字两条路那一行在命令行那个程序里**有**入口（不是"没有这条入口"），
        而它自己那一条路的要求（--model）照样是具名的拒绝。

        这两条合起来才是"两条路都在"：把无头那一半拿掉 ⇒ 这里是 3（而不是"跑了但判定否"）；
        把交互那一半拿掉 ⇒ 上面那一条行为判据（本票的新模块）红。
        """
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
            #   这一条路**自己**需要的那几个参数（这一行说"两条路都真的需要"的那几个之外的那些）：
            #   给了别的、就是没给 --model ⇒ 具名拒绝（rc=2），而"拒绝"不是"判定否"（rc=1）。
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
        #   反证一：把某一行的算子面改成一个不存在的名字 ⇒ 必须点名那一行。
        rows = [dict(row) for row in self.rows]
        victim = next(row for row in rows if row["face"])
        others = set(row["face"] for row in rows if row["face"])
        self.assertIn(victim["face"], others, "the control group picked a row without a face")
        victim["face"] = victim["face"] + "_not_registered"
        problems = face_problems(rows, self.payload)
        self.assertTrue(problems, "a face nobody registered went green => this criterion spins on nothing")
        self.assertIn(victim["face"], "\n".join(problems))
        #   反证二：把某一行的上下文那一列翻过来 ⇒ 必须点名那一行报的那几位。
        rows = [dict(row) for row in self.rows]
        victim = next(row for row in rows if row["face"] and row["context"] == "Session")
        victim["context"] = "None"
        problems = requirement_problems(rows, self.payload)
        self.assertTrue(problems, "a flipped context column went green => this criterion spins on nothing")
        self.assertIn(victim["face"], "\n".join(problems))
        self.assertIn("None", "\n".join(problems))
        #   反证三：让一行**没有算子面**的名字在注册表里冒充成"这一行的算子"（声明带数据 + 参数表相同）
        #   ⇒ 必须点名那一行（撞名那一条只许是表里声明的那一种）。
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
        #   反证四：把旧那份名单写回一个前端（同一行两个名字 + 那个名字本身）⇒ 扫描必须点名那一处。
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
        #   反证五：把"一个名字两条路"那一行的算子面改回**空**（撞名那条说明已经不在了，所以它现在
        #   是一句没说清的沉默）⇒ 必须点名那一行 —— 收口之后这一行再也不能没有面。
        rows = [dict(row) for row in self.rows]
        victim = next((row for row in rows if row["face_kind"] == FACE_KINDS[1]), None)
        self.assertIsNotNone(victim, "no two-path row in the table => this arm spins on nothing")
        victim["face"] = ""
        victim["face_note"] = ""
        problems = face_problems(rows, self.payload)
        self.assertTrue(problems, "the two-path row lost its face and says nothing about it, and this"
                                  " criterion is still green")
        self.assertIn(victim["name"], "\n".join(problems))
        #   反证六：把那一行的**两条路**改成只有一条（每个参数都标成"只有无头那条路会履行它"：
        #   名字还在、面还在，而这一行说的事情已经不是"一个名字两条路"了）⇒ 必须点名那一行。
        rows = [dict(row) for row in self.rows]
        victim = next((row for row in rows if row["face_kind"] == FACE_KINDS[1]), None)
        self.assertIsNotNone(victim, "no two-path row in the table => this arm spins on nothing")
        victim["facets"] = [dict(cell, paths=[ON_THE_HEADLESS_WAY]) for cell in victim["facets"]]
        problems = face_problems(rows, self.payload)
        joined = "\n".join(problems)
        self.assertTrue(problems, "a row that declares its name and only one of its two paths is green =>"
                                  " this criterion only judges 'the name is there'")
        self.assertIn(victim["name"], joined)
        #   反证七：把这一行声明的闭集那一格改坏（出口报的必须是**声明表那一列**）⇒ 必须点名那一个
        #   参数（"这一行收哪几个取值"是声明自己的读数，不是措辞）。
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
    """命令行那一面：同一个二进制上判定否是 1、拒绝是 2，而且拒绝那一行不在 stdout 上。"""

    def judged_no_argv(self):
        argv = [JUDGED_NO_OPERATOR]
        for key, value in sorted(JUDGED_NO_PARAMS.items()):
            argv += ["--" + key, value]
        return argv

    def run_cli(self, argv, env=None):
        environ = dict(os.environ)
        for name in INJECTIONS:        # 判据不继承跑它那台机器上的注入：每一格点名给或不给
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
        #   反证臂（产品那一层，"把一条判定否改成拒绝 ⇒ 红"）：开关让那一跑**冒充**拒绝，于是同一个
        #   二进制的同一个命令报 2，而且那一行走 stderr（拒绝那一档的流）。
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
    """开关那一类值的**写回**：一个 bool 写成哪段文本只有一处（那个类型），写出来的是它的规范文本。"""

    @classmethod
    def setUpClass(cls):
        cls.readings = switch_writeback_readings()
        print("[T132] one bool handed to a switch parameter was written out as %r" % (cls.readings,))

    def test_a_bool_is_written_out_as_the_canonical_text_of_that_type(self):
        problems = switch_writeback_problems(self.readings)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_write_back_that_is_not_the_canonical_text_turns_it_red_and_names_the_branch(self):
        #   反证（纯函数那一层）：两支都写成同一段文本（= 写回只认一支的那种坏法）⇒ 必须红并点名那一支。
        self.assertEqual(switch_writeback_problems(self.readings), [],
                         "the positive control is not green => this counter-evidence proves nothing")
        broken = {"true": self.readings["true"], "false": self.readings["true"]}
        problems = switch_writeback_problems(broken)
        self.assertTrue(problems, "a write-back that never says 'off' stayed green")
        self.assertIn("false", " ".join(problems))
        self.assertIn("off", " ".join(problems))


class TheDeclarationCarriesATypeTest(unittest.TestCase):
    """出口那一份参数表：每个参数一个 `type`，取值落在那一份闭集里。"""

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
        #   类型与**闭集**是两格：闭集非空的参数（edit_pose 的 component 那一类）照样是那六个之一，
        #   而闭集那一格照旧报它自己那几个名字（两格不互相顶替）。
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
        """出口里一个参数对象就是那几格：**没有**"收不收值"那一格（它恒真，恒真的东西不是信息）。

        这一条是"那一格恒真"删掉之后的**替代事实**：每条参数都收一个值，收的是哪一类由 type 答 ——
        所以判两件事：对象那几格是定死的那几格（没有一格说得出"它不要值"），且类型那一格非空。
        """
        problems = param_object_problems(self.payload)
        self.assertEqual(problems, [], "\n".join(problems))

    def first_parameter(self, payload):
        """挑一条参数（算子名字序的第一条）：反证拿它当受害者。"""
        for entry in sorted(payload.get("operators") or [], key=lambda row: str(row.get("name"))):
            params = sorted(entry.get("params") or [], key=lambda row: str(row.get("name")))
            if params:
                return entry, params[0]
        self.fail("the exit reports no parameter object at all => no counter-evidence is possible")

    def test_a_parameter_that_lost_its_type_turns_it_red_and_names_it(self):
        #   反证（纯函数那一层）：某条参数**没有**类型那一格 ⇒ 必须红并点名那个参数
        #   （"它收什么"没有第二处可答）。
        broken = copy.deepcopy(self.payload)
        _entry, victim = self.first_parameter(broken)
        victim.pop("type", None)
        problems = param_object_problems(broken)
        self.assertTrue(problems, "a parameter object without a type stayed green")
        self.assertIn(str(victim.get("name")), " ".join(problems))

    def test_a_parameter_that_says_it_takes_no_value_turns_it_red_and_names_it(self):
        #   反证（纯函数那一层）：把那一格**塞回**出口（"它不收值"）⇒ 必须红并点名那个参数。
        broken = copy.deepcopy(self.payload)
        _entry, victim = self.first_parameter(broken)
        victim["takes_value"] = False
        problems = param_object_problems(broken)
        self.assertTrue(problems, "a parameter object that says it takes no value stayed green")
        self.assertIn(str(victim.get("name")), " ".join(problems))
        self.assertIn("takes_value", " ".join(problems))

    def test_an_exit_with_no_parameter_object_at_all_turns_it_red(self):
        #   空集必须红：一份一个参数都没有的出口，这一条没有射程。
        self.assertTrue(param_object_problems({"operators": []}),
                        "an exit with no parameter object stayed green => this criterion has no range")

    def test_a_parameter_whose_type_is_outside_the_set_turns_it_red_and_names_it(self):
        #   反证（纯函数那一层）：出口报一个闭集外的名字（或者干脆没报）⇒ 必须红并点名那个参数。
        broken = dict(self.declared)
        operator, param = sorted(broken)[0]
        broken[(operator, param)] = ("undeclared",) + broken[(operator, param)][1:]
        problems = type_name_problems(broken)
        self.assertTrue(problems, "a type name outside the declared set stayed green")
        self.assertIn(param, " ".join(problems))
        self.assertIn("undeclared", " ".join(problems))


class TheGateTakesEverySpellingOfASwitchTest(unittest.TestCase):
    """声明为开关的每一条参数：那一类值的八个拼法都收下、别的都拒掉，拒词点名参数并报全那些拼法。

    这一类值的拼法属于**类型**（住在 core 层，声明里那一格因此是空的），所以这一条判的是
    "闸收的集合" = "那个类型收的集合"，期望值取自这一类值的承诺（见 SWITCH_SPELLINGS），
    不取自被测实现。
    """

    @classmethod
    def setUpClass(cls):
        cls.declared = declared_params(api_json_payload())
        cls.switch_params = sorted(key for key, row in cls.declared.items() if row[0] == "switch")
        cls.type_name = cls.declared[cls.switch_params[0]][0] if cls.switch_params else "switch"
        cls.readings = switch_gate_readings(cls.switch_params) if cls.switch_params else {}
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
        #   反证（纯函数那一层，两根臂）：①某条参数上的一个拼法被读成"闸拒了"；②拒词那一句里少报一个
        #   拼法。两根臂都必须红、并点名那段文本。产品那一侧的同一条反证（把 src/core/switch.cpp 那张
        #   表改窄一个拼法再构建）记在票面的 Comments 里 —— 真跑真撤。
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
    """同一个名字在帮助与机读出口上：帮助那一列**从那一处**渲染，不是第二份手抄的类型表。

    **在让这两份读数决定判决之前先问一句：读回来的那一页自己成形吗**（票 14）。两条现场
    （`--help ik_takeover_probe` 回来 0 字符而 rc=0；`--help collapse` 少了 `pmx_ik_fold`）
    说明短了一截的读数会被这条判据说成"产品没渲染那个参数"—— 一次**读数事故**被说成了**产品缺陷**。
    所以对账之前先过一遍 `help_reading`（那一处住在 tests/api_json_support.py，test_84 那一族读的是
    同一份），不成形时判词点名的是**这一趟读回来的读数**，一个字都不许说产品。
    """

    @classmethod
    def setUpClass(cls):
        cls.payload = api_json_payload()
        cls.declared = declared_params(cls.payload)
        cls.helped = {}
        cls.pages = {}
        #   每一页只读一次，并且**当场**判它自己的形状（读数一次读完就是这个类的形状）。
        cls.readings = []
        for entry in cls.payload.get("operators") or []:
            name = str(entry.get("name"))
            names = [str(param.get("name")) for param in entry.get("params") or []]
            proc = run_mmdm("--help", name)
            cls.pages[name] = proc.stdout
            cls.readings.append(help_reading(name, proc, names))
            cls.helped[name] = help_param_table(proc.stdout)
        #   反证拿哪一页来剪：声明参数最多的那一个（那一页的最后一行一定是一条参数行）。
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
        """这一趟读回来的那几页里**短了一截**的（空 = 每一页都成形）。"""
        return short_readings(self.readings)

    def require_the_pages_are_well_formed(self):
        """读数自己的形状：不成形就点名"这一趟读回来的 help 页短了一截"，不判产品（票 14）。"""
        require_well_formed(self.readings)

    def cut_at_a_line_boundary(self):
        """真读数剪短一截：最后一个参数那一行**整行丢掉**，其余逐字不变。

        剪的位置与那条现场一样（`collapse` 少了最后一个参数）—— 剪的是**读数**，不是产品：这台机器上
        没法让产品真的吐一份短页（那正是这一票的现场形状：复现不出来），所以"截短"由判据自己按字节做。
        """
        return "".join(self.pages[self.cut_name].splitlines(True)[:-1])

    def cut_in_the_middle_of_a_line(self):
        """剪在一行中间：末行没有换行结尾（字节流被截断的另一种落点）。"""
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
        #   反证（纯函数那一层）：把帮助表里某一格换掉 ⇒ 对账那一条必须红并点名那个参数。
        #   **产品真的渲染错了**时这条路照旧红：成形检查只管读数自己的形状，这一条判的是产品渲染的
        #   那一格与出口那一格是不是同一个名字（里面有些"不对"不是读数能造出来的）。
        helped = dict((name, dict(rows)) for name, rows in self.helped.items())
        operator = sorted(helped)[0]
        param = sorted(helped[operator])[0]
        required, takes_a_value, type_name = helped[operator][param]
        helped[operator][param] = (required, takes_a_value, "text" if type_name != "text" else "switch")
        problems = help_vs_exit_problems(self.declared, helped)
        self.assertTrue(problems, "a help row with another type stayed green")
        self.assertIn(param, " ".join(problems))

    def test_a_switch_parameter_row_still_renders_a_value(self):
        """开关型参数也收一个值（on / off）：它那一行照旧写 `<value>`，不是 `(flag)`。

        "开关"那一类值不是"不用给值"：光给名字是那一类值的 on 那一段文本（关写 =off），而那一对拼法
        属于**类型**。所以帮助里不存在"只给名字不取值"的参数行 —— 这一条读的是**产品自己的声明**
        （出口说哪些参数是 switch），不手抄名录；一条 switch 都没有时这一条没有射程（红）。
        bake 的 --physics / --stamp 就在这一份名录里。
        """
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

    # ---- 反证（票 14）：读数被剪短一截 ----

    def type_cell_replaced(self, page, param, was, other):
        """把这一页里 `--param` 那一行的**类型那一格**换掉（这一页仍然是一条完整的读数）。"""
        lines = page.splitlines(True)
        for index, line in enumerate(lines):
            parts = line.split()
            if parts[:1] == ["--" + param] and len(parts) >= 4 and parts[3] == was:
                lines[index] = line.replace(parts[3], other, 1)
                return "".join(lines)
        self.fail("no row for --%s in the page of %s: %r" % (param, self.cut_name, page[:200]))

    def test_a_complete_page_that_names_another_type_still_reds_and_names_the_parameter(self):
        """**成形检查不许吃掉真红**：一份**完整**的读数里把某一格类型名改掉 ⇒ 对账那一条照旧红并点名它。

        这就是「产品真的渲染错了」那一侧：成形检查只判读数自己的形状，所以一份成形的读数**照样**要
        与出口那一条声明对得上。
        """
        page = self.pages[self.cut_name]
        param = sorted(self.helped[self.cut_name])[0]
        #   这一格读的是**这一页自己**渲染的类型名（不是读回来的那张表）：产品真渲染错了时，
        #   这条臂照样作数 —— 它要的只是"把这一页的那一格换成另一个名字"。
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
        """控制组：**真读数**必须成形（不然成形检查本身就是个噪声源：它会把好读数也拦下来）。"""
        self.assertEqual(self.short_pages(), [],
                         "a complete reading was judged as short: %r" % (self.short_pages(),))
        self.require_the_pages_are_well_formed()          # 不抛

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
        """**今天的样子**（反证的另一半）：拿掉成形检查、把同一份短读数直接交给对账那一条 ⇒
        判词说"产品没渲染那个参数"。这就是这一票要改的那句话 —— 它不是产品缺陷，是读数事故。"""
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
    """收不下的值具名拒绝；收得下的原生值写成规范文本，且与命令行产出同一份产品。"""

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
        #   正控：原生值写出来的那一段规范文本与"自己写下来的那段文本"与命令行给的那一段，三条路
        #   跑出**同一份产品**（报告逐字节相同）—— 判的是"转换是忠实的"，不是措辞。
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
        #   旧行为是 str() 之后照跑（['head'] 会变成一根骨名）：那样一来这一跑会往下走，答案是别的
        #   结论。判的是**结论的分类**（具名拒绝 + 码 2），而且那一句里不许出现被 str() 过的值。
        name, exit_code, sentence = python_refusal_reading(
            "mmdm.execute_operator('motion_set_key', bone=['head'], frame=3)")
        self.assertEqual(name, INVALID_PARAMS_CLASS, sentence)
        self.assertEqual(exit_code, "2", sentence)
        self.assertNotIn("['head']", sentence,
                         "the refusal quotes a str()ed value => the conversion still happens somewhere")

    def test_the_invoke_path_refuses_the_same_value_the_same_way(self):
        #   同一个值在**另一条执行路径**（invoke）上也是同一个结论：类型那一问排在分路之前，
        #   所以两条路的类、码与那一句都相同。
        execute = python_refusal_reading("mmdm.execute_operator('motion_set_key', bone=['head'], frame=3)")
        invoke = python_refusal_reading("mmdm.invoke_operator('motion_set_key', bone=['head'], frame=3)")
        self.assertEqual(invoke, execute,
                         "the two execution paths answered one value differently: %r vs %r"
                         % (invoke, execute))
        problems = kind_refusal_problems(*invoke, "bone", "text")
        self.assertEqual(problems, [], "\n".join(problems))
