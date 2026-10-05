#!/usr/bin/env python3
"""全字段 dump + 语义合法性审计 + 「崩溃组 vs 可载入组」对差（票 02c）。

三件事：

1. dump_fields(path)：把一份 PMX 的**每一个字段**读成扁平字典（键是路径，值是数值）。
   解析完全交给 pmx_strict_parser（只按头部声明宽度读），并且在每段结束时断言
   「当前位置 == 严格解析器给出的该段结束位置」—— 两套实现只要有一处不一致就会立刻炸，
   所以这个 dump 不会静默漂移。

2. semantic_audit(path)：结构合法之外还要查**语义**：
   骨骼父子自指/成环/根骨 parent 是否为 -1、付与链成环、IK 自指、
   刚体/关节索引与数值、NaN/Inf、重名、空表示枠、材质面数与纹理索引、纹理文件是否存在。

3. --cross：给定「崩溃组」与「可载入组」，输出两张表：
   A. 组内全一致、组间不同（嫌疑清单）
   B. 语义审计里任何一份出现的红旗

用法：
  python tools/pmx_field_diff.py --fields FILE...
  python tools/pmx_field_diff.py --cross --crash A B C --ok X Y
"""
from __future__ import annotations

import argparse
import math
import os
import struct
import sys
from collections import Counter, OrderedDict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pmx_strict_parser as P  # noqa: E402


class Drift(Exception):
    pass


class Cursor:
    """按严格解析器的分段锚点，把每个字段都记下来；段末必须落回锚点。"""

    def __init__(self, data, widths, enc, addUV, expect):
        self.d = data
        self.off = 17
        self.W = widths
        self.enc = enc
        self.au = addUV
        self.expect = expect
        self.v = OrderedDict()

    def u8(self):
        x = self.d[self.off]
        self.off += 1
        return x

    def u16(self):
        x = struct.unpack_from("<H", self.d, self.off)[0]
        self.off += 2
        return x

    def i32(self):
        x = struct.unpack_from("<i", self.d, self.off)[0]
        self.off += 4
        return x

    def f32(self):
        x = struct.unpack_from("<f", self.d, self.off)[0]
        self.off += 4
        return x

    def f3(self):
        return tuple(self.f32() for _ in range(3))

    def text(self):
        n = self.i32()
        if n < 0 or self.off + n > len(self.d):
            raise Drift("bad text length %d at %d" % (n, self.off - 4))
        raw = self.d[self.off:self.off + n]
        self.off += n
        if self.enc == 0:
            if n % 2:
                raise Drift("odd UTF-16 length %d at %d" % (n, self.off - n))
            return raw.decode("utf-16-le", "replace")
        return raw.decode("utf-8", "replace")

    def idx(self, slot):
        s = self.W[slot]
        raw = int.from_bytes(self.d[self.off:self.off + s], "little")
        self.off += s
        return -1 if raw == (1 << (8 * s)) - 1 else raw

    def mark(self, sec):
        want = self.expect[sec][1]
        if self.off != want:
            raise Drift("drift at end of %s: off=%d expected=%d" % (sec, self.off, want))

    def put(self, k, v):
        self.v[k] = v


