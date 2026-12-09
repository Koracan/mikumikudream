#include "fixtures/dsl/spec_language.h"

#include "core/json_writer.h"
#include "fixtures/dsl/spec_sections.h"
#include "mmd/names.h"

namespace mmdm {
namespace fixtures {
namespace dsl {
namespace {

// 语言自己的名字只有 mmd::names 一处：这张表只把 ASCII 符号名指过去，新增一个标准名是一行（新的日文名本身
// 仍要在 names.h 里加一行）。表里只许有 MMD 标准骨架、IK 骨与形变那一套：样机自己的名字归它自己的规格。
struct SymbolRow {
    const char *symbol;
    const char *name;
};

const SymbolRow kStandardNames[] = {
    {"bone.center", mmd::names::kMmdBoneCenter},
    {"bone.upper-body", mmd::names::kMmdBoneUpperBody},
    {"bone.neck", mmd::names::kMmdBoneNeck},
    {"bone.head", mmd::names::kMmdBoneHead},
    {"bone.shoulder", mmd::names::kMmdBoneLeftShoulder},
    {"bone.shoulder-right", mmd::names::kMmdBoneRightShoulder},
    {"bone.arm", mmd::names::kMmdBoneLeftArm},
    {"bone.arm-right", mmd::names::kMmdBoneRightArm},
    {"bone.arm-twist", mmd::names::kMmdBoneLeftArmTwist},
    {"bone.arm-twist-right", mmd::names::kMmdBoneRightArmTwist},
    {"bone.elbow", mmd::names::kMmdBoneLeftElbow},
    {"bone.elbow-right", mmd::names::kMmdBoneRightElbow},
    {"bone.wrist", mmd::names::kMmdBoneLeftWrist},
    {"bone.wrist-right", mmd::names::kMmdBoneRightWrist},
    {"bone.leg-ik", mmd::names::kMmdBoneLeftLegIk},
    {"bone.leg-ik-right", mmd::names::kMmdBoneRightLegIk},
    {"bone.leg", mmd::names::kMmdBoneLeftLeg},
    {"bone.leg-right", mmd::names::kMmdBoneRightLeg},
    {"bone.knee", mmd::names::kMmdBoneLeftKnee},
    {"bone.knee-right", mmd::names::kMmdBoneRightKnee},
    {"bone.ankle", mmd::names::kMmdBoneLeftAnkle},
    {"bone.ankle-right", mmd::names::kMmdBoneRightAnkle},
    {"morph.blink", mmd::names::kMmdMorphBlink},
    {"morph.blink2", mmd::names::kMmdMorphBlink2},
    {"morph.brow", mmd::names::kMmdMorphBrowUp},
    {"morph.a", mmd::names::kMmdMorphA},
    {"morph.flip", mmd::names::kMmdMorphFlip},
};

const RecordRow *const kRecordGroups[] = {kPmxBodyRecords, kPmxStructureRecords, kVmdRecords};
const std::size_t kRecordGroupCounts[] = {kPmxBodyRecordCount, kPmxStructureRecordCount, kVmdRecordCount};

std::string joined(const std::string &a, const std::string &b) { return a.empty() ? b : a + ", " + b; }

}

std::string diagnostic_line(const SpecDiagnostic &diagnostic) {
    return diagnostic.path + ":" + json::integer(diagnostic.line) + ": " + diagnostic.text;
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

bool named_field(const RecordRow &row, const std::vector<std::uint8_t> &named, const char *field) {
    for (std::size_t i = 0; i < row.fields.count; ++i) {
        if (std::string(field) == row.fields.rows[i].name)
            return i < named.size() && named[i] != 0;
    }
    return false;
}

const RecordRow *find_record(const std::string &keyword) {
    for (std::size_t group = 0; group < sizeof(kRecordGroups) / sizeof(kRecordGroups[0]); ++group) {
        for (std::size_t i = 0; i < kRecordGroupCounts[group]; ++i) {
            if (keyword == kRecordGroups[group][i].keyword)
                return &kRecordGroups[group][i];
        }
    }
    return nullptr;
}

std::string record_keywords() {
    std::string out;
    for (std::size_t group = 0; group < sizeof(kRecordGroups) / sizeof(kRecordGroups[0]); ++group) {
        for (std::size_t i = 0; i < kRecordGroupCounts[group]; ++i)
            out = joined(out, kRecordGroups[group][i].keyword);
    }
    return out;
}

const char *standard_name(const std::string &symbol) {
    for (const SymbolRow &row : kStandardNames) {
        if (symbol == row.symbol)
            return row.name;
    }
    return nullptr;
}

std::string standard_names() {
    std::string out;
    for (const SymbolRow &row : kStandardNames)
        out = joined(out, row.symbol);
    return out;
}

std::string declared_symbols(const SpecFile &spec) {
    std::string out;
    for (const SpecSymbol &declared : spec.symbols)
        out = joined(out, declared.symbol);
    return out;
}

}
}
}
