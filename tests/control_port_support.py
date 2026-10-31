#!/usr/bin/env python3


import ast
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from door_support import door_script  # noqa: E402
from test_59_window_wiring import gui_environment  # noqa: E402
import check_portable                # noqa: E402
import hashing                        # noqa: E402
import portable_common as common         # noqa: E402
import portable_support as support       # noqa: E402

import tmp_root


TMP = tmp_root.tmp_dir("t11-control-port")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
BONE = "\u68d2"

PORT_LINE = re.compile(r"^\[PORT\] (?P<fields>.*)$")
PREFERENCE_FILE = "control-port"
PUBLISHED_FILE = "control-port.json"
# 一个格子的意思变了协议版本就要跟着变，旧版本的意思不许改写
PROTOCOL = "mmdm.control/7"
# 注入出的模态对话框挂 n 毫秒后自己关：无头下没有用户去按它
MODAL_INJECTION = "MMDM_CONTROL_PORT_MODAL"
# $MMDM_EXPORT_HOLD 让导出停在第一条帧进度边界上：它是信号不是钟，那条缝不看钟、不设界
EXPORT_HOLD_INJECTION = "MMDM_EXPORT_HOLD"
# 产品停住前写 <dir>/held，判据写 <dir>/go
EXPORT_HOLD_HELD = "held"
EXPORT_HOLD_GO = "go"
PREMISE_NOT_MET = "the premise was not met"
# 取值 error/zero 按顺序各放一枪；用掉头一档后同一台窗口还能正常服务
SEND_FAULT_INJECTION = "MMDM_CONTROL_PORT_SEND_FAULT"
# 10055 是 WSAENOBUFS（内存压力那一档）
INJECTED_SEND_ERROR = 10055
UNKNOWN_OPERATOR = "no_such_operator_at_all"
OPEN_THE_MODEL = "import mmdm\n" + door_script(MODEL) + "mmdm.invoke_operator('state')['data']"
OPEN_THE_FIXTURE = "import mmdm\n" + door_script(MODEL, MOTION)

# 窗口读数按需：每条答案都带一份就是把「读一次控件树」变成每条都读
RESPONSE_FIELDS = (
    "protocol", "op", "context", "ok", "refused", "exit_code", "status", "duration_ms",
    "text", "traceback", "log", "outputs", "state", "refusal", "queue", "limits",
    "port", "pid", "address", "authentication",
)
SERVES_CELL = "ops"
# queue 那一格是端口线程自己的计数
QUEUE_FIELDS = ("polls", "accepted", "received", "queued", "started", "answers", "control_answers",
                "cleared", "delivered", "undelivered", "send_errors", "send_zero", "abandoned", "depth",
                "waited_ms", "waited_polls", "modal_when_read")
# 控制类回答里那几格必须是「没有」，不是上一次的旧值
CONTROL_ABSENT_FIELDS = ("state", "window", "log", "outputs", "traceback")
CONTROL_BLOCK_FIELDS = ("killed", "cleared", "abandoned", "running")
KILLED_FIELDS = ("op", "connection", "peer", "running_ms")
RUNNING_FIELDS = KILLED_FIELDS
CONTROL_ANSWER_FIELDS = tuple(sorted((set(RESPONSE_FIELDS) - set(CONTROL_ABSENT_FIELDS)) | {"control"}))
STATUS_ANSWER_FIELDS = tuple(sorted(set(CONTROL_ANSWER_FIELDS) | {SERVES_CELL}))
STATUS_FIELDS = ("state", "complete", "deferred")
LIMIT_FIELDS = ("max_request_bytes", "client_timeout_ms", "send_timeout_ms")
# 这条限额管的是把整条请求送达，不是答案最多跑多久；措辞不判
DELIVERY_NEEDLES = ("delivering the request", "not about how long")
# 这三个 id 是端口契约：包里 README 按它们渲染，另两条判据拿它们对账
NOTICE_IDS = ("no-authentication", "loopback-only", "not-a-security-boundary")

# 只在前几块等：每块都等会撞上产品自报的 10 s send_timeout（实测只写出去 835584 字节就被收）
GATED_CHUNKS = 3

EXECUTOR_CALL = "runner.run(code)"
EXECUTOR_TYPE = "mmdm::ScriptInterpreter"
EXECUTOR_BINDING = "set_session_access("


