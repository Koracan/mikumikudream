#pragma once

#include "session/editor_camera.h"
#include "session/gizmo_session.h"

#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace gui {

enum class WindowOpKind {
    Trigger,
    OpenModel,
    OpenMotion,
    OpenProject,
    SaveProject,
    SetFrame,
    Undo,
    Redo,
    SelectBone,
    Pick,
    OutlineRow,
    Pose,
    KeyPose,
    Mouse,
    Assemble,
    ViewportLedger,
    Play,
    ExportBakedVmd,
    DumpBones,
    CloseWindow,
    Console,
    Orbit,
    Pan,
    Zoom,
    AlignCamera,
    PixelOf,
    ViewMouse,
    GizmoMouse,
    Key,
    Display
};

struct WindowOp {
    WindowOpKind kind = WindowOpKind::Trigger;
    std::string text;
    std::string name;
    std::string path;
    int frame = 0;
    int bone = -1;
    float px = 0.0f, py = 0.0f;
    int row = -1;
    int count = 0;
    std::string component;
    double value = 0.0;
    GizmoOp gizmo;
    std::string code;
    std::vector<std::pair<std::string, std::string>> switches;
    float dx = 0.0f;
    float dy = 0.0f;
    int steps = 0;
    ViewNavigationEvent view_mouse;
    std::string key_name;
};

bool parse_window_op(const std::string &text, WindowOp *op, std::string *error);
std::string window_op_grammar();

}
}
