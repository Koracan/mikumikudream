#!/usr/bin/env python3
"""test_92* 那一族共用的**起跑口、线上声明的形状与读出读数的判词**（唯一一份）。

拆自 tests/test_92_control_port.py（3891 行）：那一族按「判的那一族」切成一份入口 + 四份概念模块
之后，下面这三类东西都收在这里 —— 一处事实一处来源，谁都不复制一份：

* **起跑口**：起一台离屏窗口（Port）、命令行那一侧（run_cli / sha256_file）、几个裸 socket
  客户端的形状（exchange / send_and_stay_silent / burst_once，以及 Port 上那一族 ask_*），以及
  **它交给窗口的那一份环境**（WINDOW_ENVIRONMENT / window_environment：界面语言与 locale 是写下来的，
  不是从调用者那条 shell 继承的 —— 窗口几何跟着它走，见下面那一节）；
* **线上声明的形状**：报出点、信封与按需那几块的字段集合、三条限额、那几条 op 名、协议版本；
* **被不止一份读的读数判词**：fold / set_problems 与**一封控制类回答**的那一组（它的字段集合、
  control 那一块的形状、绕过队列、没人要的活）—— 后两个（control_class_problems / running_problems）
  另有仓里的模块从 tests/test_92_control_port.py 这个名字底下读。

**等待的形状（load 族票 05）**：这个文件里每一个"等"都只等**一个可判事件**（产品自己印的一行
出现、一条答案到达、一个进程真的走掉、对端把它那一半关掉），**本身不设界**；等不到时的结局由 runner
那道停滞检测给（整块记未判定），不由这里写一个秒数。所以这里没有时钟、没有 sleep、也没有把一个时长
交给任何超时参数 —— 每条等待的原语都在它自己的 docstring 里写清"等的是什么、把哪两种结局分开"。

这个文件**不是**判据模块（没有用例、不进任何档），所以它自己不带窗口声明。
"""


import ast
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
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
#: run / run_script 答案里 logs 那一格的意思（会话账的新行，不再是命令日志的新行）；/6 动的是两处形状
#: —— 会话状态少一格（从前那一格说"这个宿主有没有窗口"）、窗口读数从普通答案搬进按需块（另起一条
#: op，与 widgets / phases 同族），而端口状态多一格说清这台宿主服务哪些请求。
PROTOCOL = "mmdm.control/6"
#: 注入：让「模态挡着」这个局面能被**无头**驱动（产品里那一个 $MMDM_CONTROL_PORT_MODAL）。
#: 值是那个注入出来的模态对话框自己关掉之前挂多久（毫秒）—— 无头下没有用户去按它。
MODAL_INJECTION = "MMDM_CONTROL_PORT_MODAL"
#: 注入（load 族票 07）：让"这一刻那条长活真的在飞"这个**前提按构造开出来**（产品里那一个
#: $MMDM_EXPORT_HOLD）：一次导出停在它的**第一条帧进度边界**上，直到判据写下 <dir>/go。它是**信号，
#: 不是钟**（那条缝自己不看钟、不设界），判据读的是那个目录里出现的路径，判的是一件可判的事。
EXPORT_HOLD_INJECTION = "MMDM_EXPORT_HOLD"
#: 那条缝那两个名字（load 族票 07 的契约）：产品在停住**之前**写下的是 <dir>/held（"这一刻它真的在
#: 飞"的字据），判据写下的是 <dir>/go（"走"）。它们与读/写它们的那几样住在下面那一节（用它的不止
#: 一份判据模块）。
EXPORT_HOLD_HELD = "held"
EXPORT_HOLD_GO = "go"
#: 前提没满足时判词里点名的那一句（票 08）：红了要能点名"前提没满足"，不是"产品坏了"。
PREMISE_NOT_MET = "the premise was not met"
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

#: 慢读者**开头**那几块：每读一块之前先等端口自己走完一拍（票 05 把"这条答案跨了不止一拍"这条前提
#: 按构造开出来的那一半，见 Port.ask_slow 的 docstring）。为什么不是每一块都等：每一等就是线那一侧一个
#: 轮询间隔（实测 ~50 ms），4 MB 那条答案等下来要几十秒，而产品自己对"答案写不出去"有一条**自报**的
#: 限额（`limits.send_timeout_ms` = 10 s）—— 到点它就把连接收了（实测：每一块都等的版本只写出去
#: 835584 字节就被收了，那条判据要的"整条答案"根本到不了）。所以只构造这个事实本身，剩下的照常快读。
GATED_CHUNKS = 3

