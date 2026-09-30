#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 08（FK→IK 快照与惰性接管）的 CLI 缝测试 —— 本阶段的核心票。

唯一的测试缝是 CLI：全部断言都通过 subprocess 跑 mmdm 的 fk_to_ik / ik_takeover / collapse /
internal_ik / dump_bones，只看退出码与 stdout / JSON，外加**独立**解析 VMD 的字节（本文件自己按
io/vmd_file.h 的字节布局读，不看被测程序的自我声明）。

票面的六条验收各自对应一个类：
  * ConversionIsConstraintOnlyTest   转换只建立约束、一个字节的 FK 值都不改写（含「删除约束图不影响交付物」）
  * RoundTripByteIdentityTest        转换 → 立刻塌陷 → 与输入 VMD 逐字节相同（ADR-0011 的验收；两份输入）
  * TakeoverBoundaryTest             只动一帧的 IK 目标 ⇒ 恰好该帧（或该帧段）变化，其余帧逐字节不变
  * TwistAmbiguityTest               髋绕「髋→末端」轴后旋 35 度（末端位置差 < 1e-7）⇒ 转换逐位保留，
                                     接管之后仍以那个姿态为初值（有初值 / 清空初值两组数字）
  * DirtyMarkIsLoadBearingTest       把所有帧标成已接管 ⇒ 「逐字节相同」那条断言**必须红**
  * CollapseGuardsTest               会失败的路径：源文件不可复现、约束图串模型、未知键、坏参数
  * ClearedInitialIsChainScopedTest   tech lead 复核的修复：--initial cleared **只清空这条链**（链外的骨保持
                                     源姿态、快照目标点也取源姿态），于是模型自带 IK 那根骨不再被点名
  * RefusalLeavesNoProductTest        自检拒绝的运行**在盘上一份产物都不留**（连 .partial 都不留）；
                                     成功时才把 <output>.partial 改名成 --output

样机：assets/fixtures/single-leg-ik.pmx（腿链 hip(1)→knee(2)→ankle(3)，链长恰好 0.67，
模型自带 IK 骨 左足ＩＫ(5) 的 effector 就是 ankle）与 assets/fixtures/append-chain.pmx（付与链，
没有自带 IK）。样机的 sha256 被 provenance 钉着，本文件**只读**它们。

票 10（整段折叠）改写了本文件里四处判据，理由写在各自的 docstring 里：
  * TakeoverBoundaryTest 的稀疏那条：判据从「**键记录**只有帧 12 变」升级成「**姿势**只有帧 12 变」
    —— 键层面现在整段稠密重写，而票 08 那版判据在稀疏动作上恰好**掩盖**了 0.564 单位 / 94.67 度的整段漂移；
  * DirtyMarkIsLoadBearingTest 的单帧绿控：同上（姿势层面）；
  * ModelOwnIkTest 的两条：模型自带 IK 的让位从「只让接管帧」扩到**整段**（票 08 的 Q2/Q5 把这一条
    明确移交给票 10），另一条改用「源动作整段关着」的样机 —— 那时 IK 段才真的一个字节都不动。

反证（红 → 还原 → 绿）在报告里给：
  * 把 collapse 的初值机制**整副骨架**换成「清空状态」⇒ ClearedInitialIsChainScopedTest 必须红
    （selfcheck 点名的会是链外的 左足ＩＫ）；
  * 把快照目标点改成从**初值**取 ⇒ test_the_snapshot_goal_comes_from_the_source_pose 必须红
    （末端落到静置那个点上去）；
  * 把「未接管的帧逐字节沿用源动作」换成「一律自己重新编码」⇒ RoundTripByteIdentityTest 必须红；
  * 直接把产物写进 --output（不走 .partial + 改名）⇒ RefusalLeavesNoProductTest 必须红。
