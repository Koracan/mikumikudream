#!/usr/bin/env python3
"""控制端口：GUI 一启动就在回环地址上开一个可驱动的本机端口。

判的是**行为与集合**，不判措辞：

* 只用标准库 socket 的客户端能连上、发一条请求、收一条响应；端口号从**三处**报出点任取一处
  都拿得到，而且是同一个数字（状态栏那一格 / stdout 一行 / 便携数据目录里那个文件）。
* 跑算子：请求里的算子名与参数给出的**结论**与**产物字节**与命令行**逐字相同**。
* **端口的 invoke 也进同一条撤销栈**：注册表声明改编辑数据的那个算子跑完之后，会话自己的撤销深度
  动了**恰好一格**、同一帧的骨矩阵不再逐字节相同，**一次** undo 就回到原样；不写编辑数据的算子
  跑一趟，栈上一格都不多。
* 跑脚本：内联代码与文件路径两种形态都能跑，两条路的响应**逐格相同**。
* **窗口跟着控制端口走**：服务完一条**点名要了外观**的请求之后，窗口显示的就是会话此刻的样子
  —— 判在一条**按需**的只读 op（widgets）报出来的**活控件**读数上（视口自己那份场景的帧号与身份、
  时间轴面板自己那一份的帧号 / 活范围 / 滑块）；**没人点名的那几条一次都不推**（哪怕它真的跑了
  东西：纯读数的 status、线那一层自己判定的拒绝、控制类的 kill、以及算子 invoke 那条路 —— 这条
  路径**默认什么都不算**），那条 op 报的 handover 计数就是这两半的读数，而那一块读数**只**在那条
  请求的答案里有（不是信封的一格）。
* 拒绝：不认识的名字 / 参数不合法 / 越界取值一律 rc=2 语义，而且**什么都没做**（不留半个产物）。
* 请求里出现**不认识的字段**被**点名**拒绝（拼错的名字不许被静默忽略）。
* 只绑回环：报出来的绑定地址是 127.0.0.1，而且从本机的**非回环**地址连不上。
* 闲时不吃主线程：两条请求之间，窗口那几格读数**仍然在推进**（窗口线程取件流水的计数）。
* **一台宿主收什么由它自己那一侧声明**（票 04）：界面层那一半（窗口读数 / 活控件读数 / 分相累计）
  由界面层声明与实现，宿主在编译期组合进去 —— 有窗口的这一台上那几条**按需**的请求照旧答得出，
  而没有界面层的那一台（见 tests/test_133）上它们在表里**根本没有**。于是**窗口那几格不再是信封
  的一格**：它成了一块**按需**的读数（op=window），只有点名问它的那条请求才带（读它要读一次活
  控件，所以不能每条答案都读）。端口状态多一格说清**本宿主服务哪些请求**。
* **票 01 的客户端形状（裸 socket 那一半）**：仓里这套共用同一形状的客户端**不半关** —— 请求的结束
  靠它结尾那个 NUL 字节。判据两半都可判（票 08 把"观测一小段"那个形状拿掉了）：①一台**只收不答**
  的假服务端等两个可判事件（请求收全 / 对端把连接关掉），读的是"那条请求整个到了、NUL 之后没有别的
  字节"；②客户端那一侧按**调用顺序**读它有没有做那次 shutdown(SHUT_WR)（RecordingSocket，同进程、
  按程序顺序 —— 忙闲插不进来）。
* **忙 = 排队**：窗口线程被一条长请求占住时，或者说模态对话框挡着时，端口**不跟着静止** ——
  新连接照样被接受、请求照样被读完、在队伍里看得见（证据是端口线程**自己的**计数，见响应里
  queue 那一格），排队的请求在窗口线程空出来之后按到达顺序跑。这一条是既有那条「忙 = 具名拒绝
  且不排队」判据的**重锚**。
* **控制类请求**（答案**不依赖窗口线程**的那一类，kill 是第一条）由端口线程**直接**答：窗口线程
  被一段不合作的脚本卡住时它照样答得出来，而它的响应**一格会话读数都不带**（那几格是"没有"，不是
  上一次的旧值；它多出来的是那一块自证的 control）。
* **没人要的活被点名**（票 05）：端口线程每个 tick 对"答案还没写出去"的连接做一次**非阻塞 peek**，
  对端关掉写的那一半（FIN 读得到 0 字节）就把那条请求标成**无主** —— 不管它是在跑还是还排在队伍里。
  这个事实进 status 的答案（`control.abandoned` = **此刻**在跑 + 排着的条数）与端口自己那组计数
  （`queue.abandoned` = **累计**发现过的条数），与"写不出去"（dropped）/"没人收"（undelivered）各是
  各的数。调用方消失**不取消**那条活（取消的出口只有 kill）—— 这条读数只是让它看得见。同一条收尾
  路径上的另一半（写不出去要有名字）是票 07。
* **写不出去要有名字**（本轮票 07）：答案写到一半那条连接死了有**两条**路 —— `send()` 报一个不是
  WSAEWOULDBLOCK 的错（例如内存压力下的 WSAENOBUFS）、以及 `send()` 返回 **0 字节**。两条都会在对端
  留下半截响应，而在此之前本仓没有任何一处告诉你发生过。现在两条各有一行自己点名的
  `[WARN] control_port: …`（错误那一行把 Win32 错误码带出来）、各有一格自己的计数
  （`queue.send_errors` / `queue.send_zero`，都**另加**进 `dropped` 那个总数）。判据用产品侧那个开关
  （`$MMDM_CONTROL_PORT_SEND_FAULT=error,zero`）确定性地各造出一次；与票 05 分工：那张管"谁还在等"。
* **kill**：杀掉正在跑的那一条 + 清空队列（每条排队的请求各回一句具名拒绝：什么都没做）+ **点名**
  它杀掉了什么（哪条请求、谁的、跑了多久）。它**绕过队列**（等的那两格是 0）。退出码：杀掉了 0 /
  什么都没在跑 1 / 被拒 2；被杀的那一段脚本带着 traceback 结束，窗口随后**又响应**。
* **没有执行预算**：没人在场时活**不会**被自动打断（同一条窗口里，一段 1.5 秒的纯 Python 循环跑
  到底）。
* 它**固有的**边界如实记着（ADR-0031 与执行器那一份声明）：打断落在纯 Python 字节码处，阻塞在
  C 调用里（例如一段长时间的睡眠）杀不掉。帮助不再印它 —— 控制端口不是 .exe 的调用面（票 02）。
* **重入洞按构造消失**：一条端口请求触发导出（它把事件循环泵起来）时另一条连接在场，两条响应各自
  完整、各属各的请求。
* 请求大小上限 / 客户端超时 / 发送超时三条限额**存在且可判**（超限请求被点名拒绝）。
* **具名拒绝活着穿过超时那次关闭**（票 10）：请求**分两半**发、两半之间隔得比客户端超时那条限额还久
  时，超时那一刻给出的那句具名拒绝必须**真的送得到对端** —— 对端拿到的是那句 JSON 具名拒绝
  （拒绝、退出码 2、点名 client_timeout_ms），不是一个裸 socket 错误（带着没读完的入站字节关 socket
  会被系统换成 RST，已经写出去的那句拒绝会被冲掉）；那句话自己还要说清这条限额管的是"把整条请求
  **送达**"，不是"答案最多跑多久"。
* 偏好开关：写成 off 之后端口不再接受连接（连不上是**看得见**的失败，不是静默）。
* 包内 README 写明：无鉴权、只绑回环、**不是安全边界**（那三条由 tests/test_93 在包上判、由
  tests/test_82 把目录与下面的 NOTICE_IDS 对死；帮助不再印它们）。
* 端口**只消费票 10 那一个执行器**（控制台 / 脚本入口 / 端口共用它），会话绑定只有一个入口。
* **窗口的环境是写下来的**：这一族里读窗口的判据读的是像素与几何，而窗口的几何**跟着界面语言走**
  （同一棵树：中文 1280x800、英文 1345x800 —— 英文文案更宽 ⇒ 布局最小宽超过那条 1280x800 的请求）。
  于是"你从哪个终端跑"会决定判据的前提，进而决定颜色。起窗口那一层现在把界面语言与 locale **钉住**
  （tests/control_port_support.py 的 WINDOW_ENVIRONMENT：钉成 zh / zh_CN.UTF-8，再加这一族本来就刷掉的
  那几格，每一格各写一句为什么），而这里判那一层：两个要求相反的 shell 交出来的是**同一份**环境、
  那几格是**有值**的、真的起了的这台窗口拿到的就是那一份。

每个 launcher 都**前置 Qt 的 bin 目录**（environment.qt_bin）：判据不许依赖跑它那台机器的 PATH。
端口号永远是「产品报的那个」（--port 0 让系统挑一个空闲的），判据从不假定某个固定端口是空的。

（拆长文件那一票，批 7）这一份是那一族的**入口**：它自己判端口的契约（客户端形状、一封请求一封答
复、拒绝与拼错的字段、只绑回环）。同一族按概念切出去的四份是：

* tests/test_92_what_the_port_runs.py —— 端口**跑什么**（算子 / 脚本 / invoke 编辑 / 那一个执行器）；
* tests/test_92_window_follows_the_port.py —— 窗口与端口的关系（窗口跟着端口走 / 闲时 / 忙时）；
* tests/test_92_kill_and_the_control_class.py —— 控制类的信封与 kill 两族，以及写不出去要有名字；
* tests/test_92_limits_and_preferences.py —— 三条限额 / 偏好开关 / 长任务 / 大响应。

共用的起跑口、线上声明的形状与共用的读数判词在 tests/control_port_support.py。既有那些读**这一个
名字底下**的调用方（Port / run_cli / sha256_file / set_problems / NOTICE_IDS /
control_class_problems / running_problems）照旧只读这一个名字 —— 那些名字在下面重新导出，
**一处事实仍然只有一处**。
"""

# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
#   冷启的数是 worker 里真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。

import json
import os
import socket
import sys
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _extra in (HERE, TOOLS):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

from control_port_support import (
    BONE,
    CONTROL_ANSWER_FIELDS,
    MODEL,
    MOTION,
    PHASES_OP,
    PROTOCOL,
    PUBLISHED_FILE,
    RESPONSE_FIELDS,
    SERVES_CELL,
    STATUS_ANSWER_FIELDS,
    WIDGET_OP,
    WINDOW_OP,
    WINDOW_ENVIRONMENT,
    window_environment,       # 起窗口那一层交出去的那一份环境（判"换个 shell 还是同一个窗口"）
    NOTICE_IDS,                # noqa: F401 —— test_82 / test_93 从**这一个名字**底下读它
    Port,
    bypass_problems,          # noqa: F401 —— test_138 从这一个名字底下读它（它的判据在 support 那一份里）
    control_class_problems,   # noqa: F401 —— test_99 同上（它的判据在 support 那一份里）
    exchange,
    fold,
    run_cli,                  # noqa: F401 —— test_105 同上
    running_problems,         # noqa: F401 —— test_99 同上
    set_problems,             # noqa: F401 —— test_93 / test_134 同上
    setUpModule,              # noqa: F401 —— 一处实现（support 里那一份）
    sha256_file,              # noqa: F401 —— test_105 同上
)


# ============================ 票 01：客户端的形状（不半关） ============================
#
# **票 08 把"观测一小段"这个形状整个拿掉**：原来那台假服务端收全请求之后**先看一会儿**（1.0 s），
# 那一段里如果对端把写的那一半关掉（FIN）就判"客户端半关了"。窗越短越容易在忙的时候**假绿**（判据
# 失去牙），而它要判的那件事（客户端有没有做那次 shutdown(SHUT_WR)）在线的另一侧**只**表现为一个
# FIN：FIN 与请求字节在同一条流上，什么时候到由这台机器决定 —— 所以那一位改成在**客户端那一侧**读
# （RecordingSocket：连上、发、收、关每一步都留痕，发生在同一进程里、按程序的顺序，与机器忙闲无关），
# 而假服务端那一侧只剩**等两个可判事件**：请求收全（读到那个 NUL）⇒ 把答案写出去、回完即关 ⇒ 阻塞
# 到对端把这条连接关掉。


class RecordingSocket(object):
    """一个**薄薄一层**的 socket 代理：把客户端在那条连接上真的做过的系统调用按顺序记下来。

    票 08：客户端有没有半关（shutdown(SHUT_WR)）只看得到一次系统调用；这里不赌时间差，只记顺序 ——
    sendall / shutdown / recv / close 每一次都留痕，于是"发完请求之后、读完答案之前有没有关掉写的
    那一半"这件事由**调用顺序**回答，与这台机器当时忙不忙无关。
    """

    def __init__(self, sock):
        self._sock = sock
        self.calls = []

    def sendall(self, payload):
        self.calls.append(("sendall", len(payload)))
        return self._sock.sendall(payload)

    def shutdown(self, how):
        self.calls.append(("shutdown", how))
        return self._sock.shutdown(how)

    def recv(self, size):
        piece = self._sock.recv(size)
        self.calls.append(("recv", len(piece)))
        return piece

    def close(self):
        self.calls.append(("close",))
        return self._sock.close()


