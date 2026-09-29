#!/usr/bin/env python3
"""票 04（形变骨架求值：动画 → 付与/付与親 → IK → 物理 → 蒙皮）的 CLI 缝测试。

唯一的测试缝是 CLI（plan §7）：所有断言都通过 subprocess 跑 mmdm 的 dump_bones / inspect。

本文件里的三块「独立实现」是刻意的——它们不复用被测 C++ 的任何代码：
  * `quat_*` / `mat4_*`：Python 的手写四元数与矩阵（double 精度）。
  * `bezier_*`：VMD 的 8 位量化贝塞尔（同 saba 的二分反解 e=1e-5；落在键上时直接给键值）。
  * `write_pmx` / `write_vmd`：够用的 PMX 2.0 / VMD 写出器，用来在测试里造「只差一个字段」的模型变体
    （票 04 验收项 3/4/5 都要这种东西），以及可逐点手算的蒙皮样机。
    写出的 PMX 只含 3 顶点 1 面 1 材质 + 骨骼，由受测的 mmdm 自己读回来。

真值样本（只读，不进仓库）：
  D:/Koracan/source/cpp/mikumikudream/.dsh/ground/hutao/hutao.pmx + tok-baked-hutao.vmd
独立 oracle（只读，不在仓库里，缺失时相关用例 skip）：
  D:/Koracan/source/cpp/mikumikudream/.dsh/vendor/saba-harness/{saba_dump.exe,compare_bone_dumps.py}
"""
import json
import math
import os
import struct
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
BUILD = os.path.join(ROOT, "build")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
if os.path.dirname(os.path.abspath(__file__)) not in sys.path:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ground_truth as gt  # noqa: E402  —— 真值现场定位的**唯一**实现（tests/ground_truth.py）

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import vendor_refs  # noqa: E402  —— vendor 参考源（含 saba oracle harness）定位的**唯一**实现

# 真值现场与别的本机工作区（例如 saba-harness）都在仓库的 .dsh/ 下：定位走唯一实现，
# 不许再写死 D:/Koracan/... 这种本机绝对路径（换机器/换检出位置就飘）。
DSH = gt.dsh_dir()
HUTAO = DSH + "/ground/hutao/hutao.pmx"
TOK_BAKED = DSH + "/ground/tok-baked-hutao.vmd"
# saba oracle harness：**定位走 tools/vendor_refs.py**（AGENTS.md 第 2 条：定位与「跳过 vs 红」
# 的分界只有两份实现）。缺这一份 ⇒ SkipTest（理由里带**全部候选路径** + 取回命令）；
# $MMDM_VENDOR_DIR 显式指了却没有 ⇒ VendorRefBroken（AssertionError）⇒ **红**。
SABA_DUMP_ENV = "MMDM_SABA_DUMP"


def saba_oracle_paths():
    """(saba_dump.exe, compare_bone_dumps.py)。缺 ⇒ SkipTest；显式指定却缺 ⇒ 红（不是 skip）。"""
    override = os.environ.get(SABA_DUMP_ENV)
    if override:
        if not os.path.isfile(override):
            raise AssertionError(
                "%s=%s 显式指定了却不在（显式指定却不在 = 环境坏了，不是「没有 oracle」；取回：%s）"
                % (SABA_DUMP_ENV, override, vendor_refs.fetch_hint("saba-harness")))
        dump = override
    else:
        dump = vendor_refs.require("saba-harness")
    compare = os.path.join(os.path.dirname(dump), "compare_bone_dumps.py")
    if not os.path.isfile(compare):
        raise AssertionError("比较器不在：%s（取回：%s）" % (compare, vendor_refs.fetch_hint("saba-harness")))
    return dump, compare
PYTHON = os.environ.get("MMDM_PYTHON") or "C:/Users/korac/AppData/Local/Programs/Python/Python314/python.exe"

# 容差纪律（plan：不要用 1e-5/1e-6 去对 saba，它的 VMD 贝塞尔反解是 e=1e-5 的二分）：
#   * 与 saba 比对：--tol 1e-3（票面要求）。
#   * 与「同一个二分算法」的 Python 解析解比：1e-4（float32 求值 + 1e-5 的曲线反解残差）。
#   * 关键帧上（time 恰好 0/1）解析解是精确值：1e-5。
ORACLE_TOL = 1e-3
ANALYTIC_TOL = 1e-4
EXACT_TOL = 1e-5


def run_mmdm(*argv, timeout=600):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT)


def write_build(name, data):
    os.makedirs(BUILD, exist_ok=True)
    path = os.path.join(BUILD, name)
    mode = "wb" if isinstance(data, (bytes, bytearray)) else "w"
    with open(path, mode, **({} if "b" in mode else {"encoding": "utf-8"})) as handle:
        handle.write(data)
    return path


