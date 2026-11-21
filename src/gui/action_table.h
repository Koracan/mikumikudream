#pragma once

#include <string>
#include <vector>

namespace mmdm {
namespace gui {

//   Where a menu row lands: on a call of the one table, or on a script this run carries.
enum class Landing { Call, Script };

//   One argument of a menu row, and where its value comes from: a literal in the table, a whole number in the table, the
//   frame the cursor stands on, or the opposite of the cell this row names (a row says the target, not the state it
//   stands in today).
enum class ArgFrom {
    Literal,
    Whole,
    PanelSwitch,
    DisplaySwitch,
    PhysicsSwitch,
    PlaybackSwitch,
    AttachmentSwitch,
    Frame
};

struct ActionArg {
    std::string name;
    ArgFrom from = ArgFrom::Literal;
    //   The text a literal carries; a whole number carries its own field and leaves this empty.
    std::string value;
    long long whole = 0;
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

const std::vector<MenuAction> &menu_actions();
const MenuAction *find_a_menu_action(const std::string &name);

//   Whether this row stands in a cell of some value rather than being a one-shot order: the rows that say what the
//   viewport shows, how the preview starts, and which panel docks are up. Only those carry a tick.
bool row_holds_a_cell(const MenuAction &row);

//   The four menus, in the order the menu bar shows them, and the object name each one answers to.
struct MenuTitle {
    const char *object_name;
    const char *catalog_key;
};
const std::vector<MenuTitle> &menus();

//   The call a script makes to run one row of this table the way a click on it does.
void register_actions_calls();

}
}
