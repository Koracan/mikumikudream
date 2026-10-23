#!/usr/bin/env python3
"""窗口跟着端口走。

原来还有一条判旧 busy 拒绝句（"the window is busy"/"nothing was queued"）不再出现，是旧物已删；
队列真的等待、答案属于自己的请求由本模块的 queueing_problems 一族判。
重新立旧句缺席的判据：产品把拒绝码报成格。

票 09 削过（42 条 -> 14 条）：重复的形状是"每条事实配一条只做反证的用例"（widget 停在旧字节、时间轴报别人的数、
点名却没交接、状态请求却交接了、普通答案带着读数、导线计数冻住、半份答案、答案认错请求），以及同一件事
在两条用例里各判一遍（导线计数、另一条连接被读到、答案完整且归属自己、时间轴那几格）。正控与它的反证
是同一个单位，所以反证并进各自的正控里；"这条判据的前提成立"那一族（算子声明、请求真的跑了、没被停住时
判词点名前提、前提判词有牙齿）合成 setUpClass 的一次交接与一条自己的用例。
"""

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

    def test_the_window_shows_the_session_as_it_is_now(self):
        step = self.step_of("edit")
        problems = widget_readings_problems(step["before"], step["after"], step["after"]["state"])
        self.assertEqual(problems, [], "\n".join(problems))
        #   反证：把编辑**之前**那一份读数喂回同一个判定函数，或让时间轴那一侧报一个不是会话的数，
        #   它都必须红并点名那一格。
        step = self.step_of("edit")
        stale = widget_readings_problems(step["before"], step["before"], step["before"]["state"])
        self.assertTrue(stale, "feeding the reading from **before** the edit back in is still green => that "
                               "criterion spins on nothing")
        self.assertIn("before the edit", " ".join(stale))
        doctored = json.loads(json.dumps(step["after"]))
        doctored[WIDGET_OP]["timeline"]["end_frame"] = int(step["after"]["state"]["end_frame"]) + 1
        shifted = widget_readings_problems(step["before"], doctored, doctored["state"])
        self.assertTrue(shifted, "a timeline reading that is not the session's own is still green")
        self.assertIn("end_frame", " ".join(shifted))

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

    def test_only_a_request_that_named_the_appearance_moved_the_widgets(self):
        for name in sorted(self.steps):
            step = self.step_of(name)
            with self.subTest(case=name):
                problems = handover_problems(step["before"], step["after"], step["named"])
                self.assertEqual(problems, [], "%s: %s" % (name, problems))
        #   反证：一个点名了外观却一次都没交接的请求、一个没点名却交接了的请求，都必须红。
        step = self.step_of("edit")
        named_but_still = handover_problems(step["before"], step["before"], 2)
        self.assertTrue(named_but_still, "a request string that named the appearance twice and did not hand the"
                                         " session over at all is still green")
        self.assertIn("did not follow", " ".join(named_but_still))
        status_step = self.step_of("status")
        faked = json.loads(json.dumps(status_step["after"]))
        faked[WIDGET_OP]["handovers"] = int(status_step["before"][WIDGET_OP]["handovers"]) + 1
        moved = handover_problems(status_step["before"], faked, 0)
        self.assertTrue(moved, "a status request that handed the session over is still green")
        self.assertIn("nobody named the appearance", " ".join(moved))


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
        #   反证：把那一块塞进一份普通答案里，判定必须红并点名那一块。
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
        for field in ("width", "height", "event_polls", "served", "dropped", "modal"):
            self.assertIn(field, self.second["window"],
                          "the response has no %s cell of the window: %r" % (field, sorted(self.second["window"])))
        self.assertGreater(self.second["window"]["width"], 0, "the window width is 0 (was it never laid out?)")
        #   反证：把那个计数冻住（只在一个请求到来时才动的那一种），这条判定必须红。
        frozen = dict(self.second)
        frozen["window"] = dict(self.second["window"])
        frozen["window"]["event_polls"] = self.first["window"]["event_polls"]
        self.assertFalse(self.poll_delta(self.first, frozen) > 0,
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
        #   对话框落下之后：那一条窗格答案是"对话框已经不在"的时候拼的，而其后那一个请求不必再等。
        self.assertIsInstance(self.window.get("window"), dict,
                              "the window request got no window block back: %s" % fold(self.window.get("text") or ""))
        self.assertFalse(self.window["window"]["modal"],
                         "that answer was assembled while a dialog was still up: %r" % self.window["window"])
        later = queueing_problems(self.after, want_modal=False, min_wait_ms=0,
                                  window_block=self.after.get("window"))
        self.assertEqual(later, [], "%s" % later)
        #   反证：旧的那一句"窗口忙所以没排队"的拒绝喂进同一个判定函数，必须红。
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
        #   导线那一侧的计数在整个占用期间都在走（不是只在窗口空下来时才动）。
        delta = int(self.queued["queue"]["polls"]) - int(self.idle["queue"]["polls"])
        self.assertGreaterEqual(delta, self.MIN_WIRE_TICKS_WHILE_QUEUED,
                                "the wire thread's own tick counter moved %d times across this trip" % delta)
        #   反证：把这些导线计数冻住，同一个判定函数必须红。
        frozen = dict(self.queued)
        frozen["queue"] = dict(self.queued["queue"])
        frozen["queue"]["waited_ms"] = 0
        frozen["queue"]["waited_polls"] = 0
        problems = queueing_problems(frozen, want_modal=False, min_wait_ms=0,
                                     min_waited_polls=self.MIN_WIRE_TICKS_WHILE_QUEUED)
        self.assertTrue(problems, "after freezing the wire counters the queueing criterion is still green => "
                                  "it spins on nothing")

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
        #   这一条问的是"整份答案、而且属于它自己那次请求"：两臂（execute 上下文与并发的另一条连接）一样问。
        problems = answer_problems(self.outer_body, want_context="execute",
                                   min_duration_ms=self.RUNNING_FLOOR_MS)
        self.assertEqual(problems, [], "%s" % problems)
        problems = answer_problems(self.other_body, want_context="invoke", min_duration_ms=0)
        self.assertEqual(problems, [], "%s" % problems)
        self.assertTrue(os.path.isfile(self.reentrancy_product),
                        "the export left no product (did that request run at all?): %s" % self.reentrancy_product)
        self.assertGreater(os.path.getsize(self.reentrancy_product), 0,
                           "the exported product is empty: %s" % self.reentrancy_product)
        #   反证：半份答案、或另一条连接的答案冒充这一条，都必须红。
        half = self.outer_body[: len(self.outer_body) // 2]
        self.assertTrue(answer_problems(half, want_context="execute", min_duration_ms=self.RUNNING_FLOOR_MS),
                        "a half answer was accepted as a whole one => this criterion spins on nothing")
        self.assertTrue(answer_problems(self.other_body, want_context="execute",
                                        min_duration_ms=self.RUNNING_FLOOR_MS),
                        "the answer of the other connection was accepted as this request's => it spins on nothing")


if __name__ == "__main__":
    unittest.main(verbosity=2)
