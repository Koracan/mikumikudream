#include "gui/structure_menu.h"

#include "gui/i18n.h"
#include "gui/interface_layer_operators.h"
#include "gui/session_executor.h"
#include "gui/shell.h"
#include "io/json_writer.h"
#include "session/app_session.h"
#include "session/row_model.h"

#include <QtCore/QString>

#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

const char *const kAttachActionName = "mmdm_action_view_attach";
const char *const kDeleteModelName = "delete_model";

std::string the_model_at(session::AppSession &session, int index) {
    const session::AppState state = session.state();
    if (index < 0 || static_cast<std::size_t>(index) >= state.model_order.size())
        return std::string();
    return state.model_order[static_cast<std::size_t>(index)];
}

OperatorResult the_refusal(MainWindow &window, session::AppOutcome outcome, const std::string &name) {
    return the_answer_of_the_inner_command(window.land_the_inner_answer(std::move(outcome)), name);
}

std::string the_row_menu_items(const RowMenu &menu) {
    std::string out = "[";
    for (std::size_t index = 0; index < menu.items.size(); ++index) {
        if (index != 0)
            out += ",";
        const RowMenuItem &item = menu.items[index];
        out += std::string("{") + json::quote("name") + ":" + json::quote(item.name) + "," + json::quote("label") +
               ":" + json::quote(item.label) + "," + json::quote("enabled") + ":" + (item.enabled ? "true" : "false") +
               "," + json::quote("checkable") + ":" + (item.checkable ? "true" : "false") + "," +
               json::quote("checked") + ":" + (item.checked ? "true" : "false") + "}";
    }
    return out + "]";
}

std::string the_row_menu_json(const std::string &surface, const RowMenu &menu) {
    return std::string("{\"surface\":") + json::quote(surface) +
           ",\"has_window\":true,\"row\":" + json::quote(menu.identity) +
           ",\"found\":" + (menu.found ? "true" : "false") + ",\"opened\":" + (menu.opened ? "true" : "false") +
           ",\"items\":" + the_row_menu_items(menu) + ",\"chosen\":" + json::integer(menu.chosen) +
           ",\"landed\":" + json::quote(menu.landed) + "}";
}

std::string the_row_menu_names(const RowMenu &menu) {
    std::string out;
    for (const RowMenuItem &item : menu.items)
        out += (out.empty() ? "" : ", ") + item.name;
    return out;
}

}

std::vector<RowMenuItem> the_menu_of_the_row(session::AppSession &session, const std::string &identity) {
    session::RowIdentity row;
    if (!session::parse_row_identity(identity, &row))
        return {};
    if (row.kind == session::RowKind::Model) {
        if (the_model_at(session, row.model).empty())
            return {};
        return {
            RowMenuItem{kDeleteModelName, i18n::tr("structure.menu.delete_model").toStdString(), true, false, false}};
    }
    if (row.kind != session::RowKind::Camera)
        return {};
    const session::AppAction *action = session::find_app_action(kAttachActionName);
    if (action == nullptr)
        return {};
    const session::AppState state = session.state();
    return {RowMenuItem{action->name, i18n::action_label(action->name).toStdString(), the_row_can_act(state, *action),
                        the_row_is_checkable(*action), the_row_is_checked(session, *action)}};
}

void run_the_row_menu_item(MainWindow &window, const std::string &name, const std::string &identity) {
    if (session::find_app_action(name) != nullptr) {
        window.run_named_action(QString::fromUtf8(name.c_str()));
        return;
    }
    session::RowIdentity row;
    if (name == kDeleteModelName && session::parse_row_identity(identity, &row)) {
        const std::string model = the_model_at(window.session(), row.model);
        if (!model.empty()) {
            mmdm::Params params;
            params["model"] = model;
            window.run_the_session_operator(kDeleteModelName, params, std::string("mmdm_structure_tree"));
            return;
        }
    }
    window.land_the_inner_answer(window.session().note_refusal(
        name, "mmdm_structure_tree",
        "the structure view's menu item '" + name + "' has nothing to act on for the row '" + identity + "'"));
}