#: 端口那一处调用「唯一的执行器」的那一行（与控制台、脚本入口共用同一份实现）。
EXECUTOR_CALL = "runner.run(code)"
EXECUTOR_TYPE = "mmdm::ScriptInterpreter"
EXECUTOR_BINDING = "set_session_access("


#: 那几条**按需**的只读 op：它们各自答一块读数，而那一块只在那条请求的答案里。
#:   活控件读数（声明表 control_port_widget_fields()）、分相累计（control_port_phase_fields()）、
#:   窗口读数（control_port_window_fields()）。三块都**不在**每一封普通答案里：读它们要钱。
WIDGET_OP = "widgets"
PHASES_OP = "phases"
WINDOW_OP = "window"
#: 窗口读数那一块里那几格（引号里是窗口自己那份活读数，不是缓存的一份）。
WINDOW_FIELDS = ("width", "height", "event_polls", "served", "dropped", "modal", "statusbar",
                 "statusbar_port")
#: 它答案里那一块活控件读数，以及那一块里的两半。「交了几次」是**两本账**：有人点名那几次，与
#: 控件自己那一对像素变了（同一份会话状态按另一对宽高比重装）那几次。
WIDGET_FIELDS = ("handovers", "geometry_handovers", "viewport", "timeline")
#: 视口那几格：它手上那一批的身份 / 内容摘要 / 实例数 / 相机矩阵，外加**两对像素** ——
#: 控件此刻自己那一对（pixel_*）与那一批是拿哪一对装配的（batch_*）。两对相等 = 这一批配得上它自己的像素。
WIDGET_VIEWPORT_FIELDS = ("frame", "identity", "batch_sha256", "instances",
                          "camera_matrix_sha256", "pixel_width", "pixel_height",
                          "batch_width", "batch_height")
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


def exchange(port, payload, half_close=False):
    """仓里那**一个**裸 socket 客户端的形状：连上、发"请求 + NUL"、**不半关**、读到 EOF。-> bytes

    等的事件：**对端把它那一半关掉**（recv 读到 0 字节 —— 端口回完即关那条路的收尾点）。它把两种
    结局分开：那条答案整条写出来之后端口把这条连接收了（手里是全部字节） / 端口在答案写完之前就走掉
    或把这条连接收了（手里只有这些，由调用方按那几分字节判）。

    票 01 / ADR-0034：请求的结束就是那个 NUL 字节。半关（shutdown(SHUT_WR)）只是端口接受的**另一种**
    结束方式，它会把这条等待答案的连接送进"半关 + 空闲"那个状态 —— 而这台机器/这套环境会在 120.0 s
    把它拆掉，长活的答案就丢在那里（端口自己照跑到底、照记 delivered）。所以默认**不半关**。
    half_close 这条开关留着，只给那条专门判"半关也算说完话"的用例（ask_halves(half_close=True)）。

    票 05：连接与每一次 recv 都**不设界**（这条连接上没有 socket 超时）—— 那条答案永远不来时，结局是
    runner 那道停滞检测（整块记未判定），不是"过几秒放弃"。
    """
    sock = socket.create_connection(("127.0.0.1", port))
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


def send_and_stay_silent(port, body):
    """发一条请求，**不读答案**就把那条连接关掉（close 送出去的是 FIN）。-> None

    等的事件：没有 —— 它只做两件事：把那条请求整个写出去、然后关掉这条连接（FIN）。它把两种结局
    分开：调用方走掉**而答案还没被读** ⇒ 端口那一侧的 peek 读到 0 字节、这条请求被标成"没人要的" /
    调用方还挂着 ⇒ 端口照旧把答案写出来。

    "端口**什么时候**读到那条请求"不是这个原语能等的东西：请求的字节在 sendall 返回时就已经在端口的
    接收缓冲里了。判"它被读到了"要读**产品自报**的那几格（queue.depth / control.abandoned），那是
    调用方的判据 —— 所以票 05 没有在这里留一个"睡一会儿让它读完"的数（那是这台机器忙不忙的镜像）。

    票 05 那张判据的前提就是这个"不读"：收缓冲里若留着字（哪怕只有一句拒绝）再关，系统送出去的会是
    RST，而端口那一侧的 peek 读的是 FIN（读到 0 字节）。
    """
    sock = socket.create_connection(("127.0.0.1", port))
    try:
        sock.sendall(body.encode("utf-8") + b"\x00")
    finally:
        sock.close()


