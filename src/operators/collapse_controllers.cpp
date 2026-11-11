#include "session/timeline.h"

#include "eval/ik_constraint_graph.h"
#include "eval/ik_pose.h"
#include "eval/internal_ik.h"
#include "eval/key_space.h"
#include "eval/motion_edit.h"
#include "eval/motion_sampler.h"
#include "operators/edit_actions.h"
#include "session/edit_seam.h"
#include "session/model_assets.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <map>
#include <set>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace session {
namespace {

constexpr float kFoldReplayTolerance = 1.0e-4f;
// 朝向那一半的容差，单位是弧度：它与位置那一格不是同一个量，取同一个量级是刻意的。
constexpr float kFoldReplayAngleTolerance = 1.0e-4f;

//   折叠的探针：一份值加一个只接写吧台的壳。写进来的值落在它自己这一份上，于是"先写一笔
//   再看这一帧是什么姿态"问的是真的那一份值，而真会话一个字节都没动，撤销栈也没动。
class ProbeValue : public LandTheEdit {
  public:
    explicit ProbeValue(EditData start) : value_(std::move(start)) {}

    void take_the_edit(EditData edit, const EditDelta &) override { value_ = std::move(edit); }

    const EditData &value() const { return value_; }

  private:
    EditData value_;
};

// 这个名字在这一份动作里的键都在哪几帧（骨型的键住在骨键里，非骨住在控制器自己那一份里）。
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
    // 值里的转要的那个世界增量；骨型控制器的值就是那根骨的键，这一档不读它。
    IkTurn turn;
    std::string problem;
};

// 一个控制器在哪（世界坐标）：值的唯一来源是 read_controller_value，落地的唯一解是 controller_in_world。
// 骨型控制器的值就在那根骨里，MMD 的语义是「IK 目标 = 那根骨的世界位置」。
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
            out.problem = "'" + name + "' is bone " + std::to_string(index) + " and this frame's pose has " +
                          std::to_string(source.size()) + " bone(s)";
            return out;
        }
        out.ok = true;
        out.world = Vec3{source[index].world.m[3], source[index].world.m[7], source[index].world.m[11]};
        return out;
    }
    ControllerTrackValue track;
    track.name = name;
    track.parent_bone = reading.parent_bone;
    track.rest = reading.rest;
    Mat4 parent_world = mat4_identity();
    if (!reading.parent_bone.empty()) {
        const BoneIndex parent = model.skeleton.find(reading.parent_bone);
        if (parent < 0 || static_cast<std::size_t>(parent) >= source.size()) {
            out.problem = "the controller '" + name + "' is captured in the parent bone '" + reading.parent_bone +
                          "', which this model does not carry";
            return out;
        }
        parent_world = source[static_cast<std::size_t>(parent)].world;
    }
    SampledController value;
    value.has_keys = reading.has_key;
    value.offset = reading.value;
    value.rotation = reading.rotation;
    out.ok = true;
    out.world = controller_in_world(track, value, parent_world).position;
    out.turn =
        ik_turn_of_value(Quat{value.rotation.x, value.rotation.y, value.rotation.z, value.rotation.w}, parent_world);
    return out;
}

// 这一帧要写哪些骨，按 root -> tip：链上的每一节，加上相邻两节之间那些（捩り骨不在链里，但它由付与跟着链根
// 转；不写它的键，链上两节之间的几何在纯 FK 重放里就不是刚体，写下去的那一帧回不到解算的答案）。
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

std::string frames_text(const std::set<FrameIndex> &frames) {
    std::string text;
    for (FrameIndex frame : frames)
        text += (text.empty() ? "" : ",") + std::to_string(static_cast<int>(frame));
    return text;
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
    // 解出来的末端朝向：重放要把它一起交回来，否则"转"的那一半没有守卫。
    Quat end_rotation;
};

// 折叠写下去的一笔模型自带 IK 开关：哪根骨、哪一帧、开还是关。
struct IntendedIkSwitch {
    std::string bone;
    FrameIndex frame = 0;
    bool enabled = false;
};

}

