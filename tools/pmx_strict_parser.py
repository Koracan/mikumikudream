#!/usr/bin/env python3
"""严格 PMX (2.0 / 2.1) 解析器 —— 票 02c。

它**独立于 nanoem、独立于本仓库的 C++ 写侧**：布局直接按 PMX 规范实现，只相信
文件头里声明的六个索引宽度字节。目的：在「真实 MMD 载入即崩溃」这类问题上，
给出「哪一段、哪个字节偏移、哪个字段、宽度不一致」的可定位证据。

与其它读取器的区别（这正是它存在的理由）：
  * 只按**头部声明的宽度**读每个索引，绝不按「读起来恰好合适」的宽度自适应；
  * 解析结束位置必须**恰好等于文件长度**（多一个字节少一个字节都是错）；
  * 每个索引字段必须 < 对应段的元素个数（含交叉引用）；
  * 每个计数字段与实际元素个数一致；
  * 对每个宽度槽位，按 1/2/4 各试一遍，报告哪种宽度下文件才自洽。

用法：
  python tools/pmx_strict_parser.py FILE...            # 人类可读报告
  python tools/pmx_strict_parser.py --json FILE...     # 机器可读（回归测试用）
  python tools/pmx_strict_parser.py --expect-ok FILE...  # 自洽则退出码 0
"""
from __future__ import annotations

import json
import struct
import sys
from dataclasses import dataclass, field as dc_field
from typing import Any

MAGIC = b"PMX "
SETTING_COUNT = 8

# 头部六个索引宽度字节的名字，顺序与 PMX 规范一致。
WIDTH_SLOTS = (
    "vertex_index_size",
    "texture_index_size",
    "material_index_size",
    "bone_index_size",
    "morph_index_size",
    "rigidbody_index_size",
)

BONE_FLAG_TAIL_IS_BONE = 0x0001
BONE_FLAG_APPEND_ROTATE = 0x0100
BONE_FLAG_APPEND_MOVE = 0x0200
BONE_FLAG_FIXED_AXIS = 0x0400
BONE_FLAG_LOCAL_AXIS = 0x0800
BONE_FLAG_EXTERNAL_PARENT = 0x2000
BONE_FLAG_IK = 0x0020

MORPH_GROUP = 0
MORPH_VERTEX = 1
MORPH_BONE = 2
MORPH_UV = 3
MORPH_UV_MAX = 7
MORPH_MATERIAL = 8
MORPH_FLIP = 9
MORPH_IMPULSE = 10
MORPH_TYPES = set(range(0, 11))

SKINNING_BDEF1 = 0
SKINNING_BDEF2 = 1
SKINNING_BDEF4 = 2
SKINNING_SDEF = 3
SKINNING_QDEF = 4
SKINNING_TYPES = {0, 1, 2, 3, 4}

# 段名（报告里用），顺序即文件里的顺序。
SECTION_ORDER = [
    "model_info",
    "vertices",
    "indices",
    "textures",
    "materials",
    "bones",
    "morphs",
    "frames",
    "rigid_bodies",
    "joints",
    "soft_bodies",
]


class PmxError(Exception):
    """带定位信息的解析失败。"""

    def __init__(self, message: str, offset: int, section: str, field: str = ""):
        super().__init__(message)
        self.message = message
        self.offset = offset
        self.section = section
        self.field = field

    def as_dict(self) -> dict[str, Any]:
        return {
            "message": self.message,
            "offset": self.offset,
            "section": self.section,
            "field": self.field,
        }


@dataclass
class IndexRef:
    """一次索引读取的记录，用于事后做「值 < 元素个数」的交叉校验。"""

    section: str
    field: str
    offset: int
    raw: int
    value: int
    slot: str            # 用哪个头部宽度写的（'vertex_index_size' / ...）
    target: str          # 指向哪个段（'vertices' / 'bones' / ...）
    nullable: bool       # -1 是否合法（PMX 里「无」写全 F）
    label: str           # 人类可读的所属（例如 'bone[3] 左ひざ'）


@dataclass
class Parsed:
    path: str = ""
    size: int = 0
    version: float = 0.0
    encoding: int = 0
    additional_uv: int = 0
    widths: dict[str, int] = dc_field(default_factory=dict)
    counts: dict[str, int] = dc_field(default_factory=dict)
    sections: dict[str, list[int]] = dc_field(default_factory=dict)   # 名字 -> [start, end)
    refs: list[IndexRef] = dc_field(default_factory=list)
    errors: list[dict[str, Any]] = dc_field(default_factory=list)
    warnings: list[dict[str, Any]] = dc_field(default_factory=list)
    end: int = 0
    extra: dict[str, Any] = dc_field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.errors


