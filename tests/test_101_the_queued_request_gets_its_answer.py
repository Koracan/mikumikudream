#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json
import os
import shutil
import subprocess
import sys
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from windowless_host_support import PortOnAHostWithNoWindow   # noqa: E402
from control_port_support import (  # noqa: E402
    queue_facts,
    wait_for_a_reading,
)

import tmp_root

TMP = tmp_root.tmp_dir("t101-queued-request")
PACKAGE = os.path.join(TMP, "package")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
MARKER = os.path.join(TMP, "spinning.marker")
PORT_FILE_NAME = "control-port.json"
NUL = bytes([0])


def fold(text, limit=1400):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def as_text(value):
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    return value or ""


def parse_json(body):
    raw = body if isinstance(body, bytes) else as_text(body).encode("utf-8")
    return json.loads(raw.rstrip(NUL).decode("utf-8"))


def spin_code(marker, seconds):
    return ("import pathlib, time\n"
            "pathlib.Path(%r).write_text('spinning')\n"
            "t = time.time()\n"
            "while time.time() - t < %r:\n"
            "    pass\n" % (marker, seconds))


def stage_package():
    if os.path.isdir(PACKAGE):
        shutil.rmtree(PACKAGE)
    os.makedirs(os.path.join(PACKAGE, "mcp"))
    shutil.copyfile(CLI, os.path.join(PACKAGE, "mmdm.exe"))
    for name in ("mmdm-mcp", "mmdm-mcp.ps1", "mmdm-mcp.py"):
        shutil.copyfile(os.path.join(ROOT, "mcp", name), os.path.join(PACKAGE, "mcp", name))
    return PACKAGE


def wrapper_call(argv, data, stdin=None):
    env = dict(os.environ)
    for name in list(env):
        if name.startswith("MMDM_") and name != "MMDM_DATA_DIR":
            env.pop(name, None)
    env["MMDM_DATA_DIR"] = data
    return subprocess.run([sys.executable, os.path.join(PACKAGE, "mcp", "mmdm-mcp.py")] + list(argv),
                          input=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
                          cwd=TMP)


def setUpModule():
    if os.path.isdir(TMP):
        shutil.rmtree(TMP)
    os.makedirs(TMP)
    stage_package()