WIDGET_OP = "widgets"
PHASES_OP = "phases"
WINDOW_OP = "window"
WINDOW_FIELDS = ("width", "height", "event_polls", "served", "dropped", "modal", "statusbar",
                 "statusbar_port")
# 「交了几次」是两本账：有人点名那几次，与控件像素变了那几次。票 06 之后这一块还带上活控件那四族
# （属性面板字段 / 帮助面板文本 / console 执行计数 / 像素证据），原来那四格一个不少 ——
# 所以这张表仍然是那个块的全部格。
WIDGET_FIELDS = ("handovers", "geometry_handovers", "viewport", "time_view",
                 "properties", "help", "console", "pixels")
# pixel_* 是控件此刻那一对，batch_* 是这一批装配时用的那一对；两对相等 = 配得上
WIDGET_VIEWPORT_FIELDS = ("frame", "identity", "batch_sha256", "instances",
                          "camera_matrix_sha256", "pixel_width", "pixel_height",
                          "batch_width", "batch_height")
# interval_ms 是名义周期（1000/30），不是「这一拍等了多久」；frame 是游标那条竖线站的那一帧
WIDGET_TIME_VIEW_FIELDS = ("has_session", "frame", "start_frame", "end_frame", "rows", "zoom",
                           "scroll", "filter_all", "line_x", "interval_ms", "beat_count",
                           "schedule_lag_ms")

HEX64 = re.compile(r"^[0-9a-f]{64}$")
BATCH_IDENTITY = re.compile(
    r"^frame:-?\d+/start:-?\d+/preview:[a-z-]+/pose:\d+/edit:\d+/instances:\d+"
    r"/vertices:\d+/indices:\d+/poses:(?:-|\d+=\d+(?:,\d+=\d+)*)$")


def fold(text, limit=1400):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def set_problems(wanted, got, what):
    missing = sorted(set(wanted) - set(got))
    extra = sorted(set(got) - set(wanted))
    problems = []
    if missing:
        problems.append("%s: declared over there but missing here: %s" % (what, missing))
    if extra:
        problems.append("%s: present here but not declared over there: %s" % (what, extra))
    return problems


def count_problems(value, what):
    if isinstance(value, bool) or not isinstance(value, int):
        return ["%s is not a count (a whole number, zero or more): %r" % (what, value)]
    if value < 0:
        return ["%s is negative: %r" % (what, value)]
    return []


def named_request_problems(value, what):
    if value is None:
        return []
    if not isinstance(value, dict):
        return ["%s is neither null nor an object: %r" % (what, value)]
    return set_problems(KILLED_FIELDS, sorted(value.keys()), "a field of %s" % what)


def running_problems(response, min_running_ms=1):
    problems = []
    running = (response.get("control") or {}).get("running")
    if not isinstance(running, dict):
        return ["control.running does not name the request that is running now: %r (null is 'none is "
                "running' - something is running here)" % (running,)]
    problems += set_problems(RUNNING_FIELDS, sorted(running.keys()), "a field of control.running")
    if not str(running.get("op") or "").strip():
        problems.append("control.running names no request ('which request is running'): %r" % (running,))
    if int(running.get("connection") or 0) <= 0:
        problems.append("control.running names no connection (whose request it is): %r" % (running,))
    if not str(running.get("peer") or "").strip():
        problems.append("control.running names no peer for it: %r" % (running,))
    if int(running.get("running_ms") or -1) < min_running_ms:
        problems.append("control.running does not say how long it had been running (%r ms, expected at "
                        "least %d)" % (running.get("running_ms"), min_running_ms))
    return problems


def abandoned_problems(response, min_current=1, min_cumulative=1):
    problems = []
    control = response.get("control") or {}
    problems += count_problems(control.get("abandoned"), "control.abandoned")
    if isinstance(control.get("abandoned"), int) and not isinstance(control.get("abandoned"), bool):
        if int(control["abandoned"]) < min_current:
            problems.append("control.abandoned=%r: nobody is named as unowned although a caller went "
                            "away (expected at least %d)" % (control.get("abandoned"), min_current))
    queue = response.get("queue") or {}
    if int(queue.get("abandoned", -1)) < min_cumulative:
        problems.append("queue.abandoned=%r: the port's own counter does not say it found a caller gone "
                        "(expected at least %d)" % (queue.get("abandoned"), min_cumulative))
    return problems


