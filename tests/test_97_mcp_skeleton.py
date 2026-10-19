#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import ast
import json
import os
import shlex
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

from test_133_the_first_windowless_host import (        # noqa: E402
    a_running_host, environment as host_environment)
import portable_common as common                       # noqa: E402
import python_embed                                    # noqa: E402

import tmp_root

TMP = tmp_root.tmp_dir("t97-mcp-skeleton")
STAGE = os.path.join(TMP, "package")
SYSTEM_PATH = r"C:\Windows\system32;C:\Windows"
PS_HOME = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                       "System32", "WindowsPowerShell", "v1.0")
BASH = shutil.which("bash")
POWERSHELL = shutil.which("powershell")
SHIM_FILES = ("mmdm-mcp", "mmdm-mcp.ps1", "mmdm-mcp.py")
PORT_FILE_NAME = "control-port.json"
# 判据自己造的端口文件里，协议版本故意不是产品那个字符串：包装程序不认版本，只把响应送出去。
DECOY_PROTOCOL = "mmdm.control/999"
LOSING_PORT = 1
NUL = bytes([0])
WRAPPER = os.path.join(ROOT, "mcp", "mmdm-mcp.py")

_ARCHIVE = None


def setUpModule():
    if os.path.isdir(TMP):
        shutil.rmtree(TMP)
    os.makedirs(TMP)
    global _ARCHIVE
    _ARCHIVE = python_embed.require()
    build_package(STAGE)


def build_package(where, with_exe=True, with_python=True):
    if os.path.isdir(where):
        shutil.rmtree(where)
    os.makedirs(where)
    if with_exe:
        shutil.copyfile(os.path.join(ROOT, "build", "mmdm.exe"), os.path.join(where, "mmdm.exe"))
    if with_python:
        python_embed.stage_runtime(where, _ARCHIVE)
    os.makedirs(os.path.join(where, "mcp"))
    for name in SHIM_FILES:
        shutil.copyfile(os.path.join(ROOT, "mcp", name), os.path.join(where, "mcp", name))
    return where


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def as_text(value):
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    return value or ""


def parse_json(body):
    return json.loads(as_text(body).rstrip("\x00"))


def normalized_path(text):
    shown = str(text).replace("\\", "/")
    if shown.startswith("/") and len(shown) > 2 and shown[2] == "/":
        shown = shown[1] + ":" + shown[2:]
    return os.path.normcase(shown).rstrip("/")




def shim_env(package, data_dir=None, extra_path=()):
    env = common.purified_env()
    env["PATH"] = os.pathsep.join([os.path.join(package, "mcp")] + list(extra_path) + [SYSTEM_PATH])
    if data_dir:
        env["MMDM_DATA_DIR"] = data_dir
    return env


def ps_command_env(package, data_dir=None):
    """Windows PowerShell 5.1 的 -Command 在剥得只剩几个变量的环境里起不来（error 8009001d），-File 起得来。"""
    env = dict((name, value) for name, value in os.environ.items() if not name.startswith("MMDM_"))
    env["PATH"] = os.pathsep.join([os.path.join(package, "mcp"), PS_HOME, SYSTEM_PATH])
    if data_dir:
        env["MMDM_DATA_DIR"] = data_dir
    return env


def run_bash_shim(package, argv, data_dir=None, stdin=None, by_name=False):
    if BASH is None:
        raise AssertionError("there is no bash on this machine, so the bash shim of this package cannot be "
                             "judged at all (a shim that cannot be run is not a green)")
    shim = os.path.join(package, "mcp", "mmdm-mcp")
    if by_name:
        env = shim_env(package, data_dir=data_dir, extra_path=[os.path.dirname(BASH)])
        command = "mmdm-mcp " + " ".join(shlex.quote(item) for item in argv)
        argv = [BASH, "-c", command]
    else:
        env = shim_env(package, data_dir=data_dir)
        argv = [BASH, shim] + list(argv)
    return subprocess.run(argv, input=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          env=env, cwd=TMP)


