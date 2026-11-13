#include "session/gizmo_session.h"

#include "core/instance_transform.h"
#include "operators_next/viewport_scene.h"

namespace mmdm {
namespace session {

GizmoUploadEvidence upload_evidence_of(const ViewportScene &scene) {
    GizmoUploadEvidence evidence;
    evidence.attempted = true;
    evidence.ok = scene.ok;
    evidence.error = scene.error;
    evidence.frame = scene.frame;
    evidence.instances = scene.instances.size();
    evidence.digest = viewport_scene_digest(scene);
    evidence.vertex_bytes = scene.vertex_bytes;
    evidence.index_bytes = scene.index_bytes;
    evidence.bone_matrix_sha256 = scene.bone_matrix_sha256;
    evidence.bone_matrix_rows = scene.bone_matrix_rows;
    evidence.morph_weight_bytes = scene.morph_weight_bytes;
    evidence.camera_matrix_sha256 = scene.camera_matrix_sha256;
    if (!scene.instances.empty()) {
        const ViewportInstanceData &first = scene.instances.front();
        evidence.instance0_vertex_sha256 = viewport_instance_vertex_sha256(first);
        evidence.instance0_index_sha256 = viewport_instance_index_sha256(first);
        evidence.instance0_vertex_count = first.vertex_count;
        evidence.instance0_index_count = first.still.indices.size();
        evidence.instance0_transform = instance_transform_text(first.transform);
    }
    return evidence;
}

}
}
