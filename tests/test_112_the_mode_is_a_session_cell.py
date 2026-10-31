#!/usr/bin/env python3
"""行数与键集合这一族（票 05 补判）：数出来的东西留在原样 —— 这里的「恰好 N 行」判的是「读数少了一条」这件坏法，行数多了不是合法改动会做的事；把字面量换成地板的做法试过，是放宽，已退回。

票 17：删了 11 条。七条「把某一格造坏之后那条判据变红」是弄坏内部读法的反证（平台答成另一个、开关落到别处、拒绝落回默认、开关进了撤销栈、工程文件带着这一格、这一格熬过工程关开、某个面读了另一格），红记在票 17 的注入表里；「真窗口上端口与脚本读同一格」是无窗口那一半的同名用例在第二个平台上的重演；「那条命令没被声明就红」是「声明的命令出现在机读出口里」的反证；「一个没人认识的名字保持同一句拒绝」与无窗口那一半的「没人认识的名字被拒且什么都没改」是同一件。重新立的条件：产品把「这一格是哪一版」做成读数里的一格。"""
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。

import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from control_port_support import run_code             # noqa: E402
from door_support import door_script  # noqa: E402
from test_13_gui_shell import gui_environment, text_of  # noqa: E402
from test_92_control_port import Port                 # noqa: E402

import tmp_root                                        # noqa: E402

TMP = tmp_root.tmp_dir("t112-session-cell")

EXPORT = "export"
REAL_TIME = "real-time"
LEGAL = (EXPORT, REAL_TIME)

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")

REFUSAL_CODE = 2
MENU_EXPORT = "mmdm_action_view_preview_export"
MENU_REAL_TIME = "mmdm_action_view_preview_real_time"
SESSION_COMMAND = "set_preview"

