#!/usr/bin/env python3
"""test_92* 那一族共用的**起跑口、线上声明的形状与读出读数的判词**（唯一一份）。

拆自 tests/test_92_control_port.py（3891 行）：那一族按「判的那一族」切成一份入口 + 四份概念模块
之后，下面这三类东西都收在这里 —— 一处事实一处来源，谁都不复制一份：

* **起跑口**：起一台离屏窗口（Port）、命令行那一侧（run_cli / sha256_file）、几个裸 socket
  客户端的形状（exchange / send_and_stay_silent / burst_once，以及 Port 上那一族 ask_*）；
* **线上声明的形状**：报出点、信封与按需那几块的字段集合、三条限额、那几条 op 名、协议版本；
* **被不止一份读的读数判词**：fold / set_problems 与**一封控制类回答**的那一组（它的字段集合、
  control 那一块的形状、绕过队列、没人要的活）—— 后两个（control_class_problems / running_problems）
  另有仓里的模块从 tests/test_92_control_port.py 这个名字底下读。

这个文件**不是**判据模块（没有用例、不进任何档），所以它自己不带窗口声明。
"""


import ast
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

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
BONE = "\u68d2"          # 棒（夹具模型里的一根骨）

#: 报出点之一：stdout **那一行**的形状（产品自己印的 key=value，判据按它读）。
PORT_LINE = re.compile(r"^\[PORT\] (?P<fields>.*)$")
#: 偏好开关那份文件（相对便携数据根）与报出端口号那份。
PREFERENCE_FILE = "control-port"
PUBLISHED_FILE = "control-port.json"
#: 这一族线上跑的协议版本（协议里那个名字；一个格子的意思变了 ⇒ 版本跟着变，旧版本的意思不许被
#: 改写）。/3 那一版把 ok 重锚成「这条请求自己判定的是不是『是』」（两封信封同一个答案）；/4 动的是
#: status 进控制类 —— 同一个 op 名底下那一封从"带会话读数的普通答案"变成"控制类那一封"；/5 动的是
#: run / run_script 答案里 logs 那一格的意思（会话账的新行，不再是命令日志的新行）；/6 动的是两处形状
#: —— 会话状态少一格（从前那一格说"这个宿主有没有窗口"）、窗口读数从普通答案搬进按需块（另起一条
#: op，与 widgets / phases 同族），而端口状态多一格说清这台宿主服务哪些请求。
PROTOCOL = "mmdm.control/6"
#: 注入：让「模态挡着」这个局面能被**无头**驱动（产品里那一个 $MMDM_CONTROL_PORT_MODAL）。
#: 值是那个注入出来的模态对话框自己关掉之前挂多久（毫秒）—— 无头下没有用户去按它。
MODAL_INJECTION = "MMDM_CONTROL_PORT_MODAL"
#: 注入（load 族票 07）：让"这一刻那条长活真的在飞"这个**前提按构造开出来**（产品里那一个
#: $MMDM_EXPORT_HOLD）：一次导出停在它的**第一条帧进度边界**上，直到判据写下 <dir>/go。它是**信号，
#: 不是钟**（那条缝自己不看钟、不设界），判据读的是那个目录里出现的路径，判的是一件可判的事。
EXPORT_HOLD_INJECTION = "MMDM_EXPORT_HOLD"
#: 注入（本轮票 07）：让那两档"发送中途失败"能被**无头**驱动（产品里那一个
#: $MMDM_CONTROL_PORT_SEND_FAULT）。取值是逗号分开的一列（error / zero），按顺序**各放一枪** ——
#: 第一次能放的那一次 send() 用掉头一档，所以同一台窗口随后还能正常服务。
SEND_FAULT_INJECTION = "MMDM_CONTROL_PORT_SEND_FAULT"
#: error 那一枪报的那个 Win32 错误码（内存压力那一档）：判据要断言的"那行字里那个数"就是它。
INJECTED_SEND_ERROR = 10055          # WSAENOBUFS
#: 一个谁都没有的算子名（判「同一件拒绝在命令行与端口是同一句」时两边用同一个名字）。
UNKNOWN_OPERATOR = "no_such_operator_at_all"
#: 把夹具装进会话（端口那一条跑的是**同一个**会话）。
OPEN_THE_MODEL = "import mmdm\nmmdm.invoke_operator('open_model', path=%r)['data']\nmmdm.invoke_operator('state')['data']" % MODEL
OPEN_THE_FIXTURE = ("import mmdm\nmmdm.invoke_operator('open_model', path=%r)['data']\nmmdm.invoke_operator('open_motion', path=%r)['data']"
                    % (MODEL, MOTION))

