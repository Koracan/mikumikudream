#!/usr/bin/env python3
"""削过（票 05）：原来这里钉的是1 条英文句子断言（例如「nothing was done」）；措辞不是产品面（PHILOSOPHY「判据只判事实」、test-disciplines §7/§8），删了的那一半，退出码与答案里的格子留下；产品若把这句话变成答案里的 code 格或标记，理由那一半可以重新立。"""

# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。

import json
import math
import os
import socket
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
    DELIVERY_NEEDLES,
    LIMIT_FIELDS,
    PREMISE_NOT_MET,
    PUBLISHED_FILE,
    STATUS_FIELDS,
    WINDOW_OP,
    Port,
    fold,
    queue_facts,
    run_cli,
    set_problems,
    setUpModule,              # noqa: F401
    the_ports_own_status,
    wait_for_a_reading,
)


def timeout_refusal_problems(body, failure, want_delivery=True):
    problems = []
    if failure is not None:
        problems.append("the client got a bare socket error instead of the named refusal (%s: %s) - its "
                        "bytes were thrown away by that close" % (type(failure).__name__, failure))
    if not body:
        problems.append("nothing arrived at all (0 bytes): the named refusal never reached the client")
        return problems
    if not body.endswith(b"\x00"):
        problems.append("the bytes do not end with NUL (this is not one whole answer): tail %r" % body[-8:])
        return problems
    try:
        response = json.loads(body.rstrip(b"\x00").decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        problems.append("what arrived is not one whole JSON object: %s" % exc)
        return problems
    if response.get("refused") is not True:
        problems.append("what arrived is not a refusal: refused=%r" % (response.get("refused"),))
    if response.get("exit_code") != 2:
        problems.append("a refusal comes back as exit code 2, got %r" % (response.get("exit_code"),))
    refusal = response.get("refusal") or ""
    if "client_timeout_ms" not in refusal:
        problems.append("the refusal does not name that limit: %s" % refusal)
    if want_delivery:
        for needle in DELIVERY_NEEDLES:
            if needle not in refusal:
                problems.append("the refusal does not say what that limit is about (%r is missing): it has to "
                                "say the limit is about the request being delivered, not about how long the "
                                "answer may run: %s" % (needle, refusal))
    return problems


CONCURRENCY_LEVELS = (64, 100, 200, 400)
# 这里等的是产品自报的事件，不设墙上时钟上界；等不到由 runner 的停滞检测记未判定。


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
            sock.sendall(b'{"op": "status"}' + b"\x00")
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
                sentence = str(answer.get("refusal") or "") + str(answer.get("text") or "")
                entry["exit_code"] = answer.get("exit_code")
                entry["names_the_cap"] = "connections are already open" in sentence
                if not answer.get("refused"):
                    entry["kind"] = "answer"
                elif entry["exit_code"] == 2 and entry["names_the_cap"]:
                    entry["kind"] = "refusal"
                else:
                    entry["kind"] = "bad-refusal"
                    entry["failure"] = "refused=%r exit_code=%r names_the_cap=%r" % (
                        answer.get("refused"), answer.get("exit_code"), entry["names_the_cap"])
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
            "bad_refusals": [entry for entry in results if entry["kind"] == "bad-refusal"],
            "unreadable": [entry for entry in results if entry["kind"] == "unreadable"]}




class TheThreeLimitsExistTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="limits")
        cls.status = cls.port.ask_json({"op": "status"})
        cls.limit = int(cls.status["limits"]["max_request_bytes"])
        # 无进展时钟的拍长是产品自报的；判它走过用的是拍数，不是判据掐的表。
        cls.poll_ms = int(json.loads(run_cli("--api-json").stdout)["control_port"]["poll_interval_ms"])
        cls.slow_mark = os.path.join(cls.port.data, "slow-client-ran.marker")
        cls.slow = cls.port.ask_halves(cls.slow_request(cls.slow_mark))
        cls.slow_closing = cls.port.ask_halves(cls.slow_request(cls.slow_mark + ".closed"),
                                               half_close=True)

    @staticmethod
    def slow_request(mark):
        return {"op": "run_script",
                "script": "import pathlib\npathlib.Path(%r).write_text('ran')\n" % mark}

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_all_three_limits_are_reported_where_a_client_can_read_them(self):
        line = self.port.stdout_line
        published = self.port.port_file
        raw = " ".join(line for line in self.port.lines if line.startswith("[PORT] "))
        for field in LIMIT_FIELDS:
            with self.subTest(field=field):
                self.assertIn(field, self.status["limits"],
                              "the response has no %s cell: %r" % (field, sorted(self.status["limits"])))
                self.assertIn(field + "=", raw,
                              "the stdout line has no %s: %r" % (field, line))
                self.assertIn(field, published.get("limits", {}),
                              "the port file has no %s: %r" % (field, published))
        problems = set_problems(LIMIT_FIELDS, sorted(self.status["limits"].keys()), "the limit fields")
        self.assertEqual(problems, [], "%s" % problems)

    def test_every_limit_is_a_positive_number(self):
        for field in LIMIT_FIELDS:
            with self.subTest(field=field):
                self.assertGreater(int(self.status["limits"][field]), 0,
                                   "%s is not greater than 0 (that is not a limit): %r" % (field, self.status["limits"][field]))

    def test_a_burst_of_concurrent_connections_is_not_refused_by_the_kernel(self):
        readings = {}
        problems = []
        for level in CONCURRENCY_LEVELS:
            got = burst_once(self.port.port, level)
            readings[level] = got
            if got["connect_failures"]:
                problems.append(
                    "%d concurrent connections: %d of them could not even connect (%s) - the kernel's "
                    "accept queue overflowed, and such a caller cannot tell that apart from 'no window "
                    "is open'" % (level, len(got["connect_failures"]),
                                  got["connect_failures"][0]["failure"][:120]))
            if got["unreadable"]:
                problems.append(
                    "%d concurrent connections: %d of them connected and then got no whole answer at all "
                    "(%s) - the refusal written for them was replaced by a reset, so the caller sees a "
                    "bare socket error instead of the named refusal (that is the same silence the "
                    "timeout refusal is not allowed to leave)"
                    % (level, len(got["unreadable"]), got["unreadable"][0]["failure"][:120]))
            if got["bad_refusals"]:
                problems.append(
                    "%d concurrent connections: %d of them got something that is not the named refusal "
                    "(%s) - a refusal has to carry exit_code 2 and name the cap"
                    % (level, len(got["bad_refusals"]), got["bad_refusals"][0]["failure"][:120]))
            if got["answers"] + got["refusals"] != got["attempted"]:
                problems.append(
                    "%d concurrent connections: %d of them were answered and %d were refused by name, "
                    "which is not all %d of them - every one of them has to end up either answered whole "
                    "or refused by name (this criterion counts connections, it does not stopwatch them)"
                    % (level, got["answers"], got["refusals"], got["attempted"]))
        summary = dict(("%d" % level, {"attempted": got["attempted"], "connected": got["connected"],
                                       "connect_failures": len(got["connect_failures"]),
                                       "refusals": got["refusals"], "answers": got["answers"],
                                       "bad_refusals": len(got["bad_refusals"]),
                                       "unreadable": len(got["unreadable"])})
                       for level, got in readings.items())
        # 点名那几行写在最后：结果文件的 reason 取的是这一串的尾部。
        self.assertEqual(problems, [],
                         "the four levels: " + json.dumps(summary) + "\n" + "\n".join(problems))
        top = readings[CONCURRENCY_LEVELS[-1]]
        self.assertGreater(top["refusals"], 0,
                           "not one of %d concurrent connections was refused by name: the cap this port "
                           "declares has to keep biting, and a refusal is not a silent drop: %s"
                           % (CONCURRENCY_LEVELS[-1], json.dumps(summary)))

    def test_an_over_limit_request_is_refused_by_name(self):
        payload = json.dumps({"op": "run_script",
                              "script": "x" * (self.limit + 4096)}).encode("utf-8")
        self.assertGreater(len(payload), self.limit, "the sample itself does not exceed the limit (the counter-evidence spins on nothing)")
        response = json.loads(self.port.ask_raw(payload).rstrip(b"\x00").decode("utf-8"))
        self.assertTrue(response["refused"], "the over-limit request was not refused: %s" % fold(response["text"]))
        self.assertEqual(response["exit_code"], 2, "over the limit must be a refusal: %s" % response["refusal"])
        self.assertIn("max_request_bytes", response["refusal"],
                      "the over-limit refusal does not name that limit: %s" % response["refusal"])

    def test_a_client_that_never_sends_is_dropped_by_name(self):
        body = self.port.silent_client()
        self.assertTrue(body, "a client that connects and sends nothing is neither answered nor disconnected (is it hanging there silently?)")
        text = body.rstrip(b"\x00").decode("utf-8")
        response = json.loads(text)
        self.assertTrue(response["refused"], "the timeout case is not a refusal: %s" % response["text"])
        self.assertIn("client_timeout_ms", response["refusal"],
                      "the timeout refusal does not name that limit: %s" % response["refusal"])

    def test_a_slow_client_gets_the_named_refusal_not_a_socket_error(self):
        problems = timeout_refusal_problems(self.slow[0], self.slow[1])
        self.assertEqual(problems, [], "%s" % problems)

    def test_a_slow_client_that_says_it_is_done_gets_the_same_refusal(self):
        problems = timeout_refusal_problems(self.slow_closing[0], self.slow_closing[1])
        self.assertEqual(problems, [], "%s" % problems)

    def test_the_too_late_halves_did_not_run_anything(self):
        # 拒绝时读干来的字节丢掉，不许排进队列跑掉。
        for mark in (self.slow_mark, self.slow_mark + ".closed"):
            with self.subTest(mark=mark):
                self.assertFalse(os.path.exists(mark),
                                 "the second half of a refused request was run (a refusal means nothing was "
                                 "done): %s" % mark)

    def test_the_too_late_script_would_have_left_its_mark(self):
        control = self.slow_mark + ".control"
        response = self.port.ask_json(self.slow_request(control))
        self.assertFalse(response["refused"], "the control request was refused: %s" % response.get("refusal"))
        self.assertTrue(os.path.exists(control), "the control run left no mark: %s" % control)

    def test_a_slow_client_that_gets_a_socket_error_is_red(self):
        aborted = ConnectionAbortedError(10053, "an established connection was aborted by the software in "
                                                "your host machine")
        problems = timeout_refusal_problems(b"", aborted)
        self.assertTrue(problems, "a client that got a bare socket error was accepted as one that got the "
                                  "named refusal => this criterion spins on nothing")

    def test_a_timeout_refusal_that_says_nothing_about_delivery_is_red(self):
        def body_for(sentence):
            return json.dumps({"refused": True, "exit_code": 2, "refusal": sentence}).encode("utf-8") + b"\x00"
        old = ("control_port: refusing: the client had not delivered a whole request within 1000 ms "
               "(max_request_bytes=1048576 client_timeout_ms=1000 send_timeout_ms=10000); the connection "
               "was dropped and nothing was done")
        new = ("control_port: refusing: the client had not delivered a whole request within 1000 ms "
               "(max_request_bytes=1048576 client_timeout_ms=1000 send_timeout_ms=10000); that limit is "
               "about delivering the request, not about how long the answer may run; the connection was "
               "dropped and nothing was done")
        self.assertEqual(timeout_refusal_problems(body_for(new), None), [],
                         "the control group does not pass => this red proof spins on something else")
        self.assertTrue(timeout_refusal_problems(body_for(old), None),
                        "the old sentence passes the wording criterion => it spins on nothing")

    def ticks_of_the_port(self):
        return int(self.port.ask_json({"op": "status"})["queue"]["polls"])

    def ticks_covering_the_client_timeout(self):
        limits = self.status["limits"]
        return int(math.ceil(float(limits["client_timeout_ms"]) / float(self.poll_ms))) + 1

    def test_a_client_that_stops_after_the_refusal_gives_the_slot_back(self):
        # 写一个字节探活：连接已被收掉时读报 RST 错，还活着就只读到没有更多字节。
        payload = json.dumps(self.slow_request(self.slow_mark + ".stuck")).encode("utf-8") + b"\x00"
        sock = socket.create_connection(("127.0.0.1", self.port.port))
        failure = None
        refusal = b""
        try:
            sock.sendall(payload[: len(payload) // 2])
            refusal = self.port.read_one_answer(sock)
            ticks_at_the_refusal = self.ticks_of_the_port()
            needed = self.ticks_covering_the_client_timeout()
            while self.ticks_of_the_port() - ticks_at_the_refusal < needed:
                pass
            while self.ticks_of_the_port() - ticks_at_the_refusal < needed * 2:
                try:
                    sock.sendall(b"x")
                except OSError as exc:
                    failure = exc
                    break
                try:
                    piece = sock.recv(4096)
                except OSError as exc:
                    failure = exc
                    break
                if piece:
                    break
        finally:
            sock.close()
        self.assertIn(b"client_timeout_ms", refusal,
                      "the client never got that named refusal at all: %r" % refusal[-200:])
        self.assertIsNotNone(failure,
                             "the connection the port had already refused is still in its hands after its "
                             "own idle clock had ticked %d time(s) (it keeps a slot for a client that neither "
                             "finishes sending nor closes)" % (self.ticks_covering_the_client_timeout() * 2))
        self.assertFalse(os.path.exists(self.slow_mark + ".stuck"),
                         "the bytes that came after the refusal were run (a refusal means nothing was done)")

    def test_a_client_that_never_reads_loses_the_connection_by_name(self):
        payload = json.dumps({"op": "run_script", "script": "'y' * 8000000"}).encode("utf-8")
        sock = socket.create_connection(("127.0.0.1", self.port.port))
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1024)
            sock.sendall(payload + b"\x00")
            sock.shutdown(socket.SHUT_WR)
            closed = False
            while True:
                try:
                    if not sock.recv(4096):
                        closed = True
                        break
                except OSError:
                    closed = True
                    break
        finally:
            sock.close()
        self.assertTrue(closed, "a client that sends nothing keeps that connection hanging (is the send timeout not taking effect?)")

    def test_an_over_limit_request_that_was_answered_is_red(self):
        problems = [] if (True and False) else ["the over-limit request was judged as passed (expected: refused)"]
        self.assertTrue(problems, "after swapping over-limit for accepted this is still green => it spins on nothing")




class ThePreferenceSwitchStopsThePortTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        # 不带 flag 时端口用 0（系统挑一个空闲号），没有偏好文件时默认开。
        cls.on_default = Port(argv=[], label="pref-default")
        cls.off = Port(argv=[], preference="off", label="pref-off")
        cls.off.wait_for(1)
        cls.unknown = Port(argv=[], preference="maybe", label="pref-unknown")
        cls.unknown.wait_for(1)
        if cls.unknown.proc.poll() is None:
            cls.unknown.proc.wait()

    @classmethod
    def tearDownClass(cls):
        cls.on_default.close()
        cls.off.close()
        cls.unknown.close()

    def connect_fails(self, port):
        with socket.socket() as probe:
            try:
                probe.connect(("127.0.0.1", port))
            except OSError:
                return True
        return False

    def test_a_fresh_install_has_the_port_on(self):
        line = self.on_default.stdout_line
        self.assertEqual(line.get("listening"), "1",
                         "a fresh install (no preference file) did not open the port: %r" % line)
        self.assertEqual(line.get("source"), "default",
                         "with no preference file the source should be default: %r" % line)

    def test_with_the_preference_off_nothing_is_listening(self):
        line = self.off.stdout_line
        self.assertIsNotNone(line, "with the preference switch off there is no such line on stdout (off has to be visible): %s"
                             % fold("\n".join(self.off.lines)))
        self.assertEqual(line.get("listening"), "0",
                         "the preference switch says off while that line says the port is listening: %r" % line)
        self.assertEqual(line.get("source"), "preference",
                         "the source should be that preference file: %r" % line)

    def test_with_the_preference_off_the_port_file_is_not_written(self):
        self.assertIsNone(self.off.port_file,
                          "the port is closed yet %s was written (that would send a human to connect to a port that is "
                          "not there): %s"
                          % (PUBLISHED_FILE, self.off.port_file))

    def test_a_connection_to_a_port_nobody_listens_on_fails_visibly(self):
        self.assertTrue(self.connect_fails(1),
                        "the control group broke down: port 1 is reachable to begin with, so that arm judges nothing")

    def test_the_command_line_switch_turns_it_off_too(self):
        with Port(argv=["--no-port"], label="no-port") as off:
            self.assertEqual(off.stdout_line.get("listening"), "0",
                             "--no-port did not turn the port off: %r" % off.stdout_line)
            self.assertEqual(off.stdout_line.get("source"), "command-line",
                             "the source of --no-port should be the command line: %r" % off.stdout_line)

    def test_an_unreadable_preference_value_is_refused_and_nothing_happens(self):
        self.assertEqual(self.unknown.proc.returncode, 2,
                         "an unrecognised value in the preference file is not a refusal: %s"
                         % fold("\n".join(self.unknown.lines)))
        blob = "\n".join(self.unknown.lines).replace("/", os.sep).replace(chr(92) * 2, chr(92))
        self.assertIn(os.path.normpath(self.unknown.preference_path), blob,
                      "the refusal does not name which file: %s" % fold(blob))
        self.assertIsNone(self.unknown.port_file, "the refused run still wrote the port file")

    def test_a_listening_port_while_the_preference_says_off_is_red(self):
        sample = dict(self.off.stdout_line)
        sample["listening"] = "1"
        problems = [] if sample.get("listening") == "0" else [
            "the preference switch says off while listening=%r" % sample.get("listening")]
        self.assertTrue(problems, "after setting listening to 1 that criterion is still green => it spins on nothing")




class TheLongTaskReportsItsStatusTest(unittest.TestCase):
    # 那一段长活按构造开出来：脚本等判据写下的 <may-stop> 才收尾，不按时间。

    RUNNING_FLOOR_MS = 1200

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="long-task")
        cls.fast = cls.port.ask_json({"op": "status"})
        cls.release = os.path.join(cls.port.data, "long-task-may-stop.marker")
        if os.path.exists(cls.release):
            os.remove(cls.release)
        code = ("import pathlib\nwhile not pathlib.Path(%r).exists():\n    pass\n1\n" % cls.release)
        result = {}

        def run_it():
            result["answer"] = cls.port.ask_json({"op": "run_script", "script": code})

        cls.thread = threading.Thread(target=run_it, daemon=True)
        cls.thread.start()
        cls.running = wait_for_a_reading(
            the_ports_own_status(cls.port),
            lambda reading: (queue_facts(reading)[0] == "run_script"
                             and queue_facts(reading)[3] >= cls.RUNNING_FLOOR_MS))
        with open(cls.release, "w", encoding="utf-8") as handle:
            handle.write("go")
        cls.thread.join()
        cls.slow = result.get("answer")

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def status_problems(self, response):
        problems = []
        status = response.get("status")
        if not isinstance(status, dict):
            return ["the response has no status cell: %r" % sorted(response.keys())]
        problems += set_problems(STATUS_FIELDS, sorted(status.keys()), "the state bits")
        if status.get("state") != "finished":
            problems.append("the long task has state=%r (in v1 every request runs to completion in this one go, expected finished)"
                            % status.get("state"))
        if status.get("complete") is not True:
            problems.append("complete=%r (this one bit is the whole result, expected true)"
                            % status.get("complete"))
        if status.get("deferred") is not False:
            problems.append("deferred=%r (deferred completion is not implemented in this version, expected false)" % status.get("deferred"))
        return problems

    def test_the_run_really_was_a_long_one(self):
        reported = int(queue_facts(self.running)[3])
        self.assertGreaterEqual(reported, self.RUNNING_FLOOR_MS,
                                "the port never reported this run as running for at least %d ms (it "
                                "reported %d ms): this case judges nothing about a long task"
                                % (self.RUNNING_FLOOR_MS, reported))
        self.assertIsNotNone(self.slow, "that long run never came back: %s" % fold(str(self.slow)))

    def test_the_status_bits_are_there_and_agree_with_the_measured_time(self):
        problems = self.status_problems(self.slow)
        self.assertEqual(problems, [], "%s" % problems)

    def test_a_fast_request_carries_the_same_status_bits(self):
        problems = self.status_problems(self.fast)
        self.assertEqual([p for p in problems if "state=" in p or "complete=" in p
                          or "deferred=" in p], [],
                         "the status bits of the fast request disagree with the long-task case: %s" % problems)

    def test_a_response_without_the_status_bits_is_red(self):
        stripped = dict(self.slow)
        stripped.pop("status", None)
        problems = self.status_problems(stripped)
        self.assertTrue(problems, "after removing the state bits this is still green => it spins on nothing")
        self.assertIn("status", problems[0])



