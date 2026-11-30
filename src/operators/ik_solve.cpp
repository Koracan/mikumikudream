#include "operators/ik_solve.h"

#include "core/bone_hierarchy.h"
#include "core/gesture_override.h"
#include "core/text_builder.h"
#include "eval/append_source.h"
#include "eval/ik_apply.h"
#include "eval/ik_chains.h"
#include "eval/ik_trial.h"
#include "eval/internal_ik.h"
#include "eval/key_space.h"
#include "eval/motion_edit.h"
#include "eval/motion_sampler.h"
#include "operators/answer.h"
#include "operators/crossings_candidate.h"
#include "operators/derived_store.h"
#include "operators/edit_writes_internal.h"
#include "operators/gesture_writes.h"
#include "operators/operator.h"
#include "operators/registry.h"
#include "operators/values.h"
#include "session/view_write.h"

#include <algorithm>
#include <cstddef>
#include <cstring>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

namespace {

//   The one conversion between the units a caller reads and the units a pose is computed in: a model unit is 8 cm, and
//   every centimetre this answer carries is this line. The arithmetic stays in model units and crosses that line once,
//   on its way out.
constexpr double kCentimetresPerModelUnit = 8.0;
double centimetres_of(double model_units) { return model_units * kCentimetresPerModelUnit; }

Vec3 a_point_of(const NumbersView &numbers) {
    return Vec3{static_cast<float>(numbers[0]), static_cast<float>(numbers[1]), static_cast<float>(numbers[2])};
}

Vec3 a_position_of(const Mat4 &world) { return Vec3{world.m[3], world.m[7], world.m[11]}; }

//   The quaternion a key would carry, said one way every time: normalized, and the one of the two quaternions a rotation
//   has whose w is not negative. A caller that mixes these into a sparse track then leaves a key by the short way.
Quat a_quaternion_with_w_not_negative(Quat rotation) {
    rotation = quat_normalize(rotation);
    if (rotation.w < 0.0f)
        return Quat{-rotation.x, -rotation.y, -rotation.z, -rotation.w};
    return rotation;
}

//   One bone a chain moves, in the plan's own order: follows says the bone's own cells still put it where this frame shows
//   it, so a bone the write-back placed, or one another model holds, keeps the world this frame gives it and the bones
//   below it follow that.
struct ChainBone {
    BoneIndex bone = -1;
    bool follows = true;
};

//   One bone as the pose a write of this answer's cells lands: where it stands then, and the two cells a link's key carries
//   to put it there.
struct WalkedBone {
    Mat4 world;
    Vec3 translation;
    Quat rotation;
};

struct IkSolveBone {
    std::string bone;
    Vec3 world_pos;
    Quat world_rot;
    Vec3 translation;
    Quat rotation;
    bool limited = false;
};

struct IkSolveReading {
    std::string model;
    std::string model_name;
    FrameIndex frame = 0;
    std::string chain;
    std::string constraint;
    std::string goal;
    std::string goal_home;
    std::string end_bone;
    bool driven = false;
    std::string outcome;
    long long loops = 0;
    double residual_cm = 0.0;
    double beyond_reach_cm = 0.0;
    Vec3 goal_world;
    Vec3 translation;
    Vec3 end_world_pos;
    Quat end_world_rot;
    std::vector<IkSolveBone> bones;
    double pose_farthest_cm = 0.0;
    double pose_mean_travel_cm = 0.0;
    std::string pose_farthest_bone;
};

void write_a_point(OperatorData data, const Vec3 &point) {
    data.begin_array().number(point.x).number(point.y).number(point.z).end_array();
}

void write_a_quaternion(OperatorData data, const Quat &rotation) {
    data.begin_array().number(rotation.x).number(rotation.y).number(rotation.z).number(rotation.w).end_array();
}

void write_ik_solve_data(OperatorData data, const IkSolveReading &reading) {
    data.key("model").text(reading.model);
    data.key("model_name").text(reading.model_name);
    data.key("frame").integer(static_cast<long long>(reading.frame));
    data.key("chain").text(reading.chain);
    data.key("constraint").text(reading.constraint);
    data.key("goal").text(reading.goal);
    data.key("goal_home").text(reading.goal_home);
    data.key("end_bone").text(reading.end_bone);
    data.key("driven").truth(reading.driven);
    data.key("outcome").text(reading.outcome);
    data.key("loops").integer(reading.loops);
    data.key("residual_cm").number(reading.residual_cm);
    data.key("beyond_reach_cm").number(reading.beyond_reach_cm);
    data.key("goal_world");
    write_a_point(data, reading.goal_world);
    data.key("translation");
    write_a_point(data, reading.translation);
    data.key("end").begin_object();
    data.key("bone").text(reading.end_bone);
    data.key("world_pos");
    write_a_point(data, reading.end_world_pos);
    data.key("world_rot");
    write_a_quaternion(data, reading.end_world_rot);
    data.end_object();
    data.key("bones").begin_array();
    for (const IkSolveBone &bone : reading.bones) {
        data.begin_object();
        data.key("bone").text(bone.bone);
        data.key("world_pos");
        write_a_point(data, bone.world_pos);
        data.key("world_rot");
        write_a_quaternion(data, bone.world_rot);
        data.key("translation");
        write_a_point(data, bone.translation);
        data.key("rotation");
        write_a_quaternion(data, bone.rotation);
        data.key("limited").truth(bone.limited);
        data.end_object();
    }
    data.end_array();
    data.key("pose_farthest_cm").number(reading.pose_farthest_cm);
    data.key("pose_mean_travel_cm").number(reading.pose_mean_travel_cm);
    data.key("pose_farthest_bone").text(reading.pose_farthest_bone);
}

//   What one trial came to, in the shape both halves answer with.
struct AChainTrial {
    bool ok = false;
    std::string problem;
    IkSolveOutcome outcome = IkSolveOutcome::kInvalid;
    int loops = 0;
    std::vector<IkTrialLink> links;
};

//   The bones a chain moves, each with whether its own cells still put it where this frame shows it.
std::vector<ChainBone> the_bones_a_chain_moves(const std::vector<BoneIndex> &covered, const std::vector<BonePose> &pose,
                                               const DeformSkeleton &skeleton) {
    std::vector<ChainBone> out;
    out.reserve(covered.size());
    for (const BoneIndex bone : covered) {
        ChainBone one;
        one.bone = bone;
        const std::size_t at = static_cast<std::size_t>(bone);
        if (at < pose.size()) {
            const BoneIndex parent = bone_link(skeleton, bone).parent;
            const Mat4 above = parent >= 0 && static_cast<std::size_t>(parent) < pose.size()
                                   ? pose[static_cast<std::size_t>(parent)].world
                                   : Mat4{};
            const Mat4 recomposed = mat4_mul(above, pose[at].local);
            one.follows = std::memcmp(&recomposed, &pose[at].world, sizeof(Mat4)) == 0;
        }
        out.push_back(one);
    }
    return out;
}

//   The local a link stands in with its own chain off: its own keyed cells, which is where the engine's own solve starts
//   that link too.
Mat4 the_local_a_link_key_gives_it(const BonePose &bone) {
    const Quat rotation = quat_normalize(quat_mul(quat_mul(bone.anim_rotate, bone.base_rotate), bone.append_rotate));
    return mat4_from_trs(bone.base_translate + bone.anim_translate + bone.append_translate, rotation);
}

//   The bones in the order a write lands them: a bone only after the bone it hangs on and after the bone it eats an
//   append transform from, because both of those are cells it reads. The plan's own order is a depth-first walk, which
//   can put a bone before the one its append comes from (an ankle beside a knee is one such pair).
std::vector<ChainBone> in_the_order_a_write_lands_them(const std::vector<ChainBone> &bones,
                                                       const DeformSkeleton &skeleton) {
    const auto emitted_at = [&bones](BoneIndex bone, const std::vector<char> &emitted) {
        for (std::size_t at = 0; at < bones.size(); at++) {
            if (bones[at].bone == bone)
                return emitted[at] != 0;
        }
        return true;
    };
    std::vector<char> emitted(bones.size(), 0);
    std::vector<ChainBone> out;
    out.reserve(bones.size());
    while (out.size() < bones.size()) {
        bool progress = false;
        for (std::size_t at = 0; at < bones.size(); at++) {
            if (emitted[at] != 0)
                continue;
            const std::size_t i = static_cast<std::size_t>(bones[at].bone);
            const BoneIndex parent = bone_link(skeleton, bones[at].bone).parent;
            const BoneIndex append_parent = skeleton.bones[i].append.parent;
            if (!emitted_at(parent, emitted))
                continue;
            if (eats_append(skeleton, i) && !emitted_at(append_parent, emitted))
                continue;
            emitted[at] = 1;
            out.push_back(bones[at]);
            progress = true;
        }
        if (progress)
            continue;
        for (std::size_t at = 0; at < bones.size(); at++) {
            if (emitted[at] != 0)
                continue;
            emitted[at] = 1;
            out.push_back(bones[at]);
        }
    }
    return out;
}

//   The links in the order the plan lists them, root first: the evaluation keeps a PMX chain in the file's own order, which
//   puts the end's nearest link first, while a chain is read, listed and walked from its root down.
void links_in_the_order_of_the_plan(std::vector<IkTrialLink> *links, const IkConstraint &constraint) {
    std::vector<IkTrialLink> ordered;
    ordered.reserve(links->size());
    for (const IkConstraintLink &link : constraint.links) {
        for (const IkTrialLink &one : *links) {
            if (one.bone != link.bone)
                continue;
            ordered.push_back(one);
            break;
        }
    }
    if (ordered.size() == links->size())
        *links = std::move(ordered);
}

//   The pose a write of this call's cells lands, walked from the chain's own bones down: a link stands where the solve left
//   it, every other bone keeps the cells this frame gives it, and a bone that eats an append transform takes that transform
//   from the cells the bone above it now carries. Walking it here rather than reading the solve's own state is what makes
//   the answer the pose a sparse write produces and not the pose a solve leaves half applied.
std::vector<WalkedBone> the_pose_the_write_lands(const DeformSkeleton &skeleton, const std::vector<ChainBone> &bones,
                                                 const std::vector<BoneIndex> &links,
                                                 const std::vector<Mat4> &link_locals,
                                                 const std::vector<BonePose> &pose) {
    std::vector<WalkedBone> out;
    out.resize(bones.size());
    std::vector<Vec3> walked_anim_translations(bones.size());
    std::vector<Quat> walked_anim_rotations(bones.size());
    std::vector<Vec3> walked_appends(bones.size());
    std::vector<Quat> walked_append_rotations(bones.size());
    for (std::size_t at = 0; at < bones.size(); at++) {
        const std::size_t i = static_cast<std::size_t>(bones[at].bone);
        if (i >= pose.size())
            continue;
        const BonePose &bone = pose[i];
        std::size_t link_at = links.size();
        for (std::size_t k = 0; k < links.size(); k++) {
            if (links[k] != bones[at].bone)
                continue;
            link_at = k;
            break;
        }
        Vec3 append_translate = bone.append_translate;
        Quat append_rotate = bone.append_rotate;
        if (eats_append(skeleton, i)) {
            const BoneIndex append_parent = skeleton.bones[i].append.parent;
            std::size_t parent_at = bones.size();
            for (std::size_t back = 0; back < at; back++) {
                if (bones[back].bone != append_parent)
                    continue;
                parent_at = back;
                break;
            }
            if (parent_at != bones.size()) {
                const std::size_t p = static_cast<std::size_t>(append_parent);
                AppendSourcePose source;
                source.anim_translate = walked_anim_translations[parent_at];
                source.anim_rotate = walked_anim_rotations[parent_at];
                source.base_translate = pose[p].base_translate;
                source.base_rotate = pose[p].base_rotate;
                source.initial_translate = bone_rest_offset(skeleton, append_parent);
                source.append_translate = walked_appends[parent_at];
                source.append_rotate = walked_append_rotations[parent_at];
                source.ik_rotate = Quat{};
                source.parent_has_append = eats_append(skeleton, p);
                source.parent_is_ik_link = false;
                append_translate = append_translate_from(source, skeleton.bones[i].append);
                append_rotate = append_rotate_from(source, skeleton.bones[i].append);
            }
        }
        const bool keeps_its_append = std::memcmp(&append_rotate, &bone.append_rotate, sizeof(Quat)) == 0 &&
                                      std::memcmp(&append_translate, &bone.append_translate, sizeof(Vec3)) == 0;
        Vec3 anim_translate = bone.anim_translate;
        Vec3 local_translation = bone.base_translate + bone.anim_translate + append_translate;
        Quat anim_rotate = bone.anim_rotate;
        if (link_at < links.size()) {
            const Mat4 &solved = link_locals[link_at];
            local_translation = Vec3{solved.m[3], solved.m[7], solved.m[11]};
            anim_rotate = key_space_rotation(quat_from_mat4(solved), append_rotate, bone.base_rotate);
            if (!keeps_its_append)
                anim_translate = key_space_translate(local_translation, bone.base_translate, append_translate);
        }
        walked_anim_translations[at] = anim_translate;
        walked_anim_rotations[at] = anim_rotate;
        walked_appends[at] = append_translate;
        walked_append_rotations[at] = append_rotate;
        if (!bones[at].follows) {
            out[at].world = bone.world;
            out[at].translation = anim_translate;
            out[at].rotation = anim_rotate;
            continue;
        }
        //   A bone this call writes no cell for keeps the local this frame gives it, which carries whatever another chain
        //   already turned it by: a trial answers about one chain and does not run the others.
        Mat4 local = bone.local;
        if (link_at < links.size())
            local = link_locals[link_at];
        else if (!keeps_its_append)
            local = mat4_from_trs(local_translation,
                                  quat_normalize(quat_mul(quat_mul(anim_rotate, bone.base_rotate), append_rotate)));
        const BoneIndex parent = bone_link(skeleton, bones[at].bone).parent;
        Mat4 above = Mat4{};
        bool above_is_walked = false;
        for (std::size_t back = 0; back < at; back++) {
            if (bones[back].bone != parent)
                continue;
            above = out[back].world;
            above_is_walked = true;
            break;
        }
        if (!above_is_walked && parent >= 0 && static_cast<std::size_t>(parent) < pose.size())
            above = pose[static_cast<std::size_t>(parent)].world;
        out[at].world = mat4_mul(above, local);
        out[at].translation = anim_translate;
        out[at].rotation = anim_rotate;
    }
    return out;
}

//   A chain this tool planned, solved the way the controller half solves it every frame: the links go back to the pose
//   their own keys stand for, the bones below them follow, and the solver the engine uses for such a chain turns them
//   towards the point this call named, with the pole the plan captures.
AChainTrial a_generated_chain_trial(const ModelAsset &asset, const ModelValue &held, const PlannedControllers &planned,
                                    const IkConstraint &constraint, const std::vector<ChainBone> &moved,
                                    const std::vector<BonePose> &pose, FrameIndex frame, const Vec3 &goal,
                                    const HangingWorld *hanging) {
    AChainTrial trial;
    std::vector<Mat4> link_locals;
    link_locals.reserve(constraint.links.size());
    std::vector<BoneIndex> links;
    links.reserve(constraint.links.size());
    for (const IkConstraintLink &link : constraint.links) {
        const std::size_t at = static_cast<std::size_t>(link.bone);
        if (at >= pose.size()) {
            trial.problem = "a link of this chain stands in no row of this frame's pose";
            return trial;
        }
        links.push_back(link.bone);
        link_locals.push_back(the_local_a_link_key_gives_it(pose[at]));
    }
    const std::vector<WalkedBone> start = the_pose_the_write_lands(asset.skeleton, moved, links, link_locals, pose);
    std::vector<IkBoneTransform> draft;
    draft.reserve(pose.size());
    for (const BonePose &bone : pose)
        draft.push_back(IkBoneTransform{a_position_of(bone.world), quat_from_mat4(bone.world)});
    for (std::size_t at = 0; at < moved.size(); at++)
        draft[static_cast<std::size_t>(moved[at].bone)] =
            IkBoneTransform{a_position_of(start[at].world), quat_from_mat4(start[at].world)};

    IkPole pole;
    if (constraint.has_pole()) {
        Vec3 position;
        if (controller_world_position(held.model_identity(), asset, held.motion(), planned, pose, frame,
                                      GestureOverride{}, constraint.pole_controller, &position, nullptr, hanging)) {
            pole.has = true;
            pole.position = position;
        }
    }
    IkConstraint one = constraint;
    one.goal_bone = -1;
    one.goal_bone_name.clear();
    one.goal_position = goal;
    IkSolveResult solved;
    if (!solve_internal_ik(asset.skeleton, one, draft, pole, IkTurn{}, solved)) {
        TextBuilder why;
        why.literal("the chain '").literal(constraint.name).literal("' cannot be solved");
        for (const IkSolveWarning &warning : solved.warnings)
            why.literal("; ").literal(warning.code).literal(": ").literal(warning.message);
        trial.problem = why.take();
        return trial;
    }
    trial.ok = true;
    trial.outcome = solved.outcome;
    trial.loops = solved.iterations_used;
    for (std::size_t k = 0; k < links.size(); k++) {
        IkTrialLink link;
        link.bone = links[k];
        link.world = mat4_from_trs(draft[static_cast<std::size_t>(link.bone)].position,
                                   draft[static_cast<std::size_t>(link.bone)].rotation);
        const BoneIndex parent = bone_link(asset.skeleton, link.bone).parent;
        const Mat4 above = parent >= 0 && static_cast<std::size_t>(parent) < draft.size()
                               ? mat4_from_trs(draft[static_cast<std::size_t>(parent)].position,
                                               draft[static_cast<std::size_t>(parent)].rotation)
                               : Mat4{};
        link.local = mat4_mul(mat4_inverse_rigid(above), link.world);
        link.limited = k < solved.links.size() ? solved.links[k].clamped : false;
        trial.links.push_back(link);
    }
    return trial;
}

//   The place one chain's goal lives: a bone's own key, or a controller's own track together with the space a value that
//   is not there yet is captured in. The chain is the one answer to which of the two it is.
IkValuePlace the_goals_place(const IkChain &chain) {
    IkValuePlace place;
    place.in_a_bone = chain.goal_home == IkGoalKind::kBone;
    place.name = chain.goal;
    place.capture_bone = chain.capture_bone;
    place.rest = chain.goal_rest;
    return place;
}

//   The two doors onto the same cell, refused when a call takes both or neither: the world point a caller computed and
//   the value the goal's own cell would carry are one question asked two ways.
std::string the_call_this_names(const Params &params) {
    const bool names_world = param_named(params, "goal_world");
    const bool names_cell = param_named(params, "translation");
    if (names_world && names_cell)
        return TextBuilder()
            .literal("ik_solve: refusing: --goal_world and --translation are the same point said two ways, so a call"
                     " names one of them and not both; nothing was done")
            .take();
    if (!names_world && !names_cell)
        return TextBuilder()
            .literal("ik_solve: refusing: a call has to name the point the chain should reach, either as --goal_world"
                     " (a world point) or as --translation (the value the chain's goal cell would carry); nothing was"
                     " done")
            .take();
    return std::string();
}

Answer solve_one_chain_towards_a_point(const Params &params, OperatorData data, const EditData &edit,
                                       const session::View &view, const session::EditStack &) {
    const std::string op = "ik_solve";
    Answer answer;
    std::size_t model = 0;
    std::string why;
    if (!model_a_call_names(edit, view, param_named(params, "model"), param_text(params, "model"), &model, &why)) {
        answer.refuse(TextBuilder().literal(op).literal(": refusing: ").literal(why).literal("; nothing was read"));
        return answer;
    }
    bind_assets(edit);
    const ModelAsset *asset = asset_of(edit, model);
    const ModelValue *held = edit.model_at(model);
    if (asset == nullptr || held == nullptr) {
        answer.refuse(TextBuilder().literal(op).literal(
            ": refusing: the model this call names names no file this session parsed, so there is no chain to solve;"
            " nothing was read"));
        return answer;
    }
    const long long frame_number = param_integer(params, "frame");
    if (const std::string outside = frame_refused(op, frame_number); !outside.empty()) {
        answer.refuse(outside);
        return answer;
    }
    const FrameIndex frame = static_cast<FrameIndex>(frame_number);
    const std::string token{param_text(params, "chain")};
    if (token.empty()) {
        answer.refuse(TextBuilder().literal(op).literal(
            ": refusing: no chain was named: --chain wants the name a reading lists, or that chain's constraint when"
            " two chains share one name; nothing was read"));
        return answer;
    }
    const ChainPlanLookup planned = chains_planned_for(*asset);
    if (planned.plan == nullptr) {
        answer.refuse(TextBuilder()
                          .literal(op)
                          .literal(": refusing: this model's own PMX IK cannot be read as a chain: ")
                          .literal(planned.problem)
                          .literal("; nothing was read"));
        return answer;
    }
    IkChainList chains;
    ik_chains_of(*planned.plan, chains);
    std::size_t which = 0;
    std::string error;
    if (!ik_resolve_chain(chains, token, which, error)) {
        answer.refuse(TextBuilder().literal(op).literal(": refusing: ").literal(error).literal("; nothing was read"));
        return answer;
    }
    const IkChain &chain = chains.chains[which];
    const IkConstraint *constraint = ik_constraint_named(*planned.plan, chain.constraint);
    const std::vector<BoneIndex> *covered = ik_covered_bones(*planned.plan, chain.constraint);
    if (constraint == nullptr || covered == nullptr || covered->empty()) {
        answer.refuse(
            TextBuilder().literal(op).literal(": refusing: the plan carries no bone this chain moves, so there"
                                              " is nothing a solve could move; nothing was read"));
        return answer;
    }

    const session::View document_view = session::write_candidate(view, GestureOverride{});
    const std::vector<ModelEvaluation> &before = derived_store().pose_at(edit, document_view, frame);
    if (model >= before.size()) {
        answer.refuse(TextBuilder().literal(op).literal(
            ": refusing: this frame's evaluation carries no row for the model this call names; nothing was read"));
        return answer;
    }
    const SkeletonEvaluator *machine = derived_store().rig_machine();
    HangingWorld hanging;
    const HangingWorld *binding = nullptr;
    if (machine != nullptr) {
        hanging = HangingWorld::of(before, *machine, model);
        binding = &hanging;
    }
    const IkValuePlace place = the_goals_place(chain);
    Vec3 goal_world;
    Vec3 goal_cell;
    if (param_named(params, "goal_world")) {
        goal_world = a_point_of(param_numbers(params, "goal_world"));
        std::string problem;
        if (!ik_value_landing_at(*asset, before[model], place, goal_world, &goal_cell, problem, binding)) {
            answer.refuse(
                TextBuilder().literal(op).literal(": refusing: ").literal(problem).literal("; nothing was read"));
            return answer;
        }
    } else {
        goal_cell = a_point_of(param_numbers(params, "translation"));
        std::string problem;
        if (!ik_value_world_of(*asset, before[model], place, goal_cell, &goal_world, problem, binding)) {
            answer.refuse(
                TextBuilder().literal(op).literal(": refusing: ").literal(problem).literal("; nothing was read"));
            return answer;
        }
    }

    AChainTrial trial;
    if (chain.from_the_model) {
        const BoneIndex ik_bone = asset->skeleton.find(chain.goal);
        if (ik_bone < 0) {
            answer.refuse(TextBuilder()
                              .literal(op)
                              .literal(": refusing: this model carries no bone '")
                              .literal(chain.goal)
                              .literal("' for the chain to pull to; nothing was read"));
            return answer;
        }
        IkTrialSolve solved = derived_store().trial_solve_chain(edit, document_view, frame, model, ik_bone, goal_world);
        trial.ok = solved.ok;
        trial.problem = std::move(solved.problem);
        trial.outcome = solved.outcome;
        trial.loops = solved.loops;
        trial.links = std::move(solved.links);
        links_in_the_order_of_the_plan(&trial.links, *constraint);
    } else {
        const std::vector<ChainBone> bones = in_the_order_a_write_lands_them(
            the_bones_a_chain_moves(*covered, before[model].bones, asset->skeleton), asset->skeleton);
        trial = a_generated_chain_trial(*asset, *held, planned_controllers_of(*asset), *constraint, bones,
                                        before[model].bones, frame, goal_world, binding);
    }
    if (!trial.ok) {
        answer.refuse(
            TextBuilder().literal(op).literal(": refusing: ").literal(trial.problem).literal("; nothing was read"));
        return answer;
    }

    //   The frame's pose again, because the machine that answered a trial is the one that holds it: both reads are the
    //   same cell, and what a trial leaves there is the frame it found.
    const std::vector<ModelEvaluation> &settled = derived_store().pose_at(edit, document_view, frame);
    const ModelEvaluation &pose = settled[model];
    const std::vector<ChainBone> moved = in_the_order_a_write_lands_them(
        the_bones_a_chain_moves(*covered, pose.bones, asset->skeleton), asset->skeleton);
    std::vector<BoneIndex> links;
    std::vector<Mat4> link_locals;
    links.reserve(trial.links.size());
    link_locals.reserve(trial.links.size());
    for (const IkTrialLink &link : trial.links) {
        links.push_back(link.bone);
        link_locals.push_back(link.local);
    }
    const std::vector<WalkedBone> landed =
        the_pose_the_write_lands(asset->skeleton, moved, links, link_locals, pose.bones);

    IkSolveReading reading;
    reading.model = model_identity_cell(edit, model);
    reading.model_name = asset->name;
    reading.frame = frame;
    reading.chain = chain.name;
    reading.constraint = chain.constraint;
    reading.goal = chain.goal;
    reading.goal_home = ik_goal_kind_name(chain.goal_home);
    reading.end_bone = chain.end_bone;
    reading.driven = ik_chain_driven_at(chain, held->motion(), frame);
    reading.outcome = ik_solve_outcome_name(trial.outcome);
    reading.loops = trial.loops;
    reading.goal_world = goal_world;
    reading.translation = goal_cell;

    const BoneIndex end = asset->skeleton.find(chain.end_bone);
    bool end_stands_in_the_walk = false;
    for (std::size_t at = 0; at < moved.size(); at++) {
        if (moved[at].bone != end)
            continue;
        reading.end_world_pos = a_position_of(landed[at].world);
        reading.end_world_rot = a_quaternion_with_w_not_negative(quat_from_mat4(landed[at].world));
        end_stands_in_the_walk = true;
        break;
    }
    if (!end_stands_in_the_walk) {
        answer.refuse(TextBuilder()
                          .literal(op)
                          .literal(": refusing: the end bone '")
                          .literal(chain.end_bone)
                          .literal("' of the chain '")
                          .literal(chain.constraint)
                          .literal("' stands outside every bone that chain moves, so no solve could be read off it;"
                                   " nothing was read"));
        return answer;
    }

    float chain_length = 0.0f;
    for (std::size_t k = 0; k < trial.links.size(); k++) {
        if (k != 0)
            chain_length += length(a_position_of(trial.links[k].world) - a_position_of(trial.links[k - 1].world));
    }
    if (!trial.links.empty())
        chain_length += length(reading.end_world_pos - a_position_of(trial.links.back().world));
    const Vec3 root = trial.links.empty() ? reading.end_world_pos : a_position_of(trial.links.front().world);
    reading.residual_cm = centimetres_of(length(reading.end_world_pos - goal_world));
    reading.beyond_reach_cm = centimetres_of(length(goal_world - root) - chain_length);

    for (std::size_t k = 0; k < trial.links.size(); k++) {
        const IkTrialLink &link = trial.links[k];
        const std::size_t at = static_cast<std::size_t>(link.bone);
        if (at >= pose.bones.size())
            continue;
        std::size_t walked = moved.size();
        for (std::size_t one = 0; one < moved.size(); one++) {
            if (moved[one].bone != link.bone)
                continue;
            walked = one;
            break;
        }
        if (walked == moved.size())
            continue;
        IkSolveBone bone;
        bone.bone = asset->skeleton.bones[at].name;
        bone.world_pos = a_position_of(landed[walked].world);
        bone.world_rot = a_quaternion_with_w_not_negative(quat_from_mat4(landed[walked].world));
        bone.translation = landed[walked].translation;
        bone.rotation = a_quaternion_with_w_not_negative(landed[walked].rotation);
        bone.limited = link.limited;
        reading.bones.push_back(std::move(bone));
    }

    float farthest = 0.0f;
    double travelled_total = 0.0;
    std::size_t travelled = 0;
    for (std::size_t at = 0; at < moved.size(); at++) {
        const std::size_t i = static_cast<std::size_t>(moved[at].bone);
        if (i >= pose.bones.size())
            continue;
        float travel = 0.0f;
        if (!a_bone_travelled(a_position_of(pose.bones[i].world), a_position_of(landed[at].world), &travel))
            continue;
        travelled += 1;
        travelled_total += static_cast<double>(travel);
        if (travel > farthest) {
            farthest = travel;
            reading.pose_farthest_bone = asset->skeleton.bones[i].name;
        }
    }
    reading.pose_farthest_cm = centimetres_of(farthest);
    reading.pose_mean_travel_cm =
        travelled == 0 ? 0.0 : centimetres_of(travelled_total / static_cast<double>(travelled));

    write_ik_solve_data(data, reading);
    return answer;
}

using IkSolveCall = decltype(&solve_one_chain_towards_a_point);

//   The face and the purity are read off the implementation, never written in a declaration: this reading writes none of
//   the three values and touches no cell of this layer's state.
static_assert(writes_of_implementation<IkSolveCall>.empty());
static_assert(!touches_state_of_implementation<IkSolveCall>);

}

