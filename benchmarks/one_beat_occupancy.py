#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一拍占用：真窗口上那一拍各相位的毫秒数，连同上传账自己报的那几格（**只记不判**）。

两处读数，两台真窗口，同一份二进制：

* **相位账**走控制端口（`op=phases`）：那一拍每一相各自花了多少毫秒。那是产品**自报**的数
  （窗口进程量的），按名字取，不按位置取。
* **上传账**走窗口算子那一条路（`upload_ledger` 那一格）：这一拍新建了几个缓冲、传了多少字节、
  蒙皮几次、凭什么跳过 —— 同一句话里带着这一批的身份。产品只在这条路上答它（那条路要一台真窗口：
  没有 RHI 就没有上传），所以这一条待测项起两台真窗口，各读各的。

**只记不判**（ADR-0037）：这里没有门槛，也没有与存盘基线的比较。目标（一拍 <= 25 ms）是读的人拿
这些数自己比，所以它只写在声明的理由里，不写进代码。
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, ROOT, os.path.join(ROOT, "tests"), os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from test_13_gui_shell import gui_environment                       # noqa: E402 —— 哪一份窗口二进制只有那一份
from test_59_window_wiring import (                                # noqa: E402 —— 夹具的位置、那条窗口算子的路、状态那几格怎么读，只有那一份
    FIXTURE_MODEL,
    FIXTURE_MOTION,
    parse_state,
    run_script_probe,
    text_of,
)
from test_62_viewport_timeline_binding import (                   # noqa: E402 —— 一条算子调用的实参怎么拼、STEP 那一行怎么读、上传账那几格怎么读，都只有那一份
    call,
    ledger_cells_of,
    steps,
)
from test_178_the_camera_move_does_not_skin import skin_count_of    # noqa: E402 —— 蒙皮次数那一格只有那一份
from test_92_control_port import Port                              # noqa: E402 —— 起窗口 / 发请求只有那一份

from registry import bench_item                                     # noqa: E402 —— 待测项的声明只有那一份

#: 这一条待测项逐字发出去的那一条**只读请求**（它同时是声明里那一格 command）。
COMMAND = '{"op": "phases"}'

#: 常驻那一拍在相位账里的名字（产品那边同一组名字；读数按名字取）。
RESIDENT_PHASE = "real_time_world_advance"

#: 一拍占用的那几格：世界推进、装配、交接、上传+画。产品自己声明的那一串名字里的这四格。
BEAT_PHASES = ("real_time_world_advance", "viewport_assembly",
               "viewport_beat_hand_over", "viewport_beat_upload_and_draw")

#: 量的那一段有多长：等这么多次拍过去（等的是产品自报的拍数，不是钟）。
BEATS = 30

#: 装载那对夹具，并把会话切到实时预览（实时预览就是那常驻的一拍）。
LOAD_COMMAND = ("import mmdm; mmdm.invoke_operator('open_model', path=%r)['data']; "
                "mmdm.invoke_operator('open_motion', path=%r)['data']; "
                "mmdm.invoke_operator('set_preview', name='real-time')['data']"
                % (FIXTURE_MODEL, FIXTURE_MOTION))


def operator_line(the_operator, **params):
    """一条算子调用的整条脚本语句：实参仍由 tests/test_62 的 call() 那一份拼（一个字节不抄）。

    call() 交回的是这条调用的实参（test_62 自己在它的 script_file 里套上 mmdm.invoke_operator(...)），
    不是一条语句。把实参整条当语句写进脚本，脚本自己在 import 之后就 SyntaxError —— 产品根本没跑起来，
    而读数会把"产品没跑"报成"产品被判否"。所以那一层必须在这里补上。
    """
    return "mmdm.invoke_operator(%s)" % call(the_operator, **params)


#: 窗口算子那一路要跑的那串调用：装载、换一帧、然后问账（账答的是最后那一次上传）。
LEDGER_OPS = (operator_line("open_model", path=FIXTURE_MODEL),
              operator_line("open_motion", path=FIXTURE_MOTION),
              operator_line("set_frame", frame=5),
              operator_line("viewport_ledger"))

#: 问账的那一条算子（它答的是最后那一次上传；STEP 那一行的 command 这一格就是它）。
LEDGER_OP = "viewport_ledger"

