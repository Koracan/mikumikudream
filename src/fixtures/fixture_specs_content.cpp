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

std::vector<std::uint8_t> non_canonical_block(const io::VmdBezier curve[4], unsigned salt) {
    const std::array<std::uint8_t, io::kVmdBoneInterpolationSize> block = io::canonical_bone_interpolation_block(curve);
    static const std::size_t kSlack[] = {2, 3, 15, 31, 46, 47, 61, 62, 63};
    std::vector<std::uint8_t> out(block.begin(), block.end());
    const std::size_t at = kSlack[salt % (sizeof(kSlack) / sizeof(kSlack[0]))];
    out[at] = static_cast<std::uint8_t>(1 + (salt * 37u) % 254u);
    return out;
}

io::VmdBoneKey content_key(const std::string &name, std::uint32_t frame, float x, float y, float z,
                           const io::VmdBezier curves[4], unsigned salt, bool non_canonical) {
    io::VmdBoneKey key;
    key.bone_name = name;
    key.frame = frame;
    key.position[0] = x;
    key.position[1] = y;
    key.position[2] = z;
    for (int c = 0; c < 4; ++c)
        key.curve[c] = curves[c];
    if (non_canonical)
        key.raw_interpolation = non_canonical_block(curves, salt);
    return key;
}

io::VmdBezier content_curves(unsigned salt, int channel) {
    io::VmdBezier c;
    c.x1 = static_cast<std::uint8_t>(12 + (salt * 7u + static_cast<unsigned>(channel) * 11u) % 100u);
    c.y1 = static_cast<std::uint8_t>(8 + (salt * 13u + static_cast<unsigned>(channel) * 5u) % 110u);
    c.x2 = static_cast<std::uint8_t>(100 + (salt * 3u + static_cast<unsigned>(channel) * 17u) % 27u);
    c.y2 = static_cast<std::uint8_t>(100 + (salt * 5u + static_cast<unsigned>(channel) * 3u) % 20u);
    return c;
}

std::vector<std::uint32_t> frames_step(std::uint32_t from, std::uint32_t to, std::uint32_t step) {
    std::vector<std::uint32_t> out;
    for (std::uint32_t f = from; f <= to; f += step)
        out.push_back(f);
    return out;
}

std::vector<std::uint32_t> frames_with_ends(const std::vector<std::uint32_t> &extra) {
    std::vector<std::uint32_t> out;
    out.push_back(0);
    out.insert(out.end(), extra.begin(), extra.end());
    out.push_back(620);
    return out;
}

struct ContentBoneSchedule {
    std::string name;
    std::vector<std::uint32_t> frames;
};

}

