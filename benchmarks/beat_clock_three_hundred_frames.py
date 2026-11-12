#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""300 帧的墙钟（实时预览的节拍钟）：**真的数满 300 拍**、把它跨过去的那一刻夹在两个读数中间，
再内插出这一段有多长。

为什么这么量： 决定 6 的交付标准是"安静机器上 300 帧 ≈ 10.0 s"，而那个数在票 01 之前是用
**拍周期乘 300** 算出来的（验算脚本里那一格 screen_300_ms 就是 period_ms x 300）—— 乘法算的是同一个
周期，判不出"这一跑到底花了多久"。这一条待测项不乘：它读的是相位那一笔自己的计数
（real_time_world_advance.calls，就是"世界走了几拍"），从某一个号起**等它自己 +300**，并把跨过去的那一刻
内插出来。于是读数是一条真的墙钟 —— 它带着这一次运行的机器状态（前提在结果文件的 [HEADER] 里：哪一份
二进制、CPU、电源策略、机器醒着、这一跑自己量的标定）。

夹具是仓里那对单关节摆：这一票读的是**钟**的步长，不是资产。这一条路口只有钟给得出来 ——

* 那把 play:<n> 的尺子是 tick() 的**紧循环**、不经过节拍器 ⇒ 它量的是每帧的工作量，不是钟；
* 节拍器驱动的播放只有窗口动作那一条路（点那个播放按钮），而仓里这对夹具的动作只有 41 帧
  ⇒ 拿光标"播 300 帧"在这份仓里走不到；
* 而这条路**一拍就是一帧的世界**（播放时一拍推一帧，没播放时那一拍续走一帧的物理量）
  ⇒ 300 拍就是那条"300 帧的墙钟"，量它的尺子是钟自己的计数。

**只记不判**（决定 6）：绝对墙钟随机器变，所以这里不设判决、不设门槛，只把数留在
build/bench-results/ 里，连同它自己的孔径（每一拍的往返毫秒、跨过去那一刻内插的余量）。
"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, ROOT, os.path.join(ROOT, "tests"), os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_port_support import MODEL as FIXTURE_MODEL, MOTION as FIXTURE_MOTION  # noqa: E402 —— 夹具的位置只有那一份
from gui_shell_support import gui_environment                      # noqa: E402 —— 哪一份窗口二进制只有那一份
from control_port_support import (  # noqa: E402 —— 起窗口 / 发一条请求只有那一份
    Port,
    ask_the_wire,
    run_code,
)

from door import door_script      # noqa: E402 —— 开场那两次调用只有一份实现
from registry import bench_item  # noqa: E402 —— 待测项的声明只有那一份

#: 常驻那一笔在相位读数里的**自己的名字**（与产品那一侧同名；读数按名字取）。
RESIDENT_PHASE = "real_time_world_advance"
#: 要真的走满的拍数（"300 帧"）。它是一格**计数**，不是一段时长。
FRAMES = 300
#: 名义节拍周期从**定义**来（1000/30）：下面那个名义墙钟是写出来的对照，不是判据。
NOMINAL_MS = 1000.0 / 30.0
NOMINAL_WALL_CLOCK_MS = FRAMES * NOMINAL_MS
#: 走几遍（一遍一条读数）。三遍给一个散度，人读的时候不必只看一条。
WALKS = 3
#: 一遍最多等多久（毫秒）：300 拍名义 10 s，20 s 还没走满就是这一遍没量到（如实写进读数）。
WALK_TIMEOUT_MS = 20000.0

#: 这条读数逐字发的那一条**只读请求**（它同时是声明里那一格 command）：只读相位那一笔的计数。
PHASES_CODE = "import mmdm\nresult = mmdm.invoke_operator('phases')['data']"
COMMAND = ('{"type": "run_script", "code": "import mmdm\\n'
           'result = mmdm.invoke_operator(\'phases\')[\'data\']"}')

#: 装载那对夹具（每条读数都从同一个装载好的会话上取）：这里是逐字交给执行器的那串代码。
LOAD_COMMAND = ("import mmdm\n" + door_script(FIXTURE_MODEL, FIXTURE_MOTION)
                + "result = mmdm.invoke_operator('state')['data']")


def _phases(port):
    """一条只读读数：相位那一笔的计数 + 它到达的时刻（一次往返的答案里只有这五格）。"""
    sent = time.perf_counter()
    answer = ask_the_wire(port.port, json.loads(COMMAND))
    received = time.perf_counter()
    calls = ((answer.get("result") or {}).get(RESIDENT_PHASE) or {}).get("calls")
    return {"at": received, "round_trip_ms": (received - sent) * 1000.0,
            "calls": int(calls) if isinstance(calls, int) and not isinstance(calls, bool) else -1}


def _one_walk(port, frames=FRAMES):
    """真的走满 frames 拍：从第一次读到的号起等它 +frames，把跨过去的那一刻内插出来。

    内插只用在**夹住**那一拍的两个读数之间（这一个空档就是这一遍的孔径，与两条读数的往返毫秒一起写进
    读数里）。等不到（超时 / 计数不再涨）就如实交回 crossed=0，而不是编一个数。
    """
    start = _phases(port)
    if start["calls"] < 0:
        return {"crossed": 0, "why": "the %s phase is not in the reading at all" % RESIDENT_PHASE}
    target = start["calls"] + frames
    earlier = start
    samples = 0
    while True:
        one = _phases(port)
        samples += 1
        if one["calls"] >= target:
            gap_s = one["at"] - earlier["at"]
            walked = one["calls"] - earlier["calls"]
            crossing = (earlier["at"] + gap_s * (target - earlier["calls"]) / walked) if walked > 0 else one["at"]
            return {"crossed": 1, "wall_clock_ms": (crossing - start["at"]) * 1000.0,
                    "samples": samples + 1, "aperture_ms": gap_s * 1000.0,
                    "round_trip_ms": one["round_trip_ms"],
                    "beats_in_the_last_gap": walked,
                    "first_calls": start["calls"], "last_calls": one["calls"]}
        if one["at"] - start["at"] > WALK_TIMEOUT_MS / 1000.0:
            return {"crossed": 0, "why": "the count never reached +%d within %.0f ms (it went from %d to %d)"
                    % (frames, WALK_TIMEOUT_MS, start["calls"], one["calls"]), "samples": samples}
        earlier = one


