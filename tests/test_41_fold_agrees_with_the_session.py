#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 41 的实现轮：折叠的链节解算必须与**会话**（求值器的模型自带 IK）同答 —— 一处实现。

裁决见 .scratch/gui-motion-editing/issues/41-fold-must-agree-with-the-evaluator-ik.md：
  * **A 通过：折叠不解算** —— 接管帧（**快照**目标 = ik_takeover 不带 --goal）与未接管帧走**同一段**
    折叠代码；意图 = **该帧求值姿态**（会话给你看的那一份），键 = 局部旋转折进 anim；
  * 显式 `--goal` 保持票 08 的 CCD（本文件只钉「它还在 + 它的偏差不许沉默」，见 ExplicitGoalTest）。

判据（每条一个**独立生产者** + 一条**会失败的路**；期望值不来自被测实现）：
  1. **两边都出得来产物**：miku 腿链与尾链的**控制组（未编辑动作）**与**编辑组**都必须 rc=0、
     盘上有产物、不留 .partial。今天（master）：腿链控制组 rc=1（自检 1.90797567）、编辑组 rc=1
     （1.86092687），全落在链节的付与子 ⇒ 这条今天**红**。
  2. **产物 vs 会话（差分）**：地板在**同一份图上**用**未编辑控制组**量 **4 次**（4 个帧）；
     ① 断言**地板本身** ≤ 1e-4（否则这条差分判据没有牙 —— 尾链今天的地板是 1.74150280e-03 ⇒ 红）；
     ② 编辑组的偏差 ≤ max(地板, 1e-4)。生产者：产物 = collapse 写出来的**字节**（独立 dump）；
     会话 = dump_bones 跑源动作 / 编辑动作（同一个求值器，但不是被测的那条路）。
  3. **目标到达两边比**：产物的 |末端 − IK 骨| == 会话的（**双向**比较，不是单向 ≤）。
     今天尾链：产物 6.43330397e-06 / 会话 1.83343790e-01 ⇒ 红。
  4. **「不解算」这条契约本身**：快照接管的运行里 `solves=0`、日志里**没有** collapse.solve:。
     今天 solves=1（内部 CCD）⇒ 红。
  5. **自检的对账范围要点名**：`SCOPE=ik_constraint_affected_bones` 的骨数必须等于**从 PMX 自己**
     推出来的「链节子树」骨数（另一份生产者）；链节的**付与子**不在里面，它们由判据 2/6 管。
  6. **付与闭包跟着父骨走**（会话判据）：编辑帧上链节的付与子真的动了（> 0.1），而产物必须跟着
     （≤ 地板）。★ 反证②「冻结付与子＝给 D 骨写补偿键」**只在编辑帧上**红（见 FreezeAppendChildTest）。
  7. **一根自己就是付与子的链节**（fixtures/append-chain.pmx 的 回転付与子，付与率 0.6）写回时
     必须把 append 算进去：产物 vs 会话 ≤ 地板。★ 反证③「write_back_rotation 里把 append 当单位」
     ⇒ 这条红 —— 而 miku 的链节付与全是单位，所以 ③ 只能在**这份样机**上有牙（见报告）。

两个 miku 资产是**必需但不可提交**的资产（tests/ground_truth.py 的 require_miku()：缺了**红**，不 skip）。

