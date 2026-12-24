#pragma once

import mmdm.gizmo;
import mmdm.operators;
import mmdm.session;

import mmdm.operator_base;

#include <string>
#include <vector>

class QEvent;
class QObject;
class QQuickWindow;

namespace mmdm {
namespace gui {

class MainWindow;

//   Where a key's press lands: a row of this window's menus (the same entry a click on that row lands on), one drag
//   call of the viewport (the drags a gesture answers to), or one call with no parameters.
enum class KeyLanding { MenuRow, DragKey, Call };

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

const std::vector<KeyRow> &keymap();

//   The one call the viewport's own keys go to: a row of that landing hands it the key's own name as its "key".
const char *const drag_key_call_name();

//   The name a press of this row lands on: the menu row it runs, the viewport's keyboard call, or a call by its name.
const char *landing_name(const KeyRow &row);

//   The row a combination is, or null: the window's key entry, the key call and the reading all ask this one.
const KeyRow *find_a_key_row(int key, bool ctrl, bool shift, bool alt);
const KeyRow *find_a_key_row_of_a_menu_row(const std::string &menu_row);

//   The row this scene writes under one name, or null: a click and a press both find their row here, so the two roads
//   cannot land on different objects. A scene that has not loaded yet holds none.
QObject *menu_row_of_the_scene(const QQuickWindow *scene, const std::string &name);

//   One menu row a key of this window sends a press to: the combination that lands there, the row it names, and whether
//   this scene writes that row at all. A row the scene never wrote is a key that does nothing, so this is what the pass
//   once the scene is up says and what the keymap reading answers.
struct KeyTarget {
    std::string combination;
    std::string target;
    bool found = false;
};
std::vector<KeyTarget> key_targets(const QQuickWindow *scene);

//   One reading of the table: the rows, and beside them every menu row a key lands on with whether this scene really
//   writes that row. The call and the window's own face are the same reading, and a scene not loaded yet answers no
//   menu row. The window, the reading and a refusal of a combination all name the same landing and the same sentence.
void write_keymap_data(operators::OperatorData data, const QQuickWindow *scene);

//   The sentence a key whose row this scene never wrote is told with: the pass once the scene is up says it of every
//   such key, and a press of that key says it again.
std::string a_key_with_no_row_text(const std::string &combination, const std::string &target);

//   The combination as the window spells it (the menu, the reading and a refusal write the same line).
std::string key_combination_text(const KeyRow &row);

//   A key's name and back: one letter, one digit, or one of the names key_names_text() lists.
bool key_named(const std::string &name, int *key);
std::string key_names_text();

//   The rows the key entry takes before the item that holds the keyboard: a letter or a digit a search box would
//   swallow, the space and the return a button would press, and the escape a popup would close with.
bool row_is_taken_from_focus(const KeyRow &row);

//   Whether the keyboard stands in a text input right now. Such an item holds every key it is given, so the table
//   answers nothing while it has the focus.
bool keyboard_is_in_a_text_input(const QQuickWindow *window);

//   One row run by this window: the menu row it triggers, the viewport's key call, or a call by its name.
void run_key_row(MainWindow &window, const KeyRow &row);

//   The two halves of one press. The first is the filter every key of this window passes before the item that holds
//   the keyboard (and answers true when the table took the press out of its hands); the second is what the scene asks
//   when that item let a press go.
bool key_is_taken_before_focus(MainWindow &window, QObject *watched, QEvent *event);
bool key_is_taken_after_focus(MainWindow &window, int key, int modifiers);

}
}
