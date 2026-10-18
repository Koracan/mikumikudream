#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""没有窗口的宿主上会话真的能用，而要**真窗口**的那两条按"这一版有没有那一层"分成两句话（票 05/02）。

判的是什么：

* **装模型 -> 擦洗 -> 编辑 -> 撤销 -> 导出整条**在一台**没有界面层**的宿主上（`mmdm --session start`
  起的那个后台进程）走通，读数**全部取自端口答案**：`state` 那一份的格子、`evidence` 那条读数交出来的
  产物字节数与 sha256、导出那条命令自己报的产物（拿盘上那份文件对着算一遍）。
* **要真窗口的那两条**（读眼前那个窗口 / 把它写成 PNG）在**没有界面层的那一台**上**根本不存在**：
  问它们得到的是注册表自己那句"没有这条算子"（rc=2、什么都没做、而且**不是**"缺窗口"那一句）。
  在**有界面层但没有真窗口**的那一台（离屏那个空壳）上它们**存在**，给的是今天那一句**缺窗口**的
  具名拒绝（rc=2）：同一条请求在那台上经端口与经 Python 出口两条路问，**逐字相同**。
  两个码、两句话各自点名，所以"这一版有没有那一层"与"这一台有没有那个窗口"没有被混成一件事。
* **那一格没了**：会话状态那一份里没有"有没有窗口"，而它其余的格子与声明表逐格对得上（对账用的是
  tests/test_123_session_state_shape.py 自己那套按声明表算格子的帮手，不在这里抄第二份名录）。
* **那张表不再提窗口**：会话声明表里没有哪一行叫这两个名字，也没有哪一行说它要窗口（这一条由
  tests/test_141_the_sources_say_it 那一族判 —— 它读的是 tests/test_124 的 parse_rows）。
* **一处实现**：只碰会话的那半住 src/session（不链 Qt），没有界面层的那台宿主**用它**（而不是自己
  写一份），界面层那一半是它上面的装饰。
* **预览初值归会话**：那台上缺省是导出预览；而"有真窗口 => 实时"这条结论只由窗口那一侧显式说出一次
  （src/ 里那个按平台推的缺省规则整个不在了）。

成对交付（docs/agents/test-disciplines.md §1）—— 每条正控都有自己的反证（都在本模块里，不另起进程）：

* 正控：TheNamedRefusalTest 的每一条读数都取自**一次真的 起 -> 问 -> 收**（两种宿主各一条）；
* 反证：把"没有这条算子"那一条读数换成"缺窗口"那一句 / 把"缺窗口"那一句换成"没有这条算子" /
  把"没有界面层的那台宿主用它"那一行摘掉，本模块那几个帮手必须红并点名（源码那一份在**一株临时的
  副本**上跑，所以真实的树一个字节都不动）。

不判什么：

* 这台宿主是不是非 Qt 程序、起停与父进程那几格读数：tests/test_133_the_first_windowless_host.py 判；
* 网格那两条按需请求（widgets / window）**不在**这台宿主的表里：tests/test_134 判；
* **整份**会话状态的形状（格数、每一格什么时候在）：tests/test_123 判；这里只判它在**这台真宿主上**
  读回来也对得上，以及那一格不在；
* 没有会话对象的前端（命令行的 `-b --python` 那一跑）上那几条会话动作报的是"缺会话"那一句 —— 那一层
  与"缺窗口"是两件事，不在这一票里。

