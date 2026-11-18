#include "fixtures/probe.h"

#include "io/pmx_file.h"
#include "mmd/names.h"

#include <cmath>
#include <cstdio>
#include <filesystem>
#include <string>
#include <vector>

namespace {

int g_ok = 0;
int g_fail = 0;

void check(bool condition, const std::string &what) {
    if (condition) {
        ++g_ok;
        std::printf("[OK] %s\n", what.c_str());
    } else {
        ++g_fail;
        std::printf("[FAIL] %s\n", what.c_str());
    }
}

void make_mesh(mmdm::io::PmxFile &model) {
    const int segments = 12;
    for (int ring = 0; ring < 2; ++ring) {
        for (int i = 0; i < segments; ++i) {
            const float angle = 6.2831853f * float(i) / float(segments);
            const float x = 0.25f * std::cos(angle);
            const float z = 0.25f * std::sin(angle);
            const float y = ring == 0 ? 0.5f : 0.0f;
            mmdm::io::PmxVertex v;
            v.position[0] = x;
            v.position[1] = y;
            v.position[2] = z;
            v.normal[0] = x;
            v.normal[1] = 0.0f;
            v.normal[2] = z;
            v.uv[0] = float(i) / float(segments);
            v.uv[1] = float(ring);
            v.additional_uv = {0.1f, 0.2f, 0.3f, 0.4f};
            const std::size_t n = model.vertices.size();
            if (n % 3 == 0) {
                v.skinning.type = mmdm::io::PmxSkinningType::BDef1;
                v.skinning.bone_index[0] = 1;
                v.skinning.bone_weight[0] = 1.0f;
            } else if (n % 3 == 1) {
                v.skinning.type = mmdm::io::PmxSkinningType::BDef2;
                v.skinning.bone_index[0] = 1;
                v.skinning.bone_index[1] = 2;
                v.skinning.bone_weight[0] = 0.75f;
                v.skinning.bone_weight[1] = 0.25f;
            } else {
                v.skinning.type = mmdm::io::PmxSkinningType::BDef4;
                v.skinning.bone_index[0] = 0;
                v.skinning.bone_index[1] = 1;
                v.skinning.bone_index[2] = 2;
                v.skinning.bone_index[3] = 3;
                v.skinning.bone_weight[0] = 0.4f;
                v.skinning.bone_weight[1] = 0.3f;
                v.skinning.bone_weight[2] = 0.2f;
                v.skinning.bone_weight[3] = 0.1f;
            }
            v.edge = 0.5f;
            model.vertices.push_back(v);
        }
    }
    for (int i = 0; i < segments; ++i) {
        const std::int32_t a = i;
        const std::int32_t b = (i + 1) % segments;
        model.indices.insert(model.indices.end(), {a, b, a + segments});
        model.indices.insert(model.indices.end(), {b, b + segments, a + segments});
    }
}

mmdm::io::PmxFile make_spec() {
    mmdm::io::PmxFile model;
    model.version = 2.0f;
    model.setting.encoding = mmdm::io::PmxEncoding::Utf16Le;
    model.setting.additional_uv = 1;
    model.setting.vertex_index_size = 2;
    model.setting.texture_index_size = 1;
    model.setting.material_index_size = 1;
    model.setting.bone_index_size = 1;
    model.setting.morph_index_size = 1;
    model.setting.rigidbody_index_size = 1;
    model.model_name = mmdm::mmd::names::kSampleModelSelftest;
    model.model_name_en = "io selftest";
    model.model_comment = "PMX writer selftest: the purpose of this file is in its comment field";
    model.model_comment_en = "pmx write side selftest";
    make_mesh(model);
    model.textures.push_back("tex/selftest.png");

    mmdm::io::PmxMaterial m0;
    m0.name = mmdm::mmd::names::kSampleMaterialZero;
    m0.diffuse_texture_index = 0;
    m0.sphere_texture_index = -1;
    m0.index_count = static_cast<std::int32_t>(model.indices.size());
    model.materials.push_back(m0);
    mmdm::io::PmxMaterial m1;
    m1.name = mmdm::mmd::names::kSampleMaterialOne;
    m1.common_toon = 1;
    m1.toon_texture_index = 3;
    m1.index_count = 0;
    model.materials.push_back(m1);

    using namespace mmdm::io;
    PmxBone root;
    root.name = mmdm::mmd::names::kMmdBoneAllParent;
    root.name_en = "root";
    root.parent_index = -1;
    root.layer = 0;
    root.flags = pmx_bone_flag::kRotatable | pmx_bone_flag::kMovable | pmx_bone_flag::kVisible;
    root.tail_offset[1] = 1.0f;
    model.bones.push_back(root);

    PmxBone spine;
    spine.name = mmdm::mmd::names::kMmdBoneUpperBody;
    spine.parent_index = 0;
    spine.layer = 1;
    spine.flags = pmx_bone_flag::kRotatable | pmx_bone_flag::kMovable | pmx_bone_flag::kVisible |
                  pmx_bone_flag::kAppendRotate | pmx_bone_flag::kAppendMove | pmx_bone_flag::kDeformAfterPhysics;
    spine.append_parent_index = 0;
    spine.append_weight = 0.5f;
    spine.tail_bone_index = 2;
    spine.flags |= pmx_bone_flag::kTailIsBone;
    model.bones.push_back(spine);

    PmxBone neck;
    neck.name = mmdm::mmd::names::kMmdBoneNeck;
    neck.parent_index = 1;
    neck.layer = 2;
    neck.flags = pmx_bone_flag::kRotatable | pmx_bone_flag::kVisible | pmx_bone_flag::kFixedAxis |
                 pmx_bone_flag::kLocalAxis | pmx_bone_flag::kExternalParent;
    neck.fixed_axis[0] = 0.0f;
    neck.fixed_axis[1] = 1.0f;
    neck.fixed_axis[2] = 0.0f;
    neck.local_axis_x[0] = 0.0f;
    neck.local_axis_x[1] = 0.0f;
    neck.local_axis_x[2] = 1.0f;
    neck.local_axis_y[0] = 1.0f;
    neck.local_axis_y[1] = 0.0f;
    neck.local_axis_y[2] = 0.0f;
    neck.external_key = 7;
    model.bones.push_back(neck);

    PmxBone foot;
    foot.name = mmdm::mmd::names::kMmdBoneLeftLeg;
    foot.parent_index = 1;
    foot.layer = 3;
    foot.flags = pmx_bone_flag::kRotatable | pmx_bone_flag::kMovable | pmx_bone_flag::kVisible;
    foot.tail_offset[2] = 0.5f;
    model.bones.push_back(foot);

    PmxBone knee;
    knee.name = mmdm::mmd::names::kMmdBoneLeftKnee;
    knee.parent_index = 3;
    knee.layer = 3;
    knee.flags = pmx_bone_flag::kRotatable | pmx_bone_flag::kVisible;
    knee.tail_offset[1] = -0.4f;
    model.bones.push_back(knee);

    PmxBone ik;
    ik.name = mmdm::mmd::names::kMmdBoneLeftLegIk;
    ik.parent_index = 0;
    ik.layer = 3;
    ik.flags = pmx_bone_flag::kRotatable | pmx_bone_flag::kMovable | pmx_bone_flag::kVisible | pmx_bone_flag::kIk;
    ik.ik_target_bone_index = 4;
    ik.ik_loop = 40;
    ik.ik_angle_limit = 2.0f;
    PmxIkLink link;
    link.bone_index = 4;
    link.angle_limit = true;
    link.limit_min[0] = -3.1415927f;
    link.limit_min[1] = 0.0f;
    link.limit_min[2] = 0.0f;
    link.limit_max[0] = -0.0087f;
    link.limit_max[1] = 0.0f;
    link.limit_max[2] = 0.0f;
    ik.ik_links.push_back(link);
    PmxIkLink link2;
    link2.bone_index = 3;
    link2.angle_limit = false;
    ik.ik_links.push_back(link2);
    model.bones.push_back(ik);

    PmxMorph vertex_morph;
    vertex_morph.name = mmdm::mmd::names::kMmdMorphSmile;
    vertex_morph.category = PmxMorphCategory::Mouth;
    vertex_morph.type = PmxMorphType::Vertex;
    vertex_morph.vertex_offsets.push_back({0, {0.0f, 0.1f, 0.0f}});
    vertex_morph.vertex_offsets.push_back({5, {0.0f, -0.1f, 0.0f}});
    model.morphs.push_back(vertex_morph);

    PmxMorph flip;
    flip.name = mmdm::mmd::names::kMmdMorphFlip;
    flip.category = PmxMorphCategory::Other;
    flip.type = PmxMorphType::Flip;
    flip.flip_offsets.push_back({0, 0.5f});
    model.morphs.push_back(flip);

    PmxFrame frame;
    frame.name = "Root";
    frame.special_flag = 1;
    frame.elements.push_back({0, 0});
    frame.elements.push_back({1, 0});
    model.frames.push_back(frame);

    PmxRigidBody ground;
    ground.name = mmdm::mmd::names::kSampleBoneGround;
    ground.bone_index = 0;
    ground.group = 0;
    ground.mask = 0xffff;
    ground.shape = PmxShape::Box;
    ground.size[0] = 10.0f;
    ground.size[1] = 0.1f;
    ground.size[2] = 10.0f;
    ground.mass = 0.0f;
    ground.move_damping = 0.5f;
    ground.rotation_damping = 0.5f;
    ground.restitution = 0.1f;
    ground.friction = 0.9f;
    ground.mode = PmxPhysicsMode::Static;
    model.rigid_bodies.push_back(ground);

    PmxRigidBody ball;
    ball.name = mmdm::mmd::names::kSampleRigidBodyBall;
    ball.bone_index = 1;
    ball.group = 1;
    ball.mask = 0x0001;
    ball.shape = PmxShape::Sphere;
    ball.size[0] = 0.1f;
    ball.mass = 1.5f;
    ball.move_damping = 0.02f;
    ball.rotation_damping = 0.03f;
    ball.restitution = 0.4f;
    ball.friction = 0.5f;
    ball.mode = PmxPhysicsMode::Dynamic;
    model.rigid_bodies.push_back(ball);

    PmxRigidBody capsule;
    capsule.name = mmdm::mmd::names::kSampleRigidBodyCapsule;
    capsule.bone_index = 2;
    capsule.group = 2;
    capsule.mask = 0x0003;
    capsule.shape = PmxShape::Capsule;
    capsule.size[0] = 0.05f;
    capsule.size[1] = 0.2f;
    capsule.mass = 0.8f;
    capsule.mode = PmxPhysicsMode::DynamicWithBonePosition;
    model.rigid_bodies.push_back(capsule);

    PmxJoint p2p;
    p2p.name = "P2P";
    p2p.type = PmxJointType::Point2Point;
    p2p.rigidbody_a = 1;
    p2p.rigidbody_b = 2;
    p2p.position[1] = 0.5f;
    model.joints.push_back(p2p);

    PmxJoint spring;
    spring.name = mmdm::mmd::names::kSampleJointSixDofSpring;
    spring.type = PmxJointType::Generic6DofSpring;
    spring.rigidbody_a = 0;
    spring.rigidbody_b = 1;
    spring.translation_limit_min[0] = -1.0f;
    spring.translation_limit_max[0] = 1.0f;
    spring.rotation_limit_min[1] = -0.5f;
    spring.rotation_limit_max[1] = 0.5f;
    spring.spring_translation[0] = 10.0f;
    spring.spring_rotation[2] = 2.5f;
    model.joints.push_back(spring);
    return model;
}

}

