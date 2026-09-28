// 票 32：VMD 写侧草稿与基线重编码的实现。**这段代码是从 src/eval/collapse_operator.cpp 原样搬过来的**
// （tech lead 裁决 D1 (B)），只有两处是新的：
//   ① UnkeyedPlacement::Anchored 这一支（票 32 的编辑算子用；collapse 走默认的 Grouped，行为逐字节不变）；
//   ② reproduce_motion()（把「编码 + 与源字节比」包成一处，两条写路径共用）。
#include "eval/vmd_draft.h"

#include <algorithm>

namespace mmdm {

std::size_t first_difference(const std::vector<std::uint8_t>& a, const std::vector<std::uint8_t>& b) {
    const std::size_t common = std::min(a.size(), b.size());
    for (std::size_t i = 0; i < common; i++) {
        if (a[i] != b[i]) return i;
    }
    return common;
}

std::int64_t draft_order_for_insert(const std::vector<DraftBoneKey>& keys, FrameIndex frame) {
    std::int64_t previous = -1;
    FrameIndex previous_frame = 0;
    std::int64_t next = -1;
    FrameIndex next_frame = 0;
    for (const DraftBoneKey& entry : keys) {
        const FrameIndex at = static_cast<FrameIndex>(entry.key.frame);
        if (at < frame && (previous < 0 || at > previous_frame)) {
            previous = entry.order;
            previous_frame = at;
        } else if (at > frame && (next < 0 || at < next_frame)) {
            next = entry.order;
            next_frame = at;
        }
    }
    if (previous >= 0) return previous;
    if (next >= 0) return next - 1;
    return kAppendedOrder;
}

io::VmdFile VmdDraft::to_vmd_file() const {
    io::VmdFile file;
    file.version = 2;
    file.model_name = model_name;
    file.raw_model_name_field = raw_model_name_field;
    // ★ 票 25 的承重一条：骨键按**源文件里的扁平记录顺序**摆回去（不是按轨道分组）★
    // stable_sort：order 相同的键保持「组↔组内」的顺序（同一个邻域里的新键于是按帧号排）。
    std::vector<const DraftBoneKey*> flat;
    flat.reserve(bone_groups.size() * 4);
    for (const BoneKeyGroup& group : bone_groups) {
        for (const DraftBoneKey& key : group.keys) flat.push_back(&key);
    }
    std::stable_sort(flat.begin(), flat.end(), [](const DraftBoneKey* a, const DraftBoneKey* b) {
        return a->order < b->order;
    });
    file.bone_keys.reserve(flat.size());
    for (const DraftBoneKey* entry : flat) file.bone_keys.push_back(entry->key);
    // 形态键：本算子不插形态键，所以就是一个「按源文件记录下标排」的稳定排序
    // （读侧没给出下标时 file_record 全是 -1 ⇒ 保持原顺序 = 旧行为）。
    std::vector<const DraftMorphKey*> morphs;
    morphs.reserve(morph_keys.size());
    for (const DraftMorphKey& key : morph_keys) morphs.push_back(&key);
    std::stable_sort(morphs.begin(), morphs.end(), [](const DraftMorphKey* a, const DraftMorphKey* b) {
        return a->file_record < b->file_record;
    });
    file.morph_keys.reserve(morphs.size());
    for (const DraftMorphKey* entry : morphs) file.morph_keys.push_back(entry->key);
    file.camera_keys = camera_keys;
    // 表示枠段：本算子按帧重组（内部表示是「逐骨一条轨」），下面这几行没有变 —— 也正因为如此，
    // IK 段**不是**逐记录交还的（源文件的 IK 记录顺序 / 非 0/1 的 visible 都装不进内部表示），
    // 这类源文件仍然会被基线的逐字节比对正当地拒绝（见 tests/test_25_interleaved_tracks.py）。
    for (const auto& entry : ik_frames) {
        io::VmdIkKey frame;
        frame.frame = static_cast<std::uint32_t>(entry.first);
        frame.visible = true;
        for (const std::pair<std::string, bool>& state : entry.second) {
            io::VmdIkEnable enable;
            enable.bone_name = state.first;
            enable.enabled = state.second;
            frame.ik_enables.push_back(enable);
        }
        file.ik_keys.push_back(frame);
    }
    return file;
}

io::VmdBezier to_vmd_curve(const InterpolationCurve& curve) {
    io::VmdBezier out;
    out.x1 = curve.x1;
    out.y1 = curve.y1;
    out.x2 = curve.x2;
    out.y2 = curve.y2;
    return out;
}

// ---- 票 35：曲线规则的**类型胶水**（规则本身在 vmd_draft.h 的 inserted_key_curves）----
KeyCurves curves_of_key(const io::VmdBoneKey& key) {
    KeyCurves out{};
    for (std::size_t channel = 0; channel < kCurveChannelCount; channel++) {
        out[channel] = KeyCurveBytes{key.curve[channel].x1, key.curve[channel].y1, key.curve[channel].x2,
                                     key.curve[channel].y2};
    }
    return out;
}

void set_curves(io::VmdBoneKey& key, const KeyCurves& curves) {
    for (std::size_t channel = 0; channel < kCurveChannelCount; channel++) {
        key.curve[channel] = io::VmdBezier{curves[channel][0], curves[channel][1], curves[channel][2],
                                           curves[channel][3]};
    }
}

KeyCurves curves_of_key(const BoneKeyframe& key) {
    const InterpolationCurve* channels[kCurveChannelCount] = {&key.ix, &key.iy, &key.iz, &key.irotation};
    KeyCurves out{};
    for (std::size_t channel = 0; channel < kCurveChannelCount; channel++) {
        const InterpolationCurve& curve = *channels[channel];
        out[channel] = KeyCurveBytes{curve.x1, curve.y1, curve.x2, curve.y2};
    }
    return out;
}

void set_curves(BoneKeyframe& key, const KeyCurves& curves) {
    InterpolationCurve* channels[kCurveChannelCount] = {&key.ix, &key.iy, &key.iz, &key.irotation};
    for (std::size_t channel = 0; channel < kCurveChannelCount; channel++) {
        channels[channel]->x1 = curves[channel][0];
        channels[channel]->y1 = curves[channel][1];
        channels[channel]->x2 = curves[channel][2];
        channels[channel]->y2 = curves[channel][3];
    }
}

namespace {

// 一条内部键 → 一条写侧草稿键（票 25：重建不出来的原字节原样带出去）。
DraftBoneKey make_draft_bone_key(const std::string& bone_name, const BoneKeyframe& keyframe) {
    DraftBoneKey entry;
    io::VmdBoneKey& key = entry.key;
    key.bone_name = bone_name;
    key.frame = static_cast<std::uint32_t>(keyframe.frame);
    key.position[0] = keyframe.translation.x;
    key.position[1] = keyframe.translation.y;
    key.position[2] = keyframe.translation.z;
    key.rotation[0] = keyframe.rotation.x;
    key.rotation[1] = keyframe.rotation.y;
    key.rotation[2] = keyframe.rotation.z;
    key.rotation[3] = keyframe.rotation.w;
    key.curve[0] = to_vmd_curve(keyframe.ix);
    key.curve[1] = to_vmd_curve(keyframe.iy);
    key.curve[2] = to_vmd_curve(keyframe.iz);
    key.curve[3] = to_vmd_curve(keyframe.irotation);
    key.raw_name_field = keyframe.raw_name_field;
    key.raw_interpolation = keyframe.raw_interpolation;
    entry.file_record = keyframe.file_record;
    return entry;
}

}  // namespace

// 动作（读进来的内部形态）+ 相机轨 → 写侧草稿。
// 键的**记录顺序**由读侧给的 file_record 决定（票 25）：没接管的那份产物于是与源文件逐字节相同
// （由基线检查当场验证），**交错轨道**的源文件也一样。
VmdDraft draft_from_motion(const ModelInstance& model, const Motion& camera_motion, UnkeyedPlacement unkeyed) {
    VmdDraft draft;
    draft.model_name = model.motion.target_model_name.empty() ? model.name : model.motion.target_model_name;
    draft.raw_model_name_field = model.motion.raw_model_name_field;
    // 兜底：读侧没给出记录下标时（vmd.file_order_unavailable：nanoem 记的文件序号与我们自己的字节扫描
    // 对不上），按「轨道分组 + 组内文件顺序」摆 —— 那就是票 23 的行为，写出来的东西与源文件不同，
    // 但读侧已经点名报过（不静默降级），基线检查也会如实拒绝。
    // 票 32：Grouped 支就是**这段旧代码原样**；Anchored 支是编辑算子用的新支（见头文件）。
    std::int64_t grouped_order = kGroupedOrderBase;
    for (const BoneTrack& track : model.motion.bone_tracks) {
        BoneKeyGroup group;
        group.name = track.bone_name;
        group.keys.reserve(track.keyframes.size());
        if (unkeyed == UnkeyedPlacement::Grouped) {
            for (const BoneKeyframe& keyframe : track.keyframes) {
                DraftBoneKey entry = make_draft_bone_key(track.bone_name, keyframe);
                entry.order = keyframe.file_record >= 0 ? static_cast<std::int64_t>(keyframe.file_record)
                                                        : grouped_order++;
                group.keys.push_back(std::move(entry));
            }
        } else {
            // ★ 票 32 Anchored（编辑算子）：两遍 ★
            // ① 源键（file_record >= 0）先摆 —— 它们各自的槽位就是顺序，组内保持文件顺序；
            // ② file_record < 0 的键按**帧号升序**喂进 draft_order_for_insert（与 collapse 的
            //    write_link_key 同一个函数）：prev = 同轨帧号小于它的最大者 ⇒ 继承 prev 的 order
            //    ⇒ stable_sort 之后紧跟 prev；没有 prev 就用 next 的 order - 1（排在 next 之前）；
            //    同一条轨里两条都没有（新轨 / 该轨只有这一条键）⇒ kAppendedOrder（追加在整段之后）。
            //    「同一个 order 下的多条新键」由 stable_sort 兜住：轨内按帧号（喂入顺序），
            //    轨间按 bone_tracks 的顺序（扁平向量的构造顺序）。
            for (const BoneKeyframe& keyframe : track.keyframes) {
                if (keyframe.file_record < 0) continue;
                DraftBoneKey entry = make_draft_bone_key(track.bone_name, keyframe);
                entry.order = static_cast<std::int64_t>(keyframe.file_record);
                group.keys.push_back(std::move(entry));
            }
            std::vector<const BoneKeyframe*> unkeyed;
            for (const BoneKeyframe& keyframe : track.keyframes) {
                if (keyframe.file_record < 0) unkeyed.push_back(&keyframe);
            }
            std::stable_sort(unkeyed.begin(), unkeyed.end(), [](const BoneKeyframe* a, const BoneKeyframe* b) {
                return a->frame < b->frame;
            });
            for (const BoneKeyframe* keyframe : unkeyed) {
                DraftBoneKey entry = make_draft_bone_key(track.bone_name, *keyframe);
                entry.order = draft_order_for_insert(group.keys, keyframe->frame);
                group.keys.push_back(std::move(entry));
            }
        }
        draft.bone_groups.push_back(std::move(group));
    }
    for (const MorphTrack& track : model.motion.morph_tracks) {
        for (const MorphKeyframe& keyframe : track.keyframes) {
            DraftMorphKey entry;
            entry.key.morph_name = track.morph_name;
            entry.key.frame = static_cast<std::uint32_t>(keyframe.frame);
            entry.key.weight = keyframe.weight;
            entry.key.raw_name_field = keyframe.raw_name_field;
            entry.file_record = keyframe.file_record;
            draft.morph_keys.push_back(std::move(entry));
        }
    }
    for (const CameraKeyframe& keyframe : camera_motion.camera_keyframes) {
        io::VmdCameraKey key;
        key.frame = static_cast<std::uint32_t>(keyframe.frame);
        key.distance = keyframe.distance;
        key.position[0] = keyframe.look_at.x;
        key.position[1] = keyframe.look_at.y;
        key.position[2] = keyframe.look_at.z;
        key.rotation[0] = keyframe.angle.x;
        key.rotation[1] = keyframe.angle.y;
        key.rotation[2] = keyframe.angle.z;
        key.curve[0] = to_vmd_curve(keyframe.ix);
        key.curve[1] = to_vmd_curve(keyframe.iy);
        key.curve[2] = to_vmd_curve(keyframe.iz);
        key.curve[3] = to_vmd_curve(keyframe.irotation);
        key.curve[4] = to_vmd_curve(keyframe.idistance);
        key.curve[5] = to_vmd_curve(keyframe.ifov);
        key.fov_degrees = keyframe.fov;
        // VMD 的那一字节是「平行投影」位（0 = パース有り）：内部字段是 perspective，所以要取反
        // （与 camera_dump_operator.cpp 的 --rewrite 同一条换算）。
        key.projection = keyframe.perspective ? 0 : 1;
        draft.camera_keys.push_back(key);
    }
    // IK 开关：内部形态是「逐骨一条轨」，VMD 是「逐帧一张状态表」—— 这里按帧重组。
    // 读侧没有拿到 visible 字节（nanoem 不解析它），所以写回去永远是 1；源文件里不是 1 时
    // collapse.baseline 会当场红（宁可不写，也不悄悄改键）。
    for (const IkTrack& track : model.motion.ik_tracks) {
        for (const IkKeyframe& keyframe : track.keyframes) {
            draft.ik_frames[keyframe.frame].push_back(std::make_pair(track.bone_name, keyframe.enabled));
        }
    }
    return draft;
}

MotionReproduction reproduce_motion(const VmdDraft& draft, const std::vector<std::uint8_t>& source_bytes) {
    MotionReproduction out;
    std::string write_error;
    if (!io::write_vmd_bytes(draft.to_vmd_file(), out.bytes, &write_error, &out.warnings)) {
        out.error = write_error;
        return out;
    }
    out.ok = true;
    out.matches_source = (out.bytes == source_bytes);
    out.first_difference = first_difference(out.bytes, source_bytes);
    return out;
}

MotionReproduction reproduce_motion(const ModelInstance& model, const Motion& camera_motion,
                                    const std::vector<std::uint8_t>& source_bytes, UnkeyedPlacement unkeyed) {
    return reproduce_motion(draft_from_motion(model, camera_motion, unkeyed), source_bytes);
}

}  // namespace mmdm
