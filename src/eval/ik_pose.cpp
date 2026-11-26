#include "eval/ik_pose.h"

#include "core/text_builder.h"
#include "eval/ik_cli_text.h"

#include <algorithm>
#include <cmath>

namespace mmdm {
namespace {

std::vector<BoneIndex> sanitized_parents(const DeformSkeleton &skeleton) {
    const std::size_t count = skeleton.bones.size();
    std::vector<BoneIndex> parent(count, -1);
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
    return parent;
}

}

std::vector<IkBoneTransform> ik_rest_world_pose(const DeformSkeleton &skeleton) {
    const std::vector<BoneIndex> parent = sanitized_parents(skeleton);
    const std::size_t count = skeleton.bones.size();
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
                const Vec3 local = skeleton.bones[index].origin - skeleton.bones[static_cast<std::size_t>(p)].origin;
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

BoneIndex ik_resolve_bone(const DeformSkeleton &skeleton, const std::string &token, std::string &error) {
    const std::string name = ik_trim(token);
    if (name.empty()) {
        error = "empty bone name";
        return -1;
    }
    long long index = 0;
    if (ik_parse_int(name, index)) {
        if (index < 0 || static_cast<std::size_t>(index) >= skeleton.bones.size()) {
            refuse(&error, TextBuilder()
                               .literal("bone index ")
                               .literal(name)
                               .literal(" is not in this model (0..")
                               .integer(static_cast<long long>(skeleton.bones.size() - 1))
                               .literal(")"));
            return -1;
        }
        return static_cast<BoneIndex>(index);
    }
    for (std::size_t i = 0; i < skeleton.bones.size(); i++) {
        if (skeleton.bones[i].name == name)
            return static_cast<BoneIndex>(i);
    }
    for (std::size_t i = 0; i < skeleton.bones.size(); i++) {
        if (skeleton.bones[i].name_en == name)
            return static_cast<BoneIndex>(i);
    }
    TextBuilder why;
    why.literal("no bone named '").literal(name).literal("' in this model; bones are: ");
    for (std::size_t i = 0; i < skeleton.bones.size() && i < 24; i++) {
        if (i != 0)
            why.literal(", ");
        why.literal(skeleton.bones[i].name);
        if (!skeleton.bones[i].name_en.empty())
            why.literal(" (").literal(skeleton.bones[i].name_en).literal(")");
    }
    if (skeleton.bones.size() > 24)
        why.literal(", ...");
    refuse(&error, why);
    return -1;
}

TextBuilder &ik_bone_label(TextBuilder &line, const DeformSkeleton &skeleton, BoneIndex bone) {
    if (bone < 0 || static_cast<std::size_t>(bone) >= skeleton.bones.size())
        return line.literal("'(none)' (index ").integer(bone).literal(")");
    const std::string &name = skeleton.bones[static_cast<std::size_t>(bone)].name;
    return line.literal("'").literal(name.empty() ? "(unnamed)" : name).literal("' (index ").integer(bone).literal(")");
}

}