Fixture make_content_rich() {
    Fixture f;
    f.id = "content-rich";
    f.serves = "17,18,20,23,25,32,33,35,36,37";
    io::PmxFile &m = f.pmx;
    m.model_name = mmd::names::kSampleModelContentRich;
    m.model_name_en = f.id;
    m.setting.bone_index_size = 2;
    m.setting.vertex_index_size = 2;
    m.bones.push_back(make_bone(mmd::names::kMmdBoneAllParent, "root", -1, 0.0f, 0.0f, 0.0f));
    m.bones.push_back(make_bone(mmd::names::kMmdBoneLeftLeg, "hip", 0, 0.5f, 0.75f, 0.0f));
    m.bones.push_back(make_bone(mmd::names::kMmdBoneLeftKnee, "knee", 1, 0.5f, 0.42f, 0.0f));
    m.bones.push_back(make_bone(mmd::names::kMmdBoneLeftAnkle, "ankle", 2, 0.5f, 0.08f, 0.0f));
    m.bones.push_back(make_bone(mmd::names::kMmdBoneLeftToe, "toe", 3, 0.5f, 0.02f, 0.15f));
    io::PmxBone ik = make_bone(mmd::names::kMmdBoneLeftLegIk, "leg_ik", 0, 0.5f, 0.75f, 0.0f);
    ik.flags |= io::pmx_bone_flag::kIk;
    ik.ik_target_bone_index = 3;
    ik.ik_loop = 40;
    ik.ik_angle_limit = 2.0f;
    io::PmxIkLink knee_link;
    knee_link.bone_index = 2;
    knee_link.angle_limit = true;
    knee_link.limit_min[0] = -3.1415927f;
    knee_link.limit_min[1] = 0.0f;
    knee_link.limit_min[2] = 0.0f;
    knee_link.limit_max[0] = -0.0087f;
    knee_link.limit_max[1] = 0.0f;
    knee_link.limit_max[2] = 0.0f;
    ik.ik_links.push_back(knee_link);
    io::PmxIkLink hip_link;
    hip_link.bone_index = 1;
    hip_link.angle_limit = false;
    ik.ik_links.push_back(hip_link);
    m.bones.push_back(ik);
    m.bones.push_back(make_bone(mmd::names::kSampleBoneParent, "append_parent", 0, 0.0f, 0.5f, 0.0f));
    io::PmxBone rotate_child =
        make_bone(mmd::names::kSampleBoneRotationAppendChild, "rotate_child", 6, 0.0f, 1.0f, 0.0f);
    rotate_child.flags |= io::pmx_bone_flag::kAppendRotate;
    rotate_child.append_parent_index = 6;
    rotate_child.append_weight = 0.6f;
    m.bones.push_back(rotate_child);
    io::PmxBone move_child =
        make_bone(mmd::names::kSampleBoneTranslationAppendChild, "move_child", 7, 0.0f, 1.5f, 0.0f);
    move_child.flags |= io::pmx_bone_flag::kAppendMove | io::pmx_bone_flag::kAppendRotate;
    move_child.append_parent_index = 7;
    move_child.append_weight = 0.35f;
    m.bones.push_back(move_child);
    m.bones.push_back(make_bone(mmd::names::kMmdBoneCenter, "center", 0, 0.0f, 0.9f, 0.0f));
    m.bones.push_back(make_bone(mmd::names::kMmdBoneUpperBody, "upper", 9, 0.0f, 1.1f, 0.0f));
    m.bones.push_back(make_bone(mmd::names::kMmdBoneNeck, "neck", 10, 0.0f, 1.4f, 0.0f));
    m.bones.push_back(make_bone(mmd::names::kMmdBoneHead, "head", 11, 0.0f, 1.6f, 0.0f));
    m.bones.push_back(make_bone(mmd::names::kMmdBoneLeftArm, "arm_l", 10, 0.4f, 1.3f, 0.0f));
    m.bones.push_back(make_bone(mmd::names::kMmdBoneLeftElbow, "elbow_l", 13, 0.8f, 1.2f, 0.0f));
    m.bones.push_back(make_bone(mmd::names::kMmdBoneLeftWrist, "wrist_l", 14, 1.2f, 1.1f, 0.0f));
    make_tube(m, 1, 4, 0.2f);
    m.textures.push_back("tex/fixture.png");
    add_material(m, mmd::names::kSampleMaterialZero, static_cast<std::int32_t>(m.indices.size()));
    add_test_vertex_morph(m);
    add_root_frame(m, true);
    f.measures = VmdSegment::kNone;
    f.vmd_kind = VmdKind::kModelMotion;

    const std::vector<ContentBoneSchedule> schedule = {
        {original_bone_name(m, "leg_ik"), frames_with_ends({300})},
        {original_bone_name(m, "center"), frames_with_ends(frames_step(480, 540, 2))},
        {original_bone_name(m, "upper"), frames_with_ends(frames_step(20, 600, 20))},
        {original_bone_name(m, "head"), frames_with_ends({})},
        {original_bone_name(m, "arm_l"), frames_with_ends(frames_step(50, 550, 50))},
        {original_bone_name(m, "elbow_l"), frames_with_ends(frames_step(40, 600, 40))},
        {original_bone_name(m, "wrist_l"), frames_with_ends({100, 250, 380, 500})},
        {original_bone_name(m, "append_parent"), frames_with_ends({310})},
        {original_bone_name(m, "rotate_child"), frames_with_ends({310})},
        {original_bone_name(m, "move_child"), frames_with_ends({310})},
        {original_bone_name(m, "knee"), frames_with_ends({})},
        {original_bone_name(m, "ankle"), frames_with_ends({})},
    };
    struct Pending {
        std::size_t bone_slot = 0;
        std::uint32_t frame = 0;
        unsigned salt = 0;
    };
    std::vector<Pending> pending;
    unsigned salt = 0;
    for (std::size_t slot = 0; slot < schedule.size(); ++slot) {
        for (std::uint32_t frame : schedule[slot].frames) {
            Pending item;
            item.bone_slot = slot;
            item.frame = frame;
            item.salt = salt++;
            pending.push_back(item);
        }
    }
    std::stable_sort(pending.begin(), pending.end(), [](const Pending &a, const Pending &b) {
        if (a.frame != b.frame)
            return a.frame < b.frame;
        return a.bone_slot < b.bone_slot;
    });
    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = m.model_name;
    for (const Pending &item : pending) {
        io::VmdBezier curves[4];
        for (int c = 0; c < 4; ++c)
            curves[c] = content_curves(item.salt, c);
        const float x = static_cast<float>(item.salt % 17) * 0.01f;
        const float y = static_cast<float>((item.salt * 3u) % 11) * 0.02f;
        const float z = static_cast<float>((item.salt * 5u) % 7) * 0.03f;
        const bool non_canonical = item.frame != 0;
        vmd.bone_keys.push_back(
            content_key(schedule[item.bone_slot].name, item.frame, x, y, z, curves, item.salt, non_canonical));
    }
    io::VmdIkKey ik0;
    ik0.frame = 0;
    ik0.visible = true;
    io::VmdIkEnable enable0;
    enable0.bone_name = original_bone_name(m, "leg_ik");
    enable0.enabled = false;
    ik0.ik_enables.push_back(enable0);
    vmd.ik_keys.push_back(ik0);
    io::VmdIkKey ik1 = ik0;
    ik1.frame = 300;
    ik1.ik_enables[0].enabled = true;
    vmd.ik_keys.push_back(ik1);
    io::VmdIkKey ik2 = ik0;
    ik2.frame = 620;
    vmd.ik_keys.push_back(ik2);
    f.vmd = vmd;
    return f;
}

