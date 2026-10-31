#!/usr/bin/env python3
# WINDOW-MODULE: 模态闸门那一半要一台起得来对话框的宿主，所以它在 tests/window_ledger.py 里有一笔窗口冷启预算。
"""The wire's kill request, judged from outside: an answer that comes through a stuck host.

A client that knows only {"type": "kill"} stops the request the host's thread is busy with and clears
what is waiting behind it, and reads the same five cells back. Three different callers get three
different errors: the killed run is told an interrupt stopped it (not that its code failed), each
request dropped out of the queue is told a kill cleared it, and a kill with nothing to stop says so.
The whole family is written against one host: an endless loop occupies the session's thread while the
wire keeps answering, so "it answered" is itself the reading that kill did not queue behind the thing
it was asked to stop. Every expected value below is what the product reported; the counter-proofs
corrupt one cell (or one reading) and require the same judging function to go red.
"""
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

from control_port_support import (                        # noqa: E402
    MODAL_INJECTION,
    SCRIPT_ANSWER_FIELDS,
    Port,
    a_hold_dir,
    a_kill_request,
    ask_the_wire,
    kill_the_wire,
    run_code,
    wait_for_a_reading,
)
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

import tmp_root                                              # noqa: E402

TMP = tmp_root.tmp_dir("t383-kill")

# 打进死循环之前先落一个盘上的标记：标记出现 = 这一跑真的进了循环，之后才轮得到 kill
STUCK = ("import sys\n"
         "result['started'] = True\n"
         "print('before the loop')\n"
         "print('warned', file=sys.stderr)\n"
         "open(%r, 'w').close()\n"
         "while True:\n"
         "    pass\n")
STUCK_RESULT = {"started": True}
STUCK_STDOUT = "before the loop\n"
STUCK_STDERR = "warned\n"

# 排队那几条的代码：真跑起来会留下文件并抛一个点名的异常，两样都不该发生
NEVER_RUNS = ("open(%r, 'w').close()\n"
              "raise AssertionError('this code must never run')\n")
NEVER_RAN_NAME = "AssertionError"

CRASH = "raise ValueError('boom')\n"
CRASH_NAME = "ValueError"
CRASH_LINE = 1

WAITERS = 3

# 探活的那一条：什么也不跑，由端口线程当场答出来（它不是 kill，所以不动任何东西）
PROBE = {"type": "no_such_request_type"}


def damaged(answer, **cells):
    doctored = dict(answer)
    for name, value in cells.items():
        if value is None:
            doctored.pop(name, None)
        else:
            doctored[name] = value
    return doctored


def shape_problems(answer, what):
    if not isinstance(answer, dict):
        return ["%s: the answer is not one JSON object: %r" % (what, answer)]
    problems = []
    missing = [name for name in SCRIPT_ANSWER_FIELDS if name not in answer]
    if missing:
        problems.append("%s: the five cells are not all there (missing %s): %r"
                        % (what, missing, sorted(answer)))
    extra = sorted(name for name in answer if name not in SCRIPT_ANSWER_FIELDS)
    if extra:
        problems.append("%s: it carries cells this shape does not have: %s" % (what, extra))
    if answer.get("status") not in ("ok", "error"):
        problems.append("%s: status is neither 'ok' nor 'error': %r" % (what, answer.get("status")))
    for name in ("stdout", "stderr", "message"):
        if name in answer and not isinstance(answer[name], str):
            problems.append("%s: %s is not text: %r" % (what, name, answer[name]))
    return problems


def nothing_ran_problems(answer, what):
    problems = []
    if answer.get("result") != {}:
        problems.append("%s: nothing ran, so result has to be the empty object: %r" % (what, answer.get("result")))
    if answer.get("stdout") != "" or answer.get("stderr") != "":
        problems.append("%s: nothing ran, so both streams have to be empty: stdout=%r stderr=%r"
                        % (what, answer.get("stdout"), answer.get("stderr")))
    return problems


