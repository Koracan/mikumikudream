#include "gui/action_table.h"

#include "gui/interface_support.h"
#include "gui/window.h"

#include "operators/answer.h"
#include "operators/operator.h"

namespace mmdm {
namespace gui {
namespace {

using operators::Answer;
using operators::OperatorData;

//   What one row of the menu did: the name a caller asked for and the call that row ran.
void write_action_data(OperatorData data, const std::string &action, const std::string &command) {
    data.key("action").text(action);
    data.key("command").text(command);
}

}

//   The rows this table still answers for: none, because the scene writes every row of every menu. A row that stood
//   here named one landing and the arguments that landing takes.
const std::vector<MenuAction> &menu_actions() {
    static const std::vector<MenuAction> rows;
    return rows;
}

const MenuAction *find_a_menu_action(const std::string &name) {
    for (const MenuAction &row : menu_actions()) {
        if (row.name == name)
            return &row;
    }
    return nullptr;
}

bool row_holds_a_cell(const MenuAction &row) {
    return row.command == "set_preview" || row.command == "switch_physics" || row.command == "render_display" ||
           row.command == "attach_view" || row.command == "play_pause" || row.command == "switch_panel";
}

const std::vector<MenuTitle> &menus() {
    static const std::vector<MenuTitle> menus = {
        {"mmdm_menu_file", "menu.file"},
        {"mmdm_menu_edit", "menu.edit"},
        {"mmdm_menu_view", "menu.view"},
        {"mmdm_menu_help", "menu.help"},
    };
    return menus;
}

void register_actions_calls() {
    operators::Operator action = a_call(
        "trigger_action",
        "trigger one row of this window's menu by its stable name, the way a click does: its data names the row a"
        " caller asked for and the call that row ran (what that call answered is the answer of the row's own call, not"
        " of this one); the row's stable name is the action the answer carries",
        {
            {"action", true,
             "the stable name of the action to trigger (or of a panel switch); the refusal of an"
             " unknown name lists every name this window knows",
             "", operators::ParamType::Text},
        },
        [](const operators::Params &params, OperatorData data, const EditData &, const session::View &,
           const session::EditStack &) {
            Answer answer;
            MainWindow *window = window_or_nothing("trigger_action", answer);
            if (window == nullptr)
                return answer;
            const std::string name{operators::param_text(params, "action")};
            if (find_a_menu_action(name) == nullptr) {
                std::string known;
                for (const MenuAction &row : menu_actions())
                    known += (known.empty() ? "" : ", ") + row.name;
                answer.refuse("trigger_action: refusing: '" + name + "' is not a name this window knows (" + known +
                              "); nothing was done");
                return answer;
            }
            std::string problem;
            (void)window->trigger(name, &problem);
            if (!problem.empty()) {
                answer.refuse(problem);
                return answer;
            }
            write_action_data(data, name, window->last_answer_command());
            return answer;
        });
    action.declares_data = [](io::DataSink &sink) {
        write_action_data(OperatorData(sink), std::string(), std::string());
    };
    add_operator(action);
}

}
}
