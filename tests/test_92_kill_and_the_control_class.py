#!/usr/bin/env python3
"""控制类请求：答案不依赖窗口线程 —— kill 那两族、那封信封，以及"写不出去要有名字"。

拆自 tests/test_92_control_port.py（3891 行）：共用的起跑口、线上声明的形状与共用的读数判词在
tests/control_port_support.py。

* **控制类请求**（答案不依赖窗口线程的那一类，kill 是第一条）由端口线程**直接**答：窗口线程被一段
  不合作的脚本卡住时它照样答得出来，而它的响应**一格会话读数都不带**（那几格是"没有"，不是上一次
  的旧值；它多出来的是那一块自证的 control）。quit 在**窗口这一台**上是具名拒绝（生死归那个窗口）。
* **kill**：杀掉正在跑的那一条 + 清空队列（每条各回一句具名拒绝：什么都没做）+ **点名**它杀掉了什么。
  它绕过队列，三种结局各一个退出码。
* **kill 的另一端**：可协作取消的长活（导出）在下一个进度边界上停手，盘上什么都不留，而且那次取消
  **不留在**下一次导出上。前提**按构造**开出来（load 族票 08）：那一次导出停在产品自己那条具名的缝
  （$MMDM_EXPORT_HOLD）上、写下 <dir>/held、而端口那一格还点着它 —— 不再赌那一次 0.28 s 的烘焙
  （见 tests/test_139_the_flight_can_be_held_open.py 与 control_port_support 的 park_the_flight）。
* **没人要的活被点名**（票 05）：调用方走掉不取消那条活，但它进 status 的答案与端口自己的计数。
  那两条前提（"队伍里真的排着两条"与"端口真的看见了那个 FIN"）按构造等出来（读产品自报的
  queue.depth / control.abandoned），不再用固定睡与到点就往下走的 deadline（票 08）。
* **写不出去要有名字**（票 07）：send() 报一个错与 send() 返回 0 字节各有一行自己的警告、各有一格
  自己的计数，都由 $MMDM_CONTROL_PORT_SEND_FAULT 确定性地各造出一次。
"""

# WINDOW-MODULE: 本模块起窗口进程（**四**次：控制类信封那一臂一台、窗口线程被卡住那一臂一台、
#   可协作取消的长活那一臂一台、发送失败那一臂一台 —— 最后一台必须带着
#   $MMDM_CONTROL_PORT_SEND_FAULT 起，所以它自己付一次启动），所以它在 tests/run_all_collect.py 的
#   WINDOW_COLD_START_BUDGETS 里有一笔预算；那个数由 worker 真的数出来（数在 subprocess.Popen
#   那条缝上），不是按耗时估的。

import json
import os
import re
import subprocess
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
    CONTROL_ANSWER_FIELDS,
    EXPORT_HOLD_INJECTION,
    FIXTURES,
    INJECTED_SEND_ERROR,
    OPEN_THE_MODEL,
    PREMISE_NOT_MET,
    PUBLISHED_FILE,
    SEND_FAULT_INJECTION,
    STATUS_ANSWER_FIELDS,
    UNKNOWN_OPERATOR,
    WIDGET_OP,
    WINDOW_OP,
    Port,
    TMP,
    abandoned_problems,
    await_port_warns,
    bypass_problems,
    control_class_problems,
    count_problems,
    a_hold_dir,
    fold,
    open_the_hold,
    park_the_flight,
    parked_problems,
    port_warn_lines,
    queue_facts,
    run_cli,
    running_problems,
    send_and_stay_silent,
    set_problems,
    setUpModule,
    the_ports_own_status,
    wait_for_a_reading,              # noqa: F401 —— 一处实现（support 里那一份）
)


#: 票 07：那两行警告里"写到哪儿为止"那两个数（第几个字节 / 一共几个字节）。
BYTES_ON_THE_WIRE = re.compile(r"\((\d+) of (\d+) bytes")


# ============================ 控制类请求：答案不依赖窗口线程 ============================


#: 窗口那一台上一条 quit 的实况：生死归**眼前那个窗口**（能收掉它的那一步是关窗口），所以端口
#: 这一侧**具名拒绝**，而那一句点名那一件说了算的东西。
def the_queue_really_held_problems(reading, want):
    """「那一刻队伍里排着的**正是那几条**」这个前提成不成立 -> [点名的行]（空 = 成立）。

    读的是**产品自报**的一格（queue.depth），而且要求**正好**是那几条：多了说明那一刻还有别的活排着
    （判据要的那两条于是不是它要的那个局面），少了说明队伍没排起来 —— 两种都是**前提没满足**，判词要
    说的必须是这一句，不是"产品坏了"（census C6）。
    """
    depth = int(((reading or {}).get("queue") or {}).get("depth", -1))
    if depth != int(want):
        return ["%s: the port reports %r request(s) waiting in the queue (exactly %d are needed here), so "
                "the readings below would be about a queue that is not the one this criterion is for"
                % (PREMISE_NOT_MET, depth, int(want))]
    return []


def the_caller_really_went_away_problems(reading, baseline_depth, run_at_least_ms):
    """「那位调用方走掉这件事端口看见了、队伍里那一条还在、那条活真的跑了至少这么久」-> [点名的行]。

    三格都读**产品自报**的事实：control.abandoned（此刻无主的条数）、queue.depth（那条没人要的请求
    还在队里：peek 不看不动，也不丢请求）、control.running.running_ms（判据那个地板）。
    """
    problems = []
    control = ((reading or {}).get("control") or {})
    if int(control.get("abandoned", 0)) < 1:
        problems.append("%s: the port does not report a caller gone (%r) although one closed its connection "
                        "before the answer" % (PREMISE_NOT_MET, control.get("abandoned")))
    depth = int(((reading or {}).get("queue") or {}).get("depth", -1))
    if depth != int(baseline_depth) + 1:
        problems.append("%s: the queue holds %r request(s) after that caller went away (expected %d: the "
                        "peek must neither consume nor drop it)"
                        % (PREMISE_NOT_MET, depth, int(baseline_depth) + 1))
    running_ms = queue_facts(reading)[3]
    if running_ms < int(run_at_least_ms):
        problems.append("%s: the running request had been running %r ms while this criterion's floor is "
                        "%d ms (that floor is waited for from the port's own report)"
                        % (PREMISE_NOT_MET, running_ms, int(run_at_least_ms)))
    return problems


def window_host_quit_problems(answer):
    """窗口那一台上一条 quit 该有的几样：**具名拒绝**（refused / exit_code=2）、那句话点名那一件
    说了算的东西（眼前那个窗口）与"什么都没做"，以及一封**控制类**的信封（不带会话读数）。
    空 = 一致。

    这台宿主的生死在那个窗口手里：关窗口那一步（未保存改动那道保护在内）住在界面层，端口这一侧
    做不到。所以它答一句它做得到的话 —— 而不是答"成了"再把那一台原地留在那儿。
    """
    problems = []
    if not isinstance(answer, dict):
        return ["the quit got no answer at all: %r" % (answer,)]
    said = str(answer.get("refusal") or "")
    if answer.get("refused") is not True:
        problems.append("quit on a window host is not a refusal (refused=%r, exit_code=%r, text=%r)"
                        % (answer.get("refused"), answer.get("exit_code"), fold(answer.get("text"))))
    if answer.get("exit_code") != 2:
        problems.append("that refusal does not carry the refusal exit code: exit_code=%r"
                        % (answer.get("exit_code"),))
    if not said.strip():
        problems.append("the refusal carries no sentence saying why: %r" % (answer.get("refusal"),))
    elif "window" not in said:
        problems.append("the refusal does not name the window that decides this host's life: %s"
                        % fold(said))
    if "nothing was done" not in said:
        problems.append("the refusal does not say that nothing was done: %s" % fold(said))
    if "state" in answer:
        problems.append("that answer carries the state block (quit is control-class, so its answer "
                        "carries no session readings): %r" % sorted(answer))
    return problems


def command_line_stop_problems(proc, port):
    """命令行那条手势打在窗口那一台上：rc=2、stdout 一个字节都没有、点名那一台并带上宿主自己那
    句话。空 = 一致。

    票 06 去掉了这一处**判据自己掐的那个 5 s**（负载属于测量）：那条"跑了但判定为否"的路是
    **具名**的（rc=1 加上它那句 "the port kept answering"），所以等待与不等待由退出码与那句具名的
    话分开，不由判据量的时长分开。
    """
    problems = []
    if proc.returncode != 2:
        problems.append("--session stop reported rc=%r (a named refusal is 2): stdout=%r stderr=%r"
                        % (proc.returncode, fold(proc.stdout), fold(proc.stderr)))
    if proc.stdout.strip():
        problems.append("--session stop printed %r on stdout although nothing happened"
                        % fold(proc.stdout))
    if str(port) not in (proc.stderr or ""):
        problems.append("that refusal does not name the host it asked: %s" % fold(proc.stderr))
    if "window" not in (proc.stderr or ""):
        problems.append("that refusal does not carry the host's own sentence about the window: %s"
                        % fold(proc.stderr))
    return problems