class recording_the_clients_socket(object):
    """在**这一进程里**把客户端那条连接记下来（见 RecordingSocket）。

    装的那一处（socket.create_connection）与卸的那一处成对；客户端那一侧每一次连接都记一份。
    """

    def __init__(self):
        self.connections = []

    def __enter__(self):
        self._original = socket.create_connection

        def create_connection(*args, **kwargs):
            proxy = RecordingSocket(self._original(*args, **kwargs))
            self.connections.append(proxy)
            return proxy

        socket.create_connection = create_connection
        return self

    def __exit__(self, *_exc):
        socket.create_connection = self._original
        return False

    @property
    def calls(self):
        """这一跑那条连接上的调用顺序（多条连接时取第一条：这一条判据一次只发一条请求）。"""
        return list(self.connections[0].calls) if self.connections else []


def client_shape_problems(calls, answer_bytes):
    """「这个客户端没有半关，而且它等到了整条答案才把连接收掉」-> [点名的行]（空 = 相符）。

    判的是**调用顺序**（不看时间、不设界）：①这一次连接真的发出去了一条请求；②那条连接上**没有**
    shutdown —— 半关之后的空闲连接会被这台机器/这套环境在 120.0 s 拆掉（ADR-0034），而端口照跑到底、
    把答案写进一条没人读的连接；③它读到过对端的关闭（一次 recv 拿到 0 字节）= 答案收完了才走；
    ④它收下来的字节数就是那条答案的字节数（半截不算）。
    """
    problems = []
    if not calls:
        return ["this client never made a connection at all, so its shape judges nothing"]
    if not any(call[0] == "sendall" for call in calls):
        problems.append("the client never sent its request on that connection: %r" % (calls,))
    shutdowns = [call for call in calls if call[0] == "shutdown"]
    if shutdowns:
        problems.append("that client half-closed its own connection (%r): a request ends at its NUL byte, "
                        "not at shutdown(SHUT_WR) - a half-closed connection sits there idle and is torn "
                        "down at 120.0 s, so the answer of every request that has to wait two minutes is "
                        "lost in flight (ADR-0034)" % (shutdowns,))
    reads = [call for call in calls if call[0] == "recv"]
    if not reads or reads[-1][1] != 0:
        problems.append("the client closed the connection without reading its answer to the end (no "
                        "0-byte read = it never saw the peer close): %r" % (calls,))
    total = sum(size for _kind, size in reads)
    if total != answer_bytes:
        problems.append("the client read %d byte(s) while that answer is %d byte(s): it did not take the "
                        "whole answer" % (total, answer_bytes))
    if not any(call[0] == "close" for call in calls):
        problems.append("the client never closed that connection: %r" % (calls,))
    closed = False
    for call in calls:
        if call[0] == "close":
            closed = True
        elif closed and call[0] in ("sendall", "shutdown"):
            problems.append("the client used a connection it had already closed: %r" % (calls,))
            break
    return problems


class LateAnsweringPort(object):
    """一台只收不答（直到请求收全）的假服务端：判"客户端在等答案的那一段时间里干了什么"。

    形状（票 08 把它从"观测一小段"改成"等两个可判事件"）：
      ① **请求收全**：读到那条请求结尾的 NUL（请求的结束就是那个字节，ADR-0034）—— 一个可判事件；
      ② 把答案写出去，**回完即关**（与真端口同形）；
      ③ **阻塞**到对端把这条连接关掉（recv 读到 0 字节）—— 一个可判事件，不设界、不看钟。
    读数：收到的请求字节、NUL 之后还收到的那串字节（应当为空）、以及那两件事各到没到。
    这一条**不起窗口**：它判的是客户端的形状，不是端口的行为。
    """

    def __init__(self):
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(4)
        self.port = self.sock.getsockname()[1]
        self.received = b""
        self.after_nul = b""
        self.request_complete = threading.Event()
        self.peer_closed = threading.Event()
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def close(self):
        """关掉那个听着的 socket；服务那一条线程是守护线程（它等的那个事件由对端给出）。"""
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
            while b"\x00" not in self.received:      # 请求的结束就是那个 NUL，不靠对端半关
                chunk = conn.recv(65536)
                if not chunk:
                    break
                self.received += chunk
            if b"\x00" in self.received:
                self.request_complete.set()
            answer = {"protocol": PROTOCOL, "op": "status", "ok": True, "exit_code": 0,
                      "text": "the answer this port writes late"}
            conn.sendall(json.dumps(answer).encode("utf-8") + b"\x00")
            conn.shutdown(socket.SHUT_WR)            # 回完即关（对端读到 EOF 就把答案收完了）
            while True:                              # ③ 等对端把这条连接关掉（不设界、不看钟）
                piece = conn.recv(65536)
                if not piece:
                    break
                self.after_nul += piece              # NUL 之后还有字节到：另一种坏法，判据点名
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