# ============================ 那条按住缝：把"某件事正在飞"按构造开出来 ============================
#   它是**信号，不是钟**（契约住在 src/session/app_session_load.cpp 与 tests/test_139）：判据把
#   $MMDM_EXPORT_HOLD 指到一个目录上，那一次导出就在它的**第一条帧进度边界**上写下 <dir>/held 并
#   停住，直到判据写下 <dir>/go（或者产品自己那条协作取消把它收掉）。下面这几样是读 / 写那份字据的
#   唯一一份实现 —— load 族票 08 拿它把那几条"抢时间窗"的前提改成**按构造**开出来。


def a_hold_dir(root, label):
    """这一条臂自己那份缝的目录 -> 路径（每次都从**空的**一份开始：上一次留下的 <dir>/go 会让这一跑
    按不住）。"""
    path = os.path.join(root, label)
    shutil.rmtree(path, ignore_errors=True)
    os.makedirs(path)
    return path


def hold_marked(root, name):
    """缝那份目录里有没有那一格（产品写下的字据 / 判据写下的门）。"""
    return os.path.exists(os.path.join(root, name))


def open_the_hold(root):
    """写下 <dir>/go：那条飞行走，而且**同一条进程里之后每一次导出**都直接过去。

    要再按住同一条进程里的下一次导出就把它删掉（rearm_the_hold）—— 那条缝一次只按一次。
    """
    with open(os.path.join(root, EXPORT_HOLD_GO), "w", encoding="utf-8") as handle:
        handle.write(EXPORT_HOLD_GO)


def rearm_the_hold(root):
    """把 <dir>/go 删掉：同一条进程里的**下一次**导出又会被按住。"""
    path = os.path.join(root, EXPORT_HOLD_GO)
    if os.path.exists(path):
        os.remove(path)


def the_ports_own_status(port):
    """"问这条控制端口一次 status" -> 一个零参回调（park_the_flight / wait_for_a_reading 要的形状）。

    这条请求是**控制类**的：它由端口那条线程当场答出，所以窗口线程被那条长活占住时照样答得出来。
    """
    return lambda: port.ask_json({"op": "status"})


def wait_for_a_reading(ask, satisfied):
    """等到**产品自己报的一份读数**满足 satisfied -> 那一份读数。

    ask 是"问一次"（一次 status：它由端口那条线程当场答，所以窗口线程被占住时照样答得出来）。
    等的事件全部是产品自报的那几格；不设界、不看钟、也不睡 —— 等多久由产品自己的行为决定，唯一那道
    界是 runner 的停滞检测（等不到的结局是**整块未判定**，不是在这里写一个秒数）。
    """
    while True:
        reading = ask()
        if satisfied(reading):
            return reading


def queue_facts(reading):
    """一份答案里那几格（全部产品自报）-> (在跑的 op, 队里排着几条, 端口线程转过几格, 那条跑了多久)

    它把"此刻的局面"读成四个可判的数：control.running 点名的是哪条、queue.depth 排着几条、
    queue.polls 是**端口线程自己**的 tick 计数（窗口线程被占住时它照样在走）、
    control.running.running_ms 是那条在跑的已经跑了多久。
    """
    control = (reading or {}).get("control") or {}
    running = control.get("running") or {}
    queue = (reading or {}).get("queue") or {}
    return (running.get("op"), int(queue.get("depth", 0)), int(queue.get("polls", 0)),
            int(running.get("running_ms") or 0))


