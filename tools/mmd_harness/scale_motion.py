# -*- coding: utf-8 -*-
"""动作侧的**倍数样本**：同一帧域上，键的条数成 1× / 2× / 4×。

判「一次会话语义的动作的代价不再随工程规模长」要的是**同一份动作在两个规模上各跑一次**，而"动作这一侧的规模"
只有两个旋钮：**轨道数**与**每轨键数**。111 字节骨记录的唯一写侧是 `tools/mmd_harness/vmd.py`，
所以这一层只把这两个旋钮摆出来（任意轨道 × 任意帧数），再叠一个"三个样本共享同一个帧域"的家族 ——
不新写第二份字节布局。

**为什么等值会毁掉读数**：写回缝在"这次写进去的值与原来一样"时短路（`wrote_edit=false`，这一段
一个字节都不重算），读数会掉到五分之一。所以样本里每一个键的平移值都由（轨道序号，键序号）算出、
落在 [0, 1)；`probe_for()` 交回的那个编辑值 12.3456789 在 [0, 1) 之外，**不可能**与样本里任何值相同 ——
判据脚本写它，于是每一次编辑都是真的编辑。这不是猜的：`value_of()` 与实际写进文件的是同一个函数。

帧域：`span` 是最后一帧，每根轨道的第一键在 0、最后一键在 `span`，中间的键按等距取整 —— 三个样本
因此共享 [0, span] 这一段，规模那一项只由键数带来。
"""
import os

from . import vmd as V

#: 真动作（lamb-long.vmd）的帧域是 0..7191；样本默认用同一条，于是"帧深"那一项在各档之间相同。
DEFAULT_SPAN = 7191
#: 1× 的每轨键数：206 根骨的模型 × 73 键 = 15038 键，与真动作（15037 键）同一个量级。
DEFAULT_KEYS_PER_TRACK = 73
#: 家族默认的三档。
DEFAULT_SCALES = (1, 2, 4)

#: 判据那条脚本写进编辑数据的值（`edit_pose('py', PROBE_VALUE)`）。
#: 为什么挑这个数：它大于样本里每一个值（那些都在 [0, 1)），而且它有 9 位小数，
#: 所以"恰好等于样本里已有的值"这件事在样本上是结构上不可能的，不是靠运气。
PROBE_VALUE = 12.3456789


def dedupe(names):
    """按原顺序去掉重名：一条骨名在同一个帧上只许有一条记录（写回缝按具名拒绝两条）。

    重名的骨（镜像骨有时同名）在动作用下是**同一条轨道**，所以轨道数是去重之后的那个数。
    """
    seen = set()
    out = []
    for name in names:
        if name in seen:
            continue
        seen.add(name)
        out.append(name)
    return out


def frames_of(keys_per_track, span=DEFAULT_SPAN):
    """一根轨道上那些键的帧号：第一键在 0、最后一键在 span，中间等距取整、严格递增。"""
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
    """第 track_index 根轨道的第 key_index 个键的平移值（三个分量都在 [0, 1)）。

    值与（轨道，键）一一对应：同一个键上的三个分量也互不相同，于是"这份动作是一条平轨"这种
    退化形状不会出现在样本里（平轨会让重放与摘要在各档之间长得一样）。
    """
    return (((track_index * 131 + key_index * 17) % 99991) / 99991.0,
            ((track_index * 977 + key_index * 31) % 99989) / 99989.0,
            ((track_index * 53 + key_index * 7) % 99971) / 99971.0)


def build_sample(out_path, names, keys_per_track, span=DEFAULT_SPAN, model_name=""):
    """写一份只有骨键的 VMD：len(names) 根轨道、每轨 keys_per_track 个键，铺在 0..span 上。

    -> {path, label?, tracks, keys_per_track, span, keys, bytes, probe}
    """
    tracks = dedupe(names)
    frames = frames_of(keys_per_track, span)
    block = V.canonical_block(V.LINEAR)
    bones = []
    for track_index, name in enumerate(tracks):
        for key_index, frame in enumerate(frames):
            bones.append(V.Bone(name, frame, value_of(track_index, key_index),
                                (0.0, 0.0, 0.0, 1.0), block))
    #   按（骨名，帧号）排序：一条轨道内部的记录必须按帧递增，同一帧上不许有第二条（见 dedupe）。
    bones.sort(key=lambda bone: (bone.name, bone.frame))
    data = V.build(V.Vmd(model_name=model_name, bones=bones))
    with open(out_path, "wb") as handle:
        handle.write(data)
    record = {"path": os.path.abspath(out_path), "tracks": len(tracks), "keys_per_track": len(frames),
              "span": int(span), "keys": len(bones), "bytes": len(data),
              "probe": probe_for(tracks)}
    return record


def probe_for(tracks):
    """判据那条脚本要做的编辑：第 0 根轨道的第 0 帧、平移的 y 分量、值 = PROBE_VALUE。

    交回的是一份**声明**，本函数顺手自证"它真的改了值"：PROBE_VALUE 与样本在那一点上的值不同。
    """
    existing = value_of(0, 0)
    if PROBE_VALUE == existing[1]:
        raise AssertionError("the sample's own value at track 0 frame 0 is the value the probe writes:"
                             " that edit would short-circuit and the reading would be about nothing")
    return {"track_index": 0, "track": tracks[0] if tracks else "", "frame": 0, "component": "py",
            "value": PROBE_VALUE, "was": existing[1]}


def build_scales(out_dir, names, scales=DEFAULT_SCALES, keys_per_track=DEFAULT_KEYS_PER_TRACK,
                 span=DEFAULT_SPAN, model_name=""):
    """1× / 2× / 4× 一家：`keys_per_track` 那个旋钮乘上每一个倍数，帧域与轨道数不动。

    -> [{label, scale, ...build_sample() 的那几格}]，顺序与 scales 一致。
    """
    os.makedirs(out_dir, exist_ok=True)
    family = []
    for scale in scales:
        keys = max(1, int(round(keys_per_track * scale)))
        path = os.path.join(out_dir, "scale-%dx.vmd" % scale)
        record = build_sample(path, names, keys, span=span, model_name=model_name)
        record["label"] = "%dx" % scale
        record["scale"] = scale
        family.append(record)
    #   共享帧域这一条是家族的契约（不共享时，两档之间读到的差里混着"帧深"那一项）。
    spans = set(record["span"] for record in family)
    if len(spans) != 1:
        raise AssertionError("the family does not share one frame domain: %r" % sorted(spans))
    return family
