#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""mode-2 的链：**位置必须由物理决定**，链必须垂下来（今天它被钉在 FK 上，位置逐位相同）。

## 判什么（两条臂 × 两条形状不同的轴）

1. **位置轴**：链上**链根以下**的每一根 mode 2 骨，稳态窗口（f100..f120）里与世界位置在「物理关」
   那一跑上的差，必须大于下界（样机臂：0.25 × 该骨到支点的臂长；真资产臂：链末端 0.5 单位 +
   每根骨 0.002 × 它自己那一节的长度）；
2. **方向轴**：同一窗口里，链上每节「自己 − 父骨」的方向必须与正下方对齐（样机臂全部被判；
   真资产臂按资产自己给的角弹簧刚度分开判：自由链（ﾈｸﾀｲ，0.1）整条对齐、髪链判远端 3 节）。

★ 为什么是「链根以下」：mode 2 的语义是「旋转由物理给、**位置由物理旋转后的父链给**」。
链根那根骨的父骨不是物理驱动的，所以它的世界位置**在两种语义下都是 FK 的**（修前修后都是），
判它等于判一个与缺陷无关的量。缺陷正好落在「父骨被物理转过头、子骨的位置却不跟着走」这一条上，
所以判据只判**父骨是 mode 2 的那些骨**（这份清单由资产的刚体模式 + 骨层级算出来，不是写死的名字）。

★ 机制上还有一条今天就已经通的传播：**自己没有刚体、父骨是 mode 2 的骨**（这份资产上是 左髪９ /
右髪９ / ﾈｸﾀｲ６）今天就在动 —— 实测 左髪９ **1.231814** 单位、ﾈｸﾀｲ６ 0.155647 单位。因为非物理的骨
本来就按「父骨的世界姿态」求导，而父骨的世界姿态里带着物理写回的旋转。缺的正是把 **mode 2 的骨自己**
也放回这条求导链上。这条今天通的事实由 test_the_same_run_moves_something 当控制臂判。

## 两条臂

* **样机臂（不依赖 .dsh/）**：assets/fixtures/chain-mode2-hang.{pmx,vmd} —— 一条 5 节的链挂在
  **会弯的父骨**下（父骨被动作静态绕 X 转 90 度），相邻两体是**球关节 P2P**（没有角限位，链自由）。
  控制臂是同形状的另一份 chain-mode1-hang.pmx。两份 PMX 的字节**只差 5 个刚体模式字节**（2 <-> 1），
  这条同一性由本文件的用例自己判（test_the_two_fixtures_differ_only_in_the_rigid_body_mode_bytes）。
* **真资产臂**：.dsh/tda/miku.pmx（sha256 01ba8a3c…，**policy 资产**：缺 ⇒ 红 + 取回途径）
  + .dsh/tmp/bow.vmd（sha256 c592a203…，一条**静态**弯腰动作：0..100 帧同一个姿态；它是本模块自己的
  **一次性现场文件**，没有下载源 ⇒ 只有它缺时响亮 skip，理由里给文件 + 全部候选 + recipe）。

## 今天（base 9ea0933）实测：判据本体是**红**的

样机臂（本文件实测，数字由用例打印）：5 节链里链根以下的 4 根骨，位置差**恰好 0.000000** 单位、
方向恰好是 FK 的 **90.000** 度；同形状的控制臂（只差模式字节）是 1.153602 / 1.741657 / 2.335089 /
2.900562 单位、**0.000** 度。

真资产臂（本文件实测）：mode 2 的 22 根链骨 × 21 帧的位置差**全部恰好 0.000000000**；ﾈｸﾀｲ 那条
（角弹簧 0.1）的方向是 0.502 / 10.305 / 46.997 / 47.743 度（与 FK 逐位相同）；髪链远端 3 节
（左髪６/７/８）是 26.794 / 8.769 / 13.378 度 —— 三条都红。同一次跑里 mode 1 的 しっぽ 末端动了
3.212 单位、非物理后代 左髪９ 动了 1.231814 单位 ⇒「都没动」不是这一跑的性质。

## 阈值从哪来（期望值不许由被测实现自造）

* 骨原点 / 父骨 / 刚体模式 / 关节类型 / 关节角刚度：全部从 **PMX 字节**独立读出（tools/pmx_limits.py），
  不从产物反推；每帧骨世界矩阵来自产品写出的 bake --ground-truth（CLI，不需要 Qt）；
* 「样机的 FK 形状恰好 90 度」：来自资产（父骨绕 X 转 90 度 + 每节偏移都是纯 -Y）；
* **真资产那些阈值锚在票 03 的 MMD 采集上**（tech lead 复核过的读数；ADR-0001：采集只用来回答
  「量级/方向对不对」，不是要对齐的数值）：
  - 跨臂位置差（物理开 vs 关，同一帧）：左髪８ 全帧最大 **2.963045**、帧 100 **2.958433**；
    ﾈｸﾀｲ５ 全帧最大 **2.234917**、帧 100 **1.908358**；无刚体的链末端左髪９ **4.285472**。
    ⇒ 链末端下界取 **0.5 单位 = 1.908358 的 1/3.8**（也是 2.963045 的 1/5.9）；今天这个量是**恰好 0**
    （不是「今天的坏值 + 余量」）；
  - 方向（帧 100）：MMD 自己 ﾈｸﾀｲ２..５ = **0.71 / 1.24 / 1.72 / 2.36 度**（同一趟的物理关是
    12.97 / 48.93 / 95.80 / 15.81 度）；髪只有远端几节是垂的（第 5..8 节 12.61 / 5.14 / 0.70 / 3.91 度，
    第 3、4 节是 55.32 / 42.61 度）。⇒ 对齐阈值取 **15 度**：对领带是 MMD 最坏值（2.36）的 6.4 倍，
    对髪远端 3 节（5.14 / 0.70 / 3.91）是 2.9 倍；髪的**第 3、4 节不判**（MMD 自己也不垂 —— 那是另一条
    缺陷，见票面「补记」：角弹簧 10 比领带强 100 倍）；
* **样机位置下界 = 0.25 × 该骨到支点的臂长**：从「FK 的 90 度」转到「垂到 0 度」每根骨会动
  1.414 × 臂长，控制臂实测 = 5.8 倍余量；严格性由方向那一轴的 15 度承担（0.25 等价于「转过来了」）；
