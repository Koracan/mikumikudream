#include "eval/skeleton_evaluator.h"

#include "core/env.h"
#include "core/instance_transform.h"
#include "eval/append_source.h"
#include "eval/skinning.h"
#include "physics/physics_inputs.h"
#include "physics/physics_text.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <limits>
#include <numeric>
#include <string>

namespace mmdm {
namespace {

constexpr float kAngleEpsilon = 1.0e-6f;
constexpr float kAxisEpsilon = 1.0e-12f;

constexpr const char *kSlotsFromTheBatchEnv = "MMDM_MODEL_SLOTS_FROM_THE_BATCH";

bool the_slots_are_dropped_as_a_batch() {
    const char *text = mmdm::environment(kSlotsFromTheBatchEnv);
    return text != nullptr && std::strcmp(text, "1") == 0;
}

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
};

Vec3 world_position(const Mat4 &m) { return Vec3{m.m[3], m.m[7], m.m[11]}; }

Mat4 mat4_from_instance_transform(const InstanceTransform &transform) {
    const InstanceTransformBasis basis = instance_transform_basis(transform);
    Mat4 m;
    m.m[0] = basis.rotation[0];
    m.m[1] = basis.rotation[1];
    m.m[2] = basis.rotation[2];
    m.m[3] = basis.translation.x;
    m.m[4] = basis.rotation[3];
    m.m[5] = basis.rotation[4];
    m.m[6] = basis.rotation[5];
    m.m[7] = basis.translation.y;
    m.m[8] = basis.rotation[6];
    m.m[9] = basis.rotation[7];
    m.m[10] = basis.rotation[8];
    m.m[11] = basis.translation.z;
    return m;
}

Vec4 vec4_from_quat(const Quat &q) { return Vec4{q.x, q.y, q.z, q.w}; }
Quat quat_from_vec4(const Vec4 &v) { return Quat{v.x, v.y, v.z, v.w}; }

float clampf(float v, float lo, float hi) { return std::fmax(lo, std::fmin(hi, v)); }

Vec3 world_axis_to_parent(const Mat4 &parent_world, const Vec3 &axis_world) {
    const Quat inv = quat_conjugate(quat_from_mat4(parent_world));
    return quat_rotate(inv, axis_world);
}

struct Runtime {
    ModelInstance &model;
    const DeformSkeleton &skeleton;
    std::size_t model_index = 0;
    std::size_t bone_count = 0;

    std::vector<BoneIndex> parent;
    std::vector<std::vector<BoneIndex>> children;
    std::vector<BoneIndex> order;
    std::vector<char> is_ik_link;
    std::vector<char> is_ik_bone;
    std::vector<bool> after_physics;
    std::vector<IkChain> ik_chains;
    std::vector<BoneState> state;
    //   每根骨相对它父骨的那个位移：随骨表来，不随一帧来，所以它不跟着 state 每帧清零。
    std::vector<Vec3> initial_translate;
    std::vector<float> morph_weights;
    SampledMotion sampled;
    MotionSampler &sampler;
    std::vector<EvalWarning> *warnings = nullptr;

    Runtime(std::size_t index, ModelInstance &instance, MotionSampler &sampler_in,
            std::vector<EvalWarning> *warning_sink)
        : model(instance), skeleton(instance.skeleton()), model_index(index), sampler(sampler_in),
          warnings(warning_sink) {
        build();
    }

    void warn(const std::string &code, const std::string &message) {
        for (const EvalWarning &existing : *warnings) {
            if (existing.code == code)
                return;
        }
        warnings->push_back(EvalWarning{code, message});
    }