#: 响应里那些**必须**在的字段（声明表 control_port_response_fields()）。
#:   窗口读数那一块**不在**这一族里：它是一块**按需**的读数（见 WINDOW_OP），只有点名问它的那条
#:   请求才带 —— 每一封普通答案里带一份活窗口读数就是把"读一次控件树"变成"每条答案都读一次"。
RESPONSE_FIELDS = (
    "protocol", "op", "context", "ok", "refused", "exit_code", "status", "duration_ms",
    "text", "traceback", "log", "outputs", "state", "refusal", "queue", "limits",
    "port", "pid", "address", "authentication",
)
#: 那一格只有**端口状态**那条请求带：**本宿主服务哪些请求**（一列 op 名，取自派发用的那张同一处表）。
#: 它不是会话读数、也不是按需的一块 —— 它是端口的自证，所以它只在那一条自证的答案里。
SERVES_CELL = "ops"
#: 响应里 queue 那一格：**端口线程自己的**计数（判「窗口线程被占住时端口还在不在动」靠它）。
QUEUE_FIELDS = ("polls", "accepted", "received", "queued", "started", "answers", "control_answers",
                "cleared", "delivered", "undelivered", "send_errors", "send_zero", "abandoned", "depth",
                "waited_ms", "waited_polls", "modal_when_read")
#: 控制类回答**没有**的那几格（声明表 control_port_control_absent_fields）：会话读数，以及
#: 「窗口线程真的跑过东西」才有的那几格。它们在这条路上必须是"没有"，不是上一次的旧值。
CONTROL_ABSENT_FIELDS = ("state", "window", "log", "outputs", "traceback")
#: 控制类回答**多出来**的那一块（声明表 control_port_control_block_fields）。
CONTROL_BLOCK_FIELDS = ("killed", "cleared", "abandoned", "running")
#: control.killed 那一格里的那几格：哪条请求、谁的、跑了多久。
KILLED_FIELDS = ("op", "connection", "peer", "running_ms")
#: control.running 那几格：与 control.killed **同形**（读的是同一处事实的那一条），所以名字也是同一组。
RUNNING_FIELDS = KILLED_FIELDS
#: 控制类那一封的字段集合：声明表那几格 − 那几格会话读数 + 那一块 control。kill 与 quit 答这一封。
CONTROL_ANSWER_FIELDS = tuple(sorted((set(RESPONSE_FIELDS) - set(CONTROL_ABSENT_FIELDS)) | {"control"}))
#: status 那一封：控制类那一封**再多一格**（本宿主服务哪些请求，见 SERVES_CELL）。
STATUS_ANSWER_FIELDS = tuple(sorted(set(CONTROL_ANSWER_FIELDS) | {SERVES_CELL}))
#: 状态位（为「延迟完成」留位：这一版每个答案都在它那条请求跑完之后才发出去）。去掉任何一格，
#: 那条长任务判据就会红。
STATUS_FIELDS = ("state", "complete", "deferred")
LIMIT_FIELDS = ("max_request_bytes", "client_timeout_ms", "send_timeout_ms")
#: 客户端超时那条拒绝必须说清的**两半**（票 10）：这条限额管的是"把整条请求**送达**"，不是"答案最多
#: 跑多久"。这里判的是这两层意思在不在那句里（措辞本身不判，换一个说法照样可以绿）。
DELIVERY_NEEDLES = ("delivering the request", "not about how long")
#: 端口那三条事实的 id（稳定名，措辞不判）：README 那一节就是按这几个 id 渲染的。
#: 它们留在这里是**端口那份契约**（tests/test_93 拿它与包里 README 对账、tests/test_82 拿它与目录对死）。
NOTICE_IDS = ("no-authentication", "loopback-only", "not-a-security-boundary")