def dump_bones(model, out_name, motion=None, start=None, end=None, extra=(), fmt="json"):
    out = os.path.join(BUILD, out_name)
    argv = ["dump_bones", "--model", model, "--output", out, "--format", fmt]
    if motion:
        argv += ["--motion", motion]
    if start is not None:
        argv += ["--start", str(start)]
    if end is not None:
        argv += ["--end", str(end)]
    argv += list(extra)
    proc = run_mmdm(*argv)
    if proc.returncode != 0:
        raise AssertionError("dump_bones failed: %s\n%s" % (proc.args, proc.stdout + proc.stderr))
    return out, proc


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def read_text(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def read_jsonl(path):
    with open(path, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def samples_by_frame(rows):
    """{frame: {bone_name: [16 floats]}}"""
    out = {}
    for row in rows:
        out.setdefault(row["frame"], {})[row["bone"]] = row["m"]
    return out


def samples_by_frame_idx(rows):
    out = {}
    for row in rows:
        out.setdefault(row["frame"], {})[row["idx"]] = row["m"]
    return out


def inspect_json(model, motion=None):
    argv = ["inspect", "--model", model, "--format", "json"]
    if motion:
        argv += ["--motion", motion]
    proc = run_mmdm(*argv)
    if proc.returncode != 0:
        raise AssertionError("inspect failed: %s" % (proc.stdout + proc.stderr))
    return json.loads(proc.stdout)["models"][0]


# ---------------------------------------------------------------- 手写数学（double）

def q_from_axis_angle(axis, radians):
    x, y, z = axis
    n = math.sqrt(x * x + y * y + z * z)
    x, y, z = x / n, y / n, z / n
    s = math.sin(radians * 0.5)
    return (x * s, y * s, z * s, math.cos(radians * 0.5))


def q_mul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz)


def q_slerp(a, b, t):
    dot = sum(p * q for p, q in zip(a, b))
    if dot < 0.0:
        b = tuple(-v for v in b)
        dot = -dot
    if dot > 0.9995:
        out = tuple(p + (q - p) * t for p, q in zip(a, b))
        n = math.sqrt(sum(v * v for v in out))
        return tuple(v / n for v in out)
    theta = math.acos(max(-1.0, min(1.0, dot)))
    s = math.sin(theta)
    wa = math.sin((1.0 - t) * theta) / s
    wb = math.sin(t * theta) / s
    return tuple(p * wa + q * wb for p, q in zip(a, b))


def q_rotate(q, v):
    x, y, z, w = q
    u = (x, y, z)
    t = (u[1] * v[2] - u[2] * v[1] + v[0] * w,
         u[2] * v[0] - u[0] * v[2] + v[1] * w,
         u[0] * v[1] - u[1] * v[0] + v[2] * w)
    c = (u[1] * t[2] - u[2] * t[1], u[2] * t[0] - u[0] * t[2], u[0] * t[1] - u[1] * t[0])
    return (v[0] + 2 * c[0], v[1] + 2 * c[1], v[2] + 2 * c[2])


def mat4_trs(translation, rotation):
    """行主序 4x4：平移在 3/7/11（与 dump 的布局一致）。"""
    x, y, z, w = rotation
    xx, yy, zz = x * x, y * y, z * z
    xy, xz, yz = x * y, x * z, y * z
    wx, wy, wz = w * x, w * y, w * z
    return [1 - 2 * (yy + zz), 2 * (xy - wz), 2 * (xz + wy), translation[0],
            2 * (xy + wz), 1 - 2 * (xx + zz), 2 * (yz - wx), translation[1],
            2 * (xz - wy), 2 * (yz + wx), 1 - 2 * (xx + yy), translation[2],
            0.0, 0.0, 0.0, 1.0]


def mat4_mul(a, b):
    out = [0.0] * 16
    for row in range(4):
        for col in range(4):
            out[row * 4 + col] = sum(a[row * 4 + k] * b[k * 4 + col] for k in range(4))
    return out


def mat4_translation(m):
    return (m[3], m[7], m[11])


def rotation_angle_of(m):
    """世界矩阵的旋转角（度）。"""
    tr = m[0] + m[5] + m[10]
    return math.degrees(math.acos(max(-1.0, min(1.0, (tr - 1.0) / 2.0))))


def max_abs_diff(a, b):
    return max(abs(x - y) for x, y in zip(a, b))


# ---------------------------------------------------------------- VMD 贝塞尔（与 saba 同算法的独立实现）

def bezier_eval_x(curve, t):
    x1, y1, x2, y2 = (v / 127.0 for v in curve)
    it = 1.0 - t
    return 3 * t * it * it * x1 + 3 * t * t * it * x2 + t * t * t


def bezier_eval_y(curve, t):
    x1, y1, x2, y2 = (v / 127.0 for v in curve)
    it = 1.0 - t
    return 3 * t * it * it * y1 + 3 * t * t * it * y2 + t * t * t


def bezier(curve, time):
    """time ∈ [0,1]（键区间内的归一化时间）→ 曲线上的 y；落在键上时是精确值 0/1。"""
    if time <= 0.0:
        return 0.0
    if time >= 1.0:
        return 1.0
    e = 1e-5
    start, stop, t = 0.0, 1.0, 0.5
    x = bezier_eval_x(curve, t)
    for _ in range(64):
        if abs(time - x) <= e:
            break
        if time < x:
            stop = t
        else:
            start = t
        t = (stop + start) * 0.5
        x = bezier_eval_x(curve, t)
    return bezier_eval_y(curve, t)


# ---------------------------------------------------------------- VMD 读/写（测试自用）

VMD_BONE_KEY_SIZE = 111
# 真实 MMD 的 64 字节插值块（mmd_tools exporter/importer 的权威布局）：
#   4 个通道各占 16 字节，控制值在块内 stride 4；整块是「21 字节序列的 4 个滑动副本」。
#   第 0 个副本（前 16 字节）恰好把 X、Y 摆成正确位置，Z/R 的 x1 落在字节 32 / 48 上。
def vmd_interpolation_bytes(curves):
    x, y, z, r = curves
    xx1, xy1, xx2, xy2 = x
    yx1, yy1, yx2, yy2 = y
    zx1, zy1, zx2, zy2 = z
    rx1, ry1, rx2, ry2 = r
    rows = [
        [xx1, yx1, 0, 0, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2],
        [yx1, zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0],
        [zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0],
        [rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0, 0],
    ]
    return bytes(b for row in rows for b in row)


def vmd_name(name):
    return name.encode("cp932")[:15].ljust(15, b"\x00")


def write_vmd(path, model_name, bone_keys=(), ik_keys=()):
    """bone_keys: (name, frame, (x,y,z), (x,y,z,w), curves) with curves = 4x (x1,y1,x2,y2)."""
    out = bytearray()
    out += b"Vocaloid Motion Data 0002".ljust(30, b"\x00")
    out += model_name.encode("cp932")[:20].ljust(20, b"\x00")
    out += struct.pack("<I", len(bone_keys))
    for name, frame, pos, quat, curves in bone_keys:
        out += vmd_name(name)
        out += struct.pack("<I", frame)
        out += struct.pack("<3f", *pos)
        out += struct.pack("<4f", *quat)
        out += vmd_interpolation_bytes(curves)
    out += struct.pack("<I", 0)   # morph keys
    out += struct.pack("<I", 0)   # camera keys
    out += struct.pack("<I", 0)   # light keys
    out += struct.pack("<I", 0)   # self shadow keys
    out += struct.pack("<I", len(ik_keys))
    for frame, states in ik_keys:
        out += struct.pack("<IBi", frame, 1, len(states))   # frame, visible=1, count
        for name, enabled in states:
            out += vmd_name(name).ljust(20, b"\x00")       # IK 名字段固定 20 字节
            out += struct.pack("<B", 1 if enabled else 0)
    return write_build(path, bytes(out))


def read_vmd(path):
    """读出骨骼键（frame/pos/quat/曲线）与 IK 键；用于解析解与「只差一个字段」的变体。"""
    with open(path, "rb") as handle:
        data = handle.read()
    offset = 50
    count = struct.unpack_from("<I", data, offset)[0]
    offset += 4
    bone_keys = []
    for _ in range(count):
        raw_name = data[offset:offset + 15].split(b"\x00")[0]
        frame = struct.unpack_from("<I", data, offset + 15)[0]
        pos = struct.unpack_from("<3f", data, offset + 19)
        quat = struct.unpack_from("<4f", data, offset + 31)
        interp = data[offset + 47:offset + 111]
        bone_keys.append({
            "name": raw_name,
            "frame": frame,
            "pos": pos,
            "quat": quat,
            "interp": interp,
            # 我们的 reader **实际**看到的值：票 10 之后 reader 自己解析 64 字节插值块，按真实 MMD 布局
            # （4 个 16 字节通道块，块起点 0/16/32/48，块内 stride 4）取值。以前这里写的是 nanoem 的
            # 转置读法（只给前 16 字节、按 stride 1 取列），它把平移 Z 与旋转的 x1 读成填充字节 0。
            "curves_read": [(interp[16 * ch], interp[16 * ch + 4], interp[16 * ch + 8], interp[16 * ch + 12])
                            for ch in range(4)],
            # 同一布局的独立写法（保留两个名字，好让 canary 断言「reader == 真实布局」）
            "curves_true": [(interp[16 * ch], interp[16 * ch + 4], interp[16 * ch + 8], interp[16 * ch + 12])
                            for ch in range(4)],
            # nanoem / saba 的**转置**读法（只读前 16 字节、按 stride 1 取列）：
            # 平移 Z 与旋转的 x1 永远是被漏读的填充字节 0。票 10 之前我们就是这么读的。
            "curves_transposed": [(interp[ch], interp[ch + 4], interp[ch + 8], interp[ch + 12])
                                  for ch in range(4)],
        })
        offset += VMD_BONE_KEY_SIZE
    morph_count = struct.unpack_from("<I", data, offset)[0]
    offset += 4 + 23 * morph_count
    camera_count = struct.unpack_from("<I", data, offset)[0]
    offset += 4 + 61 * camera_count
    offset += 4  # light keys
    offset += 4  # self shadow keys
    ik_count = struct.unpack_from("<I", data, offset)[0]
    offset += 4
    ik_keys = []
    for _ in range(ik_count):
        frame = struct.unpack_from("<I", data, offset)[0]
        entries = struct.unpack_from("<i", data, offset + 5)[0]
        states = []
        for i in range(entries):
            base = offset + 9 + 21 * i
            name = data[base:base + 15].split(b"\x00")[0]
            states.append((name, data[base + 20] != 0))
        ik_keys.append((frame, states))
        offset += 9 + 21 * entries
    return bone_keys, ik_keys


def sample_bone_track(keys, frame, curves_key="curves_read", side="right"):
    """与求值器同一套语义：最后一个 frame <= 目标帧 的键 + **右端点键的**贝塞尔插值（键上精确）。

    ★ 票 18 的右键归属 ★：区间 ``(k0, k1)`` 的四条插值曲线取自 ``k1``（目标键），不是 ``k0``。
    真实 MMD oracle 判定：右ひじ 逐帧局部旋转最大 **78.4882° → 0.0201°**（四个数量级）；
    mmd_tools 的 ``core/vmd/importer.py:498/547`` 也把**当前（目标）键**的插值设给 ``prev → curr``
    这一段。下面 ``curves = k1[curves_key]`` 就是这条语义在 Python 侧的重推
    （票 18 之前这里是 ``k0`` —— 那正是"左键归属"这个错误前提）。
    """
    keys = sorted(keys, key=lambda k: k["frame"])
    last = None
    for index, key in enumerate(keys):
        if key["frame"] <= frame:
            last = index
        else:
            break
    if last is None:
        key = keys[0]
        return key["pos"], key["quat"]
    if last + 1 >= len(keys):
        key = keys[last]
        return key["pos"], key["quat"]
    k0, k1 = keys[last], keys[last + 1]
    span = float(k1["frame"] - k0["frame"])
    time = (float(frame) - float(k0["frame"])) / span if span > 0 else 0.0
    curves = (k1 if side == "right" else k0)[curves_key]   # ★ 票 18：默认取**右端点（目标键）** ★
    pos = tuple(k0["pos"][i] + (k1["pos"][i] - k0["pos"][i]) * bezier(curves[i], time) for i in range(3))
    quat = q_slerp(k0["quat"], k1["quat"], bezier(curves[3], time))
    return pos, quat


# ---------------------------------------------------------------- PMX 写（只含骨骼的极小模型）

PMX_FLAG_ROTATABLE = 0x0002
PMX_FLAG_MOVABLE = 0x0004
PMX_FLAG_VISIBLE = 0x0008
PMX_FLAG_CONTROLLABLE = 0x0010
PMX_FLAG_IK = 0x0020
PMX_FLAG_APPEND_ROTATE = 0x0100
PMX_FLAG_APPEND_MOVE = 0x0200
PMX_FLAG_AFTER_PHYSICS = 0x1000

DEFAULT_CURVES = ((20, 20, 107, 107),) * 4


class PmxBone:
    def __init__(self, name, parent=-1, position=(0.0, 0.0, 0.0), layer=0, flags=0,
                 append_parent=-1, append_ratio=0.0, ik_target=-1, ik_loop=0, ik_limit=0.0, ik_links=()):
        self.name = name
        self.parent = parent
        self.position = position
        self.layer = layer
        self.flags = flags
        self.append_parent = append_parent
        self.append_ratio = append_ratio
        self.ik_target = ik_target
        self.ik_loop = ik_loop
        self.ik_limit = ik_limit
        self.ik_links = list(ik_links)   # [(bone, has_limit, lower, upper)]


def _pmx_text(text):
    raw = text.encode("utf-8")
    return struct.pack("<i", len(raw)) + raw


def pmx_bytes(bones, vertices=(), triangles=(), model_name="test", index_sizes=(1, 1, 1, 1, 1, 1), version=2.0):
    """vertices: [(position, skin_type, [(bone, weight)...])]；skin_type: 0=BDEF1 1=BDEF2 2=BDEF4 3=SDEF。"""
    out = bytearray()
    out += b"PMX "
    out += struct.pack("<f", version)
    out += struct.pack("<B", 8)
    out += bytes([1, 0, *index_sizes])   # utf8 / no extra uv / 各索引宽度（默认全 1 字节）
    out += _pmx_text(model_name)
    out += _pmx_text("")
    out += _pmx_text("")
    out += _pmx_text("")

    out += struct.pack("<i", len(vertices))
    for position, skin_type, weights in vertices:
        out += struct.pack("<3f", *position)
        out += struct.pack("<3f", 0.0, 1.0, 0.0)      # normal
        out += struct.pack("<2f", 0.0, 0.0)           # uv
        out += struct.pack("<B", skin_type)
        if skin_type == 0:
            out += struct.pack("<B", weights[0][0])
        elif skin_type == 1:
            out += struct.pack("<BB", weights[0][0], weights[1][0])
            out += struct.pack("<f", weights[0][1])
        elif skin_type == 2:
            for i in range(4):
                out += struct.pack("<B", weights[i][0] if i < len(weights) else 0)
            for i in range(4):
                out += struct.pack("<f", weights[i][1] if i < len(weights) else 0.0)
        else:   # SDEF：布局 = BDEF2 + 9 个 float（C/R0/R1）。这里写 0 是**退化参数**：只用它钉
                # 「SDEF 不再按 BDEF2 求值」；真实语义的验证在票 14 的真值用例（test_14_...）里。
            out += struct.pack("<BB", weights[0][0], weights[1][0])
            out += struct.pack("<f", weights[0][1])
            out += struct.pack("<9f", *([0.0] * 9))
        out += struct.pack("<f", 0.0)                 # edge scale

    out += struct.pack("<i", len(triangles) * 3)
    for triangle in triangles:
        for index in triangle:
            out += struct.pack("<B", index)

    out += struct.pack("<i", 0)                       # textures
    out += struct.pack("<i", 1)                       # materials
    out += _pmx_text("mat")
    out += _pmx_text("")
    out += struct.pack("<4f", 1.0, 1.0, 1.0, 1.0)
    out += struct.pack("<3f", 0.0, 0.0, 0.0)
    out += struct.pack("<f", 0.0)
    out += struct.pack("<3f", 0.0, 0.0, 0.0)
    out += struct.pack("<B", 0)                       # flags
    out += struct.pack("<4f", 0.0, 0.0, 0.0, 1.0)
    out += struct.pack("<f", 0.0)
    out += struct.pack("<BB", 0xFF, 0xFF)             # 无贴图
    out += struct.pack("<B", 0)                       # sphere mode
    out += struct.pack("<B", 0)                       # toon flag = shared
    out += struct.pack("<B", 0xFF)
    out += _pmx_text("")
    out += struct.pack("<i", len(triangles) * 3)

    out += struct.pack("<i", len(bones))
    for bone in bones:
        out += _pmx_text(bone.name)
        out += _pmx_text("")
        out += struct.pack("<3f", *bone.position)
        out += struct.pack("<B", bone.parent & 0xFF if bone.parent >= 0 else 0xFF)
        out += struct.pack("<i", bone.layer)
        flags = bone.flags
        if not flags:
            flags = PMX_FLAG_ROTATABLE | PMX_FLAG_MOVABLE | PMX_FLAG_VISIBLE | PMX_FLAG_CONTROLLABLE
        out += struct.pack("<H", flags)
        if flags & 0x0001:
            out += struct.pack("<B", 0)
        else:
            out += struct.pack("<3f", 0.0, 0.0, 0.0)
        if flags & (PMX_FLAG_APPEND_ROTATE | PMX_FLAG_APPEND_MOVE):
            out += struct.pack("<B", bone.append_parent & 0xFF)
            out += struct.pack("<f", bone.append_ratio)
        if flags & 0x0400:
            out += struct.pack("<3f", 0.0, 1.0, 0.0)
        if flags & 0x0800:
            out += struct.pack("<6f", 1.0, 0.0, 0.0, 0.0, 0.0, 1.0)
        if flags & 0x2000:
            out += struct.pack("<B", 0)
        if flags & PMX_FLAG_IK:
            out += struct.pack("<B", bone.ik_target & 0xFF)
            out += struct.pack("<i", bone.ik_loop)
            out += struct.pack("<f", bone.ik_limit)
            out += struct.pack("<i", len(bone.ik_links))
            for link_bone, has_limit, lower, upper in bone.ik_links:
                out += struct.pack("<B", link_bone & 0xFF)
                out += struct.pack("<B", 1 if has_limit else 0)
                if has_limit:
                    out += struct.pack("<3f", *lower)
                    out += struct.pack("<3f", *upper)

    out += struct.pack("<i", 0)                       # morphs
    out += struct.pack("<i", 1)                       # display frames
    out += _pmx_text("Root")
    out += _pmx_text("")
    out += struct.pack("<B", 1)
    out += struct.pack("<i", 1)
    out += struct.pack("<B", 0)
    out += struct.pack("<B", 0)
    out += struct.pack("<i", 0)                       # rigid bodies
    out += struct.pack("<i", 0)                       # joints
    return bytes(out)


def write_pmx(path, bones, vertices=(), triangles=(), model_name="test"):
    return write_build(path, pmx_bytes(bones, vertices, triangles, model_name))


# ---------------------------------------------------------------- 验收 0：dump_bones 契约

class DumpBonesContractTest(unittest.TestCase):
    """dump_bones 的输出形状、确定性、参数位与失败路径。"""

    @classmethod
    def setUpClass(cls):
        cls.model = os.path.join(FIXTURES, "append-chain.pmx")
        cls.motion = os.path.join(FIXTURES, "append-chain.vmd")
        cls.json_path, cls.proc = dump_bones(cls.model, "t04_contract.jsonl", cls.motion, 0, 20)
        cls.rows = read_jsonl(cls.json_path)
        cls.inspect = inspect_json(cls.model, cls.motion)

    def test_jsonl_is_machine_readable_one_sample_per_line(self):
        self.assertEqual(len(self.rows), 21 * 5)
        names = [bone["name"] for bone in self.inspect["bones"]]
        for row in self.rows:
            self.assertEqual(set(row.keys()), {"frame", "bone", "idx", "m"})
            self.assertEqual(len(row["m"]), 16)
            self.assertTrue(all(isinstance(v, (int, float)) for v in row["m"]))
            self.assertTrue(all(math.isfinite(v) for v in row["m"]), row)
            self.assertEqual(row["bone"], names[row["idx"]])
            # 行主序：最后一行必须是 (0,0,0,1)
            self.assertEqual(row["m"][12:], [0.0, 0.0, 0.0, 1.0])
        frames = sorted({row["frame"] for row in self.rows})
        self.assertEqual(frames, list(range(0, 21)))

    def test_csv_matches_json(self):
        csv_path, _ = dump_bones(self.model, "t04_contract.csv", self.motion, 0, 20, fmt="csv")
        lines = [line.rstrip("\n") for line in read_text(csv_path).splitlines() if line.strip()]
        self.assertEqual(lines[0], "frame,bone,idx" + "".join(
            ",m%d%d" % (row, col) for row in range(4) for col in range(4)))
        self.assertEqual(len(lines), 1 + len(self.rows))
        by_key = {(row["frame"], row["idx"]): row["m"] for row in self.rows}
        for line in lines[1:]:
            fields = line.split(",")
            frame, bone, idx = int(fields[0]), fields[1], int(fields[2])
            values = [float(v) for v in fields[3:]]
            self.assertEqual(len(values), 16)
            self.assertEqual(max_abs_diff(values, by_key[(frame, idx)]), 0.0)

    def test_same_input_twice_is_byte_identical(self):
        first = read_bytes(self.json_path)
        second_path, _ = dump_bones(self.model, "t04_contract_again.jsonl", self.motion, 0, 20)
        self.assertEqual(first, read_bytes(second_path))

    def test_default_frame_range_is_the_motion_range(self):
        path, _ = dump_bones(self.model, "t04_contract_default.jsonl", self.motion)
        frames = sorted({row["frame"] for row in read_jsonl(path)})
        self.assertEqual(frames, list(range(0, self.inspect["motion"]["max_frame"] + 1)))

    def test_physics_warning_states_the_consequence(self):
        self.assertIn("[WARN] eval.physics_not_advanced", self.proc.stdout)
        self.assertIn("physical world is not advanced", self.proc.stdout)
        self.assertIn("step_seconds=0.0333333333", self.proc.stdout)   # 1/(30*1)

    def test_substeps_change_step_seconds_but_not_the_matrices(self):
        path, proc = dump_bones(self.model, "t04_contract_sub4.jsonl", self.motion, 0, 20,
                                extra=["--substeps", "4", "--profile", "stable"])
        self.assertIn("profile 'stable'", proc.stdout)
        self.assertIn("4 substep(s)", proc.stdout)
        self.assertIn("step_seconds=0.00833333333", proc.stdout)
        other = read_jsonl(path)
        for a, b in zip(self.rows, other):
            self.assertEqual(a["frame"], b["frame"])
            self.assertEqual(a["bone"], b["bone"])
            self.assertEqual(a["m"], b["m"])

    def test_bad_inputs_fail_with_a_message(self):
        proc = run_mmdm("dump_bones", "--model", os.path.join(BUILD, "no-such-model.pmx"),
                        "--output", os.path.join(BUILD, "t04_never.jsonl"))
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("[FAIL]", proc.stderr)
        proc = run_mmdm("dump_bones", "--model", self.model, "--output", os.path.join(BUILD, "t04_never.jsonl"),
                        "--start", "5", "--end", "4")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("before --start", proc.stdout + proc.stderr)
        proc = run_mmdm("dump_bones", "--model", self.model, "--output", os.path.join(BUILD, "t04_never.jsonl"),
                        "--format", "xml")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("expected json or csv", proc.stdout + proc.stderr)


# ---------------------------------------------------------------- 验收 1：付与链的解析解

def append_chain_expected(bone_keys, frame, curves_key="curves_read", side="right"):
    """append-chain.pmx 的解析解（手推，按 PMX 的付与语义 + 层次）：

      親（bone 1，层次父 = 全ての親，付与親 = 无）
          局部平移 = (0, 0.5, 0) + 动画平移(f)；局部旋转 = 动画旋转 q1(f)
          W1 = T(局部平移) · R(q1)
      回転付与子（bone 2，层次父 = 親，付与親 = 親，付与率 0.6，只付与旋转）
          付与源 = 親的动画旋转（親自己不吃付与）；局部旋转 = slerp(单位, q1, 0.6)
          W2 = W1 · T(0, 0.5, 0) · R(slerp(单位, q1, 0.6))
      移動付与子（bone 3，层次父 = 回転付与子，付与親 = 回転付与子，付与率 0.35，付与旋转+平移）
          付与源 = 回転付与子**自己的付与结果**（它也在吃付与）→ slerp(单位, slerp(单位,q1,0.6), 0.35)
          付与平移 = 付与親的付与平移 = 0（付与親没有动画/形态平移）
          W3 = W2 · T(0, 0.5, 0) · R(付与旋转)
      第 5 根骨（abcd日本語ですテスト）的 VMD 轨道名被 15 字节截断后匹配不上 → 没有动画、没有付与
          W4 = W3 · T(0, 0.5, 0)

    ★ 按票 18 的**右键归属**重推（2026-09-28）★
    亲的逐帧动画（``anim_pos`` / ``q1``）取自 ``sample_bone_track``，而它现在用区间**右端点（目标键）**
    的插值曲线。其余推导（付与率 0.6 / 0.35、层次、静止偏移）与票 18 无关，一字未改。
    重推后的实测残差：帧 0..20 × 5 骨的最大元素差 **1.99e-07**（旧前提"左键归属"下同一份
    手推解差 **0.1321**（frame 7）—— 这就是票 18 作废的那批数字）。
    """
    parent_keys = [k for k in bone_keys if k["name"] == "親".encode("cp932")]
    anim_pos, q1 = sample_bone_track(parent_keys, frame, curves_key, side)
    identity = (0.0, 0.0, 0.0, 1.0)
    append2 = q_slerp(identity, q1, 0.6)
    append3 = q_slerp(identity, append2, 0.35)
    w0 = mat4_trs((0.0, 0.0, 0.0), identity)
    w1 = mat4_trs((0.0, 0.5 + anim_pos[1], anim_pos[2]), q1) if False else None
    w1 = mat4_trs((anim_pos[0], 0.5 + anim_pos[1], anim_pos[2]), q1)
    step = mat4_trs((0.0, 0.5, 0.0), identity)
    w2 = mat4_mul(mat4_mul(w1, step), mat4_trs((0.0, 0.0, 0.0), append2))
    w3 = mat4_mul(mat4_mul(w2, step), mat4_trs((0.0, 0.0, 0.0), append3))
    w4 = mat4_mul(w3, step)
    return [w0, w1, w2, w3, w4]


class AppendChainAnalyticTest(unittest.TestCase):
    """验收 1 + 5 的一部分：付与链随关键帧变化，并与手推的解析解一致。"""

    @classmethod
    def setUpClass(cls):
        cls.model = os.path.join(FIXTURES, "append-chain.pmx")
        cls.motion = os.path.join(FIXTURES, "append-chain.vmd")
        cls.inspect = inspect_json(cls.model, cls.motion)
        cls.bone_keys, cls.ik_keys = read_vmd(cls.motion)
        cls.path, cls.proc = dump_bones(cls.model, "t04_append.jsonl", cls.motion, 0, 20)
        cls.by_frame = samples_by_frame(read_jsonl(cls.path))
        cls.names = [bone["name"] for bone in cls.inspect["bones"]]

    def test_fixture_motion_really_drives_the_model(self):
        """样机 VMD 用的是 PMX 原名：付与链必须真的被驱动（这条曾经是错的，现在是硬断言）。"""
        driven = [bone for bone in self.inspect["motion"]["bone_tracks"]
                  if bone["bone_name"] in self.names]
        self.assertEqual([bone["bone_name"] for bone in driven], ["親"])
        self.assertEqual(driven[0]["keyframe_count"], 2)

    def test_matches_hand_derived_analytic_solution(self):
        """★ 按票 18 的**右键归属**重推 ★：帧 0..20 × 5 骨都必须与手推解析解一致。

        容差 1e-4 = float32 求值 + 贝塞尔反解残差；重推后实测最差 **1.99e-07**。
        反证（同一条用例里现算）：把同一份手推解换成**左键归属**（票 18 之前的错误前提），
        最大差 **0.1321 @ frame 7** —— 所以这条断言真的在测「这一段用哪一端的曲线」：
        实现若退回左键，它立刻红（票 18 的作者在自己的口径下实测 0.01732，见票面）。
        """
        worst = (0.0, None)
        for frame in range(0, 21):
            expected = append_chain_expected(self.bone_keys, frame)
            got = self.by_frame[frame]
            for index, want in enumerate(expected):
                deviation = max_abs_diff(got[self.names[index]], want)
                if deviation > worst[0]:
                    worst = (deviation, (frame, self.names[index]))
                self.assertLessEqual(deviation, ANALYTIC_TOL,
                                     "frame %d bone %s" % (frame, self.names[index]))
        # 「还能红」的证据：左键归属的期望值与实际输出必须有可测的差距。
        left_worst = max(
            max_abs_diff(self.by_frame[frame][self.names[index]],
                         append_chain_expected(self.bone_keys, frame, side="left")[index])
            for frame in range(0, 21) for index in range(5))
        self.assertGreater(left_worst, 1e-3,
                           "左键归属的解析解必须与右键的显著不同，否则这条断言测不出归属（实测 %g）" % left_worst)
        self.assertLessEqual(worst[0], ANALYTIC_TOL,
                             "重推后最差残差 %g @ %s" % (worst[0], worst[1]))

    def test_frame_20_is_hand_computable(self):
        """关键帧上手算（cos30=0.8660254 …）：付与率把父骨旋转按 0.6 / 0.35 传下去。"""
        got = self.by_frame[20]
        cos30, sin30 = math.cos(math.radians(30)), math.sin(math.radians(30))
        cos48, sin48 = math.cos(math.radians(48)), math.sin(math.radians(48))
        cos543, sin543 = math.cos(math.radians(54.3)), math.sin(math.radians(54.3))
        expect = {
            "全ての親": mat4_trs((0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0)),
            "親": [1, 0, 0, 0, 0, cos30, -sin30, -0.5, 0, sin30, cos30, 0.5, 0, 0, 0, 1],
            "回転付与子": [1, 0, 0, 0, 0, cos48, -sin48, -0.0669873, 0, sin48, cos48, 0.75, 0, 0, 0, 1],
            "移動付与子": [1, 0, 0, 0, 0, cos543, -sin543, 0.267578, 0, sin543, cos543, 1.121572, 0, 0, 0, 1],
        }
        for name, want in expect.items():
            self.assertLessEqual(max_abs_diff(got[name], want), 1e-5, name)
        # 第 5 根骨：局部只有静止偏移 (0, 0.5, 0)，旋转跟着父骨（54.3°）
        self.assertAlmostEqual(rotation_angle_of(got["abcd日本語ですテスト"]), 54.3, delta=1e-4)
        base = got["移動付与子"]
        expected_child = [base[0], base[1], base[2], base[3] + 0.0,
                          base[4], base[5], base[6], base[7] + 0.5 * math.cos(math.radians(54.3)),
                          base[8], base[9], base[10], base[11] + 0.5 * math.sin(math.radians(54.3)),
                          0, 0, 0, 1]
        self.assertLessEqual(max_abs_diff(got["abcd日本語ですテスト"], expected_child), 1e-5)

    def test_append_ratio_scales_the_parent_rotation(self):
        got = self.by_frame[20]
        parent = rotation_angle_of(got["親"])
        rotate_child = rotation_angle_of(got["回転付与子"])
        move_child = rotation_angle_of(got["移動付与子"])
        self.assertAlmostEqual(parent, 30.0, delta=1e-3)
        self.assertAlmostEqual(rotate_child - parent, 0.6 * 30.0, delta=1e-3)
        self.assertAlmostEqual(move_child - rotate_child, 0.35 * 0.6 * 30.0, delta=1e-3)

    def test_truncated_long_bone_name_is_never_driven(self):
        """20 字节的骨名在 VMD 里被截断到 15 字节 → 任何 VMD 都引用不到它（票 02 的显式边界）。"""
        def rotation_only(m):
            return [m[0], m[1], m[2], m[4], m[5], m[6], m[8], m[9], m[10]]

        for frame in (0, 10, 20):
            got = self.by_frame[frame]
            # 旋转完全跟随父骨（它没有自己的动画/付与），平移只多了静止偏移
            self.assertLessEqual(
                max_abs_diff(rotation_only(got["abcd日本語ですテスト"]), rotation_only(got["移動付与子"])), 1e-5)
            # 平移 = 父骨平移 + 父骨旋转作用在静止偏移 (0, 0.5, 0) 上
            parent = got["移動付与子"]
            offset = (0.0, 0.5, 0.0)
            expected = tuple(parent[3 + 4 * row] + sum(parent[4 * row + col] * offset[col] for col in range(3))
                             for row in range(3))
            self.assertLessEqual(
                max(abs(a - b) for a, b in zip(mat4_translation(got["abcd日本語ですテスト"]), expected)), 1e-5)

    def test_evaluation_matches_the_right_key_curves_in_the_real_block_layout(self):
        """★ 改名（原 test_reader_keeps_z_and_rotation_bezier_x1）★
        原名说的是 reader，断言其实落在**求值结果**上，而且期望值建在"左键归属"这个错误前提上
        （票 18 作废的就是它）。现在这条用例把两件事一起钉住，并且**两条都能红**：

        * **布局**（票 10）：64 字节块的 4 条曲线在块起点 0/16/32/48、块内 stride 4；
          nanoem/saba 的转置读法（只读前 16 字节按 stride 1 取列）会把平移 Z 与旋转的 x1 读成填充 0。
        * **归属**（票 18）：取的是区间**右端点（目标键）**的曲线。

        非空前提：样机的这一段在 Z / 旋转通道上本来就是非默认曲线，而且两端键的曲线**不同**
        —— 不然"用哪一端的曲线"根本看不出来。
        """
        frame = 5
        got = self.by_frame[frame][self.names[1]]
        parent_keys = [k for k in self.bone_keys if k["name"] == "親".encode("cp932")]
        self.assertEqual([k["frame"] for k in parent_keys], [0, 20])
        k0, k1 = parent_keys
        # (a) 前提不是空的：Z 与旋转通道非默认，且两端键的曲线不同
        for channel, label in ((2, "Z"), (3, "旋转")):
            # 起作用的是**右端点**（票 18）那条曲线：它必须非默认，且与左端点不同 ——
            # 否则这一段既测不出归属（两端同解）也测不出布局（默认块下两种读法在 Z/旋转上都读到 0）。
            self.assertNotEqual(k1["curves_read"][channel], DEFAULT_CURVES[channel],
                                "%s 通道（右端点键）的曲线应当是样机里的非默认曲线" % label)
            self.assertNotEqual(k0["curves_read"][channel], k1["curves_read"][channel],
                                "%s 通道两端键的曲线必须不同（否则归属不可判）" % label)
        # (b) 求值结果 == 用**真实布局**读出来的**右端点**曲线的手推解
        right_expect = append_chain_expected(self.bone_keys, frame)                 # 右键 + 真实布局
        self.assertLessEqual(max_abs_diff(got, right_expect[1]), ANALYTIC_TOL)
        # (c) 能红，两条分别对应两个前提：
        #     ① 归属退回左键 -> 同一份手推解差 0.0931（票 18 作者实测）；
        #     ② 布局退回转置读法（saba/nanoem 那套）-> 曲线不同，结果也必然不同。
        left_expect = append_chain_expected(self.bone_keys, frame, side="left")
        self.assertGreater(max_abs_diff(got, left_expect[1]), 1e-3,
                           "左键归属必须给出不同的结果，否则这条断言测不出归属")
        transposed_expect = append_chain_expected(self.bone_keys, frame, "curves_transposed")
        self.assertGreater(max_abs_diff(got, transposed_expect[1]), 1e-3,
                           "转置读法必须给出不同的结果，否则这条断言测不出布局")
        # 两个读法本身也必须在 Z / 旋转通道上不同（上面两条反证的前提）
        self.assertNotEqual(k1["curves_transposed"][2], k1["curves_read"][2])
        self.assertNotEqual(k1["curves_transposed"][3], k1["curves_read"][3])


# ---------------------------------------------------------------- 验收 2：单腿 IK

class SingleLegIkTest(unittest.TestCase):
    """单腿 IK：末端（左足首）到达 IK 骨（左足ＩＫ）的位置；容差与理由见断言注释。"""

    TOL = 1e-3   # MMD 里 1 单位 ≈ 8cm → 1e-3 ≈ 0.08mm；实测最差 ~2e-4（见下方断言）

    @classmethod
    def setUpClass(cls):
        cls.model = os.path.join(FIXTURES, "single-leg-ik.pmx")
        cls.motion = os.path.join(FIXTURES, "single-leg-ik.vmd")
        cls.inspect = inspect_json(cls.model, cls.motion)
        cls.names = [bone["name"] for bone in cls.inspect["bones"]]
        cls.path, cls.proc = dump_bones(cls.model, "t04_ik.jsonl", cls.motion, 0, 30)
        cls.by_frame = samples_by_frame(read_jsonl(cls.path))
        cls.ik_bone = next(bone for bone in cls.inspect["bones"] if bone["ik"]["enabled"])
        cls.ik_keys = next(track for track in cls.inspect["motion"]["ik_tracks"]
                           if track["bone_name"] == cls.ik_bone["name"])

    def test_vmd_ik_keys_are_honoured(self):
        keys = self.ik_keys["keyframes"]
        self.assertEqual([key["frame"] for key in keys], [0, 15, 30])
        self.assertEqual([key["enabled"] for key in keys], [False, True, False])

    def test_effector_reaches_the_goal_where_ik_is_enabled(self):
        worst = 0.0
        for frame in range(15, 30):
            got = self.by_frame[frame]
            ankle = mat4_translation(got["左足首"])
            goal = mat4_translation(got[self.ik_bone["name"]])
            distance = math.dist(ankle, goal)
            worst = max(worst, distance)
        # 样机是「hip→knee→ankle 两条 0.33/0.34 的连杆」，目标在可达范围内；
        # 40 次迭代 × 单位角度限制 2rad 足够收敛，实测最差残差 ~2e-4（见 Comments 的数字）。
        self.assertLessEqual(worst, self.TOL, "最差残差 %.3g" % worst)

    def test_ik_chain_is_fk_where_the_vmd_disables_ik(self):
        for frame in list(range(0, 15)) + [30]:
            got = self.by_frame[frame]
            for name in ("左足", "左ひざ", "左足首"):
                self.assertLess(rotation_angle_of(got[name]), 1e-3, "frame %d %s" % (frame, name))

    def test_knee_respects_the_model_angle_limit(self):
        """左ひざ的限位是 (-π,0,0)..(-0.0087,0,0)：局部旋转必须是纯 X 旋转，且落在盒子里。"""
        lower, upper = self.ik_bone["ik"]["joints"][0]["lower_limit"], self.ik_bone["ik"]["joints"][0]["upper_limit"]
        for frame in range(15, 30):
            got = self.by_frame[frame]
            hip, knee = got["左足"], got["左ひざ"]
            # local = inverse(hip_world) * knee_world（刚体逆）
            rot_hip = [[hip[0], hip[1], hip[2]], [hip[4], hip[5], hip[6]], [hip[8], hip[9], hip[10]]]
            rot_knee = [[knee[0], knee[1], knee[2]], [knee[4], knee[5], knee[6]], [knee[8], knee[9], knee[10]]]
            transpose = [[rot_hip[c][r] for c in range(3)] for r in range(3)]
            local = [[sum(transpose[r][k] * rot_knee[k][c] for k in range(3)) for c in range(3)] for r in range(3)]
            self.assertLess(abs(local[0][1]), 1e-4, "frame %d: 局部旋转有 Y/Z 分量" % frame)
            self.assertLess(abs(local[0][2]), 1e-4)
            self.assertLess(abs(local[1][0]), 1e-4)
            self.assertLess(abs(local[2][0]), 1e-4)
            angle = math.atan2(local[2][1], local[1][1])
            self.assertGreaterEqual(angle, lower[0] - 1e-4)
            self.assertLessEqual(angle, upper[0] + 1e-4)

    def test_chain_actually_moved(self):
        rest = mat4_translation(self.by_frame[0]["左足首"])
        moved = mat4_translation(self.by_frame[20]["左足首"])
        self.assertGreater(math.dist(rest, moved), 0.1)


# ---------------------------------------------------------------- 验收 3：IK 参数取自模型

def local_x_angle(parent_world, child_world):
    """child 在 parent 局部系里的旋转（只取绕 X 的分量，度）。两骨都是刚体，旋转部分足够。"""
    rot_parent = [[parent_world[0], parent_world[1], parent_world[2]],
                  [parent_world[4], parent_world[5], parent_world[6]],
                  [parent_world[8], parent_world[9], parent_world[10]]]
    rot_child = [[child_world[0], child_world[1], child_world[2]],
                 [child_world[4], child_world[5], child_world[6]],
                 [child_world[8], child_world[9], child_world[10]]]
    transpose = [[rot_parent[c][r] for c in range(3)] for r in range(3)]
    local = [[sum(transpose[r][k] * rot_child[k][c] for k in range(3)) for c in range(3)] for r in range(3)]
    return math.degrees(math.atan2(local[2][1], local[1][1]))


def leg_ik_model(name, knee_lower_x, knee_upper_x, loop, angle_limit, ik_bone_name="ik"):
    bones = [
        PmxBone("root", -1, (0.0, 0.0, 0.0)),
        PmxBone("hip", 0, (0.0, 0.75, 0.0)),
        PmxBone("knee", 1, (0.0, 0.42, 0.0)),
        PmxBone("ankle", 2, (0.0, 0.08, 0.0)),
        PmxBone("toe", 3, (0.0, 0.02, 0.15)),
        PmxBone(ik_bone_name, 0, (0.0, 0.75, 0.0), flags=PMX_FLAG_IK | PMX_FLAG_ROTATABLE | PMX_FLAG_MOVABLE,
                ik_target=3, ik_loop=loop, ik_limit=angle_limit,
                ik_links=[(2, True, (knee_lower_x, 0.0, 0.0), (knee_upper_x, 0.0, 0.0)),
                          (1, False, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0))]),
    ]
    path = os.path.join(BUILD, "t04_ikparam_%s.pmx" % name)
    write_pmx(path, bones, vertices=[((0.0, 1.0, 0.0), 0, [(0, 1.0)])], triangles=[(0, 0, 0)],
              model_name="ikparams")
    return path


