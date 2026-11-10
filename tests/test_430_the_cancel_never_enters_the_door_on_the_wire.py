#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一次 kill 的取消既到得了正在跑的那一段，又只把回调带到宿主那条线程上。

判的只有产品自报的读数（一支器械 exe：它自己就是一台宿主，拿产品自己的控制端口、会话与算子调用口，自己在
主线程上转宿主的队列，行形见 tests/instrument_self_report.py 的 WIREHOST / WIRECALL / WIRESCOPE / WIRELONG
四行）：那一次 kill 的取消到没到正在跑的那一段（那一段自己读"请停"那一格收场）、答案与每一次作用域收尾落在
哪条线程上，以及宿主这一条线程自己是哪条。界面那一侧的跟上就挂在口的那两个回调上，于是"回调落在哪条线程"
是可读的一件事。

这一次请求由这个判据从线上发
--------------------
那条脚本先调一次器械自己装的长算子（它一进实现就在宿主的 --dir 里落一个 held 标记，然后停在"请停"那一格
上），再转到被打断为止。标记出现 = 宿主那条线程真的卡在一条长算子里面；这一刻从另一条连接发 kill。判据在
两条答案都到手之后才写 done，这一跑看到它就收工。

判什么
------
一，取消真的到了正在跑的那一段：那一条长算子自己说它是被"请停"那一格放出来的（不是被别的什么放出来的）。
二，那一跑因此收场：答案是 error，判词点名 kill 与 interrupt，stderr 是打断的那条 traceback。
三，kill 之后端口照旧服务：一条普通请求答出它自己写下的那一格，一条自己抛异常的脚本答出它抛的那个异常。
四，取消（那一次按名调用）与每一次作用域收尾都落在宿主这条线程上：这一条改之前红 —— 那时取消从线上那条线程
进口，界面那一侧的回调也就跟着落到了那条线程上，而它的深度是 2（套在宿主那一段作用域里面）。

为什么它仍然绿（产品换一种同样正确的写法）
------------------------------------------
一、二、三只读答案里那几格与器械那一行的那一格（status / message / stderr / result / stop_asked），不读措辞
的顺序，也不判那一格记在哪一层。
四只判"两个号相等"与"取消只进口了一次"，不判口怎么把这一次进口排给宿主（一个标志、一条队列、一张票据都行），
也不判那一拍是在哪一行代码上取的。

判不了什么
----------
- 窗口那一侧的控件真的跟上了没有：那要一扇真的窗口（WINDOW-MODULE 那一族），这里只有宿主那一侧的回调。
- 时长与"多快收场"：不取钟、不睡，也不把任何时长交给超时参数；kill 的答案到没到就是那件事的读数。
- 一条不读"请停"那一格的长算子：它收不了场，而这一条判据只判"读那一格的那一段收得了场"。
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

from control_port_support import ask_the_wire, kill_the_wire, run_code     # noqa: E402
import instrument_self_report as instrument                               # noqa: E402

import tmp_root                                                           # noqa: E402

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
UNIT = os.path.join(BUILD, "the_cancel_never_enters_the_door_on_the_wire_test.exe")
UNIT_HINT = ("build first (or set MMDM_BUILD): the target is the_cancel_never_enters_the_door_on_the_wire_test,"
             " declared in src/registration/CMakeLists.txt")
TMP = tmp_root.tmp_dir("t430-wire-thread")

#  器械自己装的那一条长算子：它停在"请停"那一格上，于是"取消到没到正在跑的那一段"是可读的一件事。
LONG = "wire_probe_long"

#  这一次 kill 在口上发的按名调用：产品那一侧只有这一条取消。
CANCEL = "cancel_export"

#  那一段脚本：先卡进那条长算子，再转到被打断为止。
STUCK = ("import mmdm\n"
         "mmdm.invoke_operator(%r)\n"
         "while True:\n"
         "    pass\n" % LONG)
AFTER_THE_KILL = "result['again'] = True\n"
AFTER_THE_KILL_RESULT = {"again": True}
CRASH = "raise ValueError('boom')\n"
CRASH_NAME = "ValueError"

#  一条请求什么也不跑、由端口那一条线程当场答出来：它不是 kill，所以不动任何东西，只证明端口还活着。
PROBE = {"type": "no_such_request_type"}

#  等一个可判事件（一个文件出现、一条答案到达）的读盘 / 往返次数：不是时长，等不到就是这一次的前提没成立。
ATTEMPTS = 4000000
READINGS = 400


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

    def let_the_long_call_go(self):
        open(os.path.join(self.dir, "go"), "w").close()

    def say_go(self):
        open(os.path.join(self.dir, "done"), "w").close()
        out, err = self.proc.communicate()
        return {"returncode": self.proc.returncode, "stdout": out, "stderr": err,
                "reading": os.path.join(self.dir, "reading")}

    def close(self):
        if self.proc.poll() is None:
            self.proc.kill()
            self.proc.communicate()


def the_host_is_answering(port):
    """One round trip the wire thread answers itself: it proves the port is alive while the host is not."""
    answer = ask_the_wire(port, PROBE)
    return PROBE["type"] in str(answer.get("message"))


