import mmdm.pmx;
#include "fixtures/dsl/spec_sections.h"

namespace mmdm {
namespace fixtures {
namespace dsl {
namespace {

const Choice kMorphCategories[] = {{"system", 0}, {"eyebrow", 1}, {"eye", 2}, {"mouth", 3}, {"other", 4}, {nullptr, 0}};

// 这张表就是写侧认的形态，与 io::PmxMorphType 同号。
const Choice kMorphTypes[] = {
    {"group", 0},          {"vertex", 1},         {"bone", 2},           {"uv", 3},
    {"additional_uv1", 4}, {"additional_uv2", 5}, {"additional_uv3", 6}, {"additional_uv4", 7},
    {"material", 8},       {"flip", 9},           {"impulse", 10},       {nullptr, 0}};
const Choice kMaterialMorphOperations[] = {{"multiply", 0}, {"add", 1}, {nullptr, 0}};

const Choice kRigidBodyShapes[] = {{"sphere", 0}, {"box", 1}, {"capsule", 2}, {nullptr, 0}};
const Choice kPhysicsModes[] = {{"static", 0}, {"dynamic", 1}, {"dynamic_with_bone_position", 2}, {nullptr, 0}};
const Choice kJointTypes[] = {{"generic6dof_spring", 0},
                              {"generic6dof", 1},
                              {"point2point", 2},
                              {"cone_twist", 3},
                              {"slider", 4},
                              {"hinge", 5},
                              {nullptr, 0}};
const Choice kSoftBodyShapes[] = {{"tri_mesh", 0}, {"rope", 1}, {nullptr, 0}};
// 位值来自 io::pmx_soft_body_flag。
const Choice kSoftBodyFlags[] = {{"blnk", 0x01}, {"cluster", 0x02}, {"link", 0x04}, {nullptr, 0}};

const FieldRow kMorphFields[] = {
    {"name", FieldKind::kName, slot_of<&io::PmxMorph::name>, 1, nullptr},
    {"name_en", FieldKind::kText, slot_of<&io::PmxMorph::name_en>, 1, nullptr},
    {"category", FieldKind::kChoice, slot_of<&io::PmxMorph::category>, 1, kMorphCategories, 1},
    {"type", FieldKind::kChoice, slot_of<&io::PmxMorph::type>, 1, kMorphTypes, 1},
};

const FieldRow kMorphGroupFields[] = {
    {"morph_index", FieldKind::kRef, slot_of<&io::PmxMorphGroupOffset::morph_index>, 1, nullptr, 0, RefKind::kMorph},
    {"weight", FieldKind::kFloat, slot_of<&io::PmxMorphGroupOffset::weight>, 1, nullptr},
};

const FieldRow kMorphVertexFields[] = {
    {"vertex_index", FieldKind::kInt32, slot_of<&io::PmxMorphVertexOffset::vertex_index>, 1, nullptr},
    {"offset", FieldKind::kFloat, slot_of<&io::PmxMorphVertexOffset::offset>, 3, nullptr},
};

const FieldRow kMorphUvFields[] = {
    {"vertex_index", FieldKind::kInt32, slot_of<&io::PmxMorphUvOffset::vertex_index>, 1, nullptr},
    {"offset", FieldKind::kFloat, slot_of<&io::PmxMorphUvOffset::offset>, 4, nullptr},
};

const FieldRow kMorphBoneFields[] = {
    {"bone_index", FieldKind::kRef, slot_of<&io::PmxMorphBoneOffset::bone_index>, 1, nullptr, 0, RefKind::kBone},
    {"translation", FieldKind::kFloat, slot_of<&io::PmxMorphBoneOffset::translation>, 3, nullptr},
    {"rotation", FieldKind::kFloat, slot_of<&io::PmxMorphBoneOffset::rotation>, 4, nullptr},
};

const FieldRow kMorphMaterialFields[] = {
    {"material_index", FieldKind::kRef, slot_of<&io::PmxMorphMaterialOffset::material_index>, 1, nullptr, 0,
     RefKind::kMaterial},
    {"operation", FieldKind::kChoice, slot_of<&io::PmxMorphMaterialOffset::operation>, 1, kMaterialMorphOperations, 1},
    {"diffuse", FieldKind::kFloat, slot_of<&io::PmxMorphMaterialOffset::diffuse>, 4, nullptr},
    {"specular", FieldKind::kFloat, slot_of<&io::PmxMorphMaterialOffset::specular>, 3, nullptr},
    {"specularity", FieldKind::kFloat, slot_of<&io::PmxMorphMaterialOffset::specularity>, 1, nullptr},
    {"ambient", FieldKind::kFloat, slot_of<&io::PmxMorphMaterialOffset::ambient>, 3, nullptr},
    {"edge_color", FieldKind::kFloat, slot_of<&io::PmxMorphMaterialOffset::edge_color>, 4, nullptr},
    {"edge_size", FieldKind::kFloat, slot_of<&io::PmxMorphMaterialOffset::edge_size>, 1, nullptr},
    {"texture_blend", FieldKind::kFloat, slot_of<&io::PmxMorphMaterialOffset::texture_blend>, 4, nullptr},
    {"sphere_blend", FieldKind::kFloat, slot_of<&io::PmxMorphMaterialOffset::sphere_blend>, 4, nullptr},
    {"toon_blend", FieldKind::kFloat, slot_of<&io::PmxMorphMaterialOffset::toon_blend>, 4, nullptr},
};

const FieldRow kMorphFlipFields[] = {
    {"morph_index", FieldKind::kRef, slot_of<&io::PmxMorphFlipOffset::morph_index>, 1, nullptr, 0, RefKind::kMorph},
    {"value", FieldKind::kFloat, slot_of<&io::PmxMorphFlipOffset::value>, 1, nullptr},
};

const FieldRow kMorphImpulseFields[] = {
    {"rigidbody_index", FieldKind::kRef, slot_of<&io::PmxMorphImpulseOffset::rigidbody_index>, 1, nullptr, 0,
     RefKind::kRigidBody},
    {"local", FieldKind::kBool, slot_of<&io::PmxMorphImpulseOffset::local>, 1, nullptr},
    {"velocity", FieldKind::kFloat, slot_of<&io::PmxMorphImpulseOffset::velocity>, 3, nullptr},
    {"torque", FieldKind::kFloat, slot_of<&io::PmxMorphImpulseOffset::torque>, 3, nullptr},
};

// target 不是一格：它是「这一行写的是 bone= 还是 morph=」读出来的（PmxFrameElement 的 target 是判别，不是第二个事实）。
const FieldRow kFrameFields[] = {
    {"name", FieldKind::kName, slot_of<&io::PmxFrame::name>, 1, nullptr},
    {"name_en", FieldKind::kText, slot_of<&io::PmxFrame::name_en>, 1, nullptr},
    {"special_flag", FieldKind::kUInt8, slot_of<&io::PmxFrame::special_flag>, 1, nullptr},
};

const FieldRow kFrameElementFields[] = {
    {"bone", FieldKind::kRef, slot_of<&io::PmxFrameElement::index>, 1, nullptr, 0, RefKind::kBone},
    {"morph", FieldKind::kRef, slot_of<&io::PmxFrameElement::index>, 1, nullptr, 0, RefKind::kMorph},
};

const FieldRow kRigidBodyFields[] = {
    {"name", FieldKind::kName, slot_of<&io::PmxRigidBody::name>, 1, nullptr},
    {"name_en", FieldKind::kText, slot_of<&io::PmxRigidBody::name_en>, 1, nullptr},
    {"bone_index", FieldKind::kRef, slot_of<&io::PmxRigidBody::bone_index>, 1, nullptr, 0, RefKind::kBone},
    {"group", FieldKind::kUInt8, slot_of<&io::PmxRigidBody::group>, 1, nullptr},
    {"mask", FieldKind::kUInt16, slot_of<&io::PmxRigidBody::mask>, 1, nullptr},
    {"shape", FieldKind::kChoice, slot_of<&io::PmxRigidBody::shape>, 1, kRigidBodyShapes, 1},
    {"size", FieldKind::kFloat, slot_of<&io::PmxRigidBody::size>, 3, nullptr},
    {"position", FieldKind::kFloat, slot_of<&io::PmxRigidBody::position>, 3, nullptr},
    {"rotation", FieldKind::kFloat, slot_of<&io::PmxRigidBody::rotation>, 3, nullptr},
    {"mass", FieldKind::kFloat, slot_of<&io::PmxRigidBody::mass>, 1, nullptr},
    {"move_damping", FieldKind::kFloat, slot_of<&io::PmxRigidBody::move_damping>, 1, nullptr},
    {"rotation_damping", FieldKind::kFloat, slot_of<&io::PmxRigidBody::rotation_damping>, 1, nullptr},
    {"restitution", FieldKind::kFloat, slot_of<&io::PmxRigidBody::restitution>, 1, nullptr},
    {"friction", FieldKind::kFloat, slot_of<&io::PmxRigidBody::friction>, 1, nullptr},
    {"mode", FieldKind::kChoice, slot_of<&io::PmxRigidBody::mode>, 1, kPhysicsModes, 1},
};

const FieldRow kJointFields[] = {
    {"name", FieldKind::kName, slot_of<&io::PmxJoint::name>, 1, nullptr},
    {"name_en", FieldKind::kText, slot_of<&io::PmxJoint::name_en>, 1, nullptr},
    {"type", FieldKind::kChoice, slot_of<&io::PmxJoint::type>, 1, kJointTypes, 1},
    {"rigidbody_a", FieldKind::kRef, slot_of<&io::PmxJoint::rigidbody_a>, 1, nullptr, 0, RefKind::kRigidBody},
    {"rigidbody_b", FieldKind::kRef, slot_of<&io::PmxJoint::rigidbody_b>, 1, nullptr, 0, RefKind::kRigidBody},
    {"position", FieldKind::kFloat, slot_of<&io::PmxJoint::position>, 3, nullptr},
    {"rotation", FieldKind::kFloat, slot_of<&io::PmxJoint::rotation>, 3, nullptr},
    {"translation_limit_min", FieldKind::kFloat, slot_of<&io::PmxJoint::translation_limit_min>, 3, nullptr},
    {"translation_limit_max", FieldKind::kFloat, slot_of<&io::PmxJoint::translation_limit_max>, 3, nullptr},
    {"rotation_limit_min", FieldKind::kFloat, slot_of<&io::PmxJoint::rotation_limit_min>, 3, nullptr},
    {"rotation_limit_max", FieldKind::kFloat, slot_of<&io::PmxJoint::rotation_limit_max>, 3, nullptr},
    {"spring_translation", FieldKind::kFloat, slot_of<&io::PmxJoint::spring_translation>, 3, nullptr},
    {"spring_rotation", FieldKind::kFloat, slot_of<&io::PmxJoint::spring_rotation>, 3, nullptr},
};

const FieldRow kSoftBodyFields[] = {
    {"name", FieldKind::kName, slot_of<&io::PmxSoftBody::name>, 1, nullptr},
    {"name_en", FieldKind::kText, slot_of<&io::PmxSoftBody::name_en>, 1, nullptr},
    {"shape", FieldKind::kChoice, slot_of<&io::PmxSoftBody::shape>, 1, kSoftBodyShapes, 1},
    {"material_index", FieldKind::kRef, slot_of<&io::PmxSoftBody::material_index>, 1, nullptr, 0, RefKind::kMaterial},
    {"group", FieldKind::kUInt8, slot_of<&io::PmxSoftBody::group>, 1, nullptr},
    {"mask", FieldKind::kUInt16, slot_of<&io::PmxSoftBody::mask>, 1, nullptr},
    {"flags", FieldKind::kFlags, slot_of<&io::PmxSoftBody::flags>, 1, kSoftBodyFlags, 1},
    {"blink_distance", FieldKind::kInt32, slot_of<&io::PmxSoftBody::blink_distance>, 1, nullptr},
    {"cluster_count", FieldKind::kInt32, slot_of<&io::PmxSoftBody::cluster_count>, 1, nullptr},
    {"total_mass", FieldKind::kFloat, slot_of<&io::PmxSoftBody::total_mass>, 1, nullptr},
    {"collision_margin", FieldKind::kFloat, slot_of<&io::PmxSoftBody::collision_margin>, 1, nullptr},
    {"aero_model", FieldKind::kInt32, slot_of<&io::PmxSoftBody::aero_model>, 1, nullptr},
    {"vcf", FieldKind::kFloat, slot_of<&io::PmxSoftBody::vcf>, 1, nullptr},
    {"dp", FieldKind::kFloat, slot_of<&io::PmxSoftBody::dp>, 1, nullptr},
    {"dg", FieldKind::kFloat, slot_of<&io::PmxSoftBody::dg>, 1, nullptr},
    {"lf", FieldKind::kFloat, slot_of<&io::PmxSoftBody::lf>, 1, nullptr},
    {"pr", FieldKind::kFloat, slot_of<&io::PmxSoftBody::pr>, 1, nullptr},
    {"vc", FieldKind::kFloat, slot_of<&io::PmxSoftBody::vc>, 1, nullptr},
    {"df", FieldKind::kFloat, slot_of<&io::PmxSoftBody::df>, 1, nullptr},
    {"mt", FieldKind::kFloat, slot_of<&io::PmxSoftBody::mt>, 1, nullptr},
    {"chr", FieldKind::kFloat, slot_of<&io::PmxSoftBody::chr>, 1, nullptr},
    {"khr", FieldKind::kFloat, slot_of<&io::PmxSoftBody::khr>, 1, nullptr},
    {"shr", FieldKind::kFloat, slot_of<&io::PmxSoftBody::shr>, 1, nullptr},
    {"ahr", FieldKind::kFloat, slot_of<&io::PmxSoftBody::ahr>, 1, nullptr},
    {"srhr_cl", FieldKind::kFloat, slot_of<&io::PmxSoftBody::srhr_cl>, 1, nullptr},
    {"skhr_cl", FieldKind::kFloat, slot_of<&io::PmxSoftBody::skhr_cl>, 1, nullptr},
    {"sshr_cl", FieldKind::kFloat, slot_of<&io::PmxSoftBody::sshr_cl>, 1, nullptr},
    {"sr_splt_cl", FieldKind::kFloat, slot_of<&io::PmxSoftBody::sr_splt_cl>, 1, nullptr},
    {"sk_splt_cl", FieldKind::kFloat, slot_of<&io::PmxSoftBody::sk_splt_cl>, 1, nullptr},
    {"ss_splt_cl", FieldKind::kFloat, slot_of<&io::PmxSoftBody::ss_splt_cl>, 1, nullptr},
    {"v_it", FieldKind::kInt32, slot_of<&io::PmxSoftBody::v_it>, 1, nullptr},
    {"p_it", FieldKind::kInt32, slot_of<&io::PmxSoftBody::p_it>, 1, nullptr},
    {"d_it", FieldKind::kInt32, slot_of<&io::PmxSoftBody::d_it>, 1, nullptr},
    {"c_it", FieldKind::kInt32, slot_of<&io::PmxSoftBody::c_it>, 1, nullptr},
    {"lst", FieldKind::kFloat, slot_of<&io::PmxSoftBody::lst>, 1, nullptr},
    {"ast", FieldKind::kFloat, slot_of<&io::PmxSoftBody::ast>, 1, nullptr},
    {"vst", FieldKind::kFloat, slot_of<&io::PmxSoftBody::vst>, 1, nullptr},
};

const FieldRow kSoftBodyAnchorFields[] = {
    {"rigidbody_index", FieldKind::kRef, slot_of<&io::PmxSoftBodyAnchor::rigidbody_index>, 1, nullptr, 0,
     RefKind::kRigidBody},
    {"vertex_index", FieldKind::kInt32, slot_of<&io::PmxSoftBodyAnchor::vertex_index>, 1, nullptr},
    {"near_mode", FieldKind::kBool, slot_of<&io::PmxSoftBodyAnchor::near_mode>, 1, nullptr},
};

const FieldRow kPinnedVertexFields[] = {
    {"vertex_index", FieldKind::kInt32, slot_of<&RecordElement::pinned_vertex>, 1, nullptr},
};

void *open_morph(SpecFile &, RecordElement &element) { return &element.morph; }
void *open_morph_group(SpecFile &, RecordElement &element) { return &element.morph_group; }
void *open_morph_vertex(SpecFile &, RecordElement &element) { return &element.morph_vertex; }
void *open_morph_uv(SpecFile &, RecordElement &element) { return &element.morph_uv; }
void *open_morph_bone(SpecFile &, RecordElement &element) { return &element.morph_bone; }
void *open_morph_material(SpecFile &, RecordElement &element) { return &element.morph_material; }
void *open_morph_flip(SpecFile &, RecordElement &element) { return &element.morph_flip; }
void *open_morph_impulse(SpecFile &, RecordElement &element) { return &element.morph_impulse; }
void *open_frame(SpecFile &, RecordElement &element) { return &element.frame; }
void *open_frame_element(SpecFile &, RecordElement &element) { return &element.frame_element; }
void *open_rigid_body(SpecFile &, RecordElement &element) { return &element.rigid_body; }
void *open_joint(SpecFile &, RecordElement &element) { return &element.joint; }
void *open_soft_body(SpecFile &, RecordElement &element) { return &element.soft_body; }
void *open_soft_body_anchor(SpecFile &, RecordElement &element) { return &element.soft_body_anchor; }
void *open_pinned_vertex(SpecFile &, RecordElement &element) { return &element; }

bool close_morph(SpecFile &spec, const RecordLine &, RecordElement &element, std::string *why) {
    if (element.morph.name.empty()) {
        *why = "needs name=<symbol>: the pmx writer writes a morph name and the read side refuses an empty one";
        return false;
    }
    spec.pmx.morphs.push_back(element.morph);
    return true;
}

// 形态的偏移向量只对得上它自己那一种 type：写错了 type，写侧会静默丢掉这一行，所以在挂上去之前就拒绝。
bool morph_above(SpecFile &spec, io::PmxMorph **morph, std::string *why) {
    if (spec.pmx.morphs.empty()) {
        *why = "there is no morph above this line for the offset to belong to";
        return false;
    }
    *morph = &spec.pmx.morphs.back();
    return true;
}

bool close_morph_group(SpecFile &spec, const RecordLine &, RecordElement &element, std::string *why) {
    io::PmxMorph *morph = nullptr;
    if (!morph_above(spec, &morph, why))
        return false;
    if (morph->type != io::PmxMorphType::Group) {
        *why =
            "the morph above this line is not a group morph: its type= says otherwise, and type=group is the only morph a group offset lands in";
        return false;
    }
    morph->group_offsets.push_back(element.morph_group);
    return true;
}

bool close_morph_vertex(SpecFile &spec, const RecordLine &, RecordElement &element, std::string *why) {
    io::PmxMorph *morph = nullptr;
    if (!morph_above(spec, &morph, why))
        return false;
    if (morph->type != io::PmxMorphType::Vertex) {
        *why =
            "the morph above this line is not a vertex morph: type=vertex is the only morph a vertex offset lands in";
        return false;
    }
    morph->vertex_offsets.push_back(element.morph_vertex);
    return true;
}

bool close_morph_uv(SpecFile &spec, const RecordLine &, RecordElement &element, std::string *why) {
    io::PmxMorph *morph = nullptr;
    if (!morph_above(spec, &morph, why))
        return false;
    const io::PmxMorphType type = morph->type;
    const bool uv = type == io::PmxMorphType::Uv || type == io::PmxMorphType::AdditionalUv1 ||
                    type == io::PmxMorphType::AdditionalUv2 || type == io::PmxMorphType::AdditionalUv3 ||
                    type == io::PmxMorphType::AdditionalUv4;
    if (!uv) {
        *why =
            "the morph above this line is not a uv morph: type=uv or additional_uv1..4 is the only morph a uv offset "
            "lands in";
        return false;
    }
    morph->uv_offsets.push_back(element.morph_uv);
    return true;
}

bool close_morph_bone(SpecFile &spec, const RecordLine &, RecordElement &element, std::string *why) {
    io::PmxMorph *morph = nullptr;
    if (!morph_above(spec, &morph, why))
        return false;
    if (morph->type != io::PmxMorphType::Bone) {
        *why = "the morph above this line is not a bone morph: type=bone is the only morph a bone offset lands in";
        return false;
    }
    morph->bone_offsets.push_back(element.morph_bone);
    return true;
}

bool close_morph_material(SpecFile &spec, const RecordLine &, RecordElement &element, std::string *why) {
    io::PmxMorph *morph = nullptr;
    if (!morph_above(spec, &morph, why))
        return false;
    if (morph->type != io::PmxMorphType::Material) {
        *why = "the morph above this line is not a material morph: type=material is the only morph a material offset "
               "lands in";
        return false;
    }
    morph->material_offsets.push_back(element.morph_material);
    return true;
}

bool close_morph_flip(SpecFile &spec, const RecordLine &, RecordElement &element, std::string *why) {
    io::PmxMorph *morph = nullptr;
    if (!morph_above(spec, &morph, why))
        return false;
    if (morph->type != io::PmxMorphType::Flip) {
        *why = "the morph above this line is not a flip morph: type=flip is the only morph a flip offset lands in";
        return false;
    }
    morph->flip_offsets.push_back(element.morph_flip);
    return true;
}

bool close_morph_impulse(SpecFile &spec, const RecordLine &, RecordElement &element, std::string *why) {
    io::PmxMorph *morph = nullptr;
    if (!morph_above(spec, &morph, why))
        return false;
    if (morph->type != io::PmxMorphType::Impulse) {
        *why = "the morph above this line is not an impulse morph: type=impulse is the only morph an impulse offset "
               "lands in";
        return false;
    }
    morph->impulse_offsets.push_back(element.morph_impulse);
    return true;
}

bool close_frame(SpecFile &spec, const RecordLine &, RecordElement &element, std::string *) {
    spec.pmx.frames.push_back(element.frame);
    return true;
}

bool close_frame_element(SpecFile &spec, const RecordLine &line, RecordElement &element, std::string *why) {
    if (spec.pmx.frames.empty()) {
        *why = "there is no display frame above this line for the element to belong to";
        return false;
    }
    const bool bone = named_field(line.row, line.named, "bone");
    const bool morph = named_field(line.row, line.named, "morph");
    if (bone == morph) {
        *why = "names exactly one of bone=<symbol> and morph=<symbol>: that is what the element's target says";
        return false;
    }
    element.frame_element.target = bone ? 0 : 1;
    spec.pmx.frames.back().elements.push_back(element.frame_element);
    return true;
}

bool close_rigid_body(SpecFile &spec, const RecordLine &, RecordElement &element, std::string *) {
    spec.pmx.rigid_bodies.push_back(element.rigid_body);
    return true;
}

bool close_joint(SpecFile &spec, const RecordLine &, RecordElement &element, std::string *) {
    spec.pmx.joints.push_back(element.joint);
    return true;
}

bool close_soft_body(SpecFile &spec, const RecordLine &, RecordElement &element, std::string *) {
    spec.pmx.soft_bodies.push_back(element.soft_body);
    return true;
}

bool close_soft_body_anchor(SpecFile &spec, const RecordLine &, RecordElement &element, std::string *why) {
    if (spec.pmx.soft_bodies.empty()) {
        *why = "there is no soft body above this line for the anchor to belong to";
        return false;
    }
    spec.pmx.soft_bodies.back().anchors.push_back(element.soft_body_anchor);
    return true;
}

bool close_pinned_vertex(SpecFile &spec, const RecordLine &, RecordElement &element, std::string *why) {
    if (spec.pmx.soft_bodies.empty()) {
        *why = "there is no soft body above this line for the pinned vertex to belong to";
        return false;
    }
    spec.pmx.soft_bodies.back().pinned_vertices.push_back(element.pinned_vertex);
    return true;
}

}

const RecordRow kPmxStructureRecords[] = {
    {"morph", {kMorphFields, sizeof(kMorphFields) / sizeof(kMorphFields[0])}, open_morph, close_morph, false},
    {"morph_group",
     {kMorphGroupFields, sizeof(kMorphGroupFields) / sizeof(kMorphGroupFields[0])},
     open_morph_group,
     close_morph_group,
     false},
    {"morph_vertex",
     {kMorphVertexFields, sizeof(kMorphVertexFields) / sizeof(kMorphVertexFields[0])},
     open_morph_vertex,
     close_morph_vertex,
     false},
    {"morph_uv",
     {kMorphUvFields, sizeof(kMorphUvFields) / sizeof(kMorphUvFields[0])},
     open_morph_uv,
     close_morph_uv,
     false},
    {"morph_bone",
     {kMorphBoneFields, sizeof(kMorphBoneFields) / sizeof(kMorphBoneFields[0])},
     open_morph_bone,
     close_morph_bone,
     false},
    {"morph_material",
     {kMorphMaterialFields, sizeof(kMorphMaterialFields) / sizeof(kMorphMaterialFields[0])},
     open_morph_material,
     close_morph_material,
     false},
    {"morph_flip",
     {kMorphFlipFields, sizeof(kMorphFlipFields) / sizeof(kMorphFlipFields[0])},
     open_morph_flip,
     close_morph_flip,
     false},
    {"morph_impulse",
     {kMorphImpulseFields, sizeof(kMorphImpulseFields) / sizeof(kMorphImpulseFields[0])},
     open_morph_impulse,
     close_morph_impulse,
     false},
    {"frame", {kFrameFields, sizeof(kFrameFields) / sizeof(kFrameFields[0])}, open_frame, close_frame, false},
    {"frame_element",
     {kFrameElementFields, sizeof(kFrameElementFields) / sizeof(kFrameElementFields[0])},
     open_frame_element,
     close_frame_element,
     false},
    {"rigid_body",
     {kRigidBodyFields, sizeof(kRigidBodyFields) / sizeof(kRigidBodyFields[0])},
     open_rigid_body,
     close_rigid_body,
     false},
    {"joint", {kJointFields, sizeof(kJointFields) / sizeof(kJointFields[0])}, open_joint, close_joint, false},
    {"soft_body",
     {kSoftBodyFields, sizeof(kSoftBodyFields) / sizeof(kSoftBodyFields[0])},
     open_soft_body,
     close_soft_body,
     false},
    {"soft_body_anchor",
     {kSoftBodyAnchorFields, sizeof(kSoftBodyAnchorFields) / sizeof(kSoftBodyAnchorFields[0])},
     open_soft_body_anchor,
     close_soft_body_anchor,
     false},
    {"pinned_vertex",
     {kPinnedVertexFields, sizeof(kPinnedVertexFields) / sizeof(kPinnedVertexFields[0])},
     open_pinned_vertex,
     close_pinned_vertex,
     false},
};

const std::size_t kPmxStructureRecordCount = sizeof(kPmxStructureRecords) / sizeof(kPmxStructureRecords[0]);

}
}
}