def park_the_flight(ask, root, request_answer, want_op=None, want_running_ms=0):
    """等"这一刻那条长活真的在飞"这个局面**按构造**开出来 -> 一份读数。

    等的事件（三样都看得见：两样是产品自报的、一样是产品自己写下的字据）：
      * 产品在停住**之前**写下了 <dir>/held（"这一刻它真的在飞"）；
      * control.running 点着那条请求（want_op 给了就要求是它）；
      * 那条请求**还没有答案**（request_answer 里还没有它）。

    不设界、不看钟。那条请求要是在这次等待里答了（那一跑跑完了 / 根本没停住），这份读数把
    answered_while_parked 置上 —— 由 parked_problems 点名"前提没满足"。
    """
    seen = {"held_path": os.path.join(root, EXPORT_HOLD_HELD), "held": False, "running_op": None,
            "running_ms": 0, "queue_depth": 0, "polls": 0, "answered_while_parked": False,
            "parked": False}
    while True:
        reading = ask()
        seen["running_op"], seen["queue_depth"], seen["polls"], seen["running_ms"] = queue_facts(reading)
        seen["held"] = hold_marked(root, EXPORT_HOLD_HELD)
        seen["answered_while_parked"] = "answer" in request_answer
        if seen["answered_while_parked"]:
            return seen
        enough = seen["held"] and seen["running_ms"] >= int(want_running_ms)
        if want_op is not None:
            enough = enough and seen["running_op"] == want_op
        if enough:
            seen["parked"] = True
            return seen


def parked_problems(seen, want_op=None):
    """「那一刻那条长活真的被按住了」这个前提成不成立 -> [点名的行]（空 = 成立）。

    判的是三样**可判事实**（不判时间）：①那条缝报出了自己（<dir>/held 在盘上）；②那一刻那条请求
    **还没有答案**；③端口自己那一格还点着它（control.running.op）。缺任何一条 = **前提没满足**
    —— 判词说的必须是这一句，不是"产品坏了"：这一刻压根没有一场飞行可以判。
    """
    problems = []
    if seen.get("answered_while_parked"):
        problems.append("%s: the request answered before the seam could hold it, so %s opened nothing "
                        "(the flight was already over)" % (PREMISE_NOT_MET, EXPORT_HOLD_INJECTION))
        return problems
    if not seen.get("held"):
        problems.append("%s: no %s appeared while that request was still unanswered, so %s opened no "
                        "window at all (nothing was ever in flight for this criterion to judge)"
                        % (PREMISE_NOT_MET, seen.get("held_path"), EXPORT_HOLD_INJECTION))
        return problems
    if want_op is not None and seen.get("running_op") != want_op:
        problems.append("%s: the port does not name that request as the one running (%r), so 'this thing "
                        "is really in flight right now' is not what was observed"
                        % (PREMISE_NOT_MET, seen.get("running_op")))
    return problems


def _warn_lines(lines):
    return [line for line in lines if "[WARN] control_port:" in line]


def port_warn_lines(port):
    """这台窗口自己 stderr 里那些**端口自己**写的警告。-> [行]

    启动时还会有别的警告（例如包内那份解释器回落那一行），它们不是这条线在说话 —— 判据只数自己这一族
    写出来的形状（`[WARN] control_port: …`）。
    """
    return _warn_lines(port.lines)


def await_port_warns(port, want):
    """等那几行警告顺着 stderr 那根管子到判据手里（等到 want 行）。-> [行]

    等的事件：**第 want 行** `[WARN] control_port: …` 出现（产品自己写在 stderr 上的那几行），或者
    那根管子关掉（这台窗口走了）。它把两种结局分开：那几行真的到了（交回够数的行，调用方断言即可过） /
    这台窗口到走都没写出来（交回手里这些，调用方的断言就红）。

    票 05：原来给的是"5 秒之内"（到点把手里那几行交回去）—— 等的是那几行自己出现，不是等一个秒数；
    等不到时整块由 runner 那道停滞检测记未判定。
    """
    port.wait_for_lines(lambda lines: len(_warn_lines(lines)) >= want)
    return port_warn_lines(port)


# ============================ 起窗口前环境是怎么定的（一处事实一处来源） ============================
#
#   窗口的环境是**写下来的**，不是从调用者那条 shell 继承的。理由就是这一族的病：窗口的几何 **跟着
#   界面语言走**（同一棵树：中文 1280x800，英文 1345x800 —— 英文的文案更长，Qt 不会把一扇窗压到它
#   布局的最小宽之下），而语言又跟着 QLocale::system() 走，后者跟着调用者的 shell 走。于是"你从哪个
#   终端跑这一趟"会决定判据的前提，进而决定颜色（见 docs/agents/test-disciplines.md §6 / ADR-0043）。
#
#   下面这张表就是那一处事实：名字 / 这一层给的值（None = 让它**不在**）/ 为什么。
#   Port 照它布置（window_environment），tests/test_92_control_port.py 那几条判据照它判 ——
#   "调用者那条 shell 换一种语言 ⇒ 同一个窗口"要有机器判据，不能靠人换终端。

