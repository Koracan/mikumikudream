#!/usr/bin/env python3

# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。

import json
import os
import re
import subprocess
import sys
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _extra in (HERE, TOOLS):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

from control_port_support import (
    CONTROL_ANSWER_FIELDS,
    EXPORT_HOLD_INJECTION,
    FIXTURES,
    INJECTED_SEND_ERROR,
    OPEN_THE_MODEL,
    PREMISE_NOT_MET,
    PUBLISHED_FILE,
    SEND_FAULT_INJECTION,
    STATUS_ANSWER_FIELDS,
    UNKNOWN_OPERATOR,
    WIDGET_OP,
    WINDOW_OP,
    Port,
    TMP,
    abandoned_problems,
    await_port_warns,
    bypass_problems,
    control_class_problems,
    count_problems,
    a_hold_dir,
    fold,
    open_the_hold,
    park_the_flight,
    parked_problems,
    port_warn_lines,
    queue_facts,
    run_cli,
    running_problems,
    send_and_stay_silent,
    set_problems,
    setUpModule,
    the_ports_own_status,
    wait_for_a_reading,              # noqa: F401
)


BYTES_ON_THE_WIRE = re.compile(r"\((\d+) of (\d+) bytes")




def the_queue_really_held_problems(reading, want):
    depth = int(((reading or {}).get("queue") or {}).get("depth", -1))
    if depth != int(want):
        return ["%s: the port reports %r request(s) waiting in the queue (exactly %d are needed here), so "
                "the readings below would be about a queue that is not the one this criterion is for"
                % (PREMISE_NOT_MET, depth, int(want))]
    return []


def the_caller_really_went_away_problems(reading, baseline_depth, run_at_least_ms):
    problems = []
    control = ((reading or {}).get("control") or {})
    if int(control.get("abandoned", 0)) < 1:
        problems.append("%s: the port does not report a caller gone (%r) although one closed its connection "
                        "before the answer" % (PREMISE_NOT_MET, control.get("abandoned")))
    depth = int(((reading or {}).get("queue") or {}).get("depth", -1))
    if depth != int(baseline_depth) + 1:
        problems.append("%s: the queue holds %r request(s) after that caller went away (expected %d: the "
                        "peek must neither consume nor drop it)"
                        % (PREMISE_NOT_MET, depth, int(baseline_depth) + 1))
    running_ms = queue_facts(reading)[3]
    if running_ms < int(run_at_least_ms):
        problems.append("%s: the running request had been running %r ms while this criterion's floor is "
                        "%d ms (that floor is waited for from the port's own report)"
                        % (PREMISE_NOT_MET, running_ms, int(run_at_least_ms)))
    return problems


def window_host_quit_problems(answer):
    problems = []
    if not isinstance(answer, dict):
        return ["the quit got no answer at all: %r" % (answer,)]
    said = str(answer.get("refusal") or "")
    if answer.get("refused") is not True:
        problems.append("quit on a window host is not a refusal (refused=%r, exit_code=%r, text=%r)"
                        % (answer.get("refused"), answer.get("exit_code"), fold(answer.get("text"))))
    if answer.get("exit_code") != 2:
        problems.append("that refusal does not carry the refusal exit code: exit_code=%r"
                        % (answer.get("exit_code"),))
    if not said.strip():
        problems.append("the refusal carries no sentence saying why: %r" % (answer.get("refusal"),))
    elif "window" not in said:
        problems.append("the refusal does not name the window that decides this host's life: %s"
                        % fold(said))
    if "nothing was done" not in said:
        problems.append("the refusal does not say that nothing was done: %s" % fold(said))
    if "state" in answer:
        problems.append("that answer carries the state block (quit is control-class, so its answer "
                        "carries no session readings): %r" % sorted(answer))
    return problems


def command_line_stop_problems(proc, port):
    problems = []
    if proc.returncode != 2:
        problems.append("--session stop reported rc=%r (a named refusal is 2): stdout=%r stderr=%r"
                        % (proc.returncode, fold(proc.stdout), fold(proc.stderr)))
    if proc.stdout.strip():
        problems.append("--session stop printed %r on stdout although nothing happened"
                        % fold(proc.stdout))
    if str(port) not in (proc.stderr or ""):
        problems.append("that refusal does not name the host it asked: %s" % fold(proc.stderr))
    if "window" not in (proc.stderr or ""):
        problems.append("that refusal does not carry the host's own sentence about the window: %s"
                        % fold(proc.stderr))
    return problems


