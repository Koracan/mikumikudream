module;

#include <array>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <span>
#include <string>
#include <unordered_map>
#include <vector>

module mmdm.model;

import mmdm.types;
import mmdm.text;

namespace mmdm {
std::string AssetKey::text() const {
    return TextBuilder()
        .literal(path)
        .literal("/bytes:")
        .integer(static_cast<long long>(size))
        .literal("/written:")
        .integer(modified)
        .take();
}

std::string model_identity_text(int identity) { return TextBuilder().literal("#").integer(identity).take(); }

std::string model_label_text(int identity, const std::string &name) {
    TextBuilder text;
    text.literal("#").integer(identity);
    if (!name.empty())
        text.literal(" ").literal(name);
    return text.take();
}

bool bone_is_driven_by_physics(const ModelAsset &asset, BoneIndex bone) {
    if (bone < 0)
        return false;
    for (const RigidBody &body : asset.rigid_bodies) {
        if (body.bone != bone)
            continue;
        if (body.mode == RigidBodyMode::Physics || body.mode == RigidBodyMode::PhysicsAndBone)
            return true;
    }
    return false;
}

bool morph_type_changes_picture(MorphType type) {
    switch (type) {
    case MorphType::Group:
    case MorphType::Vertex:
    case MorphType::Bone:
    case MorphType::Material:
        return true;
    case MorphType::Texture:
    case MorphType::Uv1:
    case MorphType::Uv2:
    case MorphType::Uv3:
    case MorphType::Uv4:
    case MorphType::Flip:
    case MorphType::Impulse:
    case MorphType::Unknown:
    default:
        return false;
    }
}

const char *joint_type_name(JointType type) {
    switch (type) {
    case JointType::Spring6Dof:
        return "spring-6dof";
    case JointType::Dof6:
        return "dof6";
    case JointType::P2P:
        return "p2p";
    case JointType::ConeTwist:
        return "cone-twist";
    case JointType::Slider:
        return "slider";
    case JointType::Hinge:
        return "hinge";
    case JointType::Unknown:
    default:
        return "unknown";
    }
}

const char *rigid_body_shape_name(RigidBodyShape shape) {
    switch (shape) {
    case RigidBodyShape::Sphere:
        return "sphere";
    case RigidBodyShape::Box:
        return "box";
    case RigidBodyShape::Capsule:
        return "capsule";
    case RigidBodyShape::Unknown:
    default:
        return "unknown";
    }
}
}