class IkModelParameterTest(unittest.TestCase):
    """验收 3：IK 的迭代次数与轴限制取自模型 —— 两个只差一个字段的 PMX 求值结果不同。"""

    @classmethod
    def setUpClass(cls):
        # 所有变体共用一份动作：IK 骨被平移推走（单个关键帧 → 取键值，不含插值噪声）
        cls.motion = write_vmd("t04_ikparam.vmd", "ikparams", bone_keys=[
            ("ik", 0, (0.1, -0.3, 0.25), (0.0, 0.0, 0.0, 1.0), DEFAULT_CURVES),
        ])
        cls.variants = {
            "base": leg_ik_model("base", -math.pi, -0.0087, 40, 2.0),
            "mirrored": leg_ik_model("mirrored", 0.0087, math.pi, 40, 2.0),
            "loop1": leg_ik_model("loop1", -math.pi, -0.0087, 1, 0.05),
            "loop40": leg_ik_model("loop40", -math.pi, -0.0087, 40, 0.05),
            "loop1_biglimit": leg_ik_model("loop1_biglimit", -math.pi, -0.0087, 1, 2.0),
        }
        cls.residual = {}
        cls.angle = {}
        cls.hip_angle = {}
        for name, model in cls.variants.items():
            path, _ = dump_bones(model, "t04_ikparam_%s.jsonl" % name, cls.motion, 0, 0)
            got = samples_by_frame(read_jsonl(path))[0]
            cls.residual[name] = math.dist(mat4_translation(got["ankle"]), mat4_translation(got["ik"]))
            cls.angle[name] = local_x_angle(got["hip"], got["knee"])
            cls.hip_angle[name] = local_x_angle(got["root"], got["hip"])

    def test_baseline_reaches_the_goal(self):
        self.assertLessEqual(self.residual["base"], 1e-3)

    def test_mirrored_knee_limit_comes_from_the_model(self):
        """同一份动作、同一个求解器，只把膝盖限位盒镜像 → 膝盖往另一侧弯、末端落在别处。"""
        # 膝盖的局部旋转必须落在模型写的限位盒里（base 是负向弯，mirrored 是正向弯）
        self.assertLessEqual(self.angle["base"], -0.5)
        self.assertLessEqual(self.angle["base"], -0.0087 + 1e-6)
        self.assertGreaterEqual(self.angle["mirrored"], 0.0087 - 1e-6)
        # 同一目标、同一条链，限位盒镜像后是 IK 的另一个解：膝盖弯向另一侧、髋角也不同
        self.assertGreater(abs(self.angle["base"] - self.angle["mirrored"]), 10.0)
        self.assertGreater(abs(self.hip_angle["base"] - self.hip_angle["mirrored"]), 1.0)
        self.assertLessEqual(self.residual["mirrored"], 1e-3)

    def test_iteration_count_comes_from_the_model(self):
        self.assertGreater(self.residual["loop1"], 10 * self.residual["loop40"])
        self.assertLessEqual(self.residual["loop40"], 1e-3)

    def test_unit_angle_limit_comes_from_the_model(self):
        # 同样只迭代 1 次，单位角度限制 0.05 vs 2.0 的结果必须不同
        self.assertGreater(abs(self.residual["loop1"] - self.residual["loop1_biglimit"]), 1e-3)
        self.assertLess(self.residual["loop1_biglimit"], self.residual["loop1"])