#: 端口那一处调用「唯一的执行器」的那一行（与控制台、脚本入口共用同一份实现）。
EXECUTOR_CALL = "runner.run(code)"
EXECUTOR_TYPE = "mmdm::ScriptInterpreter"
EXECUTOR_BINDING = "set_session_access("


#: 那几条**按需**的只读 op：它们各自答一块读数，而那一块只在那条请求的答案里。
#:   活控件读数（声明表 control_port_widget_fields()）、分相累计（control_port_phase_fields()）、
#:   窗口读数（control_port_window_fields()）。三块都**不在**每一封普通答案里：读它们要钱。
WIDGET_OP = "widgets"
PHASES_OP = "phases"
WINDOW_OP = "window"
#: 窗口读数那一块里那几格（引号里是窗口自己那份活读数，不是缓存的一份）。
WINDOW_FIELDS = ("width", "height", "event_polls", "served", "dropped", "modal", "statusbar",
                 "statusbar_port")
#: 它答案里那一块活控件读数，以及那一块里的两半。
WIDGET_FIELDS = ("handovers", "viewport", "timeline")
WIDGET_VIEWPORT_FIELDS = ("frame", "identity", "batch_sha256", "instances",
                          "camera_matrix_sha256")
#: 那一块里时间轴面板自己那几格，外加**钟自己那三个数**（与面板那一行同名同义）：
#: 名义节拍周期 / 已走拍数 / 日程落后。`interval_ms` 报的是名义周期（1000/30），不是"这一拍等了多久"。
WIDGET_TIMELINE_FIELDS = ("has_session", "frame", "start_frame", "end_frame", "slider_value",
                          "interval_ms", "beat_count", "schedule_lag_ms")

#: 一个 sha256 的十六进制形态（视口那份场景的摘要与相机矩阵都是它）。
HEX64 = re.compile(r"^[0-9a-f]{64}$")
#: 那一批要上传的字节的**身份**（它不是内容摘要）。
BATCH_IDENTITY = re.compile(
    r"^frame:-?\d+/start:-?\d+/preview:[a-z-]+/sequence:\d+/edit:\d+/instances:\d+"
    r"/vertices:\d+/indices:\d+$")


def fold(text, limit=1400):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def set_problems(wanted, got, what):
    """双向：多出来的与少掉的都点名（判集合，不判顺序也不判措辞）。"""
    missing = sorted(set(wanted) - set(got))
    extra = sorted(set(got) - set(wanted))
    problems = []
    if missing:
        problems.append("%s: declared over there but missing here: %s" % (what, missing))
    if extra:
        problems.append("%s: present here but not declared over there: %s" % (what, extra))
    return problems


def count_problems(value, what):
    """一格计数：一个不小于零的整数（bool 不算 —— 它是 int 的子类，但不是一个计数）。"""
    if isinstance(value, bool) or not isinstance(value, int):
        return ["%s is not a count (a whole number, zero or more): %r" % (what, value)]
    if value < 0:
        return ["%s is negative: %r" % (what, value)]
    return []


def named_request_problems(value, what):
    """一格「点名一条请求」的读数：**null**（没有），或者同形的四格（哪条请求、谁的、跑了多久）。

    只有这两个形状 —— 多一格、少一格、换成一个数都点名。control.killed 与 control.running 走同一处。
    """
    if value is None:
        return []
    if not isinstance(value, dict):
        return ["%s is neither null nor an object: %r" % (what, value)]
    return set_problems(KILLED_FIELDS, sorted(value.keys()), "a field of %s" % what)


