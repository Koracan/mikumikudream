#pragma once

#include "session/edit_data.h"
#include "core/model_asset.h"
#include "core/viewport_site.h"
#include "eval/skeleton_evaluator.h"
#include "session/gizmo.h"
#include "session/gizmo_gesture.h"
#include "operators/scene_camera.h"
#include "session/selection.h"
#include "session/view.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace operators {
namespace gizmo_detail {

//   The frame this gesture stands on: its own cell when it landed on one, the frame the edit data recorded otherwise,
//   and the session's own frame when neither says anything. It reads the view and not a counter, so a gesture that
//   moves with the cursor cannot fall behind it.
FrameIndex frame_gesture_stands_on(const EditData &edit, const session::View &view);

//   The evaluator that holds this frame, asked for it: the pose is a store cell, so asking twice is one comparison.
const SkeletonEvaluator &machine_at(const EditData &edit, const session::View &view, FrameIndex frame);
//   The pose before write-back: the animated value the gesture writes into (physics drives a bone after this half).
const std::vector<ModelEvaluation> &pose_before_write_back(const EditData &edit, const session::View &view,
                                                           FrameIndex frame);
std::size_t model_selection_stands_on(const EditData &edit, const session::View &view);
const ModelAsset *standing_asset(const EditData &edit, const session::View &view);

//   The rotation of the world this bone is measured in on this frame: the bone it hangs on when it hangs on one of
//   another model's, its own parent otherwise. A root bone has no parent bone, so the rotation above it is read back out
//   of that bone's own world and local matrices instead of a second matrix built here.
Quat parent_world_rotation(const EditData &edit, const session::View &view, FrameIndex frame, BoneIndex bone);

//   The local space of one bone: its current pose rotation read together with the PMX local axes it wrote down,
//   never its parent's orientation.
Quat bone_local_basis(const Bone &bone, const Quat &bone_world_rotation);
Quat local_basis_of(const EditData &edit, const session::View &view, FrameIndex frame, BoneIndex bone);

//   The ray one pointer pixel casts: the pixels are the call's own (the widget that asked, or the pair a script
//   named), because a session may be asked by two differently sized canvases in the same breath.
bool pixel_ray(const EditData &edit, const session::View &view, const ViewportSite &site, FrameIndex frame, float px,
               float py, session::Ray *out, std::string *error);

Vec3 world_translation(const Mat4 &matrix);
std::string transform_text(const Mat4 &matrix);

//   Which families are drawn: one only when at least one selected bone can carry it. A controller is not a bone and
//   holds neither permission bit, so a selected controller draws both.
values::GizmoHandleFamilyReading families_to_draw(const EditData &edit, const session::View &view);

//   The request both the drawn handles and the hit test read: the pivot this frame puts the selection on, the local
//   axes' basis, and the pixels the call named. One request, so drawing and hitting cannot drift apart.
bool hit_request_of(const EditData &edit, const session::View &view, FrameIndex frame, const ViewportSite &site,
                    values::GizmoHandleMode mode, values::GizmoHitRequest *out, std::string *error);

//   The screen geometry of one family: the request says where the pivot stands this frame and which space the local
//   axes are read in, and the one geometry function turns that into pixels.
values::GizmoHandleGeometry handle_geometry_of(const EditData &edit, const session::View &view, FrameIndex frame,
                                               const ViewportSite &site, values::GizmoHandleMode mode);

//   The gesture a pointer or a key gave up on: the drag cells go and the rest of the cell (the frame it stands on, the
//   pixels it was opened on, the grab it was armed with) stays where it was. One answer for every door that lets a
//   drag go.
session::GizmoGesture gesture_after_drag_let_go(const session::GizmoGesture &gesture);

//   The key a gesture step is answered by: the stable inputs of the held drag, the frame and the pointer. It is not the
//   view's identity: the step writes the view, so the identity a replay asks with has already moved; and it is not the
//   gesture's output cells, which are what this key computes.
Identity drag_key_of(const session::GizmoGesture &gesture, const session::View &view, const ViewportSite &site,
                     float px, float py);

}
}
}
