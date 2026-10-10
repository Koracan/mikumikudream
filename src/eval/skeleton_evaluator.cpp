//   * 求值顺序：MMDModel.cpp:156-170（morph → UpdateNodeAnimation(false) → physics → UpdateNodeAnimation(true)）。
#include "eval/skeleton_evaluator.h"

#include "core/instance_transform.h"
#include "eval/append_source.h"
#include "eval/skinning.h"
#include "physics/physics_inputs.h"
#include "physics/physics_text.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <limits>
#include <numeric>
#include <string>

namespace mmdm {
namespace {

constexpr float kAngleEpsilon = 1.0e-6f;
constexpr float kAxisEpsilon = 1.0e-12f;

struct BoneState {
    Vec3 initial_translate;   // 静止偏移（本骨原点 - 父骨原点；根骨就是本骨原点）
    Vec3 base_translate;      // 静止偏移 + 骨骼形态
    Quat base_rotate;         // 静止旋转（单位）+ 骨骼形态
    Vec3 anim_translate;
    Quat anim_rotate;
    Vec3 append_translate;
    Quat append_rotate;
    Quat ik_rotate;
    Vec3 prev_euler;          // 带角度限制的 IK 链上一次分解出的欧拉角（万向锁消歧用）
    Vec3 translate;
    Quat rotate;
    Mat4 local;
    Mat4 world;
    bool has_physics_world = false;
    Mat4 physics_world;       // 模式 1：刚体给的**绝对**世界姿态
    Quat physics_rotate;      // 模式 2：刚体给的世界旋转（位置由父链求，见 update_globals_from）
    bool physics_position = true;   // 写回里位置是不是权威的（模式 1 = 是；模式 2 = 否）
    //: 物理写回**之前**的那一份局部变换：模式 2 的位置由它（的平移）经父骨世界抬上来。
    //: 必须单独存：apply_physics_pose 末尾会拿物理后的世界反算出 st.local，若直接用它当位置来源，
    //: 那一趟反算的舍入（inv(父世界)×世界）会在「物理之后」那一遍里再乘一次父世界，
    //: 于是「父链没动」的骨也会出现 ~1e-6 的位置漂移（实测 左髪２ 9.5e-07）。这一份是写回前的原值。
    Mat4 physics_local;
};

struct IkChain {
    BoneIndex ik_bone = -1;      // IK 骨：它的世界位置就是目标位置
    BoneIndex effector = -1;     // PMX 的「IK 目标骨」= 末端
    const BoneIk* ik = nullptr;
    std::vector<BoneIndex> links;
    std::vector<std::size_t> link_limit;   // 与 links 对齐：ik->joint_limits 的下标
};

Vec3 world_position(const Mat4& m) { return Vec3{m.m[3], m.m[7], m.m[11]}; }

Mat4 mat4_from_instance_transform(const InstanceTransform& transform) {
    const InstanceTransformBasis basis = instance_transform_basis(transform);
    Mat4 m;   // Mat4 的默认构造是单位阵：只需盖住左上 3x3 与第 4 列的平移。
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

Vec4 vec4_from_quat(const Quat& q) { return Vec4{q.x, q.y, q.z, q.w}; }
Quat quat_from_vec4(const Vec4& v) { return Quat{v.x, v.y, v.z, v.w}; }

float clampf(float v, float lo, float hi) { return std::fmax(lo, std::fmin(hi, v)); }

// 把世界轴变到「父骨的局部空间」，这样预乘到局部旋转上等于在世界里绕该轴转。
Vec3 world_axis_to_parent(const Mat4& parent_world, const Vec3& axis_world) {
    const Quat inv = quat_conjugate(quat_from_mat4(parent_world));
    return quat_rotate(inv, axis_world);
}

// 采样器的构造函数只读这些：**骨名序列、形态名序列、三类轨名序列、以及每条轨的键表（身份 + 条数）**。
// 这里把它们按固定顺序抄一份 / 对一份 —— 一旦在 motion_sampler.cpp 的构造函数里多读了一样东西，
// 也必须在这里跟着说一遍（否则缓存会在输入变了之后继续用旧表）。
void collect_sampler_names(const ModelInstance& model, std::vector<std::string>& out) {
    out.clear();
    out.reserve(model.skeleton.bones.size() + model.morphs.size() + model.motion.bone_tracks.size() +
                model.motion.morph_tracks.size() + model.motion.ik_tracks.size());
    for (const Bone& bone : model.skeleton.bones) out.push_back(bone.name);
    for (const Morph& morph : model.morphs) out.push_back(morph.name);
    for (const BoneTrack& track : model.motion.bone_tracks) out.push_back(track.bone_name);
    for (const MorphTrack& track : model.motion.morph_tracks) out.push_back(track.morph_name);
    for (const IkTrack& track : model.motion.ik_tracks) out.push_back(track.bone_name);
}

bool sampler_names_match(const ModelInstance& model, const std::vector<std::string>& want) {
    std::size_t at = 0;
    const auto same = [&want, &at](const std::string& name) {
        const bool ok = at < want.size() && want[at] == name;
        at++;
        return ok;
    };
    for (const Bone& bone : model.skeleton.bones) {
        if (!same(bone.name)) return false;
    }
    for (const Morph& morph : model.morphs) {
        if (!same(morph.name)) return false;
    }
    for (const BoneTrack& track : model.motion.bone_tracks) {
        if (!same(track.bone_name)) return false;
    }
    for (const MorphTrack& track : model.motion.morph_tracks) {
        if (!same(track.morph_name)) return false;
    }
    for (const IkTrack& track : model.motion.ik_tracks) {
        if (!same(track.bone_name)) return false;
    }
    return at == want.size();
}

void collect_key_tables(const ModelInstance& model, std::vector<std::pair<const void*, std::size_t>>& out) {
    out.clear();
    for (const BoneTrack& track : model.motion.bone_tracks) {
        out.emplace_back(static_cast<const void*>(track.keyframes.data()), track.keyframes.size());
    }
    for (const MorphTrack& track : model.motion.morph_tracks) {
        out.emplace_back(static_cast<const void*>(track.keyframes.data()), track.keyframes.size());
    }
    for (const IkTrack& track : model.motion.ik_tracks) {
        out.emplace_back(static_cast<const void*>(track.keyframes.data()), track.keyframes.size());
    }
}

bool key_tables_match(const ModelInstance& model,
                      const std::vector<std::pair<const void*, std::size_t>>& want) {
    std::size_t at = 0;
    const auto same = [&want, &at](const void* table, std::size_t size) {
        const bool ok = at < want.size() && want[at].first == table && want[at].second == size;
        at++;
        return ok;
    };
    for (const BoneTrack& track : model.motion.bone_tracks) {
        if (!same(static_cast<const void*>(track.keyframes.data()), track.keyframes.size())) return false;
    }
    for (const MorphTrack& track : model.motion.morph_tracks) {
        if (!same(static_cast<const void*>(track.keyframes.data()), track.keyframes.size())) return false;
    }
    for (const IkTrack& track : model.motion.ik_tracks) {
        if (!same(static_cast<const void*>(track.keyframes.data()), track.keyframes.size())) return false;
    }
    return at == want.size();
}

struct Runtime {
    ModelInstance& model;                 // 非 const：求值要往姿态通道（model.pose）写当前姿态
    const DeformSkeleton& skeleton;
    std::size_t bone_count = 0;

    std::vector<BoneIndex> parent;                        // 有效父骨（越界 / 环路 → -1 = 根）
    std::vector<std::vector<BoneIndex>> children;
    std::vector<BoneIndex> order;                         // 变形层级升序（同层保下标序）
    std::vector<char> is_ik_link;                         // 是某条 IK 链的 link（saba 的 m_enableIK）
    std::vector<char> is_ik_bone;
    std::vector<bool> after_physics;
    std::vector<IkChain> ik_chains;
    std::vector<BoneState> state;
    std::vector<float> morph_weights;
    SampledMotion sampled;
    MotionSampler& sampler;               // 由 SkeletonEvaluator 缓存持有：它活过帧循环（见 SamplerCache）
    std::vector<EvalWarning>* warnings = nullptr;

    Runtime(ModelInstance& instance, MotionSampler& sampler_in, std::vector<EvalWarning>* warning_sink)
        : model(instance), skeleton(instance.skeleton), sampler(sampler_in), warnings(warning_sink) {
        build();
    }

    void warn(const std::string& code, const std::string& message) {
        for (const EvalWarning& existing : *warnings) {
            if (existing.code == code) return;   // 同类警告只留一条
        }
        warnings->push_back(EvalWarning{code, message});
    }

    void build() {
        bone_count = skeleton.bones.size();
        state.assign(bone_count, BoneState{});
        parent.assign(bone_count, -1);
        children.assign(bone_count, {});
        is_ik_link.assign(bone_count, 0);
        is_ik_bone.assign(bone_count, 0);
        after_physics.assign(bone_count, false);

        for (std::size_t i = 0; i < bone_count; i++) {
            const Bone& bone = skeleton.bones[i];
            const BoneIndex p = bone.parent;
            if (p < 0 || static_cast<std::size_t>(p) >= bone_count) continue;
            bool loop = false;
            BoneIndex walk = p;
            for (std::size_t step = 0; step <= bone_count; step++) {
                if (walk == static_cast<BoneIndex>(i)) {
                    loop = true;
                    break;
                }
                const BoneIndex next = skeleton.bones[static_cast<std::size_t>(walk)].parent;
                if (next < 0 || static_cast<std::size_t>(next) >= bone_count || next == walk) break;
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
            if (parent[i] >= 0) children[static_cast<std::size_t>(parent[i])].push_back(static_cast<BoneIndex>(i));
        }

        order.resize(bone_count);
        std::iota(order.begin(), order.end(), 0);
        std::stable_sort(order.begin(), order.end(), [this](BoneIndex a, BoneIndex b) {
            return skeleton.bones[static_cast<std::size_t>(a)].deform_layer <
                   skeleton.bones[static_cast<std::size_t>(b)].deform_layer;
        });

        for (std::size_t i = 0; i < bone_count; i++) {
            const Bone& bone = skeleton.bones[i];
            after_physics[i] = bone.deform_after_physics;
            const Vec3 parent_origin =
                parent[i] >= 0 ? skeleton.bones[static_cast<std::size_t>(parent[i])].origin : Vec3{};
            state[i].initial_translate = bone.origin - parent_origin;
            if (bone.append.external) {
                warn("eval.append_external_parent_skipped",
                     "bone '" + bone.name +
                         "' appends an external parent (the PMX 外部親 / external-parent field); this build does not evaluate "
                         "across models, so this bone's append weight is 0");
            }
        }

        for (std::size_t i = 0; i < bone_count; i++) {
            const Bone& bone = skeleton.bones[i];
            if (!bone.ik.enabled) continue;
            is_ik_bone[i] = 1;
            IkChain chain;
            chain.ik_bone = static_cast<BoneIndex>(i);
            chain.effector = bone.ik.target;
            chain.ik = &bone.ik;
            for (std::size_t k = 0; k < bone.ik.joint_limits.size(); k++) {
                const BoneIndex link = bone.ik.joint_limits[k].bone;
                if (link < 0 || static_cast<std::size_t>(link) >= bone_count) continue;
                chain.links.push_back(link);
                chain.link_limit.push_back(k);
                is_ik_link[static_cast<std::size_t>(link)] = 1;
            }
            if (chain.effector < 0 || static_cast<std::size_t>(chain.effector) >= bone_count) {
                warn("eval.ik_target_missing",
                     "bone '" + bone.name + "' is an IK bone but its target bone index (" +
                         std::to_string(bone.ik.target) + ") is not in this model; the IK for this bone is skipped");
                continue;
            }
            ik_chains.push_back(chain);
        }
    }


    void prepare_frame(FrameIndex frame) {
        sampler.sample(frame, sampled);
        morph_weights = sampled.morph_weights;
        for (std::size_t i = 0; i < bone_count; i++) {
            BoneState& st = state[i];
            st.base_translate = st.initial_translate;
            st.base_rotate = Quat{};
            st.anim_translate = sampled.bones[i].has_keys ? sampled.bones[i].translate : Vec3{};
            st.anim_rotate = sampled.bones[i].has_keys ? sampled.bones[i].rotate : Quat{};
            st.append_translate = Vec3{};
            st.append_rotate = Quat{};
            st.ik_rotate = Quat{};
            st.prev_euler = Vec3{};
        }
        apply_morphs();
    }

    // 形态：组形态按「单趟、按形态下标顺序」把权重传给被引用的形态（与 saba 的 UpdateMorphAnimation 同序），
    void apply_morphs() {
        for (std::size_t m = 0; m < model.morphs.size(); m++) {
            const float weight = morph_weights[m];
            if (weight == 0.0f) continue;
            const Morph& morph = model.morphs[m];
            if (morph.type == MorphType::Group) {
                for (const MorphGroupOffset& group : morph.groups) {
                    if (group.morph < 0 || static_cast<std::size_t>(group.morph) >= morph_weights.size()) continue;
                    morph_weights[static_cast<std::size_t>(group.morph)] += weight * group.weight;
                }
            } else if (morph.type == MorphType::Bone) {
                for (const MorphBoneOffset& offset : morph.bones) {
                    if (offset.bone < 0 || static_cast<std::size_t>(offset.bone) >= bone_count) continue;
                    BoneState& st = state[static_cast<std::size_t>(offset.bone)];
                    st.base_translate = st.base_translate + offset.translation * weight;
                    const Quat target{offset.orientation.x, offset.orientation.y, offset.orientation.z,
                                      offset.orientation.w};
                    st.base_rotate = quat_slerp(quat_normalize(st.base_rotate), quat_normalize(target), weight);
                }
            }
        }
    }

    void recompute_local(std::size_t i) {
        BoneState& st = state[i];
        if (st.has_physics_world) return;
        st.translate = st.base_translate + st.anim_translate + st.append_translate;
        Quat r = quat_mul(st.anim_rotate, st.base_rotate);
        r = quat_mul(st.ik_rotate, r);        // IK 在父空间预乘（saba: r = GetIKRotate() * r）
        r = quat_mul(r, st.append_rotate);    // 付与在自身局部空间后乘（saba: r = r * m_appendRotate）
        st.rotate = quat_normalize(r);
        st.local = mat4_from_trs(st.translate, st.rotate);
    }

    // 世界变换逐根重算；碰到物理写回的骨要分清是哪一种写回：
    //   * 模式 1（physics_position = true）：整根骨的世界姿态由刚体决定（绝对姿态，旧行为不变）；
    //   * 模式 2（physics_position = false）：**旋转**由刚体决定、**位置**由「物理旋转后的父链」决定 ——
    //     父骨的世界在这一遍里已经是物理之后的（父先于子），所以 position 取 (父骨世界 × 自己的局部平移)
    //     的平移。这正是 saba 的 DynamicAndBoneMergeMotionState::ReflectGlobalTransform
    //     （btGlobal[3] = 节点自己的 global[3]，旋转取刚体）+ 紧接着的 m_node->UpdateChildTransform()。
    // 这条链因此是「一节一节接下去」的：子骨的位置跟着父骨的物理旋转走，而不是被钉在自己的 FK 位置上。
    void update_globals_from(std::size_t i) {
        const BoneIndex p = parent[i];
        const Mat4 parent_world = p >= 0 ? state[static_cast<std::size_t>(p)].world : Mat4{};
        BoneState& st = state[i];
        if (!st.has_physics_world) {
            st.world = mat4_mul(parent_world, st.local);
        } else if (st.physics_position) {
            st.world = st.physics_world;
        } else {
            st.world = mat4_from_trs(world_position(mat4_mul(parent_world, st.physics_local)), st.physics_rotate);
        }
        for (BoneIndex child : children[i]) update_globals_from(static_cast<std::size_t>(child));
    }

    void update_all_globals() {
        for (std::size_t i = 0; i < bone_count; i++) {
            if (parent[i] < 0) update_globals_from(i);
        }
    }

    bool has_append(std::size_t i) const { return eats_append(skeleton, i); }

    // 平移：付与親自己吃付与时取它的付与平移；否则取它的**局部平移相对初始值的变化量** =
    //       动画平移必须计入：见 apply_append 里的实测数字（真值 +9.000000 / +4.500000 vs 旧行为 0）。
    void apply_append(std::size_t i) {
        const BoneAppend& ap = skeleton.bones[i].append;
        const std::size_t pi = static_cast<std::size_t>(ap.parent);
        const BoneState& ps = state[pi];
        // 源就是求值器此刻手里的那一组量（真值那一趟 = 动画通道）。同一组量也是写键的人要填的，
        // 只是那时它手里的是**产物里的键**：那条算式的唯一实现在 eval/append_source.h。
        AppendSourcePose source;
        source.anim_translate = ps.anim_translate;
        source.anim_rotate = ps.anim_rotate;
        source.base_translate = ps.base_translate;
        source.base_rotate = ps.base_rotate;
        source.initial_translate = ps.initial_translate;
        source.append_translate = ps.append_translate;
        source.append_rotate = ps.append_rotate;
        source.ik_rotate = ps.ik_rotate;
        source.parent_has_append = has_append(pi);
        source.parent_is_ik_link = is_ik_link[pi] != 0;
        BoneState& st = state[i];
        st.append_translate = append_translate_from(source, ap);
        st.append_rotate = append_rotate_from(source, ap);
    }

    // 第二遍只重算 deform_after_physics 的骨（那时父世界已含物理写回，标记的真正后果不变）。第二遍对标记骨
    void evaluate_pass(bool after_physics_pass) {
        for (BoneIndex i : order) {
            if (after_physics_pass && !after_physics[static_cast<std::size_t>(i)]) continue;
            recompute_local(static_cast<std::size_t>(i));
        }
        update_all_globals();
        for (BoneIndex i : order) {
            const std::size_t index = static_cast<std::size_t>(i);
            if (after_physics_pass && !after_physics[index]) continue;
            if (has_append(index)) {
                apply_append(index);
                recompute_local(index);
                update_globals_from(index);
            }
            if (is_ik_bone[index]) solve_ik_for(i);
        }
    }


    void solve_link(const IkChain& chain, std::size_t k) {
        const BoneIndex link = chain.links[k];
        const std::size_t li = static_cast<std::size_t>(link);
        if (link == chain.effector) return;   // link 就是末端时方向向量退化为 0（saba 同样跳过）
        const Vec3 origin = world_position(state[li].world);
        const Vec3 effector = world_position(state[static_cast<std::size_t>(chain.effector)].world);
        const Vec3 goal = world_position(state[static_cast<std::size_t>(chain.ik_bone)].world);
        const Vec3 v1 = effector - origin;
        const Vec3 v2 = goal - origin;
        if (length(v1) < kAxisEpsilon || length(v2) < kAxisEpsilon) return;
        const Vec3 n1 = normalize(v1);
        const Vec3 n2 = normalize(v2);
        float angle = std::acos(clampf(dot(n1, n2), -1.0f, 1.0f));
        if (angle < kAngleEpsilon) return;
        if (chain.ik->angle_limit > 0.0f) angle = std::fmin(angle, chain.ik->angle_limit);
        const Vec3 axis_world = cross(n1, n2);
        if (length(axis_world) < kAxisEpsilon) return;

        const BoneIndex p = parent[li];
        const Mat4 parent_world = p >= 0 ? state[static_cast<std::size_t>(p)].world : Mat4{};
        const Vec3 axis_parent = world_axis_to_parent(parent_world, normalize(axis_world));
        const Quat delta = quat_from_axis_angle(axis_parent, angle);
        state[li].ik_rotate = quat_mul(delta, state[li].ik_rotate);
        recompute_local(li);
        update_globals_from(li);

        const IkJointLimit& limit = chain.ik->joint_limits[chain.link_limit[k]];
        if (!limit.has_angle_limit) return;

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
        if (!sampled.ik_enabled[ki]) return;   // VMD 的 IK 开关（表示枠）关掉这条链
        const IkChain* chain = nullptr;
        for (const IkChain& candidate : ik_chains) {
            if (candidate.ik_bone == ik_bone) {
                chain = &candidate;
                break;
            }
        }
        if (chain == nullptr || chain->links.empty() || chain->ik->iteration_count <= 0) return;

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
            for (std::size_t k = 0; k < chain->links.size(); k++) solve_link(*chain, k);
            const float distance = length(world_position(state[ki].world) -
                                          world_position(state[effector_index].world));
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


    // 通道是**模型空间**的（core/scene.h 的 PoseChannel 注释）：这里刻意**不**乘实例变换，
    //   因为静置数据 Bone::origin 也在模型空间，物理按「通道的骨姿态驱动模式 0」时用的是通道 + 实例变换。
    void publish_pose(FrameIndex frame) {
        PoseChannel& channel = model.pose;
        channel.bones.resize(bone_count);
        for (std::size_t i = 0; i < bone_count; i++) {
            BonePoseSample& sample = channel.bones[i];
            sample.position = world_position(state[i].world);
            sample.rotation = vec4_from_quat(quat_from_mat4(state[i].world));
            sample.physics_driven = false;   // 物理还没跑：上一帧的写回绝不延续到本帧
        }
        channel.frame = frame;
    }

    // 物理写回：通道里 physics_driven 的骨，**旋转**来自刚体；**位置**是不是也来自刚体由通道的
    // physics_position 说（模式 1 = 是；模式 2 = 否，位置在重算世界时从父链求）。
    // 旧写法把每一根写回的骨都当成绝对世界姿态（position 与 rotation 都照抄通道），于是 mode-2 链上
    // 每一根骨都被钉在自己的 FK 位置上：父骨的物理旋转永远传不到子骨（spec 里的「位置差恰好 0.000」）。
    void apply_physics_pose() {
        const PoseChannel& channel = model.pose;
        if (!channel.aligned(bone_count)) return;
        bool any = false;
        for (std::size_t i = 0; i < bone_count; i++) {
            const BonePoseSample& sample = channel.bones[i];
            if (!sample.physics_driven) continue;
            any = true;
            BoneState& st = state[i];
            st.has_physics_world = true;
            st.physics_position = sample.physics_position;
            st.physics_local = st.local;   // 写回前的局部变换 = 模式 2 的位置来源（见 BoneState）
            st.physics_rotate = quat_normalize(quat_from_vec4(sample.rotation));
            if (sample.physics_position) {
                st.physics_world = mat4_from_trs(sample.position, st.physics_rotate);
            }
        }
        if (!any) return;
        update_all_globals();   // 物理写回的世界姿态会传递给子树（update_globals_from 认 has_physics_world）
        for (std::size_t i = 0; i < bone_count; i++) {
            if (!state[i].has_physics_world) continue;
            const BoneIndex p = parent[i];
            const Mat4 parent_world = p >= 0 ? state[static_cast<std::size_t>(p)].world : Mat4{};
            const Mat4 local =
                p >= 0 ? mat4_mul(mat4_inverse_rigid(parent_world), state[i].world) : state[i].world;
            state[i].local = local;
            state[i].translate = Vec3{local.m[3], local.m[7], local.m[11]};
            state[i].rotate = quat_from_mat4(local);
        }
    }

    void collect(std::vector<BonePose>& out) const {
        const bool identity = instance_transform_is_identity(model.transform);
        const Mat4 instance = identity ? Mat4{} : mat4_from_instance_transform(model.transform);
        out.resize(bone_count);
        for (std::size_t i = 0; i < bone_count; i++) {
            BonePose& pose = out[i];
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
        }
    }
};

//   收集那一半只有这一处实现：**物理写回之后**那一遍（画的人读的 results()）与**物理写回之前**
//   那一遍（编辑读的 poses_before_write_back()）都从它走。它逐骨**一条判据都没有** —— 两遍收的是
//   同一批骨、同一批字段，所以"这一遍收哪些骨"不可能是两份答案，给骨头分类（"控制骨"/"物理骨"）
//   这件事因此没有地方可写（ADR-0036 第 6 条要的正是这一点）。
void collect_poses(std::vector<Runtime>& runtimes, std::vector<ModelEvaluation>* results) {
    results->resize(runtimes.size());
    for (std::size_t i = 0; i < runtimes.size(); i++) {
        (*results)[i].model_index = i;
        runtimes[i].collect((*results)[i].bones);
        (*results)[i].morph_weights = runtimes[i].morph_weights;
        (*results)[i].skinned_positions.clear();
        (*results)[i].skinned_normals.clear();
    }
}

//   物理**之后**的那三笔（贴写回 / 算第二遍 / 收集结果）只有这一处实现：evaluate() 与
//   republish_after_physics() 都从它后面走，于是"结果怎么从姿态通道里来"不会有两份写法。
void apply_physics_write_back_and_collect(std::vector<Runtime>& runtimes,
                                         std::vector<ModelEvaluation>* results) {
    for (Runtime& runtime : runtimes) runtime.apply_physics_pose();
    for (Runtime& runtime : runtimes) runtime.evaluate_pass(true);
    collect_poses(runtimes, results);
}

}  // namespace

SkeletonEvaluator::SkeletonEvaluator(PhysicsStepper* stepper, int substeps, std::string profile_name,
                                   double step_seconds)
    : stepper_(stepper),
      substeps_(substeps > 0 ? substeps : 1),
      step_seconds_(step_seconds),
      profile_(std::move(profile_name)) {
    // 预滚（世界种子的一部分）在建世界时跑，用的必须是这一次的固定步长，所以 N 先交出去。
    if (stepper_ != nullptr) stepper_->set_substeps(substeps_);
}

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

//   dt 由 resolve_physics_inputs() 交进来（唯一来源）。没有交（没有步进器那一路）时用仓库的整数帧
//   时间基：那一路没有世界可推进，这个数只进那条"物理没被推进"的警告文本。
double SkeletonEvaluator::step_seconds() const {
    if (step_seconds_ > 0.0) return step_seconds_;
    return resolve_physics_inputs_without_physics(substeps_).step_seconds;
}

void SkeletonEvaluator::add_warning(const std::string& code, const std::string& message) {
    for (const EvalWarning& existing : warnings_) {
        if (existing.code == code) return;
    }
    warnings_.push_back(EvalWarning{code, message});
}

SkeletonEvaluator::SamplerCache::SamplerCache(const ModelInstance& instance) : sampler(instance) {
    snapshot(instance);
}

void SkeletonEvaluator::SamplerCache::snapshot(const ModelInstance& instance_in) {
    instance = &instance_in;
    collect_sampler_names(instance_in, names);
    collect_key_tables(instance_in, key_tables);
}

bool SkeletonEvaluator::SamplerCache::matches(const ModelInstance& instance_in) const {
    return instance == &instance_in && sampler_names_match(instance_in, names) &&
           key_tables_match(instance_in, key_tables);
}

// 采样器（和它手里的键索引）活过帧循环：查表与建索引的代价今天**每帧**都在付（实测 +3.4 s / 7192 帧）。
// 输入没变就复用同一份；变了就重建 —— 重建的代价与今天每帧付的那一笔完全一样，所以最坏情况不比改前差。
MotionSampler& SkeletonEvaluator::sampler_for(std::size_t model_index, const ModelInstance& instance) {
    if (model_index >= samplers_.size()) samplers_.resize(model_index + 1);
    std::unique_ptr<SamplerCache>& slot = samplers_[model_index];
    if (slot == nullptr || !slot->matches(instance)) slot = std::make_unique<SamplerCache>(instance);
    return slot->sampler;
}

void SkeletonEvaluator::evaluate(Scene& scene, FrameIndex frame) {
    // 逐位相同：它不再是承重的绕法，只是一份护栏（见头文件里的说明与 eval_probe 的检查）。
    bool capture_bind = bind_origins_.size() != scene.models.size();
    if (!capture_bind) {
        for (std::size_t i = 0; i < scene.models.size() && !capture_bind; i++) {
            if (bind_origins_[i].size() != scene.models[i].skeleton.bones.size()) capture_bind = true;
        }
    }
    if (capture_bind) {
        bind_origins_.assign(scene.models.size(), {});
        for (std::size_t i = 0; i < scene.models.size(); i++) {
            bind_origins_[i].reserve(scene.models[i].skeleton.bones.size());
            for (const Bone& bone : scene.models[i].skeleton.bones) bind_origins_[i].push_back(bone.origin);
        }
    }

    if (stepper_ == nullptr) {
        add_warning("eval.physics_not_advanced",
                    format_text("physics: no PhysicsStepper was supplied, so the physical world is not advanced "
                                "(profile '%s', %d substep(s), step_seconds=%.9g): physics driven bones stay at their "
                                "animated pose and deform-after-physics bones get no physical second deformation",
                                profile_.c_str(), substeps_, step_seconds()));
    }

    std::vector<Runtime> runtimes;
    runtimes.reserve(scene.models.size());
    for (std::size_t i = 0; i < scene.models.size(); i++) {
        ModelInstance& model = scene.models[i];
        runtimes.emplace_back(model, sampler_for(i, model), &warnings_);
    }
    for (Runtime& runtime : runtimes) runtime.prepare_frame(frame);

    //    下一步要把它发布给物理。跳过标记骨会让通道里那根骨的位置退化成**父骨**的位置（证据与后果
    for (Runtime& runtime : runtimes) runtime.evaluate_pass(false);

    //    编辑读的那一份就在这一刻收下来：物理还没写回，状态里是**键空间那一层的世界姿态**。
    //    再往后一步，apply_physics_pose() 会把物理写回的骨的世界改写掉，这一遍就再也取不回来了
    //    ——（同一帧 + 同一份动作 ⇒ 同一批字节，与这一跑是哪一份预览无关）。
    collect_poses(runtimes, &before_write_back_);

    for (Runtime& runtime : runtimes) runtime.publish_pose(frame);

    //   起始帧只是"这次模拟从哪里开始"的记账，它对"这一帧推进多少子步"没有发言权：每一个可见帧都推进 N 个子步，
    //   起始帧一步不少、也不多 —— 世界仍然在起始帧上从该帧的姿态、零速度建起来，然后照常走完这一帧。
    resolve_start_frame(frame);

    NullPhysicsStepper null_stepper;
    PhysicsStepper* stepper = stepper_ != nullptr ? stepper_ : &null_stepper;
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

    apply_physics_write_back_and_collect(runtimes, &results_);
}

//   常驻推进（实时预览）的第二半：世界已经由 PhysicsStepper::continue_substeps 走过这一帧的物理量了，
//   这一笔只把**这一帧的结果**重新算出来，画的人（results()）因此跟上。
//
//   为什么不是再调一次 evaluate()：那一趟会把姿态通道重新发布一遍 —— 而通道里那份物理写回正是这一笔
//   的输入，发布它等于把刚走出来的世界擦掉；而且 evaluate() 自己会再推进 N 个子步，同一帧的物理就走
//   了两遍（规格里明写这两件事互斥）。
//   步骤与 evaluate() 的后半段逐字相同（重新采样这一帧的动作 → 算物理写回之前那一份状态 → 贴写回 →
//   算第二遍 → 收集），只是**不**发布通道：同一帧 + 同一份写回 ⇒ 同一份结果。
void SkeletonEvaluator::republish_after_physics(Scene& scene, FrameIndex frame) {
    std::vector<Runtime> runtimes;
    runtimes.reserve(scene.models.size());
    for (std::size_t i = 0; i < scene.models.size(); i++) {
        ModelInstance& model = scene.models[i];
        runtimes.emplace_back(model, sampler_for(i, model), &warnings_);
    }
    for (Runtime& runtime : runtimes) runtime.prepare_frame(frame);
    for (Runtime& runtime : runtimes) runtime.evaluate_pass(false);
    //    编辑读的那一份与 evaluate() 里那一笔同源、同一时刻（写回之前）：这一拍走完世界，
    //    编辑手里的几何输入必须跟着这一帧走，否则常驻推进之后手柄会落在上一拍的姿态上。
    collect_poses(runtimes, &before_write_back_);
    apply_physics_write_back_and_collect(runtimes, &results_);
}

void SkeletonEvaluator::skin(const Scene& scene, std::size_t model_index) {
    if (model_index >= scene.models.size() || model_index >= results_.size()) return;
    ModelEvaluation& out = results_[model_index];
    const DeformSkeleton& skeleton = scene.models[model_index].skeleton;
    const bool have_bind =
        model_index < bind_origins_.size() && bind_origins_[model_index].size() == skeleton.bones.size();
    // 否则每个顶点都会被自己的骨骼静置原点挪走。
    //   （「沿层级累加 (origin - parent_origin)」只是它的另一种写法，在 float32 里会多两次舍入；
    std::vector<Vec3> bind_origins;
    bind_origins.reserve(out.bones.size());
    for (std::size_t i = 0; i < out.bones.size(); i++) {
        bind_origins.push_back(have_bind ? bind_origins_[model_index][i] : skeleton.bones[i].origin);
    }
    const std::vector<Mat4> bind_worlds = bind_world_matrices(bind_origins);
    std::vector<Mat4> worlds;
    worlds.reserve(out.bones.size());
    for (std::size_t i = 0; i < out.bones.size(); i++) {
        worlds.push_back(mat4_mul(out.bones[i].world, mat4_inverse_rigid(bind_worlds[i])));
    }
    skin_vertices(scene.models[model_index], worlds, out.morph_weights, out.skinned_positions, &out.skinned_normals);
}

}  // namespace mmdm