class TheControlClassCarriesNoSessionReadingsTest(unittest.TestCase):
    # 控制类请求（kill 是第一条）的答案**不依赖窗口线程**，所以它一格会话读数都不带：那几格在这条
    # 路上是"没有"（不在响应里），而不是上一次的旧值。
    #
    # 会话先真的有读数（装载模型）—— 一个从没读过会话的端口里，"响应里没有 state"是碰巧，不是判出来
    # 的东西。
    #
    # 这一族里还判**同一张表上那一行在两台宿主上的实况**（quit）：kill 杀掉的是活，quit 问的是
    # 这一台宿主的**生死**，而生死归谁由这一台自己说。**窗口这一台**的生死在那个窗口手里 ⇒ 它答
    # 一句**具名拒绝**，而且那一封同样是控制类那封（下面那几条读数与反证都在这一处）。

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="control-class")
        cls.loaded = cls.port.ask_json({"op": "run_script", "script": OPEN_THE_MODEL})
        #   窗口那一块的样本（它是**按需**的：普通答案里没有它 —— 下面那条反证要拿一份真的贴进去）。
        cls.loaded_window = cls.port.ask_json({"op": WINDOW_OP})
        # 什么都没在跑 ⇒ 跑了，但判定否（退出码 1）。
        cls.nothing = cls.port.ask_json({"op": "kill"})
        # 它不收参数 ⇒ 具名拒绝（退出码 2）。给的还是**声明过**的字段名（script），所以这一条判的是
        # "这一条请求收不收它"，不是"认不认识这个名字"。
        cls.takes_nothing = cls.port.ask_json({"op": "kill", "script": "1 + 1"})
        # 表外的字段 ⇒ 同样是具名拒绝。
        cls.unknown_field = cls.port.ask_json({"op": "kill", "definitely_not_a_field": 1})
        #   status 也进了这一类（票 04）：它由端口线程答，所以它那一封同样一格会话读数都不带。
        cls.status = cls.port.ask_json({"op": "status"})
        #   让**这一台**（带窗口那一台）退：它的生死在那个窗口手里，所以端口这一侧是**具名拒绝**
        #   （关窗口才是把它收掉的那一步）—— 这一封同样是控制类那封。
        cls.quit = cls.port.ask_json({"op": "quit"})
        #   普通那一封（带会话读数与活控件读数的）从一条窗口线程答的读数请求里读。
        cls.after = cls.port.ask_json({"op": WIDGET_OP})

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_the_session_really_had_readings_to_be_stale_with(self):
        # 控制组：这个会话**有**读数（否则"控制类回答里没有读数"可能只是"谁都没有读数"）。
        self.assertTrue(self.loaded["state"]["has_model"],
                        "this window has no session readings at all, so 'the answer carries none' has no "
                        "discriminating power: %s" % fold(self.loaded["text"]))
        self.assertIn("state", self.loaded, "the ordinary answer has no state cell to compare against")
        self.assertIn("window", self.loaded_window,
                      "the window request got no window block to paste from (the counter-proof below pastes one)")

    def test_the_control_class_answer_carries_no_session_reading(self):
        for name, response in (("nothing was running", self.nothing),
                               ("the request was refused", self.takes_nothing),
                               ("a status request", self.status),
                               ("quit on a window host", self.quit)):
            with self.subTest(case=name):
                problems = control_class_problems(response)
                self.assertEqual(problems, [], "%s" % problems)

    def test_its_field_set_is_the_declared_response_minus_the_readings(self):
        # 集合是**声明**出来的：响应的字段 == 声明表那几格 − 那几格会话读数 + 那一块 control。
        # 少一格、多一格都点名。kill 答的是那一封；**端口状态多一格**（本宿主服务哪些请求）。
        for name, response, wanted in (("a kill answer", self.nothing, CONTROL_ANSWER_FIELDS),
                                       ("a status answer", self.status, STATUS_ANSWER_FIELDS)):
            with self.subTest(case=name):
                problems = set_problems(wanted, sorted(response.keys()),
                                        "a field of a control-class answer")
                self.assertEqual(problems, [], "%s" % problems)

    def test_a_named_request_cell_that_is_not_one_of_the_two_shapes_is_red(self):
        # 反证：control 里那两格「点名一条请求」的读数（killed / running）只能两形状之一 —— null，
        # 或者 op / connection / peer / running_ms。多一格、少一格、换成一个数都必须点名。
        long = {"op": "run_script", "connection": 1, "peer": "127.0.0.1:1", "running_ms": 5}
        short = {"op": "run_script", "connection": 1, "peer": "127.0.0.1:1"}
        shapes = (dict(long, extra_cell=1), short, 7)
        for field in ("killed", "running"):
            for shape in shapes:
                with self.subTest(field=field, shape=shape):
                    broken = dict(self.nothing)
                    broken["control"] = dict(self.nothing["control"], **{field: shape})
                    problems = control_class_problems(broken)
                    self.assertTrue(problems, "control.%s=%r is still green => that shape has to be judged"
                                    % (field, shape))
                    self.assertIn(field, " ".join(problems))
        # 控制组：null 与那四格两形状都是绿（红的是第三个形状，不是这两格本身）。
        for field in ("killed", "running"):
            for shape in (None, long):
                with self.subTest(field=field, shape=shape):
                    good = dict(self.nothing)
                    good["control"] = dict(self.nothing["control"], **{field: shape})
                    self.assertEqual(control_class_problems(good), [])

    def test_a_stale_reading_in_a_control_class_answer_is_red(self):
        # 反证：把上一次那条普通回答里的 state / window 贴进 kill 的回答里（"旧值"那一种失败）
        # ⇒ 上面那条必须红，并点名那两格。
        stale = dict(self.nothing)
        stale["state"] = self.loaded["state"]
        stale["window"] = self.loaded_window["window"]
        problems = control_class_problems(stale)
        self.assertTrue(problems, "after pasting the previous answer's readings in, that criterion is still "
                                  "green => it spins on nothing")
        self.assertIn("state", " ".join(problems))
        self.assertIn("window", " ".join(problems))

    def test_a_control_answer_without_its_control_block_is_red(self):
        # 反证：把那一块自证的字据拿掉 ⇒ 集合那条必须红。
        stripped = {key: value for key, value in self.nothing.items() if key != "control"}
        problems = set_problems(CONTROL_ANSWER_FIELDS, sorted(stripped.keys()),
                                "a field of a control-class answer")
        self.assertTrue(problems, "after dropping the control block the two-way verdict is still green => "
                                  "it spins on nothing")
        self.assertIn("control", " ".join(problems))

    def test_killing_nothing_is_the_ran_and_judged_no_exit_code(self):
        self.assertFalse(self.nothing["refused"],
                         "kill with nothing running came back refused (it is 'ran, verdict no'): %s"
                         % self.nothing["refusal"])
        self.assertEqual(self.nothing["exit_code"], 1,
                         "kill with nothing running is not the judged-no exit code: %r"
                         % self.nothing["exit_code"])
        self.assertIs(self.nothing["ok"], False,
                      "ok has to be false when this answer's own verdict is no: %r" % self.nothing["ok"])

    def test_the_control_block_says_nothing_was_killed_and_nothing_was_cleared(self):
        block = self.nothing["control"]
        self.assertIsNone(block["killed"],
                          "nothing was running, so control.killed must be null - 'none' is null, never the "
                          "previous answer's value: %r" % block)
        self.assertEqual(block["cleared"], 0, "nothing was queued, so nothing could be cleared: %r" % block)

    def test_a_kill_request_that_carries_an_argument_is_refused_by_name(self):
        for name, response, needle in (("a field it does not take", self.takes_nothing, "script"),
                                       ("a field nobody declares", self.unknown_field,
                                        "definitely_not_a_field")):
            with self.subTest(case=name):
                self.assertTrue(response["refused"], "%s was not refused: %s" % (name, response["text"]))
                self.assertEqual(response["exit_code"], 2,
                                 "the refusal must go through the one exit code map: %r"
                                 % response["exit_code"])
                self.assertIn(needle, response["refusal"],
                              "the refusal does not name it: %s" % response["refusal"])

    def test_a_kill_that_killed_nothing_says_so(self):
        for name, response in (("nothing running", self.nothing), ("refused", self.takes_nothing),
                               ("unknown field", self.unknown_field)):
            with self.subTest(case=name):
                block = response.get("control") or {}
                self.assertIsNone(block.get("killed"),
                                  "a kill that killed nothing must say so (killed: null): %r" % block)
                self.assertEqual(block.get("cleared", -1), 0,
                                 "this one cleared a queue it should not have touched: %r" % block)

    def test_the_session_and_the_queue_were_untouched_by_those_three(self):
        # "什么都没做"的字据在**下一次**普通回答里：读数照旧、队伍是空的，而且那块 control **不在**
        # 普通回答里（它只属于端口线程自己答出来的那些）。
        for field in ("has_session", "has_model", "model_path", "frame", "bones", "undo_depth", "account_lines"):
            with self.subTest(field=field):
                self.assertEqual(self.after["state"][field], self.loaded["state"][field],
                                 "one of those kills changed the %s of the session (a kill with nothing "
                                 "running did nothing)" % field)
        self.assertNotIn("control", self.after,
                         "an ordinary answer carries the control block (that block belongs to the answers the "
                         "wire thread produced): %r" % sorted(self.after.keys()))
        self.assertEqual(int(self.after["queue"]["depth"]), 0,
                         "the queue is not empty after those: %r" % self.after["queue"])
        self.assertEqual(int(self.after["queue"]["cleared"]), 0,
                         "something was cleared: %r" % self.after["queue"])

    #   ---- quit 打在**窗口这一台**上：具名拒绝，而且什么都没做 ----

    def test_quit_on_a_window_host_is_refused_by_name(self):
        #   同一张表上那一行说的是两台宿主的实况：生死归自己的那一台照它说的走（真的退）；生死归
        #   这个窗口的这一台答一句**具名拒绝** —— 能收掉它的是关窗口那一步，端口做不到。
        problems = window_host_quit_problems(self.quit)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_that_refusal_did_nothing_and_the_host_is_still_serving(self):
        #   一句具名拒绝要配得上"什么都没做"：那一台照旧在这一份数据根上服务，而且**它自己那份文件
        #   里写的还是它**（拒绝不是"我把它收掉了但没告诉你"）。
        status = self.port.ask_json({"op": "status"})
        self.assertEqual(int(status.get("port", 0)), self.port.port,
                         "the host stopped answering its own port after that refusal: %r"
                         % fold(json.dumps(status)))
        self.assertIsNone(self.port.proc.poll(),
                          "the window process is gone although the port refused to take it down")
        published = self.port.port_file
        self.assertIsNotNone(published, "the host's own port file is gone after that refusal: %s"
                             % sorted(os.listdir(os.path.join(self.port.data, "config"))))
        self.assertEqual(int(published["port"]), self.port.port,
                         "the port file no longer names the host that is still serving: %r" % published)
        #   而会话那一侧也照旧：那一封拒绝没有清队列（队是空的、什么都没被清掉）。
        self.assertEqual(int(self.after["queue"]["depth"]), 0, "the queue is not empty: %r" % self.after["queue"])
        self.assertEqual(int(self.after["queue"]["cleared"]), 0,
                         "that refusal cleared something: %r" % self.after["queue"])

    def test_the_command_line_gesture_reports_that_named_fact(self):
        #   命令行那条手势打在这一台上：它报的是**宿主自己那句话**（一句具名事实），而不是等 10 s
        #   之后报一句"跑了但判定为否" —— 那一段等待把一句事实换成了一段时间。
        env = dict(os.environ)
        env["MMDM_DATA_DIR"] = self.port.data
        stopped = run_cli("--session", "stop", env=env)
        problems = command_line_stop_problems(stopped, self.port.port)
        self.assertEqual(problems, [], "\n".join(problems))
        #   这一台照旧活着（那条手势什么都没做），而且它那份文件还在。
        self.assertIsNone(self.port.proc.poll(), "the window process is gone after --session stop")
        self.assertTrue(os.path.isfile(os.path.join(self.port.data, "config", PUBLISHED_FILE)),
                        "--session stop removed the port file of a host that is still serving")

    def test_a_quit_answer_that_says_it_went_down_goes_red(self):
        #   反证：同一处判定喂一封"它答应了"的 quit（exit_code=0）必须红；喂一封没点名那个窗口的
        #   拒绝也必须红；喂一封带着 state 的（不是控制类那封）也必须红。
        good = {"refused": True, "exit_code": 2,
                "refusal": "control_port: refusing: this host's life belongs to the window in front of "
                           "it; nothing was done"}
        self.assertEqual(window_host_quit_problems(good), [], "the control group is red to begin with")
        agreed = dict(good, refused=False, exit_code=0,
                      text="quit ran: this answer goes out and then the host exits")
        problems = window_host_quit_problems(agreed)
        self.assertTrue(problems, "an answer that says the host went down is still green: this "
                                  "criterion would never notice the window host staying where it was")
        self.assertIn("not a refusal", "\n".join(problems))
        nameless = dict(good, refusal="control_port: refusing: nothing was done")
        self.assertTrue(window_host_quit_problems(nameless),
                        "a refusal that does not name what decides this host's life is still green")
        carrying = dict(good, state={})
        self.assertTrue(window_host_quit_problems(carrying),
                        "a control-class answer that carries session readings is still green")
        #   命令行那一侧：rc=1（"跑了但判定为否"，也就是那一档**等完了**）必须红 —— 这一条不看
        #   时长（票 06）：那条路的名字就是那个退出码与它自己那句话。
        slow = subprocess.CompletedProcess([], 1, "",
                                           "[SESSION] stop address=127.0.0.1 port=1 exit_code=1 "
                                           "reason=\"the port kept answering\"")
        problems = command_line_stop_problems(slow, 1)
        self.assertTrue(problems, "a stop that reports 'judged no' is still green")
        joined = "\n".join(problems)
        self.assertIn("rc=1", joined)


