#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 本模块**不起窗口进程**（票 14 把它那一族判据开在**没有窗口的宿主**上：`mmdm --session start` 起的
#   mmdm.exe，它不链 Qt），所以它在 tests/run_all_collect.py 的 WINDOW_COLD_START_BUDGETS 里**没有**一行
#   —— 迁移的理由逐条写在那个文件里那张判据宿主分布表上（WINDOWLESS_HOST_MODULES）。
"""一条要等两分钟以上的请求，答案必须回到调用方手里（ADR-0034）。

判的是**行为与读数**，不判措辞。它判在**包装程序当外部工具**这条缝上：

* 一段自计时的自旋脚本（带一个标记文件证明它真的在跑）经包装程序发出去，确定性地跑 SPIN_SECONDS
  （220 s），窗口线程被它占住；
* 它还在跑的时候，经包装程序再发**一条普通的**（排队的）请求；
* 判据：那条排队的请求**拿到答案**，而且端口**自报**的 queue.waited_ms 大于 120000。今天半关的
  客户端在整整 120.0 s 上被环境拆掉：它拿到的是一句 "the control port at … stopped answering"
  （退出码 2、stdout 一个字节都没有），而端口照跑到底、把答案写进一条没人读的连接。

第二条为什么要是**一条普通的**请求：控制类请求（kill，以及票 04 之后的 status）由端口线程当场
答、**不等**窗口线程，所以它们判不出「在队伍里等两分钟之后答案还回不回得来」。会话上的动作 / 脚本
那一类排队请求才是试用里丢掉答案的那一类。

时长为什么取 220 s：waited_ms 是「在队伍里等了多久」，机器越快它越小，所以那个下界要留出余量；
220 s 让 waited_ms > 120000 在**任何**机器速度下都稳稳成立，而 120.0 s 那条拆连接的时间点落在活的
中间 —— 半关的客户端正好死在它上面。

harness：包形状的一棵树（<TMP>/package/mmdm.exe + mcp/）＋**一台没有窗口的宿主**（票 14：
tests/windowless_host_support.py 的 PortOnAHostWithNoWindow —— `mmdm --session start` 起的 mmdm.exe，
一个 Qt 进程都不起），数据根**就是那台宿主自己的**：包装程序问 mmdm.exe --data-dir 要 config 目录，
于是它读到的端口文件正好是那台宿主写的那一格。
"""
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from windowless_host_support import PortOnAHostWithNoWindow   # noqa: E402 —— 那台没有窗口的宿主

import tmp_root

TMP = tmp_root.tmp_dir("t101-queued-request")
PACKAGE = os.path.join(TMP, "package")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
#: 那段自旋脚本写的标记文件（它出现 = 那段活真的在跑）。
MARKER = os.path.join(TMP, "spinning.marker")
PORT_FILE_NAME = "control-port.json"
#: 协议的分隔符（答案以它结尾，它不算答案本体）。
NUL = bytes([0])


def fold(text, limit=1400):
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


def spin_code(marker, seconds):
    """一段自计时的自旋脚本：先写标记（"我已经跑到这一行了"），再自旋 seconds 秒。

    标记文件是**控制组**：它出现 = 那段活真的跑起来了、窗口线程真的被它占住；没有它，这条判据
    判的就是空。
    """
    return ("import pathlib, time\n"
            "pathlib.Path(%r).write_text('spinning')\n"
            "t = time.time()\n"
            "while time.time() - t < %r:\n"
            "    pass\n" % (marker, seconds))


def stage_package():
    """包形状的一棵树：<TMP>/package/mmdm.exe + <TMP>/package/mcp/。"""
    if os.path.isdir(PACKAGE):
        shutil.rmtree(PACKAGE)
    os.makedirs(os.path.join(PACKAGE, "mcp"))
    shutil.copyfile(CLI, os.path.join(PACKAGE, "mmdm.exe"))
    for name in ("mmdm-mcp", "mmdm-mcp.ps1", "mmdm-mcp.py"):
        shutil.copyfile(os.path.join(ROOT, "mcp", name), os.path.join(PACKAGE, "mcp", name))
    return PACKAGE


def wrapper_call(argv, data, stdin=None, timeout=900):
    """跑一次包装程序（包形状那棵树里的那一份），数据根指到那台宿主自己的数据根。"""
    env = dict(os.environ)
    for name in list(env):
        if name.startswith("MMDM_") and name != "MMDM_DATA_DIR":
            env.pop(name, None)
    env["MMDM_DATA_DIR"] = data
    return subprocess.run([sys.executable, os.path.join(PACKAGE, "mcp", "mmdm-mcp.py")] + list(argv),
                          input=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
                          cwd=TMP, timeout=timeout)