def wait_for_the_run(host, answers, attempts=READINGS):
    """等一条答案到达：每问一次就是一次往返，答案由那一条线程在下一个往返里送出来（不是睡，也不是取钟）。"""
    for _ in range(attempts):
        if "stuck" in answers:
            return True
        the_host_is_answering(host.port())
    return "stuck" in answers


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


def the_cancel_reached_it_problems(rows):
    """那一条长算子自己说：它是被"请停"那一格放出来的（取消真的到了正在跑的那一段）。"""
    longs = [row for row in rows if row["tag"] == instrument.TAG_WIRELONG]
    if len(longs) != 1:
        return ["the instrument reported %d long-call line(s) and this criterion reads exactly one: %r"
                % (len(longs), [row["line"] for row in longs])]
    if longs[0]["stop_asked"] != 1:
        return ["the long call a kill was asked to stop was never asked to stop (its own line says stop_asked=%d):"
                " the kill did not reach the call that was running" % longs[0]["stop_asked"]]
    return []


def stopped_problems(answer):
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
    stderr = answer.get("stderr")
    if not isinstance(stderr, str) or "KeyboardInterrupt" not in stderr:
        problems.append("the run a kill stopped carries no traceback of the interrupt: stderr=%r" % (stderr,))
    return problems


def after_the_kill_problems(kill, after, crash):
    """kill 之后这台宿主照旧服务，而一次普通的脚本崩溃读起来是另一件事。"""
    problems = []
    if not isinstance(kill, dict) or kill.get("status") != "ok":
        problems.append("a kill that stopped a running request is not reported as ok: %r" % (kill,))
    elif not str(kill.get("message") or "").strip():
        problems.append("the kill's answer says nothing about what it stopped: %r" % (kill,))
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


class TheCancelReachesTheRunningCallAndLandsOnTheHostThreadTest(unittest.TestCase):

    def test_a_kill_stops_the_running_call_and_its_cancel_lands_on_the_host_thread(self):
        host = AHostOfItsOwn("t430")
        answers = {}
        try:
            port = host.port()
            stuck = threading.Thread(target=lambda: answers.update(stuck=run_code(port, STUCK)), daemon=True)
            stuck.start()
            #  前提：这一刻宿主那条线程真的卡在那条长算子里面（标记由那一条算子自己落盘）。
            host.wait_for_the_file("held", "the marker the long call writes before it parks")
            kill = kill_the_wire(port)
            if not wait_for_the_run(host, answers):
                #  那一次调用没收场：先把它放出来（让这一跑把读数写完），下面照样红着点名。
                host.let_the_long_call_go()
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
        problems += the_cancel_reached_it_problems(rows)
        problems += stopped_problems(answers.get("stuck"))
        problems += after_the_kill_problems(kill, after, crash)
        print("[t430] the host turns its queue on thread %d; the long call was asked to stop=%r; the door's calls: %r"
              % (reading.wire_hosts()[0]["thread"] if reading.wire_hosts() else -1,
                 [row["stop_asked"] for row in reading.wire_longs()],
                 [(row.get("name"), row["thread"]) for row in rows if row["tag"] == instrument.TAG_WIRECALL]))
        self.assertEqual(problems, [], "\n".join(problems) + "\nthe reading was\n%s" % reading.text)

        #  反证：把读数里的号或那一格改坏，同一个判决函数必须叫出来（判据不是空的）。
        for what, broken_rows, judge in (
            ("the cancel landed on another thread",
             [dict(row, thread=row["thread"] + 1) if row["tag"] == instrument.TAG_WIRECALL else row for row in rows],
             thread_problems),
            ("the cancel never reached the door",
             [row for row in rows if row["tag"] != instrument.TAG_WIRECALL],
             thread_problems),
            ("a scope closed on another thread",
             [dict(row, thread=row["thread"] + 1) if row["tag"] == instrument.TAG_WIRESCOPE else row for row in rows],
             thread_problems),
            ("the instrument named no host thread",
             [row for row in rows if row["tag"] != instrument.TAG_WIREHOST],
             thread_problems),
            ("the long call was never asked to stop",
             [dict(row, stop_asked=0) if row["tag"] == instrument.TAG_WIRELONG else row for row in rows],
             the_cancel_reached_it_problems),
            ("the instrument said nothing about the long call",
             [row for row in rows if row["tag"] != instrument.TAG_WIRELONG],
             the_cancel_reached_it_problems),
        ):
            self.assertTrue(judge(broken_rows), "%s: the same judging function accepted it" % what)
        #  号是拿来比的，不是钉死的：每一行的号一起挪一格，判决不许叫。
        self.assertEqual(thread_problems([dict(row, thread=row["thread"] + 1) if "thread" in row else row
                                          for row in rows]), [],
                         "every thread number moved together and the judging function went red anyway: it is not"
                         " reading the equality between the cancel's thread and the host's")


if __name__ == "__main__":
    unittest.main(verbosity=2)
