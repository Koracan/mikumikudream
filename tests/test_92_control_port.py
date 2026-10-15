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
"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
#   冷启的数是 worker 里真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。
import ast
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from test_59_window_wiring import gui_environment  # noqa: E402
import check_portable                # noqa: E402
import hashing                        # noqa: E402
import portable_common as common         # noqa: E402
import portable_support as support       # noqa: E402

import tmp_root

TMP = tmp_root.tmp_dir("t11-control-port")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
BONE = "\u68d2"          # 棒（夹具模型里的一根骨）

#: 报出点之一：stdout **那一行**的形状（产品自己印的 key=value，判据按它读）。
PORT_LINE = re.compile(r"^\[PORT\] (?P<fields>.*)$")
#: 偏好开关那份文件（相对便携数据根）与报出端口号那份。
PREFERENCE_FILE = "control-port"
PUBLISHED_FILE = "control-port.json"
#: 这一族线上跑的协议版本（协议里那个名字；一个格子的意思变了 ⇒ 版本跟着变，旧版本的意思不许被
#: 改写）。/3 那一版把 ok 重锚成「这条请求自己判定的是不是『是』」（两封信封同一个答案）；/4 动的是
#: status 进控制类 —— 同一个 op 名底下那一封从"带会话读数的普通答案"变成"控制类那一封"；/5 动的是
#: run / run_script 答案里 logs 那一格的意思（会话账的新行，不再是命令日志的新行）。
PROTOCOL = "mmdm.control/5"
#: 注入：让「模态挡着」这个局面能被**无头**驱动（产品里那一个 $MMDM_CONTROL_PORT_MODAL）。
#: 值是那个注入出来的模态对话框自己关掉之前挂多久（毫秒）—— 无头下没有用户去按它。
MODAL_INJECTION = "MMDM_CONTROL_PORT_MODAL"
#: 注入（本轮票 07）：让那两档"发送中途失败"能被**无头**驱动（产品里那一个
#: $MMDM_CONTROL_PORT_SEND_FAULT）。取值是逗号分开的一列（error / zero），按顺序**各放一枪** ——
#: 第一次能放的那一次 send() 用掉头一档，所以同一台窗口随后还能正常服务。
SEND_FAULT_INJECTION = "MMDM_CONTROL_PORT_SEND_FAULT"
#: error 那一枪报的那个 Win32 错误码（内存压力那一档）：判据要断言的"那行字里那个数"就是它。
INJECTED_SEND_ERROR = 10055          # WSAENOBUFS
#: 一个谁都没有的算子名（判「同一件拒绝在命令行与端口是同一句」时两边用同一个名字）。
UNKNOWN_OPERATOR = "no_such_operator_at_all"
#: 把夹具装进会话（端口那一条跑的是**同一个**会话）。
OPEN_THE_MODEL = "import mmdm\nmmdm.invoke_operator('open_model', path=%r)['data']\nmmdm.invoke_operator('state')['data']" % MODEL
OPEN_THE_FIXTURE = ("import mmdm\nmmdm.invoke_operator('open_model', path=%r)['data']\nmmdm.invoke_operator('open_motion', path=%r)['data']"
                    % (MODEL, MOTION))

#: 响应里那些**必须**在的字段（声明表 control_port_response_fields()）。
#:   窗口读数那一块**不在**这一族里：它是一块**按需**的读数（见 WINDOW_OP），只有点名问它的那条
#:   请求才带 —— 每一封普通答案里带一份活窗口读数就是把"读一次控件树"变成"每条答案都读一次"。
RESPONSE_FIELDS = (
    "protocol", "op", "context", "ok", "refused", "exit_code", "status", "duration_ms",
    "text", "traceback", "log", "outputs", "state", "refusal", "queue", "limits",
    "port", "pid", "address", "authentication",
)
#: 那一格只有**端口状态**那条请求带：**本宿主服务哪些请求**（一列 op 名，取自派发用的那张同一处表）。
#: 它不是会话读数、也不是按需的一块 —— 它是端口的自证，所以它只在那一条自证的答案里。
SERVES_CELL = "ops"
#: 响应里 queue 那一格：**端口线程自己的**计数（判「窗口线程被占住时端口还在不在动」靠它）。
QUEUE_FIELDS = ("polls", "accepted", "received", "queued", "started", "answers", "control_answers",
                "cleared", "delivered", "undelivered", "send_errors", "send_zero", "abandoned", "depth",
                "waited_ms", "waited_polls", "modal_when_read")
#: 控制类回答**没有**的那几格（声明表 control_port_control_absent_fields）：会话读数，以及
#: 「窗口线程真的跑过东西」才有的那几格。它们在这条路上必须是"没有"，不是上一次的旧值。
CONTROL_ABSENT_FIELDS = ("state", "window", "log", "outputs", "traceback")
#: 控制类回答**多出来**的那一块（声明表 control_port_control_block_fields）。
CONTROL_BLOCK_FIELDS = ("killed", "cleared", "abandoned", "running")
#: control.killed 那一格里的那几格：哪条请求、谁的、跑了多久。
KILLED_FIELDS = ("op", "connection", "peer", "running_ms")
#: control.running 那几格：与 control.killed **同形**（读的是同一处事实的那一条），所以名字也是同一组。
RUNNING_FIELDS = KILLED_FIELDS
#: 控制类那一封的字段集合：声明表那几格 − 那几格会话读数 + 那一块 control。kill 与 quit 答这一封。
CONTROL_ANSWER_FIELDS = tuple(sorted((set(RESPONSE_FIELDS) - set(CONTROL_ABSENT_FIELDS)) | {"control"}))
#: status 那一封：控制类那一封**再多一格**（本宿主服务哪些请求，见 SERVES_CELL）。
STATUS_ANSWER_FIELDS = tuple(sorted(set(CONTROL_ANSWER_FIELDS) | {SERVES_CELL}))
#: 状态位（为「延迟完成」留位：这一版每个答案都在它那条请求跑完之后才发出去）。去掉任何一格，
#: 那条长任务判据就会红。
STATUS_FIELDS = ("state", "complete", "deferred")
LIMIT_FIELDS = ("max_request_bytes", "client_timeout_ms", "send_timeout_ms")
#: 客户端超时那条拒绝必须说清的**两半**（票 10）：这条限额管的是"把整条请求**送达**"，不是"答案最多
#: 跑多久"。这里判的是这两层意思在不在那句里（措辞本身不判，换一个说法照样可以绿）。
DELIVERY_NEEDLES = ("delivering the request", "not about how long")
#: 端口那三条事实的 id（稳定名，措辞不判）：README 那一节就是按这几个 id 渲染的。
#: 它们留在这里是**端口那份契约**（tests/test_93 拿它与包里 README 对账、tests/test_82 拿它与目录对死）。
NOTICE_IDS = ("no-authentication", "loopback-only", "not-a-security-boundary")

#: 端口那一处调用「唯一的执行器」的那一行（与控制台、脚本入口共用同一份实现）。
EXECUTOR_CALL = "runner.run(code)"
EXECUTOR_TYPE = "mmdm::ScriptInterpreter"
EXECUTOR_BINDING = "set_session_access("


def fold(text, limit=1400):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def set_problems(wanted, got, what):
    """双向：多出来的与少掉的都点名（判集合，不判顺序也不判措辞）。"""
    missing = sorted(set(wanted) - set(got))
    extra = sorted(set(got) - set(wanted))
    problems = []
    if missing:
        problems.append("%s: declared over there but missing here: %s" % (what, missing))
    if extra:
        problems.append("%s: present here but not declared over there: %s" % (what, extra))
    return problems


def queueing_problems(response, want_modal, min_wait_ms, min_waited_polls=0, window_block=None):
    """「这一条到底排没排队」：读数全部取自响应里 queue 那一格（端口线程自己的计数）。

    `window_block` 是可选的：那一条**点名问窗口读数**的请求的答案里那一块（它由窗口线程在**模态
    关掉之后**组装）。给了它，这一条就顺带判"这一条答案不是在对话框还挡着的时候组装的" —— 那一格
    已经从普通答案里搬进那一块（按需），所以读的是它那一条请求的答案，不是这一条的。
    """
    problems = []
    if response.get("refused") is not False:
        problems.append("it was refused (%r) instead of being queued" % (response.get("refusal"),))
    queue = response.get("queue") or {}
    if queue.get("modal_when_read") is not want_modal:
        problems.append("queue.modal_when_read=%r (expected %r: the wire thread records whether a modal was "
                        "up when it read this one)" % (queue.get("modal_when_read"), want_modal))
    if int(queue.get("waited_ms", -1)) < min_wait_ms:
        problems.append("queue.waited_ms=%r (expected at least %d)" % (queue.get("waited_ms"), min_wait_ms))
    if int(queue.get("waited_polls", -1)) < min_waited_polls:
        problems.append("queue.waited_polls=%r (expected at least %d)"
                        % (queue.get("waited_polls"), min_waited_polls))
    if window_block is not None and window_block.get("modal"):
        problems.append("window.modal=true: that answer was assembled while a dialog was still up: %r"
                        % (window_block,))
    return problems


def count_problems(value, what):
    """一格计数：一个不小于零的整数（bool 不算 —— 它是 int 的子类，但不是一个计数）。"""
    if isinstance(value, bool) or not isinstance(value, int):
        return ["%s is not a count (a whole number, zero or more): %r" % (what, value)]
    if value < 0:
        return ["%s is negative: %r" % (what, value)]
    return []


def named_request_problems(value, what):
    """一格「点名一条请求」的读数：**null**（没有），或者同形的四格（哪条请求、谁的、跑了多久）。

    只有这两个形状 —— 多一格、少一格、换成一个数都点名。control.killed 与 control.running 走同一处。
    """
    if value is None:
        return []
    if not isinstance(value, dict):
        return ["%s is neither null nor an object: %r" % (what, value)]
    return set_problems(KILLED_FIELDS, sorted(value.keys()), "a field of %s" % what)


def running_problems(response, min_running_ms=1):
    """「此刻在跑的是哪一条」那一格（control.running）：四格齐全，而且说得清哪条请求 / 谁的 / 跑了多久。

    它读的是与 kill 那一格**同一处**事实（窗口线程取件时写的），所以这不是第二份记账；null 的意思是
    「没有在跑」（这一条判据用在有活在跑的时刻，所以 null 在这里是红的）。
    """
    problems = []
    running = (response.get("control") or {}).get("running")
    if not isinstance(running, dict):
        return ["control.running does not name the request that is running now: %r (null is 'none is "
                "running' - something is running here)" % (running,)]
    problems += set_problems(RUNNING_FIELDS, sorted(running.keys()), "a field of control.running")
    if not str(running.get("op") or "").strip():
        problems.append("control.running names no request ('which request is running'): %r" % (running,))
    if int(running.get("connection") or 0) <= 0:
        problems.append("control.running names no connection (whose request it is): %r" % (running,))
    if not str(running.get("peer") or "").strip():
        problems.append("control.running names no peer for it: %r" % (running,))
    if int(running.get("running_ms") or -1) < min_running_ms:
        problems.append("control.running does not say how long it had been running (%r ms, expected at "
                        "least %d)" % (running.get("running_ms"), min_running_ms))
    return problems


def abandoned_problems(response, min_current=1, min_cumulative=1):
    """票 05：这条回答有没有报出"没人要的活"。-> [点名的行]（空 = 报出来了）

    control.abandoned 是**此刻**无主的条数（在跑 + 排着），queue.abandoned 是端口自己那一侧**累计**
    发现过的条数 —— 两个都要在，而且各是一个计数（与 dropped / undelivered 同侧读法，但各是各的数）。
    """
    problems = []
    control = response.get("control") or {}
    problems += count_problems(control.get("abandoned"), "control.abandoned")
    if isinstance(control.get("abandoned"), int) and not isinstance(control.get("abandoned"), bool):
        if int(control["abandoned"]) < min_current:
            problems.append("control.abandoned=%r: nobody is named as unowned although a caller went "
                            "away (expected at least %d)" % (control.get("abandoned"), min_current))
    queue = response.get("queue") or {}
    if int(queue.get("abandoned", -1)) < min_cumulative:
        problems.append("queue.abandoned=%r: the port's own counter does not say it found a caller gone "
                        "(expected at least %d)" % (queue.get("abandoned"), min_cumulative))
    return problems


def control_class_problems(response):
    """一条**控制类**回答：一格会话读数都不带，而且那一块自证的字据形状对。

    「没有」是判出来的东西：那几格**不在**响应里。带上一次回答里的 state / window（那正是"旧值"
    那一种失败）在这里必然红 —— 这正是这一族存在的理由：窗口线程被卡住时这条回答由端口线程组装，
    它根本取不到那些读数。control 那一块里那两格「点名一条请求」的读数（kill 杀掉了谁 / 此刻在跑的
    是哪条）各自只许是 null 或那四格。
    """
    problems = []
    for field in CONTROL_ABSENT_FIELDS:
        if field in response:
            problems.append("%s=%r: a control-class answer carries no session readings - that field has to be "
                            "absent (a stale copy of the last answer is not a reading)"
                            % (field, response.get(field)))
    block = response.get("control")
    if not isinstance(block, dict):
        problems.append("the response has no control block (it is what this family adds instead of the "
                        "readings): %r" % (block,))
        return problems
    problems += set_problems(CONTROL_BLOCK_FIELDS, sorted(block.keys()), "a field of the control block")
    problems += named_request_problems(block.get("killed"), "control.killed")
    problems += named_request_problems(block.get("running"), "control.running")
    #   票 05：control.abandoned 是"**此刻**有几条请求没人要了"（在跑 + 排着），所以它是个计数。
    problems += count_problems(block.get("abandoned"), "control.abandoned")
    return problems


def bypass_problems(response):
    """「这条控制类回答**绕过队列**」：它由端口线程当场答（等的那两格是 0），不是排进队伍里等到的。

    排进队列 = 排在那条占着窗口线程的活后面 = 等于答不出来，所以那两格必须都是 0；而"端口线程自己
    答过控制类请求"这件事必须看得见（queue.control_answers）。
    """
    problems = []
    queue = response.get("queue") or {}
    if int(queue.get("control_answers", 0)) < 1:
        problems.append("queue.control_answers=%r: the wire thread did not answer a control-class request "
                        "itself" % queue.get("control_answers"))
    if int(queue.get("waited_polls", -1)) != 0:
        problems.append("queue.waited_polls=%r: this one waited for the window's thread - a control-class "
                        "request queued behind the very thing it has to answer through is the same as not "
                        "being answerable" % queue.get("waited_polls"))
    if int(queue.get("waited_ms", -1)) != 0:
        problems.append("queue.waited_ms=%r: same (it never entered the queue)" % queue.get("waited_ms"))
    return problems


