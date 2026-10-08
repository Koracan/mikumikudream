#!/usr/bin/env python3
import contextlib
import json
import math
import os
import struct
import subprocess
import sys
import unittest

import tmp_root

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
TMP = tmp_root.tmp_dir("t04-eval")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
if os.path.dirname(os.path.abspath(__file__)) not in sys.path:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ground_truth as gt  # noqa: E402

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import vendor_refs  # noqa: E402


SABA_DUMP_ENV = "MMDM_SABA_DUMP"


def saba_oracle_paths():
    override = os.environ.get(SABA_DUMP_ENV)
    if override:
        if not os.path.isfile(override):
            raise AssertionError(
                "%s=%s was given explicitly but is not there (explicitly given yet absent means the"
                " environment is broken, not 'no oracle'; fetch it: %s)"
                % (SABA_DUMP_ENV, override, vendor_refs.fetch_hint("saba-harness")))
        dump = override
    else:
        dump = vendor_refs.require("saba-harness")
    compare = os.path.join(os.path.dirname(dump), "compare_bone_dumps.py")
    if not os.path.isfile(compare):
        raise AssertionError("the comparator is not there: %s (fetch it: %s)" % (compare, vendor_refs.fetch_hint("saba-harness")))
    return dump, compare
#: 需要 CPython 的地方**只认**这一个变量（mise.toml 的 [env] 声明它；没显式给时取 mise 解析出来的那份工具 python）。
PYTHON_ROOT_ENV = "MMDM_PYTHON_ROOT"
#: 显式给的**解释器**（env 级别的，与 tools/saba_harness/selftest.py 的 --python 同级）。它优先，但
#: mise.toml 里**没有**声明它 ⇒ 它不是默认来源，只是显式覆盖那条口。
PYTHON_EXE_ENV = "MMDM_PYTHON"


def saba_python():
    """saba 的比较器要一份 CPython（vendor 侧那个 compare_bone_dumps.py）。

    拿不到就**点名报错**，不猜第二份解释器：写死的回落每次都会被走到，于是这条链跑的解释器
    与仓库其余部分（pin 系列那一份）根本不是同一份，而没有任何一条用例会红。

    在**调用时**解析而不是 import 时：缺这个变量时模块照样收集、`--list` 照样能列，红的是**用例**
    （用例级的判词见 SabaPythonResolutionTest）。
    """
    explicit = os.environ.get(PYTHON_EXE_ENV)
    if explicit:
        return explicit
    root = os.environ.get(PYTHON_ROOT_ENV)
    if not root:
        raise AssertionError(
            "%s is not set and this module does not fall back to any other python (the hardcoded path that"
            " used to be here is one machine's path, not the interpreter the rest of the repo runs). Give it:"
            " 'mise run test' resolves it for you, 'mise env' prints the resolved value, or set"
            " %s=<prefix> (that prefix has to contain python.exe; set %s=<exe> to hand over an interpreter"
            " outright)." % (PYTHON_ROOT_ENV, PYTHON_ROOT_ENV, PYTHON_EXE_ENV))
    exe = os.path.join(root, "python.exe")
    if not os.path.isfile(exe):
        raise AssertionError(
            "%s=%s has no python.exe there (%s). Give a prefix that contains one: 'mise run test' resolves"
            " it for you, 'mise env' prints the resolved value, or set %s=<prefix>."
            % (PYTHON_ROOT_ENV, root, exe, PYTHON_ROOT_ENV))
    return exe

ORACLE_TOL = 1e-3
ANALYTIC_TOL = 1e-4
EXACT_TOL = 1e-5


def run_mmdm(*argv, timeout=600):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT)


def write_build(name, data):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    mode = "wb" if isinstance(data, (bytes, bytearray)) else "w"
    with open(path, mode, **({} if "b" in mode else {"encoding": "utf-8"})) as handle:
        handle.write(data)
    return path


def dump_bones(model, out_name, motion=None, start=None, end=None, extra=(), fmt="json"):
    os.makedirs(TMP, exist_ok=True)
    out = os.path.join(TMP, out_name)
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
    tr = m[0] + m[5] + m[10]
    return math.degrees(math.acos(max(-1.0, min(1.0, (tr - 1.0) / 2.0))))


def max_abs_diff(a, b):
    return max(abs(x - y) for x, y in zip(a, b))


def bezier_eval_x(curve, t):
    x1, y1, x2, y2 = (v / 127.0 for v in curve)
    it = 1.0 - t
    return 3 * t * it * it * x1 + 3 * t * t * it * x2 + t * t * t


def bezier_eval_y(curve, t):
    x1, y1, x2, y2 = (v / 127.0 for v in curve)
    it = 1.0 - t
    return 3 * t * it * it * y1 + 3 * t * t * it * y2 + t * t * t


def bezier(curve, time):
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