"""
import json
import math
import os
import re
import shutil
import struct
import subprocess
import unittest
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402 —— 唯一的 sha256 实现（只算字节；见 ADR-0016）

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
BUILD = os.path.join(ROOT, "build")
TMP = os.path.join(BUILD, "test-tmp", "fk-to-ik")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")

LEG_MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")
LEG_MOTION = os.path.join(FIXTURES, "single-leg-ik.vmd")
APPEND_MODEL = os.path.join(FIXTURES, "append-chain.pmx")
APPEND_MOTION = os.path.join(FIXTURES, "append-chain.vmd")
TOGGLE_OFF_MOTION = os.path.join(FIXTURES, "ik-toggle-off-nocam.vmd")   # 模型自带 IK 整段关着

# single-leg-ik.pmx 的骨下标与名字（inspect 的输出；test_30_internal_ik.py 用同一批常量）。
HIP, KNEE, ANKLE, TOE, IK_BONE = 1, 2, 3, 4, 5
HIP_NAME, KNEE_NAME, ANKLE_NAME, IK_NAME = "左足", "左ひざ", "左足首", "左足ＩＫ"
LEG_CHAIN, LEG_END = "hip,knee", "ankle"
# append-chain.pmx 的付与链：親(1) → 回転付与子(2) → 移動付与子(3) → abcd日本語ですテスト(4)。
APPEND_CHAIN, APPEND_END = "parent,rotate_child,move_child", "long_name"

# 目标点：髋在 (0.5,0.75,0)，所以到它的距离是 0.4243 < 链长 0.67（可达），且方向偏离链轴（非共线）。
GOAL_MOVED = "0.8,0.45,0"
# 模型自带 IK 的开关：single-leg-ik.vmd 是 帧 0 关、15 开、30 关（见下面 parse 出来的 ik_keys）。
IK_OFF_FRAME, IK_ON_FRAME = 12, 20
TWIST_DEGREES = 35.0

RESIDUAL_RE = re.compile(r"collapse\.solve: frame=(-?\d+) constraint=(\S+) outcome=(\w+) residual=(\S+) "
                         r"iterations=(\d+) moved=(\w+) zero_displacement=(\w+)")
SELFCHECK_RE = re.compile(r"collapse\.selfcheck: frames=(\d+) samples=(\d+) max_position_error=(\S+) "
                          r"max_rotation_error=(\S+)")
DIFF_RE = re.compile(r"collapse\.diff: added=(\d+) changed=(\d+) removed=(\d+) frames=\[([^\]]*)\]")


def ensure_tmp():
    os.makedirs(TMP, exist_ok=True)


def tmp_path(name):
    ensure_tmp()
    return os.path.join(TMP, name)


def run_mmdm(*argv, timeout=600):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT)


sha256_file = hashing.sha256_file   # 唯一实现在 tools/hashing.py（只算字节；ADR-0016）


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def convert(model, motion, chain, end, bindings, *extra):
    return run_mmdm("fk_to_ik", "--model", model, "--motion", motion, "--chain", chain, "--end", end,
                    "--bindings", bindings, *extra)


def take_over(model, bindings, *argv):
    return run_mmdm("ik_takeover", "--model", model, "--bindings", bindings, *argv)


def collapse(model, motion, output, *argv):
    return run_mmdm("collapse", "--model", model, "--motion", motion, "--output", output, *argv)


def assert_identical_bytes(case, first_path, second_path, what):
    """逐字节相同**必须**断言（本票的验收就是它）。红了要给出第一处不同的偏移与两边的大小/sha256。"""
    a = read_bytes(first_path)
    b = read_bytes(second_path)
    case.assertEqual(len(a), len(b), "%s：大小不同 %d vs %d" % (what, len(a), len(b)))
    if a != b:
        at = next(i for i in range(len(a)) if a[i] != b[i])
        case.fail("%s：字节不同（第一处偏移 %d：%02x vs %02x；大小 %d/%d；sha256 %s vs %s）"
                  % (what, at, a[at], b[at], len(a), len(b), sha256_file(first_path), sha256_file(second_path)))


# ---------------------------------------------------------------- VMD 的**独立**解析（测试自用）
#
# 布局来源：src/io/vmd_file.h / .cpp（写侧）与 src/io/vmd_reader.cpp（读侧重走原始字节的那几段）。
# 本文件用它做两件被测程序管不着的事：① 逐字节比对某个 111 字节骨键记录；② 数出「哪几帧的键不同」。

VMD_BONE_STRIDE = 111


def vmd_name(text):
    """VMD 的骨名字段是 CP932 定长 15 字节。"""
    return text.encode("cp932")[:15].ljust(15, b"\x00")


def write_vmd(path, model_name, bone_keys=(), morph_keys=(), ik_keys=(), ik_visible=1):
    """只写骨键 / 形态键 / IK 段（其余段写 0 键），够构造「源动作」与「不可复现的源动作」。

    bone_keys: (name, frame, (x,y,z), (x,y,z,w))，**按给定顺序**写进文件（本文件要用乱序键构造反证）。
    ik_keys:   (frame, [(name, enabled), ...])。
    ik_visible: 表示枠记录里那个 visible 字节（**票 25 的反证旋钮**：写 2 就造出一份内部表示装不下的
               源动作 —— 内部只有 bool，写回去只能是 0/1）。
    64 字节插值块写全 0：它与写侧的重排互为逆（全 0 曲线 ⇒ 写侧那一堆滑动副本也全是 0），
    所以这种源文件是「可复现」的。
    """
    ensure_tmp()
    out = bytearray()
    out += b"Vocaloid Motion Data 0002".ljust(30, b"\x00")
    out += model_name.encode("cp932")[:20].ljust(20, b"\x00")
    out += struct.pack("<I", len(bone_keys))
    for name, frame, position, quat in bone_keys:
        out += vmd_name(name)
        out += struct.pack("<I", frame)
        out += struct.pack("<3f", *position)
        out += struct.pack("<4f", *quat)
        out += bytes(64)
    out += struct.pack("<I", len(morph_keys))
    for name, frame, weight in morph_keys:
        out += vmd_name(name)
        out += struct.pack("<I", frame)
        out += struct.pack("<f", weight)
    for _ in range(3):   # camera / light / self shadow：都写 0 键
        out += struct.pack("<I", 0)
    out += struct.pack("<I", len(ik_keys))
    for frame, states in ik_keys:
        out += struct.pack("<IBi", frame, ik_visible, len(states))
        for name, enabled in states:
            out += vmd_name(name).ljust(20, b"\x00")
            out += struct.pack("<B", 1 if enabled else 0)
    with open(path, "wb") as handle:
        handle.write(bytes(out))
    return path


def parse_vmd(path):
    """独立解析一份 VMD：骨键（含 111 字节原记录）与其余各段。"""
    data = read_bytes(path)
    assert data[0:20] == b"Vocaloid Motion Data", "不是 VMD：%r" % data[0:20]
    offset = 50
    model_name = data[30:50].split(b"\x00")[0].decode("cp932", "replace")
    bone_count, = struct.unpack_from("<I", data, offset)
    offset += 4
    bones = []
    for _ in range(bone_count):
        raw = data[offset:offset + VMD_BONE_STRIDE]
        offset += VMD_BONE_STRIDE
        name = raw[0:15].split(b"\x00")[0].decode("cp932", "replace")
        frame, = struct.unpack_from("<I", raw, 15)
        bones.append({"name": name, "frame": frame, "raw": raw,
                      "position": struct.unpack_from("<3f", raw, 19),
                      "rotation": struct.unpack_from("<4f", raw, 31),
                      "curve": raw[47:111]})
    bone_section_end = offset
    morph_count, = struct.unpack_from("<I", data, offset)
    offset += 4
    morphs = []
    for _ in range(morph_count):
        name = data[offset:offset + 15].split(b"\x00")[0].decode("cp932", "replace")
        frame, = struct.unpack_from("<I", data, offset + 15)
        weight, = struct.unpack_from("<f", data, offset + 19)
        morphs.append({"name": name, "frame": frame, "weight": weight,
                       "raw": data[offset:offset + 23]})
        offset += 23
    camera_count, = struct.unpack_from("<I", data, offset)
    offset += 4
    cameras = []
    for _ in range(camera_count):
        cameras.append(data[offset:offset + 61])
        offset += 61
    light_count, = struct.unpack_from("<I", data, offset)
    offset += 4 + light_count * 28
    self_shadow_count, = struct.unpack_from("<I", data, offset)
    offset += 4 + self_shadow_count * 6
    ik_count, = struct.unpack_from("<I", data, offset)
    offset += 4
    iks = []
    for _ in range(ik_count):
        frame, visible, states = struct.unpack_from("<IBi", data, offset)
        offset += 9
        entries = {}
        for _ in range(states):
            name = data[offset:offset + 20].split(b"\x00")[0].decode("cp932", "replace")
            enabled = data[offset + 20]
            offset += 21
            entries[name] = enabled
        iks.append({"frame": frame, "visible": visible, "entries": entries})
    return {
        "size": len(data),
        "model_name": model_name,
        "bones": bones,
        "morphs": morphs,
        "cameras": cameras,
        "light_count": light_count,
        "self_shadow_count": self_shadow_count,
        "iks": iks,
        "bone_section_end": bone_section_end,
        "tail": data[bone_section_end:],
        "trailing": len(data) - offset,
    }


def bone_key_diff(first, second):
    """两份 VMD 的骨键差异：按 (骨名, 帧号) 配对，返回 (变化的帧号列表, 明细列表)。"""
    old = {(k["name"], k["frame"]): k for k in parse_vmd(first)["bones"]}
    new = {(k["name"], k["frame"]): k for k in parse_vmd(second)["bones"]}
    details = []
    for key in sorted(set(old) | set(new), key=lambda item: (item[1], item[0])):
        if key not in old:
            details.append((key[0], key[1], "added"))
        elif key not in new:
            details.append((key[0], key[1], "removed"))
        elif old[key]["raw"] != new[key]["raw"]:
            details.append((key[0], key[1], "changed"))
    frames = sorted({frame for _, frame, _ in details})
    return frames, details


def dump_world_matrices(model, motion, tag, start, end):
    ensure_tmp()
    out = tmp_path(tag + ".jsonl")
    proc = run_mmdm("dump_bones", "--model", model, "--motion", motion, "--start", str(start), "--end", str(end),
                    "--output", out, "--format", "json")
    if proc.returncode != 0:
        raise AssertionError("dump_bones failed: %s%s" % (proc.stdout, proc.stderr))
    rows = {}
    with open(out, encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            rows.setdefault(row["frame"], {})[row["idx"]] = row["m"]
    return rows


def quat_from_matrix(m):
    """行主序 4x4 的左上 3x3 → 四元数 (x, y, z, w)（与 eval/math.cpp 同一套分支）。"""
    trace = m[0] + m[5] + m[10]
    if trace > 0.0:
        s = math.sqrt(trace + 1.0) * 2.0
        return ((m[9] - m[6]) / s, (m[2] - m[8]) / s, (m[4] - m[1]) / s, 0.25 * s)
    if m[0] > m[5] and m[0] > m[10]:
        s = math.sqrt(1.0 + m[0] - m[5] - m[10]) * 2.0
        return (0.25 * s, (m[1] + m[4]) / s, (m[2] + m[8]) / s, (m[9] - m[6]) / s)
    if m[5] > m[10]:
        s = math.sqrt(1.0 + m[5] - m[0] - m[10]) * 2.0
        return ((m[1] + m[4]) / s, 0.25 * s, (m[6] + m[9]) / s, (m[2] - m[8]) / s)
    s = math.sqrt(1.0 + m[10] - m[0] - m[5]) * 2.0
    return ((m[2] + m[8]) / s, (m[6] + m[9]) / s, 0.25 * s, (m[4] - m[1]) / s)


def quat_angle_degrees(a, b):
    """两个四元数之间的测地角（度）；四元数双覆盖取 |dot|。"""
    dot = abs(sum(a[i] * b[i] for i in range(4)))
    return math.degrees(2.0 * math.acos(max(-1.0, min(1.0, dot))))


def distance(a, b):
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))


def stable_rotation_degrees(a, b):
    """稳定的测地角（度）：atan2(|sin|, cos) 再乘 2。**不用** quat_angle_degrees 的 2*acos(|dot|)：
    dot 在 1 附近时 float32 的 1e-7 噪声会被 acos 放大成 ~0.05 度的假差异（票 10 的整段折叠会出现
    这种量级的末位差，用它就会把「没变」误判成「变了」）。两张表在 94.67 度那一侧互相验证过。"""
    na = math.sqrt(sum(v * v for v in a))
    nb = math.sqrt(sum(v * v for v in b))
    a = tuple(v / na for v in a)
    b = tuple(v / nb for v in b)
    dot = min(1.0, abs(sum(a[i] * b[i] for i in range(4))))
    sin_q = math.sqrt(max(0.0, 1.0 - dot * dot))
    return math.degrees(2.0 * math.atan2(sin_q, dot))


def pose_over_tolerance(before, after, position=1e-4, degrees=0.01):
    """同一帧的两份 {骨下标: 世界矩阵}：姿势是否**超出容差**（不是逐位不同）。"""
    if set(before) != set(after):
        return True
    for index in before:
        if distance(world_position(before[index]), world_position(after[index])) > position:
            return True
        if stable_rotation_degrees(quat_from_matrix(before[index]), quat_from_matrix(after[index])) > degrees:
            return True
    return False


def world_position(matrix):
    return (matrix[3], matrix[7], matrix[11])


def rest_positions():
    """静置姿态的逐骨世界位置：由 internal_ik 的 --initial rest 交出来（**不**自己算几何）。

    返回 {骨下标: (x,y,z)}；顺带把链长（髋→足首）与轴一起算出来，供 35 度扭转用。
    """
    out = tmp_path("rest-pose.json")
    proc = run_mmdm("internal_ik", "--model", LEG_MODEL, "--chain", LEG_CHAIN, "--end", LEG_END,
                    "--goal_bone", LEG_END, "--initial", "rest", "--output", out)
    if proc.returncode != 0:
        raise AssertionError("internal_ik failed: %s%s" % (proc.stdout, proc.stderr))
    with open(out, encoding="utf-8") as handle:
        data = json.load(handle)
    names = {bone["index"]: bone["name"] for bone in data["result"]["bones"]}
    assert names[HIP] == HIP_NAME and names[KNEE] == KNEE_NAME and names[ANKLE] == ANKLE_NAME, names
    return {bone["index"]: tuple(bone["initial"]["position"]) for bone in data["result"]["bones"]}


def twist_quaternion(rest):
    """绕「髋→末端」轴后旋 35 度的四元数（轴由静置姿态算出来，不是拍脑袋写的常量）。"""
    axis = [rest[ANKLE][i] - rest[HIP][i] for i in range(3)]
    length = math.sqrt(sum(value * value for value in axis))
    axis = [value / length for value in axis]
    half = math.radians(TWIST_DEGREES) / 2.0
    return (axis[0] * math.sin(half), axis[1] * math.sin(half), axis[2] * math.sin(half), math.cos(half))


def twisted_leg_motion(path, rest, frames=(0, 30)):
    """造一份 FK 动作：髋绕「髋→末端」轴后旋 35 度（末端位置不变）。

    模型自带 IK 在帧 0 关掉（不然求值器会先按 MMD 的语义把腿解一遍，扭转就没了）。

    **只给髋写键**（膝、足首都靠层级继承）：写侧是按轨道分组写的，所以源文件里同一个骨的键**不能**被
    别的骨的键隔开（票 23 让读侧保住了文件里的轨道顺序，但「按轨道分组」这条内部表示依然拼不回**交错**
    的文件）。本算子的基线检查会（正确地）拒绝那种文件，测试构造要避开它。
    膝保持单位旋转不影响这条反证：腿是直的，扭转轴就是「髋→末端」，所以膝/末端的位置本来就不动
    （spec 的 Further Notes 里 0.083 的脚尖位移来自**不在轴上**的那根骨）。"""
    quat = twist_quaternion(rest)
    keys = []
    for frame in frames:
        keys.append((HIP_NAME, frame, (0.0, 0.0, 0.0), quat))
    return write_vmd(path, "左脚ＩＫ", bone_keys=keys, ik_keys=[(0, [(IK_NAME, False)])])


def folded_leg_motion(path, degrees=40.0, frames=(0, 30)):
    """造一份「膝绕世界 X 轴折 degrees 度」的 FK 动作（末端被甩离链轴，而且落在可达域**内**）。

    为什么需要它：--initial cleared 只该变**初值**，快照目标点仍取该帧**源姿态**里末端的世界位置。
    腿是直的（末端在链轴上）时「源姿态的末端」与「静置的末端」是同一个点，判据没有分辨力；折膝之后
    两点相距 0.23（用例先量这个距离并断言它够大）。
    为什么折**膝**而不是转**髋**：绕髋旋转是刚体转动 ⇒ 末端恰好落在链长处（实测 root_to_goal 与
    chain_length 只差 6e-8），解算器在够不着的边缘会 stalled（实测 residual 0.0072）—— 那样测的是
    「边缘上的停滞」，不是本用例要测的东西。折膝把目标点放进可达域内部。
    模型自带 IK 在帧 0 关掉（不然求值器会先按 MMD 的语义把腿解一遍）。
    """
    half = math.radians(degrees) / 2.0
    quat = (math.sin(half), 0.0, 0.0, math.cos(half))
    keys = [(KNEE_NAME, frame, (0.0, 0.0, 0.0), quat) for frame in frames]
    return write_vmd(path, "左脚ＩＫ", bone_keys=keys, ik_keys=[(0, [(IK_NAME, False)])])


def dense_leg_motion(path, frames=range(0, 31)):
    """造一份**逐帧都有键**的 FK 动作（髋与膝各 31 个键，姿态=静置）。

    为什么需要它：「只动一帧 ⇒ 恰好那一帧变」在**稀疏**动作上只能保证「键逐字节相同」，
    姿势会在整段上变（新键成了那条轨的第一个键，区间端点变了）。逐帧有键时两件事同时成立。
    """
    keys = []
    for frame in frames:
        keys.append((HIP_NAME, frame, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0)))
    for frame in frames:
        keys.append((KNEE_NAME, frame, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0)))
    return write_vmd(path, "左脚ＩＫ", bone_keys=keys, ik_keys=[(0, [(IK_NAME, False)])])


def solve_lines(stdout):
    return [{"frame": int(m.group(1)), "constraint": m.group(2), "outcome": m.group(3),
             "residual": float(m.group(4)), "iterations": int(m.group(5)), "moved": m.group(6) == "true",
             "zero_displacement": m.group(7) == "true"}
            for m in RESIDUAL_RE.finditer(stdout)]


def selfcheck(stdout):
    match = SELFCHECK_RE.search(stdout)
    if match is None:
        raise AssertionError("没有 collapse.selfcheck 行：%s" % stdout)
    return {"frames": int(match.group(1)), "samples": int(match.group(2)),
            "position": float(match.group(3)), "rotation": float(match.group(4))}


def tool_diff(stdout):
    match = DIFF_RE.search(stdout)
    if match is None:
        raise AssertionError("没有 collapse.diff 行：%s" % stdout)
    frames = [int(text) for text in match.group(4).split(",") if text != ""]
    return {"added": int(match.group(1)), "changed": int(match.group(2)), "removed": int(match.group(3)),
            "frames": frames}


def read_text(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def write_text(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
# ---------------------------------------------------------------- 转换 = 只建立约束（验收 5 的一半）

class ConversionIsConstraintOnlyTest(unittest.TestCase):
    """转换只建立约束、一个字节的 FK 值都不改写；约束图是**本工具自己的**工程内文件。"""

    def setUp(self):
        self.graph = tmp_path("convert.ikgraph")

    def test_conversion_writes_only_the_constraint_graph_and_leaves_the_motion_bytes_alone(self):
        before = sha256_file(LEG_MOTION)
        proc = convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, self.graph,
                       "--limits", "knee=-180,0,0,-0.5,0,0")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("fk_to_ik.takeover: frames=0", proc.stdout)
        after = sha256_file(LEG_MOTION)
        print("CONVERT motion sha256 %s -> %s (unchanged=%s)" % (before, after, before == after))
        self.assertEqual(before, after, "转换改写了动作文件的字节：它只允许写约束图")
        text = read_text(self.graph)
        raw = read_bytes(self.graph)
        print("GRAPH %d bytes %d lines, head=%r" % (len(raw), text.count("\n"), text.splitlines()[0]))
        self.assertTrue(text.startswith("mmdm.ik.constraint-graph/1\n"))
        self.assertIn("takeover.count=0\n", text)
        self.assertIn("constraint.0.link.1.lower.degrees=-180,0,0\n", text)
        # 它**只有本算子认识**：既不是 VMD 也不是 PMX（导出面零开销的载体，ADR-0010）
        self.assertNotIn(b"Vocaloid Motion Data", raw)
        self.assertFalse(raw.startswith(b"Pmx "), raw[:4])
        # 转换是确定的：同一份输入两次转换，约束图逐字节相同
        again = tmp_path("convert-again.ikgraph")
        second = convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, again, "--limits", "knee=-180,0,0,-0.5,0,0")
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        assert_identical_bytes(self, self.graph, again, "同一份输入的两次转换")

    def test_deleting_the_constraint_graph_does_not_change_the_deliverable(self):
        """删掉约束图不影响交付物：三份产物（带图 / 不带图 / 删图之后）都与输入逐字节相同。"""
        with_graph = tmp_path("delete-with-graph.vmd")
        without_graph = tmp_path("delete-without-graph.vmd")
        after_delete = tmp_path("delete-after.vmd")
        self.assertEqual(convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, self.graph).returncode, 0)
        first = collapse(LEG_MODEL, LEG_MOTION, with_graph, "--bindings", self.graph)
        second = collapse(LEG_MODEL, LEG_MOTION, without_graph)
        for proc in (first, second):
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        os.remove(self.graph)
        third = collapse(LEG_MODEL, LEG_MOTION, after_delete)
        self.assertEqual(third.returncode, 0, third.stdout + third.stderr)
        print("DELETE-GRAPH sizes=%s" % [os.path.getsize(p) for p in (LEG_MOTION, with_graph, without_graph,
                                                                     after_delete)])
        assert_identical_bytes(self, LEG_MOTION, with_graph, "带约束图塌陷 vs 输入")
        assert_identical_bytes(self, LEG_MOTION, without_graph, "不带约束图塌陷 vs 输入")
        assert_identical_bytes(self, LEG_MOTION, after_delete, "删掉约束图之后塌陷 vs 输入")
        # 交付物里不许出现工程内数据（约束图的文本 / 它的 magic）
        self.assertNotIn(b"mmdm.ik.constraint-graph", read_bytes(with_graph))
        self.assertNotIn(b"constraint.0.link", read_bytes(with_graph))

    def test_conversion_refuses_an_illegal_chain_and_writes_no_graph(self):
        illegal = tmp_path("illegal.ikgraph")
        if os.path.exists(illegal):
            os.remove(illegal)
        proc = convert(LEG_MODEL, LEG_MOTION, "knee,hip", LEG_END, illegal)
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("internal_ik.invalid_constraint", proc.stdout)
        self.assertFalse(os.path.exists(illegal), "跑不了的约束不许留下约束图")

    def test_conversion_refuses_a_goal_and_a_goal_bone_together(self):
        proc = convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, tmp_path("both-goals.ikgraph"),
                       "--goal", GOAL_MOVED, "--goal_bone", "ankle")
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("at most one of --goal", proc.stdout)

    def test_conversion_requires_a_bindings_path(self):
        """转换的唯一产物是约束图：没有 --bindings 就没有「转换」这回事（故意的：没有 --output 这条路）。"""
        proc = run_mmdm("fk_to_ik", "--model", LEG_MODEL, "--motion", LEG_MOTION, "--chain", LEG_CHAIN,
                        "--end", LEG_END)
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("--bindings", proc.stdout + proc.stderr)


# ---------------------------------------------------------------- 验收 2：往返逐字节恒等（ADR-0011）

class RoundTripByteIdentityTest(unittest.TestCase):
    """转换 → 立刻塌陷 → 与输入 VMD 逐字节相同。两份输入：仓库样机 + 键更稀疏的付与链。"""

    def _round_trip(self, tag, model, motion, chain, end):
        graph = tmp_path(tag + ".ikgraph")
        output = tmp_path(tag + "-collapsed.vmd")
        conversion = convert(model, motion, chain, end, graph)
        self.assertEqual(conversion.returncode, 0, conversion.stdout + conversion.stderr)
        proc = collapse(model, motion, output, "--bindings", graph)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("collapse.baseline:", proc.stdout)
        self.assertIn("identical=true", proc.stdout)
        self.assertIn("collapse.takeover: frames=0", proc.stdout)
        return output, proc

    def _assert_round_trip_identity(self, tag, model, motion, chain, end):
        output, proc = self._round_trip(tag, model, motion, chain, end)
        print("ROUNDTRIP %-14s source=%d bytes sha256=%s | collapsed=%d bytes sha256=%s"
              % (tag, os.path.getsize(motion), sha256_file(motion), os.path.getsize(output), sha256_file(output)))
        assert_identical_bytes(self, motion, output, "转换 → 立刻塌陷（%s）" % tag)

    def test_repo_fixture_single_leg_ik(self):
        self._assert_round_trip_identity("single-leg-ik", LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END)

    def test_repo_fixture_append_chain(self):
        self._assert_round_trip_identity("append-chain", APPEND_MODEL, APPEND_MOTION, APPEND_CHAIN, APPEND_END)

    def test_the_untouched_frames_are_the_sources_own_111_byte_records(self):
        """把「逐字节」落到**每一个骨键记录**上（不只看整份文件的 sha256）。"""
        dense = dense_leg_motion(tmp_path("dense-identity.vmd"))
        output, _ = self._round_trip("dense-identity", LEG_MODEL, dense, LEG_CHAIN, LEG_END)
        source_records = {(k["name"], k["frame"]): k["raw"] for k in parse_vmd(dense)["bones"]}
        output_records = {(k["name"], k["frame"]): k["raw"] for k in parse_vmd(output)["bones"]}
        self.assertEqual(len(source_records), 62)
        self.assertEqual(source_records, output_records)
        print("ROUNDTRIP %d bone records identical byte for byte (111 bytes each)" % len(source_records))


# ---------------------------------------------------------------- 验收 3：接管边界

class TakeoverBoundaryTest(unittest.TestCase):
    """只动一帧的 IK 目标 ⇒ 恰好该帧（或该帧段）的键不同，其余帧逐字节相同。"""

    @classmethod
    def setUpClass(cls):
        cls.dense = dense_leg_motion(tmp_path("dense-boundary.vmd"))

    def _takeover(self, tag, motion, *argv):
        graph = tmp_path(tag + ".ikgraph")
        output = tmp_path(tag + "-collapsed.vmd")
        self.assertEqual(convert(LEG_MODEL, motion, LEG_CHAIN, LEG_END, graph).returncode, 0)
        marked = take_over(LEG_MODEL, graph, *argv)
        self.assertEqual(marked.returncode, 0, marked.stdout + marked.stderr)
        proc = collapse(LEG_MODEL, motion, output, "--bindings", graph)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        print("TAKEOVER %s mark=%s" % (tag, marked.stdout.strip().splitlines()[-1]))
        return output, proc

    def test_dense_motion_only_that_frames_keys_change(self):
        """逐帧有键的动作：帧 12 的两个键被改写，其余 60 个键（连同 64 字节插值块）逐字节相同。"""
        output, proc = self._takeover("dense-mark12", self.dense, "--frame", "12", "--goal", GOAL_MOVED)
        frames, details = bone_key_diff(self.dense, output)
        print("BOUNDARY dense changed frames=%s details=%s" % (frames, details))
        print("BOUNDARY tool said %s" % tool_diff(proc.stdout))
        self.assertEqual(frames, [12], "只有帧 12 的键可以不同")
        self.assertEqual(sorted(d[0] for d in details), sorted([HIP_NAME, KNEE_NAME]))
        self.assertEqual({d[2] for d in details}, {"changed"})
        # 文件大小不变（没有插入/删除键），骨段之外的字节逐字节相同
        source, collapsed = parse_vmd(self.dense), parse_vmd(output)
        self.assertEqual(source["size"], collapsed["size"])
        self.assertEqual(source["tail"], collapsed["tail"], "骨段之后的字节不许变")
        untouched = {(k["name"], k["frame"]): k["raw"] for k in source["bones"] if k["frame"] != 12}
        after = {(k["name"], k["frame"]): k["raw"] for k in collapsed["bones"] if k["frame"] != 12}
        self.assertEqual(untouched, after)
        print("BOUNDARY %d untouched records byte identical; %d changed records at frame 12"
              % (len(untouched), len(details)))
        self.assertEqual(tool_diff(proc.stdout)["frames"], [12])
        self.assertEqual(tool_diff(proc.stdout)["changed"], 2)
        self.assertEqual(tool_diff(proc.stdout)["added"], 0)

    def test_dense_motion_only_that_frames_pose_changes(self):
        """逐帧有键时连**姿势**都只有那一帧变（这才是「其余帧逐位不变」的完整形态）。"""
        output, proc = self._takeover("dense-pose12", self.dense, "--frame", "12", "--goal", GOAL_MOVED)
        source_world = dump_world_matrices(LEG_MODEL, self.dense, "dense-pose-src", 0, 30)
        output_world = dump_world_matrices(LEG_MODEL, output, "dense-pose-out", 0, 30)
        changed = sorted(frame for frame in source_world if source_world[frame] != output_world[frame])
        print("BOUNDARY dense pose changed frames=%s (of %d)" % (changed, len(source_world)))
        self.assertEqual(changed, [12])
        # 帧 11 与帧 13 的每一根骨的世界矩阵**逐位**相同（打印一根作为证据）
        for frame in (0, 11, 13, 30):
            self.assertEqual(source_world[frame], output_world[frame], "帧 %d 的姿势必须逐位相同" % frame)
        print("BOUNDARY frame 11 hip matrix identical: %s" % (source_world[11][HIP] == output_world[11][HIP]))
        # 帧 12 上目标真的被够到了（残差是判定量），而且变了的那几帧不是我们接管的那一帧
        solves = solve_lines(proc.stdout)
        self.assertEqual([entry["frame"] for entry in solves], [12])
        self.assertLess(solves[0]["residual"], 1e-4)
        self.assertTrue(solves[0]["moved"])
        self.assertLess(selfcheck(proc.stdout)["position"], 1e-4)

    def test_sparse_repo_fixture_changes_only_that_frames_pose_and_reports_the_segment(self):
        """稀疏动作（链上本来一个键都没有）—— **票 10 改写了这条判据**：

        票 08 的版本断言「**键记录**只有帧 12 变」，并把姿势的漂移如实登记成「整段都被新键牵着走」
        （实测 0.564432408 MMD 单位 / 94.6731237 度）。票 10 把那条实测当缺陷修掉：链节骨在整段上被
        稠密重写（模型自带 IK 的贡献折进动画旋转），于是

          * 键层面：那两条轨上每一帧都有键了（不再是「只有帧 12」）；
          * **姿势层面（承重的那条）**：只有帧 12 变，其余帧逐帧等于源动作。

        判据从「键记录」升级到「姿势」不是放宽：姿势才是用户看到的东西，而键记录层面的「只有一帧变」
        在稀疏动作上**恰好掩盖**了整段的姿势漂移。键层面的新判据（整段稠密 + 链外的骨一个字节不动）
        与姿势层面的判据一起钉住同一件事。
        """
        output, proc = self._takeover("sparse-mark12", LEG_MOTION, "--frame", "12", "--goal", GOAL_MOVED)
        source, collapsed = parse_vmd(LEG_MOTION), parse_vmd(output)
        frames, details = bone_key_diff(LEG_MOTION, output)
        print("BOUNDARY sparse key-level: %d changed/added record(s) over frames %s..%s (the fold re-keys the two "
              "link tracks densely)" % (len(details), frames[0], frames[-1]))
        self.assertEqual(frames, list(range(0, 31)), "票 10 的稠密折叠：链节骨整段都有键")
        self.assertEqual(sorted({d[0] for d in details}), sorted([HIP_NAME, KNEE_NAME]),
                         "只有链节骨的那两条轨被重写")
        # 链外的骨（模型自带 IK 骨、根骨）一个字节都不许动
        untouched = {(k["name"], k["frame"]): k["raw"] for k in source["bones"]}
        untouched_count = 0
        for record in collapsed["bones"]:
            key = (record["name"], record["frame"])
            if key in untouched and record["name"] not in (HIP_NAME, KNEE_NAME):
                self.assertEqual(record["raw"], untouched[key], "%s 的原记录被改了" % (key,))
                untouched_count += 1
        print("BOUNDARY sparse: %d record(s) of the untouched bones are byte identical" % untouched_count)
        # 姿势层面：**只有帧 12** 变（其余帧逐帧等于源动作 —— 「没被碰过的帧逐位不变」的完整形态）
        source_world = dump_world_matrices(LEG_MODEL, LEG_MOTION, "sparse-pose-src", 0, 30)
        output_world = dump_world_matrices(LEG_MODEL, output, "sparse-pose-out", 0, 30)
        bit_different = sorted(frame for frame in source_world if source_world[frame] != output_world[frame])
        moved = sorted(frame for frame in source_world
                       if pose_over_tolerance(source_world[frame], output_world[frame]))
        print("BOUNDARY sparse pose: frames over tolerance=%s (frames with any bit difference=%s)"
              % (moved, bit_different))
        self.assertEqual(moved, [12], "只有被接管的那一帧的姿势可以超出容差")
        # 根骨逐位不动（它在链节的子树之外）
        self.assertEqual(source_world[0][0], output_world[0][0])


# ---------------------------------------------------------------- 验收 4：扭转歧义反证

class TwistAmbiguityTest(unittest.TestCase):
    """髋绕「髋→末端」轴后旋 35 度：末端位置不变（差 < 1e-7），姿态差 35 度。

    * 转换 → 塌陷：**逐位保留**（与输入逐字节相同，且 35 度还在）；
    * 接管那一帧：解算仍以**那个姿态**为初值（有初值 / 清空初值两组数字打出来）；
    * 反证：把初值机制换成「清空状态」⇒ 下面 test_twist_is_the_initial_value_of_the_solve 必须红
      （报告里有先红 → 还原 → 绿三份输出）。
    """

    @classmethod
    def setUpClass(cls):
        cls.rest = rest_positions()
        cls.baseline = write_vmd(tmp_path("baseline-leg.vmd"), "左脚ＩＫ",
                                 bone_keys=[(HIP_NAME, 0, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0)),
                                            (HIP_NAME, 30, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0))],
                                 ik_keys=[(0, [(IK_NAME, False)])])
        cls.twist = twisted_leg_motion(tmp_path("twist-leg.vmd"), cls.rest)
        cls.quat = twist_quaternion(cls.rest)

    def test_the_twisted_pose_keeps_the_end_position_and_rolls_the_hip_35_degrees(self):
        base = dump_world_matrices(LEG_MODEL, self.baseline, "twist-base", 0, 30)
        twisted = dump_world_matrices(LEG_MODEL, self.twist, "twist-pose", 0, 30)
        worst = 0.0
        for frame in base:
            worst = max(worst, distance(world_position(base[frame][ANKLE]), world_position(twisted[frame][ANKLE])))
        hip_roll = quat_angle_degrees(quat_from_matrix(base[0][HIP]), quat_from_matrix(twisted[0][HIP]))
        print("TWIST end position max delta=%.9g (acceptance: < 1e-7) hip roll=%.6f deg (acceptance: ~35)"
              % (worst, hip_roll))
        self.assertLess(worst, 1e-7)
        self.assertAlmostEqual(hip_roll, TWIST_DEGREES, places=3)
        # 扭转不是「什么都没变」：不在轴上的骨（脚尖）位置会动，膝的**朝向**也跟着转了 35 度
        # （膝/末端在轴上，所以它们的位置本来就不动 —— 这正是「末端位置相同」的来源）。
        toe_delta = max(distance(world_position(base[f][TOE]), world_position(twisted[f][TOE])) for f in base)
        knee_roll = quat_angle_degrees(quat_from_matrix(base[0][KNEE]), quat_from_matrix(twisted[0][KNEE]))
        knee_position = max(distance(world_position(base[f][KNEE]), world_position(twisted[f][KNEE])) for f in base)
        print("TWIST toe position delta=%.6f (spec 的 Further Notes: 0.083) | knee roll=%.6f deg | "
              "knee position delta=%.9g (膝在轴上，本来就不动)" % (toe_delta, knee_roll, knee_position))
        self.assertGreater(toe_delta, 0.05)
        self.assertAlmostEqual(knee_roll, TWIST_DEGREES, places=3)
        self.assertLess(knee_position, 1e-7)

    def test_conversion_and_collapse_keep_the_twist_bit_for_bit(self):
        graph = tmp_path("twist.ikgraph")
        output = tmp_path("twist-collapsed.vmd")
        self.assertEqual(convert(LEG_MODEL, self.twist, LEG_CHAIN, LEG_END, graph).returncode, 0)
        proc = collapse(LEG_MODEL, self.twist, output, "--bindings", graph)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        print("TWIST roundtrip sha256 %s == %s" % (sha256_file(self.twist), sha256_file(output)))
        assert_identical_bytes(self, self.twist, output, "扭转动作的转换 → 塌陷")
        # 35 度还在（键的原始字节与姿势两处都对上）
        source_record = [k for k in parse_vmd(self.twist)["bones"] if k["name"] == HIP_NAME and k["frame"] == 0][0]
        output_record = [k for k in parse_vmd(output)["bones"] if k["name"] == HIP_NAME and k["frame"] == 0][0]
        self.assertEqual(source_record["raw"], output_record["raw"])
        rolled = quat_from_matrix(dump_world_matrices(LEG_MODEL, output, "twist-out-pose", 0, 30)[0][HIP])
        print("TWIST hip roll after the round trip=%.6f deg (quat=%s)"
              % (quat_angle_degrees(rolled, (0.0, 0.0, 0.0, 1.0)), rolled))
        self.assertAlmostEqual(quat_angle_degrees(rolled, (0.0, 0.0, 0.0, 1.0)), TWIST_DEGREES, places=2)

    def test_twist_is_the_initial_value_of_the_solve(self):
        """★ 承重的一条 ★：接管帧之后，解算以**该帧的源 FK 姿态**（带 35 度扭转）为初值。

        三份产物用同一个目标点（0.8,0.45,0，可达、非共线）：
          * baseline + 接管（无扭转的基准动作）；
          * twist + 接管（有扭转的源姿态）—— 默认 --initial source；
          * twist + 接管 + --initial cleared（把初值换成清空状态的自检开关）。
        「源姿态」那一份必须**带着那 35 度**落到解上（它与 cleared 的髋部姿态差 ~35 度），
        而它与 baseline 的解**彼此相同**（同一条腿、同一个目标、同一个起始姿态）。
        把初值机制换成清空 ⇒ source 那一份退化成 cleared ⇒ 这条断言红。
        """
        goal = ("--frame", "12", "--goal", GOAL_MOVED)

        def solve_with(tag, motion, *extra):
            graph = tmp_path(tag + ".ikgraph")
            output = tmp_path(tag + "-collapsed.vmd")
            self.assertEqual(convert(LEG_MODEL, motion, LEG_CHAIN, LEG_END, graph).returncode, 0)
            marked = take_over(LEG_MODEL, graph, *goal)
            self.assertEqual(marked.returncode, 0, marked.stdout + marked.stderr)
            proc = collapse(LEG_MODEL, motion, output, "--bindings", graph, *extra)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            solves = solve_lines(proc.stdout)
            self.assertEqual(len(solves), 1, proc.stdout)
            world = dump_world_matrices(LEG_MODEL, output, tag + "-world", 12, 12)[12]
            return {"output": output, "proc": proc, "solve": solves[0], "world": world,
                    "hip": quat_from_matrix(world[HIP]), "end": world_position(world[ANKLE])}

        baseline = solve_with("initial-baseline", self.baseline)
        source = solve_with("initial-source", self.twist)
        cleared = solve_with("initial-cleared", self.twist, "--initial", "cleared")
        print("INITIAL residual: baseline=%.9g source=%.9g cleared=%.9g"
              % (baseline["solve"]["residual"], source["solve"]["residual"], cleared["solve"]["residual"]))
        print("INITIAL hip roll: source vs cleared=%.6f deg | source vs baseline=%.6f deg | cleared vs baseline=%.6f deg"
              % (quat_angle_degrees(source["hip"], cleared["hip"]),
                 quat_angle_degrees(source["hip"], baseline["hip"]),
                 quat_angle_degrees(cleared["hip"], baseline["hip"])))
        print("INITIAL end position delta: source vs cleared=%.9g | source vs baseline=%.9g"
              % (distance(source["end"], cleared["end"]), distance(source["end"], baseline["end"])))
        for entry in (baseline, source, cleared):
            self.assertEqual(entry["solve"]["outcome"], "converged")
            self.assertLess(entry["solve"]["residual"], 1e-4)
        # 位置保留：三份解都把末端解到同一个点（这就是「有损但连续」的意思）
        self.assertLess(distance(source["end"], cleared["end"]), 1e-5)
        self.assertLess(distance(source["end"], baseline["end"]), 1e-5)
        # ★ 姿态由初值决定：源姿态那一份带着 35 度，清空那一份没有 ★
        self.assertGreater(quat_angle_degrees(source["hip"], cleared["hip"]), 30.0)
        self.assertGreater(quat_angle_degrees(source["hip"], baseline["hip"]), 30.0)
        self.assertLess(quat_angle_degrees(cleared["hip"], baseline["hip"]), 1.0)

    def test_the_counter_proof_knob_documentation_is_reachable_from_help(self):
        proc = run_mmdm("collapse", "--help")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("COUNTER PROOF", proc.stdout)
        self.assertIn("--initial", proc.stdout)


# ---------------------------------------------------------------- 验收 6：脏标记是承重的

class DirtyMarkIsLoadBearingTest(unittest.TestCase):
    """把所有帧标成「已接管」再塌陷 ⇒ 验收 2 的那条断言**必须红**（说明它不是恒等地在抄）。"""

    def test_taking_over_every_frame_is_not_a_verbatim_copy(self):
        graph = tmp_path("all-frames.ikgraph")
        output = tmp_path("all-frames-collapsed.vmd")
        clean = tmp_path("all-frames-clean.vmd")
        self.assertEqual(convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, graph).returncode, 0)
        green = collapse(LEG_MODEL, LEG_MOTION, clean, "--bindings", graph)
        self.assertEqual(green.returncode, 0, green.stdout + green.stderr)
        # 对照组（绿）：一帧都没接管 ⇒ 与输入逐字节相同
        assert_identical_bytes(self, LEG_MOTION, clean, "对照组：没有接管")
        marked = take_over(LEG_MODEL, graph, "--frames", "0-30")
        self.assertEqual(marked.returncode, 0, marked.stdout + marked.stderr)
        proc = collapse(LEG_MODEL, LEG_MOTION, output, "--bindings", graph)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        frames, details = bone_key_diff(LEG_MOTION, output)
        print("ALL-FRAMES dirty: %s" % tool_diff(proc.stdout))
        print("ALL-FRAMES changed frames=%d first=%s last=%s" % (len(frames), frames[:4], frames[-4:]))
        print("ALL-FRAMES collapsed=%d bytes vs source=%d bytes"
              % (os.path.getsize(output), os.path.getsize(LEG_MOTION)))
        self.assertGreater(len(frames), 20, "全帧接管必须真的写出东西来")
        # ★ 验收 2 的那条断言在这里**必须红** ★（同一个 helper，同一个输入文件）
        with self.assertRaises(AssertionError):
            assert_identical_bytes(self, LEG_MOTION, output, "全帧接管：这条本该红")
        print("ALL-FRAMES the byte identity assertion is RED for the all-frames case (as required)")

    def test_taking_over_a_single_frame_is_the_green_control(self):
        graph = tmp_path("one-frame.ikgraph")
        output = tmp_path("one-frame-collapsed.vmd")
        self.assertEqual(convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, graph).returncode, 0)
        self.assertEqual(take_over(LEG_MODEL, graph, "--frame", "12").returncode, 0)
        proc = collapse(LEG_MODEL, LEG_MOTION, output, "--bindings", graph)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        frames, details = bone_key_diff(LEG_MOTION, output)
        print("ONE-FRAME dirty keys (ticket 10 folds the two link tracks densely over the whole motion): %s"
              % tool_diff(proc.stdout))
        self.assertEqual(frames, list(range(0, 31)), "票 10 的稠密折叠：链节骨整段都有键")
        self.assertEqual(tool_diff(proc.stdout)["frames"], list(range(0, 31)))
        # ★ 票 41 的裁决 A（tech lead，2026-09-29）改了形状：**快照帧不再解算** ★
        # 旧形态钉的是「快照接管必须产生一条 collapse.solve: 且 residual < 1e-5」—— 那正是被裁决 A 有意拿掉的
        # 那一刻（折叠的意图姿态 = 该帧**求值姿态**，接管帧与未接管帧走同一段折叠；见 ADR-0011 的补记）。
        # 这条用例真正判的东西没有变、继续由上面两条键层面断言钉住：**脏标记承重** ——
        # 接管过一帧 ⇒ 链节两轨被稠密重写（frames == 0..30）⇒ 产物不是逐字节复制（对照：一帧都没接管的绿控）。
        self.assertEqual(solve_lines(proc.stdout), [],
                         "快照帧（没有 --goal）不该跑解算器：%s" % solve_lines(proc.stdout)[:2])
        takeover_lines = [line for line in proc.stdout.splitlines() if "collapse.takeover:" in line]
        self.assertTrue(takeover_lines, "没有 collapse.takeover 行：%s" % proc.stdout[-800:])
        self.assertIn("solves=0", takeover_lines[0],
                      "快照接管的运行里 solves 不是 0：%s" % takeover_lines[0])
        # ★ 姿势层面：一次「不移动任何东西」的接管 ⇒ 逐帧姿势都不变（这是 above all-frames 那条绿控的反面）★
        source_world = dump_world_matrices(LEG_MODEL, LEG_MOTION, "one-frame-src", 0, 30)
        output_world = dump_world_matrices(LEG_MODEL, output, "one-frame-out", 0, 30)
        moved = sorted(frame for frame in source_world
                       if pose_over_tolerance(source_world[frame], output_world[frame]))
        print("ONE-FRAME pose changed frames=%s (a snapshot takeover moves nothing)" % moved)
        self.assertEqual(moved, [])


# ---------------------------------------------------------------- 模型自带 IK（我的补充，票面的边界）

class ModelOwnIkTest(unittest.TestCase):
    """模型自带 IK 与我们的约束是两条路（票 07），但消费者重放时不区分 —— 接管帧要让位给它。"""

    def test_a_taken_over_frame_that_the_models_own_ik_drives_gets_an_ik_off_key(self):
        """**票 10 改写了这条判据**：让位从「只在接管帧 off@f + f+1 还原」扩到**整段**。

        理由（票 08 的 Q2/Q5 明确把这一条移交给票 10）：只在接管帧让位的话，其余帧上消费者照旧解算
        模型自带 IK，而我们从接管帧写下去的新键会改变那些帧的**起始姿态** ⇒ 未接管帧的姿势漂
        （实测 0.564432408 MMD 单位 / 94.6731237 度，见 tests/test_10_whole_motion_fold.py 的反证）。
        票 10 的做法是：那根 IK 骨在 [0..max_frame] 上**处处 off**，模型自带 IK 的贡献在整段上折进链节的
        动画旋转。⇒ 下面断言的是「整段 off」，不是「只这一帧 off」。"""
        graph = tmp_path("pmxik-on.ikgraph")
        output = tmp_path("pmxik-on-collapsed.vmd")
        self.assertEqual(convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, graph).returncode, 0)
        self.assertEqual(take_over(LEG_MODEL, graph, "--frame", str(IK_ON_FRAME), "--goal", GOAL_MOVED).returncode, 0)
        proc = collapse(LEG_MODEL, LEG_MOTION, output, "--bindings", graph)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("collapse.pmx_ik.whole_motion:", proc.stdout)
        self.assertIn("is OFF over the whole motion", proc.stdout)
        records = {entry["frame"]: entry["entries"] for entry in parse_vmd(output)["iks"]}
        print("PMX-IK output ik frames: %s (ticket 10: off over the whole motion)" % sorted(records))
        self.assertEqual(records[0][IK_NAME], 0, "帧 0 必须 off（采样在第一个键之前取第一个键的值）")
        self.assertEqual(records[15][IK_NAME], 0, "源动作自己的 on 被改写成 off：整段让位")
        self.assertEqual(records[30][IK_NAME], 0)

        def state_at(frame):
            best = None
            for entry in parse_vmd(output)["iks"]:
                if entry["frame"] <= frame and (best is None or entry["frame"] > best["frame"]):
                    best = entry
            return 1 if best is None else best["entries"][IK_NAME]

        states = {state_at(frame) for frame in range(0, 31)}
        print("PMX-IK sampled state over 0..30: %s (the concession is an off record at frame 0 plus the source's "
              "own record frames; a recorder only writes at key frames)" % sorted(states))
        self.assertEqual(sorted(states), [0], "整段都不解算这根模型自带 IK")
        self.assertLess(selfcheck(proc.stdout)["position"], 1e-4)
        # 盘上的文件按纯 FK 重放时，目标真的被末端够到（模型自带 IK 没有把我们写下的键解掉）
        world = dump_world_matrices(LEG_MODEL, output, "pmxik-on-world", IK_ON_FRAME, IK_ON_FRAME)[IK_ON_FRAME]
        reach = distance(world_position(world[ANKLE]), tuple(float(v) for v in GOAL_MOVED.split(",")))
        print("PMX-IK replay: end position error to the goal=%.9g" % reach)
        self.assertLess(reach, 1e-4)

    def test_without_the_ik_off_key_the_consumers_replay_would_not_reach_the_goal(self):
        """反证（不写 C++ 的版本）：把同一批骨键配上**源动作**的 IK 段 ⇒ 模型自带 IK 把我们解出来的
        链再解一遍，末端就不在目标上了。这条证明「接管帧写 IK 关」是**必要**的，不是装饰。"""
        graph = tmp_path("pmxik-on-b.ikgraph")
        output = tmp_path("pmxik-on-collapsed-b.vmd")
        self.assertEqual(convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, graph).returncode, 0)
        self.assertEqual(take_over(LEG_MODEL, graph, "--frame", str(IK_ON_FRAME), "--goal", GOAL_MOVED).returncode, 0)
        self.assertEqual(collapse(LEG_MODEL, LEG_MOTION, output, "--bindings", graph).returncode, 0)
        # 重造一份：骨键照抄产物，IK 段照抄**源动作**
        source = parse_vmd(LEG_MOTION)
        keys = [(record["name"], record["frame"], record["position"], record["rotation"])
                for record in parse_vmd(output)["bones"]]
        ik_keys = [(entry["frame"], [(name, enabled != 0) for name, enabled in entry["entries"].items()])
                   for entry in source["iks"]]
        rebuilt = write_vmd(tmp_path("pmxik-rebuilt.vmd"), "左脚ＩＫ", bone_keys=keys, ik_keys=ik_keys)
        kept = dump_world_matrices(LEG_MODEL, output, "pmxik-kept", IK_ON_FRAME, IK_ON_FRAME)[IK_ON_FRAME]
        replayed = dump_world_matrices(LEG_MODEL, rebuilt, "pmxik-replayed", IK_ON_FRAME, IK_ON_FRAME)[IK_ON_FRAME]
        goal = tuple(float(v) for v in GOAL_MOVED.split(","))
        print("PMX-IK counter proof: end-to-goal with the off key=%.9g, without it=%.9g"
              % (distance(world_position(kept[ANKLE]), goal), distance(world_position(replayed[ANKLE]), goal)))
        self.assertLess(distance(world_position(kept[ANKLE]), goal), 1e-4)
        self.assertGreater(distance(world_position(replayed[ANKLE]), goal), 1e-2)

    def test_a_taken_over_frame_that_is_already_ik_off_leaves_the_ik_section_alone(self):
        """**票 10 换了样机**：源动作必须**整段**把模型自带 IK 关着，让位才不需要写任何东西。

        票 08 的版本用 single-leg-ik.vmd（IK 帧 0 关 / 15 开 / 30 关）断言「IK 段一个字节都不动」——
        票 10 的整段让位必须把帧 15 的 on 改写成 off，所以那个断言在票 10 的口径下不成立
        （它是**票 08 的逐帧让位**才成立的性质）。改用 ik-toggle-off-nocam.vmd（全程关）。"""
        graph = tmp_path("pmxik-off.ikgraph")
        output = tmp_path("pmxik-off-collapsed.vmd")
        self.assertEqual(convert(LEG_MODEL, TOGGLE_OFF_MOTION, LEG_CHAIN, LEG_END, graph).returncode, 0)
        self.assertEqual(take_over(LEG_MODEL, graph, "--frame", str(IK_OFF_FRAME), "--goal", GOAL_MOVED).returncode, 0)
        proc = collapse(LEG_MODEL, TOGGLE_OFF_MOTION, output, "--bindings", graph)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        source, collapsed = parse_vmd(TOGGLE_OFF_MOTION), parse_vmd(output)
        self.assertEqual(source["iks"], collapsed["iks"], "IK 段一个字节都不该动")
        self.assertEqual(source["cameras"], collapsed["cameras"])
        print("PMX-IK frame %d: the IK section is untouched (%d entries) because the source says off the whole time"
              % (IK_OFF_FRAME, len(collapsed["iks"])))
        # 票 08 的逐帧让位是另一条路（--pmx_ik_fold off）：那条路上 IK 段也保持源动作的状态
        legacy = tmp_path("pmxik-off-legacy.vmd")
        legacy_proc = collapse(LEG_MODEL, TOGGLE_OFF_MOTION, legacy, "--bindings", graph,
                               "--pmx_ik_fold", "off")
        self.assertEqual(legacy_proc.returncode, 0, legacy_proc.stdout + legacy_proc.stderr)
        self.assertIn("state=off_in_the_source", legacy_proc.stdout)
        self.assertEqual(parse_vmd(legacy)["iks"], source["iks"], "反证那条路上 IK 段同样保持源动作的状态")


# ---------------------------------------------------------------- 会失败的路径

class CollapseGuardsTest(unittest.TestCase):

    def test_a_source_motion_that_cannot_be_reproduced_byte_for_byte_is_refused(self):
        """**判据没放宽**：源动作里有一条内部表示**装不下**的记录 ⇒ 基线检查必须拒。

        票 25 换了这条反证的形态（票 23 用的是**交错**）：交错（同一个骨的键被别的骨的键隔开）现在
        能逐字节交还了（BoneKeyframe::file_record ⇒ VmdDraft::to_vmd_file 按文件记录顺序摆，
        见 tests/test_25_interleaved_tracks.py）。装不下的是：表示枠记录的 **visible 字节 = 2**
        —— 内部只有 bool（IkKeyframe::enabled），写回去只能是 0/1，所以重编码必然与源文件不同。

        静默接受就等于「未接管的帧逐字节」变成一句空话（用户的字节被改掉了）。骨段本身仍然是可复现的
        （去掉那条 IK 记录的同一份文件 collapse 是绿的），所以这条拒的是**骨段之外**的差异。
        """
        interleaved = write_vmd(tmp_path("interleaved.vmd"), "付与チェーン",
                               bone_keys=[("親", 0, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0)),
                                          ("abcd日本語ですテスト", 10, (0.0, 0.2, 0.0), (0.0, 0.0, 0.0, 1.0)),
                                          ("親", 20, (0.0, -1.0, 0.5), (0.258819, 0.0, 0.0, 0.965926))],
                               ik_keys=[(0, [("親", True)])], ik_visible=2)
        output = tmp_path("interleaved-collapsed.vmd")
        if os.path.exists(output):
            os.remove(output)
        proc = collapse(APPEND_MODEL, interleaved, output)
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("collapse.source_not_reproducible", proc.stdout)
        self.assertFalse(os.path.exists(output), "拒绝的时候不许留下产物")
        print("GUARD interleaved source refused: %s" % proc.stdout.strip().splitlines()[-1][:150])

    def test_initial_must_be_source_or_cleared(self):
        proc = collapse(LEG_MODEL, LEG_MOTION, tmp_path("bogus-initial.vmd"), "--initial", "rest")
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("--initial must be", proc.stdout)

    def test_a_constraint_graph_built_for_another_model_is_refused(self):
        graph = tmp_path("cross-model.ikgraph")
        self.assertEqual(convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, graph).returncode, 0)
        proc = collapse(APPEND_MODEL, APPEND_MOTION, tmp_path("cross-model.vmd"), "--bindings", graph)
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("does not match", proc.stdout)
        proc2 = take_over(APPEND_MODEL, graph, "--frame", "1")
        self.assertNotEqual(proc2.returncode, 0, proc2.stdout + proc2.stderr)
        self.assertIn("does not match", proc2.stdout)

    def test_an_unknown_key_in_the_constraint_graph_is_refused(self):
        """多一行没人认识的键（例如把脏标记写成了别的名字）：必须红，不许静默忽略。"""
        graph = tmp_path("typo.ikgraph")
        self.assertEqual(convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, graph).returncode, 0)
        write_text(graph, read_text(graph) + "takeover.frames=0\n")
        proc = collapse(LEG_MODEL, LEG_MOTION, tmp_path("typo.vmd"), "--bindings", graph)
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("unknown key 'takeover.frames'", proc.stdout)

    def test_a_misspelled_required_key_is_refused_instead_of_silently_dropping_a_dirty_mark(self):
        """把 takeover.count 拼错：报 missing key（不是「无事发生地」按 0 帧接管）。"""
        graph = tmp_path("misspelled.ikgraph")
        self.assertEqual(convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, graph).returncode, 0)
        write_text(graph, read_text(graph).replace("takeover.count=0", "takeover.cout=0"))
        proc = collapse(LEG_MODEL, LEG_MOTION, tmp_path("misspelled.vmd"), "--bindings", graph)
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("missing key 'takeover.count'", proc.stdout)

    def test_a_dropped_dirty_mark_line_is_refused(self):
        """脏标记那一行被删掉（不是被改错）：也必须红 —— 少一帧接管就等于少写一帧的 FK。"""
        graph = tmp_path("dropped-mark.ikgraph")
        self.assertEqual(convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, graph).returncode, 0)
        self.assertEqual(take_over(LEG_MODEL, graph, "--frame", "12", "--goal", GOAL_MOVED).returncode, 0)
        write_text(graph, read_text(graph).replace("takeover.count=1", "takeover.count=2"))
        proc = collapse(LEG_MODEL, LEG_MOTION, tmp_path("dropped-mark.vmd"), "--bindings", graph)
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("missing key 'takeover.1.frame'", proc.stdout)

    def test_ik_takeover_refuses_a_goal_with_a_multi_frame_list(self):
        graph = tmp_path("multi-goal.ikgraph")
        self.assertEqual(convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, graph).returncode, 0)
        proc = take_over(LEG_MODEL, graph, "--frames", "1-3", "--goal", GOAL_MOVED)
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("single frame", proc.stdout)

    def test_ik_takeover_refuses_both_frame_forms_and_neither(self):
        graph = tmp_path("frame-forms.ikgraph")
        self.assertEqual(convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, graph).returncode, 0)
        neither = take_over(LEG_MODEL, graph)
        self.assertNotEqual(neither.returncode, 0, neither.stdout + neither.stderr)
        self.assertIn("exactly one of --frame", neither.stdout)
        both = take_over(LEG_MODEL, graph, "--frame", "1", "--frames", "2")
        self.assertNotEqual(both.returncode, 0, both.stdout + both.stderr)
        self.assertIn("exactly one of --frame", both.stdout)


class DeterminismTest(unittest.TestCase):

    def test_collapse_twice_is_byte_identical(self):
        graph = tmp_path("determinism.ikgraph")
        first = tmp_path("determinism-a.vmd")
        second = tmp_path("determinism-b.vmd")
        self.assertEqual(convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, graph).returncode, 0)
        self.assertEqual(take_over(LEG_MODEL, graph, "--frame", "12", "--goal", GOAL_MOVED).returncode, 0)
        a = collapse(LEG_MODEL, LEG_MOTION, first, "--bindings", graph)
        b = collapse(LEG_MODEL, LEG_MOTION, second, "--bindings", graph)
        for proc in (a, b):
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        assert_identical_bytes(self, first, second, "塌陷两次")
        normalize = lambda text: text.replace(first, "<out>").replace(second, "<out>")
        self.assertEqual(normalize(a.stdout), normalize(b.stdout),
                         "同一份输入两次塌陷的日志也该相同（确定性；把输出路径归一化之后再比）")
        print("DETERMINISM collapse twice: %d bytes, sha256=%s" % (os.path.getsize(first), sha256_file(first)))

    def test_the_solver_is_not_reached_when_nothing_is_taken_over(self):
        """没有接管 ⇒ 连一次解算都不发生（solves=0）：转换之后的塌陷是纯粹的复制 + 验证。"""
        graph = tmp_path("no-solve.ikgraph")
        output = tmp_path("no-solve.vmd")
        self.assertEqual(convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, graph).returncode, 0)
        proc = collapse(LEG_MODEL, LEG_MOTION, output, "--bindings", graph)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertNotIn("collapse.solve:", proc.stdout)
        self.assertIn("0 solve(s)", proc.stdout)


# ------------------------------------------------ 复核修复：cleared 只清空这条链
class ClearedInitialIsChainScopedTest(unittest.TestCase):
    """tech lead 复核撞到的现象（票 08 的修复）：`--initial cleared` **只清空这条链**。

    现象（修复前）：frames 10-12 快照接管 + `--initial cleared` ⇒ rc=1，自检点在 **左足ＩＫ**（index 5）
    上，位置误差随帧号增长（0.105282567 / 0.118813314 / 0.132659808）。根因不在链上，而在「清空」清到了
    链外：解算器对**没被它动**的骨原样拷贝初值，所以「解算的答案」里 左足ＩＫ = 静置姿态，而文件重放时
    左足ＩＫ 由源动作驱动 ⇒ 两侧必然对不上。那三个数字正好等于源动作里 左足ＩＫ 的 |pos - 静置|
    （本用例直接量它：期望值来自**源动作**，不是被测实现）。
    """

    def test_cleared_clears_only_the_chain_and_the_models_own_ik_keeps_its_animated_pose(self):
        graph = tmp_path("cleared-scope.ikgraph")
        source_out = tmp_path("cleared-scope-source.vmd")
        cleared_out = tmp_path("cleared-scope-cleared.vmd")
        # tech lead 复核时的原命令（逐字）
        self.assertEqual(convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, graph,
                                 "--limits", "knee=-180,0,0,-0.5,0,0").returncode, 0)
        self.assertEqual(take_over(LEG_MODEL, graph, "--frames", "10-12").returncode, 0)
        cleared = collapse(LEG_MODEL, LEG_MOTION, cleared_out, "--bindings", graph, "--initial", "cleared")
        self.assertEqual(cleared.returncode, 0, cleared.stdout + cleared.stderr)   # ← 修复前这里是 rc=1
        source = collapse(LEG_MODEL, LEG_MOTION, source_out, "--bindings", graph)
        self.assertEqual(source.returncode, 0, source.stdout + source.stderr)
        # 1) 自检必须在门槛内，而且不许再点名任何骨（修复前它点名 左足ＩＫ）
        check = selfcheck(cleared.stdout)
        self.assertLess(check["position"], 1e-4, cleared.stdout)
        self.assertLess(check["rotation"], 1e-4, cleared.stdout)
        self.assertNotIn("collapse.selfcheck.bone", cleared.stdout, cleared.stdout)
        # 2) 独立证据：源动作里 左足ＩＫ 离静置有多远 —— 修复前那三个误差就是它（量出来 > 0.1 才有分辨力）
        rest = rest_positions()
        source_world = dump_world_matrices(LEG_MODEL, LEG_MOTION, "cleared-scope-src", 10, 12)
        for frame in (10, 11, 12):
            drift = distance(world_position(source_world[frame][IK_BONE]), rest[IK_BONE])
            print("CLEARED-SCOPE frame %d 左足ＩＫ |pos - 静置| = %.9f（修复前 selfcheck 点名的就是这个数）"
                  % (frame, drift))
            self.assertGreater(drift, 0.1, "这条判据要能分辨「清空链外」与「只清空链」")
        # 3) 产物里链外的骨（模型自带 IK 骨、根骨）== 源动作自己的姿态
        output_world = dump_world_matrices(LEG_MODEL, cleared_out, "cleared-scope-out", 10, 12)
        for frame in (10, 11, 12):
            self.assertEqual(output_world[frame][IK_BONE], source_world[frame][IK_BONE],
                             "帧 %d：链外的 左足ＩＫ 必须保持源动作的动画姿态" % frame)
            self.assertEqual(output_world[frame][0], source_world[frame][0], "帧 %d：根骨也该保持源动作" % frame)
        # 4) 这个样机上源姿态 == 静置（腿是直的、IK 关）⇒ 两条初值给出同一份产物（逐字节）
        assert_identical_bytes(self, source_out, cleared_out, "source vs cleared（本样机上同一份产物）")
        print("CLEARED-SCOPE frames 10-12：两侧 rc=0，selfcheck=%.3g / %.3g，产物逐字节相同（%d bytes）"
              % (check["position"], check["rotation"], os.path.getsize(cleared_out)))

    def test_the_snapshot_goal_comes_from_the_source_pose_not_from_the_cleared_initial(self):
        """★ 初值开关只该变**初值** ★ 快照目标点仍取该帧**源姿态**里末端的世界位置。

        反证方向：目标点若跟着被清空的姿态走，解出来的末端会落到**静置**那个点上（本用例量两个候选点的
        距离并断言它 > 0.1，证明判据有分辨力，再断言解落在源姿态那个点上）。
        """
        bent = folded_leg_motion(tmp_path("folded-leg.vmd"), degrees=40.0)
        graph = tmp_path("folded-leg.ikgraph")
        output = tmp_path("folded-leg-cleared.vmd")
        self.assertEqual(convert(LEG_MODEL, bent, LEG_CHAIN, LEG_END, graph).returncode, 0)
        self.assertEqual(take_over(LEG_MODEL, graph, "--frame", "12").returncode, 0)   # 不带 --goal：快照
        proc = collapse(LEG_MODEL, bent, output, "--bindings", graph, "--initial", "cleared")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        source_end = world_position(dump_world_matrices(LEG_MODEL, bent, "folded-src", 12, 12)[12][ANKLE])
        rest_end = rest_positions()[ANKLE]
        solved_end = world_position(dump_world_matrices(LEG_MODEL, output, "folded-out", 12, 12)[12][ANKLE])
        separation = distance(source_end, rest_end)
        print("FOLDED-LEG 末端候选点：源姿态=(%.6f,%.6f,%.6f) 静置=(%.6f,%.6f,%.6f) 相距=%.6f"
              % (*source_end, *rest_end, separation))
        print("FOLDED-LEG --initial cleared 解出来的末端=(%.6f,%.6f,%.6f)：到源姿态 %.9f，到静置 %.6f"
              % (*solved_end, distance(solved_end, source_end), distance(solved_end, rest_end)))
        self.assertGreater(separation, 0.1, "两个候选点太近，这条判据没有分辨力")
        self.assertLess(distance(solved_end, source_end), 1e-3, proc.stdout)
        self.assertGreater(distance(solved_end, rest_end), 0.1, proc.stdout)


# ------------------------------------------------ 落盘纪律：拒绝的运行不留产物
class RefusalLeavesNoProductTest(unittest.TestCase):
    """自检拒绝的运行**在盘上一份产物都不留**（连 .partial 都不留）；成功时 .partial 才改名成 --output。

    用具**现有样机**造出会失败的路径（不需要改代码）：append-chain.pmx 的 回転付与子(2) 的付与亲是 親(1)，
    把 1 与 2 都放进链里时，链节 2 的局部姿态在重放时会随 1 的旋转**再变一次**（付与是求值器的语义，
    解算器不知道它），于是按源姿态算出来的动画旋转复现不出来 ⇒ 自检必须拒（rc=1）并点名偏离量。
    """

    def test_a_refused_selfcheck_leaves_no_product_and_no_partial_file(self):
        graph = tmp_path("append-in-chain.ikgraph")
        output = tmp_path("append-in-chain.vmd")
        for stale in (output, output + ".partial"):
            if os.path.exists(stale):
                os.remove(stale)
        self.assertEqual(convert(APPEND_MODEL, APPEND_MOTION, "parent,rotate_child", APPEND_END, graph).returncode, 0)
        self.assertEqual(take_over(APPEND_MODEL, graph, "--frame", "10", "--goal", "0.35,0.4,0.6").returncode, 0)
        proc = collapse(APPEND_MODEL, APPEND_MOTION, output, "--bindings", graph)
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("collapse.selfcheck_failed", proc.stdout)
        self.assertIn("collapse.selfcheck.bone", proc.stdout, "拒绝时要点名是哪根骨、差多少")
        self.assertIn("was removed", proc.stdout)
        self.assertFalse(os.path.exists(output), "自检拒绝了却把产物留在盘上：%s" % output)
        self.assertFalse(os.path.exists(output + ".partial"), "自检拒绝了却把 .partial 留在盘上")
        worst = max(float(value) for value in re.findall(r"position_error=(\S+)", proc.stdout))
        print("REFUSAL append-chain（付与亲在链上）：rc=%d 最差位置差=%.6f，盘上无产物、无 .partial"
              % (proc.returncode, worst))

    def test_a_successful_collapse_replaces_an_existing_output_and_leaves_no_partial(self):
        """同一个输出路径写两次都必须成功（改名要能替换已存在的文件），而且不留 .partial。"""
        graph = tmp_path("replace.ikgraph")
        output = tmp_path("replace.vmd")
        partial = output + ".partial"
        self.assertEqual(convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, graph).returncode, 0)
        self.assertEqual(take_over(LEG_MODEL, graph, "--frame", "12", "--goal", GOAL_MOVED).returncode, 0)
        first = collapse(LEG_MODEL, LEG_MOTION, output, "--bindings", graph)
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        first_bytes = read_bytes(output)
        second = collapse(LEG_MODEL, LEG_MOTION, output, "--bindings", graph)
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        self.assertEqual(read_bytes(output), first_bytes, "写第二次的内容必须与第一次逐字节相同")
        self.assertFalse(os.path.exists(partial), "成功之后不该留下 .partial")
        print("PRODUCT 同名输出写了两次：都能替换（%d bytes，sha256=%s），无 .partial 残留"
              % (len(first_bytes), sha256_file(output)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