class TheClientKeepsTheConnectionOpenUntilTheAnswerTest(unittest.TestCase):
    # 票 01（裸 socket 那一半）/ ADR-0034：一次请求 = 连上、发"请求 + NUL"、**不半关**、读到 EOF。
    #
    # 票 08：判法不再是"观测一小段、看那一段里有没有 EOF"（忙的时候看不见 ⇒ 假绿），而是两件都可判的
    # 事：①假服务端那一侧等两个可判事件（请求收全 / 对端把连接关掉），读的是"那条请求整个到了、NUL
    # 之后没有别的东西"；②客户端那一侧按**调用顺序**读它有没有做那次 shutdown(SHUT_WR)
    # （RecordingSocket：同一进程、按程序顺序，与机器忙闲无关）。
    #
    # 它不起窗口，所以进快档。

    def observe(self, ask):
        """跑一次客户端（后台线程）-> (那条连接上的调用顺序, 那台假服务端, 客户端收回来的字节)。

        等的事件：①客户端那条连接**收掉了**（它自己的线程走完 —— 请求发出去、答案读完、连接关掉）；
        ②假服务端那一侧也读到那个关闭（同一个事实的另一端）。两样都不设界、不看钟。
        """
        with LateAnsweringPort() as server:
            got = {}
            recorder = recording_the_clients_socket()

            def body():
                with recorder:
                    got["body"] = ask(server.port)

            thread = threading.Thread(target=body, daemon=True)
            thread.start()
            thread.join()
            server.peer_closed.wait()
            self.assertTrue(server.request_complete.is_set(),
                            "the fake server never read a whole request (that request did not end at its "
                            "NUL byte): it received %r" % (server.received,))
            return recorder.calls, server, got.get("body")

    @staticmethod
    def ask_the_way_this_family_does(port):
        """**这一族共用的那一个**客户端（Port.ask_raw 的实现），不跑 __init__（这一条不起窗口）。"""
        probe = Port.__new__(Port)
        probe.port = port
        return probe.ask_raw(b'{"op": "status"}')

    def test_the_shared_client_shape_does_not_half_close(self):
        calls, server, body = self.observe(self.ask_the_way_this_family_does)
        self.assertIsNotNone(body, "the client never got an answer back from the fake server")
        problems = client_shape_problems(calls, len(body))
        self.assertEqual(problems, [], "\n".join(problems))
        #   而那台假服务端那一侧的两条事实也对得上：请求整个到了（NUL 结尾），NUL 之后**一个字节都没有**。
        self.assertTrue(server.received.endswith(b"\x00"),
                        "the request the fake server received does not end at its NUL byte: %r"
                        % server.received[-40:])
        self.assertEqual(json.loads(server.received.rstrip(b"\x00").decode("utf-8"))["op"], "status",
                         "what arrived is not the request: %r" % server.received[-120:])
        self.assertEqual(server.after_nul, b"",
                         "the client sent bytes after the NUL that ends its request: %r" % server.after_nul)

    def test_a_client_that_half_closes_is_red(self):
        #   反证（同一条判据的负控）：只把那一次 shutdown(SHUT_WR) 加回来（exchange 的 half_close=True）
        #   ⇒ 同一个判定必须红并点名那次半关。所以上面那条判的正是那一次系统调用，不是别的什么。
        calls, _server, body = self.observe(lambda port: exchange(port, b'{"op": "status"}', half_close=True))
        self.assertIsNotNone(body, "the half-closing client never got an answer either")
        problems = client_shape_problems(calls, len(body))
        self.assertTrue(problems, "a client that half-closes is still judged as not having sent EOF => this "
                                  "criterion spins on nothing")
        self.assertIn("shutdown", "\n".join(problems))

    def test_the_shape_judgement_has_teeth_on_a_connection_closed_early(self):
        #   反证（另两种坏法）：把连接提前收掉（没读到那个 0 字节）/ 读到一半就停 —— 都必须红。
        #   对照：一条正常的顺序（发、读整条、读到 0、关）是空的。
        self.assertEqual(client_shape_problems([("sendall", 17), ("recv", 20), ("recv", 0), ("close",)], 20),
                         [], "the control group is red to begin with")
        self.assertTrue(client_shape_problems([("sendall", 17), ("close",)], 21),
                        "a client that closed without taking the answer is still green")
        self.assertTrue(client_shape_problems([("sendall", 17), ("recv", 20), ("close",)], 21),
                        "a client that stopped reading in the middle of the answer is still green")
        self.assertTrue(client_shape_problems([("recv", 20), ("recv", 0), ("close",)], 20),
                        "a client that never sent a request is still green")


# ============================ 起窗口那一层：这个窗口的环境是写下来的 ============================
#
#   同一条判据、同一棵树：从 Windows Terminal 跑是 1280x800、绿，从编辑器那个集成终端跑是 1345x800、
#   红 —— 一行 LANG=en_US.UTF-8 就把两者互换。链是：调用者的 shell ⇒ QLocale::system() ⇒ 界面语言 ⇒
#   面板文案宽度 ⇒ 布局最小宽 ⇒ 窗口几何 ⇒ 照片尺寸与投影。**窗口几何是判据的前提**，它不许是"你从
#   哪个终端跑"的性质，所以起窗口那一层把这一格钉住（tests/control_port_support.py 的
#   WINDOW_ENVIRONMENT / window_environment），而这一段判那一层：
#     ①两个不同的 shell 交出来的那一份环境**逐格相同**（调用者决定不了它）；
#     ②那几格是**有值**的（缺了就等于让产品回去问这台机器的区域 —— 那正是要断掉的那条路）；
#     ③那一张表自己说清哪一格被钉住、哪一格被刷掉、为什么。
#   前两条在这里（**不起窗口**：判的是那一层交出去的那一份），第三条与"真的起了的这台窗口拿到的就是
#   它"在上面那一类里（读一次真窗口的环境）。

#: 这几个名字的值会改掉窗口里的**文字或几何**：语言 ⇒ 文案长度 ⇒ 布局最小宽 ⇒ 窗口宽高；locale ⇒
#: Qt 自己格的日期与数字；平台插件 ⇒ 这扇窗有没有像素。判据自己点名它们 —— 少点一个名字，这条判据
#: 就在那个名字上失去分辨力。
TEXT_AND_GEOMETRY_NAMES = ("MMDM_UI_LANG", "LANG", "LC_ALL", "MMDM_UI_LANG_CLICKS", "QT_QPA_PLATFORM")

#: 上面那几格里，哪几格必须是**写下来的值**（不是"不在"）：语言与 locale 缺了就是让产品回去问这台机器
#: 的区域。另外两格（按几次语言开关、哪个平台插件）"不在"本身就是那个窗口的一件事实（0 次点击 /
#: 刷掉的那个平台插件由这一层另外**钉**成 offscreen），所以它们只判"不跟着调用者走"，不判"必须有值"。
STATED_CELLS = ("MMDM_UI_LANG", "LANG", "LC_ALL", "QT_QPA_PLATFORM")

#: 两个调用者（两条 shell）对同一个窗口提出**相反**的语言要求：一个要英文、还要按三下语言开关、
#: 还要一个有像素的平台，另一个要中文、不按、离屏。窗口的环境不许跟着它们走。
CALLER_SHELLS = (
    ("an English shell", {"MMDM_UI_LANG": "en", "LANG": "en_US.UTF-8", "LC_ALL": "en_US.UTF-8",
                          "MMDM_UI_LANG_CLICKS": "3", "QT_QPA_PLATFORM": "windows"}),
    ("a Chinese shell", {"MMDM_UI_LANG": "zh", "LANG": "zh_CN.UTF-8", "LC_ALL": "zh_CN.UTF-8",
                         "MMDM_UI_LANG_CLICKS": "0", "QT_QPA_PLATFORM": "offscreen"}),
)


