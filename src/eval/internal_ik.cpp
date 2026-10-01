//   * **共线退化是刻意的零位移**：当某一节的 (末端 − 本节原点) 与 (目标 − 本节原点) 共线时，
//     不是「本次 IK 增量」—— 否则盒的语义会随初值漂移。
//     每一份刚导入、还没摆过的模型都拖不动（实测：直腿 + 该盒 + 可达目标 = 零位移、残差 0.476340204）。
//   而残差 0.23 这类数字必须能被表达式消费（把它压成退出码就丢了这个量）。
#include "eval/internal_ik.h"

#include <algorithm>
#include <cmath>
#include <cstdio>

namespace mmdm {
namespace {

constexpr float kDirectionEpsilon = 1.0e-7f;
constexpr float kAngleEpsilon = 1.0e-6f;
constexpr float kAxisEpsilon = 1.0e-12f;
constexpr float kConvergedDistance = 1.0e-5f;
constexpr float kBoxEpsilon = 1.0e-6f;

std::string text_number(float value) {
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%.9g", static_cast<double>(value));
    return buffer;
}

float clampf(float v, float lo, float hi);   // 定义在下面（这里先用）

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

Vec3 radians_to_degrees(const Vec3& radians) {
    const float scale = 180.0f / kPi;
    return Vec3{radians.x * scale, radians.y * scale, radians.z * scale};
}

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

bool is_descendant(const std::vector<BoneIndex>& parent, BoneIndex bone, BoneIndex ancestor) {
    if (bone == ancestor) return false;
    BoneIndex walk = parent[static_cast<std::size_t>(bone)];
    for (std::size_t step = 0; walk >= 0 && step <= parent.size(); step++) {
        if (walk == ancestor) return true;
        walk = parent[static_cast<std::size_t>(walk)];
    }
    return false;
}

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

// 位置绕 pivot 转，旋转前乘。**没有列在 subtree 里的骨一个字节都不动** ——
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

    //   * 调用方注入的初值（initial）本身**绝不参与夹取**：它只是起点，改它就是静默改作者写的姿势；
    //   * 起点本来就在盒外这件事**一个字都不许省**：warning + result.initial_outside_limit + 逐节标志。
    // 而静置姿态的膝角就是 0 度 —— (a) 之下「刚导入、还没摆过的模型」每一帧都零位移、拖不动，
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

    std::vector<IkBoneTransform> best = world;
    float best_distance = initial_distance;
    int iterations_used = 0;
    for (int iteration = 0; iteration < constraint.iteration_count; iteration++) {
        iterations_used = iteration + 1;
        bool any_rotation = false;
        for (std::size_t k = constraint.links.size(); k-- > 0;) {
            const BoneIndex bone = constraint.links[k].bone;
            if (bone == constraint.end_bone) continue;   // 本节就是末端时方向向量退化为 0（saba 同样跳过）
            const Vec3 origin = world[static_cast<std::size_t>(bone)].position;
            const Vec3 v1 = world[end_index].position - origin;
            const Vec3 v2 = result.goal - origin;
            if (length(v1) < kDirectionEpsilon || length(v2) < kDirectionEpsilon) continue;
            const Vec3 n1 = normalize(v1);
            const Vec3 n2 = normalize(v2);
            //   会把 cosθ 舍成 1、acos 直接返回 0 ⇒ 解算卡在残差 ~1e-4 的假不动点上。实测（本样机的腿链、
            const Vec3 axis = cross(n1, n2);
            const float axis_length = length(axis);
            const float angle = std::atan2(axis_length, clampf(dot(n1, n2), -1.0f, 1.0f));
            if (angle < kAngleEpsilon) continue;
            if (axis_length < kAxisEpsilon) continue;   // 共线：一阶信息退化 ⇒ 刻意不转
            rotate_subtree(world, states[k].subtree, bone, quat_from_axis_angle(axis * (1.0f / axis_length), angle));
            any_rotation = true;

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
