#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""样机自己写下的素材事实：贴图表与材质表直接读 PMX 的字节。

判「装配出来的那一段与资产写下的这一段是否同一份」的模块读这里的三份字节读者；本文件自己不带用例。
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import tmp_root

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
FIXTURE = "material-facts"
TMP = tmp_root.tmp_dir("t162-material-segments")

def f32(value):
    return struct.unpack("<f", struct.pack("<f", value))[0]


def read_text(data, at, encoding):
    length = int.from_bytes(data[at:at + 4], "little")
    body = data[at + 4:at + 4 + length]
    at += 4 + length
    if encoding == 0:
        return body.decode("utf-16-le", "replace"), at
    return body.decode("utf-8", "replace"), at


def read_nullable_index(data, at, size):
    raw = int.from_bytes(data[at:at + size], "little")
    if size == 1 and raw == 0xff:
        return -1, at + size
    if size == 2 and raw == 0xffff:
        return -1, at + size
    if size == 4:
        return int.from_bytes(data[at:at + 4], "little", signed=True), at + size
    return raw, at + size


def read_pmx_material_facts(path):
    """The materials and the texture table, read straight out of the asset's bytes."""
    with open(path, "rb") as handle:
        data = handle.read()
    if data[:4] != b"PMX ":
        raise AssertionError("%s is not a PMX (magic %r)" % (path, data[:4]))
    setting_count = data[8]
    encoding = data[9]
    additional_uv = data[10]
    vertex_index_size = data[11]
    texture_index_size = data[12]
    bone_index_size = data[14]
    off = 9 + setting_count

    for _ in range(4):
        _value, off = read_text(data, off, encoding)
    vertex_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    for _ in range(vertex_count):
        off += 12 + 12 + 8 + additional_uv * 16
        skin_type = data[off]
        off += 1
        if skin_type == 0:
            off += bone_index_size
        elif skin_type == 1:
            off += bone_index_size * 2 + 4
        elif skin_type == 2:
            off += bone_index_size * 4 + 16
        elif skin_type == 3:
            off += bone_index_size * 2 + 4 + 36
        elif skin_type == 4:
            off += bone_index_size * 4 + 16
        else:
            raise AssertionError("unknown skinning type %d in %s" % (skin_type, path))
        off += 4
    index_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + index_count * vertex_index_size
    texture_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    textures = []
    for _ in range(texture_count):
        value, off = read_text(data, off, encoding)
        textures.append(value)
    material_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    materials = []
    for _ in range(material_count):
        name, off = read_text(data, off, encoding)
        _name_en, off = read_text(data, off, encoding)
        diffuse = struct.unpack_from("<4f", data, off)
        off += 16
        specular = struct.unpack_from("<3f", data, off)
        off += 12
        specular_power = struct.unpack_from("<f", data, off)[0]
        off += 4
        ambient = struct.unpack_from("<3f", data, off)
        off += 12
        draw_flag = data[off]
        off += 1
        edge_colour = struct.unpack_from("<4f", data, off)
        off += 16
        edge_size = struct.unpack_from("<f", data, off)[0]
        off += 4
        diffuse_texture, off = read_nullable_index(data, off, texture_index_size)
        sphere_texture, off = read_nullable_index(data, off, texture_index_size)
        sphere_mode = data[off]
        off += 1
        common_toon = data[off]
        off += 1
        if common_toon:
            toon_texture = data[off]
            off += 1
        else:
            toon_texture, off = read_nullable_index(data, off, texture_index_size)
        _memo, off = read_text(data, off, encoding)
        material_index_count = int.from_bytes(data[off:off + 4], "little", signed=True)
        off += 4
        materials.append({
            "name": name,
            "index_count": material_index_count,
            "diffuse": [f32(value) for value in diffuse],
            "ambient": [f32(value) for value in ambient],
            "specular": [f32(value) for value in specular],
            "specular_power": f32(specular_power),
            "diffuse_texture": diffuse_texture,
            "sphere_texture": sphere_texture,
            "sphere_mode": sphere_mode,
            "toon_texture": toon_texture,
            "toon_is_shared": bool(common_toon),
            "culling_disabled": bool(draw_flag & 0x01),
            "edge_enabled": bool(draw_flag & 0x10),
            "edge_colour": [f32(value) for value in edge_colour[:3]],
            "edge_size": f32(edge_size),
        })
    return {"textures": textures, "materials": materials, "index_count": index_count}