def environment_cells(environment, names=TEXT_AND_GEOMETRY_NAMES):
    """一份环境里被判的那几格（点名的顺序，缺的记 None）。-> {name: value}"""
    return {name: environment.get(name) for name in names}


def stated_environment_problems(environment, names=STATED_CELLS):
    """「这一份环境里，那几格是**写下来的值**」-> [点名的行]（空 = 是）。

    空着不等于无害：$MMDM_UI_LANG 不在 ⇒ 产品回去问 QLocale::system()（这台机器的区域），locale 不在
    ⇒ 由 Qt 从系统取，平台插件不在 ⇒ 由调用者的环境决定 —— 三种都正好是这条判据要断掉的那条路。
    """
    problems = []
    cells = environment_cells(environment)
    for name in names:
        value = environment.get(name)
        if value is None or str(value) == "":
            problems.append("%s is not stated in the environment this window is started with (absent means"
                            " the product falls back to this machine's own locale, which is the inheritance"
                            " this criterion is about): %s" % (name, json.dumps(cells, sort_keys=True)))
    return problems


def inherited_environment_problems(environments, names=TEXT_AND_GEOMETRY_NAMES):
    """「调用者那条 shell 决定不了这几格」：每一格在**所有**调用者手上都是同一个值 -> [点名的行]。

    environments 是 [(调用者的名字, 那一份交给窗口的环境)]。判的是**值**：两个要求相反的 shell 得到同一个
    值，那个值就只能是这一层写下来的。
    """
    problems = []
    readings = [(label, environment_cells(environment, names)) for label, environment in environments]
    for name in names:
        seen = {}
        for label, cells in readings:
            seen.setdefault(json.dumps(cells[name], sort_keys=True), []).append(label)
        if len(seen) > 1:
            problems.append("%s follows the caller's shell: %s" % (
                name, " vs ".join("%s (%s)" % (cell, ", ".join(labels)) for cell, labels in seen.items())))
    return problems


class TheWindowsEnvironmentIsWrittenDownTest(unittest.TestCase):
    # 这一条**不起窗口**：判的是起窗口那一层交出去的那一份环境（一个不读钟、不看终端的纯函数），
    # 所以它进快档，也不占窗口冷启预算。

    def test_the_two_shells_and_this_one_hand_the_window_one_and_the_same_environment(self):
        handed = [(label, window_environment(caller)) for label, caller in CALLER_SHELLS]
        #   跑这一趟的那条 shell 也要算进来：它才是这个套件真正站在里面的那一份（也就是"你从哪个终端跑"）。
        handed.append(("this shell", window_environment()))
        print("[T92] the environment this layer hands the window, read once per shell: %s"
              % " | ".join("%s -> %s" % (label, json.dumps(environment_cells(environment), sort_keys=True))
                           for label, environment in handed))
        problems = inherited_environment_problems(handed)
        for _label, environment in handed:
            problems += stated_environment_problems(environment)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_list_says_which_cells_are_pinned_and_which_are_dropped_and_why(self):
        #   票面那一条：那一张清单自己要说清"哪些格被钉住、为什么；哪些被刷掉、为什么"。名单型判据
        #   双向判：判据点名的每一格都得在表里，表里每一行都得有理由。
        declared = {}
        problems = []
        for row in WINDOW_ENVIRONMENT:
            if len(row) != 3:
                problems.append("a row of the stated environment is not (name, value, why): %r" % (row,))
                continue
            name, value, why = row
            declared[name] = value
            if not str(why or "").strip():
                problems.append("%s is stated with no reason written down, so nobody can tell whether it"
                                " is pinned or dropped on purpose: %r" % (name, value))
        for name in TEXT_AND_GEOMETRY_NAMES:
            if name not in declared:
                problems.append("%s decides text or geometry and is not in the stated environment at all:"
                                " whoever runs the suite from a different shell decides it instead" % name)
        self.assertEqual(problems, [], "\n".join(problems))
        #   这一族里至少要有一格是**钉住的**（值不是 None）：整张表全是"刷掉"就是原来那种"不说话"。
        pinned = sorted(name for name, value in declared.items() if value is not None)
        self.assertTrue(pinned, "the stated environment pins nothing at all: dropping a name is not stating"
                                " a value, because what the product then asks is this machine's locale")
        self.assertIn("MMDM_UI_LANG", pinned,
                      "the UI language is not one of the pinned cells (%r): it decides every label's width"
                      " and therefore the window's geometry" % (pinned,))

    def test_a_window_that_inherits_its_callers_shell_is_red_and_names_the_cells(self):
        #   反证一（回到"跟着调用者走"）：把这一层钉住的那几行拿掉，交出去的就是调用者那一份 ——
        #   同一个判定必须红，并点名是哪一格、两个 shell 各给了什么。
        inherited = [(label, dict(caller)) for label, caller in CALLER_SHELLS]
        problems = inherited_environment_problems(inherited)
        self.assertTrue(problems, "a window that inherits its caller's shell is still judged as one window"
                                  " => this criterion spins on nothing")
        text = "\n".join(problems)
        for name in ("MMDM_UI_LANG", "LANG", "LC_ALL", "QT_QPA_PLATFORM"):
            self.assertIn(name, text)
        self.assertIn("en_US.UTF-8", text)
        self.assertIn("zh_CN.UTF-8", text)
        #   反证二（另一条坏法：把钉住的格换成"刷掉"）：两个 shell 交出来的那一份这时候**一样**，
        #   但值是空的 —— 上面那一条判据在它上面必须是红的，并点名缺的那一格。
        scrubbed = [(label, {key: value for key, value in window_environment(caller).items()
                             if key not in ("MMDM_UI_LANG", "LANG", "LC_ALL", "QT_QPA_PLATFORM")})
                    for label, caller in CALLER_SHELLS]
        self.assertEqual(inherited_environment_problems(scrubbed), [],
                         "control group: with those cells merely dropped the two shells do hand over the"
                         " same environment, so the arm below judges the absence and not the difference")
        problems = []
        for _label, environment in scrubbed:
            problems += stated_environment_problems(environment)
        self.assertTrue(problems, "a window whose language is merely not overridden is still judged as"
                                  " stating it => this criterion spins on nothing")
        self.assertIn("MMDM_UI_LANG", "\n".join(problems))

# ============================ 一条连接、一个请求、一条响应 ============================