def control_class_problems(response):
    problems = []
    for field in CONTROL_ABSENT_FIELDS:
        if field in response:
            problems.append("%s=%r: a control-class answer carries no session readings - that field has to be "
                            "absent (a stale copy of the last answer is not a reading)"
                            % (field, response.get(field)))
    block = response.get("control")
    if not isinstance(block, dict):
        problems.append("the response has no control block (it is what this family adds instead of the "
                        "readings): %r" % (block,))
        return problems
    problems += set_problems(CONTROL_BLOCK_FIELDS, sorted(block.keys()), "a field of the control block")
    problems += named_request_problems(block.get("killed"), "control.killed")
    problems += named_request_problems(block.get("running"), "control.running")
    # control.abandoned 是「此刻有几条请求没人要了」（在跑 + 排着）
    problems += count_problems(block.get("abandoned"), "control.abandoned")
    return problems


def bypass_problems(response):
    problems = []
    queue = response.get("queue") or {}
    if int(queue.get("control_answers", 0)) < 1:
        problems.append("queue.control_answers=%r: the wire thread did not answer a control-class request "
                        "itself" % queue.get("control_answers"))
    if int(queue.get("waited_polls", -1)) != 0:
        problems.append("queue.waited_polls=%r: this one waited for the window's thread - a control-class "
                        "request queued behind the very thing it has to answer through is the same as not "
                        "being answerable" % queue.get("waited_polls"))
    if int(queue.get("waited_ms", -1)) != 0:
        problems.append("queue.waited_ms=%r: same (it never entered the queue)" % queue.get("waited_ms"))
    return problems


def port_line_fields(line):
    match = PORT_LINE.match(line.strip())
    if match is None:
        return None
    out = {}
    for piece in match.group("fields").split(" "):
        if "=" not in piece:
            continue
        key, _, value = piece.partition("=")
        out[key] = value
    return out


def exchange(port, payload, half_close=False):
    sock = socket.create_connection(("127.0.0.1", port))
    try:
        sock.sendall(payload + b"\x00")
        if half_close:
            sock.shutdown(socket.SHUT_WR)
        chunks = []
        while True:
            chunk = sock.recv(65536)
            if not chunk:
                break
            chunks.append(chunk)
    finally:
        sock.close()
    return b"".join(chunks)


# 新形状的五格：一条请求一条答案，格子恒定（没有东西时 result 是 {}，其余三格是空串）
SCRIPT_ANSWER_FIELDS = ("status", "result", "stdout", "stderr", "message")
RUN_SCRIPT = "run_script"
KILL = "kill"


def ask_the_wire(port, request):
    """One connection, one request, one answer, read the way this wire frames it."""
    payload = request if isinstance(request, bytes) else json.dumps(request).encode("utf-8")
    body = exchange(port, payload)
    if not body:
        raise AssertionError("the port at 127.0.0.1:%s closed without answering" % port)
    return json.loads(body.rstrip(b"\x00").decode("utf-8"))


def a_run_request(code):
    """The body of the one request this layer speaks: the code to run."""
    return {"type": RUN_SCRIPT, "code": code}


def run_code(port, code):
    """The one verb this layer speaks: run this code on the session, hand back the five cells."""
    return ask_the_wire(port, a_run_request(code))


def a_kill_request():
    """The other request this layer speaks: it carries nothing at all."""
    return {"type": KILL}


def kill_the_wire(port):
    """Stop what is running and hand back the same five cells (the kill round trip)."""
    return ask_the_wire(port, a_kill_request())


def send_and_stay_silent(port, body):
    sock = socket.create_connection(("127.0.0.1", port))
    try:
        sock.sendall(body.encode("utf-8") + b"\x00")
    finally:
        sock.close()




def a_hold_dir(root, label):
    path = os.path.join(root, label)
    shutil.rmtree(path, ignore_errors=True)
    os.makedirs(path)
    return path


def hold_marked(root, name):
    return os.path.exists(os.path.join(root, name))


def open_the_hold(root):
    with open(os.path.join(root, EXPORT_HOLD_GO), "w", encoding="utf-8") as handle:
        handle.write(EXPORT_HOLD_GO)


def rearm_the_hold(root):
    #   重新上膛要把上一次的"已停住"标记一起清掉：产品写下它就不再撤销，留着它等于把上一次的事实当这一次的。
    for name in (EXPORT_HOLD_GO, EXPORT_HOLD_HELD):
        path = os.path.join(root, name)
        if os.path.exists(path):
            os.remove(path)