VMD_BONE_KEY_SIZE = 111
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
    out += struct.pack("<I", 0)
    out += struct.pack("<I", 0)
    out += struct.pack("<I", 0)
    out += struct.pack("<I", 0)
    out += struct.pack("<I", len(ik_keys))
    for frame, states in ik_keys:
        out += struct.pack("<IBi", frame, 1, len(states))
        for name, enabled in states:
            out += vmd_name(name).ljust(20, b"\x00")
            out += struct.pack("<B", 1 if enabled else 0)
    return write_build(path, bytes(out))


def read_vmd(path):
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
            "curves_read": [(interp[16 * ch], interp[16 * ch + 4], interp[16 * ch + 8], interp[16 * ch + 12])
                            for ch in range(4)],
            "curves_true": [(interp[16 * ch], interp[16 * ch + 4], interp[16 * ch + 8], interp[16 * ch + 12])
                            for ch in range(4)],
            "curves_transposed": [(interp[ch], interp[ch + 4], interp[ch + 8], interp[ch + 12])
                                  for ch in range(4)],
        })
        offset += VMD_BONE_KEY_SIZE
    morph_count = struct.unpack_from("<I", data, offset)[0]
    offset += 4 + 23 * morph_count
    camera_count = struct.unpack_from("<I", data, offset)[0]
    offset += 4 + 61 * camera_count
    offset += 4
    offset += 4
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
    curves = (k1 if side == "right" else k0)[curves_key]
    pos = tuple(k0["pos"][i] + (k1["pos"][i] - k0["pos"][i]) * bezier(curves[i], time) for i in range(3))
    quat = q_slerp(k0["quat"], k1["quat"], bezier(curves[3], time))
    return pos, quat


PMX_FLAG_ROTATABLE = 0x0002
PMX_FLAG_MOVABLE = 0x0004
PMX_FLAG_VISIBLE = 0x0008
PMX_FLAG_CONTROLLABLE = 0x0010
PMX_FLAG_IK = 0x0020
PMX_FLAG_APPEND_ROTATE = 0x0100
PMX_FLAG_APPEND_MOVE = 0x0200
PMX_FLAG_AFTER_PHYSICS = 0x1000

# 64 字节插值块的规范布局（VMD 格式；同 src/io/vmd_file.cpp 的 canonical_bone_interpolation_block）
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
        self.ik_links = list(ik_links)


def _pmx_text(text):
    raw = text.encode("utf-8")
    return struct.pack("<i", len(raw)) + raw


def pmx_bytes(bones, vertices=(), triangles=(), model_name="test", index_sizes=(1, 1, 1, 1, 1, 1), version=2.0):
    out = bytearray()
    out += b"PMX "
    out += struct.pack("<f", version)
    out += struct.pack("<B", 8)
    out += bytes([1, 0, *index_sizes])
    out += _pmx_text(model_name)
    out += _pmx_text("")
    out += _pmx_text("")
    out += _pmx_text("")

    out += struct.pack("<i", len(vertices))
    for position, skin_type, weights in vertices:
        out += struct.pack("<3f", *position)
        out += struct.pack("<3f", 0.0, 1.0, 0.0)
        out += struct.pack("<2f", 0.0, 0.0)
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
        else:
            out += struct.pack("<BB", weights[0][0], weights[1][0])
            out += struct.pack("<f", weights[0][1])
            out += struct.pack("<9f", *([0.0] * 9))
        out += struct.pack("<f", 0.0)

    out += struct.pack("<i", len(triangles) * 3)
    for triangle in triangles:
        for index in triangle:
            out += struct.pack("<B", index)

    out += struct.pack("<i", 0)
    out += struct.pack("<i", 1)
    out += _pmx_text("mat")
    out += _pmx_text("")
    out += struct.pack("<4f", 1.0, 1.0, 1.0, 1.0)
    out += struct.pack("<3f", 0.0, 0.0, 0.0)
    out += struct.pack("<f", 0.0)
    out += struct.pack("<3f", 0.0, 0.0, 0.0)
    out += struct.pack("<B", 0)
    out += struct.pack("<4f", 0.0, 0.0, 0.0, 1.0)
    out += struct.pack("<f", 0.0)
    out += struct.pack("<BB", 0xFF, 0xFF)
    out += struct.pack("<B", 0)
    out += struct.pack("<B", 0)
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

    out += struct.pack("<i", 0)
    out += struct.pack("<i", 1)
    out += _pmx_text("Root")
    out += _pmx_text("")
    out += struct.pack("<B", 1)
    out += struct.pack("<i", 1)
    out += struct.pack("<B", 0)
    out += struct.pack("<B", 0)
    out += struct.pack("<i", 0)
    out += struct.pack("<i", 0)
    return bytes(out)


def write_pmx(path, bones, vertices=(), triangles=(), model_name="test"):
    return write_build(path, pmx_bytes(bones, vertices, triangles, model_name))


