#pragma once

#include <string>
#include <vector>

namespace mmdm {
namespace gui {

//   Where a menu row lands: on a call of the one table, or on a script this run carries.
enum class Landing { Call, Script };

//   One argument of a menu row, and where its value comes from: a literal in the table, a file the person picked, or
//   the opposite of the cell this row names (a row says the target, not the state it stands in today).
enum class ArgFrom { Literal, Path, PanelSwitch, DisplaySwitch, PhysicsSwitch, Frame };

struct ActionArg {
    std::string name;
    ArgFrom from = ArgFrom::Literal;
    std::string value;
    std::string dialog_kind;
};

//   One row of this window's menus: the name it answers to, the menu it stands in, where it lands, and what it hands
//   that landing. The row is the window's own knowledge, so it lives beside the window and not in a value.
struct MenuAction {
    std::string name;
    std::string menu;
    Landing landing = Landing::Call;
    std::string command;
    bool separator_before = false;
    std::vector<ActionArg> args;
};

const std::vector<MenuAction> &the_menu_actions();
const MenuAction *find_a_menu_action(const std::string &name);

//   Whether this row stands in a cell of some value rather than being a one-shot order: the four that say what the
//   viewport shows and how the preview starts. Only those carry a tick.
bool the_row_holds_a_cell(const MenuAction &row);

//   The one panel toggle the View menu carries beside the rows above: the console is not an action of the session, it
//   is a dock that comes and goes.
const char *const the_console_toggle_name();
const char *const the_console_toggle_menu();

//   The four menus, in the order the menu bar shows them, and the object name each one answers to.
struct MenuTitle {
    const char *object_name;
    const char *catalog_key;
};
const std::vector<MenuTitle> &the_menus();

}
}
