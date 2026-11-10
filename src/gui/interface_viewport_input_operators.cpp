#include "gui/interface_viewport_input_operators.h"

#include "core/env.h"
#include "core/switch.h"
#include "gui/interface_layer_operators.h"
#include "gui/keymap.h"
#include "gui/session_executor.h"
#include "gui/shell.h"
#include "gui/viewport.h"
#include "io/json_writer.h"
#include "operators/interaction_context.h"
#include "operators/registry.h"
#include "session/app_session.h"
#include "core/editor_camera.h"

#include <QtCore/QString>
#include <QtGui/QKeyEvent>

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

bool widget_pixel_corrupt() {
    const char *text = mmdm::environment("MMDM_GIZMO_WIDGET_CORRUPT");
    if (text == nullptr || *text == '\0')
        return false;
    return std::strcmp(text, "off-by-one-pixel") == 0;
}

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
bool the_view_pointer_phase(const std::string &name, ViewPointerPhase *out) {
    if (name == "press") {
        *out = ViewPointerPhase::Press;
        return true;
    }
    if (name == "move") {
        *out = ViewPointerPhase::Drag;
        return true;
    }
    if (name == "release") {
        *out = ViewPointerPhase::Release;
        return true;
    }
    if (name == "wheel") {
        *out = ViewPointerPhase::Wheel;
        return true;
    }
    return false;
}

//  同一个相位有两个名字：参数面上叫 press / move / release / wheel，控件那一侧的读数叫 press / drag /
//  release / wheel。这一处是那两个名字之间唯一的翻译，手按的那条路写进来的就是探针写的那几个数。
const char *the_pointer_param_name(ViewPointerPhase phase) {
    switch (phase) {
    case ViewPointerPhase::Press:
        return "press";
    case ViewPointerPhase::Drag:
        return "move";
    case ViewPointerPhase::Release:
        return "release";
    case ViewPointerPhase::Wheel:
        break;
    }
    return "wheel";
}

std::string the_pointer_number_text(float value) {
    char buffer[32] = {};
    std::snprintf(buffer, sizeof(buffer), "%.6g", static_cast<double>(value));
    return std::string(buffer);
}

bool the_view_pointer_button(const std::string &name, ViewPointerButton *out) {
    if (name.empty() || name == "middle") {
        *out = ViewPointerButton::Middle;
        return true;
    }
    if (name == "left") {
        *out = ViewPointerButton::Left;
        return true;
    }
    if (name == "right") {
        *out = ViewPointerButton::Right;
        return true;
    }
    return false;
}

//  一次指针事件的那几个参数读成控件要的那一件事。算子的上下文规则与它的实现读的是同一段。
std::string the_view_mouse_event(const Params &values, const std::string &name, ViewNavigationEvent *event) {
    const std::string phase = param_text(values, "phase");
    ViewPointerPhase parsed_phase = ViewPointerPhase::Press;
    if (!the_view_pointer_phase(phase, &parsed_phase))
        return name + ": refusing: --phase must be one of press / move / release / wheel (got '" + phase +
               "'); nothing was done";
    event->phase = parsed_phase;
    const std::string button = param_text(values, "button");
    ViewPointerButton parsed_button = ViewPointerButton::Middle;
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
    if (parsed_phase == ViewPointerPhase::Wheel) {
        if (steps == 0)
            return name + ": refusing: --steps 0 scrolls nowhere (a wheel event of zero notches is not a"
                          " zoom); nothing was done";
        event->button = ViewPointerButton::Other;
        event->steps = steps;
    }
    Switch held = Switch::Off;
    parse_switch_or_default(param_text(values, "shift"), Switch::Off, &held);
    event->shift = held == Switch::On;
    return std::string();
}

