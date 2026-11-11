#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一段代码在一台没有窗口的宿主上真跑：它读并推动那台宿主自己的会话，同一段代码在两台宿主上给出
同一个结论，一条能力按名被拒绝，而一段跑不完的代码被 kill 收掉、kill 的那次往返穿得过被占住的线程。"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import json
import os
import sys
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root                                   # noqa: E402
from control_port_support import SCRIPT_ANSWER_FIELDS, kill_the_wire, run_code   # noqa: E402
from test_92_control_port import Port             # noqa: E402
import test_135_the_windowless_host_edits as windowless   # noqa: E402
from door_support import door_script              # noqa: E402

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
TMP = tmp_root.tmp_dir("t138-run-script-without-a-window")

PREVIEW = "export"
SCRUB_TO = 6

LAYER_MARK = "window layer"
NOT_FOUND_MARK = "No module named"
UNKNOWN_OPERATOR_MARK = windowless.UNKNOWN_OPERATOR_MARK
MISSING_WINDOW_MARK = windowless.MISSING_WINDOW_MARK
FAIL_MARK = "[FAIL] "
UI_MODULE = "mmdm_gui"
CAPABILITY_ACTION = "window"

OPEN_STEPS = ("import mmdm\n" + door_script(MODEL, MOTION)
              + "mmdm.invoke_operator('set_preview', name=%r)['data']\n" % PREVIEW)
READ_STEPS = ("mmdm.invoke_operator('set_frame', frame=%d)['data']\n"
              "answer = mmdm.invoke_operator('state')['data']\n"
              "print('BONES', answer['bones'])\n"
              "print('FRAME', answer['frame'])\n"
              "print('END', answer['end_frame'])\n"
              "print('PREVIEW', answer['preview'])\n"
              "print('MODEL', answer['model_path'])\n"
              "print('EDIT', answer['edit_identity'])\n" % (SCRUB_TO,))

FULL_SCRIPT = OPEN_STEPS + READ_STEPS

# 预览初值由宿主决定（窗口那一台启动时显式切到实时预览），所以两台宿主的会话起跑线本来就不同
PRELUDE = OPEN_STEPS
PRIMARY_SCRIPT = "import mmdm\n" + READ_STEPS

STATE_SCRIPT = ("import mmdm\n"
                "result['state'] = mmdm.invoke_operator('state')['data']\n")

CAPABILITY_SCRIPT = ("import mmdm\n"
                     "print('START')\n"
                     "try:\n"
                     "    import %s\n"
                     "    print('IMPORTED %s')\n"
                     "except ImportError as exc:\n"
                     "    print('IMPORT_REFUSED %%s' %% exc)\n"
                     "try:\n"
                     "    mmdm.invoke_operator(%r)\n"
                     "    print('RAN %s')\n"
                     "except mmdm.UnknownOperatorError as exc:\n"
                     "    print('ACTION_ABSENT %%s' %% exc)\n"
                     "print('END')\n"
                     % (UI_MODULE, UI_MODULE, CAPABILITY_ACTION, CAPABILITY_ACTION))

# 打进死循环之前先落一个盘上的标记：标记出现 = 这一跑真的进了循环，之后才轮得到 kill
SPIN_SCRIPT = ("import pathlib\n"
               "pathlib.Path(%r).write_text('spinning')\n"
               "while True:\n"
               "    pass\n")
WAIT_FOR_THE_LOOP = 2000000


def fold(text, limit=600):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def as_int(value, default=-1):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def bare(text):
    stripped = (text or "").strip()
    return stripped[len(FAIL_MARK):].strip() if stripped.startswith(FAIL_MARK) else stripped


def printed_cells(text):
    found = {}
    for line in (text or "").splitlines():
        name, _, value = line.partition(" ")
        if name.isupper():
            found[name] = value.strip()
    return found


def state_of(port):
    answer = run_code(port, STATE_SCRIPT)
    if answer.get("status") != "ok":
        raise AssertionError("the host could not read its own session state: %s"
                             % fold(answer.get("message")))
    return (answer.get("result") or {}).get("state") or {}


