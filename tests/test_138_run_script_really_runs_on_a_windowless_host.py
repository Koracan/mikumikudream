#!/usr/bin/env python3
# -*- coding: utf-8 -*-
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
from control_port_support import (                # noqa: E402
    queue_facts, wait_for_a_reading,
)
from test_92_control_port import (                # noqa: E402
    Port, bypass_problems, control_class_problems,
)
import test_135_the_windowless_host_edits as windowless   # noqa: E402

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

# pid / port / duration_ms / queue 跨进程跨连接本来就会变，别的格子一个字节都不许差
PER_PROCESS_CELLS = ("pid", "port", "duration_ms", "queue")

OPEN_STEPS = ("import mmdm\n"
              "mmdm.invoke_operator('open_model', path=%r)['data']\n"
              "mmdm.invoke_operator('open_motion', path=%r)['data']\n"
              "mmdm.invoke_operator('set_preview', name=%r)['data']\n" % (MODEL, MOTION, PREVIEW))
READ_STEPS = ("mmdm.invoke_operator('set_frame', frame=%d)['data']\n"
              "answer = mmdm.invoke_operator('state')['data']\n"
              "print('BONES', answer['bones'])\n"
              "print('FRAME', answer['frame'])\n"
              "print('END', answer['end_frame'])\n"
              "print('PREVIEW', answer['preview'])\n"
              "print('MODEL', answer['model_path'])\n"
              "print('ACCOUNT', answer['account_lines'])\n" % (SCRUB_TO,))

FULL_SCRIPT = OPEN_STEPS + READ_STEPS

# 预览初值由宿主决定（窗口那一台启动时显式切到实时预览），所以两台宿主的会话账起跑线本来就不同
PRELUDE = OPEN_STEPS
PRIMARY_SCRIPT = "import mmdm\n" + READ_STEPS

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

SPIN_SCRIPT = ("import pathlib\n"
               "pathlib.Path(%r).write_text('spinning')\n"
               "while True:\n"
               "    pass\n")
RUNNING_FLOOR_MS = 1000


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




def live_session_problems(script_answer, port_state, empty_state):
    problems = []
    if script_answer.get("refused") or as_int(script_answer.get("exit_code")) != 0:
        problems.append("the script on a host with no window did not run (exit_code=%r refused=%r): %s"
                        % (script_answer.get("exit_code"), script_answer.get("refused"),
                           fold(script_answer.get("refusal") or script_answer.get("text") or "")))
        return problems
    cells = printed_cells(script_answer.get("text"))
    wanted = (("BONES", "bones"), ("FRAME", "frame"), ("END", "end_frame"),
              ("PREVIEW", "preview"), ("MODEL", "model_path"), ("ACCOUNT", "account_lines"))
    for name, cell in wanted:
        if name not in cells:
            problems.append("the script printed no %s line (so 'the script read the session' cannot be"
                            " told apart from 'the script did not run'): %s"
                            % (name, fold(script_answer.get("text"))))
            continue
        if cells[name] != str(port_state.get(cell)):
            problems.append("the script reads %s=%s while the same host answers %s=%r over its port:"
                            " the script is not looking at this host's own session"
                            % (name, cells[name], cell, port_state.get(cell)))
    if empty_state.get("has_session") or as_int(empty_state.get("bones")) != 0:
        problems.append("the session already had a model before this script ran (has_session=%r bones=%r)"
                        ": the loading reading above judges nothing"
                        % (empty_state.get("has_session"), empty_state.get("bones")))
    return problems




def answer_problems(left, right, label, drop=PER_PROCESS_CELLS):
    problems = []
    for cell in drop:
        for side, answer in (("the host with no window", left), ("the host with a window", right)):
            if cell not in answer:
                problems.append("%s: %s carries no %r cell at all, so 'it was compared away' rests on"
                                " nothing: %s" % (label, side, cell, fold(json.dumps(sorted(answer)))))
    for cell in sorted(set(left) | set(right)):
        if cell in drop:
            continue
        if left.get(cell) != right.get(cell):
            problems.append("%s: the cell %r is not the same on the two hosts: %r vs %r"
                            % (label, cell, left.get(cell), right.get(cell)))
    if not problems:
        masked_left = json.dumps(masked(left, drop), sort_keys=True, ensure_ascii=False)
        masked_right = json.dumps(masked(right, drop), sort_keys=True, ensure_ascii=False)
        if masked_left != masked_right:
            problems.append("%s: with %r masked away the two answers are still not the same byte for"
                            " byte: %s vs %s" % (label, sorted(drop), fold(masked_left, 300),
                                                 fold(masked_right, 300)))
    return problems


