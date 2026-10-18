#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程（一台离屏的、一台真显示的），另跑**两次**窗口的**脚本入口**当那两句
#   具名拒绝（缺窗口 / 缺会话）的出处，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里
#   有一笔预算。
"""mcp 那几条能动的动词（算子 / 脚本 / 杀）：一个 agent 真的能把眼前那个会话驱动起来。

判的是**行为与集合**，不判措辞。每一条动词各自的形状，以及它们共有的那几条纪律：

【票 08】从前这里还有两条动词：`session <名字> 值...`（会话命令按声明顺序的位置参数）与
`shot <路径>`（`session screenshot` 的快捷）。两条都删了 —— 它们生成的那一段代码今天由调用方
自己写给 `py`（会话上的动作就是算子面那一条），所以判词反过来判它们的**缺席**：rc=3「没有这一条」，
而且用法文本末行动词表里没有它们。

* **参数写法与命令行同一种**：`op <算子> --key value ...` 与 `mmdm <算子> --key value ...` 逐条相同
  （`--key=value` 也认；值以 `--` 开头按漏了值算 —— 这两条都是命令行那条实现里的规矩）；
  `py` 内联 / 从 stdin / `--script <文件>`。它们都走**同一根管子**（一条请求 = 一条连接 = 一条回应），
  没有第二条执行路径。

* **执行上下文按算子自己的声明选**：--api-json 的 requires_context / context_requirements 说需要交互
  上下文就是 invoke，其余是 execute；两个显式覆盖（--invoke / --execute）各强制一头。判在**线上字节**
  上（假端口把请求原样记下来），并在真端口上两个方向各做一次。
  声明表里**没有**的名字（界面层自己注册的那几条只在窗口程序的出口里，而这一份读的是非 Qt 那个 exe
  的出口）走两趟：先按默认那一头发，宿主答 rc=3「这条路上没有这条入口」时换另一头再发一次，两头都答
  rc=3 时送出去的是后一条 —— 哪一头有由宿主答。文档认识的名字与显式覆盖**不重发**：那一次 rc=3 就是
  宿主的答案。
* **一条请求形状**：那一段手写的代码就是**那条** run_script 请求 —— 假端口上逐字节比请求与回应；
  真窗口上经一台**记录用的中转**逐字节比请求，并比两次回应的判定与它们造成的效果（`py` 与
  `request` 两条动词给的是同一串字节）。
* **截图没有自己的协议**：它经 `py` 送的是一句算子调用 —— 真显示窗口上它真的写出那张 PNG
  （尺寸 = 那个窗口自己的尺寸），离屏窗口上它是**缺窗口**的具名拒绝。

* **那台真显示窗口跟着端口走**（票 07）：经包装程序改一次动作之后，它自己写出来的 PNG 与改之前
  **字节不同**（判据复用它这台窗口，零新增冷启），而那条按需的只读 op（widgets）报的视口身份
  也跟着动了 —— 两面一起判：读数说"视口收下了会话此刻的字节"，产品说"屏幕上那张图真的变了"。
* **同一句拒绝**：缺会话 / 缺窗口 / 不认识的名字，那三句都取自**唯一一份**实现 —— 判据把包装程序的
  回应与**另一个前端**打印的那一句逐字节比，而哪一句由**能说出那一句**的前端给：缺窗口与缺会话这两句
  出自窗口自己的脚本入口（离屏空壳），不认识的名字出自 `mmdm.exe <算子>`。非 Qt 那个前端
  （`mmdm.exe -b --python`）不持有会话，它说的是**另一句**（整条交互上下文都不在）—— 那一条也判：
  判的是它与"缺会话"那一句**不是同一句**。
* **长活等到答案为止**：包装程序没有自己的读超时（真正的出口是 kill）；判据既判「等了够久」，也判真
  窗口上一条睡着的脚本照样把答案带回来。
* **撤销栈**：经包装程序做的一次改动真的让撤销深度动了，一次撤销把会话读回原状（dump 逐字节相同）。

harness：包形状的一棵树（`<TMP>/package/mmdm.exe` + `mcp/`）—— 包装程序自己找路（包根 = 它上一级）
靠的就是它；判据用**跑这一套判据的那个 CPython** 起 `mmdm-mcp.py`（包装程序只用标准库），数据根用
`$MMDM_DATA_DIR` 指到判据自己造的那一格端口文件。包内那份钉死的解释器与两个 shim 由票 07 的判据管。
"""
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

from test_13_gui_shell import gui_environment      # noqa: E402 —— 起真窗口那个既有 helper
from test_92_control_port import Port             # noqa: E402 —— 既有那个裸 socket 客户端（真窗口）
#   票 06：长活那一条的**前提**读产品自报的那一格（control.running.running_ms），所以这里用
#   control_port_support 那两样（与 test_92_kill 同一条口径）：一个等产品的读数，一个读它那几格。
from control_port_support import (
    queue_facts,
    the_ports_own_status,
    wait_for_a_reading,
)
import hashing                                    # noqa: E402

import tmp_root

import api_doc   # noqa: E402 —— 包内那份文档的渲染器（与打包那一趟同一份实现）