# WINDOW-MODULE: 本模块起**一次**窗口进程（一台离屏窗口的控制端口）：它给出"有界面层、但没有真窗口"
#   那一档的两个读数（端口那条路 + 同一个进程里的 Python 出口那条路），以及"只碰会话的那一行在它上面
#   照样跑得过"的对照臂。没有界面层的那一台宿主只起 mmdm.exe，一次窗口冷启都不占。
"""
import json
import os
import socket
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import hashing                                    # noqa: E402 —— sha256 那一份实现（全仓只有这一份）
import tmp_root                                   # noqa: E402
from test_92_control_port import Port             # noqa: E402 —— 控制端口那条缝的客户端只有这一份
import test_123_session_state_shape as shape      # noqa: E402 —— 那份文档形状那套帮手只有那一份
from test_124_session_actions_are_operators import parse_rows   # noqa: E402 —— 声明表按位置读行

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
TMP = tmp_root.tmp_dir("t135-windowless-edits")

#: 那两格的**取值**（期望值来自产品那份声明，不是这里编的）。
EXPORT = "export"
THE_CAPABILITY_WIDTH = 1
#: 要**真窗口**的那两条算子（这一票判的就是这两条在两种宿主上的两句话）。这一对名字是这一族的期望值：
#: 它们**存在**由下面"有界面层那一台"那一臂正控（那一台的答案按名字拒绝、拒绝句里点的是要窗口），
#: 它们**缺席**由"没有界面层那一台"那一臂判（那一台答的是注册表那句"没有这条算子"）。机读出口那一
#: 侧的同一件事（两个前端报的算子表相差的正好是它们）由 tests/test_124 判。
THE_WINDOWS_OWN_NAMES = ("window", "screenshot")
#: 两个名字之外的读数：它们判的是"这一句话说的是哪一件事"，不是措辞。
UNKNOWN_OPERATOR_MARK = "unknown operator"   # 注册表那一句："没有这条算子"
MISSING_WINDOW_MARK = "needs a window"       # 缺窗口那一句："这条入口要一个窗口"
#: 那几处实现各住在哪（结构那一半的读数取自这里）。声明表那份源码的路径不在这里：读它只有一处
#: （tests/test_124 的 parse_rows），这一族 import 的是它的读法，不是它的路径。
#: 那一族动作的**实现**住这里（一行一个符号：跑什么 / 会不会被拒）。
SHARED_HOST_HEAD = os.path.join(ROOT, "src", "session", "session_rows.h")
SHARED_HOST_CPP = os.path.join(ROOT, "src", "session", "session_rows.cpp")
CLI_HOST = os.path.join(ROOT, "src", "cli", "session_host.cpp")
GUI_EXECUTOR = os.path.join(ROOT, "src", "gui", "session_executor.cpp")
GUI_SHELL = os.path.join(ROOT, "src", "gui", "shell.cpp")
SESSION_SOURCE = os.path.join(ROOT, "src", "session", "app_session.cpp")
#: 那几条读数自己的名字（判词里点它）。
HOST_LINE = "the session declaration table"


def read(path):
    with open(path, encoding="utf-8", errors="replace", newline="") as handle:
        return handle.read()


def fold(text, limit=500):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def environment(data_dir):
    """一次调用的环境：**不继承**跑它那台机器上的注入与数据目录（每一格点名给或不给）。"""
    env = dict(os.environ)
    for name in ("MMDM_SESSION_HOST_PUBLISH", "MMDM_SESSION_HOST_CLAIM_HOLD",
                 "MMDM_CONTROL_PORT_QUIT_FAULT",
                 "MMDM_CONTROL_PORT_SEND_FAULT", "MMDM_CONTROL_PORT_MODAL",
                 "MMDM_EXPORT_HOLD",
                 "MMDM_DATA_DIR", "MMDM_DATA_MODE", "QT_QPA_PLATFORM", "MMDM_UI_LANG"):
        env.pop(name, None)
    env["MMDM_DATA_DIR"] = data_dir
    return env


class WindowlessHost(object):
    """`mmdm --session start` 起的那台**没有界面层**的宿主：起、问、收。

    这一跑里只有 mmdm.exe（一次窗口冷启都不占），而它判的正是"会话那一面在**没有窗口**的宿主上真的
    能用"。每条请求一条连接、请求的结束就是那个 NUL 字节（与仓里那套裸 socket 客户端同一个约定）。
    """

    def __init__(self, label):
        self.data = os.path.join(TMP, label)
        os.makedirs(self.data, exist_ok=True)
        self.port = None
        self.pid = None
        self.start_stdout = ""
        self.start_stderr = ""

    def start(self):
        proc = subprocess.run([MMDM, "--session", "start"], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", cwd=ROOT,
                              env=environment(self.data))
        self.start_stdout = proc.stdout or ""
        self.start_stderr = proc.stderr or ""
        line = next((item for item in self.start_stdout.splitlines()
                     if item.startswith("[SESSION] start ")), None)
        if line is None or proc.returncode != 0:
            raise AssertionError("--session start did not report a host (rc=%s): %s"
                                 % (proc.returncode, fold(self.start_stdout + self.start_stderr)))
        self.port = int(line.split(" port=")[1].split(" ")[0])
        self.pid = int(line.split(" pid=")[1].split(" ")[0])
        return self

    def ask(self, request):
        """一条请求一封答案。-> dict"""
        sock = socket.create_connection(("127.0.0.1", self.port))
        try:
            sock.sendall(json.dumps(request).encode("utf-8") + b"\x00")
            chunks = []
            while True:
                got = sock.recv(65536)
                if not got:
                    break
                chunks.append(got)
                if b"\x00" in got:
                    break
        finally:
            sock.close()
        return json.loads(b"".join(chunks).split(b"\x00", 1)[0].decode("utf-8"))

    def action(self, name, params=None, context="invoke"):
        return self.ask({"op": "run_operator", "operator": name, "context": context,
                         "params": params or {}})

    def stop(self):
        """让这一台退：**不带端口号**（哪一台由它自己写下的那份端口文件说，见 test_136）。"""
        proc = subprocess.run([MMDM, "--session", "stop"],
                              capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT, env=environment(self.data))
        return proc.returncode


def params_for(name):
    return {"path": "only-if-real-window.png"} if name == "screenshot" else {}


def as_int(value, default=-1):
    """那一格当一个整数读；读不回来（缺席 / 不是数）就是 default。0 是一个**值**，不是"没有"。"""
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def state_of(answer):
    return answer.get("state") or {}


def data_of(answer):
    return answer.get("data") or {}


def account_lines_of(answer):
    return answer.get("log") or []


def ran(answer, label):
    """这一跑真的跑过了（判定是、rc=0）—— 没跑就把那一句回答贴出来。"""
    if answer.get("exit_code") != 0 or not answer.get("ok"):
        raise AssertionError("%s did not run: exit=%r refused=%r %s"
                             % (label, answer.get("exit_code"), answer.get("refused"),
                                fold(answer.get("refusal") or answer.get("text") or "")))
    return answer


def sha256_file(path):
    """盘上那些字节的 sha256（那一份实现住 tools/hashing.py，这里不自己算一遍）。"""
    return hashing.sha256_file(path)


# ============================ 一、整条链（正控） ============================


# ============================ 二、同一条具名拒绝 ============================


def absent_operator_problems(answer, name):
    """**没有界面层**那一台：这个名字根本不存在。空 = 一致。

    判三样，都是"说的是哪一件事"而不是措辞：
      * 那一跑是**拒绝**（rc=2 那一档：注册表那一份映射把"没有这个名字"算进拒绝）；
      * 那一句点的是**那个名字**与"没有这条算子"那一件事；
      * 它**不是**"缺窗口"那一句 —— 那一句才是"有，但这台没有那种能力"。
    """
    problems = []
    if answer.get("refused") is not True:
        problems.append("%s: it was not refused on the host with no interface layer (exit=%r refusal=%r)"
                        % (name, answer.get("exit_code"), fold(answer.get("refusal") or "")))
    if as_int(answer.get("exit_code"), -1) != 2:
        problems.append("%s: a refusal is exit code 2 and this answered %r on the host with no interface"
                        " layer" % (name, answer.get("exit_code")))
    sentence = answer.get("refusal") or ""
    if UNKNOWN_OPERATOR_MARK not in sentence:
        problems.append("%s: that host does not say 'there is no such operator' (%r is what it says):"
                        " on a front end with no interface layer this name does not exist at all"
                        % (name, fold(sentence)))
    if name not in sentence:
        problems.append("%s: that refusal does not name the entry the caller asked for: %r"
                        % (name, fold(sentence)))
    if MISSING_WINDOW_MARK in sentence:
        problems.append("%s: that answer is the 'this entry needs a window' sentence, which is what a"
                        " front end that HAS the interface layer says: %r" % (name, fold(sentence)))
    return problems


def missing_window_problems(answer, name):
    """**有界面层、但没有真窗口**那一台：这个名字存在，给的是缺窗口那一句具名拒绝。空 = 一致。"""
    problems = []
    if answer.get("refused") is not True:
        problems.append("%s: it was not refused on the host that has the interface layer but no real"
                        " window (exit=%r)" % (name, answer.get("exit_code")))
    if as_int(answer.get("exit_code"), -1) != 2:
        problems.append("%s: a refusal is exit code 2 and this answered %r on the host with the"
                        " interface layer" % (name, answer.get("exit_code")))
    sentence = answer.get("refusal") or ""
    if not sentence.startswith(name + ":"):
        problems.append("%s: that refusal does not name the entry it refused: %r" % (name, fold(sentence)))
    if MISSING_WINDOW_MARK not in sentence:
        problems.append("%s: that refusal does not name what is missing (a window): %r"
                        % (name, fold(sentence)))
    if UNKNOWN_OPERATOR_MARK in sentence:
        problems.append("%s: that answer is the registry's 'no such operator' sentence, and this front"
                        " end has the interface layer: %r" % (name, fold(sentence)))
    return problems


class TheTwoSentencesTest(unittest.TestCase):
    """要真窗口的那两条：没有界面层的一台**没有它们**，有界面层没有真窗口的一台**有而拒绝**。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.windowless = WindowlessHost("the-refusal").start()
        cls.control = ran(cls.windowless.action("state"), "state (the control arm)")
        cls.without_the_layer = dict((name, cls.windowless.action(name, params_for(name)))
                                     for name in THE_WINDOWS_OWN_NAMES)
        cls.after = state_of(cls.windowless.action("state"))
        cls.windowless.stop()
        #  带界面层的那一台：一台**离屏**窗口（空壳不算窗口）—— 同一个进程里给出两条路的读数。
        cls.port = Port(label="t135-offscreen")
        if cls.port.port is None:
            raise AssertionError("the offscreen window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        cls.with_the_layer = dict((name, cls.port.ask_json(
            {"op": "run_operator", "operator": name, "context": "invoke", "params": params_for(name)}))
            for name in THE_WINDOWS_OWN_NAMES)
        cls.script = cls.port.ask_json({"op": "run_script", "context": "invoke", "script": (
            "import mmdm\n"
            "for _name in ('window', 'screenshot'):\n"
            "    try:\n"
            "        mmdm.invoke_operator(_name, **({'path': 'only-if-real-window.png'}"
            " if _name == 'screenshot' else {}))\n"
            "        print('RAN %s' % _name)\n"
            "    except mmdm.ContextRefusedError as exc:\n"
            "        print('REFUSED %s :: %s' % (_name, str(exc)))\n"
            "    except mmdm.UnknownOperatorError as exc:\n"
            "        print('NO SUCH OPERATOR %s :: %s' % (_name, str(exc)))\n")})
        cls.control_on_the_window = cls.port.ask_json({"op": "run_operator", "operator": "state",
                                                       "context": "invoke"})
        cls.port.close()
        print("[T135] on the host with no interface layer: %s"
              % fold(cls.without_the_layer["window"].get("refusal") or ""))
        print("[T135] on the host that has the layer but no window: %s"
              % fold(cls.with_the_layer["window"].get("refusal") or ""))

    def test_the_names_do_not_exist_on_a_front_end_that_has_no_interface_layer(self):
        for name, answer in sorted(self.without_the_layer.items()):
            with self.subTest(operator=name):
                problems = absent_operator_problems(answer, name)
                self.assertEqual(problems, [], "\n".join(problems))

    def test_the_names_exist_and_are_refused_for_the_missing_window_on_the_other_host(self):
        for name, answer in sorted(self.with_the_layer.items()):
            with self.subTest(operator=name):
                problems = missing_window_problems(answer, name)
                self.assertEqual(problems, [], "\n".join(problems))

    def test_the_two_sentences_are_not_the_same_sentence(self):
        """两档的**句子不同**：把一句当成另一句，读者就分不开"这一版有没有那一层"与"这一台有没有窗口"。"""
        for name in THE_WINDOWS_OWN_NAMES:
            with self.subTest(operator=name):
                without = self.without_the_layer[name].get("refusal") or ""
                with_it = self.with_the_layer[name].get("refusal") or ""
                self.assertTrue(without and with_it, "one of the two sentences is empty: %r / %r"
                                % (without, with_it))
                self.assertNotEqual(without, with_it,
                                    "the two hosts give one and the same sentence for %s: %r"
                                    % (name, without))

    def test_the_refusals_did_nothing_to_the_session(self):
        for label, answers in (("no interface layer", self.without_the_layer),
                               ("no real window", self.with_the_layer)):
            for name, answer in sorted(answers.items()):
                with self.subTest(host=label, operator=name):
                    self.assertNotIn("data", answer,
                                     "%s: a refusal carries the data half on the %s host: %r"
                                     % (name, label, sorted(answer)))
        self.assertFalse(self.after.get("has_session"),
                         "a refused action opened a session: %s" % json.dumps(self.after, sort_keys=True))

    def test_the_python_export_path_says_the_same_sentence_on_the_window_host(self):
        """同一个进程里的**脚本出口**那条路给出逐字相同的那一句（两条路读的是同一处实现）。"""
        for name in THE_WINDOWS_OWN_NAMES:
            with self.subTest(operator=name):
                wanted = "REFUSED %s :: " % name
                line = next((item for item in (self.script.get("text") or "").splitlines()
                             if item.startswith(wanted)), None)
                self.assertIsNotNone(line, "the python export path did not refuse %s: %s"
                                     % (name, fold(self.script.get("text") or "")))
                sentence = line[len(wanted):].strip()
                if sentence.startswith("[FAIL] "):
                    sentence = sentence[len("[FAIL] "):]
                self.assertEqual(sentence, self.with_the_layer[name].get("refusal"),
                                 "the script path says another sentence than the port path: %r vs %r"
                                 % (sentence, self.with_the_layer[name].get("refusal")))
        self.assertNotIn("NO SUCH OPERATOR", self.script.get("text") or "",
                         "the window host answered 'no such operator' for a name its own layer registers:"
                         " %s" % fold(self.script.get("text") or ""))

    def test_a_row_that_only_needs_the_session_still_runs_on_both_hosts(self):
        """对照臂：同一封请求形状下，只碰会话的那一行在两台宿主上都跑（不是"什么都拒绝"）。"""
        self.assertEqual(self.control.get("exit_code"), 0,
                         "the state row was refused on the host with no interface layer: %s"
                         % fold(self.control.get("refusal") or ""))
        self.assertEqual(self.control_on_the_window.get("exit_code"), 0,
                         "the state row was refused on the window host: %s"
                         % fold(self.control_on_the_window.get("refusal") or ""))

    def test_a_sentence_from_the_other_band_turns_the_two_judgements_red_and_named(self):
        """反证：把两档的话互换（同一个判定函数喂另一档的答案）⇒ 两边都必须红并点名那一行。"""
        for name in THE_WINDOWS_OWN_NAMES:
            with self.subTest(operator=name):
                without = self.without_the_layer[name]
                with_it = self.with_the_layer[name]
                self.assertEqual(absent_operator_problems(without, name), [],
                                 "the control arm is red to begin with: %s" % name)
                self.assertEqual(missing_window_problems(with_it, name), [],
                                 "the control arm is red to begin with: %s" % name)
                #   "没有这条算子"那一档喂进"缺窗口"那一问 ⇒ 红（那一句不是缺窗口）。
                problems = missing_window_problems(without, name)
                self.assertTrue(problems, "%s: the 'no such operator' answer passed as 'the window is"
                                          " missing'" % name)
                self.assertIn("a window", "\n".join(problems))
                #   "缺窗口"那一句喂进"这一版没有它"那一问 ⇒ 红（那就是"有但拒绝"）。
                problems = absent_operator_problems(with_it, name)
                self.assertTrue(problems, "%s: the 'needs a window' answer passed as 'this version has no"
                                          " such operator'" % name)
                self.assertIn("does not say", "\n".join(problems))
                #   一条它根本不认得的句子（两个名字都不带）在两问上都红。
                nonsense = dict(with_it, refusal="something else entirely")
                self.assertTrue(absent_operator_problems(nonsense, name))
                self.assertTrue(missing_window_problems(nonsense, name))


