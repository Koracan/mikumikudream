#include "eval/vmd_draft.h"
#include "io/vmd_file.h"
#include "operators/answer.h"
#include "operators/derived_store.h"
#include "operators/door_internal.h"
#include "operators/frame_cells.h"
#include "operators/operator.h"
#include "operators/values.h"
#include "report/digest.h"
#include "session/app_state.h"
#include "session/phase_ledger.h"
#include "session/session_state.h"

#include <cstddef>
#include <cstdint>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

void StateReport::write(OperatorData data) const {
    data.key("project_path").text(cells.project_path);
    data.key("dirty").truth(cells.dirty);
    data.key("frame").integer(cells.frame);
    data.key("has_model").truth(cells.has_model);
    const OperatorData model = data.when(cells.current_model.present);
    model.key("model_index").integer(static_cast<long long>(cells.current_model.index));
    model.key("model_identity").text(cells.model_identity);
    model.key("model_name").text(cells.model_name);
    model.key("model_path").text(cells.model_path);
    model.key("bones").integer(cells.bones);
    model.key("has_motion").truth(cells.has_motion);
    data.key("models").begin_array();
    for (const session::ModelRow &row : data.each(cells.models)) {
        data.begin_object();
        data.key("position").integer(row.position);
        data.key("identity").text(row.identity);
        data.key("name").text(row.name);
        data.key("master_bone").text(row.master_bone);
        data.end_object();
    }
    data.end_array();
    data.key("preview").text(cells.preview);
}