#: 真显示：这一族读数要一台**真窗口**（无头那一族没有 RHI，上传账是空的）。
REAL_DISPLAY = {"QT_QPA_PLATFORM": "windows"}


def _phase_block(port):
    """相位账那一块（按名字取的那九格）。"""
    answer = port.ask_json(json.loads(COMMAND))
    block = answer.get("phases")
    return block if isinstance(block, dict) else {}


def _calls_of(block, name):
    """一格相位跑了多少次；不是计数就交回 -1（缺格与不是计数分开）。"""
    reading = block.get(name) if isinstance(block, dict) else None
    if not isinstance(reading, dict):
        return -1
    calls = reading.get("calls")
    if isinstance(calls, bool) or not isinstance(calls, int):
        return -1
    return calls


def _ms_of(block, name):
    """一格相位自己报的那几毫秒。"""
    reading = block.get(name) if isinstance(block, dict) else None
    if not isinstance(reading, dict):
        return None
    value = reading.get("ms")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _wait_for_beats(port, wanted):
    """等产品的拍数自己走到 wanted（等的是产品自报的那个数，不是钟）。"""
    while True:
        block = _phase_block(port)
        if _calls_of(block, RESIDENT_PHASE) >= wanted:
            return block


def _delta(before, after):
    """两次累计读数之差：按**名字**减，不假设顺序，也不假设一共几个名字。"""
    delta = {}
    for name in sorted(set(before) | set(after)):
        calls = _calls_of(after, name) - _calls_of(before, name)
        was = _ms_of(before, name)
        now = _ms_of(after, name)
        delta[name] = {"calls": calls,
                       "ms": round((now or 0.0) - (was or 0.0), 6) if (was is not None and now is not None) else None}
    return delta


def _ledger_reading():
    """上传账那一格（窗口算子那一条路）的答案：它自己报的那几格与这一批的身份。"""
    proc = run_script_probe(*LEDGER_OPS, env=dict(REAL_DISPLAY), profile="stable")
    if proc.returncode != 0:
        raise AssertionError("the window probe did not run (rc=%s): %s"
                             % (proc.returncode, text_of(proc)[-400:]))
    parsed = steps(proc)
    rows = [parsed[index] for index in sorted(parsed)
            if (parsed[index].get("command") or "") == LEDGER_OP]
    if not rows:
        raise AssertionError("the window printed no %s answer at all (that operator's STEP line is where"
                             " the ledger's own numbers are): %s" % (LEDGER_OP, text_of(proc)[-400:]))
    row = rows[-1]
    cells = ledger_cells_of(row.get("message"))
    if cells is None:
        raise AssertionError("the upload ledger's answer carries none of the cells that say what this beat"
                             " rebuilt: %s" % row.get("message"))
    skin = skin_count_of(row.get("message"))
    if skin is None:
        raise AssertionError("the upload ledger's answer carries no skin count: %s" % row.get("message"))
    return {"cells": cells, "skin_count": skin, "message": row.get("message"),
            "preview": parse_state(row.get("state") or "").get("preview")}


