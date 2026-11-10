#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一次 kill 的取消落在宿主那条线程上，而不落在线上那条线程上。

判的只有产品自报的读数（一支器械 exe：它自己就是一台宿主，拿产品自己的控制端口、会话与算子调用口，自己在
主线程上转宿主的队列，行形见 tests/instrument_self_report.py 的 WIREHOST / WIRECALL / WIRESCOPE 三行）：
一次 kill 的取消（那一次按名调用）与每一次作用域收尾落在哪条线程上，以及宿主这一条线程自己是哪条。这里问的
是同一个问题：界面那一侧的跟上就挂在口的那两个回调上，于是"回调落在哪条线程"是可读的一件事。

这一次请求由这个判据从线上发
--------------------
先在一条连接上发一段死循环（那段代码先在宿主的 --dir 里落一个 held 标记再转）；标记出现 = 那一段真的在那条
宿主的线程里跑着；这一刻从另一条连接发 kill。判据在两条答案都到手之后才写 go 文件，这一跑看到它就收工。

判什么
------
一，被 kill 停下的那一跑：答案是 error，那句判词点名 kill 与 interrupt，stderr 是打断的那条 traceback。
二，kill 之后端口照旧服务：一条普通请求答出它自己写下的那一格，一条自己抛异常的脚本答出它抛的那个异常。
三，取消与每一次作用域收尾都落在宿主这条线程上：这正是这一条判据要立的事（这一条取消改之前从线上那条线程
进口，界面那一侧的回调也就跟着落到了那条线程上，那时它的深度是 2——它套在宿主那一段作用域里面）。

为什么它仍然绿（产品换一种同样正确的写法）
------------------------------------------
一、二只读答案里的那几格（status / message / stderr / result），不读措辞的顺序，也不判哪儿写的。
三只判"两个号相等"与"取消只进口了一次"，不判口怎么把这一笔排给宿主（一个标志、一条队列、一张票据都行），
也不判那一拍是在哪一行代码上取的。

判不了什么
----------
- 窗口那一侧的控件真的跟上了没有：那要一扇真的窗口（WINDOW-MODULE 那一族），这里只有宿主那一侧的回调。
- 时长与"多快收场"：不取钟、不睡，也不把任何时长交给超时参数；kill 的答案到没到就是那件事的读数。
- 宿主那条线程正卡在一条不合作的算子里的那一次调用：这一跑做不到让它收场（取消欠的是宿主那一拍，而它正卡在
  那儿），于是"kill 也能把这种调用拉回来"这件事今天没人判——要判它，先得让算子层有一个按名调用、线程安全的
  取消门，而那就不是控制口这一侧的事了。