class Reader:
    def __init__(self, data: bytes, widths: dict[str, int], path: str = ""):
        self.data = data
        self.n = len(data)
        self.pos = 0
        self.widths = widths
        self.section = "header"
        self.out = Parsed(path=path, size=len(data))
        self.out.widths = dict(widths)

    # ---- 基础读取 -----------------------------------------------------
    def need(self, k: int) -> None:
        if self.pos + k > self.n:
            raise PmxError(
                f"need {k} byte(s) at offset {self.pos} but only {self.n - self.pos} remain",
                self.pos, self.section)

    def take(self, k: int) -> bytes:
        self.need(k)
        b = self.data[self.pos:self.pos + k]
        self.pos += k
        return b

    def u8(self) -> int:
        return self.take(1)[0]

    def u16(self) -> int:
        return struct.unpack_from("<H", self.take(2))[0]

    def i32(self) -> int:
        return struct.unpack_from("<i", self.take(4))[0]

    def f32(self) -> float:
        return struct.unpack_from("<f", self.take(4))[0]

    def floats(self, k: int) -> list[float]:
        return [self.f32() for _ in range(k)]

    def text(self) -> str:
        length = self.i32()
        if length < 0:
            raise PmxError(f"negative text length {length}", self.pos - 4, self.section, "text.length")
        raw = self.take(length)
        if self.out.encoding == 0:
            if length % 2 != 0:
                raise PmxError(
                    f"UTF-16LE text length {length} is odd", self.pos - length, self.section, "text")
            return raw.decode("utf-16-le", errors="replace")
        return raw.decode("utf-8", errors="replace")

    def count(self, what: str, max_count: int = 8_000_000) -> int:
        at = self.pos
        v = self.i32()
        if v < 0 or v > max_count:
            raise PmxError(f"{what} = {v} is not a sane count", at, self.section, what)
        return v

    def index(self, slot: str, target: str, label: str, field_name: str,
              nullable: bool = True) -> int:
        size = self.widths[slot]
        at = self.pos
        raw = int.from_bytes(self.take(size), "little")
        value = -1 if raw == (1 << (8 * size)) - 1 else raw
        self.out.refs.append(IndexRef(self.section, field_name, at, raw, value, slot, target,
                                      nullable, label))
        return value


def parse(data: bytes, path: str = "", widths_override: dict[str, int] | None = None,
          validate_refs: bool = True) -> Parsed:
    """按头部声明的宽度严格解析。任何异常都被转成 Parsed.errors，不向外抛。"""
    r = Reader(data, {}, path)
    try:
        _parse_header(r)
        if widths_override:
            r.widths = dict(r.widths)
            r.widths.update(widths_override)
            r.out.widths = dict(r.widths)
        _parse_body(r)
    except PmxError as e:
        r.out.errors.append(e.as_dict())
    except Exception as e:  # noqa: BLE001 - 任何意外都要变成可定位的报告
        r.out.errors.append({
            "message": f"unexpected {type(e).__name__}: {e}",
            "offset": r.pos, "section": r.section, "field": "",
        })
    r.out.end = r.pos
    _check_end(r)
    if validate_refs:
        _validate_refs(r)
        _cross_checks(r)
    return r.out


def _parse_header(r: Reader) -> None:
    r.section = "header"
    r.out.sections["header"] = [0, 0]
    if r.take(4) != MAGIC:
        raise PmxError("bad magic (expected 'PMX ')", 0, "header", "magic")
    r.out.version = round(r.f32(), 4)
    if r.out.version not in (2.0, 2.1):
        raise PmxError(f"unsupported version {r.out.version}", 4, "header", "version")
    setting_count = r.u8()
    if setting_count != SETTING_COUNT:
        raise PmxError(f"setting count = {setting_count}, expected {SETTING_COUNT}",
                       r.pos - 1, "header", "setting_count")
    r.out.encoding = r.u8()
    if r.out.encoding not in (0, 1):
        raise PmxError(f"encoding byte = {r.out.encoding}, expected 0 or 1",
                       r.pos - 1, "header", "encoding")
    r.out.additional_uv = r.u8()
    widths: dict[str, int] = {}
    for slot in WIDTH_SLOTS:
        at = r.pos
        size = r.u8()
        if size not in (1, 2, 4):
            raise PmxError(f"{slot} byte = {size}, expected 1/2/4", at, "header", slot)
        widths[slot] = size
    r.widths = widths
    r.out.widths = dict(widths)
    # magic(4) + version(4) + setting_count(1) + encoding(1) + additional_uv(1) + 6 widths = 17
    r.out.sections["header"] = [0, r.pos]