def one_message_line(answer, what):
    problems = []
    message = answer.get("message")
    if not isinstance(message, str) or not message.strip():
        problems.append("%s: no message says what happened: %r" % (what, message))
    elif "\n" in message:
        problems.append("%s: the message is not one line: %r" % (what, message))
    return problems


def stopped_problems(answer):
    """A kill that really stopped something: ok, nothing in result, one line naming what it did."""
    problems = shape_problems(answer, "a kill that stopped something")
    if answer.get("status") != "ok":
        problems.append("a kill that stopped the request the host was busy with is not ok: status=%r message=%r"
                        % (answer.get("status"), answer.get("message")))
    problems += nothing_ran_problems(answer, "a kill")
    problems += one_message_line(answer, "a kill")
    message = str(answer.get("message") or "").lower()
    if "kill" not in message:
        problems.append("the kill's message does not name what stopped the run: %r" % (answer.get("message"),))
    return problems


def nothing_to_kill_problems(answer):
    problems = shape_problems(answer, "a kill with nothing running")
    if answer.get("status") != "error":
        problems.append("a kill with nothing to stop is not reported as error: status=%r message=%r"
                        % (answer.get("status"), answer.get("message")))
    problems += nothing_ran_problems(answer, "a kill")
    problems += one_message_line(answer, "a kill")
    message = str(answer.get("message") or "").lower()
    if "nothing" not in message:
        problems.append("the message does not say there was nothing to kill: %r" % (answer.get("message"),))
    return problems


def interrupted_problems(answer, want_stderr=STUCK_STDERR):
    """The killed run's own caller: an error that names the interruption and keeps what it had."""
    problems = shape_problems(answer, "the run a kill stopped")
    if answer.get("status") != "error":
        problems.append("the run a kill stopped is not reported as error: status=%r message=%r"
                        % (answer.get("status"), answer.get("message")))
    problems += one_message_line(answer, "the run a kill stopped")
    message = str(answer.get("message") or "").lower()
    if "kill" not in message or "interrupt" not in message:
        problems.append("the message does not say this run was interrupted by a kill (no 'kill' or no "
                        "'interrupt'): %r" % (answer.get("message"),))
    if answer.get("result") != STUCK_RESULT:
        problems.append("result does not carry what the run put there before the interrupt: %r (expected %r)"
                        % (answer.get("result"), STUCK_RESULT))
    if answer.get("stdout") != STUCK_STDOUT:
        problems.append("stdout is not what the run printed before the interrupt: %r (expected %r)"
                        % (answer.get("stdout"), STUCK_STDOUT))
    stderr = answer.get("stderr")
    if not isinstance(stderr, str) or not stderr.startswith(want_stderr):
        problems.append("stderr does not start with what the run wrote there before the interrupt: %r (expected it "
                        "to start with %r)" % (stderr, want_stderr))
    elif "Traceback (most recent call last)" not in stderr:
        problems.append("stderr carries no traceback of the interrupt: %r" % (stderr,))
    return problems


def failed_by_itself_problems(answer):
    problems = shape_problems(answer, "a script that raised")
    if answer.get("status") != "error":
        problems.append("a script that raised is not reported as error: status=%r" % (answer.get("status"),))
    problems += one_message_line(answer, "a script that raised")
    message = str(answer.get("message") or "")
    if CRASH_NAME not in message:
        problems.append("the message does not name the exception the script raised (no %r): %r"
                        % (CRASH_NAME, message))
    if "line %d" % CRASH_LINE not in message:
        problems.append("the message does not name where it was raised (no 'line %d'): %r" % (CRASH_LINE, message))
    return problems


def told_apart_problems(interrupted, failed):
    """A kill and a bug in the script are two different events and have to read as two."""
    problems = []
    if not isinstance(interrupted, dict) or not isinstance(failed, dict):
        return ["both answers have to be JSON objects to be told apart: %r / %r" % (interrupted, failed)]
    if interrupted.get("message") == failed.get("message"):
        problems.append("the kill and the script's own crash carry the same message, so a caller cannot tell them "
                        "apart: %r" % (interrupted.get("message"),))
    if CRASH_NAME in str(interrupted.get("message")):
        problems.append("the run a kill stopped blames the script's own exception: %r" % (interrupted.get("message"),))
    if "kill" in str(failed.get("message")).lower():
        problems.append("the script's own crash is worded as a kill: %r" % (failed.get("message"),))
    return problems