# ---------------------------------------------------------------- 票 44/45：单向盒外的折回规则

# 链的形状（leg_ik_model 的静置原点是**绝对**坐标）：髋 (0,0.75,0) → 膝 (0,0.42,0) → 踝 (0,0.08,0)，
# 即「膝→踝」方向是 −Y（腿朝下）；膝（k=0）带**单向**盒 X ∈ [-180°, -0.5°]（只有负角可行），髋（k=1）自由。
# 目标取在膝的静置点 + 0.6·(0, −cos30°, −sin30°)（YZ 平面内）⇒
#   cross(膝→踝, 膝→目标) = cross((0,−1,0), (0,−cos30°,−sin30°)) = +X 且夹角 = 30°
# ⇒ 第 0 步申请的正是「绕铰链轴 **+30°**」，它落在单向盒**外**那一半。
# 折回规则（票 45 / ADR-0011 补记 6）：**关于被越过的那条盒面反射** value = 2·face − value
#   ⇒ 上界 face = −0.0087 rad 时：膝角 = −(30.0 + 2×0.498473°) = **−30.9969466°**（票 44 的"关于 0 取反"
#     会读到 −30.0°、夹到盒面会读到 −0.4985° —— 两者都不是 MMD 的停点：折回偏移是由 MMD 停点反解出来的）。
REQUEST_ANGLE_DEG = 30.0
ONE_SIDED_KNEE_BOX = (-math.pi, -0.0087)     # 与 leg_ik_model("base", …) 同一个单向盒
# 折回偏移 = 2×|被越过的那条盒面|（本用例里那条面是上界 −0.0087 rad）
FOLD_OFFSET_DEG = 2.0 * math.degrees(-ONE_SIDED_KNEE_BOX[1])
# 第二条盒面：用来钉住"折回是**关于面**的"，不是"−请求角 + 常量"（上界 −10° ⇒ 折回 +30° 应得 −50°）
WIDE_FACE_KNEE_BOX_UPPER_DEG = 10.0


