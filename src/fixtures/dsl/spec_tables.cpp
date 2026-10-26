#include "fixtures/dsl/spec_language.h"

#include "fixtures/dsl/spec_sections.h"
#include "mmd/names.h"

namespace mmdm {
namespace fixtures {
namespace dsl {
namespace {

// 名字只有 mmd::names 一处：这张表只把 ASCII 符号名指过去，新增一个符号名是一行（新的日文名本身仍要在
// names.h 里加一行，这一条不属于任何单个字段，所以它是这张表而不是字段表的一部分）。
struct SymbolRow {
    const char *symbol;
    const char *name;
};

const SymbolRow kSymbols[] = {
    {"model.structure-group", mmd::names::kSampleModelStructureGroup},
    {"model.camera", mmd::names::kSampleModelCamera},
    {"model.all-sections", mmd::names::kSampleModelContentRich},
    {"bone.block", mmd::names::kSampleBoneBlock},
    {"bone.center", mmd::names::kMmdBoneCenter},
    {"bone.arm-ik", mmd::names::kSampleBoneArmRoot},
    {"bone.arm", mmd::names::kMmdBoneLeftArm},
    {"bone.elbow", mmd::names::kMmdBoneLeftElbow},
    {"bone.wrist", mmd::names::kMmdBoneLeftWrist},
    {"bone.leg-ik", mmd::names::kMmdBoneLeftLegIk},
    {"bone.leg", mmd::names::kMmdBoneLeftLeg},
    {"bone.knee", mmd::names::kMmdBoneLeftKnee},
    {"bone.ankle", mmd::names::kMmdBoneLeftAnkle},
    {"bone.append-parent", mmd::names::kSampleBoneTranslationAppendParent},
    {"bone.append-child", mmd::names::kSampleBoneTranslationAppendChild},
    {"material.bare", mmd::names::kSampleMaterialBare},
    {"morph.blink", mmd::names::kMmdMorphBlink},
    {"morph.blink2", mmd::names::kMmdMorphBlink2},
    {"morph.brow", mmd::names::kMmdMorphBrowUp},
    {"morph.a", mmd::names::kMmdMorphA},
    {"morph.flip", mmd::names::kMmdMorphFlip},
    {"morph.impulse", mmd::names::kSampleMorphImpulse},
    {"frame.body", mmd::names::kSampleFrameBody},
    {"frame.expression", mmd::names::kSampleFrameExpression},
    {"rigid-body.ball", mmd::names::kSampleRigidBodyBall},
    {"rigid-body.capsule", mmd::names::kSampleRigidBodyCapsule},
    {"rigid-body.plate", mmd::names::kSampleRigidBodyThinPlate},
    {"joint.hinge", mmd::names::kSampleJointHinge},
    {"joint.spring", mmd::names::kSampleJointSpring},
    {"soft-body.cloth", mmd::names::kSampleSoftBody},
};

const RecordRow *const kRecordGroups[] = {kPmxBodyRecords, kPmxStructureRecords, kVmdRecords};
const std::size_t kRecordGroupCounts[] = {kPmxBodyRecordCount, kPmxStructureRecordCount, kVmdRecordCount};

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
