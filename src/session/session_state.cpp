module;

#include "core/project_value.h"
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>
#include "core/pose_set.h"
#include "io/pmx_reader.h"
#include <memory>
#include "core/evaluation_model_sources.h"
#include "core/physics_model_sources.h"
#include <type_traits>
#include "io/data_sink.h"
#include <string_view>
#include <chrono>
#include "core/display_options.h"
#include "core/gesture_override.h"
#include "core/editor_camera.h"
#include <optional>
#include <unordered_map>
#include <tuple>
#include <utility>

module mmdm.session;

import mmdm.cpu_render;
import mmdm.edit;
import mmdm.gizmo;
import mmdm.merkle;
import mmdm.model;
import mmdm.motion;
import mmdm.persistent;
import mmdm.types;

namespace mmdm {
namespace session {
namespace {

bool cell_is_there(const SessionCellDecl &decl, const SessionState &state) {
    const SessionStateCells &cells = state.cells;
    switch (decl.when) {
    case SessionCellWhen::Always:
        return true;
    case SessionCellWhen::WhenTheCurrentModelIsNamed:
        return cells.current_model.present;
    }
    return false;
}

void cell_value(const SessionCellDecl &decl, const SessionState &state, io::DataSink &out) {
    const SessionStateCells &cells = state.cells;
    switch (decl.cell) {
    case SessionCell::Surface:
        out.text(state.surface);
        return;
    case SessionCell::HasModel:
        out.truth(cells.has_model);
        return;
    case SessionCell::HasMotion:
        out.truth(cells.has_motion);
        return;
    case SessionCell::ModelPath:
        out.text(cells.model_path);
        return;
    case SessionCell::ModelName:
        out.text(cells.model_name);
        return;
    case SessionCell::Frame:
        out.integer(cells.frame);
        return;
    case SessionCell::StartFrame:
        out.integer(cells.start_frame);
        return;
    case SessionCell::MaxKeyFrame:
        out.integer(cells.max_key_frame);
        return;
    case SessionCell::UndoDepth:
        out.integer(cells.undo_depth);
        return;
    case SessionCell::UndoCursor:
        out.integer(cells.undo_cursor);
        return;
    case SessionCell::EditIdentity:
        out.text(cells.edit_identity);
        return;
    case SessionCell::HistoryCheckpointIdentity:
        out.text(cells.history_checkpoint_identity);
        return;
    case SessionCell::SelectedBone:
        out.integer(cells.selected_bone);
        return;
    case SessionCell::SelectedBoneName:
        out.text(cells.selected_bone_name);
        return;
    case SessionCell::ModelIndex:
        out.integer(static_cast<long long>(cells.current_model.index));
        return;
    case SessionCell::ModelIdentity:
        out.text(cells.model_identity);
        return;
    case SessionCell::ModelReference:
        out.text(cells.model_reference);
        return;
    case SessionCell::Instances:
        out.integer(cells.instances);
        return;
    case SessionCell::Models:
        out.begin_array();
        for (const ModelRow &model : io::elements(cells.models, out.declaring())) {
            out.begin_object();
            out.key("position");
            out.integer(model.position);
            out.key("identity");
            out.text(model.identity);
            out.key("name");
            out.text(model.name);
            out.key("master_bone");
            out.text(model.master_bone);
            out.end_object();
        }
        out.end_array();
        return;
    case SessionCell::SelectedBones:
        out.begin_array();
        for (const std::string &bone : cells.selected_bones)
            out.text(bone);
        out.end_array();
        return;
    case SessionCell::SelectedMorphs:
        out.begin_array();
        for (const std::string &morph : cells.selected_morphs)
            out.text(morph);
        out.end_array();
        return;
    case SessionCell::SelectedMorph:
        out.text(cells.selected_morph);
        return;
    case SessionCell::SelectedCamera:
        out.truth(cells.selected_camera);
        return;
    case SessionCell::ViewAttached:
        out.truth(cells.view_attached);
        return;
    case SessionCell::Bones:
        out.integer(cells.bones);
        return;
    case SessionCell::ProjectPath:
        out.text(cells.project_path);
        return;
    case SessionCell::Profile:
        out.text(cells.profile);
        return;
    case SessionCell::ProfileOrigin:
        out.text(cells.profile_origin);
        return;
    case SessionCell::PrerollSeed:
        out.text(cells.preroll_seed);
        return;
    case SessionCell::PrerollBlendSteps:
        out.integer(cells.preroll_blend_steps);
        return;
    case SessionCell::PrerollHoldSteps:
        out.integer(cells.preroll_hold_steps);
        return;
    case SessionCell::PrerollCurve:
        out.begin_array();
        out.integer(cells.preroll_curve.x1);
        out.integer(cells.preroll_curve.y1);
        out.integer(cells.preroll_curve.x2);
        out.integer(cells.preroll_curve.y2);
        out.end_array();
        return;
    case SessionCell::PrerollSource:
        out.text(cells.preroll_source);
        return;
    case SessionCell::Substeps:
        out.integer(cells.substeps);
        return;
    case SessionCell::StepSeconds:
        out.number(cells.step_seconds);
        return;
    case SessionCell::Gravity:
        out.begin_array();
        out.number(cells.gravity.x);
        out.number(cells.gravity.y);
        out.number(cells.gravity.z);
        out.end_array();
        return;
    case SessionCell::Physics:
        out.truth(cells.physics);
        return;
    case SessionCell::Preview:
        out.text(cells.preview);
        return;
    case SessionCell::Dirty:
        out.truth(cells.dirty);
        return;
    case SessionCell::RenderDevice:
        out.text(cells.render_device);
        return;
    case SessionCell::GestureBones:
        out.begin_array();
        for (const std::string &bone : cells.gesture_bones)
            out.text(bone);
        out.end_array();
        return;
    case SessionCell::CandidatePoses:
        out.integer(cells.candidate_poses);
        return;
    case SessionCell::GestureMorphs:
        out.begin_array();
        for (const std::string &morph : cells.gesture_morphs)
            out.text(morph);
        out.end_array();
        return;
    case SessionCell::CandidateMorphs:
        out.integer(cells.candidate_morphs);
        return;
    }
}

}

const std::vector<SessionCellDecl> &session_state_cells() {
    static const std::vector<SessionCellDecl> table = {
        {SessionCell::Surface, "surface", SessionCellWhen::Always},
        {SessionCell::HasModel, "has_model", SessionCellWhen::Always},
        {SessionCell::HasMotion, "has_motion", SessionCellWhen::Always},
        {SessionCell::ModelPath, "model_path", SessionCellWhen::WhenTheCurrentModelIsNamed},
        {SessionCell::ModelName, "model_name", SessionCellWhen::WhenTheCurrentModelIsNamed},
        {SessionCell::Frame, "frame", SessionCellWhen::Always},
        {SessionCell::StartFrame, "start_frame", SessionCellWhen::Always},
        {SessionCell::MaxKeyFrame, "max_key_frame", SessionCellWhen::Always},
        {SessionCell::UndoDepth, "undo_depth", SessionCellWhen::Always},
        {SessionCell::UndoCursor, "undo_cursor", SessionCellWhen::Always},
        {SessionCell::EditIdentity, "edit_identity", SessionCellWhen::Always},
        {SessionCell::HistoryCheckpointIdentity, "history_checkpoint_identity", SessionCellWhen::Always},
        {SessionCell::SelectedBone, "selected_bone", SessionCellWhen::Always},
        {SessionCell::SelectedBoneName, "selected_bone_name", SessionCellWhen::Always},
        {SessionCell::ModelIndex, "model_index", SessionCellWhen::WhenTheCurrentModelIsNamed},
        {SessionCell::ModelIdentity, "model_identity", SessionCellWhen::WhenTheCurrentModelIsNamed},
        {SessionCell::ModelReference, "model_reference", SessionCellWhen::WhenTheCurrentModelIsNamed},
        {SessionCell::Instances, "instances", SessionCellWhen::Always},
        {SessionCell::Models, "models", SessionCellWhen::Always},
        {SessionCell::SelectedBones, "selected_bones", SessionCellWhen::Always},
        {SessionCell::SelectedMorphs, "selected_morphs", SessionCellWhen::Always},
        {SessionCell::SelectedMorph, "selected_morph", SessionCellWhen::Always},
        {SessionCell::SelectedCamera, "selected_camera", SessionCellWhen::Always},
        {SessionCell::ViewAttached, "view_attached", SessionCellWhen::Always},
        {SessionCell::Bones, "bones", SessionCellWhen::Always},
        {SessionCell::ProjectPath, "project_path", SessionCellWhen::Always},
        {SessionCell::Profile, "profile", SessionCellWhen::Always},
        {SessionCell::ProfileOrigin, "profile_origin", SessionCellWhen::Always},
        {SessionCell::PrerollSeed, "preroll_seed", SessionCellWhen::Always},
        {SessionCell::PrerollBlendSteps, "preroll_blend_steps", SessionCellWhen::Always},
        {SessionCell::PrerollHoldSteps, "preroll_hold_steps", SessionCellWhen::Always},
        {SessionCell::PrerollCurve, "preroll_curve", SessionCellWhen::Always},
        {SessionCell::PrerollSource, "preroll_source", SessionCellWhen::Always},
        {SessionCell::Substeps, "substeps", SessionCellWhen::Always},
        {SessionCell::StepSeconds, "step_seconds", SessionCellWhen::Always},
        {SessionCell::Gravity, "gravity", SessionCellWhen::Always},
        {SessionCell::Physics, "physics", SessionCellWhen::Always},
        {SessionCell::Preview, "preview", SessionCellWhen::Always},
        {SessionCell::Dirty, "dirty", SessionCellWhen::Always},
        {SessionCell::RenderDevice, "render_device", SessionCellWhen::Always},
        {SessionCell::GestureBones, "gesture_bones", SessionCellWhen::Always},
        {SessionCell::CandidatePoses, "candidate_poses", SessionCellWhen::Always},
        {SessionCell::GestureMorphs, "gesture_morphs", SessionCellWhen::Always},
        {SessionCell::CandidateMorphs, "candidate_morphs", SessionCellWhen::Always},
    };
    return table;
}

std::vector<std::string> render_device_names() { return {cpu_render::kCpuRendererName, cpu_render::kGpuRendererName}; }

void session_state_cells_into(const SessionState &state, io::DataSink &out) {
    for (const SessionCellDecl &decl : session_state_cells()) {
        if (!out.declaring() && !cell_is_there(decl, state))
            continue;
        out.key(decl.name);
        cell_value(decl, state, out);
    }
}

} // namespace session
}