★ **帧相关**（票 40 的实现轮实测：同一条链，帧 20 自检 1.17e-04 红，帧 0 绿 3.58e-06）★ ⇒ 判据钉在**帧 100**
（tok.vmd 上 `左足ＩＫ` 有键、编辑真的把腿移动了 1.10375747）：用例自己量 `edit_moved` / `link_moved` / `closure_moved`
并断言 > 0.1，**只跑「目标没动过」的帧的判据会空转**，这条断言就是防它。
"""
import json
import math
import os
import re
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import ground_truth as gt  # noqa: E402  —— 不可提交资产 / 真值现场的定位器（唯一实现）

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
TMP = os.path.join(ROOT, "build", "test-tmp", "t41-fold")

EDIT_FRAME = 100                 # 票 40 的 GUI 手势量出来的那一帧（tok.vmd 上 IK 骨有键、且链真的会动）
FLOOR_FRAMES = (25, 50, 75, 100)  # 地板量 4 次（同一份图、未编辑控制组）
EDIT_DELTA_Y = 0.4               # 把 IK 骨在帧 100 上移 +0.4 MMD 单位（票 40/41 的同一个编辑）
# 地板本身的**上限**（裁决原话：「断言地板本身 ≤ 1e-4」）。它不是容差常数：容差 = max(实测地板, 这条线)，
# 而实测地板自己也被钉在这条线以内 —— 所以「仪器很烂」不能把判据糊过去（尾链今天就是这么红的）。
FLOOR_LINE = 1.0e-4

LEG_IK, TOE_IK = "左足ＩＫ", "左つま先ＩＫ"
LEG_LINKS = ("左足", "左ひざ", "左足首")   # 左足ＩＫ 的两个链节 + 左つま先ＩＫ 的链节（共享骨 左足首）
LEG_END, LEG_EFFECTOR = "左つま先", "左足首"
TAIL_IK, TAIL_END = "しっぽＩＫ", "しっぽ１３"
APPEND_MODEL = os.path.join(FIXTURES, "append-chain.pmx")
APPEND_MOTION = os.path.join(FIXTURES, "append-chain.vmd")
APPEND_CHAIN = "parent,rotate_child"          # 第二根链节自己就是付与子（付与率 0.6，付与親 = parent）
APPEND_END = "move_child"                      # 末端取 回転付与子 的子骨（本票不跑 CCD：end 只影响前置条件）


def ensure_tmp():
    os.makedirs(TMP, exist_ok=True)


def tmp_path(name):
    ensure_tmp()
    return os.path.join(TMP, name)


def run_mmdm(tag, *args, timeout=1800):
    """跑一次 CLI，**原始输出落盘**（build/test-tmp/t41-fold/<tag>.log）—— 报告里引的就是它。"""
    ensure_tmp()
    env = dict(os.environ)
    qt_bin = os.path.join(ROOT, ".dsh", "qt", "6.11.2", "msvc2022_64", "bin")
    if os.path.isdir(qt_bin):
        env["PATH"] = qt_bin + os.pathsep + env.get("PATH", "")
    proc = subprocess.run([MMDM] + list(args), cwd=ROOT, env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)
    with open(tmp_path(tag + ".log"), "w", encoding="utf-8", newline="") as handle:
        handle.write(" ".join([MMDM] + list(args)) + "\n" + proc.stdout + proc.stderr)
    return proc


def required_motion():
    """真值现场里的 tok.vmd（miku 的动作）。★ **缺了红，不 skip**：它与 miku 同属「本机资产」。"""
    model = gt.require_miku()
    dsh = os.path.dirname(os.path.dirname(model))
    path = os.path.join(dsh, "ground", "tok.vmd")
    if not os.path.isfile(path):
        raise gt.RequiredAssetMissing(
            "miku 的动作不在本机（这一条故意不 skip）：要的文件 %s；找过的候选：%s（不存在）。"
            "怎么补：按 docs/mmd-oracle-refresh.md 采一份真值现场到 <repo>/.dsh/ground/ 下。"
            % (path, path))
    return path


def inspect_bones(model):
    proc = run_mmdm("inspect", "inspect", "--model", model, "--format", "json")
    if proc.returncode != 0:
        raise AssertionError("inspect 失败：%s%s" % (proc.stdout, proc.stderr))
    text = proc.stdout
    return json.loads(text[text.index("{"):])["models"][0]["bones"]


# ---------------------------------------------------------------- 独立解析 VMD（骨键段）
VMD_BONE_STRIDE = 111


def vmd_bone_tracks(path):
    """{骨名: [(frame, translate, rotation), ...]} —— 只读骨键段，独立于被测实现。"""
    with open(path, "rb") as handle:
        data = handle.read()
    offset = 50
    count = struct.unpack_from("<I", data, offset)[0]
    offset += 4
    tracks = {}
    for _ in range(count):
        name = data[offset:offset + 15].split(bytes([0]))[0].decode("cp932", "replace")
        frame = struct.unpack_from("<I", data, offset + 15)[0]
        translate = struct.unpack_from("<3f", data, offset + 19)
        rotation = struct.unpack_from("<4f", data, offset + 31)
        tracks.setdefault(name, []).append((frame, translate, rotation))
        offset += VMD_BONE_STRIDE
    return {name: sorted(entries) for name, entries in tracks.items()}


def sampled_key(tracks, name, frame):
    """动作采样口径（motion_sampler.h）：取帧号 <= frame 的最后一个键；早于第一个键时取第一个键；
    一个键都没有 ⇒ None。"""
    entries = tracks.get(name) or []
    if not entries:
        return None
    earlier = [entry for entry in entries if entry[0] <= frame]
    return earlier[-1] if earlier else entries[0]


# ---------------------------------------------------------------- 四元数小工具（反证②要用）
def qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz)


def qconj(q):
    return (-q[0], -q[1], -q[2], q[3])


def qnorm(q):
    length = math.sqrt(sum(value * value for value in q))
    return tuple(value / length for value in q) if length else (0.0, 0.0, 0.0, 1.0)


def quat_from_matrix(m):
    """行主序 3x3 的旋转部分 → 四元数（x,y,z,w）。与 test_10 的 quat_from_matrix 同一套公式。"""
    trace = m[0] + m[5] + m[10]
    if trace > 0.0:
        s = math.sqrt(trace + 1.0) * 2.0
        q = ((m[9] - m[6]) / s, (m[2] - m[8]) / s, (m[4] - m[1]) / s, 0.25 * s)
    elif m[0] > m[5] and m[0] > m[10]:
        s = math.sqrt(1.0 + m[0] - m[5] - m[10]) * 2.0
        q = (0.25 * s, (m[1] + m[4]) / s, (m[2] + m[8]) / s, (m[9] - m[6]) / s)
    elif m[5] > m[10]:
        s = math.sqrt(1.0 + m[5] - m[0] - m[10]) * 2.0
        q = ((m[1] + m[4]) / s, 0.25 * s, (m[6] + m[9]) / s, (m[2] + m[8]) / s)
    else:
        s = math.sqrt(1.0 + m[10] - m[0] - m[5]) * 2.0
        q = ((m[2] + m[8]) / s, (m[6] + m[9]) / s, 0.25 * s, (m[4] - m[1]) / s)
    return qnorm(q)


# ---------------------------------------------------------------- dump_bones
def dump_world(model, motion, start, end, tag):
    """{(frame, bone_index): (骨名, 16 个 float 的世界矩阵)}（dump_bones 的 JSONL）。"""
    output = tmp_path(tag + ".jsonl")
    proc = run_mmdm("dump_" + tag, "dump_bones", "--model", model, "--motion", motion, "--start", str(start),
                    "--end", str(end), "--output", output, "--format", "json")
    if proc.returncode != 0:
        raise AssertionError("dump_bones 失败：%s%s" % (proc.stdout, proc.stderr))
    rows = {}
    with open(output, encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            row = json.loads(line)
            rows[(row["frame"], row["idx"])] = (row["bone"], row["m"])
    return rows


def position(matrix):
    return (matrix[3], matrix[7], matrix[11])


def distance(a, b):
    return math.dist(a, b)


def worst_delta(left, right, frames):
    """两份 dump 之间**位置**的最大差 + 它在哪（帧不在 frames 里的跳过；两边都有的骨才算）。"""
    worst = -1.0
    where = None
    missing = 0
    for (frame, index), (bone, matrix) in left.items():
        if frame not in frames:
            continue
        other = right.get((frame, index))
        if other is None:
            missing += 1
            continue
        delta = distance(position(matrix), position(other[1]))
        if delta > worst:
            worst, where = delta, "frame=%d bone=%s" % (frame, bone)
    return worst, where, missing


def worst_delta_of_bones(left, right, frame, bones):
    """同一帧、只比**指名的那几根骨**（付与闭包用）。"""
    worst = -1.0
    where = None
    for index in bones:
        left_row = left.get((frame, index))
        right_row = right.get((frame, index))
        if left_row is None or right_row is None:
            continue
        delta = distance(position(left_row[1]), position(right_row[1]))
        if delta > worst:
            worst, where = delta, "frame=%d bone=%s" % (frame, left_row[0])
    return worst, where


# ---------------------------------------------------------------- 两个 miku 资产
class Asset(object):
    """一个资产 = 模型 + 动作 + 一张图（链节的**名字**来自 PMX 自己）+ 一个编辑。"""

    def __init__(self, tag, model, motion, chain, end, goal_bone, ik_bone, effector, delta_y):
        self.tag = tag
        self.model = model
        self.motion = motion
        self.chain = list(chain)
        self.end = end
        self.goal_bone = goal_bone
        self.ik_bone = ik_bone
        self.effector = effector
        self.delta_y = delta_y


def index_of(bones, name):
    for bone in bones:
        if bone["name"] == name:
            return bone["index"]
    raise AssertionError("PMX 里没有这根骨：%s" % name)


def miku_assets():
    """两个资产（都从 **PMX 自己** 推出名字/链节，不手抄全角数字）：
      * leg：链 = 左足ＩＫ 的链节 + 左つま先ＩＫ 的链节（**共享骨 左足首**，票 31 的前置条件要求
        「与影响集相交的每条模型 IK 的关节集 ⊆ 链节集」⇒ 一条 3 链节的约束就够，不必拼 N 条约束的图）；
      * tail：链 = しっぽＩＫ 的 12 个链节（顺序取 PMX joints 的**反转**，root 在前）。
    """
    model = gt.require_miku()
    motion = required_motion()
    bones = inspect_bones(model)
    by_name = {bone["name"]: bone for bone in bones}
    # 腿：先证明 PMX 自己说的关节集与我们要塞进链节的名字一致（前置条件来自资产，不是我们编的）
    leg_ik = by_name[LEG_IK]["ik"]
    toe_ik = by_name[TOE_IK]["ik"]
    leg_joints = sorted(bones[joint["bone"]]["name"] for joint in leg_ik["joints"])
    toe_joints = sorted(bones[joint["bone"]]["name"] for joint in toe_ik["joints"])
    if leg_joints != sorted([LEG_LINKS[0], LEG_LINKS[1]]) or toe_joints != [LEG_LINKS[2]]:
        raise AssertionError("PMX 的腿 IK 关节集变了：%s / %s（这份样机的判据要跟着更新）"
                             % (leg_joints, toe_joints))
    tail_ik = by_name[TAIL_IK]["ik"]
    tail_chain = [bones[joint["bone"]]["name"] for joint in reversed(tail_ik["joints"])]
    tail_end = bones[tail_ik["target"]]["name"]
    if tail_end != TAIL_END or len(tail_chain) != 12:
        raise AssertionError("PMX 的尾链变了：end=%s links=%d" % (tail_end, len(tail_chain)))
    return [
        Asset("leg", model, motion, LEG_LINKS, LEG_END, LEG_IK, LEG_IK, LEG_EFFECTOR, EDIT_DELTA_Y),
        Asset("tail", model, motion, tail_chain, tail_end, TAIL_IK, TAIL_IK, tail_end, EDIT_DELTA_Y),
    ]


def bones_of(asset):
    return inspect_bones(asset.model)


def link_subtree(asset):
    """链节子树（**自检的对账范围**应该正好是它）：从 PMX 的 parent 字段推出来，另一份生产者。"""
    bones = bones_of(asset)
    links = {index_of(bones, name) for name in asset.chain}
    children = {}
    for bone in bones:
        children.setdefault(bone["parent"], []).append(bone["index"])
    seen = set()
    stack = list(links)
    while stack:
        current = stack.pop()
        if current in seen or current < 0:
            continue
        seen.add(current)
        stack.extend(children.get(current, []))
    return sorted(seen)


def append_closure(asset):
    """链节的**付与子**闭包（含它们的骨架子树）：PMX 的 append 字段 + parent 字段推出来。

    折叠**不写**这些骨（键只写给链节），但重放时它们跟着父骨走 —— 票 41 的裁决：这一批由**会话**
    那条判据管（判据 2/6），不进自检的对账范围。
    """
    bones = bones_of(asset)
    links = {index_of(bones, name) for name in asset.chain}
    children = {}
    for bone in bones:
        children.setdefault(bone["parent"], []).append(bone["index"])
    roots = []
    for bone in bones:
        append = bone.get("append") or {}
        if append.get("external") or append.get("parent", -1) < 0:
            continue
        if not (append.get("orientation") or append.get("translation")):
            continue
        if append["parent"] in links:
            roots.append(bone["index"])
    seen = set()
    stack = list(roots)
    while stack:
        current = stack.pop()
        if current in seen or current < 0:
            continue
        seen.add(current)
        stack.extend(children.get(current, []))
    return sorted(seen)


# ---------------------------------------------------------------- 流水线（每个资产一份，缓存）
def fk_to_ik(asset, tag, chain, end, goal_bone):
    graph = tmp_path(tag + ".ikgraph")
    proc = run_mmdm("fk_" + tag, "fk_to_ik", "--model", asset.model, "--motion", asset.motion,
                    "--chain", ",".join(chain), "--end", end, "--goal_bone", goal_bone,
                    "--bindings", graph)
    if proc.returncode != 0:
        raise AssertionError("fk_to_ik 失败：%s%s" % (proc.stdout, proc.stderr))
    return graph


def take_over(tag, model, graph, *extra):
    proc = run_mmdm(tag, "ik_takeover", "--model", model, "--bindings", graph, *extra)
    return proc


def collapse(tag, model, motion, graph):
    output = tmp_path(tag + ".vmd")
    for stale in (output, output + ".partial"):
        if os.path.exists(stale):
            os.remove(stale)
    proc = run_mmdm(tag, "collapse", "--model", model, "--motion", motion, "--bindings", graph,
                    "--output", output)
    return proc, (output if os.path.exists(output) else None)


def edit_key(tag, model, motion, bone, frame, delta_y):
    """用户故事：把 IK 骨在 frame 上移 +delta_y（票 40 的 GUI 手势就是写一条键）。"""
    tracks = vmd_bone_tracks(motion)
    sampled = sampled_key(tracks, bone, frame)
    base = sampled[1] if sampled is not None else (0.0, 0.0, 0.0)
    target = (base[0], base[1] + delta_y, base[2])
    output = tmp_path(tag + ".vmd")
    proc = run_mmdm(tag, "motion_set_key", "--model", model, "--motion", motion, "--output", output,
                    "--bone", bone, "--frame", str(frame), "--translation",
                    "%.9g,%.9g,%.9g" % target)
    if proc.returncode != 0:
        raise AssertionError("motion_set_key 失败：%s%s" % (proc.stdout, proc.stderr))
    return output, base, target


def solve_lines(text):
    return [line for line in text.splitlines() if "collapse.solve:" in line]


def selfcheck_line(text):
    for line in text.splitlines():
        if "collapse.selfcheck:" in line:
            return line
    raise AssertionError("没有 collapse.selfcheck 行：%s" % text)


_PIPELINES = {}


def pipeline(asset):
    """一个资产的整条流水线（跑一次、缓存）：控制组（未编辑）与编辑组各一份产物 + 两份会话。"""
    if asset.tag in _PIPELINES:
        return _PIPELINES[asset.tag]
    graph = fk_to_ik(asset, asset.tag + "-fold", asset.chain, asset.end, asset.goal_bone)
    marked = take_over("t41-%s-takeover" % asset.tag, asset.model, graph, "--frame", str(EDIT_FRAME))
    if marked.returncode != 0:
        raise AssertionError("ik_takeover 失败：%s%s" % (marked.stdout, marked.stderr))
    control_proc, control_product = collapse("t41-%s-control" % asset.tag, asset.model, asset.motion, graph)
    edited, base, target = edit_key("t41-%s-motion" % asset.tag, asset.model, asset.motion,
                                    asset.ik_bone, EDIT_FRAME, asset.delta_y)
    edited_proc, edited_product = collapse("t41-%s-edited" % asset.tag, asset.model, edited, graph)

    start, end = min(FLOOR_FRAMES), max(FLOOR_FRAMES)
    session_control = dump_world(asset.model, asset.motion, start, end, "t41-%s-session-control" % asset.tag)
    session_edited = dump_world(asset.model, edited, EDIT_FRAME, EDIT_FRAME,
                               "t41-%s-session-edited" % asset.tag)
    product_control = (dump_world(asset.model, control_product, start, end,
                                  "t41-%s-product-control" % asset.tag)
                       if control_product else {})
    product_edited = (dump_world(asset.model, edited_product, EDIT_FRAME, EDIT_FRAME,
                                 "t41-%s-product-edited" % asset.tag)
                      if edited_product else {})

    links = link_subtree(asset)
    closure = append_closure(asset)
    ik_index = index_of(bones_of(asset), asset.ik_bone)
    effector_index = index_of(bones_of(asset), asset.effector)

    def row(rows, frame, index):
        found = rows.get((frame, index))
        if found is None:
            raise AssertionError("dump 里没有 (frame=%d, bone=%d)：那份产物/会话根本没交出来" % (frame, index))
        return found

    floors = {}
    if product_control:
        for frame in FLOOR_FRAMES:
            floors[frame] = worst_delta(product_control, session_control, {frame})[0]
    floor = max(floors.values()) if floors else float("nan")
    bound = max(floor, FLOOR_LINE) if floors else float("nan")

    numbers = {
        "floor": floor, "floors": floors, "bound": bound,
        "floor_line": FLOOR_LINE,
        "control_selfcheck": selfcheck_line(control_proc.stdout + control_proc.stderr)
                             if control_proc.returncode in (0, 1) else "",
        "edited_selfcheck": selfcheck_line(edited_proc.stdout + edited_proc.stderr)
                            if edited_proc.returncode in (0, 1) else "",
        "scope_size": len(links),
        "closure": closure,
        "closure_names": [bones_of(asset)[index]["name"] for index in closure],
    }
    if product_edited:
        numbers["edited_delta"], numbers["edited_delta_at"] = worst_delta(
            product_edited, session_edited, {EDIT_FRAME})[:2]
        numbers["closure_delta"], numbers["closure_delta_at"] = worst_delta_of_bones(
            product_edited, session_edited, EDIT_FRAME, closure)
        numbers["edit_moved"], numbers["edit_moved_at"] = worst_delta(
            session_edited, session_control, {EDIT_FRAME})[:2]
        numbers["closure_moved"], numbers["closure_moved_at"] = worst_delta_of_bones(
            session_edited, session_control, EDIT_FRAME, closure)
        numbers["link_moved"], numbers["link_moved_at"] = worst_delta_of_bones(
            session_edited, session_control, EDIT_FRAME, links)
        product_arrival = distance(position(row(product_edited, EDIT_FRAME, effector_index)[1]),
                                   position(row(product_edited, EDIT_FRAME, ik_index)[1]))
        session_arrival = distance(position(row(session_edited, EDIT_FRAME, effector_index)[1]),
                                  position(row(session_edited, EDIT_FRAME, ik_index)[1]))
        numbers["product_arrival"] = product_arrival
        numbers["session_arrival"] = session_arrival
        numbers["arrival_gap"] = abs(product_arrival - session_arrival)
    _PIPELINES[asset.tag] = {
        "asset": asset, "graph": graph, "control_proc": control_proc, "control_product": control_product,
        "edited": edited, "edited_proc": edited_proc, "edited_product": edited_product,
        "base": base, "target": target, "session_control": session_control,
        "session_edited": session_edited, "product_control": product_control,
        "product_edited": product_edited, "numbers": numbers, "links": links, "closure": closure,
        "ik_index": ik_index, "effector_index": effector_index,
    }
    return _PIPELINES[asset.tag]


class MmdmTestCase(unittest.TestCase):
    """共同前置：二进制在（缺了 skip + 打印怎么补）；miku 与她的动作在（**缺了红**）。"""

    @classmethod
    def setUpClass(cls):
        if not os.path.exists(MMDM):
            raise unittest.SkipTest("mmdm.exe 不在：%s（补：cmd //c \"tools\\build.bat\"）" % MMDM)
        ensure_tmp()
        cls.cases = {}
        for asset in miku_assets():
            cls.cases[asset.tag] = pipeline(asset)

    def report(self, tag, case):
        numbers = case["numbers"]
        print("T41[%s] control rc=%d product=%s | edited rc=%d product=%s | solves=%s/%s"
              % (tag, case["control_proc"].returncode,
                 "YES" if case["control_product"] else "NO",
                 case["edited_proc"].returncode, "YES" if case["edited_product"] else "NO",
                 len(solve_lines(case["control_proc"].stdout)),
                 len(solve_lines(case["edited_proc"].stdout))))
        print("T41[%s] floor over %s = %s | bound = %.6g | edited delta = %s"
              % (tag, FLOOR_FRAMES,
                 ", ".join("%d:%.6g" % (frame, numbers["floors"].get(frame, float("nan"))) for frame in FLOOR_FRAMES),
                 numbers["bound"], numbers.get("edited_delta")))
        if "product_arrival" in numbers:
            print("T41[%s] goal arrival |%s - %s|: product=%.9g session=%.9g gap=%.9g"
                  % (tag, case["asset"].effector, case["asset"].ik_bone, numbers["product_arrival"],
                     numbers["session_arrival"], numbers["arrival_gap"]))
        if "closure_delta" in numbers:
            print("T41[%s] append closure %s: session moved %.6g (%s) | product delta %.6g (%s) | links moved %.6g"
                  % (tag, numbers["closure_names"], numbers["closure_moved"], numbers["closure_moved_at"],
                     numbers["closure_delta"], numbers["closure_delta_at"], numbers["link_moved"]))
        print("T41[%s] %s" % (tag, numbers["control_selfcheck"][:230]))


class FoldHandsOutAProductTest(MmdmTestCase):
    """判据 1：控制组与编辑组都必须交出产物（今天腿链上两组都是 rc=1，全落在链节的付与子）。"""

    def test_both_the_control_and_the_edit_hand_out_a_product(self):
        for tag, case in sorted(self.cases.items()):
            self.report(tag, case)
            with self.subTest(asset=tag):
                self.assertEqual(case["control_proc"].returncode, 0,
                                 "控制组（同一份图、**未编辑**的动作）被拒了：%s" % case["control_proc"].stdout[-2000:])
                self.assertIsNotNone(case["control_product"], "控制组 rc=0 却没有产物")
                self.assertEqual(case["edited_proc"].returncode, 0,
                                 "编辑组被拒了：%s" % case["edited_proc"].stdout[-2000:])
                self.assertIsNotNone(case["edited_product"], "编辑组 rc=0 却没有产物")
                for proc in (case["control_proc"], case["edited_proc"]):
                    self.assertNotIn("collapse.selfcheck_failed", proc.stdout)
                self.assertFalse(os.path.exists(case["edited_product"] + ".partial"))


class FoldAgreesWithTheSessionTest(MmdmTestCase):
    """判据 2（差分）：产物 vs 会话 —— 地板在同一份图上用**未编辑控制组**量 4 次。"""

    def test_the_floor_is_measured_on_the_unedited_control_and_is_tight(self):
        for tag, case in sorted(self.cases.items()):
            self.report(tag, case)
            numbers = case["numbers"]
            with self.subTest(asset=tag):
                self.assertEqual(len(numbers["floors"]), len(FLOOR_FRAMES),
                                 "地板没量够 4 次：%s" % numbers["floors"])
                for frame, value in sorted(numbers["floors"].items()):
                    print("T41[%s] floor@%d = %.9g" % (tag, frame, value))
                # ★ 「断言地板本身 ≤ 1e-4」★：未编辑的动作连地板都站不住 ⇒ 判据没有牙（尾链今天 1.74e-03）
                self.assertLessEqual(numbers["floor"], FLOOR_LINE,
                                     "%s：同一份图上**未编辑**的控制组与会话差 %.9g > %g ⇒ 折叠连「不动」都做不到"
                                     % (tag, numbers["floor"], FLOOR_LINE))

    def test_the_edited_product_is_no_worse_than_the_control_floor(self):
        for tag, case in sorted(self.cases.items()):
            numbers = case["numbers"]
            with self.subTest(asset=tag):
                self.assertIn("edited_delta", numbers, "%s：编辑组没有产物 ⇒ 比不了" % tag)
                print("T41[%s] edited delta = %.9g at %s（bound=%.6g，地板=%.6g）"
                      % (tag, numbers["edited_delta"], numbers["edited_delta_at"], numbers["bound"], numbers["floor"]))
                self.assertLessEqual(numbers["edited_delta"], numbers["bound"],
                                     "%s：编辑帧上产物与用户看见的会话差 %.9g（bound=%.9g）"
                                     % (tag, numbers["edited_delta"], numbers["bound"]))


class GoalArrivalIsComparedBothWaysTest(MmdmTestCase):
    """判据 3：**两边比** —— 产物的目标到达 == 会话的（不是单向 ≤）。"""

    def test_the_products_goal_arrival_equals_the_sessions(self):
        for tag, case in sorted(self.cases.items()):
            numbers = case["numbers"]
            with self.subTest(asset=tag):
                self.assertIn("product_arrival", numbers, "%s：没有产物 ⇒ 比不了" % tag)
                print("T41[%s] arrival product=%.9g session=%.9g gap=%.9g（会话这一条要够大才有判别力）"
                      % (tag, numbers["product_arrival"], numbers["session_arrival"], numbers["arrival_gap"]))
                # 判别力：两个候选（「解算器替换」那条错路会到 1e-3/6e-6 这种量级）必须被这条线分开
                self.assertGreater(max(numbers["product_arrival"], numbers["session_arrival"]), 1e-3,
                                   "%s：两边的目标到达都接近 0 ⇒ 这条判据分辨不出候选" % tag)
                self.assertLessEqual(numbers["arrival_gap"], numbers["bound"],
                                     "%s：|产物到达 − 会话到达| = %.9g > bound=%.9g"
                                     % (tag, numbers["arrival_gap"], numbers["bound"]))
                # 这次编辑是真的（否则上面的相等是恒真的）
                self.assertGreater(numbers["edit_moved"], 0.1,
                                   "%s：编辑帧上会话几乎没动（%.9g）⇒ 判据没有判别力" % (tag, numbers["edit_moved"]))


class FoldDoesNotSolveTest(MmdmTestCase):
    """判据 4：**折叠不解算** —— 快照接管的运行里一次解算都不发生（solves=0、没有 collapse.solve:）。"""

    def test_a_snapshot_takeover_never_reaches_a_solver(self):
        for tag, case in sorted(self.cases.items()):
            for label in ("control", "edited"):
                proc = case[label + "_proc"]
                text = proc.stdout + proc.stderr
                with self.subTest(asset=tag, run=label):
                    print("T41[%s/%s] solves=%d | 有 collapse.solve: 行：%d | collapse.takeover 行：%s"
                          % (tag, label, len(solve_lines(text)), len(solve_lines(text)),
                             [line for line in text.splitlines() if "collapse.takeover:" in line][:1]))
                    self.assertEqual(solve_lines(text), [],
                                     "快照帧（没有 --goal）跑到了解算器：%s" % solve_lines(text)[:2])
                    takeover_lines = [line for line in text.splitlines() if "collapse.takeover:" in line]
                    self.assertTrue(takeover_lines, "没有 collapse.takeover 行")
                    self.assertIn("solves=0", takeover_lines[0],
                                  "快照接管的运行里 solves 不是 0：%s" % takeover_lines[0])


class SelfCheckScopeTest(MmdmTestCase):
    """判据 5：自检的对账范围**点名** = ik_constraint_affected_bones（= 折叠真正写过的骨）。"""

    def test_the_selfcheck_names_the_folded_set_and_its_size_matches_the_model(self):
        for tag, case in sorted(self.cases.items()):
            line = case["numbers"]["control_selfcheck"]
            subtree = link_subtree(case["asset"])
            with self.subTest(asset=tag):
                print("T41[%s] scope 期望 %d 根（PMX 的链节子树 %s）：%s"
                      % (tag, len(subtree), [bones_of(case["asset"])[i]["name"] for i in subtree], line[-220:]))
                self.assertIn("SCOPE=ik_constraint_affected_bones", line,
                              "自检没有点名对账范围：%s" % line)
                self.assertIn("the %d bone(s)" % len(subtree), line,
                              "自检的对账范围与 PMX 推出来的链节子树（%d 根）不一致：%s" % (len(subtree), line))


class AppendClosureFollowsTest(MmdmTestCase):
    """判据 6：链节的**付与子**由**会话**这条判据管（它们不在自检的对账范围里）。

    生产者也**来自 PMX**（append 字段 + parent 字段推出来），不是被测实现里的那个集合。
    """

    def test_the_append_closure_moves_with_the_edit_and_the_product_follows_it(self):
        for tag, case in sorted(self.cases.items()):
            numbers = case["numbers"]
            with self.subTest(asset=tag):
                if not case["edited_product"]:
                    self.fail("%s：编辑组没有产物（rc=%d）⇒ 这条判据的对象不存在"
                              % (tag, case["edited_proc"].returncode))
                print("T41[%s] 付与闭包 = %s" % (tag, numbers["closure_names"] or "（这份资产没有付与骨）"))
                # 判别力：编辑帧上链节真的转了（否则下面「付与子跟着动了」是恒真的）
                self.assertGreater(numbers["link_moved"], 0.1,
                                   "%s：链节在编辑帧上几乎没动 ⇒ 付与闭包这条判据没有判别力" % tag)
                if not case["closure"]:
                    # 尾链的 12 根链节都没有付与親（PMX 的 append 字段可判）⇒ 这份资产量不了付与闭包。
                    # 腿链是**必须**有的那一份（左足D/左ひざD/左足首D/左足先EX），它缺了就在下面红。
                    print("T41[%s] 这份资产没有付与骨 ⇒ 付与闭包这条判据只在腿链上量" % tag)
                    continue
                # 编辑帧上付与子真的跟着父骨动了（量出来 > 0.1）
                self.assertGreater(numbers["closure_moved"], 0.1,
                                   "%s：付与子在编辑帧上几乎没动（%.9g）⇒ 判据没有判别力"
                                   % (tag, numbers["closure_moved"]))
                # 产物必须跟着走（≤ 地板）：冻结它们（给 D 骨写补偿键）会在这里红 —— 见报告的反证②
                self.assertLessEqual(numbers["closure_delta"], numbers["bound"],
                                     "%s：付与闭包上产物与会话差 %.9g（bound=%.9g）—— 付与子被冻住了？"
                                     % (tag, numbers["closure_delta"], numbers["bound"]))


class ExplicitGoalDomainTest(MmdmTestCase):
    """★ 显式 --goal 的**适用域声明** ★：那条路仍是票 08 的 CCD，而且它的偏差**不许沉默**。

    （a) 的决定：只改快照这条路 ⇒ 显式 goal 一个字节没动（`collapse.solve:` 还在）；
    偏差落在链节的付与子上（解算器的答案里它们是源姿态，重放时它们跟着新父骨走），
    自检的对账范围收窄之后它不再拦交付，但必须由 collapse.selfcheck.out_of_scope **点名报出来**。
    """

    def test_an_explicit_goal_still_solves_and_its_out_of_scope_drift_is_named(self):
        case = self.cases["leg"]
        asset = case["asset"]
        session = case["session_edited"]
        goal = position(session[(EDIT_FRAME, case["ik_index"])][1])
        graph = tmp_path("t41-leg-goal.ikgraph")
        with open(case["graph"], "r", encoding="utf-8") as source, \
                open(graph, "w", encoding="utf-8", newline="") as target:
            target.write(source.read())
        marked = take_over("t41-leg-goal-takeover", asset.model, graph, "--frame", str(EDIT_FRAME),
                           "--goal", "%.9g,%.9g,%.9g" % goal)
        self.assertEqual(marked.returncode, 0, marked.stdout + marked.stderr)
        proc, product = collapse("t41-leg-goal", asset.model, asset.motion, graph)
        text = proc.stdout + proc.stderr
        solves = solve_lines(text)
        out_of_scope = [line for line in text.splitlines() if "collapse.selfcheck.out_of_scope:" in line]
        out_of_scope_bone = [line for line in text.splitlines() if "collapse.selfcheck.bone:" in line]
        print("T41[leg/goal] rc=%d product=%s solves=%d out_of_scope=%d in_scope_bone=%d"
              % (proc.returncode, "YES" if product else "NO", len(solves), len(out_of_scope),
                 len(out_of_scope_bone)))
        for line in solves[:1] + out_of_scope[:1]:
            print("T41[leg/goal] " + line[:240])
        self.assertEqual(len(solves), 1, "显式 --goal 那条路没走 CCD（(a) 的决定被动了）：%s" % text[-2000:])
        self.assertEqual(proc.returncode, 0, "对账范围收窄之后这一跑不该被拒：%s" % text[-2000:])
        self.assertIsNotNone(product)
        self.assertTrue(out_of_scope, "付与子上的偏差被**沉默**了：没有 collapse.selfcheck.out_of_scope 行")
        line = out_of_scope[0]
        for name in ("左足D", "左ひざD", "左足首D"):
            self.assertIn(name, line, "点名的骨不全（缺 %s）：%s" % (name, line))
        match = re.search(r"position_error=(\S+)", line)
        self.assertIsNotNone(match, "out_of_scope 行里没有数字：%s" % line)
        drift = float(match.group(1))
        print("T41[leg/goal] 超出自检范围的偏差 = %.9g（设计轮那条两约束的图上是 2.67819333）" % drift)
        self.assertGreater(drift, 1e-3, "这一跑的超范围偏差只有 %.9g ⇒ 这不是「付与子被冻住」那条路" % drift)


def rotation_angle_degrees(quaternion):
    """一个四元数代表的旋转角（度）：2*atan2(|v|, |w|)。"""
    vector = math.sqrt(sum(component * component for component in quaternion[:3]))
    return math.degrees(2.0 * math.atan2(vector, abs(quaternion[3])))


class AppendLinkWriteBackTest(unittest.TestCase):
    """★ 反证③ 的资产 ★ 一根**自己就是付与子**的链节被写回时，append 必须被算进去。

    为什么必须换这份样机（两处实测，见报告）：
      * miku 腿链/尾链的链节（左足/左ひざ/左足首、しっぽ１..１２）的 append 全是**单位四元数**；
      * `write_back_rotation` 只在**模型自带 IK 真的转过这根骨**（ik_rotate ≠ 单位）时才被调用
        （快照那条路上恒等折叠走的是快速路径）—— 而全仓资产里**没有一根骨同时是「IK 链节」与
        「付与子」**（scripts 扫过 14 份 PMX + miku：BOTH=[]）。所以 ③ 只能在**显式 goal** 这条路上量；
        而且这里**故意把目标点放在工具当前位置**（CCD `moved=false`）：这样「解算的答案 vs 重放的
        跟随」那条既有局限（付与子跟着被转的父骨）不会掺进来，量的就只剩 append 有没有被折进键里。

      判据：这一跑必须交出产物（rc=0）、自检的对账范围内（回転付与子 的子树）误差 ≤ 地板；
      而 ③（把 append 当单位）会让它**红**（自检拒绝、不留产物）—— 那一对原始输出在报告里。
    """

    def test_a_link_that_appends_its_parent_carries_its_append_in_the_written_key(self):
        if not os.path.exists(MMDM):
            raise unittest.SkipTest("mmdm.exe 不在：%s（补：cmd //c \"tools\\build.bat\"）" % MMDM)
        ensure_tmp()
        tracks = vmd_bone_tracks(APPEND_MOTION)
        parent_keys = tracks.get("親") or []
        self.assertTrue(parent_keys, "append-chain.vmd 里没有 親 的键 ⇒ 这份资产测不了付与")
        frames = [entry[0] for entry in parent_keys]
        turning = max(frames, key=lambda frame: rotation_angle_degrees(sampled_key(tracks, "親", frame)[2]))
        angle = rotation_angle_degrees(sampled_key(tracks, "親", turning)[2])
        print("T41[append] 親 的键帧 = %s；转得最多的是 %d（%.3f 度）；付与率 0.6 ⇒ 回転付与子 的付与 ~%.3f 度"
              % (frames, turning, angle, angle * 0.6))
        self.assertGreater(angle, 5.0, "父骨几乎没转 ⇒ 这条判据没有判别力")
        session = dump_world(APPEND_MODEL, APPEND_MOTION, turning, turning, "t41-append-session")
        tip = position(session[(turning, 3)][1])          # 移動付与子（回転付与子 的子骨）的世界位置
        graph = tmp_path("t41-append-goal.ikgraph")
        proc = run_mmdm("t41-append-goal-graph", "fk_to_ik", "--model", APPEND_MODEL,
                        "--motion", APPEND_MOTION, "--chain", "回転付与子", "--end", "移動付与子",
                        "--bindings", graph)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        marked = run_mmdm("t41-append-goal-takeover", "ik_takeover", "--model", APPEND_MODEL,
                          "--bindings", graph, "--frame", str(turning),
                          "--goal", "%.9g,%.9g,%.9g" % tip)
        self.assertEqual(marked.returncode, 0, marked.stdout + marked.stderr)
        collapsed, product = collapse("t41-append-goal", APPEND_MODEL, APPEND_MOTION, graph)
        text = collapsed.stdout + collapsed.stderr
        print("T41[append] 回転付与子（付与子，付与率 0.6）在帧 %d 被显式 goal 写回：rc=%d product=%s"
              % (turning, collapsed.returncode, "YES" if product else "NO"))
        for line in text.splitlines():
            if "collapse.selfcheck:" in line or "collapse.solve:" in line:
                print("T41[append] " + line[:220])
        # 正控：CCD 没动（目标点就是当前位置）⇒ 从源姿态反解出来的 anim 必须还原成同一个局部旋转
        self.assertIn("moved=false", text, "这一跑本该是「工具已经在目标点上」（moved=false）：%s" % text[-800:])
        self.assertEqual(collapsed.returncode, 0, "自检拒了这一跑：%s" % text[-1500:])
        self.assertIsNotNone(product)
        self.assertNotIn("collapse.selfcheck.bone:", text, "自检点名了骨：%s" % text[-1500:])
        folded = dump_world(APPEND_MODEL, product, turning, turning, "t41-append-product")
        delta, where, _ = worst_delta(folded, session, {turning})
        print("T41[append] 产物 vs 会话（这一帧 CCD 没动） = %.9g @%s" % (delta, where))
        self.assertLessEqual(delta, max(1e-6, FLOOR_LINE),
                             "付与子链节的写回没把 append 算进去：产物与会话差 %.9g @%s" % (delta, where))


class FreezeAppendChildTest(MmdmTestCase):
    """★ 反证②「冻结付与子（给 D 骨写补偿键）」⇒ **只在编辑帧上**红 ★

    「冻结」= 给链节的付与子写一条**补偿键**，让它在重放时**不跟着父骨转**（世界姿态停在**未编辑**
    控制组的那个）。做法**不改被测实现**：把产物当动作，用 motion_set_key 把补偿键写进去 —— 产物里
    模型自带 IK 整段是 off ⇒ 票 37 那条拒绝（不给 IK 链节的付与子打旋转键）在这里不挡路。

    公式（求值器 skeleton_evaluator.cpp 的 recompute_local + apply_append，付与率 1、只转不移动）：
        局部 = ik * (anim * base) * append，付与子的 append = 付与親的**局部**旋转
        ⇒ anim_new = local_control * conj(append_edited) * append_control * conj(local_control) * anim_old
    三项都从**别人交出来的东西**量：local_/append_ = 会话 dump 的世界矩阵，anim_old = 动作自己的键。
    """

    def test_freezing_the_append_children_reads_red_on_the_edited_frame_only(self):
        case = self.cases["leg"]
        self.assertIsNotNone(case["edited_product"],
                             "腿链的编辑组没有产物（rc=%d）⇒ 这条反证没有对象，先把产物修出来"
                             % case["edited_proc"].returncode)
        asset = case["asset"]
        numbers = case["numbers"]
        bones = bones_of(asset)
        links = {index_of(bones, name) for name in asset.chain}
        parent_of = {bone["index"]: bone["parent"] for bone in bones}
        roots = [bone["index"] for bone in bones
                 if (bone.get("append") or {}).get("parent", -1) in links
                 and ((bone["append"].get("orientation") or bone["append"].get("translation")))
                 and not bone["append"].get("external")]
        self.assertTrue(roots, "腿链的付与子找不到 ⇒ 这条反证没有对象")
        names = [bones[index]["name"] for index in roots]
        print("T41[freeze] 链节的付与子 = %s" % names)
        tracks = vmd_bone_tracks(case["edited"])

        def rotation(rows, frame, index):
            return quat_from_matrix(rows[(frame, index)][1])

        def compensation(index, local_source, append_source, append_replay):
            parent = parent_of[index]
            append_parent = bones[index]["append"]["parent"]
            local = qmul(qconj(rotation(local_source, EDIT_FRAME, parent)),
                         rotation(local_source, EDIT_FRAME, index))
            append_hold = qmul(qconj(rotation(append_source, EDIT_FRAME, parent_of[append_parent])),
                               rotation(append_source, EDIT_FRAME, append_parent))
            append_now = qmul(qconj(rotation(append_replay, EDIT_FRAME, parent_of[append_parent])),
                              rotation(append_replay, EDIT_FRAME, append_parent))
            anim_old = sampled_key(tracks, bones[index]["name"], EDIT_FRAME)[2]
            return qnorm(qmul(qmul(qmul(local, qconj(append_now)),
                               qmul(append_hold, qconj(local))), anim_old)), local, append_hold, append_now

        def inject(tag, product, append_replay):
            """把补偿键写进**某一跑**的产物，返回 (冻结后的产物路径, 补偿值)。"""
            keys = [compensation(index, case["session_control"], case["session_control"], append_replay)[0]
                    for index in roots]
            output = product
            for index, anim_new in zip(roots, keys):
                nxt = tmp_path("t41-freeze-%s-%d.vmd" % (tag, index))

                proc = run_mmdm("t41-freeze-%s-%d" % (tag, index), "motion_set_key", "--model", asset.model,
                                "--motion", output, "--output", nxt, "--bone", bones[index]["name"],
                                "--frame", str(EDIT_FRAME),
                                "--rotation", "%.9g,%.9g,%.9g,%.9g" % anim_new)
                self.assertEqual(proc.returncode, 0,
                                 "给 %s 写补偿键被拒了：%s%s" % (bones[index]["name"], proc.stdout, proc.stderr))
                output = nxt
            return output, keys

        # 编辑帧：重放侧的 append 取**编辑会话**里的（链节会被折成编辑后的姿态）⇒ 付与子真的被冻住
        edited_frozen, edited_keys = inject("edited", case["edited_product"], case["session_edited"])
        # 未编辑控制组：重放侧的 append == 控制组的 append ⇒ 补偿退化成**恒等**（父骨没转）
        control_frozen, control_keys = inject("control", case["control_product"], case["session_control"])
        edited_rows = dump_world(asset.model, edited_frozen, EDIT_FRAME, EDIT_FRAME, "t41-freeze-edited")
        control_rows = dump_world(asset.model, control_frozen, EDIT_FRAME, EDIT_FRAME, "t41-freeze-control")
        session_control = case["session_control"]
        session_edited = case["session_edited"]
        closure = case["closure"]
        edited_vs_session, where_edited = worst_delta_of_bones(edited_rows, session_edited, EDIT_FRAME, closure)
        edited_vs_control, _ = worst_delta_of_bones(edited_rows, session_control, EDIT_FRAME, closure)
        control_vs_session, where_control = worst_delta_of_bones(control_rows, session_control, EDIT_FRAME, closure)
        print("T41[freeze] 冻结后的**编辑**产物：vs 编辑会话 = %.9g @%s；vs 未编辑控制组 = %.9g"
              % (edited_vs_session, where_edited, edited_vs_control))
        print("T41[freeze] 冻结后的**未编辑控制组**产物：vs 未编辑会话 = %.9g @%s（应当一点没动）"
              % (control_vs_session, where_control))
        # (1) 反证真的改变了被测行为：编辑帧上付与子被冻住了 ⇒ 它与用户看见的会话差得很大
        self.assertGreater(edited_vs_session, 0.1,
                           "冻结没能让付与子停下来（差 %.9g）⇒ 这条反证是空的" % edited_vs_session)
        self.assertGreater(edited_vs_session, numbers["bound"],
                           "冻结后的产物与编辑会话只差 %.9g（bound=%.9g）⇒ 判据②抓不住"
                           % (edited_vs_session, numbers["bound"]))
        # 而且它确实停在**未编辑**那个姿态上（不是随便乱动）
        self.assertLessEqual(edited_vs_control, max(numbers["bound"], 1e-5),
                             "冻结后的付与子没有停在未编辑姿态上：差 %.9g" % edited_vs_control)
        # (2) 未编辑控制组上同一条注入**一点没变** ⇒ 这条红只属于编辑帧（「别放错地方」）
        self.assertLessEqual(control_vs_session, numbers["bound"],
                             "未编辑控制组上这条注入也红了（%.9g）⇒ 判据放错了地方" % control_vs_session)

if __name__ == "__main__":
    unittest.main(verbosity=2)