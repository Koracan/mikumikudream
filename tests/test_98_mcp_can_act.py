#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""mcp 前端能动作。

原来 test_the_usage_text_lists_no_deleted_verb 只判旧动词 session/shot 不在用法里，是旧物已删；
现在只判用法里真的有 op / py 两个动词，删除的动词返回 rc=3 由 TheScreenshotVerbWritesTheWindowTest 一带判。
重新立旧动词缺席的判据：产品把动词表作为一格读数报出来。
"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from test_13_gui_shell import gui_environment      # noqa: E402
from test_92_control_port import Port             # noqa: E402
from control_port_support import (
    queue_facts,
    the_ports_own_status,
    wait_for_a_reading,
)
import hashing                                    # noqa: E402

import tmp_root

import api_doc   # noqa: E402

TMP = tmp_root.tmp_dir("t98-mcp-can-act")
PACKAGE = os.path.join(TMP, "package")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
BONE = "\u68d2"
PORT_FILE_NAME = "control-port.json"
UNKNOWN_OPERATOR = "no_such_operator_at_all"
ANSWER_FAULT = "MMDM_DATA_DIR_ANSWER_FAULT"
ANSWER_FAULT_DROP = "drop"
ANSWER_FAULT_DROP_LATE = "drop-late"
EDIT_COMPONENT = "pz"
EDIT_VALUE = "3.5"
NUL = bytes([0])
RUNNING_FLOOR_MS = 2000


def _write_text(path, body):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)
    return path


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


def sha256_file(path):
    return hashing.sha256_file(path)


