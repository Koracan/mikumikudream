#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 本模块**不起窗口进程**（票 08 把它那一族判据开在**没有窗口的宿主**上：`mmdm --session start` 起的
#   mmdm.exe，它不链 Qt），所以它在 tests/run_all_collect.py 的 WINDOW_COLD_START_BUDGETS 里**没有**一行
#   —— 迁移的理由逐条写在那个文件里那张判据宿主分布表上（WINDOWLESS_HOST_MODULES）。
"""mcp 那个包装程序（票 07）：两个 shim、自己找路、透明、没有活窗口就点名拒绝。

判的是**行为与集合**，不判措辞。四条纪律各对应一组判据：

* **放进 PATH 就能用**：bash 与 ps1 两个 shim，PATH 上只有它们那个文件夹（加上操作系统自己那几个目录
  与跑判据这件事自己要的那个 shell），没有 Qt、没有 Python、没有 mise、没有任何 MMDM_* ⇒ 照样回答；
  而包里**没有** .cmd（cmd 的代码页问题在 Windows 上真实存在）。
* **自己找路**：包根 = shim 文件夹的上一级；数据根**问那个非 Qt 的 exe**（mmdm.exe --data-dir）。
  判据里的那个包**没有窗口程序**（也没有 Qt），所以「找得到路」不可能靠惊动窗口程序做到；找不到时是
  **点名拒绝**，并且把它试过的**每一个**位置列出来（每一样只有一个位置 —— 没有路径候选表）。
* **透明**：同一个请求分别经包装程序与裸 socket 客户端发出去，响应**逐字节相同**、退出码相同。
  真宿主那一半用一台**记录用的中转**证明「包装程序的 stdout == 端口真的吐出来的那串字节」：真端口两次
  请求之间有几个会变的读数（duration_ms / event_polls / served），所以「发两次比字节」不可判。
* **没有活窗口**：点名拒绝、rc=2、stdout 一个字节都不写（**不许**退到一个无头会话去做 —— 那会是一个
  看起来成功的读数）。list / help 在没有活窗口时照样工作，而且**一个连接都不发**：判据拿一台站在端口
  文件那一格上的假端口数连接数。
* **请求以 NUL 结尾就够，客户端不半关**（ADR-0034）：客户端发完「紧凑 JSON + NUL」之后**不半关** ——
  半关之后的空闲连接会被环境在 120.0 s 拆掉，于是一条要等两分钟以上的请求把答案丢在传输里。判据两半
  都可判（票 08 把"先看一会儿"那个观测窗拿掉了）：①一台**只收不答**的假服务端等两个可判事件（请求
  收全 / 对端把连接关掉），读的是"那条请求整个到了、NUL 之后没有别的字节"；②客户端那一侧读**源码**
  里有没有 shutdown(...)（一个系统调用的有没有在这条判据里判不出来，而"看一眼"的窗在忙的时候会
  假绿 —— 与紧邻的那条「没有人为读超时」同一条理由）。

七组判据 = 七个类：自己找路 / 两个 shim / 没有活窗口 / 逐字节透明 / 真宿主 / 不设人为读超时 /
请求以 NUL 结尾（不半关）。

这一版（票 08）里那一台真宿主**没有窗口**：`mmdm --session start` 起的后台宿主，它一条窗口冷启都不占
（这个包装程序是**端口**的客户，判的是客户端那一面 —— 它要的两条读数，端口状态与点名跑一条算子，
一台没有界面层的宿主都答得出来，所以这一族判据搬到这里之后口径一个字不改）。
"""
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

from test_133_the_first_windowless_host import (        # noqa: E402 —— 起/问/收那条缝只有那一份
    a_running_host, environment as host_environment)
import portable_common as common                       # noqa: E402 —— 净化环境（唯一一份）
import python_embed                                    # noqa: E402 —— 包内布局（唯一一份）

import tmp_root