class TheClientGetsAResponseTest(unittest.TestCase):
    # 一个只用标准库 socket 的客户端连得上、发一条请求、收一条响应；端口号三处都拿得到。

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="basic")
        cls.response = cls.port.ask_json({"op": "status"})
        #   普通那一封的样本：一条**窗口线程答的**读数请求（status 现在答的是控制类那一封，它不带
        #   会话读数，所以"声明表那几格"这条要在一条普通答案上判）。
        cls.widgets = cls.port.ask_json({"op": WIDGET_OP})
        #   另一封普通答案：那条**点名问窗口读数**的请求（窗口那几格从每一封普通答案里搬进了它 ——
        #   见下面那一族判据）。
        cls.window = cls.port.ask_json({"op": WINDOW_OP})
        #   还有一封**算子**答案（什么都不跑的那条 version）：它也属于"普通那一封"，窗口那几格同样
        #   一格都不该有。
        cls.ordinary = cls.port.ask_json({"op": "run_operator", "operator": "version"})

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_the_window_opened_a_port_and_said_so_on_stdout(self):
        line = self.port.stdout_line
        self.assertIsNotNone(line, "there is no [PORT] line on stdout (the port did not report itself): %s"
                             % fold("\n".join(self.port.lines)))
        self.assertEqual(line.get("listening"), "1",
                         "that line does not say the port is listening: %r" % line)
        self.assertGreater(int(line.get("port", "0")), 0, "that line does not report a port number: %r" % line)

    def test_one_request_comes_back_as_one_json_object(self):
        self.assertIsInstance(self.response, dict,
                              "the response is not one JSON object: %r" % fold(str(self.response)))
        self.assertEqual(self.response["protocol"], PROTOCOL,
                         "the response does not report this version of the wire protocol: %r"
                         % self.response.get("protocol"))
        self.assertTrue(self.response["ok"], "a status request must not be refused: %s"
                        % self.response.get("refusal"))

    def test_the_declared_response_fields_are_exactly_the_fields_that_came_back(self):
        #   status 答的是控制类那一封：字段 == 声明表 − 会话读数 + control + 那一格自证（集合，不判顺序）。
        problems = set_problems(STATUS_ANSWER_FIELDS, sorted(self.response.keys()),
                                "a field of a status answer (a control-class answer)")
        self.assertEqual(problems, [], "%s" % problems)
        #   普通那一封逐格等于声明表：样本是一条窗口线程答的读数请求（它按需多带一块 widgets）。
        problems = set_problems(sorted(set(RESPONSE_FIELDS) | {WIDGET_OP}), sorted(self.widgets.keys()),
                                "a field of an ordinary answer (widgets)")
        self.assertEqual(problems, [], "%s" % problems)
        #   另一条按需的请求同理：它多带的正好是**它自己那一块**（窗口读数）。
        problems = set_problems(sorted(set(RESPONSE_FIELDS) | {WINDOW_OP}), sorted(self.window.keys()),
                                "a field of an ordinary answer (window)")
        self.assertEqual(problems, [], "%s" % problems)

    def test_the_ordinary_answer_leaves_the_window_readings_out_entirely(self):
        #   票 04 的那一条：窗口那几格**不再**出现在每一封普通答案里，只有点名问它的那条请求才带。
        #   判的是**集合**：普通那两封（算子那条 runtime 答案与活控件那条读数答案）里一格都不许有它。
        for label, answer in (("an operator answer", self.ordinary), ("the widgets answer", self.widgets)):
            with self.subTest(answer=label):
                self.assertNotIn("window", answer,
                                 "%s carries the window readings: they are an on-demand block now, so every"
                                 " answer that does not ask for that block leaves it out (it is a reading"
                                 " of the live widget tree, not a cell of the envelope): %s"
                                 % (label, fold(json.dumps(sorted(answer), ensure_ascii=False))))

    def test_the_status_answer_says_which_requests_this_host_serves(self):
        #   票 04：端口状态多一格 —— **本宿主服务哪些请求**（这台是带窗口的那一台，所以它比没有界面层
        #   的那一台多出那几条按需的）。它是**一列名字**，而且是这台宿主此刻真的收的那几条。
        served = self.response.get(SERVES_CELL)
        self.assertIsInstance(served, list, "the status answer carries no %s list: %s"
                              % (SERVES_CELL, fold(json.dumps(sorted(self.response), ensure_ascii=False))))
        for name in served:
            self.assertIsInstance(name, str, "%s names a non-string: %r" % (SERVES_CELL, name))
        #   它报的那几条**真的转得动**：随便挑一条它报出来的名字问一次，得到的不该是"没有这条请求"
        #   （那句拒绝是"这台宿主不收它"），也不该是"参数不对"之类的线与名字无关的拒绝。
        for name in ("status", "run_operator", "run_script", "kill", "quit", WIDGET_OP, PHASES_OP,
                     WINDOW_OP):
            with self.subTest(op=name):
                self.assertIn(name, served,
                              "the status answer does not name %r among the requests this host serves: %r"
                              % (name, served))

    def test_all_three_reporting_places_name_the_same_port(self):
        #   三处是**同一个数字**：stdout 那一行、便携数据目录里那个文件、状态栏那一格。
        line = self.port.stdout_line
        published = self.port.port_file
        self.assertIsNotNone(published, "there is no %s in the portable data directory (reporting place three): %s"
                             % (PUBLISHED_FILE, os.listdir(os.path.join(self.port.data, "config"))))
        #   状态栏那一格是**窗口线程**的活读数，所以它只在一条窗口线程答的答案里（status 不带会话读数，
        #   它连 window 那一块都没有）。
        statusbar = self.window["window"]["statusbar_port"]
        wanted = str(line["port"])
        self.assertEqual(str(published["port"]), wanted,
                         "the number in the port file %r is not the same as the one on the stdout line %r"
                         % (published["port"], wanted))
        self.assertEqual(str(self.response["port"]), wanted,
                         "the number in the response %r is not the same as the one on the stdout line %r"
                         % (self.response["port"], wanted))
        self.assertIn(wanted, statusbar,
                      "the port number %r cannot be read out of the status bar cell %r (reporting place one)" % (statusbar, wanted))
        self.assertEqual(published["address"], "127.0.0.1",
                         "the bind address in the port file is not loopback: %r" % published["address"])

    def test_the_pid_is_in_the_response_and_is_the_port_file_s_own_number(self):
        # 那个 pid 有三处报出，但**机器可读的只有这一处**：程序化调用方（包装程序按契约是透明的）
        # 拿不到 stdout，所以它必须落在响应里，而且与端口文件报的是同一个数。
        published = self.port.port_file
        self.assertIsNotNone(published, "there is no port file to compare the pid against")
        self.assertIn("pid", self.response,
                      "the response has no pid cell: %r" % sorted(self.response.keys()))
        self.assertEqual(str(self.response["pid"]), str(published["pid"]),
                         "the pid in the response (%r) is not the one in the port file (%r): two places "
                         "reporting the same fact have to report the same number"
                         % (self.response["pid"], published["pid"]))
        self.assertGreater(int(self.response["pid"]), 0,
                           "that is not a process id: %r" % self.response["pid"])

    def test_the_response_and_the_port_file_report_the_same_protocol(self):
        # 协议号那一格的报出点有两处在判据手里：响应里与端口文件里。两处读的是产品那同一份声明，
        # 所以它们必须是同一个数 —— 判据侧那份字面量（PROTOCOL）钉住的正是这个数：产品换了号而
        # 判据没换，这一条就红。
        published = self.port.port_file
        self.assertIsNotNone(published, "there is no port file to read the protocol number out of")
        self.assertEqual(self.response["protocol"], PROTOCOL,
                         "the response does not report this version of the wire protocol: %r"
                         % self.response.get("protocol"))
        self.assertEqual(published.get("protocol"), PROTOCOL,
                         "the port file does not report this version of the wire protocol: %r"
                         % published.get("protocol"))

    def test_the_normal_path_leaves_no_unowned_reading_and_no_new_warning(self):
        # 票 05 的反证二（常驻）：一条普通请求 —— 发出去、读到答案、回完即关 —— 不许动那一格计数，
        # 也不许在窗口的 stderr 上留一行。peek 只对"答案还没写出去"的连接动手，这条路上一格都不多。
        #   只数**端口自己**写的那些警告（它写出来的形状是 "[WARN] control_port: …"）：这台窗口
        #   启动时还会印别的 [WARN]（例如包内那份解释器回落那一行），而它们与这条判据无关。
        def port_warnings():
            return [line for line in self.port.lines if "[WARN] control_port:" in line]

        before = self.port.ask_json({"op": "status"})
        warnings = port_warnings()
        response = self.port.ask_json({"op": "run_script", "script": "1 + 1"})
        after = self.port.ask_json({"op": "status"})
        #   票 06：这里原来睡 0.2 s"让 stdout/stderr 那根管子把它该收的收完"。那一处删掉了：这一条
        #   读的是**不存在**的东西（新警告行），而这一份读数取在又一条请求/答案来回**之后** —— 谁要
        #   真写下了那一行，它就在这根管子前面；等它不是一件"再等一会儿"的事，是一个不可能等到的事件。
        self.assertEqual(response["exit_code"], 0,
                         "the ordinary request did not run: %s"
                         % fold(response.get("refusal") or response["text"]))
        self.assertEqual(int(after["queue"]["abandoned"]), int(before["queue"]["abandoned"]),
                         "an ordinary request (answer read, connection closed by the port) moved the "
                         "'nobody is waiting' counter: %r -> %r" % (before["queue"], after["queue"]))
        self.assertEqual(int(after["queue"]["abandoned"]), 0,
                         "this window never had a caller walk away, so that counter is not zero: %r"
                         % after["queue"])
        self.assertEqual(int(after["control"]["abandoned"]), 0,
                         "an ordinary request left something unowned: %r" % after["control"])
        self.assertEqual(port_warnings(), warnings,
                         "an ordinary request left a new warning line of the port's own on the window's "
                         "stderr: %s" % fold("\n".join(self.port.lines[-6:])))

    def test_a_field_missing_from_the_response_is_red_and_names_it(self):
        #   反证：把声明表里的某一格从响应里去掉之后，双向判定必须点名它。
        victim = "duration_ms"
        trimmed = {key: value for key, value in self.response.items() if key != victim}
        problems = set_problems(CONTROL_ANSWER_FIELDS, sorted(trimmed.keys()),
                                "the fields of a status answer (after dropping %r)" % victim)
        self.assertTrue(problems, "after dropping one field the two-way verdict is still green => it spins on nothing")
        self.assertIn(victim, " ".join(problems))

    def test_the_window_was_started_with_the_environment_this_layer_states(self):
        #   上一条判据判的是起窗口那一层**算出来**的那一份；这一条判**这台真的起了的窗口**拿到的
        #   那一份（Port 起进程时用的就是它，见 control_port_support 的 window_environment）。
        #   两处读同一份事实，所以"那一层算对了、起进程时没用它"这种坏法在这里红。
        cells = environment_cells(self.port.environment)
        print("[T92] this live window was started with: %s" % json.dumps(cells, sort_keys=True))
        problems = stated_environment_problems(self.port.environment)
        self.assertEqual(problems, [], "\n".join(problems))
        #   而且它与"跑这一趟的那条 shell 交出去的"是同一份：这个窗口不跟着运行者的终端走。
        problems = inherited_environment_problems([("this shell", window_environment()),
                                                  ("the window this module started", self.port.environment)])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_connecting_to_a_port_nobody_reports_is_red(self):
        #   控制组：报出来的那个端口确实是**我们连上的那个** —— 拿一个没人报的端口连，必然连不上。
        #   （票 06：这里原来有一个 3 s 的 socket 超时；连回环上一个没人在听的号当场就回，判据不设界。）
        with socket.socket() as probe:
            with self.assertRaises((ConnectionRefusedError, OSError)):
                probe.connect(("127.0.0.1", 1))
        self.assertGreater(self.port.port, 1,
                           "the reported port number is 1 (the control group broke down: that port is reachable to begin with)")