def request_bytes(document):
    return json.dumps(document, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def act(name, **params):
    named = "".join(", %s=%r" % (key, value) for key, value in params.items())
    return ["py", "import mmdm\nmmdm.invoke_operator(%r%s)['data']\n" % (name, named)]


def shot(path):
    return ["py", "import mmdm\nmmdm.invoke_operator('screenshot', path=%r)['data']\n" % path]


def usage_verbs(usage):
    for line in (usage or "").splitlines():
        if line.startswith("The verbs are:"):
            return sorted(piece.strip().rstrip(".") for piece in line.split(":", 1)[1].split(",")
                          if piece.strip())
    return []


def stage_package():
    if os.path.isdir(PACKAGE):
        shutil.rmtree(PACKAGE)
    os.makedirs(os.path.join(PACKAGE, "mcp"))
    shutil.copyfile(CLI, os.path.join(PACKAGE, "mmdm.exe"))
    for name in ("mmdm-mcp", "mmdm-mcp.ps1", "mmdm-mcp.py"):
        shutil.copyfile(os.path.join(ROOT, "mcp", name), os.path.join(PACKAGE, "mcp", name))
    return PACKAGE


def _judge_env(data_dir, env_extra):
    env = dict(os.environ)
    for name in list(env):
        if name.startswith("MMDM_") and name != "MMDM_DATA_DIR":
            env.pop(name, None)
    env["MMDM_DATA_DIR"] = data_dir
    for name, value in (env_extra or {}).items():
        env[name] = value
    return env


def run_mcp(argv, data_dir, stdin=None, env_extra=None):
    return subprocess.run([sys.executable, os.path.join(PACKAGE, "mcp", "mmdm-mcp.py")] + list(argv),
                          input=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          env=_judge_env(data_dir, env_extra), cwd=TMP)


def run_cli(argv, data_dir, env_extra=None):
    return subprocess.run([os.path.join(PACKAGE, "mmdm.exe")] + list(argv),
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          env=_judge_env(data_dir, env_extra), cwd=TMP)


def write_port_file(data_dir, port, pid="1", address="127.0.0.1", protocol="mmdm.control/999"):
    config = os.path.join(data_dir, "config")
    os.makedirs(config, exist_ok=True)
    body = {"address": address, "port": port, "protocol": protocol, "pid": str(pid),
            "authentication": "none",
            "limits": {"max_request_bytes": 1048576, "client_timeout_ms": 1000,
                       "send_timeout_ms": 10000}}
    _write_text(os.path.join(config, PORT_FILE_NAME), json.dumps(body) + "\n")
    return data_dir


def fixed_answer(exit_code=0, op="run_script"):
    text = "line one\r\nline two\ttab \u68d2 \"quoted\" back\\slash"
    body = json.dumps({"protocol": "mmdm.control/999", "op": op, "context": "execute",
                       "ok": exit_code == 0, "refused": exit_code == 2, "exit_code": exit_code,
                       "text": text}, separators=(",", ":"), ensure_ascii=False)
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

    def __init__(self, answer=None, relay_to=None, hold=False, answers=None):
        self.answer = answer
        self.answers = list(answers) if answers else None
        self.relay_to = relay_to
        self.hold = hold
        self.received = threading.Event()
        self._release = threading.Event()
        self.requests = []
        self.responses = []
        self._lock = threading.Lock()
        self._stop = False
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(8)
        self.port = self.sock.getsockname()[1]
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def release(self):
        self._release.set()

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
            self.received.set()
            if self.hold:
                self._release.wait()
            if self.relay_to is not None:
                response = relay_once(self.relay_to, request)
            elif self.answers is not None:
                response = self.answers[min(index, len(self.answers) - 1)]
            else:
                response = self.answer
            with self._lock:
                self.responses.append(response)
            conn.sendall(response)
        except OSError:
            pass
        finally:
            conn.close()




def command_line_unknown_operator(name):
    proc = subprocess.run([CLI, name], stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=ROOT)
    lines = [line for line in as_text(proc.stderr).splitlines() if line.strip()]
    if proc.returncode != 2 or not lines:
        raise AssertionError("the command line did not refuse %r the way it used to (rc=%s): %s"
                             % (name, proc.returncode, fold(as_text(proc.stderr))))
    return lines[0]


def window_session_refusal():
    """两种拒绝不是同一句：非 Qt 前端 ctx == nullptr 说 needs a window to run in，窗口那条路 ctx.scene == nullptr。"""
    script = _write_text(os.path.join(TMP, "oracle", "no-session.py"),
                         "import mmdm\nmmdm.invoke_operator('set_frame', frame=0)['data']\n")
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name in ("MMDM_DATA_DIR", "MMDM_DATA_MODE", "MMDM_CONTROL_PORT_MODAL"):
        env.pop(name, None)
    proc = subprocess.run([environment.exe, "python", "--script", script], stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, cwd=ROOT, env=env)
    lines = [line for line in as_text(proc.stderr).splitlines()
             if line.startswith("[FAIL] ") and "there is no session" in line]
    if not lines:
        raise AssertionError("the window's script entry printed no missing-session refusal (rc=%s): %s"
                             % (proc.returncode, fold(as_text(proc.stderr))))
    return lines[0]


def command_line_context_refusal():
    script = _write_text(os.path.join(TMP, "oracle", "no-context.py"),
                         "import mmdm\nmmdm.invoke_operator('set_frame', frame=0)['data']\n")
    proc = subprocess.run([CLI, "-b", "--python", script], stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, cwd=ROOT)
    marker = "ContextRefusedError: "
    for line in as_text(proc.stderr).splitlines():
        if marker in line:
            return line.split(marker, 1)[1].strip()
    raise AssertionError("the command line did not print its own refusal (rc=%s): %s"
                         % (proc.returncode, fold(as_text(proc.stderr))))


def command_line_window_refusal():
    script = _write_text(os.path.join(TMP, "oracle", "no-window.py"),
                         "import mmdm\nmmdm.invoke_operator('screenshot', path=%r)['data']\n"
                         % os.path.join(TMP, "oracle", "never-written.png"))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name in ("MMDM_DATA_DIR", "MMDM_DATA_MODE", "MMDM_CONTROL_PORT_MODAL"):
        env.pop(name, None)
    proc = subprocess.run([environment.exe, "python", "--script", script], stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, cwd=ROOT, env=env)
    lines = [line for line in as_text(proc.stderr).splitlines()
             if line.startswith("[FAIL] ") and "needs a window to run in" in line]
    if not lines:
        raise AssertionError("the window's script entry printed no refusal line for a headless screenshot "
                             "(rc=%s): %s" % (proc.returncode, fold(as_text(proc.stderr))))
    return lines[0]



_OFFSCREEN = None
_DISPLAY = None
_ORACLE = {}


def setUpModule():
    global _OFFSCREEN, _DISPLAY
    if os.path.isdir(TMP):
        shutil.rmtree(TMP)
    os.makedirs(TMP)
    stage_package()
    _OFFSCREEN = Port(label="offscreen")
    if _OFFSCREEN.port is None:
        raise AssertionError("the offscreen window did not report a control port: %s"
                             % fold("\n".join(_OFFSCREEN.lines)))
    _DISPLAY = Port(label="display", env={"QT_QPA_PLATFORM": "windows"})
    if _DISPLAY.port is None:
        raise AssertionError("the window on this display did not report a control port: %s"
                             % fold("\n".join(_DISPLAY.lines)))
    _ORACLE["unknown-operator"] = command_line_unknown_operator(UNKNOWN_OPERATOR)
    _ORACLE["missing-session"] = window_session_refusal()
    _ORACLE["no-context"] = command_line_context_refusal()
    _ORACLE["missing-window"] = command_line_window_refusal()


def tearDownModule():
    for port in (_DISPLAY, _OFFSCREEN):
        if port is not None:
            port.close()


def data_dir(name, target_port, pid="1"):
    return write_port_file(os.path.join(TMP, "data", name), target_port, pid=pid)


def state_of(response):
    return response.get("state") or {}


def mcp_call(test, argv, data):
    proc = run_mcp(argv, data)
    test.assertEqual(proc.returncode, 0, "%s was refused or failed (rc=%s): %s / %s"
                     % (argv, proc.returncode, fold(as_text(proc.stderr)), fold(as_text(proc.stdout))))
    return parse_json(proc.stdout)




class TheVerbsSpeakTheCommandLinesArgumentsTest(unittest.TestCase):

    def setUp(self):
        self.data = os.path.join(TMP, "data", "stub-verbs")

    def stub_call(self, argv, expected, stdin=None, exit_code=0, answer_op="run_operator"):
        answer = fixed_answer(exit_code, op=answer_op)
        with StubPort(answer=answer) as stub:
            write_port_file(self.data, stub.port)
            proc = run_mcp(argv, self.data, stdin=stdin)
            requests = list(stub.requests)
        self.assertEqual(requests, [expected + NUL],
                         "%s: the bytes on the wire are not the request this verb says it sends:\n"
                         "  got      %r\n  expected %r" % (argv, requests, expected + NUL))
        return proc, answer

    def test_every_verb_that_needs_an_argument_refuses_a_call_with_no_arguments(self):
        with StubPort(answer=fixed_answer(0)) as stub:
            write_port_file(self.data, stub.port)
            for argv in (["op"], ["py"], ["request"]):
                with self.subTest(verb=argv[0]):
                    proc = run_mcp(argv, self.data)
                    self.assertEqual(proc.returncode, 2, "%s with no arguments is not a refusal: %s"
                                     % (argv, fold(as_text(proc.stderr))))
                    self.assertEqual(proc.stdout, b"", "%s wrote to stdout while refusing" % argv)
                    self.assertIn("[FAIL] mmdm-mcp: refusing:", as_text(proc.stderr), fold(as_text(proc.stderr)))
            self.assertEqual(stub.requests, [], "a refusal sent a request: %r" % stub.requests)

    def test_an_unknown_verb_is_still_no_such_entry(self):
        proc = run_mcp(["definitely-not-a-verb"], self.data)
        self.assertEqual(proc.returncode, 3, "an unknown subcommand has to stay rc=3: %s"
                         % fold(as_text(proc.stderr)))
        self.assertIn("definitely-not-a-verb", as_text(proc.stderr), fold(as_text(proc.stderr)))

    def test_the_operator_verb_sends_the_command_lines_parameter_spelling(self):
        for tokens in (["--model", MODEL, "--frame", "3", "--execute"],
                       ["--model=" + MODEL, "--frame=3", "--execute"]):
            with self.subTest(tokens=tokens):
                expected = request_bytes({"op": "run_operator", "operator": "dump_bones",
                                          "params": {"model": MODEL, "frame": "3"},
                                          "context": "execute"})
                proc, answer = self.stub_call(["op", "dump_bones"] + tokens, expected)
                self.assertEqual(proc.stdout, answer[:-1], "the answer was not passed through byte for byte")
                self.assertEqual(proc.returncode, 0, fold(as_text(proc.stderr)))

    def test_the_operator_verb_reads_the_context_out_of_the_operators_own_declaration(self):
        api = parse_json(subprocess.run([os.path.join(PACKAGE, "mmdm.exe"), "--api-json"],
                                        stdout=subprocess.PIPE).stdout)
        needs = [entry["name"] for entry in api["operators"] if entry.get("requires_context")]
        plain = [entry["name"] for entry in api["operators"]
                 if not entry.get("requires_context") and not entry.get("params")]
        self.assertTrue(needs, "no operator declares that it needs an interactive context, so the automatic "
                               "choice cannot be told apart from a constant")
        self.assertTrue(plain, "no parameterless operator that needs no context exists, so the other "
                               "direction cannot be told apart from a constant")
        for name, want in ((needs[0], "invoke"), (plain[0], "execute")):
            with self.subTest(operator=name):
                expected = request_bytes({"op": "run_operator", "operator": name, "params": {},
                                          "context": want})
                self.stub_call(["op", name], expected)

    def test_a_name_the_document_does_not_know_is_asked_of_the_host_on_both_ways(self):
        # 界面层自己注册的算子只在窗口程序那一份 --api-json 出口里，非 Qt 那个 exe 的出口没有它们。
        no_entry = fixed_answer(3, op="run_operator")
        ran = fixed_answer(0, op="run_operator")
        with StubPort(answers=[no_entry, ran]) as stub:
            write_port_file(self.data, stub.port)
            proc = run_mcp(["op", "screenshot", "--path", "window.png"], self.data)
            requests = [parse_json(item) for item in list(stub.requests)]
        self.assertEqual(len(requests), 2,
                         "a name the document does not know went out %d time(s) — the host's 'no such entry'"
                         " has to be asked once more on the other way: %r" % (len(requests), requests))
        self.assertEqual(requests[0].get("context"), "execute",
                         "the first try is not the document's default way: %r" % (requests[0],))
        self.assertEqual(requests[1].get("context"), "invoke",
                         "the second try is not the other way: %r" % (requests[1],))
        self.assertEqual(requests[1].get("operator"), "screenshot", requests[1])
        self.assertEqual(requests[1].get("params"), {"path": "window.png"}, requests[1])
        self.assertEqual(proc.returncode, 0, fold(as_text(proc.stderr)))
        self.assertEqual(proc.stdout, ran[:-1],
                         "what went out to the caller is not the second answer, byte for byte")

    def test_a_way_the_host_denies_is_not_retried_when_the_document_named_it(self):
        no_entry = fixed_answer(3, op="run_operator")
        for argv in (["op", "version"], ["op", "version", "--execute"], ["op", "version", "--invoke"]):
            with self.subTest(argv=argv):
                with StubPort(answer=no_entry) as stub:
                    write_port_file(self.data, stub.port)
                    proc = run_mcp(argv, self.data)
                    requests = list(stub.requests)
                self.assertEqual(len(requests), 1,
                                 "%s was sent %d time(s): a name the document knows is not a guess, so the"
                                 " host's rc=3 is reported as it is: %r" % (argv, len(requests), requests))
                self.assertEqual(proc.returncode, 3, fold(as_text(proc.stderr)))
                self.assertEqual(proc.stdout, no_entry[:-1])

    def test_the_two_explicit_overrides_force_either_context(self):
        for flag, want in (("--invoke", "invoke"), ("--execute", "execute")):
            with self.subTest(flag=flag):
                expected = request_bytes({"op": "run_operator", "operator": "version", "params": {},
                                          "context": want})
                self.stub_call(["op", "version", flag], expected)
        with StubPort(answer=fixed_answer(0)) as stub:
            write_port_file(self.data, stub.port)
            proc = run_mcp(["op", "version", "--invoke", "--execute"], self.data)
            self.assertEqual(proc.returncode, 2, fold(as_text(proc.stderr)))
            self.assertEqual(stub.requests, [], "a contradictory override still sent a request")

    def test_the_operator_verb_refuses_a_broken_pair_without_sending_anything(self):
        cases = (["op", "version", "bare-word"],
                 ["op", "version", "--key"],
                 ["op", "version", "--key", "--other", "value"],
                 ["op", "version", "--key", "1", "--key", "2"])
        with StubPort(answer=fixed_answer(0)) as stub:
            write_port_file(self.data, stub.port)
            for argv in cases:
                with self.subTest(argv=argv):
                    proc = run_mcp(argv, self.data)
                    self.assertEqual(proc.returncode, 2, "%s is not a refusal: %s"
                                     % (argv, fold(as_text(proc.stderr))))
                    self.assertEqual(proc.stdout, b"")
            self.assertEqual(stub.requests, [], "a broken --key value pair still went on the wire: %r"
                             % stub.requests)

    def test_the_act_the_deleted_verb_generated_goes_through_py(self):
        expected = request_bytes({"op": "run_script",
                                  "script": "import mmdm\nmmdm.invoke_operator('set_frame', frame='5')['data']\n"})
        proc, answer = self.stub_call(act("set_frame", frame="5"), expected, answer_op="run_script")
        self.assertEqual(proc.stdout, answer[:-1])
        self.assertEqual(proc.returncode, 0, fold(as_text(proc.stderr)))
        expected = request_bytes({"op": "run_script", "script": "import mmdm\nmmdm.invoke_operator('state')['data']\n"})
        self.stub_call(act("state"), expected, answer_op="run_script")

    def test_a_windows_path_is_passed_through_as_a_literal(self):
        expected = request_bytes({"op": "run_script",
                                  "script": "import mmdm\nmmdm.invoke_operator('open_model', path=%r)['data']\n" % MODEL})
        proc, _answer = self.stub_call(act("open_model", path=MODEL), expected, answer_op="run_script")
        self.assertEqual(proc.returncode, 0, fold(as_text(proc.stderr)))
        literal = json.loads(expected.decode("utf-8"))["script"].split("path=", 1)[1]
        literal = literal.rsplit(")", 1)[0]
        self.assertEqual(eval(literal, {"__builtins__": {}}), MODEL,
                         "the generated call does not evaluate back to the path that was given: %r" % literal)
        for bad, name in (("\t", "TAB"), ("\a", "BEL"), ("\f", "FORMFEED"), ("\r", "CARRIAGE RETURN")):
            self.assertNotIn(bad, literal,
                             "the generated call carries a real %s character => a backslash in the path was "
                             "read as an escape: %r" % (name, literal))

    def test_a_name_the_export_does_not_have_goes_to_the_face_that_refuses_it(self):
        with StubPort(answer=fixed_answer(2)) as stub:
            write_port_file(self.data, stub.port)
            unknown = run_mcp(["op", "definitely_not_an_operator"], self.data)
            self.assertEqual(unknown.returncode, 2,
                             "an unknown name is the operator face's own refusal (rc=2), not a local"
                             " lookup: %s" % fold(as_text(unknown.stderr)))
            expected = request_bytes({"op": "run_operator", "operator": "definitely_not_an_operator",
                                      "params": {}, "context": "execute"})
            self.assertEqual(stub.requests, [expected + NUL],
                             "the wrapper did not send the name as it was given: %r" % (stub.requests,))

    def test_the_py_verb_sends_the_code_the_three_ways_the_command_line_has(self):
        code = "import mmdm\nmmdm.invoke_operator('state')['data']\n"
        inline = request_bytes({"op": "run_script", "script": code})
        self.stub_call(["py", code], inline, answer_op="run_script")
        self.stub_call(["py", "--"], inline, stdin=code.encode("utf-8"), answer_op="run_script")
        self.stub_call(["py", "-"], inline, stdin=code.encode("utf-8"), answer_op="run_script")
        script = _write_text(os.path.join(TMP, "given.py"), code)
        expected = request_bytes({"op": "run_script", "script_path": script})
        self.stub_call(["py", "--script", script], expected, answer_op="run_script")

    def test_the_shot_shortcut_is_gone_and_the_screenshot_goes_through_py(self):
        path = os.path.join(TMP, "shots", "one.png")
        code = "import mmdm\nmmdm.invoke_operator('screenshot', path=%r)['data']\n" % path
        expected = request_bytes({"op": "run_script", "script": code})
        proc, _answer = self.stub_call(shot(path), expected, answer_op="run_script")
        self.assertEqual(proc.returncode, 0, fold(as_text(proc.stderr)))
        declared = {"op", "operator", "params", "context", "script", "script_path", "namespace"}
        self.assertEqual(set(parse_json(expected)), {"op", "script"})
        self.assertTrue(set(parse_json(expected)) <= declared)
        for verb in ("shot", "session"):
            with self.subTest(verb=verb):
                gone = run_mcp([verb], self.data)
                self.assertEqual(gone.returncode, 3, "%r is not 'no such entry' any more: %s"
                                 % (verb, fold(as_text(gone.stderr))))
                self.assertIn("no such entry", as_text(gone.stderr), fold(as_text(gone.stderr)))
                self.assertEqual(gone.stdout, b"", "%s wrote to stdout although it is not an entry" % verb)

    def test_the_usage_text_lists_the_two_verbs(self):
        usage = as_text(run_mcp([], self.data).stdout)
        verbs = usage_verbs(usage)
        self.assertTrue(verbs, "the usage text reports no verb table at all: %s" % fold(usage))
        self.assertIn("py", verbs, verbs)
        self.assertIn("op", verbs, verbs)



class TheDataRootAnswerIsDeliveredTest(unittest.TestCase):
    """rc=0 必须意味着 --data-dir 的答案已经送出去了：送不出去时必须具名拒绝，不许判 0 配零字节。"""

    def setUp(self):
        self.data = os.path.join(TMP, "data", "answer-delivery")
        os.makedirs(self.data, exist_ok=True)

    def test_a_healthy_stdout_still_gets_the_config_directory_line(self):
        proc = run_cli(["--data-dir"], self.data)
        self.assertEqual(proc.returncode, 0, "the data-root answer is no longer a judged-yes run: %s"
                         % fold(as_text(proc.stderr)))
        self.assertRegex(as_text(proc.stdout), r"(?m)^\[INFO\]\s+config dir:\s*\S",
                         "the answer no longer carries a config directory line: %s"
                         % fold(as_text(proc.stdout)))

    def test_an_answer_that_cannot_be_written_is_a_named_refusal(self):
        proc = run_cli(["--data-dir"], self.data, env_extra={ANSWER_FAULT: ANSWER_FAULT_DROP})
        self.assertEqual(proc.stdout, b"", "a refusal wrote to stdout: %r" % proc.stdout[:200])
        self.assertEqual(proc.returncode, 2,
                         "an answer that never got out was not refused by name (rc=%s): %s"
                         % (proc.returncode, fold(as_text(proc.stderr))))
        blob = as_text(proc.stderr)
        self.assertIn("answer could not be written", blob,
                      "the refusal does not name the lost answer: %s" % fold(blob))
        self.assertIn("nothing was done", blob, fold(blob))

    def test_an_answer_that_breaks_after_the_first_line_is_a_named_refusal(self):
        proc = run_cli(["--data-dir"], self.data,
                       env_extra={ANSWER_FAULT: ANSWER_FAULT_DROP_LATE})
        self.assertRegex(as_text(proc.stdout), r"(?m)^\[INFO\]\s+config dir:\s*\S",
                         "the first half of the answer did not get out although only the tail broke: %s"
                         % fold(as_text(proc.stdout)))
        self.assertEqual(proc.returncode, 2,
                         "a half-delivered answer was not refused (rc=%s): %s"
                         % (proc.returncode, fold(as_text(proc.stderr))))
        blob = as_text(proc.stderr)
        self.assertIn("last line could not be written", blob,
                      "the refusal does not name which part was lost: %s" % fold(blob))
        self.assertIn("the data dirs were created", blob, fold(blob))

    def test_an_answer_nobody_is_listening_for_is_a_named_refusal(self):
        read_fd, write_fd = os.pipe()
        try:
            child = subprocess.Popen([os.path.join(PACKAGE, "mmdm.exe"), "--data-dir"],
                                     stdout=write_fd, stderr=subprocess.PIPE,
                                     env=_judge_env(self.data, None), cwd=TMP)
            os.close(write_fd)
            write_fd = None
            os.close(read_fd)
            read_fd = None
            err = child.stderr.read()
            child.stderr.close()
            rc = child.wait()
        finally:
            for fd in (read_fd, write_fd):
                if fd is not None:
                    try:
                        os.close(fd)
                    except OSError:
                        pass
        blob = as_text(err)
        self.assertEqual(rc, 2,
                         "an answer nobody could receive left rc=%s (the judged-yes with a lost answer"
                         " shape): %s" % (rc, fold(blob)))
        self.assertIn("answer could not be written", blob,
                      "the refusal does not name the lost answer: %s" % fold(blob))

    def test_the_wrapper_names_what_it_received_when_the_child_cannot_deliver(self):
        answer = fixed_answer(0, op="run_operator")
        with StubPort(answer=answer) as stub:
            write_port_file(self.data, stub.port)
            proc = run_mcp(["op", "version"], self.data,
                           env_extra={ANSWER_FAULT: ANSWER_FAULT_DROP})
        blob = as_text(proc.stderr)
        self.assertEqual(proc.returncode, 2,
                         "the wrapper did not refuse although the data-root answer could never be"
                         " written (rc=%s): %s / %s"
                         % (proc.returncode, fold(blob), fold(as_text(proc.stdout))))
        self.assertEqual(proc.stdout, b"", "a refusal wrote to stdout: %r" % proc.stdout[:200])
        self.assertIn("the answer arrived as", blob,
                      "the wrapper does not say how many bytes it received: %s" % fold(blob))
        self.assertIn("answer could not be written", blob,
                      "the wrapper does not carry the child's own reason: %s" % fold(blob))




class TheSameActThroughTwoVerbsTest(unittest.TestCase):

    ACT = "import mmdm\nmmdm.invoke_operator('select_bone', index='1')['data']\n"

    def envelope(self):
        return request_bytes({"op": "run_script", "script": self.ACT}).decode("utf-8")

    def test_the_two_verbs_put_the_same_bytes_on_the_wire_and_get_the_same_answer(self):
        answer = fixed_answer(0, op="run_script")
        data = os.path.join(TMP, "data", "stub-same-act")
        with StubPort(answer=answer) as stub:
            write_port_file(data, stub.port)
            by_py = run_mcp(["py", self.ACT], data)
            by_request = run_mcp(["request", self.envelope()], data)
            requests = list(stub.requests)
        self.assertEqual(len(requests), 2, "the two verbs did not each send one request: %r" % requests)
        self.assertEqual(requests[0], requests[1],
                         "the same act through 'py' and through 'request' is not the same request:\n"
                         "  py      %r\n  request %r" % (requests[0], requests[1]))
        self.assertEqual(requests[0], request_bytes({"op": "run_script", "script": self.ACT}) + NUL,
                         "the request the two verbs agree on is not the shape the declaration says")
        self.assertEqual(by_py.stdout, by_request.stdout,
                         "the same act came back with different bytes:\n  %r\n  %r"
                         % (by_py.stdout, by_request.stdout))
        self.assertEqual(by_py.stdout, answer[:-1], "the answer was rewritten")
        self.assertEqual([by_py.returncode, by_request.returncode], [0, 0],
                         "the same act came back with different judgements: %s / %s"
                         % (fold(as_text(by_py.stderr)), fold(as_text(by_request.stderr))))

    def test_a_different_spelling_is_a_different_request(self):
        other = request_bytes({"op": "run_script", "script": "import mmdm\nmmdm.invoke_operator('select_bone', index=1)['data']\n"})
        self.assertNotEqual(other + NUL, request_bytes({"op": "run_script", "script": self.ACT}) + NUL,
                            "two different spellings of the same act are already byte-identical => the "
                            "criterion above has no discriminating power")

    def test_on_the_real_window_the_two_verbs_put_the_same_bytes_on_the_wire(self):
        relay = StubPort(relay_to=("127.0.0.1", _OFFSCREEN.port))
        try:
            data = data_dir("relay-same-act", relay.port)
            mcp_call(self, act("new_project"), data)
            mcp_call(self, act("open_model", path=MODEL), data)
            before = len(relay.requests)
            by_py = run_mcp(["py", self.ACT], data)
            by_request = run_mcp(["request", self.envelope()], data)
            requests = relay.requests[before:]
        finally:
            relay.close()
        self.assertEqual(len(requests), 2, "the relay saw %d requests, not two" % len(requests))
        self.assertEqual(requests[0], requests[1],
                         "on the real port the same act is not the same request:\n  py      %r\n"
                         "  request %r" % (requests[0], requests[1]))
        self.assertEqual([by_py.returncode, by_request.returncode], [0, 0],
                         "the real window did not take the same act twice: %s / %s"
                         % (fold(as_text(by_py.stderr)), fold(as_text(by_request.stderr))))
        first, second = parse_json(by_py.stdout), parse_json(by_request.stdout)
        for field in ("op", "context", "exit_code", "refused", "refusal", "text", "traceback"):
            with self.subTest(field=field):
                self.assertEqual(first.get(field), second.get(field),
                                 "the two routes disagree about %r on the real port: %r vs %r"
                                 % (field, first.get(field), second.get(field)))
        for name, answer in (("py", first), ("request", second)):
            lines = answer.get("log")
            self.assertEqual(len(lines or []), 1,
                             "%s: the run answer does not carry exactly this run's one session-account"
                             " line: %r" % (name, lines))
        self.assertEqual(first["state"]["selected_bone"], 1, "the act did not select that bone")
        first_state = dict(first["state"])
        second_state = dict(second["state"])
        first_state.pop("account_lines", None)
        second_state.pop("account_lines", None)
        self.assertEqual(first_state, second_state,
                         "the same act left the session in two different states:\n  %r\n  %r"
                         % (first_state, second_state))



class TheOperatorVerbActsOnTheWindowTest(unittest.TestCase):

    def setUp(self):
        self.data = data_dir("offscreen", _OFFSCREEN.port)

    def test_an_operator_that_needs_no_context_runs_on_the_execute_path(self):
        proc = run_mcp(["op", "version"], self.data)
        self.assertEqual(proc.returncode, 0, "the window refused a plain operator: %s"
                         % fold(as_text(proc.stderr)))
        response = parse_json(proc.stdout)
        self.assertEqual(response["context"], "execute",
                         "an operator that declares no context requirement did not take the execute path: %s"
                         % fold(as_text(proc.stdout)))

    def test_an_operator_that_needs_the_context_borrows_this_windows_session(self):
        mcp_call(self, act("new_project"), self.data)
        empty = run_mcp(["op", "motion_set_key", "--bone", BONE, "--frame", "0",
                         "--translation", "1,2,3"], self.data)
        self.assertEqual(empty.returncode, 2, "an operator that needs this window's session ran without one: %s"
                         % fold(as_text(empty.stdout)))
        self.assertTrue(parse_json(empty.stdout)["refused"], fold(as_text(empty.stdout)))
        mcp_call(self, act("open_model", path=MODEL), self.data)
        proc = run_mcp(["op", "motion_set_key", "--bone", BONE, "--frame", "0",
                        "--translation", "1,2,3"], self.data)
        self.assertEqual(proc.returncode, 0, "an operator that needs this window's context did not run: %s / %s"
                         % (fold(as_text(proc.stderr)), fold(as_text(proc.stdout))))
        response = parse_json(proc.stdout)
        self.assertEqual(response["context"], "invoke",
                         "an operator that declares it needs an interactive context did not take the invoke "
                         "path: %s" % fold(as_text(proc.stdout)))
        self.assertIn(BONE, " ".join(response.get("log") or []),
                      "the operator did not act on the model the session holds (its log has to name the bone "
                      "it found there): %s" % fold(as_text(proc.stdout)))

    def test_the_two_overrides_change_what_the_real_port_is_asked_for(self):
        plain = parse_json(run_mcp(["op", "version"], self.data).stdout)
        forced = parse_json(run_mcp(["op", "version", "--invoke"], self.data).stdout)
        self.assertEqual(plain["context"], "execute", fold(json.dumps(plain)))
        self.assertEqual(forced["context"], "invoke",
                         "the explicit override did not reach the port: %s" % fold(json.dumps(forced)))




def png_size(path):
    with open(path, "rb") as handle:
        head = handle.read(24)
    if head[:8] != bytes([137, 80, 78, 71, 13, 10, 26, 10]) or head[12:16] != b"IHDR":
        raise AssertionError("%s is not a PNG (first bytes: %r)" % (path, head[:16]))
    return struct.unpack(">II", head[16:24])


class TheScreenshotVerbWritesTheWindowTest(unittest.TestCase):

    def test_it_writes_a_png_the_size_of_that_window(self):
        out = os.path.join(TMP, "shots", "display.png")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        if os.path.isfile(out):
            os.remove(out)
        proc = run_mcp(shot(out), data_dir("display", _DISPLAY.port))
        self.assertEqual(proc.returncode, 0, "the real window refused the screenshot: %s"
                         % fold(as_text(proc.stderr)))
        self.assertTrue(os.path.isfile(out), "the screenshot verb answered rc=0 but wrote nothing: %s"
                        % fold(as_text(proc.stdout)))
        response = parse_json(proc.stdout)
        self.assertEqual(mcp_call(self, act("window"), data_dir("display", _DISPLAY.port)).get("exit_code"), 0,
                         "the response does not come from a window that is really there: %s"
                         % fold(as_text(proc.stdout)))
        live = parse_json(run_mcp(["request", '{"op": "window"}'],
                                  data_dir("display", _DISPLAY.port)).stdout)
        self.assertIsInstance(live.get("window"), dict,
                              "the window request carries no window block: %s"
                              % fold(as_text(proc.stdout)))
        self.assertEqual(png_size(out), (live["window"]["width"], live["window"]["height"]),
                         "the PNG is not the size of the window that reading came from: %s"
                         % json.dumps(live["window"]))
        self.assertGreater(os.path.getsize(out), 0)

    def test_a_headless_window_refuses_the_screenshot_by_name_and_writes_nothing(self):
        out = os.path.join(TMP, "shots", "headless.png")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        if os.path.isfile(out):
            os.remove(out)
        proc = run_mcp(shot(out), data_dir("offscreen", _OFFSCREEN.port))
        self.assertEqual(proc.returncode, 2, "a headless shell is not a window, so this is a refusal: %s"
                         % fold(as_text(proc.stderr)))
        response = parse_json(proc.stdout)
        self.assertTrue(response["refused"], "the headless refusal does not say it refused: %s"
                        % fold(as_text(proc.stdout)))
        self.assertEqual(response["refusal"], _ORACLE["missing-window"],
                         "the missing-window sentence is not the one the command line prints:\n"
                         "  port         %r\n  command line %r"
                         % (response["refusal"], _ORACLE["missing-window"]))
        self.assertFalse(os.path.isfile(out), "a refusal left half a product behind: %s" % out)




class TheWindowFollowsThePortTest(unittest.TestCase):
    """grab() 抓不到 GPU 画出来的那张画，所以屏幕上变没变只能由窗口自己写出的 PNG 判（实测两张逐字节一致）。"""

    def setUp(self):
        self.data = data_dir("display", _DISPLAY.port)
        self.work = os.path.join(TMP, "shots")
        os.makedirs(self.work, exist_ok=True)

    def widget_reading(self):
        return mcp_call(self, ["request", json.dumps({"op": "widgets"})], self.data)

    def test_a_change_through_the_wrapper_moves_that_window_s_pixels(self):
        mcp_call(self, act("new_project"), self.data)
        opened = mcp_call(self, act("open_model", path=MODEL), self.data)
        self.assertTrue(state_of(opened)["has_model"],
                        "the model did not open: %s" % fold(json.dumps(opened)))
        mcp_call(self, act("open_motion", path=MOTION), self.data)
        mcp_call(self, act("select_bone", index="0"), self.data)
        mcp_call(self, act("set_frame", frame="5"), self.data)

        before_reading = self.widget_reading()
        before = os.path.join(self.work, "display-before.png")
        after = os.path.join(self.work, "display-after.png")
        for path in (before, after):
            if os.path.isfile(path):
                os.remove(path)
        first_shot = mcp_call(self, shot(before), self.data)
        self.assertEqual(mcp_call(self, act("window"), self.data).get("exit_code"), 0,
                         "that PNG does not come from a window that is really there: %s"
                         % fold(json.dumps(first_shot)))

        changed = mcp_call(self, act("edit_pose", component=EDIT_COMPONENT, value=EDIT_VALUE), self.data)
        self.assertNotEqual(state_of(changed).get("undo_depth"), None,
                            "the change carries no session readings to judge it with")
        mcp_call(self, shot(after), self.data)
        after_reading = self.widget_reading()

        identity_before = before_reading["widgets"]["viewport"]["identity"]
        identity_after = after_reading["widgets"]["viewport"]["identity"]
        self.assertNotEqual(identity_before, identity_after,
                            "the viewport still holds the bytes it held before the change (identity %s): "
                            "the window did not follow this session" % identity_before)

        first, second = sha256_file(before), sha256_file(after)
        self.assertNotEqual(first, second,
                            "the two pictures of that real window are byte for byte the same, although the "
                            "session changed in between:\n"
                            "  before the change  %s (%d bytes, viewport identity %s)\n"
                            "  after the change   %s (%d bytes, viewport identity %s)"
                            % (first, os.path.getsize(before), identity_before,
                               second, os.path.getsize(after), identity_after))




class TheRefusalIsTheCommandLinesSentenceTest(unittest.TestCase):

    def test_an_unknown_operator_name_is_the_line_the_command_line_prints(self):
        proc = run_mcp(["op", UNKNOWN_OPERATOR], data_dir("offscreen", _OFFSCREEN.port))
        self.assertEqual(proc.returncode, 2, "an operator nobody has is a refusal: %s"
                         % fold(as_text(proc.stderr)))
        response = parse_json(proc.stdout)
        self.assertTrue(response["refused"], fold(as_text(proc.stdout)))
        self.assertIn(UNKNOWN_OPERATOR, response["refusal"],
                      "the refusal has to name that operator: %s" % response["refusal"])
        self.assertTrue(response["log"], "the operator's own log lines have to come through: %s"
                        % fold(as_text(proc.stdout)))
        self.assertEqual(response["log"][0], _ORACLE["unknown-operator"],
                         "the refusal line of the port and the one the command line prints are no longer "
                         "byte for byte the same:\n  port         %r\n  command line %r"
                         % (response["log"][0], _ORACLE["unknown-operator"]))

    def test_an_action_without_a_session_is_the_line_the_windows_entry_prints(self):
        cleared = mcp_call(self, act("new_project"), data_dir("offscreen", _OFFSCREEN.port))
        self.assertFalse(state_of(cleared)["has_session"], "the session is still there")
        proc = run_mcp(act("set_frame", frame="0"), data_dir("offscreen", _OFFSCREEN.port))
        self.assertEqual(proc.returncode, 2, "an operator with no session is a refusal: %s"
                         % fold(as_text(proc.stderr)))
        response = parse_json(proc.stdout)
        self.assertTrue(response["refused"], fold(as_text(proc.stdout)))
        self.assertEqual(response["refusal"], _ORACLE["missing-session"],
                         "the missing-session sentence is not the one the window's own script entry prints:\n"
                         "  port         %r\n  command line %r"
                         % (response["refusal"], _ORACLE["missing-session"]))
        self.assertIn("set_frame: refusing:", response["refusal"],
                      "the refusal has to name the action it refused (its operator face): %s"
                      % response["refusal"])

    def test_the_three_sentences_are_three_different_sentences(self):
        self.assertEqual(len({_ORACLE["unknown-operator"], _ORACLE["missing-session"],
                              _ORACLE["missing-window"]}), 3,
                         "the three refusals are not three different sentences: %r" % (_ORACLE,))

    def test_there_is_no_session_is_not_the_same_refusal_as_there_is_no_context(self):
        absent = _ORACLE["no-context"]
        self.assertNotEqual(absent, _ORACLE["missing-session"],
                            "the two refusals are one sentence, so the reading above cannot tell which"
                            " front end it came from: %r" % (_ORACLE,))
        for label, sentence in (("no-context", absent), ("missing-session", _ORACLE["missing-session"])):
            with self.subTest(reading=label):
                self.assertIn("set_frame", sentence,
                              "%s: the refusal does not name the action that was refused: %r"
                              % (label, sentence))
                self.assertIn("refusing", sentence, sentence)




class TheWrapperWaitsForALongAnswerTest(unittest.TestCase):

    def test_a_slow_answer_is_waited_out_and_comes_back_untouched(self):
        answer = fixed_answer(0, op="run_script")
        data = os.path.join(TMP, "data", "stub-slow")
        with StubPort(answer=answer, hold=True) as stub:
            write_port_file(data, stub.port)
            result = {}

            def call_it():
                result["proc"] = run_mcp(act("state"), data)

            caller = threading.Thread(target=call_it, daemon=True)
            caller.start()
            stub.received.wait()
            self.assertTrue(caller.is_alive(),
                            "the wrapper came back before that port had answered anything: it has a read "
                            "timeout of its own")
            stub.release()
            caller.join()
            proc = result["proc"]
        self.assertEqual(proc.returncode, 0, "the wrapper gave up on a slow answer: %s"
                         % fold(as_text(proc.stderr)))
        self.assertEqual(proc.stdout, answer[:-1], "the slow answer did not come back untouched: %r"
                         % proc.stdout)

    def test_a_script_that_really_sleeps_on_the_live_session_still_brings_its_answer_back(self):
        slept = 3.0
        code = "__import__('time').sleep(%r)\n" % slept
        result = {}

        def call_it():
            result["proc"] = run_mcp(["py", code], data_dir("offscreen", _OFFSCREEN.port))

        caller = threading.Thread(target=call_it, daemon=True)
        caller.start()
        running = wait_for_a_reading(
            the_ports_own_status(_OFFSCREEN),
            lambda reading: (queue_facts(reading)[0] == "run_script"
                             and queue_facts(reading)[3] >= RUNNING_FLOOR_MS))
        self.assertTrue(caller.is_alive(),
                        "the answer was already back after the port had reported only %d ms of running "
                        "(the floor is %d ms): this case judges nothing about a long one"
                        % (int(queue_facts(running)[3]), RUNNING_FLOOR_MS))
        caller.join()
        proc = result["proc"]
        self.assertEqual(proc.returncode, 0, "a sleeping script on the live session was cut off: %s"
                         % fold(as_text(proc.stderr)))
        self.assertEqual(parse_json(proc.stdout)["exit_code"], 0)


class TheTextCellCarriesWhatTheScriptPrintsTest(unittest.TestCase):

    def test_the_text_cell_of_the_wrappers_answer_carries_what_was_printed(self):
        printed = "the-wrapper-sees-what-the-script-printed"
        proc = run_mcp(["py", "print(%r)" % printed],
                       data_dir("offscreen", _OFFSCREEN.port))
        self.assertEqual(proc.returncode, 0, "the wrapper did not run that script: %s"
                         % fold(as_text(proc.stderr)))
        response = parse_json(proc.stdout)
        self.assertIn(printed, response["text"],
                      "the text cell of the wrapper's answer is empty of what the script printed: %r"
                      % response["text"])

    def test_a_crash_comes_back_in_the_traceback_cell_and_the_text_stays_what_was_printed(self):
        printed = "printed-before-the-crash-through-the-wrapper"
        proc = run_mcp(["py", "print(%r)\nraise ValueError(%r)\n" % (printed, "boom")],
                       data_dir("offscreen", _OFFSCREEN.port))
        self.assertEqual(proc.returncode, 1, "a crash is a judged-no run (rc=1): %s"
                         % fold(as_text(proc.stdout)))
        response = parse_json(proc.stdout)
        self.assertIn("ValueError", response["traceback"],
                      "the wrapper's answer has no traceback for a crash: %s" % fold(as_text(proc.stdout)))
        self.assertIn(printed, response["text"],
                      "the text cell lost what was printed before the crash: %r" % response["text"])
        self.assertNotIn("ValueError", response["text"],
                         "the traceback is in the text cell although that cell is what was PRINTED: %r"
                         % response["text"])



class TheUndoStackMovesTest(unittest.TestCase):

    def setUp(self):
        self.data = data_dir("offscreen", _OFFSCREEN.port)
        self.work = os.path.join(TMP, "undo")
        os.makedirs(self.work, exist_ok=True)

    def test_a_change_moves_the_undo_depth_and_one_undo_puts_the_session_back(self):
        mcp_call(self, act("new_project"), self.data)
        opened = mcp_call(self, act("open_model", path=MODEL), self.data)
        self.assertTrue(state_of(opened)["has_model"], "the model did not open: %s" % fold(json.dumps(opened)))
        self.assertEqual(state_of(opened)["model_path"], MODEL,
                         "the path the session reports is not the path that was given (a Windows path with "
                         "backslashes is not an escape): %r" % state_of(opened)["model_path"])
        mcp_call(self, act("select_bone", index="0"), self.data)

        before_dump = os.path.join(self.work, "before.jsonl")
        after_dump = os.path.join(self.work, "after.jsonl")
        undone_dump = os.path.join(self.work, "undone.jsonl")
        for path in (before_dump, after_dump, undone_dump):
            if os.path.isfile(path):
                os.remove(path)
        first = mcp_call(self, ["py", "import mmdm\nmmdm.invoke_operator('dump_bones', output=%r)['data']" % before_dump], self.data)
        before = state_of(first)
        self.assertTrue(os.path.isfile(before_dump), "dump_bones wrote nothing: %s" % fold(json.dumps(first)))

        changed = mcp_call(self, act("edit_pose", component=EDIT_COMPONENT, value=EDIT_VALUE), self.data)
        after = state_of(changed)
        self.assertGreater(after["undo_depth"], before["undo_depth"],
                           "a change made through the wrapper did not move the undo depth: %d -> %d"
                           % (before["undo_depth"], after["undo_depth"]))
        mcp_call(self, ["py", "import mmdm\nmmdm.invoke_operator('dump_bones', output=%r)['data']" % after_dump], self.data)
        with open(after_dump, "rb") as handle:
            edited = handle.read()
        with open(before_dump, "rb") as handle:
            original = handle.read()
        self.assertNotEqual(edited, original,
                            "the change is invisible in the session's own dump => nothing was edited")

        undone = mcp_call(self, act("undo"), self.data)
        restored = state_of(undone)
        self.assertEqual(restored["undo_cursor"], before["undo_cursor"],
                         "one undo did not put the undo cursor back where it was: %d -> %d -> %d"
                         % (before["undo_cursor"], after["undo_cursor"], restored["undo_cursor"]))
        mcp_call(self, ["py", "import mmdm\nmmdm.invoke_operator('dump_bones', output=%r)['data']" % undone_dump], self.data)
        with open(undone_dump, "rb") as handle:
            back = handle.read()
        self.assertEqual(back, original,
                         "one undo did not bring the session back to the state it had before the change")
        now = state_of(mcp_call(self, act("state"), self.data))
        for field in ("has_model", "model_path", "frame", "selected_bone", "selected_bone_name", "bones"):
            with self.subTest(field=field):
                self.assertEqual(now[field], before[field],
                                 "after one undo the %s of the session is not the one it had before" % field)




def rendered_api_doc():
    proc = subprocess.run([CLI, "--api-json"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          cwd=ROOT)
    if proc.returncode != 0:
        raise AssertionError("--api-json answered rc=%s: %s"
                             % (proc.returncode, fold(as_text(proc.stderr))))
    return api_doc.api_doc_text(json.loads(proc.stdout.decode("utf-8")))


class TheDocumentedExampleReallyRunsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.doc = rendered_api_doc()
        cls.example = api_doc.api_doc_module_example(cls.doc)
        cls.data = data_dir("doc-example", _OFFSCREEN.port)
        for argv in (act("new_project"), act("open_model", path=MODEL), act("open_motion", path=MOTION)):
            proc = run_mcp(argv, cls.data)
            if proc.returncode != 0:
                raise AssertionError("%s did not run (rc=%s): %s"
                                     % (argv, proc.returncode, fold(as_text(proc.stdout))))

    def example_lines(self):
        self.assertIsNotNone(self.example,
                             "the document has no fenced example under %r"
                             % api_doc.API_DOC_ENTRIES_HEADING)
        self.assertTrue(self.example, "the example block under %r is empty"
                        % api_doc.API_DOC_ENTRIES_HEADING)
        return list(self.example)

    def module_group(self):
        group = api_doc._group_lines(self.doc, api_doc.API_DOC_ENTRIES_HEADING)
        self.assertIsNotNone(group, "the rendered document has no %r section"
                             % api_doc.API_DOC_ENTRIES_HEADING)
        return list(group)

    def module_prose(self):
        fenced = [api_doc.API_DOC_CODE_FENCE_LANG, api_doc.API_DOC_CODE_FENCE] + self.example_lines()
        prose = [line for line in self.module_group()
                 if line.strip() and not line.startswith("|") and line not in fenced]
        return " ".join(prose)

    def session_call(self, name, **params):
        return mcp_call(self, act(name, **params), self.data)

    def test_the_example_is_a_fenced_block_under_the_module_heading(self):
        lines = self.example_lines()
        self.assertEqual(len(lines), 2,
                         "the documented example is not the two-line script it says it is: %r" % (lines,))
        self.assertTrue(lines[0].startswith("import "),
                        "the first line of that example does not import anything: %r" % (lines[0],))

    def test_the_prose_says_every_script_starts_with_import_mmdm(self):
        prose = self.module_prose()
        self.assertIn("import mmdm", prose,
                      "the prose of %r does not mention the import line: %s"
                      % (api_doc.API_DOC_ENTRIES_HEADING, fold(prose)))
        self.assertIn("starts", prose.lower(),
                      "the prose mentions the import line but does not say a script starts with it: %s"
                      % fold(prose))

    def test_the_example_itself_imports_mmdm(self):
        lines = self.example_lines()
        self.assertIn("import mmdm", lines,
                      "the documented example does not start with the import line it is told to use: %r"
                      % (lines,))

    def test_that_very_example_runs_on_the_live_session(self):
        code = chr(10).join(self.example_lines()) + chr(10)
        before = state_of(self.session_call("state")).get("frame")
        distinctive = 7 if before != 7 else 9
        self.session_call("set_frame", frame=str(distinctive))
        try:
            proc = run_mcp(["py", code], self.data)
            blob = "%s / %s" % (fold(as_text(proc.stdout)), fold(as_text(proc.stderr)))
            self.assertEqual(proc.returncode, 0,
                             "the documented example did not run under py (rc=%s): %s"
                             % (proc.returncode, blob))
            response = parse_json(proc.stdout)
            self.assertEqual(response["exit_code"], 0,
                             "the documented example is not a judged-yes run: %s" % blob)
            self.assertFalse(response["refused"],
                             "the documented example was refused: %s" % blob)
            self.assertEqual(str(response.get("traceback") or "").strip(), "",
                             "the documented example came back with a traceback: %s" % blob)
            state = state_of(response)
            self.assertEqual(state.get("has_session"), True,
                             "the documented example did not run in a session: %s" % fold(str(state)))
            self.assertEqual(state.get("frame"), distinctive,
                             "the documented example did not read this session's live state: %s" % blob)
            self.assertIn(str(distinctive), as_text(response.get("text")),
                          "the frame the example printed is not the frame the session was on (%r): %r"
                          % (distinctive, response.get("text")))
        finally:
            self.session_call("set_frame", frame=str(before))

    def test_the_py_usage_line_says_the_same_thing(self):
        proc = run_mcp([], self.data)
        usage = as_text(proc.stdout)
        self.assertEqual(proc.returncode, 0,
                         "the usage line is not the judged-yes exit (rc=%s): %s"
                         % (proc.returncode, fold(as_text(proc.stderr))))
        self.assertIn("import mmdm", usage,
                      "the wrapper's own usage does not mention the import line: %s" % fold(usage))
        self.assertIn("starts with", usage,
                      "the wrapper's usage mentions the import line but not that a script starts with it: %s"
                      % fold(usage))


if __name__ == "__main__":
    unittest.main()
