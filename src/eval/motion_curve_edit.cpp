#include "eval/motion_edit.h"

#include <cstdio>
#include <string>
#include <vector>

// 写一条键的一条插值曲线的唯一实现。它住在自己的翻译单元里，因为 motion_edit.cpp（同一批写回缝的家）已经
// 顶到 1500 行上限，而"超了按概念拆"是仓库的规矩：曲线这一笔的拒绝面与骨键/形态键那两笔不同（四条数相同
// 是整条拒绝，而骨键那种是"unchanged 仍算 ran"），所以它是一个自己的概念。
namespace mmdm {
namespace {

// 通道名就是 VMD 那四条通道，顺序与 64 字节块里的通道顺序一致。
constexpr const char *kChannelNames[4] = {"translation_x", "translation_y", "translation_z", "rotation"};

InterpolationCurve *channel_curve(BoneKeyframe &key, BoneCurveChannel channel) {
    switch (channel) {
    case BoneCurveChannel::TranslationX:
        return &key.ix;
    case BoneCurveChannel::TranslationY:
        return &key.iy;
    case BoneCurveChannel::TranslationZ:
        return &key.iz;
    case BoneCurveChannel::Rotation:
        return &key.irotation;
    }
    return &key.ix;
}

bool same_curve(const InterpolationCurve &a, const InterpolationCurve &b) {
    return a.x1 == b.x1 && a.y1 == b.y1 && a.x2 == b.x2 && a.y2 == b.y2;
}

std::string curve_text(const InterpolationCurve &curve) {
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%u,%u,%u,%u", static_cast<unsigned>(curve.x1),
                  static_cast<unsigned>(curve.y1), static_cast<unsigned>(curve.x2), static_cast<unsigned>(curve.y2));
    return buffer;
}

BoneTrack *find_track(Motion &motion, const std::string &name) {
    for (BoneTrack &track : motion.bone_tracks) {
        if (track.bone_name == name)
            return &track;
    }
    return nullptr;
}

std::vector<std::size_t> keys_at(const BoneTrack &track, FrameIndex frame) {
    std::vector<std::size_t> out;
    for (std::size_t i = 0; i < track.keyframes.size(); i++) {
        if (track.keyframes[i].frame == frame)
            out.push_back(i);
    }
    return out;
}

std::string key_frames_text(const BoneTrack &track, std::size_t cap = 8) {
    std::string text;
    for (std::size_t i = 0; i < track.keyframes.size() && i < cap; i++) {
        if (i != 0)
            text += ", ";
        text += std::to_string(static_cast<long long>(track.keyframes[i].frame));
    }
    if (track.keyframes.size() > cap)
        text += ", ...";
    return text;
}

}

const char *bone_curve_channel_name(BoneCurveChannel channel) { return kChannelNames[static_cast<int>(channel)]; }

bool bone_curve_channel_from_name(const std::string &name, BoneCurveChannel *out) {
    for (int channel = 0; channel < 4; channel++) {
        if (name == kChannelNames[channel]) {
            if (out != nullptr)
                *out = static_cast<BoneCurveChannel>(channel);
            return true;
        }
    }
    return false;
}