def one_sided_goal_motion(path="t44_one_sided_box.vmd"):
    """目标 = 膝的静置原点 (0,0.42,0) + 0.6·(0, −cos30°, −sin30°)（写成 ik 骨的键位移）。"""
    dy = -0.6 * math.cos(math.radians(REQUEST_ANGLE_DEG))
    dz = -0.6 * math.sin(math.radians(REQUEST_ANGLE_DEG))
    # ik 骨的静置原点是 (0, 0.75, 0) ⇒ 键位移 = 目标 − (0,0.75,0)
    return write_vmd(path, "ikparams", bone_keys=[
        ("ik", 0, (0.0, -0.33 + dy, dz), (0.0, 0.0, 0.0, 1.0), DEFAULT_CURVES),
    ])


class IkOneSidedBoxMirrorTest(unittest.TestCase):
    """票 44/45 / ADR-0011 补记 5+6：申请角落在**单向盒外那一半**时**关于被越过的那条盒面反射**
    （value = 2·face − value，反射后仍越界才夹取）—— 票 44 的"关于 0 取反"、以及更早的"夹到盒面"都不是 MMD 的停点。

    ★ 反证（两条，都必须红）★
      1. 把折回改回三句纯 clampf ⇒ angle["one_sided"] 读到**盒面 −0.4985°** ⇒ 红；
      2. 把折回改回票 44 的"关于 0 取反"（−value）⇒ angle["one_sided"] 读到 **−30.0°**（差 0.9969° ≫ delta 0.01）
         且 angle["wide_face"] 读到 **−30.0°** 而不是 −50.0° ⇒ 红。
    """

    @classmethod
    def setUpClass(cls):
        cls.motion = one_sided_goal_motion()
        cls.models = {
            # 单向盒：申请 +30° 在盒外、盒面在上界 ⇒ 这一格测「折回偏移 = 2×盒面」
            "one_sided": leg_ik_model("t45_one_sided", ONE_SIDED_KNEE_BOX[0], ONE_SIDED_KNEE_BOX[1], 1, 2.0),
            # 同一个盒的镜像：申请 +30° 本来就在盒内 ⇒ 这一格是「申请角多大」的正控
            "mirrored_box": leg_ik_model("t44_mirrored_box", 0.0087, math.pi, 1, 2.0),
            # 换一条盒面（上界 −10°）⇒ 折回 +30° 应得 2·(−10°) − 30° = −50°（"关于 0 取反"仍会给 −30°）
            "wide_face": leg_ik_model("t45_wide_face", -math.pi,
                                      -math.radians(WIDE_FACE_KNEE_BOX_UPPER_DEG), 1, 2.0),
        }
        cls.angle = {}
        cls.residual = {}
        for name, model in cls.models.items():
            path, _ = dump_bones(model, "t44_one_sided_%s.jsonl" % name, cls.motion, 0, 0)
            got = samples_by_frame(read_jsonl(path))[0]
            cls.angle[name] = local_x_angle(got["hip"], got["knee"])
            cls.residual[name] = math.dist(mat4_translation(got["ankle"]), mat4_translation(got["ik"]))

    def test_the_request_itself_is_plus_thirty_degrees(self):
        """正控（防呆）：盒镜像成 [+0.5°, 180°] 时同一个申请角在盒内 ⇒ 膝角 = +30.0°。"""
        print("T44 one-sided box mirror: raw request = %.6f deg (mirrored box), "
              "one-sided box => %.6f deg, residual one-sided = %.9g"
              % (self.angle["mirrored_box"], self.angle["one_sided"], self.residual["one_sided"]))
        self.assertAlmostEqual(self.angle["mirrored_box"], REQUEST_ANGLE_DEG, delta=0.01)

    def test_a_request_on_the_outside_half_is_folded_not_clamped(self):
        """申请 +30° 越过单向盒 [-180°, -0.498473°] 的上界 ⇒ 折回 = 2·(−0.498473°) − 30° = −30.9969466°。"""
        # 仍然受盒约束（在盒内）；夹到盒面会读到 −0.498473°，离 −30.9969466° 差 30.5°
        self.assertLessEqual(self.angle["one_sided"], -1.0,
                             "膝角 %.6f 度贴在盒面上 —— 申请角被夹取而不是折回" % self.angle["one_sided"])
        expected = -(REQUEST_ANGLE_DEG + FOLD_OFFSET_DEG)
        self.assertAlmostEqual(self.angle["one_sided"], expected, delta=0.01,
                               msg="膝角应当是 2·盒面 − 申请角 = %.6f 度（关于被越过的面折回），实得 %.6f 度"
                                   % (expected, self.angle["one_sided"]))

    def test_the_fold_is_about_the_face_not_a_constant_shift(self):
        """换一条盒面（上界 −10°）：折回 +30° 必须是 −50.0°，而不是"−30° − 常量"或"−30°"。"""
        expected = -(REQUEST_ANGLE_DEG + 2.0 * WIDE_FACE_KNEE_BOX_UPPER_DEG)
        print("T45 fold: one-sided face %.6f deg -> knee %.6f deg (expect %.6f) | wide face -> knee %.6f deg (expect %.6f)"
              % (-math.degrees(ONE_SIDED_KNEE_BOX[1]), self.angle["one_sided"],
                 -(REQUEST_ANGLE_DEG + FOLD_OFFSET_DEG), self.angle["wide_face"], expected))
        self.assertAlmostEqual(self.angle["wide_face"], expected, delta=0.01,
                               msg="上界 −%.0f° 的盒上折回 +%.1f° 应当是 2·(−%.0f°) − %.1f° = %.1f°，实得 %.6f 度"
                                   % (WIDE_FACE_KNEE_BOX_UPPER_DEG, REQUEST_ANGLE_DEG,
                                      WIDE_FACE_KNEE_BOX_UPPER_DEG, REQUEST_ANGLE_DEG, expected,
                                      self.angle["wide_face"]))


# ---------------------------------------------------------------- 验收 4：变形层级

def layer_model(name, layer_a, layer_b):
    """D(0) → A(1) → B(2) 的层次链；A、B 都只做旋转付与。

    A 付与 D（0.5），B 付与 A（0.5）。层次顺序是 D→A→B（= 下标顺序），
    但变形层级可以让 A/B 的**求值顺序**反过来：层级小的先算。
    """
    bones = [
        PmxBone("D", -1, (0.0, 0.0, 0.0)),
        PmxBone("A", 0, (0.0, 1.0, 0.0), layer=layer_a,
                flags=PMX_FLAG_APPEND_ROTATE, append_parent=0, append_ratio=0.5),
        PmxBone("B", 1, (0.0, 2.0, 0.0), layer=layer_b,
                flags=PMX_FLAG_APPEND_ROTATE, append_parent=1, append_ratio=0.5),
    ]
    path = os.path.join(BUILD, "t04_layer_%s.pmx" % name)
    write_pmx(path, bones, vertices=[((0.0, 1.0, 0.0), 0, [(0, 1.0)])], triangles=[(0, 0, 0)],
              model_name="layers")
    return path


class DeformLayerOrderTest(unittest.TestCase):
    """验收 4：deform_layer 小的先求值（哪怕它与父子顺序相反）。"""

    @classmethod
    def setUpClass(cls):
        cls.motion = write_vmd("t04_layer.vmd", "layers", bone_keys=[
            ("D", 0, (0.0, 0.0, 0.0), (math.sin(math.radians(15)), 0.0, 0.0, math.cos(math.radians(15))),
             DEFAULT_CURVES),
        ])
        cls.models = {
            # 付与链是 D→A→B，但层级说 B(2) 先于 A(5)：B 付与时 A 的付与值还是单位阵
            "reversed": layer_model("reversed", 5, 2),
            # 层级与付与链同向：A(2) 先算，B(5) 看得到 A 的付与结果
            "chain": layer_model("chain", 2, 5),
        }
        cls.angle = {}
        for name, model in cls.models.items():
            path, _ = dump_bones(model, "t04_layer_%s.jsonl" % name, cls.motion, 0, 0)
            got = samples_by_frame(read_jsonl(path))[0]
            cls.angle[name] = (rotation_angle_of(got["A"]), rotation_angle_of(got["B"]))

    def test_parent_append_is_independent_of_layer_order(self):
        for name in self.models:
            self.assertAlmostEqual(self.angle[name][0], 45.0, delta=1e-3, msg=name)

    def test_child_follows_the_deform_layer_order(self):
        # 反转层级：B 在 A 之前求值 → B 的付与源是单位阵 → B 的局部旋转是单位阵 → B 跟随 A 的最终姿态
        self.assertAlmostEqual(self.angle["reversed"][1], 45.0, delta=1e-3)
        # 与付与链同向：B 拿到 A 的付与旋转（15°）的一半 → 世界角 45 + 7.5
        self.assertAlmostEqual(self.angle["chain"][1], 52.5, delta=1e-3)
        self.assertGreater(abs(self.angle["reversed"][1] - self.angle["chain"][1]), 1.0)


