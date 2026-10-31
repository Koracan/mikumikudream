#!/usr/bin/env python3
"""mcp 能动的那两面：run 与 shot 落到真宿主上。

run：三种发法（内联 / stdin / 文件）是同一条请求，成功时 result 打成一整条 JSON、两个流转到真流，
失败时那一行 message 落到 stderr 且 stdout 上没有半截 JSON，--json 打整封。
shot：真窗口上写出的那张 PNG 与它打印的那个路径，以及这里自己那一次验头。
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

from door_support import door                      # noqa: E402
from test_13_gui_shell import gui_environment      # noqa: E402
from test_28_gui_screenshot import png_ihdr        # noqa: E402
from test_92_control_port import Port              # noqa: E402
from control_port_support import (                  # noqa: E402
    ask_the_wire,
    run_code,
    wait_for_a_reading,
)
import hashing                                     # noqa: E402

import tmp_root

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
EDIT_COMPONENT = "pz"
EDIT_VALUE = "3.5"
NUL = bytes([0])
DEFAULT_SHOT_NAME = "mmdm-shot.png"
# 探活的那一条：什么也不跑，由端口线程当场答出来（它不是 kill，所以不动任何东西）
PROBE = {"type": "no_such_request_type"}


def the_host_answers(port):
    answer = ask_the_wire(port.port, PROBE)
    return PROBE["type"] in str(answer.get("message"))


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


def one_json_line(body):
    """stdout 上有没有那么一条 JSON（"没有半截 JSON" 的读法：读不出来就是没有）。"""
    try:
        return parse_json(body)
    except (ValueError, UnicodeDecodeError):
        return None


def sha256_file(path):
    return hashing.sha256_file(path)


def request_bytes(document):
    return json.dumps(document, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def published_answer(status="ok", result=None, stdout="", stderr="", message=""):
    document = {"status": status, "result": {} if result is None else result, "stdout": stdout,
                "stderr": stderr, "message": message}
    return json.dumps(document, separators=(",", ":"), ensure_ascii=False).encode("utf-8") + NUL


def act(name, **params):
    """一条 run：调一条算子，把它自己的答案（data）留在 result 里。"""
    named = "".join(", %s=%r" % (key, value) for key, value in params.items())
    return ["run", "import mmdm\nresult = mmdm.invoke_operator(%r%s)['data']\n" % (name, named)]


def act_answer(name, **params):
    """一条 run：调一条算子，把它自己那一份答案留在 result 里（有的算子不交 data）。"""
    named = "".join(", %s=%r" % (key, value) for key, value in params.items())
    return ["run", "import mmdm\nresult = mmdm.invoke_operator(%r%s)\n" % (name, named)]


def a_run(code):
    """一条 run：那段代码自己把要交回的东西放进 result。"""
    return ["run", code]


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


EMPTY_PROJECT_SCRIPT = (
    "import json\n"
    "import mmdm\n"
    "\n"
    "\n"
    "state = mmdm.invoke_operator('state')['data']\n"
    "cells = dict((name, state.get(name)) for name in ('has_session', 'has_model', 'instances', 'frame'))\n"
    "print('T98-EMPTY ' + json.dumps(cells, sort_keys=True), flush=True)\n"
    "scrub = mmdm.invoke_operator('set_frame', frame=0)\n"
    "print('T98-SCRUB ' + json.dumps({'ok': bool(scrub.get('ok'))}), flush=True)\n"
    "mmdm.invoke_operator('open_motion', path=%r)\n"
)


def run_the_window_entry(name, body):
    """窗口那一条 Python 出口（同一个 exe、同一套环境）：脚本交上去，stdout / stderr / 退出码原样回来。"""
    script = _write_text(os.path.join(TMP, "oracle", name + ".py"), body)
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for variable in ("MMDM_DATA_DIR", "MMDM_DATA_MODE", "MMDM_CONTROL_PORT_MODAL"):
        env.pop(variable, None)
    return subprocess.run([environment.exe, "python", "--script", script], stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, cwd=ROOT, env=env)


def the_empty_projects_missing_model():
    """起跑线上那一份空工程：这是一份会话、没有模型（真正短的那件事是模型）。"""
    proc = run_the_window_entry("empty-project", EMPTY_PROJECT_SCRIPT % MOTION)
    cells = None
    scrub = None
    for line in as_text(proc.stdout).splitlines():
        if line.startswith("T98-EMPTY "):
            cells = json.loads(line[len("T98-EMPTY "):])
        elif line.startswith("T98-SCRUB "):
            scrub = json.loads(line[len("T98-SCRUB "):])
    if cells is None or scrub is None:
        raise AssertionError("the window's script entry printed no empty-project reading (rc=%s): %s"
                             % (proc.returncode, fold(as_text(proc.stderr))))
    lines = [line for line in as_text(proc.stderr).splitlines() if line.startswith("[FAIL] opening motion ")]
    if not lines:
        raise AssertionError("the window's script entry printed no refusal for a motion on a session with no"
                             " model (rc=%s): %s" % (proc.returncode, fold(as_text(proc.stderr))))
    return {"cells": cells, "scrub": scrub, "refusal": lines[0]}


def the_ports_sentence_for_the_same_act():
    """同一个动作在控制端口上的那一句：端口那一扇窗口的会话同样是空工程。

    走的是这条线今天唯一的那条请求：一段脚本在端口的会话上问同一个算子，把它的那一句打出来。
    """
    answer = run_code(_OFFSCREEN.port,
                      "import mmdm\ntry:\n    mmdm.invoke_operator('open_motion', path=%r)\n"
                      "except Exception as exc:\n    print(str(exc))\n" % MOTION)
    lines = [line for line in (answer.get("stdout") or "").splitlines() if line.startswith("[FAIL] ")]
    if not lines:
        raise AssertionError("the control port answered no refusal line for a motion on a session with no model:"
                             " %s" % fold(json.dumps(answer)))
    return lines[0]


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
    _ORACLE["missing-model"] = the_empty_projects_missing_model()
    _ORACLE["missing-model-on-the-port"] = the_ports_sentence_for_the_same_act()
    _ORACLE["missing-window"] = command_line_window_refusal()


def tearDownModule():
    for port in (_DISPLAY, _OFFSCREEN):
        if port is not None:
            port.close()


def data_dir(name, target_port, pid="1"):
    return write_port_file(os.path.join(TMP, "data", name), target_port, pid=pid)


def mcp_call(test, argv, data):
    """一条成功的调用 -> 它交回来的那条 JSON（脚本自己不打印东西时，那就是 stdout 的全部）。"""
    proc = run_mcp(argv, data)
    test.assertEqual(proc.returncode, 0, "%s was refused or failed (rc=%s): %s / %s"
                     % (argv, proc.returncode, fold(as_text(proc.stderr)), fold(as_text(proc.stdout))))
    document = one_json_line(proc.stdout)
    test.assertIsNotNone(document, "%s left no JSON line on stdout: %r" % (argv, proc.stdout))
    return document


def a_clean_data_dir(name):
    path = os.path.join(TMP, "data", name)
    shutil.rmtree(path, ignore_errors=True)
    os.makedirs(path)
    return path


class TheRunVerbIsOneRequestTest(unittest.TestCase):
    """三种发法同一条请求；一份答案在终端上留下什么。"""

    def setUp(self):
        self.data = a_clean_data_dir("stub-" + self._testMethodName)

    def stub_call(self, argv, expected, stdin=None, published=None):
        answer = published if published is not None else published_answer(result=1)
        with StubPort(answer=answer) as stub:
            write_port_file(self.data, stub.port)
            proc = run_mcp(argv, self.data, stdin=stdin)
            requests = list(stub.requests)
        self.assertEqual(requests, [expected + NUL],
                         "%s: the bytes on the wire are not the request this verb says it sends:\n"
                         "  got      %r\n  expected %r" % (argv, requests, expected + NUL))
        return proc

    def test_the_three_ways_to_hand_in_code_are_the_same_request(self):
        code = "import mmdm\nresult = mmdm.invoke_operator('state')['data']\n"
        inline = request_bytes({"type": "run_script", "code": code})
        self.stub_call(["run", code], inline)
        self.stub_call(["run", "--"], inline, stdin=code.encode("utf-8"))
        self.stub_call(["run", "-"], inline, stdin=code.encode("utf-8"))
        script = _write_text(os.path.join(TMP, "given.py"), code)
        self.stub_call(["run", "--script", script], inline)

    def test_a_windows_path_is_passed_through_as_a_literal(self):
        expected = request_bytes({"type": "run_script",
                                  "code": "import mmdm\nresult = mmdm.invoke_operator('add_model', path=%r)['data']\n"
                                          % MODEL})
        proc = self.stub_call(act("add_model", path=MODEL), expected)
        self.assertEqual(proc.returncode, 0, fold(as_text(proc.stderr)))
        literal = json.loads(expected.decode("utf-8"))["code"].split("path=", 1)[1]
        literal = literal.rsplit(")", 1)[0]
        self.assertEqual(eval(literal, {"__builtins__": {}}), MODEL,
                         "the generated call does not evaluate back to the path that was given: %r" % literal)
        for bad, name in (("\t", "TAB"), ("\a", "BEL"), ("\f", "FORMFEED"), ("\r", "CARRIAGE RETURN")):
            self.assertNotIn(bad, literal,
                             "the generated call carries a real %s character => a backslash in the path was "
                             "read as an escape: %r" % (name, literal))

    def test_a_successful_run_forwards_its_two_streams_and_prints_the_result_last(self):
        published = published_answer(result={"hello": "world"}, stdout="printed\n", stderr="warned\n")
        proc = self.stub_call(["run", "1 + 1"], request_bytes({"type": "run_script", "code": "1 + 1"}),
                              published=published)
        self.assertEqual(proc.returncode, 0, fold(as_text(proc.stderr)))
        self.assertEqual(proc.stdout, b'printed\n{"hello":"world"}\n',
                         "the run's own stdout and then its result are not what stdout carries: %r" % proc.stdout)
        self.assertEqual(as_text(proc.stderr), "warned\n",
                         "the answer's stderr cell is not what stderr carries: %r" % proc.stderr)

    def test_a_failed_run_leaves_its_message_on_stderr_and_no_json_on_stdout(self):
        published = published_answer(status="error", stdout="printed before the crash\n",
                                     stderr="Traceback (most recent call last):\nValueError: boom\n",
                                     message="ValueError: boom")
        proc = self.stub_call(["run", "raise ValueError"], request_bytes({"type": "run_script",
                                                                         "code": "raise ValueError"}),
                              published=published)
        self.assertEqual(proc.returncode, 1, "a failed run is exit code 1, got %r" % proc.returncode)
        self.assertIsNone(one_json_line(proc.stdout),
                          "a failed run left a JSON line on stdout: %r" % proc.stdout)
        self.assertEqual(proc.stdout, b"printed before the crash\n",
                         "what the script printed is not on stdout: %r" % proc.stdout)
        text = as_text(proc.stderr)
        self.assertIn("Traceback", text, "the traceback cell is not on stderr: %s" % fold(text))
        self.assertIn("ValueError: boom", text, "the message line is not on stderr: %s" % fold(text))

    def test_json_prints_the_whole_answer(self):
        document = {"status": "ok", "result": {"a": 1}, "stdout": "printed\n", "stderr": "",
                    "message": ""}
        published = published_answer(**document)
        proc = self.stub_call(["run", "--json", "1 + 1"], request_bytes({"type": "run_script", "code": "1 + 1"}),
                              published=published)
        self.assertEqual(proc.returncode, 0, fold(as_text(proc.stderr)))
        self.assertEqual(one_json_line(proc.stdout), document,
                         "--json did not print the whole answer: %r" % proc.stdout)
        self.assertEqual(proc.stderr, b"", "--json wrote the streams out separately as well: %r" % proc.stderr)

    def test_the_hint_of_a_json_line_that_only_looks_like_one_is_no_json(self):
        published = published_answer(status="error", stdout='{"half": ', message="ValueError: boom")
        proc = self.stub_call(["run", "1 + 1"], request_bytes({"type": "run_script", "code": "1 + 1"}),
                              published=published)
        self.assertEqual(proc.returncode, 1, fold(as_text(proc.stderr)))
        self.assertIsNone(one_json_line(proc.stdout), "half a JSON line was read as one: %r" % proc.stdout)


class TheDataRootAnswerIsDeliveredTest(unittest.TestCase):
    """rc=0 必须意味着 --data-dir 的答案已经送出去了：送不出去时必须具名拒绝，不许判 0 配零字节。"""

    def setUp(self):
        self.data = a_clean_data_dir("answer-delivery")

    def test_the_wrapper_names_what_it_received_when_the_child_cannot_deliver(self):
        with StubPort(answer=published_answer(result=1)) as stub:
            write_port_file(self.data, stub.port)
            proc = run_mcp(["run", "result = 1"], self.data, env_extra={ANSWER_FAULT: ANSWER_FAULT_DROP})
        blob = as_text(proc.stderr)
        self.assertEqual(proc.returncode, 2,
                         "the wrapper did not refuse although the data-root answer could never be"
                         " written (rc=%s): %s / %s"
                         % (proc.returncode, fold(blob), fold(as_text(proc.stdout))))
        self.assertEqual(proc.stdout, b"", "a refusal wrote to stdout: %r" % proc.stdout[:200])


class TheRunActsOnTheWindowTest(unittest.TestCase):

    def setUp(self):
        self.data = data_dir("offscreen", _OFFSCREEN.port)

    def test_a_run_brings_the_result_it_filled_back(self):
        proc = run_mcp(a_run("result = {'hello': 'world'}\nprint('printed by the script')\n"), self.data)
        self.assertEqual(proc.returncode, 0, "the window refused a plain script: %s"
                         % fold(as_text(proc.stderr)))
        self.assertEqual(proc.stdout, b'printed by the script\n{"hello":"world"}\n',
                         "a successful run does not leave what was printed and then its result: %r"
                         % proc.stdout)
        whole = run_mcp(["run", "--json", "result = 2 + 3"], self.data)
        self.assertEqual(whole.returncode, 0, fold(as_text(whole.stderr)))
        answer = parse_json(whole.stdout)
        self.assertEqual(answer["status"], "ok", "the whole answer is not ok: %r" % answer)
        self.assertEqual(answer["result"], 5, "the result cell is not what the script filled: %r" % answer)
        self.assertEqual(answer["message"], "", "a successful answer carries a message: %r" % answer)
        self.assertEqual(answer["stderr"], "", "a quiet run carries stderr: %r" % answer)

    def test_a_crashing_run_leaves_the_traceback_and_the_message_on_stderr(self):
        proc = run_mcp(a_run("result = {'before': True}\nprint('printed')\nraise ValueError('boom')\n"),
                       self.data)
        self.assertEqual(proc.returncode, 1, "a crash is a failed run (rc=%r): %s"
                         % (proc.returncode, fold(as_text(proc.stdout))))
        self.assertIsNone(one_json_line(proc.stdout), "a crash left a JSON line on stdout: %r" % proc.stdout)
        self.assertIn("printed", as_text(proc.stdout), "what was printed before the crash is gone: %r"
                      % proc.stdout)
        text = as_text(proc.stderr)
        self.assertIn("ValueError", text, "the traceback does not name what was raised: %s" % fold(text))
        whole = run_mcp(["run", "--json", "result = {'before': True}\nraise ValueError('boom')\n"], self.data)
        answer = parse_json(whole.stdout)
        self.assertEqual(answer["status"], "error", "the whole answer does not say it failed: %r" % answer)
        self.assertEqual(answer["result"], {"before": True},
                         "what the script had already put in result is lost: %r" % answer)
        self.assertIn("Traceback", answer["stderr"], "the traceback cell is empty: %r" % answer)

    def test_an_operator_that_needs_this_window_acts_only_on_what_the_session_holds(self):
        mcp_call(self, act("new_project"), self.data)
        before = mcp_call(self, act("state"), self.data)
        empty = run_mcp(a_run("import mmdm\nresult = mmdm.invoke_operator('motion_set_key', bone=%r, frame=0,"
                              " translation='1,2,3')['data']\n" % BONE), self.data)
        self.assertEqual(empty.returncode, 1,
                         "an operator that needs this window's session answered success on an empty project: %s"
                         % fold(as_text(empty.stdout)))
        self.assertIsNone(one_json_line(empty.stdout), "the refused call printed a result: %r" % empty.stdout)
        self.assertTrue(as_text(empty.stderr).strip(), "the refusal came back with no line saying what happened")
        after = mcp_call(self, act("state"), self.data)
        self.assertEqual([after.get("has_model"), after.get("instances"), after.get("undo_depth")],
                         [before.get("has_model"), before.get("instances"), before.get("undo_depth")],
                         "the refused call moved the session it could not act on: %s" % fold(json.dumps(after)))
        for operator, params in door(MODEL):
            mcp_call(self, act(operator, **params), self.data)
        opened = mcp_call(self, act("state"), self.data)
        edited = mcp_call(self, act_answer("motion_set_key", bone=BONE, frame="0", translation="1,2,3"),
                          self.data)
        self.assertIs(edited.get("ok"), True, "the operator's own answer did not come back as the result: %r"
                      % edited)
        self.assertIn(BONE, " ".join(str(line) for line in edited.get("log") or []),
                      "the operator did not act on the model the session holds (its own lines have to name"
                      " the bone it found there): %r" % edited)
        now = mcp_call(self, act("state"), self.data)
        self.assertIs(now.get("has_model"), True, "the session lost the model that operator acted on: %r" % now)


class TheShotVerbWritesTheWindowTest(unittest.TestCase):

    def setUp(self):
        self.work = os.path.join(TMP, "shots", self._testMethodName)
        shutil.rmtree(self.work, ignore_errors=True)
        os.makedirs(self.work)

    def test_a_headless_shell_cannot_be_shot_and_nothing_lands(self):
        out = os.path.join(self.work, "headless.png")
        proc = run_mcp(["shot", out], data_dir("offscreen", _OFFSCREEN.port))
        self.assertEqual(proc.returncode, 1, "a headless shell is not a window, so this shot fails: %s"
                         % fold(as_text(proc.stderr)))
        self.assertEqual(proc.stdout, b"", "a failed shot printed a path: %r" % proc.stdout)
        text = as_text(proc.stderr)
        self.assertIn(_ORACLE["missing-window"], text,
                      "the shot's failure does not carry the sentence the command line prints for the same"
                      " act:\n  shot          %s\n  command line  %r"
                      % (fold(text), _ORACLE["missing-window"]))
        self.assertFalse(os.path.isfile(out), "a refused shot left half a product behind: %s" % out)

    def test_the_window_really_writes_a_png_and_the_path_it_prints_is_that_one(self):
        out = os.path.join(self.work, "display.png")
        proc = run_mcp(["shot", out], data_dir("display", _DISPLAY.port))
        self.assertEqual(proc.returncode, 0, "this window could not be written into a PNG: %s"
                         % fold(as_text(proc.stderr)))
        self.assertEqual(as_text(proc.stdout), out + "\n",
                         "a successful shot does not print exactly the path it wrote: %r" % proc.stdout)
        self.assertTrue(os.path.isfile(out), "the shot printed a path and wrote nothing: %s" % out)
        geometry = mcp_call(self, act("window"), data_dir("display", _DISPLAY.port))
        self.assertEqual(png_ihdr(out)[:2], (geometry["width"], geometry["height"]),
                         "the picture is not this window's own pixel pair: IHDR=%r window=%r"
                         % (png_ihdr(out)[:2], (geometry["width"], geometry["height"])))

    def test_the_default_name_is_a_picture_in_this_directory(self):
        default = os.path.join(TMP, DEFAULT_SHOT_NAME)
        if os.path.isfile(default):
            os.remove(default)
        proc = run_mcp(["shot"], data_dir("display", _DISPLAY.port))
        self.assertEqual(proc.returncode, 0, "the shot with no path failed: %s" % fold(as_text(proc.stderr)))
        self.assertEqual(as_text(proc.stdout), default + "\n",
                         "the default name is not this directory's own: %r" % proc.stdout)
        self.assertTrue(os.path.isfile(default), "the default product is not there: %s" % default)
        png_ihdr(default)


class TheWindowFollowsThePortTest(unittest.TestCase):
    """grab() 抓不到 GPU 画出来的那张画，所以屏幕上变没变只能由窗口自己写出的 PNG 判。"""

    def setUp(self):
        self.data = data_dir("display", _DISPLAY.port)
        self.work = os.path.join(TMP, "follows", self._testMethodName)
        shutil.rmtree(self.work, ignore_errors=True)
        os.makedirs(self.work)

    def test_a_change_through_the_wrapper_moves_that_window_s_pixels(self):
        for operator, params in door(MODEL, MOTION):
            mcp_call(self, act(operator, **params), self.data)
        mcp_call(self, act("select_bone", index="0"), self.data)
        mcp_call(self, act("set_frame", frame="5"), self.data)
        self.assertTrue(mcp_call(self, act("window"), self.data).get("has_window"),
                        "that window says it is not really there, so its PNGs judge nothing")

        identity_before = mcp_call(self, act("appearance"), self.data).get("upload_identity")
        before = os.path.join(self.work, "display-before.png")
        after = os.path.join(self.work, "display-after.png")
        first = run_mcp(["shot", before], self.data)
        self.assertEqual(first.returncode, 0, "the first shot failed: %s" % fold(as_text(first.stderr)))

        changed = mcp_call(self, act("edit_pose", component=EDIT_COMPONENT, value=EDIT_VALUE), self.data)
        self.assertIsNotNone(changed.get("undo_depth"), "the change carries no session readings to judge it with")
        second = run_mcp(["shot", after], self.data)
        self.assertEqual(second.returncode, 0, "the second shot failed: %s" % fold(as_text(second.stderr)))
        identity_after = mcp_call(self, act("appearance"), self.data).get("upload_identity")

        self.assertNotEqual(identity_before, identity_after,
                            "the viewport still holds the bytes it held before the change (identity %s): "
                            "the window did not follow this session" % identity_before)
        self.assertNotEqual(sha256_file(before), sha256_file(after),
                            "the two pictures of that real window are byte for byte the same, although the"
                            " session changed in between:\n  before %s (%d bytes)\n  after  %s (%d bytes)"
                            % (sha256_file(before), os.path.getsize(before),
                               sha256_file(after), os.path.getsize(after)))


class TheEmptyProjectsMissingModelTest(unittest.TestCase):
    """窗口脚本入口的具名拒绝，与另一条入口说的是同一句（起跑线上真正短的那件事是模型）。"""

    def test_the_empty_project_refuses_by_name_and_both_entries_print_the_same_sentence(self):
        empty = _ORACLE["missing-model"]
        cells = empty["cells"]
        self.assertEqual([cells.get("has_session"), cells.get("has_model"), cells.get("instances")],
                         [True, False, 0],
                         "this run did not start on the empty project (has_session / has_model / instances read"
                         " %s): the refusal below would be judged on another starting line"
                         % json.dumps(cells, sort_keys=True))
        self.assertTrue(empty["scrub"]["ok"],
                        "a frame scrub on an empty project was refused: the missing-session refusal is not just"
                        " unreachable, a real command went red")
        self.assertIn("no model", empty["refusal"],
                      "the refusal does not say what is missing (the model): %r" % empty["refusal"])
        self.assertEqual(_ORACLE["missing-model-on-the-port"], empty["refusal"],
                         "the two entries refuse the same act with two different sentences:\n"
                         "  window script %r\n  control port  %r"
                         % (empty["refusal"], _ORACLE["missing-model-on-the-port"]))


class TheRefusalIsTheCommandLinesSentenceTest(unittest.TestCase):

    def test_an_unknown_operator_name_is_the_line_the_command_line_prints(self):
        proc = run_mcp(a_run("import mmdm\nresult = mmdm.invoke_operator(%r)['data']\n" % UNKNOWN_OPERATOR),
                       data_dir("offscreen", _OFFSCREEN.port))
        self.assertEqual(proc.returncode, 1, "an operator nobody has is a failed run: %s"
                         % fold(as_text(proc.stderr)))
        text = as_text(proc.stderr)
        self.assertIn(UNKNOWN_OPERATOR, text, "the failure has to name that operator: %s" % fold(text))
        self.assertIn(_ORACLE["unknown-operator"], text,
                      "the refusal line of the port and the one the command line prints are no longer the"
                      " same:\n  port         %s\n  command line %r" % (fold(text), _ORACLE["unknown-operator"]))


class TheWrapperWaitsForALongAnswerTest(unittest.TestCase):

    def test_a_script_that_really_sleeps_on_the_live_session_still_brings_its_answer_back(self):
        slept = 3.0
        code = "result = 5\n__import__('time').sleep(%r)\n" % slept
        result = {}

        def call_it():
            result["proc"] = run_mcp(a_run(code), data_dir("offscreen", _OFFSCREEN.port))

        caller = threading.Thread(target=call_it, daemon=True)
        caller.start()
        # 前提：这一跑还压在路上，而宿主照旧答得出东西 —— 所以下面等到的答案是一条真的等回来的答案。
        wait_for_a_reading(lambda: the_host_answers(_OFFSCREEN), lambda answering: answering,
                           what="the host to answer the wire while that run is still in flight")
        self.assertTrue(caller.is_alive(),
                        "the answer was already back before the host had answered a single probe: this case "
                        "judges nothing about a long one")
        caller.join()
        proc = result["proc"]
        self.assertEqual(proc.returncode, 0, "a sleeping script on the live session was cut off: %s"
                         % fold(as_text(proc.stderr)))
        self.assertEqual(one_json_line(proc.stdout), 5, "the long answer did not bring its result back: %r"
                         % proc.stdout)


class TheUndoStackMovesTest(unittest.TestCase):

    def setUp(self):
        self.data = data_dir("offscreen", _OFFSCREEN.port)
        self.work = os.path.join(TMP, "undo", self._testMethodName)
        shutil.rmtree(self.work, ignore_errors=True)
        os.makedirs(self.work)

    def test_a_change_moves_the_undo_depth_and_one_undo_puts_the_session_back(self):
        opened = mcp_call(self, act("add_model", path=MODEL), self.data)
        self.assertTrue(opened["has_model"], "the model did not open: %s" % fold(json.dumps(opened)))
        self.assertEqual(os.path.normcase(opened["model_reference"]), os.path.normcase(MODEL),
                         "the reference the session reports for the current model is not the path that was given"
                         " (a Windows path with backslashes is not an escape): %r" % opened["model_reference"])
        mcp_call(self, act("select_bone", index="0"), self.data)

        before_dump = os.path.join(self.work, "before.jsonl")
        after_dump = os.path.join(self.work, "after.jsonl")
        undone_dump = os.path.join(self.work, "undone.jsonl")
        for path in (before_dump, after_dump, undone_dump):
            if os.path.isfile(path):
                os.remove(path)
        first = mcp_call(self, act("dump_bones", output=before_dump), self.data)
        before = first
        self.assertTrue(os.path.isfile(before_dump), "dump_bones wrote nothing: %s" % fold(json.dumps(first)))

        changed = mcp_call(self, act("edit_pose", component=EDIT_COMPONENT, value=EDIT_VALUE), self.data)
        after = changed
        self.assertGreater(after["undo_depth"], before["undo_depth"],
                           "a change made through the wrapper did not move the undo depth: %d -> %d"
                           % (before["undo_depth"], after["undo_depth"]))
        mcp_call(self, act("dump_bones", output=after_dump), self.data)
        with open(after_dump, "rb") as handle:
            edited = handle.read()
        with open(before_dump, "rb") as handle:
            original = handle.read()
        self.assertNotEqual(edited, original,
                            "the change is invisible in the session's own dump => nothing was edited")

        undone = mcp_call(self, act("undo"), self.data)
        restored = undone
        self.assertEqual(restored["undo_cursor"], before["undo_cursor"],
                         "one undo did not put the undo cursor back where it was: %d -> %d -> %d"
                         % (before["undo_cursor"], after["undo_cursor"], restored["undo_cursor"]))
        mcp_call(self, act("dump_bones", output=undone_dump), self.data)
        with open(undone_dump, "rb") as handle:
            back = handle.read()
        self.assertEqual(back, original,
                         "one undo did not bring the session back to the state it had before the change")
        now = mcp_call(self, act("state"), self.data)
        for field in ("has_model", "model_path", "frame", "selected_bone", "selected_bone_name", "bones"):
            with self.subTest(field=field):
                self.assertEqual(now[field], before[field],
                                 "after one undo the %s of the session is not the one it had before" % field)


if __name__ == "__main__":
    unittest.main()
