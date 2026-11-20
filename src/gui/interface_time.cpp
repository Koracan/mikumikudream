#include "gui/interface_support.h"

#include "gui/time_view.h"
#include "gui/window.h"

#include "operators/row_model.h"
#include "operators/values.h"
#include "session/view_write.h"

#include "core/switch.h"

#include <QtCore/QRect>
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
using operators::AnswerWith;
using operators::OperatorData;
using operators::Params;

//   The keys the grid paints red: the ones the selection holds that the motion still has. A held key whose motion
//   row went away is still a cell of the value, but there is no diamond to paint.
session::SelectedKeys selected_keys_the_rows_have(const session::KeySelection &the_keys, const values::RowModel &rows) {
    session::SelectedKeys out;
    the_keys.keys.for_each([&](const session::SelectedKey &key) {
        const values::Row *row = values::find_row(rows, key.row);
        if (row != nullptr && values::row_holds_a_key(*row, static_cast<int>(key.frame)))
            out = out.push_back(key);
    });
    return out;
}

//   What the time view shows, cell by cell: the page it draws, the keys the session holds and the rectangle a drag
//   covers. It is read off the widget once, so the two calls that answer it write one set of values.
struct TimeViewFacts {
    int zoom = 0;
    int scroll = 0;
    int scroll_row = 0;
    std::string filter;
    long long rows = 0;
    int start = 0;
    int end = 0;
    int frame = 0;
    bool playing = false;
    int line_x = 0;
    bool band_active = false;
    QRect band;
    std::vector<std::string> drawn;
    session::SelectedKeys selected;
    session::SelectedKeys shown;
    session::SelectedKey main;
    session::SelectedKey anchor;
};

void write_the_held_keys(OperatorData &data, const session::SelectedKeys &keys) {
    data.begin_array();
    keys.for_each([&data](const session::SelectedKey &key) {
        data.begin_object();
        data.key("row").text(key.row);
        data.key("frame").integer(key.frame);
        data.end_object();
    });
    data.end_array();
}

void write_the_time_view_data(OperatorData &data, const TimeViewFacts &facts) {
    data.key("zoom").integer(facts.zoom);
    data.key("scroll").integer(facts.scroll);
    data.key("scroll_row").integer(facts.scroll_row);
    data.key("filter").text(facts.filter);
    data.key("rows").integer(facts.rows);
    data.key("start").integer(facts.start);
    data.key("end").integer(facts.end);
    data.key("frame").integer(facts.frame);
    data.key("playing").truth(facts.playing);
    data.key("line_x").integer(facts.line_x);
    data.key("band_active").truth(facts.band_active);
    data.key("band_x").integer(facts.band.x());
    data.key("band_y").integer(facts.band.y());
    data.key("band_width").integer(facts.band.width());
    data.key("band_height").integer(facts.band.height());
    data.key("drawn").begin_array();
    for (const std::string &identity : facts.drawn)
        data.text(identity);
    data.end_array();
    data.key("selected_key_present").truth(!facts.selected.empty());
    data.key("selected_key_row").text(facts.main.row);
    data.key("selected_key_frame").integer(facts.main.frame);
    data.key("selected_keys");
    write_the_held_keys(data, facts.selected);
    data.key("selected_keys_shown");
    write_the_held_keys(data, facts.shown);
    data.key("selected_key_anchor_row").text(facts.anchor.row);
    data.key("selected_key_anchor_frame").integer(facts.anchor.frame);
}

TimeViewFacts time_view_facts_of(const TimeView &view, const session::KeySelection &the_keys,
                                 const values::RowModel &rows) {
    const TimeView::Display display = view.display();
    TimeViewFacts facts;
    facts.zoom = display.px_per_frame;
    facts.scroll = display.scroll_frame;
    facts.scroll_row = display.scroll_row;
    facts.filter = row_filter_name(display.filter);
    facts.rows = static_cast<long long>(view.drawn_count());
    facts.start = view.start_frame();
    facts.end = view.end_frame();
    facts.frame = view.frame();
    facts.playing = view.playing();
    facts.line_x = view.line_x();
    facts.band_active = view.band_active();
    facts.band = view.band_rect();
    facts.drawn.reserve(static_cast<std::size_t>(view.drawn_count()));
    for (int slot = 0; slot < view.drawn_count(); ++slot)
        facts.drawn.push_back(view.drawn_identity(slot));
    facts.selected = the_keys.keys;
    facts.shown = selected_keys_the_rows_have(the_keys, rows);
    facts.main = the_keys.main();
    facts.anchor = the_keys.anchor;
    return facts;
}

