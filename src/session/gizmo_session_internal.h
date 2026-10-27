#if !defined(MMDM_SESSION_LIBRARY)
#error "session/gizmo_session_internal.h is internal to the session library: only the session library may include it"
#endif
#ifndef MMDM_SESSION_GIZMO_SESSION_INTERNAL_H
#define MMDM_SESSION_GIZMO_SESSION_INTERNAL_H

#include "session/gizmo_session.h"

#include "eval/ik_pose.h"
#include "eval/ik_takeover.h"
#include "eval/motion_sampler.h"
#include "eval/pose_components.h"
#include "session/digest_sources.h"
#include "session/viewport_scene.h"
#include "io/json_writer.h"
#include "operators/registry.h"

#include <cmath>
#include <cstdlib>
#include <cstring>

namespace mmdm {
namespace gui {

namespace gizmo_session_detail {

Vec3 camera_forward(const CameraParameters &camera, float aspect);
const std::vector<ModelEvaluation> &edit_pose_pass(TimelineSession &session);
bool env_bool(const char *name, bool *out);
std::string float_text(float value);
std::string gesture_scope_note_text(bool the_gesture_rotates, std::size_t skipped, const std::string &why,
                                    std::size_t applied);
std::string gesture_scope_refusal_text(bool the_gesture_rotates, const std::string &why);
std::string gesture_skipped_text(bool the_gesture_rotates, const std::vector<GizmoSkippedBone> &skipped,
                                 const Vec3 &gesture_axis);
Quat key_space_rotation(const BonePose &pose);
Vec3 key_space_translation(const BonePose &pose);
std::string matrix_json(const Mat4 &matrix);
std::string physics_driven_refusal_text(const DeformSkeleton &skeleton, BoneIndex bone, FrameIndex frame);
Vec3 rest_local_translation(const DeformSkeleton &skeleton, BoneIndex index);
std::string rotate_handle_refusal_text(const DeformSkeleton &skeleton, BoneIndex bone, FrameIndex frame);
std::vector<std::string> split(const std::string &text, char separator);
std::string upload_evidence_json(const GizmoUploadEvidence &evidence);
std::string vec3_values_to_text(const Vec3 &value);
Vec3 world_translation(const Mat4 &matrix);

}
}
}

#endif
