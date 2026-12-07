#include "eval/skeleton_evaluator.h"
#include "eval/material_morph.h"

#include "core/bone_hierarchy.h"
#include "core/env.h"
#include "core/physics_model_sources.h"
#include "core/text_builder.h"
#include "eval/append_source.h"
#include "eval/evaluation_cells.h"
#include "eval/ik_apply.h"
#include "eval/ik_chains.h"
#include "eval/skinning.h"
#include "physics/physics_inputs.h"
#include "physics/physics_text.h"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <limits>
#include <numeric>
#include <string>
#include <utility>

namespace mmdm {
namespace {

constexpr float kAngleEpsilon = 1.0e-6f;
constexpr float kAxisEpsilon = 1.0e-12f;

struct BoneState {
    Vec3 base_translate;
    Quat base_rotate;
    Vec3 anim_translate;
    Quat anim_rotate;
    Vec3 append_translate;
    Quat append_rotate;
    Quat ik_rotate;
    Vec3 prev_euler;
    Vec3 translate;
    Quat rotate;
    Mat4 local;
    Mat4 world;
    Mat4 fk_local;
    bool has_physics_world = false;
    Mat4 physics_world;
    Quat physics_rotate;
    bool physics_position = true;
    Mat4 physics_local;
};

struct IkChain {
    BoneIndex ik_bone = -1;
    BoneIndex effector = -1;
    const BoneIk *ik = nullptr;
    std::vector<BoneIndex> links;
    std::vector<std::size_t> link_limit;
    //   The bones this chain turns when it solves: the links and the effector, which is what a caller marks as written
    //   after the chain ran.
    std::vector<BoneIndex> turned;
};

Vec3 world_position(const Mat4 &m) { return Vec3{m.m[3], m.m[7], m.m[11]}; }

Vec4 vec4_from_quat(const Quat &q) { return Vec4{q.x, q.y, q.z, q.w}; }
Quat quat_from_vec4(const Vec4 &v) { return Quat{v.x, v.y, v.z, v.w}; }

float clampf(float v, float lo, float hi) { return std::fmax(lo, std::fmin(hi, v)); }

Vec3 world_axis_to_parent(const Mat4 &parent_world, const Vec3 &axis_world) {
    const Quat inv = quat_conjugate(quat_from_mat4(parent_world));
    return quat_rotate(inv, axis_world);
}

//   Declared before the runtime: a runtime reads the world of a bone another model's slot holds.
struct Slot;

struct Runtime {
    const ModelAsset &asset;
    const DeformSkeleton &skeleton;
    std::size_t model_index = 0;
    PoseChannel &pose;
    std::size_t bone_count = 0;

    std::vector<BoneIndex> parent;
    std::vector<BoneIndex> order;
    std::vector<char> is_ik_link;
    std::vector<char> is_ik_bone;
    std::vector<bool> after_physics;
    std::vector<IkChain> ik_chains;
    //   The chains a controller drives in this model: the constraints the controller half solves on every frame, and the
    //   controllers those constraints name. Both are a function of the skeleton alone, so they are planned once with the
    //   state and read on every frame after it.
    bool chains_planned = false;
    std::vector<IkConstraint> half_constraints;
    PlannedControllers half_controllers;
    std::vector<BoneState> state;
    //   这一趟 FK 算出来的那一份姿态，按姿态通道装它的那种形状（位置与四元数）留着：通道里的写回样本记着它
    //   是照着哪一份姿态算出来的，两者逐位相同就是"样本还是这一份姿态的"，否则物理骨按两者的刚性增量搬过来。
    struct ChannelPose {
        Vec3 position;
        Vec4 rotation;
    };
    std::vector<ChannelPose> fk_pose_of_this_pass;
    //   How many world matrices the pass that is running has written: a pass resets it when it starts, so the
    //   count belongs to that pass and the caller adds it to this model's row.
    long long world_writes = 0;
    //   每根骨相对它父骨的那个位移：随骨表来，不随一帧来，所以它不跟着 state 每帧清零。
    std::vector<Vec3> initial_translate;
    //   The bindings of this frame: the bones of this model that hang on a bone, one cell per bone, and the table the
    //   world above each of them stands in. A model runs after every model it hangs on, so the state this reads is this
    //   frame's and no other thread is writing it.
    const std::vector<BindingBone> *hanging = nullptr;
    const std::vector<int> *hanging_of_bone = nullptr;
    const std::vector<Slot> *slots = nullptr;
    //   The bones of this model in this frame's order: the array every world write of the frame walks.
    const std::vector<BoneIndex> *world_order = nullptr;
    //   Where each bone of this model stands in that order, and the bones this pass has already written: the two cells
    //   one rewrite of a world reads.
    std::vector<std::size_t> position_of_bone_;
    std::vector<char> moved_;
    std::vector<float> morph_weights;
    //   这一拍的材质颜色：形态权重算完之后每个材质那一格，与权重一起交给装配。
    std::vector<cpu_render::MaterialValues> material_values;
    SampledMotion sampled;
    MotionSampler &sampler;
    //   What this model said while its state was built, in the order it said it: one line per code, kept
    //   for this model alone. The evaluator merges these buffers in model order and keeps the first line
    //   under a code, so the smaller model index wins and a beat's sequence is a function of the scene, not
    //   of which worker finished first.
    std::vector<EvalWarning> warnings;
    //   Whether this state was built by the FK pass of this beat, and whether a candidate pose reached that
    //   pass: both are what the trip after the physics write-back asks before it keeps this state instead of
    //   computing the pose again.
    bool fk_pass_built_this_state = false;
    bool gesture_is_in_this_state = false;

    Runtime(std::size_t index, const ModelAsset &asset_in, PoseChannel &pose_in, MotionSampler &sampler_in)
        : asset(asset_in), skeleton(asset_in.skeleton), model_index(index), pose(pose_in), sampler(sampler_in) {
        build();
    }

    //   The bindings this state reads: this frame's chain and the table its models stand in.
    void hold_bindings(const BindingChain &at, const std::vector<Slot> &state_of_the_table) {
        hanging = &at.hanging_bones(model_index);
        hanging_of_bone = &at.hanging_of_bone(model_index);
        slots = &state_of_the_table;
        world_order = &at.world_order(model_index);
        position_of_bone_.assign(bone_count, 0);
        for (std::size_t at_ = 0; at_ < world_order->size(); at_++) {
            const BoneIndex bone = (*world_order)[at_];
            if (bone >= 0 && static_cast<std::size_t>(bone) < bone_count)
                position_of_bone_[static_cast<std::size_t>(bone)] = at_;
        }
        moved_.assign(bone_count, 0);
    }

    //   The bone this bone hangs on, or nullptr when it stands under its own parent.
    const BindingBone *external_of(std::size_t i) const {
        if (hanging_of_bone == nullptr || i >= hanging_of_bone->size())
            return nullptr;
        const int at = (*hanging_of_bone)[i];
        return at < 0 ? nullptr : &(*hanging)[static_cast<std::size_t>(at)];
    }

    Mat4 external_world(const BindingBone &hanging) const;

    //   The world above one bone: its own parent, or - for a bone that hangs on a bone of another model this frame - the
    //   bone it hangs on as that model's pass left it.
    Mat4 parent_world_of(std::size_t i) const {
        if (const BindingBone *at = external_of(i); at != nullptr)
            return external_world(*at);
        const BoneIndex p = parent[i];
        return p >= 0 ? state[static_cast<std::size_t>(p)].world : Mat4{};
    }

    void warn(const std::string &code, const std::string &message) {
        for (const EvalWarning &existing : warnings) {
            if (existing.code == code)
                return;
        }
        warnings.push_back(EvalWarning{code, message});
    }

