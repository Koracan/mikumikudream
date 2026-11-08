#include "session/view_write.h"

namespace mmdm {
namespace session {

View write_the_cursor(const View &old, FrameIndex frame) {
    return View(frame, old.selection(), old.gesture(), old.preview(), old.display(), old.attached(),
                old.editor_camera());
}

View write_the_selection(const View &old, const Selection &selection) {
    return View(old.cursor(), selection, old.gesture(), old.preview(), old.display(), old.attached(),
                old.editor_camera());
}

View write_the_gesture(const View &old, const GestureValue &gesture) {
    return View(old.cursor(), old.selection(), gesture, old.preview(), old.display(), old.attached(),
                old.editor_camera());
}

View write_the_preview(const View &old, const std::string &preview) {
    return View(old.cursor(), old.selection(), old.gesture(), preview, old.display(), old.attached(),
                old.editor_camera());
}

View write_the_display(const View &old, const DisplaySwitches &display) {
    return View(old.cursor(), old.selection(), old.gesture(), old.preview(), display, old.attached(),
                old.editor_camera());
}

View write_the_view_attachment(const View &old, bool attached) {
    return View(old.cursor(), old.selection(), old.gesture(), old.preview(), old.display(), attached,
                old.editor_camera());
}

View write_the_editor_camera(const View &old, const EditorCamera &camera) {
    return View(old.cursor(), old.selection(), old.gesture(), old.preview(), old.display(), old.attached(), camera);
}

}
}