# ============================ kill：窗口线程被卡住时唯一的出口 ============================


class TheKillRunsWhileTheWindowThreadIsWedgedTest(unittest.TestCase):
    # 窗口线程被一段**不合作**的纯 Python 死循环卡住时，kill 是唯一的出口：它由端口线程当场答
    # （不等那段循环结束），杀掉正在跑的那一条、清空队列（每条各回一句具名拒绝：什么都没做），并且
    # **点名**它杀掉了什么（哪条请求、谁的、跑了多久）。
    #
    # 同一个局面里还判**票 04 那一格**：一条 status 也由端口线程当场答出（同一个 5 s 口径），答案里
    # 没有会话读数，而它的 control.running **点名**了此刻在跑的那一条（与 kill 那一格同形、同一处
    # 事实）。反证：把那一行改回非控制类 ⇒ 它得等那段死循环，这一条必须红。
    #
    # 这一段是**真的**把窗口卡住：那一段脚本先写一个标记文件再死循环，判据等**队伍里真的排着那两条**
    # （端口自报的 queue.depth；那一刻那段脚本一定已经在里面了 —— 队伍排不起来就是它没在跑）才往下走。
    # 杀完之后窗口必须**又响应**。这一段里没有一个时长：那几条"再等一会儿就大概好了"的前提（0.3 s 的
    # FIN 余量、1 s 的 running 地板、30 s 的 depth deadline）都改成等**产品自报**的那几格（票 08）。

    #: 「它跑了多久」那一格的地板（毫秒）：等的是**产品自报**的 control.running.running_ms 到了这个
    #: 数（判据自己不掐表、也不睡 —— 票 08 把这一位以前那个 time.sleep(1.0) 的前提按构造开出来），
    #: 所以下面那两条判 running_ms 的读数读的是一位**按构造**成立的地板。
    RUNNING_FLOOR_MS = 1000
    #: 「没有人来问的那段长活」那个地板（毫秒）：等的是**产品自报**的 control.running.running_ms
    #: 到了这个数（票 06 把那一段 1.5 s 的判据掐表换成了这一格；地板量到的数一律是产品自报的）。
    LONG_RUNNING_FLOOR_MS = 1500
    #: 那两条排队的请求：窗口线程被占住，它们只能在队伍里等。
    QUEUED_ONE = "import mmdm\nmmdm.invoke_operator('state')['data']\n"
    QUEUED_TWO = "2 + 2"
    #   票 06 删掉了这里那个 5 s 的阈值（"一条 status 必须 5 s 内答出来"）：判"它由端口线程当场
    #   答出、没有等前面那一条"靠的是**产品自报**的两样 —— queue 那两格是 0（它没进过队列）与
    #   "答出来的时候窗口线程**还**卡在那段死循环里"这件事本身，不由判据掐的秒数。

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="kill")
        #   普通那一封的样本：一条窗口线程答的读数请求（status 答的是控制类那一封），以及那条点名问
        #   窗口读数的请求（窗口那几格在它那一封里）。
        cls.before = cls.port.ask_json({"op": WIDGET_OP})
        cls.before_window = cls.port.ask_json({"op": WINDOW_OP})
        # 普通那一封上的第三种结局（被拒，退出码 2）：判「两封信封对同一个结局给同一个答案」要用它，
        # 而它不必等窗口卡住 —— 一个谁都没有的算子名当场被具名拒绝（什么都没做）。
        cls.unknown_operator = cls.port.ask_json({"op": "run_operator", "operator": UNKNOWN_OPERATOR})
        cls.marker = os.path.join(cls.port.data, "spinning.marker")
        spin = ("import pathlib\n"
                "pathlib.Path(%r).write_text('spinning')\n"
                "while True:\n"
                "    pass\n" % cls.marker)
        answers = {}

        def spin_it():
            answers["spin"] = cls.port.ask_json({"op": "run_script", "script": spin})

        cls.spin_thread = threading.Thread(target=spin_it, daemon=True)
        cls.spin_thread.start()
        #   前提之一（票 08 按构造）：**先**等那段脚本真的在跑 —— 产品自报的 control.running 点名它，
        #   而这一刻队伍是空的。那两条排队的请求在这之后才发出去，于是"它们排在窗口那条线程后面"是
        #   构造出来的，不是"看端口先读走谁"。
        wait_for_a_reading(the_ports_own_status(cls.port),
                           lambda reading: queue_facts(reading)[0] == "run_script")
        #   那两条排队的请求（窗口线程被那段死循环占着，它们只能在队伍里等）。
        queued = {}

        def ask_queued(key, code):
            queued[key] = cls.port.ask_json({"op": "run_script", "script": code})

        cls.queue_threads = [threading.Thread(target=ask_queued, args=("one", cls.QUEUED_ONE), daemon=True),
                             threading.Thread(target=ask_queued, args=("two", cls.QUEUED_TWO), daemon=True)]
        for thread in cls.queue_threads:
            thread.start()
        #   前提之二：队伍里排着的**正是那两条** —— 等的是**端口自报**的 queue.depth（正好 2），而不是
        #   "睡 1 秒大概就读完了"（以前这里是 time.sleep(1.0)，外加一个 30 s 的 deadline 循环到点就往下
        #   走：census C6「red 里看不出前提没满足」）。那一刻那段脚本一定已经进了它第一行：队伍排得起来
        #   正是因为窗口线程卡在里面。
        cls.abandoned_before = wait_for_a_reading(
            the_ports_own_status(cls.port),
            lambda reading: (queue_facts(reading)[0] == "run_script"
                             and int(reading["queue"]["depth"]) == 2))
        cls.marker_appeared = os.path.exists(cls.marker)
        cls.wedged = cls.spin_thread.is_alive()

        # 被拒的那一条：给了一个它不收的字段 ⇒ 具名拒绝，而且**什么都没做**（死循环还在跑）。
        cls.refused = cls.port.ask_json({"op": "kill", "script": "1 + 1"})
        cls.still_wedged_after_the_refusal = cls.spin_thread.is_alive()

        # 票 05 那一格：一条**没人要的**请求 —— 窗口被占住，它只能在队伍里排着，而它的调用方在答案
        # 写出来之前就**走掉了**（close 送 FIN）。它要是真的跑了就会留下那个标记文件，所以"标记不在"
        # 是"kill 把它清掉了"的读数。基线就是上面那一份读数（那一刻队伍里排着的正是那两条）。
        cls.abandoned_marker = os.path.join(cls.port.data, "abandoned-never-ran.marker")
        if os.path.exists(cls.abandoned_marker):
            os.remove(cls.abandoned_marker)
        cls.baseline_depth = int(cls.abandoned_before["queue"]["depth"])
        #   前提之三：那条正在跑的活已经跑了至少 RUNNING_FLOOR_MS（地板）—— 等**产品自报**的那一格
        #   （control.running.running_ms）：判据自己不掐表、也不睡。它在发那条"没人要的"请求**之前**，
        #   于是最后那一等只需要等"端口看见了那位调用方走掉"这一件事。
        wait_for_a_reading(the_ports_own_status(cls.port),
                           lambda reading: queue_facts(reading)[3] >= cls.RUNNING_FLOOR_MS)
        send_and_stay_silent(cls.port.port, json.dumps(
            {"op": "run_script",
             "script": "import pathlib\npathlib.Path(%r).write_text('ran')\n" % cls.abandoned_marker}))

        # 票 04 那一格：窗口被占住时一条 status 由端口线程当场答出，并**点名**此刻在跑的那一条。
        # 它排在那两条之后、kill 之前 —— 这一刻窗口线程真的卡在那段死循环里，队伍里真的排着三条。
        # 票 05：这一条**不设界**（原来是"阈值再多几秒"）—— 那一行被改回非控制类时，"等不到"的结局
        # 由 runner 那道停滞检测给（整块记未判定），不再是这里写一个秒数。
        #   前提之四（票 08 按构造）：那位调用方走掉这件事端口看见了（control.abandoned >= 1；以前靠
        #   睡 0.3 s 赌它看见），而那条没人要的请求**还在队伍里**（depth = 基线 + 1：peek 不看不动，
        #   也不丢请求）。上面那三条都已经等到了，所以这一等只等这一件。
        cls.wedged_status = None
        cls.wedged_status_failure = ""
        try:
            cls.wedged_status = wait_for_a_reading(
                the_ports_own_status(cls.port),
                lambda reading: (int((reading.get("control") or {}).get("abandoned", 0)) >= 1
                                 and int(reading["queue"]["depth"]) == cls.baseline_depth + 1))
        except OSError as exc:
            cls.wedged_status_failure = "%s: %s" % (type(exc).__name__, exc)
        cls.still_wedged_after_the_status = cls.spin_thread.is_alive()


        cls.kill = cls.port.ask_json({"op": "kill"})
        cls.spin_thread.join()
        for thread in cls.queue_threads:
            thread.join()
        cls.spun = answers.get("spin")
        cls.queued_one = queued.get("one")
        cls.queued_two = queued.get("two")
        # 杀完之后：什么都没在跑的那一档（退出码 1），然后是正常的短活（窗口又响应了）。
        cls.nothing = cls.port.ask_json({"op": "kill"})
        cls.after = cls.port.ask_json({"op": "run_script", "script": "1 + 1"})
        # 「没有执行预算」那一臂：同一条窗口里，一段**没人来问**的纯 Python 循环 ⇒ 跑到底。它跑到
        # 自己最后一行才写下那个"跑完了"的文件（被打断的话它就写不到）。
        #   那一段的长度**按构造**开出来（票 06）：它等判据写下的那个 <may-stop> 才收尾，而判据写下
        #   它的时刻由**产品自报**的 control.running.running_ms 到了 LONG_RUNNING_FLOOR_MS 决定 ——
        #   判据自己不掐表、脚本里也不再有 time（以前是判据掐着那一段 1.5 s 的墙上时间当地板）。
        cls.long_sentinel = os.path.join(cls.port.data, "long-run-finished.marker")
        cls.long_release = os.path.join(cls.port.data, "long-run-may-stop.marker")
        for path in (cls.long_sentinel, cls.long_release):
            if os.path.exists(path):
                os.remove(path)
        long_run = {}

        def run_long():
            long_run["answer"] = cls.port.ask_json(
                {"op": "run_script",
                 "script": "import pathlib\nn = 0\nwhile not pathlib.Path(%r).exists():\n    n += 1\n"
                           "pathlib.Path(%r).write_text(str(n))\n"
                           % (cls.long_release, cls.long_sentinel)})

        cls.long_thread = threading.Thread(target=run_long, daemon=True)
        cls.long_thread.start()
        #   前提按构造：产品自己报出那段活正在跑、而且已经跑了至少 LONG_RUNNING_FLOOR_MS（地板读的是
        #   产品自报的那一格）。这一段没人要求它停下 —— 放它走之后它一定跑到底。
        cls.long_running = wait_for_a_reading(
            the_ports_own_status(cls.port),
            lambda reading: (queue_facts(reading)[0] == "run_script"
                             and queue_facts(reading)[3] >= cls.LONG_RUNNING_FLOOR_MS))
        open(cls.long_release, "w", encoding="utf-8").write("go")
        cls.long_thread.join()
        cls.long_run = long_run.get("answer")
        #   "没有执行预算"那一格：那一段活自己的控制类计数与**紧接着**（这中间没有别的控制类请求）
        #   一条普通请求的读数一致 ⇒ 没有人对它按过一次打断。票 06：这一格原来与 after 那份读数比，
        #   而 after 取在那一等之前 —— 上面那条"等 running_ms 地板"会顺手答掉几条 status，所以这一格
        #   现在取自它**之后**的第一条请求（同一件事，读数换成紧邻的）。
        cls.long_after = cls.port.ask_json({"op": "run_script", "script": "1 + 1"})

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_the_window_thread_really_was_wedged(self):
        self.assertTrue(self.marker_appeared,
                        "the run-away script never reached its first line (%s did not appear), so nothing "
                        "was wedged and this whole class judges nothing" % self.marker)
        self.assertTrue(self.wedged,
                        "the run-away script had already been answered before the kill went out (this class "
                        "judges nothing)")
        #   两条前提（票 08 按构造等出来的）：队里真的排着那两条、那位调用方走掉这件事端口看见了、
        #   而那条活真的跑了至少 RUNNING_FLOOR_MS。红了要点名**前提没满足**，不是"产品坏了"。
        problems = the_queue_really_held_problems(self.abandoned_before, 2)
        problems += the_caller_really_went_away_problems(self.wedged_status, self.baseline_depth,
                                                        self.RUNNING_FLOOR_MS)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_premise_judgements_name_the_premise_when_the_queue_never_filled(self):
        #   反证：两条前提判定各喂一份坏读数（队没排满 / 端口没报出那位调用方走掉 / 那条没人要的请求
        #   不在队里 / 那个地板没到）都必须红并点名**前提**。
        good = {"queue": {"depth": 3, "polls": 9},
                "control": {"abandoned": 1, "running": {"op": "run_script", "running_ms": 1500}}}
        self.assertEqual(the_queue_really_held_problems(good, 3), [], "the control group is red to begin with")
        self.assertEqual(the_caller_really_went_away_problems(good, 2, 1000), [],
                         "the control group is red to begin with")
        broken_cases = (
            ("the queue never filled up", {"queue": {"depth": 0},
                                           "control": {"abandoned": 1,
                                                       "running": {"op": "run_script", "running_ms": 1500}}}),
            ("the caller gone was never reported", {"queue": {"depth": 3},
                                                    "control": {"abandoned": 0,
                                                                "running": {"op": "run_script",
                                                                            "running_ms": 1500}}}),
            ("the request that went away left the queue", {"queue": {"depth": 0},
                                                           "control": {"abandoned": 1,
                                                                       "running": {"op": "run_script",
                                                                                   "running_ms": 1500}}}),
            ("the running floor was never reached", {"queue": {"depth": 3},
                                                     "control": {"abandoned": 1,
                                                                 "running": {"op": "run_script",
                                                                             "running_ms": 10}}}))
        for label, broken in broken_cases:
            with self.subTest(broken=label):
                problems = (the_queue_really_held_problems(broken, 3)
                            + the_caller_really_went_away_problems(broken, 2, 1000))
                self.assertTrue(problems, "%s leaves the premise green: it judges nothing" % label)
                self.assertTrue(all(PREMISE_NOT_MET in line for line in problems),
                                "that red does not name the premise: %s" % "\n".join(problems))

    # ---- ④b 窗口被占住时那条 status：当场答出，并点名在跑的那一条（票 04） ----

    def the_wedged_status(self):
        """窗口被占住时那条 status 的答案（它没答出来 = 它等了，那正是这条判据要抓的那件事）。"""
        self.assertIsNotNone(
            self.wedged_status,
            "the status never came back while the window's thread was stuck in an endless loop: it waited "
            "for the request in front of it instead of being answered on the wire thread%s"
            % ((" - " + self.wedged_status_failure) if self.wedged_status_failure else ""))
        return self.wedged_status

    def test_the_status_is_answered_while_the_window_thread_is_stuck(self):
        # 旧语义的读数（实测）：同一条请求会等到那段死循环结束，queue.waited_ms=118815。现在它由端口
        # 线程当场答出（票 06：那件事读的是下面那两条**产品自报**的事实，不是判据掐的秒数）。
        self.assertTrue(self.still_wedged_after_the_status,
                        "the run-away script had already been answered before the status went out, so this "
                        "criterion judges nothing")
        self.the_wedged_status()
        self.assertEqual(self.wedged_status["exit_code"], 0,
                         "the status was not judged yes: %s"
                         % fold(self.wedged_status.get("refusal") or self.wedged_status["text"]))
        self.assertFalse(self.wedged_status["refused"],
                         "the status was refused: %s" % self.wedged_status["refusal"])
        #   这一条判"它没有等前面那一条"：答出来的时候窗口线程还卡着（上面那两处断言），而且
        #   queue 那两格是 0（下面那条 —— 它没进过队列）。反证：把那一行改回非控制类请求 ⇒ 这条
        #   status 会等到那段死循环结束才回来，于是上面那条 still_wedged 立刻红。
        problems = control_class_problems(self.wedged_status)
        self.assertEqual(problems, [], "%s" % problems)
        problems = bypass_problems(self.wedged_status)
        self.assertEqual(problems, [], "%s" % problems)

    def test_the_status_names_the_request_that_is_running(self):
        problems = running_problems(self.the_wedged_status(), min_running_ms=self.RUNNING_FLOOR_MS)
        self.assertEqual(problems, [], "%s" % problems)
        running = self.wedged_status["control"]["running"]
        self.assertEqual(running["op"], "run_script", "the status names the wrong request: %r" % (running,))
        # 同一处事实，不是第二份记账：kill 稍后杀的那条与这条 status 点名的是**同一条请求**。
        killed = self.kill["control"]["killed"]
        self.assertEqual(int(killed["connection"]), int(running["connection"]),
                         "the status and the kill name two different requests for one and the same running "
                         "one (%r vs %r): that reading is one fact, not a second mechanism" % (running, killed))
        self.assertEqual(str(killed["op"]), str(running["op"]),
                         "the two readings name different ops for one and the same running request: %r vs %r"
                         % (running, killed))

    def test_a_status_that_waited_its_turn_is_red(self):
        # 反证：把这一条当成"排进队伍里等到的"（旧语义）⇒ 那两格立刻红。
        queued_like = dict(self.wedged_status)
        queued_like["queue"] = dict(self.wedged_status["queue"])
        queued_like["queue"]["waited_polls"] = 7
        queued_like["queue"]["waited_ms"] = 350
        queued_like["queue"]["control_answers"] = 0
        self.assertTrue(bypass_problems(queued_like),
                        "after putting the status in the queue that criterion is still green => it spins on "
                        "nothing")

    def test_a_status_that_names_no_running_request_is_red(self):
        # 反证：一条什么也没点名的 status（running 是 null）⇒ 点名那条必须红并点名那一格。
        silent = dict(self.the_wedged_status())
        silent["control"] = dict(self.wedged_status["control"], running=None)
        problems = running_problems(silent)
        self.assertTrue(problems, "a status that names nothing while one is running is still green => that "
                                  "criterion spins on nothing")
        self.assertIn("running", " ".join(problems))

    # ---- 票 05：没人要的活被点名（与票 07「写不出去要有名字」互相点名：这张管"谁还在等"） ----

    def test_a_status_names_the_queued_request_nobody_is_waiting_for(self):
        # 调用方走掉（close 送 FIN）之后，一条 status 必须报出"有一条没人要的" —— 而它还在队伍里排着
        # （这条判据让那两条普通请求先排好队，再让第三条的调用方消失）。两条读数各司其职：
        # control.abandoned 是**此刻**无主的条数，queue.abandoned 是**累计**发现过的条数。
        before = self.abandoned_before
        self.assertIsNotNone(before, "this criterion never got its baseline status")
        self.assertEqual(int((before.get("control") or {}).get("abandoned", -1)), 0,
                         "something was already unowned before this criterion let a caller go: %r"
                         % (before.get("control"),))
        self.assertEqual(int(before["queue"]["abandoned"]), 0,
                         "the cumulative reading was not zero before this criterion let a caller go: %r"
                         % before["queue"])
        response = self.the_wedged_status()
        problems = abandoned_problems(response)
        self.assertEqual(problems, [], "%s" % problems)
        self.assertEqual(int(response["control"]["abandoned"]), 1,
                         "the status names %r unowned requests while exactly one caller went away: %r"
                         % (response["control"]["abandoned"], response["control"]))
        self.assertEqual(int(response["queue"]["depth"]), int(before["queue"]["depth"]) + 1,
                         "the request nobody is waiting for is not the one still sitting in the queue "
                         "(%r -> %r): the peek must not consume anything, and it must not drop the "
                         "request either" % (before["queue"], response["queue"]))
        #   而 running 照旧点名那段死循环：一个是"谁在跑"，一个是"谁还在等"，两条读数同时在场。
        self.assertEqual((response["control"]["running"] or {}).get("op"), "run_script",
                         "the running reading was lost while the unowned one was judged: %r"
                         % (response["control"],))
        self.assertEqual(int(response["queue"]["started"]) - int(response["queue"]["answers"]), 1,
                         "the two readings disagree about how many requests are in flight: %r"
                         % response["queue"])

    def test_the_unowned_request_never_ran(self):
        # 它被标成无主**不取消**它（取消的出口只有 kill），而这条窗口里 kill 紧跟着就到了 ⇒ 它拿到的
        # 是具名拒绝、一个字都没跑。它要是跑了，那个标记文件就会出现。
        self.assertFalse(os.path.exists(self.abandoned_marker),
                         "the request nobody was waiting for ran anyway (it left its marker): %s"
                         % self.abandoned_marker)

    def test_the_two_abandoned_readings_are_two_different_things(self):
        # kill 把那条清掉之后：**此刻**那一格回到零，**累计**那一格不回落 —— 所以它们是两个数，不是
        # 同一个数的两种写法（前者问"谁还在等"，后者是端口自己的账）。
        self.assertEqual(int(self.nothing["control"]["abandoned"]), 0,
                         "something is still unowned after the kill cleared that request: %r"
                         % self.nothing["control"])
        self.assertGreaterEqual(int(self.nothing["queue"]["abandoned"]), 1,
                                "the cumulative reading forgot the caller that went away: %r"
                                % self.nothing["queue"])
        self.assertEqual(int(self.after["queue"]["abandoned"]), int(self.nothing["queue"]["abandoned"]),
                         "the two ordinary answers after the kill disagree about the cumulative reading: "
                         "%r vs %r" % (self.after["queue"], self.nothing["queue"]))

    def test_a_status_that_names_nobody_unowned_is_red(self):
        #   反证：把那一格抹成零（= peek 什么都没发现）⇒ 上面那条判据必须红并点名那一格；真读数上是绿的。
        silent = dict(self.the_wedged_status())
        silent["control"] = dict(self.wedged_status["control"], abandoned=0)
        problems = abandoned_problems(silent)
        self.assertTrue(problems, "a status that reports nobody unowned while a caller is gone is still "
                                  "green => that criterion spins on nothing")
        self.assertIn("abandoned", " ".join(problems))
        self.assertEqual(abandoned_problems(self.the_wedged_status()), [],
                         "control group: the real reading has to pass that criterion")

    def test_a_named_request_cell_that_is_not_a_count_is_red(self):
        #   反证：control.abandoned 是"此刻有几条"⇒ 只有计数那一个形状；换成一个 bool / 一个负数
        #   都必须点名。
        self.assertEqual(count_problems(2, "control.abandoned"), [],
                         "control group: a plain count has to pass the shape criterion")
        for shape in (True, -1, "one", None):
            with self.subTest(shape=shape):
                broken = dict(self.nothing)
                broken["control"] = dict(self.nothing["control"], abandoned=shape)
                problems = control_class_problems(broken)
                self.assertTrue(problems, "control.abandoned=%r is still green => that cell has a shape to "
                                          "judge" % (shape,))
                self.assertIn("abandoned", " ".join(problems))

    def test_the_kill_was_answered_while_the_window_thread_was_stuck(self):
        self.assertFalse(self.kill["refused"], "the kill itself was refused: %s" % self.kill["refusal"])
        self.assertEqual(self.kill["exit_code"], 0,
                         "the kill is not the killed-one exit code: %r" % self.kill["exit_code"])
        self.assertIs(self.kill["ok"], True,
                      "ok has to be true when this answer's own verdict is yes: %r" % self.kill["ok"])
        #   票 06：那一段"它没有等被杀的那一条"由**产品自报**的 queue 那两格判（waited_ms=0 /
        #   waited_polls=0 / control_answers 各加一 —— 下面那条 bypass_problems），不由判据掐的秒数判。
        problems = control_class_problems(self.kill)
        self.assertEqual(problems, [], "%s" % problems)

    def test_the_kill_bypasses_the_queue(self):
        problems = bypass_problems(self.kill)
        self.assertEqual(problems, [], "%s" % problems)
        # 反证：把它当成"排进队伍里等到的" ⇒ 那几格立刻红。
        queued_like = dict(self.kill)
        queued_like["queue"] = dict(self.kill["queue"])
        queued_like["queue"]["waited_polls"] = 7
        queued_like["queue"]["waited_ms"] = 350
        queued_like["queue"]["control_answers"] = 0
        self.assertTrue(bypass_problems(queued_like),
                        "after putting the kill in the queue that criterion is still green => it spins on "
                        "nothing")

    def test_the_kill_names_the_request_it_killed(self):
        killed = self.kill["control"]["killed"]
        self.assertIsInstance(killed, dict, "the kill did not name what it killed: %r" % self.kill["control"])
        self.assertEqual(killed["op"], "run_script", "the kill names the wrong request: %r" % (killed,))
        self.assertGreater(int(killed["running_ms"]), 0,
                           "the kill does not say how long it had been running: %r" % (killed,))
        self.assertGreaterEqual(int(killed["running_ms"]), self.RUNNING_FLOOR_MS,
                                "it had been running for at least %d ms when the kill went out (the "
                                "criterion waited for the port to report that floor), but the answer "
                                "says %r ms" % (self.RUNNING_FLOOR_MS, killed["running_ms"]))
        self.assertGreater(int(killed["connection"]), 0,
                           "the kill does not say whose request it was (which connection): %r" % (killed,))
        self.assertTrue(str(killed["peer"]).strip(), "the kill names no peer for it: %r" % (killed,))
        self.assertIn("run_script", self.kill["text"],
                      "the sentence itself does not name that request: %s" % self.kill["text"])

    def test_the_run_away_script_ended_with_a_traceback(self):
        self.assertIsNotNone(self.spun, "the run-away script never came back at all")
        self.assertEqual(self.spun["exit_code"], 1,
                         "a script that was interrupted is 'ran, judged no': %r" % self.spun["exit_code"])
        self.assertFalse(self.spun["refused"], "the interrupt is not a refusal: %s" % self.spun["refusal"])
        self.assertIs(self.spun["ok"], False,
                      "an interrupted run is 'ran, judged no', so ok has to be false: %r" % self.spun["ok"])
        self.assertIn("KeyboardInterrupt", self.spun["traceback"],
                      "the killed script did not end in a traceback: %s" % fold(self.spun["text"]))

    def test_the_window_answers_again_afterwards(self):
        self.assertEqual(self.after["exit_code"], 0,
                         "the window is not answering again after the kill: %s" % fold(self.after["text"]))
        self.assertIn("state", self.after, "an ordinary answer after a kill lost its readings")
        live = self.port.ask_json({"op": WINDOW_OP})
        self.assertGreater(int(live["window"]["event_polls"]), int(self.before_window["window"]["event_polls"]),
                           "the window's own poll counter did not move across this trip")

    def test_every_queued_request_got_its_own_named_refusal(self):
        self.assertGreaterEqual(int(self.kill["control"]["cleared"]), 2,
                                "the kill did not clear the two requests that were waiting behind it: %r"
                                % self.kill["control"])
        for name, response in (("the first one", self.queued_one), ("the second one", self.queued_two)):
            with self.subTest(request=name):
                self.assertIsNotNone(response, "%s never got an answer (a queued request is answered by name, "
                                               "it is not silently dropped)" % name)
                self.assertTrue(response["refused"], "%s was not refused: %s" % (name, response["text"]))
                self.assertEqual(response["exit_code"], 2,
                                 "%s is not the refusal exit code: %r" % (name, response["exit_code"]))
                for needle in ("kill", "nothing was done"):
                    self.assertIn(needle, response["refusal"],
                                  "%s did not get a refusal that names what happened: %s"
                                  % (name, response["refusal"]))
                self.assertEqual(control_class_problems(response), [],
                                 "%s: it was answered by the wire thread, so it carries no readings" % name)
                # 它**等过**（说 0 就是撒谎）：这一格与 kill 自己那两格放在一起才说明"绕过队列"。
                self.assertGreater(int(response["queue"]["waited_ms"]), 0,
                                   "%s does not report having waited in the queue: %r"
                                   % (name, response["queue"]))
        self.assertGreaterEqual(int(self.after["queue"]["cleared"]), 2,
                                "the queue does not show that two requests were cleared: %r"
                                % self.after["queue"])

    def test_a_refused_kill_did_nothing(self):
        self.assertTrue(self.refused["refused"],
                        "a kill with a field it does not take was not refused: %s" % self.refused["text"])
        self.assertEqual(self.refused["exit_code"], 2,
                         "that refusal is not the refusal exit code: %r" % self.refused["exit_code"])
        self.assertIsNone(self.refused["control"]["killed"],
                          "a refused kill claims it killed something: %r" % self.refused["control"])
        self.assertEqual(self.refused["control"]["cleared"], 0,
                         "a refused kill cleared the queue: %r" % self.refused["control"])
        self.assertTrue(self.still_wedged_after_the_refusal,
                        "the refused kill killed the run-away script (a refusal = nothing was done)")

    def test_the_three_exit_codes_are_the_three_verdicts(self):
        self.assertEqual(self.kill["exit_code"], 0, "it killed the one that was running => 0")
        self.assertEqual(self.nothing["exit_code"], 1, "nothing was running => 1 (it ran, the verdict is no)")
        self.assertEqual(self.refused["exit_code"], 2, "it was refused => 2")
        self.assertEqual(sorted([self.kill["exit_code"], self.nothing["exit_code"],
                                 self.refused["exit_code"]]), [0, 1, 2],
                         "the three cases do not carry the three documented codes")
        self.assertIsNone(self.nothing["control"]["killed"],
                          "the 'nothing was running' answer names a victim: %r" % self.nothing["control"])

    def test_both_envelopes_read_that_one_field_the_same_way(self):
        # 一条判据直接判这件事：**同一个结局**（退出码, 被拒）落在哪一封信封上，ok 那一格都是同一个
        # 答案 —— 「这条请求自己判定的是不是『是』」（退出码 0 且没被拒）。这两列是同一个窗口里真的
        # 报出来的两封信封：普通那一封（widgets / 崩掉的脚本 / 被拒的算子名）+ 控制类那一封（status /
        # 杀掉了 / 什么都没在跑 / 被拒的 kill）。
        cases = (("judged yes (exit_code 0, not refused)", 0, False, self.before, self.kill),
                 ("judged no (exit_code 1, not refused)", 1, False, self.spun, self.nothing),
                 ("refused (exit_code 2, refused)", 2, True, self.unknown_operator, self.refused))
        for name, exit_code, refused, ordinary, control in cases:
            with self.subTest(outcome=name):
                for side, response in (("the ordinary envelope", ordinary),
                                       ("the control-class envelope", control)):
                    self.assertIsNotNone(response, "%s never answered %s" % (side, name))
                    self.assertEqual((int(response["exit_code"]), bool(response["refused"])),
                                     (exit_code, refused),
                                     "%s did not land on the outcome this pair is about: %r"
                                     % (side, response))
                    self.assertIs(response["ok"], exit_code == 0 and not refused,
                                  "%s: ok is not 'this verdict is yes' (%s): %r"
                                  % (side, name, response["ok"]))
                self.assertIs(ordinary["ok"], control["ok"],
                              "the two envelopes gave two different answers for the same outcome (%s): "
                              "ordinary %r vs control-class %r" % (name, ordinary["ok"], control["ok"]))
        # 反证：把普通那条路按旧读法解（"没被拒就是是"）⇒ (1, False) 那一档两封信封立刻分叉，也就是
        # 上面那条比较真的判得住"两封信封两种读法"这一种偏离。
        old_reading = not self.spun["refused"]
        self.assertIsNot(old_reading, self.nothing["ok"],
                         "the old reading of the ordinary envelope happens to agree with the control-class "
                         "answer for (1, False) => this criterion cannot tell the two readings apart")

    def test_with_nobody_asking_the_long_work_was_never_interrupted(self):
        # 反证（"没有执行预算"）：同一条窗口里刚发生过一次打断，而这一次**没有人要求** —— 那段 1.5 秒
        # 的纯 Python 循环必须跑到底，不是"过了某个时间就被自动打断"。
        self.assertEqual(self.long_run["exit_code"], 0,
                         "a long pure-Python loop was interrupted although nobody asked for it: %s"
                         % fold(self.long_run["text"]))
        self.assertFalse(self.long_run["refused"], "that run was refused: %s" % self.long_run["refusal"])
        self.assertEqual(self.long_run["traceback"], "",
                         "it ended with a traceback although nobody asked for it: %s"
                         % self.long_run["traceback"])
        #   前提（地板，读的是**产品自报**的那一格）：产品自己报过那段活已经跑了至少
        #   LONG_RUNNING_FLOOR_MS —— 不到的话这一条判的是个空样本，红了要点名的是**前提**。
        reported = int(queue_facts(self.long_running)[3])
        self.assertGreaterEqual(reported, self.LONG_RUNNING_FLOOR_MS,
                                "the port never reported that loop as running for at least %d ms (it "
                                "reported %d ms): the sample judges nothing"
                                % (self.LONG_RUNNING_FLOOR_MS, reported))
        self.assertTrue(os.path.exists(self.long_sentinel),
                        "the loop never reached its last line: it was interrupted although nobody asked "
                        "for it")
        with open(self.long_sentinel, encoding="utf-8") as handle:
            spins = int(handle.read().strip() or "0")
        self.assertGreater(spins, 0, "the loop body never ran at all (the sample judges nothing)")
        self.assertEqual(int(self.long_run["queue"]["control_answers"]),
                         int(self.long_after["queue"]["control_answers"]),
                         "an interrupt was raised although nobody asked for one (a control-class request "
                         "was answered between that loop and the reading right after it, and the only one "
                         "that could interrupt it is kill: there is no execution budget)")


