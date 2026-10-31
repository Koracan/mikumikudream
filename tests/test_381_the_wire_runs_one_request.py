#!/usr/bin/env python3
"""The wire's new request, judged from outside: one request in, the same five cells out.

A client that knows only {"type": "run_script", "code": ...} runs Python on the session and reads
status / result / stdout / stderr / message back. A script that raises still hands back what it put
into result before it raised, its whole traceback, and one line naming the exception and where it was
raised. A request that is not that shape answers the same error channel in the same five cells, never
the old answer's face. Every expected value below is what the script itself did; the counter-proofs
corrupt one cell of an answer that really came over the wire and require the same judging function to
go red.
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from api_json_support import api_json_payload                 # noqa: E402
from control_port_support import (                             # noqa: E402
    SCRIPT_ANSWER_FIELDS,
    a_run_request,
    ask_the_wire,
    run_code,
)
from windowless_host_support import PortOnAHostWithNoWindow    # noqa: E402

KEPT = {"kept": [1, 2]}
KEPT_CODE = ("result.update({'kept': [1, 2]})\n"
             "print('one')\n"
             "import sys\n"
             "print('two', file=sys.stderr)\n")

BEFORE = {"before": "kept"}
RAISED_CODE = ("result['before'] = 'kept'\n"
               "print('printed before the raise')\n"
               "raise ValueError('boom')\n")
RAISED_STDOUT = "printed before the raise\n"
RAISE_LINE = 3
EXCEPTION_NAME = "ValueError"

NOT_JSON = b"this is not JSON at all"
UNKNOWN_TYPE = "no_such_request_type"
OVER_THE_LIMIT = 4096


def shape_problems(answer, what):
    """Five cells, and nothing but them: a client writes its parser once."""
    if not isinstance(answer, dict):
        return ["%s: the answer is not one JSON object: %r" % (what, answer)]
    problems = []
    missing = [name for name in SCRIPT_ANSWER_FIELDS if name not in answer]
    if missing:
        problems.append("%s: the five cells are not all there (missing %s): %r"
                        % (what, missing, sorted(answer)))
    extra = sorted(name for name in answer if name not in SCRIPT_ANSWER_FIELDS)
    if extra:
        problems.append("%s: it carries cells this shape does not have: %s (the old answer's face is one "
                        "of them)" % (what, extra))
    if answer.get("status") not in ("ok", "error"):
        problems.append("%s: status is neither 'ok' nor 'error': %r" % (what, answer.get("status")))
    for name in ("stdout", "stderr", "message"):
        if name in answer and not isinstance(answer[name], str):
            problems.append("%s: %s is not text: %r" % (what, name, answer[name]))
    return problems


def ran_problems(answer, want_result, want_stdout, want_stderr):
    problems = shape_problems(answer, "a run")
    if answer.get("status") != "ok":
        problems.append("a run that did not raise is not ok: status=%r message=%r"
                        % (answer.get("status"), answer.get("message")))
    if answer.get("result") != want_result:
        problems.append("result does not carry what the script put there: %r (expected %r)"
                        % (answer.get("result"), want_result))
    if answer.get("stdout") != want_stdout:
        problems.append("stdout is not what the script printed: %r (expected %r)"
                        % (answer.get("stdout"), want_stdout))
    if answer.get("stderr") != want_stderr:
        problems.append("stderr is not what the script wrote there: %r (expected %r)"
                        % (answer.get("stderr"), want_stderr))
    if answer.get("message") != "":
        problems.append("a run with nothing wrong carries a message: %r" % (answer.get("message"),))
    return problems


def raised_problems(answer, want_result, want_stdout):
    problems = shape_problems(answer, "a run that raised")
    message = answer.get("message")
    if answer.get("status") != "error":
        problems.append("a script that raised is not reported as error: status=%r"
                        % (answer.get("status"),))
    if not isinstance(message, str) or not message.strip():
        problems.append("a run that raised carries no message line: %r" % (message,))
    else:
        if "\n" in message:
            problems.append("the message of a raised run is not one line: %r" % (message,))
        if EXCEPTION_NAME not in message:
            problems.append("the message does not name the exception that was raised (no %r): %r"
                            % (EXCEPTION_NAME, message))
        if "line %d" % RAISE_LINE not in message:
            problems.append("the message does not name where it was raised (no 'line %d'): %r"
                            % (RAISE_LINE, message))
    if answer.get("result") != want_result:
        problems.append("result does not carry what was put there before the raise: %r (expected %r)"
                        % (answer.get("result"), want_result))
    if answer.get("stdout") != want_stdout:
        problems.append("stdout is not what was printed before the raise: %r (expected %r)"
                        % (answer.get("stdout"), want_stdout))
    stderr = answer.get("stderr")
    if not isinstance(stderr, str) or "Traceback (most recent call last)" not in stderr:
        problems.append("stderr does not carry the whole traceback: %r" % (stderr,))
    elif EXCEPTION_NAME not in stderr or "line %d" % RAISE_LINE not in stderr:
        problems.append("the traceback in stderr does not name the exception and its line: %r" % (stderr,))
    return problems


def refused_request_problems(answer, needle, what):
    problems = shape_problems(answer, what)
    if answer.get("status") != "error":
        problems.append("%s: a request that cannot be run is not reported as error: status=%r"
                        % (what, answer.get("status")))
    message = answer.get("message")
    if not isinstance(message, str) or not message.strip():
        problems.append("%s: no message names what was wrong: %r" % (what, message))
    else:
        if "\n" in message:
            problems.append("%s: the message is not one line: %r" % (what, message))
        if needle not in message:
            problems.append("%s: the message does not name what was wrong (no %r): %r"
                            % (what, needle, message))
    if answer.get("result") != {}:
        problems.append("%s: nothing ran, so result has to be the empty object: %r"
                        % (what, answer.get("result")))
    if answer.get("stdout") != "" or answer.get("stderr") != "":
        problems.append("%s: nothing ran, so both streams have to be empty: stdout=%r stderr=%r"
                        % (what, answer.get("stdout"), answer.get("stderr")))
    return problems


def damaged(answer, **cells):
    doctored = dict(answer)
    for name, value in cells.items():
        if value is None:
            doctored.pop(name, None)
        else:
            doctored[name] = value
    return doctored


class TheWireRunsOneRequestTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.host = PortOnAHostWithNoWindow(label="t381")
        cls.limit = int(api_json_payload()["control_port"]["limits"]["max_request_bytes"])

    @classmethod
    def tearDownClass(cls):
        cls.host.close()

    def test_this_shape_runs_python_and_answers_the_five_cells(self):
        answer = run_code(self.host.port, KEPT_CODE)
        problems = ran_problems(answer, KEPT, "one\n", "two\n")
        self.assertEqual(problems, [], "\n".join(problems) + "\nthe answer was "
                         + json.dumps(answer, sort_keys=True))

    def test_a_script_that_raises_still_hands_back_what_it_put_in_result(self):
        answer = run_code(self.host.port, RAISED_CODE)
        problems = raised_problems(answer, BEFORE, RAISED_STDOUT)
        self.assertEqual(problems, [], "\n".join(problems) + "\nthe answer was "
                         + json.dumps(answer, sort_keys=True))

    def test_a_request_that_is_not_this_shape_answers_the_same_error_channel(self):
        over_the_limit = a_run_request("x" * (self.limit + OVER_THE_LIMIT))
        cases = (
            ("a request that is not JSON", NOT_JSON, "JSON"),
            ("a type this port does not serve", {"type": UNKNOWN_TYPE}, UNKNOWN_TYPE),
            ("a code that is not a string", a_run_request(17), "code"),
            ("a request over the limit", over_the_limit, "max_request_bytes"),
        )
        problems = []
        for what, request, needle in cases:
            problems += refused_request_problems(ask_the_wire(self.host.port, request), needle, what)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_criterion_goes_red_when_an_answer_is_corrupted_from_outside(self):
        ran = run_code(self.host.port, KEPT_CODE)
        self.assertEqual(ran_problems(ran, KEPT, "one\n", "two\n"), [])
        for what, doctored in (
            ("the result cell replaced", damaged(ran, result={"kept": [3]})),
            ("the stdout cell replaced", damaged(ran, stdout="one")),
            ("the stderr cell replaced", damaged(ran, stderr="")),
            ("the status cell flipped", damaged(ran, status="error")),
            ("the message cell filled", damaged(ran, message="boom")),
            ("a cell taken away", damaged(ran, message=None)),
            ("the old answer's face", damaged(ran, protocol="mmdm.control/7")),
        ):
            self.assertTrue(ran_problems(doctored, KEPT, "one\n", "two\n"),
                            "%s: the same judging function accepted a corrupted answer: %r"
                            % (what, doctored))

        raised = run_code(self.host.port, RAISED_CODE)
        self.assertEqual(raised_problems(raised, BEFORE, RAISED_STDOUT), [])
        message = str(raised.get("message") or "")
        for what, doctored in (
            ("the message drops the exception", damaged(raised, message="it failed at line %d" % RAISE_LINE)),
            ("the message drops the position", damaged(raised, message=message.split(" at ")[0])),
            ("the message is not one line", damaged(raised, message=message + "\n" + message)),
            ("the traceback is gone", damaged(raised, stderr=(EXCEPTION_NAME + ": boom\n"))),
            ("the result is gone", damaged(raised, result={})),
            ("the status says ok", damaged(raised, status="ok")),
        ):
            self.assertTrue(raised_problems(doctored, BEFORE, RAISED_STDOUT),
                            "%s: the same judging function accepted a corrupted answer: %r"
                            % (what, doctored))

        unknown = ask_the_wire(self.host.port, {"type": UNKNOWN_TYPE})
        self.assertEqual(refused_request_problems(unknown, UNKNOWN_TYPE, "an unknown type"), [])
        for what, doctored in (
            ("the status says ok", damaged(unknown, status="ok")),
            ("the message is empty", damaged(unknown, message="")),
            ("the message names nothing", damaged(unknown, message="it did not work")),
            ("the old answer's face", damaged(unknown, protocol="mmdm.control/7")),
        ):
            self.assertTrue(refused_request_problems(doctored, UNKNOWN_TYPE, "an unknown type"),
                            "%s: the same judging function accepted a corrupted answer: %r"
                            % (what, doctored))


if __name__ == "__main__":
    unittest.main()