    void build() {
        bone_count = skeleton.bones.size();
        state.assign(bone_count, BoneState{});
        initial_translate.assign(bone_count, Vec3{});
        parent.assign(bone_count, -1);
        is_ik_link.assign(bone_count, 0);
        is_ik_bone.assign(bone_count, 0);
        after_physics.assign(bone_count, false);

        for (std::size_t i = 0; i < bone_count; i++) {
            const BoneLink link = bone_link(skeleton, static_cast<BoneIndex>(i));
            if (link.closes_a_loop) {
                warn("eval.bone_hierarchy_loop",
                     TextBuilder()
                         .literal("bone '")
                         .literal(skeleton.bones[i].name)
                         .literal("' (index ")
                         .integer(static_cast<long long>(i))
                         .literal(") is part of a parent loop; it is evaluated as a root and its parent link is "
                                  "ignored")
                         .take());
                continue;
            }
            parent[i] = link.parent;
        }
        order.resize(bone_count);
        std::iota(order.begin(), order.end(), 0);
        std::stable_sort(order.begin(), order.end(), [this](BoneIndex a, BoneIndex b) {
            return skeleton.bones[static_cast<std::size_t>(a)].deform_layer <
                   skeleton.bones[static_cast<std::size_t>(b)].deform_layer;
        });

        for (std::size_t i = 0; i < bone_count; i++) {
            const Bone &bone = skeleton.bones[i];
            after_physics[i] = bone.deform_after_physics;
            initial_translate[i] = bone_rest_offset(skeleton, static_cast<BoneIndex>(i));
            if (bone.append.external) {
                warn("eval.append_external_parent_skipped",
                     TextBuilder()
                         .literal("bone '")
                         .literal(bone.name)
                         .literal("' appends an external parent (the PMX external-parent field); this build does not "
                                  "evaluate across models, so this bone's append weight is 0")
                         .take());
            }
        }

        for (std::size_t i = 0; i < bone_count; i++) {
            const Bone &bone = skeleton.bones[i];
            if (!bone.ik.enabled)
                continue;
            is_ik_bone[i] = 1;
            IkChain chain;
            chain.ik_bone = static_cast<BoneIndex>(i);
            chain.effector = bone.ik.target;
            chain.ik = &bone.ik;
            for (std::size_t k = 0; k < bone.ik.joint_limits.size(); k++) {
                const BoneIndex link = bone.ik.joint_limits[k].bone;
                if (link < 0 || static_cast<std::size_t>(link) >= bone_count)
                    continue;
                chain.links.push_back(link);
                chain.link_limit.push_back(k);
                is_ik_link[static_cast<std::size_t>(link)] = 1;
            }
            if (chain.effector < 0 || static_cast<std::size_t>(chain.effector) >= bone_count) {
                warn("eval.ik_target_missing", TextBuilder()
                                                   .literal("bone '")
                                                   .literal(bone.name)
                                                   .literal("' is an IK bone but its target bone index (")
                                                   .integer(bone.ik.target)
                                                   .literal(") is not in this model; the IK for this bone is skipped")
                                                   .take());
                continue;
            }
            ik_chains.push_back(chain);
        }

        for (IkChain &chain : ik_chains) {
            chain.turned = chain.links;
            if (std::find(chain.turned.begin(), chain.turned.end(), chain.effector) == chain.turned.end())
                chain.turned.push_back(chain.effector);
        }

        IkChainPlan plan;
        std::string problem;
        chains_planned = ik_plan_chains(skeleton, plan, problem);
        if (!chains_planned)
            return;
        half_constraints = plan.derived;
        half_constraints.insert(half_constraints.end(), plan.generated.constraints.begin(),
                                plan.generated.constraints.end());
        planned_controllers(plan, half_controllers);
    }

    void prepare_frame(FrameIndex frame, const GestureOverride &candidate, int model_identity) {
        sampler.hold_curves(candidate.curves_for(model_identity));
        sampler.sample(frame, sampled);
        morph_weights = sampled.morph_weights;
        //   形态的候选权重与骨那条同义：它压在采样的权重上、组形态传播之前，所以拖滑块看到的画面就是那一帧
        //   把同一个数写成键之后算出来的画面。候选属于一个模型，别的模型一个字节也不读它。
        if (candidate.belongs_to(model_identity)) {
            for (const GestureOverrideMorph &entry : candidate.morphs) {
                if (!entry.holds())
                    continue;
                for (std::size_t m = 0; m < asset.morphs.size(); m++) {
                    if (asset.morphs[m].name == entry.name) {
                        morph_weights[m] = entry.weight;
                        break;
                    }
                }
            }
        }
        for (std::size_t i = 0; i < bone_count; i++) {
            //   一拍从一格空状态起步：物理写回留下的那一份（has_physics_world 与它那几个矩阵）不能从上一
            //   拍带进来，否则这一拍会读上一拍的物理姿态。
            BoneState &st = state[i];
            st = BoneState{};
            st.base_translate = initial_translate[i];
            st.anim_translate = sampled.bones[i].has_keys ? sampled.bones[i].translate : Vec3{};
            st.anim_rotate = sampled.bones[i].has_keys ? sampled.bones[i].rotate : Quat{};
        }
        //   候选姿态读的是键空间的那份数字，与求值自己从动作里读出来的是同一格：它压在动作之后、付与与 IK
        //   之前，所以那根骨的子骨、付与与 IK 都从它重解。候选属于一个模型，别的模型一个字节也不读它。
        for (const GestureOverrideBone &entry : candidate.bones) {
            if (!candidate.belongs_to(model_identity) || !entry.holds() ||
                static_cast<std::size_t>(entry.bone) >= bone_count)
                continue;
            BoneState &st = state[static_cast<std::size_t>(entry.bone)];
            if (entry.has_translation)
                st.anim_translate = entry.translation;
            if (entry.has_rotation)
                st.anim_rotate = entry.rotation;
        }
        apply_morphs();
    }

    void apply_morphs() {
        for (std::size_t m = 0; m < asset.morphs.size(); m++) {
            const float weight = morph_weights[m];
            if (weight == 0.0f)
                continue;
            const Morph &morph = asset.morphs[m];
            if (morph.type == MorphType::Group) {
                for (const MorphGroupOffset &group : morph.groups) {
                    if (group.morph < 0 || static_cast<std::size_t>(group.morph) >= morph_weights.size())
                        continue;
                    morph_weights[static_cast<std::size_t>(group.morph)] += weight * group.weight;
                }
            } else if (morph.type == MorphType::Bone) {
                for (const MorphBoneOffset &offset : morph.bones) {
                    if (offset.bone < 0 || static_cast<std::size_t>(offset.bone) >= bone_count)
                        continue;
                    BoneState &st = state[static_cast<std::size_t>(offset.bone)];
                    st.base_translate = st.base_translate + offset.translation * weight;
                    const Quat target{offset.orientation.x, offset.orientation.y, offset.orientation.z,
                                      offset.orientation.w};
                    st.base_rotate = quat_slerp(quat_normalize(st.base_rotate), quat_normalize(target), weight);
                }
            }
        }
        //   材质形态读的是这一拍最终的权重（组形态已经传播完），于是它排在这一趟的最后：颜色的那几格是这一份
        //   姿态自己的一格，与骨骼偏移同一次算出来。
        material_values_of(asset, morph_weights, &material_values);
    }

    void recompute_local(std::size_t i) {
        BoneState &st = state[i];
        if (st.has_physics_world)
            return;
        //   A bone that hangs on a bone of another model is measured from that bone and not from its own parent, so its
        //   own rest offset is not part of this local: zero offset stands on the bone it hangs on.
        const Vec3 offset = external_of(i) == nullptr ? st.base_translate : st.base_translate - initial_translate[i];
        st.translate = offset + st.anim_translate + st.append_translate;
        Quat r = quat_mul(st.anim_rotate, st.base_rotate);
        r = quat_mul(st.ik_rotate, r);
        r = quat_mul(r, st.append_rotate);
        st.rotate = quat_normalize(r);
        st.local = mat4_from_trs(st.translate, st.rotate);
    }

    //   这一趟 FK 跑完了：它算出来的那一份姿态就是这一份的，与发布给姿态通道的是同一批数。
    void fk_pass_ended() {
        fk_pose_of_this_pass.resize(bone_count);
        for (std::size_t i = 0; i < bone_count; i++) {
            fk_pose_of_this_pass[i].position = world_position(state[i].world);
            fk_pose_of_this_pass[i].rotation = vec4_from_quat(quat_from_mat4(state[i].world));
        }
    }

    //   这一根骨的写回样本是不是照着这一份姿态算出来的：逐位相同就不搬——骨一步没动的那一格因此不换一次舍入。
    //   姿态真的变过时搬的是刚性增量，即样本的世界乘上"这一份姿态相对它那一份"的那一段。
    bool pose_travelled(std::size_t i, const BonePoseSample &sample, Mat4 *travel) const {
        if (i >= fk_pose_of_this_pass.size())
            return false;
        const ChannelPose &now = fk_pose_of_this_pass[i];
        if (the_same_pose(sample.belongs_to_position, sample.belongs_to_rotation, now.position, now.rotation))
            return false;
        const Mat4 was = mat4_from_trs(sample.belongs_to_position, quat_from_vec4(sample.belongs_to_rotation));
        const Mat4 is = mat4_from_trs(now.position, quat_from_vec4(now.rotation));
        *travel = mat4_mul(is, mat4_inverse_rigid(was));
        return true;
    }

