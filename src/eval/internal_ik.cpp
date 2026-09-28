// 内部 IK 求解器（票 07）：CCD + 逐节限位盒，初值由调用方注入，返回残差。
//
// 算法与「为什么这么选」：
//   * 迭代式 CCD（从末端往根部逐节「瞄准」），**不是** MMD 的 SolvePlane 单轴路径，也不复刻
//     saba 的镜像空间 —— 我们的求解器不需要与 MMD 一致（ADR-0010：消费者只播 FK、从不解算 IK）。
//   * **共线退化是刻意的零位移**：当某一节的 (末端 − 本节原点) 与 (目标 − 本节原点) 共线时，
//     cross 长度为 0、夹角为 0，一阶信息根本不存在 ⇒ 本轮不转。两节腿笔直朝下、目标在正下方时，
//     两节都退化 ⇒ 整个求解零位移。这不是「解错了」，是刻意的行为，写成会失败的断言
//     （tests/test_30_internal_ik.py 的 test_collinear_goal_gives_zero_displacement_and_residual_0_07）。
//   * 每轮记最好的一轮、收尾回退到它（与 saba 的 MMDIkSolver::Solve 同一种收尾）：限位夹取之后
//     CCD 可能来回摆，取最好的一轮让结果是确定的。
//   * 限位盒夹的是这一节的**总局部旋转**的 XYZ 欧拉角（与 saba 的
//     glm::clamp(rotXYZ, limitMin, limitMax) 同一个意思，见 skeleton_evaluator.cpp:355-371），
//     不是「本次 IK 增量」—— 否则盒的语义会随初值漂移。
//   * **盒只约束解，不约束输入**（tech lead 裁决 1 = 语义 (c)）：调用方注入的 initial 逐位不改写；
//     夹取只发生在迭代里（每节旋转之后），并且夹取量累加进 clamp_radians 供逐节报告；
//     初值本来就在盒外时照实记录（initial_outside_limit + 警告）但**照样解**。
//     为什么不能「盒外就拒绝解算」：PMX 的膝限位典型是 [-180,-0.5] 度而静置膝角是 0 度，那样一来
//     每一份刚导入、还没摆过的模型都拖不动（实测：直腿 + 该盒 + 可达目标 = 零位移、残差 0.476340204）。
//
// 与模型自带 IK 的关系（**两条路分开**）：本文件不 include 求值器、不读 Bone::ik、不碰姿态通道。
// 模型自带 IK 仍走 skeleton_evaluator.cpp 的 solve_ik_for（MMD 语义、逐帧无状态）。
//
// rc 语义（票 07 的裁决，理由写在这里）：
//   * 不可达 / 共线奇异 / 初值在盒外 = **有信息的结果**（残差就是判定量）⇒ 返回 true、rc=0，
//     但算子必须把它们以可判定的文本打进 stdout；
//   * 只有参数/骨架非法（链不是「根→末端」的有序链、初值长度不符、迭代数 < 1、下标越界）
//     才是「跑不了」⇒ 返回 false（算子 rc=1）。
//   为什么不让不可达变成 rc≠0：GUI 与脚本需要把「没有解」与「求解器跑不了」分开处理，
//   而残差 0.23 这类数字必须能被表达式消费（把它压成退出码就丢了这个量）。
#include "eval/internal_ik.h"

#include <algorithm>
#include <cmath>
#include <cstdio>