* **真资产每根骨的 0.002 × 自己那一节的长度**：这是**地板**，不是「动了多少」——两条臂的 FK 是
  同一条代码路径，所以地板不是噪声带而是**恰好 0.000000000**；0.002 取得足够小以容纳修好后**最小**
  的那一根（票面「补记」的离线复算：アホ毛２ 只动 0.005479 单位 = 该地板的 10 倍；最紧的 ﾈｸﾀｲ２
  0.005701 / 0.001540 = 3.7 倍）。★ 用 0.5 单位判**每一根**骨会把修好的树判红（离线复算：22 根里
  有 20 根的位移小于 0.5）—— 所以 0.5 只判链末端。

## 反证三问（docs/agents/test-disciplines.md 第 1.1 节）

1. **这个改动真的会让被测的那个数变吗？** 会，而且只动这一个数：两份样机的字节只差 5 个刚体模式字节
   （用例自己判），把链刚体从模式 2 换成模式 1，位置差从 0.000000 变成 1.15/1.74/2.34/2.90 单位、
   方向从 90.000 度变成 0.000 度；不换那 5 个字节，控制臂和判据本体**一样红**（空反证的反面）。
2. **它只动了被测的那一样吗？** 只动了模式字节：骨、关节、形状、动作、profile、子步、帧窗口全都相同，
   两份 VMD 逐字节相同（用例里判了 PMX 的字节差集与 VMD 的同一性）。
3. **不写这段代码，这条判据会红吗？** 会 —— 今天这棵树上它**就是红的**（上面那两段实测），
   而且红在正地方：位置差恰好 0、方向是 FK。产品侧不改（票 01），这一条不会绿。

## 盲区（第 1.2 节）

* 位置轴的两条判据分工不同：链末端 0.5 单位判「链真的摆过去了」，每根骨的 0.002 × 节长判「链上的
  位置求导真的通了」；一个只把位置挪 1e-6 的坏修复能过后一条（前一条、方向那两条、以及样机臂挡着）；
* 样机臂的**链根**（リンク0）不判位置、真资产臂的链根同样不判：父骨不是 mode 2 ⇒ 它的位置在两种
  语义下都是 FK 的（理由见上）；
* 真资产臂不判「髪全链都垂」、也不判数值与 MMD 一致（ADR-0001）；MMD 的数字只用来定锚与量级；
* 现场（.dsh/ 两个文件）不在本机时这一臂 skip —— 但**判据本体不靠它**：样机臂那一份样机随代码生成，
  在同一棵树上给出同一类判决（今天同样是红的），所以这个 skip 不会把整条判据变静音。

## 现场与取回（测试准则第 2 节）

* 候选顺序 = tools/dsh_root.py 那一条：① 显式覆盖（$MMDM_TDA_MIKU / $MMDM_TDA_DIR / $MMDM_HANG_MOTION）
  → ② 主检出的 .dsh/<子路径> → ③ 本树的 .dsh/<子路径> → ④ 祖先链（最多 6 级）；
* **单一规则**（与 docs/agents/dsh-layout.md 的寻址表同一份；模型那一半**只用** gt.require_miku()）：
  policy 资产（miku.pmx）缺 ⇒ **红** + 取回途径（不许 skip，理由里给文件 + 全部候选 + 下载入口）；
  本模块的一次性现场文件（bow.vmd，没有下载源）缺 ⇒ 响亮 skip，理由要四点齐：点名文件 + 全部候选 +
  「没有下载源」+ 可复跑的 recipe，而且本模块还有一条不依赖 .dsh/ 的样机臂（FixtureHangTest）；
* **显式指定却不在 ⇒ 红**；文件在但 sha256 不是票面那一份 ⇒ **红**（现场身份要钉住）。

复现（本文件自己就是入口；只想看这一条）：

    python tests/run_all.py --pattern test_76_physics_hang

