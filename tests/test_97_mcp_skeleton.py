#!/usr/bin/env python3
"""mcp 骨架：这一份只判包装程序怎么找到它要的东西、以及它自己拒绝时留下什么。

它不再读机器可读出口，所以"找不到"只有三个位置：包根（由 shim 自己所在的位置定）、数据根（问包内那个
非 Qt 的 exe）、端口文件（数据根的 config 目录）。找不到就是它自己的那一类拒绝：点名、列出试过的位置、
stdout 一个字节都不写、退出码 2，宿主一个也不启动。
"""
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
NUL = bytes([0])
WRAPPER = os.path.join(ROOT, "mcp", "mmdm-mcp.py")
#: 判据自己伪造的那个 exe 里，导出那一格被改掉的名字：同一个长度，于是可执行文件照跑。
EXPORT_FLAG = b"--api-json"
EXPORT_FLAG_BROKEN = b"--api-jsOn"
VERBS = ("run", "shot", "kill")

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


def break_the_export(where):
    """把那份副本里导出那个开关的名字改掉：这一份包于是有一个数据根回答、没有机读出口。"""
    path = os.path.join(where, "mmdm.exe")
    with open(path, "rb") as handle:
        body = handle.read()
    if EXPORT_FLAG not in body:
        raise AssertionError("%s carries no %r, so 'this package cannot report the export' cannot be built"
                             % (path, EXPORT_FLAG))
    with open(path, "wb") as handle:
        handle.write(body.replace(EXPORT_FLAG, EXPORT_FLAG_BROKEN))
    return path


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
    """Windows PowerShell 5.1 的 -Command 在剥得只剩几个变量的环境里起不来，-File 起得来。"""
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


def request_bytes(document):
    return json.dumps(document, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def run_request(code):
    return request_bytes({"type": "run_script", "code": code})


def answer(body=None, status="ok", result=None, stdout="", stderr="", message=""):
    """那五格的一份答案（判据这一侧伪造的；产品自己那一份由真宿主给出）。"""
    document = body if body is not None else {"status": status, "result": {} if result is None else result,
                                              "stdout": stdout, "stderr": stderr, "message": message}
    return json.dumps(document, separators=(",", ":"), ensure_ascii=False).encode("utf-8") + NUL


def read_request(conn):
    request = b""
    while NUL not in request:
        chunk = conn.recv(65536)
        if not chunk:
            break
        request += chunk
    return request


class StubPort(object):

    def __init__(self, answer=None, hold=False):
        self.answer = answer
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
            with self._lock:
                self.requests.append(request)
                self.responses.append(self.answer)
            conn.sendall(self.answer)
        except OSError:
            pass
        finally:
            conn.close()


def write_port_file(data_dir, port, pid="1", address="127.0.0.1"):
    config = os.path.join(data_dir, "config")
    os.makedirs(config, exist_ok=True)
    body = {"address": address, "port": port, "protocol": "mmdm.control/999", "pid": str(pid),
            "authentication": "none",
            "limits": {"max_request_bytes": 1048576, "client_timeout_ms": 1000, "send_timeout_ms": 10000}}
    path = os.path.join(config, PORT_FILE_NAME)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(body) + "\n")
    return path


def tried_locations(text):
    marker = "(tried: "
    start = text.find(marker)
    if start < 0:
        return None
    end = text.find(")", start)
    if end < 0:
        return None
    return [item.strip() for item in text[start + len(marker):end].split(",")]


def a_clean_data_dir(name):
    path = os.path.join(TMP, "data", name)
    if os.path.isdir(path):
        shutil.rmtree(path)
    os.makedirs(path)
    return path