bool TimelineSession::collapse_controllers_into_plain_fk(AppSession &the_session, std::size_t index,
                                                         ControllerFoldReport *report, std::string *problem) {
    const auto fail = [this, report, problem](const std::string &message) {
        if (problem != nullptr)
            *problem = message;
        if (report != nullptr) {
            report->ok = false;
            report->problem = message;
        }
        log_.push_back("[FAIL] timeline: " + message);
        return false;
    };
    if (problem != nullptr)
        problem->clear();
    if (report != nullptr)
        *report = ControllerFoldReport{};
    if (edit_.models() == 0)
        return fail("collapse_controllers: this session holds no model instance, so there is no skeleton to fold a"
                    " controller into - nothing was written");
    if (index >= edit_.models())
        return fail("collapse_controllers: there is no model " + std::to_string(index) + " in this session (" +
                    std::to_string(edit_.models()) +
                    " model instance(s)) - the fold works on the graph of the model it names, and an out of range"
                    " index is not read as model 0; nothing was written");
    //   折叠解的是控制器那几条约束，而它们只住在文档自己那一格里（从模型按需派生出来的那一半只有模型自己的 IK）。
    const IkConstraintGraph *document_graph = the_document_graph(index);
    if (document_graph == nullptr || document_graph->constraints.empty())
        return fail("collapse_controllers: this session holds no constraint graph for model " + std::to_string(index) +
                    " (build_controllers or build_ik_graph first), so no controller drives any chain - nothing was"
                    " written");
    const IkConstraintGraph &graph = *document_graph;

    const ModelValue &model_value = *edit_.model_at(index);
    const ModelAsset &model = *asset_of(index);
    const MotionValue &motion = model_value.motion();
    const DeformSkeleton &skeleton = model.skeleton;
    const FrameIndex max_frame = motion.max_frame();
    if (report != nullptr)
        report->constraints = graph.constraints.size();

    std::map<FrameIndex, std::vector<std::size_t>> driven;
    for (std::size_t at = 0; at < graph.constraints.size(); at++) {
        const std::string name = ik_constraint_controller_name(graph.constraints[at]);
        if (name.empty())
            continue;
        for (FrameIndex frame : keyed_frames_of(motion, name))
            driven[frame].push_back(at);
    }
    if (report != nullptr)
        report->driven_frames = driven.size();
    if (driven.empty()) {
        if (report != nullptr)
            report->ok = true;
        log_.push_back("[INFO] timeline: collapse: no controller of this graph carries a key in this motion, so no"
                       " frame is solved and the motion keeps its own values (that is what 'generate then collapse is"
                       " byte identical' means)");
        return true;
    }

    //   采样与源姿态都要在写键之前做完：写进去的键会改这一帧的插值，之后读到的就不是折叠前所见的那一份。
    MotionSampler sampler(model, motion);
    std::map<FrameIndex, SampledMotion> samples;
    std::map<FrameIndex, std::vector<BonePose>> source_poses;
    {
        //   The table the evaluator reads comes out of the value this session holds: the same table the session
        //   itself evaluates with, so the reading below is the reading the viewport would have.
        const std::vector<EvaluationModelSource> probe_models = evaluation_model_sources_of(edit_, assets_);
        SkeletonEvaluator evaluator(nullptr, 1, std::string());
        PoseSet poses;
        for (const auto &entry : driven) {
            const FrameIndex frame = entry.first;
            SampledMotion sampled;
            sampled.resize(model);
            sampler.sample(frame, sampled);
            samples.emplace(frame, std::move(sampled));
            evaluator.evaluate(probe_models, poses, frame, GestureOverride{});
            if (evaluator.results().empty() || evaluator.results().front().bones.size() != skeleton.bones.size()) {
                return fail("collapse_controllers: the evaluator did not produce one world transform per bone for"
                            " frame " +
                            std::to_string(static_cast<int>(frame)) +
                            ", so the pose that frame shows cannot be read"
                            " - nothing was written");
            }
            source_poses.emplace(frame, evaluator.results().front().bones);
        }
    }

    //   影子场景：这一遍把答案真的写进去，于是「上一节写下去之后下一节的父骨在哪、它自己的付与是什么」是从
    //   求值器读出来的，而不是从解算器那份世界姿态里猜的。写入者在这一遍就判过：模型自带 IK 驱动着链上的骨
    //   时，它按名拒绝，而此时会话里一处改动都还没发生。
    //   折叠要先问"把这一笔写下去之后这一帧是什么姿态"：问的是那一份值，于是探针就是一份值
    //   加一个只接写吧台的壳：它不压栈、不碰真会话，复算完就扔。
    ProbeValue probe(edit_);
    SkeletonEvaluator scratch_evaluator(nullptr, 1, std::string());
    PoseSet scratch_poses;
    const auto evaluate_scratch = [&](FrameIndex frame, std::vector<BonePose> &out, std::string &why) {
        const std::vector<EvaluationModelSource> scratch_models = evaluation_model_sources_of(probe.value(), assets_);
        scratch_evaluator.evaluate(scratch_models, scratch_poses, frame, GestureOverride{});
        if (scratch_evaluator.results().empty() ||
            scratch_evaluator.results().front().bones.size() != skeleton.bones.size()) {
            why = "the evaluator did not produce one world transform per bone for frame " +
                  std::to_string(static_cast<int>(frame));
            return false;
        }
        out = scratch_evaluator.results().front().bones;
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

    //   这一帧这条约束要不要绕开：模型自带的那条 IK 关着时它什么也没驱动（链上的姿态本来就是纯 FK）。
    const auto ik_off_here = [&](FrameIndex frame, const IkConstraint &constraint) -> BoneIndex {
        BoneIndex ik_bone = -1;
        if (constraint.goal_kind == IkGoalKind::kBone)
            ik_bone = constraint.goal_bone;
        else if (constraint.goal_kind == IkGoalKind::kController)
            ik_bone = model.skeleton.find(constraint.goal_controller);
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

        //   这一帧要写的那几根骨被模型自带的哪几条 IK 盖着：问的是写入者守门用的同一处判定
        //   （ik_bone_driving），不是另抄一份「哪条 IK 碰这条链」。盖着的那几条在这一帧关掉、
        //   区间之后那一帧按源动作恢复——这两笔的语义只有 motion_edit 的 ik_switch_concession 一份。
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
            //   源动作在这两帧上的状态从 motion_edit 的那一处读法读：折叠帧上它开着（不然这条骨不会进 blocking），
            //   区间之后那一帧按它自己的源状态恢复。
            const IkSwitchReading here = read_ik_switch(
                model, probe.value().motion_of(index) == nullptr ? motion : *probe.value().motion_of(index), name,
                frame);
            const IkSwitchReading after = read_ik_switch(
                model, probe.value().motion_of(index) == nullptr ? motion : *probe.value().motion_of(index), name,
                frame + 1);
            const IkSwitchConcession concession = ik_switch_concession(frame, here.enabled, after.enabled);
            if (!concession.writes)
                continue;
            WritingContext ctx(the_session);
            ctx.read.edit = &probe.value();
            ctx.read.assets = model_assets_of(probe.value(), assets_);
            ctx.read.active_model = index;
            IkSwitchEditOutcome off = set_ik_switch(ctx, name, concession.off_frame, false);
            if (!off.ok) {
                return fail("collapse_controllers: the fold would have to switch the model's own IK " +
                            ik_bone_label(skeleton, ik_bone) + " OFF at frame " +
                            std::to_string(static_cast<int>(concession.off_frame)) +
                            " and the one write point refuses it: " + off.message + " - nothing was written");
            }
            off.the_edit.land(probe);
            switches.push_back(IntendedIkSwitch{name, concession.off_frame, false});
            if (concession.restore_frame <= max_frame) {
                IkSwitchEditOutcome back =
                    set_ik_switch(ctx, name, concession.restore_frame, concession.restore_enabled);
                if (!back.ok) {
                    return fail("collapse_controllers: the fold would have to put the model's own IK " +
                                ik_bone_label(skeleton, ik_bone) + " back at frame " +
                                std::to_string(static_cast<int>(concession.restore_frame)) +
                                " and the one write point refuses it: " + back.message + " - nothing was written");
                }
                back.the_edit.land(probe);
                switches.push_back(IntendedIkSwitch{name, concession.restore_frame, concession.restore_enabled});
            } else {
                log_.push_back("[INFO] timeline: collapse: frame " +
                               std::to_string(static_cast<int>(concession.restore_frame)) +
                               " is past this motion's"
                               " last frame (" +
                               std::to_string(static_cast<int>(max_frame)) + "), so the restore record of " +
                               ik_bone_label(skeleton, ik_bone) +
                               " is not written: there is no frame after the folded one to restore, and a record"
                               " past the last key would stretch the motion");
            }
            switched_bones.insert(name);
        }

        for (std::size_t at : entry.second) {
            const IkConstraint &constraint = graph.constraints[at];
            const std::string controller = ik_constraint_controller_name(constraint);
            const BoneIndex ik_bone = ik_off_here(frame, constraint);
            if (ik_bone >= 0) {
                skipped_frames.insert(frame);
                if (report != nullptr) {
                    report->skipped.push_back("frame " + std::to_string(static_cast<int>(frame)) + ": " +
                                              ik_bone_label(skeleton, ik_bone) + " is switched OFF here, so " +
                                              constraint.name + " drives nothing on this frame");
                }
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
                    resolve_controller_place(model, motion, source, constraint.goal_controller, frame);
                if (!goal.ok) {
                    return fail("collapse_controllers: frame " + std::to_string(static_cast<int>(frame)) +
                                ": the goal of the constraint '" + constraint.name +
                                "' cannot be read: " + goal.problem + " - nothing was written");
                }
                to_solve.goal_bone = -1;
                to_solve.goal_position = goal.world;
                turn = goal.turn;
            }
            IkPole pole;
            if (!constraint.pole_controller.empty()) {
                const ResolvedPlace where =
                    resolve_controller_place(model, motion, source, constraint.pole_controller, frame);
                if (!where.ok) {
                    return fail("collapse_controllers: frame " + std::to_string(static_cast<int>(frame)) +
                                ": the pole of the constraint '" + constraint.name +
                                "' cannot be read: " + where.problem + " - nothing was written");
                }
                pole.has = true;
                pole.position = where.world;
            }

            IkSolveResult solved;
            if (!solve_internal_ik(skeleton, to_solve, pose, pole, turn, solved)) {
                std::string detail;
                for (const IkSolveWarning &warning : solved.warnings)
                    detail += (detail.empty() ? "" : "; ") + warning.code + ": " + warning.message;
                return fail("collapse_controllers: the constraint '" + constraint.name +
                            "' cannot be solved for"
                            " frame " +
                            std::to_string(static_cast<int>(frame)) + " (" + detail + ") - nothing was written");
            }
            solves++;
            worst_residual = std::fmax(worst_residual, solved.residual);
            if (solved.requested_distance >= worst_requested_distance) {
                worst_requested_distance = solved.requested_distance;
                requested_goal = solved.requested_goal;
            }

            //  末端骨只在它真的被转了之后才写：恒等的键一个字都不写，"没驱动过控制器时折叠输出与源动作逐字节
            //  相同"这条不变量靠的就是这一条。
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
                WritingContext ctx(the_session);
                ctx.read.edit = &probe.value();
                ctx.read.assets = model_assets_of(probe.value(), assets_);
                ctx.read.active_model = index;
                BoneKeyEdit edit;
                edit.model = index;
                edit.bone = skeleton.bones[bone].name;
                edit.frame = frame;
                edit.has_translation = true;
                edit.translation = write.translation;
                edit.has_rotation = true;
                edit.rotation = write.rotation;
                mmdm::EditOutcome dry = apply_bone_key_edit(ctx, BoneKeyEditKind::Set, edit);
                if (!dry.ok) {
                    return fail("collapse_controllers: the fold would have to write a key on " +
                                ik_bone_label(skeleton, static_cast<BoneIndex>(bone)) + " at frame " +
                                std::to_string(static_cast<int>(frame)) +
                                " and the one write point refuses it: " + dry.message +
                                " NOTHING was written (no half fold: bone keys and controller keys go together)");
                }
                dry.the_edit.land(probe);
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
            //   这一段里那些控制器的键跟着一起走。骨型的值住在骨键里，而那根骨这一帧的键也是作者的动画：
            //   它不在这里被删（模型自带 IK 开着时本函数更会先被写入者按名拒绝）。
            if (!controller.empty() && dropped.insert(std::make_pair(controller, frame)).second) {
                if (locate_controller(skeleton, motion, controller).kind == ControllerKind::Controller) {
                    drops.push_back(IntendedControllerDrop{controller, frame});
                    dropped_controllers.insert(controller);
                }
            }
        }
        if (any_here)
            folded_frames.insert(frame);
    }

    if (writes.empty() && drops.empty()) {
        if (report != nullptr) {
            report->ok = true;
            if (report->skipped.empty())
                report->skipped.push_back("nothing was folded: every driven frame is one the model's own IK leaves"
                                          " alone");
        }
        log_.push_back("[INFO] timeline: collapse: " + std::to_string(driven.size()) +
                       " frame(s) carry a controller key and not one of them could be folded (the model's own IK is"
                       " switched off there), so the motion keeps its own values");
        return true;
    }

    //   影子场景里那几帧的链末端，是照着写下去的那些键重放出来的：它到目标的那一段距离、它的朝向与解出来的那一份
    //   差多远，就是这一份折叠交出去以后消费者重放会看到的东西。哪一半对不上都不交（与 collapse 那条路径同一条纪律）。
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
        if ((error > kFoldReplayTolerance || angle > kFoldReplayAngleTolerance) && report != nullptr)
            report->problem = "frame " + std::to_string(static_cast<int>(goal.frame)) + " (" + goal.name + ")";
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

    //   开关先落：骨键的写入者在同一帧问的是这份动作自己的 IK 状态，先关掉它才写得进去。
    std::size_t ik_switches = 0;
    //   这一整笔是一步撤销：开关、骨键、控制器键三半同进同退（一步就是这一条调用所在的那一层作用域）。
    for (const IntendedIkSwitch &write : switches) {
        WritingContext ctx(the_session);
        ctx.read.edit = &edit_;
        ctx.read.assets = model_assets_of(edit_, assets_);
        ctx.read.active_model = index;
        IkSwitchEditOutcome outcome = set_ik_switch(ctx, write.bone, write.frame, write.enabled);
        if (!outcome.ok) {
            return fail("collapse_controllers: the IK switch of '" + write.bone + "' at frame " +
                        std::to_string(static_cast<int>(write.frame)) + " could not be written (" + outcome.message +
                        "); the ones already written stay in the data, and this transaction's deltas say which");
        }
        outcome.the_edit.land(*this);
        if (outcome.changed)
            ik_switches++;
    }
    std::size_t bone_keys = 0;
    for (const IntendedBoneKey &write : writes) {
        EditRequest request;
        request.kind = EditKind::Set;
        request.frame = static_cast<int>(write.frame);
        request.bone = static_cast<int>(write.bone);
        request.bone_name = skeleton.bones[write.bone].name;
        request.transform.translate = write.translation;
        request.transform.rotate = Quat{write.rotation.x, write.rotation.y, write.rotation.z, write.rotation.w};
        request.has_translation = true;
        request.has_rotation = true;
        const EditOutcome outcome = apply_edit_request(the_session, request);
        if (!outcome.ok) {
            return fail("collapse_controllers: the write point refused the folded key on " + request.bone_name +
                        " at frame " + std::to_string(request.frame) + " (" + outcome.problem +
                        ") after the dry run accepted it - the bone keys already written stay in the data, and this"
                        " transaction's deltas say which ones");
        }
        bone_keys++;
    }

    std::size_t controller_keys = 0;
    for (const IntendedControllerDrop &drop : drops) {
        const ControllerTrackValue *track = find_controller_track(edit_.model_at(index)->motion(), drop.name);
        if (track == nullptr)
            continue;
        if (track->keyframes.find(drop.frame) == nullptr)
            continue;
        ControllerKeyWrite write;
        write.model = index;
        write.name = drop.name;
        write.has_track = true;
        write.parent_bone = track->parent_bone;
        write.rest = track->rest;
        write.frame = drop.frame;
        write.has_key = false;
        EditDelta delta;
        std::string problem;
        std::size_t removed = 0;
        EditData next = write_a_controller_key(edit_, write, &delta, &removed, &problem);
        if (!problem.empty()) {
            return fail("collapse_controllers: the controller key of '" + drop.name + "' at frame " +
                        std::to_string(static_cast<int>(drop.frame)) + " could not be dropped: " + problem);
        }
        take_the_edit(std::move(next), delta);
        controller_keys++;
    }

    if (report != nullptr) {
        report->ok = true;
        report->problem.clear();
        report->folded_frames = folded_frames.size();
        report->solves = solves;
        report->bone_keys = bone_keys;
        report->controller_keys = controller_keys;
        report->ik_switches = ik_switches;
        report->bones.assign(written_bones.begin(), written_bones.end());
        report->controllers.assign(dropped_controllers.begin(), dropped_controllers.end());
        report->ik_bones.assign(switched_bones.begin(), switched_bones.end());
        report->worst_residual = worst_residual;
        report->requested_goal = requested_goal;
        report->worst_requested_distance = worst_requested_distance;
        report->replay_samples = replay_samples;
        report->worst_replay = worst_replay;
    }

    char line[1400];
    std::snprintf(line, sizeof(line),
                  "[INFO] timeline: collapse: %zu of %zu driven frame(s) were folded (%zu solve(s), %zu link key(s)"
                  " on [%s], worst residual %.9g), %zu model IK switch key(s) of [%s] were written and %zu"
                  " controller key(s) of [%s] were dropped in the same transaction; the written keys replay the"
                  " solved pose over %zu sample(s) with worst %.9g MMD units and %.9g radians; frames left alone: [%s];"
                  " one undo step puts every half back together",
                  folded_frames.size(), driven.size(), solves, bone_keys, name_list(written_bones).c_str(),
                  static_cast<double>(worst_residual), ik_switches, name_list(switched_bones).c_str(), controller_keys,
                  name_list(dropped_controllers).c_str(), replay_samples, static_cast<double>(worst_replay),
                  static_cast<double>(worst_replay_angle), frames_text(skipped_frames).c_str());
    log_.push_back(line);
    return true;
}

}
}
