#!/usr/bin/env python3
"""第一台没有窗口的宿主：起 / 问 / 收，以及这条路上没有 Qt（票 03）。

判的是什么（票面第 5 条那一条判据）：点明"起会话"起一台**后台宿主** => 终端立刻返回、印出端口与
pid => 经控制端口问一次（端口状态 + 一条算子；答案里那一块**会话状态**是共享那一份渲染）=> 把它
收掉。整条路只起 mmdm.exe，一个 Qt 进程都不起。

**一条臂一个数据根**：宿主的生死那一条契约说"一个便携数据根上至多一台宿主"，于是本模块每一条
真的起宿主的臂都拿到**自己那一份**数据根（$MMDM_DATA_DIR 指到 build/test-tmp 下它自己那个目录）。
这不是为了绕开那条契约：反过来，两条臂共用一份根时，第二条"起会话"会被**具名拒绝**（那是契约本
身），而这里判的是起 / 问 / 收这条路，不是"谁先占住那份根"。让宿主退也**不带端口号** —— 哪一台由
它自己写下的那份端口文件说（同一份根上只有一台，所以"问谁"只有一种读法）。

成对交付（docs/agents/test-disciplines.md §1）—— 正控 + 每条都有自己的反证：

* 正控：TheWholePathTest 的每一条读数都取自**一次真的起-问-收**（同一个宿主、同一个端口、同一条
  连接形状），它绿 = 这条路走通了；
* 反证（每条都点名判什么 / 期望什么 / 实际拿到什么）：
  - "父进程有界等待"：让子进程**不发布**端口号（$MMDM_SESSION_HOST_PUBLISH=silent，与
    $MMDM_CONTROL_PORT_SEND_FAULT 同族的注入）=> 父进程必须报"什么都没发生"（rc=2、stdout 一个
    字都没有）并且**把那台刚起的子进程收掉**（它报出来的那个 pid 不在了、那个端口没人答应）；
  - "让它退"：让那条 quit **只答不退**（$MMDM_CONTROL_PORT_QUIT_FAULT=answer-only）=> stop 必须
    报"跑了但判定否"（rc=1），而不是"走了"（这证明"它真的走了"不是听那封答案自报的）—— 而且那一份
    端口文件**一个字节都不许动**：那一台上还有人听着，它是下一个人的唯一凭据；
  - "它真的没起窗口"：这台上那台宿主进程的**映像名**必须是 mmdm.exe，而且它**加载的模块**里一个
    Qt6* 都没有（同一个读数在自己那个 python 进程上必须答出 python.exe 与一列模块 —— 否则这条
    读数是空转的）；
  - 库图那一对（判据自己的正反控都在这一模块里，不另起进程）：mmdm.exe 的链接行里 Qt 0 命中，
    而 mmdm_gui.exe 的链接行里**有** Qt6Core/Gui/Widgets（同一个判定函数喂给它必须红并点名）；
  - "起会话不作算子"：三条手势名不许出现在注册表那**一份**出口里（同一个读数对 version 这个真
    算子必须答"在"）；
  - "收尾只收自己起的那一个"：把凭据上的号交给一个**别的**健康宿主（构造出"那个号已经被回收给
    别人"那一刻）⇒ 收尾什么都不做、它活下来、它的答案照样送达（旧形状下这一条红：那一枪打在它
    身上，它的答案就没了）；同一处的正控是"凭据指的就是它自己那一个时，这条路真的把它收掉"，以及
    "同一份凭据收第二遍"与"没有一点凭据"这两格都**什么都没做**（拒绝，而不是猜）—— 第二遍那一格判的
    是**承诺**（不许有第二次动手），三种"什么都没做"的结局（那个号不在了 / 归别人了 / 那具尸体拒绝被
    终止）各自点名、各自算没动手（票 09：那具尸体还在不在由同机别人手里的句柄决定）；
  - "那个号一直被握着，直到这一条臂不要它"（票 09）：老形状（free_port()：先占住、放掉、过一会儿
    才把号交给子进程）中间那一段"号是空的"窗口里，同机的别人正好能把号拿走 ⇒ 判据读到的可能是别人
    的进程。现在号只从两个**自称握着它的入口**拿（a_dead_number / a_number_for_a_child），交出去
    那一下也要还在手里（hand_over 验不过就点名），放号只有 release；读数在
    TheNumberIsHeldUntilThisArmIsDoneTest。

不判什么（留给别的票）：

* 窗口那一跑的口径一个字不改（tests/test_92 那一族判的就是它）；
* 这台宿主上只有**界面层**答得出来的那两条（widgets / window）**不在它的表里**：那两条请求
  得到的是"没有这条请求"那句具名拒绝（它顺带报出这台宿主服务哪些请求），不是空值、也不是沉默的
  默认 —— 这里判的就是这一条（那句话与端口状态报出的那一格是同一处来源，逐条对账住在
  tests/test_134_the_port_declares_what_this_host_serves）；op=run_script 在表里，而且这一台上**真的
  跑**（对照臂：同一条在表里的请求是另一种结局，不是同一个）；
* **分相累计（op=phases）在这台宿主上答得出来**：它读的是会话那一侧那份累计账，一个视图都不碰
  —— 所以它是共享那一半里那条按需 op（与界面层那两条走同一条路，但不需要界面层）。这里判两样：
  ① 那一块真的回来了，八格的名字与**声明**里那八格逐条相同；② 那半格由窗口线程推进的相位
  （viewport_beat_present：交给窗口 + 画出去）读到的是 **0** —— 那个相位从来没跑过，那是诚实的
  读数，不是"在但拒绝"，也不是那一格被去掉了；
* 宿主的生死那三条（同一个数据根上至多一台、第二次发起点名拒绝并报出已有宿主的端口与 pid、陈旧
  端口文件按连一次问答判活之后清掉、让宿主退的时候清队列时每条排队请求各回一句具名拒绝）由
  tests/test_136_the_host_lives_once_per_data_root.py 判；这里判的只是**起 / 问 / 收**这条路，
  以及收掉它这一条手势的形状（它不带端口号）。

为什么不需要窗口冷启预算（tests/run_all_collect.py 的 WINDOW_COLD_START_BUDGETS）：本模块只起
mmdm.exe（上面"映像名 + 加载的模块"那一条就是"它不起窗口"会失败的那条路），一个 mmdm_gui.exe 都
不起 —— 所以它不写 WINDOW-MODULE 那一句声明、也不占预算表那一笔。它进**默认的快档**
（run_all_collect 的 rest 组），所以那张表里没有它的一行（档与理由就是这一段）。
"""
import contextlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from run_all import block  # noqa: E402 —— 块声明的唯一入口（ADR-0027：声明住在模块源码里）
import process_identity  # noqa: E402 —— 收尾那一条路（按身份收；只有这一处实现）
import tmp_root  # noqa: E402 —— 本模块的临时落点（build/test-tmp/，只有这一处实现）
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
#: 本模块那些数据根住哪里（一条臂一个子目录）。
TMP = tmp_root.tmp_dir("t133-windowless-host")
BUILD_DIR = os.path.dirname(MMDM)
NINJA = os.path.join(BUILD_DIR, "build.ninja")
COMPILE_COMMANDS = os.path.join(BUILD_DIR, "compile_commands.json")

#: 报出来那一行的形状（父子两行同一个形状，只有 verb 不同）：address / port / protocol / pid /
#: authentication（stop 那一行另有 exit_code 与 reason）。
SESSION_LINE = re.compile(r"^\[SESSION\] (?P<verb>[a-z]+) (?P<fields>.*)$")
#: 三条手势（产品那一份是 cli/session_host.cpp 的 kGestureNames；这里判的是"它们不作算子"）。
GESTURES = ("start", "stop", "host")
#: 那根管子上"宿主发布了端口号"那一行（父进程等的就是它）。
HOST_VERB = "host"
#: 宿主报出自己那一份端口文件（相对数据根；产品那份声明里那个名字）。
PORT_FILE_NAME = "control-port.json"
#: 时间界的读数：父进程等发布那个界（产品里 kStartWaitMs）与"子进程被收掉"要等的那一小会儿。
START_WAIT_MS = 5000
#: 连一个没人听的端口，这台机器上要 ~2 s 才回一个拒绝（不是立刻 RST）=> 判"没人答应"时界给宽一点。
PROBE_TIMEOUT_S = 10.0


def environment(**overrides):
    """一次调用的环境：**不继承**跑它那台机器上的那些注入与数据目录（每一格点名给或不给）。"""
    env = dict(os.environ)
    for name in ("MMDM_SESSION_HOST_PUBLISH", "MMDM_SESSION_HOST_CLAIM_HOLD",
                 "MMDM_CONTROL_PORT_QUIT_FAULT",
                 "MMDM_CONTROL_PORT_SEND_FAULT", "MMDM_CONTROL_PORT_MODAL",
                 "MMDM_EXPORT_HOLD",
                 "MMDM_DATA_DIR", "MMDM_DATA_MODE", "QT_QPA_PLATFORM", "MMDM_UI_LANG"):
        env.pop(name, None)
    for name, value in overrides.items():
        env[name] = value
    return env


def run_mmdm(*argv, env=None):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT,
                          env=environment() if env is None else env)


def a_data_root(label):
    """这一条臂自己的**便携数据根**（宿主的生死那一条契约里那个"一个数据根"就是这个目录）。

    每次从**空的**一份开始：这一跑里那些读数（起没起得来、那份端口文件在不在）读的都是它的内容，
    而上一跑留下的一份陈旧文件会让这一跑读成别的东西。
    """
    root = os.path.join(TMP, label)
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(root)
    return root


def published_file(data):
    """那一台宿主报出自己那份文件的路径：<数据根>/config/control-port.json。

    拼法照**产品那一侧**：数据根那一节是它自己那个（Windows 上是 '\'），后面两节由它拼上 '/'
    （窗口那一跑写的是同一条路）。判词要拿它与产品报出来的那一句对得上，所以这里逐字照它的拼法。
    """
    return data + "/config/" + PORT_FILE_NAME


