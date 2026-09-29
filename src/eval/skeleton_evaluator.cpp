// 形变骨架求值（票 04）：动画 → 付与/付与親 → IK → 物理 → 蒙皮。
//
// 语义出处（**只搬语义，不搬坐标系**：saba 内部到处 InvZ 把 z 取反，我们一律 MMD 左手系，ADR-0008）：
//   * 求值顺序：MMDModel.cpp:156-170（morph → UpdateNodeAnimation(false) → physics → UpdateNodeAnimation(true)）。
//   * 三遍结构（局部 → 从根递归全局 → 付与/IK）：PMXModel.cpp:143-200。
//   * 变形层级：PMXModel.cpp:664-675 的 stable_sort(deformDepth)。
//   * 付与：PMXModel.cpp:1324-1386（UpdateAppendTransform / OnUpdateLocalTransform）。
//   * IK：MMDIkSolver.cpp（但我们**不**复刻它的 SolvePlane 单轴路径与镜像空间，见 solve_link 的注释）。
//
// 本实现刻意做的两个与 saba 不同的选择（都写在票 04 的 Comments 里）：
//   1. 每帧开始时把 IK 旋转清零（saba 只在「解算器实际跑的时候」清零，VMD 的 IK 关闭键会让上一帧的
//      IK 旋转留在链上）。清零让求值与「从哪一帧开始 dump」无关，也让「IK 关 → 腿回到 FK 姿态」成立。
//   2. 全局变换在每一遍里从根骨**整个**重算（saba 只从本遍匹配的根起递归），因此 IK 目标骨的世界位置
//      永远是最新的。
// 另外：不按 PMX 的 kMovable/kRotateable 门控动画（与 saba 一致）——这条缺硬证据，见 Comments。
#include "eval/skeleton_evaluator.h"

#include "core/instance_transform.h"   // 票 05：实例变换的唯一实现
#include "eval/skinning.h"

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
    // 物理写回的世界姿态（票 11）：姿态通道里 physics_driven 的条目被吃进来之后，
    // 这根骨的世界变换以它为准（局部量按父的世界重新分解），不再由动画/付与/IK 覆盖。
    bool has_physics_world = false;
    Mat4 physics_world;
};

struct IkChain {
    BoneIndex ik_bone = -1;      // IK 骨：它的世界位置就是目标位置
    BoneIndex effector = -1;     // PMX 的「IK 目标骨」= 末端
    const BoneIk* ik = nullptr;
    std::vector<BoneIndex> links;
    std::vector<std::size_t> link_limit;   // 与 links 对齐：ik->joint_limits 的下标
};

Vec3 world_position(const Mat4& m) { return Vec3{m.m[3], m.m[7], m.m[11]}; }

// 实例变换 -> 行主序 4x4（平移在 3/7/11）。旋转部分取 core 的 basis，也就是**唯一**一份
// 「四元数 → 旋转矩阵」（物理侧拼的是同一组浮点值的 btMatrix3x3）。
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

// 姿态通道（core/scene.h 的 PoseChannel）用 Vec4 表示旋转（core 层不引用 eval 的 Quat）。
Vec4 vec4_from_quat(const Quat& q) { return Vec4{q.x, q.y, q.z, q.w}; }
Quat quat_from_vec4(const Vec4& v) { return Quat{v.x, v.y, v.z, v.w}; }

float clampf(float v, float lo, float hi) { return std::fmax(lo, std::fmin(hi, v)); }

// 把世界轴变到「父骨的局部空间」，这样预乘到局部旋转上等于在世界里绕该轴转。
Vec3 world_axis_to_parent(const Mat4& parent_world, const Vec3& axis_world) {
    const Quat inv = quat_conjugate(quat_from_mat4(parent_world));
    return quat_rotate(inv, axis_world);
}

