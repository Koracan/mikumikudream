#include "gui_next/key_widgets.h"

#include "gui_next/action_table.h"
#include "gui_next/window.h"

#include <QtCore/QObject>
#include <QtCore/QString>
#include <QtQuick/QQuickItem>

#include <string>

namespace mmdm {
namespace gui {
namespace {

std::string a_failure(const std::string &name, const std::string &what, const std::string &why) {
    return "[FAIL]   " + name + " [" + what + "]: " + why;
}

}

const std::vector<KeyWidget> &the_key_widgets() {
    static const std::vector<KeyWidget> keys = {
        {"mmdm_menubar", KeyKind::Node, "menu bar", 4},
        {"mmdm_menu_file", KeyKind::Node, "File menu", 8},
        {"mmdm_menu_edit", KeyKind::Node, "Edit menu", 5},
        {"mmdm_menu_view", KeyKind::Node, "View menu", 22},
        {"mmdm_menu_help", KeyKind::Node, "Help menu (the ticket requires a help menu)", 2},
        {"mmdm_central", KeyKind::Widget, "central area"},
        {"mmdm_viewport", KeyKind::Widget, "viewport placeholder"},
        {"mmdm_time_view", KeyKind::Widget, "time view (frame box / time / play / grid)"},
        {"mmdm_time_view_grid", KeyKind::Widget, "time view content: the frame columns and the diamonds"},
        {"mmdm_time_view_frame", KeyKind::Widget, "time view: the frame number box"},
        {"mmdm_time_view_play", KeyKind::Widget, "time view: the play / pause button"},
        {"mmdm_dock_structure", KeyKind::Widget, "panel: structure view (dock)"},
        {"mmdm_structure_tree", KeyKind::Widget, "panel content: the structure view tree"},
        {"mmdm_dock_properties", KeyKind::Widget, "panel: properties (dock)"},
        {"mmdm_properties_body", KeyKind::Widget, "panel content: the properties body"},
        {"mmdm_statusbar", KeyKind::Widget, "status bar"},
        {"mmdm_dock_console", KeyKind::HiddenPanel, "panel: Python console (hidden by default)"},
        {"mmdm_console_output", KeyKind::HiddenPanel, "panel content: the console output"},
    };
    return keys;
}

int the_size_checked_count() {
    int count = 0;
    for (const KeyWidget &key : the_key_widgets()) {
        if (key.kind == KeyKind::Widget)
            ++count;
    }
    return count;
}

KeyCheck check_a_key_widget(MainWindow &window, const KeyWidget &key) {
    KeyCheck check;
    const std::string name = key.name;
    const std::string what = key.what;
    QObject *found = window.the_widget_named(name);
    if (found == nullptr) {
        check.line = a_failure(name, what,
                               "cannot find this item by name (the table holds nothing under it: it was destroyed / it"
                               " was renamed / it was never registered)");
        return check;
    }
    if (key.kind == KeyKind::Node) {
        const int found_entries =
            name == "mmdm_menubar" ? static_cast<int>(the_menus().size()) : window.rows_in_the_menu(name);
        if (found_entries != key.expected_entries) {
            check.line = a_failure(name, what,
                                   "holds " + std::to_string(found_entries) + " entries, and this window builds " +
                                       std::to_string(key.expected_entries) +
                                       " (the action table plus its separators): a row was dropped or added");
            return check;
        }
        check.ok = true;
        check.line = "[OK]   " + name + " [" + what + "]: found=1 entries=" + std::to_string(found_entries);
        return check;
    }
    QQuickItem *item = qobject_cast<QQuickItem *>(found);
    if (item == nullptr) {
        if (key.kind == KeyKind::HiddenPanel && !found->property("visible").toBool()) {
            check.ok = true;
            check.line = "[OK]   " + name + " [" + what + "]: found=1 hidden_by_default=1";
            return check;
        }
        check.line = a_failure(name, what,
                               "there is an object with the same name, but it is not an item of this window (a panel"
                               " that is not drawn yet answers nothing about its geometry)");
        return check;
    }
    if (key.kind == KeyKind::HiddenPanel) {
        if (item->isVisible()) {
            check.line = a_failure(name, what,
                                   "a panel that is hidden by default is VISIBLE right now - the window lit it up as"
                                   " soon as it was built (is the initial value of that View menu item wrong?)");
            return check;
        }
        check.ok = true;
        check.line = "[OK]   " + name + " [" + what + "]: found=1 hidden_by_default=1";
        return check;
    }
    if (!item->isVisible()) {
        check.line = a_failure(name, what, "the item is in the scene but NOT visible (the panel it stands in is off)");
        return check;
    }
    if (item->width() <= 0 || item->height() <= 0) {
        check.line = a_failure(name, what,
                               "size " + std::to_string(static_cast<int>(item->width())) + "x" +
                                   std::to_string(static_cast<int>(item->height())) +
                                   " (non-zero required: the layout did not place it?)");
        return check;
    }
    if (item->parentItem() == nullptr) {
        check.line = a_failure(name, what,
                               "the item has no parent item (a window's content root is the one item this answers"
                               " for): it is not placed by anything");
        return check;
    }
    check.ok = true;
    check.line = "[OK]   " + name + " [" + what + "]: visible=1 placed=1 size>0";
    return check;
}

std::string the_smoke_report(MainWindow &window) {
    std::string failures;
    int count = 0;
    for (const KeyWidget &key : the_key_widgets()) {
        const KeyCheck check = check_a_key_widget(window, key);
        if (check.ok)
            continue;
        ++count;
        failures += (failures.empty() ? "" : "\n") + check.line;
    }
    if (failures.empty())
        return std::string();
    return "[FAIL] gui smoke: " + std::to_string(count) + "/" + std::to_string(the_key_widgets().size()) +
           " key widgets did not pass (they are found by name only; the list is in the_key_widgets() in"
           " src/gui_next/key_widgets.cpp):\n" +
           failures;
}

std::string the_widget_dump(MainWindow &window) {
    std::string lines;
    for (const KeyWidget &key : the_key_widgets()) {
        const KeyCheck check = check_a_key_widget(window, key);
        if (!check.ok)
            continue;
        lines += (lines.empty() ? "" : "\n") + check.line;
    }
    return lines;
}

}
}
