#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""会话动作是算子。

原来 test_131 判 console 与 control port 跑同一份脚本都到 DONE；那份跨前端的等价随旧面整份删除。
今天 script entry 与 control port 各自的答案读数由本模块的 TheControlPortAnswersWithBothHalvesTest
与 test_129 判；「两端跑同一份脚本」没有单独判据，要重立时先让产品把同一格在两份答案里报出来。
"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from test_59_window_wiring import gui_environment  # noqa: E402
from test_92_control_port import Port              # noqa: E402
from api_json_support import api_json_payload      # noqa: E402
import tmp_root                                    # noqa: E402

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(BUILD, "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
TMP = tmp_root.tmp_dir("t124-session-actions")
#  这一份模块原来还带着一张读源码的会话声明表读数（TABLE + parse_rows 及其解析器）。票 12 把那几个读者搬到
#  器械自报的 SESSIONDECL 行：唯一读法是 tests/test_123_session_state_shape.py 的 read_declaration_rows，
#  表里那些列（doc / face_kind / 每个参数的路径）器械不报，靠它们下结论的那几条判据随之删掉并留了话。
SCRIPT_ENTRY = "python"

DRIVE = r'''
import mmdm

answer = mmdm.invoke_operator('set_frame', frame='5')
print('RAN', answer['ok'])
print('DATA_FRAME', answer['data']['frame'])
print('DATA_SURFACE', answer['data']['surface'])
print('TEXT', answer['log'][0][:60])
print('OLD_FACE_FRAME', mmdm.invoke_operator("state")["data"]['frame'])
print('ACCOUNT_BEFORE', mmdm.invoke_operator("state")["data"]['account_lines'])
for name, params in (('window', {}), ('screenshot', {'path': 'only-if-real-window.png'})):
    try:
        mmdm.invoke_operator(name, **params)
        print('NOT_REFUSED', name)
    except mmdm.ContextRefusedError as exc:
        print('REFUSED', name, exc.exit_code)
    except BaseException as exc:
        print('OTHER', name, type(exc).__name__)
print('ACCOUNT_AFTER', mmdm.invoke_operator("state")["data"]['account_lines'])
print('FRAME_AFTER', mmdm.invoke_operator("state")["data"]['frame'])
'''


def fold(text, limit=1400):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def fields_of(stdout):
    found = {}
    for line in (stdout or "").splitlines():
        key, sep, value = line.partition(" ")
        if sep and key.isupper():
            found.setdefault(key, []).append(value.strip())
    return found


class TheScriptDrivesTheSessionThroughTheOperatorTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        environment = gui_environment()
        os.makedirs(TMP, exist_ok=True)
        cls.script = os.path.join(TMP, "drive.py")
        with open(cls.script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(DRIVE)
        env = dict(os.environ)
        env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
        env["QT_QPA_PLATFORM"] = "offscreen"
        env["MMDM_DATA_DIR"] = os.path.join(TMP, "script-entry-data")
        for name in ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_UI_LANG", "MMDM_UI_LANG_CLICKS"):
            env.pop(name, None)
        cls.proc = subprocess.run([environment.exe, SCRIPT_ENTRY, "--script", cls.script,
                                   "--model", MODEL, "--motion", MOTION],
                                  capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT, env=env)
        cls.fields = fields_of(cls.proc.stdout)

    def test_the_run_itself_is_green(self):
        self.assertEqual(self.proc.returncode, 0, fold(self.proc.stdout + self.proc.stderr))
        self.assertIn("RAN", self.fields, "the script printed nothing the criterion can read: %s"
                      % fold(self.proc.stdout + self.proc.stderr))

    def unique(self, key):
        return sorted(set(self.fields.get(key) or []))

    def test_the_answer_carries_the_session_state_and_it_can_be_indexed(self):
        self.assertEqual(self.unique("RAN"), ["True"],
                         "the operator entry did not run in a front end that has a session: %s"
                         % fold(self.proc.stdout + self.proc.stderr))
        self.assertEqual(self.unique("DATA_FRAME"), ["5"],
                         "the data half of the answer does not say which frame it scrubbed to: %s"
                         % fold(self.proc.stdout + self.proc.stderr))
        self.assertEqual(self.unique("DATA_SURFACE"), ["script_entry"],
                         "the data half does not say which front end it came out of: %s"
                         % fold(self.proc.stdout + self.proc.stderr))
        self.assertTrue(self.unique("TEXT"), "the answer carries no text conclusion at all")

    def test_the_old_face_reads_the_same_frame(self):
        self.assertEqual(self.unique("OLD_FACE_FRAME"), ["5"],
                         "the old face and the operator face disagree about the session they just drove: %s"
                         % fold(self.proc.stdout + self.proc.stderr))

    def test_the_actions_that_name_a_window_are_refused_and_do_nothing(self):
        self.assertEqual(self.unique("REFUSED"), ["screenshot 2", "window 2"],
                         "the two window actions were not refused by name (rc=2): %s"
                         % fold(self.proc.stdout + self.proc.stderr))
        self.assertNotIn("NOT_REFUSED", self.fields)
        self.assertNotIn("OTHER", self.fields)
        self.assertEqual(self.unique("ACCOUNT_BEFORE"), self.unique("ACCOUNT_AFTER"),
                         "a refused action touched the session account: %s"
                         % fold(self.proc.stdout + self.proc.stderr))
        self.assertEqual(self.unique("FRAME_AFTER"), ["5"],
                         "a refused action moved the session: %s"
                         % fold(self.proc.stdout + self.proc.stderr))


class TheControlPortAnswersWithBothHalvesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="t124-port")
        cls.script_report = cls.ask({"op": "run_script", "script": "import mmdm\nmmdm.invoke_operator('open_model', path=%r)['data']\n"
                                                             "mmdm.invoke_operator('open_motion', path=%r)['data']\n"
                                                             % (MODEL, MOTION)})
        cls.answer = cls.ask({"op": "run_operator", "operator": "set_frame",
                              "params": {"frame": "7"}, "context": "invoke"})
        cls.refusals = dict((name, cls.ask({"op": "run_operator", "operator": name, "params": params,
                                            "context": "invoke"}))
                            for name, params in (("window", {}),
                                                 ("screenshot", {"path": "only-if-real-window.png"})))
        cls.execute_path = cls.ask({"op": "run_operator", "operator": "set_frame",
                                    "params": {"frame": "7"}, "context": "execute"})

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    @classmethod
    def ask(cls, request):
        return cls.port.ask_json(request)

    def test_the_session_was_open_for_this_request(self):
        self.assertEqual(self.script_report.get("exit_code"), 0, fold(json.dumps(self.script_report))[:600])

    def test_the_answer_carries_the_conclusion_and_the_data(self):
        answer = self.answer
        self.assertEqual(answer.get("exit_code"), 0, fold(json.dumps(answer))[:900])
        self.assertTrue(answer.get("text", "").strip(), "the answer carries no text conclusion")
        self.assertIn("set_frame", answer.get("text", ""),
                      "the text conclusion does not name the action that ran: %r" % answer.get("text"))
        data = answer.get("data")
        self.assertIsInstance(data, dict,
                              "the answer carries no data cell (it has to be one JSON object): %r"
                              % (data,))
        self.assertEqual(data.get("frame"), 7, "the data cell does not report the frame just scrubbed to")
        self.assertEqual(data.get("surface"), "control_port",
                         "the data cell does not say which front end it came out of")
        self.assertEqual(answer.get("state"), data,
                         "the envelope's own state readings and the data cell disagree about the session")

    def test_the_two_window_actions_are_refused_by_name_and_do_nothing(self):
        before = self.answer.get("state") or {}
        self.assertTrue(before, "the control group has no state readings => this criterion spins on nothing")
        for name, answer in sorted(self.refusals.items()):
            with self.subTest(operator=name):
                self.assertEqual(answer.get("exit_code"), 2,
                                 "a refusal has to be exit code 2 (nothing was done): %s"
                                 % fold(json.dumps(answer))[:900])
                self.assertIs(answer.get("refused"), True, fold(json.dumps(answer))[:900])
                self.assertTrue(answer.get("refusal", "").startswith(name + ":"),
                                "the refusal has to name the action it refused: %r" % answer.get("refusal"))
                self.assertIn("window", answer.get("refusal", ""),
                              "the refusal has to name what is missing: %r" % answer.get("refusal"))
                self.assertNotIn("data", answer,
                                 "a refused answer carries the data half: %r" % sorted(answer))
                state = answer.get("state") or {}
                self.assertEqual(state.get("account_lines"), before.get("account_lines"),
                                 "the refusal touched the session account: %s"
                                 % fold(json.dumps(answer))[:600])
                self.assertEqual(state.get("frame"), 7, "the refusal moved the session")

    def test_the_execute_path_is_no_such_entry_not_a_judgement(self):
        answer = self.execute_path
        self.assertEqual(answer.get("exit_code"), 3,
                         "the execute path has to be 'this front end has no such entry' (3), not a"
                         " judgement: %s" % fold(json.dumps(answer))[:900])


def gui_operators():
    environment = gui_environment()
    variables = dict(os.environ)
    variables["PATH"] = environment.qt_bin + os.pathsep + variables.get("PATH", "")
    variables["QT_QPA_PLATFORM"] = "offscreen"
    variables["MMDM_DATA_DIR"] = os.path.join(TMP, "api-json-data")
    for name in ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_UI_LANG", "MMDM_UI_LANG_CLICKS"):
        variables.pop(name, None)
    os.makedirs(TMP, exist_ok=True)
    proc = subprocess.run([environment.exe, "--api-json"], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", cwd=ROOT, env=variables)
    if proc.returncode != 0:
        raise AssertionError("mmdm_gui --api-json answered rc=%s: %s"
                             % (proc.returncode, fold(proc.stderr)))
    payload = json.loads(proc.stdout)
    return list(payload.get("operators") or [])


def front_end_difference_problems(headless, windowed):
    problems = []
    if not headless or not windowed:
        problems.append("one of the two exits reported no operator at all (%d / %d): this reading judges"
                        " nothing" % (len(headless), len(windowed)))
        return problems, []
    headless_names = [str(row.get("name")) for row in headless]
    windowed_names = [str(row.get("name")) for row in windowed]
    missing = [name for name in headless_names if name not in windowed_names]
    if missing:
        problems.append("the front end that has the interface layer does not report %r, and the one that"
                        " has not does: that is not a difference that layer can explain" % (missing,))
    extra = [name for name in windowed_names if name not in headless_names]
    if not extra:
        problems.append("the two front ends report the same operator names (%d of them): 'the interface"
                        " layer registers its own operators' is not readable here" % len(headless_names))
    table = dict((str(row.get("name")), row) for row in headless)
    for row in windowed:
        name = str(row.get("name"))
        if name in table and table[name] != row:
            problems.append("the operator %s is reported differently by the two front ends: %r vs %r"
                            % (name, table[name], row))
    return problems, extra


class TheInterfaceLayerRegistersItsOwnOperatorsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.headless = list(api_json_payload().get("operators") or [])
        cls.windowed = gui_operators()
        cls.problems, cls.extra = front_end_difference_problems(cls.headless, cls.windowed)
        print("[T124] %d operator(s) on the front end with no interface layer, %d on the window one,"
              " %r only there" % (len(cls.headless), len(cls.windowed), cls.extra))

    def test_the_two_front_ends_differ_by_exactly_the_interface_layers_own_operators(self):
        self.assertEqual(self.problems, [], "\n".join(self.problems))
        self.assertGreaterEqual(len(self.headless), 20,
                                "only %d operator(s) on the front end with no interface layer"
                                % len(self.headless))

    def test_the_names_that_layer_adds_are_not_on_the_front_end_that_has_no_layer(self):
        headless_names = [str(row.get("name")) for row in self.headless]
        for name in self.extra:
            with self.subTest(operator=name):
                self.assertNotIn(name, headless_names,
                                 "%s is on the front end that has no interface layer" % name)

    def test_a_name_the_other_front_end_dropped_turns_it_red_and_names_it(self):
        self.assertEqual(self.problems, [], "the control group is red to begin with")
        victim = str(self.headless[-1].get("name"))
        dropped = [row for row in self.windowed if str(row.get("name")) != victim]
        problems, _extra = front_end_difference_problems(self.headless, dropped)
        self.assertTrue(problems, "an operator the window front end quietly dropped stayed green")
        self.assertIn(victim, "\n".join(problems))

    def test_another_cell_on_a_shared_row_turns_it_red_and_names_it(self):
        victim = str(self.headless[0].get("name"))
        doctored = [dict(row, summary=str(row.get("summary")) + " (and another word)")
                    if str(row.get("name")) == victim else row for row in self.windowed]
        problems, _extra = front_end_difference_problems(self.headless, doctored)
        self.assertTrue(problems, "a shared operator reported differently by the two exits stayed green")
        self.assertIn(victim, "\n".join(problems))

    def test_two_tables_that_are_the_same_turns_it_red(self):
        problems, _extra = front_end_difference_problems(self.headless, self.headless)
        self.assertTrue(problems, "two identical operator tables stayed green: then 'the layer adds its"
                                  " own operators' is not readable")


if __name__ == "__main__":
    unittest.main(verbosity=2)
