#!/usr/bin/env python3
import contextlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from run_all import block  # noqa: E402
import process_identity  # noqa: E402
import tmp_root  # noqa: E402
from api_json_support import operator_listing_text  # noqa: E402
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
TMP = tmp_root.tmp_dir("t133-windowless-host")
BUILD_DIR = os.path.dirname(MMDM)
NINJA = os.path.join(BUILD_DIR, "build.ninja")
COMPILE_COMMANDS = os.path.join(BUILD_DIR, "compile_commands.json")

SESSION_LINE = re.compile(r"^\[SESSION\] (?P<verb>[a-z]+) (?P<fields>.*)$")
GESTURES = ("start", "stop", "host")
HOST_VERB = "host"
PORT_FILE_NAME = "control-port.json"
START_WAIT_MS = 5000
# 连一个没人听的端口，这台机器上要 ~2 s 才回一个拒绝（不是立刻 RST），判没人答应时界要宽
PROBE_TIMEOUT_S = 10.0


def environment(**overrides):
    env = dict(os.environ)
    for name in ("MMDM_SESSION_HOST_PUBLISH", "MMDM_SESSION_HOST_CLAIM_HOLD",
                 "MMDM_CONTROL_PORT_QUIT_FAULT",
                 "MMDM_CONTROL_PORT_SEND_FAULT", "MMDM_CONTROL_PORT_MODAL",
                 "MMDM_EXPORT_HOLD",
                 "MMDM_DATA_DIR", "MMDM_DATA_MODE", "QT_QPA_PLATFORM", "MMDM_UI_LANG"):
        env.pop(name, None)
    for name, value in overrides.items():
        env[name] = value
    return env


def run_mmdm(*argv, env=None):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT,
                          env=environment() if env is None else env)


def a_data_root(label):
    root = os.path.join(TMP, label)
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(root)
    return root


def published_file(data):
    return data + "/config/" + PORT_FILE_NAME


def fold(text, limit=400):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def session_lines(text):
    found = []
    for line in (text or "").splitlines():
        match = SESSION_LINE.match(line.strip())
        if match is None:
            continue
        fields = {}
        for piece in match.group("fields").split(" "):
            if "=" not in piece:
                continue
            key, _, value = piece.partition("=")
            fields[key] = value
        found.append({"verb": match.group("verb"), "fields": fields, "raw": line.strip()})
    return found


def exchange(port, payload):
    sock = socket.create_connection(("127.0.0.1", port))
    try:
        sock.sendall(payload + b"\x00")
        chunks = []
        while True:
            chunk = sock.recv(65536)
            if not chunk:
                break
            chunks.append(chunk)
            if b"\x00" in chunk:
                break
    finally:
        sock.close()
    body = b"".join(chunks)
    if not body:
        raise AssertionError("the port at 127.0.0.1:%d closed without answering" % port)
    return json.loads(body.split(b"\x00", 1)[0].decode("utf-8"))


def ask_the_port(port, request):
    return exchange(port, json.dumps(request).encode("utf-8"))


def port_answers(port):
    try:
        sock = socket.create_connection(("127.0.0.1", port))
    except OSError:
        return False
    sock.close()
    return True