    void build() {
        bone_count = skeleton.bones.size();
        state.assign(bone_count, BoneState{});
        initial_translate.assign(bone_count, Vec3{});
        parent.assign(bone_count, -1);
        children.assign(bone_count, {});
        is_ik_link.assign(bone_count, 0);
        is_ik_bone.assign(bone_count, 0);
        after_physics.assign(bone_count, false);

        for (std::size_t i = 0; i < bone_count; i++) {
            const Bone &bone = skeleton.bones[i];
            const BoneIndex p = bone.parent;
            if (p < 0 || static_cast<std::size_t>(p) >= bone_count)
                continue;
            bool loop = false;
            BoneIndex walk = p;
            for (std::size_t step = 0; step <= bone_count; step++) {
                if (walk == static_cast<BoneIndex>(i)) {
                    loop = true;
                    break;
                }
                const BoneIndex next = skeleton.bones[static_cast<std::size_t>(walk)].parent;
                if (next < 0 || static_cast<std::size_t>(next) >= bone_count || next == walk)
                    break;
                walk = next;
            }
            if (loop) {
                warn("eval.bone_hierarchy_loop",
                     "bone '" + bone.name + "' (index " + std::to_string(i) +
                         ") is part of a parent loop; it is evaluated as a root and its parent link is ignored");
                continue;
            }
            parent[i] = p;
        }
        for (std::size_t i = 0; i < bone_count; i++) {
            if (parent[i] >= 0)
                children[static_cast<std::size_t>(parent[i])].push_back(static_cast<BoneIndex>(i));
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
            const Vec3 parent_origin =
                parent[i] >= 0 ? skeleton.bones[static_cast<std::size_t>(parent[i])].origin : Vec3{};
            initial_translate[i] = bone.origin - parent_origin;
            if (bone.append.external) {
                warn("eval.append_external_parent_skipped",
                     "bone '" + bone.name +
                         "' appends an external parent (the PMX external-parent field); this build does not evaluate "
                         "across models, so this bone's append weight is 0");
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
                warn("eval.ik_target_missing", "bone '" + bone.name + "' is an IK bone but its target bone index (" +
                                                   std::to_string(bone.ik.target) +
                                                   ") is not in this model; the IK for this bone is skipped");
                continue;
            }
            ik_chains.push_back(chain);
        }
    }