    void write_world(std::size_t i) {
        const Mat4 parent_world = parent_world_of(i);
        BoneState &st = state[i];
        if (!st.has_physics_world) {
            st.world = mat4_mul(parent_world, st.local);
        } else {
            Mat4 travel;
            const bool travelled = pose_travelled(i, pose.bones[i], &travel);
            if (st.physics_position) {
                st.world = travelled ? mat4_mul(travel, st.physics_world) : st.physics_world;
            } else {
                const Quat rotation =
                    travelled ? quat_normalize(quat_mul(quat_from_mat4(travel), st.physics_rotate)) : st.physics_rotate;
                st.world = mat4_from_trs(world_position(mat4_mul(parent_world, st.physics_local)), rotation);
            }
        }
        world_writes++;
    }

    //   The bone of this model whose world one bone's world is built from, or -1 for a root and for a bone that hangs on
    //   another model's bone: that one's world comes from the model that answered before this one.
    BoneIndex provider_of_bone(std::size_t i) const {
        const BindingBone *above = external_of(i);
        if (above == nullptr)
            return parent[i];
        return above->target_model == model_index ? above->target_bone : -1;
    }

    void forget_what_moved() { std::fill(moved_.begin(), moved_.end(), 0); }

    //   One bone's world and every world built on it, in this frame's order.
    void rewrite_from(std::size_t i) {
        moved_[i] = 1;
        for (std::size_t at = position_of_bone_[i]; at < world_order->size(); at++) {
            const BoneIndex bone = (*world_order)[at];
            const BoneIndex provider = provider_of_bone(static_cast<std::size_t>(bone));
            if (moved_[static_cast<std::size_t>(bone)] == 0 &&
                (provider < 0 || moved_[static_cast<std::size_t>(provider)] == 0))
                continue;
            write_world(static_cast<std::size_t>(bone));
            moved_[static_cast<std::size_t>(bone)] = 1;
        }
    }

    //   Every world of this model, in this frame's order and each written once.
    void write_the_worlds() {
        for (const BoneIndex bone : *world_order)
            write_world(static_cast<std::size_t>(bone));
    }

    //   One bone of this frame's order: the append it eats, its local, its world.
    void visit_a_bone(BoneIndex bone) {
        const std::size_t i = static_cast<std::size_t>(bone);
        if (has_append(i))
            apply_append(i);
        recompute_local(i);
        write_world(i);
    }

    void write_one_world(BoneIndex bone) { write_world(static_cast<std::size_t>(bone)); }

    //   The chain this bone's own IK answers, solved on the pose the walk above left: the bones it turned are answered to
    //   the caller so the bones standing on them are written again. Null when this bone answers no chain this frame.
    const std::vector<BoneIndex> *solve_the_ik_of(BoneIndex bone) {
        const std::size_t i = static_cast<std::size_t>(bone);
        if (is_ik_bone[i] == 0 || sampled.ik.enabled[i] == 0)
            return nullptr;
        const IkChain *chain = nullptr;
        for (const IkChain &candidate : ik_chains) {
            if (candidate.ik_bone == bone) {
                chain = &candidate;
                break;
            }
        }
        if (chain == nullptr)
            return nullptr;
        solve_one_chain(*chain, nullptr, nullptr);
        return &chain->turned;
    }

    //   The pass over this model's bones ended: the locals it produced are the ones the write-back captures, and the pose
    //   it produced is the one the write-back's samples belong to.
    void finish_the_fk_pass() {
        for (std::size_t i = 0; i < bone_count; i++)
            state[i].fk_local = state[i].local;
        fk_pass_ended();
    }

    //   The dirty roots: a bone the write-back wrote keeps that world, and the other arm starts where a bone deforms after
    //   the physics.
    void write_the_worlds_after_the_write_back(bool after_physics_half) {
        for (const BoneIndex bone : *world_order) {
            const std::size_t i = static_cast<std::size_t>(bone);
            if (state[i].has_physics_world) {
                if (after_physics_half)
                    continue;
                write_world(i);
                moved_[i] = 1;
                continue;
            }
            const BoneIndex provider = provider_of_bone(i);
            const bool moved = provider >= 0 && moved_[static_cast<std::size_t>(provider)] != 0;
            if (!moved && !(after_physics_half && after_physics[i]))
                continue;
            write_world(i);
            moved_[i] = 1;
        }
    }

    //   The bones that hang follow the bone they hang on, one walk of this frame's order; a bone the write-back wrote
    //   stops it.
    long long settle_hanging_bones() {
        world_writes = 0;
        forget_what_moved();
        for (const BoneIndex bone : *world_order) {
            const std::size_t i = static_cast<std::size_t>(bone);
            if (state[i].has_physics_world)
                continue;
            const BoneIndex provider = provider_of_bone(i);
            const bool stands =
                external_of(i) != nullptr || (provider >= 0 && moved_[static_cast<std::size_t>(provider)] != 0);
            if (!stands)
                continue;
            write_world(i);
            moved_[i] = 1;
        }
        return world_writes;
    }

    //   The same walk inside the pose a door hands out, which is where the controller half answers.
    bool settle_the_pose(const std::vector<ModelEvaluation> &published, std::vector<BonePose> &bones) {
        bool moved = false;
        std::vector<char> stands(bone_count, 0);
        for (const BoneIndex bone : *world_order) {
            const std::size_t i = static_cast<std::size_t>(bone);
            if (i >= bones.size() || state[i].has_physics_world)
                continue;
            const BindingBone *above = external_of(i);
            const BoneIndex provider = provider_of_bone(i);
            Mat4 parent_world;
            if (above != nullptr) {
                parent_world = a_world_in_the_pose(published, *above);
            } else if (provider >= 0 && stands[static_cast<std::size_t>(provider)] != 0) {
                parent_world = bones[static_cast<std::size_t>(provider)].world;
            } else {
                continue;
            }
            BonePose &pose = bones[i];
            const Mat4 world = mat4_mul(parent_world, pose.local);
            if (std::memcmp(&world, &pose.world, sizeof(Mat4)) != 0) {
                pose.world = world;
                moved = true;
            }
            stands[i] = 1;
        }
        return moved;
    }

    //   Whether this state still carries a physics pose: the write-back below only writes the bones its bodies
    //   drive, so a state that starts from one of those would keep the pose it carried instead of the animated one.
    bool carries_physics_pose() const {
        for (std::size_t i = 0; i < bone_count; i++) {
            if (state[i].has_physics_world)
                return true;
        }
        return false;
    }

    bool has_append(std::size_t i) const { return eats_append(skeleton, i); }

    void apply_append(std::size_t i) {
        const BoneAppend &ap = skeleton.bones[i].append;
        const std::size_t pi = static_cast<std::size_t>(ap.parent);
        const BoneState &ps = state[pi];
        AppendSourcePose source;
        source.anim_translate = ps.anim_translate;
        source.anim_rotate = ps.anim_rotate;
        source.base_translate = ps.base_translate;
        source.base_rotate = ps.base_rotate;
        source.initial_translate = initial_translate[pi];
        source.append_translate = ps.append_translate;
        source.append_rotate = ps.append_rotate;
        source.ik_rotate = ps.ik_rotate;
        source.parent_has_append = has_append(pi);
        source.parent_is_ik_link = is_ik_link[pi] != 0;
        BoneState &st = state[i];
        st.append_translate = append_translate_from(source, ap);
        st.append_rotate = append_rotate_from(source, ap);
    }

    long long evaluate_pass(bool after_physics_pass) {
        world_writes = 0;
        forget_what_moved();
        for (BoneIndex i : order) {
            if (after_physics_pass && !after_physics[static_cast<std::size_t>(i)])
                continue;
            recompute_local(static_cast<std::size_t>(i));
        }
        if (after_physics_pass)
            write_the_worlds_after_the_write_back(true);
        else
            write_the_worlds();
        forget_what_moved();
        for (BoneIndex i : order) {
            const std::size_t index = static_cast<std::size_t>(i);
            if (after_physics_pass && !after_physics[index])
                continue;
            if (has_append(index)) {
                apply_append(index);
                recompute_local(index);
                rewrite_from(index);
            }
            if (is_ik_bone[index])
                solve_ik_for(i);
        }
        if (!after_physics_pass) {
            for (std::size_t i = 0; i < bone_count; i++)
                state[i].fk_local = state[i].local;
        }
        return world_writes;
    }