// 一个模型实例的求值运行时。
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
    MotionSampler sampler;
    std::vector<EvalWarning>* warnings = nullptr;

    Runtime(ModelInstance& instance, std::vector<EvalWarning>* warning_sink)
        : model(instance), skeleton(instance.skeleton), sampler(instance), warnings(warning_sink) {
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

        // 有效的父骨：越界当根；父链成环也当根（畸变输入不能把递归挂死）。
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

        // 变形层级：小的先求值；同层保持下标序。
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
                         "' appends an external parent (PMX 的「外部親」）；本版不跨模型求值，这根骨的付与量为 0");
            }
        }

        // IK 链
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

    // ---- 一帧 ----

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
    // 骨骼形态直接作用到 base TRS。顶点形态在蒙皮时用（morph_weights）。
    void apply_morphs() {
        for (std::size_t m = 0; m < model.morphs.size(); m++) {
            const float weight = morph_weights[m];
            if (weight == 0.0f) continue;
            const Morph& morph = model.morphs[m];
            if (morph.type == MorphType::Group) {
                for (const MorphGroupOffset& group : morph.groups) {
                    if (group.morph < 0 || static_cast<std::size_t>(group.morph) >= morph_weights.size()) continue;
                    // 负数权重在 PMX 里合法（反向形态）；原样相加。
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
        // 物理写回的骨骼（模式 1/2）：姿态以物理为准（票 11），动画/付与/IK 不再覆盖它。
        if (st.has_physics_world) return;
        st.translate = st.base_translate + st.anim_translate + st.append_translate;
        Quat r = quat_mul(st.anim_rotate, st.base_rotate);
        r = quat_mul(st.ik_rotate, r);        // IK 在父空间预乘（saba: r = GetIKRotate() * r）
        r = quat_mul(r, st.append_rotate);    // 付与在自身局部空间后乘（saba: r = r * m_appendRotate）
        st.rotate = quat_normalize(r);
        st.local = mat4_from_trs(st.translate, st.rotate);
    }

    void update_globals_from(std::size_t i) {
        const BoneIndex p = parent[i];
        state[i].world = state[i].has_physics_world
                             ? state[i].physics_world
                             : (p >= 0 ? mat4_mul(state[static_cast<std::size_t>(p)].world, state[i].local)
                                       : state[i].local);
        for (BoneIndex child : children[i]) update_globals_from(static_cast<std::size_t>(child));
    }

    void update_all_globals() {
        for (std::size_t i = 0; i < bone_count; i++) {
            if (parent[i] < 0) update_globals_from(i);
        }
    }

    bool has_append(std::size_t i) const {
        const BoneAppend& ap = skeleton.bones[i].append;
        return (ap.translation || ap.orientation) && !ap.external && ap.parent >= 0 &&
               static_cast<std::size_t>(ap.parent) < bone_count;
    }

    // 付与/付与親（saba 的 PMXNode::UpdateAppendTransform，剥掉镜像）。
    // 旋转：slerp(单位, 付与親的「付与结果」或「动画旋转(含骨骼形态)」, 付与率)；付与親是 IK 链上的骨时
    //       还要乘上它的 IK 旋转；付与先局部（local）时源只取付与親的动画旋转。
    // 平移：付与親自己吃付与时取它的付与平移；否则取它的**局部平移相对初始值的变化量** =
    //       动画平移 + 骨骼形态带来的位移（票 C3 的真值：MMD 传动画平移），再乘付与率。
    //       ★ 动画平移必须计入：见 apply_append 里的实测数字（真值 +9.000000 / +4.500000 vs 旧行为 0）。
    void apply_append(std::size_t i) {
        const BoneAppend& ap = skeleton.bones[i].append;
        const std::size_t pi = static_cast<std::size_t>(ap.parent);
        BoneState& st = state[i];
        const BoneState& ps = state[pi];

        if (ap.orientation) {
            Quat source;
            if (ap.local) {
                source = quat_mul(ps.anim_rotate, ps.base_rotate);
            } else if (has_append(pi)) {
                source = ps.append_rotate;
            } else {
                source = quat_mul(ps.anim_rotate, ps.base_rotate);
            }
            if (is_ik_link[pi]) source = quat_mul(ps.ik_rotate, source);
            st.append_rotate = quat_slerp(Quat{}, quat_normalize(source), ap.ratio);
        }
        if (ap.translation) {
            Vec3 source;
            if (!ap.local && has_append(pi)) {
                source = ps.append_translate;              // 付与親自己也在吃付与：链式地传它自己的付与量
            } else {
                // 付与親的「局部平移相对初始值的变化量」= **动画平移** + 骨骼形态带来的位移。
                // ★ 真值（真实 MMD v9.32，plan §15.2 A1 / 票 C3，样机 append-translate）：
                //   付与親只有一条逐帧平移轨（子骨 0 键）时，子1（率 1.0）的世界位移 = 付与親的动画平移
                //   （+9.000000），子2（率 0.5）= 它的一半（+4.500000），无标记的対照 = 0。
                //   只吃形态位移（改前的行为，也是 saba 的 GetTranslate() - GetInitialTranslate() 在
                //   saba 里恰好只含形态的结果）时三根子骨全程不动：与真值差 9.000000 / 4.500000。
                source = ps.anim_translate + (ps.base_translate - ps.initial_translate);
            }
            st.append_translate = source * ap.ratio;
        }
    }

    // ---- 两遍求值（saba 的 MMDModel.cpp:165/169 同序）----
    //
    // ★ 票 30 的修正（deform-after-physics 上那条 1.07703296 的红的根因）★
    //
    // 判据：`after_physics` 只回答「**第二遍**（物理之后）重算哪些骨」，它**不**回答「第一遍算不算这根骨」。
    // 第一遍的产物是**本帧的动画姿态**，而它要经 publish_pose() 发布到姿态通道给物理读（模式 0 跟随骨骼、
    // 模式 2 拿骨骼姿态对齐刚体、模式 1/2 的刚体初值）。所以「第一遍跳过这根骨」的后果**不是**
    // 「这根骨等一等再算」，而是「**通道里这根骨的世界变换是假的**」：state[i].local 还是默认的单位阵
    // ⇒ update_all_globals() 给出 world = 父骨的 world ⇒ 通道里这根骨的位置 = **父骨**的位置
    // （本骨的静止偏移与动画平移全丢了）。
    //
    // 实测（工作树 t30，基线 afa8b0c，本修正前）：
    //   $ build/mmdm.exe eval_probe --model assets/fixtures/deform-after-physics.pmx --motion assets/fixtures/deform-after-physics.vmd --frames 5
    //   [FAIL] mode-1/2 results reach the evaluation in the same frame: physics-driven bones=2
    //          max|eval world position - physics position|=1.07703296
    //   [OK]   pose channel published every frame: ... max|pose-rest|=1.077033 at frame 0 bone '物理親あり'
    //   样机（src/fixtures/fixture_specs.cpp 的 make_deform_after_physics）：bone[1] '物理親あり' 是本模型
    //   **唯一**的 0x1000 骨（mmdm inspect: deform_after_physics=yes），父骨 全ての親 = (0,0,0)，自身静置
    //   原点 (0,1,-0.4)（|(0,1,-0.4)| = 1.07703296），带模式 2 刚体 剛体あり，动作每帧 +0.04 X；对照骨
    //   bone[3] '物理親なし' 除 0x1000 以外逐字段相同。dump 出来的**求值世界位置**（帧 0..4）：
    //     frame 0    flagged(0, 1, -0.4)  ← 起始帧不推进物理 ⇒ 第二遍按动画重算，对
    //     frame 1..4 flagged(0, 0, 0)    ← 物理写回之后：模式 2 的位置取通道里的值 = **父骨的位置**，
    //                                      一直钉在 (0,0,0)、压根不跟动作走
    //     frame 1..4 plain  (0.04f, 1, 0.4)（同动作、同参数，只少了 0x1000）
    //   于是那条自检在**起始帧**上给 1.07703296 = |本骨 FK 位置 − 父骨位置|（一边来自第二遍的 FK 重算，
    //   一边来自被污染成父骨位置的通道缓存）；帧 ≥1 时**两边读同一个（错的）通道值** ⇒ 差 0。
    //   窗口实验（`--start f --frames 1`，单帧窗口 = 该帧自己的差）：f=0 → 1.07703296（=sqrt(1.16)）、
    //   f=1 → 1.07777549（=sqrt(1.16+0.04²)）、f=3 → 1.08369738（=sqrt(1.16+0.12²)）
    //   —— 差恰好 = |本骨的动画世界位置 − 父骨世界位置|。
    //
    // 归族（票 30 的诊断结论）：这是**次序/时机**错（C5 族：物理後変形 0x1000 的两遍次序），**不是**
    // 「我们没做第二遍 deform」—— 第二遍一直在跑（见 evaluate() 的 3），也**不是**判据本身不成立。
    // 修法 = 把标记的作用收回到它该管的范围：第一遍算**每一根**骨（通道里因此每根骨都是本帧的动画姿态），
    // 第二遍只重算 deform_after_physics 的骨（那时父世界已含物理写回，标记的真正后果不变）。第二遍对标记骨
    // 的局部变换是**整个**重算的（has_physics_world 那条分支只是让物理写回的骨不被覆盖），所以
    // 「第二遍看到第一遍的付与/IK」这条既定语义（tests/test_04_eval.py 的 DeformAfterPhysicsTest）与本修正
    // 无关、逐位不变。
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

    // ---- IK ----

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

        // 轴限位（PMX 的「角度制限」）：把本骨的总局部旋转分解成 XYZ 欧拉角，按模型里给的上下限夹取。
        // PMX 里「有限位」是**整条三轴盒子**（没列出的轴上下限都是 0 → 等于锁死），所以带 has_angle_limit
        // 的 link 三轴全夹 —— 与 saba 的 glm::clamp(rotXYZ, limitMin, limitMax) 同一个意思。
        const IkJointLimit& limit = chain.ik->joint_limits[chain.link_limit[k]];
        if (!limit.has_angle_limit) return;

        const Quat anim = quat_normalize(quat_mul(state[li].anim_rotate, state[li].base_rotate));
        const Quat rest = quat_normalize(quat_mul(anim, state[li].append_rotate));
        const Quat total = quat_normalize(quat_mul(state[li].ik_rotate, rest));
        Vec3 euler = euler_xyz_from_quat(total, state[li].prev_euler);
        // 票 44（ADR-0011 补记 5）：申请角落在**单向盒外那一半**时不能夹到盒面 ——
        // 夹到盒面会把第 0 步整步作废（膝申请 10.77° 只拿到 −0.5°）。
        // 票 45（ADR-0011 补记 6）：折回盒内的规则改成 **关于被越过的那条盒面反射**（value = 2*face − value，
        // 反射后仍越界才夹取），不是关于 0 取反（−value）。
        //   出处 = **MMD 自己的停点反解**（MMD 源码不可得）：唯一"首步申请越盒"的采集格 θ3.75 上，
        //   反解出的首步折回偏移 = 2×盒面（1.02~1.06° ± 0.08°，几何值 1.00°；盒面 −0.5°）；不触发的
        //   四格（θ6.40 / miku θ30 / A θ10 / A near-reach）0/121 帧触发 ⇒ 逐帧逐位不变（t44i 的
        //   before/after dump 在这两格上 sha256 相等）。saba 在同一处的规则是"关于 0 取反"
        //   （.dsh/vendor/saba/src/Saba/Model/MMD/MMDIkSolver.cpp:449-456）—— 那一处与 MMD 不同。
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
                // 这一轮反而更差：回退到目前最好的一轮（saba 的 MMDIkSolver::Solve 也这么收尾）。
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

    // ---- 姿态通道（票 11）----
    // 求值与物理之间的接缝：求值把「物理之前」的姿态发布到 model.pose，物理读它（模式 0 的驱动）
    // 并把模式 1/2 的结果写回它，求值再把它吃进来做「物理之后」那一遍。
    // 静置数据（Bone::origin）在整条路径上**只读**，因此「从哪一帧开始跑」不再改变结果。

    // 把本帧求出来的姿态整体覆盖到通道上（不是累积历史）。
    // ★ 通道是**模型空间**的（core/scene.h 的 PoseChannel 注释）：这里刻意**不**乘实例变换，
    //   因为静置数据 Bone::origin 也在模型空间，物理按「通道的骨姿态驱动模式 0」时用的是通道 + 实例变换。
    // ★ 票 30：通道的内容必须对**每一根**骨都是"本骨自己的本帧动画姿态" —— 物理的
    //   refresh_bone_poses()（bullet_physics_stepper.cpp）把通道整体当成骨骼当前姿态，模式 0 拿它摆刚体、
    //   模式 2 拿它对位置、报告（PhysicsBonePose）也直接从这份缓存取位置。任何一根骨在这里"缺了姿势"，
    //   物理看到的就不是那根骨的姿态。见 evaluate_pass 的注释与票 30 的实测。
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

    // 物理跑完之后：把通道里 physics_driven 的条目吃进来（模式 1/2 的结果）。
    // 这些骨骼的世界变换直接采用物理给的值；局部量按「父的世界」重新分解，供 collect() 与子骨使用。
    void apply_physics_pose() {
        const PoseChannel& channel = model.pose;
        if (!channel.aligned(bone_count)) return;
        bool any = false;
        for (std::size_t i = 0; i < bone_count; i++) {
            if (!channel.bones[i].physics_driven) continue;
            any = true;
            BoneState& st = state[i];
            st.has_physics_world = true;
            st.physics_world =
                mat4_from_trs(channel.bones[i].position, quat_normalize(quat_from_vec4(channel.bones[i].rotation)));
        }
        if (!any) return;
        update_all_globals();   // 物理写回的世界姿态会传递给子树（update_globals_from 认 has_physics_world）
        for (std::size_t i = 0; i < bone_count; i++) {
            if (!state[i].has_physics_world) continue;
            const BoneIndex p = parent[i];
            const Mat4 parent_world = p >= 0 ? state[static_cast<std::size_t>(p)].world : Mat4{};
            const Mat4 local =
                p >= 0 ? mat4_mul(mat4_inverse_rigid(parent_world), state[i].physics_world) : state[i].physics_world;
            state[i].local = local;
            state[i].translate = Vec3{local.m[3], local.m[7], local.m[11]};
            state[i].rotate = quat_from_mat4(local);
        }
    }

    // 求值结果（BonePose）。**唯一**把实例变换加进世界矩阵的地方（票 05）：
    // 内部（state[i].world / local / IK / 付与）全程是模型空间，输出的 world 才是场景世界。
    // 单位变换走「原样返回」这条短路，于是「没给 transform」与「给了单位 transform」逐位相同。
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
            pose.append_translate = state[i].append_translate;
            pose.append_rotate = state[i].append_rotate;
            pose.local = state[i].local;
            pose.world = identity ? state[i].world : mat4_mul(instance, state[i].world);
        }
    }
};

}  // namespace

