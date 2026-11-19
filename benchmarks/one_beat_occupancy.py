#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一拍占用：同一台真窗口上两臂的常驻实时预览每一拍的相位账与上传账（只记不判）。

两臂只有一个旋钮不同：每轨的键数。其余都是同一份固定点——同一份模型（骨数取自会话自己的状态读数，每根骨一条合成轨道）、
同一条帧域（0..7191）、同一台窗口、同一份二进制。两份动作都由 tools/mmd_harness/scale_motion.py
写出来（111 字节骨记录的唯一写侧，没有第二份布局）：

    light   每轨 73 键 => 每条骨一轨 x 73 键，与真动作 lamb-long（15037 键）同量级
    dense   每轨每帧一键（keys_per_track = span + 1）=> 骨数 x 7192 键

每臂在同一台窗口上跑两遍（同一份字节再装一次）：键总数与"每一相每拍调用几次"逐格相同——这是
样本可复现的那一半；相位自报的毫秒数是机器的事，只记不判。两臂之差由读数里的 diff.* 那几格
点名：哪一笔随键总数长、每多一个键多花多少，读的人自己看。

一遍的顺序：装（模型 + 这一臂的动作 + 实时预览）-> 热身 WARMUP_BEATS 拍 -> 读相位账 ->
等 BEATS 拍过去 -> 再读相位账 -> 读上传账与时间视图。热身那一段不属于稳态：第一拍带着管线
建立与第一份顶点流上传，它与键数无关，留在窗口里会把两臂的差搅浑。

相位账走 phases 算子（模块入口），上传账与时间视图走同一台窗口上的 invoke_operator（同一次
会话）。两臂的身份因此逐格写在读数里：动作路径、键总数、预览、世界起始帧、逐字命令行。

