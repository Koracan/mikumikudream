module;

#include "core/bone_hierarchy.h"
#include <algorithm>
#include <cmath>
#include <cstring>
#include <limits>
#include <numeric>
#include <string>
#include <cstdint>
#include <cstddef>
#include <vector>
#include "core/evaluation_model_sources.h"
#include <memory>
#include "core/gesture_override.h"
#include "core/pose_set.h"
#include <iterator>
#include <string_view>
#include <atomic>
#include <condition_variable>
#include <functional>
#include <mutex>
#include <thread>
#include "core/curve_eval.h"
#include "core/camera.h"
#include <utility>
#include "core/physics_stepper.h"

module mmdm.eval;

import mmdm.text;
import mmdm.cpu_render;
import mmdm.motion;

namespace mmdm {
namespace {

constexpr float kAngleEpsilon = 1.0e-6f;
constexpr float kAxisEpsilon = 1.0e-12f;

float clampf(float v, float lo, float hi) { return std::fmax(lo, std::fmin(hi, v)); }

Vec3 world_axis_to_parent(const Mat4 &parent_world, const Vec3 &axis_world) {
    const Quat inv = quat_conjugate(quat_from_mat4(parent_world));
    return quat_rotate(inv, axis_world);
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

}

Vec3 world_position(const Mat4 &m) { return Vec3{m.m[3], m.m[7], m.m[11]}; }

Vec4 vec4_from_quat(const Quat &q) { return Vec4{q.x, q.y, q.z, q.w}; }
Quat quat_from_vec4(const Vec4 &v) { return Quat{v.x, v.y, v.z, v.w}; }

Runtime::Runtime(std::size_t index, const ModelAsset &asset_in, PoseChannel &pose_in, MotionSampler &sampler_in)
    : asset(asset_in), skeleton(asset_in.skeleton), model_index(index), pose(pose_in), sampler(sampler_in) {
    build();
}

void Runtime::hold_bindings(const BindingChain &at, const std::vector<Slot> &state_of_the_table) {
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

const BindingBone *Runtime::external_of(std::size_t i) const {
    if (hanging_of_bone == nullptr || i >= hanging_of_bone->size())
        return nullptr;
    const int at = (*hanging_of_bone)[i];
    return at < 0 ? nullptr : &(*hanging)[static_cast<std::size_t>(at)];
}

Mat4 Runtime::parent_world_of(std::size_t i) const {
    if (const BindingBone *at = external_of(i); at != nullptr)
        return external_world(*at);
    const BoneIndex p = parent[i];
    return p >= 0 ? state[static_cast<std::size_t>(p)].world : Mat4{};
}

void Runtime::warn(const std::string &code, const std::string &message) {
    for (const EvalWarning &existing : warnings) {
        if (existing.code == code)
            return;
    }
    warnings.push_back(EvalWarning{code, message});
}

void Runtime::build() {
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

void Runtime::prepare_frame(FrameIndex frame, const GestureOverride &candidate, int model_identity) {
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

void Runtime::apply_morphs() {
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

void Runtime::recompute_local(std::size_t i) {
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

void Runtime::fk_pass_ended() {
    fk_pose_of_this_pass.resize(bone_count);
    for (std::size_t i = 0; i < bone_count; i++) {
        fk_pose_of_this_pass[i].position = world_position(state[i].world);
        fk_pose_of_this_pass[i].rotation = vec4_from_quat(quat_from_mat4(state[i].world));
    }
}

bool Runtime::pose_travelled(std::size_t i, const BonePoseSample &sample, Mat4 *travel) const {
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

void Runtime::write_world(std::size_t i) {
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

BoneIndex Runtime::provider_of_bone(std::size_t i) const {
    const BindingBone *above = external_of(i);
    if (above == nullptr)
        return parent[i];
    return above->target_model == model_index ? above->target_bone : -1;
}

void Runtime::forget_what_moved() { std::fill(moved_.begin(), moved_.end(), 0); }

void Runtime::rewrite_from(std::size_t i) {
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

void Runtime::write_the_worlds() {
    for (const BoneIndex bone : *world_order)
        write_world(static_cast<std::size_t>(bone));
}

void Runtime::visit_a_bone(BoneIndex bone) {
    const std::size_t i = static_cast<std::size_t>(bone);
    if (has_append(i))
        apply_append(i);
    recompute_local(i);
    write_world(i);
}

void Runtime::write_one_world(BoneIndex bone) { write_world(static_cast<std::size_t>(bone)); }

const std::vector<BoneIndex> *Runtime::solve_the_ik_of(BoneIndex bone) {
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

void Runtime::finish_the_fk_pass() {
    for (std::size_t i = 0; i < bone_count; i++)
        state[i].fk_local = state[i].local;
    fk_pass_ended();
}

void Runtime::write_the_worlds_after_the_write_back(bool after_physics_half) {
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

long long Runtime::settle_hanging_bones() {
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

bool Runtime::settle_the_pose(const std::vector<ModelEvaluation> &published, std::vector<BonePose> &bones) {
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

bool Runtime::carries_physics_pose() const {
    for (std::size_t i = 0; i < bone_count; i++) {
        if (state[i].has_physics_world)
            return true;
    }
    return false;
}

bool Runtime::has_append(std::size_t i) const { return eats_append(skeleton, i); }

void Runtime::apply_append(std::size_t i) {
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

long long Runtime::evaluate_pass(bool after_physics_pass) {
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

bool Runtime::solve_link(const IkChain &chain, std::size_t k, const Vec3 &goal) {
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

void Runtime::the_pose_a_chain_starts_from(const IkChain &chain) {
    for (BoneIndex link : chain.links) {
        const std::size_t li = static_cast<std::size_t>(link);
        state[li].ik_rotate = Quat{};
        state[li].prev_euler = Vec3{};
        recompute_local(li);
        rewrite_from(li);
    }
}

bool Runtime::solve_one_chain(const IkChain &chain, const Vec3 *goal_override, IkTrialSolve *out) {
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

void Runtime::solve_ik_for(BoneIndex ik_bone) {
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

void Runtime::publish_pose(FrameIndex frame) {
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

long long Runtime::apply_physics_pose() {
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

void Runtime::collect(std::vector<BonePose> &out, bool *moved) const {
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

}
