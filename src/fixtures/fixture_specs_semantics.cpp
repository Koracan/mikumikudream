#include "operators/registry.h"

#include "core/sha256.h"
#include "fixtures/probe.h"
#include "io/pmx_file.h"
#include "io/text_encoding.h"
#include "io/vmd_file.h"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

#include "fixtures/fixture_specs.h"

#include "fixtures/fixture_specs.h"
#include "fixtures/fixture_specs_builders.h"
#include "fixtures/fixture_specs_makers.h"
#include "mmd/names.h"

namespace mmdm {
namespace fixtures {

namespace {

io::VmdFile make_dense_translation_motion(const std::string &model_name, const std::string &bone,
                                          std::uint32_t last_frame, float sx, float sy, float sz) {
    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = model_name;
    for (std::uint32_t frame = 0; frame <= last_frame; ++frame) {
        io::VmdBoneKey key = bone_key(bone, frame, sx * float(frame), sy * float(frame), sz * float(frame));
        for (int c = 0; c < 4; ++c)
            key.curve[c] = curve(20, 20, 107, 107);
        vmd.bone_keys.push_back(key);
    }
    return vmd;
}

io::VmdFile make_dense_z_rotation_motion(const std::string &model_name, const std::string &bone,
                                         std::uint32_t last_frame, float degrees_per_frame) {
    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = model_name;
    for (std::uint32_t frame = 0; frame <= last_frame; ++frame) {
        const float half = 3.14159265358979323846f / 180.0f * degrees_per_frame * float(frame) * 0.5f;
        io::VmdBoneKey key = bone_key(bone, frame, 0.0f, 0.0f, 0.0f);
        key.rotation[2] = std::sin(half);
        key.rotation[3] = std::cos(half);
        for (int c = 0; c < 4; ++c)
            key.curve[c] = curve(20, 20, 107, 107);
        vmd.bone_keys.push_back(key);
    }
    return vmd;
}

}

namespace {

io::PmxFile make_pendulum_model() {
    io::PmxFile m;
    m.model_name = mmd::names::kSampleModelPendulum90;
    m.setting.bone_index_size = 1;
    m.setting.rigidbody_index_size = 1;
    m.bones.push_back(make_bone(mmd::names::kMmdBoneAllParent, "root", -1, 0.0f, 0.0f, 0.0f));
    m.bones.push_back(make_bone(mmd::names::kSampleBonePivot, "pivot", 0, 0.0f, 1.0f, 0.0f));
    m.bones.push_back(make_bone(mmd::names::kSampleBoneRod, "rod", 1, 0.5f, 1.0f, 0.0f));
    m.bones.push_back(make_bone(mmd::names::kSampleBoneTip, "tip", 2, 1.0f, 1.0f, 0.0f));
    make_tube(m, 2, 2, 0.2f);
    m.textures.push_back("tex/fixture.png");
    add_material(m, mmd::names::kSampleMaterialZero, static_cast<std::int32_t>(m.indices.size()));
    add_test_vertex_morph(m);
    add_root_frame(m, true);
    io::PmxRigidBody pivot;
    pivot.name = mmd::names::kSampleBonePivot;
    pivot.name_en = "pivot";
    pivot.bone_index = 1;
    pivot.group = 0;
    pivot.mask = 0xffff;
    pivot.shape = io::PmxShape::Sphere;
    pivot.size[0] = 0.05f;
    pivot.position[1] = 1.0f;
    pivot.mass = 0.0f;
    pivot.mode = io::PmxPhysicsMode::Static;
    m.rigid_bodies.push_back(pivot);
    io::PmxRigidBody rod;
    rod.name = mmd::names::kSampleBoneRod;
    rod.name_en = "rod";
    rod.bone_index = 2;
    rod.group = 1;
    rod.mask = 0x0003;
    rod.shape = io::PmxShape::Capsule;
    rod.size[0] = 0.05f;
    rod.size[1] = 0.25f;
    rod.position[0] = 0.5f;
    rod.position[1] = 1.0f;
    rod.rotation[2] = -1.5707963f;
    rod.mass = 1.0f;
    rod.move_damping = 0.01f;
    rod.rotation_damping = 0.02f;
    rod.mode = io::PmxPhysicsMode::Dynamic;
    m.rigid_bodies.push_back(rod);
    return m;
}

io::VmdFile make_pendulum_motion(const std::string &model_name, const std::string &pivot, const std::string &rod) {
    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = model_name;
    io::VmdBoneKey hold = bone_key(rod, 0, 0.0f, 0.0f, 0.0f);
    for (int c = 0; c < 4; ++c)
        hold.curve[c] = curve(20, 20, 107, 107);
    vmd.bone_keys.push_back(hold);
    io::VmdBoneKey still = bone_key(pivot, 0, 0.0f, 0.0f, 0.0f);
    for (int c = 0; c < 4; ++c)
        still.curve[c] = curve(20, 20, 107, 107);
    vmd.bone_keys.push_back(still);
    return vmd;
}

}

Fixture make_append_translate() {
    Fixture f;
    f.id = "append-translate";
    f.serves = "C3";
    io::PmxFile &m = f.pmx;
    m.model_name = mmd::names::kSampleBoneTranslationAppend;
    m.model_name_en = f.id;
    m.setting.bone_index_size = 1;
    m.bones.push_back(make_bone(mmd::names::kMmdBoneAllParent, "root", -1, 0.0f, 0.0f, 0.0f));
    m.bones.push_back(make_bone(mmd::names::kSampleBoneTranslationAppendParent, "append_parent", 0, 0.0f, 1.0f, 0.0f));
    io::PmxBone child_full =
        make_bone(mmd::names::kSampleBoneTranslationAppendChild1, "append_child_1", 0, 1.0f, 1.0f, 0.0f);
    child_full.flags |= io::pmx_bone_flag::kAppendMove;
    child_full.append_parent_index = 1;
    child_full.append_weight = 1.0f;
    m.bones.push_back(child_full);
    io::PmxBone child_half =
        make_bone(mmd::names::kSampleBoneTranslationAppendChild2, "append_child_05", 0, 2.0f, 1.0f, 0.0f);
    child_half.flags |= io::pmx_bone_flag::kAppendMove;
    child_half.append_parent_index = 1;
    child_half.append_weight = 0.5f;
    m.bones.push_back(child_half);
    m.bones.push_back(make_bone(mmd::names::kSampleBoneControl, "control", 0, 1.0f, 0.5f, 0.0f));
    make_tube(m, 1, 4, 0.2f);
    m.textures.push_back("tex/fixture.png");
    add_material(m, mmd::names::kSampleMaterialZero, static_cast<std::int32_t>(m.indices.size()));
    add_test_vertex_morph(m);
    add_root_frame(m, true);
    f.vmd = make_dense_translation_motion(m.model_name, original_bone_name(m, "append_parent"), 30, 0.3f, 0.0f, 0.0f);
    return f;
}

Fixture make_append_keys() {
    Fixture f;
    f.id = "append-keys";
    f.serves = "19,38,39";
    io::PmxFile &m = f.pmx;
    m.model_name = mmd::names::kSampleModelAppendKey;
    m.model_name_en = f.id;
    m.bones.push_back(make_bone(mmd::names::kMmdBoneAllParent, "root", -1, 0.0f, 0.0f, 0.0f));
    m.bones.push_back(make_bone(mmd::names::kSampleBoneTranslationAppendParent, "append_parent", 0, 0.0f, 1.0f, 0.0f));
    io::PmxBone rotate_child =
        make_bone(mmd::names::kSampleBoneRotationAppendChild, "append_rotate_child", 1, 0.0f, 2.0f, 0.0f);
    rotate_child.flags |= io::pmx_bone_flag::kAppendRotate;
    rotate_child.append_parent_index = 1;
    rotate_child.append_weight = 0.6f;
    m.bones.push_back(rotate_child);
    io::PmxBone move_child =
        make_bone(mmd::names::kSampleBoneTranslationAppendChild, "append_move_child", 1, 0.6f, 1.6f, 0.0f);
    move_child.flags |= io::pmx_bone_flag::kAppendMove;
    move_child.append_parent_index = 1;
    move_child.append_weight = 0.5f;
    m.bones.push_back(move_child);
    m.bones.push_back(make_bone(mmd::names::kSampleBoneControl, "control", 1, -0.6f, 1.6f, 0.0f));
    make_tube(m, 1, 4, 0.2f);
    m.textures.push_back("tex/fixture.png");
    add_material(m, mmd::names::kSampleMaterialZero, static_cast<std::int32_t>(m.indices.size()));
    add_test_vertex_morph(m);
    add_root_frame(m, true);

    const float rot30x = 0.25881905f;
    const float cos30x = 0.96592583f;
    const float rot45y = 0.38268343f;
    const float cos45y = 0.92387953f;
    const std::uint32_t last = 20;

    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = m.model_name;
    vmd.bone_keys.push_back(bone_key(original_bone_name(m, "append_parent"), 0, 0.0f, 0.0f, 0.0f));
    io::VmdBoneKey parent_end = bone_key(original_bone_name(m, "append_parent"), last, 0.5f, 0.0f, 0.0f);
    parent_end.rotation[0] = rot30x;
    parent_end.rotation[3] = cos30x;
    vmd.bone_keys.push_back(parent_end);
    vmd.bone_keys.push_back(bone_key(original_bone_name(m, "append_rotate_child"), 0, 0.0f, 0.0f, 0.0f));
    io::VmdBoneKey rotate_end = bone_key(original_bone_name(m, "append_rotate_child"), last, 0.0f, 0.0f, 0.0f);
    rotate_end.rotation[1] = rot45y;
    rotate_end.rotation[3] = cos45y;
    vmd.bone_keys.push_back(rotate_end);
    vmd.bone_keys.push_back(bone_key(original_bone_name(m, "append_move_child"), 0, 0.0f, 0.0f, 0.0f));
    vmd.bone_keys.push_back(bone_key(original_bone_name(m, "append_move_child"), last, 0.0f, 0.0f, 0.25f));
    vmd.bone_keys.push_back(bone_key(original_bone_name(m, "control"), 0, 0.0f, 0.0f, 0.0f));
    io::VmdBoneKey control_end = bone_key(original_bone_name(m, "control"), last, 0.0f, 0.0f, 0.0f);
    control_end.rotation[1] = rot45y;
    control_end.rotation[3] = cos45y;
    vmd.bone_keys.push_back(control_end);
    f.vmd = vmd;
    return f;
}

Fixture make_ik_toggle(bool enabled, bool with_camera, const std::string &id) {
    Fixture f = make_single_leg_ik();
    f.id = id;
    f.has_pmx = false;
    f.serves = with_camera ? "16" : "16,24";
    f.measures = VmdSegment::kIk;
    if (with_camera) {
        f.known_pollution = legacy_camera_violation_with_ik();
    } else {
        f.vmd.camera_keys.clear();
        f.known_pollution.clear();
    }
    for (io::VmdIkKey &key : f.vmd.ik_keys)
        for (io::VmdIkEnable &entry : key.ik_enables)
            entry.enabled = enabled;
    return f;
}

Fixture make_deform_after_physics() {
    Fixture f;
    f.id = "deform-after-physics";
    f.serves = "C5";
    io::PmxFile &m = f.pmx;
    m.model_name = mmd::names::kSampleBonePhysicsAfter;
    m.model_name_en = f.id;
    m.setting.bone_index_size = 1;
    m.setting.rigidbody_index_size = 1;
    m.bones.push_back(make_bone(mmd::names::kMmdBoneAllParent, "root", -1, 0.0f, 0.0f, 0.0f));
    io::PmxBone flagged =
        make_bone(mmd::names::kSampleBonePhysicsParentYes, "physics_parent_flagged", 0, 0.0f, 1.0f, -0.4f);
    flagged.flags |= io::pmx_bone_flag::kDeformAfterPhysics;
    m.bones.push_back(flagged);
    m.bones.push_back(make_bone(mmd::names::kSampleBoneDownstreamYes, "downstream_flagged", 1, 0.0f, 0.7f, -0.4f));
    m.bones.push_back(make_bone(mmd::names::kSampleBonePhysicsParentNo, "physics_parent_plain", 0, 0.0f, 1.0f, 0.4f));
    m.bones.push_back(make_bone(mmd::names::kSampleBoneDownstreamNo, "downstream_plain", 3, 0.0f, 0.7f, 0.4f));
    make_tube(m, 1, 4, 0.2f);
    m.textures.push_back("tex/fixture.png");
    add_material(m, mmd::names::kSampleMaterialZero, static_cast<std::int32_t>(m.indices.size()));
    add_test_vertex_morph(m);
    add_root_frame(m, true);
    io::PmxRigidBody ground;
    ground.name = mmd::names::kSampleBoneGround;
    ground.name_en = "ground";
    ground.bone_index = 0;
    ground.group = 0;
    ground.mask = 0xffff;
    ground.shape = io::PmxShape::Box;
    ground.size[0] = 10.0f;
    ground.size[1] = 0.1f;
    ground.size[2] = 10.0f;
    ground.position[1] = -0.1f;
    ground.mass = 0.0f;
    ground.friction = 0.9f;
    ground.mode = io::PmxPhysicsMode::Static;
    m.rigid_bodies.push_back(ground);
    for (int which = 0; which < 2; ++which) {
        io::PmxRigidBody body;
        body.name = which == 0 ? mmd::names::kSampleBoneRigidBodyYes : mmd::names::kSampleBoneRigidBodyNo;
        body.name_en = which == 0 ? "body_flagged" : "body_plain";
        body.bone_index = which == 0 ? 1 : 3;
        body.group = which == 0 ? 1 : 2;
        body.mask = which == 0 ? 0x0001 : 0x0002;
        body.shape = io::PmxShape::Sphere;
        body.size[0] = 0.15f;
        body.position[1] = 1.0f;
        body.position[2] = which == 0 ? -0.4f : 0.4f;
        body.mass = 1.0f;
        body.move_damping = 0.02f;
        body.rotation_damping = 0.05f;
        body.restitution = 0.3f;
        body.friction = 0.5f;
        body.mode = io::PmxPhysicsMode::DynamicWithBonePosition;
        m.rigid_bodies.push_back(body);
    }
    io::VmdFile vmd =
        make_dense_translation_motion(m.model_name, mmd::names::kSampleBonePhysicsParentYes, 30, 0.04f, 0.0f, 0.0f);
    io::VmdFile second =
        make_dense_translation_motion(m.model_name, mmd::names::kSampleBonePhysicsParentNo, 30, 0.04f, 0.0f, 0.0f);
    vmd.bone_keys.insert(vmd.bone_keys.end(), second.bone_keys.begin(), second.bone_keys.end());
    io::VmdFile down_a = make_dense_z_rotation_motion(m.model_name, mmd::names::kSampleBoneDownstreamYes, 30, 2.0f);
    io::VmdFile down_b = make_dense_z_rotation_motion(m.model_name, mmd::names::kSampleBoneDownstreamNo, 30, 2.0f);
    vmd.bone_keys.insert(vmd.bone_keys.end(), down_a.bone_keys.begin(), down_a.bone_keys.end());
    vmd.bone_keys.insert(vmd.bone_keys.end(), down_b.bone_keys.begin(), down_b.bone_keys.end());
    f.vmd = vmd;
    return f;
}

Fixture make_sdef_skin() {
    Fixture f;
    f.id = "sdef-skin";
    f.serves = "14";
    io::PmxFile &m = f.pmx;
    m.model_name = mmd::names::kSampleModelSdefElbow;
    m.model_name_en = f.id;
    m.setting.bone_index_size = 1;
    m.bones.push_back(make_bone(mmd::names::kMmdBoneAllParent, "root", -1, 0.0f, 0.0f, 0.0f));
    m.bones.push_back(make_bone(mmd::names::kSampleBoneArmRoot, "upper_arm", 0, 0.0f, 1.0f, 0.0f));
    m.bones.push_back(make_bone(mmd::names::kSampleBoneElbow, "elbow", 1, 0.5f, 1.0f, 0.0f));
    make_tube(m, 1, 2, 0.2f);
    m.textures.push_back("tex/fixture.png");
    add_material(m, mmd::names::kSampleMaterialZero, static_cast<std::int32_t>(m.indices.size()));
    const float shared_position[3] = {0.35f, 1.0f, 0.0f};
    for (int which = 0; which < 2; ++which) {
        io::PmxVertex &v = m.vertices[21 + std::size_t(which)];
        v.position[0] = shared_position[0];
        v.position[1] = shared_position[1];
        v.position[2] = shared_position[2];
        v.normal[0] = 1.0f;
        v.normal[1] = 0.0f;
        v.normal[2] = 0.0f;
        v.skinning.type = which == 0 ? io::PmxSkinningType::BDef2 : io::PmxSkinningType::SDef;
        v.skinning.bone_index[0] = 1;
        v.skinning.bone_index[1] = 2;
        v.skinning.bone_weight[0] = 0.5f;
        v.skinning.bone_weight[1] = 0.5f;
        if (which == 1) {
            v.skinning.sdef_c[0] = 0.5f;
            v.skinning.sdef_c[1] = 1.0f;
            v.skinning.sdef_c[2] = 0.0f;
            v.skinning.sdef_r0[0] = 0.35f;
            v.skinning.sdef_r0[1] = 1.0f;
            v.skinning.sdef_r0[2] = 0.0f;
            v.skinning.sdef_r1[0] = 0.35f;
            v.skinning.sdef_r1[1] = 1.0f;
            v.skinning.sdef_r1[2] = 0.0f;
        }
    }
    add_test_vertex_morph(m);
    add_root_frame(m, true);
    f.vmd = make_dense_z_rotation_motion(m.model_name, mmd::names::kSampleBoneElbow, 40, 3.0f);
    return f;
}

Fixture make_pendulum_tilt() {
    Fixture f;
    f.id = "pendulum-tilt";
    f.serves = "C5";
    io::PmxFile &m = f.pmx;
    m = make_pendulum_model();
    m.model_name_en = f.id;
    io::PmxJoint joint;
    joint.name = mmd::names::kSampleJointP2P;
    joint.name_en = "p2p";
    joint.type = io::PmxJointType::Point2Point;
    joint.rigidbody_a = 0;
    joint.rigidbody_b = 1;
    joint.position[1] = 1.0f;
    m.joints.push_back(joint);
    f.vmd = make_pendulum_motion(m.model_name, original_bone_name(m, "pivot"), original_bone_name(m, "rod"));
    return f;
}

Fixture make_pendulum_free() {
    Fixture f;
    f.id = "pendulum-free";
    f.serves = "C5";
    io::PmxFile &m = f.pmx;
    m = make_pendulum_model();
    m.model_name_en = f.id;
    f.vmd = make_pendulum_motion(m.model_name, original_bone_name(m, "pivot"), original_bone_name(m, "rod"));
    return f;
}

Fixture make_camera_motion() {
    Fixture f;
    f.id = "camera-only";
    f.has_pmx = false;
    f.serves = "03,24";
    f.vmd_kind = VmdKind::kCameraMotion;
    f.measures = VmdSegment::kCamera;
    f.vmd.version = 2;
    f.vmd.model_name = mmd::names::kSampleModelCamera;
    add_camera_track(f.vmd, 30);
    return f;
}

}
}
