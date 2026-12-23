#pragma once

#include "session/edit_data.h"
#include "core/merkle.h"
#include "core/viewport_site.h"
#include "operators/answer.h"
#include "session/gizmo.h"
#include "session/gizmo_gesture.h"
#include "session/selection.h"
#include "session/undo.h"
#include "session/view.h"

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
    values::SelectMode mode = values::SelectMode::Replace;
    bool shift = false;
    bool ctrl = false;
    bool alt = false;
};

//   A keyboard drag (G / R): no handle is hit first; whatever the selection names is the subject.
struct ModalDrag {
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
    values::GizmoHandleMode grab_mode = values::GizmoHandleMode::Translate;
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
    values::GizmoFeedback feedback;
};

class GizmoMachine {
  public:
    //   The pointer went down. Armed, the drag begins on what the click picked; a handle under the pointer is grabbed
    //   first when the grab is armed. Nothing is armed: this is a pick and only the selection moves.
    GestureStep gesture_begins(const GestureBegin &request, const EditData &edit, const session::View &view,
                               const session::EditStack &history) const;
    //   A keyboard drag begins where the pointer stands: no handle, no pick, the selection is the subject.
    GestureStep gesture_begins_a_modal_drag(const ModalDrag &request, const EditData &edit, const session::View &view,
                                            const session::EditStack &history) const;
    //   The pointer moved while the drag is held: the drag math, the key-space conversion, the candidate pose, and the
    //   frame evaluated with that candidate.
    GestureStep gesture_moves(const GestureAt &request, const EditData &edit, const session::View &view,
                              const session::EditStack &history) const;
    //   The pointer let go: the drag ends and the candidate stays where the drag put it, until Return writes it or Esc
    //   drops it.
    GestureStep gesture_ends(const GestureAt &request, const EditData &edit, const session::View &view,
                             const session::EditStack &history) const;
    //   Esc: the drag and the candidate both go; no key is written.
    GestureStep gesture_is_cancelled(const EditData &edit, const session::View &view,
                                     const session::EditStack &history) const;
    //   A G / R axis key or an exclusion key changes the running modal drag in place: the snapshot it started on stays
    //   and the original motion is read again along the new axis, space or constraint.
    GestureStep gesture_reconstrains_modal(const ModalDrag &request, const EditData &edit, const session::View &view,
                                           const session::EditStack &history) const;
    //   One typing key (a digit, the point, a sign or backspace) edits the number the running drag previews.
    GestureStep gesture_types_a_key(const std::string &token, const EditData &edit, const session::View &view,
                                    const session::EditStack &history) const;

    //   A reading: which handle the pointer is over. It writes nothing, so asking does not move the gesture on.
    values::GizmoHandleHit handle_under_pointer(const GestureAt &request, const EditData &edit,
                                                const session::View &view) const;
};

GizmoMachine &gizmo_machine();

}
}
