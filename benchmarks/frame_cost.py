#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一帧的账：门、View 的 identity、世界的 identity、求值、物理（含写回折叠），以及换帧与拖动播放头各自的代价。

## 拆解表是怎么量出来的

同一次跑、同一场会话（真资产 miku.pmx + lamb-long.vmd）里量四条臂，每一轮四条臂挤在一起量（机器状态
一变，四条一起变），轮中位数再取中位数：

    A 门            physics off、同一帧：这一次调用自己（算子门 + 参数 + 答复 + 一行 log + 退回 python）
    B physics off 向前一帧：世界不跑，只把这一帧求值出来
    C physics on  同一帧：世界站在这一帧上、一个 substep 都不走（命中）
    D physics on  向前一帧：这一帧本来就要算的活

拆解表逐行是这四条臂的差：

    door           = A 的「调用总时长 - 世界读数时长」
    view identity  = B 的同一条差 - door（一次换帧写两遍 View，每遍三个 identity）
    world identity = C 的世界读数（命中：不算物理、不算求值，只算世界的 key）
    evaluation     = D 的 evaluation_replay 相位增量（会话自己的相位账）
    physics+fold   = D 的世界读数 - world identity - evaluation - (B 的世界读数 - B 的求值)

最后那一行把物理与写回折叠放在一起：产品没有把折叠单独记成一格（这是本条目量不出来的那一刀，票面写明）。

## 预算

换帧与拖动播放头各自带一个明说的预算：播放一帧的时间（timeline 读数自己的 fps，30 fps 就是 33.3 ms）里，
一次换帧 / 一次播放头移动允许多少。预算是一格读数（held / NOT held），不是判决：这条待测项不因此变红。

## 20 µs 的警告不在这里

门的 20 µs 警告只有一处：benchmarks/one_call_cost.py 里那条 set_frame（physics off、同一帧）。
本条目只记拆解表与两条预算，不打警告、不判红。

## 它唯一会红的地方

读数的前提：每条臂真的做了它名字说的那件事（门与世界命中不走 substep、换帧走满 substeps、求值恰好一次、
跳帧走掉的帧数等于两帧之差）。一次跑里同一条前提函数喂给它一份被改坏的臂，必须红并点名 —— 否则前提
自己没被验证过。资产拿不到不是跳过：ground_truth 抛它自己的 RequiredAssetMissing，这条待测项就不交读数。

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
ITEM_NAME = "frame_cost"
SCRIPT_NAME = "frame-cost.py"

#: 轮数与每轮每次臂的调用次数：7 个轮中位数再取中位数（4 轮同时被扰动才动），每轮 21 次够让中位数落在
#: 真实量到的一次调用上。两条合起来让拆解表在别的活同时在跑时仍然读得出来。
ROUNDS = 7
CALLS_PER_ROUND = 21

#: 读数站的那一帧：不是起始帧（世界在那一帧上被种下，读到的会是种子那一帧的账），而是动作中段的一帧。
THE_FRAME = 10

#: 播放头那几条臂：(从哪一帧, 到哪一帧)。向前三档用来看代价是不是按跳过的帧数长，最后一档看往回跳。
PLAYHEAD_ARMS = ((0, 30), (0, 150), (0, 300), (300, 0))

#: 每条播放头臂量几次（一次 0->300 就是三百多毫秒，再多就跑不完了）。
PLAYHEAD_SAMPLES = 3

#: 世界重建那条臂量几次：它把世界整个拆了重建，只用来把「往回跳要重建」与「向前跳只走一帧」分开。
REBUILD_SAMPLES = 5

PREVIEWS = ("real-time", "export")
RESULT_MARK = "RESULT "

