#include "operators/state_family.h"

#include "core/log_line.h"
#include "cpu_render/renderer_registry.h"
#include "eval/vmd_draft.h"
#include "io/vmd_file.h"
#include "operators/derived_store.h"
#include "operators/operator.h"
#include "operators/registry.h"
#include "operators/answer.h"
#include "operators/reading_text.h"
#include "operators/values.h"
#include "report/digest.h"
#include "operators/frame_cells.h"
#include "session/phase_ledger.h"
#include "session/session_state.h"

#include <cstdint>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

namespace {

//   The state's stamp is the three values' own identities and the history's cells, and nothing else: a snapshot
//   answers while the value, the view and the history stand where they stood.
StateStamp the_state_stamp(const EditData &edit, const session::View &view, const session::EditStack &history) {
    StateStamp stamp;
    stamp.edit_version = edit.identity();
    stamp.view = view.identity();
    stamp.undo_depth = history.depth();
    stamp.undo_cursor = history.cursor();
    stamp.history_cell = history.history_cell_identity();
    return stamp;
}

//   The state: every cell is read off the value, the view, the history or the store, and the snapshot answers a later
//   question only while all of them stand where they stood.
values::AppState the_state_this_value_carries(const EditData &edit, const session::View &view,
                                              const session::EditStack &history) {
    DerivedStore &derived = the_derived_store();
    const StateStamp now = the_state_stamp(edit, view, history);
    if (!derived.the_state_still_answers(now)) {
        bind_the_assets(edit);
        values::AppState state;
        {
            values::PhaseTimer timer(values::Phase::State);
            const session::CurrentModel standing = the_current_model(edit, view);
            const ModelAsset *asset = standing.present ? the_asset_of(edit, standing.index) : nullptr;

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

            state.instances = edit.models();
            state.from_project = !edit.project().format().empty();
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
            state.end_frame = static_cast<int>(the_end_of_the_timeline(edit));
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
            const PhysicsProfile &profile = the_resolved_profile(edit);
            state.profile_origin = options.profile == "none" ? std::string("null-stepper") : profile.origin_name();
            state.step_seconds = profile.step_seconds(options.substeps);
            state.gravity = edit.project().gravity();
            state.physics = options.physics;
        }
        derived.hold_the_state(now, std::move(state));
    }
    values::AppState state = derived.the_held_state();
    //   The two cells of the frame this session stands on belong to the frame notebook and not to this value: they are
    //   read here on every call, so the snapshot answers only what the three values decide.
    if (state.frame >= 0) {
        if (const values::TimelineFrameState *record =
                derived.the_frame_recorded_at(static_cast<FrameIndex>(state.frame), edit.identity())) {
            state.physics_advanced = record->physics_advanced;
            state.pose_sha256 = record->pose_sha256;
        }
    }
    return state;
}

EvidenceReading the_evidence_of(const EditData &edit, std::size_t model) {
    DerivedStore &derived = the_derived_store();
    const Identity key = edit.identity();
    EvidenceReading reading;
    reading.model = model;
    reading.model_identity = the_model_identity_cell(edit, model);
    const ModelAsset *asset = the_asset_of(edit, model);
    reading.bones = asset != nullptr ? asset->skeleton.bones.size() : 0;
    const EditProductEvidence *held = derived.the_product_evidence_for(model, key);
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
    values::PhaseTimer timer(values::Phase::MotionEncode);
    EditProductEvidence product;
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

//   The version this session's picture is at, computed here and not read off any batch: the value, the view's picture
//   key, and what the notebook says the pose of that frame was. Which batch the widget holds, and whether that batch is
//   this version, is the interface layer's own comparison.
AppearanceReading the_appearance_version(const EditData &edit, const session::View &view) {
    const DerivedStore &derived = the_derived_store();
    AppearanceReading reading;
    const int displayed = the_display_frame(edit, view);
    reading.frame = displayed >= 0 ? displayed : static_cast<int>(edit.start_frame());
    reading.edit_identity = edit.identity().hex();
    reading.view_key = view.picture_key().hex();
    if (const values::TimelineFrameState *record =
            derived.the_frame_recorded_at(static_cast<FrameIndex>(reading.frame), edit.identity())) {
        reading.pose_sha256 = record->pose_sha256;
        reading.physics_advanced = record->physics_advanced;
    }
    return reading;
}

//   The state: the cells the three values decide, plus the three cells of this layer's own state (the save point, the
//   project path, and whether the value moved since that save point). The state cells are read here and not kept in
//   the snapshot, so the snapshot answers only what the three values decide.
Answer state_of_the_session(const Params &, const EditData &edit, const session::View &view,
                            const session::EditStack &history, State &state) {
    StateReading reading;
    reading.value = the_state_this_value_carries(edit, view, history);
    reading.save_point = state.save_point.identity;
    reading.value.project_path = state.project_path;
    reading.value.dirty = edit.identity() != state.save_point.identity;
    Answer answer;
    answer.reading.shape = AnswerShape::State;
    answer.reading.text = the_state_text(reading);
    answer.log.assign(1, log_line(LogLevel::Ok, std::string("state: the live state of this session, read now (") +
                                                    (reading.value.dirty ? "the value moved since the last save"
                                                                         : "the value stands at the last save") +
                                                    "); this is a reading: it wrote nothing"));
    return answer;
}

Answer the_phase_ledger(const Params &params, const EditData &, const session::View &, const session::EditStack &) {
    const values::PhaseTotals totals = values::phase_totals();
    long long calls = 0;
    for (int phase = 0; phase < values::kPhaseCount; phase++)
        calls += totals.phase[phase].calls;
    Answer answer;
    answer.reading.shape = AnswerShape::Text;
    int samples = 0;
    const std::string bad = param_integer(params, "phases", "samples", &samples);
    if (!bad.empty() || samples < 0) {
        answer.refuse(bad.empty() ? "phases: refusing: 'samples' is how many of each phase's latest durations to"
                                    " answer and cannot be below zero; nothing was read"
                                  : bad + "; nothing was read");
        answer.reading.text = answer.refusal;
        return answer;
    }
    answer.reading.text = values::phase_totals_json(samples);
    answer.log.assign(
        1, log_line(LogLevel::Ok, std::string("phases: ") + std::to_string(values::kPhaseCount) + " phase(s), " +
                                      std::to_string(calls) +
                                      " call(s) so far, each with a call count and a total in milliseconds" +
                                      (samples > 0 ? ", plus the latest durations of each phase in microseconds" : "") +
                                      "; this is a reading: it wrote nothing"));
    return answer;
}

Answer the_picture(const Params &, const EditData &edit, const session::View &view, const session::EditStack &) {
    const AppearanceReading reading = the_appearance_version(edit, view);
    Answer answer;
    answer.reading.shape = AnswerShape::Appearance;
    answer.reading.text = the_appearance_text(reading);
    answer.log.assign(
        1, log_line(LogLevel::Ok,
                    "appearance: the version this session's picture is at, computed now (this reading assembles"
                    " nothing and holds no batch): frame " +
                        std::to_string(reading.frame) + ", edit_identity " + reading.edit_identity + ", view_key " +
                        reading.view_key + ", pose_sha256 " +
                        (reading.pose_sha256.empty() ? std::string("-") : reading.pose_sha256) + ", physics " +
                        (reading.physics_advanced ? "advanced" : "not advanced") +
                        "; which batch the widget holds and whether it is this version is the interface layer's own"
                        " reading"));
    return answer;
}

Answer the_product_of_one_model(const Params &params, const EditData &edit, const session::View &view,
                                const session::EditStack &) {
    Answer answer;
    answer.reading.shape = AnswerShape::Evidence;
    std::size_t model = 0;
    std::string refusal;
    if (!the_model_a_call_names(edit, view, param_named(params, "model"), param_text(params, "model"), &model,
                                &refusal)) {
        answer.refuse("evidence: refusing: " + refusal + "; nothing was read");
        answer.reading.text = the_evidence_text(EvidenceReading{});
        return answer;
    }
    bind_the_assets(edit);
    const EvidenceReading reading = the_evidence_of(edit, model);
    answer.reading.text = the_evidence_text(reading);
    const ModelAsset *asset = the_asset_of(edit, model);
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

//   The renderer this run draws its frames with: the cell belongs to the front end, so the answer carries the name
//   and this layer keeps none. What is checked here is the fact only the renderer table can answer - whether this build
//   can bring that name up right now.
Answer the_render_device_this_run_asks_for(const Params &params, const EditData &, const session::View &,
                                           const session::EditStack &) {
    RenderDeviceChoice reading;
    reading.device = param_text(params, "device");
    Answer answer;
    answer.reading.shape = AnswerShape::RenderDevice;
    answer.reading.text = the_render_device_text(reading);
    const std::string why = cpu_render::RendererRegistry::instance().why_not_available(reading.device);
    if (!why.empty()) {
        answer.refuse("set_render_device: refusing: choosing '" + reading.device + "' would not be honoured - " + why +
                      " - nothing was done, and this layer holds no cell for the device to keep");
        return answer;
    }
    answer.log.assign(
        1, log_line(LogLevel::Ok, "set_render_device: this run asks for '" + reading.device +
                                      "'; the front end keeps the cell and this layer holds none - it is not an edit"
                                      " (no undo entry, no dirty bit) and it does not travel with the project"));
    return answer;
}

//   The face and the purity are read off the implementations, never written in a declaration: these lines are what
//   proves it.
static_assert(writes_of_the_implementation<decltype(&state_of_the_session)>.empty());
static_assert(writes_of_the_implementation<decltype(&the_phase_ledger)>.empty());
static_assert(writes_of_the_implementation<decltype(&the_picture)>.empty());
static_assert(writes_of_the_implementation<decltype(&the_product_of_one_model)>.empty());
static_assert(writes_of_the_implementation<decltype(&the_render_device_this_run_asks_for)>.empty());
//   And which form a call takes is a type fact and never a field: the appearance reading is the self-proof of the
//   pure form, the state reading (it answers the save point, the project path and the dirty bit) of the impure one.
static_assert(!touches_the_state_of_the_implementation<decltype(&the_picture)>);
static_assert(touches_the_state_of_the_implementation<decltype(&state_of_the_session)>);
//   And the render device is pure: it holds no cell of its own, so the four-parameter form is its honest signature.
static_assert(!touches_the_state_of_the_implementation<decltype(&the_render_device_this_run_asks_for)>);

template <class Implementation>
Operator a_state_reading(const char *name, OperatorVisibility visibility, Implementation run) {
    Operator op{name, visibility};
    op.set_the_implementation(run);
    return op;
}

}

void register_the_state_family() {
    Operator state = a_state_reading("state", OperatorVisibility::Visible, state_of_the_session);
    state.summary = "the live state of this session, read now: not a cached copy of a previous call";
    state.answer_data = AnswerData{
        "the cells this session's three values decide, one key per cell, plus the save point this layer's own state"
        " holds beside them",
        {{"surface", DataType::Text},
         {"has_model", DataType::Boolean},
         {"has_motion", DataType::Boolean},
         {"model_path", DataType::Text, true},
         {"motion_path", DataType::Text, true},
         {"model_name", DataType::Text, true},
         {"frame", DataType::Integer},
         {"cursor", DataType::Integer},
         {"start_frame", DataType::Integer},
         {"end_frame", DataType::Integer},
         {"undo_depth", DataType::Integer},
         {"undo_cursor", DataType::Integer},
         {"edit_identity", DataType::Text},
         {"history_cell_identity", DataType::Text},
         {"selected_bone", DataType::Integer},
         {"selected_bone_name", DataType::Text},
         {"model_index", DataType::Integer, true},
         {"model_identity", DataType::Text, true},
         {"model_reference", DataType::Text, true},
         {"instances", DataType::Integer},
         {"model_order", DataType::List, false, {}, "the identity of each model instance, in scene order"},
         {"selected_bones", DataType::List},
         {"selected_morphs", DataType::List},
         {"selected_morph", DataType::Text},
         {"selected_camera", DataType::Boolean},
         {"view_attached", DataType::Boolean},
         {"bones", DataType::Integer},
         {"from_project", DataType::Boolean},
         {"project_path", DataType::Text},
         {"profile", DataType::Text},
         {"profile_origin", DataType::Text},
         {"substeps", DataType::Integer},
         {"step_seconds", DataType::Number},
         {"gravity", DataType::List, false, {}, "three numbers: the gravity this project carries"},
         {"physics", DataType::Boolean},
         {"preview", DataType::Text},
         {"dirty", DataType::Boolean},
         {"render_device", DataType::Text},
         {"gesture_bones", DataType::List},
         {"candidate_poses", DataType::Integer},
         {"gesture_morphs", DataType::List},
         {"candidate_morphs", DataType::Integer},
         {"save_point", DataType::Text, false, {}, "the identity of the value the document on disk stands at"}}};
    add_operator(state);

    Operator phases = a_state_reading("phases", OperatorVisibility::Internal, the_phase_ledger);
    phases.summary = "how long each phase of this session's work has taken so far, read off the one ledger every host"
                     " keeps: a call count and a total in milliseconds per phase";
    phases.params = {OperatorParam{"samples", false,
                                   "how many of each phase's latest durations to answer, oldest first (the"
                                   " ledger caps them; left out answers none)",
                                   "", ParamType::Integer, false}};
    phases.answer_data = AnswerData{
        "one key per phase of this session's work, each carrying how many times it ran and how long it took",
        {
            {"edit_digest",
             DataType::Object,
             false,
             {{"calls", DataType::Integer},
              {"ms", DataType::Number},
              {"samples_us",
               DataType::List,
               true,
               {},
               "the latest durations of this phase, in microseconds, oldest first: a mean cannot answer a median"}}},
            {"motion_encode",
             DataType::Object,
             false,
             {{"calls", DataType::Integer},
              {"ms", DataType::Number},
              {"samples_us",
               DataType::List,
               true,
               {},
               "the latest durations of this phase, in microseconds, oldest first: a mean cannot answer a median"}}},
            {"viewport_assembly",
             DataType::Object,
             false,
             {{"calls", DataType::Integer},
              {"ms", DataType::Number},
              {"samples_us",
               DataType::List,
               true,
               {},
               "the latest durations of this phase, in microseconds, oldest first: a mean cannot answer a median"}}},
            {"evaluation_replay",
             DataType::Object,
             false,
             {{"calls", DataType::Integer},
              {"ms", DataType::Number},
              {"samples_us",
               DataType::List,
               true,
               {},
               "the latest durations of this phase, in microseconds, oldest first: a mean cannot answer a median"}}},
            {"state",
             DataType::Object,
             false,
             {{"calls", DataType::Integer},
              {"ms", DataType::Number},
              {"samples_us",
               DataType::List,
               true,
               {},
               "the latest durations of this phase, in microseconds, oldest first: a mean cannot answer a median"}}},
            {"row_model",
             DataType::Object,
             false,
             {{"calls", DataType::Integer},
              {"ms", DataType::Number},
              {"samples_us",
               DataType::List,
               true,
               {},
               "the latest durations of this phase, in microseconds, oldest first: a mean cannot answer a median"}}},
            {"outline_and_live_range",
             DataType::Object,
             false,
             {{"calls", DataType::Integer},
              {"ms", DataType::Number},
              {"samples_us",
               DataType::List,
               true,
               {},
               "the latest durations of this phase, in microseconds, oldest first: a mean cannot answer a median"}}},
            {"real_time_world_advance",
             DataType::Object,
             false,
             {{"calls", DataType::Integer},
              {"ms", DataType::Number},
              {"samples_us",
               DataType::List,
               true,
               {},
               "the latest durations of this phase, in microseconds, oldest first: a mean cannot answer a median"}}},
            {"viewport_beat_skipped",
             DataType::Object,
             false,
             {{"calls", DataType::Integer},
              {"ms", DataType::Number},
              {"samples_us",
               DataType::List,
               true,
               {},
               "the latest durations of this phase, in microseconds, oldest first: a mean cannot answer a median"}}},
            {"viewport_beat_hand_over",
             DataType::Object,
             false,
             {{"calls", DataType::Integer},
              {"ms", DataType::Number},
              {"samples_us",
               DataType::List,
               true,
               {},
               "the latest durations of this phase, in microseconds, oldest first: a mean cannot answer a median"}}},
            {"viewport_beat_upload",
             DataType::Object,
             false,
             {{"calls", DataType::Integer},
              {"ms", DataType::Number},
              {"samples_us",
               DataType::List,
               true,
               {},
               "the latest durations of this phase, in microseconds, oldest first: a mean cannot answer a median"}}},
            {"viewport_beat_draw",
             DataType::Object,
             false,
             {{"calls", DataType::Integer},
              {"ms", DataType::Number},
              {"samples_us",
               DataType::List,
               true,
               {},
               "the latest durations of this phase, in microseconds, oldest first: a mean cannot answer a median"}}},
        }};
    add_operator(phases);

    Operator appearance = a_state_reading("appearance", OperatorVisibility::Visible, the_picture);
    appearance.summary = "the picture in hand: the batch of bytes the last assembly handed over, with the frame it was"
                         " assembled for and whether it is the version this session is at. This reading assembles"
                         " nothing";
    appearance.answer_data = AnswerData{"the version this session's picture is at, computed now from the three values",
                                        {{"frame", DataType::Integer},
                                         {"edit_identity", DataType::Text},
                                         {"view_key", DataType::Text},
                                         {"pose_sha256", DataType::Text},
                                         {"physics_advanced", DataType::Boolean}}};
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
    evidence.answer_data = AnswerData{
        "the product the motion of one model encodes to right now, and how many keys of each kind it carries",
        {{"model", DataType::Integer},
         {"model_identity", DataType::Text},
         {"bones", DataType::Integer},
         {"product_ok", DataType::Boolean},
         {"product_bytes", DataType::Integer},
         {"product_sha256", DataType::Text},
         {"bone_keys", DataType::Integer},
         {"morph_keys", DataType::Integer},
         {"camera_keys", DataType::Integer},
         {"problem", DataType::Text}}};
    add_operator(evidence);

    Operator device =
        a_state_reading("set_render_device", OperatorVisibility::Visible, the_render_device_this_run_asks_for);
    device.summary = "choose the renderer this run draws its frames with: set_render_device(device). It is not an edit"
                     " (no undo-stack entry, no dirty flag) and it does not travel with the project file; the device"
                     " itself is the front end's cell, so this call answers which one is asked for";
    device.params = {OperatorParam{"device", true,
                                   "the renderer this run draws its frames with, one of the values cell (cpu or gpu);"
                                   " a name this build of the program does not carry, or cannot bring up right now,"
                                   " is refused by name",
                                   session::render_device_names_text(","), ParamType::Text, false}};
    device.answer_data =
        AnswerData{"the renderer this run is asked to draw its frames with", {{"device", DataType::Text}}};
    add_operator(device);
}

}
}
