import mmdm.pmx;
import mmdm.text;
#include "fixtures/dsl/spec_sections.h"

namespace mmdm {
namespace fixtures {
namespace dsl {
namespace {

const Choice kWinding[] = {{"forward", 0}, {"reverse", 1}, {nullptr, 0}};

// flags 是位掩码：这张表是那个字段认的词与它那一位，位值来自 io::pmx_bone_flag。
const Choice kBoneFlags[] = {{"tail_is_bone", 0x0001},
                             {"rotatable", 0x0002},
                             {"movable", 0x0004},
                             {"visible", 0x0008},
                             {"controllable", 0x0010},
                             {"ik", 0x0020},
                             {"append_rotate", 0x0100},
                             {"append_move", 0x0200},
                             {"fixed_axis", 0x0400},
                             {"local_axis", 0x0800},
                             {"deform_after_physics", 0x1000},
                             {"external_parent", 0x2000},
                             {nullptr, 0}};

const FieldRow kPmxFields[] = {
    {"version", FieldKind::kFloat, slot_of<&io::PmxFile::version>, 1, nullptr},
    {"model_name", FieldKind::kName, slot_of<&io::PmxFile::model_name>, 1, nullptr},
    {"model_name_en", FieldKind::kText, slot_of<&io::PmxFile::model_name_en>, 1, nullptr},
    {"model_comment", FieldKind::kText, slot_of<&io::PmxFile::model_comment>, 1, nullptr},
    {"model_comment_en", FieldKind::kText, slot_of<&io::PmxFile::model_comment_en>, 1, nullptr},
};

const FieldRow kMaterialFields[] = {
    {"name", FieldKind::kName, slot_of<&io::PmxMaterial::name>, 1, nullptr},
    {"name_en", FieldKind::kText, slot_of<&io::PmxMaterial::name_en>, 1, nullptr},
    {"diffuse", FieldKind::kFloat, slot_of<&io::PmxMaterial::diffuse>, 4, nullptr},
    {"specular", FieldKind::kFloat, slot_of<&io::PmxMaterial::specular>, 3, nullptr},
    {"specularity", FieldKind::kFloat, slot_of<&io::PmxMaterial::specularity>, 1, nullptr},
    {"ambient", FieldKind::kFloat, slot_of<&io::PmxMaterial::ambient>, 3, nullptr},
    {"draw_flag", FieldKind::kUInt8, slot_of<&io::PmxMaterial::draw_flag>, 1, nullptr},
    {"edge_color", FieldKind::kFloat, slot_of<&io::PmxMaterial::edge_color>, 4, nullptr},
    {"edge_size", FieldKind::kFloat, slot_of<&io::PmxMaterial::edge_size>, 1, nullptr},
    {"diffuse_texture_index", FieldKind::kInt32, slot_of<&io::PmxMaterial::diffuse_texture_index>, 1, nullptr},
    {"sphere_texture_index", FieldKind::kInt32, slot_of<&io::PmxMaterial::sphere_texture_index>, 1, nullptr},
    {"sphere_mode", FieldKind::kUInt8, slot_of<&io::PmxMaterial::sphere_mode>, 1, nullptr},
    {"common_toon", FieldKind::kUInt8, slot_of<&io::PmxMaterial::common_toon>, 1, nullptr},
    {"toon_texture_index", FieldKind::kInt32, slot_of<&io::PmxMaterial::toon_texture_index>, 1, nullptr},
    {"memo", FieldKind::kText, slot_of<&io::PmxMaterial::memo>, 1, nullptr},
    {"index_count", FieldKind::kInt32, slot_of<&io::PmxMaterial::index_count>, 1, nullptr},
};

const FieldRow kBoneFields[] = {
    {"name", FieldKind::kName, slot_of<&io::PmxBone::name>, 1, nullptr},
    {"name_en", FieldKind::kText, slot_of<&io::PmxBone::name_en>, 1, nullptr},
    {"position", FieldKind::kFloat, slot_of<&io::PmxBone::position>, 3, nullptr},
    {"parent_index", FieldKind::kRef, slot_of<&io::PmxBone::parent_index>, 1, nullptr, 0, RefKind::kBone},
    {"layer", FieldKind::kInt32, slot_of<&io::PmxBone::layer>, 1, nullptr},
    {"flags", FieldKind::kFlags, slot_of<&io::PmxBone::flags>, 1, kBoneFlags, 2},
    {"tail_offset", FieldKind::kFloat, slot_of<&io::PmxBone::tail_offset>, 3, nullptr},
    {"tail_bone_index", FieldKind::kRef, slot_of<&io::PmxBone::tail_bone_index>, 1, nullptr, 0, RefKind::kBone},
    {"append_parent_index", FieldKind::kRef, slot_of<&io::PmxBone::append_parent_index>, 1, nullptr, 0, RefKind::kBone},
    {"append_weight", FieldKind::kFloat, slot_of<&io::PmxBone::append_weight>, 1, nullptr},
    {"fixed_axis", FieldKind::kFloat, slot_of<&io::PmxBone::fixed_axis>, 3, nullptr},
    {"local_axis_x", FieldKind::kFloat, slot_of<&io::PmxBone::local_axis_x>, 3, nullptr},
    {"local_axis_y", FieldKind::kFloat, slot_of<&io::PmxBone::local_axis_y>, 3, nullptr},
    {"external_key", FieldKind::kInt32, slot_of<&io::PmxBone::external_key>, 1, nullptr},
    {"ik_target_bone_index", FieldKind::kRef, slot_of<&io::PmxBone::ik_target_bone_index>, 1, nullptr, 0,
     RefKind::kBone},
    {"ik_loop", FieldKind::kInt32, slot_of<&io::PmxBone::ik_loop>, 1, nullptr},
    {"ik_angle_limit", FieldKind::kFloat, slot_of<&io::PmxBone::ik_angle_limit>, 1, nullptr},
};

const FieldRow kIkLinkFields[] = {
    {"bone_index", FieldKind::kRef, slot_of<&io::PmxIkLink::bone_index>, 1, nullptr, 0, RefKind::kBone},
    {"angle_limit", FieldKind::kBool, slot_of<&io::PmxIkLink::angle_limit>, 1, nullptr},
    {"limit_min", FieldKind::kFloat, slot_of<&io::PmxIkLink::limit_min>, 3, nullptr},
    {"limit_max", FieldKind::kFloat, slot_of<&io::PmxIkLink::limit_max>, 3, nullptr},
};

const FieldRow kQuadFields[] = {
    {"bone", FieldKind::kRef, slot_of<&QuadParams::bone>, 1, nullptr, 0, RefKind::kBone},
    {"center", FieldKind::kFloat, slot_of<&QuadParams::center>, 3, nullptr},
    {"right", FieldKind::kFloat, slot_of<&QuadParams::right>, 3, nullptr},
    {"up", FieldKind::kFloat, slot_of<&QuadParams::up>, 3, nullptr},
    {"half", FieldKind::kFloat, slot_of<&QuadParams::half>, 2, nullptr},
    {"normal", FieldKind::kFloat, slot_of<&QuadParams::normal>, 3, nullptr},
    {"winding", FieldKind::kChoice, slot_of<&QuadParams::winding>, 1, kWinding, 4},
};

const FieldRow kTriFields[] = {
    {"indices", FieldKind::kInt32, slot_of<&TriParams::indices>, 3, nullptr},
};

void *open_pmx(SpecFile &spec, RecordElement &) {
    spec.has_pmx = true;
    return &spec.pmx;
}

void *open_material(SpecFile &, RecordElement &element) { return &element.material; }
void *open_bone(SpecFile &, RecordElement &element) { return &element.bone; }
void *open_ik_link(SpecFile &, RecordElement &element) { return &element.ik_link; }
void *open_quad(SpecFile &, RecordElement &element) { return &element.quad; }
void *open_tri(SpecFile &, RecordElement &element) { return &element.tri; }

bool close_nothing(SpecFile &, const RecordLine &, RecordElement &, std::string *) { return true; }

bool close_material(SpecFile &spec, const RecordLine &, RecordElement &element, std::string *) {
    spec.pmx.materials.push_back(element.material);
    return true;
}

bool close_bone(SpecFile &spec, const RecordLine &, RecordElement &element, std::string *why) {
    if (element.bone.name.empty()) {
        *why = "needs name=<symbol>: the pmx writer writes a bone name and the read side refuses an empty one";
        return false;
    }
    spec.pmx.bones.push_back(element.bone);
    return true;
}

// 子记录属于它上面最近的那一条父记录（骨、形态、显示枠、软体、ik 键）：规格里的次序就是它挂在谁身上。
bool close_ik_link(SpecFile &spec, const RecordLine &, RecordElement &element, std::string *why) {
    if (spec.pmx.bones.empty()) {
        *why = "there is no bone above this line for the ik link to belong to";
        return false;
    }
    if ((spec.pmx.bones.back().flags & io::pmx_bone_flag::kIk) == 0) {
        *why = "the bone above this line is not an ik bone: list ik in its flags, or the writer emits no link list";
        return false;
    }
    spec.pmx.bones.back().ik_links.push_back(element.ik_link);
    return true;
}

bool close_quad(SpecFile &spec, const RecordLine &, RecordElement &element, std::string *why) {
    if (element.quad.bone < 0) {
        *why = "needs bone=<symbol>: a quad is skinned to exactly one bone";
        return false;
    }
    emit_quad(spec, element.quad);
    return true;
}

// 三个下标必须指向已经写过的顶点：这条记录不长生顶点，而 material 的 index_count 是原样写出的、产品不对账，
// 越界放过去就是一份看起来合法的字节。
bool close_tri(SpecFile &spec, const RecordLine &line, RecordElement &element, std::string *why) {
    if (spec.pmx.materials.empty()) {
        *why = "there is no material above this line for the triangle to belong to";
        return false;
    }
    if (!named_field(line.row, line.named, "indices")) {
        *why = "needs indices=(a,b,c): three vertex indices of vertices already written above this line";
        return false;
    }
    for (int i = 0; i < 3; ++i) {
        const std::int32_t index = element.tri.indices[i];
        if (index < 0 || static_cast<std::size_t>(index) >= spec.pmx.vertices.size()) {
            *why = "indices=(a,b,c) names a vertex this line does not have: the model has " +
                   json::integer(static_cast<long long>(spec.pmx.vertices.size())) + " vertices above this line, got " +
                   json::integer(static_cast<long long>(index));
            return false;
        }
    }
    emit_tri(spec, element.tri);
    return true;
}

}

const RecordRow kPmxBodyRecords[] = {
    {"pmx", {kPmxFields, sizeof(kPmxFields) / sizeof(kPmxFields[0])}, open_pmx, close_nothing, false},
    {"material",
     {kMaterialFields, sizeof(kMaterialFields) / sizeof(kMaterialFields[0])},
     open_material,
     close_material,
     false},
    {"bone", {kBoneFields, sizeof(kBoneFields) / sizeof(kBoneFields[0])}, open_bone, close_bone, false},
    {"ik_link", {kIkLinkFields, sizeof(kIkLinkFields) / sizeof(kIkLinkFields[0])}, open_ik_link, close_ik_link, false},
    {"quad", {kQuadFields, sizeof(kQuadFields) / sizeof(kQuadFields[0])}, open_quad, close_quad, false},
    {"tri", {kTriFields, sizeof(kTriFields) / sizeof(kTriFields[0])}, open_tri, close_tri, false},
};

const std::size_t kPmxBodyRecordCount = sizeof(kPmxBodyRecords) / sizeof(kPmxBodyRecords[0]);

}
}
}
