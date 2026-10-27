#!/usr/bin/env python3
"""The assets a bone-overlay criterion draws on: one white triangle and the skeleton it names.

A skeleton is whatever the criterion needs it to be: a bone that cannot translate, an IK host with its
links, a bone whose tail is another bone, a rigid body driving a bone. The bytes are written from that
description, so the expected picture comes from the asset and not from the renderer.
"""
import struct

TAIL_IS_BONE = 0x0001
ROTATE = 0x0002
MOVE = 0x0004
VISIBLE = 0x0008
OPERABLE = 0x0010
IK = 0x0020
# A bone that only turns around the one axis it writes down (its vector follows this field).
FIXED_AXIS = 0x0400

# A bone that can be dragged through the viewport and one that cannot; the two marker shapes.
PLAIN = ROTATE | MOVE | VISIBLE | OPERABLE
STILL = ROTATE | VISIBLE | OPERABLE

PHYSICS = 1
PHYSICS_AND_BONE = 2


def _text(value):
    raw = value.encode("utf-8")
    return struct.pack("<i", len(raw)) + raw


def write(path, bones, ik=None, bodies=()):
    """Write one PMX 2.0 file: one degenerate white triangle, then these bones and rigid bodies.

    Each bone is a dict with name, flags and pos, plus an optional parent, tail (another bone's index)
    and axis (the direction the bone points when its tail is not a bone). The ik argument maps a bone
    index to target / loop / links; bodies holds rigid bodies as name / bone / mode.
    """
    out = bytearray(b"PMX ")
    out += struct.pack("<f", 2.0) + bytes([8, 1, 0]) + bytes([4, 1, 1, 2, 1, 1])
    for value in ("overlay-model", "", "", ""):
        out += _text(value)
    out += struct.pack("<i", 1)
    out += struct.pack("<3f", 0.0, 0.0, 0.0) + struct.pack("<3f", 0.0, 0.0, 1.0) + struct.pack("<2f", 0.0, 0.0)
    out += struct.pack("<B", 0) + struct.pack("<h", 0) + struct.pack("<f", 1.0)
    out += struct.pack("<i", 3) + struct.pack("<3i", 0, 0, 0) + struct.pack("<i", 0)
    out += struct.pack("<i", 1) + _text("white") + _text("")
    out += struct.pack("<4f", 1.0, 1.0, 1.0, 1.0)
    out += struct.pack("<3f", 0.0, 0.0, 0.0) + struct.pack("<f", 0.0) + struct.pack("<3f", 0.0, 0.0, 0.0)
    out += struct.pack("<B", 0) + struct.pack("<4f", 0.0, 0.0, 0.0, 1.0) + struct.pack("<f", 0.0)
    out += struct.pack("<b", -1) + struct.pack("<b", -1) + struct.pack("<B", 0) + struct.pack("<B", 0)
    out += struct.pack("<b", -1) + _text("") + struct.pack("<i", 3)
    out += struct.pack("<i", len(bones))
    for index, bone in enumerate(bones):
        flags = bone["flags"]
        out += _text(bone["name"]) + _text("")
        out += struct.pack("<3f", *bone["pos"])
        parent = bone.get("parent", -1 if index == 0 else index - 1)
        out += struct.pack("<H", 0xFFFF if parent < 0 else parent)
        out += struct.pack("<i", 0) + struct.pack("<H", flags)
        if flags & TAIL_IS_BONE:
            out += struct.pack("<H", bone["tail"])
        else:
            out += struct.pack("<3f", *bone.get("axis", (0.0, 0.0, 0.0)))
        if flags & FIXED_AXIS:
            out += struct.pack("<3f", *bone["fixed_axis"])
        if flags & IK:
            one = (ik or {})[index]
            links = one.get("links") or [one["target"]]
            out += struct.pack("<H", one["target"]) + struct.pack("<i", one.get("loop", 1))
            out += struct.pack("<f", one.get("angle_limit", 0.0)) + struct.pack("<i", len(links))
            for link in links:
                out += struct.pack("<H", link) + struct.pack("<B", 0)
    out += struct.pack("<i", 0)
    out += struct.pack("<i", 0)
    out += struct.pack("<i", len(bodies))
    for body in bodies:
        out += _text(body["name"]) + _text("")
        out += struct.pack("<h", body["bone"])
        out += struct.pack("<B", 0) + struct.pack("<H", 0) + struct.pack("<B", 0)
        out += struct.pack("<3f", 0.5, 0.5, 0.5)
        out += struct.pack("<3f", 0.0, 0.0, 0.0) + struct.pack("<3f", 0.0, 0.0, 0.0)
        out += struct.pack("<f", 1.0) + struct.pack("<f", 0.5) + struct.pack("<f", 0.5)
        out += struct.pack("<f", 0.0) + struct.pack("<f", 0.5)
        out += struct.pack("<B", body["mode"])
    out += struct.pack("<i", 0)
    with open(path, "wb") as handle:
        handle.write(bytes(out))
    return path
