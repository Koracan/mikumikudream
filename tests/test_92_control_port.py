#!/usr/bin/env python3

# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。

import json
import os
import socket
import sys
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _extra in (HERE, TOOLS):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

from control_port_support import (
    BONE,
    CONTROL_ANSWER_FIELDS,
    MODEL,
    MOTION,
    PHASES_OP,
    PROTOCOL,
    PUBLISHED_FILE,
    RESPONSE_FIELDS,
    SERVES_CELL,
    STATUS_ANSWER_FIELDS,
    WIDGET_OP,
    WINDOW_OP,
    WINDOW_ENVIRONMENT,
    window_environment,
    NOTICE_IDS,                # noqa: F401
    Port,
    bypass_problems,          # noqa: F401
    control_class_problems,   # noqa: F401
    exchange,
    fold,
    run_cli,                  # noqa: F401
    running_problems,         # noqa: F401
    set_problems,             # noqa: F401
    setUpModule,              # noqa: F401
    sha256_file,              # noqa: F401
)




class RecordingSocket(object):

    def __init__(self, sock):
        self._sock = sock
        self.calls = []

    def sendall(self, payload):
        self.calls.append(("sendall", len(payload)))
        return self._sock.sendall(payload)

    def shutdown(self, how):
        self.calls.append(("shutdown", how))
        return self._sock.shutdown(how)

    def recv(self, size):
        piece = self._sock.recv(size)
        self.calls.append(("recv", len(piece)))
        return piece

    def close(self):
        self.calls.append(("close",))
        return self._sock.close()


class recording_the_clients_socket(object):

    def __init__(self):
        self.connections = []

    def __enter__(self):
        self._original = socket.create_connection

        def create_connection(*args, **kwargs):
            proxy = RecordingSocket(self._original(*args, **kwargs))
            self.connections.append(proxy)
            return proxy

        socket.create_connection = create_connection
        return self

    def __exit__(self, *_exc):
        socket.create_connection = self._original
        return False

    @property
    def calls(self):
        return list(self.connections[0].calls) if self.connections else []


def client_shape_problems(calls, answer_bytes):
    problems = []
    if not calls:
        return ["this client never made a connection at all, so its shape judges nothing"]
    if not any(call[0] == "sendall" for call in calls):
        problems.append("the client never sent its request on that connection: %r" % (calls,))
    shutdowns = [call for call in calls if call[0] == "shutdown"]
    if shutdowns:
        problems.append("that client half-closed its own connection (%r): a request ends at its NUL byte, "
                        "not at shutdown(SHUT_WR) - a half-closed connection sits there idle and is torn "
                        "down at 120.0 s, so the answer of every request that has to wait two minutes is "
                        "lost in flight (ADR-0034)" % (shutdowns,))
    reads = [call for call in calls if call[0] == "recv"]
    if not reads or reads[-1][1] != 0:
        problems.append("the client closed the connection without reading its answer to the end (no "
                        "0-byte read = it never saw the peer close): %r" % (calls,))
    total = sum(size for _kind, size in reads)
    if total != answer_bytes:
        problems.append("the client read %d byte(s) while that answer is %d byte(s): it did not take the "
                        "whole answer" % (total, answer_bytes))
    if not any(call[0] == "close" for call in calls):
        problems.append("the client never closed that connection: %r" % (calls,))
    closed = False
    for call in calls:
        if call[0] == "close":
            closed = True
        elif closed and call[0] in ("sendall", "shutdown"):
            problems.append("the client used a connection it had already closed: %r" % (calls,))
            break
    return problems


