#include "session/session_state_json.h"

#include "session/session_state.h"

namespace mmdm {
namespace session {

std::string session_state_json(const AppState &state, const std::string &surface, const AppEvidence *evidence,
                               const AppAppearance *appearance, const AppDigest *digest, const AppIkGraph *ik_graph,
                               const AppControllerValue *controller, const SessionModelUsage *model_usage) {
    SessionStateCells cells;
    cells.has_model = state.has_model;
    cells.has_motion = state.has_motion;
    cells.model_path = state.model_path;
    cells.motion_path = state.motion_path;
    cells.model_name = state.model_name;
    cells.frame = state.frame;
    cells.world_frame = state.world_frame;
    cells.world_results_stale = state.world_results_stale;
    cells.start_frame = state.start_frame;
    cells.end_frame = state.end_frame;
    cells.load_end = state.load_end_frame;
    cells.undo_depth = static_cast<long long>(state.undo_depth);
    cells.undo_cursor = static_cast<long long>(state.undo_cursor);
    cells.edit_identity = state.edit_identity;
    cells.history_cell_identity = state.history_cell_identity;
    cells.selected_bone = state.selected_bone;
    cells.selected_bone_name = state.selected_bone_name;
    cells.current_model = state.current_model;
    cells.model_identity = state.model_identity;
    cells.model_reference = state.model_reference;
    cells.instances = static_cast<long long>(state.instances);
    cells.model_order = state.model_order;
    cells.selected_bones = state.selected_bones;
    cells.selected_morphs = state.selected_morphs;
    cells.selected_morph = state.selected_morph;
    cells.selected_camera = state.selected_camera;
    cells.view_attached = state.view_attached;
    cells.bones = static_cast<long long>(state.bones);
    cells.changes = state.changes;
    cells.from_project = state.from_project;
    cells.project_path = state.project_path;
    cells.profile = state.profile;
    cells.profile_origin = state.profile_origin;
    cells.substeps = state.substeps;
    cells.step_seconds = state.step_seconds;
    cells.gravity = state.gravity;
    cells.physics = state.physics;
    cells.preview = state.preview;
    cells.render_device = state.render_device;
    cells.gesture_bones = state.gesture_bones;
    cells.candidate_poses = state.candidate_poses;
    cells.gesture_morphs = state.gesture_morphs;
    cells.candidate_morphs = state.candidate_morphs;
    cells.dirty = state.dirty;
    SessionState answer{surface, cells};
    SessionEvidence named_evidence;
    if (evidence != nullptr) {
        named_evidence.product_bytes = static_cast<long long>(evidence->product_bytes);
        named_evidence.product_sha256 = evidence->product_sha256;
        named_evidence.model = static_cast<long long>(evidence->model);
        named_evidence.model_identity = evidence->model_identity;
        named_evidence.bones = static_cast<long long>(evidence->bones);
        named_evidence.bone_keys = static_cast<long long>(evidence->bone_keys);
        named_evidence.morph_keys = static_cast<long long>(evidence->morph_keys);
        named_evidence.camera_keys = static_cast<long long>(evidence->camera_keys);
        answer.evidence = &named_evidence;
    }
    SessionAppearance named_appearance;
    if (appearance != nullptr) {
        named_appearance.identity = appearance->identity;
        named_appearance.batch_sha256 = appearance->batch_sha256;
        named_appearance.camera_matrix_sha256 = appearance->camera_matrix_sha256;
        named_appearance.frame = appearance->frame;
        named_appearance.vertices = static_cast<long long>(appearance->vertices);
        named_appearance.indices = static_cast<long long>(appearance->indices);
        answer.appearance = &named_appearance;
    }
    SessionDigest named_digest;
    if (digest != nullptr) {
        named_digest.scope = digest->scope;
        named_digest.value = digest->value;
        named_digest.frame = digest->frame;
        named_digest.content_digests = digest->content_digests;
        answer.digest = &named_digest;
    }
    SessionIkGraph named_ik_graph;
    if (ik_graph != nullptr) {
        named_ik_graph.constraints = static_cast<long long>(ik_graph->constraints);
        named_ik_graph.derived = static_cast<long long>(ik_graph->derived);
        named_ik_graph.generated = static_cast<long long>(ik_graph->generated);
        named_ik_graph.driven_frames = static_cast<long long>(ik_graph->driven_frames);
        named_ik_graph.source = ik_graph->source;
        answer.ik_graph = &named_ik_graph;
    }
    SessionControllerValue named_controller;
    if (controller != nullptr) {
        named_controller.kind = controller->kind;
        named_controller.name = controller->name;
        named_controller.frame = controller->frame;
        named_controller.key = controller->key;
        named_controller.value = controller->value;
        named_controller.rotation = controller->rotation;
        named_controller.parent = controller->parent;
        named_controller.rest = controller->rest;
        named_controller.shadowed = controller->shadowed;
        named_controller.motion_empty = controller->motion_empty;
        answer.controller = &named_controller;
    }
    SessionModelUsage named_model_usage;
    if (model_usage != nullptr) {
        named_model_usage.rows = model_usage->rows;
        named_model_usage.columns = model_usage->columns;
        answer.model_usage = &named_model_usage;
    }
    return session_state_text(answer);
}

std::string session_state_json(const AppSession &session, const std::string &surface, const AppEvidence *evidence,
                               const AppAppearance *appearance, const AppDigest *digest, const AppIkGraph *ik_graph,
                               const AppControllerValue *controller, const SessionModelUsage *model_usage) {
    return session_state_json(session.state(), surface, evidence, appearance, digest, ik_graph, controller,
                              model_usage);
}

}
}
