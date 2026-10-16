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

这个文件**不是**判据模块（没有用例、不进任何档），所以它自己不带窗口声明。
"""
import json
import os
import shutil
import sys


HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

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
