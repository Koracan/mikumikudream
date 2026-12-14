#include "gui/window.h"

#include "core/text_builder.h"

#include "session/view.h"
#include "session/view_write.h"
#include "operators/param.h"
#include "operators/table.h"

#include <QtCore/QTimer>
#include <QtQuick/QQuickItem>
#include <QtQuick/QQuickWindow>

#include <string>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

//   The docks this window carries: one name and the cell that name stands for. The one table behind every question a
//   dock's name is asked - which cell it is, what the call names, and what a refusal lists.
struct DockName {
    const char *name;
    session::AppPanel panel;
};

const DockName kTheDocks[] = {
    {"structure", session::AppPanel::Structure},
    {"properties", session::AppPanel::Properties},
    {"help", session::AppPanel::Help},
    {"console", session::AppPanel::Console},
};

//   The name each pane of this window is registered under, and which of its two lengths a divider hands it. The middle
//   split divides a height and the two side lanes divide a width; the console takes a height at the bottom.
const char *pane_name(session::AppPanel panel) {
    switch (panel) {
    case session::AppPanel::Viewport:
        return "mmdm_viewport";
    case session::AppPanel::Timeline:
        return "mmdm_time_view";
    case session::AppPanel::Structure:
        return "mmdm_dock_structure";
    case session::AppPanel::Properties:
        return "mmdm_dock_properties";
    case session::AppPanel::Console:
        return "mmdm_dock_console";
    case session::AppPanel::Help:
        break;
    }
    return "";
}

bool pane_is_vertical(session::AppPanel panel) {
    return panel == session::AppPanel::Viewport || panel == session::AppPanel::Timeline ||
           panel == session::AppPanel::Console;
}

}

//   A panel's close was asked for: the panel it stands for is switched off by the call the View menu row makes, so
//   the View is written and the refresh that follows reads the panel as closed.
void MainWindow::panel_was_closed(session::AppPanel panel) {
    //   A call that is running lands the view it hands back when it returns, and a write made inside it would be gone,
    //   so a close such a call caused waits for the event loop it returns to.
    if (operators::OperatorDoor::instance().a_scope_is_open()) {
        QTimer::singleShot(0, this, [this, panel] { this->shut_panel(panel); });
        return;
    }
    shut_panel(panel);
}

void MainWindow::shut_panel(session::AppPanel panel) {
    const bool *cell = session::panel_cell(&host_.session().view().panels(), panel);
    if (cell == nullptr || !*cell)
        return;
    operators::Params params;
    operators::put_param(params, "switch_panel", operators::kPanel, session::app_panel_name(panel));
    operators::put_param(params, "switch_panel", operators::kOn, false);
    operators::OperatorResult answer;
    call("switch_panel", params, answer);
}

bool MainWindow::dock_named(const std::string &name, session::AppPanel *out) {
    for (const DockName &one : kTheDocks) {
        if (name != one.name)
            continue;
        if (out != nullptr)
            *out = one.panel;
        return true;
    }
    return false;
}

std::string MainWindow::dock_names_text(const std::string &separator) {
    TextBuilder text;
    for (const DockName &one : kTheDocks) {
        if (text.value().size() != 0)
            text.literal(separator);
        text.literal(one.name);
    }
    return text.take();
}

MainWindow::PaneExtent MainWindow::pane_extent(session::AppPanel panel) const {
    PaneExtent extent;
    const auto between = [](int total, int other_minimum) {
        PaneExtent out;
        out.minimum = 0;
        out.maximum = total - other_minimum;
        if (out.maximum < out.minimum)
            out.maximum = out.minimum;
        return out;
    };
    const auto pixels_of = [this](session::AppPanel one) { return this->pane_pixels(one); };
    switch (panel) {
    case session::AppPanel::Viewport:
    case session::AppPanel::Timeline:
        //   The two panes of the middle split share one length, so the range of either one is that length: the two
        //   panes added up, which leaves the handle between them out of the sum already.
        return between(pixels_of(session::AppPanel::Viewport) + pixels_of(session::AppPanel::Timeline), 0);
    case session::AppPanel::Structure:
    case session::AppPanel::Properties:
    case session::AppPanel::Console: {
        //   The shell divides its lanes along one length as well, and the pane hangs in a split of its own, so that
        //   length is the one its frame stands on.
        const QQuickItem *item = qobject_cast<QQuickItem *>(widget_named(pane_name(panel)));
        if (item == nullptr || item->parentItem() == nullptr)
            return extent;
        const QQuickItem *split = item->parentItem();
        return between(static_cast<int>(pane_is_vertical(panel) ? split->height() : split->width()), 0);
    }
    case session::AppPanel::Help:
        break;
    }
    return extent;
}

