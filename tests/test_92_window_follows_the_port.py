#!/usr/bin/env python3

# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。

import json
import os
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
    BATCH_IDENTITY,
    EXPORT_HOLD_INJECTION,
    HEX64,
    MODAL_INJECTION,
    MODEL,
    OPEN_THE_FIXTURE,
    OPEN_THE_MODEL,
    PREMISE_NOT_MET,
    PROTOCOL,
    QUEUE_FIELDS,
    RESPONSE_FIELDS,
    TMP,
    UNKNOWN_OPERATOR,
    WIDGET_FIELDS,
    WIDGET_OP,
    WIDGET_TIMELINE_FIELDS,
    WIDGET_VIEWPORT_FIELDS,
    WINDOW_OP,
    Port,
    a_hold_dir,
    fold,
    open_the_hold,
    park_the_flight,
    parked_problems,
    queue_facts,
    rearm_the_hold,
    the_ports_own_status,
    wait_for_a_reading,
    operator_declarations,
    run_cli,
    set_problems,
    setUpModule,              # noqa: F401
)


def queueing_problems(response, want_modal, min_wait_ms, min_waited_polls=0, window_block=None):
    problems = []
    if response.get("refused") is not False:
        problems.append("it was refused (%r) instead of being queued" % (response.get("refusal"),))
    queue = response.get("queue") or {}
    if queue.get("modal_when_read") is not want_modal:
        problems.append("queue.modal_when_read=%r (expected %r: the wire thread records whether a modal was "
                        "up when it read this one)" % (queue.get("modal_when_read"), want_modal))
    if int(queue.get("waited_ms", -1)) < min_wait_ms:
        problems.append("queue.waited_ms=%r (expected at least %d)" % (queue.get("waited_ms"), min_wait_ms))
    if int(queue.get("waited_polls", -1)) < min_waited_polls:
        problems.append("queue.waited_polls=%r (expected at least %d)"
                        % (queue.get("waited_polls"), min_waited_polls))
    if window_block is not None and window_block.get("modal"):
        problems.append("window.modal=true: that answer was assembled while a dialog was still up: %r"
                        % (window_block,))
    return problems


