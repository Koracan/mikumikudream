#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""两臂：这一拍动了一个模型，还是两个 —— **只记不判**（没有阈值、没有断言、永远不会红）。

这一条待测项的票面定的口径：

* 场景是**产品自己的存盘**长出来的两模型工程：同一份资产两条实例，只换身份（tests/two_model_project_support.py，
  model_segments / with_another_identity 那唯一一份读者就在它里面）。不新增样机字节，不动样机清单。
* 两臂只差"这一帧动了一个模型还是两个"。旋钮定死成"**新建一个键**"：给一根**没有轨**的骨写一个键
  （`set_controller_value`），那一份模型的采样器身份因此变化（MotionIdentity 只看容器地址与条数），而改已有键的
  值两份都不重绑 —— 所以臂的旋钮只能是这一种，改它就是改这一条待测项量的是什么。
* 两臂各起一台**无窗口宿主**（`--session start`，不起真窗口）：open_project -> 读一次 model_usage（基线）-> 这一臂
  的那几个键 -> 读一次 model_usage -> 点名一次装配（视口批次摘要）+ 读一次手里那张（appearance）。

读数里带什么（两臂各一份，`<臂>.` 前缀）：

* `model_usage`：逐模型那几行（index / runtime_builds / sampler_builds）的 JSON，来自 `model_usage` 那条只读算子
  （唯一来源 src/session/model_usage_cells.h；蒙皮那一格属于 appearance，不在这里）；`model_usage_before` 是这一臂
  动手之前的同一份；
* `columns`：产品自己印的那一句（`models=` / 两个合计 / 两个 `*_per_model=`），逐字抄下来 —— 合计在这一句里，
  逐模型那几行在上面那一格；
* `assembly.viewport_assembly.calls` / `.ms`：装配那一格相位（phases 算子的差），`assembly_duration_ms` 是那条
  视口批次摘要请求在我这一侧的整次往返（装配由它点名，appearance 只答手里那一张，一格都不装）；
* `assembly.skin_count` / `skin_count_by_model`：这一批字节蒙了几次、逐模型各几次（appearance 那句话里的两格）；
* `beat_duration_ms`：这一臂动手那一条请求在我这一侧的整次往返；`beat_phase.<名字>.calls|ms` 是同一个括号里
  九格相位的差；
* `single_model.*`：同一台宿主换开那份**一模型**工程，把同一条拍的第一次编辑再走一遍的同一组读数
  （`beat_duration_ms` / `assembly_duration_ms` / 那两格 skin）：它量的是"这一臂的 FK 与蒙皮在一份模型上
  花多少"，与上面那份两模型的读数并排放着，就是"两个模型 ≈ 一个模型"那句话的两半 —— **仍然只记不判**；
* `instances` / `edits` / `bone` / `frame`：这一臂自己的前提（场景里有几条实例、这一臂动了几次、写在哪根骨、
  哪一帧）。

**它不判什么**：没有阈值、没有两臂之比、没有断言 —— 读数行里没有一个数会变成判词。它也不量真窗口那两格相位
（`viewport_beat_hand_over` / `viewport_beat_upload_and_draw`）：那两格要一台真窗口才有，这一条按票面收窄成
"装配那一格 + appearance 的 skin 格"。它不判绝对性能，不判超过两个模型的规模，也不判这些重建是不是必须的。

今天这两臂分得开的是哪一格：`sampler_builds_per_model`（只动模型 1 时读 `1,2`，两个都动时读 `2,2`）；
`runtime_builds_per_model` 两臂都是 `2,2`（运行态仍是整批重建的），`skin_count_by_model` 两臂同数（装配只有整批
一个姿态身份）—— 那两格要等 03/04 落地才分得开。这是读数，不是判据：这一条一条都不会因此变红。