#: 被量二进制里那段脚本：开场 -> 每一轮量四条臂 -> 两个 preview 各量播放头 -> 世界重建。
MEASURE_SCRIPT = '''import json
import sys
import time

import mmdm

model, motion = sys.argv[1], sys.argv[2]

@OPENING@


def call(operator, **params):
    return mmdm.invoke_operator(operator, **params)


def ledger():
    phase = call('phases', samples=0)['data']['evaluation_replay']
    return phase['calls'], phase['ms']


def one(action):
    calls_before, ms_before = ledger()
    began = time.perf_counter()
    action()
    microseconds = (time.perf_counter() - began) * 1000000.0
    calls_after, ms_after = ledger()
    readings = call('world_diagnostics')['data']
    return {'us': microseconds,
            'world_us': readings['elapsed_ms'] * 1000.0,
            'eval_us': (ms_after - ms_before) * 1000.0,
            'eval_calls': calls_after - calls_before,
            'substeps': readings['substeps'],
            'world_builds': readings['world_builds']}


def median(values):
    ordered = sorted(values)
    return ordered[len(ordered) // 2]


def summarize(rows):
    return {'us': median([row['us'] for row in rows]),
            'world_us': median([row['world_us'] for row in rows]),
            'eval_us': median([row['eval_us'] for row in rows]),
            'outside_us': median([row['us'] - row['world_us'] for row in rows]),
            'world_minus_eval_us': median([row['world_us'] - row['eval_us'] for row in rows]),
            'eval_calls': median([row['eval_calls'] for row in rows]),
            'substeps': median([row['substeps'] for row in rows]),
            'world_builds': median([row['world_builds'] for row in rows])}


def take(action, calls):
    return summarize([one(action) for _ in range(calls)])


def a_walk_from(start):
    seq = [start]

    def walk():
        seq[0] += 1
        return call('set_frame', frame=seq[0])

    return walk


frame = @FRAME@
calls = @CALLS@
rounds = []
for _round in range(@ROUNDS@):
    record = {}
    call('switch_physics', on=False)
    call('set_frame', frame=frame)
    record['door'] = take(lambda: call('set_frame', frame=frame), calls)
    record['physics_off_forward'] = take(a_walk_from(frame), calls)
    call('switch_physics', on=True)
    for preview in ('real-time', 'export'):
        call('set_preview', name=preview)
        call('set_frame', frame=frame)
        call('set_frame', frame=frame)
        record[preview + ':same'] = take(lambda: call('set_frame', frame=frame), calls)
        record[preview + ':forward'] = take(a_walk_from(frame), calls)
    rounds.append(record)


def across_rounds(name, field):
    return median([record[name][field] for record in rounds])


arms = {}
for name in rounds[0]:
    arms[name] = {field: across_rounds(name, field) for field in rounds[0][name]}


def jump(preview, start, target, samples):
    call('set_preview', name=preview)
    rows = []
    for _ in range(samples):
        call('set_frame', frame=start)
        rows.append(one(lambda: call('set_frame', frame=target)))
    return summarize(rows)


jumps = {}
for preview in ('real-time', 'export'):
    for start, target in @JUMPS@:
        jumps['%s:%d->%d' % (preview, start, target)] = jump(preview, start, target, @SAMPLES@)

call('set_preview', name='real-time')
call('set_frame', frame=frame)
rebuilds = []
for _ in range(@REBUILDS@):
    call('reset_physics')
    rebuilds.append(one(lambda: call('set_frame', frame=frame)))

state = call('state')['data']
result = {'session': {key: state.get(key) for key in ('profile', 'profile_origin', 'physics', 'substeps',
                                                     'start_frame', 'end_frame', 'frame')},
          'timeline': call('timeline')['data'],
          'frame': frame,
          'calls_per_arm': calls,
          'rounds': @ROUNDS@,
          'playhead_samples': @SAMPLES@,
          'arms': arms,
          'jumps': jumps,
          'rebuild': summarize(rebuilds),
          'row_model_rows': len(call('row_model')['data']['rows'])}
print('RESULT ' + json.dumps(result, ensure_ascii=False))
'''


def fold(text, limit=1200):
    """一段多行文本压成一行（它要落进 [ITEM] 那一行里）。"""
    return " | ".join(part.strip() for part in (text or "").splitlines() if part.strip())[:limit]


def note(line):
    print("[BENCH] " + line, flush=True)


def declared_command(item_name=ITEM_NAME):
    """声明里那一格的唯一一份：run() 交回的就是它（两处不可能漂）。"""
    for entry in BENCH_ITEMS:
        if entry["name"] == item_name:
            return entry["command"]
    raise AssertionError("this module declares no item named %r" % (item_name,))


def measure_script(model, motion):
    return (MEASURE_SCRIPT.replace("@OPENING@", door_script(model, motion))
            .replace("@FRAME@", str(THE_FRAME))
            .replace("@CALLS@", str(CALLS_PER_ROUND))
            .replace("@ROUNDS@", str(ROUNDS))
            .replace("@JUMPS@", repr(PLAYHEAD_ARMS))
            .replace("@SAMPLES@", str(PLAYHEAD_SAMPLES))
            .replace("@REBUILDS@", str(REBUILD_SAMPLES)))