class DumpBonesContractTest(unittest.TestCase):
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
        self.assertIn("step_seconds=0.0333333333", self.proc.stdout)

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
        proc = run_mmdm("dump_bones", "--model", os.path.join(TMP, "no-such-model.pmx"),
                        "--output", os.path.join(TMP, "t04_never.jsonl"))
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("[FAIL]", proc.stderr)
        proc = run_mmdm("dump_bones", "--model", self.model, "--output", os.path.join(TMP, "t04_never.jsonl"),
                        "--start", "5", "--end", "4")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("before --start", proc.stdout + proc.stderr)
        proc = run_mmdm("dump_bones", "--model", self.model, "--output", os.path.join(TMP, "t04_never.jsonl"),
                        "--format", "xml")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("expected json or csv", proc.stdout + proc.stderr)


def append_chain_expected(bone_keys, frame, curves_key="curves_read", side="right"):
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
        driven = [bone for bone in self.inspect["motion"]["bone_tracks"]
                  if bone["bone_name"] in self.names]
        self.assertEqual([bone["bone_name"] for bone in driven], ["親"])
        self.assertEqual(driven[0]["keyframe_count"], 2)

    def test_matches_hand_derived_analytic_solution(self):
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
        left_worst = max(
            max_abs_diff(self.by_frame[frame][self.names[index]],
                         append_chain_expected(self.bone_keys, frame, side="left")[index])
            for frame in range(0, 21) for index in range(5))
        self.assertGreater(left_worst, 1e-3,
                           "the analytic solution of the left-key attribution must differ markedly from the right-key"
                           " one, otherwise this assertion cannot see the attribution (measured %g)" % left_worst)
        self.assertLessEqual(worst[0], ANALYTIC_TOL,
                             "worst residual after the re-solve %g @ %s" % (worst[0], worst[1]))

    def test_frame_20_is_hand_computable(self):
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
        def rotation_only(m):
            return [m[0], m[1], m[2], m[4], m[5], m[6], m[8], m[9], m[10]]

        for frame in (0, 10, 20):
            got = self.by_frame[frame]
            self.assertLessEqual(
                max_abs_diff(rotation_only(got["abcd日本語ですテスト"]), rotation_only(got["移動付与子"])), 1e-5)
            parent = got["移動付与子"]
            offset = (0.0, 0.5, 0.0)
            expected = tuple(parent[3 + 4 * row] + sum(parent[4 * row + col] * offset[col] for col in range(3))
                             for row in range(3))
            self.assertLessEqual(
                max(abs(a - b) for a, b in zip(mat4_translation(got["abcd日本語ですテスト"]), expected)), 1e-5)

    def test_evaluation_matches_the_right_key_curves_in_the_real_block_layout(self):
        frame = 5
        got = self.by_frame[frame][self.names[1]]
        parent_keys = [k for k in self.bone_keys if k["name"] == "親".encode("cp932")]
        self.assertEqual([k["frame"] for k in parent_keys], [0, 20])
        k0, k1 = parent_keys
        for channel, label in ((2, "Z"), (3, "rotation")):
            self.assertNotEqual(k1["curves_read"][channel], DEFAULT_CURVES[channel],
                                "the curve of the %s channel (the key at the right endpoint) should be a non-default"
                                " curve from the sample" % label)
            self.assertNotEqual(k0["curves_read"][channel], k1["curves_read"][channel],
                                "the curves of the two end keys of the %s channel must differ (otherwise the"
                                " attribution cannot be decided)" % label)
        right_expect = append_chain_expected(self.bone_keys, frame)
        self.assertLessEqual(max_abs_diff(got, right_expect[1]), ANALYTIC_TOL)
        left_expect = append_chain_expected(self.bone_keys, frame, side="left")
        self.assertGreater(max_abs_diff(got, left_expect[1]), 1e-3,
                           "the left-key attribution has to give a different result, otherwise this assertion cannot see the attribution")
        transposed_expect = append_chain_expected(self.bone_keys, frame, "curves_transposed")
        self.assertGreater(max_abs_diff(got, transposed_expect[1]), 1e-3,
                           "the transposed reading has to give a different result, otherwise this assertion cannot see the layout")
        self.assertNotEqual(k1["curves_transposed"][2], k1["curves_read"][2])
        self.assertNotEqual(k1["curves_transposed"][3], k1["curves_read"][3])


class SingleLegIkTest(unittest.TestCase):
    TOL = 1e-3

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
        self.assertLessEqual(worst, self.TOL, "worst residual %.3g" % worst)

    def test_ik_chain_is_fk_where_the_vmd_disables_ik(self):
        for frame in list(range(0, 15)) + [30]:
            got = self.by_frame[frame]
            for name in ("左足", "左ひざ", "左足首"):
                self.assertLess(rotation_angle_of(got[name]), 1e-3, "frame %d %s" % (frame, name))

    def test_knee_respects_the_model_angle_limit(self):
        lower, upper = self.ik_bone["ik"]["joints"][0]["lower_limit"], self.ik_bone["ik"]["joints"][0]["upper_limit"]
        for frame in range(15, 30):
            got = self.by_frame[frame]
            hip, knee = got["左足"], got["左ひざ"]
            rot_hip = [[hip[0], hip[1], hip[2]], [hip[4], hip[5], hip[6]], [hip[8], hip[9], hip[10]]]
            rot_knee = [[knee[0], knee[1], knee[2]], [knee[4], knee[5], knee[6]], [knee[8], knee[9], knee[10]]]
            transpose = [[rot_hip[c][r] for c in range(3)] for r in range(3)]
            local = [[sum(transpose[r][k] * rot_knee[k][c] for k in range(3)) for c in range(3)] for r in range(3)]
            self.assertLess(abs(local[0][1]), 1e-4, "frame %d: the local rotation has Y/Z components" % frame)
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