def live_session_problems(script_answer, port_state, empty_state):
    problems = []
    if script_answer.get("status") != "ok":
        problems.append("the script on a host with no window did not run (status=%r): %s"
                        % (script_answer.get("status"), fold(script_answer.get("message"))))
        return problems
    cells = printed_cells(script_answer.get("stdout"))
    wanted = (("BONES", "bones"), ("FRAME", "frame"), ("END", "end_frame"),
              ("PREVIEW", "preview"), ("MODEL", "model_path"), ("EDIT", "edit_identity"))
    for name, cell in wanted:
        if name not in cells:
            problems.append("the script printed no %s line (so 'the script read the session' cannot be"
                            " told apart from 'the script did not run'): %s"
                            % (name, fold(script_answer.get("stdout"))))
            continue
        if cells[name] != str(port_state.get(cell)):
            problems.append("the script reads %s=%s while the same host answers %s=%r over its port:"
                            " the script is not looking at this host's own session"
                            % (name, cells[name], cell, port_state.get(cell)))
    #   起跑线：这台宿主生在空工程上（会话站得住、0 份模型），所以下面读到的装载只能是这个脚本装进去的。
    if empty_state.get("has_model") or as_int(empty_state.get("instances")) != 0 or as_int(empty_state.get("bones")) != 0:
        problems.append("the session already held a model before this script ran (has_model=%r instances=%r"
                        " bones=%r): the loading reading above judges nothing"
                        % (empty_state.get("has_model"), empty_state.get("instances"), empty_state.get("bones")))
    return problems


#  两台宿主逐格比的是值；唯一放行的是 state 的重建计数那一行：它记的是"这台宿主把同一份状态算过几次"，
#  跟着这台宿主多读了哪几次走（诊断读数不是答案），而两台宿主本来就多读的不同。账本把那一格记在票 04。
REBUILD_COUNT_LINE = "CHANGES "


def without_the_rebuild_count(text):
    if text is None:
        return None
    return [line for line in text.splitlines() if not line.startswith(REBUILD_COUNT_LINE)]


def answer_problems(left, right, label):
    problems = []
    for cell in sorted(set(left) | set(right)):
        mine, theirs = left.get(cell), right.get(cell)
        if cell == "stdout":
            mine, theirs = without_the_rebuild_count(mine), without_the_rebuild_count(theirs)
        if mine != theirs:
            problems.append("%s: the cell %r is not the same on the two hosts: %r vs %r"
                            % (label, cell, mine, theirs))
    return problems


def capability_problems(answer):
    problems = []
    if answer.get("status") != "ok":
        problems.append("the request itself was an error on a host that has no interface layer"
                        " (status=%r): the refusal has to land on **that one capability**, not on the"
                        " whole request: %s"
                        % (answer.get("status"), fold(answer.get("message"))))
    text = answer.get("stdout") or ""
    cells = [line.strip() for line in text.splitlines() if line.strip()]
    for name in ("START", "END", "IMPORT_REFUSED", "ACTION_ABSENT"):
        if not any(line == name or line.startswith(name + " ") for line in cells):
            problems.append("the script printed no %s line (the capability was not reached, or the"
                            " script did not go on): %s" % (name, fold(text)))
    for name in ("IMPORTED", "RAN"):
        if any(line == name or line.startswith(name + " ") for line in cells):
            problems.append("the script printed %s: that step ran on a host that does not have that"
                            " layer (a refusal means nothing was done): %s" % (name, fold(text)))
    import_line = next((line for line in cells if line.startswith("IMPORT_REFUSED ")), "")
    action_line = next((line for line in cells if line.startswith("ACTION_ABSENT ")), "")
    if import_line:
        sentence = bare(import_line[len("IMPORT_REFUSED "):])
        if UI_MODULE not in sentence:
            problems.append("the import step's refusal does not name the exit it refused (%r): %s"
                            % (UI_MODULE, fold(sentence)))
        if LAYER_MARK not in sentence:
            problems.append("the import step's refusal does not say which layer this front end has not"
                            " got (%r): %s" % (LAYER_MARK, fold(sentence)))
        if NOT_FOUND_MARK in sentence:
            problems.append("the import step failed with the interpreter's own %r sentence, which cannot"
                            " tell a misspelled name from 'this version has no such layer': %s"
                            % (NOT_FOUND_MARK, fold(sentence)))
    if action_line:
        sentence = bare(action_line[len("ACTION_ABSENT "):])
        if UNKNOWN_OPERATOR_MARK not in sentence:
            problems.append("the action step does not say this version has no such operator: %s"
                            % fold(sentence))
        if CAPABILITY_ACTION not in sentence:
            problems.append("the action step's answer does not name the entry the script asked for: %s"
                            % fold(sentence))
        if MISSING_WINDOW_MARK in sentence:
            problems.append("the action step answered with the 'it needs a window' sentence, which is"
                            " what a front end that HAS the interface layer says: %s" % fold(sentence))
    return problems


