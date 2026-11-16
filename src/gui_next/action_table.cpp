#include "gui_next/action_table.h"

#include "gui_next/interface_support.h"
#include "gui_next/window.h"

#include "operators/answer.h"
#include "operators/operator.h"

namespace mmdm {
namespace gui {
namespace {

using operators::Answer;
using operators::AnswerData;
using operators::DataType;

//   The rows, in the order the menus show them. Every row names one landing and the arguments that landing takes;
//   the switches among them name the target, not the state, so a row is read the same way whatever the window shows.
const std::vector<MenuAction> &the_table() {
    static const std::vector<MenuAction> rows = {
        {"mmdm_action_new_project", "mmdm_menu_file", Landing::Call, "new_project", false, {}},
        {"mmdm_action_import_pmx",
         "mmdm_menu_file",
         Landing::Call,
         "add_model",
         false,
         {{"path", ArgFrom::Path, "", "open-model"}}},
        {"mmdm_action_import_vmd",
         "mmdm_menu_file",
         Landing::Call,
         "open_motion",
         false,
         {{"path", ArgFrom::Path, "", "open-motion"}}},
        {"mmdm_action_open_project",
         "mmdm_menu_file",
         Landing::Call,
         "open_project",
         false,
         {{"path", ArgFrom::Path, "", "open-project"}}},
        {"mmdm_action_save_project", "mmdm_menu_file", Landing::Script, "python_scripts/save_project.py", false, {}},
        {"mmdm_action_export_baked_vmd",
         "mmdm_menu_file",
         Landing::Call,
         "export_baked_vmd",
         false,
         {{"path", ArgFrom::Path, "", "export-baked-vmd"}}},
        {"mmdm_action_quit", "mmdm_menu_file", Landing::Script, "python_scripts/close_window.py", true, {}},

        {"mmdm_action_undo", "mmdm_menu_edit", Landing::Call, "undo", false, {}},
        {"mmdm_action_redo", "mmdm_menu_edit", Landing::Call, "redo", false, {}},
        {"mmdm_action_keypose",
         "mmdm_menu_edit",
         Landing::Call,
         "keypose",
         false,
         {{"bone", ArgFrom::Literal, "None", ""}, {"frame", ArgFrom::Frame, "", ""}}},
        {"mmdm_action_build_controllers", "mmdm_menu_edit", Landing::Call, "build_controllers", true, {}},

        {"mmdm_action_view_viewport",
         "mmdm_menu_view",
         Landing::Call,
         "switch_panel",
         false,
         {{"panel", ArgFrom::Literal, "viewport", ""}, {"on", ArgFrom::PanelSwitch, "", ""}}},
        {"mmdm_action_view_timeline",
         "mmdm_menu_view",
         Landing::Call,
         "switch_panel",
         false,
         {{"panel", ArgFrom::Literal, "timeline", ""}, {"on", ArgFrom::PanelSwitch, "", ""}}},
        {"mmdm_action_view_structure",
         "mmdm_menu_view",
         Landing::Call,
         "switch_panel",
         false,
         {{"panel", ArgFrom::Literal, "structure", ""}, {"on", ArgFrom::PanelSwitch, "", ""}}},
        {"mmdm_action_view_properties",
         "mmdm_menu_view",
         Landing::Call,
         "switch_panel",
         false,
         {{"panel", ArgFrom::Literal, "properties", ""}, {"on", ArgFrom::PanelSwitch, "", ""}}},
        {"mmdm_action_view_attach", "mmdm_menu_view", Landing::Call, "attach_view", false, {}},
        {"mmdm_action_view_physics",
         "mmdm_menu_view",
         Landing::Call,
         "switch_physics",
         false,
         {{"on", ArgFrom::PhysicsSwitch, "", ""}}},
        {"mmdm_action_view_preview_export",
         "mmdm_menu_view",
         Landing::Call,
         "set_preview",
         false,
         {{"name", ArgFrom::Literal, "export", ""}}},
        {"mmdm_action_view_preview_real_time",
         "mmdm_menu_view",
         Landing::Call,
         "set_preview",
         false,
         {{"name", ArgFrom::Literal, "real-time", ""}}},
        {"mmdm_action_view_gizmo",
         "mmdm_menu_view",
         Landing::Call,
         "render_display",
         true,
         {{"gizmo", ArgFrom::DisplaySwitch, "", ""}}},
        {"mmdm_action_view_grid",
         "mmdm_menu_view",
         Landing::Call,
         "render_display",
         false,
         {{"grid", ArgFrom::DisplaySwitch, "", ""}}},
        {"mmdm_action_view_axes",
         "mmdm_menu_view",
         Landing::Call,
         "render_display",
         false,
         {{"axes", ArgFrom::DisplaySwitch, "", ""}}},
        {"mmdm_action_view_reset_physics", "mmdm_menu_view", Landing::Call, "reset_physics", false, {}},
        {"mmdm_action_play_pause", "mmdm_menu_view", Landing::Call, "play_pause", true, {}},
        {"mmdm_action_view_bones",
         "mmdm_menu_view",
         Landing::Call,
         "render_display",
         false,
         {{"overlay", ArgFrom::DisplaySwitch, "", ""}}},
        {"mmdm_action_step_back_one",
         "mmdm_menu_view",
         Landing::Call,
         "step_frame",
         true,
         {{"frames", ArgFrom::Literal, "-1", ""}}},
        {"mmdm_action_step_forward_one",
         "mmdm_menu_view",
         Landing::Call,
         "step_frame",
         false,
         {{"frames", ArgFrom::Literal, "1", ""}}},
        {"mmdm_action_step_back_ten",
         "mmdm_menu_view",
         Landing::Call,
         "step_frame",
         false,
         {{"frames", ArgFrom::Literal, "-10", ""}}},
        {"mmdm_action_step_forward_ten",
         "mmdm_menu_view",
         Landing::Call,
         "step_frame",
         false,
         {{"frames", ArgFrom::Literal, "10", ""}}},
        {"mmdm_action_view_console",
         "mmdm_menu_view",
         Landing::Call,
         "switch_panel",
         false,
         {{"panel", ArgFrom::Literal, "console", ""}, {"on", ArgFrom::PanelSwitch, "", ""}}},

        {"mmdm_action_help_usage", "mmdm_menu_help", Landing::Call, "help_usage", false, {}},
        {"mmdm_action_help_about", "mmdm_menu_help", Landing::Call, "help_about", false, {}},
    };
    return rows;
}

}

const std::vector<MenuAction> &the_menu_actions() { return the_table(); }

const MenuAction *find_a_menu_action(const std::string &name) {
    for (const MenuAction &row : the_table()) {
        if (row.name == name)
            return &row;
    }
    return nullptr;
}

bool the_row_holds_a_cell(const MenuAction &row) {
    return row.command == "set_preview" || row.command == "switch_physics" || row.command == "render_display" ||
           row.command == "attach_view" || row.command == "switch_panel";
}

const std::vector<MenuTitle> &the_menus() {
    static const std::vector<MenuTitle> menus = {
        {"mmdm_menu_file", "menu.file"},
        {"mmdm_menu_edit", "menu.edit"},
        {"mmdm_menu_view", "menu.view"},
        {"mmdm_menu_help", "menu.help"},
    };
    return menus;
}

void register_the_actions_calls() {
    add_operator(a_call_with_data(
        "trigger_action", "trigger one row of this window's menu by its stable name, the way a click does",
        {
            {"action", true,
             "the stable name of the action to trigger (or of a panel switch); the refusal of an"
             " unknown name lists every name this window knows",
             "", operators::ParamType::Text},
        },
        AnswerData{"the menu row this call triggered, the call it ran and what that call answered",
                   {{"action", DataType::Text}, {"command", DataType::Text}, {"landed", DataType::Text}}},
        [](const operators::Params &params, const EditData &, const session::View &, const session::EditStack &) {
            Answer answer;
            MainWindow *window = the_window_or_nothing("trigger_action", answer);
            if (window == nullptr)
                return answer;
            answer.reading.shape = operators::AnswerShape::Text;
            const std::string name = operators::param_text(params, "action");
            if (find_a_menu_action(name) == nullptr) {
                std::string known;
                for (const MenuAction &row : the_menu_actions())
                    known += (known.empty() ? "" : ", ") + row.name;
                answer.refuse("trigger_action: refusing: '" + name + "' is not a name this window knows (" + known +
                              "); nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            std::string problem;
            const std::string landed = window->trigger(name, &problem);
            if (!problem.empty()) {
                answer.refuse(problem);
                answer.reading.text = answer.refusal;
                return answer;
            }
            answer.reading.text = std::string("{\"action\":") + a_quoted(name) +
                                  ",\"command\":" + a_quoted(window->the_last_answer_command()) +
                                  ",\"landed\":" + a_quoted(landed) + "}";
            return answer;
        }));
}

}
}
