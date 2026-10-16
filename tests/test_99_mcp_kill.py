#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程（一次：窗口线程真的被一段不合作的脚本卡住的那一段），所以它在
#   tests/run_all_collect.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算：那次冷启数是 worker 数出来的
#   （数在 subprocess.Popen 那条缝上），不是按耗时估的。
"""mcp 的 kill：一条命令把卡住的那条活杀掉，而回答**点名**它杀掉了什么。

判的是**行为与集合**，不判措辞。这一份判在**包装程序那条缝**上 —— 包装程序在这一条上**不加逻辑**
（stdout 就是端口那一串字节、退出码就是响应里的 exit_code），所以判的是两件事：

* **形状**：`mmdm-mcp kill` 发出去的就是一格 `{"op":"kill"}`（不带参数；多给的参数是**这条动词
  自己的**具名拒绝，rc=2，一个连接都不发）；端口给的答案与退出码原样送回来 —— 票 07 的透明性形状：
  固定响应的**假端口**上逐字节比，**真端口**上站在一台记录用的中转中间比。
* **它真的办到了**：窗口线程被一段不合作的纯 Python 死循环**真的**卡住时（标记文件出现 = 窗口线程
  已经在里面了），这条命令照样送达、在 5 秒内答得回来，回答里那一块**点名**了它杀掉的那条请求
  （哪条、谁的、跑了多久）；被打断的那段脚本带着 traceback 结束；窗口随后**又响应**。
* **没在跑时不许静默成功**：退出码 1（跑了，判定否），回答里那一格杀掉了什么是 null、正文把这句话
  说清楚，而且退出码不是 0。
* **与「现在是什么」配合（票 04 重锚）**：status 是**控制类**请求 —— 它由端口线程当场答出，所以
  一条真的在飞的活**不挡**它：它当场答，并在 control.running 里**点名**此刻在跑的那一条（哪条请求、
  谁的、跑了多久 —— 与 kill 那一格同形、读的是同一处事实）。窗口线程被死循环卡住时它照样在阈值内
  答出，点的就是那段死循环。杀完之后它说得出端口静下来了（running 为 null、在飞的活为零、队列空了），
  而杀之前排着的那条**普通**请求各拿到一句具名拒绝。调用方**不需要先知道**是哪一条在跑：串行队列
  至多一条在跑，而点名那件事由端口写、不由这一份写。
* **会话读数不在这条路上**：status 的答案里没有 state / window / log / outputs / traceback（会话读数
  改由一条点名读数 state 提供，那是另一条缝上的事）。这里要读窗口自己的读数（例如
  window.event_polls）时，走一条 **widgets** 请求 —— 那是窗口线程答的普通答案。

harness：包形状的一棵树（`<TMP>/package/mmdm.exe` + `mcp/`）—— 包装程序自己找路（包根 = 它上一级）
靠的就是它；判据用**跑这一套判据的那个 CPython** 起 `mmdm-mcp.py`（包装程序只用标准库），数据根用
`$MMDM_DATA_DIR` 指到判据自己造的那一格端口文件。包内那份钉死的解释器与两个 shim 由票 07 的判据管。
"""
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

#   票 06：那几条前提（"它真的在飞"、"队伍排起来了"）读的是**产品自报**的那几格，所以这里用
#   control_port_support 那三样（与 test_92_kill 同一条口径）。
from control_port_support import (  # noqa: E402
    queue_facts,
    the_ports_own_status,
    wait_for_a_reading,
)
from test_92_control_port import Port             # noqa: E402 —— 既有那个裸 socket 客户端（真窗口）
from test_92_control_port import control_class_problems   # noqa: E402 —— 控制类那一封信封的判定
from test_92_control_port import running_problems         # noqa: E402 —— control.running 那一格的判定

import tmp_root

TMP = tmp_root.tmp_dir("t99-mcp-kill")
PACKAGE = os.path.join(TMP, "package")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
PORT_FILE_NAME = "control-port.json"
NUL = bytes([0])
#: 判据自己造端口文件时写的协议版本：**故意**不是产品那个字符串 —— 包装程序不认版本，只把答案送出去。
DECOY_PROTOCOL = "mmdm.control/999"
#: 一份**假**的受害者（假端口那条判据用）：哪条请求、谁的、跑了多久。
VICTIM = {"op": "run_script", "connection": 7, "peer": "127.0.0.1:54321", "running_ms": 1234}


def _write_text(path, body):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)
    return path


def _remove(path):
    if os.path.isfile(path):
        os.remove(path)


def _wait_for(path):
    """等一个标记文件出现（它出现 = 那段脚本真的跑到那一行了）。-> True

    票 06：等的事件就是**那个文件出现**（产品那段脚本自己写下的），本身不设界 —— 等不到的结局是
    runner 那道停滞检测（整块记未判定），不是"过几秒放弃"。
    """
    while not os.path.isfile(path):
        pass
    return True


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def as_text(value):
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    return value or ""


def parse_json(body):
    """那份答案 -> dict。结尾那个 NUL 是协议的分隔符，不算答案本体。"""
    raw = body if isinstance(body, bytes) else as_text(body).encode("utf-8")
    return json.loads(raw.rstrip(NUL).decode("utf-8"))