相关：.scratch/physics-hang/spec.md（现象与机制）、tests/test_72_joint_limit_guard.py（限位盒那一轴）、
tests/test_73_mode2_angular_guard.py（mode 2 的角限位盒那一轴）。本文件判的是**位置与下垂**这一轴。
"""
import hashlib
import json
import math
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _extra in (HERE, os.path.join(ROOT, "tools")):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

import dsh_root  # noqa: E402
import ground_truth as gt  # noqa: E402
import pmx_limits  # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
PROFILE = os.path.join(ROOT, "profiles", "stable.json")
SUBSTEPS = 2
END = 120
#: 稳态窗口：票面口径 f100..f120（动作是静态姿态 + 预滚 20+200 步，所以这条窗口早就是稳态了）。
STEADY_FROM = 100
STEADY = tuple(range(STEADY_FROM, END + 1))
TMP = os.path.join(ROOT, "build", "test-tmp", "t76-physics-hang")

FIXTURE_MODEL = "assets/fixtures/chain-mode2-hang.pmx"
FIXTURE_MOTION = "assets/fixtures/chain-mode2-hang.vmd"
CONTROL_MODEL = "assets/fixtures/chain-mode1-hang.pmx"
CONTROL_MOTION = "assets/fixtures/chain-mode1-hang.vmd"

#: 样机臂的位置下界 = 这个比例 × 该骨到支点的臂长。
FIXTURE_POSITION_RATIO = 0.25
#: 方向对齐阈值（度）。样机臂与真资产臂共用：真资产那一侧锚在票 03 的采集上（领带最坏 2.36 度 /
#: 髪远端最坏 5.14 度 ⇒ 6.4 倍 / 2.9 倍余量）；样机那一侧是「90 度的 1/6 分离 + 控制臂 0.000 度」。
HANG_LIMIT_DEG = 15.0
CONTROL_ANGLE_MARGIN = 0.6
#: 控制臂的位置余量（实测值 / 下界）不许低于这个数：否则下界是贴着「已知好的那一跑」定的。
CONTROL_POSITION_MARGIN = 2.0
#: 真资产：链末端的位移下界（单位）= 票 03 采集里最小的那个（ﾈｸﾀｲ５ 1.908358）的 1/3.8。
REAL_CHAIN_END_UNITS = 0.5
#: 真资产：每根 mode 2 骨的地板 = 这个比例 × 它自己那一节的长度（理由见文件头：地板是恰好 0）。
REAL_POSITION_FLOOR_RATIO = 0.002
#: 有「身子」的链（≥ 这么多节）才有「链末端」这条判据。
SHORT_CHAIN_BONES = 3
#: 长链（≥ 这么多节）：髪链那一类（票 03 的采集里只有远端几节是垂的）。
LONG_CHAIN_BONES = 5
#: 髪链判远端这么多节（票 03 采集：第 5..8 节 12.61/5.14/0.70/3.91 度，第 3、4 节 55.32/42.61 度）。
HAIR_TAIL_BONES = 3
#: 判「自由链」的角弹簧刚度上界（PMX 关节段那一栏；这份资产上只有 ﾈｸﾀｲ 命中：0.1）。
FREE_ANGULAR_STIFFNESS = 1.0
#: 资产身份的钉（票面现场表）：两份文件都得是这个值，否则这不是那一份现场。
MODEL_SHA256 = "01ba8a3ce968fa14e9f9fa7958ca59264edf62bfc8d273e44166e44cdb685a47"
MOTION_SHA256 = "c592a203c2f485a01254feb81f3036dc3e68b5d117883d76360e6da7ca0498cb"
SCENE_MODEL = ("tda", "miku.pmx")
SCENE_MOTION = ("tmp", "bow.vmd")
MOTION_FILE_ENV = "MMDM_HANG_MOTION"

#: 刚体模式字节：0 = 随骨、1 = 物理、2 = 物理 + 骨位置。
MODE_FOLLOW_BONE = 0
MODE_PHYSICS = 1
MODE_PHYSICS_AND_BONE = 2

NAME_WIDTH = 12


def absolute(relative):
    return os.path.join(ROOT, relative.replace("/", os.sep))


def sha256_of(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def distance(a, b):
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))


def subtract(a, b):
    return tuple(a[i] - b[i] for i in range(3))


def position(matrix):
    return (matrix[3], matrix[7], matrix[11])


def rotation(matrix):
    return ((matrix[0], matrix[1], matrix[2]), (matrix[4], matrix[5], matrix[6]),
            (matrix[8], matrix[9], matrix[10]))


def angle_from_down(vector):
    """连接方向与正下方（-Y）的夹角（度）。"""
    length = math.sqrt(sum(value * value for value in vector))
    if length == 0.0:
        return 0.0
    return math.degrees(math.acos(max(-1.0, min(1.0, -vector[1] / length))))


def rotation_angle_deg(a, b):
    trace = sum(a[i][j] * b[i][j] for i in range(3) for j in range(3))
    return math.degrees(math.acos(max(-1.0, min(1.0, (trace - 1.0) / 2.0))))


# ==================================== 资产侧：链、节长、角刚度 ====================================

def bone_rigid_modes(model):
    """每根骨上刚体的模式（一颗骨上有多颗时取最「物理」的那一颗）。"""
    modes = {}
    for body in model["rigid_bodies"]:
        bone = body["bone"]
        if 0 <= bone < len(model["bones"]):
            modes[bone] = max(modes.get(bone, 0), body["mode"])
    return modes


def chain_angular_stiffness(model, members):
    """这条链的关节里最小的角弹簧刚度（PMX 关节段的 angular_stiffness，逐轴取最小）。

    没有关节落在这条链上时返回 None（单节点的链可以是这种）。
    """
    host = set(members)
    found = []
    for joint in model["joints"]:
        bones = set()
        for index in (joint["rigid_body_a"], joint["rigid_body_b"]):
            if 0 <= index < len(model["rigid_bodies"]):
                bones.add(model["rigid_bodies"][index]["bone"])
        if bones & host:
            found.append(min(joint["angular_stiffness"]))
    return min(found) if found else None


def chains(model, mode):
    """资产里模式 == mode 的链（链根 = 父骨不是这个模式的那些骨），按链根下标排序。"""
    modes = bone_rigid_modes(model)
    bones = model["bones"]
    children = {}
    for index, bone in enumerate(bones):
        if bone["parent"] >= 0:
            children.setdefault(bone["parent"], []).append(index)
    groups = {}
    for index in sorted(index for index, value in modes.items() if value == mode):
        parent = bones[index]["parent"]
        top = index
        while parent >= 0 and modes.get(parent) == mode:
            top = parent
            parent = bones[parent]["parent"]
        groups.setdefault(top, []).append(index)
    out = []
    for top, members in sorted(groups.items()):
        members = sorted(members)
        inside = {bones[index]["parent"] for index in members}
        tails = [index for index in members if index not in inside]
        deepest = max(tails) if tails else members[-1]
        judged = [index for index in members
                  if bones[index]["parent"] >= 0 and modes.get(bones[index]["parent"]) == mode]
        depths = {}
        for index in judged:
            depth, walk = 0, bones[index]["parent"]
            while walk >= 0 and modes.get(walk) == mode:
                depth += 1
                walk = bones[walk]["parent"]
            depths[index] = depth
        member_set = set(members)
        out.append({
            "root": top,
            "members": members,
            "names": [bones[index]["name"] for index in members],
            "judged": judged,
            "depths": depths,
            "deepest": deepest,
            "descendants": sorted({child for index in members for child in children.get(index, [])
                                   if child not in member_set}),
            "offsets": {index: distance(bones[index]["origin"], bones[bones[index]["parent"]]["origin"])
                        for index in members if bones[index]["parent"] >= 0},
            "stiffness": chain_angular_stiffness(model, members),
        })
    return out


def tail_of(chain, count):
    """链的远端 count 节（judged 里最深的那几根）。"""
    ordered = sorted(chain["judged"], key=lambda index: chain["depths"][index])
    return ordered[len(ordered) - count:] if len(ordered) > count else ordered


# ==================================== 产品侧：跑一遍 bake，取回逐帧骨世界矩阵 ====================================

def run_bake(model, motion, tag, physics=True):
    directory = os.path.join(TMP, tag)
    os.makedirs(directory, exist_ok=True)
    truth = os.path.join(directory, "ground-truth.jsonl")
    if os.path.isfile(truth):
        os.remove(truth)
    argv = [MMDM, "bake", "--model", model, "--output-dir", directory, "--start", "0", "--end", str(END),
            "--physics", "on" if physics else "off", "--ground-truth", truth]
    if motion:
        argv += ["--motion", motion]
    if physics:
        argv += ["--profile", PROFILE, "--substeps", str(SUBSTEPS)]
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=ROOT, timeout=1800)
    if proc.returncode != 0:
        raise AssertionError("bake failed (%s):\n%s" % (tag, (proc.stdout or "") + (proc.stderr or "")))
    frames = {}
    with open(truth, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            record = json.loads(line)
            frames.setdefault(int(record["frame"]), {})[int(record["idx"])] = record
    if not frames:
        raise AssertionError("bake --ground-truth wrote no frame at all (%s)" % tag)
    manifest = None
    manifest_path = os.path.join(directory, "manifest.json")
    if os.path.isfile(manifest_path):
        with open(manifest_path, encoding="utf-8") as handle:
            manifest = json.load(handle)
    return proc, frames, manifest


def world(frames, frame, index):
    return frames[frame][index]["m"]


def arm_at(model, chain, index):
    """该骨到**链的支点**（链根的父骨原点）的臂长 —— 样机臂用它当下界的尺度。"""
    bones = model["bones"]
    pivot = bones[chain["root"]]["parent"]
    return distance(bones[index]["origin"], bones[pivot]["origin"]) if pivot >= 0 else 0.0


def displacement(frames_on, frames_off, index, window):
    """窗口内该骨世界位置差的最大值 + 取到它的那一帧。"""
    worst_frame, worst_units = None, 0.0
    for frame in window:
        units = distance(position(world(frames_on, frame, index)), position(world(frames_off, frame, index)))
        if worst_frame is None or units > worst_units:
            worst_frame, worst_units = frame, units
    return worst_frame, worst_units


# ==================================== 量法（两臂共用） ====================================

def measure_positions(model, frames_on, frames_off, chain, window, bound_of):
    """链根以下每根骨：窗口内的**最大**位置差 + 它的下界（红的时候要点名骨 / 帧 / 期望 / 实际）。"""
    rows = []
    for index in chain["judged"]:
        frame, units = displacement(frames_on, frames_off, index, window)
        rows.append({"bone": model["bones"][index]["name"], "index": index, "frame": frame,
                     "bound": bound_of(index), "units": units, "rule": "per-bone"})
    rows.sort(key=lambda row: row["units"] - row["bound"])
    return rows, [row for row in rows if row["units"] <= row["bound"]]


def chain_end_row(model, frames_on, frames_off, chain, window, bound_units):
    index = chain["deepest"]
    frame, units = displacement(frames_on, frames_off, index, window)
    return {"bone": model["bones"][index]["name"], "index": index, "frame": frame,
            "bound": bound_units, "units": units, "rule": "chain-end"}


def describe_positions(rows):
    return "\n".join("  %-*s frame %3d: expected > %.6f units (%s), got %.6f units (short by %.6f)"
                     % (NAME_WIDTH, row["bone"], row["frame"], row["bound"], row["rule"], row["units"],
                        row["units"] - row["bound"]) for row in rows)


def measure_directions(model, frames, chain, window, indices=None):
    """每根被判的骨：窗口内最坏的「自己 − 父骨」方向与正下方的夹角。"""
    rows = []
    for index in (chain["judged"] if indices is None else indices):
        parent = model["bones"][index]["parent"]
        worst_frame, worst_degrees = None, 0.0
        for frame in window:
            vector = subtract(position(world(frames, frame, index)), position(world(frames, frame, parent)))
            degrees = angle_from_down(vector)
            if worst_frame is None or degrees > worst_degrees:
                worst_frame, worst_degrees = frame, degrees
        rows.append({"bone": model["bones"][index]["name"], "index": index, "frame": worst_frame,
                     "degrees": worst_degrees})
    rows.sort(key=lambda row: -row["degrees"])
    return rows


def describe_directions(rows):
    return "\n".join("  %-*s frame %3d: expected <= %.1f degrees, got %.3f degrees"
                     % (NAME_WIDTH, row["bone"], row["frame"], HANG_LIMIT_DEG, row["degrees"])
                     for row in rows)


# ==================================== 真资产现场：定位、身份、skip 口径（测试准则第 2 节） ====================================

def motion_override():
    declared = os.environ.get(MOTION_FILE_ENV)
    if declared:
        return ("$%s (given explicitly as a file)" % MOTION_FILE_ENV, os.path.abspath(declared))
    return None


def motion_site(anchor=ROOT):
    """**一次性现场文件**（.dsh/tmp/bow.vmd）的定位与全部候选。

    模型那一半不在这里：policy 资产（.dsh/tda/miku.pmx）的唯一实现是 tests/ground_truth.py 的
    gt.require_miku()（候选顺序只写在 tools/dsh_root.py 里），这里不再手搓一份候选表。
    """
    anchor = os.path.abspath(anchor)
    main_root, main_why = dsh_root.main_checkout(anchor)
    override = motion_override()
    candidates = dsh_root.candidates(SCENE_MOTION, anchor=anchor, override=override,
                                     main=(main_root, main_why))
    report = ("  candidates searched (in lookup order) for the motion %s: %s%s"
              % ("/".join(SCENE_MOTION), dsh_root.render(candidates, exists=os.path.isfile),
                 dsh_root.main_note(main_why)))
    picked = None
    if override is not None:
        picked = override[1] if os.path.isfile(override[1]) else None
    else:
        for _label, path in candidates:
            if os.path.isfile(path):
                picked = path
                break
    return picked, override, report


def retrieval_help():
    return ("  retrieve (model): download it from %s and unpack it into <repo>/.dsh/tda/ (the final path\n"
            "  is <repo>/.dsh/tda/miku.pmx; $%s can point at the file and $%s at the directory instead) -- the\n"
            "  same asset and the same lookup order as the require_miku of tests/ground_truth.py; the sha256\n"
            "  of this copy has to be %s.\n"
            "  retrieve (motion): **there is no download source** -- .dsh/tmp/bow.vmd is the scene of tickets\n"
            "  01/02 (a **static** bowing motion) and it lives in the main checkout only. recipe: every bone gets\n"
            "  one identity key on frame 0 + 上半身 gets two **identical** keys on frame 0 and frame 100 with\n"
            "  rotation=(-0.394018322, 0, 0, 0.919101894) (about -46 degrees about X). Check the sha256 = %s\n"
            "  of any copy you get first (python -c \"import hashlib,sys;"
            "print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())\" <that copy>)."
            % (gt.MIKU_DOWNLOAD_URL, gt.TDA_MIKU_ENV, gt.TDA_DIR_ENV, MODEL_SHA256, MOTION_SHA256))


def require_scene(anchor=ROOT):
    """现场整对。**单一规则**（与 docs/agents/dsh-layout.md 的寻址表是同一份）：

      * policy 资产（.dsh/tda/miku.pmx）缺 ⇒ **红** + 取回途径。唯一实现是 tests/ground_truth.py 的
        gt.require_miku(anchor=...)（不在这里手搓候选表）—— 这一条与另外六个物理模块同一结论；
      * 本模块的**一次性现场文件**（.dsh/tmp/bow.vmd：票面现场、**没有下载源**）缺 ⇒ 只许
        **响亮 skip**，理由要四点齐：点名文件 + 全部候选 + 「没有下载源」+ 可复跑的 recipe，
        并且本模块还有一条不依赖 .dsh/ 的样机臂（FixtureHangTest）—— 所以这条 skip 不静音。
    """
    model = gt.require_miku(anchor=anchor)
    actual_model = sha256_of(model)
    if actual_model != MODEL_SHA256:
        raise AssertionError(
            "the model is not the one from the ticket scene (the scene identity has to be pinned: the numbers of this criterion only mean something on that one scene)\n"
            "  file: %s\n  expected: %s\n  actual: %s\n%s" % (model, MODEL_SHA256, actual_model, retrieval_help()))
    motion, override, report = motion_site(anchor)
    if override is not None and motion is None:
        raise AssertionError(
            "the file %s points at explicitly does not exist (explicitly given but not there = a broken environment, not an absent scene; "
            "and an explicit value **does not fall back to an automatic candidate**):\n%s\n%s" % (override[0], report, retrieval_help()))
    if motion is None:
        raise unittest.SkipTest(
            "the **motion** of the physics-hang scene is not on this machine (the model half is here: %s).\n"
            "  what is missing: <repo>/%s (a one-off ticket scene with **no download source**)\n%s\n%s\n"
            "  why this one may skip: it is this module own one-off scene file, not a policy asset -- the model half "
            "has already cleared the policy gate; and the sample-model arm of this module "
            "(assets/fixtures/chain-mode2-hang, generated with the code and not depending on .dsh/) still runs on the same tree, "
            "so this one skip will not mute the whole criterion."
            % (model, "/".join((".dsh",) + SCENE_MOTION), report, retrieval_help()))
    actual_motion = sha256_of(motion)
    if actual_motion != MOTION_SHA256:
        raise AssertionError(
            "the motion is not the one from the ticket scene (the scene identity has to be pinned)\n  file: %s\n  expected: %s\n  actual: %s\n%s\n%s"
            % (motion, MOTION_SHA256, actual_motion, report, retrieval_help()))
    return model, motion


# ==================================== 样机臂：不依赖 .dsh/  ====================================

class FixtureHangTest(unittest.TestCase):
    """一条 mode 2 的链挂在**会弯的父骨**下 vs 只差刚体模式字节的控制臂（mode 1）。"""

    @classmethod
    def setUpClass(cls):
        cls.model = pmx_limits.read(absolute(FIXTURE_MODEL))
        cls.control_model = pmx_limits.read(absolute(CONTROL_MODEL))
        cls.chain = chains(cls.model, MODE_PHYSICS_AND_BONE)[0]
        cls.control_chain = chains(cls.control_model, MODE_PHYSICS)[0]
        cls.on_proc, cls.on, cls.on_manifest = run_bake(FIXTURE_MODEL, FIXTURE_MOTION, "fixture-mode2-on")
        cls.off_proc, cls.off, cls.off_manifest = run_bake(FIXTURE_MODEL, FIXTURE_MOTION,
                                                           "fixture-mode2-off", physics=False)
        cls.control_proc, cls.control, cls.control_manifest = run_bake(CONTROL_MODEL, CONTROL_MOTION,
                                                                      "fixture-mode1-on")
        cls.control_off_proc, cls.control_off, _ = run_bake(CONTROL_MODEL, CONTROL_MOTION,
                                                            "fixture-mode1-off", physics=False)

    def bound(self, index):
        return FIXTURE_POSITION_RATIO * arm_at(self.model, self.chain, index)

    def test_the_fixture_chain_hangs_under_a_bending_parent_bone(self):
        """仪器自证（资产侧）：链是 5 节、链根是 リンク0、父骨 親 是模式 0（会跟着动作弯的那一根）。"""
        self.assertEqual([bone["name"] for bone in self.model["bones"]],
                         ["全ての親", "親", "リンク0", "リンク1", "リンク2", "リンク3", "リンク4"])
        self.assertEqual(self.chain["names"], ["リンク0", "リンク1", "リンク2", "リンク3", "リンク4"])
        modes = bone_rigid_modes(self.model)
        root = self.chain["root"]
        parent = self.model["bones"][root]["parent"]
        self.assertEqual(modes[root], MODE_PHYSICS_AND_BONE, "the chain root is not mode 2")
        self.assertEqual(modes[parent], MODE_FOLLOW_BONE,
                         "the parent bone of the chain root is not the follow bone (mode 0) -- it is not that bending parent")
        self.assertEqual([self.model["bones"][index]["name"] for index in self.chain["judged"]],
                         ["リンク1", "リンク2", "リンク3", "リンク4"])
        for index in self.chain["judged"]:
            self.assertEqual(modes[self.model["bones"][index]["parent"]], MODE_PHYSICS_AND_BONE,
                             "among the judged bones there is one whose parent is not mode 2: %s" % self.model["bones"][index]["name"])

    def test_the_fixture_chain_has_no_angular_limits(self):
        """仪器自证：链上 5 个关节都是球关节（P2P），限位盒全 0 ⇒ 「卡在自己的角限位上」这条逃生门不存在。"""
        chain_bones = set(self.chain["members"])
        joints = []
        for joint in self.model["joints"]:
            hosts = {self.model["rigid_bodies"][index]["bone"]
                     for index in (joint["rigid_body_a"], joint["rigid_body_b"])}
            if hosts & chain_bones:
                joints.append(joint)
        self.assertEqual(len(joints), 5, "the chain does not have 5 joints: %d" % len(joints))
        for joint in joints:
            self.assertEqual(joint["type"], 2, "joint %s is not a spherical joint (P2P, byte 2)" % joint["name"])
            zeros = (joint["linear_lower_limit"] + joint["linear_upper_limit"]
                     + joint["angular_lower_limit"] + joint["angular_upper_limit"])
            self.assertEqual([value for value in zeros if value != 0.0], [],
                             "the limit box of joint %s is not all 0 (a spherical joint ignores the limit box): %r" % (joint["name"], zeros))
        self.assertEqual([body["mode"] for body in self.model["rigid_bodies"]],
                         [MODE_FOLLOW_BONE, MODE_PHYSICS_AND_BONE, MODE_PHYSICS_AND_BONE,
                          MODE_PHYSICS_AND_BONE, MODE_PHYSICS_AND_BONE, MODE_PHYSICS_AND_BONE])

    def test_the_two_fixtures_differ_only_in_the_rigid_body_mode_bytes(self):
        """反证第二问的仪器：两份 PMX 的字节差**只**是 5 个刚体模式字节（2 <-> 1），两份 VMD 逐字节相同。"""
        with open(absolute(FIXTURE_MODEL), "rb") as handle:
            first = handle.read()
        with open(absolute(CONTROL_MODEL), "rb") as handle:
            second = handle.read()
        self.assertEqual(len(first), len(second), "the two PMX files have different lengths")
        diffs = [offset for offset in range(len(first)) if first[offset] != second[offset]]
        self.assertEqual(len(diffs), 5, "the byte difference of the two PMX files is not those 5 bytes: %d (%r)" % (len(diffs), diffs))
        pairs = sorted({(first[offset], second[offset]) for offset in diffs})
        self.assertEqual(pairs, [(MODE_PHYSICS_AND_BONE, MODE_PHYSICS)],
                         "the differing bytes are not those 5 (first mode 2, second mode 1), but %r" % (pairs,))
        self.assertEqual(self.model["bones"], self.control_model["bones"], "the bone sections of the two differ")
        self.assertEqual(self.model["joints"], self.control_model["joints"], "the joint sections of the two differ")
        strip_mode = lambda bodies: [{key: value for key, value in body.items() if key != "mode"}
                                     for body in bodies]
        self.assertEqual(strip_mode(self.model["rigid_bodies"]), strip_mode(self.control_model["rigid_bodies"]),
                         "the rigid-body sections of the two differ in more than the mode")
        self.assertEqual([body["mode"] for body in self.control_model["rigid_bodies"]],
                         [MODE_FOLLOW_BONE, MODE_PHYSICS, MODE_PHYSICS, MODE_PHYSICS, MODE_PHYSICS,
                          MODE_PHYSICS])
        self.assertEqual(sha256_of(absolute(FIXTURE_MOTION)), sha256_of(absolute(CONTROL_MOTION)),
                         "the two motions are not byte-for-byte identical (then the two arms differ by more than the mode byte)")

    def test_the_default_run_is_the_profile_physics(self):
        """仪器自证：物理开那一跑真的是 profile 的物理（默认预滚、2 个子步）。"""
        inputs = self.on_manifest["physics_inputs"]
        self.assertEqual(inputs["profile_name"], "stable", inputs)
        self.assertEqual(inputs["substeps"], SUBSTEPS, inputs)
        self.assertEqual([inputs["preroll_blend_steps"], inputs["preroll_hold_steps"]], [20, 200], inputs)
        self.assertEqual(inputs["preroll_source"], "profile", "this run carried an override, so it is no longer the default behaviour: %r" % (inputs,))

    def test_the_fk_shape_is_ninety_degrees_off_vertical(self):
        """仪器自证（期望值来自资产）：物理关那一跑里，每节「自己 − 父骨」都指向 -Z ⇒ 与正下方 90.000 度。

        这是「父骨绕 X 转 90 度 + 链的每节偏移都是纯 -Y」的必然结果（骨原点从 PMX 字节读出来）。
        它同时是方向那一轴的零点：缺陷那一臂恰好落在这个 90.000 度上。
        """
        rows = measure_directions(self.model, self.off, self.chain, STEADY)
        for row in rows:
            self.assertLess(abs(row["degrees"] - 90.0), 0.05,
                            "the direction of %s in the FK run is %.3f degrees, not the 90.000 degrees the asset works out"
                            % (row["bone"], row["degrees"]))
        print("[T76] fixture FK (physics off): the direction of %d bones = %s degrees (the asset works out to 90.000)"
              % (len(rows), ", ".join("%.3f" % row["degrees"] for row in rows)))

    def test_the_mode2_fixture_positions_move_with_physics(self):
        """★ 判据本体（样机臂，位置）★：mode 2 的链，链根以下每根骨的位置必须随物理变。

        下界 = 0.25 × 该骨到支点的臂长（资产）；今天这两条臂的差是**恰好 0.000000**。
        """
        rows, violations = measure_positions(self.model, self.on, self.off, self.chain, STEADY, self.bound)
        print("[T76] fixture (mode 2, position): %d bones x %d frames; lower bound %.6f..%.6f units; measured max displacement %.6f..%.6f units"
              % (len(rows), len(STEADY), min(row["bound"] for row in rows),
                 max(row["bound"] for row in rows), min(row["units"] for row in rows),
                 max(row["units"] for row in rows)))
        if violations:
            self.fail("* the fixture chain-mode2-hang (mode 2): the world position of every bone below the chain "
                      "root on f%d..f%d must differ by more than the lower bound (%.2f x the arm length from that "
                      "bone to the pivot, the arm length read out of the PMX bytes) from the physics-off run. %d / "
                      "%d bones did not: \n %s \n (the control arm -- same shape, only the mode byte of the chain "
                      "bodies swapped for 1 -- sits at 1.15/1.74/2.34/2.90 units on this same criterion: those 5 "
                      "bytes are the whole difference between the two arms.)"
                      % (STEADY_FROM, END, FIXTURE_POSITION_RATIO, len(violations), len(rows),
                         describe_positions(violations)))

    def test_the_mode2_fixture_chain_hangs(self):
        """★ 判据本体（样机臂，方向）★：同一跑里，链根以下每节的连接方向必须与正下方对齐（≤ 15 度）。"""
        rows = measure_directions(self.model, self.on, self.chain, STEADY)
        bad = [row for row in rows if row["degrees"] > HANG_LIMIT_DEG]
        print("[T76] fixture (mode 2, direction): %d bones x %d frames; measured worst %.3f degrees (threshold %.1f degrees; FK is 90.000 degrees)"
              % (len(rows), len(STEADY), rows[0]["degrees"], HANG_LIMIT_DEG))
        if bad:
            self.fail("* the fixture chain-mode2-hang (mode 2): the own-minus-parent direction of every link below "
                      "the chain root must be within %.1f degrees of straight down (a spherical joint has no angle "
                      "limit => the equilibrium shape can only be vertical; the FK run is 90.000 degrees). %d / %d "
                      "bones did not: \n %s"
                      % (HANG_LIMIT_DEG, len(bad), len(rows), describe_directions(bad)))

    def test_the_mode1_control_arm_is_green_with_margin(self):
        """控制臂：同形状、同关节、同动作、同一个 profile 与帧窗口，**只把链刚体换成模式 1**。

        两条轴都必须绿，而且离阈值有余量（否则阈值是贴着「已知好的那一跑」定的）。
        """
        rows, violations = measure_positions(self.model, self.control, self.control_off, self.control_chain,
                                             STEADY, self.bound)
        self.assertEqual([], violations,
                         "the control arm (mode 1) is red on the position axis too => what is judged is not a mode 2 "
                         "position pinned down:\n%s"
                         % describe_positions(violations))
        tight = [row for row in rows if row["units"] < CONTROL_POSITION_MARGIN * row["bound"]]
        self.assertEqual([], tight,
                         "the control arm hugs the lower bound (margin < %.1fx) => this criterion has no discriminating power:\n%s"
                         % (CONTROL_POSITION_MARGIN, describe_positions(tight)))
        directions = measure_directions(self.model, self.control, self.control_chain, STEADY)
        worst = directions[0]
        self.assertLess(worst["degrees"], CONTROL_ANGLE_MARGIN * HANG_LIMIT_DEG,
                        "the control arm itself hugs the direction threshold (%.3f degrees against %.1f degrees) -- "
                        "this criterion has no discriminating power"
                        % (worst["degrees"], HANG_LIMIT_DEG))
        margins = ["%s %.6f/%.6f=%.1fx" % (row["bone"], row["units"], row["bound"],
                                           row["units"] / row["bound"]) for row in rows]
        print("[T76] control arm (mode 1, same shape same motion): position %s; direction worst %.3f degrees "
              "(threshold %.1f degrees, limit %.1f degrees)"
              % (", ".join(margins), worst["degrees"], HANG_LIMIT_DEG,
                 CONTROL_ANGLE_MARGIN * HANG_LIMIT_DEG))


# ==================================== 真资产臂：同一份现场上的同一个判决 ====================================

class RealAssetHangTest(unittest.TestCase):
    """真资产（.dsh/tda/miku.pmx + .dsh/tmp/bow.vmd）：mode 2 的链的位置与下垂。

    现场整对不在本机 ⇒ 本类整体 skip（理由里带缺哪个文件 / 全部候选 / 取回办法）；
    样机臂（同一个文件里的 FixtureHangTest）仍在同一棵树上给出同一类判决。
    """

    @classmethod
    def setUpClass(cls):
        cls.model_path, cls.motion_path = require_scene()
        cls.model = pmx_limits.read(cls.model_path)
        cls.mode2 = chains(cls.model, MODE_PHYSICS_AND_BONE)
        cls.mode1 = chains(cls.model, MODE_PHYSICS)
        cls.offsets = {}
        for chain in cls.mode2 + cls.mode1:
            cls.offsets.update(chain["offsets"])
        cls.on_proc, cls.on, cls.on_manifest = run_bake(cls.model_path, cls.motion_path, "real-on")
        cls.off_proc, cls.off, _ = run_bake(cls.model_path, cls.motion_path, "real-off", physics=False)

    def bound(self, index):
        return REAL_POSITION_FLOOR_RATIO * self.offsets[index]

    def judged_chains(self):
        return [chain for chain in self.mode2 if chain["judged"]]

    def test_the_scene_and_the_runs_are_the_pinned_ones(self):
        """仪器自证：现场身份（sha，在 require_scene 里判）、链的清单、以及物理开那一跑真的跑了物理。"""
        inputs = self.on_manifest["physics_inputs"]
        self.assertEqual(inputs["profile_name"], "stable", inputs)
        self.assertEqual(inputs["substeps"], SUBSTEPS, inputs)
        self.assertEqual([inputs["preroll_blend_steps"], inputs["preroll_hold_steps"]], [20, 200], inputs)
        self.assertEqual(inputs["preroll_source"], "profile", inputs)
        print("[T76] real asset: %d mode 2 chains (%d of them are judged), %d bones below the chain roots in all: %s"
              % (len(self.mode2), len(self.judged_chains()),
                 sum(len(chain["judged"]) for chain in self.mode2),
                 ", ".join("%s(%d links, angular stiffness %s)" % (chain["names"][0], len(chain["members"]),
                                                                 chain["stiffness"]) for chain in self.mode2)))
        self.assertEqual(len(self.mode2), 12, "the number of mode 2 chains changed (this asset is the one pinned by sha)")
        self.assertEqual(sum(len(chain["judged"]) for chain in self.mode2), 22, "the total number of mode 2 bones below the chain root changed")
        free = [chain for chain in self.judged_chains()
                if chain["stiffness"] is not None and chain["stiffness"] <= FREE_ANGULAR_STIFFNESS]
        self.assertEqual([chain["names"][0] for chain in free], ["ﾈｸﾀｲ１"],
                         "the chain the almost-free-angular-spring rule picked is not the ﾈｸﾀｲ one: %s"
                         % [(chain["names"][0], chain["stiffness"]) for chain in self.judged_chains()])
        long_chains = [chain for chain in self.judged_chains() if len(chain["members"]) >= LONG_CHAIN_BONES]
        self.assertEqual([chain["names"][0] for chain in long_chains], ["ﾈｸﾀｲ１", "右髪２", "左髪２"],
                         "the list of long chains (>= %d bones) changed: %s"
                         % (LONG_CHAIN_BONES, [chain["names"][0] for chain in long_chains]))

    def test_the_real_mode2_positions_move_with_physics(self):
        """★ 判据本体（真资产臂，位置）★：链根以下的每根 mode 2 骨的位置必须随物理变。

        两条下界：每根骨 0.002 × 它自己那一节的长度（地板），有身子的链（≥ 3 节）另有
        末端 > 0.5 单位（锚在票 03 的 MMD 采集上）。今天这些量是**恰好 0.000000000**。
        """
        rows, violations = [], []
        for chain in self.judged_chains():
            part, bad = measure_positions(self.model, self.on, self.off, chain, STEADY, self.bound)
            rows += part
            violations += bad
            if len(chain["members"]) >= SHORT_CHAIN_BONES:
                tip = chain_end_row(self.model, self.on, self.off, chain, STEADY, REAL_CHAIN_END_UNITS)
                rows.append(tip)
                if tip["units"] <= tip["bound"]:
                    violations.append(tip)
        print("[T76] real asset (mode 2, position): %d bones + %d chain ends x %d frames; measured max displacement %.9f..%.6f units"
              % (sum(len(chain["judged"]) for chain in self.judged_chains()),
                 sum(1 for chain in self.judged_chains() if len(chain["members"]) >= SHORT_CHAIN_BONES),
                 len(STEADY), min(row["units"] for row in rows), max(row["units"] for row in rows)))
        if violations:
            self.fail("* the real asset (mode 2): the world position of every bone below the chain root must differ "
                      "by more than the lower bound from the physics-off run (per bone = %.3f x the length of its "
                      "own link; chain end = %.3f units, anchored on the 1.908358 measured for ﾈｸﾀｲ５ in the ticket "
                      "03 capture). %d / %d did not: \n %s \n (in the same run the mode 1 chains and the "
                      "descendants whose parent is mode 2 and which have no rigid body of their own both move -- "
                      "see test_the_same_run_moves_something; so nothing moved at all is not a property of that "
                      "run.)"
                      % (REAL_POSITION_FLOOR_RATIO, REAL_CHAIN_END_UNITS, len(violations), len(rows),
                         describe_positions(violations)))

    def test_the_real_free_chain_aligns_with_gravity(self):
        """★ 判据本体（真资产臂，自由链）★：**资产说它自由**的那条链（关节角弹簧 0.1，唯一命中 ≤ 1.0）

        稳态窗口里每节的连接方向必须与正下方夹角 ≤ 15 度。阈值锚在票 03 采集：MMD 自己那一趟
        ﾈｸﾀｲ２..５ 是 0.71/1.24/1.72/2.36 度（同一趟的物理关是 12.97/48.93/95.80/15.81 度）。
        """
        free = [chain for chain in self.judged_chains()
                if chain["stiffness"] is not None and chain["stiffness"] <= FREE_ANGULAR_STIFFNESS]
        self.assertTrue(free, "the angular-spring-free rule selected no chain at all -- this criterion is empty")
        bad = []
        for chain in free:
            rows = measure_directions(self.model, self.on, chain, STEADY)
            fk_rows = measure_directions(self.model, self.off, chain, STEADY)
            print("[T76] real asset (free chain %s, angular stiffness %s, direction): worst %.3f degrees "
                  "(threshold %.1f degrees); the FK run's worst is %.3f degrees"
                  % (chain["names"][0], chain["stiffness"], rows[0]["degrees"],
                     HANG_LIMIT_DEG, fk_rows[0]["degrees"]))
            bad += [row for row in rows if row["degrees"] > HANG_LIMIT_DEG]
        if bad:
            self.fail("* the real asset: on the chain whose angular spring is almost free (<= %.1f in the PMX joint "
                      "block => gravity decides and the equilibrium is vertical), the link direction of every link "
                      "must be within %.1f degrees of straight down (the threshold is anchored on the ticket 03 "
                      "capture: MMD itself is 0.71/1.24/1.72/2.36 degrees for ﾈｸﾀｲ２..５ => a 6.4x margin). %d did "
                      "not: \n %s"
                      % (FREE_ANGULAR_STIFFNESS, HANG_LIMIT_DEG, len(bad), describe_directions(bad)))

    def test_the_real_hair_chain_tails_align_with_gravity(self):
        """★ 判据本体（真资产臂，髪链远端）★：长链里**角弹簧不自由**的那些（= 髪那两条）判远端 3 节。

        阈值与自由链同一个 15 度，锚在票 03 采集：MMD 自己帧 100 的第 5..8 节是
        12.61/5.14/0.70/3.91 度 ⇒ 远端 3 节对 15 度有 2.9 倍余量；第 3、4 节（55.32/42.61 度）
        MMD 自己也不垂，所以**不判**（那是另一条缺陷：髪的角弹簧 10 比领带强 100 倍）。
        """
        hair = [chain for chain in self.judged_chains()
                if len(chain["members"]) >= LONG_CHAIN_BONES
                and chain["stiffness"] is not None and chain["stiffness"] > FREE_ANGULAR_STIFFNESS]
        self.assertTrue(hair, "there is no angular-spring-not-free chain among the long chains -- that rule is empty")
        bad = []
        for chain in hair:
            indices = tail_of(chain, HAIR_TAIL_BONES)
            rows = measure_directions(self.model, self.on, chain, STEADY, indices)
            fk_rows = measure_directions(self.model, self.off, chain, STEADY, indices)
            print("[T76] real asset (hair chain %s, tail %d links, direction): worst %.3f degrees "
                  "(threshold %.1f degrees); the FK run's worst is %.3f degrees"
                  % (chain["names"][0], len(indices), rows[0]["degrees"],
                     HANG_LIMIT_DEG, fk_rows[0]["degrees"]))
            bad += [row for row in rows if row["degrees"] > HANG_LIMIT_DEG]
        if bad:
            self.fail("* the real asset: the hair chains (angular spring %.1f, not free) -- their tail %d links "
                      "must be within %.1f degrees of straight down (the threshold is anchored on the ticket 03 capture: "
                      "links 5..8 are 12.61/5.14/0.70/3.91 degrees and links 3, 4 are 55.32/42.61 degrees, so only "
                      "the tail is judged). %d did not: \n %s"
                      % (FREE_ANGULAR_STIFFNESS, HAIR_TAIL_BONES, HANG_LIMIT_DEG, len(bad),
                         describe_directions(bad)))

    def test_the_same_run_moves_something(self):
        """控制臂（同一次跑里本来就该动的东西）：「都没动」不是这一跑的性质。

        两样都在**同一次物理开那一跑**里量：① mode 1 的链的末端（位置本来就由物理写回）；
        ② 父骨是 mode 2、自己没有刚体的后代（非物理的骨按父骨的世界姿态求导 —— 这条今天就是通的，
        缺的正是把 mode 2 的骨自己也放回这条求导链上）。
        """
        controls = [chain for chain in self.mode1 if len(chain["members"]) >= SHORT_CHAIN_BONES]
        self.assertTrue(controls, "there is no judgeable chain in mode 1 -- this control arm is empty")
        tips = []
        for chain in controls:
            tips.append(chain_end_row(self.model, self.on, self.off, chain, STEADY, REAL_CHAIN_END_UNITS))
        descendants = []
        for chain in self.mode2:
            for index in chain["descendants"]:
                frame, units = displacement(self.on, self.off, index, STEADY)
                descendants.append({"bone": self.model["bones"][index]["name"], "index": index,
                                    "frame": frame, "bound": REAL_CHAIN_END_UNITS, "units": units,
                                    "rule": "descendant"})
        print("[T76] real asset (the controls in the same run): mode 1 chain ends %s units; the non-physics "
              "descendants of the mode 2 chains %s units"
              % (", ".join("%s %.3f" % (row["bone"], row["units"]) for row in tips),
                 ", ".join("%s %.6f" % (row["bone"], row["units"]) for row in descendants)))
        self.assertGreater(max(row["units"] for row in tips), REAL_CHAIN_END_UNITS,
                           "not one mode 1 chain in the same run moved %.3f units => that run did not run physics at all:\n %s"
                           % (REAL_CHAIN_END_UNITS, describe_positions(tips)))
        self.assertGreater(max(row["units"] for row in descendants), REAL_CHAIN_END_UNITS,
                           "not one descendant whose parent is mode 2 and which has no rigid body of its own moved %.3f "
                           "units => the mechanism by which the position propagates, which is green today, broke:\n %s" % (REAL_CHAIN_END_UNITS, describe_positions(descendants)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
