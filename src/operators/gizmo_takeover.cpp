#include "operators/gizmo_machine.h"

#include "session/edit_data_write.h"
#include "eval/ik_constraint_graph.h"
#include "eval/ik_pose.h"
#include "eval/ik_takeover.h"
#include "eval/motion_edit.h"
#include "eval/motion_sampler.h"
#include "operators/derived_store.h"
#include "operators/gizmo_machine_detail.h"
#include "operators/model_graphs.h"
#include "operators/write_gates.h"
#include "session/model_assets.h"

#include <cstddef>
#include <string>

namespace mmdm {
namespace operators {

namespace {

//   A bone this model's own skeleton says is an IK bone, but this session carries no constraint graph for it: the
//   gesture has an IK bone to grab and nothing that says which chain it drives.
std::string the_ik_off_without_a_graph_text(const DeformSkeleton &skeleton, BoneIndex bone, FrameIndex frame) {
    return "gizmo: refusing to key " + ik_bone_label(skeleton, bone) + " at frame " + std::to_string(frame) +
           ": this motion has that IK SWITCHED OFF at this frame (the judgement is motion_sampler.h's ik_switch_on -"
           " the only implementation of 'is this IK enabled at this frame'), and a bone only drives its chain while"
           " its IK is enabled: the handle moves on screen and the picture does not (ticket 19's silent no-op). This"
           " session also carries NO constraint graph (no --ik-graph), so 'grab the IK bone = take this frame over'"
           " is not available here either. NOTHING was written.";
}

bool has_a_key_at(const MotionValue &motion, const std::string &bone, FrameIndex frame) {
    const BoneTrackValue *track = the_bone_track_named(motion, bone);
    return track != nullptr && track->keyframes.count_at(frame) != 0;
}

} // namespace

TakeoverSubject GizmoMachine::the_takeover_subject_of(const EditData &edit, std::size_t model,
                                                      const std::string &bone_name, FrameIndex frame) const {
    TakeoverSubject subject;
    if (model >= edit.models() || edit.model_at(model) == nullptr)
        return subject;
    const ModelAsset *asset = the_asset_of(edit, model);
    const MotionValue *motion = edit.motion_of(model);
    if (asset == nullptr || motion == nullptr)
        return subject;
    const DeformSkeleton &skeleton = asset->skeleton;
    const BoneIndex bone = skeleton.find(bone_name);
    if (bone < 0)
        return subject;
    subject.ik_bone = bone;
    subject.is_ik_bone = skeleton.bones[static_cast<std::size_t>(bone)].ik.enabled;
    if (!subject.is_ik_bone)
        return subject;
    SampledIk switches;
    ik_switches_at(*asset, *motion, frame, switches);
    subject.ik_on_at_frame = ik_switch_on(switches, bone);
    const GraphCell carried = the_constraint_graph_of(edit, model);
    if (carried.graph != nullptr) {
        std::size_t constraint = 0;
        BoneIndex resolved = -1;
        std::string error;
        if (ik_takeover_resolve_subject(*carried.graph, skeleton, bone_name, constraint, resolved, error)) {
            subject.is_graph_chain = true;
            subject.constraint = constraint;
            subject.chain_token = bone_name;
        }
    }
    if (!subject.ik_on_at_frame) {
        subject.ik_off_message = subject.is_graph_chain ? ik_takeover_ik_off_message(skeleton, *carried.graph,
                                                                                     subject.constraint, bone, frame)
                                                        : the_ik_off_without_a_graph_text(skeleton, bone, frame);
    }
    return subject;
}

TakeoverStep GizmoMachine::the_frame_is_taken_over(const TakeoverRequest &request, const EditData &edit,
                                                   const session::View &) const {
    TakeoverStep result;
    result.edit = edit;
    const auto refuse = [&result](const std::string &why) {
        result.ok = false;
        result.refused = true;
        result.wrote_key = false;
        result.problem = why;
        return result;
    };
    if (request.model >= edit.models() || edit.model_at(request.model) == nullptr) {
        return refuse("ik_takeover: model index " + std::to_string(request.model) +
                      " is out of range: the session has " + std::to_string(edit.models()) + " model instance(s)");
    }
    const ModelAsset *asset = the_asset_of(edit, request.model);
    const MotionValue *motion = edit.motion_of(request.model);
    if (asset == nullptr || motion == nullptr) {
        return refuse("ik_takeover: model index " + std::to_string(request.model) +
                      " names no motion in this session's edit data");
    }
    if (request.frame > motion->max_frame()) {
        return refuse("ik_takeover: frame " + std::to_string(request.frame) + " is outside [0, " +
                      std::to_string(motion->max_frame()) +
                      "] (the session motion's max frame): extending a motion's span is a separate operation -"
                      " nothing was written");
    }
    const GraphCell carried = the_constraint_graph_of(edit, request.model);
    if (carried.graph == nullptr || carried.graph->constraints.empty()) {
        return refuse("ik_takeover: this model carries NO constraint graph: the graph is the model's own edit data"
                      " (its text), and the parsed graph is what reading that text gives. Derive one with"
                      " build_ik_graph and hand it to the session; refusing instead of pretending the frame was taken"
                      " over");
    }
    const DeformSkeleton &skeleton = asset->skeleton;
    std::size_t constraint = 0;
    BoneIndex ik_bone = -1;
    std::string error;
    if (!ik_takeover_resolve_subject(*carried.graph, skeleton, request.chain, constraint, ik_bone, error)) {
        return refuse("ik_takeover: " + error + " (nothing was written)");
    }
    SampledIk switches;
    ik_switches_at(*asset, *motion, request.frame, switches);
    if (!ik_switch_on(switches, ik_bone)) {
        return refuse(ik_takeover_ik_off_message(skeleton, *carried.graph, constraint, ik_bone, request.frame));
    }
    const IkConstraint &chain = carried.graph->constraints[constraint];
    const std::string controller = ik_constraint_controller_name(chain);
    if (controller.empty()) {
        return refuse("ik_takeover: the constraint '" + chain.name +
                      "' has an explicit goal point, so there is no controller to key on frame " +
                      std::to_string(request.frame) + " -- nothing was written");
    }
    const BoneIndex controller_bone = skeleton.find(controller);
    if (controller_bone < 0) {
        return refuse("ik_takeover: the constraint '" + chain.name + "' hangs off the controller '" + controller +
                      "', which is not a bone of this model and this build has no controller store yet: the value has"
                      " no home, so nothing was written");
    }
    result.controller = controller;
    if (has_a_key_at(*motion, controller, request.frame)) {
        result.ok = true;
        result.wrote_key = false;
        return result;
    }
    const SampledBoneMotion value = MotionSampler(*asset, *motion).bone_at(request.frame, controller_bone);
    BoneKeyWrite write;
    write.model = request.model;
    write.bone = controller;
    write.frame = request.frame;
    write.has_key = true;
    write.key.frame = request.frame;
    write.key.translation = value.translate;
    write.key.rotation = Vec4{value.rotate.x, value.rotate.y, value.rotate.z, value.rotate.w};
    WrittenEdit written = a_bone_key_written(edit, write);
    if (!written.landed())
        return refuse("ik_takeover: the controller key of '" + controller + "' at frame " +
                      std::to_string(request.frame) + " could not be written: " + written.problem);
    result.edit = std::move(written.value);
    result.ok = true;
    result.wrote_key = true;
    result.moved_bones = 1;
    return result;
}

}
}
