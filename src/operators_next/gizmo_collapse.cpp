#include "operators_next/gizmo_machine.h"

#include "core/edit_data_write.h"
#include "core/pose_set.h"
#include "eval/ik_apply.h"
#include "eval/ik_constraint_graph.h"
#include "eval/ik_pose.h"
#include "eval/internal_ik.h"
#include "eval/key_space.h"
#include "eval/motion_edit.h"
#include "eval/motion_sampler.h"
#include "eval/skeleton_evaluator.h"
#include "operators_next/derived_store.h"
#include "operators_next/model_graphs.h"
#include "operators_next/write_gates.h"
#include "session_next/model_assets.h"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <map>
#include <set>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

namespace {

constexpr float kFoldReplayTolerance = 1.0e-4f;
constexpr float kFoldReplayAngleTolerance = 1.0e-4f;

std::vector<FrameIndex> keyed_frames_of(const MotionValue &motion, const std::string &name) {
    std::vector<FrameIndex> frames;
    if (const BoneTrackValue *track = the_bone_track_named(motion, name))
        track->keyframes.for_each([&frames](const BoneKeyframe &key) { frames.push_back(key.frame); });
    if (const ControllerTrackValue *track = find_controller_track(motion, name))
        track->keyframes.for_each([&frames](const ControllerKeyframe &key) { frames.push_back(key.frame); });
    std::sort(frames.begin(), frames.end());
    frames.erase(std::unique(frames.begin(), frames.end()), frames.end());
    return frames;
}

struct ResolvedPlace {
    bool ok = false;
    Vec3 world;
    IkTurn turn;
    std::string problem;
};

ResolvedPlace resolve_controller_place(const ModelAsset &model, const MotionValue &motion,
                                       const std::vector<BonePose> &source, const std::string &name, FrameIndex frame) {
    ResolvedPlace out;
    if (name.empty()) {
        out.problem = "no controller is named";
        return out;
    }
    const ControllerReading reading = read_controller_value(model, motion, name, frame);
    if (reading.place.kind == ControllerKind::Missing) {
        out.problem = "'" + name + "' is neither a bone of this model nor a controller track of this motion";
        return out;
    }
    if (reading.place.kind == ControllerKind::Bone) {
        const std::size_t index = static_cast<std::size_t>(reading.place.bone);
        if (index >= source.size()) {
            out.problem = "the controller '" + name + "' is a bone this frame's pose does not carry";
            return out;
        }
        out.ok = true;
        out.world = Vec3{source[index].world.m[3], source[index].world.m[7], source[index].world.m[11]};
        return out;
    }
    const ControllerTrackValue *track = find_controller_track(motion, name);
    if (track == nullptr) {
        out.problem = "the controller '" + name + "' has no track in this motion";
        return out;
    }
    Mat4 parent_world = Mat4{};
    if (!track->parent_bone.empty()) {
        const BoneIndex parent = model.skeleton.find(track->parent_bone);
        if (parent >= 0 && static_cast<std::size_t>(parent) < source.size())
            parent_world = source[static_cast<std::size_t>(parent)].world;
    }
    SampledController value;
    value.has_keys = reading.has_key;
    value.offset = reading.value;
    value.rotation = reading.rotation;
    out.ok = true;
    out.world = controller_in_world(*track, value, parent_world).position;
    out.turn =
        ik_turn_of_value(Quat{value.rotation.x, value.rotation.y, value.rotation.z, value.rotation.w}, parent_world);
    return out;
}

//   The bones one fold writes per driven frame: every link of the chain, plus the bones between two links. A twist bone
//   is not a link, but it follows the chain root through its append; without its key the geometry between two links is
//   not rigid in a plain-FK replay, and the written frame does not come back to the solved answer.
std::vector<std::size_t> bones_to_fold(const DeformSkeleton &skeleton, const IkConstraint &constraint) {
    std::vector<std::size_t> bones;
    for (std::size_t k = 0; k < constraint.links.size(); k++) {
        const BoneIndex link = constraint.links[k].bone;
        if (link < 0 || static_cast<std::size_t>(link) >= skeleton.bones.size())
            continue;
        if (k != 0) {
            const BoneIndex stop = constraint.links[k - 1].bone;
            std::vector<std::size_t> between;
            BoneIndex walk = skeleton.bones[static_cast<std::size_t>(link)].parent;
            for (std::size_t guard = 0; walk >= 0 && walk != stop && guard < skeleton.bones.size() + 1; guard++) {
                between.push_back(static_cast<std::size_t>(walk));
                walk = skeleton.bones[static_cast<std::size_t>(walk)].parent;
            }
            for (std::size_t i = between.size(); i-- > 0;)
                bones.push_back(between[i]);
        }
        bones.push_back(static_cast<std::size_t>(link));
    }
    return bones;
}

std::string name_list(const std::set<std::string> &names) {
    std::string text;
    for (const std::string &name : names)
        text += (text.empty() ? "" : ", ") + name;
    return text;
}

struct IntendedBoneKey {
    std::size_t bone = 0;
    FrameIndex frame = 0;
    Vec3 translation;
    Vec4 rotation{0.0f, 0.0f, 0.0f, 1.0f};
};

struct IntendedControllerDrop {
    std::string name;
    FrameIndex frame = 0;
};

struct FoldGoal {
    FrameIndex frame = 0;
    std::string name;
    BoneIndex end = -1;
    Vec3 goal;
    Quat end_rotation;
};

struct IntendedIkSwitch {
    std::string bone;
    FrameIndex frame = 0;
    bool enabled = false;
};

//   One IK switch record on the value, with the writer's own checks: the bone has to carry IK, the frame has to be a
//   frame, and a frame with two records is ambiguous and refused. A record that already says the same thing is no
//   write.
bool the_ik_switch_is_written(EditData &probe, const ModelAsset &asset, std::size_t model, const std::string &bone,
                              FrameIndex frame, bool enabled, WriteAccount &deltas, bool *changed,
                              std::string *problem) {
    *changed = false;
    const BoneIndex index = asset.skeleton.find(bone);
    if (index < 0) {
        *problem = "'" + bone + "' is not a bone of model '" + asset.name + "'";
        return false;
    }
    if (!asset.skeleton.bones[static_cast<std::size_t>(index)].ik.enabled) {
        *problem = "'" + bone + "' carries no IK in this model, so a switch record for it would say nothing";
        return false;
    }
    if (frame < 0) {
        *problem = "frame " + std::to_string(frame) + " is not a frame";
        return false;
    }
    const MotionValue *motion = probe.motion_of(model);
    if (motion == nullptr) {
        *problem = "model " + std::to_string(model) + " names no motion";
        return false;
    }
    const IkTrackValue *track = the_ik_track_named(*motion, bone);
    const std::size_t at = track != nullptr ? track->keyframes.count_at(frame) : 0;
    if (at >= 2) {
        *problem = "'" + bone + "' has " + std::to_string(at) + " switch records at frame " + std::to_string(frame) +
                   ": the state is ambiguous";
        return false;
    }
    if (at != 0 && track->keyframes.find(frame)->enabled == enabled)
        return true;
    IkSwitchWrite write;
    write.model = model;
    write.bone = bone;
    write.frame = frame;
    write.has_key = true;
    write.key.frame = frame;
    write.key.enabled = enabled;
    WrittenEdit written = an_ik_switch_written(probe, write);
    if (!written.landed()) {
        *problem = written.problem;
        return false;
    }
    probe = std::move(written.value);
    note_the_write(deltas, written);
    *changed = true;
    return true;
}

} // namespace