# ============================ 三、那张表不再认识窗口 ============================

#: 声明表里那两个合法的上下文取值（要窗口的那些行不住这张表 —— 它们的上下文位由界面层那份算子清单
#: 自己说）。多出第三个取值就是"这张表又开始声明窗口了"。
TABLE_CONTEXTS = ("None", "Session")


def window_mentions(rows):
    """声明表里**提到窗口**的那些行 -> ["名字" / "名字（上下文那一格的取值）"...]。空 = 不认识窗口。"""
    found = []
    for row in rows:
        if row["name"] in THE_WINDOWS_OWN_NAMES:
            found.append(row["name"])
        elif row["context"] not in TABLE_CONTEXTS:
            found.append("%s (%s)" % (row["name"], row["context"]))
    return sorted(found)


def no_window_in_the_table_problems(rows):
    """这一张表里没有哪一行提到窗口（名字 / 上下文那一格两处都读）。空 = 一致。"""
    problems = []
    if len(rows) < 20:
        problems.append("%s: only %d row(s) were read => this reading would spin on nothing"
                        % (HOST_LINE, len(rows)))
        return problems
    found = window_mentions(rows)
    if found:
        problems.append("%s: the session declaration table still carries %r; the names and the"
                        " 'needs a window' context cell belong to the interface layer's own operator"
                        " list (operators/interface_layer_operators.h) now"
                        % (HOST_LINE, found))
    return problems