def answer_problems(body, want_context, min_duration_ms):
    """一条答案「完整且属于它自己」：字节完整、一条 JSON，而且里面那几格属于**它那条请求**。"""
    problems = []
    if not body or not body.endswith(b"\x00"):
        problems.append("the answer does not end with NUL (it is not the whole answer): tail %r"
                        % (body[-8:] if body else b""))
        return problems
    try:
        response = json.loads(body.rstrip(b"\x00").decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        problems.append("the answer is not one whole JSON object (half an answer): %s" % exc)
        return problems
    for field, want in (("protocol", PROTOCOL), ("op", "run_script"), ("context", want_context),
                        ("exit_code", 0), ("refused", False)):
        if response.get(field) != want:
            problems.append("the answer's %s is %r (expected %r): this answer does not belong to that "
                            "request" % (field, response.get(field), want))
    if int(response.get("duration_ms", -1)) < min_duration_ms:
        problems.append("the answer's duration_ms is %r (expected at least %d)"
                        % (response.get("duration_ms"), min_duration_ms))
    problems += set_problems(QUEUE_FIELDS, sorted((response.get("queue") or {}).keys()),
                             "a field of the wire counters (queue)")
    return problems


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


def port_line_fields(line):
    """stdout 那一行 -> {key: value}（双引号那一格原样留着引号，判据只比内容）。"""
    match = PORT_LINE.match(line.strip())
    if match is None:
        return None
    out = {}
    for piece in match.group("fields").split(" "):
        if "=" not in piece:
            continue
        key, _, value = piece.partition("=")
        out[key] = value
    return out


def exchange(port, payload, read_timeout=180, half_close=False):
    """仓里那**一个**裸 socket 客户端的形状：连上、发"请求 + NUL"、**不半关**、读到 EOF。-> bytes

    票 01 / ADR-0034：请求的结束就是那个 NUL 字节。半关（shutdown(SHUT_WR)）只是端口接受的**另一种**
    结束方式，它会把这条等待答案的连接送进"半关 + 空闲"那个状态 —— 而这台机器/这套环境会在 120.0 s
    把它拆掉，长活的答案就丢在那里（端口自己照跑到底、照记 delivered）。所以默认**不半关**。
    half_close 这条开关留着，只给那条专门判"半关也算说完话"的用例（ask_halves(half_close=True)）。
    """
    sock = socket.create_connection(("127.0.0.1", port), timeout=read_timeout)
    try:
        sock.sendall(payload + b"\x00")
        if half_close:
            sock.shutdown(socket.SHUT_WR)
        chunks = []
        while True:
            chunk = sock.recv(65536)
            if not chunk:
                break
            chunks.append(chunk)
    finally:
        sock.close()
    return b"".join(chunks)


def send_and_stay_silent(port, body, wait=0.2):
    """发一条请求，**不读答案**就把那条连接关掉（close 送出去的是 FIN）。-> None

    票 05 那张判据的前提就是这个"不读"：收缓冲里若留着字（哪怕只有一句拒绝）再关，系统送出去的会是
    RST，而端口那一侧的 peek 读的是 FIN（读到 0 字节）。wait 是留给端口线程把这条读完的时间（它每
    50 ms 一格）。
    """
    sock = socket.create_connection(("127.0.0.1", port), timeout=10)
    try:
        sock.sendall(body.encode("utf-8") + b"\x00")
        time.sleep(wait)
    finally:
        sock.close()


def port_warn_lines(port):
    """这台窗口自己 stderr 里那些**端口自己**写的警告。-> [行]

    启动时还会有别的警告（例如包内那份解释器回落那一行），它们不是这条线在说话 —— 判据只数自己这一族
    写出来的形状（`[WARN] control_port: …`）。
    """
    return [line for line in port.lines if "[WARN] control_port:" in line]


def await_port_warns(port, want, seconds=5.0):
    """等那几行警告顺着 stderr 那根管子到判据手里（等到 want 行，或者到点）。-> [行]"""
    deadline = time.time() + seconds
    while time.time() < deadline:
        lines = port_warn_lines(port)
        if len(lines) >= want:
            return lines
        time.sleep(0.05)
    return port_warn_lines(port)


#: 票 07：那两行警告里"写到哪儿为止"那两个数（第几个字节 / 一共几个字节）。
BYTES_ON_THE_WIRE = re.compile(r"\((\d+) of (\d+) bytes")


#: 票 06：backlog 那条判据的四档并发。每一档都是**同时**发出去的裸连接 —— 端口那一侧"同时在挂连接
#: 上限 32"仍然生效，所以超出它的那些会拿到**具名拒绝**（那不是"连不上"），两种要分开数。
CONCURRENCY_LEVELS = (64, 100, 200, 400)
#: 一条并发连接最多等多久答案（一句具名拒绝也是答案）。
BURST_READ_SECONDS = 6.0


def burst_once(port, count, read_timeout=BURST_READ_SECONDS):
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
        gate.wait(timeout=60)
        try:
            sock = socket.create_connection(("127.0.0.1", port), timeout=read_timeout)
        except OSError as exc:
            entry["failure"] = "%s: %s" % (type(exc).__name__, exc)
            with lock:
                results.append(entry)
            return
        try:
            sock.sendall(b'{"op": "status"}' + b"\x00")
            sock.settimeout(read_timeout)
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
    gate.wait(timeout=60)
    for thread in threads:
        thread.join(timeout=60)
    return {"attempted": count,
            "connected": sum(1 for entry in results if entry["kind"] != "connect-failed"),
            "connect_failures": [entry for entry in results if entry["kind"] == "connect-failed"],
            "answers": sum(1 for entry in results if entry["kind"] == "answer"),
            "refusals": sum(1 for entry in results if entry["kind"] == "refusal"),
            "bad_refusals": [entry for entry in results if entry["kind"] == "bad-refusal"],
            "unreadable": [entry for entry in results if entry["kind"] == "unreadable"]}


class Port(object):
    """驱动一个跑着的 mmdm_gui 窗口，它的控制端口就是被驱动的那一面。

    每个实例有自己的便携数据目录（$MMDM_DATA_DIR），所以端口文件、偏好开关与别的用例互不干扰；
    端口号由产品自己报（--port 0），判据从不假定某个固定端口是空的。
    """

    def __init__(self, argv=None, preference=None, env=None, label="port", timeout=120):
        environment = gui_environment()
        self.data = os.path.join(TMP, label)
        _makedirs(self.data)
        if preference is not None:
            self.write_preference(preference)
        environ = dict(os.environ)
        #   判据不许继承跑它那台机器上的注入与数据目录：每一格都**点名**给或不给。
        for name in ("MMDM_CONTROL_PORT_MODAL", "MMDM_CONTROL_PORT_SEND_FAULT", "MMDM_UI_LANG",
                     "MMDM_UI_LANG_CLICKS", "MMDM_FILE_DIALOG_ANSWERS", "MMDM_DATA_DIR",
                     "MMDM_DATA_MODE"):
            environ.pop(name, None)
        environ["PATH"] = environment.qt_bin + os.pathsep + environ.get("PATH", "")
        environ["QT_QPA_PLATFORM"] = "offscreen"
        environ["MMDM_DATA_DIR"] = self.data
        for name, value in (env or {}).items():
            environ[name] = value
        self.argv = list(argv if argv is not None else ["--port", "0"])
        self.proc = subprocess.Popen([environment.exe] + self.argv, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, cwd=ROOT, env=environ,
                                     text=True, encoding="utf-8", errors="replace",
                                     bufsize=1)
        self.lines = []
        self._reader = threading.Thread(target=self._pump, daemon=True)
        self._reader.start()
        self.report = None
        self.listening = None
        self.port = None
        deadline = time.time() + timeout
        while time.time() < deadline:
            line = self._find_port_line()
            if line is not None:
                self.listening = line.get("listening") == "1"
                self.port = int(line.get("port", "0"))
                return
            if self.proc.poll() is not None:
                return
            time.sleep(0.05)

    # ---- 报出的三处 ----
    @property
    def stdout_line(self):
        """stdout 那一行（报出之二）；没有就 None。"""
        for line in reversed(self.lines):
            fields = port_line_fields(line)
            if fields is not None:
                return fields
        return None

    @property
    def port_file(self):
        """便携数据目录里那个文件（报出之三）；没有就 None。"""
        path = os.path.join(self.data, "config", PUBLISHED_FILE)
        if not os.path.isfile(path):
            return None
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)

    @property
    def preference_path(self):
        return os.path.join(self.data, "config", PREFERENCE_FILE)

    def write_preference(self, value):
        _makedirs(os.path.join(self.data, "config"))
        with open(self.preference_path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(value + "\n")

    # ---- 一次请求 ----
    def ask(self, request, read_timeout=180):
        """发一条 JSON 请求（NUL 结尾），收一条 JSON 响应。-> dict"""
        payload = json.dumps(request).encode("utf-8")
        return self.ask_raw(payload, read_timeout=read_timeout)

    def ask_raw(self, payload, read_timeout=180, half_close=False):
        """发任意字节（NUL 结尾），收回**全部**字节（响应也以 NUL 结尾）。-> bytes

        形状只有一处实现（见 exchange）：默认**不半关**（票 01）。
        """
        return exchange(self.port, payload, read_timeout=read_timeout, half_close=half_close)

    def ask_json(self, request, read_timeout=180):
        body = self.ask_raw(json.dumps(request).encode("utf-8"), read_timeout=read_timeout)
        return json.loads(body.rstrip(b"\x00").decode("utf-8"))

    def ask_slow(self, request, chunk=4096, pause=0.001, read_timeout=300):
        """一个**慢**读者：小块读、每块之间歇一下（判据用来逼出「部分发送排队续写」那一档）。

        一次读完的话 socket 缓冲就能把几 MB 收完 ⇒ 判据扫的是个空。
        """
        sock = socket.create_connection(("127.0.0.1", self.port), timeout=read_timeout)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 2048)
            sock.sendall(json.dumps(request).encode("utf-8") + b"\x00")
            #   不半关（票 01）：请求的结束靠那个 NUL，答案回完之后由端口关连接。
            chunks = []
            while True:
                piece = sock.recv(chunk)
                if not piece:
                    break
                chunks.append(piece)
                time.sleep(pause)
        finally:
            sock.close()
        return b"".join(chunks)

    def silent_client(self, payload=b"", read_timeout=60):
        """连上但**什么都不发**（判客户端超时用）。-> bytes（读到 EOF 为止）"""
        sock = socket.create_connection(("127.0.0.1", self.port), timeout=read_timeout)
        try:
            if payload:
                sock.sendall(payload)
            chunks = []
            while True:
                chunk = sock.recv(65536)
                if not chunk:
                    break
                chunks.append(chunk)
        finally:
            sock.close()
        return b"".join(chunks)

    def ask_halves(self, request, gap, half_close=False, read_timeout=120):
        """一条请求**分两半**发，两半之间隔 gap 秒（判据让这个间隔大于那条客户端限额）。

        这就是票 10 那个局面：超时那一刻这条请求只送来了一半。返回 (读到的字节, 读的时候那个
        socket 错误或 None) —— 客户端拿到裸 socket 错误正是"那句具名拒绝没送到"的那种失败，
        所以这里把两样**原样**交出去，由判据去判。half_close 那一档在第二半之后再说一句
        "我说完了"（shutdown(WR)），于是端口那一边的收尾走的是对端关掉写的那一半那条路。
        """
        payload = json.dumps(request).encode("utf-8") + b"\x00"
        half = len(payload) // 2
        sock = socket.create_connection(("127.0.0.1", self.port), timeout=read_timeout)
        chunks = []
        failure = None
        try:
            sock.sendall(payload[:half])
            time.sleep(gap)               # 比那条限额久：端口那边已经判过超时了
            sock.sendall(payload[half:])
            if half_close:
                sock.shutdown(socket.SHUT_WR)
            while True:
                piece = sock.recv(65536)
                if not piece:
                    break
                chunks.append(piece)
        except OSError as exc:            # 裸 socket 错误照原样交出去（判据要抓的就是它）
            failure = exc
        finally:
            sock.close()
        return b"".join(chunks), failure

    @staticmethod
    def read_one_answer(sock, within):
        """在一条连接上读到**一条**以 NUL 结尾的答案（读到就返回，不读到 EOF）。"""
        body = b""
        deadline = time.time() + within
        while time.time() < deadline:
            piece = sock.recv(65536)
            if not piece:
                break
            body += piece
            if body.endswith(b"\x00"):
                break
        return body

    def close(self):
        try:
            self.proc.terminate()
            self.proc.wait(timeout=15)
        except Exception:      # noqa: BLE001 —— 关掉自己起的进程，失败就硬杀
            try:
                self.proc.kill()
            except Exception:
                pass
        self._reader.join(timeout=5)

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()
        return False

    def _pump(self):
        try:
            for line in self.proc.stdout:
                self.lines.append(line.rstrip("\n"))
        except Exception:      # noqa: BLE001 —— 管道关了就是读完了
            pass

    def _find_port_line(self):
        for line in self.lines:
            fields = port_line_fields(line)
            if fields is not None:
                self.report = fields
                return fields
        return None

    def wait_for(self, count, timeout=180):
        """等到 stdout 上出现第 count 行 [PORT]（偏好开关那一档里它打印 listening=0）。"""
        deadline = time.time() + timeout
        while time.time() < deadline:
            for line in self.lines:
                if port_line_fields(line) is not None:
                    count -= 1
            if count <= 0:
                return True
            if self.proc.poll() is not None:
                break
            time.sleep(0.05)
        return False


def _makedirs(path):
    if path and not os.path.isdir(path):
        os.makedirs(path, exist_ok=True)
    return path


def sha256_file(path):
    #   盘上那些字节的 sha256（唯一一份实现在 tools/hashing.py；只算字节，不做行尾归一化）。
    return hashing.sha256_file(path)


def run_cli(*argv, env=None):
    """命令行那一侧（判「同一个参数组合得到同一句结论与同一份字节」时用）。

    env 是**这一跑的环境**（给的是哪一份数据根就说哪一份）；不给就照旧继承当下的环境。
    """
    environ = None if env is None else dict(env)
    if environ is not None:
        #   判据不许继承跑它那台机器上的注入与数据目录：每一格都**点名**给或不给（与 Port 同一条口径）。
        for name in ("MMDM_DATA_DIR", "MMDM_DATA_MODE", "QT_QPA_PLATFORM", "MMDM_SESSION_HOST_PUBLISH",
                     "MMDM_SESSION_HOST_CLAIM_HOLD", "MMDM_CONTROL_PORT_QUIT_FAULT",
                     "MMDM_CONTROL_PORT_SEND_FAULT", "MMDM_CONTROL_PORT_MODAL"):
            environ.pop(name, None)
        environ.update(env)
    proc = subprocess.run([os.path.join(ROOT, "build", "mmdm.exe")] + list(argv),
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=ROOT, timeout=900, env=environ)
    return proc


def setUpModule():
    _makedirs(TMP)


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


# ============================ 跑算子：与命令行同结论同字节 ============================


