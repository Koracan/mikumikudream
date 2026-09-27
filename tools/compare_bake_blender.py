#!/usr/bin/env python3
"""compare_bake_blender.py -- ticket 06 的端到端验收比较器（无头 Blender vs MikuMikuDream）。

比什么：**形变矩阵**（也就是蒙皮真正用到的东西）
    S(f) = W(f) * W(rest)^-1
其中 W 是骨骼世界矩阵。为什么比 S 而不是直接比 W：mmd_tools 给每根骨一套固定的
「骨骼轴」基底 K（骨名/朝向约定），Blender 的 W_bl = D * W_mmd * K；K 在 S 里被消掉
（S_bl = D * S_mmd * D^-1），所以 S 是**只差一个全局坐标系变换**的可比量，而 W 不是。
D 就是 mmd_tools 的 PMX 导入约定：Blender = s * (x, z, y)（Vector.xzy * scale，
core/pmx/importer.py:127），s 默认 0.08。

同时给出更直观的一条：骨骼头部的世界**位置**。位置只差一个 D：p_bl = s * (x, z, y)。

用法：
  <python> tools/compare_bake_blender.py
      --ours-rest  <dump_bones 无动作的 jsonl>
      --ours-pose  <bake --ground-truth 的 jsonl（或 dump_bones 的产物）>
      --blender-rest <blender_dump_bones.py 不带 --vmd 的 jsonl>
      --blender-pose <blender_dump_bones.py 带烘出的 vmd 的 jsonl>
      [--tol 1e-5] [--scale 0.08] [--flip-y] [--max-report 10] [--exclude-bone REGEX]

  --flip-y 是**反证开关**：把 Blender 那一侧的 y 行取反，必须大量超差（否则这个检查无效）。

退出码：0 = 全部在容差内；1 = 有超差；2 = 用法/数据问题。
"""

import argparse
import json
import re
import sys


def die(message, code=2):
    print("[FAIL] " + message, file=sys.stderr)
    raise SystemExit(code)


def load_jsonl(path):
    samples = {}
    frames = set()
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            m = [float(v) for v in row["m"]]
            samples[(int(row["frame"]), row["bone"])] = m
            frames.add(int(row["frame"]))
    if not samples:
        die("empty jsonl: " + path)
    return samples, frames


def rest_by_bone(samples, frames):
    """静置姿态：任一帧都行（静止姿态与帧无关）；取最小帧号那一份。"""
    frame = min(frames)
    out = {}
    for (f, bone), m in samples.items():
        if f == frame:
            out[bone] = m
    return out


def mat_mul(a, b):
    out = [0.0] * 16
    for i in range(4):
        for j in range(4):
            total = 0.0
            for k in range(4):
                total += a[i * 4 + k] * b[k * 4 + j]
            out[i * 4 + j] = total
    return out


def mat_inverse(m):
    """4x4 高斯-约当求逆（纯 Python，避免依赖 numpy）。"""
    a = [list(m[i * 4 : i * 4 + 4]) + [1.0 if i == j else 0.0 for j in range(4)] for i in range(4)]
    for col in range(4):
        pivot = max(range(col, 4), key=lambda r: abs(a[r][col]))
        if abs(a[pivot][col]) < 1e-12:
            die("singular matrix in the dump (a bone world matrix is not invertible)")
        a[col], a[pivot] = a[pivot], a[col]
        scale = 1.0 / a[col][col]
        a[col] = [v * scale for v in a[col]]
        for row in range(4):
            if row == col:
                continue
            factor = a[row][col]
            if factor == 0.0:
                continue
            a[row] = [a[row][k] - factor * a[col][k] for k in range(8)]
    out = []
    for i in range(4):
        out.extend(a[i][4:8])
    return out


def swap_yz(vector3):
    """mmd_tools 的 PMX 导入约定：Blender = (x, z, y)（.xzy）。"""
    return [vector3[0], vector3[2], vector3[1]]


def d_matrix(scale):
    """D：3x3 = scale * 交换 y/z，平移 0（行主序）。"""
    return [
        scale, 0.0, 0.0, 0.0,
        0.0, 0.0, scale, 0.0,
        0.0, scale, 0.0, 0.0,
        0.0, 0.0, 0.0, 1.0,
    ]


def d_inverse(scale):
    inv = 1.0 / scale
    return [
        inv, 0.0, 0.0, 0.0,
        0.0, 0.0, inv, 0.0,
        0.0, inv, 0.0, 0.0,
        0.0, 0.0, 0.0, 1.0,
    ]


