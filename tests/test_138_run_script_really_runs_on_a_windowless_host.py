#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起**一次**窗口进程（一台离屏窗口，它自带控制端口）：它是"同一段脚本在两台宿主上
#   给出同一个结论"那条判据里的**第二台**宿主（有界面层那一台）。这一票的对象是另一台 ——
#   'mmdm --session start' 起的 mmdm.exe 不链 Qt，那一半一次窗口冷启都不占。
"""没有界面层的宿主上，跑脚本那条请求真的跑得动（票 13）。

判的是四件事，读数全部取自**端口答案**：

* **① 真的跑起来，而且驱动的是宿主自己那份会话**：'mmdm --session start' 起的那个后台宿主上，一条
  run_script 装载（模型 + 动作）-> 擦洗（set_frame）-> 点名读数（state 那几格）。判的不是"那条请求
  答应了"，而是**脚本自己印出来的那几格**与**同一台宿主经端口读回来的那几格**逐格相同 —— 脚本看见的
  就是这一台自己那份会话。装载之前那一份给出基线。
* **② 同一段脚本在两台宿主上给出同一个结论**：同一段脚本、同一封请求形状，在**没有界面层**的宿主与
  **有界面层**的宿主上各跑一次，两份答案**逐字节相同** —— 比掉的只有那些"谁的进程在答 / 哪一次连接 /
  这一条等了多久"的格子（pid / port / duration_ms / queue；它们**在**答案里，判据只是不比它们的值）。
  这一条是这一票的脊梁：两台宿主持有的是同一个 class，"两边一样"不是两处对齐出来的。
* **③ 脚本里点到界面层那些能力**：那台宿主上 'import mmdm_gui' 这一步按**名**拒绝（说清这一版把
  界面层拼进的是链它的那个前端），它后面那一句没跑（什么都没做）；而 'window' 那条算子在那一版
  程序里**根本没有**：脚本点它得到的是注册表自己那句"没有这条算子"（不是"有，但这台没有那种能力"
  —— 那一句是有界面层那一台说的，见 tests/test_135）。两处都由脚本自己接住，所以**请求本身成功**：
  exit_code=0、refused=false、脚本走到最后一行 —— "这一条能力给不出"不等于"整条请求被拒"。
* **④ kill 收得掉一段不合作的死循环**：那台宿主上的一段纯 Python 死循环把宿主那条线程卡住时，
  'kill' 当场（阈值沿用既有的 5 s 口径）答出并点名杀掉了哪一条；被打断的那段脚本带着 traceback 结束
  （rc=1，"跑了、判定否"）；杀完之后那条线程又答得出普通请求。**它的契约与退出码一个字不改**：
  形状判定读的是 tests/test_92 那一族既有的那两个函数（同一份实现，这里不抄第二套）。

成对交付（docs/agents/test-disciplines.md §1）—— 正控 + 每条自己的反证（每条都点名判什么 / 期望什么 /
实际拿到什么，而且喂的是**同一个判定函数**）：

* 正控：上面四条都取自一次真的 起 -> 问 -> 收（同一个宿主、同一个端口）；
* 反证（纯函数那一层，不另起进程）：
  - ③ 那一步：喂一份"那一步就是解释器自己那句 No module named"的读数 => 必须红并点名；喂一份
    "有界面层那一台那句缺窗口"的读数 => 同样红（两档的话不许互相冒充）；
  - ③ 整条请求：喂一份"整条被拒（rc=2）"的答案 => 必须红（那正是这一票拿掉的那道闸）；
  - ② 的比较器：把某两格的其中一格改掉 => 必须红并点名那一格；把跨进程那几格整格挖掉 => 同样红
    （否则"比掉了它们"这件事是空转）；
  - ① 的读数：喂一份什么都没印出来的答案 => 必须红（"跑了"分得开"没跑"）。

不判什么：

* 措辞：判据不读那句话怎么写（只读它点名了**哪一层**、**哪一个名字**、以及它是**哪一种**失败）；
* 窗口那两块的请求（widgets / window）在那台宿主的表里**根本没有**：tests/test_134 判；
* 起 / 问 / 收那条手势自己的形状（父进程有界等待、那份端口文件、非 Qt 那些读数）：tests/test_133 判；
* 那句话"全仓只写了一次"以及命令行脚本入口上那一次 import：tests/test_137 判（同一件事的另一面）；
* 要真窗口的那两条在**四类前端**上的两档话（这一版没有它 / 这一台没有窗口）：tests/test_135 与
  tests/test_137 判。
"""
import json
import os
import sys
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root                                   # noqa: E402
#   票 06：那两条前提（"它真的在飞"、"它跑了至少那么久"）读的是**产品自报**的那几格。
from control_port_support import (                # noqa: E402
    queue_facts, wait_for_a_reading,
)
from test_92_control_port import (                # noqa: E402 —— 那条缝的客户端与那两个形状判定只有一份
    Port, bypass_problems, control_class_problems,
)
import test_135_the_windowless_host_edits as windowless   # noqa: E402 —— 那台没有界面层的宿主只有一个客户端

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
TMP = tmp_root.tmp_dir("t138-run-script-without-a-window")

