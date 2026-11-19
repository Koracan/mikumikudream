#include "gui/interface_support.h"

#include "gui/time_view.h"
#include "gui/window.h"

#include "operators/row_model.h"
#include "operators/values.h"
#include "session/view_write.h"

#include "core/switch.h"

#include <QtCore/QString>
#include <QtGui/QKeyEvent>

#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

using operators::add_operator;
using operators::Answer;
using operators::AnswerData;
using operators::AnswerWith;
using operators::DataType;
using operators::Params;

std::string the_keys_json(const std::vector<session::SelectedKey> &keys) {
    std::string out;
    for (const session::SelectedKey &key : keys) {
        out += (out.empty() ? "" : ",") + std::string("{\"row\":") + a_quoted(key.row) +
               ",\"frame\":" + an_integer(key.frame) + "}";
    }
    return "[" + out + "]";
}

//   The keys the grid paints red: the ones the selection holds that the motion still has. A held key whose motion
//   row went away is still a cell of the value, but there is no diamond to paint.
std::vector<session::SelectedKey> the_selected_keys_the_rows_have(const session::KeySelection &the_keys,
                                                                  const values::RowModel &rows) {
    std::vector<session::SelectedKey> out;
    for (const session::SelectedKey &key : the_keys.keys) {
        const values::Row *row = values::find_row(rows, key.row);
        if (row != nullptr && values::row_holds_a_key(*row, static_cast<int>(key.frame)))
            out.push_back(key);
    }
    return out;
}

std::string the_time_view_text(const TimeView &view, const session::KeySelection &the_keys,
                               const values::RowModel &rows) {
    const TimeView::Display display = view.display();
    std::string drawn;
    for (int slot = 0; slot < view.drawn_count(); ++slot)
        drawn += (drawn.empty() ? "" : ",") + a_quoted(view.drawn_identity(slot));
    const session::SelectedKey main = the_keys.present() ? the_keys.keys.back() : the_keys.anchor;
    return std::string("{\"zoom\":") + an_integer(display.px_per_frame) +
           ",\"scroll\":" + an_integer(display.scroll_frame) + ",\"scroll_row\":" + an_integer(display.scroll_row) +
           ",\"filter\":" + a_quoted(row_filter_name(display.filter)) +
           ",\"rows\":" + an_integer(static_cast<long long>(view.drawn_count())) +
           ",\"start\":" + an_integer(view.start_frame()) + ",\"end\":" + an_integer(view.end_frame()) +
           ",\"frame\":" + an_integer(view.frame()) + ",\"playing\":" + (view.playing() ? "true" : "false") +
           ",\"line_x\":" + an_integer(view.line_x()) + ",\"band_active\":" + (view.band_active() ? "true" : "false") +
           ",\"band_x\":" + an_integer(view.band_rect().x()) + ",\"band_y\":" + an_integer(view.band_rect().y()) +
           ",\"band_width\":" + an_integer(view.band_rect().width()) +
           ",\"band_height\":" + an_integer(view.band_rect().height()) + ",\"drawn\":[" + drawn + "]" +
           ",\"selected_key_present\":" + (the_keys.present() ? "true" : "false") +
           ",\"selected_key_row\":" + a_quoted(main.row) + ",\"selected_key_frame\":" + an_integer(main.frame) +
           ",\"selected_keys\":" + the_keys_json(the_keys.keys) +
           ",\"selected_keys_shown\":" + the_keys_json(the_selected_keys_the_rows_have(the_keys, rows)) +
           ",\"selected_key_anchor_row\":" + a_quoted(the_keys.anchor.row) +
           ",\"selected_key_anchor_frame\":" + an_integer(the_keys.anchor.frame) + "}";
}

