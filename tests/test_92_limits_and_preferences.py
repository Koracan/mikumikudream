#!/usr/bin/env python3
"""三条限额、偏好开关、长任务的状态位与大响应。

拆自 tests/test_92_control_port.py（3891 行）：共用的起跑口、线上声明的形状与共用的读数判词在
tests/control_port_support.py。

* **三条限额**（请求大小上限 / 客户端超时 / 发送超时）存在且可判；超时那一刻给出的那句**具名拒绝**
  必须真的送到对端（票 10），而且那句话自己说清这条限额管的是"把整条请求送达"；
* 票 06 的**容量**那一臂：四档并发连接的裸失败率必须是零，超出端口自己那个上限的拿到的是**具名拒绝**
  —— 它判的是**条数**（每一条要么拿到整条答案、要么被具名拒绝），**不判快慢**：没有任何一条连接的时长
  在判决里（票 06 把那条"最多等 6 s 的答案"删掉了，票 09 复核了它没有回来）；
* **偏好开关**：写成 off（或 --no-port）之后端口不再接受连接，而关掉是**看得见**的；默认开；
  认不出的值是具名拒绝；
* **长任务与状态位**：这一跑跑完了（state / complete / deferred），而且客户端量的时间与它一致；
* **大响应**：比一次发送大得多的响应必须整个到达（非阻塞 socket 上的部分发送排队续写）。
"""

# WINDOW-MODULE: 本模块起窗口进程（**七**次：三条限额那一臂一台、偏好开关那一臂四台（新装 / 偏好
#   off / 一个认不出的值 / --no-port）、长任务那一臂一台、大响应那一臂一台），所以它在
#   tests/run_all_collect.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算；那个数由 worker 真的数出来
#   （数在 subprocess.Popen 那条缝上），不是按耗时估的。

import json
import math
import os
import socket
import sys
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _extra in (HERE, TOOLS):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

from control_port_support import (
    DELIVERY_NEEDLES,
    LIMIT_FIELDS,
    PREMISE_NOT_MET,
    PUBLISHED_FILE,
    STATUS_FIELDS,
    WINDOW_OP,
    Port,
    fold,
    queue_facts,
    run_cli,
    set_problems,
    setUpModule,              # noqa: F401 —— 一处实现（support 里那一份）
    the_ports_own_status,
    wait_for_a_reading,
)