Fixture make_degenerate_clamp() {
    Fixture f;
    f.id = "degenerate-clamp";
    f.serves = "05,08";
    io::PmxFile &m = f.pmx;
    m.model_name = mmd::names::kSampleModelDegenerateGrip;
    m.model_name_en = f.id;
    m.setting.bone_index_size = 1;
    m.bones.push_back(make_bone(mmd::names::kMmdBoneAllParent, "root", -1, 0.0f, 0.0f, 0.0f));
    m.bones.push_back(make_bone(mmd::names::kSampleRigidBodyThinPlate, "plate", 0, 0.0f, 1.0f, 0.0f));
    m.bones.push_back(make_bone(mmd::names::kSampleRigidBodyPiercingSphere, "sphere", 0, 0.0f, 1.05f, 0.06f));
    m.bones.push_back(make_bone(mmd::names::kSampleRigidBodyAngularDamping, "angular_clamp", 0, 3.0f, 1.0f, 0.0f));
    m.bones.push_back(make_bone(mmd::names::kSampleRigidBodyLinearDamping, "linear_clamp", 0, 5.0f, 1.0f, 0.0f));
    m.bones.push_back(make_bone(mmd::names::kSampleRigidBodyLegalHigh, "legal_high", 0, 7.0f, 1.0f, 0.0f));
    m.bones.push_back(make_bone(mmd::names::kSampleRigidBodyZeroFriction, "zero_friction", 0, 9.0f, 1.0f, 0.0f));
    m.bones.push_back(make_bone(mmd::names::kSampleRigidBodyHugeMass, "huge_mass", 0, 11.0f, 1.0f, 0.0f));
    m.bones.push_back(make_bone(mmd::names::kSampleBoneMotionHolder, "motion_holder", 0, 0.0f, 2.0f, 0.0f));
    make_tube(m, 1, 4, 0.2f);
    m.textures.push_back("tex/fixture.png");
    add_material(m, mmd::names::kSampleMaterialZero, static_cast<std::int32_t>(m.indices.size()));
    add_test_vertex_morph(m);
    add_root_frame(m, true);
    f.measures = VmdSegment::kNone;
    f.vmd_kind = VmdKind::kModelMotion;

    const auto add_body = [&m](const std::string &name, const std::string &name_en, std::int32_t bone,
                               io::PmxShape shape, float sx, float sy, float sz, float px, float py, float pz,
                               float mass, float move_damping, float rotation_damping, float restitution,
                               float friction, io::PmxPhysicsMode mode) {
        io::PmxRigidBody rb;
        rb.name = name;
        rb.name_en = name_en;
        rb.bone_index = bone;
        rb.group = 0;
        rb.mask = 0xffff;
        rb.shape = shape;
        rb.size[0] = sx;
        rb.size[1] = sy;
        rb.size[2] = sz;
        rb.position[0] = px;
        rb.position[1] = py;
        rb.position[2] = pz;
        rb.mass = mass;
        rb.move_damping = move_damping;
        rb.rotation_damping = rotation_damping;
        rb.restitution = restitution;
        rb.friction = friction;
        rb.mode = mode;
        m.rigid_bodies.push_back(rb);
    };
    add_body(mmd::names::kSampleRigidBodyThinPlate, "plate", 1, io::PmxShape::Box, 0.3f, 0.3f, 0.0f, 0.0f, 1.0f, 0.0f,
             0.0f, 0.0f, 0.0f, 0.0f, 0.5f, io::PmxPhysicsMode::Static);
    add_body(mmd::names::kSampleRigidBodyPiercingSphere, "sphere", 2, io::PmxShape::Sphere, 0.15f, 0.0f, 0.0f, 0.0f,
             1.05f, 0.06f, 0.0f, 0.0f, 0.0f, 0.0f, 0.5f, io::PmxPhysicsMode::Static);
    add_body(mmd::names::kSampleRigidBodyAngularDamping, "angular_clamp", 3, io::PmxShape::Sphere, 0.15f, 0.0f, 0.0f,
             3.0f, 0.5f, 0.0f, 1.0f, 0.05f, 2.0f, 0.2f, 0.5f, io::PmxPhysicsMode::Dynamic);
    add_body(mmd::names::kSampleRigidBodyLinearDamping, "linear_clamp", 4, io::PmxShape::Sphere, 0.15f, 0.0f, 0.0f,
             5.0f, 1.0f, 0.0f, 1.0f, 1.5f, 0.05f, 0.2f, 0.5f, io::PmxPhysicsMode::Dynamic);
    add_body(mmd::names::kSampleRigidBodyLegalHigh, "legal_high", 5, io::PmxShape::Sphere, 0.15f, 0.0f, 0.0f, 7.0f,
             1.0f, 0.0f, 1.0f, 0.9999f, 0.99f, 0.2f, 0.5f, io::PmxPhysicsMode::Dynamic);
    add_body(mmd::names::kSampleRigidBodyZeroFriction, "zero_friction", 6, io::PmxShape::Sphere, 0.15f, 0.0f, 0.0f,
             9.0f, 1.0f, 0.0f, 1.0f, 0.05f, 0.05f, 0.0f, 0.0f, io::PmxPhysicsMode::Dynamic);
    add_body(mmd::names::kSampleRigidBodyHugeMass, "huge_mass", 7, io::PmxShape::Sphere, 0.15f, 0.0f, 0.0f, 11.0f, 1.0f,
             0.0f, 1e30f, 0.05f, 0.05f, 0.2f, 0.5f, io::PmxPhysicsMode::Dynamic);

    const std::string holder = original_bone_name(m, "motion_holder");
    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = m.model_name;
    io::VmdBoneKey k0 = bone_key(holder, 0, 0.0f, 0.0f, 0.0f);
    for (int c = 0; c < 4; ++c)
        k0.curve[c] = curve(20, 20, 107, 107);
    io::VmdBoneKey k1 = bone_key(holder, 30, 0.0f, -0.5f, 0.0f);
    for (int c = 0; c < 4; ++c)
        k1.curve[c] = curve(20, 20, 107, 107);
    vmd.bone_keys.push_back(k0);
    vmd.bone_keys.push_back(k1);
    io::VmdIkKey ik0;
    ik0.frame = 0;
    ik0.visible = true;
    io::VmdIkEnable enable0;
    enable0.bone_name = holder;
    enable0.enabled = false;
    ik0.ik_enables.push_back(enable0);
    vmd.ik_keys.push_back(ik0);
    io::VmdIkKey ik1 = ik0;
    ik1.frame = 30;
    ik1.ik_enables[0].enabled = true;
    vmd.ik_keys.push_back(ik1);
    f.vmd = vmd;
    return f;
}

