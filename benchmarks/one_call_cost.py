#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一条脚本循环里**一次算子调用**的逐次开销：median of medians，超阈值打警告、不判红。

量的是一场真实会话（标准模型 miku.pmx + 标准动作 lamb-long.vmd，路径与 sha256 进读数）上的五个算子：
no_op（到了门就回来的空调用：一次调用自己的开销，任何读数的地板）、select_key、set_frame、motion_set_key，
外加只读的 time_view 当读数算子的参照。会话与计时都在被量二进制自己的
python 入口里：脚本用 time.perf_counter() 逐次夹住每一次 mmdm.invoke_operator，控口那一侧的往返不进读数
（那是 socket 与轮询的固定开销，会把每次调用抬到毫秒量级，量到的就不是算子门了）。

set_frame 那一臂量的是**门**：physics 关、光标已经站在那一帧上。这一帧本来就要算的活（求值、物理、世界
的 identity）不属于这条警告，它们在 benchmarks/frame_cost.py 的拆解表里各自有一格；把物理开着量同一次
调用，警告响的是那一帧的活而不是产品自己的开销。

口径：ROUNDS 轮 × 每轮 CALLS_PER_ROUND 次，**每次调用单独计时**，取该轮中位数，再取 ROUNDS 个中位数的
中位数。轮中位数扔掉一轮里的长尾（调度、别的进程、解释器的周期回收），7 个中位数的中位数要 4 轮同时被
扰动才会动，所以一条待测项不必靠更多轮去压噪。每轮 51 次是奇数（中位数是真实量到的一次调用），够宽，
一轮里少数被打断的调用挪不动它；五个算子的全部调用（7 x 51 x 5）仍然只花几百毫秒。

WARNING_US 是警告线，不是判决：超过它的那一臂打一行 [WARN]，这条待测项仍然 status=measured，其余读数
照出。它只对门响 —— 也就是 set_frame 的 physics-off-同一帧那一臂；其余几臂照旧进表、照旧记数，不警告。

这条警告自己有一条反证臂：同一次跑里再量一个**故意慢**的对照（一次计时里连调 SLOW_CONTROL_CALLS 次
motion_set_key），它必须越过警告线并让同一个 warning_line() 说话；不说就红 —— 否则「警告会响」这件事
没人验证过。

会话资产拿不到不是跳过：ground_truth 抛它自己的 RequiredAssetMissing，这条待测项就不交读数（void，判词
点名缺哪个文件、去哪拿），不许换个夹具凑一个假数。