    //   One link's step of a solve: whether this link's own limit box moved the answer it produced, which only a caller
    //   that reports the solve reads.
    bool solve_link(const IkChain &chain, std::size_t k, const Vec3 &goal) {
        const BoneIndex link = chain.links[k];
        const std::size_t li = static_cast<std::size_t>(link);
        if (link == chain.effector)
            return false;
        const Vec3 origin = world_position(state[li].world);
        const Vec3 effector = world_position(state[static_cast<std::size_t>(chain.effector)].world);
        const Vec3 v1 = effector - origin;
        const Vec3 v2 = goal - origin;
        if (length(v1) < kAxisEpsilon || length(v2) < kAxisEpsilon)
            return false;
        const Vec3 n1 = normalize(v1);
        const Vec3 n2 = normalize(v2);
        float angle = std::acos(clampf(dot(n1, n2), -1.0f, 1.0f));
        if (angle < kAngleEpsilon)
            return false;
        if (chain.ik->angle_limit > 0.0f)
            angle = std::fmin(angle, chain.ik->angle_limit);
        const Vec3 axis_world = cross(n1, n2);
        if (length(axis_world) < kAxisEpsilon)
            return false;

        const BoneIndex p = parent[li];
        const Mat4 parent_world = p >= 0 ? state[static_cast<std::size_t>(p)].world : Mat4{};
        const Vec3 axis_parent = world_axis_to_parent(parent_world, normalize(axis_world));
        const Quat delta = quat_from_axis_angle(axis_parent, angle);
        state[li].ik_rotate = quat_mul(delta, state[li].ik_rotate);
        recompute_local(li);
        rewrite_from(li);

        const IkJointLimit &limit = chain.ik->joint_limits[chain.link_limit[k]];
        if (!limit.has_angle_limit)
            return false;

        const Quat anim = quat_normalize(quat_mul(state[li].anim_rotate, state[li].base_rotate));
        const Quat rest = quat_normalize(quat_mul(anim, state[li].append_rotate));
        const Quat total = quat_normalize(quat_mul(state[li].ik_rotate, rest));
        Vec3 euler = euler_xyz_from_quat(total, state[li].prev_euler);
        bool limited = false;
        const auto mirror_into_box = [&limited](float value, float lower, float upper) {
            if (value < lower || value > upper) {
                limited = true;
                const float face = (value > upper) ? upper : lower;
                value = 2.0f * face - value;
            }
            return clampf(value, lower, upper);
        };
        euler.x = mirror_into_box(euler.x, limit.lower_limit.x, limit.upper_limit.x);
        euler.y = mirror_into_box(euler.y, limit.lower_limit.y, limit.upper_limit.y);
        euler.z = mirror_into_box(euler.z, limit.lower_limit.z, limit.upper_limit.z);
        state[li].prev_euler = euler;
        state[li].ik_rotate = quat_mul(quat_from_euler_xyz(euler), quat_conjugate(rest));
        recompute_local(li);
        rewrite_from(li);
        return limited;
    }

    //   The pose a chain stands on with its own IK off: the links keep nothing a solve put there and the world below them
    //   follows. It is where a solve starts and where a frame that does not solve that chain stands, so a trial and the
    //   frame itself begin from the same bones.
    void the_pose_a_chain_starts_from(const IkChain &chain) {
        for (BoneIndex link : chain.links) {
            const std::size_t li = static_cast<std::size_t>(link);
            state[li].ik_rotate = Quat{};
            state[li].prev_euler = Vec3{};
            recompute_local(li);
            rewrite_from(li);
        }
    }

    bool solve_one_chain(const IkChain &chain, const Vec3 *goal_override, IkTrialSolve *out) {
        if (chain.links.empty() || chain.ik == nullptr || chain.ik->iteration_count <= 0)
            return false;
        const std::size_t ki = static_cast<std::size_t>(chain.ik_bone);
        const Vec3 goal = goal_override != nullptr ? *goal_override : world_position(state[ki].world);
        the_pose_a_chain_starts_from(chain);
        const std::size_t effector_index = static_cast<std::size_t>(chain.effector);
        float best_distance = std::numeric_limits<float>::max();
        std::vector<Quat> best_rotation(chain.links.size());
        std::vector<char> limited;
        if (out != nullptr)
            limited.assign(chain.links.size(), 0);
        bool settled = false;
        int loops = 0;
        for (int iteration = 0; iteration < chain.ik->iteration_count; iteration++) {
            loops += 1;
            for (std::size_t k = 0; k < chain.links.size(); k++) {
                const bool limited_here = solve_link(chain, k, goal);
                if (out != nullptr && limited_here)
                    limited[k] = 1;
            }
            const float distance = length(goal - world_position(state[effector_index].world));
            if (distance < best_distance) {
                best_distance = distance;
                for (std::size_t k = 0; k < chain.links.size(); k++) {
                    best_rotation[k] = state[static_cast<std::size_t>(chain.links[k])].ik_rotate;
                }
            } else {
                settled = true;
                for (std::size_t k = 0; k < chain.links.size(); k++) {
                    const std::size_t li = static_cast<std::size_t>(chain.links[k]);
                    state[li].ik_rotate = best_rotation[k];
                    recompute_local(li);
                    rewrite_from(li);
                }
                break;
            }
        }
        if (out == nullptr)
            return true;
        out->ok = true;
        out->loops = loops;
        out->links.clear();
        out->links.reserve(chain.links.size());
        float chain_length = 0.0f;
        for (std::size_t k = 0; k < chain.links.size(); k++) {
            const std::size_t li = static_cast<std::size_t>(chain.links[k]);
            IkTrialLink link;
            link.bone = chain.links[k];
            link.world = state[li].world;
            link.local = state[li].local;
            link.limited = limited[k] != 0;
            out->links.push_back(link);
            if (k != 0)
                chain_length += length(world_position(state[li].world) -
                                       world_position(state[static_cast<std::size_t>(chain.links[k - 1])].world));
        }
        chain_length += length(world_position(state[effector_index].world) -
                               world_position(state[static_cast<std::size_t>(chain.links.back())].world));
        const Vec3 root = world_position(state[static_cast<std::size_t>(chain.links.front())].world);
        out->outcome = ik_trial_outcome(length(goal - world_position(state[effector_index].world)), length(goal - root),
                                        chain_length, settled);
        return true;
    }

    void solve_ik_for(BoneIndex ik_bone) {
        const std::size_t ki = static_cast<std::size_t>(ik_bone);
        if (!sampled.ik.enabled[ki])
            return;
        const IkChain *chain = nullptr;
        for (const IkChain &candidate : ik_chains) {
            if (candidate.ik_bone == ik_bone) {
                chain = &candidate;
                break;
            }
        }
        if (chain == nullptr)
            return;
        solve_one_chain(*chain, nullptr, nullptr);
    }

    void publish_pose(FrameIndex frame) {
        PoseChannel &channel = pose;
        channel.bones.resize(bone_count);
        for (std::size_t i = 0; i < bone_count; i++) {
            BonePoseSample &sample = channel.bones[i];
            sample.position = world_position(state[i].world);
            sample.rotation = vec4_from_quat(quat_from_mat4(state[i].world));
            //   刚体是按发布出去的这一份姿态摆上去的：物理随后写回的那一行属于它，而同一帧的姿态可以再算一遍
            //   （拖动与数值输入），那时这一行就不再是这一份姿态的答案了（见 write_world）。
            sample.belongs_to_position = sample.position;
            sample.belongs_to_rotation = sample.rotation;
            sample.physics_driven = false; // 物理没跑时，上一帧的写回绝不延续到本帧。
        }
        channel.frame = frame;
    }