def fold(text, limit=400):
    """一行摘要：判词里贴多行输出会被盖住，判据判了什么就看不见了。"""
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def session_lines(text):
    """stdout 里那几行 [SESSION] ... -> [{"verb": ..., "fields": {...}, "raw": ...}]

    fields 只按 "key=value" 切；reason 那一格带引号与空格，所以它会被切成几段（判据一个字节都不
    读它 —— 措辞不判）。
    """
    found = []
    for line in (text or "").splitlines():
        match = SESSION_LINE.match(line.strip())
        if match is None:
            continue
        fields = {}
        for piece in match.group("fields").split(" "):
            if "=" not in piece:
                continue
            key, _, value = piece.partition("=")
            fields[key] = value
        found.append({"verb": match.group("verb"), "fields": fields, "raw": line.strip()})
    return found


# ============================ 那个号：握着，直到这一条臂不再需要它（票 09） ============================


#: 产品的控制端口绑的那个地址（src/control/control_port_wire.cpp：只绑回环）。
LOOPBACK = "127.0.0.1"
#: 握住**要交给子进程去 bind** 的那个号时用的相邻回环地址（理由见 a_number_for_a_child）。
RESERVED_ON = "127.0.0.2"


class HeldNumber(object):
    """一个号 + 握着它的那一只 socket：从要它那一刻起被握着，直到这一条臂不再需要它（票 09）。

    要拿掉的是老形状（`free_port()`：bind(0) → close → 过一会儿才把号交给子进程）里那一段"号是
    空的、还没人接"的窗口：那一段里同机**任何人**（别的 checkout 的臂、别的程序）都能把这个号拿走，
    于是这一条臂读到的可能是**别人**的进程。两条纪律都落在这个对象上（不由调用点各自记着）：

    * **号在被交出去之前一直是握着的**：握着 = 在这个号上绑着自己一只 socket（**不 listen** ——
      这个号上因此没人答话，连上去被拒，与"从没被绑过"同形）；别人 bind 同一个号被系统拒（10048），
      系统的空闲号分配也不会把一个已经绑着的号发出去；
    * **交出去那一步说得出依据**：`hand_over()` 先验"这号还在我手里吗"（验不过就点名，绝不把一只
      空号丢出去）；而**交出去不松开**（那一刻这一条臂还在用它），放号的只有 release。

    号绑在哪个地址上由两个入口决定：谁都不许绑的那一档握在 127.0.0.1（产品判活探的正是这个地址），
    要交给子进程去 bind 的那一档握在相邻的 127.0.0.2（好让接手的那一台绑得上 127.0.0.1）。
    """

    def __init__(self, what, held_on):
        self.what = what
        self.held_on = held_on
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        #   系统给一个空闲的号，而这一下就把它握住（不 listen：这一只 socket 只负责"占着"）。
        try:
            self._socket.bind((held_on, 0))
        except OSError as exc:
            self._socket.close()
            raise AssertionError("no number could be held on %s (%s): every number this module uses is "
                                 "held on a loopback address - that is not a thing to skip"
                                 % (held_on, exc))
        self.number = int(self._socket.getsockname()[1])

    def still_held(self):
        """这个号此刻还在这一条臂手里吗？—— 判据只有一个读法（不读私有状态）：**再拿一次**。

        拿得到 = 这个号是空的（谁都可能已经把它拿走了）；被系统拒（10048）= 还握着。探针拿到的号
        立刻放回去（它只问一句，不真的要走）。
        """
        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            probe.bind((self.held_on, self.number))
        except OSError:
            return True
        probe.close()
        return False

    def hand_over(self, what):
        """把这个号交出去（交给一个子进程去 bind / 写进产品要读的那一份文件），**不松开**。-> number

        "号一直被握着，直到交出去"这条契约在这里是**更强**的那一档：交出去那一下它也不许是空的。
        验不过就点名 —— 那一刻同机的任何人都能把它拿走，而这一条臂会以为读到的是自己那一台。
        """
        if not self.still_held():
            raise AssertionError(
                "the number %d this arm was about to hand over to %s is no longer held: it was free, so "
                "anyone on this box (another checkout's arm, another program) could have taken it "
                "instead" % (self.number, what))
        return self.number

    def release(self):
        """这一条臂不再需要这个号：放掉它（之后它可以被任何人拿去 —— 那正是"不再需要"）。"""
        if self._socket is not None:
            self._socket.close()
            self._socket = None

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.release()
        return False


def a_dead_number(what):
    """一个**死的**号：这一条臂握着它，而这一条臂里谁都不许绑它（"这个号上没人"是**构造**出来的）。

    握在 127.0.0.1:<号> 上（产品判活探的正是这个地址：它连一次，答"没人"就是陈旧那一份）。旧形状
    把这个号放掉之后它是**空的**：同机的别人随时能把它拿走，那时产品这一次判活问到的就是别人了。
    """
    return HeldNumber(what, LOOPBACK)


def a_number_for_a_child(what):
    """一个**要交给子进程去 bind** 的号：从要它那一刻起一直握着它（子进程拿到它也不松开）。

    握在**相邻的那个回环地址**（127.0.0.2）上，而交给子进程的那一个绑的是 127.0.0.1 —— 两个地址
    各自独立，所以这个号在这一条臂手里一直"有人用着"：系统的空闲号分配不会把一个已经绑着的号发出去
    （本机实测：握住一个号之后连发四万个 bind(0)，走遍动态端口区间，它一次都没被发出来过），同机的
    别人因此拿不到它，而接手的那一台照样绑得上 127.0.0.1:<号>。

    为什么非换地址不可：同一个号在**同一个地址**上绑两次会被系统拒（10048）—— "一直握着"与"让接手
    的那一台绑得上"只能靠换地址同时成立。这是这一票的要害，不是随手写的怪招。
    """
    return HeldNumber(what, RESERVED_ON)


def exchange(port, payload):
    """一条请求一封答案：请求的结束就是那个 NUL 字节，客户端**不半关**（ADR-0034）。-> dict"""
    sock = socket.create_connection(("127.0.0.1", port))
    try:
        sock.sendall(payload + b"\x00")
        chunks = []
        while True:
            chunk = sock.recv(65536)
            if not chunk:
                break
            chunks.append(chunk)
            if b"\x00" in chunk:
                break
    finally:
        sock.close()
    body = b"".join(chunks)
    if not body:
        raise AssertionError("the port at 127.0.0.1:%d closed without answering" % port)
    return json.loads(body.split(b"\x00", 1)[0].decode("utf-8"))


def ask_the_port(port, request):
    return exchange(port, json.dumps(request).encode("utf-8"))


def port_answers(port):
    """那个端口还答不答应：连一次（连得上 = 还在答应）。"""
    try:
        sock = socket.create_connection(("127.0.0.1", port))
    except OSError:
        return False
    sock.close()
    return True