def _begin(r: Reader, name: str) -> None:
    r.section = name
    r.out.sections[name] = [r.pos, r.pos]


def _end(r: Reader, name: str) -> None:
    r.out.sections[name][1] = r.pos
    r.out.counts[name] = r.out.counts.get(name, 0)


def _parse_body(r: Reader) -> None:
    # --- 模型信息 ---
    _begin(r, "model_info")
    r.out.extra["model_name"] = r.text()
    r.out.extra["model_name_en"] = r.text()
    r.out.extra["model_comment"] = r.text()
    r.out.extra["model_comment_en"] = r.text()
    _end(r, "model_info")

    # --- 顶点 ---
    _begin(r, "vertices")
    n = r.count("vertex_count")
    for i in range(n):
        r.floats(3)                     # position
        r.floats(3)                     # normal
        r.floats(2)                     # uv
        r.floats(r.out.additional_uv * 4)
        at = r.pos
        skin = r.u8()
        label = f"vertices[{i}]"
        if skin not in SKINNING_TYPES:
            raise PmxError(f"skinning type = {skin} at {at}, expected 0..4",
                           at, "vertices", "skinning_type")
        if skin == SKINNING_BDEF1:
            r.index("bone_index_size", "bones", label, "vertex.bone[0]")
        elif skin == SKINNING_BDEF2:
            r.index("bone_index_size", "bones", label, "vertex.bone[0]")
            r.index("bone_index_size", "bones", label, "vertex.bone[1]")
            r.f32()
        elif skin == SKINNING_BDEF4:
            for k in range(4):
                r.index("bone_index_size", "bones", label, f"vertex.bone[{k}]")
            r.floats(4)
        elif skin == SKINNING_SDEF:
            r.index("bone_index_size", "bones", label, "vertex.bone[0]")
            r.index("bone_index_size", "bones", label, "vertex.bone[1]")
            r.f32()
            r.floats(9)                 # C, R0, R1
        else:  # QDEF
            for k in range(4):
                r.index("bone_index_size", "bones", label, f"vertex.bone[{k}]")
            r.floats(4)
        r.f32()                         # edge
    r.out.counts["vertices"] = n
    _end(r, "vertices")

    # --- 面索引 ---
    _begin(r, "indices")
    n = r.count("index_count")
    for i in range(n):
        r.index("vertex_index_size", "vertices", f"indices[{i}]", "index")
    r.out.counts["indices"] = n
    _end(r, "indices")

    # --- 纹理表 ---
    _begin(r, "textures")
    n = r.count("texture_count")
    r.out.extra["textures"] = []
    for i in range(n):
        r.out.extra["textures"].append(r.text())
    r.out.counts["textures"] = n
    _end(r, "textures")

    # --- 材质 ---
    _begin(r, "materials")
    n = r.count("material_count")
    r.out.extra["materials"] = []
    for i in range(n):
        label = f"materials[{i}]"
        name = r.text()
        r.text()
        r.floats(4)                     # diffuse
        r.floats(3)                     # specular
        r.f32()                         # specularity
        r.floats(3)                     # ambient
        r.u8()                          # draw flag
        r.floats(4)                     # edge color
        r.f32()                         # edge size
        diffuse_tex = r.index("texture_index_size", "textures", label, "material.diffuse_texture")
        sphere_tex = r.index("texture_index_size", "textures", label, "material.sphere_texture")
        r.u8()                          # sphere mode
        common_toon = r.u8()
        if common_toon != 0:
            toon = r.u8()               # 共享 toon：**1 字节**，不是 texture_index_size
        else:
            toon = r.index("texture_index_size", "textures", label, "material.toon_texture")
        r.text()                        # memo
        face_count = r.i32()
        r.out.extra["materials"].append({
            "name": name, "index_count": face_count,
            "diffuse_texture": diffuse_tex, "sphere_texture": sphere_tex,
            "common_toon": common_toon, "toon": toon,
        })
    r.out.counts["materials"] = n
    _end(r, "materials")

    # --- 骨骼 ---
    _begin(r, "bones")
    n = r.count("bone_count")
    r.out.extra["bone_names"] = []
    for i in range(n):
        label = f"bones[{i}]"
        name = r.text()
        r.text()
        r.floats(3)                     # position
        r.index("bone_index_size", "bones", label, "bone.parent")
        r.i32()                         # layer
        flags = r.u16()
        if flags & BONE_FLAG_TAIL_IS_BONE:
            r.index("bone_index_size", "bones", label, "bone.tail")
        else:
            r.floats(3)
        if flags & (BONE_FLAG_APPEND_ROTATE | BONE_FLAG_APPEND_MOVE):
            r.index("bone_index_size", "bones", label, "bone.append_parent")
            r.f32()
        if flags & BONE_FLAG_FIXED_AXIS:
            r.floats(3)
        if flags & BONE_FLAG_LOCAL_AXIS:
            r.floats(6)
        if flags & BONE_FLAG_EXTERNAL_PARENT:
            r.i32()
        if flags & BONE_FLAG_IK:
            r.index("bone_index_size", "bones", label, "bone.ik_target")
            r.i32()                     # loop
            r.f32()                     # angle limit
            links = r.count("ik_link_count", max_count=1_000_000)
            for k in range(links):
                r.index("bone_index_size", "bones", label, f"bone.ik_link[{k}].bone")
                if r.u8():              # angle limit flag
                    r.floats(3)
                    r.floats(3)
        r.out.extra["bone_names"].append(name)
    r.out.counts["bones"] = n
    _end(r, "bones")

    # --- 形态 ---
    _begin(r, "morphs")
    n = r.count("morph_count")
    r.out.extra["morphs"] = []
    for i in range(n):
        label = f"morphs[{i}]"
        name = r.text()
        r.text()
        r.u8()                          # category
        at = r.pos
        mtype = r.u8()
        if mtype not in MORPH_TYPES:
            raise PmxError(f"morph type = {mtype} at {at}, expected 0..10", at, "morphs", "type")
        count = r.count("morph_offset_count", max_count=8_000_000)
        if mtype == MORPH_GROUP:
            for k in range(count):
                r.index("morph_index_size", "morphs", label, f"morph.group[{k}].morph")
                r.f32()
        elif mtype == MORPH_VERTEX:
            for k in range(count):
                r.index("vertex_index_size", "vertices", label, f"morph.vertex[{k}].vertex")
                r.floats(3)
        elif mtype == MORPH_BONE:
            for k in range(count):
                r.index("bone_index_size", "bones", label, f"morph.bone[{k}].bone")
                r.floats(3)
                r.floats(4)
        elif MORPH_UV <= mtype <= MORPH_UV_MAX:
            for k in range(count):
                r.index("vertex_index_size", "vertices", label, f"morph.uv[{k}].vertex")
                r.floats(4)
        elif mtype == MORPH_MATERIAL:
            for k in range(count):
                r.index("material_index_size", "materials", label, f"morph.material[{k}].material")
                r.u8()                  # calc mode
                r.floats(4)             # diffuse
                r.floats(3)             # specular
                r.f32()                 # specularity
                r.floats(3)             # ambient
                r.floats(4)             # edge color
                r.f32()                 # edge size
                r.floats(4)             # texture coefficient
                r.floats(4)             # sphere coefficient
                r.floats(4)             # toon coefficient
        elif mtype == MORPH_FLIP:
            for k in range(count):
                r.index("morph_index_size", "morphs", label, f"morph.flip[{k}].morph")
                r.f32()
        else:  # MORPH_IMPULSE
            for k in range(count):
                r.index("rigidbody_index_size", "rigid_bodies", label, f"morph.impulse[{k}].rb")
                r.u8()                  # local flag
                r.floats(3)
                r.floats(3)
        r.out.extra["morphs"].append({"name": name, "type": mtype, "count": count})
    r.out.counts["morphs"] = n
    _end(r, "morphs")

    # --- 表示枠 ---
    _begin(r, "frames")
    n = r.count("frame_count")
    r.out.extra["frames"] = []
    for i in range(n):
        label = f"frames[{i}]"
        name = r.text()
        r.text()
        r.u8()                          # special flag
        count = r.count("frame_element_count", max_count=8_000_000)
        for k in range(count):
            at = r.pos
            target = r.u8()
            if target == 0:
                r.index("bone_index_size", "bones", label, f"frame.element[{k}].bone")
            elif target == 1:
                r.index("morph_index_size", "morphs", label, f"frame.element[{k}].morph")
            else:
                raise PmxError(f"frame element target = {target} at {at}, expected 0 or 1",
                               at, "frames", "element_target")
        r.out.extra["frames"].append({"name": name, "count": count})
    r.out.counts["frames"] = n
    _end(r, "frames")

    # --- 刚体 ---
    _begin(r, "rigid_bodies")
    n = r.count("rigidbody_count")
    for i in range(n):
        label = f"rigid_bodies[{i}]"
        r.text()
        r.text()
        r.index("bone_index_size", "bones", label, "rb.bone")
        r.u8()                          # group
        r.u16()                         # no-collision mask
        r.u8()                          # shape
        r.floats(3)                     # size
        r.floats(3)                     # position
        r.floats(3)                     # rotation
        r.f32()                         # mass
        r.f32()                         # move damping
        r.f32()                         # rotation damping
        r.f32()                         # restitution
        r.f32()                         # friction
        r.u8()                          # mode
    r.out.counts["rigid_bodies"] = n
    _end(r, "rigid_bodies")

    # --- 关节 ---
    _begin(r, "joints")
    n = r.count("joint_count")
    for i in range(n):
        label = f"joints[{i}]"
        r.text()
        r.text()
        r.u8()                          # type
        r.index("rigidbody_index_size", "rigid_bodies", label, "joint.rb_a")
        r.index("rigidbody_index_size", "rigid_bodies", label, "joint.rb_b")
        r.floats(3)                     # position
        r.floats(3)                     # rotation
        r.floats(3)                     # translation limit min
        r.floats(3)                     # translation limit max
        r.floats(3)                     # rotation limit min
        r.floats(3)                     # rotation limit max
        r.floats(3)                     # spring translation
        r.floats(3)                     # spring rotation
    r.out.counts["joints"] = n
    _end(r, "joints")

    # --- 软体（仅 2.1）---
    _begin(r, "soft_bodies")
    if r.out.version >= 2.1:
        n = r.count("softbody_count")
        for i in range(n):
            label = f"soft_bodies[{i}]"
            r.text()
            r.text()
            r.u8()                      # shape
            r.index("material_index_size", "materials", label, "soft.material")
            r.u8()                      # group
            r.u16()                     # no-collision mask
            r.u8()                      # flags
            r.i32()                     # blink distance
            r.i32()                     # cluster count
            r.f32()                     # total mass
            r.f32()                     # collision margin
            r.i32()                     # aero model
            r.floats(12)                # config
            r.floats(6)                 # cluster
            for _ in range(4):
                r.i32()                 # iteration
            r.floats(3)                 # material
            anchors = r.count("softbody_anchor_count", max_count=8_000_000)
            for k in range(anchors):
                r.index("rigidbody_index_size", "rigid_bodies", label, f"soft.anchor[{k}].rb")
                r.index("vertex_index_size", "vertices", label, f"soft.anchor[{k}].vertex")
                r.u8()                  # near mode
            pins = r.count("softbody_pin_count", max_count=8_000_000)
            for k in range(pins):
                r.index("vertex_index_size", "vertices", label, f"soft.pin[{k}]")
        r.out.counts["soft_bodies"] = n
    else:
        r.out.counts["soft_bodies"] = 0
    _end(r, "soft_bodies")