# ============================ kill 的另一端：可协作取消的长活 ============================
#
# **前提按构造开出来（load 族票 08）**：原来这一条赌的是"那一枪落在一次 0.28 s 的烘焙里" —— 判据每
# 5 ms 看一眼那段脚本写下的标记、看见就立刻 kill，赌烘焙还没跑完。忙的时候那一枪落到烘焙后面（导出
# 先跑完、产物已经装盘），而判词说的是"那条取消的路没生效"：把"这台机器当时有多忙"判成了产品缺陷。
# 现在这一跑**停在产品自己那条具名的缝**上（$MMDM_EXPORT_HOLD，契约见 tests/test_139）：那次导出在
# 它的**第一条帧进度边界**上写下 <dir>/held 并停住，端口自己那一格（control.running）点着它、而它
# **还没有答案** —— 这就是"这一刻那条长活真的在飞"的字据。kill 落下来时产品那条协作取消把它收掉，
# 于是"目标位置没有产物"只可能来自那条**在进度边界上停手**的路（一次跑到一半的烘焙自己会把产物装
# 上去）。


class TheKillCancelsTheCancellableLongWorkTest(unittest.TestCase):
    # kill 覆盖的**第二类活**：可协作取消的长活（出产物的导出）。端口线程置那个取消旗标
    # （AppSession::request_export_cancel），正在跑的那一次导出在**下一个进度边界**上停手。
    #
    # 判据的形状是"盘上什么都没有"：一次**已经跑起来**的烘焙是拦不住的（发出去的那一次算子在飞，
    # 见票 04 的诚实边界），所以"目标文件不存在"只可能来自那条**协作取消**的路 —— 只有它能在装盘
    # 之前停手。
    #
    # 这一段没有时间差要赌：那条飞行一直停在原地（判据看见 <dir>/held、而那条请求还没有答案）才发
    # kill。等的是**一个可判事件**，不是"它还来得来得及跑完"。

    #: 那一段要一段**真的会出产物**的活：导出（它就是"会泵嵌套事件循环"的那一类长活）。
    EXPORT_MODEL = os.path.join(FIXTURES, "content-rich.pmx")
    EXPORT_MOTION = os.path.join(FIXTURES, "content-rich.vmd")

    @classmethod
    def setUpClass(cls):
        cls.hold = a_hold_dir(TMP, "kill-export-hold")
        cls.port = Port(label="kill-export", env={EXPORT_HOLD_INJECTION: cls.hold})
        cls.load = cls.port.ask_json(
            {"op": "run_script",
             "script": "import mmdm\nmmdm.invoke_operator('open_model', path=%r)['data']\nmmdm.invoke_operator('open_motion', path=%r)['data']\n"
                       "mmdm.invoke_operator('state')['data']" % (cls.EXPORT_MODEL, cls.EXPORT_MOTION)})
        cls.product = os.path.join(cls.port.data, "killed-baked.vmd")
        cls.plain_product = os.path.join(cls.port.data, "after-the-kill-baked.vmd")
        # 上一次跑（或上一次这条用例失败时）留下的产物一律先清掉：产物会让"没装盘"读成上一次的残骸
        # —— 判据不许靠残骸。（那条缝那份目录由 a_hold_dir 先清空，所以这一跑一定按得住。）
        for leftover in (cls.product, cls.plain_product):
            if os.path.exists(leftover):
                os.remove(leftover)
        code = ("import mmdm\n"
                "mmdm.invoke_operator('export_baked_vmd', path=%r)['data']\n" % cls.product)
        answers = {}

        def ask_export():
            #   那一格的名字是 park_the_flight 读的那一个（"answer"）：它就是"这条飞行答了"这件事 ——
            #   缝没开出来时（正例之外的那些臂）判据靠它返回，而不是永远等下去。
            answers["answer"] = cls.port.ask_json({"op": "run_script", "script": code})

        cls.export_thread = threading.Thread(target=ask_export, daemon=True)
        cls.export_thread.start()
        #   前提按构造：等这一跑真的被按在缝上（三样可判事实，见下面那条判词）。
        cls.parked = park_the_flight(the_ports_own_status(cls.port), cls.hold, answers,
                                     want_op="run_script")
        cls.kill = cls.port.ask_json({"op": "kill"})
        cls.export_thread.join()
        cls.export = answers.get("answer")
        cls.product_after_the_kill = os.path.exists(cls.product)
        #   取消**不留在下一次导出上**：判据把那道门打开（写下 <dir>/go：这一跑之后同一条进程里的每一次
        #   导出都直接过去），一次普通导出必须跑完并写出产物。
        open_the_hold(cls.hold)
        plain_answer = {}

        def ask_plain():
            plain_answer["answer"] = cls.port.ask_json(
                {"op": "run_script",
                 "script": "import mmdm\nmmdm.invoke_operator('export_baked_vmd', path=%r)['data']"
                           % cls.plain_product})

        cls.plain_thread = threading.Thread(target=ask_plain, daemon=True)
        cls.plain_thread.start()
        #   反证臂（端到端，喂给**同一个**判定函数）：把那条缝的"我按住了"那份字据指到一个**没有任何
        #   东西会去写的目录**上 —— 而这一次导出**根本不需要被按住**（门已经开着）。于是那份读数里
        #   held 永远是 False，判词点的只能是"前提没满足"，而产品那一半没有坏（下面那条判它跑完了、
        #   装上了产物）。
        cls.nowhere = a_hold_dir(TMP, "kill-export-nowhere")
        cls.not_parked = park_the_flight(the_ports_own_status(cls.port), cls.nowhere, plain_answer,
                                        want_op="run_script")
        cls.plain_thread.join()
        cls.plain = plain_answer["answer"]
        cls.after = cls.port.ask_json({"op": "status"})
        print("[T92] the export was parked for the kill: %s (running=%r, held=%s, depth=%s); the premise "
              "verdict: %r" % (cls.parked["parked"], cls.parked["running_op"], cls.parked["held"],
                               cls.parked["queue_depth"], parked_problems(cls.parked, "run_script")))

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_the_flight_really_was_parked_before_the_kill(self):
        """**前提**：那一刻那条长活真的在飞（红了要点名前提没满足，不是"产品坏了"）。"""
        problems = parked_problems(self.parked, "run_script")
        self.assertEqual(problems, [], "\n".join(problems))
        # 控制组：这一份夹具真的装上了（不然"导出没产物"可能是"根本没有东西可烘"）。
        self.assertTrue(self.load["state"]["has_motion"],
                        "the session has no motion, so there was nothing to bake: %s" % fold(self.load["text"]))

    def test_the_premise_judgement_has_teeth(self):
        # 反证（§1.1 第三问）：把"它被按住了"那一位翻掉 ⇒ 同一个判定函数必须红并点名**前提**，否则它
        # 是一条空转的守卫（真按住与没按住它都绿）。
        broken = dict(self.parked)
        broken["held"] = False
        problems = parked_problems(broken, "run_script")
        self.assertTrue(problems, "flipping 'the seam reported itself' leaves the judgement green: it "
                                  "judges nothing")
        self.assertTrue(all(PREMISE_NOT_MET in line for line in problems),
                        "that red does not name the premise: %s" % "\n".join(problems))
        finished = dict(self.parked, answered_while_parked=True)
        problems = parked_problems(finished, "run_script")
        self.assertTrue(problems, "a flight that answered before it could be held is still green")
        self.assertTrue(all(PREMISE_NOT_MET in line for line in problems),
                        "that red does not name the premise: %s" % "\n".join(problems))
        unnamed = dict(self.parked, running_op="run_operator")
        problems = parked_problems(unnamed, "run_script")
        self.assertTrue(problems, "a flight the port does not name is still green")
        self.assertTrue(all(PREMISE_NOT_MET in line for line in problems),
                        "that red does not name the premise: %s" % "\n".join(problems))
        # 对照：真的那份读数上是空的。
        self.assertEqual(parked_problems(self.parked, "run_script"), [])

    def test_the_same_judgement_names_the_premise_when_nothing_was_parked(self):
        """反证（端到端）：那份字据指到一个**没有任何东西会去写**的目录上 ⇒ 判词点的只能是**前提没
        满足**，而产品那一半**没有坏**（那一次导出跑完了、装上了产物）。
        """
        problems = parked_problems(self.not_parked, "run_script")
        self.assertTrue(problems, "a run where the seam never reported itself is still green")
        self.assertTrue(all(PREMISE_NOT_MET in line for line in problems),
                        "that red does not name the premise: %s" % "\n".join(problems))
        self.assertTrue(self.not_parked["answered_while_parked"],
                        "this counter-proof is about a flight that answered before it could be held: %r"
                        % (self.not_parked,))
        # 产品那一半没有坏：那次导出跑完了、产物就在盘上（判词点的因此只能是前提）。
        self.assertEqual(self.plain["exit_code"], 0,
                         "the export that was never parked did not run: %s"
                         % fold(self.plain.get("refusal") or self.plain.get("text")))
        self.assertTrue(os.path.isfile(self.plain_product),
                        "the export that was never parked installed nothing: %s" % self.plain_product)

    def test_the_kill_names_the_long_work_it_stopped(self):
        self.assertEqual(self.kill["exit_code"], 0,
                         "the kill did not report having killed something: %r" % self.kill["exit_code"])
        killed = self.kill["control"]["killed"]
        self.assertIsInstance(killed, dict, "the kill did not name what it killed: %r" % self.kill["control"])
        self.assertEqual(killed["op"], "run_script", "the kill names the wrong request: %r" % (killed,))

    def test_the_cancelled_export_installed_nothing(self):
        # 这一条就是"协作取消真的发生了"的字据：一次跑到一半的烘焙**自己**会把产物装上去，
        # 所以目标位置没有文件只可能来自那条在进度边界上停手的路。
        blob = "%s\n%s\n%s" % (self.export.get("text") or "", self.export.get("traceback") or "",
                                self.export.get("refusal") or "")
        self.assertFalse(self.product_after_the_kill,
                         "the target holds a product: the export was NOT stopped at its next progress "
                         "boundary (a bake that is already running installs its own product when it "
                         "finishes) - %s; the kill found %r; the export answered %r: %s"
                         % (self.product, self.kill.get("control"), self.export.get("exit_code"),
                            fold(blob)))

    def test_the_stopped_export_says_what_happened(self):
        blob = "%s\n%s\n%s" % (self.export.get("text") or "", self.export.get("traceback") or "",
                                self.export.get("refusal") or "")
        self.assertTrue(blob.strip(), "the stopped export came back with nothing at all")
        self.assertTrue("CANCELLED" in blob.upper() or "KeyboardInterrupt" in blob,
                        "the stopped export does not say it was stopped: %s" % fold(blob))
        self.assertNotEqual(self.export["exit_code"], 0,
                            "the stopped export was judged as having run fine: %s" % fold(blob))

    def test_the_cancel_did_not_linger_onto_the_next_export(self):
        self.assertEqual(self.plain["exit_code"], 0,
                         "the export after the kill did not run: %s"
                         % fold(self.plain.get("refusal") or self.plain.get("text")))
        self.assertTrue(os.path.isfile(self.plain_product),
                        "the export after the kill installed nothing: the cancel lingered (every export "
                        "clears that flag when it starts, so a kill that happened before it must not "
                        "touch it): %s" % self.plain_product)