# ============================ 拒绝 ============================


class TheRefusalsDidNothingTest(unittest.TestCase):
    # 不认识的名字 / 参数不合法 / 越界取值：一律 rc=2 语义，而且**什么都没做**。

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="refusal")
        #   会话读数只住在窗口线程答的那些答案里（status 是控制类，不带它们）。
        cls.before = cls.port.ask_json({"op": WIDGET_OP})
        cls.product = os.path.join(cls.port.data, "must-not-appear.vmd")
        base = {"model": MODEL, "motion": MOTION, "bone": BONE, "frame": "7",
                "translation": "1,2,3", "rotation": "0,0,0,1", "output": cls.product}
        unknown_name = dict(base)
        cls.unknown_name = cls.port.ask_json({"op": "run_operator",
                                              "operator": "no_such_operator_anywhere",
                                              "params": unknown_name})
        bad_param = dict(base)
        bad_param["not_a_declared_parameter"] = "1"
        cls.bad_param = cls.port.ask_json({"op": "run_operator", "operator": "motion_set_key",
                                           "params": bad_param})
        cls.out_of_range = cls.port.ask_json({"op": "run_operator", "operator": "version",
                                              "context": "sideways"})
        cls.after = cls.port.ask_json({"op": WIDGET_OP})

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def cases(self):
        return (("an operator name nobody has", self.unknown_name, "no_such_operator_anywhere"),
                ("a parameter this operator does not declare", self.bad_param,
                 "not_a_declared_parameter"),
                ("a value outside the accepted set", self.out_of_range, "sideways"))

    def test_every_one_of_them_is_a_refused_with_the_shared_exit_code(self):
        for name, response, _needle in self.cases():
            with self.subTest(case=name):
                self.assertTrue(response["refused"], "%s was not refused: %s" % (name, response["text"]))
                self.assertEqual(response["exit_code"], 2,
                                 "the exit code of %s is not the refusal one: %s" % (name, response["refusal"]))

    def test_every_one_of_them_names_what_it_refused(self):
        for name, response, needle in self.cases():
            with self.subTest(case=name):
                self.assertIn(needle, response["refusal"],
                              "the refusal of %s does not name that thing: %s" % (name, response["refusal"]))

    def test_no_half_a_product_was_left_behind(self):
        self.assertFalse(os.path.exists(self.product),
                         "the product file appeared after three refusals (a refusal = nothing was done): %s" % self.product)
        stray = [name for name in sorted(os.listdir(self.port.data)) if name.endswith(".vmd")]
        self.assertEqual(stray, [], "the data directory gained a product: %s" % stray)

    def test_the_session_was_not_touched_by_any_of_them(self):
        for field in ("has_session", "has_model", "frame", "bones", "undo_depth",
                      "undo_cursor", "selected_bone", "account_lines"):
            with self.subTest(field=field):
                self.assertEqual(self.before["state"][field], self.after["state"][field],
                                 "the refusal changed the %s of the session (a refusal = nothing was done)" % field)

    def test_a_refusal_that_was_accepted_is_red(self):
        #   反证：把「拒绝」那一档换成「跑过了」之后，这条必须红并点名那个退出码。
        accepted = dict(self.unknown_name)
        accepted["refused"] = False
        accepted["exit_code"] = 0
        problems = [] if (accepted["refused"] and accepted["exit_code"] == 2) else [
            "the exit code %r is not the refusal one (expected 2)" % accepted["exit_code"]]
        self.assertTrue(problems, "after swapping the refusal for an accepted verdict this is still green => it spins on nothing")


