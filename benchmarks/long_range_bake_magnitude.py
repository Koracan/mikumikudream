#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""3000 帧烘焙的**量级**：从 `tests/test_79_physics_long_range.py` 搬过来的那条绝对量级读数（票 load/10）。

## 为什么它住 bench

原判据是「0..3000 那一跑不许超过 `TIME_BUDGET_SECONDS = 120` 秒」（实测 ~10.4 秒，余量 11 倍）。它是
一条**绝对量级**的读数（量的是这台机器 + 这份产品），而本 feature 的口径是：负载属于**测量**，不属于
**判定**。所以那条读数搬进 `bench` 这个测量入口（`tests/test_79` 留下的那一半判的是别的、与时长无关的
东西：这一跑的输入与跨度就是记录下来的那些，以及仪器在一份已知更坏的播种上真的读到越界——越界 = 相对转角
离开资产声明的盒子，量级由规范半转硬界兜着；那份预算读数与它带的死常量已随票 21b 从那个模块删掉）。

## 两条臂怎么跑（这一版唯一的烘焙入口）

命令行不再按名字跑算子，那一条 `bake --model … --output-dir … --start … --end …` 也随它退场（连同它写的
`manifest.json` 与 `--ground-truth` 的 jsonl）。烘焙这一版只有会话那一条路，所以一条臂是**一个**
`mmdm python` 进程（脚本见 `ARM_SCRIPT`）：

    新工程 → add_model（真资产）→ open_motion（真动作）→ set_frame(N) → export_baked_vmd

两臂的 N 是 3000 与 300，也就是 long 3001 帧、shallow 301 帧（与 `tests/test_79` 那两段跨度逐字相同）。

`set_frame(N)` 就是那一段被量的物理工作：世界从 0 逐帧推进到 N（会话自己报的 `frame` 到 N、
`physics=true`、`profile=stable`、`substeps=2`，与原来那条命令的 `--physics on --profile stable
--substeps 2` 同一套）。`export_baked_vmd` 是那条命令的另一半（写出烘焙后的 VMD）。

## 判的是哪一半（与原来的读数比变了什么）

判据（一个数都不是新拍的）：`advance_ms(long) - span_ratio * advance_ms(shallow) <= TIME_BUDGET_SECONDS
* 1000`，其中 `span_ratio = 帧数之比（long / shallow）`。**判的是 `advance_ms`**，即逐帧推进世界那一半；
写出那一半（`export_ms`，整条动作一次写出、两条臂同长）**只记不判**，理由：它跟着动作的长度走、不跟着
这一段跨度走，放进比值里会让这一条对「逐帧变慢」失明（它是两条臂里的同一个常数，比值会把它放大十倍而
抵消掉真正被量的那一段）。所以读数格把三半都摆出来：`advance_ms`（判的）、`open_ms`、`export_ms`
（只记）、以及整条进程的墙钟 `process_ms`（只记）。读法：**这一跑里十个 shallow 段解释不了的那部分**
留在原来那 120 秒的预算之内。`TIME_BUDGET_SECONDS` 是那条从 `tests/test_79` 逐字搬来的原上界，今天只活在
这里（票 21b 已把那个模块里的这份预算删掉；改判据与改常量是两件事）。为什么这个形状与负载无关：机器一忙
两条臂一起被抬起来，`long - span_ratio * shallow` 里的那一段与负载大致相消（跟着一起缩放的正是它），而
**量级回归**（当初那条围栏点名要抓的形状：「3000 帧突然跑成十分钟」）会在这一条上留下一个巨大的正数 ⇒ 红。

## 绝对读数只记不判

两条臂各自的墙钟、每帧毫秒、帧数、写出那一半的毫秒与字节数、以及「原来那条 120 秒的绝对上界这一跑守住
了没有」**都进 `[READING]` 行**；文件头的 `calibration` 那一格是这一跑的机器尺子（读的人把它摆在旁边看）。
判据用的只有两条臂之差。

## 这一跑真的按声明跑（原来读 manifest，现在读会话自己的格）