SkeletonEvaluator::SkeletonEvaluator(PhysicsStepper* stepper, int substeps, std::string profile_name)
    : stepper_(stepper), substeps_(substeps > 0 ? substeps : 1), profile_(std::move(profile_name)) {}

// ADR-0009：显式指定起始帧（bake 从 --start 给）。负数与非显式设置一律不接受为"起始帧"，
// 因为时间轴帧号是非负整数（CONTEXT.md 的「时间轴」）。
void SkeletonEvaluator::set_start_frame(FrameIndex frame) {
    start_frame_ = frame < 0 ? 0 : frame;
    start_frame_explicit_ = true;
}

// 没有显式给起始帧时：本次求值的第一帧就是起始帧；求值到更小的帧号时跟着下调（物理世界会在那里重建）。
// 调用方（bake / dump_bones / export_abc / eval_probe）一律从自己的 start 开始逐帧求值，因此两者同值。
FrameIndex SkeletonEvaluator::resolve_start_frame(FrameIndex frame) {
    if (start_frame_ == kStartFrameAuto || (!start_frame_explicit_ && frame < start_frame_)) {
        start_frame_ = frame;
    }
    return start_frame_;
}

double SkeletonEvaluator::step_seconds() const {
    return 1.0 / (static_cast<double>(kTimelineFPS) * static_cast<double>(substeps_));
}

