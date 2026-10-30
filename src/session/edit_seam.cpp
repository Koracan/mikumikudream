#include "session/edit_seam.h"
#include "core/env.h"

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
namespace gui {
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
    case CallStatus::NoInvoke:
        return "no-invoke";
    case CallStatus::ContextRefused:
    case CallStatus::NoExecute:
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

void bypass_direct_write(Scene &scene, const EditRequest &request) {
    if (request.model >= scene.models.size())
        return;
    Motion &motion = scene.models[request.model].motion;
    BoneTrack *track = nullptr;
    for (BoneTrack &candidate : motion.bone_tracks) {
        if (!request.bone_name.empty() && candidate.bone_name == request.bone_name) {
            track = &candidate;
            break;
        }
    }
    if (request.kind == EditKind::Delete) {
        if (track == nullptr)
            return;
        for (std::size_t i = 0; i < track->keyframes.size(); i++) {
            if (track->keyframes[i].frame == static_cast<FrameIndex>(request.frame)) {
                track->keyframes.erase(track->keyframes.begin() + static_cast<std::ptrdiff_t>(i));
                return;
            }
        }
        return;
    }
    if (track == nullptr) {
        BoneTrack fresh;
        fresh.bone_name = request.bone_name;
        motion.bone_tracks.push_back(fresh);
        track = &motion.bone_tracks.back();
    }
    BoneKeyframe key;
    key.frame = static_cast<FrameIndex>(request.frame);
    key.translation = request.transform.translate;
    key.rotation = Vec4{request.transform.rotate.x, request.transform.rotate.y, request.transform.rotate.z,
                        request.transform.rotate.w};
    track->keyframes.push_back(key);
}

void bypass_direct_morph_write(Scene &scene, const MorphEditRequest &request) {
    if (request.model >= scene.models.size())
        return;
    Motion &motion = scene.models[request.model].motion;
    MorphTrack *track = nullptr;
    for (MorphTrack &candidate : motion.morph_tracks) {
        if (candidate.morph_name == request.morph) {
            track = &candidate;
            break;
        }
    }
    if (track != nullptr) {
        for (MorphKeyframe &key : track->keyframes) {
            if (key.frame == static_cast<FrameIndex>(request.frame)) {
                key.weight = request.weight;
                return;
            }
        }
    } else {
        motion.morph_tracks.push_back(MorphTrack{});
        motion.morph_tracks.back().morph_name = request.morph;
        track = &motion.morph_tracks.back();
    }
    track->keyframes.push_back(MorphKeyframe{static_cast<FrameIndex>(request.frame), request.weight, -1, {}});
}

void bypass_direct_morph_restore(Scene &scene, const MorphKeyRestore &restore) {
    if (restore.model >= scene.models.size())
        return;
    Motion &motion = scene.models[restore.model].motion;
    MorphTrack *track = nullptr;
    for (MorphTrack &candidate : motion.morph_tracks) {
        if (candidate.morph_name == restore.morph) {
            track = &candidate;
            break;
        }
    }
    if (!restore.record_present) {
        if (track == nullptr)
            return;
        for (std::size_t i = 0; i < track->keyframes.size(); i++) {
            if (track->keyframes[i].frame == restore.frame) {
                track->keyframes.erase(track->keyframes.begin() + static_cast<std::ptrdiff_t>(i));
                return;
            }
        }
        return;
    }
    if (track == nullptr) {
        motion.morph_tracks.push_back(MorphTrack{});
        motion.morph_tracks.back().morph_name = restore.morph;
        track = &motion.morph_tracks.back();
    }
    for (MorphKeyframe &key : track->keyframes) {
        if (key.frame == restore.frame) {
            key = restore.record;
            return;
        }
    }
    track->keyframes.push_back(restore.record);
}

void bypass_direct_restore(Scene &scene, const BoneKeyRestore &restore) {
    if (scene.models.empty() || restore.model >= scene.models.size())
        return;
    Motion &motion = scene.models[restore.model].motion;
    BoneTrack *track = nullptr;
    for (BoneTrack &candidate : motion.bone_tracks) {
        if (candidate.bone_name == restore.bone) {
            track = &candidate;
            break;
        }
    }
    if (!restore.record_present) {
        if (track == nullptr)
            return;
        for (std::size_t i = 0; i < track->keyframes.size(); i++) {
            if (track->keyframes[i].frame == restore.frame) {
                track->keyframes.erase(track->keyframes.begin() + static_cast<std::ptrdiff_t>(i));
                return;
            }
        }
        return;
    }
    if (track == nullptr) {
        BoneTrack fresh;
        fresh.bone_name = restore.bone;
        motion.bone_tracks.push_back(fresh);
        track = &motion.bone_tracks.back();
    }
    for (BoneKeyframe &key : track->keyframes) {
        if (key.frame == restore.frame) {
            key = restore.record;
            return;
        }
    }
    track->keyframes.push_back(restore.record);
}

//   绕开写回缝的那一笔也改了编辑数据：版本号在这里走一格。这条路上没有任何一处 refresh 会替它推进
//   （调用方看到的是被拒，于是都不去刷新），而按版本命中的读者会因此交出陈旧的读数。
void the_bypassed_write_moves_the_edit_version(TimelineSession &session, std::size_t model) {
    session.note_edit_data_may_have_changed(model);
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

namespace {

constexpr const char *kProductEvidenceForgottenEnv = "MMDM_PRODUCT_EVIDENCE_FORGOTTEN";

bool the_product_evidence_is_forgotten() {
    const char *text = mmdm::environment(kProductEvidenceForgottenEnv);
    return text != nullptr && std::strcmp(text, "1") == 0;
}

}

std::string TimelineSession::product_evidence_key(std::size_t model) const {
    return edit_digest_key() + "/" + std::to_string(model);
}

EditProductEvidence TimelineSession::product_evidence_now(std::size_t model) const {
    const bool forgotten = the_product_evidence_is_forgotten();
    if (forgotten && !product_evidence_said_it_forgets_) {
        product_evidence_said_it_forgets_ = true;
        std::fprintf(stderr,
                     "[WARN] edit seam: $%s=1 is injected: every naming of a model's product evidence encodes that"
                     " motion again, so the second naming of one version costs what the first one did. This is a"
                     " TEST INJECTION (the counter-proof of 'one version is encoded once'), not a normal path.\n",
                     kProductEvidenceForgottenEnv);
        std::fflush(stderr);
    }
    if (product_evidence_held_.size() <= model)
        product_evidence_held_.resize(model + 1);
    ProductEvidenceHeld &held = product_evidence_held_[model];
    const std::string key = product_evidence_key(model);
    if (!forgotten && held.holds && held.key == key)
        return held.evidence;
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
    held.evidence = evidence;
    held.key = key;
    held.holds = true;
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

bool restore_bypass_from_environment(std::string *warn_line) {
    const char *text = mmdm::environment("MMDM_RESTORE_BYPASS");
    const bool bypass = (text != nullptr && std::strcmp(text, "direct-write") == 0);
    if (warn_line != nullptr) {
        warn_line->clear();
        if (bypass) {
            *warn_line =
                "[WARN] edit seam: $MMDM_RESTORE_BYPASS=direct-write is injected: the motion is modified DIRECTLY, BYPASSING the operator"
                " (the restore path of undo was written directly). This is a TEST INJECTION (counter-proof: bypassing the operator to modify data must go"
                " red - the same guard as $MMDM_EDIT_BYPASS), not a normal path.";
        } else if (text != nullptr && *text != '\0') {
            *warn_line =
                std::string("[WARN] edit seam: $MMDM_RESTORE_BYPASS='") + text +
                "' is not recognised (only 'direct-write' is); treated as NOT injected - a mistyped injection must never take effect silently.";
        }
    }
    return bypass;
}

bool edit_bypass_from_environment(std::string *warn_line) {
    const char *text = mmdm::environment("MMDM_EDIT_BYPASS");
    const bool bypass = (text != nullptr && std::strcmp(text, "direct-write") == 0);
    if (warn_line != nullptr) {
        warn_line->clear();
        if (bypass) {
            *warn_line =
                "[WARN] edit seam: $MMDM_EDIT_BYPASS=direct-write is injected: a key is put into the motion DIRECTLY, BYPASSING the seam"
                " (the path the ticket forbids in item 4). This is a TEST INJECTION (counter-proof:"
                " bypassing the operator to modify data must go red), not a normal path.";
        } else if (text != nullptr && *text != '\0') {
            *warn_line =
                std::string("[WARN] edit seam: $MMDM_EDIT_BYPASS='") + text +
                "' is not recognised (only 'direct-write' is); treated as NOT injected - a mistyped injection must never take effect silently.";
        }
    }
    return bypass;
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

    std::string bypass_warning;
    const bool bypass = edit_bypass_from_environment(&bypass_warning);
    if (!bypass_warning.empty()) {
        outcome.log += (outcome.log.empty() ? "" : "\n") + bypass_warning;
    }

    Params params;
    params["bone"] = request.bone_name;
    params["frame"] = std::to_string(request.frame);
    if (request.kind == EditKind::Set) {
        if (request.has_translation)
            params["translation"] = vec3_text(request.transform.translate);
        if (request.has_rotation)
            params["rotation"] = quat_text(request.transform.rotate);
    }

    InteractionContext ctx;
    ctx.scene = &scene;
    ctx.active_model = request.model;
    ctx.frame = static_cast<FrameIndex>(request.frame);
    ctx.journal = &session.undo_stack();
    ctx.selection = selection;

    outcome.operator_found = (Registry::instance().find(outcome.operator_name) != nullptr);

    bool ran_operator = false;
    if (bypass) {
        bypass_direct_write(scene, request);
        outcome.status = "bypassed";
        outcome.ok = false;
        outcome.wrote_edit = true;
    } else {
        OperatorResult result;
        std::string problem;
        const CallStatus status = call_operator(outcome.operator_name, params, result, Way::Invoke, &ctx, &problem);
        outcome.status = status_text(status, result.ok);
        outcome.problem = !problem.empty() ? problem : first_fail_text(result.log);
        outcome.log = joined_log(result.log);
        outcome.ok = (status == CallStatus::Ran && result.ok);
        ran_operator = (status == CallStatus::Ran && result.ok);
        outcome.wrote_edit = ran_operator && result.changed_edit_data;
    }
    outcome.changed = outcome.wrote_edit;
    outcome.bypassed = bypass;
    if (outcome.wrote_edit && outcome.ok) {
        PhysicsEditTouch touch;
        touch.model = request.model;
        touch.bone = request.bone_name;
        touch.key_frame = static_cast<FrameIndex>(request.frame);
        session.note_the_edit(touch);
    }

    if (outcome.bypassed) {
        the_bypassed_write_moves_the_edit_version(session, request.model);
        outcome.problem =
            "the edit data CHANGED after the write-back, and someone bypassed the only"
            " write-back seam to do it ($MMDM_EDIT_BYPASS=direct-write): expected the operator '" +
            outcome.operator_name + "' to be the one that writes (it is " +
            (outcome.operator_found ? "in the registry, but this run never reached it" : "not in the registry") +
            "), actual = the Motion/Scene was written directly without it. The ticket forbids"
            " this in item 4 (the GUI layer holds no business logic, only operators"
            " may change data).";
        outcome.log += (outcome.log.empty() ? "" : "\n") + log_line(LogLevel::Fail, outcome.problem);
        return outcome;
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

    std::string bypass_warning;
    const bool bypass = restore_bypass_from_environment(&bypass_warning);
    if (!bypass_warning.empty()) {
        outcome.log += (outcome.log.empty() ? "" : "\n") + bypass_warning;
    }

    Params params;
    params["bone"] = restore.bone;
    params["frame"] = std::to_string(restore.frame);

    InteractionContext ctx;
    ctx.scene = &scene;
    ctx.active_model = restore.model;
    ctx.frame = restore.frame;
    ctx.journal = nullptr;
    ctx.selection = selection;
    ctx.restore = &restore;

    outcome.operator_found = (Registry::instance().find(outcome.operator_name) != nullptr);

    bool ran_operator = false;
    if (bypass) {
        bypass_direct_restore(scene, restore);
        outcome.status = "bypassed";
        outcome.ok = false;
        outcome.wrote_edit = true;
    } else {
        OperatorResult result;
        std::string problem;
        const CallStatus status = call_operator(outcome.operator_name, params, result, Way::Invoke, &ctx, &problem);
        outcome.status = status_text(status, result.ok);
        outcome.problem = !problem.empty() ? problem : first_fail_text(result.log);
        outcome.log = joined_log(result.log);
        outcome.ok = (status == CallStatus::Ran && result.ok);
        ran_operator = outcome.ok;
        outcome.wrote_edit = ran_operator && result.changed_edit_data;
    }

    outcome.changed = outcome.wrote_edit;
    outcome.bypassed = bypass;
    if (outcome.wrote_edit && outcome.ok) {
        PhysicsEditTouch touch;
        touch.model = restore.model;
        touch.bone = restore.bone;
        touch.key_frame = static_cast<FrameIndex>(restore.frame);
        session.note_the_edit(touch);
    }

    if (outcome.bypassed) {
        the_bypassed_write_moves_the_edit_version(session, restore.model);
        outcome.problem =
            "the edit data CHANGED after the restore, and someone bypassed the only"
            " write-back seam to do it ($MMDM_RESTORE_BYPASS=direct-write): expected the"
            " operator '" +
            outcome.operator_name + "' to be the one that writes (it is " +
            (outcome.operator_found ? "in the registry, but this run never reached it" : "not in the registry") +
            "), actual = the Motion/Scene was written directly without it. Undo and edit share"
            " the SAME seam and the same guard.";
        outcome.log += (outcome.log.empty() ? "" : "\n") + log_line(LogLevel::Fail, outcome.problem);
        return outcome;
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

    std::string bypass_warning;
    const bool bypass = edit_bypass_from_environment(&bypass_warning);
    if (!bypass_warning.empty())
        outcome.log += (outcome.log.empty() ? "" : "\n") + bypass_warning;

    Params params;
    params["morph"] = request.morph;
    params["frame"] = std::to_string(request.frame);
    params["weight"] = float_text(request.weight);

    InteractionContext ctx;
    ctx.scene = &scene;
    ctx.active_model = request.model;
    ctx.frame = static_cast<FrameIndex>(request.frame);
    ctx.journal = &session.undo_stack();

    outcome.operator_found = (Registry::instance().find(outcome.operator_name) != nullptr);
    if (bypass) {
        bypass_direct_morph_write(scene, request);
        outcome.status = "bypassed";
        outcome.ok = false;
        outcome.wrote_edit = true;
    } else {
        OperatorResult result;
        std::string problem;
        const CallStatus status = call_operator(outcome.operator_name, params, result, Way::Invoke, &ctx, &problem);
        outcome.status = status_text(status, result.ok);
        outcome.problem = !problem.empty() ? problem : first_fail_text(result.log);
        outcome.log = joined_log(result.log);
        outcome.ok = (status == CallStatus::Ran && result.ok);
        outcome.wrote_edit = outcome.ok && result.changed_edit_data;
    }
    outcome.changed = outcome.wrote_edit;
    outcome.bypassed = bypass;
    if (outcome.wrote_edit && outcome.ok) {
        PhysicsEditTouch touch;
        touch.model = request.model;
        touch.morph = request.morph;
        touch.key_frame = static_cast<FrameIndex>(request.frame);
        session.note_the_edit(touch);
    }
    if (outcome.bypassed) {
        the_bypassed_write_moves_the_edit_version(session, request.model);
        outcome.problem =
            "the edit data CHANGED after the write-back, and someone bypassed the only write-back seam to"
            " do it ($MMDM_EDIT_BYPASS=direct-write): expected the operator '" +
            outcome.operator_name + "' to be the one that writes (it is " +
            (outcome.operator_found ? "in the registry, but this run never reached it" : "not in the registry") +
            "), actual = the Motion was written directly without it.";
        outcome.log += (outcome.log.empty() ? "" : "\n") + log_line(LogLevel::Fail, outcome.problem);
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

    std::string bypass_warning;
    const bool bypass = restore_bypass_from_environment(&bypass_warning);
    if (!bypass_warning.empty())
        outcome.log += (outcome.log.empty() ? "" : "\n") + bypass_warning;

    Params params;
    params["morph"] = restore.morph;
    params["frame"] = std::to_string(restore.frame);

    InteractionContext ctx;
    ctx.scene = &scene;
    ctx.active_model = restore.model;
    ctx.frame = restore.frame;
    ctx.journal = an_edit ? &session.undo_stack() : nullptr;
    ctx.morph_restore = &restore;

    outcome.operator_found = (Registry::instance().find(outcome.operator_name) != nullptr);
    if (bypass) {
        bypass_direct_morph_restore(scene, restore);
        outcome.status = "bypassed";
        outcome.ok = false;
        outcome.wrote_edit = true;
    } else {
        OperatorResult result;
        std::string problem;
        const CallStatus status = call_operator(outcome.operator_name, params, result, Way::Invoke, &ctx, &problem);
        outcome.status = status_text(status, result.ok);
        outcome.problem = !problem.empty() ? problem : first_fail_text(result.log);
        outcome.log = joined_log(result.log);
        outcome.ok = (status == CallStatus::Ran && result.ok);
        outcome.wrote_edit = outcome.ok && result.changed_edit_data;
    }
    outcome.changed = outcome.wrote_edit;
    outcome.bypassed = bypass;
    if (outcome.wrote_edit && outcome.ok) {
        PhysicsEditTouch touch;
        touch.model = restore.model;
        touch.morph = restore.morph;
        touch.key_frame = static_cast<FrameIndex>(restore.frame);
        session.note_the_edit(touch);
    }
    if (outcome.bypassed) {
        the_bypassed_write_moves_the_edit_version(session, restore.model);
        outcome.problem =
            "the edit data CHANGED after the restore, and someone bypassed the only write-back seam to"
            " do it ($MMDM_RESTORE_BYPASS=direct-write): expected the operator '" +
            outcome.operator_name + "' to be the one that writes (it is " +
            (outcome.operator_found ? "in the registry, but this run never reached it" : "not in the registry") +
            "), actual = the Motion was written directly without it. Undo and edit share the SAME"
            " seam and the same guard.";
        outcome.log += (outcome.log.empty() ? "" : "\n") + log_line(LogLevel::Fail, outcome.problem);
    }
    return outcome;
}

EditOutcome apply_takeover_request(TimelineSession &session, const IkTakeoverRequest &request,
                                   const mmdm::BoneSelection *selection) {
    EditOutcome outcome;
    outcome.attempted = true;
    outcome.operator_name = kTakeoverOperatorName;
    InteractionContext ctx;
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
    const CallStatus status = call_operator(outcome.operator_name, params, result, Way::Invoke, &ctx, &problem);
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
           ",\"bypassed\":" + std::string(outcome.bypassed ? "true" : "false") +
           ",\"product_bytes\":" + json::integer(static_cast<long long>(outcome.product_bytes)) +
           ",\"product_sha256\":" + json::quote(outcome.product_sha256) +
           ",\"product_error\":" + json::quote(outcome.product_error) + ",\"log\":" + json::quote(outcome.log) + "}";
}

}
}