def run_ps_shim(package, argv, data_dir=None, stdin=None, by_name=False):
    """PowerShell 的 -Command 拿到的是它自己的 0/1，只有 -File 才把脚本里 exit N 的那个 N 原样传出来（实测）。"""
    if POWERSHELL is None:
        raise AssertionError("there is no powershell on this machine, so the ps1 shim of this package cannot "
                             "be judged at all (a shim that cannot be run is not a green)")
    shim = os.path.join(package, "mcp", "mmdm-mcp.ps1")
    if by_name:
        env = ps_command_env(package, data_dir=data_dir)
        command = "mmdm-mcp " + " ".join("'" + item.replace("'", "''") + "'" for item in argv)
        argv = [POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command]
    else:
        env = shim_env(package, data_dir=data_dir)
        argv = [POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", shim] + list(argv)
    return subprocess.run(argv, input=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          env=env, cwd=TMP)




def raw_request(port, payload):
    sock = socket.create_connection(("127.0.0.1", port))
    try:
        sock.sendall(payload + b"\x00")
        chunks = []
        while True:
            chunk = sock.recv(65536)
            if not chunk:
                break
            chunks.append(chunk)
    finally:
        sock.close()
    return b"".join(chunks)


def read_request(conn):
    request = b""
    while NUL not in request:
        chunk = conn.recv(65536)
        if not chunk:
            break
        request += chunk
    return request


class StubPort(object):

    def __init__(self, answer=None, relay_to=None, hold=False):
        self.answer = answer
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
            request = read_request(conn)
            self.received.set()
            if self.hold:
                self._release.wait()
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


def write_port_file(data_dir, port, pid="1", address="127.0.0.1", protocol=DECOY_PROTOCOL):
    config = os.path.join(data_dir, "config")
    os.makedirs(config, exist_ok=True)
    body = {"address": address, "port": port, "protocol": protocol, "pid": str(pid),
            "authentication": "none",
            "limits": {"max_request_bytes": 1048576, "client_timeout_ms": 1000, "send_timeout_ms": 10000}}
    path = os.path.join(config, PORT_FILE_NAME)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(body) + "\n")
    return path


def fixed_answer(exit_code, protocol=DECOY_PROTOCOL):
    text = "line - one\r\nline two\ttab é 棒 \"quoted\" {braces} back\\slash"
    escaped = json.dumps(text, ensure_ascii=False)[1:-1]
    body = ('{"protocol":"%s","op":"status","ok":true,"exit_code":%d,"text":"%s"}'
            % (protocol, exit_code, escaped))
    return body.encode("utf-8") + b"\x00"


def tried_locations(text):
    marker = "(tried: "
    start = text.find(marker)
    if start < 0:
        return None
    end = text.find(")", start)
    if end < 0:
        return None
    return [item.strip() for item in text[start + len(marker):end].split(",")]




class TheWrapperFindsItsOwnWayTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.package = STAGE

    def test_the_package_root_is_the_shims_parent_and_the_export_says_so(self):
        proc = run_bash_shim(self.package, ["list"])
        self.assertEqual(proc.returncode, 0, "the wrapper refused to list: %s" % fold(as_text(proc.stderr)))
        document = parse_json(proc.stdout)
        self.assertEqual(document.get("source"), os.path.join(self.package, "mmdm.exe") + " --api-json",
                         "the export the wrapper read is not the one inside this package: %r"
                         % document.get("source"))
        self.assertTrue(document.get("operators"),
                        "the operator list came back empty: %s" % fold(as_text(proc.stdout)))

    def test_the_data_root_is_asked_of_the_non_qt_exe_not_invented(self):
        proc = run_bash_shim(self.package, ["status"], data_dir=None)
        self.assertEqual(proc.returncode, 2, "without a live window status has to be a refusal (rc=2): %s"
                         % fold(as_text(proc.stderr)))
        asked = subprocess.run([os.path.join(self.package, "mmdm.exe"), "--data-dir"],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(asked.returncode, 0, "the packaged exe cannot report its data dirs: %s"
                         % fold(as_text(asked.stdout)))
        config = None
        for line in as_text(asked.stdout).splitlines():
            if "config dir:" in line:
                config = line.split("config dir:", 1)[1].strip()
        self.assertIsNotNone(config, "the exe --data-dir printed no config dir line: %s"
                             % fold(as_text(asked.stdout)))
        wanted = os.path.join(config, PORT_FILE_NAME)
        self.assertIn(normalized_path(wanted), normalized_path(as_text(proc.stderr)),
                      "the refusal does not name the port file under the data root that exe reports (%s): %s"
                      % (wanted, fold(as_text(proc.stderr))))

    def test_this_package_has_no_window_program_to_wake(self):
        present = sorted(os.listdir(self.package))
        for name in ("mmdm_gui.exe", "MikuMikuDream.exe"):
            self.assertNotIn(name, present,
                             "the staged package holds a window program (%s) => 'discovery never wakes it' "
                             "would not be judged by these cases" % name)
        self.assertEqual([name for name in present if "qt6" in name.lower()], [],
                         "the staged package holds Qt runtime libraries: %s" % present)
        proc = run_bash_shim(self.package, ["status"], data_dir=None)
        text = as_text(proc.stderr)
        for name in ("mmdm_gui.exe", "MikuMikuDream.exe"):
            self.assertNotIn(name, text, "a refusal names the window program (%s): %s" % (name, fold(text)))
        for name in SHIM_FILES:
            with open(os.path.join(ROOT, "mcp", name), encoding="utf-8") as handle:
                source = handle.read()
            for window in ("mmdm_gui", "MikuMikuDream"):
                self.assertNotIn(window, source, "%s names the window program (%s): there is a road to waking "
                                 "it after all" % (name, window))

    def test_a_missing_piece_is_a_named_refusal_listing_every_location_it_tried(self):
        bare = build_package(os.path.join(TMP, "package-without-the-exe"), with_exe=False)
        expected = os.path.join(bare, "mmdm.exe")
        for argv in (["status"], ["list"], ["help", "bake"]):
            proc = run_bash_shim(bare, argv)
            self.assertEqual(proc.returncode, 2, "%s without the exe is not a refusal (rc=%s): %s"
                             % (argv, proc.returncode, fold(as_text(proc.stderr))))
            self.assertEqual(proc.stdout, b"", "a refusal wrote to stdout: %r" % proc.stdout)
            text = as_text(proc.stderr)
            self.assertIn("[FAIL] mmdm-mcp: refusing:", text,
                          "%s: the refusal does not announce itself: %s" % (argv, fold(text)))
            self.assertIn("mmdm.exe", text, "%s: the refusal does not name what is missing: %s"
                          % (argv, fold(text)))
            self.assertEqual(tried_locations(text), [expected],
                             "%s: the refusal has to list every location it tried and nothing else; got %r"
                             % (argv, tried_locations(text)))

    def test_a_missing_runtime_is_a_named_refusal_from_the_shim_itself(self):
        bare = build_package(os.path.join(TMP, "package-without-the-runtime"), with_python=False)
        expected = os.path.join(bare, "python", "python.exe")
        for label, proc in (("bash", run_bash_shim(bare, ["list"])),
                            ("ps1", run_ps_shim(bare, ["list"]))):
            self.assertEqual(proc.returncode, 2, "the %s shim did not refuse when the runtime is missing "
                             "(rc=%s): %s" % (label, proc.returncode, fold(as_text(proc.stderr))))
            self.assertEqual(proc.stdout, b"", "the %s shim wrote to stdout: %r" % (label, proc.stdout))
            text = as_text(proc.stderr)
            self.assertIn("[FAIL] mmdm-mcp: refusing:", text, "%s: %s" % (label, fold(text)))
            tried = tried_locations(text)
            self.assertEqual(len(tried or []), 1,
                             "%s: exactly one location has to be tried and listed, got %r" % (label, tried))
            self.assertTrue(normalized_path(tried[0]).endswith(normalized_path(expected)),
                            "the %s shim does not name the runtime it looked for (%s): %s"
                            % (label, expected, fold(text)))




class BothShimsWorkOnPathAloneTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.package = STAGE

    def test_the_package_ships_two_shims_and_no_cmd_script(self):
        shipped = sorted(os.listdir(os.path.join(self.package, "mcp")))
        self.assertEqual(shipped, sorted(SHIM_FILES),
                         "the shipped shim set is not the two shims plus the program: %s" % shipped)
        for name in shipped:
            self.assertFalse(name.lower().endswith((".cmd", ".bat")),
                             "%s is a cmd script: cmd code pages are a real Windows problem" % name)

    def test_the_bash_shim_answers_with_only_its_folder_on_path(self):
        listed = run_bash_shim(self.package, ["list"], by_name=True)
        self.assertEqual(listed.returncode, 0, "the bash shim found no command to run: %s"
                         % fold(as_text(listed.stderr)))
        self.assertTrue(parse_json(listed.stdout).get("operators"),
                        "no operators: %s" % fold(as_text(listed.stdout)))
        helped = run_bash_shim(self.package, ["help", "bake"], by_name=True)
        self.assertEqual(helped.returncode, 0, "help through the bash shim: %s" % fold(as_text(helped.stderr)))
        self.assertEqual(parse_json(helped.stdout).get("name"), "bake",
                         "help did not answer for bake: %s" % fold(as_text(helped.stdout)))

    def test_the_ps1_shim_answers_with_only_its_folder_on_path(self):
        listed = run_ps_shim(self.package, ["list"], by_name=True)
        self.assertEqual(listed.returncode, 0, "the ps1 shim found no command to run: %s"
                         % fold(as_text(listed.stderr)))
        self.assertTrue(parse_json(listed.stdout).get("operators"),
                        "no operators: %s" % fold(as_text(listed.stdout)))
        bash_listed = run_bash_shim(self.package, ["list"])
        self.assertEqual(listed.stdout, bash_listed.stdout,
                         "the two shims answered differently for the same question:\n%s\n%s"
                         % (fold(as_text(listed.stdout)), fold(as_text(bash_listed.stdout))))

    def test_both_shims_refuse_the_same_way_when_there_is_no_live_window(self):
        bash_proc = run_bash_shim(self.package, ["status"])
        ps_proc = run_ps_shim(self.package, ["status"])
        self.assertEqual(bash_proc.returncode, 2, fold(as_text(bash_proc.stderr)))
        self.assertEqual(ps_proc.returncode, 2, "the ps1 shim's exit code is not the program's (it is read "
                         "through -File, which is the form that really hands it out): %s"
                         % fold(as_text(ps_proc.stderr)))
        self.assertEqual(bash_proc.stdout, b"")
        self.assertEqual(ps_proc.stdout, b"")
        self.assertIn("no live host", as_text(ps_proc.stderr), fold(as_text(ps_proc.stderr)))

    def test_an_unknown_subcommand_is_not_a_refusal(self):
        for label, proc in (("bash", run_bash_shim(self.package, ["nope"])),
                            ("ps1", run_ps_shim(self.package, ["nope"]))):
            self.assertEqual(proc.returncode, 3, "%s: no such subcommand has to be rc=3: %s"
                             % (label, fold(as_text(proc.stderr))))
            self.assertIn("nope", as_text(proc.stderr), "%s: the answer does not name it: %s"
                          % (label, fold(as_text(proc.stderr))))




class NoLiveWindowTest(unittest.TestCase):

    def setUp(self):
        self.data = os.path.join(TMP, "no-window", self._testMethodName)
        if os.path.isdir(self.data):
            shutil.rmtree(self.data)
        os.makedirs(self.data)

    def test_without_a_port_file_it_refuses_by_name_and_never_looks_like_a_reading(self):
        proc = run_bash_shim(STAGE, ["status"], data_dir=self.data)
        self.assertEqual(proc.returncode, 2, fold(as_text(proc.stderr)))
        self.assertEqual(proc.stdout, b"", "a refusal wrote a reading to stdout: %r" % proc.stdout)
        text = as_text(proc.stderr)
        self.assertIn("no live host is publishing a control port", text, fold(text))
        self.assertIn(normalized_path(os.path.join(self.data, "config", PORT_FILE_NAME)),
                      normalized_path(text),
                      "the refusal has to name the port file it looked for: %s" % fold(text))
        self.assertFalse(os.path.isfile(os.path.join(self.data, "config", PORT_FILE_NAME)),
                         "a port file appeared while refusing => something started a headless session: %s"
                         % sorted(os.listdir(os.path.join(self.data, "config"))))

    def test_a_port_file_that_points_at_nobody_refuses_by_name(self):
        write_port_file(self.data, LOSING_PORT, pid="424242")
        proc = run_bash_shim(STAGE, ["status"], data_dir=self.data)
        self.assertEqual(proc.returncode, 2, fold(as_text(proc.stderr)))
        self.assertEqual(proc.stdout, b"", "a refusal wrote a reading to stdout: %r" % proc.stdout)
        text = as_text(proc.stderr)
        self.assertIn("127.0.0.1:%d" % LOSING_PORT, text,
                      "the refusal has to name the address it tried: %s" % fold(text))
        self.assertIn("424242", text, "the refusal does not say which window that port file belonged to: %s"
                      % fold(text))
        self.assertIn("no live host", text,
                      "the refusal does not name the first cause (no live host is publishing it): %s"
                      % fold(text))
        self.assertIn("cannot take this connection", text,
                      "the refusal does not name the second cause (the port cannot take this connection"
                      " right now): %s" % fold(text))
        try:
            socket.create_connection(("127.0.0.1", LOSING_PORT))
            self.fail("something is listening on 127.0.0.1:%d => this criterion cannot be judged"
                      % LOSING_PORT)
        except OSError as exc:
            marker = str(exc).split("]")[0] + "]"
        self.assertIn(marker, text,
                      "the refusal dropped the operating system's own words (%r): %s" % (marker, fold(text)))

    def test_one_call_connects_once_and_never_retries(self):
        with open(os.path.join(ROOT, "mcp", "mmdm-mcp.py"), encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        connects, inside_loops = [], set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and getattr(node.func, "attr", None) == "create_connection":
                connects.append(node)
            if isinstance(node, (ast.For, ast.While)):
                inside_loops.update(ast.dump(inner) for inner in ast.walk(node))
        self.assertEqual(len(connects), 1,
                         "the wrapper connects from %d places => 'one call = one connection' is not"
                         " readable from the source" % len(connects))
        self.assertNotIn(ast.dump(connects[0]), inside_loops,
                         "the single connect sits inside a loop => that is a retry")
        with StubPort(answer=fixed_answer(0)) as stub:
            write_port_file(self.data, stub.port)
            proc = run_bash_shim(STAGE, ["status"], data_dir=self.data)
            connections = len(stub.requests)
        self.assertEqual(proc.returncode, 0,
                         "the stub port did not answer that one call: %s" % fold(as_text(proc.stderr)))
        self.assertEqual(connections, 1,
                         "one call made %d connections to the port => something retries" % connections)

    def test_list_and_help_work_without_a_live_window_and_send_not_a_single_request(self):
        with StubPort(answer=fixed_answer(0)) as stub:
            write_port_file(self.data, stub.port)
            listed = run_bash_shim(STAGE, ["list"], data_dir=self.data)
            helped = run_bash_shim(STAGE, ["help", "bake"], data_dir=self.data)
            state_help = run_bash_shim(STAGE, ["help", "state"], data_dir=self.data)
            self.assertEqual([listed.returncode, helped.returncode, state_help.returncode], [0, 0, 0],
                             "list / help refused without a live window: %s / %s / %s"
                             % (fold(as_text(listed.stderr)), fold(as_text(helped.stderr)),
                                fold(as_text(state_help.stderr))))
            self.assertEqual(stub.requests, [],
                             "list / help sent a request (no window is alive, and they must not need one): %r"
                             % stub.requests)
        self.assertTrue(parse_json(listed.stdout).get("operators"))
        self.assertEqual(parse_json(helped.stdout).get("name"), "bake")
        api = parse_json(subprocess.run([os.path.join(STAGE, "mmdm.exe"), "--api-json"],
                                        stdout=subprocess.PIPE).stdout)
        declared = {"operator": [entry for entry in api["operators"] if entry.get("name") == "state"]}
        answered = parse_json(state_help.stdout)["help"]
        self.assertEqual(sorted(entry.get("kind") for entry in answered),
                         sorted(kind for kind, entries in declared.items() if entries),
                         "help did not answer for every kind this name really has in --api-json: %s"
                         % fold(as_text(state_help.stdout)))
        self.assertNotIn("session", [entry.get("kind") for entry in answered],
                         "help still answers a session kind for this name (that family is gone): %s"
                         % fold(as_text(state_help.stdout)))
        gone = run_bash_shim(STAGE, ["session", "state"], data_dir=self.data)
        self.assertEqual(gone.returncode, 3, "the deleted verb session is still answered: %s"
                         % fold(as_text(gone.stderr)))
        self.assertIn("no such entry", as_text(gone.stderr), fold(as_text(gone.stderr)))
        for kind, entries in sorted(declared.items()):
            if not entries:
                continue
            entry = [item for item in answered if item.get("kind") == kind][0]
            with self.subTest(kind=kind):
                self.assertEqual(entry.get("name"), "state")
                self.assertEqual(entry.get("summary"), entries[0].get("summary"),
                                 "the " + kind + " help does not carry the summary of that entry in the"
                                 " export")
                self.assertEqual(entry.get("params"), entries[0].get("params"),
                                 "the " + kind + " help does not carry the parameter table of that entry in"
                                 " the export")

    def test_the_operator_list_defaults_to_the_visible_ones(self):
        api = parse_json(subprocess.run([os.path.join(STAGE, "mmdm.exe"), "--api-json"],
                                        stdout=subprocess.PIPE).stdout)
        declared = [entry["name"] for entry in api["operators"]]
        visible = [entry["name"] for entry in api["operators"] if entry.get("visible")]
        hidden = sorted(set(declared) - set(visible))
        self.assertTrue(hidden, "not a single operator is hidden, so 'the visible ones by default' cannot be "
                                "told apart from 'all of them'")
        defaults = parse_json(run_bash_shim(STAGE, ["list"], data_dir=self.data).stdout)
        everything = parse_json(run_bash_shim(STAGE, ["list", "--all"], data_dir=self.data).stdout)
        self.assertEqual(sorted(entry["name"] for entry in everything["operators"]), sorted(declared),
                         "--all does not report exactly the names the machine-readable export declares")
        self.assertEqual(sorted(entry["name"] for entry in defaults["operators"]), sorted(visible),
                         "the default list is not exactly the visible ones")

    def test_help_names_what_it_looked_the_name_up_in(self):
        proc = run_bash_shim(STAGE, ["help", "no-such-name-here"])
        self.assertEqual(proc.returncode, 3, "a name that is not there is 'no such entry' (rc=3): %s"
                         % fold(as_text(proc.stderr)))
        self.assertIn("no-such-name-here", as_text(proc.stderr), fold(as_text(proc.stderr)))
        self.assertIn("--api-json", as_text(proc.stderr),
                      "the refusal has to say which export it looked the name up in: %s"
                      % fold(as_text(proc.stderr)))




class TheResponseComesBackByteForByteTest(unittest.TestCase):

    def setUp(self):
        self.data = os.path.join(TMP, "transparent", self._testMethodName)
        if os.path.isdir(self.data):
            shutil.rmtree(self.data)
        os.makedirs(self.data)

    def test_the_four_exit_codes_come_back_as_the_judgement_and_the_bytes_are_untouched(self):
        # JSON 里那串双引号不能走命令行（实测 msys 把它吃成空串，-File 剥掉引号），所以从 stdin 进那一串字节。
        request = b'{"op":"status"}'
        for exit_code in (0, 1, 2, 3):
            answer = fixed_answer(exit_code)
            with StubPort(answer=answer) as stub:
                write_port_file(self.data, stub.port)
                wrapper = run_bash_shim(STAGE, ["request", "--"], data_dir=self.data, stdin=request)
                raw = raw_request(stub.port, request)
            self.assertEqual(raw, answer, "control group: the raw socket client did not get the fixed answer")
            self.assertEqual(wrapper.stdout, answer[:-1],
                             "exit_code=%d: the response was not passed through byte for byte:\n"
                             "  got      %r\n  expected %r" % (exit_code, wrapper.stdout, answer[:-1]))
            self.assertEqual(wrapper.returncode, exit_code,
                             "exit_code=%d came back as %s (stderr: %s)"
                             % (exit_code, wrapper.returncode, fold(as_text(wrapper.stderr))))
            self.assertEqual(stub.requests, [request + b"\x00", request + b"\x00"],
                             "the two clients did not put the same bytes on the wire: %r" % stub.requests)

    def test_the_protocol_version_is_not_the_wrappers_business(self):
        answer = fixed_answer(0, protocol=DECOY_PROTOCOL)
        with StubPort(answer=answer) as stub:
            write_port_file(self.data, stub.port)
            proc = run_bash_shim(STAGE, ["request", "--"], data_dir=self.data, stdin=b'{"op":"status"}')
        self.assertEqual(proc.stdout, answer[:-1], "the version string was rewritten: %r" % proc.stdout)
        self.assertIn(DECOY_PROTOCOL, as_text(proc.stdout))

    def test_the_ps1_shim_is_transparent_too(self):
        answer = fixed_answer(1)
        with StubPort(answer=answer) as stub:
            write_port_file(self.data, stub.port)
            proc = run_ps_shim(STAGE, ["request", "--"], data_dir=self.data, stdin=b'{"op":"status"}')
        self.assertEqual(proc.returncode, 1, "the ps1 shim did not hand the response's judgement out: %s"
                         % fold(as_text(proc.stderr)))
        self.assertEqual(proc.stdout, answer[:-1],
                         "the ps1 shim did not pass the response through byte for byte:\n  got      %r\n"
                         "  expected %r" % (proc.stdout, answer[:-1]))




class HostWithNoWindow(object):

    def __init__(self, label):
        self.data = os.path.join(TMP, label, "data")
        if os.path.isdir(self.data):
            shutil.rmtree(self.data)
        os.makedirs(self.data)
        self._context = a_running_host(env=host_environment(MMDM_DATA_DIR=self.data))
        self.host = self._context.__enter__()
        self.port = self.host.port
        self.proc = self.host
        self.lines = []

    @property
    def port_file(self):
        path = os.path.join(self.data, "config", PORT_FILE_NAME)
        if not os.path.isfile(path):
            return None
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)

    def ask_raw(self, payload):
        return raw_request(self.port, payload)

    def close(self):
        self._context.__exit__(None, None, None)


class TheHostItDrivesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.port = HostWithNoWindow("mcp-t97")
        if cls.port.port is None:
            raise AssertionError("the host did not report a control port: %s"
                                 % fold("\n".join(cls.port.lines)))
        cls.data = os.path.join(TMP, "real-host", "data")
        published = cls.port.port_file
        if published is None:
            raise AssertionError("the host published no %s in %s" % (PORT_FILE_NAME, cls.port.data))
        cls.relay = StubPort(relay_to=("127.0.0.1", cls.port.port))
        write_port_file(cls.data, cls.relay.port, pid=published.get("pid", ""),
                        address=published.get("address", "127.0.0.1"), protocol=published.get("protocol", ""))

    @classmethod
    def tearDownClass(cls):
        cls.relay.close()
        cls.port.close()

    def test_status_stdout_is_exactly_what_the_real_port_published(self):
        before = len(self.relay.responses)
        proc = run_bash_shim(STAGE, ["status"], data_dir=self.data)
        self.assertEqual(proc.returncode, 0, "the host refused the status request: %s"
                         % fold(as_text(proc.stderr)))
        self.assertGreater(len(self.relay.responses), before,
                           "the wrapper never reached the port: %s" % fold(as_text(proc.stderr)))
        published = self.relay.responses[before]
        self.assertEqual(published[-1:], b"\x00", "the port's response does not end with the NUL separator")
        self.assertEqual(proc.stdout, published[:-1],
                         "the wrapper's stdout is not the port's response, byte for byte:\n  got      %r\n"
                         "  expected %r" % (proc.stdout, published[:-1]))
        self.assertEqual(self.relay.requests[before], b'{"op":"status"}\x00',
                         "the request that went on the wire is not the one this program says it sends: %r"
                         % self.relay.requests[before])
        self.assertEqual(parse_json(proc.stdout).get("exit_code"), 0, "a status request must not be refused")

    def test_status_reports_the_pid_of_that_host(self):
        proc = run_bash_shim(STAGE, ["status"], data_dir=self.data)
        self.assertEqual(proc.returncode, 0, fold(as_text(proc.stderr)))
        self.assertIn("pid=%d" % self.port.proc.pid, as_text(proc.stderr),
                      "status does not report the pid of the host it talks to (that host is %d): %s"
                      % (self.port.proc.pid, fold(as_text(proc.stderr))))

    def test_the_raw_socket_client_gets_the_same_judgement(self):
        through_wrapper = parse_json(run_bash_shim(STAGE, ["status"], data_dir=self.data).stdout)
        through_raw = parse_json(self.port.ask_raw(b'{"op":"status"}'))
        for key in ("protocol", "op", "ok", "refused", "exit_code"):
            self.assertEqual(through_wrapper.get(key), through_raw.get(key),
                             "the two clients disagree about %r: %r vs %r"
                             % (key, through_wrapper.get(key), through_raw.get(key)))

    def test_a_refusal_from_the_real_port_keeps_its_own_exit_code_and_bytes(self):
        request = b'{"op":"run_operator","operator":"no_such_operator_at_all"}'
        before = len(self.relay.responses)
        proc = run_bash_shim(STAGE, ["request", "--"], data_dir=self.data, stdin=request)
        self.assertEqual(proc.returncode, 2, "the port refused this call, so the exit code is 2: %s"
                         % fold(as_text(proc.stderr)))
        self.assertGreater(len(self.relay.responses), before, "the wrapper never reached the port")
        self.assertEqual(self.relay.requests[before], request + b"\x00",
                         "the request that went on the wire is not the one that was handed in: %r"
                         % self.relay.requests[before])
        published = self.relay.responses[before]
        self.assertEqual(proc.stdout, published[:-1],
                         "the refusal did not come back byte for byte:\n  got      %r\n  expected %r"
                         % (proc.stdout, published[:-1]))
        document = parse_json(proc.stdout)
        self.assertTrue(document.get("refused"), "a refusal has to say so: %s" % fold(as_text(proc.stdout)))
        self.assertEqual(document.get("exit_code"), 2)
        self.assertIn("no_such_operator_at_all", document.get("refusal", ""),
                      "the port's own sentence has to come through: %s" % fold(as_text(proc.stdout)))




class NoArtificialReadTimeoutTest(unittest.TestCase):

    def setUp(self):
        self.data = os.path.join(TMP, "no-timeout", self._testMethodName)
        if os.path.isdir(self.data):
            shutil.rmtree(self.data)
        os.makedirs(self.data)

    def test_the_wrapper_waits_for_an_answer_that_is_not_there_yet(self):
        answer = fixed_answer(0)
        with StubPort(answer=answer, hold=True) as stub:
            write_port_file(self.data, stub.port)
            result = {}

            def call_it():
                result["proc"] = run_bash_shim(STAGE, ["request", "--"], data_dir=self.data,
                                               stdin=b'{"op":"status"}')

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

    def test_no_timeout_is_set_on_the_socket_at_all(self):
        with open(os.path.join(ROOT, "mcp", "mmdm-mcp.py"), encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        connects, with_timeout, set_timeouts = [], [], []
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = getattr(node.func, "attr", None)
            if name == "create_connection":
                connects.append(node)
                with_timeout += [keyword for keyword in node.keywords if keyword.arg == "timeout"]
            if name == "settimeout":
                set_timeouts.append(node.args[0] if node.args else None)
        self.assertTrue(connects, "the wrapper never connects: this criterion spins on nothing")
        self.assertEqual([ast.dump(keyword.value) for keyword in with_timeout], [],
                         "connect() got a timeout => that is an artificial limit on the read")
        self.assertTrue(set_timeouts, "the wrapper never states the socket's timeout => nothing here is judged")
        for argument in set_timeouts:
            self.assertIsInstance(argument, ast.Constant,
                                  "the socket timeout is not a literal => it could be anything")
            self.assertIsNone(argument.value,
                              "the socket has a finite timeout => the real exit is kill, not a timeout")




def half_close_calls(source):
    tree = ast.parse(source)
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "attr", None) == "shutdown":
            found.append(getattr(node, "lineno", -1))
    return sorted(found)


class LateAnsweringPort(object):

    def __init__(self, answer):
        self.answer = answer
        self.requests = []
        self.after_nul = []
        self.request_complete = threading.Event()
        self.peer_closed = threading.Event()
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(8)
        self.port = self.sock.getsockname()[1]
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()
        return False

    def _serve(self):
        conn = None
        try:
            conn, _peer = self.sock.accept()
            request = read_request(conn)
            self.requests.append(request)
            if request.endswith(NUL):
                self.request_complete.set()
            conn.sendall(self.answer)
            conn.shutdown(socket.SHUT_WR)
            while True:
                piece = conn.recv(65536)
                if not piece:
                    break
                self.after_nul.append(piece)
            self.peer_closed.set()
        except OSError:
            self.request_complete.set()
            self.peer_closed.set()
        finally:
            if conn is not None:
                try:
                    conn.close()
                except OSError:
                    pass


class TheRequestEndsAtTheNulByteTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.request = b'{"op":"status"}'
        cls.answer = fixed_answer(0)
        cls.data = os.path.join(TMP, "ends-at-the-nul")
        if os.path.isdir(cls.data):
            shutil.rmtree(cls.data)
        os.makedirs(cls.data)
        cls.stub = LateAnsweringPort(answer=cls.answer)
        try:
            write_port_file(cls.data, cls.stub.port)
            cls.proc = run_bash_shim(STAGE, ["request", "--"], data_dir=cls.data, stdin=cls.request)
            cls.stub.peer_closed.wait()
        finally:
            cls.stub.close()

    def reading(self, table, what):
        self.assertEqual(len(table), 1,
                         "the fake server did not see exactly one connection, so %s cannot be read: %r "
                         "(the wrapper exited %r and said: %s)"
                         % (what, table, self.proc.returncode, fold(as_text(self.proc.stderr))))
        return table[0]

    def test_the_fake_server_really_saw_this_request_before_it_answered(self):
        self.assertTrue(self.stub.request_complete.is_set(),
                        "the fake server never read a whole request (it received %r)"
                        % (self.stub.requests,))
        self.assertEqual(self.reading(self.stub.requests, "the request it received"),
                         self.request + NUL,
                         "the fake server did not receive this one NUL-terminated request (it received "
                         "%r)" % (self.stub.requests,))
        self.assertEqual(self.stub.after_nul, [],
                         "the client sent bytes after the NUL that ends the request: %r"
                         % (self.stub.after_nul,))

    def test_the_wrapper_does_not_half_close_its_connection(self):
        with open(WRAPPER, encoding="utf-8") as handle:
            source = handle.read()
        found = half_close_calls(source)
        self.assertEqual(found, [], "the wrapper shuts its own writing half down (shutdown at line(s) %r): "
                                    "one request ends at the NUL byte, not at a half close. A half-closed "
                                    "connection sits there idle and is torn down at 120.0 s, so the answer "
                                    "of every request that has to wait two minutes is lost in flight "
                                    "(ADR-0034)" % (found,))

    def test_the_source_instrument_does_see_a_half_close(self):
        with open(WRAPPER, encoding="utf-8") as handle:
            source = handle.read()
        doctored = chr(10).join([source, "", "def _one_more_connection(sock):",
                                 "    sock.shutdown(socket.SHUT_WR)", ""])
        found = half_close_calls(doctored)
        self.assertTrue(found, "this instrument cannot see a half close at all (it read %r)" % (found,))
        self.assertEqual(half_close_calls(source), [],
                         "the control group is red to begin with (that is the other criterion's job)")

    def test_the_answer_came_back_to_the_wrapper_byte_for_byte(self):
        self.assertEqual(self.proc.returncode, 0,
                         "the wrapper did not hand the judgement out (rc=%r): %s"
                         % (self.proc.returncode, fold(as_text(self.proc.stderr))))
        self.assertEqual(self.proc.stdout, self.answer[:-1],
                         "the answer was not passed through byte for byte:\n  got      %r\n  expected %r"
                         % (self.proc.stdout, self.answer[:-1]))


if __name__ == "__main__":
    unittest.main()
