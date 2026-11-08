#!/usr/bin/env python3


import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from test_59_window_wiring import gui_environment  # noqa: E402
import hashing                        # noqa: E402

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
PROTOCOL = "mmdm.control/8"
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

LIMIT_FIELDS = ("max_request_bytes", "client_timeout_ms", "send_timeout_ms")
# 这条限额管的是把整条请求送达，不是答案最多跑多久；措辞不判
DELIVERY_NEEDLES = ("delivering the request", "not about how long")
# 这三个 id 是端口契约：包里 README 按它们渲染，另两条判据拿它们对账
NOTICE_IDS = ("no-authentication", "loopback-only", "not-a-security-boundary")

HEX64 = re.compile(r"^[0-9a-f]{64}$")
BATCH_IDENTITY = re.compile(
    r"^frame:-?\d+/start:-?\d+/preview:[a-z-]+/pose:\d+/edit:[0-9a-f]{64}/instances:\d+"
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


def a_hold_dir(root, label):
    path = os.path.join(root, label)
    shutil.rmtree(path, ignore_errors=True)
    os.makedirs(path)
    return path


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


def wait_for_the_export(port, attempts=200000):
    """One request that answers once the export's own reading says it has finished.

    The product lands when that reading says so - a decidable event, not a duration; when it never says so
    this raises and names the premise instead of hanging."""
    code = ("import mmdm\n"
            "result = {'finished': False, 'readings': 0, 'last': None}\n"
            "for _ in range(%d):\n"
            "    result['readings'] += 1\n"
            "    result['last'] = mmdm.invoke_operator('export_progress')['data']\n"
            "    if result['last'].get('finished'):\n"
            "        result['finished'] = True\n"
            "        break\n" % attempts)
    answer = run_code(getattr(port, "port", port), code)
    result = (answer or {}).get("result") or {}
    if not result.get("finished"):
        raise AssertionError("the export never said it had finished within %d readings of export_progress"
                             " (the last one was %r): this run's premise did not hold"
                             % (attempts, result.get("last")))
    return result["last"]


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
        return self.ask_raw(json.dumps(request).encode("utf-8"))

    def ask_raw(self, payload, half_close=False):
        return exchange(self.port, payload, half_close=half_close)

    def ask_json(self, request):
        body = self.ask_raw(json.dumps(request).encode("utf-8"))
        return json.loads(body.rstrip(b"\x00").decode("utf-8"))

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
