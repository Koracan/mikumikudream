#pragma once

#include "core/edit_data.h"
#include "core/model_asset.h"
#include "core/viewport_site.h"
#include "eval/skeleton_evaluator.h"
#include "session/gizmo.h"
#include "session_next/gizmo_gesture.h"
#include "session/scene_camera.h"
#include "session_next/selection.h"
#include "session_next/view.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace operators {
namespace gizmo_detail {

//   The frame this gesture stands on: its own cell when it landed on one, the frame the document recorded otherwise,
//   and the session's own frame when neither says anything. It reads the view and not a counter, so a gesture that
//   moves with the cursor cannot fall behind it.
FrameIndex the_frame_the_gesture_stands_on(const EditData &edit, const session::View &view);

//   The scene camera's framing at one frame, with the candidate a gesture holds laid over the track: one answer for
//   the assembly, the picking and the gizmo, so a held candidate and the keys never part company here.
session::SceneCamera the_scene_camera_at(const EditData &edit, const session::View &view, FrameIndex frame);

//   The camera this viewport looks through: the scene camera while the view is attached to it or the editor camera is
//   not the one in use, the editor camera otherwise.
session::SceneCamera the_camera_the_viewport_looks_through(const EditData &edit, const session::View &view,
                                                           FrameIndex frame);

//   The evaluator that holds this frame, asked for it: the pose is a store cell, so asking twice is one comparison.
const SkeletonEvaluator &the_machine_at(const EditData &edit, const session::View &view, FrameIndex frame);
//   The pose before write-back: the animated value the gesture writes into (physics drives a bone after this half).
const std::vector<ModelEvaluation> &the_pose_before_write_back(const EditData &edit, const session::View &view,
                                                               FrameIndex frame);
std::size_t the_model_the_selection_stands_on(const EditData &edit, const session::View &view);
const ModelAsset *the_standing_asset(const EditData &edit, const session::View &view);

//   The parent bone's world rotation on this frame: a root bone's parent chain is the model instance transform, read
//   back out of the bone's own world and local matrices instead of a second instance matrix built here.
Quat the_parent_world_rotation(const EditData &edit, const session::View &view, FrameIndex frame, BoneIndex bone);

bool the_pixel_ray(const EditData &edit, const session::View &view, FrameIndex frame, float px, float py,
                   session::Ray *out, std::string *error);

Vec3 the_world_translation(const Mat4 &matrix);
std::string the_transform_text(const Mat4 &matrix);

//   Which families are drawn: one only when at least one selected bone can carry it. A controller is not a bone and
//   holds neither permission bit, so a selected controller draws both.
session::GizmoHandleFamilyReading the_families_to_draw(const EditData &edit, const session::View &view);

//   The request both the drawn handles and the hit test read: the pivot this frame puts the selection on, the local
//   axes' basis, and the pixels the call named. One request, so drawing and hitting cannot drift apart.
bool the_hit_request_of(const EditData &edit, const session::View &view, FrameIndex frame, const ViewportSite &site,
                        session::GizmoHandleMode mode, session::GizmoHitRequest *out, std::string *error);

//   The screen geometry of one family: the request says where the pivot stands this frame and which space the local
//   axes are read in, and the one geometry function turns that into pixels.
session::GizmoHandleGeometry the_handle_geometry_of(const EditData &edit, const session::View &view, FrameIndex frame,
                                                    const ViewportSite &site, session::GizmoHandleMode mode);

//   The gesture a pointer or a key gave up on: the drag cells go and the rest of the cell (the frame it stands on, the
//   pixels it was opened on, the grab it was armed with) stays where it was. One answer for every door that lets a
//   drag go.
session::GizmoGesture the_gesture_after_the_drag_let_go(const session::GizmoGesture &gesture);

//   The key a gesture step is answered by: the stable inputs of the held drag, the frame and the pointer. It is not the
//   view's identity: the step writes the view, so the identity a replay asks with has already moved; and it is not the
//   gesture's output cells, which are what this key computes.
Identity the_drag_key_of(const session::GizmoGesture &gesture, const session::View &view, float px, float py);

}
}
}
