#include "fixtures/dsl/spec_language.h"

#include "mmd/names.h"

namespace mmdm {
namespace fixtures {
namespace dsl {
namespace {

const Choice kWinding[] = {{"forward", 0}, {"reverse", 1}, {nullptr, 0}};

const FieldRow kPmxFields[] = {
    {"version", FieldKind::kFloat, slot_of<&io::PmxFile::version>, 1, nullptr},
    {"model_name", FieldKind::kName, slot_of<&io::PmxFile::model_name>, 1, nullptr},
    {"model_name_en", FieldKind::kText, slot_of<&io::PmxFile::model_name_en>, 1, nullptr},
    {"model_comment", FieldKind::kText, slot_of<&io::PmxFile::model_comment>, 1, nullptr},
    {"model_comment_en", FieldKind::kText, slot_of<&io::PmxFile::model_comment_en>, 1, nullptr},
};

const FieldRow kBoneFields[] = {
    {"name", FieldKind::kName, slot_of<&io::PmxBone::name>, 1, nullptr},
    {"name_en", FieldKind::kText, slot_of<&io::PmxBone::name_en>, 1, nullptr},
    {"position", FieldKind::kFloat, slot_of<&io::PmxBone::position>, 3, nullptr},
    {"parent_index", FieldKind::kInt32, slot_of<&io::PmxBone::parent_index>, 1, nullptr},
    {"layer", FieldKind::kInt32, slot_of<&io::PmxBone::layer>, 1, nullptr},
    {"flags", FieldKind::kUInt16, slot_of<&io::PmxBone::flags>, 1, nullptr},
    {"tail_offset", FieldKind::kFloat, slot_of<&io::PmxBone::tail_offset>, 3, nullptr},
    {"tail_bone_index", FieldKind::kInt32, slot_of<&io::PmxBone::tail_bone_index>, 1, nullptr},
    {"append_parent_index", FieldKind::kInt32, slot_of<&io::PmxBone::append_parent_index>, 1, nullptr},
    {"append_weight", FieldKind::kFloat, slot_of<&io::PmxBone::append_weight>, 1, nullptr},
    {"fixed_axis", FieldKind::kFloat, slot_of<&io::PmxBone::fixed_axis>, 3, nullptr},
    {"local_axis_x", FieldKind::kFloat, slot_of<&io::PmxBone::local_axis_x>, 3, nullptr},
    {"local_axis_y", FieldKind::kFloat, slot_of<&io::PmxBone::local_axis_y>, 3, nullptr},
    {"external_key", FieldKind::kInt32, slot_of<&io::PmxBone::external_key>, 1, nullptr},
    {"ik_target_bone_index", FieldKind::kInt32, slot_of<&io::PmxBone::ik_target_bone_index>, 1, nullptr},
    {"ik_loop", FieldKind::kInt32, slot_of<&io::PmxBone::ik_loop>, 1, nullptr},
    {"ik_angle_limit", FieldKind::kFloat, slot_of<&io::PmxBone::ik_angle_limit>, 1, nullptr},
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

const FieldRow kQuadFields[] = {
    {"bone", FieldKind::kBone, slot_of<&QuadParams::bone>, 1, nullptr},
    {"center", FieldKind::kFloat, slot_of<&QuadParams::center>, 3, nullptr},
    {"right", FieldKind::kFloat, slot_of<&QuadParams::right>, 3, nullptr},
    {"up", FieldKind::kFloat, slot_of<&QuadParams::up>, 3, nullptr},
    {"half", FieldKind::kFloat, slot_of<&QuadParams::half>, 2, nullptr},
    {"normal", FieldKind::kFloat, slot_of<&QuadParams::normal>, 3, nullptr},
    {"winding", FieldKind::kChoice, slot_of<&QuadParams::winding>, 1, kWinding},
};

const FieldRow kVmdFields[] = {
    {"version", FieldKind::kInt32, slot_of<&io::VmdFile::version>, 1, nullptr},
    {"model_name", FieldKind::kName, slot_of<&io::VmdFile::model_name>, 1, nullptr},
};

const FieldRow kBoneKeyFields[] = {
    {"bone_name", FieldKind::kName, slot_of<&io::VmdBoneKey::bone_name>, 1, nullptr},
    {"frame", FieldKind::kUInt32, slot_of<&io::VmdBoneKey::frame>, 1, nullptr},
    {"position", FieldKind::kFloat, slot_of<&io::VmdBoneKey::position>, 3, nullptr},
    {"rotation", FieldKind::kFloat, slot_of<&io::VmdBoneKey::rotation>, 4, nullptr},
    {"curve", FieldKind::kUInt8, slot_of<&io::VmdBoneKey::curve>, 16, nullptr},
};

// 名字只有 mmd::names 一处：这张表只把 ASCII 符号名指过去，新增一个符号名是一行（新的日文名本身仍要在
// names.h 里加一行，这一条不属于任何单个字段，所以它是这张表而不是字段表的一部分）。
struct SymbolRow {
    const char *symbol;
    const char *name;
};

const SymbolRow kSymbols[] = {
    {"model.structure-group", mmd::names::kSampleModelStructureGroup},
    {"bone.block", mmd::names::kSampleBoneBlock},
    {"material.bare", mmd::names::kSampleMaterialBare},
};

void *open_pmx(SpecFile &spec, RecordElement &) {
    spec.has_pmx = true;
    return &spec.pmx;
}

void *open_vmd(SpecFile &spec, RecordElement &) {
    spec.has_vmd = true;
    return &spec.vmd;
}

void *open_bone(SpecFile &, RecordElement &element) { return &element.bone; }
void *open_material(SpecFile &, RecordElement &element) { return &element.material; }
void *open_quad(SpecFile &, RecordElement &element) { return &element.quad; }
void *open_bone_key(SpecFile &, RecordElement &element) { return &element.bone_key; }

bool close_nothing(SpecFile &, RecordElement &, std::string *) { return true; }

bool close_bone(SpecFile &spec, RecordElement &element, std::string *) {
    spec.pmx.bones.push_back(element.bone);
    return true;
}

bool close_material(SpecFile &spec, RecordElement &element, std::string *) {
    spec.pmx.materials.push_back(element.material);
    return true;
}

bool close_bone_key(SpecFile &spec, RecordElement &element, std::string *) {
    spec.vmd.bone_keys.push_back(element.bone_key);
    return true;
}

bool close_quad(SpecFile &spec, RecordElement &element, std::string *why) {
    if (element.quad.bone < 0) {
        *why = "needs bone=<symbol>: a quad is skinned to exactly one bone";
        return false;
    }
    emit_quad(spec, element.quad);
    return true;
}

const RecordRow kRecords[] = {
    {"pmx", {kPmxFields, sizeof(kPmxFields) / sizeof(kPmxFields[0])}, open_pmx, close_nothing},
    {"bone", {kBoneFields, sizeof(kBoneFields) / sizeof(kBoneFields[0])}, open_bone, close_bone},
    {"quad", {kQuadFields, sizeof(kQuadFields) / sizeof(kQuadFields[0])}, open_quad, close_quad},
    {"material",
     {kMaterialFields, sizeof(kMaterialFields) / sizeof(kMaterialFields[0])},
     open_material,
     close_material},
    {"vmd", {kVmdFields, sizeof(kVmdFields) / sizeof(kVmdFields[0])}, open_vmd, close_nothing},
    {"bone_key", {kBoneKeyFields, sizeof(kBoneKeyFields) / sizeof(kBoneKeyFields[0])}, open_bone_key, close_bone_key},
};

std::string joined(const std::string &a, const std::string &b) { return a.empty() ? b : a + ", " + b; }

}

std::string diagnostic_line(const SpecDiagnostic &diagnostic) {
    return diagnostic.path + ":" + std::to_string(diagnostic.line) + ": " + diagnostic.text;
}

const FieldRow *find_field(const FieldTable &table, const std::string &name) {
    for (std::size_t i = 0; i < table.count; ++i) {
        if (name == table.rows[i].name)
            return &table.rows[i];
    }
    return nullptr;
}

std::string field_names(const FieldTable &table) {
    std::string out;
    for (std::size_t i = 0; i < table.count; ++i)
        out = joined(out, table.rows[i].name);
    return out;
}

const RecordRow *find_record(const std::string &keyword) {
    for (const RecordRow &row : kRecords) {
        if (keyword == row.keyword)
            return &row;
    }
    return nullptr;
}

std::string record_keywords() {
    std::string out;
    for (const RecordRow &row : kRecords)
        out = joined(out, row.keyword);
    return out;
}

const char *lookup_symbol(const std::string &symbol) {
    for (const SymbolRow &row : kSymbols) {
        if (symbol == row.symbol)
            return row.name;
    }
    return nullptr;
}

std::string symbol_names() {
    std::string out;
    for (const SymbolRow &row : kSymbols)
        out = joined(out, row.symbol);
    return out;
}

}
}
}