#: 两台宿主上的那一段脚本都站在**同一份预览**上（export：交付与判据读的那一份）。
PREVIEW = "export"
#: 擦洗到哪一帧（活范围之内）。
SCRUB_TO = 6

#: 那句"这个前端没有界面层"的具名**事实**：判据按它读"说清了缺的是哪一层"，不抄整句话
#: （与 tests/test_128 / test_137 读的是同一个字）。
LAYER_MARK = "window layer"
#: 解释器自己那句"这个名字不存在"：它与"这一版没有这一层"必须分得开。
NOT_FOUND_MARK = "No module named"
#: "这一版没有这条算子"与"这条算子缺一个窗口"两个标记（唯一一处：tests/test_135 那一族）。
UNKNOWN_OPERATOR_MARK = windowless.UNKNOWN_OPERATOR_MARK
MISSING_WINDOW_MARK = windowless.MISSING_WINDOW_MARK
#: 那条会话动作的答复在 Python 那一侧带着那一行账的前缀（与 tests/test_127 / test_137 读的是同一个字）：
#: 判据读的是**那句话本身**，前缀先剥掉。
FAIL_MARK = "[FAIL] "
#: 那一条能力自己的名字（import 那一步点名的是模块；要宿主能力那条动作点名的是算子名）。
UI_MODULE = "mmdm_gui"
CAPABILITY_ACTION = "window"

#: 跨进程 / 跨连接**本来就会变**的那几格：谁的进程在答（pid）、绑在哪个号上（port）、这一条等了多久
#: （duration_ms）、以及端口线程自己那本连接账（queue）。别的格子一个字节都不许差。
PER_PROCESS_CELLS = ("pid", "port", "duration_ms", "queue")

#: 那一段脚本的两半（同一份来源，三段脚本由它们拼出来）。先装载，再擦洗 + 点名读数。
#: "把这一会话站哪一份预览设成同一个值"那一步**必须在有会话之后**才做得了：那条会话动作要一份现成的
#: 会话（没有会话时它按那条声明具名拒绝，实测过），所以它落在装载那一段的尾巴上。
OPEN_STEPS = ("import mmdm\n"
              "mmdm.invoke_operator('open_model', path=%r)['data']\n"
              "mmdm.invoke_operator('open_motion', path=%r)['data']\n"
              "mmdm.invoke_operator('set_preview', name=%r)['data']\n" % (MODEL, MOTION, PREVIEW))
READ_STEPS = ("mmdm.invoke_operator('set_frame', frame=%d)['data']\n"
              "answer = mmdm.invoke_operator('state')['data']\n"
              "print('BONES', answer['bones'])\n"
              "print('FRAME', answer['frame'])\n"
              "print('END', answer['end_frame'])\n"
              "print('PREVIEW', answer['preview'])\n"
              "print('MODEL', answer['model_path'])\n"
              "print('ACCOUNT', answer['account_lines'])\n" % (SCRUB_TO,))

#: ①那一跑的脚本：**一条**请求里装载 -> 擦洗 -> 点名读数（这一票那句话的字面形状）。
FULL_SCRIPT = OPEN_STEPS + READ_STEPS

#: ②那一跑的两条请求（两台宿主各拿到**同一串字节**）：前言把两台放到同一个站位上，正文是那段脚本。
#: 前言为什么不并进正文：这一段会话**起跑线本来就不同** —— 预览初值由**宿主**决定（窗口那一台在自己
#: 启动时显式切到实时预览，spec 就是这么定的），而那一步之前跑过的每一条动作，它那一行会话账里都带着
#: "此刻站哪一份"（一个**宿主的事实**）。前言把两台放到同一个站位上，于是正文那份答案里每一格都只是
#: 这一段脚本的结论 —— 连它会话账那一格都是（正文里没有一条动作是在切预览之前跑的）。
PRELUDE = OPEN_STEPS
PRIMARY_SCRIPT = "import mmdm\n" + READ_STEPS

#: ③那一跑的脚本：先在 import 那一步点界面层那个出口，再点名要真窗口的那条算子，最后一行照印 ——
#: 两处都**当场**报出那一条能力自己的答复，脚本自己接住它们，所以这一段脚本本身跑到底。
#: 第二处接的是 `UnknownOperatorError`（它是个 KeyError）：那一版程序里这个名字**不在注册表里**，
#: 而"有这条算子、但这台没有窗口"是**另一台**宿主说的话（tests/test_135 判那一句）。
CAPABILITY_SCRIPT = ("import mmdm\n"
                     "print('START')\n"
                     "try:\n"
                     "    import %s\n"
                     "    print('IMPORTED %s')\n"
                     "except ImportError as exc:\n"
                     "    print('IMPORT_REFUSED %%s' %% exc)\n"
                     "try:\n"
                     "    mmdm.invoke_operator(%r)\n"
                     "    print('RAN %s')\n"
                     "except mmdm.UnknownOperatorError as exc:\n"
                     "    print('ACTION_ABSENT %%s' %% exc)\n"
                     "print('END')\n"
                     % (UI_MODULE, UI_MODULE, CAPABILITY_ACTION, CAPABILITY_ACTION))

