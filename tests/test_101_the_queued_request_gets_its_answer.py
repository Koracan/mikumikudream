#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""削过（票 12）：删掉的是只判「长任务真的跑过并占住窗口」那一条前提（另外两条各判它自己那格读数）。重新立：那件前提不再由读数的两格给出。

削过（这一批）：包装程序那一侧的动词换成 run、读数改成五格；端口那一份答案里再没有队列计数那一块，
所以「它自己报出 waited_ms 大于那条两分钟常数」这一格读数没有了。同一件事仍然由行为判：那条请求插在
一段跑得比那条常数更久的活后面，它自己的答案照样回到终端上 —— 半关的客户端会在这条线上把答案丢在
传输里。"""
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
    ask_the_wire,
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


# 探活的那一条：什么也不跑，由端口线程当场答出来（它不是 kill，所以不动任何东西）
PROBE = {"type": "no_such_request_type"}


def the_host_answers(port):
    answer = ask_the_wire(port.port, PROBE)
    return PROBE["type"] in str(answer.get("message"))


def wait_for_the_marker(path, what, attempts=2000000):
    for _ in range(attempts):
        if os.path.exists(path):
            return
    raise AssertionError("%s: the premise was not met (%s never appeared, so the long request never started)"
                         % (what, path))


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

    # 这一段活要比环境拆掉半关空闲连接的那个常数（两分钟）更久：插在它后面的那条请求于是真的跨过了
    # 那条线，而它自己的答案照样回到终端上。
    SPIN_SECONDS = 220.0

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
                cls.long_result["proc"] = wrapper_call(["run", "--json", "-"], cls.data,
                                                       stdin=code.encode("utf-8"))
            except Exception as exc:      # noqa: BLE001
                cls.long_result["error"] = "%r" % (exc,)

        cls.long_thread = threading.Thread(target=run_long, daemon=True)
        cls.long_thread.start()
        # 前提：那一段活真的进了循环（它自己落的盘上标记），而宿主照旧答得出东西 —— 所以插在它后面的
        # 那一条是真的排在一条正在跑的活后面，不是排在一条已经答完的活后面。
        wait_for_the_marker(MARKER, "the long request")
        cls.long_answered = wait_for_a_reading(
            lambda: the_host_answers(cls.port), lambda answering: answering,
            what="the host to answer the wire while the long request is running")

        cls.queued_proc = wrapper_call(["run", "--json", "result = 1 + 1\n"], cls.data)

        cls.long_thread.join()
        cls.long_proc = cls.long_result.get("proc")
        if cls.long_proc is None or cls.long_proc.returncode != 0:
            raise AssertionError("the long request ahead of the queued one never came back with its own"
                                 " answer (rc=%r): %s"
                                 % (None if cls.long_proc is None else cls.long_proc.returncode,
                                    cls.long_result.get("error") or
                                    ("" if cls.long_proc is None else fold(as_text(cls.long_proc.stderr)))))
        print("[t101][READING] %s" % cls.reading_text())

    @classmethod
    def tearDownClass(cls):
        cls.port.close()


    @classmethod
    def reading_text(cls):
        parts = ["the host answered the wire while the long one was still running: %r"
                 % (cls.long_answered,)]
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
            parts.append("%s: status=%r result=%r message=%r"
                         % (label, answer.get("status"), answer.get("result"), answer.get("message")))
        return "; ".join(parts)


    def answer_of(self, label, proc):
        self.assertIsNotNone(proc, "the %s never came back at all" % label)
        body = as_text(proc.stdout)
        self.assertTrue(body.strip(),
                        "the %s got no answer at all (the wrapper exited %r and said: %s)"
                        % (label, proc.returncode, fold(as_text(proc.stderr))))
        return parse_json(body)


    def test_the_queued_request_got_its_answer(self):
        answer = self.answer_of("request that queued behind the long one", self.queued_proc)
        self.assertEqual(self.queued_proc.returncode, 0,
                         "the queued request did not come back with its own judgement (rc=%r): %s"
                         % (self.queued_proc.returncode, fold(as_text(self.queued_proc.stderr))))
        self.assertEqual(answer.get("status"), "ok",
                         "the queued request did not come back as its own successful run (status=%r,"
                         " message=%r): %s"
                         % (answer.get("status"), answer.get("message"),
                            fold(as_text(self.queued_proc.stdout))))
        self.assertEqual(answer.get("message"), "",
                         "a successful run carries a message: %r" % answer.get("message"))
        self.assertEqual(answer.get("result"), 2,
                         "that answer does not carry the result of the request that went out while the"
                         " long one was running (result=%r): %s"
                         % (answer.get("result"), fold(as_text(self.queued_proc.stdout))))


if __name__ == "__main__":
    unittest.main()