def masked(answer, drop):
    out = {}
    for cell, value in (answer or {}).items():
        out[cell] = "<this cell differs between two processes>" if cell in drop else value
    return out




def capability_problems(answer):
    problems = []
    if answer.get("refused") or as_int(answer.get("exit_code")) != 0:
        problems.append("the request itself was refused on a host that has no interface layer"
                        " (exit_code=%r refused=%r): the refusal has to land on **that one capability**,"
                        " not on the whole request: %s"
                        % (answer.get("exit_code"), answer.get("refused"),
                           fold(answer.get("refusal") or answer.get("text") or "")))
    text = answer.get("text") or ""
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
    for cell in ("has_session", "has_model", "bones", "account_lines", "frame"):
        if before.get(cell) != after.get(cell):
            problems.append("the capability script moved the session's %r: %r -> %r"
                            % (cell, before.get(cell), after.get(cell)))
    return problems




def kill_problems(kill, spun):
    problems = list(control_class_problems(kill)) + list(bypass_problems(kill))
    if kill.get("refused"):
        problems.append("the kill itself was refused: %s" % fold(kill.get("refusal")))
    if as_int(kill.get("exit_code")) != 0:
        problems.append("the kill's exit code is %r (killed = 0): %s"
                        % (kill.get("exit_code"), fold(kill.get("text"))))
    killed = (kill.get("control") or {}).get("killed")
    if not isinstance(killed, dict):
        problems.append("the kill named nothing it killed: %r" % (kill.get("control"),))
    else:
        if killed.get("op") != "run_script":
            problems.append("the kill names the wrong request: %r" % (killed,))
        if as_int(killed.get("running_ms")) < RUNNING_FLOOR_MS:
            problems.append("the kill says it had been running for %r ms, less than the %d ms the port"
                            " itself had reported before this criterion sent the kill"
                            % (killed.get("running_ms"), RUNNING_FLOOR_MS))
    if spun is None:
        problems.append("the run-away script never came back at all")
    else:
        if as_int(spun.get("exit_code")) != 1:
            problems.append("a script that was interrupted is 'ran, judged no' (exit 1), not %r: %s"
                            % (spun.get("exit_code"), fold(spun.get("refusal") or spun.get("text"))))
        if spun.get("refused"):
            problems.append("the interrupt came back as a refusal: %s" % fold(spun.get("refusal")))
        if "KeyboardInterrupt" not in (spun.get("traceback") or ""):
            problems.append("the killed script did not end in a traceback: %s" % fold(spun.get("text")))
    return problems




