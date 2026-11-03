#include "gui/interface_input_operators.h"

#include "eval/camera_components.h"
#include "gui/interface_layer_operators.h"
#include "gui/keymap.h"
#include "gui/session_executor.h"
#include "gui/shell.h"
#include "gui/structure_menu.h"
#include "gui/structure_view.h"
#include "gui/time_view.h"
#include "gui/viewport.h"
#include "session/row_model.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QEventLoop>
#include <QtCore/QString>
#include <QtGui/QAction>
#include <QtGui/QKeyEvent>

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <utility>
#include <vector>

#include "core/switch.h"
#include "io/json_writer.h"
#include "operators/interaction_context.h"
#include "operators/registry.h"
#include "eval/pose_components.h"
#include "session/app_session.h"
#include "session/editor_camera.h"

namespace mmdm {
namespace gui {
namespace {

std::string joined_names(const std::vector<std::string> &names, const char *separator) {
    std::string out;
    for (const std::string &name : names) {
        if (!out.empty())
            out += separator;
        out += name;
    }
    return out;
}

//  参数面上相位叫 move，控件自己的读数把那一相叫 drag：这是同一件事的两个名字（一给手，一看）。
bool the_view_pointer_phase(const std::string &name, session::ViewPointerPhase *out) {
    if (name == "press") {
        *out = session::ViewPointerPhase::Press;
        return true;
    }
    if (name == "move") {
        *out = session::ViewPointerPhase::Drag;
        return true;
    }
    if (name == "release") {
        *out = session::ViewPointerPhase::Release;
        return true;
    }
    if (name == "wheel") {
        *out = session::ViewPointerPhase::Wheel;
        return true;
    }
    return false;
}

//  同一个相位有两个名字：参数面上叫 press / move / release / wheel，控件那一侧的读数叫 press / drag /
//  release / wheel。这一处与上面的 the_view_pointer_phase 是那两个名字之间唯一的翻译，手按的那条路
//  写进来的就是探针写的那几个数。
const char *the_pointer_param_name(session::ViewPointerPhase phase) {
    switch (phase) {
    case session::ViewPointerPhase::Press:
        return "press";
    case session::ViewPointerPhase::Drag:
        return "move";
    case session::ViewPointerPhase::Release:
        return "release";
    case session::ViewPointerPhase::Wheel:
        break;
    }
    return "wheel";
}

std::string the_pointer_number_text(float value) {
    char buffer[32] = {};
    std::snprintf(buffer, sizeof(buffer), "%.6g", static_cast<double>(value));
    return std::string(buffer);
}

bool the_view_pointer_button(const std::string &name, session::ViewPointerButton *out) {
    if (name.empty() || name == "middle") {
        *out = session::ViewPointerButton::Middle;
        return true;
    }
    if (name == "left") {
        *out = session::ViewPointerButton::Left;
        return true;
    }
    if (name == "right") {
        *out = session::ViewPointerButton::Right;
        return true;
    }
    return false;
}

//  一次指针事件的那几个参数读成控件要的那一件事。算子的上下文规则与它的实现读的是同一段。
std::string the_view_mouse_event(const Params &values, const std::string &name, session::ViewNavigationEvent *event) {
    const std::string phase = param_text(values, "phase");
    session::ViewPointerPhase parsed_phase = session::ViewPointerPhase::Press;
    if (!the_view_pointer_phase(phase, &parsed_phase))
        return name + ": refusing: --phase must be one of press / move / release / wheel (got '" + phase +
               "'); nothing was done";
    event->phase = parsed_phase;
    const std::string button = param_text(values, "button");
    session::ViewPointerButton parsed_button = session::ViewPointerButton::Middle;
    if (!the_view_pointer_button(button, &parsed_button))
        return name + ": refusing: --button must be one of left / middle / right (got '" + button +
               "'); nothing was done";
    event->button = parsed_button;
    double number = 0.0;
    if (const std::string bad = param_number(values, name, "x", &number); !bad.empty())
        return bad;
    event->x = static_cast<float>(number);
    if (const std::string bad = param_number(values, name, "y", &number); !bad.empty())
        return bad;
    event->y = static_cast<float>(number);
    int steps = 0;
    if (const std::string bad = param_integer(values, name, "steps", &steps); !bad.empty())
        return bad;
    if (parsed_phase == session::ViewPointerPhase::Wheel) {
        if (steps == 0)
            return name + ": refusing: --steps 0 scrolls nowhere (a wheel event of zero notches is not a"
                          " zoom); nothing was done";
        event->button = session::ViewPointerButton::Other;
        event->steps = steps;
    }
    Switch held = Switch::Off;
    parse_switch_or_default(param_text(values, "shift"), Switch::Off, &held);
    event->shift = held == Switch::On;
    return std::string();
}

std::string the_gizmo_mouse_event(const Params &values, const std::string &name, session::ViewNavigationEvent *event) {
    const std::string phase = param_text(values, "phase");
    if (phase != "press" && phase != "move" && phase != "release")
        return name + ": refusing: --phase must be one of press / move / release (got '" + phase +
               "'); nothing was done";
    event->phase = phase == "press"  ? session::ViewPointerPhase::Press
                   : phase == "move" ? session::ViewPointerPhase::Drag
                                     : session::ViewPointerPhase::Release;
    event->button = session::ViewPointerButton::Left;
    double number = 0.0;
    if (const std::string bad = param_number(values, name, "x", &number); !bad.empty())
        return bad;
    event->x = static_cast<float>(number);
    if (const std::string bad = param_number(values, name, "y", &number); !bad.empty())
        return bad;
    event->y = static_cast<float>(number);
    Switch held = Switch::Off;
    parse_switch_or_default(param_text(values, "ctrl"), Switch::Off, &held);
    event->ctrl = held == Switch::On;
    return std::string();
}

QEvent::Type pointer_type_of(session::ViewPointerPhase phase) {
    switch (phase) {
    case session::ViewPointerPhase::Press:
        return QEvent::MouseButtonPress;
    case session::ViewPointerPhase::Drag:
        return QEvent::MouseMove;
    case session::ViewPointerPhase::Release:
        return QEvent::MouseButtonRelease;
    case session::ViewPointerPhase::Wheel:
        break;
    }
    return QEvent::MouseMove;
}

bool the_viewport_key(const std::string &name, int *key) {
    if (name == "g") {
        *key = Qt::Key_G;
        return true;
    }
    if (name == "r") {
        *key = Qt::Key_R;
        return true;
    }
    if (name == "x") {
        *key = Qt::Key_X;
        return true;
    }
    if (name == "y") {
        *key = Qt::Key_Y;
        return true;
    }
    if (name == "z") {
        *key = Qt::Key_Z;
        return true;
    }
    if (name == "escape") {
        *key = Qt::Key_Escape;
        return true;
    }
    if (name == "return") {
        *key = Qt::Key_Return;
        return true;
    }
    if (name == "space") {
        *key = Qt::Key_Space;
        return true;
    }
    return false;
}

std::string the_key_names_text() { return joined_names({"g", "r", "x", "y", "z", "escape", "return", "space"}, " / "); }

std::string the_action_names_text() {
    std::vector<std::string> names;
    for (const session::AppAction &row : session::app_actions())
        names.emplace_back(row.name);
    for (const session::PanelToggle &toggle : session::panel_toggles())
        names.emplace_back(toggle.name);
    return joined_names(names, ", ");
}

std::string the_structure_row_refusal(const std::string &name, const Params &values);

std::string the_properties_field_refusal(const std::string &name, const Params &values) {
    const std::string component = param_text(values, "component");
    const std::string morph_field = PropertiesPanel::morph_field_component();
    const std::string the_components = pose_component_names_text(" / ") + " / " + morph_field +
                                       " (the weight of the selected morph) / " + camera_component_names_text(" / ") +
                                       " (the scene camera's numbers)";
    if (component.empty())
        return name + ": refusing: --component is required (one of " + the_components + "); nothing was done";
    if (pose_component_slot(component) < 0 && component != morph_field &&
        !PropertiesPanel::is_camera_component(component))
        return name + ": refusing: --component '" + component + "' is not a field of this panel (only " +
               the_components + "); nothing was done";
    const std::string phase = param_text(values, "phase");
    if (phase != "typing" && phase != "step" && phase != "commit" && phase != "blur" && phase != "cancel" &&
        phase != "toggle")
        return name + ": refusing: --phase must be one of typing / step / commit / blur / cancel / toggle (got '" +
               phase + "'); nothing was done";
    if (phase == "step") {
        const std::string text = param_text(values, "text");
        char *end = nullptr;
        (void)std::strtol(text.c_str(), &end, 10);
        if (text.empty() || end == nullptr || *end != '\0')
            return name + ": refusing: a step needs --text as a whole number of notches (for example 1 or -1);"
                          " nothing was done";
    }
    return std::string();
}

std::string the_window_focus_refusal(const std::string &name, const Params &values) {
    if (param_text(values, "widget").empty())
        return name + ": refusing: --widget is the name of the widget the keyboard goes to (an empty name names"
                      " nothing); nothing was done";
    return std::string();
}

std::string the_window_key_refusal(const std::string &name, const Params &values) {
    const std::string key = param_text(values, "key");
    int ignored = 0;
    if (!key_named(key, &ignored))
        return name + ": refusing: --key must be one of " + key_names_text() + " (got '" + key + "'); nothing was done";
    return std::string();
}

std::string the_time_cell_refusal(const std::string &name, const Params &values) {
    session::RowIdentity identity;
    const std::string text = param_text(values, "row");
    if (!session::parse_row_identity(text, &identity)) {
        return name + ": refusing: --row '" + text + "' is not a row identity (" + session::row_identity_syntax_text() +
               "); nothing was done";
    }
    int frame = 0;
    return param_integer(values, name, "frame", &frame);
}

std::string the_time_display_refusal(const std::string &name, const Params &values) {
    int number = 0;
    if (values.count("zoom") != 0) {
        if (const std::string bad = param_integer(values, name, "zoom", &number); !bad.empty())
            return bad;
        if (number <= 0) {
            return name + ": refusing: --zoom is pixels per frame and has to be a whole number above zero (got '" +
                   param_text(values, "zoom") + "'); nothing was done";
        }
    }
    for (const char *const cell : {"scroll", "scroll_row"}) {
        if (values.count(cell) == 0)
            continue;
        if (const std::string bad = param_integer(values, name, cell, &number); !bad.empty())
            return bad;
        if (number < 0) {
            return name + ": refusing: --" + cell + " has to be a whole number of frames / rows, zero or more (got '" +
                   param_text(values, cell) + "'); nothing was done";
        }
    }
    if (values.count("filter") != 0) {
        const std::string filter = param_text(values, "filter");
        RowFilter named = RowFilter::Selected;
        if (!row_filter_named(filter, &named)) {
            return name + ": refusing: --filter must be one of " + row_filter_names_text(" / ") + " (got '" + filter +
                   "'); nothing was done";
        }
    }
    if (values.count("zoom") == 0 && values.count("scroll") == 0 && values.count("scroll_row") == 0 &&
        values.count("filter") == 0) {
        return name + ": refusing: it has to name at least one of --zoom / --scroll / --scroll_row / --filter (a"
                      " call that changes nothing is refused rather than counted as a press); nothing was done";
    }
    return std::string();
}

//  结构视图那三栏的宽度：三格都是整数，越界与非法值各自点名，而且算子那一侧与实现读的是同一段。
std::string the_structure_column(const Params &values, const std::string &name, const char *cell, int *out) {
    if (values.count(cell) == 0) {
        return name + ": refusing: --" + cell +
               " is the width in pixels of that column and this call does not name it (the three are --object /"
               " --kind / --keys); nothing was done";
    }
    if (const std::string bad = param_integer(values, name, cell, out); !bad.empty())
        return bad;
    if (*out < StructureView::kMinColumnWidth || *out > StructureView::kMaxColumnWidth) {
        return name + ": refusing: --" + cell + " " + std::to_string(*out) +
               " is outside the range a column can have (" + std::to_string(StructureView::kMinColumnWidth) + ".." +
               std::to_string(StructureView::kMaxColumnWidth) + " px); nothing was done";
    }
    return std::string();
}

std::string the_structure_columns(const Params &values, const std::string &name, StructureView::Columns *out) {
    StructureView::Columns wanted;
    if (const std::string bad = the_structure_column(values, name, "object", &wanted.object); !bad.empty())
        return bad;
    if (const std::string bad = the_structure_column(values, name, "kind", &wanted.kind); !bad.empty())
        return bad;
    if (const std::string bad = the_structure_column(values, name, "keys", &wanted.keys); !bad.empty())
        return bad;
    *out = wanted;
    return std::string();
}

std::string the_divider_refusal(const std::string &name, const Params &values) {
    const std::string panel_name = param_text(values, "panel");
    session::AppPanel panel = session::AppPanel::Viewport;
    if (!app_panel_from_name(panel_name, &panel))
        return name + ": refusing: --panel '" + panel_name + "' is not a panel of this window (it has " +
               session::app_panel_names_text(" / ") + "); nothing was done";
    int pixels = 0;
    if (const std::string bad = param_integer(values, name, "pixels", &pixels); !bad.empty())
        return bad;
    const MainWindow *window = the_window_of_this_call();
    if (window == nullptr)
        return std::string();
    if (!window->the_pane_is_shown(panel))
        return name + ": refusing: the panel '" + panel_name +
               "' is not on screen right now (its dock is hidden), so it has no pixels to take; show it first;"
               " nothing was done";
    const MainWindow::PaneExtent extent = window->the_pane_extent(panel);
    if (pixels < extent.minimum || pixels > extent.maximum)
        return name + ": refusing: --pixels " + std::to_string(pixels) + " is outside what the panel '" + panel_name +
               "' can take in this window (" + std::to_string(extent.minimum) + " .. " +
               std::to_string(extent.maximum) +
               " px: below that the panel is not a panel any more, above it the pane"
               " it shares that edge with is squeezed under its own minimum); nothing was done";
    return std::string();
}

std::string the_input_refusal(const std::string &name, const Params &values) {
    if (const std::string missing = the_window_is_missing(name); !missing.empty())
        return missing;
    if (name == kViewMouseOperatorName) {
        session::ViewNavigationEvent event;
        return the_view_mouse_event(values, name, &event);
    }
    if (name == kGizmoMouseOperatorName) {
        session::ViewNavigationEvent event;
        return the_gizmo_mouse_event(values, name, &event);
    }
    if (name == kViewportKeyOperatorName) {
        const std::string key = param_text(values, "key");
        int ignored = 0;
        if (!the_viewport_key(key, &ignored))
            return name + ": refusing: --key must be one of " + the_key_names_text() + " (got '" + key +
                   "'); nothing was done";
        return std::string();
    }
    if (name == kTriggerActionOperatorName) {
        const std::string action = param_text(values, "action");
        if (session::find_app_action(action) == nullptr && session::find_panel_toggle(action) == nullptr)
            return name + ": refusing: there is no action named '" + action +
                   "' (the action list plus the panel switches are: " + the_action_names_text() + "); nothing was done";
        return std::string();
    }
    if (name == kWindowKeyOperatorName)
        return the_window_key_refusal(name, values);
    if (name == kWindowFocusOperatorName)
        return the_window_focus_refusal(name, values);
    if (name == kStructureRowOperatorName)
        return the_structure_row_refusal(name, values);
    if (name == kTimeCellOperatorName)
        return the_time_cell_refusal(name, values);
    if (name == kTimeFrameOperatorName) {
        if (param_text(values, "text").empty() && values.count("text") == 0)
            return name + ": refusing: --text is the text the frame box holds (an empty box is refused by name"
                          " rather than read as frame zero); nothing was done";
        return std::string();
    }
    if (name == kTimeDisplayOperatorName)
        return the_time_display_refusal(name, values);
    if (name == kTimeKeyOperatorName) {
        const std::string key = param_text(values, "key");
        if (key != "delete")
            return name + ": refusing: --key must be one of delete (got '" + key + "'); nothing was done";
        return std::string();
    }
    if (name == kStructureKeyOperatorName) {
        const std::string key = param_text(values, "key");
        if (key != "delete")
            return name + ": refusing: --key must be one of delete (got '" + key + "'); nothing was done";
        return std::string();
    }
    if (name == kStructureDisplayOperatorName) {
        StructureView::Columns wanted;
        return the_structure_columns(values, name, &wanted);
    }
    if (name == kPropertiesFieldOperatorName)
        return the_properties_field_refusal(name, values);
    if (name == kDividerOperatorName)
        return the_divider_refusal(name, values);
    return std::string();
}

OperatorResult the_landed_answer(MainWindow &window, const std::string &name) {
    return the_answer_of_the_inner_command(window.the_inner_answer_landed(), name);
}

//  只答这一下自己造成的那一格（哪条内层命令落了、成没成）：窗口此刻的样子由那条读数算子答。
//  读数与动作在同一次调用里分家，读的人要新鲜读数就先刷新控件、再单独读一次。
std::string the_window_action_json(const std::string &surface, const std::string &landed) {
    return std::string("{\"surface\":") + json::quote(surface) +
           ",\"has_window\":true,\"landed\":" + json::quote(landed) + ",\"ok\":true}";
}

OperatorResult the_refusal(MainWindow &window, session::AppOutcome outcome, const std::string &name) {
    return the_answer_of_the_inner_command(window.land_the_inner_answer(std::move(outcome)), name);
}

//   手势是产品自己算出来的那一格（shift+middle 是 pan、plain middle 是 orbit）：把它连同这一相一起写进答案，
//   判据因此读得到"这一次按下被当成哪一种手势"，不用去猜那句人话。
OperatorResult the_view_mouse_answer(MainWindow &window, const std::string &name,
                                     const session::ViewNavigationEvent &event) {
    const session::AppOutcome &outcome = window.the_inner_answer_landed();
    OperatorResult answer = the_answer_of_the_inner_command(outcome, name);
    answer.data_json =
        std::string("{\"surface\":") + json::quote(name) +
        ",\"has_window\":true,\"landed\":" + json::quote(outcome.command) +
        ",\"ok\":" + (outcome.ok ? "true" : "false") + ",\"gesture\":" + json::quote(outcome.view_nav.gesture) +
        ",\"phase\":" + json::quote(view_pointer_phase_name(event.phase)) +
        ",\"button\":" + json::quote(view_pointer_button_name(event.button)) +
        ",\"shift\":" + (event.shift ? "true" : "false") + ",\"steps\":" + std::to_string(event.steps) + "}";
    return answer;
}

OperatorResult run_the_view_mouse(MainWindow &window, const Params &values, const std::string &name) {
    session::ViewNavigationEvent event;
    if (const std::string bad = the_view_mouse_event(values, name, &event); !bad.empty()) {
        OperatorResult out;
        out.refuse(bad);
        return out;
    }
    Viewport *viewport = window.viewport();
    if (viewport == nullptr)
        return the_refusal(window,
                           window.session().note_refusal("view_navigation", "mmdm_viewport",
                                                         "view navigation: this window has no viewport widget"
                                                         " (mmdm_viewport is gone from the skeleton) - there is"
                                                         " nowhere to click"),
                           name);
    const int before = viewport->view_navigation_events().events;
    viewport->deliver_view_mouse(event);
    if (viewport->view_navigation_events().events == before) {
        std::string failure = viewport->view_navigation_events().last_failure;
        if (failure.empty()) {
            failure = "the viewport widget did not hand over this mouse event (" +
                      std::string(view_pointer_phase_name(event.phase)) + ":" +
                      std::string(view_pointer_button_name(event.button)) +
                      "): is it not wired up (set_view_navigation_callback)? or is this move not part of a"
                      " drag (a drag starts with a press)";
        }
        return the_refusal(window, window.session().note_refusal("view_navigation", "mmdm_viewport", failure), name);
    }
    return the_view_mouse_answer(window, name, event);
}

OperatorResult run_the_gizmo_mouse(MainWindow &window, const Params &values, const std::string &name) {
    session::ViewNavigationEvent event;
    if (const std::string bad = the_gizmo_mouse_event(values, name, &event); !bad.empty()) {
        OperatorResult out;
        out.refuse(bad);
        return out;
    }
    Viewport *viewport = window.viewport();
    if (viewport == nullptr)
        return the_refusal(window,
                           window.session().note_refusal("gizmo_mouse", "mmdm_viewport",
                                                         "viewport gizmo mouse: this window has no viewport"
                                                         " widget (mmdm_viewport is gone from the skeleton)"
                                                         " - there is nothing to press"),
                           name);
    const int before = viewport->gizmo_events().events;
    viewport->deliver_gizmo_mouse(pointer_type_of(event.phase), event.x, event.y,
                                  event.phase != session::ViewPointerPhase::Release, event.ctrl);
    if (viewport->gizmo_events().events == before) {
        //  判词只该说这一拍控件没接，而"没接"有两处不同原因：没有手柄会话，和"有会话、但这一相只在
        //  进行中的拖拽里计数"。点错那一个会把读的人引去查一件本来没问题的事。
        const char *const why = viewport->gizmo_session() == nullptr
                                    ? "the widget holds no gizmo session, so it can neither pick a bone nor drag a"
                                      " handle; Viewport::set_gizmo_session is what attaches one"
                                    : "a gizmo session is attached and this widget counts a move only while a drag is"
                                      " in progress (a press starts one; a press during an open modal drag picks a"
                                      " bone again instead of continuing it), so this move had no drag to follow";
        const std::string failure = "viewport gizmo mouse (" + std::string(view_pointer_phase_name(event.phase)) +
                                    " at pixel (" + std::to_string(event.x) + ", " + std::to_string(event.y) +
                                    ")): the widget did NOT hand over this event (its own record stayed at " +
                                    std::to_string(before) + " gizmo events) - " + why;
        return the_refusal(window, window.session().note_refusal("gizmo_mouse", "mmdm_viewport", failure), name);
    }
    return the_landed_answer(window, name);
}

OperatorResult run_the_viewport_key(MainWindow &window, const Params &values, const std::string &name) {
    const std::string key_name = param_text(values, "key");
    int key = 0;
    if (!the_viewport_key(key_name, &key)) {
        OperatorResult out;
        out.refuse(name + ": refusing: --key must be one of " + the_key_names_text() + " (got '" + key_name +
                   "'); nothing was done");
        return out;
    }
    Viewport *viewport = window.viewport();
    if (viewport == nullptr)
        return the_refusal(window,
                           window.session().note_refusal("gizmo_key", "mmdm_viewport",
                                                         "viewport key: this window has no viewport widget"
                                                         " (mmdm_viewport is gone from the skeleton)"
                                                         " - there is nothing to type at"),
                           name);
    const int before = viewport->gizmo_events().events;
    QKeyEvent key_event(QEvent::KeyPress, key, Qt::NoModifier);
    window.hand_the_key_to(*viewport, key_event);
    if (viewport->gizmo_events().events == before) {
        const std::string failure =
            "viewport key '" + key_name + "': the widget did NOT handle this key (its own record stayed at " +
            std::to_string(before) +
            " gizmo events) - the viewport widget has no keyboard path at all, so no key can start a grab";
        return the_refusal(window, window.session().note_refusal("gizmo_key", "mmdm_viewport", failure), name);
    }
    return the_landed_answer(window, name);
}

OperatorResult run_the_trigger_action(MainWindow &window, const Params &values, const std::string &name) {
    const std::string action = param_text(values, "action");
    if (session::find_app_action(action) != nullptr) {
        window.run_named_action(QString::fromUtf8(action.c_str()));
        return the_landed_answer(window, name);
    }
    //  面板开关那一格是窗口自己的那个 QAction：按它，与手点走的是同一条路（它接的就是 toggle_panel）。
    if (session::find_panel_toggle(action) != nullptr) {
        if (QAction *toggle = window.findChild<QAction *>(QString::fromUtf8(action.c_str()))) {
            toggle->trigger();
            return the_landed_answer(window, name);
        }
    }
    OperatorResult out;
    out.refuse(name + ": refusing: there is no action named '" + action + "'; nothing was done");
    return out;
}

//  带修饰键的一次按键交给窗口：它按键位表分派（焦点在文本输入框时那个键归输入框，不进表）。
//  答案的那一半是"这一下交给了谁、命中了哪一行、那一行落了什么"，判据读它，不去猜。
OperatorResult run_the_window_key(MainWindow &window, const Params &values, const std::string &name) {
    const std::string key_name = param_text(values, "key");
    int key = 0;
    if (!key_named(key_name, &key)) {
        OperatorResult out;
        out.refuse(name + ": refusing: --key must be one of " + key_names_text() + " (got '" + key_name +
                   "'); nothing was done");
        return out;
    }
    Switch ctrl = Switch::Off;
    Switch shift = Switch::Off;
    Switch alt = Switch::Off;
    parse_switch_or_default(param_text(values, "ctrl"), Switch::Off, &ctrl);
    parse_switch_or_default(param_text(values, "shift"), Switch::Off, &shift);
    parse_switch_or_default(param_text(values, "alt"), Switch::Off, &alt);
    Qt::KeyboardModifiers modifiers = Qt::NoModifier;
    if (ctrl == Switch::On)
        modifiers |= Qt::ControlModifier;
    if (shift == Switch::On)
        modifiers |= Qt::ShiftModifier;
    if (alt == Switch::On)
        modifiers |= Qt::AltModifier;
    const std::string combination =
        key_combination_text(ctrl == Switch::On, shift == Switch::On, alt == Switch::On, key_name);
    //  这个键交给了谁：键位表那一行与"焦点控件自己收下这个键"都会在内层真的落到会话上一次，
    //  两者都没有落下时这一条才说它自己那一句。携带证据的世代号随每一次收尾长一格，所以它是那一问。
    const long long carried_before = window.session().carried_evidence().generation;
    const MainWindow::KeyDelivery delivery = window.deliver_the_key(key, modifiers);
    const bool the_key_landed_on_the_session = window.session().carried_evidence().generation != carried_before;
    const std::string data =
        std::string("{\"surface\":") + json::quote(name) + ",\"has_window\":true,\"key\":" + json::quote(key_name) +
        ",\"command\":" + json::quote(combination) + ",\"action\":" + json::quote(delivery.action) +
        ",\"landed\":" + json::quote(delivery.landed) +
        ",\"keymap_consulted\":" + (delivery.the_keymap_was_consulted ? "true" : "false") +
        ",\"focus\":" + json::quote(delivery.focus) +
        ",\"focus_is_a_text_input\":" + (delivery.focus_is_a_text_input ? "true" : "false") +
        ",\"focus_input_chars\":" + json::integer(delivery.focus_input_chars) +
        ",\"taken_by_the_focus_widget\":" + (delivery.taken_by_the_focus_widget ? "true" : "false") +
        ",\"gesture\":" + json::quote(delivery.gesture) + ",\"gesture_axis\":" + json::quote(delivery.gesture_axis) +
        ",\"gesture_drag_ended\":" + (delivery.gesture_drag_ended ? "true" : "false") + "}";
    if (delivery.handled) {
        OperatorResult answer = the_answer_of_the_inner_command(window.the_inner_answer_landed(), name);
        if (!answer.ok) {
            //  内层那一句拒绝也要点名"按的是哪一个键"：栈空时读的人要知道是这一下没做成，而不是窗口没接。
            const std::string said = combination + ": " + answer.refusal;
            answer.refusal = said;
            answer.log.assign(1, log_line(LogLevel::Fail, said));
        }
        answer.data_json = data;
        return answer;
    }
    if (the_key_landed_on_the_session && delivery.taken_by_the_focus_widget) {
        //  焦点控件自己收下了这个键，并且交出了它那一次的答案（视口那条手势路就是这样）：答案照旧是内层那一份。
        OperatorResult answer = the_answer_of_the_inner_command(window.the_inner_answer_landed(), name);
        answer.data_json = data;
        return answer;
    }
    if (delivery.taken_by_the_focus_widget || delivery.focus_is_a_text_input) {
        //  这个键真的交给了那个控件（打字、它自己的撤销都在它那里）：不是窗口这一侧做了什么，
        //  所以答案说清"给了谁"，而这一次调用仍旧只落它自己那一行前台账。
        OperatorResult answer;
        answer.ok = true;
        answer.log.assign(
            1, log_line(LogLevel::Ok, name + ": the key " + combination + " went to the widget that has the focus (" +
                                          (delivery.focus.empty() ? std::string("the window itself") : delivery.focus) +
                                          (delivery.focus_is_a_text_input ? ", a text input" : "") +
                                          "); the window's keymap was not consulted and nothing was"
                                          " done to the session"));
        answer.data_json = data;
        window.session().note_what_this_call_did(name, answer);
        return answer;
    }
    const std::string why = name + ": refusing: the key " + combination +
                            " is not in the keymap (the keys this"
                            " window acts on are " +
                            keymap_text() + "); nothing was done";
    OperatorResult answer = the_answer_of_the_inner_command(
        window.land_the_inner_answer(window.session().note_refusal("window_key", name, why)), name);
    answer.data_json = data;
    return answer;
}

//   把键盘交给点名的那个控件：窗口私有那一档，接完把焦点读回来（答案里那一格就是这一次读的）。
OperatorResult run_the_window_focus(MainWindow &window, const Params &values, const std::string &name) {
    const std::string widget = param_text(values, "widget");
    std::string focus_now;
    std::string problem;
    const bool handed = !widget.empty() && window.hand_the_keyboard_to(widget, &focus_now, &problem);
    const std::string data = std::string("{\"surface\":") + json::quote(name) +
                             ",\"has_window\":true,\"widget\":" + json::quote(widget) +
                             ",\"focus\":" + json::quote(focus_now) + "}";
    if (!handed) {
        OperatorResult answer = the_refusal(
            window,
            window.session().note_refusal("window_focus", "mmdm_main_window",
                                          name + ": " + (problem.empty() ? "the hand-over was refused" : problem)),
            name);
        answer.data_json = data;
        return answer;
    }
    OperatorResult out;
    out.ok = true;
    out.log.assign(1, log_line(LogLevel::Ok, name + ": the keyboard is on '" + focus_now +
                                                 "' now (read back after the hand-over); this is the window's own"
                                                 " cell alone: not one byte of the session, the project file or the"
                                                 " undo stack"));
    out.data_json = data;
    window.session().note_what_this_call_did(name, out);
    return out;
}

std::string the_structure_row_refusal(const std::string &name, const Params &values) {
    mmdm::session::RowIdentity identity;
    const std::string text = param_text(values, "row");
    if (!mmdm::session::parse_row_identity(text, &identity)) {
        return name + ": refusing: --row '" + text + "' is not a row identity (" +
               mmdm::session::row_identity_syntax_text() + "); nothing was done";
    }
    session::SelectMode mode = session::SelectMode::Replace;
    const std::string mode_text = param_text(values, "mode");
    if (!mode_text.empty() && !parse_select_mode(mode_text, &mode)) {
        return name + ": refusing: --mode must be one of " + session::select_mode_list() + " (got '" + mode_text +
               "'); nothing was done";
    }
    return std::string();
}

OperatorResult run_the_structure_row(MainWindow &window, const Params &values, const std::string &name,
                                     const std::string &surface) {
    OperatorResult out;
    session::RowIdentity identity;
    const std::string text = param_text(values, "row");
    if (!session::parse_row_identity(text, &identity)) {
        out.refuse(the_structure_row_refusal(name, values));
        return out;
    }
    StructureView *view = window.structure();
    if (view == nullptr) {
        return the_refusal(window,
                           window.session().note_refusal("structure_row", "mmdm_structure_tree",
                                                         "structure row '" + text +
                                                             "': this window has no structure view widget"
                                                             " (mmdm_structure_tree is gone from the skeleton)"
                                                             " - there is nowhere to click"),
                           name);
    }
    session::SelectMode mode = session::SelectMode::Replace;
    const std::string mode_text = param_text(values, "mode");
    if (!mode_text.empty())
        (void)parse_select_mode(mode_text, &mode);
    session::AppSession &session = window.session();
    switch (view->activate(text, mode)) {
    case StructureView::Activation::Unknown: {
        const StructureView::LiveReading reading = view->live_reading(session);
        return the_refusal(window,
                           session.note_refusal("structure_row", "mmdm_structure_tree",
                                                "structure row '" + text +
                                                    "' does NOT exist in the live structure view (it holds " +
                                                    std::to_string(reading.rows) +
                                                    " row(s); a row is addressed by identity, not by position) -"
                                                    " clicking a row has to land on the row that really is there"),
                           name);
    }
    case StructureView::Activation::Folded: {
        const StructureView::LiveReading reading = view->live_reading(session);
        out.ok = true;
        out.log.assign(1,
                       log_line(LogLevel::Ok, name + ": the row '" + text +
                                                  "' is a group: it expands or collapses and the session's selection is"
                                                  " unchanged (the row this session has selected is '" +
                                                  reading.session_selected_identity + "')"));
        //  这一条只答它自己造成的那一下：窗口此刻的样子由 structure_view 那条读数答，不随这条答案一起交出去。
        out.data_json = the_window_action_json(surface, std::string());
        session.note_what_this_call_did(name, out);
        return out;
    }
    case StructureView::Activation::Selected:
        break;
    }
    return the_landed_answer(window, name);
}

OperatorResult run_the_structure_key(MainWindow &window, const Params &values, const std::string &name,
                                     const std::string &surface) {
    const std::string key_name = param_text(values, "key");
    if (key_name != "delete") {
        OperatorResult out;
        out.refuse(name + ": refusing: --key must be one of delete (got '" + key_name + "'); nothing was done");
        return out;
    }
    StructureView *view = window.structure();
    if (view == nullptr) {
        return the_refusal(window,
                           window.session().note_refusal("structure_key", "mmdm_structure_tree",
                                                         "structure key '" + key_name +
                                                             "': this window has no structure view widget"
                                                             " (mmdm_structure_tree is gone from the skeleton)"
                                                             " - there is nothing to type at"),
                           name);
    }
    if (!view->send_key(Qt::Key_Delete)) {
        return the_refusal(window,
                           window.session().note_refusal("structure_key", "mmdm_structure_tree",
                                                         "structure key '" + key_name +
                                                             "': the widget did NOT take this key - the structure"
                                                             " view has no keyboard path at all, so it cannot"
                                                             " judge what a delete key would do"),
                           name);
    }
    session::AppSession &session = window.session();
    OperatorResult out;
    out.ok = true;
    out.log.assign(1,
                   log_line(LogLevel::Ok, name + ": the structure view took the delete key and deleted nothing (it only"
                                                 " selects: not one key of the motion was touched)"));
    out.data_json = the_window_action_json(surface, std::string());
    session.note_what_this_call_did(name, out);
    return out;
}

//   结构视图三栏的宽度：三格都是整数，越界与非法值各具名拒绝；这三格是这扇窗口自己的，不是编辑。
OperatorResult run_the_structure_display(MainWindow &window, const Params &values, const std::string &name,
                                         const std::string &surface) {
    StructureView *view = window.structure();
    if (view == nullptr) {
        return the_refusal(window,
                           window.session().note_refusal("structure_display", "mmdm_structure_tree",
                                                         "structure display: this window has no structure view"
                                                         " widget (mmdm_structure_tree is gone from the skeleton) -"
                                                         " there are no columns to set"),
                           name);
    }
    StructureView::Columns wanted;
    if (const std::string bad = the_structure_columns(values, name, &wanted); !bad.empty()) {
        OperatorResult out;
        out.refuse(bad);
        return out;
    }
    const int changed = view->set_columns(wanted.object, wanted.kind, wanted.keys);
    const StructureView::Columns now = view->columns();
    OperatorResult out;
    out.ok = true;
    out.log.assign(
        1, log_line(LogLevel::Ok, name + ": columns object=" + std::to_string(now.object) +
                                      " kind=" + std::to_string(now.kind) + " keys=" + std::to_string(now.keys) +
                                      " (changed=" + std::to_string(changed) +
                                      "); these three are this window's own way of showing the panel: not one"
                                      " undo entry, not one byte of the project file, and a new window puts"
                                      " them back to " +
                                      std::to_string(StructureView::kDefaultObjectWidth) + " / " +
                                      std::to_string(StructureView::kDefaultKindWidth) + " / " +
                                      std::to_string(StructureView::kDefaultKeysWidth)));
    out.data_json = the_window_action_json(surface, std::string());
    window.session().note_what_this_call_did(name, out);
    return out;
}

//   时间视图的输入那四条：点一格、按删除键、提交帧号输入框、改那三格窗口私有的呈现。
OperatorResult run_the_time_cell(MainWindow &window, const Params &values, const std::string &name,
                                 const std::string &surface) {
    (void)surface;
    TimeView *view = window.time_view();
    if (view == nullptr) {
        return the_refusal(window,
                           window.session().note_refusal("time_cell", "mmdm_time_view",
                                                         "time cell: this window has no time view widget"
                                                         " (mmdm_time_view is gone from the skeleton) - there"
                                                         " is nowhere to click"),
                           name);
    }
    const std::string row = param_text(values, "row");
    int frame = 0;
    (void)param_integer(values, name, "frame", &frame);
    const TimeView::CellClick click = view->click_cell(row, frame);
    if (click == TimeView::CellClick::Unknown) {
        const TimeView::LiveReading reading = view->live_reading(window.session());
        return the_refusal(
            window,
            window.session().note_refusal("time_cell", "mmdm_time_view",
                                          "time cell (row '" + row + "', frame " + std::to_string(frame) +
                                              "): the live time view draws NO diamond there (it draws " +
                                              std::to_string(reading.cells_total) + " diamond(s) on " +
                                              std::to_string(reading.identities.size()) +
                                              " row(s); a cell is addressed by row identity and frame, not by pixels) -"
                                              " clicking has to land on a diamond that really is there"),
            name);
    }
    if (click == TimeView::CellClick::Aggregate) {
        //  合计行上的那一下是移动帧：答案由移动帧那条算子给出（珠子选中与否是行的身份决定的，不是这一下）。
        //  时间视图此刻的样子由 time_view 那条读数答，这条答案不把它一起交出去。
        return the_landed_answer(window, name);
    }
    return the_landed_answer(window, name);
}

OperatorResult run_the_time_key(MainWindow &window, const Params &values, const std::string &name,
                                const std::string &surface) {
    (void)surface;
    const std::string key_name = param_text(values, "key");
    if (key_name != "delete") {
        OperatorResult out;
        out.refuse(name + ": refusing: --key must be one of delete (got '" + key_name + "'); nothing was done");
        return out;
    }
    TimeView *view = window.time_view();
    if (view == nullptr) {
        return the_refusal(window,
                           window.session().note_refusal("time_key", "mmdm_time_view",
                                                         "time key '" + key_name +
                                                             "': this window has no time view widget"
                                                             " (mmdm_time_view is gone from the skeleton) -"
                                                             " there is nothing to type at"),
                           name);
    }
    if (!view->send_key(Qt::Key_Delete)) {
        return the_refusal(window,
                           window.session().note_refusal("time_key", "mmdm_time_view",
                                                         "time key '" + key_name +
                                                             "': the widget did NOT take this key - the time"
                                                             " view has no keyboard path at all, so it cannot"
                                                             " judge what a delete key would do"),
                           name);
    }
    return the_landed_answer(window, name);
}

OperatorResult run_the_time_frame(MainWindow &window, const Params &values, const std::string &name,
                                  const std::string &surface) {
    (void)surface;
    TimeView *view = window.time_view();
    if (view == nullptr) {
        return the_refusal(window,
                           window.session().note_refusal("time_frame", "mmdm_time_view",
                                                         "time frame: this window has no time view widget"
                                                         " (mmdm_time_view is gone from the skeleton) - there"
                                                         " is no frame box to type at"),
                           name);
    }
    const std::string text = param_text(values, "text");
    const TimeView::FrameSubmission submission = view->submit_frame_text(QString::fromStdString(text));
    if (!submission.ok) {
        return the_refusal(window, window.session().note_refusal("time_frame", "mmdm_time_view", submission.problem),
                           name);
    }
    //  帧号这一格跑的是移动帧那条算子：这一条答案就是它落的那一行（时间视图此刻的样子由 time_view 那条读数答）。
    return the_landed_answer(window, name);
}

OperatorResult run_the_time_display(MainWindow &window, const Params &values, const std::string &name,
                                    const std::string &surface) {
    TimeView *view = window.time_view();
    if (view == nullptr) {
        return the_refusal(window,
                           window.session().note_refusal("time_display", "mmdm_time_view",
                                                         "time display: this window has no time view widget"
                                                         " (mmdm_time_view is gone from the skeleton) - there"
                                                         " is nothing to zoom or scroll"),
                           name);
    }
    int zoom = -1;
    int scroll = -1;
    int scroll_row = -1;
    int filter = -1;
    if (values.count("zoom") != 0)
        (void)param_integer(values, name, "zoom", &zoom);
    if (values.count("scroll") != 0)
        (void)param_integer(values, name, "scroll", &scroll);
    if (values.count("scroll_row") != 0)
        (void)param_integer(values, name, "scroll_row", &scroll_row);
    if (values.count("filter") != 0) {
        RowFilter named = RowFilter::Selected;
        (void)row_filter_named(param_text(values, "filter"), &named);
        filter = static_cast<int>(named);
    }
    const int changed = view->set_display(zoom, scroll, scroll_row, filter);
    const TimeView::Display now = view->display();
    OperatorResult out;
    out.ok = true;
    out.log.assign(
        1, log_line(LogLevel::Ok, name + ": px_per_frame=" + std::to_string(now.px_per_frame) +
                                      " scroll_frame=" + std::to_string(now.scroll_frame) + " scroll_row=" +
                                      std::to_string(now.scroll_row) + " filter=" + row_filter_name(now.filter) +
                                      " (cells changed=" + std::to_string(changed) +
                                      "); these cells are this window's own way of showing the panel: not one"
                                      " undo entry, not one byte of the project file"));
    out.data_json = the_window_action_json(surface, std::string());
    window.session().note_what_this_call_did(name, out);
    return out;
}

}

ThePointerCall the_pointer_call_of(const session::ViewNavigationEvent &event) {
    ThePointerCall call;
    const session::ViewGesture gesture = session::view_navigation_gesture(event.button, event.shift, event.phase);
    if (gesture == session::ViewGesture::Select) {
        call.name = kGizmoMouseOperatorName;
        call.params["phase"] = the_pointer_param_name(event.phase);
        call.params["x"] = the_pointer_number_text(event.x);
        call.params["y"] = the_pointer_number_text(event.y);
        call.params["ctrl"] = event.ctrl ? "on" : "off";
        return call;
    }
    call.name = kViewMouseOperatorName;
    call.params["phase"] = the_pointer_param_name(event.phase);
    call.params["x"] = the_pointer_number_text(event.x);
    call.params["y"] = the_pointer_number_text(event.y);
    if (event.phase == session::ViewPointerPhase::Wheel) {
        call.params["steps"] = std::to_string(event.steps);
        return call;
    }
    const char *const button = session::view_pointer_button_name(event.button);
    if (std::strcmp(button, "other") != 0)
        call.params["button"] = button;
    call.params["shift"] = event.shift ? "on" : "off";
    return call;
}

OperatorResult run_the_divider(MainWindow &window, const Params &values, const std::string &name,
                               const std::string &surface) {
    const std::string panel_name = param_text(values, "panel");
    session::AppPanel panel = session::AppPanel::Viewport;
    (void)app_panel_from_name(panel_name, &panel);
    int pixels = 0;
    (void)param_integer(values, name, "pixels", &pixels);
    const MainWindow::PaneExtent extent = window.the_pane_extent(panel);
    if (!window.put_the_pane_at(panel, pixels)) {
        OperatorResult out;
        out.refuse(name + ": refusing: the panel '" + panel_name + "' cannot take " + std::to_string(pixels) +
                   " px in this window right now (" + std::to_string(extent.minimum) + " .. " +
                   std::to_string(extent.maximum) + " px); nothing was done");
        return out;
    }
    //  改的是版式：让布局真的走完一遍，再把控件自己那两个数读回来，答案不搬请求。
    QCoreApplication::processEvents(QEventLoop::AllEvents, 50);
    const int viewport_height = window.the_pane_pixels(session::AppPanel::Viewport);
    const int time_view_height = window.the_pane_pixels(session::AppPanel::Timeline);
    const int pane_pixels = window.the_pane_pixels(panel);
    OperatorResult out;
    out.ok = true;
    out.log.assign(
        1, log_line(LogLevel::Ok, name + ": the panel '" + panel_name + "' -> " + std::to_string(pane_pixels) +
                                      " px (asked " + std::to_string(pixels) + ", it can take " +
                                      std::to_string(extent.minimum) + " .. " + std::to_string(extent.maximum) +
                                      " px); the viewport is " + std::to_string(viewport_height) +
                                      " px and the time view " + std::to_string(time_view_height) +
                                      " px; these are this window's own cells: not one undo entry, not one byte of"
                                      " the project file"));
    out.data_json = std::string("{\"surface\":") + json::quote(surface) +
                    ",\"has_window\":true,\"panel\":" + json::quote(panel_name) +
                    ",\"pixels\":" + json::integer(pixels) + ",\"pane_pixels\":" + json::integer(pane_pixels) +
                    ",\"minimum\":" + json::integer(extent.minimum) + ",\"maximum\":" + json::integer(extent.maximum) +
                    ",\"viewport_height\":" + json::integer(viewport_height) +
                    ",\"time_view_height\":" + json::integer(time_view_height) + "}";
    window.session().note_what_this_call_did(name, out);
    return out;
}

//  属性面板的一格数值：文本进控件、控件发信号、面板那一侧决定"这一下是预览还是落笔"。答案只搬面板自己的读数。
OperatorResult run_the_properties_field(MainWindow &window, const Params &values, const std::string &name) {
    const std::string component = param_text(values, "component");
    const std::string phase = param_text(values, "phase");
    PropertiesPanel *panel = window.properties();
    if (panel == nullptr) {
        return the_refusal(window,
                           window.session().note_refusal("properties_field", "mmdm_properties_body",
                                                         "the properties field '" + component +
                                                             "': this window has no properties panel"
                                                             " (mmdm_properties_body is gone from the skeleton)"
                                                             " - there is nowhere to type"),
                           name);
    }
    const long long carried_before = window.session().carried_evidence().generation;
    std::string problem;
    bool ok = false;
    if (phase == "typing")
        ok = panel->type_into(component, param_text(values, "text"), &problem);
    else if (phase == "step")
        ok = panel->step(component, static_cast<int>(std::strtol(param_text(values, "text").c_str(), nullptr, 10)),
                         &problem);
    else if (phase == "commit")
        ok = panel->commit(component, &problem);
    else if (phase == "blur")
        ok = panel->blur(component, &problem);
    else if (phase == "toggle")
        ok = panel->toggle(component, &problem);
    else
        ok = panel->cancel(component, &problem);
    //  这一下若已经走了会话那一条路（预览 / 落笔），答案就是它那一份；除了下面那一条（会话照做而这一格自己
    //  拒绝），这一次调用不再另说一句。携带证据的世代号随每一次收尾长一格，所以它是那一问。
    const bool the_inner_call_landed = window.session().carried_evidence().generation != carried_before;
    const std::string text = panel->field_text(component);
    const std::string data = std::string("{\"surface\":") + json::quote(name) +
                             ",\"has_window\":true,\"component\":" + json::quote(component) +
                             ",\"phase\":" + json::quote(phase) + ",\"text\":" + json::quote(text) +
                             ",\"holding\":" + json::quote(panel->holding_component()) + "}";
    if (the_inner_call_landed && !ok && window.the_answer_in_hand().ok) {
        //  这一格自己没有做成（格子里那串字不是数），而会话照做了它被要求的那一件事（候选姿态丢掉了）：
        //  判词说的是这一格的拒绝，会话那一次调用照旧由它自己那句说。
        const std::string why =
            problem.empty() ? "the properties field '" + component + "' refused this " + phase + " and wrote nothing"
                            : problem;
        return the_refusal(window, window.session().note_refusal("properties_field", "mmdm_properties_body", why),
                           name);
    }
    if (the_inner_call_landed) {
        //  面板自己那一句拒绝或那一次落笔已经在会话那一侧成了账：答案搬它，别在这里另说一句；那一份答案也交给
        //  窗口（它带着这一拍要交的那一批），于是门外不会再装配一次、再交一次。
        OperatorResult out = the_answer_of_the_inner_command(window.the_answer_in_hand(), name);
        out.data_json = data;
        window.land_the_inner_answer(window.the_answer_in_hand());
        return out;
    }
    if (!ok) {
        const std::string said =
            problem.empty() ? "the properties field '" + component + "' refused this " + phase + " and wrote nothing"
                            : problem;
        return the_refusal(window, window.session().note_refusal("properties_field", "mmdm_properties_body", said),
                           name);
    }
    OperatorResult out;
    out.ok = true;
    out.log.assign(1, log_line(LogLevel::Ok, name + ": the properties field '" + component + "' took the " + phase +
                                                 " (the field now holds '" + text + "'; holding='" +
                                                 panel->holding_component() + "')"));
    out.data_json = data;
    window.session().note_what_this_call_did(name, out);
    return out;
}

std::vector<Operator> interface_input_operators() {
    std::vector<Operator> ops;
    ops.push_back(make_a_window_operator(
        kViewMouseOperatorName,
        "hand one pointer event to the viewport: press / move / release / wheel, in the viewport's own pixels"
        " (middle orbits, shift+middle pans, the wheel zooms; the left button is the pick path's own)",
        {OperatorParam{"phase", true, "which phase of the pointer this is (the values cell lists the four)",
                       "press,move,release,wheel", ParamType::Text},
         OperatorParam{"button", false, "which button is held down (a wheel event carries none of them)",
                       "left,middle,right", ParamType::Text},
         OperatorParam{"x", false, "the pixel the pointer is at, horizontal", "", ParamType::Number},
         OperatorParam{"y", false, "the pixel the pointer is at, vertical", "", ParamType::Number},
         OperatorParam{"steps", false,
                       "how many wheel notches this event is (the wheel phase only; it may be negative)", "",
                       ParamType::Integer},
         OperatorParam{"shift", false,
                       "on = the shift key is held down with this event (shift + middle pans, plain middle"
                       " orbits)",
                       "", ParamType::Switch}},
        [the_name = std::string(kViewMouseOperatorName)](const Params &values, const InteractionContext &) {
            return the_input_refusal(the_name, values);
        },
        [the_name = std::string(kViewMouseOperatorName)](const Params &values, InteractionContext &context) {
            return run_the_view_mouse(*the_window_of_this_call(), values, the_name);
        }));
    ops.push_back(make_a_window_operator(
        kGizmoMouseOperatorName,
        "hand one pointer event to a handle in the viewport: press / move / release at a pixel (the write-back"
        " and its one accounting line are the session's own)",
        {OperatorParam{"phase", true, "which phase of the pointer this is (the values cell lists the three)",
                       "press,move,release", ParamType::Text},
         OperatorParam{"x", true, "the pixel the pointer is at, horizontal", "", ParamType::Number},
         OperatorParam{"y", true, "the pixel the pointer is at, vertical", "", ParamType::Number},
         OperatorParam{"ctrl", false,
                       "on = the control key is held down with this event (a press on a bone then adds it to the"
                       " selection instead of replacing the selection with it)",
                       "", ParamType::Switch}},
        [the_name = std::string(kGizmoMouseOperatorName)](const Params &values, const InteractionContext &) {
            return the_input_refusal(the_name, values);
        },
        [the_name = std::string(kGizmoMouseOperatorName)](const Params &values, InteractionContext &context) {
            return run_the_gizmo_mouse(*the_window_of_this_call(), values, the_name);
        }));
    ops.push_back(make_a_window_operator(
        kViewportKeyOperatorName,
        "type one key at the viewport: g / r start a modal drag, return confirms it, escape cancels it,"
        " x / y / z switch an axis",
        {OperatorParam{"key", true, "which key to type (the values cell lists the eight)",
                       "g,r,x,y,z,escape,return,space", ParamType::Text}},
        [the_name = std::string(kViewportKeyOperatorName)](const Params &values, const InteractionContext &) {
            return the_input_refusal(the_name, values);
        },
        [the_name = std::string(kViewportKeyOperatorName)](const Params &values, InteractionContext &context) {
            return run_the_viewport_key(*the_window_of_this_call(), values, the_name);
        }));
    ops.push_back(make_a_window_operator(
        kTriggerActionOperatorName,
        "trigger one menu item by its stable name (the action list plus the panel switches; the refusal names"
        " every name it knows)",
        {OperatorParam{"action", true,
                       "the stable name of the action to trigger (or of a panel switch); the refusal of an"
                       " unknown name lists every name this window knows",
                       "", ParamType::Text}},
        [the_name = std::string(kTriggerActionOperatorName)](const Params &values, const InteractionContext &) {
            return the_input_refusal(the_name, values);
        },
        [the_name = std::string(kTriggerActionOperatorName)](const Params &values, InteractionContext &context) {
            return run_the_trigger_action(*the_window_of_this_call(), values, the_name);
        }));
    ops.push_back(make_a_window_operator(
        kStructureRowOperatorName,
        "click one row of the structure view by its identity, not by its position: the row this session's row"
        " model gives that identity (a group row only expands or collapses and leaves the selection alone; a"
        " bone / model row selects what it stands for through the session's own selection)",
        {OperatorParam{"row", true,
                       "which row to click, by the identity the row model gives it (model:0, bone:<index>,"
                       " ik:<index>, group:<display frame index>, group:ungrouped, group:morph.<category> or"
                       " morph:<index>; a row of a later model carries that model's prefix, model:1/bone:3)",
                       "", ParamType::Text},
         OperatorParam{"mode", false,
                       "how this click changes the selection: replace clears the set and selects this row, add puts"
                       " it into the set (the last one clicked becomes the main selection), remove takes it out."
                       " The default is replace (a plain click)",
                       "replace,add,remove", ParamType::Text}},
        [the_name = std::string(kStructureRowOperatorName)](const Params &values, const InteractionContext &) {
            return the_input_refusal(the_name, values);
        },
        [the_name = std::string(kStructureRowOperatorName)](const Params &values, InteractionContext &context) {
            return run_the_structure_row(*the_window_of_this_call(), values, the_name, context.surface);
        }));
    ops.push_back(make_a_window_operator(
        kStructureMenuOperatorName,
        "right-click one row of the structure view by its identity: the widget's own default lands that row first,"
        " then the menu of that row is opened and every item it holds is answered with its stable name and its"
        " enabled / checked / checkable state. Given item, the call chooses that item (0 is the first); a row with no"
        " applicable item opens no menu and that is still a reading, not a refusal",
        {OperatorParam{"row", true,
                       "which row to right-click, by the identity the row model gives it (model:0, bone:<index>,"
                       " camera:0, group:<display frame index>, morph:<index>; a row of a later model carries that"
                       " model's prefix, model:1/bone:3)",
                       "", ParamType::Text},
         OperatorParam{"item", false,
                       "which item of that row's menu to choose (0 is the first); without it the call only opens the"
                       " menu and answers what it holds",
                       "", ParamType::Integer}},
        [the_name = std::string(kStructureMenuOperatorName)](const Params &values, const InteractionContext &) {
            const std::string bad = the_structure_menu_refusal(the_name, values);
            return bad.empty() ? the_input_refusal(the_name, values) : bad;
        },
        [the_name = std::string(kStructureMenuOperatorName)](const Params &values, InteractionContext &context) {
            return run_the_structure_menu(*the_window_of_this_call(), values, the_name, context.surface);
        }));
    ops.push_back(make_a_window_reading(
        kStructureKeyOperatorName,
        "type one key at the structure view: the structure view only selects, so the delete key is taken and"
        " not one key of the motion is deleted",
        {OperatorParam{"key", true, "which key to type (the values cell lists the one this view judges)", "delete",
                       ParamType::Text}},
        [the_name = std::string(kStructureKeyOperatorName)](const Params &values, const InteractionContext &) {
            return the_input_refusal(the_name, values);
        },
        [the_name = std::string(kStructureKeyOperatorName)](const Params &values, ReadingContext &context) {
            return run_the_structure_key(*the_window_of_this_call(), values, the_name, context.surface);
        }));
    ops.push_back(make_a_window_reading(
        kStructureDisplayOperatorName,
        "set the structure view's own three column widths in pixels - the object column, the kind column and the"
        " keys column; the widths are this window's own: no undo entry, no byte of the project file, and a new"
        " window puts them back to 150 / 100 / 60",
        {OperatorParam{"object", true, "the width in pixels of the object column (the row's own name)", "",
                       ParamType::Integer},
         OperatorParam{"kind", true, "the width in pixels of the kind column (what kind of row it is)", "",
                       ParamType::Integer},
         OperatorParam{"keys", true, "the width in pixels of the keys column (how many keys that row has)", "",
                       ParamType::Integer}},
        [the_name = std::string(kStructureDisplayOperatorName)](const Params &values, const InteractionContext &) {
            return the_input_refusal(the_name, values);
        },
        [the_name = std::string(kStructureDisplayOperatorName)](const Params &values, ReadingContext &context) {
            return run_the_structure_display(*the_window_of_this_call(), values, the_name, context.surface);
        }));
    ops.push_back(make_a_window_operator(
        kPropertiesFieldOperatorName,
        "type into one number field of the properties panel: the text the field now holds (typing), or Enter"
        " (commit), or the focus leaving that field (blur), or the field being given up (cancel), or a switch cell"
        " being clicked (toggle). Typing previews the number through the same gesture override a drag holds;"
        " commit writes exactly one key and one undo entry; a text that is not a number is refused by name and"
        " nothing is written. A switch cell has no half-typed state, so a click is its commit",
        {OperatorParam{"component", true,
                       "which field of the panel to drive: one of the seven pose components, morph for the weight of"
                       " the morph the session has selected, or one of the scene camera's numbers (the values cell"
                       " lists them)",
                       std::string(pose_component_names_text(",")) + "," + PropertiesPanel::morph_field_component() +
                           "," + camera_component_names_text(","),
                       ParamType::Text},
         OperatorParam{"phase", true, "which part of editing this is (the values cell lists the six)",
                       "typing,step,commit,blur,cancel,toggle", ParamType::Text},
         OperatorParam{"text", false,
                       "what the field holds after this typing (the typing phase: empty is a field whose text was"
                       " selected and deleted), or how many notches one press of a step key means (the step phase)",
                       "", ParamType::Text}},
        [the_name = std::string(kPropertiesFieldOperatorName)](const Params &values, const InteractionContext &) {
            return the_input_refusal(the_name, values);
        },
        [the_name = std::string(kPropertiesFieldOperatorName)](const Params &values, InteractionContext &context) {
            return run_the_properties_field(*the_window_of_this_call(), values, the_name);
        }));
    ops.push_back(make_a_window_operator(
        kWindowKeyOperatorName,
        "press one key at this window, with the modifiers it is held with: the keymap says which menu item that"
        " key runs (a text input that has the focus keeps its keys, and an empty undo stack still answers by name)",
        {OperatorParam{"key", true,
                       "which key to press, by name (a single letter, or one of the named keys the refusal lists)", "",
                       ParamType::Text},
         OperatorParam{"ctrl", false, "on = the control key is held down with this press", "", ParamType::Switch},
         OperatorParam{"shift", false, "on = the shift key is held down with this press", "", ParamType::Switch},
         OperatorParam{"alt", false, "on = the alt key is held down with this press", "", ParamType::Switch}},
        [the_name = std::string(kWindowKeyOperatorName)](const Params &values, const InteractionContext &) {
            return the_input_refusal(the_name, values);
        },
        [the_name = std::string(kWindowKeyOperatorName)](const Params &values, InteractionContext &context) {
            return run_the_window_key(*the_window_of_this_call(), values, the_name);
        }));
    ops.push_back(make_a_window_reading(
        kWindowFocusOperatorName,
        "give the keyboard to one widget of this window, by its name, and read the focus back: the answer names the"
        " widget it reads the keyboard on after the hand-over. A name this window does not know is refused by name"
        " and the focus stays where it was; this is the window's own cell alone (not one byte of the session, the"
        " project file or the undo stack)",
        {OperatorParam{"widget", true,
                       "the name of the widget the keyboard goes to (the refusal of an unknown name lists the names"
                       " this window can hand it to right now)",
                       "", ParamType::Text}},
        [the_name = std::string(kWindowFocusOperatorName)](const Params &values, const InteractionContext &) {
            return the_input_refusal(the_name, values);
        },
        [the_name = std::string(kWindowFocusOperatorName)](const Params &values, ReadingContext &context) {
            return run_the_window_focus(*the_window_of_this_call(), values, the_name);
        }));
    ops.push_back(make_a_window_operator(
        kTimeCellOperatorName,
        "click one cell of the time view by the row's identity and the frame, not by its pixel: the row selects"
        " that one key and the cursor moves to that frame, and the world comes with it (an aggregate row - the"
        " model row and the display-frame groups - selects no key: it moves the cursor and brings the world with it,"
        " because a diamond there means 'this frame has keys')",
        {OperatorParam{"row", true,
                       "which row's key to click, by the identity the row model gives it (bone:<index>, ik:<index>,"
                       " morph:<index>, camera:0, model:0, group:<display frame index>, group:ungrouped,"
                       " group:morph.<category>; a row of a later model carries that model's prefix,"
                       " model:1/bone:3)",
                       "", ParamType::Text},
         OperatorParam{"frame", true, "the frame the diamond stands on, as a whole number", "", ParamType::Integer}},
        [the_name = std::string(kTimeCellOperatorName)](const Params &values, const InteractionContext &) {
            return the_input_refusal(the_name, values);
        },
        [the_name = std::string(kTimeCellOperatorName)](const Params &values, InteractionContext &context) {
            return run_the_time_cell(*the_window_of_this_call(), values, the_name, context.surface);
        }));
    ops.push_back(make_a_window_operator(
        kTimeKeyOperatorName,
        "type one key at the time view: the delete key deletes the ONE key this session has selected (a bone key"
        " through motion_delete_key, a morph key through motion_restore_morph_record, a camera key of the scene's"
        " track through motion_delete_camera_key; exactly one undo step); with no key selected the session refuses"
        " it by name",
        {OperatorParam{"key", true, "which key to type (the values cell lists the one this view judges)", "delete",
                       ParamType::Text}},
        [the_name = std::string(kTimeKeyOperatorName)](const Params &values, const InteractionContext &) {
            return the_input_refusal(the_name, values);
        },
        [the_name = std::string(kTimeKeyOperatorName)](const Params &values, InteractionContext &context) {
            return run_the_time_key(*the_window_of_this_call(), values, the_name, context.surface);
        }));
    ops.push_back(make_a_window_operator(
        kTimeFrameOperatorName,
        "type one text into the time view's frame box and submit it: a whole frame number moves the cursor to"
        " that frame, and a text that is not one is refused by name with the text quoted (the session is not"
        " touched)",
        {OperatorParam{"text", true, "the text the frame box holds, unchanged (the refusal quotes it back)", "",
                       ParamType::Text}},
        [the_name = std::string(kTimeFrameOperatorName)](const Params &values, const InteractionContext &) {
            return the_input_refusal(the_name, values);
        },
        [the_name = std::string(kTimeFrameOperatorName)](const Params &values, InteractionContext &context) {
            return run_the_time_frame(*the_window_of_this_call(), values, the_name, context.surface);
        }));
    ops.push_back(make_a_window_reading(
        kTimeDisplayOperatorName,
        "set the time view's own presentation cells - pixels per frame, the leftmost frame, the first visible"
        " row - and its row filter (selected = the rows the structure view has selected together with their"
        " groups and the model row, with_keys = the rows that have keys, all = every row of the row model);"
        " naming none of them is refused. They are this window's own: no undo entry, no byte of the project file,"
        " and a new session puts them back to their defaults",
        {OperatorParam{"zoom", false, "pixels per whole frame, a whole number above zero (the zoom)", "",
                       ParamType::Integer},
         OperatorParam{"scroll", false, "the leftmost frame column the grid shows, zero or more", "",
                       ParamType::Integer},
         OperatorParam{"scroll_row", false, "the first row the grid shows, counted in visible rows, zero or more", "",
                       ParamType::Integer},
         OperatorParam{"filter", false,
                       "selected = only the rows the structure view has selected, plus their groups and the model"
                       " row (the default), with_keys = the rows that have keys, all = every row of the row model",
                       "selected,with_keys,all", ParamType::Text}},
        [the_name = std::string(kTimeDisplayOperatorName)](const Params &values, const InteractionContext &) {
            return the_input_refusal(the_name, values);
        },
        [the_name = std::string(kTimeDisplayOperatorName)](const Params &values, ReadingContext &context) {
            return run_the_time_display(*the_window_of_this_call(), values, the_name, context.surface);
        }));
    ops.push_back(make_a_window_reading(
        kDividerOperatorName,
        "give one panel of this window that many pixels: viewport and timeline are the two halves of the vertical"
        " divider, panels is the structure dock's own width, console is the console dock's height. The pixels a panel"
        " can take are bounded by its own minimum and by the pane it shares that edge with, and a panel that is not on"
        " screen has none; an unknown panel name, a missing pixel count and a value out of that range are refused by"
        " name. These are this window's own cells: not one undo entry, not one byte of the project file, and every"
        " window starts at its own default",
        {OperatorParam{"panel", /*required=*/true, "which panel gets the pixels (the values cell lists the four)",
                       session::app_panel_names_text(","), ParamType::Text},
         OperatorParam{"pixels", /*required=*/true,
                       "how many pixels that panel gets: a whole number inside what it can take (the answer reports"
                       " the range it used)",
                       "", ParamType::Integer}},
        [the_name = std::string(kDividerOperatorName)](const Params &values, const InteractionContext &) {
            return the_input_refusal(the_name, values);
        },
        [the_name = std::string(kDividerOperatorName)](const Params &values, ReadingContext &context) {
            return run_the_divider(*the_window_of_this_call(), values, the_name, context.surface);
        }));
    return ops;
}

}
}