MMDM = os.environ.get("MMDM_EXE") or os.path.join(os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build"), "mmdm.exe")

CELL = re.compile(r"\bpreview=(\S+)")
STEP = re.compile(r"^\[STEP\] window op (\d+) (\S+) ")
ACTION = re.compile(r"\[OK\]\s+window action (\S+) .*command=(\S+)")


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


STATE_READ = "\nresult = mmdm.invoke_operator('state')['data']\n"


def ran(answer):
    return answer.get("status") == "ok"


def state_of(answer):
    block = answer.get("result")
    return block if isinstance(block, dict) else {}


def cell_of(answer):
    return str(state_of(answer).get("preview") or "")


def cell_in_json(state):
    block = state if isinstance(state, dict) else {}
    return str(block.get("preview") or "")




def default_cell_problems(label, reading, wanted):
    problems = []
    got = str(reading.get("preview") or "")
    if not got:
        problems.append("%s: the answer carries no preview cell at all: %s"
                        % (label, fold(json.dumps(reading, sort_keys=True))))
        return problems
    if got != wanted:
        problems.append("%s: the session's preview cell is %r while this platform earns %r"
                        % (label, got, wanted))
    if reading.get("has_session") is not True:
        problems.append("%s: this reading carries no session, so the cell proves nothing: %s"
                        % (label, fold(json.dumps(reading, sort_keys=True))))
    return problems


def switch_problems(label, answer, wanted):
    problems = []
    if not ran(answer):
        problems.append("%s: the switch was refused although %r is a legal name: %s"
                        % (label, wanted, fold(str(answer.get("message") or answer.get("stderr") or ""))))
    got = cell_of(answer)
    if got != wanted:
        problems.append("%s: after set_preview(%r) the cell is %r (a switch that lands nowhere is a toggle that lied)"
                        % (label, wanted, got))
    return problems


def refusal_problems(label, refused, cell, bad_name, before_cell):
    problems = []
    if not refused:
        problems.append("%s: an unknown preview name (%r) was accepted" % (label, bad_name))
        return problems
    if int(refused.get("exit_code") or 0) != REFUSAL_CODE:
        problems.append("%s: the refusal the script caught carries exit_code=%r (a refusal means nothing was"
                        " done: %d)" % (label, refused.get("exit_code"), REFUSAL_CODE))
    text = str(refused.get("text") or "")
    if bad_name not in text:
        problems.append("%s: the refusal does not name the value it got (%r): %s"
                        % (label, bad_name, fold(text)))
    for name in LEGAL:
        if name not in text:
            problems.append("%s: the refusal does not name the legal value %r: %s"
                            % (label, name, fold(text)))
    if cell != before_cell:
        problems.append("%s: the cell moved to %r after a refused name (an unknown name must not fall back to the"
                        " default, and it must not change anything): it was %r" % (label, cell, before_cell))
    return problems


def not_an_edit_problems(label, before, after):
    problems = []
    if before.get("undo_depth") != after.get("undo_depth"):
        problems.append("%s: the undo stack moved %r -> %r over a mode switch (it is NOT an edit)"
                        % (label, before.get("undo_depth"), after.get("undo_depth")))
    if before.get("undo_cursor") != after.get("undo_cursor"):
        problems.append("%s: the undo cursor moved %r -> %r over a mode switch"
                        % (label, before.get("undo_cursor"), after.get("undo_cursor")))
    return problems


def key_names(node):
    found = set()
    if isinstance(node, dict):
        for key, value in node.items():
            found.add(str(key))
            found |= key_names(value)
    elif isinstance(node, list):
        for item in node:
            found |= key_names(item)
    return found


def project_file_problems(label, document):
    problems = []
    if not isinstance(document, dict):
        return ["%s: the project file is not one JSON object: %s" % (label, fold(str(document)[:200]))]
    names = key_names(document)
    if "preview" in names:
        problems.append("%s: the project file carries a 'preview' member - the cell must not travel with the"
                        " project (the editor camera precedent: it is a way of looking, not edit data)" % label)
    for name in LEGAL:
        if name in names:
            problems.append("%s: the project file carries a member named %r (the two preview names must not appear"
                            " as members)" % (label, name))
    return problems


def same_cell_problems(label, readings):
    problems = []
    seen = {}
    for where, value in readings:
        if not value:
            problems.append("%s: the %s face read no preview cell at all" % (label, where))
            continue
        seen.setdefault(value, []).append(where)
    if len(seen) > 1:
        detail = "; ".join("%s read by %s" % (value, " / ".join(sorted(where)))
                            for value, where in sorted(seen.items()))
        problems.append("%s: the faces disagree about which preview this session is in: %s" % (label, detail))
    return problems


def api_json_problems(label, payload):
    problems = []
    block = payload.get("operators")
    if not isinstance(block, list) or not block:
        return ["%s: the exit reports no operator table at all" % label]
    entries = dict((str(entry.get("name")), entry) for entry in block if isinstance(entry, dict))
    if SESSION_COMMAND not in entries:
        problems.append("%s: the exit does not report the operator %r (it is declared, so it must be"
                        " visible here): %s" % (label, SESSION_COMMAND, sorted(entries)))
        return problems
    params = entries[SESSION_COMMAND].get("params") or []
    named = [str(p.get("name")) for p in params if isinstance(p, dict)]
    if named != ["name"]:
        problems.append("%s: %s declares the parameters %r (it takes exactly one: name)"
                        % (label, SESSION_COMMAND, named))
        return problems
    values = params[0].get("values")
    if list(values or []) != list(LEGAL):
        problems.append("%s: the closed set of %s is %r (expected %r)"
                        % (label, SESSION_COMMAND, values, list(LEGAL)))
    return problems


def probe_step(blob, op_text):
    for line in (blob or "").split("\n"):
        if op_text in line and line.startswith("[STEP]"):
            return line
    return ""


def probe_index(step_line):
    match = STEP.match(step_line or "")
    return match.group(1) if match else ""


def probe_status(blob, index):
    for line in (blob or "").split("\n"):
        if line.startswith("[STATUS] window op %s " % index) and "statusbar=" in line:
            return line
    return ""


def cell_in(text):
    match = CELL.search(text or "")
    return match.group(1) if match else ""


def run_script_entry(argv):
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name in ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_UI_LANG", "MMDM_UI_LANG_CLICKS"):
        env.pop(name, None)
    return subprocess.run([environment.exe] + list(argv), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env, cwd=ROOT)


def run_api_json():
    proc = subprocess.run([MMDM, "--api-json"], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT)
    if proc.returncode != 0:
        raise AssertionError("mmdm --api-json did not judge yes (rc=%d): %s" % (proc.returncode, text_of(proc)))
    return json.loads(proc.stdout)


SCRIPT_PRINTS_THE_CELL = (
    "import mmdm\n"
    "state = mmdm.invoke_operator('state')['data']\n"
    "print('CELL %s' % (state['preview'],))\n"
    "named = mmdm.invoke_operator('set_preview', name=state['preview'])\n"
    "result = {'account': named['log'], 'state': mmdm.invoke_operator('state')['data']}\n"
)

#   拒绝是脚本自己的事（新形状里它是 ok）：脚本把它接住，交出异常的类型、产品自己的拒绝码与那一句。
BAD_PREVIEW_CALL = (
    "try:\n"
    "    mmdm.invoke_operator('set_preview', name='nonsense')['data']\n"
    "except BaseException as exc:\n"
    "    refused = {'kind': type(exc).__name__, 'exit_code': getattr(exc, 'exit_code', None),\n"
    "               'text': str(exc)}\n"
    "else:\n"
    "    refused = {}\n"
    "result = {'refused': refused, 'state': mmdm.invoke_operator('state')['data']}\n"
)


class TheHeadlessSessionTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.port = Port(label="t112-headless")
        if cls.port.port is None:
            raise AssertionError("the window opened no control port at all: %s" % fold("\n".join(cls.port.lines)))
        answer = cls.run_script(door_script(MODEL, MOTION))
        if not ran(answer):
            raise AssertionError("the door did not run on the offscreen session: %s" % fold(json.dumps(answer)))
        cls.opened = state_of(answer)
        cls.before = state_of(cls.run_script("mmdm.invoke_operator('state')['data']"))
        cls.switched = cls.run_script("mmdm.invoke_operator('set_preview', name=%r)['data']" % REAL_TIME)
        cls.refused = cls.run_script(BAD_PREVIEW_CALL, state=False)
        cls.after = state_of(cls.run_script("mmdm.invoke_operator('state')['data']"))
        cls.project = os.path.join(TMP, "cell-not-in-file.project.json")
        if os.path.isfile(cls.project):
            os.remove(cls.project)
        saved = cls.run_script("mmdm.invoke_operator('save_project', path=%r)['data']" % cls.project)
        if not ran(saved):
            raise AssertionError("save_project did not run: %s" % fold(json.dumps(saved)))
        print("[T112] headless: after open=%s after switch=%s after refusal=%s"
              % (cls.opened.get("preview"), cell_of(cls.switched), cell_of(cls.refused)))

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    @classmethod
    def run_script(cls, code, state=True):
        return run_code(cls.port.port, "import mmdm\n" + code + (STATE_READ if state else ""))

    @classmethod
    def printed(cls, answer, marker):
        for line in (answer.get("stdout") or "").splitlines():
            if line.startswith(marker + " "):
                return line[len(marker) + 1:]
        raise AssertionError("the script printed no %s line: %s" % (marker, fold(json.dumps(answer))))


    def test_a_session_without_a_real_window_defaults_to_the_export_preview(self):
        problems = default_cell_problems("the offscreen session", self.opened, EXPORT)
        self.assertEqual(problems, [], "\n".join(problems))


    def test_the_switch_sets_the_cell(self):
        problems = switch_problems("the switch", self.switched, REAL_TIME)
        self.assertEqual(problems, [], "\n".join(problems))


    def test_an_unknown_name_is_refused_by_name_and_changes_nothing(self):
        answer = self.refused.get("result") or {}
        problems = refusal_problems("the refused name", answer.get("refused"), cell_in_json(answer.get("state")),
                                    "nonsense", REAL_TIME)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(cell_in_json(answer.get("state")), REAL_TIME, "the refused name moved the cell")


    def test_the_switch_is_not_an_edit(self):
        problems = not_an_edit_problems("the switch", self.before, self.after)
        self.assertEqual(problems, [], "\n".join(problems))


    def test_the_cell_is_not_inside_the_project_file(self):
        project = self.project
        self.assertTrue(os.path.isfile(project), "the project file was not written")
        with open(project, encoding="utf-8") as handle:
            document = json.load(handle)
        problems = project_file_problems("the project file", document)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T112] the project file's members: %s" % sorted(key_names(document)))

    def test_reopening_the_project_returns_to_the_default(self):
        answer = self.run_script("mmdm.invoke_operator('open_project', path=%r)['data']" % self.project)
        self.assertTrue(ran(answer), "open_project did not run: %s" % fold(json.dumps(answer)))
        reading = state_of(answer)
        problems = default_cell_problems("the reopened project", reading, EXPORT)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T112] after reopening the project the cell is %s (it had been switched to %s)"
              % (reading.get("preview"), REAL_TIME))


    def test_the_answer_and_the_script_read_the_same_cell(self):
        switched = self.run_script("mmdm.invoke_operator('set_preview', name=%r)['data']" % REAL_TIME)
        problems = switch_problems("the switch inside this criterion", switched, REAL_TIME)
        self.assertEqual(problems, [], "\n".join(problems))
        answer = self.run_script(SCRIPT_PRINTS_THE_CELL, state=False)
        if not ran(answer):
            raise AssertionError("the script did not run: %s" % fold(json.dumps(answer)))
        by_script = self.printed(answer, "CELL").strip()
        answer_result = answer.get("result") or {}
        lines = answer_result.get("account") or []
        self.assertEqual(len(lines), 1,
                         "the action carries %d session-account line(s) for a run that ran exactly one"
                         " session action: %r" % (len(lines), lines))
        readings = (("the state this answer carries", cell_in_json(answer_result.get("state"))),
                    ("the script's own state()", by_script))
        print("[T112] the same cell read by: %s" % (readings,))
        problems = same_cell_problems("the two faces", readings)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(by_script, REAL_TIME, "the script did not read back the switched cell")
        self.assertEqual(cell_in_json(answer_result.get("state")), REAL_TIME,
                         "the state this answer carries did not read back the switched cell")


class TheRealWindowTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.port = Port(label="t112-real-window", env={"QT_QPA_PLATFORM": "windows"})
        if cls.port.port is None:
            raise AssertionError("the real-display window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        answer = cls.run_script(door_script(MODEL, MOTION))
        if not ran(answer):
            raise AssertionError("the door did not run on the real window: %s" % fold(json.dumps(answer)))
        cls.opened = state_of(answer)
        cls.script_face = cls.run_script(SCRIPT_PRINTS_THE_CELL)
        print("[T112] real-display window: the port says %s, the window reports %s"
              % (cls.opened.get("preview"), cls.port.stdout_line))

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    @classmethod
    def run_script(cls, code, state=True):
        return run_code(cls.port.port, "import mmdm\n" + code + (STATE_READ if state else ""))

    @classmethod
    def printed(cls, answer, marker):
        for line in (answer.get("stdout") or "").splitlines():
            if line.startswith(marker + " "):
                return line[len(marker) + 1:]
        raise AssertionError("the script printed no %s line: %s" % (marker, fold(json.dumps(answer))))

    def test_a_real_window_that_can_draw_defaults_to_the_real_time_preview(self):
        problems = default_cell_problems("the real-display window", self.opened, REAL_TIME)
        self.assertEqual(problems, [], "\n".join(problems))


class TheMenuCarriesTheSameCommandTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        script = os.path.join(TMP, "the-menu-click.py")
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("import mmdm\n" + door_script(MODEL, MOTION)
                         + "mmdm.invoke_operator('trigger_action', action=%r)\n" % (MENU_REAL_TIME,))
        argv = ["python", "--profile", "none", "--script", script]
        proc = run_script_entry(argv)
        cls.blob = (proc.stdout or "") + (proc.stderr or "")
        if proc.returncode != 0:
            raise AssertionError("the window probe did not judge yes (rc=%d): %s" % (proc.returncode, fold(cls.blob)))
        cls.step = probe_step(cls.blob, "trigger_action action=" + MENU_REAL_TIME)
        cls.status = probe_status(cls.blob, probe_index(cls.step))
        cls.opened_step = probe_step(cls.blob, "add_model path=" + MODEL)
        cls.opened_status = probe_status(cls.blob, probe_index(cls.opened_step))
        cls.actions = dict(ACTION.findall(cls.blob))
        print("[T112] probe: cell in the state line=%s, in the status bar=%s, after open=%s"
              % (cell_in(cls.step), cell_in(cls.status), cell_in(cls.opened_step)))

    def test_the_two_menu_items_carry_the_one_command_name(self):
        for name in (MENU_EXPORT, MENU_REAL_TIME):
            with self.subTest(action=name):
                self.assertIn(name, self.actions,
                              "the window probe reports no menu action named %r: %s" % (name, sorted(self.actions)))
                self.assertEqual(self.actions[name], SESSION_COMMAND,
                                 "the menu action %r runs %r, not the operator %r"
                                 % (name, self.actions[name], SESSION_COMMAND))

    def test_the_state_line_and_the_status_bar_read_the_same_cell(self):
        self.assertTrue(self.step, "the probe printed no [STEP] line for the menu action")
        self.assertTrue(self.status, "the probe printed no [STATUS] line for the menu action")
        problems = same_cell_problems("the state line and the status bar",
                                      (("the state line", cell_in(self.step)),
                                       ("the status bar", cell_in(self.status))))
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(cell_in(self.step), REAL_TIME,
                         "triggering the menu action did not set the cell: %s" % fold(self.step))
        self.assertEqual(cell_in(self.opened_status), EXPORT,
                         "the same status bar did not read the default before the menu action: %s"
                         % fold(self.opened_status))

    def test_the_declared_command_is_visible_in_the_machine_readable_exit(self):
        payload = run_api_json()
        problems = api_json_problems("--api-json", payload)
        self.assertEqual(problems, [], "\n".join(problems))
        entry = [item for item in payload["operators"] if item.get("name") == SESSION_COMMAND][0]
        print("[T112] --api-json reports: %s" % json.dumps(entry, sort_keys=True))


class TheEntryParameterStillOpensWithTheSameNameTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.script = os.path.join(TMP, "prints-the-cell.py")
        with open(cls.script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(SCRIPT_PRINTS_THE_CELL)

    def test_the_entry_parameter_names_the_same_cell(self):
        proc = run_script_entry(["python", "--script", self.script, "--model", MODEL,
                                 "--motion", MOTION, "--preview", REAL_TIME])
        blob = (proc.stdout or "") + (proc.stderr or "")
        self.assertEqual(proc.returncode, 0,
                         "the entry parameter did not open the session (rc=%d): %s" % (proc.returncode, fold(blob)))
        self.assertIn("CELL " + REAL_TIME, blob,
                      "the session opened by --preview %s does not report that cell: %s" % (REAL_TIME, fold(blob)))


if __name__ == "__main__":
    unittest.main(verbosity=2)