def local_x_angle(parent_world, child_world):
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
    path = os.path.join(TMP, "t04_ikparam_%s.pmx" % name)
    write_pmx(path, bones, vertices=[((0.0, 1.0, 0.0), 0, [(0, 1.0)])], triangles=[(0, 0, 0)],
              model_name="ikparams")
    return path


class IkModelParameterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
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
        self.assertLessEqual(self.angle["base"], -0.5)
        self.assertLessEqual(self.angle["base"], -0.0087 + 1e-6)
        self.assertGreaterEqual(self.angle["mirrored"], 0.0087 - 1e-6)
        self.assertGreater(abs(self.angle["base"] - self.angle["mirrored"]), 10.0)
        self.assertGreater(abs(self.hip_angle["base"] - self.hip_angle["mirrored"]), 1.0)
        self.assertLessEqual(self.residual["mirrored"], 1e-3)

    def test_iteration_count_comes_from_the_model(self):
        self.assertGreater(self.residual["loop1"], 10 * self.residual["loop40"])
        self.assertLessEqual(self.residual["loop40"], 1e-3)

    def test_unit_angle_limit_comes_from_the_model(self):
        self.assertGreater(abs(self.residual["loop1"] - self.residual["loop1_biglimit"]), 1e-3)
        self.assertLess(self.residual["loop1_biglimit"], self.residual["loop1"])


REQUEST_ANGLE_DEG = 30.0
ONE_SIDED_KNEE_BOX = (-math.pi, -0.0087)
FOLD_OFFSET_DEG = 2.0 * math.degrees(-ONE_SIDED_KNEE_BOX[1])
WIDE_FACE_KNEE_BOX_UPPER_DEG = 10.0


def one_sided_goal_motion(path="t44_one_sided_box.vmd"):
    dy = -0.6 * math.cos(math.radians(REQUEST_ANGLE_DEG))
    dz = -0.6 * math.sin(math.radians(REQUEST_ANGLE_DEG))
    return write_vmd(path, "ikparams", bone_keys=[
        ("ik", 0, (0.0, -0.33 + dy, dz), (0.0, 0.0, 0.0, 1.0), DEFAULT_CURVES),
    ])


class IkOneSidedBoxMirrorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.motion = one_sided_goal_motion()
        cls.models = {
            "one_sided": leg_ik_model("t45_one_sided", ONE_SIDED_KNEE_BOX[0], ONE_SIDED_KNEE_BOX[1], 1, 2.0),
            "mirrored_box": leg_ik_model("t44_mirrored_box", 0.0087, math.pi, 1, 2.0),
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
        print("T44 one-sided box mirror: raw request = %.6f deg (mirrored box), "
              "one-sided box => %.6f deg, residual one-sided = %.9g"
              % (self.angle["mirrored_box"], self.angle["one_sided"], self.residual["one_sided"]))
        self.assertAlmostEqual(self.angle["mirrored_box"], REQUEST_ANGLE_DEG, delta=0.01)

    def test_a_request_on_the_outside_half_is_folded_not_clamped(self):
        self.assertLessEqual(self.angle["one_sided"], -1.0,
                             "knee angle %.6f deg sits on the box face -- the requested angle was clamped"
                             " instead of folded" % self.angle["one_sided"])
        expected = -(REQUEST_ANGLE_DEG + FOLD_OFFSET_DEG)
        self.assertAlmostEqual(self.angle["one_sided"], expected, delta=0.01,
                               msg="the knee angle should be 2*box face - requested angle = %.6f deg (folded about"
                                    " the crossed face), got %.6f deg"
                                   % (expected, self.angle["one_sided"]))

    def test_the_fold_is_about_the_face_not_a_constant_shift(self):
        expected = -(REQUEST_ANGLE_DEG + 2.0 * WIDE_FACE_KNEE_BOX_UPPER_DEG)
        print("T45 fold: one-sided face %.6f deg -> knee %.6f deg (expect %.6f) | wide face -> knee %.6f deg (expect %.6f)"
              % (-math.degrees(ONE_SIDED_KNEE_BOX[1]), self.angle["one_sided"],
                 -(REQUEST_ANGLE_DEG + FOLD_OFFSET_DEG), self.angle["wide_face"], expected))
        self.assertAlmostEqual(self.angle["wide_face"], expected, delta=0.01,
                               msg="the fold about the upper-bound box face -%.0f deg gives +%.1f deg; it should be"
                                    " 2*(-%.0f deg) - %.1f deg = %.1f deg, got %.6f deg"
                                   % (WIDE_FACE_KNEE_BOX_UPPER_DEG, REQUEST_ANGLE_DEG,
                                      WIDE_FACE_KNEE_BOX_UPPER_DEG, REQUEST_ANGLE_DEG, expected,
                                      self.angle["wide_face"]))


def layer_model(name, layer_a, layer_b):
    bones = [
        PmxBone("D", -1, (0.0, 0.0, 0.0)),
        PmxBone("A", 0, (0.0, 1.0, 0.0), layer=layer_a,
                flags=PMX_FLAG_APPEND_ROTATE, append_parent=0, append_ratio=0.5),
        PmxBone("B", 1, (0.0, 2.0, 0.0), layer=layer_b,
                flags=PMX_FLAG_APPEND_ROTATE, append_parent=1, append_ratio=0.5),
    ]
    path = os.path.join(TMP, "t04_layer_%s.pmx" % name)
    write_pmx(path, bones, vertices=[((0.0, 1.0, 0.0), 0, [(0, 1.0)])], triangles=[(0, 0, 0)],
              model_name="layers")
    return path


class DeformLayerOrderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.motion = write_vmd("t04_layer.vmd", "layers", bone_keys=[
            ("D", 0, (0.0, 0.0, 0.0), (math.sin(math.radians(15)), 0.0, 0.0, math.cos(math.radians(15))),
             DEFAULT_CURVES),
        ])
        cls.models = {
            "reversed": layer_model("reversed", 5, 2),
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
        self.assertAlmostEqual(self.angle["reversed"][1], 45.0, delta=1e-3)
        self.assertAlmostEqual(self.angle["chain"][1], 52.5, delta=1e-3)
        self.assertGreater(abs(self.angle["reversed"][1] - self.angle["chain"][1]), 1.0)


def after_physics_model(name, after_physics):
    bones = [
        PmxBone("K", -1, (0.0, 0.0, 0.0)),
        PmxBone("C", -1, (0.0, 0.0, 0.0),
                flags=PMX_FLAG_APPEND_ROTATE | (PMX_FLAG_AFTER_PHYSICS if after_physics else 0),
                append_parent=2, append_ratio=1.0),
        PmxBone("P", 0, (0.0, 1.0, 0.0), flags=PMX_FLAG_APPEND_ROTATE, append_parent=0, append_ratio=0.5),
    ]
    path = os.path.join(TMP, "t04_after_%s.pmx" % name)
    write_pmx(path, bones, vertices=[((0.0, 1.0, 0.0), 0, [(0, 1.0)])], triangles=[(0, 0, 0)],
              model_name="afterphysics")
    return path


class DeformAfterPhysicsTest(unittest.TestCase):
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


def skin_point(point, bone_origin, angle_deg_x):
    c = math.cos(math.radians(angle_deg_x))
    s = math.sin(math.radians(angle_deg_x))
    local = tuple(point[i] - bone_origin[i] for i in range(3))
    rotated = (local[0], c * local[1] - s * local[2], s * local[1] + c * local[2])
    return tuple(rotated[i] + bone_origin[i] for i in range(3))


def skinning_model():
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
    path = os.path.join(TMP, "t04_skinning.pmx")
    write_pmx(path, bones, vertices=vertices, triangles=[(0, 1, 2)], model_name="skinning")
    return path


def degenerate_sdef_expected(point, angle_deg_x=30.0):
    rotated = skin_point(point, (0.0, 0.0, 0.0), 0.5 * angle_deg_x)
    t1 = (0.0, 1.0 - math.cos(math.radians(angle_deg_x)), -math.sin(math.radians(angle_deg_x)))
    return tuple(rotated[i] + 0.5 * t1[i] for i in range(3))


def expected_skinned(point, angle_deg_x=30.0):
    moved = skin_point(point, (0.0, 1.0, 0.0), angle_deg_x)
    p = point
    return [
        p,
        tuple(0.25 * p[i] + 0.75 * moved[i] for i in range(3)),
        tuple(0.5 * p[i] + 0.25 * moved[i] + 0.125 * p[i] + 0.125 * p[i] for i in range(3)),
        degenerate_sdef_expected(p, angle_deg_x),
    ]


class SkinningTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = skinning_model()
        cls.motion = write_vmd("t04_skinning.vmd", "skinning", bone_keys=[
            ("B1", 0, (0.0, 0.0, 0.0), (math.sin(math.radians(15)), 0.0, 0.0, math.cos(math.radians(15))),
             DEFAULT_CURVES),
        ])
        cls.bones_path, _ = dump_bones(cls.model, "t04_skinning.jsonl", cls.motion, 0, 1)
        cls.verts_path, cls.proc = dump_bones(cls.model, "t04_skinning_verts.jsonl", cls.motion, 0, 1,
                                             extra=["--vertices", os.path.join(TMP, "t04_skinning_v.jsonl")])
        cls.verts = read_jsonl(os.path.join(TMP, "t04_skinning_v.jsonl"))

    def test_vertices_output_shape(self):
        self.assertEqual(len(self.verts), 2)
        self.assertEqual(self.verts[0]["frame"], 0)
        self.assertEqual(self.verts[0]["count"], 8)
        self.assertEqual(len(self.verts[0]["v"]), 8)

    def test_bdef_blends_match_hand_computed_values(self):
        for offset, point in ((0, (0.0, 1.0, 0.0)), (4, (0.2, 1.3, -0.4))):
            for index, want in enumerate(expected_skinned(point)):
                got = self.verts[0]["v"][offset + index]
                self.assertLessEqual(max(abs(a - b) for a, b in zip(got, want)), 1e-5,
                                     "vertex %d got %s want %s" % (offset + index, got, want))

    def test_rotation_about_a_bone_origin_does_not_move_a_vertex_at_that_origin(self):
        expected = [degenerate_sdef_expected((0.0, 1.0, 0.0), 30.0) if index == 3 else (0.0, 1.0, 0.0)
                    for index in range(4)]
        for index, want in enumerate(expected):
            got = self.verts[0]["v"][index]
            self.assertLessEqual(max(abs(a - b) for a, b in zip(got, want)), 1e-5,
                                 "vertex %d moved to %s want %s: the bind inverse is not applied"
                                 % (index, got, want))

    def test_sdef_does_not_fall_back_to_bdef2(self):
        point = (0.2, 1.3, -0.4)
        moved = skin_point(point, (0.0, 1.0, 0.0), 30.0)
        bdef2 = tuple(0.5 * point[i] + 0.5 * moved[i] for i in range(3))
        sdef = self.verts[0]["v"][7]
        deviation = max(abs(a - b) for a, b in zip(sdef, bdef2))
        self.assertGreaterEqual(deviation, 1e-3,
                                "the SDEF vertex fell back to BDEF2 semantics (got %s == BDEF2 %s, differs by %.3e)"
                                % (sdef, bdef2, deviation))
        want = degenerate_sdef_expected(point, 30.0)
        self.assertLessEqual(max(abs(a - b) for a, b in zip(sdef, want)), 1e-5,
                             "SDEF got %s want %s (the analytic expectation under degenerate parameters)" % (sdef, want))


def key_order_model():
    bones = [
        PmxBone("root", -1, (0.0, 0.0, 0.0)),
        PmxBone("B", 0, (0.0, 1.0, 0.0)),
        PmxBone("L1", 0, (0.0, 1.0, 0.0)),
        PmxBone("E", 2, (0.0, 2.0, 0.0)),
        PmxBone("ik", 0, (0.0, 1.0, 0.0),
                flags=PMX_FLAG_IK | PMX_FLAG_ROTATABLE | PMX_FLAG_MOVABLE,
                ik_target=3, ik_loop=40, ik_limit=2.0,
                ik_links=[(2, False, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0))]),
    ]
    path = os.path.join(TMP, "t12_key_order.pmx")
    write_pmx(path, bones, vertices=[((0.0, 1.0, 0.0), 0, [(0, 1.0)])], triangles=[(0, 0, 0)],
              model_name="keyorder")
    return path


def key_order_motion():
    path = os.path.join(TMP, "t12_key_order.vmd")
    write_vmd(path, "keyorder",
              bone_keys=[("B", 0, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0), DEFAULT_CURVES),
                         ("B", 20, (2.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0), DEFAULT_CURVES),
                         ("B", 10, (10.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0), DEFAULT_CURVES),
                         ("ik", 0, (0.3, -0.5, 0.0), (0.0, 0.0, 0.0, 1.0), DEFAULT_CURVES)],
              ik_keys=[(0, [("ik", True)]), (20, [("ik", False)]), (10, [("ik", False)])])
    return path