反证那一枪**不在这个文件里**（票面：反证只能由人手工跑）：把 B 臂改成"A 臂的走法"或把两臂都改成两个都动，
同样的命令再跑一次，读 `sampler_builds_per_model` 那一格。
"""
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, ROOT, os.path.join(ROOT, "tests"), os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import fixture_bytes as fb                              # noqa: E402 —— 动作字节的唯一读者（哪根骨有轨）
import tmp_root                                          # noqa: E402 —— 临时文件的唯一落点
from two_model_project_support import (  # noqa: E402 —— 两模型工程那一条拼法的唯一实现
    save_one_model_project, two_instance_project)
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402 —— 无窗口宿主的唯一 harness
import test_133_the_first_windowless_host as windowless  # noqa: E402 —— 宿主是哪一份二进制：只有一份实现
from control_port_support import run_code  # noqa: E402 —— 发一条请求只有一份实现

from registry import bench_item                          # noqa: E402 —— 待测项的声明：只有一份实现

#: 本文件的名字（声明里那一格命令行按它拼；改了名就与声明对不上，runner 会把那条读数标 invalid）。
MODULE = os.path.splitext(os.path.basename(__file__))[0]
ITEM = "two_models_one_move"

#: 被量的那一对样机：一份模型、一段只驱动一根骨的动作（动作里只有一条轨，见下面 BONE）。
MODEL = os.path.join("assets", "fixtures", "single-joint-pendulum.pmx")
MOTION = os.path.join("assets", "fixtures", "single-joint-pendulum.vmd")
#: 那一根"没有轨"的骨：这一条动作只驱动 支点（U+652F U+70B9），所以 棒（U+68D2）上写一个键等于新建一条 BoneTrack。
BONE = "\u68d2"
#: 写在哪一帧、写什么：平移那一格（与动作里任何键都不同），帧在动作的键域里。
FRAME = 5
POSITION = "0.1,0,0"
#: 两份实例的身份（工程里写下的那两个号）：臂**按身份**点名，不按位置。
FIRST_IDENTITY = "#1"
SECOND_IDENTITY = "#2"
#: 两臂：A = 只动模型 1（身份 #2）；B = 两个模型各动一次（#1 然后 #2）。
ONE_MODEL_EDITS = (SECOND_IDENTITY,)
TWO_MODELS_EDITS = (FIRST_IDENTITY, SECOND_IDENTITY)
#: 两臂的读数前缀（结果文件里的人读那一行按它分组）。
ONE_MODEL = "one_model"
TWO_MODELS = "two_models"
#: 九格相位的稳定名（产品那一侧同一组名字；读数按名字取，不按位置）。
PHASE_NAMES = ("edit_digest", "motion_encode", "viewport_assembly", "evaluation_replay",
               "state", "outline_and_live_range", "real_time_world_advance",
               "viewport_beat_hand_over", "viewport_beat_upload_and_draw")
#: 装配那一格相位的名字（这一条收窄成的那一格）。
ASSEMBLY_PHASE = "viewport_assembly"
CALLS_KEY = "calls"
MS_KEY = "ms"
#: 产品自己印的那几格（`名字=数字` 或 `名字=1,2`）：合计与逐模型都在同一句里，按名字取，不按位置。
CELL = re.compile(r"([a-z_]+)=([0-9]+(?:,[0-9]+)*)")


def edit_line(identity):
    """这一臂写在某一份模型上的那一条产品命令（逐字）：给没有轨的骨写一个键（新建一条轨）。"""
    return ("mmdm.invoke_operator('set_controller_value', name=%r, frame=%d, position=%r, model=%r)['data']"
            % (BONE, FRAME, POSITION, identity))


def arm_script(identities):
    """这一臂真的跑的那几行脚本（一行一条产品命令）。"""
    return "\n".join(edit_line(identity) for identity in identities)


def command_line():
    """这一条待测项真跑的那几条产品命令，按 ` | ` 拼成一行（与声明里那一格逐字相同）。"""
    return " | ".join(edit_line(identity) for identity in ONE_MODEL_EDITS + TWO_MODELS_EDITS)


def declared_command(item_name=ITEM):
    """声明里那一格的唯一一份：run_item() 交回的就是它（结果文件里那一行与源码里的字面量因此不可能漂）。"""
    for entry in BENCH_ITEMS:
        if entry["name"] == item_name:
            return entry["command"]
    raise AssertionError("this module declares no item named %r (it declares: %s)"
                         % (item_name, ", ".join(entry["name"] for entry in BENCH_ITEMS)))


def identity_problems(ran_line):
    """这一条读数量的是产品的哪一格：真的跑的那几条命令必须与声明里那一格逐字相同。"""
    declared = declared_command()
    if ran_line == declared:
        return []
    return ["%s: the product commands this item really ran are not the ones its declaration spells: ran %r,"
            " declared %r (the declaration is the identity a reader follows back to the product, so the two may"
            " not drift)" % (ITEM, ran_line, declared)]


def bone_without_a_track():
    """这一臂要写键的那根骨：动作字节里没有轨的第一根骨（期望值来自资产字节，不是本模块自己造）。

    动作里已经有轨的骨上写键只会在那条轨里加一个键（容器地址与条数都不变，采样器不重绑），那就不是这一条
    待测项量的那一件事了。
    """
    parsed = fb.vmd(fb.read_bytes(os.path.join(ROOT, MOTION)))
    driven = set(key["name"] for key in parsed["bone_keys"])
    if BONE in driven:
        raise AssertionError("the motion %s already drives the bone this item writes on (%r): a key there would"
                             " land in an existing track and no sampler would be rebound - this item's knob is"
                             " 'write a key on a bone that has no track at all'" % (MOTION, BONE))
    return BONE


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def note(line):
    print("[BENCH] " + line, flush=True)


def timed_ask(port, operator, **params):
    """一条算子调用（数据那一半与这个算子自己那几行账一起回来）与它在我这一侧的整次往返。"""
    spelled = "".join(", %s=%r" % (name, value) for name, value in sorted(params.items()))
    return timed(port, "answer = mmdm.invoke_operator(%r%s)\n"
                       "result = {'data': answer['data'], 'log': answer['log']}"
                 % (operator, spelled))


def ask(port, operator, **params):
    """一条算子调用：交回那五格（数据与那几行账在 result 里）。"""
    answer, _round_trip_ms = timed_ask(port, operator, **params)
    if answer.get("status") != "ok":
        raise AssertionError("%s did not run: %s"
                             % (operator, fold(answer.get("message") or json.dumps(answer, ensure_ascii=False))))
    return answer


def data_of(answer):
    """一条算子答案里的数据那一半（那个算子自己交出来的那一份）。"""
    return (answer.get("result") or {}).get("data") or {}


def log_of(answer):
    """一条算子答案里那几行账（产品自己写的那一句就在里面）。"""
    return (answer.get("result") or {}).get("log") or []


def phases(port):
    block = run_code(port.port, "import mmdm\nresult = mmdm.invoke_operator('phases')['data']").get("result")
    return block if isinstance(block, dict) else {}


def timed(port, code):
    """一次往返：那条请求交回来的五格，与调用方这一侧量的那一段。-> (答案, 毫秒)"""
    began = time.perf_counter()
    answer = run_code(port.port, "import mmdm\n" + code)
    return answer, (time.perf_counter() - began) * 1000.0


def delta_of(before, after):
    """两次累计读数之差：按名字减，不假设顺序，也不假设一共几个名字。"""
    delta = {}
    for name in sorted(set(before) | set(after)):
        was = before.get(name) if isinstance(before.get(name), dict) else {}
        now = after.get(name) if isinstance(after.get(name), dict) else {}
        delta[name] = {CALLS_KEY: int(now.get(CALLS_KEY) or 0) - int(was.get(CALLS_KEY) or 0),
                       MS_KEY: round(float(now.get(MS_KEY) or 0.0) - float(was.get(MS_KEY) or 0.0), 6)}
    return delta


def cells_of(text):
    """产品自己印的那几格 -> {名字: 值原文}（逐模型那一格是 `1,2` 这样的原文，一个字不改）。"""
    return dict(CELL.findall(text or ""))


def columns_of(answer):
    """`model_usage` 那条读数自己的第二格：产品自己印的那一句（三个合计与三个逐模型列都在里面）。"""
    cell = data_of(answer).get("model_usage_columns")
    if not isinstance(cell, str) or not cell.strip():
        raise AssertionError("the model_usage reading carries no 'model_usage_columns' cell (it reads %r): the"
                             " batch totals beside the per-model rows cannot be read at all" % (cell,))
    return cell


def rows_of(answer):
    """`model_usage` 那条读数自己的第一格：逐模型那几行（产品给的 JSON，本模块一个字不改）。"""
    cell = data_of(answer).get("model_usage_rows")
    try:
        rows = json.loads(cell or "null")
    except ValueError:
        rows = None
    if not isinstance(rows, list) or not rows:
        raise AssertionError("the model_usage reading carries no 'model_usage_rows' cells (it reads %r, the log"
                             " says %s): this arm's per-model counts cannot be read at all"
                             % (cell, fold(" ".join(log_of(answer)))))
    return rows


def measure_arm(label, identities, project, single):
    """一台无窗口宿主上一个臂：开工程 -> 基线 -> 这一臂动手 -> 读数 -> 装那一批字节。

    然后同一个宿主换开那份一模型工程，把**同一条拍的第一次编辑**再走一遍：这一臂的 FK 与蒙皮在
    一份模型上花多少，是"两个模型 ≈ 一个模型"那一句的另一半读数（只记不判）。
    """
    port = PortOnAHostWithNoWindow(label)
    try:
        opened = ask(port, "open_project", path=project)
        if not opened.get("result"):
            raise AssertionError("%s: the two-model project did not open: %s"
                                 % (label, fold(opened.get("message") or json.dumps(opened))))
        state = data_of(ask(port, "state"))
        order = state.get("model_order") or []
        premise = []
        if state.get("instances") != 2:
            premise.append("%s: the scene holds %r instance(s), and this item's two arms need two"
                           % (label, state.get("instances")))
        if order != [FIRST_IDENTITY, SECOND_IDENTITY]:
            premise.append("%s: the scene's identities are %r, and this item's arms name %r by identity"
                           % (label, order, [FIRST_IDENTITY, SECOND_IDENTITY]))
        if premise:
            raise AssertionError("this arm's own premise is not met: %s" % " | ".join(premise))
        before = ask(port, "model_usage")
        beat_before = phases(port)
        beat, beat_ms = timed(port, arm_script(identities))
        beat_after = phases(port)
        if beat.get("status") != "ok":
            raise AssertionError("%s: this arm's beat did not run: %s"
                                 % (label, fold(beat.get("message") or json.dumps(beat))))
        after = ask(port, "model_usage")
        assembly_before = phases(port)
        #   装配那张脸由视口批次摘要那条读数点名；appearance 只答手里那一张（它一格都不装）。
        digest, assembly_ms = timed_ask(port, "digest", scope="viewport_batch", frame=None, start_frame=None,
                                       preview=None)
        assembly_after = phases(port)
        if digest.get("status") != "ok":
            raise AssertionError("%s: this arm's batch digest reading did not run: %s"
                                 % (label, fold(digest.get("message") or json.dumps(digest))))
        appearance, appearance_ms = timed_ask(port, "appearance")
        if appearance.get("status") != "ok":
            raise AssertionError("%s: this arm's appearance reading did not run: %s"
                                 % (label, fold(appearance.get("message") or json.dumps(appearance))))
        assembly = delta_of(assembly_before, assembly_after)
        readings = {
            label + ".instances": state.get("instances"),
            label + ".edits": len(identities),
            label + ".bone": BONE,
            label + ".frame": FRAME,
            label + ".model_usage_before": json.dumps(rows_of(before), sort_keys=True),
            label + ".model_usage": json.dumps(rows_of(after), sort_keys=True),
            label + ".columns": columns_of(after),
            label + ".assembly.skin_count": cells_of(" ".join(log_of(appearance))).get("skin_count"),
            label + ".assembly.skin_count_by_model":
                cells_of(" ".join(log_of(appearance))).get("skin_count_by_model"),
            label + ".assembly_present": bool(assembly.get(ASSEMBLY_PHASE)),
            label + "." + ASSEMBLY_PHASE + ".calls": (assembly.get(ASSEMBLY_PHASE) or {}).get(CALLS_KEY),
            label + "." + ASSEMBLY_PHASE + ".ms": (assembly.get(ASSEMBLY_PHASE) or {}).get(MS_KEY),
            label + ".beat_duration_ms": round(beat_ms, 3),
            label + ".assembly_duration_ms": round(assembly_ms, 3),
        }
        beat_phases = delta_of(beat_before, beat_after)
        for name in PHASE_NAMES:
            readings[label + ".beat_phase." + name + "." + CALLS_KEY] = (beat_phases.get(name) or {}).get(CALLS_KEY)
            readings[label + ".beat_phase." + name + "." + MS_KEY] = (beat_phases.get(name) or {}).get(MS_KEY)
        #   同一台宿主、同一段代码、同一条拍的第一次编辑，只是场景里只有一份模型：两臂各记一格。
        single_readings, single_state = measure_one_model(port, label, single)
        readings.update(single_readings)
        state_after = data_of(ask(port, "state"))
        note("%s: %d edit(s) -> model_usage=%s columns=%s"
             % (label, len(identities), readings[label + ".model_usage"],
                cells_of(readings[label + ".columns"])))
        note("%s: one model, the same beat: beat %r ms, appearance %r ms; two models: beat %r ms"
             % (label, single_readings.get(label + ".single_model.beat_duration_ms"),
                single_readings.get(label + ".single_model.assembly_duration_ms"),
                readings[label + ".beat_duration_ms"]))
        note("%s: beat %r ms, the batch digest %r ms, %s calls=%r ms=%r, skins=%r/%r"
             % (label, readings[label + ".beat_duration_ms"], readings[label + ".assembly_duration_ms"],
                ASSEMBLY_PHASE, readings[label + "." + ASSEMBLY_PHASE + ".calls"],
                readings[label + "." + ASSEMBLY_PHASE + ".ms"],
                readings[label + ".assembly.skin_count"], readings[label + ".assembly.skin_count_by_model"]))
        return {"readings": readings, "state": state_after}
    finally:
        port.close()


def measure_one_model(port, label, single):
    """同一个宿主换开那份一模型工程，把同一条拍的第一次编辑走一遍：只记这一臂的两个时长与两格 skin。"""
    opened = ask(port, "open_project", path=single)
    if not opened.get("result"):
        raise AssertionError("%s: the one-model project did not open: %s"
                             % (label, fold(opened.get("message") or json.dumps(opened))))
    before = phases(port)
    beat, beat_ms = timed(port, edit_line(FIRST_IDENTITY))
    after = phases(port)
    if beat.get("status") != "ok":
        raise AssertionError("%s: the one-model beat did not run: %s"
                             % (label, fold(beat.get("message") or json.dumps(beat))))
    assembly_before = phases(port)
    digest, assembly_ms = timed_ask(port, "digest", scope="viewport_batch", frame=None, start_frame=None,
                                   preview=None)
    assembly_after = phases(port)
    if digest.get("status") != "ok":
        raise AssertionError("%s: the one-model batch digest reading did not run: %s"
                             % (label, fold(digest.get("message") or json.dumps(digest))))
    appearance, appearance_ms = timed_ask(port, "appearance")
    if appearance.get("status") != "ok":
        raise AssertionError("%s: the one-model appearance reading did not run: %s"
                             % (label, fold(appearance.get("message") or json.dumps(appearance))))
    assembly = delta_of(assembly_before, assembly_after)
    state = data_of(ask(port, "state"))
    readings = {
        label + ".single_model.edits": 1,
        label + ".single_model.instances": state.get("instances"),
        label + ".single_model.beat_duration_ms": round(beat_ms, 3),
        label + ".single_model.assembly_duration_ms": round(assembly_ms, 3),
        label + ".single_model." + ASSEMBLY_PHASE + ".calls": (assembly.get(ASSEMBLY_PHASE) or {}).get(CALLS_KEY),
        label + ".single_model." + ASSEMBLY_PHASE + ".ms": (assembly.get(ASSEMBLY_PHASE) or {}).get(MS_KEY),
        label + ".single_model.assembly.skin_count": cells_of(" ".join(log_of(appearance))).get("skin_count"),
        label + ".single_model.assembly.skin_count_by_model":
            cells_of(" ".join(log_of(appearance))).get("skin_count_by_model"),
    }
    return readings, state


def run_item():
    """两臂各起一台无窗口宿主，同一份两模型工程 -> 每臂一份只记不判的读数。"""
    identity = identity_problems(command_line())
    if identity:
        raise AssertionError("this item's identity is broken: %s" % " | ".join(identity))
    bone_without_a_track()
    exe = windowless.MMDM
    sandbox = tmp_root.tmp_dir("bench-two-models-one-move")
    project = two_instance_project(os.path.join(sandbox, "two-instances.project.json"), exe,
                                   os.path.join(ROOT, MODEL), os.path.join(ROOT, MOTION), sandbox)
    note("the two-model project this item's arms open: %s (%d instance(s) of one asset, identities %r)"
         % (project, 2, [FIRST_IDENTITY, SECOND_IDENTITY]))
    single = save_one_model_project(os.path.join(sandbox, "one-model-bench.project.json"),
                                    os.path.join(sandbox, "one-model-bench.timeline.json"), exe,
                                    os.path.join(ROOT, MODEL), os.path.join(ROOT, MOTION), cwd=ROOT)
    note("the one-model project this item's arms also open (the other half of 'two models cost one model's FK"
         " and skin'): %s" % single)
    one = measure_arm(ONE_MODEL, ONE_MODEL_EDITS, project, single)
    two = measure_arm(TWO_MODELS, TWO_MODELS_EDITS, project, single)
    readings = {}
    readings.update(one["readings"])
    readings.update(two["readings"])
    readings["duration_ms"] = int(round(two["readings"][TWO_MODELS + ".beat_duration_ms"]))
    readings["duration_ms_one_model"] = one["readings"][ONE_MODEL + ".beat_duration_ms"]
    readings["duration_ms_two_models"] = two["readings"][TWO_MODELS + ".beat_duration_ms"]
    readings["item_argv"] = self_command()
    state = two["state"]
    return {"command": declared_command(),
            "guest_exe": os.path.abspath(exe),
            "preview": state.get("preview"),
            "world_frame": "cursor frame %s (the world's own position is not a reading)"
                           % state.get("frame"),
            "start_frame": state.get("start_frame"),
            "readings": readings}


def self_command(item_name=ITEM):
    """本条目**自己的**逐字命令行（读数格 item_argv；**不占** command 那一格 —— 那一格是产品的现场）。"""
    return "python benchmarks/run_bench.py --_item %s:%s" % (MODULE, item_name)


#: 声明放在**最后**：`bench_item` 的第四个位置参数是**对象引用**（不是字符串名册），所以 run_item 必须已经存在。
# BENCH-ITEM: two_models_one_move -- one beat of a two-model project: per-model rebuild/sampler counts, the viewport assembly phase and the arm's own duration_ms, with one model edited against both (recorded, never judged)
BENCH_ITEMS = (
    bench_item("two_models_one_move",
               "one beat of the product's own two-model project (two instances of one asset, identities #1/#2,"
               " opened from a project the product saved itself): arm A writes one key on one model (a bone without"
               " a track, so that model's sampler is rebound), arm B writes one key on each model. Each arm runs on"
               " its own windowless host and records the per-model runtime/sampler/skin rows (the model_usage"
               " reading), the sentence the product prints beside them (the batch totals), the viewport assembly"
               " phase it pays to assemble the batch, that arm's own round trip, the two skin cells of that"
               " assembly, and the same beat's first edit on a one-model project (the other half of \"two models"
               " cost one model's FK and skin\", read on the same host). RECORDED AND NEVER JUDGED: no threshold,"
               " no two-arm ratio, no assertion - the arms differ"
               " in how many models this beat touched, and the reading says which cells can tell them apart today"
               " (sampler_builds_per_model) and which need the per-model invalidation of tickets 03/04"
               " (runtime_builds_per_model)",
               ("mmdm.invoke_operator('set_controller_value', name='\u68d2', frame=5, position='0.1,0,0', model='#2')['data']"
                " | "
                "mmdm.invoke_operator('set_controller_value', name='\u68d2', frame=5, position='0.1,0,0', model='#1')['data']"
                " | "
                "mmdm.invoke_operator('set_controller_value', name='\u68d2', frame=5, position='0.1,0,0', model='#2')['data']"),
               run_item),
)
