module;

#include "core/path_text.h"
#include "io/byte_sink.h"
#include "io/text_encoding.h"
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

module mmdm.pmx;

import mmdm.text;

namespace mmdm {
namespace io {
namespace {

constexpr std::uint8_t kSettingCount = 8;
constexpr float kVersion20 = 2.0f;
constexpr float kVersion21 = 2.1f;
const char kMagic[4] = {'P', 'M', 'X', ' '};

struct Writer {
    ByteSink out;
    PmxSetting setting;
    std::string err;
    bool ok = true;

    void fail(const TextBuilder &why) {
        if (ok) {
            ok = false;
            err.assign(why.value());
        }
    }

    void text(const std::string &s) {
        const std::string raw = (setting.encoding == PmxEncoding::Utf16Le) ? utf8_to_utf16le(s) : s;
        out.i32(static_cast<std::int32_t>(raw.size()));
        out.bytes(raw);
    }

    void index(std::int32_t value, std::uint8_t size, const char *what) {
        if (size != 1 && size != 2 && size != 4) {
            fail(TextBuilder().literal(what).literal(": index size must be 1, 2 or 4"));
            return;
        }
        if (!out.index(value, static_cast<int>(size))) {
            fail(TextBuilder()
                     .literal(what)
                     .literal(": index ")
                     .integer(static_cast<long long>(value))
                     .literal(" does not fit in ")
                     .integer(static_cast<long long>(size))
                     .literal(" bytes"));
        }
    }

    void count(std::size_t n, const char *what) {
        if (n > 0x7fffffffu)
            fail(TextBuilder().literal(what).literal(": count too large"));
        out.i32(static_cast<std::int32_t>(n));
    }