def the_ports_own_status(port):
    return lambda: port.ask_json({"op": "status"})


def wait_for_a_reading(ask, satisfied, attempts=400, what="a reading"):
    #   等一条读数要有个期限：等不到就是这一次的前提没成立，得红着说出来，不许把判据挂死在原地。
    #   期限按**问几次**算，不读钟、也不睡 —— 每一次 ask() 自己就是一次往返，判据不拿时间当量。
    reading = ask()
    for _ in range(attempts):
        if satisfied(reading):
            return reading
        reading = ask()
    if satisfied(reading):
        return reading
    raise AssertionError("%s did not arrive within %d readings; the last one was %r"
                         % (what, attempts, reading))


def queue_facts(reading):
    control = (reading or {}).get("control") or {}
    running = control.get("running") or {}
    queue = (reading or {}).get("queue") or {}
    return (running.get("op"), int(queue.get("depth", 0)), int(queue.get("polls", 0)),
            int(running.get("running_ms") or 0))


def park_the_flight(ask, root, request_answer, want_op=None, want_running_ms=0):
    seen = {"held_path": os.path.join(root, EXPORT_HOLD_HELD), "held": False, "running_op": None,
            "running_ms": 0, "queue_depth": 0, "polls": 0, "answered_while_parked": False,
            "parked": False}
    while True:
        reading = ask()
        seen["running_op"], seen["queue_depth"], seen["polls"], seen["running_ms"] = queue_facts(reading)
        seen["held"] = hold_marked(root, EXPORT_HOLD_HELD)
        seen["answered_while_parked"] = "answer" in request_answer
        if seen["answered_while_parked"]:
            return seen
        enough = seen["held"] and seen["running_ms"] >= int(want_running_ms)
        if want_op is not None:
            enough = enough and seen["running_op"] == want_op
        if enough:
            seen["parked"] = True
            return seen


def parked_problems(seen, want_op=None):
    problems = []
    if seen.get("answered_while_parked"):
        problems.append("%s: the request answered before the seam could hold it, so %s opened nothing "
                        "(the flight was already over)" % (PREMISE_NOT_MET, EXPORT_HOLD_INJECTION))
        return problems
    if not seen.get("held"):
        problems.append("%s: no %s appeared while that request was still unanswered, so %s opened no "
                        "window at all (nothing was ever in flight for this criterion to judge)"
                        % (PREMISE_NOT_MET, seen.get("held_path"), EXPORT_HOLD_INJECTION))
        return problems
    if want_op is not None and seen.get("running_op") != want_op:
        problems.append("%s: the port does not name that request as the one running (%r), so 'this thing "
                        "is really in flight right now' is not what was observed"
                        % (PREMISE_NOT_MET, seen.get("running_op")))
    return problems


def _warn_lines(lines):
    return [line for line in lines if "[WARN] control_port:" in line]


def port_warn_lines(port):
    return _warn_lines(port.lines)


def await_port_warns(port, want):
    port.wait_for_lines(lambda lines: len(_warn_lines(lines)) >= want)
    return port_warn_lines(port)


# 窗口环境是写下来的，不继承调用者的 shell：几何跟着界面语言走（中文 1280x800 / 英文 1345x800）

# 界面语言钉在中文（两种里文案更短的那一种）：几何才等于请求的那一对
WINDOW_LANGUAGE = "zh"

# locale 还会改 Qt 格的文字（日期、数字分隔符），同样能改掉面板宽度
WINDOW_LOCALE = "zh_CN.UTF-8"