def running_problems(response, min_running_ms=1):
    """「此刻在跑的是哪一条」那一格（control.running）：四格齐全，而且说得清哪条请求 / 谁的 / 跑了多久。

    它读的是与 kill 那一格**同一处**事实（窗口线程取件时写的），所以这不是第二份记账；null 的意思是
    「没有在跑」（这一条判据用在有活在跑的时刻，所以 null 在这里是红的）。
    """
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
    """票 05：这条回答有没有报出"没人要的活"。-> [点名的行]（空 = 报出来了）

    control.abandoned 是**此刻**无主的条数（在跑 + 排着），queue.abandoned 是端口自己那一侧**累计**
    发现过的条数 —— 两个都要在，而且各是一个计数（与 dropped / undelivered 同侧读法，但各是各的数）。
    """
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
    """一条**控制类**回答：一格会话读数都不带，而且那一块自证的字据形状对。

    「没有」是判出来的东西：那几格**不在**响应里。带上一次回答里的 state / window（那正是"旧值"
    那一种失败）在这里必然红 —— 这正是这一族存在的理由：窗口线程被卡住时这条回答由端口线程组装，
    它根本取不到那些读数。control 那一块里那两格「点名一条请求」的读数（kill 杀掉了谁 / 此刻在跑的
    是哪条）各自只许是 null 或那四格。
    """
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
    #   票 05：control.abandoned 是"**此刻**有几条请求没人要了"（在跑 + 排着），所以它是个计数。
    problems += count_problems(block.get("abandoned"), "control.abandoned")
    return problems


def bypass_problems(response):
    """「这条控制类回答**绕过队列**」：它由端口线程当场答（等的那两格是 0），不是排进队伍里等到的。

    排进队列 = 排在那条占着窗口线程的活后面 = 等于答不出来，所以那两格必须都是 0；而"端口线程自己
    答过控制类请求"这件事必须看得见（queue.control_answers）。
    """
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
    """stdout 那一行 -> {key: value}（双引号那一格原样留着引号，判据只比内容）。"""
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


def exchange(port, payload, read_timeout=180, half_close=False):
    """仓里那**一个**裸 socket 客户端的形状：连上、发"请求 + NUL"、**不半关**、读到 EOF。-> bytes

    票 01 / ADR-0034：请求的结束就是那个 NUL 字节。半关（shutdown(SHUT_WR)）只是端口接受的**另一种**
    结束方式，它会把这条等待答案的连接送进"半关 + 空闲"那个状态 —— 而这台机器/这套环境会在 120.0 s
    把它拆掉，长活的答案就丢在那里（端口自己照跑到底、照记 delivered）。所以默认**不半关**。
    half_close 这条开关留着，只给那条专门判"半关也算说完话"的用例（ask_halves(half_close=True)）。
    """
    sock = socket.create_connection(("127.0.0.1", port), timeout=read_timeout)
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


def send_and_stay_silent(port, body, wait=0.2):
    """发一条请求，**不读答案**就把那条连接关掉（close 送出去的是 FIN）。-> None

    票 05 那张判据的前提就是这个"不读"：收缓冲里若留着字（哪怕只有一句拒绝）再关，系统送出去的会是
    RST，而端口那一侧的 peek 读的是 FIN（读到 0 字节）。wait 是留给端口线程把这条读完的时间（它每
    50 ms 一格）。
    """
    sock = socket.create_connection(("127.0.0.1", port), timeout=10)
    try:
        sock.sendall(body.encode("utf-8") + b"\x00")
        time.sleep(wait)
    finally:
        sock.close()


def port_warn_lines(port):
    """这台窗口自己 stderr 里那些**端口自己**写的警告。-> [行]

    启动时还会有别的警告（例如包内那份解释器回落那一行），它们不是这条线在说话 —— 判据只数自己这一族
    写出来的形状（`[WARN] control_port: …`）。
    """
    return [line for line in port.lines if "[WARN] control_port:" in line]


def await_port_warns(port, want, seconds=5.0):
    """等那几行警告顺着 stderr 那根管子到判据手里（等到 want 行，或者到点）。-> [行]"""
    deadline = time.time() + seconds
    while time.time() < deadline:
        lines = port_warn_lines(port)
        if len(lines) >= want:
            return lines
        time.sleep(0.05)
    return port_warn_lines(port)