std::string the_gizmo_mouse_event(const Params &values, const std::string &name, ViewNavigationEvent *event) {
    const std::string phase = param_text(values, "phase");
    if (phase != "press" && phase != "move" && phase != "release")
        return name + ": refusing: --phase must be one of press / move / release (got '" + phase +
               "'); nothing was done";
    event->phase = phase == "press"  ? ViewPointerPhase::Press
                   : phase == "move" ? ViewPointerPhase::Drag
                                     : ViewPointerPhase::Release;
    event->button = ViewPointerButton::Left;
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

session::GizmoHandle translate_handle_of(char axis) {
    if (axis == 'y')
        return session::GizmoHandle::TranslateY;
    if (axis == 'z')
        return session::GizmoHandle::TranslateZ;
    return session::GizmoHandle::TranslateX;
}

session::GizmoHandle rotate_handle_of(char axis) {
    if (axis == 'y')
        return session::GizmoHandle::RotateY;
    if (axis == 'z')
        return session::GizmoHandle::RotateZ;
    return session::GizmoHandle::RotateX;
}

//  一步手势在会话里落的那一行账（哪一类事件）：每一次指针 / 按键之后窗口都记这一行。
std::string the_pointer_command(const session::GizmoOpResult &result) {
    return "pointer_" + (result.kind.empty() ? std::string("event") : result.kind);
}

//  一步手势落在会话里那一行账：窗口在每一次指针 / 按键之后都把它记进会话（这一条调用的答案是它）。
void the_gizmo_outcome_lands(MainWindow &window, session::AppSession &session, const session::GizmoOpResult &result) {
    window.land_the_inner_answer(
        session.note_gizmo_outcome(result, the_pointer_command(result), std::string("mmdm_viewport")));
}

//  这条窗口算子落到的那条会话算子：一次手势 + 增量。它按名走口，与脚本那条路是同一条。
const char *const kMoveViewOperatorName = "move_view";

//  一次指针事件的判词面：哪一相、哪个键、吃没吃、动了多少。会话值一格也不在里面 —— 相位是窗口的。
session::AppOutcome the_pointer_verdict(const ViewNavigationEvent &event, ViewGesture gesture) {
    session::AppOutcome outcome;
    outcome.command = "view_navigation";
    outcome.action = "mmdm_viewport";
    outcome.ok = true;
    outcome.status = "ok";
    outcome.view_nav.attempted = true;
    outcome.view_nav.gesture = view_gesture_name(gesture);
    outcome.view_nav.phase = view_pointer_phase_name(event.phase);
    outcome.view_nav.button = view_pointer_button_name(event.button);
    return outcome;
}

//  只答这一下自己造成的那一格（哪条内层命令落了、成没成）：窗口此刻的样子由那条读数算子答。
OperatorResult the_view_mouse_answer(const std::string &name, const session::AppOutcome &outcome,
                                     const ViewNavigationEvent &event) {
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

//  一次指针事件没有落到它该落的那一处：哪一相、哪个键、为什么。
std::string the_pointer_was_not_taken(const ViewNavigationEvent &event, const std::string &why) {
    return std::string(view_pointer_phase_name(event.phase)) + ":" + view_pointer_button_name(event.button) +
           " at pixel (" + the_pointer_number_text(event.x) + ", " + the_pointer_number_text(event.y) + "): " + why;
}

session::GizmoOpResult the_drag_is_dropped(session::GizmoSession &gizmo, session::GizmoGesture &gesture) {
    return gizmo.cancel_drag(gesture);
}

session::GizmoOpResult the_modal_drag_begins(session::GizmoSession &gizmo, session::GizmoGesture &gesture, bool rotate,
                                             char axis, float px, float py, ViewportSite site) {
    session::GizmoDragSpec spec;
    spec.space = session::GizmoSpace::World;
    if (axis == 0) {
        spec.constraint = session::GizmoConstraint::View;
        spec.handle = rotate ? session::GizmoHandle::RotateView : session::GizmoHandle::TranslateXY;
    } else {
        spec.constraint = session::GizmoConstraint::Axis;
        spec.handle = rotate ? rotate_handle_of(axis) : translate_handle_of(axis);
    }
    return gizmo.begin_modal(gesture, rotate ? session::GizmoHandleMode::Rotate : session::GizmoHandleMode::Translate,
                             spec, px, py, site);
}

} // namespace

float the_pointer_offset() { return widget_pixel_corrupt() ? 1.0f : 0.0f; }

session::GizmoOpResult the_pointer_presses(session::GizmoSession &gizmo, session::GizmoGesture &gesture, float px,
                                           float py, ViewportSite site, session::SelectMode mode) {
    return gesture.grab_armed ? gizmo.press_grab(gesture, px, py, site)
                              : gizmo.press_pointer(gesture, px, py, site, mode);
}

session::GizmoOpResult the_pointer_drags(session::GizmoSession &gizmo, session::GizmoGesture &gesture, float px,
                                         float py, ViewportSite site) {
    return gizmo.move(gesture, px, py, site);
}

session::GizmoOpResult the_pointer_lets_go(session::GizmoSession &gizmo, session::GizmoGesture &gesture,
                                           ViewportSite site) {
    return gizmo.release(gesture, site);
}

std::string the_viewport_input_refusal(const std::string &name, const Params &values) {
    if (const std::string missing = the_window_is_missing(name); !missing.empty())
        return missing;
    if (name == kViewMouseOperatorName) {
        ViewNavigationEvent event;
        return the_view_mouse_event(values, name, &event);
    }
    if (name == kGizmoMouseOperatorName) {
        ViewNavigationEvent event;
        return the_gizmo_mouse_event(values, name, &event);
    }
    if (name == kViewportKeyOperatorName) {
        const std::string key = param_text(values, "key");
        int ignored = 0;
        if (!the_viewport_key(key, &ignored))
            return name + ": refusing: --key must be one of " + the_key_names_text() + " (got '" + key +
                   "'); nothing was done";
    }
    return std::string();
}

OperatorResult run_the_view_mouse(MainWindow &window, session::AppSession &session, const Params &values,
                                  const std::string &name, ViewportSite site) {
    ViewNavigationEvent event;
    if (const std::string bad = the_view_mouse_event(values, name, &event); !bad.empty()) {
        OperatorResult out;
        out.refuse(bad);
        return out;
    }
    Viewport *viewport = window.viewport();
    if (viewport == nullptr)
        return the_refusal(window,
                           session.note_refusal("view_navigation", "mmdm_viewport",
                                                "view navigation: this window has no viewport widget"
                                                " (mmdm_viewport is gone from the skeleton) - there is"
                                                " nowhere to click"),
                           name);
    //  一条拖拽里的一格是一次输入；不在拖拽里的移动不成其为一次输入（它什么都结束不了、什么都不动）。
    if (event.phase == ViewPointerPhase::Drag && !viewport->a_view_drag_is_under_way())
        return the_refusal(
            window,
            session.note_refusal("view_navigation", "mmdm_viewport",
                                 the_pointer_was_not_taken(event, "this move is not part of a drag (a drag starts"
                                                                  " with a press)")),
            name);
    //  一条拖拽的手势由按下那一刻决定：按钮与 shift 在整条拖拽里不变（探针那一步只点名相位）。
    ViewNavigationEvent navigation = event;
    if (event.phase != ViewPointerPhase::Press && event.phase != ViewPointerPhase::Wheel) {
        navigation.button = viewport->the_view_drag_button();
        navigation.shift = viewport->the_view_drag_shift();
    }
    //  指针现场随调用进来：上一个像素与"按下了没有"是窗口自己的那两格，会话不留一份。
    viewport->the_last_pointer(&navigation.last_x, &navigation.last_y);
    navigation.dragged = viewport->a_view_drag_is_under_way();
    const ViewGesture gesture = view_navigation_gesture(navigation.button, navigation.shift, navigation.phase);
    session::AppOutcome outcome;
    if (gesture == ViewGesture::Select || gesture == ViewGesture::None) {
        //  没接住的输入这里不记账：一次输入一条判词，判词由接住它的那条路给（左键 = 拾取 / 手柄）。
        outcome = the_pointer_verdict(navigation, gesture);
        outcome.view_nav.handled = false;
        outcome.message =
            gesture == ViewGesture::Select
                ? std::string("view navigation:") + outcome.view_nav.phase + ":" + outcome.view_nav.button +
                      " is NOT navigation (as in Blender: the left button = select / operator) - this event goes to"
                      " the pick / handle path, and the verdict of it is that path's own (one input, one verdict:"
                      " this layer records nothing for a press it did not handle);"
                      " not a single number of the camera changed (navigation is: middle button orbit / Shift+middle"
                      " button pan / wheel zoom)"
                : std::string("view navigation:") + outcome.view_nav.phase + ":" + outcome.view_nav.button +
                      " is consumed by nobody (there is no context menu today) - the camera did not move and this"
                      " does not go down the pick path either";
    } else if (navigation.phase == ViewPointerPhase::Release) {
        outcome = the_pointer_verdict(navigation, gesture);
        outcome.view_nav.handled = true;
        outcome.view_nav.changed = false;
        outcome.message = std::string("view navigation (") + outcome.view_nav.gesture + "): this drag ended (release " +
                          outcome.view_nav.button + ") - " +
                          (navigation.dragged ? "the numbers of the camera stay at the moment of the release"
                                              : "this button was NEVER pressed: this release is not the end of a drag"
                                                " (the verdict only covers press/drag, this one is stated truthfully)");
    } else {
        //  一次手势 + 增量：按下这一相也有（增量是 0），滚轮的增量在 steps 上。这一条与脚本那条路同一个算子。
        float dx = 0.0f, dy = 0.0f;
        if (navigation.phase == ViewPointerPhase::Drag) {
            dx = navigation.x - navigation.last_x;
            dy = navigation.y - navigation.last_y;
        }
        const EditorCameraGesture which = gesture == ViewGesture::Pan    ? EditorCameraGesture::Pan
                                          : gesture == ViewGesture::Zoom ? EditorCameraGesture::Zoom
                                                                         : EditorCameraGesture::Orbit;
        Params params;
        params["gesture"] = editor_camera_gesture_name(which);
        if (which == EditorCameraGesture::Zoom)
            params["steps"] = std::to_string(navigation.steps);
        else {
            params["dx"] = the_pointer_number_text(dx);
            params["dy"] = the_pointer_number_text(dy);
        }
        OperatorResult result;
        std::string problem;
        const CallStatus status = window.host().call(kMoveViewOperatorName, params, result, "mmdm_viewport", &problem);
        outcome = fold_the_answer(kMoveViewOperatorName, std::string("mmdm_viewport"), status, result, problem);
        //  相位与按钮这两格的所有者是宿主：会话只收这一次手势与增量，它答的那一份里这两格是脚本那一侧的名字。
        outcome.view_nav.attempted = true;
        outcome.view_nav.phase = view_pointer_phase_name(navigation.phase);
        outcome.view_nav.button = view_pointer_button_name(navigation.button);
    }
    //  只有按下与拖动把锚点往前挪（滚轮与松开不动它），与那条拖拽从前记的是同一格。
    if (event.phase == ViewPointerPhase::Press || event.phase == ViewPointerPhase::Drag)
        viewport->note_the_pointer_position(event.x + the_pointer_offset(), event.y + the_pointer_offset());
    const bool handled = outcome.view_nav.handled;
    viewport->note_the_view_navigation(navigation, handled);
    if (event.phase == ViewPointerPhase::Press && handled)
        viewport->note_the_view_drag(true, event);
    if (event.phase == ViewPointerPhase::Release)
        viewport->note_the_view_drag(false, event);
    const session::AppOutcome &landed = window.land_the_inner_answer(std::move(outcome));
    return the_view_mouse_answer(name, landed, event);
}

OperatorResult run_the_gizmo_mouse(MainWindow &window, session::AppSession &session, const Params &values,
                                   const std::string &name, ViewportSite site) {
    ViewNavigationEvent event;
    if (const std::string bad = the_gizmo_mouse_event(values, name, &event); !bad.empty()) {
        OperatorResult out;
        out.refuse(bad);
        return out;
    }
    Viewport *viewport = window.viewport();
    if (viewport == nullptr)
        return the_refusal(window,
                           session.note_refusal("gizmo_mouse", "mmdm_viewport",
                                                "viewport gizmo mouse: this window has no viewport"
                                                " widget (mmdm_viewport is gone from the skeleton)"
                                                " - there is nothing to press"),
                           name);
    session::GizmoSession &gizmo = session.gizmo();
    session::GizmoGesture &gesture = window.host().gesture();
    const float offset = the_pointer_offset();
    const float px = event.x + offset;
    const float py = event.y + offset;
    session::GizmoOpResult result;
    switch (event.phase) {
    case ViewPointerPhase::Press:
        if (viewport->a_modal_drag_is_under_way()) {
            //  模态拖拽里的一次点击就是确认：结束这一条拖拽，候选姿态仍留在会话里（写它的是键位表那条回车的动作）。
            result = the_pointer_lets_go(gizmo, gesture, site);
            viewport->note_the_modal_drag_ends(result);
            break;
        }
        viewport->note_the_pointer_position(px, py);
        result = the_pointer_presses(gizmo, gesture, px, py, site,
                                     event.ctrl ? session::SelectMode::Add : session::SelectMode::Replace);
        viewport->note_the_gizmo_step(event.phase, px, py, result);
        break;
    case ViewPointerPhase::Drag:
        viewport->note_the_pointer_position(px, py);
        if (!gizmo.dragging(gesture))
            return the_refusal(window,
                               session.note_refusal("gizmo_mouse", "mmdm_viewport",
                                                    the_pointer_was_not_taken(event, "this move had no drag to"
                                                                                     " follow (a drag starts with"
                                                                                     " a press)")),
                               name);
        result = the_pointer_drags(gizmo, gesture, px, py, site);
        viewport->note_the_gizmo_step(event.phase, px, py, result);
        break;
    case ViewPointerPhase::Release:
        if (!gizmo.dragging(gesture))
            return the_refusal(window,
                               session.note_refusal("gizmo_mouse", "mmdm_viewport",
                                                    the_pointer_was_not_taken(event, "this release ended no drag (no"
                                                                                     " press is held)")),
                               name);
        result = the_pointer_lets_go(gizmo, gesture, site);
        viewport->note_the_gizmo_step(event.phase, px, py, result);
        break;
    case ViewPointerPhase::Wheel:
        break;
    }
    return the_answer_of_the_inner_command(window.land_the_inner_answer(session.note_gizmo_outcome(
                                               result, the_pointer_command(result), std::string("mmdm_viewport"))),
                                           name);
}

OperatorResult run_the_viewport_key(MainWindow &window, session::AppSession &session, const Params &values,
                                    const std::string &name) {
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
                           session.note_refusal("gizmo_key", "mmdm_viewport",
                                                "viewport key: this window has no viewport widget"
                                                " (mmdm_viewport is gone from the skeleton)"
                                                " - there is nothing to type at"),
                           name);
    const int before = viewport->gizmo_events().events;
    session::GizmoSession &gizmo = session.gizmo();
    session::GizmoGesture &gesture = window.host().gesture();
    const ViewportSite site = window.the_viewport_site();
    float px = 0.0f;
    float py = 0.0f;
    viewport->the_last_pointer(&px, &py);
    GestureKey which = GestureKey::Confirm;
    if (key != Qt::Key_Space) {
        const KeyRow *row = find_key_row(key, /*ctrl=*/false, /*shift=*/false, /*alt=*/false);
        if (row == nullptr || !the_row_is_a_gesture_key(*row, &which)) {
            OperatorResult out;
            out.refuse(name + ": refusing: --key '" + key_name +
                       "' is not a gesture row of this window's keymap; nothing was done");
            return out;
        }
    }
    session::GizmoOpResult result;
    switch (which) {
    case GestureKey::Translate:
    case GestureKey::Rotate: {
        const bool rotate = which == GestureKey::Rotate;
        if (gizmo.dragging(gesture))
            (void)the_drag_is_dropped(gizmo, gesture); // 再按一次是换成另一种拖拽，不是叠上去
        result = the_modal_drag_begins(gizmo, gesture, rotate, 0, px, py, site);
        viewport->note_the_modal_drag_begins(result.ok, rotate, 0, result);
        viewport->note_the_gesture_key(std::string(), false);
        the_gizmo_outcome_lands(window, session, result);
        break;
    }
    case GestureKey::Confirm: {
        const bool ended = gizmo.dragging(gesture);
        if (ended)
            result = the_pointer_lets_go(gizmo, gesture, site);
        viewport->note_the_modal_drag_ends(result);
        viewport->note_the_gesture_key(std::string(), ended);
        window.run_named_action(QString::fromUtf8("mmdm_action_keypose"));
        break;
    }
    case GestureKey::Cancel: {
        if (viewport->a_modal_drag_is_under_way() || gizmo.holding_a_candidate()) {
            result = the_drag_is_dropped(gizmo, gesture);
            viewport->note_the_modal_drag_ends(result);
            the_gizmo_outcome_lands(window, session, result);
        }
        viewport->note_the_gesture_key(std::string(), false);
        break;
    }
    case GestureKey::Axis: {
        if (viewport->a_modal_drag_is_under_way()) {
            const bool rotate = viewport->the_modal_rotate();
            (void)the_drag_is_dropped(gizmo, gesture);
            result = the_modal_drag_begins(gizmo, gesture, rotate, key_name[0], px, py, site);
            viewport->note_the_modal_drag_begins(result.ok, rotate, key_name[0], result);
            viewport->note_the_gesture_key(key_name, false);
            the_gizmo_outcome_lands(window, session, result);
        }
        break;
    }
    }
    //  键位表那一行也读这一次：它说这一下点的是哪一件事（答案那一格的手势与轴从那里来）。
    if (key != Qt::Key_Space) {
        QKeyEvent key_event(QEvent::KeyPress, key, Qt::NoModifier);
        window.hand_the_key_to(*viewport, key_event);
    }
    if (viewport->gizmo_events().events == before) {
        const std::string failure = "viewport key '" + key_name +
                                    "': the widget did NOT take this key (no drag moved and no gesture was opened)"
                                    " - the viewport has no path for that key here, so no key can start a grab";
        return the_refusal(window, session.note_refusal("gizmo_key", "mmdm_viewport", failure), name);
    }
    return the_landed_answer(window, name);
}

ThePointerCall the_pointer_call_of(const ViewNavigationEvent &event) {
    ThePointerCall call;
    const ViewGesture gesture = view_navigation_gesture(event.button, event.shift, event.phase);
    if (gesture == ViewGesture::Select) {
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
    if (event.phase == ViewPointerPhase::Wheel) {
        call.params["steps"] = std::to_string(event.steps);
        return call;
    }
    const char *const button = view_pointer_button_name(event.button);
    if (std::strcmp(button, "other") != 0)
        call.params["button"] = button;
    call.params["shift"] = event.shift ? "on" : "off";
    return call;
}

} // namespace gui
} // namespace mmdm