WINDOW_ENVIRONMENT = (
    ("MMDM_UI_LANG", WINDOW_LANGUAGE,
     "the UI language decides every label's width, and the layout's minimum width decides the window's"
     " geometry (the same tree is 1280x800 in Chinese and 1345x800 in English) - stated here, so that the"
     " caller's shell cannot pick it (see WINDOW_LANGUAGE for why Chinese)"),
    ("LANG", WINDOW_LOCALE,
     "QLocale::system() reads this family and the product asks it when $MMDM_UI_LANG is empty; it also"
     " formats the dates and numbers Qt renders itself, which moves panel widths too"),
    ("LC_ALL", WINDOW_LOCALE,
     "the same cell as LANG: LC_ALL outranks LANG for every category, so it is stated to the same value"
     " (otherwise a caller's LC_ALL silently overrides the LANG written above)"),
    ("MMDM_UI_LANG_CLICKS", None,
     "an injection the product reads as 'click the language button n times' - the caller's value would"
     " rewrite this window's language after it came up (absent = the product's own 0 clicks)"),
    ("MMDM_CONTROL_PORT_MODAL", None,
     "an injection (a modal dialog the product puts up itself): a criterion's own knob, never something"
     " this window may inherit"),
    ("MMDM_CONTROL_PORT_SEND_FAULT", None,
     "an injection (the wire thread's send() fails once per listed kind); read from the environment when"
     " that thread starts, so inheriting it would change this window's answers"),
    ("MMDM_EXPORT_HOLD", None,
     "the hold seam's directory: inheriting it would park some other run's export inside this window"),
    ("MMDM_FILE_DIALOG_ANSWERS", None,
     "the answer queue of the product's own dialogs: inheriting it would have this window answer asks"
     " that nobody made"),
    ("MMDM_DATA_MODE", None,
     "the portable data mode: it decides which data root this window reads (this layer states the cell"
     " below, per window)"),
    ("MMDM_DATA_DIR", None,
     "the same family: this layer states this window's own data root below, so the caller's must not"
     " survive"),
    ("QT_QPA_PLATFORM", "offscreen",
     "which platform plugin builds the window: offscreen here (a criterion that needs the pixels states"
     " 'windows' as its own knob). Inheriting the caller's value would decide whether this window has"
     " pixels at all"),
)


def window_environment(caller=None):
    environ = dict(os.environ if caller is None else caller)
    for name, value, _why in WINDOW_ENVIRONMENT:
        if value is None:
            environ.pop(name, None)
        else:
            environ[name] = value
    return environ