class KeyOrderTest(unittest.TestCase):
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
        self.assertAlmostEqual(got, 6.0, delta=1e-4)
        self.assertGreater(abs(got - 1.5), 1e-3, "the sampling landed in the file-order section")

    def test_ik_switch_track_uses_the_frame_sorted_key(self):
        on_angle = rotation_angle_of(self.by_frame[5]["L1"])
        off_angle = rotation_angle_of(self.by_frame[15]["L1"])
        self.assertGreater(on_angle, 1.0, "the IK at frame 5 should be on (L1 is solved)")
        self.assertLess(off_angle, 1e-3, "the IK at frame 15 should be off (L1 stays put)")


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
    "实测更正（本次重锚时量的，与 §17 的一句话概括不同）：把样机动作的曲线**全部换成默认/线性曲线"
    "并不够** —— 稀疏动作上 saba 仍差 0.1139（append-chain）/0.0363（chain-hang），"
    "因为默认块里 Z 与旋转的 x1 位是填充字节，saba 照样读成 0。"
    "所以下面每条 saba 比对都用 dual_read_block 构造输入，并把「原封动作上必须差得远」作为负控写进断言。"
)


SABA_ALIGNED_TOL = 1e-4
DUAL_READ_CURVE = (30, 50, 100, 80)