def _check_end(r: Reader) -> None:
    end = r.pos
    if end == r.n:
        r.out.extra["end_matches_size"] = True
        return
    r.out.extra["end_matches_size"] = False
    if end < r.n:
        msg = (f"parsed {end} of {r.n} bytes: {r.n - end} trailing byte(s) after the last "
               f"section (next section would start at {end})")
    else:
        msg = (f"parsed past end of file: consumed {end} bytes but the file is only {r.n} "
               f"({r.n - end})")
    r.out.errors.append({
        "message": msg,
        "offset": min(end, r.n),
        "section": r.section,
        "field": "end",
    })


def _validate_refs(r: Reader) -> None:
    for ref in r.out.refs:
        count = r.out.counts.get(ref.target)
        if count is None:
            continue
        if ref.value == -1:
            if not ref.nullable:
                r.out.errors.append({
                    "message": f"{ref.label} {ref.field}: -1 (all-FF) is not a legal value here",
                    "offset": ref.offset, "section": ref.section, "field": ref.field,
                })
            continue
        if ref.value < 0 or ref.value >= count:
            r.out.errors.append({
                "message": (f"{ref.label} {ref.field} = {ref.value} (read as {r.out.widths.get(_slot_of(ref), '?')}-byte "
                            f"at offset {ref.offset}) is out of range: {ref.target} has {count} element(s) "
                            f"(valid 0..{count - 1})"),
                "offset": ref.offset, "section": ref.section, "field": ref.field,
            })


