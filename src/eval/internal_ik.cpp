#include "eval/internal_ik.h"

#include "core/env.h"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <memory>
#include <mutex>

namespace mmdm {

const char *ik_goal_kind_name(IkGoalKind kind) {
    switch (kind) {
    case IkGoalKind::kBone:
        return "bone";
    case IkGoalKind::kController:
        return "controller";
    case IkGoalKind::kPoint:
        return "point";
    }
    return "bone";
}

namespace {

std::atomic<long long> hierarchy_builds{0};
std::atomic<long long> pose_copies{0};

constexpr std::size_t kHierarchyEntries = 8;

constexpr float kDirectionEpsilon = 1.0e-7f;
constexpr float kAngleEpsilon = 1.0e-6f;
constexpr float kAxisEpsilon = 1.0e-12f;
constexpr float kConvergedDistance = 1.0e-5f;
constexpr float kBoxEpsilon = 1.0e-6f;
//  可达环带的内圈要离边界一个收敛容差量级：夹到内边界本身会退化，两节骨共线反向，
//  转向那一步按角容限直接返回，末端留在离目标两个前臂长的地方，折叠的重放守卫照样拒。
constexpr float kReachableBandMargin = kConvergedDistance;

std::string text_number(float value) {
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%.9g", static_cast<double>(value));
    return buffer;
}

float clampf(float v, float lo, float hi);

int count_collinear_links(const std::vector<IkBoneTransform> &world, const IkConstraint &constraint,
                          std::size_t end_index, const Vec3 &goal) {
    int collinear = 0;
    for (std::size_t k = 0; k < constraint.links.size(); k++) {
        const Vec3 origin = world[static_cast<std::size_t>(constraint.links[k].bone)].position;
        const Vec3 v1 = world[end_index].position - origin;
        const Vec3 v2 = goal - origin;
        if (length(v1) < kDirectionEpsilon || length(v2) < kDirectionEpsilon) {
            ++collinear;
            continue;
        }
        const Vec3 n1 = normalize(v1);
        const Vec3 n2 = normalize(v2);
        const float angle = std::atan2(length(cross(n1, n2)), clampf(dot(n1, n2), -1.0f, 1.0f));
        if (angle < kAngleEpsilon)
            ++collinear;
    }
    return collinear;
}

float no_negative_zero(float v) { return v == 0.0f ? 0.0f : v; }
Vec3 clean(const Vec3 &v) { return Vec3{no_negative_zero(v.x), no_negative_zero(v.y), no_negative_zero(v.z)}; }

bool same_bits(const Vec3 &a, const Vec3 &b) { return a.x == b.x && a.y == b.y && a.z == b.z; }
bool same_bits(const Quat &a, const Quat &b) { return a.x == b.x && a.y == b.y && a.z == b.z && a.w == b.w; }

float clampf(float v, float lo, float hi) { return std::fmax(lo, std::fmin(hi, v)); }

float distance_between(const Vec3 &a, const Vec3 &b) { return length(a - b); }

float angle_between_rotations(const Quat &a, const Quat &b) {
    const float d = clampf(std::fabs(a.x * b.x + a.y * b.y + a.z * b.z + a.w * b.w), 0.0f, 1.0f);
    return 2.0f * std::acos(d);
}

Vec3 clamp_into_box(const Vec3 &euler, const IkLinkLimit &limit) {
    return Vec3{clampf(euler.x, limit.lower.x, limit.upper.x), clampf(euler.y, limit.lower.y, limit.upper.y),
                clampf(euler.z, limit.lower.z, limit.upper.z)};
}

bool inside_box(const Vec3 &euler, const IkLinkLimit &limit) {
    return euler.x >= limit.lower.x - kBoxEpsilon && euler.x <= limit.upper.x + kBoxEpsilon &&
           euler.y >= limit.lower.y - kBoxEpsilon && euler.y <= limit.upper.y + kBoxEpsilon &&
           euler.z >= limit.lower.z - kBoxEpsilon && euler.z <= limit.upper.z + kBoxEpsilon;
}

Vec3 outside_distance(const Vec3 &euler, const IkLinkLimit &limit) {
    return Vec3{std::fmax(0.0f, std::fmax(limit.lower.x - euler.x, euler.x - limit.upper.x)),
                std::fmax(0.0f, std::fmax(limit.lower.y - euler.y, euler.y - limit.upper.y)),
                std::fmax(0.0f, std::fmax(limit.lower.z - euler.z, euler.z - limit.upper.z))};
}

std::string vec_text(const Vec3 &v, const char *format = "%.9g,%.9g,%.9g") {
    char buffer[160];
    std::snprintf(buffer, sizeof(buffer), format, static_cast<double>(v.x), static_cast<double>(v.y),
                  static_cast<double>(v.z));
    return buffer;
}

Vec3 radians_to_degrees(const Vec3 &radians) {
    const float scale = 180.0f / kPi;
    return Vec3{radians.x * scale, radians.y * scale, radians.z * scale};
}

std::string box_text(const IkLinkLimit &limit) {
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

std::string bone_label(const SkeletonLike &skeleton, BoneIndex bone) {
    const std::string &name = skeleton.bones[static_cast<std::size_t>(bone)].name;
    return "'" + (name.empty() ? std::string("(unnamed)") : name) + "' (index " + std::to_string(bone) + ")";
}

void build_hierarchy(const SkeletonLike &skeleton, std::vector<BoneIndex> &parent,
                     std::vector<std::vector<BoneIndex>> &children) {
    hierarchy_builds++;
    const std::size_t count = skeleton.bones.size();
    parent.assign(count, -1);
    children.assign(count, {});
    for (std::size_t i = 0; i < count; i++) {
        const BoneIndex p = skeleton.bones[i].parent;
        if (p < 0 || static_cast<std::size_t>(p) >= count || static_cast<std::size_t>(p) == i)
            continue;
        bool loop = false;
        BoneIndex walk = p;
        for (std::size_t step = 0; step <= count; step++) {
            if (walk == static_cast<BoneIndex>(i)) {
                loop = true;
                break;
            }
            const BoneIndex next = skeleton.bones[static_cast<std::size_t>(walk)].parent;
            if (next < 0 || static_cast<std::size_t>(next) >= count || next == walk)
                break;
            walk = next;
        }
        if (loop)
            continue;
        parent[i] = p;
    }
    for (std::size_t i = 0; i < count; i++) {
        if (parent[i] >= 0)
            children[static_cast<std::size_t>(parent[i])].push_back(static_cast<BoneIndex>(i));
    }
}

//  骨表只由每根骨的父下标与骨数决定：指纹与那两样一一对应，于是命中就是同一棵层级树。
struct Hierarchy {
    std::size_t bone_count = 0;
    std::uint64_t fingerprint = 0;
    std::vector<BoneIndex> parent;
    std::vector<std::vector<BoneIndex>> children;
};

std::uint64_t fingerprint_of(const SkeletonLike &skeleton) {
    std::uint64_t hash = 1469598103934665603ull;
    const auto mix = [&hash](std::uint64_t value) {
        hash ^= value;
        hash *= 1099511628211ull;
    };
    mix(skeleton.bones.size());
    for (const Bone &bone : skeleton.bones)
        mix(static_cast<std::uint64_t>(static_cast<std::uint32_t>(bone.parent)));
    return hash;
}

std::shared_ptr<const Hierarchy> hierarchy_of(const SkeletonLike &skeleton) {
    static std::mutex lock;
    static std::vector<std::shared_ptr<Hierarchy>> cache;
    const std::uint64_t fingerprint = fingerprint_of(skeleton);
    const std::size_t count = skeleton.bones.size();
    std::lock_guard<std::mutex> guard(lock);
    const auto found =
        std::find_if(cache.begin(), cache.end(), [count, fingerprint](const std::shared_ptr<Hierarchy> &one) {
            return one->bone_count == count && one->fingerprint == fingerprint;
        });
    if (found != cache.end()) {
        //  指纹只把候选收到一格；命中之后仍逐格对骨表，答案由骨表自己说。
        bool same = true;
        for (std::size_t i = 0; i < count && same; i++)
            same = (*found)->parent[i] == skeleton.bones[i].parent;
        if (same)
            return *found;
        cache.erase(found);
    }
    std::shared_ptr<Hierarchy> built = std::make_shared<Hierarchy>();
    built->bone_count = count;
    built->fingerprint = fingerprint;
    build_hierarchy(skeleton, built->parent, built->children);
    if (cache.size() >= kHierarchyEntries)
        cache.erase(cache.begin());
    cache.push_back(built);
    return built;
}

bool is_descendant(const std::vector<BoneIndex> &parent, BoneIndex bone, BoneIndex ancestor) {
    if (bone == ancestor)
        return false;
    BoneIndex walk = parent[static_cast<std::size_t>(bone)];
    for (std::size_t step = 0; walk >= 0 && step <= parent.size(); step++) {
        if (walk == ancestor)
            return true;
        walk = parent[static_cast<std::size_t>(walk)];
    }
    return false;
}

void collect_subtree(BoneIndex root, const std::vector<std::vector<BoneIndex>> &children, std::vector<BoneIndex> &out) {
    out.clear();
    std::vector<BoneIndex> stack{root};
    while (!stack.empty()) {
        const BoneIndex bone = stack.back();
        stack.pop_back();
        out.push_back(bone);
        const std::vector<BoneIndex> &kids = children[static_cast<std::size_t>(bone)];
        for (std::size_t i = kids.size(); i-- > 0;)
            stack.push_back(kids[i]);
    }
}

Quat local_rotation(const std::vector<IkBoneTransform> &world, const std::vector<BoneIndex> &parent, BoneIndex bone) {
    const BoneIndex p = parent[static_cast<std::size_t>(bone)];
    const Quat &own = world[static_cast<std::size_t>(bone)].rotation;
    if (p < 0)
        return own;
    return quat_mul(quat_conjugate(world[static_cast<std::size_t>(p)].rotation), own);
}

Quat parent_rotation(const std::vector<IkBoneTransform> &world, const std::vector<BoneIndex> &parent, BoneIndex bone) {
    const BoneIndex p = parent[static_cast<std::size_t>(bone)];
    return p < 0 ? Quat{} : world[static_cast<std::size_t>(p)].rotation;
}

void rotate_subtree(std::vector<IkBoneTransform> &world, const std::vector<BoneIndex> &subtree, BoneIndex root,
                    const Quat &delta) {
    const Vec3 pivot = world[static_cast<std::size_t>(root)].position;
    for (BoneIndex index : subtree) {
        IkBoneTransform &bone = world[static_cast<std::size_t>(index)];
        bone.position = pivot + quat_rotate(delta, bone.position - pivot);
        bone.rotation = quat_normalize(quat_mul(delta, bone.rotation));
    }
}

struct LinkState {
    std::vector<BoneIndex> subtree;
    Quat initial_local;
    Vec3 euler;
};

bool any_limit_enabled(const IkConstraint &constraint) {
    for (const IkConstraintLink &link : constraint.links) {
        if (link.limit.enabled)
            return true;
    }
    return false;
}

// 绕那一节自己的枢轴转，让它（连同子树）指向 to_tip。差小于角容限时一个字都不动：
// 静置的逐位零位移靠的就是这一条，而不是事后再把结果换回初值。
void turn_link_towards(std::vector<IkBoneTransform> &world, const std::vector<BoneIndex> &subtree, BoneIndex bone,
                       const Vec3 &from_tip, const Vec3 &to_tip) {
    const Vec3 pivot = world[static_cast<std::size_t>(bone)].position;
    const Vec3 from = from_tip - pivot;
    const Vec3 to = to_tip - pivot;
    if (length(from) < kDirectionEpsilon || length(to) < kDirectionEpsilon)
        return;
    const Vec3 axis = cross(from, to);
    const float axis_length = length(axis);
    const float angle = std::atan2(axis_length, dot(from, to));
    if (angle < kAngleEpsilon || axis_length < kAxisEpsilon)
        return;
    rotate_subtree(world, subtree, bone, quat_from_axis_angle(axis * (1.0f / axis_length), angle));
}

enum class TwoBoneAnswer { kNotApplicable = 0, kSolved, kUnreachable, kSingular };

// 两节链的闭式解：余弦定理定中间那一节，极向量定那个平面（没有极向量时用初值里中间那一节的去向）。
// 两种具名失败在这里就判掉，因为迭代解那边没有这两个结论可言。
TwoBoneAnswer solve_two_bone(const SkeletonLike &skeleton, const IkConstraint &constraint, const IkPole &pole,
                             std::size_t end_index, const std::vector<LinkState> &states,
                             std::vector<IkBoneTransform> &world, IkSolveResult &result) {
    const BoneIndex root_bone = constraint.links[0].bone;
    const BoneIndex mid_bone = constraint.links[1].bone;
    const Vec3 root = world[static_cast<std::size_t>(root_bone)].position;
    const Vec3 mid = world[static_cast<std::size_t>(mid_bone)].position;
    const Vec3 goal = result.goal;
    const float upper = distance_between(root, mid);
    const float lower = distance_between(mid, world[end_index].position);
    const float reach = distance_between(root, goal);
    if (upper < kDirectionEpsilon || lower < kDirectionEpsilon)
        return TwoBoneAnswer::kNotApplicable;
    const float shortest = std::fabs(upper - lower);
    if (reach > upper + lower + kConvergedDistance || reach < shortest - kConvergedDistance) {
        result.outcome = IkSolveOutcome::kUnreachable;
        result.warnings.push_back(IkSolveWarning{
            "internal_ik.unreachable",
            "the goal is outside the reachable annulus of this two link chain: chain root to goal " +
                text_number(reach) + " is not within [" + text_number(shortest) + ", " + text_number(upper + lower) +
                "] (the two links " + bone_label(skeleton, root_bone) + " -> " + bone_label(skeleton, mid_bone) +
                " -> " + bone_label(skeleton, constraint.end_bone) + " are " + text_number(upper) + " and " +
                text_number(lower) + " long). The residual " +
                text_number(distance_between(world[end_index].position, goal)) +
                " is the geometric lower bound, not a solver failure; nothing was moved"});
        return TwoBoneAnswer::kUnreachable;
    }
    if (reach < kDirectionEpsilon) {
        result.outcome = IkSolveOutcome::kSingularCollinear;
        result.warnings.push_back(IkSolveWarning{
            "internal_ik.singular_collinear",
            "singular straight leg configuration: the goal sits on the chain root " + bone_label(skeleton, root_bone) +
                ", so there is no direction for the chain to point and no plane to bend in. This is DELIBERATE and "
                "moves nothing; give the goal a different position to get a solution"});
        return TwoBoneAnswer::kSingular;
    }
    // 静置：目标就是此刻的末端时，答案就是此刻的姿态，一根骨都不动。极向量在场时仍然按它翻肘。
    if (!pole.has && distance_between(world[end_index].position, goal) <= kConvergedDistance) {
        result.outcome = IkSolveOutcome::kConverged;
        return TwoBoneAnswer::kSolved;
    }
    const Vec3 axis = (goal - root) * (1.0f / reach);
    const float along = (reach * reach + upper * upper - lower * lower) / (2.0f * reach);
    const float height_sq = upper * upper - along * along;
    const float height = height_sq > 0.0f ? std::sqrt(height_sq) : 0.0f;
    // 弯量小到毫米以下没有可定平面的必要：直腿那一点落在容差里（残差是 height^2 量级）。
    Vec3 target_mid = root + axis * upper;
    if (height > kConvergedDistance) {
        const Vec3 side = pole.has ? pole.position - root : mid - root;
        const Vec3 perpendicular = side - axis * dot(side, axis);
        const float perpendicular_length = length(perpendicular);
        // 判的是 side 与链线之间的角，不是垂足的长度：垂足只剩浮点噪声时，规范化会把噪声放大成一个方向。
        if (perpendicular_length <= kAngleEpsilon * length(side)) {
            result.outcome = IkSolveOutcome::kSingularCollinear;
            result.warnings.push_back(IkSolveWarning{
                "internal_ik.singular_collinear",
                std::string(pole.has ? "the pole" : "the chain") + " gives no bend plane: " +
                    (pole.has ? "the pole position (" + vec_text(pole.position) + ")"
                              : "the middle link " + bone_label(skeleton, mid_bone)) +
                    " lies on the line from the chain root " + bone_label(skeleton, root_bone) + " to the goal (" +
                    vec_text(goal) + "), so the plane that decides which side " + bone_label(skeleton, mid_bone) +
                    " bends to is undefined. This is DELIBERATE and moves nothing; the goal is reachable (chain root "
                    "to goal " +
                    text_number(reach) + " <= the chain length " + text_number(upper + lower) + "), so move the " +
                    std::string(pole.has ? "pole" : "goal") + " off that line to get a solution"});
            return TwoBoneAnswer::kSingular;
        }
        target_mid = root + axis * along + perpendicular * (height / perpendicular_length);
    }

    turn_link_towards(world, states[0].subtree, root_bone, mid, target_mid);
    turn_link_towards(world, states[1].subtree, mid_bone, world[end_index].position, goal);
    result.outcome = IkSolveOutcome::kConverged;
    return TwoBoneAnswer::kSolved;
}

}

IkSolveAccount internal_ik_account() {
    IkSolveAccount account;
    account.hierarchy_builds = hierarchy_builds.load();
    account.pose_copies = pose_copies.load();
    return account;
}

IkTurn ik_turn_of_value(const Quat &value, const Mat4 &parent_world) {
    IkTurn out;
    const Quat own = quat_normalize(value);
    //  恒等就是不驱动：键里那一点浮点噪声不许转动任何一根骨，逐字节相同的姿态靠这一条。
    if (angle_between_rotations(own, Quat{}) < kAngleEpsilon)
        return out;
    const Quat frame = quat_normalize(quat_from_mat4(parent_world));
    out.has = true;
    out.rotation = quat_normalize(quat_mul(quat_mul(frame, own), quat_conjugate(frame)));
    return out;
}

const char *ik_solve_outcome_name(IkSolveOutcome outcome) {
    switch (outcome) {
    case IkSolveOutcome::kConverged:
        return "converged";
    case IkSolveOutcome::kUnreachable:
        return "unreachable";
    case IkSolveOutcome::kSingularCollinear:
        return "singular_collinear";
    case IkSolveOutcome::kStalled:
        return "stalled";
    case IkSolveOutcome::kInvalid:
        return "invalid";
    }
    return "invalid";
}

bool solve_internal_ik(const SkeletonLike &skeleton, const IkConstraint &constraint,
                       std::vector<IkBoneTransform> &draft, const IkPole &pole, const IkTurn &turn,
                       IkSolveResult &result) {
    result = IkSolveResult{};
    result.zero_displacement = true;
    result.links.resize(constraint.links.size());
    for (std::size_t k = 0; k < constraint.links.size(); k++)
        result.links[k].bone = constraint.links[k].bone;

    const std::size_t bone_count = skeleton.bones.size();
    const auto invalid = [&result](const std::string &message) {
        result.ok = false;
        result.outcome = IkSolveOutcome::kInvalid;
        result.warnings.push_back(IkSolveWarning{"internal_ik.invalid_constraint", message});
        return false;
    };

    if (draft.size() != bone_count) {
        return invalid("the initial pose has " + std::to_string(draft.size()) + " bones but the skeleton has " +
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
        return invalid("the end bone index (" + std::to_string(constraint.end_bone) + ") is not in this model (bones " +
                       std::to_string(bone_count) + ")");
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

    const std::shared_ptr<const Hierarchy> hierarchy = hierarchy_of(skeleton);
    const std::vector<BoneIndex> &parent = hierarchy->parent;
    const std::vector<std::vector<BoneIndex>> &children = hierarchy->children;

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

    std::vector<IkBoneTransform> &world = draft;

    const std::size_t end_index = static_cast<std::size_t>(constraint.end_bone);
    if (constraint.has_goal_bone()) {
        result.goal = world[static_cast<std::size_t>(constraint.goal_bone)].position;
    } else {
        result.goal = constraint.goal_position;
    }
    result.requested_goal = result.goal;

    float chain_length = 0.0f;
    float longest_link = 0.0f;
    for (std::size_t k = 1; k < constraint.links.size(); k++) {
        const float link = distance_between(world[static_cast<std::size_t>(constraint.links[k].bone)].position,
                                            world[static_cast<std::size_t>(constraint.links[k - 1].bone)].position);
        chain_length += link;
        longest_link = std::fmax(longest_link, link);
    }
    const float tail = distance_between(world[end_index].position,
                                        world[static_cast<std::size_t>(constraint.links.back().bone)].position);
    chain_length += tail;
    longest_link = std::fmax(longest_link, tail);
    result.chain_length = chain_length;
    result.root_position = world[static_cast<std::size_t>(constraint.links.front().bone)].position;
    //  夹的是解算用的目标：外圈到链长正好是伸到底，内圈到最短可达距离再加一个收敛容差量级的余量。
    //  内圈不许越过外圈：只有一节（或一条骨长到其余全被吃掉）的链，可达集就是半径等于链长的球面。
    //  两条分支都在这一处之后，所以它们看到同一个目标。
    const float inner_band =
        std::fmin(chain_length, std::fmax(0.0f, 2.0f * longest_link - chain_length) + kReachableBandMargin);
    const float reach = distance_between(result.goal, result.root_position);
    if (reach > kDirectionEpsilon && chain_length > kDirectionEpsilon && reach > chain_length) {
        result.goal = result.root_position + (result.goal - result.root_position) * (chain_length / reach);
    } else if (reach > kDirectionEpsilon && reach < inner_band) {
        result.goal = result.root_position + (result.goal - result.root_position) * (inner_band / reach);
    }
    result.root_to_goal = distance_between(result.goal, result.root_position);

    std::vector<LinkState> states(constraint.links.size());
    result.links.resize(constraint.links.size());
    bool outside_any = false;
    for (std::size_t k = 0; k < constraint.links.size(); k++) {
        const BoneIndex bone = constraint.links[k].bone;
        collect_subtree(bone, children, states[k].subtree);
        states[k].initial_local = quat_normalize(local_rotation(world, parent, bone));
        states[k].euler = clean(euler_xyz_from_quat(states[k].initial_local, Vec3{}));
        IkLinkSolution &solution = result.links[k];
        solution.bone = bone;
        solution.initial_euler = states[k].euler;
        solution.final_euler = states[k].euler;
        solution.initial_outside_limit =
            constraint.links[k].limit.enabled && !inside_box(states[k].euler, constraint.links[k].limit);
        outside_any = outside_any || solution.initial_outside_limit;
    }

    //  一次求解只会动链上那几棵子树里的骨：初值与最好的一份都只留在这一块里，整份姿态不必复制。
    std::vector<BoneIndex> footprint;
    for (const LinkState &state : states)
        footprint.insert(footprint.end(), state.subtree.begin(), state.subtree.end());
    std::vector<IkBoneTransform> initial_footprint(footprint.size());
    for (std::size_t i = 0; i < footprint.size(); i++)
        initial_footprint[i] = world[static_cast<std::size_t>(footprint[i])];

    result.end_position = world[end_index].position;
    const float initial_distance = distance_between(result.end_position, result.goal);

    if (outside_any) {
        result.initial_outside_limit = true;
        std::string detail;
        for (std::size_t k = 0; k < constraint.links.size(); k++) {
            if (!result.links[k].initial_outside_limit)
                continue;
            const IkLinkLimit &limit = constraint.links[k].limit;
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

    TwoBoneAnswer answer = TwoBoneAnswer::kNotApplicable;
    if (constraint.links.size() == 2 && !any_limit_enabled(constraint))
        answer = solve_two_bone(skeleton, constraint, pole, end_index, states, world, result);
    result.analytic = answer != TwoBoneAnswer::kNotApplicable;
    result.iterations_used = 0;

    std::vector<IkBoneTransform> best(footprint.size());
    for (std::size_t i = 0; i < footprint.size(); i++)
        best[i] = world[static_cast<std::size_t>(footprint[i])];
    float best_distance = initial_distance;
    int iterations_used = 0;
    for (int iteration = 0; !result.analytic && iteration < constraint.iteration_count; iteration++) {
        iterations_used = iteration + 1;
        bool any_rotation = false;
        for (std::size_t k = constraint.links.size(); k-- > 0;) {
            const BoneIndex bone = constraint.links[k].bone;
            if (bone == constraint.end_bone)
                continue;
            const Vec3 origin = world[static_cast<std::size_t>(bone)].position;
            const Vec3 v1 = world[end_index].position - origin;
            const Vec3 v2 = result.goal - origin;
            if (length(v1) < kDirectionEpsilon || length(v2) < kDirectionEpsilon)
                continue;
            const Vec3 n1 = normalize(v1);
            const Vec3 n2 = normalize(v2);
            // acos 会把 cosθ≈1 舍成 0、直接返回 0：解算会卡在残差约 1e-4 的假不动点上。

            const Vec3 axis = cross(n1, n2);
            const float axis_length = length(axis);
            const float angle = std::atan2(axis_length, clampf(dot(n1, n2), -1.0f, 1.0f));
            if (angle < kAngleEpsilon)
                continue;
            if (axis_length < kAxisEpsilon)
                continue;
            rotate_subtree(world, states[k].subtree, bone, quat_from_axis_angle(axis * (1.0f / axis_length), angle));
            any_rotation = true;

            const IkLinkLimit &limit = constraint.links[k].limit;
            if (!limit.enabled)
                continue;
            const Vec3 euler =
                clean(euler_xyz_from_quat(quat_normalize(local_rotation(world, parent, bone)), states[k].euler));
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
            for (std::size_t i = 0; i < footprint.size(); i++)
                best[i] = world[static_cast<std::size_t>(footprint[i])];
        }
        if (best_distance <= kConvergedDistance)
            break;
        if (!any_rotation)
            break;
    }
    for (std::size_t i = 0; i < footprint.size(); i++)
        world[static_cast<std::size_t>(footprint[i])] = best[i];

    //  转排在位置解之后、并且绕末端骨自己的头点：末端位置与残差是链解到的那一份，转一个字都不动它们。
    if (turn.has) {
        std::vector<BoneIndex> turned;
        collect_subtree(constraint.end_bone, children, turned);
        rotate_subtree(world, turned, constraint.end_bone, turn.rotation);
    }

    result.iterations_used = iterations_used;
    result.end_position = world[end_index].position;
    result.residual = distance_between(result.end_position, result.goal);
    result.requested_distance = distance_between(result.end_position, result.requested_goal);

    for (std::size_t i = 0; i < footprint.size(); i++) {
        const IkBoneTransform &now = world[static_cast<std::size_t>(footprint[i])];
        if (!same_bits(now.position, initial_footprint[i].position) ||
            !same_bits(now.rotation, initial_footprint[i].rotation)) {
            result.moved = true;
            break;
        }
    }
    result.zero_displacement = !result.moved;

    for (std::size_t k = 0; k < constraint.links.size(); k++) {
        const BoneIndex bone = constraint.links[k].bone;
        const Quat final_local = quat_normalize(local_rotation(world, parent, bone));
        result.links[k].final_local = final_local;
        result.links[k].angle_radians = angle_between_rotations(states[k].initial_local, final_local);
        result.links[k].final_euler = clean(euler_xyz_from_quat(final_local, result.links[k].initial_euler));
    }

    if (result.analytic) {
        // 闭式解报「解出来了」却留下残差时不许叫收敛：那一格是判据要读的。
        if (result.outcome == IkSolveOutcome::kConverged && result.residual > kConvergedDistance) {
            result.outcome = IkSolveOutcome::kStalled;
            result.warnings.push_back(IkSolveWarning{
                "internal_ik.stalled",
                "the closed form solution for this two link chain did not land the end bone on the goal: residual " +
                    text_number(result.residual) + " (chain length " + text_number(result.chain_length) +
                    ", chain root to goal " + text_number(result.root_to_goal) +
                    "). A bent chain has an exact answer, so a residual here means a step was skipped as "
                    "degenerate; this is not reported as converged"});
        }
        result.ok = true;
        return true;
    }

    const int final_collinear_links = count_collinear_links(world, constraint, end_index, result.goal);

    // 「共线」判定必须排在「可达」之后：笔直朝下、目标正下方 0.90 时两者都成立，那个残差是够不到。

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
                "zero displacement = " +
                std::string(result.zero_displacement ? "true" : "false") + ", residual " +
                text_number(result.residual) +
                " (= |chain length - root to goal| when the chain is "
                "straight and aimed), iterations used " +
                std::to_string(iterations_used) +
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

}