class TheControlClassCarriesNoSessionReadingsTest(unittest.TestCase):
    # 控制类请求由端口线程当场答、不依赖窗口线程，所以一格会话读数都不带

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="control-class")
        cls.loaded = cls.port.ask_json({"op": "run_script", "script": OPEN_THE_MODEL})
        cls.loaded_window = cls.port.ask_json({"op": WINDOW_OP})
        cls.nothing = cls.port.ask_json({"op": "kill"})
        cls.takes_nothing = cls.port.ask_json({"op": "kill", "script": "1 + 1"})
        cls.unknown_field = cls.port.ask_json({"op": "kill", "definitely_not_a_field": 1})
        cls.status = cls.port.ask_json({"op": "status"})
        cls.quit = cls.port.ask_json({"op": "quit"})
        cls.after = cls.port.ask_json({"op": WIDGET_OP})

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_the_session_really_had_readings_to_be_stale_with(self):
        self.assertTrue(self.loaded["state"]["has_model"],
                        "this window has no session readings at all, so 'the answer carries none' has no "
                        "discriminating power: %s" % fold(self.loaded["text"]))
        self.assertIn("state", self.loaded, "the ordinary answer has no state cell to compare against")
        self.assertIn("window", self.loaded_window,
                      "the window request got no window block to paste from (the counter-proof below pastes one)")

    def test_the_control_class_answer_carries_no_session_reading(self):
        for name, response in (("nothing was running", self.nothing),
                               ("the request was refused", self.takes_nothing),
                               ("a status request", self.status),
                               ("quit on a window host", self.quit)):
            with self.subTest(case=name):
                problems = control_class_problems(response)
                self.assertEqual(problems, [], "%s" % problems)

    def test_its_field_set_is_the_declared_response_minus_the_readings(self):
        for name, response, wanted in (("a kill answer", self.nothing, CONTROL_ANSWER_FIELDS),
                                       ("a status answer", self.status, STATUS_ANSWER_FIELDS)):
            with self.subTest(case=name):
                problems = set_problems(wanted, sorted(response.keys()),
                                        "a field of a control-class answer")
                self.assertEqual(problems, [], "%s" % problems)

    def test_a_named_request_cell_that_is_not_one_of_the_two_shapes_is_red(self):
        long = {"op": "run_script", "connection": 1, "peer": "127.0.0.1:1", "running_ms": 5}
        short = {"op": "run_script", "connection": 1, "peer": "127.0.0.1:1"}
        shapes = (dict(long, extra_cell=1), short, 7)
        for field in ("killed", "running"):
            for shape in shapes:
                with self.subTest(field=field, shape=shape):
                    broken = dict(self.nothing)
                    broken["control"] = dict(self.nothing["control"], **{field: shape})
                    problems = control_class_problems(broken)
                    self.assertTrue(problems, "control.%s=%r is still green => that shape has to be judged"
                                    % (field, shape))
                    self.assertIn(field, " ".join(problems))
        for field in ("killed", "running"):
            for shape in (None, long):
                with self.subTest(field=field, shape=shape):
                    good = dict(self.nothing)
                    good["control"] = dict(self.nothing["control"], **{field: shape})
                    self.assertEqual(control_class_problems(good), [])

    def test_a_stale_reading_in_a_control_class_answer_is_red(self):
        stale = dict(self.nothing)
        stale["state"] = self.loaded["state"]
        stale["window"] = self.loaded_window["window"]
        problems = control_class_problems(stale)
        self.assertTrue(problems, "after pasting the previous answer's readings in, that criterion is still "
                                  "green => it spins on nothing")
        self.assertIn("state", " ".join(problems))
        self.assertIn("window", " ".join(problems))

    def test_a_control_answer_without_its_control_block_is_red(self):
        stripped = {key: value for key, value in self.nothing.items() if key != "control"}
        problems = set_problems(CONTROL_ANSWER_FIELDS, sorted(stripped.keys()),
                                "a field of a control-class answer")
        self.assertTrue(problems, "after dropping the control block the two-way verdict is still green => "
                                  "it spins on nothing")
        self.assertIn("control", " ".join(problems))

    def test_killing_nothing_is_the_ran_and_judged_no_exit_code(self):
        self.assertFalse(self.nothing["refused"],
                         "kill with nothing running came back refused (it is 'ran, verdict no'): %s"
                         % self.nothing["refusal"])
        self.assertEqual(self.nothing["exit_code"], 1,
                         "kill with nothing running is not the judged-no exit code: %r"
                         % self.nothing["exit_code"])
        self.assertIs(self.nothing["ok"], False,
                      "ok has to be false when this answer's own verdict is no: %r" % self.nothing["ok"])

    def test_the_control_block_says_nothing_was_killed_and_nothing_was_cleared(self):
        block = self.nothing["control"]
        self.assertIsNone(block["killed"],
                          "nothing was running, so control.killed must be null - 'none' is null, never the "
                          "previous answer's value: %r" % block)
        self.assertEqual(block["cleared"], 0, "nothing was queued, so nothing could be cleared: %r" % block)

    def test_a_kill_request_that_carries_an_argument_is_refused_by_name(self):
        for name, response, needle in (("a field it does not take", self.takes_nothing, "script"),
                                       ("a field nobody declares", self.unknown_field,
                                        "definitely_not_a_field")):
            with self.subTest(case=name):
                self.assertTrue(response["refused"], "%s was not refused: %s" % (name, response["text"]))
                self.assertEqual(response["exit_code"], 2,
                                 "the refusal must go through the one exit code map: %r"
                                 % response["exit_code"])
                self.assertIn(needle, response["refusal"],
                              "the refusal does not name it: %s" % response["refusal"])

    def test_a_kill_that_killed_nothing_says_so(self):
        for name, response in (("nothing running", self.nothing), ("refused", self.takes_nothing),
                               ("unknown field", self.unknown_field)):
            with self.subTest(case=name):
                block = response.get("control") or {}
                self.assertIsNone(block.get("killed"),
                                  "a kill that killed nothing must say so (killed: null): %r" % block)
                self.assertEqual(block.get("cleared", -1), 0,
                                 "this one cleared a queue it should not have touched: %r" % block)

    def test_the_session_and_the_queue_were_untouched_by_those_three(self):
        for field in ("has_session", "has_model", "model_path", "frame", "bones", "undo_depth", "account_lines"):
            with self.subTest(field=field):
                self.assertEqual(self.after["state"][field], self.loaded["state"][field],
                                 "one of those kills changed the %s of the session (a kill with nothing "
                                 "running did nothing)" % field)
        self.assertNotIn("control", self.after,
                         "an ordinary answer carries the control block (that block belongs to the answers the "
                         "wire thread produced): %r" % sorted(self.after.keys()))
        self.assertEqual(int(self.after["queue"]["depth"]), 0,
                         "the queue is not empty after those: %r" % self.after["queue"])
        self.assertEqual(int(self.after["queue"]["cleared"]), 0,
                         "something was cleared: %r" % self.after["queue"])


    def test_quit_on_a_window_host_is_refused_by_name(self):
        problems = window_host_quit_problems(self.quit)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_that_refusal_did_nothing_and_the_host_is_still_serving(self):
        status = self.port.ask_json({"op": "status"})
        self.assertEqual(int(status.get("port", 0)), self.port.port,
                         "the host stopped answering its own port after that refusal: %r"
                         % fold(json.dumps(status)))
        self.assertIsNone(self.port.proc.poll(),
                          "the window process is gone although the port refused to take it down")
        published = self.port.port_file
        self.assertIsNotNone(published, "the host's own port file is gone after that refusal: %s"
                             % sorted(os.listdir(os.path.join(self.port.data, "config"))))
        self.assertEqual(int(published["port"]), self.port.port,
                         "the port file no longer names the host that is still serving: %r" % published)
        self.assertEqual(int(self.after["queue"]["depth"]), 0, "the queue is not empty: %r" % self.after["queue"])
        self.assertEqual(int(self.after["queue"]["cleared"]), 0,
                         "that refusal cleared something: %r" % self.after["queue"])

    def test_the_command_line_gesture_reports_that_named_fact(self):
        env = dict(os.environ)
        env["MMDM_DATA_DIR"] = self.port.data
        stopped = run_cli("--session", "stop", env=env)
        problems = command_line_stop_problems(stopped, self.port.port)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertIsNone(self.port.proc.poll(), "the window process is gone after --session stop")
        self.assertTrue(os.path.isfile(os.path.join(self.port.data, "config", PUBLISHED_FILE)),
                        "--session stop removed the port file of a host that is still serving")

    def test_a_quit_answer_that_says_it_went_down_goes_red(self):
        good = {"refused": True, "exit_code": 2,
                "refusal": "control_port: refusing: this host's life belongs to the window in front of "
                           "it; nothing was done"}
        self.assertEqual(window_host_quit_problems(good), [], "the control group is red to begin with")
        agreed = dict(good, refused=False, exit_code=0,
                      text="quit ran: this answer goes out and then the host exits")
        problems = window_host_quit_problems(agreed)
        self.assertTrue(problems, "an answer that says the host went down is still green: this "
                                  "criterion would never notice the window host staying where it was")
        self.assertIn("not a refusal", "\n".join(problems))
        nameless = dict(good, refusal="control_port: refusing: nothing was done")
        self.assertTrue(window_host_quit_problems(nameless),
                        "a refusal that does not name what decides this host's life is still green")
        carrying = dict(good, state={})
        self.assertTrue(window_host_quit_problems(carrying),
                        "a control-class answer that carries session readings is still green")
        slow = subprocess.CompletedProcess([], 1, "",
                                           "[SESSION] stop address=127.0.0.1 port=1 exit_code=1 "
                                           "reason=\"the port kept answering\"")
        problems = command_line_stop_problems(slow, 1)
        self.assertTrue(problems, "a stop that reports 'judged no' is still green")
        joined = "\n".join(problems)
        self.assertIn("rc=1", joined)