//   A page with one row drawn and one key held: the declaration carries the fields of an element, which an empty list
//   would leave out.
TimeViewFacts a_time_view_with_a_row() {
    TimeViewFacts facts;
    facts.filter = row_filter_name(RowFilter::Selected);
    facts.drawn.push_back(std::string());
    session::SelectedKey key;
    key.row = "model:0/bone:0";
    key.frame = 0;
    facts.selected = facts.selected.push_back(key);
    facts.shown = facts.selected;
    facts.main = key;
    facts.anchor = key;
    return facts;
}

const char *phase_name(TimeView::Gesture::Phase phase) {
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

const char *region_name(TimeView::Gesture::Region region) {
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

//   The gesture this view holds: where the press landed, where the pointer stands now, what those two cells name, the
//   diamond the press is on and the rectangle the two cells cover. It says nothing about what the gesture means - that
//   is the script's call, made from this.
struct GestureFacts {
    std::string phase;
    std::string region;
    std::string pointer;
    std::string from_row;
    int from_frame = 0;
    std::string to_row;
    int to_frame = 0;
    bool aggregate = false;
    bool has_key = false;
    int key_frame = -1;
    int key_x = 0;
    int key_y = 0;
    bool ctrl = false;
    bool shift = false;
    bool band = false;
    QRect band_rect;
};

//   A row the gesture does not name is no row at all, and a pixel on no diamond is no diamond: both are written as the
//   null they are instead of the empty string that would name a row.
void write_the_gesture_data(OperatorData &data, const GestureFacts &facts) {
    data.key("phase").text(facts.phase);
    data.key("region").text(facts.region);
    data.key("pointer").text(facts.pointer);
    if (facts.from_row.empty())
        data.key("from_row").null();
    else
        data.key("from_row").text(facts.from_row);
    data.key("from_frame").integer(facts.from_frame);
    if (facts.to_row.empty())
        data.key("to_row").null();
    else
        data.key("to_row").text(facts.to_row);
    data.key("to_frame").integer(facts.to_frame);
    data.key("aggregate").truth(facts.aggregate);
    data.key("has_key").truth(facts.has_key);
    const bool on_a_diamond = facts.key_frame >= 0;
    data.key("key_frame");
    if (on_a_diamond)
        data.integer(facts.key_frame);
    else
        data.null();
    data.key("key_x");
    if (on_a_diamond)
        data.integer(facts.key_x);
    else
        data.null();
    data.key("key_y");
    if (on_a_diamond)
        data.integer(facts.key_y);
    else
        data.null();
    data.key("ctrl").truth(facts.ctrl);
    data.key("shift").truth(facts.shift);
    data.key("band").truth(facts.band);
    data.key("band_x").integer(facts.band_rect.x());
    data.key("band_y").integer(facts.band_rect.y());
    data.key("band_width").integer(facts.band_rect.width());
    data.key("band_height").integer(facts.band_rect.height());
}

GestureFacts gesture_facts_of(const TimeView &view) {
    const TimeView::Gesture &gesture = view.gesture();
    GestureFacts facts;
    facts.phase = phase_name(gesture.phase);
    facts.region = region_name(gesture.region);
    facts.pointer = region_name(gesture.pointer);
    if (gesture.names_a_row())
        facts.from_row = view.drawn_identity(gesture.from_slot);
    if (gesture.to_slot >= 0)
        facts.to_row = view.drawn_identity(gesture.to_slot);
    facts.from_frame = gesture.from_frame;
    facts.to_frame = gesture.to_frame;
    facts.aggregate = gesture.aggregate;
    facts.has_key = gesture.has_key;
    facts.key_frame = gesture.key_frame;
    facts.key_x = gesture.key_x;
    facts.key_y = gesture.key_y;
    facts.ctrl = gesture.ctrl;
    facts.shift = gesture.shift;
    facts.band = gesture.band;
    facts.band_rect = gesture.band_rect;
    return facts;
}

GestureFacts a_gesture_on_a_key() {
    GestureFacts facts;
    facts.phase = phase_name(TimeView::Gesture::Phase::Press);
    facts.region = region_name(TimeView::Gesture::Region::Grid);
    facts.pointer = region_name(TimeView::Gesture::Region::Grid);
    facts.from_row = "model:0/bone:0";
    facts.to_row = "model:0/bone:0";
    facts.key_frame = 0;
    return facts;
}

//   One key typed into the view: which key, how many presses it took and the call it landed on.
void write_the_time_key_data(OperatorData &data, const std::string &key, long long presses, const std::string &landed) {
    data.key("key").text(key);
    data.key("presses").integer(presses);
    data.key("landed").text(landed);
}

//   One text typed into the frame box, and the frame it took.
void write_the_time_frame_data(OperatorData &data, const std::string &text, long long frame) {
    data.key("text").text(text);
    data.key("frame").integer(frame);
}

//   One text typed into the start box, and the frame the box handed on: what the timeline's start frame became is a
//   reading's answer, because the cell's write lands on a later turn of this window's own publish.
void write_the_time_start_data(OperatorData &data, const std::string &text, long long frame) {
    data.key("text").text(text);
    data.key("frame").integer(frame);
}

//   How far the playback was advanced and where it landed inside the track.
void write_the_play_data(OperatorData &data, long long ticks, long long frame, long long start, long long end) {
    data.key("ticks").integer(ticks);
    data.key("frame").integer(frame);
    data.key("start").integer(start);
    data.key("end").integer(end);
}

}

//   The six calls of this window's time surface: what it shows, how it is drawn, the key it takes, the frame box, the
//   gesture the pointer is making, and the playback. The widget behind them is this tree's, and the gesture is the one
//   call that answers and writes nothing.
void register_the_time_calls() {
    add_operator(a_call_with_data(
        "time_view", "the rows, the columns and the keys the time view shows", {},
        [](io::DataSink &sink) {
            OperatorData data(sink);
            write_the_time_view_data(data, a_time_view_with_a_row());
        },
        [](const Params &, OperatorData data, const EditData &edit, const session::View &session_view,
           const session::EditStack &) {
            Answer answer;
            MainWindow *window = window_or_nothing("time_view", answer);
            if (window == nullptr)
                return answer;
            const TimeView *view = window->time_view();
            if (view == nullptr) {
                answer.refuse("time_view: this window has no time view widget; nothing was read");
                return answer;
            }
            write_the_time_view_data(
                data, time_view_facts_of(*view, session_view.selection().keys, operators::rows_of(edit)));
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
        [](io::DataSink &sink) {
            OperatorData data(sink);
            write_the_time_view_data(data, a_time_view_with_a_row());
        },
        [](const Params &params, OperatorData data, const EditData &edit, const session::View &session_view,
           const session::EditStack &) {
            Answer answer;
            MainWindow *window = window_or_nothing("time_display", answer);
            if (window == nullptr)
                return answer;
            TimeView *view = window->time_view();
            if (view == nullptr) {
                answer.refuse("time_display: this window has no time view widget; nothing was done");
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
                *one.second = static_cast<int>(operators::param_integer(params, one.first));
            }
            if (operators::param_named(params, "filter")) {
                const std::string name{operators::param_text(params, "filter")};
                RowFilter parsed = RowFilter::Selected;
                if (!row_filter_named(name, &parsed)) {
                    answer.refuse("time_display: refusing: '" + name + "' is not a row filter (" +
                                  row_filter_names_text(", ") + "); nothing was done");
                    return answer;
                }
                filter = static_cast<int>(parsed);
            }
            view->set_display(zoom, scroll, scroll_row, filter);
            write_the_time_view_data(
                data, time_view_facts_of(*view, session_view.selection().keys, operators::rows_of(edit)));
            return answer;
        }));

    add_operator(a_call_with_data(
        "time_key", "type one key into the time view and answer what it did",
        {
            {"key", true, "which key to type (the values cell lists the one this view judges)", "delete",
             operators::ParamType::Text},
        },
        [](io::DataSink &sink) {
            OperatorData data(sink);
            write_the_time_key_data(data, std::string(), 0, std::string());
        },
        [](const Params &params, OperatorData data, const EditData &, const session::View &,
           const session::EditStack &) {
            Answer answer;
            MainWindow *window = window_or_nothing("time_key", answer);
            if (window == nullptr)
                return answer;
            const std::string key{operators::param_text(params, "key")};
            if (key != "delete") {
                answer.refuse("time_key: refusing: '" + key +
                              "' is not a key this view judges (the"
                              " one is delete); nothing was done");
                return answer;
            }
            TimeView *view = window->time_view();
            if (view == nullptr) {
                answer.refuse("time_key: this window has no time view widget; nothing was done");
                return answer;
            }
            const std::string before = window->last_answer_command();
            const long long presses_before = view->delete_presses();
            view->send_key(Qt::Key_Delete);
            const std::string landed =
                before == window->last_answer_command() ? std::string() : window->last_answer_command();
            write_the_time_key_data(data, key, view->delete_presses() - presses_before, landed);
            return answer;
        }));

    add_operator(a_call_with_data(
        "time_frame", "type into the frame box of the time view and answer the frame it took",
        {
            {"text", true, "the text the frame box holds, unchanged (the refusal quotes it back)", "",
             operators::ParamType::Text},
        },
        [](io::DataSink &sink) {
            OperatorData data(sink);
            write_the_time_frame_data(data, std::string(), 0);
        },
        [](const Params &params, OperatorData data, const EditData &, const session::View &view,
           const session::EditStack &) {
            AnswerWith<session::View> answer;
            answer.view() = view;
            MainWindow *window = window_of_this_run();
            TimeView *time_view = window != nullptr ? window->time_view() : nullptr;
            if (time_view == nullptr) {
                answer.refuse("time_frame: this run has no time view, so there is no frame box;"
                              " nothing was done");
                return answer;
            }
            const std::string text{operators::param_text(params, "text")};
            const TimeView::FrameSubmission submitted = time_view->submit_frame_text(QString::fromStdString(text));
            if (!submitted.ok) {
                answer.refuse("time_frame: refusing: " + submitted.problem);
                return answer;
            }
            answer.view() = session::write_the_cursor(view, submitted.frame);
            write_the_time_frame_data(data, text, submitted.frame);
            return answer;
        }));

    add_operator(a_call_with_data(
        "time_start",
        "type into the start box of the time view and answer the words it held and the frame it handed on",
        {
            {"text", true, "the text the start box holds, unchanged (the refusal quotes it back)", "",
             operators::ParamType::Text},
        },
        [](io::DataSink &sink) {
            OperatorData data(sink);
            write_the_time_start_data(data, std::string(), 0);
        },
        [](const Params &params, OperatorData data, const EditData &, const session::View &,
           const session::EditStack &) {
            Answer answer;
            MainWindow *window = window_of_this_run();
            TimeView *time_view = window != nullptr ? window->time_view() : nullptr;
            if (time_view == nullptr) {
                answer.refuse("time_start: this run has no time view, so there is no start box; nothing was done");
                return answer;
            }
            const std::string text{operators::param_text(params, "text")};
            const TimeView::FrameSubmission submitted = time_view->submit_start_text(QString::fromStdString(text));
            if (!submitted.ok) {
                answer.refuse("time_start: refusing: " + submitted.problem);
                return answer;
            }
            write_the_time_start_data(data, text, submitted.frame);
            return answer;
        }));

    add_operator(a_call_with_data(
        "time_gesture",
        "the gesture the pointer is making over the time view, answered and not acted on: where the press landed, where"
        " the pointer stands now, what those two cells name, the diamond under the press and the rectangle they cover",
        {},
        [](io::DataSink &sink) {
            OperatorData data(sink);
            write_the_gesture_data(data, a_gesture_on_a_key());
        },
        [](const Params &, OperatorData data, const EditData &, const session::View &, const session::EditStack &) {
            Answer answer;
            MainWindow *window = window_or_nothing("time_gesture", answer);
            if (window == nullptr)
                return answer;
            const TimeView *view = window->time_view();
            if (view == nullptr) {
                answer.refuse("time_gesture: this window has no time view widget, so there is no gesture to answer;"
                              " nothing was done");
                return answer;
            }
            write_the_gesture_data(data, gesture_facts_of(*view));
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
        [](io::DataSink &sink) {
            OperatorData data(sink);
            write_the_play_data(data, 0, 0, 0, 0);
        },
        [](const Params &params, OperatorData data, const EditData &edit, const session::View &view,
           const session::EditStack &) {
            AnswerWith<session::View> answer;
            answer.view() = view;
            const int ticks = static_cast<int>(operators::param_integer(params, "ticks"));
            if (ticks <= 0) {
                answer.refuse("play: refusing: 0 ticks advance nothing; nothing was done");
                return answer;
            }
            const int end = static_cast<int>(operators::max_key_frame(edit));
            const int start = static_cast<int>(edit.start_frame());
            int frame = static_cast<int>(view.cursor()) + ticks;
            frame = frame < start ? start : (frame > end ? end : frame);
            answer.view() = session::write_the_cursor(view, frame);
            write_the_play_data(data, ticks, frame, start, end);
            return answer;
        }));
}

}
}
