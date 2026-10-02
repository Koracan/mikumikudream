#!/usr/bin/env python3
"""Fact scan: the VMD bone-keyframe "physics off" byte.

Canonical VMD bone keyframe = 111 bytes:
  15 name + 4 frame + 12 translation + 16 rotation + 64 interpolation block.
The 64 byte block starts at record offset 47, so its last byte (byte 63,
the one src/io/vmd_reader.cpp calls the "physics off" bit) is record offset 110.

For every bone keyframe this script reports:
  * the value of byte 63 (the "physics off" byte) as a histogram
  * which byte offsets of the 64 byte block differ from the canonical rebuild
    (bytes 2/3/15/31/46/47/61/62 are the ones our fixtures call "slack")

Read-only.  Usage:
  python .scratch/physics-collapse/vmd_physics_flag_scan.py <file-or-dir> [more ...]
  python .scratch/physics-collapse/vmd_physics_flag_scan.py --summary <dir> ...
A directory argument is walked for *.vmd (".git" and "build" are skipped).
"""
import os
import struct
import sys

SIGNATURE = 30
MODEL_NAME = 20
BONE_STRIDE = 111
BLOCK_OFFSET = 47          # 15 name + 4 frame + 12 translation + 16 rotation
FLAG_IN_BLOCK = 63
FLAG_OFFSET = BLOCK_OFFSET + FLAG_IN_BLOCK   # 110


def canonical_block(curves):
    """The 64 byte block src/io/vmd_file.cpp writes (canonical_bone_interpolation_block)."""
    (xx1, xy1, xx2, xy2), (yx1, yy1, yx2, yy2), (zx1, zy1, zx2, zy2), (rx1, ry1, rx2, ry2) = curves
    rows = [
        [xx1, yx1, 0, 0, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2],
        [yx1, zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0],
        [zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0],
        [rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0, 0],
    ]
    return bytes(value for row in rows for value in row)


def curve_fields(block):
    return [tuple(block[ch * 16 + k] for k in (0, 4, 8, 12)) for ch in range(4)]


def scan(path):
    data = open(path, "rb").read()
    out = {"path": path, "size": len(data), "error": None,
           "bone_keys": 0, "counts": {}, "diff_offsets": {}, "non_one_nonzero": []}
    if len(data) < SIGNATURE + MODEL_NAME + 4:
        out["error"] = "shorter than a VMD header"
        return out
    if data[:20] != b"Vocaloid Motion Data":
        out["error"] = "not a VMD file"
        return out
    count = struct.unpack_from("<i", data, SIGNATURE + MODEL_NAME)[0]
    out["bone_keys"] = count
    base = SIGNATURE + MODEL_NAME + 4
    if count < 0 or base + count * BONE_STRIDE > len(data):
        out["error"] = ("bone keyframe section does not fit: count=%d, need %d, have %d"
                        % (count, count * BONE_STRIDE, len(data) - base))
        return out
    for i in range(count):
        rec = base + i * BONE_STRIDE
        block = data[rec + BLOCK_OFFSET:rec + BLOCK_OFFSET + 64]
        canonical = canonical_block(curve_fields(block))
        for off in range(64):
            if canonical[off] != block[off]:
                out["diff_offsets"][off] = out["diff_offsets"].get(off, 0) + 1
        value = data[rec + FLAG_OFFSET]
        out["counts"][value] = out["counts"].get(value, 0) + 1
        if value != 0:
            raw = data[rec:rec + 15]
            nul = raw.find(b"\x00")
            if nul >= 0:
                raw = raw[:nul]
            try:
                name = raw.decode("cp932")
            except UnicodeDecodeError:
                name = repr(raw)
            frame = struct.unpack_from("<I", data, rec + 15)[0]
            out["non_one_nonzero"].append((name, frame, value))
    return out


def expand(argv):
    paths = []
    for arg in argv:
        if os.path.isdir(arg):
            for dirpath, dirnames, filenames in os.walk(arg):
                dirnames[:] = [d for d in dirnames if d not in (".git", "build", "portable-build")]
                for name in sorted(filenames):
                    if name.lower().endswith(".vmd"):
                        paths.append(os.path.join(dirpath, name))
        else:
            paths.append(arg)
    return paths


def main(argv):
    summary = "--summary" in argv
    paths = expand([a for a in argv if a != "--summary"])
    grand = {}
    total_keys = 0
    total_flagged = 0
    read_files = 0
    for path in paths:
        r = scan(path)
        if r["error"]:
            print("%-46s ERROR: %s" % (os.path.basename(path), r["error"]))
            continue
        read_files += 1
        total_keys += r["bone_keys"]
        dist = ", ".join("%d:%d" % (k, v) for k, v in sorted(r["counts"].items())) or "-"
        flagged_here = sum(n for v, n in r["counts"].items() if v != 0)
        if not summary or flagged_here:
            print("%-46s keys=%-6d byte63{%s}" % (os.path.basename(path), r["bone_keys"], dist))
        if not summary and r["diff_offsets"]:
            print("      block bytes that differ from the canonical rebuild: {%s}" % ", ".join(
                "%d:%d" % (k, v) for k, v in sorted(r["diff_offsets"].items())))
        for value, n in r["counts"].items():
            if value != 0:
                grand[value] = grand.get(value, 0) + n
                total_flagged += n
        for name, frame, value in r["non_one_nonzero"]:
            print("      non-zero: value=%d bone=%r frame=%d" % (value, name, frame))
    print("----")
    print("files read=%d/%d  bone_keys=%d  byte63 nonzero=%d  values=%s" % (
        read_files, len(paths), total_keys, total_flagged,
        ", ".join("%d:%d" % (k, v) for k, v in sorted(grand.items())) or "none"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