# ---------------------------------------------------------------- 验收 5：物理之后变形

def after_physics_model(name, after_physics):
    """K(0) 出动画；P(2) 付与 K（0.5）→ 15°；C(1) 付与 P（1.0）。

    C 的下标比 P 小，所以「物理之前」那一遍里 C 先于 P 求值：
      * C 带 deform_after_physics：它走第二遍，那时 P 的付与已经算好 → C 看到 15°
      * C 不带该标记：它走第一遍（先于 P）→ C 看到的 P 付与还是单位阵 → C 是 0°
    """
    bones = [
        PmxBone("K", -1, (0.0, 0.0, 0.0)),
        PmxBone("C", -1, (0.0, 0.0, 0.0),
                flags=PMX_FLAG_APPEND_ROTATE | (PMX_FLAG_AFTER_PHYSICS if after_physics else 0),
                append_parent=2, append_ratio=1.0),
        PmxBone("P", 0, (0.0, 1.0, 0.0), flags=PMX_FLAG_APPEND_ROTATE, append_parent=0, append_ratio=0.5),
    ]
    path = os.path.join(BUILD, "t04_after_%s.pmx" % name)
    write_pmx(path, bones, vertices=[((0.0, 1.0, 0.0), 0, [(0, 1.0)])], triangles=[(0, 0, 0)],
              model_name="afterphysics")
    return path


class DeformAfterPhysicsTest(unittest.TestCase):
    """验收 5：deform_after_physics 的骨骼确实在第二遍被求值（两遍顺序真的分开跑）。"""

    @classmethod
    def setUpClass(cls):
        cls.motion = write_vmd("t04_after.vmd", "afterphysics", bone_keys=[
            ("K", 0, (0.0, 0.0, 0.0), (math.sin(math.radians(15)), 0.0, 0.0, math.cos(math.radians(15))),
             DEFAULT_CURVES),
        ])
        cls.angle = {}
        for name, flag in (("after", True), ("before", False)):
            model = after_physics_model(name, flag)
            path, _ = dump_bones(model, "t04_after_%s.jsonl" % name, cls.motion, 0, 0)
            got = samples_by_frame(read_jsonl(path))[0]
            cls.angle[name] = {bone: rotation_angle_of(got[bone]) for bone in ("K", "P", "C")}

    def test_parent_append_is_computed_in_the_first_pass(self):
        for name in self.angle:
            self.assertAlmostEqual(self.angle[name]["P"], 45.0, delta=1e-3, msg=name)

    def test_after_physics_bone_sees_the_first_pass_append(self):
        self.assertAlmostEqual(self.angle["after"]["C"], 15.0, delta=1e-3)

    def test_without_the_flag_the_same_bone_is_evaluated_before_its_append_parent(self):
        self.assertAlmostEqual(self.angle["before"]["C"], 0.0, delta=1e-3)
        self.assertGreater(abs(self.angle["after"]["C"] - self.angle["before"]["C"]), 1.0)


# ---------------------------------------------------------------- 蒙皮（票面：可调用、有测试即可）

# 票 07 t07b2 的改正：蒙皮矩阵是 **骨骼世界矩阵 × bind 逆**
# （saba/src/Saba/Model/MMD/PMXModel.cpp:289 `m_transforms[i] = GetGlobalTransform() * GetInverseInitTransform()`）。
# 这里原来的期望值是**自证**的：按「世界矩阵直接乘顶点」手算，而测试顶点又正好落在骨骼原点上，
# 两处一起错也看不出来 —— 真资产 hutao.pmx 上游这个错会让 18609/18609 = 100% 的顶点被自己的骨骼
# 静置原点挪走（平均 12.76、最大 17.51，模型高约 20 单位），而合成用例照样"通过"。
# 现在期望值**独立**算：先减骨骼原点（= bind 逆）、再转、再加回来。
def skin_point(point, bone_origin, angle_deg_x):
    """手算：骨骼绕**自己的原点**转 angle_deg_x 度时，模型空间顶点 point 的去向。

    等价于蒙皮矩阵 T(origin) · Rx(angle) · T(-origin) 作用在 point 上。
    """
    c = math.cos(math.radians(angle_deg_x))
    s = math.sin(math.radians(angle_deg_x))
    local = tuple(point[i] - bone_origin[i] for i in range(3))
    rotated = (local[0], c * local[1] - s * local[2], s * local[1] + c * local[2])
    return tuple(rotated[i] + bone_origin[i] for i in range(3))


def skinning_model():
    """B0 静止在原点；B1 在 B0 上方、绕自己的原点 (0,1,0) 转 30°；B2/B3 是纯平移且没有动画的骨头。

    顶点分两组（每种权重各来一份，好把「bind 逆有没有乘」两边的行为都钉住）：
      p0 = (0, 1, 0)         **正好落在 B1 的原点上** → 正确蒙皮下它一步都不该动
                             （老实现会把它挪到 (0, 1.6495, 0.375)，那正是当年自证用例锁住的行为）
      p1 = (0.2, 1.3, -0.4)  离开原点 → 让蒙皮矩阵在数值上看得出来
    每组的四种权重：
      v0 BDEF1 只挂 B0                 → 期望 p
      v1 BDEF2 B0 0.25 + B1 0.75       → 0.25*p + 0.75*S1(p)
      v2 BDEF4 B0/B1/B2/B3 = .5/.25/.125/.125（B0/B2/B3 没有动画 → 它们的蒙皮矩阵是单位阵）
      v3 SDEF  B0 0.5 + B1 0.5         → 票 14 的真实球面形变；本样机 C/R0/R1 = 0（**退化参数**，
                                         期望值见 degenerate_sdef_expected()，不是 BDEF2）
    """
    bones = [
        PmxBone("B0", -1, (0.0, 0.0, 0.0)),
        PmxBone("B1", 0, (0.0, 1.0, 0.0)),
        PmxBone("B2", 0, (1.0, 0.0, 0.0)),
        PmxBone("B3", 0, (0.0, 0.0, 1.0)),
    ]
    weights = [
        (0, [(0, 1.0)]),
        (1, [(0, 0.25), (1, 0.75)]),
        (2, [(0, 0.5), (1, 0.25), (2, 0.125), (3, 0.125)]),
        (3, [(0, 0.5), (1, 0.5)]),
    ]
    vertices = [(point, skin_type, w) for point in ((0.0, 1.0, 0.0), (0.2, 1.3, -0.4))
                for skin_type, w in weights]
    path = os.path.join(BUILD, "t04_skinning.pmx")
    write_pmx(path, bones, vertices=vertices, triangles=[(0, 1, 2)], model_name="skinning")
    return path


def degenerate_sdef_expected(point, angle_deg_x=30.0):
    """**退化参数**（C=R0=R1=0）的 SDEF 期望值 —— 解析手推，不是把公式再实现一遍。

    推导（票 14 的实现 + saba PMXModel.cpp:396-410 / :1032-1056）：
      C=R0=R1=0、w0=w1=0.5 ⇒ 读入变换给 rw = R0*w0 + R1*w1 = 0、
      R0' = C + R0 - rw = 0、R1' = 0、cr0 = (C + R0')/2 = 0、cr1 = 0；
      运行期 p' = rot·(p - C) + (M0·cr0)·w0 + (M1·cr1)·w1 的后两项于是退化成
      **蒙皮矩阵的平移列**（M·(0,0,0,1) 就是 M 的平移），即 0.5·t0 + 0.5·t1：
        t0 = B0 的平移 = 0（B0 没有动画 ⇒ 蒙皮矩阵是单位阵）；
        t1 = B1 的平移 = origin1 - Rx(30°)·origin1 = (0, 1 - cos30°, -sin30°)；
        rot = slerp(单位旋转, Rx(30°), 0.5) = Rx(15°)。
      ⇒ p' = Rx(15°)·p + 0.5·(0, 1 - cos30°, -sin30°)。

    ★ 这是**退化输入**（真实 SDEF 顶点是 C = 中心、R0 = R1 = 顶点的静置位置），
      它**不构成对 SDEF 语义的验证**；真实语义由
      tests/test_14_sdef_real_spherical_deform.py 的真值锚点承担（票 14）。
      这里只用它钉住「SDEF 不再按 BDEF2 求值」+「退化参数下公式的自洽」。
    """
    rotated = skin_point(point, (0.0, 0.0, 0.0), 0.5 * angle_deg_x)   # rot = Rx(15°)，绕原点
    t1 = (0.0, 1.0 - math.cos(math.radians(angle_deg_x)), -math.sin(math.radians(angle_deg_x)))
    return tuple(rotated[i] + 0.5 * t1[i] for i in range(3))


def expected_skinned(point, angle_deg_x=30.0):
    """四种权重下、手算的蒙皮结果（独立算法，见 skin_point / degenerate_sdef_expected）。"""
    moved = skin_point(point, (0.0, 1.0, 0.0), angle_deg_x)      # B1 的蒙皮矩阵作用在 point 上
    p = point
    return [
        p,                                                          # BDEF1 B0（没有动画 → 单位阵）
        tuple(0.25 * p[i] + 0.75 * moved[i] for i in range(3)),     # BDEF2 0.25/0.75
        tuple(0.5 * p[i] + 0.25 * moved[i] + 0.125 * p[i] + 0.125 * p[i] for i in range(3)),  # BDEF4
        degenerate_sdef_expected(p, angle_deg_x),                   # SDEF（退化参数，见上）
    ]


class SkinningTest(unittest.TestCase):
    """BDEF1/2/4 的逐帧蒙皮顶点必须等于**独立手算**的结果（dump_bones --vertices 的输出）。

    这条用例原来锁的是「世界矩阵直接乘顶点」那个错的行为（自证）；票 07 t07b2 把它改成
    「世界矩阵 × bind 逆」，并补了「落在骨骼原点上的顶点不该动」这条反证式断言。
    """

    @classmethod
    def setUpClass(cls):
        cls.model = skinning_model()
        cls.motion = write_vmd("t04_skinning.vmd", "skinning", bone_keys=[
            ("B1", 0, (0.0, 0.0, 0.0), (math.sin(math.radians(15)), 0.0, 0.0, math.cos(math.radians(15))),
             DEFAULT_CURVES),
        ])
        cls.bones_path, _ = dump_bones(cls.model, "t04_skinning.jsonl", cls.motion, 0, 1)
        cls.verts_path, cls.proc = dump_bones(cls.model, "t04_skinning_verts.jsonl", cls.motion, 0, 1,
                                             extra=["--vertices", os.path.join(BUILD, "t04_skinning_v.jsonl")])
        cls.verts = read_jsonl(os.path.join(BUILD, "t04_skinning_v.jsonl"))

    def test_vertices_output_shape(self):
        self.assertEqual(len(self.verts), 2)
        self.assertEqual(self.verts[0]["frame"], 0)
        self.assertEqual(self.verts[0]["count"], 8)
        self.assertEqual(len(self.verts[0]["v"]), 8)

    def test_bdef_blends_match_hand_computed_values(self):
        """(0,1,0) 组落在 B1 原点上、(0.2,1.3,-0.4) 组离开原点；两组的期望值都是独立手算的。"""
        for offset, point in ((0, (0.0, 1.0, 0.0)), (4, (0.2, 1.3, -0.4))):
            for index, want in enumerate(expected_skinned(point)):
                got = self.verts[0]["v"][offset + index]
                self.assertLessEqual(max(abs(a - b) for a, b in zip(got, want)), 1e-5,
                                     "vertex %d got %s want %s" % (offset + index, got, want))

    def test_rotation_about_a_bone_origin_does_not_move_a_vertex_at_that_origin(self):
        """落在 B1 原点上的顶点在**既有的 BDEF1/2/4 路径**上一步都不该动（B1 是绕自己的原点转的）。

        这条是**反证**：少了 bind 逆的实现会把 v1/v2 挪到 (0, 1.6495, 0.375) 一类的值
        （1.6495 = 0.25*1 + 0.75*(1+cos30)，0.375 = 0.75*sin30），而它看起来仍然"像是转了一下"。
        v3 是 SDEF 顶点：它走的是另一条公式（票 14 已实现真实球面形变），在**本样机的退化参数**
        （C=R0=R1=0）下它不再停在原点，而是 Rx(15°)·p + 0.5·(B1 蒙皮矩阵的平移)
        = (0, 1.0329131, 0.0088191) —— 推导见 degenerate_sdef_expected()。所以这里对 v3 断言
        **那个解析值**（保持 range(4) 的覆盖；少了 bind 逆时它会变成 (0, 1.4659258, 0.2588190)，
        仍然抓得住）。
        """
        expected = [degenerate_sdef_expected((0.0, 1.0, 0.0), 30.0) if index == 3 else (0.0, 1.0, 0.0)
                    for index in range(4)]
        for index, want in enumerate(expected):
            got = self.verts[0]["v"][index]
            self.assertLessEqual(max(abs(a - b) for a, b in zip(got, want)), 1e-5,
                                 "vertex %d moved to %s want %s: the bind inverse is not applied"
                                 % (index, got, want))

    def test_sdef_does_not_fall_back_to_bdef2(self):
        """票 14 落地后：v7（SDEF 0.5/0.5）**不再**等于 BDEF2 的 0.5/0.5 线性混合。

        这条原来是 test_sdef_falls_back_to_bdef2_documented_gap（名字本身编码了那条已记录的缺口）。
        票 14 实现了真实球面形变（saba / mmd_tools 的公式，含读入变换），所以断言反过来：
        必须**不等于**同一份 BDEF2 混合（实测差 0.0463），并且等于 degenerate_sdef_expected() 的解析值。

        ★ 覆盖边界：本样机的 SDEF 顶点是**退化参数**（C=R0=R1=0，见 pmx_bytes()），
          所以这条只钉「没再按 BDEF2 求值」这件事；**SDEF 的真实语义**由
          tests/test_14_sdef_real_spherical_deform.py 的 MMD 真值锚点承担（最大差 7.05e-08）。
        """
        point = (0.2, 1.3, -0.4)
        moved = skin_point(point, (0.0, 1.0, 0.0), 30.0)
        bdef2 = tuple(0.5 * point[i] + 0.5 * moved[i] for i in range(3))
        sdef = self.verts[0]["v"][7]
        deviation = max(abs(a - b) for a, b in zip(sdef, bdef2))
        self.assertGreaterEqual(deviation, 1e-3,
                                "SDEF 顶点又变回 BDEF2 语义了（got %s == BDEF2 %s，差 %.3e）"
                                % (sdef, bdef2, deviation))
        want = degenerate_sdef_expected(point, 30.0)
        self.assertLessEqual(max(abs(a - b) for a, b in zip(sdef, want)), 1e-5,
                             "SDEF got %s want %s（退化参数下的解析期望值）" % (sdef, want))


