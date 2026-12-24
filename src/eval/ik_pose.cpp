module;

#include "core/bone_hierarchy.h"
#include <algorithm>
#include <cmath>
#include <string>
#include <vector>

module mmdm.motion;

import mmdm.types;
import mmdm.text;
import mmdm.eval;

namespace mmdm {

std::vector<IkBoneTransform> ik_rest_world_pose(const Skeleton &skeleton) {
    const std::size_t count = skeleton.bones.size();
    std::vector<BoneIndex> parent(count, -1);
    for (std::size_t i = 0; i < count; i++)
        parent[i] = bone_link(skeleton, static_cast<BoneIndex>(i)).parent;
    std::vector<IkBoneTransform> pose(count);
    std::vector<char> done(count, 0);
    for (std::size_t i = 0; i < count; i++) {
        pose[i].position = skeleton.bones[i].origin;
        pose[i].rotation = Quat{};
    }
    for (std::size_t i = 0; i < count; i++) {
        std::vector<std::size_t> chain;
        std::size_t walk = i;
        while (done[walk] == 0) {
            chain.push_back(walk);
            const BoneIndex p = parent[walk];
            if (p < 0)
                break;
            if (std::find(chain.begin(), chain.end(), static_cast<std::size_t>(p)) != chain.end())
                break;
            walk = static_cast<std::size_t>(p);
        }
        for (std::size_t k = chain.size(); k-- > 0;) {
            const std::size_t index = chain[k];
            const BoneIndex p = parent[index];
            if (p >= 0 && done[static_cast<std::size_t>(p)] != 0) {
                const IkBoneTransform &parent_pose = pose[static_cast<std::size_t>(p)];
                const Vec3 local = bone_rest_offset(skeleton, static_cast<BoneIndex>(index));
                pose[index].position = parent_pose.position + quat_rotate(parent_pose.rotation, local);
                pose[index].rotation = parent_pose.rotation;
            } else {
                pose[index].position = skeleton.bones[index].origin;
                pose[index].rotation = Quat{};
            }
            done[index] = 1;
        }
    }
    return pose;
}

TextBuilder &ik_bone_label(TextBuilder &line, const Skeleton &skeleton, BoneIndex bone) {
    if (bone < 0 || static_cast<std::size_t>(bone) >= skeleton.bones.size())
        return line.literal("'(none)' (index ").integer(bone).literal(")");
    const std::string &name = skeleton.bones[static_cast<std::size_t>(bone)].name;
    return line.literal("'").literal(name.empty() ? "(unnamed)" : name).literal("' (index ").integer(bone).literal(")");
}

}