const std::vector<operators::DataField> &the_time_view_declaration() {
    static const std::vector<operators::DataField> cells{
        {"zoom", DataType::Integer},
        {"scroll", DataType::Integer},
        {"scroll_row", DataType::Integer},
        {"filter", DataType::Text},
        {"rows", DataType::Integer},
        {"start", DataType::Integer},
        {"end", DataType::Integer},
        {"frame", DataType::Integer},
        {"playing", DataType::Boolean},
        {"line_x", DataType::Integer},
        {"band_active",
         DataType::Boolean,
         false,
         {},
         "whether a rectangle is being dragged over the grid right now: it is drawn while the pointer is held and"
         " gone once it lets go, and the selection it names is written on the let-go"},
        {"band_x", DataType::Integer, false, {}, "the left pixel of that rectangle in the grid, 0 when none is drawn"},
        {"band_y", DataType::Integer, false, {}, "the top pixel of that rectangle in the grid, 0 when none is drawn"},
        {"band_width", DataType::Integer, false, {}, "the width of that rectangle in pixels, 0 when none is drawn"},
        {"band_height", DataType::Integer, false, {}, "the height of that rectangle in pixels, 0 when none is drawn"},
        {"drawn",
         DataType::List,
         false,
         {},
         "the identity of each row this view's filter lets through, in the row table's order: the grid draws the page of"
         " them that fits from scroll_row on"},
        {"selected_key_present",
         DataType::Boolean,
         false,
         {},
         "whether the session holds any selected key: a held key whose motion row went away is still held, but only"
         " the keys the rows still have are painted"},
        {"selected_key_row",
         DataType::Text,
         false,
         {},
         "the row of the main selected key (the last one picked, or the anchor when the set is empty), by the"
         " identity the row model gives it"},
        {"selected_key_frame",
         DataType::Integer,
         false,
         {},
         "the frame of the main selected key, -1 when none is held"},
        {"selected_keys", DataType::List, false, {}, "the selected keys the session holds, in pick order, once each"},
        {"selected_keys_shown",
         DataType::List,
         false,
         {},
         "the selected keys the grid paints red: those of selected_keys that the row still has a key on"},
        {"selected_key_anchor_row",
         DataType::Text,
         false,
         {},
         "the row of the cell the last key click landed on, which a shift click extends from"},
        {"selected_key_anchor_frame", DataType::Integer, false, {}, "the frame of that anchor, -1 when there is none"}};
    return cells;
}

const char *the_phase_name(TimeView::Gesture::Phase phase) {
    switch (phase) {
    case TimeView::Gesture::Phase::Press:
        return "press";
    case TimeView::Gesture::Phase::Drag:
        return "drag";
    case TimeView::Gesture::Phase::Release:
        return "release";
    case TimeView::Gesture::Phase::None:
        break;
    }
    return "none";
}

const char *the_region_name(TimeView::Gesture::Region region) {
    switch (region) {
    case TimeView::Gesture::Region::Names:
        return "names";
    case TimeView::Gesture::Region::Ruler:
        return "ruler";
    case TimeView::Gesture::Region::Grid:
        return "grid";
    case TimeView::Gesture::Region::Outside:
        break;
    }
    return "outside";
}

//   A row the gesture names, or the null a row it does not name is written as: an empty identity is no row at all.
std::string a_named_row(const std::string &identity) {
    return identity.empty() ? std::string("null") : a_quoted(identity);
}

std::string a_counted_key(int frame, int number) { return frame >= 0 ? an_integer(number) : std::string("null"); }

//   The gesture this view holds, as the one answer a script reads: where the press landed, where the pointer stands now,
//   what those two cells name, the diamond the press is on and the rectangle the two cells cover. It says nothing about
//   what the gesture means - that is the script's call, made from this.
std::string the_gesture_text(const TimeView &view) {
    const TimeView::Gesture &gesture = view.gesture();
    const std::string from_row = gesture.names_a_row() ? view.drawn_identity(gesture.from_slot) : std::string();
    const std::string to_row = gesture.to_slot >= 0 ? view.drawn_identity(gesture.to_slot) : std::string();
    const QRect band = gesture.band_rect;
    return std::string("{\"phase\":") + a_quoted(the_phase_name(gesture.phase)) +
           ",\"region\":" + a_quoted(the_region_name(gesture.region)) +
           ",\"pointer\":" + a_quoted(the_region_name(gesture.pointer)) + ",\"from_row\":" + a_named_row(from_row) +
           ",\"from_frame\":" + an_integer(gesture.from_frame) + ",\"to_row\":" + a_named_row(to_row) +
           ",\"to_frame\":" + an_integer(gesture.to_frame) +
           ",\"aggregate\":" + (gesture.aggregate ? "true" : "false") +
           ",\"has_key\":" + (gesture.has_key ? "true" : "false") +
           ",\"key_frame\":" + a_counted_key(gesture.key_frame, gesture.key_frame) +
           ",\"key_x\":" + a_counted_key(gesture.key_frame, gesture.key_x) +
           ",\"key_y\":" + a_counted_key(gesture.key_frame, gesture.key_y) +
           ",\"ctrl\":" + (gesture.ctrl ? "true" : "false") + ",\"shift\":" + (gesture.shift ? "true" : "false") +
           ",\"band\":" + (gesture.band ? "true" : "false") + ",\"band_x\":" + an_integer(band.x()) +
           ",\"band_y\":" + an_integer(band.y()) + ",\"band_width\":" + an_integer(band.width()) +
           ",\"band_height\":" + an_integer(band.height()) + "}";
}