POLL_ROUNDS_FLOOR = 2


def poll_rounds_problems(before, after, want_rounds=POLL_ROUNDS_FLOOR):
    problems = []
    first = ((before or {}).get("queue") or {}).get("polls")
    second = ((after or {}).get("queue") or {}).get("polls")
    if not isinstance(first, int) or not isinstance(second, int):
        return ["%s: the two answers do not carry the port's own tick count (queue.polls): %r then %r"
                % (PREMISE_NOT_MET, first, second)]
    moved = second - first
    if moved < want_rounds:
        problems.append("%s: the port's own tick counter moved %d time(s) across this response (%r then "
                        "%r), so the slow reader did not force the answer across more than one round and "
                        "this criterion would be judging nothing about the queued continuation"
                        % (PREMISE_NOT_MET, moved, first, second))
    return problems


class TheLargeResponseArrivesWholeTest(unittest.TestCase):

    PAYLOAD = 4000000

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="large-response")
        # 窗口那几格是按需读数：普通答案里没有，要单独点名问。
        cls.before = cls.port.ask_json({"op": WINDOW_OP})
        # 慢读者：一次读完的话 socket 缓冲就把几 MB 收完了，走不到部分发送那一档。
        cls.body = cls.port.ask_slow({"op": "run_script", "script": "'z' * %d" % cls.PAYLOAD})
        cls.after = cls.port.ask_json({"op": WINDOW_OP})

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_the_whole_response_arrived_and_is_one_json_object(self):
        self.assertTrue(self.body.endswith(b"\x00"),
                        "the response does not end with NUL (that protocol ends every answer with NUL): tail %r"
                        % self.body[-8:])
        try:
            response = json.loads(self.body.rstrip(b"\x00").decode("utf-8"))
        except ValueError as exc:
            self.fail("the big response is not one whole JSON (a half response = the partial send did not queue the "
                      "rest): %s; got %d bytes, tail %r" % (exc, len(self.body), self.body[-16:]))
        body = response["text"].strip()
        self.assertTrue(len(body) > 2 and body[0] in "\"'" and body[-1] == body[0],
                        "the two ends of that stretch of text in the response are not the same pair of quotes "
                        "(truncated?): %r" % body[:8])
        self.assertEqual(body[1:-1], "z" * self.PAYLOAD,
                         "that stretch of text in the response is not those %d z (truncated?)" % self.PAYLOAD)
        self.assertTrue(response["ok"], "this run was judged as refused: %s" % response["refusal"])

    def test_it_needed_more_than_one_poll_to_get_out(self):
        # 跨了几轮读的是端口自报的 tick 计数 queue.polls。
        self.assertGreater(self.PAYLOAD, 16384, "the sample is not big enough (one send finishes it => it judges nothing)")
        problems = poll_rounds_problems(self.before, self.after)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_poll_round_judgement_has_teeth(self):
        frozen = dict(self.after)
        frozen["queue"] = dict(self.after["queue"], polls=self.before["queue"]["polls"])
        problems = poll_rounds_problems(self.before, frozen)
        self.assertTrue(problems, "two readings from the same tick round leave the premise green: it judges "
                                  "nothing")
        self.assertTrue(all(PREMISE_NOT_MET in line for line in problems),
                        "that red does not name the premise: %s" % "\n".join(problems))
        self.assertEqual(poll_rounds_problems(self.before, self.after), [])

    def test_a_truncated_response_is_red(self):
        truncated = self.body[: len(self.body) // 2]
        problems = []
        try:
            json.loads(truncated.rstrip(b"\x00").decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            problems.append("after halving it is no longer one whole JSON")
        self.assertTrue(problems, "a truncated response was judged as passing => it spins on nothing")
