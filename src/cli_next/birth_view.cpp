#include "cli_next/birth_view.h"

namespace mmdm {
namespace cli {

session::View the_birth_view() {
    session::GizmoGesture gesture;
    gesture.site.width = kCanvasWidth;
    gesture.site.height = kCanvasHeight;
    return session::View(-1, session::Selection(), GestureOverride(), std::string(session::kPreviewExport), false,
                         EditorCamera(), session::AppViewFlags(), cpu_render::DisplayOptions(), false, false, gesture);
}

}
}