def wait_for(path, timeout):
    """等一个标记文件出现（它出现 = 那段脚本真的跑到那一行了）。-> 它出现过吗。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if os.path.isfile(path):
            return True
        time.sleep(0.05)
    return False


def setUpModule():
    if os.path.isdir(TMP):
        shutil.rmtree(TMP)
    os.makedirs(TMP)
    stage_package()


class TheQueuedRequestGetsItsAnswerTest(unittest.TestCase):
    """一条 220 s 的活占着窗口线程时，排在它后面的那条请求拿到答案，且它自报等了两分钟以上。"""

    #: 那段自旋跑多久（余量的算法见模块 docstring）。
    SPIN_SECONDS = 220.0
    #: 判据读的那个下界：**端口自报的** queue.waited_ms 必须大于它。120000 ms 就是环境拆掉
    #: 「半关 + 空闲」那条连接的那个常数（ADR-0034）。
    WAITING_FLOOR_MS = 120000
    #: 那条活自己至少跑了多久（墙上时间，控制组：证明它真的是一条长活）。
    SHORTEST_LONG_TASK_SECONDS = 200.0
    #: 第一条请求自己等窗口线程的上界：它是**第一条**，所以它几乎没等 —— 这一条与上面那个下界成
    #: 对，说明「等了两分钟以上」这件事真的落在排在后面那条请求身上，而不是这一格本来就会报大数。
    FIRST_REQUEST_WAIT_CEILING_MS = 20000

    @classmethod
    def setUpClass(cls):
        cls.port = PortOnAHostWithNoWindow(label="mcp-t101")
        if cls.port.port is None:
            raise AssertionError("the host did not report a control port: %s"
                                 % fold("\n".join(cls.port.lines)))
        if cls.port.port_file is None:
            raise AssertionError("the host published no %s in %s: %s"
                                 % (PORT_FILE_NAME, cls.port.data, fold("\n".join(cls.port.lines))))
        #   包装程序的数据根**就是那台宿主自己的**：它读到的端口文件正好是那一格。
        cls.data = cls.port.data
        if os.path.isfile(MARKER):
            os.remove(MARKER)

        #   ---- ① 那条长活：经包装程序发出去，它要自旋 220 s ----
        code = spin_code(MARKER, cls.SPIN_SECONDS)
        cls.long_result = {}

        def run_long():
            began = time.monotonic()
            try:
                cls.long_result["proc"] = wrapper_call(["py", "-"], cls.data, stdin=code.encode("utf-8"))
            except Exception as exc:      # noqa: BLE001 —— 失败要看得见，但别让线程把它吞掉
                cls.long_result["error"] = "%r" % (exc,)
            cls.long_result["seconds"] = time.monotonic() - began

        cls.long_thread = threading.Thread(target=run_long, daemon=True)
        cls.long_thread.start()
        cls.marker_appeared = wait_for(MARKER, 120)

        #   ---- ② 它还在跑的时候：第二条**普通的**（排队的）请求 ----
        began = time.monotonic()
        cls.queued_proc = wrapper_call(["py", "1 + 1\n"], cls.data)
        cls.queued_seconds = time.monotonic() - began

        cls.long_thread.join(timeout=600)
        cls.long_proc = cls.long_result.get("proc")
        #   判据判的是行为与那两条答案里的数字（不是这一行字）；这一行只是把这一次真跑的读数写进
        #   结果文件的模块记录里，供回报与事后对账读（同族先例：test_43 的 [t43][NOTE]）。
        print("[t101][READING] %s" % cls.reading_text())

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    #   ---- 这一次真跑的读数（写进模块记录的那一行） ----

    @classmethod
    def reading_text(cls):
        """这一次真跑的两条读数：**端口自己报的** queue.waited_ms，以及那条活的墙上时间。"""
        parts = ["the long script ran %.1fs" % cls.long_result.get("seconds", 0.0)]
        for label, proc, seconds in (("the long request", cls.long_proc, None),
                                     ("the request queued behind it", cls.queued_proc, cls.queued_seconds)):
            if proc is None or not as_text(proc.stdout).strip():
                parts.append("%s: no answer at all (rc=%r, the wrapper said: %s)"
                             % (label, None if proc is None else proc.returncode,
                                "" if proc is None else fold(as_text(proc.stderr))))
                continue
            try:
                answer = parse_json(as_text(proc.stdout))
            except ValueError as exc:
                parts.append("%s: that answer is not one JSON object (%s)" % (label, exc))
                continue
            queue = answer.get("queue") if isinstance(answer.get("queue"), dict) else {}
            parts.append("%s: exit_code=%r waited_ms=%r (the call itself took %s)"
                         % (label, answer.get("exit_code"), queue.get("waited_ms"),
                            "%.1fs" % seconds if seconds is not None else "that long"))
        return "; ".join(parts)

    #   ---- 读答案的那根管子：没拿到答案时**具名失败**，并把包装程序自己说的那句带出来 ----

    def answer_of(self, label, proc):
        """那一条请求的答案 -> dict。"""
        self.assertIsNotNone(proc, "the %s never came back at all" % label)
        body = as_text(proc.stdout)
        self.assertTrue(body.strip(),
                        "the %s got no answer at all (the wrapper exited %r and said: %s)"
                        % (label, proc.returncode, fold(as_text(proc.stderr))))
        return parse_json(body)

    #   ---- 控制组：那条活真的是一条长活，而且它自己那条答案也回来了 ----

    def test_the_long_task_really_ran_and_occupied_the_window(self):
        self.assertNotIn("error", self.long_result, "the long call never came back: %s"
                         % self.long_result.get("error"))
        self.assertTrue(self.marker_appeared,
                        "the long script never reached its first line (%s did not appear) => nothing "
                        "occupied the window and this class judges nothing: %s"
                        % (MARKER, self.long_result.get("error")))
        self.assertGreaterEqual(self.long_result.get("seconds", 0.0),
                                self.SHORTEST_LONG_TASK_SECONDS,
                                "the long call came back after %.1fs: that was not the long request this "
                                "criterion needs" % self.long_result.get("seconds", 0.0))
        long_answer = self.answer_of("long request", self.long_proc)
        self.assertEqual(self.long_proc.returncode, 0,
                         "the long request itself did not get its answer (rc=%r): %s"
                         % (self.long_proc.returncode, fold(as_text(self.long_proc.stderr))))
        self.assertEqual(long_answer.get("exit_code"), 0,
                         "the long script did not run to the end: %s" % fold(long_answer.get("text")))
        self.assertFalse(long_answer.get("refused"),
                         "the long request was refused: %s" % long_answer.get("refusal"))

    #   ---- ① 那条排队的请求拿到答案 ----

    def test_the_queued_request_got_its_answer(self):
        answer = self.answer_of("request that queued behind the long one", self.queued_proc)
        self.assertEqual(self.queued_proc.returncode, 0,
                         "the queued request did not come back with its own judgement (rc=%r): %s"
                         % (self.queued_proc.returncode, fold(as_text(self.queued_proc.stderr))))
        self.assertEqual(answer.get("exit_code"), 0,
                         "the queued request was not judged yes: %s" % fold(answer.get("text")))
        self.assertFalse(answer.get("refused"),
                         "the queued request was refused: %s" % answer.get("refusal"))
        self.assertEqual(answer.get("op"), "run_script",
                         "that answer belongs to another request: %r" % answer.get("op"))

    #   ---- ② 端口**自己**报的读数：它在队伍里等了两分钟以上 ----

    def test_its_answer_reports_waiting_longer_than_the_two_minute_constant(self):
        queued = self.answer_of("request that queued behind the long one", self.queued_proc)
        queue = queued.get("queue")
        self.assertIsInstance(queue, dict,
                              "that answer carries no queue block to read the waiting out of: %r"
                              % (queue,))
        waited = queue.get("waited_ms")
        self.assertIsInstance(waited, int, "queue.waited_ms is not a number: %r" % (waited,))
        self.assertGreater(waited, self.WAITING_FLOOR_MS,
                           "the request that queued behind the long one reports waited_ms=%r; it has to be "
                           "greater than %d. A client that half-closes is torn down at 120.0 s and loses "
                           "the answer, while the port runs to the end and writes it into a connection "
                           "nobody reads (ADR-0034); the wrapper exited %r and said: %s"
                           % (waited, self.WAITING_FLOOR_MS, self.queued_proc.returncode,
                              fold(as_text(self.queued_proc.stderr))))
        #   成对的那一半：**第一条**请求几乎没等 —— 于是「等了两分钟以上」这件事真的落在排在后面那条
        #   请求身上，而不是这一格本来就会报一个大数。
        first = self.answer_of("long request", self.long_proc).get("queue")
        self.assertIsInstance(first, dict, "the long answer carries no queue block: %r" % (first,))
        self.assertLessEqual(first.get("waited_ms"), self.FIRST_REQUEST_WAIT_CEILING_MS,
                             "the first request reports having waited %r ms too: then this criterion "
                             "cannot tell the request that queued behind it from the one that did not"
                             % (first.get("waited_ms"),))


if __name__ == "__main__":
    unittest.main()