TMP = tmp_root.tmp_dir("t98-mcp-can-act")
PACKAGE = os.path.join(TMP, "package")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
#: 夹具动作（票 07 那条真像素判据要一个**有动作**的会话：它把会话停在动作里的一帧上再改一个分量）。
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
#: 夹具模型里的一根骨：算子的 --bone 收的是**名字**（VMD 的轨按名字对），不是下标。
BONE = "\u68d2"          # 棒
PORT_FILE_NAME = "control-port.json"
#: 一个谁都没有的算子名（命令行与端口两边用同一个名字判「同一句拒绝」）。
UNKNOWN_OPERATOR = "no_such_operator_at_all"
#: 验收注入（判据的开关，不是产品行为）：让"数据根那句答案送不出去"这个局面能被确定性地造出来。
#: 两档（同一个开关，与 $MMDM_CONTROL_PORT_SEND_FAULT=error,zero 同形）：**drop** = 一个字都送不出去；
#: **drop-late** = 前一半送得出去、最后那一句送不出去。它是 $MMDM_CONTROL_PORT_SEND_FAULT /
#: $MMDM_SESSION_HOST_CLAIM_HOLD 那一族的下一个：**只注入"送达变成否"这一件事**，别的一步不改。
ANSWER_FAULT = "MMDM_DATA_DIR_ANSWER_FAULT"
ANSWER_FAULT_DROP = "drop"
ANSWER_FAULT_DROP_LATE = "drop-late"
#: 一段真的会改东西的会话动作：改一个姿态分量（它写编辑数据 ⇒ 撤销栈会动）。
EDIT_COMPONENT = "pz"
EDIT_VALUE = "3.5"
#: 协议的分隔符（回应以它结尾，它不算回应本体）。
NUL = bytes([0])
#: 「那条长活真的在飞」的地板（毫秒，读的是**产品自报**的 control.running.running_ms）：判据等到
#: 产品自己报出这个数才往下走 —— 那一刻那条活的答案一定还没回来。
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
    """那份回应 -> dict。结尾那个 NUL 是协议的分隔符，不算回应本体。"""
    raw = body if isinstance(body, bytes) else as_text(body).encode("utf-8")
    return json.loads(raw.rstrip(NUL).decode("utf-8"))


def sha256_file(path):
    """一个文件的 sha256（判"两张 PNG 是不是同一张"用这个，不是文件大小）。"""
    return hashing.sha256_file(path)