def tasklist(*argv):
    return subprocess.run(["tasklist", *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace").stdout


def process_row(pid):
    """那一个进程的一行（映像名 / pid / 会话 / ...）；它不在了 => None。"""
    out = tasklist("/FI", "PID eq %d" % pid, "/FO", "CSV", "/NH")
    for line in (out or "").splitlines():
        cells = [cell.strip().strip('"') for cell in line.split(",")]
        if len(cells) >= 2 and cells[1] == str(pid):
            return cells
    return None


def process_image_name(pid):
    """那个 pid 的**映像名**（不在了 => 空串）。"""
    row = process_row(pid)
    return row[0] if row else ""


#: "这一格是个模块名"的形状（tasklist 那一行的列数不固定，而模块那一串只有它是可以认的）。
MODULE_LIKE = re.compile(r"\.(dll|exe|pyd|ocx|sys|drv|whl|winmd)$", re.IGNORECASE)


def process_modules(pid):
    """那个 pid **加载的模块**（DLL 名一列）；不在了 => []。

    tasklist 那一行的列是按逗号切的，而列数随进程变（有的没有"会话 / 内存"那几列，内存那一格自己
    带逗号），所以这里从第一个**像模块名**的那一格开始收 —— 前面那几格是映像名 / pid / 会话 / 内存。
    """
    out = tasklist("/M", "/FI", "PID eq %d" % pid, "/FO", "CSV", "/NH")
    for line in (out or "").splitlines():
        cells = [cell.strip().strip('"') for cell in line.split(",")]
        if len(cells) < 3 or cells[1] != str(pid):
            continue
        names = [cell for cell in cells[2:] if MODULE_LIKE.search(cell)]
        return names
    return []


def await_gone(pid):
    """等那个进程真的不在（收掉子进程那条路的读数）。-> True

    票 06：等的事件就是**那个号不在进程表里**这件事，本身不设界 —— 等不到的结局由 runner 那道
    停滞检测收走（整块记未判定），不再是"过 10 / 15 / 20 秒放弃"。
    """
    while process_image_name(pid) != "":
        pass
    return True


class StartedHost(object):
    """--session start 起出来的那一台：父进程印出来的读数就是这一份。"""

    def __init__(self, line, env=None):
        self.line = line
        self.fields = line["fields"]
        self.port = int(self.fields["port"])
        self.pid = int(self.fields["pid"])
        #   收掉它那一条手势要问**同一份数据根**（那一台就是它写进那里的），所以这里记着它的环境。
        self.env = env
        #   收尾只收自己起的这一台：凭据记的是**它自己的创建时间**（在它自己的句柄上读到的），不是
        #   一个号 —— 那个号现在归谁，收尾那一侧说了不算。凭什么认为记下的那一刻那个号指的是它：
        #   这一行里的 pid 是**宿主自己**在它自己那根管子上报出来的（父进程原样转印），见
        #   src/cli/session_host.cpp 里 --session host 印的那一行。
        self.identity = process_identity.of(
            self.pid, witness="the host reported this pid itself on its own pipe (the start line)")

    def ask(self, request):
        return ask_the_port(self.port, request)

    def stop(self, **kwargs):
        """让这个数据根上那一台退：**不带端口号** —— 哪一台由那份端口文件说。"""
        kwargs.setdefault("env", self.env)
        return run_mmdm("--session", "stop", **kwargs)


@contextlib.contextmanager
def a_running_host(port=0, env=None):
    """起一台后台宿主，用它的读数；无论如何**保证它被收掉**（判据红了也不留一台在机器上）。"""
    proc = run_mmdm("--session", "start", "--port", str(port), env=env)
    started = None
    lines = [line for line in session_lines(proc.stdout) if line["verb"] == "start"]
    if proc.returncode == 0 and lines:
        started = StartedHost(lines[-1], env)
    try:
        if started is None:
            raise AssertionError(
                "--session start did not print a start line: rc=%d stdout=%r stderr=%r"
                % (proc.returncode, fold(proc.stdout), fold(proc.stderr)))
        yield started
    finally:
        if started is not None:
            #   先礼后兵：一次 stop（正常那一台就此走掉），再不行就**按身份**收掉自己起的那一台
            #   —— 一条判据红了不该在机器上留一台没人要的宿主，而"收谁"不许由"那个号现在是谁"
            #   决定（号会被回收给别人：那样收到的是别人刚起的那个健康子进程）。
            try:
                started.stop(env=env)
            except (OSError, subprocess.SubprocessError):
                pass
            process_identity.collect(started.identity)


# ============================ 这个模块自己起的那些进程（整条路不起窗口那一半读数） ============================
#
#   "整条路不起 Qt 进程"在这一侧要有一个**自己会红**的读数，而不是一句注释：数与 runner 自己数的那
#   一条是**同一个缝**（subprocess.Popen —— tests/run_all_worker.py 的 WindowColdStartCounter），
#   runner 那份记在结果文件的 [MODULE] ... window_cold_starts=N 上；这里再数一遍，是为了让这条判据
#   能在它自己那个进程里失败（结果文件是整跑那一侧的账，判据读不到它）。
#
#   数得到的是**本模块**起的进程（本模块一次都不起 mmdm_gui.exe）。"产品自己会不会偷偷起一个 Qt
#   进程"那半边由另外两条读数管着：宿主进程的映像名 + 它加载的模块（TheWholePathTest），以及
#   mmdm.exe 的链接行里 Qt 0 命中（TheLibraryGraphTest）—— 一个不链 Qt 的程序起不出 Qt 进程。

LAUNCHES = {}


class LaunchCounter(object):
    """本模块起的进程账：每一次 subprocess.Popen 按**映像名**记一笔（只数、不拦）。"""

    def __init__(self):
        self.real = None

    def note(self, argv):
        if isinstance(argv, (list, tuple)) and argv and isinstance(argv[0], str):
            name = os.path.basename(argv[0])
        elif isinstance(argv, str):
            name = os.path.basename(argv.split(" ")[0].strip('"'))
        else:
            return
        name = name.lower()
        LAUNCHES[name] = LAUNCHES.get(name, 0) + 1

    def install(self):
        real = subprocess.Popen
        counter = self

        class Counted(real):
            def __init__(self, *args, **kwargs):
                counter.note(args[0] if args else kwargs.get("args"))
                super().__init__(*args, **kwargs)

        subprocess.Popen = Counted
        self.real = real

    def restore(self):
        if self.real is not None:
            subprocess.Popen = self.real
            self.real = None


COUNTER = LaunchCounter()


def setUpModule():
    COUNTER.install()


def tearDownModule():
    COUNTER.restore()


def window_launch_problems(launches, least_cli_launches=5):
    """这一跑起过窗口进程吗（空列表 = 没有）。

    它同时要求**命令行那个程序真的起过几次** —— 否则"没有窗口"这句话落在一个什么进程都没起的账上
    是空转的（一份数不到东西的账，说它没看见谁都一样）。
    """
    problems = []
    windows = dict((name, count) for name, count in launches.items() if name.startswith("mmdm_gui"))
    if windows:
        problems.append("this path started a window process: %s" % windows)
    if launches.get("mmdm.exe", 0) < least_cli_launches:
        problems.append("this account saw only %s launch(es) of mmdm.exe (it wants at least %d): it is not "
                        "counting this path's own processes" % (launches.get("mmdm.exe", 0),
                                                               least_cli_launches))
    return problems


def declared_protocol():
    """这个端口该报的那个协议号：读**产品自己那份机读出口**（不在这里手抄一个版本号）。"""
    proc = run_mmdm("--api-json")
    if proc.returncode != 0:
        raise AssertionError("mmdm --api-json is not green (rc=%d): %s"
                             % (proc.returncode, fold(proc.stderr)))
    payload = json.loads(proc.stdout)
    return payload["control_port"]["protocol"]


#: 那八个相位里**由窗口线程推进**的那一格："交给窗口并画出去"那一半（常驻那一拍里把装配好的
#: 这一批交给视口控件、再真的画出去）。它的名字来自产品那份累计账（session/phase_ledger.h 里那
#: 一格），不是这里编的 —— 这一条判据要说的是：没有窗口的宿主上它读 0。
WINDOW_HALF_PHASE = "viewport_beat_present"


def declared_phase_names():
    """分相累计那一块**声明**的那几格名字（同一份机读出口，不在这里手抄那八个名字）。"""
    proc = run_mmdm("--api-json")
    if proc.returncode != 0:
        raise AssertionError("mmdm --api-json is not green (rc=%d): %s"
                             % (proc.returncode, fold(proc.stderr)))
    payload = json.loads(proc.stdout)
    return [str(row.get("name", "")) for row in payload["control_port"]["phase_fields"]]


def operator_names():
    """注册表里那些算子的名字（同一份机读出口）。"""
    proc = run_mmdm("--api-json")
    if proc.returncode != 0:
        raise AssertionError("mmdm --api-json is not green (rc=%d): %s"
                             % (proc.returncode, fold(proc.stderr)))
    return sorted(str(row.get("name", "")) for row in json.loads(proc.stdout)["operators"])


# ============================ 正控：一次真的 起 -> 问 -> 收 ============================


class TheWholePathTest(unittest.TestCase):
    """整条路：起一台后台宿主、经端口问一次、把它收掉。每条读数都取自**同一个**宿主。"""

    @classmethod
    def setUpClass(cls):
        cls.data = a_data_root("whole-path")
        cls._context = a_running_host(env=environment(MMDM_DATA_DIR=cls.data))
        cls.host = cls._context.__enter__()
        #   进程那两格读数必须在**它还活着**的时候取（下面那次 stop 之后这个 pid 就没了）。
        cls.host_image = process_image_name(cls.host.pid)
        cls.host_modules = process_modules(cls.host.pid)
        cls.my_image = process_image_name(os.getpid())
        cls.my_modules = process_modules(os.getpid())
        cls.status = cls.host.ask({"op": "status"})
        cls.ordinary = cls.host.ask({"op": "run_operator", "operator": "version"})
        #   这台宿主答不出的那两条界面层请求：它们**不在它的表里**（于是得到的是"没有这条请求"那句
        #   具名拒绝），读数在它还活着的时候取。
        cls.refusals = {op: cls.host.ask(request) for op, request in
                        (("widgets", {"op": "widgets"}),
                         ("window", {"op": "window"}))}
        #   对照臂：同一条**在表里**的请求（跑脚本那一半是共享的）在这一台上真的跑起来 —— 两种结局
        #   在这一模块里分得开（"不在表里"不是"这一台什么都不跑"）。
        cls.script = cls.host.ask({"op": "run_script", "script": "print(1)"})
        #   分相累计**不**在这里：它读的是会话那一侧那份累计账（一个视图都不碰），所以这台没有窗口的
        #   宿主上它答得出来 —— 上面那条 run_operator version 已经把会话来过的那几相推了至少一次。
        cls.phases = cls.host.ask({"op": "phases"})
        cls.stop_proc = cls.host.stop()
        cls.stop_lines = session_lines(cls.stop_proc.stdout)
        cls.pid_was = cls.host.pid
        cls.port_was = cls.host.port
        cls.gone = await_gone(cls.pid_was)
        cls.answers_after_the_stop = port_answers(cls.port_was)

    @classmethod
    def tearDownClass(cls):
        cls._context.__exit__(None, None, None)

    def test_the_start_line_carries_the_port_and_the_pid(self):
        fields = self.host.fields
        missing = [name for name in ("address", "port", "protocol", "pid", "authentication")
                   if name not in fields]
        self.assertEqual(missing, [], "the start line does not carry these fields: %s (line %r)"
                         % (missing, self.host.line["raw"]))
        self.assertEqual(fields["authentication"], "none",
                         "the start line says authentication=%r: this port has no authentication at all"
                         % fields["authentication"])
        self.assertTrue(1 <= self.host.port <= 65535,
                        "the printed port %r is not a port number" % fields["port"])
        self.assertGreater(self.host.pid, 0, "the printed pid %r is not a process id" % fields["pid"])
        self.assertEqual(self.host_image, "mmdm.exe",
                         "the process --session start printed (pid %d) is %r, not mmdm.exe: the host has "
                         "to be this program" % (self.host.pid, self.host_image))

    def test_the_port_status_agrees_with_what_start_printed(self):
        self.assertEqual(self.status.get("op"), "status")
        self.assertEqual(self.status.get("protocol"), declared_protocol(),
                         "status reports protocol %r while the machine-readable exit declares %r"
                         % (self.status.get("protocol"), declared_protocol()))
        self.assertEqual(int(self.status.get("port", 0)), self.host.port,
                         "status reports port %r while start printed %r"
                         % (self.status.get("port"), self.host.port))
        self.assertEqual(int(self.status.get("pid", 0)), self.host.pid,
                         "status reports pid %r while start printed %r"
                         % (self.status.get("pid"), self.host.pid))
        #   status 是**控制类**请求：它的答案不带任何会话读数（那几格在这条路上是"没有"）。
        self.assertNotIn("state", self.status,
                         "the status answer carries a state block: it is a control-class answer and reads "
                         "no session (%s)" % fold(json.dumps(sorted(self.status), ensure_ascii=False)))
        self.assertIn("control", self.status,
                      "the status answer carries no control block: that is where the port's own account "
                      "lives (%s)" % fold(json.dumps(sorted(self.status), ensure_ascii=False)))

    def test_the_ordinary_answer_carries_the_shared_session_state_block(self):
        self.assertTrue(self.ordinary.get("ok"),
                        "run_operator version is not ok on this host: refused=%r exit_code=%r refusal=%r"
                        % (self.ordinary.get("refused"), self.ordinary.get("exit_code"),
                           fold(self.ordinary.get("refusal") or "")))
        state = self.ordinary.get("state")
        self.assertIsInstance(state, dict, "the ordinary answer carries no state block: %s"
                              % fold(json.dumps(sorted(self.ordinary), ensure_ascii=False)))
        #   surface 说的是"哪条前端在问"（不是"有没有窗口"）：没有界面层的那台宿主交的仍是这个名字
        #   —— 这一格就是"两台宿主用的是同一份共享渲染"的读数（src/session/session_state_json.*）。
        self.assertEqual(state.get("surface"), "control_port",
                         "the state block says surface=%r; the windowless host's surface is still the "
                         "control port path's name" % state.get("surface"))
        #   会话状态那一份的形状由 operators/session_state.* 说了算：这里只点名几格**稳定**的格子
        #   （不在这里抄整张表 —— 那张表会变，而"少了一格"这件事由它自己那一族判据判）。
        for cell in ("has_session", "frame", "undo_depth", "preview"):
            self.assertIn(cell, state, "the state block is missing the %r cell: %s"
                          % (cell, fold(json.dumps(sorted(state), ensure_ascii=False))))

    def test_the_host_process_is_the_non_qt_program(self):
        """这条路上没有 Qt：宿主进程的映像名是 mmdm.exe，它加载的模块里一个 Qt6* 都没有。"""
        self.assertEqual(self.host_image, "mmdm.exe",
                         "the host process is %r, not mmdm.exe" % self.host_image)
        modules = self.host_modules
        self.assertTrue(modules, "this reading saw no module at all for pid %d: it would be silent about "
                                 "Qt either way" % self.host.pid)
        qt = [module for module in modules if module.lower().startswith("qt")]
        self.assertEqual(qt, [], "the host process loaded these Qt modules: %s" % qt)
        #   对照臂：同一个读数在**另一个**进程上必须答得出来（映像名与模块列表都不是空转的）。
        self.assertTrue(self.my_image.lower().startswith("python"),
                        "the same reading calls this test process %r" % self.my_image)
        self.assertTrue(any("python" in module.lower() for module in self.my_modules),
                        "the same reading found no python module in this test process: it is not really "
                        "enumerating modules")

    def test_the_phases_answer_is_read_on_a_host_with_no_window(self):
        """分相累计是**共享**那一半的一条按需 op：没有窗口的宿主上它照样答得出（它读会话那份账）。

        判的是"这一条真的转得动"：rc=0、那一块在、它的名字正好是**声明**里的那几格（不在这里手抄
        那八个名字），每一格是那两条读数（跑过几次 / 一共多少毫秒）。
        """
        self.assertIs(self.phases.get("refused"), False,
                      "phases was refused on a host with no window (%r): it reads the session's own"
                      " account and needs no view: %s"
                      % (self.phases.get("refusal") and "refused" or self.phases.get("exit_code"),
                         fold(self.phases.get("refusal") or self.phases.get("text") or "")))
        self.assertEqual(self.phases.get("exit_code"), 0,
                         "the phases answer is not green on this host: %r" % self.phases.get("exit_code"))
        block = self.phases.get("phases")
        self.assertIsInstance(block, dict, "the phases answer carries no %r block: %s"
                              % ("phases", fold(json.dumps(sorted(self.phases), ensure_ascii=False))))
        self.assertEqual(sorted(block), sorted(declared_phase_names()),
                         "the phases answer and the declaration do not name the same phases: %s"
                         % fold(json.dumps(sorted(block), ensure_ascii=False)))
        for name, cell in sorted(block.items()):
            with self.subTest(phase=name):
                self.assertIsInstance(cell, dict, "%s is not one reading: %r" % (name, cell))
                for field in ("calls", "ms"):
                    value = cell.get(field)
                    self.assertIsInstance(value, (int, float), "%s.%s is not a number: %r"
                                          % (name, field, value))
                    self.assertIsNot(value, True, "%s.%s is a boolean: %r" % (name, field, value))
                self.assertGreaterEqual(int(cell.get("calls", -1)), 0,
                                        "%s.calls is negative: %r" % (name, cell.get("calls")))

    def test_the_phase_that_only_the_window_thread_advances_reads_zero_here(self):
        """那半格由窗口线程推进的相位，在没有窗口的宿主上读到的是 **0** —— 诚实的一格。

        它不是"在但拒绝"，也不是从块里被去掉的：那个相位**从来没跑过**。控制臂（这一段读数不
        空转）：同一次读数里至少还有一格被推过 —— 上面那条 run_operator version 走的是会话那一侧
        的路，所以"全 0"这件事不可能是这条判据的成立方式。
        """
        block = self.phases.get("phases") or {}
        self.assertIn(WINDOW_HALF_PHASE, block,
                      "the phases block has no %r cell: %s" % (WINDOW_HALF_PHASE,
                                                               fold(json.dumps(sorted(block)))))
        moved = {name: int((cell or {}).get("calls", -1)) for name, cell in block.items()
                 if name != WINDOW_HALF_PHASE}
        self.assertTrue(any(calls > 0 for calls in moved.values()),
                        "not one session-side phase moved on this host, so 'the window half-cell is 0'"
                        " would be true of an idle account and judge nothing: %r" % (moved,))
        self.assertEqual(int((block.get(WINDOW_HALF_PHASE) or {}).get("calls", -1)), 0,
                         "the phase that the window thread advances reports %r calls on a host that has no"
                         " window at all: %r"
                         % ((block.get(WINDOW_HALF_PHASE) or {}).get("calls"), block.get(WINDOW_HALF_PHASE)))

    def test_a_request_that_is_in_the_table_really_runs_here(self):
        """对照臂：跑脚本那一半是**共享**的一半，这一台上它真的跑（不是"在表里但拒绝"）。

        它把"不在表里"这个结论与"这一台什么都不跑"分开：上面那两条的句子是"没有这条请求"，而
        这一条有它自己的结局（真的跑出一段 Python）。
        """
        #   那一格的名字（本宿主服务哪些请求）读的与 tests/test_134 的 SERVES_CELL 是同一个串。
        self.assertIn("run_script", self.status.get("ops") or [],
                      "this host does not say it serves run_script: %r" % (self.status.get("ops"),))
        self.assertFalse(self.script.get("refused"),
                         "run_script was refused on a host with no interface layer: %s"
                         % fold(self.script.get("refusal") or self.script.get("text") or ""))
        self.assertEqual(self.script.get("exit_code"), 0,
                         "run_script did not run on this host: %s" % fold(self.script.get("text") or ""))
        self.assertIn("1", (self.script.get("text") or ""),
                      "the script's own output is not in the answer: %s"
                      % fold(self.script.get("text") or ""))
        self.assertNotIn("no request op named", self.script.get("refusal") or "",
                         "run_script is answered as if it were not in the table: %s"
                         % fold(self.script.get("refusal") or ""))

    def test_the_ops_only_the_interface_layer_could_answer_are_refused_by_name(self):
        """票 04 之前的**最小且诚实**那一条：这一台答不出的那几条是具名拒绝，不是空值。"""
        for op, answer in sorted(self.refusals.items()):
            with self.subTest(op=op):
                self.assertIs(answer.get("refused"), True,
                              "%s was not refused on this host: exit_code=%r refusal=%r"
                              % (op, answer.get("exit_code"), fold(answer.get("refusal") or "")))
                self.assertEqual(answer.get("exit_code"), 2,
                                 "%s was refused with exit_code=%r (a refusal is 2)"
                                 % (op, answer.get("exit_code")))
                self.assertIn(op, answer.get("refusal") or "",
                              "the refusal line does not name %r: %s"
                              % (op, fold(answer.get("refusal") or "")))

    def test_stop_lets_the_host_go_and_it_is_really_gone(self):
        self.assertEqual(self.stop_proc.returncode, 0,
                         "--session stop is not green: rc=%d stdout=%r stderr=%r"
                         % (self.stop_proc.returncode, fold(self.stop_proc.stdout),
                            fold(self.stop_proc.stderr)))
        lines = [line for line in self.stop_lines if line["verb"] == "stop"]
        self.assertEqual(len(lines), 1,
                         "stop printed %d [SESSION] stop lines: %r"
                         % (len(lines), fold(self.stop_proc.stdout)))
        self.assertEqual(lines[0]["fields"].get("exit_code"), "0",
                         "the stop line says exit_code=%r: the judgement was that the host went down"
                         % lines[0]["fields"].get("exit_code"))
        self.assertEqual(int(lines[0]["fields"].get("port", 0)), self.port_was,
                         "the stop line names port %r while start printed %r"
                         % (lines[0]["fields"].get("port"), self.port_was))
        #   它真的走了：那个 pid 不在了，而且那个端口不再答应（这是读数，不是那封答案里的自报）。
        self.assertTrue(self.gone, "pid %d is still in the process list after --session stop"
                        % self.pid_was)
        self.assertFalse(self.answers_after_the_stop,
                         "127.0.0.1:%d still answers after --session stop: the host did not go down"
                         % self.port_was)


# ============================ 子进程自己阻塞着跑的那一条（内部那一条手势） ============================


class TheHostGestureTest(unittest.TestCase):
    """--session host 自己：原地阻塞着跑，收到一条具名的 quit 就退出（rc=0）。"""

    def test_the_host_blocks_and_a_named_quit_ends_it(self):
        #   这一跑要的那个号由**这一条臂**握着（票 09），交出去那一下还握着，而这一台宿主绑的就是它：
        #   老形状（free_port()：先占住、放掉、过一会儿才把号交给子进程）中间那一段"号是空的"窗口里，
        #   同机别人的臂正好能把这个号拿走。
        with a_number_for_a_child("the mmdm --session host this arm starts") as held:
            port = held.hand_over("the mmdm --session host this arm starts")
            #   这一台也写自己那一份端口文件（它就是这个数据根上的那一台宿主），所以给它自己一份根。
            proc = subprocess.Popen([MMDM, "--session", "host", "--port", str(port)],
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=ROOT,
                                    env=environment(MMDM_DATA_DIR=a_data_root("the-host-gesture")),
                                    text=True, encoding="utf-8", errors="replace")
            try:
                #   ① 它自己**原地**跑着：终端里再没有别的东西推进它，而端口开始答应。
                #   票 06：等的事件是**那个端口开始答应**，本身不设界（等不到由 runner 那道停滞检测
                #   收走）；进程在它答应之前就走了这条红路照旧。
                while not port_answers(port):
                    self.assertIsNone(proc.poll(), "the host process exited before its port answered")
                self.assertTrue(port_answers(port),
                                "the port %d never started answering while mmdm --session host was running"
                                % port)
                self.assertIsNone(proc.poll(), "the host answered and then exited on its own")
                #   ② 一条**控制类**请求结束它：答案是一整封（NUL 结尾、读得回来），然后它退出 rc=0。
                answer = exchange(port, b"{\"op\":\"quit\"}")
                self.assertEqual(answer.get("op"), "quit")
                self.assertEqual(answer.get("exit_code"), 0, "the quit answer says exit_code=%r"
                                 % answer.get("exit_code"))
                self.assertNotIn("state", answer,
                                 "the quit answer carries a state block: it is a control-class answer")
                self.assertEqual(proc.wait(), 0,
                                 "mmdm --session host exited with %r after a named quit" % proc.returncode)
            finally:
                if proc.poll() is None:
                    #   这一个是我们自己起的那一个：收它走**它自己那份句柄**（Popen 记着的那个），
                    #   不是按那个号去找（号可能已经被回收给别人了）。
                    proc.kill()
                    proc.wait()
                for stream in (proc.stdout, proc.stderr):
                    if stream is not None:
                        stream.close()


# ============================ 反证：父进程有界等待 ============================


class TheBoundedWaitTest(unittest.TestCase):
    """父进程有界等子进程发布端口号：超时就"什么都没发生"，并把那台刚起的子进程收掉。"""

    def test_the_timeout_says_nothing_happened_and_collects_the_child(self):
        #   反证：让子进程**不发布**端口号（那台宿主照旧绑着端口跑起来）。父进程那一边一个字节都
        #   不该说"成了"，而它必须把子进程收掉。那个号由**这一条臂**握到这一条测试结束（票 09）：
        #   子进程绑它之前别人拿不到它，子进程被收掉之后**也**拿不到 —— 所以最后那一条读数（"没人
        #   再答应"）读的是**那个子进程**有没有走，不是"同机别人有没有正好捡走这个号"。
        with a_number_for_a_child("the silent host --session start spawns") as held:
            port = held.hand_over("the silent host --session start spawns")
            env = environment(MMDM_SESSION_HOST_PUBLISH="silent",
                              MMDM_DATA_DIR=a_data_root("bounded-wait"))
            proc = run_mmdm("--session", "start", "--port", str(port), env=env)
            self.assertEqual(proc.returncode, 2,
                             "the bounded wait timed out and --session start reported rc=%d (a refusal "
                             "is 2): stdout=%r stderr=%r"
                             % (proc.returncode, fold(proc.stdout), fold(proc.stderr)))
            self.assertEqual(proc.stdout.strip(), "",
                             "nothing happened yet the parent printed %r" % fold(proc.stdout))
            self.assertIn("did not publish its port", proc.stderr,
                          "the refusal line does not say what happened: %s" % fold(proc.stderr))
            self.assertIn(str(START_WAIT_MS), proc.stderr,
                          "the refusal line does not say the bound it waited: %s" % fold(proc.stderr))
            self.assertIn("nothing was done", proc.stderr,
                          "the refusal line does not say that nothing was done: %s" % fold(proc.stderr))
            #   那台刚起的子进程被收掉了：它报出来的那个 pid 不在了，那个端口也没人答应。
            match = re.search(r"host process (\d+)", proc.stderr)
            self.assertIsNotNone(match, "the refusal line does not name the pid it collected: %s"
                                 % fold(proc.stderr))
            victim = int(match.group(1))
            self.assertTrue(await_gone(victim),
                            "the host process %d the parent said it killed is still in the process list"
                            % victim)
            self.assertFalse(port_answers(port),
                             "127.0.0.1:%d still answers after the timed-out start: the child was not "
                             "collected (this arm holds that number for the whole test, so nobody else "
                             "could have been given it: whoever answers here is a listener of that child "
                             "that outlived it)"
                             % port)


# ============================ 反证：让它退 那一条 ============================


class TheQuitReallyGoesTest(unittest.TestCase):
    """反证：让那条 quit 只答不退 => stop 必须报"跑了但判定否"，而不是听信那封答案。"""

    def test_an_answer_only_quit_reads_as_ran_but_judged_no(self):
        data = a_data_root("quit-really-goes")
        env = environment(MMDM_CONTROL_PORT_QUIT_FAULT="answer-only", MMDM_DATA_DIR=data)
        with a_running_host(env=env) as host:
            proc = host.stop(env=env)
            self.assertEqual(proc.returncode, 1,
                             "with an answer-only quit, --session stop reported rc=%d (it ran and the "
                             "judgement is no = 1): stdout=%r stderr=%r"
                             % (proc.returncode, fold(proc.stdout), fold(proc.stderr)))
            lines = [line for line in session_lines(proc.stdout) if line["verb"] == "stop"]
            self.assertEqual(len(lines), 1, "stop printed %d stop lines: %r"
                             % (len(lines), fold(proc.stdout)))
            self.assertEqual(lines[0]["fields"].get("exit_code"), "1",
                             "the stop line says exit_code=%r while the process code is 1"
                             % lines[0]["fields"].get("exit_code"))
            #   那台宿主**还在**（它答了，但没人让它退）：这一条读数就是上面那个 1 的来源。
            self.assertTrue(port_answers(host.port),
                            "127.0.0.1:%d stopped answering although the quit was only answered"
                            % host.port)
            self.assertTrue(process_image_name(host.pid),
                            "pid %d is gone although the quit was only answered" % host.pid)
            #   它那一份端口文件也**不许动**：那一台上还有人听着，它是下一个人的唯一凭据。
            self.assertTrue(os.path.isfile(published_file(data)),
                            "the port file of a host that is still up was removed: %s"
                            % published_file(data))
            #   收拾：这一条臂里那台宿主不听 quit，所以判据自己把它收掉（teardown 那条路也一样）——
            #   按**身份**收：它还活着，凭据上那一个就是它，所以这一枪真的发得出去（这一格同时是
            #   "收尾这条路能动"的正控：喂给它的要是别人的号，它什么都不做）。
            outcome, why = process_identity.collect(host.identity)
            self.assertEqual(outcome, process_identity.COLLECTED,
                             "the host was not collected by identity after the answer-only arm (%s): %s"
                             % (outcome, why))
            self.assertTrue(await_gone(host.pid),
                            "pid %d could not be collected after the answer-only arm" % host.pid)


# ============================ 收尾：只收自己起的那一台 ============================


#: 同一份凭据收**第二次**时"什么都没做"的三种结局，各自点名（票 09）。值 -> 那一刻具体是什么。
#: `collect` 的契约只有一条：**只有 COLLECTED 意味着动了手** ⇒ 表外的一律算动了手（这一条判据
#: 不许被放宽成"随便一个非 COLLECTED 就算没动手"）。
NOTHING_WAS_DONE_THE_SECOND_TIME = {
    process_identity.GONE: "that number is not in the process list any more (the corpse was reaped too)",
    process_identity.SOMEONE_ELSE: "that number now belongs to another process (its creation time does not "
                                   "match the record), so nothing was touched",
    process_identity.UNKNOWN: "the handle opened and the creation time matched, but the one thing left to "
                              "do (terminating that process object) was refused, so nothing was done",
}


def second_collection_problems(outcome, why, record):
    """同一份凭据收第二次的结局 -> [问题]（空 = 什么都没做，合格）。-> [str]

    票 09：判的是**承诺** —— 第二次收**不许有第二次动手**。"什么都没做"有三种具名形状（见上表）：
    那个号不在了 / 那个号归别人了 / 那具尸体拒绝被终止 —— 各自点名、各自算"没动手"；表外的一律算
    动了手（含真的收了它那一种），判词里点名那三种到底是什么。
    """
    if outcome in NOTHING_WAS_DONE_THE_SECOND_TIME:
        return []
    named = ", ".join("%s (%s)" % (value, text) for value, text in
                      sorted(NOTHING_WAS_DONE_THE_SECOND_TIME.items()))
    return ["the second collection answered %r (%s), which is not one of the three shapes of 'nothing was "
            "done' (%s): the record was %s" % (outcome, why, named, record.described())]


class TheCollectionIsBoundToTheProcessTest(unittest.TestCase):
    """收尾只许收**自己起的那个进程**：那个号被别人接手之后，那一枪必须不发。

    "按裸 pid 收尾"这件事的形状：收谁只由"那个号现在是谁"决定 —— 进程退出之后那个号会被立刻
    回收，于是那一枪会落在**别人刚起的**一个健康子进程上，它的答案就此永远不会到（读数见票面与
    `build/test-tmp/pidfix/` 那两份锤子）。这一条判的是**行为**（那个不该被收的进程活下来了、
    它的答案照样送达），不判"代码里写了什么"。

    成对交付：
      * 正控：凭据指的确实是它自己那一个时，这条路真的把它收掉（不然"什么都没收"也是绿的）；
      * 反证：凭据上的那个号现在由**别人**占着 ⇒ 收尾什么都不做，而别人的答案照样送达。

    反证里那个局面是**构造**出来的，构造用的两份东西都是真的：一份是我们起过、已经走掉的那个
    进程的凭据（号 + 它在自己句柄上被读到的创建时间），另一份是一个真的、刚起的健康宿主 ——
    "号被回收给别人"在收尾这一侧的读数恰好就是这一对：那张凭据上的号与它记下的创建时间对不上了。
    """

    def test_the_collection_collects_the_host_it_recorded(self):
        """正控：凭据上那一个还活着时，这条路真的把它收掉；**同一份凭据收第二次**不许再动手。

        票 09（census 的「补记」）：第二半原来判的是"再收一次必须答 GONE"。那件事由**内核里那具尸体
        还有没有别人握着句柄**决定：进程退出之后，只要跑档位那一份 Popen / 作业对象 / 同机别的读者还
        攥着它，同一个号仍然开得动、创建时间仍然对得上，代码于是走到 TerminateProcess 那一格，拿到
        WinError 5 ⇒ 答案是 UNKNOWN（快档 -j 8 上就是这么红的）。这条判据的结论原来由"那具尸体当时
        还在不在"决定 —— 一个**借来的**资源（同机别人的句柄）。

        现在判的是**承诺**：第二次收**不许有第二次动手**，而"什么都没做"的三种具名结局
        （GONE / SOMEONE_ELSE / UNKNOWN-因为那一枪被拒）各自算"没动手"（见 second_collection_problems）；
        真的动了手（COLLECTED）还是红，三种之外也没有第四种"什么都没做"。
        """
        with a_running_host(env=environment(MMDM_DATA_DIR=a_data_root("collected-by-identity"))) as host:
            outcome, why = process_identity.collect(host.identity)
            self.assertEqual(outcome, process_identity.COLLECTED,
                             "the collection did not collect the very process this host's record is about"
                             " (%s): %s" % (outcome, why))
        self.assertTrue(await_gone(host.pid),
                        "pid %d is still in the process list after the collection said it collected it"
                        % host.pid)
        #   同一份凭据再收一次：那一个已经不在了 ⇒ 这一个不许有第二次动手。"收尾"这条路被走第二遍
        #   也不许动别人 —— 那个号现在归谁，不由这份凭据说了算。
        again, why_again = process_identity.collect(host.identity)
        problems = second_collection_problems(again, why_again, host.identity)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_second_collection_that_really_acts_is_red(self):
        """反证 + 三格控制：三种"什么都没做"的结局各自被点名、各自算没动手；动了手就是红。

        三种各自的现场在这里各喂一遍（喂的是真的那三个值），**表外**的那一个必须红 —— 这条判据
        不许被放宽成"只要不是 COLLECTED 就算没动手"（那它就不再判任何东西了）。
        """
        record = process_identity.Record(4242, 1, "fed on purpose by this arm")
        for outcome in (process_identity.GONE, process_identity.SOMEONE_ELSE, process_identity.UNKNOWN):
            with self.subTest(outcome=outcome):
                self.assertEqual(second_collection_problems(outcome, "fed on purpose", record), [],
                                 "%r means nothing was done, but this arm counts it as an action"
                                 % outcome)
        acted = second_collection_problems(process_identity.COLLECTED, "it collected it all over again",
                                          record)
        self.assertTrue(acted, "a second collection that collected something is still green")
        self.assertIn(process_identity.COLLECTED, "\n".join(acted))
        unnamed = second_collection_problems("something-nobody-named", "fed on purpose", record)
        self.assertTrue(unnamed, "an answer nobody named is counted as 'nothing was done': this criterion"
                                 " would never notice a second action")

    def test_a_collection_with_nothing_recorded_does_nothing(self):
        """没有一点凭据时（宿主从没报出过自己的号）：什么都不做，而不是挑一个号收。

        "拒绝，而不是猜"：没有可判的身份就没有收尾 —— 这一格与上面那条"号已经是别人的了"是同一个
        承诺的两面（两种情况下都**没有动手**）。
        """
        outcome, why = process_identity.collect(None)
        self.assertEqual(outcome, process_identity.UNKNOWN,
                         "a close-out with nothing recorded answered %r (%s): with no id to prove it has"
                         " to do nothing at all" % (outcome, why))

    def test_a_number_that_now_names_another_process_is_left_alone(self):
        """反证：记下的那个号现在由**别人**占着 ⇒ 一个字节都不许动它，而它照样答话。"""
        mine = subprocess.Popen([MMDM, "--data-dir"], stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=ROOT,
                                env=environment())
        record = process_identity.of(mine.pid, witness="it was alive when this record was taken")
        self.assertIsNotNone(record, "no record could be taken for pid %d although it was running: this"
                                     " arm would judge nothing" % mine.pid)
        mine.wait()                      # 它走掉：那个号从此可以被回收给别人
        #   那一位"别人"自己要绑的那个号：由**这一条臂**握着（票 09），交出去那一下还握着 —— 老形状
        #   里这个号在交给子进程之前是空的，同机别人的臂正好能钻进来（那时"它照样答话"这句话问到的
        #   就是另一个人）。
        with a_number_for_a_child("the host this arm starts under that number") as held:
            port = held.hand_over("the host this arm starts under that number")
            other = subprocess.Popen([MMDM, "--session", "host", "--port", str(port)],
                                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL, cwd=ROOT,
                                     env=environment(
                                         MMDM_DATA_DIR=a_data_root("a-number-someone-else-holds")))
            try:
                #   回收之后那一刻的样子：那份凭据还是老样子（号 + 它记下的创建时间），而那个号现在归
                #   这一个刚起的健康宿主。
                taken_over = process_identity.Record(other.pid, record.created, record.witness)
                outcome, why = process_identity.collect(taken_over)
                self.assertNotEqual(outcome, process_identity.COLLECTED,
                                    "the collection went for pid %d, which is not the process that record"
                                    " is about (%s): %s" % (other.pid, outcome, why))
                self.assertIsNone(other.poll(),
                                  "pid %d was collected although it is not the process that record is"
                                  " about (%s): %s" % (other.pid, outcome, why))
                #   票 06：同上 —— 等那个端口开始答应，不设界。
                while not port_answers(port):
                    self.assertIsNone(other.poll(), "the host exited before its port answered")
                self.assertTrue(port_answers(port),
                                "127.0.0.1:%d never answered after the collection was pointed at that"
                                " number (the process holding it is not the one the record is about): %s"
                                % (port, why))
                #   它的**答案照样送达**：一条真的请求答得回来，然后它按那条具名手势退出去（rc=0）。
                answer = exchange(port, b"{\"op\":\"quit\"}")
                self.assertEqual(answer.get("exit_code"), 0,
                                 "the process that got that number did not answer a named quit (%r): it"
                                 " was taken by the collection (%s)" % (answer, why))
                self.assertEqual(other.wait(), 0,
                                 "the process that got that number exited with %r instead of answering"
                                 % other.returncode)
            finally:
                if other.poll() is None:
                    other.kill()
                    other.wait()


# ============================ 库图：这条路上没有 Qt（判据自己的正反控都在这一模块里） ============================


def ninja_blocks(path):
    """build.ninja 里每个 build 语句那一段：build 行 + 它下面缩进的那些变量行。-> {目标: 文本}

    形状来自 CMake 的 ninja 生成器（链接行、LINK_LIBRARIES 与那几格都在同一段里）。
    """
    blocks = {}
    target = None
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            match = re.match(r"^build ([^:]+): (.*)$", line.rstrip("\n"))
            if match is not None:
                target = match.group(1).strip()
                blocks.setdefault(target, []).append(line.rstrip("\n"))
                continue
            if line.startswith("  ") and target is not None:
                blocks[target].append(line.rstrip("\n"))
                continue
            if line.strip() == "":
                continue
            target = None
    return blocks


QT_LIBRARY = re.compile(r"[A-Za-z0-9_.\\/]*Qt6[A-Za-z]*\.lib")


def qt_libraries_in(text):
    """一段链接文本里那些 Qt 导入库（点名用；顺序稳定）。"""
    return sorted(set(QT_LIBRARY.findall(text or "")))


def qt_link_problems(label, text):
    """那个目标的链接行里有没有 Qt —— 有就点名（空列表 = 没有）。"""
    hits = qt_libraries_in(text)
    if not hits:
        return []
    return ["%s links Qt: %s" % (label, hits)]


def qt_include_problems(commands):
    """每个编译命令里有没有 Qt 的 include 目录（或者界面层那一份）。-> [问题]

    commands = {源文件: 那条命令行}：参数按空白切，只看 -I / -external:I 那几项 —— 一个端口核心的
    TU 里出现 Qt 的 include 目录，就是它链上界面层的证据（库图那一句话在这里落成读数）。
    """
    problems = []
    for source, command in sorted(commands.items()):
        for token in (command or "").split():
            if not (token.startswith("-I") or token.startswith("-external:I")):
                continue
            lowered = token.lower()
            if "qt" in lowered or "gui" in lowered:
                problems.append("%s compiles with %s" % (source, token))
    return problems


def compilations_of(path):
    """compile_commands.json -> {源文件: 命令行}（那条命令就是编译器收到的全部参数）。"""
    with open(path, encoding="utf-8", errors="replace") as handle:
        entries = json.load(handle)
    commands = {}
    for entry in entries:
        source = str(entry.get("file", "")).replace("\\", "/").lower()
        commands[source] = entry.get("command") or " ".join(entry.get("arguments") or [])
    return commands


class TheLibraryGraphTest(unittest.TestCase):
    """这条路的库图：命令行那个程序（以及端口核心、会话库）都不链 Qt；界面层那一份链。"""

    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(NINJA):
            raise AssertionError("there is no build graph at %s: the link line is the evidence and this "
                                 "machine has none (build the tree first)" % NINJA)
        cls.blocks = ninja_blocks(NINJA)

    def block(self, target):
        text = "\n".join(self.blocks.get(target, []))
        self.assertTrue(text, "the build graph has no statement for %r: the reading would be vacuous"
                        % target)
        return text

    def test_the_command_line_program_links_no_qt(self):
        problems = qt_link_problems("mmdm.exe", self.block("mmdm.exe"))
        self.assertEqual(problems, [], "%s" % "; ".join(problems))
        #   对照臂：同一个判定函数喂给窗口那个程序必须**红**（否则它对任何东西都是绿的 —— 它真的
        #   看得见 Qt 的时候要看得见）。这一臂同时是这条判据的反证：把它喂进去必须点名那几个库。
        gui = self.block("mmdm_gui.exe")
        found = qt_link_problems("mmdm_gui.exe", gui)
        self.assertTrue(found, "the same reading finds no Qt in mmdm_gui.exe's link line: it cannot see "
                               "Qt at all, so its verdict on mmdm.exe says nothing")
        for wanted in ("Qt6Core.lib", "Qt6Widgets.lib"):
            self.assertIn(wanted, found[0], "the reading names %r but not %r: %s"
                          % (found[0], wanted, want_text(wanted, gui)))

    def test_the_port_core_and_the_session_library_link_no_qt(self):
        for target in (r"src\control\mmdm_control.lib", r"src\session\mmdm_session.lib"):
            with self.subTest(target=target):
                problems = qt_link_problems(target, self.block(target))
                self.assertEqual(problems, [], "%s" % "; ".join(problems))

    def test_the_port_core_tus_compile_without_qt_or_the_interface_layer(self):
        if not os.path.isfile(COMPILE_COMMANDS):
            raise AssertionError("there is no %s: the compile command is the evidence and this machine "
                                 "has none (configure the tree first)" % COMPILE_COMMANDS)
        commands = compilations_of(COMPILE_COMMANDS)
        self.assertGreater(len(commands), 50,
                           "only %d translation units are in %s: this reading is walking almost nothing"
                           % (len(commands), COMPILE_COMMANDS))
        core = dict((source, command) for source, command in commands.items()
                    if "/src/control/" in source)
        self.assertGreaterEqual(len(core), 3,
                                "only %d port-core translation units were walked: this reading would be "
                                "vacuous" % len(core))
        problems = qt_include_problems(core)
        self.assertEqual(problems, [], "the port core is compiled against Qt: %s" % "; ".join(problems))
        #   对照臂：同一个判定函数在界面层的 TU 上必须看得见那个 Qt include 目录。
        gui = dict((source, command) for source, command in commands.items() if "/src/gui/" in source)
        self.assertTrue(gui, "no interface-layer translation unit was walked: the control arm is missing")
        self.assertTrue(qt_include_problems(gui),
                        "the same reading finds no Qt include directory in any of the %d interface-layer "
                        "translation units: it cannot see one at all" % len(gui))


def want_text(wanted, text):
    """判词里贴那一行（点名用；太长就折一下）。"""
    for line in (text or "").splitlines():
        if wanted in line:
            return fold(line, 220)
    return fold(text, 220)


# ============================ 整条路不起窗口进程 ============================


class TheNoWindowProcessTest(unittest.TestCase):
    """这条路上一个窗口进程都没起（自己的读数 + 两个反证）。"""

    def test_this_path_started_no_window_process(self):
        #   账是**活的**：它数到了这一块起的那些 mmdm.exe（下面那两个反证判的是同一处读数喂进别的
        #   账时必须红）。而这一块里一个 mmdm_gui.exe 都没有。
        problems = window_launch_problems(LAUNCHES)
        self.assertEqual(problems, [], "%s (the account so far: %s)"
                         % ("; ".join(problems), LAUNCHES))

    def test_a_doctored_account_with_a_window_launch_goes_red(self):
        #   反证：同一处判定喂一份"起了 mmdm_gui.exe"的账必须红并点名它。
        problems = window_launch_problems({"mmdm.exe": 12, "mmdm_gui.exe": 1})
        self.assertTrue(problems, "an account with a window launch is still green: this criterion cannot "
                                  "see one")
        self.assertIn("mmdm_gui.exe", " ".join(problems),
                      "it goes red without naming the process it saw: %s" % problems)

    def test_an_account_that_started_nothing_reads_as_a_problem(self):
        #   另一半：一份"什么都没起"的账不许读成"没有窗口进程"（那是空转的那一种绿）。
        problems = window_launch_problems({})
        self.assertTrue(problems, "an empty account reads as 'no window process': this criterion would be "
                                  "silent about anything at all")


# ============================ 起会话不作算子 ============================


def gesture_as_operator_problems(names):
    """这三条手势名不许出现在注册表里（它们是命令行自己的入口，不是算子）。"""
    return ["the gesture name %r is an operator: it would show up in the window menu, the console and "
            "mcp (Story 19)" % name for name in GESTURES if name in names]


class TheGestureIsNotAnOperatorTest(unittest.TestCase):
    """--session 是命令行**自己的**入口：它不许出现在算子注册表里，但要在帮助里起一行。"""

    @classmethod
    def setUpClass(cls):
        cls.names = operator_names()
        cls.help_proc = run_mmdm("--help")

    def test_the_gesture_names_are_not_operators(self):
        self.assertEqual(gesture_as_operator_problems(self.names), [],
                         "the registry carries a gesture name: %s" % fold(", ".join(self.names)))
        #   对照臂：同一个读数对一个**真**算子必须答"在"，否则它对任何名单都是绿的。
        self.assertIn("version", self.names,
                      "the registry does not carry 'version': this reading is not reading the registry")

    def test_a_doctored_registry_goes_red_and_names_the_gesture(self):
        #   反证：把其中一条手势名放进名单，同一个判定必须红并点名它。
        problems = gesture_as_operator_problems(list(self.names) + ["start"])
        self.assertTrue(problems, "adding a gesture name to the registry is still green: this criterion "
                                  "is vacuous")
        self.assertIn("'start'", " ".join(problems), "it goes red without naming the gesture: %s" % problems)

    def test_the_help_carries_the_gesture(self):
        self.assertEqual(self.help_proc.returncode, 0,
                         "mmdm --help is not green: rc=%d stderr=%r"
                         % (self.help_proc.returncode, fold(self.help_proc.stderr)))
        lines = [line for line in self.help_proc.stdout.splitlines()
                 if line.strip().startswith("mmdm --session")]
        self.assertGreaterEqual(len(lines), 2,
                                "--help carries %d 'mmdm --session' lines: the new gesture has to show up "
                                "there (it is one of the global options)" % len(lines))
        joined = " ".join(lines)
        self.assertIn("--session start", joined, "--help does not carry '--session start': %s" % lines)
        self.assertIn("--session stop", joined, "--help does not carry '--session stop': %s" % lines)


# ============================ 拒绝：不带值 / 认不出来 / 缺 --port ============================


class TheNamedRefusalsTest(unittest.TestCase):
    """手势自己那几张拒绝：每一条都点名、每一条都是 rc=2 而且什么都没做。

    它们的对照臂在 TheWholePathTest 里那条正控：**同一个** --session start（带一个值）rc=0 ——
    所以这里判的不是"它总是失败"，而是"认不出来的时候它点名拒绝"。
    """

    def refusal(self, *argv):
        proc = run_mmdm(*argv)
        self.assertEqual(proc.returncode, 2,
                         "%r reported rc=%d (a refusal is 2): stdout=%r stderr=%r"
                         % (argv, proc.returncode, fold(proc.stdout), fold(proc.stderr)))
        self.assertEqual(proc.stdout.strip(), "", "%r printed %r on stdout although nothing was done"
                         % (argv, fold(proc.stdout)))
        self.assertIn("nothing was done", proc.stderr,
                      "%r was refused without saying that nothing was done: %s"
                      % (argv, fold(proc.stderr)))
        return proc.stderr

    def test_naming_the_gesture_without_a_value_is_refused(self):
        stderr = self.refusal("--session")
        for name in GESTURES:
            self.assertIn(name, stderr, "the refusal of a bare --session does not name %r: %s"
                          % (name, fold(stderr)))

    def test_a_value_that_is_not_a_gesture_is_refused(self):
        stderr = self.refusal("--session", "wat")
        self.assertIn("wat", stderr, "the refusal does not name the value it got: %s" % fold(stderr))

    def test_stop_takes_no_port_number_and_says_what_it_looked_for(self):
        """让它退：这条手势**不带端口号**，找不到那一台时点名说清"没有什么被问过"。

        两半一起判（这条手势的两种"没能问成"）：
        ① 给一个端口号 —— 那个号不再是这条手势找宿主的方式（它读的是宿主写下的那份端口文件），
           所以它**具名拒绝**，而不是被静默忽略；
        ② 一份**空的**数据根 —— 一句点名，里面点出它找过的那个文件，而且什么都没留下。
        对照臂在 TheWholePathTest：同一条 --session stop（不带端口号）在一台真的宿主上 rc=0。
        """
        stderr = self.refusal("--session", "stop", "--port", "1")
        self.assertIn("--port", stderr,
                      "the refusal does not name the option it does not take: %s" % fold(stderr))
        stand_in = a_data_root("stop-with-nothing-running")
        path = published_file(stand_in)
        self.assertFalse(os.path.exists(path),
                         "this arm needs a data root nothing has published in: %s is already there"
                         % path)
        proc = run_mmdm("--session", "stop", env=environment(MMDM_DATA_DIR=stand_in))
        self.assertEqual(proc.returncode, 2,
                         "--session stop with no host running reported rc=%d (a refusal is 2): stdout=%r "
                         "stderr=%r" % (proc.returncode, fold(proc.stdout), fold(proc.stderr)))
        self.assertEqual(proc.stdout.strip(), "",
                         "stop printed %r on stdout although nothing was done" % fold(proc.stdout))
        self.assertIn("nothing was done", proc.stderr,
                      "the refusal does not say that nothing was done: %s" % fold(proc.stderr))
        self.assertIn(path, proc.stderr,
                      "the refusal does not name the port file it looked for: %s" % fold(proc.stderr))
        self.assertFalse(os.path.exists(path),
                         "that refusal left something behind in the data root: %s" % path)

    def test_a_port_that_is_not_a_port_number_is_refused(self):
        for bad in ("nonsense", "99999", ""):
            with self.subTest(port=bad):
                proc = run_mmdm("--session", "start", "--port", bad)
                self.assertEqual(proc.returncode, 2,
                                 "--session start --port %r reported rc=%d (a refusal is 2): stdout=%r "
                                 "stderr=%r" % (bad, proc.returncode, fold(proc.stdout),
                                                fold(proc.stderr)))
                self.assertEqual(proc.stdout.strip(), "",
                                 "--session start --port %r printed %r although nothing was done"
                                 % (bad, fold(proc.stdout)))

    def test_the_same_option_twice_is_refused(self):
        stderr = self.refusal("--session", "start", "--port", "1", "--port", "2")
        self.assertIn("--port twice", stderr, "the refusal does not name the doubled option: %s"
                      % fold(stderr))

    def test_an_option_this_gesture_does_not_take_is_refused(self):
        stderr = self.refusal("--session", "start", "--wat")
        self.assertIn("--wat", stderr, "the refusal does not name the option: %s" % fold(stderr))


# ============================ 那个号的契约（票 09）：交出去那一下还握着 ============================


class TheNumberIsHeldUntilThisArmIsDoneTest(unittest.TestCase):
    """那个号的契约（票 09）：从要它那一刻起被握着，交出去那一下**还**握着，这一条臂不要了才放掉。

    成对交付（这一模块的规矩）：

    * 正控：握着的时候**别人拿不到它**（探针当场拿一次，被系统拒 = 还握着），这号上也没人答话；
      交出去（交给一台**真的**宿主去 bind）那一下它还在手里，而那一台真的把它绑上了、答得出话；
      这一条臂说不要了，它才回到"谁都能拿"的状态。
    * 反证：**先把号放掉**（老形状 free_port() 的那一下：占住、放掉）⇒ 那一刻探针**当场就把它拿走
      了**（同机的别人一样拿得走），而 hand_over 点名叫停，判词里点名那个号。
    """

    def test_the_number_is_still_held_when_it_is_handed_over(self):
        with a_number_for_a_child("the host this criterion starts") as held:
            self.assertTrue(held.still_held(),
                            "the number %d is not held right after it was taken (anyone could take it)"
                            % held.number)
            number = held.hand_over("the host this criterion starts")
            self.assertEqual(number, held.number,
                             "handing the number over answered %r while this arm holds %r"
                             % (number, held.number))
            self.assertTrue(held.still_held(),
                            "the number %d was not held the moment it was handed over: that is exactly "
                            "the window another arm on this box could take it in" % number)
            #   接手的那一个**真的**拿到了它：起一台真的宿主（原地跑着的 --session host）绑这个号，
            #   它答得出话 = 这个号归了它（而这一条臂手里那一只还在 —— 那正是"握着"的意思）。
            proc = subprocess.Popen([MMDM, "--session", "host", "--port", str(number)],
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=ROOT,
                                    env=environment(MMDM_DATA_DIR=a_data_root("the-held-number")),
                                    text=True, encoding="utf-8", errors="replace")
            try:
                while not port_answers(number):
                    self.assertIsNone(proc.poll(),
                                      "the host this criterion handed the number %d to exited before it "
                                      "bound it" % number)
                self.assertTrue(port_answers(number),
                                "127.0.0.1:%d never answered although that host was handed the number"
                                % number)
                answer = exchange(number, b"{\"op\":\"quit\"}")
                self.assertEqual(answer.get("exit_code"), 0,
                                 "the host that got the number did not answer a named quit: %r" % answer)
                self.assertEqual(proc.wait(), 0,
                                 "the host that got the number exited with %r" % proc.returncode)
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
                for stream in (proc.stdout, proc.stderr):
                    if stream is not None:
                        stream.close()
            #   它走了之后这个号**仍然**在这一条臂手里（这一条臂还没说不要它）：别人照样拿不到。
            self.assertTrue(held.still_held(),
                            "the number %d left this arm when the host that used it exited" % number)
        #   这一条臂说不要了 ⇒ 它真的回到"谁都能拿"的状态（所谓"握着"没有漏一手）。
        self.assertFalse(held.still_held(),
                         "the number %d is still held after this arm let it go" % held.number)

    def test_a_number_that_was_let_go_cannot_be_handed_over(self):
        """反证：号先被放掉 ⇒ 交出去那一步点名叫停，而那一刻谁都拿得走它。"""
        held = a_number_for_a_child("the host this arm refuses to start on a free number")
        number = held.number
        held.release()
        self.assertFalse(held.still_held(),
                         "the number %d still counts as held after it was let go" % number)
        #   那一刻同机**任何人**都能把它拿走：判据自己拿一次（拿得到 = "这个号是空的"这件事的读数）。
        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            probe.bind((RESERVED_ON, number))
            taken = True
        except OSError:
            taken = False
        finally:
            probe.close()
        self.assertTrue(taken,
                        "the number %d could not be taken right after it was let go: this arm's own "
                        "reading of 'the number was free' does not hold" % number)
        with self.assertRaises(AssertionError) as caught:
            held.hand_over("the host this arm was going to start")
        self.assertIn(str(number), str(caught.exception),
                      "the refusal to hand over a free number does not name the number: %s"
                      % caught.exception)


# BLOCK-MODULE: block_partition


def block_partition():
    """本模块的 33 条用例划成四块：一次共享宿主上的读数 / 有界等待那一臂 / 只答不退那一臂 / 其余。

    这份声明只说**独立性**（哪些用例可以重叠），不说调度 —— 块数固定是四、不跟随 -j（ADR-0027）。
    它跑在规划阶段，所以**纯且廉价**：没有进程、没有文件，只有方法对象引用（改名 / 删用例会在这里
    当场炸）与每块一条理由。

    四块为什么彼此独立：每一块自己起进程（各自起宿主 / 起 --session host / 只跑 mmdm.exe 的那几条），
    端口由系统给，本模块**一件产物都不写**（没有临时目录、没有共享路径），也没有共享的可变状态；
    其中最贵的那两块各自只在等一个**钟界**（父进程那个 5 s 的界、stop 那个 10 s 的地板）。
    所以四块可以重叠跑，而"这一块跑哪些用例"对每一块都是确定的。
    """
    return (
        block("whole-path",
              "一次真的**起-问-收**：这一块里的 9 条读数都取自同一台宿主（同一个端口、同一条连接"
              "形状、同一次 stop），所以它们必须同块 —— 分相累计那两条判的就是那台宿主自己那份累计账"
              "（那条 run_operator version 推过的那几相），而「在表里的那条请求真的跑」这一条拿的是"
              "同一条端口上那条脚本的答案。它与另外三块的进程、端口、宿主都不相交（本模块不写任何产物）。",
              TheWholePathTest.test_the_start_line_carries_the_port_and_the_pid,
              TheWholePathTest.test_the_port_status_agrees_with_what_start_printed,
              TheWholePathTest.test_the_ordinary_answer_carries_the_shared_session_state_block,
              TheWholePathTest.test_the_host_process_is_the_non_qt_program,
              TheWholePathTest.test_the_phases_answer_is_read_on_a_host_with_no_window,
              TheWholePathTest.test_the_phase_that_only_the_window_thread_advances_reads_zero_here,
              TheWholePathTest.test_the_ops_only_the_interface_layer_could_answer_are_refused_by_name,
              TheWholePathTest.test_a_request_that_is_in_the_table_really_runs_here,
              TheWholePathTest.test_stop_lets_the_host_go_and_it_is_really_gone),

        block("bounded-wait",
              "父进程**有界等待**那一臂（反证）：它自己要起一台**不发布**端口号的宿主，等父进程那个"
              " 5 s 的界到点，然后读它收掉的那个 pid 与那个端口。它与另外三块不相交（自己的进程、"
              "自己的端口），而且是这一族里唯一的**地板**（等一个界，与负载无关）。",
              TheBoundedWaitTest.test_the_timeout_says_nothing_happened_and_collects_the_child),

        block("quit-really-goes",
              "让它退那一臂（反证）：它自己要起一台**只答不退**的宿主，等 stop 那个 10 s 的地板到点，"
              "再自己把它收掉。它与另外三块不相交（自己的进程、自己的端口）。",
              TheQuitReallyGoesTest.test_an_answer_only_quit_reads_as_ran_but_judged_no),

        block("the-rest",
              "其余 22 条：--session host 原地阻塞那一条、那个号的契约那两条（握着 / 放掉了不许交出去）、"
              "整条路不起窗口进程那三条、库图那三条、起会话不作算子那三条、拒绝那六条，加上收尾按身份那四条"
              "（正控 + 两种「什么都不做」+ 那个判定函数喂四格的对照）。每一条都是自己的进程（有几条连进程都不起，"
              "只读 build.ninja 与 compile_commands.json），彼此独立，与上面三块也不相交。",
              TheHostGestureTest.test_the_host_blocks_and_a_named_quit_ends_it,

              TheNumberIsHeldUntilThisArmIsDoneTest.test_the_number_is_still_held_when_it_is_handed_over,
              TheNumberIsHeldUntilThisArmIsDoneTest.test_a_number_that_was_let_go_cannot_be_handed_over,

              TheNoWindowProcessTest.test_this_path_started_no_window_process,
              TheNoWindowProcessTest.test_a_doctored_account_with_a_window_launch_goes_red,
              TheNoWindowProcessTest.test_an_account_that_started_nothing_reads_as_a_problem,

              TheLibraryGraphTest.test_the_command_line_program_links_no_qt,
              TheLibraryGraphTest.test_the_port_core_and_the_session_library_link_no_qt,
              TheLibraryGraphTest.test_the_port_core_tus_compile_without_qt_or_the_interface_layer,

              TheGestureIsNotAnOperatorTest.test_the_gesture_names_are_not_operators,
              TheGestureIsNotAnOperatorTest.test_a_doctored_registry_goes_red_and_names_the_gesture,
              TheGestureIsNotAnOperatorTest.test_the_help_carries_the_gesture,

              TheNamedRefusalsTest.test_naming_the_gesture_without_a_value_is_refused,
              TheNamedRefusalsTest.test_a_value_that_is_not_a_gesture_is_refused,
              TheNamedRefusalsTest.test_stop_takes_no_port_number_and_says_what_it_looked_for,
              TheNamedRefusalsTest.test_a_port_that_is_not_a_port_number_is_refused,
              TheNamedRefusalsTest.test_the_same_option_twice_is_refused,
              TheNamedRefusalsTest.test_an_option_this_gesture_does_not_take_is_refused,

              TheCollectionIsBoundToTheProcessTest.test_the_collection_collects_the_host_it_recorded,
              TheCollectionIsBoundToTheProcessTest.test_a_second_collection_that_really_acts_is_red,
              TheCollectionIsBoundToTheProcessTest.test_a_collection_with_nothing_recorded_does_nothing,
              TheCollectionIsBoundToTheProcessTest.test_a_number_that_now_names_another_process_is_left_alone),
    )


if __name__ == "__main__":
    unittest.main(verbosity=2)