def nothing_done_problems(before, after):
    problems = []
    differing = sorted(cell for cell in set(before) | set(after) if before.get(cell) != after.get(cell))
    for cell in differing:
        problems.append("the capability script moved the session's %r: %r -> %r"
                        % (cell, before.get(cell), after.get(cell)))
    return problems


def five_cells_problems(answer, what):
    problems = []
    if not isinstance(answer, dict):
        return ["%s: the answer is not one JSON object: %r" % (what, answer)]
    missing = [name for name in SCRIPT_ANSWER_FIELDS if name not in answer]
    if missing:
        problems.append("%s: the five cells are not all there (missing %s): %r"
                        % (what, missing, sorted(answer)))
    extra = sorted(name for name in answer if name not in SCRIPT_ANSWER_FIELDS)
    if extra:
        problems.append("%s: it carries cells this shape does not have: %s" % (what, extra))
    return problems


def kill_problems(kill, spun):
    problems = five_cells_problems(kill, "a kill that stopped something")
    if kill.get("status") != "ok":
        problems.append("the kill that stopped the request the host was busy with is not ok:"
                        " status=%r message=%r" % (kill.get("status"), kill.get("message")))
    if kill.get("result") != {} or kill.get("stdout") != "" or kill.get("stderr") != "":
        problems.append("a kill ran no code, so result is {} and both streams are empty: %r"
                        % (kill,))
    message = str(kill.get("message") or "")
    if not message.strip() or "\n" in message:
        problems.append("the kill's message is not one line: %r" % (message,))
    if "kill" not in message.lower():
        problems.append("the kill's message does not name what stopped the run: %r" % (message,))
    if spun is None:
        problems.append("the run-away script never came back at all")
        return problems
    problems += five_cells_problems(spun, "the run a kill stopped")
    if spun.get("status") != "error":
        problems.append("the run a kill stopped is not reported as error: status=%r message=%r"
                        % (spun.get("status"), spun.get("message")))
    sentence = str(spun.get("message") or "").lower()
    if "kill" not in sentence or "interrupt" not in sentence:
        problems.append("the killed run's message does not say a kill interrupted it: %r"
                        % spun.get("message"))
    if "KeyboardInterrupt" not in str(spun.get("stderr") or ""):
        problems.append("the killed run's stderr carries no KeyboardInterrupt traceback: %r"
                        % spun.get("stderr"))
    return problems


def nothing_to_kill_problems(answer):
    problems = five_cells_problems(answer, "a kill with nothing running")
    if answer.get("status") != "error":
        problems.append("a kill with nothing to stop is not reported as error: status=%r message=%r"
                        % (answer.get("status"), answer.get("message")))
    if answer.get("result") != {} or answer.get("stdout") != "" or answer.get("stderr") != "":
        problems.append("a kill ran no code, so result is {} and both streams are empty: %r"
                        % (answer,))
    sentence = str(answer.get("message") or "").lower()
    if "nothing" not in sentence:
        problems.append("the message does not say there was nothing to kill: %r"
                        % (answer.get("message"),))
    return problems


def wait_for_the_loop(marker, answers):
    for _ in range(WAIT_FOR_THE_LOOP):
        if os.path.exists(marker):
            return True
        if "spin" in answers:
            return False
    return os.path.exists(marker)


