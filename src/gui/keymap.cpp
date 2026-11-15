#include "gui/keymap.h"

#include <QtCore/QKeyCombination>
#include <QtCore/QString>
#include <QtGui/QKeySequence>

#include <cctype>

namespace mmdm {
namespace gui {
namespace {

struct NamedKey {
    const char *name;
    int key;
};

//   The names a key is spelled by besides one letter or one digit: a refusal lists them all, so this is the one
//   place a name and a key code are the same fact.
//   The sign and the point are named too: the cells of the properties panel hold decimal numbers, so a keyboard driven
//   from outside could not type one of them without these two.
const NamedKey kNamedKeys[] = {
    {"backspace", Qt::Key_Backspace}, {"comma", Qt::Key_Comma},       {"delete", Qt::Key_Delete},
    {"down", Qt::Key_Down},           {"end", Qt::Key_End},           {"enter", Qt::Key_Enter},
    {"escape", Qt::Key_Escape},       {"home", Qt::Key_Home},         {"left", Qt::Key_Left},
    {"minus", Qt::Key_Minus},         {"pagedown", Qt::Key_PageDown}, {"pageup", Qt::Key_PageUp},
    {"period", Qt::Key_Period},       {"return", Qt::Key_Return},     {"right", Qt::Key_Right},
    {"space", Qt::Key_Space},         {"tab", Qt::Key_Tab},           {"up", Qt::Key_Up},
};

int key_of_name(const std::string &name) {
    if (name.size() == 1) {
        const char lower = static_cast<char>(std::tolower(static_cast<unsigned char>(name[0])));
        if (lower >= 'a' && lower <= 'z')
            return Qt::Key_A + (lower - 'a');
        if (lower >= '0' && lower <= '9')
            return Qt::Key_0 + (lower - '0');
    }
    for (const NamedKey &row : kNamedKeys) {
        if (name == row.name)
            return row.key;
    }
    return 0;
}

Qt::KeyboardModifiers the_modifiers_of(const KeyRow &row) {
    Qt::KeyboardModifiers modifiers = Qt::NoModifier;
    if (row.ctrl)
        modifiers |= Qt::ControlModifier;
    if (row.shift)
        modifiers |= Qt::ShiftModifier;
    if (row.alt)
        modifiers |= Qt::AltModifier;
    return modifiers;
}

}

const std::vector<KeyRow> &the_keymap() {
    static const std::vector<KeyRow> rows = {
        {"z", true, false, false, KeyLanding::MenuRow, "mmdm_action_undo",
         "undo one step (one outermost scope = one step: a call, or a script); on an empty stack the key answers by"
         " name instead of doing nothing"},
        {"z", true, true, false, KeyLanding::MenuRow, "mmdm_action_redo", "put the step that was undone back"},
        {"y", true, false, false, KeyLanding::MenuRow, "mmdm_action_redo",
         "the same step as ctrl+shift+z: two combinations, one row of the menu"},
        {"return", false, false, false, KeyLanding::MenuRow, "mmdm_action_keypose",
         "write the pose this frame shows into a key: a drag only holds a candidate pose, this is what writes it"},
        {"escape", false, false, false, KeyLanding::ViewportKey, "escape",
         "drop the candidate pose a drag holds: nothing is written and the picture goes back on the keys"},
        {"space", false, false, false, KeyLanding::ViewportKey, "space",
         "start or stop the playback: the cursor walks one frame per beat, and while it runs a write into a key is"
         " refused by name"},
        {"p", true, false, false, KeyLanding::MenuRow, "mmdm_action_play_pause",
         "the same switch as the space bar, for hands that stay on the modifiers"},
        {"left", false, false, false, KeyLanding::MenuRow, "mmdm_action_step_back_one",
         "move the cursor back one frame, clamped to the first frame"},
        {"right", false, false, false, KeyLanding::MenuRow, "mmdm_action_step_forward_one",
         "move the cursor forward one frame, clamped to the last frame"},
        {"pageup", false, false, false, KeyLanding::MenuRow, "mmdm_action_step_back_ten",
         "move the cursor back ten frames, clamped to the first frame"},
        {"pagedown", false, false, false, KeyLanding::MenuRow, "mmdm_action_step_forward_ten",
         "move the cursor forward ten frames, clamped to the last frame"},
        {"c", false, false, false, KeyLanding::MenuRow, "mmdm_action_view_bones",
         "show or hide the overlay layer: the selected model's bone markers and the scene camera's gizmo"},
        {"g", false, false, false, KeyLanding::ViewportKey, "g",
         "start a translate drag on the bone, the controller or the scene camera this viewport has selected"},
        {"r", false, false, false, KeyLanding::ViewportKey, "r", "start a rotate drag on that same subject"},
        {"x", false, false, false, KeyLanding::ViewportKey, "x",
         "lock the axis of the drag a g or r key runs to the x axis (a translate, or a turn around it)"},
        {"y", false, false, false, KeyLanding::ViewportKey, "y", "lock that same drag to the y axis"},
        {"z", false, false, false, KeyLanding::ViewportKey, "z", "lock that same drag to the z axis"},
        {"delete", false, false, false, KeyLanding::Call, "delete_key",
         "delete the key the time view has selected; the structure view only selects, so there it deletes nothing"},
    };
    return rows;
}

const char *const the_viewport_key_call_name() { return "viewport_key"; }

const char *the_landing_name(const KeyRow &row) {
    return row.landing == KeyLanding::ViewportKey ? the_viewport_key_call_name() : row.target;
}

const KeyRow *find_a_key_row(int key, bool ctrl, bool shift, bool alt) {
    for (const KeyRow &row : the_keymap()) {
        if (key_of_name(row.key) == key && row.ctrl == ctrl && row.shift == shift && row.alt == alt)
            return &row;
    }
    return nullptr;
}

const KeyRow *find_a_key_row_of_a_menu_row(const std::string &menu_row) {
    if (menu_row.empty())
        return nullptr;
    for (const KeyRow &row : the_keymap()) {
        if (row.landing == KeyLanding::MenuRow && menu_row == row.target)
            return &row;
    }
    return nullptr;
}

std::string key_combination_text(const KeyRow &row) {
    const QKeySequence sequence(QKeyCombination(the_modifiers_of(row), static_cast<Qt::Key>(key_of_name(row.key))));
    return sequence.toString(QKeySequence::PortableText).toStdString();
}

bool key_named(const std::string &name, int *key) {
    const int named = key_of_name(name);
    if (named == 0)
        return false;
    if (key != nullptr)
        *key = named;
    return true;
}

std::string key_names_text() {
    std::string names = "a single letter, a digit, or one of ";
    bool first = true;
    for (const NamedKey &row : kNamedKeys) {
        names += (first ? "" : ", ") + std::string(row.name);
        first = false;
    }
    return names;
}

std::string keymap_text() {
    std::string text;
    for (const KeyRow &row : the_keymap())
        text += (text.empty() ? "" : " / ") + key_combination_text(row);
    return text;
}

}
}