TMP = tmp_root.tmp_dir("t97-mcp-skeleton")
STAGE = os.path.join(TMP, "package")
#: 操作系统自己那几个目录（净化环境里剩下的就是它们）。判据**不给**这个包装程序任何别的东西。
SYSTEM_PATH = r"C:\Windows\system32;C:\Windows"
PS_HOME = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                       "System32", "WindowsPowerShell", "v1.0")
BASH = shutil.which("bash")
POWERSHELL = shutil.which("powershell")
#: 包装程序那一份的三个文件（包里就是这三个；**没有** .cmd）。
SHIM_FILES = ("mmdm-mcp", "mmdm-mcp.ps1", "mmdm-mcp.py")
PORT_FILE_NAME = "control-port.json"
#: 判据自己造端口文件时写的协议版本：**故意**不是产品那个字符串 —— 包装程序不认版本，只把响应送出去。
DECOY_PROTOCOL = "mmdm.control/999"
#: 一个没人听的端口（连上去必然被拒）。
LOSING_PORT = 1
#: 协议的分隔符：请求以它结尾，答案也以它结尾（它不算答案本体）。
NUL = bytes([0])
#: 那台真客户端（包装程序）那一份源码：客户端形状那一位读的就是它（理由见 half_close_calls）。
WRAPPER = os.path.join(ROOT, "mcp", "mmdm-mcp.py")

_ARCHIVE = None


def setUpModule():
    if os.path.isdir(TMP):
        shutil.rmtree(TMP)
    os.makedirs(TMP)
    global _ARCHIVE
    _ARCHIVE = python_embed.require()      # 本机没有那份归档 ⇒ 响亮 skip（原因 + 全部候选 + 取回命令）
    build_package(STAGE)


def build_package(where, with_exe=True, with_python=True):
    """一个**真的包布局**：<where>/mmdm.exe + <where>/python/ + <where>/mcp/。

    **没有窗口程序，也没有 Qt**：于是这几组判据里「找得到路」这件事不可能是靠惊动窗口程序做到的。
    解释器那一层用 tools/python_embed.stage_runtime()（包内布局的**唯一**一份实现）：python3XX.dll 去
    包根（ADR-0013），其余进 python/ —— 与包里那份解释器是同一份东西。
    """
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
    """那份响应 -> dict。结尾那个 NUL 是协议的分隔符，不算响应本体。"""
    return json.loads(as_text(body).rstrip("\x00"))


def normalized_path(text):
    """路径比大小写与分隔符都不算：Windows 上这两样都不是内容，而 bash shim 报的是 msys 那一套写法
    （/d/...）—— 那是同一个位置，不是另一个候选。"""
    shown = str(text).replace("\\", "/")
    if shown.startswith("/") and len(shown) > 2 and shown[2] == "/":
        shown = shown[1] + ":" + shown[2:]
    return os.path.normcase(shown).rstrip("/")


# ============================ 跑那个包装程序：两条 shim 各两条路 ============================


def shim_env(package, data_dir=None, extra_path=()):
    """净化环境（Qt / Python / mise / 一切 MMDM_* 都不在）+ PATH 上**只有那个 shim 的文件夹**。

    extra_path 只放跑判据这件事**自己**要的东西（bash 那个 shebang 要它自己那个 bin 目录）——
    它不是这个包装程序要的配置。
    """
    env = common.purified_env()
    env["PATH"] = os.pathsep.join([os.path.join(package, "mcp")] + list(extra_path) + [SYSTEM_PATH])
    if data_dir:
        env["MMDM_DATA_DIR"] = data_dir
    return env


def ps_command_env(package, data_dir=None):
    """-Command 那条路要的环境：除了 PATH 之外**不动**机器本来的环境。

    实测：Windows PowerShell 5.1 的 -Command 在一个剥得只剩 KEEP_ENV 那几个变量的环境里**起不来**
    （"Loading managed Windows PowerShell failed with error 8009001d"），而 -File 起得来。
    所以「那个文件夹在 PATH 上时命令找得到」这条走 -Command + 一台普通机器的环境，而 PATH 里仍然只有
    那个文件夹与操作系统自己那几个目录（Qt / Python / mise 都不在）。
    """
    env = dict((name, value) for name, value in os.environ.items() if not name.startswith("MMDM_"))
    env["PATH"] = os.pathsep.join([os.path.join(package, "mcp"), PS_HOME, SYSTEM_PATH])
    if data_dir:
        env["MMDM_DATA_DIR"] = data_dir
    return env