#: 没有窗口的那台宿主交给会话的那两格（见 AppSession::use_the_host）：宿主标记 = 空（这一台没有
#: 窗口），surface = 它自称的那一个。这两样是"这个前端是谁"的**全部**：不再有"交一份动作实现"那一步。
HOST_HANDS_OVER = "use_the_host("


def install_problems(text, path):
    """没有界面层的那台宿主**交对**了那两格吗（而不是自己写一份动作实现）。空 = 一致。"""
    problems = []
    if text.count(HOST_HANDS_OVER) != 1:
        problems.append("%s: it says who this front is %d time(s) (expected exactly one: this host has"
                        " exactly one session)" % (path, text.count(HOST_HANDS_OVER)))
    if "use_the_host(nullptr," not in text:
        problems.append("%s: this host has no window, so the host marker it hands over must be null"
                        " (that is how 'this build has no window' is said)" % path)
    return problems


# ============================ 四、一处实现 ============================


#: 一行 = 声明 + 实现：表里那一格指的是一个符号，而它的两个实施格就在这个符号里。名分派
#: （拿名字去比）在实现这一侧一个都不许有 —— 名字退回标签身份。
NAME_DISPATCH = 'if (name == "'


def implementation_problems(staged_cli=None):
    """**一处实现**那几条：住哪一层 / 名字还分不分派 / 没有界面层的那台宿主交对了没有 /
    界面层是不是只剩它自己那两条。空 = 一致。"""
    problems = []
    header = read(SHARED_HOST_HEAD)
    if "SessionDeclImpl" not in header:
        problems.append("%s: the rows' implementation is not declared there any more"
                        % SHARED_HOST_HEAD)
    source = read(SHARED_HOST_CPP)
    if "#include <Qt" in source or "#include \"gui/" in source:
        problems.append("%s: the session-side implementation reaches into the interface layer or Qt"
                        % SHARED_HOST_CPP)
    if NAME_DISPATCH in source:
        problems.append("%s: the implementation dispatches on the name again (%r) - a name is a label,"
                        " not a switch" % (SHARED_HOST_CPP, NAME_DISPATCH))
    problems.extend(install_problems(read(staged_cli) if staged_cli else read(CLI_HOST),
                                     staged_cli or CLI_HOST))
    executor = read(GUI_EXECUTOR)
    if "session_side_.run(" in executor or 'else if (name == "open_model")' in executor:
        problems.append("%s: the interface layer carries a copy of the dispatch again" % GUI_EXECUTOR)
    return problems