    long long apply_physics_pose() {
        world_writes = 0;
        const PoseChannel &channel = pose;
        if (!channel.aligned(bone_count))
            return world_writes;
        bool any = false;
        for (std::size_t i = 0; i < bone_count; i++) {
            const BonePoseSample &sample = channel.bones[i];
            if (!sample.physics_driven)
                continue;
            any = true;
            BoneState &st = state[i];
            st.has_physics_world = true;
            st.physics_position = sample.physics_position;
            //   The write-back captures the local the FK pass produced, not the one it recomputes itself: the
            //   trip that runs only after the write-back has to capture the same local, or the two arms of the
            //   witness would read different worlds.
            st.physics_local = st.fk_local;
            st.physics_rotate = quat_normalize(quat_from_vec4(sample.rotation));
            if (sample.physics_position) {
                st.physics_world = mat4_from_trs(sample.position, st.physics_rotate);
            }
        }
        if (!any)
            return world_writes;
        forget_what_moved();
        write_the_worlds_after_the_write_back(false);
        for (std::size_t i = 0; i < bone_count; i++) {
            if (!state[i].has_physics_world)
                continue;
            const BoneIndex p = parent[i];
            const Mat4 parent_world = p >= 0 ? state[static_cast<std::size_t>(p)].world : Mat4{};
            const Mat4 local = p >= 0 ? mat4_mul(mat4_inverse_rigid(parent_world), state[i].world) : state[i].world;
            state[i].local = local;
            state[i].translate = Vec3{local.m[3], local.m[7], local.m[11]};
            state[i].rotate = quat_from_mat4(local);
        }
        return world_writes;
    }

    //   交出去的这份姿态与上一份逐位相同吗：同一个循环里顺手判，不为它再走一遍、也不留第二份姿态。
    void collect(std::vector<BonePose> &out, bool *moved) const {
        out.resize(bone_count);
        for (std::size_t i = 0; i < bone_count; i++) {
            const BonePose before = moved != nullptr ? out[i] : BonePose{};
            BonePose &pose = out[i];
            pose.translate = state[i].translate;
            pose.rotate = state[i].rotate;
            pose.anim_translate = state[i].anim_translate;
            pose.anim_rotate = state[i].anim_rotate;
            pose.ik_rotate = state[i].ik_rotate;
            pose.base_translate = state[i].base_translate;
            pose.base_rotate = state[i].base_rotate;
            pose.append_translate = state[i].append_translate;
            pose.append_rotate = state[i].append_rotate;
            pose.local = state[i].local;
            pose.world = state[i].world;
            if (moved != nullptr && std::memcmp(&before, &pose, sizeof(BonePose)) != 0)
                *moved = true;
        }
    }
};

//   One model's slot: the runtime built for it, the model it was built on, and the pose row it writes into.
//   The identity is the same pointers and bone count the batch state used to ask about all models at once --
//   asked about this one.
struct Slot {
    std::unique_ptr<Runtime> runtime;
    const ModelAsset *asset = nullptr;
    const PoseChannel *pose = nullptr;
    std::size_t bone_count = 0;

    //   Whether this state is still the state of that model and that pose row: the asset is the one the bone table
    //   was built from, and the row is the one the pose is published into.
    bool holds(const EvaluationModelSource &source, const PoseChannel &channel) const {
        return runtime != nullptr && asset == source.asset && pose == &channel &&
               bone_count == source.asset->skeleton.bones.size();
    }
};

//   The world of one bone of the model a binding names, as that model's pass of this frame left it. A target this table
//   does not carry a state for stands nowhere, and a bone hanging on nowhere keeps the identity, not a broken matrix.
Mat4 Runtime::external_world(const BindingBone &hanging) const {
    if (slots == nullptr || hanging.target_model >= slots->size())
        return Mat4{};
    const Slot &slot = (*slots)[hanging.target_model];
    if (slot.runtime == nullptr)
        return Mat4{};
    const BoneIndex bone = hanging.target_bone;
    if (bone < 0 || static_cast<std::size_t>(bone) >= slot.runtime->state.size())
        return Mat4{};
    return slot.runtime->state[static_cast<std::size_t>(bone)].world;
}

//   材质颜色与形态权重同属这一拍，而形态那一半只在权重变过时才换：没有形态的模型权重永远是空的，它那一行于是
//   永远不换颜色。这里按字节比那一格本身，长度不同也算没填过（新的一行，或者上一次填的是另一个资产的颜色）。
bool the_same_material_values(const std::vector<cpu_render::MaterialValues> &kept,
                              const std::vector<cpu_render::MaterialValues> &values) {
    if (kept.size() != values.size())
        return false;
    return kept.empty() ||
           std::memcmp(kept.data(), values.data(), kept.size() * sizeof(cpu_render::MaterialValues)) == 0;
}

//   One model's pose, published into the row that model owns. The 'compare' half answers "is this the same
//   pose this model handed out before": it reads that row's previous bytes, so the two arms of the answer
//   stay in the row and no second copy of a pose exists.
void collect_one(std::size_t index, Slot &slot, const EvaluationModelSource &source, ModelEvaluation *out, bool compare,
                 bool everything_is_new, bool *moved) {
    Runtime &runtime = *slot.runtime;
    out->model_index = index;
    bool this_model_moved = everything_is_new;
    runtime.collect(out->bones, compare ? &this_model_moved : nullptr);
    if (!compare) {
        out->morph_weights = runtime.morph_weights;
        out->material_values = runtime.material_values;
    } else if (out->morph_weights != runtime.morph_weights ||
               !the_same_material_values(out->material_values, runtime.material_values)) {
        out->morph_weights = runtime.morph_weights;
        out->material_values = runtime.material_values;
        this_model_moved = true;
    }
    //   This model's skin belongs to the pose it was made from: a pose that moved (or a row that is being built
    //   from scratch) drops the bytes, a row that hands out the same pose again keeps them, because they are the
    //   skin a second reader of that pose gets back.
    if (this_model_moved || !compare) {
        out->skinned_positions.clear();
        out->skinned_normals.clear();
    }
    if (!compare)
        return;
    //   This model's own pose number: it moves when this model's pose moved, and only then.
    if (this_model_moved || out->pose_serial == 0)
        out->pose_serial += 1;
    if (moved != nullptr && this_model_moved)
        *moved = true;
}

//   One model's share of the FK pass: the frame is sampled into that model's state, the pass over its bones
//   runs, and the pose it produced lands in that model's row of the before-the-write-back half.
void fk_pass_of(Slot &slot, std::size_t index, const EvaluationModelSource &source, FrameIndex frame,
                const GestureOverride &gesture, ModelEvaluation *out, SkeletonEvaluator::ModelUsage &usage) {
    slot.runtime->prepare_frame(frame, gesture, source.model_identity);
    usage.world_matrix_updates += slot.runtime->evaluate_pass(false);
    usage.fk_passes++;
    slot.runtime->fk_pass_ended();
    slot.runtime->fk_pass_built_this_state = true;
    slot.runtime->gesture_is_in_this_state = gesture_reaches_fk_pass(gesture, source.model_identity);
    collect_one(index, slot, source, out, false, false, nullptr);
}

//   The batch a door that names no models runs on: every row of the caller's table, in model order.
SkeletonEvaluator::ModelBatch every_model_of(std::size_t count) {
    SkeletonEvaluator::ModelBatch batch(count);
    std::iota(batch.begin(), batch.end(), std::size_t{0});
    return batch;
}

bool this_beat_skins(SkeletonEvaluator::SkinTheModels skin, std::size_t named, std::size_t index) {
    if (skin == SkeletonEvaluator::SkinTheModels::EveryModel)
        return true;
    if (skin == SkeletonEvaluator::SkinTheModels::TheOneThisCallNames)
        return index == named;
    return false;
}

}

//   The state one evaluation leaves behind: one slot per model, each the runtime built for that model. The
//   trip after the physics write-back runs on it, so each slot records which model it belongs to.
struct SkeletonEvaluator::Resident {
    std::vector<Slot> slots;

    void clear() { slots.clear(); }

    void resize(std::size_t count) { slots.resize(count); }

    //   The slot of a model whose state is gone: the sampler it sampled through was replaced.
    void drop(std::size_t index) {
        if (index < slots.size())
            slots[index] = Slot{};
    }

