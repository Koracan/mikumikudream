// 票 40：派生（PMX BoneIk → 内部 IkConstraint）的实现。对应关系与理由见 ik_derive.h 的文件头。
//
// 这一份是**唯一**的派生：算子 `ik_graph_from_model` 调它，判据与将来的 GUI 会话调它；不许在别处
// 再写一份「读 BoneIk 拼约束」的循环（那种第二份实现会与这一份在链序/限位盒上慢慢漂开）。
#include "eval/ik_derive.h"

#include <string>
#include <vector>

namespace mmdm {

bool ik_derive_constraints(const DeformSkeleton& skeleton, std::vector<IkConstraint>& out, IkDeriveReport& report,
                           std::string& error) {
    out.clear();
    report = IkDeriveReport{};
    const std::size_t bone_count = skeleton.bones.size();

    for (std::size_t index = 0; index < bone_count; index++) {
        const Bone& bone = skeleton.bones[index];
        const BoneIk& ik = bone.ik;
        if (!ik.enabled) continue;
        report.ik_bones++;

        const auto fail = [&](const std::string& detail) {
            error = "the model's own IK on bone " + std::to_string(index) + " ('" + bone.name + "'): " + detail;
            out.clear();
            report = IkDeriveReport{};
            return false;
        };

        if (ik.target < 0 || static_cast<std::size_t>(ik.target) >= bone_count) {
            return fail("its target bone index " + std::to_string(ik.target) + " is not in this model (" +
                        std::to_string(bone_count) + " bones)");
        }
        if (ik.joint_limits.empty()) {
            return fail("it has no joint at all, so there is no chain to constrain");
        }
        if (ik.iteration_count < 1) {
            return fail("its iteration count is " + std::to_string(ik.iteration_count) +
                        ", but a constraint needs at least one iteration: the .ikgraph reader only accepts "
                        "[1, 100000] (ik_constraint_graph.cpp), so writing this model out would produce a file this "
                        "tool itself refuses to read back");
        }

        IkConstraint constraint;
        constraint.name = "pmx_ik." + std::to_string(index) + "." + bone.name;
        constraint.end_bone = ik.target;
        constraint.end_name = skeleton.bones[static_cast<std::size_t>(ik.target)].name;
        constraint.goal_bone = static_cast<BoneIndex>(index);
        constraint.goal_position = Vec3{};
        constraint.iteration_count = ik.iteration_count;

        // ★ 链序反转 ★ PMX 的关节表是末端在前（见 ik_derive.h），IkConstraint::links 要求根在前。
        constraint.links.reserve(ik.joint_limits.size());
        for (std::size_t k = ik.joint_limits.size(); k-- > 0;) {
            const IkJointLimit& joint = ik.joint_limits[k];
            if (joint.bone < 0 || static_cast<std::size_t>(joint.bone) >= bone_count) {
                return fail("its joint #" + std::to_string(k) + " has bone index " + std::to_string(joint.bone) +
                            ", which is not in this model (" + std::to_string(bone_count) + " bones)");
            }
            IkConstraintLink link;
            link.bone = joint.bone;
            link.bone_name = skeleton.bones[static_cast<std::size_t>(joint.bone)].name;
            link.limit.enabled = joint.has_angle_limit;
            if (joint.has_angle_limit) {
                link.limit.lower = joint.lower_limit;
                link.limit.upper = joint.upper_limit;
            }
            constraint.links.push_back(link);
        }

        IkDerivedChain chain;
        chain.ik_bone = index;
        chain.target = static_cast<std::size_t>(ik.target);
        chain.links = constraint.links.size();
        chain.iterations = ik.iteration_count;
        chain.name = constraint.name;
        for (const IkConstraintLink& link : constraint.links) {
            if (link.limit.enabled) chain.limit_boxes++;
        }
        report.links += chain.links;
        report.limit_boxes += chain.limit_boxes;
        report.chains.push_back(std::move(chain));
        out.push_back(std::move(constraint));
    }

    report.constraints = out.size();
    if (out.empty()) {
        error = "this model has no enabled IK at all (BoneIk::enabled == false on every bone): there is nothing to "
                "derive a constraint from";
        return false;
    }
    return true;
}

}  // namespace mmdm