class TheSendFailureHasANameTest(unittest.TestCase):
    """本轮票 07：答案写到一半那条连接死了，那**两条**静默的路各得一个名字，而且**可分**。

    两条都会在对端留下半截响应（既有事实，不改）；在这一票之前本仓没有任何一处告诉你发生过 —— 上一轮
    那次「4 MB 响应被截断」事后判不出是谁干的，正是这个缺口。判据拿产品侧那个开关
    （$MMDM_CONTROL_PORT_SEND_FAULT=error,zero）确定性地把两条各造出一次：各一枪，之后同一台窗口照旧
    正常服务（那一条正常请求就是"正常路径不许留下新日志、新计数"的反证）。

    读的只有真跑出来的三样东西：窗口自己 stderr 里那两行、端口报出来的那两格计数、以及对端手里那半截
    字节 —— 三者互相钉：那行字里"写到哪儿为止"的数必须与对端**真收到**的字节数相等，而且小于整条答案的
    字节数（那才是"半截"）。与票 05 分工：那张管"谁还在等"，这张管"写不出去要有名字"。
    """

    #   票 06：这里原来有一个"多给 stderr 那根管子一拍"的 0.5 s 睡。它现在换成一个**可判事件**：
    #   那两行警告由 await_port_warns 等到（那是"这一条在动"的读数），而"正常请求没有留下新的一行"
    #   读在**后面那两条新请求都答完之后** —— 那两条走的正是同一条写入路径，所以管子要是还欠着它们
    #   也答不出来。WARN_SECONDS 那个死常量随这一处一起删掉。

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="send-fault", env={SEND_FAULT_INJECTION: "error,zero"})
        cls.request = b'{"op": "run_script", "script": "1 + 1"}' + b"\x00"
        #   ① 第一条请求：这一次 send() 是注入的"错误"那一档 ⇒ 对端手里是半截响应。
        cls.error_body = cls.port.ask_raw(cls.request)
        #   ② 第二条请求：这一次 send() 是注入的"0 字节"那一档。
        cls.zero_body = cls.port.ask_raw(cls.request)
        cls.after_arms_lines = await_port_warns(cls.port, 2)
        #   ③ 注入已经放完：这一条是**正常路径**（回完即关），它不许留下任何新日志、新计数。
        cls.normal_body = cls.port.ask_raw(cls.request)
        #   ④ 再要两条把计数读回来：端口那一组计数（queue）在**普通**答案里，而窗口那几格（"写不出去
        #   的总数" dropped 就在这里）现在是**按需**的读数，得点名问它那一条。两条新路的细分报在 queue
        #   那一块（与 undelivered 同侧：都是端口线程自己的事实，控制类请求也读得到它们）。
        cls.reading = cls.port.ask_json({"op": "run_script", "script": "1 + 1"})
        cls.queue = cls.reading["queue"]
        #   "正常请求没有留下新的警告行"读在**这一步之后**（上面那一条又有了一次来回；再往下还有一条
        #   窗口读数），不再靠睡 0.5 s 让管子追上来（票 06）。
        cls.after_normal_lines = port_warn_lines(cls.port)
        cls.window = cls.port.ask_json({"op": WINDOW_OP})["window"]
        cls.dropped = int(cls.window["dropped"])

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def wire_bytes(self, line):
        """那一行里"写到哪儿为止"那对数：(已经写出去的字节, 整条答案的字节)。"""
        match = BYTES_ON_THE_WIRE.search(line)
        self.assertIsNotNone(match, "that line does not say how much of the response was on the wire: %r"
                             % line)
        return tuple(int(piece) for piece in match.groups())

    def test_a_send_error_is_named_with_its_number_and_leaves_a_half_response(self):
        named = [line for line in self.after_arms_lines
                 if ("Win32 error %d" % INJECTED_SEND_ERROR) in line]
        self.assertEqual(len(named), 1,
                         "the window's own stderr does not name the send that failed with its Win32 error "
                         "(%d); the lines it has: %r" % (INJECTED_SEND_ERROR, self.after_arms_lines))
        sent, whole = self.wire_bytes(named[0])
        self.assertEqual(sent, len(self.error_body),
                         "the line and the caller disagree about how much of that answer went out "
                         "(%d vs %d bytes): %r" % (sent, len(self.error_body), named[0]))
        self.assertGreater(whole, sent,
                           "the caller is not holding a half response (%d of %d bytes): %r"
                           % (sent, whole, named[0]))

    def test_a_zero_byte_send_gets_a_line_of_its_own(self):
        error_lines = [line for line in self.after_arms_lines if "Win32 error" in line]
        others = [line for line in self.after_arms_lines if line not in error_lines]
        self.assertEqual(len(others), 1,
                         "a zero-byte send has to be said on a line of its own (folding both deaths into one "
                         "vague 'the write failed' is what this criterion is against); the lines it has: %r"
                         % (self.after_arms_lines,))
        sent, whole = self.wire_bytes(others[0])
        self.assertEqual(sent, len(self.zero_body),
                         "the line and the caller disagree about how much of that answer went out "
                         "(%d vs %d bytes): %r" % (sent, len(self.zero_body), others[0]))
        self.assertGreater(whole, sent,
                           "the caller is not holding a half response (%d of %d bytes): %r"
                           % (sent, whole, others[0]))

    def test_the_two_deaths_are_counted_separately_and_both_count_as_dropped(self):
        for field in ("send_errors", "send_zero"):
            with self.subTest(field=field):
                value = self.queue.get(field)
                self.assertTrue(isinstance(value, int) and not isinstance(value, bool),
                                "queue.%s is %r: the two deaths of the sending half have to be readable "
                                "from the port's own counters: %r" % (field, value, self.queue))
        self.assertEqual(int(self.queue["send_errors"]), 1,
                         "queue.send_errors=%r: exactly one send failed with an error on this window (the "
                         "injected one): %r" % (self.queue["send_errors"], self.queue))
        self.assertEqual(int(self.queue["send_zero"]), 1,
                         "queue.send_zero=%r: exactly one send came back with 0 bytes on this window (the "
                         "injected one), and it must not be mixed into send_errors: %r"
                         % (self.queue["send_zero"], self.queue))
        self.assertEqual(self.dropped, int(self.queue["send_errors"]) + int(self.queue["send_zero"]),
                         "the two new deaths do not also add into dropped (that is the total 'the answer "
                         "could not be written'): dropped=%d, %r" % (self.dropped, self.queue))

    def test_the_normal_request_after_the_injections_leaves_no_new_line_and_no_new_count(self):
        self.assertEqual(self.after_normal_lines, self.after_arms_lines,
                         "the ordinary request after the injections left a new warning line on the window's "
                         "stderr: %r" % (self.after_normal_lines,))
        self.assertTrue(self.normal_body.endswith(b"\x00"),
                        "the ordinary request did not get a whole answer: %r" % self.normal_body[:160])
        answer = json.loads(self.normal_body.rstrip(b"\x00").decode("utf-8"))
        self.assertEqual((int(answer["exit_code"]), bool(answer["refused"])), (0, False),
                         "the ordinary request was not answered normally: %r" % answer)
        #   ④ 那一份读数就是"这一条正常请求一条也没加"的反证：两格各 1、总数 2。
        for field in ("send_errors", "send_zero"):
            self.assertEqual(int(self.queue[field]), 1,
                             "the ordinary request moved queue.%s: %r" % (field, self.queue))
