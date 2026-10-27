#include "gui/shell.h"

#include <QtCore/QString>
#include <QtWidgets/QWidget>

#include <string>

namespace mmdm {
namespace gui {
namespace {

//  键盘能被交给谁：认名字、看得见、使得上，而且它自己要键盘（一个不接焦点的东西接过去也留不住）。
bool the_widget_can_take_the_keyboard(const QWidget &widget) {
    return !widget.objectName().isEmpty() && widget.isVisible() && widget.isEnabled() &&
           widget.focusPolicy() != Qt::NoFocus;
}

std::string the_names_that_can_take_the_keyboard(const QWidget &window) {
    std::string text;
    for (QWidget *widget : window.findChildren<QWidget *>()) {
        if (widget == nullptr || !the_widget_can_take_the_keyboard(*widget))
            continue;
        if (!text.empty())
            text += " / ";
        text += widget->objectName().toStdString();
    }
    return text;
}

}

bool MainWindow::hand_the_keyboard_to(const std::string &widget, std::string *focus_now, std::string *problem) {
    const auto read_the_focus = [this]() {
        const QWidget *focus = focusWidget();
        return focus != nullptr ? focus->objectName().toStdString() : std::string();
    };
    if (focus_now != nullptr)
        *focus_now = read_the_focus();
    QWidget *target = widget.empty() ? nullptr : findChild<QWidget *>(QString::fromUtf8(widget.c_str()));
    if (target == nullptr) {
        if (problem != nullptr)
            *problem = "this window has no widget named '" + widget + "' to give the keyboard to (it can hand it to " +
                       the_names_that_can_take_the_keyboard(*this) + "); nothing was done";
        return false;
    }
    if (!the_widget_can_take_the_keyboard(*target)) {
        if (problem != nullptr)
            *problem = "the widget '" + widget +
                       "' cannot take the keyboard right now (it is hidden, disabled, or it does not ask for the"
                       " focus at all); nothing was done";
        return false;
    }
    target->setFocus(Qt::OtherFocusReason);
    const std::string landed = read_the_focus();
    if (focus_now != nullptr)
        *focus_now = landed;
    if (landed != widget) {
        if (problem != nullptr)
            *problem = "the keyboard did not land on '" + widget + "': the window reads it on '" + landed +
                       "' instead; nothing else was done";
        return false;
    }
    return true;
}

}
}