def request_bytes(document):
    """判据自己拼的一条请求（紧凑 JSON、UTF-8、不带结尾 NUL）—— 与裸 socket 客户端同一个约定。"""
    return json.dumps(document, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def act(name, **params):
    """会话上一条动作的手写脚本 + `py` 那条动词（== 从前 `session <名字> 值...` 生成的那一段）。

    【票 08 重锚】`session` 那条动词删掉之后，驱动会话改走 `py`/`op`：这里拼出来的那一段就是
    这条动作在算子面上的写法（参数名取自声明表那一行），送出去的是同一条 run_script 请求。
    """
    named = "".join(", %s=%r" % (key, value) for key, value in params.items())
    return ["py", "import mmdm\nmmdm.invoke_operator(%r%s)['data']\n" % (name, named)]


def shot(path):
    """截图那一句算子调用 + `py` 那条动词（== 从前 `shot <路径>` 那条快捷动词发出去的那一段）。"""
    return ["py", "import mmdm\nmmdm.invoke_operator('screenshot', path=%r)['data']\n" % path]


def usage_verbs(usage):
    """用法文本最后那一行报的动词表（按**那一行**读，不按整篇文本里出现过哪些词）。"""
    for line in (usage or "").splitlines():
        if line.startswith("The verbs are:"):
            return sorted(piece.strip().rstrip(".") for piece in line.split(":", 1)[1].split(",")
                          if piece.strip())
    return []


def stage_package():
    """包形状的一棵树：<TMP>/package/mmdm.exe + <TMP>/package/mcp/。"""
    if os.path.isdir(PACKAGE):
        shutil.rmtree(PACKAGE)
    os.makedirs(os.path.join(PACKAGE, "mcp"))
    shutil.copyfile(CLI, os.path.join(PACKAGE, "mmdm.exe"))
    for name in ("mmdm-mcp", "mmdm-mcp.ps1", "mmdm-mcp.py"):
        shutil.copyfile(os.path.join(ROOT, "mcp", name), os.path.join(PACKAGE, "mcp", name))
    return PACKAGE


def _judge_env(data_dir, env_extra):
    """判据自己造的那一份环境：MMDM_* 一律剥掉，只留点名的那几格。

    剥掉是"不许继承跑它那台机器上的注入"；`env_extra` 是**判据点名给的那几格**（例如
    `$MMDM_DATA_DIR_ANSWER_FAULT`）—— 给不给、给什么，一律写在调用点上。
    """
    env = dict(os.environ)
    for name in list(env):
        if name.startswith("MMDM_") and name != "MMDM_DATA_DIR":
            env.pop(name, None)
    env["MMDM_DATA_DIR"] = data_dir
    for name, value in (env_extra or {}).items():
        env[name] = value
    return env


def run_mcp(argv, data_dir, stdin=None, env_extra=None):
    """跑一次包装程序（包形状那棵树里的那一份），数据根指到判据自己造的那一格端口文件。"""
    return subprocess.run([sys.executable, os.path.join(PACKAGE, "mcp", "mmdm-mcp.py")] + list(argv),
                          input=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          env=_judge_env(data_dir, env_extra), cwd=TMP)


def run_cli(argv, data_dir, env_extra=None):
    """跑一次包里那份 `mmdm.exe`（`--data-dir` 那一族的读数从这里来）。"""
    return subprocess.run([os.path.join(PACKAGE, "mmdm.exe")] + list(argv),
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          env=_judge_env(data_dir, env_extra), cwd=TMP)


def write_port_file(data_dir, port, pid="1", address="127.0.0.1", protocol="mmdm.control/999"):
    """在 <data dir>/config/control-port.json 放一格端口文件。

    协议版本**故意**不是产品那个字符串：包装程序不认版本，只把回应送出去。
    """
    config = os.path.join(data_dir, "config")
    os.makedirs(config, exist_ok=True)
    body = {"address": address, "port": port, "protocol": protocol, "pid": str(pid),
            "authentication": "none",
            "limits": {"max_request_bytes": 1048576, "client_timeout_ms": 1000,
                       "send_timeout_ms": 10000}}
    _write_text(os.path.join(config, PORT_FILE_NAME), json.dumps(body) + "\n")
    return data_dir


def fixed_answer(exit_code=0, op="run_script"):
    """一份**固定**的回应字节：字段集合是判据自己造的（与产品无关），里面塞着 CRLF / TAB / 非 ASCII，
    换个编码、补个换行、美化一下都会当场红。结尾是那个 NUL 分隔符。"""
    text = "line one\r\nline two\ttab \u68d2 \"quoted\" back\\slash"
    body = json.dumps({"protocol": "mmdm.control/999", "op": op, "context": "execute",
                       "ok": exit_code == 0, "refused": exit_code == 2, "exit_code": exit_code,
                       "text": text}, separators=(",", ":"), ensure_ascii=False)
    return body.encode("utf-8") + NUL


def relay_once(target, request):
    """把一串字节原样送到 target，把它吐回来的**全部**字节收完（一次调用 = 一条连接）。

    形状与仓里那套客户端一致：转发的那串字节已经带着结尾那个 NUL（假端口收到什么就转发什么），
    **不半关**（ADR-0034），而端口**回完即关**，所以读到 EOF 就是答案收完了。
    """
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
    """站在端口文件那一格上的一台假端口：收到的请求字节与答出去的字节都拿在手里。

    answer：固定的一串回应字节（含结尾 NUL）—— 「同一条请求 ⇒ 同一串回应」靠它，于是「经两条路得到
            逐字节相同的回应」是一件可判的事，而不是一句看起来像的话。
    answers：逐条换答案（第 N 条请求拿 answers[N]，用完了重复最后一条）—— 「第一次答没有这条入口、
            第二次答跑过了」靠它，于是「换一头再发一次」是可以数出来的，不是靠睡眠赌时序。
    relay ：把收到的字节原样转给一个**真**端口，再把真端口吐回来的那串原样送回去（两份都记下来）。
    hold  ：收全请求之后**按住不答**，直到判据叫它 release()（「长活等到答案为止」靠它）。

    票 06：原来这里是 delay=<秒> 加一次 time.sleep —— 那一段是"这一跑等多久"的镜像。现在两个
    可判事件：received（那条请求真的收全了）与 release()（判据放行）；判据等的是这两件事。
    """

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
        #   票 06：这一条 socket 上原来有一个 0.5 s 的超时。现在不设界：叫醒那一条线程靠 close()
        #   里连自己那一下（一个事件），不是"过一会儿再看一眼"。
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def release(self):
        """放行：从这一刻起它才回答（判据等到 received 之后叫它）。"""
        self._release.set()

    def close(self):
        self._stop = True
        #   叫醒那一条阻塞在 accept() 上的线程：连自己一下（事件，不是"睡一会儿等它注意"）。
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
            #   读到那条请求结尾的 NUL 为止：一次请求的结束靠那个字节，不靠对端把写的那一半关掉
            #   （ADR-0034）。这一条 socket 上不设界（票 06）。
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
                self._release.wait()          # 判据放行之前不答：等一个事件，本身不设界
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


# ============================ 命令行那三句的出处（同一份实现的另外两个前端） ============================


def command_line_unknown_operator(name):
    """`mmdm.exe <算子>` 对不认识的名字印的第一行（stderr）。"""
    proc = subprocess.run([CLI, name], stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=ROOT)
    lines = [line for line in as_text(proc.stderr).splitlines() if line.strip()]
    if proc.returncode != 2 or not lines:
        raise AssertionError("the command line did not refuse %r the way it used to (rc=%s): %s"
                             % (name, proc.returncode, fold(as_text(proc.stderr))))
    return lines[0]


def window_session_refusal():
    """窗口的**脚本入口**说"缺会话"那一句（会话起来了、里头还没有场景）：原样那一句。

    【票 08 重锚】这条路从前读的是 `mmdm.exe -b --python` 的那一句，而两个前端说的**不是**同一句：
    非 Qt 那个前端不持有会话，整条交互上下文都不在（ctx == nullptr，"needs a window to run in"），
    而窗口那条路上上下文在、只是里头的场景是空的（ctx.scene == nullptr，"there is no session to act
    on"）。判据要判的是「端口那一句 == 另一个前端那一句」，所以这里读那个**真能说出"缺会话"**的前端
    （窗口自己的脚本入口，与端口是同一份实现的两条路）。
    """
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
    """`mmdm.exe -b --python` 说"整条交互上下文都不在"那一句（那条路不持有会话）。

    这**不是**上面那一句（正控）：它点名同一个动作，说的却是另一件拒绝。
    """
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
    """窗口的**脚本入口**自己把缺窗口那一句印到 stderr 上（它印的是 report.refusal，逐字那一句）。

    脚本里那次调用**不接住**：入口的拒绝那一路把这一句原样写 stderr —— 这就是「命令行打印的那一句」。
    离屏平台的空壳不算真窗口，所以 screenshot 在这条路上按缺窗口具名拒绝。
    """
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


# ============================ 模块级的窗口、假端口与那三句 ============================

_OFFSCREEN = None       # 一台离屏窗口：算子 / 会话动作 / 脚本 / 撤销栈 / 缺会话那几条都判在它身上
_DISPLAY = None         # 一台真显示的窗口：截图那条动词要**真的**写出那张 PNG
_ORACLE = {}            # 那几句具名拒绝（同一份实现的另外几个前端；哪一句由**能说出那一句**的前端给）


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
    #   真显示那一台：平台给成 windows（离屏是**空壳**，一个像素都没有）—— 截图那条动词的存在理由。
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
    """判据自己造的一格数据根：端口文件指到 target_port（真端口、假端口或中转都行）。"""
    return write_port_file(os.path.join(TMP, "data", name), target_port, pid=pid)


def state_of(response):
    return response.get("state") or {}


def mcp_call(test, argv, data):
    """跑一次包装程序，并要求它**判定是**（rc=0）。-> 那份回应（dict）。"""
    proc = run_mcp(argv, data)
    test.assertEqual(proc.returncode, 0, "%s was refused or failed (rc=%s): %s / %s"
                     % (argv, proc.returncode, fold(as_text(proc.stderr)), fold(as_text(proc.stdout))))
    return parse_json(proc.stdout)


# ============================ 一、动词的形状：线上字节说了算（假端口，不需要窗口） ============================


class TheVerbsSpeakTheCommandLinesArgumentsTest(unittest.TestCase):
    """动词都在、参数写法与命令行**同一种**，而两条被删掉的动词（`session` / `shot`）报「没有这一条」：

    判据读的是**发出去的字节**。

    【票 08 重锚】从前这一类判的是"四条动词（算子 / 会话命令 / 脚本 / 截图）"；会话命令与截图那两条
    动词本票删了（它们生成的那段代码今天由 `py` 送），所以留下的判词是：那两条**没有**，而会话上
    的动作经 `py`/`op` 照旧做得到。"""

    def setUp(self):
        self.data = os.path.join(TMP, "data", "stub-verbs")

    def stub_call(self, argv, expected, stdin=None, exit_code=0, answer_op="run_operator"):
        """跑一次包装程序，把发出去的那串字节与它拿回来的那串字节都留在手里。"""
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
        #   一个不存在的子命令是 rc=3（没有这一条）；这三条**在**而且各要一样东西，所以它们对
        #   「什么都没给」是拒绝（rc=2），而且一个连接都不发。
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
        #   `--key value` 与 `--key=value` 是命令行那一条实现里的两种写法，逐条相同。
        #   这里点名 --execute：dump_bones 现在是一个名字两条路（它那条声明需要交互上下文），而
        #   这一条判的是**键的写法**；"自动选哪条路"由下面那一条（按算子的声明）判。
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
        #   需要交互上下文的那几个 -> invoke；其余 -> execute。两个方向各判一次（读的是 --api-json）。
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
        #   界面层自己注册的那几条算子只在**窗口程序**的出口里，而这一份读的是非 Qt 那个 exe 的出口
        #   （ADR-0029：这一份没有指向窗口程序的任何一条路）。于是"文档不认识这个名字"不等于"这个前端
        #   没有它"：先按文档的默认那一头发一条，宿主答 rc=3「这条路上没有这条入口」（那个判定在跑
        #   之前，**一次都没跑**）时换另一头再发一次 —— 哪一头有，由宿主答，不由这一份猜。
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
        #   文档认识这个名字 ⇒ 走哪一头是**声明**说的（上一条判的就是它）。宿主答 rc=3 就是事实：这个
        #   前端没有这条入口 —— 不再换一头。显式覆盖同理：覆盖是调用方的话，不是一次试探。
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
        #   两个覆盖互相矛盾：拒绝，而且什么都不发。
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
        #   票 08：`session` 那条动词删了，它生成的那一段代码（就是这里手写的那一段）经 `py` 送出去
        #   —— 判的仍然是"那段代码 = 那条 run_script 请求"。
        expected = request_bytes({"op": "run_script",
                                  "script": "import mmdm\nmmdm.invoke_operator('set_frame', frame='5')['data']\n"})
        proc, answer = self.stub_call(act("set_frame", frame="5"), expected, answer_op="run_script")
        self.assertEqual(proc.stdout, answer[:-1])
        self.assertEqual(proc.returncode, 0, fold(as_text(proc.stderr)))
        #   没有参数的那几条：空的参数表。
        expected = request_bytes({"op": "run_script", "script": "import mmdm\nmmdm.invoke_operator('state')['data']\n"})
        self.stub_call(act("state"), expected, answer_op="run_script")

    def test_a_windows_path_is_passed_through_as_a_literal(self):
        #   反斜杠不是转义：路径里的 \t / \a / \f 就是两个字符。判据既比线上那一串字节，也把那段
        #   字面量**求值**回来 —— 求值结果必须逐字节等于给进去的那个路径。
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
        #   从前 `session <名字>` 在本地查那张声明表（查不到 = rc=3，消息里点名 --api-json）。那条动词
        #   删掉之后没有第二处查表：`op <名字>` 照发，具名拒绝由那份实现自己给（rc=2，名字在那一句里）。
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
        #   从 stdin 读：同一段代码必须是同一串字节（JSON 与多行代码都走不了 argv，这就是那条路）。
        self.stub_call(["py", "--"], inline, stdin=code.encode("utf-8"), answer_op="run_script")
        self.stub_call(["py", "-"], inline, stdin=code.encode("utf-8"), answer_op="run_script")
        #   给文件：走的是协议里另一格（script_path），路径原样递进去。
        script = _write_text(os.path.join(TMP, "given.py"), code)
        expected = request_bytes({"op": "run_script", "script_path": script})
        self.stub_call(["py", "--script", script], expected, answer_op="run_script")

    def test_the_shot_shortcut_is_gone_and_the_screenshot_goes_through_py(self):
        #   票 08：`shot` 与 `session` 两条动词没了（截图那件事没有自己的协议）—— 它经 `py` 送
        #   那一句算子调用，而请求里只有协议声明的那几格（op / script）。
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

    def test_the_usage_text_lists_no_deleted_verb(self):
        #   用法文本末行报的就是全部动词（判据按**那一行**读，不按整篇文本里出现过哪些词）。
        usage = as_text(run_mcp([], self.data).stdout)
        verbs = usage_verbs(usage)
        self.assertTrue(verbs, "the usage text reports no verb table at all: %s" % fold(usage))
        self.assertIn("py", verbs, verbs)
        self.assertIn("op", verbs, verbs)
        for gone in ("session", "shot"):
            self.assertNotIn(gone, verbs, "the usage text still lists the deleted verb %r: %r"
                             % (gone, verbs))

# ==================== 一之二、数据根那句答案必须**送得到**（rc=0 不许配零字节） ====================


class TheDataRootAnswerIsDeliveredTest(unittest.TestCase):
    """`mmdm.exe --data-dir` 那句答案：写不出去就必须**具名拒绝**，绝不许"判 0 而零字节"。

    包装程序找数据根**只有这一条路**（`config_dir` 读 `--data-dir` 的 config 那一行）。现场那两次
    负载型假红量到的就是"子进程判 0、答案一个字都没到"（票 01 的现场与侦察）：判据这边一红，
    而产品那一侧一声不响。所以这一族把那条**不变量**钉死：

        **判定是（rc=0）必须意味着答案已经送出去了。**

    注入那一格 `$MMDM_DATA_DIR_ANSWER_FAULT=drop` 只把"送达"变成否（关掉标准输出那一头），
    别的一步不改；不注入时那六行人话与 rc=0 照旧（正控）。判据**点名**给这一格，其余
    MMDM_* 一律剥掉。
    """

    def setUp(self):
        self.data = os.path.join(TMP, "data", "answer-delivery")
        os.makedirs(self.data, exist_ok=True)

    def test_a_healthy_stdout_still_gets_the_config_directory_line(self):
        #   正控：不注入时它照旧判 0，而且那一行还在 —— 这一条不许因为加固而变。
        proc = run_cli(["--data-dir"], self.data)
        self.assertEqual(proc.returncode, 0, "the data-root answer is no longer a judged-yes run: %s"
                         % fold(as_text(proc.stderr)))
        self.assertRegex(as_text(proc.stdout), r"(?m)^\[INFO\]\s+config dir:\s*\S",
                         "the answer no longer carries a config directory line: %s"
                         % fold(as_text(proc.stdout)))

    def test_an_answer_that_cannot_be_written_is_a_named_refusal(self):
        #   反证：答案送不出去 ⇒ 具名拒绝 rc=2，而不是"判 0 配零字节"。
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
        #   第二档：前一半到了、最后那一句没到 —— 也算"答案没送完"，同样具名拒绝；而"数据已经
        #   建出来"这件事在判词里说清了，不许含糊成"什么都没做"。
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
        #   不给答案留读者（那一头在子进程写之前就关了）：这一条**不用任何注入**，是纯粹的不变量
        #   判据 —— "答案送不出去"这件事本身必须让这一条命令判 2 并点名，而不是判 0 配零字节。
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
        #   包装程序那一半：同一个注入下它必须**响**（rc=2，一个字节的答案都不许当成成功），
        #   而且 notes 里点名"收到几个字节"与**子进程自己那句理由** —— 下一次现场因此自解释。
        #   桩端口在场，所以"没加固"的那一版会**一路走到底并判 0**：红点的是这件事。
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


# ============================ 二、同一件事经两条路：逐字节相同 ============================


class TheSameActThroughTwoVerbsTest(unittest.TestCase):
    """同一件事经两条动词是**同一条**请求：`py` 拼出来的那串字节 == `request` 原样递进去的那一串。

    【票 08 重锚】从前这两条路是 `session <名字> 值...` 与手写的 `py`（那条动词生成的就是手写的那
    一段代码）。那条动词删掉之后"同一件事 = 同一串字节"仍然判得动：`py` 那一侧由包装程序拼、
    `request` 那一侧由调用方原样递进去 —— 而换一个写法就是另一串（那一条反证还在）。
    """

    ACT = "import mmdm\nmmdm.invoke_operator('select_bone', index='1')['data']\n"

    def envelope(self):
        """`request` 那条动词要递进去的那一串（就是 `py` 拼出来的那一串）。"""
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
        #   反证：把值写成别的字面量，线上那一串就必须**不同** —— 否则上面那条判的是「什么都一样」。
        other = request_bytes({"op": "run_script", "script": "import mmdm\nmmdm.invoke_operator('select_bone', index=1)['data']\n"})
        self.assertNotEqual(other + NUL, request_bytes({"op": "run_script", "script": self.ACT}) + NUL,
                            "two different spellings of the same act are already byte-identical => the "
                            "criterion above has no discriminating power")

    def test_on_the_real_window_the_two_verbs_put_the_same_bytes_on_the_wire(self):
        #   真窗口那一半：判据站在中间（记录用的中转），比的是**真的**发到端口上的那两串字节。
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
        #   两串回应之间有几个**随时刻变的读数**（duration_ms / queue 那几格计数 / 命令条数 / 那一格
        #   计数），所以整串逐字节比在这里不可判；可比的是判定、措辞与它们造成的效果。
        for field in ("op", "context", "exit_code", "refused", "refusal", "text", "traceback"):
            with self.subTest(field=field):
                self.assertEqual(first.get(field), second.get(field),
                                 "the two routes disagree about %r on the real port: %r vs %r"
                                 % (field, first.get(field), second.get(field)))
        #   log 那一格两路都要有、而且都是**这一次执行新增的**那一行会话账（行文本里带着那一格
        #   计数 —— 每执行一次就往上走一格，所以逐字比它比不了；比的是"两路各交回这一行、点的是
        #   同一个动作"）。
        for name, answer in (("py", first), ("request", second)):
            lines = answer.get("log")
            self.assertEqual(len(lines or []), 1,
                             "%s: the run answer does not carry exactly this run's one session-account"
                             " line: %r" % (name, lines))
        self.assertEqual(first["state"]["selected_bone"], 1, "the act did not select that bone")
        #   会话读数也要一样。commands 那一格数的是命令日志的行数（每一次执行都往上走），它不是这次
        #   动作的效果；其余每一格都必须是同一次动作留下的同一个状态。
        first_state = dict(first["state"])
        second_state = dict(second["state"])
        first_state.pop("account_lines", None)
        second_state.pop("account_lines", None)
        self.assertEqual(first_state, second_state,
                         "the same act left the session in two different states:\n  %r\n  %r"
                         % (first_state, second_state))

# ============================ 三、算子那条动词在真端口上两个方向各做一次 ============================


class TheOperatorVerbActsOnTheWindowTest(unittest.TestCase):
    """不需要上下文的算子走 execute；需要交互上下文的走 invoke，而且借用的就是**这个**窗口的会话。"""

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
        #   两读对账，说的都是「这个窗口持有的那个会话」：它**没有**拿到 --model / --motion / --output
        #   （那三个是无头那条路上的必需品）却找到了那根骨、也过了帧范围检查 ⇒ 场景只能来自会话；
        #   而把会话清掉之后同一条调用按缺会话具名拒绝。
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
        #   真端口上判的是**回应里那一格**（线上字节那一半由假端口判）：同一个算子，加了覆盖就换了上下文。
        plain = parse_json(run_mcp(["op", "version"], self.data).stdout)
        forced = parse_json(run_mcp(["op", "version", "--invoke"], self.data).stdout)
        self.assertEqual(plain["context"], "execute", fold(json.dumps(plain)))
        self.assertEqual(forced["context"], "invoke",
                         "the explicit override did not reach the port: %s" % fold(json.dumps(forced)))


# ============================ 四、截图那条动词：真窗口上真的写出那张 PNG ============================


def png_size(path):
    """PNG 的 IHDR 里那一对宽高（判据自己读字节，不问产品）。"""
    with open(path, "rb") as handle:
        head = handle.read(24)
    if head[:8] != bytes([137, 80, 78, 71, 13, 10, 26, 10]) or head[12:16] != b"IHDR":
        raise AssertionError("%s is not a PNG (first bytes: %r)" % (path, head[:16]))
    return struct.unpack(">II", head[16:24])


class TheScreenshotVerbWritesTheWindowTest(unittest.TestCase):
    """截图那一句算子调用（经 `py` 送）：真显示窗口上它真的写出一张那个窗口自己的 PNG；离屏空壳上它是缺窗口的具名拒绝。"""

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
        #   "有没有真窗口"不在会话状态里（它是**宿主**的事实）：这里直接问那个宿主 —— 要宿主能力的
        #   那条动作在真窗口上跑（rc=0），在离屏那个空壳上按具名拒绝。
        self.assertEqual(mcp_call(self, act("window"), data_dir("display", _DISPLAY.port)).get("exit_code"), 0,
                         "the response does not come from a window that is really there: %s"
                         % fold(as_text(proc.stdout)))
        #   窗口那几格是一块**按需**的读数：它不再跟在每一封答案里，所以这里用那条点名它的请求
        #   （同一根管子、同一个窗口）单独问一次。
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


# ============================ 四之二、真显示窗口：改了动作，它自己那张图也得跟着变 ============================


class TheWindowFollowsThePortTest(unittest.TestCase):
    """经包装程序改一次动作 ⇒ 那台真显示窗口自己写出来的 PNG 与改之前**字节不同**。

    复用**既有**那台真显示窗口（_DISPLAY：零新增窗口冷启），它有真端口，也就是"用户眼前那个窗口"
    本身。两面一起判，缺一条都不够：

    * **读数那一面**：那条按需的只读 op（widgets）报的视口身份在改之前与改之后不同 —— 视口自己
      那份场景真的收下了会话此刻的字节（grab() 抓不到 GPU 画出来的那张画，所以"屏幕上变了"这句
      话只能由 PNG 那一面说，而"视口收下了新字节"由这一面说）；
    * **产品那一面**：窗口自己写出来的那张 PNG 的 sha256 不同（两个读数都印在失败信息里）。

    今天（端口那条路一次都不碰控件）这两面都是**相同**的：实测两张 PNG 逐字节一致。
    """

    def setUp(self):
        self.data = data_dir("display", _DISPLAY.port)
        self.work = os.path.join(TMP, "shots")
        os.makedirs(self.work, exist_ok=True)

    def widget_reading(self):
        """那条按需的只读 op 在这个窗口上的读数（走的就是包装程序那条管子）。"""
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
        #   "有没有真窗口"不在会话状态里（它是**宿主**的事实）：这里直接问那个宿主 —— 要宿主能力的
        #   那条动作在真窗口上跑（rc=0），在离屏那个空壳上按具名拒绝。
        self.assertEqual(mcp_call(self, act("window"), self.data).get("exit_code"), 0,
                         "that PNG does not come from a window that is really there: %s"
                         % fold(json.dumps(first_shot)))

        changed = mcp_call(self, act("edit_pose", component=EDIT_COMPONENT, value=EDIT_VALUE), self.data)
        self.assertNotEqual(state_of(changed).get("undo_depth"), None,
                            "the change carries no session readings to judge it with")
        mcp_call(self, shot(after), self.data)
        after_reading = self.widget_reading()

        #   读数那一面：视口自己那份场景的身份动了。
        identity_before = before_reading["widgets"]["viewport"]["identity"]
        identity_after = after_reading["widgets"]["viewport"]["identity"]
        self.assertNotEqual(identity_before, identity_after,
                            "the viewport still holds the bytes it held before the change (identity %s): "
                            "the window did not follow this session" % identity_before)

        #   产品那一面：窗口自己写出来的那张 PNG **字节不同**。
        first, second = sha256_file(before), sha256_file(after)
        self.assertNotEqual(first, second,
                            "the two pictures of that real window are byte for byte the same, although the "
                            "session changed in between:\n"
                            "  before the change  %s (%d bytes, viewport identity %s)\n"
                            "  after the change   %s (%d bytes, viewport identity %s)"
                            % (first, os.path.getsize(before), identity_before,
                               second, os.path.getsize(after), identity_after))


# ============================ 五、那三句拒绝与命令行逐字相同 ============================


class TheRefusalIsTheCommandLinesSentenceTest(unittest.TestCase):
    """缺会话 / 缺窗口 / 不认识的名字：包装程序送回来的就是**唯一一份**实现的那一句。"""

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
        #   new_project 清掉会话（它是**造**会话的那几条之一，所以它自己不会被拒），于是紧接着的一条
        #   会话动作就是「缺会话」那件拒绝 —— 端口送回来的那一句与窗口自己的脚本入口印的那一句逐字相同
        #   （同一份实现的两条路）；非 Qt 那个前端说的是另一句（整条交互上下文都不在），见下一条判据。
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
        #   反证：三句要是同一句，上面那三条比的就只是一句话。
        self.assertEqual(len({_ORACLE["unknown-operator"], _ORACLE["missing-session"],
                              _ORACLE["missing-window"]}), 3,
                         "the three refusals are not three different sentences: %r" % (_ORACLE,))

    def test_there_is_no_session_is_not_the_same_refusal_as_there_is_no_context(self):
        #   正控（票 08 重锚）：这两件拒绝不是同一句 —— 非 Qt 那个前端不持有会话，整条交互上下文都不在
        #   （ctx == nullptr）；窗口那条路上上下文在、只是里头没有场景（ctx.scene == nullptr）。所以
        #   "端口那一句 == 另一个前端那一句"这一条判词必须指定**哪一条前端**能说出那一句：见上面
        #   window_session_refusal() 的读数。这里把两句话都摆出来，并点名同一件动作。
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


# ============================ 六、长活等到答案为止 ============================


class TheWrapperWaitsForALongAnswerTest(unittest.TestCase):
    """真正的出口是 kill，不是超时：包装程序等到答案为止（自己那一边不设人为读超时）。"""

    def test_a_slow_answer_is_waited_out_and_comes_back_untouched(self):
        #   票 06：这一条原来睡 4 s 再判"至少等了 3.5 s"。两处都换成了**事件**（判据不掐表、也不睡）：
        #   ①那条请求真的收全了；②这一刻包装程序**还在等**（它没有自己造一个读超时走出来）；
        #   ③判据放行之后那一串字节逐字节回来。红了点名的是第②件事。
        answer = fixed_answer(0, op="run_script")
        data = os.path.join(TMP, "data", "stub-slow")
        with StubPort(answer=answer, hold=True) as stub:
            write_port_file(data, stub.port)
            result = {}

            def call_it():
                result["proc"] = run_mcp(act("state"), data)

            caller = threading.Thread(target=call_it, daemon=True)
            caller.start()
            stub.received.wait()               # 事件：那条请求真的到了端口这一格
            self.assertTrue(caller.is_alive(),
                            "the wrapper came back before that port had answered anything: it has a read "
                            "timeout of its own")
            stub.release()                     # 放行：从这一刻起它才回答
            caller.join()
            proc = result["proc"]
        self.assertEqual(proc.returncode, 0, "the wrapper gave up on a slow answer: %s"
                         % fold(as_text(proc.stderr)))
        self.assertEqual(proc.stdout, answer[:-1], "the slow answer did not come back untouched: %r"
                         % proc.stdout)

    def test_a_script_that_really_sleeps_on_the_live_session_still_brings_its_answer_back(self):
        #   票 06：这里原来由判据掐表判"至少等了 2.5 s"。那个地板现在读的是**产品自报**的那一格
        #   （control.running.running_ms）：等它到了 RUNNING_FLOOR_MS 时，那条活的答案**还没回来**
        #   —— 那一刻判据才往下走，所以"包装程序真的等到了它"这件事不再由判据量的秒数决定。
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
    """包装程序那一格：`mmdm-mcp py "print(...)"` 回来的 `text` 里有那段文字。

    包装程序**一个字节都不改写**端口的回答（它只是把那串字节送出去，另一条判据钉着逐字节），所以这里
    判的是那一格真的到了出口，不是包装程序自己造了一段话。
    """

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

# ============================ 七、撤销栈：经包装程序做的改动真的进那一条栈 ============================


class TheUndoStackMovesTest(unittest.TestCase):
    """agent 的每一次改动都进用户那一条撤销栈：深度真的动了，一次撤销回到原状。

    这条判据走的是**会话上那条动作**那条路（edit_pose：它自己开一次手势事务，所以那条 delta 真的进栈）。
    经端口跑**算子**的那条路是端口宿主那一半的事（一个声明了 writes_edit_data 的算子要不要被开事务
    包起来、写完之后会话要不要刷新），判在端口那一侧；这一份不替它下结论，也不掩盖它。
    """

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
        #   dump_bones 那一行的参数表现在是**并集**（一个名字两条路），所以 session 那条动词的
        #   "值个数 == 表里参数个数"这条形状在这里不再是它的调用形状 —— 调用点改成 py 那条动词里
        #   的一句 mmdm.session.dump_bones(...)（旧面那条路，票 08 收口时整体迁到算子面）。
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


# ============================ 八、文档里那段示例：原样喂给 py，跑给文档自己看 ============================


def rendered_api_doc():
    """包内那份 Python API 文档的文本：同一个出口（`--api-json`）+ 同一份渲染器（打包那一趟用的）。"""
    proc = subprocess.run([CLI, "--api-json"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          cwd=ROOT)
    if proc.returncode != 0:
        raise AssertionError("--api-json answered rc=%s: %s"
                             % (proc.returncode, fold(as_text(proc.stderr))))
    return api_doc.api_doc_text(json.loads(proc.stdout.decode("utf-8")))


class TheDocumentedExampleReallyRunsTest(unittest.TestCase):
    """文档里那段示例**原样**（不改一个字、不拼不接）喂给 `py` 能跑通，而且真的跑在这个会话上。

    为什么：那段脚本是 agent 看到的第一份东西，所以它不许只是"看起来对" —— 判据把它从**文档本身**
    读出来（`## The module` 那一节下第一个围栏块），逐字喂给包装程序，跑给文档自己看。散文
    （"每个脚本以 import mmdm 开头"）与示例（那两行里就有 import mmdm）**分开判**：说了与照做了
    是两件事。这一族复用那台离屏窗口，不新起窗口。
    """

    @classmethod
    def setUpClass(cls):
        cls.doc = rendered_api_doc()
        cls.example = api_doc.api_doc_module_example(cls.doc)
        cls.data = data_dir("doc-example", _OFFSCREEN.port)
        #   这一族判的是"那段示例真的跑在这个会话上"，所以先把会话开起来（new_project + open_model，
        #   与别的类同一套做法）—— 本类按字母序排在最前，不能假定窗口里已经有会话。
        for argv in (act("new_project"), act("open_model", path=MODEL), act("open_motion", path=MOTION)):
            proc = run_mcp(argv, cls.data)
            if proc.returncode != 0:
                raise AssertionError("%s did not run (rc=%s): %s"
                                     % (argv, proc.returncode, fold(as_text(proc.stdout))))

    def example_lines(self):
        """文档里那段示例的每一行（原样、行序原样）。拿不到就是这一族没得判。"""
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
        """那一节里**散文**那几行（示例那个围栏块与表格行都不算）。"""
        fenced = [api_doc.API_DOC_CODE_FENCE_LANG, api_doc.API_DOC_CODE_FENCE] + self.example_lines()
        prose = [line for line in self.module_group()
                 if line.strip() and not line.startswith("|") and line not in fenced]
        return " ".join(prose)

    def session_call(self, name, **params):
        """会话上一条动作（经 py 送出去的那一段手写代码）—— 从前这里走的是 session 那条动词。"""
        return mcp_call(self, act(name, **params), self.data)

    def test_the_example_is_a_fenced_block_under_the_module_heading(self):
        #   正控：那一节在、围栏块在、而且读出来就是**两行脚本**（下面那条判据喂进去的就是这几行）。
        lines = self.example_lines()
        self.assertEqual(len(lines), 2,
                         "the documented example is not the two-line script it says it is: %r" % (lines,))
        self.assertTrue(lines[0].startswith("import "),
                        "the first line of that example does not import anything: %r" % (lines[0],))

    def test_the_prose_says_every_script_starts_with_import_mmdm(self):
        #   散文那一句：说了"每个脚本以 import mmdm 开头"这层意思（判的是意思，不判措辞逐字）。
        prose = self.module_prose()
        self.assertIn("import mmdm", prose,
                      "the prose of %r does not mention the import line: %s"
                      % (api_doc.API_DOC_ENTRIES_HEADING, fold(prose)))
        self.assertIn("starts", prose.lower(),
                      "the prose mentions the import line but does not say a script starts with it: %s"
                      % fold(prose))

    def test_the_example_itself_imports_mmdm(self):
        #   与上一条**分开判**：散文说了、示例也照做，才是两件事都成立。
        lines = self.example_lines()
        self.assertIn("import mmdm", lines,
                      "the documented example does not start with the import line it is told to use: %r"
                      % (lines,))

    def test_that_very_example_runs_on_the_live_session(self):
        #   「原样」是字面意思：喂进去的就是那两行（末尾补一个换行 —— 那是脚本文件的常规收尾）。
        code = chr(10).join(self.example_lines()) + chr(10)
        before = state_of(self.session_call("state")).get("frame")
        #   把会话停在一个**不是刚才那个**的帧上：于是"示例打印的那个数"与"这个会话此刻的读数"对得上
        #   才有分辨力（印一个常数也过得了的判据不叫判据）。判完还回原处。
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
        #   「不新开第二份说明」：那一句就住在包装程序自己那份用法里（与文档那一句同一个意思）。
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