def answer_problems(body, want_context, min_duration_ms):
    problems = []
    if not body or not body.endswith(b"\x00"):
        problems.append("the answer does not end with NUL (it is not the whole answer): tail %r"
                        % (body[-8:] if body else b""))
        return problems
    try:
        response = json.loads(body.rstrip(b"\x00").decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        problems.append("the answer is not one whole JSON object (half an answer): %s" % exc)
        return problems
    for field, want in (("protocol", PROTOCOL), ("op", "run_script"), ("context", want_context),
                        ("exit_code", 0), ("refused", False)):
        if response.get(field) != want:
            problems.append("the answer's %s is %r (expected %r): this answer does not belong to that "
                            "request" % (field, response.get(field), want))
    if int(response.get("duration_ms", -1)) < min_duration_ms:
        problems.append("the answer's duration_ms is %r (expected at least %d)"
                        % (response.get("duration_ms"), min_duration_ms))
    problems += set_problems(QUEUE_FIELDS, sorted((response.get("queue") or {}).keys()),
                             "a field of the wire counters (queue)")
    return problems




def handover_problems(before, after, named):
    moved = int(after[WIDGET_OP]["handovers"]) - int(before[WIDGET_OP]["handovers"])
    if moved == named:
        return []
    return ["a request string with %d naming request(s) moved the handover count by %d (expected %d):"
            " the window %s"
            % (named, moved, named,
               "did not follow the session although someone asked for the appearance" if named
               else "was handed the session although nobody named the appearance")]


def widget_readings_problems(before, after, state):
    problems = []
    widgets = after.get(WIDGET_OP)
    if not isinstance(widgets, dict):
        return ["the answer to a %s request carries no %r block at all: %r"
                % (WIDGET_OP, WIDGET_OP, sorted(after.keys()))]
    for field in WIDGET_FIELDS:
        if field not in widgets:
            problems.append("that block is missing %r: %r" % (field, sorted(widgets.keys())))
    if problems:
        return problems
    viewport = widgets["viewport"]
    timeline = widgets["timeline"]
    if not isinstance(viewport, dict) or not isinstance(timeline, dict):
        return ["that block does not carry the two widgets' own readings: %r" % (widgets,)]
    for field in WIDGET_VIEWPORT_FIELDS:
        if field not in viewport:
            problems.append("the viewport reading is missing %r: %r" % (field, sorted(viewport.keys())))
    for field in WIDGET_TIMELINE_FIELDS:
        if field not in timeline:
            problems.append("the timeline reading is missing %r: %r" % (field, sorted(timeline.keys())))
    if problems:
        return problems
    held_before = ((before or {}).get(WIDGET_OP) or {}).get("viewport") or {}
    if not BATCH_IDENTITY.match(str(viewport["identity"])):
        problems.append("the viewport reports identity=%r: the widget holds no scene of its own"
                        % (viewport["identity"],))
    elif not HEX64.match(str(viewport.get("batch_sha256") or "")):
        problems.append("the viewport reports batch_sha256=%r: that on-demand reading carries no content"
                        " digest for the batch the widget holds" % (viewport.get("batch_sha256"),))
    # 比内容摘要不比身份：身份里有编辑版本号，一次 undo 之后它本来就不等于编辑前那一份
    elif viewport.get("batch_sha256") == held_before.get("batch_sha256"):
        problems.append("the viewport still holds the bytes it held before the edit (batch_sha256 %s): "
                        "the window did not follow the session" % viewport.get("batch_sha256"))
    if not HEX64.match(str(viewport["camera_matrix_sha256"])):
        problems.append("the viewport reports camera_matrix_sha256=%r: the scene it holds was not built for "
                        "its own pixels" % (viewport["camera_matrix_sha256"],))
    if int(viewport["instances"]) < 1:
        problems.append("the scene the viewport holds has no instance in it: %r" % (viewport,))
    if int(viewport["frame"]) != int(state["frame"]):
        problems.append("the viewport's own scene is frame %s while the session stands at %s"
                        % (viewport["frame"], state["frame"]))
    if not timeline["has_session"]:
        problems.append("the timeline panel is not attached to this session at all: %r" % (timeline,))
    else:
        for field in ("frame", "start_frame", "end_frame"):
            if int(timeline[field]) != int(state[field]):
                problems.append("the timeline panel's %s=%s is not the session's own %s: the panel is showing "
                                "something else" % (field, timeline[field], state[field]))
        if int(timeline["slider_value"]) != int(timeline["frame"]):
            problems.append("the timeline slider is at %s while the panel's frame is %s"
                            % (timeline["slider_value"], timeline["frame"]))
    return problems


def carried_readings_problems(response):
    if WIDGET_OP in response:
        return ["this answer carries the %r block although it is not a %s request: those are readings, so "
                "putting them into every answer would make every answer read the widgets"
                % (WIDGET_OP, WIDGET_OP)]
    return []


class TheWindowFollowsThePortTest(unittest.TestCase):

    EDIT_OPERATOR = "motion_set_key"
    EDIT_BONE = "\u5168\u3066\u306e\u89aa"
    EDIT_FRAME = 7

    NAMING_COMMAND = "appearance"

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="window-follows")
        cls.declarations = operator_declarations()
        cls.steps = {}
        cls.empty = cls.port.ask_json({"op": WIDGET_OP})
        naming = "mmdm.invoke_operator('%s')['data']" % cls.NAMING_COMMAND
        cls.step("load", {"op": "run_script",
                          "script": OPEN_THE_FIXTURE + "\n" + naming}, named=1)
        cls.step("set_frame", {"op": "run_script",
                               "script": "import mmdm\nmmdm.invoke_operator('set_frame', frame=%d)['data']\n%s"
                                         % (cls.EDIT_FRAME, naming)},
                 named=1)
        cls.step("status", {"op": "status"}, named=0)
        cls.step("misspelled-field", {"op": WIDGET_OP, "widgts": 1}, named=0)
        cls.step("kill", {"op": "kill"}, named=0)
        cls.step("edit", [cls.edit_request(),
                          {"op": "run_script", "script": "import mmdm\n" + naming}], named=1)
        cls.step("status-again", {"op": "status"}, named=0)
        cls.step("undo", {"op": "run_script",
                          "script": "import mmdm\nmmdm.invoke_operator('undo')['data']\n%s" % naming}, named=1)

    @classmethod
    def step(cls, name, requests, named):
        if isinstance(requests, dict):
            requests = [requests]
        before = cls.port.ask_json({"op": WIDGET_OP})
        responses = [cls.port.ask_json(request) for request in requests]
        after = cls.port.ask_json({"op": WIDGET_OP})
        cls.steps[name] = {"name": name, "requests": requests, "responses": responses,
                           "request": requests[-1], "response": responses[-1],
                           "before": before, "after": after, "named": named}
        return cls.steps[name]

    @classmethod
    def edit_request(cls):
        return {"op": "run_operator", "operator": cls.EDIT_OPERATOR, "context": "invoke",
                "params": {"bone": cls.EDIT_BONE, "frame": str(cls.EDIT_FRAME), "translation": "1,2,3"}}

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def step_of(self, name):
        found = self.steps.get(name)
        self.assertIsNotNone(found, "%s never ran (this criterion has no readings to judge): %r"
                             % (name, sorted(self.steps)))
        return found

    def readings_of(self, response):
        widgets = response[WIDGET_OP]
        timeline = widgets["timeline"]
        return (widgets["viewport"]["identity"], widgets["viewport"]["frame"],
                widgets["viewport"]["instances"],
                timeline["has_session"], timeline["frame"], timeline["start_frame"],
                timeline["end_frame"], timeline["slider_value"])

    def test_the_edit_operator_is_declared_as_writing_edit_data(self):
        writing = self.declarations[self.EDIT_OPERATOR]
        self.assertTrue(writing["writes_edit_data"],
                        "%s is not declared as writing edit data => this criterion never edits anything: %s"
                        % (self.EDIT_OPERATOR, fold(json.dumps(writing, ensure_ascii=False))))
        self.assertIn("session", writing["context_requirements"],
                      "%s does not declare that it needs the session => the invoke context is the wrong one"
                      % self.EDIT_OPERATOR)

    def test_the_requests_that_were_supposed_to_run_really_ran(self):
        for name in ("load", "set_frame", "edit", "undo"):
            with self.subTest(case=name):
                response = self.step_of(name)["response"]
                self.assertEqual(response["exit_code"], 0,
                                 "%s did not run: %s" % (name, fold(response.get("refusal") or response["text"])))
                self.assertFalse(response["refused"], "%s was refused: %s" % (name, fold(response["refusal"])))

    def test_the_refusal_and_the_kill_did_what_this_criterion_needs(self):
        refused = self.step_of("misspelled-field")["response"]
        self.assertTrue(refused["refused"],
                        "a misspelled field was accepted (nothing was refused): %s" % fold(refused["text"]))
        self.assertIn("widgts", refused["refusal"],
                      "the refusal does not name the field it did not recognize: %s" % refused["refusal"])
        killed = self.step_of("kill")["response"]
        self.assertNotIn("state", killed,
                         "a control-class answer carries session readings: %r" % sorted(killed.keys()))

    def test_the_session_really_stands_on_the_edited_frame(self):
        after = self.step_of("edit")["after"]
        self.assertEqual(int(after["state"]["frame"]), self.EDIT_FRAME,
                         "the session is not on the frame this criterion edited: %s"
                         % fold(json.dumps(after["state"], ensure_ascii=False)))
        self.assertEqual(int(after[WIDGET_OP]["timeline"]["frame"]), self.EDIT_FRAME,
                         "the timeline panel is not on the frame the session stands on")

    def test_the_window_shows_the_session_as_it_is_now(self):
        step = self.step_of("edit")
        problems = widget_readings_problems(step["before"], step["after"], step["after"]["state"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_read_only_request_does_not_move_them_back(self):
        edited = self.step_of("edit")["after"]
        plain = self.step_of("status-again")["after"]
        self.assertEqual(self.readings_of(plain), self.readings_of(edited),
                         "a read-only request changed the widget readings (it moved once and moved back):\n"
                         "  after the edit  %r\n  after status    %r"
                         % (self.readings_of(edited), self.readings_of(plain)))
        problems = widget_readings_problems(self.step_of("edit")["before"], plain, plain["state"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_one_undo_puts_the_widget_back_byte_for_byte(self):
        undo = self.step_of("undo")
        self.assertEqual(undo["response"]["exit_code"], 0,
                         "the undo did not run: %s" % fold(undo["response"].get("refusal")
                                                           or undo["response"]["text"]))
        before = self.step_of("edit")["before"][WIDGET_OP]["viewport"]["batch_sha256"]
        after = undo["after"][WIDGET_OP]["viewport"]["batch_sha256"]
        self.assertEqual(after, before,
                         "one undo did not bring the batch of bytes the viewport holds back to the one it held "
                         "before the edit (%s vs %s): the widget is not showing the session's own bytes"
                         % (after, before))

    def test_the_timeline_panel_reports_the_sessions_own_numbers(self):
        after = self.step_of("edit")["after"]
        state = after["state"]
        timeline = after[WIDGET_OP]["timeline"]
        self.assertTrue(timeline["has_session"],
                        "the timeline panel is not attached to this session: %r" % (timeline,))
        for field in ("frame", "start_frame", "end_frame"):
            with self.subTest(field=field):
                self.assertEqual(int(timeline[field]), int(state[field]),
                                 "the timeline panel's %s and the session's own %s disagree" % (field, field))
        self.assertEqual(int(timeline["slider_value"]), int(timeline["frame"]),
                         "the slider and the panel's frame disagree: %r" % (timeline,))

    def test_only_a_request_that_named_the_appearance_moved_the_widgets(self):
        for name in sorted(self.steps):
            step = self.step_of(name)
            with self.subTest(case=name):
                problems = handover_problems(step["before"], step["after"], step["named"])
                self.assertEqual(problems, [], "%s: %s" % (name, problems))

    def test_the_handover_count_is_the_number_of_requests_that_named_the_appearance(self):
        named = sum(int(step["named"]) for step in self.steps.values())
        base = int(self.empty[WIDGET_OP]["handovers"])
        end = int(self.step_of("undo")["after"][WIDGET_OP]["handovers"])
        self.assertEqual(end, base + named,
                         "the widgets were handed over %d time(s) while %d request(s) named the"
                         " appearance" % (end - base, named))

    def test_the_widgets_answer_is_an_ordinary_answer_plus_that_one_block(self):
        expected = sorted(set(RESPONSE_FIELDS) | {WIDGET_OP})
        response = self.step_of("status")["after"]
        problems = set_problems(expected, sorted(response.keys()), "a field of a widgets answer")
        self.assertEqual(problems, [], "%s" % problems)

    def test_the_block_carries_exactly_the_declared_sub_fields(self):
        widgets = self.step_of("status")["after"][WIDGET_OP]
        cases = ((WIDGET_FIELDS, sorted(widgets.keys()), "a field of the widgets block"),
                 (WIDGET_VIEWPORT_FIELDS, sorted(widgets["viewport"].keys()),
                  "a field of the viewport reading"),
                 (WIDGET_TIMELINE_FIELDS, sorted(widgets["timeline"].keys()),
                  "a field of the timeline reading"))
        for wanted, got, what in cases:
            with self.subTest(what=what):
                problems = set_problems(wanted, got, what)
                self.assertEqual(problems, [], "%s" % problems)

    def test_the_ordinary_answers_carry_no_widget_readings(self):
        for name in sorted(self.steps):
            step = self.step_of(name)
            with self.subTest(case=name, op=step["request"].get("op")):
                problems = carried_readings_problems(step["response"])
                self.assertEqual(problems, [], "%s: %s" % (name, problems))

    def test_a_widget_that_still_holds_the_bytes_from_before_the_edit_is_red(self):
        step = self.step_of("edit")
        problems = widget_readings_problems(step["before"], step["before"], step["before"]["state"])
        self.assertTrue(problems, "feeding the reading from **before** the edit back in is still green => that "
                                  "criterion spins on nothing")
        self.assertIn("before the edit", " ".join(problems))

    def test_a_timeline_reading_that_is_not_the_sessions_is_red(self):
        step = self.step_of("edit")
        stale = json.loads(json.dumps(step["after"]))
        stale[WIDGET_OP]["timeline"]["end_frame"] = int(step["after"]["state"]["end_frame"]) + 1
        problems = widget_readings_problems(step["before"], stale, stale["state"])
        self.assertTrue(problems, "a timeline reading that is not the session's own is still green")
        self.assertIn("end_frame", " ".join(problems))

    def test_a_named_request_that_did_not_move_the_widgets_is_red(self):
        step = self.step_of("edit")
        problems = handover_problems(step["before"], step["before"], 2)
        self.assertTrue(problems, "a request string that named the appearance twice and did not hand the"
                                  " session over at all is still green")
        self.assertIn("did not follow", " ".join(problems))

    def test_a_status_request_that_moved_the_widgets_is_red(self):
        step = self.step_of("status")
        faked = json.loads(json.dumps(step["after"]))
        faked[WIDGET_OP]["handovers"] = int(step["before"][WIDGET_OP]["handovers"]) + 1
        problems = handover_problems(step["before"], faked, 0)
        self.assertTrue(problems, "a status request that handed the session over is still green")
        self.assertIn("nobody named the appearance", " ".join(problems))

    def test_an_ordinary_answer_that_carries_the_readings_is_red(self):
        carried = dict(self.step_of("status")["response"])
        carried[WIDGET_OP] = self.step_of("status")["after"][WIDGET_OP]
        problems = carried_readings_problems(carried)
        self.assertTrue(problems, "carrying the readings in every answer is still green => on-demand means "
                                  "nothing")
        self.assertIn(WIDGET_OP, " ".join(problems))




class TheIdleWindowStillAdvancesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="idle")
        cls.first = cls.port.ask_json({"op": WINDOW_OP})
        cls.second = wait_for_a_reading(
            lambda: cls.port.ask_json({"op": WINDOW_OP}),
            lambda reading: (int(reading["window"]["event_polls"])
                             > int(cls.first["window"]["event_polls"])))

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def poll_delta(self, first, second):
        return int(second["window"]["event_polls"]) - int(first["window"]["event_polls"])

    def test_the_poll_counter_keeps_moving_while_nothing_is_asked_for(self):
        delta = self.poll_delta(self.first, self.second)
        self.assertGreater(delta, 0,
                           "the centre poll did not run once between the two requests (the main thread was eaten by the "
                           "port): %s" % delta)

    def test_the_window_readings_are_there_and_real(self):
        for field in ("width", "height", "event_polls", "served", "dropped", "modal"):
            with self.subTest(field=field):
                self.assertIn(field, self.second["window"],
                              "the response has no %s cell of the window: %r" % (field, sorted(self.second["window"])))
        self.assertGreater(self.second["window"]["width"], 0, "the window width is 0 (was it never laid out?)")

    def test_a_counter_that_only_moves_when_a_request_arrives_is_red(self):
        frozen = dict(self.second)
        frozen["window"] = dict(self.second["window"])
        frozen["window"]["event_polls"] = self.first["window"]["event_polls"]
        self.assertTrue([p for p in [self.poll_delta(self.first, frozen)] if p <= 0],
                        "after freezing the counter the still-advancing criterion is still green => it spins on nothing")




class TheBusyWindowQueuesTheRequestTest(unittest.TestCase):

    MODAL_MS = 1500

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="busy", env={MODAL_INJECTION: str(cls.MODAL_MS)})
        answers = {}

        def ask_into(key, request):
            answers[key] = cls.port.ask_json(request)

        threads = [threading.Thread(target=ask_into, args=("ran", {"op": "run_script", "script": "1 + 1"})),
                   threading.Thread(target=ask_into,
                                    args=("refused", {"op": "run_operator",
                                                      "operator": UNKNOWN_OPERATOR})),
                   threading.Thread(target=ask_into, args=("window", {"op": WINDOW_OP}))]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        cls.ran = answers["ran"]
        cls.refused = answers["refused"]
        cls.window = answers["window"]
        cls.after = cls.port.ask_json({"op": WINDOW_OP})
        cls.cli = run_cli(UNKNOWN_OPERATOR)

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_a_request_that_arrives_while_a_modal_is_up_is_queued_not_refused(self):
        problems = queueing_problems(self.ran, want_modal=True, min_wait_ms=500, min_waited_polls=5,
                                     window_block=self.window.get("window"))
        self.assertEqual(problems, [], "%s" % problems)
        self.assertFalse(self.ran["refused"], "the request was refused instead of queued: %s"
                         % self.ran["refusal"])
        self.assertEqual(self.ran["exit_code"], 0,
                         "the queued request did not run after the dialog closed: %s" % self.ran["refusal"])

    def test_it_ran_after_the_dialog_closed(self):
        self.assertIsInstance(self.window.get("window"), dict,
                              "the window request got no window block back: %s" % fold(self.window.get("text") or ""))
        self.assertFalse(self.window["window"]["modal"],
                         "that answer was assembled while a dialog was still up: %r" % self.window["window"])

    def test_the_old_busy_refusal_sentence_is_gone(self):
        for name, response in (("the queued one", self.ran), ("the one after it", self.after)):
            blob = (response.get("refusal") or "") + (response.get("text") or "")
            for needle in ("the window is busy", "nothing was queued"):
                with self.subTest(answer=name, needle=needle):
                    self.assertNotIn(needle, blob,
                                     "%s still carries the old busy refusal: %r" % (name, blob))

    def test_the_request_after_the_dialog_runs_without_waiting_for_it(self):
        problems = queueing_problems(self.after, want_modal=False, min_wait_ms=0,
                                     window_block=self.after.get("window"))
        self.assertEqual(problems, [], "%s" % problems)

    def test_a_named_refusal_while_a_modal_is_up_is_red(self):
        old = dict(self.ran)
        old["refused"] = True
        old["exit_code"] = 2
        old["refusal"] = ("control_port: refusing: the window is busy (a modal dialog is up), so this request "
                          "was not run and nothing was queued; nothing was done")
        problems = queueing_problems(old, want_modal=True, min_wait_ms=500, min_waited_polls=5)
        self.assertTrue(problems, "with the old refusal the queueing criterion is still green => it spins on nothing")
        self.assertIn("refused", " ".join(problems))

    def test_the_refusal_is_still_the_line_the_command_line_prints(self):
        self.assertEqual(self.cli.returncode, 2, "the command line took that name: %s%s"
                         % (self.cli.stdout, self.cli.stderr))
        lines = [line for line in (self.cli.stderr or "").splitlines() if line.strip()]
        self.assertTrue(lines, "the command line printed nothing on stderr for a refused operator call")
        self.assertEqual(self.refused["log"][0], lines[0],
                         "the refusal line of the control port and the one the command line prints are no longer "
                         "byte for byte the same: %r vs %r" % (self.refused["log"][0], lines[0]))
        self.assertEqual(self.refused["exit_code"], self.cli.returncode,
                         "one refusal, two exit codes: port=%r command line=%r"
                         % (self.refused["exit_code"], self.cli.returncode))
        self.assertIn(UNKNOWN_OPERATOR, self.refused["refusal"],
                      "the refusal does not name that operator: %s" % self.refused["refusal"])

    def test_a_refusal_without_a_reason_is_red(self):
        silent = dict(self.refused)
        silent["refusal"] = "control_port: refusing; nothing was done"
        self.assertNotIn(UNKNOWN_OPERATOR, silent["refusal"],
                         "control group: the sample names it to begin with => that criterion has no "
                         "discriminating power")




def ask_in_a_thread(port, store, request, raw=False):
    def body():
        if raw:
            store["answer"] = port.ask_raw(json.dumps(request).encode("utf-8"))
        else:
            store["answer"] = port.ask_json(request)

    thread = threading.Thread(target=body, daemon=True)
    thread.start()
    return thread


def export_request(product):
    return {"op": "run_script",
            "script": "import mmdm\nmmdm.invoke_operator('export_baked_vmd', path=%r)['data']" % product}


class TheBusyWindowDoesNotFreezeThePortTest(unittest.TestCase):

    MIN_WIRE_TICKS_WHILE_QUEUED = 10
    RUNNING_FLOOR_MS = 1000

    @classmethod
    def setUpClass(cls):
        cls.hold = a_hold_dir(TMP, "busy-port-hold")
        cls.port = Port(label="busy-port", env={EXPORT_HOLD_INJECTION: cls.hold})
        cls.idle = cls.port.ask_json({"op": WIDGET_OP})
        cls.idle_window = cls.port.ask_json({"op": WINDOW_OP})
        cls.load = cls.port.ask_json({"op": "run_script", "script": OPEN_THE_FIXTURE})

        cls.product = os.path.join(cls.port.data, "busy-baked.vmd")
        cls.reentrancy_product = os.path.join(cls.port.data, "busy-baked-again.vmd")
        long_one = {}
        cls.export_thread = ask_in_a_thread(cls.port, long_one, export_request(cls.product))
        cls.parked = park_the_flight(the_ports_own_status(cls.port), cls.hold, long_one,
                                     want_op="run_script")
        second = {}
        cls.second_thread = ask_in_a_thread(cls.port, second,
                                            {"op": "run_script", "script": OPEN_THE_MODEL})
        cls.waiting = wait_for_a_reading(
            the_ports_own_status(cls.port),
            lambda reading: (int(reading["queue"]["depth"]) >= 1
                             and queue_facts(reading)[2] >= cls.parked["polls"] + cls.MIN_WIRE_TICKS_WHILE_QUEUED
                             and queue_facts(reading)[3] >= cls.RUNNING_FLOOR_MS))
        open_the_hold(cls.hold)
        cls.export_thread.join()
        cls.second_thread.join()
        cls.long = long_one["answer"]
        cls.queued = second["answer"]

        rearm_the_hold(cls.hold)
        outer = {}
        cls.outer_thread = ask_in_a_thread(cls.port, outer, export_request(cls.reentrancy_product),
                                           raw=True)
        cls.parked_again = park_the_flight(the_ports_own_status(cls.port), cls.hold, outer,
                                           want_op="run_script")
        other = {}
        cls.other_thread = ask_in_a_thread(cls.port, other,
                                           {"op": "run_script", "script": "1 + 1", "context": "invoke"},
                                           raw=True)
        cls.waiting_again = wait_for_a_reading(
            the_ports_own_status(cls.port),
            lambda reading: (int(reading["queue"]["depth"]) >= 1
                             and queue_facts(reading)[3] >= cls.RUNNING_FLOOR_MS))
        open_the_hold(cls.hold)
        cls.outer_thread.join()
        cls.other_thread.join()
        cls.outer_body = outer["answer"]
        cls.other_body = other["answer"]
        cls.outer = json.loads(cls.outer_body.rstrip(b"\x00").decode("utf-8"))

        cls.nowhere = a_hold_dir(TMP, "busy-port-nowhere")
        third = {}
        cls.third_thread = ask_in_a_thread(cls.port, third,
                                           export_request(os.path.join(cls.port.data, "busy-baked-third.vmd")))
        cls.not_parked = park_the_flight(the_ports_own_status(cls.port), cls.nowhere, third,
                                        want_op="run_script")
        cls.third_thread.join()
        cls.third_answer = third["answer"]
        print("[T92] the export was parked twice: %s / %s (running=%r, held=%s, depth=%s, polls=%s); the "
              "premise verdicts: %r / %r"
              % (cls.parked["parked"], cls.parked_again["parked"], cls.parked["running_op"],
                 cls.parked["held"], cls.parked["queue_depth"], cls.parked["polls"],
                 parked_problems(cls.parked, "run_script"), parked_problems(cls.parked_again, "run_script")))

    @classmethod
    def tearDownClass(cls):
        cls.port.close()


    def test_the_flight_really_was_parked_and_the_second_one_really_landed_in_it(self):
        for label, seen in (("the first export", self.parked), ("the second export", self.parked_again)):
            with self.subTest(flight=label):
                problems = parked_problems(seen, "run_script")
                self.assertEqual(problems, [], "\n".join(problems))
        self.assertGreaterEqual(int(self.waiting["queue"]["depth"]), 1,
                                "the second request never landed in the queue while the export was in "
                                "flight: %r" % (self.waiting["queue"],))
        self.assertEqual(queue_facts(self.waiting)[0], "run_script",
                         "the port no longer names the parked export as the one running: %r"
                         % (self.waiting.get("control"),))
        self.assertGreaterEqual(queue_facts(self.waiting)[2],
                                self.parked["polls"] + self.MIN_WIRE_TICKS_WHILE_QUEUED,
                                "the wire thread's own tick counter did not move while the flight was "
                                "parked and a request was waiting: %r then %r"
                                % (self.parked, self.waiting["queue"]))

    def test_the_same_judgement_names_the_premise_when_nothing_was_parked(self):
        problems = parked_problems(self.not_parked, "run_script")
        self.assertTrue(problems, "a run where the seam never reported itself is still green")
        self.assertTrue(all(PREMISE_NOT_MET in line for line in problems),
                        "that red does not name the premise: %s" % "\n".join(problems))
        self.assertTrue(self.not_parked["answered_while_parked"],
                        "this counter-proof is about a flight that answered before it could be held: %r"
                        % (self.not_parked,))
        self.assertEqual(int(self.third_answer["exit_code"]), 0,
                         "the export that was never parked did not run: the verdict above must be about "
                         "the premise, not about the product: %s"
                         % ((self.third_answer.get("refusal") or self.third_answer.get("text") or "")))

    def test_the_premise_judgement_has_teeth(self):
        self.assertEqual(parked_problems(self.parked, "run_script"), [])
        broken = dict(self.parked, held=False)
        problems = parked_problems(broken, "run_script")
        self.assertTrue(problems, "flipping 'the seam reported itself' leaves the judgement green: it "
                                  "judges nothing")
        self.assertTrue(all(PREMISE_NOT_MET in line for line in problems),
                        "that red does not name the premise: %s" % "\n".join(problems))


    def test_the_second_connection_was_accepted_and_read_while_the_window_was_busy(self):
        queue = self.long["queue"]
        self.assertGreaterEqual(queue["accepted"], 2,
                                "the wire thread did not accept the second connection while the window thread "
                                "was occupied: %r" % queue)
        self.assertGreaterEqual(queue["received"], 2,
                                "the second request was not read off the wire while the window thread was "
                                "occupied: %r" % queue)
        self.assertGreaterEqual(queue["queued"], 2,
                                "the second request never made it onto the queue: %r" % queue)
        self.assertGreaterEqual(queue["depth"], 1,
                                "the first answer says nothing was waiting while it ran: %r" % queue)
        self.assertEqual(int(self.queued["queue"]["started"]) - int(queue["started"]), 1,
                         "this many requests started between the long one finishing and the next one finishing "
                         "(must be exactly 1: one at a time): %r then %r" % (queue, self.queued["queue"]))

    def test_the_queued_request_was_visibly_waiting(self):
        queue = self.queued["queue"]
        self.assertGreaterEqual(int(queue["waited_polls"]), self.MIN_WIRE_TICKS_WHILE_QUEUED,
                                "the second request does not report having waited for the wire thread "
                                "(waited_polls=%r, the floor is %d): it was not queued while the export "
                                "was in flight" % (queue.get("waited_polls"), self.MIN_WIRE_TICKS_WHILE_QUEUED))
        self.assertGreater(int(queue["waited_ms"]), 0,
                           "the second request does not report having waited at all: %r" % queue)
        self.assertGreaterEqual(int(queue["started"]), 2,
                                "the second request never started: %r" % queue)

    def test_the_wire_counters_kept_running_while_the_window_was_occupied(self):
        waited_polls = int(self.queued["queue"]["waited_polls"])
        self.assertGreaterEqual(waited_polls, self.MIN_WIRE_TICKS_WHILE_QUEUED,
                                "the wire thread ticked %d times while that request sat in the queue (the "
                                "counter must keep moving, the reading is %r)" % (waited_polls, self.queued["queue"]))
        delta = int(self.queued["queue"]["polls"]) - int(self.idle["queue"]["polls"])
        self.assertGreaterEqual(delta, self.MIN_WIRE_TICKS_WHILE_QUEUED,
                                "the wire thread's own tick counter moved %d times across this trip" % delta)

    def test_the_queued_answer_carries_the_readings_of_its_own_run(self):
        self.assertTrue(self.queued["state"]["has_model"],
                        "the queued run did not really open the model (was the answer assembled elsewhere?): %s"
                        % fold(self.queued["state"].get("model_path", "")))
        self.assertEqual(os.path.normpath(self.queued["state"]["model_path"]), os.path.normpath(MODEL),
                         "the model in the answer is not the one this request opened")
        live = self.port.ask_json({"op": WINDOW_OP})
        self.assertGreater(int(live["window"]["event_polls"]), int(self.idle_window["window"]["event_polls"]),
                           "the window thread's own tick counter did not move across this trip")

    def test_the_long_answer_is_whole_and_belongs_to_its_own_request(self):
        self.assertEqual(self.long["op"], "run_script", "the long answer is not the answer to that request")
        self.assertFalse(self.long["refused"], "the long request was refused: %s" % self.long["refusal"])
        self.assertGreaterEqual(int(self.long["duration_ms"]), self.RUNNING_FLOOR_MS,
                                "the long request did not really take %d ms: %r"
                                % (self.RUNNING_FLOOR_MS, self.long["duration_ms"]))
        self.assertTrue(os.path.isfile(self.product),
                        "the export that was parked and then released left no product: %s" % self.product)
        self.assertGreater(os.path.getsize(self.product), 0, "the exported product is empty: %s" % self.product)

    def test_a_counter_that_only_moves_when_the_window_is_free_is_red(self):
        frozen = dict(self.queued)
        frozen["queue"] = dict(self.queued["queue"])
        frozen["queue"]["waited_ms"] = 0
        frozen["queue"]["waited_polls"] = 0
        problems = queueing_problems(frozen, want_modal=False, min_wait_ms=0,
                                     min_waited_polls=self.MIN_WIRE_TICKS_WHILE_QUEUED)
        self.assertTrue(problems, "after freezing the wire counters the queueing criterion is still green => "
                                  "it spins on nothing")


    def test_the_export_answer_is_whole_and_belongs_to_its_own_request(self):
        problems = answer_problems(self.outer_body, want_context="execute",
                                   min_duration_ms=self.RUNNING_FLOOR_MS)
        self.assertEqual(problems, [], "%s" % problems)

    def test_the_answer_of_the_other_connection_is_whole_and_belongs_to_it(self):
        problems = answer_problems(self.other_body, want_context="invoke", min_duration_ms=0)
        self.assertEqual(problems, [], "%s" % problems)

    def test_the_export_really_ran_inside_the_outer_request(self):
        self.assertTrue(os.path.isfile(self.reentrancy_product),
                        "the export left no product (did that request run at all?): %s"
                        % self.reentrancy_product)
        self.assertGreater(os.path.getsize(self.reentrancy_product), 0,
                           "the exported product is empty: %s" % self.reentrancy_product)

    def test_the_other_connection_was_read_while_the_export_was_pumping(self):
        queue = self.outer["queue"]
        self.assertGreaterEqual(queue["received"], 2,
                                "the other request was not read off the wire while the export was pumping the "
                                "event loop: %r" % queue)
        self.assertGreaterEqual(queue["depth"], 1,
                                "the export's own answer says nothing was waiting while it ran: %r" % queue)

    def test_a_half_answer_is_red(self):
        half = self.outer_body[: len(self.outer_body) // 2]
        problems = answer_problems(half, want_context="execute", min_duration_ms=self.RUNNING_FLOOR_MS)
        self.assertTrue(problems, "a half answer was accepted as a whole one => this criterion spins on nothing")

    def test_an_answer_that_belongs_to_the_other_request_is_red(self):
        swapped = answer_problems(self.other_body, want_context="execute",
                                  min_duration_ms=self.RUNNING_FLOOR_MS)
        self.assertTrue(swapped, "the answer of the other connection was accepted as this request's => it spins "
                                 "on nothing")
        self.assertTrue(answer_problems(self.outer_body, want_context="invoke", min_duration_ms=0),
                        "swapping the two answers was not caught")