#: ④那一跑的死循环：先写一个标记文件（标记出现 = 宿主那条线程真的已经在它里面了），再转到死。
SPIN_SCRIPT = ("import pathlib\n"
               "pathlib.Path(%r).write_text('spinning')\n"
               "while True:\n"
               "    pass\n")
#: 「那条活真的在飞、而且跑了至少这么久」的地板（毫秒）：等的是**产品自报**的
#: control.running.running_ms 到了这个数（票 06 把"标记出现之后再睡 1 秒"与那两条 5 s 阈值换成它）。
RUNNING_FLOOR_MS = 1000


def fold(text, limit=600):
    """一行摘要：判词里贴多行输出会把别的读数挤掉。"""
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def as_int(value, default=-1):
    """那一格当一个整数读；0 是一个**值**，不是"没有"。"""
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def bare(text):
    """剥掉那一行账的前缀：判据读的是那句话本身（前缀是记账那一侧的事）。"""
    stripped = (text or "").strip()
    return stripped[len(FAIL_MARK):].strip() if stripped.startswith(FAIL_MARK) else stripped


def printed_cells(text):
    """脚本印出来的 'NAME value' 那几行 -> {NAME: value}（只读它自己印的那个形状）。"""
    found = {}
    for line in (text or "").splitlines():
        name, _, value = line.partition(" ")
        if name.isupper():
            found[name] = value.strip()
    return found


# ============================ ① 它真的跑起来，而且驱动的是这一台自己那份会话 ============================


def live_session_problems(script_answer, port_state, empty_state):
    """① 的判定：脚本自己印的那几格 == 同一台宿主经端口读回来的那几格，且装载前后分得开。

    -> [点名的行]（空 = 一致）
    """
    problems = []
    if script_answer.get("refused") or as_int(script_answer.get("exit_code")) != 0:
        problems.append("the script on a host with no window did not run (exit_code=%r refused=%r): %s"
                        % (script_answer.get("exit_code"), script_answer.get("refused"),
                           fold(script_answer.get("refusal") or script_answer.get("text") or "")))
        return problems
    cells = printed_cells(script_answer.get("text"))
    wanted = (("BONES", "bones"), ("FRAME", "frame"), ("END", "end_frame"),
              ("PREVIEW", "preview"), ("MODEL", "model_path"), ("ACCOUNT", "account_lines"))
    for name, cell in wanted:
        if name not in cells:
            problems.append("the script printed no %s line (so 'the script read the session' cannot be"
                            " told apart from 'the script did not run'): %s"
                            % (name, fold(script_answer.get("text"))))
            continue
        if cells[name] != str(port_state.get(cell)):
            problems.append("the script reads %s=%s while the same host answers %s=%r over its port:"
                            " the script is not looking at this host's own session"
                            % (name, cells[name], cell, port_state.get(cell)))
    if empty_state.get("has_session") or as_int(empty_state.get("bones")) != 0:
        problems.append("the session already had a model before this script ran (has_session=%r bones=%r)"
                        ": the loading reading above judges nothing"
                        % (empty_state.get("has_session"), empty_state.get("bones")))
    return problems


# ============================ ② 两台宿主上同一个结论 ============================


def answer_problems(left, right, label, drop=PER_PROCESS_CELLS):
    """两份答案逐格比，再把它们（掩掉 drop 那几格之后）的规范序列化逐字节比一遍。

    **drop 那几格之外**一格都不许差，而 drop 那几格必须**在**答案里。

    它们不是"不存在"，是"跨进程 / 跨连接本来就会变"（谁的进程在答、绑在哪个号上、这一条等了多久、
    端口线程自己那本连接账）—— 所以判据比掉的是**值**，不是格子本身：整格挖掉同样红（否则"比掉了
    这几格"这件事是空转）。

    -> [点名的行]（空 = 两份答案在 drop 之外逐字节相同）
    """
    problems = []
    for cell in drop:
        for side, answer in (("the host with no window", left), ("the host with a window", right)):
            if cell not in answer:
                problems.append("%s: %s carries no %r cell at all, so 'it was compared away' rests on"
                                " nothing: %s" % (label, side, cell, fold(json.dumps(sorted(answer)))))
    for cell in sorted(set(left) | set(right)):
        if cell in drop:
            continue
        if left.get(cell) != right.get(cell):
            problems.append("%s: the cell %r is not the same on the two hosts: %r vs %r"
                            % (label, cell, left.get(cell), right.get(cell)))
    #   逐格那一遍说得清是**哪一格**不同；这一遍说的是另一件事：把那几格掩掉之后，两份答案的**规范
    #   序列化**逐字节相同（键集、每一格的值、以及值的内部结构都不许差一个字节）。
    if not problems:
        masked_left = json.dumps(masked(left, drop), sort_keys=True, ensure_ascii=False)
        masked_right = json.dumps(masked(right, drop), sort_keys=True, ensure_ascii=False)
        if masked_left != masked_right:
            problems.append("%s: with %r masked away the two answers are still not the same byte for"
                            " byte: %s vs %s" % (label, sorted(drop), fold(masked_left, 300),
                                                 fold(masked_right, 300)))
    return problems


