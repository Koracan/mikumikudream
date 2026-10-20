#include "gui/window_op_dialect.h"

#include "session/app_session.h"
#include "session/gizmo.h"

#include <cstdlib>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

std::string quote_text(const std::string &text) { return std::string("'") + text + "'"; }

bool parse_float_text(const std::string &text, float *out) {
    if (text.empty())
        return false;
    char *end = nullptr;
    const double value = std::strtod(text.c_str(), &end);
    if (end == nullptr || *end != '\0')
        return false;
    *out = static_cast<float>(value);
    return true;
}

bool parse_double_text(const std::string &text, double *out) {
    if (text.empty())
        return false;
    char *end = nullptr;
    const double value = std::strtod(text.c_str(), &end);
    if (end == nullptr || *end != '\0')
        return false;
    *out = value;
    return true;
}

bool parse_int_text(const std::string &text, int *out) {
    if (text.empty())
        return false;
    char *end = nullptr;
    const long long value = std::strtoll(text.c_str(), &end, 10);
    if (end == nullptr || *end != '\0')
        return false;
    if (value < 0 || value > 1000000000LL)
        return false;
    *out = static_cast<int>(value);
    return true;
}

bool parse_signed_int_text(const std::string &text, int *out) {
    if (text.empty())
        return false;
    char *end = nullptr;
    const long long value = std::strtoll(text.c_str(), &end, 10);
    if (end == nullptr || *end != '\0')
        return false;
    if (value < -1000000000LL || value > 1000000000LL)
        return false;
    *out = static_cast<int>(value);
    return true;
}

std::vector<std::string> split_text(const std::string &text, char separator) {
    std::vector<std::string> parts;
    std::string current;
    for (char piece : text) {
        if (piece == separator) {
            parts.push_back(current);
            current.clear();
        } else {
            current.push_back(piece);
        }
    }
    parts.push_back(current);
    return parts;
}

const char *key_name_list() { return "g / r / x / y / z / escape / return / space"; }

bool known_key_name(const std::string &name) {
    const char *names[] = {"g", "r", "x", "y", "z", "escape", "return", "space"};
    for (const char *candidate : names) {
        if (name == candidate)
            return true;
    }
    return false;
}

}

std::string window_op_grammar() {
    return "trigger:<action stable name> | open-model:<path> | open-motion:<path> | open-project:<path> | "
           "save-project:<path> | export-baked-vmd:<path> | frame:<n> | undo | redo | select:<bone index> | "
           "pick:<px>,<py> | outline:<line number> | pose:<component>:<value> | keypose[:<bone name>[:<frame>]] | " +
           gizmo_drag_grab_syntax_text() +
           " | assemble | ledger | play:<tick count> | dump-bones:<path> | "
           "orbit:<dx>,<dy> | pan:<dx>,<dy> | zoom:<notches> | align-camera | pixel-of:<bone index> | "
           "view-mouse:press:<left|middle|right>[:shift] | view-mouse:move:<x>,<y> | "
           "view-mouse:release[:<button>] | view-mouse:wheel:<notches>[:<x>,<y>] | "
           "gizmo-mouse:press:<x>,<y> | gizmo-mouse:move:<x>,<y> | gizmo-mouse:release:<x>,<y> | "
           "key:<g|r|x|y|z|escape|return|space> | "
           "display:<gizmo|grid|axes>=<on|off>[,<one of those>=<on|off>] | "
           "console:<python code> | close-window";
}

