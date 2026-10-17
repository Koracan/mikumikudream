#!/usr/bin/env python3
"""Read / write / patch VMD bone keyframes, with the "byte 63" of the 64 byte
interpolation block addressed explicitly.

Layout (111 byte bone record):
    0..14   15 byte CP932 bone name
    15..18  uint32 frame
    19..30  float32 x, y, z translation
    31..46  float32 x, y, z, w rotation
    47..110 64 byte interpolation block  -> "byte 63" is record offset 110

The first 16 bytes of the block are the four bezier curves (channel*16 + k for
k in 0,4,8,12); the remaining 48 bytes are the sliding copies MMD writes, plus
three bytes that the canonical rebuild always leaves 0 -- block offsets 61, 62
and 63.  Byte 63 is the one this repo never decodes.

Read-only for anything it did not write.  CLI:
    python vmd_tool.py scan  <file> ...            # byte 63 histogram per file
    python vmd_tool.py dump  <file> [--bone NAME]  # per key: frame / pos / rot / byte63
    python vmd_tool.py setflag <in> <out> <value> [--bone NAME]
    python vmd_tool.py make <out> --bone NAME --frames N --pos X Y Z [--flag V] [--model NAME]
"""
import argparse
import os
import struct
import sys

BONE_STRIDE = 111
BLOCK_AT = 47
FLAG_IN_BLOCK = 63
FLAG_AT = BLOCK_AT + FLAG_IN_BLOCK          # 110
CANONICAL_ZERO_IN_BLOCK = (61, 62, 63)


def canonical_block(curve):
    """Byte-for-byte the block src/io/vmd_file.cpp writes for four bezier curves."""
    def c(i):
        return curve[i]
    xx1, xy1, xx2, xy2 = c(0)
    yx1, yy1, yx2, yy2 = c(1)
    zx1, zy1, zx2, zy2 = c(2)
    rx1, ry1, rx2, ry2 = c(3)
    rows = [
        [xx1, yx1, 0, 0, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2],
        [yx1, zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0],
        [zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0],
        [rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0, 0],
    ]
    return bytes(v for row in rows for v in row)


LINEAR = ((20, 20, 107, 107),) * 4        # MMD's default linear bone curve


class Bone(object):
    __slots__ = ("name", "frame", "pos", "rot", "block")

    def __init__(self, name, frame, pos, rot, block):
        self.name, self.frame, self.pos, self.rot, self.block = name, frame, pos, rot, block

    @property
    def flag(self):
        return self.block[FLAG_IN_BLOCK]

    def set_flag(self, value):
        assert 0 <= value <= 255
        self.block = self.block[:FLAG_IN_BLOCK] + bytes([value]) + self.block[FLAG_IN_BLOCK + 1:]

    def bytes(self):
        name = self.name.encode("cp932")
        assert len(name) <= 15, name
        return (name + b"\x00" * (15 - len(name))
                + struct.pack("<I", self.frame)
                + struct.pack("<3f", *self.pos)
                + struct.pack("<4f", *self.rot)
                + self.block)


class Vmd(object):
    def __init__(self, model_name="", bones=None, morphs=0, cameras=0, extras=None,
                 version=2):
        self.model_name = model_name
        self.bones = bones or []
        self.morphs = morphs
        self.cameras = cameras
        self.extras = extras
        self.version = version


def read(path):
    data = open(path, "rb").read()
    if data[:20] != b"Vocaloid Motion Data":
        raise ValueError("%s: not a VMD" % path)
    model = data[30:50].split(b"\x00")[0].decode("cp932", "replace")
    n = struct.unpack_from("<i", data, 50)[0]
    base = 54
    bones = []
    for i in range(n):
        off = base + i * BONE_STRIDE
        nm = data[off:off + 15].split(b"\x00")[0].decode("cp932", "replace")
        frame = struct.unpack_from("<I", data, off + 15)[0]
        pos = struct.unpack_from("<3f", data, off + 19)
        rot = struct.unpack_from("<4f", data, off + 31)
        block = data[off + BLOCK_AT:off + BLOCK_AT + 64]
        bones.append(Bone(nm, frame, pos, rot, block))
    return Vmd(model_name=model, bones=bones)