int MainWindow::pane_pixels(session::AppPanel panel) const {
    const QQuickItem *item = qobject_cast<QQuickItem *>(widget_named(pane_name(panel)));
    if (item == nullptr)
        return 0;
    return static_cast<int>(pane_is_vertical(panel) ? item->height() : item->width());
}

bool MainWindow::pane_is_shown(session::AppPanel panel) const {
    const bool *cell = session::panel_cell(&host_.session().view().panels(), panel);
    return cell != nullptr && *cell;
}

bool MainWindow::put_pane_at(session::AppPanel panel, int pixels) {
    const PaneExtent extent = pane_extent(panel);
    if (!pane_is_shown(panel) || panel == session::AppPanel::Help || pixels < extent.minimum || pixels > extent.maximum)
        return false;
    emit pane_requested(QString::fromUtf8(session::app_panel_name(panel)), pixels);
    //   The scene divides its panes on the polish step of the frame, not on the line that hands the pixels over, so a
    //   caller that reads the pane back has to run that step itself: without it the reading is the pixels from before.
    for (QQuickItem *one = qobject_cast<QQuickItem *>(widget_named(pane_name(panel))); one != nullptr;
         one = one->parentItem()) {
        one->polish();
        one->ensurePolished();
    }
    return true;
}

std::vector<std::string> MainWindow::focusable_names() const {
    std::vector<std::string> names;
    for (const char *one : {"mmdm_viewport", "mmdm_time_view_grid", "mmdm_time_view_frame", "mmdm_structure_tree",
                            "mmdm_properties_body", "mmdm_console_input", "mmdm_curve_plot"}) {
        if (widget_named(one) != nullptr)
            names.push_back(one);
    }
    return names;
}

bool MainWindow::set_focus_to(const std::string &name, std::string *problem) {
    const auto refuse = [this, &name, problem] {
        TextBuilder known;
        for (const std::string &one : focusable_names()) {
            if (known.value().size() != 0)
                known.literal(", ");
            known.literal(one);
        }
        if (problem != nullptr)
            *problem = TextBuilder()
                           .literal("'")
                           .literal(name)
                           .literal("' is not an item of this window the keyboard can go to (the ones it can right"
                                    " now: ")
                           .literal(known.value().size() == 0 ? std::string("none") : std::string(known.value()))
                           .literal(")")
                           .take();
        return false;
    };
    QObject *found = widget_named(name);
    QQuickItem *item = qobject_cast<QQuickItem *>(found);
    if (item == nullptr || !item->isEnabled())
        return refuse();
    item->forceActiveFocus(Qt::OtherFocusReason);
    //   An item the scene can name but not take (a dock's split, a menu that is not drawn) leaves the keyboard where it
    //   was, so the answer is the same one an unknown name gets: the press went somewhere else.
    if (focus_name() == name)
        return true;
    return refuse();
}

std::string MainWindow::focus_name() const {
    QQuickItem *focus = window_ != nullptr ? window_->activeFocusItem() : nullptr;
    while (focus != nullptr) {
        if (!focus->objectName().isEmpty())
            return focus->objectName().toStdString();
        focus = focus->parentItem();
    }
    return std::string();
}

//   The window's own help text and the panel it stands in: the text a call put there and the cell that shows it are one
//   thing, so the call hands both back and lands them together.
session::View MainWindow::show_help(const std::string &payload) {
    help_text_ = payload;
    const session::View &view = host_.session().view();
    session::AppViewFlags panels = view.panels();
    bool *cell = session::panel_cell(&panels, session::AppPanel::Help);
    if (cell == nullptr || *cell)
        return view;
    *cell = true;
    return session::write_panels(view, panels);
}

void MainWindow::close_panel(const QString &name) {
    session::AppPanel cell = session::AppPanel::Console;
    dock_named(name.toStdString(), &cell);
    panel_was_closed(cell);
}

}
}