std::string the_structure_menu_refusal(const std::string &name, const Params &values) {
    session::RowIdentity identity;
    const std::string text = param_text(values, "row");
    if (!session::parse_row_identity(text, &identity)) {
        return name + ": refusing: --row '" + text + "' is not a row identity (" + session::row_identity_syntax_text() +
               "); nothing was done";
    }
    if (values.count("item") == 0)
        return std::string();
    int item = 0;
    if (const std::string bad = param_integer(values, name, "item", &item); !bad.empty())
        return bad;
    if (item < 0) {
        return name + ": refusing: --item " + std::to_string(item) +
               " is not a position of a menu item (the first one is 0); nothing was done";
    }
    return std::string();
}

//   结构视图那一行的右键菜单：这一下先把那一行按控件自己的默认落成当前行，再问它那一行的菜单。
//   不给 item 就是把菜单读出来（那一行没有可用项就不开菜单，这仍旧是一条成功的读数）；
//   给了 item 就是选第几项，选中之后落到哪条命令由那件事自己的答案说。
OperatorResult run_the_structure_menu(MainWindow &window, const Params &values, const std::string &name,
                                      const std::string &surface) {
    OperatorResult out;
    const std::string text = param_text(values, "row");
    int item = -1;
    if (values.count("item") != 0) {
        int read = 0;
        if (param_integer(values, name, "item", &read).empty())
            item = read;
    }
    StructureView *view = window.structure();
    if (view == nullptr) {
        window.remember_the_row_menu(RowMenu{});
        return the_refusal(window,
                           window.session().note_refusal("structure_menu", "mmdm_structure_tree",
                                                         "structure menu '" + text +
                                                             "': this window has no structure view widget"
                                                             " (mmdm_structure_tree is gone from the skeleton)"
                                                             " - there is no row to right-click"),
                           name);
    }
    RowMenu menu = view->open_the_menu(text, item);
    window.remember_the_row_menu(menu);
    if (!menu.found) {
        const StructureView::LiveReading reading = view->live_reading(window.session());
        return the_refusal(window,
                           window.session().note_refusal("structure_menu", "mmdm_structure_tree",
                                                         "structure row '" + text +
                                                             "' does NOT exist in the live structure view (it holds " +
                                                             std::to_string(reading.rows) +
                                                             " row(s); a row is addressed by identity, not by"
                                                             " position) - the menu of a row has to land on the row"
                                                             " that really is there"),
                           name);
    }
    if (item < 0) {
        out.ok = true;
        out.log.assign(
            1, log_line(LogLevel::Ok,
                        name + ": the row '" + text + "' " +
                            (menu.opened ? ("offers " + std::to_string(menu.items.size()) + " item(s) (" +
                                            the_row_menu_names(menu) + "); no item was chosen, so nothing was run")
                                         : std::string("offers no item, so no menu opens (the right"
                                                       " button still landed that row: the widget's own"
                                                       " default, not this menu)"))));
        out.data_json = the_row_menu_json(surface, menu);
        window.session().note_what_this_call_did(name, out);
        return out;
    }
    if (!menu.opened) {
        return the_refusal(window,
                           window.session().note_refusal("structure_menu", "mmdm_structure_tree",
                                                         "the row '" + text +
                                                             "' opens no menu (it has no applicable item), so there"
                                                             " is no item " +
                                                             std::to_string(item) + " to choose; nothing was done"),
                           name);
    }
    if (menu.chosen != item) {
        const std::string why =
            item >= static_cast<int>(menu.items.size())
                ? "item " + std::to_string(item) + " is outside the menu of the row '" + text + "' (it holds " +
                      std::to_string(menu.items.size()) + " item(s): " + the_row_menu_names(menu) + ")"
                : "item " + std::to_string(item) + " of the row '" + text + "' is disabled (its landing is not there)";
        return the_refusal(
            window, window.session().note_refusal("structure_menu", "mmdm_structure_tree", why + "; nothing was done"),
            name);
    }
    menu.landed = window.the_answer_in_hand().command;
    window.remember_the_row_menu(menu);
    OperatorResult answer = the_answer_of_the_inner_command(window.the_inner_answer_landed(), name);
    answer.data_json = the_row_menu_json(surface, menu);
    return answer;
}

}
}
