#pragma once

#include "core/scene.h"
#include "session/gizmo.h"
#include "operators/interaction_context.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

class TimelineSession;

constexpr const char *kEditOperatorSetName = "motion_set_key";
constexpr const char *kEditOperatorDeleteName = "motion_delete_key";
constexpr const char *kEditOperatorName = kEditOperatorSetName;

enum class EditKind { Set, Delete };

const char *edit_kind_name(EditKind kind);
const char *edit_operator_name(EditKind kind);

struct EditRequest {
    EditKind kind = EditKind::Set;
    int frame = 0;
    int bone = -1;
    std::string bone_name;
    GizmoTransform transform;
    bool has_translation = false;
    bool has_rotation = false;
};

struct CarrierVerdict {
    bool checked = false;
    bool ok = false;
    std::string error;
    bool matches_source = false;
    std::size_t reencoded_bytes = 0;
    std::size_t source_bytes = 0;
    std::size_t first_difference = 0;
    std::string unchecked_reason;
    bool not_reproducible() const { return checked && ok && !matches_source; }
};

std::string carrier_not_reproducible_text(const CarrierVerdict &verdict);
std::string carrier_identical_text(const CarrierVerdict &verdict);

struct EditOutcome {
    bool attempted = false;
    bool operator_found = false;
    bool ok = false;
    std::string operator_name;
    std::string status;
    std::string problem;
    std::string log;
    std::string before_sha256;
    std::string after_sha256;
    bool wrote_edit = false;
    bool changed = false;
    bool bypassed = false;
    std::size_t product_bytes = 0;
    std::string product_sha256;
    std::string product_error;
    bool carrier_checked = false;
    bool carrier_not_reproducible = false;
    std::string carrier_problem;
};

constexpr const char *kEditOperatorRestoreName = "motion_restore_record";

constexpr const char *kTakeoverOperatorName = "ik_takeover";

struct IkTakeoverRequest {
    std::string chain;
    int frame = 0;
};

EditOutcome apply_takeover_request(TimelineSession &session, const IkTakeoverRequest &request,
                                   const mmdm::BoneSelection *selection = nullptr);
EditOutcome apply_takeover_restore_request(TimelineSession &session, const IkTakeoverRestore &restore,
                                           const mmdm::BoneSelection *selection = nullptr);

enum class TakeoverBypass { None, Mark, Restore, Both };
TakeoverBypass takeover_bypass_from_environment(std::string *warn_line);

EditOutcome apply_edit_request(TimelineSession &session, const EditRequest &request,
                               const mmdm::BoneSelection *selection = nullptr,
                               const CarrierVerdict *carrier = nullptr);

EditOutcome apply_restore_request(TimelineSession &session, const BoneKeyRestore &restore,
                                  const mmdm::BoneSelection *selection = nullptr,
                                  const CarrierVerdict *carrier = nullptr);

struct EditProductEvidence {
    bool ok = false;
    std::size_t bytes = 0;
    std::string sha256;
    std::string problem;
};

EditProductEvidence product_evidence(const TimelineSession &session);

void fill_product_evidence(EditOutcome &outcome, const TimelineSession &session);

bool restore_bypass_from_environment(std::string *warn_line);

bool edit_bypass_from_environment(std::string *warn_line);

std::string edit_request_json(const EditRequest &request);
std::string edit_outcome_json(const EditOutcome &outcome);

}
}