bool parse_window_op(const std::string &text, WindowOp *op, std::string *error) {
    *op = WindowOp{};
    op->text = text;
    const std::size_t colon = text.find(':');
    const std::string head = colon == std::string::npos ? text : text.substr(0, colon);
    const std::string tail = colon == std::string::npos ? std::string() : text.substr(colon + 1);
    const auto fail = [&](const std::string &why) {
        if (error != nullptr) {
            *error = "op " + quote_text(text) + " is not recognised:" + why + ". Syntax:" + window_op_grammar();
        }
        return false;
    };

    if (head == "trigger") {
        if (tail.empty())
            return fail("trigger must be followed by an ACTION STABLE NAME (not the display text)");
        if (find_app_action(tail) == nullptr && find_panel_toggle(tail) == nullptr) {
            std::string names;
            for (const AppAction &action : app_actions()) {
                if (!names.empty())
                    names += ", ";
                names += action.name;
            }
            for (const PanelToggle &toggle : panel_toggles()) {
                if (!names.empty())
                    names += ", ";
                names += toggle.name;
            }
            return fail("the action stable name " + quote_text(tail) +
                        " is not in the action list (app_actions()) nor in the panel toggles"
                        " (panel_toggles()); the list is:" +
                        names);
        }
        op->kind = WindowOpKind::Trigger;
        op->name = tail;
        return true;
    }
    if (head == "open-model" || head == "open-motion" || head == "open-project" || head == "save-project" ||
        head == "export-baked-vmd") {
        if (colon == std::string::npos) {
            return fail(head + " must be followed by a ':' (the path may be EMPTY = open the file dialog)");
        }
        if (head == "open-model")
            op->kind = WindowOpKind::OpenModel;
        else if (head == "open-motion")
            op->kind = WindowOpKind::OpenMotion;
        else if (head == "open-project")
            op->kind = WindowOpKind::OpenProject;
        else if (head == "save-project")
            op->kind = WindowOpKind::SaveProject;
        else
            op->kind = WindowOpKind::ExportBakedVmd;
        op->path = tail;
        return true;
    }
    if (head == "frame") {
        int frame = 0;
        if (!parse_int_text(tail, &frame))
            return fail("frame wants a non-negative decimal integer (got " + quote_text(tail) + ")");
        op->kind = WindowOpKind::SetFrame;
        op->frame = frame;
        return true;
    }
    if (head == "select") {
        int bone = 0;
        if (!parse_int_text(tail, &bone))
            return fail("select wants a non-negative decimal index (got " + quote_text(tail) + ")");
        op->kind = WindowOpKind::SelectBone;
        op->bone = bone;
        return true;
    }
    if (head == "pick") {
        const std::size_t comma = tail.find(',');
        float px = 0.0f, py = 0.0f;
        if (comma == std::string::npos || !parse_float_text(tail.substr(0, comma), &px) ||
            !parse_float_text(tail.substr(comma + 1), &py)) {
            return fail(
                "pick wants two pixel numbers: pick:<px>,<py> (the same coordinate system as the viewport widget: origin top left, y downwards;"
                " got " +
                quote_text(tail) + ")");
        }
        op->kind = WindowOpKind::Pick;
        op->px = px;
        op->py = py;
        return true;
    }
    if (head == "outline") {
        int row = 0;
        if (!parse_int_text(tail, &row)) {
            return fail("outline wants a non-negative decimal line number (got " + quote_text(tail) + ")");
        }
        op->kind = WindowOpKind::OutlineRow;
        op->row = row;
        return true;
    }
    if (head == "pose") {
        const std::size_t second = tail.find(':');
        if (second == std::string::npos) {
            return fail(
                "pose wants two parts: pose:<component>:<value> (the components are listed by pose_component_decls() in eval/pose_components.h,"
                " got " +
                quote_text(tail) + ")");
        }
        const std::string component = tail.substr(0, second);
        const std::string value_text = tail.substr(second + 1);
        double value = 0.0;
        if (!parse_double_text(value_text, &value)) {
            return fail("the pose value wants a decimal number (got " + quote_text(value_text) + ")");
        }
        op->kind = WindowOpKind::Pose;
        op->component = component;
        op->value = value;
        return true;
    }
    if (head == "dump-bones") {
        if (tail.empty()) {
            return fail("dump-bones wants a PRODUCT PATH: dump-bones:<path> (not one byte was written)");
        }
        op->kind = WindowOpKind::DumpBones;
        op->path = tail;
        return true;
    }
    if (head == "display") {
        op->kind = WindowOpKind::Display;
        for (const std::string &piece : split_text(tail, ',')) {
            const std::size_t equals = piece.find('=');
            const std::string name = equals == std::string::npos ? std::string() : piece.substr(0, equals);
            const std::string value = equals == std::string::npos ? std::string() : piece.substr(equals + 1);
            if (name.empty() || (value != "on" && value != "off")) {
                return fail("display wants name=on / name=off pairs (the names are gizmo, grid, axes); got " +
                            quote_text(piece));
            }
            op->switches.push_back(std::make_pair(name, value));
        }
        if (op->switches.empty()) {
            return fail("display must name at least one switch (gizmo / grid / axes): a call that changes nothing"
                        " is refused by the session's own row");
        }
        return true;
    }
    if (head == "console") {
        if (tail.empty()) {
            return fail(
                "console must be followed by a piece of Python: console:<code> (the code goes to that executor unchanged)");
        }
        op->kind = WindowOpKind::Console;
        op->code = tail;
        return true;
    }
    if (head == "keypose") {
        op->kind = WindowOpKind::KeyPose;
        op->frame = -1;
        op->name.clear();
        if (colon != std::string::npos && !tail.empty()) {
            const std::size_t second = tail.find(':');
            op->name = second == std::string::npos ? tail : tail.substr(0, second);
            if (second != std::string::npos) {
                int frame = 0;
                if (!parse_int_text(tail.substr(second + 1), &frame)) {
                    return fail("the keypose frame wants a non-negative decimal number (got " +
                                quote_text(tail.substr(second + 1)) + ")");
                }
                op->frame = frame;
            }
        }
        return true;
    }
    if (head == "drag" || head == "grab") {
        GizmoOp gizmo;
        std::string gizmo_error;
        if (!parse_gizmo_op(text, &gizmo, &gizmo_error))
            return fail(gizmo_error);
        if (gizmo.kind != GizmoOp::Kind::Drag && gizmo.kind != GizmoOp::Kind::Grab) {
            return fail("the window mouse path only accepts drag: / grab: (" + quote_text(head) +
                        " parsed to neither of them)");
        }
        op->kind = WindowOpKind::Mouse;
        op->gizmo = gizmo;
        return true;
    }
    if (colon == std::string::npos && head == "undo") {
        op->kind = WindowOpKind::Undo;
        return true;
    }
    if (colon == std::string::npos && head == "redo") {
        op->kind = WindowOpKind::Redo;
        return true;
    }
    if (colon == std::string::npos && head == "assemble") {
        op->kind = WindowOpKind::Assemble;
        return true;
    }
    if (colon == std::string::npos && head == "ledger") {
        op->kind = WindowOpKind::ViewportLedger;
        return true;
    }
    if (head == "orbit" || head == "pan") {
        const std::size_t comma = tail.find(',');
        float dx = 0.0f, dy = 0.0f;
        if (comma == std::string::npos || !parse_float_text(tail.substr(0, comma), &dx) ||
            !parse_float_text(tail.substr(comma + 1), &dy)) {
            return fail(head + " wants two PIXEL deltas:" + head + ":<dx>,<dy> (they may be negative; got " +
                        quote_text(tail) + ")");
        }
        op->kind = head == "orbit" ? WindowOpKind::Orbit : WindowOpKind::Pan;
        op->dx = dx;
        op->dy = dy;
        return true;
    }
    if (head == "zoom") {
        int steps = 0;
        if (!parse_signed_int_text(tail, &steps)) {
            return fail("zoom wants a decimal NOTCH COUNT: zoom:<notches> (positive = scroll up = dolly in; got " +
                        quote_text(tail) + ")");
        }
        if (steps == 0) {
            return fail(
                "zoom:0 is a NO-OP and is not accepted (it would make the [NAV] line look like it dollied while not a single number of the camera moved):"
                " zoom:<-n> or zoom:<n>");
        }
        op->kind = WindowOpKind::Zoom;
        op->steps = steps;
        return true;
    }
    if (colon == std::string::npos && head == "align-camera") {
        op->kind = WindowOpKind::AlignCamera;
        return true;
    }
    if (colon == std::string::npos && head == "close-window") {
        op->kind = WindowOpKind::CloseWindow;
        return true;
    }
    if (head == "pixel-of") {
        int bone = 0;
        if (!parse_int_text(tail, &bone)) {
            return fail("pixel-of wants a non-negative bone index: pixel-of:<bone index> (got " + quote_text(tail) +
                        ")");
        }
        op->kind = WindowOpKind::PixelOf;
        op->bone = bone;
        return true;
    }
    if (head == "view-mouse") {
        const std::size_t second = tail.find(':');
        const std::string phase = second == std::string::npos ? tail : tail.substr(0, second);
        const std::string rest = second == std::string::npos ? std::string() : tail.substr(second + 1);
        if (phase == "press") {
            const std::vector<std::string> parts = split_text(rest, ':');
            const std::string button = parts.empty() ? std::string() : parts.front();
            if (button != "left" && button != "middle" && button != "right") {
                return fail("the button of view-mouse:press must be left / middle / right (got " + quote_text(button) +
                            ")");
            }
            bool shift = false;
            bool has_position = false;
            float px = 0.0f;
            float py = 0.0f;
            for (std::size_t k = 1; k < parts.size(); ++k) {
                const std::string &piece = parts[k];
                if (piece == "shift") {
                    shift = true;
                    continue;
                }
                const std::size_t comma = piece.find(',');
                if (comma != std::string::npos && parse_float_text(piece.substr(0, comma), &px) &&
                    parse_float_text(piece.substr(comma + 1), &py)) {
                    has_position = true;
                    continue;
                }
                return fail(
                    "after view-mouse:press:<button> only an optional ':shift' and an optional ':<x>,<y>' are accepted"
                    " (got " +
                    quote_text(piece) + ")");
            }
            op->view_mouse.phase = ViewPointerPhase::Press;
            op->view_mouse.button = button == "left"     ? ViewPointerButton::Left
                                    : button == "middle" ? ViewPointerButton::Middle
                                                         : ViewPointerButton::Right;
            op->view_mouse.shift = shift;
            op->view_mouse.x = has_position ? px : 0.0f;
            op->view_mouse.y = has_position ? py : 0.0f;
            op->kind = WindowOpKind::ViewMouse;
            return true;
        }
        if (phase == "move") {
            const std::size_t comma = rest.find(',');
            float px = 0.0f, py = 0.0f;
            if (comma == std::string::npos || !parse_float_text(rest.substr(0, comma), &px) ||
                !parse_float_text(rest.substr(comma + 1), &py)) {
                return fail("view-mouse:move wants pixels: view-mouse:move:<x>,<y> (got " + quote_text(rest) + ")");
            }
            op->view_mouse.phase = ViewPointerPhase::Drag;
            op->view_mouse.button = ViewPointerButton::Middle;
            op->view_mouse.x = px;
            op->view_mouse.y = py;
            op->kind = WindowOpKind::ViewMouse;
            return true;
        }
        if (phase == "release") {
            ViewPointerButton button = ViewPointerButton::Middle;
            if (!rest.empty()) {
                if (rest == "left")
                    button = ViewPointerButton::Left;
                else if (rest == "middle")
                    button = ViewPointerButton::Middle;
                else if (rest == "right")
                    button = ViewPointerButton::Right;
                else
                    return fail("the button of view-mouse:release must be left / middle / right (got " +
                                quote_text(rest) + ")");
            }
            op->view_mouse.phase = ViewPointerPhase::Release;
            op->view_mouse.button = button;
            op->kind = WindowOpKind::ViewMouse;
            return true;
        }
        if (phase == "wheel") {
            const std::vector<std::string> parts = split_text(rest, ':');
            int steps = 0;
            if (parts.empty() || !parse_signed_int_text(parts.front(), &steps) || steps == 0) {
                return fail("view-mouse:wheel wants a NON-ZERO notch count: view-mouse:wheel:<notches>[:<x>,<y>]"
                            " (got " +
                            quote_text(rest) + ")");
            }
            op->view_mouse.phase = ViewPointerPhase::Wheel;
            op->view_mouse.button = ViewPointerButton::Other;
            op->view_mouse.steps = steps;
            if (parts.size() > 1) {
                if (parts.size() > 2) {
                    return fail("view-mouse:wheel:<notches>[:<x>,<y>] takes exactly two parts (got " +
                                quote_text(rest) + ")");
                }
                const std::string &pair = parts[1];
                const std::size_t comma = pair.find(',');
                float px = 0.0f, py = 0.0f;
                if (comma == std::string::npos || !parse_float_text(pair.substr(0, comma), &px) ||
                    !parse_float_text(pair.substr(comma + 1), &py)) {
                    return fail(
                        "the position of view-mouse:wheel wants two numbers: view-mouse:wheel:<notches>:<x>,<y> (got " +
                        quote_text(rest) + ")");
                }
                op->view_mouse.x = px;
                op->view_mouse.y = py;
            }
            op->kind = WindowOpKind::ViewMouse;
            return true;
        }
        return fail("the first part of view-mouse must be press / move / release / wheel (got " + quote_text(phase) +
                    ")");
    }
    if (head == "gizmo-mouse") {
        const std::size_t colon2 = tail.find(':');
        const std::string phase = colon2 == std::string::npos ? tail : tail.substr(0, colon2);
        const std::string rest = colon2 == std::string::npos ? std::string() : tail.substr(colon2 + 1);
        if (phase != "press" && phase != "move" && phase != "release") {
            return fail("the first part of gizmo-mouse must be press / move / release (got " + quote_text(phase) + ")");
        }
        const std::size_t comma = rest.find(',');
        float px = 0.0f, py = 0.0f;
        if (comma == std::string::npos || !parse_float_text(rest.substr(0, comma), &px) ||
            !parse_float_text(rest.substr(comma + 1), &py)) {
            return fail("gizmo-mouse wants the pixel after the phase: gizmo-mouse:<press|move|release>:<x>,<y> (got " +
                        quote_text(rest) + ")");
        }
        op->view_mouse.phase = phase == "press"  ? ViewPointerPhase::Press
                               : phase == "move" ? ViewPointerPhase::Drag
                                                 : ViewPointerPhase::Release;
        op->view_mouse.button = ViewPointerButton::Left;
        op->view_mouse.x = px;
        op->view_mouse.y = py;
        op->kind = WindowOpKind::GizmoMouse;
        return true;
    }
    if (head == "key") {
        if (!known_key_name(tail)) {
            return fail("key wants one of " + std::string(key_name_list()) + " (got " + quote_text(tail) + ")");
        }
        op->kind = WindowOpKind::Key;
        op->key_name = tail;
        return true;
    }
    if (head == "play") {
        int count = 0;
        if (!parse_int_text(tail, &count) || count <= 0) {
            return fail("play wants a POSITIVE tick count: play:<n> (got " + quote_text(tail) + ")");
        }
        op->kind = WindowOpKind::Play;
        op->count = count;
        return true;
    }
    return fail("only these prefixes are accepted");
}
}
}
