#include "core/model_asset.h"

namespace mmdm {

const char *vertex_bone_type_name(VertexBoneType type) {
    switch (type) {
    case VertexBoneType::Bdef1:
        return "BDEF1";
    case VertexBoneType::Bdef2:
        return "BDEF2";
    case VertexBoneType::Bdef4:
        return "BDEF4";
    case VertexBoneType::Sdef:
        return "SDEF";
    case VertexBoneType::Qdef:
        return "QDEF";
    case VertexBoneType::Unknown:
    default:
        return "UNKNOWN";
    }
}

const char *morph_category_name(MorphCategory category) {
    switch (category) {
    case MorphCategory::System:
        return "system";
    case MorphCategory::Eyebrow:
        return "eyebrow";
    case MorphCategory::Eye:
        return "eye";
    case MorphCategory::Mouth:
        return "mouth";
    case MorphCategory::Other:
        return "other";
    case MorphCategory::Unknown:
    default:
        return "unknown";
    }
}

const char *morph_type_name(MorphType type) {
    switch (type) {
    case MorphType::Group:
        return "group";
    case MorphType::Vertex:
        return "vertex";
    case MorphType::Bone:
        return "bone";
    case MorphType::Texture:
        return "texture";
    case MorphType::Uv1:
        return "uv1";
    case MorphType::Uv2:
        return "uv2";
    case MorphType::Uv3:
        return "uv3";
    case MorphType::Uv4:
        return "uv4";
    case MorphType::Material:
        return "material";
    case MorphType::Flip:
        return "flip";
    case MorphType::Impulse:
        return "impulse";
    case MorphType::Unknown:
    default:
        return "unknown";
    }
}

bool morph_type_changes_the_picture(MorphType type) {
    switch (type) {
    case MorphType::Group:
    case MorphType::Vertex:
    case MorphType::Bone:
        return true;
    case MorphType::Texture:
    case MorphType::Uv1:
    case MorphType::Uv2:
    case MorphType::Uv3:
    case MorphType::Uv4:
    case MorphType::Material:
    case MorphType::Flip:
    case MorphType::Impulse:
    case MorphType::Unknown:
    default:
        return false;
    }
}

const char *rigid_body_mode_name(RigidBodyMode mode) {
    switch (mode) {
    case RigidBodyMode::FollowBone:
        return "follow-bone";
    case RigidBodyMode::Physics:
        return "physics";
    case RigidBodyMode::PhysicsAndBone:
        return "physics-and-bone";
    case RigidBodyMode::Unknown:
    default:
        return "unknown";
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