void register_ik_solve() {
    Operator solve{"ik_solve", OperatorVisibility::Visible};
    solve.set_implementation(solve_one_chain_towards_a_point);
    solve.summary =
        "one chain solved towards a point the call names, without writing anything: the point arrives either as a world"
        " point (goal_world, in MMD units) or as the value the chain's goal cell would carry (translation), and both"
        " cells come back, the one the call gave echoed as it stood and the other one landed in this frame's space. The"
        " chain is solved whether or not this frame's switch turns it on - driven says whether it does - and its links"
        " start from the pose their own keys give them, which is where the engine's own solve starts them too. The solver"
        " is the one the engine runs for that chain: a chain the model derives is solved by the evaluation's own PMX IK on"
        " this frame's pose, and a chain this tool planned is solved the way the controller half solves it. Per link the"
        " answer carries the world it stands in and the cells a key on it would carry (translation, rotation - normalized,"
        " w never negative - and limited, say this link's own limit box moved the answer); those cells are walked into the"
        " pose a write of them lands, append transforms included, so the end bone's world position and orientation are the"
        " foot a sparse key leaves rather than the pose a solve leaves half applied. The rest of the answer: the solver's"
        " outcome, the rounds it took (loops), the residual in centimetres and beyond_reach_cm, how far past the chain's"
        " own length the point stands, signed - the two read apart, which is what tells a solve that missed from a chain"
        " that cannot reach. pose_farthest_cm, pose_mean_travel_cm and pose_farthest_bone say what the trial moved, over"
        " the bones the chain moves. No physics runs and no key is written:"
        " ik_solve(chain, frame, goal_world, translation, model)";
    solve.params = {
        OperatorParam{"chain", true,
                      "which chain this call is about: the name a reading lists, or that chain's constraint when two"
                      " chains share one name",
                      "", ParamType::Text},
        OperatorParam{"frame", true,
                      "the frame to solve on: the answer depends on every cell this frame reads, and an edit makes it"
                      " answer another pose",
                      "", ParamType::Integer},
        OperatorParam{"goal_world", false,
                      "the world point the chain should reach, x,y,z in MMD units; a call names this or translation and"
                      " not both",
                      "", ParamType::Numbers, 3},
        OperatorParam{"translation", false,
                      "the value the chain's goal cell would carry, x,y,z in MMD units, written the way motion_set_key"
                      " takes it; a call names this or goal_world and not both",
                      "", ParamType::Numbers, 3},
        OperatorParam{"model", false, kModelNamedHelp, "", ParamType::Text}};
    solve.rules_of_call = the_call_this_names;
    solve.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        IkSolveReading reading;
        reading.bones.push_back(IkSolveBone{});
        write_ik_solve_data(data, reading);
    };
    add_operator(solve);
}

}
}