class TheScriptRunsAndDrivesThisHostsSessionTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.host = windowless.WindowlessHost("the-script").start()
        cls.addClassCleanup(cls.host.stop)
        cls.empty = state_of(cls.host.port)
        cls.script = run_code(cls.host.port, FULL_SCRIPT)
        cls.after = state_of(cls.host.port)
        print("[T138] a script on a host with no window: status=%s; it printed %s"
              % (cls.script.get("status"), fold(cls.script.get("stdout"))))

    def test_the_script_really_ran_and_read_this_hosts_own_session(self):
        problems = live_session_problems(self.script, self.after, self.empty)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(self.script.get("message"), "",
                         "a script with nothing wrong carries a message: %r"
                         % (self.script.get("message"),))

    def test_the_loading_really_moved_that_session(self):
        self.assertTrue(self.after.get("has_model"), "the script loaded no model: %s"
                        % json.dumps(self.after, sort_keys=True))
        self.assertTrue(self.after.get("has_motion"), "the script loaded no motion: %s"
                        % json.dumps(self.after, sort_keys=True))
        self.assertEqual(as_int(self.after.get("frame")), SCRUB_TO,
                         "the script's scrub did not land on the frame it asked for: %s"
                         % json.dumps(self.after, sort_keys=True))
        self.assertGreater(as_int(self.after.get("end_frame")), 0,
                           "the motion the script loaded has no live range: %s"
                           % json.dumps(self.after, sort_keys=True))

    def test_the_session_starts_in_the_export_preview(self):
        #   会话自己的初值是导出预览，平台不参与：窗口那一台启动时自己说它跑实时预览，无窗这一台不说。
        self.assertEqual(self.empty.get("preview"), PREVIEW,
                         "a host with no window started its session in %r while the session's own initial"
                         " preview is %r (that default must not be derived from the platform: a host that"
                         " has a window says its own preview separately)" % (self.empty.get("preview"), PREVIEW))
        self.assertFalse(self.empty.get("has_model"),
                         "this reading is of a session that already held a model: it cannot say what the"
                         " initial preview was")
        self.assertEqual(as_int(self.empty.get("instances")), 0,
                         "a host that has just started has to be born on an empty project (0 model instances): %s"
                         % json.dumps(self.empty, sort_keys=True))


class TheSameScriptOnBothHostsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.windowless = windowless.WindowlessHost("both-hosts").start()
        cls.addClassCleanup(cls.windowless.stop)
        cls.port = Port(label="t138-same-script")
        cls.addClassCleanup(cls.port.close)
        if cls.port.port is None:
            raise AssertionError("the window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        cls.windowless_prelude = run_code(cls.windowless.port, PRELUDE)
        cls.window_prelude = run_code(cls.port.port, PRELUDE)
        cls.windowless_answer = run_code(cls.windowless.port, PRIMARY_SCRIPT)
        cls.window_answer = run_code(cls.port.port, PRIMARY_SCRIPT)
        cls.windowless_state = state_of(cls.windowless.port)
        cls.window_state = state_of(cls.port.port)
        print("[T138] one script, two hosts: the host with no window printed %s | the host with a window"
              " printed %s" % (fold(cls.windowless_answer.get("stdout")),
                               fold(cls.window_answer.get("stdout"))))

    def test_the_script_ran_on_both_hosts(self):
        for label, answer in (("the host with no window", self.windowless_answer),
                              ("the host with a window", self.window_answer)):
            with self.subTest(host=label):
                self.assertEqual(answer.get("status"), "ok", "%s did not run the script: %s"
                                 % (label, fold(answer.get("message"))))
                self.assertEqual(answer.get("message"), "",
                                 "%s carries a message although the script ran: %r"
                                 % (label, answer.get("message")))
        for label, answer in (("the host with no window", self.windowless_prelude),
                              ("the host with a window", self.window_prelude)):
            with self.subTest(host=label):
                self.assertEqual(answer.get("status"), "ok", "%s did not run the prelude: %s"
                                 % (label, fold(answer.get("message"))))

    def test_the_two_hosts_really_stood_in_the_same_place(self):
        for label, answer in (("the host with no window", self.windowless_answer),
                              ("the host with a window", self.window_answer)):
            with self.subTest(host=label):
                self.assertEqual(printed_cells(answer.get("stdout")).get("PREVIEW"), PREVIEW,
                                 "%s is not standing in the preview this criterion set: %s"
                                 % (label, fold(answer.get("stdout"))))

    def test_the_two_answers_are_the_same(self):
        problems = answer_problems(self.windowless_answer, self.window_answer,
                                   "one script, two hosts")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_both_hosts_stand_on_the_same_loaded_session(self):
        for label, state, answer in (
                ("the host with no window", self.windowless_state, self.windowless_answer),
                ("the host with a window", self.window_state, self.window_answer)):
            with self.subTest(host=label):
                self.assertTrue(state.get("has_model"), "%s has no model in that session: %s"
                                % (label, json.dumps(state, sort_keys=True)))
                self.assertTrue(state.get("has_motion"), "%s has no motion in that session: %s"
                                % (label, json.dumps(state, sort_keys=True)))
                self.assertTrue(answer.get("stdout"), "%s printed nothing although that script"
                                " read the session: %s" % (label, fold(json.dumps(answer))[:200]))


class TheOneCapabilityIsRefusedByNameTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.host = windowless.WindowlessHost("one-capability").start()
        cls.addClassCleanup(cls.host.stop)
        cls.before = state_of(cls.host.port)
        cls.script = run_code(cls.host.port, CAPABILITY_SCRIPT)
        cls.after = state_of(cls.host.port)
        print("[T138] a script that names the interface layer on a host with none: status=%s; it printed %s"
              % (cls.script.get("status"), fold(cls.script.get("stdout"))))

    def test_the_request_itself_succeeded(self):
        self.assertEqual(self.script.get("status"), "ok",
                         "the request itself was an error: the refusal has to land on that one"
                         " capability (status=%r): %s"
                         % (self.script.get("status"), fold(self.script.get("message"))))

    def test_each_capability_is_refused_by_name_and_the_script_went_on(self):
        problems = capability_problems(self.script)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_that_refusal_did_nothing(self):
        problems = nothing_done_problems(self.before, self.after)
        self.assertEqual(problems, [], "\n".join(problems))


class TheKillTakesDownARunAwayScriptTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.host = windowless.WindowlessHost("the-kill").start()
        cls.addClassCleanup(cls.host.stop)
        cls.marker = os.path.join(TMP, "spinning.marker")
        if os.path.exists(cls.marker):
            os.remove(cls.marker)
        cls.answers = {}
        cls.spin_thread = threading.Thread(
            target=lambda: cls.answers.__setitem__(
                "spin", run_code(cls.host.port, SPIN_SCRIPT % cls.marker)),
            daemon=True)
        cls.addClassCleanup(cls.spin_thread.join, 60)
        cls.spin_thread.start()
        cls.marker_appeared = wait_for_the_loop(cls.marker, cls.answers)
        cls.answered_before_the_kill = "spin" in cls.answers
        cls.wedged = cls.marker_appeared and cls.spin_thread.is_alive() and not cls.answered_before_the_kill
        cls.kill = kill_the_wire(cls.host.port)
        cls.spin_thread.join()
        cls.spun = cls.answers.get("spin")
        cls.nothing = kill_the_wire(cls.host.port)
        cls.after = run_code(cls.host.port, "result['again'] = True\nprint('again')\n")
        print("[T138] kill on a host with no window: status=%s; the run-away script ended with %s"
              % ((cls.kill or {}).get("status"),
                 fold((cls.spun or {}).get("stderr"), 200)))

    def test_the_hosts_thread_really_was_wedged(self):
        self.assertTrue(self.marker_appeared,
                        "the run-away script never reached its first line (%s did not appear), so"
                        " nothing was wedged and this class judges nothing" % self.marker)
        self.assertFalse(self.answered_before_the_kill,
                         "the run-away script had already been answered before the kill went out (this"
                         " class judges nothing)")
        self.assertTrue(self.wedged,
                        "the run-away script did not hold the host's thread when the kill went out (this"
                        " class judges nothing)")

    def test_the_kill_round_trip_answers_while_that_thread_is_wedged(self):
        problems = kill_problems(self.kill, self.spun)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_host_answers_again_afterwards(self):
        self.assertEqual(self.after.get("status"), "ok",
                         "the host is not answering again after the kill: %s"
                         % fold(self.after.get("message")))
        self.assertEqual((self.after.get("result") or {}).get("again"), True,
                         "the request after the kill did not run on that host: %r" % (self.after,))
        problems = nothing_to_kill_problems(self.nothing)
        self.assertEqual(problems, [], "\n".join(problems))


if __name__ == "__main__":
    unittest.main()