class TheKillRunsWhileTheWindowThreadIsWedgedTest(unittest.TestCase):
    # 窗口线程被不合作的脚本卡住时 kill 是唯一出口

    RUNNING_FLOOR_MS = 1000
    LONG_RUNNING_FLOOR_MS = 1500
    QUEUED_ONE = "import mmdm\nmmdm.invoke_operator('state')['data']\n"
    QUEUED_TWO = "2 + 2"

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="kill")
        cls.before = cls.port.ask_json({"op": WIDGET_OP})
        cls.before_window = cls.port.ask_json({"op": WINDOW_OP})
        cls.unknown_operator = cls.port.ask_json({"op": "run_operator", "operator": UNKNOWN_OPERATOR})
        cls.marker = os.path.join(cls.port.data, "spinning.marker")
        spin = ("import pathlib\n"
                "pathlib.Path(%r).write_text('spinning')\n"
                "while True:\n"
                "    pass\n" % cls.marker)
        answers = {}

        def spin_it():
            answers["spin"] = cls.port.ask_json({"op": "run_script", "script": spin})

        cls.spin_thread = threading.Thread(target=spin_it, daemon=True)
        cls.spin_thread.start()
        wait_for_a_reading(the_ports_own_status(cls.port),
                           lambda reading: queue_facts(reading)[0] == "run_script")
        queued = {}

        def ask_queued(key, code):
            queued[key] = cls.port.ask_json({"op": "run_script", "script": code})

        cls.queue_threads = [threading.Thread(target=ask_queued, args=("one", cls.QUEUED_ONE), daemon=True),
                             threading.Thread(target=ask_queued, args=("two", cls.QUEUED_TWO), daemon=True)]
        for thread in cls.queue_threads:
            thread.start()
        cls.abandoned_before = wait_for_a_reading(
            the_ports_own_status(cls.port),
            lambda reading: (queue_facts(reading)[0] == "run_script"
                             and int(reading["queue"]["depth"]) == 2))
        cls.marker_appeared = os.path.exists(cls.marker)
        cls.wedged = cls.spin_thread.is_alive()

        cls.refused = cls.port.ask_json({"op": "kill", "script": "1 + 1"})
        cls.still_wedged_after_the_refusal = cls.spin_thread.is_alive()

        cls.abandoned_marker = os.path.join(cls.port.data, "abandoned-never-ran.marker")
        if os.path.exists(cls.abandoned_marker):
            os.remove(cls.abandoned_marker)
        cls.baseline_depth = int(cls.abandoned_before["queue"]["depth"])
        wait_for_a_reading(the_ports_own_status(cls.port),
                           lambda reading: queue_facts(reading)[3] >= cls.RUNNING_FLOOR_MS)
        send_and_stay_silent(cls.port.port, json.dumps(
            {"op": "run_script",
             "script": "import pathlib\npathlib.Path(%r).write_text('ran')\n" % cls.abandoned_marker}))

        cls.wedged_status = None
        cls.wedged_status_failure = ""
        try:
            cls.wedged_status = wait_for_a_reading(
                the_ports_own_status(cls.port),
                lambda reading: (int((reading.get("control") or {}).get("abandoned", 0)) >= 1
                                 and int(reading["queue"]["depth"]) == cls.baseline_depth + 1))
        except OSError as exc:
            cls.wedged_status_failure = "%s: %s" % (type(exc).__name__, exc)
        cls.still_wedged_after_the_status = cls.spin_thread.is_alive()


        cls.kill = cls.port.ask_json({"op": "kill"})
        cls.spin_thread.join()
        for thread in cls.queue_threads:
            thread.join()
        cls.spun = answers.get("spin")
        cls.queued_one = queued.get("one")
        cls.queued_two = queued.get("two")
        cls.nothing = cls.port.ask_json({"op": "kill"})
        cls.after = cls.port.ask_json({"op": "run_script", "script": "1 + 1"})
        cls.long_sentinel = os.path.join(cls.port.data, "long-run-finished.marker")
        cls.long_release = os.path.join(cls.port.data, "long-run-may-stop.marker")
        for path in (cls.long_sentinel, cls.long_release):
            if os.path.exists(path):
                os.remove(path)
        long_run = {}

        def run_long():
            long_run["answer"] = cls.port.ask_json(
                {"op": "run_script",
                 "script": "import pathlib\nn = 0\nwhile not pathlib.Path(%r).exists():\n    n += 1\n"
                           "pathlib.Path(%r).write_text(str(n))\n"
                           % (cls.long_release, cls.long_sentinel)})

        cls.long_thread = threading.Thread(target=run_long, daemon=True)
        cls.long_thread.start()
        cls.long_running = wait_for_a_reading(
            the_ports_own_status(cls.port),
            lambda reading: (queue_facts(reading)[0] == "run_script"
                             and queue_facts(reading)[3] >= cls.LONG_RUNNING_FLOOR_MS))
        open(cls.long_release, "w", encoding="utf-8").write("go")
        cls.long_thread.join()
        cls.long_run = long_run.get("answer")
        cls.long_after = cls.port.ask_json({"op": "run_script", "script": "1 + 1"})

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_the_window_thread_really_was_wedged(self):
        self.assertTrue(self.marker_appeared,
                        "the run-away script never reached its first line (%s did not appear), so nothing "
                        "was wedged and this whole class judges nothing" % self.marker)
        self.assertTrue(self.wedged,
                        "the run-away script had already been answered before the kill went out (this class "
                        "judges nothing)")
        problems = the_queue_really_held_problems(self.abandoned_before, 2)
        problems += the_caller_really_went_away_problems(self.wedged_status, self.baseline_depth,
                                                        self.RUNNING_FLOOR_MS)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_premise_judgements_name_the_premise_when_the_queue_never_filled(self):
        good = {"queue": {"depth": 3, "polls": 9},
                "control": {"abandoned": 1, "running": {"op": "run_script", "running_ms": 1500}}}
        self.assertEqual(the_queue_really_held_problems(good, 3), [], "the control group is red to begin with")
        self.assertEqual(the_caller_really_went_away_problems(good, 2, 1000), [],
                         "the control group is red to begin with")
        broken_cases = (
            ("the queue never filled up", {"queue": {"depth": 0},
                                           "control": {"abandoned": 1,
                                                       "running": {"op": "run_script", "running_ms": 1500}}}),
            ("the caller gone was never reported", {"queue": {"depth": 3},
                                                    "control": {"abandoned": 0,
                                                                "running": {"op": "run_script",
                                                                            "running_ms": 1500}}}),
            ("the request that went away left the queue", {"queue": {"depth": 0},
                                                           "control": {"abandoned": 1,
                                                                       "running": {"op": "run_script",
                                                                                   "running_ms": 1500}}}),
            ("the running floor was never reached", {"queue": {"depth": 3},
                                                     "control": {"abandoned": 1,
                                                                 "running": {"op": "run_script",
                                                                             "running_ms": 10}}}))
        for label, broken in broken_cases:
            with self.subTest(broken=label):
                problems = (the_queue_really_held_problems(broken, 3)
                            + the_caller_really_went_away_problems(broken, 2, 1000))
                self.assertTrue(problems, "%s leaves the premise green: it judges nothing" % label)
                self.assertTrue(all(PREMISE_NOT_MET in line for line in problems),
                                "that red does not name the premise: %s" % "\n".join(problems))


    def the_wedged_status(self):
        self.assertIsNotNone(
            self.wedged_status,
            "the status never came back while the window's thread was stuck in an endless loop: it waited "
            "for the request in front of it instead of being answered on the wire thread%s"
            % ((" - " + self.wedged_status_failure) if self.wedged_status_failure else ""))
        return self.wedged_status

    def test_the_status_is_answered_while_the_window_thread_is_stuck(self):
        self.assertTrue(self.still_wedged_after_the_status,
                        "the run-away script had already been answered before the status went out, so this "
                        "criterion judges nothing")
        self.the_wedged_status()
        self.assertEqual(self.wedged_status["exit_code"], 0,
                         "the status was not judged yes: %s"
                         % fold(self.wedged_status.get("refusal") or self.wedged_status["text"]))
        self.assertFalse(self.wedged_status["refused"],
                         "the status was refused: %s" % self.wedged_status["refusal"])
        problems = control_class_problems(self.wedged_status)
        self.assertEqual(problems, [], "%s" % problems)
        problems = bypass_problems(self.wedged_status)
        self.assertEqual(problems, [], "%s" % problems)

    def test_the_status_names_the_request_that_is_running(self):
        problems = running_problems(self.the_wedged_status(), min_running_ms=self.RUNNING_FLOOR_MS)
        self.assertEqual(problems, [], "%s" % problems)
        running = self.wedged_status["control"]["running"]
        self.assertEqual(running["op"], "run_script", "the status names the wrong request: %r" % (running,))
        killed = self.kill["control"]["killed"]
        self.assertEqual(int(killed["connection"]), int(running["connection"]),
                         "the status and the kill name two different requests for one and the same running "
                         "one (%r vs %r): that reading is one fact, not a second mechanism" % (running, killed))
        self.assertEqual(str(killed["op"]), str(running["op"]),
                         "the two readings name different ops for one and the same running request: %r vs %r"
                         % (running, killed))

    def test_a_status_that_waited_its_turn_is_red(self):
        queued_like = dict(self.wedged_status)
        queued_like["queue"] = dict(self.wedged_status["queue"])
        queued_like["queue"]["waited_polls"] = 7
        queued_like["queue"]["waited_ms"] = 350
        queued_like["queue"]["control_answers"] = 0
        self.assertTrue(bypass_problems(queued_like),
                        "after putting the status in the queue that criterion is still green => it spins on "
                        "nothing")

    def test_a_status_that_names_no_running_request_is_red(self):
        silent = dict(self.the_wedged_status())
        silent["control"] = dict(self.wedged_status["control"], running=None)
        problems = running_problems(silent)
        self.assertTrue(problems, "a status that names nothing while one is running is still green => that "
                                  "criterion spins on nothing")
        self.assertIn("running", " ".join(problems))


    def test_a_status_names_the_queued_request_nobody_is_waiting_for(self):
        # control.abandoned 是此刻无主的条数，queue.abandoned 是累计的，两个数
        before = self.abandoned_before
        self.assertIsNotNone(before, "this criterion never got its baseline status")
        self.assertEqual(int((before.get("control") or {}).get("abandoned", -1)), 0,
                         "something was already unowned before this criterion let a caller go: %r"
                         % (before.get("control"),))
        self.assertEqual(int(before["queue"]["abandoned"]), 0,
                         "the cumulative reading was not zero before this criterion let a caller go: %r"
                         % before["queue"])
        response = self.the_wedged_status()
        problems = abandoned_problems(response)
        self.assertEqual(problems, [], "%s" % problems)
        self.assertEqual(int(response["control"]["abandoned"]), 1,
                         "the status names %r unowned requests while exactly one caller went away: %r"
                         % (response["control"]["abandoned"], response["control"]))
        self.assertEqual(int(response["queue"]["depth"]), int(before["queue"]["depth"]) + 1,
                         "the request nobody is waiting for is not the one still sitting in the queue "
                         "(%r -> %r): the peek must not consume anything, and it must not drop the "
                         "request either" % (before["queue"], response["queue"]))
        self.assertEqual((response["control"]["running"] or {}).get("op"), "run_script",
                         "the running reading was lost while the unowned one was judged: %r"
                         % (response["control"],))
        self.assertEqual(int(response["queue"]["started"]) - int(response["queue"]["answers"]), 1,
                         "the two readings disagree about how many requests are in flight: %r"
                         % response["queue"])

    def test_the_unowned_request_never_ran(self):
        self.assertFalse(os.path.exists(self.abandoned_marker),
                         "the request nobody was waiting for ran anyway (it left its marker): %s"
                         % self.abandoned_marker)

    def test_the_two_abandoned_readings_are_two_different_things(self):
        self.assertEqual(int(self.nothing["control"]["abandoned"]), 0,
                         "something is still unowned after the kill cleared that request: %r"
                         % self.nothing["control"])
        self.assertGreaterEqual(int(self.nothing["queue"]["abandoned"]), 1,
                                "the cumulative reading forgot the caller that went away: %r"
                                % self.nothing["queue"])
        self.assertEqual(int(self.after["queue"]["abandoned"]), int(self.nothing["queue"]["abandoned"]),
                         "the two ordinary answers after the kill disagree about the cumulative reading: "
                         "%r vs %r" % (self.after["queue"], self.nothing["queue"]))

    def test_a_status_that_names_nobody_unowned_is_red(self):
        silent = dict(self.the_wedged_status())
        silent["control"] = dict(self.wedged_status["control"], abandoned=0)
        problems = abandoned_problems(silent)
        self.assertTrue(problems, "a status that reports nobody unowned while a caller is gone is still "
                                  "green => that criterion spins on nothing")
        self.assertIn("abandoned", " ".join(problems))
        self.assertEqual(abandoned_problems(self.the_wedged_status()), [],
                         "control group: the real reading has to pass that criterion")

    def test_a_named_request_cell_that_is_not_a_count_is_red(self):
        self.assertEqual(count_problems(2, "control.abandoned"), [],
                         "control group: a plain count has to pass the shape criterion")
        for shape in (True, -1, "one", None):
            with self.subTest(shape=shape):
                broken = dict(self.nothing)
                broken["control"] = dict(self.nothing["control"], abandoned=shape)
                problems = control_class_problems(broken)
                self.assertTrue(problems, "control.abandoned=%r is still green => that cell has a shape to "
                                          "judge" % (shape,))
                self.assertIn("abandoned", " ".join(problems))

    def test_the_kill_was_answered_while_the_window_thread_was_stuck(self):
        self.assertFalse(self.kill["refused"], "the kill itself was refused: %s" % self.kill["refusal"])
        self.assertEqual(self.kill["exit_code"], 0,
                         "the kill is not the killed-one exit code: %r" % self.kill["exit_code"])
        self.assertIs(self.kill["ok"], True,
                      "ok has to be true when this answer's own verdict is yes: %r" % self.kill["ok"])
        problems = control_class_problems(self.kill)
        self.assertEqual(problems, [], "%s" % problems)

    def test_the_kill_bypasses_the_queue(self):
        problems = bypass_problems(self.kill)
        self.assertEqual(problems, [], "%s" % problems)
        queued_like = dict(self.kill)
        queued_like["queue"] = dict(self.kill["queue"])
        queued_like["queue"]["waited_polls"] = 7
        queued_like["queue"]["waited_ms"] = 350
        queued_like["queue"]["control_answers"] = 0
        self.assertTrue(bypass_problems(queued_like),
                        "after putting the kill in the queue that criterion is still green => it spins on "
                        "nothing")

    def test_the_kill_names_the_request_it_killed(self):
        killed = self.kill["control"]["killed"]
        self.assertIsInstance(killed, dict, "the kill did not name what it killed: %r" % self.kill["control"])
        self.assertEqual(killed["op"], "run_script", "the kill names the wrong request: %r" % (killed,))
        self.assertGreater(int(killed["running_ms"]), 0,
                           "the kill does not say how long it had been running: %r" % (killed,))
        self.assertGreaterEqual(int(killed["running_ms"]), self.RUNNING_FLOOR_MS,
                                "it had been running for at least %d ms when the kill went out (the "
                                "criterion waited for the port to report that floor), but the answer "
                                "says %r ms" % (self.RUNNING_FLOOR_MS, killed["running_ms"]))
        self.assertGreater(int(killed["connection"]), 0,
                           "the kill does not say whose request it was (which connection): %r" % (killed,))
        self.assertTrue(str(killed["peer"]).strip(), "the kill names no peer for it: %r" % (killed,))
        self.assertIn("run_script", self.kill["text"],
                      "the sentence itself does not name that request: %s" % self.kill["text"])

    def test_the_run_away_script_ended_with_a_traceback(self):
        self.assertIsNotNone(self.spun, "the run-away script never came back at all")
        self.assertEqual(self.spun["exit_code"], 1,
                         "a script that was interrupted is 'ran, judged no': %r" % self.spun["exit_code"])
        self.assertFalse(self.spun["refused"], "the interrupt is not a refusal: %s" % self.spun["refusal"])
        self.assertIs(self.spun["ok"], False,
                      "an interrupted run is 'ran, judged no', so ok has to be false: %r" % self.spun["ok"])
        self.assertIn("KeyboardInterrupt", self.spun["traceback"],
                      "the killed script did not end in a traceback: %s" % fold(self.spun["text"]))

    def test_the_window_answers_again_afterwards(self):
        self.assertEqual(self.after["exit_code"], 0,
                         "the window is not answering again after the kill: %s" % fold(self.after["text"]))
        self.assertIn("state", self.after, "an ordinary answer after a kill lost its readings")
        live = self.port.ask_json({"op": WINDOW_OP})
        self.assertGreater(int(live["window"]["event_polls"]), int(self.before_window["window"]["event_polls"]),
                           "the window's own poll counter did not move across this trip")

    def test_every_queued_request_got_its_own_named_refusal(self):
        self.assertGreaterEqual(int(self.kill["control"]["cleared"]), 2,
                                "the kill did not clear the two requests that were waiting behind it: %r"
                                % self.kill["control"])
        for name, response in (("the first one", self.queued_one), ("the second one", self.queued_two)):
            with self.subTest(request=name):
                self.assertIsNotNone(response, "%s never got an answer (a queued request is answered by name, "
                                               "it is not silently dropped)" % name)
                self.assertTrue(response["refused"], "%s was not refused: %s" % (name, response["text"]))
                self.assertEqual(response["exit_code"], 2,
                                 "%s is not the refusal exit code: %r" % (name, response["exit_code"]))
                for needle in ("kill", "nothing was done"):
                    self.assertIn(needle, response["refusal"],
                                  "%s did not get a refusal that names what happened: %s"
                                  % (name, response["refusal"]))
                self.assertEqual(control_class_problems(response), [],
                                 "%s: it was answered by the wire thread, so it carries no readings" % name)
                self.assertGreater(int(response["queue"]["waited_ms"]), 0,
                                   "%s does not report having waited in the queue: %r"
                                   % (name, response["queue"]))
        self.assertGreaterEqual(int(self.after["queue"]["cleared"]), 2,
                                "the queue does not show that two requests were cleared: %r"
                                % self.after["queue"])

    def test_a_refused_kill_did_nothing(self):
        self.assertTrue(self.refused["refused"],
                        "a kill with a field it does not take was not refused: %s" % self.refused["text"])
        self.assertEqual(self.refused["exit_code"], 2,
                         "that refusal is not the refusal exit code: %r" % self.refused["exit_code"])
        self.assertIsNone(self.refused["control"]["killed"],
                          "a refused kill claims it killed something: %r" % self.refused["control"])
        self.assertEqual(self.refused["control"]["cleared"], 0,
                         "a refused kill cleared the queue: %r" % self.refused["control"])
        self.assertTrue(self.still_wedged_after_the_refusal,
                        "the refused kill killed the run-away script (a refusal = nothing was done)")

    def test_the_three_exit_codes_are_the_three_verdicts(self):
        self.assertEqual(self.kill["exit_code"], 0, "it killed the one that was running => 0")
        self.assertEqual(self.nothing["exit_code"], 1, "nothing was running => 1 (it ran, the verdict is no)")
        self.assertEqual(self.refused["exit_code"], 2, "it was refused => 2")
        self.assertEqual(sorted([self.kill["exit_code"], self.nothing["exit_code"],
                                 self.refused["exit_code"]]), [0, 1, 2],
                         "the three cases do not carry the three documented codes")
        self.assertIsNone(self.nothing["control"]["killed"],
                          "the 'nothing was running' answer names a victim: %r" % self.nothing["control"])

    def test_both_envelopes_read_that_one_field_the_same_way(self):
        cases = (("judged yes (exit_code 0, not refused)", 0, False, self.before, self.kill),
                 ("judged no (exit_code 1, not refused)", 1, False, self.spun, self.nothing),
                 ("refused (exit_code 2, refused)", 2, True, self.unknown_operator, self.refused))
        for name, exit_code, refused, ordinary, control in cases:
            with self.subTest(outcome=name):
                for side, response in (("the ordinary envelope", ordinary),
                                       ("the control-class envelope", control)):
                    self.assertIsNotNone(response, "%s never answered %s" % (side, name))
                    self.assertEqual((int(response["exit_code"]), bool(response["refused"])),
                                     (exit_code, refused),
                                     "%s did not land on the outcome this pair is about: %r"
                                     % (side, response))
                    self.assertIs(response["ok"], exit_code == 0 and not refused,
                                  "%s: ok is not 'this verdict is yes' (%s): %r"
                                  % (side, name, response["ok"]))
                self.assertIs(ordinary["ok"], control["ok"],
                              "the two envelopes gave two different answers for the same outcome (%s): "
                              "ordinary %r vs control-class %r" % (name, ordinary["ok"], control["ok"]))
        old_reading = not self.spun["refused"]
        self.assertIsNot(old_reading, self.nothing["ok"],
                         "the old reading of the ordinary envelope happens to agree with the control-class "
                         "answer for (1, False) => this criterion cannot tell the two readings apart")

    def test_with_nobody_asking_the_long_work_was_never_interrupted(self):
        self.assertEqual(self.long_run["exit_code"], 0,
                         "a long pure-Python loop was interrupted although nobody asked for it: %s"
                         % fold(self.long_run["text"]))
        self.assertFalse(self.long_run["refused"], "that run was refused: %s" % self.long_run["refusal"])
        self.assertEqual(self.long_run["traceback"], "",
                         "it ended with a traceback although nobody asked for it: %s"
                         % self.long_run["traceback"])
        reported = int(queue_facts(self.long_running)[3])
        self.assertGreaterEqual(reported, self.LONG_RUNNING_FLOOR_MS,
                                "the port never reported that loop as running for at least %d ms (it "
                                "reported %d ms): the sample judges nothing"
                                % (self.LONG_RUNNING_FLOOR_MS, reported))
        self.assertTrue(os.path.exists(self.long_sentinel),
                        "the loop never reached its last line: it was interrupted although nobody asked "
                        "for it")
        with open(self.long_sentinel, encoding="utf-8") as handle:
            spins = int(handle.read().strip() or "0")
        self.assertGreater(spins, 0, "the loop body never ran at all (the sample judges nothing)")
        self.assertEqual(int(self.long_run["queue"]["control_answers"]),
                         int(self.long_after["queue"]["control_answers"]),
                         "an interrupt was raised although nobody asked for one (a control-class request "
                         "was answered between that loop and the reading right after it, and the only one "
                         "that could interrupt it is kill: there is no execution budget)")




