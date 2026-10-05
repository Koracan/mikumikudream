#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 09 的 H2 比较器：把我们的 dump_bones JSONL 与真实 MMD 的 oracle JSONL 按宽容差对比。

用法（PATH 上的 python 是坏的 mise shim，请用真解释器）：
  <python> scripts/h2_compare.py --ours <ours.jsonl> [--oracle <oracle.jsonl>] [--json h2.json]

输入两侧 JSONL **同构**（票 04 的 dump_bones --format json；采集脚本 scripts/mmd_oracle_collect.py
把 MMDBridge 的 D3DMATRIX 转置成同一布局后写出）：
  {"frame":N,"bone":"<PMX 原名>","idx":<序号>,"m":[16 个数，行主序，平移在 3/7/11，MMD 左手系]}

三条判据（票 09 的宽容差）与"同量级"的操作化定义见 --definitions，也逐条写进输出的
criteria[].definition：

  1. amplitude        振幅 ±20%：比值 = oracle/ours ∈ [0.8, 1.2]
  2. decay_tau        衰减时间常数 ±30%：比值 = tau_oracle/tau_ours ∈ [0.7, 1.3]
  3. dominant_frequency  主频"同量级"：比值 = f_oracle/f_ours ∈ [0.5, 2.0]

退出码（票 09）：
  0 = 三条判据全 PASS
  1 = 有 FAIL
  2 = 用法/数据错误（文件读不了、JSONL 坏、对齐后没有共同帧……）——不是判据结论
  3 = **缺 oracle 数据（未采集）**；此时 h2.json 里 h2_executed=false、summary.verdict="NOT_EXECUTED"，
      任何一条判据都**不允许**是 PASS。

