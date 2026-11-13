#if !defined(MMDM_SESSION_LIBRARY)
#error "session/gizmo_session_internal.h is internal to the session library: only the session library may include it"
#endif
#ifndef MMDM_SESSION_GIZMO_SESSION_INTERNAL_H
#define MMDM_SESSION_GIZMO_SESSION_INTERNAL_H

#include "session/gizmo_session.h"

#include "eval/ik_pose.h"
#include "eval/motion_sampler.h"
#include "eval/pose_components.h"
#include "session/digest_sources.h"
#include "operators_next/viewport_scene.h"
#include "io/json_writer.h"

#include <cmath>
#include <cstdlib>
#include <cstring>

namespace mmdm {
namespace session {

namespace gizmo_session_detail {

Vec3 camera_forward(const CameraParameters &camera, float aspect);
std::string gesture_scope_note_text(bool the_gesture_rotates, std::size_t skipped, const std::string &why,
                                    std::size_t applied);
std::string gesture_scope_refusal_text(bool the_gesture_rotates, const std::string &why);
std::string gesture_skipped_text(bool the_gesture_rotates, const std::vector<GizmoSkippedBone> &skipped,
                                 const Vec3 &gesture_axis);
std::string matrix_json(const Mat4 &matrix);
std::string upload_evidence_json(const GizmoUploadEvidence &evidence);
Vec3 world_translation(const Mat4 &matrix);

}
}
}

#endif