ControllerFold GizmoMachine::the_controllers_are_collapsed(std::size_t model, const EditData &edit) const {
    ControllerFold result;
    result.edit = edit;
    const auto fail = [&result, &edit](const std::string &why) {
        result.ok = false;
        result.problem = why;
        result.edit = edit;
        result.deltas.clear();
        result.changed = false;
        return result;
    };
    if (edit.models() == 0)
        return fail("collapse_controllers: this session holds no model instance, so there is no skeleton to fold a"
                    " controller into - nothing was written");
    if (model >= edit.models())
        return fail("collapse_controllers: there is no model " + std::to_string(model) + " in this session (" +
                    std::to_string(edit.models()) +
                    " model instance(s)) - the fold works on the graph of the model it names, and an out of range"
                    " index is not read as model 0; nothing was written");
    const IkConstraintGraph *document_graph = the_carried_graph(edit, model);
    if (document_graph == nullptr || document_graph->constraints.empty())
        return fail("collapse_controllers: this session holds no constraint graph for model " + std::to_string(model) +
                    " (build_controllers or build_ik_graph first), so no controller drives any chain - nothing was"
                    " written");
    const IkConstraintGraph &graph = *document_graph;
    const ModelAsset *asset = the_asset_of(edit, model);
    const MotionValue *motion = edit.motion_of(model);
    if (asset == nullptr || motion == nullptr)
        return fail("collapse_controllers: model " + std::to_string(model) + " names no parsed asset or no motion");
    const ModelAsset &model_asset = *asset;
    const MotionValue &model_motion = *motion;
    const DeformSkeleton &skeleton = model_asset.skeleton;
    const FrameIndex max_frame = model_motion.max_frame();
    result.constraints = graph.constraints.size();

    std::map<FrameIndex, std::vector<std::size_t>> driven;
    for (std::size_t at = 0; at < graph.constraints.size(); at++) {
        const std::string name = ik_constraint_controller_name(graph.constraints[at]);
        if (name.empty())
            continue;
        for (FrameIndex frame : keyed_frames_of(model_motion, name))
            driven[frame].push_back(at);
    }
    result.driven_frames = driven.size();
    if (driven.empty()) {
        result.ok = true;
        result.edit = edit;
        return result;
    }

    //   Sampling and the source pose are read before any key is written: a written key changes this frame's
    //   interpolation, and what is read after that is no longer the pose the fold was planned on.
    MotionSampler sampler(model_asset, model_motion);
    std::map<FrameIndex, SampledMotion> samples;
    std::map<FrameIndex, std::vector<BonePose>> source_poses;
    {
        const std::vector<EvaluationModelSource> source_table =
            evaluation_model_sources_of(edit, the_derived_store().assets);
        SkeletonEvaluator evaluator(nullptr, 1, std::string());
        PoseSet poses;
        for (const auto &entry : driven) {
            const FrameIndex frame = entry.first;
            SampledMotion sampled;
            sampled.resize(model_asset);
            sampler.sample(frame, sampled);
            samples.emplace(frame, std::move(sampled));
            evaluator.evaluate(source_table, poses, frame, GestureOverride{});
            if (evaluator.results().size() <= model || evaluator.results()[model].bones.size() != skeleton.bones.size())
                return fail("collapse_controllers: the evaluator did not produce one world transform per bone for"
                            " frame " +
                            std::to_string(static_cast<int>(frame)) +
                            ", so the pose that frame shows cannot be read - nothing was written");
            source_poses.emplace(frame, evaluator.results()[model].bones);
        }
    }

    //   The shadow value: the writes land on a copy, so "what is this frame after that key" is asked of the value the
    //   answer will carry and the session's own value is not touched until the whole fold has been replayed.
    EditData probe = edit;
    SkeletonEvaluator scratch_evaluator(nullptr, 1, std::string());
    PoseSet scratch_poses;
    const auto evaluate_scratch = [&](FrameIndex frame, std::vector<BonePose> &out, std::string &why) {
        const std::vector<EvaluationModelSource> table = evaluation_model_sources_of(probe, the_derived_store().assets);
        scratch_evaluator.evaluate(table, scratch_poses, frame, GestureOverride{});
        if (scratch_evaluator.results().size() <= model ||
            scratch_evaluator.results()[model].bones.size() != skeleton.bones.size()) {
            why = "the evaluator did not produce one world transform per bone for frame " +
                  std::to_string(static_cast<int>(frame));
            return false;
        }
        out = scratch_evaluator.results()[model].bones;
        return true;
    };

    std::vector<IntendedIkSwitch> switches;
    std::vector<IntendedBoneKey> writes;
    std::vector<IntendedControllerDrop> drops;
    std::vector<FoldGoal> goals;
    std::set<std::string> written_bones;
    std::set<std::string> dropped_controllers;
    std::set<std::string> switched_bones;
    std::set<std::pair<std::string, FrameIndex>> dropped;
    std::set<FrameIndex> folded_frames;
    std::set<FrameIndex> skipped_frames;
    float worst_residual = 0.0f;
    Vec3 requested_goal;
    float worst_requested_distance = 0.0f;
    std::size_t solves = 0;
    std::size_t ik_switches_written = 0;

    //   Whether this frame's own model IK leaves the constraint alone: an IK that is off drives nothing, so the chain
    //   on this frame is already plain FK.
    const auto ik_off_here = [&](FrameIndex frame, const IkConstraint &constraint) -> BoneIndex {
        BoneIndex ik_bone = -1;
        if (constraint.goal_kind == IkGoalKind::kBone)
            ik_bone = constraint.goal_bone;
        else if (constraint.goal_kind == IkGoalKind::kController)
            ik_bone = skeleton.find(constraint.goal_controller);
        if (ik_bone >= 0 && !ik_switch_on(samples.at(frame), ik_bone))
            return ik_bone;
        return -1;
    };

    for (const auto &entry : driven) {
        const FrameIndex frame = entry.first;
        const std::vector<BonePose> &source = source_poses[frame];
        std::vector<IkBoneTransform> pose = ik_world_pose_from_evaluation(source);
        bool any_here = false;
        bool wrote_here = false;

        //   Which of this model's own IK chains cover the bones this frame writes: the same judgement the key writer
        //   reads, so "which IK touches this chain" is not a second opinion.
        std::set<BoneIndex> blocking;
        for (std::size_t at : entry.second) {
            const IkConstraint &constraint = graph.constraints[at];
            if (ik_off_here(frame, constraint) >= 0)
                continue;
            for (std::size_t bone : bones_to_fold(skeleton, constraint)) {
                if (bone >= skeleton.bones.size())
                    continue;
                const BoneIndex owner = ik_bone_driving(skeleton, samples.at(frame), static_cast<BoneIndex>(bone));
                if (owner >= 0 && ik_switch_on(samples.at(frame), owner))
                    blocking.insert(owner);
            }
        }
        for (BoneIndex ik_bone : blocking) {
            const std::string name = skeleton.bones[static_cast<std::size_t>(ik_bone)].name;
            const MotionValue &now_motion = probe.motion_of(model) != nullptr ? *probe.motion_of(model) : model_motion;
            const IkSwitchReading here = read_ik_switch(model_asset, now_motion, name, frame);
            const IkSwitchReading after = read_ik_switch(model_asset, now_motion, name, frame + 1);
            const IkSwitchConcession concession = ik_switch_concession(frame, here.enabled, after.enabled);
            if (!concession.writes)
                continue;
            bool changed = false;
            std::string why;
            if (!the_ik_switch_is_written(probe, model_asset, model, name, concession.off_frame, false, result.deltas,
                                          &changed, &why))
                return fail("collapse_controllers: the fold would have to switch the model's own IK " +
                            ik_bone_label(skeleton, ik_bone) + " OFF at frame " +
                            std::to_string(static_cast<int>(concession.off_frame)) +
                            " and the one write point refuses it: " + why + " - nothing was written");
            switches.push_back(IntendedIkSwitch{name, concession.off_frame, false});
            if (changed)
                ik_switches_written += 1;
            if (concession.restore_frame <= max_frame) {
                bool restored = false;
                if (!the_ik_switch_is_written(probe, model_asset, model, name, concession.restore_frame,
                                              concession.restore_enabled, result.deltas, &restored, &why))
                    return fail("collapse_controllers: the fold would have to put the model's own IK " +
                                ik_bone_label(skeleton, ik_bone) + " back at frame " +
                                std::to_string(static_cast<int>(concession.restore_frame)) +
                                " and the one write point refuses it: " + why + " - nothing was written");
                switches.push_back(IntendedIkSwitch{name, concession.restore_frame, concession.restore_enabled});
                if (restored)
                    ik_switches_written += 1;
            }
            switched_bones.insert(name);
        }

        for (std::size_t at : entry.second) {
            const IkConstraint &constraint = graph.constraints[at];
            const std::string controller = ik_constraint_controller_name(constraint);
            const BoneIndex ik_bone = ik_off_here(frame, constraint);
            if (ik_bone >= 0) {
                skipped_frames.insert(frame);
                result.skipped.push_back("frame " + std::to_string(static_cast<int>(frame)) + ": " +
                                         ik_bone_label(skeleton, ik_bone) + " is switched OFF here, so " +
                                         constraint.name + " drives nothing on this frame");
                continue;
            }
            if (wrote_here) {
                std::vector<BonePose> now;
                std::string why;
                if (!evaluate_scratch(frame, now, why))
                    return fail("collapse_controllers: " + why + " - nothing was written");
                pose = ik_world_pose_from_evaluation(now);
            }

            IkConstraint to_solve = constraint;
            IkTurn turn;
            if (constraint.goal_kind == IkGoalKind::kController) {
                const ResolvedPlace goal =
                    resolve_controller_place(model_asset, model_motion, source, constraint.goal_controller, frame);
                if (!goal.ok)
                    return fail("collapse_controllers: frame " + std::to_string(static_cast<int>(frame)) +
                                ": the goal of the constraint '" + constraint.name +
                                "' cannot be read: " + goal.problem + " - nothing was written");
                to_solve.goal_bone = -1;
                to_solve.goal_position = goal.world;
                turn = goal.turn;
            }
            IkPole pole;
            if (!constraint.pole_controller.empty()) {
                const ResolvedPlace where =
                    resolve_controller_place(model_asset, model_motion, source, constraint.pole_controller, frame);
                if (!where.ok)
                    return fail("collapse_controllers: frame " + std::to_string(static_cast<int>(frame)) +
                                ": the pole of the constraint '" + constraint.name +
                                "' cannot be read: " + where.problem + " - nothing was written");
                pole.has = true;
                pole.position = where.world;
            }

            IkSolveResult solved;
            if (!solve_internal_ik(skeleton, to_solve, pose, pole, turn, solved)) {
                std::string detail;
                for (const IkSolveWarning &warning : solved.warnings)
                    detail += (detail.empty() ? "" : "; ") + warning.code + ": " + warning.message;
                return fail("collapse_controllers: the constraint '" + constraint.name +
                            "' cannot be solved for frame " + std::to_string(static_cast<int>(frame)) + " (" + detail +
                            ") - nothing was written");
            }
            solves++;
            worst_residual = std::fmax(worst_residual, solved.residual);
            if (solved.requested_distance >= worst_requested_distance) {
                worst_requested_distance = solved.requested_distance;
                requested_goal = solved.requested_goal;
            }

            //   The end bone is written only when it was actually turned: an identity key writes nothing, and that is
            //   what keeps a fold over a motion with no driven controller byte-for-byte the same as its source.
            std::vector<std::size_t> bones = bones_to_fold(skeleton, constraint);
            if (turn.has && constraint.end_bone >= 0) {
                const std::size_t end = static_cast<std::size_t>(constraint.end_bone);
                if (std::find(bones.begin(), bones.end(), end) == bones.end())
                    bones.push_back(end);
            }
            for (std::size_t bone : bones) {
                if (bone >= pose.size() || bone >= source.size())
                    continue;
                std::vector<BonePose> now;
                std::string why;
                if (!evaluate_scratch(frame, now, why))
                    return fail("collapse_controllers: " + why + " - nothing was written");
                if (bone >= now.size())
                    continue;
                const BoneIndex parent = skeleton.bones[bone].parent;
                const Quat parent_world =
                    parent >= 0 && static_cast<std::size_t>(parent) < now.size()
                        ? quat_normalize(quat_from_mat4(now[static_cast<std::size_t>(parent)].world))
                        : Quat{};
                const Quat desired_local = quat_normalize(quat_mul(quat_conjugate(parent_world), pose[bone].rotation));
                const Quat anim_new = key_space_rotation(desired_local, quat_normalize(now[bone].append_rotate),
                                                         quat_normalize(now[bone].base_rotate));
                IntendedBoneKey write;
                write.bone = bone;
                write.frame = frame;
                write.translation =
                    key_space_translate(now[bone].translate, now[bone].base_translate, now[bone].append_translate);
                write.rotation = Vec4{anim_new.x, anim_new.y, anim_new.z, anim_new.w};
                BoneKeyWrite key_write;
                key_write.model = model;
                key_write.bone = skeleton.bones[bone].name;
                key_write.frame = frame;
                key_write.has_key = true;
                key_write.key.frame = frame;
                key_write.key.translation = write.translation;
                key_write.key.rotation = write.rotation;
                WrittenEdit written = a_bone_key_written(probe, key_write);
                if (!written.landed())
                    return fail("collapse_controllers: the fold would have to write a key on " +
                                ik_bone_label(skeleton, static_cast<BoneIndex>(bone)) + " at frame " +
                                std::to_string(static_cast<int>(frame)) +
                                " and the one write point refuses it: " + written.problem +
                                " NOTHING was written (no half fold: bone keys and controller keys go together)");
                probe = std::move(written.value);
                note_the_write(result.deltas, written);
                writes.push_back(write);
                written_bones.insert(skeleton.bones[bone].name);
                any_here = true;
                wrote_here = true;
            }
            if (constraint.end_bone >= 0) {
                FoldGoal goal;
                goal.frame = frame;
                goal.name = constraint.name;
                goal.end = constraint.end_bone;
                goal.goal = solved.goal;
                if (static_cast<std::size_t>(constraint.end_bone) < pose.size())
                    goal.end_rotation = quat_normalize(pose[static_cast<std::size_t>(constraint.end_bone)].rotation);
                goals.push_back(goal);
            }
            //   The controller's keys in this segment go with the bone keys that replace them. A bone-type controller's
            //   value lives in that bone's own key, and that key is the author's animation too, so it is not dropped
            //   here; and a frame the model's own IK drives is refused by the bone writer before this point.
            if (!controller.empty() && dropped.insert(std::make_pair(controller, frame)).second) {
                if (locate_controller(skeleton, model_motion, controller).kind == ControllerKind::Controller) {
                    drops.push_back(IntendedControllerDrop{controller, frame});
                    dropped_controllers.insert(controller);
                }
            }
        }
        if (any_here)
            folded_frames.insert(frame);
    }

    if (writes.empty() && drops.empty()) {
        result.ok = true;
        result.edit = edit;
        result.changed = false;
        result.folded_frames = 0;
        result.solves = solves;
        result.ik_switches = 0;
        result.ik_bones.assign(switched_bones.begin(), switched_bones.end());
        if (result.skipped.empty())
            result.skipped.push_back("nothing was folded: every driven frame is one the model's own IK leaves alone");
        return result;
    }

    //   The frame the fold will hand out is replayed from the keys it wrote: the chain end's distance to its goal and
    //   its orientation against the solved one are what a consumer sees. A fold a consumer cannot replay is not handed
    //   out.
    float worst_replay = 0.0f;
    float worst_replay_angle = 0.0f;
    std::size_t replay_samples = 0;
    for (const FoldGoal &goal : goals) {
        const std::size_t end = static_cast<std::size_t>(goal.end);
        if (end >= skeleton.bones.size())
            continue;
        std::vector<BonePose> now;
        std::string why;
        if (!evaluate_scratch(goal.frame, now, why))
            return fail("collapse_controllers: " + why + " - nothing was written");
        if (end >= now.size())
            continue;
        const Vec3 replayed{now[end].world.m[3], now[end].world.m[7], now[end].world.m[11]};
        const float error = length(replayed - goal.goal);
        const float angle = ik_rotation_angle(quat_normalize(quat_from_mat4(now[end].world)), goal.end_rotation);
        if ((error > kFoldReplayTolerance || angle > kFoldReplayAngleTolerance))
            result.skipped.push_back("replay drift at frame " + std::to_string(static_cast<int>(goal.frame)) + " (" +
                                     goal.name + ")");
        worst_replay = std::fmax(worst_replay, error);
        worst_replay_angle = std::fmax(worst_replay_angle, angle);
        replay_samples++;
    }
    const bool position_drifted = worst_replay > kFoldReplayTolerance;
    const bool orientation_drifted = worst_replay_angle > kFoldReplayAngleTolerance;
    if (position_drifted || orientation_drifted) {
        const std::string which = position_drifted && orientation_drifted
                                      ? std::string("both halves drifted")
                                      : (position_drifted ? std::string("the position half drifted")
                                                          : std::string("the orientation half drifted"));
        return fail("collapse_controllers: the keys this fold would write do not replay to the pose it solved, so " +
                    which + ": the chain end lands " + std::to_string(static_cast<double>(worst_replay)) +
                    " MMD units away from its goal when the written keys are evaluated again (tolerance " +
                    std::to_string(static_cast<double>(kFoldReplayTolerance)) + ") and its world orientation is " +
                    std::to_string(static_cast<double>(worst_replay_angle)) +
                    " radians away from the one that was solved (tolerance " +
                    std::to_string(static_cast<double>(kFoldReplayAngleTolerance)) +
                    "). NOTHING was written: a fold a consumer cannot replay is not handed out");
    }

    //   The controller keys go last, on the same value the bone keys and switches are on: one value, so the caller's
    //   one landing is one undo step.
    std::size_t controller_keys = 0;
    for (const IntendedControllerDrop &drop : drops) {
        const MotionValue *now_motion = probe.motion_of(model);
        if (now_motion == nullptr)
            continue;
        const ControllerTrackValue *track = find_controller_track(*now_motion, drop.name);
        if (track == nullptr || track->keyframes.find(drop.frame) == nullptr)
            continue;
        ControllerKeyWrite write;
        write.model = model;
        write.name = drop.name;
        write.has_track = true;
        write.parent_bone = track->parent_bone;
        write.rest = track->rest;
        write.frame = drop.frame;
        write.has_key = false;
        WrittenEdit written = a_controller_key_written(probe, write);
        if (!written.landed())
            return fail("collapse_controllers: the controller key of '" + drop.name + "' at frame " +
                        std::to_string(static_cast<int>(drop.frame)) + " could not be dropped: " + written.problem);
        probe = std::move(written.value);
        note_the_write(result.deltas, written);
        controller_keys++;
    }

    result.ok = true;
    result.problem.clear();
    result.folded_frames = folded_frames.size();
    result.solves = solves;
    result.bone_keys = writes.size();
    result.controller_keys = controller_keys;
    result.ik_switches = ik_switches_written;
    result.bones.assign(written_bones.begin(), written_bones.end());
    result.controllers.assign(dropped_controllers.begin(), dropped_controllers.end());
    result.ik_bones.assign(switched_bones.begin(), switched_bones.end());
    result.worst_residual = worst_residual;
    result.requested_goal = requested_goal;
    result.worst_requested_distance = worst_requested_distance;
    result.replay_samples = replay_samples;
    result.worst_replay = worst_replay;
    if (!skipped_frames.empty()) {
        std::string frames;
        for (FrameIndex frame : skipped_frames)
            frames += (frames.empty() ? "" : ",") + std::to_string(static_cast<int>(frame));
        result.skipped.push_back("frames left alone: [" + frames + "]");
    }
    result.edit = std::move(probe);
    result.changed = result.edit.identity() != edit.identity();
    return result;
}

}
}