#: 这一族窗口的**界面语言**。钉在中文，理由三条：
#:   ① 这个套件里读窗口的判据大多数读的是**像素与几何**（照片尺寸、视口那一对像素、窗口宽高），而
#:      布局宽度跟着文案长度走 —— 前提不许是"哪一种语言"，所以这一层写死一种。
#:   ② 钉在两种里**文案更短**的那一种（中文）：于是布局最小宽落在请求的 1280x800 之内，窗口的几何就是
#:      请求的那一对，一个不依赖字体度量的数。钉在英文上，窗口的宽就成了"文案有多长"的函数 —— 那是
#:      另一样机器上的东西（字体、DPI），正好又把前提交出去了。
#:   ③ 与仓里既有的窗口判据同一口径：读像素/几何的那几族（tests/test_62 / test_68）本来就自己把这一格
#:      钉成 zh；按语言分别判文案的那一族是 tests/test_82（它自己点名语言）。缺省钉在这里之后，
#:      "这个窗口说哪种话"有了**一处**答案，不再各模块各钉一次。
WINDOW_LANGUAGE = "zh"

#: 与它配套的那一格：QLocale::system() 读的是 locale 这一族（$MMDM_UI_LANG 是产品自己那个开关，locale
#: 是 Qt 的那个输入）。两条路钉成**同一种**语言，"这个窗口说哪种话"于是只有一个答案；而 locale 还会改
#: Qt 自己格的文字（日期、数字的分隔符），那同样能改掉面板的宽度 —— 所以它也在这里，不留给调用者。
WINDOW_LOCALE = "zh_CN.UTF-8"

#: 起窗口前这一层把环境**定下来**的那张表：(名字, 给的值 或 None 表示"不在", 为什么)。
#:   三列都是这一层的事实：谁想知道"这个窗口的环境是什么"，读这一张。
WINDOW_ENVIRONMENT = (
    ("MMDM_UI_LANG", WINDOW_LANGUAGE,
     "the UI language decides every label's width, and the layout's minimum width decides the window's"
     " geometry (the same tree is 1280x800 in Chinese and 1345x800 in English) - stated here, so that the"
     " caller's shell cannot pick it (see WINDOW_LANGUAGE for why Chinese)"),
    ("LANG", WINDOW_LOCALE,
     "QLocale::system() reads this family and the product asks it when $MMDM_UI_LANG is empty; it also"
     " formats the dates and numbers Qt renders itself, which moves panel widths too"),
    ("LC_ALL", WINDOW_LOCALE,
     "the same cell as LANG: LC_ALL outranks LANG for every category, so it is stated to the same value"
     " (otherwise a caller's LC_ALL silently overrides the LANG written above)"),
    ("MMDM_UI_LANG_CLICKS", None,
     "an injection the product reads as 'click the language button n times' - the caller's value would"
     " rewrite this window's language after it came up (absent = the product's own 0 clicks)"),
    ("MMDM_CONTROL_PORT_MODAL", None,
     "an injection (a modal dialog the product puts up itself): a criterion's own knob, never something"
     " this window may inherit"),
    ("MMDM_CONTROL_PORT_SEND_FAULT", None,
     "an injection (the wire thread's send() fails once per listed kind); read from the environment when"
     " that thread starts, so inheriting it would change this window's answers"),
    ("MMDM_EXPORT_HOLD", None,
     "the hold seam's directory: inheriting it would park some other run's export inside this window"),
    ("MMDM_FILE_DIALOG_ANSWERS", None,
     "the answer queue of the product's own dialogs: inheriting it would have this window answer asks"
     " that nobody made"),
    ("MMDM_DATA_MODE", None,
     "the portable data mode: it decides which data root this window reads (this layer states the cell"
     " below, per window)"),
    ("MMDM_DATA_DIR", None,
     "the same family: this layer states this window's own data root below, so the caller's must not"
     " survive"),
    ("QT_QPA_PLATFORM", "offscreen",
     "which platform plugin builds the window: offscreen here (a criterion that needs the pixels states"
     " 'windows' as its own knob). Inheriting the caller's value would decide whether this window has"
     " pixels at all"),
)