def dump_fields(path):
    data = open(path, "rb").read()
    pr = P.Reader(data, {})
    P._parse_header(pr)
    P._parse_body(pr)
    sec = pr.out.sections
    c = Cursor(data, pr.out.widths, pr.out.encoding, pr.out.additional_uv, sec)
    c.put("$.size", len(data))
    c.put("$.version", pr.out.version)
    c.put("$.encoding", pr.out.encoding)
    c.put("$.additional_uv", pr.out.additional_uv)
    for k, v in pr.out.widths.items():
        c.put("$.w." + k, v)
    c.put("$.model_name", c.text())
    c.text()
    c.put("$.comment", c.text())
    c.text()
    c.mark("model_info")

    nv = c.i32()
    c.put("$.n_vertices", nv)
    for i in range(nv):
        c.put("v%d.pos" % i, c.f3())
        c.put("v%d.nrm" % i, c.f3())
        c.put("v%d.uv" % i, (c.f32(), c.f32()))
        for k in range(c.au * 4):
            c.put("v%d.auv%d" % (i, k), c.f32())
        st = c.u8()
        c.put("v%d.skin" % i, st)
        if st == 0:
            c.put("v%d.b0" % i, c.idx("bone_index_size"))
        elif st == 1:
            c.put("v%d.b0" % i, c.idx("bone_index_size"))
            c.put("v%d.b1" % i, c.idx("bone_index_size"))
            c.put("v%d.w0" % i, c.f32())
        elif st == 2:
            for k in range(4):
                c.put("v%d.b%d" % (i, k), c.idx("bone_index_size"))
            for k in range(4):
                c.put("v%d.w%d" % (i, k), c.f32())
        elif st == 3:
            c.put("v%d.b0" % i, c.idx("bone_index_size"))
            c.put("v%d.b1" % i, c.idx("bone_index_size"))
            c.put("v%d.w0" % i, c.f32())
            c.put("v%d.sdefC" % i, c.f3())
            c.put("v%d.sdefR0" % i, c.f3())
            c.put("v%d.sdefR1" % i, c.f3())
        else:
            for k in range(4):
                c.put("v%d.b%d" % (i, k), c.idx("bone_index_size"))
            for k in range(4):
                c.put("v%d.w%d" % (i, k), c.f32())
        c.put("v%d.edge" % i, c.f32())
    c.mark("vertices")

    ni = c.i32()
    c.put("$.n_indices", ni)
    for i in range(ni):
        c.put("idx%d" % i, c.idx("vertex_index_size"))
    c.mark("indices")

    nt = c.i32()
    c.put("$.n_textures", nt)
    for i in range(nt):
        c.put("tex%d" % i, c.text())
    c.mark("textures")

    nm = c.i32()
    c.put("$.n_materials", nm)
    for i in range(nm):
        c.put("mat%d.name" % i, c.text())
        c.put("mat%d.name_en" % i, c.text())
        c.put("mat%d.diffuse" % i, tuple(c.f32() for _ in range(4)))
        c.put("mat%d.specular" % i, c.f3())
        c.put("mat%d.specularity" % i, c.f32())
        c.put("mat%d.ambient" % i, c.f3())
        c.put("mat%d.draw_flag" % i, c.u8())
        c.put("mat%d.edge_color" % i, tuple(c.f32() for _ in range(4)))
        c.put("mat%d.edge_size" % i, c.f32())
        c.put("mat%d.tex" % i, c.idx("texture_index_size"))
        c.put("mat%d.sphere" % i, c.idx("texture_index_size"))
        c.put("mat%d.sphere_mode" % i, c.u8())
        ct = c.u8()
        c.put("mat%d.common_toon" % i, ct)
        c.put("mat%d.toon" % i, c.u8() if ct else c.idx("texture_index_size"))
        c.put("mat%d.memo" % i, c.text())
        c.put("mat%d.index_count" % i, c.i32())
    c.mark("materials")

    nb = c.i32()
    c.put("$.n_bones", nb)
    for i in range(nb):
        c.put("bone%d.name" % i, c.text())
        c.put("bone%d.name_en" % i, c.text())
        c.put("bone%d.pos" % i, c.f3())
        c.put("bone%d.parent" % i, c.idx("bone_index_size"))
        c.put("bone%d.layer" % i, c.i32())
        fl = c.u16()
        c.put("bone%d.flags" % i, fl)
        if fl & 1:
            c.put("bone%d.tail" % i, c.idx("bone_index_size"))
        else:
            c.put("bone%d.tail_off" % i, c.f3())
        if fl & 0x300:
            c.put("bone%d.append_parent" % i, c.idx("bone_index_size"))
            c.put("bone%d.append_weight" % i, c.f32())
        if fl & 0x400:
            c.put("bone%d.fixed_axis" % i, c.f3())
        if fl & 0x800:
            c.put("bone%d.local_x" % i, c.f3())
            c.put("bone%d.local_z" % i, c.f3())
        if fl & 0x2000:
            c.put("bone%d.external_key" % i, c.i32())
        if fl & 0x20:
            c.put("bone%d.ik_target" % i, c.idx("bone_index_size"))
            c.put("bone%d.ik_loop" % i, c.i32())
            c.put("bone%d.ik_angle_limit" % i, c.f32())
            nl = c.i32()
            c.put("bone%d.ik_links" % i, nl)
            for k in range(nl):
                c.put("bone%d.lk%d.bone" % (i, k), c.idx("bone_index_size"))
                al = c.u8()
                c.put("bone%d.lk%d.angle_limit" % (i, k), al)
                if al:
                    c.put("bone%d.lk%d.min" % (i, k), c.f3())
                    c.put("bone%d.lk%d.max" % (i, k), c.f3())
    c.mark("bones")

    nmo = c.i32()
    c.put("$.n_morphs", nmo)
    for i in range(nmo):
        c.put("morph%d.name" % i, c.text())
        c.put("morph%d.name_en" % i, c.text())
        c.put("morph%d.category" % i, c.u8())
        mt = c.u8()
        c.put("morph%d.type" % i, mt)
        n = c.i32()
        c.put("morph%d.n_offsets" % i, n)
        for k in range(n):
            if mt == 0:
                c.put("morph%d.o%d.morph" % (i, k), c.idx("morph_index_size"))
                c.put("morph%d.o%d.weight" % (i, k), c.f32())
            elif mt == 1:
                c.put("morph%d.o%d.vertex" % (i, k), c.idx("vertex_index_size"))
                c.put("morph%d.o%d.offset" % (i, k), c.f3())
            elif mt == 2:
                c.put("morph%d.o%d.bone" % (i, k), c.idx("bone_index_size"))
                c.put("morph%d.o%d.translation" % (i, k), c.f3())
                c.put("morph%d.o%d.rotation" % (i, k), tuple(c.f32() for _ in range(4)))
            elif 3 <= mt <= 7:
                c.put("morph%d.o%d.vertex" % (i, k), c.idx("vertex_index_size"))
                c.put("morph%d.o%d.offset" % (i, k), tuple(c.f32() for _ in range(4)))
            elif mt == 8:
                c.put("morph%d.o%d.material" % (i, k), c.idx("material_index_size"))
                c.put("morph%d.o%d.calc_mode" % (i, k), c.u8())
                for name, cnt in (("diffuse", 4), ("specular", 3), ("specularity", 1), ("ambient", 3),
                                  ("edge_color", 4), ("edge_size", 1), ("tex_coef", 4),
                                  ("sphere_coef", 4), ("toon_coef", 4)):
                    c.put("morph%d.o%d.%s" % (i, k, name), tuple(c.f32() for _ in range(cnt)))
            elif mt == 9:
                c.put("morph%d.o%d.morph" % (i, k), c.idx("morph_index_size"))
                c.put("morph%d.o%d.value" % (i, k), c.f32())
            elif mt == 10:
                c.put("morph%d.o%d.rigidbody" % (i, k), c.idx("rigidbody_index_size"))
                c.put("morph%d.o%d.local" % (i, k), c.u8())
                c.put("morph%d.o%d.velocity" % (i, k), c.f3())
                c.put("morph%d.o%d.torque" % (i, k), c.f3())
    c.mark("morphs")

    nf = c.i32()
    c.put("$.n_frames", nf)
    for i in range(nf):
        c.put("frame%d.name" % i, c.text())
        c.put("frame%d.name_en" % i, c.text())
        c.put("frame%d.special" % i, c.u8())
        n = c.i32()
        c.put("frame%d.n_elements" % i, n)
        for k in range(n):
            t = c.u8()
            c.put("frame%d.e%d.target" % (i, k), t)
            c.put("frame%d.e%d.index" % (i, k),
                  c.idx("bone_index_size" if t == 0 else "morph_index_size"))
    c.mark("frames")

    nr = c.i32()
    c.put("$.n_rigid_bodies", nr)
    for i in range(nr):
        c.put("rb%d.name" % i, c.text())
        c.put("rb%d.name_en" % i, c.text())
        c.put("rb%d.bone" % i, c.idx("bone_index_size"))
        c.put("rb%d.group" % i, c.u8())
        c.put("rb%d.mask" % i, c.u16())
        c.put("rb%d.shape" % i, c.u8())
        c.put("rb%d.size" % i, c.f3())
        c.put("rb%d.pos" % i, c.f3())
        c.put("rb%d.rot" % i, c.f3())
        c.put("rb%d.mass" % i, c.f32())
        c.put("rb%d.move_damping" % i, c.f32())
        c.put("rb%d.rot_damping" % i, c.f32())
        c.put("rb%d.restitution" % i, c.f32())
        c.put("rb%d.friction" % i, c.f32())
        c.put("rb%d.mode" % i, c.u8())
    c.mark("rigid_bodies")

    nj = c.i32()
    c.put("$.n_joints", nj)
    for i in range(nj):
        c.put("jt%d.name" % i, c.text())
        c.put("jt%d.name_en" % i, c.text())
        c.put("jt%d.type" % i, c.u8())
        c.put("jt%d.a" % i, c.idx("rigidbody_index_size"))
        c.put("jt%d.b" % i, c.idx("rigidbody_index_size"))
        c.put("jt%d.pos" % i, c.f3())
        c.put("jt%d.rot" % i, c.f3())
        c.put("jt%d.t_min" % i, c.f3())
        c.put("jt%d.t_max" % i, c.f3())
        c.put("jt%d.r_min" % i, c.f3())
        c.put("jt%d.r_max" % i, c.f3())
        c.put("jt%d.spring_t" % i, c.f3())
        c.put("jt%d.spring_r" % i, c.f3())
    c.mark("joints")

    if pr.out.version >= 2.1:
        ns = c.i32()
        c.put("$.n_soft_bodies", ns)
        for i in range(ns):
            c.put("sb%d.name" % i, c.text())
            c.put("sb%d.name_en" % i, c.text())
            c.put("sb%d.shape" % i, c.u8())
            c.put("sb%d.material" % i, c.idx("material_index_size"))
            c.put("sb%d.group" % i, c.u8())
            c.put("sb%d.mask" % i, c.u16())
            c.put("sb%d.flags" % i, c.u8())
            for name in ("blink", "cluster"):
                c.put("sb%d.%s" % (i, name), c.i32())
            for name in ("total_mass", "collision_margin"):
                c.put("sb%d.%s" % (i, name), c.f32())
            c.put("sb%d.aero" % i, c.i32())
            for k in range(12):
                c.put("sb%d.config%d" % (i, k), c.f32())
            for k in range(6):
                c.put("sb%d.cluster%d" % (i, k), c.f32())
            for k in range(4):
                c.put("sb%d.iter%d" % (i, k), c.i32())
            for k in range(3):
                c.put("sb%d.material_coef%d" % (i, k), c.f32())
            na = c.i32()
            c.put("sb%d.n_anchors" % i, na)
            for k in range(na):
                c.put("sb%d.a%d.rb" % (i, k), c.idx("rigidbody_index_size"))
                c.put("sb%d.a%d.vertex" % (i, k), c.idx("vertex_index_size"))
                c.put("sb%d.a%d.near" % (i, k), c.u8())
            np_ = c.i32()
            c.put("sb%d.n_pins" % i, np_)
            for k in range(np_):
                c.put("sb%d.pin%d" % (i, k), c.idx("vertex_index_size"))
        c.mark("soft_bodies")
    else:
        c.put("$.n_soft_bodies", 0)
    c.put("$.end", c.off)
    return c.v


