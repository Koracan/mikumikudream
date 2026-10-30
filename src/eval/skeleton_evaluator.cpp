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

bool the_per_model_fk_is_frozen() {
    static const bool injected = [] {
        const char *text = mmdm::environment("MMDM_MODEL_FK_FROZEN");
        const bool on = text != nullptr && std::strcmp(text, "1") == 0;
        if (on) {
            std::fprintf(stderr, "[WARN] $MMDM_MODEL_FK_FROZEN=1 is injected: every model reports 0 FK passes while the"
                                 " batch cell keeps counting, so the per-model column cannot say which model paid."
                                 " This is a TEST INJECTION (the counter-proof of the per-model FK column),"
                                 " not a normal path.\n");
            std::fflush(stderr);
        }
        return on;
    }();
    return injected;
}

bool the_skin_serial_is_frozen() {
    static const bool injected = [] {
        const char *text = mmdm::environment("MMDM_SKIN_SERIAL_FROZEN");
        const bool on = text != nullptr && std::strcmp(text, "1") == 0;
        if (on) {
            std::fprintf(stderr, "[WARN] $MMDM_SKIN_SERIAL_FROZEN=1 is injected: no skin result can be named by the"
                                 " pose, the morph weights and the instance it was made from, so every reader of a"
                                 " model's vertices pays a skin of its own. This is a TEST INJECTION (counter-proof:"
                                 " the second reader of the same skin must pay nothing), not a normal path.\n");
            std::fflush(stderr);
        }
        return on;
    }();
    return injected;
}

bool the_same_instance(const InstanceTransform &a, const InstanceTransform &b) {
    return a.translation.x == b.translation.x && a.translation.y == b.translation.y &&
           a.translation.z == b.translation.z && a.rotation.x == b.rotation.x && a.rotation.y == b.rotation.y &&
           a.rotation.z == b.rotation.z && a.rotation.w == b.rotation.w;
}

bool the_whole_tree_is_written() {
    static const bool injected = [] {
        const char *text = mmdm::environment("MMDM_AFTER_PHYSICS_WHOLE_TREE");
        const bool on = text != nullptr && std::strcmp(text, "1") == 0;
        if (on) {
            std::fprintf(stderr, "[WARN] $MMDM_AFTER_PHYSICS_WHOLE_TREE=1 is injected: the trip after the physics"
                                 " write-back writes a world matrix for every bone of a model again, instead of the"
                                 " subtrees the write-back and that trip's own pass made dirty, so its cells cannot"
                                 " say which bones paid. This is a TEST INJECTION (the counter-proof of the dirty"
                                 " subtrees), not a normal path.\n");
            std::fflush(stderr);
        }
        return on;
    }();
    return injected;
}

bool the_republish_runs_every_model() {
    static const bool injected = [] {
        const char *text = mmdm::environment("MMDM_REPUBLISH_EVERY_MODEL");
        const bool on = text != nullptr && std::strcmp(text, "1") == 0;
        if (on) {
            std::fprintf(stderr, "[WARN] $MMDM_REPUBLISH_EVERY_MODEL=1 is injected: the trip after the physics"
                                 " write-back runs the FK pass again for every model, the ones no write-back, no"
                                 " candidate pose and no IK touched included, so its per-model column cannot say"
                                 " which model paid. This is a TEST INJECTION (the counter-proof of the per-model"
                                 " FK pass), not a normal path.\n");
            std::fflush(stderr);
        }
        return on;
    }();
    return injected;
}