def tasklist(*argv):
    return subprocess.run(["tasklist", *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace").stdout


def process_row(pid):
    out = tasklist("/FI", "PID eq %d" % pid, "/FO", "CSV", "/NH")
    for line in (out or "").splitlines():
        cells = [cell.strip().strip('"') for cell in line.split(",")]
        if len(cells) >= 2 and cells[1] == str(pid):
            return cells
    return None


def process_image_name(pid):
    row = process_row(pid)
    return row[0] if row else ""


MODULE_LIKE = re.compile(r"\.(dll|exe|pyd|ocx|sys|drv|whl|winmd)$", re.IGNORECASE)


def process_modules(pid):
    out = tasklist("/M", "/FI", "PID eq %d" % pid, "/FO", "CSV", "/NH")
    for line in (out or "").splitlines():
        cells = [cell.strip().strip('"') for cell in line.split(",")]
        if len(cells) < 3 or cells[1] != str(pid):
            continue
        names = [cell for cell in cells[2:] if MODULE_LIKE.search(cell)]
        return names
    return []


def await_gone(pid):
    while process_image_name(pid) != "":
        pass
    return True


class StartedHost(object):

    def __init__(self, line, env=None):
        self.line = line
        self.fields = line["fields"]
        self.port = int(self.fields["port"])
        self.pid = int(self.fields["pid"])
        self.env = env
        self.identity = process_identity.of(
            self.pid, witness="the host reported this pid itself on its own pipe (the start line)")

    def ask(self, request):
        return ask_the_port(self.port, request)

    def stop(self, **kwargs):
        kwargs.setdefault("env", self.env)
        return run_mmdm("--session", "stop", **kwargs)


@contextlib.contextmanager
def a_running_host(port=0, env=None):
    proc = run_mmdm("--session", "start", "--port", str(port), env=env)
    started = None
    lines = [line for line in session_lines(proc.stdout) if line["verb"] == "start"]
    if proc.returncode == 0 and lines:
        started = StartedHost(lines[-1], env)
    try:
        if started is None:
            raise AssertionError(
                "--session start did not print a start line: rc=%d stdout=%r stderr=%r"
                % (proc.returncode, fold(proc.stdout), fold(proc.stderr)))
        yield started
    finally:
        if started is not None:
            try:
                started.stop(env=env)
            except (OSError, subprocess.SubprocessError):
                pass
            process_identity.collect(started.identity)


from windowless_host_support import RESERVED_ON, a_dead_number, a_number_for_a_child  # noqa: E402



LAUNCHES = {}


class LaunchCounter(object):

    def __init__(self):
        self.real = None

    def note(self, argv):
        if isinstance(argv, (list, tuple)) and argv and isinstance(argv[0], str):
            name = os.path.basename(argv[0])
        elif isinstance(argv, str):
            name = os.path.basename(argv.split(" ")[0].strip('"'))
        else:
            return
        name = name.lower()
        LAUNCHES[name] = LAUNCHES.get(name, 0) + 1

    def install(self):
        real = subprocess.Popen
        counter = self

        class Counted(real):
            def __init__(self, *args, **kwargs):
                counter.note(args[0] if args else kwargs.get("args"))
                super().__init__(*args, **kwargs)

        subprocess.Popen = Counted
        self.real = real

    def restore(self):
        if self.real is not None:
            subprocess.Popen = self.real
            self.real = None


COUNTER = LaunchCounter()


def setUpModule():
    COUNTER.install()


def tearDownModule():
    COUNTER.restore()


def window_launch_problems(launches, least_cli_launches=5):
    problems = []
    windows = dict((name, count) for name, count in launches.items() if name.startswith("mmdm_gui"))
    if windows:
        problems.append("this path started a window process: %s" % windows)
    if launches.get("mmdm.exe", 0) < least_cli_launches:
        problems.append("this account saw only %s launch(es) of mmdm.exe (it wants at least %d): it is not "
                        "counting this path's own processes" % (launches.get("mmdm.exe", 0),
                                                               least_cli_launches))
    return problems


def declared_protocol():
    proc = run_mmdm("--api-json")
    if proc.returncode != 0:
        raise AssertionError("mmdm --api-json is not green (rc=%d): %s"
                             % (proc.returncode, fold(proc.stderr)))
    payload = json.loads(proc.stdout)
    return payload["control_port"]["protocol"]


#   只有窗口那一线程会走的两格（一拍到窗口：交接、上传+画）：无窗口的宿主上它们必须是零。
WINDOW_ONLY_PHASES = ("viewport_beat_hand_over", "viewport_beat_upload_and_draw")


def declared_phase_names():
    proc = run_mmdm("--api-json")
    if proc.returncode != 0:
        raise AssertionError("mmdm --api-json is not green (rc=%d): %s"
                             % (proc.returncode, fold(proc.stderr)))
    payload = json.loads(proc.stdout)
    return [str(row.get("name", "")) for row in payload["control_port"]["phase_fields"]]


def operator_names():
    proc = run_mmdm("--api-json")
    if proc.returncode != 0:
        raise AssertionError("mmdm --api-json is not green (rc=%d): %s"
                             % (proc.returncode, fold(proc.stderr)))
    return sorted(str(row.get("name", "")) for row in json.loads(proc.stdout)["operators"])




class TheWholePathTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.data = a_data_root("whole-path")
        cls._context = a_running_host(env=environment(MMDM_DATA_DIR=cls.data))
        cls.host = cls._context.__enter__()
        cls.host_image = process_image_name(cls.host.pid)
        cls.host_modules = process_modules(cls.host.pid)
        cls.my_image = process_image_name(os.getpid())
        cls.my_modules = process_modules(os.getpid())
        cls.status = cls.host.ask({"op": "status"})
        cls.ordinary = cls.host.ask({"op": "run_operator", "operator": "version"})
        cls.refusals = {op: cls.host.ask(request) for op, request in
                        (("widgets", {"op": "widgets"}),
                         ("window", {"op": "window"}))}
        cls.script = cls.host.ask({"op": "run_script", "script": "print(1)"})
        cls.phases = cls.host.ask({"op": "phases"})
        cls.stop_proc = cls.host.stop()
        cls.stop_lines = session_lines(cls.stop_proc.stdout)
        cls.pid_was = cls.host.pid
        cls.port_was = cls.host.port
        cls.gone = await_gone(cls.pid_was)
        cls.answers_after_the_stop = port_answers(cls.port_was)

    @classmethod
    def tearDownClass(cls):
        cls._context.__exit__(None, None, None)

    def test_the_start_line_carries_the_port_and_the_pid(self):
        fields = self.host.fields
        missing = [name for name in ("address", "port", "protocol", "pid", "authentication")
                   if name not in fields]
        self.assertEqual(missing, [], "the start line does not carry these fields: %s (line %r)"
                         % (missing, self.host.line["raw"]))
        self.assertEqual(fields["authentication"], "none",
                         "the start line says authentication=%r: this port has no authentication at all"
                         % fields["authentication"])
        self.assertTrue(1 <= self.host.port <= 65535,
                        "the printed port %r is not a port number" % fields["port"])
        self.assertGreater(self.host.pid, 0, "the printed pid %r is not a process id" % fields["pid"])
        self.assertEqual(self.host_image, "mmdm.exe",
                         "the process --session start printed (pid %d) is %r, not mmdm.exe: the host has "
                         "to be this program" % (self.host.pid, self.host_image))

    def test_the_port_status_agrees_with_what_start_printed(self):
        self.assertEqual(self.status.get("op"), "status")
        self.assertEqual(self.status.get("protocol"), declared_protocol(),
                         "status reports protocol %r while the machine-readable exit declares %r"
                         % (self.status.get("protocol"), declared_protocol()))
        self.assertEqual(int(self.status.get("port", 0)), self.host.port,
                         "status reports port %r while start printed %r"
                         % (self.status.get("port"), self.host.port))
        self.assertEqual(int(self.status.get("pid", 0)), self.host.pid,
                         "status reports pid %r while start printed %r"
                         % (self.status.get("pid"), self.host.pid))
        self.assertNotIn("state", self.status,
                         "the status answer carries a state block: it is a control-class answer and reads "
                         "no session (%s)" % fold(json.dumps(sorted(self.status), ensure_ascii=False)))
        self.assertIn("control", self.status,
                      "the status answer carries no control block: that is where the port's own account "
                      "lives (%s)" % fold(json.dumps(sorted(self.status), ensure_ascii=False)))

    def test_the_ordinary_answer_carries_the_shared_session_state_block(self):
        self.assertTrue(self.ordinary.get("ok"),
                        "run_operator version is not ok on this host: refused=%r exit_code=%r refusal=%r"
                        % (self.ordinary.get("refused"), self.ordinary.get("exit_code"),
                           fold(self.ordinary.get("refusal") or "")))
        state = self.ordinary.get("state")
        self.assertIsInstance(state, dict, "the ordinary answer carries no state block: %s"
                              % fold(json.dumps(sorted(self.ordinary), ensure_ascii=False)))
        self.assertEqual(state.get("surface"), "control_port",
                         "the state block says surface=%r; the windowless host's surface is still the "
                         "control port path's name" % state.get("surface"))
        for cell in ("has_session", "frame", "undo_depth", "preview"):
            self.assertIn(cell, state, "the state block is missing the %r cell: %s"
                          % (cell, fold(json.dumps(sorted(state), ensure_ascii=False))))

    def test_the_host_process_is_the_non_qt_program(self):
        self.assertEqual(self.host_image, "mmdm.exe",
                         "the host process is %r, not mmdm.exe" % self.host_image)
        modules = self.host_modules
        self.assertTrue(modules, "this reading saw no module at all for pid %d: it would be silent about "
                                 "Qt either way" % self.host.pid)
        qt = [module for module in modules if module.lower().startswith("qt")]
        self.assertEqual(qt, [], "the host process loaded these Qt modules: %s" % qt)
        self.assertTrue(self.my_image.lower().startswith("python"),
                        "the same reading calls this test process %r" % self.my_image)
        self.assertTrue(any("python" in module.lower() for module in self.my_modules),
                        "the same reading found no python module in this test process: it is not really "
                        "enumerating modules")

    def test_the_phases_answer_is_read_on_a_host_with_no_window(self):
        self.assertIs(self.phases.get("refused"), False,
                      "phases was refused on a host with no window (%r): it reads the session's own"
                      " account and needs no view: %s"
                      % (self.phases.get("refusal") and "refused" or self.phases.get("exit_code"),
                         fold(self.phases.get("refusal") or self.phases.get("text") or "")))
        self.assertEqual(self.phases.get("exit_code"), 0,
                         "the phases answer is not green on this host: %r" % self.phases.get("exit_code"))
        block = self.phases.get("phases")
        self.assertIsInstance(block, dict, "the phases answer carries no %r block: %s"
                              % ("phases", fold(json.dumps(sorted(self.phases), ensure_ascii=False))))
        self.assertEqual(sorted(block), sorted(declared_phase_names()),
                         "the phases answer and the declaration do not name the same phases: %s"
                         % fold(json.dumps(sorted(block), ensure_ascii=False)))
        for name, cell in sorted(block.items()):
            with self.subTest(phase=name):
                self.assertIsInstance(cell, dict, "%s is not one reading: %r" % (name, cell))
                for field in ("calls", "ms"):
                    value = cell.get(field)
                    self.assertIsInstance(value, (int, float), "%s.%s is not a number: %r"
                                          % (name, field, value))
                    self.assertIsNot(value, True, "%s.%s is a boolean: %r" % (name, field, value))
                self.assertGreaterEqual(int(cell.get("calls", -1)), 0,
                                        "%s.calls is negative: %r" % (name, cell.get("calls")))

    def test_the_phases_that_only_the_window_thread_advances_read_zero_here(self):
        block = self.phases.get("phases") or {}
        for name in WINDOW_ONLY_PHASES:
            self.assertIn(name, block,
                          "the phases block has no %r cell: %s" % (name,
                                                                       fold(json.dumps(sorted(block)))))
        moved = {name: int((cell or {}).get("calls", -1)) for name, cell in block.items()
                 if name not in WINDOW_ONLY_PHASES}
        self.assertTrue(any(calls > 0 for calls in moved.values()),
                        "not one session-side phase moved on this host, so 'the window cells are 0'"
                        " would be true of an idle account and judge nothing: %r" % (moved,))
        for name in WINDOW_ONLY_PHASES:
            self.assertEqual(int((block.get(name) or {}).get("calls", -1)), 0,
                             "the phase that the window thread advances (%s) reports %r calls on a host that"
                             " has no window at all: %r"
                             % (name, (block.get(name) or {}).get("calls"), block.get(name)))

    def test_a_request_that_is_in_the_table_really_runs_here(self):
        self.assertIn("run_script", self.status.get("ops") or [],
                      "this host does not say it serves run_script: %r" % (self.status.get("ops"),))
        self.assertFalse(self.script.get("refused"),
                         "run_script was refused on a host with no interface layer: %s"
                         % fold(self.script.get("refusal") or self.script.get("text") or ""))
        self.assertEqual(self.script.get("exit_code"), 0,
                         "run_script did not run on this host: %s" % fold(self.script.get("text") or ""))
        self.assertIn("1", (self.script.get("text") or ""),
                      "the script's own output is not in the answer: %s"
                      % fold(self.script.get("text") or ""))
        self.assertNotIn("no request op named", self.script.get("refusal") or "",
                         "run_script is answered as if it were not in the table: %s"
                         % fold(self.script.get("refusal") or ""))

    def test_the_ops_only_the_interface_layer_could_answer_are_refused_by_name(self):
        for op, answer in sorted(self.refusals.items()):
            with self.subTest(op=op):
                self.assertIs(answer.get("refused"), True,
                              "%s was not refused on this host: exit_code=%r refusal=%r"
                              % (op, answer.get("exit_code"), fold(answer.get("refusal") or "")))
                self.assertEqual(answer.get("exit_code"), 2,
                                 "%s was refused with exit_code=%r (a refusal is 2)"
                                 % (op, answer.get("exit_code")))
                self.assertIn(op, answer.get("refusal") or "",
                              "the refusal line does not name %r: %s"
                              % (op, fold(answer.get("refusal") or "")))

    def test_stop_lets_the_host_go_and_it_is_really_gone(self):
        self.assertEqual(self.stop_proc.returncode, 0,
                         "--session stop is not green: rc=%d stdout=%r stderr=%r"
                         % (self.stop_proc.returncode, fold(self.stop_proc.stdout),
                            fold(self.stop_proc.stderr)))
        lines = [line for line in self.stop_lines if line["verb"] == "stop"]
        self.assertEqual(len(lines), 1,
                         "stop printed %d [SESSION] stop lines: %r"
                         % (len(lines), fold(self.stop_proc.stdout)))
        self.assertEqual(lines[0]["fields"].get("exit_code"), "0",
                         "the stop line says exit_code=%r: the judgement was that the host went down"
                         % lines[0]["fields"].get("exit_code"))
        self.assertEqual(int(lines[0]["fields"].get("port", 0)), self.port_was,
                         "the stop line names port %r while start printed %r"
                         % (lines[0]["fields"].get("port"), self.port_was))
        self.assertTrue(self.gone, "pid %d is still in the process list after --session stop"
                        % self.pid_was)
        self.assertFalse(self.answers_after_the_stop,
                         "127.0.0.1:%d still answers after --session stop: the host did not go down"
                         % self.port_was)




class TheHostGestureTest(unittest.TestCase):

    def test_the_host_blocks_and_a_named_quit_ends_it(self):
        with a_number_for_a_child("the mmdm --session host this arm starts") as held:
            port = held.hand_over("the mmdm --session host this arm starts")
            proc = subprocess.Popen([MMDM, "--session", "host", "--port", str(port)],
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=ROOT,
                                    env=environment(MMDM_DATA_DIR=a_data_root("the-host-gesture")),
                                    text=True, encoding="utf-8", errors="replace")
            try:
                while not port_answers(port):
                    self.assertIsNone(proc.poll(), "the host process exited before its port answered")
                self.assertTrue(port_answers(port),
                                "the port %d never started answering while mmdm --session host was running"
                                % port)
                self.assertIsNone(proc.poll(), "the host answered and then exited on its own")
                # 一条控制类请求结束它：答案是一整封（NUL 结尾、读得回来），然后它退出 rc=0
                answer = exchange(port, b"{\"op\":\"quit\"}")
                self.assertEqual(answer.get("op"), "quit")
                self.assertEqual(answer.get("exit_code"), 0, "the quit answer says exit_code=%r"
                                 % answer.get("exit_code"))
                self.assertNotIn("state", answer,
                                 "the quit answer carries a state block: it is a control-class answer")
                self.assertEqual(proc.wait(), 0,
                                 "mmdm --session host exited with %r after a named quit" % proc.returncode)
            finally:
                if proc.poll() is None:
                    # 收它走它自己那份句柄（Popen 记着的那个），不按那个号去找：号可能已经被回收给别人
                    proc.kill()
                    proc.wait()
                for stream in (proc.stdout, proc.stderr):
                    if stream is not None:
                        stream.close()




class TheBoundedWaitTest(unittest.TestCase):

    def test_the_timeout_says_nothing_happened_and_collects_the_child(self):
        with a_number_for_a_child("the silent host --session start spawns") as held:
            port = held.hand_over("the silent host --session start spawns")
            env = environment(MMDM_SESSION_HOST_PUBLISH="silent",
                              MMDM_DATA_DIR=a_data_root("bounded-wait"))
            proc = run_mmdm("--session", "start", "--port", str(port), env=env)
            self.assertEqual(proc.returncode, 2,
                             "the bounded wait timed out and --session start reported rc=%d (a refusal "
                             "is 2): stdout=%r stderr=%r"
                             % (proc.returncode, fold(proc.stdout), fold(proc.stderr)))
            self.assertEqual(proc.stdout.strip(), "",
                             "nothing happened yet the parent printed %r" % fold(proc.stdout))
            self.assertIn("did not publish its port", proc.stderr,
                          "the refusal line does not say what happened: %s" % fold(proc.stderr))
            self.assertIn(str(START_WAIT_MS), proc.stderr,
                          "the refusal line does not say the bound it waited: %s" % fold(proc.stderr))
            self.assertIn("nothing was done", proc.stderr,
                          "the refusal line does not say that nothing was done: %s" % fold(proc.stderr))
            match = re.search(r"host process (\d+)", proc.stderr)
            self.assertIsNotNone(match, "the refusal line does not name the pid it collected: %s"
                                 % fold(proc.stderr))
            victim = int(match.group(1))
            self.assertTrue(await_gone(victim),
                            "the host process %d the parent said it killed is still in the process list"
                            % victim)
            self.assertFalse(port_answers(port),
                             "127.0.0.1:%d still answers after the timed-out start: the child was not "
                             "collected (this arm holds that number for the whole test, so nobody else "
                             "could have been given it: whoever answers here is a listener of that child "
                             "that outlived it)"
                             % port)




class TheQuitReallyGoesTest(unittest.TestCase):

    def test_an_answer_only_quit_reads_as_ran_but_judged_no(self):
        data = a_data_root("quit-really-goes")
        env = environment(MMDM_CONTROL_PORT_QUIT_FAULT="answer-only", MMDM_DATA_DIR=data)
        with a_running_host(env=env) as host:
            proc = host.stop(env=env)
            self.assertEqual(proc.returncode, 1,
                             "with an answer-only quit, --session stop reported rc=%d (it ran and the "
                             "judgement is no = 1): stdout=%r stderr=%r"
                             % (proc.returncode, fold(proc.stdout), fold(proc.stderr)))
            lines = [line for line in session_lines(proc.stdout) if line["verb"] == "stop"]
            self.assertEqual(len(lines), 1, "stop printed %d stop lines: %r"
                             % (len(lines), fold(proc.stdout)))
            self.assertEqual(lines[0]["fields"].get("exit_code"), "1",
                             "the stop line says exit_code=%r while the process code is 1"
                             % lines[0]["fields"].get("exit_code"))
            self.assertTrue(port_answers(host.port),
                            "127.0.0.1:%d stopped answering although the quit was only answered"
                            % host.port)
            self.assertTrue(process_image_name(host.pid),
                            "pid %d is gone although the quit was only answered" % host.pid)
            self.assertTrue(os.path.isfile(published_file(data)),
                            "the port file of a host that is still up was removed: %s"
                            % published_file(data))
            outcome, why = process_identity.collect(host.identity)
            self.assertEqual(outcome, process_identity.COLLECTED,
                             "the host was not collected by identity after the answer-only arm (%s): %s"
                             % (outcome, why))
            self.assertTrue(await_gone(host.pid),
                            "pid %d could not be collected after the answer-only arm" % host.pid)




NOTHING_WAS_DONE_THE_SECOND_TIME = {
    process_identity.GONE: "that number is not in the process list any more (the corpse was reaped too)",
    process_identity.SOMEONE_ELSE: "that number now belongs to another process (its creation time does not "
                                   "match the record), so nothing was touched",
    process_identity.UNKNOWN: "the handle opened and the creation time matched, but the one thing left to "
                              "do (terminating that process object) was refused, so nothing was done",
}


def second_collection_problems(outcome, why, record):
    if outcome in NOTHING_WAS_DONE_THE_SECOND_TIME:
        return []
    named = ", ".join("%s (%s)" % (value, text) for value, text in
                      sorted(NOTHING_WAS_DONE_THE_SECOND_TIME.items()))
    return ["the second collection answered %r (%s), which is not one of the three shapes of 'nothing was "
            "done' (%s): the record was %s" % (outcome, why, named, record.described())]


class TheCollectionIsBoundToTheProcessTest(unittest.TestCase):

    def test_the_collection_collects_the_host_it_recorded(self):
        with a_running_host(env=environment(MMDM_DATA_DIR=a_data_root("collected-by-identity"))) as host:
            outcome, why = process_identity.collect(host.identity)
            self.assertEqual(outcome, process_identity.COLLECTED,
                             "the collection did not collect the very process this host's record is about"
                             " (%s): %s" % (outcome, why))
        self.assertTrue(await_gone(host.pid),
                        "pid %d is still in the process list after the collection said it collected it"
                        % host.pid)
        again, why_again = process_identity.collect(host.identity)
        problems = second_collection_problems(again, why_again, host.identity)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_second_collection_that_really_acts_is_red(self):
        record = process_identity.Record(4242, 1, "fed on purpose by this arm")
        for outcome in (process_identity.GONE, process_identity.SOMEONE_ELSE, process_identity.UNKNOWN):
            with self.subTest(outcome=outcome):
                self.assertEqual(second_collection_problems(outcome, "fed on purpose", record), [],
                                 "%r means nothing was done, but this arm counts it as an action"
                                 % outcome)
        acted = second_collection_problems(process_identity.COLLECTED, "it collected it all over again",
                                          record)
        self.assertTrue(acted, "a second collection that collected something is still green")
        self.assertIn(process_identity.COLLECTED, "\n".join(acted))
        unnamed = second_collection_problems("something-nobody-named", "fed on purpose", record)
        self.assertTrue(unnamed, "an answer nobody named is counted as 'nothing was done': this criterion"
                                 " would never notice a second action")

    def test_a_collection_with_nothing_recorded_does_nothing(self):
        outcome, why = process_identity.collect(None)
        self.assertEqual(outcome, process_identity.UNKNOWN,
                         "a close-out with nothing recorded answered %r (%s): with no id to prove it has"
                         " to do nothing at all" % (outcome, why))

    def test_a_number_that_now_names_another_process_is_left_alone(self):
        mine = subprocess.Popen([MMDM, "--data-dir"], stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=ROOT,
                                env=environment())
        record = process_identity.of(mine.pid, witness="it was alive when this record was taken")
        self.assertIsNotNone(record, "no record could be taken for pid %d although it was running: this"
                                     " arm would judge nothing" % mine.pid)
        mine.wait()
        with a_number_for_a_child("the host this arm starts under that number") as held:
            port = held.hand_over("the host this arm starts under that number")
            other = subprocess.Popen([MMDM, "--session", "host", "--port", str(port)],
                                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL, cwd=ROOT,
                                     env=environment(
                                         MMDM_DATA_DIR=a_data_root("a-number-someone-else-holds")))
            try:
                taken_over = process_identity.Record(other.pid, record.created, record.witness)
                outcome, why = process_identity.collect(taken_over)
                self.assertNotEqual(outcome, process_identity.COLLECTED,
                                    "the collection went for pid %d, which is not the process that record"
                                    " is about (%s): %s" % (other.pid, outcome, why))
                self.assertIsNone(other.poll(),
                                  "pid %d was collected although it is not the process that record is"
                                  " about (%s): %s" % (other.pid, outcome, why))
                while not port_answers(port):
                    self.assertIsNone(other.poll(), "the host exited before its port answered")
                self.assertTrue(port_answers(port),
                                "127.0.0.1:%d never answered after the collection was pointed at that"
                                " number (the process holding it is not the one the record is about): %s"
                                % (port, why))
                answer = exchange(port, b"{\"op\":\"quit\"}")
                self.assertEqual(answer.get("exit_code"), 0,
                                 "the process that got that number did not answer a named quit (%r): it"
                                 " was taken by the collection (%s)" % (answer, why))
                self.assertEqual(other.wait(), 0,
                                 "the process that got that number exited with %r instead of answering"
                                 % other.returncode)
            finally:
                if other.poll() is None:
                    other.kill()
                    other.wait()




def ninja_blocks(path):
    blocks = {}
    target = None
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            match = re.match(r"^build ([^:]+): (.*)$", line.rstrip("\n"))
            if match is not None:
                target = match.group(1).strip()
                blocks.setdefault(target, []).append(line.rstrip("\n"))
                continue
            if line.startswith("  ") and target is not None:
                blocks[target].append(line.rstrip("\n"))
                continue
            if line.strip() == "":
                continue
            target = None
    return blocks


QT_LIBRARY = re.compile(r"[A-Za-z0-9_.\\/]*Qt6[A-Za-z]*\.lib")


def qt_libraries_in(text):
    return sorted(set(QT_LIBRARY.findall(text or "")))


def qt_link_problems(label, text):
    hits = qt_libraries_in(text)
    if not hits:
        return []
    return ["%s links Qt: %s" % (label, hits)]


def qt_include_problems(commands):
    problems = []
    for source, command in sorted(commands.items()):
        for token in (command or "").split():
            if not (token.startswith("-I") or token.startswith("-external:I")):
                continue
            lowered = token.lower()
            if "qt" in lowered or "gui" in lowered:
                problems.append("%s compiles with %s" % (source, token))
    return problems


def compilations_of(path):
    with open(path, encoding="utf-8", errors="replace") as handle:
        entries = json.load(handle)
    commands = {}
    for entry in entries:
        source = str(entry.get("file", "")).replace("\\", "/").lower()
        commands[source] = entry.get("command") or " ".join(entry.get("arguments") or [])
    return commands


class TheLibraryGraphTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(NINJA):
            raise AssertionError("there is no build graph at %s: the link line is the evidence and this "
                                 "machine has none (build the tree first)" % NINJA)
        cls.blocks = ninja_blocks(NINJA)

    def block(self, target):
        text = "\n".join(self.blocks.get(target, []))
        self.assertTrue(text, "the build graph has no statement for %r: the reading would be vacuous"
                        % target)
        return text

    def test_the_command_line_program_links_no_qt(self):
        problems = qt_link_problems("mmdm.exe", self.block("mmdm.exe"))
        self.assertEqual(problems, [], "%s" % "; ".join(problems))
        gui = self.block("mmdm_gui.exe")
        found = qt_link_problems("mmdm_gui.exe", gui)
        self.assertTrue(found, "the same reading finds no Qt in mmdm_gui.exe's link line: it cannot see "
                               "Qt at all, so its verdict on mmdm.exe says nothing")
        for wanted in ("Qt6Core.lib", "Qt6Widgets.lib"):
            self.assertIn(wanted, found[0], "the reading names %r but not %r: %s"
                          % (found[0], wanted, want_text(wanted, gui)))

    def test_the_port_core_and_the_session_library_link_no_qt(self):
        for target in (r"src\control\mmdm_control.lib", r"src\session\mmdm_session.lib"):
            with self.subTest(target=target):
                problems = qt_link_problems(target, self.block(target))
                self.assertEqual(problems, [], "%s" % "; ".join(problems))

    def test_the_port_core_tus_compile_without_qt_or_the_interface_layer(self):
        if not os.path.isfile(COMPILE_COMMANDS):
            raise AssertionError("there is no %s: the compile command is the evidence and this machine "
                                 "has none (configure the tree first)" % COMPILE_COMMANDS)
        commands = compilations_of(COMPILE_COMMANDS)
        self.assertGreater(len(commands), 50,
                           "only %d translation units are in %s: this reading is walking almost nothing"
                           % (len(commands), COMPILE_COMMANDS))
        core = dict((source, command) for source, command in commands.items()
                    if "/src/control/" in source)
        self.assertGreaterEqual(len(core), 3,
                                "only %d port-core translation units were walked: this reading would be "
                                "vacuous" % len(core))
        problems = qt_include_problems(core)
        self.assertEqual(problems, [], "the port core is compiled against Qt: %s" % "; ".join(problems))
        gui = dict((source, command) for source, command in commands.items() if "/src/gui/" in source)
        self.assertTrue(gui, "no interface-layer translation unit was walked: the control arm is missing")
        self.assertTrue(qt_include_problems(gui),
                        "the same reading finds no Qt include directory in any of the %d interface-layer "
                        "translation units: it cannot see one at all" % len(gui))


def want_text(wanted, text):
    for line in (text or "").splitlines():
        if wanted in line:
            return fold(line, 220)
    return fold(text, 220)




class TheNoWindowProcessTest(unittest.TestCase):

    def test_this_path_started_no_window_process(self):
        problems = window_launch_problems(LAUNCHES)
        self.assertEqual(problems, [], "%s (the account so far: %s)"
                         % ("; ".join(problems), LAUNCHES))

    def test_a_doctored_account_with_a_window_launch_goes_red(self):
        problems = window_launch_problems({"mmdm.exe": 12, "mmdm_gui.exe": 1})
        self.assertTrue(problems, "an account with a window launch is still green: this criterion cannot "
                                  "see one")
        self.assertIn("mmdm_gui.exe", " ".join(problems),
                      "it goes red without naming the process it saw: %s" % problems)

    def test_an_account_that_started_nothing_reads_as_a_problem(self):
        problems = window_launch_problems({})
        self.assertTrue(problems, "an empty account reads as 'no window process': this criterion would be "
                                  "silent about anything at all")




def gesture_as_operator_problems(names):
    return ["the gesture name %r is an operator: it would show up in the window menu, the console and "
            "mcp (Story 19)" % name for name in GESTURES if name in names]


class TheGestureIsNotAnOperatorTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.names = operator_names()
        cls.help_proc = run_mmdm("--help")

    def test_the_gesture_names_are_not_operators(self):
        self.assertEqual(gesture_as_operator_problems(self.names), [],
                         "the registry carries a gesture name: %s" % fold(", ".join(self.names)))
        self.assertIn("version", self.names,
                      "the registry does not carry 'version': this reading is not reading the registry")

    def test_a_doctored_registry_goes_red_and_names_the_gesture(self):
        problems = gesture_as_operator_problems(list(self.names) + ["start"])
        self.assertTrue(problems, "adding a gesture name to the registry is still green: this criterion "
                                  "is vacuous")
        self.assertIn("'start'", " ".join(problems), "it goes red without naming the gesture: %s" % problems)

    def test_the_help_carries_the_gesture(self):
        self.assertEqual(self.help_proc.returncode, 0,
                         "mmdm --help is not green: rc=%d stderr=%r"
                         % (self.help_proc.returncode, fold(self.help_proc.stderr)))
        listing = operator_listing_text(self.help_proc)
        lines = [line for line in listing.splitlines()
                 if line.strip().startswith("mmdm --session")]
        self.assertGreaterEqual(len(lines), 2,
                                "--help carries %d 'mmdm --session' lines: the new gesture has to show up "
                                "there (it is one of the global options)" % len(lines))
        joined = " ".join(lines)
        self.assertIn("--session start", joined, "--help does not carry '--session start': %s" % lines)
        self.assertIn("--session stop", joined, "--help does not carry '--session stop': %s" % lines)




class TheNamedRefusalsTest(unittest.TestCase):

    def refusal(self, *argv):
        proc = run_mmdm(*argv)
        self.assertEqual(proc.returncode, 2,
                         "%r reported rc=%d (a refusal is 2): stdout=%r stderr=%r"
                         % (argv, proc.returncode, fold(proc.stdout), fold(proc.stderr)))
        self.assertEqual(proc.stdout.strip(), "", "%r printed %r on stdout although nothing was done"
                         % (argv, fold(proc.stdout)))
        self.assertIn("nothing was done", proc.stderr,
                      "%r was refused without saying that nothing was done: %s"
                      % (argv, fold(proc.stderr)))
        return proc.stderr

    def test_naming_the_gesture_without_a_value_is_refused(self):
        stderr = self.refusal("--session")
        for name in GESTURES:
            self.assertIn(name, stderr, "the refusal of a bare --session does not name %r: %s"
                          % (name, fold(stderr)))

    def test_a_value_that_is_not_a_gesture_is_refused(self):
        stderr = self.refusal("--session", "wat")
        self.assertIn("wat", stderr, "the refusal does not name the value it got: %s" % fold(stderr))

    def test_stop_takes_no_port_number_and_says_what_it_looked_for(self):
        stderr = self.refusal("--session", "stop", "--port", "1")
        self.assertIn("--port", stderr,
                      "the refusal does not name the option it does not take: %s" % fold(stderr))
        stand_in = a_data_root("stop-with-nothing-running")
        path = published_file(stand_in)
        self.assertFalse(os.path.exists(path),
                         "this arm needs a data root nothing has published in: %s is already there"
                         % path)
        proc = run_mmdm("--session", "stop", env=environment(MMDM_DATA_DIR=stand_in))
        self.assertEqual(proc.returncode, 2,
                         "--session stop with no host running reported rc=%d (a refusal is 2): stdout=%r "
                         "stderr=%r" % (proc.returncode, fold(proc.stdout), fold(proc.stderr)))
        self.assertEqual(proc.stdout.strip(), "",
                         "stop printed %r on stdout although nothing was done" % fold(proc.stdout))
        self.assertIn("nothing was done", proc.stderr,
                      "the refusal does not say that nothing was done: %s" % fold(proc.stderr))
        self.assertIn(path, proc.stderr,
                      "the refusal does not name the port file it looked for: %s" % fold(proc.stderr))
        self.assertFalse(os.path.exists(path),
                         "that refusal left something behind in the data root: %s" % path)

    def test_a_port_that_is_not_a_port_number_is_refused(self):
        for bad in ("nonsense", "99999", ""):
            with self.subTest(port=bad):
                proc = run_mmdm("--session", "start", "--port", bad)
                self.assertEqual(proc.returncode, 2,
                                 "--session start --port %r reported rc=%d (a refusal is 2): stdout=%r "
                                 "stderr=%r" % (bad, proc.returncode, fold(proc.stdout),
                                                fold(proc.stderr)))
                self.assertEqual(proc.stdout.strip(), "",
                                 "--session start --port %r printed %r although nothing was done"
                                 % (bad, fold(proc.stdout)))

    def test_the_same_option_twice_is_refused(self):
        stderr = self.refusal("--session", "start", "--port", "1", "--port", "2")
        self.assertIn("--port twice", stderr, "the refusal does not name the doubled option: %s"
                      % fold(stderr))

    def test_an_option_this_gesture_does_not_take_is_refused(self):
        stderr = self.refusal("--session", "start", "--wat")
        self.assertIn("--wat", stderr, "the refusal does not name the option: %s" % fold(stderr))




class TheNumberIsHeldUntilThisArmIsDoneTest(unittest.TestCase):

    def test_the_number_is_still_held_when_it_is_handed_over(self):
        with a_number_for_a_child("the host this criterion starts") as held:
            self.assertTrue(held.still_held(),
                            "the number %d is not held right after it was taken (anyone could take it)"
                            % held.number)
            number = held.hand_over("the host this criterion starts")
            self.assertEqual(number, held.number,
                             "handing the number over answered %r while this arm holds %r"
                             % (number, held.number))
            self.assertTrue(held.still_held(),
                            "the number %d was not held the moment it was handed over: that is exactly "
                            "the window another arm on this box could take it in" % number)
            proc = subprocess.Popen([MMDM, "--session", "host", "--port", str(number)],
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=ROOT,
                                    env=environment(MMDM_DATA_DIR=a_data_root("the-held-number")),
                                    text=True, encoding="utf-8", errors="replace")
            try:
                while not port_answers(number):
                    self.assertIsNone(proc.poll(),
                                      "the host this criterion handed the number %d to exited before it "
                                      "bound it" % number)
                self.assertTrue(port_answers(number),
                                "127.0.0.1:%d never answered although that host was handed the number"
                                % number)
                answer = exchange(number, b"{\"op\":\"quit\"}")
                self.assertEqual(answer.get("exit_code"), 0,
                                 "the host that got the number did not answer a named quit: %r" % answer)
                self.assertEqual(proc.wait(), 0,
                                 "the host that got the number exited with %r" % proc.returncode)
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
                for stream in (proc.stdout, proc.stderr):
                    if stream is not None:
                        stream.close()
            self.assertTrue(held.still_held(),
                            "the number %d left this arm when the host that used it exited" % number)
        self.assertFalse(held.still_held(),
                         "the number %d is still held after this arm let it go" % held.number)

    def test_a_number_that_was_let_go_cannot_be_handed_over(self):
        held = a_number_for_a_child("the host this arm refuses to start on a free number")
        number = held.number
        held.release()
        self.assertFalse(held.still_held(),
                         "the number %d still counts as held after it was let go" % number)
        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            probe.bind((RESERVED_ON, number))
            taken = True
        except OSError:
            taken = False
        finally:
            probe.close()
        self.assertTrue(taken,
                        "the number %d could not be taken right after it was let go: this arm's own "
                        "reading of 'the number was free' does not hold" % number)
        with self.assertRaises(AssertionError) as caught:
            held.hand_over("the host this arm was going to start")
        self.assertIn(str(number), str(caught.exception),
                      "the refusal to hand over a free number does not name the number: %s"
                      % caught.exception)


# BLOCK-MODULE: block_partition


def block_partition():
    return (
        block("whole-path",
              "一次真的**起-问-收**：这一块里的 9 条读数都取自同一台宿主（同一个端口、同一条连接"
              "形状、同一次 stop），所以它们必须同块 —— 分相累计那两条判的就是那台宿主自己那份累计账"
              "（那条 run_operator version 推过的那几相），而「在表里的那条请求真的跑」这一条拿的是"
              "同一条端口上那条脚本的答案。它与另外三块的进程、端口、宿主都不相交（本模块不写任何产物）。",
              TheWholePathTest.test_the_start_line_carries_the_port_and_the_pid,
              TheWholePathTest.test_the_port_status_agrees_with_what_start_printed,
              TheWholePathTest.test_the_ordinary_answer_carries_the_shared_session_state_block,
              TheWholePathTest.test_the_host_process_is_the_non_qt_program,
              TheWholePathTest.test_the_phases_answer_is_read_on_a_host_with_no_window,
              TheWholePathTest.test_the_phases_that_only_the_window_thread_advances_read_zero_here,
              TheWholePathTest.test_the_ops_only_the_interface_layer_could_answer_are_refused_by_name,
              TheWholePathTest.test_a_request_that_is_in_the_table_really_runs_here,
              TheWholePathTest.test_stop_lets_the_host_go_and_it_is_really_gone),

        block("bounded-wait",
              "父进程**有界等待**那一臂（反证）：它自己要起一台**不发布**端口号的宿主，等父进程那个"
              " 5 s 的界到点，然后读它收掉的那个 pid 与那个端口。它与另外三块不相交（自己的进程、"
              "自己的端口），而且是这一族里唯一的**地板**（等一个界，与负载无关）。",
              TheBoundedWaitTest.test_the_timeout_says_nothing_happened_and_collects_the_child),

        block("quit-really-goes",
              "让它退那一臂（反证）：它自己要起一台**只答不退**的宿主，等 stop 那个 10 s 的地板到点，"
              "再自己把它收掉。它与另外三块不相交（自己的进程、自己的端口）。",
              TheQuitReallyGoesTest.test_an_answer_only_quit_reads_as_ran_but_judged_no),

        block("the-rest",
              "其余 22 条：--session host 原地阻塞那一条、那个号的契约那两条（握着 / 放掉了不许交出去）、"
              "整条路不起窗口进程那三条、库图那三条、起会话不作算子那三条、拒绝那六条，加上收尾按身份那四条"
              "（正控 + 两种「什么都不做」+ 那个判定函数喂四格的对照）。每一条都是自己的进程（有几条连进程都不起，"
              "只读 build.ninja 与 compile_commands.json），彼此独立，与上面三块也不相交。",
              TheHostGestureTest.test_the_host_blocks_and_a_named_quit_ends_it,

              TheNumberIsHeldUntilThisArmIsDoneTest.test_the_number_is_still_held_when_it_is_handed_over,
              TheNumberIsHeldUntilThisArmIsDoneTest.test_a_number_that_was_let_go_cannot_be_handed_over,

              TheNoWindowProcessTest.test_this_path_started_no_window_process,
              TheNoWindowProcessTest.test_a_doctored_account_with_a_window_launch_goes_red,
              TheNoWindowProcessTest.test_an_account_that_started_nothing_reads_as_a_problem,

              TheLibraryGraphTest.test_the_command_line_program_links_no_qt,
              TheLibraryGraphTest.test_the_port_core_and_the_session_library_link_no_qt,
              TheLibraryGraphTest.test_the_port_core_tus_compile_without_qt_or_the_interface_layer,

              TheGestureIsNotAnOperatorTest.test_the_gesture_names_are_not_operators,
              TheGestureIsNotAnOperatorTest.test_a_doctored_registry_goes_red_and_names_the_gesture,
              TheGestureIsNotAnOperatorTest.test_the_help_carries_the_gesture,

              TheNamedRefusalsTest.test_naming_the_gesture_without_a_value_is_refused,
              TheNamedRefusalsTest.test_a_value_that_is_not_a_gesture_is_refused,
              TheNamedRefusalsTest.test_stop_takes_no_port_number_and_says_what_it_looked_for,
              TheNamedRefusalsTest.test_a_port_that_is_not_a_port_number_is_refused,
              TheNamedRefusalsTest.test_the_same_option_twice_is_refused,
              TheNamedRefusalsTest.test_an_option_this_gesture_does_not_take_is_refused,

              TheCollectionIsBoundToTheProcessTest.test_the_collection_collects_the_host_it_recorded,
              TheCollectionIsBoundToTheProcessTest.test_a_second_collection_that_really_acts_is_red,
              TheCollectionIsBoundToTheProcessTest.test_a_collection_with_nothing_recorded_does_nothing,
              TheCollectionIsBoundToTheProcessTest.test_a_number_that_now_names_another_process_is_left_alone),
    )


if __name__ == "__main__":
    unittest.main(verbosity=2)