EditOutcome apply_bone_key_curve(InteractionContext &ctx, const BoneKeyCurveEdit &edit) {
    EditOutcome out;
    const std::string op = "set_key_curve";
    const auto refuse = [&](const std::string &text) {
        out.ok = false;
        out.refused = true;
        out.changed = false;
        out.message = text;
        return out;
    };

    if (ctx.scene == nullptr) {
        return refuse(op + ": the interactive context carries no scene (ctx.scene == nullptr), so there is nothing"
                           " to edit -- refusing instead of exiting 0 on an edit that never happened");
    }
    if (edit.model >= ctx.scene->models.size()) {
        return refuse(op + ": model index " + std::to_string(edit.model) + " is out of range: the scene has " +
                      std::to_string(ctx.scene->models.size()) + " model instance(s)");
    }
    ModelInstance &model = ctx.scene->models[edit.model];
    const BoneIndex bone = model.skeleton().find(edit.bone);
    if (bone < 0) {
        return refuse(op + ": bone '" + edit.bone + "' is not in model '" + model.name + "' (" +
                      std::to_string(model.skeleton().bones.size()) +
                      " bone(s)); a curve belongs to one of that bone's own keys and VMD tracks are matched by name"
                      " -- nothing was written");
    }
    if (edit.frame < 0) {
        return refuse(op + ": frame " + std::to_string(static_cast<long long>(edit.frame)) +
                      " is negative: the timeline has no position below zero, so no key stands there -- nothing was"
                      " written");
    }

    Motion &motion = model.motion;
    BoneTrack *track = find_track(motion, edit.bone);
    std::vector<std::size_t> at;
    if (track != nullptr)
        at = keys_at(*track, edit.frame);
    if (at.size() >= 2) {
        std::string indices;
        for (std::size_t i = 0; i < at.size(); i++) {
            if (i != 0)
                indices += ", ";
            const int file_record = track->keyframes[at[i]].file_record;
            indices += file_record >= 0 ? ("record " + std::to_string(file_record)) : "record (inserted)";
        }
        return refuse(op + ": bone '" + edit.bone + "' has " + std::to_string(at.size()) + " records at frame " +
                      std::to_string(static_cast<long long>(edit.frame)) + " (" + indices +
                      "). The key at this frame is AMBIGUOUS (the sampler would silently pick the later one), so"
                      " this operator refuses instead of picking for you -- nothing was written");
    }
    if (at.empty()) {
        const std::string keys = (track == nullptr || track->keyframes.empty())
                                     ? std::string("this track carries no key at all")
                                     : ("this track's keys are on frames " + key_frames_text(*track));
        return refuse(op + ": bone '" + edit.bone + "' has no key at frame " +
                      std::to_string(static_cast<long long>(edit.frame)) + " (" + keys +
                      "). A curve lives ON a key, and this operator never creates one (motion_set_key does that)"
                      " -- nothing was written");
    }

    BoneKeyframe &key = track->keyframes[at[0]];
    InterpolationCurve &slot = *channel_curve(key, edit.channel);
    const std::string channel = bone_curve_channel_name(edit.channel);
    if (same_curve(slot, edit.curve)) {
        return refuse(op + ": channel " + channel + " of bone '" + edit.bone + "' frame " +
                      std::to_string(static_cast<long long>(edit.frame)) +
                      " already carries exactly these four numbers (" + curve_text(edit.curve) +
                      "): a curve write that changes nothing is refused whole -- it is not one gesture, so nothing"
                      " was written and the undo stack did not grow");
    }

    const BoneKeyframe before = key;
    const bool had_raw_block = !key.raw_interpolation.empty();
    slot = edit.curve;
    //   改过的键不再带自己那份原块：导出退回规范编码，"这条键被改过没有"于是只有这一个来源。
    key.raw_interpolation.clear();

    out.delta.kind = EditDeltaKind::BoneKey;
    out.delta.bone.model = edit.model;
    out.delta.bone.bone = edit.bone;
    out.delta.bone.frame = edit.frame;
    out.delta.bone.track_created = false;
    out.delta.bone.had_key = true;
    out.delta.bone.has_key = true;
    out.delta.bone.before = before;
    out.delta.bone.after = key;
    out.ok = true;
    out.changed = true;
    out.note = op + ": channel=" + channel + " curve=(" + curve_text(edit.curve) + ") bone='" + edit.bone +
               "' frame=" + std::to_string(static_cast<long long>(edit.frame)) +
               " raw_block=" + (had_raw_block ? "1" : "0") +
               "->0 (a key is edited exactly when it no longer carries its own VMD"
               " block: the export now writes the canonical encoding of this curve, and undo puts the recorded"
               " block back byte for byte)";
    if (ctx.journal != nullptr)
        ctx.journal->record(out.delta);
    return out;
}

}
