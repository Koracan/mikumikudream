#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 09 的负向自证工具：从我们自己的 dump 出发，按**已知比例**扰动出「假 oracle」。

它**不是**采集器，也**不产生任何真实 MMD 数据**。用途只有一个：证明 h2_compare.py 不是永远绿的
——真 oracle 在本环境拿不到（需要真实 MMD 的 GUI + MMDBridge，见 assets/oracle/README.md），
所以用合成的、参数已知的对照来给比较器的三条判据做红/绿两支的证据。

做法：
  1. 读一份真实的结构基准 --baseline（我们 mmdm dump_bones 的产物）；
  2. 只把 --bone 这根骨在 --axis 上的平移分量换成解析模型
         pos(t) = pos_rest + A * amp_scale * exp(-t / (T * tau_scale)) * sin(2*pi*F*freq_scale*t)
     其余骨骼、其余分量、旋转部分**原样保留**；
  3. 写出与 dump_bones **同构**的 JSONL（{\"frame\",\"bone\",\"idx\",\"m\"}）。

于是三条判据的期望值可以直接算出来：
  振幅比值   = amp_scale
  衰减常数比 = tau_scale
  主频比值   = freq_scale

退出码：0 成功；2 用法/数据错误。
"""
import argparse
import json
import math
import os
import sys

AXIS_INDEX = {"x": 3, "y": 7, "z": 11}  # 我们的布局：平移在 (0,3)/(1,3)/(2,3)
DEFAULT_AMP = 0.6
DEFAULT_TAU = 1.5
DEFAULT_FREQ = 1.0
DEFAULT_FPS = 30.0


def read_jsonl(path):
    rows = []
    with open(path, "r", encoding="utf-8") as handle:
        for lineno, raw in enumerate(handle, 1):
            line = raw.strip()
            if not line:
                continue
            row = json.loads(line)
            if not isinstance(row.get("m"), list) or len(row["m"]) != 16:
                raise ValueError("%s:%d: m 必须是 16 个数的数组" % (path, lineno))
            rows.append(row)
    return rows


def choose_bone(rows):
    """与 h2_compare.py 的 auto 选择同规则：平移三轴 peak-to-peak 之和最大的骨。"""
    spans = {}
    order = {}
    for row in rows:
        ident = row.get("bone") or ("#%s" % row.get("idx"))
        position = [row["m"][i] for i in (3, 7, 11)]
        if ident not in spans:
            spans[ident] = [list(position), list(position)]
        else:
            lo, hi = spans[ident]
            spans[ident] = ([min(lo[i], position[i]) for i in range(3)],
                            [max(hi[i], position[i]) for i in range(3)])
        order.setdefault(ident, row.get("idx") if row.get("idx") is not None else (1 << 30))
    best = None
    for ident, (lo, hi) in spans.items():
        span = sum(hi[i] - lo[i] for i in range(3))
        candidate = (-span, order[ident], ident)
        if best is None or candidate < best[0]:
            best = (candidate, ident)
    return best[1] if best else None


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

    parser = argparse.ArgumentParser(
        prog="h2_make_fake_oracle.py",
        description="票 09 负向自证：从我们的 dump 按已知比例扰动出「假 oracle」（不是真实 MMD 数据）")
    parser.add_argument("--baseline", required=True, help="结构基准：我们 mmdm dump_bones 的 JSONL")
    parser.add_argument("--out", required=True, help="写出的假 oracle JSONL（与 dump 同构）")
    parser.add_argument("--bone", default=None, help="注入哪根骨（PMX 原名）；默认按跨度自动选")
    parser.add_argument("--bone-index", type=int, default=None, help="注入哪根骨（序号）")
    parser.add_argument("--axis", choices=("x", "y", "z"), default="y", help="注入到哪一轴（默认 y）")
    parser.add_argument("--amp", type=float, default=DEFAULT_AMP, help="基准振幅 A（默认 0.6）")
    parser.add_argument("--tau", type=float, default=DEFAULT_TAU, help="基准衰减常数 T / 秒（默认 1.5）")
    parser.add_argument("--freq", type=float, default=DEFAULT_FREQ, help="基准频率 F / Hz（默认 1.0）")
    parser.add_argument("--fps", type=float, default=DEFAULT_FPS, help="帧率（默认 30）")
    parser.add_argument("--amp-scale", type=float, default=1.0, help="振幅乘数（期望：振幅判据的比值）")
    parser.add_argument("--tau-scale", type=float, default=1.0, help="衰减常数乘数（期望：tau 判据的比值）")
    parser.add_argument("--freq-scale", type=float, default=1.0, help="频率乘数（期望：主频判据的比值）")
    args = parser.parse_args(argv)

    if args.amp_scale <= 0.0 or args.tau_scale <= 0.0 or args.freq_scale <= 0.0:
        print("[FAIL] --amp-scale/--tau-scale/--freq-scale 必须为正", file=sys.stderr)
        return 2
    if args.tau <= 0.0 or args.freq <= 0.0 or args.fps <= 0.0:
        print("[FAIL] --tau/--freq/--fps 必须为正", file=sys.stderr)
        return 2

    try:
        rows = read_jsonl(args.baseline)
    except (OSError, ValueError) as exc:
        print("[FAIL] 读基准失败：%s" % exc, file=sys.stderr)
        return 2
    if not rows:
        print("[FAIL] 基准是空文件：%s" % args.baseline, file=sys.stderr)
        return 2

    if args.bone_index is not None:
        selector = args.bone_index
        def matches(row):
            return row.get("idx") == selector
    else:
        selector = args.bone if args.bone else choose_bone(rows)
        def matches(row):
            return (row.get("bone") or ("#%s" % row.get("idx"))) == selector

    target = [row for row in rows if matches(row)]
    if not target:
        print("[FAIL] 基准里找不到骨 %r" % (selector,), file=sys.stderr)
        return 2
    frames = sorted({int(row["frame"]) for row in target})
    frame0 = frames[0]
    index = AXIS_INDEX[args.axis]

    # 注入骨在该轴上的**基准偏移**取它首帧的值：整条被注入的轨迹就是「常数偏移 + 解析振荡」，
    # 于是 max-min 与解析模型完全一致，振幅比值就等于 amp_scale（可预测的对照才有意义）。
    base = None
    for row in target:
        if int(row["frame"]) == frame0:
            base = float(row["m"][index])
            break
    if base is None:
        print("[FAIL] 基准里找不到骨 %r 的首帧" % (selector,), file=sys.stderr)
        return 2

    amp = args.amp * args.amp_scale
    tau = args.tau * args.tau_scale
    freq = args.freq * args.freq_scale

    out_rows = []
    touched = 0
    for row in rows:
        matrix = list(row["m"])
        if matches(row):
            t = (int(row["frame"]) - frame0) / args.fps
            matrix[index] = base + amp * math.exp(-t / tau) * math.sin(2.0 * math.pi * freq * t)
            touched += 1
        out_rows.append({"frame": int(row["frame"]),
                         "bone": row.get("bone", ""),
                         "idx": row.get("idx"),
                         "m": matrix})

    directory = os.path.dirname(os.path.abspath(args.out))
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="\n") as handle:
        for row in out_rows:
            handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")))
            handle.write("\n")

    print("[WARN] 这是合成对照（假 oracle），不是真实 MMD 数据：baseline=%s -> out=%s"
          % (args.baseline, args.out))
    print("[INFO] 注入骨=%r 轴=%s A=%g T=%g F=%g fps=%g 乘数(amp,tau,freq)=(%g,%g,%g) 覆盖 %d 个采样"
          % (selector, args.axis, args.amp, args.tau, args.freq, args.fps,
             args.amp_scale, args.tau_scale, args.freq_scale, touched))
    print("[OK] 写出 %d 行到 %s" % (len(out_rows), args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