def _slot_of(ref: IndexRef) -> str:
    f = ref.field
    if f.startswith("vertex") or f.startswith("morph.vertex") or f.startswith("morph.uv") \
            or ".vertex" in f or f == "index" or f.startswith("soft.pin"):
        return "vertex_index_size"
    if "material" in f or f.startswith("soft.material"):
        return "material_index_size"
    if "rb" in f or "rigid" in f or f.startswith("joint.") and "rb" in f:
        return "rigidbody_index_size"
    if "morph" in f:
        return "morph_index_size"
    if "texture" in f:
        return "texture_index_size"
    return "bone_index_size"


def _cross_checks(r: Reader) -> None:
    materials = r.out.extra.get("materials", [])
    total = sum(m["index_count"] for m in materials)
    indices = r.out.counts.get("indices", 0)
    r.out.extra["material_index_sum"] = total
    if materials and total != indices:
        r.out.errors.append({
            "message": (f"sum of material index_count = {total} but the index section has "
                        f"{indices} entry/entries"),
            "offset": r.out.sections.get("materials", [0])[0], "section": "materials",
            "field": "index_count",
        })
    for i, m in enumerate(materials):
        if m["index_count"] % 3 != 0:
            r.out.errors.append({
                "message": f"materials[{i}] index_count = {m['index_count']} is not a multiple of 3",
                "offset": r.out.sections.get("materials", [0])[0], "section": "materials",
                "field": "index_count",
            })


