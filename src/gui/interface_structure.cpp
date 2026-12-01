#include "gui/interface_support.h"

#include "gui/language.h"
#include "gui/structure_view.h"
#include "gui/window.h"

#include "core/text_builder.h"
#include "operators/row_model.h"
#include "session/view_write.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QString>
#include <QtGui/QKeyEvent>

#include <algorithm>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

//   The one key the structure view judges: the values cell a script reads and the key a press lands on are this line.
constexpr const char *kTheKeyThisViewJudges = "delete";

using operators::add_operator;
using operators::Answer;
using operators::AnswerWith;
using operators::OperatorData;
using operators::Params;

std::string selection_text_of(const StructureView &view) {
    std::string marked;
    for (const values::RowIdentity &identity : view.marked_rows())
        marked += (marked.empty() ? "" : ",") + identity.text();
    return marked;
}

std::vector<std::string> cells_only_a_window_has() {
    return {"rows",    "identities", "folded",  "current", "marked",  "paints",
            "indents", "indicator",  "presses", "columns", "hscroll", "elided"};
}

void write_a_list_of_names(OperatorData &data, const std::vector<std::string> &values) {
    data.begin_array();
    for (const std::string &one : values)
        data.text(one);
    data.end_array();
}

void write_a_rect(OperatorData &data, const QRect &rect) {
    data.begin_object();
    data.key("x").integer(rect.x());
    data.key("y").integer(rect.y());
    data.key("width").integer(rect.width());
    data.key("height").integer(rect.height());
    data.end_object();
}

void write_structure_view_data(OperatorData &data, const StructureView::LiveReading &reading, bool has_window,
                               long long top_level) {
    data.key("has_window").truth(has_window);
    data.key("rows").integer(reading.rows);
    data.key("top_level").integer(top_level);
    data.key("visible_rows").integer(reading.visible_rows);
    data.key("identities");
    write_a_list_of_names(data, reading.identities);
    data.key("folded");
    write_a_list_of_names(data, reading.folded);
    data.key("has_current").truth(reading.has_current);
    data.key("current").text(reading.current);
    data.key("marked");
    write_a_list_of_names(data, reading.marked);
    data.key("painted_rows").integer(static_cast<long long>(reading.painted_rows));
    data.key("painted_identities");
    write_a_list_of_names(data, reading.painted_identities);
    data.key("main_rows").integer(static_cast<long long>(reading.main_rows));
    data.key("main_identity").text(reading.main_identity);
    data.key("paints").begin_array();
    for (const StructureView::PaintedRow &one : reading.paints) {
        const char *const tier = one.paint == SelectionPaint::Main     ? "main"
                                 : one.paint == SelectionPaint::Member ? "member"
                                                                       : "none";
        data.begin_object();
        data.key("identity").text(one.identity);
        data.key("paint").text(tier);
        data.key("bold").truth(one.bold);
        data.end_object();
    }
    data.end_array();
    data.key("indentation").integer(reading.indentation);
    data.key("indents").begin_array();
    for (const StructureView::RowIndent &one : reading.indents) {
        data.begin_object();
        data.key("identity").text(one.identity);
        data.key("indent").integer(one.indent);
        data.end_object();
    }
    data.end_array();
    data.key("current_indent").integer(reading.current_indent);
    data.key("indicator_rect");
    write_a_rect(data, reading.indicator_rect);
    data.key("text_rect");
    write_a_rect(data, reading.text_rect);
    data.key("indicator_presses").integer(reading.indicator_presses);
    data.key("indicator_toggles").integer(reading.indicator_toggles);
    data.key("delete_keys_ignored").integer(reading.delete_keys_ignored);
    data.key("rebuilds").integer(reading.rebuilds);
    data.key("columns").begin_object();
    data.key("object").integer(reading.columns.object);
    data.key("kind").integer(reading.columns.kind);
    data.key("keys").integer(reading.columns.keys);
    data.end_object();
    data.key("columns_total").integer(reading.columns_total);
    data.key("panel_width").integer(reading.panel_width);
    data.key("first_column_x").integer(reading.first_column_x);
    data.key("hscroll").begin_object();
    data.key("minimum").integer(reading.hscroll.minimum);
    data.key("maximum").integer(reading.hscroll.maximum);
    data.key("page_step").integer(reading.hscroll.page_step);
    data.key("value").integer(reading.hscroll.value);
    data.end_object();
    data.key("elided").begin_array();
    for (const StructureView::ElidedName &one : reading.elided) {
        data.begin_object();
        data.key("identity").text(one.identity);
        data.key("name").text(one.name);
        data.key("tooltip").text(one.tooltip);
        data.end_object();
    }
    data.end_array();
    data.key("missing");
    write_a_list_of_names(data, reading.missing);
}

