#include "operators/pose_cells.h"

#include "core/gesture_override.h"
#include "core/math.h"
#include "core/model_asset.h"
#include "core/text_builder.h"
#include "eval/motion_edit.h"
#include "operators/answer.h"
#include "operators/edit_writes_internal.h"
#include "operators/gizmo_machine_detail.h"
#include "operators/operator.h"
#include "operators/registry.h"
#include "operators/values.h"
#include "session/selection.h"
#include "session/view_write.h"

#include <cmath>
#include <cstddef>
#include <string>

namespace mmdm {
namespace operators {
namespace {

//   Below this the four rotation cells are no rotation at all, and normalizing them would divide by nothing.
constexpr double kTheShortestRotation = 1.0e-6;

double size_of(const Quat &q) {
    return std::sqrt(static_cast<double>(q.x) * q.x + static_cast<double>(q.y) * q.y + static_cast<double>(q.z) * q.z +
                     static_cast<double>(q.w) * q.w);
}

//   What one hold lands: the rotation the candidate carries, the projection that made it, and the frame it stands on.
struct PoseHeld {
    Quat rotation;
    session::FixedAxisProjection projection;
    FrameIndex frame = 0;
};

//   The projection runs on every hold and not only on the confirm, because the swing it drops is a rotation the hand
//   would otherwise see and then lose. A controller has no axis and takes the rotation whole; a typing hold keeps the
//   number as it stands, and only the confirm makes it unit.
std::string rotation_of_the_cells(const Bone *subject, const Quat &cells, bool confirming, PoseHeld *pose, Quat *out) {
    if (subject != nullptr) {
        pose->projection = session::project_onto_fixed_axis(*subject, cells);
        if (pose->projection.applied) {
            *out = pose->projection.rotation;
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

void write_pose_held_data(OperatorData data, const PoseHeld &pose) {
    data.key("frame").integer(static_cast<long long>(pose.frame));
    data.key("held").truth(true);
    data.key("rotation")
        .begin_array()
        .number(pose.rotation.x)
        .number(pose.rotation.y)
        .number(pose.rotation.z)
        .number(pose.rotation.w)
        .end_array();
    data.key("projection").truth(pose.projection.applied);
    data.key("fixed_axis")
        .begin_array()
        .number(pose.projection.axis.x)
        .number(pose.projection.axis.y)
        .number(pose.projection.axis.z)
        .end_array();
    data.key("kept_degrees").number(pose.projection.kept_degrees);
    data.key("dropped_degrees").number(pose.projection.dropped_degrees);
}

AnswerWith<session::View> pose_refused(const session::View &view, const std::string &why) {
    AnswerWith<session::View> answer;
    answer.view() = view;
    answer.refuse(why);
    return answer;
}

//   The seven numbers a caller holds, as the candidate of the selection: a bone's own two halves, or the value of the
//   controller the selection stands on when it stands on no bone. Holding writes no key and moves no step - the Return
//   that writes keys is keypose, which reads this candidate first.
AnswerWith<session::View> pose_held(const Params &params, OperatorData data, const EditData &edit,
                                    const session::View &view, const session::EditStack &) {
    const char *op = "_hold_pose";
    const ModelAsset *asset = gizmo_detail::standing_asset(edit, view);
    if (asset == nullptr)
        return pose_refused(view, TextBuilder()
                                      .literal(op)
                                      .literal(": refusing: the model this session stands on names no file this session"
                                               " parsed, so there is no pose to hold")
                                      .take());
    const BoneIndex bone = view.selection().main_bone();
    const bool a_bone_stands = bone >= 0 && static_cast<std::size_t>(bone) < asset->skeleton.bones.size();
    const std::string controller = view.selection().controller;
    if (!a_bone_stands && controller.empty())
        return pose_refused(view, TextBuilder()
                                      .literal(op)
                                      .literal(": refusing: no bone and no controller is selected, so there is no pose"
                                               " to hold")
                                      .take());
    if (!a_bone_stands && place_of_a_name(*asset, controller).kind != ControllerKind::Controller)
        return pose_refused(view, TextBuilder()
                                      .literal(op)
                                      .literal(": refusing: the selected controller '")
                                      .literal(controller)
                                      .literal("' is not one this model's own chains name any more, so there is no"
                                               " value to hold")
                                      .take());
    PoseHeld pose;
    pose.frame = frame_this_session_stands_on(edit, view);
    const Quat rotation_cells{
        static_cast<float>(param_number(params, "rx")), static_cast<float>(param_number(params, "ry")),
        static_cast<float>(param_number(params, "rz")), static_cast<float>(param_number(params, "rw"))};
    const Vec3 position_cells{static_cast<float>(param_number(params, "px")),
                              static_cast<float>(param_number(params, "py")),
                              static_cast<float>(param_number(params, "pz"))};
    const Bone *subject = a_bone_stands ? &asset->skeleton.bones[static_cast<std::size_t>(bone)] : nullptr;
    Quat rotation_held = rotation_cells;
    const std::string problem =
        rotation_of_the_cells(subject, rotation_cells, param_switch(params, "confirming"), &pose, &rotation_held);
    if (!problem.empty())
        return pose_refused(
            view,
            TextBuilder().literal(op).literal(": refusing: ").literal(problem).literal("; nothing was held").take());
    pose.rotation = rotation_held;
    GestureOverride candidate = view.candidate();
    if (!candidate.belongs_to(view.selection().model_identity))
        candidate = GestureOverride{};
    candidate = candidate.placed_on(pose.frame, view.selection().model_identity);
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
    write_pose_held_data(data, pose);
    AnswerWith<session::View> answer;
    answer.view() = session::write_candidate(view, candidate);
    return answer;
}

using PoseHeldCall = decltype(&pose_held);

static_assert(writes_of_implementation<PoseHeldCall> == Writes{false, true, false});
static_assert(!touches_state_of_implementation<PoseHeldCall>);

}

void register_pose_cells_family() {
    Operator pose{"_hold_pose", OperatorVisibility::Internal};
    pose.summary =
        "hold the seven cells of one pose as the gesture candidate: the translation and the rotation of the selected"
        " bone, or the value of the selected controller when the selection stands on no bone. The evaluation reads the"
        " candidate over the motion, so the picture moves and no key is written; keypose is what lands the keys of the"
        " selected rows at exactly the numbers this candidate shows. A rotation is projected onto the bone's fixed"
        " axis on every hold, which the answer names; confirming closes the four rotation cells into the one unit"
        " rotation they mean, and a hold that is still typing keeps them as they stand";
    pose.params = {
        OperatorParam{"px", true, "the translation x the cells stand on, in the space a key carries it", "",
                      ParamType::Number, false},
        OperatorParam{"py", true, "the translation y the cells stand on, in the space a key carries it", "",
                      ParamType::Number, false},
        OperatorParam{"pz", true, "the translation z the cells stand on, in the space a key carries it", "",
                      ParamType::Number, false},
        OperatorParam{"rx", true, "the rotation x the four rotation cells stand on, as a quaternion component", "",
                      ParamType::Number, false},
        OperatorParam{"ry", true, "the rotation y the four rotation cells stand on, as a quaternion component", "",
                      ParamType::Number, false},
        OperatorParam{"rz", true, "the rotation z the four rotation cells stand on, as a quaternion component", "",
                      ParamType::Number, false},
        OperatorParam{"rw", true, "the rotation w the four rotation cells stand on, as a quaternion component", "",
                      ParamType::Number, false},
        OperatorParam{"confirming", true,
                      "true = this hold closes the four rotation cells as one rotation, which makes them unit; false ="
                      " the number is still being typed and is held as it stands",
                      kSwitchValues, ParamType::Switch, false},
    };
    pose.declares_data = [](io::DataSink &sink) {
        const OperatorData data(sink);
        write_pose_held_data(data, PoseHeld{});
    };
    pose.set_implementation(pose_held);
    add_operator(pose);
}

}
}