def run_bash_shim(package, argv, data_dir=None, stdin=None, by_name=False):
    """bash shim。by_name=True 时**只有那个文件夹在 PATH 上**（让 shell 自己把 mmdm-mcp 找出来）。"""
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
    """ps1 shim：-File（退出码就是脚本里那个 exit N）或 by_name 走 -Command（PATH 查找那一条）。

    两条路的差别（实测）：-Command 拿到的是 PowerShell 自己的 0/1，-File 才把脚本里 exit N 的那个 N
    原样传出来 —— 所以**退出码**那几条判据只走 -File，-Command 只用来判「那个文件夹在 PATH 上时命令
    找得到」。
    """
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


# ============================ 判据自己造的端口：假端口 / 记录用的中转 / 端口文件那一格 ============================


def raw_request(port, payload):
    """既有那个裸 socket 客户端的形状（tests/test_92_control_port.py 的 Port.ask_raw 逐条相同）：
    连上、发 payload + NUL、**不半关**、读到 EOF。请求的结束靠那个 NUL（ADR-0034，形状的唯一住处
    是包内那份控制端口文档）。"""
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
    """在一台假端口那一侧读到那条请求结尾的那个 NUL 为止（含那个 NUL）。

    **不许**把"读到 EOF"当作请求读完了：请求的结束靠那个 NUL 字节，不靠对端把写的那一半关掉
    （ADR-0034）。客户端是"发完 NUL 就等答案"的，所以读到 EOF 的假端口读不到东西、也不可能靠"等一个
    读超时"往下走（票 05 之后这里没有超时）：它会把整条判据挂住，而那种结局由 runner 那道停滞检测
    记**整块未判定**。没等到 NUL 就先 EOF 了也把已经读到的交出去 —— 那是另一种坏法，由调用方看拿到了
    什么来点名。
    """
    request = b""
    while NUL not in request:
        chunk = conn.recv(65536)
        if not chunk:
            break
        request += chunk
    return request