class TheKillCancelsTheCancellableLongWorkTest(unittest.TestCase):
    # 已经跑起来的烘焙拦不住，所以目标文件不存在只可能来自协作取消那条路

    EXPORT_MODEL = os.path.join(FIXTURES, "content-rich.pmx")
    EXPORT_MOTION = os.path.join(FIXTURES, "content-rich.vmd")

    @classmethod
    def setUpClass(cls):
        cls.hold = a_hold_dir(TMP, "kill-export-hold")
        cls.port = Port(label="kill-export", env={EXPORT_HOLD_INJECTION: cls.hold})
        cls.load = cls.port.ask_json(
            {"op": "run_script",
             "script": "import mmdm\nmmdm.invoke_operator('open_model', path=%r)['data']\nmmdm.invoke_operator('open_motion', path=%r)['data']\n"
                       "mmdm.invoke_operator('state')['data']" % (cls.EXPORT_MODEL, cls.EXPORT_MOTION)})
        cls.product = os.path.join(cls.port.data, "killed-baked.vmd")
        cls.plain_product = os.path.join(cls.port.data, "after-the-kill-baked.vmd")
        for leftover in (cls.product, cls.plain_product):
            if os.path.exists(leftover):
                os.remove(leftover)
        code = ("import mmdm\n"
                "mmdm.invoke_operator('export_baked_vmd', path=%r)['data']\n" % cls.product)
        answers = {}

        def ask_export():
            answers["answer"] = cls.port.ask_json({"op": "run_script", "script": code})

        cls.export_thread = threading.Thread(target=ask_export, daemon=True)
        cls.export_thread.start()
        cls.parked = park_the_flight(the_ports_own_status(cls.port), cls.hold, answers,
                                     want_op="run_script")
        cls.kill = cls.port.ask_json({"op": "kill"})
        cls.export_thread.join()
        cls.export = answers.get("answer")
        cls.product_after_the_kill = os.path.exists(cls.product)
        open_the_hold(cls.hold)
        plain_answer = {}

        def ask_plain():
            plain_answer["answer"] = cls.port.ask_json(
                {"op": "run_script",
                 "script": "import mmdm\nmmdm.invoke_operator('export_baked_vmd', path=%r)['data']"
                           % cls.plain_product})

        cls.plain_thread = threading.Thread(target=ask_plain, daemon=True)
        cls.plain_thread.start()
        cls.nowhere = a_hold_dir(TMP, "kill-export-nowhere")
        cls.not_parked = park_the_flight(the_ports_own_status(cls.port), cls.nowhere, plain_answer,
                                        want_op="run_script")
        cls.plain_thread.join()
        cls.plain = plain_answer["answer"]
        cls.after = cls.port.ask_json({"op": "status"})
        print("[T92] the export was parked for the kill: %s (running=%r, held=%s, depth=%s); the premise "
              "verdict: %r" % (cls.parked["parked"], cls.parked["running_op"], cls.parked["held"],
                               cls.parked["queue_depth"], parked_problems(cls.parked, "run_script")))

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_the_flight_really_was_parked_before_the_kill(self):
        problems = parked_problems(self.parked, "run_script")
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertTrue(self.load["state"]["has_motion"],
                        "the session has no motion, so there was nothing to bake: %s" % fold(self.load["text"]))

    def test_the_premise_judgement_has_teeth(self):
        broken = dict(self.parked)
        broken["held"] = False
        problems = parked_problems(broken, "run_script")
        self.assertTrue(problems, "flipping 'the seam reported itself' leaves the judgement green: it "
                                  "judges nothing")
        self.assertTrue(all(PREMISE_NOT_MET in line for line in problems),
                        "that red does not name the premise: %s" % "\n".join(problems))
        finished = dict(self.parked, answered_while_parked=True)
        problems = parked_problems(finished, "run_script")
        self.assertTrue(problems, "a flight that answered before it could be held is still green")
        self.assertTrue(all(PREMISE_NOT_MET in line for line in problems),
                        "that red does not name the premise: %s" % "\n".join(problems))
        unnamed = dict(self.parked, running_op="run_operator")
        problems = parked_problems(unnamed, "run_script")
        self.assertTrue(problems, "a flight the port does not name is still green")
        self.assertTrue(all(PREMISE_NOT_MET in line for line in problems),
                        "that red does not name the premise: %s" % "\n".join(problems))
        self.assertEqual(parked_problems(self.parked, "run_script"), [])

    def test_the_same_judgement_names_the_premise_when_nothing_was_parked(self):
        problems = parked_problems(self.not_parked, "run_script")
        self.assertTrue(problems, "a run where the seam never reported itself is still green")
        self.assertTrue(all(PREMISE_NOT_MET in line for line in problems),
                        "that red does not name the premise: %s" % "\n".join(problems))
        self.assertTrue(self.not_parked["answered_while_parked"],
                        "this counter-proof is about a flight that answered before it could be held: %r"
                        % (self.not_parked,))
        self.assertEqual(self.plain["exit_code"], 0,
                         "the export that was never parked did not run: %s"
                         % fold(self.plain.get("refusal") or self.plain.get("text")))
        self.assertTrue(os.path.isfile(self.plain_product),
                        "the export that was never parked installed nothing: %s" % self.plain_product)

    def test_the_kill_names_the_long_work_it_stopped(self):
        self.assertEqual(self.kill["exit_code"], 0,
                         "the kill did not report having killed something: %r" % self.kill["exit_code"])
        killed = self.kill["control"]["killed"]
        self.assertIsInstance(killed, dict, "the kill did not name what it killed: %r" % self.kill["control"])
        self.assertEqual(killed["op"], "run_script", "the kill names the wrong request: %r" % (killed,))

    def test_the_cancelled_export_installed_nothing(self):
        blob = "%s\n%s\n%s" % (self.export.get("text") or "", self.export.get("traceback") or "",
                                self.export.get("refusal") or "")
        self.assertFalse(self.product_after_the_kill,
                         "the target holds a product: the export was NOT stopped at its next progress "
                         "boundary (a bake that is already running installs its own product when it "
                         "finishes) - %s; the kill found %r; the export answered %r: %s"
                         % (self.product, self.kill.get("control"), self.export.get("exit_code"),
                            fold(blob)))

    def test_the_stopped_export_says_what_happened(self):
        blob = "%s\n%s\n%s" % (self.export.get("text") or "", self.export.get("traceback") or "",
                                self.export.get("refusal") or "")
        self.assertTrue(blob.strip(), "the stopped export came back with nothing at all")
        self.assertTrue("CANCELLED" in blob.upper() or "KeyboardInterrupt" in blob,
                        "the stopped export does not say it was stopped: %s" % fold(blob))
        self.assertNotEqual(self.export["exit_code"], 0,
                            "the stopped export was judged as having run fine: %s" % fold(blob))

    def test_the_cancel_did_not_linger_onto_the_next_export(self):
        self.assertEqual(self.plain["exit_code"], 0,
                         "the export after the kill did not run: %s"
                         % fold(self.plain.get("refusal") or self.plain.get("text")))
        self.assertTrue(os.path.isfile(self.plain_product),
                        "the export after the kill installed nothing: the cancel lingered (every export "
                        "clears that flag when it starts, so a kill that happened before it must not "
                        "touch it): %s" % self.plain_product)