def masked(answer, drop):
    """把"跨进程本来就会变"的那几格的值换成一个同样的占位符（**格子留着**：缺席照样红）。"""
    out = {}
    for cell, value in (answer or {}).items():
        out[cell] = "<this cell differs between two processes>" if cell in drop else value
    return out


# ============================ ③ 那一条能力按名拒绝，请求本身成功 ============================


def capability_problems(answer):
    """③ 的判定：请求本身成功 + 两处界面层能力各按**名**拒绝 + 那一步后面什么都没做。

    -> [点名的行]（空 = 一致）
    """
    problems = []
    if answer.get("refused") or as_int(answer.get("exit_code")) != 0:
        problems.append("the request itself was refused on a host that has no interface layer"
                        " (exit_code=%r refused=%r): the refusal has to land on **that one capability**,"
                        " not on the whole request: %s"
                        % (answer.get("exit_code"), answer.get("refused"),
                           fold(answer.get("refusal") or answer.get("text") or "")))
    text = answer.get("text") or ""
    cells = [line.strip() for line in text.splitlines() if line.strip()]
    for name in ("START", "END", "IMPORT_REFUSED", "ACTION_ABSENT"):
        if not any(line == name or line.startswith(name + " ") for line in cells):
            problems.append("the script printed no %s line (the capability was not reached, or the"
                            " script did not go on): %s" % (name, fold(text)))
    for name in ("IMPORTED", "RAN"):
        if any(line == name or line.startswith(name + " ") for line in cells):
            problems.append("the script printed %s: that step ran on a host that does not have that"
                            " layer (a refusal means nothing was done): %s" % (name, fold(text)))
    import_line = next((line for line in cells if line.startswith("IMPORT_REFUSED ")), "")
    action_line = next((line for line in cells if line.startswith("ACTION_ABSENT ")), "")
    if import_line:
        sentence = bare(import_line[len("IMPORT_REFUSED "):])
        if UI_MODULE not in sentence:
            problems.append("the import step's refusal does not name the exit it refused (%r): %s"
                            % (UI_MODULE, fold(sentence)))
        if LAYER_MARK not in sentence:
            problems.append("the import step's refusal does not say which layer this front end has not"
                            " got (%r): %s" % (LAYER_MARK, fold(sentence)))
        if NOT_FOUND_MARK in sentence:
            problems.append("the import step failed with the interpreter's own %r sentence, which cannot"
                            " tell a misspelled name from 'this version has no such layer': %s"
                            % (NOT_FOUND_MARK, fold(sentence)))
    if action_line:
        sentence = bare(action_line[len("ACTION_ABSENT "):])
        #   那一版程序没有这个名字：那句话点的是"没有这条算子"，不是"缺一个窗口"。
        if UNKNOWN_OPERATOR_MARK not in sentence:
            problems.append("the action step does not say this version has no such operator: %s"
                            % fold(sentence))
        if CAPABILITY_ACTION not in sentence:
            problems.append("the action step's answer does not name the entry the script asked for: %s"
                            % fold(sentence))
        if MISSING_WINDOW_MARK in sentence:
            problems.append("the action step answered with the 'it needs a window' sentence, which is"
                            " what a front end that HAS the interface layer says: %s" % fold(sentence))
    return problems


def nothing_done_problems(before, after):
    """拒绝 = 什么都没做：那几格在脚本前后逐格相同（它什么都没装载）。"""
    problems = []
    for cell in ("has_session", "has_model", "bones", "account_lines", "frame"):
        if before.get(cell) != after.get(cell):
            problems.append("the capability script moved the session's %r: %r -> %r"
                            % (cell, before.get(cell), after.get(cell)))
    return problems


# ============================ ④ kill ============================


