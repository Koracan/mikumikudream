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

namespace {

//  手势那几行不是菜单项：它们的处理者只有一处，指到哪一格由下面那一个函数说。回车那一行同时是
//  edit.keypose 那条菜单动作，它的手势面是"结束这一条拖拽、再把键落下去"。
const char *const kGestureTranslateAction = "mmdm_action_gizmo_translate";
const char *const kGestureRotateAction = "mmdm_action_gizmo_rotate";
const char *const kGestureConfirmAction = "mmdm_action_keypose";
const char *const kGestureCancelAction = "mmdm_action_gizmo_cancel";
const char *const kGestureAxisAction = "mmdm_action_gizmo_axis";

}

bool the_row_is_a_gesture_key(const KeyRow &row, GestureKey *out) {
    if (row.action == nullptr)
        return false;
    const std::string action = row.action;
    GestureKey which = GestureKey::Translate;
    if (action == kGestureTranslateAction)
        which = GestureKey::Translate;
    else if (action == kGestureRotateAction)
        which = GestureKey::Rotate;
    else if (action == kGestureConfirmAction)
        which = GestureKey::Confirm;
    else if (action == kGestureCancelAction)
        which = GestureKey::Cancel;
    else if (action == kGestureAxisAction)
        which = GestureKey::Axis;
    else
        return false;
    if (out != nullptr)
        *out = which;
    return true;
}

const char *gesture_key_name(GestureKey key) {
    switch (key) {
    case GestureKey::Translate:
        return "translate";
    case GestureKey::Rotate:
        return "rotate";
    case GestureKey::Confirm:
        return "confirm";
    case GestureKey::Cancel:
        return "cancel";
    case GestureKey::Axis:
        return "axis";
    }
    return "";
}

const std::vector<KeyRow> &keymap() {
    static const std::vector<KeyRow> rows = {
        {"z", true, false, false, "mmdm_action_undo",
         "undo one step (one outermost scope = one step: a call, or a script); on an empty stack the key answers by"
         " name instead of doing nothing"},
        {"z", true, true, false, "mmdm_action_redo", "put the step that was undone back"},
        {"return", false, false, false, "mmdm_action_keypose",
         "write the pose this frame shows into a key: a drag only holds a candidate pose, this is what writes it"
         " (Esc drops it)"},
        {"escape", false, false, false, "mmdm_action_gizmo_cancel",
         "drop the candidate pose this drag holds: nothing is written, the undo stack does not move and the"
         " picture goes back on the pose the keys put there"},
        {"p", true, false, false, "mmdm_action_play_pause",
         "start or stop the playback: the cursor walks one frame per beat, and while it runs a write into a key is"
         " refused by name; the space bar stays the viewport's own key (a modal drag confirms with it)"},
        {"left", false, false, false, "mmdm_action_step_back_one",
         "move the cursor back one frame, clamped to the first frame, and bring the world to that frame"},
        {"right", false, false, false, "mmdm_action_step_forward_one",
         "move the cursor forward one frame, clamped to the last frame, and bring the world to that frame"},
        {"pageup", false, false, false, "mmdm_action_step_back_ten",
         "move the cursor back ten frames, clamped to the first frame, and bring the world to that frame"},
        {"pagedown", false, false, false, "mmdm_action_step_forward_ten",
         "move the cursor forward ten frames, clamped to the last frame, and bring the world to that frame"},
        {"c", false, false, false, "mmdm_action_view_bones",
         "show or hide the overlay layer (the selected model's bone markers and the scene camera's gizmo); it"
         " changes what is drawn, not the edit data"},
        {"g", false, false, false, "mmdm_action_gizmo_translate",
         "start a translate gesture on the current gesture target (the bone or the controller the viewport has"
         " selected); the window takes this key before any widget that is not a text input, so a structure view"
         " that holds the keyboard starts the same gesture"},
        {"r", false, false, false, "mmdm_action_gizmo_rotate",
         "start a rotate gesture on that same target; the rest is the same as g"},
        {"x", false, false, false, "mmdm_action_gizmo_axis",
         "switch the drag that is running to the x axis; the key that was pressed says which axis, and all three"
         " axis keys name this one row"},
        {"y", false, false, false, "mmdm_action_gizmo_axis",
         "switch that same drag to the y axis (the key says which axis; one row for all three)"},
        {"z", false, false, false, "mmdm_action_gizmo_axis",
         "switch that same drag to the z axis (the key says which axis; one row for all three)"},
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
