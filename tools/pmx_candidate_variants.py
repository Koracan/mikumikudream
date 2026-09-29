#!/usr/bin/env python3
"""生成「只改一处」的对照样本（票 02c）。

两个独立的旋钮，每个都只动一个变量，用来把「相关性」升格成「因果」：

1. --width：只改头部某一处声明的索引宽度，并把所有用该宽度写的字段按新宽度重新编码。
   （只改头部一个字节、不改数据，就是畸变样本 width-mismatch 的形状；本工具反过来
     是「改宽度 + 改数据」，所以产物仍然自洽。）
2. --morph-frame：给一份「没有形态、只有一个 表示枠」的样机补上
   1 个顶点形态 + 1 个 表情 表示枠（真实 MMD 模型（那份第三方模型见证 / 初音ミク / 巡音ルカ）无一例外
   都有这两样；我们这两份崩溃样机是全套样机里唯一没有的）。

用法：
  python tools/pmx_candidate_variants.py --out-dir DIR
  python tools/pmx_candidate_variants.py --out-dir DIR --fixtures DIR
"""
from __future__ import annotations

import argparse
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pmx_strict_parser as P  # noqa: E402


def _i32(v):
    return struct.pack("<i", v)


def _f32(v):
    return struct.pack("<f", v)


def _text(s, enc):
    raw = s.encode("utf-16-le") if enc == 0 else s.encode("utf-8")
    return _i32(len(raw)) + raw


def add_morph_and_expression_frame(path, out_path, morph_name="にっこり"):
    """补 1 个顶点形态 + 1 个 表情 表示枠（其余字节一个不动）。"""
    data = open(path, "rb").read()
    parsed = P.parse(data, path)
    if not parsed.ok:
        raise SystemExit("source file is not self-consistent: %s" % path)
    sec = parsed.sections
    enc = parsed.encoding
    vs = parsed.widths["vertex_index_size"]
    ms = parsed.widths["morph_index_size"]

    m_lo, m_hi = sec["morphs"]
    if m_hi - m_lo != 4:
        raise SystemExit("this fixture already has morphs: %s" % path)
    morph = _text(morph_name, enc) + _text("", enc) + bytes([3, 1]) + _i32(2)
    for vertex_index, dy in ((0, 0.05), (5, -0.05)):
        morph += int(vertex_index).to_bytes(vs, "little") + _f32(0.0) + _f32(dy) + _f32(0.0)

    f_lo, f_hi = sec["frames"]
    if int.from_bytes(data[f_lo:f_lo + 4], "little") != 1:
        raise SystemExit("expected exactly one display frame: %s" % path)
    frame0 = data[f_lo + 4:f_hi]
    expression = (_text("表情", enc) + _text("", enc) + bytes([1]) + _i32(1) +
                  bytes([1]) + int(0).to_bytes(ms, "little"))

    out = data[:m_lo] + _i32(1) + morph + _i32(2) + frame0 + expression + data[f_hi:]
    check = P.parse(out, out_path)
    if not check.ok:
        raise SystemExit("produced file is not self-consistent: %s" % check.errors[:2])
    open(out_path, "wb").write(out)
    return len(data), len(out), check.counts


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    default_fixtures = os.path.join(os.path.dirname(here), "assets", "fixtures")
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixtures", default=default_fixtures)
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()
    os.makedirs(args.out_dir, exist_ok=True)

    # 旋钮 1：顶点索引宽度（成对的反向对照）
    jobs = [
        ("collision-pair.pmx", 2, "collision-pair__vtxsize2.pmx"),
        ("collision-pair.pmx", 1, "collision-pair__vtxsize1.pmx"),
        ("append-chain.pmx", 1, "append-chain__vtxsize1.pmx"),
        ("append-chain.pmx", 4, "append-chain__vtxsize4.pmx"),
    ]
    for src, size, dst in jobs:
        data = open(os.path.join(args.fixtures, src), "rb").read()
        out = P.reencode_index_width(data, "vertex_index_size", size, src)
        check = P.parse(out, dst)
        assert check.ok and check.widths["vertex_index_size"] == size
        open(os.path.join(args.out_dir, dst), "wb").write(out)
        print("%-40s %6d -> %6d  vertex_index_size -> %d" % (dst, len(data), len(out), size))

    # 旋钮 2：形态 + 表情枠
    for src, dst in (("append-chain.pmx", "append-chain__fix-morphframe.pmx"),
                     ("single-leg-ik.pmx", "single-leg-ik__fix-morphframe.pmx")):
        before, after, counts = add_morph_and_expression_frame(
            os.path.join(args.fixtures, src), os.path.join(args.out_dir, dst))
        print("%-40s %6d -> %6d  morphs=%s frames=%s" %
              (dst, before, after, counts.get("morphs"), counts.get("frames")))


if __name__ == "__main__":
    main()