# ---------------------------------------------------------------- 票 12：键序非单调时的取段

def key_order_model():
    """B 用来观察「骨轨取段」；root→L1→E + ik 用来观察「IK 开关轨取段」。"""
    bones = [
        PmxBone("root", -1, (0.0, 0.0, 0.0)),
        PmxBone("B", 0, (0.0, 1.0, 0.0)),
        PmxBone("L1", 0, (0.0, 1.0, 0.0)),
        PmxBone("E", 2, (0.0, 2.0, 0.0)),   # L1 的下一节（PMX 的 position 是绝对坐标）
        PmxBone("ik", 0, (0.0, 1.0, 0.0),
                flags=PMX_FLAG_IK | PMX_FLAG_ROTATABLE | PMX_FLAG_MOVABLE,
                ik_target=3, ik_loop=40, ik_limit=2.0,
                ik_links=[(2, False, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0))]),
    ]
    path = os.path.join(BUILD, "t12_key_order.pmx")
    write_pmx(path, bones, vertices=[((0.0, 1.0, 0.0), 0, [(0, 1.0)])], triangles=[(0, 0, 0)],
              model_name="keyorder")
    return path


def key_order_motion():
    """键**故意**按文件顺序乱着写：B 的骨轨是 0, 20, 10；IK 开关轨是 0(on), 20(off), 10(off)。"""
    path = os.path.join(BUILD, "t12_key_order.vmd")
    write_vmd(path, "keyorder",
              bone_keys=[("B", 0, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0), DEFAULT_CURVES),
                         ("B", 20, (2.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0), DEFAULT_CURVES),
                         ("B", 10, (10.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0), DEFAULT_CURVES),
                         # IK 骨自己的平移（单键 → 常数）：把它推到 (0.3, 0.5, 0)
                         ("ik", 0, (0.3, -0.5, 0.0), (0.0, 0.0, 0.0, 1.0), DEFAULT_CURVES)],
              ik_keys=[(0, [("ik", True)]), (20, [("ik", False)]), (10, [("ik", False)])])
    return path


class KeyOrderTest(unittest.TestCase):
    """票 12：轨道里的键按**帧号**取段，不按文件顺序。

    反证（负控）：同一个样机同时给了「按文件顺序」的期望值，断言必须**不等于**它。
    端到端这条今天不可能先红：读侧 nanoem 在 nanoem.c:5322 / 5354 / 5480 对骨键、形态键、
    表示枠（IK 开关）键都做了 qsort，所以取样器拿到的永远是升序；这两条用例是 **canary**——
    哪天读侧不再排序（或换成自带解析），它们会立刻抓住。文件顺序本身也在用例里钉住了。
    """

    @classmethod
    def setUpClass(cls):
        cls.model = key_order_model()
        cls.motion = key_order_motion()
        cls.path, _ = dump_bones(cls.model, "t12_key_order.jsonl", cls.motion, 0, 20)
        cls.by_frame = samples_by_frame(read_jsonl(cls.path))
        cls.bone_keys, cls.ik_keys = read_vmd(cls.motion)

    def test_fixture_is_deliberately_out_of_order(self):
        frames = [k["frame"] for k in self.bone_keys if k["name"] == b"B"]
        self.assertEqual(frames, [0, 20, 10])
        self.assertEqual([frame for frame, _ in self.ik_keys], [0, 20, 10])

    def test_bone_track_uses_the_frame_sorted_segment(self):
        got = self.by_frame[15]["B"][3]
        # 排序后：10 → 20，t = 0.5，线性 → 10 + (2-10)*0.5 = 6
        self.assertAlmostEqual(got, 6.0, delta=1e-4)
        # 按文件顺序（0 → 20，t = 0.75）会得到 1.5 —— 必须不是它
        self.assertGreater(abs(got - 1.5), 1e-3, "取样落到了文件顺序那一段")

    def test_ik_switch_track_uses_the_frame_sorted_key(self):
        # 排序后 IK 键是 0=on, 10=off, 20=off → 帧 5 开着、帧 15 关着
        on_angle = rotation_angle_of(self.by_frame[5]["L1"])
        off_angle = rotation_angle_of(self.by_frame[15]["L1"])
        self.assertGreater(on_angle, 1.0, "帧 5 的 IK 应该开着（L1 被解算）")
        self.assertLess(off_angle, 1e-3, "帧 15 的 IK 应该关着（L1 保持不动）")


# ---------------------------------------------------------------- 验收 6：独立 oracle（saba）交叉验证

# 这个类**不用** @skipUnless 装饰器：装饰器在 import 时求值，那样「显式指定却缺」会变成
# 模块级错误，而不是一条点名的失败。改成 setUp() 调 saba_oracle_paths()：
# skip 时理由来自 vendor_refs（缺哪一份 + 全部候选 + 取回命令），红时也是一条点名失败。

SABA_INTERPOLATION_NOTE = (
    "saba 有两个**它自己的**偏差，所以它不是通用 oracle（plan §17）："
    "① **布局**：VMDAnimation.cpp:20-29 传 &m_interpolation[0..3] 给 X/Y/Z/旋转通道，SetVMDBezier 再取 "
    "cp[0]/cp[4]/cp[8]/cp[12]，也就是只读块的前 16 字节、按 stride 1 取列 —— 平移 Z 与旋转的 x1 永远是"
    "被漏读的填充字节 0（nanoem 犯同一个错：读完前 16 字节就 skip(48)）；真实布局是 4 个 16 字节通道块、"
    "块起点 0/16/32/48、块内 stride 4（mmd_tools importer.py:498,547；票 10 已修）。"
    "② **归属**：VMDNodeController::Evaluate 取的是 **key0（左端点）** 的曲线，而票 18 的真实 MMD oracle "
    "判定这一段属于 **key1（目标键）**。"
    "⇒ **saba 的适用域**：只有当「插值曲线的差异**根本不参与结果**」时它才是有效 oracle —— "
    "动作每个帧都是关键帧（插值不被求值），或者输入被构造成「**两种读法读到同一组曲线**」（见 dual_read_block）。"
    "★ 实测更正（本次重锚时量的，与 §17 的一句话概括不同）★：把样机动作的曲线**全部换成默认/线性曲线"
    "并不够** —— 稀疏动作上 saba 仍差 0.1139（append-chain）/0.0363（chain-hang），"
    "因为默认块里 Z 与旋转的 x1 位是填充字节，saba 照样读成 0。"
    "所以下面每条 saba 比对都用 dual_read_block 构造输入，并把「原封动作上必须差得远」作为负控写进断言。"
)


# ------------------------------------------------- saba 适用域：两种读法同解的输入

# 两边读到同一组曲线时，剩下的只有 saba 的贝塞尔反解残差（e=1e-5 的二分）——实测最差 1.49e-5。
# 所以这里钉 **1e-4**（比票 18 之前那些 0.03~0.125 的"已知差异上界"紧三个数量级，是**收紧**不是放宽）。
SABA_ALIGNED_TOL = 1e-4
DUAL_READ_CURVE = (30, 50, 100, 80)   # 非默认：让插值真的被求值，读法与归属才测得出来


def dual_read_block(curve=DUAL_READ_CURVE):
    """写一个**两种读法读到同一组曲线**的 64 字节插值块。

    真实布局（我们与 mmd_tools）：通道 c 的 (x1,y1,x2,y2) = block[16c], [16c+4], [16c+8], [16c+12]。
    saba/nanoem 的转置读法：通道 c 的 = block[c], [c+4], [c+8], [c+12]（块的前 16 字节按 stride 1 取列）。

    把块写成

        [0:16]  = [x1,x1,x1,x1, y1,y1,y1,y1, x2,x2,x2,x2, y2,y2,y2,y2]
        [16:32] = [32:48] = [48:64] = [x1,0,0,0, y1,0,0,0, x2,0,0,0, y2,0,0,0]

    则两种读法的**四个通道**都得到 (x1,y1,x2,y2)（见下面 test_dual_read_block_is_read_the_same_both_ways）。
    再把**每个键**都写成同一个块 ⇒ 左/右端点归属也不参与 —— 于是输入落在 saba 的适用域里（plan §17）。
    """
    x1, y1, x2, y2 = curve
    head = [x1, x1, x1, x1, y1, y1, y1, y1, x2, x2, x2, x2, y2, y2, y2, y2]
    tail = [x1, 0, 0, 0, y1, 0, 0, 0, x2, 0, 0, 0, y2, 0, 0, 0]
    return bytes(head + tail + tail + tail)


def read_block_true(block):
    """真实布局的读法（同 src/io/vmd_reader.cpp::curve_of_block）。"""
    return [tuple(block[16 * c + 4 * j] for j in range(4)) for c in range(4)]


def read_block_transposed(block):
    """saba / nanoem 的转置读法（只读前 16 字节、stride 1 取列）。"""
    return [tuple(block[c + 4 * j] for j in range(4)) for c in range(4)]


def dual_read_motion(source, out_name):
    """样机动作的**重写副本**：帧号/姿态/IK 开关一字不动，只把 64 字节插值块换成 dual_read_block。"""
    data = bytearray(read_bytes(source))
    offset = 50
    count = struct.unpack_from("<I", data, offset)[0]
    offset += 4
    block = dual_read_block()
    for _ in range(count):
        data[offset + 47:offset + 111] = block
        offset += VMD_BONE_KEY_SIZE
    return write_build(out_name, bytes(data))