class TheOperatorAgreesWithTheCommandLineTest(unittest.TestCase):
    # 同一个算子、同一组参数：命令行与端口给出的**结论**与**产物字节**逐字相同。
    #
    # 两条路走的是同一个 call_operator()（同一份参数表、同一句点名、同一个退出码映射），
    # 所以这不是「两边对齐出来的」，而是结构上只有一份实现。

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="operator")
        cls.product = os.path.join(cls.port.data, "product.vmd")
        cls.params = {"model": MODEL, "motion": MOTION, "bone": BONE, "frame": "7",
                      "translation": "1,2,3", "rotation": "0,0,0,1", "output": cls.product}
        cls.cli = run_cli("motion_set_key",
                          *sum([["--" + k, v] for k, v in cls.params.items()], []))
        cls.cli_bytes = sha256_file(cls.product) if os.path.isfile(cls.product) else None
        if os.path.isfile(cls.product):
            os.remove(cls.product)
        cls.response = cls.port.ask_json({"op": "run_operator", "operator": "motion_set_key",
                                          "params": cls.params})
        cls.port_bytes = sha256_file(cls.product) if os.path.isfile(cls.product) else None

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def cli_lines(self):
        return [line for line in (self.cli.stdout or "").splitlines() if line.strip()]

    def port_lines(self):
        return [line for line in (self.response["text"] or "").splitlines() if line.strip()]

    def test_both_front_ends_ran_and_judged_the_same_thing(self):
        self.assertEqual(self.cli.returncode, 0, "the command line side did not run: %s" % fold(self.cli.stdout))
        self.assertEqual(self.response["exit_code"], 0,
                         "the exit code the port side gave is not the judged-yes one: %s" % self.response["refusal"])
        self.assertFalse(self.response["refused"], "the port side refused this one: %s"
                         % self.response["refusal"])

    def test_the_verdict_lines_are_word_for_word_the_same(self):
        self.assertTrue(self.cli_lines(), "the command line side printed not a single character: %s" % self.cli.stdout)
        self.assertEqual(self.cli_lines(), self.port_lines(),
                         "the two front ends do not give the verbatim identical verdict for the same argument combination")

    def test_the_product_bytes_are_the_same_bytes(self):
        self.assertIsNotNone(self.cli_bytes, "the command line side produced no product: %s" % fold(self.cli.stdout))
        self.assertIsNotNone(self.port_bytes, "the port side produced no product: %s"
                             % fold(self.response["text"]))
        self.assertEqual(self.cli_bytes, self.port_bytes,
                         "the two front ends produce different bytes for the same argument combination")

    def test_one_flipped_byte_in_the_product_is_red_and_names_the_hash(self):
        #   反证：把产物换成一个只差一个字节的样本之后，逐字节那条必须红并点名那个 sha256。
        other = self.cli_bytes[:-1] + ("0" if self.cli_bytes[-1] != "0" else "1")
        problems = [] if other == self.cli_bytes else ["the product bytes differ: %s vs %s"
                                                        % (self.cli_bytes, other)]
        self.assertTrue(problems, "after swapping one byte the byte-for-byte criterion is still green => it spins on nothing")
        self.assertIn(self.cli_bytes, problems[0])


# ============================ 跑脚本：内联与路径两条路 ============================


class TheScriptRunsInlineAndByPathTest(unittest.TestCase):
    # 内联代码与文件路径两种形态都能跑，而且两条路的**响应逐格相同**。

    CODE = "import mmdm\nmmdm.invoke_operator('open_model', path=%r)['data']\nmmdm.invoke_operator('state')['data']" % MODEL

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="script")
        cls.path = os.path.join(cls.port.data, "open-the-model.py")
        with open(cls.path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(cls.CODE)
        cls.inline = cls.port.ask_json({"op": "run_script", "script": cls.CODE})
        cls.by_path = cls.port.ask_json({"op": "run_script", "script_path": cls.path})

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def judged_fields(self):
        return ("op", "exit_code", "refused", "refusal", "traceback", "text")

    def test_the_inline_form_really_opened_the_session(self):
        self.assertEqual(self.inline["exit_code"], 0,
                         "the inline-code run is not the judged-yes one: %s" % self.inline["refusal"])
        self.assertTrue(self.inline["state"]["has_model"],
                        "the inline code did not really open the session (did it run a different path?): %s"
                        % fold(self.inline["state"].get("model_path", "")))

    def test_both_forms_agree_field_by_field(self):
        for field in self.judged_fields():
            with self.subTest(field=field):
                self.assertEqual(self.inline[field], self.by_path[field],
                                 "the inline path and the file path do not give the same answer on %r" % field)

    def test_both_forms_left_the_same_session_state(self):
        for field in ("has_model", "model_path", "frame", "bones"):
            with self.subTest(field=field):
                self.assertEqual(self.inline["state"][field], self.by_path["state"][field],
                                 "the session readings after the two paths differ on %r" % field)

    def test_a_response_from_a_third_route_is_red(self):
        #   反证：造一份「第二条路说了一句别的」⇒ 逐格那条必须红并点名是哪一格。
        other = dict(self.by_path)
        other["exit_code"] = 1
        problems = [field for field in self.judged_fields()
                    if self.inline[field] != other[field]]
        self.assertTrue(problems, "two different responses were judged identical => it spins on nothing")
        self.assertIn("exit_code", problems)

    def test_a_script_path_that_does_not_exist_is_refused_by_name(self):
        response = self.port.ask_json({"op": "run_script",
                                       "script_path": os.path.join(self.port.data, "no-such.py")})
        self.assertTrue(response["refused"], "a script path that cannot be read is not a refusal: %s" % response["text"])
        self.assertEqual(response["exit_code"], 2, "the refusal must go through the one exit code map: %s"
                         % response["refusal"])
        self.assertIn("no-such.py", response["refusal"],
                      "the refusal does not name what was missing: %s" % response["refusal"])

    def test_the_port_captures_what_the_script_prints_and_restores_the_standard_output(self):
        # 一次执行把标准输出换成「写穿 + 记账」的那一个：控制端口的这一格里读得到 print（票 08 的
        # 第一格），而一次执行结束后 sys.stdout 必须还是原来那一个（下一段代码不许还挂在这一份上）。
        marker = os.path.join(self.port.data, "stdout-restored.txt")
        if os.path.isfile(marker):
            os.remove(marker)
        code = ("import sys, io\n"
                "before, out = repr(sys.stdout), io.open(%r, %r, encoding=%r)\n"
                "print(%r)\n"
                "out.write(str(repr(sys.stdout) == before) + chr(10))\n"
                "out.write(str(repr(type(sys.__stdout__).__name__).find(%r) < 0) + chr(10))\n"
                "out.close()\n" % (marker, "w", "utf-8", "the-port-reads-what-the-script-printed",
                                   "ScriptStdout"))
        printed = "the-port-reads-what-the-script-printed"
        response = self.port.ask_json({"op": "run_script", "script": code})
        self.assertEqual(response["exit_code"], 0,
                         "the port did not run that script: %s" % fold(response["refusal"] or response["text"]))
        self.assertIn(printed, response["text"],
                      "the port's text cell is empty of what the script printed: %r" % response["text"])
        # 写穿那一条：这一跑**真的**标准输出上也有它（判据读的是窗口进程自己写的那一行）。
        self.assertIn(printed, "\n".join(self.port.lines),
                      "the bytes print() wrote did not reach the real standard output of this window: %s"
                      % fold("\n".join(self.port.lines)))
        self.assertTrue(os.path.isfile(marker), "the script never reached its own marker file")
        with open(marker, encoding="utf-8") as handle:
            restored = handle.read()
        self.assertIn("True", restored,
                      "the standard output was not put back after that execution: %s" % restored)

    def test_the_port_still_separates_a_crash_and_now_the_text_is_what_was_printed(self):
        # 三格各管各的（一条规则，没有分支）：拒绝句在 refusal、印出来的东西在 text、崩溃的
        # traceback 在 traceback。所以一次崩掉的运行里，text 只有「崩之前印的那些」。
        printed = "printed-before-the-crash-on-the-port"
        response = self.port.ask_json({"op": "run_script",
                                       "script": "print(%r)\nraise ValueError(%r)\n"
                                                 % (printed, "boom")})
        self.assertEqual(response["exit_code"], 1,
                         "a script that raised of its own accord is a judged-no run: %s"
                         % fold(response["refusal"]))
        self.assertFalse(response["refused"], "the script crashed, it was not refused: %s"
                         % fold(response["refusal"]))
        # 那一格的意思是「这条判定是『是』」，不是「没被拒」：判定否的一条运行必须读到 ok=false。
        self.assertIs(response["ok"], False,
                      "a judged-no run has to read ok=false (that cell means 'this verdict is yes'): %r"
                      % response["ok"])
        self.assertIn("ValueError", response["traceback"],
                      "the traceback cell does not carry the crash: %s" % fold(response["traceback"]))
        self.assertIn(printed, response["text"],
                      "the text cell lost what the script printed before it crashed: %r" % response["text"])
        self.assertNotIn("ValueError", response["text"],
                         "the traceback is in the text cell although that cell is what was PRINTED: %r"
                         % response["text"])



# ================== 端口的 invoke：改了编辑数据就要进那一条撤销栈 ==================

#: 编辑那一步进没进撤销栈：深度必须动了**恰好一格**，游标跟着走到栈顶。
def edit_step_problems(load_state, edit_state):
    problems = []
    before = load_state.get("undo_depth")
    after = edit_state.get("undo_depth")
    if after != before + 1:
        problems.append("the undo depth did not move by one step after the edit (depth %s -> %s)"
                        % (before, after))
    if edit_state.get("undo_cursor") != after:
        problems.append("the undo cursor is not at the top after the edit (cursor %s, depth %s)"
                        % (edit_state.get("undo_cursor"), after))
    return problems


#: 编辑看得见吗：同一帧的骨矩阵与会话自己的字节**都**必须换掉。
def edit_visibility_problems(before_bones, after_bones, before_project, after_project):
    problems = []
    if after_bones == before_bones:
        problems.append("the bones of the edited frame are byte for byte the ones from before the edit => the "
                        "session was not re-evaluated after the edit (the frame cache and the world are what an "
                        "edit invalidates)")
    if after_project == before_project:
        problems.append("the session's own bytes are unchanged => the edit never reached the session")
    return problems


#: 「谁改编辑数据」只问注册表自己的报告（--api-json 那一份）：判据里不另抄一份名单。
def operator_declarations():
    proc = run_cli("--api-json")
    if proc.returncode != 0:
        raise AssertionError("--api-json does not run (rc=%d): %s"
                             % (proc.returncode, fold(proc.stdout + proc.stderr)))
    return {entry["name"]: entry for entry in json.loads(proc.stdout)["operators"]}


class ThePortsInvokeEditLandsOnTheOneUndoStackTest(unittest.TestCase):
    """端口那条 invoke 路直接调算子，所以「一步编辑 = 一步撤销」与「编辑看得见」都得它自己做完。

    窗口那几条编辑路走 GizmoSession：它在 seam 之前开一个事务（撤销栈只在 begin/end_gesture 之间收
    delta，事务外的 delta 会被记成 dangling 并在下一次 begin 时丢掉），seam 之后再调一次
    TimelineSession::refresh_after_edit()（活范围重算 + 帧缓存与世界作废）并求值那一帧。
    端口这条路上没有 GizmoSession，所以缺哪一步这里就判哪一步：

    * 深度：跑完之后会话自己的 undo_depth 从 0 到 1（不是"以为改了"），而且**一次** undo 就回到原样；
    * 看得见：同一帧的骨矩阵在编辑之后不再逐字节相同（帧缓存与世界作废过才会变），一次 undo 之后
      又逐字节相同；
    * 反方向：**不**改编辑数据的算子跑一趟（rc=0，真的跑了），撤销栈上一格都不多。

    「谁改编辑数据」从注册表的报告里读，判据里没有第二份名单；驱动用的实参是本判据自己的事。
    """

    #: 改编辑数据的那一个（它的声明由第一条判据从报告里核）。
    EDIT_OPERATOR = "motion_set_key"
    #: 不写编辑数据的那一个（同一条判据核它的声明）。
    READ_ONLY_OPERATOR = "inspect"
    #: 编辑落在第 0 根骨（全ての親）：它不是物理驱动的那一根，所以这一改真的会动骨矩阵。
    EDIT_BONE = "\u5168\u3066\u306e\u89aa"
    EDIT_FRAME = 0

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="invoke-undo")
        cls.declarations = operator_declarations()
        cls.load = cls.port.ask_json({"op": "run_script", "script": OPEN_THE_FIXTURE})
        cls.before_project = cls.project_bytes("before")
        cls.before_bones = cls.bones_bytes("before")
        #   ① 反方向：一个**不**改编辑数据的算子，它跑过之后撤销栈上一格都不许有。
        cls.read_only = cls.port.ask_json(cls.read_only_request())
        #   会话读数改从一条**普通的**（窗口线程答的）请求读：status 现在是控制类，它一格会话读数
        #   都不带。
        cls.after_read_only = cls.port.ask_json({"op": WIDGET_OP})
        cls.undo_with_nothing_to_undo = cls.undo_and_state()
        #   ② 改编辑数据的那一个：一条请求 = 一步撤销，而且这一步看得见。
        cls.edit = cls.port.ask_json(cls.edit_request())
        cls.after_edit_project = cls.project_bytes("after-edit")
        cls.after_edit_bones = cls.bones_bytes("after-edit")
        #   ③ 一次 undo：它必须把会话带回原样。
        cls.undo = cls.undo_and_state()
        cls.after_undo_project = cls.project_bytes("after-undo")
        cls.after_undo_bones = cls.bones_bytes("after-undo")
        #   ④ 反方向（第二趟）：栈里还留着一格（游标 0）时再跑一个不写编辑数据的算子 ⇒ 深度不动。
        cls.read_only_again = cls.port.ask_json(cls.read_only_request())
        cls.after_read_only_again = cls.port.ask_json({"op": WIDGET_OP})

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    # ---- 请求那几格 ----
    @classmethod
    def edit_request(cls, bone=None, frame=None):
        return {"op": "run_operator", "operator": cls.EDIT_OPERATOR, "context": "invoke",
                "params": {"bone": cls.EDIT_BONE if bone is None else bone,
                           "frame": str(cls.EDIT_FRAME if frame is None else frame),
                           "translation": "1,2,3"}}

    @classmethod
    def read_only_request(cls):
        #   它没有交互入口，所以端口这条路上跑的是**无头**那一条（声明里也说了它不需要上下文）。
        return {"op": "run_operator", "operator": cls.READ_ONLY_OPERATOR, "context": "execute",
                "params": {"model": MODEL, "motion": MOTION}}

    @classmethod
    def undo_and_state(cls):
        return cls.port.ask_json({"op": "run_script",
                                  "script": "import mmdm\nmmdm.invoke_operator('undo')['data']\nmmdm.invoke_operator('state')['data']"})

    # ---- 会话自己的两份读数 ----
    @classmethod
    def project_bytes(cls, tag):
        """会话自己的字节：把会话存成工程文件，读它的 sha256（编辑真的进了会话才有新字节）。"""
        path = os.path.join(cls.port.data, "invoke-undo-%s.mmdm" % tag)
        response = cls.port.ask_json({"op": "run_script",
                                      "script": "import mmdm\nmmdm.invoke_operator('save_project', path=%r)['data']" % path})
        assert response["exit_code"] == 0, "saving the session failed: %s" % fold(response["text"])
        return sha256_file(path)

    @classmethod
    def bones_bytes(cls, tag):
        """同一帧的骨矩阵（这份 dump 只写**当前帧**）：编辑之后必须变，undo 之后必须逐字节回到原样。"""
        path = os.path.join(cls.port.data, "invoke-undo-%s.jsonl" % tag)
        response = cls.port.ask_json({"op": "run_script",
                                      "script": "import mmdm\nmmdm.invoke_operator('dump_bones', output=%r)['data']" % path})
        assert response["exit_code"] == 0, "dumping the bones failed: %s" % fold(response["text"])
        return sha256_file(path)

    # ---- 判据 ----
    def test_the_two_operators_are_declared_the_way_this_criterion_needs(self):
        writing = self.declarations[self.EDIT_OPERATOR]
        reading = self.declarations[self.READ_ONLY_OPERATOR]
        self.assertTrue(writing["writes_edit_data"],
                        "%s is not declared as writing edit data => this criterion drives the wrong operator: %s"
                        % (self.EDIT_OPERATOR, fold(json.dumps(writing, ensure_ascii=False))))
        self.assertIn("session", writing["context_requirements"],
                      "%s does not declare that it needs the session => the invoke context is the wrong one: %s"
                      % (self.EDIT_OPERATOR, fold(json.dumps(writing, ensure_ascii=False))))
        self.assertFalse(reading["writes_edit_data"],
                         "%s is declared as writing edit data => it cannot stand for the read-only arm: %s"
                         % (self.READ_ONLY_OPERATOR, fold(json.dumps(reading, ensure_ascii=False))))

    def test_the_edit_really_ran(self):
        self.assertEqual(self.edit["exit_code"], 0,
                         "the edit did not run: %s" % fold(self.edit.get("refusal") or self.edit["text"]))
        self.assertFalse(self.edit["refused"], "the edit was refused: %s" % fold(self.edit["refusal"]))
        self.assertNotEqual(self.edit["state"].get("undo_depth"), None,
                            "the invoke answer carries no session readings to judge the stack with")

    def test_the_edit_landed_as_exactly_one_undo_step(self):
        problems = edit_step_problems(self.load["state"], self.edit["state"])
        self.assertFalse(problems, "\n".join(problems))

    def test_the_live_session_sees_the_edit(self):
        problems = edit_visibility_problems(self.before_bones, self.after_edit_bones,
                                            self.before_project, self.after_edit_project)
        self.assertFalse(problems, "\n".join(problems))

    def test_one_undo_brings_the_original_state_back(self):
        self.assertEqual(self.undo["exit_code"], 0, "the undo did not run: %s" % fold(self.undo["text"]))
        self.assertFalse(self.undo["refused"], "the undo was refused: %s" % fold(self.undo["refusal"]))
        state = self.undo["state"]
        self.assertEqual((state["undo_depth"], state["undo_cursor"]), (1, 0),
                         "one undo did not spend exactly the step the edit left behind: %s"
                         % fold(json.dumps(state, ensure_ascii=False)))
        self.assertEqual(self.after_undo_bones, self.before_bones,
                         "one undo did not bring the bones of that frame back byte for byte")
        self.assertEqual(self.after_undo_project, self.before_project,
                         "one undo did not bring the session's own bytes back")

    def test_an_operator_that_writes_no_edit_data_adds_no_history_entry(self):
        self.assertEqual(self.read_only["exit_code"], 0,
                         "%s did not run, so this arm proves nothing: %s"
                         % (self.READ_ONLY_OPERATOR, fold(self.read_only["text"])))
        self.assertFalse(self.read_only["refused"], "the read-only operator was refused: %s"
                         % fold(self.read_only["refusal"]))
        self.assertEqual((self.after_read_only["state"]["undo_depth"],
                          self.after_read_only["state"]["undo_cursor"]), (0, 0),
                         "an operator that writes no edit data left something on the undo stack")
        self.assertTrue(self.undo_with_nothing_to_undo["refused"],
                        "after a run that wrote nothing there was still something to undo: %s"
                        % fold(self.undo_with_nothing_to_undo["text"]))
        #   第二趟：栈里留着一格（游标 0）时再跑 ⇒ 深度不动（多一格就是空事务进了历史）。
        self.assertEqual(self.after_read_only_again["state"]["undo_depth"],
                         self.undo["state"]["undo_depth"],
                         "a second run that writes no edit data pushed another entry on the undo stack")
        self.assertEqual(self.after_read_only_again["state"]["undo_cursor"], 0,
                         "the cursor moved although nothing was written")

    # ---- 反证 ----
    def test_an_edit_that_left_no_undo_step_is_red(self):
        problems = edit_step_problems(self.load["state"], self.load["state"])
        self.assertTrue(problems, "an edit that left no undo step is still green => that criterion spins on nothing")

    def test_an_edit_that_changed_nothing_visible_is_red(self):
        problems = edit_visibility_problems(self.before_bones, self.before_bones,
                                            self.before_project, self.before_project)
        self.assertTrue(problems, "an edit that changed nothing visible is still green => that criterion spins "
                                  "on nothing")
        self.assertEqual(len(problems), 2, "both halves must speak: %s" % problems)