def dual_read_block(curve=DUAL_READ_CURVE):
    x1, y1, x2, y2 = curve
    head = [x1, x1, x1, x1, y1, y1, y1, y1, x2, x2, x2, x2, y2, y2, y2, y2]
    tail = [x1, 0, 0, 0, y1, 0, 0, 0, x2, 0, 0, 0, y2, 0, 0, 0]
    return bytes(head + tail + tail + tail)


def read_block_true(block):
    return [tuple(block[16 * c + 4 * j] for j in range(4)) for c in range(4)]


def read_block_transposed(block):
    return [tuple(block[c + 4 * j] for j in range(4)) for c in range(4)]


def dual_read_motion(source, out_name):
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
    os.makedirs(TMP, exist_ok=True)
    dump_exe, _compare = saba_oracle_paths()
    out = os.path.join(TMP, out_name)
    if os.path.exists(out):
        os.remove(out)
    proc = subprocess.run([dump_exe, "--pmx", pmx, "--vmd", vmd, "--start", str(start), "--end", str(end),
                           "--out", out, *extra], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=1800, cwd=os.path.dirname(dump_exe))
    if proc.returncode != 0 or not os.path.exists(out):
        raise AssertionError("saba_dump failed (%s): %s" % (proc.returncode, proc.stdout + proc.stderr))
    return out


def oracle_compare(a, b, tol, extra=()):
    os.makedirs(TMP, exist_ok=True)
    _dump_exe, compare = saba_oracle_paths()
    report_path = os.path.join(TMP, "t04_compare_report.json")
    proc = subprocess.run([saba_python(), compare, a, b, "--tol", repr(tol), "--json", report_path, *extra],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800)
    report = json.loads(read_text(report_path))
    return proc.returncode, proc.stdout, report


class DualReadBlockTest(unittest.TestCase):
    def test_both_readings_agree_on_every_channel(self):
        for curve in (DUAL_READ_CURVE, (20, 20, 107, 107), (0, 127, 127, 0)):
            block = dual_read_block(curve)
            self.assertEqual(len(block), 64)
            self.assertEqual(read_block_true(block), [curve] * 4, curve)
            self.assertEqual(read_block_transposed(block), [curve] * 4, curve)

    def test_a_normal_block_is_read_differently_by_the_two_readings(self):
        block = vmd_interpolation_bytes((DUAL_READ_CURVE,) * 4)
        self.assertEqual(read_block_true(block), [DUAL_READ_CURVE] * 4)
        self.assertNotEqual(read_block_transposed(block), read_block_true(block))
        self.assertEqual(read_block_transposed(block)[2][0], 0)
        self.assertEqual(read_block_transposed(block)[3][0], 0)

    def test_dual_read_motion_only_changes_the_interpolation_blocks(self):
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


@contextlib.contextmanager
def env_temporarily(**values):
    """临时改这几个环境变量（值给 None = 删掉），出来时**原样**还原（run_all 的环境边界判据盯着这个）。"""
    saved = {name: os.environ.get(name) for name in values}
    try:
        for name, value in values.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        yield
    finally:
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


class SabaPythonResolutionTest(unittest.TestCase):
    """「需要 CPython 的地方只认 $MMDM_PYTHON_ROOT，拿不到就点名报错」这一条，红在**用例**上。

    import 期不许炸：模块还得能被收集、--list 还得能列（那两样都可能跑在没有 mise 环境的进程里）。
    """

    def test_the_comparator_runs_the_interpreter_under_the_declared_prefix(self):
        exe = saba_python()
        self.assertTrue(os.path.isfile(exe),
                        "%s=%r does not contain %s" % (PYTHON_ROOT_ENV, os.environ.get(PYTHON_ROOT_ENV), exe))
        if not os.environ.get(PYTHON_EXE_ENV):
            self.assertEqual(os.path.dirname(os.path.abspath(exe)),
                             os.path.abspath(os.environ[PYTHON_ROOT_ENV]),
                             "the saba comparator must run the interpreter under %s, never some other one"
                             % PYTHON_ROOT_ENV)

    def test_without_the_prefix_it_is_red_and_names_the_variable(self):
        with env_temporarily(**{PYTHON_ROOT_ENV: None, PYTHON_EXE_ENV: None}):
            with self.assertRaises(AssertionError) as caught:
                saba_python()
        verdict = str(caught.exception)
        self.assertIn(PYTHON_ROOT_ENV, verdict, "the verdict has to name the variable to give")
        self.assertIn("mise run test", verdict, "the verdict has to say how to give it")
        self.assertNotIn("Python314", verdict, "no machine path may come back through the back door")

    def test_a_prefix_without_a_python_is_red_and_names_that_path(self):
        empty = tmp_root.tmp_dir("t04-no-such-prefix")
        os.makedirs(empty, exist_ok=True)
        with env_temporarily(**{PYTHON_ROOT_ENV: empty, PYTHON_EXE_ENV: None}):
            with self.assertRaises(AssertionError) as caught:
                saba_python()
        verdict = str(caught.exception)
        self.assertIn(PYTHON_ROOT_ENV, verdict, "the verdict has to name the variable to give")
        self.assertIn(os.path.join(empty, "python.exe"), verdict,
                      "the verdict has to name the python.exe it did not find: %s" % verdict)