class Port(object):
    """驱动一个跑着的 mmdm_gui 窗口，它的控制端口就是被驱动的那一面。

    每个实例有自己的便携数据目录（$MMDM_DATA_DIR），所以端口文件、偏好开关与别的用例互不干扰；
    端口号由产品自己报（--port 0），判据从不假定某个固定端口是空的。
    """

    def __init__(self, argv=None, preference=None, env=None, label="port", timeout=120):
        environment = gui_environment()
        self.data = os.path.join(TMP, label)
        _makedirs(self.data)
        if preference is not None:
            self.write_preference(preference)
        environ = dict(os.environ)
        #   判据不许继承跑它那台机器上的注入与数据目录：每一格都**点名**给或不给。
        for name in ("MMDM_CONTROL_PORT_MODAL", "MMDM_CONTROL_PORT_SEND_FAULT", "MMDM_EXPORT_HOLD",
                     "MMDM_UI_LANG",
                     "MMDM_UI_LANG_CLICKS", "MMDM_FILE_DIALOG_ANSWERS", "MMDM_DATA_DIR",
                     "MMDM_DATA_MODE"):
            environ.pop(name, None)
        environ["PATH"] = environment.qt_bin + os.pathsep + environ.get("PATH", "")
        environ["QT_QPA_PLATFORM"] = "offscreen"
        environ["MMDM_DATA_DIR"] = self.data
        for name, value in (env or {}).items():
            environ[name] = value
        self.argv = list(argv if argv is not None else ["--port", "0"])
        self.proc = subprocess.Popen([environment.exe] + self.argv, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, cwd=ROOT, env=environ,
                                     text=True, encoding="utf-8", errors="replace",
                                     bufsize=1)
        self.lines = []
        self._reader = threading.Thread(target=self._pump, daemon=True)
        self._reader.start()
        self.report = None
        self.listening = None
        self.port = None
        deadline = time.time() + timeout
        while time.time() < deadline:
            line = self._find_port_line()
            if line is not None:
                self.listening = line.get("listening") == "1"
                self.port = int(line.get("port", "0"))
                return
            if self.proc.poll() is not None:
                return
            time.sleep(0.05)

    # ---- 报出的三处 ----
    @property
    def stdout_line(self):
        """stdout 那一行（报出之二）；没有就 None。"""
        for line in reversed(self.lines):
            fields = port_line_fields(line)
            if fields is not None:
                return fields
        return None

    @property
    def port_file(self):
        """便携数据目录里那个文件（报出之三）；没有就 None。"""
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

    # ---- 一次请求 ----
    def ask(self, request, read_timeout=180):
        """发一条 JSON 请求（NUL 结尾），收一条 JSON 响应。-> dict"""
        payload = json.dumps(request).encode("utf-8")
        return self.ask_raw(payload, read_timeout=read_timeout)

    def ask_raw(self, payload, read_timeout=180, half_close=False):
        """发任意字节（NUL 结尾），收回**全部**字节（响应也以 NUL 结尾）。-> bytes

        形状只有一处实现（见 exchange）：默认**不半关**（票 01）。
        """
        return exchange(self.port, payload, read_timeout=read_timeout, half_close=half_close)

    def ask_json(self, request, read_timeout=180):
        body = self.ask_raw(json.dumps(request).encode("utf-8"), read_timeout=read_timeout)
        return json.loads(body.rstrip(b"\x00").decode("utf-8"))

    def ask_slow(self, request, chunk=4096, pause=0.001, read_timeout=300):
        """一个**慢**读者：小块读、每块之间歇一下（判据用来逼出「部分发送排队续写」那一档）。

        一次读完的话 socket 缓冲就能把几 MB 收完 ⇒ 判据扫的是个空。
        """
        sock = socket.create_connection(("127.0.0.1", self.port), timeout=read_timeout)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 2048)
            sock.sendall(json.dumps(request).encode("utf-8") + b"\x00")
            #   不半关（票 01）：请求的结束靠那个 NUL，答案回完之后由端口关连接。
            chunks = []
            while True:
                piece = sock.recv(chunk)
                if not piece:
                    break
                chunks.append(piece)
                time.sleep(pause)
        finally:
            sock.close()
        return b"".join(chunks)

    def silent_client(self, payload=b"", read_timeout=60):
        """连上但**什么都不发**（判客户端超时用）。-> bytes（读到 EOF 为止）"""
        sock = socket.create_connection(("127.0.0.1", self.port), timeout=read_timeout)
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

    def ask_halves(self, request, gap, half_close=False, read_timeout=120):
        """一条请求**分两半**发，两半之间隔 gap 秒（判据让这个间隔大于那条客户端限额）。

        这就是票 10 那个局面：超时那一刻这条请求只送来了一半。返回 (读到的字节, 读的时候那个
        socket 错误或 None) —— 客户端拿到裸 socket 错误正是"那句具名拒绝没送到"的那种失败，
        所以这里把两样**原样**交出去，由判据去判。half_close 那一档在第二半之后再说一句
        "我说完了"（shutdown(WR)），于是端口那一边的收尾走的是对端关掉写的那一半那条路。
        """
        payload = json.dumps(request).encode("utf-8") + b"\x00"
        half = len(payload) // 2
        sock = socket.create_connection(("127.0.0.1", self.port), timeout=read_timeout)
        chunks = []
        failure = None
        try:
            sock.sendall(payload[:half])
            time.sleep(gap)               # 比那条限额久：端口那边已经判过超时了
            sock.sendall(payload[half:])
            if half_close:
                sock.shutdown(socket.SHUT_WR)
            while True:
                piece = sock.recv(65536)
                if not piece:
                    break
                chunks.append(piece)
        except OSError as exc:            # 裸 socket 错误照原样交出去（判据要抓的就是它）
            failure = exc
        finally:
            sock.close()
        return b"".join(chunks), failure

    @staticmethod
    def read_one_answer(sock, within):
        """在一条连接上读到**一条**以 NUL 结尾的答案（读到就返回，不读到 EOF）。"""
        body = b""
        deadline = time.time() + within
        while time.time() < deadline:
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
            self.proc.wait(timeout=15)
        except Exception:      # noqa: BLE001 —— 关掉自己起的进程，失败就硬杀
            try:
                self.proc.kill()
            except Exception:
                pass
        self._reader.join(timeout=5)

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()
        return False

    def _pump(self):
        try:
            for line in self.proc.stdout:
                self.lines.append(line.rstrip("\n"))
        except Exception:      # noqa: BLE001 —— 管道关了就是读完了
            pass

    def _find_port_line(self):
        for line in self.lines:
            fields = port_line_fields(line)
            if fields is not None:
                self.report = fields
                return fields
        return None

    def wait_for(self, count, timeout=180):
        """等到 stdout 上出现第 count 行 [PORT]（偏好开关那一档里它打印 listening=0）。"""
        deadline = time.time() + timeout
        while time.time() < deadline:
            for line in self.lines:
                if port_line_fields(line) is not None:
                    count -= 1
            if count <= 0:
                return True
            if self.proc.poll() is not None:
                break
            time.sleep(0.05)
        return False


