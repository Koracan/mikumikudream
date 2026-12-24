module;
#include "core/project_value.h"
#include "core/evaluation_model_sources.h"
#include "core/editor_camera.h"
#include "core/display_options.h"
#include "core/pose_set.h"
#include "operators/bind.inc"

#include "core/gesture_override.h"
#include <cmath>
#include <cstddef>
#include <string>
#include <utility>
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
#include "core/viewport_site.h"
#include <atomic>
#include <condition_variable>
#include <functional>
#include <memory>
#include <mutex>
#include <thread>
#include <span>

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
import mmdm.operator_gizmo;
import mmdm.operator_values;
import mmdm.session;
import mmdm.text;
import mmdm.types;

namespace mmdm {
namespace operators {
namespace {

void write_pose_held_data(OperatorData data, FrameIndex frame, const Quat &rotation,
                          const session::FixedAxisProjection &projection) {
    data.key("frame").integer(static_cast<long long>(frame));
    data.key("held").truth(true);
    data.key("rotation")
        .begin_array()
        .number(rotation.x)
        .number(rotation.y)
        .number(rotation.z)
        .number(rotation.w)
        .end_array();
    data.key("projection").truth(projection.applied);
    data.key("fixed_axis")
        .begin_array()
        .number(projection.axis.x)
        .number(projection.axis.y)
        .number(projection.axis.z)
        .end_array();
    data.key("kept_degrees").number(projection.kept_degrees);
    data.key("dropped_degrees").number(projection.dropped_degrees);
}

void declare_pose_held_data(io::DataSink &sink) {
    write_pose_held_data(OperatorData(sink), 0, Quat{}, session::FixedAxisProjection{});
}

//   Below this the four rotation cells are no rotation at all, and normalizing them would divide by nothing.
constexpr double kTheShortestRotation = 1.0e-6;

double size_of(const Quat &q) {
    return std::sqrt(static_cast<double>(q.x) * q.x + static_cast<double>(q.y) * q.y + static_cast<double>(q.z) * q.z +
                     static_cast<double>(q.w) * q.w);
}

//   The projection runs on every hold and not only on the confirm, because the swing it drops is a rotation the hand
//   would otherwise see and then lose. A controller has no axis and takes the rotation whole; a typing hold keeps the
//   number as it stands, and only the confirm makes it unit.
std::string rotation_of_the_cells(const Bone *subject, const Quat &cells, bool confirming,
                                  session::FixedAxisProjection *projection, Quat *out) {
    if (subject != nullptr) {
        *projection = session::project_onto_fixed_axis(*subject, cells);
        if (projection->applied) {
            *out = projection->rotation;
            return std::string();
        }
    }
    if (!confirming) {
        *out = cells;
        return std::string();
    }
    if (size_of(cells) < kTheShortestRotation)
        return "the four rotation cells hold the zero quaternion, which is no rotation at all";
    *out = quat_normalize(cells);
    return std::string();
}

VerdictWith<session::View> pose_refused(const session::View &view, const std::string &why) {
    VerdictWith<session::View> answer;
    answer.view() = view;
    answer.refuse(why);
    return answer;
}

//   The seven numbers a caller holds, as the candidate of the selection: a bone's own two halves, or the value of the
//   controller the selection stands on when it stands on no bone. Holding writes no key and moves no step - the Return
//   that writes keys is keypose, which reads this candidate first.
VerdictWith<session::View> pose_held(const op::_hold_pose &args, OperatorData data, const EditData &edit,
                                     const session::View &view, const session::EditStack &) {
    const OperatorId op = args.operator_id;
    const ModelAsset *asset = gizmo_detail::standing_asset(edit, view);
    if (asset == nullptr)
        return pose_refused(view, TextBuilder()
                                      .literal(name_of(op))
                                      .literal(": refusing: the model this session stands on names no file this session"
                                               " parsed, so there is no pose to hold")
                                      .take());
    const BoneIndex bone = view.selection().main_bone();
    const bool a_bone_stands = bone >= 0 && static_cast<std::size_t>(bone) < asset->skeleton.bones.size();
    const std::string controller = view.selection().controller;
    if (!a_bone_stands && controller.empty())
        return pose_refused(view, TextBuilder()
                                      .literal(name_of(op))
                                      .literal(": refusing: no bone and no controller is selected, so there is no pose"
                                               " to hold")
                                      .take());
    if (!a_bone_stands && place_of_a_name(*asset, controller).kind != ControllerKind::Controller)
        return pose_refused(view, TextBuilder()
                                      .literal(name_of(op))
                                      .literal(": refusing: the selected controller '")
                                      .literal(controller)
                                      .literal("' is not one this model's own chains name any more, so there is no"
                                               " value to hold")
                                      .take());
    const FrameIndex frame = frame_this_session_stands_on(edit, view);
    session::FixedAxisProjection projection;
    const Quat rotation_cells{static_cast<float>(*args.rx), static_cast<float>(*args.ry), static_cast<float>(*args.rz),
                              static_cast<float>(*args.rw)};
    const Vec3 position_cells{static_cast<float>(*args.px), static_cast<float>(*args.py), static_cast<float>(*args.pz)};
    const Bone *subject = a_bone_stands ? &asset->skeleton.bones[static_cast<std::size_t>(bone)] : nullptr;
    Quat rotation_held = rotation_cells;
    const std::string problem =
        rotation_of_the_cells(subject, rotation_cells, *args.confirming, &projection, &rotation_held);
    if (!problem.empty())
        return pose_refused(view, TextBuilder()
                                      .literal(name_of(op))
                                      .literal(": refusing: ")
                                      .literal(problem)
                                      .literal("; nothing was held")
                                      .take());
    GestureOverride candidate = view.candidate();
    if (!candidate.belongs_to(view.selection().model_identity))
        candidate = GestureOverride{};
    candidate = candidate.placed_on(frame, view.selection().model_identity);
    if (!a_bone_stands) {
        GestureOverrideController entry;
        entry.name = controller;
        entry.has_rotation = true;
        entry.rotation = rotation_held;
        entry.has_position = true;
        entry.position = position_cells;
        candidate.put_controller(entry);
    } else {
        GestureOverrideBone entry;
        entry.bone = bone;
        entry.has_rotation = true;
        entry.rotation = rotation_held;
        entry.has_translation = true;
        entry.translation = position_cells;
        candidate.put(entry);
    }
    write_pose_held_data(data, frame, rotation_held, projection);
    VerdictWith<session::View> answer;
    answer.view() = session::write_candidate(view, candidate);
    return answer;
}

}

MMDM_BIND(_hold_pose, pose_held, nullptr, declare_pose_held_data,
          "hold the translation and rotation of the selected bone or controller as the gesture candidate. No key "
          "is written until the candidate's numbers are landed as keys on the selected rows; a rotation is "
          "projected onto the bone's fixed axis on every hold")

}
}