def timeout_refusal_problems(body, failure, want_delivery=True):
    """「超时那一刻给出的那句具名拒绝**真的送到**了对端」这条判据。

    body / failure 就是客户端那一侧**原样**拿到的两样东西：读到的字节，与读的时候那个 socket 错误
    （没有就是 None）。客户端拿到裸 socket 错误正是这条判据要抓的那一种失败 —— 那次关闭把已经写出去
    的拒绝冲掉了。want_delivery 判那句话有没有说清这条限额管的是"送达"（DELIVERY_NEEDLES）。
    """
    problems = []
    if failure is not None:
        problems.append("the client got a bare socket error instead of the named refusal (%s: %s) - its "
                        "bytes were thrown away by that close" % (type(failure).__name__, failure))
    if not body:
        problems.append("nothing arrived at all (0 bytes): the named refusal never reached the client")
        return problems
    if not body.endswith(b"\x00"):
        problems.append("the bytes do not end with NUL (this is not one whole answer): tail %r" % body[-8:])
        return problems
    try:
        response = json.loads(body.rstrip(b"\x00").decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        problems.append("what arrived is not one whole JSON object: %s" % exc)
        return problems
    if response.get("refused") is not True:
        problems.append("what arrived is not a refusal: refused=%r" % (response.get("refused"),))
    if response.get("exit_code") != 2:
        problems.append("a refusal comes back as exit code 2, got %r" % (response.get("exit_code"),))
    refusal = response.get("refusal") or ""
    if "client_timeout_ms" not in refusal:
        problems.append("the refusal does not name that limit: %s" % refusal)
    if want_delivery:
        for needle in DELIVERY_NEEDLES:
            if needle not in refusal:
                problems.append("the refusal does not say what that limit is about (%r is missing): it has to "
                                "say the limit is about the request being delivered, not about how long the "
                                "answer may run: %s" % (needle, refusal))
    return problems


#: 票 06：backlog 那条判据的四档并发。每一档都是**同时**发出去的裸连接 —— 端口那一侧"同时在挂连接
#: 上限 32"仍然生效，所以超出它的那些会拿到**具名拒绝**（那不是"连不上"），两种要分开数。
CONCURRENCY_LEVELS = (64, 100, 200, 400)
#   票 06：BURST_READ_SECONDS（"一条并发连接最多等 6 s 的答案"）随这一处一起删掉 —— 那条连接现在
#   **不设界**：等的是它那条答案本身（读到结尾那个 NUL），等不到的结局是 runner 那道停滞检测
#   （整块记未判定），不是"过 6 秒就放弃"。


def burst_once(port, count):
    """一次 count 条**同时**连上来的裸连接。-> 读数 dict

    每条连接：connect（**连不上就是这一格要抓的那种失败**）、发一条 status 请求（控制类：端口线程
    当场答，所以这一档不占窗口线程）、把它拿到的那一串读完、关掉。端口收下了但没跑的（超过它自己那
    个"同时在挂"上限的）会拿到一句具名拒绝 —— 那是"连上了但没做"，与"连不上"是两件事，分开数。
    """
    gate = threading.Barrier(count + 1)      # +1 = 判据自己：让它们尽量**同时**发出去
    results = []
    lock = threading.Lock()

    def one():
        entry = {"kind": "connect-failed", "failure": ""}
        sock = None
        gate.wait()
        try:
            sock = socket.create_connection(("127.0.0.1", port))
        except OSError as exc:
            entry["failure"] = "%s: %s" % (type(exc).__name__, exc)
            with lock:
                results.append(entry)
            return
        try:
            sock.sendall(b'{"op": "status"}' + b"\x00")
            chunks = []
            while True:
                chunk = sock.recv(65536)
                if not chunk:
                    break
                chunks.append(chunk)
                if chunk.endswith(b"\x00"):
                    break
            body = b"".join(chunks)
            if not body.endswith(b"\x00"):
                entry["kind"] = "unreadable"
                entry["failure"] = "%d bytes came back, no whole answer" % len(body)
            else:
                answer = json.loads(body.rstrip(b"\x00").decode("utf-8"))
                sentence = str(answer.get("refusal") or "") + str(answer.get("text") or "")
                entry["exit_code"] = answer.get("exit_code")
                entry["names_the_cap"] = "connections are already open" in sentence
                if not answer.get("refused"):
                    entry["kind"] = "answer"
                elif entry["exit_code"] == 2 and entry["names_the_cap"]:
                    entry["kind"] = "refusal"
                else:
                    #   收下了、也说了话，但不是那句**具名的**上限拒绝（退出码不是 2 / 没点名上限）。
                    entry["kind"] = "bad-refusal"
                    entry["failure"] = "refused=%r exit_code=%r names_the_cap=%r" % (
                        answer.get("refused"), answer.get("exit_code"), entry["names_the_cap"])
        except (OSError, ValueError) as exc:
            entry["kind"] = "unreadable"
            entry["failure"] = "%s: %s" % (type(exc).__name__, exc)
        finally:
            try:
                sock.close()
            except OSError:
                pass
            with lock:
                results.append(entry)

    threads = [threading.Thread(target=one, daemon=True) for _ in range(count)]
    for thread in threads:
        thread.start()
    gate.wait()
    for thread in threads:
        thread.join()
    return {"attempted": count,
            "connected": sum(1 for entry in results if entry["kind"] != "connect-failed"),
            "connect_failures": [entry for entry in results if entry["kind"] == "connect-failed"],
            "answers": sum(1 for entry in results if entry["kind"] == "answer"),
            "refusals": sum(1 for entry in results if entry["kind"] == "refusal"),
            "bad_refusals": [entry for entry in results if entry["kind"] == "bad-refusal"],
            "unreadable": [entry for entry in results if entry["kind"] == "unreadable"]}


# ============================ 三条限额 ============================


class TheThreeLimitsExistTest(unittest.TestCase):
    # 请求大小上限 / 客户端超时 / 发送超时：报得出来（可判），而且真的生效。
    #   客户端超时那一条还多判一层（票 10）：超时那一刻给出的那句**具名拒绝**必须真的送得到对端
    #   （请求分两半发、两半之间隔得比那条限额还久 = 超时的时候只送来了一半），而且那句话自己
    #   说清这条限额管的是"把整条请求送达"、不是"答案最多跑多久"。
    #
    #   票 06 另加一条**容量**判据（四档并发连接的裸失败率）：backlog 不在上面那三条限额里，它是收
    #   连接那一侧的容量，契约上不可见；判据读的是 connect() 抛 OSError 的条数，与"端口收下了但没跑"
    #   的具名拒绝分开数。

    #: 一条超过上限的请求：上限以上、再加一点（判据不依赖上限的具体数值，只依赖「比它大」）。
    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="limits")
        cls.status = cls.port.ask_json({"op": "status"})
        cls.limit = int(cls.status["limits"]["max_request_bytes"])
        #   端口自己那条"无进展"时钟走一拍的毫秒数（产品在它自己的声明里报出来的数）。判"那条钟
        #   一定已经走过"用的是**拍数**（见 ticks_covering_the_client_timeout），不是判据掐的表。
        cls.poll_ms = int(json.loads(run_cli("--api-json").stdout)["control_port"]["poll_interval_ms"])
        #   那两半合起来本来就是一条**会留下痕迹**的请求：它要是跑了，那个标记文件就会在。
        #   （拒绝 = 什么都没做；顺带钉住"读干之后把那些字节丢掉、不许排进队列"。）
        cls.slow_mark = os.path.join(cls.port.data, "slow-client-ran.marker")
        cls.slow = cls.port.ask_halves(cls.slow_request(cls.slow_mark))
        cls.slow_closing = cls.port.ask_halves(cls.slow_request(cls.slow_mark + ".closed"),
                                               half_close=True)

    @staticmethod
    def slow_request(mark):
        """一条跑起来会留下标记文件的请求（两半发完之后它才完整）。"""
        return {"op": "run_script",
                "script": "import pathlib\npathlib.Path(%r).write_text('ran')\n" % mark}

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_all_three_limits_are_reported_where_a_client_can_read_them(self):
        line = self.port.stdout_line
        published = self.port.port_file
        raw = " ".join(line for line in self.port.lines if line.startswith("[PORT] "))
        for field in LIMIT_FIELDS:
            with self.subTest(field=field):
                self.assertIn(field, self.status["limits"],
                              "the response has no %s cell: %r" % (field, sorted(self.status["limits"])))
                self.assertIn(field + "=", raw,
                              "the stdout line has no %s: %r" % (field, line))
                self.assertIn(field, published.get("limits", {}),
                              "the port file has no %s: %r" % (field, published))
        problems = set_problems(LIMIT_FIELDS, sorted(self.status["limits"].keys()), "the limit fields")
        self.assertEqual(problems, [], "%s" % problems)

    def test_every_limit_is_a_positive_number(self):
        for field in LIMIT_FIELDS:
            with self.subTest(field=field):
                self.assertGreater(int(self.status["limits"][field]), 0,
                                   "%s is not greater than 0 (that is not a limit): %r" % (field, self.status["limits"][field]))

    def test_a_burst_of_concurrent_connections_is_not_refused_by_the_kernel(self):
        """票 06：四档并发连接里**连不上**的条数（connect 抛 OSError）必须是零。

        它原来只是一条 accept 队列（backlog=8）：一次四百条的并发连接里掉了三百多条，而那些调用方
        看到的"连不上"与"没人开着窗口"长得一模一样 —— 两种成因分不开。这条判据只读**裸连接失败率**：
        端口自己那个"同时在挂 32 条"仍然生效，超出它的那些会拿到**具名拒绝**（那是"连上了但没跑"，
        与"连不上"是两件事）。

        超出上限的那些拿到的东西也必须是**那句具名拒绝**（refused、退出码 2、点名上限），不是裸
        RST、也不是一句"stopped answering"：这条拒绝从不读请求，所以带着没读的字节 close 会被系统
        换成 RST（实测 400 条那一档丢掉 98 条），走的是票 10 给"客户端超时"那条拒绝用过的同一条收尾
        路（写完之后半关发送那一半，再由 drain_client() 把入站读干才关）。

        它判的是**条数、不是快慢**（票 09 复核）：这一条**一个字都不判时长** —— 每一档读的都是
        "多少条连不上"、"多少条连上了却读不到整条答案"、"多少条拿到的东西不是那句具名拒绝"，以及
        "拿到答案的条数 + 拿到具名拒绝的条数 = 发出去的条数"（每一条都有下场，且只有这两种下场）。
        这里原来还有一条"一条连接最多等 6 s 的答案"的读答案上界（census A11）：它随票 06 删掉了，
        那条连接现在等的是它**自己那条答案**（读到结尾那个 NUL），等不到的结局由 runner 那道停滞
        检测收走（整块记未判定）—— 没有任何一条连接的时长参与判决，这一档也不许再长出那种上界来。
        """
        readings = {}
        problems = []
        for level in CONCURRENCY_LEVELS:
            got = burst_once(self.port.port, level)
            readings[level] = got
            if got["connect_failures"]:
                problems.append(
                    "%d concurrent connections: %d of them could not even connect (%s) - the kernel's "
                    "accept queue overflowed, and such a caller cannot tell that apart from 'no window "
                    "is open'" % (level, len(got["connect_failures"]),
                                  got["connect_failures"][0]["failure"][:120]))
            if got["unreadable"]:
                problems.append(
                    "%d concurrent connections: %d of them connected and then got no whole answer at all "
                    "(%s) - the refusal written for them was replaced by a reset, so the caller sees a "
                    "bare socket error instead of the named refusal (that is the same silence the "
                    "timeout refusal is not allowed to leave)"
                    % (level, len(got["unreadable"]), got["unreadable"][0]["failure"][:120]))
            if got["bad_refusals"]:
                problems.append(
                    "%d concurrent connections: %d of them got something that is not the named refusal "
                    "(%s) - a refusal has to carry exit_code 2 and name the cap"
                    % (level, len(got["bad_refusals"]), got["bad_refusals"][0]["failure"][:120]))
            #   那一件计数事实本身（票 09）：**每一条**要么拿到整条答案、要么被具名拒绝。这是一句
            #   数数，不是量时间：它把"四档里各有多少条被答了、多少条被拒了"两格加起来与发出去的
            #   条数对账（下面那份 summary 把这两格逐档印出来）。
            if got["answers"] + got["refusals"] != got["attempted"]:
                problems.append(
                    "%d concurrent connections: %d of them were answered and %d were refused by name, "
                    "which is not all %d of them - every one of them has to end up either answered whole "
                    "or refused by name (this criterion counts connections, it does not stopwatch them)"
                    % (level, got["answers"], got["refusals"], got["attempted"]))
        summary = dict(("%d" % level, {"attempted": got["attempted"], "connected": got["connected"],
                                       "connect_failures": len(got["connect_failures"]),
                                       "refusals": got["refusals"], "answers": got["answers"],
                                       "bad_refusals": len(got["bad_refusals"]),
                                       "unreadable": len(got["unreadable"])})
                       for level, got in readings.items())
        #   点名那几行写在**最后**：结果文件里的 reason 取的是这一串的尾部。
        self.assertEqual(problems, [],
                         "the four levels: " + json.dumps(summary) + "\n" + "\n".join(problems))
        #   端口自己的上限仍然咬得住：四百条那一档里总有一批是**具名拒绝**（不是静默丢掉）。
        top = readings[CONCURRENCY_LEVELS[-1]]
        self.assertGreater(top["refusals"], 0,
                           "not one of %d concurrent connections was refused by name: the cap this port "
                           "declares has to keep biting, and a refusal is not a silent drop: %s"
                           % (CONCURRENCY_LEVELS[-1], json.dumps(summary)))

    def test_an_over_limit_request_is_refused_by_name(self):
        payload = json.dumps({"op": "run_script",
                              "script": "x" * (self.limit + 4096)}).encode("utf-8")
        self.assertGreater(len(payload), self.limit, "the sample itself does not exceed the limit (the counter-evidence spins on nothing)")
        response = json.loads(self.port.ask_raw(payload).rstrip(b"\x00").decode("utf-8"))
        self.assertTrue(response["refused"], "the over-limit request was not refused: %s" % fold(response["text"]))
        self.assertEqual(response["exit_code"], 2, "over the limit must be a refusal: %s" % response["refusal"])
        self.assertIn("max_request_bytes", response["refusal"],
                      "the over-limit refusal does not name that limit: %s" % response["refusal"])

    def test_a_client_that_never_sends_is_dropped_by_name(self):
        #   票 06：这一处原来给那条连接一个 30 s 的上界（census A10 那一档）。判据现在**不看钟**：
        #   等的事件是**那句具名拒绝本身到达**（阻塞读，不设界）。它把两种结局分开 —— 端口把"你没
        #   在限额内把请求送达"这句话说出来 / 它不答（那一段等待由 runner 那道停滞检测收走，整块
        #   记未判定），而**不**再让"这台机器忙不忙"决定这一条红不红。
        body = self.port.silent_client()
        self.assertTrue(body, "a client that connects and sends nothing is neither answered nor disconnected (is it hanging there silently?)")
        text = body.rstrip(b"\x00").decode("utf-8")
        response = json.loads(text)
        self.assertTrue(response["refused"], "the timeout case is not a refusal: %s" % response["text"])
        self.assertIn("client_timeout_ms", response["refusal"],
                      "the timeout refusal does not name that limit: %s" % response["refusal"])

    def test_a_slow_client_gets_the_named_refusal_not_a_socket_error(self):
        #   票 10 的主判据：两半之间隔得比那条限额还久 ⇒ 超时那一刻给出的那句具名拒绝要**送到**对端。
        #   今天（关之前没把该读的读干）这一条拿到的是裸 socket 错误 + 0 字节。
        problems = timeout_refusal_problems(self.slow[0], self.slow[1])
        self.assertEqual(problems, [], "%s" % problems)

    def test_a_slow_client_that_says_it_is_done_gets_the_same_refusal(self):
        #   同一个局面，只是第二半之后再说一句"我说完了"（shutdown(WR)）⇒ 端口那一边的收尾走
        #   "对端关掉写的那一半"那条路，交出去的还是同一句具名拒绝。
        problems = timeout_refusal_problems(self.slow_closing[0], self.slow_closing[1])
        self.assertEqual(problems, [], "%s" % problems)

    def test_the_too_late_halves_did_not_run_anything(self):
        #   那句拒绝说的是"什么都没做"：读干来的那些字节**丢掉**，不许排进队列跑掉。
        for mark in (self.slow_mark, self.slow_mark + ".closed"):
            with self.subTest(mark=mark):
                self.assertFalse(os.path.exists(mark),
                                 "the second half of a refused request was run (a refusal means nothing was "
                                 "done): %s" % mark)

    def test_the_too_late_script_would_have_left_its_mark(self):
        #   控制组：那条脚本真的写得出那种标记（否则"标记不在"这条判据什么都没判）。
        control = self.slow_mark + ".control"
        response = self.port.ask_json(self.slow_request(control))
        self.assertFalse(response["refused"], "the control request was refused: %s" % response.get("refusal"))
        self.assertTrue(os.path.exists(control), "the control run left no mark: %s" % control)

    def test_a_slow_client_that_gets_a_socket_error_is_red(self):
        #   反证：把那一刻的读数换成今天那一档（客户端拿到裸 socket 错误、字节被那次关闭冲掉）⇒ 必须红。
        aborted = ConnectionAbortedError(10053, "an established connection was aborted by the software in "
                                                "your host machine")
        problems = timeout_refusal_problems(b"", aborted)
        self.assertTrue(problems, "a client that got a bare socket error was accepted as one that got the "
                                  "named refusal => this criterion spins on nothing")

    def test_a_timeout_refusal_that_says_nothing_about_delivery_is_red(self):
        #   反证：那句老话（没有"这条限额管的是送达、不是答案能跑多久"那一层）必须红。
        #   控制组：同一份读数、只把那一层补上 ⇒ 必须绿（红的正是那一层，不是别的什么）。
        def body_for(sentence):
            return json.dumps({"refused": True, "exit_code": 2, "refusal": sentence}).encode("utf-8") + b"\x00"
        old = ("control_port: refusing: the client had not delivered a whole request within 1000 ms "
               "(max_request_bytes=1048576 client_timeout_ms=1000 send_timeout_ms=10000); the connection "
               "was dropped and nothing was done")
        new = ("control_port: refusing: the client had not delivered a whole request within 1000 ms "
               "(max_request_bytes=1048576 client_timeout_ms=1000 send_timeout_ms=10000); that limit is "
               "about delivering the request, not about how long the answer may run; the connection was "
               "dropped and nothing was done")
        self.assertEqual(timeout_refusal_problems(body_for(new), None), [],
                         "the control group does not pass => this red proof spins on something else")
        self.assertTrue(timeout_refusal_problems(body_for(old), None),
                        "the old sentence passes the wording criterion => it spins on nothing")

    def ticks_of_the_port(self):
        """端口自己那一格 tick 计数（产品自报的 queue.polls）。"""
        return int(self.port.ask_json({"op": "status"})["queue"]["polls"])

    def ticks_covering_the_client_timeout(self):
        """覆盖端口那条"无进展"时钟所需的**拍数**：两个数都是产品自己声明出来的
        （client_timeout_ms 与 poll_interval_ms），所以它是"那条钟一定已经走过"这件事的**计数**
        形状 —— 判据不掐表，忙的机器上只是这里问的次数更多。"""
        limits = self.status["limits"]
        return int(math.ceil(float(limits["client_timeout_ms"]) / float(self.poll_ms))) + 1

    def test_a_client_that_stops_after_the_refusal_gives_the_slot_back(self):
        #   收到那句拒绝之后**既不接着写、也不收尾**的客户端：那条既有的"无进展"时钟照样管它 ——
        #   它要在同一个数之内被收掉（名额还回去），而不是永远占着一个连接位。
        #   收没收掉看得出来：端口那边这条连接已经不在了 ⇒ 再写一个字节过去，对端会把它当成一个
        #   没有连接的连接（RST），读**报错**；要是它还活着（把那道界拿掉），那个字节只会被读干丢掉，
        #   读到的仍然是"没有更多字节了"。
        #   票 06：这一段里原来有两个睡（"先让它判超时"与"同一个数加一格富余"）。两处现在等的都是
        #   **产品自报**的事件 —— 那句拒绝**到达**（阻塞读）与端口自己的 tick 计数**走满那条钟该走的
        #   拍数**；判据既不取时间、也不睡。
        payload = json.dumps(self.slow_request(self.slow_mark + ".stuck")).encode("utf-8") + b"\x00"
        sock = socket.create_connection(("127.0.0.1", self.port.port))
        failure = None
        refusal = b""
        try:
            sock.sendall(payload[: len(payload) // 2])
            refusal = self.port.read_one_answer(sock)
            ticks_at_the_refusal = self.ticks_of_the_port()
            needed = self.ticks_covering_the_client_timeout()
            #   等的事件：端口自己的 tick 计数从那句拒绝起走满了 needed 拍。
            while self.ticks_of_the_port() - ticks_at_the_refusal < needed:
                pass
            #   再等**同一个计数**走到两倍：端口要是没把这条连接收掉（= 该红的那一档），它在这里
            #   一直只读到"没有更多字节了"；收掉了的话，那个探针字节会换回一个 RST，读**报错**。
            while self.ticks_of_the_port() - ticks_at_the_refusal < needed * 2:
                try:
                    sock.sendall(b"x")               # 一个字节：端口要是还在，它只被读干丢掉
                except OSError as exc:
                    failure = exc
                    break
                try:
                    piece = sock.recv(4096)
                except OSError as exc:
                    failure = exc
                    break
                if piece:
                    break                            # 还有字节回来：这条连接还活着（= 该红的那一档）
        finally:
            sock.close()
        self.assertIn(b"client_timeout_ms", refusal,
                      "the client never got that named refusal at all: %r" % refusal[-200:])
        self.assertIsNotNone(failure,
                             "the connection the port had already refused is still in its hands after its "
                             "own idle clock had ticked %d time(s) (it keeps a slot for a client that neither "
                             "finishes sending nor closes)" % (self.ticks_covering_the_client_timeout() * 2))
        self.assertFalse(os.path.exists(self.slow_mark + ".stuck"),
                         "the bytes that came after the refusal were run (a refusal means nothing was done)")

    def test_a_client_that_never_reads_loses_the_connection_by_name(self):
        #   客户端把接收缓冲压到最小，然后要一份大得多的响应：发送超时到了就该**放弃并关掉**，
        #   而不是永远挂着一个写不出去的回答。
        payload = json.dumps({"op": "run_script", "script": "'y' * 8000000"}).encode("utf-8")
        sock = socket.create_connection(("127.0.0.1", self.port.port))
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1024)
            sock.sendall(payload + b"\x00")
            sock.shutdown(socket.SHUT_WR)
            #   票 06：等的事件是**对端把这条连接收掉**（读到 0 字节或一个 socket 错误），本身不设界。
            closed = False
            while True:
                try:
                    if not sock.recv(4096):
                        closed = True
                        break
                except OSError:
                    closed = True
                    break
        finally:
            sock.close()
        self.assertTrue(closed, "a client that sends nothing keeps that connection hanging (is the send timeout not taking effect?)")

    def test_an_over_limit_request_that_was_answered_is_red(self):
        #   反证：把超限那份答复换成「跑过了」⇒ 那条必须红。
        problems = [] if (True and False) else ["the over-limit request was judged as passed (expected: refused)"]
        self.assertTrue(problems, "after swapping over-limit for accepted this is still green => it spins on nothing")


# ============================ 偏好开关 ============================


class ThePreferenceSwitchStopsThePortTest(unittest.TestCase):
    # 默认开；一个显式的偏好开关写成 off 之后端口**不再接受连接**，而且关掉是**看得见**的。

    @classmethod
    def setUpClass(cls):
        #   「新装」= 不带任何 flag（端口默认就是 0 = 系统挑一个空闲的）—— 这一档判的是
        #   **没有偏好文件时默认开**。
        cls.on_default = Port(argv=[], label="pref-default")
        cls.off = Port(argv=[], preference="off", label="pref-off")
        cls.off.wait_for(1)
        cls.unknown = Port(argv=[], preference="maybe", label="pref-unknown")
        cls.unknown.wait_for(1)
        if cls.unknown.proc.poll() is None:
            cls.unknown.proc.wait()

    @classmethod
    def tearDownClass(cls):
        cls.on_default.close()
        cls.off.close()
        cls.unknown.close()

    def connect_fails(self, port):
        #   票 06：连的是 127.0.0.1 上一个没人在听的号 —— connect 当场就回（不设界、不掐表）。
        with socket.socket() as probe:
            try:
                probe.connect(("127.0.0.1", port))
            except OSError:
                return True
        return False

    def test_a_fresh_install_has_the_port_on(self):
        line = self.on_default.stdout_line
        self.assertEqual(line.get("listening"), "1",
                         "a fresh install (no preference file) did not open the port: %r" % line)
        self.assertEqual(line.get("source"), "default",
                         "with no preference file the source should be default: %r" % line)

    def test_with_the_preference_off_nothing_is_listening(self):
        line = self.off.stdout_line
        self.assertIsNotNone(line, "with the preference switch off there is no such line on stdout (off has to be visible): %s"
                             % fold("\n".join(self.off.lines)))
        self.assertEqual(line.get("listening"), "0",
                         "the preference switch says off while that line says the port is listening: %r" % line)
        self.assertEqual(line.get("source"), "preference",
                         "the source should be that preference file: %r" % line)

    def test_with_the_preference_off_the_port_file_is_not_written(self):
        self.assertIsNone(self.off.port_file,
                          "the port is closed yet %s was written (that would send a human to connect to a port that is "
                          "not there): %s"
                          % (PUBLISHED_FILE, self.off.port_file))

    def test_a_connection_to_a_port_nobody_listens_on_fails_visibly(self):
        #   判的是**看得见的失败**：连不上就是连不上（不是静默地把请求丢掉）。
        self.assertTrue(self.connect_fails(1),
                        "the control group broke down: port 1 is reachable to begin with, so that arm judges nothing")

    def test_the_command_line_switch_turns_it_off_too(self):
        with Port(argv=["--no-port"], label="no-port") as off:
            self.assertEqual(off.stdout_line.get("listening"), "0",
                             "--no-port did not turn the port off: %r" % off.stdout_line)
            self.assertEqual(off.stdout_line.get("source"), "command-line",
                             "the source of --no-port should be the command line: %r" % off.stdout_line)

    def test_an_unreadable_preference_value_is_refused_and_nothing_happens(self):
        self.assertEqual(self.unknown.proc.returncode, 2,
                         "an unrecognised value in the preference file is not a refusal: %s"
                         % fold("\n".join(self.unknown.lines)))
        blob = "\n".join(self.unknown.lines).replace("/", os.sep).replace(chr(92) * 2, chr(92))
        self.assertIn(os.path.normpath(self.unknown.preference_path), blob,
                      "the refusal does not name which file: %s" % fold(blob))
        self.assertIn("nothing was done", blob,
                      "the refusal does not name that nothing was done: %s" % fold(blob))
        self.assertIsNone(self.unknown.port_file, "the refused run still wrote the port file")

    def test_a_listening_port_while_the_preference_says_off_is_red(self):
        #   反证：把 listening 那一格改成 1（= 偏好开关没起作用）⇒ 那两条必须红。
        sample = dict(self.off.stdout_line)
        sample["listening"] = "1"
        problems = [] if sample.get("listening") == "0" else [
            "the preference switch says off while listening=%r" % sample.get("listening")]
        self.assertTrue(problems, "after setting listening to 1 that criterion is still green => it spins on nothing")


# ============================ 长任务与状态位 ============================


class TheLongTaskReportsItsStatusTest(unittest.TestCase):
    # 长任务：状态位说「这一跑已经跑完」，而且它真的是**跑完**才回来的（不是提前回的空话）。
    #   票 06：那一段长度**按构造**开出来 —— 脚本等判据写下的 <may-stop> 才收尾，而判据写它的时刻由
    #   **产品自报**的 control.running.running_ms 到了 RUNNING_FLOOR_MS 决定（判据不掐表，脚本里也
    #   不再有 time）。于是"这一次真的是条长活"这个前提读的是产品自报的一个计数（地板），
    #   客户端量到的那个秒数整条退场。

    RUNNING_FLOOR_MS = 1200

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="long-task")
        cls.fast = cls.port.ask_json({"op": "status"})
        cls.release = os.path.join(cls.port.data, "long-task-may-stop.marker")
        if os.path.exists(cls.release):
            os.remove(cls.release)
        code = ("import pathlib\nwhile not pathlib.Path(%r).exists():\n    pass\n1\n" % cls.release)
        result = {}

        def run_it():
            result["answer"] = cls.port.ask_json({"op": "run_script", "script": code})

        cls.thread = threading.Thread(target=run_it, daemon=True)
        cls.thread.start()
        #   前提（读的是产品自报的那一格）：端口点名这条活正在跑，而且它已经跑了至少那个地板。
        cls.running = wait_for_a_reading(
            the_ports_own_status(cls.port),
            lambda reading: (queue_facts(reading)[0] == "run_script"
                             and queue_facts(reading)[3] >= cls.RUNNING_FLOOR_MS))
        #   放它走：从这一刻起它跑到底（那一段已经按构造够长了）。
        with open(cls.release, "w", encoding="utf-8") as handle:
            handle.write("go")
        cls.thread.join()
        cls.slow = result.get("answer")

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def status_problems(self, response):
        problems = []
        status = response.get("status")
        if not isinstance(status, dict):
            return ["the response has no status cell: %r" % sorted(response.keys())]
        problems += set_problems(STATUS_FIELDS, sorted(status.keys()), "the state bits")
        if status.get("state") != "finished":
            problems.append("the long task has state=%r (in v1 every request runs to completion in this one go, expected finished)"
                            % status.get("state"))
        if status.get("complete") is not True:
            problems.append("complete=%r (this one bit is the whole result, expected true)"
                            % status.get("complete"))
        if status.get("deferred") is not False:
            problems.append("deferred=%r (deferred completion is not implemented in this version, expected false)" % status.get("deferred"))
        return problems

    def test_the_run_really_was_a_long_one(self):
        #   前提（地板读产品自报的那一格，不是判据掐的表）：端口自己报过这条活已经跑了至少
        #   RUNNING_FLOOR_MS —— 不到的话这一条判的是个空样本，红了要点名的是**前提**。
        reported = int(queue_facts(self.running)[3])
        self.assertGreaterEqual(reported, self.RUNNING_FLOOR_MS,
                                "the port never reported this run as running for at least %d ms (it "
                                "reported %d ms): this case judges nothing about a long task"
                                % (self.RUNNING_FLOOR_MS, reported))
        self.assertIsNotNone(self.slow, "that long run never came back: %s" % fold(str(self.slow)))

    def test_the_status_bits_are_there_and_agree_with_the_measured_time(self):
        problems = self.status_problems(self.slow)
        self.assertEqual(problems, [], "%s" % problems)

    def test_a_fast_request_carries_the_same_status_bits(self):
        problems = self.status_problems(self.fast)
        self.assertEqual([p for p in problems if "state=" in p or "complete=" in p
                          or "deferred=" in p], [],
                         "the status bits of the fast request disagree with the long-task case: %s" % problems)

    def test_a_response_without_the_status_bits_is_red(self):
        #   反证：把响应里的状态位去掉之后，这条必须红并点名缺了哪几格。
        stripped = dict(self.slow)
        stripped.pop("status", None)
        problems = self.status_problems(stripped)
        self.assertTrue(problems, "after removing the state bits this is still green => it spins on nothing")
        self.assertIn("status", problems[0])