def build(vmd):
    out = bytearray()
    out += b"Vocaloid Motion Data 0002" + b"\x00" * 5    # 25 byte string + 5 byte pad = 30
    name = vmd.model_name.encode("cp932")[:20]
    out += name + b"\x00" * (20 - len(name))
    out += struct.pack("<i", len(vmd.bones))
    for b in vmd.bones:
        out += b.bytes()
    out += struct.pack("<i", vmd.morphs)
    out += struct.pack("<i", vmd.cameras)
    # no morph / camera / property payloads in these test motions
    return bytes(out)


def cmd_scan(args):
    grand = {}
    for path in args.files:
        v = read(path)
        counts = {}
        for b in v.bones:
            counts[b.flag] = counts.get(b.flag, 0) + 1
        for k, n in counts.items():
            grand[k] = grand.get(k, 0) + n
        print("%-40s keys=%-6d byte63{%s}" % (os.path.basename(path), len(v.bones),
              ", ".join("%d:%d" % kv for kv in sorted(counts.items())) or "-"))
        for b in v.bones:
            if b.flag:
                print("      flagged: %r frame=%d value=%d" % (b.name, b.frame, b.flag))
    print("---- files=%d keys=%d %s" % (len(args.files), sum(grand.values()),
          ", ".join("%d:%d" % kv for kv in sorted(grand.items())) or "-"))


def cmd_dump(args):
    v = read(args.file)
    print("model=%r bones=%d morphs=%d cameras=%d" % (v.model_name, len(v.bones), v.morphs, v.cameras))
    for b in v.bones:
        if args.bone and b.name != args.bone:
            continue
        print("  %-16r frame=%-4d pos=(%.4f, %.4f, %.4f) rot=(%.4f, %.4f, %.4f, %.4f) byte63=%d"
              % (b.name, b.frame, b.pos[0], b.pos[1], b.pos[2], b.rot[0], b.rot[1], b.rot[2], b.rot[3], b.flag))
        if args.blocks:
            print("       block=" + b.block.hex())


def cmd_setflag(args):
    v = read(args.src)
    touched = 0
    for b in v.bones:
        if args.bone and b.name != args.bone:
            continue
        b.set_flag(args.value)
        touched += 1
    open(args.dst, "wb").write(build(v))
    print("set flag=%d on %d bone key(s) -> %s" % (args.value, touched, args.dst))


def cmd_make(args):
    bones = []
    span = max(1, args.frames - 1)
    for f in range(args.frames):
        block = bytearray(canonical_block(LINEAR))
        block[FLAG_IN_BLOCK] = args.flag
        pos = list(args.pos)
        for axis, delta in enumerate(args.ramp):
            pos[axis] = pos[axis] + delta * f / span
        bones.append(Bone(args.bone, f, tuple(pos), (0.0, 0.0, 0.0, 1.0), bytes(block)))
    for f in args.root_frames:
        block = bytearray(canonical_block(LINEAR))
        bones.append(Bone(args.root_bone, f, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0), bytes(block)))
    bones.sort(key=lambda b: (b.name, b.frame))
    v = Vmd(model_name=args.model, bones=bones)
    open(args.out, "wb").write(build(v))
    print("wrote %s: %d keys (%d x %s @ pos %s flag=%d, root keys %s)"
          % (args.out, len(bones), args.frames, args.bone, args.pos, args.flag, args.root_frames))


def main(argv):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scan"); s.add_argument("files", nargs="+"); s.set_defaults(fn=cmd_scan)
    s = sub.add_parser("dump"); s.add_argument("file"); s.add_argument("--bone")
    s.add_argument("--blocks", action="store_true"); s.set_defaults(fn=cmd_dump)
    s = sub.add_parser("setflag"); s.add_argument("src"); s.add_argument("dst")
    s.add_argument("value", type=int); s.add_argument("--bone"); s.set_defaults(fn=cmd_setflag)
    s = sub.add_parser("make"); s.add_argument("out")
    s.add_argument("--bone", required=True); s.add_argument("--model", default="")
    s.add_argument("--frames", type=int, default=31)
    s.add_argument("--pos", type=float, nargs=3, required=True)
    s.add_argument("--ramp", type=float, nargs=3, default=(0.0, 0.0, 0.0),
                   help="added to --pos, linearly over the keyed range")
    s.add_argument("--flag", type=int, default=0)
    s.add_argument("--root-bone", default="全ての親")
    s.add_argument("--root-frames", type=int, nargs="*", default=[])
    s.set_defaults(fn=cmd_make)
    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
