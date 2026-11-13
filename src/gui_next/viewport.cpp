#include "gui_next/viewport.h"

#include <QtCore/QString>
#include <QtGui/QMouseEvent>
#include <QtGui/QPainter>
#include <QtGui/QPaintEvent>
#include <QtGui/QWheelEvent>

namespace mmdm {
namespace gui {
namespace {

std::string a_button_name(Qt::MouseButtons buttons) {
    const Qt::MouseButton button = static_cast<Qt::MouseButton>(buttons.toInt() & ~Qt::NoButton);
    if (button == Qt::LeftButton)
        return "left";
    if (button == Qt::RightButton)
        return "right";
    if (button == Qt::MiddleButton)
        return "middle";
    return "none";
}

}

Viewport::Viewport(QWidget *parent) : QWidget(parent) {
    setObjectName(QString::fromUtf8("mmdm_viewport"));
    setMinimumSize(64, 64);
    setFocusPolicy(Qt::StrongFocus);
    setAutoFillBackground(true);
}

void Viewport::set_pointer_callback(std::function<void(const PointerEvent &)> callback) {
    pointer_callback_ = std::move(callback);
}

void Viewport::take_the_picture(const std::string &identity, int frame, int instances) {
    identity_ = identity;
    frame_ = frame;
    instances_ = instances;
    ++handovers_;
    update();
}

void Viewport::forget_the_picture() {
    identity_.clear();
    frame_ = -1;
    instances_ = 0;
    update();
}

void Viewport::paintEvent(QPaintEvent *event) {
    QWidget::paintEvent(event);
    QPainter painter(this);
    painter.fillRect(rect(), QColor(32, 34, 38));
    painter.setPen(QColor(196, 200, 208));
    QString line = identity_.empty() ? QString::fromUtf8("no picture was handed over")
                                     : QString::fromUtf8("frame %1 / %2 instance(s) / %3")
                                           .arg(frame_)
                                           .arg(instances_)
                                           .arg(QString::fromStdString(identity_).left(16));
    painter.drawText(rect().adjusted(8, 8, -8, -8), Qt::AlignLeft | Qt::AlignTop | Qt::TextWordWrap, line);
}

void Viewport::hand_over(const PointerEvent &event) {
    last_pointer_ = event;
    ++pointer_events_;
    if (pointer_callback_)
        pointer_callback_(event);
}

void Viewport::mousePressEvent(QMouseEvent *event) {
    if (event == nullptr) {
        QWidget::mousePressEvent(event);
        return;
    }
    PointerEvent one;
    one.phase = "press";
    one.button = a_button_name(event->button());
    one.x = event->position().x();
    one.y = event->position().y();
    one.shift = (event->modifiers() & Qt::ShiftModifier) != 0;
    hand_over(one);
    event->accept();
}

void Viewport::mouseMoveEvent(QMouseEvent *event) {
    if (event == nullptr) {
        QWidget::mouseMoveEvent(event);
        return;
    }
    PointerEvent one;
    one.phase = "move";
    one.button = a_button_name(event->buttons());
    one.x = event->position().x();
    one.y = event->position().y();
    one.shift = (event->modifiers() & Qt::ShiftModifier) != 0;
    hand_over(one);
    event->accept();
}

void Viewport::mouseReleaseEvent(QMouseEvent *event) {
    if (event == nullptr) {
        QWidget::mouseReleaseEvent(event);
        return;
    }
    PointerEvent one;
    one.phase = "release";
    one.button = a_button_name(event->button());
    one.x = event->position().x();
    one.y = event->position().y();
    one.shift = (event->modifiers() & Qt::ShiftModifier) != 0;
    hand_over(one);
    event->accept();
}

void Viewport::wheelEvent(QWheelEvent *event) {
    if (event == nullptr) {
        QWidget::wheelEvent(event);
        return;
    }
    PointerEvent one;
    one.phase = "wheel";
    one.x = event->position().x();
    one.y = event->position().y();
    one.steps = event->angleDelta().y() / 120;
    one.shift = (event->modifiers() & Qt::ShiftModifier) != 0;
    hand_over(one);
    event->accept();
}

}
}