def kill_problems(kill, spun):
    """④ 的判定：kill 当场答出、点名杀掉了哪一条、被打断的那段脚本是"跑了、判定否"。

    **契约与退出码一个字不改** —— 形状那两条读的是 tests/test_92 既有的那两个函数；这里只补两件
    这一台宿主上才读得到的读数：它点名的是哪一条、以及那段脚本的结局。

    票 06："它答得有多快"那一半删掉了 —— 判"它没有等被杀的那一条"读的是**产品自报**的两格
    （bypass_problems：waited_ms / waited_polls 都是 0 = 它绕过队列、当场答的），不由判据掐的表判。
    """
    problems = list(control_class_problems(kill)) + list(bypass_problems(kill))
    if kill.get("refused"):
        problems.append("the kill itself was refused: %s" % fold(kill.get("refusal")))
    if as_int(kill.get("exit_code")) != 0:
        problems.append("the kill's exit code is %r (killed = 0): %s"
                        % (kill.get("exit_code"), fold(kill.get("text"))))
    killed = (kill.get("control") or {}).get("killed")
    if not isinstance(killed, dict):
        problems.append("the kill named nothing it killed: %r" % (kill.get("control"),))
    else:
        if killed.get("op") != "run_script":
            problems.append("the kill names the wrong request: %r" % (killed,))
        if as_int(killed.get("running_ms")) < RUNNING_FLOOR_MS:
            problems.append("the kill says it had been running for %r ms, less than the %d ms the port"
                            " itself had reported before this criterion sent the kill"
                            % (killed.get("running_ms"), RUNNING_FLOOR_MS))
    if spun is None:
        problems.append("the run-away script never came back at all")
    else:
        if as_int(spun.get("exit_code")) != 1:
            problems.append("a script that was interrupted is 'ran, judged no' (exit 1), not %r: %s"
                            % (spun.get("exit_code"), fold(spun.get("refusal") or spun.get("text"))))
        if spun.get("refused"):
            problems.append("the interrupt came back as a refusal: %s" % fold(spun.get("refusal")))
        if "KeyboardInterrupt" not in (spun.get("traceback") or ""):
            problems.append("the killed script did not end in a traceback: %s" % fold(spun.get("text")))
    return problems


# ============================ 一、正控：那一段脚本真的跑起来 ============================