const std::vector<operators::DataField> &the_gesture_declaration() {
    static const std::vector<operators::DataField> cells{
        {"phase",
         DataType::Text,
         false,
         {},
         "which end of the gesture this is: press (the pointer went down), drag (it moved while held) or release (it"
         " came up); none until the pointer has been on the grid"},
        {"region",
         DataType::Text,
         false,
         {},
         "where the press landed: grid (a row of the drawn page), ruler (the frame ruler above the rows), names (the"
         " name column on the left) or outside (not this grid at all). It is the press's region, because that is what"
         " the gesture is"},
        {"pointer",
         DataType::Text,
         false,
         {},
         "where the pointer stands now, in the same names as region: a drag off the grid keeps the shape of the gesture"
         " it started"},
        {"from_row",
         DataType::Text,
         false,
         {},
         "the row the press landed on, by the identity the row model gives it; null when the press named no row (the"
         " ruler, the name column, or the room under the last row)"},
        {"from_frame",
         DataType::Integer,
         false,
         {},
         "the frame column the press landed on, clamped into the timeline the way every cell of this grid is"},
        {"to_row",
         DataType::Text,
         false,
         {},
         "the row the pointer stands on now, clamped to the page the grid draws; null when there is no drawn row"},
        {"to_frame", DataType::Integer, false, {}, "the frame column the pointer stands on now, clamped to that page"},
        {"aggregate",
         DataType::Boolean,
         false,
         {},
         "whether the pressed row folds the rows under it (a model or a display-frame group): its diamond is hollow and"
         " names no key of its own"},
        {"has_key", DataType::Boolean, false, {}, "whether the pressed cell holds a key"},
        {"key_frame",
         DataType::Integer,
         false,
         {},
         "the frame of the diamond the press stands on, null when the pixel is on no diamond (a blank cell)"},
        {"key_x",
         DataType::Integer,
         false,
         {},
         "that diamond's centre across the grid, in pixels; null when there is none"},
        {"key_y",
         DataType::Integer,
         false,
         {},
         "that diamond's centre down the grid, in pixels; null when there is none"},
        {"ctrl", DataType::Boolean, false, {}, "whether the press carried the control key"},
        {"shift", DataType::Boolean, false, {}, "whether the press carried the shift key"},
        {"band",
         DataType::Boolean,
         false,
         {},
         "whether the pointer has been more than the threshold away from where it went down: the one fact that tells a"
         " click from a rectangle once it has come back"},
        {"band_x",
         DataType::Integer,
         false,
         {},
         "the left pixel of the rectangle the two cells cover, 0 when there is none"},
        {"band_y", DataType::Integer, false, {}, "the top pixel of that rectangle, 0 when there is none"},
        {"band_width", DataType::Integer, false, {}, "the width of that rectangle in pixels, 0 when there is none"},
        {"band_height", DataType::Integer, false, {}, "the height of that rectangle in pixels, 0 when there is none"}};
    return cells;
}

}