    void prepare_frame(FrameIndex frame, const GestureOverride &candidate) {
        sampler.sample(frame, sampled);
        morph_weights = sampled.morph_weights;
        //   形态的候选权重与骨那条同义：它压在采样的权重上、组形态传播之前，所以拖滑块看到的画面就是那一帧
        //   把同一个数写成键之后算出来的画面。候选属于一个模型，别的模型一个字节也不读它。
        if (candidate.belongs_to(model_index)) {
            for (const GestureOverrideMorph &entry : candidate.morphs) {
                if (!entry.holds())
                    continue;
                for (std::size_t m = 0; m < model.morphs().size(); m++) {
                    if (model.morphs()[m].name == entry.name) {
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
            if (!candidate.belongs_to(model_index) || !entry.holds() ||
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
        for (std::size_t m = 0; m < model.morphs().size(); m++) {
            const float weight = morph_weights[m];
            if (weight == 0.0f)
                continue;
            const Morph &morph = model.morphs()[m];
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
    }

    void recompute_local(std::size_t i) {
        BoneState &st = state[i];
        if (st.has_physics_world)
            return;
        st.translate = st.base_translate + st.anim_translate + st.append_translate;
        Quat r = quat_mul(st.anim_rotate, st.base_rotate);
        r = quat_mul(st.ik_rotate, r);
        r = quat_mul(r, st.append_rotate);
        st.rotate = quat_normalize(r);
        st.local = mat4_from_trs(st.translate, st.rotate);
    }

    void update_globals_from(std::size_t i) {
        const BoneIndex p = parent[i];
        const Mat4 parent_world = p >= 0 ? state[static_cast<std::size_t>(p)].world : Mat4{};
        BoneState &st = state[i];
        if (!st.has_physics_world) {
            st.world = mat4_mul(parent_world, st.local);
        } else if (st.physics_position) {
            st.world = st.physics_world;
        } else {
            st.world = mat4_from_trs(world_position(mat4_mul(parent_world, st.physics_local)), st.physics_rotate);
        }
        for (BoneIndex child : children[i])
            update_globals_from(static_cast<std::size_t>(child));
    }

    void update_all_globals() {
        for (std::size_t i = 0; i < bone_count; i++) {
            if (parent[i] < 0)
                update_globals_from(i);
        }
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

    void evaluate_pass(bool after_physics_pass) {
        for (BoneIndex i : order) {
            if (after_physics_pass && !after_physics[static_cast<std::size_t>(i)])
                continue;
            recompute_local(static_cast<std::size_t>(i));
        }
        update_all_globals();
        for (BoneIndex i : order) {
            const std::size_t index = static_cast<std::size_t>(i);
            if (after_physics_pass && !after_physics[index])
                continue;
            if (has_append(index)) {
                apply_append(index);
                recompute_local(index);
                update_globals_from(index);
            }
            if (is_ik_bone[index])
                solve_ik_for(i);
        }
        if (!after_physics_pass) {
            for (std::size_t i = 0; i < bone_count; i++)
                state[i].fk_local = state[i].local;
        }
    }

    void solve_link(const IkChain &chain, std::size_t k) {
        const BoneIndex link = chain.links[k];
        const std::size_t li = static_cast<std::size_t>(link);
        if (link == chain.effector)
            return;
        const Vec3 origin = world_position(state[li].world);
        const Vec3 effector = world_position(state[static_cast<std::size_t>(chain.effector)].world);
        const Vec3 goal = world_position(state[static_cast<std::size_t>(chain.ik_bone)].world);
        const Vec3 v1 = effector - origin;
        const Vec3 v2 = goal - origin;
        if (length(v1) < kAxisEpsilon || length(v2) < kAxisEpsilon)
            return;
        const Vec3 n1 = normalize(v1);
        const Vec3 n2 = normalize(v2);
        float angle = std::acos(clampf(dot(n1, n2), -1.0f, 1.0f));
        if (angle < kAngleEpsilon)
            return;
        if (chain.ik->angle_limit > 0.0f)
            angle = std::fmin(angle, chain.ik->angle_limit);
        const Vec3 axis_world = cross(n1, n2);
        if (length(axis_world) < kAxisEpsilon)
            return;

        const BoneIndex p = parent[li];
        const Mat4 parent_world = p >= 0 ? state[static_cast<std::size_t>(p)].world : Mat4{};
        const Vec3 axis_parent = world_axis_to_parent(parent_world, normalize(axis_world));
        const Quat delta = quat_from_axis_angle(axis_parent, angle);
        state[li].ik_rotate = quat_mul(delta, state[li].ik_rotate);
        recompute_local(li);
        update_globals_from(li);

        const IkJointLimit &limit = chain.ik->joint_limits[chain.link_limit[k]];
        if (!limit.has_angle_limit)
            return;

        const Quat anim = quat_normalize(quat_mul(state[li].anim_rotate, state[li].base_rotate));
        const Quat rest = quat_normalize(quat_mul(anim, state[li].append_rotate));
        const Quat total = quat_normalize(quat_mul(state[li].ik_rotate, rest));
        Vec3 euler = euler_xyz_from_quat(total, state[li].prev_euler);
        const auto mirror_into_box = [](float value, float lower, float upper) {
            if (value < lower || value > upper) {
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
        update_globals_from(li);
    }

    void solve_ik_for(BoneIndex ik_bone) {
        const std::size_t ki = static_cast<std::size_t>(ik_bone);
        if (!sampled.ik_enabled[ki])
            return;
        const IkChain *chain = nullptr;
        for (const IkChain &candidate : ik_chains) {
            if (candidate.ik_bone == ik_bone) {
                chain = &candidate;
                break;
            }
        }
        if (chain == nullptr || chain->links.empty() || chain->ik->iteration_count <= 0)
            return;

        for (BoneIndex link : chain->links) {
            const std::size_t li = static_cast<std::size_t>(link);
            state[li].ik_rotate = Quat{};
            state[li].prev_euler = Vec3{};
            recompute_local(li);
            update_globals_from(li);
        }

        const std::size_t effector_index = static_cast<std::size_t>(chain->effector);
        float best_distance = std::numeric_limits<float>::max();
        std::vector<Quat> best_rotation(chain->links.size());
        for (int iteration = 0; iteration < chain->ik->iteration_count; iteration++) {
            for (std::size_t k = 0; k < chain->links.size(); k++)
                solve_link(*chain, k);
            const float distance =
                length(world_position(state[ki].world) - world_position(state[effector_index].world));
            if (distance < best_distance) {
                best_distance = distance;
                for (std::size_t k = 0; k < chain->links.size(); k++) {
                    best_rotation[k] = state[static_cast<std::size_t>(chain->links[k])].ik_rotate;
                }
            } else {
                for (std::size_t k = 0; k < chain->links.size(); k++) {
                    const std::size_t li = static_cast<std::size_t>(chain->links[k]);
                    state[li].ik_rotate = best_rotation[k];
                    recompute_local(li);
                    update_globals_from(li);
                }
                break;
            }
        }
    }

    void publish_pose(FrameIndex frame) {
        PoseChannel &channel = model.pose;
        channel.bones.resize(bone_count);
        for (std::size_t i = 0; i < bone_count; i++) {
            BonePoseSample &sample = channel.bones[i];
            sample.position = world_position(state[i].world);
            sample.rotation = vec4_from_quat(quat_from_mat4(state[i].world));
            sample.physics_driven = false; // 物理没跑时，上一帧的写回绝不延续到本帧。
        }
        channel.frame = frame;
    }

    void apply_physics_pose() {
        const PoseChannel &channel = model.pose;
        if (!channel.aligned(bone_count))
            return;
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
            return;
        update_all_globals();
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
    }

    //   交出去的这份姿态与上一份逐位相同吗：同一个循环里顺手判，不为它再走一遍、也不留第二份姿态。
    void collect(std::vector<BonePose> &out, bool *moved) const {
        const bool identity = instance_transform_is_identity(model.transform);
        const Mat4 instance = identity ? Mat4{} : mat4_from_instance_transform(model.transform);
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
            pose.world = identity ? state[i].world : mat4_mul(instance, state[i].world);
            if (moved != nullptr && std::memcmp(&before, &pose, sizeof(BonePose)) != 0)
                *moved = true;
        }
    }
};

//   One model's slot: the runtime built for it, and the model it was built on. The identity is the same
//   pointer and bone count the batch state used to ask about all models at once -- asked about this one.
struct Slot {
    std::unique_ptr<Runtime> runtime;
    const ModelInstance *model = nullptr;
    std::size_t bone_count = 0;

    bool holds(const ModelInstance &instance) const {
        return runtime != nullptr && model == &instance && bone_count == instance.skeleton().bones.size();
    }
};

void collect_poses(std::vector<Slot> &slots, std::vector<ModelEvaluation> *results, bool *the_pose_moved) {
    const bool compare = the_pose_moved != nullptr;
    const bool everything_is_new = results->size() != slots.size();
    if (the_pose_moved != nullptr && everything_is_new)
        *the_pose_moved = true;
    results->resize(slots.size());
    bool moved = false;
    for (std::size_t i = 0; i < slots.size(); i++) {
        ModelEvaluation &out = (*results)[i];
        out.model_index = i;
        bool this_model_moved = everything_is_new;
        slots[i].runtime->collect(out.bones, compare ? &this_model_moved : nullptr);
        if (!compare) {
            out.morph_weights = slots[i].runtime->morph_weights;
        } else if (out.morph_weights != slots[i].runtime->morph_weights) {
            out.morph_weights = slots[i].runtime->morph_weights;
            this_model_moved = true;
        }
        out.skinned_positions.clear();
        out.skinned_normals.clear();
        if (compare) {
            //   This model's own pose number: it moves when this model's pose moved, and only then.
            if (this_model_moved || out.pose_serial == 0)
                out.pose_serial += 1;
            moved = moved || this_model_moved;
        }
    }
    if (the_pose_moved != nullptr && moved)
        *the_pose_moved = true;
}

void apply_physics_write_back_and_collect(std::vector<Slot> &slots, std::vector<ModelEvaluation> *results,
                                          long long *write_backs, long long *after_physics_passes) {
    for (Slot &slot : slots)
        slot.runtime->apply_physics_pose();
    (*write_backs)++;
    for (Slot &slot : slots)
        slot.runtime->evaluate_pass(true);
    (*after_physics_passes)++;
    bool moved = false;
    collect_poses(slots, results, &moved);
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

    bool all_hold(const Scene &scene) const {
        if (slots.size() != scene.models.size())
            return false;
        for (std::size_t i = 0; i < scene.models.size(); i++) {
            if (!slots[i].holds(scene.models[i]))
                return false;
        }
        return true;
    }
};

SkeletonEvaluator::SkeletonEvaluator(PhysicsStepper *stepper, int substeps, std::string profile_name,
                                     double step_seconds)
    : resident_(std::make_unique<Resident>()), stepper_(stepper), substeps_(substeps > 0 ? substeps : 1),
      step_seconds_(step_seconds), profile_(std::move(profile_name)) {
    if (stepper_ != nullptr)
        stepper_->set_substeps(substeps_);
}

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

double SkeletonEvaluator::step_seconds() const {
    if (step_seconds_ > 0.0)
        return step_seconds_;
    return resolve_physics_inputs_without_physics(substeps_).step_seconds;
}

void SkeletonEvaluator::add_warning(const std::string &code, const std::string &message) {
    for (const EvalWarning &existing : warnings_) {
        if (existing.code == code)
            return;
    }
    warnings_.push_back(EvalWarning{code, message});
}

SkeletonEvaluator::MotionIdentity SkeletonEvaluator::MotionIdentity::of(const ModelInstance &instance) {
    MotionIdentity identity;
    identity.model = &instance;
    identity.bones = static_cast<const void *>(instance.skeleton().bones.data());
    identity.bone_count = instance.skeleton().bones.size();
    identity.morphs = static_cast<const void *>(instance.morphs().data());
    identity.morph_count = instance.morphs().size();
    identity.bone_tracks = static_cast<const void *>(instance.motion.bone_tracks.data());
    identity.bone_track_count = instance.motion.bone_tracks.size();
    identity.morph_tracks = static_cast<const void *>(instance.motion.morph_tracks.data());
    identity.morph_track_count = instance.motion.morph_tracks.size();
    identity.ik_tracks = static_cast<const void *>(instance.motion.ik_tracks.data());
    identity.ik_track_count = instance.motion.ik_tracks.size();
    return identity;
}

bool SkeletonEvaluator::MotionIdentity::holds(const ModelInstance &instance) const {
    const MotionIdentity other = of(instance);
    return model == other.model && bones == other.bones && bone_count == other.bone_count && morphs == other.morphs &&
           morph_count == other.morph_count && bone_tracks == other.bone_tracks &&
           bone_track_count == other.bone_track_count && morph_tracks == other.morph_tracks &&
           morph_track_count == other.morph_track_count && ik_tracks == other.ik_tracks &&
           ik_track_count == other.ik_track_count;
}

SkeletonEvaluator::SamplerCache::SamplerCache(const ModelInstance &instance)
    : sampler(instance), identity(MotionIdentity::of(instance)) {}

bool SkeletonEvaluator::the_samplers_hold(const Scene &scene) const {
    if (samplers_.size() < scene.models.size())
        return false;
    for (std::size_t i = 0; i < scene.models.size(); i++) {
        if (samplers_[i] == nullptr || !samplers_[i]->matches(scene.models[i]))
            return false;
    }
    return true;
}

SkeletonEvaluator::ModelUsage &SkeletonEvaluator::usage_of(std::size_t model_index) {
    if (model_index >= model_usage_.size())
        model_usage_.resize(model_index + 1);
    return model_usage_[model_index];
}

long long SkeletonEvaluator::runtime_builds() const {
    long long total = 0;
    for (const ModelUsage &usage : model_usage_)
        total += usage.runtime_builds;
    return total;
}

long long SkeletonEvaluator::sampler_builds() const {
    long long total = 0;
    for (const ModelUsage &usage : model_usage_)
        total += usage.sampler_builds;
    return total;
}

long long SkeletonEvaluator::pose_serial() const {
    long long total = 0;
    for (const ModelEvaluation &result : results_)
        total += result.pose_serial;
    return total;
}

long long SkeletonEvaluator::skins() const {
    long long total = 0;
    for (const ModelUsage &usage : model_usage_)
        total += usage.skins;
    return total;
}

long long SkeletonEvaluator::skinned_vertices() const {
    long long total = 0;
    for (const ModelUsage &usage : model_usage_)
        total += usage.skinned_vertices;
    return total;
}

long long SkeletonEvaluator::skin_containers() const {
    long long total = 0;
    for (const ModelUsage &usage : model_usage_)
        total += usage.skin_containers;
    return total;
}

MotionSampler &SkeletonEvaluator::sampler_for(std::size_t model_index, const ModelInstance &instance) {
    if (model_index >= samplers_.size())
        samplers_.resize(model_index + 1);
    std::unique_ptr<SamplerCache> &slot = samplers_[model_index];
    if (slot == nullptr || !slot->matches(instance)) {
        //   The state that was left behind samples through that cache, and a new cache is a new sampler: THAT
        //   model's state is dropped with the sampler it points at (the other models keep theirs), and it is
        //   dropped before the cache it points at goes away.
        resident_->drop(model_index);
        resident_frame_ = -1;
        slot = std::make_unique<SamplerCache>(instance);
        usage_of(model_index).sampler_builds++;
    }
    return slot->sampler;
}

//   The state a trip runs on: one slot per model, each kept while it is still the state of THAT model and that
//   motion, and built only when that model's identity moved. Building one slot is the whole per-bone pass (the
//   parent chain with its loop walk, the draw order, the IK chains), so a beat that keeps a slot pays none of
//   that for it.
void SkeletonEvaluator::keep_the_state(Scene &scene) {
    //   The counter-proof: one model's identity moving drops every model's state and sampler, which is exactly
    //   the batch behaviour this door exists to leave behind.
    if (the_slots_are_dropped_as_a_batch() && (!resident_->all_hold(scene) || !the_samplers_hold(scene))) {
        add_warning("eval.model_slots_from_the_batch",
                    "$MMDM_MODEL_SLOTS_FROM_THE_BATCH=1 is injected: one model's identity moving drops the state"
                    " and the sampler of EVERY model, so an edit of one model rebuilds the others. This is a TEST"
                    " INJECTION (counter-proof: only the edited model's state may be rebuilt), not a normal path.");
        resident_->clear();
        samplers_.clear();
    }
    for (std::size_t i = 0; i < scene.models.size(); i++)
        sampler_for(i, scene.models[i]);
    resident_->resize(scene.models.size());
    for (std::size_t i = 0; i < scene.models.size(); i++) {
        Slot &slot = resident_->slots[i];
        if (slot.holds(scene.models[i]))
            continue;
        slot.runtime = std::make_unique<Runtime>(i, scene.models[i], samplers_[i]->sampler, &warnings_);
        slot.model = &scene.models[i];
        slot.bone_count = scene.models[i].skeleton().bones.size();
        usage_of(i).runtime_builds++;
    }
}

void SkeletonEvaluator::evaluate(Scene &scene, FrameIndex frame) {
    bool capture_bind = bind_origins_.size() != scene.models.size();
    if (!capture_bind) {
        for (std::size_t i = 0; i < scene.models.size() && !capture_bind; i++) {
            if (bind_origins_[i].size() != scene.models[i].skeleton().bones.size())
                capture_bind = true;
        }
    }
    if (capture_bind) {
        bind_origins_.assign(scene.models.size(), {});
        bind_worlds_.assign(scene.models.size(), {});
        for (std::size_t i = 0; i < scene.models.size(); i++) {
            bind_origins_[i].reserve(scene.models[i].skeleton().bones.size());
            for (const Bone &bone : scene.models[i].skeleton().bones)
                bind_origins_[i].push_back(bone.origin);
            bind_worlds_[i] = bind_world_matrices(bind_origins_[i]);
        }
    }

    if (stepper_ == nullptr) {
        add_warning("eval.physics_not_advanced",
                    format_text("physics: no PhysicsStepper was supplied, so the physical world is not advanced "
                                "(profile '%s', %d substep(s), step_seconds=%.9g): physics driven bones stay at their "
                                "animated pose and deform-after-physics bones get no physical second deformation",
                                profile_.c_str(), substeps_, step_seconds()));
    }

    keep_the_state(scene);
    std::vector<Slot> &slots = resident_->slots;
    for (Slot &slot : slots)
        slot.runtime->prepare_frame(frame, gesture_);

    for (Slot &slot : slots)
        slot.runtime->evaluate_pass(false);
    fk_passes_++;

    collect_poses(slots, &before_write_back_, nullptr);

    for (Slot &slot : slots)
        slot.runtime->publish_pose(frame);

    resolve_start_frame(frame);

    NullPhysicsStepper null_stepper;
    PhysicsStepper *stepper = stepper_ != nullptr ? stepper_ : &null_stepper;
    stepper->begin_frame(scene, frame);
    for (int substep = 0; substep < substeps_; substep++) {
        PhysicsStepContext context;
        context.frame = frame;
        context.substep_index = substep;
        context.substep_count = substeps_;
        context.step_seconds = step_seconds();
        stepper->substep(scene, context);
    }
    stepper->end_frame(scene, frame);

    apply_physics_write_back_and_collect(slots, &results_, &write_backs_, &after_physics_passes_);
    resident_frame_ = frame;
}

void SkeletonEvaluator::republish_after_physics(Scene &scene, FrameIndex frame) {
    keep_the_state(scene);
    std::vector<Slot> &slots = resident_->slots;
    for (Slot &slot : slots)
        slot.runtime->prepare_frame(frame, gesture_);
    for (Slot &slot : slots)
        slot.runtime->evaluate_pass(false);
    fk_passes_++;
    collect_poses(slots, &before_write_back_, nullptr);
    apply_physics_write_back_and_collect(slots, &results_, &write_backs_, &after_physics_passes_);
    resident_frame_ = frame;
}

bool SkeletonEvaluator::republish_the_physics_pass(Scene &scene) {
    if (!resident_->all_hold(scene)) {
        add_warning("eval.physics_pass_without_state",
                    "the trip after the physics write-back has no state of this scene to run on (the last"
                    " evaluation was on another scene or on another set of models); nothing was republished");
        return false;
    }
    if (!the_samplers_hold(scene)) {
        add_warning("eval.physics_pass_without_state",
                    "the motion this state was sampled from is not the motion of this scene any more (the"
                    " edit data moved); nothing was republished");
        return false;
    }
    apply_physics_write_back_and_collect(resident_->slots, &results_, &write_backs_, &after_physics_passes_);
    return true;
}

bool SkeletonEvaluator::hold_the_frame(Scene &scene, const std::vector<ModelEvaluation> &results,
                                       const std::vector<PoseChannel> &poses, FrameIndex frame) {
    if (results.size() != scene.models.size() || poses.size() != scene.models.size())
        return false;
    for (std::size_t i = 0; i < scene.models.size(); i++) {
        const std::size_t bones = scene.models[i].skeleton().bones.size();
        if (results[i].bones.size() != bones || poses[i].bones.size() != bones)
            return false;
    }
    const bool everything_is_new = results.size() != results_.size();
    results_.resize(results.size());
    for (std::size_t i = 0; i < results.size(); i++) {
        const ModelEvaluation &held = results[i];
        ModelEvaluation &now = results_[i];
        bool moved =
            everything_is_new || held.morph_weights != now.morph_weights || held.bones.size() != now.bones.size();
        if (!moved && !held.bones.empty() &&
            std::memcmp(held.bones.data(), now.bones.data(), held.bones.size() * sizeof(BonePose)) != 0) {
            moved = true;
        }
        const long long previous = now.pose_serial;
        now = held;
        //   The pose this model had is not the pose it hands out now, so its number moves: a held frame gets
        //   THIS model's next number, never the number it carried when it was first computed.
        now.pose_serial = previous + (moved || previous == 0 ? 1 : 0);
    }
    for (std::size_t i = 0; i < scene.models.size(); i++)
        scene.models[i].pose = poses[i];
    resident_frame_ = frame;
    return true;
}

void bone_matrix_stream(const ModelInstance &model, const std::vector<BonePose> &bones, std::vector<Mat4> *out) {
    std::vector<Vec3> bind_origins;
    bind_origins.reserve(model.skeleton().bones.size());
    for (const Bone &bone : model.skeleton().bones)
        bind_origins.push_back(bone.origin);
    const std::vector<Mat4> bind_worlds = bind_world_matrices(bind_origins);
    out->resize(bones.size() + 1);
    for (std::size_t i = 0; i < bones.size(); i++)
        (*out)[i] =
            i < bind_worlds.size() ? mat4_mul(bones[i].world, mat4_inverse_rigid(bind_worlds[i])) : bones[i].world;
    (*out)[bones.size()] = Mat4();
}

void SkeletonEvaluator::skin(const Scene &scene, std::size_t model_index) {
    if (model_index >= scene.models.size() || model_index >= results_.size())
        return;
    const ModelInstance &model = scene.models[model_index];
    ModelEvaluation &out = results_[model_index];
    const DeformSkeleton &skeleton = model.skeleton();
    const bool have_bind =
        model_index < bind_worlds_.size() && bind_worlds_[model_index].size() == skeleton.bones.size();
    //   绑定的那一份世界矩阵随骨表来（它只由 rest 位置决定），所以它跟着 bind_origins_ 一起留；
    //   走到这里还没有绑定（没人求值过）时才现算一次。
    std::vector<Mat4> fresh_bind_worlds;
    const std::vector<Mat4> *bind_worlds = nullptr;
    if (have_bind) {
        bind_worlds = &bind_worlds_[model_index];
    } else {
        std::vector<Vec3> bind_origins;
        bind_origins.reserve(skeleton.bones.size());
        for (const Bone &bone : skeleton.bones)
            bind_origins.push_back(bone.origin);
        fresh_bind_worlds = bind_world_matrices(bind_origins);
        bind_worlds = &fresh_bind_worlds;
    }
    if (skin_scratch_.size() <= model_index)
        skin_scratch_.resize(model_index + 1);
    SkinScratch &scratch = skin_scratch_[model_index];
    scratch.grown = 0;
    grow_to(scratch.worlds, out.bones.size(), &scratch.grown);
    for (std::size_t i = 0; i < out.bones.size(); i++) {
        scratch.worlds[i] = mat4_mul(out.bones[i].world, mat4_inverse_rigid((*bind_worlds)[i]));
    }
    skin_vertices(model, scratch.worlds, out.morph_weights, out.skinned_positions, &out.skinned_normals, &scratch);
    ModelUsage &usage = usage_of(model_index);
    usage.skins++;
    usage.skinned_vertices += static_cast<long long>(model.vertices().size());
    usage.skin_containers += scratch.grown;
}

}