Fixture make_two_key_attribution() {
    Fixture f;
    f.id = "two-key-attribution";
    f.has_pmx = false;
    f.serves = "18,55";
    f.measures = VmdSegment::kNone;
    f.vmd_kind = VmdKind::kModelMotion;
    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = mmd::names::kSampleModelLeftLegIk;
    const io::VmdBezier slow_start[4] = {curve(110, 10, 120, 120), curve(110, 10, 120, 120), curve(110, 10, 120, 120),
                                         curve(110, 10, 120, 120)};
    const io::VmdBezier hard_start[4] = {curve(10, 110, 20, 120), curve(10, 110, 20, 120), curve(10, 110, 20, 120),
                                         curve(10, 110, 20, 120)};
    const std::string bone = mmd::names::kMmdBoneAllParent;
    io::VmdBoneKey k0 = bone_key(bone, 0, 0.0f, 0.0f, 0.0f);
    for (int c = 0; c < 4; ++c)
        k0.curve[c] = slow_start[c];
    io::VmdBoneKey k1 = bone_key(bone, 30, 0.0f, 2.0f, 0.0f);
    k1.rotation[1] = 0.70710678f;
    k1.rotation[3] = 0.70710678f;
    for (int c = 0; c < 4; ++c)
        k1.curve[c] = hard_start[c];
    vmd.bone_keys.push_back(k0);
    vmd.bone_keys.push_back(k1);
    f.vmd = vmd;
    return f;
}

