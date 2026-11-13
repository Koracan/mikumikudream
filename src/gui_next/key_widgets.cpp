#include "gui_next/key_widgets.h"

#include <QtCore/QString>
#include <QtWidgets/QDockWidget>
#include <QtWidgets/QLayout>
#include <QtWidgets/QLayoutItem>
#include <QtWidgets/QMainWindow>
#include <QtWidgets/QMenu>
#include <QtWidgets/QMenuBar>
#include <QtWidgets/QWidget>

#include <string>

namespace mmdm {
namespace gui {
namespace {

bool the_layout_holds(QLayout *layout, const QWidget *widget) {
    if (layout == nullptr)
        return false;
    for (int index = 0; index < layout->count(); ++index) {
        QLayoutItem *item = layout->itemAt(index);
        if (item == nullptr)
            continue;
        if (item->widget() == widget)
            return true;
        if (item->layout() != nullptr && the_layout_holds(item->layout(), widget))
            return true;
    }
    return false;
}

//   A dock is placed by the main window and not by a layout of its own, so it is the one widget whose parent is asked
//   the other question: the main window holds it.
bool the_parent_placed_it(const QWidget *widget) {
    const QWidget *parent = widget->parentWidget();
    if (parent == nullptr || parent->layout() == nullptr)
        return true;
    return the_layout_holds(parent->layout(), widget);
}

std::string a_failure(const std::string &name, const std::string &what, const std::string &why) {
    return "[FAIL]   " + name + " [" + what + "]: " + why;
}

}

const std::vector<KeyWidget> &the_key_widgets() {
    static const std::vector<KeyWidget> keys = {
        {"mmdm_menubar", KeyKind::Node, "menu bar", 4},
        {"mmdm_menu_file", KeyKind::Node, "File menu", 8},
        {"mmdm_menu_edit", KeyKind::Node, "Edit menu", 5},
        {"mmdm_menu_view", KeyKind::Node, "View menu", 21},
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

KeyCheck check_a_key_widget(const QMainWindow &window, const KeyWidget &key) {
    KeyCheck check;
    const std::string name = key.name;
    const std::string what = key.what;
    QObject *found = window.findChild<QObject *>(QString::fromStdString(name));
    if (found == nullptr) {
        check.line = a_failure(name, what,
                               "cannot find this widget by objectName (findChild returned null: it was deleted / it was"
                               " renamed / it is not attached to the window tree?)");
        return check;
    }
    if (key.kind == KeyKind::Node) {
        if (QMenuBar *bar = qobject_cast<QMenuBar *>(found)) {
            const int found_menus = static_cast<int>(bar->actions().size());
            if (found_menus != key.expected_entries) {
                check.line = a_failure(name, what,
                                       "the menu bar holds " + std::to_string(found_menus) +
                                           " menus, and this window"
                                           " builds " +
                                           std::to_string(key.expected_entries));
                return check;
            }
            check.ok = true;
            check.line = "[OK]   " + name + " [" + what + "]: found=1 menus=" + std::to_string(found_menus);
            return check;
        }
        QMenu *menu = qobject_cast<QMenu *>(found);
        if (menu == nullptr) {
            check.line = a_failure(name, what,
                                   "there is an object with the same name, but it is neither a QMenuBar nor a QMenu");
            return check;
        }
        const int found_entries = static_cast<int>(menu->actions().size());
        if (found_entries != key.expected_entries) {
            check.line = a_failure(name, what,
                                   "the menu holds " + std::to_string(found_entries) +
                                       " entries, and this window"
                                       " builds " +
                                       std::to_string(key.expected_entries) +
                                       " (the action table plus its separators): a row was dropped or added");
            return check;
        }
        check.ok = true;
        check.line = "[OK]   " + name + " [" + what + "]: found=1 entries=" + std::to_string(found_entries);
        return check;
    }
    QWidget *widget = qobject_cast<QWidget *>(found);
    if (widget == nullptr) {
        check.line = a_failure(name, what, "there is an object with the same name, but it is not a QWidget");
        return check;
    }
    if (key.kind == KeyKind::HiddenPanel) {
        if (widget->isVisible()) {
            check.line = a_failure(name, what,
                                   "a panel that is hidden by default is VISIBLE right now - the window lit it up as"
                                   " soon as it was built (is the initial value of that View menu item wrong?)");
            return check;
        }
        check.ok = true;
        check.line = "[OK]   " + name + " [" + what + "]: found=1 hidden_by_default=1";
        return check;
    }
    if (!widget->isVisible()) {
        check.line = a_failure(name, what,
                               "the widget is in the tree but NOT visible (show() did not include it / was"
                               " it hidden?)");
        return check;
    }
    if (widget->width() <= 0 || widget->height() <= 0) {
        check.line = a_failure(name, what,
                               "size " + std::to_string(widget->width()) + "x" + std::to_string(widget->height()) +
                                   " (non-zero required: the layout did not place it?)");
        return check;
    }
    if (!the_parent_placed_it(widget)) {
        check.line = a_failure(name, what,
                               "not in the layout of its parent widget (having a parent is not the same as being laid"
                               " out: Qt gives such a child widget a default geometry, so it looks like it has a size"
                               " and is visible, but in a real window it is not where it should be)");
        return check;
    }
    check.ok = true;
    check.line = "[OK]   " + name + " [" + what + "]: visible=1 laid_out=1 size>0";
    return check;
}

std::string the_smoke_report(const QMainWindow &window) {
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
           " key widgets did not pass (they are found by objectName only; the list is in the_key_widgets() in"
           " src/gui_next/key_widgets.cpp):\n" +
           failures;
}

std::string the_widget_dump(const QMainWindow &window) {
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