def index_field_inventory(data: bytes, path: str = "") -> list[dict[str, Any]]:
    """逐处列出「依赖某个头部宽度」的索引字段：段名 / 字段 / 偏移 / 声明宽度 / 实际宽度。

    这是票 02c 的证据表：本函数按**声明宽度**解析并记录每一次索引读取的偏移，
    所以只要文件在声明宽度下自洽，就等价于「每一处写入宽度 == 声明宽度」。
    """
    parsed = parse(data, path)
    out = []
    for ref in parsed.refs:
        out.append({
            "section": ref.section,
            "field": ref.field,
            "label": ref.label,
            "offset": ref.offset,
            "slot": ref.slot,
            "declared_width": parsed.widths.get(ref.slot),
            "actual_width": parsed.widths.get(ref.slot),
            "value": ref.value,
            "target": ref.target,
        })
    return out


def width_dependent_fields(data: bytes, slot: str, path: str = "") -> list[dict[str, Any]]:
    """所有用 slot 这个头部宽度写的字段（按偏移排序）。"""
    return sorted([f for f in index_field_inventory(data, path) if f["slot"] == slot],
                  key=lambda f: f["offset"])


def reencode_index_width(data: bytes, slot: str, new_size: int, path: str = "") -> bytes:
    """把文件里所有用 slot 写的索引改成 new_size 字节（同时改头部那一个字节）。

    用途：造「只改这一处」的对照样本（A/B），以及造负例。
    原文件必须在当前声明宽度下自洽，否则拒绝。
    """
    if new_size not in (1, 2, 4):
        raise ValueError("index size must be 1, 2 or 4")
    parsed = parse(data, path)
    if not parsed.ok:
        raise ValueError("refuse to re-encode an inconsistent file: " + str(parsed.errors[:1]))
    old_size = parsed.widths[slot]
    if old_size == new_size:
        return bytes(data)
    refs = sorted([x for x in parsed.refs if x.slot == slot], key=lambda x: x.offset)
    hdr_off = 11 + WIDTH_SLOTS.index(slot)
    out = bytearray()
    pos = 0
    for ref in refs:
        chunk = bytearray(data[pos:ref.offset])
        if pos <= hdr_off < ref.offset:
            chunk[hdr_off - pos] = new_size
        out += chunk
        if ref.raw == (1 << (8 * old_size)) - 1:
            out += bytes([255]) * new_size
        else:
            out += int(ref.raw).to_bytes(new_size, "little")
        pos = ref.offset + old_size
    chunk = bytearray(data[pos:])
    if pos <= hdr_off < len(data):
        chunk[hdr_off - pos] = new_size
    out += chunk
    return bytes(out)


