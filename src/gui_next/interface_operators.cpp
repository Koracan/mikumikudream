#include "gui_next/interface_operators.h"

#include "core/log_line.h"
#include "operators_next/answer.h"
#include "operators_next/operator.h"
#include "operators_next/registry.h"
#include "session_next/view.h"

#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

using operators::Answer;
using operators::AnswerShape;
using operators::AnswerWith;
using operators::Operator;
using operators::OperatorParam;
using operators::OperatorVisibility;
using operators::Params;
using operators::Writes;

//   One call of this layer: the name, the parameters it declares, and the one implementation the door runs. What it
//   writes is read off the implementation, so a face here is never written by hand.
template <class Implementation>
Operator a_call(const char *name, std::vector<OperatorParam> params, Implementation implementation) {
    Operator op{name, OperatorVisibility::Internal};
    op.set_the_implementation(std::move(implementation));
    op.params = std::move(params);
    return op;
}

//   The one sentence a call of this layer answers with while the window side of it is not wired to the door: the name
//   is in the table, the face is the one the declaration promises, and the answer says plainly that nothing ran.
std::string not_wired(const std::string &name) {
    return name +
           ": refusing: this front end has the name and no answer behind it yet (the window it reads is not wired to the door); nothing was done";
}

Answer an_answer_that_nothing_ran(std::string how) {
    Answer answer;
    answer.refuse(std::move(how));
    answer.reading.text = answer.refusal;
    return answer;
}

Operator a_reading_that_is_not_wired(const char *name, std::vector<OperatorParam> params) {
    const std::string the_name = name;
    return a_call(name, std::move(params),
                  [the_name](const Params &, const EditData &, const session::View &, const session::EditStack &) {
                      return an_answer_that_nothing_ran(not_wired(the_name));
                  });
}

//   The three calls of this layer a reader of the table may find by looking for what it can do rather than by knowing
//   the name: the window itself, the shot, and the language. Everything else here is a row, a panel or a pointer move.
Operator a_visible_reading_that_is_not_wired(const char *name, std::vector<OperatorParam> params) {
    Operator op = a_reading_that_is_not_wired(name, std::move(params));
    op.declaration.visibility = OperatorVisibility::Visible;
    return op;
}

Operator a_view_write_that_is_not_wired(const char *name, std::vector<OperatorParam> params) {
    const std::string the_name = name;
    return a_call(name, std::move(params),
                  [the_name](const Params &, const EditData &, const session::View &view, const session::EditStack &) {
                      AnswerWith<session::View> answer;
                      answer.view() = view;
                      answer.refuse(not_wired(the_name));
                      answer.reading.text = answer.refusal;
                      return answer;
                  });
}

Operator a_document_and_view_write_that_is_not_wired(const char *name, std::vector<OperatorParam> params) {
    const std::string the_name = name;
    return a_call(
        name, std::move(params),
        [the_name](const Params &, const EditData &edit, const session::View &view, const session::EditStack &) {
            return operators::keep_both(AnswerWith<EditData, session::View>(), edit, view, not_wired(the_name));
        });
}

//   The four display switches, read back out of the view: the two writers of this cell are render_display and the
//   overlay row, and neither of them keeps a copy for the window to read.
Answer the_display_switches(const Params &, const EditData &, const session::View &view, const session::EditStack &) {
    const cpu_render::DisplayOptions &display = view.display();
    Answer answer;
    answer.reading.shape = AnswerShape::Switches;
    answer.reading.text = std::string("gizmo=") + (display.gizmo ? "on" : "off") +
                          " grid=" + (display.grid ? "on" : "off") + " axes=" + (display.axes ? "on" : "off") +
                          " overlay=" + (view.overlay() ? "on" : "off");
    answer.log.assign(1, log_line(LogLevel::Ok, "display_switches: " + answer.reading.text +
                                                    "; this is a reading: not one accounting line was written"));
    return answer;
}