def script_path(model, motion):
    directory = tmp_root.tmp_dir("bench-frame-cost")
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
                             % (proc.returncode, fold((proc.stdout or "") + (proc.stderr or ""))))
    for line in (proc.stdout or "").splitlines():
        if line.startswith(RESULT_MARK):
            return json.loads(line[len(RESULT_MARK):]), argv, process_ms
    raise AssertionError("the measuring process printed no %s line at all: %s"
                         % (RESULT_MARK.strip(), fold((proc.stdout or "") + (proc.stderr or ""))))


def shape_of(argv, model, motion):
    """真的那条命令行 -> 与本机无关的形状（exe、真资产、临时根换成占位符）。"""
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


def the_table(arms, preview):
    """拆解表：四条臂的差，逐行一个 µs 数。"""
    door = arms["door"]["outside_us"]
    view = arms["physics_off_forward"]["outside_us"] - door
    identity = arms[preview + ":same"]["world_us"]
    evaluation = arms[preview + ":forward"]["eval_us"]
    physics = (arms[preview + ":forward"]["world_us"] - identity - evaluation
               - arms["physics_off_forward"]["world_minus_eval_us"])
    measured = arms[preview + ":forward"]["us"]
    total = door + view + identity + evaluation + physics
    return {"door": door, "view_identity": view, "world_identity": identity, "evaluation": evaluation,
            "physics_and_write_back": physics, "sum": total, "measured": measured,
            "residual": measured - total}


TABLE_ROWS = (("door", "door"), ("view_identity", "view-identity"),
              ("world_identity", "world-identity"), ("evaluation", "evaluation"),
              ("physics_and_write_back", "physics-and-write-back"))


def table_text(table):
    return " ".join("%s %.1f" % (label.replace(" ", "-"), table[key]) for key, label in TABLE_ROWS) + \
        " | sum %.1f | measured %.1f | residual %.1f" % (table["sum"], table["measured"], table["residual"])


def arm_problems(arms, jumps, substeps_per_frame):
    """每一条臂真的做了它名字说的那件事：空 = 这份读数量的是它自己说的那几件事。

    substeps 与 evaluation_replay 的次数是产品自己给的（world_diagnostics 与 phases 两格），不是本条目声明的。
    """
    problems = []

    def want(name, field, expected):
        row = arms.get(name)
        if row is None:
            problems.append("%s: this reading has no such arm, so nothing measured what its row says" % name)
            return
        got = row.get(field)
        if got != expected:
            problems.append("%s: its %s is %r, and the arm that measures what its name says has %r (the row"
                            " would not be the row it is named after)" % (name, field, got, expected))

    want("door", "substeps", 0)
    want("door", "eval_calls", 0)
    want("physics_off_forward", "substeps", 0)
    want("physics_off_forward", "eval_calls", 1)
    for preview in PREVIEWS:
        want(preview + ":same", "substeps", 0)
        want(preview + ":same", "eval_calls", 0)
        want(preview + ":forward", "substeps", substeps_per_frame)
        want(preview + ":forward", "eval_calls", 1)
    for preview in PREVIEWS:
        for start, target in PLAYHEAD_ARMS:
            name = "%s:%d->%d" % (preview, start, target)
            row = jumps.get(name)
            if row is None:
                problems.append("%s: this reading has no such playhead arm" % name)
                continue
            walked = target - start if target > start else 1
            if row.get("substeps") != substeps_per_frame * walked:
                problems.append("%s: it took %r substep(s) and a move that walks %d frame(s) at %d substep(s)"
                                " per frame takes %d" % (name, row.get("substeps"), walked,
                                                          substeps_per_frame, substeps_per_frame * walked))
    return problems


def counter_proof(arms, jumps, substeps_per_frame):
    """同一条前提函数，喂给它一条被改坏的臂（门走了 substep），必须红并点名它。"""
    doctored = {name: dict(fields) for name, fields in arms.items()}
    doctored["door"]["substeps"] = substeps_per_frame * 3
    problems = arm_problems(doctored, jumps, substeps_per_frame)
    needles = ["door", "substeps"]
    unnamed = [needle for needle in needles if needle not in " | ".join(problems)]
    if not problems or unnamed:
        raise AssertionError("this item's premise spins on nothing: an arm named 'door' that took three"
                             " frames worth of substeps left the premise %s"
                             % ("green" if not problems else "red without naming " + " / ".join(unnamed)))
    return problems