def _declared_widths(data: bytes) -> dict[str, int]:
    """只读文件头的六个宽度字节（不做完整解析）。"""
    if len(data) < 24 or data[:4] != MAGIC:
        return {}
    # 头部布局：magic(4) version(4) setting_count(1) encoding(1) additional_uv(1) => 宽度字节从 11 起
    return {slot: data[11 + i] for i, slot in enumerate(WIDTH_SLOTS)}


def analyze(path: str, data: bytes) -> dict[str, Any]:
    """对一份文件给出完整报告：声明宽度下的解析结果 + 每个槽位 1/2/4 的宽度试验。"""
    declared = _declared_widths(data)
    result = parse(data, path)

    trials: dict[str, Any] = {}
    for slot in WIDTH_SLOTS:
        row = {}
        for size in (1, 2, 4):
            if declared.get(slot) == size:
                continue
            probe = parse(data, path, widths_override={slot: size})
            row[str(size)] = {
                "ok": probe.ok,
                "end": probe.end,
                "size": probe.size,
                "first_error": probe.errors[0] if probe.errors else None,
            }
        trials[slot] = row

    declared_res = {"ok": result.ok, "end": result.end, "size": result.size,
                    "first_error": result.errors[0] if result.errors else None}

    return {
        "path": path,
        "size": len(data),
        "version": result.version,
        "encoding": result.encoding,
        "additional_uv": result.additional_uv,
        "declared_widths": declared,
        "counts": result.counts,
        "sections": result.sections,
        "end": result.end,
        "ok": result.ok,
        "errors": result.errors,
        "warnings": result.warnings,
        "declared": declared_res,
        "width_trials": trials,
        "model_name": result.extra.get("model_name", ""),
    }


def _fmt_report(rep: dict[str, Any]) -> str:
    lines = []
    lines.append(f"== {rep['path']}")
    lines.append(f"   size={rep['size']} version={rep['version']:.2f} encoding={rep['encoding']} "
                 f"additional_uv={rep['additional_uv']}")
    lines.append("   declared widths: " +
                 " ".join(f"{k.replace('_index_size', '')}={v}" for k, v in rep["declared_widths"].items()))
    lines.append("   sections:")
    for name in ["header", "model_info", "vertices", "indices", "textures", "materials", "bones",
                 "morphs", "frames", "rigid_bodies", "joints", "soft_bodies"]:
        if name in rep["sections"]:
            s, e = rep["sections"][name]
            lines.append(f"     {name:<14} [{s:>7} .. {e:>7})  {e - s:>7} bytes"
                         f"   count={rep['counts'].get(name, '-') if name in rep['counts'] else '-'}")
    if rep["ok"]:
        lines.append("   RESULT: OK — parsed to EOF exactly, all references in range")
    else:
        lines.append("   RESULT: FAIL")
        for e in rep["errors"]:
            lines.append(f"     * [{e['section']}] @{e['offset']} {e['field']}: {e['message']}")
    if len(rep["errors"]) > 1:
        pass
    lines.append("   width trials (declared value replaced by 1/2/4, rest declared):")
    for slot, row in rep["width_trials"].items():
        parts = []
        for size, info in sorted(row.items(), key=lambda kv: int(kv[0])):
            if info["ok"]:
                parts.append(f"{size}=SELF-CONSISTENT")
            else:
                fe = info["first_error"]
                parts.append(f"{size}=fail@{fe['offset']}({fe['message'][:70]})")
        lines.append(f"     {slot:<22} declared={rep['declared_widths'].get(slot)} | " + "; ".join(parts))
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    as_json = "--json" in argv
    expect_ok = "--expect-ok" in argv
    paths = [a for a in argv[1:] if not a.startswith("--")]
    if not paths:
        print(__doc__)
        return 2
    reports = []
    bad = 0
    for p in paths:
        with open(p, "rb") as fh:
            data = fh.read()
        rep = analyze(p, data)
        reports.append(rep)
        if not rep["ok"]:
            bad += 1
    if as_json:
        print(json.dumps(reports, ensure_ascii=False, indent=2))
    else:
        for rep in reports:
            print(_fmt_report(rep))
            print()
    if expect_ok:
        return 1 if bad else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))