#include "eval/motion_edit.h"
#include "core/edit_data_write.h"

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

std::string key_frames_text(const PersistentKeyMap<BoneKeyframe> &keys, std::size_t cap = 8) {
    std::string text;
    std::size_t shown = 0;
    keys.for_each([&](const BoneKeyframe &key) {
        if (shown >= cap)
            return;
        if (shown != 0)
            text += ", ";
        text += std::to_string(static_cast<long long>(key.frame));
        shown++;
    });
    if (keys.size() > cap)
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

EditOutcome apply_bone_key_curve(WritingContext &ctx, const BoneKeyCurveEdit &edit) {
    EditOutcome out;
    const std::string op = "set_key_curve";
    const auto refuse = [&](const std::string &text) {
        out.ok = false;
        out.refused = true;
        out.changed = false;
        out.message = text;
        return out;
    };

    if (ctx.read.edit == nullptr) {
        return refuse(op +
                      ": the interactive context carries no edit data (ctx.read.edit == nullptr), so there is nothing"
                      " to edit -- refusing instead of exiting 0 on an edit that never happened");
    }
    const ModelAsset *asset = edit.model < ctx.read.assets.size() ? ctx.read.assets[edit.model] : nullptr;
    const MotionValue *held_motion = ctx.read.edit->motion_of(edit.model);
    if (asset == nullptr || held_motion == nullptr) {
        return refuse(op + ": model index " + std::to_string(edit.model) + " is out of range: the session holds " +
                      std::to_string(ctx.read.edit->models()) + " model(s)");
    }
    const BoneIndex bone = asset->skeleton.find(edit.bone);
    if (bone < 0) {
        return refuse(op + ": bone '" + edit.bone + "' is not in model '" + asset->name + "' (" +
                      std::to_string(asset->skeleton.bones.size()) +
                      " bone(s)); a curve belongs to one of that bone's own keys and VMD tracks are matched by name"
                      " -- nothing was written");
    }
    if (edit.frame < 0) {
        return refuse(op + ": frame " + std::to_string(static_cast<long long>(edit.frame)) +
                      " is negative: the timeline has no position below zero, so no key stands there -- nothing was"
                      " written");
    }

    const BoneTrackValue *track = the_bone_track_named(*held_motion, edit.bone);
    const std::size_t at = track != nullptr ? track->keyframes.count_at(edit.frame) : 0;
    if (at >= 2) {
        std::string indices;
        track->keyframes.records_at(edit.frame, [&](const BoneKeyframe &key) {
            if (!indices.empty())
                indices += ", ";
            indices += key.file_record >= 0 ? ("record " + std::to_string(key.file_record)) : "record (inserted)";
        });
        return refuse(op + ": bone '" + edit.bone + "' has " + std::to_string(at) + " records at frame " +
                      std::to_string(static_cast<long long>(edit.frame)) + " (" + indices +
                      "). The key at this frame is AMBIGUOUS (the sampler takes the frame's first record in canonical"
                      " order), so this operator refuses instead of picking for you -- nothing was written");
    }
    if (at == 0) {
        const std::string keys = (track == nullptr || track->keyframes.empty())
                                     ? std::string("this track carries no key at all")
                                     : ("this track's keys are on frames " + key_frames_text(track->keyframes));
        return refuse(op + ": bone '" + edit.bone + "' has no key at frame " +
                      std::to_string(static_cast<long long>(edit.frame)) + " (" + keys +
                      "). A curve lives ON a key, and this operator never creates one (motion_set_key does that)"
                      " -- nothing was written");
    }

    BoneKeyframe key = *track->keyframes.find(edit.frame);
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
    BoneKeyWrite write;
    write.model = edit.model;
    write.bone = edit.bone;
    write.frame = edit.frame;
    write.has_key = true;
    write.key = key;
    std::string problem;
    std::size_t removed = 0;
    EditData next = write_a_bone_key(*ctx.read.edit, write, &out.delta, &removed, &problem);
    if (!problem.empty())
        return refuse(op + ": " + problem);
    ctx.session.take_the_edit(std::move(next), out.delta);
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
    return out;
}

}