def dropped_problems(answer, what):
    """A request a kill cleared out of the queue: its own named error, and it never ran."""
    problems = shape_problems(answer, what)
    if answer.get("status") != "error":
        problems.append("%s: a request dropped out of the queue is not reported as error: status=%r message=%r"
                        % (what, answer.get("status"), answer.get("message")))
    problems += nothing_ran_problems(answer, what)
    problems += one_message_line(answer, what)
    message = str(answer.get("message") or "").lower()
    if "kill" not in message:
        problems.append("%s: the message does not name the kill that dropped it: %r" % (what, answer.get("message")))
    if "queue" not in message:
        problems.append("%s: the message does not say it was cleared out of the queue: %r"
                        % (what, answer.get("message")))
    if NEVER_RAN_NAME.lower() in message:
        problems.append("%s: the message blames the script, whose code never ran: %r" % (what, answer.get("message")))
    return problems


def ran_problems(answer):
    problems = shape_problems(answer, "a run sent before a dialog came up")
    if answer.get("status") != "ok":
        problems.append("the run that waited for the dialog is not ok: status=%r message=%r"
                        % (answer.get("status"), answer.get("message")))
    if answer.get("result") != {"ran": True}:
        problems.append("result does not carry what the run put there: %r" % (answer.get("result"),))
    if answer.get("stdout") != "ran\n":
        problems.append("stdout is not what the run printed: %r" % (answer.get("stdout"),))
    if answer.get("message") != "":
        problems.append("a run with nothing wrong carries a message: %r" % (answer.get("message"),))
    return problems


def gate_problems(seen, answer):
    """seen: one entry per reading, taken in order, each with what was known when it was asked.

    The gate is read off two facts that one round trip each proves: the request had not answered yet,
    and the host answered that round trip anyway (a probe the wire thread answers itself). A port that
    took the request while a dialog was up would answer it before the second such reading.
    """
    problems = []
    if not seen:
        return ["not one reading was taken while the request was in flight"]
    waiting = [reading for reading in seen
               if reading.get("it_had_not_answered") and reading.get("the_host_answered")]
    if len(waiting) < WAITING_READINGS:
        problems.append("the premise was not met: %d reading(s) showed this request still unanswered while the "
                        "host answered the wire, and a dialog that holds a request has to keep it unanswered "
                        "across more than one round trip (the %d readings taken were %r)"
                        % (len(waiting), len(seen), seen[:4]))
    problems += ran_problems(answer)
    return problems


WAITING_READINGS = 2


def a_good_gate_reading():
    return [{"it_had_not_answered": True, "the_host_answered": True},
            {"it_had_not_answered": True, "the_host_answered": True},
            {"it_had_not_answered": True, "the_host_answered": True}]


def a_good_ran_answer():
    return {"status": "ok", "result": {"ran": True}, "stdout": "ran\n", "stderr": "", "message": ""}


def wait_for_the_file(path, what, attempts=2000000):
    for _ in range(attempts):
        if os.path.exists(path):
            return
    raise AssertionError("%s: the premise was not met (%s never appeared, so the request never reached the "
                         "place this criterion needs it in)" % (what, path))


def the_host_is_answering(host):
    """One round trip the wire thread answers itself: it proves the port is alive while the run is not."""
    answer = ask_the_wire(host.port, PROBE)
    return PROBE["type"] in str(answer.get("message"))


def wait_for_an_answer(host, answers, label, what, attempts=400):
    # 等一条答案到达：每问一次就是一次往返，答案由那一条线程在下一个往返里送出来（不是睡，也不是取钟）。
    wait_for_a_reading(lambda: the_host_is_answering(host), lambda answering: label in answers,
                       attempts=attempts, what="%s to be answered" % what)
    return answers[label]


class TheKillReachesAStuckHostTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.host = PortOnAHostWithNoWindow(label="t383")

    @classmethod
    def tearDownClass(cls):
        cls.host.close()

    def send_in_the_background(self, answers, label, code):
        def ask():
            answers[label] = run_code(self.host.port, code)

        thread = threading.Thread(target=ask, daemon=True)
        thread.start()
        return thread

    def test_a_kill_answers_through_a_dead_loop_and_that_run_says_it_was_killed(self):
        work = a_hold_dir(TMP, "dead-loop")
        marker = os.path.join(work, "in-the-loop")
        answers = {}
        stuck = self.send_in_the_background(answers, "stuck", STUCK % marker)
        wait_for_the_file(marker, "the endless loop")
        self.assertTrue(the_host_is_answering(self.host),
                        "the port stopped answering while the session's thread was stuck, so the kill below would "
                        "not be a reading about a stuck host at all")

        # 这一条能从死循环里答出来就是判定：占着宿主线程的那一跑只能被 interrupt 收尾，而 kill 的答案到了。
        kill = kill_the_wire(self.host.port)
        problems = stopped_problems(kill)
        problems += interrupted_problems(
            wait_for_an_answer(self.host, answers, "stuck", "the run a kill stopped"))
        stuck.join()

        # 同一个端口在杀完之后照旧服务：同样的调用不再被那条死循环挡住
        after = run_code(self.host.port, "result['again'] = True\nprint('again')\n")
        if after.get("status") != "ok" or after.get("result") != {"again": True} or after.get("stdout") != "again\n":
            problems.append("the port did not run a plain request after the kill: %r" % (after,))

        # 一次普通的脚本崩溃走同一个 error 通道，但说的是另一件事
        failed = run_code(self.host.port, CRASH)
        problems += failed_by_itself_problems(failed)
        problems += told_apart_problems(answers.get("stuck"), failed)
        self.assertEqual(problems, [], "\n".join(problems) + "\nthe answers were kill=%s stuck=%s failed=%s"
                         % (json.dumps(kill, sort_keys=True), json.dumps(answers.get("stuck"), sort_keys=True),
                            json.dumps(failed, sort_keys=True)))

    def test_a_kill_drops_every_request_waiting_behind_the_one_it_kills(self):
        work = a_hold_dir(TMP, "queue")
        marker = os.path.join(work, "in-the-loop")
        answers = {}
        stuck = self.send_in_the_background(answers, "stuck", STUCK % marker)
        wait_for_the_file(marker, "the endless loop")
        threads = []
        for index in range(WAITERS):
            label = "waiter-%d" % index
            path = os.path.join(work, label)
            threads.append(self.send_in_the_background(answers, label, NEVER_RUNS % path))
        # 前提：那三条还没答，而宿主照旧答得出东西 —— 占着线程的那一跑因此真的挡在它们前面。
        wait_for_a_reading(lambda: the_host_is_answering(self.host),
                           lambda answering: all("waiter-%d" % index not in answers for index in range(WAITERS)),
                           what="the %d requests to be waiting behind the one that is running" % WAITERS)

        kill = kill_the_wire(self.host.port)
        stuck_answer = wait_for_an_answer(self.host, answers, "stuck", "the run a kill stopped")
        dropped_answers = [wait_for_an_answer(self.host, answers, "waiter-%d" % index,
                                              "a request the kill dropped")
                           for index in range(WAITERS)]
        stuck.join()
        for thread in threads:
            thread.join()

        problems = stopped_problems(kill)
        if str(WAITERS) not in str(kill.get("message") or ""):
            problems.append("the kill's message does not say how many requests it dropped out of the queue (no %r): "
                            "%r" % (str(WAITERS), kill.get("message")))
        for index in range(WAITERS):
            label = "waiter-%d" % index
            path = os.path.join(work, label)
            problems += dropped_problems(dropped_answers[index], label)
            if os.path.exists(path):
                problems.append("%s: its code ran although a kill cleared it out of the queue (%s exists)"
                                % (label, path))
        problems += interrupted_problems(stuck_answer)
        self.assertEqual(problems, [], "\n".join(problems) + "\nthe answers were kill=%s stuck=%s waiters=%s"
                         % (json.dumps(kill, sort_keys=True), json.dumps(stuck_answer, sort_keys=True),
                            json.dumps(dropped_answers, sort_keys=True)))

    def test_a_kill_with_nothing_running_answers_error(self):
        # 前提：前一条请求真的跑完了（它自己的答案就是这件事的读数），所以这一刻谁也没在跑。
        ran = run_code(self.host.port, "result['done'] = True\n")
        self.assertEqual(ran.get("status"), "ok",
                         "the premise was not met: the run in front of this kill did not finish: %r" % (ran,))
        problems = []
        first = kill_the_wire(self.host.port)
        problems += nothing_to_kill_problems(first)
        again = kill_the_wire(self.host.port)
        problems += nothing_to_kill_problems(again)
        extra = ask_the_wire(self.host.port, dict(a_kill_request(), script="this field is not its argument"))
        problems += nothing_to_kill_problems(extra)
        self.assertEqual(problems, [], "\n".join(problems) + "\nthe answers were %s"
                         % json.dumps([first, again, extra], sort_keys=True))

    def test_the_criteria_go_red_when_the_answers_are_corrupted(self):
        stopped = {"status": "ok", "result": {}, "stdout": "", "stderr": "",
                   "message": "a kill stopped the request from connection 4 (127.0.0.1:1), which had been running "
                              "for 3 ms on result['started'] = True, raising one interpreter interrupt for it; "
                              "nothing was waiting behind it"}
        self.assertEqual(stopped_problems(stopped), [])
        for what, doctored in (
            ("the status says error", damaged(stopped, status="error")),
            ("a result cell", damaged(stopped, result={"kept": 1})),
            ("a stdout cell", damaged(stopped, stdout="text")),
            ("no message", damaged(stopped, message="")),
            ("a message that names nothing", damaged(stopped, message="done")),
            ("an extra cell", damaged(stopped, protocol="mmdm.control/8")),
            ("a cell taken away", damaged(stopped, message=None)),
        ):
            self.assertTrue(stopped_problems(doctored),
                            "%s: the same judging function accepted a corrupted kill answer: %r"
                            % (what, doctored))

        nothing = {"status": "error", "result": {}, "stdout": "", "stderr": "",
                   "message": "nothing was running to kill, and nothing was waiting in the queue"}
        self.assertEqual(nothing_to_kill_problems(nothing), [])
        for what, doctored in (
            ("the status says ok", damaged(nothing, status="ok")),
            ("a result cell", damaged(nothing, result={"kept": 1})),
            ("a message that does not say nothing was running", damaged(nothing, message="a kill stopped it")),
        ):
            self.assertTrue(nothing_to_kill_problems(doctored),
                            "%s: the same judging function accepted a corrupted answer: %r" % (what, doctored))

        interrupted = {"status": "error", "result": STUCK_RESULT, "stdout": STUCK_STDOUT,
                       "stderr": STUCK_STDERR + "Traceback (most recent call last):\nKeyboardInterrupt\n",
                       "message": "this run was interrupted by a kill: an interpreter interrupt was raised while "
                                  "it was running and the run stopped on that"}
        self.assertEqual(interrupted_problems(interrupted), [])
        for what, doctored in (
            ("the status says ok", damaged(interrupted, status="ok")),
            ("the message blames the script", damaged(interrupted, message="ValueError: boom at line 1")),
            ("the message does not name the kill", damaged(interrupted, message="an interpreter interrupt stopped it")),
            ("the result is emptied", damaged(interrupted, result={})),
            ("the stdout is emptied", damaged(interrupted, stdout="")),
            ("the traceback is gone", damaged(interrupted, stderr=STUCK_STDERR)),
        ):
            self.assertTrue(interrupted_problems(doctored),
                            "%s: the same judging function accepted a corrupted answer: %r" % (what, doctored))

        failed = {"status": "error", "result": {}, "stdout": "", "stderr": "Traceback ...",
                  "message": "ValueError: boom at File \"<console>\", line 1"}
        self.assertEqual(failed_by_itself_problems(failed), [])
        self.assertEqual(told_apart_problems(interrupted, failed), [])
        for what, doctored in (
            ("both messages are the same", damaged(failed, message=interrupted["message"])),
            ("the killed run names the script's exception", damaged(interrupted, message=interrupted["message"]
                                                                    + " (ValueError)")),
            ("the crash is worded as a kill", damaged(failed, message="this run was interrupted by a kill")),
        ):
            self.assertTrue(told_apart_problems(interrupted, doctored),
                            "%s: the same judging function could not tell the two apart: %r" % (what, doctored))

        dropped = {"status": "error", "result": {}, "stdout": "", "stderr": "",
                   "message": "this request was dropped from the queue by a kill before it could run; its code never "
                              "ran, so this error is not the script's own fault"}
        self.assertEqual(dropped_problems(dropped, "a waiter"), [])
        for what, doctored in (
            ("the status says ok", damaged(dropped, status="ok")),
            ("the message blames the script", damaged(dropped, message="AssertionError: this code must never run")),
            ("the message does not name the kill", damaged(dropped, message="this request was dropped from the "
                                                                           "queue before it could run")),
            ("a result cell", damaged(dropped, result={"kept": 1})),
        ):
            self.assertTrue(dropped_problems(doctored, "a waiter"),
                            "%s: the same judging function accepted a corrupted answer: %r" % (what, doctored))

        self.assertEqual(gate_problems(a_good_gate_reading(), a_good_ran_answer()), [])
        for what, readings, answer in (
            ("it answered on the first round trip",
             [{"it_had_not_answered": True, "the_host_answered": True},
              {"it_had_not_answered": False, "the_host_answered": True}], a_good_ran_answer()),
            ("the host never answered while it waited",
             [{"it_had_not_answered": True, "the_host_answered": False},
              {"it_had_not_answered": True, "the_host_answered": False}], a_good_ran_answer()),
            ("the request was already answered",
             [{"it_had_not_answered": False, "the_host_answered": True},
              {"it_had_not_answered": False, "the_host_answered": True}], a_good_ran_answer()),
            ("the run did not really run", a_good_gate_reading(), damaged(a_good_ran_answer(), result={})),
            ("the run came back as an error", a_good_gate_reading(),
             damaged(a_good_ran_answer(), status="error", message="nothing was done")),
            ("no reading at all", [], a_good_ran_answer()),
        ):
            self.assertTrue(gate_problems(readings, answer),
                            "%s: the same judging function accepted it: %r / %r" % (what, readings, answer))