class TheSendFailureHasANameTest(unittest.TestCase):


    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="send-fault", env={SEND_FAULT_INJECTION: "error,zero"})
        cls.request = b'{"op": "run_script", "script": "1 + 1"}' + b"\x00"
        cls.error_body = cls.port.ask_raw(cls.request)
        cls.zero_body = cls.port.ask_raw(cls.request)
        cls.after_arms_lines = await_port_warns(cls.port, 2)
        cls.normal_body = cls.port.ask_raw(cls.request)
        cls.reading = cls.port.ask_json({"op": "run_script", "script": "1 + 1"})
        cls.queue = cls.reading["queue"]
        cls.after_normal_lines = port_warn_lines(cls.port)
        cls.window = cls.port.ask_json({"op": WINDOW_OP})["window"]
        cls.dropped = int(cls.window["dropped"])

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def wire_bytes(self, line):
        match = BYTES_ON_THE_WIRE.search(line)
        self.assertIsNotNone(match, "that line does not say how much of the response was on the wire: %r"
                             % line)
        return tuple(int(piece) for piece in match.groups())

    def test_a_send_error_is_named_with_its_number_and_leaves_a_half_response(self):
        named = [line for line in self.after_arms_lines
                 if ("Win32 error %d" % INJECTED_SEND_ERROR) in line]
        self.assertEqual(len(named), 1,
                         "the window's own stderr does not name the send that failed with its Win32 error "
                         "(%d); the lines it has: %r" % (INJECTED_SEND_ERROR, self.after_arms_lines))
        sent, whole = self.wire_bytes(named[0])
        self.assertEqual(sent, len(self.error_body),
                         "the line and the caller disagree about how much of that answer went out "
                         "(%d vs %d bytes): %r" % (sent, len(self.error_body), named[0]))
        self.assertGreater(whole, sent,
                           "the caller is not holding a half response (%d of %d bytes): %r"
                           % (sent, whole, named[0]))

    def test_a_zero_byte_send_gets_a_line_of_its_own(self):
        error_lines = [line for line in self.after_arms_lines if "Win32 error" in line]
        others = [line for line in self.after_arms_lines if line not in error_lines]
        self.assertEqual(len(others), 1,
                         "a zero-byte send has to be said on a line of its own (folding both deaths into one "
                         "vague 'the write failed' is what this criterion is against); the lines it has: %r"
                         % (self.after_arms_lines,))
        sent, whole = self.wire_bytes(others[0])
        self.assertEqual(sent, len(self.zero_body),
                         "the line and the caller disagree about how much of that answer went out "
                         "(%d vs %d bytes): %r" % (sent, len(self.zero_body), others[0]))
        self.assertGreater(whole, sent,
                           "the caller is not holding a half response (%d of %d bytes): %r"
                           % (sent, whole, others[0]))

    def test_the_two_deaths_are_counted_separately_and_both_count_as_dropped(self):
        for field in ("send_errors", "send_zero"):
            with self.subTest(field=field):
                value = self.queue.get(field)
                self.assertTrue(isinstance(value, int) and not isinstance(value, bool),
                                "queue.%s is %r: the two deaths of the sending half have to be readable "
                                "from the port's own counters: %r" % (field, value, self.queue))
        self.assertEqual(int(self.queue["send_errors"]), 1,
                         "queue.send_errors=%r: exactly one send failed with an error on this window (the "
                         "injected one): %r" % (self.queue["send_errors"], self.queue))
        self.assertEqual(int(self.queue["send_zero"]), 1,
                         "queue.send_zero=%r: exactly one send came back with 0 bytes on this window (the "
                         "injected one), and it must not be mixed into send_errors: %r"
                         % (self.queue["send_zero"], self.queue))
        self.assertEqual(self.dropped, int(self.queue["send_errors"]) + int(self.queue["send_zero"]),
                         "the two new deaths do not also add into dropped (that is the total 'the answer "
                         "could not be written'): dropped=%d, %r" % (self.dropped, self.queue))

    def test_the_normal_request_after_the_injections_leaves_no_new_line_and_no_new_count(self):
        self.assertEqual(self.after_normal_lines, self.after_arms_lines,
                         "the ordinary request after the injections left a new warning line on the window's "
                         "stderr: %r" % (self.after_normal_lines,))
        self.assertTrue(self.normal_body.endswith(b"\x00"),
                        "the ordinary request did not get a whole answer: %r" % self.normal_body[:160])
        answer = json.loads(self.normal_body.rstrip(b"\x00").decode("utf-8"))
        self.assertEqual((int(answer["exit_code"]), bool(answer["refused"])), (0, False),
                         "the ordinary request was not answered normally: %r" % answer)
        for field in ("send_errors", "send_zero"):
            self.assertEqual(int(self.queue[field]), 1,
                             "the ordinary request moved queue.%s: %r" % (field, self.queue))