long long sum_of(const std::vector<SkeletonEvaluator::ModelUsage> &rows,
                 long long SkeletonEvaluator::ModelUsage::*field) {
    long long total = 0;
    for (const SkeletonEvaluator::ModelUsage &row : rows)
        total += row.*field;
    return total;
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
    //   How many world matrices the pass that is running has written: a pass resets it when it starts, so the
    //   count belongs to that pass and the caller adds it to this model's row.
    long long world_writes = 0;
    //   每根骨相对它父骨的那个位移：随骨表来，不随一帧来，所以它不跟着 state 每帧清零。
    std::vector<Vec3> initial_translate;
    std::vector<float> morph_weights;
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
    bool the_fk_pass_built_this_state = false;
    bool the_gesture_is_in_this_state = false;

    Runtime(std::size_t index, ModelInstance &instance, MotionSampler &sampler_in)
        : model(instance), skeleton(instance.skeleton()), model_index(index), sampler(sampler_in) {
        build();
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

    void write_world(std::size_t i) {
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
        world_writes++;
    }

    void update_globals_from(std::size_t i) {
        write_world(i);
        for (BoneIndex child : children[i])
            update_globals_from(static_cast<std::size_t>(child));
    }

    //   写回那一趟已经走过的那一棵子树：那几根骨的世界矩阵由样本给出，写回之后那一趟不再写第二遍。
    void update_globals_the_write_back_left(std::size_t i) {
        if (state[i].has_physics_world)
            return;
        write_world(i);
        for (BoneIndex child : children[i])
            update_globals_the_write_back_left(static_cast<std::size_t>(child));
    }

    void update_all_globals() {
        for (std::size_t i = 0; i < bone_count; i++) {
            if (parent[i] < 0)
                update_globals_from(i);
        }
    }

    //   脏根：写回那一趟是"世界矩阵由样本给出"的骨，写回之后那一趟是"写回没碰过、而这一趟重算了 local"的骨。
    //   一根骨的世界矩阵只读它自己的 local / 物理字段与它父骨的 world，没被脏根盖住的骨这两样都没变，所以它保住的
    //   还是上一趟写下的那个值。祖上已经脏的骨留给那根祖先走，每根骨至多写一次。
    void update_the_dirty_subtrees(bool after_physics_half) {
        if (the_whole_tree_is_written()) {
            update_all_globals();
            return;
        }
        for (std::size_t i = 0; i < bone_count; i++) {
            const bool dirty =
                after_physics_half ? (after_physics[i] && !state[i].has_physics_world) : state[i].has_physics_world;
            if (!dirty)
                continue;
            bool covered = false;
            for (BoneIndex walk = parent[i]; walk >= 0; walk = parent[static_cast<std::size_t>(walk)]) {
                const std::size_t at = static_cast<std::size_t>(walk);
                if (state[at].has_physics_world || (after_physics_half && after_physics[at])) {
                    covered = true;
                    break;
                }
            }
            if (covered)
                continue;
            if (after_physics_half)
                update_globals_the_write_back_left(i);
            else
                update_globals_from(i);
        }
    }

    //   Whether this state still carries a physics pose: the write-back below only writes the bones its bodies
    //   drive, so a state that starts from one of those would keep the pose it carried instead of the animated one.
    bool carries_the_physics_pose() const {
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
        for (BoneIndex i : order) {
            if (after_physics_pass && !after_physics[static_cast<std::size_t>(i)])
                continue;
            recompute_local(static_cast<std::size_t>(i));
        }
        if (after_physics_pass)
            update_the_dirty_subtrees(true);
        else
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
        return world_writes;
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

    long long apply_physics_pose() {
        world_writes = 0;
        const PoseChannel &channel = model.pose;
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
        update_the_dirty_subtrees(false);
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

//   The halves of a candidate pose the FK pass reads: its bone and its morph entries. A controller entry is read
//   by the half that runs after the evaluation, so it never makes this pass run again.
bool the_gesture_reaches_the_fk_pass(const GestureOverride &gesture, std::size_t model_index) {
    if (!gesture.belongs_to(model_index))
        return false;
    for (const GestureOverrideBone &entry : gesture.bones) {
        if (entry.holds())
            return true;
    }
    for (const GestureOverrideMorph &entry : gesture.morphs) {
        if (entry.holds())
            return true;
    }
    return false;
}

//   Whether this beat's physics wrote this model back at all: the pose channel carries a driven sample for the
//   bones the bodies of this model moved.
bool a_bone_of_this_model_was_written_back(const ModelInstance &model) {
    for (const BonePoseSample &sample : model.pose.bones) {
        if (sample.physics_driven)
            return true;
    }
    return false;
}

//   One model's pose, published into the row that model owns. The 'compare' half answers "is this the same
//   pose this model handed out before": it reads that row's previous bytes, so the two arms of the answer
//   stay in the row and no second copy of a pose exists.
void collect_one(std::size_t index, Slot &slot, ModelEvaluation *out, bool compare, bool everything_is_new,
                 bool *moved) {
    Runtime &runtime = *slot.runtime;
    out->model_index = index;
    bool this_model_moved = everything_is_new;
    runtime.collect(out->bones, compare ? &this_model_moved : nullptr);
    if (!compare) {
        out->morph_weights = runtime.morph_weights;
    } else if (out->morph_weights != runtime.morph_weights) {
        out->morph_weights = runtime.morph_weights;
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
void fk_pass_of(Slot &slot, std::size_t index, FrameIndex frame, const GestureOverride &gesture, ModelEvaluation *out,
                SkeletonEvaluator::ModelUsage &usage) {
    slot.runtime->prepare_frame(frame, gesture);
    usage.world_matrix_updates += slot.runtime->evaluate_pass(false);
    usage.fk_passes++;
    slot.runtime->the_fk_pass_built_this_state = true;
    slot.runtime->the_gesture_is_in_this_state = the_gesture_reaches_the_fk_pass(gesture, index);
    collect_one(index, slot, out, false, false, nullptr);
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
      step_seconds_(step_seconds), profile_(std::move(profile_name)),
      workers_(std::make_unique<ModelWorkers>(model_threads_from_the_environment())) {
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

long long SkeletonEvaluator::fk_passes() const { return sum_of(model_usage_, &ModelUsage::fk_passes); }

long long SkeletonEvaluator::fk_passes_of(std::size_t model_index) const {
    if (the_per_model_fk_is_frozen())
        return 0;
    return model_index < model_usage_.size() ? model_usage_[model_index].fk_passes : 0;
}

long long SkeletonEvaluator::world_matrix_updates() const {
    return sum_of(model_usage_, &ModelUsage::world_matrix_updates);
}

long long SkeletonEvaluator::after_physics_world_matrix_updates() const {
    return sum_of(model_usage_, &ModelUsage::after_physics_world_matrix_updates);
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

void SkeletonEvaluator::reserve_the_per_model_rows(std::size_t models) {
    if (samplers_.size() < models)
        samplers_.resize(models);
    if (skin_scratch_.size() < models)
        skin_scratch_.resize(models);
    if (kept_skin_.size() < models)
        kept_skin_.resize(models);
    if (model_usage_.size() < models)
        model_usage_.resize(models);
}

//   The models' warning lines merged into the evaluator's own list: model order, one line per code. The
//   smaller model index wins, so a beat's sequence is a function of the scene and not of which worker
//   finished first. $MMDM_MODEL_THREADS_WARNINGS_BY_FINISH=1 is the counter-proof of that rule: it merges in
//   the order the models finished (the race this rule exists to rule out).
void SkeletonEvaluator::merge_the_warnings() {
    std::vector<Slot> &slots = resident_->slots;
    const bool by_finish = model_warnings_are_merged_by_finish();
    if (by_finish) {
        add_warning("eval.model_warnings_by_finish",
                    "$MMDM_MODEL_THREADS_WARNINGS_BY_FINISH=1 is injected: the models' warning lines are merged in"
                    " the order the models finished instead of in model order, so which line survives a shared"
                    " code is up to the race. This is a TEST INJECTION (counter-proof: the smaller model index"
                    " wins), not a normal path.");
    }
    const std::size_t count = slots.size();
    for (std::size_t at = 0; at < count; at++) {
        Slot &slot = slots[by_finish ? count - 1 - at : at];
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
    reserve_the_per_model_rows(scene.models.size());
    resident_->resize(scene.models.size());
    //   The sampler of every model is asked about serially: rebinding one drops THAT model's state, and that
    //   answer decides which slots the round below has to build.
    for (std::size_t i = 0; i < scene.models.size(); i++)
        sampler_for(i, scene.models[i]);
    std::vector<std::size_t> rebuild;
    for (std::size_t i = 0; i < scene.models.size(); i++) {
        if (!resident_->slots[i].holds(scene.models[i]))
            rebuild.push_back(i);
    }
    workers_->run(rebuild.size(), [this, &scene, &rebuild](std::size_t at) {
        const std::size_t index = rebuild[at];
        Slot &slot = resident_->slots[index];
        slot.runtime = std::make_unique<Runtime>(index, scene.models[index], samplers_[index]->sampler);
        slot.model = &scene.models[index];
        slot.bone_count = scene.models[index].skeleton().bones.size();
        usage_of(index).runtime_builds++;
    });
    merge_the_warnings();
}

//   One beat's frame per model, and the skin pass on the tail of the same round: the two halves that used to
//   be woken apart share one round here, so a beat that wants both pays for two rounds (the FK pass, and the
//   trip the physics write-back leaves behind) and never for one round per model.
void SkeletonEvaluator::the_trip_after_the_write_back(const Scene &scene, SkinTheModels which_models,
                                                      std::size_t skin_model) {
    std::vector<Slot> &slots = resident_->slots;
    const bool everything_is_new = results_.size() != slots.size();
    results_.resize(slots.size());
    const bool the_skin_has_its_own_round = model_skin_is_its_own_round();
    if (the_skin_has_its_own_round) {
        add_warning("eval.model_skin_round",
                    "$MMDM_MODEL_THREADS_SKIN_ROUND=1 is injected: the skin pass is woken in a round of its own"
                    " instead of sharing the round of the trip after the physics write-back. This is a TEST"
                    " INJECTION (counter-proof: asking for the skin must add no round), not a normal path.");
    }
    write_backs_++;
    after_physics_passes_++;
    workers_->run(slots.size(), [this, &scene, &slots, everything_is_new, which_models, skin_model,
                                 the_skin_has_its_own_round](std::size_t index) {
        Slot &slot = slots[index];
        ModelUsage &usage = usage_of(index);
        const long long wrote = slot.runtime->apply_physics_pose() + slot.runtime->evaluate_pass(true);
        usage.world_matrix_updates += wrote;
        usage.after_physics_world_matrix_updates += wrote;
        collect_one(index, slot, &results_[index], true, everything_is_new, nullptr);
        if (!the_skin_has_its_own_round && this_beat_skins(which_models, skin_model, index))
            skin(scene, index);
    });
    if (the_skin_has_its_own_round) {
        workers_->run(slots.size(), [this, &scene, &slots, which_models, skin_model](std::size_t index) {
            if (this_beat_skins(which_models, skin_model, index))
                skin(scene, index);
        });
    }
    merge_the_warnings();
}

FrameIndex SkeletonEvaluator::the_frame_this_beat_samples(FrameIndex frame) {
    if (model_worker_samples_the_previous_frame() && workers_->threads() > 1) {
        add_warning("eval.model_threads_shift",
                    "$MMDM_MODEL_THREADS_SHIFT=1 is injected: the per-model workers sample the frame BEFORE the"
                    " one this beat is for, so this arm's pose is one frame behind. This is a TEST INJECTION"
                    " (counter-proof: a result moved by one frame must be caught bit for bit), not a normal path.");
        if (frame > 0)
            return frame - 1;
    }
    return frame;
}

int SkeletonEvaluator::model_threads() const { return workers_->threads(); }
int SkeletonEvaluator::resident_model_threads() const { return workers_->resident_threads(); }
long long SkeletonEvaluator::model_rounds() const { return workers_->rounds(); }
long long SkeletonEvaluator::model_jobs() const { return workers_->jobs(); }
long long SkeletonEvaluator::model_thread_starts() const { return workers_->starts(); }

void SkeletonEvaluator::evaluate(Scene &scene, FrameIndex frame, SkinTheModels which_models, std::size_t skin_model) {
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
    const FrameIndex sampled = the_frame_this_beat_samples(frame);
    before_write_back_.resize(slots.size());
    workers_->run(slots.size(), [this, &slots, sampled](std::size_t index) {
        fk_pass_of(slots[index], index, sampled, gesture_, &before_write_back_[index], usage_of(index));
    });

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

    the_trip_after_the_write_back(scene, which_models, skin_model);
    resident_frame_ = frame;
}

//   Which models cannot hand their pose over from the state the last evaluation left: the caller's own reasons
//   are in the list it passes, and these are the trip's own -- a state this pass did not build, a state that
//   still carries a physics pose, a candidate pose this pass reads or read, and a write-back of this beat.
bool SkeletonEvaluator::the_fk_pass_has_to_run(std::size_t index) const {
    const Slot &slot = resident_->slots[index];
    if (slot.runtime == nullptr || the_republish_runs_every_model())
        return true;
    const Runtime &runtime = *slot.runtime;
    if (!runtime.the_fk_pass_built_this_state || runtime.carries_the_physics_pose())
        return true;
    if (runtime.the_gesture_is_in_this_state || the_gesture_reaches_the_fk_pass(gesture_, index))
        return true;
    return slot.model != nullptr && a_bone_of_this_model_was_written_back(*slot.model);
}

void SkeletonEvaluator::republish_after_physics(Scene &scene, FrameIndex frame, const std::vector<char> &the_pose_moved,
                                                SkinTheModels which_models, std::size_t skin_model) {
    keep_the_state(scene);
    std::vector<Slot> &slots = resident_->slots;
    const FrameIndex sampled = the_frame_this_beat_samples(frame);
    before_write_back_.resize(slots.size());
    std::vector<std::size_t> recompute;
    for (std::size_t index = 0; index < slots.size(); index++) {
        const bool the_caller_says_so = index >= the_pose_moved.size() || the_pose_moved[index] != 0;
        if (the_caller_says_so || the_fk_pass_has_to_run(index))
            recompute.push_back(index);
    }
    workers_->run(recompute.size(), [this, &slots, &recompute, sampled](std::size_t at) {
        const std::size_t index = recompute[at];
        fk_pass_of(slots[index], index, sampled, gesture_, &before_write_back_[index], usage_of(index));
    });
    the_trip_after_the_write_back(scene, which_models, skin_model);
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
    the_trip_after_the_write_back(scene, SkinTheModels::None, 0);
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
        //   The skin this row carries belongs to the pose it was made from, and the entry carries none: putting the
        //   same pose back keeps that model's skin, putting another pose back drops it.
        std::vector<Vec3> kept_positions;
        std::vector<Vec3> kept_normals;
        if (!moved) {
            kept_positions = std::move(now.skinned_positions);
            kept_normals = std::move(now.skinned_normals);
        }
        now = held;
        if (!moved) {
            now.skinned_positions = std::move(kept_positions);
            now.skinned_normals = std::move(kept_normals);
        }
        //   The pose this model had is not the pose it hands out now, so its number moves: a held frame gets
        //   THIS model's next number, never the number it carried when it was first computed.
        now.pose_serial = previous + (moved || previous == 0 ? 1 : 0);
    }
    for (std::size_t i = 0; i < scene.models.size(); i++)
        scene.models[i].pose = poses[i];
    //   The state behind those rows is not this frame's: it belongs to whatever the last evaluation ran on, so
    //   the trip after the physics write-back computes every model's pose again instead of handing one over.
    for (Slot &slot : resident_->slots) {
        if (slot.runtime != nullptr)
            slot.runtime->the_fk_pass_built_this_state = false;
    }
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

SkeletonEvaluator::KeptSkin &SkeletonEvaluator::kept_skin_of(std::size_t model_index) {
    if (model_index >= kept_skin_.size())
        kept_skin_.resize(model_index + 1);
    return kept_skin_[model_index];
}

SkeletonEvaluator::SkinnedModel SkeletonEvaluator::the_skin_of(std::size_t model_index, const ModelEvaluation &row,
                                                               const ModelInstance &model) {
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
    //   最后那一行是单位矩阵：蒙皮公式对越界的骨下标读的是骨数之后的那一行。
    const std::size_t rows = row.bones.size() + 1;
    grow_to(scratch.worlds, rows, &scratch.grown);
    scratch.worlds.resize(rows);
    for (std::size_t i = 0; i < row.bones.size(); i++) {
        scratch.worlds[i] = i < bind_worlds->size()
                                ? mat4_mul(row.bones[i].world, mat4_inverse_rigid((*bind_worlds)[i]))
                                : row.bones[i].world;
    }
    scratch.worlds[row.bones.size()] = Mat4();
    KeptSkin &kept = kept_skin_of(model_index);
    const bool the_kept_one_is_this_pose =
        kept.held && !the_skin_serial_is_frozen() && kept.asset == model.asset.get() &&
        kept.asset_vertices == model.vertices().size() && kept.asset_morphs == model.morphs().size() &&
        kept.vertices == out.skinned_positions.size() && kept.vertices == out.skinned_normals.size() &&
        the_same_instance(kept.transform, model.transform) && kept.morph_weights == row.morph_weights &&
        kept.bones.size() == scratch.worlds.size() &&
        std::memcmp(kept.bones.data(), scratch.worlds.data(), scratch.worlds.size() * sizeof(Mat4)) == 0;
    if (the_kept_one_is_this_pose)
        return SkinnedModel{&out.skinned_positions, &out.skinned_normals};
    kept.bones.swap(scratch.worlds);
    kept.morph_weights = row.morph_weights;
    kept.transform = model.transform;
    kept.asset = model.asset.get();
    kept.asset_vertices = model.vertices().size();
    kept.asset_morphs = model.morphs().size();
    skin_vertices(model, kept.bones, kept.morph_weights, out.skinned_positions, &out.skinned_normals, &scratch);
    ModelUsage &usage = usage_of(model_index);
    usage.skins++;
    usage.skinned_vertices += static_cast<long long>(model.vertices().size());
    usage.skin_containers += scratch.grown;
    kept.serial = usage.skins;
    kept.vertices = model.vertices().size();
    kept.held = true;
    return SkinnedModel{&out.skinned_positions, &out.skinned_normals};
}

void SkeletonEvaluator::skin(const Scene &scene, std::size_t model_index) {
    if (model_index >= scene.models.size() || model_index >= results_.size())
        return;
    the_skin_of(model_index, results_[model_index], scene.models[model_index]);
}

}