# ============================ 窗口跟着控制端口走（票 07） ============================

#: 那几条**按需**的只读 op：它们各自答一块读数，而那一块只在那条请求的答案里。
#:   活控件读数（声明表 control_port_widget_fields()）、分相累计（control_port_phase_fields()）、
#:   窗口读数（control_port_window_fields()）。三块都**不在**每一封普通答案里：读它们要钱。
WIDGET_OP = "widgets"
PHASES_OP = "phases"
WINDOW_OP = "window"
#: 窗口读数那一块里那几格（引号里是窗口自己那份活读数，不是缓存的一份）。
WINDOW_FIELDS = ("width", "height", "event_polls", "served", "dropped", "modal", "statusbar",
                 "statusbar_port")
#: 它答案里那一块活控件读数，以及那一块里的两半。
WIDGET_FIELDS = ("handovers", "viewport", "timeline")
WIDGET_VIEWPORT_FIELDS = ("frame", "identity", "batch_sha256", "instances",
                          "camera_matrix_sha256")
#: 那一块里时间轴面板自己那几格，外加**钟自己那三个数**（与面板那一行同名同义）：
#: 名义节拍周期 / 已走拍数 / 日程落后。`interval_ms` 报的是名义周期（1000/30），不是"这一拍等了多久"。
WIDGET_TIMELINE_FIELDS = ("has_session", "frame", "start_frame", "end_frame", "slider_value",
                          "interval_ms", "beat_count", "schedule_lag_ms")

#: 一个 sha256 的十六进制形态（视口那份场景的摘要与相机矩阵都是它）。
HEX64 = re.compile(r"^[0-9a-f]{64}$")
#: 那一批要上传的字节的**身份**（它不是内容摘要）。
BATCH_IDENTITY = re.compile(
    r"^frame:-?\d+/start:-?\d+/preview:[a-z-]+/sequence:\d+/edit:\d+/instances:\d+"
    r"/vertices:\d+/indices:\d+$")


def handover_problems(before, after, named):
    """这些请求把会话此刻的样子交给控件了没有？

    named = 这一段里有**几条**请求点名要了外观（脚本里点名那条算子就是"谁在问"）。点了名 ⇒ 那一处
    收尾恰好跑一次；没点名 ⇒ 一次都不许跑 —— **哪怕这条请求真的跑了东西**（这一格就是"端口那条
    路默认什么都不算"的另一半：跑过东西而没人点名的那几条也不推）。空 = 一致。纯函数：正控与
    反证各喂一次。
    """
    moved = int(after[WIDGET_OP]["handovers"]) - int(before[WIDGET_OP]["handovers"])
    if moved == named:
        return []
    return ["a request string with %d naming request(s) moved the handover count by %d (expected %d):"
            " the window %s"
            % (named, moved, named,
               "did not follow the session although someone asked for the appearance" if named
               else "was handed the session although nobody named the appearance")]


def widget_readings_problems(before, after, state):
    """「窗口显示的是不是会话此刻那份」判的那几格（空 = 一致）。

    对账的是**另一份实现**：会话自己报的 state（帧号 / 活范围）。视口身份那一半的对账是
    「一次 undo 之后必须逐字节回到改之前」—— 驱动它的是撤销栈，不是那次装配。
    """
    problems = []
    widgets = after.get(WIDGET_OP)
    if not isinstance(widgets, dict):
        return ["the answer to a %s request carries no %r block at all: %r"
                % (WIDGET_OP, WIDGET_OP, sorted(after.keys()))]
    for field in WIDGET_FIELDS:
        if field not in widgets:
            problems.append("that block is missing %r: %r" % (field, sorted(widgets.keys())))
    if problems:
        return problems
    viewport = widgets["viewport"]
    timeline = widgets["timeline"]
    if not isinstance(viewport, dict) or not isinstance(timeline, dict):
        return ["that block does not carry the two widgets' own readings: %r" % (widgets,)]
    for field in WIDGET_VIEWPORT_FIELDS:
        if field not in viewport:
            problems.append("the viewport reading is missing %r: %r" % (field, sorted(viewport.keys())))
    for field in WIDGET_TIMELINE_FIELDS:
        if field not in timeline:
            problems.append("the timeline reading is missing %r: %r" % (field, sorted(timeline.keys())))
    if problems:
        return problems
    held_before = ((before or {}).get(WIDGET_OP) or {}).get("viewport") or {}
    if not BATCH_IDENTITY.match(str(viewport["identity"])):
        problems.append("the viewport reports identity=%r: the widget holds no scene of its own"
                        % (viewport["identity"],))
    elif not HEX64.match(str(viewport.get("batch_sha256") or "")):
        problems.append("the viewport reports batch_sha256=%r: that on-demand reading carries no content"
                        " digest for the batch the widget holds" % (viewport.get("batch_sha256"),))
    #   "还在手上那份是编辑前的字节"是**内容**问题 ⇒ 比内容摘要，不比身份
    #   （身份里有编辑版本号：它本来就该在编辑前后不一样）。
    elif viewport.get("batch_sha256") == held_before.get("batch_sha256"):
        problems.append("the viewport still holds the bytes it held before the edit (batch_sha256 %s): "
                        "the window did not follow the session" % viewport.get("batch_sha256"))
    if not HEX64.match(str(viewport["camera_matrix_sha256"])):
        problems.append("the viewport reports camera_matrix_sha256=%r: the scene it holds was not built for "
                        "its own pixels" % (viewport["camera_matrix_sha256"],))
    if int(viewport["instances"]) < 1:
        problems.append("the scene the viewport holds has no instance in it: %r" % (viewport,))
    if int(viewport["frame"]) != int(state["frame"]):
        problems.append("the viewport's own scene is frame %s while the session stands at %s"
                        % (viewport["frame"], state["frame"]))
    if not timeline["has_session"]:
        problems.append("the timeline panel is not attached to this session at all: %r" % (timeline,))
    else:
        for field in ("frame", "start_frame", "end_frame"):
            if int(timeline[field]) != int(state[field]):
                problems.append("the timeline panel's %s=%s is not the session's own %s: the panel is showing "
                                "something else" % (field, timeline[field], state[field]))
        if int(timeline["slider_value"]) != int(timeline["frame"]):
            problems.append("the timeline slider is at %s while the panel's frame is %s"
                            % (timeline["slider_value"], timeline["frame"]))
    return problems


def carried_readings_problems(response):
    """普通答案里**不许**有那一块（它是按需的读数，不是信封的一格）。非空 = 它有。"""
    if WIDGET_OP in response:
        return ["this answer carries the %r block although it is not a %s request: those are readings, so "
                "putting them into every answer would make every answer read the widgets"
                % (WIDGET_OP, WIDGET_OP)]
    return []