原来那条命令写 `manifest.json`（`physics_inputs.profile_name` / `substeps` 与 `timeline.start/end`），
这一条读它来证明「这一跑真是那一套输入、那一段跨度」。这一版没有 manifest，同一批事实由会话自己报：
`state` 的 `profile` / `substeps` / `physics` / `profile_origin` / `start_frame` / `frame`，
再加上 `world_diagnostics` 那本账（这一次读是不是命中、走了几个子步：位置本身不是任何读者说得出的格）。
其中 `profile_origin` 还必须不是 `builtin-default` —— 仓库里那份具名 profile 文件真的被读
到了，量到的数才由它解释得了（这一格原来那份 manifest 都没有）。

## 控制臂 + 反证臂

控制臂 = 这一跑真量到的两条臂必须绿；反证臂 = 把 long 那一臂喂成**当初那条围栏点名要抓的形状**（3000
帧跑成十分钟）⇒ 判据必须红并点名两个数与那个常量。臂判空 ⇒ 这一条待测项作废并点名（读数照进文件但
标 invalid）。逐字命令行那一格（声明里那一行）与这一跑真的跑的那两条命令当场对账（漂了就红）。

harness 不新造：真资产定位 = `tests/ground_truth.py`（缺 ⇒ 红，不 skip）；临时根 = `tests/tmp_root.py`
那**一个**；被量的二进制 = `MMDM_EXE` 或 `build/mmdm.exe`（读数格 `guest_exe` 点名它，文件头的
`exe` / `exe-sha256` 是入口 `--mmdm` 那一份）。
"""
import json
import os
import subprocess
import sys
import time

#: 本文件的名字（读数格 item_argv 按它拼）。
MODULE = os.path.splitext(os.path.basename(__file__))[0]

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, ROOT, os.path.join(ROOT, "tests"), os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import ground_truth                                   # noqa: E402 —— 真资产的定位与红契约
import tmp_root                                       # noqa: E402 —— 临时文件的唯一落点

from registry import bench_item                       # noqa: E402 —— 待测项的声明只有那一份实现

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")

#: 那条上界常量：票 21b 之前从 tests/test_79 逐字搬来（那个模块今天已不带这份预算；它原来的意思是
#: 「0..3000 不许超过 120 秒」）。
TIME_BUDGET_SECONDS = 120.0

#: 围栏自己那一段（`tests/test_79` 的 START / END）与这一条读数的尺子那一段（它的十分之一）。
START = 0
END = 3000
SHALLOW_END = 300
#: 两条臂跑的是同一套输入（会话的具名 profile 与子步数，与 tests/test_79 的 PROFILE / SUBSTEPS 同一套）。
PROFILE = "stable"
SUBSTEPS = 2

#: 反证臂喂进去的那个形状：那条围栏当初点名要抓的量级回归（例如 3000 帧突然跑成十分钟）。
REGRESSION_MINUTES = 10

#: 等一次烘焙报出 finished 的上界（秒）：export_baked_vmd 只是**起**这一趟，产品在 worker 里逐帧写，
#: 完成由 export_progress 的 finished 格里报出来。7191 帧在这台机器上约 12 秒；给到 300 秒是「它能慢，
#: 但不能永远不回来」的那条上界 —— 不回来时双臂的判词点名它，而不是把整条待测项挂死。
EXPORT_TIMEOUT_SECONDS = 300

ITEM_NAME = "long_range_bake_magnitude"

#: 一条臂那一个进程（`mmdm python` 跑的就是它）：开工程 → 推进世界到 N → 写出烘焙后的 VMD，然后把三半的
#: 墙钟、写出的字节数、以及会话自己报的那几格打成一行 `ARM {…}`。
ARM_SCRIPT = """import json, os, sys, time
import mmdm

model, motion, end, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
began = time.perf_counter()
mmdm.invoke_operator("new_project")
mmdm.invoke_operator("add_model", path=model)
mmdm.invoke_operator("open_motion", path=motion)
opened = time.perf_counter()
mmdm.invoke_operator("set_frame", frame=end)
advanced = time.perf_counter()
world = mmdm.invoke_operator("world_diagnostics")["data"]
export_began = time.perf_counter()
mmdm.invoke_operator("export_baked_vmd", path=out)
progress = {}
export_deadline = time.perf_counter() + @EXPORT_TIMEOUT@
while time.perf_counter() < export_deadline:
    progress = mmdm.invoke_operator("export_progress")["data"]
    if progress.get("finished"):
        break
    time.sleep(0.01)