harness 不新造：开场那串调用 = tools/door.py 的 door_script；窗口二进制 = tests/gui_shell_support.py 的
gui_environment()；真资产 = tests/ground_truth.py；临时根 = tests/tmp_root.py；sha256 = tools/hashing.py；
待测项声明 = benchmarks/registry.py 的 bench_item。
"""
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, ROOT, os.path.join(ROOT, "tests"), os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import ground_truth                                   # noqa: E402 —— 真资产的定位与红契约
import hashing                                        # noqa: E402 —— 全仓唯一一份 sha256
import tmp_root                                       # noqa: E402 —— 临时文件的唯一落点
from door import door_script                          # noqa: E402 —— 开场那串调用只有一份实现
from gui_shell_support import gui_environment         # noqa: E402 —— 窗口二进制在哪：只有一份实现
from registry import bench_item                       # noqa: E402 —— 待测项的声明：只有一份实现

MODULE = os.path.splitext(os.path.basename(__file__))[0]
ITEM_NAME = "one_call_cost"
SCRIPT_NAME = "one-call-cost.py"

#: 轮数。7 是奇数：中位数落在真正量到的一轮上，4 轮同时被扰动才会移动它 —— 足够压住调度抖动，又不至于
#: 让一条待测项为了「更稳」多跑几十秒。
ROUNDS = 7

#: 每轮调用次数。51 是奇数：轮中位数是真实一次调用；够宽，让一轮里少数被打断的调用挪不动它；够窄，
#: 四个算子加一条对照的调用总数仍然只有几千次。
CALLS_PER_ROUND = 51

#: 一次脚本循环里一次调用允许贵到这个数（微秒）。这是用户定的目标量级：超过它只打警告，读数照记。
WARNING_US = 20.0

#: 每个算子正式计轮之前先空跑几次（把第一次触碰的冷路径排除在读数之外；冷路径本身不是「循环调用」）。
WARMUP_CALLS = 20

#: 故意慢的对照：一次计时里连调这么多次 motion_set_key。它只用来证明警告线真的会响。
SLOW_CONTROL_CALLS = 100
SLOW_CONTROL_LABEL = "the slow control (%d motion_set_key calls per timed call)" % SLOW_CONTROL_CALLS

#: 门的名字：physics 关、光标已经站在那一帧上。警告线只对这条臂响，别的臂是这一帧的活。
DOOR_LABEL = "set_frame (door: physics off, same frame)"

#: 表里的算子（顺序就是读数里的顺序）；no_op 是地板（到了门就回来，不读不写），time_view 是读数算子的参照
#: （它读时间线、装配自己的 data cell），set_frame 那一格是门（physics off、同一帧），其余两条是脚本会
#: 循环调的动作。
OPERATORS = ("no_op", "select_key", DOOR_LABEL, "motion_set_key", "time_view")

#: 被量二进制里那段脚本：开场 -> 找一个带键的骨行 -> 五个算子各量一遍 -> 故意慢的对照。脚本自己计时
#: （perf_counter 逐次夹住 invoke_operator），把每轮中位数与中位数之中位数一起交回。
MEASURE_SCRIPT = '''import json
import sys
import time

import mmdm

model, motion = sys.argv[1], sys.argv[2]
@OPENING@
rows = mmdm.invoke_operator('row_model')['data']['rows']
keyed = [row for row in rows if row.get('kind') == 'bone' and row.get('key_frames')]
if not keyed:
    raise SystemExit('this session has no bone row that holds a key, so there is no key to select')
bone = keyed[0]
row = bone['identity']
frame = bone['key_frames'][0]


def call_no_op(index):
    return mmdm.invoke_operator('no_op')


def call_select_key(index):
    return mmdm.invoke_operator('select_key', row=row, frame=frame, mode='replace')


def call_set_frame(index):
    return mmdm.invoke_operator('set_frame', frame=frame)


def call_motion_set_key(index):
    return mmdm.invoke_operator('motion_set_key', bone=bone['name'], frame=frame,
                                translation=[0.01 + index * 1e-6, 0.0, 0.0])


def call_time_view(index):
    return mmdm.invoke_operator('time_view')['data']


def call_slow(index):
    for inner in range(@SLOW_CALLS@):
        mmdm.invoke_operator('motion_set_key', bone=bone['name'], frame=frame + 1 + inner,
                             translation=[0.02 + inner * 1e-6, 0.0, 0.0])


OPERATORS = (('no_op', call_no_op), ('select_key', call_select_key),
             ('motion_set_key', call_motion_set_key), ('time_view', call_time_view),
             ('@SLOW_LABEL@', call_slow), ('@DOOR_LABEL@', call_set_frame))


def median(values):
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return 0.5 * (ordered[middle - 1] + ordered[middle])


def measure(call, warmup):
    for _ in range(warmup):
        call(0)
    round_medians, samples = [], []
    for _round in range(@ROUNDS@):
        values = []
        for index in range(@CALLS@):
            began = time.perf_counter()
            call(index)
            values.append((time.perf_counter() - began) * 1000000.0)
        round_medians.append(median(values))
        samples.extend(values)
    return {'round_medians_us': [round(value, 3) for value in round_medians],
            'median_of_medians_us': round(median(round_medians), 3),
            'min_us': round(min(samples), 3),
            'calls': @ROUNDS@ * @CALLS@}


state = mmdm.invoke_operator('state')['data']
result = {'rounds': @ROUNDS@, 'calls_per_round': @CALLS@, 'warmup_calls': @WARMUP@,
          'slow_control_calls': @SLOW_CALLS@,
          'session': {key: state.get(key) for key in ('profile', 'profile_origin', 'physics', 'substeps',
                                                      'start_frame', 'end_frame', 'frame', 'preview')},
          'row_model_rows': len(rows), 'keyed_bone_rows': len(keyed),
          'row': {'identity': row, 'bone': bone['name'], 'frame': frame},
          'operators': {}}
for name, call in OPERATORS:
    if name == '@DOOR_LABEL@':
        #   The door is the physics cell off on the frame the cursor already stands on: what a move of this
        #   frame costs (evaluation, physics, the world identity) belongs to the frame, not to the call.
        mmdm.invoke_operator('switch_physics', on=False)
        mmdm.invoke_operator('set_frame', frame=frame)
        result['operators'][name] = measure(call, @WARMUP@)
        mmdm.invoke_operator('switch_physics', on=True)
        continue
    result['operators'][name] = measure(call, 1 if call is call_slow else @WARMUP@)
print('RESULT ' + json.dumps(result, ensure_ascii=False))
'''

RESULT_MARK = "RESULT "

def fold(text, limit=400):
    """一段多行文本压成一行（它要落进 [ITEM] 那一行里）。"""
    return " | ".join(part.strip() for part in (text or "").splitlines() if part.strip())[:limit]


def declared_command(item_name=ITEM_NAME):
    """声明里那一格的唯一一份：run() 交回的就是它（两处不可能漂）。"""
    for entry in BENCH_ITEMS:
        if entry["name"] == item_name:
            return entry["command"]
    raise AssertionError("this module declares no item named %r" % (item_name,))


def measure_script(model, motion):
    """这一段脚本（开场调用插进来，常量替换成具名常量）：写进这一跑的临时根里。"""
    return (MEASURE_SCRIPT.replace("@OPENING@", door_script(model, motion))
            .replace("@DOOR_LABEL@", DOOR_LABEL)
            .replace("@SLOW_LABEL@", SLOW_CONTROL_LABEL)
            .replace("@SLOW_CALLS@", str(SLOW_CONTROL_CALLS))
            .replace("@ROUNDS@", str(ROUNDS))
            .replace("@CALLS@", str(CALLS_PER_ROUND))
            .replace("@WARMUP@", str(WARMUP_CALLS)))


def script_path(model, motion):
    directory = tmp_root.tmp_dir("bench-one-call-cost")
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, SCRIPT_NAME)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(measure_script(model, motion))
    return path


def run_script(exe, path, model, motion):
    """被量二进制自己的 python 入口跑一段脚本 -> (它交回的读数, 逐字命令行, 进程墙钟毫秒)。"""
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    argv = [exe, "python", path, "--", model, motion]
    began = time.perf_counter()
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, cwd=ROOT)
    process_ms = (time.perf_counter() - began) * 1000.0
    if proc.returncode != 0:
        raise AssertionError("the measuring process did not conclude (rc=%d): %s"
                             % (proc.returncode, fold((proc.stdout or "") + (proc.stderr or "")), 1200))
    for line in (proc.stdout or "").splitlines():
        if line.startswith(RESULT_MARK):
            return json.loads(line[len(RESULT_MARK):]), argv, process_ms
    raise AssertionError("the measuring process printed no %s line at all: %s"
                         % (RESULT_MARK.strip(), fold((proc.stdout or "") + (proc.stderr or "")), 1200))


def shape_of(argv, model, motion):
    """真的那条命令行 -> 与本机无关的形状（exe、真资产、临时根换成占位符）。

    声明必须是源码里的字面量（收集器读 AST、不 import 本模块），而真的那条带着随机器变的绝对路径；
    那几格逐一进读数（real_command 与 asset.*），形状留在声明里与这一跑对账。
    """
    mapping = {argv[0]: "<the window binary>", model: "<miku.pmx>", motion: "<lamb-long.vmd>"}
    out = []
    for index, token in enumerate(argv):
        if token in mapping:
            out.append(mapping[token])
        elif index == 2:
            out.append("<scratch>/" + SCRIPT_NAME)
        else:
            out.append(token)
    return " ".join(out)


def identity_problems(argv, model, motion):
    """这一跑真的跑的那条命令行（形状）必须与声明里那一格逐字相同。"""
    declared, measured = declared_command(), shape_of(argv, model, motion)
    if declared == measured:
        return []
    return ["the command line this item really ran is not the one its declaration spells: measured %r,"
            " declared %r (the declaration is the identity a reader follows back to the process, so the"
            " two may not drift)" % (measured, declared)]


def median_of_medians(payload, name):
    record = payload.get("operators", {}).get(name)
    if not isinstance(record, dict) or not isinstance(record.get("median_of_medians_us"), (int, float)):
        raise AssertionError("this run handed back no median-of-medians reading for %r (it measured: %s)"
                             % (name, ", ".join(sorted(payload.get("operators", {}))) or "(nothing)"))
    return float(record["median_of_medians_us"])


def warning_line(name, microseconds):
    """一条读数越过 WARNING_US 时的那一行；没越线就是空串（警告是给人看的，不是判决）。"""
    if microseconds <= WARNING_US:
        return ""
    return ("[WARN] %s: %.3f us per call is over the %.1f us one looped call is held to on this machine"
            " (an absolute magnitude reading: this item stays measured and judges nothing)"
            % (name, microseconds, WARNING_US))


def table_row(name, microseconds):
    if name == DOOR_LABEL:
        return ("[BENCH]   %-14s %10.3f us   the door: over %.1f us: %s"
                % (name, microseconds, WARNING_US, "yes" if microseconds > WARNING_US else "no"))
    return ("[BENCH]   %-14s %10.3f us   (recorded; the %.1f us line is the door's, not this arm's)"
            % (name, microseconds, WARNING_US))


def one_call_cost():
    """待测项：一场真实会话上四个算子的逐次开销，外加一条故意慢的对照。"""
    model = ground_truth.require_miku()
    motion = ground_truth.require_lamb()
    exe = os.path.abspath(gui_environment().exe)
    path = script_path(model, motion)
    payload, argv, process_ms = run_script(exe, path, model, motion)

    identity = identity_problems(argv, model, motion)
    if identity:
        raise AssertionError("this item's identity is broken: " + " | ".join(identity))

    values = {}
    for name in OPERATORS:
        values[name] = median_of_medians(payload, name)
    slow_us = median_of_medians(payload, SLOW_CONTROL_LABEL)

    print("[BENCH] one call in a script loop, median of medians: %d rounds x %d calls per operator,"
          " every call timed on its own (perf_counter, inside the measured binary)"
          % (ROUNDS, CALLS_PER_ROUND))
    session = payload.get("session") or {}
    print("[BENCH] session: %s + %s (%s row(s), %s keyed bone track(s)), profile %s, physics %s,"
          " %s substep(s), frames [%s, %s]"
          % (model, motion, payload.get("row_model_rows"), payload.get("keyed_bone_rows"),
             session.get("profile"), session.get("physics"), session.get("substeps"),
             session.get("start_frame"), session.get("end_frame")))
    for name in OPERATORS:
        print(table_row(name, values[name]))
    warnings = [warning_line(DOOR_LABEL, values[DOOR_LABEL])]
    warnings = [line for line in warnings if line]
    for line in warnings:
        print(line)
    print("[BENCH] the deliberately slow control: %d motion_set_key calls inside one timed call ->"
          " %.3f us (median of medians)" % (SLOW_CONTROL_CALLS, slow_us))
    slow_warning = warning_line("the slow control", slow_us)
    if not slow_warning:
        raise AssertionError("this item's warning arm is broken: the deliberately slow control measured"
                             " %.3f us per timed call and the %.1f us warning stayed silent, so nothing in"
                             " this run proves the warning can fire" % (slow_us, WARNING_US))
    print("[BENCH] the warning arm, the line it would print: " + slow_warning)

    readings = {
        "duration_ms": round(values["select_key"] / 1000.0, 6),
        "rounds": ROUNDS,
        "calls_per_round": CALLS_PER_ROUND,
        "calls_per_operator": ROUNDS * CALLS_PER_ROUND,
        "warmup_calls": WARMUP_CALLS,
        "warning_threshold_us": WARNING_US,
        "estimator": ("one call timed on its own per sample: the median of %d round medians, each round"
                      " the median of %d separately timed calls (perf_counter, microseconds)"
                      % (ROUNDS, CALLS_PER_ROUND)),
        "table": " | ".join(table_row(name, values[name]) for name in OPERATORS),
        "warned": " | ".join(warnings) or "none",
        "warning_covers": ("the door only: set_frame with the physics cell off on the frame the cursor already"
                           " stands on (%r); the other arms are this frame's own work and are recorded, never"
                           " warned" % DOOR_LABEL),
        "warning_arm": ("green (the deliberately slow control measured %.3f us per timed call and the same"
                        " warning_line() named it)" % slow_us),
        "session.profile": session.get("profile"),
        "session.profile_origin": session.get("profile_origin"),
        "session.physics": session.get("physics"),
        "session.substeps": session.get("substeps"),
        "session.start_frame": session.get("start_frame"),
        "session.end_frame": session.get("end_frame"),
        "session.frame": session.get("frame"),
        "asset.model": model,
        "asset.model_sha256": hashing.sha256_file(model),
        "asset.model_bytes": os.path.getsize(model),
        "asset.motion": motion,
        "asset.motion_sha256": hashing.sha256_file(motion),
        "asset.motion_bytes": os.path.getsize(motion),
        "row_model_rows": payload.get("row_model_rows"),
        "keyed_bone_rows": payload.get("keyed_bone_rows"),
        "row.identity": (payload.get("row") or {}).get("identity"),
        "row.bone": (payload.get("row") or {}).get("bone"),
        "row.frame": (payload.get("row") or {}).get("frame"),
        "slow_control.median_of_medians_us": slow_us,
        "slow_control.calls_per_timed_call": SLOW_CONTROL_CALLS,
        "slow_control.over_20us": "yes" if slow_us > WARNING_US else "no",
        "item_argv": "python benchmarks/run_bench.py --_item %s:%s" % (MODULE, ITEM_NAME),
        "real_command": " ".join(argv),
        "process_ms": round(process_ms, 3),
    }
    for name in OPERATORS:
        record = payload["operators"][name]
        readings["median_of_medians_us.%s" % name] = values[name]
        readings["round_medians_us.%s" % name] = " / ".join("%.3f" % value
                                                            for value in record["round_medians_us"])
        readings["min_us.%s" % name] = record["min_us"]
    readings["door.over_20us"] = "yes" if values[DOOR_LABEL] > WARNING_US else "no"

    return {"command": declared_command(),
            "guest_exe": exe,
            "preview": session.get("preview"),
            "world_frame": ("the row %s holds a key at frame %s; the session's segment is [%s, %s]"
                            % ((payload.get("row") or {}).get("identity"),
                               (payload.get("row") or {}).get("frame"),
                               session.get("start_frame"), session.get("end_frame"))),
            "start_frame": session.get("start_frame"),
            "readings": readings}


# BENCH-ITEM: one_call_cost -- what one operator call costs when a script loops it, median of medians over rounds of separately timed calls on the real miku.pmx + lamb-long.vmd session
BENCH_ITEMS = (
    bench_item("one_call_cost",
               "the per-call overhead a script pays when it loops one operator (no_op as the floor - it"
               " reaches the door and returns -, select_key, set_frame as the door - physics off, same"
               " frame -, motion_set_key, and the read-only time_view as the reading's reference), measured"
               " in the product's"
               " own python entry on the real session (miku.pmx + lamb-long.vmd, their paths and sha256"
               " in the readings): 7 rounds of 51 calls, every call timed on its own, the median of each"
               " round and then the median of those medians. The door over 20 us prints a warning"
               " line and keeps status=measured (an absolute magnitude on this machine, never a"
               " verdict; the physics and the evaluation a frame move pays are this frame's work and are"
               " recorded by the frame_cost item, never warned here); the same run also times a"
               " deliberately slow control so that the warning is proven to fire",
               #   这一格必须是字面量（收集器读 AST、不 import 本模块）：机器会变的那几格写占位符，
               #   真的那条命令行在读数格 real_command 里，asset.* 两格是那份资产的身份。
               "<the window binary> python <scratch>/one-call-cost.py -- <miku.pmx> <lamb-long.vmd>",
               one_call_cost),
)


def run_item(name):
    """runner 派生子进程时叫的那一半（与 registry 的约定同名）。"""
    for entry in BENCH_ITEMS:
        if entry["name"] == name:
            return entry["run"]()
    raise KeyError("this module declares no item named %r (it declares %s)"
                   % (name, ", ".join(entry["name"] for entry in BENCH_ITEMS)))


if __name__ == "__main__":
    #   不经 runner 也能单独跑一条（人读用）。
    print("[BENCH-ITEM-LOCAL] %s" % json.dumps(run_item(ITEM_NAME), ensure_ascii=False, sort_keys=True))