def flip_y_row(m):
    out = list(m)
    for c in range(4):
        out[4 + c] = -out[4 + c]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ours-rest", required=True)
    ap.add_argument("--ours-pose", required=True)
    ap.add_argument("--blender-rest", required=True)
    ap.add_argument("--blender-pose", required=True)
    ap.add_argument("--tol", type=float, default=1e-5)
    ap.add_argument("--scale", type=float, default=0.08)
    ap.add_argument("--flip-y", action="store_true", help="negative control: negate the Blender y row (must fail)")
    ap.add_argument("--max-report", type=int, default=10)
    ap.add_argument("--exclude-bone", default=None, help="regex of bone names to skip (e.g. the IK chains)")
    ap.add_argument("--skip-file", default=None,
                    help="text file with one bone name per line: skip those bones (e.g. the names a control run "
                         "already flags as mmd_tools-vs-MMD semantic differences)")
    ap.add_argument("--write-skip-file", default=None,
                    help="write the names of the bones that are over tolerance to this file")
    ap.add_argument("--positions-only", action="store_true")
    args = ap.parse_args()

    ours_rest_samples, ours_rest_frames = load_jsonl(args.ours_rest)
    ours_pose, _ = load_jsonl(args.ours_pose)
    bl_rest_samples, bl_rest_frames = load_jsonl(args.blender_rest)
    bl_pose, _ = load_jsonl(args.blender_pose)
    ours_rest = rest_by_bone(ours_rest_samples, ours_rest_frames)
    bl_rest = rest_by_bone(bl_rest_samples, bl_rest_frames)

    skip = re.compile(args.exclude_bone) if args.exclude_bone else None
    skip_names = set()
    if args.skip_file:
        with open(args.skip_file, encoding="utf-8") as handle:
            skip_names = {line.strip() for line in handle if line.strip()}
    d = d_matrix(args.scale)
    d_inv = d_inverse(args.scale)

    matched = 0
    over = []
    worst = (0.0, None, None, None)
    worst_position = (0.0, None, None)
    skipped_bones = set()
    missing_rest = set()

    for (frame, bone), m_bl_raw in sorted(bl_pose.items()):
        if (skip is not None and skip.search(bone)) or bone in skip_names:
            skipped_bones.add(bone)
            continue
        m_ours = ours_pose.get((frame, bone))
        wr_ours = ours_rest.get(bone)
        mr_bl = bl_rest.get(bone)
        if m_ours is None or wr_ours is None or mr_bl is None:
            missing_rest.add(bone)
            continue
        m_bl = flip_y_row(m_bl_raw) if args.flip_y else m_bl_raw
        matched += 1

        p_ours = [m_ours[3], m_ours[7], m_ours[11]]
        expected = [args.scale * v for v in swap_yz(p_ours)]
        actual = [m_bl[3], m_bl[7], m_bl[11]]
        position_error = max(abs(a - b) for a, b in zip(actual, expected))
        if position_error > worst_position[0]:
            worst_position = (position_error, bone, frame)

        if args.positions_only:
            if position_error > args.tol:
                over.append((bone, frame, position_error, "position"))
            continue

        s_ours = mat_mul(m_ours, mat_inverse(wr_ours))
        s_bl = mat_mul(m_bl, mat_inverse(mr_bl))
        expected_s = mat_mul(mat_mul(d, s_ours), d_inv)
        deviation = max(abs(a - b) for a, b in zip(s_bl, expected_s))
        if deviation > worst[0]:
            worst = (deviation, bone, frame, "deformation")
        if deviation > args.tol:
            over.append((bone, frame, deviation, "deformation"))

    if matched == 0:
        die("no matched (frame, bone) samples: check that both dumps cover the same frames and use name_j")

    print("ours   pose : " + args.ours_pose + " (%d samples)" % len(ours_pose))
    print("blender pose: " + args.blender_pose + " (%d samples)" % len(bl_pose))
    print("matched samples: %d | scale: %g | tol: %g | flip-y: %s"
          % (matched, args.scale, args.tol, "ON (negative control)" if args.flip_y else "off"))
    if skipped_bones:
        print("excluded bones (%d): %s" % (len(skipped_bones), ", ".join(sorted(skipped_bones)[:12])))
    if missing_rest:
        print("bones without a rest matrix (skipped): %d" % len(missing_rest))
    print("worst position deviation: %.3e (%s @ frame %s)" % worst_position)
    if not args.positions_only:
        print("worst deformation deviation: %.3e (%s @ frame %s, %s)" % worst)
    print("samples over tol: %d" % len(over))
    for row in over[: args.max_report]:
        print("   %s @ frame %s -> %.3e (%s)" % row)
    if args.write_skip_file:
        with open(args.write_skip_file, "w", encoding="utf-8") as handle:
            for name in sorted({row[0] for row in over}):
                handle.write(name + "\n")
        print("wrote %d bone name(s) to %s" % (len({row[0] for row in over}), args.write_skip_file))
    return 1 if over else 0


if __name__ == "__main__":
    sys.exit(main())