class TheWrapperFindsItsOwnWayTest(unittest.TestCase):

    def test_the_data_root_is_asked_of_the_non_qt_exe_not_invented(self):
        proc = run_bash_shim(STAGE, ["run", "1 + 1"])
        self.assertEqual(proc.returncode, 2, "without a port file a run has to be a refusal (rc=2): %s"
                         % fold(as_text(proc.stderr)))
        asked = subprocess.run([os.path.join(STAGE, "mmdm.exe"), "--data-dir"],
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

    def test_a_missing_piece_is_a_named_refusal_listing_every_location_it_tried(self):
        bare = build_package(os.path.join(TMP, "package-without-the-exe"), with_exe=False)
        expected = os.path.join(bare, "mmdm.exe")
        for argv in (["run", "1 + 1"], ["shot"], ["kill"]):
            with self.subTest(argv=argv):
                proc = run_bash_shim(bare, argv)
                self.assertEqual(proc.returncode, 2, "%s without the exe is not a refusal (rc=%s): %s"
                                 % (argv, proc.returncode, fold(as_text(proc.stderr))))
                self.assertEqual(proc.stdout, b"", "a refusal wrote to stdout: %r" % proc.stdout)
                text = as_text(proc.stderr)
                self.assertIn("[FAIL]", text, "%s: the refusal does not announce itself: %s" % (argv, fold(text)))
                self.assertIn("mmdm.exe", text, "%s: the refusal does not name what is missing: %s"
                              % (argv, fold(text)))
                self.assertEqual(tried_locations(text), [expected],
                                 "%s: the refusal has to list every location it tried and nothing else; got %r"
                                 % (argv, tried_locations(text)))

    def test_the_usage_names_the_three_verbs_and_only_those(self):
        for package, argv in ((STAGE, ["--help"]), (STAGE, [])):
            with self.subTest(argv=argv):
                proc = run_bash_shim(package, argv)
                self.assertEqual(proc.returncode, 0, "the usage is not a successful read: %s"
                                 % fold(as_text(proc.stderr)))
                text = as_text(proc.stdout)
                for verb in VERBS:
                    self.assertIn("mmdm-mcp " + verb, text,
                                  "the usage does not name the verb %r: %s" % (verb, fold(text)))


class BothShimsWorkOnPathAloneTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.data = a_clean_data_dir("shims-on-path")
        cls.answer = answer(result=2)
        cls.stub = StubPort(answer=cls.answer)
        write_port_file(cls.data, cls.stub.port)

    @classmethod
    def tearDownClass(cls):
        cls.stub.close()

    def test_the_bash_shim_answers_with_only_its_folder_on_path(self):
        proc = run_bash_shim(STAGE, ["run", "result = 1 + 1"], data_dir=self.data, by_name=True)
        self.assertEqual(proc.returncode, 0, "the bash shim found no command to run: %s"
                         % fold(as_text(proc.stderr)))
        self.assertEqual(parse_json(proc.stdout), 2, "the bash shim did not bring the result back: %r"
                         % proc.stdout)

    def test_the_powershell_shim_answers_with_only_its_folder_on_path(self):
        proc = run_ps_shim(STAGE, ["run", "result = 1 + 1"], data_dir=self.data, by_name=True)
        self.assertEqual(proc.returncode, 0, "the PowerShell shim found no command to run: %s"
                         % fold(as_text(proc.stderr)))
        self.assertEqual(parse_json(proc.stdout), 2, "the PowerShell shim did not bring the result back: %r"
                         % proc.stdout)


class NoLiveHostTest(unittest.TestCase):

    def test_without_a_port_file_every_verb_refuses_by_name_and_starts_nothing(self):
        data = a_clean_data_dir("no-port-file")
        for argv in (["run", "1 + 1"], ["shot"], ["kill"]):
            with self.subTest(argv=argv):
                proc = run_bash_shim(STAGE, argv, data_dir=data)
                self.assertEqual(proc.returncode, 2, "%s without a port file is not a refusal: %s"
                                 % (argv, fold(as_text(proc.stderr))))
                self.assertEqual(proc.stdout, b"", "a refusal wrote a reading to stdout: %r" % proc.stdout)
                text = as_text(proc.stderr)
                self.assertIn(normalized_path(os.path.join(data, "config", PORT_FILE_NAME)),
                              normalized_path(text),
                              "the refusal has to name the port file it looked for: %s" % fold(text))
        self.assertFalse(os.path.isfile(os.path.join(data, "config", PORT_FILE_NAME)),
                         "a port file appeared while refusing => something started a host: %s"
                         % sorted(os.listdir(os.path.join(data, "config"))))

    def test_one_call_connects_once_and_never_retries(self):
        with open(WRAPPER, encoding="utf-8") as handle:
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
        data = a_clean_data_dir("one-connection")
        with StubPort(answer=answer(result=1)) as stub:
            write_port_file(data, stub.port)
            proc = run_bash_shim(STAGE, ["run", "result = 1"], data_dir=data)
            connections = len(stub.requests)
        self.assertEqual(proc.returncode, 0, "the stub port did not answer that one call: %s"
                         % fold(as_text(proc.stderr)))
        self.assertEqual(connections, 1,
                         "one call made %d connections to the port => something retries" % connections)

    def test_every_refusal_is_the_programs_own_exit_code(self):
        """未知动词、参数不成立、答案读不出来：同一类（2）；今天那个第四类不再出现。"""
        data = a_clean_data_dir("refusals")
        missing = os.path.join(data, "no-such-script.py")
        with StubPort(answer=answer(result=0)) as stub:
            write_port_file(data, stub.port)
            refusals = [["definitely-not-a-verb"], ["py", "1 + 1"], ["list"], ["request", "{}"],
                        ["run"], ["run", "1 + 1", "2 + 2"], ["run", "--script"],
                        ["run", "--script", missing],
                        ["kill", "now"], ["shot", "a.png", "b.png"]]
            for argv in refusals:
                with self.subTest(argv=argv):
                    proc = run_bash_shim(STAGE, argv, data_dir=data)
                    self.assertEqual(proc.returncode, 2, "%s is not this program's own refusal (rc=%r): %s"
                                     % (argv, proc.returncode, fold(as_text(proc.stderr))))
                    self.assertEqual(proc.stdout, b"", "%s wrote to stdout while refusing: %r"
                                     % (argv, proc.stdout))
                    self.assertIn("[FAIL]", as_text(proc.stderr), fold(as_text(proc.stderr)))
            self.assertEqual(stub.requests, [], "a refusal sent a request: %r" % (stub.requests,))
            for raw in (b"not json at all", b"[1, 2, 3]", b'{"status":"maybe","result":{},"stdout":"",'
                                                         b'"stderr":"","message":""}'):
                with self.subTest(answer=raw):
                    stub.answer = raw + NUL
                    proc = run_bash_shim(STAGE, ["run", "1 + 1"], data_dir=data)
                    self.assertEqual(proc.returncode, 2,
                                     "an answer this program cannot read is its own refusal (rc=%r): %s"
                                     % (proc.returncode, fold(as_text(proc.stderr))))
                    self.assertEqual(proc.stdout, b"", "an unreadable answer wrote to stdout: %r" % proc.stdout)

    def test_a_missing_cell_makes_the_answer_unreadable(self):
        data = a_clean_data_dir("missing-cell")
        with StubPort(answer=answer(body={"status": "ok", "result": {}, "stdout": "", "stderr": ""})) as stub:
            write_port_file(data, stub.port)
            proc = run_bash_shim(STAGE, ["run", "1 + 1"], data_dir=data)
        self.assertEqual(proc.returncode, 2, "an answer without its message cell is not a refusal: %s"
                         % fold(as_text(proc.stderr)))
        self.assertEqual(proc.stdout, b"", "a partially readable answer was written to stdout: %r" % proc.stdout)
        self.assertIn("message", as_text(proc.stderr), fold(as_text(proc.stderr)))


class ItNeverReadsTheMachineReadableExportTest(unittest.TestCase):
    """一个只有数据根回答、没有机读出口的包：三个动词照样工作 => 这条出口一个字节都没被问过。"""

    @classmethod
    def setUpClass(cls):
        cls.package = build_package(os.path.join(TMP, "package-without-the-export"))
        cls.exe = break_the_export(cls.package)
        cls.data = a_clean_data_dir("no-export")
        cls.picture = os.path.join(TMP, "no-export-picture.png")
        with open(cls.picture, "wb") as handle:
            handle.write(b"\x89PNG\r\n\x1a\n" + (13).to_bytes(4, "big") + b"IHDR" + bytes(4))

    def test_that_package_really_cannot_report_the_export(self):
        broken = subprocess.run([self.exe, "--api-json"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertNotEqual(broken.returncode, 0,
                            "the fabricated package still answers --api-json, so this criterion would judge"
                            " nothing: %s" % fold(as_text(broken.stdout)))
        asked = subprocess.run([self.exe, "--data-dir"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(asked.returncode, 0, "the fabricated package cannot report its data root either: %s"
                         % fold(as_text(asked.stderr)))

    def test_the_one_child_it_starts_is_the_data_root_question(self):
        with open(WRAPPER, encoding="utf-8") as handle:
            source = handle.read()
        self.assertNotIn("--api-json", source,
                         "the wrapper's own source still names the machine-readable export")
        calls = [node for node in ast.walk(ast.parse(source))
                 if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                 and getattr(node.func.value, "id", None) == "subprocess"]
        self.assertEqual(len(calls), 1,
                         "the wrapper starts %d kinds of child process (%r): the only child it may start is the"
                         " data-root question" % (len(calls), [node.func.attr for node in calls]))
        literals = " ".join(ast.dump(argument) for argument in calls[0].args)
        self.assertIn("--data-dir", literals,
                      "the one child it starts is not asked for the data root: %s" % literals[:300])

    def test_all_three_verbs_work_where_there_is_no_export(self):
        run_answer = answer(result={"hello": "world"}, stdout="printed\n")
        shot_answer = answer(result={"path": self.picture})
        kill_answer = answer(result={})
        for argv, published, want in ((["run", "result = {'hello': 'world'}"], run_answer, "printed\n{\"hello\":\"world\"}\n"),
                                      (["shot", os.path.join(TMP, "asked.png")], shot_answer, self.picture + "\n"),
                                      (["kill"], kill_answer, "{}\n")):
            with self.subTest(argv=argv):
                with StubPort(answer=published) as stub:
                    write_port_file(self.data, stub.port)
                    proc = run_bash_shim(self.package, argv, data_dir=self.data)
                    requests = list(stub.requests)
                self.assertEqual(proc.returncode, 0, "%s does not work without the export (rc=%r): %s"
                                 % (argv, proc.returncode, fold(as_text(proc.stderr))))
                self.assertEqual(as_text(proc.stdout), want,
                                 "%s did not leave what it is supposed to leave: %r" % (argv, proc.stdout))
                self.assertTrue(requests, "%s never reached the port" % (argv,))


class NoArtificialReadTimeoutTest(unittest.TestCase):

    def test_the_wrapper_waits_for_an_answer_that_is_not_there_yet(self):
        data = a_clean_data_dir("no-timeout")
        published = answer(result=1)
        with StubPort(answer=published, hold=True) as stub:
            write_port_file(data, stub.port)
            result = {}

            def call_it():
                result["proc"] = run_bash_shim(STAGE, ["run", "result = 1"], data_dir=data)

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
        self.assertEqual(parse_json(proc.stdout), 1, "the slow answer did not come back intact: %r" % proc.stdout)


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

    def test_the_wrapper_does_not_half_close_its_connection(self):
        with open(WRAPPER, encoding="utf-8") as handle:
            source = handle.read()
        found = half_close_calls(source)
        self.assertEqual(found, [], "the wrapper shuts its own writing half down (shutdown at line(s) %r): "
                                    "one request ends at the NUL byte, not at a half close. A half-closed "
                                    "connection sits there idle and is torn down at 120.0 s, so the answer "
                                    "of every request that has to wait two minutes is lost in flight"
                                    % (found,))

    def test_the_request_reaches_the_port_with_its_nul_and_nothing_after_it(self):
        data = a_clean_data_dir("ends-at-the-nul")
        published = answer(result=1)
        stub = LateAnsweringPort(answer=published)
        try:
            write_port_file(data, stub.port)
            proc = run_bash_shim(STAGE, ["run", "result = 1"], data_dir=data)
            stub.peer_closed.wait()
        finally:
            stub.close()
        self.assertEqual(stub.requests, [run_request("result = 1") + NUL],
                         "the request that went on the wire is not the one this program says it sends: %r"
                         % (stub.requests,))
        self.assertEqual(stub.after_nul, [], "the wrapper sent bytes after the NUL that ends its request: %r"
                         % (stub.after_nul,))
        self.assertEqual(parse_json(proc.stdout), 1, "the answer did not come back: %r" % proc.stdout)


if __name__ == "__main__":
    unittest.main()