//   A reading with one row in each of its lists, so the declaration carries the fields of an element and not only an
//   empty list.
StructureView::LiveReading a_reading_with_a_row() {
    StructureView::LiveReading reading;
    reading.identities.push_back(std::string());
    reading.folded.push_back(std::string());
    reading.marked.push_back(std::string());
    reading.painted_identities.push_back(std::string());
    reading.paints.push_back(StructureView::PaintedRow{});
    reading.indents.push_back(StructureView::RowIndent{});
    reading.elided.push_back(StructureView::ElidedName{});
    reading.missing.push_back(std::string());
    return reading;
}

void write_structure_columns_data(OperatorData &data, const StructureView::Columns &columns) {
    data.key("object").integer(columns.object);
    data.key("kind").integer(columns.kind);
    data.key("keys").integer(columns.keys);
}

void write_structure_key_data(OperatorData &data, const std::string &key, const std::string &landed,
                              const std::string &status) {
    data.key("key").text(key);
    data.key("landed").text(landed);
    data.key("status").text(status);
}

//   The menu this call opened on one row: the row, the items it holds and the one it chose.
void write_menu_data(OperatorData &data, const std::string &row, const RowMenu &menu) {
    data.key("row").text(row);
    data.key("opened").truth(menu.opened);
    data.key("items").begin_array();
    for (const RowMenuItem &one : menu.items) {
        data.begin_object();
        data.key("name").text(one.name);
        data.key("label").text(one.label);
        data.key("enabled").truth(one.enabled);
        data.key("checkable").truth(one.checkable);
        data.key("checked").truth(one.checked);
        data.end_object();
    }
    data.end_array();
    data.key("chosen").integer(menu.chosen);
    data.key("landed").text(menu.landed);
}

//   What one click on one row left: a group row only folds, and any other row is the selection this click named. The two
//   branches are one writer because they are one answer, and each writes only the cells it has.
struct ClickFacts {
    std::string row;
    std::string mode;
    bool folded = false;
    std::vector<std::string> folded_rows;
    long long indicator_presses = 0;
    long long indicator_toggles = 0;
    std::string current;
    std::string selected;
    long long rows = 0;
    long long bones = 0;
    long long morphs = 0;
    bool camera = false;
    std::string main;
    std::vector<std::string> marked;
    std::string refused;
};

void write_row_click_data(OperatorData &data, const ClickFacts &facts) {
    data.key("row").text(facts.row);
    data.key("mode").text(facts.mode);
    if (facts.folded) {
        data.key("folded").truth(true);
        data.key("folded_rows");
        write_a_list_of_names(data, facts.folded_rows);
        data.key("indicator_presses").integer(facts.indicator_presses);
        data.key("indicator_toggles").integer(facts.indicator_toggles);
        data.key("current").text(facts.current);
        data.key("selected").text(facts.selected);
        return;
    }
    data.key("rows").integer(facts.rows);
    data.key("bones").integer(facts.bones);
    data.key("morphs").integer(facts.morphs);
    data.key("camera").truth(facts.camera);
    data.key("main").text(facts.main);
    data.key("marked");
    write_a_list_of_names(data, facts.marked);
    data.key("current").text(facts.current);
    data.key("refused").text(facts.refused);
}

ClickFacts a_click_that_folds() {
    ClickFacts facts;
    facts.mode = StructureView::a_click_gesture_name(StructureView::ClickGesture::Replace);
    facts.folded = true;
    facts.folded_rows.push_back(std::string());
    return facts;
}

}

