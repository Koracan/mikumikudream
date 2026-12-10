#include "gui/keymap.h"

#include "gui/interface_support.h"
#include "gui/window.h"

#include "core/text_builder.h"
#include "operators/answer.h"
#include "operators/operator.h"

#include <QtCore/QKeyCombination>
#include <QtCore/QObject>
#include <QtCore/QString>
#include <QtGui/QKeyEvent>
#include <QtGui/QKeySequence>
#include <QtQuick/QQuickItem>
#include <QtQuick/QQuickWindow>

#include <algorithm>
#include <cctype>

namespace mmdm {
namespace gui {
namespace {

using operators::Answer;
using operators::OperatorData;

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

Qt::KeyboardModifiers modifiers_of(const KeyRow &row) {
    Qt::KeyboardModifiers modifiers = Qt::NoModifier;
    if (row.ctrl)
        modifiers |= Qt::ControlModifier;
    if (row.shift)
        modifiers |= Qt::ShiftModifier;
    if (row.alt)
        modifiers |= Qt::AltModifier;
    return modifiers;
}

//   A menu of this window standing open is on top of the scene: it answers the arrows, the return and the escape of
//   its own rows, so the table keeps out of the way while one of them is up. The menus are the window's own popups and
//   the ones it registers by name.
bool a_menu_of_this_window_is_open(const MainWindow &window) {
    for (const char *menu : {"mmdm_menu_file", "mmdm_menu_edit", "mmdm_menu_view", "mmdm_menu_help"}) {
        const QObject *found = window.widget_named(menu);
        if (found != nullptr && found->property("visible").toBool())
            return true;
    }
    return false;
}

//   A text input is an item that holds a cursor and a selection: every key it is handed is its own text, so the table
//   answers nothing while one of them holds the keyboard. The two marks are the cursor's own position and the start of
//   the selection, which no other item of this scene carries.
bool item_holds_a_cursor(const QQuickItem *item) {
    return item != nullptr && item->property("cursorPosition").isValid() && item->property("selectionStart").isValid();
}

const KeyRow *row_of_a_press(int key, Qt::KeyboardModifiers modifiers) {
    return find_a_key_row(key, (modifiers & Qt::ControlModifier) != 0, (modifiers & Qt::ShiftModifier) != 0,
                          (modifiers & Qt::AltModifier) != 0);
}

//   Whether this key is a press of this window at all, and whether the table may answer it: a dialog of this window is
//   up, a menu of it stands open, the export popup is up, or the keyboard is inside a text input, and the press belongs
//   to somebody else.
bool table_keeps_out(MainWindow &window, const QQuickWindow *quick_window) {
    return window.modal_is_up() || window.export_popup_is_up() || a_menu_of_this_window_is_open(window) ||
           keyboard_is_in_a_text_input(quick_window);
}

}

//   The rows one reading spells, in the order the table holds them: the window, the reading and a refusal of a
//   combination all name the same landing and the same sentence. Beside them stand the menu rows those keys land on,
//   each asked of the scene by name, so a key whose row never arrived is readable and not only audible.
void write_keymap_data(OperatorData data, const QQuickWindow *scene) {
    data.key("rows").begin_array();
    for (const KeyRow &row : keymap()) {
        const char *landing = row.landing == KeyLanding::MenuRow
                                  ? "menu_row"
                                  : (row.landing == KeyLanding::ViewportKey ? "viewport_key" : "call");
        data.begin_object();
        data.key("combination").text(key_combination_text(row));
        data.key("key").text(row.key);
        data.key("ctrl").truth(row.ctrl);
        data.key("shift").truth(row.shift);
        data.key("alt").truth(row.alt);
        data.key("landing").text(landing);
        data.key("lands_on").text(landing_name(row));
        data.key("what").text(row.what);
        data.end_object();
    }
    data.end_array();
    data.key("menu_targets").begin_array();
    for (const KeyTarget &target : key_targets(scene)) {
        data.begin_object();
        data.key("combination").text(target.combination);
        data.key("target").text(target.target);
        data.key("found").truth(target.found);
        data.end_object();
    }
    data.end_array();
}

const std::vector<KeyRow> &keymap() {
    static const std::vector<KeyRow> rows = {
        {"z", true, false, false, KeyLanding::MenuRow, "mmdm_action_undo",
         "undo one step (one outermost scope = one step: a call, or a script); with nothing to undo the row is greyed"
         " and the key does nothing"},
        {"z", true, true, false, KeyLanding::MenuRow, "mmdm_action_redo", "put the step that was undone back"},
        {"y", true, false, false, KeyLanding::MenuRow, "mmdm_action_redo",
         "the same step as ctrl+shift+z: two combinations, one row of the menu"},
        {"s", true, false, false, KeyLanding::MenuRow, "mmdm_action_save_project",
         "write the session out to its own project file; a session that has none yet asks where to save it"},
        {"return", false, false, false, KeyLanding::MenuRow, "mmdm_action_keypose",
         "write the pose this frame shows into a key: a drag only holds a candidate pose, this is what writes it"},
        {"c", true, false, false, KeyLanding::MenuRow, "mmdm_action_copy_keys",
         "copy the keys the time view has selected into the key clipboard, anchored at the frame the cursor stands on"},
        {"x", true, false, false, KeyLanding::MenuRow, "mmdm_action_cut_keys",
         "put those keys into the key clipboard and delete them from the motion: one step, so one undo brings them"
         " back"},
        {"v", true, false, false, KeyLanding::MenuRow, "mmdm_action_paste_keys",
         "write the key clipboard onto the frames it was copied from, overwriting whatever stands there"},
        {"v", true, true, false, KeyLanding::MenuRow, "mmdm_action_paste_keys_relatively",
         "write the key clipboard shifted by the cursor's frame minus the frame it was copied at"},
        {"a", true, false, false, KeyLanding::MenuRow, "mmdm_action_select_all_keys",
         "select every key on every frame of the rows the time view shows: which rows those are is the filter's"
         " answer (the selected rows, the rows with keys, or all rows)"},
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

const char *const viewport_key_call_name() { return "drag_key"; }

const char *landing_name(const KeyRow &row) {
    return row.landing == KeyLanding::ViewportKey ? viewport_key_call_name() : row.target;
}

const KeyRow *find_a_key_row(int key, bool ctrl, bool shift, bool alt) {
    for (const KeyRow &row : keymap()) {
        if (key_of_name(row.key) == key && row.ctrl == ctrl && row.shift == shift && row.alt == alt)
            return &row;
    }
    return nullptr;
}

const KeyRow *find_a_key_row_of_a_menu_row(const std::string &menu_row) {
    if (menu_row.empty())
        return nullptr;
    for (const KeyRow &row : keymap()) {
        if (row.landing == KeyLanding::MenuRow && menu_row == row.target)
            return &row;
    }
    return nullptr;
}

QObject *menu_row_of_the_scene(const QQuickWindow *scene, const std::string &name) {
    QObject *row = scene != nullptr ? scene->findChild<QObject *>(QString::fromStdString(name)) : nullptr;
    return row != nullptr && row->inherits("QQuickAction") ? row : nullptr;
}

std::vector<KeyTarget> key_targets(const QQuickWindow *scene) {
    std::vector<KeyTarget> targets;
    for (const KeyRow &row : keymap()) {
        if (row.landing != KeyLanding::MenuRow)
            continue;
        targets.push_back(
            KeyTarget{key_combination_text(row), row.target, menu_row_of_the_scene(scene, row.target) != nullptr});
    }
    return targets;
}

std::string a_key_with_no_row_text(const std::string &combination, const std::string &target) {
    return TextBuilder()
        .literal("the keymap sends ")
        .literal(combination)
        .literal(" to '")
        .literal(target)
        .literal("', which this scene writes no row named: that key does nothing")
        .take();
}

std::string key_combination_text(const KeyRow &row) {
    const QKeySequence sequence(QKeyCombination(modifiers_of(row), static_cast<Qt::Key>(key_of_name(row.key))));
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

bool row_is_taken_from_focus(const KeyRow &row) {
    const std::string name = row.key;
    if (name.size() == 1)
        return std::isalnum(static_cast<unsigned char>(name[0])) != 0;
    return name == "space" || name == "escape" || name == "return";
}

bool keyboard_is_in_a_text_input(const QQuickWindow *window) {
    const QQuickItem *focus = window != nullptr ? window->activeFocusItem() : nullptr;
    while (focus != nullptr) {
        if (item_holds_a_cursor(focus))
            return true;
        focus = focus->parentItem();
    }
    return false;
}

//   A key that lands on a menu row runs that row itself, by the stable name a click on it gives: the scene's own Action,
//   which is the one object both roads trigger.
void run_key_row(MainWindow &window, const KeyRow &row) {
    if (row.landing == KeyLanding::MenuRow) {
        window.run_menu_row(row.target);
        return;
    }
    const std::string name = landing_name(row);
    operators::Params params;
    //   A key of the viewport stands on what the widget last saw: the drag a g or r key opens begins on the pixel the
    //   pointer was at, and the handles it grabs are laid out for that canvas.
    if (row.landing == KeyLanding::ViewportKey) {
        operators::put_param(params, name, "key", row.key);
        const Viewport *viewport = window.viewport();
        if (viewport != nullptr) {
            const QSize canvas = viewport->canvas();
            operators::put_param(params, name, "x", viewport->last_pointer().x);
            operators::put_param(params, name, "y", viewport->last_pointer().y);
            operators::put_param(params, name, "width", static_cast<long long>(canvas.width()));
            operators::put_param(params, name, "height", static_cast<long long>(canvas.height()));
        }
    }
    operators::OperatorResult answer;
    (void)window.call(name, params, answer);
}

bool key_is_taken_before_focus(MainWindow &window, QObject *watched, QEvent *event) {
    if (event == nullptr || event->type() != QEvent::KeyPress)
        return false;
    QQuickWindow *quick_window = window.window();
    if (quick_window == nullptr || watched == nullptr)
        return false;
    QQuickItem *item = qobject_cast<QQuickItem *>(watched);
    if (watched != quick_window && (item == nullptr || item->window() != quick_window))
        return false;
    if (table_keeps_out(window, quick_window))
        return false;
    const QKeyEvent *press = static_cast<QKeyEvent *>(event);
    const KeyRow *row = row_of_a_press(press->key(), press->modifiers());
    if (row == nullptr || !row_is_taken_from_focus(*row))
        return false;
    event->accept();
    run_key_row(window, *row);
    return true;
}

bool key_is_taken_after_focus(MainWindow &window, int key, int modifiers) {
    QQuickWindow *quick_window = window.window();
    if (quick_window == nullptr || table_keeps_out(window, quick_window))
        return false;
    const KeyRow *row = row_of_a_press(key, static_cast<Qt::KeyboardModifiers>(modifiers));
    if (row == nullptr)
        return false;
    run_key_row(window, *row);
    return true;
}

void register_keymap_calls() {
    operators::Operator keymap =
        a_visible_call("keymap", {},
                       "which key this window sends where: the shortcut table it answers to. Its data is the table"
                       " itself, one row per combination: the keys it is made of, the landing it names and the call"
                       " or menu row it lands on, and beside it every menu row a key lands on with whether this"
                       " scene really writes that row",
                       [](const operators::Params &, OperatorData data, const EditData &, const session::View &,
                          const session::EditStack &) {
                           Answer answer;
                           MainWindow *window = window_or_nothing("keymap", answer);
                           if (window == nullptr)
                               return answer;
                           write_keymap_data(data, window->window());
                           return answer;
                       });
    keymap.declares_data = [](io::DataSink &sink) { write_keymap_data(OperatorData(sink), nullptr); };
    add_operator(keymap);
}

}
}
