#include "operators/state_family.h"

#include "cpu_render/renderer_registry.h"
#include "eval/vmd_draft.h"
#include "io/vmd_file.h"
#include "operators/answer.h"
#include "operators/derived_store.h"
#include "operators/frame_cells.h"
#include "operators/operator.h"
#include "operators/registry.h"
#include "operators/values.h"
#include "report/digest.h"
#include "session/app_state.h"
#include "session/phase_ledger.h"
#include "session/session_state.h"

#include <cstdint>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

namespace {

//   The state's stamp is the three values' own identities and the history's cells, and nothing else: a snapshot
//   answers while the value, the view and the history stand where they stood.
StateStamp state_stamp(const EditData &edit, const session::View &view, const session::EditStack &history) {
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
values::AppState state_this_value_carries(const EditData &edit, const session::View &view,
                                          const session::EditStack &history) {
    DerivedStore &derived = derived_store();
    const StateStamp now = state_stamp(edit, view, history);
    if (!derived.state_still_answers(now)) {
        bind_assets(edit);
        values::AppState state;
        {
            values::PhaseTimer timer(values::Phase::State);
            const session::CurrentModel standing = current_model(edit, view);
            const ModelAsset *asset = standing.present ? asset_of(edit, standing.index) : nullptr;

            state.selected_bone = view.selection().main_bone();
            state.selected_bone_name = main_bone_name(view, asset);
            state.selected_bones = selected_bone_names(view, asset);
            view.selection().bones.for_each(
                [&](const BoneIndex bone) { state.selected_bone_indices.push_back(static_cast<int>(bone)); });
            const std::vector<int> morph_indices = selected_morph_indices(view, asset);
            state.selected_morph_indices = morph_indices;
            state.selected_morphs = morph_names_of(morph_indices, asset);
            state.selected_morph = state.selected_morphs.empty() ? std::string() : state.selected_morphs.back();
            state.selected_controller = view.selection().controller;
            state.selected_camera = view.selection().on_scene_camera;
            state.view_attached = view.attached();
            state.preview = view.preview();
            state.current_model = standing;

            state.instances = edit.models();
            state.models = model_rows(edit);
            state.has_model = standing.present;
            if (standing.present) {
                const ModelValue *held_model = edit.model_at(standing.index);
                state.has_motion = !held_model->motion().empty();
                state.model_path = held_model->record().source_path();
                state.model_name = asset != nullptr ? asset->name : std::string();
                state.model_identity = model_identity_cell(edit, standing.index);
                state.model_reference = model_reference(edit, standing.index);
                state.bones = asset != nullptr ? asset->skeleton.bones.size() : 0;
            }

            const ProjectSessionOptions &options = edit.project().session();
            state.start_frame = static_cast<int>(edit.start_frame());
            state.max_key_frame = static_cast<int>(max_key_frame(edit));
            state.frame = display_frame(edit, view);

            state.gesture_bones = candidate_bone_names(view, asset);
            state.candidate_poses = static_cast<int>(state.gesture_bones.size());
            state.gesture_morphs = candidate_morph_names(view);
            state.candidate_morphs = static_cast<int>(state.gesture_morphs.size());
            state.undo_depth = history.depth();
            state.undo_cursor = history.cursor();
            state.edit_identity = edit.identity().hex();
            state.history_cell_identity = history.history_cell_identity().hex();

            state.profile = options.profile;
            state.substeps = options.substeps;
            const PhysicsProfile &profile = resolved_profile(edit);
            state.profile_origin = options.profile == "none" ? std::string("null-stepper") : profile.origin_name();
            state.step_seconds = profile.step_seconds(options.substeps);
            const ResolvedPreroll preroll = resolved_preroll(edit);
            state.preroll_seed = preroll_seed_name(preroll.settings.seed);
            state.preroll_blend_steps = preroll.settings.blend_steps_in_effect();
            state.preroll_hold_steps = preroll.settings.hold_steps;
            state.preroll_curve = preroll.settings.curve;
            state.preroll_source = preroll_source_name(preroll.source);
            state.gravity = edit.project().gravity();
            state.physics = options.physics;
        }
        derived.hold_state(now, std::move(state));
    }
    values::AppState state = derived.held_state();
    //   The two cells of the frame this session stands on belong to the frame notebook and not to this value: they are
    //   read here on every call, so the snapshot answers only what the three values decide.
    if (state.frame >= 0) {
        if (const values::TimelineFrameState *record =
                derived.frame_recorded_at(static_cast<FrameIndex>(state.frame), edit.identity())) {
            state.physics_advanced = record->physics_advanced;
            state.pose_sha256 = record->pose_sha256;
        }
    }
    return state;
}

//   The state's cells beside the save point this layer's own state carries: the value at which the document on disk
//   stands, and what makes the answer dirty or not.
struct StateCells {
    values::AppState value;
    Identity save_point;
};

//   The value as the cells the session layer names: which of them are written, under what name and in what order is
//   that layer's business, so this is only the filling.
session::SessionStateCells session_cells_of(const values::AppState &value) {
    session::SessionStateCells cells;
    cells.has_model = value.has_model;
    cells.has_motion = value.has_motion;
    cells.model_path = value.model_path;
    cells.model_name = value.model_name;
    cells.frame = value.frame;
    cells.start_frame = value.start_frame;
    cells.max_key_frame = value.max_key_frame;
    cells.undo_depth = static_cast<long long>(value.undo_depth);
    cells.undo_cursor = static_cast<long long>(value.undo_cursor);
    cells.edit_identity = value.edit_identity;
    cells.history_cell_identity = value.history_cell_identity;
    cells.selected_bone = value.selected_bone;
    cells.selected_bone_name = value.selected_bone_name;
    cells.current_model = value.current_model;
    cells.model_identity = value.model_identity;
    cells.model_reference = value.model_reference;
    cells.instances = static_cast<long long>(value.instances);
    cells.models = value.models;
    cells.selected_bones = value.selected_bones;
    cells.selected_morphs = value.selected_morphs;
    cells.selected_morph = value.selected_morph;
    cells.selected_camera = value.selected_camera;
    cells.view_attached = value.view_attached;
    cells.bones = static_cast<long long>(value.bones);
    cells.project_path = value.project_path;
    cells.profile = value.profile;
    cells.profile_origin = value.profile_origin;
    cells.preroll_seed = value.preroll_seed;
    cells.preroll_blend_steps = value.preroll_blend_steps;
    cells.preroll_hold_steps = value.preroll_hold_steps;
    cells.preroll_curve = value.preroll_curve;
    cells.preroll_source = value.preroll_source;
    cells.substeps = value.substeps;
    cells.step_seconds = value.step_seconds;
    cells.gravity = value.gravity;
    cells.physics = value.physics;
    cells.preview = value.preview;
    cells.dirty = value.dirty;
    cells.render_device = value.render_device;
    cells.gesture_bones = value.gesture_bones;
    cells.candidate_poses = value.candidate_poses;
    cells.gesture_morphs = value.gesture_morphs;
    cells.candidate_morphs = value.candidate_morphs;
    return cells;
}

//   The cells of a state, written by the layer that knows them, and the save point this layer's own state carries
//   beside them. The surface names the caller and not this session, so it is empty here.
void write_state_data(OperatorData &data, const StateCells &state) {
    if (data.writing()) {
        const session::SessionStateCells cells = session_cells_of(state.value);
        session::session_state_cells_into(session::SessionState{std::string_view(), cells}, *data.sink);
    }
    data.key("save_point").text(state.save_point.hex());
}

//   One phase's cell: how many times it ran and how long it took in milliseconds.
void write_phases_data(OperatorData &data, const values::PhaseTotals &totals, int samples) {
    for (int phase = 0; phase < values::kPhaseCount; phase++) {
        data.key(values::phase_name(static_cast<values::Phase>(phase)));
        data.begin_object();
        data.key("calls").integer(totals.phase[phase].calls);
        data.key("ms").number(totals.phase[phase].ms);
        if (samples > 0) {
            data.key("samples_us").begin_array();
            for (const double us : values::phase_recent_us(static_cast<values::Phase>(phase), samples))
                data.number(us);
            data.end_array();
        }
        data.end_object();
    }
}

//   The version this session's picture is at, computed here and not read off any batch: the value, the view's picture
//   key, and what the notebook says the pose of that frame was. Which batch the widget holds, and whether that batch is
//   this version, is the interface layer's own comparison.
struct AppearanceCells {
    int frame = -1;
    std::string edit_identity;
    std::string view_key;
    std::string pose_sha256;
    bool physics_advanced = false;
};

void write_appearance_data(OperatorData &data, const AppearanceCells &cells) {
    data.key("frame").integer(cells.frame);
    data.key("edit_identity").text(cells.edit_identity);
    data.key("view_key").text(cells.view_key);
    data.key("pose_sha256").text(cells.pose_sha256);
    data.key("physics_advanced").truth(cells.physics_advanced);
}

AppearanceCells appearance_version(const EditData &edit, const session::View &view) {
    const DerivedStore &derived = derived_store();
    AppearanceCells cells;
    const int displayed = display_frame(edit, view);
    cells.frame = displayed >= 0 ? displayed : static_cast<int>(edit.start_frame());
    cells.edit_identity = edit.identity().hex();
    cells.view_key = view.picture_key().hex();
    if (const values::TimelineFrameState *record =
            derived.frame_recorded_at(static_cast<FrameIndex>(cells.frame), edit.identity())) {
        cells.pose_sha256 = record->pose_sha256;
        cells.physics_advanced = record->physics_advanced;
    }
    return cells;
}

//   The product one model's motion encodes to right now, named by this request.
struct EvidenceCells {
    std::size_t model = 0;
    std::string model_identity;
    std::size_t bones = 0;
    bool product_ok = false;
    std::size_t product_bytes = 0;
    std::string product_sha256;
    std::size_t bone_keys = 0;
    std::size_t morph_keys = 0;
    std::size_t camera_keys = 0;
    std::string problem;
};

void write_evidence_data(OperatorData &data, const EvidenceCells &cells) {
    data.key("model").integer(static_cast<long long>(cells.model));
    data.key("model_identity").text(cells.model_identity);
    data.key("bones").integer(static_cast<long long>(cells.bones));
    data.key("product_ok").truth(cells.product_ok);
    data.key("product_bytes").integer(static_cast<long long>(cells.product_bytes));
    data.key("product_sha256").text(cells.product_sha256);
    data.key("bone_keys").integer(static_cast<long long>(cells.bone_keys));
    data.key("morph_keys").integer(static_cast<long long>(cells.morph_keys));
    data.key("camera_keys").integer(static_cast<long long>(cells.camera_keys));
    data.key("problem").text(cells.problem);
}

EvidenceCells evidence_of(const EditData &edit, std::size_t model) {
    DerivedStore &derived = derived_store();
    const Identity key = edit.identity();
    EvidenceCells cells;
    cells.model = model;
    cells.model_identity = model_identity_cell(edit, model);
    const ModelAsset *asset = asset_of(edit, model);
    cells.bones = asset != nullptr ? asset->skeleton.bones.size() : 0;
    const EditProductEvidence *held = derived.product_evidence_for(model, key);
    if (held != nullptr) {
        cells.product_ok = held->ok;
        cells.product_bytes = held->bytes;
        cells.product_sha256 = held->sha256;
        cells.bone_keys = held->bone_keys;
        cells.morph_keys = held->morph_keys;
        cells.camera_keys = held->camera_keys;
        cells.problem = held->problem;
        return cells;
    }
    values::PhaseTimer timer(values::Phase::MotionEncode);
    EditProductEvidence product;
    const MotionValue *motion = edit.motion_of(model);
    if (motion == nullptr || asset == nullptr) {
        product.problem = TextBuilder()
                              .literal("this session holds ")
                              .integer(static_cast<long long>(edit.models()))
                              .literal(" model(s) and the one whose product was asked for is not one of them")
                              .take();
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
    derived.note_product_evidence(model, key, product);
    cells.product_ok = product.ok;
    cells.product_bytes = product.bytes;
    cells.product_sha256 = product.sha256;
    cells.bone_keys = product.bone_keys;
    cells.morph_keys = product.morph_keys;
    cells.camera_keys = product.camera_keys;
    cells.problem = product.problem;
    return cells;
}

//   The state: the cells the three values decide, plus the three cells of this layer's own state (the save point, the
//   project path, and whether the value moved since that save point). The state cells are read here and not kept in
//   the snapshot, so the snapshot answers only what the three values decide.
Answer state_of_session(const Params &, OperatorData data, const EditData &edit, const session::View &view,
                        const session::EditStack &history, State &state) {
    StateCells cells;
    cells.value = state_this_value_carries(edit, view, history);
    cells.save_point = state.save_point.identity;
    cells.value.project_path = state.project_path;
    cells.value.dirty = edit.identity() != state.save_point.identity;
    write_state_data(data, cells);
    Answer answer;
    return answer;
}

Answer phase_ledger(const Params &params, OperatorData data, const EditData &, const session::View &,
                    const session::EditStack &) {
    Answer answer;
    const long long samples = param_integer(params, "samples");
    if (samples < 0) {
        answer.refuse(
            TextBuilder().literal("phases: refusing: 'samples' is how many of each phase's latest durations to answer"
                                  " and cannot be below zero; nothing was read"));
        return answer;
    }
    write_phases_data(data, values::phase_totals(), static_cast<int>(samples));
    return answer;
}

Answer picture(const Params &, OperatorData data, const EditData &edit, const session::View &view,
               const session::EditStack &) {
    write_appearance_data(data, appearance_version(edit, view));
    Answer answer;
    return answer;
}

Answer product_of_one_model(const Params &params, OperatorData data, const EditData &edit, const session::View &view,
                            const session::EditStack &) {
    Answer answer;
    std::size_t model = 0;
    std::string refusal;
    if (!model_a_call_names(edit, view, param_named(params, "model"), param_text(params, "model"), &model, &refusal)) {
        answer.refuse(TextBuilder().literal("evidence: refusing: ").literal(refusal).literal("; nothing was read"));
        return answer;
    }
    bind_assets(edit);
    const EvidenceCells cells = evidence_of(edit, model);
    write_evidence_data(data, cells);
    const ModelAsset *asset = asset_of(edit, model);
    if (!cells.product_ok) {
        answer.refuse(TextBuilder()
                          .literal("evidence: the product the motion of ")
                          .literal(model_cell(edit, asset, model))
                          .literal(" encodes to right now cannot be produced (")
                          .literal(cells.problem)
                          .literal("); nothing was done"));
        return answer;
    }
    return answer;
}

//   The renderer this run draws its frames with: the cell belongs to the front end, so the answer carries the name
//   and this layer keeps none. What is checked here is the fact only the renderer table can answer - whether this build
//   can bring that name up right now.
Answer render_device_this_run_asks_for(const Params &params, OperatorData data, const EditData &, const session::View &,
                                       const session::EditStack &) {
    const std::string device{param_text(params, "device")};
    const std::string why = cpu_render::RendererRegistry::instance().why_not_available(device);
    Answer answer;
    if (!why.empty()) {
        answer.refuse(TextBuilder()
                          .literal("set_render_device: refusing: choosing '")
                          .literal(device)
                          .literal("' would not be honoured - ")
                          .literal(why)
                          .literal(" - nothing was done, and this layer holds no cell for the device to keep"));
        return answer;
    }
    data.key("device").text(device);
    return answer;
}

//   The face and the purity are read off the implementations, never written in a declaration: these lines are what
//   proves it.
static_assert(writes_of_implementation<decltype(&state_of_session)>.empty());
static_assert(writes_of_implementation<decltype(&phase_ledger)>.empty());
static_assert(writes_of_implementation<decltype(&picture)>.empty());
static_assert(writes_of_implementation<decltype(&product_of_one_model)>.empty());
static_assert(writes_of_implementation<decltype(&render_device_this_run_asks_for)>.empty());
//   And which form a call takes is a type fact and never a field: the appearance reading is the self-proof of the
//   pure form, the state reading (it answers the save point, the project path and the dirty bit) of the impure one.
static_assert(!touches_state_of_implementation<decltype(&picture)>);
static_assert(touches_state_of_implementation<decltype(&state_of_session)>);
//   And the render device is pure: it holds no cell of its own, so the four-parameter form is its honest signature.
static_assert(!touches_state_of_implementation<decltype(&render_device_this_run_asks_for)>);

template <class Implementation>
Operator a_state_reading(const char *name, OperatorVisibility visibility, Implementation run) {
    Operator op{name, visibility};
    op.set_implementation(run);
    return op;
}

}

void register_state_family() {
    Operator state = a_state_reading("state", OperatorVisibility::Visible, state_of_session);
    state.summary = "the live state of this session, read now: not a cached copy of a previous call. Its data carries"
                    " the cells this session's three values decide, one key per cell, plus the save point this layer's"
                    " own state holds beside them";
    state.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        StateCells named;
        named.value.current_model.present = true;
        named.value.models.push_back(session::ModelRow{});
        write_state_data(data, named);
        write_state_data(data, StateCells{});
    };
    add_operator(state);

    Operator phases = a_state_reading("phases", OperatorVisibility::Internal, phase_ledger);
    phases.summary = "how long each phase of this session's work has taken so far, read off the one ledger every host"
                     " keeps: one object per phase with calls and ms, plus samples_us - the last durations it was asked"
                     " for through (--samples), oldest first, which is what a median or a p95 is read from";
    phases.params = {OperatorParam{"samples", false,
                                   "how many of each phase's latest durations to answer, oldest first (the"
                                   " ledger caps them; left out answers none)",
                                   "", ParamType::Integer, false}};
    phases.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_phases_data(data, values::PhaseTotals{}, 0);
        write_phases_data(data, values::PhaseTotals{}, 1);
    };
    add_operator(phases);