def walk_three_hundred_frames():
    """一台真窗口、一对夹具、WALKS 遍 300 拍：这一条读数的全部数字。"""
    with Port(label="bench-300-frames", env={"QT_QPA_PLATFORM": "windows"}) as port:
        if port.port is None:
            raise AssertionError("the window opened no control port at all: %s"
                                 % " | ".join(port.lines[-6:]))
        loaded = run_code(port.port, LOAD_COMMAND)
        if loaded.get("status") != "ok":
            raise AssertionError("the fixture session did not open: %s"
                                 % json.dumps(loaded, ensure_ascii=False)[:400])
        state = loaded.get("result") if isinstance(loaded.get("result"), dict) else {}
        walks = [_one_walk(port) for _ in range(WALKS)]
        crossed = [one for one in walks if one["crossed"]]
        wall = sorted(one["wall_clock_ms"] for one in crossed)
        median = wall[len(wall) // 2] if wall else None
        readings = {
            "frames": FRAMES,
            #   这一条读数的墙钟：真的走满 300 拍量到的那一段（三遍取中位那一遍），单位毫秒。
            "duration_ms": round(median, 3) if median is not None else None,
            "walk_1_ms": round(walks[0]["wall_clock_ms"], 3) if walks[0]["crossed"] else "not crossed",
            "walk_2_ms": round(walks[1]["wall_clock_ms"], 3) if walks[1]["crossed"] else "not crossed",
            "walk_3_ms": round(walks[2]["wall_clock_ms"], 3) if walks[2]["crossed"] else "not crossed",
            "crossed_walks": "%d of %d" % (len(crossed), WALKS),
            #   名义值（1000/30 x 300）与它的差：写出来的对照，不是判据（绝对墙钟随机器变）。
            "nominal_ms": round(NOMINAL_WALL_CLOCK_MS, 3),
            "deviation_ppm": (round((median - NOMINAL_WALL_CLOCK_MS) / NOMINAL_WALL_CLOCK_MS * 1e6, 1)
                              if median is not None else "not crossed"),
            "beats_per_s": round(FRAMES / (median / 1000.0), 3) if median else "not crossed",
            #   这一遍自己的孔径：跨过去那一拍被夹在哪两条读数之间（内插发生在那个空档里，误差不超过半拍）、
            #   以及一条只读请求的往返（端口那条流水）。两个数都写下来，读的人自己判这条读数有多准。
            "interpolated_gap_ms": round(max(one["aperture_ms"] for one in crossed), 3) if crossed else "-",
            "round_trip_ms": round(max(one["round_trip_ms"] for one in crossed), 3) if crossed else "-",
            "reads_per_walk": crossed[0]["samples"] if crossed else "-",
        }
        return {"command": COMMAND,
                "preview": "real-time",
                "world_frame": "cursor frame %s of the loaded fixture (the world's own position is not a"
                               " reading)" % state.get("frame"),
                "start_frame": "start frame %s" % state.get("start_frame"),
                "guest_exe": os.path.abspath(gui_environment().exe),
                "readings": readings}


# BENCH-ITEM: beat_clock_three_hundred_frames -- the wall clock of 300 beats of the real-time preview's resident clock (the same beat a playback pushes one frame on), on a real-display window
BENCH_ITEMS = (
    bench_item("beat_clock_three_hundred_frames",
               "one real-display window with the fixture session loaded: the resident clock is watched through"
               " the phase account (real_time_world_advance.calls) until it has really walked 300 beats, and the"
               " moment it crossed that number is interpolated between the two readings that bracket it -- so"
               " the wall clock is measured, not the nominal period multiplied by 300. One item, three walks:"
               " the reading is the median, and each walk carries its own aperture (the gap it interpolated in"
               " and one request's round trip). Nothing is judged here:  decision 6 keeps absolute wall"
               " clock out of the criteria, and the machine premises are the result file's header",
               #   声明里这一格必须是**字面量**（收集器不 import 本模块，只读源码），所以它与
               #   COMMAND 是同一个串的两处写法；两者不一致时 runner 会把这条读数标 invalid（exit 12）。
               '{"type": "run_script", "code": "import mmdm\\n'
               'result = mmdm.invoke_operator(\'phases\')[\'data\']"}',
               walk_three_hundred_frames),
)


def run_item(name):
    """runner 派生子进程时叫的那一半（与 registry 的约定同名）：跑一条待测项，交回它的读数。"""
    for entry in BENCH_ITEMS:
        if entry["name"] == name:
            return entry["run"]()
    raise KeyError("this module declares no item named %r (it declares %s)"
                   % (name, ", ".join(entry["name"] for entry in BENCH_ITEMS)))


if __name__ == "__main__":
    #   不经 runner 也能单独跑一条（人读用）：逐字命令行与读数行一次打出来。
    print("[BENCH-ITEM-LOCAL] %s" % json.dumps(run_item(BENCH_ITEMS[0]["name"]), ensure_ascii=False,
                                                sort_keys=True))
