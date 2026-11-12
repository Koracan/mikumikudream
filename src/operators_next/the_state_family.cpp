#include "operators_next/the_state_family.h"

#include "core/log_line.h"
#include "eval/vmd_draft.h"
#include "io/vmd_file.h"
#include "operators_next/derived_store.h"
#include "operators_next/operator.h"
#include "operators_next/registry.h"
#include "operators_next/the_answer.h"
#include "operators_next/the_host_cells.h"
#include "operators_next/the_reading_text.h"
#include "operators_next/the_values.h"
#include "report/digest.h"
#include "session/frame_cells.h"
#include "session/phase_ledger.h"
#include "session/viewport_scene.h"

#include <cstdint>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

namespace {

TheStateStamp the_state_stamp(const EditData &edit, const session::View &view, const session::EditStack &history,
                              const DerivedStore &derived) {
    const TheHostCells &host = the_host_cells();
    TheStateStamp stamp;
    stamp.session_generation = host.session_generation;
    stamp.save_point = host.save_point.identity;
    stamp.render_device = host.render_device;
    stamp.project_path = host.project_path;
    stamp.edit_version = edit.identity();
    stamp.view = view.identity();
    stamp.undo_depth = history.depth();
    stamp.undo_cursor = history.cursor();
    stamp.history_cell = history.history_cell_identity();
    const int frame = the_display_frame(edit, view);
    const session::TimelineFrameState *record =
        frame < 0 ? nullptr : derived.the_frame_recorded_at(static_cast<FrameIndex>(frame), edit.identity());
    stamp.frame_recorded = record != nullptr;
    if (record != nullptr) {
        stamp.frame_identity = record->identity.text();
        stamp.frame_pose_sha256 = record->pose_sha256;
        stamp.frame_physics_advanced = record->physics_advanced;
    }
    return stamp;
}

//   The state: every cell is read off the value, the view, the history, the host's cells or the frame notebook, and
//   the snapshot answers the next question only while all of them stand where they stood.
session::AppState the_state(const EditData &edit, const session::View &view, const session::EditStack &history,
                            DerivedStore &derived) {
    const TheStateStamp now = the_state_stamp(edit, view, history, derived);
    if (derived.the_state_still_answers(now))
        return derived.the_held_state();
    bind_the_assets(derived, edit);
    const TheHostCells &host = the_host_cells();
    session::AppState state;
    {
        session::PhaseTimer timer(session::Phase::State);
        const session::CurrentModel standing = the_current_model(edit, view);
        const ModelAsset *asset = standing.present ? the_asset_of(derived, edit, standing.index) : nullptr;

        state.selected_bone = view.selection().main_bone();
        state.selected_bone_name = the_main_bone_name(view, asset);
        state.selected_bones = the_selected_bone_names(view, asset);
        for (const BoneIndex bone : view.selection().bones)
            state.selected_bone_indices.push_back(static_cast<int>(bone));
        const std::vector<int> morph_indices = the_selected_morph_indices(view, asset);
        state.selected_morph_indices = morph_indices;
        state.selected_morphs = the_morph_names_of(morph_indices, asset);
        state.selected_morph = state.selected_morphs.empty() ? std::string() : state.selected_morphs.back();
        state.selected_controller = view.selection().controller;
        state.selected_camera = view.selection().on_the_scene_camera;
        state.view_attached = view.attached();
        state.preview = view.preview();
        state.current_model = standing;
        state.render_device = host.render_device;

        state.instances = edit.models();
        state.from_project = !edit.project().format().empty();
        state.project_path = host.project_path;
        state.model_order = the_model_order(edit);
        state.has_model = standing.present;
        if (standing.present) {
            const ModelValue *held_model = edit.model_at(standing.index);
            state.has_motion = !held_model->record().motion_source().empty() || !held_model->motion().empty();
            state.model_path = held_model->record().source_path();
            state.motion_path = held_model->record().motion_source();
            state.model_name = asset != nullptr ? asset->name : std::string();
            state.model_identity = the_model_identity_cell(edit, standing.index);
            state.model_reference = the_model_reference(edit, standing.index);
            state.bones = asset != nullptr ? asset->skeleton.bones.size() : 0;
        }

        const ProjectSessionOptions &options = edit.project().session();
        state.start_frame = static_cast<int>(edit.start_frame());
        state.end_frame = static_cast<int>(the_timeline_end(edit));
        state.load_end_frame = edit.project().end_record();
        state.frame = the_display_frame(edit, view);
        state.cursor = static_cast<int>(view.cursor());

        state.gesture_bones = the_candidate_bone_names(view, asset);
        state.candidate_poses = static_cast<int>(state.gesture_bones.size());
        state.gesture_morphs = the_candidate_morph_names(view);
        state.candidate_morphs = static_cast<int>(state.gesture_morphs.size());
        state.undo_depth = history.depth();
        state.undo_cursor = history.cursor();
        state.edit_identity = edit.identity().hex();
        state.history_cell_identity = history.history_cell_identity().hex();

        state.profile = options.profile;
        state.substeps = options.substeps;
        const PhysicsProfile &profile = the_resolved_profile(derived, edit);
        state.profile_origin = options.profile == "none" ? std::string("null-stepper") : profile.origin_name();
        state.step_seconds = profile.step_seconds(options.substeps);
        state.gravity = edit.project().gravity();
        state.physics = options.physics;

        if (state.frame >= 0) {
            const session::TimelineFrameState *record =
                derived.the_frame_recorded_at(static_cast<FrameIndex>(state.frame), edit.identity());
            if (record != nullptr) {
                state.physics_advanced = record->physics_advanced;
                state.pose_sha256 = record->pose_sha256;
            }
        }
        state.dirty = edit.identity() != host.save_point.identity;
    }
    derived.hold_the_state(now, std::move(state));
    return derived.the_held_state();
}

TheEvidence the_evidence_of(const EditData &edit, DerivedStore &derived, std::size_t model) {
    const Identity key = edit.identity();
    TheEvidence reading;
    reading.model = model;
    reading.model_identity = the_model_identity_cell(edit, model);
    const ModelAsset *asset = the_asset_of(derived, edit, model);
    reading.bones = asset != nullptr ? asset->skeleton.bones.size() : 0;
    const session::EditProductEvidence *held = derived.the_product_evidence_for(model, key);
    if (held != nullptr) {
        reading.product_ok = held->ok;
        reading.product_bytes = held->bytes;
        reading.product_sha256 = held->sha256;
        reading.bone_keys = held->bone_keys;
        reading.morph_keys = held->morph_keys;
        reading.camera_keys = held->camera_keys;
        reading.problem = held->problem;
        return reading;
    }
    session::PhaseTimer timer(session::Phase::MotionEncode);
    session::EditProductEvidence product;
    const MotionValue *motion = edit.motion_of(model);
    if (motion == nullptr || asset == nullptr) {
        product.problem = "this session holds " + std::to_string(edit.models()) +
                          " model(s) and the one whose product was asked for is not one of them";
    } else {
        const VmdDraft draft = draft_from_motion(*motion, asset->name, std::vector<CameraKeyframe>());
        const io::VmdFile file = draft.to_vmd_file();
        std::vector<std::uint8_t> encoded;
        std::string error;
        std::vector<std::string> warnings;
        if (!io::write_vmd_bytes(file, encoded, &error, &warnings)) {
            product.problem = error;
        } else {
            product.ok = true;
            product.bytes = encoded.size();
            product.sha256 = sha256_of_bytes(encoded);
            product.bone_keys = file.bone_keys.size();
            product.morph_keys = file.morph_keys.size();
            product.camera_keys = file.camera_keys.size();
        }
    }
    derived.note_the_product_evidence(model, key, product);
    reading.product_ok = product.ok;
    reading.product_bytes = product.bytes;
    reading.product_sha256 = product.sha256;
    reading.bone_keys = product.bone_keys;
    reading.morph_keys = product.morph_keys;
    reading.camera_keys = product.camera_keys;
    reading.problem = product.problem;
    return reading;
}

//   The version the session is at, built out of the same cells the picture records: the value, the view, and what the
//   notebook says the pose of that frame was.
ThePictureVersion the_picture_version_now(const EditData &edit, const session::View &view, const DerivedStore &derived,
                                          FrameIndex frame) {
    ThePictureVersion version;
    version.view = view.picture_key();
    version.edit = edit.identity();
    if (const session::TimelineFrameState *record = derived.the_frame_recorded_at(frame, edit.identity())) {
        version.pose = record->pose_sha256;
        version.physics_advanced = record->physics_advanced;
    }
    return version;
}

TheAppearance the_picture_in_hand(const EditData &edit, const session::View &view, const DerivedStore &derived) {
    const ThePicture &picture = the_host_cells().picture;
    const session::AppViewport &assembly = picture.view;
    TheAppearance reading;
    reading.attempted = assembly.attempted;
    reading.frame = assembly.frame;
    reading.width = assembly.width;
    reading.height = assembly.height;
    reading.aspect = assembly.scene.aspect;
    if (!assembly.ok) {
        reading.problem = assembly.problem.empty()
                              ? std::string("there is no picture in hand yet: this session has assembled none (this"
                                            " reading assembles nothing and guesses no empty batch)")
                              : assembly.problem;
        return reading;
    }
    reading.ok = true;
    reading.camera_matrix_sha256 = assembly.scene.camera_matrix_sha256;
    reading.identity = assembly.scene.identity;
    reading.batch_sha256 = session::viewport_scene_digest(assembly.scene);
    reading.is_the_session_version = picture.version.the_same_version(
        the_picture_version_now(edit, view, derived, static_cast<FrameIndex>(assembly.frame)));
    if (!assembly.scene.instances.empty()) {
        reading.vertices = assembly.scene.instances[0].vertex_count;
        reading.indices = assembly.scene.instances[0].still.indices.size();
    }
    return reading;
}

AnswerNothing state_of_the_session(const Params &, const EditData &edit, const session::View &view,
                                   const session::EditStack &history, DerivedStore &derived) {
    const session::AppState found = the_state(edit, view, history, derived);
    AnswerNothing answer;
    answer.reading.shape = AnswerShape::State;
    answer.reading.text = the_state_text(found);
    answer.log.assign(1, log_line(LogLevel::Ok, std::string("state: the live state of this session, read now") +
                                                    "; this is a reading: it wrote nothing"));
    return answer;
}

AnswerNothing status_of_the_verdict(const Params &, const EditData &, const session::View &, const session::EditStack &,
                                    DerivedStore &) {
    const TheVerdict &carried = the_host_cells().the_verdict;
    AnswerNothing answer;
    answer.reading.shape = AnswerShape::Status;
    answer.reading.text = the_status_text(carried.status, carried.message);
    answer.log.assign(1, log_line(LogLevel::Ok, std::string("status: the last verdict this session carries is '") +
                                                    (carried.status.empty() ? std::string("-") : carried.status) +
                                                    "', with the sentence the status line shows; this is a reading:"
                                                    " it wrote nothing"));
    return answer;
}

AnswerNothing the_phase_ledger(const Params &, const EditData &, const session::View &, const session::EditStack &,
                               DerivedStore &) {
    const session::PhaseTotals totals = session::phase_totals();
    long long calls = 0;
    for (int phase = 0; phase < session::kPhaseCount; phase++)
        calls += totals.phase[phase].calls;
    AnswerNothing answer;
    answer.reading.shape = AnswerShape::Text;
    answer.reading.text = session::phase_totals_json();
    answer.log.assign(
        1, log_line(LogLevel::Ok, std::string("phases: ") + std::to_string(session::kPhaseCount) + " phase(s), " +
                                      std::to_string(calls) +
                                      " call(s) so far, each with a call count and a total in milliseconds; this is"
                                      " a reading: it wrote nothing"));
    return answer;
}

AnswerNothing the_picture(const Params &, const EditData &edit, const session::View &view, const session::EditStack &,
                          DerivedStore &derived) {
    const TheAppearance reading = the_picture_in_hand(edit, view, derived);
    AnswerNothing answer;
    answer.reading.shape = AnswerShape::Appearance;
    answer.reading.text = the_appearance_text(reading);
    if (!reading.ok) {
        answer.refuse("appearance: " + reading.problem);
        return answer;
    }
    const std::string versions =
        reading.is_the_session_version
            ? std::string("; it is the version this session is at (the value, the view and the pose of that frame)")
            : std::string("; it is NOT the version this session is at (the value, the view or the pose of that frame"
                          " moved since it was assembled)");
    answer.log.assign(
        1, log_line(LogLevel::Ok,
                    "appearance: the picture in hand (the one the last assembly this session produced;"
                    " this reading assembles nothing): frame " +
                        std::to_string(reading.frame) + ", " + std::to_string(reading.vertices) + " vertices + " +
                        std::to_string(reading.indices) + " indices, identity " + reading.identity + ", batch_sha256 " +
                        reading.batch_sha256 + ", camera_matrix_sha256 " +
                        (reading.camera_matrix_sha256.empty() ? std::string("-") : reading.camera_matrix_sha256) +
                        versions));
    return answer;
}

AnswerNothing the_product_of_one_model(const Params &params, const EditData &edit, const session::View &view,
                                       const session::EditStack &, DerivedStore &derived) {
    AnswerNothing answer;
    answer.reading.shape = AnswerShape::Evidence;
    std::size_t model = 0;
    std::string refusal;
    if (!the_model_a_call_names(edit, view, param_named(params, "model"), param_text(params, "model"), &model,
                                &refusal)) {
        answer.refuse("evidence: refusing: " + refusal + "; nothing was read");
        answer.reading.text = the_evidence_text(TheEvidence{});
        return answer;
    }
    bind_the_assets(derived, edit);
    const TheEvidence reading = the_evidence_of(edit, derived, model);
    answer.reading.text = the_evidence_text(reading);
    const ModelAsset *asset = the_asset_of(derived, edit, model);
    if (!reading.product_ok) {
        answer.refuse("evidence: the product the motion of " + the_model_cell(edit, asset, model) +
                      " encodes to right now cannot be produced (" + reading.problem + "); nothing was done");
        return answer;
    }
    answer.log.assign(
        1,
        log_line(LogLevel::Ok,
                 "evidence: " + the_model_cell(edit, asset, model) + " encodes to " +
                     std::to_string(reading.product_bytes) + " bytes, sha256=" + reading.product_sha256 + " (" +
                     std::to_string(reading.bones) + " bones, " + std::to_string(reading.bone_keys) + " bone key(s), " +
                     std::to_string(reading.morph_keys) + " morph key(s), " + std::to_string(reading.camera_keys) +
                     " camera key(s); a model's product carries no camera track, and one version of"
                     " that motion is encoded once"));
    return answer;
}

//   The face is read off the implementation, never written in a declaration: these lines are what proves it.
static_assert(writes_of_the_implementation<decltype(&state_of_the_session)>.empty());
static_assert(writes_of_the_implementation<decltype(&status_of_the_verdict)>.empty());
static_assert(writes_of_the_implementation<decltype(&the_phase_ledger)>.empty());
static_assert(writes_of_the_implementation<decltype(&the_picture)>.empty());
static_assert(writes_of_the_implementation<decltype(&the_product_of_one_model)>.empty());

Operator a_state_reading(const char *name, OperatorVisibility visibility,
                         AnswerNothing (*run)(const Params &, const EditData &, const session::View &,
                                              const session::EditStack &, DerivedStore &)) {
    Operator op{name, visibility};
    op.set_the_implementation(run);
    return op;
}

}