Fixture make_shrinkable_tail() {
    Fixture f;
    f.id = "shrinkable-tail";
    f.has_pmx = false;
    f.serves = "17,20,33,36";
    f.measures = VmdSegment::kNone;
    f.vmd_kind = VmdKind::kModelMotion;
    const auto zero_then = [](std::vector<std::uint32_t> frames) {
        std::vector<std::uint32_t> out;
        out.push_back(0);
        out.insert(out.end(), frames.begin(), frames.end());
        return out;
    };
    const auto zero_then_end = [](std::vector<std::uint32_t> frames) {
        std::vector<std::uint32_t> out;
        out.push_back(0);
        out.insert(out.end(), frames.begin(), frames.end());
        out.push_back(620);
        return out;
    };
    const std::vector<ContentBoneSchedule> schedule = {
        {mmd::names::kMmdBoneLeftLegIk, zero_then({300})},
        {mmd::names::kMmdBoneCenter, zero_then_end(frames_step(480, 540, 2))},
        {mmd::names::kMmdBoneUpperBody, zero_then(frames_step(20, 600, 20))},
        {mmd::names::kMmdBoneHead, zero_then_end({})},
        {mmd::names::kMmdBoneLeftArm, zero_then(frames_step(50, 550, 50))},
        {mmd::names::kMmdBoneLeftElbow, zero_then(frames_step(40, 600, 40))},
        {mmd::names::kMmdBoneLeftWrist, zero_then({100, 250, 380, 500})},
        {mmd::names::kMmdBoneAllParent, zero_then({310})},
        {mmd::names::kMmdBoneLeftToe, zero_then({310})},
        {mmd::names::kMmdBoneNeck, zero_then({310})},
        {mmd::names::kMmdBoneLeftKnee, {0}},
        {mmd::names::kMmdBoneLeftAnkle, {0}},
    };
    const std::uint32_t kBadNameFrames[] = {605, 608};
    struct Pending {
        std::size_t bone_slot = 0;
        std::uint32_t frame = 0;
        unsigned salt = 0;
    };
    std::vector<Pending> pending;
    unsigned salt = 0;
    for (std::size_t slot = 0; slot < schedule.size(); ++slot) {
        for (std::uint32_t frame : schedule[slot].frames) {
            Pending item;
            item.bone_slot = slot;
            item.frame = frame;
            item.salt = salt++;
            pending.push_back(item);
        }
    }
    for (std::uint32_t frame : kBadNameFrames) {
        Pending item;
        item.bone_slot = schedule.size();
        item.frame = frame;
        item.salt = salt++;
        pending.push_back(item);
    }
    std::stable_sort(pending.begin(), pending.end(), [](const Pending &a, const Pending &b) {
        if (a.frame != b.frame)
            return a.frame < b.frame;
        return a.bone_slot < b.bone_slot;
    });
    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = mmd::names::kSampleModelContentRich;
    for (const Pending &item : pending) {
        io::VmdBezier curves[4];
        for (int c = 0; c < 4; ++c)
            curves[c] = content_curves(item.salt, c);
        const float x = static_cast<float>(item.salt % 17) * 0.01f;
        const float y = static_cast<float>((item.salt * 3u) % 11) * 0.02f;
        const float z = static_cast<float>((item.salt * 5u) % 7) * 0.03f;
        const bool non_canonical = item.frame != 0;
        const std::string name = item.bone_slot < schedule.size() ? schedule[item.bone_slot].name : std::string();
        io::VmdBoneKey key = content_key(name, item.frame, x, y, z, curves, item.salt, non_canonical);
        if (item.bone_slot == schedule.size()) {
            static const std::uint8_t kBadName[io::kVmdNameFieldSize] = {0xeb, 0xff, 0, 0, 0, 0, 0, 0,
                                                                         0,    0,    0, 0, 0, 0, 0};
            key.raw_name_field.assign(kBadName, kBadName + io::kVmdNameFieldSize);
        }
        vmd.bone_keys.push_back(key);
    }
    io::VmdIkKey ik0;
    ik0.frame = 0;
    ik0.visible = true;
    io::VmdIkEnable enable0;
    enable0.bone_name = mmd::names::kMmdBoneLeftLegIk;
    enable0.enabled = false;
    ik0.ik_enables.push_back(enable0);
    vmd.ik_keys.push_back(ik0);
    io::VmdIkKey ik1 = ik0;
    ik1.frame = 300;
    ik1.ik_enables[0].enabled = true;
    vmd.ik_keys.push_back(ik1);
    io::VmdIkKey ik2 = ik0;
    ik2.frame = 610;
    vmd.ik_keys.push_back(ik2);
    io::VmdMorphKey morph;
    morph.morph_name = mmd::names::kSampleMorphTestPushUp;
    morph.frame = 615;
    morph.weight = 1.0f;
    vmd.morph_keys.push_back(morph);
    f.vmd = vmd;
    return f;
}
}
}