//   The six calls of this window's time surface: what it shows, how it is drawn, the key it takes, the frame box, the
//   gesture the pointer is making, and the playback. Every one of them is the old front end's own sentence, parameter
//   for parameter; the widget behind them is this tree's, and the gesture is the one call that answers and writes
//   nothing.
void register_the_time_calls() {
    add_operator(a_call_with_data(
        "time_view", "the rows, the columns and the keys the time view shows", {},
        AnswerData{
            "the rows, the columns and the keys the time view shows, with the cells it is scrolled and zoomed by",
            the_time_view_declaration()},
        [](const Params &, const EditData &edit, const session::View &session_view, const session::EditStack &) {
            Answer answer;
            MainWindow *window = the_window_or_nothing("time_view", answer);
            if (window == nullptr)
                return answer;
            answer.reading.shape = operators::AnswerShape::Text;
            const TimeView *view = window->time_view();
            if (view == nullptr) {
                answer.refuse("time_view: this window has no time view widget; nothing was read");
                answer.reading.text = answer.refusal;
                return answer;
            }
            answer.reading.text =
                the_time_view_text(*view, session_view.selection().keys, operators::the_rows_of(edit));
            return answer;
        }));

    add_operator(a_call_with_data(
        "time_display", "how the time view is drawn: its zoom, its first frame column, its first row and its filter",
        {
            {"zoom", false, "pixels per whole frame, a whole number above zero (the zoom)", "",
             operators::ParamType::Integer},
            {"scroll", false, "the leftmost frame column the grid shows, zero or more", "",
             operators::ParamType::Integer},
            {"scroll_row", false, "the first row the grid shows, counted in visible rows, zero or more", "",
             operators::ParamType::Integer},
            {"filter", false,
             "selected = only the rows the structure view has selected, plus what they hang under and"
             " the model row (the default), with_keys = the rows that have a key or that the selection"
             " stands on, all = every row of the row model",
             "selected,with_keys,all", operators::ParamType::Text},
        },
        AnswerData{
            "the rows, the columns and the keys the time view shows, with the cells it is scrolled and zoomed by",
            the_time_view_declaration()},
        [](const Params &params, const EditData &edit, const session::View &session_view, const session::EditStack &) {
            Answer answer;
            MainWindow *window = the_window_or_nothing("time_display", answer);
            if (window == nullptr)
                return answer;
            answer.reading.shape = operators::AnswerShape::Text;
            TimeView *view = window->time_view();
            if (view == nullptr) {
                answer.refuse("time_display: this window has no time view widget; nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            int zoom = -1;
            int scroll = -1;
            int scroll_row = -1;
            int filter = -1;
            for (const std::pair<const char *, int *> one :
                 {std::make_pair("zoom", &zoom), std::make_pair("scroll", &scroll),
                  std::make_pair("scroll_row", &scroll_row)}) {
                if (!operators::param_named(params, one.first))
                    continue;
                const std::string bad = operators::param_integer(params, "time_display", one.first, one.second);
                if (!bad.empty()) {
                    answer.refuse(bad + "; nothing was done");
                    answer.reading.text = answer.refusal;
                    return answer;
                }
            }
            if (operators::param_named(params, "filter")) {
                const std::string name = operators::param_text(params, "filter");
                RowFilter parsed = RowFilter::Selected;
                if (!row_filter_named(name, &parsed)) {
                    answer.refuse("time_display: refusing: '" + name + "' is not a row filter (" +
                                  row_filter_names_text(", ") + "); nothing was done");
                    answer.reading.text = answer.refusal;
                    return answer;
                }
                filter = static_cast<int>(parsed);
            }
            view->set_display(zoom, scroll, scroll_row, filter);
            answer.reading.text =
                the_time_view_text(*view, session_view.selection().keys, operators::the_rows_of(edit));
            return answer;
        }));

    add_operator(a_call_with_data(
        "time_key", "type one key into the time view and answer what it did",
        {
            {"key", true, "which key to type (the values cell lists the one this view judges)", "delete",
             operators::ParamType::Text},
        },
        AnswerData{"the key this call typed, how many presses it took and what it landed on",
                   {{"key", DataType::Text},
                    {"presses", DataType::Integer},
                    {"landed", DataType::Text, false, {}, "the call the press ran, empty when it ran none"}}},
        [](const Params &params, const EditData &, const session::View &, const session::EditStack &) {
            Answer answer;
            MainWindow *window = the_window_or_nothing("time_key", answer);
            if (window == nullptr)
                return answer;
            answer.reading.shape = operators::AnswerShape::Text;
            const std::string key = operators::param_text(params, "key");
            if (key != "delete") {
                answer.refuse("time_key: refusing: '" + key +
                              "' is not a key this view judges (the"
                              " one is delete); nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            TimeView *view = window->time_view();
            if (view == nullptr) {
                answer.refuse("time_key: this window has no time view widget; nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            const std::string before = window->the_last_answer_command();
            const long long presses_before = view->delete_presses();
            view->send_key(Qt::Key_Delete);
            answer.reading.text =
                std::string("{\"key\":") + a_quoted(key) +
                ",\"presses\":" + an_integer(view->delete_presses() - presses_before) + ",\"landed\":" +
                a_quoted(before == window->the_last_answer_command() ? std::string()
                                                                     : window->the_last_answer_command()) +
                "}";
            return answer;
        }));

    add_operator(a_call_with_data(
        "time_frame", "type into the frame box of the time view and answer the frame it took",
        {
            {"text", true, "the text the frame box holds, unchanged (the refusal quotes it back)", "",
             operators::ParamType::Text},
        },
        AnswerData{"the text this call typed and the frame the box took",
                   {{"text", DataType::Text}, {"frame", DataType::Integer}}},
        [](const Params &params, const EditData &, const session::View &view, const session::EditStack &) {
            AnswerWith<session::View> answer;
            answer.view() = view;
            answer.reading.shape = operators::AnswerShape::Text;
            MainWindow *window = the_window_of_this_run();
            TimeView *time_view = window != nullptr ? window->time_view() : nullptr;
            if (time_view == nullptr) {
                answer.refuse("time_frame: this run has no time view, so there is no frame box;"
                              " nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            const std::string text = operators::param_text(params, "text");
            const TimeView::FrameSubmission submitted = time_view->submit_frame_text(QString::fromStdString(text));
            if (!submitted.ok) {
                answer.refuse("time_frame: refusing: " + submitted.problem);
                answer.reading.text = answer.refusal;
                return answer;
            }
            answer.view() = session::write_the_cursor(view, submitted.frame);
            answer.reading.text =
                std::string("{\"text\":") + a_quoted(text) + ",\"frame\":" + an_integer(submitted.frame) + "}";
            return answer;
        }));

    add_operator(a_call_with_data(
        "time_gesture",
        "the gesture the pointer is making over the time view, answered and not acted on: where the press landed, where"
        " the pointer stands now, what those two cells name, the diamond under the press and the rectangle they cover",
        {},
        AnswerData{
            "the gesture this view holds: its two cells, the diamond under the press and the rectangle between them",
            the_gesture_declaration()},
        [](const Params &, const EditData &, const session::View &, const session::EditStack &) {
            Answer answer;
            MainWindow *window = the_window_or_nothing("time_gesture", answer);
            if (window == nullptr)
                return answer;
            answer.reading.shape = operators::AnswerShape::Text;
            const TimeView *view = window->time_view();
            if (view == nullptr) {
                answer.refuse("time_gesture: this window has no time view widget, so there is no gesture to answer;"
                              " nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            answer.reading.text = the_gesture_text(*view);
            return answer;
        }));

    add_operator(a_call_with_data(
        "play", "advance the playback by this many ticks and answer the frame it stands on",
        {
            {"ticks", true,
             "how many ticks to advance (a positive whole number: zero ticks advance nothing and are"
             " refused)",
             "", operators::ParamType::Integer},
        },
        AnswerData{"how far this call advanced the playback and where it landed",
                   {{"ticks", DataType::Integer},
                    {"frame", DataType::Integer},
                    {"start", DataType::Integer},
                    {"end", DataType::Integer}}},
        [](const Params &params, const EditData &edit, const session::View &view, const session::EditStack &) {
            AnswerWith<session::View> answer;
            answer.view() = view;
            answer.reading.shape = operators::AnswerShape::Text;
            int ticks = 0;
            const std::string bad = operators::param_integer(params, "play", "ticks", &ticks);
            if (!bad.empty() || ticks <= 0) {
                answer.refuse(bad.empty() ? "play: refusing: 0 ticks advance nothing; nothing was done"
                                          : bad + "; nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            const std::optional<FrameIndex> camera_end = edit.camera_keys().the_last_frame();
            const int end = static_cast<int>(camera_end.has_value() ? *camera_end : edit.start_frame());
            const int start = static_cast<int>(edit.start_frame());
            int frame = static_cast<int>(view.cursor()) + ticks;
            frame = frame < start ? start : (frame > end ? end : frame);
            answer.view() = session::write_the_cursor(view, frame);
            answer.reading.text = std::string("{\"ticks\":") + an_integer(ticks) + ",\"frame\":" + an_integer(frame) +
                                  ",\"start\":" + an_integer(start) + ",\"end\":" + an_integer(end) + "}";
            return answer;
        }));
}

}
}