这是本票最重要的纪律：没采到数据 = NOT_EXECUTED（rc 3），绝不算 PASS。
"""
import argparse
import datetime
import json
import math
import os
import sys

SCHEMA = "mmdm.h2/1"
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

if os.path.join(REPO_ROOT, "tools") not in sys.path:
    sys.path.insert(0, os.path.join(REPO_ROOT, "tools"))

import hashing  # noqa: E402 —— 唯一的 sha256 实现（只算字节；见 ADR-0016）

# 振幅/τ/f 判据的默认容差（票面："振幅 ±20%、衰减时间常数 ±30%、主频同量级"）。
DEFAULT_AMP_TOL = 0.20
DEFAULT_TAU_TOL = 0.30
DEFAULT_FREQ_MIN = 0.5
DEFAULT_FREQ_MAX = 2.0
DEFAULT_SEGMENTS = 6
DEFAULT_FPS = 30.0

# ---- 稳态窗（票 03；ADR-0009）----
#
# 为什么必须有这个窗：H2 的三条判据（振幅 / tau / 主频）都是**稳态量**，而窗口最前面那一段是**暂态**，
# 两侧的暂态根本不是同一件事：
#   * 我们这一侧从**起始帧的动画姿态 + 零速度**把世界建起来，并在**起始帧内就推进 N 个子步**，所以前几帧
#     是"从静止被重力/约束拉起来"的暂态（起始帧的控制骨逐位等于作者写下的姿态，物理骨不是 FK 姿态）；
#   * oracle 侧的帧 0 是 MMD **预览态**的采集历史量（实测：pendulum-free 的帧 0 已经带着 -1721 单位/s
#     的速度、single-body-drop 的帧 0 已经落地静置）—— 它取决于用户从哪里开始拖、往哪个方向拖。
#   => 帧 0 的**绝对量不可比**（这一条也写进 h2.json 与报告，见下面的 WINDOW_NOTE）。
#   把暂态算进窗口，振幅会被暂态峰值污染、tau 的包络不再是指数衰减、主频会被暂态的宽频谱泄漏带走。
#
# 默认值 = **tau 判据自己的一段**：tau 把窗口等分成 --segments（默认 6）段做包络拟合，而第一段正是
# 暂态所在的位置；所以默认丢掉 len(frames) // segments 帧（至少 1 帧，且至少留下 2 帧）。
# 这样"丢多少"与"怎么拟合"用的是同一把尺子，不是拍脑袋的数字。
# --window N 覆盖（--window 0 = 把暂态也算进来，等价于本票之前的行为）。
DEFAULT_WINDOW = None          # None = 上面的 auto 规则；0 = 不丢暂态
WINDOW_MIN_FRAMES = 2          # 丢完至少留这么多帧，否则判据在空窗口上会退化成"没有样本"

WINDOW_NOTE = (
    "the absolute values of frame 0 are not comparable: our starting frame = the result of physics "
    "starting from that frame's pose at zero velocity and taking N substeps inside that very frame "
    "(the control bones are bit for bit the pose the author wrote, while a physics bone is not an "
    "FK pose), while on the oracle side (MMD preview state) frame 0 is a recorded history value "
    "(velocity/position depend on where the user started dragging from). "
    "So H2 judges on the **steady-state window** only: by default the leading stretch of the "
    "transient is dropped (--window N overrides, --window 0 counts the transient in)."
)

# 我们（dump_bones）的矩阵布局：行主序 4x4，平移在 (0,3)/(1,3)/(2,3) -> 下标 3/7/11。
# MMDBridge 的 get_bone_matrix 给的是 D3DMATRIX（行向量约定，平移在最后一行 -> 下标 12/13/14），
# 采集脚本已转置。见 assets/oracle/README.md 与票 09 的 Comments。
TRANSLATION_INDEXES = (3, 7, 11)
ROTATION_INDEXES = (0, 1, 2, 4, 5, 6, 8, 9, 10)

EPS = 1e-12


class H2DataError(Exception):
    pass


# --------------------------------------------------------------------------- IO

sha256_file = hashing.sha256_file   # 唯一实现在 tools/hashing.py（只算字节；ADR-0016）


def read_jsonl(path):
    """读同构 JSONL：一行一个 {"frame","bone","idx","m"}。返回 list[dict]。"""
    samples = []
    with open(path, "r", encoding="utf-8") as handle:
        for lineno, raw in enumerate(handle, 1):
            line = raw.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except ValueError as exc:
                raise H2DataError("%s:%d: 不是合法 JSON（%s）" % (path, lineno, exc))
            if not isinstance(row, dict):
                raise H2DataError("%s:%d: 每行必须是一个 JSON 对象" % (path, lineno))
            for field in ("frame", "m"):
                if field not in row:
                    raise H2DataError("%s:%d: 缺少字段 %r" % (path, lineno, field))
            try:
                frame = int(row["frame"])
            except (TypeError, ValueError):
                raise H2DataError("%s:%d: frame 不是整数" % (path, lineno))
            matrix = row["m"]
            if not isinstance(matrix, list) or len(matrix) != 16:
                raise H2DataError("%s:%d: m 必须是 16 个数的数组" % (path, lineno))
            try:
                matrix = [float(value) for value in matrix]
            except (TypeError, ValueError):
                raise H2DataError("%s:%d: m 里有非数值" % (path, lineno))
            bone = row.get("bone")
            idx = row.get("idx")
            samples.append({
                "frame": frame,
                "bone": bone if isinstance(bone, str) else "",
                "idx": int(idx) if isinstance(idx, int) else None,
                "m": matrix,
            })
    return samples


# ----------------------------------------------------------------- signal model

def translation(matrix):
    return [matrix[i] for i in TRANSLATION_INDEXES]


def rotation_angle_degrees(matrix, ref):
    """世界旋转相对 ref 的测地角（度）：acos((tr(R * Rref^T) - 1) / 2)。"""
    a = [matrix[i] for i in ROTATION_INDEXES]
    b = [ref[i] for i in ROTATION_INDEXES]
    # R * Rref^T 的迹 = sum_ij R[i][j] * Rref[i][j]
    trace = sum(a[i] * b[i] for i in range(9))
    value = max(-1.0, min(1.0, (trace - 1.0) / 2.0))
    return math.degrees(math.acos(value))


def _norm(vec):
    return math.sqrt(sum(component * component for component in vec))


def _sub(a, b):
    return [a[i] - b[i] for i in range(3)]


def swing_angle_degrees(tip, pivot, tip_ref, pivot_ref):
    """摆角（度）：(tip - pivot) 相对首帧方向的夹角。"""
    v = _sub(tip, pivot)
    v0 = _sub(tip_ref, pivot_ref)
    nv, n0 = _norm(v), _norm(v0)
    if nv < EPS or n0 < EPS:
        return 0.0
    cosine = sum(v[i] * v0[i] for i in range(3)) / (nv * n0)
    return math.degrees(math.acos(max(-1.0, min(1.0, cosine))))


def resample_uniform(frames, values, fps):
    """把 (frames, values) 重采样到等间隔网格上（线性插值），喂给 FFT。

    采集与 dump 都是逐帧稠密的，正常情况下这里什么都不做；有洞时用它兜底，
    并在报告里留 note。
    """
    count = len(frames)
    if count < 2:
        return values, False
    steps = [frames[i + 1] - frames[i] for i in range(count - 1)]
    if all(step == steps[0] for step in steps) and steps[0] > 0:
        return values, False
    out = []
    for frame in range(frames[0], frames[-1] + 1):
        lo, hi = 0, count - 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if frames[mid] <= frame:
                lo = mid
            else:
                hi = mid
        if frames[lo] == frame:
            out.append(values[lo])
        else:
            span = frames[hi] - frames[lo]
            ratio = (frame - frames[lo]) / span if span else 0.0
            out.append(values[lo] + (values[hi] - values[lo]) * ratio)
    return out, True


# --------------------------------------------------------------------- metrics

def amplitude_of(values):
    return (max(values) - min(values)) / 2.0


def decay_tau(frames, values, fps, segments):
    """窗口包络 + 对数线性拟合得到的衰减时间常数（秒）。

    定义：把区间等分成 segments 段；第 i 段取 A_i = (max-min)/2 作为包络值、
    取段内帧号均值换算出 t_i = (mean_frame - frame0)/fps；对 ln(A_i) = a + b*t_i
    做最小二乘；tau = -1/b。b >= 0（不衰减 / 在长）视为不可测。
    返回 (tau, diagnostics)。
    """
    count = len(frames)
    if count < 3:
        return None, {"segments": segments, "points": 0, "slope": None, "r2": None,
                      "reason": "样本不足"}
    segments = max(2, min(segments, count // 2))
    points = []
    for seg in range(segments):
        begin = (seg * count) // segments
        end = ((seg + 1) * count) // segments
        if end - begin < 2:
            continue
        chunk = values[begin:end]
        span = (max(chunk) - min(chunk)) / 2.0
        mean_frame = sum(frames[begin:end]) / float(end - begin)
        time = (mean_frame - frames[0]) / fps
        points.append((time, span))
    peak = max((span for _, span in points), default=0.0)
    floor = peak * 1e-6
    points = [(time, span) for time, span in points if span > floor]
    diagnostics = {"segments": segments, "points": len(points), "slope": None, "r2": None,
                   "envelope": [{"t": time, "amp": span} for time, span in points]}
    if len(points) < 3:
        diagnostics["reason"] = "有效窗口少于 3 个（信号没有可辨识的振荡包络）"
        return None, diagnostics
    n = len(points)
    mean_t = sum(time for time, _ in points) / n
    mean_y = sum(math.log(span) for _, span in points) / n
    sxx = sum((time - mean_t) ** 2 for time, _ in points)
    sxy = sum((time - mean_t) * (math.log(span) - mean_y) for time, span in points)
    if sxx <= EPS:
        diagnostics["reason"] = "时间轴退化"
        return None, diagnostics
    slope = sxy / sxx
    intercept = mean_y - slope * mean_t
    ss_tot = sum((math.log(span) - mean_y) ** 2 for _, span in points)
    ss_res = sum((math.log(span) - (intercept + slope * time)) ** 2 for time, span in points)
    diagnostics["slope"] = slope
    diagnostics["r2"] = (1.0 - ss_res / ss_tot) if ss_tot > EPS else None
    if slope >= 0.0:
        diagnostics["reason"] = "包络不衰减（斜率 b = %.6g >= 0）" % slope
        return None, diagnostics
    return -1.0 / slope, diagnostics


def _fft(values):
    """迭代 radix-2 FFT（len 必须是 2 的幂）。不依赖 numpy。"""
    count = len(values)
    data = list(values)
    j = 0
    for i in range(1, count):
        bit = count >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j |= bit
        if i < j:
            data[i], data[j] = data[j], data[i]
    length = 2
    while length <= count:
        angle = -2.0 * math.pi / length
        wl = complex(math.cos(angle), math.sin(angle))
        half = length >> 1
        for start in range(0, count, length):
            w = complex(1.0, 0.0)
            for k in range(start, start + half):
                u = data[k]
                v = data[k + half] * w
                data[k] = u + v
                data[k + half] = u - v
                w *= wl
        length <<= 1
    return data


def _next_pow2(value):
    power = 1
    while power < value:
        power <<= 1
    return power


def dominant_frequency(values, fps):
    """主频（Hz）：去均值 + Hann 窗 + 零填充到 >= 8N 的 2 的幂 + FFT 幅度谱的 argmax（k>=1）。

    返回 (freq, diagnostics)。
    """
    count = len(values)
    diagnostics = {"samples": count, "fft_size": None, "bin": None, "peak_magnitude": None,
                   "mean_removed": None, "hann": True}
    if count < 4:
        diagnostics["reason"] = "样本不足（< 4）"
        return None, diagnostics
    mean = sum(values) / count
    centered = [value - mean for value in values]
    diagnostics["mean_removed"] = mean
    rms = math.sqrt(sum(value * value for value in centered) / count)
    if rms <= EPS:
        diagnostics["reason"] = "去均值后信号恒为 0"
        return None, diagnostics
    windowed = []
    for index, value in enumerate(centered):
        hann = 0.5 - 0.5 * math.cos(2.0 * math.pi * index / (count - 1))
        windowed.append(value * hann)
    size = _next_pow2(max(64, 8 * count))
    padded = windowed + [0.0] * (size - count)
    spectrum = _fft([complex(value, 0.0) for value in padded])
    best_bin = 0
    best_magnitude = -1.0
    for k in range(1, size // 2 + 1):
        magnitude = abs(spectrum[k])
        if magnitude > best_magnitude:
            best_magnitude = magnitude
            best_bin = k
    diagnostics["fft_size"] = size
    diagnostics["bin"] = best_bin
    diagnostics["peak_magnitude"] = best_magnitude
    return best_bin * fps / size, diagnostics


# ------------------------------------------------------------------- alignment

def build_index(samples, key, shift):
    """key='bone' -> {(frame, bone): matrix}；key='idx' -> {(frame, idx): matrix}。

    shift 只作用于 oracle 侧：oracle 的帧号 f 对齐到我们的帧号 f + shift
    （与 plan 第 10 节里 compare_pose_jsonl.py --shift -1 的约定同向）。
    """
    index = {}
    for row in samples:
        frame = row["frame"] + shift
        ident = row["bone"] if key == "bone" else row["idx"]
        if ident is None:
            continue
        index[(frame, ident)] = row["m"]
    return index


def auto_select_bone(samples):
    """自动选骨：在我们这一侧的帧上，平移三轴 peak-to-peak 之和最大的那根骨。

    平手时按 (idx, bone) 取最小，保证确定性（两次跑结果一样）。
    """
    spans = {}
    order = {}
    for row in samples:
        ident = row["bone"] or ("#%s" % row["idx"])
        position = translation(row["m"])
        if ident not in spans:
            spans[ident] = (list(position), list(position))
        else:
            lo, hi = spans[ident]
            spans[ident] = ([min(lo[i], position[i]) for i in range(3)],
                            [max(hi[i], position[i]) for i in range(3)])
        order.setdefault(ident, row["idx"] if row["idx"] is not None else (1 << 30))
    best = None
    for ident, (lo, hi) in spans.items():
        span = sum(hi[i] - lo[i] for i in range(3))
        candidate = (-span, order[ident], ident)
        if best is None or candidate < best[0]:
            best = (candidate, ident)
    return best[1] if best else None


# ------------------------------------------------------------------ h2 criterion

def _criteria_definitions(args):
    return [
        {
            "id": "amplitude",
            "quantity": "所选信号在两侧共有帧区间上的 (max - min) / 2",
            "definition": (
                "amplitude = (max(s) - min(s)) / 2，s 为所选骨骼/关节信号"
                "（--signal pos 时是某一轴的世界平移；--signal swing 时是 (tip-pivot) 相对首帧方向的夹角/度；"
                "--signal angle 时是世界旋转相对首帧的测地角/度）。比值 = oracle / ours。"),
            "rule": "PASS 当且仅当 %.3f <= 比值 <= %.3f（票面 ±20%% 的宽容差）" % (
                1.0 - args.amp_tol, 1.0 + args.amp_tol),
            "pass_range": [1.0 - args.amp_tol, 1.0 + args.amp_tol],
        },
        {
            "id": "decay_tau",
            "quantity": "包络的指数衰减时间常数 tau（秒）",
            "definition": (
                "把区间等分成 %d 段，第 i 段取 A_i = (max-min)/2 作为包络值、"
                "t_i = (段内平均帧号 - 首帧)/fps；对 ln(A_i) = a + b*t_i 做最小二乘；tau = -1/b。"
                "斜率 b >= 0（不衰减）或有效窗口 < 3 个时报 not_measurable，直接判 FAIL"
                "（宁可红，不要静默绿）。" % args.segments),
            "rule": "PASS 当且仅当 %.3f <= tau_oracle / tau_ours <= %.3f（票面 ±30%% 的宽容差）" % (
                1.0 - args.tau_tol, 1.0 + args.tau_tol),
            "pass_range": [1.0 - args.tau_tol, 1.0 + args.tau_tol],
        },
        {
            "id": "dominant_frequency",
            "quantity": "主频 f（Hz）",
            "definition": (
                "信号去均值 -> 加 Hann 窗 -> 零填充到 >= 8N 的 2 的幂 -> FFT -> 取 k >= 1 的"
                "幅度最大 bin，f = k * fps / Nfft。比值 = f_oracle / f_ours。"),
            "rule": ("PASS 当且仅当 %.3f <= f_oracle / f_ours <= %.3f。"
                     "注：票面的『同量级』在这里操作化为相差不到一个因子 2 —— "
                     "因为票面自带的负向自证要求『主频 x5 必须 FAIL』，阈值必须比 5 紧。"
                     % (args.freq_min, args.freq_max)),
            "pass_range": [args.freq_min, args.freq_max],
        },
    ]


def _verdict(ratio, low, high):
    if ratio is None:
        return "FAIL"
    return "PASS" if low <= ratio <= high else "FAIL"


def resolve_window(args, count):
    """稳态窗要丢掉最前面的多少帧（理由与默认值见 DEFAULT_WINDOW 上面那一段注释）。

    --window 给了就用它（0 = 不丢暂态）；没给就 auto：丢掉 tau 包络的第一段 = count // segments（至少 1 帧）。
    无论哪种口径，丢完都至少留 WINDOW_MIN_FRAMES 帧 —— 空窗口上三条判据都只是"没有样本"，
    那是数据问题，不该伪装成判定结论。
    """
    if args.window is not None:
        if args.window < 0:
            raise H2DataError("--window 不许是负数（0 = 不丢暂态），得到 %d" % args.window)
        window = args.window
    else:
        segments = max(2, args.segments)
        window = count // segments
        if window < 1:
            window = 1
    if window > max(0, count - WINDOW_MIN_FRAMES):
        window = max(0, count - WINDOW_MIN_FRAMES)
    return window


def window_payload(args, window, aligned, first_analyzed, analyzed):
    """h2.json 里的 window 段（票 03 加的**可选**扩展：老读者不看它也能工作，见 t09a4）。"""
    auto = args.window is None
    if auto:
        rule = ("auto：丢掉 tau 包络的第一段 = len(frames)//segments（segments=%d，至少 1 帧，至少留 %d 帧）"
                % (max(2, args.segments), WINDOW_MIN_FRAMES))
    else:
        rule = "--window %d（显式覆盖；0 = 把暂态也算进来）" % args.window
    return {
        "frames_dropped": window,
        "frames_aligned": aligned,
        "frames_analyzed": analyzed,
        "first_analyzed_frame": first_analyzed,
        "explicit": not auto,
        "rule": rule,
        "segments": max(2, args.segments),
        "frame_zero_absolute_not_comparable": True,
        "note": WINDOW_NOTE,
    }


def compare(args, ours_samples, oracle_samples):
    key = args.key
    ours_index = build_index(ours_samples, key, 0)
    oracle_index = build_index(oracle_samples, key, args.shift)

    if args.bone_index is not None:
        selector = args.bone_index
        selection = {"by": "idx", "idx": selector}
    elif args.bone:
        selector = args.bone
        selection = {"by": "bone", "bone": selector}
    else:
        picked = auto_select_bone(ours_samples)
        if picked is None:
            raise H2DataError("ours 里一帧都没有，选不出骨骼")
        selector = picked if key == "bone" else None
        if key == "idx":
            for row in ours_samples:
                if (row["bone"] or ("#%s" % row["idx"])) == picked:
                    selector = row["idx"]
                    break
        selection = {"by": key, key: picked, "auto": True}
    selection["key"] = key

    ours_frames = {frame for (frame, ident) in ours_index if ident == selector}
    oracle_frames = {frame for (frame, ident) in oracle_index if ident == selector}
    frames = sorted(ours_frames & oracle_frames)
    if args.start is not None:
        frames = [frame for frame in frames if frame >= args.start]
    if args.end is not None:
        frames = [frame for frame in frames if frame <= args.end]
    if not frames:
        raise H2DataError(
            "两侧按 (frame, %s) 对齐后没有共同帧（选择器 %r，--shift %d）。"
            "骨名对不上时用 --key idx（配合 --bone-index），或核对 --shift。" % (key, selector, args.shift))

    # --signal swing 还要支点骨在两侧都有：先把这些帧挑出来，**再**开稳态窗
    # （否则窗口的第一帧可能没有支点，参考方向就没法算）。
    pivot_selector = None
    if args.signal == "swing":
        pivot_selector = args.pivot_bone_index if args.pivot_bone_index is not None else args.pivot_bone
        if pivot_selector is None:
            raise H2DataError("--signal swing 需要 --pivot-bone（或 --pivot-bone-index）指定关节的支点骨")
        pivot_frames = ({frame for (frame, ident) in ours_index if ident == pivot_selector}
                        & {frame for (frame, ident) in oracle_index if ident == pivot_selector})
        frames = [frame for frame in frames if frame in pivot_frames]
        if not frames:
            raise H2DataError("支点骨 %r 在两侧没有共同帧" % (pivot_selector,))

    # ---- 稳态窗（票 03 / ADR-0009）：丢掉最前面的暂态段，只在稳态上判定 ----
    # alignment 记的是**对齐**的事实（两侧共有哪些帧），window 记的是**判定**用了哪一段：
    # 两者分开记，免得把"丢了多少"读成"对齐少了多少"。
    aligned_frames = len(frames)
    aligned_first, aligned_last = frames[0], frames[-1]
    window = resolve_window(args, aligned_frames)
    frames = frames[window:]
    if len(frames) < 2:
        raise H2DataError(
            "稳态窗里只剩 %d 帧（对齐到 %d 帧，丢掉 %d 帧）：没有可判定的稳态段。"
            "把 --window 调小（0 = 不丢暂态）或给更长的区间。" % (len(frames), aligned_frames, window))

    alignment = {
        "key": key,
        "shift": args.shift,
        "matched_frames": aligned_frames,
        "first_frame": aligned_first,
        "last_frame": aligned_last,
        "analyzed_frames": len(frames),
        "analyzed_first_frame": frames[0],
        "analyzed_last_frame": frames[-1],
        "window_frames_dropped": window,
        "ours_samples": len(ours_samples),
        "oracle_samples": len(oracle_samples),
        "ours_keys": len({ident for (_, ident) in ours_index}),
        "oracle_keys": len({ident for (_, ident) in oracle_index}),
        "selector": selector,
    }
    window_info = window_payload(args, window, aligned_frames, frames[0], len(frames))

    notes = []
    # 帧 0 的绝对量不可比（ADR-0009）：这句话必须出现在结果里（报告侧也在自己的输出里再写一遍）。
    notes.append(WINDOW_NOTE)
    axis_chosen = args.axis
    if args.signal == "pos":
        def position(index, frame):
            return translation(index[(frame, selector)])
        if axis_chosen == "auto":
            spans = []
            for candidate in range(3):
                values = [position(ours_index, frame)[candidate] for frame in frames]
                spans.append((max(values) - min(values), candidate))
            best_span, best_axis = max(spans, key=lambda item: (item[0], -item[1]))
            axis_chosen = "xyz"[best_axis]
            notes.append("--axis auto 在我们这一侧挑到的轴是 %s（peak-to-peak %.6g）"
                         % (axis_chosen, best_span))
        axis = "xyz".index(axis_chosen)
        ours_values = [position(ours_index, frame)[axis] for frame in frames]
        oracle_values = [position(oracle_index, frame)[axis] for frame in frames]
        unit = "MMD 世界单位（平移分量）"
    elif args.signal == "swing":
        pivot = pivot_selector   # 共同帧与稳态窗都在上面处理过了
        ours_tip0 = translation(ours_index[(frames[0], selector)])
        ours_piv0 = translation(ours_index[(frames[0], pivot)])
        oracle_tip0 = translation(oracle_index[(frames[0], selector)])
        oracle_piv0 = translation(oracle_index[(frames[0], pivot)])
        ours_values = []
        oracle_values = []
        for frame in frames:
            ours_values.append(swing_angle_degrees(
                translation(ours_index[(frame, selector)]),
                translation(ours_index[(frame, pivot)]), ours_tip0, ours_piv0))
            oracle_values.append(swing_angle_degrees(
                translation(oracle_index[(frame, selector)]),
                translation(oracle_index[(frame, pivot)]), oracle_tip0, oracle_piv0))
        axis_chosen = None
        unit = "度（(tip - pivot) 相对首帧方向的夹角）"
    elif args.signal == "angle":
        ours_ref = ours_index[(frames[0], selector)]
        oracle_ref = oracle_index[(frames[0], selector)]
        ours_values = [rotation_angle_degrees(ours_index[(frame, selector)], ours_ref) for frame in frames]
        oracle_values = [rotation_angle_degrees(oracle_index[(frame, selector)], oracle_ref) for frame in frames]
        axis_chosen = None
        unit = "度（世界旋转相对首帧的测地角）"
    else:
        raise H2DataError("未知 --signal %r" % args.signal)

    amplitude_ours = amplitude_of(ours_values)
    amplitude_oracle = amplitude_of(oracle_values)
    amp_ratio = None
    amp_reason = None
    if amplitude_ours <= EPS:
        amp_reason = "ours 的振幅为 0（该信号在我们这一侧不动），比值不可定义"
    elif amplitude_oracle <= EPS:
        amp_reason = "oracle 的振幅为 0，比值不可定义（0 不是 PASS）"
    else:
        amp_ratio = amplitude_oracle / amplitude_ours

    tau_ours, tau_ours_diag = decay_tau(frames, ours_values, args.fps, args.segments)
    tau_oracle, tau_oracle_diag = decay_tau(frames, oracle_values, args.fps, args.segments)
    tau_ratio = None
    tau_reason = None
    if tau_ours is None:
        tau_reason = "ours 侧 not_measurable：%s" % tau_ours_diag.get("reason", "未知")
    elif tau_oracle is None:
        tau_reason = "oracle 侧 not_measurable：%s" % tau_oracle_diag.get("reason", "未知")
    else:
        tau_ratio = tau_oracle / tau_ours

    ours_uniform, ours_resampled = resample_uniform(frames, ours_values, args.fps)
    oracle_uniform, oracle_resampled = resample_uniform(frames, oracle_values, args.fps)
    if ours_resampled or oracle_resampled:
        notes.append("帧间距不均匀，主频判据前做了线性重采样（ours=%s, oracle=%s）"
                     % (ours_resampled, oracle_resampled))
    freq_ours, freq_ours_diag = dominant_frequency(ours_uniform, args.fps)
    freq_oracle, freq_oracle_diag = dominant_frequency(oracle_uniform, args.fps)
    freq_ratio = None
    freq_reason = None
    if freq_ours is None:
        freq_reason = "ours 侧 not_measurable：%s" % freq_ours_diag.get("reason", "未知")
    elif freq_oracle is None:
        freq_reason = "oracle 侧 not_measurable：%s" % freq_oracle_diag.get("reason", "未知")
    else:
        freq_ratio = freq_oracle / freq_ours

    amp_low, amp_high = 1.0 - args.amp_tol, 1.0 + args.amp_tol
    tau_low, tau_high = 1.0 - args.tau_tol, 1.0 + args.tau_tol
    criteria = [
        {
            "id": "amplitude",
            "unit": unit,
            "ours": amplitude_ours,
            "oracle": amplitude_oracle,
            "ratio": amp_ratio,
            "verdict": _verdict(amp_ratio, amp_low, amp_high),
            "reason": amp_reason,
        },
        {
            "id": "decay_tau",
            "unit": "秒",
            "ours": tau_ours,
            "oracle": tau_oracle,
            "ratio": tau_ratio,
            "verdict": _verdict(tau_ratio, tau_low, tau_high),
            "reason": tau_reason,
            "diagnostics": {"ours": tau_ours_diag, "oracle": tau_oracle_diag},
        },
        {
            "id": "dominant_frequency",
            "unit": "Hz",
            "ours": freq_ours,
            "oracle": freq_oracle,
            "ratio": freq_ratio,
            "verdict": _verdict(freq_ratio, args.freq_min, args.freq_max),
            "reason": freq_reason,
            "diagnostics": {"ours": freq_ours_diag, "oracle": freq_oracle_diag},
        },
    ]
    definitions = {item["id"]: item for item in _criteria_definitions(args)}
    for criterion in criteria:
        definition = definitions[criterion["id"]]
        criterion["quantity"] = definition["quantity"]
        criterion["definition"] = definition["definition"]
        criterion["rule"] = definition["rule"]
        criterion["thresholds"] = definition["pass_range"]

    return {
        "alignment": alignment,
        "window": window_info,
        "selection": selection,
        "signal": {
            "mode": args.signal,
            "axis": axis_chosen,
            "fps": args.fps,
            "frames": frames,
            "samples": len(frames),
            "unit": unit,
            "pivot": (args.pivot_bone if args.pivot_bone is not None else args.pivot_bone_index),
            "ours_series": ours_values,
            "oracle_series": oracle_values,
        },
        "criteria": criteria,
        "notes": notes,
    }


# ------------------------------------------------------------------------ main

def _fmt(value, digits=6):
    if value is None:
        return "n/a"
    if isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            return str(value)
        return ("%." + str(digits) + "g") % value
    return str(value)


def parse_args(argv):
    parser = argparse.ArgumentParser(
        prog="h2_compare.py",
        description="票 09 的 H2 比较器：我们的 dump_bones JSONL vs 真实 MMD 的 oracle JSONL（量级对比）")
    parser.add_argument("--ours", default=None,
                        help="我们这一侧的 JSONL（mmdm dump_bones --format json 的产物）")
    parser.add_argument("--oracle", default=None,
                        help="真实 MMD 采到的 oracle JSONL（默认 <repo>/assets/oracle/oracle.jsonl；"
                             "不存在则 rc=3 且报告 NOT_EXECUTED）")
    parser.add_argument("--json", default="h2.json", help="机器可读结果（默认 h2.json）")
    parser.add_argument("--key", choices=("bone", "idx"), default="bone",
                        help="对齐键：bone（默认，PMX 原名）或 idx（骨名对不上时用）")
    parser.add_argument("--shift", type=int, default=0,
                        help="oracle 的帧号 f 对齐到我们的帧号 f + shift（默认 0）")
    parser.add_argument("--bone", default=None, help="分析哪根骨（PMX 原名）")
    parser.add_argument("--bone-index", type=int, default=None, help="分析哪根骨（序号）")
    parser.add_argument("--pivot-bone", default=None, help="--signal swing 的支点骨名")
    parser.add_argument("--pivot-bone-index", type=int, default=None, help="--signal swing 的支点骨序号")
    parser.add_argument("--signal", choices=("pos", "swing", "angle"), default="pos",
                        help="取什么信号：pos=世界平移某轴（默认）；swing=关节摆角；angle=旋转测地角")
    parser.add_argument("--axis", choices=("x", "y", "z", "auto"), default="auto",
                        help="--signal pos 用哪一轴；auto（默认）= 我们这侧 peak-to-peak 最大的轴")
    parser.add_argument("--start", type=int, default=None, help="只分析 >= 该帧")
    parser.add_argument("--end", type=int, default=None, help="只分析 <= 该帧")
    parser.add_argument("--window", type=int, default=DEFAULT_WINDOW,
                        help="稳态窗：丢掉对齐区间最前面的 N 帧再判定（默认 auto = 丢掉 tau 包络的第一段 = "
                             "len(frames)//segments，至少 1 帧 —— 因为帧 0 的绝对量不可比：我们的起始帧是这一帧 "
                             "推进 N 个子步之后的结果，而 oracle 侧 MMD 预览态的帧 0 是采集历史量）。"
                             "--window 0 = 把暂态也算进来（等价于本票之前的行为，结论会随之变化）")
    parser.add_argument("--fps", type=float, default=DEFAULT_FPS, help="帧率（默认 30）")
    parser.add_argument("--amp-tol", type=float, default=DEFAULT_AMP_TOL, help="振幅相对容差（默认 0.20）")
    parser.add_argument("--tau-tol", type=float, default=DEFAULT_TAU_TOL, help="tau 相对容差（默认 0.30）")
    parser.add_argument("--freq-min", type=float, default=DEFAULT_FREQ_MIN, help="主频比值下限（默认 0.5）")
    parser.add_argument("--freq-max", type=float, default=DEFAULT_FREQ_MAX, help="主频比值上限（默认 2.0）")
    parser.add_argument("--segments", type=int, default=DEFAULT_SEGMENTS, help="tau 的包络分段数（默认 6）")
    parser.add_argument("--generated-at", default=None,
                        help="写进 h2.json 的时间戳（默认当前 UTC；测试里传固定值以求可复现）")
    parser.add_argument("--definitions", action="store_true", help="只打印三条判据的定义并退出 0")
    parser.add_argument("--quiet", action="store_true", help="不打印人类可读摘要")
    return parser.parse_args(argv)


def _default_oracle_path():
    return os.path.join(REPO_ROOT, "assets", "oracle", "oracle.jsonl")


def _not_collected_note(oracle_path):
    """缺数据时把原因找出来：assets/oracle/status.json 是我们自己放的机器可见标记。"""
    notes = []
    status_path = os.path.join(os.path.dirname(os.path.abspath(oracle_path)), "status.json")
    if os.path.isfile(status_path):
        try:
            with open(status_path, "r", encoding="utf-8") as handle:
                status = json.load(handle)
            notes.append("assets/oracle/status.json: collected=%s reason=%s"
                         % (status.get("collected"), status.get("reason")))
        except (ValueError, OSError):
            notes.append("assets/oracle/status.json 存在但读不了")
    return notes


def write_h2_json(path, payload, executed, verdict, reason, inputs, generated_at):
    payload.update({
        "schema": SCHEMA,
        "generated_at": generated_at,
        "tool": "scripts/h2_compare.py",
        "h2_executed": executed,
        "not_executed_reason": reason,
        "inputs": inputs,
        "summary": {
            "verdict": verdict,
            "criteria_total": len(payload.get("criteria", [])),
            "passed": sum(1 for item in payload.get("criteria", []) if item["verdict"] == "PASS"),
            "failed": sum(1 for item in payload.get("criteria", []) if item["verdict"] == "FAIL"),
            "not_executed": sum(1 for item in payload.get("criteria", []) if item["verdict"] == "NOT_EXECUTED"),
        },
    })
    directory = os.path.dirname(os.path.abspath(path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2, sort_keys=False)
        handle.write("\n")
    return payload


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

    args = parse_args(argv)

    if args.definitions:
        for item in _criteria_definitions(args):
            print("[INFO] %s" % item["id"])
            print("       量：%s" % item["quantity"])
            print("       算法：%s" % item["definition"])
            print("       判定：%s" % item["rule"])
        return 0

    if not args.ours:
        print("[FAIL] 缺少 --ours <ours.jsonl>（只想看判据定义时用 --definitions）", file=sys.stderr)
        return 2

    oracle_path = args.oracle or _default_oracle_path()
    generated_at = args.generated_at or datetime.datetime.now(
        datetime.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")

    if not os.path.isfile(args.ours):
        print("[FAIL] 找不到 --ours 文件：%s" % args.ours, file=sys.stderr)
        return 2

    inputs = {
        "ours": {"path": os.path.abspath(args.ours), "sha256": sha256_file(args.ours)},
        "oracle": {"path": os.path.abspath(oracle_path), "sha256": None},
    }

    # ---- 缺 oracle 数据：独立的 rc=3，报告 NOT_EXECUTED，绝不算 PASS
    if not os.path.isfile(oracle_path):
        reason = ("oracle 数据未采集：%s 不存在。采集需要在真实 MikuMikuDance 里跑 "
                  "scripts/mmd_oracle_collect.py（MMDBridge 是 GUI 插件，本仓库的 CI / 测试环境"
                  "无法驱动）。见 assets/oracle/README.md 与 docs/mmd-oracle-refresh.md。" % oracle_path)
        payload = write_h2_json(args.json, {"criteria": [], "notes": _not_collected_note(oracle_path)},
                                False, "NOT_EXECUTED", reason, inputs, generated_at)
        if not args.quiet:
            print("[WARN] H2 NOT_EXECUTED（缺 oracle 数据，未采集）")
            print("[WARN] %s" % reason)
            for note in payload["notes"]:
                print("[WARN] %s" % note)
            print("[WARN] 结果写进 %s（h2_executed=false, summary.verdict=NOT_EXECUTED）" % args.json)
        return 3

    inputs["oracle"]["sha256"] = sha256_file(oracle_path)
    try:
        ours_samples = read_jsonl(args.ours)
        oracle_samples = read_jsonl(oracle_path)
    except (H2DataError, OSError) as exc:
        print("[FAIL] 读输入失败：%s" % exc, file=sys.stderr)
        return 2

    if not oracle_samples:
        reason = "oracle 文件存在但一帧都没有（%s）：视为未采集。" % oracle_path
        write_h2_json(args.json, {"criteria": [], "notes": []}, False, "NOT_EXECUTED",
                      reason, inputs, generated_at)
        if not args.quiet:
            print("[WARN] H2 NOT_EXECUTED（%s）" % reason)
        return 3

    provenance = None
    provenance_path = os.path.join(os.path.dirname(os.path.abspath(oracle_path)), "provenance.json")
    if os.path.isfile(provenance_path):
        try:
            with open(provenance_path, "r", encoding="utf-8") as handle:
                provenance = json.load(handle)
        except (ValueError, OSError):
            provenance = {"error": "provenance.json 存在但读不了"}

    try:
        payload = compare(args, ours_samples, oracle_samples)
    except H2DataError as exc:
        print("[FAIL] %s" % exc, file=sys.stderr)
        return 2

    payload["provenance"] = provenance
    failed = [item for item in payload["criteria"] if item["verdict"] == "FAIL"]
    verdict = "FAIL" if failed else "PASS"
    payload = write_h2_json(args.json, payload, True, verdict, None, inputs, generated_at)

    if not args.quiet:
        signal = payload["signal"]
        print("[INFO] ours=%s" % inputs["ours"]["path"])
        print("[INFO] oracle=%s%s" % (inputs["oracle"]["path"],
                                      "" if provenance is None else "（有 provenance.json）"))
        print("[INFO] 对齐：key=%s shift=%d 共同帧 %d 个（%s..%s）；选择器 %r；信号 %s，单位 %s" % (
            payload["alignment"]["key"], payload["alignment"]["shift"],
            payload["alignment"]["matched_frames"], payload["alignment"]["first_frame"],
            payload["alignment"]["last_frame"], payload["alignment"]["selector"],
            signal["mode"], signal["unit"]))
        window_info = payload["window"]
        print("[INFO] 稳态窗：丢掉最前面 %d 帧（%s），判定用 %d..%d 帧（对齐区间 %d 帧）" % (
            window_info["frames_dropped"], window_info["rule"], window_info["first_analyzed_frame"],
            payload["alignment"]["analyzed_last_frame"], window_info["frames_aligned"]))
        for note in payload["notes"]:
            print("[INFO] %s" % note)
        for criterion in payload["criteria"]:
            mark = "[OK]" if criterion["verdict"] == "PASS" else "[FAIL]"
            print("%s %s: ours=%s oracle=%s ratio=%s 允许区间=[%s, %s]%s" % (
                mark, criterion["id"], _fmt(criterion["ours"]), _fmt(criterion["oracle"]),
                _fmt(criterion["ratio"]), _fmt(criterion["thresholds"][0]),
                _fmt(criterion["thresholds"][1]),
                "" if criterion["reason"] is None else "  原因：%s" % criterion["reason"]))
        summary = payload["summary"]
        line = "H2 %s：%d 条判据，%d PASS / %d FAIL" % (
            summary["verdict"], summary["criteria_total"], summary["passed"], summary["failed"])
        print(("[OK] " if not failed else "[FAIL] ") + line)
        print("[INFO] 机器可读结果：%s" % args.json)

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