def window_environment(caller=None):
    """这一层交给窗口的那一份环境：调用者的环境 -> 上面那张表钉住 / 刷掉之后的那一份。-> {name: value}

    caller 是**调用者的 shell**（缺省就是跑这一趟的那一份 os.environ）；判"换个 shell 还是同一个窗口"
    的那条判据自己指名两个调用者各算一遍（tests/test_92_control_port.py）。

    Port 只用这一个函数，所以"这个窗口的环境是什么"只有一处答案：表里的每一格要么被钉成一个写下来的
    值，要么**不在**（不在 = 产品自己那个缺省，不是"调用者那台机器上的值"）。
    """
    environ = dict(os.environ if caller is None else caller)
    for name, value, _why in WINDOW_ENVIRONMENT:
        if value is None:
            environ.pop(name, None)
        else:
            environ[name] = value
    return environ


class Port(object):
    """驱动一个跑着的 mmdm_gui 窗口，它的控制端口就是被驱动的那一面。

    每个实例有自己的便携数据目录（$MMDM_DATA_DIR），所以端口文件、偏好开关与别的用例互不干扰；
    端口号由产品自己报（--port 0），判据从不假定某个固定端口是空的。

    这个窗口的环境是**写下来的**（见上面的 WINDOW_ENVIRONMENT / window_environment）：调用者那条 shell
    说的话不算，这一层说的话算 —— 一条用例自己的旋钮（env=）是最后一层，它赢过一切。
    """

    def __init__(self, argv=None, preference=None, env=None, label="port"):
        environment = gui_environment()
        self.data = os.path.join(TMP, label)
        _makedirs(self.data)
        if preference is not None:
            self.write_preference(preference)
        #   三层，按这个顺序：①调用者的 shell -> ②这一层写下来的那张表（window_environment）-> ③这一条
        #   用例自己的旋钮（env=）。判据不继承跑它那台机器上的注入、数据目录与语言：每一格都点名给或不给。
        environ = window_environment()
        environ["PATH"] = environment.qt_bin + os.pathsep + environ.get("PATH", "")
        environ["MMDM_DATA_DIR"] = self.data
        for name, value in (env or {}).items():
            environ[name] = value
        #   交给那个子进程的就是这一份（判据读它：这个窗口真的是拿这一份环境起来的）。
        self.environment = environ
        self.argv = list(argv if argv is not None else ["--port", "0"])
        self.proc = subprocess.Popen([environment.exe] + self.argv, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, cwd=ROOT, env=environ,
                                     text=True, encoding="utf-8", errors="replace",
                                     bufsize=1)
        self.lines = []
        self._lines_cv = threading.Condition()
        self._reader_done = False
        self._reader = threading.Thread(target=self._pump, daemon=True)
        self._reader.start()
        self.report = None
        self.listening = None
        self.port = None
        #   起跑这一等等的是**产品自己那行 [PORT]**（见 wait_for_lines），不设界：那个窗口到走都没报出
        #   端口来时这一格留 None，由用例自己判（原来是"120 秒之内没有就放弃"）。
        self.wait_for_lines(lambda lines: any(port_line_fields(line) is not None for line in lines))
        line = self._find_port_line()
        if line is not None:
            self.listening = line.get("listening") == "1"
            self.port = int(line.get("port", "0"))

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
    def ask(self, request):
        """发一条 JSON 请求（NUL 结尾），收一条 JSON 响应。-> dict

        等的事件：**那条答案的最后那个 NUL 字节到达**（或者端口把这条连接收了）。它把两种结局分开：
        端口整条答出来 / 端口没答就把这条连接收了（手里是 0 字节或半截 —— 由调用方判）。
        """
        payload = json.dumps(request).encode("utf-8")
        return self.ask_raw(payload)

    def ask_raw(self, payload, half_close=False):
        """发任意字节（NUL 结尾），收回**全部**字节（响应也以 NUL 结尾）。-> bytes

        形状只有一处实现（见 exchange）：默认**不半关**（票 01）。等的事件与那两种结局见 exchange。
        """
        return exchange(self.port, payload, half_close=half_close)

    def ask_json(self, request):
        """一条 JSON 请求的答案（形状见 ask）。-> dict"""
        body = self.ask_raw(json.dumps(request).encode("utf-8"))
        return json.loads(body.rstrip(b"\x00").decode("utf-8"))

    def ask_slow(self, request, chunk=4096, gated_chunks=GATED_CHUNKS):
        """一个**慢**读者：小块读、接收缓冲压到 2048，**开头 gated_chunks 块每块等端口走完一拍**。-> bytes

        等的事件：**端口自己又走了一拍** —— 每读一块（开头那几块）之后先问它一条 `status`：那是控制类
        请求，由端口那一条线程当场答出，它答得出来就说明线那一侧又转了一轮（产品自报的事实，不是睡一段）。
        整条答案读完这件事则等最后一个 NUL 字节到达（或者对端把写的那一半关掉）。
        它把两种结局分开：这条答案**按构造**跨了不止一拍才发到判据手里（部分发送排队续写那条路真的走过） /
        这条连接上一次就写完了（那一档什么都没判到 —— 由那条判据自己读端口自报的轮询计数说清）。

        票 05：原来每块之间睡 1 ms。那一段量的是"这台机器当时忙不忙"（它只是**大概**让端口那一拍写不完，
        实测那条判据的地板是 2 而它在忙机器上才 3），所以它整个去掉；节拍改成等上面那个可判事件。
        为什么只有**开头**几块等：每一等就是线那一侧一个轮询间隔（实测 ~50 ms），每一块都等的版本在
        4 MB 那条答案上要几十秒，而产品自报的 `send_timeout_ms`（10 s）到点就把连接收了 —— 实测它只
        写出去 835584 字节（那条判据要的"整条答案"根本到不了）。gated_chunks=0 就是不设这个节拍（量它
        的余量用）。
        接收缓冲那条 2048 是**这条连接自己**的形状（一次读完的话 socket 缓冲就能把几 MB 收完 ⇒ 判据扫的
        是个空）。
        """
        sock = socket.create_connection(("127.0.0.1", self.port))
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
                if len(chunks) <= gated_chunks:
                    self.ask_json({"op": "status"})
        finally:
            sock.close()
        return b"".join(chunks)

    def silent_client(self, payload=b""):
        """连上但**什么都不发**（判客户端超时用）。-> bytes（读到 EOF 为止）

        等的事件：端口对"这条连接没送来一条完整请求"给出的那句**具名拒绝**到达、然后它把连接关掉
        （recv 读到 0 字节）。它把两种结局分开：那句拒绝整条到了 / 端口什么都没说就把这条连接收了
        （手里是 0 字节，调用方自己判）。
        """
        sock = socket.create_connection(("127.0.0.1", self.port))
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

    def ask_halves(self, request, half_close=False):
        """一条请求**分两半**发：第二半在端口**已经把这条连接判成超时**之后才发出去。-> (读到的字节, socket 错误或 None)

        等的事件：端口自己那句"这条请求没在限额内送达"的**具名拒绝到达**（那条连接上的字节，或者对端
        把它那一半关掉）。它把两种结局分开：请求在被判超时之前就送完了 ⇒ 这一臂拿不到任何拒绝（第二半
        根本不该等）；请求因为在限额内没送完而被具名拒绝 ⇒ 这一臂要的局面**按构造**成立，随后到的那些
        字节被读干丢掉、一个字都不跑。

        票 05：原来两半之间"睡一个比那条限额长的数"，赌的是"端口那边已经判过超时了"—— 那一段正是"这台
        机器忙不忙"的镜像。现在等的是一件可判的事：**那句拒绝本身**（产品自己报的）。所以第二半之后的
        写入失败不再算"那句拒绝没送到"（拒绝此时已经在判据手里；端口按它自己那道"无进展"的界把连接
        放掉，是它自己的收尾）。half_close 那一档在第二半之后再说一句"我说完了"（shutdown(WR)），于是
        端口那一边的收尾走的是对端关掉写的那一半那条路。
        """
        payload = json.dumps(request).encode("utf-8") + b"\x00"
        half = len(payload) // 2
        sock = socket.create_connection(("127.0.0.1", self.port))
        chunks = []
        failure = None
        try:
            sock.sendall(payload[:half])
            try:
                #   阻塞读（不设界）：等端口那句拒绝 —— 它到了，就说明这一刻这条请求只送来了一半。
                chunks.append(self.read_one_answer(sock))
            except OSError as exc:            # 裸 socket 错误照原样交出去（判据要抓的就是它）
                failure = exc
            if failure is None:
                try:
                    sock.sendall(payload[half:])
                    if half_close:
                        sock.shutdown(socket.SHUT_WR)
                    while True:
                        piece = sock.recv(65536)
                        if not piece:
                            break
                        chunks.append(piece)
                except OSError:
                    #   端口已经把这条连接收了：第二半到的是空处 —— 那正是这一臂要的"到得太晚"
                    #   （那句拒绝在上面那一次读里已经到判据手里了）。
                    pass
        finally:
            sock.close()
        return b"".join(chunks), failure

    @staticmethod
    def read_one_answer(sock):
        """在一条连接上读到**一条**以 NUL 结尾的答案（读到就返回，不读到 EOF）。-> bytes

        等的事件：那条答案的最后一个 NUL 字节到达（或者对端把它那一半关掉 ⇒ 手里这些就是全部）。
        它把两种结局分开：这一条答案整条到了 / 对端在答案写完之前把这条连接收了（手里是 0 字节或半截）。
        票 05：不设界（原来是"最多等 within 秒"）。
        """
        body = b""
        while True:
            piece = sock.recv(65536)
            if not piece:
                break
            body += piece
            if body.endswith(b"\x00"):
                break
        return body

    def close(self):
        """收掉这台窗口。-> None

        等的事件：**这个进程真的走掉了**（terminate 之后等它退出），随后 stdout 那根管子关掉（那一条
        读线程跟着走完）。它把两种结局分开：它走了（这台窗口不再占着那几个数据根与端口号） / 它没走
        （那一块由 runner 那道停滞检测记未判定，不在这里写一个秒数）。
        """
        try:
            self.proc.terminate()
        except Exception:      # noqa: BLE001 —— 关掉自己起的进程：已经不在了就不算失败
            pass
        self.proc.wait()
        self._reader.join()

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()
        return False

    def wait_for_lines(self, predicate):
        """阻塞到 predicate(lines) 为真 —— 或者 stdout 那根管子关掉（这台窗口走了）。-> 那一次的真假

        等的事件：**stdout 上又来了一行**（产品自己印的），或者那根管子关掉（不会再有行了）。它把两种
        结局分开：predicate 说的那件事真的出现了 / 这台窗口到走都没印出来（交回 predicate 在手里这些
        行上的取值，由调用方判）。票 05：不设界 —— 那一行永远不来时，整块由 runner 那道停滞检测记未判定。
        """
        with self._lines_cv:
            while True:
                if predicate(self.lines):
                    return True
                if self._reader_done:
                    return predicate(self.lines)
                self._lines_cv.wait()

    def _pump(self):
        try:
            for line in self.proc.stdout:
                with self._lines_cv:
                    self.lines.append(line.rstrip("\n"))
                    self._lines_cv.notify_all()
        except Exception:      # noqa: BLE001 —— 管道关了就是读完了
            pass
        finally:
            with self._lines_cv:
                self._reader_done = True
                self._lines_cv.notify_all()

    def _find_port_line(self):
        for line in self.lines:
            fields = port_line_fields(line)
            if fields is not None:
                self.report = fields
                return fields
        return None

    def wait_for(self, count):
        """等到 stdout 上出现第 count 行 [PORT]（偏好开关那一档里它打印 listening=0）。-> bool

        等的事件：第 count 行 `[PORT]` 出现（见 wait_for_lines）。它把两种结局分开：那几行真的到了 /
        这台窗口走了、那几行从来没印出来。
        """
        return self.wait_for_lines(
            lambda lines: len([line for line in lines if port_line_fields(line) is not None]) >= count)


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
                     "MMDM_CONTROL_PORT_SEND_FAULT", "MMDM_CONTROL_PORT_MODAL",
                     "MMDM_EXPORT_HOLD"):
            environ.pop(name, None)
        environ.update(env)
    #   票 05：这一跑**不设界** —— 等的是"这条命令真的跑完"（它自己的退出码就是读数）。跑不完的结局
    #   由 runner 那道停滞检测给，不由这里写一个秒数。
    proc = subprocess.run([os.path.join(ROOT, "build", "mmdm.exe")] + list(argv),
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=ROOT, env=environ)
    return proc


def setUpModule():
    _makedirs(TMP)


#: 「谁改编辑数据」只问注册表自己的报告（--api-json 那一份）：判据里不另抄一份名单。
def operator_declarations():
    proc = run_cli("--api-json")
    if proc.returncode != 0:
        raise AssertionError("--api-json does not run (rc=%d): %s"
                             % (proc.returncode, fold(proc.stdout + proc.stderr)))
    return {entry["name"]: entry for entry in json.loads(proc.stdout)["operators"]}