# ------------------------------------------------------------------ 语义审计

def _finite(x):
    if isinstance(x, tuple):
        return all(_finite(y) for y in x)
    if isinstance(x, float):
        return math.isfinite(x)
    return True


def semantic_audit(path, texture_dir=None):
    """返回 (problems, facts)。problems 是红旗列表，facts 是要人工看的数字。"""
    f = dump_fields(path)
    problems = []
    facts = OrderedDict()

    base = texture_dir if texture_dir is not None else os.path.dirname(path)

    # 1. 骨骼图
    nb = f["$.n_bones"]
    names = [f["bone%d.name" % i] for i in range(nb)]
    facts["bones"] = [(i, f["bone%d.name" % i], f["bone%d.parent" % i], f["bone%d.layer" % i],
                       f["bone%d.flags" % i],
                       f.get("bone%d.append_parent" % i, "-"),
                       f.get("bone%d.append_weight" % i, "-")) for i in range(nb)]
    dup = [n for n, c in Counter(names).items() if c > 1]
    if dup:
        problems.append("duplicate bone names: %r" % dup)
    for i in range(nb):
        p = f["bone%d.parent" % i]
        if p == i:
            problems.append("bone[%d] %r has itself as its parent" % (i, names[i]))
        if p < -1 or p >= nb:
            problems.append("bone[%d] %r parent=%d is out of range" % (i, names[i], p))
        if p != -1:
            seen = {i}
            cur = p
            steps = 0
            while cur != -1 and steps <= nb + 1:
                if cur in seen:
                    problems.append("the parent chain of bone[%d] %r is cyclic" % (i, names[i]))
                    break
                seen.add(cur)
                cur = f.get("bone%d.parent" % cur, -1)
                steps += 1
    roots = [i for i in range(nb) if f["bone%d.parent" % i] == -1]
    facts["root_bones"] = roots
    if not roots:
        problems.append("there is no root bone with parent == -1 (MMD needs one root)")

    # 付与链
    for i in range(nb):
        ap = f.get("bone%d.append_parent" % i)
        if ap is None:
            continue
        if ap == i:
            problems.append("bone[%d] %r has itself as its append parent" % (i, names[i]))
        elif ap < 0 or ap >= nb:
            problems.append("bone[%d] %r append parent=%d is out of range" % (i, names[i], ap))
        else:
            seen = {i}
            cur = ap
            while cur != -1 and cur not in seen:
                seen.add(cur)
                cur = f.get("bone%d.append_parent" % cur, -1) if f.get("bone%d.append_parent" % cur) is not None else -1
                if cur == -1:
                    break
            if cur in seen and cur != -1:
                problems.append("the append chain of bone[%d] %r is cyclic" % (i, names[i]))

    # IK
    for i in range(nb):
        if not (f["bone%d.flags" % i] & 0x20):
            continue
        tgt = f["bone%d.ik_target" % i]
        if tgt == i:
            problems.append("bone[%d] %r has itself as its IK target" % (i, names[i]))
        if tgt < 0 or tgt >= nb:
            problems.append("bone[%d] %r IK target=%d is out of range" % (i, names[i], tgt))
        loop = f["bone%d.ik_loop" % i]
        if loop < 0 or loop > 1000:
            problems.append("bone[%d] %r ik_loop=%d is outside the allowed range" % (i, names[i], loop))
        nl = f["bone%d.ik_links" % i]
        if nl == 0:
            problems.append("bone[%d] %r has IK but no link" % (i, names[i]))
        for k in range(nl):
            b = f["bone%d.lk%d.bone" % (i, k)]
            if b == i:
                problems.append("bone[%d] %r has IK link %d pointing at itself" % (i, names[i], k))
            if b < 0 or b >= nb:
                problems.append("bone[%d] %r IK link %d = %d is out of range" % (i, names[i], k, b))
            if f.get("bone%d.lk%d.angle_limit" % (i, k)):
                lo = f["bone%d.lk%d.min" % (i, k)]
                hi = f["bone%d.lk%d.max" % (i, k)]
                if any(a > b for a, b in zip(lo, hi)):
                    problems.append("bone[%d] %r IK link %d has angle limits min > max: %r %r" % (i, names[i], k, lo, hi))

    # 2. 刚体
    nr = f["$.n_rigid_bodies"]
    for i in range(nr):
        b = f["rb%d.bone" % i]
        if b != -1 and (b < 0 or b >= nb):
            problems.append("rb[%d] bone=%d is out of range" % (i, b))
        if not 0 <= f["rb%d.group" % i] <= 15:
            problems.append("rb[%d] group=%d is out of range 0..15" % (i, f["rb%d.group" % i]))
        if f["rb%d.shape" % i] not in (0, 1, 2):
            problems.append("rb[%d] shape=%d is out of range 0..2" % (i, f["rb%d.shape" % i]))
        if f["rb%d.mode" % i] not in (0, 1, 2):
            problems.append("rb[%d] mode=%d is out of range 0..2" % (i, f["rb%d.mode" % i]))
        if any(s <= 0 for s in f["rb%d.size" % i]):
            problems.append("rb[%d] size has a non-positive component: %r" % (i, f["rb%d.size" % i]))
        if f["rb%d.mass" % i] < 0:
            problems.append("rb[%d] mass=%r < 0" % (i, f["rb%d.mass" % i]))

    # 3. 关节
    nj = f["$.n_joints"]
    for i in range(nj):
        if f["jt%d.type" % i] > 5:
            problems.append("jt[%d] type=%d is out of range 0..5" % (i, f["jt%d.type" % i]))
        a, b = f["jt%d.a" % i], f["jt%d.b" % i]
        if not 0 <= a < nr:
            problems.append("jt[%d] bodyA=%d is out of range (rigid body count %d)" % (i, a, nr))
        if not 0 <= b < nr:
            problems.append("jt[%d] bodyB=%d is out of range (rigid body count %d)" % (i, b, nr))
        if a == b:
            problems.append("jt[%d] points both bodies at the same rigid body (%d)" % (i, a))

    # 4. 形态
    nmo = f["$.n_morphs"]
    for i in range(nmo):
        mt = f["morph%d.type" % i]
        if mt not in range(11):
            problems.append("morph[%d] type=%d is out of range 0..10" % (i, mt))
        n = f["morph%d.n_offsets" % i]
        for k in range(n):
            if mt == 0:
                m = f["morph%d.o%d.morph" % (i, k)]
                if m == i:
                    problems.append("morph[%d] %r is a group morph that points at itself (MMD would expand it forever)" % (i, f["morph%d.name" % i]))
                if m != -1 and not 0 <= m < nmo:
                    problems.append("morph[%d] group morph element %d is out of range" % (i, m))
            elif mt == 1:
                v = f["morph%d.o%d.vertex" % (i, k)]
                if not 0 <= v < f["$.n_vertices"]:
                    problems.append("morph[%d] vertex element %d is out of range" % (i, v))
            elif mt == 2:
                b = f["morph%d.o%d.bone" % (i, k)]
                if not 0 <= b < nb:
                    problems.append("morph[%d] bone element %d is out of range" % (i, b))
            elif 3 <= mt <= 7:
                v = f["morph%d.o%d.vertex" % (i, k)]
                if not 0 <= v < f["$.n_vertices"]:
                    problems.append("morph[%d] UV element %d is out of range" % (i, v))
            elif mt == 9:
                m = f["morph%d.o%d.morph" % (i, k)]
                if m != -1 and not 0 <= m < nmo:
                    problems.append("morph[%d] Flip element %d is out of range" % (i, m))
            elif mt == 10:
                r = f["morph%d.o%d.rigidbody" % (i, k)]
                if not 0 <= r < nr:
                    problems.append("morph[%d] Impulse rigid body %d is out of range" % (i, r))

    # 5. 表示枠
    nf = f["$.n_frames"]
    facts["frames"] = [(f["frame%d.name" % i], f["frame%d.special" % i], f["frame%d.n_elements" % i])
                       for i in range(nf)]
    for i in range(nf):
        if f["frame%d.special" % i] not in (0, 1):
            problems.append("frame[%d] special=%d is not 0/1" % (i, f["frame%d.special" % i]))
        n = f["frame%d.n_elements" % i]
        for k in range(n):
            t = f["frame%d.e%d.target" % (i, k)]
            v = f["frame%d.e%d.index" % (i, k)]
            if t not in (0, 1):
                problems.append("frame[%d] element target=%d is not 0/1" % (i, t))
            elif t == 0:
                if not 0 <= v < nb:
                    problems.append("frame[%d] bone element %d is out of range" % (i, v))
            else:
                if not 0 <= v < nmo:
                    problems.append("frame[%d] morph element %d is out of range" % (i, v))

    # 6. 材质 + 纹理
    nm = f["$.n_materials"]
    total = sum(f["mat%d.index_count" % i] for i in range(nm))
    facts["material_index_sum"] = total
    facts["n_indices"] = f["$.n_indices"]
    if total != f["$.n_indices"]:
        problems.append("the sum of the material face counts %d != the face index count %d" % (total, f["$.n_indices"]))
    nt = f["$.n_textures"]
    facts["textures"] = [f["tex%d" % i] for i in range(nt)]
    facts["textures_exist"] = []
    for i in range(nt):
        rel = f["tex%d" % i].replace("\\", "/")
        facts["textures_exist"].append(os.path.isfile(os.path.join(base, rel)))
    for i in range(nm):
        for key in ("tex", "sphere", "toon"):
            v = f["mat%d.%s" % (i, key)]
            if v != -1 and not 0 <= v < nt:
                problems.append("mat[%d].%s=%d is out of range (texture count %d)" % (i, key, v, nt))

    # 7. NaN / Inf
    bad = [k for k, v in f.items() if isinstance(v, (float, tuple)) and not _finite(v)]
    if bad:
        problems.append("NaN/Inf fields: %r" % bad[:8])

    return problems, facts