目标（常驻那一拍 <= 25 ms）只写在声明的理由里：这里没有门槛，也没有与存盘基线的比较。
"""
import hashlib
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, ROOT, os.path.join(ROOT, "tests"), os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import ground_truth                                    # noqa: E402 —— 真资产的定位与红契约
import tmp_root                                        # noqa: E402 —— 临时文件的唯一落点
from gui_shell_support import gui_environment           # noqa: E402 —— 哪一份窗口二进制只有那一份
from door_support import call     # noqa: E402 —— 一条算子调用的实参怎么拼只有那一份
from control_port_support import (  # noqa: E402 —— 起窗口 / 发一条请求只有那一份
    Port,
    ask_the_wire,
    run_code,
)
from mmd_harness import scale_motion                   # noqa: E402 —— 动作样本的唯一生成器

from door import door_codes                            # noqa: E402 —— 开场那两次调用只有一份实现
from registry import bench_item                        # noqa: E402 —— 待测项那份声明的唯一实现

#: 本文件的名字（声明里那一格命令行按它拼：改名 => 与声明对不上 => 这条读数自己红并点名）。
MODULE = os.path.splitext(os.path.basename(__file__))[0]

#: 这一条待测项逐字发出去的那一条只读请求（它同时是声明里那一格 command）。
PHASES_CODE = "import mmdm\nresult = mmdm.invoke_operator('phases')['data']"
COMMAND = ('{"type": "run_script", "code": "import mmdm\\n'
           'result = mmdm.invoke_operator(\'phases\')[\'data\']"}')

#: 常驻那一拍在相位账里的名字（产品那边同一组名字；读数按名字取）。
RESIDENT_PHASE = "real_time_world_advance"

#: 一拍占用的那几格：世界推进、装配、交接、上传+画。产品自己声明的那一串名字里的这四格。
BEAT_PHASES = ("real_time_world_advance", "viewport_assembly",
               "viewport_beat_hand_over", "viewport_beat_upload", "viewport_beat_draw")

#: 量的那一段有多长：等这么多次拍过去（等的是产品自报的拍数，不是钟）。
BEATS = 30

#: 一个测量位置最多开几个窗口。等拍是轮询：偶尔会多走一两拍，那一个窗口不收货（它的原始调用数
#: 就不是 BEATS），重开一段新的 BEATS 拍。挑的是"正好走了 BEATS 拍"这一段，不挑快慢。
WINDOW_TRIES = 4

#: 量之前先放过去的拍数：第一拍要把管线与第一份顶点流送上去，它不属于稳态，也不随键数变。
WARMUP_BEATS = 10

#: 每臂装几遍：同一份字节的第二遍是"样本可复现"那一半的读者（键总数与调用数逐格对得上）。
PASSES = 2

#: 两臂只差这一个旋钮：每轨的键数。dense 那一档 = span + 1（每轨每帧一键），帧域与轨道数不动。
ARM_KEYS = (("light", scale_motion.DEFAULT_KEYS_PER_TRACK),
            ("dense", scale_motion.DEFAULT_SPAN + 1))

#: 真显示：这一族读数要一台真窗口（无头那一族没有 RHI，上传账是空的）。
REAL_DISPLAY = {"QT_QPA_PLATFORM": "windows"}


def note(line):
    """待测项自己的原始输出行（runner 把最后几行抄进结果文件的转录块，红了也在那里看得见）。"""
    print("[BENCH] " + line, flush=True)


def fold(text, limit=800):
    return " / ".join(part.strip() for part in str(text or "").splitlines() if part.strip())[:limit]


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_arm_samples(directory, model):
    """两臂的样本：同一个生成器、同一个模型、同一条帧域，只有每轨键数不同。-> {arm: record}

    每一次重跑都从空目录开始：样本是生成的证据，不是随包的资产（166 MB 的那一份更不该入库）。
    """
    if os.path.isdir(directory):
        shutil.rmtree(directory)
    os.makedirs(directory)
    samples = {}
    for label, keys_per_track in ARM_KEYS:
        path = os.path.join(directory, "%s.vmd" % label)
        record = scale_motion.build_sample(path, ["bone.%04d" % index for index in range(model["bones"])],
                                           keys_per_track, span=scale_motion.DEFAULT_SPAN,
                                           model_name=model["model_name"])
        record["label"] = label
        record["sha256"] = sha256_of(path)
        note("sample %s: keys=%d tracks=%d keys/track=%d span=%d bytes=%d sha256=%s"
             % (label, record["keys"], record["tracks"], record["keys_per_track"], record["span"],
                record["bytes"], record["sha256"]))
        samples[label] = record
    return samples


def load_script(model_path, motion_path):
    """把一台空窗口装到"这一臂 + 实时预览"的那几行（逐字，读数里逐格点名）。"""
    return "\n".join(["import mmdm"]
                     + [code for _name, code in door_codes(model_path, motion_path)]
                     + ["mmdm.invoke_operator(%s)" % call("set_preview", name="real-time"),
                        "result = mmdm.invoke_operator('state')['data']"])


def run_script(port, code, what):
    answer = run_code(port.port, code)
    if answer.get("status") != "ok":
        raise AssertionError("%s: %s" % (what, fold(answer.get("message") or answer.get("stderr")
                                                    or json.dumps(answer, ensure_ascii=False))))
    return answer


def run_operator(port, name):
    """窗口算子的一条只读答案（上传账 / 时间视图都是同一条路）。"""
    answer = run_code(port.port, "import mmdm\nresult = mmdm.invoke_operator(%r)['data']" % name)
    data = answer.get("result")
    if not isinstance(data, dict):
        raise AssertionError("the window answered no data half for %s: %s"
                             % (name, fold(answer.get("message") or json.dumps(answer, ensure_ascii=False))))
    return data


def phase_block(port):
    """相位账那一块（按名字取的那几格）。"""
    block = ask_the_wire(port.port, json.loads(COMMAND)).get("result")
    return block if isinstance(block, dict) else {}


def calls_of(block, name):
    """一格相位跑了多少次；不是计数就交回 -1（缺格与不是计数分开）。"""
    reading = block.get(name) if isinstance(block, dict) else None
    if not isinstance(reading, dict):
        return -1
    calls = reading.get("calls")
    if isinstance(calls, bool) or not isinstance(calls, int):
        return -1
    return calls


def ms_of(block, name):
    """一格相位自己报的那几毫秒。"""
    reading = block.get(name) if isinstance(block, dict) else None
    if not isinstance(reading, dict):
        return None
    value = reading.get("ms")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def wait_for_beats(port, wanted):
    """等产品的拍数自己走到 wanted（等的是产品自报的那个数，不是钟）。"""
    while True:
        block = phase_block(port)
        if calls_of(block, RESIDENT_PHASE) >= wanted:
            return block


def delta_of(before, after):
    """两次累计读数之差：按名字减，不假设顺序，也不假设一共几个名字。"""
    delta = {}
    for name in sorted(set(before) | set(after)):
        calls = calls_of(after, name) - calls_of(before, name)
        was, now = ms_of(before, name), ms_of(after, name)
        delta[name] = {"calls": calls,
                       "ms": round(now - was, 6) if (was is not None and now is not None) else None}
    return delta


def per_beat_cells(delta, beats):
    """一次差值 -> 逐相位的 calls / calls_per_beat / ms / ms_per_beat（按名字铺开）。"""
    cells = {}
    for name in sorted(delta):
        cell = delta[name]
        cells[name] = {"calls": cell["calls"],
                       "calls_per_beat": round(cell["calls"] / float(beats), 6) if beats else None,
                       "ms": cell["ms"],
                       "ms_per_beat": round(cell["ms"] / beats, 6) if (beats and cell["ms"] is not None) else None}
    return cells


def occupancy_ms(cells):
    """一拍占用 = 那四个相位各自的 ms/拍 之和。"""
    total = 0.0
    for name in BEAT_PHASES:
        value = (cells.get(name) or {}).get("ms_per_beat")
        if value is not None:
            total += value
    return round(total, 6)


def measure_pass(port, model_path, sample, arm, number):
    """一遍：装 -> 热身 -> 量 BEATS 拍 -> 读上传账与时间视图。-> 读数的几格"""
    script = load_script(model_path, sample["path"])
    loaded = run_script(port, script, "the %s arm (pass %d) did not load" % (arm, number))
    state = loaded.get("result") if isinstance(loaded.get("result"), dict) else {}
    if state.get("preview") != "real-time":
        raise AssertionError("pass %d of the %s arm reports the preview %r: this reading is about the"
                             " resident beat of the real-time preview" % (number, arm, state.get("preview")))
    if state.get("has_motion") is not True:
        raise AssertionError("pass %d of the %s arm did not open a motion at all: %s"
                             % (number, arm, json.dumps(state, ensure_ascii=False)[:300]))
    started = calls_of(phase_block(port), RESIDENT_PHASE)
    if started < 0:
        raise AssertionError("the phase account carries no %s cell at all: the resident beat is not running"
                             % RESIDENT_PHASE)
    wait_for_beats(port, started + WARMUP_BEATS)
    for attempt in range(1, WINDOW_TRIES + 1):
        before = phase_block(port)
        walked_from = calls_of(before, RESIDENT_PHASE)
        after = wait_for_beats(port, walked_from + BEATS)
        delta = delta_of(before, after)
        beats = delta.get(RESIDENT_PHASE, {}).get("calls", 0)
        if beats <= 0:
            raise AssertionError("pass %d of the %s arm walked %r beats: there is nothing to divide by"
                                 % (number, arm, beats))
        if beats == BEATS:
            break
    cells = per_beat_cells(delta, beats)
    ledger = run_operator(port, "viewport_ledger")
    timeline = run_operator(port, "time_view")
    note("pass %d %-5s beats=%d tries=%d keys=%d beat_ms=%s"
         % (number, arm, beats, attempt, sample["keys"], occupancy_ms(cells)))
    for name in sorted(cells):
        note("  %-28s calls=%s calls/beat=%s ms/beat=%s"
             % (name, cells[name]["calls"], cells[name]["calls_per_beat"], cells[name]["ms_per_beat"]))
    return {"state": state, "script": script, "beats": beats, "tries": attempt, "cells": cells,
            "ledger": ledger, "timeline": timeline}


def identity_problems(item_name, ran_command):
    """这一条读数量的是产品的哪一格：真的发的那一条请求必须与声明里那一格逐字相同。"""
    declared = declared_command(item_name)
    if ran_command == declared:
        return []
    return ["%s: the request this item really sends is not the one its declaration spells: ran %r,"
            " declared %r (the declaration is the identity a reader follows back to the product, so the"
            " two may not drift)" % (item_name, ran_command, declared)]


def declared_command(item_name):
    """声明里那一格的唯一一份：run() 交回的就是它（结果文件里那一行与源码里的字面量因此不可能漂）。"""
    for entry in BENCH_ITEMS:
        if entry["name"] == item_name:
            return entry["command"]
    raise AssertionError("this module declares no item named %r (it declares: %s)"
                         % (item_name, ", ".join(entry["name"] for entry in BENCH_ITEMS)))


def self_command(item_name):
    """本条目自己的逐字命令行（读数格 item_argv；不占 command 那一格）。"""
    return "python benchmarks/run_bench.py --_item %s:%s" % (MODULE, item_name)


def joined(values):
    """把两臂各自那一格并成一条身份：两臂相同就写那一个值，不同就逐臂点名。缺的格留空。"""
    ordered = [(arm, "" if value is None else str(value)) for arm, value in values]
    if len(set(text for _arm, text in ordered)) == 1:
        return ordered[0][1]
    return " / ".join("%s %s" % (arm, text) for arm, text in ordered)


def none_difference(light, dense):
    """两臂那一格之差；任何一臂缺这一格就交回 None（缺格与 0 是两样东西）。"""
    if light is None or dense is None:
        return None
    return round(dense - light, 6)


def model_facts(port, model_path):
    """这一份模型的名字与骨数：这台窗口自己的状态读数（样机每根骨一条轨，轨数因此不必知道骨名）。"""
    run_script(port, load_script(model_path, None), "the model probe")
    answer = run_code(port.port, "import mmdm" + chr(10) + "result = mmdm.invoke_operator('state')['data']")
    state = answer.get("result") if isinstance(answer.get("result"), dict) else {}
    bones = state.get("bones")
    if not isinstance(bones, int) or bones <= 0:
        raise AssertionError("the model this item needs did not load: %r" % (state,))
    return {"model_name": state.get("model_name"), "bones": bones}


def one_beat_occupancy():
    """一台真窗口上的两臂：每一拍的相位账与上传账，加上两臂之差（同一次跑内，同一台窗口）。"""
    model_path = ground_truth.require_miku()
    passes = {}
    with Port(label="bench-one-beat", env=dict(REAL_DISPLAY)) as port:
        if port.port is None:
            raise AssertionError("the window opened no control port at all: %s"
                                 % " | ".join(port.lines[-6:]))
        model = model_facts(port, model_path)
        samples = build_arm_samples(os.path.join(tmp_root.tmp_dir("bench-one-beat"), "samples"), model)
        if samples["light"]["tracks"] != model["bones"]:
            raise AssertionError("the light sample has %d tracks while the model has %d bones: the 1x shape"
                                 " (one track per bone x 73 keys) this item is about is not the shape it got"
                                 % (samples["light"]["tracks"], model["bones"]))
        for arm, _keys in ARM_KEYS:
            passes[arm] = [measure_pass(port, model_path, samples[arm], arm, number)
                           for number in range(1, PASSES + 1)]
    identity = identity_problems("one_beat_occupancy", COMMAND)
    if identity:
        raise AssertionError("this item's identity is broken: %s" % " | ".join(identity))

    readings = {"duration_ms": occupancy_ms(passes["dense"][0]["cells"]),
                "beat_cells": ", ".join(BEAT_PHASES),
                "beats": passes["dense"][0]["beats"],
                "warmup_beats": WARMUP_BEATS,
                "passes_per_arm": PASSES,
                "phases.source": ("one real-display window, the phase table of the phases operator read twice"
                                  " around a run of resident beats, once per arm and pass"),
                "upload_ledger.source": ("the viewport_ledger window operator of that same window and session,"
                                         " read after each pass's beat run"),
                "timeline.source": ("the time_view window operator of that same window and session, read after"
                                    " each pass's beat run"),
                "item_argv": self_command("one_beat_occupancy"),
                "model": model_path,
                "model_name": model["model_name"],
                "model_bones": model["bones"]}
    for arm, _keys in ARM_KEYS:
        sample = samples[arm]
        first = passes[arm][0]
        identity_cells = {"motion": sample["path"], "keys": sample["keys"], "tracks": sample["tracks"],
                          "keys_per_track": sample["keys_per_track"], "span": sample["span"],
                          "bytes": sample["bytes"], "sha256": sample["sha256"],
                          "load_command": first["script"].replace("\n", " | "),
                          "preview": first["state"].get("preview"),
                          "world_frame": "cursor frame %s (the world's own position is not a reading)"
                                         % first["state"].get("frame"),
                          "start_frame": first["state"].get("start_frame")}
        for key, value in identity_cells.items():
            readings["arm.%s.%s" % (arm, key)] = "" if value is None else value
        for number, walked in enumerate(passes[arm], start=1):
            prefix = "arm.%s.pass%d" % (arm, number)
            readings["%s.beats" % prefix] = walked["beats"]
            readings["%s.window_tries" % prefix] = walked["tries"]
            readings["%s.duration_ms" % prefix] = occupancy_ms(walked["cells"])
            for name in sorted(walked["cells"]):
                cell = walked["cells"][name]
                readings["%s.phase.%s.calls" % (prefix, name)] = cell["calls"]
                readings["%s.phase.%s.calls_per_beat" % (prefix, name)] = cell["calls_per_beat"]
                readings["%s.phase.%s.ms" % (prefix, name)] = cell["ms"]
                readings["%s.phase.%s.ms_per_beat" % (prefix, name)] = cell["ms_per_beat"]
            ledger = walked["ledger"]
            for key in ("uploads", "skin_count", "created_vertex_buffers", "created_index_buffers",
                        "created_material_buffers", "created_world_line_buffers", "uploaded_vertex_bytes",
                        "uploaded_index_bytes", "last_scene_frame", "last_identity", "skipped"):
                if key in ledger:
                    readings["%s.ledger.%s" % (prefix, key)] = ledger[key]
            timeline = walked["timeline"]
            for key in ("rows", "cells_total", "filter", "row_model_rows"):
                if key in timeline:
                    readings["%s.timeline.%s" % (prefix, key)] = timeline[key]

    keys_difference = samples["dense"]["keys"] - samples["light"]["keys"]
    readings["diff.keys"] = keys_difference
    readings["diff.keys_ratio"] = round(samples["dense"]["keys"] / float(samples["light"]["keys"]), 6)
    light_cells, dense_cells = passes["light"][0]["cells"], passes["dense"][0]["cells"]
    for name in sorted(set(light_cells) | set(dense_cells)):
        light_cell, dense_cell = light_cells.get(name) or {}, dense_cells.get(name) or {}
        ms_read = none_difference(light_cell.get("ms_per_beat"), dense_cell.get("ms_per_beat"))
        calls_read = none_difference(light_cell.get("calls_per_beat"), dense_cell.get("calls_per_beat"))
        readings["diff.phase.%s.ms_per_beat" % name] = ms_read
        readings["diff.phase.%s.calls_per_beat" % name] = calls_read
        readings["diff.phase.%s.us_per_key_per_beat" % name] = (
            round(ms_read * 1000.0 / keys_difference, 9)
            if (ms_read is not None and keys_difference) else None)
    readings["diff.duration_ms"] = round(readings["duration_ms"]
                                         - occupancy_ms(passes["light"][0]["cells"]), 6)

    note("keys: light=%d dense=%d (x%s, +%d)"
         % (samples["light"]["keys"], samples["dense"]["keys"], readings["diff.keys_ratio"], keys_difference))
    for name in BEAT_PHASES:
        note("two arms, ms/beat of %-28s light=%s dense=%s difference=%s (us per extra key=%s)"
             % (name, light_cells.get(name, {}).get("ms_per_beat"),
                dense_cells.get(name, {}).get("ms_per_beat"),
                readings["diff.phase.%s.ms_per_beat" % name],
                readings["diff.phase.%s.us_per_key_per_beat" % name]))

    return {"command": declared_command("one_beat_occupancy"),
            "guest_exe": os.path.abspath(gui_environment().exe),
            "preview": joined([(arm, passes[arm][0]["state"].get("preview")) for arm, _keys in ARM_KEYS]),
            "world_frame": joined([(arm, "cursor frame %s (the world's own position is not a reading)"
                                          % passes[arm][0]["state"].get("frame")) for arm, _keys in ARM_KEYS]),
            "start_frame": joined([(arm, passes[arm][0]["state"].get("start_frame")) for arm, _keys in ARM_KEYS]),
            "readings": readings}


# BENCH-ITEM: one_beat_occupancy -- one beat of the resident real-time preview on two key-count arms, with the upload ledger, on one real-display window
BENCH_ITEMS = (
    bench_item("one_beat_occupancy",
               "the contract this reads: which per-beat work grows with the motion's key total. The two arms"
               " are the same model (one synthetic track per bone), the same frame domain (0..7191) and the same"
               " window, loaded"
               " with a motion generated at 73 keys per track (15038 keys) and one at 7192 keys per track"
               " (1481552 keys, one key per frame); each arm is loaded and measured twice so the key total and"
               " every phase's calls per beat can be read twice. The phase table is read twice"
               " around a run of resident beats after a warm-up, the upload ledger and the time view come from"
               " the window operators of that same session, and the readings name each arm's motion path, key"
               " total, preview, world frames and verbatim load command. Nothing is judged here: the target of"
               " one beat <= 25 ms is the reader's to apply, this item only records the numbers and their"
               " two-arm difference",
               '{"type": "run_script", "code": "import mmdm\\n'
               'result = mmdm.invoke_operator(\'phases\')[\'data\']"}',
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