class TheQueuedRequestGetsItsAnswerTest(unittest.TestCase):

    SPIN_SECONDS = 220.0
    # 端口自报的 queue.waited_ms 必须大于这个下界：120000 ms 就是环境拆掉半关空闲连接的那个常数
    WAITING_FLOOR_MS = 120000

    @classmethod
    def setUpClass(cls):
        cls.port = PortOnAHostWithNoWindow(label="mcp-t101")
        if cls.port.port is None:
            raise AssertionError("the host did not report a control port: %s"
                                 % fold("\n".join(cls.port.lines)))
        if cls.port.port_file is None:
            raise AssertionError("the host published no %s in %s: %s"
                                 % (PORT_FILE_NAME, cls.port.data, fold("\n".join(cls.port.lines))))
        cls.data = cls.port.data
        if os.path.isfile(MARKER):
            os.remove(MARKER)

        code = spin_code(MARKER, cls.SPIN_SECONDS)
        cls.long_result = {}

        def run_long():
            try:
                cls.long_result["proc"] = wrapper_call(["py", "-"], cls.data, stdin=code.encode("utf-8"))
            except Exception as exc:      # noqa: BLE001
                cls.long_result["error"] = "%r" % (exc,)

        cls.long_thread = threading.Thread(target=run_long, daemon=True)
        cls.long_thread.start()
        cls.long_running = wait_for_a_reading(
            lambda: cls.port.ask_json({"op": "status"}),
            lambda reading: queue_facts(reading)[0] == "run_script")

        cls.queued_proc = wrapper_call(["py", "1 + 1\n"], cls.data)

        cls.long_thread.join()
        cls.long_proc = cls.long_result.get("proc")
        print("[t101][READING] %s" % cls.reading_text())

    @classmethod
    def tearDownClass(cls):
        cls.port.close()


    @classmethod
    def reading_text(cls):
        parts = ["the port named the long one as running when the second request went out: %r"
                 % (queue_facts(cls.long_running)[0],)]
        for label, proc, seconds in (("the long request", cls.long_proc, None),
                                     ("the request queued behind it", cls.queued_proc, None)):
            if proc is None or not as_text(proc.stdout).strip():
                parts.append("%s: no answer at all (rc=%r, the wrapper said: %s)"
                             % (label, None if proc is None else proc.returncode,
                                "" if proc is None else fold(as_text(proc.stderr))))
                continue
            try:
                answer = parse_json(as_text(proc.stdout))
            except ValueError as exc:
                parts.append("%s: that answer is not one JSON object (%s)" % (label, exc))
                continue
            queue = answer.get("queue") if isinstance(answer.get("queue"), dict) else {}
            parts.append("%s: exit_code=%r waited_ms=%r"
                         % (label, answer.get("exit_code"), queue.get("waited_ms")))
        return "; ".join(parts)


    def answer_of(self, label, proc):
        self.assertIsNotNone(proc, "the %s never came back at all" % label)
        body = as_text(proc.stdout)
        self.assertTrue(body.strip(),
                        "the %s got no answer at all (the wrapper exited %r and said: %s)"
                        % (label, proc.returncode, fold(as_text(proc.stderr))))
        return parse_json(body)


    def test_the_long_task_really_ran_and_occupied_the_window(self):
        self.assertEqual(queue_facts(self.long_running)[0], "run_script",
                         "the port never named that long request as the one running, so nothing "
                         "occupied the window and this class judges nothing: %r" % (self.long_running,))
        self.assertNotIn("error", self.long_result, "the long call never came back: %s"
                         % self.long_result.get("error"))
        self.assertTrue(os.path.isfile(MARKER),
                        "the long script never reached its first line (%s is not on disk) => nothing "
                        "occupied the window and this class judges nothing: %s"
                        % (MARKER, self.long_result.get("error")))
        long_answer = self.answer_of("long request", self.long_proc)
        self.assertEqual(self.long_proc.returncode, 0,
                         "the long request itself did not get its answer (rc=%r): %s"
                         % (self.long_proc.returncode, fold(as_text(self.long_proc.stderr))))
        self.assertEqual(long_answer.get("exit_code"), 0,
                         "the long script did not run to the end: %s" % fold(long_answer.get("text")))
        self.assertFalse(long_answer.get("refused"),
                         "the long request was refused: %s" % long_answer.get("refusal"))


    def test_the_queued_request_got_its_answer(self):
        answer = self.answer_of("request that queued behind the long one", self.queued_proc)
        self.assertEqual(self.queued_proc.returncode, 0,
                         "the queued request did not come back with its own judgement (rc=%r): %s"
                         % (self.queued_proc.returncode, fold(as_text(self.queued_proc.stderr))))
        self.assertEqual(answer.get("exit_code"), 0,
                         "the queued request was not judged yes: %s" % fold(answer.get("text")))
        self.assertFalse(answer.get("refused"),
                         "the queued request was refused: %s" % answer.get("refusal"))
        self.assertEqual(answer.get("op"), "run_script",
                         "that answer belongs to another request: %r" % answer.get("op"))


    def test_its_answer_reports_waiting_longer_than_the_two_minute_constant(self):
        queued = self.answer_of("request that queued behind the long one", self.queued_proc)
        queue = queued.get("queue")
        self.assertIsInstance(queue, dict,
                              "that answer carries no queue block to read the waiting out of: %r"
                              % (queue,))
        waited = queue.get("waited_ms")
        self.assertIsInstance(waited, int, "queue.waited_ms is not a number: %r" % (waited,))
        self.assertGreater(waited, self.WAITING_FLOOR_MS,
                           "the request that queued behind the long one reports waited_ms=%r; it has to be "
                           "greater than %d. A client that half-closes is torn down at 120.0 s and loses "
                           "the answer, while the port runs to the end and writes it into a connection "
                           "nobody reads (ADR-0034); the wrapper exited %r and said: %s"
                           % (waited, self.WAITING_FLOOR_MS, self.queued_proc.returncode,
                              fold(as_text(self.queued_proc.stderr))))
        first = self.answer_of("long request", self.long_proc).get("queue")
        self.assertIsInstance(first, dict, "the long answer carries no queue block: %r" % (first,))
        self.assertEqual(int(queued["queue"]["started"]) - int(first["started"]), 1,
                         "the request that reports that wait is not the one that started right after "
                         "the long one (started %r vs %r), so this criterion cannot tell it from another"
                         % (queued["queue"].get("started"), first.get("started")))


if __name__ == "__main__":
    unittest.main()