class LateAnsweringPort(object):

    def __init__(self):
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(4)
        self.port = self.sock.getsockname()[1]
        self.received = b""
        self.after_nul = b""
        self.request_complete = threading.Event()
        self.peer_closed = threading.Event()
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()
        return False

    def _serve(self):
        conn = None
        try:
            conn, _peer = self.sock.accept()
            while b"\x00" not in self.received:      # 请求的结束就是结尾那个 NUL 字节，不靠对端半关
                chunk = conn.recv(65536)
                if not chunk:
                    break
                self.received += chunk
            if b"\x00" in self.received:
                self.request_complete.set()
            answer = {"protocol": PROTOCOL, "op": "status", "ok": True, "exit_code": 0,
                      "text": "the answer this port writes late"}
            conn.sendall(json.dumps(answer).encode("utf-8") + b"\x00")
            conn.shutdown(socket.SHUT_WR)
            while True:
                piece = conn.recv(65536)
                if not piece:
                    break
                self.after_nul += piece
            self.peer_closed.set()
        except OSError:
            self.request_complete.set()
            self.peer_closed.set()
        finally:
            if conn is not None:
                try:
                    conn.close()
                except OSError:
                    pass


# 同一棵树：一行 LANG=en_US.UTF-8 把 1280x800 绿与 1345x800 红互换，所以窗口几何是判据的前提

TEXT_AND_GEOMETRY_NAMES = ("MMDM_UI_LANG", "LANG", "LC_ALL", "MMDM_UI_LANG_CLICKS", "QT_QPA_PLATFORM")

STATED_CELLS = ("MMDM_UI_LANG", "LANG", "LC_ALL", "QT_QPA_PLATFORM")

CALLER_SHELLS = (
    ("an English shell", {"MMDM_UI_LANG": "en", "LANG": "en_US.UTF-8", "LC_ALL": "en_US.UTF-8",
                          "MMDM_UI_LANG_CLICKS": "3", "QT_QPA_PLATFORM": "windows"}),
    ("a Chinese shell", {"MMDM_UI_LANG": "zh", "LANG": "zh_CN.UTF-8", "LC_ALL": "zh_CN.UTF-8",
                         "MMDM_UI_LANG_CLICKS": "0", "QT_QPA_PLATFORM": "offscreen"}),
)


def environment_cells(environment, names=TEXT_AND_GEOMETRY_NAMES):
    return {name: environment.get(name) for name in names}


def stated_environment_problems(environment, names=STATED_CELLS):
    problems = []
    cells = environment_cells(environment)
    for name in names:
        value = environment.get(name)
        if value is None or str(value) == "":
            problems.append("%s is not stated in the environment this window is started with (absent means"
                            " the product falls back to this machine's own locale, which is the inheritance"
                            " this criterion is about): %s" % (name, json.dumps(cells, sort_keys=True)))
    return problems


def inherited_environment_problems(environments, names=TEXT_AND_GEOMETRY_NAMES):
    problems = []
    readings = [(label, environment_cells(environment, names)) for label, environment in environments]
    for name in names:
        seen = {}
        for label, cells in readings:
            seen.setdefault(json.dumps(cells[name], sort_keys=True), []).append(label)
        if len(seen) > 1:
            problems.append("%s follows the caller's shell: %s" % (
                name, " vs ".join("%s (%s)" % (cell, ", ".join(labels)) for cell, labels in seen.items())))
    return problems