Answer the_panel_switches(const Params &, const EditData &, const session::View &view, const session::EditStack &) {
    Answer answer;
    answer.reading.shape = AnswerShape::Switches;
    answer.reading.text = session::the_view_flags_text(view.panels());
    answer.log.assign(1, log_line(LogLevel::Ok, "panel_switches: " + answer.reading.text +
                                                    "; this is a reading: not one accounting line was written"));
    return answer;
}

Answer the_playback(const Params &, const EditData &, const session::View &view, const session::EditStack &) {
    Answer answer;
    answer.reading.shape = AnswerShape::Switches;
    answer.reading.text = std::string("playing=") + (view.playing() ? "on" : "off");
    answer.log.assign(1, log_line(LogLevel::Ok, "playback: " + answer.reading.text +
                                                    "; this is a reading: not one accounting line was written"));
    return answer;
}

}

void register_the_interface_operators() {
    add_operator(a_call("display_switches", {}, the_display_switches));
    add_operator(a_call("panel_switches", {}, the_panel_switches));
    add_operator(a_call("playback", {}, the_playback));

    // The calls whose answer writes nothing of the three values.
    //   ask_choice
    add_operator(a_reading_that_is_not_wired(
        "ask_choice",
        {
            {"question", true, "the question to put to the person", "", operators::ParamType::Text},
            {"options", true,
             "the answers this question takes, separated by commas (an empty list names no answer at all, and a question with no answer is refused)",
             "", operators::ParamType::Text},
        }));
    //   ask_path
    add_operator(a_reading_that_is_not_wired(
        "ask_path",
        {
            {"kind", true, "which kind of file dialog to ask for (this build declares the kinds listed here)",
             "open-model,open-motion,open-project,save-project,export-baked-vmd", operators::ParamType::Text},
        }));
    //   camera_gizmo
    add_operator(a_reading_that_is_not_wired("camera_gizmo", {}));
    //   capability_table
    add_operator(a_reading_that_is_not_wired("capability_table", {}));
    //   close_window
    add_operator(a_reading_that_is_not_wired("close_window", {}));
    //   console
    add_operator(a_reading_that_is_not_wired(
        "console", {
                       {"code", true, "the Python to run, unchanged (the console panel keeps the namespace)", "",
                        operators::ParamType::Text},
                   }));
    //   divider
    add_operator(a_reading_that_is_not_wired(
        "divider",
        {
            {"panel", true, "which panel gets the pixels (the values cell lists the four)",
             "viewport,timeline,panels,console", operators::ParamType::Text},
            {"pixels", true,
             "how many pixels that panel gets: a whole number inside what it can take (the answer reports the range it used)",
             "", operators::ParamType::Integer},
        }));
    //   help_about
    add_operator(a_reading_that_is_not_wired("help_about", {}));
    //   help_usage
    add_operator(a_reading_that_is_not_wired("help_usage", {}));
    //   keymap
    add_operator(a_reading_that_is_not_wired("keymap", {}));
    //   pixel_of
    add_operator(a_reading_that_is_not_wired(
        "pixel_of", {
                        {"bone", true, "which bone, by the index the session's own bone list gives it", "",
                         operators::ParamType::Integer},
                    }));
    //   refresh_widgets
    add_operator(a_reading_that_is_not_wired("refresh_widgets", {}));
    //   screenshot
    add_operator(a_visible_reading_that_is_not_wired(
        "screenshot", {
                          {"path", true, "where to write the PNG of the whole window", "", operators::ParamType::Text},
                      }));
    //   set_language
    add_operator(a_visible_reading_that_is_not_wired(
        "set_language",
        {
            {"language", true, "which language to put this window into (the values cell lists the ones this build has)",
             "en,zh", operators::ParamType::Text},
        }));
    //   structure_display
    add_operator(a_reading_that_is_not_wired(
        "structure_display", {
                                 {"object", true, "the width in pixels of the object column (the row's own name)", "",
                                  operators::ParamType::Integer},
                                 {"kind", true, "the width in pixels of the kind column (what kind of row it is)", "",
                                  operators::ParamType::Integer},
                                 {"keys", true, "the width in pixels of the keys column (how many keys that row has)",
                                  "", operators::ParamType::Integer},
                             }));
    //   structure_key
    add_operator(a_reading_that_is_not_wired(
        "structure_key", {
                             {"key", true, "which key to type (the values cell lists the one this view judges)",
                              "delete", operators::ParamType::Text},
                         }));
    //   structure_menu
    add_operator(a_reading_that_is_not_wired(
        "structure_menu",
        {
            {"row", true,
             "which row to right-click, by the identity the row model gives it (model:0, bone:<index>, camera:0, group:<display frame index>, morph:<index>; a row of a later model carries that model's prefix, model:1/bone:3)",
             "", operators::ParamType::Text},
            {"item", false,
             "which item of that row's menu to choose (0 is the first); without it the call only opens the menu and answers what it holds",
             "", operators::ParamType::Integer},
        }));
    //   structure_view
    add_operator(a_reading_that_is_not_wired("structure_view", {}));
    //   time_display
    add_operator(a_reading_that_is_not_wired(
        "time_display",
        {
            {"zoom", false, "pixels per whole frame, a whole number above zero (the zoom)", "",
             operators::ParamType::Integer},
            {"scroll", false, "the leftmost frame column the grid shows, zero or more", "",
             operators::ParamType::Integer},
            {"scroll_row", false, "the first row the grid shows, counted in visible rows, zero or more", "",
             operators::ParamType::Integer},
            {"filter", false,
             "selected = only the rows the structure view has selected, plus their groups and the model row (the default), with_keys = the rows that have keys, all = every row of the row model",
             "selected,with_keys,all", operators::ParamType::Text},
        }));
    //   time_key
    add_operator(a_reading_that_is_not_wired(
        "time_key", {
                        {"key", true, "which key to type (the values cell lists the one this view judges)", "delete",
                         operators::ParamType::Text},
                    }));
    //   time_view
    add_operator(a_reading_that_is_not_wired("time_view", {}));
    //   trigger_action
    add_operator(a_reading_that_is_not_wired(
        "trigger_action",
        {
            {"action", true,
             "the stable name of the action to trigger (or of a panel switch); the refusal of an unknown name lists every name this window knows",
             "", operators::ParamType::Text},
        }));
    //   viewport_ledger
    add_operator(a_reading_that_is_not_wired("viewport_ledger", {}));
    //   widgets
    add_operator(a_reading_that_is_not_wired("widgets", {}));
    //   window
    add_operator(a_visible_reading_that_is_not_wired("window", {}));
    //   window_focus
    add_operator(a_reading_that_is_not_wired(
        "window_focus",
        {
            {"widget", true,
             "the name of the widget the keyboard goes to (the refusal of an unknown name lists the names this window can hand it to right now)",
             "", operators::ParamType::Text},
        }));
    //   window_key
    add_operator(a_reading_that_is_not_wired(
        "window_key",
        {
            {"key", true, "which key to press, by name (a single letter, or one of the named keys the refusal lists)",
             "", operators::ParamType::Text},
            {"ctrl", false, "on = the control key is held down with this press", "", operators::ParamType::Switch},
            {"shift", false, "on = the shift key is held down with this press", "", operators::ParamType::Switch},
            {"alt", false, "on = the alt key is held down with this press", "", operators::ParamType::Switch},
        }));

    // The calls whose answer writes the view and nothing else.
    //   beat_viewport
    add_operator(a_view_write_that_is_not_wired("beat_viewport", {}));
    //   play
    add_operator(a_view_write_that_is_not_wired(
        "play", {
                    {"ticks", true,
                     "how many ticks to advance (a positive whole number: zero ticks advance nothing and are refused)",
                     "", operators::ParamType::Integer},
                }));
    //   structure_row
    add_operator(a_view_write_that_is_not_wired(
        "structure_row",
        {
            {"row", true,
             "which row to click, by the identity the row model gives it (model:0, bone:<index>, ik:<index>, group:<display frame index>, group:ungrouped, group:morph.<category> or morph:<index>; a row of a later model carries that model's prefix, model:1/bone:3)",
             "", operators::ParamType::Text},
            {"mode", false,
             "how this click changes the selection: replace clears the set and selects this row, add puts it into the set (the last one clicked becomes the main selection), remove takes it out. The default is replace (a plain click)",
             "replace,add,remove", operators::ParamType::Text},
        }));
    //   time_cell
    add_operator(a_view_write_that_is_not_wired(
        "time_cell",
        {
            {"row", true,
             "which row's key to click, by the identity the row model gives it (bone:<index>, ik:<index>, morph:<index>, camera:0, model:0, group:<display frame index>, group:ungrouped, group:morph.<category>; a row of a later model carries that model's prefix, model:1/bone:3)",
             "", operators::ParamType::Text},
            {"frame", true, "the frame the diamond stands on, as a whole number", "", operators::ParamType::Integer},
        }));
    //   time_frame
    add_operator(a_view_write_that_is_not_wired(
        "time_frame", {
                          {"text", true, "the text the frame box holds, unchanged (the refusal quotes it back)", "",
                           operators::ParamType::Text},
                      }));
    //   view_mouse
    add_operator(a_view_write_that_is_not_wired(
        "view_mouse",
        {
            {"phase", true, "which phase of the pointer this is (the values cell lists the four)",
             "press,move,release,wheel", operators::ParamType::Text},
            {"button", false, "which button is held down (a wheel event carries none of them)", "left,middle,right",
             operators::ParamType::Text},
            {"x", false, "the pixel the pointer is at, horizontal", "", operators::ParamType::Number},
            {"y", false, "the pixel the pointer is at, vertical", "", operators::ParamType::Number},
            {"steps", false, "how many wheel notches this event is (the wheel phase only; it may be negative)", "",
             operators::ParamType::Integer},
            {"shift", false,
             "on = the shift key is held down with this event (shift + middle pans, plain middle orbits)", "",
             operators::ParamType::Switch},
        }));

    // The calls whose answer writes the edit data and the view.
    //   gizmo_mouse
    add_operator(a_document_and_view_write_that_is_not_wired(
        "gizmo_mouse",
        {
            {"phase", true, "which phase of the pointer this is (the values cell lists the three)",
             "press,move,release", operators::ParamType::Text},
            {"x", true, "the pixel the pointer is at, horizontal", "", operators::ParamType::Number},
            {"y", true, "the pixel the pointer is at, vertical", "", operators::ParamType::Number},
            {"ctrl", false,
             "on = the control key is held down with this event (a press on a bone then adds it to the selection instead of replacing the selection with it)",
             "", operators::ParamType::Switch},
        }));
    //   properties_field
    add_operator(a_document_and_view_write_that_is_not_wired(
        "properties_field",
        {
            {"component", true,
             "which field of the panel to drive: one of the seven pose components, morph for the weight of the morph the session has selected, or one of the scene camera's numbers (the values cell lists them)",
             "px,py,pz,rx,ry,rz,rw,morph,camera_look_at_x,camera_look_at_y,camera_look_at_z,camera_angle_x,camera_angle_y,camera_angle_z,camera_distance,camera_fov,camera_perspective",
             operators::ParamType::Text},
            {"phase", true, "which part of editing this is (the values cell lists the six)",
             "typing,step,commit,blur,cancel,toggle", operators::ParamType::Text},
            {"text", false,
             "what the field holds after this typing (the typing phase: empty is a field whose text was selected and deleted), or how many notches one press of a step key means (the step phase)",
             "", operators::ParamType::Text},
        }));
    //   viewport_key
    add_operator(a_document_and_view_write_that_is_not_wired(
        "viewport_key", {
                            {"key", true, "which key to type (the values cell lists the eight)",
                             "g,r,x,y,z,escape,return,space", operators::ParamType::Text},
                        }));
}

}
}