def saba_dump(out_name, pmx, vmd, start, end, extra=()):
    dump_exe, _compare = saba_oracle_paths()   # 缺 ⇒ SkipTest；显式指错 ⇒ 红
    out = os.path.join(BUILD, out_name)
    if os.path.exists(out):
        os.remove(out)
    proc = subprocess.run([dump_exe, "--pmx", pmx, "--vmd", vmd, "--start", str(start), "--end", str(end),
                           "--out", out, *extra], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=1800, cwd=os.path.dirname(dump_exe))
    if proc.returncode != 0 or not os.path.exists(out):
        raise AssertionError("saba_dump failed (%s): %s" % (proc.returncode, proc.stdout + proc.stderr))
    return out


def oracle_compare(a, b, tol, extra=()):
    _dump_exe, compare = saba_oracle_paths()
    report_path = os.path.join(BUILD, "t04_compare_report.json")
    proc = subprocess.run([PYTHON, compare, a, b, "--tol", repr(tol), "--json", report_path, *extra],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800)
    report = json.loads(read_text(report_path))
    return proc.returncode, proc.stdout, report


class DualReadBlockTest(unittest.TestCase):
    """dual_read_block 的前提（不依赖 saba、也不依赖 mmdm）：两种读法真的读到同一组曲线。"""

    def test_both_readings_agree_on_every_channel(self):
        for curve in (DUAL_READ_CURVE, (20, 20, 107, 107), (0, 127, 127, 0)):
            block = dual_read_block(curve)
            self.assertEqual(len(block), 64)
            self.assertEqual(read_block_true(block), [curve] * 4, curve)
            self.assertEqual(read_block_transposed(block), [curve] * 4, curve)

    def test_a_normal_block_is_read_differently_by_the_two_readings(self):
        """负控：普通布局（样机用的那种）两种读法**不同**，所以上面那条不是"反正都一样"。"""
        block = vmd_interpolation_bytes((DUAL_READ_CURVE,) * 4)
        self.assertEqual(read_block_true(block), [DUAL_READ_CURVE] * 4)
        self.assertNotEqual(read_block_transposed(block), read_block_true(block))
        # saba 的读法把平移 Z 与旋转的 x1 读成填充字节 0
        self.assertEqual(read_block_transposed(block)[2][0], 0)
        self.assertEqual(read_block_transposed(block)[3][0], 0)

    def test_dual_read_motion_only_changes_the_interpolation_blocks(self):
        """换输入只动了 64 字节插值块：帧号/姿态/IK 开关逐字节保留（否则下面那些比对就不是"同一份动作"了）。"""
        source = os.path.join(FIXTURES, "append-chain.vmd")
        rewritten = dual_read_motion(source, "t04_dual_block_probe.vmd")
        before, ik_before = read_vmd(source)
        after, ik_after = read_vmd(rewritten)
        self.assertEqual(len(before), len(after))
        for old, new in zip(before, after):
            self.assertEqual((old["name"], old["frame"], old["pos"], old["quat"]),
                             (new["name"], new["frame"], new["pos"], new["quat"]))
            self.assertEqual(read_block_true(new["interp"]), [DUAL_READ_CURVE] * 4)
            self.assertNotEqual(old["interp"], new["interp"])
        self.assertEqual(ik_before, ik_after)


class OracleCrossCheckTest(unittest.TestCase):
    """验收 6：与 saba 逐帧世界矩阵比对 —— **在 saba 的适用域内**（plan §17，见 SABA_INTERPOLATION_NOTE）。

    ★ 票 18 之后的纪律（这次重锚改的就是它）★
    旧断言是在「左键归属」这个错误前提下、拿**非默认曲线**的样机动作当输入，再钉一个"已知差异上界"
    （0.03~0.125）。票 18 把归属改对之后那些上界全部作废 —— 但**不许**把上界改大：那等于拿
    "saba 读错了"当我们自己的基线。现在的做法是**换输入**：

      * 输入用 ``dual_read_motion``：帧号/姿态/IK 开关一字不动，只把 64 字节插值块换成"两种读法同解"
        的块（而且每个键都一样 ⇒ 左/右端点归属也不参与）。**这才是 plan §17 说的适用域**；
      * 于是可以拿**全区间**逐样本比，容差 **1e-4**（比旧断言的 0.03~0.125 紧三个数量级）；
      * 每条用例再配一条**负控**：把样机**原封不动**的动作拿去比，saba 必须差得远
        （实测 append-chain 0.2401 / chain-hang 0.1515 / single-leg-ik 0.0582~0.0662）——
        这条负控同时钉住「§17 的适用域是真的」和「这条比对不是反正都绿的」。

    ★ 顺带更正 plan §17 的一句话概括（本次重锚实测）★：「把曲线换成默认/线性曲线」**并不**足以让
    saba 可用 —— 默认块的 Z / 旋转 x1 位是填充字节，saba 照样读成 0，稀疏动作上仍差 0.1139
    （append-chain）/ 0.0363（chain-hang）。真正的条件是「插值曲线不参与结果」或「两种读法同解」。
    """

    def setUp(self):
        saba_oracle_paths()   # 缺 ⇒ SkipTest（带全部候选 + 取回命令）；显式指错 ⇒ 红

    def assert_saba_aligned(self, model, motion, start, end, tag, saba_extra=(), excludes=()):
        """在 saba 的适用域内逐样本比对：必须**一个超差样本都没有**（容差 SABA_ALIGNED_TOL）。

        旧写法 `assert_key_frames_match` 只敢在"插值完全不参与"的帧上比（在旧口径下只有 frame 0），
        因为派生骨的位姿取决于父骨**在键之间插出来的**值。换成 dual_read_motion 之后整段都可比：
        saba 与我们的读法在这份输入上同解，插值与归属都不再是变量。
        """
        ours, _ = dump_bones(model, "t04_aligned_%s.jsonl" % tag, motion, start, end)
        theirs = saba_dump("t04_aligned_saba_%s.jsonl" % tag, model, motion, start, end, saba_extra)
        args = ["--key", "idx", "--fail-on-missing"]
        for name in excludes:
            args += ["--exclude-bone", name]
        code, out, report = oracle_compare(ours, theirs, SABA_ALIGNED_TOL, args)
        detail = self.known_difference_detail(report)
        self.assertGreater(report["paired_samples"], 0, detail)
        self.assertEqual(report["over_tolerance"], 0,
                         "适用域内不该有超差样本（tol=%g）：%s" % (SABA_ALIGNED_TOL, detail))
        self.assertLessEqual(report["max_abs_err"], SABA_ALIGNED_TOL, detail)
        return report

    def assert_saba_diverges(self, model, motion, start, end, tag, saba_extra=(), excludes=(), bound=1e-3):
        """负控：样机的**原封**动作上 saba 必须差得远（转置读法 + 左键归属，plan §17 的适用域边界）。"""
        ours, _ = dump_bones(model, "t04_diverge_%s.jsonl" % tag, motion, start, end)
        theirs = saba_dump("t04_diverge_saba_%s.jsonl" % tag, model, motion, start, end, saba_extra)
        args = ["--key", "idx", "--fail-on-missing"]
        for name in excludes:
            args += ["--exclude-bone", name]
        code, out, report = oracle_compare(ours, theirs, ORACLE_TOL, args)
        detail = self.known_difference_detail(report)
        self.assertGreater(report["max_abs_err"], bound,
                           "原封动作上 saba 必须与我们明显不同（§17 的适用域边界）：%s" % detail)
        return report

    @staticmethod
    def known_difference_detail(report):
        return json.dumps({key: report[key] for key in
                           ("paired_samples", "over_tolerance", "max_abs_err", "max_abs_err_at")}, ensure_ascii=False)

    def test_append_chain_matches_saba(self):
        """付与链 × saba：在**适用域**（dual_read_motion）内逐样本对齐全区间 0..20。

        ★ 重锚（票 18）★ 旧断言拿**原封**动作当输入、钉"已知差异上界 ≤0.125"；票 18 之后同一份输入上
        saba 的差变成 **0.2401**（frame 6，abcd日本語ですテスト）—— 那是 saba 读错（转置布局 + 左键归属），
        不是我们的回归。所以**不放宽上界**，而是换成它读得对的那份输入（容差收紧到 1e-4），
        再把原封动作作为负控。旧断言"实测 0.113926"那个数就是 pre-票-18 的同一条 saba 偏差。
        """
        model = os.path.join(FIXTURES, "append-chain.pmx")
        motion = dual_read_motion(os.path.join(FIXTURES, "append-chain.vmd"), "t04_append_dual.vmd")
        report = self.assert_saba_aligned(model, motion, 0, 20, "append")
        self.assertEqual(report["paired_samples"], 21 * 5)
        # 负控：原封动作（非默认曲线）上 saba 必须差得远（实测 0.2401）
        self.assert_saba_diverges(model, os.path.join(FIXTURES, "append-chain.vmd"), 0, 20, "append_fixture")

    def test_chain_hang_matches_saba(self):
        """链式悬挂 × saba：在**适用域**（dual_read_motion）内逐样本对齐全区间 0..60（61 帧 × 7 骨）。

        ★ 重锚（票 18）★ 旧断言的"已知差异 ≤0.04"在原封动作上已变成 **0.1515**（frame 28，リンク4）——
        同样不是我们的回归（同一份输入在票 18 之前差 0.0363191，那正是 saba 的偏差本身）。
        现在：适用域内 0 个超差样本（tol 1e-4），原封动作只用来做负控。
        """
        model = os.path.join(FIXTURES, "chain-hang.pmx")
        motion = dual_read_motion(os.path.join(FIXTURES, "chain-hang.vmd"), "t04_hang_dual.vmd")
        report = self.assert_saba_aligned(model, motion, 0, 60, "hang")
        self.assertEqual(report["paired_samples"], 61 * 7)
        self.assert_saba_diverges(model, os.path.join(FIXTURES, "chain-hang.vmd"), 0, 60, "hang_fixture")

    def test_single_leg_ik_fk_only_matches_saba(self):
        """IK 关掉的区间（0..14）× saba --no-ik：整条 FK 链（15 帧 × 6 骨）在适用域内逐样本对齐。

        ★ 重锚（票 18）★ 旧断言拆成"关键帧紧、非关键帧放 0.04"；原封动作上现在差 **0.0582**
        （frame 13，左足ＩＫ），同样只是 saba 的读法偏差。现在两段合一：适用域内 0 超差（tol 1e-4），
        原封动作当负控。
        """
        model = os.path.join(FIXTURES, "single-leg-ik.pmx")
        motion = dual_read_motion(os.path.join(FIXTURES, "single-leg-ik.vmd"), "t04_ik_dual.vmd")
        report = self.assert_saba_aligned(model, motion, 0, 14, "ik_fk", saba_extra=("--no-ik",))
        self.assertEqual(report["paired_samples"], 15 * 6)
        self.assert_saba_diverges(model, os.path.join(FIXTURES, "single-leg-ik.vmd"), 0, 14, "ik_fk_fixture",
                                  saba_extra=("--no-ik",))

    def test_single_leg_ik_excludes_the_ik_chain(self):
        """IK 打开的区间（15..29）：排除 IK 链的 4 根骨（saba 的 IK 解算器与 MMD 不同），
        剩下的骨（根骨 + IK 骨自己）在适用域内必须逐样本对齐（15 帧 × 2 骨）。

        ★ 重锚（票 18）★ 旧断言的"已知差异 ≤0.03"在原封动作上变成 **0.0662**（frame 15，左足ＩＫ）——
        同样的 saba 读法偏差。现在：适用域内 0 超差（tol 1e-4），原封动作当负控。
        """
        model = os.path.join(FIXTURES, "single-leg-ik.pmx")
        motion = dual_read_motion(os.path.join(FIXTURES, "single-leg-ik.vmd"), "t04_ik_dual.vmd")
        chain = ("左足", "左ひざ", "左足首", "左つま先")
        report = self.assert_saba_aligned(model, motion, 15, 29, "ik_chain", excludes=chain)
        self.assertEqual(report["paired_samples"], 15 * 2)
        self.assert_saba_diverges(model, os.path.join(FIXTURES, "single-leg-ik.vmd"), 15, 29, "ik_chain_fixture",
                                  excludes=chain)

    # 那一条**依赖第三方资产**（hutao.pmx / tok-baked-hutao.vmd）的用例搬去了
    # tests/test_out_of_tree_hutao_oracle.py（**仓库外档**）：它与「仓库内档」分开摆 ——
    # 缺资产时响亮 skip（理由 + 全部候选路径 + 取回命令），而不是混在这里悄悄跳过。
    # 判据与容差一字未改。


if __name__ == "__main__":
    unittest.main()