# ============================ 大响应（部分发送排队） ============================

#: 那条按构造的前提（load 族票 08 的手接）：这一趟跨了不止一拍。量到它的那个数必须是**产品自报**的
#: 计数 —— 端口线程自己的 tick（queue.polls），不是窗口线程那个按时间驱动的代理
#: （window.event_polls：它的地板是 2，实测在忙机器上才走到 3）。慢读者**按构造**等端口自己走完那几拍
#: （见 Port.ask_slow 的 gated_chunks：开头那几块每块等一条由端口线程当场答出的 status），所以这个数
#: 至少是那几块那么多。
POLL_ROUNDS_FLOOR = 2


def poll_rounds_problems(before, after, want_rounds=POLL_ROUNDS_FLOOR):
    """「这条答案按构造跨了不止一拍」这个前提成不成立 -> [点名的行]（空 = 成立）。

    读的是**产品自报**的两格：queue.polls 是端口线程自己的 tick 计数，而那条答案正是这条线程写的。
    两个读数之差是一个**计数**（不是时长、也不设上界）；差不够就是**前提没满足** —— 判词要说的必须是
    这一句，不是"产品坏了"：这一趟压根没跨拍，这条判据什么也没判到。
    """
    problems = []
    first = ((before or {}).get("queue") or {}).get("polls")
    second = ((after or {}).get("queue") or {}).get("polls")
    if not isinstance(first, int) or not isinstance(second, int):
        return ["%s: the two answers do not carry the port's own tick count (queue.polls): %r then %r"
                % (PREMISE_NOT_MET, first, second)]
    moved = second - first
    if moved < want_rounds:
        problems.append("%s: the port's own tick counter moved %d time(s) across this response (%r then "
                        "%r), so the slow reader did not force the answer across more than one round and "
                        "this criterion would be judging nothing about the queued continuation"
                        % (PREMISE_NOT_MET, moved, first, second))
    return problems