void register_structure_calls() {
    add_operator(a_call_with_data(
        "structure_view",
        "the rows the structure view holds, in the order it shows them, with the tier each of those"
        " rows stands in, how far each one is indented, the rectangles of the current row's expand"
        " symbol and its text, the two counters and the names that do not fit",
        {},
        [](io::DataSink &sink) {
            OperatorData data(sink);
            write_structure_view_data(data, a_reading_with_a_row(), false, 0);
        },
        [](const Params &, OperatorData data, const EditData &, const session::View &, const session::EditStack &) {
            Answer answer;
            StructureView::LiveReading reading;
            const MainWindow *window = window_of_this_run();
            const StructureView *view = window != nullptr ? window->structure() : nullptr;
            if (view != nullptr) {
                reading = view->live_reading(window->panel_inset());
            } else {
                reading.missing = cells_only_a_window_has();
                reading.first_column_x = MainWindow::kPanelInset;
            }
            write_structure_view_data(data, reading, view != nullptr, view != nullptr ? view->top_level_rows() : 0);
            return answer;
        }));

    add_operator(a_call_with_data(
        "structure_display", "the column widths the structure view is drawn with",
        {
            {"object", true, "the width in pixels of the object column (the row's own name)", "",
             operators::ParamType::Integer},
            {"kind", true, "the width in pixels of the kind column (what kind of row it is)", "",
             operators::ParamType::Integer},
            {"keys", true, "the width in pixels of the keys column (how many keys that row has)", "",
             operators::ParamType::Integer},
        },
        [](io::DataSink &sink) {
            OperatorData data(sink);
            write_structure_columns_data(data, StructureView::Columns{});
        },
        [](const Params &params, OperatorData data, const EditData &, const session::View &,
           const session::EditStack &) {
            Answer answer;
            MainWindow *window = window_or_nothing("structure_display", answer);
            if (window == nullptr)
                return answer;
            StructureView *view = window->structure();
            if (view == nullptr) {
                answer.refuse("structure_display: this window has no structure view widget; nothing"
                              " was done");
                return answer;
            }
            int object = 0;
            int kind = 0;
            int keys = 0;
            for (const std::pair<const char *, int *> one :
                 {std::make_pair("object", &object), std::make_pair("kind", &kind), std::make_pair("keys", &keys)}) {
                *one.second = static_cast<int>(operators::param_integer(params, one.first));
                if (*one.second < 0) {
                    answer.refuse(TextBuilder()
                                      .literal("structure_display: refusing: the width of the ")
                                      .literal(one.first)
                                      .literal(" column is ")
                                      .integer(*one.second)
                                      .literal(", and a column cannot be narrower than nothing; nothing was done"));
                    return answer;
                }
            }
            view->set_columns(object, kind, keys);
            write_structure_columns_data(data, view->columns());
            return answer;
        }));

    add_operator(a_call_with_data(
        "structure_key", "type one key into the structure view and answer what it did",
        {
            {"key", true, "which key to type (the values cell lists the one this view judges)", kTheKeyThisViewJudges,
             operators::ParamType::Text},
        },
        [](io::DataSink &sink) {
            OperatorData data(sink);
            write_structure_key_data(data, std::string(), std::string(), std::string());
        },
        [](const Params &params, OperatorData data, const EditData &, const session::View &,
           const session::EditStack &) {
            Answer answer;
            MainWindow *window = window_or_nothing("structure_key", answer);
            if (window == nullptr)
                return answer;
            const std::string key{operators::param_text(params, "key")};
            if (key != kTheKeyThisViewJudges) {
                answer.refuse(TextBuilder()
                                  .literal("structure_key: refusing: '")
                                  .literal(key)
                                  .literal("' is not a key this view judges (the one is delete); nothing was done"));
                return answer;
            }
            const std::string before = window->last_answer_command();
            window->set_focus_to(StructureView::tree_object_name(), nullptr);
            QObject *tree = window->widget_named(StructureView::tree_object_name());
            if (tree == nullptr) {
                answer.refuse("structure_key: this window has no structure view widget; nothing was"
                              " done");
                return answer;
            }
            QKeyEvent press(QEvent::KeyPress, Qt::Key_Delete, Qt::NoModifier);
            QObject *receiver = window->window() != nullptr ? static_cast<QObject *>(window->window()) : tree;
            QCoreApplication::sendEvent(receiver, &press);
            const std::string landed =
                before == window->last_answer_command() ? std::string() : window->last_answer_command();
            write_structure_key_data(data, key, landed, window->status_text());
            return answer;
        }));

    add_operator(a_call_with_data(
        "structure_menu", "choose one item of a row's context menu in the structure view",
        {
            {"row", true,
             "which row to right-click, by the identity the row model gives it (model:0, bone:<index>,"
             " camera:0, group:<display frame index>, morph:<index>; a row of a later model carries"
             " that model's prefix, model:1/bone:3)",
             "", operators::ParamType::Text},
            {"item", false,
             "which item of that row's menu to choose (0 is the first); without it the call only"
             " opens the menu and answers what it holds",
             "", operators::ParamType::Integer},
        },
        [](io::DataSink &sink) {
            OperatorData data(sink);
            RowMenu menu;
            menu.items.push_back(RowMenuItem{});
            write_menu_data(data, std::string(), menu);
        },
        [](const Params &params, OperatorData data, const EditData &, const session::View &,
           const session::EditStack &) {
            Answer answer;
            MainWindow *window = window_or_nothing("structure_menu", answer);
            if (window == nullptr)
                return answer;
            StructureView *view = window->structure();
            if (view == nullptr) {
                answer.refuse("structure_menu: this window has no structure view widget, so there is"
                              " no row to right-click; nothing was done");
                return answer;
            }
            const std::string identity{operators::param_text(params, "row")};
            values::RowIdentity parsed;
            if (!values::parse_row_identity(identity, &parsed)) {
                answer.refuse(TextBuilder()
                                  .literal("structure_menu: refusing: '")
                                  .literal(identity)
                                  .literal("' is not a row identity (")
                                  .literal(values::row_identity_syntax_text())
                                  .literal("); nothing was done"));
                return answer;
            }
            int item = -1;
            if (operators::param_named(params, "item")) {
                item = static_cast<int>(operators::param_integer(params, "item"));
                if (item < 0) {
                    answer.refuse(TextBuilder()
                                      .literal("structure_menu: refusing: ")
                                      .integer(item)
                                      .literal(" is not a position of a menu item (the first one is 0); nothing was"
                                               " done"));
                    return answer;
                }
            }
            const RowMenu menu = view->open_menu(parsed, item);
            if (!menu.found) {
                answer.refuse(TextBuilder()
                                  .literal("structure_menu: refusing: the row '")
                                  .literal(identity)
                                  .literal("' is not in this window's structure view; nothing was done"));
                return answer;
            }
            write_menu_data(data, identity, menu);
            return answer;
        }));

    add_operator(a_call_with_data(
        "structure_row", "click one row of the structure view and answer the selection it left",
        {
            {"row", true,
             TextBuilder()
                 .literal("which row to click, by its identity - ")
                 .literal(values::row_identity_syntax_text())
                 .take(),
             "", operators::ParamType::Text},
            {"mode", false,
             "how this click changes the selection: replace is the plain click (the set becomes this"
             " row), add is the control click (the row goes into the set, and a row that is already in"
             " it comes out), remove takes it out, extend is the shift click (every bone between the"
             " current row and this one). The default is replace",
             "replace,add,remove,extend", operators::ParamType::Text},
        },
        [](io::DataSink &sink) {
            OperatorData data(sink);
            ClickFacts selection;
            selection.mode = StructureView::a_click_gesture_name(StructureView::ClickGesture::Replace);
            selection.marked.push_back(std::string());
            write_row_click_data(data, selection);
            write_row_click_data(data, a_click_that_folds());
        },
        [](const Params &params, OperatorData data, const EditData &edit, const session::View &,
           const session::EditStack &) {
            Answer answer;
            const std::string identity{operators::param_text(params, "row")};
            values::RowIdentity parsed;
            MainWindow *window = window_or_nothing("structure_row", answer);
            if (window == nullptr)
                return answer;
            if (!values::parse_row_identity(identity, &parsed)) {
                answer.refuse(TextBuilder()
                                  .literal("structure_row: refusing: '")
                                  .literal(identity)
                                  .literal("' is not a row identity (")
                                  .literal(values::row_identity_syntax_text())
                                  .literal("); nothing was done"));
                return answer;
            }
            StructureView::ClickGesture gesture = StructureView::ClickGesture::Replace;
            const std::string gesture_text{operators::param_text(params, "mode")};
            if (!gesture_text.empty() && !StructureView::a_click_gesture_named(gesture_text, &gesture)) {
                answer.refuse(TextBuilder()
                                  .literal("structure_row: refusing: '")
                                  .literal(gesture_text)
                                  .literal("' is not a way a click changes the selection (the ways are ")
                                  .literal(StructureView::kClickGestureNames)
                                  .literal("); nothing was done"));
                return answer;
            }
            StructureView *structure = window->structure();
            if (structure == nullptr) {
                answer.refuse("structure_row: this window has no structure view widget, so there is no row to"
                              " click; nothing was done");
                return answer;
            }
            const values::RowModel &rows = operators::rows_of(edit);
            const values::Row *row = find_row(rows, parsed);
            if (row == nullptr) {
                answer.refuse(TextBuilder()
                                  .literal("structure_row: refusing: the row '")
                                  .literal(identity)
                                  .literal("' is not in this session's row model (it holds ")
                                  .integer(static_cast<long long>(rows.rows.size()))
                                  .literal(" row(s)); nothing was done"));
                return answer;
            }
            if (parsed.kind == values::RowKind::Group) {
                if (!structure->press_indicator(parsed)) {
                    answer.refuse(TextBuilder()
                                      .literal("structure_row: refusing: the group row '")
                                      .literal(identity)
                                      .literal("' has no expand symbol to press (the rows it stands for are not in"
                                               " this window's tree); nothing was done"));
                    return answer;
                }
                ClickFacts facts;
                facts.row = identity;
                facts.mode = StructureView::a_click_gesture_name(gesture);
                facts.folded = true;
                facts.folded_rows = structure->folded_rows();
                facts.indicator_presses = structure->indicator_presses();
                facts.indicator_toggles = structure->indicator_toggles();
                facts.current = structure->current_row();
                facts.selected = selection_text_of(*structure);
                write_row_click_data(data, facts);
                return answer;
            }
            const std::vector<std::pair<values::RowIdentity, values::SelectMode>> touched =
                structure->rows_this_click_names(parsed, gesture);
            structure->set_current_row(parsed);
            std::string refused;
            for (const std::pair<values::RowIdentity, values::SelectMode> &one : touched) {
                operators::Params row_params;
                const std::string row_text = one.first.text();
                operators::put_param(row_params, "select_row", "row", row_text);
                operators::put_param(row_params, "select_row", "mode", select_mode_name(one.second));
                operators::OperatorResult landed;
                const operators::CallStatus status = window->call("select_row", row_params, landed);
                if (status == operators::CallStatus::Ran && landed.ok)
                    continue;
                refused = landed.error.empty() ? operators::call_status_text(status, landed.ok) : landed.error;
                break;
            }
            const session::Selection &selection = window->session().view().selection();
            const values::SelectionRows marks = values::selection_rows_of(edit, selection, rows);
            ClickFacts facts;
            facts.row = identity;
            facts.mode = StructureView::a_click_gesture_name(gesture);
            facts.rows = static_cast<long long>(touched.size());
            facts.bones = static_cast<long long>(selection.bones.size());
            facts.morphs = static_cast<long long>(selection.morphs.size());
            facts.camera = selection.on_scene_camera;
            facts.main = marks.main ? marks.main->text() : std::string();
            facts.marked.reserve(marks.members.size());
            for (const values::RowIdentity &one : marks.members)
                facts.marked.push_back(one.text());
            facts.current = structure->current_row();
            facts.refused = refused;
            write_row_click_data(data, facts);
            if (!refused.empty())
                answer.refuse(refused);
            return answer;
        }));
}

}
}