class StubPort(object):
    """站在端口文件那一格上的一台假端口：判据由此把**发出去**与**收回来**的字节都拿在手里。

    answer：固定的一串字节（逐字节透明与四个退出码都靠它：同一个请求经两条路必然得到同一串）。
    relay ：把收到的字节原样转给一个**真**端口，再把真端口吐回来的那串原样送回去（两份都记下来）。
    hold  ：收全请求之后**按住不答**，直到判据叫它 release()（「不设人为读超时」靠它）。

    票 06：原来这里是 delay=<秒> 加一次 time.sleep —— 那一段是"这一跑等多久"的镜像。现在两个
    可判事件：received（那条请求真的收全了）与 release()（判据放行）；判据等的是这两件事。
    """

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
        #   票 06：这一条 socket 上原来有一个 0.5 s 的超时（好让这一条线程偶尔看一眼 _stop）。
        #   现在不设界：叫醒它靠 close() 里连自己那一下（一个事件），不是"过一会儿再看一眼"。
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
            #   读到那条请求结尾的 NUL 为止（read_request）：请求的结束靠那个字节，不靠对端把写的
            #   那一半关掉（ADR-0034）。这一条 socket 上不设界（票 06）。
            request = read_request(conn)
            self.received.set()
            if self.hold:
                self._release.wait()          # 判据放行之前不答：等一个事件，本身不设界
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
    """把一串字节原样送到 target，把它吐回来的**全部**字节收完（一次调用 = 一条连接）。

    形状与客户端那一侧相同：转发的那串字节已经带着结尾那个 NUL（假端口收到什么就转发什么），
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


def write_port_file(data_dir, port, pid="1", address="127.0.0.1", protocol=DECOY_PROTOCOL):
    """在 <data dir>/config/control-port.json 放一格端口文件（判据自己造的那个形状）。"""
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
    """一份**固定**的响应字节：字段集合与产品无关（判据自己造的），里面塞着 CRLF / TAB / 非 ASCII /
    引号 / 花括号 / 反斜杠 —— 换个编码、换个包装、补一个换行都会当场红。结尾是那个 NUL 分隔符。

    那一格正文用 json.dumps 转义（非 ASCII 原样留着）：响应本身必须是**合法** JSON，
    否则它判的就是「包装程序读不懂」，而不是「它改没改字节」。
    """
    text = "line - one\r\nline two\ttab é 棒 \"quoted\" {braces} back\\slash"
    escaped = json.dumps(text, ensure_ascii=False)[1:-1]
    body = ('{"protocol":"%s","op":"status","ok":true,"exit_code":%d,"text":"%s"}'
            % (protocol, exit_code, escaped))
    return body.encode("utf-8") + b"\x00"


def tried_locations(text):
    """拒绝那一句里的 tried 表（**每个**试过的位置；没有那一节 => None）。"""
    marker = "(tried: "
    start = text.find(marker)
    if start < 0:
        return None
    end = text.find(")", start)
    if end < 0:
        return None
    return [item.strip() for item in text[start + len(marker):end].split(",")]


# ============================ 一、自己找路（包根 / 数据根 / 点名拒绝） ============================


class TheWrapperFindsItsOwnWayTest(unittest.TestCase):
    """包根 = shim 的上一级；数据根问那个非 Qt 的 exe —— 全程没有窗口程序可惊动（包里根本没有它）。"""

    @classmethod
    def setUpClass(cls):
        cls.package = STAGE

    def test_the_package_root_is_the_shims_parent_and_the_export_says_so(self):
        #   包装程序不再造第二份路径：它读那个 exe 的机器可读出口，而出口里写着**它自己**的路径。
        proc = run_bash_shim(self.package, ["list"])
        self.assertEqual(proc.returncode, 0, "the wrapper refused to list: %s" % fold(as_text(proc.stderr)))
        document = parse_json(proc.stdout)
        self.assertEqual(document.get("source"), os.path.join(self.package, "mmdm.exe") + " --api-json",
                         "the export the wrapper read is not the one inside this package: %r"
                         % document.get("source"))
        self.assertTrue(document.get("operators"),
                        "the operator list came back empty: %s" % fold(as_text(proc.stdout)))

    def test_the_data_root_is_asked_of_the_non_qt_exe_not_invented(self):
        #   **两读对账**：包装程序（拒绝那一句里点名的那一格）与判据自己跑那个 exe 拿到的 config 目录
        #   必须是同一个 —— 它不是猜出来的，是问出来的。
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
        #   这几组判据跑的那个包里**一个窗口程序都没有**（也没有 Qt）：所以上面那两条「找得到路」
        #   不可能是靠惊动窗口程序做到的。反过来，拒绝那一句里也从不点名窗口程序。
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
        #   最后这一条把它变成结构上成立的：包装程序与两个 shim 的源码里**根本不出现**窗口程序的名字
        #   ⇒ 「找路绝不惊动窗口程序」不是靠纪律，是这条路根本不存在。
        for name in SHIM_FILES:
            with open(os.path.join(ROOT, "mcp", name), encoding="utf-8") as handle:
                source = handle.read()
            for window in ("mmdm_gui", "MikuMikuDream"):
                self.assertNotIn(window, source, "%s names the window program (%s): there is a road to waking "
                                 "it after all" % (name, window))

    def test_a_missing_piece_is_a_named_refusal_listing_every_location_it_tried(self):
        #   每一样**只有一个**位置（没有路径候选表）：所以「点名的那个 exe 不在」这句话必须给出那**一个**
        #   位置，而不是一串猜过的路径。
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


# ============================ 二、两个 shim：放进 PATH 就能用；没有 .cmd ============================


class BothShimsWorkOnPathAloneTest(unittest.TestCase):
    """bash 与 ps1 两个 shim：PATH 上只有它们那个文件夹（加操作系统自己的目录、加跑 bash 要的 shell）。"""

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
        #   两个 shim 走的是同一条路、同一个出口：同一句话应当逐字节相同（source 那一格也相同）。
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


# ============================ 三、没有活窗口：点名拒绝；list / help 一个连接都不发 ============================


class NoLiveWindowTest(unittest.TestCase):
    """没有活窗口时是**点名拒绝**（rc=2、stdout 一个字节都不写），绝不退到一个无头会话去做。"""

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
        #   这句点的就是**成因一** —— 没有人在发布控制端口（而不是"端口收不下"，那是另一句里的另一半，
        #   见下面那条判据）。
        self.assertIn("no live host is publishing a control port", text, fold(text))
        self.assertIn(normalized_path(os.path.join(self.data, "config", PORT_FILE_NAME)),
                      normalized_path(text),
                      "the refusal has to name the port file it looked for: %s" % fold(text))
        #   无头会话会自己开一个端口、也就写下一格端口文件：拒绝之后那一格必须是**没有**的。
        self.assertFalse(os.path.isfile(os.path.join(self.data, "config", PORT_FILE_NAME)),
                         "a port file appeared while refusing => something started a headless session: %s"
                         % sorted(os.listdir(os.path.join(self.data, "config"))))

    def test_a_port_file_that_points_at_nobody_refuses_by_name(self):
        #   连不上也要说得出「那个窗口是谁」：pid 那一格是拒绝之后唯一还留着的凭据（用户说「不是这个
        #   窗口」时拿的就是它）。
        write_port_file(self.data, LOSING_PORT, pid="424242")
        proc = run_bash_shim(STAGE, ["status"], data_dir=self.data)
        self.assertEqual(proc.returncode, 2, fold(as_text(proc.stderr)))
        self.assertEqual(proc.stdout, b"", "a refusal wrote a reading to stdout: %r" % proc.stdout)
        text = as_text(proc.stderr)
        self.assertIn("127.0.0.1:%d" % LOSING_PORT, text,
                      "the refusal has to name the address it tried: %s" % fold(text))
        self.assertIn("424242", text, "the refusal does not say which window that port file belonged to: %s"
                      % fold(text))
        #   票 06（包装程序这一半）：连不上有**两种成因**，这一句必须两种都说 —— 指着一位没人监听
        #   的端口时两种都还在可能里（没人发行过它 / 端口这一刻收不下），不许吞成一句"什么都没有"。
        self.assertIn("no live host", text,
                      "the refusal does not name the first cause (no live host is publishing it): %s"
                      % fold(text))
        self.assertIn("cannot take this connection", text,
                      "the refusal does not name the second cause (the port cannot take this connection"
                      " right now): %s" % fold(text))
        #   操作系统自己的那几句也还在（成因二那一半的现场证据：是"它拒绝了"还是"超时了"）。
        try:
            socket.create_connection(("127.0.0.1", LOSING_PORT))
            self.fail("something is listening on 127.0.0.1:%d => this criterion cannot be judged"
                      % LOSING_PORT)
        except OSError as exc:
            marker = str(exc).split("]")[0] + "]"
        self.assertIn(marker, text,
                      "the refusal dropped the operating system's own words (%r): %s" % (marker, fold(text)))

    def test_one_call_connects_once_and_never_retries(self):
        #   票 06（包装程序这一半）：**不新增任何重试** —— 一次调用只连一次。两半合起来判：
        #
        #   * 行为那一半：一次调用打到假端口上的**连接数** == 1（一个连接 = 一条请求）；
        #   * 源码那一半：模块里只有**一个** connect，而且它不在任何循环里（重试的写法就是把它放进
        #     循环）。为什么非读源码不可：连**失败**那条路上"试了几次"从监听那一侧数不到 ——
        #     没人监听的端口不计数，而"队列满"那个构造在这台机器上不是拒绝、是把 connect 挂着
        #     （真信号造不出一个便宜且确定的失败计数，见票 06 的 Comments）。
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
        #   判据拿一台站在端口文件那一格上的**假端口**数连接数：哪一条命令发过请求，这里就看得见。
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
        #   【票 08 重锚】从前 state 这个名字**两族里都有**（它既是那一条会话命令、又是一条算子），
        #   所以这里逐族对账。那一族整族删掉了 ⇒ 今天只剩算子面这一族，而 help 那一份读数里
        #   "session" 这个 kind **必须没有**（删掉的那条动词在这里也要判缺席）；出口由**同一个**
        #   exe 自己答（这里另跑一次 --api-json 就是那一份的出处）。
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
        #   那条被删掉的动词本身：rc=3「没有这一条」（它在动词表里的名字也不该再有人答）。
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
        #   两读对账：--all 报的必须**正好**是机器可读出口里声明的那些，默认那一份正好是其中 visible
        #   的那些（而且「有藏起来的」这件事本身要先成立，否则这两种读法分不出来）。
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


# ============================ 四、透明：逐字节、四个退出码 ============================


class TheResponseComesBackByteForByteTest(unittest.TestCase):
    """同一个请求经包装程序与经裸 socket 客户端：响应逐字节相同、退出码相同。"""

    def setUp(self):
        self.data = os.path.join(TMP, "transparent", self._testMethodName)
        if os.path.isdir(self.data):
            shutil.rmtree(self.data)
        os.makedirs(self.data)

    def test_the_four_exit_codes_come_back_as_the_judgement_and_the_bytes_are_untouched(self):
        #   请求走 stdin（--）：JSON 里那一串双引号**不能**走命令行 —— 实测两条路都会把它吃掉
        #   （Python 起 bash.exe 时 msys 把 {"op":"status"} 解析成空串；PowerShell 的 -File 把引号剥掉）。
        #   从 stdin 进去的字节一路原样，正好也是这条判据要的形状。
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
        #   响应里那个版本字符串是判据自己编的（不是产品那个）：包装程序不认识它、也不改它。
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
            #   请求从 stdin 进去用的是 --:PowerShell 自己的参数解析不接受一个光秃秃的 -
            proc = run_ps_shim(STAGE, ["request", "--"], data_dir=self.data, stdin=b'{"op":"status"}')
        self.assertEqual(proc.returncode, 1, "the ps1 shim did not hand the response's judgement out: %s"
                         % fold(as_text(proc.stderr)))
        self.assertEqual(proc.stdout, answer[:-1],
                         "the ps1 shim did not pass the response through byte for byte:\n  got      %r\n"
                         "  expected %r" % (proc.stdout, answer[:-1]))


# ============================ 五、真宿主：一次冷启，成交与拒绝各判一次 ============================


class HostWithNoWindow(object):
    """一台**没有窗口**的宿主交出来的那个端口：`mmdm --session start` 起的后台宿主。

    起 / 问 / 收那条缝只有一份实现（tests/test_133_the_first_windowless_host.py），这里**用它**，
    不另造一套。面与 tests/test_92_control_port.py 的 `Port` 逐条对上（port / data / port_file /
    proc.pid / ask_raw / close），换掉的只有**起谁**：那一条路上一个 Qt 进程都不起。判据读的所有
    读数都是这个端口答的（端口状态、裸 socket 那一份、点名一条算子被拒的那一封），所以口径一字未改。
    """

    def __init__(self, label):
        self.data = os.path.join(TMP, label, "data")
        if os.path.isdir(self.data):
            shutil.rmtree(self.data)
        os.makedirs(self.data)
        self._context = a_running_host(env=host_environment(MMDM_DATA_DIR=self.data))
        self.host = self._context.__enter__()
        self.port = self.host.port
        self.proc = self.host            # `.pid` 那一格与真窗口那一条同形（那一份端口文件写的就是它）
        #   宿主没有终端：它的 stdout 是父子之间那根管子，所以这里没有窗口那一跑的可读行。
        self.lines = []

    @property
    def port_file(self):
        """便携数据根里那份端口文件（两台宿主写的是同一份、同一个形状）。"""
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
    """真宿主那一半：本模块**唯一**一次宿主冷启 —— 一台没有窗口的宿主（一个 Qt 进程都不起）。"""

    @classmethod
    def setUpClass(cls):
        cls.port = HostWithNoWindow("mcp-t97")     # `--session start`：端口号由那台宿主自己报出来
        if cls.port.port is None:
            raise AssertionError("the host did not report a control port: %s"
                                 % fold("\n".join(cls.port.lines)))
        cls.data = os.path.join(TMP, "real-host", "data")
        published = cls.port.port_file
        if published is None:
            raise AssertionError("the host published no %s in %s" % (PORT_FILE_NAME, cls.port.data))
        #   判据站在中间：包装程序连的是它，它把同一串字节转给真端口，再把真端口吐回来的那串记下来。
        cls.relay = StubPort(relay_to=("127.0.0.1", cls.port.port))
        write_port_file(cls.data, cls.relay.port, pid=published.get("pid", ""),
                        address=published.get("address", "127.0.0.1"), protocol=published.get("protocol", ""))

    @classmethod
    def tearDownClass(cls):
        cls.relay.close()
        cls.port.close()

    def test_status_stdout_is_exactly_what_the_real_port_published(self):
        #   中转是**整个类共用**的（一次冷启那一笔预算），所以每条用例数的是自己那一趟。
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
        #   pid 只住在端口文件里（响应那一份没有它），而它是用户说「不是这一台」时唯一的凭据：
        #   stdout 必须是端口那一串字节（一个字节不动），于是它走 stderr。
        self.assertIn("pid=%d" % self.port.proc.pid, as_text(proc.stderr),
                      "status does not report the pid of the host it talks to (that host is %d): %s"
                      % (self.port.proc.pid, fold(as_text(proc.stderr))))

    def test_the_raw_socket_client_gets_the_same_judgement(self):
        #   真端口两次请求之间有几个会变的读数（duration_ms / event_polls / served），所以「发两次比字节」
        #   不可判；可比的是判定与那几格稳定的值（**不**断言字段集合：那张表不是这一份该管的东西）。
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


# ============================ 六、不设人为读超时 ============================


class NoArtificialReadTimeoutTest(unittest.TestCase):
    """真正的出口是 kill，不是超时：等到答案为止。"""

    def setUp(self):
        self.data = os.path.join(TMP, "no-timeout", self._testMethodName)
        if os.path.isdir(self.data):
            shutil.rmtree(self.data)
        os.makedirs(self.data)

    def test_the_wrapper_waits_for_an_answer_that_is_not_there_yet(self):
        #   票 06：这一条原来睡 4 s 再判"至少等了 3.5 s"。两处都换成了**事件**（判据不掐表、也不睡）：
        #   ①那条请求真的收全了（stub.received）；②这一刻包装程序**还在等**（它没有自己造一个读超时
        #   走出来）；③判据放行之后，那一串字节逐字节回来。它把两种结局分开：包装程序等到答案 /
        #   它自己那条读超时先到（那时上面那条 caller.is_alive() 立刻红，点名的就是这件事）。
        answer = fixed_answer(0)
        with StubPort(answer=answer, hold=True) as stub:
            write_port_file(self.data, stub.port)
            result = {}

            def call_it():
                result["proc"] = run_bash_shim(STAGE, ["request", "--"], data_dir=self.data,
                                               stdin=b'{"op":"status"}')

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

    def test_no_timeout_is_set_on_the_socket_at_all(self):
        #   行为那一条判得到「至少等了 4 秒」；「根本**没有**上限」这一条只能读源码：一个正数超时
        #   （参照物那个 600s 默认值就是这一类）不可能在几十秒的判据里被行为判出来。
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


# ============================ 七、请求以 NUL 结尾就够：客户端不半关（ADR-0034） ============================


def half_close_calls(source):
    """源码里"把写的那一半关掉"这件事（shutdown(...)）出现在哪几行 -> [行号]。

    票 08：客户端有没有半关在线的另一侧**只**表现成一个 FIN，而请求字节与 FIN 在同一条流上 ——
    "在写答案之前看一眼"能不能看到它，取决于这台机器当时把那个 FIN 送到了没有（忙的时候看不到 ⇒
    半关的客户端也被判绿：那正是原来那个 OBSERVE_SECONDS 观测窗的形状）。一个系统调用的**有没有**
    不可能在这条判据里被行为判出来，所以这一位读客户端自己的源码 —— 与紧邻的那条「没有人为读超时」
    同一条理由、同一个读法（那条也读 tests 之外的源码：mcp/mmdm-mcp.py）。
    """
    tree = ast.parse(source)
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "attr", None) == "shutdown":
            found.append(getattr(node, "lineno", -1))
    return sorted(found)


class LateAnsweringPort(object):
    """一台只收不答（直到请求收全）的假服务端：把那条请求收下来，再把答案写出去。

    形状（票 08 把那个"先看一会儿"的观测窗整个拿掉）：
      ① 读到那条请求结尾的 NUL（请求的结束就是那个字节，ADR-0034）—— 一个可判事件；
      ② 把答案写出去、**回完即关**（与真端口同形）；
      ③ **阻塞**到对端把这条连接关掉（一个可判事件，不设界、不看钟）。
    读数：收到的那条请求、NUL 之后还收到的那串字节（应当为空）、以及那两件事各到没到。
    "客户端有没有半关"**不**在这一层的读数里（理由见 half_close_calls）。
    """

    def __init__(self, answer):
        self.answer = answer
        self.requests = []              # 每条连接收到的请求字节（含结尾那个 NUL）
        self.after_nul = []             # NUL 之后还收到的那串字节（不该有）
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
        """关掉那个听着的 socket；服务那一条线程是守护线程（它等的那两件事由对端给出）。"""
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
            conn.shutdown(socket.SHUT_WR)          # 回完即关（对端读到 EOF 就把答案收完了）
            while True:                            # ③ 阻塞到对端把这条连接关掉（不设界、不看钟）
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
    """客户端**不半关**：一次请求的结束靠那个 NUL 字节（ADR-0034）。

    一条请求的结束方式今天有两个：那个 NUL 字节，或者对端关掉写的那一半（半关）。第二条那一种会把
    这条连接送进「半关 + 空闲」状态，而环境在 120.0 s 把它拆掉 —— 于是一条要等两分钟以上的请求丢
    答案（端口照跑到底、把答案写进一条没人读的连接）。这一组判的就是那个开关，两半都可判（票 08 把
    原来那个"先看一会儿、看那段里有没有 EOF"的观测窗拿掉了）：

    * 假服务端那一侧：那条请求**收全了就答**（请求的结束就是那个 NUL），而它写的答案**原样**回到
      包装程序的 stdout —— 于是它不可能靠"客户端干脆不发请求"或"答案根本没写出去"变绿；
    * 客户端那一侧：**源码里没有**任何 shutdown(...)（一个系统调用的有没有只能读源码，与紧邻的那条
      「没有人为读超时」同一条理由）；反证是把一次 shutdown(SHUT_WR) 注入回去，同一个读法必须点名。

    这个类**不起窗口**（本模块那一笔 WINDOW-MODULE 预算只属于既有的真窗口那一组）。
    """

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
            #   等那台假服务端那一侧也读到"对端把这条连接关掉了"（一个可判事件，不设界）：那些读数
            #   到这里才是最终的（两份读一次写成，值不会再变）。
            cls.stub.peer_closed.wait()
        finally:
            cls.stub.close()

    def reading(self, table, what):
        """那台假服务端的某一列读数（一条连接一行）；没有那一条读数就用**具名失败**点名。"""
        self.assertEqual(len(table), 1,
                         "the fake server did not see exactly one connection, so %s cannot be read: %r "
                         "(the wrapper exited %r and said: %s)"
                         % (what, table, self.proc.returncode, fold(as_text(self.proc.stderr))))
        return table[0]

    def test_the_fake_server_really_saw_this_request_before_it_answered(self):
        #   控制组：这条判据转绿的前提是那台假服务端真的收全了**这一条**请求、而那条请求真的以那个
        #   NUL 结尾（不然"请求整个到了"是一句空话：客户端什么都不发也读不到别的）。答案那一条由下面
        #   的 test_the_answer_came_back_to_the_wrapper_byte_for_byte 判。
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
        #   反证（仪器那一半）：把一次 shutdown(SHUT_WR) 注入回那一份文本 ⇒ 同一个读法必须点名它，
        #   否则上面那条"没有"是一句空话（一台永远只会说"没有"的仪器判不了任何东西）。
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