int pmx_selftest(const char *out_dir, int *ok, int *fail) {
    const mmdm::io::PmxFile spec = make_spec();
    const std::filesystem::path path = std::filesystem::path(out_dir) / "selftest.pmx";
    std::string err;
    mmdm::io::PmxLayout layout;
    if (!mmdm::io::write_pmx(path.string(), spec, &err, &layout)) {
        std::printf("[FAIL] write_pmx: %s\n", err.c_str());
        ++g_fail;
        *ok += g_ok;
        *fail += g_fail;
        return g_fail;
    }

    std::vector<std::uint8_t> bytes;
    if (!mmdm::fixtures::read_file_bytes(path.string(), bytes, &err)) {
        std::printf("[FAIL] read_file_bytes: %s\n", err.c_str());
        ++g_fail;
        *ok += g_ok;
        *fail += g_fail;
        return g_fail;
    }
    check(layout.bones > layout.model_info && layout.end == bytes.size(),
          "layout offsets are consistent with the file size (end = " + std::to_string(layout.end) + ")");

    mmdm::io::PmxFile got;
    const bool parsed = mmdm::fixtures::parse_pmx(bytes, got, &err);
    check(parsed, "independent byte parser accepts the written PMX" + (parsed ? std::string() : (" (" + err + ")")));
    if (parsed) {
        std::vector<std::string> problems;
        mmdm::fixtures::compare_pmx(got, spec, problems);
        if (!problems.empty()) {
            for (const std::string &problem : problems)
                std::printf("[FAIL] field mismatch: %s\n", problem.c_str());
        }
        check(problems.empty(),
              "field-by-field comparison against the spec: " + std::to_string(problems.size()) + " mismatches");
        std::vector<std::string> semantic;
        mmdm::fixtures::validate_pmx(got, semantic);
        for (const std::string &problem : semantic)
            std::printf("[FAIL] semantic: %s\n", problem.c_str());
        check(semantic.empty(), "semantic validation (index ranges): " + std::to_string(semantic.size()) + " problems");
    }

    std::vector<std::uint8_t> again;
    mmdm::io::write_pmx_bytes(spec, again, nullptr, nullptr);
    check(again == bytes, "same input -> bit-identical PMX bytes (determinism)");

    std::vector<std::uint8_t> truncated(bytes.begin(), bytes.begin() + std::ptrdiff_t(layout.bones + 20));
    mmdm::io::PmxFile junk;
    std::string trunc_err;
    const bool rejected = !mmdm::fixtures::parse_pmx(truncated, junk, &trunc_err);
    check(rejected, "truncated-in-bones PMX is rejected with a reason: " + trunc_err);

    mmdm::io::PmxFile bad = spec;
    bad.rigid_bodies[1].bone_index = 200;
    std::vector<std::uint8_t> bad_bytes;
    std::string bad_err;
    const bool wrote = mmdm::io::write_pmx_bytes(bad, bad_bytes, &bad_err, nullptr);
    mmdm::io::PmxFile bad_got;
    std::vector<std::string> bad_problems;
    if (wrote && mmdm::fixtures::parse_pmx(bad_bytes, bad_got, &bad_err)) {
        mmdm::fixtures::validate_pmx(bad_got, bad_problems);
    }
    check(!bad_problems.empty(), "rigid body pointing at a missing bone is reported by validation: " +
                                     (bad_problems.empty() ? std::string("(not reported)") : bad_problems[0]));

    *ok += g_ok;
    *fail += g_fail;
    return g_fail;
}
