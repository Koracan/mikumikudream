module;
#include "core/project_value.h"
#include "core/gesture_override.h"
#include "core/evaluation_model_sources.h"
#include "core/editor_camera.h"
#include "core/display_options.h"
#include "core/pose_set.h"
#include "operators/bind.inc"

#include "io/vmd_file.h"
#include "report/digest.h"
#include <cstddef>
#include <cstdint>
#include <string>
#include <string_view>
#include <utility>
#include <vector>
#include <algorithm>
#include <optional>
#include "io/data_sink_declaring.h"
#include "core/camera.h"
#include <array>
#include "core/physics_profile.h"
#include "io/declared_shape.h"
#include <concepts>
#include <type_traits>
#include "core/viewport_site.h"
#include <atomic>
#include <condition_variable>
#include <functional>
#include <memory>
#include <mutex>
#include <thread>
#include <span>

module mmdm.operators;

import mmdm.crossings;
import mmdm.edit;
import mmdm.eval;
import mmdm.gizmo;
import mmdm.math;
import mmdm.merkle;
import mmdm.model;
import mmdm.motion;
import mmdm.operator_base;
import mmdm.operator_values;
import mmdm.session;
import mmdm.text;
import mmdm.types;

namespace mmdm {
namespace operators {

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
const values::AppState &state_this_value_carries(const EditData &edit, const session::View &view,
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
            const std::vector<int> morph_indices = selected_morph_indices(view, asset);
            state.selected_morphs = morph_names_of(morph_indices, asset);
            state.selected_morph = state.selected_morphs.empty() ? std::string() : state.selected_morphs.back();
            state.selected_controller = view.selection().controller;
            state.selected_camera = view.selection().on_scene_camera;
            state.view_attached = view.attached();
            state.preview = view.preview();
            state.render_device = view.render_device();
            state.current_model = standing;

            state.models = model_rows(edit);
            if (standing.present) {
                const Model *held_model = edit.model_at(standing.index);
                state.has_motion = !held_model->motion().empty();
                state.model_path = held_model->record().source_path();
                state.model_name = asset != nullptr ? asset->name : std::string();
                state.model_identity = model_identity_cell(edit, standing.index);
                state.bones = asset != nullptr ? asset->skeleton.bones.size() : 0;
            }

            const ProjectSessionOptions &options = edit.project().session();
            state.frame = display_frame(edit, view);

            state.gesture_bones = candidate_bone_names(view, asset);
            state.gesture_morphs = candidate_morph_names(view);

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
    return derived.held_state();
}

void write_state_data(OperatorData data, const values::AppState &value, const std::string &project_path, bool dirty) {
    data.key("project_path").text(project_path);
    data.key("dirty").truth(dirty);
    data.key("frame").integer(value.frame);
    const OperatorData model = data.key("model").nullable(value.current_model.present).begin_object();
    model.key("index").integer(static_cast<long long>(value.current_model.index));
    model.key("identity").text(value.model_identity);
    model.key("name").text(value.model_name);
    model.key("path").text(value.model_path);
    model.key("bones").integer(static_cast<long long>(value.bones));
    model.key("has_motion").truth(value.has_motion);
    model.end_object();
    data.key("models").begin_array();
    for (const session::ModelRow &row : data.each(value.models)) {
        data.begin_object();
        data.key("position").integer(row.position);
        data.key("identity").text(row.identity);
        data.key("name").text(row.name);
        data.key("master_bone").text(row.master_bone);
        data.end_object();
    }
    data.end_array();
    data.key("preview").text(value.preview);
}

void declare_state_data(io::DataSink &sink) {
    OperatorData data(sink);
    write_state_data(data, values::AppState{}, std::string(), false);
}

void write_phases_data(OperatorData data, const values::PhaseTotals &totals, int samples) {
    const bool has_samples = samples > 0;
    for (int phase = 0; phase < values::kPhaseCount; phase++) {
        const OperatorData phase_data = data.key(values::phase_name(static_cast<values::Phase>(phase)));
        phase_data.begin_object();
        phase_data.key("calls").integer(totals.phase[phase].calls);
        phase_data.key("ms").number(totals.phase[phase].ms);
        const std::vector<double> recent =
            has_samples ? values::phase_recent_us(static_cast<values::Phase>(phase), samples) : std::vector<double>();
        const OperatorData samples_data = phase_data.key("samples_us").nullable(has_samples).begin_array();
        for (const double us : samples_data.each(recent))
            samples_data.number(us);
        samples_data.end_array();
        phase_data.end_object();
    }
}

void declare_phases_data(io::DataSink &sink) {
    OperatorData data(sink);
    write_phases_data(data, values::PhaseTotals{}, 0);
}

void write_appearance_data(OperatorData data, int frame, std::string_view edit, std::string_view view,
                           const values::TimelineFrameState *record) {
    data.key("frame").integer(frame);
    data.key("edit_identity").text(edit);
    data.key("view_key").text(view);
    data.key("pose_sha256").text(record ? std::string_view(record->pose_sha256) : std::string_view{});
    data.key("physics_advanced").truth(record && record->physics_advanced);
}

void declare_appearance_data(io::DataSink &sink) { write_appearance_data(OperatorData(sink), 0, {}, {}, nullptr); }

void write_evidence_data(OperatorData data, const EditProductEvidence &product) {
    data.key("bytes").integer(static_cast<long long>(product.bytes));
    data.key("sha256").text(product.sha256);
    data.key("bone_keys").integer(static_cast<long long>(product.bone_keys));
    data.key("morph_keys").integer(static_cast<long long>(product.morph_keys));
    data.key("camera_keys").integer(static_cast<long long>(product.camera_keys));
}

void declare_evidence_data(io::DataSink &sink) { write_evidence_data(OperatorData(sink), {}); }

const EditProductEvidence &evidence_of(const EditData &edit, std::size_t model) {
    DerivedStore &derived = derived_store();
    const Identity key = edit.identity();
    if (const auto *held = derived.product_evidence_for(model, key))
        return *held;
    const ModelAsset *asset = asset_of(edit, model);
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
    return derived.note_product_evidence(model, key, std::move(product));
}

Verdict state_of_session(const op::state &, OperatorData data, const EditData &edit, const session::View &view,
                         const session::EditStack &history, State &state) {
    const auto &value = state_this_value_carries(edit, view, history);
    write_state_data(data, value, state.project_path, edit.identity() != state.save_point.identity);
    return Verdict{};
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

Verdict selection_of_session(const op::selection &, OperatorData data, const EditData &edit, const session::View &view,
                             const session::EditStack &history) {
    write_selection_data(data, state_this_value_carries(edit, view, history));
    return Verdict{};
}

void write_history_data(OperatorData data, std::size_t depth, std::size_t cursor) {
    data.key("depth").integer(static_cast<long long>(depth));
    data.key("cursor").integer(static_cast<long long>(cursor));
}

void declare_history_data(io::DataSink &sink) { write_history_data(OperatorData(sink), 0, 0); }

Verdict history_of_session(const op::history &, OperatorData data, const EditData &, const session::View &,
                           const session::EditStack &history) {
    write_history_data(data, history.depth(), history.cursor());
    return Verdict{};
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

Verdict config_of_session(const op::config &, OperatorData data, const EditData &edit, const session::View &view,
                          const session::EditStack &history) {
    write_config_data(data, state_this_value_carries(edit, view, history));
    return Verdict{};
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

Verdict candidate_pose_of_session(const op::candidate_pose &, OperatorData data, const EditData &edit,
                                  const session::View &view, const session::EditStack &history) {
    write_candidate_pose_data(data, state_this_value_carries(edit, view, history));
    return Verdict{};
}

Verdict phase_ledger(const op::_phases &params, OperatorData data, const EditData &, const session::View &,
                     const session::EditStack &) {
    Verdict answer;
    const OperatorId op = params.operator_id;
    const long long samples = params.samples.value_or(0);
    if (samples < 0) {
        answer.refuse(TextBuilder()
                          .literal(name_of(op))
                          .literal(": refusing: 'samples' is how many of each phase's latest durations to answer"
                                   " and cannot be below zero; nothing was read"));
        return answer;
    }
    write_phases_data(data, values::phase_totals(), static_cast<int>(samples));
    return answer;
}

Verdict picture(const op::_appearance &, OperatorData data, const EditData &edit, const session::View &view,
                const session::EditStack &) {
    const int displayed = display_frame(edit, view);
    const int frame = displayed >= 0 ? displayed : static_cast<int>(edit.start_frame());
    const auto *record = derived_store().frame_recorded_at(static_cast<FrameIndex>(frame), edit.identity());
    write_appearance_data(data, frame, edit.identity().hex(), view.picture_key().hex(), record);
    Verdict answer;
    return answer;
}

Verdict product_of_one_model(const op::evidence &params, OperatorData data, const EditData &edit,
                             const session::View &view, const session::EditStack &) {
    Verdict answer;
    const OperatorId op = params.operator_id;
    std::size_t model = 0;
    std::string refusal;
    if (!model_a_call_names(edit, view, static_cast<bool>(params.model), params.model.value_or(std::string_view{}),
                            &model, &refusal)) {
        answer.refuse(
            TextBuilder().literal(name_of(op)).literal(": refusing: ").literal(refusal).literal("; nothing was read"));
        return answer;
    }
    bind_assets(edit);
    const auto &cells = evidence_of(edit, model);
    const ModelAsset *asset = asset_of(edit, model);
    if (!cells.ok) {
        answer.refuse(TextBuilder()
                          .literal(name_of(op))
                          .literal(": the product the motion of ")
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

MMDM_BIND(state, state_of_session, nullptr, declare_state_data,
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
