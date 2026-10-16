#!/usr/bin/env python3
"""票 14：跑脚本驱动的那一批判据开在**没有窗口的宿主**上 —— 那台宿主的端口客户端（唯一一份）。

票 08 把"形状不变就能搬"的那些搬到了 `mmdm --session start` 起的后台宿主上，起跑口写在
tests/test_97_mcp_skeleton.py 里（`HostWithNoWindow`）；票 13 让 `run_script` 在那台上**真的跑起来**，
于是票 08 清单里标 `[script-blocked]` 的那一族逐个搬过来（票 14；那个类随这一票一起删掉了 —— 搬完
就空了，见 tests/run_all_collect.py 的 WINDOW_HOST_CLASSES）。那几份模块要的面与
tests/control_port_support.py 的 `Port` **逐条对上**（data / port / port_file / lines / ask /
ask_raw / ask_json / close），换掉的只有**起谁**：一台 `mmdm --session start` 起的 mmdm.exe，
一个 Qt 进程都不起 —— 所以那几份模块从此一条窗口冷启都不占。

起 / 问 / 收那条缝**只有一份实现**（tests/test_133_the_first_windowless_host.py 的 a_running_host），
这里**用它**，不另造一套；裸 socket 客户端的形状也只有一份（tests/control_port_support.py 的
exchange），这里**用它**。数据根**一条臂一份、先清**：票 08 交接的脆弱点是"用固定数据根时，被强杀
留下的那台宿主会让下一次 `--session start` 在那个数据根上具名拒绝"（不挂住，但那不是判据要判的
东西），所以每一跑都从空的一份开始。

票 09 那个号（`HeldNumber` + 两个入口 `a_dead_number` / `a_number_for_a_child`）也住在这里：一个号
由一条臂握着、直到它说不要了，那是个**概念**（任何要用一个端口号的臂都借它），不是一条判据 —— 它的两条
判据留在 tests/test_133_the_first_windowless_host.py 那几条用到它的臂旁边。

这个文件**不是**判据模块（没有用例、不进任何档），所以它自己不带窗口声明。
"""
import json
import os
import shutil
import socket
import sys


HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

#   号那件事（票 09）**排在这几行 import 之前**：test_133 反过来要用起/问/收那一份实现（就是下面
#   第一行 import 回来的东西），而它又要 import 这里的号 —— 两边不能在模块级互相等。这一块只依赖
#   stdlib 的 socket（不碰本模块里任何别的名字），所以先定义好，环就断在这儿。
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


from control_port_support import PUBLISHED_FILE, exchange      # noqa: E402 —— 客户端那一份实现
from test_133_the_first_windowless_host import (               # noqa: E402 —— 起/问/收只有那一份
    a_running_host, environment as host_environment)

import tmp_root                                                # noqa: E402

TMP = tmp_root.tmp_dir("t14-windowless-port")


class PortOnAHostWithNoWindow(object):
    """一台**没有窗口**的宿主的控制端口：`mmdm --session start` 起的后台宿主。

    面与 tests/control_port_support.py 的 `Port` 逐条对上（data / port / port_file / lines / ask /
    ask_raw / ask_json / close），换掉的只有**起谁**：那一条路上一个 Qt 进程都不起。判据读的所有
    读数都是这个端口答的，所以口径一字未改。

    label 是**这一条臂自己**那个数据根的名字（每一跑都先清掉它）：宿主的生死与它写下的那份端口
    文件都跟着这个目录走，一条臂的残骸不许影响下一条臂。

    env 是**这一条臂点名要的**那几格（与真窗口那一条 Port 的 env= 同一条口径）：它们喂给
    test_133 那份 environment()（它先剥掉继承来的那些注入，再按名字放上这里给的），所以判据不会
    继承跑它那台机器上的任何一格。
    """

    def __init__(self, label, env=None):
        self.label = label
        self.data = os.path.join(TMP, label)
        shutil.rmtree(self.data, ignore_errors=True)
        os.makedirs(self.data)
        self._context = a_running_host(env=host_environment(MMDM_DATA_DIR=self.data, **(env or {})))
        host = self._context.__enter__()
        self.port = host.port
        self.pid = host.pid
        #   `.pid` 那一格与真窗口那一条同形：那份端口文件写的就是它（判据按 pid 说话的地方照旧）。
        self.proc = host
        #   宿主没有终端：它的 stdout 是父子之间那根管子，所以这里没有窗口那一跑的可读行。
        self.lines = []
        self.report = None

    @property
    def port_file(self):
        """便携数据根里那份端口文件（两台宿主写的是同一份、同一个形状）。"""
        path = os.path.join(self.data, "config", PUBLISHED_FILE)
        if not os.path.isfile(path):
            return None
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)

    def ask(self, request):
        """发一条 JSON 请求（NUL 结尾），收一条 JSON 响应。-> dict（裸字节那一份原样交出去）

        等的事件：**那条答案的最后那个 NUL 字节到达**（或者这台宿主把这条连接收了）。它把两种结局
        分开：宿主整条答出来 / 宿主没答就把这条连接收了（手里是 0 字节或半截，由调用方判）。不设界
        （票 05）：那条答案永远不来时整块由 runner 那道停滞检测记未判定。
        """
        return self.ask_raw(json.dumps(request).encode("utf-8"))

    def ask_raw(self, payload, half_close=False):
        """发任意字节（NUL 结尾），收回**全部**字节（响应也以 NUL 结尾）。-> bytes

        形状只有一处实现（tests/control_port_support.py 的 exchange），等的事件与那两种结局见它。
        """
        return exchange(self.port, payload, half_close=half_close)

    def ask_json(self, request):
        """一条 JSON 请求的答案（形状见 ask）。-> dict"""
        body = self.ask_raw(json.dumps(request).encode("utf-8"))
        return json.loads(body.rstrip(b"\x00").decode("utf-8"))

    def close(self):
        """收掉这一台：先礼后兵（与那条缝同一份实现）；判据红了也不留一台在机器上。"""
        self._context.__exit__(None, None, None)

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()
        return False