    bool all_hold(const std::vector<EvaluationModelSource> &models, const PoseSet &poses) const {
        if (slots.size() != models.size() || poses.size() < models.size())
            return false;
        for (std::size_t i = 0; i < models.size(); i++) {
            if (!slots[i].holds(models[i], poses.at(i)))
                return false;
        }
        return true;
    }
};

SkeletonEvaluator::SkeletonEvaluator()
    : resident_(std::make_unique<Resident>()),
      workers_(std::make_unique<ModelWorkers>(model_threads_from_environment())) {}

SkeletonEvaluator::~SkeletonEvaluator() = default;

void SkeletonEvaluator::set_start_frame(FrameIndex frame) {
    start_frame_ = frame < 0 ? 0 : frame;
    start_frame_explicit_ = true;
}

FrameIndex SkeletonEvaluator::resolve_start_frame(FrameIndex frame) {
    if (start_frame_ == kStartFrameAuto || (!start_frame_explicit_ && frame < start_frame_)) {
        start_frame_ = frame;
    }
    return start_frame_;
}

void SkeletonEvaluator::add_warning(const std::string &code, const std::string &message) {
    for (const EvalWarning &existing : warnings_) {
        if (existing.code == code)
            return;
    }
    warnings_.push_back(EvalWarning{code, message});
}

MotionSampler &SkeletonEvaluator::sampler_for(std::size_t model_index, const EvaluationModelSource &source) {
    if (model_index >= samplers_.size())
        samplers_.resize(model_index + 1);
    std::unique_ptr<SamplerCache> &slot = samplers_[model_index];
    if (slot == nullptr || !slot->matches(source)) {
        //   The state that was left behind samples through that cache, and a new cache is a new sampler: THAT
        //   model's state is dropped with the sampler it points at (the other models keep theirs), and it is
        //   dropped before the cache it points at goes away.
        resident_->drop(model_index);
        slot = std::make_unique<SamplerCache>(source);
        usage_of(model_index).sampler_builds++;
    }
    return slot->sampler;
}

void SkeletonEvaluator::reserve_per_model_rows(std::size_t models) {
    if (samplers_.size() < models)
        samplers_.resize(models);
    if (skin_scratch_.size() < models)
        skin_scratch_.resize(models);
    if (kept_skin_.size() < models)
        kept_skin_.resize(models);
    if (model_usage_.size() < models)
        model_usage_.resize(models);
}

//   The models' warning lines merged into the evaluator's own list: the batch's order, one line per code. A
//   door that names every model in model order makes the smaller model index win, so a beat's sequence is a
//   function of the scene and not of which worker finished first.
void SkeletonEvaluator::merge_warnings(const ModelBatch &batch) {
    std::vector<Slot> &slots = resident_->slots;
    for (std::size_t at : batch) {
        if (at >= slots.size())
            continue;
        Slot &slot = slots[at];
        if (slot.runtime == nullptr)
            continue;
        for (const EvalWarning &warning : slot.runtime->warnings) {
            bool known = false;
            for (const EvalWarning &existing : warnings_) {
                if (existing.code == warning.code) {
                    known = true;
                    break;
                }
            }
            if (!known)
                warnings_.push_back(warning);
        }
        slot.runtime->warnings.clear();
    }
}

//   The state a trip runs on: one slot per model, each kept while it is still the state of THAT model and that
//   motion, and built only when that model's identity moved. Building one slot is the whole per-bone pass (the
//   parent chain with its loop walk, the draw order, the IK chains), so a beat that keeps a slot pays none of
//   that for it. A beat that keeps every slot wakes no worker at all.
void SkeletonEvaluator::keep_state(const std::vector<EvaluationModelSource> &models, PoseSet &poses,
                                   const ModelBatch &batch) {
    reserve_per_model_rows(models.size());
    poses.resize(models.size());
    resident_->resize(models.size());
    //   The sampler of every model of the batch is asked about serially: rebinding one drops THAT model's state,
    //   and that answer decides which slots the round below has to build. A model the batch does not name keeps
    //   the sampler it has: it is bound when the round that names it runs.
    for (std::size_t index : batch) {
        if (index < models.size())
            sampler_for(index, models[index]);
    }
    std::vector<std::size_t> rebuild;
    for (std::size_t index : batch) {
        if (index < resident_->slots.size() && !resident_->slots[index].holds(models[index], poses.at(index)))
            rebuild.push_back(index);
    }
    //   A state this batch keeps reads this frame's bindings as one it builds does.
    stamp_bindings(batch);
    workers_->run(rebuild.size(), [this, &models, &poses, &rebuild](std::size_t at) {
        const std::size_t index = rebuild[at];
        Slot &slot = resident_->slots[index];
        slot.runtime =
            std::make_unique<Runtime>(index, *models[index].asset, poses.at(index), samplers_[index]->sampler);
        slot.runtime->hold_bindings(bindings_, resident_->slots);
        slot.asset = models[index].asset;
        slot.pose = &poses.at(index);
        slot.bone_count = models[index].asset->skeleton.bones.size();
        usage_of(index).runtime_builds++;
    });
    merge_warnings(batch);
}

//   This frame's bindings, read once per door call. A plan that already is this table's and this frame's is kept, so the
//   passes of one frame read one answer and a state holding that plan keeps the pointers it was stamped with.
void SkeletonEvaluator::hold_the_plan(const std::vector<EvaluationModelSource> &models, FrameIndex frame) {
    if (!bindings_.holds(models, frame))
        bindings_.plan(models, frame);
}

void SkeletonEvaluator::stamp_bindings(const ModelBatch &batch) {
    for (const std::size_t index : batch) {
        if (index < resident_->slots.size() && resident_->slots[index].runtime != nullptr)
            resident_->slots[index].runtime->hold_bindings(bindings_, resident_->slots);
    }
}

//   The bones the batch names that hang on another model follow it inside the pose the controller half wrote: a bone
//   below one of them keeps its local and follows, and a bone the write-back wrote stands where the world put it.
bool SkeletonEvaluator::settle_hanging_in_the_pose(const ModelBatch &batch) {
    bool anything_moved = false;
    for (const std::size_t index : batch) {
        if (index >= resident_->slots.size() || index >= results_.size())
            continue;
        Slot &slot = resident_->slots[index];
        if (slot.runtime == nullptr)
            continue;
        if (!slot.runtime->settle_the_pose(results_, results_[index].bones))
            continue;
        anything_moved = true;
        note_pose_half_wrote(index);
    }
    return anything_moved;
}

//   One beat's frame per model, and the skin pass on the tail of the same round: the two halves that used to
//   be woken apart share one round here, so a beat that wants both pays for two rounds (the FK pass, and the
//   trip the physics write-back leaves behind) and never for one round per model. The round is run once per layer of
//   this frame's bindings, because a layer reads the world the layers before it wrote back.
void SkeletonEvaluator::run_physics_trip(const std::vector<EvaluationModelSource> &models, const PoseSet &poses,
                                         const ModelBatch &batch, FrameIndex frame, SkinTheModels which_models,
                                         std::size_t skin_model) {
    std::vector<Slot> &slots = resident_->slots;
    if (results_.size() != slots.size()) {
        results_.resize(slots.size());
        //   A row the table did not have before is nobody's pose: every row is marked, not just the ones this
        //   trip runs, so that a frame running its models in batches rebuilds each of them once.
        rows_to_rebuild_.assign(slots.size(), 1);
    }
    hold_the_plan(models, frame);
    stamp_bindings(batch);
    bindings_.rounds_of(batch, &rounds_);
    for (const ModelBatch &round : rounds_) {
        workers_->run(round.size(), [this, &slots, &round](std::size_t at) {
            const std::size_t index = round[at];
            if (index >= slots.size() || slots[index].runtime == nullptr)
                return;
            Slot &slot = slots[index];
            ModelUsage &usage = usage_of(index);
            long long wrote = slot.runtime->apply_physics_pose();
            wrote += slot.runtime->evaluate_pass(true);
            usage.world_matrix_updates += wrote;
            usage.after_physics_world_matrix_updates += wrote;
        });
        //   The bones that hang follow the bone they hang on in one walk of this frame's bone order, and that walk is a
        //   round's own: a bone that hangs may be the bone another model of this same round hangs on.
        for (const std::size_t index : round) {
            if (index >= slots.size() || slots[index].runtime == nullptr)
                continue;
            const long long wrote = slots[index].runtime->settle_hanging_bones();
            usage_of(index).world_matrix_updates += wrote;
            usage_of(index).after_physics_world_matrix_updates += wrote;
        }
        //   What each model hands over, and its skin, read once every world of the round stands.
        workers_->run(round.size(), [this, &models, &poses, &slots, &round, which_models, skin_model](std::size_t at) {
            const std::size_t index = round[at];
            if (index >= slots.size() || slots[index].runtime == nullptr)
                return;
            const bool everything_is_new = rows_to_rebuild_[index] != 0;
            rows_to_rebuild_[index] = 0;
            collect_one(index, slots[index], models[index], &results_[index], true, everything_is_new, nullptr);
            if (this_beat_skins(which_models, skin_model, index))
                skin(models, poses, index);
        });
        merge_warnings(round);
    }
}

void SkeletonEvaluator::run_fk_pass(const std::vector<EvaluationModelSource> &models, PoseSet &poses, FrameIndex frame,
                                    const GestureOverride &candidate, const ModelBatch &batch) {
    bool capture_bind = bind_origins_.size() != models.size();
    if (!capture_bind) {
        for (std::size_t i = 0; i < models.size() && !capture_bind; i++) {
            if (bind_origins_[i].size() != models[i].asset->skeleton.bones.size())
                capture_bind = true;
        }
    }
    if (capture_bind) {
        bind_origins_.assign(models.size(), {});
        bind_worlds_.assign(models.size(), {});
        for (std::size_t i = 0; i < models.size(); i++) {
            bind_origins_[i].reserve(models[i].asset->skeleton.bones.size());
            for (const Bone &bone : models[i].asset->skeleton.bones)
                bind_origins_[i].push_back(bone.origin);
            bind_worlds_[i] = bind_world_matrices(bind_origins_[i]);
        }
    }

    //   One round per layer of this frame's bindings: a model that hangs on another reads that one's world, and inside a
    //   layer the models are independent again, so the work is still one round. A table that hangs nothing is one layer.
    hold_the_plan(models, frame);
    bindings_.rounds_of(batch, &rounds_);
    const bool across_models = bindings_.hangs_across_models();
    for (const ModelBatch &round : rounds_) {
        keep_state(models, poses, round);
        if (across_models)
            continue;
        run_fk_round(models, frame, candidate, round);
        publish_poses(round, frame);
    }
    if (across_models) {
        run_fk_pass_in_the_order(models, frame, candidate, batch);
        publish_poses(batch, frame);
    }
    resolve_start_frame(frame);
}

void SkeletonEvaluator::run_fk_pass_in_the_order(const std::vector<EvaluationModelSource> &models, FrameIndex frame,
                                                 const GestureOverride &candidate, const ModelBatch &batch) {
    std::vector<Slot> &slots = resident_->slots;
    before_write_back_.resize(slots.size());
    const auto stands_in_the_batch = [&batch, &slots](std::size_t model) {
        return model < slots.size() && slots[model].runtime != nullptr &&
               std::find(batch.begin(), batch.end(), model) != batch.end();
    };
    //   The frame sampled into each model, and that model's own locals: one job per model, because neither reads a world.
    workers_->run(batch.size(), [this, &models, &slots, &batch, frame, &candidate](std::size_t at) {
        const std::size_t index = batch[at];
        if (index >= slots.size() || slots[index].runtime == nullptr)
            return;
        slots[index].runtime->prepare_frame(frame, candidate, models[index].model_identity);
        slots[index].runtime->world_writes = 0;
    });
    //   The worlds of the batch in this frame's bone order: the append a bone eats, its local, its world.
    for (const BindingChain::BonePlace &place : bindings_.order()) {
        if (!stands_in_the_batch(place.model))
            continue;
        slots[place.model].runtime->visit_a_bone(place.bone);
    }
    //   The chains, in the same order, and the bones that stand on what they turned are marked for the walk below.
    std::vector<char> moved(bindings_.order().size(), 0);
    for (const BindingChain::BonePlace &place : bindings_.order()) {
        if (!stands_in_the_batch(place.model))
            continue;
        const std::vector<BoneIndex> *turned = slots[place.model].runtime->solve_the_ik_of(place.bone);
        if (turned == nullptr)
            continue;
        for (const BoneIndex bone : *turned) {
            const std::size_t at = bindings_.position_of(place.model, bone);
            if (at < moved.size())
                moved[at] = 1;
        }
    }
    for (std::size_t at = 0; at < bindings_.order().size(); at++) {
        const BindingChain::BonePlace &place = bindings_.order()[at];
        if (!stands_in_the_batch(place.model) || moved[at] != 0)
            continue;
        const BindingChain::BonePlace above = bindings_.provider_of(place.model, place.bone);
        if (above.bone < 0)
            continue;
        const std::size_t provider = bindings_.position_of(above.model, above.bone);
        if (provider >= moved.size() || moved[provider] == 0)
            continue;
        slots[place.model].runtime->write_one_world(place.bone);
        moved[at] = 1;
    }
    //   What each model hands over: the pose this walk produced, and what it cost.
    workers_->run(batch.size(), [this, &models, &slots, &batch, &candidate](std::size_t at) {
        const std::size_t index = batch[at];
        if (index >= slots.size() || slots[index].runtime == nullptr)
            return;
        Slot &slot = slots[index];
        slot.runtime->finish_the_fk_pass();
        slot.runtime->fk_pass_built_this_state = true;
        slot.runtime->gesture_is_in_this_state = gesture_reaches_fk_pass(candidate, models[index].model_identity);
        ModelUsage &usage = usage_of(index);
        usage.fk_passes++;
        usage.world_matrix_updates += slot.runtime->world_writes;
        slot.runtime->world_writes = 0;
        collect_one(index, slot, models[index], &before_write_back_[index], false, false, nullptr);
    });
    merge_warnings(batch);
}

void SkeletonEvaluator::run_fk_round(const std::vector<EvaluationModelSource> &models, FrameIndex frame,
                                     const GestureOverride &candidate, const ModelBatch &batch) {
    std::vector<Slot> &slots = resident_->slots;
    before_write_back_.resize(slots.size());
    workers_->run(batch.size(), [this, &models, &slots, &batch, frame, &candidate](std::size_t at) {
        const std::size_t index = batch[at];
        if (index >= slots.size())
            return;
        fk_pass_of(slots[index], index, models[index], frame, candidate, &before_write_back_[index], usage_of(index));
    });
}

void SkeletonEvaluator::publish_poses(const ModelBatch &batch, FrameIndex frame) {
    std::vector<Slot> &slots = resident_->slots;
    for (std::size_t index : batch) {
        if (index < slots.size() && slots[index].runtime != nullptr)
            slots[index].runtime->publish_pose(frame);
    }
}

void SkeletonEvaluator::evaluate(const std::vector<EvaluationModelSource> &models, PoseSet &poses, FrameIndex frame,
                                 const GestureOverride &candidate, SkinTheModels which_models, std::size_t skin_model) {
    const ModelBatch every_model = every_model_of(models.size());
    run_fk_pass(models, poses, frame, candidate, every_model);
    run_physics_trip(models, poses, every_model, frame, which_models, skin_model);
    solve_controller_half(models, poses, frame, candidate);
}

//   Evaluation done, skinning not yet: the chains this model's plan names are solved on this frame's pose, and the rows
//   that wrote go into the pose table's channel, which is the pose the world places its bodies on and writes back into.
//   A chain the skeleton derives carries no controller constraint, so it has nothing to solve here: the FK pass has
//   already solved it.
void SkeletonEvaluator::solve_controller_half(const std::vector<EvaluationModelSource> &models, PoseSet &poses,
                                              FrameIndex frame, const GestureOverride &candidate) {
    solve_controller_half(models, poses, frame, candidate, every_model_of(models.size()));
}

IkTrialSolve SkeletonEvaluator::trial_solve_chain(std::size_t model_index, BoneIndex ik_bone, const Vec3 &goal) {
    IkTrialSolve out;
    if (model_index >= resident_->slots.size() || resident_->slots[model_index].runtime == nullptr) {
        out.problem = "this evaluator holds no pose of that model";
        return out;
    }
    Runtime &runtime = *resident_->slots[model_index].runtime;
    if (ik_bone < 0 || static_cast<std::size_t>(ik_bone) >= runtime.state.size()) {
        out.problem = "that model carries no such bone";
        return out;
    }
    std::size_t at = runtime.ik_chains.size();
    for (std::size_t candidate = 0; candidate < runtime.ik_chains.size(); candidate++) {
        if (runtime.ik_chains[candidate].ik_bone == ik_bone) {
            at = candidate;
            break;
        }
    }
    if (at == runtime.ik_chains.size()) {
        out.problem = "this model's own PMX IK carries no chain on that bone";
        return out;
    }
    const auto &chain = runtime.ik_chains[at];
    const bool was_on = runtime.sampled.ik.enabled[static_cast<std::size_t>(ik_bone)] != 0;
    if (!runtime.solve_one_chain(chain, &goal, &out))
        out.problem = "that chain has no link or no iteration to solve with";
    //   The chain goes back the way this frame left it: the frame's own solve run again answers the same bytes, and a chain
    //   this frame does not solve is put back on the pose its own keys give it.
    if (was_on)
        runtime.solve_ik_for(ik_bone);
    else
        runtime.the_pose_a_chain_starts_from(chain);
    return out;
}

void SkeletonEvaluator::solve_controller_half(const std::vector<EvaluationModelSource> &models, PoseSet &poses,
                                              FrameIndex frame, const GestureOverride &candidate,
                                              const ModelBatch &batch) {
    ik_half_runs_ += 1;
    ik_half_rows_.resize(models.size());
    std::vector<Slot> &slots = resident_->slots;
    hold_the_plan(models, frame);
    stamp_bindings(batch);
    bindings_.rounds_of(batch, &rounds_);
    bool pose_moved = false;
    for (std::size_t at = 0; at < rounds_.size(); at++) {
        for (std::size_t index : rounds_[at]) {
            if (index >= slots.size() || index >= models.size())
                continue;
            //   A model this frame solves nothing for contributes nothing to the fold: the row it carried last time
            //   goes first, so a chain that stopped being solved does not answer for the ones still running.
            ik_half_rows_[index] = IkApplyReadings{};
            Slot &slot = slots[index];
            if (slot.runtime == nullptr || !slot.runtime->chains_planned || slot.runtime->half_constraints.empty())
                continue;
            const ModelAsset *asset = models[index].asset;
            const MotionValue *motion = models[index].motion;
            if (asset == nullptr || motion == nullptr || index >= results_.size())
                continue;
            //   A controller that hangs on a bone of another model stands there while this half solves: the chain it names
            //   pulls to that model's bone, and the layer it hangs on answered before this one runs.
            const HangingWorld hanging{&results_, &bindings_, index};
            IkApplyReadings one = apply_controller_ik(slot.runtime->half_constraints, models[index].model_identity,
                                                      *asset, *motion, slot.runtime->half_controllers, frame, candidate,
                                                      results_[index], sampler_of_beat(index), &hanging);
            if (!one.ran)
                continue;
            if (one.solved != 0) {
                pose_moved = true;
                note_pose_half_wrote(index);
            }
            ik_half_rows_[index] = std::move(one);
        }
        //   Every layer after this one is placed on what this one answered, before its own half reads a chain goal there.
        for (std::size_t after = at + 1; after < rounds_.size(); after++) {
            if (settle_hanging_in_the_pose(rounds_[after]))
                pose_moved = true;
        }
    }
    //   The last round has no layer after it: its own hanging bones are placed on the worlds every round left.
    for (const ModelBatch &round : rounds_) {
        if (settle_hanging_in_the_pose(round))
            pose_moved = true;
    }
    IkApplyReadings folded;
    for (const IkApplyReadings &row : ik_half_rows_) {
        if (row.ran)
            fold_ik_readings(row, &folded);
    }
    ik_half_ = std::move(folded);
    //   The channel is what the world reads, so a half that moved one model of this batch makes every row of the
    //   frame read again: a batch that ran on its own then leaves the table a call over every model leaves.
    if (pose_moved)
        publish_pose_world_reads(models, poses);
}

//   Which models cannot hand their pose over from the state the last evaluation left: the caller's own reasons
//   are in the list it passes, and these are the trip's own -- a state this pass did not build, a state that
//   still carries a physics pose, a candidate pose this pass reads or read, and a write-back of this beat.
bool SkeletonEvaluator::fk_pass_has_to_run(std::size_t index, const PoseSet &poses,
                                           const std::vector<EvaluationModelSource> &models,
                                           const GestureOverride &candidate) const {
    const Slot &slot = resident_->slots[index];
    if (slot.runtime == nullptr)
        return true;
    const Runtime &runtime = *slot.runtime;
    if (!runtime.fk_pass_built_this_state || runtime.carries_physics_pose())
        return true;
    if (runtime.gesture_is_in_this_state || gesture_reaches_fk_pass(candidate, models[index].model_identity))
        return true;
    return index < poses.size() && a_bone_of_this_model_was_written_back(poses.at(index));
}

void SkeletonEvaluator::republish_after_physics(const std::vector<EvaluationModelSource> &models, PoseSet &poses,
                                                FrameIndex frame, const GestureOverride &candidate,
                                                const std::vector<char> &pose_moved, SkinTheModels which_models,
                                                std::size_t skin_model) {
    const ModelBatch every_model = every_model_of(models.size());
    hold_the_plan(models, frame);
    keep_state(models, poses, every_model);
    std::vector<Slot> &slots = resident_->slots;
    std::vector<std::size_t> recompute;
    for (std::size_t index = 0; index < slots.size(); index++) {
        const bool caller_says_so = index >= pose_moved.size() || pose_moved[index] != 0;
        if (caller_says_so || fk_pass_has_to_run(index, poses, models, candidate))
            recompute.push_back(index);
    }
    //   A frame whose bones stand on other models is walked in that one order here too: the models this call computes
    //   again are the ones a drag or a typed number moved, and their targets answer inside the same walk.
    if (bindings_.hangs_across_models()) {
        run_fk_pass_in_the_order(models, frame, candidate, recompute);
    } else {
        bindings_.rounds_of(recompute, &rounds_);
        for (const ModelBatch &round : rounds_)
            run_fk_round(models, frame, candidate, round);
    }
    run_physics_trip(models, poses, every_model, frame, which_models, skin_model);
}

//   同一帧的姿态又算了一遍，而世界读的是姿态通道：把这一趟显示的那一份写回去。刚体写回的那几行不改位置与
//   旋转（那是物理自己的答案），只把"属于哪一份姿态"换成这一趟 FK 的那一份 —— 下一趟的刚性增量才是"从世界被
//   摆过的那份姿态到现在"这一小段，而不是整段拖动。其余的行走这一趟显示的那一份（控制器那一半解完之后的）。
void SkeletonEvaluator::publish_pose_world_reads(const std::vector<EvaluationModelSource> &models, PoseSet &poses) {
    const auto same_position = [](const Vec3 &one, const Vec3 &other) {
        return one.x == other.x && one.y == other.y && one.z == other.z;
    };
    const auto same_rotation = [](const Vec4 &one, const Vec4 &other) {
        return one.x == other.x && one.y == other.y && one.z == other.z && one.w == other.w;
    };
    poses.resize(models.size());
    const std::size_t rows = results_.size() < models.size() ? results_.size() : models.size();
    for (std::size_t index = 0; index < rows; index++) {
        PoseChannel &channel = poses.at(index);
        const std::size_t bones = models[index].asset->skeleton.bones.size();
        if (!channel.aligned(bones) || results_[index].bones.size() != bones)
            continue;
        const std::vector<Runtime::ChannelPose> *belongs_to = nullptr;
        if (index < resident_->slots.size() && resident_->slots[index].runtime != nullptr &&
            resident_->slots[index].runtime->fk_pose_of_this_pass.size() == bones)
            belongs_to = &resident_->slots[index].runtime->fk_pose_of_this_pass;
        for (std::size_t bone = 0; bone < bones; bone++) {
            BonePoseSample &row = channel.bones[bone];
            if (belongs_to != nullptr) {
                const Runtime::ChannelPose &held = (*belongs_to)[bone];
                if (!same_position(row.belongs_to_position, held.position) ||
                    !same_rotation(row.belongs_to_rotation, held.rotation)) {
                    row.belongs_to_position = held.position;
                    row.belongs_to_rotation = held.rotation;
                }
            }
            if (row.physics_driven)
                continue;
            const Mat4 &shown = results_[index].bones[bone].world;
            const Vec3 position = world_position(shown);
            const Vec4 rotation = vec4_from_quat(quat_from_mat4(shown));
            if (same_position(row.position, position) && same_rotation(row.rotation, rotation))
                continue;
            row.position = position;
            row.rotation = rotation;
        }
    }
}

bool SkeletonEvaluator::republish_physics_pass(const std::vector<EvaluationModelSource> &models, PoseSet &poses,
                                               FrameIndex frame) {
    if (!resident_->all_hold(models, poses)) {
        add_warning("eval.physics_pass_without_state",
                    "the trip after the physics write-back has no state of this scene to run on (the last"
                    " evaluation was on another scene or on another set of models); nothing was republished");
        return false;
    }
    if (!samplers_hold(models)) {
        add_warning("eval.physics_pass_without_state",
                    "the motion this state was sampled from is not the motion of this scene any more (the"
                    " edit data moved); nothing was republished");
        return false;
    }
    run_physics_trip(models, poses, every_model_of(models.size()), frame);
    return true;
}

}
