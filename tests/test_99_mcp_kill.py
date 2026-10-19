#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

# 前提读的是产品自报的那几格（在飞 / 排队深度），判据不掐表、也不睡。
from control_port_support import (  # noqa: E402
    queue_facts,
    the_ports_own_status,
    wait_for_a_reading,
)
from test_92_control_port import Port             # noqa: E402
from test_92_control_port import control_class_problems   # noqa: E402
from test_92_control_port import running_problems         # noqa: E402

import tmp_root

TMP = tmp_root.tmp_dir("t99-mcp-kill")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
PORT_FILE_NAME = "control-port.json"
NUL = bytes([0])
DECOY_PROTOCOL = "mmdm.control/999"
VICTIM = {"op": "run_script", "connection": 7, "peer": "127.0.0.1:54321", "running_ms": 1234}


def _write_text(path, body):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)
    return path


def _remove(path):
    if os.path.isfile(path):
        os.remove(path)


def _wait_for(path):
    while not os.path.isfile(path):
        pass
    return True


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def as_text(value):
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    return value or ""


def parse_json(body):
    raw = body if isinstance(body, bytes) else as_text(body).encode("utf-8")
    return json.loads(raw.rstrip(NUL).decode("utf-8"))


def request_bytes(document):
    return json.dumps(document, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


WINDOW_REQUEST = request_bytes({"op": "window"})


def stage_package(root=TMP):
    package = os.path.join(root, "package")
    if os.path.isdir(package):
        shutil.rmtree(package)
    os.makedirs(os.path.join(package, "mcp"))
    shutil.copyfile(CLI, os.path.join(package, "mmdm.exe"))
    for name in ("mmdm-mcp", "mmdm-mcp.ps1", "mmdm-mcp.py"):
        shutil.copyfile(os.path.join(ROOT, "mcp", name), os.path.join(package, "mcp", name))
    return package


def wrapper_call(argv, data, stdin=None, root=TMP):
    env = dict(os.environ)
    for name in list(env):
        if name.startswith("MMDM_") and name != "MMDM_DATA_DIR":
            env.pop(name, None)
    env["MMDM_DATA_DIR"] = data
    return subprocess.run([sys.executable, os.path.join(root, "package", "mcp", "mmdm-mcp.py")]
                          + list(argv), input=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          env=env, cwd=root)


def write_port_file(data_dir, port, pid="1", address="127.0.0.1", protocol=DECOY_PROTOCOL):
    config = os.path.join(data_dir, "config")
    os.makedirs(config, exist_ok=True)
    body = {"address": address, "port": port, "protocol": protocol, "pid": str(pid),
            "authentication": "none",
            "limits": {"max_request_bytes": 1048576, "client_timeout_ms": 1000, "send_timeout_ms": 10000}}
    _write_text(os.path.join(config, PORT_FILE_NAME), json.dumps(body) + "\n")
    return data_dir


def fixed_answer(exit_code, killed=None, protocol=DECOY_PROTOCOL):
    text = "line one\r\nline two\ttab \u68d2 \"quoted\" back\\slash"
    document = {"protocol": protocol, "op": "kill", "context": "execute", "ok": exit_code == 0,
                "refused": exit_code == 2, "exit_code": exit_code, "text": text,
                "control": {"killed": killed, "cleared": 0}}
    body = json.dumps(document, separators=(",", ":"), ensure_ascii=False)
    return body.encode("utf-8") + NUL


def relay_once(target, request):
    sock = socket.create_connection(target)
    try:
        sock.sendall(request)
        chunks = []
        while True:
            chunk = sock.recv(65536)
            if not chunk:
                break
            chunks.append(chunk)
    finally:
        sock.close()
    return b"".join(chunks)


class StubPort(object):

    def __init__(self, answer=None, relay_to=None):
        self.answer = answer
        self.relay_to = relay_to
        self.requests = []
        self.responses = []
        self._lock = threading.Lock()
        self._stop = False
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(8)
        self.port = self.sock.getsockname()[1]
        # 叫醒阻塞在 accept() 上的线程靠连自己一下（一个事件），不靠睡一会儿。
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def close(self):
        self._stop = True
        try:
            socket.create_connection(("127.0.0.1", self.port)).close()
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass
        self._thread.join()

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()
        return False

    def _serve(self):
        while not self._stop:
            try:
                conn, _peer = self.sock.accept()
            except OSError:
                return
            if self._stop:
                conn.close()
                return
            threading.Thread(target=self._one, args=(conn,), daemon=True).start()

    def _one(self, conn):
        try:
            request = b""
            # 请求以 NUL 结束；客户端发完就等答案、不半关，等对端关写那一半会永远等不到。
            while b"\x00" not in request:
                chunk = conn.recv(65536)
                if not chunk:
                    break
                request += chunk
            if self.relay_to is not None:
                response = relay_once(self.relay_to, request)
            else:
                response = self.answer
            with self._lock:
                self.requests.append(request)
                self.responses.append(response)
            conn.sendall(response)
        except OSError:
            pass
        finally:
            conn.close()


class Said(object):

    def __init__(self, stdout, returncode):
        self.stdout = stdout
        self.returncode = returncode


def transparency_problems(proc, published):
    problems = []
    if published is None:
        return ["the wrapper never reached the port (no answer is on record)"]
    if not published.endswith(NUL):
        problems.append("the port's answer does not end with the NUL separator: %r" % published[-8:])
        return problems
    if proc.stdout != published[:-1]:
        problems.append("stdout is not the port's answer, byte for byte:\n  got      %r\n  expected %r"
                        % (proc.stdout[:200], published[:-1][:200]))
    try:
        code = json.loads(published.rstrip(NUL).decode("utf-8"))["exit_code"]
    except (ValueError, KeyError, UnicodeDecodeError) as exc:
        return problems + ["that answer is not one JSON object with an exit_code (%s)" % exc]
    if proc.returncode != code:
        problems.append("the exit code %r is not the response's exit_code %r" % (proc.returncode, code))
    return problems


def victim_problems(response, min_running_ms=1):
    problems = []
    if response.get("exit_code") != 0:
        problems.append("this answer is not the killed-one verdict (exit_code=%r, refused=%r): %s"
                        % (response.get("exit_code"), response.get("refused"), fold(response.get("text"))))
    if response.get("refused") is not False:
        problems.append("this answer is a refusal, not 'it killed the one that was running': %s"
                        % response.get("refusal"))
    block = response.get("control")
    if not isinstance(block, dict):
        problems.append("the answer carries no control block to name a victim in: %r" % (block,))
        return problems
    killed = block.get("killed")
    if not isinstance(killed, dict):
        problems.append("control.killed does not name what it killed: %r" % (killed,))
        return problems
    missing = [name for name in ("op", "connection", "peer", "running_ms") if name not in killed]
    if missing:
        problems.append("control.killed does not say %s: %r" % (", ".join(missing), killed))
        return problems
    if not str(killed.get("op") or "").strip():
        problems.append("control.killed names no request ('which request it killed'): %r" % (killed,))
    if int(killed.get("connection") or 0) <= 0:
        problems.append("control.killed names no connection (whose request it was): %r" % (killed,))
    if not str(killed.get("peer") or "").strip():
        problems.append("control.killed names no peer for it: %r" % (killed,))
    if int(killed.get("running_ms") or -1) < min_running_ms:
        problems.append("control.killed does not say how long it had been running (%r ms, expected at "
                        "least %d)" % (killed.get("running_ms"), min_running_ms))
    return problems


def setUpModule():
    if os.path.isdir(TMP):
        shutil.rmtree(TMP)
    os.makedirs(TMP)
    os.makedirs(os.path.join(TMP, "markers"), exist_ok=True)
    stage_package()






class TheKillEndsTheWedgedWindowTest(unittest.TestCase):

    RUNNING_FLOOR_MS = 1000

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="mcp-t99")
        try:
            cls.scenario()
        except BaseException:
            # setUpClass 抛出后 tearDownClass 不会被调，留下的窗口锁住 mmdm_gui.exe，下次链接 LNK1104（实测）。
            cls.port.close()
            raise

    @classmethod
    def scenario(cls):
        if cls.port.port is None:
            raise AssertionError("the window did not report a control port: %s"
                                 % fold("\n".join(cls.port.lines)))
        published = cls.port.port_file
        if published is None:
            raise AssertionError("the window published no %s in %s" % (PORT_FILE_NAME, cls.port.data))
        cls.published = published
        cls.calls = 0

        cls.before_proc, cls.before_request, cls.before_answer = cls.call(["status"])
        cls.before = parse_json(cls.before_proc.stdout)
        cls.before_window_proc, cls.before_window_answer, cls.before_window = cls.window_reading()

        cls.long_marker = os.path.join(TMP, "markers", "long-task.marker")
        cls.long_release = os.path.join(TMP, "markers", "long-task-may-stop.marker")
        _remove(cls.long_marker)
        _remove(cls.long_release)
        # 那一段长活按构造开出来：脚本按住不放，直到判据写下 <may-stop>。
        long_code = ("import pathlib\n"
                     "pathlib.Path(%r).write_text('running')\n"
                     "while not pathlib.Path(%r).exists():\n"
                     "    pass\n" % (cls.long_marker, cls.long_release))
        cls.long_result = cls.call_in_thread("long task", ["py", long_code])
        cls.long_marker_appeared = _wait_for(cls.long_marker)
        cls.long_running = wait_for_a_reading(
            the_ports_own_status(cls.port),
            lambda reading: (queue_facts(reading)[0] == "run_script"
                             and queue_facts(reading)[3] >= cls.RUNNING_FLOOR_MS))
        cls.inflight_proc, cls.inflight_request, cls.inflight_answer = cls.call(["status"])
        cls.inflight = parse_json(cls.inflight_proc.stdout)
        cls.inflight_still_running = cls.long_result["thread"].is_alive()
        with open(cls.long_release, "w", encoding="utf-8") as handle:
            handle.write("go")
        cls.long_result["thread"].join()
        cls.long_proc = cls.long_result.get("proc")

        cls.spin_marker = os.path.join(TMP, "markers", "spinning.marker")
        _remove(cls.spin_marker)
        spin_code = ("import pathlib\n"
                     "pathlib.Path(%r).write_text('spinning')\n"
                     "while True:\n"
                     "    pass\n" % cls.spin_marker)
        cls.spin_result = cls.call_in_thread("run-away script", ["py", spin_code])
        cls.spin_marker_appeared = _wait_for(cls.spin_marker)
        cls.spin_running = wait_for_a_reading(
            the_ports_own_status(cls.port),
            lambda reading: (queue_facts(reading)[0] == "run_script"
                             and queue_facts(reading)[3] >= cls.RUNNING_FLOOR_MS))

        cls.waiting_result = cls.call_in_thread("waiting request", ["py", "1 + 1\n"])
        cls.queued_behind = wait_for_a_reading(
            the_ports_own_status(cls.port),
            lambda reading: int(reading["queue"]["depth"]) >= 1)
        cls.wedged_before_the_kill = cls.spin_result["thread"].is_alive()

        cls.wedged_proc, cls.wedged_request, cls.wedged_answer = cls.call(["status"])
        cls.wedged = parse_json(cls.wedged_proc.stdout)

        # 端口每 50 ms 一格地读队列，所以这里等到它看得见为止。
        probe_request = request_bytes({"op": "kill", "script": "1 + 1"})

        def probe_once():
            cls.probe_proc, cls.probe_request, cls.probe_answer = cls.call(
                ["request", "--"], stdin=probe_request)
            cls.probe = parse_json(cls.probe_proc.stdout)
            return cls.probe

        cls.probe = wait_for_a_reading(probe_once, lambda reading: int(reading["queue"]["depth"]) >= 1)
        cls.still_wedged_after_the_probe = cls.spin_result["thread"].is_alive()

        cls.kill_proc, cls.kill_request, cls.kill_answer = cls.call(["kill"])
        cls.kill = parse_json(cls.kill_proc.stdout)

        cls.spin_result["thread"].join()
        cls.waiting_result["thread"].join()
        cls.spin_proc = cls.spin_result.get("proc")
        cls.spun = (parse_json(cls.spin_proc.stdout)
                    if cls.spin_proc is not None and cls.spin_proc.stdout else None)
        cls.waiting_proc = cls.waiting_result.get("proc")
        cls.waiting = (parse_json(cls.waiting_proc.stdout)
                       if cls.waiting_proc is not None and cls.waiting_proc.stdout else None)

        cls.after_proc, cls.after_request, cls.after_answer = cls.call(["status"])
        cls.after = parse_json(cls.after_proc.stdout)
        cls.after_window_proc, cls.after_window_answer, cls.after_window = cls.window_reading()

        cls.nothing_proc, cls.nothing_request, cls.nothing_answer = cls.call(["kill"])
        cls.nothing = parse_json(cls.nothing_proc.stdout)

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()


    @classmethod
    def call(cls, argv, stdin=None):
        cls.calls += 1
        data = os.path.join(TMP, "real-window", "data-%03d" % cls.calls)
        relay = StubPort(relay_to=("127.0.0.1", cls.port.port))
        try:
            write_port_file(data, relay.port, pid=cls.published.get("pid", ""),
                            address=cls.published.get("address", "127.0.0.1"),
                            protocol=cls.published.get("protocol", ""))
            proc = wrapper_call(argv, data, stdin=stdin)
        finally:
            relay.close()
        request = relay.requests[0] if relay.requests else None
        answer = relay.responses[0] if relay.responses else None
        return proc, request, answer

    @classmethod
    def call_in_thread(cls, label, argv, stdin=None):
        out = {}

        def body():
            try:
                out["proc"], out["request"], out["answer"] = cls.call(argv, stdin=stdin)
            except Exception as exc:      # noqa: BLE001
                out["error"] = "%s: %r" % (label, exc)

        thread = threading.Thread(target=body, daemon=True)
        thread.start()
        out["thread"] = thread
        return out

    @classmethod
    def window_reading(cls):
        proc, _request, answer = cls.call(["request", "--"], stdin=WINDOW_REQUEST)
        return proc, answer, parse_json(proc.stdout)


    def test_the_window_thread_really_was_wedged_when_the_kill_went_out(self):
        self.assertTrue(self.long_marker_appeared,
                        "the bounded long task never reached its first line (%s did not appear): %s"
                        % (self.long_marker, self.long_result.get("error")))
        self.assertTrue(self.spin_marker_appeared,
                        "the run-away script never reached its first line (%s did not appear), so nothing "
                        "was wedged and this class judges nothing: %s"
                        % (self.spin_marker, self.spin_result.get("error")))
        self.assertTrue(self.wedged_before_the_kill,
                        "the run-away script had already been answered before the kill went out (this "
                        "class judges nothing)")

    def test_the_calls_that_were_out_there_all_came_back(self):
        for name, result in (("the bounded long task", self.long_result),
                             ("the run-away script", self.spin_result),
                             ("the request that was waiting", self.waiting_result)):
            with self.subTest(call=name):
                self.assertNotIn("error", result, "%s: %s" % (name, result.get("error")))
                self.assertIsNotNone(result.get("proc"), "%s never came back at all" % name)


    def test_the_baseline_status_says_nothing_is_running(self):
        before = self.before["queue"]
        self.assertEqual(self.before["exit_code"], 0, "the baseline status was refused: %s"
                         % fold(self.before.get("text")))
        self.assertEqual(int(before["depth"]), 0, "the queue was not empty before this class started: %r"
                         % before)
        self.assertEqual(int(before["started"]), int(before["answers"]),
                         "something was already in flight before this class started: %r" % before)
        self.assertIsNone(self.before["control"]["running"],
                          "nothing was in flight, so control.running must be null - 'none' is null, never "
                          "the previous answer's value: %r" % self.before["control"])
        self.assertEqual(control_class_problems(self.before), [])

    def test_a_status_answers_at_once_while_a_bounded_long_task_is_in_flight(self):
        queue = self.inflight["queue"]
        self.assertFalse(self.inflight.get("refused"), "the in-flight status was refused: %s"
                         % fold(self.inflight.get("refusal")))
        self.assertEqual(self.inflight_proc.returncode, 0, "the status that answered at once failed: %s"
                         % fold(as_text(self.inflight_proc.stderr)))
        self.assertEqual(int(queue["waited_ms"]), 0,
                         "the status waited %r ms for the request in front of it (a control-class request "
                         "never enters the queue)" % queue.get("waited_ms"))
        self.assertEqual(int(queue["waited_polls"]), 0, "same (it bypasses the queue): %r" % queue)
        self.assertTrue(self.inflight_still_running,
                        "that request had already finished before this status went out, so 'the status did "
                        "not wait for it' is not what was observed")
        self.assertGreater(int(queue["started"]) - int(queue["answers"]), 0,
                           "the port's own counters do not say a request was in flight: %r" % queue)
        problems = running_problems(self.inflight)
        self.assertEqual(problems, [], "%s" % problems)
        self.assertEqual(self.inflight["control"]["running"]["op"], "run_script",
                         "the status names the wrong request: %r" % self.inflight["control"])
        self.assertEqual(control_class_problems(self.inflight), [])

    def test_a_status_answers_at_once_while_the_window_thread_is_wedged(self):
        self.assertTrue(self.wedged_before_the_kill,
                        "the run-away script had already been answered before this status went out, so "
                        "this criterion judges nothing")
        self.assertEqual(self.wedged["exit_code"], 0,
                         "the status was not judged yes: %s" % fold(self.wedged.get("text")))
        problems = control_class_problems(self.wedged)
        self.assertEqual(problems, [], "%s" % problems)
        problems = running_problems(self.wedged)
        self.assertEqual(problems, [], "%s" % problems)
        self.assertEqual(self.wedged["control"]["running"]["op"], "run_script",
                         "the status does not name the run-away script: %r" % self.wedged["control"])
        killed = self.kill["control"]["killed"]
        self.assertEqual(int(killed["connection"]),
                         int(self.wedged["control"]["running"]["connection"]),
                         "the status and the kill name two different requests for one and the same running "
                         "one: %r vs %r" % (self.wedged["control"]["running"], killed))

    def test_the_status_after_the_kill_says_the_port_is_quiet(self):
        after = self.after["queue"]
        self.assertEqual(self.after["exit_code"], 0,
                         "the window is not answering again after the kill: %s" % fold(self.after.get("text")))
        self.assertIsNone(self.after["control"]["running"],
                          "something is still named as running after the kill: %r" % self.after["control"])
        self.assertEqual(int(after["depth"]), 0, "the queue is not empty after the kill: %r" % after)
        self.assertEqual(int(after["started"]), int(after["answers"]),
                         "a request is still in flight after the kill: %r" % after)
        self.assertGreaterEqual(int(after["cleared"]), 1,
                                "the kill did not clear the request that was waiting behind it: %r" % after)
        self.assertEqual(control_class_problems(self.after), [])
        before_polls = int((self.before_window.get("window") or {}).get("event_polls") or -1)
        after_polls = int((self.after_window.get("window") or {}).get("event_polls") or -1)
        self.assertGreater(after_polls, before_polls,
                           "the window's own poll counter did not move across the wedging (%r -> %r): the "
                           "reason to read it from the window request is that it is a live reading"
                           % (before_polls, after_polls))

    def test_before_the_kill_the_ports_own_counters_said_one_was_running(self):
        self.assertTrue(self.probe["refused"], "a kill with a field it does not take was not refused: %s"
                        % fold(self.probe.get("text")))
        self.assertEqual(self.probe["exit_code"], 2, "that refusal is not the refusal exit code: %r"
                         % self.probe["exit_code"])
        self.assertTrue(self.still_wedged_after_the_probe,
                        "the refused kill killed the run-away script (a refusal = nothing was done)")
        queue = self.probe["queue"]
        self.assertGreaterEqual(int(queue["started"]) - int(queue["answers"]), 1,
                                "the port's own counters do not say a request was in flight: %r" % queue)
        self.assertGreaterEqual(int(queue["depth"]), 1,
                                "the port's own counters say the queue was empty while a request was "
                                "waiting behind the run-away script: %r" % queue)
        self.assertEqual(int(queue["waited_ms"]), 0,
                         "this answer waited for the window's thread: %r" % queue)
        self.assertEqual(int(queue["waited_polls"]), 0, "same (it bypasses the queue): %r" % queue)


    def test_the_kill_was_answered_while_the_window_thread_was_stuck(self):
        self.assertEqual(self.kill_proc.returncode, 0, "the kill did not report a kill: %s / %s"
                         % (fold(as_text(self.kill_proc.stderr)), fold(self.kill.get("text"))))
        self.assertFalse(self.kill["refused"], "the kill itself was refused: %s" % self.kill["refusal"])
        self.assertIs(self.kill["ok"], True, "ok has to be true when this answer's own verdict is yes: %r"
                      % self.kill["ok"])
        queue = self.kill["queue"]
        self.assertEqual(int(queue["waited_ms"]), 0, "the kill waited for the queue: %r" % queue)
        self.assertEqual(int(queue["waited_polls"]), 0, "same (it bypasses the queue): %r" % queue)
        self.assertGreaterEqual(int(queue["control_answers"]), 1,
                                "the wire thread did not answer a control-class request itself (the refused "
                                "kill that went out before this one): %r" % queue)

    def test_the_answer_names_the_request_it_killed_and_how_long_it_ran(self):
        problems = victim_problems(self.kill, min_running_ms=self.RUNNING_FLOOR_MS)
        self.assertEqual(problems, [], "%s" % problems)
        killed = self.kill["control"]["killed"]
        self.assertEqual(killed["op"], "run_script", "the kill names the wrong request: %r" % (killed,))
        self.assertIn("run_script", self.kill["text"],
                      "the sentence itself does not name that request: %s" % self.kill["text"])

    def test_the_kill_was_assembled_without_reading_this_session(self):
        problems = control_class_problems(self.kill)
        self.assertEqual(problems, [], "%s" % problems)
        self.assertIn("control", self.kill)
        # kill 那一封里 running 是 null：那一格取在处理之后，它刚把在跑的那条清掉了。
        self.assertIsNone(self.kill["control"]["running"],
                          "the kill's own answer still names something as running: %r" % self.kill["control"])


    def test_the_run_away_script_ended_with_a_traceback(self):
        self.assertIsNotNone(self.spun, "the run-away script never came back at all")
        self.assertEqual(self.spun["exit_code"], 1,
                         "a script that was interrupted is 'ran, judged no': %r" % self.spun["exit_code"])
        self.assertFalse(self.spun["refused"], "the interrupt is not a refusal: %s" % self.spun["refusal"])
        self.assertIn("KeyboardInterrupt", self.spun["traceback"] or "",
                      "the killed script did not end in a traceback: %s" % fold(self.spun["text"]))

    def test_every_queued_request_got_its_own_named_refusal(self):
        self.assertIsNotNone(self.waiting,
                             "the request that was waiting behind the run-away script never got an answer")
        self.assertTrue(self.waiting["refused"], "it was not refused: %s" % fold(self.waiting["text"]))
        self.assertEqual(self.waiting["exit_code"], 2, "that refusal is not the refusal exit code: %r"
                         % self.waiting["exit_code"])
        for needle in ("kill", "nothing was done"):
            self.assertIn(needle, self.waiting["refusal"],
                          "the refusal does not say what happened to it: %s" % self.waiting["refusal"])
        self.assertGreater(int(self.waiting["queue"]["waited_ms"]), 0,
                           "it does not report having waited in the queue (it did): %r"
                           % self.waiting["queue"])
        self.assertGreaterEqual(int(self.kill["control"]["cleared"]), 1,
                                "the kill did not clear the request that was waiting behind it: %r"
                                % self.kill["control"])

    def test_the_window_answers_another_command_afterwards(self):
        answer = self.call(["py", "1 + 1\n"])[0]
        self.assertEqual(answer.returncode, 0, "the window is not answering again after the kill: %s"
                         % fold(as_text(answer.stderr)))


    def test_killing_nothing_is_a_judged_no_that_says_so(self):
        self.assertEqual(self.nothing_proc.returncode, 1,
                         "a kill with nothing running is 'ran, verdict no' => 1 (got %r); stdout: %s"
                         % (self.nothing_proc.returncode, fold(as_text(self.nothing_proc.stdout))))
        self.assertNotEqual(self.nothing_proc.returncode, 0,
                            "a kill with nothing running came back as a successful read")
        self.assertEqual(self.nothing["exit_code"], 1,
                         "the answer's exit_code is not the judged-no one: %r" % self.nothing["exit_code"])
        self.assertFalse(self.nothing["refused"], "nothing running is not a refusal: %s"
                         % self.nothing["refusal"])
        self.assertIs(self.nothing["ok"], False, "ok has to be false: %r" % self.nothing["ok"])
        self.assertIsNone(self.nothing["control"]["killed"],
                          "a kill with nothing running names a victim: %r" % self.nothing["control"])
        text = str(self.nothing["text"] or "")
        self.assertIn("nothing was running", text,
                      "the answer does not say nothing was running: %s" % fold(text))
        self.assertNotEqual(text, self.kill["text"],
                            "the 'nothing was running' answer and the 'it killed one' answer are the same "
                            "sentence => the caller cannot tell the two apart")


    def test_the_wrapper_stayed_transparent_on_the_real_port(self):
        for label, proc, answer in (
                ("the status before", self.before_proc, self.before_answer),
                ("the window reading before", self.before_window_proc, self.before_window_answer),
                ("the status while one was in flight", self.inflight_proc, self.inflight_answer),
                ("the status while the window was wedged", self.wedged_proc, self.wedged_answer),
                ("the window reading after", self.after_window_proc, self.after_window_answer),
                ("the refused kill", self.probe_proc, self.probe_answer),
                ("the kill", self.kill_proc, self.kill_answer),
                ("the run-away script's own answer", self.spin_proc, self.spin_result.get("answer")),
                ("the answer the waiting request got", self.waiting_proc, self.waiting_result.get("answer")),
                ("the status after", self.after_proc, self.after_answer),
                ("the kill with nothing running", self.nothing_proc, self.nothing_answer)):
            with self.subTest(call=label):
                problems = transparency_problems(proc, answer)
                self.assertEqual(problems, [], "%s: %s" % (label, problems))

    def test_the_one_command_put_exactly_one_field_on_the_real_wire_too(self):
        self.assertEqual(self.kill_request, request_bytes({"op": "kill"}) + NUL,
                         "mmdm-mcp kill did not put exactly one {\"op\":\"kill\"} request on the real port: %r"
                         % (self.kill_request,))
        self.assertEqual(self.nothing_request, request_bytes({"op": "kill"}) + NUL,
                         "the second kill put something else on the wire: %r" % (self.nothing_request,))


if __name__ == "__main__":
    unittest.main()
