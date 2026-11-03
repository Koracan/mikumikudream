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

bool cell_is_there(const SessionCellDecl &decl, const SessionState &state, const SessionStateCells &cells) {
    switch (decl.when) {
    case SessionCellWhen::Always:
        return true;
    case SessionCellWhen::WithTheSession:
        return state.cells != nullptr;
    case SessionCellWhen::WhenTheCurrentModelIsNamed:
        return state.cells != nullptr && cells.current_model.present;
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

std::string cell_value(const SessionCellDecl &decl, const SessionState &state, const SessionStateCells &cells) {
    switch (decl.cell) {
    case SessionCell::Surface:
        return json::quote(state.surface);
    case SessionCell::HasSession:
        return flag(state.has_session);
    case SessionCell::HasModel:
        return flag(cells.has_model);
    case SessionCell::HasMotion:
        return flag(cells.has_motion);
    case SessionCell::ModelPath:
        return json::quote(cells.model_path);
    case SessionCell::MotionPath:
        return json::quote(cells.motion_path);
    case SessionCell::ModelName:
        return json::quote(cells.model_name);
    case SessionCell::Frame:
        return json::integer(cells.frame);
    case SessionCell::WorldFrame:
        return json::integer(cells.world_frame);
    case SessionCell::WorldResultsStale:
        return flag(cells.world_results_stale);
    case SessionCell::StartFrame:
        return json::integer(cells.start_frame);
    case SessionCell::EndFrame:
        return json::integer(cells.end_frame);
    case SessionCell::LoadEnd:
        return json::integer(cells.load_end);
    case SessionCell::UndoDepth:
        return json::integer(cells.undo_depth);
    case SessionCell::UndoCursor:
        return json::integer(cells.undo_cursor);
    case SessionCell::SelectedBone:
        return json::integer(cells.selected_bone);
    case SessionCell::SelectedBoneName:
        return json::quote(cells.selected_bone_name);
    case SessionCell::ModelIndex:
        return json::integer(static_cast<long long>(cells.current_model.index));
    case SessionCell::ModelIdentity:
        return json::quote(cells.model_identity);
    case SessionCell::ModelReference:
        return json::quote(cells.model_reference);
    case SessionCell::Instances:
        return json::integer(cells.instances);
    case SessionCell::ModelOrder: {
        std::string out = "[";
        for (const std::string &identity : cells.model_order) {
            if (out.size() > 1)
                out += ",";
            out += json::quote(identity);
        }
        return out + "]";
    }
    case SessionCell::SelectedBones: {
        std::string out = "[";
        for (const std::string &bone : cells.selected_bones) {
            if (out.size() > 1)
                out += ",";
            out += json::quote(bone);
        }
        return out + "]";
    }
    case SessionCell::SelectedMorphs: {
        std::string out = "[";
        for (const std::string &morph : cells.selected_morphs) {
            if (out.size() > 1)
                out += ",";
            out += json::quote(morph);
        }
        return out + "]";
    }
    case SessionCell::SelectedMorph:
        return json::quote(cells.selected_morph);
    case SessionCell::SelectedCamera:
        return flag(cells.selected_camera);
    case SessionCell::ViewAttached:
        return flag(cells.view_attached);
    case SessionCell::Bones:
        return json::integer(cells.bones);
    case SessionCell::Changes:
        return json::integer(cells.changes);
    case SessionCell::FromProject:
        return flag(cells.from_project);
    case SessionCell::ProjectPath:
        return json::quote(cells.project_path);
    case SessionCell::Profile:
        return json::quote(cells.profile);
    case SessionCell::ProfileOrigin:
        return json::quote(cells.profile_origin);
    case SessionCell::Substeps:
        return json::integer(cells.substeps);
    case SessionCell::StepSeconds:
        return json::number(cells.step_seconds);
    case SessionCell::Physics:
        return flag(cells.physics);
    case SessionCell::Preview:
        return json::quote(cells.preview);
    case SessionCell::Dirty:
        return flag(cells.dirty);
    case SessionCell::RenderDevice:
        return json::quote(cells.render_device);
    case SessionCell::GestureBones: {
        std::string out = "[";
        for (const std::string &bone : cells.gesture_bones) {
            if (out.size() > 1)
                out += ",";
            out += json::quote(bone);
        }
        return out + "]";
    }
    case SessionCell::CandidatePoses:
        return json::integer(cells.candidate_poses);
    case SessionCell::GestureMorphs: {
        std::string out = "[";
        for (const std::string &morph : cells.gesture_morphs) {
            if (out.size() > 1)
                out += ",";
            out += json::quote(morph);
        }
        return out + "]";
    }
    case SessionCell::CandidateMorphs:
        return json::integer(cells.candidate_morphs);
    case SessionCell::ProductBytes:
        return json::integer(state.evidence->product_bytes);
    case SessionCell::ProductSha256:
        return json::quote(state.evidence->product_sha256);
    case SessionCell::EvidenceModel:
        return json::integer(state.evidence->model);
    case SessionCell::EvidenceModelIdentity:
        return json::quote(state.evidence->model_identity);
    case SessionCell::EvidenceBones:
        return json::integer(state.evidence->bones);
    case SessionCell::EvidenceBoneKeys:
        return json::integer(state.evidence->bone_keys);
    case SessionCell::EvidenceMorphKeys:
        return json::integer(state.evidence->morph_keys);
    case SessionCell::EvidenceCameraKeys:
        return json::integer(state.evidence->camera_keys);
    case SessionCell::UploadIdentity:
        return json::quote(state.appearance->identity);
    case SessionCell::UploadBatchSha256:
        return json::quote(state.appearance->batch_sha256);
    case SessionCell::UploadCameraMatrixSha256:
        return json::quote(state.appearance->camera_matrix_sha256);
    case SessionCell::UploadFrame:
        return json::integer(state.appearance->frame);
    case SessionCell::UploadVertices:
        return json::integer(state.appearance->vertices);
    case SessionCell::UploadIndices:
        return json::integer(state.appearance->indices);
    case SessionCell::DigestScope:
        return json::quote(state.digest->scope);
    case SessionCell::DigestValue:
        return json::quote(state.digest->value);
    case SessionCell::DigestFrame:
        return json::integer(state.digest->frame);
    case SessionCell::DigestsComputed:
        return json::integer(state.digest->content_digests);
    case SessionCell::IkGraphConstraints:
        return json::integer(state.ik_graph->constraints);
    case SessionCell::IkGraphDerived:
        return json::integer(state.ik_graph->derived);
    case SessionCell::IkGraphGenerated:
        return json::integer(state.ik_graph->generated);
    case SessionCell::IkGraphDrivenFrames:
        return json::integer(state.ik_graph->driven_frames);
    case SessionCell::IkGraphSource:
        return json::quote(state.ik_graph->source);
    case SessionCell::ControllerKind:
        return json::quote(state.controller->kind);
    case SessionCell::ControllerName:
        return json::quote(state.controller->name);
    case SessionCell::ControllerFrame:
        return json::integer(state.controller->frame);
    case SessionCell::ControllerKey:
        return flag(state.controller->key);
    case SessionCell::ControllerValue:
        return vec3_json(state.controller->value);
    case SessionCell::ControllerRotation:
        return vec4_json(state.controller->rotation);
    case SessionCell::ControllerParent:
        return json::quote(state.controller->parent);
    case SessionCell::ControllerRest:
        return vec3_json(state.controller->rest);
    case SessionCell::ControllerShadowed:
        return flag(state.controller->shadowed);
    case SessionCell::ControllerMotionEmpty:
        return flag(state.controller->motion_empty);
    case SessionCell::ModelUsageRows:
        return json::quote(state.model_usage->rows);
    case SessionCell::ModelUsageColumns:
        return json::quote(state.model_usage->columns);
    }
    return {};
}

}

const std::vector<SessionCellDecl> &session_state_cells() {
    static const std::vector<SessionCellDecl> table = {
        {SessionCell::Surface, "surface", SessionCellWhen::Always},
        {SessionCell::HasSession, "has_session", SessionCellWhen::Always},
        {SessionCell::HasModel, "has_model", SessionCellWhen::WithTheSession},
        {SessionCell::HasMotion, "has_motion", SessionCellWhen::WithTheSession},
        {SessionCell::ModelPath, "model_path", SessionCellWhen::WhenTheCurrentModelIsNamed},
        {SessionCell::MotionPath, "motion_path", SessionCellWhen::WhenTheCurrentModelIsNamed},
        {SessionCell::ModelName, "model_name", SessionCellWhen::WhenTheCurrentModelIsNamed},
        {SessionCell::Frame, "frame", SessionCellWhen::WithTheSession},
        {SessionCell::WorldFrame, "world_frame", SessionCellWhen::WithTheSession},
        {SessionCell::WorldResultsStale, "world_results_stale", SessionCellWhen::WithTheSession},
        {SessionCell::StartFrame, "start_frame", SessionCellWhen::WithTheSession},
        {SessionCell::EndFrame, "end_frame", SessionCellWhen::WithTheSession},
        {SessionCell::LoadEnd, "load_end", SessionCellWhen::WithTheSession},
        {SessionCell::UndoDepth, "undo_depth", SessionCellWhen::WithTheSession},
        {SessionCell::UndoCursor, "undo_cursor", SessionCellWhen::WithTheSession},
        {SessionCell::SelectedBone, "selected_bone", SessionCellWhen::WithTheSession},
        {SessionCell::SelectedBoneName, "selected_bone_name", SessionCellWhen::WithTheSession},
        {SessionCell::ModelIndex, "model_index", SessionCellWhen::WhenTheCurrentModelIsNamed},
        {SessionCell::ModelIdentity, "model_identity", SessionCellWhen::WhenTheCurrentModelIsNamed},
        {SessionCell::ModelReference, "model_reference", SessionCellWhen::WhenTheCurrentModelIsNamed},
        {SessionCell::Instances, "instances", SessionCellWhen::WithTheSession},
        {SessionCell::ModelOrder, "model_order", SessionCellWhen::WithTheSession},
        {SessionCell::SelectedBones, "selected_bones", SessionCellWhen::WithTheSession},
        {SessionCell::SelectedMorphs, "selected_morphs", SessionCellWhen::WithTheSession},
        {SessionCell::SelectedMorph, "selected_morph", SessionCellWhen::WithTheSession},
        {SessionCell::SelectedCamera, "selected_camera", SessionCellWhen::WithTheSession},
        {SessionCell::ViewAttached, "view_attached", SessionCellWhen::WithTheSession},
        {SessionCell::Bones, "bones", SessionCellWhen::WithTheSession},
        {SessionCell::Changes, "changes", SessionCellWhen::WithTheSession},
        {SessionCell::FromProject, "from_project", SessionCellWhen::WithTheSession},
        {SessionCell::ProjectPath, "project_path", SessionCellWhen::WithTheSession},
        {SessionCell::Profile, "profile", SessionCellWhen::WithTheSession},
        {SessionCell::ProfileOrigin, "profile_origin", SessionCellWhen::WithTheSession},
        {SessionCell::Substeps, "substeps", SessionCellWhen::WithTheSession},
        {SessionCell::StepSeconds, "step_seconds", SessionCellWhen::WithTheSession},
        {SessionCell::Physics, "physics", SessionCellWhen::WithTheSession},
        {SessionCell::Preview, "preview", SessionCellWhen::WithTheSession},
        {SessionCell::Dirty, "dirty", SessionCellWhen::WithTheSession},
        {SessionCell::RenderDevice, "render_device", SessionCellWhen::WithTheSession},
        {SessionCell::GestureBones, "gesture_bones", SessionCellWhen::WithTheSession},
        {SessionCell::CandidatePoses, "candidate_poses", SessionCellWhen::WithTheSession},
        {SessionCell::GestureMorphs, "gesture_morphs", SessionCellWhen::WithTheSession},
        {SessionCell::CandidateMorphs, "candidate_morphs", SessionCellWhen::WithTheSession},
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

std::string session_state_text(const SessionState &state) {
    static const SessionStateCells kNoSessionObject;
    const SessionStateCells &cells = state.cells != nullptr ? *state.cells : kNoSessionObject;
    std::string out = "{";
    for (const SessionCellDecl &decl : session_state_cells()) {
        if (!cell_is_there(decl, state, cells))
            continue;
        if (out.size() > 1)
            out += ",";
        out += json::quote(decl.name);
        out += ":";
        out += cell_value(decl, state, cells);
    }
    out += "}";
    return out;
}

} // namespace session
}