def one_beat_occupancy():
    """一台真窗口：那一拍各相位的毫秒数，加上上传账自己报的那几格。"""
    with Port(label="bench-one-beat", env=dict(REAL_DISPLAY)) as port:
        if port.port is None:
            raise AssertionError("the window opened no control port at all: %s"
                                 % " | ".join(port.lines[-6:]))
        loaded = port.ask_json({"op": "run_script", "script": LOAD_COMMAND})
        if not loaded.get("ok"):
            raise AssertionError("the fixture session did not open: %s"
                                 % json.dumps(loaded, ensure_ascii=False)[:400])
        state = loaded.get("state") or {}
        if state.get("preview") != "real-time":
            raise AssertionError("this reading is about the resident beat of the real-time preview, but the"
                                 " session reported the preview %r" % state.get("preview"))
        before = _phase_block(port)
        beats = _calls_of(before, RESIDENT_PHASE)
        if beats < 0:
            raise AssertionError("the phase account carries no %s cell at all: %s"
                                 % (RESIDENT_PHASE, sorted(before)))
        after = _wait_for_beats(port, beats + BEATS)
    delta = _delta(before, after)
    walked = delta.get(RESIDENT_PHASE, {}).get("calls", 0)

    ledger = _ledger_reading()
    cells = ledger["cells"]

    readings = {}
    for name in sorted(delta):
        cell = delta[name]
        calls = cell["calls"]
        ms = cell["ms"]
        readings["phase.%s.calls" % name] = calls
        readings["phase.%s.ms" % name] = ms
        readings["phase.%s.ms_per_beat" % name] = round(ms / calls, 6) if (calls and ms is not None) else None
    occupancy = 0.0
    for name in BEAT_PHASES:
        cell = delta.get(name) or {}
        if cell.get("calls") and cell.get("ms") is not None:
            occupancy += cell["ms"] / float(cell["calls"])
    readings["duration_ms"] = round(occupancy, 6)
    readings["beats"] = walked
    readings["beat_cells"] = ", ".join(BEAT_PHASES)
    readings["phases.source"] = ("the control port of a real-display window with the fixture session in the"
                                " real-time preview (op=phases, read twice around the beat run)")
    readings["upload_ledger.source"] = ("the upload_ledger window operator of a real-display window with the"
                                        " same fixture session")
    readings["upload_ledger.created_vertex_buffers"] = int(cells["vertex_buffers"])
    readings["upload_ledger.created_index_buffers"] = int(cells["index_buffers"])
    readings["upload_ledger.created_material_buffers"] = int(cells["material_buffers"])
    readings["upload_ledger.created_world_line_buffers"] = int(cells["world_line_buffers"])
    readings["upload_ledger.uploaded_vertex_bytes"] = int(cells["vertex_bytes"])
    readings["upload_ledger.uploaded_index_bytes"] = int(cells["index_bytes"])
    readings["upload_ledger.skin_count"] = ledger["skin_count"]
    readings["upload_ledger.skipped"] = cells["skipped"]
    readings["upload_ledger.batch_identity"] = cells["identity"]
    readings["upload_ledger.preview"] = ledger["preview"]

    for name in sorted(delta):
        print("[BENCH] phase %-28s calls=%-4s ms=%s ms_per_beat=%s"
              % (name, delta[name]["calls"], delta[name]["ms"], readings["phase.%s.ms_per_beat" % name]))
    print("[BENCH] one beat of the resident clock cost %s ms over %s beat(s) (the %s cells)"
          % (readings["duration_ms"], walked, ", ".join(BEAT_PHASES)))
    print("[BENCH] the upload ledger says: %s" % ledger["message"])

    return {"command": COMMAND,
            "preview": state.get("preview"),
            "world_frame": str(state.get("world_frame")),
            "start_frame": str(state.get("start_frame")),
            "guest_exe": os.path.abspath(gui_environment().exe),
            "readings": readings}


# BENCH-ITEM: one_beat_occupancy -- the per-phase milliseconds of one beat of the resident real-time preview, together with the upload ledger's own numbers, on real-display windows
BENCH_ITEMS = (
    bench_item("one_beat_occupancy",
               "one real-display window with the fixture session loaded in the real-time preview: the phase"
               " account (op=phases) is read twice, a run of resident beats apart, so every phase's own"
               " milliseconds per beat are on record (how many beats that run was is in the readings); the"
               " upload ledger's own cells (what this beat rebuilt, how many bytes went up, how many times"
               " it skinned, why something was skipped, and which batch that was) come from the"
               " upload_ledger window operator. Nothing is judged here: the target of one beat <= 25 ms is"
               " the reader's to apply, this item only records the numbers",
               '{"op": "phases"}',
               one_beat_occupancy),
)


def run_item(name):
    """runner 派生子进程时叫的那一半（与 registry 的约定同名）：跑一条待测项，交回它的读数。"""
    for entry in BENCH_ITEMS:
        if entry["name"] == name:
            return entry["run"]()
    raise KeyError("this module declares no item named %r (it declares %s)"
                   % (name, ", ".join(entry["name"] for entry in BENCH_ITEMS)))


if __name__ == "__main__":
    print("[BENCH-ITEM-LOCAL] %s" % json.dumps(run_item(BENCH_ITEMS[0]["name"]), ensure_ascii=False,
                                                sort_keys=True))
