import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, ROOT, os.path.join(ROOT, "tests"), os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from test_59_window_wiring import FIXTURE_MODEL, FIXTURE_MOTION  # noqa: E402 —— fixture location: one implementation
from test_13_gui_shell import gui_environment               # noqa: E402 —— which window binary: one implementation
from test_92_control_port import Port                            # noqa: E402 —— starting the window / sending requests: one implementation

from registry import bench_item  # noqa: E402 —— the item declaration: one implementation

#: 每一条待测项逐字发送的那一条**只读会话命令**（它同时是声明里那一格 command）。
#: 一条一行：逐字命令行要能落进结果文件的一行里，所以它自己不许带换行。
APPEARANCE_COMMAND = '{"op": "run_script", "script": "import mmdm; mmdm.invoke_operator(\'appearance\')[\'data\']"}'
EVIDENCE_COMMAND = '{"op": "run_script", "script": "import mmdm; mmdm.invoke_operator(\'evidence\')[\'data\']"}'

#: 装进会话的那一行（夹具样机 + 动作）：每条读数都从**同一个**装载好的会话上取，
#: 所以两条读数之间差的是「读什么」，不是「会话里有什么」。会话起的那一份窗口二进制由
#: test_13_gui_shell 认（bench 不另立一份「窗口在哪」的说法），它也是每条读数如实点名的 guest-exe。
LOAD_COMMAND = ("import mmdm; mmdm.invoke_operator('open_model', path=%r)['data']; mmdm.invoke_operator('open_motion', path=%r)['data']"
                % (FIXTURE_MODEL, FIXTURE_MOTION))


def _reading(label, command):
    """一台真窗口、一个装载好的会话、**一条**只读命令 -> 那一条的读数与它的身份。"""
    with Port(label=label) as port:
        if port.port is None:
            raise AssertionError("the window opened no control port at all: %s"
                                 % " | ".join(port.lines[-6:]))
        loaded = port.ask_json({"op": "run_script", "script": LOAD_COMMAND}, read_timeout=900)
        if not loaded.get("ok"):
            raise AssertionError("the fixture session did not open: %s"
                                 % json.dumps(loaded, ensure_ascii=False)[:400])
        answer = port.ask_json(json.loads(command), read_timeout=900)
        if answer.get("refused"):
            raise AssertionError("%s was refused: %s"
                                 % (command, json.dumps(answer, ensure_ascii=False)[:400]))
        state = answer.get("state") or {}
        return {"command": command,
                "preview": state.get("preview"),
                "world_frame": state.get("world_frame"),
                "start_frame": state.get("start_frame"),
                #   这条读数的墙钟来自**窗口进程**，不是命令行那一份：如实点名它是谁。
                #   （文件头的 exe / exe-sha256 说的是 --mmdm 那一份，那是入口建出来的命令行版；
                #   窗口那一族量的是 window-exe 那一份。两份都不能少，否则读的人分不清谁产的数。）
                "guest_exe": os.path.abspath(gui_environment().exe),
                "readings": {"duration_ms": answer.get("duration_ms")}}


def read_only_appearance():
    """视口此刻那一份外观身份（只读）。"""
    return _reading("bench-appearance", APPEARANCE_COMMAND)


def read_only_evidence():
    """这一场此刻的编辑数据摘要与它会写回的产物字节（只读）。"""
    return _reading("bench-evidence", EVIDENCE_COMMAND)


# BENCH-ITEM: read_only_appearance -- the viewport identity the session would upload right now, read through the control port
# BENCH-ITEM: read_only_evidence -- the digest of the session's edit data and the product bytes it would write back, read through the control port
BENCH_ITEMS = (
    bench_item("read_only_appearance",
               "one read-only session command on the real window: the appearance block, and its"
               " own duration_ms is the reading",
               '{"op": "run_script", "script": "import mmdm; mmdm.invoke_operator(\'appearance\')[\'data\']"}',
               read_only_appearance),
    bench_item("read_only_evidence",
               "one read-only session command on the real window: the evidence block, and its"
               " own duration_ms is the reading",
               '{"op": "run_script", "script": "import mmdm; mmdm.invoke_operator(\'evidence\')[\'data\']"}',
               read_only_evidence),
)
