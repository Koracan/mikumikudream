#include "session/session_state.h"

#include "cpu_render/renderer.h" // 渲染器那两个名字的拼法（闭集那一份的唯一出处）
#include "io/json_writer.h"

namespace mmdm {
namespace session {
namespace {

std::string flag(bool value) { return value ? "true" : "false"; }

std::string vec3_json(const Vec3 &value) {
    return "[" + json::number(value.x) + "," + json::number(value.y) + "," + json::number(value.z) + "]";
}

std::string vec4_json(const Vec4 &value) {
    return "[" + json::number(value.x) + "," + json::number(value.y) + "," + json::number(value.z) + "," +
           json::number(value.w) + "]";
}

bool cell_is_there(const SessionCellDecl &decl, const SessionState &state) {
    const SessionStateCells &cells = state.cells;
    switch (decl.when) {
    case SessionCellWhen::Always:
        return true;
    case SessionCellWhen::WhenTheCurrentModelIsNamed:
        return cells.current_model.present;
    case SessionCellWhen::WhenEvidenceIsNamed:
        return state.evidence != nullptr;
    case SessionCellWhen::WhenAppearanceIsNamed:
        return state.appearance != nullptr;
    case SessionCellWhen::WhenDigestIsNamed:
        return state.digest != nullptr;
    case SessionCellWhen::WhenTheDigestIsAboutAFrame:
        return state.digest != nullptr && state.digest->frame >= 0;
    case SessionCellWhen::WhenTheIkGraphIsNamed:
        return state.ik_graph != nullptr;
    case SessionCellWhen::WhenTheControllerValueIsNamed:
        return state.controller != nullptr;
    case SessionCellWhen::WhenModelUsageIsNamed:
        return state.model_usage != nullptr;
    }
    return false;
}

void cell_value(const SessionCellDecl &decl, const SessionState &state, io::TextBuilder &out) {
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
    case SessionCell::MotionPath:
        out.text(cells.motion_path);
        return;
    case SessionCell::ModelName:
        out.text(cells.model_name);
        return;
    case SessionCell::Frame:
        out.integer(cells.frame);
        return;
    case SessionCell::Cursor:
        out.integer(cells.cursor);
        return;
    case SessionCell::StartFrame:
        out.integer(cells.start_frame);
        return;
    case SessionCell::EndFrame:
        out.integer(cells.end_frame);
        return;
    case SessionCell::LoadEnd:
        out.integer(cells.load_end);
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
    case SessionCell::HistoryCellIdentity:
        out.text(cells.history_cell_identity);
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
    case SessionCell::ModelOrder: {
        out.literal("[");
        bool first = true;
        for (const std::string &identity : cells.model_order) {
            if (!first)
                out.literal(",");
            first = false;
            out.text(identity);
        }
        out.literal("]");
        return;
    }
    case SessionCell::SelectedBones: {
        out.literal("[");
        bool first = true;
        for (const std::string &bone : cells.selected_bones) {
            if (!first)
                out.literal(",");
            first = false;
            out.text(bone);
        }
        out.literal("]");
        return;
    }
    case SessionCell::SelectedMorphs: {
        out.literal("[");
        bool first = true;
        for (const std::string &morph : cells.selected_morphs) {
            if (!first)
                out.literal(",");
            first = false;
            out.text(morph);
        }
        out.literal("]");
        return;
    }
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
    case SessionCell::Substeps:
        out.integer(cells.substeps);
        return;
    case SessionCell::StepSeconds:
        out.number(cells.step_seconds);
        return;
    case SessionCell::Gravity:
        out.literal(vec3_json(cells.gravity));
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
    case SessionCell::GestureBones: {
        out.literal("[");
        bool first = true;
        for (const std::string &bone : cells.gesture_bones) {
            if (!first)
                out.literal(",");
            first = false;
            out.text(bone);
        }
        out.literal("]");
        return;
    }
    case SessionCell::CandidatePoses:
        out.integer(cells.candidate_poses);
        return;
    case SessionCell::GestureMorphs: {
        out.literal("[");
        bool first = true;
        for (const std::string &morph : cells.gesture_morphs) {
            if (!first)
                out.literal(",");
            first = false;
            out.text(morph);
        }
        out.literal("]");
        return;
    }
    case SessionCell::CandidateMorphs:
        out.integer(cells.candidate_morphs);
        return;
    case SessionCell::ProductBytes:
        out.integer(state.evidence->product_bytes);
        return;
    case SessionCell::ProductSha256:
        out.text(state.evidence->product_sha256);
        return;
    case SessionCell::EvidenceModel:
        out.integer(state.evidence->model);
        return;
    case SessionCell::EvidenceModelIdentity:
        out.text(state.evidence->model_identity);
        return;
    case SessionCell::EvidenceBones:
        out.integer(state.evidence->bones);
        return;
    case SessionCell::EvidenceBoneKeys:
        out.integer(state.evidence->bone_keys);
        return;
    case SessionCell::EvidenceMorphKeys:
        out.integer(state.evidence->morph_keys);
        return;
    case SessionCell::EvidenceCameraKeys:
        out.integer(state.evidence->camera_keys);
        return;
    case SessionCell::UploadIdentity:
        out.text(state.appearance->identity);
        return;
    case SessionCell::UploadBatchSha256:
        out.text(state.appearance->batch_sha256);
        return;
    case SessionCell::UploadCameraMatrixSha256:
        out.text(state.appearance->camera_matrix_sha256);
        return;
    case SessionCell::UploadFrame:
        out.integer(state.appearance->frame);
        return;
    case SessionCell::UploadVertices:
        out.integer(state.appearance->vertices);
        return;
    case SessionCell::UploadIndices:
        out.integer(state.appearance->indices);
        return;
    case SessionCell::DigestScope:
        out.text(state.digest->scope);
        return;
    case SessionCell::DigestValue:
        out.text(state.digest->value);
        return;
    case SessionCell::DigestFrame:
        out.integer(state.digest->frame);
        return;
    case SessionCell::DigestsComputed:
        out.integer(state.digest->content_digests);
        return;
    case SessionCell::IkGraphConstraints:
        out.integer(state.ik_graph->constraints);
        return;
    case SessionCell::IkGraphDerived:
        out.integer(state.ik_graph->derived);
        return;
    case SessionCell::IkGraphGenerated:
        out.integer(state.ik_graph->generated);
        return;
    case SessionCell::IkGraphDrivenFrames:
        out.integer(state.ik_graph->driven_frames);
        return;
    case SessionCell::IkGraphSource:
        out.text(state.ik_graph->source);
        return;
    case SessionCell::ControllerKind:
        out.text(state.controller->kind);
        return;
    case SessionCell::ControllerName:
        out.text(state.controller->name);
        return;
    case SessionCell::ControllerFrame:
        out.integer(state.controller->frame);
        return;
    case SessionCell::ControllerKey:
        out.truth(state.controller->key);
        return;
    case SessionCell::ControllerValue:
        out.literal(vec3_json(state.controller->value));
        return;
    case SessionCell::ControllerRotation:
        out.literal(vec4_json(state.controller->rotation));
        return;
    case SessionCell::ControllerParent:
        out.text(state.controller->parent);
        return;
    case SessionCell::ControllerRest:
        out.literal(vec3_json(state.controller->rest));
        return;
    case SessionCell::ControllerShadowed:
        out.truth(state.controller->shadowed);
        return;
    case SessionCell::ControllerMotionEmpty:
        out.truth(state.controller->motion_empty);
        return;
    case SessionCell::ModelUsageRows:
        out.text(state.model_usage->rows);
        return;
    case SessionCell::ModelUsageColumns:
        out.text(state.model_usage->columns);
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
        {SessionCell::MotionPath, "motion_path", SessionCellWhen::WhenTheCurrentModelIsNamed},
        {SessionCell::ModelName, "model_name", SessionCellWhen::WhenTheCurrentModelIsNamed},
        {SessionCell::Frame, "frame", SessionCellWhen::Always},
        {SessionCell::Cursor, "cursor", SessionCellWhen::Always},
        {SessionCell::StartFrame, "start_frame", SessionCellWhen::Always},
        {SessionCell::EndFrame, "end_frame", SessionCellWhen::Always},
        {SessionCell::LoadEnd, "load_end", SessionCellWhen::Always},
        {SessionCell::UndoDepth, "undo_depth", SessionCellWhen::Always},
        {SessionCell::UndoCursor, "undo_cursor", SessionCellWhen::Always},
        {SessionCell::EditIdentity, "edit_identity", SessionCellWhen::Always},
        {SessionCell::HistoryCellIdentity, "history_cell_identity", SessionCellWhen::Always},
        {SessionCell::SelectedBone, "selected_bone", SessionCellWhen::Always},
        {SessionCell::SelectedBoneName, "selected_bone_name", SessionCellWhen::Always},
        {SessionCell::ModelIndex, "model_index", SessionCellWhen::WhenTheCurrentModelIsNamed},
        {SessionCell::ModelIdentity, "model_identity", SessionCellWhen::WhenTheCurrentModelIsNamed},
        {SessionCell::ModelReference, "model_reference", SessionCellWhen::WhenTheCurrentModelIsNamed},
        {SessionCell::Instances, "instances", SessionCellWhen::Always},
        {SessionCell::ModelOrder, "model_order", SessionCellWhen::Always},
        {SessionCell::SelectedBones, "selected_bones", SessionCellWhen::Always},
        {SessionCell::SelectedMorphs, "selected_morphs", SessionCellWhen::Always},
        {SessionCell::SelectedMorph, "selected_morph", SessionCellWhen::Always},
        {SessionCell::SelectedCamera, "selected_camera", SessionCellWhen::Always},
        {SessionCell::ViewAttached, "view_attached", SessionCellWhen::Always},
        {SessionCell::Bones, "bones", SessionCellWhen::Always},
        {SessionCell::ProjectPath, "project_path", SessionCellWhen::Always},
        {SessionCell::Profile, "profile", SessionCellWhen::Always},
        {SessionCell::ProfileOrigin, "profile_origin", SessionCellWhen::Always},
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
        {SessionCell::ProductBytes, "product_bytes", SessionCellWhen::WhenEvidenceIsNamed},
        {SessionCell::ProductSha256, "product_sha256", SessionCellWhen::WhenEvidenceIsNamed},
        {SessionCell::EvidenceModel, "evidence_model", SessionCellWhen::WhenEvidenceIsNamed},
        {SessionCell::EvidenceModelIdentity, "evidence_model_identity", SessionCellWhen::WhenEvidenceIsNamed},
        {SessionCell::EvidenceBones, "evidence_bones", SessionCellWhen::WhenEvidenceIsNamed},
        {SessionCell::EvidenceBoneKeys, "evidence_bone_keys", SessionCellWhen::WhenEvidenceIsNamed},
        {SessionCell::EvidenceMorphKeys, "evidence_morph_keys", SessionCellWhen::WhenEvidenceIsNamed},
        {SessionCell::EvidenceCameraKeys, "evidence_camera_keys", SessionCellWhen::WhenEvidenceIsNamed},
        {SessionCell::UploadIdentity, "upload_identity", SessionCellWhen::WhenAppearanceIsNamed},
        {SessionCell::UploadBatchSha256, "upload_batch_sha256", SessionCellWhen::WhenAppearanceIsNamed},
        {SessionCell::UploadCameraMatrixSha256, "upload_camera_matrix_sha256", SessionCellWhen::WhenAppearanceIsNamed},
        {SessionCell::UploadFrame, "upload_frame", SessionCellWhen::WhenAppearanceIsNamed},
        {SessionCell::UploadVertices, "upload_vertices", SessionCellWhen::WhenAppearanceIsNamed},
        {SessionCell::UploadIndices, "upload_indices", SessionCellWhen::WhenAppearanceIsNamed},
        {SessionCell::DigestScope, "digest_scope", SessionCellWhen::WhenDigestIsNamed},
        {SessionCell::DigestValue, "digest_value", SessionCellWhen::WhenDigestIsNamed},
        {SessionCell::DigestFrame, "digest_frame", SessionCellWhen::WhenTheDigestIsAboutAFrame},
        {SessionCell::DigestsComputed, "digests_computed", SessionCellWhen::WhenDigestIsNamed},
        {SessionCell::IkGraphConstraints, "ik_graph_constraints", SessionCellWhen::WhenTheIkGraphIsNamed},
        {SessionCell::IkGraphDerived, "ik_graph_derived", SessionCellWhen::WhenTheIkGraphIsNamed},
        {SessionCell::IkGraphGenerated, "ik_graph_generated", SessionCellWhen::WhenTheIkGraphIsNamed},
        {SessionCell::IkGraphDrivenFrames, "ik_graph_driven_frames", SessionCellWhen::WhenTheIkGraphIsNamed},
        {SessionCell::IkGraphSource, "ik_graph_source", SessionCellWhen::WhenTheIkGraphIsNamed},
        {SessionCell::ControllerKind, "controller_kind", SessionCellWhen::WhenTheControllerValueIsNamed},
        {SessionCell::ControllerName, "controller_name", SessionCellWhen::WhenTheControllerValueIsNamed},
        {SessionCell::ControllerFrame, "controller_frame", SessionCellWhen::WhenTheControllerValueIsNamed},
        {SessionCell::ControllerKey, "controller_key", SessionCellWhen::WhenTheControllerValueIsNamed},
        {SessionCell::ControllerValue, "controller_value", SessionCellWhen::WhenTheControllerValueIsNamed},
        {SessionCell::ControllerRotation, "controller_rotation", SessionCellWhen::WhenTheControllerValueIsNamed},
        {SessionCell::ControllerParent, "controller_parent", SessionCellWhen::WhenTheControllerValueIsNamed},
        {SessionCell::ControllerRest, "controller_rest", SessionCellWhen::WhenTheControllerValueIsNamed},
        {SessionCell::ControllerShadowed, "controller_shadowed", SessionCellWhen::WhenTheControllerValueIsNamed},
        {SessionCell::ControllerMotionEmpty, "controller_motion_empty", SessionCellWhen::WhenTheControllerValueIsNamed},
        //   逐模型那几格：行是产品自己的 JSON 数组，另一格是它旁边那一句（三个合计与三个逐模型列都在里面）。
        {SessionCell::ModelUsageRows, "model_usage_rows", SessionCellWhen::WhenModelUsageIsNamed},
        {SessionCell::ModelUsageColumns, "model_usage_columns", SessionCellWhen::WhenModelUsageIsNamed},
    };
    return table;
}

std::string render_device_names_text(const std::string &separator) {
    return std::string(cpu_render::kCpuRendererName) + separator + cpu_render::kGpuRendererName;
}

void session_state_cells_into(const SessionState &state, io::TextBuilder &out, SessionCell left_out) {
    bool first = true;
    for (const SessionCellDecl &decl : session_state_cells()) {
        if (decl.cell == left_out || !cell_is_there(decl, state))
            continue;
        if (!first)
            out.literal(",");
        first = false;
        out.text(decl.name);
        out.literal(":");
        cell_value(decl, state, out);
    }
}

std::string session_state_text(const SessionState &state, SessionCell left_out) {
    io::TextBuilder out;
    out.literal("{");
    session_state_cells_into(state, out, left_out);
    out.literal("}");
    return out.take();
}

std::string session_state_text(const SessionState &state) { return session_state_text(state, SessionCell::NotACell); }

} // namespace session
}