class TheModalGateStillHoldsTheQueueTest(unittest.TestCase):

    MODAL_MS = 3000
    RUN = ("result['ran'] = True\n"
           "print('ran')\n")
    # 对话框在那头自己关；这一侧只等一条答案到达，等的次数有上限（不是时长）
    READINGS = 4000

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="t383-gate", env={MODAL_INJECTION: str(cls.MODAL_MS)})

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_a_run_sent_while_a_dialog_is_up_waits_in_the_queue_then_runs(self):
        answers = {}

        def ask():
            answers["ran"] = run_code(self.port.port, self.RUN)

        thread = threading.Thread(target=ask, daemon=True)
        thread.start()
        seen = []
        for _ in range(self.READINGS):
            answered_before = "ran" in answers
            answered_here = ask_the_wire(self.port.port, PROBE)
            seen.append({"it_had_not_answered": not answered_before,
                         "the_host_answered": PROBE["type"] in str(answered_here.get("message"))})
            if "ran" in answers:
                break
        if "ran" in answers:
            thread.join()
        problems = []
        if "ran" not in answers:
            problems.append("the run never answered within %d readings: with a dialog up it has to be in the queue"
                            " and it has to run once the dialog closes (the readings were %r)"
                            % (self.READINGS, seen[:4]))
        else:
            problems += gate_problems(seen, answers["ran"])
        self.assertEqual(problems, [], "\n".join(problems) + "\nthe readings were %r\nthe run answered %s"
                         % (seen[:8], json.dumps(answers.get("ran"), sort_keys=True)))


if __name__ == "__main__":
    unittest.main()
