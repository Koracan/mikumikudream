#pragma once

#include "session/view.h"

#include <string>

namespace mmdm {
namespace session {

//   The view's write doors: pure functions from the old view and one edit to the new view. A view write has no
//   delta: nothing here enters an undo history and nothing here enters a project file.

View write_the_cursor(const View &old, FrameIndex frame);
View write_the_selection(const View &old, const Selection &selection);
//   An empty candidate is how a candidate is dropped: the value carries its own frame and model, so a cursor or a
//   model that moved on has already dropped it without anyone writing anything.
View write_the_gesture(const View &old, const GestureValue &gesture);
View write_the_preview(const View &old, const std::string &preview);
View write_the_display(const View &old, const DisplaySwitches &display);
View write_the_view_attachment(const View &old, bool attached);
View write_the_editor_camera(const View &old, const EditorCamera &camera);

}
}
