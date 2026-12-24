module;

#include <string>
#include <vector>
#include <cstddef>
#include <utility>

module mmdm.motion;

import mmdm.types;
import mmdm.text;

namespace mmdm {

bool ik_derive_constraints(const Skeleton &skeleton, std::vector<IkConstraint> &out, IkDeriveReport &report,
                           std::string &error) {
    out.clear();
    report = IkDeriveReport{};
    const std::size_t bone_count = skeleton.bones.size();

    for (std::size_t index = 0; index < bone_count; index++) {
        const Bone &bone = skeleton.bones[index];
        const BoneIk &ik = bone.ik;
        if (!ik.enabled)
            continue;
        report.ik_bones++;

        const auto fail = [&](const TextBuilder &detail) {
            refuse(&error, TextBuilder()
                               .literal("the model's own IK on bone ")
                               .integer(static_cast<long long>(index))
                               .literal(" ('")
                               .literal(bone.name)
                               .literal("'): ")
                               .literal(detail.value()));
            out.clear();
            report = IkDeriveReport{};
            return false;
        };

        if (ik.target < 0 || static_cast<std::size_t>(ik.target) >= bone_count) {
            return fail(TextBuilder()
                            .literal("its target bone index ")
                            .integer(ik.target)
                            .literal(" is not in this model (")
                            .integer(static_cast<long long>(bone_count))
                            .literal(" bones)"));
        }
        if (ik.joint_limits.empty()) {
            return fail(TextBuilder().literal("it has no joint at all, so there is no chain to constrain"));
        }
        if (ik.iteration_count < 1) {
            return fail(TextBuilder()
                            .literal("its iteration count is ")
                            .integer(ik.iteration_count)
                            .literal(", but a constraint needs at least one iteration: a model that says zero has no "
                                     "chain this tool can solve, so the PMX IK of this bone was left alone"));
        }

        IkConstraint constraint;
        constraint.name = std::string(TextBuilder()
                                          .literal("pmx_ik.")
                                          .integer(static_cast<long long>(index))
                                          .literal(".")
                                          .literal(bone.name)
                                          .value());
        constraint.end_bone = ik.target;
        constraint.end_name = skeleton.bones[static_cast<std::size_t>(ik.target)].name;
        constraint.goal_kind = IkGoalKind::kBone;
        constraint.goal_bone = static_cast<BoneIndex>(index);
        constraint.goal_bone_name = bone.name;
        constraint.goal_position = Vec3{};
        constraint.source = IkConstraintSource::kModel;
        constraint.iteration_count = ik.iteration_count;

        // PMX 关节表末端在前（编辑器产物），links 要求根在前：派生时必须反转。

        constraint.links.reserve(ik.joint_limits.size());
        for (std::size_t k = ik.joint_limits.size(); k-- > 0;) {
            const IkJointLimit &joint = ik.joint_limits[k];
            if (joint.bone < 0 || static_cast<std::size_t>(joint.bone) >= bone_count) {
                return fail(TextBuilder()
                                .literal("its joint #")
                                .integer(static_cast<long long>(k))
                                .literal(" has bone index ")
                                .integer(joint.bone)
                                .literal(", which is not in this model (")
                                .integer(static_cast<long long>(bone_count))
                                .literal(" bones)"));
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
        for (const IkConstraintLink &link : constraint.links) {
            if (link.limit.enabled)
                chain.limit_boxes++;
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

}