def budget_text(microseconds, budget_us):
    if microseconds <= budget_us:
        return "held (%.1f ms of a %.1f ms playback frame, %.1f%%)" % (
            microseconds / 1000.0, budget_us / 1000.0, 100.0 * microseconds / budget_us)
    return "NOT held (%.1f ms against a %.1f ms playback frame: %.1fx)" % (
        microseconds / 1000.0, budget_us / 1000.0, microseconds / budget_us)


def frame_cost():
    """待测项：一帧的拆解表，外加换帧与拖动播放头的代价和它们各自的预算。"""
    model = ground_truth.require_miku()
    motion = ground_truth.require_lamb()
    exe = os.path.abspath(gui_environment().exe)
    path = script_path(model, motion)
    payload, argv, process_ms = run_script(exe, path, model, motion)

    identity = identity_problems(argv, model, motion)
    if identity:
        raise AssertionError("this item's identity is broken: " + " | ".join(identity))

    session = payload.get("session") or {}
    timeline = payload.get("timeline") or {}
    substeps_per_frame = int(session.get("substeps") or 0)
    if substeps_per_frame <= 0:
        raise AssertionError("this run's session took %r substep(s) per frame, and a session with no physics is"
                             " not the session this table is about" % (session.get("substeps"),))
    fps = float(timeline.get("fps") or 0)
    if fps <= 0:
        raise AssertionError("this run's timeline answered no positive fps (%r), so a playback frame has no"
                             " length to hold the readings against" % (timeline.get("fps"),))

    arms = payload["arms"]
    jumps = payload["jumps"]
    premise = arm_problems(arms, jumps, substeps_per_frame)
    proof = counter_proof(arms, jumps, substeps_per_frame)
    if premise:
        raise AssertionError("this reading's own premise is not met: " + " | ".join(premise))

    tables = {preview: the_table(arms, preview) for preview in PREVIEWS}
    budget_ms = 1000.0 / fps
    budget_us = budget_ms * 1000.0

    note("session: %s + %s, profile %s, physics %s, %s substep(s) per frame, frames [%s, %s], %s row(s);"
         " the arms stand on frame %d, %d rounds x %d calls"
         % (model, motion, session.get("profile"), session.get("physics"), session.get("substeps"),
            session.get("start_frame"), session.get("end_frame"), payload.get("row_model_rows"),
            payload.get("frame"), payload.get("rounds"), payload.get("calls_per_arm")))
    for preview in PREVIEWS:
        note("%-9s one frame forward: %s"
             % (preview, table_text(tables[preview])))
    note("playback frame: %.1f ms (the timeline's own %g fps); a frame move and a playhead move are held"
         " against it, and neither can red this item" % (budget_ms, fps))
    for preview in PREVIEWS:
        for start, target in PLAYHEAD_ARMS:
            row = jumps["%s:%d->%d" % (preview, start, target)]
            note("%-9s playhead %d->%d: %.1f ms %s" % (preview, start, target, row["us"] / 1000.0,
                                                       budget_text(row["us"], budget_us)))

    latest = jumps["real-time:0->300"]
    per_frame_us = latest["us"] / 301.0
    readings = {
        "duration_ms": round(arms["real-time:forward"]["us"] / 1000.0, 6),
        "frame": payload.get("frame"),
        "rounds": payload.get("rounds"),
        "calls_per_arm": payload.get("calls_per_arm"),
        "estimator": ("every arm is %d rounds of %d separately timed calls; each round's median is kept and"
                      " the reading is the median of those round medians (perf_counter, microseconds)"
                      % (payload.get("rounds"), payload.get("calls_per_arm"))),
        "door_us": round(tables["real-time"]["door"], 3),
        "door_source": ("set_frame with the physics cell off on the frame the cursor already stands on: the"
                        " call's own overhead, and the only cell the 20 us warning in one_call_cost watches"),
        "table.real-time": table_text(tables["real-time"]),
        "table.export": table_text(tables["export"]),
        "frame_budget_ms": round(budget_ms, 3),
        "frame_budget_source": ("one playback frame at the timeline's own %g fps: a frame move and one"
                                " playhead move are held against one of these, and a reading that misses the"
                                " budget is recorded, never judged" % fps),
        "physics_and_write_back_source": ("the rest of the world read after the identity and the evaluation:"
                                          " the substeps this frame runs plus the write-back fold, which the"
                                          " product does not expose as a cell of its own (this item cannot"
                                          " cut that line)"),
        "premise_arm": ("green (every arm did what its name says: the door and the same-frame hit took no"
                        " substep and evaluated nothing, the forward arms took %d substep(s) and evaluated"
                        " once, and every playhead arm walked the frames between its two ends)"
                        % substeps_per_frame),
        "counter_proof_arm": "red as it must be -- %s" % fold(" | ".join(proof), 400),
        "judged": ("nothing: the table and the two budgets are recorded, and this item's only red is its own"
                   " premise (an arm that did not do what its name says)"),
        "judged_source": ("arm_problems() reads the product's own substeps and evaluation counts; the red path"
                          " is proven in this run by counter_proof_arm"),
        "item_argv": "python benchmarks/run_bench.py --_item %s:%s" % (MODULE, ITEM_NAME),
        "real_command": " ".join(argv),
        "process_ms": round(process_ms, 3),
        "session.profile": session.get("profile"),
        "session.substeps": session.get("substeps"),
        "session.physics": session.get("physics"),
        "session.start_frame": session.get("start_frame"),
        "session.end_frame": session.get("end_frame"),
        "timeline.fps": timeline.get("fps"),
        "asset.model": model,
        "asset.model_sha256": hashing.sha256_file(model),
        "asset.motion": motion,
        "asset.motion_sha256": hashing.sha256_file(motion),
        "playhead.0->300_us_per_frame.real-time": round(per_frame_us, 2),
        "playhead.frames_per_budget.real-time": int(budget_us / per_frame_us) if per_frame_us > 0 else None,
        "world_rebuild_us": round(payload["rebuild"]["us"], 3),
        "world_rebuild_source": ("reset_physics then one frame in the real-time preview: the world built"
                                 " again with no pre-roll (the export rule seeds its world with the profile's"
                                 " pre-roll, which is what a backward move in that rule pays)"),
    }
    for preview in PREVIEWS:
        table = tables[preview]
        for key, label in TABLE_ROWS:
            readings["decomposition.%s.%s_us" % (preview, label)] = round(table[key], 3)
        readings["decomposition.%s.sum_us" % preview] = round(table["sum"], 3)
        readings["decomposition.%s.measured_us" % preview] = round(table["measured"], 3)
        readings["decomposition.%s.residual_us" % preview] = round(table["residual"], 3)
        readings["frame_change_us.%s" % preview] = round(arms[preview + ":forward"]["us"], 3)
        readings["frame_change_budget_held.%s" % preview] = budget_text(arms[preview + ":forward"]["us"],
                                                                        budget_us)
        readings["same_frame_us.%s" % preview] = round(arms[preview + ":same"]["us"], 3)
        for start, target in PLAYHEAD_ARMS:
            row = jumps["%s:%d->%d" % (preview, start, target)]
            readings["playhead.%d->%d_us.%s" % (start, target, preview)] = round(row["us"], 3)
            readings["playhead.%d->%d_budget_held.%s" % (start, target, preview)] = budget_text(
                row["us"], budget_us)

    return {"command": declared_command(),
            "guest_exe": exe,
            "preview": " + ".join(PREVIEWS),
            "world_frame": ("the table stands on frame %s; the playhead arms run %s"
                            % (payload.get("frame"),
                               ", ".join("%d->%d" % (start, target) for start, target in PLAYHEAD_ARMS))),
            "start_frame": session.get("start_frame"),
            "readings": readings}


# BENCH-ITEM: frame_cost -- what one frame move costs, split into the door, the view identity, the world identity, the evaluation and the physics, with the frame move and the playhead move held against one playback frame
BENCH_ITEMS = (
    bench_item("frame_cost",
               "the decomposition of one frame move on the real session (miku.pmx + lamb-long.vmd, their"
               " paths and sha256 in the readings): the door (set_frame with the physics cell off on the"
               " frame the cursor already stands on), the view identity a cursor move writes, the world"
               " identity a read of the standing world pays, the pose evaluation the phase ledger times,"
               " and the physics (2 substeps) with the write-back fold; plus one frame move, a playhead"
               " move of 30 / 150 / 300 frames and a backward move, each held against one playback frame"
               " at the timeline's own fps. Nothing is judged: the only red is the arms' own premise"
               " (each arm did what its name says), proven in this run by its counter-proof arm",
               "<the window binary> python <scratch>/frame-cost.py -- <miku.pmx> <lamb-long.vmd>",
               frame_cost),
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