namespace {

//   The state's stamp is the three values' own identities and the checkpoint of the history, and nothing else: a
//   snapshot answers while the value, the view and the history stand where they stood.
StateStamp state_stamp(const EditData &edit, const session::View &view, const session::EditStack &history) {
    StateStamp stamp;
    stamp.edit_version = edit.identity();
    stamp.view = view.identity();
    stamp.undo_depth = history.depth();
    stamp.undo_cursor = history.cursor();
    stamp.history_checkpoint = history.history_checkpoint_identity();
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
            state.render_device = view.render_device();
            state.current_model = standing;

            state.instances = edit.models();
            state.models = model_rows(edit);
            state.has_model = standing.present;
            if (standing.present) {
                const Model *held_model = edit.model_at(standing.index);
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
            state.history_checkpoint_identity = history.history_checkpoint_identity().hex();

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
    cells.history_checkpoint_identity = value.history_checkpoint_identity;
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

//   One phase's cell: how many times it ran and how long it took in milliseconds.
void write_phases_data(OperatorData &data, const values::PhaseTotals &totals, int samples) {
    for (int phase = 0; phase < values::kPhaseCount; phase++) {
        data.key(values::phase_name(static_cast<values::Phase>(phase)));
        data.begin_object();
        data.key("calls").integer(totals.phase[phase].calls);
        data.key("ms").number(totals.phase[phase].ms);
        const OperatorData recent = data.when(samples > 0);
        recent.key("samples_us").begin_array();
        for (const double us : values::phase_recent_us(static_cast<values::Phase>(phase), samples))
            recent.number(us);
        recent.end_array();
        data.end_object();
    }
}

void declare_phases_data(io::DataSink &sink) {
    OperatorData data(sink);
    write_phases_data(data, values::PhaseTotals{}, 0);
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

void declare_appearance_data(io::DataSink &sink) {
    OperatorData data(sink);
    write_appearance_data(data, AppearanceCells{});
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
    bool product_ok = false;
    std::size_t product_bytes = 0;
    std::string product_sha256;
    std::size_t bone_keys = 0;
    std::size_t morph_keys = 0;
    std::size_t camera_keys = 0;
    std::string problem;
};

void write_evidence_data(OperatorData &data, const EvidenceCells &cells) {
    data.key("bytes").integer(static_cast<long long>(cells.product_bytes));
    data.key("sha256").text(cells.product_sha256);
    data.key("bone_keys").integer(static_cast<long long>(cells.bone_keys));
    data.key("morph_keys").integer(static_cast<long long>(cells.morph_keys));
    data.key("camera_keys").integer(static_cast<long long>(cells.camera_keys));
}

void declare_evidence_data(io::DataSink &sink) {
    OperatorData data(sink);
    write_evidence_data(data, EvidenceCells{});
}

EvidenceCells evidence_of(const EditData &edit, std::size_t model) {
    DerivedStore &derived = derived_store();
    const Identity key = edit.identity();
    EvidenceCells cells;
    const ModelAsset *asset = asset_of(edit, model);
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

//   The state report: the cells the three values decide, the project path, and whether the value moved since the save
//   point. The state cells are read here and not kept in the snapshot, so the snapshot answers only what the three
//   values decide.
Answer state_of_session(const op::state &, ReportTo<StateReport> output, const EditData &edit,
                        const session::View &view, const session::EditStack &history, State &state) {
    StateReport report;
    report.cells = session_cells_of(state_this_value_carries(edit, view, history));
    report.cells.project_path = state.project_path;
    report.cells.dirty = edit.identity() != state.save_point.identity;
    output(std::move(report));
    return Answer{};
}

void write_selection_data(OperatorData data, const values::AppState &value) {
    data.key("bones").begin_array();
    for (const std::string &name : data.each(value.selected_bones))
        data.text(name);
    data.end_array();
    data.key("bone").integer(value.selected_bone);
    data.key("bone_name").text(value.selected_bone_name);
    data.key("morphs").begin_array();
    for (const std::string &name : data.each(value.selected_morphs))
        data.text(name);
    data.end_array();
    data.key("morph").text(value.selected_morph);
    data.key("controller").text(value.selected_controller);
    data.key("camera").truth(value.selected_camera);
}

void declare_selection_data(io::DataSink &sink) { write_selection_data(OperatorData(sink), values::AppState{}); }

Answer selection_of_session(const op::selection &, OperatorData data, const EditData &edit, const session::View &view,
                            const session::EditStack &history) {
    write_selection_data(data, state_this_value_carries(edit, view, history));
    return Answer{};
}

void write_history_data(OperatorData data, std::size_t depth, std::size_t cursor) {
    data.key("depth").integer(static_cast<long long>(depth));
    data.key("cursor").integer(static_cast<long long>(cursor));
}

void declare_history_data(io::DataSink &sink) { write_history_data(OperatorData(sink), 0, 0); }

Answer history_of_session(const op::history &, OperatorData data, const EditData &, const session::View &,
                          const session::EditStack &history) {
    write_history_data(data, history.depth(), history.cursor());
    return Answer{};
}

void write_config_data(OperatorData data, const values::AppState &value) {
    data.key("profile").text(value.profile);
    data.key("profile_origin").text(value.profile_origin);
    data.key("preroll_seed").text(value.preroll_seed);
    data.key("preroll_blend_steps").integer(value.preroll_blend_steps);
    data.key("preroll_hold_steps").integer(value.preroll_hold_steps);
    data.key("preroll_curve").begin_array();
    data.integer(value.preroll_curve.x1);
    data.integer(value.preroll_curve.y1);
    data.integer(value.preroll_curve.x2);
    data.integer(value.preroll_curve.y2);
    data.end_array();
    data.key("preroll_source").text(value.preroll_source);
    data.key("substeps").integer(value.substeps);
    data.key("step_seconds").number(value.step_seconds);
    data.key("gravity").begin_array();
    data.number(value.gravity.x);
    data.number(value.gravity.y);
    data.number(value.gravity.z);
    data.end_array();
    data.key("physics").truth(value.physics);
    data.key("render_device").text(value.render_device);
    data.key("view_attached").truth(value.view_attached);
}

void declare_config_data(io::DataSink &sink) { write_config_data(OperatorData(sink), values::AppState{}); }

Answer config_of_session(const op::config &, OperatorData data, const EditData &edit, const session::View &view,
                         const session::EditStack &history) {
    write_config_data(data, state_this_value_carries(edit, view, history));
    return Answer{};
}

void write_candidate_pose_data(OperatorData data, const values::AppState &value) {
    data.key("bones").begin_array();
    for (const std::string &name : data.each(value.gesture_bones))
        data.text(name);
    data.end_array();
    data.key("morphs").begin_array();
    for (const std::string &name : data.each(value.gesture_morphs))
        data.text(name);
    data.end_array();
}

void declare_candidate_pose_data(io::DataSink &sink) {
    write_candidate_pose_data(OperatorData(sink), values::AppState{});
}

Answer candidate_pose_of_session(const op::candidate_pose &, OperatorData data, const EditData &edit,
                                 const session::View &view, const session::EditStack &history) {
    write_candidate_pose_data(data, state_this_value_carries(edit, view, history));
    return Answer{};
}

Answer phase_ledger(const op::_phases &params, OperatorData data, const EditData &, const session::View &,
                    const session::EditStack &) {
    Answer answer;
    const long long samples = params.samples.value_or(0);
    if (samples < 0) {
        answer.refuse(
            TextBuilder().literal("_phases: refusing: 'samples' is how many of each phase's latest durations to answer"
                                  " and cannot be below zero; nothing was read"));
        return answer;
    }
    write_phases_data(data, values::phase_totals(), static_cast<int>(samples));
    return answer;
}

Answer picture(const op::_appearance &, OperatorData data, const EditData &edit, const session::View &view,
               const session::EditStack &) {
    write_appearance_data(data, appearance_version(edit, view));
    Answer answer;
    return answer;
}

Answer product_of_one_model(const op::evidence &params, OperatorData data, const EditData &edit,
                            const session::View &view, const session::EditStack &) {
    Answer answer;
    std::size_t model = 0;
    std::string refusal;
    if (!model_a_call_names(edit, view, static_cast<bool>(params.model), params.model.value_or(std::string_view{}),
                            &model, &refusal)) {
        answer.refuse(TextBuilder().literal("evidence: refusing: ").literal(refusal).literal("; nothing was read"));
        return answer;
    }
    bind_assets(edit);
    const EvidenceCells cells = evidence_of(edit, model);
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
    write_evidence_data(data, cells);
    return answer;
}

}

MMDM_BIND(state, state_of_session, nullptr, declare_report<Report>,
          "an overview of this session: the project path, whether it is dirty, the frame it stands on, the "
          "current model and the scene's models, and the preview")

MMDM_BIND(selection, selection_of_session, nullptr, declare_selection_data,
          "the current selection: selected bone names in click order with the main bone's index and name, "
          "selected morph names in click order with the main morph, the selected controller and whether the "
          "scene camera is selected")

MMDM_BIND(history, history_of_session, nullptr, declare_history_data,
          "where the undo history stands: how many steps it holds and which one its cursor names")

MMDM_BIND(config, config_of_session, nullptr, declare_config_data,
          "the session's configuration: profile, pre-roll settings, substeps and step length, gravity, physics, "
          "render device and whether the view is attached to the scene camera")

MMDM_BIND(candidate_pose, candidate_pose_of_session, nullptr, declare_candidate_pose_data,
          "the gesture candidate pose in hand: the bones and morphs it holds")

MMDM_BIND(_phases, phase_ledger, nullptr, declare_phases_data,
          "how long each phase of this session's work has taken so far: one object per phase with its call "
          "count and milliseconds, plus the latest requested durations (samples_us), oldest first")

MMDM_BIND(_appearance, picture, nullptr, declare_appearance_data,
          "the version this session's picture is at: the frame, the edit identity, the view picture key, and "
          "the pose digest and physics flag of that frame")

MMDM_BIND(evidence, product_of_one_model, nullptr, declare_evidence_data,
          "the encoded product of the named model's motion right now: its byte count, the sha256 of those "
          "bytes, and how many bone / morph / camera keys are in them")

}
}