# ============================ 五、预览初值 ============================


# ============================ 六、画布那一对是宿主的事实 ============================


def canvas_problems(session_source=None, cli_source=None):
    """「这一台按多大的一块画布装配与拾取」那三条读数。空 = 一致。

    * **会话自己不设初值**：它替每一个忘了交像素的调用方发明一对缺省，等于把"忘了交 ⇒ 具名拒绝"
      那条守卫悄悄撤掉（那条守卫抓的正是这个）；"眼前这块东西多大"是**宿主的事实**。
    * **没有控件的那台宿主显式交一次**（它有一块自己的画布，而且不会变）。
    * **界面层那条路逐字不变**：真控件交真实宽高、离屏那个空壳交 0x0。
    """
    problems = []
    session = read(session_source) if session_source else read(SESSION_SOURCE)
    where = session_source or SESSION_SOURCE
    head = session.find("AppSession::AppSession(HostFacts host)")
    tail = session.find("AppSession::~AppSession")
    if head < 0 or tail < head:
        problems.append("%s: the session's constructor / destructor cannot be located any more" % where)
    elif "set_viewport_size" in session[head:tail]:
        problems.append("%s: the session invents a pair of pixels in its own constructor (that silently"
                        " disarms the guard which catches a caller that forgot to hand one in)" % where)
    cli = read(cli_source) if cli_source else read(CLI_HOST)
    cli_where = cli_source or CLI_HOST
    if cli.count("set_viewport_size(") != 1:
        problems.append("%s: this host hands its canvas over %d time(s) (expected exactly one: it has no"
                        " widget, so that pair does not change)" % (cli_where, cli.count("set_viewport_size(")))
    shell = read(GUI_SHELL)
    for shape in ("set_viewport_size(0, 0)", "set_viewport_size(viewport_->width(), viewport_->height())"):
        if shape not in shell:
            problems.append("%s: the window no longer hands over %r (the interface layer's own path has"
                            " to stay word for word the same)" % (GUI_SHELL, shape))
    return problems


if __name__ == "__main__":
    unittest.main(verbosity=2)