exported = time.perf_counter()
state = mmdm.invoke_operator("state")["data"]
print("ARM " + json.dumps({
    "open_ms": (opened - began) * 1000.0,
    "advance_ms": (advanced - opened) * 1000.0,
    "export_ms": (exported - export_began) * 1000.0,
    "export_finished": progress.get("finished"),
    "export_ok": progress.get("ok"),
    "export_problem": progress.get("problem"),
    "baked_bytes": os.path.getsize(out) if os.path.isfile(out) else -1,
    "frame": state["frame"],
    "world": world,
    "start_frame": state["start_frame"],
    "motion_frames": state["end_frame"],
    "profile": state["profile"],
    "profile_origin": state["profile_origin"],
    "substeps": state["substeps"],
    "physics": state["physics"],
}, sort_keys=True))
"""

#: 反证那一枪（与 benchmarks/session_action_cost.py 同一族同一个名字）：取值 = 待测项名时，把 long 那一臂
#: 喂成**当初那条围栏点名要抓的形状**（3000 帧跑成十分钟）⇒ 这一跑红并点名它比的两个数。
FAULT_ENV = "MMDM_BENCH_READING_FAULT"


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def note(line):
    print("[BENCH] " + line, flush=True)


# ============================================================ 判据（纯函数：喂读数就得判词）


def magnitude_problems(label, arms, budget_ms):
    """两条臂之差：`long_ms - span_ratio * shallow_ms` 必须留在 budget_ms 之内。空 = 一致。

    它只用这一次跑自己量到的两个墙钟与两段的帧数，所以把 long 那一臂喂成「跑成十分钟」照样判 ——
    反证臂就是这么做的，不必去改产品。
    """
    long_arm, shallow_arm = arms["long"], arms["shallow"]
    frames_long, frames_shallow = long_arm["frames"], shallow_arm["frames"]
    if frames_shallow <= 0:
        return ["%s: the shallow arm stands for %d frame(s), so there is no ratio to compare the long"
                " range against" % (label, frames_shallow)]
    if long_arm["ms"] is None or shallow_arm["ms"] is None:
        missing = [name for name in ("long", "shallow") if arms[name]["ms"] is None]
        return ["%s: this run measured no wall clock for the %s arm, and a difference needs both arms"
                " (the arms are one and the same run on one and the same machine)"
                % (label, ", ".join(missing))]
    ratio = float(frames_long) / float(frames_shallow)
    explained = ratio * shallow_arm["ms"]
    excess = long_arm["ms"] - explained
    if excess <= budget_ms:
        return []
    return ["%s: the %d frames of the long range cost %.1f ms while ten of the %d-frame arms explain"
            " %.1f ms of it (%.3f x them): %.1f ms of it is left over, and the budget this item took"
            " over from that fence for exactly that leftover is %.0f ms (TIME_BUDGET_SECONDS). The two"
            " arms were measured in this one run on this one machine, so what is left over here is what"
            " this run could not explain by this machine's own rate -- that is the magnitude regression"
            " this item is there to catch (3000 frames suddenly taking ten minutes)"
            % (label, frames_long, long_arm["ms"], frames_shallow, explained, ratio, excess, budget_ms)]


def budget_reading(long_ms, budget_ms):
    """原来那条**绝对**上界的读数（`long_ms <= 120 s`）：**只记不判**（见模块说明）。"""
    if long_ms is None:
        return "not measured"
    return ("held (%.1f ms of a %.0f ms budget)" % (long_ms, budget_ms) if long_ms <= budget_ms
            else "NOT held (%.1f ms of a %.0f ms budget)" % (long_ms, budget_ms))


# ============================================================ 两条臂各量一遍


def arm_script(scratch):
    """这一条待测项自己那段脚本（两条臂跑同一份；写进这一跑的临时根里）。"""
    os.makedirs(scratch, exist_ok=True)
    path = os.path.join(scratch, "arm.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(ARM_SCRIPT.replace("@EXPORT_TIMEOUT@", str(EXPORT_TIMEOUT_SECONDS)))
    return path


def bake_command(end, out, scratch, script):
    """两条臂各自那条逐字命令行：`mmdm python <script> -- <真资产> <真动作> <N> <写出的 vmd>`。"""
    return [MMDM, "python", script, "--", ground_truth.require_miku(), ground_truth.require_lamb(),
            str(end), out]


def arm_line(stdout):
    """那一个进程交回的那一行 `ARM {…}`（产品与脚本自己报的读数）。"""
    for line in (stdout or "").splitlines():
        if line.startswith("ARM "):
            return json.loads(line[len("ARM "):])
    raise AssertionError("the arm printed no ARM line at all (stdout: %s)" % fold(stdout))


def one_arm(name, end, scratch, script):
    """一条臂：一个 `mmdm python` 进程。-> {name, frames, ms, adv…, command, rc, state}

    这一条读数的读数（单位毫秒）是脚本量到的**推进世界那一半**（`advance_ms`）；写出那一半与开工程那一半
    一起记下来（同一次跑、同一条命令），整条进程的墙钟也记（`process_ms`）。`state` 那几格是这一次真的
    按声明跑过的现场（原来那股事实来自 `bake` 写的 manifest）。
    """
    directory = os.path.join(scratch, name)
    os.makedirs(directory, exist_ok=True)
    out = os.path.join(directory, "baked.vmd")
    if os.path.isfile(out):
        os.remove(out)
    argv = bake_command(end, out, scratch, script)
    began = time.perf_counter()
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=ROOT)
    process_ms = (time.perf_counter() - began) * 1000.0
    if proc.returncode != 0:
        raise AssertionError("the %s arm failed (rc=%d): %s"
                             % (name, proc.returncode, fold((proc.stdout or "") + (proc.stderr or ""))))
    arm = arm_line(proc.stdout)
    return {"name": name, "frames": end - START + 1, "ms": arm["advance_ms"], "rc": proc.returncode,
            "argv": argv, "command": " ".join(argv), "state": arm, "world": arm.get("world"),
            "process_ms": process_ms,
            "open_ms": arm["open_ms"], "export_ms": arm["export_ms"],
            "export_finished": arm.get("export_finished"), "export_ok": arm.get("export_ok"),
            "export_problem": arm.get("export_problem"),
            "baked_bytes": arm["baked_bytes"]}


def premise_problems(arm, end):
    """这条读数自己的前提：这一跑真的按声明的那一段与那一套输入跑过。-> [problem, ...]"""
    problems = []
    state = arm["state"] or {}
    if state.get("profile") != PROFILE or state.get("substeps") != SUBSTEPS or not state.get("physics"):
        problems.append("%s: the session ran profile=%r substeps=%r physics=%r while this reading says"
                        " %r / %d / on (a wall clock of another configuration is another reading)"
                        % (arm["name"], state.get("profile"), state.get("substeps"),
                           state.get("physics"), PROFILE, SUBSTEPS))
    if state.get("profile_origin") in (None, "", "builtin-default"):
        problems.append("%s: the session's physics profile came from %r -- the numbers below have to be"
                        " explainable by the named profile file in this repository, not by a compiled"
                        " default" % (arm["name"], state.get("profile_origin")))
    if [state.get("start_frame"), state.get("frame")] != [START, end]:
        problems.append("%s: the session says it stands on %r starting at %r while this arm stands for"
                        " %d..%d" % (arm["name"], state.get("frame"), state.get("start_frame"), START, end))
    #   世界真的走过那一段没有：位置本身不是读数，答这件事的是它自己那本诊断账（这一次读是不是命中、
    #   走了几个子步）。命中就说明游标没让它干活，下面那个墙钟量的就不是一次推进。
    world = arm.get("world") or {}
    if world.get("hit") is not False or (world.get("substeps") or 0) <= 0:
        problems.append("%s: after moving the cursor to frame %d the world's own reading is %r: a read the"
                        " frame cache answers took no substep, so the advance clock below would be the"
                        " clock of a world that never walked" % (arm["name"], end, world))
    if not arm.get("export_finished"):
        problems.append("%s: the export never reported finished within %d s (its last state said ok=%r"
                        " problem=%r), so this arm never measured a completed bake"
                        % (arm["name"], EXPORT_TIMEOUT_SECONDS, arm.get("export_ok"),
                           arm.get("export_problem")))
    if arm.get("export_problem"):
        problems.append("%s: the export reported a problem: %r" % (arm["name"], arm.get("export_problem")))
    if arm["baked_bytes"] is not None and arm["baked_bytes"] <= 0:
        problems.append("%s: the baked VMD it wrote holds %r byte(s)" % (arm["name"], arm["baked_bytes"]))
    return problems


# ============================================================ 那一条待测项


def declared_command(item_name=ITEM_NAME):
    """声明里那一格的**唯一**一份：run() 交回的就是它（两处不可能漂）。"""
    for entry in BENCH_ITEMS:
        if entry["name"] == item_name:
            return entry["command"]
    raise AssertionError("this module declares no item named %r" % (item_name,))


def shape_of(argv, name):
    """一条真的命令行 -> 那个**与本机无关的形状**（机器会变的那几格换成占位符）。

    为什么身份那一格是一个形状而不是那条真的命令行：声明必须是**源码里的字面量**（收集器读 AST、
    不 import 本模块），而真的那条带着随机器变的绝对路径（exe / 真资产 / 临时根）—— 那些逐一落在读数
    格里（`real_command.long` / `real_command.shallow`），所以「这一跑量的是哪两条进程」照样点得出来。
    形状里留下的那些字与那几格值，正是与声明对账的东西。
    """
    mapping = {argv[0]: "<mmdm>",
               ground_truth.require_miku(): "<the real asset>",
               ground_truth.require_lamb(): "<the real motion>"}
    out = []
    for token in argv:
        if token in mapping:
            out.append(mapping[token])
        elif token.replace("\\", "/").endswith("/arm.py"):
            out.append("<scratch>/arm.py")
        elif token.replace("\\", "/").endswith("/%s/baked.vmd" % name):
            out.append("<scratch>/%s/baked.vmd" % name)
        else:
            out.append(token)
    return " ".join(out)


def measured_command_shape(arms):
    """这一条待测项真的跑的那两条命令行**各自那个形状**（逐字、一行）：两条臂按名字排序。"""
    return " | ".join(shape_of(arms[name]["argv"], name) for name in sorted(arms))


def identity_problems(arms):
    """这一条读数**量的是产品的哪一段**：真的跑的那两条命令行（声明的形状）必须与声明里那一格逐字相同。"""
    declared, measured = declared_command(), measured_command_shape(arms)
    if declared == measured:
        return []
    return ["the command lines this item really ran are not the ones its declaration spells:"
            " measured %r, declared %r (the declaration is the identity a reader follows back to the"
            " product, so the two may not drift)" % (measured, declared)]


def arms_of(arms, budget_ms):
    """这一跑的两条臂：控制臂（真量到的两条臂必须绿）与反证臂（喂那个回归形状必须红并点名）。

    -> [{"label", "what", "problems", "needles"}]（反证臂多一格 needles）。
    """
    regression = dict(arms)
    long_arm = dict(arms["long"])
    long_arm["ms"] = REGRESSION_MINUTES * 60.0 * 1000.0
    regression["long"] = long_arm
    return [
        {"label": "control:the-two-arms",
         "what": "this run's own two arms: the leftover over ten shallow spans stays inside the budget"
                 " this item took over",
         "problems": magnitude_problems("the long range", arms, budget_ms),
         "needles": []},
        {"label": "fed-the-regression:%d-minutes" % REGRESSION_MINUTES,
         "what": "the long arm fed as the magnitude regression this item watches for (3000 frames"
                 " suddenly taking ten minutes)",
         "problems": magnitude_problems("the long range", regression, budget_ms),
         "needles": ["%.1f" % long_arm["ms"], "%.0f" % budget_ms]},
    ]


#: 反证臂的名字前缀（这一批臂里哪几只是"喂了一份弄坏的读数"那一半）。
REVERSE_PREFIX = "fed-the-regression:"


def arm_problems(arms):
    """-> (这一条判据自己的判词, 反证那一半的判词)。

    控制臂红 = **这一条判据红**（它判的就是这一跑量到的那两条臂）；反证臂判空 / 红了却没点名 = 这一批臂
    不作数（这条判据会不会红已经没人知道了）。
    """
    control, broken = [], []
    for arm in arms:
        if not arm["label"].startswith(REVERSE_PREFIX):
            if arm["problems"]:
                control.extend(arm["problems"])
            continue
        if not arm["problems"]:
            broken.append("the counter-proof arm %s spins on nothing: %s, and the criterion said nothing"
                          " about it, so it would be green on anything" % (arm["label"], arm["what"]))
            continue
        joined = " | ".join(arm["problems"])
        unnamed = [needle for needle in arm["needles"] if needle not in joined]
        if unnamed:
            broken.append("the counter-proof arm %s went red without naming %s: %s"
                          % (arm["label"], " / ".join(unnamed), joined))
    return control, broken


def long_range_bake_magnitude():
    """这一条待测项：同一次跑里量两条臂，判「十个 shallow 段解释不了的那部分留在 120 秒之内」。"""
    scratch = tmp_root.tmp_dir("bench-long-range-magnitude")
    script = arm_script(scratch)
    #   两条臂各跑一遍，**同一次跑里**量：long 先（它是被量的那一段），shallow 紧跟它（它是这一跑的
    #   尺子）。换一次跑就换了这台机器当时的状态，所以尺子与被量的那一段必须来自同一趟（这里没有第二遍、
    #   也没有 min-of-N：每一遍要 20 秒往上，而两条臂在同一次跑里已经是同一台机器当时的同一个状态）。
    arms = {"long": one_arm("long", END, scratch, script),
            "shallow": one_arm("shallow", SHALLOW_END, scratch, script)}
    budget_ms = TIME_BUDGET_SECONDS * 1000.0
    if os.environ.get(FAULT_ENV) == ITEM_NAME:
        #   ---- 反证那一枪：long 那一臂喂成当初那条围栏点名要抓的形状（3000 帧跑成十分钟）。
        print("[BENCH-FAULT] the counter-proof shot is loaded: the long arm is fed as the regression shape"
              " this item watches for (%d minutes) (%s)" % (REGRESSION_MINUTES, FAULT_ENV))
        fed = dict(arms["long"])
        fed["ms"] = REGRESSION_MINUTES * 60.0 * 1000.0
        arms = dict(arms, **{"long": fed})

    premise = []
    identity = identity_problems(arms)
    ends = {"long": END, "shallow": SHALLOW_END}
    for name in sorted(arms):
        premise += premise_problems(arms[name], ends[name])
        note("%s arm: %d frames advanced in %.1f ms (%.3f ms/frame), then one export of %.1f ms / %d"
             " bytes in %.1f ms of process time, rc=%d"
             % (name, arms[name]["frames"], arms[name]["ms"],
                arms[name]["ms"] / float(arms[name]["frames"]), arms[name]["export_ms"],
                arms[name]["baked_bytes"], arms[name]["process_ms"], arms[name]["rc"]))
    ratio = arms["long"]["frames"] / float(arms["shallow"]["frames"])
    explained = ratio * arms["shallow"]["ms"]
    excess = arms["long"]["ms"] - explained
    note("the two arms of this one run: %.3f x the shallow arm, i.e. %.1f ms of the long range are not"
         " explained by this machine's own rate; the budget this item took over for that leftover is"
         " %.0f ms"
         % (ratio, excess, budget_ms))
    note("the absolute reading (recorded, not judged): %s"
         % budget_reading(arms["long"]["ms"], budget_ms))

    arm_rows = arms_of(arms, budget_ms)
    for arm in arm_rows:
        note("%s: %s (%s)" % (arm["label"],
                              "RED: " + " | ".join(arm["problems"]) if arm["problems"] else "green",
                              arm["what"]))
    control, broken = arm_problems(arm_rows)
    problems = premise + identity + control
    readings = {"duration_ms": round(arms["long"]["ms"], 3),
                "time_budget_ms": budget_ms,
                "span_ratio": round(ratio, 6),
                "explained_by_the_shallow_arm_ms": round(explained, 3),
                "left_over_ms": round(excess, 3),
                "absolute_budget": budget_reading(arms["long"]["ms"], budget_ms),
                "item_argv": "python benchmarks/run_bench.py --_item %s:%s" % (MODULE, ITEM_NAME)}
    for name in sorted(arms):
        arm = arms[name]
        readings["real_command.%s" % name] = arm["command"]
        readings["frames.%s" % name] = arm["frames"]
        readings["wall_clock_ms.%s" % name] = round(arm["ms"], 3)
        readings["ms_per_frame.%s" % name] = round(arm["ms"] / float(arm["frames"]), 6)
        readings["open_ms.%s" % name] = round(arm["open_ms"], 3)
        readings["export_ms.%s" % name] = round(arm["export_ms"], 3)
        readings["process_ms.%s" % name] = round(arm["process_ms"], 3)
        readings["baked_bytes.%s" % name] = arm["baked_bytes"]
        state = arm["state"]
        readings["profile.%s" % name] = "%s (%s), substeps %r, physics %r" % (
            state.get("profile"), state.get("profile_origin"), state.get("substeps"),
            state.get("physics"))
        readings["session_frame.%s" % name] = "%r (world %r of a %r-frame motion)" % (
            state.get("frame"), arm.get("world"), state.get("motion_frames"))
    readings["control_arm"] = ("green (this run's own two arms: %.3f x the shallow one, %.1f ms left"
                                " over of a %.0f ms budget)" % (ratio, excess, budget_ms))
    readings["counter_proof_arm"] = "red as it must be -- %s" % fold(" | ".join(
        "%s: %s" % (arm["label"], " | ".join(arm["problems"])) for arm in arm_rows
        if arm["label"].startswith(REVERSE_PREFIX)), 400)
    if problems:
        raise AssertionError("the criterion is red: " + " | ".join(problems))
    if broken:
        raise AssertionError("this item's counter-proof arms are broken: " + " | ".join(broken))
    return {"command": declared_command(),
            #   这一份二进制是这一条读数**真的量过**的那一份（与文件头的 exe / exe-sha256 那一格对得上：
            #   入口给了 --mmdm 时两者应当相同；不同的话读的人在这里看得见）。
            "guest_exe": os.path.abspath(MMDM),
            "preview": "the mmdm python entry (the session's own bake path: advance 0..N with the physics"
                       " profile 'stable' / 2 substeps, then export_baked_vmd of the model's motion)",
            "world_frame": "frames %d..%d (the long arm) and %d..%d (the shallow arm)"
                             % (START, END, START, SHALLOW_END),
            "start_frame": "%d (both arms)" % START,
            "readings": readings}


# BENCH-ITEM: long_range_bake_magnitude -- the wall clock of the 0..3000 session bake against the same run's 0..300 bake, the same machine and the same inputs
BENCH_ITEMS = (
    bench_item("long_range_bake_magnitude",
               "the contract this reads: baking 3000 frames keeps the magnitude the retired fence budgeted"
               " for it (that bound now lives only in this item)."
               " The two arms are BOTH baked in this one run on this one machine, with the same profile /"
               " substeps / asset: the long range (0..3000, the span tests/test_79 fences) and a tenth of"
               " it (0..300, which this run's own rate is read off). The criterion is what this run's own"
               " shallow arm cannot explain of the long one (advance_ms - span_ratio * shallow advance_ms)"
               " against TIME_BUDGET_SECONDS (120 s, the bound tests/test_79 used to carry), never an"
               " absolute wall clock on its own; the absolute readings (both arms' advance clocks, the"
               " export half, both ms/frame and whether the old 120 s bound held) are recorded, and the"
               " header's calibration is this run's scale",
               #   这一格必须是**字面量**（收集器读 AST、不 import 本模块）：它是那两条臂的**形状**
               #   （机器会变的那几格写占位符），而真的那两条命令行（带绝对路径）在读数格
               #   real_command.long / real_command.shallow 里。identity_problems() 把这一格与这一跑
               #   真的跑的那两条命令行**当场对账**（按形状比），漂了就红。
               "<mmdm> python <scratch>/arm.py -- <the real asset> <the real motion> 3000"
               " <scratch>/long/baked.vmd"
               " | <mmdm> python <scratch>/arm.py -- <the real asset> <the real motion> 300"
               " <scratch>/shallow/baked.vmd",
               long_range_bake_magnitude),
)


def run_item(name):
    """runner 派生子进程时叫的那一半（与 registry 的约定同名）。"""
    for entry in BENCH_ITEMS:
        if entry["name"] == name:
            return entry["run"]()
    raise KeyError("this module declares no item named %r" % (name,))


if __name__ == "__main__":
    #   不经 runner 也能单独跑一条（人读用）：逐字命令行与读数行一次打出来。
    print("[BENCH-ITEM-LOCAL] %s" % json.dumps(run_item(ITEM_NAME), ensure_ascii=False, sort_keys=True))
