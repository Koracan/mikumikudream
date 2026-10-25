#include "gui/keymap.h"

#include <QtCore/QKeyCombination>
#include <QtCore/QString>
#include <QtGui/QKeySequence>

#include <cctype>
#include <string>

namespace mmdm {
namespace gui {
namespace {

struct NamedKey {
    const char *name;
    int key;
};

const NamedKey kNamedKeys[] = {
    {"space", Qt::Key_Space}, {"escape", Qt::Key_Escape},       {"return", Qt::Key_Return},
    {"tab", Qt::Key_Tab},     {"backspace", Qt::Key_Backspace}, {"delete", Qt::Key_Delete},
    {"left", Qt::Key_Left},   {"right", Qt::Key_Right},         {"up", Qt::Key_Up},
    {"down", Qt::Key_Down},   {"pageup", Qt::Key_PageUp},       {"pagedown", Qt::Key_PageDown},
};

int key_of_name(const std::string &name) {
    if (name.size() == 1) {
        const char lower = static_cast<char>(std::tolower(static_cast<unsigned char>(name[0])));
        if (lower >= 'a' && lower <= 'z')
            return Qt::Key_A + (lower - 'a');
    }
    for (const NamedKey &row : kNamedKeys) {
        if (name == row.name)
            return row.key;
    }
    return 0;
}

}

const std::vector<KeyRow> &keymap() {
    static const std::vector<KeyRow> rows = {
        {"z", true, false, false, "mmdm_action_undo",
         "undo one step (one gesture = one step); on an empty stack the key answers by name instead of doing nothing"},
        {"z", true, true, false, "mmdm_action_redo", "put the step that was undone back"},
        {"return", false, false, false, "mmdm_action_keypose",
         "write the pose this frame shows into a key: a drag only holds a candidate pose, this is what writes it"
         " (Esc drops it)"},
        {"p", true, false, false, "mmdm_action_play_pause",
         "start or stop the resident playback beat; the space bar stays the viewport's own key (a modal drag"
         " confirms with it)"},
        {"left", false, false, false, "mmdm_action_step_back_one",
         "move the cursor back one frame, clamped to the first frame; the world is not run"},
        {"right", false, false, false, "mmdm_action_step_forward_one",
         "move the cursor forward one frame, clamped to the last frame; the world is not run"},
        {"pageup", false, false, false, "mmdm_action_step_back_ten",
         "move the cursor back ten frames, clamped to the first frame; the world is not run"},
        {"pagedown", false, false, false, "mmdm_action_step_forward_ten",
         "move the cursor forward ten frames, clamped to the last frame; the world is not run"},
        {"c", false, false, false, "mmdm_action_view_bones",
         "show or hide the bone overlay of the selected model; it changes what is drawn, not the edit data"},
    };
    return rows;
}

const KeyRow *find_key_row(int key, bool ctrl, bool shift, bool alt) {
    for (const KeyRow &row : keymap()) {
        if (key_of_name(row.key) == key && row.ctrl == ctrl && row.shift == shift && row.alt == alt)
            return &row;
    }
    return nullptr;
}

const KeyRow *find_key_row_for_action(const std::string &action) {
    for (const KeyRow &row : keymap()) {
        if (action == row.action)
            return &row;
    }
    return nullptr;
}

std::string key_combination_text(bool ctrl, bool shift, bool alt, const std::string &key) {
    std::string text;
    if (ctrl)
        text += "ctrl+";
    if (shift)
        text += "shift+";
    if (alt)
        text += "alt+";
    text += key;
    return text;
}

std::string key_combination_text(const KeyRow &row) {
    return key_combination_text(row.ctrl, row.shift, row.alt, row.key);
}

QKeySequence key_sequence(const KeyRow &row) {
    Qt::KeyboardModifiers modifiers = Qt::NoModifier;
    if (row.ctrl)
        modifiers |= Qt::ControlModifier;
    if (row.shift)
        modifiers |= Qt::ShiftModifier;
    if (row.alt)
        modifiers |= Qt::AltModifier;
    return QKeySequence(QKeyCombination(modifiers, static_cast<Qt::Key>(key_of_name(row.key))));
}

bool key_named(const std::string &name, int *key) {
    const int found = key_of_name(name);
    if (found == 0)
        return false;
    if (key != nullptr)
        *key = found;
    return true;
}

std::string key_text_of(int key, bool shift) {
    if (key >= Qt::Key_A && key <= Qt::Key_Z) {
        const char letter = static_cast<char>('a' + (key - Qt::Key_A));
        return std::string(1, shift ? static_cast<char>(std::toupper(static_cast<unsigned char>(letter))) : letter);
    }
    if (key == Qt::Key_Space)
        return std::string(" ");
    return std::string();
}

std::string keymap_text() {
    std::string text;
    for (const KeyRow &row : keymap()) {
        if (!text.empty())
            text += " / ";
        text += key_combination_text(row);
    }
    return text;
}

std::string key_names_text() {
    std::string text = "a / b / ... / z";
    for (const NamedKey &row : kNamedKeys) {
        text += " / ";
        text += row.name;
    }
    return text;
}

}
}