namespace mmdm {
namespace {

// 与求值器同一个量级的方向/角度阈值（skeleton_evaluator.cpp:30-31），便于两条路的日志能对读。
constexpr float kDirectionEpsilon = 1.0e-7f;
constexpr float kAngleEpsilon = 1.0e-6f;
constexpr float kAxisEpsilon = 1.0e-12f;
// 残差小到这个量级就认为收敛（MMD 单位下 1e-5 ≈ 8e-7 mm）。实测：本样机的两节腿从静置或扭转 35 度的
// 初值出发都收敛到 4.4e-06 量级（换 atan2 算角度之前会卡在 1.2e-04 的假固定点上，见下面的注释）。
constexpr float kConvergedDistance = 1.0e-5f;
// 盒内判定容差（弧度，≈5.7e-5 度）：只为了不把「恰好等于边界」判成盒外。
constexpr float kBoxEpsilon = 1.0e-6f;

// 消息里的数字一律 %.9g（票 07 要求把实测值原样带进日志；std::to_string 只有 6 位小数，会掩盖 0.23 这种量级的真值）。
std::string text_number(float value) {
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%.9g", static_cast<double>(value));
    return buffer;
}

float clampf(float v, float lo, float hi);   // 定义在下面（这里先用）

// 一个构型里有多少节与目标共线（cross 恰好为 0 ⇒ 一阶信息退化 ⇒ CCD 转不动）。
// 判定用**最终**构型：把弯的链解成「笔直指向目标」也是一条正路（实测：初值 knee=-40 度、
// 目标正下方 0.45 ⇒ 链被拉到笔直、残差 0.220000 = 0.67-0.45 后停滞），那同样是共线停滞。
int count_collinear_links(const std::vector<IkBoneTransform>& world, const IkConstraint& constraint,
                          std::size_t end_index, const Vec3& goal) {
    int collinear = 0;
    for (std::size_t k = 0; k < constraint.links.size(); k++) {
        const Vec3 origin = world[static_cast<std::size_t>(constraint.links[k].bone)].position;
        const Vec3 v1 = world[end_index].position - origin;
        const Vec3 v2 = goal - origin;
        if (length(v1) < kDirectionEpsilon || length(v2) < kDirectionEpsilon) {
            ++collinear;
            continue;
        }
        // 判定门槛与解算里「转不动」的那条**必须同一个**（kAngleEpsilon，用 atan2 算角度）：
        // 不然会出现「解算停了但分类说不是共线」的自相矛盾（cross < 1e-12 太严，1e-6 弧度的偏差就不算共线）。
        const Vec3 n1 = normalize(v1);
        const Vec3 n2 = normalize(v2);
        const float angle = std::atan2(length(cross(n1, n2)), clampf(dot(n1, n2), -1.0f, 1.0f));
        if (angle < kAngleEpsilon) ++collinear;
    }
    return collinear;
}

float no_negative_zero(float v) { return v == 0.0f ? 0.0f : v; }
Vec3 clean(const Vec3& v) { return Vec3{no_negative_zero(v.x), no_negative_zero(v.y), no_negative_zero(v.z)}; }

bool same_bits(const Vec3& a, const Vec3& b) { return a.x == b.x && a.y == b.y && a.z == b.z; }
bool same_bits(const Quat& a, const Quat& b) {
    return a.x == b.x && a.y == b.y && a.z == b.z && a.w == b.w;
}

float clampf(float v, float lo, float hi) { return std::fmax(lo, std::fmin(hi, v)); }

float distance_between(const Vec3& a, const Vec3& b) { return length(a - b); }

// 两个旋转之间的测地角（四元数双覆盖：取 |dot|）。
float angle_between_rotations(const Quat& a, const Quat& b) {
    const float d = clampf(std::fabs(a.x * b.x + a.y * b.y + a.z * b.z + a.w * b.w), 0.0f, 1.0f);
    return 2.0f * std::acos(d);
}

Vec3 clamp_into_box(const Vec3& euler, const IkLinkLimit& limit) {
    return Vec3{clampf(euler.x, limit.lower.x, limit.upper.x), clampf(euler.y, limit.lower.y, limit.upper.y),
                clampf(euler.z, limit.lower.z, limit.upper.z)};
}

bool inside_box(const Vec3& euler, const IkLinkLimit& limit) {
    return euler.x >= limit.lower.x - kBoxEpsilon && euler.x <= limit.upper.x + kBoxEpsilon &&
           euler.y >= limit.lower.y - kBoxEpsilon && euler.y <= limit.upper.y + kBoxEpsilon &&
           euler.z >= limit.lower.z - kBoxEpsilon && euler.z <= limit.upper.z + kBoxEpsilon;
}

// 「盒外」的量（弧度，逐轴的正数）：warning 里要给出数字，不能只说「超出」。
Vec3 outside_distance(const Vec3& euler, const IkLinkLimit& limit) {
    return Vec3{std::fmax(0.0f, std::fmax(limit.lower.x - euler.x, euler.x - limit.upper.x)),
                std::fmax(0.0f, std::fmax(limit.lower.y - euler.y, euler.y - limit.upper.y)),
                std::fmax(0.0f, std::fmax(limit.lower.z - euler.z, euler.z - limit.upper.z))};
}

std::string vec_text(const Vec3& v, const char* format = "%.9g,%.9g,%.9g") {
    char buffer[160];
    std::snprintf(buffer, sizeof(buffer), format, static_cast<double>(v.x), static_cast<double>(v.y),
                  static_cast<double>(v.z));
    return buffer;
}

// 弧度 → 度（只给日志/警告用；解算内部一律弧度）。
Vec3 radians_to_degrees(const Vec3& radians) {
    const float scale = 180.0f / kPi;
    return Vec3{radians.x * scale, radians.y * scale, radians.z * scale};
}

// 盒的文本用**度**（写给人看：PMX 里的角度限制也是给度数的 UI 用的）。
std::string box_text(const IkLinkLimit& limit) {
    char buffer[192];
    std::snprintf(buffer, sizeof(buffer), "degrees [%.6g,%.6g]x[%.6g,%.6g]x[%.6g,%.6g]",
                  static_cast<double>(limit.lower.x) * 180.0 / static_cast<double>(kPi),
                  static_cast<double>(limit.upper.x) * 180.0 / static_cast<double>(kPi),
                  static_cast<double>(limit.lower.y) * 180.0 / static_cast<double>(kPi),
                  static_cast<double>(limit.upper.y) * 180.0 / static_cast<double>(kPi),
                  static_cast<double>(limit.lower.z) * 180.0 / static_cast<double>(kPi),
                  static_cast<double>(limit.upper.z) * 180.0 / static_cast<double>(kPi));
    return buffer;
}

std::string bone_label(const SkeletonLike& skeleton, BoneIndex bone) {
    const std::string& name = skeleton.bones[static_cast<std::size_t>(bone)].name;
    return "'" + (name.empty() ? std::string("(unnamed)") : name) + "' (index " + std::to_string(bone) + ")";
}

// 父子层级：越界/自环/成环一律当根（与 skeleton_evaluator.cpp:116-138 同一套防御，
// 畸变骨架不能把求解器挂死）。
void build_hierarchy(const SkeletonLike& skeleton, std::vector<BoneIndex>& parent,
                     std::vector<std::vector<BoneIndex>>& children) {
    const std::size_t count = skeleton.bones.size();
    parent.assign(count, -1);
    children.assign(count, {});
    for (std::size_t i = 0; i < count; i++) {
        const BoneIndex p = skeleton.bones[i].parent;
        if (p < 0 || static_cast<std::size_t>(p) >= count || static_cast<std::size_t>(p) == i) continue;
        bool loop = false;
        BoneIndex walk = p;
        for (std::size_t step = 0; step <= count; step++) {
            if (walk == static_cast<BoneIndex>(i)) {
                loop = true;
                break;
            }
            const BoneIndex next = skeleton.bones[static_cast<std::size_t>(walk)].parent;
            if (next < 0 || static_cast<std::size_t>(next) >= count || next == walk) break;
            walk = next;
        }
        if (loop) continue;
        parent[i] = p;
    }
    for (std::size_t i = 0; i < count; i++) {
        if (parent[i] >= 0) children[static_cast<std::size_t>(parent[i])].push_back(static_cast<BoneIndex>(i));
    }
}

// bone 是不是 ancestor 的**严格**子孙（沿 (sanitized) 父链向上找）。
bool is_descendant(const std::vector<BoneIndex>& parent, BoneIndex bone, BoneIndex ancestor) {
    if (bone == ancestor) return false;
    BoneIndex walk = parent[static_cast<std::size_t>(bone)];
    for (std::size_t step = 0; walk >= 0 && step <= parent.size(); step++) {
        if (walk == ancestor) return true;
        walk = parent[static_cast<std::size_t>(walk)];
    }
    return false;
}

// 某根骨及其全部子孙（顺序稳定：先自己、再按下标序的子孙）。
void collect_subtree(BoneIndex root, const std::vector<std::vector<BoneIndex>>& children,
                     std::vector<BoneIndex>& out) {
    out.clear();
    std::vector<BoneIndex> stack{root};
    while (!stack.empty()) {
        const BoneIndex bone = stack.back();
        stack.pop_back();
        out.push_back(bone);
        const std::vector<BoneIndex>& kids = children[static_cast<std::size_t>(bone)];
        for (std::size_t i = kids.size(); i-- > 0;) stack.push_back(kids[i]);
    }
}

// 本节的**总局部旋转**（相对父的世界旋转；父不存在时就是自己的世界旋转）。
Quat local_rotation(const std::vector<IkBoneTransform>& world, const std::vector<BoneIndex>& parent,
                    BoneIndex bone) {
    const BoneIndex p = parent[static_cast<std::size_t>(bone)];
    const Quat& own = world[static_cast<std::size_t>(bone)].rotation;
    if (p < 0) return own;
    return quat_mul(quat_conjugate(world[static_cast<std::size_t>(p)].rotation), own);
}

Quat parent_rotation(const std::vector<IkBoneTransform>& world, const std::vector<BoneIndex>& parent,
                     BoneIndex bone) {
    const BoneIndex p = parent[static_cast<std::size_t>(bone)];
    return p < 0 ? Quat{} : world[static_cast<std::size_t>(p)].rotation;
}

// 把 subtree 里的每一根骨（含 root 自己）绕 root 的世界原点刚性旋转 delta：
// 位置绕 pivot 转，旋转前乘。**没有列在 subtree 里的骨一个字节都不动** ——
// 「零位移」这条断言靠的就是这个（以及收尾时把 best 整份复制回来）。
void rotate_subtree(std::vector<IkBoneTransform>& world, const std::vector<BoneIndex>& subtree, BoneIndex root,
                    const Quat& delta) {
    const Vec3 pivot = world[static_cast<std::size_t>(root)].position;
    for (BoneIndex index : subtree) {
        IkBoneTransform& bone = world[static_cast<std::size_t>(index)];
        bone.position = pivot + quat_rotate(delta, bone.position - pivot);
        bone.rotation = quat_normalize(quat_mul(delta, bone.rotation));
    }
}

}  // namespace

const char* ik_solve_outcome_name(IkSolveOutcome outcome) {
    switch (outcome) {
        case IkSolveOutcome::kConverged: return "converged";
        case IkSolveOutcome::kUnreachable: return "unreachable";
        case IkSolveOutcome::kSingularCollinear: return "singular_collinear";
        case IkSolveOutcome::kStalled: return "stalled";
        case IkSolveOutcome::kInvalid: return "invalid";
    }
    return "invalid";
}

bool solve_internal_ik(const SkeletonLike& skeleton, const IkConstraint& constraint,
                       const std::vector<IkBoneTransform>& initial, IkSolveResult& result) {
    result = IkSolveResult{};
    result.zero_displacement = true;
    // 「跑不了」的那条路也要能打印：先把初值与逐节的骨下标放好，校验失败时算子照样能逐节打日志
    // （历史事故：链非法时 result.links 是空的，算子按下标取值 -> ACCESS_VIOLATION 0xC0000005）。
    result.bones = initial;
    result.links.resize(constraint.links.size());
    for (std::size_t k = 0; k < constraint.links.size(); k++) result.links[k].bone = constraint.links[k].bone;

    const std::size_t bone_count = skeleton.bones.size();
    const auto invalid = [&result](const std::string& message) {
        result.ok = false;
        result.outcome = IkSolveOutcome::kInvalid;
        result.warnings.push_back(IkSolveWarning{"internal_ik.invalid_constraint", message});
        return false;
    };

    // ---- 参数与骨架校验（跑不了的情形，一律返回 false）----
    if (initial.size() != bone_count) {
        return invalid("the initial pose has " + std::to_string(initial.size()) + " bones but the skeleton has " +
                       std::to_string(bone_count) +
                       ": the initial value must be one world transform per bone, in skeleton index order");
    }
    if (constraint.links.empty()) {
        return invalid("the constraint has an empty chain: an internal IK constraint needs at least one link, "
                       "otherwise there is nothing to solve and the goal is unreachable by construction");
    }
    if (constraint.iteration_count < 1) {
        return invalid("iteration_count is " + std::to_string(constraint.iteration_count) +
                       ": it must be >= 1 (zero iterations would silently return the initial value and call it a "
                       "result)");
    }
    if (constraint.end_bone < 0 || static_cast<std::size_t>(constraint.end_bone) >= bone_count) {
        return invalid("the end bone index (" + std::to_string(constraint.end_bone) +
                       ") is not in this model (bones " + std::to_string(bone_count) + ")");
    }
    if (constraint.has_goal_bone() && static_cast<std::size_t>(constraint.goal_bone) >= bone_count) {
        return invalid("the goal bone index (" + std::to_string(constraint.goal_bone) + ") is not in this model");
    }
    for (std::size_t k = 0; k < constraint.links.size(); k++) {
        const BoneIndex bone = constraint.links[k].bone;
        if (bone < 0 || static_cast<std::size_t>(bone) >= bone_count) {
            return invalid("chain link " + std::to_string(k) + " has bone index " + std::to_string(bone) +
                           ", which is not in this model");
        }
    }

    std::vector<BoneIndex> parent;
    std::vector<std::vector<BoneIndex>> children;
    build_hierarchy(skeleton, parent, children);

    for (std::size_t k = 1; k < constraint.links.size(); k++) {
        if (!is_descendant(parent, constraint.links[k].bone, constraint.links[k - 1].bone)) {
            return invalid("the chain must be ordered root -> tip: link " + std::to_string(k) + " " +
                           bone_label(skeleton, constraint.links[k].bone) + " is not a descendant of link " +
                           std::to_string(k - 1) + " " + bone_label(skeleton, constraint.links[k - 1].bone));
        }
    }
    if (!is_descendant(parent, constraint.end_bone, constraint.links.back().bone) &&
        constraint.end_bone != constraint.links.back().bone) {
        return invalid("the end bone " + bone_label(skeleton, constraint.end_bone) +
                       " is neither the last chain link nor a descendant of it: rotating the chain could not move "
                       "the end at all");
    }

    // ---- 初值与目标 ----
    result.bones = initial;   // 逐位复制：零位移时交出来的就是这一份
    std::vector<IkBoneTransform>& world = result.bones;

    const std::size_t end_index = static_cast<std::size_t>(constraint.end_bone);
    if (constraint.has_goal_bone()) {
        result.goal = initial[static_cast<std::size_t>(constraint.goal_bone)].position;
    } else {
        result.goal = constraint.goal_position;
    }

    float chain_length = 0.0f;
    for (std::size_t k = 1; k < constraint.links.size(); k++) {
        chain_length += distance_between(world[static_cast<std::size_t>(constraint.links[k].bone)].position,
                                         world[static_cast<std::size_t>(constraint.links[k - 1].bone)].position);
    }
    chain_length += distance_between(world[end_index].position,
                                     world[static_cast<std::size_t>(constraint.links.back().bone)].position);
    result.chain_length = chain_length;
    result.root_position = world[static_cast<std::size_t>(constraint.links.front().bone)].position;
    result.root_to_goal = distance_between(result.goal, result.root_position);

    // ---- 逐节的初值欧拉角 + 限位盒预检 ----
    struct LinkState {
        std::vector<BoneIndex> subtree;
        Quat initial_local;
        Vec3 euler;          // 夹取用的「上一次欧拉角」（万向锁消歧），初值是初值自己
    };
    std::vector<LinkState> states(constraint.links.size());
    result.links.resize(constraint.links.size());
    bool outside_any = false;
    for (std::size_t k = 0; k < constraint.links.size(); k++) {
        const BoneIndex bone = constraint.links[k].bone;
        collect_subtree(bone, children, states[k].subtree);
        states[k].initial_local = quat_normalize(local_rotation(world, parent, bone));
        states[k].euler = clean(euler_xyz_from_quat(states[k].initial_local, Vec3{}));
        IkLinkSolution& solution = result.links[k];
        solution.bone = bone;
        solution.initial_euler = states[k].euler;
        solution.final_euler = states[k].euler;
        solution.initial_outside_limit =
            constraint.links[k].limit.enabled && !inside_box(states[k].euler, constraint.links[k].limit);
        outside_any = outside_any || solution.initial_outside_limit;
    }

    result.end_position = world[end_index].position;
    const float initial_distance = distance_between(result.end_position, result.goal);

    // ---- 初值落在盒外：**照实记录**，但照样解 ----
    //
    // 语义（票 07 第 5 条 + tech lead 裁决 1 = (c)）：限位盒是**解算的约束**，不是**输入的合法性前提**。
    //   * 调用方注入的初值（initial）本身**绝不参与夹取**：它只是起点，改它就是静默改作者写的姿势；
    //   * 解算里（下面的迭代）每节的旋转被夹进盒内 ⇒ 「解」必须落在盒内；
    //   * 起点本来就在盒外这件事**一个字都不许省**：warning + result.initial_outside_limit + 逐节标志。
    // 为什么不能反过来（旧语义 (a)：盒外就拒绝解算）：PMX 的膝限位典型是 [-180,-0.5] 度，**不含 0 度**，
    // 而静置姿态的膝角就是 0 度 —— (a) 之下「刚导入、还没摆过的模型」每一帧都零位移、拖不动，
    // 票 08/19 的「以该帧源 FK 姿态为初值、拖拽时姿态连续变化」会变成功能不存在。
    if (outside_any) {
        result.initial_outside_limit = true;
        std::string detail;
        for (std::size_t k = 0; k < constraint.links.size(); k++) {
            if (!result.links[k].initial_outside_limit) continue;
            const IkLinkLimit& limit = constraint.links[k].limit;
            const Vec3 out = outside_distance(states[k].euler, limit);
            detail += (detail.empty() ? "" : "; ") + bone_label(skeleton, constraint.links[k].bone) +
                      " initial euler " + vec_text(radians_to_degrees(states[k].euler), "%.6g,%.6g,%.6g") +
                      " deg (= " + vec_text(states[k].euler) + " rad) is outside the box " + box_text(limit) +
                      " (axis excess " + vec_text(radians_to_degrees(out), "%.6g,%.6g,%.6g") + " deg)";
        }
        result.warnings.push_back(IkSolveWarning{
            "internal_ik.initial_outside_limit",
            "the injected initial value (the FK pose) is outside a limit box: " + detail +
                ". This is RECORDED, not repaired: the injected pose is never rewritten (an FK pose outside the "
                "box is a legal, playable state), and the solve still runs so that the solution itself is clamped "
                "into the box by the iterations"});
    }

    const int initial_collinear_links = count_collinear_links(world, constraint, end_index, result.goal);

    // ---- CCD ----
    std::vector<IkBoneTransform> best = world;
    float best_distance = initial_distance;
    int iterations_used = 0;
    for (int iteration = 0; iteration < constraint.iteration_count; iteration++) {
        iterations_used = iteration + 1;
        bool any_rotation = false;
        // 从末端那节往根部扫（CCD 惯例：先把最近的一节对准目标，再往上走）。
        for (std::size_t k = constraint.links.size(); k-- > 0;) {
            const BoneIndex bone = constraint.links[k].bone;
            if (bone == constraint.end_bone) continue;   // 本节就是末端时方向向量退化为 0（saba 同样跳过）
            const Vec3 origin = world[static_cast<std::size_t>(bone)].position;
            const Vec3 v1 = world[end_index].position - origin;
            const Vec3 v2 = result.goal - origin;
            if (length(v1) < kDirectionEpsilon || length(v2) < kDirectionEpsilon) continue;
            const Vec3 n1 = normalize(v1);
            const Vec3 n2 = normalize(v2);
            // ★ 角度用 atan2(|cross|, dot) 算，**不能**用 acos(dot)：float32 的 acos 在 θ < ~1.5e-4 弧度处
            //   会把 cosθ 舍成 1、acos 直接返回 0 ⇒ 解算卡在残差 ~1e-4 的假不动点上。实测（本样机的腿链、
            //   目标 (0.5,0.45,0.3)、初值静置）：acos 版本残差卡在 1.22489466e-04 且任何迭代数都无改善；
            //   换成 atan2 后同一目标是 1e-7 量级。共线时 cross 恰好为 0 ⇒ atan2 同样给 0，
            //   所以票面要求的「共线零位移」行为**不变**。
            const Vec3 axis = cross(n1, n2);
            const float axis_length = length(axis);
            const float angle = std::atan2(axis_length, clampf(dot(n1, n2), -1.0f, 1.0f));
            if (angle < kAngleEpsilon) continue;
            if (axis_length < kAxisEpsilon) continue;   // 共线：一阶信息退化 ⇒ 刻意不转
            rotate_subtree(world, states[k].subtree, bone, quat_from_axis_angle(axis * (1.0f / axis_length), angle));
            any_rotation = true;

            // 限位盒**只在解算里生效**：夹的是本节的总局部旋转（与 saba 的 glm::clamp 同义）。
            const IkLinkLimit& limit = constraint.links[k].limit;
            if (!limit.enabled) continue;
            const Vec3 euler = clean(euler_xyz_from_quat(quat_normalize(local_rotation(world, parent, bone)),
                                                        states[k].euler));
            const Vec3 clamped = clean(clamp_into_box(euler, limit));
            if (!same_bits(clamped, euler)) {
                const Quat target_world =
                    quat_normalize(quat_mul(parent_rotation(world, parent, bone), quat_from_euler_xyz(clamped)));
                const Quat correction =
                    quat_mul(target_world, quat_conjugate(world[static_cast<std::size_t>(bone)].rotation));
                rotate_subtree(world, states[k].subtree, bone, correction);
                result.links[k].clamped = true;
                // 夹取量（累计）：每次夹取的**修正旋转角**（弧度）。逐节记账是裁决 1 要求的
                // 「逐节报告 clamped 与夹取量」，也是票 09 判断「这条链被盒子顶住多少」的依据。
                result.links[k].clamp_radians += angle_between_rotations(Quat{}, correction);
            }
            states[k].euler = clamped;
        }
        const float distance = distance_between(world[end_index].position, result.goal);
        if (distance < best_distance) {
            best_distance = distance;
            best = world;
        }
        if (best_distance <= kConvergedDistance) break;
        if (!any_rotation) break;   // 一步都没动 ⇒ 停滞（共线等）
    }
    world = best;   // 收尾回退到最好的一轮（与 saba 的收尾同一种做法）

    result.iterations_used = iterations_used;
    result.end_position = world[end_index].position;
    result.residual = distance_between(result.end_position, result.goal);

    // 「零位移」是**逐位**判定：任何一根骨的位置或旋转与初值不同就置 moved。
    for (std::size_t i = 0; i < bone_count; i++) {
        if (!same_bits(world[i].position, initial[i].position) || !same_bits(world[i].rotation, initial[i].rotation)) {
            result.moved = true;
            break;
        }
    }
    result.zero_displacement = !result.moved;
    const int final_collinear_links = count_collinear_links(world, constraint, end_index, result.goal);

    for (std::size_t k = 0; k < constraint.links.size(); k++) {
        const BoneIndex bone = constraint.links[k].bone;
        const Quat final_local = quat_normalize(local_rotation(world, parent, bone));
        result.links[k].final_local = final_local;   // 票 09 要靠它把解写回 FK
        result.links[k].angle_radians = angle_between_rotations(states[k].initial_local, final_local);
        result.links[k].final_euler = clean(euler_xyz_from_quat(final_local, result.links[k].initial_euler));
    }

    // ---- 分类（可判定的文本见 ik_solve_outcome_name）----
    // 顺序就是裁决的顺序：先看残差（收敛），再看几何可达性（不可达是**无解**），最后才看是不是停在共线构型上。
    // 「共线」必须排在「可达」之后：链笔直朝下、目标正下方 0.90 时两者都成立，而那个残差 0.230000 的含义是
    // 「目标根本够不到」（0.90 > 0.67），不是「一阶信息退化」。
    if (result.residual <= kConvergedDistance) {
        result.outcome = IkSolveOutcome::kConverged;
    } else if (result.root_to_goal > result.chain_length + kConvergedDistance) {
        result.outcome = IkSolveOutcome::kUnreachable;
        result.warnings.push_back(IkSolveWarning{
            "internal_ik.unreachable",
            "the goal is outside the reachable set: chain root to goal " + text_number(result.root_to_goal) +
                " exceeds the chain length " + text_number(result.chain_length) + " by " +
                text_number(result.root_to_goal - result.chain_length) + ". The residual " +
                text_number(result.residual) +
                " is the geometric lower bound, not a solver failure; move the goal closer than the chain length "
                "to get a solution"});
    } else if (final_collinear_links == static_cast<int>(constraint.links.size())) {
        // 共线停滞：目标在可达集内，但解出来的（或初值就是的）构型里每一节都与目标共线（cross 恰好 0）。
        result.outcome = IkSolveOutcome::kSingularCollinear;
        result.warnings.push_back(IkSolveWarning{
            "internal_ik.singular_collinear",
            "singular collinear configuration: the goal IS inside the reachable set (chain root to goal " +
                text_number(result.root_to_goal) + " <= chain length " + text_number(result.chain_length) +
                ") but every chain link is collinear with the goal (cross length exactly 0), so the first order "
                "information is degenerate and CCD cannot leave the line. This is DELIBERATE, not a wrong answer: "
                "zero displacement = " + std::string(result.zero_displacement ? "true" : "false") +
                ", residual " + text_number(result.residual) + " (= |chain length - root to goal| when the chain is "
                "straight and aimed), iterations used " + std::to_string(iterations_used) +
                (initial_collinear_links == static_cast<int>(constraint.links.size())
                     ? std::string("; the injected initial value was already collinear")
                     : std::string("; the solver pulled the chain into the collinear configuration")) +
                ". Give the initial value a non-collinear link rotation (or a goal off the line) to get a solution"});
    } else {
        result.outcome = IkSolveOutcome::kStalled;
        result.warnings.push_back(IkSolveWarning{
            "internal_ik.stalled",
            "the solver stopped without converging: residual " + text_number(result.residual) + " after " +
                std::to_string(iterations_used) + " iteration(s) for a chain root to goal distance " +
                text_number(result.root_to_goal) + " (chain length " + text_number(result.chain_length) +
                ", moved = " + std::string(result.moved ? "true" : "false") +
                "): every remaining step was rejected as degenerate or clamped by a limit box, so this is a local "
                "stop rather than a solution. Residual is the measurement to consume"});
    }

    result.ok = true;
    return true;
}

}  // namespace mmdm
