#pragma once

import mmdm.types;
#include "session/gizmo.h"
#include "session/view.h"

#include <string>

namespace mmdm {
namespace session {

//   The view's write doors: pure functions from the old view and one edit to the new view. A view write has no
//   delta: nothing here enters an undo history and nothing here enters a project file.

//   The view a session is born with: a front end with a real window stands on the real-time preview, draws its frames
//   with the gpu renderer and starts at the frame the edit data starts on; a front end with no window is the export rule
//   and the cpu raster. The three defaults are here and nowhere else, so the window and the command line are born the
//   same way.
View birth_view(FrameIndex start_frame, bool a_real_window);

View write_cursor(const View &old, FrameIndex frame);
View write_selection(const View &old, const Selection &selection);
//   An empty candidate is how a candidate is dropped: the value carries its own frame and model, so a cursor or a
//   model that moved on has already dropped it without anyone writing anything.
View write_candidate(const View &old, const GestureOverride &candidate);
void write_candidate_bytes(CanonicalBytes &out, const GestureOverride &candidate);
//   The gesture the pointer is in the middle of. It is a cell of the view like any other, so a step of it is a
//   whole view: the picture key that says which picture the gesture drew is derived from the cell, never behind it.
View write_gesture(const View &old, const GizmoGesture &gesture);
View write_preview(const View &old, const std::string &preview);
View write_view_attachment(const View &old, bool attached);
View write_editor_camera(const View &old, const EditorCamera &camera);
View write_panels(const View &old, const AppViewFlags &panels);
View write_display(const View &old, const cpu_render::DisplayOptions &display, bool overlay);
//   The play switch: whether the beat walks the timeline. It changes what this session does next, not the bytes of
//   any frame, so it is a cell of the view and of nothing else.
View write_playback(const View &old, bool playing);
//   The renderer the frames of this run are drawn with. The viewport keeps drawing with its own device; what this cell
//   decides is the renderer render_frame draws with when the call names none.
View write_render_device(const View &old, const std::string &device);
//   The framing handed back to the editor camera: the camera candidate is dropped and the camera that takes over
//   is the one the caller sampled, in one value.
View write_framing_handed_back(const View &old, const EditorCamera &camera);

//   The key set after one click: the clicked cell and the block a shift click lays from the anchor, under the same
//   three modes the row selection speaks. The anchor becomes the clicked cell, so the next range starts where this
//   one ended. Order is the pick order, once each, and the clicked key is the main one (the last).
Selection selection_after_a_key_click(const Selection &old, const SelectedKey &clicked,
                                      const std::vector<SelectedKey> &range, values::SelectMode mode, bool extend);

//   The key set after a block of one row's keys, taken in the frame order the block comes in: the set the same clicks
//   would leave, once instead of once per key. Frames the set already holds move to the main place and are not doubled.
Selection selection_after_a_key_block(const Selection &old, const values::RowIdentity &row,
                                      const std::vector<FrameIndex> &frames, values::SelectMode mode);

//   The selection after one click, as a function of the selection before it: a click names a bone, a controller, a
//   morph or the scene camera, and the mode says whether it replaces the set, joins it or leaves it.
Selection selection_after_a_bone_click(const Selection &old, BoneIndex bone, values::SelectMode mode);
Selection selection_after_a_controller_click(const Selection &old, const std::string &name, values::SelectMode mode);
Selection selection_after_a_morph_click(const Selection &old, const std::string &name, values::SelectMode mode);
Selection selection_after_a_camera_click(const Selection &old, values::SelectMode mode);
//   The selection cleared, on the model it already stood on: the reorder door lands here.
Selection selection_cleared(const Selection &old);
//   The key set and the anchor it extends from, both gone: the keys are one cell of the selection and this is the
//   door that empties it. Every other mark of the selection - the bones, the controller, the morphs, the camera, the
//   model it stands on - is left as it is.
Selection keys_cleared(const Selection &old);

//   A click on nothing: the bones, the controller and the scene camera go; the morphs and the model stay.
Selection selection_without_its_marks(const Selection &old);
//   The selection standing on another model: bones belong to one model, so the set goes with the model it named.
Selection selection_on_model(const Selection &old, int model_identity);

}
}