class TheScriptRunsAndDrivesThisHostsSessionTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.host = windowless.WindowlessHost("the-script").start()
        cls.addClassCleanup(cls.host.stop)
        cls.empty = windowless.state_of(cls.host.action("state"))
        cls.script = cls.host.ask({"op": "run_script", "script": FULL_SCRIPT})
        cls.after = windowless.state_of(cls.host.action("state"))
        print("[T138] a script on a host with no window: exit=%s refused=%s; it printed %s"
              % (cls.script.get("exit_code"), cls.script.get("refused"),
                 fold(cls.script.get("text"))))

    def test_the_script_really_ran_and_read_this_hosts_own_session(self):
        problems = live_session_problems(self.script, self.after, self.empty)
        self.assertEqual(problems, [], "\n".join(problems))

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
        self.assertFalse(self.empty.get("has_session"),
                         "this reading is of a session that already had a model: it cannot say what the"
                         " initial preview was")

    def test_a_script_that_printed_nothing_is_red(self):
        silent = dict(self.script, text="")
        problems = live_session_problems(silent, self.after, self.empty)
        self.assertTrue(problems, "a script that printed nothing passed => that criterion spins on nothing")
        self.assertIn("BONES", "\n".join(problems))
        self.assertEqual(live_session_problems(self.script, self.after, self.empty), [],
                         "the control arm (this run's own reading) is red to begin with")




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
        cls.windowless_prelude = cls.windowless.ask({"op": "run_script", "script": PRELUDE})
        cls.window_prelude = cls.port.ask_json({"op": "run_script", "script": PRELUDE})
        cls.windowless_answer = cls.windowless.ask({"op": "run_script", "script": PRIMARY_SCRIPT})
        cls.window_answer = cls.port.ask_json({"op": "run_script", "script": PRIMARY_SCRIPT})
        print("[T138] one script, two hosts: the host with no window printed %s | the host with a window"
              " printed %s" % (fold(cls.windowless_answer.get("text")),
                               fold(cls.window_answer.get("text"))))

    def test_the_script_ran_on_both_hosts(self):
        for label, answer in (("the host with no window", self.windowless_answer),
                              ("the host with a window", self.window_answer)):
            with self.subTest(host=label):
                self.assertFalse(answer.get("refused"), "%s refused the script: %s"
                                 % (label, fold(answer.get("refusal") or answer.get("text"))))
                self.assertEqual(as_int(answer.get("exit_code")), 0, "%s did not run the script: %s"
                                 % (label, fold(answer.get("text"))))
        for label, answer in (("the host with no window", self.windowless_prelude),
                              ("the host with a window", self.window_prelude)):
            with self.subTest(host=label):
                self.assertEqual(as_int(answer.get("exit_code")), 0,
                                 "%s did not run the prelude: %s"
                                 % (label, fold(answer.get("refusal") or answer.get("text"))))

    def test_the_two_hosts_really_stood_in_the_same_place(self):
        for label, answer in (("the host with no window", self.windowless_answer),
                              ("the host with a window", self.window_answer)):
            with self.subTest(host=label):
                self.assertEqual(printed_cells(answer.get("text")).get("PREVIEW"), PREVIEW,
                                 "%s is not standing in the preview this criterion set: %s"
                                 % (label, fold(answer.get("text"))))

    def test_the_two_answers_are_the_same_outside_the_process_cells(self):
        problems = answer_problems(self.windowless_answer, self.window_answer,
                                   "one script, two hosts")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_both_hosts_stand_on_the_same_loaded_session(self):
        for label, answer in (("the host with no window", self.windowless_answer),
                              ("the host with a window", self.window_answer)):
            with self.subTest(host=label):
                state = answer.get("state") or {}
                self.assertTrue(state.get("has_model"), "%s has no model in that session: %s"
                                % (label, json.dumps(state, sort_keys=True)))
                self.assertTrue(state.get("has_motion"), "%s has no motion in that session: %s"
                                % (label, json.dumps(state, sort_keys=True)))
                self.assertTrue(answer.get("log"), "%s answered no account slice although that script"
                                " acted on the session: %s" % (label, fold(json.dumps(answer))[:200]))

    def test_the_cells_that_were_compared_away_really_differ(self):
        for cell in ("pid", "port"):
            with self.subTest(cell=cell):
                self.assertNotEqual(self.windowless_answer.get(cell), self.window_answer.get(cell),
                                    "the two hosts report the same %r (%r): this criterion is not reading"
                                    " two processes" % (cell, self.windowless_answer.get(cell)))
        self.assertTrue((self.windowless_answer.get("queue") or {}).get("depth") is not None,
                        "the queue cell is not the port's own account: %r"
                        % (self.windowless_answer.get("queue"),))

    def test_a_cell_that_differs_turns_the_comparison_red_and_names_it(self):
        doctored = dict(self.window_answer)
        doctored["state"] = dict(self.window_answer.get("state") or {}, frame=SCRUB_TO + 1)
        problems = answer_problems(self.windowless_answer, doctored, "one script, two hosts")
        self.assertTrue(problems, "two answers with different frames passed => that criterion spins on"
                                  " nothing")
        self.assertIn("state", " ".join(problems))

    def test_a_dropped_process_cell_turns_the_comparison_red_too(self):
        doctored = dict(self.window_answer)
        doctored.pop("pid", None)
        problems = answer_problems(self.windowless_answer, doctored, "one script, two hosts")
        self.assertTrue(problems, "an answer missing the pid cell passed => 'compared away' rests on nothing")
        self.assertIn("pid", " ".join(problems))




class TheOneCapabilityIsRefusedByNameTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.host = windowless.WindowlessHost("one-capability").start()
        cls.addClassCleanup(cls.host.stop)
        cls.before = windowless.state_of(cls.host.action("state"))
        cls.script = cls.host.ask({"op": "run_script", "script": CAPABILITY_SCRIPT})
        cls.after = windowless.state_of(cls.host.action("state"))
        print("[T138] a script that names the interface layer on a host with none: exit=%s refused=%s;"
              " it printed %s" % (cls.script.get("exit_code"), cls.script.get("refused"),
                                  fold(cls.script.get("text"))))

    def test_the_request_itself_succeeded(self):
        self.assertFalse(self.script.get("refused"),
                         "the request was refused as a whole: the refusal has to land on that one"
                         " capability (exit=%r): %s"
                         % (self.script.get("exit_code"),
                            fold(self.script.get("refusal") or self.script.get("text"))))
        self.assertEqual(as_int(self.script.get("exit_code")), 0,
                         "the script did not run: %s" % fold(self.script.get("text")))

    def test_each_capability_is_refused_by_name_and_the_script_went_on(self):
        problems = capability_problems(self.script)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_that_refusal_did_nothing(self):
        problems = nothing_done_problems(self.before, self.after)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_step_that_fails_with_the_interpreters_own_sentence_is_red(self):
        broken_text = (self.script.get("text") or "").replace(
            "IMPORT_REFUSED ", "IMPORT_REFUSED No module named 'mmdm_gui' // ")
        problems = capability_problems(dict(self.script, text=broken_text))
        self.assertTrue(problems, "the interpreter's own no-such-name sentence passed => that criterion"
                                  " spins on nothing")
        named = "\n".join(problems)
        self.assertIn(NOT_FOUND_MARK, named)
        self.assertIn(LAYER_MARK, named)
        self.assertEqual(capability_problems(self.script), [],
                         "the control arm (this run's own reading) is red to begin with")

    def test_a_sentence_from_the_other_band_is_red_too(self):
        sentence = ("window: refusing: this entry needs a window to run in and this call carries no"
                    " interactive context at all (ctx == nullptr), so nothing was done")
        broken = (self.script.get("text") or "").replace("ACTION_ABSENT ",
                                                         "ACTION_ABSENT " + sentence + " // ")
        problems = capability_problems(dict(self.script, text=broken))
        self.assertTrue(problems, "the 'needs a window' sentence passed for 'this version has no such"
                                  " operator'")
        self.assertIn(MISSING_WINDOW_MARK, "\n".join(problems))

    def test_a_request_refused_as_a_whole_is_red(self):
        problems = capability_problems(dict(self.script, refused=True, exit_code=2,
                                            refusal="control_port: refusing: op 'run_script' needs the"
                                                    " session access a script is bound to"))
        self.assertTrue(problems, "a whole-request refusal passed => that criterion spins on nothing")
        self.assertIn("the request itself was refused", "\n".join(problems))




class TheKillTakesDownARunAwayScriptTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.host = windowless.WindowlessHost("the-kill").start()
        cls.addClassCleanup(cls.host.stop)
        cls.marker = os.path.join(TMP, "spinning.marker")
        if os.path.exists(cls.marker):
            os.remove(cls.marker)
        answers = {}
        cls.spun = None

        def spin_it():
            answers["spin"] = cls.host.ask({"op": "run_script", "script": SPIN_SCRIPT % cls.marker})

        cls.spin_thread = threading.Thread(target=spin_it, daemon=True)
        cls.addClassCleanup(cls.spin_thread.join, 60)
        cls.spin_thread.start()
        while not os.path.exists(cls.marker):
            pass
        cls.marker_appeared = True
        cls.spin_running = wait_for_a_reading(
            lambda: cls.host.ask({"op": "status"}),
            lambda reading: (queue_facts(reading)[0] == "run_script"
                             and queue_facts(reading)[3] >= RUNNING_FLOOR_MS))
        cls.wedged = cls.spin_thread.is_alive()
        cls.wedged_status = cls.host.ask({"op": "status"})
        cls.still_wedged_after_the_status = cls.spin_thread.is_alive()
        cls.kill = cls.host.ask({"op": "kill"})
        cls.spin_thread.join()
        cls.spun = answers.get("spin")
        cls.nothing = cls.host.ask({"op": "kill"})
        cls.after = cls.host.ask({"op": "run_script", "script": "1 + 1"})
        print("[T138] kill on a host with no window: killed %s; the run-away script ended with"
              " %s" % ((cls.kill.get("control") or {}).get("killed"),
                       fold((cls.spun or {}).get("traceback"), 200)))

    def test_the_hosts_thread_really_was_wedged(self):
        self.assertTrue(self.marker_appeared,
                        "the run-away script never reached its first line (%s did not appear), so"
                        " nothing was wedged and this class judges nothing" % self.marker)
        self.assertTrue(self.wedged,
                        "the run-away script had already been answered before the kill went out (this"
                        " class judges nothing)")

    def test_the_port_answers_while_that_thread_is_wedged(self):
        self.assertTrue(self.still_wedged_after_the_status,
                        "the run-away script had already been answered before the status went out, so this"
                        " reading judges nothing")
        self.assertEqual(as_int(self.wedged_status.get("exit_code")), 0,
                         "the status did not come back while the host's thread was stuck: %s"
                         % fold(self.wedged_status.get("refusal") or ""))
        running = (self.wedged_status.get("control") or {}).get("running")
        self.assertIsInstance(running, dict,
                              "the status named nothing that was running: %r"
                              % (self.wedged_status.get("control"),))
        self.assertEqual(running.get("op"), "run_script", "the status names the wrong request: %r" % (running,))
        self.assertEqual(int((self.kill.get("control") or {}).get("killed", {}).get("connection", -1)),
                         int(running.get("connection", -2)),
                         "the status and the kill name two different requests for one and the same running"
                         " one (%r vs %r)" % (running, (self.kill.get("control") or {}).get("killed")))

    def test_the_kill_contract_and_its_exit_codes_are_unchanged(self):
        problems = kill_problems(self.kill, self.spun)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_host_answers_again_afterwards(self):
        self.assertEqual(as_int(self.after.get("exit_code")), 0,
                         "the host is not answering again after the kill: %s"
                         % fold(self.after.get("refusal") or self.after.get("text")))
        self.assertEqual(as_int(self.nothing.get("exit_code")), 1,
                         "a kill with nothing running is 'ran, judged no' (exit 1), not %r: %s"
                         % (self.nothing.get("exit_code"), fold(self.nothing.get("text"))))
        self.assertFalse(self.nothing.get("refused"),
                         "a kill with nothing running was refused: %s" % fold(self.nothing.get("refusal")))

    def test_a_kill_that_named_nothing_is_red(self):
        silent = dict(self.kill)
        silent["control"] = dict(self.kill.get("control") or {}, killed=None)
        problems = kill_problems(silent, self.spun)
        self.assertTrue(problems, "a kill that named nothing passed => that criterion spins on nothing")
        self.assertIn("named nothing", "\n".join(problems))

    def test_a_kill_that_waited_in_the_queue_is_red(self):
        queued_like = dict(self.kill)
        queued_like["queue"] = dict(self.kill["queue"], waited_ms=350, waited_polls=7)
        problems = kill_problems(queued_like, self.spun)
        self.assertTrue(problems, "a kill that waited for the thing it kills passed => that criterion"
                                  " spins on nothing")
        self.assertIn("waited", "\n".join(problems))


if __name__ == "__main__":
    unittest.main()