void register_the_state_family() {
    Operator state = a_state_reading("state", OperatorVisibility::Visible, state_of_the_session);
    state.summary = "the live state of this session, read now (not a cached copy of a previous call)";
    add_operator(state);

    Operator status = a_state_reading("status", OperatorVisibility::Internal, status_of_the_verdict);
    status.summary = "the last verdict this session carries, read now: its status word and the sentence that goes with"
                     " it";
    add_operator(status);

    Operator phases = a_state_reading("phases", OperatorVisibility::Internal, the_phase_ledger);
    phases.summary = "how long each phase of this session's work has taken so far, read off the one ledger every host"
                     " keeps: a call count and a total in milliseconds per phase";
    add_operator(phases);

    Operator appearance = a_state_reading("appearance", OperatorVisibility::Visible, the_picture);
    appearance.summary = "the picture in hand: the batch of bytes the last assembly handed over, with the frame it was"
                         " assembled for and whether it is the version this session is at. This reading assembles"
                         " nothing";
    add_operator(appearance);

    Operator evidence = a_state_reading("evidence", OperatorVisibility::Visible, the_product_of_one_model);
    evidence.summary = "the product the motion of the model this call names encodes to right now: which model it is,"
                       " its byte count, the sha256 of those bytes, and how many bone / morph / camera keys are in"
                       " them. One version of that motion is encoded once";
    evidence.params = {OperatorParam{"model", false,
                                     "which model this call is about, by the identity the readings"
                                     " report (#3); left out means the model the selection stands"
                                     " on",
                                     "", ParamType::Text, false}};
    add_operator(evidence);
}

}
}