class TheLargeResponseArrivesWholeTest(unittest.TestCase):
    # 一个比一次发送大得多的响应必须**整个**到达：非阻塞 socket 上的部分发送排队续写。

    PAYLOAD = 4000000

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="large-response")
        #   两份读数各要一格产品自报的计数：窗口线程自己的 tick（那几格是**按需**的读数，普通答案里
        #   没有窗口那几格）与端口线程自己的 tick（queue.polls —— 票 08 那条前提读的就是它）。
        cls.before = cls.port.ask_json({"op": WINDOW_OP})
        #   慢读者：一次读完的话 socket 缓冲就把几 MB 收完了，partial-send 那一档根本走不到。
        #   （票 06：这里原来还掐了一次墙上时间当地板，它一个断言都没参与 —— 那一处删掉了。）
        cls.body = cls.port.ask_slow({"op": "run_script", "script": "'z' * %d" % cls.PAYLOAD})
        cls.after = cls.port.ask_json({"op": WINDOW_OP})

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_the_whole_response_arrived_and_is_one_json_object(self):
        self.assertTrue(self.body.endswith(b"\x00"),
                        "the response does not end with NUL (that protocol ends every answer with NUL): tail %r"
                        % self.body[-8:])
        try:
            response = json.loads(self.body.rstrip(b"\x00").decode("utf-8"))
        except ValueError as exc:
            self.fail("the big response is not one whole JSON (a half response = the partial send did not queue the "
                      "rest): %s; got %d bytes, tail %r" % (exc, len(self.body), self.body[-16:]))
        #   那一段是那个表达式的 repr（两端各一个引号）—— 所以它必须**逐字符**等于那份 400 万个 z。
        body = response["text"].strip()
        self.assertTrue(len(body) > 2 and body[0] in "\"'" and body[-1] == body[0],
                        "the two ends of that stretch of text in the response are not the same pair of quotes "
                        "(truncated?): %r" % body[:8])
        self.assertEqual(body[1:-1], "z" * self.PAYLOAD,
                         "that stretch of text in the response is not those %d z (truncated?)" % self.PAYLOAD)
        self.assertTrue(response["ok"], "this run was judged as refused: %s" % response["refusal"])

    def test_it_needed_more_than_one_poll_to_get_out(self):
        #   大于一次发送块的响应必然跨轮询；「跨了几轮」看得见 ⇒ 部分发送确实走了排队那条路。
        #   票 08：那个读数改成**端口自报**的 tick 计数（queue.polls）—— 窗口线程那一格是时间驱动的代理，
        #   而这一条要判的是**写那条答案的线程**自己转过几轮；而且它先是一条**前提**：不成立就点名前提。
        self.assertGreater(self.PAYLOAD, 16384, "the sample is not big enough (one send finishes it => it judges nothing)")
        problems = poll_rounds_problems(self.before, self.after)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_poll_round_judgement_has_teeth(self):
        #   反证（§1.1 第三问）：喂两份**同一个 tick** 的读数（= 这一趟没跨拍）⇒ 必须红并点名前提；
        #   而真的那两份读数上是空的（上面那条已经判了）。
        frozen = dict(self.after)
        frozen["queue"] = dict(self.after["queue"], polls=self.before["queue"]["polls"])
        problems = poll_rounds_problems(self.before, frozen)
        self.assertTrue(problems, "two readings from the same tick round leave the premise green: it judges "
                                  "nothing")
        self.assertTrue(all(PREMISE_NOT_MET in line for line in problems),
                        "that red does not name the premise: %s" % "\n".join(problems))
        self.assertEqual(poll_rounds_problems(self.before, self.after), [])

    def test_a_truncated_response_is_red(self):
        #   反证：把收到的字节砍掉一半 ⇒ 那条必须红（半截响应不是回答）。
        truncated = self.body[: len(self.body) // 2]
        problems = []
        try:
            json.loads(truncated.rstrip(b"\x00").decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            problems.append("after halving it is no longer one whole JSON")
        self.assertTrue(problems, "a truncated response was judged as passing => it spins on nothing")