def _uniform(values):
    return len(set(values)) == 1


def cross(crash, ok):
    fields = {p: dump_fields(p) for p in crash + ok}
    keys = OrderedDict()
    for v in fields.values():
        for k in v:
            keys[k] = None
    rows = []
    for k in keys:
        cs = [fields[p].get(k, "<absent>") for p in crash]
        ws = [fields[p].get(k, "<absent>") for p in ok]
        if _uniform(cs) and _uniform(ws) and cs[0] != ws[0]:
            rows.append((k, cs[0], ws[0]))
    return rows, fields


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fields", nargs="*", default=[])
    ap.add_argument("--cross", action="store_true")
    ap.add_argument("--crash", nargs="*", default=[])
    ap.add_argument("--ok", nargs="*", default=[])
    ap.add_argument("--audit", nargs="*", default=[])
    args = ap.parse_args()

    for p in args.fields:
        print("=== fields %s" % p)
        for k, v in dump_fields(p).items():
            print("   %-28s %r" % (k, v))

    if args.cross:
        rows, fields = cross(args.crash, args.ok)
        print("=== uniform inside each group and different across groups (suspect list): %d rows" % len(rows))
        for k, cv, wv in rows:
            print("   %-30s crash=%r   ok=%r" % (k, cv, wv))
        print()
        print("   crash group field count:", {os.path.basename(p): len(fields[p]) for p in args.crash})
        print("   loadable group field count:", {os.path.basename(p): len(fields[p]) for p in args.ok})

    for p in args.audit:
        problems, facts = semantic_audit(p)
        print("=== audit %s" % p)
        print("   n_vertices=%s n_indices=%s n_bones=%s n_morphs=%s n_frames=%s n_rb=%s n_joints=%s"
              % (facts.get("n_vertices", "-"), facts.get("n_indices", "-"), None, None, None, None, None)
              if False else "   bones: %s" % (facts["bones"],))
        print("   root_bones: %s" % (facts["root_bones"],))
        print("   frames: %s" % (facts["frames"],))
        print("   textures: %s  exists=%s" % (facts["textures"], facts["textures_exist"]))
        print("   material_index_sum=%s n_indices=%s" % (facts["material_index_sum"], facts["n_indices"]))
        print("   PROBLEMS(%d): %s" % (len(problems), problems if problems else "none"))


if __name__ == "__main__":
    main()