class TheScriptRunsAndDrivesThisHostsSessionTest(unittest.TestCase):
    """一台没有界面层的宿主：真的起一段脚本，它装载 -> 擦洗 -> 点名读数，读的是这一台自己那份会话。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.host = windowless.WindowlessHost("the-script").start()
        cls.addClassCleanup(cls.host.stop)
        cls.empty = windowless.state_of(cls.host.action("state"))
        #   **一条**请求：装载 -> 擦洗 -> 点名读数（读的是这一台自己那份会话）。
        cls.script = cls.host.ask({"op": "run_script", "script": FULL_SCRIPT})
        cls.after = windowless.state_of(cls.host.action("state"))
        print("[T138] a script on a host with no window: exit=%s refused=%s; it printed %s"
              % (cls.script.get("exit_code"), cls.script.get("refused"),
                 fold(cls.script.get("text"))))

    def test_the_script_really_ran_and_read_this_hosts_own_session(self):
        problems = live_session_problems(self.script, self.after, self.empty)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_loading_really_moved_that_session(self):
        #   控制组：装载之后这一台是真的有模型、有动作、游标在脚本点名的那一帧上（否则上面那条
        #   "脚本看到的与端口读到的一样"在一条空会话上也成立）。
        self.assertTrue(self.after.get("has_model"), "the script loaded no model: %s"
                        % json.dumps(self.after, sort_keys=True))
        self.assertTrue(self.after.get("has_motion"), "the script loaded no motion: %s"
                        % json.dumps(self.after, sort_keys=True))
        self.assertEqual(as_int(self.after.get("frame")), SCRUB_TO,
                         "the script's scrub did not land on the frame it asked for: %s"
                         % json.dumps(self.after, sort_keys=True))
        self.assertGreater(as_int(self.after.get("end_frame")), 0,
                           "the motion the script loaded has no live range: %s"
                           % json.dumps(self.after, sort_keys=True))

    def test_a_script_that_printed_nothing_is_red(self):
        #   反证：喂一份"一个字节都没印"的答案 => 同一个判定必须红并点名（"跑了"分得开"没跑"）。
        silent = dict(self.script, text="")
        problems = live_session_problems(silent, self.after, self.empty)
        self.assertTrue(problems, "a script that printed nothing passed => that criterion spins on nothing")
        self.assertIn("BONES", "\n".join(problems))
        self.assertEqual(live_session_problems(self.script, self.after, self.empty), [],
                         "the control arm (this run's own reading) is red to begin with")


# ============================ 二、两台宿主上同一个结论 ============================


class TheSameScriptOnBothHostsTest(unittest.TestCase):
    """同一段脚本、同一封请求形状：一台没有界面层、一台有 —— 两份答案在跨进程那几格之外逐字节相同。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.windowless = windowless.WindowlessHost("both-hosts").start()
        cls.addClassCleanup(cls.windowless.stop)
        cls.port = Port(label="t138-same-script")
        cls.addClassCleanup(cls.port.close)
        if cls.port.port is None:
            raise AssertionError("the window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        #   两台宿主各跑一次**同一串字节**的请求：前言 -> 那一段脚本。
        cls.windowless_prelude = cls.windowless.ask({"op": "run_script", "script": PRELUDE})
        cls.window_prelude = cls.port.ask_json({"op": "run_script", "script": PRELUDE})
        cls.windowless_answer = cls.windowless.ask({"op": "run_script", "script": PRIMARY_SCRIPT})
        cls.window_answer = cls.port.ask_json({"op": "run_script", "script": PRIMARY_SCRIPT})
        print("[T138] one script, two hosts: the host with no window printed %s | the host with a window"
              " printed %s" % (fold(cls.windowless_answer.get("text")),
                               fold(cls.window_answer.get("text"))))

    def test_the_script_ran_on_both_hosts(self):
        for label, answer in (("the host with no window", self.windowless_answer),
                              ("the host with a window", self.window_answer)):
            with self.subTest(host=label):
                self.assertFalse(answer.get("refused"), "%s refused the script: %s"
                                 % (label, fold(answer.get("refusal") or answer.get("text"))))
                self.assertEqual(as_int(answer.get("exit_code")), 0, "%s did not run the script: %s"
                                 % (label, fold(answer.get("text"))))
        for label, answer in (("the host with no window", self.windowless_prelude),
                              ("the host with a window", self.window_prelude)):
            with self.subTest(host=label):
                self.assertEqual(as_int(answer.get("exit_code")), 0,
                                 "%s did not run the prelude: %s"
                                 % (label, fold(answer.get("refusal") or answer.get("text"))))

    def test_the_two_hosts_really_stood_in_the_same_place(self):
        #   控制组：那段脚本读回来的预览那一格就是判据点名的那一份（前言真的把两台放到同一个站位上，
        #   所以下面那条逐字节比较不是被一个与这一段脚本无关的格子挡住的）。
        for label, answer in (("the host with no window", self.windowless_answer),
                              ("the host with a window", self.window_answer)):
            with self.subTest(host=label):
                self.assertEqual(printed_cells(answer.get("text")).get("PREVIEW"), PREVIEW,
                                 "%s is not standing in the preview this criterion set: %s"
                                 % (label, fold(answer.get("text"))))

    def test_the_two_answers_are_the_same_outside_the_process_cells(self):
        problems = answer_problems(self.windowless_answer, self.window_answer,
                                   "one script, two hosts")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_both_hosts_stand_on_the_same_loaded_session(self):
        #   控制组：正文那一刻两台宿主手里都是**装了模型与动作**的那份会话（不是两条空会话上"结论
        #   相同"），而且正文那一条请求真的动了会话（它会话账那一格非空）。
        for label, answer in (("the host with no window", self.windowless_answer),
                              ("the host with a window", self.window_answer)):
            with self.subTest(host=label):
                state = answer.get("state") or {}
                self.assertTrue(state.get("has_model"), "%s has no model in that session: %s"
                                % (label, json.dumps(state, sort_keys=True)))
                self.assertTrue(state.get("has_motion"), "%s has no motion in that session: %s"
                                % (label, json.dumps(state, sort_keys=True)))
                self.assertTrue(answer.get("log"), "%s answered no account slice although that script"
                                " acted on the session: %s" % (label, fold(json.dumps(answer))[:200]))

    def test_the_cells_that_were_compared_away_really_differ(self):
        #   控制组：比掉的那几格真的**不是**常量（两个进程、两条连接、两次等的时长）—— 否则
        #   "它们被比掉了"这件事就说不清比掉了什么。
        for cell in ("pid", "port"):
            with self.subTest(cell=cell):
                self.assertNotEqual(self.windowless_answer.get(cell), self.window_answer.get(cell),
                                    "the two hosts report the same %r (%r): this criterion is not reading"
                                    " two processes" % (cell, self.windowless_answer.get(cell)))
        self.assertTrue((self.windowless_answer.get("queue") or {}).get("depth") is not None,
                        "the queue cell is not the port's own account: %r"
                        % (self.windowless_answer.get("queue"),))

    def test_a_cell_that_differs_turns_the_comparison_red_and_names_it(self):
        #   反证：把两份答案里的某一格弄不同 => 同一个判定必须红并点名那一格。
        doctored = dict(self.window_answer)
        doctored["state"] = dict(self.window_answer.get("state") or {}, frame=SCRUB_TO + 1)
        problems = answer_problems(self.windowless_answer, doctored, "one script, two hosts")
        self.assertTrue(problems, "two answers with different frames passed => that criterion spins on"
                                  " nothing")
        self.assertIn("state", " ".join(problems))

    def test_a_dropped_process_cell_turns_the_comparison_red_too(self):
        #   反证（另一头）：把"本来就会变"的那一格整格挖掉 => 同样红（比掉的是值，不是格子）。
        doctored = dict(self.window_answer)
        doctored.pop("pid", None)
        problems = answer_problems(self.windowless_answer, doctored, "one script, two hosts")
        self.assertTrue(problems, "an answer missing the pid cell passed => 'compared away' rests on nothing")
        self.assertIn("pid", " ".join(problems))


# ============================ 三、那一条能力按名拒绝，而请求本身成功 ============================


class TheOneCapabilityIsRefusedByNameTest(unittest.TestCase):
    """那台宿主上：import 界面层那个出口按名拒绝，'window' 那条算子**不存在**；请求本身成功。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.host = windowless.WindowlessHost("one-capability").start()
        cls.addClassCleanup(cls.host.stop)
        cls.before = windowless.state_of(cls.host.action("state"))
        cls.script = cls.host.ask({"op": "run_script", "script": CAPABILITY_SCRIPT})
        cls.after = windowless.state_of(cls.host.action("state"))
        print("[T138] a script that names the interface layer on a host with none: exit=%s refused=%s;"
              " it printed %s" % (cls.script.get("exit_code"), cls.script.get("refused"),
                                  fold(cls.script.get("text"))))

    def test_the_request_itself_succeeded(self):
        #   这一票语义变了的那一处：整条请求不再被拒（拿掉闸之前它是 rc=2、refused=true），
        #   而拒绝落在脚本点到的那一条能力上。
        self.assertFalse(self.script.get("refused"),
                         "the request was refused as a whole: the refusal has to land on that one"
                         " capability (exit=%r): %s"
                         % (self.script.get("exit_code"),
                            fold(self.script.get("refusal") or self.script.get("text"))))
        self.assertEqual(as_int(self.script.get("exit_code")), 0,
                         "the script did not run: %s" % fold(self.script.get("text")))

    def test_each_capability_is_refused_by_name_and_the_script_went_on(self):
        problems = capability_problems(self.script)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_that_refusal_did_nothing(self):
        problems = nothing_done_problems(self.before, self.after)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_step_that_fails_with_the_interpreters_own_sentence_is_red(self):
        #   反证：拒绝的载体没接上时（那一步给的是解释器自己那句 No module named）同一个判定必须红并
        #   点名 —— 判据判的是"按名拒绝"，不是"它失败了"。
        broken_text = (self.script.get("text") or "").replace(
            "IMPORT_REFUSED ", "IMPORT_REFUSED No module named 'mmdm_gui' // ")
        problems = capability_problems(dict(self.script, text=broken_text))
        self.assertTrue(problems, "the interpreter's own no-such-name sentence passed => that criterion"
                                  " spins on nothing")
        named = "\n".join(problems)
        self.assertIn(NOT_FOUND_MARK, named)
        self.assertIn(LAYER_MARK, named)
        self.assertEqual(capability_problems(self.script), [],
                         "the control arm (this run's own reading) is red to begin with")

    def test_a_sentence_from_the_other_band_is_red_too(self):
        #   反证二：把"有界面层那一台"那句缺窗口贴到那一步上 ⇒ 必须红（两档的话不许互相冒充）。
        sentence = ("window: refusing: this entry needs a window to run in and this call carries no"
                    " interactive context at all (ctx == nullptr), so nothing was done")
        broken = (self.script.get("text") or "").replace("ACTION_ABSENT ",
                                                         "ACTION_ABSENT " + sentence + " // ")
        problems = capability_problems(dict(self.script, text=broken))
        self.assertTrue(problems, "the 'needs a window' sentence passed for 'this version has no such"
                                  " operator'")
        self.assertIn(MISSING_WINDOW_MARK, "\n".join(problems))

    def test_a_request_refused_as_a_whole_is_red(self):
        #   反证（那一票拿掉的那道闸）：喂一份"整条被拒"的答案 => 同一个判定必须红并点名。
        problems = capability_problems(dict(self.script, refused=True, exit_code=2,
                                            refusal="control_port: refusing: op 'run_script' needs the"
                                                    " session access a script is bound to"))
        self.assertTrue(problems, "a whole-request refusal passed => that criterion spins on nothing")
        self.assertIn("the request itself was refused", "\n".join(problems))


# ============================ 四、kill 收得掉一段不合作的死循环 ============================


class TheKillTakesDownARunAwayScriptTest(unittest.TestCase):
    """宿主那条线程被一段纯 Python 死循环卡住时，kill 是唯一的出口 —— 契约与退出码一个字不改。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.host = windowless.WindowlessHost("the-kill").start()
        cls.addClassCleanup(cls.host.stop)
        cls.marker = os.path.join(TMP, "spinning.marker")
        if os.path.exists(cls.marker):
            os.remove(cls.marker)
        answers = {}
        cls.spun = None

        def spin_it():
            answers["spin"] = cls.host.ask({"op": "run_script", "script": SPIN_SCRIPT % cls.marker})

        cls.spin_thread = threading.Thread(target=spin_it, daemon=True)
        cls.addClassCleanup(cls.spin_thread.join, 60)
        cls.spin_thread.start()
        #   票 06：等的事件是**那段脚本写下的标记文件出现**（它真的跑到第一行了），本身不设界。
        while not os.path.exists(cls.marker):
            pass
        cls.marker_appeared = True
        #   前提（票 06）：产品自己报出那条活已经跑了至少 RUNNING_FLOOR_MS —— 不是"标记出现之后再睡
        #   1 秒大概就够了"（那是这台机器忙不忙的镜像），而且这一格也正是下面 kill 判词读的那个地板。
        cls.spin_running = wait_for_a_reading(
            lambda: cls.host.ask({"op": "status"}),
            lambda reading: (queue_facts(reading)[0] == "run_script"
                             and queue_facts(reading)[3] >= RUNNING_FLOOR_MS))
        cls.wedged = cls.spin_thread.is_alive()
        #   同一条封面的另一面（也是下面那条"它由端口线程当场答"那个读数的基线）：宿主那条线程被卡住
        #   时，一条**控制类**请求（status）照样答得出来，并点名此刻在跑的那一条。
        cls.wedged_status = cls.host.ask({"op": "status"})
        cls.still_wedged_after_the_status = cls.spin_thread.is_alive()
        cls.kill = cls.host.ask({"op": "kill"})
        cls.spin_thread.join()
        cls.spun = answers.get("spin")
        #   杀完之后：什么都没有在跑的那一档（退出码 1），然后普通请求又答得出来（那条线程回来了）。
        cls.nothing = cls.host.ask({"op": "kill"})
        cls.after = cls.host.ask({"op": "run_script", "script": "1 + 1"})
        print("[T138] kill on a host with no window: killed %s; the run-away script ended with"
              " %s" % ((cls.kill.get("control") or {}).get("killed"),
                       fold((cls.spun or {}).get("traceback"), 200)))

    def test_the_hosts_thread_really_was_wedged(self):
        self.assertTrue(self.marker_appeared,
                        "the run-away script never reached its first line (%s did not appear), so"
                        " nothing was wedged and this class judges nothing" % self.marker)
        self.assertTrue(self.wedged,
                        "the run-away script had already been answered before the kill went out (this"
                        " class judges nothing)")

    def test_the_port_answers_while_that_thread_is_wedged(self):
        #   控制类请求存在的理由：宿主那条线程被一段不合作的活占住时它是唯一的出口。
        self.assertTrue(self.still_wedged_after_the_status,
                        "the run-away script had already been answered before the status went out, so this"
                        " reading judges nothing")
        self.assertEqual(as_int(self.wedged_status.get("exit_code")), 0,
                         "the status did not come back while the host's thread was stuck: %s"
                         % fold(self.wedged_status.get("refusal") or ""))
        #   票 06：那一条判据自己掐的 5 s 上界删掉了 —— "它没有等前面那一条"由**产品自报**的那两格
        #   判（下面那两条形状判定读的 control_class_problems / 同一处点名），加上上面那条"答出来的
        #   时候它**还**卡着"。
        running = (self.wedged_status.get("control") or {}).get("running")
        self.assertIsInstance(running, dict,
                              "the status named nothing that was running: %r"
                              % (self.wedged_status.get("control"),))
        self.assertEqual(running.get("op"), "run_script", "the status names the wrong request: %r" % (running,))
        #   同一处事实，不是第二份记账：kill 稍后杀的那条与这条 status 点名的是**同一条请求**。
        self.assertEqual(int((self.kill.get("control") or {}).get("killed", {}).get("connection", -1)),
                         int(running.get("connection", -2)),
                         "the status and the kill name two different requests for one and the same running"
                         " one (%r vs %r)" % (running, (self.kill.get("control") or {}).get("killed")))

    def test_the_kill_contract_and_its_exit_codes_are_unchanged(self):
        problems = kill_problems(self.kill, self.spun)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_host_answers_again_afterwards(self):
        self.assertEqual(as_int(self.after.get("exit_code")), 0,
                         "the host is not answering again after the kill: %s"
                         % fold(self.after.get("refusal") or self.after.get("text")))
        self.assertEqual(as_int(self.nothing.get("exit_code")), 1,
                         "a kill with nothing running is 'ran, judged no' (exit 1), not %r: %s"
                         % (self.nothing.get("exit_code"), fold(self.nothing.get("text"))))
        self.assertFalse(self.nothing.get("refused"),
                         "a kill with nothing running was refused: %s" % fold(self.nothing.get("refusal")))

    def test_a_kill_that_named_nothing_is_red(self):
        #   反证：喂一份"没点名它杀掉了什么"的 kill 答案 => 同一个判定必须红并点名那一格。
        silent = dict(self.kill)
        silent["control"] = dict(self.kill.get("control") or {}, killed=None)
        problems = kill_problems(silent, self.spun)
        self.assertTrue(problems, "a kill that named nothing passed => that criterion spins on nothing")
        self.assertIn("named nothing", "\n".join(problems))

    def test_a_kill_that_waited_in_the_queue_is_red(self):
        #   反证（另一头，票 06）：喂一份"它排在队伍里等到了"的 kill 答案（产品自报的 waited_polls /
        #   waited_ms 都是非 0）⇒ 同一个判定必须红并点名绕过队列那一格 —— 判的仍然是同一件事
        #   （"等被杀的那一条"不是 kill），只是不再由一个判据掐的秒数来判。
        queued_like = dict(self.kill)
        queued_like["queue"] = dict(self.kill["queue"], waited_ms=350, waited_polls=7)
        problems = kill_problems(queued_like, self.spun)
        self.assertTrue(problems, "a kill that waited for the thing it kills passed => that criterion"
                                  " spins on nothing")
        self.assertIn("waited", "\n".join(problems))


if __name__ == "__main__":
    unittest.main()
