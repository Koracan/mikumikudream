#include "eval/ik_pose.h"

#include "eval/ik_cli_text.h"

#include <algorithm>
#include <cmath>

namespace mmdm {
namespace {

// （净化过的）父骨：越界 / 自环 / 成环一律当根。与 skeleton_evaluator.cpp:137-159 和
// internal_ik.cpp:152-177 同一套防御（畸变骨架不能把这条路径挂死）。
std::vector<BoneIndex> sanitized_parents(const DeformSkeleton& skeleton) {
    const std::size_t count = skeleton.bones.size();
    std::vector<BoneIndex> parent(count, -1);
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
    return parent;
}

}  // namespace

std::vector<IkBoneTransform> ik_world_pose_from_evaluation(const std::vector<BonePose>& bones) {
    std::vector<IkBoneTransform> pose(bones.size());
    for (std::size_t i = 0; i < bones.size(); i++) {
        // 行主序矩阵的平移在 3/7/11（eval/math.h 的布局约定）。
        pose[i].position = Vec3{bones[i].world.m[3], bones[i].world.m[7], bones[i].world.m[11]};
        pose[i].rotation = quat_normalize(quat_from_mat4(bones[i].world));
    }
    return pose;
}

std::vector<IkBoneTransform> ik_rest_world_pose(const DeformSkeleton& skeleton) {
    const std::vector<BoneIndex> parent = sanitized_parents(skeleton);
    const std::size_t count = skeleton.bones.size();
    std::vector<IkBoneTransform> pose(count);
    std::vector<char> done(count, 0);
    for (std::size_t i = 0; i < count; i++) {
        pose[i].position = skeleton.bones[i].origin;
        pose[i].rotation = Quat{};
    }
    // 沿父链从根向下累加（与 internal_ik 算子的 --initial rest 同一个意思：静置的「局部偏移」按父的
    // 世界旋转摆到世界位置；静置没有旋转，所以世界旋转全是单位四元数）。
    for (std::size_t i = 0; i < count; i++) {
        std::vector<std::size_t> chain;
        std::size_t walk = i;
        while (done[walk] == 0) {
            chain.push_back(walk);
            const BoneIndex p = parent[walk];
            if (p < 0) break;
            if (std::find(chain.begin(), chain.end(), static_cast<std::size_t>(p)) != chain.end()) break;
            walk = static_cast<std::size_t>(p);
        }
        for (std::size_t k = chain.size(); k-- > 0;) {
            const std::size_t index = chain[k];
            const BoneIndex p = parent[index];
            if (p >= 0 && done[static_cast<std::size_t>(p)] != 0) {
                const IkBoneTransform& parent_pose = pose[static_cast<std::size_t>(p)];
                const Vec3 local = skeleton.bones[index].origin - skeleton.bones[static_cast<std::size_t>(p)].origin;
                pose[index].position = parent_pose.position + quat_rotate(parent_pose.rotation, local);
                pose[index].rotation = parent_pose.rotation;   // 静置没有旋转：世界旋转沿父链原样传下去
            } else {
                pose[index].position = skeleton.bones[index].origin;
                pose[index].rotation = Quat{};
            }
            done[index] = 1;
        }
    }
    return pose;
}

BoneIndex ik_resolve_bone(const DeformSkeleton& skeleton, const std::string& token, std::string& error) {
    const std::string name = ik_trim(token);
    if (name.empty()) {
        error = "empty bone name";
        return -1;
    }
    long long index = 0;
    if (ik_parse_int(name, index)) {
        if (index < 0 || static_cast<std::size_t>(index) >= skeleton.bones.size()) {
            error = "bone index " + name + " is not in this model (0.." + std::to_string(skeleton.bones.size() - 1) + ")";
            return -1;
        }
        return static_cast<BoneIndex>(index);
    }
    for (std::size_t i = 0; i < skeleton.bones.size(); i++) {
        if (skeleton.bones[i].name == name) return static_cast<BoneIndex>(i);
    }
    for (std::size_t i = 0; i < skeleton.bones.size(); i++) {
        if (skeleton.bones[i].name_en == name) return static_cast<BoneIndex>(i);
    }
    std::string available;
    for (std::size_t i = 0; i < skeleton.bones.size() && i < 24; i++) {
        available += (i == 0 ? "" : ", ") + skeleton.bones[i].name;
        if (!skeleton.bones[i].name_en.empty()) available += " (" + skeleton.bones[i].name_en + ")";
    }
    error = "no bone named '" + name + "' in this model; bones are: " + available +
            (skeleton.bones.size() > 24 ? ", ..." : "");
    return -1;
}

std::string ik_bone_label(const DeformSkeleton& skeleton, BoneIndex bone) {
    if (bone < 0 || static_cast<std::size_t>(bone) >= skeleton.bones.size()) {
        return "'(none)' (index " + std::to_string(bone) + ")";
    }
    const std::string& name = skeleton.bones[static_cast<std::size_t>(bone)].name;
    return "'" + (name.empty() ? std::string("(unnamed)") : name) + "' (index " + std::to_string(bone) + ")";
}

float ik_rotation_angle(const Quat& a, const Quat& b) {
    const float dot_value = a.x * b.x + a.y * b.y + a.z * b.z + a.w * b.w;
    const float sign = dot_value < 0.0f ? -1.0f : 1.0f;
    const float dx = a.x - sign * b.x;
    const float dy = a.y - sign * b.y;
    const float dz = a.z - sign * b.z;
    const float dw = a.w - sign * b.w;
    const float distance = std::sqrt(dx * dx + dy * dy + dz * dz + dw * dw);
    return 4.0f * std::asin(std::fmin(1.0f, 0.5f * distance));
}

}  // namespace mmdm