class Port(object):

    def __init__(self, argv=None, preference=None, env=None, label="port"):
        environment = gui_environment()
        self.data = os.path.join(TMP, label)
        _makedirs(self.data)
        if preference is not None:
            self.write_preference(preference)
        # 环境三层：调用者 shell → 这一层写下的表 → 用例自己的 env=
        environ = window_environment()
        environ["PATH"] = environment.qt_bin + os.pathsep + environ.get("PATH", "")
        environ["MMDM_DATA_DIR"] = self.data
        for name, value in (env or {}).items():
            environ[name] = value
        self.environment = environ
        self.argv = list(argv if argv is not None else ["--port", "0"])
        self.proc = subprocess.Popen([environment.exe] + self.argv, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, cwd=ROOT, env=environ,
                                     text=True, encoding="utf-8", errors="replace",
                                     bufsize=1)
        self.lines = []
        self._lines_cv = threading.Condition()
        self._reader_done = False
        self._reader = threading.Thread(target=self._pump, daemon=True)
        self._reader.start()
        self.report = None
        self.listening = None
        self.port = None
        # 等的是产品自己那行 [PORT]，不设界；等不到留 None 由用例自己判
        self.wait_for_lines(lambda lines: any(port_line_fields(line) is not None for line in lines))
        line = self._find_port_line()
        if line is not None:
            self.listening = line.get("listening") == "1"
            self.port = int(line.get("port", "0"))

    @property
    def stdout_line(self):
        for line in reversed(self.lines):
            fields = port_line_fields(line)
            if fields is not None:
                return fields
        return None

    @property
    def port_file(self):
        path = os.path.join(self.data, "config", PUBLISHED_FILE)
        if not os.path.isfile(path):
            return None
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)

    @property
    def preference_path(self):
        return os.path.join(self.data, "config", PREFERENCE_FILE)

    def write_preference(self, value):
        _makedirs(os.path.join(self.data, "config"))
        with open(self.preference_path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(value + "\n")

    def ask(self, request):
        payload = json.dumps(request).encode("utf-8")
        return self.ask_raw(payload)

    def ask_raw(self, payload, half_close=False):
        return exchange(self.port, payload, half_close=half_close)

    def ask_json(self, request):
        body = self.ask_raw(json.dumps(request).encode("utf-8"))
        return json.loads(body.rstrip(b"\x00").decode("utf-8"))

    def ask_slow(self, request, chunk=4096, gated_chunks=GATED_CHUNKS):
        sock = socket.create_connection(("127.0.0.1", self.port))
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 2048)
            sock.sendall(json.dumps(request).encode("utf-8") + b"\x00")
            # 请求的结束靠那个 NUL，答案回完之后由端口关连接
            chunks = []
            while True:
                piece = sock.recv(chunk)
                if not piece:
                    break
                chunks.append(piece)
                if len(chunks) <= gated_chunks:
                    self.ask_json({"op": "status"})
        finally:
            sock.close()
        return b"".join(chunks)

    def silent_client(self, payload=b""):
        sock = socket.create_connection(("127.0.0.1", self.port))
        try:
            if payload:
                sock.sendall(payload)
            chunks = []
            while True:
                chunk = sock.recv(65536)
                if not chunk:
                    break
                chunks.append(chunk)
        finally:
            sock.close()
        return b"".join(chunks)

    def ask_halves(self, request, half_close=False):
        payload = json.dumps(request).encode("utf-8") + b"\x00"
        half = len(payload) // 2
        sock = socket.create_connection(("127.0.0.1", self.port))
        chunks = []
        failure = None
        try:
            sock.sendall(payload[:half])
            try:
                chunks.append(self.read_one_answer(sock))
            except OSError as exc:
                failure = exc
            if failure is None:
                try:
                    sock.sendall(payload[half:])
                    if half_close:
                        sock.shutdown(socket.SHUT_WR)
                    while True:
                        piece = sock.recv(65536)
                        if not piece:
                            break
                        chunks.append(piece)
                except OSError:
                    pass
        finally:
            sock.close()
        return b"".join(chunks), failure

    @staticmethod
    def read_one_answer(sock):
        body = b""
        while True:
            piece = sock.recv(65536)
            if not piece:
                break
            body += piece
            if body.endswith(b"\x00"):
                break
        return body

    def close(self):
        try:
            self.proc.terminate()
        except Exception:      # noqa: BLE001
            pass
        self.proc.wait()
        self._reader.join()

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()
        return False

    def wait_for_lines(self, predicate):
        with self._lines_cv:
            while True:
                if predicate(self.lines):
                    return True
                if self._reader_done:
                    return predicate(self.lines)
                self._lines_cv.wait()

    def _pump(self):
        try:
            for line in self.proc.stdout:
                with self._lines_cv:
                    self.lines.append(line.rstrip("\n"))
                    self._lines_cv.notify_all()
        except Exception:      # noqa: BLE001
            pass
        finally:
            with self._lines_cv:
                self._reader_done = True
                self._lines_cv.notify_all()

    def _find_port_line(self):
        for line in self.lines:
            fields = port_line_fields(line)
            if fields is not None:
                self.report = fields
                return fields
        return None

    def wait_for(self, count):
        return self.wait_for_lines(
            lambda lines: len([line for line in lines if port_line_fields(line) is not None]) >= count)


def _makedirs(path):
    if path and not os.path.isdir(path):
        os.makedirs(path, exist_ok=True)
    return path


def sha256_file(path):
    return hashing.sha256_file(path)


def run_cli(*argv, env=None):
    environ = None if env is None else dict(env)
    if environ is not None:
        for name in ("MMDM_DATA_DIR", "MMDM_DATA_MODE", "QT_QPA_PLATFORM", "MMDM_SESSION_HOST_PUBLISH",
                     "MMDM_SESSION_HOST_CLAIM_HOLD", "MMDM_CONTROL_PORT_QUIT_FAULT",
                     "MMDM_CONTROL_PORT_SEND_FAULT", "MMDM_CONTROL_PORT_MODAL",
                     "MMDM_EXPORT_HOLD"):
            environ.pop(name, None)
        environ.update(env)
    # 这一跑不设界：跑不完由 runner 的停滞检测收，不在这里写秒数
    proc = subprocess.run([os.path.join(ROOT, "build", "mmdm.exe")] + list(argv),
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=ROOT, env=environ)
    return proc


def setUpModule():
    _makedirs(TMP)


# 只问注册表自己的报告，判据里不另抄一份名单
def operator_declarations():
    proc = run_cli("--api-json")
    if proc.returncode != 0:
        raise AssertionError("--api-json does not run (rc=%d): %s"
                             % (proc.returncode, fold(proc.stdout + proc.stderr)))
    return {entry["name"]: entry for entry in json.loads(proc.stdout)["operators"]}
