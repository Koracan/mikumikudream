import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, ROOT, os.path.join(ROOT, "tests"), os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_port_support import MODEL as FIXTURE_MODEL, MOTION as FIXTURE_MOTION  # noqa: E402 —— fixture location: one implementation
from gui_shell_support import gui_environment                    # noqa: E402 —— which window binary: one implementation
from control_port_support import (  # noqa: E402 —— starting the window / sending one request: one implementation
    Port,
    a_run_request,
    run_code,
)

from door import door_script  # noqa: E402 —— 开场那两次调用只有一份实现
from registry import bench_item  # noqa: E402 —— the item declaration: one implementation

#: 每一条待测项跑的那一段代码：那一条**只读点名读数**放进 result。改这一段就必须改声明里的那一格
#: command（两者逐字相同）。身份那三格不在这份数据里，由同一次会话上的 state 读数给（见 _reading）。
APPEARANCE_CODE = "import mmdm\nresult = mmdm.invoke_operator('appearance')['data']"
EVIDENCE_CODE = "import mmdm\nresult = mmdm.invoke_operator('evidence')['data']"

#: 身份那三格（哪一份预览、世界在哪一帧、从哪一帧起）来自会话自己的 state 读数：appearance / evidence
#: 的答案只带它们各自那一份内容，不再带会话状态。
STATE_CODE = "import mmdm\nresult = mmdm.invoke_operator('state')['data']"

#: 装进会话的那一段（夹具样机 + 动作）：每条读数都从**同一个**装载好的会话上取，
#: 所以两条读数之间差的是「读什么」，不是「会话里有什么」。会话起的那一份窗口二进制由
#: gui_shell_support 认（bench 不另立一份「窗口在哪」的说法），它也是每条读数如实点名的 guest-exe。
LOAD_COMMAND = "import mmdm\n" + door_script(FIXTURE_MODEL, FIXTURE_MOTION)


def _reading(label, code):
    """一台真窗口、一个装载好的会话、**一条**只读命令 -> 那一条的读数与它的身份。"""
    with Port(label=label) as port:
        if port.port is None:
            raise AssertionError("the window opened no control port at all: %s"
                                 % " | ".join(port.lines[-6:]))
        loaded = run_code(port.port, LOAD_COMMAND)
        if loaded.get("status") != "ok":
            raise AssertionError("the fixture session did not open: %s"
                                 % json.dumps(loaded, ensure_ascii=False)[:400])
        began = time.perf_counter()
        answer = run_code(port.port, code)
        round_trip_ms = (time.perf_counter() - began) * 1000.0
        if answer.get("status") != "ok":
            raise AssertionError("%s did not run: %s"
                                 % (code, json.dumps(answer, ensure_ascii=False)[:400]))
        state_answer = run_code(port.port, STATE_CODE)
        state = state_answer.get("result") if isinstance(state_answer.get("result"), dict) else {}
        return {"command": json.dumps(a_run_request(code)),
                "preview": state.get("preview"),
                "world_frame": "cursor frame %s (the world's own position is not a reading)"
                               % state.get("frame"),
                "start_frame": state.get("start_frame"),
                #   这条读数的墙钟是**调用方**这一侧量的那一次往返：窗口进程自己报的那一格随旧答案一起没了。
                #   （文件头的 exe / exe-sha256 说的是 --mmdm 那一份，那是入口建出来的命令行版；
                #   窗口那一族量的是 window-exe 那一份。两份都不能少，否则读的人分不清谁产的数。）
                "guest_exe": os.path.abspath(gui_environment().exe),
                "readings": {"duration_ms": round(round_trip_ms, 3)}}


def read_only_appearance():
    """视口此刻那一份外观身份（只读）。"""
    return _reading("bench-appearance", APPEARANCE_CODE)


def read_only_evidence():
    """这一场此刻的编辑数据摘要与它会写回的产物字节（只读）。"""
    return _reading("bench-evidence", EVIDENCE_CODE)


# BENCH-ITEM: read_only_appearance -- the viewport identity the session would upload right now, read in one request on the real window
# BENCH-ITEM: read_only_evidence -- the digest of the session's edit data and the product bytes it would write back, read in one request on the real window
BENCH_ITEMS = (
    bench_item("read_only_appearance",
               "one read-only named reading on the real window: the appearance block, and the caller's own"
               " round trip of that one request is the duration",
               '{"type": "run_script", "code": "import mmdm\\n'
               'result = mmdm.invoke_operator(\'appearance\')[\'data\']"}',
               read_only_appearance),
    bench_item("read_only_evidence",
               "one read-only named reading on the real window: the evidence block, and the caller's own"
               " round trip of that one request is the duration",
               '{"type": "run_script", "code": "import mmdm\\n'
               'result = mmdm.invoke_operator(\'evidence\')[\'data\']"}',
               read_only_evidence),
)
