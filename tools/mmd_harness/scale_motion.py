# -*- coding: utf-8 -*-
"""动作侧的倍数样本：同一帧域上，每轨键数成 1× / 2× / 4×。

规模只有轨道数和每轨键数两个旋钮；样本用同一个写侧生成字节，不另写布局。
每个键的平移值都不同，且都落在 [0, 1)，而探针值在 [0, 1) 之外：
写回缝遇到相同值会短路，那样读数会失真。三个样本共享 [0, span] 的帧域。
"""
import os

from . import vmd as V

#: 样本沿用真动作的帧域，各档帧深相同。
DEFAULT_SPAN = 7191
#: 73 键乘 206 轨，与真动作同一量级。
DEFAULT_KEYS_PER_TRACK = 73
DEFAULT_SCALES = (1, 2, 4)

#: 大于样本里所有值，写回缝不会短路。
PROBE_VALUE = 12.3456789


def dedupe(names):
    """按原顺序去重：同名骨是同一条轨道，同一帧不许有两条记录。"""
    seen = set()
    out = []
    for name in names:
        if name in seen:
            continue
        seen.add(name)
        out.append(name)
    return out


def frames_of(keys_per_track, span=DEFAULT_SPAN):
    """键的帧号：首键 0、末键 span，中间等距取整、严格递增。"""
    count = max(1, int(keys_per_track))
    if count == 1:
        return [0]
    last = max(1, int(span))
    out = []
    for k in range(count):
        frame = int(round(last * k / float(count - 1)))
        if not out or frame > out[-1]:
            out.append(frame)
    return out


def value_of(track_index, key_index):
    """由轨道和键序号算出的平移值，三个分量都在 [0, 1) 且互不相同。"""
    return (((track_index * 131 + key_index * 17) % 99991) / 99991.0,
            ((track_index * 977 + key_index * 31) % 99989) / 99989.0,
            ((track_index * 53 + key_index * 7) % 99971) / 99971.0)


def build_sample(out_path, names, keys_per_track, span=DEFAULT_SPAN, model_name=""):
    """返回 {path, tracks, keys_per_track, span, keys, bytes, probe}。"""
    tracks = dedupe(names)
    frames = frames_of(keys_per_track, span)
    block = V.canonical_block(V.LINEAR)
    bones = []
    for track_index, name in enumerate(tracks):
        for key_index, frame in enumerate(frames):
            bones.append(V.Bone(name, frame, value_of(track_index, key_index),
                                (0.0, 0.0, 0.0, 1.0), block))
    bones.sort(key=lambda bone: (bone.name, bone.frame))
    data = V.build(V.Vmd(model_name=model_name, bones=bones))
    with open(out_path, "wb") as handle:
        handle.write(data)
    record = {"path": os.path.abspath(out_path), "tracks": len(tracks), "keys_per_track": len(frames),
              "span": int(span), "keys": len(bones), "bytes": len(data),
              "probe": probe_for(tracks)}
    return record


def probe_for(tracks):
    """返回探针编辑的声明，并核对目标值确实不同于样本值。"""
    existing = value_of(0, 0)
    if PROBE_VALUE == existing[1]:
        raise AssertionError("the sample's own value at track 0 frame 0 is the value the probe writes:"
                             " that edit would short-circuit and the reading would be about nothing")
    return {"track_index": 0, "track": tracks[0] if tracks else "", "frame": 0, "component": "py",
            "value": PROBE_VALUE, "was": existing[1]}


def build_scales(out_dir, names, scales=DEFAULT_SCALES, keys_per_track=DEFAULT_KEYS_PER_TRACK,
                 span=DEFAULT_SPAN, model_name=""):
    """每档的键数乘上倍数，轨道数与帧域不变；返回带 label / scale 的记录。"""
    os.makedirs(out_dir, exist_ok=True)
    family = []
    for scale in scales:
        keys = max(1, int(round(keys_per_track * scale)))
        path = os.path.join(out_dir, "scale-%dx.vmd" % scale)
        record = build_sample(path, names, keys, span=span, model_name=model_name)
        record["label"] = "%dx" % scale
        record["scale"] = scale
        family.append(record)
    spans = set(record["span"] for record in family)
    if len(spans) != 1:
        raise AssertionError("the family does not share one frame domain: %r" % sorted(spans))
    return family