def request_bytes(document):
    """判据自己拼的一条请求（紧凑 JSON、UTF-8、不带结尾 NUL）—— 与裸 socket 客户端同一个约定。"""
    return json.dumps(document, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


#: 一条**窗口线程**答的读数请求（状态栏那一格 / 事件轮询计数只在它里面）：status 是控制类请求，
#: 而窗口那几格是一块**按需**的读数（普通答案里也没有它）。包装程序没有这条动词，所以走那条
#: "原样发一条请求"的管子。
WINDOW_REQUEST = request_bytes({"op": "window"})


def stage_package():
    """包形状的一棵树：<TMP>/package/mmdm.exe + <TMP>/package/mcp/。"""
    if os.path.isdir(PACKAGE):
        shutil.rmtree(PACKAGE)
    os.makedirs(os.path.join(PACKAGE, "mcp"))
    shutil.copyfile(CLI, os.path.join(PACKAGE, "mmdm.exe"))
    for name in ("mmdm-mcp", "mmdm-mcp.ps1", "mmdm-mcp.py"):
        shutil.copyfile(os.path.join(ROOT, "mcp", name), os.path.join(PACKAGE, "mcp", name))
    return PACKAGE


def wrapper_call(argv, data, stdin=None):
    """跑一次包装程序（包形状那棵树里的那一份），数据根指到判据自己造的那一格端口文件。"""
    env = dict(os.environ)
    for name in list(env):
        if name.startswith("MMDM_") and name != "MMDM_DATA_DIR":
            env.pop(name, None)
    env["MMDM_DATA_DIR"] = data
    return subprocess.run([sys.executable, os.path.join(PACKAGE, "mcp", "mmdm-mcp.py")] + list(argv),
                          input=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
                          cwd=TMP)


def write_port_file(data_dir, port, pid="1", address="127.0.0.1", protocol=DECOY_PROTOCOL):
    """在 <data dir>/config/control-port.json 放一格端口文件。"""
    config = os.path.join(data_dir, "config")
    os.makedirs(config, exist_ok=True)
    body = {"address": address, "port": port, "protocol": protocol, "pid": str(pid),
            "authentication": "none",
            "limits": {"max_request_bytes": 1048576, "client_timeout_ms": 1000, "send_timeout_ms": 10000}}
    _write_text(os.path.join(config, PORT_FILE_NAME), json.dumps(body) + "\n")
    return data_dir


def fixed_answer(exit_code, killed=None, protocol=DECOY_PROTOCOL):
    """一份**固定**的答案字节：字段集合是判据自己造的（与产品无关），里面塞着 CRLF / TAB / 非 ASCII /
    引号 / 反斜杠 —— 换个编码、换个包装、补一个换行都会当场红。结尾是那个 NUL 分隔符。

    那一格正文用 json.dumps 转义（非 ASCII 原样留着）：答案本身必须是**合法** JSON，否则判的就是
    「包装程序读不懂」，而不是「它改没改字节」。
    """
    text = "line one\r\nline two\ttab \u68d2 \"quoted\" back\\slash"
    document = {"protocol": protocol, "op": "kill", "context": "execute", "ok": exit_code == 0,
                "refused": exit_code == 2, "exit_code": exit_code, "text": text,
                "control": {"killed": killed, "cleared": 0}}
    body = json.dumps(document, separators=(",", ":"), ensure_ascii=False)
    return body.encode("utf-8") + NUL


def relay_once(target, request):
    """把一串字节原样送到 target，把它吐回来的**全部**字节收完（一次调用 = 一条连接）。

    形状与仓里那套裸 socket 客户端**一致**（票 01 / ADR-0034）：**不半关** —— 请求的结束靠它结尾那个
    NUL 字节，不靠 shutdown(SHUT_WR)。半关会把等待中的连接送进一个会被环境按 120.0 s 拆掉的状态，
    而答案就丢在那里；"两个客户端形状一致"那条判据也要求这里跟着走同一个形状。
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
    """站在端口文件那一格上的一台假端口（或一台记录用的中转）。

    answer：固定的一串答案字节（含结尾 NUL）—— 「包装程序透明吗」靠它，于是「一字节不改」是一件可判
            的事，而不是一句看起来像的话。
    relay ：把收到的字节原样转给一个**真**端口，再把真端口吐回来的那串原样送回去（两份都记下来）
            —— 真窗口那几条判据由它证明「包装程序的 stdout == 端口真的吐出来的那串字节」。
    """

    def __init__(self, answer=None, relay_to=None):
        self.answer = answer
        self.relay_to = relay_to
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
            #   这一条连接上不设界（票 06）。
            request = b""
            #   票 01 / ADR-0034：请求的结束就是那个 NUL 字节。客户端的形状是"发完请求就等答案"，
            #   **不半关** —— 所以这里读到 NUL 就收工（等着对端关掉写的那一半会永远等不到）。
            while b"\x00" not in request:
                chunk = conn.recv(65536)
                if not chunk:
                    break
                request += chunk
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


class Said(object):
    """借一次调用的两个值判断据的透明性函数用（反证里要拿一个被改写过的当输入）。"""

    def __init__(self, stdout, returncode):
        self.stdout = stdout
        self.returncode = returncode


def transparency_problems(proc, published):
    """包装程序**透明**吗：stdout 就是端口那一串字节（除结尾 NUL），退出码就是响应里的 exit_code。"""
    problems = []
    if published is None:
        return ["the wrapper never reached the port (no answer is on record)"]
    if not published.endswith(NUL):
        problems.append("the port's answer does not end with the NUL separator: %r" % published[-8:])
        return problems
    if proc.stdout != published[:-1]:
        problems.append("stdout is not the port's answer, byte for byte:\n  got      %r\n  expected %r"
                        % (proc.stdout[:200], published[:-1][:200]))
    try:
        code = json.loads(published.rstrip(NUL).decode("utf-8"))["exit_code"]
    except (ValueError, KeyError, UnicodeDecodeError) as exc:
        return problems + ["that answer is not one JSON object with an exit_code (%s)" % exc]
    if proc.returncode != code:
        problems.append("the exit code %r is not the response's exit_code %r" % (proc.returncode, code))
    return problems


def victim_problems(response, min_running_ms=1):
    """「这条回答点名了它杀掉了什么」：哪条请求、谁的、跑了多久 —— 全从那一块自证的字据里读。"""
    problems = []
    if response.get("exit_code") != 0:
        problems.append("this answer is not the killed-one verdict (exit_code=%r, refused=%r): %s"
                        % (response.get("exit_code"), response.get("refused"), fold(response.get("text"))))
    if response.get("refused") is not False:
        problems.append("this answer is a refusal, not 'it killed the one that was running': %s"
                        % response.get("refusal"))
    block = response.get("control")
    if not isinstance(block, dict):
        problems.append("the answer carries no control block to name a victim in: %r" % (block,))
        return problems
    killed = block.get("killed")
    if not isinstance(killed, dict):
        problems.append("control.killed does not name what it killed: %r" % (killed,))
        return problems
    missing = [name for name in ("op", "connection", "peer", "running_ms") if name not in killed]
    if missing:
        problems.append("control.killed does not say %s: %r" % (", ".join(missing), killed))
        return problems
    if not str(killed.get("op") or "").strip():
        problems.append("control.killed names no request ('which request it killed'): %r" % (killed,))
    if int(killed.get("connection") or 0) <= 0:
        problems.append("control.killed names no connection (whose request it was): %r" % (killed,))
    if not str(killed.get("peer") or "").strip():
        problems.append("control.killed names no peer for it: %r" % (killed,))
    if int(killed.get("running_ms") or -1) < min_running_ms:
        problems.append("control.killed does not say how long it had been running (%r ms, expected at "
                        "least %d)" % (killed.get("running_ms"), min_running_ms))
    return problems


def setUpModule():
    if os.path.isdir(TMP):
        shutil.rmtree(TMP)
    os.makedirs(TMP)
    #   那两段脚本要写标记文件（"我已经跑到这一行了"）：目录先建好，否则它们连第一行都过不去。
    os.makedirs(os.path.join(TMP, "markers"), exist_ok=True)
    stage_package()


# ============================ 一、形状：一格请求，答案与退出码原样送回（假端口，不需要窗口） ============================


class TheKillVerbIsOneCommandOnTheWireTest(unittest.TestCase):
    """`mmdm-mcp kill` 的线上形状：就是一格 `{"op":"kill"}`，多给的参数是这条动词自己的具名拒绝。

    这一组不需要窗口：判据自己造一台假端口，于是**发出去**与**收回来**的两串字节都在手里。
    """

    def setUp(self):
        self.data = os.path.join(TMP, "stub", self._testMethodName)
        if os.path.isdir(self.data):
            shutil.rmtree(self.data)
        os.makedirs(self.data)

    def test_it_is_one_command_that_puts_exactly_one_field_on_the_wire(self):
        answer = fixed_answer(0, killed=VICTIM)
        expected = request_bytes({"op": "kill"})
        with StubPort(answer=answer) as stub:
            write_port_file(self.data, stub.port)
            proc = wrapper_call(["kill"], self.data)
        self.assertEqual(stub.requests, [expected + NUL],
                         "mmdm-mcp kill did not put exactly one {\"op\":\"kill\"} request on the wire:\n"
                         "  got      %r\n  expected %r" % (stub.requests, expected + NUL))
        self.assertEqual(sorted(parse_json(stub.requests[0][:-1]).keys()), ["op"],
                         "the kill request carries more than the op cell: %r" % stub.requests[0])
        self.assertEqual(proc.returncode, 0, "the killed-one verdict did not come back as 0: %s"
                         % fold(as_text(proc.stderr)))
        self.assertEqual(proc.stdout, answer[:-1], "the kill answer was not passed through byte for byte")

    def test_the_two_verdicts_come_back_byte_for_byte_with_their_own_exit_code(self):
        for exit_code, killed, note in ((0, VICTIM, "it killed the one that was running"),
                                        (1, None, "nothing was running")):
            with self.subTest(verdict=note):
                answer = fixed_answer(exit_code, killed=killed)
                with StubPort(answer=answer) as stub:
                    write_port_file(self.data, stub.port)
                    proc = wrapper_call(["kill"], self.data)
                self.assertEqual(proc.stdout, answer[:-1],
                                 "%s: the answer was not passed through byte for byte:\n  got      %r\n"
                                 "  expected %r" % (note, proc.stdout, answer[:-1]))
                self.assertEqual(proc.returncode, exit_code,
                                 "%s: the exit code is %r instead of the response's exit_code %r: %s"
                                 % (note, proc.returncode, exit_code, fold(as_text(proc.stderr))))
                self.assertEqual(parse_json(proc.stdout)["exit_code"], proc.returncode,
                                 "the exit code and the answer disagree about the verdict")

    def test_killing_nothing_is_not_a_silent_success(self):
        # 「什么都没在跑」那一条必须**说出来**：stdout 上有那串字节、退出码 1，而不是空 stdout + 0。
        answer = fixed_answer(1, killed=None)
        with StubPort(answer=answer) as stub:
            write_port_file(self.data, stub.port)
            proc = wrapper_call(["kill"], self.data)
        self.assertTrue(proc.stdout.strip(), "a silent success: this kill wrote nothing to stdout")
        self.assertEqual(proc.returncode, 1,
                         "a kill with nothing running is 'ran, verdict no' => 1 (got %r)" % proc.returncode)
        self.assertNotEqual(proc.returncode, 0, "a kill with nothing running came back as a success")
        response = parse_json(proc.stdout)
        self.assertIsNone(response["control"]["killed"],
                          "a kill with nothing running names a victim: %r" % response["control"])
        self.assertTrue(str(response["text"]).strip(),
                        "the answer says nothing about what happened: %r" % response)

    def test_a_kill_with_an_argument_is_refused_here_and_sends_nothing(self):
        # `kill` 不带参数（恐慌出口只做一件事）：多给的词是**这条动词自己的**具名拒绝，rc=2，不发请求。
        with StubPort(answer=fixed_answer(0, killed=VICTIM)) as stub:
            write_port_file(self.data, stub.port)
            for argv in (["kill", "now"], ["kill", "--all"], ["kill", "{}"]):
                with self.subTest(argv=argv):
                    proc = wrapper_call(argv, self.data)
                    self.assertEqual(proc.returncode, 2, "%s is not a refusal (rc=%r): %s"
                                     % (argv, proc.returncode, fold(as_text(proc.stderr))))
                    self.assertEqual(proc.stdout, b"", "%s wrote to stdout while refusing" % argv)
                    self.assertIn("[FAIL] mmdm-mcp: refusing:", as_text(proc.stderr), fold(as_text(proc.stderr)))
            self.assertEqual(stub.requests, [], "a refused kill still went on the wire: %r" % stub.requests)

    def test_a_kill_request_with_an_extra_field_is_the_ports_business(self):
        # 边界：这**一条动词**只发那一格；表外字段那件拒绝由**端口**具名给出（票 06 判那一句），
        # 所以这一份用 request 那根管子证明包装程序不自己发明第二句。
        request = request_bytes({"op": "kill", "script": "1 + 1"})
        answer = fixed_answer(2)
        with StubPort(answer=answer) as stub:
            write_port_file(self.data, stub.port)
            proc = wrapper_call(["request", "--"], self.data, stdin=request)
        self.assertEqual(stub.requests, [request + NUL],
                         "the raw pipe rewrote the request: %r" % stub.requests)
        self.assertEqual(proc.stdout, answer[:-1], "that answer was not passed through byte for byte")
        self.assertEqual(proc.returncode, 2, "the port's refusal did not come back as 2: %s"
                         % fold(as_text(proc.stderr)))

    def test_a_rewritten_answer_or_a_wrong_exit_code_is_red(self):
        answer = fixed_answer(0, killed=VICTIM)
        with StubPort(answer=answer) as stub:
            write_port_file(self.data, stub.port)
            proc = wrapper_call(["kill"], self.data)
        self.assertEqual(transparency_problems(proc, answer), [],
                         "control group: a faithful pass-through has to be green")
        # 反证①：stdout 少一个字节
        self.assertTrue(transparency_problems(Said(proc.stdout[:-1], proc.returncode), answer),
                        "a rewritten answer is still green => that criterion spins on nothing")
        # 反证②：退出码与响应里的 exit_code 不一致
        self.assertTrue(transparency_problems(Said(proc.stdout, 7), answer),
                        "an exit code that disagrees with the answer is still green")

    def test_a_kill_that_names_no_victim_is_red(self):
        # 反证：「什么都没在跑」那一条在「点名它杀掉了什么」这条判据上必须红。
        nothing = parse_json(fixed_answer(1, killed=None)[:-1])
        problems = victim_problems(nothing)
        self.assertTrue(problems, "a kill that names no victim is still green => that criterion spins on "
                                  "nothing")
        self.assertIn("exit_code", " ".join(problems))


# ============================ 二、真窗口：窗口线程真的被卡住，那条命令照样送达 ============================


class TheKillEndsTheWedgedWindowTest(unittest.TestCase):
    """窗口线程被一段不合作的纯 Python 死循环卡住时，`mmdm-mcp kill` 是唯一的出口。

    本模块**唯一**一次窗口冷启（WINDOW_COLD_START_BUDGETS 里那一笔）：整段剧情在 setUpClass 里按顺序
    跑一遍，每条用例判其中一条。判据站在一台**记录用的中转**中间 —— 包装程序连的是它，它把同一串
    字节转给真端口，于是「包装程序的 stdout == 端口真的吐出来的那串字节」是可判的。

    顺序：
      ① 闲的时候一条 status（基线：没有在跑的，running 为 null）；
      ② 一段**有界**的长活真的在飞时，一条 status **当场**答出（不等它）并在 running 里点名了在飞的
         那一条；
      ③ 一段不合作的死循环把窗口线程**真的**卡住（标记文件出现 = 它已经在里面了），并让它后面排上
         一条**普通**请求（它会一直排在队伍里，直到 kill 把它清掉）；
      ③b 死循环卡着的时候，一条 status 照样在阈值内答出并点名那条死循环；
      ④ 杀之前看一眼：能答的只有控制类请求 —— 一条被拒的 kill 由端口线程当场答，它那几格计数说得出
         「有一条正在跑、有一条在队伍里」（**不需要**先知道是哪一条）；
      ⑤ 那一条命令：`mmdm-mcp kill`；
      ⑥ 杀完之后：被打断的那段脚本带着 traceback 结束、队伍里那条拿到具名拒绝、status 说端口静下来了
         （running 为 null、没有在飞的活、队列空了），窗口自己的读数从一条 widgets 请求里读；
      ⑦ 再杀一次：什么都没在跑 ⇒ 退出码 1。
    """

    #: 「那条活真的在飞、而且跑了至少这么久」的地板（毫秒）：等的是**产品自报**的
    #: control.running.running_ms 到了这个数（票 06 把原来那几个睡与那个 5 s 阈值换成了它）。
    RUNNING_FLOOR_MS = 1000

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="mcp-t99")
        try:
            cls.scenario()
        except BaseException:
            #   setUpClass 抛出去之后 tearDownClass **不会被调用**（unittest 的约定），而这台窗口会
            #   一直留着：它锁住 build/mmdm_gui.exe，下一次链接直接 LNK1104（实测）。所以这里先把它
            #   收掉，再把那个异常原样抛出去。（tests/test_15 那条长场景是同一形状。）
            cls.port.close()
            raise

    @classmethod
    def scenario(cls):
        """类文档里那段剧情：那台窗口起来之后按顺序跑一遍（setUpClass 只是包着它做回收）。"""
        if cls.port.port is None:
            raise AssertionError("the window did not report a control port: %s"
                                 % fold("\n".join(cls.port.lines)))
        published = cls.port.port_file
        if published is None:
            raise AssertionError("the window published no %s in %s" % (PORT_FILE_NAME, cls.port.data))
        cls.published = published
        cls.calls = 0

        # ---- ① 闲的时候：没有在飞的活 ----
        cls.before_proc, cls.before_request, cls.before_answer = cls.call(["status"])
        cls.before = parse_json(cls.before_proc.stdout)
        #   窗口自己的读数（event_polls / statusbar_port）只在窗口线程答的答案里：status 不带 window，
        #   所以基线那一份从这个 verb 里读。
        cls.before_window_proc, cls.before_window_answer, cls.before_window = cls.window_reading()

        # ---- ② 一段有界的长活：它真的在飞的时候，一条 status **当场**答出并点名了在飞的那一条 ----
        cls.long_marker = os.path.join(TMP, "markers", "long-task.marker")
        cls.long_release = os.path.join(TMP, "markers", "long-task-may-stop.marker")
        _remove(cls.long_marker)
        _remove(cls.long_release)
        #   那一段长活**按构造**开出来（票 06）：它写下标记之后**按住不放**，直到判据写下
        #   <may-stop> —— 于是"问那条 status 的时候它真的在飞"由那两个事件决定，不由"它跑 2.5 秒
        #   够不够"决定（脚本里也没有 time）。
        long_code = ("import pathlib\n"
                     "pathlib.Path(%r).write_text('running')\n"
                     "while not pathlib.Path(%r).exists():\n"
                     "    pass\n" % (cls.long_marker, cls.long_release))
        cls.long_result = cls.call_in_thread("long task", ["py", long_code])
        cls.long_marker_appeared = _wait_for(cls.long_marker)
        #   前提：产品自报 control.running 点名了它、而且它已经跑了至少那个地板（判据不掐表）。
        cls.long_running = wait_for_a_reading(
            the_ports_own_status(cls.port),
            lambda reading: (queue_facts(reading)[0] == "run_script"
                             and queue_facts(reading)[3] >= cls.RUNNING_FLOOR_MS))
        cls.inflight_proc, cls.inflight_request, cls.inflight_answer = cls.call(["status"])
        cls.inflight = parse_json(cls.inflight_proc.stdout)
        cls.inflight_still_running = cls.long_result["thread"].is_alive()
        #   放它走：从这一刻起它跑到底（那一段已经按构造够长了）。
        with open(cls.long_release, "w", encoding="utf-8") as handle:
            handle.write("go")
        cls.long_result["thread"].join()
        cls.long_proc = cls.long_result.get("proc")

        # ---- ③ 不合作的死循环：窗口线程**真的**被卡住 ----
        cls.spin_marker = os.path.join(TMP, "markers", "spinning.marker")
        _remove(cls.spin_marker)
        spin_code = ("import pathlib\n"
                     "pathlib.Path(%r).write_text('spinning')\n"
                     "while True:\n"
                     "    pass\n" % cls.spin_marker)
        cls.spin_result = cls.call_in_thread("run-away script", ["py", spin_code])
        cls.spin_marker_appeared = _wait_for(cls.spin_marker)
        #   前提（票 06）：那一段活已经跑了至少 RUNNING_FLOOR_MS —— 等**产品自报**的那一格，
        #   不是"标记出现之后再睡 1 秒大概就够了"（那是这台机器忙不忙的镜像）。
        cls.spin_running = wait_for_a_reading(
            the_ports_own_status(cls.port),
            lambda reading: (queue_facts(reading)[0] == "run_script"
                             and queue_facts(reading)[3] >= cls.RUNNING_FLOOR_MS))

        # 杀之前排着的那一条：窗口线程被占住，它只能在队伍里等。它是一条**普通**请求 —— status 现在
        # 是控制类，排队等这件事它已经做不到了（那正是票 04 要的）。
        cls.waiting_result = cls.call_in_thread("waiting request", ["py", "1 + 1\n"])
        #   前提（票 06）：队伍里真的排着那一条 —— 等**产品自报**的 queue.depth >= 1，
        #   不是"睡 1 秒大概就读完了"。
        cls.queued_behind = wait_for_a_reading(
            the_ports_own_status(cls.port),
            lambda reading: int(reading["queue"]["depth"]) >= 1)
        cls.wedged_before_the_kill = cls.spin_result["thread"].is_alive()

        # ③b 死循环卡着的时候那一条 status：由端口线程当场答出，并点名那段死循环。
        cls.wedged_proc, cls.wedged_request, cls.wedged_answer = cls.call(["status"])
        cls.wedged = parse_json(cls.wedged_proc.stdout)

        # ---- ④ 杀之前看一眼：控制类请求那时还答得出来（它那几格计数说得出在飞的那些活） ----
        #   排队那条什么时候真的被端口读完，是端口自己的节奏（它每 50 ms 一格），所以这里**等到它
        #   看得见**为止；每一次探测本身就是一条被拒的 kill（具名拒绝、什么都不做）。
        probe_request = request_bytes({"op": "kill", "script": "1 + 1"})

        def probe_once():
            cls.probe_proc, cls.probe_request, cls.probe_answer = cls.call(
                ["request", "--"], stdin=probe_request)
            cls.probe = parse_json(cls.probe_proc.stdout)
            return cls.probe

        #   等的事件：端口**自报**的 queue.depth >= 1（排队那条真的被端口读进去了）。每一次探测本身
        #   就是一条被拒的 kill（具名拒绝、什么都不做），所以它也就是那一份读数 —— 不设界、也不睡。
        cls.probe = wait_for_a_reading(probe_once, lambda reading: int(reading["queue"]["depth"]) >= 1)
        cls.still_wedged_after_the_probe = cls.spin_result["thread"].is_alive()

        # ---- ⑤ 那一条命令 ----
        cls.kill_proc, cls.kill_request, cls.kill_answer = cls.call(["kill"])
        cls.kill = parse_json(cls.kill_proc.stdout)

        cls.spin_result["thread"].join()
        cls.waiting_result["thread"].join()
        cls.spin_proc = cls.spin_result.get("proc")
        cls.spun = (parse_json(cls.spin_proc.stdout)
                    if cls.spin_proc is not None and cls.spin_proc.stdout else None)
        cls.waiting_proc = cls.waiting_result.get("proc")
        cls.waiting = (parse_json(cls.waiting_proc.stdout)
                       if cls.waiting_proc is not None and cls.waiting_proc.stdout else None)

        # ---- ⑥ 杀完之后：端口静下来了、队列空了，窗口又响应了 ----
        cls.after_proc, cls.after_request, cls.after_answer = cls.call(["status"])
        cls.after = parse_json(cls.after_proc.stdout)
        cls.after_window_proc, cls.after_window_answer, cls.after_window = cls.window_reading()

        # ---- ⑦ 再杀一次：什么都没在跑 ----
        cls.nothing_proc, cls.nothing_request, cls.nothing_answer = cls.call(["kill"])
        cls.nothing = parse_json(cls.nothing_proc.stdout)

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    # ---- 那两根管子：一次调用记下「发出去」与「收回来」的两串字节 ----

    @classmethod
    def call(cls, argv, stdin=None):
        """跑一次包装程序：每一次调用有**自己**的那一格数据根与那一台记录用的中转。

        判据站在中间（包装程序连的是中转，中转把同一串字节转给真端口，再把真端口吐回来的那串记下来），
        于是「包装程序的 stdout == 端口真的吐出来的那串字节」对这个调用是可判的。每一次调用各有各的
        中转与数据根：后台那几条（等着窗口线程空出来的）与前台这些是并发的，共用一格会串味。
        """
        cls.calls += 1
        data = os.path.join(TMP, "real-window", "data-%03d" % cls.calls)
        relay = StubPort(relay_to=("127.0.0.1", cls.port.port))
        try:
            write_port_file(data, relay.port, pid=cls.published.get("pid", ""),
                            address=cls.published.get("address", "127.0.0.1"),
                            protocol=cls.published.get("protocol", ""))
            proc = wrapper_call(argv, data, stdin=stdin)
        finally:
            relay.close()
        request = relay.requests[0] if relay.requests else None
        answer = relay.responses[0] if relay.responses else None
        return proc, request, answer

    @classmethod
    def call_in_thread(cls, label, argv, stdin=None):
        """把一次调用放到后台（它要等到答案，而答案要等窗口线程空出来）。-> {thread, proc, error}"""
        out = {}

        def body():
            try:
                out["proc"], out["request"], out["answer"] = cls.call(argv, stdin=stdin)
            except Exception as exc:      # noqa: BLE001 —— 失败要看得见，但别让线程把它吞掉
                out["error"] = "%s: %r" % (label, exc)

        thread = threading.Thread(target=body, daemon=True)
        thread.start()
        out["thread"] = thread
        return out

    @classmethod
    def window_reading(cls):
        """一条**点名问窗口读数**的请求（event_polls / 状态栏那一格只在它里面）。-> (proc, 答案字节, dict)

        包装程序没有这条动词（它是窗口那一侧的读数，不是它自己的一条命令），所以走那条"原样发一条
        请求"的管子：与它那些动词同一份形状，答案是端口那一串字节。
        """
        proc, _request, answer = cls.call(["request", "--"], stdin=WINDOW_REQUEST)
        return proc, answer, parse_json(proc.stdout)

    # ---- 控制组：卡不住的话这几条判的就是空 ----

    def test_the_window_thread_really_was_wedged_when_the_kill_went_out(self):
        self.assertTrue(self.long_marker_appeared,
                        "the bounded long task never reached its first line (%s did not appear): %s"
                        % (self.long_marker, self.long_result.get("error")))
        self.assertTrue(self.spin_marker_appeared,
                        "the run-away script never reached its first line (%s did not appear), so nothing "
                        "was wedged and this class judges nothing: %s"
                        % (self.spin_marker, self.spin_result.get("error")))
        self.assertTrue(self.wedged_before_the_kill,
                        "the run-away script had already been answered before the kill went out (this "
                        "class judges nothing)")

    def test_the_calls_that_were_out_there_all_came_back(self):
        for name, result in (("the bounded long task", self.long_result),
                             ("the run-away script", self.spin_result),
                             ("the request that was waiting", self.waiting_result)):
            with self.subTest(call=name):
                self.assertNotIn("error", result, "%s: %s" % (name, result.get("error")))
                self.assertIsNotNone(result.get("proc"), "%s never came back at all" % name)

    # ---- ①②③b④⑥ status：空闲 / 在飞（当场答）/ 被卡住（当场答）/ 静下来 ----

    def test_the_baseline_status_says_nothing_is_running(self):
        before = self.before["queue"]
        self.assertEqual(self.before["exit_code"], 0, "the baseline status was refused: %s"
                         % fold(self.before.get("text")))
        self.assertEqual(int(before["depth"]), 0, "the queue was not empty before this class started: %r"
                         % before)
        self.assertEqual(int(before["started"]), int(before["answers"]),
                         "something was already in flight before this class started: %r" % before)
        self.assertIsNone(self.before["control"]["running"],
                          "nothing was in flight, so control.running must be null - 'none' is null, never "
                          "the previous answer's value: %r" % self.before["control"])
        self.assertEqual(control_class_problems(self.before), [])

    def test_a_status_answers_at_once_while_a_bounded_long_task_is_in_flight(self):
        # 旧语义的读数（实测）：同一条 status 排在那条 2.5 秒的活后面，等满它才答。现在它由端口线程
        # 当场答出 —— 判的是"它根本没有进过队列"，不是一个墙上时钟的绝对值。
        queue = self.inflight["queue"]
        self.assertFalse(self.inflight.get("refused"), "the in-flight status was refused: %s"
                         % fold(self.inflight.get("refusal")))
        self.assertEqual(self.inflight_proc.returncode, 0, "the status that answered at once failed: %s"
                         % fold(as_text(self.inflight_proc.stderr)))
        self.assertEqual(int(queue["waited_ms"]), 0,
                         "the status waited %r ms for the request in front of it (a control-class request "
                         "never enters the queue)" % queue.get("waited_ms"))
        self.assertEqual(int(queue["waited_polls"]), 0, "same (it bypasses the queue): %r" % queue)
        #   票 06：这里原来还有一条判据自己掐的 5 s 上界。它判的是"它由端口线程当场答出、没有排在
        #   前面那一条后面"，而这件事今天是**可判事实**：上面那两格是 0（它没进过队列），而这一刻
        #   那条长活**还在飞**（它在判据放行之前一直按住不放）。
        self.assertTrue(self.inflight_still_running,
                        "that request had already finished before this status went out, so 'the status did "
                        "not wait for it' is not what was observed")
        # 等与身份两样都从 control 块与端口自己的计数里读。
        self.assertGreater(int(queue["started"]) - int(queue["answers"]), 0,
                           "the port's own counters do not say a request was in flight: %r" % queue)
        problems = running_problems(self.inflight)
        self.assertEqual(problems, [], "%s" % problems)
        self.assertEqual(self.inflight["control"]["running"]["op"], "run_script",
                         "the status names the wrong request: %r" % self.inflight["control"])
        self.assertEqual(control_class_problems(self.inflight), [])

    def test_a_status_answers_at_once_while_the_window_thread_is_wedged(self):
        self.assertTrue(self.wedged_before_the_kill,
                        "the run-away script had already been answered before this status went out, so "
                        "this criterion judges nothing")
        #   票 06：那一条判据自己掐的 5 s 上界删掉了 —— "它没有等前面那一条"由**产品自报**的
        #   queue 那两格（0）与上面那条"答出来的时候它**还**卡着"判（下面那两条接着判 running 那一格）。
        self.assertEqual(self.wedged["exit_code"], 0,
                         "the status was not judged yes: %s" % fold(self.wedged.get("text")))
        problems = control_class_problems(self.wedged)
        self.assertEqual(problems, [], "%s" % problems)
        problems = running_problems(self.wedged)
        self.assertEqual(problems, [], "%s" % problems)
        self.assertEqual(self.wedged["control"]["running"]["op"], "run_script",
                         "the status does not name the run-away script: %r" % self.wedged["control"])
        # 同一处事实，不是第二份记账：kill 稍后杀的那条与这条 status 点名的是**同一条请求**。
        killed = self.kill["control"]["killed"]
        self.assertEqual(int(killed["connection"]),
                         int(self.wedged["control"]["running"]["connection"]),
                         "the status and the kill name two different requests for one and the same running "
                         "one: %r vs %r" % (self.wedged["control"]["running"], killed))

    def test_the_status_after_the_kill_says_the_port_is_quiet(self):
        after = self.after["queue"]
        self.assertEqual(self.after["exit_code"], 0,
                         "the window is not answering again after the kill: %s" % fold(self.after.get("text")))
        self.assertIsNone(self.after["control"]["running"],
                          "something is still named as running after the kill: %r" % self.after["control"])
        self.assertEqual(int(after["depth"]), 0, "the queue is not empty after the kill: %r" % after)
        self.assertEqual(int(after["started"]), int(after["answers"]),
                         "a request is still in flight after the kill: %r" % after)
        #   票 06：这里原来还有一条 waited_ms < 1000 的上界（census A6）。它是**产品自报**的一个时长，
        #   而"这条普通 status 没有排在谁后面"这句话上面那三条已经判尽了（running 为 null、
        #   depth 为 0、started == answers）—— 时长那一条删掉，判词与覆盖一样。
        self.assertGreaterEqual(int(after["cleared"]), 1,
                                "the kill did not clear the request that was waiting behind it: %r" % after)
        self.assertEqual(control_class_problems(self.after), [])
        # 窗口自己那一格从一条**点名问它**的请求里读：status 的答案里根本没有 window 那一块，普通
        # 答案里也没有（它是一块按需的读数）。
        before_polls = int((self.before_window.get("window") or {}).get("event_polls") or -1)
        after_polls = int((self.after_window.get("window") or {}).get("event_polls") or -1)
        self.assertGreater(after_polls, before_polls,
                           "the window's own poll counter did not move across the wedging (%r -> %r): the "
                           "reason to read it from the window request is that it is a live reading"
                           % (before_polls, after_polls))

    def test_before_the_kill_the_ports_own_counters_said_one_was_running(self):
        # 窗口线程被占住时，普通请求只能在队伍里等 —— 能答的只有控制类请求。这条被拒的 kill 就是
        # 那样一条：它由端口线程当场答，而它那几格读数说得出「有一条正在跑、有一条在队伍里」。
        # （调用方**不需要**先知道是哪一条：这里判的是计数，不是身份。）
        self.assertTrue(self.probe["refused"], "a kill with a field it does not take was not refused: %s"
                        % fold(self.probe.get("text")))
        self.assertEqual(self.probe["exit_code"], 2, "that refusal is not the refusal exit code: %r"
                         % self.probe["exit_code"])
        self.assertTrue(self.still_wedged_after_the_probe,
                        "the refused kill killed the run-away script (a refusal = nothing was done)")
        queue = self.probe["queue"]
        self.assertGreaterEqual(int(queue["started"]) - int(queue["answers"]), 1,
                                "the port's own counters do not say a request was in flight: %r" % queue)
        self.assertGreaterEqual(int(queue["depth"]), 1,
                                "the port's own counters say the queue was empty while a request was "
                                "waiting behind the run-away script: %r" % queue)
        self.assertEqual(int(queue["waited_ms"]), 0,
                         "this answer waited for the window's thread: %r" % queue)
        self.assertEqual(int(queue["waited_polls"]), 0, "same (it bypasses the queue): %r" % queue)

    # ---- ⑤ 那一条命令 ----

    def test_the_kill_was_answered_while_the_window_thread_was_stuck(self):
        self.assertEqual(self.kill_proc.returncode, 0, "the kill did not report a kill: %s / %s"
                         % (fold(as_text(self.kill_proc.stderr)), fold(self.kill.get("text"))))
        self.assertFalse(self.kill["refused"], "the kill itself was refused: %s" % self.kill["refusal"])
        self.assertIs(self.kill["ok"], True, "ok has to be true when this answer's own verdict is yes: %r"
                      % self.kill["ok"])
        #   票 06：那段"它没有等被杀的那一条"由下面那两格**产品自报**的计数判（waited_ms 与
        #   waited_polls 都是 0 = 它绕过队列、当场答的），不由判据掐的 5 s 判。
        queue = self.kill["queue"]
        self.assertEqual(int(queue["waited_ms"]), 0, "the kill waited for the queue: %r" % queue)
        self.assertEqual(int(queue["waited_polls"]), 0, "same (it bypasses the queue): %r" % queue)
        self.assertGreaterEqual(int(queue["control_answers"]), 1,
                                "the wire thread did not answer a control-class request itself (the refused "
                                "kill that went out before this one): %r" % queue)

    def test_the_answer_names_the_request_it_killed_and_how_long_it_ran(self):
        #   那个地板读的是**产品自报**的 control.running.running_ms（它到了 RUNNING_FLOOR_MS 判据才
        #   发那条 kill），不是判据自己掐的秒数（票 06）。
        problems = victim_problems(self.kill, min_running_ms=self.RUNNING_FLOOR_MS)
        self.assertEqual(problems, [], "%s" % problems)
        killed = self.kill["control"]["killed"]
        self.assertEqual(killed["op"], "run_script", "the kill names the wrong request: %r" % (killed,))
        self.assertIn("run_script", self.kill["text"],
                      "the sentence itself does not name that request: %s" % self.kill["text"])

    def test_the_kill_was_assembled_without_reading_this_session(self):
        # 这一族**不带**任何会话读数（那几格只能在窗口线程上取），所以窗口线程被卡住时它照样答得出来。
        # 那一张声明表由票 06 判；这里只用它当"这条答案只能在端口线程上组装"的字据。
        problems = control_class_problems(self.kill)
        self.assertEqual(problems, [], "%s" % problems)
        self.assertIn("control", self.kill)
        # kill 自己那一封里 running 是 null：那一格取在**处理之后**，而它刚把在跑的那条清掉了。
        self.assertIsNone(self.kill["control"]["running"],
                          "the kill's own answer still names something as running: %r" % self.kill["control"])

    # ---- ⑥ 被杀的那一段、排队的那一条、窗口又响应了 ----

    def test_the_run_away_script_ended_with_a_traceback(self):
        self.assertIsNotNone(self.spun, "the run-away script never came back at all")
        self.assertEqual(self.spun["exit_code"], 1,
                         "a script that was interrupted is 'ran, judged no': %r" % self.spun["exit_code"])
        self.assertFalse(self.spun["refused"], "the interrupt is not a refusal: %s" % self.spun["refusal"])
        self.assertIn("KeyboardInterrupt", self.spun["traceback"] or "",
                      "the killed script did not end in a traceback: %s" % fold(self.spun["text"]))

    def test_every_queued_request_got_its_own_named_refusal(self):
        self.assertIsNotNone(self.waiting,
                             "the request that was waiting behind the run-away script never got an answer")
        self.assertTrue(self.waiting["refused"], "it was not refused: %s" % fold(self.waiting["text"]))
        self.assertEqual(self.waiting["exit_code"], 2, "that refusal is not the refusal exit code: %r"
                         % self.waiting["exit_code"])
        for needle in ("kill", "nothing was done"):
            self.assertIn(needle, self.waiting["refusal"],
                          "the refusal does not say what happened to it: %s" % self.waiting["refusal"])
        self.assertGreater(int(self.waiting["queue"]["waited_ms"]), 0,
                           "it does not report having waited in the queue (it did): %r"
                           % self.waiting["queue"])
        self.assertGreaterEqual(int(self.kill["control"]["cleared"]), 1,
                                "the kill did not clear the request that was waiting behind it: %r"
                                % self.kill["control"])

    def test_the_window_answers_another_command_afterwards(self):
        answer = self.call(["py", "1 + 1\n"])[0]
        self.assertEqual(answer.returncode, 0, "the window is not answering again after the kill: %s"
                         % fold(as_text(answer.stderr)))

    # ---- ⑦ 没在跑时不许静默成功 ----

    def test_killing_nothing_is_a_judged_no_that_says_so(self):
        self.assertEqual(self.nothing_proc.returncode, 1,
                         "a kill with nothing running is 'ran, verdict no' => 1 (got %r); stdout: %s"
                         % (self.nothing_proc.returncode, fold(as_text(self.nothing_proc.stdout))))
        self.assertNotEqual(self.nothing_proc.returncode, 0,
                            "a kill with nothing running came back as a successful read")
        self.assertEqual(self.nothing["exit_code"], 1,
                         "the answer's exit_code is not the judged-no one: %r" % self.nothing["exit_code"])
        self.assertFalse(self.nothing["refused"], "nothing running is not a refusal: %s"
                         % self.nothing["refusal"])
        self.assertIs(self.nothing["ok"], False, "ok has to be false: %r" % self.nothing["ok"])
        self.assertIsNone(self.nothing["control"]["killed"],
                          "a kill with nothing running names a victim: %r" % self.nothing["control"])
        text = str(self.nothing["text"] or "")
        self.assertIn("nothing was running", text,
                      "the answer does not say nothing was running: %s" % fold(text))
        self.assertNotEqual(text, self.kill["text"],
                            "the 'nothing was running' answer and the 'it killed one' answer are the same "
                            "sentence => the caller cannot tell the two apart")

    # ---- 透明：包装程序在真端口上也不加逻辑 ----

    def test_the_wrapper_stayed_transparent_on_the_real_port(self):
        for label, proc, answer in (
                ("the status before", self.before_proc, self.before_answer),
                ("the window reading before", self.before_window_proc, self.before_window_answer),
                ("the status while one was in flight", self.inflight_proc, self.inflight_answer),
                ("the status while the window was wedged", self.wedged_proc, self.wedged_answer),
                ("the window reading after", self.after_window_proc, self.after_window_answer),
                ("the refused kill", self.probe_proc, self.probe_answer),
                ("the kill", self.kill_proc, self.kill_answer),
                ("the run-away script's own answer", self.spin_proc, self.spin_result.get("answer")),
                ("the answer the waiting request got", self.waiting_proc, self.waiting_result.get("answer")),
                ("the status after", self.after_proc, self.after_answer),
                ("the kill with nothing running", self.nothing_proc, self.nothing_answer)):
            with self.subTest(call=label):
                problems = transparency_problems(proc, answer)
                self.assertEqual(problems, [], "%s: %s" % (label, problems))

    def test_the_one_command_put_exactly_one_field_on_the_real_wire_too(self):
        self.assertEqual(self.kill_request, request_bytes({"op": "kill"}) + NUL,
                         "mmdm-mcp kill did not put exactly one {\"op\":\"kill\"} request on the real port: %r"
                         % (self.kill_request,))
        self.assertEqual(self.nothing_request, request_bytes({"op": "kill"}) + NUL,
                         "the second kill put something else on the wire: %r" % (self.nothing_request,))


if __name__ == "__main__":
    unittest.main()
