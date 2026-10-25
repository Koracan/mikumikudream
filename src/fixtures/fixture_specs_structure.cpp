#include "io/pmx_file.h"
#include "io/vmd_file.h"

#include <cstdint>
#include <string>
#include <vector>

#include "fixtures/fixture_specs.h"
#include "fixtures/fixture_specs_builders.h"
#include "fixtures/fixture_specs_makers.h"
#include "mmd/names.h"

namespace mmdm {
namespace fixtures {
namespace {

io::PmxMorph vertex_morph(const std::string &name, const std::string &name_en, io::PmxMorphCategory category) {
    io::PmxMorph morph;
    morph.name = name;
    morph.name_en = name_en;
    morph.category = category;
    morph.type = io::PmxMorphType::Vertex;
    morph.vertex_offsets.push_back(vtx_offset(0, 0.0f, 0.05f, 0.0f));
    morph.vertex_offsets.push_back(vtx_offset(5, 0.0f, -0.05f, 0.0f));
    return morph;
}

io::PmxFrame display_frame(const std::string &name, std::uint8_t special_flag) {
    io::PmxFrame frame;
    frame.name = name;
    frame.name_en = name;
    frame.special_flag = special_flag;
    return frame;
}

void add_bone_element(io::PmxFrame *frame, std::int32_t bone) {
    io::PmxFrameElement element;
    element.target = 0;
    element.index = bone;
    frame->elements.push_back(element);
}

void add_morph_element(io::PmxFrame *frame, std::int32_t morph) {
    io::PmxFrameElement element;
    element.target = 1;
    element.index = morph;
    frame->elements.push_back(element);
}

io::VmdBoneKey bone_key_at(const std::string &name, std::uint32_t frame, float x) {
    io::VmdBoneKey key = bone_key(name, frame, x, 0.0f, 0.0f);
    for (int channel = 0; channel < 4; ++channel)
        key.curve[channel] = curve(20, 20, 107, 107);
    return key;
}

}

Fixture make_structure_groups() {
    Fixture f;
    f.id = "structure-groups";
    f.serves = "02";
    io::PmxFile &m = f.pmx;
    m.model_name = mmd::names::kSampleModelStructureGroup;
    m.model_name_en = f.id;
    m.setting.bone_index_size = 2;
    m.setting.vertex_index_size = 2;
    m.setting.morph_index_size = 1;
    m.bones.push_back(make_bone(mmd::names::kMmdBoneAllParent, "root", -1, 0.0f, 0.0f, 0.0f));
    m.bones.push_back(make_bone(mmd::names::kMmdBoneUpperBody, "spine", 0, 0.0f, 1.0f, 0.0f));
    m.bones.push_back(make_bone(mmd::names::kMmdBoneLeftArm, "arm_l", 1, 0.5f, 1.2f, 0.0f));
    m.bones.push_back(make_bone(mmd::names::kMmdBoneRightArm, "arm_r", 1, -0.5f, 1.2f, 0.0f));
    m.bones.push_back(make_bone(mmd::names::kMmdBoneLeftLeg, "leg_l", 0, 0.3f, 0.2f, 0.0f));
    m.bones.push_back(make_bone(mmd::names::kMmdBoneRightLeg, "leg_r", 0, -0.3f, 0.2f, 0.0f));
    m.bones.push_back(make_bone(mmd::names::kSampleBoneLoose, "loose", 0, 0.0f, 0.5f, 0.4f));
    io::PmxBone ik = make_bone(mmd::names::kMmdBoneLeftLegIk, "leg_ik", 0, 0.3f, 0.2f, 0.0f);
    ik.flags |= io::pmx_bone_flag::kIk;
    ik.ik_target_bone_index = 4;
    ik.ik_loop = 40;
    ik.ik_angle_limit = 2.0f;
    io::PmxIkLink link;
    link.bone_index = 4;
    link.angle_limit = false;
    ik.ik_links.push_back(link);
    m.bones.push_back(ik);

    make_tube(m, 1, 4, 1.0f);
    add_material(m, mmd::names::kSampleMaterialZero, static_cast<std::int32_t>(m.indices.size()));

    m.morphs.push_back(vertex_morph(mmd::names::kMmdMorphBlink, "blink", io::PmxMorphCategory::Eye));
    m.morphs.push_back(vertex_morph(mmd::names::kMmdMorphBrowUp, "brow_up", io::PmxMorphCategory::Eyebrow));
    m.morphs.push_back(vertex_morph(mmd::names::kMmdMorphA, "mouth_a", io::PmxMorphCategory::Mouth));
    m.morphs.push_back(vertex_morph(mmd::names::kMmdMorphBlink2, "blink_system", io::PmxMorphCategory::System));

    io::PmxFrame root = display_frame("Root", 1);
    add_bone_element(&root, 0);
    m.frames.push_back(root);

    io::PmxFrame body = display_frame(mmd::names::kSampleFrameBody, 0);
    add_bone_element(&body, 2);
    add_bone_element(&body, 1);
    m.frames.push_back(body);

    io::PmxFrame expression = display_frame(mmd::names::kSampleFrameExpression, 1);
    for (std::int32_t index = 0; index < static_cast<std::int32_t>(m.morphs.size()); ++index)
        add_morph_element(&expression, index);
    m.frames.push_back(expression);

    io::PmxFrame legs = display_frame(mmd::names::kSampleFrameLegs, 0);
    add_bone_element(&legs, 4);
    add_bone_element(&legs, 5);
    m.frames.push_back(legs);

    f.measures = VmdSegment::kNone;
    f.vmd_kind = VmdKind::kModelMotion;
    io::VmdFile &vmd = f.vmd;
    vmd.version = 2;
    vmd.model_name = m.model_name;
    vmd.bone_keys.push_back(bone_key_at(mmd::names::kMmdBoneUpperBody, 0, 0.0f));
    vmd.bone_keys.push_back(bone_key_at(mmd::names::kMmdBoneUpperBody, 10, 0.1f));
    vmd.bone_keys.push_back(bone_key_at(mmd::names::kMmdBoneUpperBody, 20, 0.2f));
    vmd.bone_keys.push_back(bone_key_at(mmd::names::kMmdBoneLeftArm, 4, 0.0f));
    vmd.bone_keys.push_back(bone_key_at(mmd::names::kMmdBoneLeftArm, 14, 0.0f));
    vmd.bone_keys.push_back(bone_key_at(mmd::names::kMmdBoneLeftLeg, 5, 0.0f));
    vmd.bone_keys.push_back(bone_key_at(mmd::names::kSampleBoneLoose, 7, 0.0f));
    io::VmdMorphKey morph_key;
    morph_key.morph_name = mmd::names::kMmdMorphBlink;
    morph_key.frame = 12;
    morph_key.weight = 0.5f;
    vmd.morph_keys.push_back(morph_key);
    io::VmdIkKey ik_key;
    ik_key.frame = 0;
    ik_key.visible = true;
    io::VmdIkEnable enable;
    enable.bone_name = mmd::names::kMmdBoneLeftLegIk;
    enable.enabled = false;
    ik_key.ik_enables.push_back(enable);
    vmd.ik_keys.push_back(ik_key);
    io::VmdIkKey ik_key_later = ik_key;
    ik_key_later.frame = 30;
    vmd.ik_keys.push_back(ik_key_later);
    return f;
}

}
}
