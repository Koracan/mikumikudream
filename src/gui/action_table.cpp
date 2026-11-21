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

//   The rows, in the order the menus show them. Every row names one landing and the arguments that landing takes;
//   the switches among them name the target, not the state, so a row is read the same way whatever the window shows.
const std::vector<MenuAction> &table() {
    static const std::vector<MenuAction> rows = {
        {"mmdm_action_new_project", "mmdm_menu_file", Landing::Call, "new_project", false, {}},
        {"mmdm_action_import_pmx", "mmdm_menu_file", Landing::Script, "python_scripts/import_model.py", false, {}},
        {"mmdm_action_import_vmd", "mmdm_menu_file", Landing::Script, "python_scripts/import_motion.py", false, {}},
        {"mmdm_action_open_project", "mmdm_menu_file", Landing::Script, "python_scripts/open_project.py", false, {}},
        {"mmdm_action_save_project", "mmdm_menu_file", Landing::Script, "python_scripts/save_project.py", false, {}},
        {"mmdm_action_export_baked_vmd",
         "mmdm_menu_file",
         Landing::Script,
         "python_scripts/export_baked_vmd.py",
         false,
         {}},
        {"mmdm_action_quit", "mmdm_menu_file", Landing::Script, "python_scripts/close_window.py", true, {}},

        {"mmdm_action_undo", "mmdm_menu_edit", Landing::Call, "undo", false, {}},
        {"mmdm_action_redo", "mmdm_menu_edit", Landing::Call, "redo", false, {}},
        {"mmdm_action_keypose", "mmdm_menu_edit", Landing::Call, "keypose", false, {{"frame", ArgFrom::Frame, ""}}},
        {"mmdm_action_edit_start_frame",
         "mmdm_menu_edit",
         Landing::Script,
         "python_scripts/set_start_frame.py",
         false,
         {}},

        {"mmdm_action_view_viewport",
         "mmdm_menu_view",
         Landing::Call,
         "switch_panel",
         false,
         {{"panel", ArgFrom::Literal, "viewport"}, {"on", ArgFrom::PanelSwitch, ""}}},
        {"mmdm_action_view_timeline",
         "mmdm_menu_view",
         Landing::Call,
         "switch_panel",
         false,
         {{"panel", ArgFrom::Literal, "timeline"}, {"on", ArgFrom::PanelSwitch, ""}}},
        {"mmdm_action_view_structure",
         "mmdm_menu_view",
         Landing::Call,
         "switch_panel",
         false,
         {{"panel", ArgFrom::Literal, "structure"}, {"on", ArgFrom::PanelSwitch, ""}}},
        {"mmdm_action_view_properties",
         "mmdm_menu_view",
         Landing::Call,
         "switch_panel",
         false,
         {{"panel", ArgFrom::Literal, "properties"}, {"on", ArgFrom::PanelSwitch, ""}}},
        {"mmdm_action_view_attach",
         "mmdm_menu_view",
         Landing::Call,
         "attach_view",
         false,
         {{"attached", ArgFrom::AttachmentSwitch, ""}}},
        {"mmdm_action_view_physics",
         "mmdm_menu_view",
         Landing::Call,
         "switch_physics",
         false,
         {{"on", ArgFrom::PhysicsSwitch, ""}}},
        {"mmdm_action_view_preview_export",
         "mmdm_menu_view",
         Landing::Call,
         "set_preview",
         false,
         {{"name", ArgFrom::Literal, "export"}}},
        {"mmdm_action_view_preview_real_time",
         "mmdm_menu_view",
         Landing::Call,
         "set_preview",
         false,
         {{"name", ArgFrom::Literal, "real-time"}}},
        {"mmdm_action_view_gizmo",
         "mmdm_menu_view",
         Landing::Call,
         "render_display",
         true,
         {{"gizmo", ArgFrom::DisplaySwitch, ""}}},
        {"mmdm_action_view_grid",
         "mmdm_menu_view",
         Landing::Call,
         "render_display",
         false,
         {{"grid", ArgFrom::DisplaySwitch, ""}}},
        {"mmdm_action_view_axes",
         "mmdm_menu_view",
         Landing::Call,
         "render_display",
         false,
         {{"axes", ArgFrom::DisplaySwitch, ""}}},
        {"mmdm_action_view_reset_physics", "mmdm_menu_view", Landing::Call, "reset_physics", false, {}},
        {"mmdm_action_play_pause",
         "mmdm_menu_view",
         Landing::Call,
         "play_pause",
         true,
         {{"playing", ArgFrom::PlaybackSwitch, ""}}},
        {"mmdm_action_view_bones",
         "mmdm_menu_view",
         Landing::Call,
         "render_display",
         false,
         {{"overlay", ArgFrom::DisplaySwitch, ""}}},
        {"mmdm_action_step_back_one",
         "mmdm_menu_view",
         Landing::Call,
         "step_frame",
         true,
         {{"frames", ArgFrom::Whole, "", -1}}},
        {"mmdm_action_step_forward_one",
         "mmdm_menu_view",
         Landing::Call,
         "step_frame",
         false,
         {{"frames", ArgFrom::Whole, "", 1}}},
        {"mmdm_action_step_back_ten",
         "mmdm_menu_view",
         Landing::Call,
         "step_frame",
         false,
         {{"frames", ArgFrom::Whole, "", -10}}},
        {"mmdm_action_step_forward_ten",
         "mmdm_menu_view",
         Landing::Call,
         "step_frame",
         false,
         {{"frames", ArgFrom::Whole, "", 10}}},
        {"mmdm_action_view_console",
         "mmdm_menu_view",
         Landing::Call,
         "switch_panel",
         false,
         {{"panel", ArgFrom::Literal, "console"}, {"on", ArgFrom::PanelSwitch, ""}}},

        {"mmdm_action_help_usage", "mmdm_menu_help", Landing::Call, "help_usage", false, {}},
        {"mmdm_action_help_about", "mmdm_menu_help", Landing::Call, "help_about", false, {}},
    };
    return rows;
}

}

const std::vector<MenuAction> &menu_actions() { return table(); }

const MenuAction *find_a_menu_action(const std::string &name) {
    for (const MenuAction &row : table()) {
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