void SkeletonEvaluator::add_warning(const std::string& code, const std::string& message) {
    for (const EvalWarning& existing : warnings_) {
        if (existing.code == code) return;
    }
    warnings_.push_back(EvalWarning{code, message});
}

void SkeletonEvaluator::evaluate(Scene& scene, FrameIndex frame) {
    // bind 姿态：**第一次**求值之前抓一份只读副本（`Bone::origin` = 资产的静置原点）。
    // 票 11 之后那个字段在整条管线上只读（物理的结果走姿态通道），所以这份副本与「当场读 origin」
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
        char buffer[640];
        std::snprintf(buffer, sizeof(buffer),
                      "physics: no PhysicsStepper was supplied, so the physical world is not advanced "
                      "(profile '%s', %d substep(s), step_seconds=%.9g): physics driven bones stay at their "
                      "animated pose and deform-after-physics bones get no physical second deformation",
                      profile_.c_str(), substeps_, step_seconds());
        add_warning("eval.physics_not_advanced", buffer);
    }

    std::vector<Runtime> runtimes;
    runtimes.reserve(scene.models.size());
    for (ModelInstance& model : scene.models) runtimes.emplace_back(model, &warnings_);
    for (Runtime& runtime : runtimes) runtime.prepare_frame(frame);

    // 1) 动画 + 付与/付与親 + IK（物理之前那一遍）。
    //    ★ 票 30：这一遍算**每一根**骨（含 deform_after_physics 的）—— 它就是「本帧的动画姿态」，
    //    下一步要把它发布给物理。跳过标记骨会让通道里那根骨的位置退化成**父骨**的位置（证据与后果
    //    写在 evaluate_pass 的注释里）；标记只决定第二遍重算谁，见 3)。
    for (Runtime& runtime : runtimes) runtime.evaluate_pass(false);

    // 1b) 把「物理之前」的姿态发布到姿态通道：物理的模式 0（跟随骨骼）刚体按**动画姿态**摆位，
    //     而不是按静置姿态（票 11 的功能性修复）。每帧整体覆盖，通道不携带历史。
    //     票 30 之后这里对**每一根**骨都是"本骨自己的动画姿态"（此前 deform_after_physics 的骨在通道里
    //     是父骨的位置 —— 模式 2 的位置对齐与写回因此都拿到错的位置）。
    for (Runtime& runtime : runtimes) runtime.publish_pose(frame);

    // 2) 物理：按固定步长**逐子步**显式推进（ADR-0001；绝不让求解器自己累加时间）。
    //
    // ★ 起始帧例外（ADR-0009）★：起始帧内**不推进物理** —— 它的输出逐位等于该帧的 FK 姿态，物理从
    //   下一帧开始。所以 begin_frame 照常调用（世界要在这一帧建起来、模式 0 的刚体要摆好），但 substep
    //   一次都不调用（start_frame 由调用方显式给；没给时取本次求值的第一帧，见 resolve_start_frame）。
    const FrameIndex start_frame = is_start_frame(frame) ? start_frame_ : resolve_start_frame(frame);
    const bool advance_physics = (frame != start_frame);
    NullPhysicsStepper null_stepper;
    PhysicsStepper* stepper = stepper_ != nullptr ? stepper_ : &null_stepper;
    stepper->begin_frame(scene, frame);
    for (int substep = 0; advance_physics && substep < substeps_; substep++) {
        PhysicsStepContext context;
        context.frame = frame;
        context.substep_index = substep;
        context.substep_count = substeps_;
        context.step_seconds = step_seconds();
        stepper->substep(scene, context);
    }
    stepper->end_frame(scene, frame);

    // 3) 物理写回：模式 1/2 的结果落在姿态通道里，先把它吃进来（物理姿态胜过动画姿态），
    //    再做「物理之后」那一遍 —— deform_after_physics 的骨骼因此能看到第一遍算好的付与/IK，
    //    也能看到被物理驱动的父骨的最新世界变换。
    //    ★ 票 30：这一遍**只**重算 deform_after_physics 的骨（evaluate_pass(true)）。它重算的是这些骨的
    //    局部变换/世界矩阵，**不含**上面 1b 的"发布给物理"这一步 —— 起始帧不推进物理时它给出的就是
    //    1) 算好的动画姿态（ADR-0009 的逐位要求），物理写回过的骨则以物理写回的 world 为准。
    for (Runtime& runtime : runtimes) runtime.apply_physics_pose();
    for (Runtime& runtime : runtimes) runtime.evaluate_pass(true);

    // 4) 结果
    results_.resize(runtimes.size());
    for (std::size_t i = 0; i < runtimes.size(); i++) {
        results_[i].model_index = i;
        runtimes[i].collect(results_[i].bones);
        results_[i].morph_weights = runtimes[i].morph_weights;
        results_[i].skinned_positions.clear();
        results_[i].skinned_normals.clear();
    }
}

