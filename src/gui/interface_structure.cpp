#include "gui/interface_support.h"

#include "gui/action_table.h"
#include "gui/language.h"
#include "gui/structure_view.h"
#include "gui/window.h"

#include "io/json_writer.h"
#include "operators/row_model.h"
#include "session/view_write.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QString>
#include <QtGui/QKeyEvent>
#include <QtWidgets/QTreeWidget>

#include <algorithm>
#include <string>

namespace mmdm {
namespace gui {
namespace {

using operators::add_operator;
using operators::Answer;
using operators::AnswerWith;
using operators::Params;

std::string selection_text_of(const StructureView &view) {
    std::string marked;
    for (const std::string &identity : view.the_marked_rows())
        marked += (marked.empty() ? "" : ",") + identity;
    return marked;
}

bool the_mode_of(const Params &params, values::SelectMode *out) {
    const std::string name = operators::param_text(params, "mode");
    if (name.empty()) {
        *out = values::SelectMode::Replace;
        return true;
    }
    for (const values::SelectMode mode :
         {values::SelectMode::Replace, values::SelectMode::Add, values::SelectMode::Remove}) {
        if (name == select_mode_name(mode)) {
            *out = mode;
            return true;
        }
    }
    return false;
}

std::string the_mode_names() {
    std::string names;
    for (const values::SelectMode mode :
         {values::SelectMode::Replace, values::SelectMode::Add, values::SelectMode::Remove})
        names += (names.empty() ? "" : ", ") + std::string(select_mode_name(mode));
    return names;
}

//   The model a row stands on, as the number the identity readings report: a row's own model cell is the slot the
//   model stands in, and the selection speaks of the model's own number.
int the_model_number_of(const EditData &edit, const values::RowIdentity &row) {
    if (row.model <= 0)
        return edit.models() > 0 ? edit.model_at(0)->model_identity() : 0;
    const ModelValue *model = edit.model_at(static_cast<std::size_t>(row.model));
    return model == nullptr ? 0 : model->model_identity();
}

}

void register_the_structure_calls() {
    add_operator(a_call("structure_view", "the rows the structure view holds, in the order it shows them", {},
                        [](const Params &, const EditData &, const session::View &, const session::EditStack &) {
                            Answer answer;
                            MainWindow *window = the_window_or_nothing("structure_view", answer);
                            if (window == nullptr)
                                return answer;
                            answer.reading.shape = operators::AnswerShape::Text;
                            const StructureView *view = window->structure();
                            if (view == nullptr) {
                                answer.refuse("structure_view: this window has no structure view widget; nothing was"
                                              " read");
                                answer.reading.text = answer.refusal;
                                return answer;
                            }
                            const std::string marked = selection_text_of(*view);
                            std::string folded;
                            for (const std::string &identity : view->folded_rows())
                                folded += (folded.empty() ? "" : ",") + a_quoted(identity);
                            const StructureView::Columns columns = view->columns();
                            answer.reading.text =
                                std::string("{\"rows\":") + an_integer(view->rows()) +
                                ",\"top_level\":" + an_integer(view->top_level_rows()) +
                                ",\"visible_rows\":" + an_integer(view->visible_rows()) + ",\"folded\":[" + folded +
                                "]" + ",\"indicator_presses\":" + an_integer(view->indicator_presses()) +
                                ",\"indicator_toggles\":" + an_integer(view->indicator_toggles()) +
                                ",\"columns\":{\"object\":" + an_integer(columns.object) +
                                ",\"kind\":" + an_integer(columns.kind) + ",\"keys\":" + an_integer(columns.keys) +
                                "},\"current\":" + a_quoted(view->the_current_row()) +
                                ",\"selected\":" + a_quoted(marked) + "}";
                            return answer;
                        }));

    add_operator(a_call(
        "structure_display", "the column widths the structure view is drawn with",
        {
            {"object", true, "the width in pixels of the object column (the row's own name)", "",
             operators::ParamType::Integer},
            {"kind", true, "the width in pixels of the kind column (what kind of row it is)", "",
             operators::ParamType::Integer},
            {"keys", true, "the width in pixels of the keys column (how many keys that row has)", "",
             operators::ParamType::Integer},
        },
        [](const Params &params, const EditData &, const session::View &, const session::EditStack &) {
            Answer answer;
            MainWindow *window = the_window_or_nothing("structure_display", answer);
            if (window == nullptr)
                return answer;
            answer.reading.shape = operators::AnswerShape::Text;
            StructureView *view = window->structure();
            if (view == nullptr) {
                answer.refuse("structure_display: this window has no structure view widget; nothing"
                              " was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            int object = 0;
            int kind = 0;
            int keys = 0;
            for (const std::pair<const char *, int *> one :
                 {std::make_pair("object", &object), std::make_pair("kind", &kind), std::make_pair("keys", &keys)}) {
                const std::string bad = operators::param_integer(params, "structure_display", one.first, one.second);
                if (!bad.empty()) {
                    answer.refuse(bad + "; nothing was done");
                    answer.reading.text = answer.refusal;
                    return answer;
                }
                if (*one.second < 0) {
                    answer.refuse(std::string("structure_display: refusing: the width of the ") + one.first +
                                  " column is " + std::to_string(*one.second) +
                                  ", and a column cannot be narrower than nothing; nothing was done");
                    answer.reading.text = answer.refusal;
                    return answer;
                }
            }
            view->set_columns(object, kind, keys);
            const StructureView::Columns now = view->columns();
            answer.reading.text = std::string("{\"object\":") + an_integer(now.object) +
                                  ",\"kind\":" + an_integer(now.kind) + ",\"keys\":" + an_integer(now.keys) + "}";
            return answer;
        }));

    add_operator(a_call("structure_key", "type one key into the structure view and answer what it did",
                        {
                            {"key", true, "which key to type (the values cell lists the one this view judges)",
                             "delete", operators::ParamType::Text},
                        },
                        [](const Params &params, const EditData &, const session::View &, const session::EditStack &) {
                            Answer answer;
                            MainWindow *window = the_window_or_nothing("structure_key", answer);
                            if (window == nullptr)
                                return answer;
                            answer.reading.shape = operators::AnswerShape::Text;
                            const std::string key = operators::param_text(params, "key");
                            if (key != "delete") {
                                answer.refuse("structure_key: refusing: '" + key +
                                              "' is not a key this view judges"
                                              " (the one is delete); nothing was done");
                                answer.reading.text = answer.refusal;
                                return answer;
                            }
                            const std::string before = window->the_last_answer_command();
                            window->set_the_focus_to(StructureView::tree_object_name(), nullptr);
                            QWidget *tree = window->the_widget_named(StructureView::tree_object_name());
                            if (tree == nullptr) {
                                answer.refuse("structure_key: this window has no structure view widget; nothing was"
                                              " done");
                                answer.reading.text = answer.refusal;
                                return answer;
                            }
                            QKeyEvent press(QEvent::KeyPress, Qt::Key_Delete, Qt::NoModifier);
                            QCoreApplication::sendEvent(tree, &press);
                            answer.reading.text = std::string("{\"key\":") + a_quoted(key) + ",\"landed\":" +
                                                  a_quoted(before == window->the_last_answer_command()
                                                               ? std::string()
                                                               : window->the_last_answer_command()) +
                                                  ",\"status\":" + a_quoted(window->the_status_text()) + "}";
                            return answer;
                        }));

    add_operator(a_call("structure_menu", "choose one item of a row's context menu in the structure view",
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
                        [](const Params &params, const EditData &, const session::View &, const session::EditStack &) {
                            Answer answer;
                            MainWindow *window = the_window_or_nothing("structure_menu", answer);
                            if (window == nullptr)
                                return answer;
                            answer.reading.shape = operators::AnswerShape::Text;
                            StructureView *view = window->structure();
                            if (view == nullptr) {
                                answer.refuse("structure_menu: this window has no structure view widget, so there is"
                                              " no row to right-click; nothing was done");
                                answer.reading.text = answer.refusal;
                                return answer;
                            }
                            const std::string identity = operators::param_text(params, "row");
                            values::RowIdentity parsed;
                            if (!values::parse_row_identity(identity, &parsed)) {
                                answer.refuse("structure_menu: refusing: '" + identity + "' is not a row identity (" +
                                              values::row_identity_syntax_text() + "); nothing was done");
                                answer.reading.text = answer.refusal;
                                return answer;
                            }
                            int item = -1;
                            if (operators::param_named(params, "item")) {
                                const std::string bad =
                                    operators::param_integer(params, "structure_menu", "item", &item);
                                if (!bad.empty() || item < 0) {
                                    answer.refuse(bad.empty() ? "structure_menu: refusing: " + std::to_string(item) +
                                                                    " is not a position of a menu item (the first one"
                                                                    " is 0); nothing was done"
                                                              : bad + "; nothing was done");
                                    answer.reading.text = answer.refusal;
                                    return answer;
                                }
                            }
                            const RowMenu menu = view->open_the_menu(identity, item);
                            if (!menu.found) {
                                answer.refuse("structure_menu: refusing: the row '" + identity +
                                              "' is not in this window's structure view; nothing was done");
                                answer.reading.text = answer.refusal;
                                return answer;
                            }
                            std::string items;
                            for (const RowMenuItem &one : menu.items)
                                items += (items.empty() ? "" : ",") + std::string("{\"name\":") + a_quoted(one.name) +
                                         ",\"label\":" + a_quoted(one.label) +
                                         ",\"enabled\":" + (one.enabled ? "true" : "false") +
                                         ",\"checkable\":" + (one.checkable ? "true" : "false") +
                                         ",\"checked\":" + (one.checked ? "true" : "false") + "}";
                            answer.reading.text = std::string("{\"row\":") + a_quoted(identity) +
                                                  ",\"opened\":" + (menu.opened ? "true" : "false") + ",\"items\":[" +
                                                  items + "],\"chosen\":" + an_integer(menu.chosen) +
                                                  ",\"landed\":" + a_quoted(menu.landed) + "}";
                            return answer;
                        }));

    add_operator(a_call(
        "structure_row", "click one row of the structure view and answer the selection it left",
        {
            {"row", true,
             "which row to click, by the identity the row model gives it (model:0, bone:<index>,"
             " ik:<index>, group:<display frame index>, group:ungrouped, group:morph.<category> or"
             " morph:<index>; a row of a later model carries that model's prefix, model:1/bone:3)",
             "", operators::ParamType::Text},
            {"mode", false,
             "how this click changes the selection: replace is the plain click (the set becomes this"
             " row), add is the control click (the row goes into the set, and a row that is already in"
             " it comes out), remove takes it out, extend is the shift click (every bone between the"
             " current row and this one). The default is replace",
             "replace,add,remove,extend", operators::ParamType::Text},
        },
        [](const Params &params, const EditData &edit, const session::View &, const session::EditStack &) {
            Answer answer;
            answer.reading.shape = operators::AnswerShape::Text;
            const std::string identity = operators::param_text(params, "row");
            values::RowIdentity parsed;
            //   One click of this view: the group rows need the widget (that is where a fold lives), so this
            //   call reads the window the same way every other call of this layer does.
            MainWindow *window = the_window_or_nothing("structure_row", answer);
            if (window == nullptr)
                return answer;
            if (!values::parse_row_identity(identity, &parsed)) {
                answer.refuse("structure_row: refusing: '" + identity + "' is not a row identity (" +
                              values::row_identity_syntax_text() + "); nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            StructureView::ClickGesture gesture = StructureView::ClickGesture::Replace;
            const std::string gesture_text = operators::param_text(params, "mode");
            if (!gesture_text.empty() && !StructureView::a_click_gesture_named(gesture_text, &gesture)) {
                answer.refuse("structure_row: refusing: '" + gesture_text +
                              "' is not a way a click changes the selection (the ways are " +
                              StructureView::kClickGestureNames + "); nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            StructureView *structure = window->structure();
            if (structure == nullptr) {
                answer.refuse("structure_row: this window has no structure view widget, so there is no row to"
                              " click; nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            const values::RowModel &rows = operators::the_rows_of(edit);
            const values::Row *row = find_row(rows, parsed);
            if (row == nullptr) {
                answer.refuse("structure_row: refusing: the row '" + identity +
                              "' is not in this session's row model (it holds " + std::to_string(rows.rows.size()) +
                              " row(s)); nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            if (parsed.kind == values::RowKind::Group) {
                if (!structure->press_the_indicator(identity)) {
                    answer.refuse("structure_row: refusing: the group row '" + identity +
                                  "' has no expand symbol to press (the rows it stands for are not in this"
                                  " window's tree); nothing was done");
                    answer.reading.text = answer.refusal;
                    return answer;
                }
                //   组行只开合：会话的选择一格不动，所以这里一格都不写。
                std::string folded;
                for (const std::string &one : structure->folded_rows())
                    folded += (folded.empty() ? "" : ",") + a_quoted(one);
                answer.reading.text = std::string("{\"row\":") + a_quoted(identity) +
                                      ",\"mode\":" + a_quoted(StructureView::a_click_gesture_name(gesture)) +
                                      ",\"folded\":true,\"folded_rows\":[" + folded + "]" +
                                      ",\"indicator_presses\":" + an_integer(structure->indicator_presses()) +
                                      ",\"indicator_toggles\":" + an_integer(structure->indicator_toggles()) +
                                      ",\"current\":" + a_quoted(structure->the_current_row()) +
                                      ",\"selected\":" + a_quoted(selection_text_of(*structure)) + "}";
                return answer;
            }
            //   这一次点击要改的那几行：手势怎么翻成行与方式只有一处，视图自己那一下走的也是它。每一行都走
            //   select_row 那一条写选择的门，于是"站在哪一份模型上"、"Ctrl 与 Shift 跨模型被拒"只有一处实现。
            //   锚点读的是这一下之前的当前行，所以先把该交出去的那几行算出来，再落当前行。
            const std::vector<std::pair<std::string, values::SelectMode>> touched =
                structure->the_rows_this_click_names(identity, gesture);
            structure->set_the_current_row(identity);
            std::string refused;
            for (const std::pair<std::string, values::SelectMode> &one : touched) {
                operators::Params row_params;
                row_params["row"] = one.first;
                row_params["mode"] = select_mode_name(one.second);
                operators::OperatorResult landed;
                const operators::CallStatus status = window->call("select_row", row_params, landed);
                if (status == operators::CallStatus::Ran && landed.ok)
                    continue;
                refused = landed.refusal.empty() ? operators::call_status_text(status, landed.ok) : landed.refusal;
                break;
            }
            const session::Selection &selection = window->the_session().view().selection();
            const values::SelectionRows marks = values::selection_rows_of(edit, selection, rows);
            std::string marked;
            for (const std::string &one : marks.members)
                marked += (marked.empty() ? "" : ",") + a_quoted(one);
            answer.reading.text = std::string("{\"row\":") + a_quoted(identity) +
                                  ",\"mode\":" + a_quoted(StructureView::a_click_gesture_name(gesture)) +
                                  ",\"rows\":" + an_integer(static_cast<long long>(touched.size())) +
                                  ",\"bones\":" + an_integer(static_cast<long long>(selection.bones.size())) +
                                  ",\"morphs\":" + an_integer(static_cast<long long>(selection.morphs.size())) +
                                  ",\"camera\":" + (selection.on_the_scene_camera ? "true" : "false") +
                                  ",\"main\":" + a_quoted(marks.main) + ",\"marked\":[" + marked + "]" +
                                  ",\"current\":" + a_quoted(structure->the_current_row()) +
                                  ",\"refused\":" + a_quoted(refused) + "}";
            if (!refused.empty())
                answer.refuse(refused);
            return answer;
        }));
}

}
}