"""
import json
import os
import shutil
import subprocess
import sys
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_port_support import kill_the_wire, run_code        # noqa: E402
import instrument_self_report as instrument                     # noqa: E402

import tmp_root                                                 # noqa: E402

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
UNIT = os.path.join(BUILD, "the_cancel_never_enters_the_door_on_the_wire_test.exe")
UNIT_HINT = ("build first (or set MMDM_BUILD): the target is the_cancel_never_enters_the_door_on_the_wire_test,"
             " declared in src/registration/CMakeLists.txt")
TMP = tmp_root.tmp_dir("t430-wire-thread")

#  这一次 kill 在口上发的按名调用：产品那一侧只有这一条取消。
CANCEL = "cancel_export"

#  那一段死循环：先把这一跑写下的东西留下（结果里一格、stdout 一行、盘上一个标记），然后转到被打断为止。
#  标记出现 = 这一跑真的进了这段代码。
STUCK = ("result['started'] = True\n"
         "print('before the loop')\n"
         "open(%r, 'w').close()\n"
         "while True:\n"
         "    pass\n")
STUCK_RESULT = {"started": True}
STUCK_STDOUT = "before the loop\n"
AFTER_THE_KILL = "result['again'] = True\n"
AFTER_THE_KILL_RESULT = {"again": True}
CRASH = "raise ValueError('boom')\n"
CRASH_NAME = "ValueError"

#  等一个可判事件（一个文件出现）的读盘次数：不是时长，等不到就是这一次的前提没成立。
ATTEMPTS = 4000000


class AHostOfItsOwn(object):
    """这一支器械自己就是一台宿主：起它、等它写下自己的端口号、收工时读它落盘的那一份自报。"""

    def __init__(self, label):
        self.dir = os.path.join(TMP, label)
        shutil.rmtree(self.dir, ignore_errors=True)
        os.makedirs(self.dir)
        if not os.path.isfile(UNIT):
            raise AssertionError("%s was not built: there is no instrument to read (%s)" % (UNIT, UNIT_HINT))
        self.proc = subprocess.Popen([UNIT, "--dir", self.dir], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     text=True, encoding="utf-8", errors="replace", cwd=ROOT)

    def wait_for_the_file(self, name, what):
        path = os.path.join(self.dir, name)
        for _ in range(ATTEMPTS):
            if os.path.isfile(path):
                return path
            if self.proc.poll() is not None:
                out, err = self.proc.communicate()
                raise AssertionError("the premise was not met (%s never appeared: the host left with rc=%r)"
                                     "\n--- its stdout\n%s\n--- its stderr\n%s"
                                     % (what, self.proc.returncode, out, err))
        raise AssertionError("%s did not appear within %d readings of the disk (the premise was not met)"
                             % (what, ATTEMPTS))

    def port(self):
        with open(self.wait_for_the_file("port", "the port this host listens on"), encoding="utf-8") as handle:
            return int(handle.read().strip())

    def say_go(self):
        open(os.path.join(self.dir, "done"), "w").close()
        out, err = self.proc.communicate()
        return {"returncode": self.proc.returncode, "stdout": out, "stderr": err,
                "reading": os.path.join(self.dir, "reading")}

    def close(self):
        if self.proc.poll() is None:
            self.proc.kill()
            self.proc.communicate()


def thread_problems(rows):
    """取消与每一次作用域收尾落在哪条线程上：只许是转宿主队列的那一条。"""
    problems = []
    hosts = [row for row in rows if row["tag"] == instrument.TAG_WIREHOST]
    if len(hosts) != 1:
        return ["the instrument named %d host thread(s) and this criterion reads exactly one: %r"
                % (len(hosts), [row["line"] for row in hosts])]
    host_thread = hosts[0]["thread"]
    cancels = [row for row in rows if row["tag"] == instrument.TAG_WIRECALL and row["name"] == CANCEL]
    if len(cancels) != 1:
        problems.append("the kill's cancel reached the door %d time(s) and one kill has to reach it once (the calls"
                        " the door spoke of were %r)"
                        % (len(cancels), [(row["name"], row["thread"], row["depth"]) for row in rows
                                          if row["tag"] == instrument.TAG_WIRECALL]))
    for row in cancels:
        if row["thread"] != host_thread:
            problems.append("the kill's cancel reached the door on thread %d at depth %d, and the host turns its"
                            " queue on thread %d: the wire thread brought the door's callbacks (and with them the"
                            " window's catch-up) onto a thread that is not the host's"
                            % (row["thread"], row["depth"], host_thread))
    for row in rows:
        if row["tag"] != instrument.TAG_WIRESCOPE:
            continue
        if row["thread"] != host_thread:
            problems.append("a scope closed on thread %d and the host's thread is %d: a listener heard that on a"
                            " thread that is not the host's" % (row["thread"], host_thread))
    return problems


def settled_problems(answer):
    """被 kill 停下的那一跑：打断是那件事，不是脚本自己抛错。"""
    problems = []
    if not isinstance(answer, dict):
        return ["the run a kill stopped never answered: %r" % (answer,)]
    if answer.get("status") != "error":
        problems.append("the run a kill stopped is not reported as error: status=%r message=%r"
                        % (answer.get("status"), answer.get("message")))
    message = str(answer.get("message") or "").lower()
    if "kill" not in message or "interrupt" not in message:
        problems.append("the answer does not say this run was interrupted by a kill (no 'kill' or no 'interrupt'):"
                        " %r" % (answer.get("message"),))
    if answer.get("result") != STUCK_RESULT:
        problems.append("result does not carry what the run wrote there before the interrupt: %r (expected %r)"
                        % (answer.get("result"), STUCK_RESULT))
    if answer.get("stdout") != STUCK_STDOUT:
        problems.append("stdout is not what the run printed before the interrupt: %r (expected %r)"
                        % (answer.get("stdout"), STUCK_STDOUT))
    stderr = answer.get("stderr")
    if not isinstance(stderr, str) or "KeyboardInterrupt" not in stderr:
        problems.append("the run a kill stopped carries no traceback of the interrupt: stderr=%r" % (stderr,))
    return problems


def after_the_kill_problems(kill, after, crash):
    """kill 之后这台宿主照旧服务，而一次普通的脚本崩溃读起来是另一件事。"""
    problems = []
    if not isinstance(kill, dict) or kill.get("status") != "ok":
        problems.append("a kill that stopped a running request is not reported as ok: %r" % (kill,))
    if not isinstance(after, dict) or after.get("status") != "ok" or after.get("result") != AFTER_THE_KILL_RESULT:
        problems.append("the port did not run a plain request after the kill: %r" % (after,))
    if not isinstance(crash, dict) or crash.get("status") != "error":
        problems.append("a script that raised is not reported as error: %r" % (crash,))
        return problems
    message = str(crash.get("message") or "")
    if CRASH_NAME not in message:
        problems.append("the message does not name the exception the script raised (no %r): %r"
                        % (CRASH_NAME, message))
    if "kill" in message.lower():
        problems.append("the script's own crash is worded as a kill: %r" % (message,))
    return problems


class TheCancelLandsOnTheHostThreadTest(unittest.TestCase):

    def test_a_kill_cancels_on_the_hosts_thread_and_the_run_it_stopped_settles(self):
        host = AHostOfItsOwn("t430")
        try:
            port = host.port()
            marker = os.path.join(host.dir, "held")
            answers = {}

            def ask():
                answers["stuck"] = run_code(port, STUCK % marker)

            stuck = threading.Thread(target=ask, daemon=True)
            stuck.start()
            #  前提：这一刻那一段代码真的在这条宿主的线程里转着（标记由它自己落盘）。
            host.wait_for_the_file("held", "the marker the stuck run writes before it loops")
            kill = kill_the_wire(port)
            stuck.join()
            after = run_code(port, AFTER_THE_KILL)
            crash = run_code(port, CRASH)
            run = host.say_go()
        finally:
            host.close()

        problems = []
        if run["returncode"] != 0:
            problems.append("the instrument left with rc=%r: its reading is not a verdict\n%s"
                            % (run["returncode"], run["stderr"]))
        if not os.path.isfile(run["reading"]):
            self.fail("the instrument wrote no reading at all (rc=%r)\n--- its stdout\n%s\n--- its stderr\n%s"
                      % (run["returncode"], run["stdout"], run["stderr"]))
        with open(run["reading"], encoding="utf-8") as handle:
            reading = instrument.parse(handle.read())
        rows = reading.rows_all
        problems += thread_problems(rows)
        problems += settled_problems(answers.get("stuck"))
        problems += after_the_kill_problems(kill, after, crash)
        print("[t430] the host turns its queue on thread %d; the door's calls and scopes: %r"
              % (reading.wire_hosts()[0]["thread"] if reading.wire_hosts() else -1,
                 [(row.get("name"), row["thread"]) for row in rows if row["tag"] == instrument.TAG_WIRECALL]))
        self.assertEqual(problems, [], "\n".join(problems) + "\nthe reading was\n%s" % reading.text)

        #  反证：把读数里的号改坏，同一个判决函数必须叫出来（判据不是空的）。
        self.assertTrue(thread_problems([dict(row, thread=row["thread"] + 1) for row in rows]) == [],
                        "every thread number moved together and the judging function went red anyway: it is not"
                        " reading the equality between the cancel's thread and the host's")
        for what, broken in (
            ("the cancel landed on another thread",
             [dict(row, thread=row["thread"] + 1) if row["tag"] == instrument.TAG_WIRECALL else row for row in rows]),
            ("the cancel never reached the door",
             [row for row in rows if row["tag"] != instrument.TAG_WIRECALL]),
            ("a scope closed on another thread",
             [dict(row, thread=row["thread"] + 1) if row["tag"] == instrument.TAG_WIRESCOPE else row for row in rows]),
            ("the instrument named no host thread",
             [row for row in rows if row["tag"] != instrument.TAG_WIREHOST]),
        ):
            self.assertTrue(thread_problems(broken), "%s: the same judging function accepted it" % what)


if __name__ == "__main__":
    unittest.main(verbosity=2)
