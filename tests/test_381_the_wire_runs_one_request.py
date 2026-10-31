#!/usr/bin/env python3
"""The wire's shape, judged from outside: two requests in, the same five cells out.

A client that knows only {"type": "run_script", "code": ...} runs Python on the session and reads
status / result / stdout / stderr / message back. A script that raises still hands back what it put
into result before it raised, its whole traceback, and one line naming the exception and where it was
raised. A request that is not that shape answers the same error channel in the same five cells, never
the old answer's face. The same two requests are served by both hosts, and the export declares the very
cells a real answer carries: one declaration, not one per host. The three limits are read off the same
answer's own line and file, and the protocol number is one number in the three places that report it.
Every expected value below is what the product itself declared or did; the counter-proofs corrupt one
cell of an answer that really came over the wire and require the same judging function to go red.
"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。

import json
import os
import socket
import sys
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from api_json_support import api_json_payload                 # noqa: E402
from control_port_support import (                             # noqa: E402
    DELIVERY_NEEDLES,
    LIMIT_FIELDS,
    PROTOCOL,
    PUBLISHED_FILE,
    SCRIPT_ANSWER_FIELDS,
    Port,
    a_run_request,
    ask_the_wire,
    fold,
    kill_the_wire,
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

OLD_REQUESTS = ({"op": "status"},
                {"op": "run_operator", "operator": "version"},
                {"op": "run_script", "script": "result['old'] = True\n"})

CONCURRENCY_LEVELS = (64, 100, 200, 400)
CAP_NEEDLES = ("connections are already open",)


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


def error_answer_problems(answer, what):
    problems = shape_problems(answer, what)
    if answer.get("status") != "error":
        problems.append("%s: a request that cannot be run is not reported as error: status=%r"
                        % (what, answer.get("status")))
    message = answer.get("message")
    if not isinstance(message, str) or not message.strip():
        problems.append("%s: no message names what was wrong: %r" % (what, message))
    elif "\n" in message:
        problems.append("%s: the message is not one line: %r" % (what, message))
    if answer.get("result") != {}:
        problems.append("%s: nothing ran, so result has to be the empty object: %r"
                        % (what, answer.get("result")))
    if answer.get("stdout") != "" or answer.get("stderr") != "":
        problems.append("%s: nothing ran, so both streams have to be empty: stdout=%r stderr=%r"
                        % (what, answer.get("stdout"), answer.get("stderr")))
    return problems


def refused_request_problems(answer, needle, what):
    problems = error_answer_problems(answer, what)
    if needle not in str(answer.get("message")):
        problems.append("%s: the message does not name what was wrong (no %r): %r"
                        % (what, needle, answer.get("message")))
    return problems


def nothing_to_kill_problems(answer):
    problems = shape_problems(answer, "a kill with nothing running")
    if answer.get("status") != "error":
        problems.append("a kill with nothing to stop is not reported as error: status=%r message=%r"
                        % (answer.get("status"), answer.get("message")))
    message = str(answer.get("message") or "").lower()
    if "nothing" not in message:
        problems.append("the message does not say there was nothing to kill: %r" % (answer.get("message"),))
    return problems


def declared_request_types(payload):
    block = (payload or {}).get("control_port") or {}
    rows = block.get("requests") if isinstance(block, dict) else None
    return [str(row.get("type") or "") for row in rows if isinstance(row, dict)]


def declared_response_fields(payload):
    block = (payload or {}).get("control_port") or {}
    rows = block.get("response_fields") if isinstance(block, dict) else None
    return [str(row.get("name") or "") for row in rows if isinstance(row, dict)]


def declaration_problems(payload):
    """The export declares the two requests and the five cells, and nothing of the old face."""
    problems = []
    block = (payload or {}).get("control_port")
    if not isinstance(block, dict):
        return ["the export reports no control_port block at all: %r" % (block,)]
    for gone in ("ops", "blocks", "request_fields", "widget_fields", "phase_fields", "status_fields",
                 "control_absent_fields", "control_block_fields"):
        if gone in block:
            problems.append("the export still declares %r: that table named a request or a reading this "
                            "port no longer serves" % (gone,))
    if "control_port_interface" in (payload or {}):
        problems.append("the export still reports a second half for hosts with an interface layer: both "
                        "hosts serve the same two requests, so there is one declaration")
    types = declared_request_types(payload)
    if sorted(types) != sorted(["run_script", "kill"]):
        problems.append("the export declares the requests %r, and this port serves run_script and kill"
                        % (types,))
    cells = declared_response_fields(payload)
    if sorted(cells) != sorted(SCRIPT_ANSWER_FIELDS):
        problems.append("the export declares the answer cells %r, and a real answer carries %r"
                        % (cells, list(SCRIPT_ANSWER_FIELDS)))
    return problems


def place_problems(port, payload):
    """The protocol number and the limits: the startup line, the port file and the export say one thing."""
    problems = []
    line = port.stdout_line or {}
    published = port.port_file
    if published is None:
        return ["there is no %s in the data directory: the port reported itself in one place only"
                % PUBLISHED_FILE]
    wanted_protocol = str(((payload or {}).get("control_port") or {}).get("protocol") or "")
    if not wanted_protocol:
        problems.append("the export reports no protocol number at all")
    for where, value in (("the startup line", line.get("protocol")),
                         ("the port file", published.get("protocol")),
                         ("the test side's reader", PROTOCOL)):
        if str(value) != wanted_protocol:
            problems.append("%s carries the protocol %r and the export declares %r: that number says which "
                            "version of this wire the reader is talking to" % (where, value, wanted_protocol))
    limits = ((payload or {}).get("control_port") or {}).get("limits") or {}
    line_limits = {}
    for piece in str(line.get("limits") or "").split(" "):
        key, separator, value = piece.partition("=")
        if separator:
            line_limits[key] = value
    for field in LIMIT_FIELDS:
        if field not in limits:
            problems.append("the export declares no %s" % field)
            continue
        # 窗口那一台宿主的启动行带 limits=，无窗口那一台的启动行不带：带了就必须同一个数。
        if field in line_limits and str(line_limits.get(field)) != str(limits[field]):
            problems.append("%s on the startup line is %r and %r in the export"
                            % (field, line_limits.get(field), limits[field]))
        if str((published.get("limits") or {}).get(field)) != str(limits[field]):
            problems.append("%s in the port file is %r and %r in the export"
                            % (field, (published.get("limits") or {}).get(field), limits[field]))
        if isinstance(limits[field], bool) or not isinstance(limits[field], int) or limits[field] <= 0:
            problems.append("%s is not a limit greater than zero: %r" % (field, limits[field]))
    return problems


def burst_once(port, count):
    gate = threading.Barrier(count + 1)
    results = []
    lock = threading.Lock()

    def one():
        entry = {"kind": "connect-failed", "failure": ""}
        sock = None
        gate.wait()
        try:
            sock = socket.create_connection(("127.0.0.1", port))
        except OSError as exc:
            entry["failure"] = "%s: %s" % (type(exc).__name__, exc)
            with lock:
                results.append(entry)
            return
        try:
            sock.sendall(json.dumps({"type": UNKNOWN_TYPE}).encode("utf-8") + b"\x00")
            chunks = []
            while True:
                chunk = sock.recv(65536)
                if not chunk:
                    break
                chunks.append(chunk)
                if chunk.endswith(b"\x00"):
                    break
            body = b"".join(chunks)
            if not body.endswith(b"\x00"):
                entry["kind"] = "unreadable"
                entry["failure"] = "%d bytes came back, no whole answer" % len(body)
            else:
                answer = json.loads(body.rstrip(b"\x00").decode("utf-8"))
                message = str(answer.get("message") or "")
                if answer.get("status") != "error":
                    entry["kind"] = "bad-answer"
                    entry["failure"] = "status=%r for a request nothing serves" % (answer.get("status"),)
                elif any(needle in message for needle in CAP_NEEDLES):
                    entry["kind"] = "refusal"
                elif UNKNOWN_TYPE in message:
                    entry["kind"] = "answer"
                else:
                    entry["kind"] = "bad-refusal"
                    entry["failure"] = "an error that names neither the cap nor the type: %r" % (message,)
        except (OSError, ValueError) as exc:
            entry["kind"] = "unreadable"
            entry["failure"] = "%s: %s" % (type(exc).__name__, exc)
        finally:
            try:
                sock.close()
            except OSError:
                pass
            with lock:
                results.append(entry)

    threads = [threading.Thread(target=one, daemon=True) for _ in range(count)]
    for thread in threads:
        thread.start()
    gate.wait()
    for thread in threads:
        thread.join()
    return {"attempted": count,
            "connected": sum(1 for entry in results if entry["kind"] != "connect-failed"),
            "connect_failures": [entry for entry in results if entry["kind"] == "connect-failed"],
            "answers": sum(1 for entry in results if entry["kind"] == "answer"),
            "refusals": sum(1 for entry in results if entry["kind"] == "refusal"),
            "bad": [entry for entry in results if entry["kind"] in ("bad-refusal", "bad-answer")],
            "unreadable": [entry for entry in results if entry["kind"] == "unreadable"]}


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
        cls.payload = api_json_payload()
        cls.limit = int(cls.payload["control_port"]["limits"]["max_request_bytes"])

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

    def test_an_old_shape_request_is_not_served_and_says_which_requests_are(self):
        problems = []
        for request in OLD_REQUESTS:
            what = "the old request %r" % (request,)
            answer = ask_the_wire(self.host.port, request)
            problems += error_answer_problems(answer, what)
            message = str(answer.get("message") or "")
            if "run_script / kill" not in message:
                problems.append("%s: the message does not say which requests this port does serve: %r"
                                % (what, message))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_three_limits_are_read_where_a_client_can_find_them(self):
        problems = place_problems(self.host, self.payload)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_an_over_limit_request_is_refused_by_name(self):
        payload = json.dumps(a_run_request("x" * (self.limit + OVER_THE_LIMIT))).encode("utf-8")
        self.assertGreater(len(payload), self.limit,
                           "the sample itself does not exceed the limit (the counter-evidence spins on nothing)")
        response = json.loads(self.host.ask_raw(payload).rstrip(b"\x00").decode("utf-8"))
        self.assertEqual(response.get("status"), "error",
                         "the over-limit request was not refused: %s" % fold(response.get("message")))
        self.assertIn("max_request_bytes", str(response.get("message")),
                      "the over-limit refusal does not name that limit: %s" % response.get("message"))

    def test_a_client_that_never_sends_is_refused_by_name(self):
        # 上一臂可能刚把并发上限占满：那一条拒绝说的是另一件事，等槽位真的空出来再问这一条。
        body = b""
        for _ in range(200):
            body = self.host.silent_client()
            if "connections are already open" not in body.decode("utf-8", "replace"):
                break
        self.assertTrue(body, "a client that connects and sends nothing is neither answered nor disconnected "
                              "(is it hanging there silently?)")
        self.assertNotIn("connections are already open", body.decode("utf-8", "replace"),
                         "this arm could not get a free slot on the port, so it judged the wrong refusal: %r"
                         % body[-200:])
        response = json.loads(body.rstrip(b"\x00").decode("utf-8"))
        self.assertEqual(response.get("status"), "error",
                         "the timeout case is not an error answer: %s" % response.get("message"))
        message = str(response.get("message") or "")
        self.assertIn("client_timeout_ms", message,
                      "the timeout refusal does not name that limit: %s" % message)
        for needle in DELIVERY_NEEDLES:
            self.assertIn(needle, message,
                          "the refusal does not say what that limit is about (%r is missing): it has to say "
                          "the limit is about the request being delivered, not about how long the answer may "
                          "run: %s" % (needle, message))

    def test_a_burst_of_concurrent_connections_is_not_dropped_silently(self):
        readings = {}
        problems = []
        for level in CONCURRENCY_LEVELS:
            got = burst_once(self.host.port, level)
            readings[level] = got
            if got["connect_failures"]:
                problems.append(
                    "%d concurrent connections: %d of them could not even connect (%s) - the kernel's "
                    "accept queue overflowed, and such a caller cannot tell that apart from 'no host is "
                    "listening'" % (level, len(got["connect_failures"]),
                                    got["connect_failures"][0]["failure"][:120]))
            if got["unreadable"]:
                problems.append(
                    "%d concurrent connections: %d of them connected and then got no whole answer at all "
                    "(%s) - the refusal written for them was replaced by a reset, so the caller sees a "
                    "bare socket error instead of the named refusal"
                    % (level, len(got["unreadable"]), got["unreadable"][0]["failure"][:120]))
            if got["bad"]:
                problems.append(
                    "%d concurrent connections: %d of them got an error that names neither the cap nor the "
                    "request (%s)" % (level, len(got["bad"]), got["bad"][0]["failure"][:120]))
            if got["answers"] + got["refusals"] != got["attempted"]:
                problems.append(
                    "%d concurrent connections: %d of them were answered and %d were refused by name, "
                    "which is not all %d of them - every one of them has to end up either answered whole "
                    "or refused by name (this criterion counts connections, it does not stopwatch them)"
                    % (level, got["answers"], got["refusals"], got["attempted"]))
        summary = dict(("%d" % level, {"attempted": got["attempted"], "connected": got["connected"],
                                       "connect_failures": len(got["connect_failures"]),
                                       "refusals": got["refusals"], "answers": got["answers"],
                                       "bad": len(got["bad"]), "unreadable": len(got["unreadable"])})
                       for level, got in readings.items())
        self.assertEqual(problems, [],
                         "the four levels: " + json.dumps(summary) + "\n" + "\n".join(problems))
        top = readings[CONCURRENCY_LEVELS[-1]]
        self.assertGreater(top["refusals"], 0,
                           "not one of %d concurrent connections was refused by name: the cap this port "
                           "declares has to keep biting, and a refusal is not a silent drop: %s"
                           % (CONCURRENCY_LEVELS[-1], json.dumps(summary)))

    def test_the_export_declares_the_shape_this_wire_really_answers(self):
        problems = declaration_problems(self.payload)
        answer = run_code(self.host.port, KEPT_CODE)
        problems += ["the export declares the cell %r and a real answer does not carry it"
                     % name for name in declared_response_fields(self.payload) if name not in answer]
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
            ("the old answer's face", damaged(ran, protocol=PROTOCOL)),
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
            ("the old answer's face", damaged(unknown, protocol=PROTOCOL)),
        ):
            self.assertTrue(refused_request_problems(doctored, UNKNOWN_TYPE, "an unknown type"),
                            "%s: the same judging function accepted a corrupted answer: %r"
                            % (what, doctored))


class TheSameTwoRequestsOnBothHostsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.windowless = PortOnAHostWithNoWindow(label="t381-both")
        cls.window = Port(label="t381-both")

    @classmethod
    def tearDownClass(cls):
        cls.windowless.close()
        cls.window.close()

    def hosts(self):
        return (("the host with no window", self.windowless), ("the host with a window", self.window))

    def test_both_hosts_run_python_and_answer_the_five_cells(self):
        problems = []
        for label, host in self.hosts():
            answer = run_code(host.port, KEPT_CODE)
            problems += ["%s: %s" % (label, problem)
                         for problem in ran_problems(answer, KEPT, "one\n", "two\n")]
        self.assertEqual(problems, [], "\n".join(problems))

    def test_both_hosts_answer_kill_with_nothing_running(self):
        problems = []
        for label, host in self.hosts():
            answer = kill_the_wire(host.port)
            problems += ["%s: %s" % (label, problem) for problem in nothing_to_kill_problems(answer)]
        self.assertEqual(problems, [], "\n".join(problems))

    def test_both_hosts_answer_an_old_shape_request_the_same_way(self):
        problems = []
        for label, host in self.hosts():
            answer = ask_the_wire(host.port, {"op": "status"})
            problems += ["%s: %s" % (label, problem)
                         for problem in refused_request_problems(answer, "type", "an old request")]
        self.assertEqual(problems, [], "\n".join(problems))

    def test_both_hosts_declare_one_and_the_same_shape(self):
        payload = api_json_payload()
        problems = declaration_problems(payload)
        self.assertEqual(problems, [], "\n".join(problems))
        for label, _host in self.hosts():
            with self.subTest(host=label):
                self.assertEqual(declared_response_fields(payload), list(SCRIPT_ANSWER_FIELDS),
                                 "%s: the one declaration is not the five cells a real answer carries"
                                 % label)

    def test_the_reported_address_is_loopback_only(self):
        lan_addresses = set()
        try:
            for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
                address = info[4][0]
                if not address.startswith("127."):
                    lan_addresses.add(address)
        except socket.gaierror:
            pass
        problems = []
        for label, host in self.hosts():
            line = host.stdout_line or {}
            published = host.port_file or {}
            for where, value in (("the startup line", line.get("address")),
                                 ("the port file", published.get("address"))):
                if value != "127.0.0.1":
                    problems.append("%s: the address on %s is not loopback: %r" % (label, where, value))
            for address in sorted(lan_addresses):
                with socket.socket() as probe:
                    try:
                        probe.connect((address, host.port))
                    except OSError:
                        continue
                    problems.append("%s: it is reachable on %s, which is the behaviour of binding to every "
                                    "address" % (label, address))
        self.assertEqual(problems, [], "\n".join(problems))
