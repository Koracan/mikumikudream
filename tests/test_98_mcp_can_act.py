#!/usr/bin/env python3
"""削过（票 05）：原来这里钉的是8 条英文句子断言（例如「no such entry」）；措辞不是产品面（PHILOSOPHY「判据只判事实」、test-disciplines §7/§8），删了的那一半，退出码与答案里的格子留下；产品若把这句话变成答案里的 code 格或标记，理由那一半可以重新立。
行数与键集合这一族（票 05 补判）：数出来的东西留在原样 —— 这里的「恰好 N 行」判的是「读数少了一条」这件坏法，行数多了不是合法改动会做的事；把字面量换成地板的做法试过，是放宽，已退回。
削过（票 12）：删掉的是文档例子的五条（文档那一半归票 04）、两条「已删动词」形状、四条同一拒绝在第二条入口上重演、一条慢答案的假端口臂（真会话那一条已判）与四条反证/前提。重新立：那件事实只在被删的那条入口上存在。
重新立（票 19）：setup 那一句 oracle 原来钉的是窗口脚本入口的"没有会话"拒绝；04 之后起跑线就是一份 0 模型的空工程（has_session=1 / instances=0 / has_model=0），那一句不可达。改钉同一件事在新次序上的样子：窗口入口读到那三格、set_frame(0) 是真命令，而真正短的那件事（模型）按名拒绝，且控制端口上同一个动作说的是同一句（TheEmptyProjectsMissingModelTest）。同一条新次序把 TheOperatorVerbActsOnTheWindowTest 那一条的拒绝档从入口的 refused/2 换成算子自己的 ok=false/1（会话在，拒绝的是没有模型）。
删掉（本批）：TheScreenshotVerbWritesTheWindowTest.test_it_writes_a_png_the_size_of_that_window —— 它的判据是一次经过控制端口的来回，而那条来回的客户端一侧有产品自己的 1000 ms 投递闸（那条闸由 test_92_limits_and_preferences 自己判）：机器一忙，客户端那一侧迟交，端口当场答一句具名拒绝（rc=2、stderr 空），与「真窗口写不出图」同形，判据分不开，也等不到任何一格产品读数。真窗口上同一个算子的那几格读数由 test_28_gui_screenshot 的脚本入口那条判，本模块 TheWindowFollowsThePortTest 仍在同一扇真窗口上驱动同一个算子。重新立：产品把「这一扇窗口的画已经跟上」报成一格读数，且那一次截图不再是唯一能表明它成没成的证据。
"""
# -*- coding: utf-8 -*-
"""mcp 前端能动作。

原来 test_the_usage_text_lists_no_deleted_verb 只判旧动词 session/shot 不在用法里，是旧物已删；
现在只判用法里真的有 op / py 两个动词，删除的动词返回 rc=3 由 TheScreenshotVerbWritesTheWindowTest 一带判。
重新立旧动词缺席的判据：产品把动词表作为一格读数报出来。

票 21c：把「拒绝那一行逐字含 [FAIL] mmdm-mcp: refusing:」改成判那两个值 —— [FAIL] 这个标记（docs/build 里的格式）
与拒绝身上那个动词名；refusing: 与程序名的排布是措辞，不判。重新立的条件：shim 把拒绝的动词报成一格（那时判那一格）。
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
    """起跑线上那一份空工程：这是一份会话、没有模型（原来钉的是"没有会话"，那一句今天不可达）。

    读两件事：空工程那几格（判据自己要先站在这条起跑线上），以及真正短的那样东西（模型）按名拒绝的那一句。
    """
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
    """同一个动作在控制端口上的那一句：端口那一扇窗口的会话同样是空工程。"""
    answer = _OFFSCREEN.ask_json({"op": "run_operator", "operator": "open_motion",
                                  "params": {"path": MOTION}, "context": "invoke"})
    lines = [line for line in (answer.get("log") or []) if line.startswith("[FAIL] ")]
    if not lines:
        raise AssertionError("the control port answered no refusal line for a motion on a session with no model:"
                             " %s" % fold(json.dumps(answer)))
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
    _ORACLE["missing-model"] = the_empty_projects_missing_model()
    _ORACLE["missing-model-on-the-port"] = the_ports_sentence_for_the_same_act()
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
                    self.assertIn("[FAIL]", as_text(proc.stderr), fold(as_text(proc.stderr)))
                    self.assertIn(argv[0], as_text(proc.stderr),
                                  "%s is refused without naming the verb it refused: %s"
                                  % (argv, fold(as_text(proc.stderr))))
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

    def test_a_windows_path_is_passed_through_as_a_literal(self):
        expected = request_bytes({"op": "run_script",
                                  "script": "import mmdm\nmmdm.invoke_operator('import_model', path=%r)['data']\n" % MODEL})
        proc, _answer = self.stub_call(act("import_model", path=MODEL), expected, answer_op="run_script")
        self.assertEqual(proc.returncode, 0, fold(as_text(proc.stderr)))
        literal = json.loads(expected.decode("utf-8"))["script"].split("path=", 1)[1]
        literal = literal.rsplit(")", 1)[0]
        self.assertEqual(eval(literal, {"__builtins__": {}}), MODEL,
                         "the generated call does not evaluate back to the path that was given: %r" % literal)
        for bad, name in (("\t", "TAB"), ("\a", "BEL"), ("\f", "FORMFEED"), ("\r", "CARRIAGE RETURN")):
            self.assertNotIn(bad, literal,
                             "the generated call carries a real %s character => a backslash in the path was "
                             "read as an escape: %r" % (name, literal))

    def test_the_py_verb_sends_the_code_the_three_ways_the_command_line_has(self):
        code = "import mmdm\nmmdm.invoke_operator('state')['data']\n"
        inline = request_bytes({"op": "run_script", "script": code})
        self.stub_call(["py", code], inline, answer_op="run_script")
        self.stub_call(["py", "--"], inline, stdin=code.encode("utf-8"), answer_op="run_script")
        self.stub_call(["py", "-"], inline, stdin=code.encode("utf-8"), answer_op="run_script")
        script = _write_text(os.path.join(TMP, "given.py"), code)
        expected = request_bytes({"op": "run_script", "script_path": script})
        self.stub_call(["py", "--script", script], expected, answer_op="run_script")



class TheDataRootAnswerIsDeliveredTest(unittest.TestCase):
    """rc=0 必须意味着 --data-dir 的答案已经送出去了：送不出去时必须具名拒绝，不许判 0 配零字节。"""

    def setUp(self):
        self.data = os.path.join(TMP, "data", "answer-delivery")
        os.makedirs(self.data, exist_ok=True)

    def test_an_answer_that_cannot_be_written_is_a_named_refusal(self):
        proc = run_cli(["--data-dir"], self.data, env_extra={ANSWER_FAULT: ANSWER_FAULT_DROP})
        self.assertEqual(proc.stdout, b"", "a refusal wrote to stdout: %r" % proc.stdout[:200])
        self.assertEqual(proc.returncode, 2,
                         "an answer that never got out was not refused by name (rc=%s): %s"
                         % (proc.returncode, fold(as_text(proc.stderr))))
        blob = as_text(proc.stderr)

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

    def test_an_operator_that_needs_the_context_acts_only_on_what_the_session_holds(self):
        """本意不变：这条算子借的是这一扇窗口的会话，会话手上没有东西时它不能动。

        04 之后起跑线是一份 0 模型的空工程，所以拒绝的那一档换了：入口不再拒绝（会话在），拒绝的是算子自己
        —— 答案那几格是 ok=false / exit_code=1，不是入口那一条的 refused / 2。判的是"没有模型时它没有成功、也
        没有动"，以及"有模型时同一条落在 invoke 那一路上并真的动了"。
        """
        mcp_call(self, act("new_project"), self.data)
        empty = run_mcp(["op", "motion_set_key", "--bone", BONE, "--frame", "0",
                         "--translation", "1,2,3"], self.data)
        answer = parse_json(empty.stdout)
        held = state_of(answer)
        self.assertNotEqual(empty.returncode, 0,
                            "an operator that needs this window's session answered success on an empty project: %s"
                            % fold(as_text(empty.stdout)))
        self.assertFalse(answer.get("ok"), "the empty-project answer does not say it did not run: %s"
                         % fold(as_text(empty.stdout)))
        self.assertTrue(answer.get("log"), "the refusal came back with no line saying what happened: %s"
                        % fold(as_text(empty.stdout)))
        self.assertEqual([held.get("has_model"), held.get("instances"), held.get("undo_depth")], [False, 0, 0],
                         "the refused call moved the session it could not act on: %s"
                         % fold(json.dumps(held)))
        for operator, params in door(MODEL):
            mcp_call(self, act(operator, **params), self.data)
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




class TheScreenshotVerbWritesTheWindowTest(unittest.TestCase):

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
        opened = dict((operator, mcp_call(self, act(operator, **params), self.data))
                      for operator, params in door(MODEL, MOTION))
        self.assertTrue(state_of(opened["import_model"])["has_model"],
                        "the model did not open: %s" % fold(json.dumps(opened["import_model"])))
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




class TheEmptyProjectsMissingModelTest(unittest.TestCase):
    """本意（旧 setup 里那一句 oracle）：窗口脚本入口的具名拒绝，与另一条入口说的是同一句。

    04 之后起跑线是一份 0 模型的空工程："没有会话"那一句不可达（同一跑里 set_frame(0) 是真命令），
    真正短的那件事是模型 —— 判的就是它按名拒绝，而且两条入口说的是同一句。
    """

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




class TheWrapperWaitsForALongAnswerTest(unittest.TestCase):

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
        opened = mcp_call(self, act("import_model", path=MODEL), self.data)
        self.assertTrue(state_of(opened)["has_model"], "the model did not open: %s" % fold(json.dumps(opened)))
        self.assertEqual(os.path.normcase(state_of(opened)["model_reference"]), os.path.normcase(MODEL),
                         "the reference the session reports for the current model is not the path that was given"
                         " (a Windows path with backslashes is not an escape): %r"
                         % state_of(opened)["model_reference"])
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


if __name__ == "__main__":
    unittest.main()
