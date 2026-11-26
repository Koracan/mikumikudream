#include "eval/ik_generate.h"

#include "core/text_builder.h"
#include "eval/internal_ik.h"
#include "eval/ik_pose.h"
#include "core/math.h"
#include "mmd/names.h"

#include <algorithm>
#include <string>
#include <vector>

namespace mmdm {
namespace {

constexpr float kChainEpsilon = 1.0e-6f;
// 链长 3% 以下的静置弯曲读不出作者的意图：几乎伸直的手臂在静置时都有这么一点，它不是「肘朝那边拐」。
constexpr float kBendGate = 0.03f;
// 读不出意图时用的那条约定：模型空间里背后偏下。角色朝 -z，所以背后是 +z；PMX 骨没有 bind 旋转，
// 父骨空间与模型空间只差一个平移，于是这个常量在两个空间里是同一个方向。
constexpr Vec3 kFallbackPoleDirection{0.0f, -0.35f, 1.0f};

}

//   Every bone the constraints below a link reach: the link's own subtree. A planned chain may not stand on one of
//   them, because the model's own IK already moves it.
std::vector<BoneIndex> ik_bones_under(const DeformSkeleton &skeleton, const std::vector<IkConstraint> &constraints) {
    const std::size_t count = skeleton.bones.size();
    std::vector<BoneIndex> parent(count, -1);
    std::vector<std::vector<BoneIndex>> children(count);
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
    std::vector<char> seen(count, 0);
    for (const IkConstraint &constraint : constraints) {
        for (const IkConstraintLink &link : constraint.links) {
            if (link.bone < 0 || static_cast<std::size_t>(link.bone) >= count)
                continue;
            std::vector<BoneIndex> stack{link.bone};
            while (!stack.empty()) {
                const BoneIndex bone = stack.back();
                stack.pop_back();
                if (seen[static_cast<std::size_t>(bone)] != 0)
                    continue;
                seen[static_cast<std::size_t>(bone)] = 1;
                for (BoneIndex child : children[static_cast<std::size_t>(bone)])
                    stack.push_back(child);
            }
        }
    }
    std::vector<BoneIndex> out;
    for (std::size_t i = 0; i < count; i++) {
        if (seen[i] != 0)
            out.push_back(static_cast<BoneIndex>(i));
    }
    return out;
}

ArmSideNames arm_side_names(ArmSide side) {
    const char *name = arm_side_name(side);
    ArmSideNames out;
    out.constraint = TextBuilder().literal("arm_ik.").literal(name).take();
    out.goal_controller = TextBuilder().literal(name).literal("_arm_ik").take();
    out.pole_controller = TextBuilder().literal(name).literal("_elbow_pole").take();
    return out;
}

bool arm_side_from(std::string_view text, ArmSide *out) {
    for (std::size_t slot = 0; slot < static_cast<std::size_t>(ArmSide::kCount); slot++) {
        if (text != kArmSideNames[slot])
            continue;
        *out = static_cast<ArmSide>(slot);
        return true;
    }
    return false;
}

namespace {

constexpr int kGeneratedIterations = 40;

struct StandardArmBones {
    const char *arm;
    const char *elbow;
    const char *wrist;
};

const StandardArmBones kBonesOfSide[] = {
    {mmd::names::kMmdBoneLeftArm, mmd::names::kMmdBoneLeftElbow, mmd::names::kMmdBoneLeftWrist},
    {mmd::names::kMmdBoneRightArm, mmd::names::kMmdBoneRightElbow, mmd::names::kMmdBoneRightWrist},
};
static_assert(std::size(kBonesOfSide) == static_cast<std::size_t>(ArmSide::kCount));

// 捩り骨的记号就是标准骨名比它的父骨多出来的那几个字：标准骨架里除了这根骨，没有别的骨长成那样。
std::string twist_mark() {
    const std::string arm = mmd::names::kMmdBoneLeftArm;
    const std::string twist = mmd::names::kMmdBoneLeftArmTwist;
    if (twist.size() > arm.size() && twist.compare(0, arm.size(), arm) == 0)
        return twist.substr(arm.size());
    return std::string();
}

bool carries_twist_mark(const std::string &name) {
    const std::string mark = twist_mark();
    return !mark.empty() && name.find(mark) != std::string::npos;
}

std::string bone_name_of(const DeformSkeleton &skeleton, BoneIndex bone) {
    if (bone < 0 || static_cast<std::size_t>(bone) >= skeleton.bones.size())
        return std::string("(none)");
    return skeleton.bones[static_cast<std::size_t>(bone)].name;
}

void standard_chain_text(TextBuilder &line, const std::string &arm, const std::string &elbow,
                         const std::string &wrist) {
    line.literal("'").literal(arm).literal("' -> '").literal(elbow).literal("' -> '").literal(wrist).literal("'");
}

void plan_side(const DeformSkeleton &skeleton, const std::vector<IkConstraint> &derived, ArmSide side,
               GeneratedArmChain &out) {
    const StandardArmBones &bones = kBonesOfSide[static_cast<std::size_t>(side)];
    const ArmSideNames naming = arm_side_names(side);
    out.side = side;
    out.arm_name = bones.arm;
    out.elbow_name = bones.elbow;
    out.wrist_name = bones.wrist;
    out.constraint_name = naming.constraint;
    out.goal_controller = naming.goal_controller;
    out.pole_controller = naming.pole_controller;
    const auto refuse = [&out](const TextBuilder &text) {
        out.usable = false;
        out.refusal = std::string(text.value());
        return false;
    };

    const BoneIndex arm = skeleton.find(out.arm_name);
    const BoneIndex elbow = skeleton.find(out.elbow_name);
    const BoneIndex wrist = skeleton.find(out.wrist_name);
    if (arm < 0 || elbow < 0 || wrist < 0) {
        TextBuilder missing;
        for (const std::string *name : {&out.arm_name, &out.elbow_name, &out.wrist_name}) {
            if (skeleton.find(*name) >= 0)
                continue;
            if (!missing.value().empty())
                missing.literal(", ");
            missing.literal("'").literal(*name).literal("'");
        }
        TextBuilder why;
        why.literal("this model holds no bone named ")
            .literal(missing.value())
            .literal(", so its arm chain cannot be recognized: the MMD standard arm chain is ");
        standard_chain_text(why, out.arm_name, out.elbow_name, out.wrist_name);
        refuse(why.literal(" and this tool does not guess which bones stand in for them"));
        return;
    }

    std::vector<BoneIndex> path{wrist};
    BoneIndex walk = wrist;
    for (std::size_t step = 0; step <= skeleton.bones.size(); step++) {
        if (walk == arm)
            break;
        const BoneIndex parent = skeleton.bones[static_cast<std::size_t>(walk)].parent;
        if (parent < 0 || parent == walk)
            break;
        path.push_back(parent);
        walk = parent;
    }
    if (walk != arm) {
        TextBuilder why;
        why.literal("'")
            .literal(out.wrist_name)
            .literal("' is not below '")
            .literal(out.arm_name)
            .literal("' in this model's hierarchy, so the arm chain is not there to drive: the MMD standard arm "
                     "chain is ");
        standard_chain_text(why, out.arm_name, out.elbow_name, out.wrist_name);
        refuse(why);
        return;
    }

    //   链上除了腕、ひじ、手首只许有捩り骨：它们留在层级里、由付与驱动，不进链。ひじ 正好在链上一次。
    std::vector<BoneIndex> twist_bones;
    std::size_t elbows_on_path = 0;
    for (std::size_t i = 1; i + 1 < path.size(); i++) {
        const BoneIndex between = path[i];
        if (between == elbow) {
            elbows_on_path++;
            continue;
        }
        if (carries_twist_mark(bone_name_of(skeleton, between))) {
            twist_bones.push_back(between);
            continue;
        }
        TextBuilder why;
        why.literal("the chain from '")
            .literal(out.wrist_name)
            .literal("' up to '")
            .literal(out.arm_name)
            .literal("' holds '")
            .literal(bone_name_of(skeleton, between))
            .literal("', which is neither '")
            .literal(out.elbow_name)
            .literal("' nor a twist bone: a bone whose name carries the twist mark stays in the hierarchy and out of "
                     "the chain, and any other bone in between means this is not the standard arm chain");
        refuse(why);
        return;
    }
    if (elbows_on_path != 1) {
        TextBuilder why;
        why.literal("'").literal(out.elbow_name).literal("' is ");
        if (elbows_on_path == 0) {
            why.literal("not on the chain from '");
        } else {
            why.integer(static_cast<long long>(elbows_on_path)).literal(" times on the chain from '");
        }
        why.literal(out.wrist_name)
            .literal("' up to '")
            .literal(out.arm_name)
            .literal("', and the MMD standard arm chain puts the elbow right there between the wrist and the arm");
        refuse(why);
        return;
    }

    std::vector<BoneIndex> chain{wrist, elbow, arm};
    chain.insert(chain.end(), twist_bones.begin(), twist_bones.end());
    for (const IkConstraint &constraint : derived) {
        const std::vector<IkConstraint> single{constraint};
        const std::vector<BoneIndex> covered = ik_bones_under(skeleton, single);
        for (const BoneIndex bone : chain) {
            bool hit = constraint.end_bone == bone || constraint.goal_bone == bone;
            for (const IkConstraintLink &link : constraint.links) {
                if (link.bone == bone)
                    hit = true;
            }
            if (!hit)
                hit = std::find(covered.begin(), covered.end(), bone) != covered.end();
            if (!hit)
                continue;
            TextBuilder why;
            why.literal("'")
                .literal(bone_name_of(skeleton, bone))
                .literal("' is already covered by the model's own "
                         "IK ");
            ik_bone_label(why, skeleton, constraint.goal_bone);
            why.literal(" (the constraint '")
                .literal(constraint.name)
                .literal("'): the chains a model brings with it are not touched, so this side was left alone");
            refuse(why);
            return;
        }
    }
    for (const BoneIndex bone : chain) {
        const Bone &entry = skeleton.bones[static_cast<std::size_t>(bone)];
        if (!entry.ik.enabled)
            continue;
        refuse(TextBuilder()
                   .literal("'")
                   .literal(entry.name)
                   .literal("' carries the model's own IK already: the chains a model brings with it are not"
                            " touched, so this side was left alone"));
        return;
    }

    const BoneIndex parent = skeleton.bones[static_cast<std::size_t>(arm)].parent;
    if (parent < 0 || static_cast<std::size_t>(parent) >= skeleton.bones.size()) {
        refuse(TextBuilder()
                   .literal("'")
                   .literal(out.arm_name)
                   .literal("' has no parent bone, so there is no space to capture the controllers in"));
        return;
    }
    out.parent_bone = skeleton.bones[static_cast<std::size_t>(parent)].name;

    const std::vector<IkBoneTransform> rest = ik_rest_world_pose(skeleton);
    const Mat4 parent_world =
        mat4_from_trs(rest[static_cast<std::size_t>(parent)].position, rest[static_cast<std::size_t>(parent)].rotation);
    const Mat4 into_parent = mat4_inverse_rigid(parent_world);
    const Vec3 root = rest[static_cast<std::size_t>(arm)].position;
    const Vec3 mid = rest[static_cast<std::size_t>(elbow)].position;
    const Vec3 end = rest[static_cast<std::size_t>(wrist)].position;
    const Vec3 axis = end - root;
    const float reach = length(axis);
    if (reach <= kChainEpsilon) {
        refuse(TextBuilder()
                   .literal("'")
                   .literal(out.wrist_name)
                   .literal("' sits on '")
                   .literal(out.arm_name)
                   .literal("' at rest, so the chain has no direction and no side to bend to"));
        return;
    }
    const Vec3 unit = axis * (1.0f / reach);
    Vec3 lateral = mid - root;
    lateral = lateral - unit * dot(lateral, unit);
    //   静置肘的垂足是作者让这条链弯的那一侧；弯曲小于门槛就读不出意图，改用那条约定，不拒绝生成。
    Vec3 sideways = normalize(lateral);
    if (length(lateral) <= kBendGate * reach)
        sideways = normalize(kFallbackPoleDirection);
    const Vec3 pole_world = root + sideways * reach;

    out.arm = arm;
    out.elbow = elbow;
    out.wrist = wrist;
    out.twist_names.clear();
    for (const BoneIndex bone : twist_bones)
        out.twist_names.push_back(bone_name_of(skeleton, bone));
    out.goal_rest = mat4_transform_point(into_parent, end);
    out.pole_rest = mat4_transform_point(into_parent, pole_world);
    out.usable = true;
    out.refusal.clear();
}

}

void ik_plan_controllers(const DeformSkeleton &skeleton, const std::vector<IkConstraint> &derived,
                         IkControllerPlan &plan) {
    plan = IkControllerPlan{};
    for (std::size_t slot = 0; slot < static_cast<std::size_t>(ArmSide::kCount); slot++) {
        GeneratedArmChain chain;
        plan_side(skeleton, derived, static_cast<ArmSide>(slot), chain);
        if (!chain.usable) {
            plan.chains.push_back(std::move(chain));
            continue;
        }
        plan.usable++;
        IkConstraint constraint;
        constraint.name = chain.constraint_name;
        constraint.end_bone = chain.wrist;
        constraint.end_name = chain.wrist_name;
        constraint.goal_kind = IkGoalKind::kController;
        constraint.goal_controller = chain.goal_controller;
        constraint.source = IkConstraintSource::kController;
        constraint.iteration_count = kGeneratedIterations;
        constraint.pole_controller = chain.pole_controller;
        IkConstraintLink root_link;
        root_link.bone = chain.arm;
        root_link.bone_name = chain.arm_name;
        IkConstraintLink middle_link;
        middle_link.bone = chain.elbow;
        middle_link.bone_name = chain.elbow_name;
        constraint.links.push_back(root_link);
        constraint.links.push_back(middle_link);
        plan.constraints.push_back(constraint);

        plan.chains.push_back(std::move(chain));
    }
}

}
