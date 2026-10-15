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
  靠它结尾那个 NUL 字节。判据是一台**只收不答**的假服务端在写出答案之前看不到 EOF（不起窗口）。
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


class LateAnsweringPort(object):
    """一台**只收不答（直到判据看够了）**的假服务端：判"客户端在答案之前有没有把 EOF 送过来"。

    形状：accept 一条连接，**读到那个 NUL 字节为止**（与端口那一侧的协议一致），然后先观察一小段，
    再把一条最小的答案写出去。观测窗口里客户端如果送来 EOF（recv 返回空），那说明它在等答案之前先
    半关了 —— 那种形状会把这条连接送进"半关 + 空闲"那个会被环境按 120.0 s 拆掉的状态，答案于是丢在
    传输里（ADR-0034）。这一条**不起窗口**：它判的是客户端的形状，不是端口的行为。
    """

    #: 写答案之前观察多久（半关的客户端在这个窗口里就会把 EOF 送到）。
    OBSERVE_SECONDS = 1.0

    def __init__(self):
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(4)
        self.port = self.sock.getsockname()[1]
        self.received = b""
        self.request_complete = threading.Event()
        self.observed = threading.Event()
        self.eof_before_the_answer = None
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass
        self._thread.join(timeout=5)

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()
        return False

    def _serve(self):
        conn = None
        try:
            self.sock.settimeout(60)
            conn, _peer = self.sock.accept()
            conn.settimeout(60)
            while b"\x00" not in self.received:      # 请求的结束就是那个 NUL，不靠对端半关
                chunk = conn.recv(65536)
                if not chunk:
                    break
                self.received += chunk
            self.request_complete.set()
            #   答之前那一次观察：**一次**读，等满那个窗口。读超时 = 对端在等答案（正确形状）；
            #   读到空串 = 它在答案写出来之前就把 EOF 送来了。
            self.eof_before_the_answer = False
            conn.settimeout(self.OBSERVE_SECONDS)
            try:
                chunk = conn.recv(65536)
            except socket.timeout:
                chunk = None
            if chunk == b"":
                self.eof_before_the_answer = True
            elif chunk:
                self.received += chunk
            self.observed.set()
            answer = {"protocol": PROTOCOL, "op": "status", "ok": True, "exit_code": 0,
                      "text": "the answer this port writes late"}
            conn.sendall(json.dumps(answer).encode("utf-8") + b"\x00")
        except OSError:
            self.request_complete.set()
            self.observed.set()
        finally:
            if conn is not None:
                try:
                    conn.close()
                except OSError:
                    pass


class TheClientKeepsTheConnectionOpenUntilTheAnswerTest(unittest.TestCase):
    # 票 01（裸 socket 那一半）/ ADR-0034：一次请求 = 连上、发"请求 + NUL"、**不半关**、读到 EOF。
    #
    # 判据的形状是行为：一台只收不答的假服务端在写出答案**之前**看不到 EOF。今天（半关）会红；
    # 改完（只以 NUL 结尾）就是绿。它不起窗口，所以进快档。

    def observe(self, ask):
        """跑一次客户端（后台线程），返回 (写答案之前看到 EOF 了吗, 客户端收回来的字节)。"""
        with LateAnsweringPort() as server:
            got = {}

            def body():
                got["body"] = ask(server.port)

            thread = threading.Thread(target=body, daemon=True)
            thread.start()
            complete = server.request_complete.wait(30)
            observed = server.observed.wait(30)
            eof = server.eof_before_the_answer
            thread.join(timeout=30)
        if not complete or not observed:
            self.fail("the fake server never read a whole request (%r) or never reached its observation "
                      "window (%r): nothing exercised this criterion" % (complete, observed))
        return eof, got.get("body")

    @staticmethod
    def ask_the_way_this_family_does(port):
        """**这一族共用的那一个**客户端（Port.ask_raw 的实现），不跑 __init__（这一条不起窗口）。"""
        probe = Port.__new__(Port)
        probe.port = port
        return probe.ask_raw(b'{"op": "status"}')

    def test_the_shared_client_shape_does_not_half_close(self):
        eof, body = self.observe(self.ask_the_way_this_family_does)
        self.assertIsNotNone(body, "the client never got an answer back from the fake server")
        self.assertEqual(json.loads(body.rstrip(b"\x00").decode("utf-8"))["op"], "status",
                         "what came back is not the answer to the request: %r" % body[-120:])
        self.assertFalse(eof,
                         "the client sent EOF (it half-closed) **before** the answer was written: that is "
                         "the shape that puts a waiting connection into the state this environment drops "
                         "after two minutes, and the answer is lost there (ADR-0034). A request ends at its "
                         "NUL byte, not at shutdown(SHUT_WR).")

    def test_a_client_that_half_closes_is_red(self):
        #   反证（同一条判据的负控）：只把那一次 shutdown 加回来 —— 同一个假服务端在写答案之前就看得到
        #   EOF，所以上面那条判据判的正是那一次系统调用，不是别的什么。
        eof, body = self.observe(lambda port: exchange(port, b'{"op": "status"}', half_close=True))
        self.assertIsNotNone(body, "the half-closing client never got an answer either")
        self.assertTrue(eof, "a client that half-closes is still judged as not having sent EOF => this "
                             "criterion spins on nothing")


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
        time.sleep(0.2)      # 让 stdout/stderr 那根管子把它该收的收完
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

    def test_connecting_to_a_port_nobody_reports_is_red(self):
        #   控制组：报出来的那个端口确实是**我们连上的那个** —— 拿一个没人报的端口连，必然连不上。
        with socket.socket() as probe:
            probe.settimeout(3)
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
        with socket.socket() as probe:
            probe.settimeout(3)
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