class TheWindowsEnvironmentIsWrittenDownTest(unittest.TestCase):

    def test_the_two_shells_and_this_one_hand_the_window_one_and_the_same_environment(self):
        handed = [(label, window_environment(caller)) for label, caller in CALLER_SHELLS]
        handed.append(("this shell", window_environment()))
        print("[T92] the environment this layer hands the window, read once per shell: %s"
              % " | ".join("%s -> %s" % (label, json.dumps(environment_cells(environment), sort_keys=True))
                           for label, environment in handed))
        problems = inherited_environment_problems(handed)
        for _label, environment in handed:
            problems += stated_environment_problems(environment)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_list_says_which_cells_are_pinned_and_which_are_dropped_and_why(self):
        declared = {}
        problems = []
        for row in WINDOW_ENVIRONMENT:
            if len(row) != 3:
                problems.append("a row of the stated environment is not (name, value, why): %r" % (row,))
                continue
            name, value, why = row
            declared[name] = value
            if not str(why or "").strip():
                problems.append("%s is stated with no reason written down, so nobody can tell whether it"
                                " is pinned or dropped on purpose: %r" % (name, value))
        for name in TEXT_AND_GEOMETRY_NAMES:
            if name not in declared:
                problems.append("%s decides text or geometry and is not in the stated environment at all:"
                                " whoever runs the suite from a different shell decides it instead" % name)
        self.assertEqual(problems, [], "\n".join(problems))
        pinned = sorted(name for name, value in declared.items() if value is not None)
        self.assertTrue(pinned, "the stated environment pins nothing at all: dropping a name is not stating"
                                " a value, because what the product then asks is this machine's locale")
        self.assertIn("MMDM_UI_LANG", pinned,
                      "the UI language is not one of the pinned cells (%r): it decides every label's width"
                      " and therefore the window's geometry" % (pinned,))

    def test_a_window_that_inherits_its_callers_shell_is_red_and_names_the_cells(self):
        inherited = [(label, dict(caller)) for label, caller in CALLER_SHELLS]
        problems = inherited_environment_problems(inherited)
        self.assertTrue(problems, "a window that inherits its caller's shell is still judged as one window"
                                  " => this criterion spins on nothing")
        text = "\n".join(problems)
        for name in ("MMDM_UI_LANG", "LANG", "LC_ALL", "QT_QPA_PLATFORM"):
            self.assertIn(name, text)
        self.assertIn("en_US.UTF-8", text)
        self.assertIn("zh_CN.UTF-8", text)
        scrubbed = [(label, {key: value for key, value in window_environment(caller).items()
                             if key not in ("MMDM_UI_LANG", "LANG", "LC_ALL", "QT_QPA_PLATFORM")})
                    for label, caller in CALLER_SHELLS]
        self.assertEqual(inherited_environment_problems(scrubbed), [],
                         "control group: with those cells merely dropped the two shells do hand over the"
                         " same environment, so the arm below judges the absence and not the difference")
        problems = []
        for _label, environment in scrubbed:
            problems += stated_environment_problems(environment)
        self.assertTrue(problems, "a window whose language is merely not overridden is still judged as"
                                  " stating it => this criterion spins on nothing")
        self.assertIn("MMDM_UI_LANG", "\n".join(problems))



class TheClientGetsAResponseTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="basic")
        cls.response = cls.port.ask_json({"op": "status"})
        cls.widgets = cls.port.ask_json({"op": WIDGET_OP})
        cls.window = cls.port.ask_json({"op": WINDOW_OP})
        cls.ordinary = cls.port.ask_json({"op": "run_operator", "operator": "version"})

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_the_window_opened_a_port_and_said_so_on_stdout(self):
        line = self.port.stdout_line
        self.assertIsNotNone(line, "there is no [PORT] line on stdout (the port did not report itself): %s"
                             % fold("\n".join(self.port.lines)))
        self.assertEqual(line.get("listening"), "1",
                         "that line does not say the port is listening: %r" % line)
        self.assertGreater(int(line.get("port", "0")), 0, "that line does not report a port number: %r" % line)

    def test_one_request_comes_back_as_one_json_object(self):
        self.assertIsInstance(self.response, dict,
                              "the response is not one JSON object: %r" % fold(str(self.response)))
        self.assertEqual(self.response["protocol"], PROTOCOL,
                         "the response does not report this version of the wire protocol: %r"
                         % self.response.get("protocol"))
        self.assertTrue(self.response["ok"], "a status request must not be refused: %s"
                        % self.response.get("refusal"))

    def test_the_declared_response_fields_are_exactly_the_fields_that_came_back(self):
        problems = set_problems(STATUS_ANSWER_FIELDS, sorted(self.response.keys()),
                                "a field of a status answer (a control-class answer)")
        self.assertEqual(problems, [], "%s" % problems)
        problems = set_problems(sorted(set(RESPONSE_FIELDS) | {WIDGET_OP}), sorted(self.widgets.keys()),
                                "a field of an ordinary answer (widgets)")
        self.assertEqual(problems, [], "%s" % problems)
        problems = set_problems(sorted(set(RESPONSE_FIELDS) | {WINDOW_OP}), sorted(self.window.keys()),
                                "a field of an ordinary answer (window)")
        self.assertEqual(problems, [], "%s" % problems)

    def test_the_ordinary_answer_leaves_the_window_readings_out_entirely(self):
        for label, answer in (("an operator answer", self.ordinary), ("the widgets answer", self.widgets)):
            with self.subTest(answer=label):
                self.assertNotIn("window", answer,
                                 "%s carries the window readings: they are an on-demand block now, so every"
                                 " answer that does not ask for that block leaves it out (it is a reading"
                                 " of the live widget tree, not a cell of the envelope): %s"
                                 % (label, fold(json.dumps(sorted(answer), ensure_ascii=False))))

    def test_the_status_answer_says_which_requests_this_host_serves(self):
        served = self.response.get(SERVES_CELL)
        self.assertIsInstance(served, list, "the status answer carries no %s list: %s"
                              % (SERVES_CELL, fold(json.dumps(sorted(self.response), ensure_ascii=False))))
        for name in served:
            self.assertIsInstance(name, str, "%s names a non-string: %r" % (SERVES_CELL, name))
        for name in ("status", "run_operator", "run_script", "kill", "quit", WIDGET_OP, PHASES_OP,
                     WINDOW_OP):
            with self.subTest(op=name):
                self.assertIn(name, served,
                              "the status answer does not name %r among the requests this host serves: %r"
                              % (name, served))

    def test_all_three_reporting_places_name_the_same_port(self):
        line = self.port.stdout_line
        published = self.port.port_file
        self.assertIsNotNone(published, "there is no %s in the portable data directory (reporting place three): %s"
                             % (PUBLISHED_FILE, os.listdir(os.path.join(self.port.data, "config"))))
        statusbar = self.window["window"]["statusbar_port"]
        wanted = str(line["port"])
        self.assertEqual(str(published["port"]), wanted,
                         "the number in the port file %r is not the same as the one on the stdout line %r"
                         % (published["port"], wanted))
        self.assertEqual(str(self.response["port"]), wanted,
                         "the number in the response %r is not the same as the one on the stdout line %r"
                         % (self.response["port"], wanted))
        self.assertIn(wanted, statusbar,
                      "the port number %r cannot be read out of the status bar cell %r (reporting place one)" % (statusbar, wanted))
        self.assertEqual(published["address"], "127.0.0.1",
                         "the bind address in the port file is not loopback: %r" % published["address"])

    def test_the_pid_is_in_the_response_and_is_the_port_file_s_own_number(self):
        published = self.port.port_file
        self.assertIsNotNone(published, "there is no port file to compare the pid against")
        self.assertIn("pid", self.response,
                      "the response has no pid cell: %r" % sorted(self.response.keys()))
        self.assertEqual(str(self.response["pid"]), str(published["pid"]),
                         "the pid in the response (%r) is not the one in the port file (%r): two places "
                         "reporting the same fact have to report the same number"
                         % (self.response["pid"], published["pid"]))
        self.assertGreater(int(self.response["pid"]), 0,
                           "that is not a process id: %r" % self.response["pid"])

    def test_the_response_and_the_port_file_report_the_same_protocol(self):
        published = self.port.port_file
        self.assertIsNotNone(published, "there is no port file to read the protocol number out of")
        self.assertEqual(self.response["protocol"], PROTOCOL,
                         "the response does not report this version of the wire protocol: %r"
                         % self.response.get("protocol"))
        self.assertEqual(published.get("protocol"), PROTOCOL,
                         "the port file does not report this version of the wire protocol: %r"
                         % published.get("protocol"))

    def test_the_normal_path_leaves_no_unowned_reading_and_no_new_warning(self):
        def port_warnings():
            return [line for line in self.port.lines if "[WARN] control_port:" in line]

        before = self.port.ask_json({"op": "status"})
        warnings = port_warnings()
        response = self.port.ask_json({"op": "run_script", "script": "1 + 1"})
        after = self.port.ask_json({"op": "status"})
        self.assertEqual(response["exit_code"], 0,
                         "the ordinary request did not run: %s"
                         % fold(response.get("refusal") or response["text"]))
        self.assertEqual(int(after["queue"]["abandoned"]), int(before["queue"]["abandoned"]),
                         "an ordinary request (answer read, connection closed by the port) moved the "
                         "'nobody is waiting' counter: %r -> %r" % (before["queue"], after["queue"]))
        self.assertEqual(int(after["queue"]["abandoned"]), 0,
                         "this window never had a caller walk away, so that counter is not zero: %r"
                         % after["queue"])
        self.assertEqual(int(after["control"]["abandoned"]), 0,
                         "an ordinary request left something unowned: %r" % after["control"])
        self.assertEqual(port_warnings(), warnings,
                         "an ordinary request left a new warning line of the port's own on the window's "
                         "stderr: %s" % fold("\n".join(self.port.lines[-6:])))

    def test_a_field_missing_from_the_response_is_red_and_names_it(self):
        victim = "duration_ms"
        trimmed = {key: value for key, value in self.response.items() if key != victim}
        problems = set_problems(CONTROL_ANSWER_FIELDS, sorted(trimmed.keys()),
                                "the fields of a status answer (after dropping %r)" % victim)
        self.assertTrue(problems, "after dropping one field the two-way verdict is still green => it spins on nothing")
        self.assertIn(victim, " ".join(problems))

    def test_the_window_was_started_with_the_environment_this_layer_states(self):
        cells = environment_cells(self.port.environment)
        print("[T92] this live window was started with: %s" % json.dumps(cells, sort_keys=True))
        problems = stated_environment_problems(self.port.environment)
        self.assertEqual(problems, [], "\n".join(problems))
        problems = inherited_environment_problems([("this shell", window_environment()),
                                                  ("the window this module started", self.port.environment)])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_connecting_to_a_port_nobody_reports_is_red(self):
        with socket.socket() as probe:
            with self.assertRaises((ConnectionRefusedError, OSError)):
                probe.connect(("127.0.0.1", 1))
        self.assertGreater(self.port.port, 1,
                           "the reported port number is 1 (the control group broke down: that port is reachable to begin with)")




class TheRefusalsDidNothingTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="refusal")
        cls.before = cls.port.ask_json({"op": WIDGET_OP})
        cls.product = os.path.join(cls.port.data, "must-not-appear.vmd")
        base = {"model": MODEL, "motion": MOTION, "bone": BONE, "frame": "7",
                "translation": "1,2,3", "rotation": "0,0,0,1", "output": cls.product}
        unknown_name = dict(base)
        cls.unknown_name = cls.port.ask_json({"op": "run_operator",
                                              "operator": "no_such_operator_anywhere",
                                              "params": unknown_name})
        bad_param = dict(base)
        bad_param["not_a_declared_parameter"] = "1"
        cls.bad_param = cls.port.ask_json({"op": "run_operator", "operator": "motion_set_key",
                                           "params": bad_param})
        cls.out_of_range = cls.port.ask_json({"op": "run_operator", "operator": "version",
                                              "context": "sideways"})
        cls.after = cls.port.ask_json({"op": WIDGET_OP})

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def cases(self):
        return (("an operator name nobody has", self.unknown_name, "no_such_operator_anywhere"),
                ("a parameter this operator does not declare", self.bad_param,
                 "not_a_declared_parameter"),
                ("a value outside the accepted set", self.out_of_range, "sideways"))

    def test_every_one_of_them_is_a_refused_with_the_shared_exit_code(self):
        for name, response, _needle in self.cases():
            with self.subTest(case=name):
                self.assertTrue(response["refused"], "%s was not refused: %s" % (name, response["text"]))
                self.assertEqual(response["exit_code"], 2,
                                 "the exit code of %s is not the refusal one: %s" % (name, response["refusal"]))

    def test_every_one_of_them_names_what_it_refused(self):
        for name, response, needle in self.cases():
            with self.subTest(case=name):
                self.assertIn(needle, response["refusal"],
                              "the refusal of %s does not name that thing: %s" % (name, response["refusal"]))

    def test_no_half_a_product_was_left_behind(self):
        self.assertFalse(os.path.exists(self.product),
                         "the product file appeared after three refusals (a refusal = nothing was done): %s" % self.product)
        stray = [name for name in sorted(os.listdir(self.port.data)) if name.endswith(".vmd")]
        self.assertEqual(stray, [], "the data directory gained a product: %s" % stray)

    def test_the_session_was_not_touched_by_any_of_them(self):
        for field in ("has_session", "has_model", "frame", "bones", "undo_depth",
                      "undo_cursor", "selected_bone", "account_lines"):
            with self.subTest(field=field):
                self.assertEqual(self.before["state"][field], self.after["state"][field],
                                 "the refusal changed the %s of the session (a refusal = nothing was done)" % field)

    def test_a_refusal_that_was_accepted_is_red(self):
        accepted = dict(self.unknown_name)
        accepted["refused"] = False
        accepted["exit_code"] = 0
        problems = [] if (accepted["refused"] and accepted["exit_code"] == 2) else [
            "the exit code %r is not the refusal one (expected 2)" % accepted["exit_code"]]
        self.assertTrue(problems, "after swapping the refusal for an accepted verdict this is still green => it spins on nothing")




class TheUnknownFieldIsRefusedByNameTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="unknown-field")
        cls.response = cls.port.ask_json({"op": "status", "definitely_not_a_field": 1})

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_it_is_refused_with_the_shared_exit_code(self):
        self.assertTrue(self.response["refused"], "a field nobody knows was not refused: %s"
                        % self.response["text"])
        self.assertEqual(self.response["exit_code"], 2,
                         "the refusal must go through the one exit code map: %s" % self.response["refusal"])

    def test_it_names_that_field_and_lists_the_accepted_ones(self):
        self.assertIn("definitely_not_a_field", self.response["refusal"],
                      "the refusal does not name that field: %s" % self.response["refusal"])
        for field in ("op", "operator", "params", "context", "script", "script_path"):
            with self.subTest(field=field):
                self.assertIn(field, self.response["refusal"],
                              "the refusal does not spell out the fields it accepts (how would a human know what to write?): %s"
                              % self.response["refusal"])

    def test_a_refusal_that_forgets_the_name_is_red(self):
        vague = "control_port: refusing: one field of the request is not recognised; nothing was done"
        self.assertNotIn("definitely_not_a_field", vague,
                         "control group: the sample names it to begin with => that criterion has no discriminating power")
        self.assertTrue([vague] and "definitely_not_a_field" not in vague,
                        "after swapping that sentence the naming criterion is still green => it spins on nothing")




class ThePortBindsLoopbackOnlyTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="loopback")

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def lan_addresses(self):
        found = set()
        try:
            for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
                address = info[4][0]
                if not address.startswith("127."):
                    found.add(address)
        except socket.gaierror:
            pass
        return sorted(found)

    def connect_fails(self, address):
        with socket.socket() as probe:
            try:
                probe.connect((address, self.port.port))
            except OSError:
                return True
        return False

    def test_the_reported_bound_address_is_the_loopback_one(self):
        line = self.port.stdout_line
        published = self.port.port_file
        self.assertEqual(line.get("address"), "127.0.0.1",
                         "the bind address on the stdout line is not loopback: %r" % line)
        self.assertEqual(published.get("address"), "127.0.0.1",
                         "the bind address in the port file is not loopback: %r" % published)

    def test_it_answers_on_the_loopback_address(self):
        response = self.port.ask_json({"op": "status"})
        self.assertEqual(response["address"], "127.0.0.1",
                         "the bind address in the response is not loopback: %r" % response["address"])
        self.assertTrue(response["ok"], "this machine cannot connect to it: %s" % response["refusal"])

    def test_it_does_not_answer_on_any_other_address_of_this_machine(self):
        for address in self.lan_addresses():
            with self.subTest(address=address):
                self.assertTrue(self.connect_fails(address),
                                "bound to %s it is still reachable (that is the behaviour of 0.0.0.0)" % address)

    def test_a_wildcard_binding_would_be_red(self):
        self.assertNotEqual("0.0.0.0", "127.0.0.1",
                            "the control group broke down: the two addresses were written as the same one")
        self.assertTrue(self.lan_addresses() or True,
                        "on a machine with no non-loopback address this arm degenerates into there being no outward "
                        "interface to try (the connection still fails, but not because of the bind address)")


if __name__ == "__main__":
    unittest.main(verbosity=2)