    Operator appearance = a_state_reading("appearance", OperatorVisibility::Internal, picture);
    appearance.summary = "the picture in hand: the batch of bytes the last assembly handed over, with the frame it was"
                         " assembled for and whether it is the version this session is at. This reading assembles"
                         " nothing";
    appearance.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_appearance_data(data, AppearanceCells{});
    };
    add_operator(appearance);

    Operator evidence = a_state_reading("evidence", OperatorVisibility::Visible, product_of_one_model);
    evidence.summary = "the product the motion of the model this call names encodes to right now: which model it is,"
                       " its byte count, the sha256 of those bytes, and how many bone / morph / camera keys are in"
                       " them. One version of that motion is encoded once";
    evidence.params = {OperatorParam{"model", false,
                                     "which model this call is about, by the identity the readings"
                                     " report (#3); left out means the model the selection stands"
                                     " on",
                                     "", ParamType::Text, false}};
    evidence.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_evidence_data(data, EvidenceCells{});
    };
    add_operator(evidence);

    Operator device =
        a_state_reading("set_render_device", OperatorVisibility::Visible, render_device_this_run_asks_for);
    device.summary = "choose the renderer this run draws its frames with: set_render_device(device). It is not an edit"
                     " (no dirty flag) and it does not travel with the project file; the device"
                     " itself is the front end's cell, so this call answers which one is asked for";
    device.params = {OperatorParam{
        "device", true,
        TextBuilder()
            .literal("the renderer this run draws its frames with, one of ")
            .literal(session::render_device_names_text(", "))
            .literal("; a name this build of the program does not carry, or cannot bring up right now, is refused by"
                     " name")
            .take(),
        session::render_device_names_text(","), ParamType::Text, false}};
    device.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        data.key("device").text(std::string());
    };
    add_operator(device);
}

}
}