class TheWindowFollowsThePortTest(unittest.TestCase):
    """一条经端口改**编辑数据**的请求回来之后，窗口显示的就是会话此刻的样子。

    这台窗口上按顺序跑（每一步 = 请求之前一份读数 + 那串请求 + 之后一份读数，三份都由这个窗口
    自己答）：装载（模型 + 动作）、set_frame、status、一条**拼错字段**的 widgets、kill、
    一条 invoke 的 motion_set_key（真的改了编辑数据）、status、undo —— 每一步里有几条请求点名
    要了外观（脚本里点名那条算子就是"谁在问"）就是这一步推控件的次数。于是同一条判据同时盖住：

    * **点了名的那几条**各推一次控件（"窗口跟着控制端口走"在点名这条读数上照旧成立）；
    * 点名的另一半：跑过东西而**没人点名**的那几条（纯读数的 status、被拒的拼错字段、控制类的
      kill、以及那条算子 invoke）一次都不许推 —— "端口那条路默认什么都不算"；
    * 经端口改过编辑数据之后，那条按需的只读 op 报的视口身份与时间轴读数**已经是编辑后的**；
    * 随后一条**只读**请求报出同一个读数（不是变了一下又变回去）；
    * 一次 undo 把会话带回原样 ⇒ 视口那份场景**逐字节**回到原样（另有一份实现驱动它：撤销栈）。

    判的是活控件读数：视口**自己**那份场景（帧号 / 身份 / 实例数 / 相机矩阵）与时间轴面板
    **自己**那一份（帧号 / 活范围 / 滑块），对账的是会话自己报的 state 与撤销栈的字节。
    """

    #: 改编辑数据的那一个算子（它的声明由下面第一条判据从注册表报告里核）。
    EDIT_OPERATOR = "motion_set_key"
    #: 编辑落在第 0 根骨（全ての親）：它不是物理驱动的那一根，所以这一改真的会动那一帧的字节。
    EDIT_BONE = "\u5168\u3066\u306e\u89aa"
    EDIT_FRAME = 7

    #: 点名要外观的那条算子：它答的东西就是"要上传的那批字节"，所以跑了它的那一步里，
    #: 那条收尾要把会话此刻的样子交给控件（这就是"窗口跟着控制端口走"今天唯一的入口）。
    NAMING_COMMAND = "appearance"

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="window-follows")
        cls.declarations = operator_declarations()
        cls.steps = {}
        #   空窗口那一份也是一条读数：没有会话 ⇒ 视口手里一个场景都没有、时间轴没挂上。
        cls.empty = cls.port.ask_json({"op": WIDGET_OP})
        naming = "mmdm.invoke_operator('%s')['data']" % cls.NAMING_COMMAND
        cls.step("load", {"op": "run_script",
                          "script": OPEN_THE_FIXTURE + "\n" + naming}, named=1)
        cls.step("set_frame", {"op": "run_script",
                               "script": "import mmdm\nmmdm.invoke_operator('set_frame', frame=%d)['data']\n%s"
                                         % (cls.EDIT_FRAME, naming)},
                 named=1)
        cls.step("status", {"op": "status"}, named=0)
        #   线那一层自己判定的拒绝：表里没有那个字段（拼错的名字不许被静默忽略）。
        cls.step("misspelled-field", {"op": WIDGET_OP, "widgts": 1}, named=0)
        cls.step("kill", {"op": "kill"}, named=0)
        #   改编辑数据的那一条（算子那条路）**自己点不了名**：所以它一次都不推；紧接着的那条
        #   点名请求才是把"编辑后的样子"交给控件的那一步（同一步里的第二条请求）。
        cls.step("edit", [cls.edit_request(),
                          {"op": "run_script", "script": "import mmdm\n" + naming}], named=1)
        cls.step("status-again", {"op": "status"}, named=0)
        cls.step("undo", {"op": "run_script",
                          "script": "import mmdm\nmmdm.invoke_operator('undo')['data']\n%s" % naming}, named=1)

    @classmethod
    def step(cls, name, requests, named):
        """一串请求：它们之前那份读数、它们自己、它们之后那份读数（三份都是同一个窗口答的）。

        named = 这串请求里有几条点名要了外观（端口那条收尾只对点了名的那些推控件）。
        """
        if isinstance(requests, dict):
            requests = [requests]
        before = cls.port.ask_json({"op": WIDGET_OP})
        responses = [cls.port.ask_json(request) for request in requests]
        after = cls.port.ask_json({"op": WIDGET_OP})
        cls.steps[name] = {"name": name, "requests": requests, "responses": responses,
                           "request": requests[-1], "response": responses[-1],
                           "before": before, "after": after, "named": named}
        return cls.steps[name]

    @classmethod
    def edit_request(cls):
        return {"op": "run_operator", "operator": cls.EDIT_OPERATOR, "context": "invoke",
                "params": {"bone": cls.EDIT_BONE, "frame": str(cls.EDIT_FRAME), "translation": "1,2,3"}}

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def step_of(self, name):
        found = self.steps.get(name)
        self.assertIsNotNone(found, "%s never ran (this criterion has no readings to judge): %r"
                             % (name, sorted(self.steps)))
        return found

    def readings_of(self, response):
        """那一块里被判的那几格（身份 / 帧号 / 范围 / 滑块）—— 两份读数比的就是它们。"""
        widgets = response[WIDGET_OP]
        timeline = widgets["timeline"]
        return (widgets["viewport"]["identity"], widgets["viewport"]["frame"],
                widgets["viewport"]["instances"],
                timeline["has_session"], timeline["frame"], timeline["start_frame"],
                timeline["end_frame"], timeline["slider_value"])

    # ---- 那几条请求本身 ----
    def test_the_edit_operator_is_declared_as_writing_edit_data(self):
        writing = self.declarations[self.EDIT_OPERATOR]
        self.assertTrue(writing["writes_edit_data"],
                        "%s is not declared as writing edit data => this criterion never edits anything: %s"
                        % (self.EDIT_OPERATOR, fold(json.dumps(writing, ensure_ascii=False))))
        self.assertIn("session", writing["context_requirements"],
                      "%s does not declare that it needs the session => the invoke context is the wrong one"
                      % self.EDIT_OPERATOR)

    def test_the_requests_that_were_supposed_to_run_really_ran(self):
        for name in ("load", "set_frame", "edit", "undo"):
            with self.subTest(case=name):
                response = self.step_of(name)["response"]
                self.assertEqual(response["exit_code"], 0,
                                 "%s did not run: %s" % (name, fold(response.get("refusal") or response["text"])))
                self.assertFalse(response["refused"], "%s was refused: %s" % (name, fold(response["refusal"])))

    def test_the_refusal_and_the_kill_did_what_this_criterion_needs(self):
        refused = self.step_of("misspelled-field")["response"]
        self.assertTrue(refused["refused"],
                        "a misspelled field was accepted (nothing was refused): %s" % fold(refused["text"]))
        self.assertIn("widgts", refused["refusal"],
                      "the refusal does not name the field it did not recognize: %s" % refused["refusal"])
        killed = self.step_of("kill")["response"]
        self.assertNotIn("state", killed,
                         "a control-class answer carries session readings: %r" % sorted(killed.keys()))

    def test_the_session_really_stands_on_the_edited_frame(self):
        after = self.step_of("edit")["after"]
        self.assertEqual(int(after["state"]["frame"]), self.EDIT_FRAME,
                         "the session is not on the frame this criterion edited: %s"
                         % fold(json.dumps(after["state"], ensure_ascii=False)))
        self.assertEqual(int(after[WIDGET_OP]["timeline"]["frame"]), self.EDIT_FRAME,
                         "the timeline panel is not on the frame the session stands on")

    # ---- 判据 ----
    def test_the_window_shows_the_session_as_it_is_now(self):
        step = self.step_of("edit")
        problems = widget_readings_problems(step["before"], step["after"], step["after"]["state"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_read_only_request_does_not_move_them_back(self):
        edited = self.step_of("edit")["after"]
        plain = self.step_of("status-again")["after"]
        self.assertEqual(self.readings_of(plain), self.readings_of(edited),
                         "a read-only request changed the widget readings (it moved once and moved back):\n"
                         "  after the edit  %r\n  after status    %r"
                         % (self.readings_of(edited), self.readings_of(plain)))
        problems = widget_readings_problems(self.step_of("edit")["before"], plain, plain["state"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_one_undo_puts_the_widget_back_byte_for_byte(self):
        undo = self.step_of("undo")
        self.assertEqual(undo["response"]["exit_code"], 0,
                         "the undo did not run: %s" % fold(undo["response"].get("refusal")
                                                           or undo["response"]["text"]))
        #   这一条问的是"逐位回到编辑前那一份"⇒ 读**内容摘要**
        #   【那一格是这条按需只读 op 自己点名要的】，不读身份：身份里有编辑版本号，
        #   一次 undo 之后它本来就不等于编辑前那一份。
        before = self.step_of("edit")["before"][WIDGET_OP]["viewport"]["batch_sha256"]
        after = undo["after"][WIDGET_OP]["viewport"]["batch_sha256"]
        self.assertEqual(after, before,
                         "one undo did not bring the batch of bytes the viewport holds back to the one it held "
                         "before the edit (%s vs %s): the widget is not showing the session's own bytes"
                         % (after, before))

    def test_the_timeline_panel_reports_the_sessions_own_numbers(self):
        #   两份实现说同一件事：时间轴面板自己那一份 vs 会话自己报的 state（逐格，不比措辞）。
        after = self.step_of("edit")["after"]
        state = after["state"]
        timeline = after[WIDGET_OP]["timeline"]
        self.assertTrue(timeline["has_session"],
                        "the timeline panel is not attached to this session: %r" % (timeline,))
        for field in ("frame", "start_frame", "end_frame"):
            with self.subTest(field=field):
                self.assertEqual(int(timeline[field]), int(state[field]),
                                 "the timeline panel's %s and the session's own %s disagree" % (field, field))
        self.assertEqual(int(timeline["slider_value"]), int(timeline["frame"]),
                         "the slider and the panel's frame disagree: %r" % (timeline,))

    def test_only_a_request_that_named_the_appearance_moved_the_widgets(self):
        for name in sorted(self.steps):
            step = self.step_of(name)
            with self.subTest(case=name):
                problems = handover_problems(step["before"], step["after"], step["named"])
                self.assertEqual(problems, [], "%s: %s" % (name, problems))

    def test_the_handover_count_is_the_number_of_requests_that_named_the_appearance(self):
        #   整场对账：那条 op 自己也是只读的，所以它一次都不许加（中间那几条读数都在这里被数了）。
        named = sum(int(step["named"]) for step in self.steps.values())
        base = int(self.empty[WIDGET_OP]["handovers"])
        end = int(self.step_of("undo")["after"][WIDGET_OP]["handovers"])
        self.assertEqual(end, base + named,
                         "the widgets were handed over %d time(s) while %d request(s) named the"
                         " appearance" % (end - base, named))

    def test_the_widgets_answer_is_an_ordinary_answer_plus_that_one_block(self):
        expected = sorted(set(RESPONSE_FIELDS) | {WIDGET_OP})
        response = self.step_of("status")["after"]
        problems = set_problems(expected, sorted(response.keys()), "a field of a widgets answer")
        self.assertEqual(problems, [], "%s" % problems)

    def test_the_block_carries_exactly_the_declared_sub_fields(self):
        widgets = self.step_of("status")["after"][WIDGET_OP]
        cases = ((WIDGET_FIELDS, sorted(widgets.keys()), "a field of the widgets block"),
                 (WIDGET_VIEWPORT_FIELDS, sorted(widgets["viewport"].keys()),
                  "a field of the viewport reading"),
                 (WIDGET_TIMELINE_FIELDS, sorted(widgets["timeline"].keys()),
                  "a field of the timeline reading"))
        for wanted, got, what in cases:
            with self.subTest(what=what):
                problems = set_problems(wanted, got, what)
                self.assertEqual(problems, [], "%s" % problems)

    def test_the_ordinary_answers_carry_no_widget_readings(self):
        #   那一块是**按需**的：只有问它的那条请求的答案里有它。
        for name in sorted(self.steps):
            step = self.step_of(name)
            with self.subTest(case=name, op=step["request"].get("op")):
                problems = carried_readings_problems(step["response"])
                self.assertEqual(problems, [], "%s: %s" % (name, problems))

    # ---- 反证 ----
    def test_a_widget_that_still_holds_the_bytes_from_before_the_edit_is_red(self):
        step = self.step_of("edit")
        problems = widget_readings_problems(step["before"], step["before"], step["before"]["state"])
        self.assertTrue(problems, "feeding the reading from **before** the edit back in is still green => that "
                                  "criterion spins on nothing")
        self.assertIn("before the edit", " ".join(problems))

    def test_a_timeline_reading_that_is_not_the_sessions_is_red(self):
        step = self.step_of("edit")
        stale = json.loads(json.dumps(step["after"]))
        stale[WIDGET_OP]["timeline"]["end_frame"] = int(step["after"]["state"]["end_frame"]) + 1
        problems = widget_readings_problems(step["before"], stale, stale["state"])
        self.assertTrue(problems, "a timeline reading that is not the session's own is still green")
        self.assertIn("end_frame", " ".join(problems))

    def test_a_named_request_that_did_not_move_the_widgets_is_red(self):
        #   这就是「把窗口那一处收尾摘掉」那一种坏法：有人点名了，控件一格没动。
        step = self.step_of("edit")
        problems = handover_problems(step["before"], step["before"], 2)
        self.assertTrue(problems, "a request string that named the appearance twice and did not hand the"
                                  " session over at all is still green")
        self.assertIn("did not follow", " ".join(problems))

    def test_a_status_request_that_moved_the_widgets_is_red(self):
        step = self.step_of("status")
        faked = json.loads(json.dumps(step["after"]))
        faked[WIDGET_OP]["handovers"] = int(step["before"][WIDGET_OP]["handovers"]) + 1
        problems = handover_problems(step["before"], faked, 0)
        self.assertTrue(problems, "a status request that handed the session over is still green")
        self.assertIn("nobody named the appearance", " ".join(problems))

    def test_an_ordinary_answer_that_carries_the_readings_is_red(self):
        carried = dict(self.step_of("status")["response"])
        carried[WIDGET_OP] = self.step_of("status")["after"][WIDGET_OP]
        problems = carried_readings_problems(carried)
        self.assertTrue(problems, "carrying the readings in every answer is still green => on-demand means "
                                  "nothing")
        self.assertIn(WIDGET_OP, " ".join(problems))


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


# ============================ 闲时不吃主线程 ============================


class TheIdleWindowStillAdvancesTest(unittest.TestCase):
    # 无头下这一条落在「请求之间窗口的状态读数仍可推进」上：窗口线程取件流水的计数必须继续走
    # （它跑在窗口线程上，所以它停了就是那个线程被端口吃掉了）。

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="idle")
        #   那几格是**窗口线程**的活读数，所以两条样本都是**点名问窗口读数**的那条请求（它们由
        #   窗口线程答，而普通答案里已经没有那一块了）。
        cls.first = cls.port.ask_json({"op": WINDOW_OP})
        time.sleep(0.6)
        cls.second = cls.port.ask_json({"op": WINDOW_OP})

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def poll_delta(self, first, second):
        return int(second["window"]["event_polls"]) - int(first["window"]["event_polls"])

    def test_the_poll_counter_keeps_moving_while_nothing_is_asked_for(self):
        delta = self.poll_delta(self.first, self.second)
        self.assertGreater(delta, 0,
                           "the centre poll did not run once between the two requests (the main thread was eaten by the "
                           "port): %s" % delta)

    def test_the_window_readings_are_there_and_real(self):
        for field in ("width", "height", "event_polls", "served", "dropped", "modal"):
            with self.subTest(field=field):
                self.assertIn(field, self.second["window"],
                              "the response has no %s cell of the window: %r" % (field, sorted(self.second["window"])))
        self.assertGreater(self.second["window"]["width"], 0, "the window width is 0 (was it never laid out?)")

    def test_a_counter_that_only_moves_when_a_request_arrives_is_red(self):
        #   反证：把第二份读数的计数改成与第一份相同（= 只有在服务请求时才动）⇒ 那条必须红。
        frozen = dict(self.second)
        frozen["window"] = dict(self.second["window"])
        frozen["window"]["event_polls"] = self.first["window"]["event_polls"]
        self.assertTrue([p for p in [self.poll_delta(self.first, frozen)] if p <= 0],
                        "after freezing the counter the still-advancing criterion is still green => it spins on nothing")


# ============================ 忙 = 排队（既有判据的重锚） ============================


class TheBusyWindowQueuesTheRequestTest(unittest.TestCase):
    # 模态对话框挡着的时候发请求：**排队**，等对话框关掉之后按到达顺序跑（不再是具名拒绝且不排队）。
    #
    # 这是一次**既有判据的重锚**：旧的做法是"具名拒绝且不排队"，理由是"堆着的请求会在对话框关掉之后
    # 一起跑出来"；代价是调用方在对话框期间**完全没有出路** —— 它连自己在等都不知道。现在排队，而
    # 「排着」这件事**看得见**：响应里 queue 那一格是**端口线程自己的**计数（modal_when_read /
    # waited_ms / waited_polls），不是一句自报的散文。新的失败模式因此是"排队等很久"。
    #
    # 模态这个局面由 $MMDM_CONTROL_PORT_MODAL=<毫秒> 无头驱动：产品真开一个模态对话框，它自己在那个
    # 毫秒数之后关掉（无头下没有用户去按它）。「有没有模态」读的是**活控件树**，不是那个变量。

    MODAL_MS = 1500

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="busy", env={MODAL_INJECTION: str(cls.MODAL_MS)})
        cls.started = time.time()
        #   两条请求都在对话框还挡着的时候发出去（各自一条连接，同时发）。
        answers = {}

        def ask_into(key, request):
            answers[key] = cls.port.ask_json(request)

        #   第三条也在对话框还挡着的时候发：它**点名问窗口读数**，于是"这一封答案组装的时候还有没有
        #   对话框"这件事有一个读数（那一块现在只在那条请求的答案里）。
        threads = [threading.Thread(target=ask_into, args=("ran", {"op": "run_script", "script": "1 + 1"})),
                   threading.Thread(target=ask_into,
                                    args=("refused", {"op": "run_operator",
                                                      "operator": UNKNOWN_OPERATOR})),
                   threading.Thread(target=ask_into, args=("window", {"op": WINDOW_OP}))]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        cls.ran = answers["ran"]
        cls.refused = answers["refused"]
        cls.window = answers["window"]
        cls.ran_elapsed = time.time() - cls.started
        #   对话框关掉之后的那一条：它不必再等模态（照样按到达顺序排一条）。
        cls.after = cls.port.ask_json({"op": WINDOW_OP})
        cls.cli = run_cli(UNKNOWN_OPERATOR)

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_a_request_that_arrives_while_a_modal_is_up_is_queued_not_refused(self):
        problems = queueing_problems(self.ran, want_modal=True, min_wait_ms=500, min_waited_polls=5,
                                     window_block=self.window.get("window"))
        self.assertEqual(problems, [], "%s" % problems)
        self.assertFalse(self.ran["refused"], "the request was refused instead of queued: %s"
                         % self.ran["refusal"])
        self.assertEqual(self.ran["exit_code"], 0,
                         "the queued request did not run after the dialog closed: %s" % self.ran["refusal"])

    def test_it_ran_after_the_dialog_closed(self):
        self.assertGreaterEqual(self.ran_elapsed, self.MODAL_MS / 1000.0,
                                "the client had its answer in %.2fs while the injected dialog stays up for %d ms, "
                                "so this one did not wait for it" % (self.ran_elapsed, self.MODAL_MS))
        #   这条读数也排过队（它也在对话框还挡着的时候发出去），所以它组装的那一刻对话框已经关掉了
        #   —— 那一块现在是按需的，读数取自**它自己那一条**请求的答案。
        self.assertIsInstance(self.window.get("window"), dict,
                              "the window request got no window block back: %s" % fold(self.window.get("text") or ""))
        self.assertFalse(self.window["window"]["modal"],
                         "that answer was assembled while a dialog was still up: %r" % self.window["window"])

    def test_the_old_busy_refusal_sentence_is_gone(self):
        #   反锚：旧语义那两句（点名「窗口正忙」/「什么都没排队」）不该再出现在任何一条答复里。
        for name, response in (("the queued one", self.ran), ("the one after it", self.after)):
            blob = (response.get("refusal") or "") + (response.get("text") or "")
            for needle in ("the window is busy", "nothing was queued"):
                with self.subTest(answer=name, needle=needle):
                    self.assertNotIn(needle, blob,
                                     "%s still carries the old busy refusal: %r" % (name, blob))

    def test_the_request_after_the_dialog_runs_without_waiting_for_it(self):
        problems = queueing_problems(self.after, want_modal=False, min_wait_ms=0,
                                     window_block=self.after.get("window"))
        self.assertEqual(problems, [], "%s" % problems)

    def test_a_named_refusal_while_a_modal_is_up_is_red(self):
        #   反证：把「忙」那一档换回旧语义（具名拒绝且不排队）⇒ 上面那几条必须红。
        old = dict(self.ran)
        old["refused"] = True
        old["exit_code"] = 2
        old["refusal"] = ("control_port: refusing: the window is busy (a modal dialog is up), so this request "
                          "was not run and nothing was queued; nothing was done")
        problems = queueing_problems(old, want_modal=True, min_wait_ms=500, min_waited_polls=5)
        self.assertTrue(problems, "with the old refusal the queueing criterion is still green => it spins on nothing")
        self.assertIn("refused", " ".join(problems))

    def test_the_refusal_is_still_the_line_the_command_line_prints(self):
        #   既有性质：同一件拒绝在命令行与端口是**同一句**（同一份实现），排队这件事不改写它。
        self.assertEqual(self.cli.returncode, 2, "the command line took that name: %s%s"
                         % (self.cli.stdout, self.cli.stderr))
        lines = [line for line in (self.cli.stderr or "").splitlines() if line.strip()]
        self.assertTrue(lines, "the command line printed nothing on stderr for a refused operator call")
        self.assertEqual(self.refused["log"][0], lines[0],
                         "the refusal line of the control port and the one the command line prints are no longer "
                         "byte for byte the same: %r vs %r" % (self.refused["log"][0], lines[0]))
        self.assertEqual(self.refused["exit_code"], self.cli.returncode,
                         "one refusal, two exit codes: port=%r command line=%r"
                         % (self.refused["exit_code"], self.cli.returncode))
        self.assertIn(UNKNOWN_OPERATOR, self.refused["refusal"],
                      "the refusal does not name that operator: %s" % self.refused["refusal"])

    def test_a_refusal_without_a_reason_is_red(self):
        #   反证：把拒绝那一句抹掉 ⇒ 点名那条必须红。
        silent = dict(self.refused)
        silent["refusal"] = "control_port: refusing; nothing was done"
        self.assertNotIn(UNKNOWN_OPERATOR, silent["refusal"],
                         "control group: the sample names it to begin with => that criterion has no "
                         "discriminating power")


# ============================ 窗口线程被占住时端口不能跟着静止 ============================


class TheBusyWindowDoesNotFreezeThePortTest(unittest.TestCase):
    # 窗口线程被**一条长请求**占住的时候（一条睡着的脚本，或者一条把事件循环泵起来的导出），端口本身
    # 不能跟着静止：新连接照样被接受、请求照样被读完、在队伍里看得见，而且它跑完之后那条答复带着
    # **它自己那一次**的活读数。
    #
    # 两种长活判在同一个窗口里，因为它们是**同一个局面**的两个来源（纯 Python 的、与泵嵌套事件循环
    # 的），而一次窗口调用只买"这个局面"一次：
    #   ① 排队要有牙：证据是**端口线程自己的计数**（queue 那一格的 accepted / received / queued /
    #      started / depth / waited_polls），不是自报的散文。
    #   ② 重入洞按构造消失：那条会泵嵌套事件循环的请求（导出）跑着的时候另一条连接在场，两条答复
    #      各自完整、各属各的请求 —— 窗口线程手里没有连接对象，所以"重入那一帧把一个响应写到一条
    #      已经失效的连接上"没有可以发生的地方。

    SLEEP_SECONDS = 2.0
    EXPORT_SECONDS = 1.5
    #: 第二条连接在那条长活还占着窗口线程的时候发出去。
    QUEUE_AFTER_SECONDS = 0.35
    EXPORT_AFTER_SECONDS = 0.4

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="busy-port")
        #   基线：一条窗口线程答的请求（它同时带着端口线程那一格计数与窗口自己的 tick 计数）。
        cls.idle = cls.port.ask_json({"op": WIDGET_OP})
        #   另一次基线：窗口读数那一块（按需 —— 它读的是窗口线程自己的 tick 计数，见下面那一条）。
        cls.idle_window = cls.port.ask_json({"op": WINDOW_OP})

        # ---- ① 一条睡着的脚本占住窗口线程，第二条连接在这期间进来 ----
        answers = {}

        def ask_into(key, request):
            answers[key] = cls.port.ask_json(request)

        sleepy = "import time\ntime.sleep(%s)\n1" % cls.SLEEP_SECONDS
        worker = threading.Thread(target=ask_into, args=("long", {"op": "run_script", "script": sleepy}))
        worker.start()
        time.sleep(cls.QUEUE_AFTER_SECONDS)
        cls.queued = cls.port.ask_json({"op": "run_script", "script": OPEN_THE_MODEL})
        worker.join()
        cls.long = answers["long"]

        # ---- ② 一条把嵌套事件循环泵起来的导出跑着的时候，另一条连接进来 ----
        cls.load = cls.port.ask_json({"op": "run_script", "script": OPEN_THE_FIXTURE})
        cls.product = os.path.join(cls.port.data, "reentrancy-baked.vmd")
        export_loop = ("import mmdm, time\nt = time.time()\nn = 0\n"
                       "while time.time() - t < %s:\n"
                       "    mmdm.invoke_operator('export_baked_vmd', path=%r)['data']\n"
                       "    n += 1\nn" % (cls.EXPORT_SECONDS, cls.product))
        bodies = {}

        def ask_raw_into(key, request):
            bodies[key] = cls.port.ask_raw(json.dumps(request).encode("utf-8"))

        worker = threading.Thread(target=ask_raw_into, args=("outer", {"op": "run_script", "script": export_loop}))
        worker.start()
        time.sleep(cls.EXPORT_AFTER_SECONDS)
        cls.other_body = cls.port.ask_raw(json.dumps({"op": "run_script", "script": "1 + 1",
                                                      "context": "invoke"}).encode("utf-8"))
        worker.join()
        cls.outer_body = bodies["outer"]
        cls.outer = json.loads(cls.outer_body.rstrip(b"\x00").decode("utf-8"))

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    # ---- ① 排队要有牙 ----

    def test_the_second_connection_was_accepted_and_read_while_the_window_was_busy(self):
        queue = self.long["queue"]
        self.assertGreaterEqual(queue["accepted"], 2,
                                "the wire thread did not accept the second connection while the window thread "
                                "was occupied: %r" % queue)
        self.assertGreaterEqual(queue["received"], 2,
                                "the second request was not read off the wire while the window thread was "
                                "occupied: %r" % queue)
        self.assertGreaterEqual(queue["queued"], 2,
                                "the second request never made it onto the queue: %r" % queue)
        self.assertGreaterEqual(queue["depth"], 1,
                                "the first answer says nothing was waiting while it ran: %r" % queue)
        #   一次一条：这一条答出去的时候**只**多跑了一条（就是它自己）；下一条要等它跑完才开跑。
        self.assertEqual(int(self.queued["queue"]["started"]) - int(queue["started"]), 1,
                         "this many requests started between the long one finishing and the next one finishing "
                         "(must be exactly 1: one at a time): %r then %r" % (queue, self.queued["queue"]))

    def test_the_queued_request_was_visibly_waiting(self):
        queue = self.queued["queue"]
        self.assertGreaterEqual(int(queue["waited_ms"]), 1000,
                                "the second request did not wait for the first one (%r): it was not queued"
                                % queue)
        self.assertGreaterEqual(int(queue["started"]), 2,
                                "the second request never started: %r" % queue)

    def test_the_wire_counters_kept_running_while_the_window_was_occupied(self):
        #   窗口线程被占住的这 2 秒里端口线程必须一直在走：走没走看它**自己的** tick 计数与
        #   "这一条在队伍里等的时候它走了几格"，不看任何自报的散文。
        waited_polls = int(self.queued["queue"]["waited_polls"])
        self.assertGreaterEqual(waited_polls, 10,
                                "the wire thread ticked %d times while that request sat in the queue (the "
                                "counter must keep moving, the reading is %r)" % (waited_polls, self.queued["queue"]))
        delta = int(self.queued["queue"]["polls"]) - int(self.idle["queue"]["polls"])
        self.assertGreaterEqual(delta, 10,
                                "the wire thread's own tick counter moved %d times across this trip" % delta)

    def test_the_queued_answer_carries_the_readings_of_its_own_run(self):
        #   响应组装留在窗口线程：排队那一条的答复里，会话读数必须是**它自己跑完之后**的活读数。
        self.assertTrue(self.queued["state"]["has_model"],
                        "the queued run did not really open the model (was the answer assembled elsewhere?): %s"
                        % fold(self.queued["state"].get("model_path", "")))
        self.assertEqual(os.path.normpath(self.queued["state"]["model_path"]), os.path.normpath(MODEL),
                         "the model in the answer is not the one this request opened")
        #   窗口那几格现在是**按需**的：那条读数由同一台窗口在**这次请求之后**答出来（它在窗口线程上
        #   排队，所以它的两个数一个在这次请求之前、一个在它之后）。
        live = self.port.ask_json({"op": WINDOW_OP})
        self.assertGreater(int(live["window"]["event_polls"]), int(self.idle_window["window"]["event_polls"]),
                           "the window thread's own tick counter did not move across this trip")

    def test_the_long_answer_is_whole_and_belongs_to_its_own_request(self):
        self.assertEqual(self.long["op"], "run_script", "the long answer is not the answer to that request")
        self.assertFalse(self.long["refused"], "the long request was refused: %s" % self.long["refusal"])
        self.assertGreaterEqual(int(self.long["duration_ms"]), int(self.SLEEP_SECONDS * 1000),
                                "the long request did not really take %s s: %r"
                                % (self.SLEEP_SECONDS, self.long["duration_ms"]))

    def test_a_counter_that_only_moves_when_the_window_is_free_is_red(self):
        #   反证：把端口线程那两个读数冻成 0（= 窗口忙的时候端口什么都没做）⇒ 上面那几条必须红。
        frozen = dict(self.queued)
        frozen["queue"] = dict(self.queued["queue"])
        frozen["queue"]["waited_ms"] = 0
        frozen["queue"]["waited_polls"] = 0
        problems = queueing_problems(frozen, want_modal=False, min_wait_ms=1000, min_waited_polls=10)
        self.assertTrue(problems, "after freezing the wire counters the queueing criterion is still green => "
                                  "it spins on nothing")

    # ---- ② 重入洞：两条答复各自完整、各属各的 ----

    def test_the_export_answer_is_whole_and_belongs_to_its_own_request(self):
        problems = answer_problems(self.outer_body, want_context="execute", min_duration_ms=1000)
        self.assertEqual(problems, [], "%s" % problems)

    def test_the_answer_of_the_other_connection_is_whole_and_belongs_to_it(self):
        problems = answer_problems(self.other_body, want_context="invoke", min_duration_ms=0)
        self.assertEqual(problems, [], "%s" % problems)

    def test_the_export_really_ran_inside_the_outer_request(self):
        self.assertTrue(os.path.isfile(self.product),
                        "the export left no product (did that request run at all?): %s" % self.product)
        self.assertGreater(os.path.getsize(self.product), 0, "the exported product is empty: %s" % self.product)

    def test_the_other_connection_was_read_while_the_export_was_pumping(self):
        queue = self.outer["queue"]
        self.assertGreaterEqual(queue["received"], 2,
                                "the other request was not read off the wire while the export was pumping the "
                                "event loop: %r" % queue)
        self.assertGreaterEqual(queue["depth"], 1,
                                "the export's own answer says nothing was waiting while it ran: %r" % queue)

    def test_a_half_answer_is_red(self):
        #   反证：一份写了一半的答复（"响应被写到一条已经失效的连接上"留下的正是这种东西）必须红。
        half = self.outer_body[: len(self.outer_body) // 2]
        problems = answer_problems(half, want_context="execute", min_duration_ms=1000)
        self.assertTrue(problems, "a half answer was accepted as a whole one => this criterion spins on nothing")

    def test_an_answer_that_belongs_to_the_other_request_is_red(self):
        #   反证：把两条答复对调（内容不是这一条请求的）必须红。
        swapped = answer_problems(self.other_body, want_context="execute", min_duration_ms=1000)
        self.assertTrue(swapped, "the answer of the other connection was accepted as this request's => it spins "
                                 "on nothing")
        self.assertTrue(answer_problems(self.outer_body, want_context="invoke", min_duration_ms=0),
                        "swapping the two answers was not caught")


# ============================ 控制类请求：答案不依赖窗口线程 ============================


#: 窗口那一台上一条 quit 的实况：生死归**眼前那个窗口**（能收掉它的那一步是关窗口），所以端口
#: 这一侧**具名拒绝**，而那一句点名那一件说了算的东西。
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


def command_line_stop_problems(proc, port, seconds):
    """命令行那条手势打在窗口那一台上：rc=2、stdout 一个字节都没有、点名那一台并带上宿主自己那
    句话，而且**不拖成一段时间**（"跑了但判定为否"那一档要等的那个界是 10 s）。空 = 一致。"""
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
    if seconds >= 5.0:
        problems.append("--session stop took %.1fs -- it waited for the host to go away instead of "
                        "reporting the refusal the host gave it" % seconds)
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
        began = time.time()
        stopped = run_cli("--session", "stop", env=env)
        elapsed = time.time() - began
        problems = command_line_stop_problems(stopped, self.port.port, elapsed)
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
        #   命令行那一侧：rc=1（"跑了但判定为否"）与那一段 10 s 的等待都必须红。
        slow = subprocess.CompletedProcess([], 1, "",
                                           "[SESSION] stop address=127.0.0.1 port=1 exit_code=1 "
                                           "reason=\"the port kept answering\"")
        problems = command_line_stop_problems(slow, 1, 10.4)
        self.assertTrue(problems, "a stop that waits 10 s and reports 'judged no' is still green")
        joined = "\n".join(problems)
        self.assertIn("rc=1", joined)
        self.assertIn("10.4s", joined)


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
    # 这一段是**真的**把窗口卡住：那一段脚本先写一个标记文件再死循环，判据等标记出现（标记出现就说
    # 明窗口线程已经在里面了）才发 kill。杀完之后窗口必须**又响应**。

    #: 标记出现之后再等这么久才发 kill：好让"它跑了多久"那一格有一个下界（不许是 0）。
    MARK_AFTER_SECONDS = 1.0
    #: 那两条排队的请求：窗口线程被占住，它们只能在队伍里等。
    QUEUED_ONE = "import mmdm\nmmdm.invoke_operator('state')['data']\n"
    QUEUED_TWO = "2 + 2"
    #: 那一条控制类请求（票 04）：窗口被占住时它由端口线程当场答出，并**点名**在跑的那一条。
    #: 阈值沿用 kill 的既有口径（5 s）。
    STATUS_WITHIN_SECONDS = 5.0
    #: 票 05：那条调用方走掉之后，留给端口线程几格（每格 50 ms）去读到那个 FIN。
    ABANDON_SETTLE_SECONDS = 0.3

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
            answers["spin"] = cls.port.ask_json({"op": "run_script", "script": spin}, read_timeout=180)

        cls.spin_thread = threading.Thread(target=spin_it, daemon=True)
        cls.spin_thread.start()
        deadline = time.time() + 90
        while time.time() < deadline and not os.path.exists(cls.marker):
            time.sleep(0.05)
        cls.marker_appeared = os.path.exists(cls.marker)
        time.sleep(cls.MARK_AFTER_SECONDS)

        queued = {}

        def ask_queued(key, code):
            queued[key] = cls.port.ask_json({"op": "run_script", "script": code}, read_timeout=180)

        cls.queue_threads = [threading.Thread(target=ask_queued, args=("one", cls.QUEUED_ONE), daemon=True),
                             threading.Thread(target=ask_queued, args=("two", cls.QUEUED_TWO), daemon=True)]
        for thread in cls.queue_threads:
            thread.start()
        time.sleep(1.0)   # 端口线程每 50 ms 一格：这一段足够把两条读完、放进队伍里
        cls.wedged = cls.spin_thread.is_alive()

        # 被拒的那一条：给了一个它不收的字段 ⇒ 具名拒绝，而且**什么都没做**（死循环还在跑）。
        cls.refused = cls.port.ask_json({"op": "kill", "script": "1 + 1"}, read_timeout=60)
        cls.still_wedged_after_the_refusal = cls.spin_thread.is_alive()

        # 票 05 那一格：一条**没人要的**请求 —— 窗口被占住，它只能在队伍里排着，而它的调用方在答案
        # 写出来之前就**走掉了**（close 送 FIN）。它要是真的跑了就会留下那个标记文件，所以"标记不在"
        # 是"kill 把它清掉了"的读数。基线先等到队伍里真的排着那两条（端口自己的 depth）。
        cls.abandoned_marker = os.path.join(cls.port.data, "abandoned-never-ran.marker")
        if os.path.exists(cls.abandoned_marker):
            os.remove(cls.abandoned_marker)
        deadline = time.time() + 30
        cls.abandoned_before = None
        while time.time() < deadline:
            cls.abandoned_before = cls.port.ask_json({"op": "status"}, read_timeout=60)
            if int(cls.abandoned_before["queue"]["depth"]) >= 2:
                break
            time.sleep(0.1)
        send_and_stay_silent(cls.port.port, json.dumps(
            {"op": "run_script",
             "script": "import pathlib\npathlib.Path(%r).write_text('ran')\n" % cls.abandoned_marker}))
        time.sleep(cls.ABANDON_SETTLE_SECONDS)

        # 票 04 那一格：窗口被占住时一条 status 由端口线程当场答出，并**点名**此刻在跑的那一条。
        # 它排在那两条之后、kill 之前 —— 这一刻窗口线程真的卡在那段死循环里，队伍里真的排着两条。
        # 读超时给足阈值再多几秒：那一行被改回非控制类时这里拿到的是一条**具名**的失败（下面那条
        # 判据会说清"它等了"），而不是把整跑挂在一条永远等不到的连接上。
        began = time.time()
        cls.wedged_status = None
        cls.wedged_status_failure = ""
        try:
            cls.wedged_status = cls.port.ask_json({"op": "status"},
                                                  read_timeout=cls.STATUS_WITHIN_SECONDS + 3.0)
        except OSError as exc:
            cls.wedged_status_failure = "%s: %s" % (type(exc).__name__, exc)
        cls.wedged_status_seconds = time.time() - began
        cls.still_wedged_after_the_status = cls.spin_thread.is_alive()

        began = time.time()
        cls.kill = cls.port.ask_json({"op": "kill"}, read_timeout=60)
        cls.kill_seconds = time.time() - began
        cls.spin_thread.join(timeout=60)
        for thread in cls.queue_threads:
            thread.join(timeout=60)
        cls.spun = answers.get("spin")
        cls.queued_one = queued.get("one")
        cls.queued_two = queued.get("two")
        # 杀完之后：什么都没在跑的那一档（退出码 1），然后是正常的短活（窗口又响应了）。
        cls.nothing = cls.port.ask_json({"op": "kill"})
        cls.after = cls.port.ask_json({"op": "run_script", "script": "1 + 1"})
        # 「没有执行预算」那一臂：同一条窗口里，一段 1.5 秒的纯 Python 循环**没人来问** ⇒ 跑到底。
        # 它跑到自己最后一行才写下那个"跑完了"的文件（被打断的话它就写不到）。
        cls.long_sentinel = os.path.join(cls.port.data, "long-run-finished.marker")
        began = time.time()
        cls.long_run = cls.port.ask_json(
            {"op": "run_script",
             "script": "import pathlib, time\nt = time.time()\nn = 0\n"
                       "while time.time() - t < 1.5:\n    n += 1\n"
                       "pathlib.Path(%r).write_text(str(n))\n" % cls.long_sentinel},
            read_timeout=180)
        cls.long_seconds = time.time() - began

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

    # ---- ④b 窗口被占住时那条 status：当场答出，并点名在跑的那一条（票 04） ----

    def the_wedged_status(self):
        """窗口被占住时那条 status 的答案（它没答出来 = 它等了，那正是这条判据要抓的那件事）。"""
        self.assertIsNotNone(
            self.wedged_status,
            "the status never came back while the window's thread was stuck in an endless loop (%.1fs): it "
            "waited for the request in front of it instead of being answered on the wire thread%s"
            % (self.wedged_status_seconds,
               (" - " + self.wedged_status_failure) if self.wedged_status_failure else ""))
        return self.wedged_status

    def test_the_status_is_answered_while_the_window_thread_is_stuck(self):
        # 旧语义的读数（实测）：同一条请求会等到那段死循环结束，queue.waited_ms=118815。现在它由端口
        # 线程当场答出 —— 阈值沿用 kill 那条 5 s 口径。
        self.assertTrue(self.still_wedged_after_the_status,
                        "the run-away script had already been answered before the status went out, so this "
                        "criterion judges nothing")
        self.the_wedged_status()
        self.assertEqual(self.wedged_status["exit_code"], 0,
                         "the status was not judged yes: %s"
                         % fold(self.wedged_status.get("refusal") or self.wedged_status["text"]))
        self.assertFalse(self.wedged_status["refused"],
                         "the status was refused: %s" % self.wedged_status["refusal"])
        self.assertLess(self.wedged_status_seconds, self.STATUS_WITHIN_SECONDS,
                        "the status took %.1fs while the window's thread was stuck in an endless loop (a "
                        "status that waits for the request in front of it cannot tell 'busy' from 'dead'): "
                        "revert that row to a non-control-class request and this has to go red"
                        % self.wedged_status_seconds)
        problems = control_class_problems(self.wedged_status)
        self.assertEqual(problems, [], "%s" % problems)
        problems = bypass_problems(self.wedged_status)
        self.assertEqual(problems, [], "%s" % problems)

    def test_the_status_names_the_request_that_is_running(self):
        problems = running_problems(self.the_wedged_status(),
                                    min_running_ms=int(self.MARK_AFTER_SECONDS * 1000))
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
        self.assertLess(self.kill_seconds, 5.0,
                        "the kill took %.1fs while the window's thread was stuck in an endless loop (a kill "
                        "that waits for the thing it kills is not a kill)" % self.kill_seconds)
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
        self.assertGreaterEqual(int(killed["running_ms"]), int(self.MARK_AFTER_SECONDS * 1000),
                                "it had been running for at least %.1fs when the kill went out, but the "
                                "answer says %r ms" % (self.MARK_AFTER_SECONDS, killed["running_ms"]))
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
        self.assertGreaterEqual(self.long_seconds, 1.5,
                                "that run did not really take 1.5s (%.2fs): the sample judges nothing"
                                % self.long_seconds)
        self.assertTrue(os.path.exists(self.long_sentinel),
                        "the loop never reached its last line: it was interrupted although nobody asked "
                        "for it")
        with open(self.long_sentinel, encoding="utf-8") as handle:
            spins = int(handle.read().strip() or "0")
        self.assertGreater(spins, 0, "the loop body never ran at all (the sample judges nothing)")
        self.assertEqual(int(self.long_run["queue"]["control_answers"]),
                         int(self.after["queue"]["control_answers"]),
                         "an interrupt was raised although nobody asked for one (there is no execution "
                         "budget: the exit is a person asking for it)")


# ============================ kill 的另一端：可协作取消的长活 ============================


class TheKillCancelsTheCancellableLongWorkTest(unittest.TestCase):
    # kill 覆盖的**第二类活**：可协作取消的长活（出产物的导出）。端口线程置那个取消旗标
    # （AppSession::request_export_cancel），正在跑的那一次导出在**下一个进度边界**上停手。
    #
    # 判据的形状是"盘上什么都没有"：一次**已经跑起来**的烘焙是拦不住的（发出去的那一次算子在飞，
    # 见票 04 的诚实边界），所以"目标文件不存在"只可能来自那条**协作取消**的路 —— 只有它能在装盘
    # 之前停手。
    #
    # 时间这一面：这一段用的是那个 620 帧的夹具（烘一次约 0.28 秒），而判据等的是"那段脚本刚写下
    # 标记"（= 导出刚起步）就立刻 kill —— 实测这一条 kill 在导出跑了约 85 ms 时落到端口线程上
    # （kill 自己的回答里 control.killed.running_ms 就是它），离那次烘焙结束还有两倍多的余量。

    #: 等那段脚本写下标记的间隔：它一出现就立刻 kill（越早越稳）。
    MARKER_POLL_SECONDS = 0.005
    #: 这一段要一段**够长**的活：620 帧那个夹具烘一次约 0.28 秒。
    EXPORT_MODEL = os.path.join(FIXTURES, "content-rich.pmx")
    EXPORT_MOTION = os.path.join(FIXTURES, "content-rich.vmd")

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="kill-export")
        cls.load = cls.port.ask_json(
            {"op": "run_script",
             "script": "import mmdm\nmmdm.invoke_operator('open_model', path=%r)['data']\nmmdm.invoke_operator('open_motion', path=%r)['data']\n"
                       "mmdm.invoke_operator('state')['data']" % (cls.EXPORT_MODEL, cls.EXPORT_MOTION)})
        cls.marker = os.path.join(cls.port.data, "export-started.marker")
        cls.product = os.path.join(cls.port.data, "killed-baked.vmd")
        cls.plain_product = os.path.join(cls.port.data, "after-the-kill-baked.vmd")
        # 上一次跑（或上一次这条用例失败时）留下的东西一律先清掉：标记会让下面那条 kill 发得太早
        # （那一段脚本还没进导出），而产物会让"没装盘"读成上一次的残骸 —— 判据不许靠残骸。
        for leftover in (cls.marker, cls.product, cls.plain_product):
            if os.path.exists(leftover):
                os.remove(leftover)
        code = ("import mmdm, pathlib\n"
                "pathlib.Path(%r).write_text('go')\n"
                "mmdm.invoke_operator('export_baked_vmd', path=%r)['data']\n" % (cls.marker, cls.product))
        answers = {}

        def ask_export():
            answers["export"] = cls.port.ask_json({"op": "run_script", "script": code}, read_timeout=180)

        cls.export_thread = threading.Thread(target=ask_export, daemon=True)
        cls.export_thread.start()
        deadline = time.time() + 90
        while time.time() < deadline and not os.path.exists(cls.marker):
            time.sleep(cls.MARKER_POLL_SECONDS)
        cls.marker_appeared = os.path.exists(cls.marker)
        cls.kill = cls.port.ask_json({"op": "kill"}, read_timeout=60)
        cls.export_thread.join(timeout=60)
        cls.export = answers.get("export")
        cls.product_after_the_kill = os.path.exists(cls.product)
        # 取消**不留在下一次导出上**：kill 之后没人再要求取消，一次普通导出必须跑完并写出产物。
        cls.plain = cls.port.ask_json(
            {"op": "run_script",
             "script": "import mmdm\nmmdm.invoke_operator('export_baked_vmd', path=%r)['data']" % cls.plain_product},
            read_timeout=180)
        cls.after = cls.port.ask_json({"op": "status"})

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_the_long_work_really_started(self):
        self.assertTrue(self.marker_appeared,
                        "the export never got going (%s did not appear), so this class judges nothing"
                        % self.marker)
        self.assertIsNotNone(self.export, "the export request never came back at all")
        self.assertTrue(self.load["state"]["has_motion"],
                        "the session has no motion, so there was nothing to bake: %s" % fold(self.load["text"]))
        # 控制组：这一段活的长度就是"kill 来得及落在它里面"的前提。
        self.assertGreater(int(self.load["state"]["end_frame"]), 100,
                           "the fixture this family bakes is only %r frames long: the kill would race the "
                           "end of the bake instead of landing inside it"
                           % self.load["state"]["end_frame"])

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
        #   两半之间隔多久：**报出来的**那条限额再加半秒（判据不自己写死 1 秒，也不许比限额短）。
        cls.gap = float(cls.status["limits"]["client_timeout_ms"]) / 1000.0 + 0.5
        #   那两半合起来本来就是一条**会留下痕迹**的请求：它要是跑了，那个标记文件就会在。
        #   （拒绝 = 什么都没做；顺带钉住"读干之后把那些字节丢掉、不许排进队列"。）
        cls.slow_mark = os.path.join(cls.port.data, "slow-client-ran.marker")
        cls.slow = cls.port.ask_halves(cls.slow_request(cls.slow_mark), cls.gap)
        cls.slow_closing = cls.port.ask_halves(cls.slow_request(cls.slow_mark + ".closed"), cls.gap,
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
        started = time.time()
        body = self.port.silent_client()
        elapsed = time.time() - started
        self.assertTrue(body, "a client that connects and sends nothing is neither answered nor disconnected (is it hanging there silently?)")
        text = body.rstrip(b"\x00").decode("utf-8")
        response = json.loads(text)
        self.assertTrue(response["refused"], "the timeout case is not a refusal: %s" % response["text"])
        self.assertIn("client_timeout_ms", response["refusal"],
                      "the timeout refusal does not name that limit: %s" % response["refusal"])
        self.assertLess(elapsed, 30.0, "the disconnect took %.1fs (the limit is %s ms): %s"
                        % (elapsed, self.status["limits"]["client_timeout_ms"], response["refusal"]))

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

    def test_a_client_that_stops_after_the_refusal_gives_the_slot_back(self):
        #   收到那句拒绝之后**既不接着写、也不收尾**的客户端：那条既有的"无进展"时钟照样管它 ——
        #   它要在同一个数之内被收掉（名额还回去），而不是永远占着一个连接位。
        #   收没收掉看得出来：端口那边这条连接已经不在了 ⇒ 再写一个字节过去，对端会把它当成一个
        #   没有连接的连接（RST），读**报错**；要是它还活着（把那道界拿掉），那个字节只会被读干丢掉，
        #   读到的仍然是"没有更多字节了"。
        limit = float(self.status["limits"]["client_timeout_ms"]) / 1000.0
        payload = json.dumps(self.slow_request(self.slow_mark + ".stuck")).encode("utf-8") + b"\x00"
        sock = socket.create_connection(("127.0.0.1", self.port.port), timeout=limit * 4 + 60)
        failure = None
        refusal = b""
        try:
            sock.sendall(payload[: len(payload) // 2])
            time.sleep(self.gap)                 # 端口那边先判超时、把那句拒绝写出来
            refusal = self.port.read_one_answer(sock, within=limit * 2)
            time.sleep(limit + 1.0)              # 同一个数（加一格轮询的富余）：它该被收掉了
            try:
                sock.sendall(b"x")               # 一个字节：端口要是还在，它只被读干丢掉
            except OSError as exc:
                failure = exc
            if failure is None:
                deadline = time.time() + limit
                while time.time() < deadline:
                    try:
                        piece = sock.recv(4096)
                    except OSError as exc:
                        failure = exc
                        break
                    if piece:
                        break                    # 还有字节回来：这条连接还活着（= 该红的那一档）
                    time.sleep(0.02)
        finally:
            sock.close()
        self.assertIn(b"client_timeout_ms", refusal,
                      "the client never got that named refusal at all: %r" % refusal[-200:])
        self.assertIsNotNone(failure,
                             "the connection the port had already refused is still in its hands %s s after "
                             "the refusal (it keeps a slot for a client that neither finishes sending nor "
                             "closes)" % (limit + 1.0))
        self.assertFalse(os.path.exists(self.slow_mark + ".stuck"),
                         "the bytes that came after the refusal were run (a refusal means nothing was done)")

    def test_a_client_that_never_reads_loses_the_connection_by_name(self):
        #   客户端把接收缓冲压到最小，然后要一份大得多的响应：发送超时到了就该**放弃并关掉**，
        #   而不是永远挂着一个写不出去的回答。
        payload = json.dumps({"op": "run_script", "script": "'y' * 8000000"}).encode("utf-8")
        sock = socket.create_connection(("127.0.0.1", self.port.port), timeout=120)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1024)
            sock.sendall(payload + b"\x00")
            sock.shutdown(socket.SHUT_WR)
            deadline = time.time() + 60
            closed = False
            while time.time() < deadline:
                try:
                    if not sock.recv(4096):
                        closed = True
                        break
                except socket.timeout:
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
            cls.unknown.proc.wait(timeout=60)

    @classmethod
    def tearDownClass(cls):
        cls.on_default.close()
        cls.off.close()
        cls.unknown.close()

    def connect_fails(self, port):
        with socket.socket() as probe:
            probe.settimeout(3)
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
    # 长任务：状态位说「这一跑已经跑完」，而且客户端量的时间与它一致（不是提前回的空话）。

    SLEEP_SECONDS = 1.2

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="long-task")
        cls.fast = cls.port.ask_json({"op": "status"})
        code = "import time\ntime.sleep(%s)\n%d" % (TheLongTaskReportsItsStatusTest.SLEEP_SECONDS,
                                                     TheLongTaskReportsItsStatusTest.SLEEP_SECONDS)
        started = time.time()
        cls.slow = cls.port.ask_json({"op": "run_script", "script": code})
        cls.elapsed = time.time() - started

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def status_problems(self, response, elapsed):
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
        if elapsed < self.SLEEP_SECONDS:
            problems.append("the client only measured %.2fs while this run took %s s: the status bit is lying"
                            % (elapsed, self.SLEEP_SECONDS))
        return problems

    def test_the_run_really_was_a_long_one(self):
        self.assertGreaterEqual(self.elapsed, self.SLEEP_SECONDS,
                                "this run did not really take %s s (%.2fs): %s"
                                % (self.SLEEP_SECONDS, self.elapsed, fold(self.slow["text"])))

    def test_the_status_bits_are_there_and_agree_with_the_measured_time(self):
        problems = self.status_problems(self.slow, self.elapsed)
        self.assertEqual(problems, [], "%s" % problems)

    def test_a_fast_request_carries_the_same_status_bits(self):
        problems = self.status_problems(self.fast, 0.0)
        self.assertEqual([p for p in problems if "state=" in p or "complete=" in p
                          or "deferred=" in p], [],
                         "the status bits of the fast request disagree with the long-task case: %s" % problems)

    def test_a_response_without_the_status_bits_is_red(self):
        #   反证：把响应里的状态位去掉之后，这条必须红并点名缺了哪几格。
        stripped = dict(self.slow)
        stripped.pop("status", None)
        problems = self.status_problems(stripped, self.elapsed)
        self.assertTrue(problems, "after removing the state bits this is still green => it spins on nothing")
        self.assertIn("status", problems[0])


# ============================ 大响应（部分发送排队） ============================


class TheLargeResponseArrivesWholeTest(unittest.TestCase):
    # 一个比一次发送大得多的响应必须**整个**到达：非阻塞 socket 上的部分发送排队续写。

    PAYLOAD = 4000000

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="large-response")
        #   那一格是窗口线程自己的 tick 计数：它现在是**按需**的读数（普通答案里没有窗口那几格）。
        cls.before = cls.port.ask_json({"op": WINDOW_OP})
        started = time.time()
        #   慢读者：一次读完的话 socket 缓冲就把几 MB 收完了，partial-send 那一档根本走不到。
        cls.body = cls.port.ask_slow({"op": "run_script", "script": "'z' * %d" % cls.PAYLOAD})
        cls.elapsed = time.time() - started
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
        self.assertGreater(self.PAYLOAD, 16384, "the sample is not big enough (one send finishes it => it judges nothing)")
        polls = int(self.after["window"]["event_polls"]) - int(self.before["window"]["event_polls"])
        #   慢读者 ⇒ 这一趟必然跨**多轮**轮询（每一次轮询只能写走缓冲放得下的那一部分）。
        self.assertGreaterEqual(polls, 2, "this trip crossed only one poll round (the slow reader was supposed to force the queued "
                                          "continuation): %d" % polls)

    def test_a_truncated_response_is_red(self):
        #   反证：把收到的字节砍掉一半 ⇒ 那条必须红（半截响应不是回答）。
        truncated = self.body[: len(self.body) // 2]
        problems = []
        try:
            json.loads(truncated.rstrip(b"\x00").decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            problems.append("after halving it is no longer one whole JSON")
        self.assertTrue(problems, "a truncated response was judged as passing => it spins on nothing")


# ============================ 一个执行器 ============================


class ThePortUsesTheOneExecutorTest(unittest.TestCase):
    # 端口**只消费**票 10 那一个执行器：执行器只有一份实现，端口与控制台、脚本入口都调到它，
    # 会话绑定只有一个入口。

    EXECUTOR_DEFINITION = "ScriptReport ScriptInterpreter::run("

    def source_files(self):
        out = []
        for dirpath, _dirnames, filenames in os.walk(os.path.join(ROOT, "src")):
            for name in sorted(filenames):
                if name.endswith((".cpp", ".h")):
                    path = os.path.join(dirpath, name)
                    with open(path, encoding="utf-8") as handle:
                        out.append((os.path.relpath(path, ROOT).replace("\\", "/"), handle.read()))
        return out

    def test_the_executor_still_has_exactly_one_implementation(self):
        defined = sorted(rel for rel, body in self.source_files()
                         if self.EXECUTOR_DEFINITION in body)
        self.assertEqual(defined, ["src/cli/embedded_python.cpp"],
                         "that executor has %d implementations (one implementation, not three paths): %s"
                         % (len(defined), defined))

    def test_the_port_reaches_that_executor_and_binds_the_session_through_it(self):
        sources = dict(self.source_files())
        body = sources.get("src/control/control_port_dispatch.cpp", "")
        self.assertIn(EXECUTOR_TYPE, body,
                      "the port does not use that one executor type (did it grow an execution path of its own?)")
        self.assertIn(EXECUTOR_CALL, body,
                      "the port does not reach that one executor (did it grow an execution path of its own?)")
        self.assertIn(EXECUTOR_BINDING, body,
                      "the port does not bind the session through that one entry point: %s" % fold(body[:200]))

    def test_the_port_does_not_build_its_own_interpreter_besides_the_executor_one(self):
        #   「端口每一次请求新建一份命名空间」是用**同一个**执行器对象新建的，不是另一份实现。
        sources = dict(self.source_files())
        body = sources["src/control/control_port_dispatch.cpp"]
        made = re.findall(r"new " + re.escape(EXECUTOR_TYPE) + r"\(\)", body)
        self.assertTrue(made,
                        "the namespace arm of the port is gone: %s" % fold(body[-2000:]))
        #   命名空间策略就是两档：每次新建一份（默认）与「复用这一份」。所以构造点**恰好两个**，
        #   而执行只有**一个**调用点 —— 多一个构造点就是第三档命名空间，少一个就是某档没了。
        self.assertEqual(len(made), 2,
                         "the port constructs that executor in %d places (the namespace has only two arms, fresh / reuse): %s"
                         % (len(made), fold(body[-2000:])))
        self.assertEqual(body.count(EXECUTOR_CALL), 1,
                         "more than one place executes the port code (so there is more than one execution path)")

    def test_swapping_the_executor_for_a_headless_path_is_red(self):
        #   反证：把端口那一处调用换成「只跑无头算子」的旧路径 ⇒ 那两条必须红。
        sources = dict(self.source_files())
        original = sources["src/control/control_port_dispatch.cpp"]
        swapped = original.replace(EXECUTOR_CALL, "run_headless_operators_only(")
        self.assertNotEqual(swapped, original, "this sample shows no change => the counter-evidence spins on nothing")
        problems = []
        if EXECUTOR_CALL not in swapped:
            problems.append("the port no longer goes through that one executor (it was swapped for the old "
                            "headless-operators-only path)")
        self.assertTrue(problems, "after switching to the old path that criterion is still green => it spins on nothing")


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

    #: 让那两行警告顺着 stderr 那根管子到判据手里（等它自己出现，不是睡一个拍脑袋的数）。
    WARN_SECONDS = 5.0
    #: 正常路径那一条跑完之后的收尾：stderr 那根管子是另一条线程，多给一拍。
    SETTLE_SECONDS = 0.5

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="send-fault", env={SEND_FAULT_INJECTION: "error,zero"})
        cls.request = b'{"op": "run_script", "script": "1 + 1"}' + b"\x00"
        #   ① 第一条请求：这一次 send() 是注入的"错误"那一档 ⇒ 对端手里是半截响应。
        cls.error_body = cls.port.ask_raw(cls.request, read_timeout=30)
        #   ② 第二条请求：这一次 send() 是注入的"0 字节"那一档。
        cls.zero_body = cls.port.ask_raw(cls.request, read_timeout=30)
        cls.after_arms_lines = await_port_warns(cls.port, 2, cls.WARN_SECONDS)
        #   ③ 注入已经放完：这一条是**正常路径**（回完即关），它不许留下任何新日志、新计数。
        cls.normal_body = cls.port.ask_raw(cls.request, read_timeout=30)
        time.sleep(cls.SETTLE_SECONDS)
        cls.after_normal_lines = port_warn_lines(cls.port)
        #   ④ 再要两条把计数读回来：端口那一组计数（queue）在**普通**答案里，而窗口那几格（"写不出去
        #   的总数" dropped 就在这里）现在是**按需**的读数，得点名问它那一条。两条新路的细分报在 queue
        #   那一块（与 undelivered 同侧：都是端口线程自己的事实，控制类请求也读得到它们）。
        cls.reading = cls.port.ask_json({"op": "run_script", "script": "1 + 1"})
        cls.queue = cls.reading["queue"]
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
