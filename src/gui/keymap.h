#pragma once

#include <string>
#include <vector>

namespace mmdm {
namespace gui {

//   Where a key's press lands: a row of this window's menus (the same entry a click on that row lands on), the
//   viewport's own keyboard entry (the drags and the switches a gesture answers to), or one call with no parameters.
enum class KeyLanding { MenuRow, ViewportKey, Call };

//   One row of the one table: the combination, where it lands, and the sentence a reader gets about it. A row that
//   lands on a menu row also carries that combination beside the row, so the menu and the keyboard read one table.
struct KeyRow {
    const char *key;
    bool ctrl = false;
    bool shift = false;
    bool alt = false;
    KeyLanding landing = KeyLanding::MenuRow;
    const char *target = "";
    const char *what = "";
};

const std::vector<KeyRow> &the_keymap();

//   The one call the viewport's own keys go to: a row of that landing hands it the key's own name as its "key".
const char *const the_viewport_key_call_name();

//   The name a press of this row lands on: the menu row it runs, the viewport's keyboard call, or a call by its name.
const char *the_landing_name(const KeyRow &row);

//   The row a combination is, or null: the window's key entry, the key call and the reading all ask this one.
const KeyRow *find_a_key_row(int key, bool ctrl, bool shift, bool alt);
const KeyRow *find_a_key_row_of_a_menu_row(const std::string &menu_row);

//   The combination as the window spells it (the menu, the reading and a refusal write the same line).
std::string key_combination_text(const KeyRow &row);

//   A key's name and back: one letter, one digit, or one of the names key_names_text() lists.
bool key_named(const std::string &name, int *key);
std::string key_names_text();
//   Every combination this window answers to, in one line: what a refusal spells so a reader sees what to press.
std::string keymap_text();

}
}