void SkeletonEvaluator::skin(const Scene& scene, std::size_t model_index) {
    if (model_index >= scene.models.size() || model_index >= results_.size()) return;
    ModelEvaluation& out = results_[model_index];
    const DeformSkeleton& skeleton = scene.models[model_index].skeleton;
    const bool have_bind =
        model_index < bind_origins_.size() && bind_origins_[model_index].size() == skeleton.bones.size();
    // 蒙皮矩阵 = 骨骼世界矩阵 × bind 逆（**不是**世界矩阵本身！）。
    // BonePose::world 是「绝对」骨骼矩阵（与 Blender 的 matrix_world、saba 的 GetGlobalTransform 同布局，
    // 票 04 的 oracle 就是这么对的），而 PMX 顶点在**模型空间**：所以必须先乘 bind 姿态的逆，
    // 否则每个顶点都会被自己的骨骼静置原点挪走。
    // 参考实现逐字可查：saba/src/Saba/Model/MMD/PMXModel.cpp:289
    //     m_transforms[i] = nodes[i]->GetGlobalTransform() * nodes[i]->GetInverseInitTransform();
    //   MMDNode.cpp:111 m_inverseInit = glm::inverse(m_global)（静置姿态），PMXModel.cpp:1000+ 用 m_transforms 蒙皮。
    // bind 姿态（本工程的约定）：旋转恒为单位（PMX 没有静置旋转），平移 = 骨骼的**绝对**原点 ——
    //   Bone::origin 本身就是模型空间的绝对坐标，所以 bind_world[i] = translate(origin_i)
    //   （「沿层级累加 (origin - parent_origin)」只是它的另一种写法，在 float32 里会多两次舍入；
    //    票 21 把那条路从仓库里删掉了，唯一实现是 skinning.h 的 bind_world_matrices()）。
    // 历史（票 07 t07b2 改正）：这里原来把 world 直接交出去，真资产 那份第三方模型见证 静置姿态实测**所有**
    //   顶点都被挪动（顶点数与位移统计按政策移除）。（历史触发点；见证已按政策移除，数字不可再生、不再作为判据。）
    // 票 21：bind 世界矩阵改成调用**唯一实现**（此前这段公式内联在这里，而 eval_probe 另有一份
    //   「沿骨链累加」的实现，两条在 single-leg-ik 上差 1.49e-08 —— 证据与成因见 skinning.h）。
    std::vector<Vec3> bind_origins;
    bind_origins.reserve(out.bones.size());
    for (std::size_t i = 0; i < out.bones.size(); i++) {
        // bind 用**抓下来的**静置原点（不是 scene 里那个可能已被物理覆盖的字段）；没有副本时退回它。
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