class OracleCrossCheckTest(unittest.TestCase):
    def setUp(self):
        saba_oracle_paths()

    def assert_saba_aligned(self, model, motion, start, end, tag, saba_extra=(), excludes=()):
        ours, _ = dump_bones(model, "t04_aligned_%s.jsonl" % tag, motion, start, end)
        theirs = saba_dump("t04_aligned_saba_%s.jsonl" % tag, model, motion, start, end, saba_extra)
        args = ["--key", "idx", "--fail-on-missing"]
        for name in excludes:
            args += ["--exclude-bone", name]
        code, out, report = oracle_compare(ours, theirs, SABA_ALIGNED_TOL, args)
        detail = self.known_difference_detail(report)
        self.assertGreater(report["paired_samples"], 0, detail)
        self.assertEqual(report["over_tolerance"], 0,
                         "there must be no over-tolerance sample inside the domain of applicability (tol=%g): %s"
                         % (SABA_ALIGNED_TOL, detail))
        self.assertLessEqual(report["max_abs_err"], SABA_ALIGNED_TOL, detail)
        return report

    def assert_saba_diverges(self, model, motion, start, end, tag, saba_extra=(), excludes=(), bound=1e-3):
        ours, _ = dump_bones(model, "t04_diverge_%s.jsonl" % tag, motion, start, end)
        theirs = saba_dump("t04_diverge_saba_%s.jsonl" % tag, model, motion, start, end, saba_extra)
        args = ["--key", "idx", "--fail-on-missing"]
        for name in excludes:
            args += ["--exclude-bone", name]
        code, out, report = oracle_compare(ours, theirs, ORACLE_TOL, args)
        detail = self.known_difference_detail(report)
        self.assertGreater(report["max_abs_err"], bound,
                           "on the untouched motion saba must differ markedly from us (the domain-of-applicability"
                           " boundary of §17): %s" % detail)
        return report

    @staticmethod
    def known_difference_detail(report):
        return json.dumps({key: report[key] for key in
                           ("paired_samples", "over_tolerance", "max_abs_err", "max_abs_err_at")}, ensure_ascii=False)

    def test_append_chain_matches_saba(self):
        model = os.path.join(FIXTURES, "append-chain.pmx")
        motion = dual_read_motion(os.path.join(FIXTURES, "append-chain.vmd"), "t04_append_dual.vmd")
        report = self.assert_saba_aligned(model, motion, 0, 20, "append")
        self.assertEqual(report["paired_samples"], 21 * 5)
        self.assert_saba_diverges(model, os.path.join(FIXTURES, "append-chain.vmd"), 0, 20, "append_fixture")

    def test_chain_hang_matches_saba(self):
        model = os.path.join(FIXTURES, "chain-hang.pmx")
        motion = dual_read_motion(os.path.join(FIXTURES, "chain-hang.vmd"), "t04_hang_dual.vmd")
        report = self.assert_saba_aligned(model, motion, 0, 60, "hang")
        self.assertEqual(report["paired_samples"], 61 * 7)
        self.assert_saba_diverges(model, os.path.join(FIXTURES, "chain-hang.vmd"), 0, 60, "hang_fixture")

    def test_single_leg_ik_fk_only_matches_saba(self):
        model = os.path.join(FIXTURES, "single-leg-ik.pmx")
        motion = dual_read_motion(os.path.join(FIXTURES, "single-leg-ik.vmd"), "t04_ik_dual.vmd")
        report = self.assert_saba_aligned(model, motion, 0, 14, "ik_fk", saba_extra=("--no-ik",))
        self.assertEqual(report["paired_samples"], 15 * 6)
        self.assert_saba_diverges(model, os.path.join(FIXTURES, "single-leg-ik.vmd"), 0, 14, "ik_fk_fixture",
                                  saba_extra=("--no-ik",))

    def test_single_leg_ik_excludes_the_ik_chain(self):
        model = os.path.join(FIXTURES, "single-leg-ik.pmx")
        motion = dual_read_motion(os.path.join(FIXTURES, "single-leg-ik.vmd"), "t04_ik_dual.vmd")
        chain = ("左足", "左ひざ", "左足首", "左つま先")
        report = self.assert_saba_aligned(model, motion, 15, 29, "ik_chain", excludes=chain)
        self.assertEqual(report["paired_samples"], 15 * 2)
        self.assert_saba_diverges(model, os.path.join(FIXTURES, "single-leg-ik.vmd"), 15, 29, "ik_chain_fixture",
                                  excludes=chain)


if __name__ == "__main__":
    unittest.main()