def _makedirs(path):
    if path and not os.path.isdir(path):
        os.makedirs(path, exist_ok=True)
    return path


def sha256_file(path):
    #   盘上那些字节的 sha256（唯一一份实现在 tools/hashing.py；只算字节，不做行尾归一化）。
    return hashing.sha256_file(path)


def run_cli(*argv, env=None):
    """命令行那一侧（判「同一个参数组合得到同一句结论与同一份字节」时用）。

    env 是**这一跑的环境**（给的是哪一份数据根就说哪一份）；不给就照旧继承当下的环境。
    """
    environ = None if env is None else dict(env)
    if environ is not None:
        #   判据不许继承跑它那台机器上的注入与数据目录：每一格都**点名**给或不给（与 Port 同一条口径）。
        for name in ("MMDM_DATA_DIR", "MMDM_DATA_MODE", "QT_QPA_PLATFORM", "MMDM_SESSION_HOST_PUBLISH",
                     "MMDM_SESSION_HOST_CLAIM_HOLD", "MMDM_CONTROL_PORT_QUIT_FAULT",
                     "MMDM_CONTROL_PORT_SEND_FAULT", "MMDM_CONTROL_PORT_MODAL",
                     "MMDM_EXPORT_HOLD"):
            environ.pop(name, None)
        environ.update(env)
    proc = subprocess.run([os.path.join(ROOT, "build", "mmdm.exe")] + list(argv),
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=ROOT, timeout=900, env=environ)
    return proc


def setUpModule():
    _makedirs(TMP)


#: 「谁改编辑数据」只问注册表自己的报告（--api-json 那一份）：判据里不另抄一份名单。
def operator_declarations():
    proc = run_cli("--api-json")
    if proc.returncode != 0:
        raise AssertionError("--api-json does not run (rc=%d): %s"
                             % (proc.returncode, fold(proc.stdout + proc.stderr)))
    return {entry["name"]: entry for entry in json.loads(proc.stdout)["operators"]}