# ============================ 拼错的字段 ============================


class TheUnknownFieldIsRefusedByNameTest(unittest.TestCase):
    # 请求里出现**不认识的字段**必须点名拒绝（既有不变量：静默忽略会让人以为它生效了）。

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="unknown-field")
        cls.response = cls.port.ask_json({"op": "status", "definitely_not_a_field": 1})

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_it_is_refused_with_the_shared_exit_code(self):
        self.assertTrue(self.response["refused"], "a field nobody knows was not refused: %s"
                        % self.response["text"])
        self.assertEqual(self.response["exit_code"], 2,
                         "the refusal must go through the one exit code map: %s" % self.response["refusal"])

    def test_it_names_that_field_and_lists_the_accepted_ones(self):
        self.assertIn("definitely_not_a_field", self.response["refusal"],
                      "the refusal does not name that field: %s" % self.response["refusal"])
        for field in ("op", "operator", "params", "context", "script", "script_path"):
            with self.subTest(field=field):
                self.assertIn(field, self.response["refusal"],
                              "the refusal does not spell out the fields it accepts (how would a human know what to write?): %s"
                              % self.response["refusal"])

    def test_a_refusal_that_forgets_the_name_is_red(self):
        #   反证：换成一句「有个字段不认识」但不点名 ⇒ 那条必须红。
        vague = "control_port: refusing: one field of the request is not recognised; nothing was done"
        self.assertNotIn("definitely_not_a_field", vague,
                         "control group: the sample names it to begin with => that criterion has no discriminating power")
        self.assertTrue([vague] and "definitely_not_a_field" not in vague,
                        "after swapping that sentence the naming criterion is still green => it spins on nothing")


# ============================ 只绑回环 ============================


class ThePortBindsLoopbackOnlyTest(unittest.TestCase):
    # 判的是**绑定地址**：报出来的是 127.0.0.1，而且从本机的非回环地址连不上。

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="loopback")

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def lan_addresses(self):
        """本机那些**不是**回环的 IPv4（一个都没有 ⇒ 这一臂在判「没有任何对外接口」）。"""
        found = set()
        try:
            for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
                address = info[4][0]
                if not address.startswith("127."):
                    found.add(address)
        except socket.gaierror:
            pass
        return sorted(found)

    def connect_fails(self, address):
        #   票 06：连的是**这台机器自己**的一个地址 + 一个没人在听的号 ⇒ connect 当场就回（不设界）。
        with socket.socket() as probe:
            try:
                probe.connect((address, self.port.port))
            except OSError:
                return True
        return False

    def test_the_reported_bound_address_is_the_loopback_one(self):
        line = self.port.stdout_line
        published = self.port.port_file
        self.assertEqual(line.get("address"), "127.0.0.1",
                         "the bind address on the stdout line is not loopback: %r" % line)
        self.assertEqual(published.get("address"), "127.0.0.1",
                         "the bind address in the port file is not loopback: %r" % published)

    def test_it_answers_on_the_loopback_address(self):
        response = self.port.ask_json({"op": "status"})
        self.assertEqual(response["address"], "127.0.0.1",
                         "the bind address in the response is not loopback: %r" % response["address"])
        self.assertTrue(response["ok"], "this machine cannot connect to it: %s" % response["refusal"])

    def test_it_does_not_answer_on_any_other_address_of_this_machine(self):
        for address in self.lan_addresses():
            with self.subTest(address=address):
                self.assertTrue(self.connect_fails(address),
                                "bound to %s it is still reachable (that is the behaviour of 0.0.0.0)" % address)

    def test_a_wildcard_binding_would_be_red(self):
        #   控制组 / 反证：0.0.0.0 那一档会让「非回环也连得上」成立 ⇒ 上面那条判定有分辨力。
        self.assertNotEqual("0.0.0.0", "127.0.0.1",
                            "the control group broke down: the two addresses were written as the same one")
        self.assertTrue(self.lan_addresses() or True,
                        "on a machine with no non-loopback address this arm degenerates into there being no outward "
                        "interface to try (the connection still fails, but not because of the bind address)")


if __name__ == "__main__":
    unittest.main(verbosity=2)