    void vec3(const float *v) { out.vec3(v); }
    void vec4(const float *v) { out.vec4(v); }
};

void put_vertex(Writer &w, const PmxVertex &vertex, std::size_t vertex_index) {
    const std::string where = TextBuilder().literal("vertex ").integer(static_cast<long long>(vertex_index)).take();
    w.vec3(vertex.position);
    w.vec3(vertex.normal);
    w.out.f32(vertex.uv[0]);
    w.out.f32(vertex.uv[1]);
    const std::size_t expected_uv = std::size_t(w.setting.additional_uv) * 4;
    if (vertex.additional_uv.size() != expected_uv) {
        w.fail(TextBuilder()
                   .literal(where)
                   .literal(": additional_uv has ")
                   .integer(static_cast<long long>(vertex.additional_uv.size()))
                   .literal(" floats, expected ")
                   .integer(static_cast<long long>(expected_uv))
                   .literal(" (setting.additional_uv * 4)"));
        return;
    }
    for (float value : vertex.additional_uv)
        w.out.f32(value);

    const PmxSkinning &skin = vertex.skinning;
    w.out.u8(static_cast<std::uint8_t>(skin.type));
    switch (skin.type) {
    case PmxSkinningType::BDef1:
        w.index(skin.bone_index[0], w.setting.bone_index_size, "BDEF1 bone");
        break;
    case PmxSkinningType::BDef2:
        w.index(skin.bone_index[0], w.setting.bone_index_size, "BDEF2 bone 1");
        w.index(skin.bone_index[1], w.setting.bone_index_size, "BDEF2 bone 2");
        w.out.f32(skin.bone_weight[0]);
        break;
    case PmxSkinningType::BDef4:
        for (int i = 0; i < 4; ++i)
            w.index(skin.bone_index[i], w.setting.bone_index_size, "BDEF4 bone");
        for (int i = 0; i < 4; ++i)
            w.out.f32(skin.bone_weight[i]);
        break;
    case PmxSkinningType::SDef:
        w.index(skin.bone_index[0], w.setting.bone_index_size, "SDEF bone 1");
        w.index(skin.bone_index[1], w.setting.bone_index_size, "SDEF bone 2");
        w.out.f32(skin.bone_weight[0]);
        w.vec3(skin.sdef_c);
        w.vec3(skin.sdef_r0);
        w.vec3(skin.sdef_r1);
        break;
    case PmxSkinningType::QDef:
        w.fail(TextBuilder().literal(where).literal(": QDEF skinning is read-only; the write side refuses to emit it"));
        break;
    }
    w.out.f32(vertex.edge);
}

void put_material(Writer &w, const PmxMaterial &material) {
    w.text(material.name);
    w.text(material.name_en);
    w.vec4(material.diffuse);
    w.vec3(material.specular);
    w.out.f32(material.specularity);
    w.vec3(material.ambient);
    w.out.u8(material.draw_flag);
    w.vec4(material.edge_color);
    w.out.f32(material.edge_size);
    w.index(material.diffuse_texture_index, w.setting.texture_index_size, "material diffuse texture");
    w.index(material.sphere_texture_index, w.setting.texture_index_size, "material sphere texture");
    w.out.u8(material.sphere_mode);
    w.out.u8(material.common_toon);
    if (material.common_toon != 0) {
        w.out.u8(static_cast<std::uint8_t>(material.toon_texture_index < 0 ? 0 : material.toon_texture_index));
    } else {
        w.index(material.toon_texture_index, w.setting.texture_index_size, "material toon texture");
    }
    w.text(material.memo);
    w.out.i32(material.index_count);
}

void put_bone(Writer &w, const PmxBone &bone) {
    w.text(bone.name);
    w.text(bone.name_en);
    w.vec3(bone.position);
    w.index(bone.parent_index, w.setting.bone_index_size, "bone parent");
    w.out.i32(bone.layer);
    w.out.u16(bone.flags);
    if ((bone.flags & pmx_bone_flag::kTailIsBone) != 0) {
        w.index(bone.tail_bone_index, w.setting.bone_index_size, "bone tail");
    } else {
        w.vec3(bone.tail_offset);
    }
    if ((bone.flags & (pmx_bone_flag::kAppendRotate | pmx_bone_flag::kAppendMove)) != 0) {
        w.index(bone.append_parent_index, w.setting.bone_index_size, "bone append parent");
        w.out.f32(bone.append_weight);
    }
    if ((bone.flags & pmx_bone_flag::kFixedAxis) != 0)
        w.vec3(bone.fixed_axis);
    if ((bone.flags & pmx_bone_flag::kLocalAxis) != 0) {
        w.vec3(bone.local_axis_x);
        w.vec3(bone.local_axis_y);
    }
    if ((bone.flags & pmx_bone_flag::kExternalParent) != 0)
        w.out.i32(bone.external_key);
    if ((bone.flags & pmx_bone_flag::kIk) != 0) {
        w.index(bone.ik_target_bone_index, w.setting.bone_index_size, "IK target");
        w.out.i32(bone.ik_loop);
        w.out.f32(bone.ik_angle_limit);
        w.count(bone.ik_links.size(), "IK link count");
        for (std::size_t i = 0; i < bone.ik_links.size(); ++i) {
            const PmxIkLink &link = bone.ik_links[i];
            w.index(link.bone_index, w.setting.bone_index_size, "IK link bone");
            w.out.u8(link.angle_limit ? 1 : 0);
            if (link.angle_limit) {
                w.vec3(link.limit_min);
                w.vec3(link.limit_max);
            }
        }
    }
}

void put_morph(Writer &w, const PmxMorph &morph, std::size_t index) {
    w.text(morph.name);
    w.text(morph.name_en);
    w.out.u8(static_cast<std::uint8_t>(morph.category));
    w.out.u8(static_cast<std::uint8_t>(morph.type));
    const std::string where = TextBuilder().literal("morph ").integer(static_cast<long long>(index)).take();
    switch (morph.type) {
    case PmxMorphType::Group:
        w.count(morph.group_offsets.size(), "group morph offset count");
        for (const PmxMorphGroupOffset &o : morph.group_offsets) {
            w.index(o.morph_index, w.setting.morph_index_size, "group morph index");
            w.out.f32(o.weight);
        }
        break;
    case PmxMorphType::Vertex:
        w.count(morph.vertex_offsets.size(), "vertex morph offset count");
        for (const PmxMorphVertexOffset &o : morph.vertex_offsets) {
            w.index(o.vertex_index, w.setting.vertex_index_size, "vertex morph index");
            w.vec3(o.offset);
        }
        break;
    case PmxMorphType::Bone:
        w.count(morph.bone_offsets.size(), "bone morph offset count");
        for (const PmxMorphBoneOffset &o : morph.bone_offsets) {
            w.index(o.bone_index, w.setting.bone_index_size, "bone morph index");
            w.vec3(o.translation);
            w.vec4(o.rotation);
        }
        break;
    case PmxMorphType::Uv:
    case PmxMorphType::AdditionalUv1:
    case PmxMorphType::AdditionalUv2:
    case PmxMorphType::AdditionalUv3:
    case PmxMorphType::AdditionalUv4:
        w.count(morph.uv_offsets.size(), "uv morph offset count");
        for (const PmxMorphUvOffset &o : morph.uv_offsets) {
            w.index(o.vertex_index, w.setting.vertex_index_size, "uv morph index");
            w.vec4(o.offset);
        }
        break;
    case PmxMorphType::Flip:
        w.count(morph.flip_offsets.size(), "flip morph offset count");
        for (const PmxMorphFlipOffset &o : morph.flip_offsets) {
            w.index(o.morph_index, w.setting.morph_index_size, "flip morph index");
            w.out.f32(o.value);
        }
        break;
    case PmxMorphType::Impulse:
        w.count(morph.impulse_offsets.size(), "impulse morph offset count");
        for (const PmxMorphImpulseOffset &o : morph.impulse_offsets) {
            w.index(o.rigidbody_index, w.setting.rigidbody_index_size, "impulse rigid body index");
            w.out.u8(o.local ? 1 : 0);
            w.vec3(o.velocity);
            w.vec3(o.torque);
        }
        break;
    case PmxMorphType::Material:
        w.count(morph.material_offsets.size(), "material morph offset count");
        for (const PmxMorphMaterialOffset &o : morph.material_offsets) {
            w.index(o.material_index, w.setting.material_index_size, "material morph material index");
            w.out.u8(o.operation);
            w.vec4(o.diffuse);
            w.vec3(o.specular);
            w.out.f32(o.specularity);
            w.vec3(o.ambient);
            w.out.f32(o.edge_color[0]);
            w.out.f32(o.edge_color[1]);
            w.out.f32(o.edge_color[2]);
            w.out.f32(o.edge_color[3]);
            w.out.f32(o.edge_size);
            w.vec4(o.texture_blend);
            w.vec4(o.sphere_blend);
            w.vec4(o.toon_blend);
        }
        break;
    }
}

void put_frame(Writer &w, const PmxFrame &frame) {
    w.text(frame.name);
    w.text(frame.name_en);
    w.out.u8(frame.special_flag);
    w.count(frame.elements.size(), "frame element count");
    for (const PmxFrameElement &element : frame.elements) {
        w.out.u8(element.target);
        if (element.target == 0) {
            w.index(element.index, w.setting.bone_index_size, "frame bone element");
        } else {
            w.index(element.index, w.setting.morph_index_size, "frame morph element");
        }
    }
}

void put_rigid_body(Writer &w, const PmxRigidBody &body) {
    w.text(body.name);
    w.text(body.name_en);
    w.index(body.bone_index, w.setting.bone_index_size, "rigid body bone");
    w.out.u8(body.group);
    w.out.u16(body.mask);
    w.out.u8(static_cast<std::uint8_t>(body.shape));
    w.vec3(body.size);
    w.vec3(body.position);
    w.vec3(body.rotation);
    w.out.f32(body.mass);
    w.out.f32(body.move_damping);
    w.out.f32(body.rotation_damping);
    w.out.f32(body.restitution);
    w.out.f32(body.friction);
    w.out.u8(static_cast<std::uint8_t>(body.mode));
}

void put_joint(Writer &w, const PmxJoint &joint) {
    w.text(joint.name);
    w.text(joint.name_en);
    w.out.u8(static_cast<std::uint8_t>(joint.type));
    w.index(joint.rigidbody_a, w.setting.rigidbody_index_size, "joint rigid body A");
    w.index(joint.rigidbody_b, w.setting.rigidbody_index_size, "joint rigid body B");
    w.vec3(joint.position);
    w.vec3(joint.rotation);
    w.vec3(joint.translation_limit_min);
    w.vec3(joint.translation_limit_max);
    w.vec3(joint.rotation_limit_min);
    w.vec3(joint.rotation_limit_max);
    w.vec3(joint.spring_translation);
    w.vec3(joint.spring_rotation);
}

void put_soft_body(Writer &w, const PmxSoftBody &body) {
    w.text(body.name);
    w.text(body.name_en);
    w.out.u8(body.shape);
    w.index(body.material_index, w.setting.material_index_size, "soft body material");
    w.out.u8(body.group);
    w.out.u16(body.mask);
    w.out.u8(body.flags);
    w.out.i32(body.blink_distance);
    w.out.i32(body.cluster_count);
    w.out.f32(body.total_mass);
    w.out.f32(body.collision_margin);
    w.out.i32(body.aero_model);
    w.out.f32(body.vcf);
    w.out.f32(body.dp);
    w.out.f32(body.dg);
    w.out.f32(body.lf);
    w.out.f32(body.pr);
    w.out.f32(body.vc);
    w.out.f32(body.df);
    w.out.f32(body.mt);
    w.out.f32(body.chr);
    w.out.f32(body.khr);
    w.out.f32(body.shr);
    w.out.f32(body.ahr);
    w.out.f32(body.srhr_cl);
    w.out.f32(body.skhr_cl);
    w.out.f32(body.sshr_cl);
    w.out.f32(body.sr_splt_cl);
    w.out.f32(body.sk_splt_cl);
    w.out.f32(body.ss_splt_cl);
    w.out.i32(body.v_it);
    w.out.i32(body.p_it);
    w.out.i32(body.d_it);
    w.out.i32(body.c_it);
    w.out.f32(body.lst);
    w.out.f32(body.ast);
    w.out.f32(body.vst);
    w.count(body.anchors.size(), "soft body anchor count");
    for (const PmxSoftBodyAnchor &anchor : body.anchors) {
        w.index(anchor.rigidbody_index, w.setting.rigidbody_index_size, "soft body anchor rigid body");
        w.index(anchor.vertex_index, w.setting.vertex_index_size, "soft body anchor vertex");
        w.out.u8(anchor.near_mode ? 1 : 0);
    }
    w.count(body.pinned_vertices.size(), "soft body pinned vertex count");
    for (std::int32_t index : body.pinned_vertices)
        w.index(index, w.setting.vertex_index_size, "soft body pinned vertex");
}

}

bool write_pmx_bytes(const PmxFile &model, std::vector<std::uint8_t> &out, std::string *err, PmxLayout *layout) {
    Writer w;
    w.setting = model.setting;

    if (model.version != kVersion20 && model.version != kVersion21) {
        if (err != nullptr)
            *err = "PMX version must be 2.0 or 2.1";
        return false;
    }
    if (model.version == kVersion20 && !model.soft_bodies.empty()) {
        if (err != nullptr)
            *err = "soft bodies require PMX 2.1";
        return false;
    }

    PmxLayout offsets;
    offsets.header = w.out.size();
    w.out.bytes(kMagic, 4);
    w.out.f32(model.version);
    w.out.u8(kSettingCount);
    w.out.u8(static_cast<std::uint8_t>(w.setting.encoding));
    w.out.u8(w.setting.additional_uv);
    w.out.u8(w.setting.vertex_index_size);
    w.out.u8(w.setting.texture_index_size);
    w.out.u8(w.setting.material_index_size);
    w.out.u8(w.setting.bone_index_size);
    w.out.u8(w.setting.morph_index_size);
    w.out.u8(w.setting.rigidbody_index_size);

    offsets.model_info = w.out.size();
    w.text(model.model_name);
    w.text(model.model_name_en);
    w.text(model.model_comment);
    w.text(model.model_comment_en);

    offsets.vertices = w.out.size();
    w.count(model.vertices.size(), "vertex count");
    for (std::size_t i = 0; i < model.vertices.size(); ++i) {
        put_vertex(w, model.vertices[i], i);
        if (!w.ok)
            break;
    }

    offsets.indices = w.out.size();
    w.count(model.indices.size(), "index count");
    for (std::int32_t index : model.indices)
        w.index(index, w.setting.vertex_index_size, "face vertex index");

    offsets.textures = w.out.size();
    w.count(model.textures.size(), "texture count");
    for (const std::string &texture : model.textures)
        w.text(texture);

    offsets.materials = w.out.size();
    w.count(model.materials.size(), "material count");
    for (const PmxMaterial &material : model.materials)
        put_material(w, material);

    offsets.bones = w.out.size();
    w.count(model.bones.size(), "bone count");
    for (std::size_t i = 0; i < model.bones.size(); ++i) {
        put_bone(w, model.bones[i]);
        if (!w.ok)
            break;
    }

    offsets.morphs = w.out.size();
    w.count(model.morphs.size(), "morph count");
    for (std::size_t i = 0; i < model.morphs.size(); ++i) {
        put_morph(w, model.morphs[i], i);
        if (!w.ok)
            break;
    }

    offsets.frames = w.out.size();
    w.count(model.frames.size(), "display frame count");
    for (const PmxFrame &frame : model.frames)
        put_frame(w, frame);

    offsets.rigid_bodies = w.out.size();
    w.count(model.rigid_bodies.size(), "rigid body count");
    for (const PmxRigidBody &body : model.rigid_bodies)
        put_rigid_body(w, body);

    offsets.joints = w.out.size();
    w.count(model.joints.size(), "joint count");
    for (const PmxJoint &joint : model.joints)
        put_joint(w, joint);

    if (model.version == kVersion21) {
        offsets.soft_bodies = w.out.size();
        w.count(model.soft_bodies.size(), "soft body count");
        for (const PmxSoftBody &body : model.soft_bodies)
            put_soft_body(w, body);
    } else {
        offsets.soft_bodies = w.out.size();
    }
    offsets.end = w.out.size();

    if (!w.ok) {
        if (err != nullptr)
            *err = w.err;
        return false;
    }
    out.assign(w.out.data().begin(), w.out.data().end());
    if (layout != nullptr)
        *layout = offsets;
    return true;
}

bool write_pmx(const std::string &path, const PmxFile &model, std::string *err, PmxLayout *layout) {
    std::vector<std::uint8_t> bytes;
    if (!write_pmx_bytes(model, bytes, err, layout))
        return false;
    std::ofstream file(from_utf8(path), std::ios::binary | std::ios::trunc);
    if (!file) {
        if (err != nullptr)
            *err = TextBuilder().literal("cannot open for writing: ").literal(path).take();
        return false;
    }
    if (!bytes.empty())
        file.write(reinterpret_cast<const char *>(bytes.data()), std::streamsize(bytes.size()));
    file.close();
    if (!file) {
        if (err != nullptr)
            *err = TextBuilder().literal("write failed: ").literal(path).take();
        return false;
    }
    return true;
}

}
}
