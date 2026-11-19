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

}

//   The six calls of this window's time surface: what it shows, how it is drawn, the key it takes, the frame box, the
//   diamond a call lands on, and the playback. Every one of them is the old front end's own sentence, parameter for
//   parameter; the widget behind them is this tree's.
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
        "time_cell",
        "click one cell of the time view: a key's diamond selects it, a blank cell clears the key set; or name a"
        " rectangle's other corner and let go of a drag there",
        {
            {"row", true,
             "which row's key to click, by the identity the row model gives it (bone:<index>,"
             " ik:<index>, morph:<index>, camera:0, model:0, group:<display frame index>,"
             " group:ungrouped, group:morph.<category>; a row of a later model carries that model's"
             " prefix, model:1/bone:3)",
             "", operators::ParamType::Text},
            {"frame", true, "the frame the diamond stands on, as a whole number", "", operators::ParamType::Integer},
            {"ctrl", false,
             "on = a control click: add this key to the selected set, or take it out when it is already selected;"
             " off = the plain click (the default)",
             "", operators::ParamType::Switch},
            {"shift", false,
             "on = a shift click: add every key that exists in the block of rows and frames between the selected"
             " set's anchor and this cell; off = this one cell (the default)",
             "", operators::ParamType::Switch},
            {"blank", false,
             "on = the pointer landed on no diamond (a blank cell, an aggregate row's hollow mark, or the room under"
             " the last row with an empty --row): the key set is cleared and the cursor stays where it stood; off ="
             " the click names a key's diamond (the default). A pointer needs it because a diamond is centred on its"
             " cell's left edge, so a press just right of the key still lands in the key's own cell and the row and"
             " frame cannot tell the two apart",
             "", operators::ParamType::Switch},
            {"to_row", false,
             "the row the rectangle's other corner stands on, by the same identities --row takes; giving it (with"
             " --to_frame) turns the call into the drag the pointer makes over the grid: every key that exists in"
             " the rows and frames between the two corners is selected, and the cell the drag let go on becomes"
             " the anchor. Neither corner has to hold a key, and a corner on an aggregate row contributes none",
             "", operators::ParamType::Text},
            {"to_frame", false,
             "the frame the rectangle's other corner stands on, as a whole number; it belongs with --to_row", "",
             operators::ParamType::Integer},
        },
        AnswerData{"the cell this call clicked: its row, its frame, and whether that frame folds a whole group",
                   {{"row", DataType::Text}, {"frame", DataType::Integer}, {"aggregate", DataType::Boolean}}},
        [](const Params &params, const EditData &edit, const session::View &view, const session::EditStack &) {
            AnswerWith<session::View> answer;
            answer.view() = view;
            answer.reading.shape = operators::AnswerShape::Text;
            MainWindow *window = the_window_of_this_run();
            TimeView *time_view = window != nullptr ? window->time_view() : nullptr;
            if (time_view == nullptr) {
                answer.refuse("time_cell: this run has no time view, so there is no cell to click;"
                              " nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            const std::string identity = operators::param_text(params, "row");
            int frame = 0;
            const std::string bad = operators::param_integer(params, "time_cell", "frame", &frame);
            if (!bad.empty()) {
                answer.refuse(bad + "; nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            mmdm::Switch ctrl_switch = mmdm::Switch::Off;
            mmdm::Switch shift_switch = mmdm::Switch::Off;
            mmdm::Switch blank_switch = mmdm::Switch::Off;
            for (const std::pair<const char *, mmdm::Switch *> one :
                 {std::make_pair("ctrl", &ctrl_switch), std::make_pair("shift", &shift_switch),
                  std::make_pair("blank", &blank_switch)}) {
                const std::string text = operators::param_text(params, one.first);
                if (text.empty())
                    continue;
                if (!mmdm::parse_switch(text, one.second)) {
                    answer.refuse(std::string("time_cell: refusing: --") + one.first + " takes " +
                                  mmdm::switch_expectation() + " (got '" + text + "'); nothing was done");
                    answer.reading.text = answer.refusal;
                    return answer;
                }
            }
            const bool ctrl = ctrl_switch == mmdm::Switch::On;
            const bool shift = shift_switch == mmdm::Switch::On;
            const bool blank = blank_switch == mmdm::Switch::On;
            //   A blank press under the last row names no row at all: there is no cell there, so the set goes and the
            //   anchor names the frame alone.
            if (blank && identity.empty()) {
                session::Selection selection = view.selection();
                selection.keys.keys.clear();
                selection.keys.anchor = session::SelectedKey{std::string(), static_cast<FrameIndex>(frame)};
                answer.view() = session::write_the_selection(view, selection);
                answer.reading.text =
                    std::string("{\"row\":\"\",\"frame\":") + an_integer(frame) + ",\"aggregate\":false}";
                return answer;
            }
            const values::RowModel &rows = operators::the_rows_of(edit);
            if (find_row(rows, identity) == nullptr) {
                answer.refuse("time_cell: refusing: the row '" + identity + "' is not in this session's row model (" +
                              std::to_string(rows.rows.size()) + " row(s)); nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            const bool a_rectangle =
                operators::param_named(params, "to_row") || operators::param_named(params, "to_frame");
            const std::string to_row = operators::param_text(params, "to_row");
            int to_frame = 0;
            if (a_rectangle) {
                if (to_row.empty() || !operators::param_named(params, "to_frame")) {
                    answer.refuse("time_cell: refusing: a rectangle is named by --to_row and --to_frame together, and"
                                  " one of them is missing; nothing was done");
                    answer.reading.text = answer.refusal;
                    return answer;
                }
                const std::string bad_to = operators::param_integer(params, "time_cell", "to_frame", &to_frame);
                if (!bad_to.empty()) {
                    answer.refuse(bad_to + "; nothing was done");
                    answer.reading.text = answer.refusal;
                    return answer;
                }
                if (find_row(rows, to_row) == nullptr) {
                    answer.refuse("time_cell: refusing: the row '" + to_row + "' is not in this session's row model (" +
                                  std::to_string(rows.rows.size()) + " row(s)); nothing was done");
                    answer.reading.text = answer.refusal;
                    return answer;
                }
            }
            if (a_rectangle) {
                const session::SelectedKey from{identity, static_cast<FrameIndex>(frame)};
                const session::SelectedKey to{to_row, static_cast<FrameIndex>(to_frame)};
                const std::vector<session::SelectedKey> range = values::the_keys_between(rows, from, to);
                const session::Selection selection = session::the_selection_after_a_key_click(
                    view.selection(), to, range, values::SelectMode::Replace, true);
                session::View next = session::write_the_selection(view, selection);
                next = session::write_the_cursor(next, to_frame);
                answer.view() = next;
                const values::Row *from_row = find_row(rows, identity);
                const bool the_row_folds = from_row->identity.kind == values::RowKind::Model ||
                                           from_row->identity.kind == values::RowKind::Group;
                answer.reading.text = std::string("{\"row\":") + a_quoted(identity) +
                                      ",\"frame\":" + an_integer(frame) +
                                      ",\"aggregate\":" + (the_row_folds ? "true" : "false") + "}";
                return answer;
            }
            const TimeView::CellClick landed = time_view->click_cell(identity, frame, blank);
            if (landed == TimeView::CellClick::Unknown) {
                answer.refuse("time_cell: refusing: the row '" + identity +
                              "' is not one the time view draws with its filter; nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            session::Selection selection = view.selection();
            const session::SelectedKey clicked{identity, static_cast<FrameIndex>(frame)};
            if (landed == TimeView::CellClick::Aggregate || landed == TimeView::CellClick::Blank) {
                selection.keys.keys.clear();
                selection.keys.anchor = clicked;
            } else {
                values::SelectMode mode = values::SelectMode::Replace;
                bool extend = false;
                if (ctrl)
                    mode = selection.keys.holds(clicked) ? values::SelectMode::Remove : values::SelectMode::Add;
                else if (shift) {
                    mode = values::SelectMode::Add;
                    extend = true;
                }
                std::vector<session::SelectedKey> range(1, clicked);
                if (extend) {
                    range = values::the_keys_between(rows, selection.keys.anchor, clicked);
                    if (range.empty())
                        range.push_back(clicked);
                }
                selection = session::the_selection_after_a_key_click(selection, clicked, range, mode, extend);
            }
            session::View next = session::write_the_selection(view, selection);
            if (landed == TimeView::CellClick::Selected)
                next = session::write_the_cursor(next, frame);
            answer.view() = next;
            answer.reading.text = std::string("{\"row\":") + a_quoted(identity) + ",\"frame\":" + an_integer(frame) +
                                  ",\"aggregate\":" + (landed == TimeView::CellClick::Aggregate ? "true" : "false") +
                                  "}";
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
