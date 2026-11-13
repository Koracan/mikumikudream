#pragma once

#include "core/edit_data.h"
#include "core/merkle.h"
#include "core/viewport_site.h"
#include "operators_next/answer.h"
#include "session/gizmo.h"
#include "session_next/gizmo_gesture.h"
#include "session_next/selection.h"
#include "session_next/undo.h"
#include "session_next/view.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace operators {

//   The pointer at one moment: where it stands, in which pixels, and how a click changes the selection. The pixels are
//   the call's own site and not a cell of any value: the same session may be asked by two differently sized canvases.
struct GestureAt {
    float px = 0.0f;
    float py = 0.0f;
    ViewportSite site;
    session::SelectMode mode = session::SelectMode::Replace;
};

//   A keyboard drag (G / R): no handle is hit first; whatever the selection names is the subject.
struct ModalDrag {
    session::GizmoHandleMode mode = session::GizmoHandleMode::Translate;
    session::GizmoDragSpec spec;
    float px = 0.0f;
    float py = 0.0f;
    ViewportSite site;
};

//   A pointer press: a plain pick when nothing is armed, or the drag whose spec the caller armed. The grab cells are
//   the ones a handle-first press reads, so the door that owns the keyboard decides them once.
struct GestureBegin {
    GestureAt at;
    bool drag_armed = false;
    session::GizmoDragSpec drag_spec;
    bool grab_armed = false;
    session::GizmoDragSpec grab_spec;
    session::GizmoHandleMode grab_mode = session::GizmoHandleMode::Translate;
};

//   What one gesture step did: the view it wrote, whether the store answered the step instead of computing it, and the
//   cells a reader names. A refusal is not an exception: the view it was handed is the view it hands back.
struct GestureStep {
    session::View view;
    bool ok = true;
    std::string problem;
    bool store_hit = false;
    std::size_t moved_bones = 0;
    std::string axis_name;
    float amount = 0.0f;
    bool snapped = false;
    std::string controller;
    bool moved_camera = false;
};

//   Which chain a grabbed IK bone would take over, and whether this frame can be taken over at all: the one place the
//   gesture and the ik_takeover call ask the same question.
struct TakeoverSubject {
    bool is_ik_bone = false;
    BoneIndex ik_bone = -1;
    bool ik_on_at_frame = false;
    bool is_graph_chain = false;
    std::size_t constraint = 0;
    std::string chain_token;
    std::string ik_off_message;
};

struct TakeoverRequest {
    std::size_t model = 0;
    std::string chain;
    FrameIndex frame = 0;
};

//   What one takeover wrote: the controller's own key on that frame, or the reason it wrote nothing. The controller's
//   key is the whole record of "this frame is IK driven"; no graph cell moves.
struct TakeoverStep {
    bool ok = false;
    bool refused = false;
    bool wrote_key = false;
    std::string problem;
    std::string controller;
    EditData edit;
    WriteAccount deltas;
    std::size_t moved_bones = 0;
};

//   The controller fold: the frames its controller keys drove, the pose each of those frames solved to, and the keys a
//   plain-FK replay needs so the picture does not move. The same fields the old timeline reported, named here because
//   the answer's text is written from them.
struct ControllerFold {
    bool ok = false;
    std::string problem;
    std::size_t constraints = 0;
    std::size_t driven_frames = 0;
    std::size_t folded_frames = 0;
    std::size_t solves = 0;
    std::size_t bone_keys = 0;
    std::size_t controller_keys = 0;
    std::size_t ik_switches = 0;
    std::vector<std::string> bones;
    std::vector<std::string> controllers;
    std::vector<std::string> ik_bones;
    float worst_residual = 0.0f;
    Vec3 requested_goal;
    float worst_requested_distance = 0.0f;
    std::size_t replay_samples = 0;
    float worst_replay = 0.0f;
    std::vector<std::string> skipped;
    EditData edit;
    WriteAccount deltas;
    bool changed = false;
};

//   The gizmo machine: the algorithms a gesture and the two calls that consume it are made of. It owns no value and
//   holds no cache: every cell it reads is one of the three values, and the answers it computes are the store's to keep
//   (the pose table, the gesture step). It is one per process, like the state and the store, and it is asked by the
//   operator layer, never by a front end.
class GizmoMachine {
  public:
    //   The pointer went down. Armed, the drag begins on what the click picked; a handle under the pointer is grabbed
    //   first when the grab is armed. Nothing is armed: this is a pick and only the selection moves.
    GestureStep the_gesture_begins(const GestureBegin &request, const EditData &edit, const session::View &view,
                                   const session::EditStack &history) const;
    //   A keyboard drag begins where the pointer stands: no handle, no pick, the selection is the subject.
    GestureStep the_gesture_begins_a_modal_drag(const ModalDrag &request, const EditData &edit,
                                                const session::View &view, const session::EditStack &history) const;
    //   The pointer moved while the drag is held: the drag math, the key-space conversion, the candidate pose, and the
    //   frame evaluated with that candidate.
    GestureStep the_gesture_moves(const GestureAt &request, const EditData &edit, const session::View &view,
                                  const session::EditStack &history) const;
    //   The pointer let go: the drag ends and the candidate stays where the drag put it, until Return writes it or Esc
    //   drops it.
    GestureStep the_gesture_ends(const GestureAt &request, const EditData &edit, const session::View &view,
                                 const session::EditStack &history) const;
    //   Esc: the drag and the candidate both go; no key is written.
    GestureStep the_gesture_is_cancelled(const EditData &edit, const session::View &view,
                                         const session::EditStack &history) const;

    //   A reading: which handle the pointer is over. It writes nothing, so asking does not move the gesture on.
    session::GizmoHandleHit the_handle_under_the_pointer(const GestureAt &request, const EditData &edit,
                                                         const session::View &view) const;
    //   A reading: the two families of handles, drawn where this frame puts them.
    session::GizmoHandleDrawing the_handles_to_draw(const GestureAt &request, const EditData &edit,
                                                    const session::View &view) const;

    //   Which chain one grabbed IK bone would take over, and why this frame cannot take it over when it cannot.
    TakeoverSubject the_takeover_subject_of(const EditData &edit, std::size_t model, const std::string &bone_name,
                                            FrameIndex frame) const;
    //   Take the frame over: the controller's own key, sampled at that frame. Nothing is written when the chain does
    //   not resolve, when this frame has that IK switched off, or when the controller already carries a key.
    TakeoverStep the_frame_is_taken_over(const TakeoverRequest &request, const EditData &edit,
                                         const session::View &view) const;

    //   Fold every controller-driven chain of one model into plain FK keys: the bone keys, the model's own IK switch
    //   keys the fold has to concede, and the controller keys it drops, all on one value. The written keys are replayed
    //   before they are handed out, so a fold that would not reproduce the solved pose writes nothing.
    ControllerFold the_controllers_are_collapsed(std::size_t model, const EditData &edit) const;
};

GizmoMachine &the_gizmo_machine();

}
}
