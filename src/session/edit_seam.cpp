#include "session/edit_seam.h"
#include "core/env.h"

#include "eval/camera_key_edit.h"
#include "eval/ik_constraint_graph.h"
#include "eval/motion_edit.h"
#include "eval/vmd_draft.h"
#include "session/phase_ledger.h"
#include "session/timeline.h"
#include "io/json_writer.h"
#include "io/vmd_file.h"
#include "operators/registry.h"
#include "report/digest.h"

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>

namespace mmdm {
namespace session {
namespace {

std::string float_text(float value) { return json::number(value); }

std::string vec3_text(const Vec3 &value) {
    return float_text(value.x) + "," + float_text(value.y) + "," + float_text(value.z);
}

std::string quat_text(const Quat &value) {
    return float_text(value.x) + "," + float_text(value.y) + "," + float_text(value.z) + "," + float_text(value.w);
}

std::string status_text(CallStatus status, bool ok) {
    switch (status) {
    case CallStatus::Ran:
        return ok ? "ok" : "operator-failed";
    case CallStatus::UnknownOperator:
        return "unknown-operator";
    case CallStatus::InvalidParams:
        return "invalid-params";
    case CallStatus::FlagScopeRefused:
        return "flag-scope-refused";
    case CallStatus::ContextRefused:
        return "operator-failed";
    }
    return "?";
}

constexpr const char *kFailPrefix = "[FAIL] ";

std::string first_fail_text(const std::vector<std::string> &lines) {
    for (const std::string &line : lines) {
        if (line.compare(0, std::strlen(kFailPrefix), kFailPrefix) == 0) {
            return line.substr(std::strlen(kFailPrefix));
        }
    }
    return std::string();
}

std::string joined_log(const std::vector<std::string> &lines) {
    std::string out;
    for (const std::string &line : lines) {
        if (!out.empty())
            out += "\n";
        out += line;
    }
    return out;
}

//   一份模型的产物只有那一份的骨与形态：镜头轨是场景的事实，它在 write_camera_bytes 那一半。
bool encode_product(const Scene &scene, std::size_t model, std::vector<std::uint8_t> *encoded,
                    EditProductEvidence *evidence, std::string *error) {
    if (model >= scene.models.size()) {
        *error = "this scene holds " + std::to_string(scene.models.size()) +
                 " model instance(s) and the one whose product was asked for is not one of them";
        return false;
    }
    const VmdDraft draft = draft_from_motion(scene.models[model], Motion(), UnkeyedPlacement::Anchored);
    const io::VmdFile file = draft.to_vmd_file();
    std::string write_error;
    std::vector<std::string> write_warnings;
    if (!io::write_vmd_bytes(file, *encoded, &write_error, &write_warnings)) {
        *error = write_error;
        return false;
    }
    //   产物里那三样键各几条，读的是刚写出去的那一份文件（不是另算一遍动作）。
    evidence->bone_keys = file.bone_keys.size();
    evidence->morph_keys = file.morph_keys.size();
    evidence->camera_keys = file.camera_keys.size();
    return true;
}

}

std::string carrier_not_reproducible_text(const CarrierVerdict &verdict) {
    char buffer[2048];
    std::snprintf(buffer, sizeof(buffer),
                  "motion_edit.source_not_reproducible: re-encoding the source motion WITHOUT any edit gives "
                  "%zu bytes against the source file's %zu, and the first difference is at byte %zu. The GUI "
                  "does NOT refuse the save, and that is a DELIBERATE difference from the CLI's motion_set_key "
                  "(which refuses the same file with the same judgement): in a GUI, losing the work you just "
                  "did is worse than bytes changing WITH the reason named out loud. So the file this session "
                  "writes is NOT byte-identical to the source in the sections the internal motion cannot carry. "
                  "Typical causes: a light or self shadow section (the internal motion has no channel for "
                  "them), an IK section whose 'visible' byte is not 0/1, or a file whose record order the "
                  "internal representation cannot carry (vmd.file_order_unavailable). collapse and "
                  "motion_set_key refuse the same files with the same judgement",
                  verdict.reencoded_bytes, verdict.source_bytes, verdict.first_difference);
    return std::string(buffer);
}

std::string carrier_stays_in_the_session_text() {
    return "[WARN] timeline: this verdict from loading stays in the session (carrier); the write-back path"
           " says it again verbatim - the GUI does NOT refuse to save: destroying what the user just did is worse than a few"
           " bytes changing while saying so clearly (the CLI motion_set_key does refuse on the same file, that is a deliberate"
           " difference; the naming on the GUI side is produced by"
           " carrier_not_reproducible_text() in src/session/edit_seam.h). What is compared here is the SOURCE MOTION FILE,"
           " and the motion embedded in the project file is that source AFTER the edits";
}

std::string carrier_identical_text(const CarrierVerdict &verdict) {
    char buffer[512];
    std::snprintf(buffer, sizeof(buffer),
                  "motion_edit.carrier: re_encoded=%zu bytes source=%zu bytes identical=true (the untouched "
                  "records are the source file's own bytes -- verified at load, not assumed)",
                  verdict.reencoded_bytes, verdict.source_bytes);
    return std::string(buffer);
}

const char *edit_kind_name(EditKind kind) { return kind == EditKind::Set ? "set" : "delete"; }

const char *edit_operator_name(EditKind kind) {
    return kind == EditKind::Set ? kEditOperatorSetName : kEditOperatorDeleteName;
}

namespace {}

std::string TimelineSession::product_evidence_key(std::size_t model) const {
    return edit_digest_key() + "/" + std::to_string(model);
}

EditProductEvidence TimelineSession::product_evidence_now(std::size_t model) const {
    const std::string key = product_evidence_key(model);
    const EditProductEvidence *held = cache_.the_product_evidence_for(model, key);
    if (held != nullptr)
        return *held;
    PhaseTimer timer(Phase::MotionEncode);
    EditProductEvidence evidence;
    std::vector<std::uint8_t> encoded;
    std::string error;
    if (!encode_product(scene(), model, &encoded, &evidence, &error)) {
        evidence.problem = "this model's motion cannot be encoded into VMD bytes (" + error + ")";
    } else {
        evidence.ok = true;
        evidence.bytes = encoded.size();
        evidence.sha256 = sha256_of_bytes(encoded);
    }
    cache_.note_the_product_evidence(model, key, evidence);
    return evidence;
}

void fill_product_evidence(EditOutcome &outcome, const TimelineSession &session, std::size_t model) {
    const EditProductEvidence evidence = session.product_evidence_now(model);
    if (!evidence.ok) {
        outcome.product_error = evidence.problem;
        return;
    }
    outcome.product_bytes = evidence.bytes;
    outcome.product_sha256 = evidence.sha256;
}

EditOutcome apply_edit_request(TimelineSession &session, const EditRequest &request,
                               const mmdm::BoneSelection *selection, const CarrierVerdict *carrier) {
    Scene &scene = session.scene_for_write_back();
    EditOutcome outcome;
    outcome.attempted = true;
    outcome.carrier_checked = carrier != nullptr && carrier->checked;
    outcome.carrier_not_reproducible = carrier != nullptr && carrier->not_reproducible();
    if (carrier != nullptr && carrier->checked) {
        outcome.carrier_problem = outcome.carrier_not_reproducible ? carrier_not_reproducible_text(*carrier)
                                                                   : carrier_identical_text(*carrier);
        outcome.log =
            log_line(outcome.carrier_not_reproducible ? LogLevel::Warn : LogLevel::Info, outcome.carrier_problem);
    }
    outcome.operator_name = edit_operator_name(request.kind);

    Params params;
    params["bone"] = request.bone_name;
    params["frame"] = std::to_string(request.frame);
    if (request.kind == EditKind::Set) {
        if (request.has_translation)
            params["translation"] = vec3_text(request.transform.translate);
        if (request.has_rotation)
            params["rotation"] = quat_text(request.transform.rotate);
    }

    InteractionContext ctx(session);
    ctx.scene = &scene;
    ctx.active_model = request.model;
    ctx.frame = static_cast<FrameIndex>(request.frame);
    ctx.journal = &session.undo_stack();
    ctx.selection = selection;

    outcome.operator_found = (Registry::instance().find(outcome.operator_name) != nullptr);

    OperatorResult result;
    std::string problem;
    const CallStatus status = OperatorDoor::instance().call(outcome.operator_name, params, result, ctx, &problem);
    outcome.status = status_text(status, result.ok);
    outcome.problem = !problem.empty() ? problem : first_fail_text(result.log);
    outcome.log = joined_log(result.log);
    outcome.ok = (status == CallStatus::Ran && result.ok);
    const bool ran_operator = (status == CallStatus::Ran && result.ok);
    outcome.wrote_edit = ran_operator && result.changed_edit_data;
    outcome.changed = outcome.wrote_edit;
    if (outcome.wrote_edit && outcome.ok) {
        PhysicsEditTouch touch;
        touch.model = request.model;
        touch.bone = request.bone_name;
        touch.key_frame = static_cast<FrameIndex>(request.frame);
        session.note_the_edit(touch);
    }

    return outcome;
}

EditOutcome apply_restore_request(TimelineSession &session, const BoneKeyRestore &restore,
                                  const mmdm::BoneSelection *selection, const CarrierVerdict *carrier) {
    Scene &scene = session.scene_for_write_back();
    EditOutcome outcome;
    outcome.attempted = true;
    outcome.operator_name = kEditOperatorRestoreName;
    outcome.carrier_checked = carrier != nullptr && carrier->checked;
    outcome.carrier_not_reproducible = carrier != nullptr && carrier->not_reproducible();
    if (carrier != nullptr && carrier->checked) {
        outcome.carrier_problem = outcome.carrier_not_reproducible ? carrier_not_reproducible_text(*carrier)
                                                                   : carrier_identical_text(*carrier);
        outcome.log =
            log_line(outcome.carrier_not_reproducible ? LogLevel::Warn : LogLevel::Info, outcome.carrier_problem);
    }

    Params params;
    params["bone"] = restore.bone;
    params["frame"] = std::to_string(restore.frame);

    InteractionContext ctx(session);
    ctx.scene = &scene;
    ctx.active_model = restore.model;
    ctx.frame = restore.frame;
    ctx.journal = nullptr;
    ctx.selection = selection;
    ctx.restore = &restore;

    outcome.operator_found = (Registry::instance().find(outcome.operator_name) != nullptr);

    OperatorResult result;
    std::string problem;
    const CallStatus status = OperatorDoor::instance().call(outcome.operator_name, params, result, ctx, &problem);
    outcome.status = status_text(status, result.ok);
    outcome.problem = !problem.empty() ? problem : first_fail_text(result.log);
    outcome.log = joined_log(result.log);
    outcome.ok = (status == CallStatus::Ran && result.ok);
    const bool ran_operator = outcome.ok;
    outcome.wrote_edit = ran_operator && result.changed_edit_data;
    outcome.changed = outcome.wrote_edit;
    if (outcome.wrote_edit && outcome.ok) {
        PhysicsEditTouch touch;
        touch.model = restore.model;
        touch.bone = restore.bone;
        touch.key_frame = static_cast<FrameIndex>(restore.frame);
        session.note_the_edit(touch);
    }

    return outcome;
}

EditOutcome apply_morph_edit_request(TimelineSession &session, const MorphEditRequest &request,
                                     const CarrierVerdict *carrier) {
    Scene &scene = session.scene_for_write_back();
    EditOutcome outcome;
    outcome.attempted = true;
    outcome.operator_name = kMorphSetKeyOperatorName;
    outcome.carrier_checked = carrier != nullptr && carrier->checked;
    outcome.carrier_not_reproducible = carrier != nullptr && carrier->not_reproducible();
    if (carrier != nullptr && carrier->checked) {
        outcome.carrier_problem = outcome.carrier_not_reproducible ? carrier_not_reproducible_text(*carrier)
                                                                   : carrier_identical_text(*carrier);
        outcome.log =
            log_line(outcome.carrier_not_reproducible ? LogLevel::Warn : LogLevel::Info, outcome.carrier_problem);
    }

    Params params;
    params["morph"] = request.morph;
    params["frame"] = std::to_string(request.frame);
    params["weight"] = float_text(request.weight);

    InteractionContext ctx(session);
    ctx.scene = &scene;
    ctx.active_model = request.model;
    ctx.frame = static_cast<FrameIndex>(request.frame);
    ctx.journal = &session.undo_stack();

    outcome.operator_found = (Registry::instance().find(outcome.operator_name) != nullptr);
    OperatorResult result;
    std::string problem;
    const CallStatus status = OperatorDoor::instance().call(outcome.operator_name, params, result, ctx, &problem);
    outcome.status = status_text(status, result.ok);
    outcome.problem = !problem.empty() ? problem : first_fail_text(result.log);
    outcome.log = joined_log(result.log);
    outcome.ok = (status == CallStatus::Ran && result.ok);
    outcome.wrote_edit = outcome.ok && result.changed_edit_data;
    outcome.changed = outcome.wrote_edit;
    if (outcome.wrote_edit && outcome.ok) {
        PhysicsEditTouch touch;
        touch.model = request.model;
        touch.morph = request.morph;
        touch.key_frame = static_cast<FrameIndex>(request.frame);
        session.note_the_edit(touch);
    }
    return outcome;
}

EditOutcome apply_camera_delete_request(TimelineSession &session, int frame) {
    EditOutcome outcome;
    outcome.attempted = true;
    outcome.operator_name = kCameraKeyDeleteOperatorName;

    Params params;
    params["frame"] = std::to_string(frame);

    InteractionContext ctx(session);
    ctx.scene = &session.scene_for_write_back();
    ctx.frame = static_cast<FrameIndex>(frame);
    ctx.journal = &session.undo_stack();

    outcome.operator_found = (Registry::instance().find(outcome.operator_name) != nullptr);
    OperatorResult result;
    std::string problem;
    const CallStatus status = OperatorDoor::instance().call(outcome.operator_name, params, result, ctx, &problem);
    outcome.status = status_text(status, result.ok);
    outcome.problem = !problem.empty() ? problem : first_fail_text(result.log);
    outcome.log = joined_log(result.log);
    outcome.ok = (status == CallStatus::Ran && result.ok);
    outcome.wrote_edit = outcome.ok && result.changed_edit_data;
    outcome.changed = outcome.wrote_edit;
    if (outcome.wrote_edit) {
        //   镜头不驱动任何一根骨：这一笔碰不到物理世界，撤销重演时也一样。
        PhysicsEditTouch touch;
        touch.scene_camera = true;
        touch.key_frame = static_cast<FrameIndex>(frame);
        session.note_the_edit(touch);
    }
    return outcome;
}

EditOutcome apply_morph_restore_request(TimelineSession &session, const MorphKeyRestore &restore,
                                        const CarrierVerdict *carrier, bool an_edit) {
    Scene &scene = session.scene_for_write_back();
    EditOutcome outcome;
    outcome.attempted = true;
    outcome.operator_name = kMorphRestoreRecordOperatorName;
    outcome.carrier_checked = carrier != nullptr && carrier->checked;
    outcome.carrier_not_reproducible = carrier != nullptr && carrier->not_reproducible();
    if (carrier != nullptr && carrier->checked) {
        outcome.carrier_problem = outcome.carrier_not_reproducible ? carrier_not_reproducible_text(*carrier)
                                                                   : carrier_identical_text(*carrier);
        outcome.log =
            log_line(outcome.carrier_not_reproducible ? LogLevel::Warn : LogLevel::Info, outcome.carrier_problem);
    }

    Params params;
    params["morph"] = restore.morph;
    params["frame"] = std::to_string(restore.frame);

    InteractionContext ctx(session);
    ctx.scene = &scene;
    ctx.active_model = restore.model;
    ctx.frame = restore.frame;
    ctx.journal = an_edit ? &session.undo_stack() : nullptr;
    ctx.morph_restore = &restore;

    outcome.operator_found = (Registry::instance().find(outcome.operator_name) != nullptr);
    OperatorResult result;
    std::string problem;
    const CallStatus status = OperatorDoor::instance().call(outcome.operator_name, params, result, ctx, &problem);
    outcome.status = status_text(status, result.ok);
    outcome.problem = !problem.empty() ? problem : first_fail_text(result.log);
    outcome.log = joined_log(result.log);
    outcome.ok = (status == CallStatus::Ran && result.ok);
    outcome.wrote_edit = outcome.ok && result.changed_edit_data;
    outcome.changed = outcome.wrote_edit;
    if (outcome.wrote_edit && outcome.ok) {
        PhysicsEditTouch touch;
        touch.model = restore.model;
        touch.morph = restore.morph;
        touch.key_frame = static_cast<FrameIndex>(restore.frame);
        session.note_the_edit(touch);
    }
    return outcome;
}

EditOutcome apply_camera_key_request(TimelineSession &session, const CameraKeyRequest &request) {
    Scene &scene = session.scene_for_write_back();
    EditOutcome outcome;
    outcome.attempted = true;
    outcome.operator_name = kCameraSetKeyOperatorName;
    Params params;
    params["frame"] = std::to_string(request.frame);
    params["look_at"] = vec3_text(request.look_at);
    params["angle"] = vec3_text(request.angle);
    params["distance"] = float_text(request.distance);
    params["fov"] = float_text(request.fov_degrees);
    params["perspective"] = request.perspective ? "on" : "off";

    InteractionContext ctx(session);
    ctx.scene = &scene;
    ctx.frame = static_cast<FrameIndex>(request.frame);
    ctx.journal = &session.undo_stack();

    outcome.operator_found = (Registry::instance().find(outcome.operator_name) != nullptr);
    OperatorResult result;
    std::string problem;
    const CallStatus status = OperatorDoor::instance().call(outcome.operator_name, params, result, ctx, &problem);
    outcome.status = status_text(status, result.ok);
    outcome.problem = !problem.empty() ? problem : first_fail_text(result.log);
    outcome.log = joined_log(result.log);
    outcome.ok = (status == CallStatus::Ran && result.ok);
    outcome.wrote_edit = outcome.ok && result.changed_edit_data;
    outcome.changed = outcome.wrote_edit;
    if (outcome.wrote_edit && outcome.ok)
        session.note_edit_data_may_have_changed();
    return outcome;
}

EditOutcome apply_takeover_request(TimelineSession &session, const IkTakeoverRequest &request,
                                   const mmdm::BoneSelection *selection) {
    EditOutcome outcome;
    outcome.attempted = true;
    outcome.operator_name = kTakeoverOperatorName;
    InteractionContext ctx(session);
    ctx.scene = &session.scene_for_write_back();
    ctx.active_model = request.model;
    ctx.frame = static_cast<FrameIndex>(request.frame);
    ctx.journal = &session.undo_stack();
    ctx.selection = selection;
    ctx.ik_graph = session.ik_graph_for_write_back(ctx.active_model);

    outcome.operator_found = (Registry::instance().find(outcome.operator_name) != nullptr);
    Params params;
    params["chain"] = request.chain;
    params["frame"] = std::to_string(request.frame);
    OperatorResult result;
    std::string problem;
    const CallStatus status = OperatorDoor::instance().call(outcome.operator_name, params, result, ctx, &problem);
    outcome.status = status_text(status, result.ok);
    outcome.problem = !problem.empty() ? problem : first_fail_text(result.log);
    outcome.log += joined_log(result.log);
    outcome.ok = (status == CallStatus::Ran && result.ok);
    outcome.wrote_edit = outcome.ok && result.changed_edit_data;
    outcome.changed = outcome.wrote_edit;
    if (outcome.ok) {
        const std::string text = session.ik_graph_text(ctx.active_model);
        outcome.product_bytes = text.size();
        outcome.product_sha256 = sha256_of_text(text);
    }
    return outcome;
}

std::string edit_request_json(const EditRequest &request) {
    return "{\"kind\":" + json::quote(edit_kind_name(request.kind)) + ",\"frame\":" + json::integer(request.frame) +
           ",\"bone\":" + json::integer(request.bone) + ",\"bone_name\":" + json::quote(request.bone_name) +
           ",\"has_translation\":" + std::string(request.has_translation ? "true" : "false") +
           ",\"has_rotation\":" + std::string(request.has_rotation ? "true" : "false") +
           ",\"transform\":" + gizmo_transform_json(request.transform) + "}";
}

std::string edit_outcome_json(const EditOutcome &outcome) {
    return "{\"attempted\":" + std::string(outcome.attempted ? "true" : "false") +
           ",\"operator\":" + json::quote(outcome.operator_name) +
           ",\"operator_found\":" + std::string(outcome.operator_found ? "true" : "false") +
           ",\"ok\":" + std::string(outcome.ok ? "true" : "false") + ",\"status\":" + json::quote(outcome.status) +
           ",\"problem\":" + json::quote(outcome.problem) + ",\"before_sha256\":" + json::quote(outcome.before_sha256) +
           ",\"after_sha256\":" + json::quote(outcome.after_sha256) +
           ",\"carrier_checked\":" + std::string(outcome.carrier_checked ? "true" : "false") +
           ",\"carrier_not_reproducible\":" + std::string(outcome.carrier_not_reproducible ? "true" : "false") +
           ",\"carrier_problem\":" + json::quote(outcome.carrier_problem) +
           ",\"wrote_edit\":" + std::string(outcome.wrote_edit ? "true" : "false") +
           ",\"changed\":" + std::string(outcome.changed ? "true" : "false") +
           ",\"product_bytes\":" + json::integer(static_cast<long long>(outcome.product_bytes)) +
           ",\"product_sha256\":" + json::quote(outcome.product_sha256) +
           ",\"product_error\":" + json::quote(outcome.product_error) + ",\"log\":" + json::quote(outcome.log) + "}";
}

}
}
