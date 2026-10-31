#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""kill：一条不带参数的请求，在宿主线程被卡住时照样答得出来。

这一份判两件事：包装程序把这条请求原样发出、把两个判定各自放到终端上（停掉了 => 0 与那一行 result；
没有东西在跑 => 1 与那一行 message），以及真窗口上被卡住的那一跑真的被停下来 —— 它自己那一侧收到
一封说清是被 kill 打断的 error。
"""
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

from test_92_control_port import Port             # noqa: E402

import tmp_root

TMP = tmp_root.tmp_dir("t99-mcp-kill")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
PORT_FILE_NAME = "control-port.json"
NUL = bytes([0])
VERB = "kill"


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


def a_result_body(body):
    """这一侧是不是什么都没有（"stdout 上没有半截 JSON"）：读不出来就是没有。"""
    try:
        parse_json(body)
    except (ValueError, UnicodeDecodeError):
        return False
    return True


def request_bytes(document):
    return json.dumps(document, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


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


def write_port_file(data_dir, port, pid="1", address="127.0.0.1"):
    config = os.path.join(data_dir, "config")
    os.makedirs(config, exist_ok=True)
    body = {"address": address, "port": port, "protocol": "mmdm.control/999", "pid": str(pid),
            "authentication": "none",
            "limits": {"max_request_bytes": 1048576, "client_timeout_ms": 1000, "send_timeout_ms": 10000}}
    _write_text(os.path.join(config, PORT_FILE_NAME), json.dumps(body) + "\n")
    return data_dir


def answer(status="ok", result=None, stdout="", stderr="", message=""):
    document = {"status": status, "result": {} if result is None else result, "stdout": stdout,
                "stderr": stderr, "message": message}
    return json.dumps(document, separators=(",", ":"), ensure_ascii=False).encode("utf-8") + NUL


class StubPort(object):

    def __init__(self, answers, on_request=None):
        self.answers = list(answers)
        self.on_request = on_request
        self.requests = []
        self._lock = threading.Lock()
        self._stop = False
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(8)
        self.port = self.sock.getsockname()[1]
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
            while NUL not in request:
                chunk = conn.recv(65536)
                if not chunk:
                    break
                request += chunk
            with self._lock:
                index = len(self.requests)
                self.requests.append(request)
                published = self.answers[min(index, len(self.answers) - 1)]
            if self.on_request is not None:
                self.on_request(request)
            conn.sendall(published)
        except OSError:
            pass
        finally:
            conn.close()


def setUpModule():
    if os.path.isdir(TMP):
        shutil.rmtree(TMP)
    os.makedirs(TMP)
    os.makedirs(os.path.join(TMP, "markers"), exist_ok=True)
    stage_package()


class TheKillRequestIsOneCommandTest(unittest.TestCase):

    def setUp(self):
        self.data = os.path.join(TMP, "stub", self._testMethodName)
        shutil.rmtree(self.data, ignore_errors=True)
        os.makedirs(self.data)

    def test_it_puts_one_request_on_the_wire_and_prints_that_answers_result(self):
        published = answer(result={})
        with StubPort([published]) as stub:
            write_port_file(self.data, stub.port)
            proc = wrapper_call([VERB], self.data)
            requests = list(stub.requests)
        self.assertEqual(requests, [request_bytes({"type": VERB}) + NUL],
                         "mmdm-mcp kill did not put exactly one {\"type\":\"kill\"} request on the wire:\n"
                         "  got      %r\n  expected %r"
                         % (requests, request_bytes({"type": VERB}) + NUL))
        self.assertEqual(proc.returncode, 0, "the killed-one verdict did not come back as 0: %s"
                         % fold(as_text(proc.stderr)))
        self.assertEqual(as_text(proc.stdout), "{}\n",
                         "a successful kill leaves that answer's result, which is the empty object: %r"
                         % proc.stdout)
        self.assertEqual(proc.stderr, b"", "a successful kill wrote to stderr: %r" % proc.stderr)

    def test_killing_nothing_is_an_error_that_says_so_on_stderr_only(self):
        message = "nothing was running to kill"
        with StubPort([answer(status="error", message=message)]) as stub:
            write_port_file(self.data, stub.port)
            proc = wrapper_call([VERB], self.data)
        self.assertEqual(proc.returncode, 1, "a kill with nothing running is a failed run (rc=1), got %r"
                         % proc.returncode)
        self.assertFalse(a_result_body(proc.stdout), "a failed kill left a JSON line on stdout: %r"
                         % proc.stdout)
        self.assertIn(message, as_text(proc.stderr),
                      "the one message line of that answer is not on stderr: %s" % fold(as_text(proc.stderr)))

    def test_the_whole_answer_is_what_json_prints(self):
        published = {"status": "error", "result": {}, "stdout": "", "stderr": "",
                     "message": "nothing was running to kill"}
        with StubPort([answer(**published)]) as stub:
            write_port_file(self.data, stub.port)
            proc = wrapper_call([VERB, "--json"], self.data)
        self.assertEqual(proc.returncode, 1, "the status decides the exit code: %r" % proc.returncode)
        self.assertEqual(parse_json(proc.stdout), published,
                         "--json did not print the whole answer: %r" % proc.stdout)
        self.assertEqual(proc.stderr, b"", "--json wrote something else to stderr: %r" % proc.stderr)

    def test_a_kill_with_an_argument_is_refused_here_and_sends_nothing(self):
        with StubPort([answer(result={})]) as stub:
            write_port_file(self.data, stub.port)
            for argv in ([VERB, "now"], [VERB, "--all"], [VERB, "{}"]):
                with self.subTest(argv=argv):
                    proc = wrapper_call(argv, self.data)
                    self.assertEqual(proc.returncode, 2, "%s is not a refusal (rc=%r): %s"
                                     % (argv, proc.returncode, fold(as_text(proc.stderr))))
                    self.assertEqual(proc.stdout, b"", "%s wrote to stdout while refusing" % argv)
                    text = as_text(proc.stderr)
                    self.assertIn("[FAIL]", text, fold(text))
                    self.assertIn(argv[0], text,
                                  "%r is refused without naming the verb it refused: %s" % (argv, fold(text)))
            self.assertEqual(stub.requests, [], "a refused kill still went on the wire: %r" % stub.requests)


class TheKillEndsTheWedgedRunTest(unittest.TestCase):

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
        if not os.path.isfile(os.path.join(cls.port.data, "config", PORT_FILE_NAME)):
            raise AssertionError("the window published no %s in %s" % (PORT_FILE_NAME, cls.port.data))

        cls.marker = os.path.join(TMP, "markers", "spinning.marker")
        _remove(cls.marker)
        cls.spin_code = ("import pathlib\n"
                         "pathlib.Path(%r).write_text('spinning')\n"
                         "while True:\n"
                         "    pass\n" % cls.marker)
        cls.result = {}

        def run_it():
            try:
                cls.result["proc"] = wrapper_call(["run", cls.spin_code], cls.port.data)
            except Exception as exc:      # noqa: BLE001
                cls.result["error"] = "%r" % (exc,)

        cls.thread = threading.Thread(target=run_it, daemon=True)
        cls.thread.start()
        cls.marker_appeared = _wait_for(cls.marker)
        cls.wedged_before_the_kill = cls.thread.is_alive()

        cls.kill_proc = wrapper_call(["kill", "--json"], cls.port.data)
        cls.kill = parse_json(cls.kill_proc.stdout)

        cls.thread.join()
        cls.spin_proc = cls.result.get("proc")

        cls.after_proc = wrapper_call(["run", "result = 1 + 1"], cls.port.data)
        cls.nothing_proc = wrapper_call(["kill"], cls.port.data)

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    def test_the_run_really_was_going_when_the_kill_went_out(self):
        self.assertTrue(self.marker_appeared,
                        "the run-away script never reached its first line (%s did not appear), so nothing was"
                        " wedged and this class judges nothing: %s"
                        % (self.marker, self.result.get("error")))
        self.assertTrue(self.wedged_before_the_kill,
                        "the run-away script had been answered before the kill went out (this class judges"
                        " nothing)")

    def test_the_kill_is_answered_and_says_it_stopped_that_run(self):
        self.assertEqual(self.kill_proc.returncode, 0, "the kill did not report a kill: %s / %s"
                         % (fold(as_text(self.kill_proc.stderr)), fold(as_text(self.kill_proc.stdout))))
        self.assertEqual(self.kill["status"], "ok", "the kill answer is not ok: %s"
                         % fold(as_text(self.kill_proc.stdout)))
        self.assertTrue(str(self.kill.get("message") or "").strip(),
                        "the kill answer says nothing about what it stopped: %s"
                        % fold(as_text(self.kill_proc.stdout)))
        self.assertEqual(self.kill_proc.stderr, b"", "a successful kill wrote to stderr: %r"
                         % self.kill_proc.stderr)

    def test_the_stopped_run_comes_back_as_an_error_that_names_the_kill(self):
        self.assertIsNotNone(self.spin_proc, "the run-away script's own call never came back: %s"
                             % self.result.get("error"))
        self.assertEqual(self.spin_proc.returncode, 1,
                         "the stopped run did not come back as a failed run (rc=%r): %s"
                         % (self.spin_proc.returncode, fold(as_text(self.spin_proc.stderr))))
        self.assertFalse(a_result_body(self.spin_proc.stdout),
                         "the stopped run left a JSON line on stdout: %r" % self.spin_proc.stdout)
        text = as_text(self.spin_proc.stderr)
        self.assertTrue(text.strip(), "the stopped run's stderr is empty: nothing says what happened")
        self.assertIn("kill", text,
                      "the stopped run's own error does not name the kill that ended it: %s" % fold(text))

    def test_the_host_answers_another_run_afterwards(self):
        self.assertEqual(self.after_proc.returncode, 0, "the host is not answering again after the kill: %s"
                         % fold(as_text(self.after_proc.stderr)))
        self.assertEqual(parse_json(self.after_proc.stdout), 2,
                         "that run did not bring its own result back: %r" % self.after_proc.stdout)

    def test_killing_nothing_is_a_failed_run_that_says_so(self):
        self.assertEqual(self.nothing_proc.returncode, 1,
                         "a kill with nothing running is a failed run => 1 (got %r); stdout: %s"
                         % (self.nothing_proc.returncode, fold(as_text(self.nothing_proc.stdout))))
        self.assertFalse(a_result_body(self.nothing_proc.stdout),
                         "a failed kill left a JSON line on stdout: %r" % self.nothing_proc.stdout)
        self.assertTrue(as_text(self.nothing_proc.stderr).strip(),
                        "a kill with nothing running says nothing on stderr")


if __name__ == "__main__":
    unittest.main()
