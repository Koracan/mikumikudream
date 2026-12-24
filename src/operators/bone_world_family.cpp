module;
#include "core/project_value.h"
#include "core/gesture_override.h"
#include "core/evaluation_model_sources.h"
#include "core/editor_camera.h"
#include "core/display_options.h"
#include "core/pose_set.h"
#include "operators/bind.inc"

#include <cstddef>
#include <span>
#include <string>
#include <vector>
#include <algorithm>
#include <optional>
#include "io/data_sink_declaring.h"
#include "core/camera.h"
#include <array>
#include <cstdint>
#include <string_view>
#include "core/physics_profile.h"
#include "io/declared_shape.h"
#include <concepts>
#include <type_traits>
#include <utility>
#include "core/viewport_site.h"
#include <atomic>
#include <condition_variable>
#include <functional>
#include <memory>
#include <mutex>
#include <thread>

module mmdm.operators;

import mmdm.crossings;
import mmdm.edit;
import mmdm.eval;
import mmdm.gizmo;
import mmdm.math;
import mmdm.merkle;
import mmdm.model;
import mmdm.motion;
import mmdm.operator_base;
import mmdm.operator_values;
import mmdm.session;
import mmdm.text;
import mmdm.types;

namespace mmdm {
namespace operators {

namespace {

void write_bone_world(OperatorData data, const Mat4 &world, bool keyed) {
    data.begin_object();
    data.key("world").begin_array();
    for (const float number : world.m)
        data.number(number);
    data.end_array();
    data.key("keyed").truth(keyed);
    data.end_object();
}

void declare_bone_world_data(io::DataSink &sink) {
    sink.begin_array();
    write_bone_world(OperatorData(sink), Mat4{}, false);
    sink.end_array();
}

//   The names this call could not resolve, all of them at once: a typo is refused before the world is walked, and the
//   refusal says which names were wrong instead of answering zero for them.
std::string names_refused(OperatorId op, const ModelAsset &asset, const std::vector<std::string> &missing) {
    TextBuilder why;
    why.literal(name_of(op))
        .literal(": refusing: the bones this call names include names that model '")
        .literal(asset.name)
        .literal("' does not carry (")
        .integer(static_cast<long long>(asset.skeleton.bones.size()))
        .literal(" bones): ");
    for (std::size_t at = 0; at < missing.size(); at++) {
        if (at != 0)
            why.literal(", ");
        why.literal("'").literal(missing[at]).literal("'");
    }
    return why
        .literal(". A controller this model's chain plan names has a value but no world matrix, so it is not a"
                 " bone this call reads; nothing was read")
        .take();
}

std::string bone_world_rules(const op::bone_world_matrices &args) {
    if (args.bones->count > args.bones->value.size())
        return TextBuilder()
            .literal(name_of(operators::op::bone_world_matrices::operator_id))
            .literal(": refusing: bones carries at most ")
            .integer(kTextsAtMost)
            .literal(" entries; nothing was read")
            .take();
    return {};
}

Verdict bone_worlds_at_one_frame(const op::bone_world_matrices &args, OperatorData data, const EditData &edit,
                                 const session::View &view, const session::EditStack &) {
    const OperatorId op = args.operator_id;
    Verdict answer;
    if (const std::string preview_refusal = the_export_rule_refusal(op, view); !preview_refusal.empty()) {
        answer.refuse(preview_refusal);
        return answer;
    }
    const long long asked = *args.frame;
    std::size_t model = 0;
    std::string why;
    if (!model_a_call_names(edit, view, static_cast<bool>(args.model), args.model.value_or({}), &model, &why)) {
        answer.refuse(TextBuilder()
                          .literal(name_of(op))
                          .literal(": refusing: ")
                          .literal(why)
                          .literal("; nothing was read")
                          .take());
        return answer;
    }
    bind_assets(edit);
    const ModelAsset *asset = asset_of(edit, model);
    if (asset == nullptr) {
        answer.refuse(TextBuilder()
                          .literal(name_of(op))
                          .literal(": refusing: the model this call names has no skeleton this session parsed, so there"
                                   " is no bone matrix to read; nothing was read")
                          .take());
        return answer;
    }
    const std::span named(args.bones->value.data(), args.bones->count);
    if (named.empty()) {
        answer.refuse(TextBuilder()
                          .literal(name_of(op))
                          .literal(": refusing: bones names no bone, and this reading answers one world matrix per name"
                                   " it is given; nothing was read")
                          .take());
        return answer;
    }
    std::vector<BoneIndex> bones;
    bones.reserve(named.size());
    std::vector<std::string> missing;
    for (std::size_t at = 0; at < named.size(); at++) {
        const std::string name(named[at]);
        const BoneIndex bone = asset->skeleton.find(name);
        if (bone < 0)
            missing.push_back(name);
        else
            bones.push_back(bone);
    }
    if (!missing.empty()) {
        answer.refuse(names_refused(op, *asset, missing));
        return answer;
    }
    const SettledFramePose settled = the_settled_pose_of_a_frame(edit, view, asked);
    if (settled.poses == nullptr) {
        answer.refuse(TextBuilder()
                          .literal(name_of(op))
                          .literal(": refusing: ")
                          .literal(settled.refusal)
                          .literal("; nothing was read")
                          .take());
        return answer;
    }
    if (model >= settled.poses->size()) {
        answer.refuse(TextBuilder()
                          .literal(name_of(op))
                          .literal(": refusing: the settled pose of this frame carries ")
                          .integer(static_cast<long long>(settled.poses->size()))
                          .literal(" model(s), and the model this call names is #")
                          .integer(static_cast<long long>(model))
                          .literal(" - that is a defect, not a missing model; nothing was read")
                          .take());
        return answer;
    }
    const std::vector<BonePose> &posed = (*settled.poses)[model].bones;
    if (posed.size() != asset->skeleton.bones.size()) {
        answer.refuse(TextBuilder()
                          .literal(name_of(op))
                          .literal(": refusing: the settled pose of model '")
                          .literal(asset->name)
                          .literal("' carries ")
                          .integer(static_cast<long long>(posed.size()))
                          .literal(" bone(s) against a skeleton of ")
                          .integer(static_cast<long long>(asset->skeleton.bones.size()))
                          .literal(" - that is a defect, not a missing bone; nothing was read")
                          .take());
        return answer;
    }
    const FrameIndex frame = static_cast<FrameIndex>(asked);
    const MotionValue *motion = edit.motion_of(model);
    data.begin_array();
    for (const BoneIndex bone : bones) {
        const std::size_t at = static_cast<std::size_t>(bone);
        const auto *track = motion ? bone_track_named(*motion, asset->skeleton.bones[at].name) : nullptr;
        write_bone_world(data, posed[at].world, track && track->keyframes.count_at(frame) != 0);
    }
    data.end_array();
    return answer;
}

}

MMDM_BIND(bone_world_matrices, bone_worlds_at_one_frame, bone_world_rules, declare_bone_world_data,
          "one row per named bone in the order the call names them: the world matrix of the pose the export "
          "preview's world settles at the given frame, as 16 numbers in row-major order with translation at 3, "
          "7 and 11, and keyed whether the edit data's motion carries a key on that bone at that frame. A name "
          "that is not a bone of the model, a frame outside the keys' range, and a session not in the export "
          "preview are refused by name")

}
}
