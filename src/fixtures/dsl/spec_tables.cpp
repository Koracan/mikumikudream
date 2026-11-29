#include "fixtures/dsl/spec_language.h"

#include "core/json_writer.h"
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
    {"model.arms-without-ik", mmd::names::kSampleModelArmsWithoutIk},
    {"model.leg-through-skirt", mmd::names::kSampleModelLegThroughSkirt},
    {"model.fold-within-one-part", mmd::names::kSampleModelFoldWithinOnePart},
    {"model.shared-corner-across-parts", mmd::names::kSampleModelSharedCorner},
    {"model.sleeve-carried-by-the-wrist", mmd::names::kSampleModelSleeveCarried},
    {"model.rest-ik-pull", mmd::names::kSampleModelRestIkPull},
    {"model.depth-within-a-radius", mmd::names::kSampleModelDepthWithinARadius},
    {"bone.block", mmd::names::kSampleBoneBlock},
    {"bone.center", mmd::names::kMmdBoneCenter},
    {"bone.upper-body", mmd::names::kMmdBoneUpperBody},
    {"bone.neck", mmd::names::kMmdBoneNeck},
    {"bone.head", mmd::names::kMmdBoneHead},
    {"bone.arm-ik", mmd::names::kSampleBoneArmRoot},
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
    {"bone.skirt", mmd::names::kSampleBoneSkirt},
    {"bone.sleeve", mmd::names::kSampleBoneSleeve},
    {"bone.cloth", mmd::names::kSampleBoneCloth},
    {"bone.anchor", mmd::names::kSampleBoneAnchor},
    {"bone.loose", mmd::names::kSampleBoneLoose},
    {"bone.fold", mmd::names::kSampleBoneFold},
    {"bone.cross", mmd::names::kSampleBoneCross},
    {"bone.holder", mmd::names::kSampleBoneHolder},
    {"bone.sharer", mmd::names::kSampleBoneSharer},
    {"bone.held", mmd::names::kSampleBoneHeld},
    {"bone.press", mmd::names::kSampleBonePress},
    {"bone.rest-root", mmd::names::kSampleBoneRestRoot},
    {"bone.rest-upper", mmd::names::kSampleBoneRestUpper},
    {"bone.rest-lower", mmd::names::kSampleBoneRestLower},
    {"bone.rest-hand", mmd::names::kSampleBoneRestHand},
    {"bone.rest-hand-ik", mmd::names::kSampleBoneRestHandIk},
    {"bone.append-parent", mmd::names::kSampleBoneTranslationAppendParent},
    {"bone.named-like-a-controller", mmd::names::kSampleBoneNamedLikeAController},
    {"bone.append-child", mmd::names::kSampleBoneTranslationAppendChild},
    {"bone.rotation-append-child", mmd::names::kSampleBoneRotationAppendChild},
    {"material.bare", mmd::names::kSampleMaterialBare},
    {"material.skirt", mmd::names::kSampleMaterialSkirt},
    {"material.leg", mmd::names::kSampleMaterialLeg},
    {"material.fold", mmd::names::kSampleMaterialFold},
    {"material.holder", mmd::names::kSampleMaterialHolder},
    {"material.sharer", mmd::names::kSampleMaterialSharer},
    {"material.held", mmd::names::kSampleMaterialHeld},
    {"material.press", mmd::names::kSampleMaterialPress},
    {"material.cloth", mmd::names::kSampleMaterialCloth},
    {"material.sleeve", mmd::names::kSampleMaterialSleeve},
    {"material.rest-held", mmd::names::kSampleMaterialRestHeld},
    {"material.rest-patch", mmd::names::kSampleMaterialRestPatch},
    {"morph.blink", mmd::names::kMmdMorphBlink},
    {"morph.blink2", mmd::names::kMmdMorphBlink2},
    {"morph.brow", mmd::names::kMmdMorphBrowUp},
    {"morph.a", mmd::names::kMmdMorphA},
    {"morph.flip", mmd::names::kMmdMorphFlip},
    {"morph.impulse", mmd::names::kSampleMorphImpulse},
    {"frame.body", mmd::names::kSampleFrameBody},
    {"frame.expression", mmd::names::kSampleFrameExpression},
    {"frame.legs", mmd::names::kSampleFrameLegs},
    {"frame.physics", mmd::names::kSampleFramePhysics},
    {"rigid-body.ball", mmd::names::kSampleRigidBodyBall},
    {"rigid-body.capsule", mmd::names::kSampleRigidBodyCapsule},
    {"rigid-body.plate", mmd::names::kSampleRigidBodyThinPlate},
    {"rigid-body.hanging", mmd::names::kSampleRigidBodyHangingBall},
    {"joint.hinge", mmd::names::kSampleJointHinge},
    {"joint.spring", mmd::names::kSampleJointSpring},
    {"soft-body.cloth", mmd::names::kSampleSoftBody},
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
