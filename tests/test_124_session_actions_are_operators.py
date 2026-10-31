#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""会话动作是算子。

原来 test_131 判 console 与 control port 跑同一份脚本都到 DONE；那份跨前端的等价随旧面整份删除。
今天 script entry 与 control port 各自的答案读数由本模块的 TheControlPortAnswersWithBothHalvesTest
与 test_129 判；「两端跑同一份脚本」没有单独判据，要重立时先让产品把同一格在两份答案里报出来。

票 17：删了 7 条。两条只判「这一跑绿了 / 会话是开着的」的前提删掉；「两个点名窗口的动作被拒且什么都没做」
在脚本入口与在控制端口上是同一件事，留端口那条（它的读数更全：refused 格、拒绝点名、没有 data 格、状态未动）；
「那一层加进来的名字不在没有界面的那个前端上」是「两个出口恰好差那一层的算子」那条的同义反复；
三条把出口的算子表造坏（改名 / 少一个 / 一格不同 / 两张一样的表）是弄坏内部读法的反证，
它们的红记在票 17 的注入表里。重新立的条件：那三条反证对应的坏法改成产品级（改出口里的值而不是改副本里的表）。

票 21c：删了两条判拒绝那句话的措辞——「拒绝里含 window 这个词」（缺什么不判措辞；「一个点名的动作要真窗口」由算子表的
context_requirements 那一族判）与「拒绝以 <动作名>: 开头」（前缀是拼法）。「拒绝点名了它拒的是哪个动作」改成两臂之差：
被拒的两个动作给的是同形拒绝、只有动作名不同，所以「两句一模一样」就说明谁都没被点名。产品今天没有一格专门放被拒的
动作名（答案里的 op 是请求名 run_operator），所以没有具名格可判。重新立的条件：答案里出现 refusal_operator 那样一格，
那时判它等于被请求的动作名。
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
from control_port_support import run_code          # noqa: E402
from test_92_control_port import Port              # noqa: E402
from api_json_support import api_json_payload      # noqa: E402
from door_support import door_script               # noqa: E402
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


SCRATCHED_FRAME = 7
REFUSED_ACTIONS = (("window", "mmdm.invoke_operator('window')"),
                   ("screenshot", "mmdm.invoke_operator('screenshot', path='only-if-real-window.png')"))


class TheControlPortAnswersWithBothHalvesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="t124-port")
        run_code(cls.port.port, "import mmdm\n" + door_script(MODEL, MOTION))
        cls.answer = cls.asked(
            "try:\n"
            "    result['answer'] = mmdm.invoke_operator('set_frame', frame='%d')\n"
            "except Exception as exc:\n"
            "    result['error'] = type(exc).__name__\n"
            "    result['text'] = str(exc)\n" % SCRATCHED_FRAME)
        cls.refusals = dict((name, cls.asked(cls.refusal_code(call))) for name, call in REFUSED_ACTIONS)
        cls.execute_path = cls.asked(
            "try:\n"
            "    result['answer'] = mmdm.execute_operator('set_frame', frame='%d')\n"
            "except Exception as exc:\n"
            "    result['error'] = type(exc).__name__\n"
            "    result['text'] = str(exc)\n" % SCRATCHED_FRAME)

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    @classmethod
    def asked(cls, code):
        return run_code(cls.port.port, "import mmdm\n" + code).get("result") or {}

    @staticmethod
    def refusal_code(call):
        return ("result['before'] = mmdm.invoke_operator('state')['data']\n"
                "try:\n"
                "    result['answer'] = %s\n"
                "except Exception as exc:\n"
                "    result['error'] = type(exc).__name__\n"
                "    result['exit_code'] = getattr(exc, 'exit_code', 1)\n"
                "    result['text'] = str(exc)\n"
                "result['after'] = mmdm.invoke_operator('state')['data']\n" % call)

    def test_the_answer_carries_the_conclusion_and_the_data(self):
        seen = self.answer
        self.assertIn("answer", seen,
                      "the action did not run on this front end: %s" % fold(json.dumps(seen))[:900])
        log = seen["answer"].get("log") or []
        self.assertTrue(log, "the answer carries no text conclusion")
        self.assertIn("set_frame", "\n".join(str(line) for line in log),
                      "the text conclusion does not name the action that ran: %r" % (log,))
        data = seen["answer"].get("data")
        self.assertIsInstance(data, dict,
                              "the answer carries no data cell (it has to be one JSON object): %r"
                              % (data,))
        self.assertEqual(data.get("frame"), SCRATCHED_FRAME,
                         "the data cell does not report the frame just scrubbed to")
        self.assertEqual(data.get("surface"), "control_port",
                         "the data cell does not say which front end it came out of")

    def test_the_two_window_actions_are_refused_by_name_and_do_nothing(self):
        before = (self.refusals.get("window") or {}).get("before") or {}
        self.assertTrue(before, "the control group has no state readings => this criterion spins on nothing")
        for name, seen in sorted(self.refusals.items()):
            with self.subTest(operator=name):
                self.assertEqual(seen.get("exit_code"), 2,
                                 "a refusal has to carry exit code 2 (nothing was done): %s"
                                 % fold(json.dumps(seen))[:900])
                self.assertTrue(str(seen.get("text") or "").strip(),
                                "the refusal carries no line at all: %r" % (seen.get("text"),))
                self.assertNotIn("answer", seen,
                                 "a refused call hands the data half over: %r" % sorted(seen))
                after = seen.get("after") or {}
                self.assertEqual(after.get("account_lines"), before.get("account_lines"),
                                 "the refusal touched the session account: %s"
                                 % fold(json.dumps(seen))[:600])
                self.assertEqual(after.get("frame"), SCRATCHED_FRAME, "the refusal moved the session")
        refusals = dict((name, str(seen.get("text") or "")) for name, seen in self.refusals.items())
        self.assertNotEqual(refusals.get("window"), refusals.get("screenshot"),
                            "the two refusals are the same sentence word for word, so neither of them names"
                            " the action it refused: %r" % (refusals,))

    def test_the_execute_path_is_no_such_entry_not_a_judgement(self):
        seen = self.execute_path
        self.assertNotIn("answer", seen,
                         "the execute path answered: %s" % fold(json.dumps(seen))[:900])
        self.assertIn("no headless execute", str(seen.get("text") or ""),
                      "the execute path has to be 'this operator has no such entry', not a judgement: %s"
                      % fold(json.dumps(seen))[:900])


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


if __name__ == "__main__":
    unittest.main(verbosity=2)
